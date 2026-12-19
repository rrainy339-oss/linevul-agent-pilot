"""Offline CPU replication on a fixed stratified sample of the Big-Vul test split."""
import csv
import hashlib
import json
import os
import random
import sys
from pathlib import Path
from time import perf_counter as now

start = now()
root = Path(__file__).resolve().parent
a = root / 'assets'
os.environ.update(HF_HOME=str(a/'hf'), HF_HUB_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
sys.path.insert(0, str(root/'LineVul'/'linevul'))
import psutil
import torch
from transformers import RobertaConfig, RobertaForSequenceClassification, RobertaTokenizer
from linevul_model import Model

proc = psutil.Process()
torch.set_num_threads(4)
def rss():
    return round(proc.memory_info().rss/2**20, 2)

def sample():
    csv.field_size_limit(64*1024*1024)
    counts = [0, 0]
    groups = [[], []]
    rng = random.Random(42)
    with (a/'test.csv').open(encoding='utf-8-sig', newline='') as f:
        for i, row in enumerate(csv.DictReader(f)):
            y = int(row['target'])
            assert y in (0, 1)
            counts[y] += 1
            item = (i, y, row['processed_func'])
            if counts[y] <= 10:
                groups[y].append(item)
            else:
                j = rng.randrange(counts[y])
                if j < 10:
                    groups[y][j] = item
    assert min(counts) >= 10
    return counts, sorted(groups[0]+groups[1])

def run():
    weights = a/'12heads_linevul_model.bin'
    hashes = {}
    for p in (weights, a/'test.csv', a/'config.json', a/'merges.txt', a/'vocab.json'):
        with p.open('rb') as f:
            hashes[p.name] = hashlib.file_digest(f, 'sha256').hexdigest()
    if hashes != json.loads((root/'sha256.json').read_text()):
        raise ValueError('Unexpected asset hash')
    counts, rows = sample()
    print('Test counts', counts, flush=True)
    before = rss()
    t = now()
    tokenizer = RobertaTokenizer.from_pretrained(str(a), local_files_only=True)
    assert len(tokenizer) == 50265
    config = RobertaConfig.from_json_file(str(a/'config.json'))
    config.num_labels = 1
    state = torch.load(weights, map_location='cpu', weights_only=True, mmap=True)
    with torch.device('meta'):
        model = Model(RobertaForSequenceClassification(config), config, tokenizer, None)
    # Transformers 5 registers these two legacy buffers as non-persistent.
    for prefix, emb in [('roberta', model.roberta.embeddings),
                        ('encoder.roberta', model.encoder.roberta.embeddings)]:
        positions = state.pop(prefix+'.embeddings.position_ids')
        if not torch.equal(positions, torch.arange(514).view(1,-1)):
            raise ValueError('Unexpected position ids')
        emb.position_ids = positions
        emb.token_type_ids = torch.zeros_like(positions)
    model.load_state_dict(state, strict=True, assign=True)
    model.eval()
    load_s = now()-t
    loaded = rss()
    results = []
    with torch.inference_mode():
        for i, y, code in rows:
            t = now()
            tokens = tokenizer.tokenize(code)
            ids = tokenizer.convert_tokens_to_ids(['<s>']+tokens[:510]+['</s>'])
            x = torch.tensor([ids+[1]*(512-len(ids))])
            prep = now()-t
            t = now()
            p = model(input_ids=x)[0,1].item()
            elapsed = now()-t
            if not 0 <= p <= 1:
                raise ValueError(p)
            results.append(dict(test_index=i, target=y, probability=p, prediction=int(p>0.5),
                                tokens=len(tokens), preprocess_s=prep, forward_s=elapsed, rss_mib=rss()))
            print(len(results), round(elapsed,3), rss(), flush=True)
    tn, fp, fn, tp = [sum((r['target'],r['prediction'])==(y,z) for r in results)
                      for y in (0,1) for z in (0,1)]
    info = dict(test_counts=counts, seed=42, per_class=10, threads=torch.get_num_threads(),
                tn=tn,fp=fp,fn=fn,tp=tp,accuracy=(tp+tn)/len(results),
                precision=tp/(tp+fp) if tp+fp else None, recall=tp/(tp+fn), f1=2*tp/(2*tp+fp+fn),
                load_s=load_s,forward_s=sum(r['forward_s'] for r in results),
                preprocess_s=sum(r['preprocess_s'] for r in results),total_s=now()-start,
                before_load_mib=before,after_load_mib=loaded,peak_rss_mib=proc.memory_info().peak_wset/2**20)
    with (root/'predictions.csv').open('w',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    (root/'summary.json').write_text(json.dumps(info,indent=2))
    print(info)

if __name__ == '__main__':
    run()
