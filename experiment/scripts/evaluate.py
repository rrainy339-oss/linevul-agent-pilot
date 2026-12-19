import csv
import json
import sys
from statistics import mean

from local_agent import task
from prepare_data import base, cfg, dump, read
from run import out, parse


def ratio(a, b):
    return a / b if b else None


def evaluate(n, source=base, normalize=None):
    samples = read(source / "data/samples.jsonl")[:n]
    codes = {x["sample_id"]: x["code"] for x in samples}
    assert len(codes) == len({"".join(x.split()) for x in codes.values()}) == n
    labels = json.loads((source / "data/private/labels.json").read_text())
    if n == 50:
        assert sum(labels[i]["ground_truth"] for i in codes) == 25
    folder = out / ("smoke" if n == 5 else "summary")
    folder.mkdir(exist_ok=True, parents=True)

    def table(name, rows, fields=None):
        with (folder / (name + ".csv")).open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            w = csv.DictWriter(f, fieldnames=fields or list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    records = []
    ok = {}
    paths = set()
    for g in ("G1", "G2", "G3"):
        inputs = source / "results" if g == "G1" else out
        for r in read(inputs / (g + ".jsonl")):
            i, k = r["sample_id"], r["run_id"]
            if i not in codes:
                continue
            assert (
                r["ground_truth"] is None and r["correct"] is None and r["group"] == g
            )
            r["ground_truth"] = labels[i]["ground_truth"]
            records.append(r)
            if r["status"] != "ok":
                continue
            assert (g, i, k) not in ok and r["prediction"] in (0, 1)
            ok[g, i, k] = r
            r["correct"] = int(r["ground_truth"] == r["prediction"])
            if g == "G1":
                assert k == 1 and r["prediction"] == int(r["probabilities"][1] > 0.5)
                continue
            assert k in (1, 2)
            p = base / r["trajectory_path"]
            assert p not in paths
            paths.add(p)
            tr = json.loads(p.read_text())
            q = tr["request"]
            raw = tr["response"]
            assert tr["info"]["mini_version"] == "3.1.0"
            assert tr["info"]["exit_status"] == "Submitted"
            if normalize:
                raw = normalize(q, raw, r)
            else:
                assert q["options"]["temperature"] == cfg["temperature"]
                assert q["options"]["seed"] == cfg["seed"]
            assert raw["message"]["content"] == tr["messages"][2]["content"]
            assert q["model"] == cfg["model"] == r["model_name"]
            hint = ok["G1", i, 1]["prediction"] if g == "G3" else None
            expected = [
                {"role": "system", "content": cfg["system"]},
                {"role": "user", "content": task(codes[i], hint)},
            ]
            assert q["messages"] == expected == tr["messages"][:2]
            assert [m["role"] for m in tr["messages"]] == [
                "system",
                "user",
                "assistant",
                "exit",
            ]
            assert parse(raw) == r["prediction"] == int(tr["info"]["submission"])
            assert (
                r["llm_calls"] == tr["info"]["model_stats"]["api_calls"] == 1
                and r["tool_calls"] == 0
            )
            assert (
                r["input_tokens"] == raw["prompt_eval_count"] > 0
                and r["output_tokens"] == raw["eval_count"] > 0
            )
            settings = {a: b for a, b in q.items() if a != "messages"}
            if len(paths) == 1:
                reference = settings
            assert settings == reference
    for filename, rows in [
        ("evaluated", records),
        ("failures", [r for r in records if r["status"] != "ok"]),
    ]:
        (folder / (filename + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in rows)
        )
    metrics = []
    costs = []
    matrices = []
    for g in ("G1", "G2", "G3"):
        for k in ["all"] if g == "G1" else [1, 2, "all"]:
            rows = [r for (a, i, b), r in ok.items() if a == g and k in (b, "all")]

            def avg(key, rows=rows):
                return (
                    mean(r[key] for r in rows)
                    if rows and rows[0][key] is not None
                    else None
                )

            tn, fp, fn, tp = [
                sum((r["ground_truth"], r["prediction"]) == (y, z) for r in rows)
                for y in range(2)
                for z in range(2)
            ]
            head = {
                "group": g,
                "run": k,
                "n": len(rows),
                "expected": n * (2 if k == "all" and g != "G1" else 1),
            }
            metrics.append(
                dict(
                    **head,
                    accuracy=ratio(tp + tn, len(rows)),
                    precision=ratio(tp, tp + fp),
                    recall=ratio(tp, tp + fn),
                    f1=ratio(2 * tp, 2 * tp + fp + fn),
                    TP=tp,
                    FP=fp,
                    TN=tn,
                    FN=fn,
                )
            )
            for y, a, b in [(0, tn, fp), (1, fn, tp)]:
                matrices.append(
                    {"group": g, "run": k, "truth": y, "pred0": a, "pred1": b}
                )
            extra = (
                mean(ok["G1", r["sample_id"], 1]["execution_time"] for r in rows)
                if g == "G3" and rows
                else 0
            )
            costs.append(
                dict(
                    **head,
                    input_tokens=avg("input_tokens"),
                    output_tokens=avg("output_tokens"),
                    total_tokens=avg("input_tokens") + avg("output_tokens")
                    if rows and g != "G1"
                    else None,
                    llm_calls=avg("llm_calls"),
                    tool_calls=avg("tool_calls"),
                    execution_s=avg("execution_time"),
                    pipeline_s=(avg("execution_time") + extra) if rows else None,
                    amortized_s=(avg("execution_time") + extra / 2) if rows else None,
                    agent_api_cost=avg("cost"),
                    total_api_cost=avg("cost"),
                )
            )
    table("classification", metrics)
    table("efficiency", costs)
    table("confusion", matrices)
    pairs = []
    for i in codes:
        for k in [1, 2]:
            if not all((g, i, j) in ok for g, j in [("G1", 1), ("G2", k), ("G3", k)]):
                continue
            a, b, c = ok["G1", i, 1], ok["G2", i, k], ok["G3", i, k]
            pairs.append(
                {
                    "sample_id": i,
                    "run_id": k,
                    "truth": a["ground_truth"],
                    "g1": a["prediction"],
                    "g2": b["prediction"],
                    "g3": c["prediction"],
                    "g1_correct": a["correct"],
                    "g2_correct": b["correct"],
                    "g3_correct": c["correct"],
                    "change": c["correct"] - b["correct"],
                }
            )
    if pairs:
        table("pairs", pairs)
        table("changes", [r for r in pairs if r["change"]], list(pairs[0]))
    impact = []
    for k in ["all", 1, 2]:
        for z in ["all", 1, 0]:
            rows = [
                r
                for r in pairs
                if k in ("all", r["run_id"]) and z in ("all", r["g1_correct"])
            ]
            m = len(rows)

            def rate(key, rows=rows, m=m):
                return ratio(sum(r[key] for r in rows), m)

            ww, wc, cw, cc = [
                sum((r["g2_correct"], r["g3_correct"]) == (y, v) for r in rows)
                for y in range(2)
                for v in range(2)
            ]
            impact.append(
                {
                    "run": k,
                    "g1_correct": z,
                    "n": m,
                    "CC": cc,
                    "WC": wc,
                    "CW": cw,
                    "WW": ww,
                    "g2_accuracy": rate("g2_correct"),
                    "g3_accuracy": rate("g3_correct"),
                    "delta": rate("change"),
                    "improved": ratio(wc, m),
                    "harmed": ratio(cw, m),
                    "repair_given_wrong": ratio(wc, wc + ww),
                    "loss_given_correct": ratio(cw, cw + cc),
                    "agreement_g2": ratio(sum(r["g1"] == r["g2"] for r in rows), m),
                    "agreement_g3": ratio(sum(r["g1"] == r["g3"] for r in rows), m),
                }
            )
    table("impact", impact)
    stats = {
        "changed_ids": len({r["sample_id"] for r in pairs if r["change"]}),
        "repeat_disagreements": {
            g: sum(
                ok[g, i, 1]["prediction"] != ok[g, i, 2]["prediction"]
                for i in codes
                if (g, i, 1) in ok and (g, i, 2) in ok
            )
            for g in ("G2", "G3")
        },
        "success": len(ok),
        "failures": len(records) - len(ok),
        "expected": n * 5,
        "paired": len(pairs),
        "trajectories": len(paths),
        "truncated": sum(r.get("truncated", False) for r in ok.values()),
        "seconds": sum(r["execution_time"] for r in records),
        "tokens": sum(
            (r["input_tokens"] or 0) + (r["output_tokens"] or 0) for r in records
        ),
    }
    print(stats)
    dump(folder / "checks.json", stats)
    if len(ok) != 5 * n:
        raise SystemExit("Incomplete, see failures and expected counts")
    if n == 5 and normalize is None:
        dump(
            folder / "forecast50.json",
            {
                "seconds": stats["seconds"] * 10,
                "tokens": stats["tokens"] * 10,
                "api_cost": 0,
            },
        )


if __name__ == "__main__":
    evaluate(int(sys.argv[1]))
