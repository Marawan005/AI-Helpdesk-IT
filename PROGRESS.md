# SmartEnroll AI: Progress

_Last updated: 2026-12-24 (Thursday). Internal deadline: Saturday 2026-12-26. Submission: Sunday 2026-12-27._

## Done and verified
| Area | Evidence |
|---|---|
| Synthetic data, rules, planner | `tests/test_rules.py` |
| Agent, router, typed tools, MCP server, approval gate, audit, memory, guards, grounding, safety net | `tests/` (112 passing) |
| HTTP API and web UI (checked in a browser with the mock model) | `tests/test_api.py` |
| Hardware benchmark; GPU layer fix (4B model 11.7 -> 34.0 tokens/s) | `bench/results/` |
| 80 cases (48 dev, 32 held-out), runner, scorer, report, gate | `evals/validate.py` |
| Keyword baseline: task success dev 0.56, held-out 0.25 | `evals/results/baseline/` |
| Retrieval comparison: embeddings chosen | `evals/results/retrieval.json` |
| Dev runs: task success 0.825 (v1) -> 0.950 (v2) | `evals/results/dev-v1`, `dev-v2` |
| 5 root-cause analyses | `docs/rca/` |
| App and monitoring containers run; dashboard, alert rules, metrics, logs, traces arrive | `monitoring/evidence/` |
| Rubric checklist | `docs/COMPLIANCE.md` |

## Running now
Full matrix from a frozen copy of commit b2417a7 (`var/frozen`): two models, reviewer ablation, exemplars off,
all tools. Resume after an interruption: run `python -m evals.matrix` inside `var/frozen`.

## Remaining
- [ ] Copy matrix results into `evals/results`, commit, write `evals/baseline.json`, show the gate blocking a bad prompt
- [ ] LLM judge pass; **human labels** (`evals/labels/pilot.csv`, needs a person)
- [ ] Attack suite with guards on/off; Garak
- [ ] Simulator (320 sessions, real model), 3+ alerts firing, drift, shadow, trace export
- [ ] `python -m evals.make_results`; final README, demo and exam guide check
- [ ] Push to GitHub and collect CI evidence (**needs the user's sign-in**)
- [ ] User tests with 5+ people (**needs people**)

## Blockers
None for the software work. People-dependent items: see `docs/YOUR_ACTIONS.md`.

## Decisions since the plan
- Ollama is called over REST with `httpx` (ADR-4). Policy corpus is 57 sections, not about 100.
- Advising holds block waitlisting too; only advising holds auto-escalate (financial holds go to the Bursar).
- `num_gpu` is a recorded setting; evaluations on this laptop use `LLM_NUM_GPU=99`.
