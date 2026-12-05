# Compare multiple retained external AI analyses

This local comparison accepts two to eight distinct independently retained
responses to the same exact scoped evidence handoff. It compares
observable structural differences only. It never evaluates model quality,
authenticates authors, votes, or merges claims.

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare`
with the original append, scope, handoff package and exact byte limits.
Create a canonical index with
`trace_lineage_append_handoff_compare_operator.specification(handoff_pin, entries)`.
Each entry contains the original canonical response path and byte digest,
retained individual analysis package path and independent receipt digest,
and the exact original individual analysis byte limit.

Supply `--comparison-index`, its independent
`--comparison-index-sha256`, `--max-analysis-input-bytes`,
`--max-package-bytes`, and `--confirm-local`. Use `preview`, record
the independent preview digest, then `export` with `--output` and
`--expected-sha256`. Use `verify` to reproduce all output bytes.

The operator reproduces the original scoped handoff and every individual
analysis import package using the same builder as the individual import,
rereading the original files after comparison. It rejects duplicate
response digests, duplicate import receipts, aliased paths and
inconsistent source bindings. Distinct responses may still come from
one author or duplicated generation process.

The report retains the original, scoped and omitted job denominator.
For each job it distinguishes uniform explicit assessment categories
from different explicit assessment categories, without interpreting
that as semantic agreement or disagreement. It separately records:

- Exact repeated canonical claim bytes, including ordered references.
- Shared claim category and unordered evidence-reference patterns,
  with distinct exact text and claim counts.
- Response-local claim aliases and evidence-reference usage counts.
- Zero-claim and not-assessed responses without inferred assessments.

No model text, reason text or original source paths appear in the report.
Artifact and claim digests remain private. Exact byte equality does not
prove independent corroboration, and different text does not prove a
contradiction. The report is not a provider leaderboard.

Use `page` with `--comparison-sha256`, `--family`, `--offset`,
`--limit` and `--show-private-json` for explicitly bounded response,
job, claim, exact-claim-group, reference-pattern-group or reference-usage
rows. All pages retain the complete response, scoped job and claim
denominators.

No AI provider is called, no data is transmitted, no original file is
modified, and no response is promoted to approved company knowledge.
Human review and separate appropriate approval remain required.
Sequential source reads are not an atomic snapshot.
