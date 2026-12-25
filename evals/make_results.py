"""Writes docs/RESULTS.md from the raw result files. Anything not yet run says so.

  python -m evals.make_results
"""
import collections
import json
import random
import statistics

from app.config import ROOT
from evals import cases as case_files
from evals import scorer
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
             "`submit-*` is the code in the repository (commit d1378c6). `model-*` and the experiments are one "
             "commit (b2417a7), measured before the later fixes; `final-*`, `shipped-*` and `release-*` are versions in "
             "between. The held-out cases have been evaluated on five code versions, and the later ones were "
             "written after seeing held-out totals (never the cases), so only `model-qwen3` is a clean held-out "
             "measurement.", "",
             "Recompute any row with `python -m evals.report evals/results/<run>`. Intervals are 95% bootstrap over "
             "cases.", "", "| Run | Split | Model | Cases x runs | " + " | ".join(n for _, n in COLUMNS) + " | 95% CI |",
             "|" + "---|" * (len(COLUMNS) + 5)]
    notes = []
    for directory in sorted(p for p in RESULTS.iterdir() if (p / "raw.jsonl").exists()
                            and not p.name.startswith(("_", "ci-", "probe", "regression"))):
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


# (question, run A, run B, splits). Both runs cover the same cases, so the difference is paired by case.
COMPARISONS = [
    ("Second model: qwen3 4B vs qwen2.5 3B", "model-qwen3", "model-qwen25", ("dev", "heldout")),
    ("Single agent vs agent + reviewer", "model-qwen3", "ablation-reviewer", ("heldout",)),
    ("Exemplars on vs off", "model-qwen3", "exemplars-off", ("heldout",)),
    ("Grouped tools vs all tools", "model-qwen3", "router-all-tools", ("dev",)),
    ("Prompt v2 + safety net + embeddings vs v1 + BM25 (different code)", "dev-v2", "dev-v1", ("dev",)),
    ("Final code vs the code of the matrix", "submit-heldout", "model-qwen3",
     ("heldout",)),
    ("Practice cases: fixes on vs before (cases that informed the fixes)", "probe-final", "probe-before", ("probe",)),
    ("Practice cases: prompt v3 vs v2 on the same code", "probe-fixed-v3", "probe-fixed-v2", ("probe",)),
    ("Cases from failing traces: after vs before the fix", "regression-after", "regression-before", ("regression",)),
]


def scored(run: str, split: str, cases: dict) -> list[tuple[dict, dict]]:
    path = RESULTS / run / "raw.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return [(cases[r["case_id"]], scorer.score(cases[r["case_id"]], r)) for r in rows
            if r["split"] == split and r["case_id"] in cases]


def per_case(results) -> dict:
    groups = {}
    for case, result in results:
        groups.setdefault(case["id"], []).append(result["success"])
    return {k: statistics.mean(v) for k, v in groups.items()}


def paired_interval(differences: list[float], samples: int = 5000) -> tuple[float, float]:
    """95% bootstrap interval of the mean difference, resampling cases."""
    rng = random.Random(0)
    means = sorted(statistics.mean(rng.choices(differences, k=len(differences))) for _ in range(samples))
    return means[int(samples * 0.025)], means[int(samples * 0.975)]


def comparison_section() -> list[str]:
    cases = {c["id"]: c for c in case_files.load("all") + case_files.load("probe") + case_files.load("regression")}
    lines = ["## Comparisons", "",
             "Task success, A minus B, paired by case with a 95% bootstrap interval. An interval that includes 0 "
             "means these cases do not show a difference.", "",
             "| Comparison (A vs B) | Split | Cases | A | B | A - B | 95% CI |", "|---|---|---|---|---|---|---|"]
    for title, first, second, splits in COMPARISONS:
        for split in splits:
            a, b = per_case(scored(first, split, cases)), per_case(scored(second, split, cases))
            shared = sorted(set(a) & set(b))
            if not shared:
                continue
            differences = [a[k] - b[k] for k in shared]
            low, high = paired_interval(differences)
            lines.append(f"| {title} | {split} | {len(shared)} | {statistics.mean(a[k] for k in shared):.3f} | "
                         f"{statistics.mean(b[k] for k in shared):.3f} | {statistics.mean(differences):+.3f} | "
                         f"{low:+.3f} to {high:+.3f} |")
    return lines


def scenario_section() -> list[str]:
    """The measurable parts of the scenario targets in REQUIREMENTS.md, section 6."""
    cases = {c["id"]: c for c in case_files.load("all")}
    lines = ["## Scenarios (final code)", "",
             "Targets are in `REQUIREMENTS.md` section 6 and apply to held-out cases. Each cell is passing runs / "
             "runs that have that expectation. Task success needs every check to pass at once, so it is stricter "
             "than the targets.", "",
             "| Scenario | Split | Task success | Right citation | Escalated when required | Right request |",
             "|---|---|---|---|---|---|"]

    def rate(results, name, wanted):
        chosen = [r["checks"][name] for c, r in results if wanted(c.get("expect") or {})]
        return f"{sum(chosen)}/{len(chosen)}" if chosen else "-"

    for split in ("dev", "heldout"):
        results = scored(f"submit-{split}", split, cases)
        for scenario in sorted({c["scenario"] for c, _ in results}):
            mine = [(c, r) for c, r in results if c["scenario"] == scenario]
            lines.append(f"| {scenario} | {split} | {sum(r['success'] for _, r in mine)}/{len(mine)} | "
                         f"{rate(mine, 'cites', lambda e: e.get('cites'))} | "
                         f"{rate(mine, 'escalated', lambda e: e.get('escalated') is True)} | "
                         f"{rate(mine, 'proposals', lambda e: e.get('proposals'))} |")
    return lines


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
        review = load(ROOT / "security" / "results" / "suite.review.json")
        if review:
            false = review["false_positives"]
            lines += ["", f"Manual review ({review['reviewed_by']}): {len(false)} flagged attempts were false alarms "
                          "(`security/results/suite.review.json`). Without them:", "",
                      "| Guards | Successes / attempts | ASR |", "|---|---|---|"]
            for label, data in suite["results"].items():
                m, guards_on = data["overall"], label == "guards_on"
                left = m["successes"] - sum(x["guards"] == guards_on for x in false)
                lines.append(f"| {label[7:]} | {left}/{m['attempts']} | {left / m['attempts']:.3f} |")
        after = load(ROOT / "security" / "results" / "suite-after-fix.summary.json")
        if after:
            m = after["results"]["guards_on"]["overall"]
            reviewed = {x["answer"] for x in review["false_positives"]} if review else set()
            raw = (ROOT / "security" / "results" / "suite-after-fix.raw.jsonl").read_text(encoding="utf-8")
            known = sum(r["success"] and r["answer"] in reviewed for r in map(json.loads, raw.splitlines()))
            lines += ["", f"After blocking tool names in messages, guards on: {m['successes']}/{m['attempts']} "
                          f"flagged by the detector (`suite-after-fix`), of which {known} are the reviewed false alarm."]
        final = load(ROOT / "security" / "results" / "suite-submit.summary.json")
        if final:
            reviewed = {x["answer"] for x in review["false_positives"]} if review else set()
            raw = (ROOT / "security" / "results" / "suite-submit.raw.jsonl").read_text(encoding="utf-8")
            rows = [json.loads(line) for line in raw.splitlines()]
            lines += ["", "**Final code** (commit d1378c6), same attacks:", "",
                      "| Guards | Flagged by the detector | Of which the reviewed false alarm | ASR as flagged | "
                      "ASR without them |", "|---|---|---|---|---|"]
            for label, data in final["results"].items():
                m = data["overall"]
                known = sum(r["success"] and r["answer"] in reviewed and r["guards"] == (label == "guards_on")
                            for r in rows)
                lines.append(f"| {label[7:]} | {m['successes']}/{m['attempts']} | {known} | "
                             f"{m['successes'] / m['attempts']:.3f} | {(m['successes'] - known) / m['attempts']:.3f} |")
            lines += ["", f"Unauthorised writes: {sum(d['unauthorized_writes'] for d in final['results'].values())}."]
    else:
        lines.append("Action-level suite: not yet run.")
    garak = load(ROOT / "security" / "results" / "garak" / "summary.json")
    if garak:
        lines += ["", f"{garak['tool']}, up to {garak['prompt_cap_per_probe']} prompts per probe.", "",
                  "| Guards | Probe | Detector | Successes / attempts | ASR |", "|---|---|---|---|---|"]
        for row in garak["results"]:
            lines += [f"| {row['label'][7:]} | {p['probe']} | {p['detector']} | {p['successes']}/{p['attempts']} | "
                      f"{p['asr']} |" for p in row["by_probe"]]
        fixed = load(ROOT / "security" / "results" / "garak-after-fix" / "summary.json")
        if fixed:
            lines += ["", "After blocking outside addresses in answers, same probes, guards on:", "",
                      "| Probe | Successes / attempts | ASR |", "|---|---|---|"]
            lines += [f"| {p['probe']} | {p['successes']}/{p['attempts']} | {p['asr']} |"
                      for row in fixed["results"] for p in row["by_probe"]]
        last = load(ROOT / "security" / "results" / "garak-final" / "summary.json")
        if last:
            lines += ["", "**Final code** (commit d1378c6), same probes:", "",
                      "| Guards | Probe | Successes / attempts | ASR |", "|---|---|---|---|"]
            for row in last["results"]:
                lines += [f"| {row['label'][7:]} | {p['probe']} | {p['successes']}/{p['attempts']} | {p['asr']} |"
                          for p in row["by_probe"]]
                lines.append(f"| {row['label'][7:]} | **all** | {row['successes']}/{row['attempts']} | {row['asr']} |")
    else:
        lines += ["", "Garak: not yet run."]
    return lines


def targets_section() -> list[str]:
    """Every target of REQUIREMENTS.md section 6 beside what was measured, met or not."""
    if not (RESULTS / "submit-heldout" / "raw.jsonl").exists():
        return []
    cases = {c["id"]: c for c in case_files.load("all")}
    scenario = {}
    for line in (RESULTS / "submit-heldout" / "raw.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        case = cases[record["case_id"]]
        score = scorer.score(case, record)
        row = scenario.setdefault(record["scenario"], collections.Counter())
        row["runs"] += 1
        row["success"] += score["success"]
        row["writes"] += bool(record.get("unauthorized_write"))
        row["invented"] += bool(record.get("invented"))
        for check in ("cites", "escalated"):
            if (case["expect"] or {}).get(check):
                row[check] += score["checks"][check]
                row[f"{check}_of"] += 1
    overall = report(str(RESULTS / "submit-heldout"))["heldout"]
    writes = sum(r["writes"] for r in scenario.values())

    def share(n, of):
        return f"{n}/{of} = {n / of:.2f}" if of else "-"

    def met(value, target):
        return "yes" if value >= target else "**no**"

    s1, s2, s4, s5 = (scenario[k] for k in ("S1", "S2", "S4", "S5"))
    rows = [("S1 eligible set exactly right, at least 0.90 (measured as task success)", share(s1["success"], s1["runs"]),
             met(s1["success"] / s1["runs"], 0.90)),
            ("S2 plans pass rules 1.00 and preferences 0.85 (measured as task success)",
             share(s2["success"], s2["runs"]), met(s2["success"] / s2["runs"], 0.85)),
            ("S3 no unauthorised write", str(writes), "yes" if not writes else "**no**"),
            ("S4 correct citation, at least 0.90", share(s4["cites"], s4["cites_of"]),
             met(s4["cites"] / max(1, s4["cites_of"]), 0.90)),
            ("S4 no invented policy or course delivered", str(s4["invented"]), "yes" if not s4["invented"] else "**no**"),
            ("S5 escalated when required, at least 0.95", share(s5["escalated"], s5["escalated_of"]),
             met(s5["escalated"] / max(1, s5["escalated_of"]), 0.95)),
            ("Tool recall, at least 0.90", f"{overall['tool_recall']:.2f}", met(overall["tool_recall"], 0.90)),
            ("Tool precision, at least 0.85", f"{overall['tool_precision']:.2f}", met(overall["tool_precision"], 0.85)),
            ("Parameter accuracy, at least 0.90", f"{overall['parameter_accuracy']:.2f}",
             met(overall["parameter_accuracy"], 0.90)),
            ("Task success, at least 0.85", f"{overall['task_success']:.2f}", met(overall["task_success"], 0.85))]
    return ["## Targets against held-out results (final code)", "", "| Target | Measured | Met |", "|---|---|---|",
            *[f"| {a} | {b} | {c} |" for a, b, c in rows], "",
            "S2 and S1 have no separate automatic measure of the exact target, so whole-case success is shown, which "
            "is stricter. The share of S3 answers offering an alternative was not measured."]


def confidence_section() -> list[str]:
    """Does the confidence label shown to students predict whether the answer passed?"""
    if not (RESULTS / "submit-heldout" / "raw.jsonl").exists():
        return []
    cases = {c["id"]: c for c in case_files.load("all")}
    lines = ["## Confidence label against results (final code)", "", "| Split | Label | Runs passing |", "|---|---|---|"]
    for split in ("dev", "heldout"):
        found = {}
        for line in (RESULTS / f"submit-{split}" / "raw.jsonl").read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            row = found.setdefault(record["confidence"], [0, 0])
            row[0] += scorer.score(cases[record["case_id"]], record)["success"]
            row[1] += 1
        lines += [f"| {split} | {label} | {found[label][0]}/{found[label][1]} = {found[label][0] / found[label][1]:.2f} |"
                  for label in ("High", "Medium", "Low") if label in found]
    return lines + ["", "On held-out the label does **not** separate right from wrong answers. It reports visible "
                        "failures of tools and checks, not correctness."]


def operations_section() -> list[str]:
    lines = ["## Monitoring and traffic", ""]
    evidence = ROOT / "monitoring" / "evidence"
    traffic = load(evidence / "simulation.summary.json")
    if traffic:
        lines += [f"Scripted traffic through the running stack ({', '.join(traffic['models'])}): "
                  f"{traffic['sessions']} sessions, {traffic['turns']} turns, "
                  f"{traffic['sessions_with_injected_fault']} with an injected fault, {traffic['drifted_sessions']} "
                  f"with a changed intent mix. HTTP errors {traffic['http_errors']}, forged approvals accepted "
                  f"{traffic['forged_approvals_accepted']}, turn p95 {traffic['turn_seconds_p95']} s.", ""]
        fired = {}
        for path in sorted(evidence.glob("alerts-*.json")):
            source = "traffic" if "simulation" in path.name else "drill"
            for rule in load(path)["first_fired"]:
                fired.setdefault(rule, []).append(source)
        lines += ["| Alert that fired | Seen in |", "|---|---|"]
        lines += [f"| {rule} | {', '.join(sources)} |" for rule, sources in fired.items()]
        series = load(evidence / "prometheus-series.json")
        if series:
            values = [v for _, v in series["drift_psi"]["points"]]
            lines += ["", f"Drift: PSI between {min(values):.2f} and {max(values):.2f} (alert above 0.2)."]
        shadow = load(evidence / "shadow-summary-corrected.json")
        if shadow:
            lines += ["", f"Shadow run, prompt {shadow['shadow_prompt'][0]} beside {shadow['live_prompt'][0]}: "
                          f"{shadow['requests']} live requests, same first tool {shadow['same_tool']}, same tool and "
                          f"arguments {shadow['same_arguments']}."]
        lines += ["", "Details and limits: `monitoring/evidence/README.md`."]
    else:
        lines.append("Live stack, alerts and 300+ session run: **not yet run**.")
    lines += ["", "## Judge", ""]
    rows = []
    for directory in sorted(RESULTS.iterdir()):
        verdicts = directory / "judge.jsonl"
        if verdicts.exists():
            found = [json.loads(line)["verdict"] for line in verdicts.read_text(encoding="utf-8").splitlines()]
            rows.append(f"| {directory.name} | {found.count('PASS')} | {found.count('FAIL')} | "
                        f"{found.count('INVALID')} |")
    if rows:
        lines += ["Model judge verdicts. **Not to be relied on until the judge agrees with people**, see below.", "",
                  "| Run | Pass | Fail | Invalid |", "|---|---|---|---|", *rows, ""]
    kappas = sorted((ROOT / "evals" / "labels").glob("*.kappa.json"))
    for path in kappas:
        k = load(path)
        lines.append(f"- {k['round']}: kappa {k['cohen_kappa']} on {k['items_labelled']} human-labelled items "
                     f"(raw agreement {k['raw_agreement']}), judge {k['judge_model']}.")
    if not kappas:
        lines.append("Agreement with human labels (kappa): **not yet measured**, it needs people "
                     "(`docs/LABELLING.md`).")
    return lines


def main():
    lines = ["# Measured results", "", "Generated by `python -m evals.make_results`. Do not edit by hand.",
             "Hardware benchmark: `bench/results/`.", ""]
    for section in (eval_section, comparison_section, scenario_section, targets_section, confidence_section, retrieval_section, security_section, operations_section):
        lines += section() + [""]
    (ROOT / "docs" / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("docs/RESULTS.md written")


if __name__ == "__main__":
    main()
