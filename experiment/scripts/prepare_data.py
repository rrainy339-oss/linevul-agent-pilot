import csv
import hashlib
import json
import os
import random
import re
from pathlib import Path

import yaml

home = Path(__file__).resolve().parents[1]
base = Path(os.environ.get("PILOT_OUTPUT", home))
cfg = yaml.safe_load((home / "configs/experiment.yaml").read_text(encoding="utf-8-sig"))


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2), encoding="utf8")


def read(path):
    return (
        [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]
        if path.exists()
        else []
    )


def append(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf8") as f:
        print(json.dumps(obj, allow_nan=False), file=f)


def prepare():
    csv.field_size_limit(64 << 20)
    pool = {}
    with (home.parent / "assets/test.csv").open(encoding="utf-8-sig", newline="") as f:
        for i, r in enumerate(csv.DictReader(f)):
            s = r["processed_func"].strip()
            if not (40 <= len(s) <= cfg["max_chars"] and "{" in s and s.endswith("}")):
                continue
            if re.search(
                r"//|/\*|\*/|cve|cwe|vuln|flaw|exploit|unsafe|secure|badfunc|goodfunc|ground.truth|buggy|patched|#line|__FILE__|\x00",
                s,
                re.IGNORECASE,
            ):
                continue
            k = hashlib.sha256("".join(s.split()).encode()).hexdigest()
            y = int(r["target"])
            if k not in pool:
                pool[k] = (i, s, y)
            elif pool[k] and pool[k][2] != y:
                pool[k] = None
    groups = [[v for v in pool.values() if v and v[2] == y] for y in (0, 1)]
    rng = random.Random(cfg["seed"])
    rows = [row for g in groups for row in rng.sample(g, cfg["per_class"])]
    rng.shuffle(rows)
    data = base / "data"
    data.mkdir(exist_ok=True, parents=True)
    labels = {}
    with (data / "samples.jsonl").open("w", encoding="utf8") as f:
        for i, s, y in rows:
            uid = hashlib.sha256(s.encode()).hexdigest()[:16]
            labels[uid] = {"index": i, "ground_truth": y}
            print(json.dumps({"sample_id": uid, "code": s}), file=f)
    dump(data / "private/labels.json", labels)
    dump(
        data / "private/sampling.json",
        {
            "seed": cfg["seed"],
            "eligible": list(map(len, groups)),
            "train_overlap": "unknown: no training split",
            "source": "assets/test.csv",
        },
    )
    print(
        list(map(len, groups)), [v["ground_truth"] for v in list(labels.values())[:5]]
    )


if __name__ == "__main__":
    prepare()
