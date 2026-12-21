"""Freeze the original project selection before inference."""

from pathlib import Path
import json, hashlib, sys, re, random

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base.parent / "jitvul"))
from validate import select, parts, digest
from dataset import load, path, tree


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False), encoding="utf8")


def read(p):
    return (
        list(map(json.loads, p.read_text(encoding="utf8").splitlines()))
        if p.exists()
        else []
    )


def append(p, x):
    with p.open("a", encoding="utf8") as f:
        print(json.dumps(x), file=f)


def frozen():
    if not path.exists():
        raise FileNotFoundError("Local JITVul required")
    data = load()
    ids = select(data)[:2]
    assert ids == [262, 110]
    return [(i, data[i]) for i in ids]


def cases():
    for i, r in frozen():
        assert re.fullmatch(r"https://github.com/[\w.-]+/[\w.-]+", r["project_url"])
        for side, fn in zip(["introducing", "fixing"], parts(r), strict=True):
            sha = r["vulnerability_" + side + "_commit_id"]
            assert re.fullmatch("[a-f0-9]{40}", sha)
            yield (
                dict(
                    row=i,
                    project=r["project"],
                    repo=r["project_url"][19:],
                    side=side,
                    commit=sha,
                    file=r["file_name"],
                    sample_id=digest(fn)[:16],
                ),
                fn,
            )


if __name__ == "__main__":
    selection = [item for item, _ in cases()]
    save(
        base / "private/selection.json",
        dict(seed=42, release=tree["sha"], cases=selection),
    )
    print([(s["project"], s["row"], s["side"]) for s in selection])
