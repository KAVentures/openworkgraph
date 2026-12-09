# Explicit minimized release review request

Select exact original rows from a verified release context chain. A private
row catalog for an explicitly selected stage/page provides each row ordinal
and digest. The selection binds the exact chain digest, stage, page and row.
Repeated exact rows from overlapping queries are rejected.

The request contains packet-local opaque case and group aliases, release
ordinals, bounded metric semantics, numeric denominators, missingness and
categorical retention transitions. Original labels, dates, source digests,
paths and raw artifacts are excluded by an allowlist. Numeric facts can still
be sensitive; minimization is not anonymization or disclosure approval.

The request envelope explicitly supplies the exact canonical packet digest.
An external agent can echo it rather than attempting to compute a hash.
Private custody separately retains the original row and page references and
alias mapping. Never distribute the private custody artifact.

Returned advice must use the exact packet digest, declared proposal
categories, and nonempty references to selected facts. Duplicate JSON
keys, unknown references, extra fields and unbounded text are refused.
A structurally valid return remains untrusted, not verified advice,
execution authority, provider delivery or measured business outcome.
