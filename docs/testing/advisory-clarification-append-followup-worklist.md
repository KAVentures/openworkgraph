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
instructions, an exact standard JSON Schema for evidence-plan proposals,
an intentionally incomplete blank response worksheet, and exact receipt. The original, selected and omitted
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


## Import an untrusted structured evidence plan

The optional external AI response must use the exact worklist digest
and ordered Fxxx item roster. Every selected item explicitly uses
not_assessed (no requests), clarification_required (human clarification
only), or evidence_plan_provided (one to four proposed requests).
A request has a typed evidence category, bounded question and desired
evidence text, proposed access class and distinct item-local evidence
references. Human clarification must be human-supplied only; even a
proposed read-only source access class requires separate authorization.

The standard Draft 2020-12 response schema is optional for clients that
support its dialect. It does not replace local validation, Unicode and
byte limits, or human review. The blank response is incomplete.

Use the separate dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-followup-analysis`
with the original full review/worklist bindings and
`--worklist-package`, its independent digest, `--max-worklist-bytes`,
`--raw-response`, its independent SHA-256, `--max-import-bytes`,
and `--confirm-local`. Preview, export, and verify in the usual way.

The importer accepts one strict UTF-8 JSON object, including ordinary
pretty-printed JSON; it refuses duplicate keys, surrounding prose,
Markdown fences, nonfinite constants, invalid references, missing
item assessments and authorization fields. Raw original bytes and
canonical response bytes are retained separately, together with a
text-free validation summary and exact receipt. Repeated exact
requests across selected items remain distinct occurrences; no
automatic merge or execution occurs. The summary can be paginated
by items, requests or exact repeated request groups.

A structurally valid proposed evidence requirement is not retrieved
evidence, source truth, authorization, a business decision, or an
instruction to execute. The worklist and its responses remain private.
No provider or source system is contacted by the local operators.
