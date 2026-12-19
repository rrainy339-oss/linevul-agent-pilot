import hashlib
import json
import os
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
a = root / "assets"


def load():
    os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    sys.path.insert(0, str(root / "LineVul" / "linevul"))
    import torch
    from linevul_model import Model
    from transformers import (
        RobertaConfig,
        RobertaForSequenceClassification,
        RobertaTokenizer,
    )

    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(42)
    for name, digest in json.loads((root / "sha256.json").read_text()).items():
        with (a / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(name)
    tok = RobertaTokenizer.from_pretrained(str(a), local_files_only=True)
    cfg = RobertaConfig.from_json_file(str(a / "config.json"))
    cfg.num_labels = 1
    assert len(tok) == cfg.vocab_size == 50265 and [
        tok.bos_token_id,
        tok.pad_token_id,
        tok.eos_token_id,
    ] == [0, 1, 2]
    state = torch.load(
        a / "12heads_linevul_model.bin",
        weights_only=True,
        map_location="cpu",
        mmap=True,
    )
    with torch.device("meta"):
        m = Model(RobertaForSequenceClassification(cfg), cfg, tok, None)
    for prefix, e in [
        ("roberta", m.roberta.embeddings),
        ("encoder.roberta", m.encoder.roberta.embeddings),
    ]:
        p = state.pop(prefix + ".embeddings.position_ids")
        assert torch.equal(p, torch.arange(514).view(1, -1))
        e.position_ids = p
        e.token_type_ids = torch.zeros_like(p)
    print(len(state), m.load_state_dict(state, strict=True, assign=True), flush=True)
    assert all(t.device.type == "cpu" for t in [*m.parameters(), *m.buffers()])
    m.eval()
    logits = []
    m.classifier.register_forward_hook(
        lambda module, args, out: logits.append(out[0].tolist())
    )

    @torch.inference_mode()
    def predict(code):
        tokens = tok.tokenize(code)
        ids = tok.convert_tokens_to_ids(["<s>"] + tokens[:510] + ["</s>"])
        x = torch.tensor([ids + [1] * (512 - len(ids))])
        start = time.perf_counter()
        logits.clear()
        prob = m(input_ids=x)[0].tolist()
        assert 0 <= prob[1] <= 1
        return {
            "prediction": int(prob[1] > 0.5),
            "probabilities": prob,
            "logits": logits[0],
            "tokens": len(tokens),
            "truncated": len(tokens) > 510,
            "forward_s": time.perf_counter() - start,
        }

    return predict


if __name__ == "__main__":
    print(load()("int f(void){return 1;}"))
