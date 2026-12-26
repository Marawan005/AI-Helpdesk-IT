# Submission checklist (2026-12-26)

Final code: commit `dac7bbd` (code hash `6b5919f4d27b95be`). Later commits change documents and evidence only.
Commands are run from the repository root, after `python -m venv .venv` and
`.\.venv\Scripts\python -m pip install -r requirements-dev.txt`.

## 1. What to submit
- **Repository:** https://github.com/Marawan005/AI-Helpdesk-IT (private).
- **Give access:** repository page -> Settings -> Collaborators -> Add people -> the instructor's GitHub username or
  email. They must accept the invitation. A collaborator on a personal repository can also write to it.
- **If a file is wanted instead:** `git archive --format=zip -o ..\smartenroll.zip HEAD` (committed files only).
- **Start reading at:** `README.md`, then this file, `docs/COMPLIANCE.md`, `docs/RESULTS.md`, `docs/DEMO.md`,
  `docs/EXAM_GUIDE.md`.

## 2. Must-haves (any one missing caps the total at 50)
| Must-have | Evidence | Limit |
|---|---|---|
| One-command `docker compose up` | `docker-compose.yml`; workflow `compose-smoke` #3 passed on `dac7bbd` in 9m 5s (read from GitHub by the student) | The default file needs about 5 GB for Docker. At the 2 GB cap on the laptop use the host-Ollama file (`docs/DEMO.md`) |
| Eval set in the repository | `evals/dev`, `heldout`, `unseen`, `practice`, `probe`, `regression`; check with `python -m evals.validate` | Cases written by AI agents |
| 300+ sessions with faults feeding live monitoring | `simulator/simulate.py`; `monitoring/evidence/sprint/` (320 sessions, 43 with faults) | Run on code from before the last answer changes |
| No secrets in Git | `gitleaks detect` over 39 commits on `dac7bbd`: no leaks | Repeat after the last commit |

## 3. The 13 criteria
Levels are a self-estimate by the AI assistant, not a grade.

| # | Criterion (pts) | Level | Points | Evidence | Reproduce | Limitations |
|---|---|---|---|---|---|---|
| 1 | Use case (5) | 3 | 3.75 | `REQUIREMENTS.md` | `python -m evals.baseline` | Some scenario targets missed. The current design is close to a fixed workflow with a model reading the request |
| 2 | Design (7) | 4 | 7 | `ARCHITECTURE.md`, `docs/adr` | `python -m evals.report evals/results/sprint-unseen evals/results/sprint-unseen-qwen25` | `qwen2.5:3b` licence is non-commercial |
| 3 | UX (5) | 3 | 3.75 | `app/static`, `docs/user_testing/` | open the app | See section 6. Confidence label does not predict correctness |
| 4 | Tools (7) | 4 | 7 | `app/tools.py`, `mcp_server/` | `python -m pytest tests/test_tools.py` | |
| 5 | Orchestration (7) | 3 | 5.25 | ADR-1, ADR-13, `app/llm.py`, `app/pipeline.py` | `python -m pytest tests/test_pipeline.py` | Loop guards belong mainly to the earlier design (`AGENT_MODE=single`) |
| 6 | Memory (7) | 4 | 7 | `evals/results/retrieval.json` | `python -m evals.retrieval_eval` | Rejects only 1 of 4 unanswerable held-out questions |
| 7 | Learning (5) | 3 | 3.75 | `docs/RESULTS.md` | `python -m evals.report evals/results/sprint-heldout evals/results/sprint-heldout-noexample` | No measurable effect |
| 8 | Multi-agent (6) | 3 | 4.5 | `docs/RESULTS.md` | `python -m evals.report evals/results/ablation-reviewer` | Measured on the previous design |
| 9 | Validation (15) | 3 | 11.25 | `evals/`, `docs/evidence/gate/`, `docs/evidence/ci/` | `python -m evals.reproduce`; `python -m pytest` | **Judge kappa 0.213, target 0.60 missed** |
| 10 | Monitoring (12) | 4 | 12 | `monitoring/` | `python -m monitoring.check_stack` (stack running) | Scripted traffic. The stack must be running at the demo |
| 11 | Improvement (8) | 4 | 8 | `docs/rca/`, `prompts/`, shadow results | `python -m evals.report evals/results/dev-v1 evals/results/dev-v2` | Prompt comparisons are on the previous design and partly confounded |
| 12 | Security (10) | 3 | 7.5 | `docs/THREAT_MODEL.md`, `security/results/` | `python -m security.attacks --name check` | Some attacks still succeed; false alarms judged by AI; attack tests not re-run on the final code |
| 13 | Human in the loop (6) | 4 | 6 | `app/approvals.py`, `app/audit.py` | `python -m pytest tests/test_approvals.py` | |
| | **Estimate** | | **86.75** | | | A strict marker could give about 70 |

## 4. Which results apply to the final code
Measured again on the final code on 2026-12-26, on the laptop, 5 runs per case:

| Check on `dac7bbd` | Result | Folder or file |
|---|---|---|
| Sealed set, 50 cases | **0.880** (95% 0.78 to 0.96); recall 0.941, precision 1.000 | `evals/results/dac7bbd-unseen` |
| Old held-out, 32 cases | **0.844** (95% 0.72 to 0.97), just under the 0.85 target | `evals/results/dac7bbd-heldout` |
| CI smoke cases, 15, with the gate | 1.000, gate passed | `evals/results/dac7bbd-smoke` |
| Tests | 164 passed | `python -m pytest` |
| Five demo checks (four in the script; the fifth is `evals.reproduce`) | all pass | `docs/evidence/demo-checks-dac7bbd.txt` |

Both headline figures equal the earlier ones. This was the second run of the sealed set; the changes in between came
from user tests and monitoring, not from its cases.

**Not re-run on the final code** (describe them as measured on earlier code): the `qwen2.5:3b` comparison, keyword
baseline, previous-design experiments (reviewer, router, exemplars), the attack suite and Garak, the monitoring and
traffic run, and `model-gate` #21 and #22. The sealed 0.88 first recorded (`sprint-unseen`) predates three answer
changes.

## 5. Judge agreement and AI assistance
- Final-round Cohen's kappa **0.213** on 50 items (raw agreement 0.58; target 0.60 **missed**). Pilot 0.068, then
  0.423 after revising the judge instructions on those same 20 items. One labeller. The judge is not relied on.
- AI (Claude Code) wrote much of the code and documents, built the labelling sheets, typed the student's labels,
  **wrote the revised judge instructions**, judged the attack false alarms and made this checklist. AI agents wrote the
  evaluation cases. The student supplied the PASS/FAIL labels; their independence cannot be checked from the
  repository. Details and the label history: `evals/labels/README.md`.

## 6. User testing
- 5 people, remote. First sessions: 16 of 20 attempted tasks without help, 2 with help, 2 failed
  (`docs/user_testing/SUMMARY.md`).
- P4 did a retest after a fix. P4's rows in `results.csv` now hold the retest, marked `RETEST`, with the first result
  in the comments. The summary's totals still use the first session. The retest record has no request matching
  tasks 2, 4 or 5.
- Task times and consent were not recorded in the repository.

## 7. GitHub Actions artifacts
Saved in `docs/evidence/ci/` (see its `README.md`): compose-smoke #3, ci #21 `model-gate` (passed) and ci #22
`model-gate` (failed on purpose). When **ci #23** (commit `dac7bbd`) finishes, its `model-gate` artifact can be added
the same way.

## 8. Before you send
- [ ] CI #23 is green (do not cancel it). If it is red, say so in the submission
- [x] Artifacts of compose-smoke #3, ci #21 and ci #22 saved
- [ ] Instructor invited
- [ ] Demo rehearsed once (`docs/DEMO.md`)
- [ ] Read `docs/EXAM_GUIDE.md`
