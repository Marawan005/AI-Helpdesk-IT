# CI #22: the model gate fails an injected regression

GitHub Actions, workflow `ci`, job `model-gate`, run by hand with `inject_regression` (output limit cut to 24
tokens), 2026-12-26. Real model on a GitHub-hosted runner. These figures were read from the run page by a team
member and typed in here. The downloaded artifact (`ci-22-model-gate-injected/`) confirms them; code hash
`c8a8457aa5c20eea`.

| Metric | CI #22 | Lowest allowed | Same injection on the laptop (`../gate/`) |
|---|---|---|---|
| Task success | **0.467** | 0.950 | 0.480 |
| Tool recall | **0.429** | 0.950 | 0.429 |
| Tool precision | **0.909** | 0.950 | 0.909 |

Exit code **1**: the job failed. The lowest allowed value is the baseline in `evals/baseline.json` (1.000) less 0.05.
The unchanged code passed the same job for `8dc90df`.

What this shows: the gate runs the real model in CI and fails on a drop in quality. What it does not show: the gate
checks no latency figure, and a failed job stops a merge only if `main` has a branch rule requiring it.
