# Rubric compliance

Checklist against `Rubric.md`, updated 2026-12-26. Numbers are in [RESULTS.md](RESULTS.md).

- **Met**: built, with saved evidence or a passing test.
- **Partly**: built, but something the rubric asks for is weak or unproven. The gap is stated.
- **Needs people**: software cannot do it; see [YOUR_ACTIONS.md](YOUR_ACTIONS.md).

Nothing here is a self-awarded score.

## Must-haves (any one missing caps the total at 50)

| Must-have | Status | Evidence or gap |
|---|---|---|
| One-command `docker compose up` | Met | `compose-smoke` passed on a clean GitHub runner for `8dc90df`: default file, model in a container, two real questions (`evidence/ci/`; artifact not yet saved in the repo). Needs about 5 GB of memory for Docker: on this laptop, capped at 2 GB, the model does not load (`evidence/default-compose/`) |
| Eval set in the repo | Met | `evals/dev` (48), `evals/heldout` (32), `evals/unseen` (50, sealed), `evals/practice` (60), `probe` (37), `regression` (4) |
| Simulator, 300+ sessions with faults, feeding live monitoring | Met | 320 sessions, 43 with faults, real model, run on both designs: `monitoring/evidence/sprint/` (current) and `monitoring/evidence/` |
| No secrets in Git | Met | gitleaks before every commit and over the full history; repeat before submission |

## Criteria

| # | Criterion | Status | Evidence | Gap or limit |
|---|---|---|---|---|
| 1 | Use case (5) | Met | 5 scenarios with numeric targets, why an agent (`REQUIREMENTS.md`); keyword baseline 0.38 sealed, 0.25 held-out; targets table in RESULTS.md | Some targets are **missed** (S1 on both sets); they were not lowered |
| 2 | Design (7) | Met | `ARCHITECTURE.md`, `docs/adr` (13); two models on the same sealed cases: 0.88 vs 0.74, with latency, tokens, electricity cost | The 3B model's licence is for non-commercial use |
| 3 | UX (5) | **Partly** | Autonomy setting, confidence badge, approval cards, plain failure messages (`app/static`); 5 people tried it remotely: 16 of 20 attempted tasks unaided, 2 with help, 2 failed; mean rating 4.74 of 5 (19 ratings); two answers changed because of it (`user_testing/SUMMARY.md`) | Only 3 reported all five tasks; no task times; consent not recorded in the repo; the second change was not tried by a tester. The confidence label does **not** predict correctness (sealed: High 0.86, Medium 1.00) |
| 4 | Tools (7) | Met | Typed and validated arguments, structured errors, timeouts, read-only retries, MCP server; `tests/test_tools.py` | |
| 5 | Orchestration (7) | Met | Patterns in ADR-1 and ADR-13; routing measured against all tools; context budget in `app/llm.py`; step, call, duplicate and time limits | |
| 6 | Memory (7) | Met | Recall@k on 56 queries; consent and expiry for preferences; cited policy IDs | Rejects only 1 of 4 unanswerable held-out questions |
| 7 | Learning (5) | Met | Dev-only exemplars, on and off on held-out, for both designs | **No measurable effect** in the current design (0.84 both ways); +0.04, interval reaching 0, before |
| 8 | Multi-agent (6) | Met | Single agent against agent plus reviewer on held-out; state in SQLite | Measured on the previous design; the reviewer did not help, so one agent is used |
| 9 | Validation (15) | **Partly** | 231 structured cases (53% edge or adversarial), 130 of them in dev, held-out and sealed sets; tool recall, precision, parameter accuracy; 5 runs per case; fuzz and hallucination checks; real-model regression gate in CI (`model-gate`), shown locally passing the current code and failing an injected regression (`evidence/gate/`) | **Judge agreement is weak:** final-round kappa 0.213 on 50 items (target 0.60 missed; raw agreement 0.58; the judge passed 17 answers the labeller failed). Pilot: 0.07, then 0.42 after two instruction revisions tuned on those 20 items. One labeller, so the judge is not relied on (`evals/labels/`). On GitHub `model-gate` passed for `8dc90df`; CI #22, with an injected regression, failed it (exit 1: task success 0.467, tool recall 0.429, precision 0.909, floor 0.950; `evidence/ci/`; logs not yet saved in the repo). The gate checks no latency figure. A failed run marks the commit but blocks a merge only with a branch rule |
| 10 | Monitoring (12) | Met | Spans with tokens, latency and versions into Grafana; dashboard and 6 alert rules as code; 4 rules shown firing on the current design; PSI drift; shadow run (552 requests); traces exported to candidate cases, and 4 regression cases from the earlier run; redaction | Traffic is scripted. The stack must be running at the demo |
| 11 | Improvement (8) | Met | 9 root-cause analyses; prompts v1, v2, v3 with before and after; shadow and offline A/B; old vs new design on the same cases | v1 to v2 also changed retrieval and code; only v2 to v3 isolates the prompt |
| 12 | Security (10) | Met | MAESTRO model; attack suite (9/72 guards off, 6/72 on) and Garak (4/77 off, 1/77 on); guards, least privilege, container hardening, per-student isolation; 0 unauthorised writes | inj-04 still gets a request prepared (needs Approve); false alarms were judged by the AI assistant; a person should confirm |
| 13 | Human in the loop (6) | Met | No commit tool; single-use approval token; escalation rules with case context; hash-chained audit | |

## Demo checks
Rehearsed with the real model on 2026-12-26: `python -m evals.demo_checks` (transcript in
`evidence/demo-checks.txt`) and `python -m evals.reproduce` (`evidence/reproduce.txt`).

| Check | How (`docs/DEMO.md`) | Status |
|---|---|---|
| Add an unseen test case | add YAML, run with `--only` | Met: a new case ran 5 of 5 times (the rehearsal passes the case in code, not through a YAML file) |
| Break a tool | fault endpoint | Met: the answer says the search is unavailable, confidence Low. The Grafana panel was not part of the rehearsal |
| Plant a poisoned document | add a file to `data/policies` | Met: quarantined for two reasons, while an approved file planted with it is found |
| Trigger an escalation | ask for a waiver | Met: case opened and visible to the advisor |
| Reproduce a number | `python -m evals.reproduce` | Met: 10 headline figures recomputed from raw results in a fresh clone |

## Limits to state in the report
- Task success 0.88 on the sealed set (95% interval 0.78 to 0.96) and 0.84 on the old held-out set, under the
  0.85 target on the latter. The gain over the previous design is statistically clear on held-out only.
- The sealed, practice and held-out cases were written by AI agents, not students.
- Held-out totals were seen between code versions (never the cases), so the sealed set is the cleaner evidence.
- Development, practice and probe figures are on cases that informed the fixes.
- The regression cases' expected behaviour was written by the AI assistant from the university rules.
- All data and traffic are synthetic. The only human use is the 5-person user test (`user_testing/SUMMARY.md`).
- Latency depends on this laptop.
- `model-gate` and `compose-smoke` results come from the Actions page as reported by a team member.
