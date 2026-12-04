# Compare retained returned-evidence analyses

The returned-analysis importer validates exact quote bytes against
one explicitly selected human question context. To compare several
supplied responses to that same context, use the separate
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison` route.

Build a private canonical index with the comparison operator's
index(question_package_pin, entries) helper. Each entry is an absolute
canonical private raw response path, its independently recorded
SHA-256, exact retained import package path and independently recorded
package digest, and its original import byte budget. Two to six
entries are allowed. Preserve explicit order. Identical raw bytes or
repeated import package identities are refused. Distinct raw formats
with identical canonical responses remain separate occurrences, not
evidence of independent generation.

Pass the complete original question package source bindings,
--question-package and its digest, --returned-analysis-index and its
digest, --max-returned-comparison-bytes and --confirm-local.
Preview, export and verify use the usual private output and independent
preview pin. The operator reproduces the common question package once,
reproduces each exact raw import, verifies the retained directory
contents, and rereads all retained imports, original raw files,
question package and index. No provider is contacted.

The report contains response aliases Bxxx, per-question assessment
category counts, exact question-local claim groups, response groups
and quote coverage. It explicitly distinguishes quote occurrence byte
memberships from the union of exact half-open byte ranges within each
selected excerpt. Shared excerpt coverage across multiple questions
is counted once in the global union. Unquoted bytes are not evidence
of irrelevance; exact quotes do not establish entailment. Categorical
agreement is not semantic agreement or a vote. Equal canonical
responses are never promoted to independently corroborated evidence.
No response is chosen or ranked.

The report excludes human questions, model claim text, quote text and
private local paths. Inspect a bounded report page by specifying
--comparison-sha256, --family, --offset, --limit and --show-private-json.
Families: responses, questions, claims, exact_claim_groups,
exact_response_groups, evidence_quote_coverage. Keep the report
private: local identities and content digests are sensitive metadata.

Separate human review, source verification and company-controlled
authorization are still required. This is descriptive evidence
comparison, not a workflow conclusion, verified answer, or action.
