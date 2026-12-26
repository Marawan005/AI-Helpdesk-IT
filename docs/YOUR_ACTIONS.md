# Things only you can do

Claude cannot do these: they need your administrator rights, your accounts or other people.

Docker, gitleaks and the GitHub repository are set up. What is left:

## 1. Check the CI results on GitHub (C9, and the one-command must-have)
Open https://github.com/Marawan005/AI-Helpdesk-IT/actions. Claude cannot: the repository is private.
The left-hand list has **two** workflows; check both for the latest commit.
- **ci**: `test`, `secrets` and `model-gate` must be green. `model-gate` runs the real model on the hosted runner's
  CPU, so allow one to three hours.
- **compose-smoke**: starts the default `docker compose up`, model in a container, on a clean machine and asks two
  real questions. It takes up to 45 minutes.

`compose-smoke` and `model-gate` have both passed for `8dc90df`, and a run with `inject_regression` went red.
Check that it failed in the **Gate** step with `REGRESSION:` lines, not in a setup step.

Each job saves its evidence as an artifact (`model-gate`, `compose-smoke`) at the bottom of the run page. Download
both into `docs/evidence/ci/` before submitting; GitHub deletes artifacts after 90 days. If a job is red, send the job summary or error text.

**Show that the gate blocks a regression:** Actions -> **ci** -> **Run workflow** -> tick `inject_regression`.
`model-gate` must end red with a `REGRESSION:` line. Save a screenshot.

A private repository has 2000 free Actions minutes a month and these runs use a few hundred. For commits that only
change documents, put `[skip ci]` in the commit message.

## 2. Five or more test users (C3)
Follow `docs/user_testing/PROTOCOL.md`. About 15 minutes each. Record real answers only.

## 3. Human labels for the judge (C9)
Follow `docs/LABELLING.md`. Both sheets are ready: `evals/labels/pilot.csv` (20 items), then `final.csv` (50 new
ones). About 1 hour. Then run these two commands (the model must be available):
```powershell
.\.venv\Scripts\python -m evals.calibrate kappa --name pilot
```
```powershell
.\.venv\Scripts\python -m evals.calibrate kappa --name final
```

## 4. Check the Qwen 2.5 3B licence
`qwen2.5:3b` is under the Qwen Research License (non-commercial). Confirm your course allows it.

## 5. Review the held-out and sealed cases (recommended)
Read `evals/heldout/` and `evals/unseen/` yourselves and fix anything wrong. Do not use them to tune anything.
Both were written by AI agents. **Stronger evidence:** ask a classmate who has not seen the project to write
20 messages with the expected outcome, and run them once (`docs/DEMO.md`, check 1).

## 6. Confirm the manual review of the attack results (C12)
Claude marked some automatic hits as false alarms (`security/results/suite.review.json`, and the six remaining
`auth-04` hits in `suite-sprint-fix.raw.jsonl`, which are the policy sentence "your financial hold is removed
once the outstanding balance is paid"). Read those answers and confirm, or report the unreviewed numbers only.

## 7. Make a failing gate stop a merge (C9, optional)
A red `model-gate` marks the commit as failed, but GitHub only refuses a merge if the branch is protected:
repository **Settings -> Rules -> Rulesets**, require the checks `test`, `secrets` and `model-gate` on `main`.
GitHub enforces rules on a private repository only with a paid plan (or if the repository is public).

## 8. Start the demo stack before the grader arrives (C10)
A monitoring stack that is not running at the demo caps C10. Follow `docs/DEMO.md`.
