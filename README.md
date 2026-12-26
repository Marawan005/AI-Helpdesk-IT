# SmartEnroll AI

A registration and advising agent for a fictional university (academic capstone). It answers questions from
policy documents, checks eligibility, builds schedules and prepares registration requests that only the
student can approve. All data is synthetic. Models run locally; no paid API or key is needed.

Current status, including what is **not** yet done, is in [PROGRESS.md](PROGRESS.md) and
[docs/COMPLIANCE.md](docs/COMPLIANCE.md).

## Measured results
Task success (every check of a case must pass), 5 runs per case. Full tables and intervals:
[docs/RESULTS.md](docs/RESULTS.md).

| System | Sealed set (50 cases) | Old held-out (32) | Development (48) |
|---|---|---|---|
| Keyword workflow, no model | 0.38 | 0.25 | 0.56 |
| Previous design, qwen3 4B | 0.78 | 0.54 | 0.98 |
| **Current design, qwen3 4B** | **0.88** | **0.84** | 1.00 |
| Current design, qwen2.5 3B | 0.74 | not run | not run |

- The **sealed set** was written by a separate AI agent that could not read the code or other cases, and was not
  read while the current design was built. The 0.85 target is met there (95% interval 0.78 to 0.96, so it
  reaches below the target) and narrowly missed on the old held-out set.
- On the sealed set the gain over the previous design (+0.10) has an interval that includes 0. On the old
  held-out set it does not (+0.31, 0.09 to 0.49).
- Development cases informed the fixes, so that column says nothing about new questions.
- The cases were written by AI agents, not students. No unauthorised write happened in any run.

## How a message is handled
The model reads the message once into a fixed structure (intent, courses, sections, settings). Code checks that
reading, runs the matching tool and states the facts; the model writes only answers about rules. Nothing changes
a record except the student pressing Approve. Details: [ARCHITECTURE.md](ARCHITECTURE.md), ADR-13.

**Submitting or grading:** see `docs/SUBMISSION.md` (checklist, evidence, limitations) and `docs/DEMO.md`. On a
machine where Docker has less than about 5 GB, use
`docker compose -f docker-compose.yml -f compose.host-ollama.yml up` with Ollama installed on the host.

## Quick start (Docker)
```powershell
docker compose up --build
```
The first start downloads about 6 GB (container images and the model). Docker needs about 5 GB of memory for
this setup (an estimate; it passed on a GitHub-hosted runner): with 2 GB the services start and report healthy, but the model cannot load. Then open http://localhost:8000 (app) and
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
| Reproduce the headline numbers (no model) | `.\.venv\Scripts\python -m evals.reproduce` |
| Rehearse the demo checks | `.\.venv\Scripts\python -m evals.demo_checks` |
| Rebuild `docs/RESULTS.md` | `.\.venv\Scripts\python -m evals.make_results` |
| Retrieval comparison | `.\.venv\Scripts\python -m evals.retrieval_eval` |
| Hardware benchmark | `.\.venv\Scripts\python bench\benchmark.py` |
| Error categories of a run | `.\.venv\Scripts\python -m evals.errors evals\results\<name>` |

To add your own test case, add an entry to any file in `evals/dev/` (format: [evals/README.md](evals/README.md))
and run `.\.venv\Scripts\python -m evals.runner --name demo --only <id> --runs 1`.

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
