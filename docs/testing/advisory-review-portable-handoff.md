# Portable advisory handoff with an exact response schema

The earlier mixed evidence review packet intentionally omitted local
hashes and paths, but its return contract requires the exact packet
SHA-256. An external AI cannot reliably calculate that digest by
reading text. The portable handoff supplies the digest explicitly and
includes a concrete JSON Schema, without changing the existing packet.

Both commands support preview-handoff, export-handoff and
verify-handoff:

    python -m evals.task_context_pilot_delivery_advisory_mixed_review --help
    python -m evals.task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator --help

The mixed command requires the complete existing mixed context source
arguments and independently pinned retained review bundle. The
worklist command requires the independently pinned scope and exchange
bundle. Each reproduces the original selected packet and private
custody before generating the handoff. Preview returns the handoff's
byte SHA-256; export requires that exact digest and a new private
output file. Verify reproduces and checks its exact canonical bytes.
The max-handoff-bytes limit includes both the packet and schema.

Only the single exported handoff file is intended for separately
authorized distribution. Do not send the original scope, directory,
custody mapping, or receipt. The handoff includes the unchanged
minimized packet, its digest, exact selected opaque references,
closed-vocabulary return fields and bounded text fields. Use the
return_json_schema with a compatible structured-output client or
provide it as instructions to an external AI. Provider-specific JSON
Schema subsets differ; no provider compatibility is claimed.

The external AI copies packet_bytes_sha256 verbatim. Save its raw JSON
response separately and use the original preview-return/export-return
workflow. The original validator remains authoritative for exact
reference coverage, unique dispositions, consecutive proposal numbers,
cross-reference consistency, nonblank text, and byte budgets. JSON
Schema conformance alone is insufficient. Neither the handoff nor the
returned advice authorizes distribution, task execution, or deployment.
