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
