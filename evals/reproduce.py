"""Recomputes the headline numbers from the stored raw results and compares them with what README.md says.

  python -m evals.reproduce        # no model needed; exits 1 if a number does not reproduce
"""
import sys

from evals.report import report

# (result folder, split, task success as reported)
REPORTED = [
    ("baseline-unseen", "unseen", "0.38"), ("baseline", "heldout", "0.25"), ("baseline", "dev", "0.56"),
    ("before-unseen", "unseen", "0.78"), ("submit-heldout", "heldout", "0.54"), ("submit-dev", "dev", "0.98"),
    ("sprint-unseen", "unseen", "0.88"), ("sprint-heldout", "heldout", "0.84"), ("sprint-dev", "dev", "1.00"),
    ("sprint-unseen-qwen25", "unseen", "0.74"),
]


def main() -> int:
    wrong = 0
    print(f"{'result folder':24}{'split':9}{'reported':>9}{'recomputed':>12}{'runs':>6}  cases unchanged")
    for name, split, reported in REPORTED:
        summary = report(f"evals/results/{name}")
        value = summary[split]["task_success"]
        ok = f"{value:.2f}" == reported and summary["complete"] and summary["dataset_unchanged"]
        wrong += not ok
        print(f"{name:24}{split:9}{reported:>9}{value:>12.4f}{summary[split]['runs']:>6}  "
              f"{'yes' if summary['dataset_unchanged'] else 'NO'}{'' if ok else '   <-- DOES NOT MATCH'}")
    print("all numbers reproduce" if not wrong else f"{wrong} numbers do not reproduce")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
