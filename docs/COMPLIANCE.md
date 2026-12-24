# Rubric compliance

Live checklist against `Rubric.md`. Last updated 2026-12-24.

- **Verified**: built, and there is saved evidence or a passing test.
- **Pending**: built, but the evidence has not been produced yet.
- **Needs people**: cannot be done by software; see [YOUR_ACTIONS.md](YOUR_ACTIONS.md).

Nothing here is a self-awarded score.

## Must-haves (any one missing caps the total at 50)

| Must-have | Status | Evidence or gap |
|---|---|---|
| One-command `docker compose up` | Partly verified | App and monitoring started and checked on this laptop with the host-Ollama override (`monitoring/evidence/stack-check-*.json`). The default file, with Ollama in a container, has not been started. |
| Eval set in the repo | Verified | `evals/dev` (48), `evals/heldout` (32); `python -m evals.validate` |
| Simulator, 300+ sessions with faults, feeding live monitoring | Pending | `simulator/simulate.py` (320 sessions); only a 40-session run with a mock model so far |
| No secrets in Git | Verified so far | gitleaks runs before each commit; repeat on the full history before submission |

## Criteria

| # | Criterion | Verified | Still open |
|---|---|---|---|
| 1 | Use case (5) | 5 scenarios with numeric targets and why an agent (`REQUIREMENTS.md`); baseline measured: task success 0.56 dev, 0.25 held-out (`evals/results/baseline`) | Compare the final results with each target |
| 2 | Design (7) | Architecture and ADRs (`ARCHITECTURE.md`, `docs/adr`) | 2-model comparison of quality, latency and cost per task (running) |
| 3 | UX (5) | Autonomy setting, confidence badge, approval cards, fallback messages (`app/static`) | **Needs people:** test with 5+ users (`docs/user_testing`); `results.csv` is empty |
| 4 | Tools (7) | Typed and validated arguments, structured errors, timeouts, retries for reads only, MCP server; `tests/test_tools.py` | |
| 5 | Orchestration (7) | Limits: 5 model calls, 6 tool calls, repeated-call guard, 240 s per turn; tool routing | Router on/off measurement (running) |
| 6 | Memory (7) | Recall@k on 56 queries, embeddings chosen (`evals/results/retrieval.json`); consent and expiry for preferences; cited policy IDs | Held-out rejects only 1 of 4 unanswerable questions (known limit) |
| 7 | Learning (5) | 12 dev-only exemplars chosen per request; leakage test | Exemplars on/off on held-out (running) |
| 8 | Multi-agent (6) | Single agent plus optional reviewer; shared state in SQLite | Single vs reviewer ablation on held-out (running) |
| 9 | Validation (15) | 80 structured cases, 57% edge or adversarial; recall, precision, parameter accuracy; 5 runs; hallucination checks; fuzz tests; CI workflow | Held-out results (running); **needs people:** human labels for judge kappa; CI has not run on GitHub (not pushed) |
| 10 | Monitoring (12) | Traces, metrics, redacted logs reach Grafana; dashboard and 6 alert rules as code load | 3+ alerts shown firing; drift demonstration; shadow run; export failing traces to evals |
| 11 | Improvement (8) | 5 root-cause analyses (`docs/rca`); prompts v1 and v2; dev task success 0.825 to 0.950 | Shadow experiment; isolate the prompt-only effect |
| 12 | Security (10) | MAESTRO threat model; guards, least privilege, per-student isolation; `tests/test_security.py` | Attack suite and Garak success rates, guards off and on |
| 13 | Human in the loop (6) | No commit tool; single-use approval token; escalation rules with case context; hash-chained audit; `tests/test_approvals.py` | |

## Limits to state in the report
- The dev figure of 0.950 is on cases that informed the fixes. Only held-out results show generalisation.
- Confidence labels were poorly calibrated in dev-v1 (High 0.84, Medium 0.77, Low 0.95 success).
- All data is synthetic.
- Latency depends on this laptop (8 GB RAM, little free memory during runs).
