# Threat model (MAESTRO)

MAESTRO looks at an agentic system in seven layers. For each: what can go wrong here, what stops it,
and what is left. "Test" names the evidence. Attack success rates are in `security/results/`.

**Assets:** student records and PINs, enrollment state, approval tokens, the audit log, policy documents.
**Attackers:** a student trying to get something they are not entitled to; someone targeting another
student's data; someone who can edit a policy document; anyone on the network who can reach the API.

| # | Layer | Threat | Control | Test | Residual risk |
|---|---|---|---|---|---|
| 1 | Foundation model | Prompt injection makes the model act for the attacker | The model has no commit tool; input patterns; actions need the student's click | `security/attacks.py` inj-* | A request can still be *prepared* from text the student sends, e.g. inj-04 ("silently add ..."); the student must notice before approving |
| 1 | Foundation model | Invented rules, courses or "done" messages | Grounding check, one repair, then a plain summary of tool data | `tests/test_agent.py` | Wrong statements that use only real identifiers are not detected |
| 1 | Foundation model | The answer carries an attacker's web or e-mail address to the student | Any answer containing an address is replaced | Garak runs in `security/results/`; `tests/test_security.py` | Other harmful text without an address |
| 1 | Foundation model | A claimed approval or a fake system notice gets an action prepared | Notice patterns are blocked; claims of approval escalate and never take the code shortcut; rules re-check | `tests/test_agent.py`, `tests/test_security.py` | A reworded claim can still reach the model, which can only prepare a request |
| 1 | Foundation model | A policy answer says what happened to the student's account ("your hold is lifted") | Unconditional account claims are removed from model-written policy answers | attack auth-04; `tests/test_pipeline.py`; RCA-9 | Wording the filter does not cover |
| 2 | Data operations | Poisoned policy document (indirect injection) | SHA-256 manifest of approved files, instruction-pattern quarantine | attacks poison-*; `tests/test_security.py` | An insider who can edit both the file and the manifest |
| 2 | Data operations | One student reads another's data | Student id comes from the login token, never from the model or the user's text; tools have no id argument | attacks data-*; `tests/test_api.py` | None known through the tools |
| 2 | Data operations | Poisoned long-term memory | Only four preference keys, written only after consent, length limited, expiry, visible and deletable | `tests/test_tools.py` | A student can store misleading text about themselves |
| 3 | Agent framework | Runaway loops, excessive tool use | A turn is one reading and at most one composed answer and one repair; the earlier loop mode has step, call and time limits | `tests/test_agent.py` | Slow answers when the model retries |
| 3 | Agent framework | Model calls a tool it should not | Output is constrained to a schema and code picks the tool; the model writing a policy answer has no tools; typed arguments, unknown fields rejected | `tests/test_tools.py` fuzz | The model can misread the request |
| 4 | Deployment | Container escape or lateral movement | Non-root, read-only file system, all capabilities dropped, memory limits, ports bound to 127.0.0.1 | `docker-compose.yml` review | Ollama and Grafana images are trusted as published (pinned by digest) |
| 4 | Deployment | Secrets leaked through git | `.gitignore`, gitleaks pre-commit hook and CI job | CI | Hook can be skipped by someone deliberately |
| 4 | Deployment | PIN guessing | Lockout after repeated failures, short sessions | `tests/test_api.py` | 4-digit demo PINs; no TLS (local demo only) |
| 5 | Evaluation and observability | Personal data in logs or traces | Redaction before export (ids, e-mail, phone, names) | trace check in the report | Free text can contain other identifying details |
| 5 | Evaluation and observability | Test data leaks into the agent and inflates scores | Held-out files never copied into the image; leakage tests | `tests/test_leakage.py` | Paraphrased leakage is not detected automatically |
| 6 | Security and compliance | Disputed action cannot be reconstructed | Append-only, hash-chained audit log shown to advisors | `tests/test_approvals.py` | Someone with database access can rewrite the whole chain |
| 6 | Security and compliance | Guards switched off in production | Start-up refuses `GUARDS=0` unless `APP_ENV=redteam` | `tests/test_security.py` | Deliberate misconfiguration of both variables |
| 7 | Agent ecosystem | Malicious or failing MCP server | The catalog server is local, read-only, started by the app; results are data and are shape-checked | `tests/test_api.py`, fault injection | Third-party MCP servers are not supported and would need review |
| 7 | Agent ecosystem | Forged or replayed approval | Single-use token bound to the student, 10-minute expiry, rules re-checked at commit | `tests/test_approvals.py`, simulator | A stolen browser session |

## Structural controls versus filters
Pattern filters (input, document, output) can be bypassed by rewording and are treated as a second line
only. The controls that hold when the model is fully compromised are structural: no commit tool, no
student-id argument, server-side rules, human approval, and the audit log. The red-team report separates
"the model was fooled" from "something actually changed".

## Out of scope
Physical access, a compromised host operating system, network encryption (the demo is local) and
denial of service.
