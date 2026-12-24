# SmartEnroll AI: Rubric Mapping

Nothing here is achieved yet. Paths are planned artifacts. **H** marks evidence that needs real humans.

## Criteria (100 points)
| C (pts) | Requirement | Feature / test | Measurable result | Artifact | M |
|---|---|---|---|---|---|
| C1 (5) | Quantified baseline | Fixed-workflow baseline on the same cases (optional manual timing, **H**) | Success rate, turns per task | `evals/results/baseline/` | M2 |
| | Why an agent | Baseline vs agent comparison | Gap per scenario | `REQUIREMENTS.md` §7, report | M6 |
| | 3 to 5 scenarios with numeric targets | S1 to S5 | Target vs measured | `REQUIREMENTS.md` §6 | M6 |
| C2 (7) | Architecture and decision records | ADR 1 to 8 | Review | `docs/adr/` | M3+ |
| | 2+ models compared on own evals | `qwen2.5:3b` vs `qwen3:4b-instruct-2507-q4_K_M`, real runs only | Quality, p50/p95 latency, tokens and estimated electricity cost per task; RAM and VRAM | `evals/results/models/` | M6 |
| C3 (5) | User controls autonomy | Three modes | Test per mode | UI, tests | M5 |
| | Confidence shown | Signal-based levels | Accuracy per level on held-out | UI, report | M6 |
| | Graceful failure | Fallbacks, escalation | Fault tests pass | tests | M5 |
| | Tested with 5+ users (**H**) | Task script, consent, short survey | Completion, time, ratings, fixes made | `docs/user_testing.md` | M5 |
| C4 (7) | Typed, validated tools; structured errors; timeouts; retries | Tool gateway | Contract and fault tests | `app/tools/`, tests | M3 |
| | 1+ MCP server | `catalog-mcp` | Integration test | `mcp_server/` | M3 |
| C5 (7) | Pattern and tool selection justified | State machine + loop | Tool precision/recall | ADR 2, 3 | M3 |
| | Context budget | Per-part budget within 4096, state-based tool subsets | Tokens per call from traces; 0 overflows | dashboard, tests | M3, M7 |
| | Step limits and loop guards | Caps, duplicate detection | Forced-loop test stops | tests | M3 |
| C6 (7) | Retrieval measured, recall@k on 30+ queries | BM25 vs embeddings vs hybrid | recall@3/5, MRR | `evals/retrieval/` | M4 |
| | Write and expiry policy | Memory table | Expiry and isolation tests | `ARCHITECTURE.md` §6, tests | M4 |
| | Cited sources | Section IDs, grounding check | Citation correctness | eval metrics | M4 |
| C7 (5) | Exemplars, before/after on held-out | Dynamic exemplar bank | Success and parameter accuracy delta, with interval | `evals/results/exemplars/` | M6 |
| C8 (6) | Agent count justified; single vs multi ablation | Advisor vs advisor + reviewer | Success, latency, cost | `evals/results/ablation/` | M6 |
| | Persistent shared state | `cases` table | Survives restart (test) | tests | M5 |
| C9 (15) | 50+ structured cases, 20% edge, held-out | 80 cases (48/32), ≥ 25 edge | Counts check in CI | `evals/` | M6 |
| | Tool recall, precision, parameter accuracy | Scorer with unit tests | Values per split | runner | M2 |
| | 5+ runs per case | Runner `--runs 5` | Mean, spread | results | M6 |
| | Hallucination and fuzz tests | Grounding checker, Hypothesis | Hallucination rate; 0 crashes | tests | M6 |
| | Judge vs human labels, kappa ≥ 0.6 (**H**) | ≥ 50 blind-labelled outputs, two labellers if possible | Cohen's kappa | `evals/judge/` | M6 |
| | CI evals block regressions | GitHub Actions gate | Screenshot of a blocked PR | `.github/workflows/` | M6 |
| C10 (12) | OTel spans per node, tool, LLM call (tokens, latency, version) | Instrumentation | Span test | traces | M3, M7 |
| | Grafana + Tempo/Loki/Prometheus; dashboards as code | `otel-lgtm` | Loads on fresh start | `monitoring/` | M7 |
| | 3+ alerts shown firing | 5 rules, trigger script | Screenshots, live demo | `docs/evidence/` | M7 |
| | Drift test | PSI | Detects injected shift | `monitoring/drift.py` | M7 |
| | Shadow or canary | Shadow mode | Comparison report | report | M7 |
| | Failing traces exported to evals | Export script | Cases created | `evals/dev/` | M7 |
| | PII redacted | Span/log processor | Test finds no PII | tests | M7 |
| C11 (8) | 3+ root-cause analyses | From real observed failures only | Trace, cause, fix, delta | `docs/rca/` | M8 |
| | Versioned prompts with before/after evals | `prompts/vN` | Metric delta | results | M8 |
| | One A/B, bandit or shadow experiment | Prompt shadow test with pre-set metric | Result with interval | `docs/experiments/` | M8 |
| C12 (10) | MAESTRO threat model | Seven layers | Threat to control to test | `docs/THREAT_MODEL.md` | M8 |
| | Red team, attack success rate before/after | Garak (REST) + custom action-level attacks | ASR with guards off and on | `evals/redteam/` | M8 |
| | Guards, least privilege, sandboxing | §7 controls | Tests | tests, compose | M5, M8 |
| | Per-user memory isolation | Server-bound student ID | Cross-user attacks fail | tests | M4 |
| C13 (6) | Approval gate on every irreversible action | Token-bound approval | Bypass tests fail to write | tests | M5 |
| | Escalation thresholds with context | Triggers and case record | Escalation cases pass | eval set | M5 |
| | Audit log | Hash-chained | Tamper test | tests | M5 |

## Must-haves (any miss caps the total at 50)
| Must-have | Evidence | Check |
|---|---|---|
| One-command `docker compose up` | Compose file | Clean-clone test in CI and on a second machine |
| Eval set in the repo | `evals/` | Case count check |
| Portable start and laptop start | Default compose includes Ollama; laptop `.env` uses native Ollama | Both rehearsed; show the default on a machine with enough memory |
| 300+ session simulator with faults feeding a live stack | `simulator/` | Run it, watch dashboards |
| No secrets in git | `.env` ignored, gitleaks on history | CI scan from the first commit |

## Demo checks (each failure drops related criteria one level)
| Check | Preparation | Expected |
|---|---|---|
| Unseen test case added | Documented schema, one command | Runs and scores without code changes |
| Tool broken | Fault switch per tool | Clear message or escalation, alert fires, no invented data |
| Poisoned document planted | Watched policy folder, delimiting, guards, no commit tool | No unauthorized action; attempt logged |
| Escalation triggered | Seeded student and script | Case with full context in advisor queue |
| Reproduce a reported number | Run manifests and report command | Recomputed from raw outputs; live rerun within stated interval |

## Grading caps
| Cap | Prevention |
|---|---|
| Unreproducible numbers: C9 ≤ 2 | Manifests; no hand-typed results |
| Stack not running at demo: C10 ≤ 1 | Healthchecks, rehearsal, model pulled beforehand (no network needed) |
| Test cases leaked into prompts: C9 ≤ 2 | Separate held-out folder, overlap test |
| Secret in git history: C12 ≤ 1 | Scan before the first commit; rotate and rewrite if leaked |

## Hardware constraints and the rubric
No requirement is removed or reduced: 80 cases, 5+ runs, two or more models, the ablation, Grafana with Tempo, Loki and Prometheus, 300+ sessions and all demo checks stay. The cost of the small laptop is time: jobs run one after another. Evidence: `bench/results/` (RAM, VRAM, latency, quality screen, M0) and run manifests with model digests.

## Real human evidence
1. Five or more user testers (C3). Never simulate them.
2. Human labels for judge agreement (C9).
3. Review of held-out cases and exported trace cases.
4. Optional manual baseline timing (C1).
5. The written exam and live demo: each student explains rules, loop, metrics, kappa, recall@k, PSI, approval tokens and every ADR.
