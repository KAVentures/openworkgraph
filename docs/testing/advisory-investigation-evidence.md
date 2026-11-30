# Private investigation evidence intake

Every proposed investigation task has an explicit local declaration:
not_started_declared, blocked_declared or evidence_retained_declared.
Each required artifact is independently declared retained or not_retained.
Retained content must match the declared exact byte count and SHA-256.
Missing slots carry null digests and sizes; no source is discovered
automatically.

Numeric criteria refer to an explicit canonical observation artifact.
Its schema binds the original task ID and digest, artifact ID, and
each declared criterion ID, metric, unit and integer value. An omitted
observation remains null, while a genuine declared zero is retained.

The projection evaluates only at-most, at-least or equality thresholds.
It preserves each original criterion and its observed value. A dependent
task with local passing criteria remains predecessor_not_evidenced
unless all its declared predecessors have retained criteria-met
dispositions. A blocked declaration remains blocked even when bytes
are present.

Exact artifact bytes do not establish authenticity, correct measurement,
actual execution, independence, approval, or a real business outcome.
The output contains private metadata and categorical declared values,
not arbitrary artifact contents. No commands or artifact text execute.
