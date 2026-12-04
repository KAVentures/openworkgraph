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
