"""Evaluate the fixed cohort and the historical G1-correct/G3-wrong subset. No API calls."""

import csv
import json
import random
from collections import defaultdict
from statistics import mean, median

from analyze import analyze, base, out, read, table

dest = out / "summary"
groups = ["G1", "G2", "G3", "G4", "G5"]


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def transitions(sub, a, b):
    cc, wc, cw, ww = [
        sum((p[a] == p["truth"], p[b] == p["truth"]) == (x, y) for p in sub)
        for x, y in [(1, 1), (0, 1), (1, 0), (0, 0)]
    ]
    return {
        "n": len(sub),
        "both_correct": cc,
        "recovered": wc,
        "lost": cw,
        "both_wrong": ww,
        "delta_pp": 100 * (wc - cw) / len(sub),
    }


def interval(pairs, a, b):
    # Cluster by original fix commit so repeated calls and related functions stay together.
    meta = json.loads((base / "sources.json").read_text(encoding="utf8"))
    buckets = defaultdict(list)
    for p in pairs:
        buckets[meta[p["sample_id"]]["codeLink"]].append(
            int(p[b] == p["truth"]) - int(p[a] == p["truth"])
        )
    clusters = [(sum(v), len(v)) for v in buckets.values()]
    rng = random.Random(42)
    dist = []
    for _ in range(10000):
        draw = rng.choices(clusters, k=len(clusters))
        dist.append(100 * sum(v for v, n in draw) / sum(n for v, n in draw))
    dist.sort()
    return {
        "clusters": len(clusters), "bootstrap_lower": dist[249], "bootstrap_upper": dist[9749]
    }


def compute():
    analyze(50)
    evaluated = read(dest / "evaluated.jsonl")
    truth = {
        k: v["ground_truth"]
        for k, v in json.loads(
            (base.parent / "data/private/labels.json").read_text()
        ).items()
    }
    g1 = read(base.parent / "results/G1.jsonl")
    assert len(g1) == len(truth) == 50 and sum(truth.values()) == 25
    for r in g1:
        assert r["ground_truth"] is None and r["group"] == "G1" and r["status"] == "ok"
        r["ground_truth"] = truth[r["sample_id"]]
        r["correct"] = int(r["prediction"] == r["ground_truth"])
    records = g1 + evaluated
    (dest / "all_evaluated.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in records)
    )
    valid = [r for r in records if r["status"] == "ok"]
    idx = {(r["sample_id"], r["run_id"], r["group"]): r for r in valid}
    assert len(idx) == len(valid) == 450
    stats = []
    for g in groups:
        sub = [r for r in valid if r["group"] == g]
        seconds = [r["execution_time"] for r in sub]
        ext = [
            idx[r["sample_id"], 1, "G1"]["execution_time"] if g in ("G3", "G5") else 0
            for r in sub
        ]
        tn, fp, fn, tp = [
            sum((r["ground_truth"], r["prediction"]) == (a, b) for r in sub)
            for a in (0, 1)
            for b in (0, 1)
        ]
        stats.append(
            {
                "group": g,
                "n": len(sub),
                "accuracy": mean(r["correct"] for r in sub),
                "precision": tp / (tp + fp) if tp + fp else None,
                "recall": tp / (tp + fn),
                "f1": 2 * tp / (2 * tp + fp + fn),
                "TP": tp,
                "FP": fp,
                "TN": tn,
                "FN": fn,
                "avg_input": mean(r["input_tokens"] for r in sub) if g != "G1" else None,
                "avg_output": mean(r["output_tokens"] for r in sub) if g != "G1" else None,
                "avg_tokens": mean(r["total_tokens"] for r in sub) if g != "G1" else None,
                "median_tokens": median(r["total_tokens"] for r in sub)
                if g != "G1"
                else None,
                "total_tokens": sum(r.get("total_tokens", 0) for r in sub),
                "avg_s": mean(seconds),
                "median_s": median(seconds),
                "sum_s": sum(seconds),
                "pipeline_s": mean(seconds) + mean(ext),
                "amortized_s": mean(seconds) + mean(ext) / 2,
                "repeat_flips": sum(
                    idx[k, 1, g]["prediction"] != idx[k, 2, g]["prediction"]
                    for k in truth
                )
                if g != "G1"
                else None,
            }
        )
    table(dest / "five_groups.csv", stats)
    pairs = [
        {k: v if k == "sample_id" else int(v) for k, v in r.items()}
        for r in load(dest / "pairs.csv")
    ]
    original = load(base.parent / "minimax/audit/missed_correct_predictions.csv")
    fixed = {(p["sample_id"], int(p["run_id"])) for p in original}
    focus = [p for p in pairs if p["truth"] == p["G1"] != p["G3"]]
    assert fixed == {(p["sample_id"], p["run_id"]) for p in focus} and len(focus) == 32
    assert all(p["G2"] == p["G3"] for p in focus)
    assert all(idx[p["sample_id"], 1, "G1"]["prediction"] == p["G1"] for p in pairs)
    assert len({p["sample_id"] for p in focus}) == 20
    cases = []
    for p in focus:
        row = p.copy()
        for g in ("G3", "G4", "G5"):
            r = idx[p["sample_id"], p["run_id"], g]
            row[g + "_correct"] = r["correct"]
            row[g + "_s"] = r["execution_time"]
            row[g + "_trace"] = r["trajectory_path"]
        cases.append(row)
    table(dest / "focus_32.csv", cases)
    by_id = []
    for uid in dict.fromkeys(p["sample_id"] for p in focus):
        s = [p for p in cases if p["sample_id"] == uid]
        row = {
            "sample_id": uid,
            "truth": s[0]["truth"],
            "original_errors": len(s),
            "failed_runs": ",".join(str(p["run_id"]) for p in s),
        }
        for g in ["G4", "G5"]:
            row[g + "_recovered"] = sum(p[g + "_correct"] for p in s)
            row[g + "_both_rounds_correct"] = int(
                all(idx[uid, j, g]["correct"] for j in (1, 2))
            )
        by_id.append(row)
    table(dest / "focus_20_functions.csv", by_id)
    split = []
    for label, sub in [
        ("all", focus),
        ("FN", [p for p in focus if p["truth"]]),
        ("FP", [p for p in focus if not p["truth"]]),
        ("round1", [p for p in focus if p["run_id"] == 1]),
        ("round2", [p for p in focus if p["run_id"] == 2]),
    ]:
        split.append(
            dict(
                scope=label,
                G4_correct=sum(p["G4"] == p["truth"] for p in sub),
                G5_correct=sum(p["G5"] == p["truth"] for p in sub),
                **transitions(sub, "G4", "G5"),
            )
        )
    table(dest / "focus_breakdown.csv", split)
    delta = []
    for label, sub in [
        ("all", pairs),
        ("G1_correct", [p for p in pairs if p["G1"] == p["truth"]]),
        ("G1_wrong", [p for p in pairs if p["G1"] != p["truth"]]),
        ("matched_only", [p for p in pairs if p["sample_id"] != "befa462781a16d45"]),
    ]:
        for a, b in [("G2", "G4"), ("G3", "G5"), ("G4", "G5")]:
            delta.append(
                dict(
                    scope=label,
                    before=a,
                    after=b,
                    **transitions(sub, a, b),
                    **(
                        interval(sub, a, b)
                        if label == "all"
                        else {
                            "clusters": None, "bootstrap_lower": None, "bootstrap_upper": None
                        }
                    ),
                )
            )
    table(dest / "paired_effects.csv", delta)
    return stats, split, by_id, delta


if __name__ == "__main__":
    for part in compute():
        print(part[:3])
