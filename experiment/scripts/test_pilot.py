"""Regression tests. No live model calls and no generated benchmark observations."""

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluate import evaluate
from local_agent import make, task
from prepare_data import base, cfg, home, read
from run import agents, line, parse


class Tests(unittest.TestCase):
    def test_parse_and_reject(self):
        for value in ["0", "1", "01", "0.5", "1 or 0", "", "True"]:
            raw = {
                "model": cfg["model"],
                "done_reason": "stop",
                "message": {"content": value},
            }
            if value in ("0", "1"):
                self.assertEqual(parse(raw), int(value))
            else:
                with self.assertRaises(ValueError):
                    parse(raw)
        raw["message"]["content"] = "0"
        raw["done_reason"] = "length"
        with self.assertRaises(ValueError):
            parse(raw)

    def test_isolation(self):
        a, b = make(), make()
        a.messages.append({"role": "user", "content": "marker"})
        self.assertEqual(b.messages, [])
        self.assertIsNot(a.env, b.env)
        self.assertIsNot(a.model, b.model)
        self.assertEqual(a.config, b.config)
        self.assertEqual(task("x", None), cfg["task"] + "\nx")
        self.assertEqual(
            task("x", 0), task("x", None) + "\nExternal classifier prediction: 0"
        )
        with self.assertRaises(RuntimeError):
            a.env.execute({})

    def test_resume(self):
        samples = read(base / "data/samples.jsonl")[:5]
        with (
            patch("linevul_cpu.load", side_effect=AssertionError),
            patch("local_agent.server", side_effect=AssertionError),
        ):
            line(samples)
            agents(samples)

    def test_smoke(self):
        evaluate(5)

    def test_samples(self):
        rows = read(base / "data/samples.jsonl")
        self.assertEqual(len(rows), 50)
        for row in rows:
            self.assertEqual(set(row), {"sample_id", "code"})
            self.assertEqual(
                row["sample_id"], hashlib.sha256(row["code"].encode()).hexdigest()[:16]
            )
            self.assertNotRegex(
                row["code"], r"(?i)//|/\*|\*/|cve|cwe|vuln|ground.truth"
            )

    def test_reproduce_sampling(self):
        with tempfile.TemporaryDirectory(dir=base) as d:
            subprocess.run(
                [sys.executable, str(home / "scripts/prepare_data.py")],
                env=dict(os.environ, PILOT_OUTPUT=d),
                check=True,
            )
            for name in ("data/samples.jsonl", "data/private/labels.json"):
                self.assertEqual(
                    (Path(d) / name).read_bytes(), (base / name).read_bytes()
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
