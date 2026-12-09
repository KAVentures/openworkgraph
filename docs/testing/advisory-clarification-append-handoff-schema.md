# Portable structured external-AI request

An external client that supports JSON Schema may be able to constrain
its output to the exact scoped handoff contract. This optional local
route exports a standard Draft 2020-12 response schema and compact
portable request description. It does not construct an API request
for any provider, call a provider, transmit data or guarantee that a
particular structured-output API accepts the schema dialect.

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-schema`
with the original append package, scope, handoff package and independent
digests/byte limits. Choose `--mode` as either
`schema_and_compact_context` or `schema_context_and_blank_worksheet`.
The first omits the redundant blank worksheet; the second embeds it
for clients that benefit from an example structure.

Supply `--max-portable-request-bytes`, `--max-package-bytes` and
`--confirm-local`. Use `preview`, retain its digest, then `export`
with an exclusive private output directory and independent preview
digest. Use `verify` to reproduce the original handoff and every
new output byte.

Outputs:
- `private-structured-response-schema.json`: standard JSON Schema
  with exact handoff/task binding, ordered job roster, local reference
  enums, explicit assessment and claim counts, and cross-job constraints.
- `private-portable-ai-request.json`: fixed portable instructions,
  original compact context and optional blank worksheet. The original
  retained handoff instructions remain bound by digest; no original
  private source text or paths are added.
- `private-structured-request-byte-profile.json`: exact serialized
  lengths of context, instructions, original worksheet, portable
  request and separate schema.
- `private-structured-request-receipt.json`: independent byte manifest
  and provenance bindings.

The schema uses standard features such as prefixItems, const, contains,
if/then and additionalProperties. Check your client's supported
subset before sharing any authorized private context. Do not silently
weaken the authoritative local validator to accommodate a client.
The schema is not a substitute for local validation: duplicate claim,
Unicode text and canonical byte rules still require local checks.
Semantic correctness, source truth, reviewer identity, approval and
execution authority are never established by schema validation.

The byte profile is not a token estimate or price quote. It excludes
provider-specific wrappers and tokenizer overhead; a structured schema
may itself increase input bytes. Compare the exact payload dimensions
before choosing which context mode to provide to an authorized client.
The existing raw response preparation and local analysis import routes
remain unchanged. The original handoff package is never modified.
