# Compact private external-AI append evidence handoff

This local workflow exports a deliberately bounded, artifact-only
view of an independently pinned retained append package for an existing
external AI client. OWG neither invokes the external AI nor evaluates
the semantic correctness of its conclusions. It does not grant
permission to distribute private data, execute actions or treat
retained sessions as successful business outcomes.

## Explicit scope

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff`
with `--kind`, `--append-package`, its independent receipt digest
`--append-package-sha256`, `--max-inspection-bytes`, and
`--confirm-local`. Choose explicit ordered distinct `--job` ordinals,
a detail mode, and a task.

Modes:
- `job_summary`: selected job-level states and aggregate occurrence counts.
- `occurrence_detail`: all retained pre-append alternatives for the
  scoped jobs, each with a local alias and state.

Tasks: `identify_evidence_gaps`, `compare_retained_alternatives`,
`plan_further_human_review`, and `summarize_retained_progress`.

Use `scope-preview`, record its byte digest independently, then
`scope-export` with `--output` and `--expected-sha256`.
Use `scope-verify` to reproduce the original scope bytes. The scope
binds the exact package, lineage and job-row digests. It is local and
private; it is not an authorization to transmit data.

## Local handoff package

Run `handoff-preview` with the original package bindings,
`--scope`, `--scope-sha256`, and `--max-handoff-bytes`.
Export to a new exclusive private directory with `handoff-export`
and the independent preview digest. Verify all bytes with
`handoff-verify`.

The fixed outputs are a compact JSON evidence context, static
external-AI instructions, an explicitly incomplete analysis worksheet
and an exact byte receipt. Original, scoped and omitted job counts
remain distinct. Ordinary append records no inferred human decision
for nonselected jobs; retained custody distinguishes explicitly
deferred from outside-scope jobs. Structural eligibility is a
pre-append observation, not current approval.

The context excludes stable source identities, source paths, original
free text and review reasons. Its references are local aliases: S for
the aggregate summary, Jxx for a scoped job and Jxx-Oxx for an occurrence
when detail was explicitly included. Aliases cannot be reused across
different handoff digests. Artifact-level digests remain private;
a counts-and-alias view is not a guarantee of anonymity.

After separately obtaining appropriate authorization to share the
selected context with an existing AI client, an operator may manually
provide only the instructions, context and blank worksheet to that
client. OWG does not perform that step. Do not copy the full private
source package or next coverage index into an external AI.

## Import returned analysis

A returned response must preserve the exact handoff digest, task,
ordered scoped job references and nonauthorizing flags. Every job
must explicitly use `not_assessed`, `insufficient_evidence`, or
`analysis_provided`. The latter two require claims; insufficient
evidence permits evidence questions only. Claims have exactly a kind,
single-line bounded text and distinct local reference aliases.
Claim kinds distinguish retained artifact observation, hypothesis,
evidence question and review proposal.

Job-local claims must reference their own job or one of its exact
occurrences, optionally alongside S. Cross-job claims must reference
at least two scoped jobs, cannot assess an unassessed job, and must
remain evidence questions if any referenced job has insufficient
evidence. References to omitted jobs, unknown aliases, missing
assessments, duplicate claims and extra command fields are rejected.

Retain the model response as a separate canonical JSON file.
Run `analysis-preview` with the original handoff package path and
digest, its exact byte maximum, `--response`,
`--response-sha256`, and `--max-analysis-bytes`. Export and verify
with `analysis-export` and `analysis-verify`. The original retained
handoff and append artifacts are independently integrity-reproduced.
The output retains original model text as untrusted bytes, plus a
text-free validation summary and exact receipt.

This is structural validation, not semantic analysis, model identity
authentication, human approval or source truth. A correctly scoped
reference does not make the associated claim true or relevant.
Never execute model output or treat it as approved knowledge; human
review and appropriate company authorization remain required.
The artifact-only source does not prove actual latest chronology,
original human decision provenance or external business outcomes.
