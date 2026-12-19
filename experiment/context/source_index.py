import csv
import hashlib
import json
from pathlib import Path

base = Path(__file__).resolve().parent
data = base.parent / "data"


def build():
    manifest = json.loads((base.parent / "manifest.json").read_text())
    for p in [data / "private/labels.json", data / "samples.jsonl"]:
        assert hashlib.sha256(p.read_bytes()).hexdigest() == manifest[p.name]
    ids = {
        v["index"]: k
        for k, v in json.loads((data / "private/labels.json").read_text()).items()
    }
    samples = {
        r["sample_id"]: r["code"]
        for r in map(json.loads, (data / "samples.jsonl").read_text().splitlines())
    }
    csv.field_size_limit(64000000)
    meta = {}
    with (base.parents[1] / "assets/test.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        for i, r in enumerate(csv.DictReader(f)):
            if i in ids:
                k = ids[i]
                assert r["processed_func"].strip() == samples[k]
                meta[k] = {
                    a: r[a]
                    for a in [
                        "project_before",
                        "file_name",
                        "parentID",
                        "codeLink",
                        "func_before",
                        "project",
                    ]
                }
    assert len(meta) == 50
    path = base / "sources.json"
    if path.exists():
        old = json.loads(path.read_text(encoding="utf8"))
        assert all(old[k][a] == v for k in meta for a, v in meta[k].items())
    path.write_text(
        json.dumps({k: meta[k] for k in samples}, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    build()
