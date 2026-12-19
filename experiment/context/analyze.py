import csv
import json
import statistics
import sys

from run_context import base, m, out, read, request, samples, system


def table(file, rows):
    with file.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def analyze(n):
    ids = list(samples)[:n]
    dest = out / ("smoke" if n == 5 else "summary")
    dest.mkdir(parents=True, exist_ok=True)
    labels = json.loads((base.parent / "data/private/labels.json").read_text())
    old = base.parent / "minimax/results"
    groups = ["G2", "G3", "G4", "G5"]
    records = []
    keys = set()
    paths = set()
    for g in groups:
        for r in read((old if g in groups[:2] else out) / (g + ".jsonl")):
            k, j = r["sample_id"], r["run_id"]
            if k not in ids:
                continue
            assert (
                r["ground_truth"] is None and r["correct"] is None and r["group"] == g
            )
            r["ground_truth"] = labels[k]["ground_truth"]
            records.append(r)
            if r["status"] != "ok":
                continue
            path = (old.parent if g in groups[:2] else base) / r["trajectory_path"]
            assert path not in paths
            paths.add(path)
            tr = json.loads(path.read_text(encoding="utf8"))
            q, raw = tr["request"], tr["response"]
            assert raw["model"] == q["model"] == "MiniMax-M4"
            assert (
                q["temperature"] == 0.01
                and q["max_tokens"] == 4096
                and q["reasoning_effort"] == "low"
            )
            assert (
                tr["info"]["model_stats"]["api_calls"] == r["llm_calls"] == 1
                and r["tool_calls"] == 0
            )
            if g in groups[2:]:
                expected = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": request(k, g)},
                ]
            else:
                expected = [
                    {"role": "system", "content": m.cfg["system"]},
                    {
                        "role": "user",
                        "content": m.task(samples[k], m.pred[k] if g == "G3" else None),
                    },
                ]
                r["trajectory_path"] = "../minimax/" + r["trajectory_path"]
            assert q["messages"] == expected == tr["messages"][:2]
            assert raw["choices"][0]["finish_reason"] == "stop" and raw["choices"][0][
                "message"
            ]["content"].strip() == str(r["prediction"])
            assert (
                r["input_tokens"] == raw["usage"]["prompt_tokens"]
                and r["output_tokens"] == raw["usage"]["completion_tokens"]
            )
            r["total_tokens"] = r["input_tokens"] + r["output_tokens"]
            assert r["total_tokens"] == raw["usage"]["total_tokens"]
            r["correct"] = int(r["ground_truth"] == r["prediction"])
            assert (k, j, g) not in keys and j in (1, 2)
            keys.add((k, j, g))
    for filename, data in [
        ("evaluated", records),
        ("failures", [r for r in records if r["status"] != "ok"]),
    ]:
        (dest / (filename + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in data)
        )
    if len(keys) != n * 8:
        raise SystemExit(f"Incomplete {len(keys)} of {n * 8}")
    index = {
        (r["sample_id"], r["run_id"], r["group"]): r
        for r in records
        if r["status"] == "ok"
    }
    pairs = []
    for k in ids:
        for j in (1, 2):
            row = {
                "sample_id": k,
                "run_id": j,
                "truth": labels[k]["ground_truth"],
                "G1": m.pred[k],
            }
            for g in groups:
                r = index[k, j, g]
                row[g] = r["prediction"]
                row[g + "_tokens"] = r["total_tokens"]
            pairs.append(row)
    table(dest / "pairs.csv", pairs)
    stats = []
    for scope in ["all", "matched_only"]:
        for j in ["both", 1, 2]:
            for g in groups:
                sub = [
                    r
                    for (k, a, b), r in index.items()
                    if (scope == "all" or k != "befa462781a16d45")
                    and (j == "both" or j == a)
                    and b == g
                ]

                def avg(key, sub=sub):
                    return statistics.mean(r[key] for r in sub)

                tn, fp, fn, tp = [
                    sum((r["ground_truth"], r["prediction"]) == (y, z) for r in sub)
                    for y in [0, 1]
                    for z in [0, 1]
                ]
                stats.append(
                    {
                        "scope": scope,
                        "run": j,
                        "group": g,
                        "n": len(sub),
                        "accuracy": avg("correct"),
                        "TP": tp,
                        "FP": fp,
                        "TN": tn,
                        "FN": fn,
                        "avg_input": avg("input_tokens"),
                        "avg_output": avg("output_tokens"),
                        "avg_total": avg("total_tokens"),
                        "avg_s": avg("execution_time"),
                        "cost_cny": sum(r["cost"] for r in sub),
                    }
                )
    table(dest / "comparison.csv", stats)
    changes = []
    for oldg, newg in [("G2", "G4"), ("G3", "G5"), ("G4", "G5")]:
        cc, wc, cw, ww = [
            sum((p[oldg] == p["truth"], p[newg] == p["truth"]) == (a, b) for p in pairs)
            for a, b in [(1, 1), (0, 1), (1, 0), (0, 0)]
        ]
        ratio = sum(p[newg + "_tokens"] for p in pairs) / sum(
            p[oldg + "_tokens"] for p in pairs
        )
        changes.append(
            {
                "before": oldg,
                "after": newg,
                "CC": cc,
                "WC": wc,
                "CW": cw,
                "WW": ww,
                "delta_pp": 100 * (wc - cw) / len(pairs),
                "token_ratio": ratio,
            }
        )
    table(dest / "changes.csv", changes)
    new = [r for r in records if r["group"] in groups[2:]]
    checks = {
        "unique_ids": n,
        "trajectories": len(paths),
        "failed_attempts": len(records) - len(paths),
        "new_tokens": sum(
            r["input_tokens"] + r["output_tokens"] for r in new if r["input_tokens"]
        ),
        "new_cost_cny": sum(r["cost"] or 0 for r in new),
        "new_cached": sum(r.get("cached_tokens", 0) for r in new),
    }
    (dest / "checks.json").write_text(json.dumps(checks, indent=2))
    print(checks)


if __name__ == "__main__":
    analyze(int(sys.argv[1]))
