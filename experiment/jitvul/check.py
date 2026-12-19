"""Reconcile local validation data with paired labels and tokenizer boundaries."""

import csv
from validate import load, select, parts, base, write, digest, json
from transformers import RobertaTokenizer

rows = load()
ids = select(rows)
assert ids == json.loads((base / "selection.json").read_text())["zero_based_rows"]
tok = RobertaTokenizer.from_pretrained(
    str(base.parents[1] / "assets"), local_files_only=True
)
data = list(csv.DictReader((base / "paired.csv").open()))
assert len(data) == 10
metrics = json.loads((base / "metrics.json").read_text())
checks = []
for j, i in enumerate(ids):
    v, f = parts(rows[i])
    a, b = data[2 * j : 2 * j + 2]
    x, y = tok.tokenize(v), tok.tokenize(f)
    for r, fn, tokens, label in [(a, v, x, "1"), (b, f, y, "0")]:
        assert r["truth"] == label and r["input_id"] == digest(fn)
        assert int(r["tokens"]) == len(tokens)
        assert int(r["omitted_tokens"]) == max(0, len(tokens) - 510)
        assert int(r["correct"]) == int(r["prediction"] == label)
    checks.append(
        dict(
            pair=j + 1,
            same_visible_tokens=x[:510] == y[:510],
            both_correct=bool(int(a["correct"]) * int(b["correct"])),
        )
    )
assert sum(r["both_correct"] for r in checks) / 5 == metrics["pAcc"]
assert sum(int(r["correct"]) for r in data) / 10 == metrics["accuracy"]
write(base / "checks.json", checks)
print(checks)
