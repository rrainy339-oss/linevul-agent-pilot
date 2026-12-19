"""Closed, fixed-target validation of published benchmark pairs only."""

import csv, hashlib, json, re, random, sys, time
from pathlib import Path
from dataset import base, load, tree
from collections import Counter

sys.path.insert(0, str(base.parent / "scripts"))
from linevul_cpu import load as load_linevul


def write(path, x):
    path.write_text(json.dumps(x, indent=2), encoding="utf8")


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def parts(r):
    return [r["vulnerable_function_body"], r["non_vulnerable_function_body"]]


def select(rows):
    ids = list(range(len(rows)))
    random.Random(42).shuffle(ids)
    selected = []
    projects = set()
    types = set()
    for i in ids:
        r = rows[i]
        c = tuple(r["cwe"])
        if (
            r["project"] in projects
            or c in types
            or not all(x.strip() for x in parts(r))
        ):
            continue
        if len(set(parts(r))) != 2:
            continue
        selected.append(i)
        projects.add(r["project"])
        types.add(c)
        if len(selected) == 5:
            break
    assert len(selected) == 5
    return selected


def main():
    rows = load()
    chosen = select(rows)
    write(
        base / "selection.json",
        dict(release=tree["sha"], seed=42, zero_based_rows=chosen),
    )
    stats = {f: len({r[f] for r in rows}) for f in ("idx", "project", "cve")}
    stats.update(
        rows=len(rows),
        cwe=len({c for r in rows for c in r["cwe"]}),
        targets=dict(Counter(r["target"] for r in rows)),
        same_revision=sum(
            r["vulnerable_commit_id"] == r["vulnerability_introducing_commit_id"]
            for r in rows
        ),
        identical_functions=sum(len(set(parts(r))) == 1 for r in rows),
        empty_functions=sum(not f.strip() for r in rows for f in parts(r)),
    )
    stats["full_hash_counts"] = {
        k: sum(bool(re.fullmatch("[a-fA-F0-9]{40}", r[k])) for r in rows)
        for k in rows[0]
        if k.endswith("_id")
    }
    stats["schema"] = {
        k: dict(Counter(type(r.get(k)).__name__ for r in rows)) for k in rows[0]
    }
    write(base / "schema.json", stats)
    import torch

    env = dict(
        torch=torch.__version__,
        cuda=torch.cuda.is_available(),
        device="cpu",
        batch_size=1,
        release=tree["sha"],
    )
    write(base / "runtime.json", env)
    output = base / "observations.jsonl"
    saved = (
        {
            r["input_id"]: r
            for r in map(json.loads, output.read_text().splitlines())
            if r["status"] == "ok"
        }
        if output.exists()
        else {}
    )
    predict = None
    assessed = []
    for order, i in enumerate(chosen, 1):
        for ix, fn in enumerate(parts(rows[i])):
            uid = digest(fn)
            if uid not in saved:
                if predict is None:
                    predict = load_linevul()
                t = time.perf_counter()
                row = dict(input_id=uid, status="ok")
                try:
                    result = predict(fn)
                    tokens = result["tokens"]
                    row.update(
                        prediction=result["prediction"],
                        tokens=tokens,
                        truncated=result["truncated"],
                        omitted_tokens=max(0, tokens - 510),
                        omitted_fraction=max(0, tokens - 510) / tokens,
                        forward_s=result["forward_s"],
                    )
                except Exception as e:
                    row.update(status="error", error=repr(e))
                    raise
                finally:
                    row["elapsed_s"] = time.perf_counter() - t
                    with output.open("a") as f:
                        print(json.dumps(row), file=f)
                saved[uid] = row
            assessed.append(
                dict(
                    pair=order,
                    truth=1 - ix,
                    correct=int(saved[uid]["prediction"] == 1 - ix),
                    **saved[uid],
                )
            )
        print("pairs completed", order, flush=True)
        if order == 1:
            write(base / "single_pair.json", assessed)
    with (base / "paired.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(assessed[0]))
        w.writeheader()
        w.writerows(assessed)
    tn, fp, fn, tp = [
        sum((r["truth"], r["prediction"]) == (a, b) for r in assessed)
        for a in range(2)
        for b in range(2)
    ]
    summary = dict(
        n=len(assessed),
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        accuracy=(tp + tn) / len(assessed),
        f1=2 * tp / (2 * tp + fp + fn),
        pAcc=sum(
            x["correct"] * y["correct"] for x, y in zip(assessed[::2], assessed[1::2])
        )
        / len(chosen),
        truncated=sum(r["truncated"] for r in assessed),
        elapsed_s=sum(r["elapsed_s"] for r in assessed),
    )
    print(summary)
    write(base / "metrics.json", summary)


if __name__ == "__main__":
    main()
