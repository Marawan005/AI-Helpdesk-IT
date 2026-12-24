"""Saves the trace of one failing run per case, as evidence for a root-cause analysis.

  python docs/rca/extract.py evals/results/dev-v1 dev-s4-05 dev-s3-04
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from evals import cases as case_files  # noqa: E402
from evals import scorer  # noqa: E402


def main():
    run_dir, wanted = pathlib.Path(sys.argv[1]), sys.argv[2:]
    cases = {c["id"]: c for c in case_files.load("dev")}
    rows = [json.loads(line) for line in (run_dir / "raw.jsonl").read_text(encoding="utf-8").splitlines()]
    spans = [json.loads(line) for line in (run_dir / "traces.jsonl").read_text(encoding="utf-8").splitlines() if line]
    out = pathlib.Path(__file__).parent / "evidence"
    for case_id in wanted:
        mine = [r for r in rows if r["case_id"] == case_id]
        failed = [r for r in mine if not scorer.score(cases[case_id], r)["success"]]
        if not failed:
            continue
        row = failed[0]
        record = {"case": case_id, "run_dir": run_dir.name, "failed_runs": f"{len(failed)}/{len(mine)}",
                  "messages": cases[case_id]["turns"], "answer": row["answer"],
                  "failed_checks": [k for k, ok in scorer.score(cases[case_id], row)["checks"].items() if not ok],
                  "spans": [{k: s[k] for k in ("name", "ms", "attributes")} for s in spans
                            if s["trace_id"] in row["trace_ids"]]}
        path = out / f"{run_dir.name}-{case_id}.json"
        path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(path.name, record["failed_runs"])


if __name__ == "__main__":
    main()
