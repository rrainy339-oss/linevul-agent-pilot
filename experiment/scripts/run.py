import sys
import time

from prepare_data import append, base, cfg, read

out = base / "results"


def record(x, g, n):
    return {
        "sample_id": x["sample_id"],
        "group": g,
        "run_id": n,
        "model_name": "LineVul-12heads" if g == "G1" else cfg["model"],
        "prediction": None,
        "ground_truth": None,
        "correct": None,
        "input_tokens": None,
        "output_tokens": None,
        "llm_calls": 0,
        "tool_calls": 0,
        "execution_time": None,
        "cost": 0,
        "trajectory_path": "",
        "status": "ok",
        "error_message": None,
    }


def finish(row, start, e=None):
    if e:
        row.update(
            status="timeout"
            if "timeout" in type(e).__name__.lower()
            else "format_error"
            if isinstance(e, ValueError)
            else "error",
            error_message=repr(e),
            prediction=None,
        )
    row["execution_time"] = time.perf_counter() - start
    append(out / (row["group"] + ".jsonl"), row)
    print(
        row["group"],
        row["run_id"],
        row["sample_id"],
        row["status"],
        round(row["execution_time"], 2),
        row["error_message"],
        flush=True,
    )


def done(g):
    return {
        (r["sample_id"], r["run_id"]): r
        for r in read(out / (g + ".jsonl"))
        if r["status"] == "ok"
    }


def line(samples):
    from linevul_cpu import load

    saved = done("G1")
    pending = [x for x in samples if (x["sample_id"], 1) not in saved]
    if not pending:
        return
    predict = load()
    for x in pending:
        row = record(x, "G1", 1)
        t = time.perf_counter()
        try:
            row.update(predict(x["code"]))
        except Exception as e:  # noqa: BLE001 - preserve failed attempts for evaluation
            finish(row, t, e)
        else:
            finish(row, t)


if __name__ == "__main__" and sys.argv[1] == "line":
    line(read(base / "data/samples.jsonl")[: int(sys.argv[2])])


def parse(raw):
    value = raw["message"]["content"].strip()
    if (
        value not in ("0", "1")
        or raw["done_reason"] != "stop"
        or raw["model"] != cfg["model"]
    ):
        raise ValueError("Invalid submission or model")
    return int(value)


def agents(samples):
    from local_agent import make, server, task

    saved = {g: done(g) for g in ("G1", "G2", "G3")}
    jobs = []
    for j in range(4):
        for i, x in enumerate(samples):
            g = "G" + str(2 + (i + j) % 2)
            n = 1 + j // 2
            if (x["sample_id"], n) not in saved[g]:
                jobs.append((x, g, n))
    if not jobs:
        return
    with server():
        for x, g, n in jobs:
            uid = x["sample_id"]
            row = record(x, g, n)
            path = base / "trajectories" / f"{uid}-{g}-{n}-{time.time_ns()}.json"
            row["trajectory_path"] = path.relative_to(base).as_posix()
            agent = make()
            t = time.perf_counter()
            err = None
            try:
                hint = saved["G1"][uid, 1]["prediction"] if g == "G3" else None
                result = agent.run(task(x["code"], hint))
                raw = agent.model.raw
                row.update(
                    input_tokens=raw["prompt_eval_count"],
                    output_tokens=raw["eval_count"],
                )
                row["prediction"] = parse(raw)
                assert result["submission"] == raw["message"]["content"]
            except Exception as e:  # noqa: BLE001 - save the trace before propagating
                err = e
            row["llm_calls"] = agent.n_calls
            agent.save(path)
            finish(row, t, err)
            if err and not isinstance(err, ValueError):
                raise err


if __name__ == "__main__" and sys.argv[1] == "agent":
    agents(read(base / "data/samples.jsonl")[: int(sys.argv[2])])
