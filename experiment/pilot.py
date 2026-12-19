"""Run in child processes so PyTorch releases CPU memory before Ollama starts."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

home = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument(
    "--fresh", action="store_true", help="Create a separate dated output directory"
)
parser.add_argument("--smoke", action="store_true")
parser.add_argument("--output", type=Path, help="Resume a previous fresh run")
args = parser.parse_args()
if args.fresh and args.output:
    parser.error("Choose either --fresh or --output")
if args.fresh:
    from datetime import datetime

    args.output = home / "replications" / datetime.now().strftime("%Y%m%d-%H%M%S")
    args.output.mkdir(parents=True)
if args.output:
    os.environ["PILOT_OUTPUT"] = str(args.output.resolve())
    if not args.output.is_dir():
        parser.error("Output directory does not exist")
target = Path(os.environ.get("PILOT_OUTPUT", home))
print(target, flush=True)


def run(script, *args):
    subprocess.run(
        [sys.executable, "-u", str(home / "scripts" / script), *args], check=True
    )


if not (target / "data/samples.jsonl").exists():
    run("prepare_data.py")
paths = [
    home / "configs/experiment.yaml",
    target / "data/samples.jsonl",
    target / "data/private/labels.json",
    home.parent / "sha256.json",
]
signature = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
lock = target / "manifest.json"
if lock.exists() and json.loads(lock.read_text()) != signature:
    raise SystemExit("Input or config changed. Use --fresh for another experiment.")
lock.write_text(json.dumps(signature, indent=2))
for size in ["5"] if args.smoke else ["5", "50"]:
    run("run.py", "line", size)
    run("run.py", "agent", size)
    run("evaluate.py", size)
if not args.smoke:
    run("report.py")
