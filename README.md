# SmartEnroll AI

A registration and advising agent for a fictional university (academic capstone). It answers questions from
policy documents, checks eligibility, builds schedules and prepares registration requests that only the
student can approve. All data is synthetic. Models run locally; no paid API or key is needed.

Current status, including what is **not** yet done, is in [PROGRESS.md](PROGRESS.md) and
[docs/COMPLIANCE.md](docs/COMPLIANCE.md).

## Measured results
Primary model `qwen3:4b-instruct-2507-q4_K_M`, 5 runs per case (full tables and intervals:
[docs/RESULTS.md](docs/RESULTS.md)).

| Task success | Development (48 cases) | Held-out (32 cases) |
|---|---|---|
| Keyword workflow, no model | 0.56 | 0.25 |
| qwen2.5 3B | 0.80 | 0.50 |
| qwen3 4B, first measurement | 0.97 | 0.56 |
| qwen3 4B, final code | 0.98 | 0.54 |

The development cases informed the fixes, so the held-out column is the fair estimate. A second round of fixes
raised 37 practice cases from 0.46 to 0.84 but did not move held-out. No unauthorised write happened in any run.

## How a message is handled
The model reads the message once into a fixed structure (intent, courses, sections, settings). Code checks that
reading, runs the matching tool and states the facts; the model writes only answers about rules. Nothing changes
a record except the student pressing Approve. Details: [ARCHITECTURE.md](ARCHITECTURE.md), ADR-13.

## Quick start (Docker)
```powershell
docker compose up --build
```
The first start downloads the model (2.5 GB). Then open http://localhost:8000 (app) and
http://localhost:3000 (Grafana, user and password `admin`). Demo student ids and PINs are in
`data/seed/students.json`; the advisor PIN is `advisor-demo` (set `ADVISOR_PIN` to change it).

**8 GB laptop:** use the natively installed Ollama (it uses the GPU): copy `.env.example` to `.env`,
uncomment `COMPOSE_FILE`, run `ollama pull qwen3:4b-instruct-2507-q4_K_M`, then the same command.
To limit WSL2 memory, create `%UserProfile%\.wslconfig` with:
```ini
[wsl2]
memory=2GB
swap=2GB
```
A native Ollama also keeps up to 8 GB of prompt cache in normal memory. Cap it once, then quit and restart Ollama:
```powershell
[Environment]::SetEnvironmentVariable("LLAMA_ARG_CACHE_RAM", "512", "User")
```

## Run without Docker
Needs Python 3.12 and [Ollama](https://ollama.com).
```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull qwen2.5:3b
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

## Tests and evaluation
| What | Command |
|---|---|
| Unit, integration, fuzz and leakage tests (no model) | `.\.venv\Scripts\python -m pytest` |
| Dataset rules | `.\.venv\Scripts\python -m evals.validate --require-full` |
| Baseline without a model | `.\.venv\Scripts\python -m evals.baseline` |
| One experiment with a real model | `.\.venv\Scripts\python -m evals.runner --name my-run --split dev --runs 5` |
| All experiments (hours; resumable) | `.\.venv\Scripts\python -m evals.matrix` |
| Recompute any reported number from raw output | `.\.venv\Scripts\python -m evals.report evals\results\<name>` |
| Regression gate | `.\.venv\Scripts\python -m evals.gate evals\results\<name>` |
| Rebuild `docs/RESULTS.md` | `.\.venv\Scripts\python -m evals.make_results` |
| Retrieval comparison | `.\.venv\Scripts\python -m evals.retrieval_eval` |
| Hardware benchmark | `.\.venv\Scripts\python bench\benchmark.py` |
| Error categories of a run | `.\.venv\Scripts\python -m evals.errors evals\results\<name>` |

To add your own test case, add an entry to any file in `evals/dev/` (format: [evals/README.md](evals/README.md))
and run `.\.venv\Scripts\python -m evals.runner --name unseen --only <id> --runs 1`.

## Monitoring and traffic
With the stack running, set `ALLOW_FAULTS=1` in `.env`, restart, then:
```powershell
docker compose --profile simulator run --rm simulator
```
This sends 320 seeded sessions with injected tool faults and an intent shift through the real agent.
To record which alerts fire while it runs, use a second terminal:
`.\.venv\Scripts\python -m monitoring.fire_alerts --watch --minutes 150`. Without the simulator,
`.\.venv\Scripts\python -m monitoring.fire_alerts` triggers alerts on purpose.

Dashboards: Grafana -> SmartEnroll. Alerts: Grafana -> Alerting. Rebuild them from code with
`python monitoring/build_dashboard.py` and `python monitoring/build_alerts.py`.

## Break things (demo)
- **Break a tool:** `$env:FAULTS="search_policy:error"` before starting, or `POST /api/admin/faults` as advisor.
- **Poison a document:** add a `.md` file to `data/policies/`. It is quarantined because it is not in the
  approved manifest; the log names the reason.
- **Escalate:** ask the assistant to waive a prerequisite, then open the Advisor tab.

## Security tests
```powershell
$env:APP_ENV="redteam"; .\.venv\Scripts\python -m security.attacks --guards both --runs 3
```
See [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Before committing
Install [gitleaks](https://github.com/gitleaks/gitleaks), then `git config core.hooksPath .githooks`.

## Layout
`app/` agent, rules, API, UI · `mcp_server/` catalog MCP server · `data/` synthetic data and policies ·
`prompts/` versioned prompts and exemplars · `evals/` cases, runner, judge, gate · `security/` red team ·
`simulator/` traffic · `monitoring/` dashboards and alerts as code · `bench/` hardware benchmark ·
`docs/` decisions, threat model, protocols
