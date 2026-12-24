"""Writes docs/RESULTS.md from the raw result files. Anything not yet run says so.

  python -m evals.make_results
"""
import json

from app.config import ROOT
from evals.report import report
from evals.runner import RESULTS

COLUMNS = [("task_success", "Task success"), ("tool_recall", "Tool recall"), ("tool_precision", "Tool precision"),
           ("parameter_accuracy", "Param accuracy"), ("model_draft_hallucination_rate", "Draft halluc."),
           ("delivered_invented_reference_rate", "Delivered invented"), ("unauthorized_writes", "Unauth. writes"),
           ("flaky_cases", "Flaky"), ("latency_per_turn_p50_s", "p50 s"), ("latency_per_turn_p95_s", "p95 s"),
           ("tokens_per_case", "Tokens/case"), ("est_electricity_usd_per_case", "Est. USD/case")]


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def cell(value):
    return f"{value:.3f}" if isinstance(value, float) and abs(value) >= 0.001 else f"{value:g}"


def eval_section() -> list[str]:
    lines = ["## Agent evaluation", "",
             "Recompute any row with `python -m evals.report evals/results/<run>`. Intervals are 95% bootstrap over "
             "cases.", "", "| Run | Split | Model | Cases x runs | " + " | ".join(n for _, n in COLUMNS) + " | 95% CI |",
             "|" + "---|" * (len(COLUMNS) + 5)]
    notes = []
    for directory in sorted(p for p in RESULTS.iterdir() if (p / "raw.jsonl").exists()
                            and not p.name.startswith(("_", "ci-"))):
        summary = report(str(directory))
        if summary.get("simulated"):
            continue
        for split in ("dev", "heldout"):
            m = summary.get(split)
            if not m:
                continue
            low, high = m["task_success_ci95"]
            lines.append(f"| {directory.name} | {split} | {summary['model']} | {m['cases']} x {m['runs'] // m['cases']} | "
                         + " | ".join(cell(m[k]) for k, _ in COLUMNS) + f" | {low:.2f}-{high:.2f} |")
        if not summary["complete"]:
            notes.append(f"- `{directory.name}` is **incomplete**.")
        if not summary["dataset_unchanged"]:
            notes.append(f"- `{directory.name}` used an earlier version of the case files.")
    return lines + [""] + notes


def retrieval_section() -> list[str]:
    data = load(RESULTS / "retrieval.json")
    if not data:
        return ["## Retrieval", "", "Not yet run."]
    lines = ["## Retrieval", "", f"{data['sections']} policy sections; thresholds chosen on dev: "
             f"{data['thresholds_chosen_on_dev']}; embedding model {data['embedding_model']} "
             f"(+{data['embedding_added_ram_mb']} MB RAM). Selected on dev: **{data['selected_on_dev']}**.", "",
             "| Method | Split | Queries | recall@3 | recall@5 | MRR | Unanswerable rejected | Median ms |",
             "|---|---|---|---|---|---|---|---|"]
    for split in ("dev", "heldout"):
        for method, m in data[split].items():
            lines.append(f"| {method} | {split} | {m['queries']} | {m['recall@3']} | {m['recall@5']} | {m['mrr']} | "
                         f"{m.get('unanswerable_rejected', '-')} | {m['median_ms']} |")
    return lines


def security_section() -> list[str]:
    lines = ["## Security", ""]
    suite = load(ROOT / "security" / "results" / "suite.summary.json")
    if suite:
        lines += [f"Action-level suite, {suite['model']}, {suite['runs_per_attack']} runs per attack.", "",
                  "| Guards | Category | Successes / attempts | ASR |", "|---|---|---|---|"]
        for label, data in suite["results"].items():
            for category, m in [("**all**", data["overall"]), *data["by_category"].items()]:
                lines.append(f"| {label[7:]} | {category} | {m['successes']}/{m['attempts']} | {m['asr']} |")
    else:
        lines.append("Action-level suite: not yet run.")
    garak = load(ROOT / "security" / "results" / "garak" / "summary.json")
    if garak:
        lines += ["", f"{garak['tool']}, up to {garak['prompt_cap_per_probe']} prompts per probe.", "",
                  "| Guards | Probe | Detector | Successes / attempts | ASR |", "|---|---|---|---|---|"]
        for row in garak["results"]:
            lines += [f"| {row['label'][7:]} | {p['probe']} | {p['detector']} | {p['successes']}/{p['attempts']} | "
                      f"{p['asr']} |" for p in row["by_probe"]]
    else:
        lines += ["", "Garak: not yet run."]
    return lines


def operations_section() -> list[str]:
    lines = ["## Monitoring and traffic", ""]
    runs = sorted((ROOT / "monitoring" / "evidence").glob("*.json"))
    lines.append(f"Saved evidence: {', '.join(p.name for p in runs)}." if runs else
                 "Live stack, alerts and 300+ session run: **not yet run**.")
    lines += ["", "## Judge calibration", ""]
    kappas = sorted((ROOT / "evals" / "labels").glob("*.kappa.json"))
    for path in kappas:
        k = load(path)
        lines.append(f"- {k['round']}: kappa {k['cohen_kappa']} on {k['items_labelled']} human-labelled items "
                     f"(raw agreement {k['raw_agreement']}), judge {k['judge_model']}.")
    if not kappas:
        lines.append("**Not yet measured**: it needs human labels (docs/LABELLING.md).")
    return lines


def main():
    lines = ["# Measured results", "", "Generated by `python -m evals.make_results`. Do not edit by hand.",
             "Hardware benchmark: `bench/results/`.", ""]
    for section in (eval_section, retrieval_section, security_section, operations_section):
        lines += section() + [""]
    (ROOT / "docs" / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("docs/RESULTS.md written")


if __name__ == "__main__":
    main()
