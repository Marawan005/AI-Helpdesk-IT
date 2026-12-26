# Architecture decision records

Format: context, decision, alternative rejected, consequence. Numbers quoted elsewhere come from
`bench/results/` and `evals/results/`.

## ADR-1 One agent inside fixed, deterministic steps
**Context:** requests are open-ended ("plan 12 credits, no Fridays, I like AI"), but rules are exact.
**Decision:** guard -> route -> model/tool loop -> verify -> respond. The model only interprets, chooses tools
and writes the answer.
**Rejected:** a fixed menu workflow (measured as the baseline in `evals/results/baseline/`); a graph framework
(another dependency to explain); several LLM agents (measured as an ablation, `AGENT_MODE=reviewer`).
**Consequence:** every safety property is in ordinary code that unit tests can check.

## ADR-2 No commit tool; a human approves every change
**Decision:** the model can only create a proposal. A separate HTTP endpoint commits it, using a single-use
token sent to the browser and never to the model, after re-checking the rules.
**Rejected:** a `register` tool guarded by a prompt instruction.
**Consequence:** prompt injection can at worst create a request the student then sees and can reject.

## ADR-3 Deterministic rules and planner
**Decision:** eligibility, conflicts, credit limits and plan search are Python (`app/rules.py`,
`app/planner.py`). **Rejected:** asking a 3-4B model to check timetables.
**Consequence:** correct by test, not by probability.

## ADR-4 Local models through Ollama's REST API, one at a time
**Context:** 8 GB RAM, 4 GB VRAM, no paid API.
**Decision:** native Ollama for GPU access, called with `httpx`; concurrency 1; provider and model chosen by
environment variables. **Rejected:** the Ollama Python client (one more dependency for one endpoint); a
model server inside the Python process.
**Consequence:** a cloud provider is one extra class. Users wait in a queue (measured as `se_queue_wait`).

## ADR-5 SQLite and files, no database server
**Decision:** one SQLite file for data, sessions, preferences, approvals and audit; FTS5 for BM25.
**Rejected:** PostgreSQL, a vector database. **Consequence:** tiny memory footprint; single instance only.

## ADR-6 Catalog tools behind an MCP server
**Decision:** the four read-only catalog and policy tools are served by `mcp_server/` over stdio. Tools that
touch a student's data stay in the app, where the signed-in identity is known.
**Rejected:** everything over MCP (identity would have to travel as an argument).

## ADR-7 Few tools per turn
**Decision:** a keyword router offers one of four tool groups plus `change_task`.
`TOOL_MODE=all` offers all tools, so the choice is measured, not assumed (`router-all-tools` experiment).
**Consequence:** smaller prompts and fewer wrong-tool choices, at the risk of a wrong group.

## ADR-8 Verify answers against tool data
**Decision:** course codes, sections and policy ids in an answer must appear in tool results, the question or
the record; claims that something was changed are rejected. One repair, then a summary built from tool data.
**Limit:** a wrong sentence that uses only real identifiers passes; the LLM judge and users cover that gap.

## ADR-9 Grafana `otel-lgtm` for monitoring
**Decision:** one container with Collector, Prometheus, Loki, Tempo and Grafana; dashboards and alerts as
files in `monitoring/`. **Rejected:** separate services (more memory); Langfuse (needs several services).
**Consequence:** demo-grade persistence only.

## ADR-10 Embedding search for policy retrieval
**Context:** students word questions differently from the policy text.
**Measured** (`evals/results/retrieval.json`, 57 sections; dev 38 queries, held-out 18), recall@3 / MRR:
BM25 0.38 / 0.38 (dev), 0.54 / 0.40 (held-out); embeddings 0.63 / 0.70, 0.68 / 0.77; hybrid 0.48 / 0.56, 0.64 / 0.67.
**Decision:** `BAAI/bge-small-en-v1.5` on CPU (+163 MB RAM, about 25 ms per query), threshold 0.55 chosen on dev.
**Rejected:** BM25 (misses paraphrases); hybrid (the weak keyword ranking pulled good results down).
**Limit:** on held-out only 1 of 4 unanswerable questions returned nothing, so the model must still be told to
say when the returned sections do not answer the question.

## ADR-11 Code takes over steps the small model skips
**Context:** the 4B model often answers a clear request ("put me on the waitlist for X") or an eligibility
question without calling a tool, and invents course codes from course names.
**Decision:** code resolves course names and codes (`app/mentions.py`). When a request names exactly one
possible section, or a plan or eligibility question was not acted on, code runs that tool itself and the model
only words the result. A request made this way is still only a proposal that the student approves.
**Rejected:** more prompt text (the v3 candidate scored 0.73 against 0.775 on the practice cases); fine-tuning
(no time, 4 GB of video memory).
**Measured:** practice cases 0.46 to 0.84; held-out 0.556 to 0.537, so the patterns did **not** generalise.
**Consequence:** reliable for phrasing the patterns cover, no gain elsewhere, and more code to maintain.

## ADR-12 Cap the model server's prompt cache
**Context:** llama.cpp keeps up to 8 GB of prompts in normal memory; after a few hundred calls the model server
held 12 GB on an 8 GB laptop.
**Decision:** `LLAMA_ARG_CACHE_RAM=512` for the bundled Ollama in Compose, and the same variable is
recommended for a native Ollama. **Consequence:** less prompt reuse; no memory exhaustion from the cache.

## ADR-13 Read the message once, then let code act (replaces the free tool loop)
**Context:** development success was 0.98 and held-out 0.54. Keyword routing picked the tool group and keyword
patterns caught skipped steps (ADR-11); both were written against development phrasing. On the practice and
probe sets most failures were a missed intent or the wrong tool.
**Decision:** one model call constrained to a JSON schema reads the message (intent, courses, sections, plan
settings, escalation reason), resolving "that one" from the conversation. Code checks the reading against the
catalog and the student's words, runs the matching tool and states the facts. The model writes only policy
answers, and has no tools while doing so.
**Security:** unchanged rules on what may be prepared (nothing in advise mode, from quoted text, from claimed
authority or for mandatory escalations) and no commit tool. Retrieved text can no longer lead to a tool call.
**Rejected:** more patterns (did not generalise); a larger model (does not fit 4 GB of video memory).
**Consequence:** fewer model calls; answers are plainer; a new kind of request needs a new intent. The old loop
stays as `AGENT_MODE=single`, so earlier experiments can be rerun and the two designs compared.
**Measured:** task success 0.88 against 0.78 on the sealed set and 0.84 against 0.54 on held-out (5 runs per case;
`docs/RESULTS.md`). Median turn time rose from 3.7 s to 4.5 s; the 95th percentile fell from 10.9 s to 7.4 s.
