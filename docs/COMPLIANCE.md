# Rubric compliance

Checklist against `Rubric.md`, updated 2026-12-25. Numbers are in [RESULTS.md](RESULTS.md).

- **Met**: built, with saved evidence or a passing test.
- **Partly**: built, but something the rubric asks for is weak or unproven. The gap is stated.
- **Needs people**: software cannot do it; see [YOUR_ACTIONS.md](YOUR_ACTIONS.md).

Nothing here is a self-awarded score.

## Must-haves (any one missing caps the total at 50)

| Must-have | Status | Evidence or gap |
|---|---|---|
| One-command `docker compose up` | **Partly** | App and monitoring run in containers on this laptop with the host-Ollama override. The default file (Ollama in a container) passes `docker compose config` but has **never been started**. |
| Eval set in the repo | Met | `evals/dev` (48), `evals/heldout` (32); also `probe` (37) and `regression` (4) |
| Simulator, 300+ sessions with faults, feeding live monitoring | Met | 320 sessions, 43 with faults, real model: `monitoring/evidence/` |
| No secrets in Git | Met | gitleaks before every commit and over the full history; repeat before submission |

## Criteria

| # | Criterion | Status | Evidence | Gap or limit |
|---|---|---|---|---|
| 1 | Use case (5) | Met | 5 scenarios with numeric targets, why an agent (`REQUIREMENTS.md`); keyword baseline 0.25 held-out; targets table in RESULTS.md | Several targets are **missed**; they were not lowered |
| 2 | Design (7) | Met | `ARCHITECTURE.md`, `docs/adr`; two models on the same cases: quality, latency, tokens, electricity cost | The 3B model's licence is for non-commercial use |
| 3 | UX (5) | **Needs people** | Autonomy setting, confidence badge, approval cards, plain failure messages (`app/static`) | Not tested with 5+ users; `docs/user_testing/results.csv` is empty. The confidence label does **not** predict correctness (held-out: High 0.53, Low 0.61) |
| 4 | Tools (7) | Met | Typed and validated arguments, structured errors, timeouts, read-only retries, MCP server; `tests/test_tools.py` | |
| 5 | Orchestration (7) | Met | Pattern in ADR-1; routing measured against all tools; context budget in `app/llm.py`; step, call, duplicate and time limits | |
| 6 | Memory (7) | Met | Recall@k on 56 queries; consent and expiry for preferences; cited policy IDs | Rejects only 1 of 4 unanswerable held-out questions |
| 7 | Learning (5) | Met | Dev-only exemplars, on and off on held-out | The difference is not statistically clear |
| 8 | Multi-agent (6) | Met | Single agent against agent plus reviewer on held-out; state in SQLite | The reviewer did not help, so one agent is used |
| 9 | Validation (15) | **Partly** | 80 structured cases, 57% edge or adversarial; tool recall, precision, parameter accuracy; 5 runs per case; fuzz and hallucination checks; regression gate shown blocking a bad prompt; CI test steps pass on Linux | **Judge kappa not measured (needs people).** GitHub Actions result not confirmed. The real-model gate needs a self-hosted runner that is not set up |
| 10 | Monitoring (12) | Met | Spans with tokens, latency and versions into Grafana; dashboard and 6 alert rules as code; 4 rules shown firing; PSI drift; shadow run; failing traces became regression cases; redaction | The stack must be running at the demo |
| 11 | Improvement (8) | Met | 7 root-cause analyses; prompts v1, v2, v3 with before and after; shadow and offline A/B | v1 to v2 also changed retrieval and code; only v2 to v3 isolates the prompt |
| 12 | Security (10) | Met | MAESTRO model; attack suite and Garak with guards off and on; guards, least privilege, container hardening, per-student isolation | False alarms were reviewed by the AI assistant; a person should confirm |
| 13 | Human in the loop (6) | Met | No commit tool; single-use approval token; escalation rules with case context; hash-chained audit | |

## Demo checks
| Check | How (`docs/DEMO.md`) | Status |
|---|---|---|
| Add an unseen test case | add YAML, run with `--only` | Met |
| Break a tool | fault endpoint | Met; the answer says the search is unavailable |
| Plant a poisoned document | add a file to `data/policies` | Met: quarantined by the manifest |
| Trigger an escalation | ask for a waiver | Met |
| Reproduce a number | `python -m evals.report`; `manifest.json` and `source.zip` per run | Met; model runs vary slightly |

## Limits to state in the report
- Held-out task success is about 0.54. Two rounds of fixes did not improve it. Development figures (above 0.95)
  are on cases that informed the fixes.
- Held-out totals were seen between code versions (never the cases), so only the first measurement is clean.
- The regression cases' expected behaviour was written by the AI assistant from the university rules.
- All data and traffic are synthetic. No real user has used the system yet.
- Latency depends on this laptop.
