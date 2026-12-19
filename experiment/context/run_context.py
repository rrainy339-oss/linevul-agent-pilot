import json
import sys
import time

import yaml

from prepare import base, samples, verify

sys.path.insert(0, str(base.parent / "scripts"))
import minimax_run as m
from local_agent import Closed, DefaultAgent
from prepare_data import append, read

system = yaml.safe_load((base / "prompt.yaml").read_text(encoding="utf8"))["system"]
out = base / "results"
pending = base / "pending.json"


def request(k, g):
    status, text = verify(k)
    if not text:
        raise ValueError(status)
    hint = m.pred[k] if g == "G5" else "unavailable"
    return f"<function>\n{samples[k]}\n</function>\n<source_file>\n{text}\n</source_file>\nClassifier estimate: {hint}"


def run(n):
    assert n in [5, 50]
    ids = list(samples)[:n]
    assert ids == [x["sample_id"] for x in m.samples[:n]]
    if n == 50:
        assert (out / "smoke/checks.json").exists()
    saved = {
        (r["group"], r["sample_id"], r["run_id"])
        for g in ["G4", "G5"]
        for r in read(out / (g + ".jsonl"))
        if r["status"] == "ok"
    }
    for j in range(4):
        for i, k in enumerate(ids):
            g = "G" + str(4 + (i + j) % 2)
            rep = 1 + j // 2
            if (g, k, rep) in saved:
                continue
            message = request(k, g)

            def check(messages, message=message, k=k, g=g, rep=rep):
                assert messages == [
                    {"role": "system", "content": system},
                    {"role": "user", "content": message},
                ]
                with pending.open("x") as f:
                    json.dump([k, g, rep], f)

            m.authorize = check
            agent = DefaultAgent(
                m.M4(),
                Closed(),
                system_template=system,
                instance_template="{{ task }}",
                step_limit=1,
                wall_time_limit_seconds=m.cfg["timeout"],
                context={"context_class": "full"},
            )
            path = base / "trajectories" / f"{k}-{g}-{rep}-{time.time_ns()}.json"
            row = m.record({"sample_id": k}, g, rep)
            row.update(cost=None, trajectory_path=path.relative_to(base).as_posix())
            t = time.perf_counter()
            error = None
            try:
                val = agent.run(message)["submission"].strip()
                raw = agent.model.raw
                u = raw["usage"]
                a, b = u["prompt_tokens"], u["completion_tokens"]
                c = (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
                row.update(
                    input_tokens=a,
                    output_tokens=b,
                    cached_tokens=c,
                    cost=m.price(a, b, c),
                )
                if (
                    raw["model"] != m.cfg["model"]
                    or raw["choices"][0]["finish_reason"] != "stop"
                    or val not in ("0", "1")
                ):
                    raise ValueError("invalid response")
                row["prediction"] = int(val)
            except Exception as e:  # noqa: BLE001 - save failed attempts before propagating
                error = e
                row.update(
                    status="timeout"
                    if "timeout" in type(e).__name__.lower()
                    else "format_error"
                    if isinstance(e, ValueError)
                    else "error",
                    error_message=repr(e),
                )
            row["llm_calls"] = agent.n_calls
            agent.save(path)
            row["execution_time"] = time.perf_counter() - t
            append(out / (g + ".jsonl"), row)
            print(
                g,
                rep,
                k,
                row["status"],
                row["input_tokens"],
                row["output_tokens"],
                flush=True,
            )
            if row["cost"] is not None:
                pending.unlink()
            if error:
                raise error


if __name__ == "__main__":
    run(int(sys.argv[1]))
