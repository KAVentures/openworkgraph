# Source-bound clarification observation history

Refs #1663, #1726, #1728. This tool augments the earlier artifact-only
progress comparison with exact human-declared citation changes and reason
digest changes. It does not interpret proposals, approve a declaration,
authenticate a reviewer, or verify external source truth.

## Prepare a history

First retain the original prepared review package and every human
declaration and reason index that contributed to each observed progress
report. Use the existing source-bound progress operator to reproduce the
report and record its logical digest. Do not edit an earlier declaration
in place.

Create a canonical compact JSON observation index. Each observation
contains its independently recorded progress digest and exact ordered
job bindings (an empty list means no binding is supplied). Repeated
observations are permitted, and can share immutable input files.
The Python helper `specification(package_pin, observations)` authors
the index from explicit tuples. It does not author review decisions.

Index shape:

```json
{
  "format": "openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-observations.v1",
  "prepared_review_package_sha256": "PACKAGE_DIGEST",
  "observations": [
    {
      "observation_ordinal": 1,
      "progress_sha256": "FIRST_PROGRESS_DIGEST",
      "reviews": []
    },
    {
      "observation_ordinal": 2,
      "progress_sha256": "SECOND_PROGRESS_DIGEST",
      "reviews": [
        {
          "job_ordinal": 1,
          "declaration_path": "/private/review.json",
          "declaration_bytes_sha256": "DECLARATION_DIGEST",
          "reason_index_path": "/private/reasons.json",
          "reason_index_bytes_sha256": "REASON_INDEX_DIGEST",
          "clarification_review_sha256": "REVIEW_DIGEST"
        }
      ]
    }
  ]
}
```

The example is intentionally pretty-printed and uses placeholders. Actual
files require real lowercase hexadecimal SHA-256 values, canonical
absolute paths, and compact canonical JSON bytes. Keep this index private.

## Run locally

Invoke the existing advisory investigation dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-source-history`
with `preview`, supplying the same original preparation-time
portfolio, handoff, archive, selection and prepared package arguments as
the existing review-progress route, but replace individual
`--review` flags with:

- `--observation-index` and the absolute private index path;
- `--observation-index-sha256` and the independently recorded byte digest;
- `--confirm-local`.

The default output is only the logical reproduction digest. Optional
`--show-private-json` exposes the private structural report. Export
and verify additionally require an exclusive output path (or exact
existing output for verify) and `--expected-sha256` from the preview.

Use `page` to reproduce the same source history and inspect one
transition under `--reproduction-sha256`, `--transition`, optional
`--job`, `--mode claims|citations|reasons`, `--offset`,
`--limit`, and explicit `--show-private-json`. Binding availability
changes are excluded by default; opt in with `--include-binding-changes`.

## Safety and completeness

- Every observation repeats the established progress operator against the
  same preparation-time sources. Exact expected progress identities,
  claim and citation populations, and reason bytes are independently
  checked. Cross-observation source reads are sequential, not atomic.
- Reused literal private paths must retain the exact role, byte digest
  and size. Distinct paths are checked against the existing protected
  path population. The index and original review input bytes are re-read
  after comparison.
- A citation state change requires both retained bindings. Addition or
  omission of a binding is not evidence that a disposition changed or
  was revoked. Unknown jobs retain their complete citation denominator.
- Aggregate citation distributions can stay identical while individual
  declared citation states change; the report counts these exact changes.
  Reason comparison uses exact private byte digests but emits only
  comparison categories and presence flags, not the digests or reason text.
- A reason or citation difference is not a sanctioned amendment or
  proof of relevance. Observation order is supplied, not verified
  chronology. Original declarations remain untouched.
- The result omits proposal text, reason bytes, source paths and evidence
  content. Stable identifiers and human dispositions remain private.
- Budget limits cover 2–12 observations, 10 jobs per observation,
  canonical progress and review reports, distinct private source bytes
  and page/output bytes. No silent truncation.
