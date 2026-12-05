# Source-bound human decision append custody

The ordinary multi-package lineage append validates an exact selection.
A selection alone does not establish that it came from a particular
retained human declaration or conflict resolution. This additional
workflow independently reproduces the originating decision package
and the authoritative append together, and preserves both identities.

## Origin types and source file

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-append`
with the same source-history, multi-package trace index and independently
current portfolio arguments as the lineage review route.

Create a canonical source descriptor using
`trace_lineage_decision_append_operator.specification(kind, lineage_pin,
decision_root, decision_pin, decision_maximum, origin)`.

The common fields bind the exact current lineage, original retained
decision package path, independent receipt digest and exact original
byte maximum. There are two supported provenance kinds:

- `single_declaration`: supply the original scope path and digest,
  retained review directory and digest, original review byte maximum,
  and separate human declaration path and byte digest.
- `collated_declarations`: supply the original worksheet index path
  and digest, retained explicit resolution path and byte digest.

The helper validates disjoint canonical private paths and bounded
input sizes. The underlying source operators independently reproduce
all original review and decision artifacts. A decision package with
no selected occurrence is not an append input, even if the package
is valid. Do not copy a selection file out and treat its digest as
proof of its originating human decision.

## Preview, export, and verify

Use `preview` with `--decision-source`, `--decision-source-sha256`,
`--max-append-bytes` (the ordinary lineage append bound) and
`--max-package-bytes` (the complete custody package bound).
Retain the independently recorded preview digest. Export to an
exclusive private directory with `export` and the preview digest;
use `verify` to reproduce all retained bytes.

The operator reproduces the source decision and exact ordinary
selection in memory, then independently reproduces the current
lineage and uses the existing authoritative portfolio append.
It checks all selected session identities and the declared retained
arrival order. No nonselected prepared job may change retention
state. An already-retained job's prior session ordinal, review and
trace identities are preserved.

The output includes the ordinary lineage append artifacts
byte-for-byte, plus `private-lineage-decision-append-audit.json`
and `private-lineage-decision-append-receipt.json`. The latter
binds the source descriptor, originating decision package, exact
selection, ordinary append, authoritative transition and audit.

The audit maintains the complete frozen prepared-job denominator:
newly retained selected jobs, explicitly deferred jobs, and jobs
outside the decision scope. A deferred job is not rejected or
implicitly retained. An omitted job has no inferred human decision.
If a job was already retained before this append, its original
retention is not counted as a new session.

The ordinary next coverage index remains compatible with existing
portfolio verification. Its paths are private. The prior index,
review, declarations and original trace packages are unchanged.

## Limits

Source inputs and retained packages are independently rechecked
after the append projection, not merely matched by a claimed digest.
Reads are sequential, not a transactional snapshot. This workflow
does not authenticate authors or establish independent reviewers,
business approval, semantic relevance, source truth, actual latest
review chronology, question resolution, gate clearance, execution
authority or permission for external distribution.
