import csv
import hashlib
import sys


from minimax_run import cfg, dest, manifest, price, read, root
from prepare_data import dump

# Load after selecting the isolated output directory.
from evaluate import evaluate


def normalize(q, raw, r):
    assert (
        q["temperature"] == cfg["temperature"] and q["max_tokens"] == cfg["max_tokens"]
    )
    assert q["reasoning_effort"] == cfg["reasoning_effort"]
    u = raw["usage"]
    assert u["total_tokens"] == u["prompt_tokens"] + u["completion_tokens"]
    assert r["cost"] == price(
        u["prompt_tokens"], u["completion_tokens"], r["cached_tokens"]
    )
    choice = raw["choices"][0]
    return {
        "message": choice["message"],
        "model": raw["model"],
        "done_reason": choice["finish_reason"],
        "prompt_eval_count": u["prompt_tokens"],
        "eval_count": u["completion_tokens"],
    }


def summary(n):
    assert (
        hashlib.sha256((root / "data/private/labels.json").read_bytes()).hexdigest()
        == manifest["labels.json"]
    )
    evaluate(n, root, normalize)
    sub = "smoke" if n == 5 else "summary"
    folder = dest / "results" / sub
    comparisons = []
    for directory in [root, dest]:
        records = read(directory / "results" / sub / "evaluated.jsonl")
        for g in ("G2", "G3"):
            rows = [r for r in records if r["group"] == g and r["status"] == "ok"]
            for k in [1, 2, "all"]:
                part = [r for r in rows if k in ("all", r["run_id"])]
                pos = sum(r["prediction"] for r in part)
                comparisons.append(
                    {
                        "model": part[0]["model_name"],
                        "group": g,
                        "run": k,
                        "n": len(part),
                        "positive": pos,
                        "negative": len(part) - pos,
                        "actual_positive": sum(r["ground_truth"] for r in part),
                        "accuracy": sum(r["correct"] for r in part) / len(part),
                        "cost_cny": sum(r["cost"] for r in part),
                    }
                )
    with (folder / "comparison.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(comparisons[0]))
        w.writeheader()
        w.writerows(comparisons)
    attempts = [r for r in records if r["group"] != "G1"]
    a, b, c = [
        sum(r[key] or 0 for r in attempts if key in r)
        for key in ("input_tokens", "output_tokens", "cached_tokens")
    ]
    spent = price(a, b, c)
    totals = {
        "input_tokens": a,
        "output_tokens": b,
        "cached_tokens": c,
        "known_cost_cny": spent,
        "unpriced_attempts": sum(r["cost"] is None for r in attempts),
        "elapsed_s": sum(r["execution_time"] for r in attempts),
    }
    if n == 5:
        totals.update(
            full_cny=round(10 * spent, 6),
            remaining_cny=round(9 * spent, 6),
            full_without_cache_cny=round(10 * price(a, b, 0), 6),
            remaining_calls=180,
        )
    dump(folder / "budget.json", totals)
    print(totals)


if __name__ == "__main__":
    summary(int(sys.argv[1]))
