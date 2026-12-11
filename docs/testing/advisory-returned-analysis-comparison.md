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

## Scoped human comparison inspection and dispositions

Use the separate `customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison-review` route with all originating comparison
bindings and independently retained --returned-comparison-package
and its digest. Select explicit question aliases in canonical order
using repeated --question flags. Scope preview/export/verify retains
the exact chosen question rows, not a selection of model winners.

Pass the retained --review-scope, digest and
--max-comparison-inspection-bytes to inspection-preview/export/verify.
The package includes an escaped static offline HTML inspection of
only the selected human questions, their exact selected excerpts,
each original response assessment and each individual claim/quote,
a canonical blank disposition worksheet, and receipt. No model
text is executed. Do not copy its contents outside the private
authorized environment.

Use choices_value(template_pin, choices) to author a canonical
choices file. Every selected comparison claim occurrence must
explicitly record its reference, row digest, disposition and private
reason. States: unreviewed (null reason), declined,
requires_independent_verification, candidate_for_separate_evaluation.
The last three require private single-line reasons. No disposition
is transferred between identical claim occurrences. A candidate is
not approved knowledge or permission to act.

Use declaration-preview/export/verify with the original retained
--returned-comparison-inspection and digest, --review-choices and
digest. Then result-preview/export/verify with --review-declaration,
digest and --max-comparison-review-bytes. The retained result keeps
the private declaration separate from a text-free summary that
preserves original, selected and omitted question/claim denominators
and independent dispositions. A question with zero claims is not
counted as reviewed or resolved. No provider or source system is
contacted and no human identity or semantic judgment is authenticated.

### Offline choices workbench

The static original inspection remains immutable. Use the separate
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison-workbench` route with all original inspection bindings, independently
retained --returned-comparison-inspection and its digest,
--max-review-workbench-bytes and --confirm-local. Preview, export and
verify reproduce the original inspection; the workbench package
contains an exact copy of the static inspection and its blank
worksheet, an offline authoring page and receipt.

Open private-returned-comparison-review-workbench.html locally.
The linked inspection tab contains the original questions, claims
and quotes. The authoring page shows only exact claim aliases and
row digests. All choices begin unresolved. Select every occurrence
explicitly and enter a private reason when required. Final download
produces the canonical choices input for declaration-preview/export.
Record its SHA-256 independently.

Save an explicit private checkpoint when interrupted. Its format is
different from final choices and must not be submitted to the
declaration operator. Restore a checkpoint or final choices by
choosing the local file, entering the independently recorded digest
and confirming replacement of unsaved choices. Unresolved rows
stay unresolved. No automatic storage, external request, inferred
disposition or source execution occurs. The browser does not replace
authoritative local declaration validation.

### Batch import multiple raw analyses

To avoid replaying the complete original evidence chain separately
for every raw response import, use the local
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-analysis-batch` route. Build a private canonical index using
index(question_package_pin, entries) with two to six absolute private
raw response paths, independent raw SHA-256 digests and per-import
byte budgets. The retained original question package and its full
source bindings are mandatory.

Use batch-preview/export/verify with --raw-response-index,
--raw-response-index-sha256, --max-analysis-batch-bytes and
--confirm-local. The exact question package is reproduced once per
operation. Every original raw response is independently parsed,
validated and checked against the same question context, and retained
in a fixed private-analysis-NNN directory using the unchanged
single-response import format. The batch receipt accounts for all
nested bytes and raw/canonical identities. It is written last; a
partial export cannot verify. No provider is contacted.

Use index-preview/export/verify with the original batch bindings,
--retained-analysis-batch and its independent digest. This operation
reproduces the batch and writes a canonical private comparison index
referencing the original raw input paths and retained subdirectories.
The index must be outside the batch and original source population;
its paths are not printed by the CLI. Use the resulting index directly
with the standard returned-comparison route. Canonical duplicates
remain distinct raw occurrences. The batch does not authenticate
providers, establish independence, verify semantics, or authorize any
workflow action. Sequential reads do not constitute an atomic snapshot.
