import csv, json
from statistics import mean
from common import base, read, save, digest
from agents import system, user, m


def table(name, data):
    with (base / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)


def evaluate():
    verified = json.loads((base / "private/verification.json").read_text())
    inputs = {r["sample_id"]: r for r in read(base / "inputs.jsonl")}
    labels = {r["sample_id"]: r for r in verified}
    assert len(inputs) == 4 and inputs.keys() == labels.keys()
    seen = set()
    results = []
    summary = []
    pairs = []
    predictions = {}
    for group in "ABC":
        valid = {}
        for r in read(base / (group + ".jsonl")):
            assert "label" not in r and "truth" not in r
            if r["status"] != "ok":
                continue
            k = r["sample_id"]
            assert k not in valid and r["group"] == group and r["prediction"] in (0, 1)
            assert (
                r["sha256"] == digest(inputs[k]["code"]) == labels[k]["official_hash"]
            )
            if group == "A":
                assert r["prediction"] == int(r["probabilities"][1] > 0.5)
                assert r["truncated"] == (r["tokens"] > 510)
            else:
                trace = base / r["trace"]
                assert trace not in seen
                seen.add(trace)
                tr = json.loads(trace.read_text(encoding="utf8"))
                req, raw = tr["request"], tr["response"]
                expected = user(
                    inputs[k]["code"],
                    "unavailable" if group == "B" else predictions["A"][k],
                )
                assert (
                    req["messages"]
                    == tr["messages"][:2]
                    == [
                        {"role": "system", "content": system},
                        {"role": "user", "content": expected},
                    ]
                )
                assert req["model"] == raw["model"] == "MiniMax-M4"
                assert (
                    req["temperature"] == 0.01
                    and req["reasoning_effort"] == "low"
                    and req["max_tokens"] == 4096
                )
                assert raw["choices"][0]["finish_reason"] == "stop" and tr["info"][
                    "submission"
                ].strip() == raw["choices"][0]["message"]["content"].strip() == str(
                    r["prediction"]
                )
                assert r["llm_calls"] == tr["info"]["model_stats"]["api_calls"] == 1
                assert (
                    r["input_tokens"] == raw["usage"]["prompt_tokens"]
                    and r["output_tokens"] == raw["usage"]["completion_tokens"]
                )
                assert r["total_tokens"] == r["input_tokens"] + r["output_tokens"]
            valid[k] = r
        assert valid.keys() == inputs.keys()
        predictions[group] = {k: r["prediction"] for k, r in valid.items()}
        sub = []
        for k, meta in labels.items():
            r = valid[k]
            truth = meta["label"]
            assert truth == int(meta["side"] == "introducing")
            sub.append(
                dict(
                    group=group,
                    sample_id=k,
                    project=meta["project"],
                    side=meta["side"],
                    truth=truth,
                    prediction=r["prediction"],
                    correct=int(r["prediction"] == truth),
                    linevul_tokens=r.get("tokens"),
                    omitted_fraction=r.get("omitted_fraction"),
                    input_tokens=r.get("input_tokens"),
                    output_tokens=r.get("output_tokens"),
                    total_tokens=r.get("total_tokens"),
                    seconds=r["seconds"],
                    trace=r.get("trace"),
                )
            )
        results.extend(sub)
        tp, fp, tn, fn = [
            sum((r["truth"], r["prediction"]) == (a, b) for r in sub)
            for a, b in [(1, 1), (0, 1), (0, 0), (1, 0)]
        ]
        paired = []
        for proj in sorted({r["project"] for r in sub}):
            pair = [r for r in sub if r["project"] == proj]
            assert [r["truth"] for r in pair] == [1, 0]
            paired.append(int(all(r["correct"] for r in pair)))
            pairs.append(
                dict(
                    group=group,
                    project=proj,
                    introducing=pair[0]["prediction"],
                    fixing=pair[1]["prediction"],
                    both_correct=paired[-1],
                )
            )
        summary.append(
            dict(
                group=group,
                accuracy=(tp + tn) / 4,
                f1=2 * tp / (2 * tp + fp + fn),
                pAcc=mean(paired),
                tp=tp,
                fp=fp,
                tn=tn,
                fn=fn,
                input_tokens=sum(r["input_tokens"] or 0 for r in sub),
                output_tokens=sum(r["output_tokens"] or 0 for r in sub),
                total_tokens=sum(r["total_tokens"] or 0 for r in sub),
                seconds=sum(r["seconds"] for r in sub),
                avg_seconds=mean(r["seconds"] for r in sub),
                linevul_truncated=sum(bool(r["omitted_fraction"]) for r in sub)
                if group == "A"
                else None,
            )
        )
    table("results.csv", results)
    table("metrics.csv", summary)
    table("pairs.csv", pairs)
    save(
        base / "checks.json",
        dict(
            verified_traces=len(seen),
            success=len(results),
            distinct_inputs=len(set(r["sha256"] for r in inputs.values())),
            metric_rows=summary,
        ),
    )
    print(summary)


if __name__ == "__main__":
    evaluate()
