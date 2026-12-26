# Monitoring evidence, current design

Recorded 2026-12-26 on the laptop: app and `otel-lgtm` in containers, model `qwen3:4b-instruct-2507-q4_K_M` on the
GPU, `AGENT_MODE=structured`. Traffic is scripted and all students are synthetic; no figure here comes from real
users. The run of the previous design is kept one folder up.

## Traffic run (`simulation.jsonl`, `simulation.summary.json`)
320 sessions, 564 turns. 43 sessions ran with an injected tool fault; the last 64 changed their intent mix.
HTTP errors 0. Turns with a tool error 9. Blocked inputs 34. Escalated turns 58. Forged approvals accepted 0.
Confidence: High 460, Medium 95, Low 9. Turn time p50 9.1 s, p95 12.4 s.

Read two figures with care:
- **Turn time includes the shadow run**, which sends a second model call for each request the model reads. It is
  not the latency of the app on its own (the evaluation runs measure that: see `docs/RESULTS.md`).
- **Approvals: 2.** The database was not reset, so it still held the 23 changes approved in the previous run, and
  the simulator replays the same seeded sessions. Those students were then correctly refused ("you are not
  registered for…", "you are already registered for…"). Do not compare 2 with 23.

## Alerts (`alerts-simulation-*.json`, `alerts-20261226-*.json`)
| Rule | During scripted traffic | In the deliberate drill |
|---|---|---|
| Tool error rate above 10% | fired | fired |
| Burst of blocked inputs | fired | fired |
| Intent mix has drifted (PSI above 0.2) | fired | already firing from the traffic run |
| Approval attempt with a wrong token or wrong student | did not fire | fired |
| p95 latency above 45 s, token budget | did not fire | did not fire |

The drill is `python -m monitoring.fire_alerts`; the watcher is the same script with `--watch`.

## Drift and rates (`prometheus-series.json`)
PSI ran between 0.00 and 1.55 (threshold 0.2). The tool error rate peaked at 0.30.

## Shadow run (`shadow.jsonl`, `shadow-summary.json`)
Candidate `understand_v2_candidate.md` is the live prompt `understand_v1` without its "Examples of intent" block.
It saw 552 live requests (traffic run and drill) and nothing it decided was executed. Same intent in 518 (94%);
same intent, courses and sections in 467 (85%). The largest difference, 24 cases, is one repeated message,
"What can I take next term?": the live prompt read it as an eligibility question, the candidate as a planning one.
Both readings are reasonable, so this run does not show that either prompt is better. The candidate was not adopted.

To repeat it, copy the candidate to `prompts/understand_v2.md` and set `SHADOW_PROMPT=v2`.

## Failing traces to evaluation cases (`candidates-from-traces.yaml`)
`python -m evals.export_failures` listed 9 turns that were Low confidence or marked unhelpful. They are
candidates only: each needs a person to write the expected behaviour before it becomes a test case.

## Note on the traces
Spans from this run give `prompt.version` as `v2`, the name of the earlier design's system prompt, although the
live prompt was `understand_v1`. The label was fixed after the run; no behaviour changed.

`stack-check-*.json` shows that metrics, logs, traces, dashboard and alert rules arrive.
