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

## Saved artifacts (downloaded by the student, extracted 2026-12-26)
| Folder | Run | What it shows |
|---|---|---|
| `compose-smoke-dac7bbd/` | compose-smoke #3, commit `dac7bbd` | app and Grafana healthy, model in a container, two chat requests answered |
| `ci-21-model-gate/` | ci #21 `model-gate` | gate passed, 15 cases x 5, code hash `c8a8457aa5c20eea` (before the last answer change) |
| `ci-22-model-gate-injected/` | ci #22 `model-gate` with `inject_regression` | gate **failed**: success 0.467, recall 0.429, precision 0.909, output limit 24 |

The run numbers come from the downloaded file names; the files themselves give the code hash and times, not the
commit. ci #23 for the final commit `dac7bbd` finished green, `model-gate` included (read from the Actions page by the student
on 2026-12-26).
