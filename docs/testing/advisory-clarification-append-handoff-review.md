# Local human disposition of untrusted external AI analysis

The external-AI append handoff route returns a structurally validated
but untrusted model response. This separate workflow retains explicit
human dispositions for those exact model claims. It does not evaluate
claim correctness, authenticate a reviewer, approve company knowledge,
grant execution authority or automatically trigger evidence requests.

## Original retained input

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-review`.
Supply the complete original bindings from the handoff's analysis
import, including append package, scope, handoff package, original
model response, independent digests and byte limits. Also supply
`--analysis-package`, its independent `--analysis-package-sha256`,
`--max-review-bytes`, and `--confirm-local`.

Run `review-preview`, record its digest independently, then
`review-export` to an exclusive private output directory using
`--output` and `--expected-sha256`. Use `review-verify` to verify
the original review bytes. All original append, scope, handoff and
model-response artifacts are independently integrity-reproduced.

The package contains a static offline HTML review, an intentionally
incomplete blank human disposition worksheet, and an exact receipt.
The HTML escapes all untrusted model text, does not include scripts,
forms, external resources or provider calls, and visibly labels
model text as untrusted data rather than instructions. Keep this
private: unlike the compact evidence context, the HTML includes the
original model text and claim digests.

## Explicit dispositions

Each model claim has a local alias and exact digest, retained in
original order. Job-local claims use Jxx-Cxx, cross-job claims X-Cxx.
Every claim requires one explicit disposition:

- `unreviewed`: no review reason, and no inferred human review.
- `rejected_for_followup`: a private reason is mandatory.
- `needs_more_evidence`: a private reason is mandatory.
- `candidate_for_human_followup`: a private reason is mandatory.

Candidate status does not mean approved, true, source-verified,
safe to execute, or authorized. A request for additional evidence
is a human disposition only; OWG does not automatically request
or obtain it. A response containing zero claims is not counted as
completed human review. Omitted jobs receive no inferred disposition.

Create a separate canonical declaration using the exact original
response, validation result and blank worksheet digest, for example
through the pure `declaration` helper. Do not edit the blank
worksheet or original response package. Review reasons are bounded
private text; they are not included in the aggregate review summary.

## Retain and verify

Use `result-preview` with the original review-package path and
digest, its byte maximum, `--declaration` and
`--declaration-sha256`, and `--max-result-bytes`.
Export and verify via `result-export` and `result-verify`.

The output retains the original canonical human declaration
separately from a text-free summary and exact receipt. All original
claim identities and job denominators remain intact, with separate
counts by disposition, claim kind, job, and cross-job group.
Unreviewed claims and missing model assessments remain explicit.

This local integrity workflow preserves provenance and explicit
human decisions. It does not independently verify source truth,
claim semantics, human reviewer identity, business outcomes,
latest chronology, company approvals or authorization to transmit
or execute any information. Separate company-controlled approval
and source-bound evidence verification remain necessary.
