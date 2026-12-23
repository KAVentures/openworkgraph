# Private clarification progress observation history

Refs #1663, #1726. This is a read-only comparison of **retained progress
reports**, not a new source verification or review process. It answers:
which exact human review bindings were supplied at each observation,
which bindings disappeared from the supplied population, and which
recorded dispositions changed?

## Workflow

1. Independently reproduce each desired progress report with the
   existing source-bound `customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-progress`
   command. Export and retain each separately. Record both the logical
   report digest and SHA-256 of the entire canonical file. Do not
   overwrite prior reports.
2. Provide 2–12 reports from the same immutable prepared review
   package, in explicit observation order. The order is not independently
   verified chronology. The combined canonical input is bounded to 64 MiB.
3. Preview the history. By default the CLI emits only the logical
   history digest. Use `--show-private-json` only in an authorized local
   review setting.
4. Export to a fresh distinct private file with the exact independently
   retained preview digest, or verify an existing retained history with
   the same inputs and digest. Original artifacts are re-read after
   inspection; the operation does not offer a multi-file atomic snapshot.
5. For focused review, page changed claim summaries within an explicit
   adjacent transition and exact history digest. Use the returned next
   offset with the same history and filter. The complete history retains
   all jobs, including zero-claim jobs with changed binding availability.

Run the standalone module or the existing advisory investigation
dispatcher with the command:

```text
customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-history preview
  --snapshot /private/progress-first.json FILE_SHA256 PROGRESS_SHA256
  --snapshot /private/progress-second.json FILE_SHA256 PROGRESS_SHA256
  --confirm-local
```

The example is line-wrapped for readability. Use actual independently
recorded SHA-256 digests and private paths. For export/verify use the same
snapshot arguments and add `--output` and `--expected-sha256`. For page
use the same snapshot arguments, `--history-sha256`, `--transition`,
`--offset`, `--limit`, optionally `--changed-jobs-only`, and explicit
`--show-private-json`.

## Interpretation and boundaries

- Every retained report, job, claim identity and original citation
  denominator is checked against the exact frozen population. Unknown
  fields and inconsistent aggregate arithmetic are refused. A digest
  is an integrity binding, not independent source truth.
- Missing review bindings are not proof that a review was revoked, lost,
  or never happened. Reappearing bindings are not new independent evidence.
- A zero-claim review remains distinct from missing review input or
  completed nonempty claim dispositions.
- Claim changes report declared states and unreviewed citation counts.
  The original progress report does not expose per-citation identities;
  aggregate citation-state deltas cannot identify individual citation
  changes or swaps. Identical counts are not proof of unchanged meaning.
- Changed review identity is reported even when visible state counts
  are unchanged. Reuse of the same review digest for inconsistent
  retained rows is rejected, including across intervening observations.
- No text, reason bytes, source paths, provider credentials or automatic
  transmission are added to the result. Private stable identifiers and
  human-declared dispositions remain sensitive.
- No recommendation, approval, semantic truth, question answer, gate
  resolution, coverage modification or execution authority is derived.
  The existing source-bound progress, trace and reconciliation
  operations remain authoritative.
- Synthetic and retained fixture tests check structural behavior; they
  do not establish production readiness or real customer outcomes.
