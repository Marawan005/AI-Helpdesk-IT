# SmartEnroll AI: Progress

_Last updated: 2026-12-24 (Thursday). Internal deadline: Saturday 2026-12-26. Submission: Sunday 2026-12-27._

## Done and verified
| Area | Evidence |
|---|---|
| Synthetic data (59 courses, 90 sections, 30 students, 57 policy sections), rules, planner | `tests/test_rules.py` |
| Agent loop, router, 11 typed tools, MCP catalog server, approval gate, audit, memory, guards, grounding | `tests/` (101 passing) |
| HTTP API and web UI (UI checked in a browser with the mock model) | `tests/test_api.py` |
| Hardware benchmark of both models (GPU and CPU, 4096 and 2048) | `bench/results/20261224-123521/` |
| GPU layer fix: 4B model 11.7 -> 34.0 tokens/s | `bench/results/gpu_layers_*.json` |
| 80 cases (48 dev, 32 held-out, 46 edge or adversarial), runner, scorer, report, gate | `evals/`, `evals/validate.py` |
| Keyword-workflow baseline, no model: task success dev 0.56, held-out 0.25 | `evals/results/baseline/` |
| Judge, kappa tooling, failing-trace export, shadow mode, drift (code and unit tests) | `evals/`, `app/shadow.py`, `app/drift.py` |
| Dashboards and alert rules as code, traffic simulator, red-team suite (code; not yet run against a live stack or model) | `monitoring/`, `simulator/`, `security/` |

## Remaining
- [ ] Dev run v1 (running), failure analysis, fixes, dev run v2, 3+ root-cause write-ups
- [ ] Retrieval comparison (BM25, embeddings, hybrid)
- [ ] Full matrix: two models, ablation, exemplars off, all-tools
- [ ] LLM judge pass and **human labels** (needs people)
- [ ] Red team with guards on/off; Garak
- [ ] Docker stack, simulator (320 sessions, real model), alerts firing, drift, shadow (**needs Docker**)
- [ ] First commit (**needs gitleaks**), CI evidence (**needs a GitHub repository**)
- [ ] User tests with 5+ people (**needs people**)
- [ ] Compliance report, final README check

## Blockers (user actions, see docs/YOUR_ACTIONS.md)
Docker Desktop with WSL2; gitleaks; private GitHub repository; testers and labellers. No commit exists yet.

## Decisions since the plan
- Ollama is called over REST with `httpx` (ADR-4). Policy corpus is 57 sections, not about 100.
- Advising holds block waitlisting too; only advising holds auto-escalate (financial holds go to the Bursar).
- `num_gpu` is a recorded setting; evaluations on this laptop use `LLM_NUM_GPU=99`.
