# SmartEnroll AI: Implementation Plan

## Order and dependencies
```
M0 -> M1 -> M2 -> M3 -> M4 -> M5 -> M6 -> M8 -> M9
                   \-> M7 (monitoring) ----/
```
M7 can be developed alongside M4 to M6, but its runs never overlap eval runs.

| M | Deliverable | Depends on | Acceptance criteria |
|---|---|---|---|
| M0 Skeleton and benchmark | git, secret scanning, compose with limits, pinned versions and digests, benchmark script | Docker installed | Health page from a clean clone; secret scan passes; benchmark report for each model stored |
| M1 Data and rules | Seeded data, rules engine, plan builder | M0 | Tests for every rule and boundary; same seed, identical data |
| M2 Eval harness and baseline | Case format, runner, metrics, manifests, baseline, ≥ 25 dev cases | M1 | One YAML file adds a case; baseline reproducible |
| M3 Agent core | Tools, MCP server, adapter (mock + Ollama), router, loop, limits, queue, traces | M2 | Fault and loop tests pass; context never exceeds the window; dev smoke on both models; model swap by configuration only; judge pilot (20 labels) done |
| M4 Retrieval, memory, learning | Policy index, recall@k comparison, preferences, exemplar bank | M3 | ≥ 40 queries, three methods; isolation and expiry tests pass |
| M5 UX and human-in-the-loop | UI, autonomy, confidence, approvals, advisor queue, audit | M3 | No write bypasses approval; full escalation context; 5+ users tested |
| M6 Validation | 80 cases, 5+ runs, fuzz and hallucination tests, judge calibration, model comparison, ablation, CI gate | M4, M5 | All C9 items; kappa ≥ 0.6; a broken prompt is blocked by CI |
| M7 Monitoring and simulator | Dashboards, alerts, 300+ sessions with faults, drift, shadow, trace export, redaction | M3 | 3+ alerts firing; drift detects a shift; no PII in spans; stack stays within its memory limit |
| M8 Security and improvement | Threat model, red team before/after, 3+ root-cause analyses, prompt versions, shadow experiment | M6, M7 | ASR with and without guards; each RCA has trace, fix, before/after |
| M9 Demo and exam | Report, demo scripts, clean-machine rehearsal, defence notes | M8 | All demo checks rehearsed on the 8 GB laptop; a second person reproduces a number |

Each milestone ends with tests run, `PROGRESS.md` updated and a commit.

## M0 benchmark
| Dimension | Method |
|---|---|
| Models | Both candidates; fallback only if needed |
| Settings | Context 2048 and 4096; GPU and forced CPU |
| RAM | Peak host and `docker stats`, monitoring stack running |
| VRAM | Peak from `nvidia-smi` |
| Latency | Model load time, time to first token, tokens/s, seconds per fixed task |
| Quality | Fixed set of tool-call prompts on dev data: valid call, right tool, right parameters; 5 runs |

Each result is stored with hardware, driver, Ollama version, model digest, settings and raw output. Quality here is a screening check, not the final evaluation.

**Decision gate:** if a model swaps heavily, runs out of memory or needs over 3 minutes per task, try 2048 context, then `qwen2.5:1.5b`, and record why. The rubric still needs two models compared: if one candidate cannot run, the fallback takes its place.

## Testing strategy
| Layer | What | Model | When |
|---|---|---|---|
| Unit | Rules, tools, redaction, tokens | none | every push |
| Integration | API, MCP, loop, faults | mock | every push |
| Fuzz | Tool inputs, malformed and hostile messages | mock; small real sample | push / M6 |
| Harness | Runner and scorer plumbing, no quality metrics | mock | every push |
| Eval, dev smoke | About 15 cases x 5 | primary, self-hosted runner | PRs touching prompts, tools or model config |
| Eval, held-out | 32 cases x 5 runs | per the run matrix | releases only, overnight, one model after another |

**Dataset:** 80 cases (48 dev, 32 held-out), at least 25 edge or adversarial. Each has initial state, conversation, expected tool calls and parameters, forbidden calls and end state.

**Run matrix (the only source of run counts; every case in a reported number has 5 runs):**
| Experiment | Cases x runs | Models or variants | Case runs |
|---|---|---|---|
| Model comparison (dev 48 + held-out 32) | 80 x 5 | 2 models | 800 |
| Multi-agent ablation: variant B only (A is reused) | 32 x 5 | primary | 160 |
| Exemplar before/after: "without" only ("with" is reused) | 32 x 5 | primary | 160 |
| **Milestone total** | | | **1,120** |
| CI dev smoke, per pull request | 15 x 5 | primary | 75 |

Prompt, shadow and red-team experiments in M8 state their own counts before running. At an assumed 45 s per case run, 1,120 runs take 14 hours; at 2 minutes, 37. M3 measures the real figure. The runner is resumable and never shortens the set to save time.

**Judge:** run as a separate pass after generation, so only one model is loaded. Start with Model B. Calibrate early: in M3, blind-label a pilot of 20 dev outputs from both models and fix the rubric wording; in M6, blind-label at least 50 fresh outputs and report that kappa; measure kappa separately for outputs of each model, since judging its own output can bias it. Tool and state metrics do not use the judge.

**Leakage:** held-out cases are excluded from images; a test checks overlap with prompts, exemplars and policies; students write or review held-out cases and do not tune on them.

**CI gate:** fails on any safety violation, test failure or dev-metric drop over 5 points. Hosted runners do mock tests; the laptop runner does real-model smoke (private repository only).

**Reproducibility:** store commit, model tag and digest, Ollama version, prompt version, dataset hash, settings, seeds, hardware and raw outputs. Reports recompute from raw outputs. CPU and GPU reruns can differ, so report mean and 95% interval.

## Monitoring strategy
- **Dashboards as code:** outcomes; latency and queue wait by node; tokens; tool errors; escalations, approvals, guard blocks.
- **Alerts:** tool error rate > 10% for 5 min; p95 turn latency above target; tokens per task above budget; blocked unauthorized write; PSI > 0.2.
- **Simulator:** 300+ seeded sessions with timeouts, errors, bad data, injections and an intent shift, sent through the same chat API a student uses. `--llm real` drives the real agent for all sessions and is the must-have evidence run: resumable, run overnight, time estimate printed first. `--llm mock` is only a fast infrastructure check, labelled **MOCK**. Approvals are clicked by the scripted student through the approval endpoint.
- **Trace to eval:** failed traces become candidate dev cases after redaction and human review.

## Isolated security experiments
Red-team and poisoned-document runs use their own compose project (`-p smartenroll-redteam`), their own database and policy volumes seeded from synthetic data, and separate result files. They never run against the development or demo database. Guards can be switched off only there: the app refuses to start with guards off unless it is marked as the red-team environment. The volumes are deleted after each run.

## Demo switches
Fault injection per tool; watched policy folder; one command to run a new case; seeded escalation student. Demo order: close other apps, start stack, warm the model.

## Risks
| Risk | Mitigation |
|---|---|
| 8 GB too small | Native Ollama with GPU, container limits, smaller context, fallback model; borrow a larger machine for long runs and record it |
| Monitoring container over limit | Shorter retention; split into tuned services |
| Small models call tools badly | Few tools per state, schema validation, repair, exemplar; report real numbers |
| Long eval runs, sleep or overheating | Resumable runs, power plugged in, sleep off |
| OneDrive syncing the repo | Move the repo outside OneDrive; database in a volume |
| Local judge below kappa 0.6 | Narrow to yes/no criteria, refine on dev labels, retest on fresh labels; report failure |
| Scope too large | Must-haves first |
