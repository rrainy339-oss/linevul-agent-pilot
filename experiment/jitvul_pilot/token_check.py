from common import read, base, save
from transformers import RobertaTokenizer

tok = RobertaTokenizer.from_pretrained(
    str(base.parents[1] / "assets"), local_files_only=True
)
byid = {x["sample_id"]: tok.tokenize(x["code"]) for x in read(base / "inputs.jsonl")}
for row in read(base / "A.jsonl"):
    assert len(byid[row["sample_id"]]) == row["tokens"]
import json

sel = json.loads((base / "private/selection.json").read_text())["cases"]
report = {}
for a, b in zip(sel[::2], sel[1::2]):
    x, y = [byid[z["sample_id"]] for z in (a, b)]
    report[a["project"]] = dict(same_tokens=x == y, same_first510=x[:510] == y[:510])
save(base / "token_check.json", report)
print(report)
