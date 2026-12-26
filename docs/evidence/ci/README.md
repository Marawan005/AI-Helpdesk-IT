# What GitHub Actions reported

The repository is private, so these results were read from the Actions page by a team member on 2026-12-26 and
written down here. The run pages are the source: https://github.com/Marawan005/AI-Helpdesk-IT/actions

| Commit | Workflow / job | Result |
|---|---|---|
| `34062fd` | ci #20: `test`, `secrets` | passed |
| `34062fd` | ci #20: `model-gate` | **skipped** (it waited for a self-hosted runner that was never set up; fixed in `8dc90df`) |
| `34062fd` | compose-smoke | **did not run** (it only ran when packaging files changed; fixed in `8dc90df`) |
| `8dc90df` | compose-smoke | **passed** |
| `8dc90df` | ci: `model-gate` | **passed** (real model on the hosted runner) |
| `main`, run by hand | ci #22 with `inject_regression`: `model-gate` | **failed, exit 1**, as intended (`ci-22-model-gate.md`); its log is not yet saved here |

To make this evidence independent of the website, download the `compose-smoke` and `model-gate` artifacts from
their run pages into this folder.
