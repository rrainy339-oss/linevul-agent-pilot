from common import base, read, append, save, digest
from linevul_cpu import load
import time


def run():
    path = base / "A.jsonl"
    records = read(path)
    predict = None
    for x in read(base / "inputs.jsonl"):
        if any(
            r["sample_id"] == x["sample_id"]
            and r["sha256"] == x["sha256"]
            and r["status"] == "ok"
            for r in records
        ):
            continue
        if predict is None:
            predict = load()
        t = time.perf_counter()
        row = dict(
            group="A",
            sample_id=x["sample_id"],
            sha256=x["sha256"],
            status="ok",
            llm_calls=0,
        )
        try:
            row.update(predict(x["code"]))
            row["omitted_fraction"] = max(0, row["tokens"] - 510) / row["tokens"]
        except Exception as e:
            row.update(status="error", error=repr(e))
        row["seconds"] = time.perf_counter() - t
        append(path, row)
        print(x["sample_id"], row["status"], flush=True)


if __name__ == "__main__":
    run()
