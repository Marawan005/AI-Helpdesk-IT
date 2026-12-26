# SmartEnroll AI: Progress

_Last updated: 2026-12-26 (Saturday). Submission: Sunday 2026-12-27._

## Done
| Area | Evidence |
|---|---|
| Data, rules, planner, agent, MCP server, approval gate, audit, memory, guards, API, web UI | `tests/` (164 passing) |
| Hardware benchmark; GPU layer fix (4B model 11.7 -> 34.0 tokens/s) | `bench/results/` |
| Cases: dev 48, held-out 32, sealed 50, practice 60, probe 37, regression 4; runner, scorer, gate | `evals/` |
| Generalisation sprint: one schema-constrained reading, then code acts (ADR-13) | `app/pipeline.py`, `docs/RESULTS.md` |
| 5 runs per case on the frozen code `193cb88`: sealed 0.88, held-out 0.84, development 1.00 | `evals/results/sprint-*` |
| Same sealed cases: previous design 0.78, keyword workflow 0.38, qwen2.5 3B 0.74 | `evals/results/before-unseen`, `baseline-unseen`, `sprint-unseen-qwen25` |
| CI regression baseline re-measured on the current design (15 development cases x 5 runs: 1.00) | `evals/baseline.json` |
| Container image rebuilt from the current code, healthy, answering with the real model | `docker-compose.yml` |
| Demo checks rehearsed with the real model; headline numbers recomputed from a fresh clone | `docs/evidence/`, `evals/demo_checks.py`, `evals/reproduce.py` |
| Red teaming (attack suite, Garak), threat model | `security/results/`, `docs/THREAT_MODEL.md` |
| Traffic run, alerts, drift, shadow, traces to cases, on both designs | `monitoring/evidence/sprint/`, `monitoring/evidence/` |
| After the freeze: account claims removed from policy answers (changes none of 1,565 recorded answers); traces name the live prompt | `app/grounding.py`, `app/agent.py` |
| 9 root-cause analyses, 13 decision records, demo script, exam guide, rubric checklist | `docs/` |
| User test, 2026-12-26: 5 people, remote; 3 reported all five tasks; times not recorded | `docs/user_testing/` |
| After the user test (uncommitted): record answer shows meeting days, plan answer labels required/elective; 48 development cases x 1 run: 1.00 | `app/compose.py`, `evals/results/usertest-fix` |

The previous design's held-out result (0.54, `submit-heldout`) is kept unchanged. The judge pass, reviewer
experiment and routing experiment were measured on the previous design.

## Remaining
- [x] Judge sheets labelled (one labeller) and kappa computed: final 0.213 on 50 items, target 0.60 **missed**;
  pilot 0.068, 0.423 after revising the judge instructions on the pilot items (`evals/labels/`)
- [x] User tests with 5 people (partial for two of them, see `docs/user_testing/SUMMARY.md`); two answers fixed
- [ ] Post-test changes committed and pushed; **check the CI run on that commit**
- [x] `compose-smoke` passed on GitHub for `8dc90df` (reported from the Actions page)
- [x] `model-gate` passed on GitHub for `8dc90df` (reported from the Actions page)
- [x] `model-gate` went red with `inject_regression` on GitHub (reported from the Actions page)
- [ ] **Needs the user:** save the `compose-smoke` artifact and both `model-gate` artifacts in `docs/evidence/ci/`
- [ ] **Needs the user:** confirm the model licence and the manual false-alarm review

## Known limits
- Target 0.85: met on the sealed set (95% interval 0.78 to 0.96), narrowly missed on old held-out (0.84).
- The sealed-set gain over the previous design (+0.10) has an interval that includes 0.
- Sealed set: the S1 eligibility, S4 citation and S5 escalation targets are missed (`docs/RESULTS.md`).
- Cases were written by AI agents; the user-test participants were not recorded as students or not.
- Some rephrasings are misread, e.g. "which days am I free next term?" gets "Which course would you like the times for?".
- A plan request phrased as advice ("should I take required courses first") gets a plan, not a yes or no.
- The sealed and held-out numbers were measured before the post-test changes.
- The default Compose setup (model in a container) starts here but cannot load the model under the 2 GB Docker
  cap. `/health` still says ok then, because it checks that the model is downloaded, not that it can load.

## Decisions since the plan
- Ollama is called over REST with `httpx` (ADR-4). Policy corpus is 57 sections, not about 100.
- Advising holds block waitlisting too; only advising holds auto-escalate (financial holds go to the Bursar).
- `num_gpu` is a recorded setting; evaluations on this laptop use `LLM_NUM_GPU=99`.
- The free tool loop was replaced as the default (ADR-13); it remains as `AGENT_MODE=single`.
- The model server's prompt cache is capped (ADR-12).
- The CI regression gate runs the real model on a GitHub-hosted runner (CPU), not on a self-hosted one: nothing
  to register, at the price of a run of one to three hours (estimate).
