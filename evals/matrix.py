"""The full experiment matrix from PLAN.md, one experiment at a time. Safe to stop and restart.

  python -m evals.matrix            # run everything that is still missing
  python -m evals.matrix --list     # show the experiments and progress
"""
import argparse
import os
import subprocess
import sys

from evals import cases as case_files
from evals.runner import RESULTS

PRIMARY = "qwen3:4b-instruct-2507-q4_K_M"
SECOND = "qwen2.5:3b"

# These experiments study the earlier free tool loop (see ADR-13), so they keep that mode.
LOOP = {"AGENT_MODE": "single"}
# name -> (model, split, runs, environment changes)
EXPERIMENTS = {
    "model-qwen3": (PRIMARY, "all", 5, LOOP),
    "model-qwen25": (SECOND, "all", 5, LOOP),
    "ablation-reviewer": (PRIMARY, "heldout", 5, {"AGENT_MODE": "reviewer"}),
    "exemplars-off": (PRIMARY, "heldout", 5, {**LOOP, "EXEMPLARS": "0"}),
    "router-all-tools": (PRIMARY, "dev", 5, {**LOOP, "TOOL_MODE": "all"}),
}


def progress(name: str, split: str, runs: int) -> str:
    raw = RESULTS / name / "raw.jsonl"
    done = len(raw.read_text(encoding="utf-8").splitlines()) if raw.exists() else 0
    return f"{done}/{len(case_files.load(split)) * runs}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    for name, (model, split, runs, changes) in EXPERIMENTS.items():
        if args.only and name not in args.only:
            continue
        print(f"== {name}: {model}, {split}, {runs} runs, {changes or 'default settings'}; "
              f"done {progress(name, split, runs)}", flush=True)
        if args.list:
            continue
        command = [sys.executable, "-m", "evals.runner", "--name", name, "--model", model, "--split", split,
                   "--runs", str(runs)]
        if subprocess.run(command, env={**os.environ, **changes}).returncode:
            sys.exit(f"{name} stopped with an error; fix it and run this command again")


if __name__ == "__main__":
    main()
