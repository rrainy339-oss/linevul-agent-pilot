from common import base, read, digest, append, save
import time, yaml, json, sys
import minimax_run as m

# Reuse the provider adapter with a separate output and settlement directory.
m.dest = base
m.pending = base / "private/unsettled.json"
system = yaml.safe_load((base / "prompt.yaml").read_text(encoding="utf8"))["system"]


def user(text, hint):
    return f"<function>\n{text}\n</function>\nClassifier estimate: {hint}"


def run():
    inputs = read(base / "inputs.jsonl")
    assert len(inputs) == 4 and len(set(x["sample_id"] for x in inputs)) == 4
    preds = {
        r["sample_id"]: r["prediction"]
        for r in read(base / "A.jsonl")
        if r["status"] == "ok"
    }
    lock = dict(
        system=system, settings=m.settings, hashes=[x["sha256"] for x in inputs]
    )
    cache = base / "config.json"
    if cache.exists():
        assert json.loads(cache.read_text()) == lock
    else:
        save(cache, lock)
    for block in (0, 1):
        for i, x in enumerate(inputs):
            g = ["B", "C"][(i + block) % 2]
            uid = x["sample_id"]
            assert x["sha256"] == digest(x["code"])
            if g == "C" and uid not in preds:
                continue
            hint = "unavailable" if g == "B" else preds[uid]
            message = user(x["code"], hint)
            path = base / (g + ".jsonl")
            if any(
                r["sample_id"] == uid
                and r["sha256"] == x["sha256"]
                and r["status"] == "ok"
                and r["request_hash"] == digest(message)
                for r in read(path)
            ):
                continue
            agent = m.DefaultAgent(
                m.M4(),
                m.Closed(),
                system_template=system,
                instance_template="{{ task }}",
                step_limit=1,
                wall_time_limit_seconds=m.cfg["timeout"],
                context={"context_class": "full"},
            )
            trace = base / "traces" / f"{uid}-{g}-{time.time_ns()}.json"
            row = dict(
                group=g,
                sample_id=uid,
                sha256=x["sha256"],
                request_hash=digest(message),
                status="ok",
                trace=trace.relative_to(base).as_posix(),
                prediction=None,
            )
            t = time.perf_counter()
            try:
                value = agent.run(message)["submission"].strip()
                data = agent.model.raw
                u = data["usage"]
                row.update(
                    input_tokens=u["prompt_tokens"],
                    output_tokens=u["completion_tokens"],
                    total_tokens=u["total_tokens"],
                    cached_tokens=(u.get("prompt_tokens_details") or {}).get(
                        "cached_tokens", 0
                    ),
                    finish=data["choices"][0]["finish_reason"],
                )
                assert data["model"] == m.cfg["model"]
                if value not in ("0", "1") or row["finish"] != "stop":
                    raise ValueError("invalid classification")
                row["prediction"] = int(value)
            except Exception as exc:
                row.update(status="error", error_type=type(exc).__name__)
            row["seconds"] = time.perf_counter() - t
            row["llm_calls"] = agent.n_calls
            agent.save(trace)
            append(path, row)
            print(g, uid, row["status"], row.get("total_tokens"), flush=True)
            if "total_tokens" in row:
                m.pending.unlink()
            else:
                raise SystemExit("Check provider settlement before retry")


if __name__ == "__main__":
    run()
