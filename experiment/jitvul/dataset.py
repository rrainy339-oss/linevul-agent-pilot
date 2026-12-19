import hashlib, json, requests
from pathlib import Path

base = Path(__file__).resolve().parent
tree = json.loads((base / "release_tree.json").read_text())
entry = next(x for x in tree["tree"] if x["path"] == "data/final_benchmark.jsonl")
path = base / "benchmark.jsonl"


def load():
    if path.exists():
        data = path.read_bytes()
    else:
        res = requests.get(
            "https://raw.githubusercontent.com/alperen21/JitVul/"
            + tree["sha"]
            + "/"
            + entry["path"],
            timeout=90,
        )
        res.raise_for_status()
        data = res.content
    assert len(data) == entry["size"]
    assert (
        hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == entry["sha"]
    )
    if not path.exists():
        path.write_bytes(data)
    return [json.loads(s) for s in data.splitlines() if s.strip()]


if __name__ == "__main__":
    rows = load()
    print(len(rows))
    for k, v in rows[0].items():
        print(
            k,
            type(v).__name__,
            len(str(v)),
            list(v)[:12] if isinstance(v, dict) else "",
        )
