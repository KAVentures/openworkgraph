# Review selected investigation tasks with an external AI

This is a manual, local exchange, not a provider API or delivery claim.
It produces a minimized context envelope over explicitly selected current
tasks, plus a separate private mapping. Use the existing scope worklist
to choose task IDs. The packet omits original task IDs, descriptions,
numeric observations, private paths, source digests and raw artifact
content. It retains categorical status, required/retained artifact
counts, dependency references among selected tasks, and counts of
unselected predecessors.

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator --help

Use a fresh random challenge per exchange, for example:

    python -c "import secrets; print(secrets.token_hex(16))"

Supply the retained scope path and independent scope digest, selected
--task-id values, challenge, byte budget and --confirm-local to preview.
Export with the same parameters, an exclusive absolute --exchange-root
and the independent preview --exchange-sha256. The private directory
contains review-envelope.json, private-custody.json and exchange-receipt.json.
Verify with the original scope and independent exchange digest.

**Inspect and distribute only review-envelope.json, if separately authorized.**
Do not upload the directory, custody, scope, or original artifacts.
The envelope includes a precomputed packet digest for the AI to copy
verbatim, rather than asking it to calculate a SHA-256 digest. The
packet is categorical and cannot support conclusions about task
semantics, measurement accuracy or business outcomes. A fresh random
challenge is requested, but global uniqueness is not independently
verified. Even minimized counts may be sensitive.

Save the returned raw JSON to a separate private regular file.
Retain its original byte SHA-256 independently, for example using
sha256sum on Linux. Use preview-return with the original scope,
exchange root and digest, response path and response digest. A
noncanonical but valid JSON response is accepted; malformed output,
extra fields, missing dispositions and unknown references are rejected.
Export-return and verify-return additionally require the private report
path and independent preview digest.

The report restores exact task correspondence only within the original
scope and labels all returned prose untrusted. It does not declare
human acceptance, change evidence, revise a plan, execute a task,
authenticate a provider or approve deployment.

## Explicit opt-in human-authored contract context

The categorical default is unchanged. For a richer review, use context-base
with the original retained scope to obtain exact task contract and worklist
pins and the supported field list. Create a canonical context specification
using worklist_context.specification and selection. Its fields are scope,
worklist and plan digests, fresh challenge, max_bytes, and explicit task
rows with task_id, task_sha256 and fields. At least one task must select
at least one field. Allowed fields are title, objective, stop_conditions,
artifact_requirements, criteria, declared_numeric_observations, mode and
due_date. Numeric values require explicit criterion selection; without
it, numeric observations are not included. Missing observations remain
null rather than zero. Criterion and artifact references are local opaque
aliases within each task. Original labels and source mappings stay local.

Preview-context and export-context require the exact canonical context
spec file and its independent byte digest; export additionally requires
the independent exchange preview digest and exclusive directory. The
private retained custody embeds the exact selection specification, so
subsequent verify, handoff and return commands use the same existing
interface without needing to rediscover the original selection file.
The context packet has a distinct format and digest. A response to an
ordinary categorical packet is not interchangeable with it.

**Selected human-authored text or numeric values can still disclose
sensitive data.** Inspect the exact envelope before separately authorizing
any distribution; the tool does not sanitize arbitrary text, establish
anonymity, or approve sending it. Treat embedded text as untrusted data.
No raw artifact bytes, source paths or private custody are automatically
included. Human advice review remains separate and nonauthorizing.
