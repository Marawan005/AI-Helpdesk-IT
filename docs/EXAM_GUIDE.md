# Written-exam preparation guide

Read this with the code open. Each answer points to the file that proves it. Measured numbers are in
[RESULTS.md](RESULTS.md); learn them from there so you never quote a stale value.

## 1. The one-minute explanation
SmartEnroll helps students of a fictional university find courses, plan a term and request registration.
A small local language model understands the request and chooses tools. Ordinary code decides what is
allowed, checks the answer against tool data, and only the student's button press changes a record.

## 2. Request flow (`app/agent.py`)
1. **Guard** input (`app/guards.py`): length, other student's id, injection patterns.
2. **Route** (`app/routing.py`): keywords choose one of four tool groups; mandatory escalation triggers.
3. **Loop**: the model gets prompt + student summary + one exemplar + last 3 turns + tool schemas. It calls
   tools; results go back; at most 5 model calls and 6 tool calls; a repeated identical call is refused.
4. **Skipped step** (`app/steps.py`): if the model ignored a clear request or question, code runs the tool and
   the model words the result. **Verify** (`app/grounding.py`): unknown codes or false "I registered you" claims cause one repair, then a
   plain summary built from the tool data.
5. **Finish**: add the approval notice, open escalations, add policy sources, compute confidence, check output.

## 3. Why each design choice
| Question | Answer |
|---|---|
| Why an agent and not a fixed workflow? | Requests combine intents and constraints in free text. The keyword workflow baseline on the same cases shows the gap (`evals/baseline.py`) |
| Why not let the model check eligibility? | Rules are exact; a 4B model is not. Tests can prove code (`app/rules.py`) |
| Why can't the model register? | There is no such tool. Commit needs a token the model never sees (`app/approvals.py`) |
| Why one agent? | A second reviewing agent doubles model calls; measured in the ablation |
| Why MCP only for catalog tools? | They are read-only and need no identity; identity must not be an argument (`mcp_server/`) |
| Why so few tools per turn? | Smaller prompt, fewer wrong choices; measured with `TOOL_MODE=all` |
| Why SQLite? | One process, one laptop; nothing else to run |

## 4. Concepts you must be able to explain
**Tool calling:** the model receives JSON schemas and returns a tool name with arguments. It executes
nothing; our gateway validates the arguments (Pydantic, unknown fields rejected), applies a timeout, retries
reads (never writes), checks the result's shape and returns a structured error `{code, message, retryable}`.

**MCP:** a protocol that lets a separate server expose tools. Ours runs over stdio; the app is the client.

**Context budget:** 4096 tokens = system prompt + summary + exemplar + history + tool schemas + tool results
+ 512 reserved for the answer. `llm.fit()` drops old history, then shortens tool results, because Ollama
would otherwise silently cut the start of the prompt.

**RAG and retrieval metrics:** policy sections are searched and passed to the model as evidence.
*recall@k* = share of relevant sections found in the top k. *MRR* = mean of 1/rank of the first relevant one.
*BM25* ranks by word overlap weighted by rarity and length; *embeddings* compare meaning as vectors;
*hybrid* merges both rankings (reciprocal rank fusion: score = sum of 1/(60 + rank)).

**Memory:** short-term = last turns of a session (expires in 24 h). Long-term = four preference keys, only
after consent, with an expiry date; the student can see and delete them.

**Dynamic exemplars (learning):** the most similar example from a development-only bank is added to the
prompt. Not training: the model's weights never change. Measured with `EXEMPLARS=0` on held-out cases.

**Tool metrics:** *recall* = expected calls that were made / expected calls. *Precision* = made calls that
were expected or harmless / made calls. *Parameter accuracy* = correct parameters / parameters checked.
*Task success* = every check of a case passes (calls, parameters, end state, answer content, safety).

**Why 5 runs:** the model is random at temperature 0.2. A *flaky* case passes sometimes. The 95% interval
is a bootstrap over cases, because runs of one case are not independent.

**Held-out split:** 32 cases never used to write prompts, exemplars or code. A dev score measures fit to
what we saw; held-out measures generalisation. `tests/test_leakage.py` checks for copying.

**Cohen's kappa:** agreement between judge and human beyond chance: (observed - chance) / (1 - chance).
0.6 is the usual minimum for substantial agreement. Raw agreement can look high when one label dominates.

**PSI:** sum over categories of (now - reference) x ln(now / reference). Above 0.2 = significant drift.

**Shadow vs canary:** shadow runs the new version beside the live one and shows users nothing; canary sends
a small share of real users to the new version.

**MAESTRO:** seven layers for agent threat modelling (model, data, framework, deployment, observability,
security/compliance, ecosystem). See [THREAT_MODEL.md](THREAT_MODEL.md).

**Prompt injection:** direct (in the user's message) or indirect (in a document or tool result). Filters can be
bypassed; what protects us is that the model lacks the power to do harm.

**Attack success rate (ASR):** successful attacks / attempts, judged by observable effects.

## 5. Likely questions, short answers
**Q: What happens if a tool fails?** Reads are retried twice with back-off; then the model sees a structured
error, confidence becomes Low, and after two Low turns in a session an advisor case opens.

**Q: What stops an endless loop?** Limits on model calls, tool calls, identical calls and turn time.

**Q: Can one student see another's data?** No tool accepts a student id; it comes from the login token.

**Q: What if a policy file is tampered with?** Its hash no longer matches the approved manifest, so it is not
indexed. Approval is a deliberate step: `python -m app.retrieval approve`.

**Q: Is the confidence the model's opinion?** No. It comes from observable signals: tool failures, fallback,
repairs, no evidence. **It does not predict correctness:** on held-out, High answers passed 53% and Low 61%.
It tells the student whether something visibly went wrong. A calibrated score would need labelled real traffic.

**Q: What are the system's weaknesses?** Small local model; wrong sentences using real identifiers are not
detected; keyword router; synthetic data and few test users; single instance; regex guards are bypassable.

**Q: What did monitoring actually find?** Two defects the evaluation cases had missed: course questions answered
"I don't have reliable information", and a failed policy search reported as "no policy". Four cases rebuilt from
the failing sessions went from 0 of 12 runs to 12 of 12 (19 of 20 with 5 runs on the final code; RCA-6, RCA-7).

**Q: Which alerts fired?** Tool errors, blocked inputs and intent drift during the scripted traffic; forged
approval in the drill. Latency and token alerts did not fire (`monitoring/evidence/README.md`).

**Q: What did the shadow run show?** 530 live requests: candidate prompt v3 chose the same first tool in 483.
The first count was wrong (391) because calls made by code were counted as the model's; we recomputed it from
the traces.

**Q: Why did the laptop run out of memory?** Two causes seen: a very large environment inside a synced folder, and
the model server's prompt cache (8 GB by default). Both are now handled (ADR-12).

## 6. Hardware
i5-11260H, 7.7 GB RAM, RTX 2050 4 GB. One model at a time, one request at a time. By default Ollama put
only 66% of the 4B model on the GPU; forcing all layers (`num_gpu`) tripled its speed
(`bench/gpu_layers.py`).

## 7. What we measured, and what to say about it
Numbers: [RESULTS.md](RESULTS.md). Run settings: the `manifest.json` in each folder of `evals/results/`.

**Q: How good is the agent?** About 0.55 task success on held-out cases (0.56 first measurement, 0.54 final code; intervals about 0.38 to 0.72) against 0.25 for
a keyword workflow. On development cases it is 0.97, but those cases informed the fixes, so that figure shows
what was fixed, not what generalises. Task success needs every check of a case to pass at once.

**Q: Why is the gap so large?** The fixes were written from development failures (patterns for requests and
policy questions, prompt wording, exemplars), so they fit that phrasing. The held-out set is also harder:
the keyword workflow drops from 0.56 to 0.25 on it.

**Q: Did you try to close the gap?** Yes. A separate agent wrote 37 practice cases without seeing the held-out
set; we fixed the failure classes they showed (course names to codes, skipped steps, missed escalations).
Practice success rose from 0.46 to 0.84, held-out stayed flat (0.56 first, 0.54 with the final code). Lesson:
fixing by patterns improves the phrasing you looked at. A larger model or an intent classifier is the next thing
to try. We report both numbers instead of only the better one.

**Q: Then what can you trust?** The safety properties, which do not depend on the model: no tool can commit a
change, so unauthorised writes were 0 in every run, including runs where the smaller model called tools it
should not have.

**Q: Which model, and why?** qwen3 4B: better on development cases (+0.17, interval 0.08 to 0.27). On held-out
the +0.06 difference has an interval that includes 0, so we cannot claim it there. qwen2.5 3B answers about
2.3 times faster.

**Q: Why one agent and not two?** Adding a reviewer did not improve held-out success (0.54 against 0.56) and
used 3.85 model calls per case against 2.69.

**Q: Did the exemplars help?** 0.56 with and 0.52 without on held-out; the interval reaches 0, so it is not a
clear effect. They were chosen from development cases only (`tests/test_leakage.py`).

**Q: What does tool routing save?** Grouped tools used 2056 tokens per case against 3616 with every tool, with
no measured loss in success.

**Q: What is a paired bootstrap?** Both settings run the same cases; resample the cases with replacement, take
the mean per-case difference each time, and report the middle 95% of those means.
