# Local human review of compared external AI responses

A structural comparison is not consensus or a model-quality ranking.
This workflow retains explicit human dispositions for every original
claim occurrence in a same-handoff comparison, preserving exact
response-local aliases and claim digests. Identical claim bytes in
different responses do not automatically share dispositions.

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare-review`
with the same original append, scope, handoff and comparison-index
bindings used for the comparison export. Supply its exact independent
`--comparison-package-sha256`, retained `--comparison-package`,
`--max-comparison-bytes`, and `--confirm-local`.

Run `template-preview` and independently record its byte digest.
Use `template-export` to retain the blank canonical worksheet
with `--output` and `--expected-sha256`; `template-verify`
reproduces the exact bytes. Review the original untrusted response
files separately using their response-local aliases. The worksheet
contains no model text and every disposition begins unresolved.

Create a separate canonical choices file, using
`choices_value(template_pin, choices)` with ordered tuples of
claim occurrence alias, exact claim digest, disposition and nullable
review reason. Dispositions are unreviewed, rejected_for_followup,
needs_more_evidence, or candidate_for_human_followup. Unreviewed
requires null reason; every other state requires a private reason.
Each original claim occurrence must be represented exactly once,
even if several occurrences have the same digest.

Run `declaration-preview` with `--template`, `--template-sha256`,
`--choices`, and `--choices-sha256`. Retain the declaration using
`declaration-export` and its independent preview digest, or verify
with `declaration-verify`. Private reasons are not printed to the
terminal. Do not edit the original blank worksheet or response files.

Run `result-preview` with the exact original worksheet and the
separately retained `--declaration`, `--declaration-sha256`, and
`--max-review-bytes`. Use `result-export` for an exclusive private
output directory, and `result-verify` to reproduce its bytes.
The output contains the original declaration, text-free disposition
summary, and receipt.

The summary retains the complete original response, scoped job,
omitted job and claim occurrence denominators. It counts dispositions
by response, job, claim kind, cross-job claims, exact-claim groups,
and shared structural reference patterns. Different human dispositions
for repeated claim bytes remain visible, without inferring which
review is right. Zero-claim responses do not count as completed human
review. Candidate status is not approval; evidence requests are not
automatically executed. The original model claims, private reasons,
and all source artifacts stay separate and unchanged.

This is local artifact integrity and human disposition custody only.
No AI provider is invoked, no semantic agreement is adjudicated, no
source truth or reviewer identity is authenticated, and no data
distribution or execution authority is granted.
