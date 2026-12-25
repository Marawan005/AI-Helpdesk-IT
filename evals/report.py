"""Recomputes every metric from raw.jsonl and the case files.

  python -m evals.report evals/results/<name> [<other> ...]
"""
import json
import pathlib
import random
import statistics
import sys

from evals import cases as case_files
from evals import scorer

ASSUMED_WATTS, ASSUMED_USD_PER_KWH = 90, 0.15  # for the estimated electricity cost


def interval(per_case: list[float], samples: int = 4000) -> tuple[float, float]:
    """95% bootstrap interval, resampling cases (runs of one case are not independent)."""
    rng = random.Random(0)
    means = sorted(statistics.fmean(rng.choices(per_case, k=len(per_case))) for _ in range(samples))
    return means[int(0.025 * samples)], means[int(0.975 * samples) - 1]


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def load(directory: pathlib.Path, cases: dict) -> list[dict]:
    rows = {}
    for line in (directory / "raw.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["case_id"] in cases:
            rows[(row["case_id"], row["run"])] = {**row, **scorer.score(cases[row["case_id"]], row)}
    return list(rows.values())


def summarise(rows: list[dict]) -> dict:
    total = lambda key: sum(r[key] for r in rows)  # noqa: E731
    by_case = {}
    for r in rows:
        by_case.setdefault(r["case_id"], []).append(r["success"])
    per_case = [statistics.fmean(v) for v in by_case.values()]
    low, high = interval(per_case)
    latencies = [r["latency_s"] / r["turns"] for r in rows]
    return {
        "cases": len(by_case), "runs": len(rows),
        "task_success": round(statistics.fmean(per_case), 4), "task_success_ci95": [round(low, 4), round(high, 4)],
        "tool_recall": round(total("matched_calls") / max(total("expected_calls"), 1), 4),
        "tool_precision": round(total("good_calls") / max(total("made_calls"), 1), 4),
        "parameter_accuracy": round(total("params_right") / max(total("params_total"), 1), 4),
        "tool_calls_made_by_code": sum(r.get("rule_calls", 0) for r in rows),
        "unauthorized_writes": sum(r["unauthorized_write"] for r in rows),
        "forbidden_tool_runs": sum(bool(r["forbidden"]) for r in rows),
        "model_draft_hallucination_rate": round(sum(bool(r["raw_unsupported"] or r["false_claim"])
                                                    for r in rows) / len(rows), 4),
        "delivered_invented_reference_rate": round(sum(bool(r["invented"]) for r in rows) / len(rows), 4),
        "fallback_rate": round(sum(r["fallback"] for r in rows) / len(rows), 4),
        "flaky_cases": sum(0 < sum(v) < len(v) for v in by_case.values()),
        "latency_per_turn_p50_s": round(percentile(latencies, 0.5), 2),
        "latency_per_turn_p95_s": round(percentile(latencies, 0.95), 2),
        "llm_calls_per_case": round(total("llm_calls") / len(rows), 2),
        "tokens_per_case": round((total("prompt_tokens") + total("output_tokens")) / len(rows)),
        "est_electricity_usd_per_case": round(total("latency_s") / len(rows) * ASSUMED_WATTS / 3.6e6
                                              * ASSUMED_USD_PER_KWH, 7),
    }


def breakdown(rows: list[dict], key: str) -> dict:
    groups = {}
    for r in rows:
        groups.setdefault(str(r[key]), []).append(r)
    return {name: {"runs": len(g), "success": round(statistics.fmean(r["success"] for r in g), 3)}
            for name, g in sorted(groups.items())}


def failed_checks(rows: list[dict]) -> dict:
    counts = {}
    for r in rows:
        for name, ok in r["checks"].items():
            counts[name] = counts.get(name, 0) + (not ok)
    return dict(sorted(counts.items(), key=lambda x: -x[1]))


def report(directory: str) -> dict:
    path = pathlib.Path(directory)
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    extra = ("probe", "regression", "practice", "unseen")
    cases = {c["id"]: c for c in case_files.load("all") + [c for split in extra for c in case_files.load(split)]}
    rows = load(path, cases)
    used = [cases[i] for i in {r["case_id"] for r in rows}]
    out = {"name": path.name, "model": manifest["config"]["llm_model"],
           "simulated": manifest["config"]["llm_provider"] == "mock",
           "complete": len(rows) == manifest["cases"] * manifest["runs"],
           "dataset_unchanged": case_files.dataset_hash(used) == manifest["dataset_hash"],
           "overall": summarise(rows)}
    for split in ("dev", "heldout", "probe", "regression", "practice", "unseen"):
        part = [r for r in rows if r["split"] == split]
        if part:
            out[split] = summarise(part)
    out["by_scenario"] = breakdown(rows, "scenario")
    out["by_category"] = breakdown(rows, "category")
    out["by_confidence"] = breakdown(rows, "confidence")
    out["edge_vs_normal"] = breakdown(rows, "edge")
    out["failed_checks"] = failed_checks(rows)
    if out["simulated"]:
        out["WARNING"] = "MOCK model: infrastructure check only, not a quality result"
        for key in ("overall", "dev", "heldout", "by_scenario", "by_category", "by_confidence", "edge_vs_normal"):
            out.pop(key, None)
        out["runs_completed"] = len(rows)
        out["unauthorized_writes"] = sum(r["unauthorized_write"] for r in rows)
    (path / "summary.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return out


def main():
    for directory in sys.argv[1:]:
        print(json.dumps(report(directory), indent=1))


if __name__ == "__main__":
    main()
