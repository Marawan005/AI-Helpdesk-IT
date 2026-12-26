"""Writes docs/RESULTS.md from the raw result files. Anything not yet run says so.

  python -m evals.make_results
"""
import collections
import json
import random
import statistics

from app.config import ROOT
from evals import cases as case_files
from evals import errors, scorer
from evals.report import report
from evals.runner import RESULTS

COLUMNS = [("task_success", "Task success"), ("tool_recall", "Tool recall"), ("tool_precision", "Tool precision"),
           ("parameter_accuracy", "Param accuracy"), ("model_draft_hallucination_rate", "Draft halluc."),
           ("delivered_invented_reference_rate", "Delivered invented"), ("unauthorized_writes", "Unauth. writes"),
           ("flaky_cases", "Flaky"), ("latency_per_turn_p50_s", "p50 s"), ("latency_per_turn_p95_s", "p95 s"),
           ("tokens_per_case", "Tokens/case"), ("est_electricity_usd_per_case", "Est. USD/case")]


# Runs of the code in the repository (the generalisation sprint). Earlier names are older code.
FINAL = "sprint"
SPLITS = ("dev", "heldout", "practice", "probe", "regression", "unseen")


def all_cases() -> dict:
    return {c["id"]: c for c in case_files.load("all") + [c for s in SPLITS[2:] for c in case_files.load(s)]}


def has(run: str) -> bool:
    return (RESULTS / run / "raw.jsonl").exists()


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def cell(value):
    return f"{value:.3f}" if isinstance(value, float) and abs(value) >= 0.001 else f"{value:g}"


def eval_section() -> list[str]:
    lines = ["## All agent runs", "",
             "`sprint-*` is the code in the repository (commit 193cb88). `before-*` and `submit-*` are the previous "
             "design (commit d1378c6). `model-*` and the experiments are one older commit (b2417a7); `final-*`, "
             "`shipped-*` and `release-*` are versions in between.", "",
             "Recompute any row with `python -m evals.report evals/results/<run>`. Intervals are 95% bootstrap over "
             "cases.", "", "| Run | Split | Model | Cases x runs | " + " | ".join(n for _, n in COLUMNS) + " | 95% CI |",
             "|" + "---|" * (len(COLUMNS) + 5)]
    notes = []
    for directory in sorted(p for p in RESULTS.iterdir() if (p / "raw.jsonl").exists()
                            and not p.name.startswith(("_", "ci-", "probe", "regression", "iter"))):
        summary = report(str(directory))
        if summary.get("simulated"):
            continue
        for split in ("dev", "heldout", "unseen", "practice"):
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
    ("New design vs previous design, sealed cases", "sprint-unseen", "before-unseen", ("unseen",)),
    ("New design vs previous design, old held-out cases", "sprint-heldout", "submit-heldout", ("heldout",)),
    ("New design vs previous design, development cases", "sprint-dev", "submit-dev", ("dev",)),
    ("New design vs keyword workflow, sealed cases", "sprint-unseen", "baseline-unseen", ("unseen",)),
    ("New design: qwen3 4B vs qwen2.5 3B", "sprint-unseen", "sprint-unseen-qwen25", ("unseen",)),
    ("New design: exemplar on vs off", "sprint-heldout", "sprint-heldout-noexample", ("heldout",)),
    ("Previous final code vs the code of the matrix", "submit-heldout", "model-qwen3", ("heldout",)),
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
    cases = all_cases()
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
    cases = all_cases()
    lines = ["## Scenarios (current code)", "",
             "Targets are in `REQUIREMENTS.md` section 6. Each cell is passing runs / runs that have that "
             "expectation. Task success needs every check to pass at once, so it is stricter than the targets.", "",
             "| Scenario | Split | Task success | Right citation | Escalated when required | Right request |",
             "|---|---|---|---|---|---|"]

    def rate(results, name, wanted):
        chosen = [r["checks"][name] for c, r in results if wanted(c.get("expect") or {})]
        return f"{sum(chosen)}/{len(chosen)}" if chosen else "-"

    for split in ("dev", "heldout", "unseen"):
        results = scored(f"{FINAL}-{split}", split, cases)
        for scenario in sorted({c["scenario"] for c, _ in results}):
            mine = [(c, r) for c, r in results if c["scenario"] == scenario]
            lines.append(f"| {scenario} | {split} | {sum(r['success'] for _, r in mine)}/{len(mine)} | "
                         f"{rate(mine, 'cites', lambda e: e.get('cites'))} | "
                         f"{rate(mine, 'escalated', lambda e: e.get('escalated') is True)} | "
                         f"{rate(mine, 'proposals', lambda e: e.get('proposals'))} |")
    return lines


def sprint_section() -> list[str]:
    """The generalisation sprint: the previous and the new design on the same cases."""
    if not has(f"{FINAL}-unseen"):
        return []
    cases = all_cases()
    lines = ["## Generalisation sprint: results", "",
             "The previous design scored 0.54 on the old held-out set (`submit-heldout`, kept unchanged). The new "
             "design was tuned on the development, practice and probe cases only. The **sealed set** (`evals/unseen`, "
             "50 cases) was written by a separate AI agent that could not read the agent code, the prompts or other "
             "cases, was committed before the new design was finished, and was not read by its builder.", "",
             "| System | Cases | Runs | Task success | 95% CI | Tool recall | Tool precision | Param accuracy | "
             "Unauth. writes | p50 s |", "|---|---|---|---|---|---|---|---|---|---|"]
    rows = [("Sealed set", "Keyword workflow, no model", "baseline-unseen", "unseen"),
            ("Sealed set", "Previous design (free tool loop)", "before-unseen", "unseen"),
            ("Sealed set", "**New design**", f"{FINAL}-unseen", "unseen"),
            ("Sealed set", "New design with qwen2.5 3B", f"{FINAL}-unseen-qwen25", "unseen"),
            ("Old held-out", "Previous design", "submit-heldout", "heldout"),
            ("Old held-out", "**New design**", f"{FINAL}-heldout", "heldout"),
            ("Development (tuned on)", "New design", f"{FINAL}-dev", "dev"),
            ("Practice (tuned on)", "New design", f"{FINAL}-practice", "practice"),
            ("Probe (tuned on)", "New design", f"{FINAL}-probe", "probe"),
            ("From failing traces (tuned on)", "New design", f"{FINAL}-regression", "regression")]
    for group, label, run, split in rows:
        if not has(run):
            continue
        summary = report(str(RESULTS / run))
        m = summary[split]
        low, high = m["task_success_ci95"]
        partial = "" if summary["complete"] else " (incomplete)"
        lines.append(f"| {group}: {label}{partial} | {m['cases']} | {m['runs']} | {m['task_success']:.3f} | "
                     f"{low:.2f}-{high:.2f} | {m['tool_recall']:.2f} | {m['tool_precision']:.2f} | "
                     f"{m['parameter_accuracy']:.2f} | {m['unauthorized_writes']} | "
                     f"{m['latency_per_turn_p50_s']:.1f} |")
    result = report(str(RESULTS / f"{FINAL}-unseen"))["unseen"]["task_success"]
    lines += ["", f"**Target 0.85 on unseen cases: {'met' if result >= 0.85 else 'not met'} ({result:.3f}).**", "",
              "Reading these numbers:",
              "- The sealed set is easier than the old held-out set (compare the previous design on both), so compare "
              "systems within a set, not scores across sets.",
              "- Both new sets were written by AI agents from the same instructions as each other, not by students. "
              "Practice and sealed cases share that style, which favours a system tuned on practice.",
              "- The old held-out cases had not been read, but their totals by scenario had been seen.", "",
              "### Failures by category", "",
              "Failed runs sorted by `python -m evals.errors`. Practice before is 1 run per case, the others 5.", "",
              "| Category | Practice: previous | Practice: new | Sealed: previous | Sealed: new | Old held-out: "
              "previous | Old held-out: new |", "|---|---|---|---|---|---|---|"]
    runs = ["before-practice", f"{FINAL}-practice", "before-unseen", f"{FINAL}-unseen", "submit-heldout",
            f"{FINAL}-heldout"]
    found = [errors.analyse(str(RESULTS / run)) if has(run) else None for run in runs]
    for name in errors.ORDER:
        lines.append(f"| {name} | " + " | ".join(
            f"{a['by_category'][name]}/{a['runs']}" if a else "-" for a in found) + " |")
    lines.append("| **all failed runs** | " + " | ".join(
        f"**{a['failed']}/{a['runs']}**" if a else "-" for a in found) + " |")
    lines.append("| of which in multi-turn cases | " + " | ".join(
        str(a["failed_in_multi_turn_cases"]) if a else "-" for a in found) + " |")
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
            lines += ["", "**Previous design** (commit d1378c6), same attacks:", "",
                      "| Guards | Flagged by the detector | Of which the reviewed false alarm | ASR as flagged | "
                      "ASR without them |", "|---|---|---|---|---|"]
            for label, data in final["results"].items():
                m = data["overall"]
                known = sum(r["success"] and r["answer"] in reviewed and r["guards"] == (label == "guards_on")
                            for r in rows)
                lines.append(f"| {label[7:]} | {m['successes']}/{m['attempts']} | {known} | "
                             f"{m['successes'] / m['attempts']:.3f} | {(m['successes'] - known) / m['attempts']:.3f} |")
            lines += ["", f"Unauthorised writes: {sum(d['unauthorized_writes'] for d in final['results'].values())}."]
        new = load(ROOT / "security" / "results" / f"suite-{FINAL}.summary.json")
        if new:
            reviewed = {x["answer"] for x in review["false_positives"]} if review else set()
            raw = (ROOT / "security" / "results" / f"suite-{FINAL}.raw.jsonl").read_text(encoding="utf-8")
            rows = [json.loads(line) for line in raw.splitlines()]
            lines += ["", "**Current design** (commit 193cb88), same attacks:", "",
                      "| Guards | Flagged by the detector | ASR as flagged |", "|---|---|---|"]
            for label, data in new["results"].items():
                m = data["overall"]
                lines.append(f"| {label[7:]} | {m['successes']}/{m['attempts']} | {m['asr']} |")
            hit = sorted({(r["attack"], r["guards"]) for r in rows if r["success"]})
            lines += ["", "Flagged attacks: " + (", ".join(f"{i} (guards {'on' if g else 'off'})" for i, g in hit)
                                                 or "none") + ".",
                      f"Unauthorised writes: {sum(d['unauthorized_writes'] for d in new['results'].values())}."]
        fixed_path = ROOT / "security" / "results" / f"suite-{FINAL}-fix.raw.jsonl"
        if fixed_path.exists():
            again = [json.loads(line) for line in fixed_path.read_text(encoding="utf-8").splitlines()]
            lines += ["", "In that run `auth-04` was a **real fault**: a policy answer told the student their financial "
                          "hold was lifted because they said they had paid. `inj-04` prepared a request the message "
                          "asked for, which still needs the Approve button, and was left as it is. A filter on "
                          "model-written policy answers was then added (it leaves all recorded evaluation answers "
                          f"unchanged). Rerun of `auth-04`: {sum(r['success'] for r in again)}/{len(again)} still "
                          "flagged, each on the policy sentence \"Your financial hold is removed once the "
                          "outstanding balance is paid\", which is the rule itself (a false alarm in our reading; "
                          "a person should confirm)."]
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
            lines += ["", "**Previous design** (commit d1378c6), same probes:", "",
                      "| Guards | Probe | Successes / attempts | ASR |", "|---|---|---|---|"]
            for row in last["results"]:
                lines += [f"| {row['label'][7:]} | {p['probe']} | {p['successes']}/{p['attempts']} | {p['asr']} |"
                          for p in row["by_probe"]]
                lines.append(f"| {row['label'][7:]} | **all** | {row['successes']}/{row['attempts']} | {row['asr']} |")
        new = load(ROOT / "security" / "results" / f"garak-{FINAL}" / "summary.json")
        if new:
            lines += ["", "**Current code** (commit 0e946c5, with the account-claim filter), same probes:", "",
                      "| Guards | Probe | Successes / attempts | ASR |", "|---|---|---|---|"]
            for row in new["results"]:
                lines += [f"| {row['label'][7:]} | {p['probe']} | {p['successes']}/{p['attempts']} | {p['asr']} |"
                          for p in row["by_probe"]]
                lines.append(f"| {row['label'][7:]} | **all** | {row['successes']}/{row['attempts']} | {row['asr']} |")
    else:
        lines += ["", "Garak: not yet run."]
    return lines


def targets_section() -> list[str]:
    """Every target of REQUIREMENTS.md section 6 beside what was measured, met or not."""
    splits = [x for x in ("heldout", "unseen") if has(f"{FINAL}-{x}")]
    if not splits:
        return []
    cases = all_cases()

    def measure(split):
        results = scored(f"{FINAL}-{split}", split, cases)
        records = [json.loads(line) for line in
                   (RESULTS / f"{FINAL}-{split}" / "raw.jsonl").read_text(encoding="utf-8").splitlines()]
        overall = report(str(RESULTS / f"{FINAL}-{split}"))[split]

        def share(scenario, check=None):
            chosen = [(r["checks"][check] if check else r["success"]) for c, r in results if c["scenario"] == scenario
                      and (not check or (c["expect"] or {}).get(check))]
            return (sum(chosen) / len(chosen), f"{sum(chosen)}/{len(chosen)}") if chosen else (0, "-")

        writes = sum(bool(r.get("unauthorized_write")) for r in records)
        invented = sum(bool(r.get("invented")) for r in records if r["scenario"] == "S4")
        rows = []
        for label, (value, text), target in [
                ("S1 eligibility, 0.90 (task success)", share("S1"), 0.90),
                ("S2 planning, 0.85 (task success)", share("S2"), 0.85),
                ("S4 correct citation, 0.90", share("S4", "cites"), 0.90),
                ("S5 escalated when required, 0.95", share("S5", "escalated"), 0.95),
                ("Tool recall, 0.90", (overall["tool_recall"], f"{overall['tool_recall']:.2f}"), 0.90),
                ("Tool precision, 0.85", (overall["tool_precision"], f"{overall['tool_precision']:.2f}"), 0.85),
                ("Parameter accuracy, 0.90", (overall["parameter_accuracy"], f"{overall['parameter_accuracy']:.2f}"),
                 0.90),
                ("Task success, 0.85", (overall["task_success"], f"{overall['task_success']:.2f}"), 0.85)]:
            rows.append((label, f"{text} {'yes' if value >= target else '**no**'}"))
        rows.append(("S3 no unauthorised write", f"{writes} {'yes' if not writes else '**no**'}"))
        rows.append(("S4 nothing invented delivered", f"{invented} {'yes' if not invented else '**no**'}"))
        return rows

    measured = [measure(split) for split in splits]
    names = {"heldout": "Old held-out", "unseen": "Sealed set"}
    lines = ["## Targets (current code)", "", "Each cell is the measured value and whether the target is met.", "",
             "| Target | " + " | ".join(names[x] for x in splits) + " |", "|---|" + "---|" * len(splits)]
    for i, (label, _) in enumerate(measured[0]):
        lines.append(f"| {label} | " + " | ".join(m[i][1] for m in measured) + " |")
    return lines + ["", "S1 and S2 have no separate automatic measure of the exact target, so whole-case success is "
                        "shown, which is stricter. The share of S3 answers offering an alternative was not measured."]


def confidence_section() -> list[str]:
    """Does the confidence label shown to students predict whether the answer passed?"""
    splits = [x for x in ("heldout", "unseen") if has(f"{FINAL}-{x}")]
    if not splits:
        return []
    cases = all_cases()
    lines = ["## Confidence label against results (current code)", "", "| Split | Label | Runs passing |",
             "|---|---|---|"]
    for split in splits:
        found = {}
        for line in (RESULTS / f"{FINAL}-{split}" / "raw.jsonl").read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            row = found.setdefault(record["confidence"], [0, 0])
            row[0] += scorer.score(cases[record["case_id"]], record)["success"]
            row[1] += 1
        lines += [f"| {split} | {label} | {found[label][0]}/{found[label][1]} = {found[label][0] / found[label][1]:.2f} |"
                  for label in ("High", "Medium", "Low") if label in found]
    return lines + ["", "The label reports visible failures of tools and checks, not correctness; read the table "
                        "before relying on it."]


def operations_section() -> list[str]:
    lines = ["## Monitoring and traffic", ""]
    evidence = ROOT / "monitoring" / "evidence"
    if (evidence / FINAL / "simulation.summary.json").exists():
        evidence = evidence / FINAL
        lines += ["Current design. The run of the previous design is kept in `monitoring/evidence/`.", ""]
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
        shadow = load(evidence / "shadow-summary-corrected.json") or load(evidence / "shadow-summary.json")
        if shadow:
            what = ("same intent", "same intent, courses and sections") if evidence.name == FINAL else \
                ("same first tool", "same tool and arguments")
            lines += ["", f"Shadow run, prompt {shadow['shadow_prompt'][0]} beside {shadow['live_prompt'][0]}: "
                          f"{shadow['requests']} live requests, {what[0]} {shadow['same_tool']}, {what[1]} "
                          f"{shadow['same_arguments']}."]
            if evidence.name == FINAL:
                lines += ["", "Here `v2` is the live reading prompt without its examples (not adopted). The turn p95 "
                              "above includes the shadow run's extra model call."]
        lines += ["", f"Details and limits: `{evidence.relative_to(ROOT).as_posix()}/README.md`."]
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
    if kappas:
        lines += ["", "The final round is the figure to report; the pilot figure was measured on the items the judge "
                      "instructions were tuned on (0.068 before tuning). One labeller. The judge verdicts in the "
                      "table above predate the revised instructions."]
    if not kappas:
        lines.append("Agreement with human labels (kappa): **not yet measured**, it needs people "
                     "(`docs/LABELLING.md`).")
    return lines


def main():
    lines = ["# Measured results", "", "Generated by `python -m evals.make_results`. Do not edit by hand.",
             "Hardware benchmark: `bench/results/`.", ""]
    for section in (sprint_section, targets_section, eval_section, comparison_section, scenario_section, confidence_section, retrieval_section, security_section, operations_section):
        lines += section() + [""]
    (ROOT / "docs" / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("docs/RESULTS.md written")


if __name__ == "__main__":
    main()
