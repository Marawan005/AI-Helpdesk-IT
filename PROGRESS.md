# SmartEnroll AI: Progress

_Last updated: 2026-12-25 (Friday). Internal deadline: Saturday 2026-12-26. Submission: Sunday 2026-12-27._

## Done
| Area | Evidence |
|---|---|
| Data, rules, planner, agent, MCP server, approval gate, audit, memory, guards, API, web UI | `tests/` (128 passing, also in a clean Linux container) |
| Hardware benchmark; GPU layer fix (4B model 11.7 -> 34.0 tokens/s) | `bench/results/` |
| 80 cases, runner, scorer, report, regression gate | `evals/` |
| Model comparison, reviewer, exemplar and routing experiments; retrieval comparison | `docs/RESULTS.md` |
| Final code: all case sets, 5 runs per case; attack suite; judge pass | `evals/results/submit-*`, `security/results/` |
| Red teaming (attack suite, Garak), threat model | `security/results/`, `docs/THREAT_MODEL.md` |
| 320-session traffic run, alerts, drift, shadow, traces to cases | `monitoring/evidence/` |
| 7 root-cause analyses, 12 decision records | `docs/rca/`, `docs/adr/` |
| Reports, demo script, exam guide, rubric checklist | `docs/` |

## Remaining
- [ ] Start the default Compose setup once (needs about 6 GB of downloads; waiting for permission)
- [ ] **Needs people:** label the two judge sheets and compute kappa
- [ ] **Needs people:** user tests with 5+ people, then fix the most common problem
- [ ] **Needs the user:** confirm the GitHub Actions result; optionally set up the self-hosted runner
- [ ] **Needs the user:** confirm the model licence and the manual false-alarm review

## Known limits
- Held-out task success about 0.54; several scenario targets are missed (`docs/RESULTS.md`).
- Small local model; the fixes written from one set of phrasings did not carry over to held-out.

## Decisions since the plan
- Ollama is called over REST with `httpx` (ADR-4). Policy corpus is 57 sections, not about 100.
- Advising holds block waitlisting too; only advising holds auto-escalate (financial holds go to the Bursar).
- `num_gpu` is a recorded setting; evaluations on this laptop use `LLM_NUM_GPU=99`.
- Code runs skipped steps (ADR-11); the model server's prompt cache is capped (ADR-12).
