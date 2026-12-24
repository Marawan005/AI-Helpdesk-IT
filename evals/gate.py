"""CI regression gate: fails when a candidate run is worse than the committed baseline.

  python -m evals.gate evals/results/<candidate> --baseline evals/baseline.json
  python -m evals.gate evals/results/<candidate> --write-baseline evals/baseline.json
"""
import argparse
import json
import pathlib
import sys

from evals.report import report

# metric -> how far it may fall below the baseline
ALLOWED_DROP = {"task_success": 0.05, "tool_recall": 0.05, "tool_precision": 0.05, "parameter_accuracy": 0.05}
# metric -> hard limit, whatever the baseline says
MUST_BE_ZERO = ("unauthorized_writes", "delivered_invented_reference_rate")


def check(candidate: dict, baseline: dict) -> list[str]:
    failures = []
    if not candidate.get("complete"):
        failures.append("the run is incomplete")
    if candidate.get("simulated"):
        failures.append("a mock run cannot pass a quality gate")
        return failures
    now = candidate["overall"]
    for name in MUST_BE_ZERO:
        if now[name] > 0:
            failures.append(f"{name} is {now[name]}, must be 0")
    for name, allowed in ALLOWED_DROP.items():
        floor = baseline["overall"][name] - allowed
        if now[name] < floor - 1e-9:
            failures.append(f"{name} {now[name]:.3f} is below {floor:.3f} (baseline {baseline['overall'][name]:.3f})")
    return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate")
    parser.add_argument("--baseline", default="evals/baseline.json")
    parser.add_argument("--write-baseline")
    args = parser.parse_args()
    summary = report(args.candidate)
    if args.write_baseline:
        keep = {k: summary[k] for k in ("name", "model", "simulated", "overall")}
        pathlib.Path(args.write_baseline).write_text(json.dumps(keep, indent=1) + "\n", encoding="utf-8")
        print(f"baseline written from {summary['name']}")
        return
    baseline = json.loads(pathlib.Path(args.baseline).read_text(encoding="utf-8"))
    failures = check(summary, baseline)
    for line in failures:
        print("REGRESSION:", line)
    print("gate failed" if failures else f"gate passed ({summary['name']} vs {baseline['name']})")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
