# Things only you can do

Claude cannot do these: they need your administrator rights, your accounts or other people.

Docker, gitleaks and the GitHub repository are set up. What is left:

## 1. Check the CI result on GitHub (C9)
Open https://github.com/Marawan005/AI-Helpdesk-IT/actions and confirm the latest run is green. Claude cannot:
the repository is private. If it is red, send the error text.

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

## 5. Review the held-out cases (recommended)
Read `evals/heldout/` yourselves and fix anything wrong. Do not use them to tune prompts.

## 6. Confirm the manual review of the attack results (C12)
Claude marked some automatic hits as false alarms (`security/results/suite.review.json`). Read those answers and
confirm, or report the unreviewed numbers only.

## 7. Set up the real-model CI gate (C9, recommended)
So that CI itself blocks a quality regression, not only your local run:
1. On GitHub: repository **Settings -> Actions -> Runners -> New self-hosted runner**, choose Windows x64 and run
   the commands it shows on this laptop. When asked for labels, add `smartenroll`.
2. **Settings -> Secrets and variables -> Actions -> Variables**: add `REAL_MODEL_GATE` with value `1`.
3. Push any commit, or use **Run workflow**. The `model-gate` job runs 15 cases 5 times (about 10 minutes).

Keep the repository private while the runner is registered.

## 8. Start the demo stack before the grader arrives (C10)
A monitoring stack that is not running at the demo caps C10. Follow `docs/DEMO.md`.
