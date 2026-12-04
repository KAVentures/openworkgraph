# Human-selected follow-up evidence worklist

A human disposition of a model claim is not approval, and an exact
repeated claim is not independent corroboration. This local workflow
creates another compact evidence handoff from explicitly selected
reviewed claim occurrences, so an existing external AI can reason about
further evidence needs without receiving the original model response or
private review reasons.

## Inspect eligible occurrences

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-followup`.
Supply the complete original bindings from comparison review result
export, including original append, scope, handoff, comparison index,
comparison package, template and declaration, exact independent digests
and byte limits. Also supply the retained `--review-package`, its
independent `--review-package-sha256`, and `--confirm-local`.

Run `candidates --show-private-json` for a text-free roster. Only
occurrences explicitly marked needs_more_evidence or
candidate_for_human_followup are eligible. Unreviewed and rejected
occurrences are not eligible. Nothing is selected automatically.

## Explicit scope

Use the helper `choices_value(review_summary_pin, mode, choices)`
to create a separate canonical choices file. Each tuple contains the
exact original response-local claim occurrence alias and a nullable
new human follow-up request. Select claims in original comparison
order, at most 100. Choose one mode:

- `references_only`: every request must be null; do not infer a reason.
- `explicit_human_requests`: each selected occurrence requires new
  bounded single-line human request text. The original model text
  and original private review reason are never copied automatically.

Human request text may itself contain sensitive information. Keep the
choices and scope private, and only provide a separately authorized
worklist to an existing external AI. Explicit selection is not a
permission to distribute or act.

Run `scope-preview` with `--choices` and its independent
`--choices-sha256`. Retain the exact canonical scope using
`scope-export` with `--output` and `--expected-sha256`.
Use `scope-verify` to reproduce it. The scope binds the exact review
and each selected reviewed-claim row digest. Text-bearing scope output
cannot be printed through the CLI.

## Export and verify

Run `package-preview` with `--followup-scope`, its independent
`--followup-scope-sha256`, and `--max-package-bytes`.
Export to a new exclusive private directory and verify via the usual
`package-export` and `package-verify` operations.

The package contains a compact follow-up worklist JSON, fixed analysis
instructions, and exact receipt. The original, selected and omitted
claim occurrence counts and dispositions remain distinct. Distinct
response and exact claim counts are descriptive, not additive. The
evidence roster contains only the aliases explicitly referenced by
selected occurrences. A job-level reference never expands to its
uncited occurrence identities, and omitted claims are not treated as
resolved or rejected. Each worklist item has a local Fxxx reference.

Use `page` with `--worklist-sha256`, `--family`, `--offset`,
`--limit` and `--show-private-json` to inspect bounded text-free
evidence or references-only item rows. The text-bearing item family
must be inspected from the retained private file instead of printed.

The original human review, comparison and handoff are independently
reproduced. No new source evidence is retrieved, model claim verified,
priority inferred, provider invoked, or source action executed.
Sequential reads are not an atomic source snapshot. Any external
AI's subsequent proposals require separate human review and appropriate
company-controlled source verification and authorization.
