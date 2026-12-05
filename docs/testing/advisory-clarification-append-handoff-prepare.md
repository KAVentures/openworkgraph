# Prepare a formatted external AI JSON response

A model client often returns pretty-printed JSON. The local analysis
import requires canonical JSON bytes. This optional preparation step
preserves the original independently pinned raw response and converts
only the parsed JSON representation to the canonical format.

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-prepare`.
Supply the original append package, scope and retained handoff package
bindings and byte limits, plus `--raw-response`,
`--raw-response-sha256`, `--max-preparation-bytes` and
`--confirm-local`.

Run `preview`, retain its digest, then `export` with
`--output` and `--expected-sha256`. Use `verify` to reproduce
the exact preparation package. The output contains
`private-canonical-model-response.json`, the text-free structural
validation summary, and an exact byte receipt binding both the raw
and canonical response digests. The original raw file remains unchanged.
The canonical file and its independently recorded digest can be used
as the original response input of the separate analysis import route.

The raw input must be one strict UTF-8 JSON object, without a BOM,
surrounding prose, Markdown fences, duplicate keys, nonfinite constants
or additional objects. Invalid responses are rejected, not repaired.
No claims, references, assessments or authorization flags are inferred,
added, removed or altered. All scoped structural validation remains
mandatory.

Model text remains untrusted. Canonicalization and structural validation
do not establish semantic correctness, evidence relevance, human approval
or execution authority. No provider is contacted, no text is transmitted,
and no external distribution permission is granted.
