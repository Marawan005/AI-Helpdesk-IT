# Monitoring evidence

**This folder is the run of the previous design (free tool loop). The current design's run is in `sprint/`.**

Recorded 2026-12-24/25 on the laptop: app and `otel-lgtm` in containers, model `qwen3:4b-instruct-2507-q4_K_M`
on the GPU. Traffic is scripted and all students are synthetic; no figure here comes from real users.

## Traffic run (`simulation.jsonl`, `simulation.summary.json`)
320 sessions, 564 turns. 43 sessions ran with an injected tool fault; the last 64 changed their intent mix.
HTTP errors 0. Blocked inputs 34. Escalated turns 58. Approvals 23. Forged approvals accepted 0.
Turn time p50 5.7 s, p95 11.0 s. Confidence: High 456, Medium 93, Low 15.

## Alerts (`alerts-simulation-*.json`, `alerts-20261225-*.json`)
| Rule | During scripted traffic | In the deliberate drill |
|---|---|---|
| Tool error rate above 10% | fired | fired |
| Burst of blocked inputs | fired | fired |
| Intent mix has drifted (PSI above 0.2) | fired | already firing from the traffic run |
| Approval attempt with a wrong token | did not fire | fired |
| p95 latency above 45 s, token budget | did not fire | did not fire |

The drill is `python -m monitoring.fire_alerts`; the watcher is the same script with `--watch`.

## Drift and rates (`prometheus-series.json`)
PSI ran between 0.01 and 1.10 (threshold 0.2). The tool error rate peaked at 0.67 during a fault burst.

## Shadow run (`shadow.jsonl`, `shadow-summary-corrected.json`)
Candidate prompt v3 saw 530 live requests beside v2 and nothing it decided was executed. Same first tool
in 483 (91%), same tool and arguments in 420. The largest difference: v3 escalated 14 requests where v2
called no tool. `shadow-summary.json` is the first, **wrong** count (391): it treated a call that code made
after the model skipped it as the model's own decision. The correction is
`python -m app.shadow monitoring/evidence/shadow.jsonl <trace file>`.

## Failing traces to evaluation cases (`candidates-from-traces.yaml`)
`python -m evals.export_failures` listed 12 turns that were Low confidence or marked unhelpful. Some were
correct behaviour under an injected fault. Two real defects became `evals/regression/`; see RCA-6 and RCA-7.
The expected behaviour in those cases was written from the university rules (by Claude, not by a person).

## Also here
`stack-check-*.json`: an earlier check that metrics, logs, traces, dashboard and alert rules arrive.
