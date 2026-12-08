# Independent evaluation handoff for explicitly reviewed claim occurrences

The human comparison review is a record of dispositions, not a proof
of source truth or approval. A user may now prepare a bounded local
handoff for independent evaluation of explicitly selected occurrences
with disposition requires_independent_verification or
candidate_for_separate_evaluation. Unreviewed and declined occurrences
are ineligible. Identical claim text never transfers a disposition.

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-reviewed-claim-evaluation`
with the complete original review-result bindings and independently
retained --retained-comparison-review and its digest. Roster requires
--confirm-local and --show-private-json. It exposes eligible aliases,
row digests, counts and categories only, without private review reasons.

Select explicit ordered --claim aliases, --mode metadata_only or
claim_and_exact_quotes, and --evaluation-task identify_missing_verification,
propose_independent_source_check or assess_limits_of_supplied_evidence.
Use scope-preview/export/verify. The scope binds the exact review and
each original and review row identity. No claim is automatically chosen.

Use package-preview/export/verify with retained --evaluation-scope,
its digest and --max-evaluation-package-bytes. The package contains
canonical context, fixed plain-text instructions and receipt. Metadata
mode includes no original question, claim or quote text. Quote mode
copies selected original questions, exact selected claims and their
already validated quote slices only; it does not copy full source
excerpts, unselected claims, original private reasons or local paths.
Quote-byte memberships and distinct byte ranges are counted separately.
A metadata-only original context still cannot acquire source bytes.

The operator reproduces the retained comparison review, including the
common original question and raw analyses, and verifies the exact
retained review artifacts. No source/provider call is made. Neither
human disposition nor exact quote integrity establishes entailment,
truth, completeness, corroboration, or permission to act. Context
can contain sensitive original text and identities. Separate human
privacy review and company authorization are required before any
external disclosure or source access. No external send path is provided.

## Return an independent verification proposal

The evaluation package includes the standard Draft 2020-12 response
schema and an intentionally unresolved blank response. Each Vxxx
occurrence requires one explicit assessment: not_assessed (no items),
insufficient_context (missing information or unresolved limits), or
verification_plan_proposed (at least one proposed independent source,
scope/authorization, or comparison/reconciliation check). A maximum
of five bounded single-line items per occurrence is allowed; each
must explicitly reference distinct sorted evidence aliases already
bound to that claim. No new source content, quote evidence, approval,
or verification result is accepted in this response contract.

Use the separate `customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-reviewed-claim-evaluation-response` route with all original evaluation
scope and package bindings, independently retained
--retained-evaluation-package and its digest, --raw-evaluation-response,
its digest, --max-evaluation-import-bytes and --confirm-local.
Preview/export/verify replays the original retained evaluation
package and retains exact raw JSON, canonical JSON, a text-free
validation and receipt. No malformed JSON is repaired. Pages provide
bounded claims, items or exact_repeated_item_groups metadata.

The schema validates structural constraints, while the authoritative
Python validator additionally enforces exact roster, byte and text
constraints. The output is an untrusted proposal, never a completed
verification or an executable action. Separate human review and
independent authorized source access are required. No prior
disposition changes and no evaluation result is automatically accepted.
