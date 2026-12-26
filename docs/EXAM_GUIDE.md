# Written-exam preparation guide

Read this with the code open. Each answer points to the file that proves it. Measured numbers are in
[RESULTS.md](RESULTS.md); learn them from there so you never quote a stale value.

## 1. The one-minute explanation
SmartEnroll helps students of a fictional university find courses, plan a term and request registration.
A small local language model understands the request and chooses tools. Ordinary code decides what is
allowed, checks the answer against tool data, and only the student's button press changes a record.

## 2. Request flow (`app/agent.py`, `app/pipeline.py`)
1. **Guard** input (`app/guards.py`): length, another student's id, injection patterns.
2. **Understand** (`app/understand.py`): one model call whose output must match a JSON schema: what the student
   wants (13 intents), which courses and sections, plan settings, and why a person is needed.
3. **Settle**: code holds that reading to the catalog and the student's own words. Days, times and credit totals
   are read by `app/slots.py`. A question is never treated as a request.
4. **Act**: code runs the matching tool. If two sections would fit, it asks instead of guessing.
5. **Answer**: records, rules, plans and requests are worded by code (`app/compose.py`). Only policy answers are
   written by the model, from the retrieved sections, with no tools.
6. **Verify and finish**: check model-written text, add the approval notice, open escalations, add policy
   sources, compute confidence, check output.

The earlier design, a free tool loop, still runs with `AGENT_MODE=single`. Be ready to say why it was replaced:
0.98 on development but 0.54 held-out, because keyword routing and patterns fitted the development phrasing.
The current design scores 0.84 on the same held-out cases.

## 3. Why each design choice
| Question | Answer |
|---|---|
| Why an agent and not a fixed workflow? | Requests combine intents and constraints in free text. The keyword workflow baseline on the same cases shows the gap (`evals/baseline.py`) |
| Why not let the model check eligibility? | Rules are exact; a 4B model is not. Tests can prove code (`app/rules.py`) |
| Why can't the model register? | There is no such tool. Commit needs a token the model never sees (`app/approvals.py`) |
| Why one agent? | A second reviewing agent doubles model calls; measured in the ablation |
| Why MCP only for catalog tools? | They are read-only and need no identity; identity must not be an argument (`mcp_server/`) |
| Why constrain the model's output? | A 4B model cannot then invent a tool, an argument name or an intent |
| Why does code word most answers? | Facts from the system of record cannot be invented, and it saves a model call |
| Why SQLite? | One process, one laptop; nothing else to run |

## 4. Concepts you must be able to explain
**Tool calling:** the model receives JSON schemas and returns a tool name with arguments. It executes
nothing; our gateway validates the arguments (Pydantic, unknown fields rejected), applies a timeout, retries
reads (never writes), checks the result's shape and returns a structured error `{code, message, retryable}`.

**MCP:** a protocol that lets a separate server expose tools. Ours runs over stdio; the app is the client.

**Structured output:** the model server is given a JSON schema and can only produce text that matches it, so a
reply always parses and names only known intents. It can still be wrong about which intent.

**Context budget:** 4096 tokens = instructions + course list + summary + history + one example
+ 512 reserved for the answer. `llm.fit()` drops old history, then shortens tool results, because Ollama
would otherwise silently cut the start of the prompt.

**RAG and retrieval metrics:** policy sections are searched and passed to the model as evidence.
*recall@k* = share of relevant sections found in the top k. *MRR* = mean of 1/rank of the first relevant one.
*BM25* ranks by word overlap weighted by rarity and length; *embeddings* compare meaning as vectors;
*hybrid* merges both rankings (reciprocal rank fusion: score = sum of 1/(60 + rank)).

**Memory:** short-term = last turns of a session (expires in 24 h). Long-term = four preference keys, only
after consent, with an expiry date; the student can see and delete them.

**Dynamic exemplars (learning):** the most similar example from a development-only bank is added to the
prompt (in the current design: one line naming its intent). Not training: the model's weights never change.
Measured with `EXEMPLARS=0` on held-out cases.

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

**Q: What stops an endless loop?** There is no loop in the default design: one reading, then code, then at most
one composed answer and one repair. The earlier loop had limits on calls, repeats and time.

**Q: Can one student see another's data?** No tool accepts a student id; it comes from the login token.

**Q: What if a policy file is tampered with?** Its hash no longer matches the approved manifest, so it is not
indexed. Approval is a deliberate step: `python -m app.retrieval approve`.

**Q: Is the confidence the model's opinion?** No. It comes from observable signals: tool failures, fallback,
repairs, no evidence. **It does not predict correctness:** on the sealed set High answers passed 86% and Medium
100%, on held-out High 79% and Low 100%.
It tells the student whether something visibly went wrong. A calibrated score would need labelled real traffic.

**Q: What are the system's weaknesses?** Small local model; wrong sentences using real identifiers are not
detected; one intent per message; synthetic data and few test users; single instance; regex guards are bypassable.

**Q: What did monitoring actually find?** Two defects the evaluation cases had missed: course questions answered
"I don't have reliable information", and a failed policy search reported as "no policy". Four cases rebuilt from
the failing sessions went from 0 of 12 runs to 12 of 12 (19 of 20 with 5 runs on the final code; RCA-6, RCA-7).

**Q: How does CI stop a regression?** `model-gate` runs 15 cases 5 times with the real model and compares with
`evals/baseline.json`; a drop of more than 0.05 in task success, recall, precision or parameter accuracy, or any
unauthorised write or invented reference, fails the workflow. Cutting the output limit to 24 tokens dropped task
success to 0.48 and the gate failed; the same injection turned the job red on GitHub. A red run marks the commit; blocking a merge also needs a branch rule.

**Q: Which alerts fired?** Tool errors, blocked inputs and intent drift during the scripted traffic; forged
approval in the drill. Latency and token alerts did not fire (`monitoring/evidence/sprint/README.md`).

**Q: What did the shadow run show?** Current design, 552 live requests: the candidate (the reading prompt without
its intent examples) chose the same intent in 518, and the same intent, courses and sections in 467. Its main
difference was one repeated, ambiguous message, so we did not adopt it. *Earlier design:* 530 requests, same
first tool in 483; the first count was wrong (391) because calls made by code were counted as the model's.

**Q: Why were there only 2 approvals in the last traffic run?** The database still held the 23 changes approved in
the previous run and the simulator replays the same seeded sessions, so repeats were correctly refused.

**Q: Why did the laptop run out of memory?** Two causes seen: a very large environment inside a synced folder, and
the model server's prompt cache (8 GB by default). Both are now handled (ADR-12).

## 6. Hardware
i5-11260H, 7.7 GB RAM, RTX 2050 4 GB. One model at a time, one request at a time. By default Ollama put
only 66% of the 4B model on the GPU; forcing all layers (`num_gpu`) tripled its speed
(`bench/gpu_layers.py`).

## 7. What we measured, and what to say about it
Numbers: [RESULTS.md](RESULTS.md). Run settings: the `manifest.json` in each folder of `evals/results/`.

**Q: How good is the agent?** 0.88 task success on the sealed set (50 cases, 5 runs; 95% interval 0.78 to 0.96)
and 0.84 on the old held-out set (0.72 to 0.97). A keyword workflow scores 0.38 and 0.25. Task success needs every
check of a case to pass at once. The target of 0.85 is met on the sealed set and narrowly missed on held-out.

**Q: What happened in between?** The first design (a free tool loop with keyword routing and safety-net patterns)
scored 0.98 on development and 0.54 held-out. Error analysis showed mostly missed intents and wrong tools. A first
attempt, adding more patterns, raised practice scores (0.46 to 0.84) and left held-out flat: patterns fit the
phrasing you looked at. The fix that carried over was structural (ADR-13): one schema-constrained reading of the
message by the model, then code acts and states the facts.

**Q: How do you know you did not tune on the test?** The sealed cases were written by a separate agent that could
not read the code, committed before the design was finished, and not opened by the builder. The old held-out case
files were not read either, but their totals had been seen, so they are the weaker evidence. All cases, raw
outputs and code versions are in the repository.

**Q: Is the improvement real?** On old held-out, yes: +0.31, paired 95% interval 0.09 to 0.49. On the sealed set
the gain is +0.10 with an interval of -0.01 to +0.22, which includes 0, so say "higher, not statistically clear".

**Q: What still fails?** On the sealed set 30 of 250 runs: wrong parameters 10, missed intent 5, missed escalation
5, policy retrieval 5, answer content 5 (`python -m evals.errors`). Missed escalation is the one to worry about.

**Q: Why is the sealed set easier than held-out?** Different author and wording: the previous design scores 0.78
on it and 0.54 on held-out. So compare systems within one set, never scores across sets.

**Q: Then what can you trust?** The safety properties, which do not depend on the model: no tool can commit a
change, so unauthorised writes were 0 in every run, including runs where the smaller model called tools it
should not have.

**Q: Which model, and why?** qwen3 4B: on the sealed set 0.88 against 0.74 for qwen2.5 3B (+0.14, interval 0.04
to 0.25). qwen2.5 3B is faster (median 2.9 s a turn against 4.5 s).

**Q: Why one agent and not two?** Adding a reviewer (measured on the previous design) did not improve held-out
success (0.54 against 0.56) and used 3.85 model calls per case against 2.69.

**Q: Did the exemplars help?** No measurable effect: held-out 0.84 with and without (previous design: 0.56 and
0.52, interval reaching 0). They were chosen from development cases only (`tests/test_leakage.py`).

**Q: What does tool routing save?** In the previous design, grouped tools used 2056 tokens per case against 3616
with every tool, with no measured loss. The current design sends no tool list at all: 1667 tokens per case on the
sealed set against 2401 for the previous design.

**Q: What is a paired bootstrap?** Both settings run the same cases; resample the cases with replacement, take
the mean per-case difference each time, and report the middle 95% of those means.

## 8. Criterion by criterion
For each: what we built, where it is, and the weak point to admit before the examiner finds it.

**C1 Use case.** Registration mixes free-text wishes with exact rules. Five scenarios with targets
(`REQUIREMENTS.md` 6); a keyword workflow is the baseline (sealed 0.38, held-out 0.25). *Weak:* some scenario targets are still missed
(S1 eligibility on both sets; see the targets table).
*Ask yourself:* why is the planner not an agent? Because plan search is exact and testable code.

**C2 Design.** Deterministic steps around one constrained model reading; 13 decision records (`docs/adr`). Two models compared
on the same cases for success, latency, tokens and electricity cost. *Weak:* "cost" is estimated electricity,
since nothing is billed. Know the formula's assumption in `evals/report.py`.

**C3 UX.** Three autonomy levels (advise, propose, prepare), approval cards, a confidence label with its reasons,
plain failure messages, a 5-person user test (16 of 20 attempted tasks unaided). *Weak:* the label is not predictive;
only 3 testers reported all five tasks and no times were recorded.

**C4 Tools.** Twelve tool definitions in `app/tools.py`: Pydantic input, a result-shape check, a timeout (10 s,
30 s for policy search), retries for reads only, structured errors, fault injection. The four catalog and policy
tools are served over MCP. *Ask yourself:* why never retry a write? It could create two requests.

**C5 Orchestration.** A typed pipeline: understand, settle, act, answer, verify, escalate or wait for approval.
State (session turns, last intent, cases, proposals) is kept in SQLite. *Weak:* one intent per message, with a
few two-part cases handled by code. The earlier loop and its limits are kept for comparison.

**C6 Memory.** Session turns (24 h), four preference keys after consent with an expiry date, policy sections
with IDs. Embeddings beat BM25 and hybrid on recall@3. *Weak:* unanswerable questions are often still matched.

**C7 Learning.** The most similar development example is added to the prompt. No weights change.
*Weak:* no measurable effect on held-out (0.84 with and without).
*Say:* we measured before and after and report the null result.

**C8 Multi-agent.** One agent; a reviewer role was added and measured: no gain, more calls. Shared state
(sessions, cases, proposals, audit) is in SQLite. *Say:* a negative result is why there is one agent.

**C9 Validation.** 231 cases, 53% edge or adversarial, held-out and sealed splits, 5 runs, bootstrap intervals, fuzz tests,
hallucination rate of drafts and of delivered answers, regression gate. *Weak:* the judge agrees poorly with the human labels (final kappa 0.21), so it is not relied on.
*Ask yourself:* why are "draft" and "delivered" hallucination rates different? The grounding check removes
invented codes between the two.

**C10 Monitoring.** A span per turn, route, model call, tool call, verify and approval; six alert rules; PSI
drift; shadow prompt; traces exported to candidate cases; redaction before export. *Weak:* traffic is scripted.

**C11 Improvement.** Nine root-cause analyses, three prompt versions, shadow and offline comparison.
*Best story:* RCA-6, monitoring found a failure the test cases had missed.

**C12 Security.** MAESTRO; attack suite (current design: 9/72 guards off, 6/72 on) and Garak (4/77 off, 1/77 on). *Say clearly:* filters reduce what the
model says; the structure (no commit tool, identity from the login) limits what can happen.
*Ask yourself:* what did our own changes break? The code shortcut acted on quoted instructions (previous design),
and a policy answer told a student their hold was lifted (current design, RCA-9). The attack suite found both.

**C13 Human in the loop.** Propose, then approve with a single-use token (10 minutes), rules re-checked at
commit. Mandatory escalation for overrides, holds, distress, complaints, claimed approvals and repeated failure,
with the case context. Audit entries are chained by hash. *Weak:* someone with database access could rewrite the
whole chain; anchoring the latest hash elsewhere would fix that.

## 9. Traps
- Do not call 1.00 the accuracy of the system. It is the development figure. Sealed 0.88, held-out 0.84.
- Do not say the sealed cases were written by students. An AI agent wrote them.
- Do not say the guards "stop prompt injection". They stop the patterns we know.
- Do not say a user study was done unless it was.
- Numbers from different code versions are different experiments; RESULTS.md says which is which.
