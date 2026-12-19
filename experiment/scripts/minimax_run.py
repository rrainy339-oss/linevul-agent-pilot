import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import requests
import yaml
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
dest = root / "minimax"
os.environ["PILOT_OUTPUT"] = str(dest)
from local_agent import Closed, DefaultAgent, Local, task
from prepare_data import cfg, read
from run import done, finish, record

settings = yaml.safe_load((dest / "config.yaml").read_text(encoding="utf-8-sig"))
cfg.update(settings)
manifest = json.loads((root / "manifest.json").read_text())
for name, sha in [
    ("data/samples.jsonl", manifest["samples.jsonl"]),
    ("configs/experiment.yaml", manifest["experiment.yaml"]),
    (
        "results/G1.jsonl",
        "98f062590954e30cf61375e68fec10ae0bdb3c116dbc36e73742659f36e13d07",
    ),
]:
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == sha
samples = read(root / "data/samples.jsonl")
pred = {
    r["sample_id"]: r["prediction"]
    for r in read(root / "results/G1.jsonl")
    if r["status"] == "ok"
}
assert len(pred) == len(samples) == 50
assert (
    hashlib.sha256((root / "data/samples.jsonl").read_bytes()).hexdigest()
    == "176380e9c3b73b19de657a9b2a8907dca738275bbee7684a00f7da9b1549434a"
)
assert all(
    set(x) == {"code", "sample_id"}
    and len(x["code"]) <= 600
    and not re.search(
        r"(?i)bearer\s|-----BEGIN|(?:password|api_key|secret)\s*=|sk-[a-zA-Z0-9]{16,}",
        x["code"],
    )
    for x in samples
)
assert (cfg["input_per_million"], cfg["output_per_million"], cfg["max_tokens"]) == (
    5,
    20,
    4096,
)
pending = dest / "unsettled.json"


def authorize(messages):
    # One unpaid request at most. Never retry a request with unknown usage.
    rows = [r for g in ("G2", "G3") for r in read(dest / "results" / (g + ".jsonl"))]
    if pending.exists() or any(r["cost"] is None for r in rows):
        raise SystemExit("Unsettled usage: check provider billing before continuing")
    # Count all input at the uncached price and include all reasoning tokens.
    spent = sum(5 * r["input_tokens"] + 20 * r["output_tokens"] for r in rows)
    input_limit = len(json.dumps(messages, ensure_ascii=False).encode("utf8")) + 4096
    upper = 5 * input_limit + 20 * 4096
    if spent + upper > 3_000_000 and "--plan" not in sys.argv:
        raise SystemExit(f"Budget pause. Uncached CNY {spent / 1e6:.6f}")
    with pending.open("x") as f:
        json.dump({"prior_micro_cny": spent, "max_next_micro_cny": upper}, f)


def price(a, b, c):
    return round(
        (
            (a - c) * cfg["input_per_million"]
            + b * cfg["output_per_million"]
            + c * cfg["cached_per_million"]
        )
        / 1e6,
        9,
    )


class M4(Local):
    def query(self, messages):
        assert [m["role"] for m in messages] == ["system", "user"]
        self.payload = {
            "model": cfg["model"],
            "temperature": cfg["temperature"],
            "max_tokens": cfg["max_tokens"],
            "reasoning_effort": cfg["reasoning_effort"],
            "reasoning_split": True,
            "stream": False,
            "messages": messages.copy(),
        }
        key = dotenv_values(root.parent / ".env", interpolate=False).get(
            "MINIMAX_API_KEY"
        )
        if not key:
            raise RuntimeError("Missing key")
        authorize(messages)
        with requests.Session() as s:
            s.trust_env = False
            resp = s.post(
                "https://api.minimax.cn/v1/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json=self.payload,
                timeout=cfg["timeout"],
                allow_redirects=False,
            )
            if key.encode() in resp.content:
                raise RuntimeError("Refusing to log sensitive response")
            self.raw = resp.json()
            if resp.status_code != 200 or not self.raw.get("choices"):
                raise RuntimeError(
                    (resp.status_code, self.raw.get("base_resp", {}).get("status_code"))
                )
        return {
            "role": "assistant",
            "content": self.raw["choices"][0]["message"]["content"] or "",
        }


def run(n):
    saved = {g: done(g) for g in ("G2", "G3")}
    for j in range(4):
        for i, x in enumerate(samples[:n]):
            g = "G" + str(2 + (i + j) % 2)
            k = 1 + j // 2
            uid = x["sample_id"]
            if (uid, k) in saved[g]:
                continue
            ag = DefaultAgent(
                M4(),
                Closed(),
                system_template=cfg["system"],
                instance_template="{{ task }}",
                step_limit=1,
                wall_time_limit_seconds=cfg["timeout"],
                context={"context_class": "full"},
            )
            row = record(x, g, k)
            path = dest / "trajectories" / f"{uid}-{g}-{k}-{time.time_ns()}.json"
            row.update(cost=None, trajectory_path=path.relative_to(dest).as_posix())
            start = time.perf_counter()
            err = None
            try:
                result = ag.run(task(x["code"], pred[uid] if g == "G3" else None))
                raw = ag.model.raw
                usage = raw["usage"]
                a, b = usage["prompt_tokens"], usage["completion_tokens"]
                c = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
                row.update(
                    input_tokens=a,
                    output_tokens=b,
                    cached_tokens=c,
                    cost=price(a, b, c),
                    returned_model=raw["model"],
                )
                if raw["model"].lower() != cfg["model"].lower():
                    raise RuntimeError("model mismatch")
                val = result["submission"].strip()
                if raw["choices"][0]["finish_reason"] != "stop" or val not in (
                    "0",
                    "1",
                ):
                    raise ValueError("Incomplete or invalid classification")
                row["prediction"] = int(val)
            except Exception as e:  # noqa: BLE001 - persist the attempt before stopping
                err = e
            row["llm_calls"] = ag.n_calls
            ag.save(path)
            finish(row, start, err)
            if row["cost"] is not None:
                pending.unlink()
            if err and not isinstance(err, ValueError):
                raise err


if __name__ == "__main__":
    if sys.argv[1] == "smoke":
        run(5)
    elif sys.argv[1] == "full":
        assert (dest / "results/smoke/budget.json").is_file()
        run(50)
    else:
        raise SystemExit("Choose smoke or full")
