# SmartEnroll AI: Architecture

Designed for one Windows laptop: 8 GB RAM, RTX 2050 (4 GB VRAM). Measured sizes and speeds are in `bench/results/`, measured quality in `docs/RESULTS.md`; budgets below are design targets.

## 1. Overview
```
Browser (chat, approvals, advisor queue)
   |
app container: FastAPI
   |- input guard -> agent pipeline -> output guard
   |      |- LLM adapter --> Ollama (default) | cloud (optional, later) | mock (tests)
   |      |- request queue (concurrency 1)
   |      |- tool gateway (schemas, allowlist, timeout, retry, audit)
   |             |- MCP client --(stdio)--> catalog MCP server: courses, sections, policy search
   |             |- local tools: rules engine, plans, proposals, escalation
   |- approval endpoint (no LLM) -> rules re-check -> commit
   |- SQLite: students, enrollments, sessions, memory, cases, audit
   |
 OTLP --> lgtm container (collector + Grafana + Tempo + Loki + Prometheus)
```
The MCP server is a real MCP server started by the app as a subprocess, so it needs no extra container. It can also run alone for testing.

## 2. Technology stack
| Choice | Rationale | Rejected |
|---|---|---|
| Python 3.12, FastAPI, Pydantic, slim image | One language; schemas shared by tools and API | Node + Python split |
| Hand-written agent pipeline | Explainable, no framework memory | LangGraph, CrewAI |
| Ollama REST API (called with `httpx`) behind a small `LLM` interface | Local, free, CPU or GPU | LiteLLM, vLLM |
| SQLite (WAL) with FTS5, on a Docker volume | No database server | Postgres, vector databases |
| Small ONNX embedding model (CPU), used only if it wins the retrieval test | No second LLM; document vectors precomputed | PyTorch-based embedding stacks |
| Static HTML + JS | No build step or extra service | React, Streamlit |
| OpenTelemetry + `grafana/otel-lgtm` | The C10 stack in one container | Separate containers (kept as fallback); Langfuse (needs several services) |
| pytest, Hypothesis, Garak, gitleaks, GitHub Actions | Free; heavy tools run as one-off jobs | |

## 3. Models and runtime
| Role | Ollama tag | Download | Digest | Licence |
|---|---|---|---|---|
| Model A | `qwen2.5:3b` | 1.9 GB | 357c53fb659c | Qwen Research Licence: non-commercial (research or evaluation) use only |
| Model B | `qwen3:4b-instruct-2507-q4_K_M` | 2.5 GB | 0edcdef34593 | Apache 2.0 |
| Fallback | `qwen2.5:1.5b` | 986 MB | 65ec06548149 | Apache 2.0 |

Policy-search embeddings: `BAAI/bge-small-en-v1.5` (MIT, Hugging Face model card read 2026-12-26).

Tags, sizes, digests, tool support and licences come from the Ollama library pages (read 2026-12-24). Both main models were run; `qwen3` 4B is the primary (better on development cases). The fallback was not needed and was not downloaded. llama.cpp's prompt cache is capped (`LLAMA_ARG_CACHE_RAM=512`, ADR-12).

**Runtime limits:**
| Setting | Value |
|---|---|
| Loaded models | 1 (`OLLAMA_MAX_LOADED_MODELS=1`) |
| Parallel requests | 1 (`OLLAMA_NUM_PARALLEL=1`, app-side queue) |
| Context | 4096 default; 2048 benchmarked as low-memory profile |
| Output | ≤ 512 tokens |
| Generation | Low temperature, seed set per run index |

**Configuration:** `LLM_PROVIDER`, `LLM_MODEL`, `OLLAMA_BASE_URL`, `LLM_NUM_CTX`, `LLM_SEED`. No other code depends on the provider. A cloud adapter can be added later; no paid API is needed.

**GPU:** not assumed. CPU mode must work. On this laptop, native Windows Ollama is expected to use the RTX 2050, and all three models are small enough to be candidates for 4 GB VRAM. M0 confirms this.

**Two ways to run:**
| Mode | Command | Use |
|---|---|---|
| Portable (default) | `docker compose up` with `ollama` and a one-off model pull inside compose | Clean machines, rubric must-have |
| Laptop | Same command; `.env` sets `COMPOSE_FILE` to add `compose.host-ollama.yml`; Ollama runs natively | 8 GB development and demo |

**Memory budget (targets to verify):**
| Part | Budget |
|---|---|
| Windows and browser | 3.0 GB |
| Ollama process outside VRAM | 1.0 GB (about 3 GB in CPU mode) |
| Docker (WSL2) total | 2.0 GB: `lgtm` 1.0, `app` 0.5, engine and margin 0.5 |
| Headroom | about 2 GB with GPU, near zero in CPU mode |

Container memory limits are set in compose. The WSL2 cap goes in `.wslconfig`, a user-level Windows setting that each user applies themselves; the setup guide shows it. Prometheus, Loki and Tempo use short retention and a 15 s scrape interval. Simulator, eval and red-team jobs never run together.

**Mock model:** for plumbing, fault, CI and load tests only. Labelled **MOCK**; the scorer refuses to produce quality metrics from it.

## 4. Agent orchestration
`intake -> guard -> understand -> tool(s) -> (word a policy answer) -> verify -> respond | await approval | escalate`

| Step | Who | What (file) |
|---|---|---|
| Understand | model | One call, output constrained to a JSON schema: rewritten request, intent (13 values), courses, sections, plan settings, escalation reason (`app/understand.py`, `prompts/understand_v1.md`) |
| Settle | code | Holds the reading to the catalog and the student's own words; days, times and credit totals are read from the words (`app/slots.py`); questions are never treated as requests |
| Act | code | Runs the tool for that intent; asks which section when the choice would be a guess (`app/pipeline.py`) |
| State the facts | code | Records, rules, plans and requests are worded from the tool result (`app/compose.py`) |
| Policy answer | model | Writes from the retrieved sections only, with no tools available |
| Verify | code | A model-written answer may name only what was retrieved; one repair, then a plain summary |
| Finish | code | Approval notice, mandatory escalation, citations, confidence, output guard |

- **Model decides:** what the student means, and how to explain a policy.
- **Code decides:** rule validity, permissions, commits, mandatory escalation, and which tool a reading leads to.
- **Limits:** one reading and at most one composed answer (plus one repair) per turn, so there is no loop to run away.

**Earlier design, kept for comparison (`AGENT_MODE=single`):** the model chose tools freely inside a loop (at most
5 model calls and 6 tool calls) from a tool group picked by a keyword router, with fixed checks for skipped steps.
It scored 0.54 on the held-out set; ADR-13 records why it was replaced.

**Context budget at 4096:** instructions 550, course list 600, student summary 200, recent turns 400, one example
50, message 100, output 512.

## 5. Tools and MCP
Pydantic input and output, timeouts, and `{ok, data}` or `{ok:false, error:{code, message, retryable}}`. Reads retry twice with backoff; writes are never retried and each approval token works once. `student_id` comes from the server session, never from the model. Results are compact and paged to fit the context.

| Tool | Location | Type |
|---|---|---|
| `search_courses`, `get_course`, `list_sections`, `search_policy` | MCP catalog | read |
| `get_student_record`, `check_eligibility`, `validate_schedule` | app | read |
| `build_plan` (deterministic constraint search) | app | compute |
| `propose_action` (register, drop, waitlist) | app | pending proposal only |
| `escalate_to_advisor` | app | creates a case |
| `save_preference` | app | consented memory |

**No commit tool exists for the model.** Eligibility and planning are done by code, so a small model does not have to reason over prerequisites.

## 6. Memory, retrieval and learning
| Memory | Content | Write policy | Expiry |
|---|---|---|---|
| Working | Current turn | automatic | end of turn |
| Session | Messages, goal, pending proposal | automatic | 24 h |
| Preferences | Days, times, interests, load | consent, allowlisted fields | end of next term or on delete |
| Cases | Escalations, shared agent state | tool or rule | kept; closed by advisor |
| Audit | Proposals, approvals, commits | append-only, hash-chained | kept for the project |

All queries filter by the session's student.

**Retrieval:** policy sections with stable IDs and version dates. M4 measures BM25, embeddings and hybrid (reciprocal rank fusion): recall@3, recall@5, MRR, plus added memory and latency, on 56 labelled queries (38 dev, 18 held-out). Chosen on dev. Weak results mean "no policy found"; answers cite section IDs.

**Learning (C7):** the most similar example from a reviewed, development-only bank is shown to the reading step. Its effect was measured on the earlier loop design.

## 7. Security and human approval
**Approval gate:** `propose_action` stores exact parameters. The UI shows them with rule results. A button calls `/approve` with a single-use token bound to student, parameters and a 10-minute expiry; rules are re-run in one transaction. Chat text never approves.

**Autonomy levels:** Advise only, Propose (default), Prepare (a batch for one review). None commits without approval.

**Escalation triggers:** override request, hold, overload, missing or conflicting policy, low confidence, two failed attempts, repeated tool failure, distress or complaint, or the student asks. The case carries summary, record snapshot, checks, citations and transcript.

**Confidence:** High, Medium or Low from rule results, retrieval score, tool errors and clarification state, not model self-report. Thresholds tuned on dev.

**Controls:** rule-based input guard (no second model); tool and policy text delimited as data; output guard for grounding, other students' IDs, prompt leakage and web or e-mail addresses; per-state tool allowlist; non-root containers with read-only filesystem; UI, Grafana and Ollama reachable from this machine only; secrets only in `.env`. Guards are switchable to measure attack success with and without them. Filters are not complete protection; the model being unable to commit or choose a student is.

**Isolation:** security experiments run in a separate compose project with their own volumes (see `PLAN.md`).

**Threat model:** `docs/THREAT_MODEL.md` covers all seven MAESTRO layers.

## 8. Single-agent vs multi-agent
Default is a single agent. **Ablation:** variant B adds a reviewer role that checks the draft once. It uses the same loaded model with a different prompt, runs sequentially, and shares persistent state in the `cases` table. Adopt B only if held-out task success rises by ≥ 5 points with the 95% interval above zero at ≤ 2x time and tokens. A negative result is valid.

## 9. Observability
Spans for request, node, tool and model call with model tag and digest, prompt and app version, tokens, latency, queue wait and outcome. Metrics include host RAM and VRAM samples during benchmarks. Redaction happens before export. Dashboards and alerts are provisioned from files. Drift uses PSI on intent and tool distributions. Shadow mode gives a candidate prompt the same first request after the live one, records its first decision and executes nothing.

## 10. Decision records
| ADR | Decision | Trade-off accepted |
|---|---|---|
| 1 | Rules and planning in code, model for language | Rules maintained by hand |
| 2 | Own loop | We write tracing and limits |
| 3 | Single agent unless ablation wins | Less specialisation |
| 4 | Propose and approve | One extra click |
| 5 | SQLite | Single app instance |
| 6 | Grafana LGTM, one container | Memory heavier than a trace-only tool |
| 7 | MCP over stdio for read-only catalog and policy | Server not shared over the network |
| 8 | Mock for infrastructure only | Says nothing about quality |
| 9 | Small local models, one at a time | Lower accuracy, one user served at a time |
| 10 | State-based tool subsets for a small context (earlier loop) | A router that can be wrong |
| 11-12 | Code takes skipped steps; cap the prompt cache | More patterns; less reuse |
| 13 | Read the message once, then code acts | A new kind of request needs a new intent |

Each becomes a file in `docs/adr/` with measured evidence.

## 11. Layout
`app/` (agent, rules, API, UI), `mcp_server/`, `prompts/`, `data/`, `evals/{dev,heldout,probe,regression,retrieval,results}`, `security/`, `bench/`, `simulator/`, `monitoring/`, `docs/`, `tests/`, compose files.
