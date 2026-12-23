# Human-authored returned evidence questions and analysis

The manual evidence handoff retains selected metadata or exact UTF-8
excerpts but does not choose an analytical task. This workflow binds
one explicit human-authored question per selected collection item to
exact evidence aliases. The questions are not inferred by OWG.

## Select exact questions and evidence

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-questions`
with the originating full evidence handoff bindings, exact retained
handoff package and its independent digest. Run roster with
--show-private-json for a text-free membership roster.

Create a separate canonical choices file via choices_value(package_pin,
choices), where each tuple contains the exact Mxxx collection reference,
new human question text, and distinct sorted Exxx aliases with that
collection membership. Up to 50 questions and 12 references per question
are supported. One question per collection item; preserve item order.
Questions must be bounded single-line text.

Use scope-preview/export/verify with --choices and its independent
digest. Human question text is not printed by the CLI. Use
package-preview/export/verify with --question-scope,
--question-scope-sha256 and --max-question-package-bytes.

The local package contains scoped context, fixed instructions, a
standard Draft 2020-12 response schema, intentionally incomplete
blank worksheet and exact receipt. The context retains selected and
omitted evidence, membership, collection item and byte denominators;
it does not copy unselected excerpts or membership identities. A
shared selected excerpt appears once and links only to explicitly
selected questions. No automatic redaction, privacy or source
verification is performed. Separate human privacy review and company
authorization are required before any external disclosure.

## External response contract

Every Qxxx question has one explicit assessment:
- not_assessed: no claims.
- insufficient_context: one to five limitations or follow-up questions.
- candidate_interpretation_provided: excerpt mode only, at least one
  candidate interpretation, with exact quotes for every referenced alias.

Every claim has a category, bounded single-line text, sorted distinct
question-local evidence references, and a quotes list. Quotes specify
the Exxx alias, zero-based UTF-8 byte start, exclusive end and exact
quote text. Offsets are **relative to the selected excerpt**, not the
original file, character indices or JSON escape sequence. Each quote
is nonempty, at most 1000 bytes, and ranges are sorted and nonoverlapping
within the claim. At most four quotes per claim. Metadata-only mode
rejects quotes and candidate interpretations. The schema provides
structural assistance, but does not prove quote byte identity or
semantic entailment, and local validation remains mandatory.

## Import and inspect

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-analysis`
with complete original question package bindings, retained question
package, independent digest, --raw-analysis-response, its independent
SHA-256 and --max-analysis-import-bytes. Preview, export and verify
retain raw untrusted JSON bytes, canonical response bytes, text-free
validation and receipt. The strict importer does not repair malformed
JSON, strip Markdown fences or silently drop fields. The validation
reproduces originating question membership and checks exact quote
bytes; it does not authenticate a source, verify entailment, validate
semantic correctness, or establish that a question was resolved.

The page route with --validation-sha256, --family, --offset, --limit and
--show-private-json exposes bounded text-free question/claim/repeated
claim summaries. Quote byte counts are occurrence memberships, not
distinct source bytes. Identical claims remain separate occurrences.
No provider or source system is contacted, no external response is
authenticated, and no business action is authorized or executed.
