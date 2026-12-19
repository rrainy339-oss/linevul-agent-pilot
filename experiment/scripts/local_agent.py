import os
import subprocess
import sys
import time
from contextlib import contextmanager

import requests
from prepare_data import base, cfg, home

sys.path.insert(0, str(home / "vendor"))
os.environ.update(MSWEA_GLOBAL_CONFIG_DIR=str(base / "local"), MSWEA_SILENT_STARTUP="1")
from minisweagent.agents.default import DefaultAgent
from minisweagent.exceptions import Submitted

host = "127.0.0.1:11557"
url = "http://" + host + "/api/"


@contextmanager
def server():
    with (base / "server.log").open("a") as log:
        proc = subprocess.Popen(
            ["ollama", "serve"],
            env=dict(
                os.environ,
                OLLAMA_HOST=host,
                OLLAMA_MODELS=str(home / "models"),
                OLLAMA_NO_CLOUD="1",
                OLLAMA_NUM_PARALLEL="1",
            ),
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            with requests.Session() as s:
                s.trust_env = False
                for _ in range(30):
                    if proc.poll() is not None:
                        raise RuntimeError("Check server.log")
                    try:
                        tags = s.get(url + "tags", timeout=2).json()["models"]
                        break
                    except requests.RequestException:
                        time.sleep(0.5)
                else:
                    raise RuntimeError("Ollama unavailable")
                item = next(t for t in tags if t["name"] == cfg["model"])
                print(item, flush=True)
                if cfg.get("digest") and item["digest"] != cfg["digest"]:
                    raise ValueError("model changed")
                yield
        finally:
            proc.terminate()
            proc.wait()


class Closed:
    def get_template_vars(self):
        return {}

    def serialize(self):
        return {}

    def execute(self, *args):
        raise RuntimeError("No tools")


class Local(Closed):
    raw = None

    def format_message(self, **kw):
        return kw

    def query(self, messages):
        assert [m["role"] for m in messages] == ["system", "user"]
        self.payload = {
            "model": cfg["model"],
            "messages": messages.copy(),
            "stream": False,
            "format": {"type": "integer", "enum": [0, 1]},
            "options": {
                "temperature": cfg["temperature"],
                "seed": cfg["seed"],
                "num_ctx": 2048,
                "num_predict": 6,
                "num_thread": 4,
            },
        }
        with requests.Session() as s:
            s.trust_env = False
            r = s.post(
                url + "chat",
                json=self.payload,
                timeout=cfg["timeout"],
                allow_redirects=False,
            )
            self.raw = r.json()
            r.raise_for_status()
        return {"role": "assistant", "content": self.raw["message"]["content"]}

    def format_observation_messages(self, message, *args):
        raise Submitted(
            {
                "role": "exit",
                "content": "Submitted",
                "extra": {"exit_status": "Submitted", "submission": message["content"]},
            }
        )

    def serialize(self):
        return {"request": getattr(self, "payload", None), "response": self.raw}


def task(code, hint):
    return (
        cfg["task"]
        + "\n"
        + code
        + ("" if hint is None else "\nExternal classifier prediction: " + str(hint))
    )


def make():
    return DefaultAgent(
        Local(),
        Closed(),
        system_template=cfg["system"],
        instance_template="{{ task }}",
        step_limit=1,
        wall_time_limit_seconds=cfg["timeout"],
        context={"context_class": "full"},
    )


if __name__ == "__main__":
    with server():
        ag = make()
        print(ag.run(task("int f(void){return 1;}", None)), ag.model.raw)
