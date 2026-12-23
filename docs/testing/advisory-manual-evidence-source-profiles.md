# Reusable private manual evidence source-binding profiles

The source-bound manual evidence workflow deliberately replays every
originating artifact. As the workflow grows, repeating dozens of CLI
source flags for every preview, export and verification is cumbersome.
The `manual-evidence-profile` route retains the source bindings in
one canonical private file without weakening downstream verification.

Profiles support a fixed chain of local stages, from the evidence-plan
import through request review, manual collection, opaque return intake,
selected evidence, human questions and returned analysis import.
No provider client, send operation, arbitrary module, shell, output
destination, local confirmation or disclosure permission can be stored.

## Inspect the stage contract

```sh
python -m evals.advisory_investigation manual-evidence-profile schema \
  --stage request-inspection
```

The schema lists the exact required source flags, their types and fixed
choices, and permitted operation-specific fresh controls. The source
field contract is collected from the existing operator's argument
builder, not duplicated in a second validator. A new unsupported
binding shape fails closed rather than silently accepting it.

Use the Python helper `input_value(stage, values)` to create a
canonical bindings JSON object. Its keys are complete long flags
including the leading double hyphen, and values are typed: absolute
canonical private paths, independent lowercase SHA-256 digests,
positive integer byte limits or the fixed source kind. Author the
input independently from the original source artifacts. The profile
does not inspect or authenticate the source content at authoring time.

Create the profile:

```sh
python -m evals.advisory_investigation manual-evidence-profile create-preview \
  --stage request-inspection --bindings /private/bindings.json \
  --bindings-sha256 INDEPENDENT_INPUT_SHA256 --confirm-local
```

Record the preview digest independently. Use create-export with the
same arguments plus --output and --expected-sha256. The output must
be a new private file; create-verify reproduces its exact bytes.
The describe operation shows stage, digest and binding count, never
the private binding values. Keep profiles and binding inputs private:
they contain local paths and source identities.

## Invoke one existing local operation

```sh
python -m evals.advisory_investigation manual-evidence-profile run \
  --profile /private/source-profile.json --profile-sha256 PROFILE_SHA256 \
  --local-operation inspection-preview --confirm-local
```

For inspection-export, supply a fresh --output and
--expected-sha256 from its exact preview. For declaration authoring,
supply fresh choices and inspection package bindings as listed by
schema. A profile stores no authorization. Every invocation requires
a separate explicit operation and confirmation. Private JSON output
requires an additional fresh opt-in and is refused for text-bearing
scope and declaration authoring operations. The underlying operator
still enforces its original explicit confirmations, source pins,
private file boundaries, byte budgets and output verification.

No shell is used: a fixed registry routes exactly one local operation
and each typed value is encoded as one argument. Stored source
bindings cannot be overridden by fresh controls. Source profile files
must be outside the original source/output populations. Source paths
are checked for canonical representation and nonsymlink shape, but
only the original operator verifies their contents and privacy.
Sequential reads are not atomic.

## Extend rather than retype

For the next stage, inspect its schema. Use the same input helper to
author only the additional required fields. Then use extend-preview
with --parent-profile, --parent-profile-sha256, --stage, --bindings,
--bindings-sha256 and --confirm-local. A target stage must be a strict
superset of the original source contract; all existing values remain
byte-for-byte unchanged. No source override, stage rollback or implicit
operation is accepted. Retain the new profile with extend-export and
verify it with extend-verify. Parent profile remains unchanged and
its exact digest is retained as lineage metadata, not a proof of
source truth.

These profiles improve ergonomics, not source verification speed or
authorization. They do not execute external AI, send data, choose a
business task, or infer source meaning.

## Optional offline binding authoring worksheet

Use the separate `manual-evidence-profile-worksheet` route to export
a self-contained private browser page rather than hand-edit the
canonical bindings JSON. Select the target stage, byte budget and
explicit local confirmation:

```sh
python -m evals.advisory_investigation manual-evidence-profile-worksheet preview \
  --stage request-inspection --max-worksheet-bytes 2097152 --confirm-local
```

Record the preview digest independently, then use export with a new
private --output directory and --expected-sha256. The verify operation
reproduces the exact package. For an extension, additionally provide
the exact retained --parent-profile and its independent
--parent-profile-sha256. The worksheet shows only newly required
fields, never inherited source paths or values.

Open private-source-binding-workbench.html locally in a compatible
browser. All fields begin unresolved. Enter independently recorded
paths, pins, limits and fixed source kind. Download canonical binding
input JSON and record its local SHA-256. The browser does not read the
underlying files, store confirmations, execute a command or contact a
provider. The resulting input file is accepted by the existing
create-preview or extend-preview route only after authoritative
Python validation. Local browser path checks are structural; platform
resolution and exact source verification remain separate. Keep all
downloaded binding files private. No automatic persistence is used.

## Audit a complete retained source profile history

Individual profile validation checks the exact source contract and
profile digest. It does not prove that the declared parent profile
exists or that the child preserved its inherited values. To audit the
actual extension chain, use the separate `manual-evidence-profile-history`
route.

Build a private canonical index using the history operator's
`index(entries)` helper. Each entry is an absolute canonical private
profile path and independently recorded SHA-256. List the complete
ordered population from a root with no parent through the intended
leaf. No automatic discovery is performed. A valid chain can skip a
stage when the target strictly extends the existing source contract.

Run preview with --index, --index-sha256 and --confirm-local.
Export and verify use --output and --expected-sha256. The result
reproduces each exact parent-child extension, rejects altered inherited
source values, and preserves counts of new, inherited and total
bindings. It lists compatible strict extension contracts without
choosing the next operation or claiming progress. The report contains
source flag names, profile identities and counts, not private path or
source binding values. The page operation requires fresh explicit
private JSON disclosure; select the profiles or
compatible_strict_extensions family.

This audit verifies profile lineage only. It does not replay the
underlying evidence artifacts, verify an operation was completed,
authorize disclosure, or run the workflow. Profile paths, the index
and output must be disjoint from the underlying source population.
Sequential reads are not an atomic source snapshot.

## Comparison and review profile branches

The question-package profile can extend into either
returned-analysis-import (one exact raw response) or
returned-comparison (an explicit index of two to six retained imports).
These are separate strict extension branches, not interchangeable
source bindings; create each from the shared question-package parent.
The returned-comparison profile extends to comparison-review-scope
and then comparison-review-inspection. The latter supports inspection,
declaration and result operations with fresh inspection/choices or
declaration bindings, output destination and preview pin as required.
Scope selection requires fresh ordered --question aliases.
Comparison pages use their own exact report digest and explicit
family. Private reason-bearing declarations cannot be printed through
the profile wrapper. Every operation still uses the original
source-bound verification.

The comparison-review-inspection profile also strictly extends to
comparison-review-workbench once the exact original retained inspection
and its digest and the workbench byte budget are recorded. Use that
profile's preview/export/verify operations to produce the offline
choices workbench without retyping the original source bindings.

## Audit both branches and multiple raw response imports

Use `manual-evidence-profile-tree` when a question-package parent
has several separately retained descendants, including multiple
raw response import profiles with different inputs at the same
stage. Build a canonical private index with the tree operator's
index(entries) helper, up to 64 profiles. List exactly one root first
and every retained parent before any child. Unlike a linear history,
siblings may share a stage; no source value is combined or overwritten.

Preview/export/verify take the private index and independent digest,
explicit local confirmation and independent output preview pin. The
report reproduces every supplied parent edge and unchanged inherited
binding value, describes leaves and branch points, and counts exact
binding identities separately from repeated binding memberships.
No paths, source values or per-binding digests are exposed. Compatible
extension contracts are not operation recommendations. Page families
are profiles, leaves, branch_points and stage_counts.

The tree is complete only with respect to the explicitly supplied
population; it does not rule out additional descendants or infer any
operation's completion, source truth or independence of model outputs.
No source artifact is read, and no workflow operation is run.


### Compare explicitly retained branches

After verifying the retained profile tree, use
`manual-evidence-profile-branch-comparison` to inspect two to sixteen
explicitly selected profile ordinals from that exact tree. Supply the
same private tree index, independently recorded index and tree report
SHA-256 digests, and repeated `--profile-ordinal` values in ascending
retained order. A profile need not be a leaf; an ancestor can be
selected for comparison with a descendant.

For example, with privately retained independent pins in environment
variables:

```sh
python -m evals.advisory_investigation manual-evidence-profile-branch-comparison preview \
  --index "$PRIVATE_TREE_INDEX" --index-sha256 "$INDEX_PIN" \
  --tree-sha256 "$TREE_PIN" --profile-ordinal 2 --profile-ordinal 3 \
  --confirm-local
```

Record the returned comparison pin independently. Use the same
arguments with `export` and `--output` (a new private file outside
the original source and profile population) and `--expected-sha256`
to retain the report. Use `verify` to reproduce and verify those exact
retained bytes. Preview and verification replay every supplied tree
edge, including unselected profiles, and reread the retained profile
files and index. These sequential reads do not constitute an atomic
snapshot.

The report shows the common ancestor, each selected lineage, exact
flag presence, groups of equal binding identities, and pairwise
contract differences. Equal values are compared in private memory;
neither source paths, raw values nor per-binding digests are emitted.
The report retains profile identities and equality memberships and is
therefore still sensitive private metadata.

For bounded inspection use `page`, `--comparison-sha256` with the
independently recorded comparison pin, `--family` (selected_profiles,
field_comparison or pair_comparison), `--offset`, `--limit` and
`--show-private-json`. Without explicit private JSON disclosure
the CLI prints only the preview or retention digest. Pages retain
selected and omitted profile denominators. A different exact binding
is not necessarily wrong; an equal binding is not proof of artifact
identity, source truth, independent generation or completion.

No branches are merged, no binding is automatically chosen, no
underlying source artifact is read, and no operator or provider is
invoked. Any subsequent use of a profile still requires the existing
operator's fresh controls, exact source replay and separate human
authorization.


### Explicit human review of branch differences

Retain the exact branch comparison report first. Keep its independently
recorded report digest (the `manual_evidence_profile_branch_comparison_sha256`
field) separate from the SHA-256 of the entire retained JSON file. The
report digest seals the canonical report body before its digest field
is added.

All branch review commands require the complete original branch
comparison arguments: `--index`, `--index-sha256`, `--tree-sha256`,
repeated `--profile-ordinal` values, plus `--comparison` (the retained
report path), `--comparison-sha256` (the report-body digest), and
`--confirm-local`. Examples below abbreviate these common arguments
as COMMON_ARGS; pass them explicitly on every invocation, not as a
literal placeholder or as stored authorization.

Run the `manual-evidence-profile-branch-review` route with
`roster-preview`. This yields a digest of every field whose exact
binding differs, is absent from some selected contracts, or both.
Rows have local references D0001, D0002, etc., and independently
reproducible comparison-row digests. Identical fields are excluded from
the difference roster but retained in its denominator. A zero-difference
roster is valid; it is not evidence that the underlying sources are
correct. Inspect `roster-page --review-sha256 PIN --offset 0 --limit 20
--show-private-json` locally. No private source binding values are printed.

Choose exact difference references in retained order using repeated
`--difference` flags with `scope-preview`. No default selection is made.
Record the preview digest and use `scope-export --output NEW_SCOPE
--expected-sha256 PREVIEW_PIN` with the same arguments to retain the
scope. `scope-verify` reproduces the retained scope without rewriting.
The scope retains the original, selected and omitted denominators;
a missing field does not imply a failed or incomplete operation.

For each selected occurrence, choose exactly one disposition:

| Disposition | Meaning | Private reason |
| --- | --- | --- |
| unreviewed | Explicitly not reviewed | null |
| difference_noted | Human noted this exact difference | Required |
| needs_independent_source_check | Independent source check needed | Required |
| needs_separate_human_clarification | Separate human clarification needed | Required |

No disposition chooses a source binding, verifies truth, marks a
workflow complete or authorizes execution. Reasons must be printable,
single-line, nonempty, stripped and at most 500 Unicode characters.
The offline workbench provides a conservative preliminary reason check;
the authoritative Python validator remains mandatory.

To author the private input without the browser, call
`choices_value(scope, scope[ SCOPE_PIN ], choices)` from the
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator`
module. Each ordered choice is a tuple of reference, comparison row
digest, disposition and private reason. Save the canonical bytes to a
separate private file and record its full SHA-256 independently.

#### Offline authoring and checkpoints

Use the separate `manual-evidence-profile-branch-workbench` command with
the common bindings, `--scope`, `--scope-bytes-sha256` (SHA-256 of the
**whole canonical retained scope file**), and
`--max-workbench-bytes`. Preview returns the package receipt's body
digest. Export to a new exclusive private directory with the independent
preview pin. Verify reproduces the exact directory contents. The
package retains the original scope bytes, the offline HTML page and
a receipt accounting for file identities and bytes.

Open private-branch-review-workbench.html locally. Each selected row
shows the exact reference, flag, membership and equality groups,
not the underlying binding values. All choices begin unresolved.
Select a disposition explicitly and provide a private reason where
required. Download final choices only after every row has a selected
disposition; record the displayed full file digest independently.

Use the separate private checkpoint download when interrupted.
Checkpoints preserve unresolved rows and use a distinct nonauthorizing
format. They cannot be supplied to the result importer. Restore either
a checkpoint or a final choices file by selecting the local file,
entering its independently recorded digest and explicitly confirming
replacement of the current draft. No automatic storage or network
request is made. The page uses a hash-pinned local script and a
restrictive content security policy. It does not authenticate the
reviewer or substitute for authoritative local validation.

For authoritative review retention run `result-preview` with the
original comparison bindings plus `--scope`, `--scope-bytes-sha256`,
`--choices`, and `--choices-sha256`. The two input SHA-256 values refer
to their entire canonical retained files, not a body's internal
digest. The result reproduces the full original tree, comparison and
scope, validates exact row identities, and reports text-free
disposition counts with selected and omitted denominators. Private
reasons remain only in the original choices file. Use
`result-export` and `result-verify` with the independent result
preview pin. Use `result-page` only with explicit private disclosure.

#### Compare multiple retained review observations

The `manual-evidence-profile-branch-observations` command takes the
same original comparison bindings and a private
`--observation-index` with its independent full file SHA-256 via
`--observation-index-sha256`. Author the index using
`index(comparison_pin, entries)` from
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_observations_operator`.
Provide two to twelve entries in explicit observation order, each
containing:

1. retained scope path and whole-file SHA-256;
2. retained choices path and whole-file SHA-256;
3. retained result path and internal result preview digest.

Distinct private paths and result identities are mandatory; reuse
separate retained copies if the exact scope is shared. Each original
scope and choices file is checked against the same reproduced comparison,
and each original result is independently reproduced and verified.
The observation report preserves omissions, explicit unreviewed
dispositions and changed recorded dispositions separately. It includes
per-row occurrence memberships and adjacent pairs in the supplied
order. Equal dispositions do not establish reviewer independence,
semantic agreement or source truth. The supplied order is not verified
chronology and no latest, preferred or merged review is inferred.

Use preview, export and verify with independent pins and new private
outputs. Use page with `--observations-sha256`, `--family`
(observations, difference_rows or adjacent_pairs), offset, limit and
explicit private JSON disclosure. These reports still contain sensitive
identity and equality metadata. Sequential retained-file reads are
not an atomic source snapshot; no underlying source is contacted.


#### Human-authored follow-up and unverified manual returns

The separate `manual-evidence-profile-branch-followup` route operates
on one exact retained review result, never on a preferred or inferred
result from the observation report. Provide the common original tree
and comparison bindings, plus:

- `--review-scope` and `--review-scope-bytes-sha256`;
- `--review-choices` and `--review-choices-sha256`;
- `--retained-review-result` and `--review-result-sha256`.

The first two pins are whole-file digests; the retained review result
pin is its original preview digest. All inputs are replayed. Run
`queue-preview` to enumerate only explicitly reviewed rows marked
needs_independent_source_check or needs_separate_human_clarification.
An empty queue is valid and does not mean work is complete: omitted,
unreviewed and difference-noted rows do not become collection requests.

Use `scope-preview` with repeated explicit `--difference` references
in retained order, then `scope-export` to a new private file with
the independently recorded preview digest. Select no more than 64
eligible occurrences. The scope preserves the original review and
follow-up denominators; it does not choose bindings or grant permission.

Author a separate canonical private requests file using
`requests_value(scope, scope[SCOPE_PIN], entries)` in
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_followup_operator`.
For every selected occurrence, supply the reference, exact reviewed
row digest, a human-authored question and a requested evidence
description. Both text fields must be nonempty, stripped, printable,
single-line and at most 1,000 characters. These are private human
requests, not executable instructions or authorization. Do not enter
credentials or copy unrestricted source content into them.

Use `plan-preview` with the original review bindings plus
`--followup-scope`, `--followup-scope-bytes-sha256`,
`--followup-requests`, `--followup-requests-sha256`. Both pins are
whole-file digests. The resulting plan contains exact request
identities and counts, not human questions or evidence descriptions.
Retain it with `plan-export` and its independent preview digest.

An explicitly authorized person may separately investigate the
question in their permitted source environment. OWG does not perform
the investigation through this route. Record one descriptive return
statement per selected request using
`returns_value(plan, plan[PLAN_PIN], entries)`. Each entry is the
reference, exact request row digest, allowed state and private note:

| Return state | Note |
| --- | --- |
| not_collected | null |
| material_supplied_unverified | Required |
| unavailable | Required |
| withdrawn | Required |

The note uses the same private text limits as a human question.
Material supplied is only an unverified human statement; this route
does not ingest or inspect the underlying material. There is no
verified, approved, executed or resolved state. Keep any actual
source evidence in its separately authorized original custody.

Run `return-preview` with the original plan bindings plus
`--retained-followup-plan`, `--followup-plan-sha256`,
`--followup-returns`, `--followup-returns-sha256`. The plan pin is
its original preview digest and the return input pin is a whole-file
digest. Reproduce the original plan, exact request and all selected
return statements before retaining the text-free summary.
Use `return-export` and `return-verify` with the independent
summary preview pin. For each family, inspect bounded pages with
`--followup-sha256` and explicit `--show-private-json`.

No automatic request transmission, source collection, source access,
semantic verification, profile change, or workflow execution occurs.
Any subsequent source check, evidence intake or profile creation is
a separate explicitly authorized and independently verified operation.


#### Retain exact locally supplied material separately

A human statement marked material_supplied_unverified is not itself
an artifact. Use the separate
`manual-evidence-profile-branch-material` command only after a person
has independently confirmed permission to retain the selected files.
The original review and follow-up bindings are mandatory, including
the original retained plan and return input, plus
`--retained-return-summary` and `--return-summary-sha256` (the
summary's internal preview digest).

Author a private canonical index using `index(summary, summary_pin,
entries)` in
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_material_operator`.
For each entry supply the exact difference reference, request-row
digest, canonical absolute private local file path, independent file
SHA-256, byte count and explicitly declared kind (private_text,
private_document, private_image, private_structured_data or
private_other). Use the actual independently retained digest and
count, not one taken from an unverified return statement. No directory
discovery or inference of filenames occurs.

Every material_supplied_unverified return must have at least one
selected artifact. Other return states must not have material.
Provide entries in retained request order, with at most eight
artifacts per request, 128 overall and 4 MiB per artifact. Duplicate
byte identities are refused in this version; it is not intended for
one file shared across multiple requests. The complete package limit
is 32 MiB, including its receipt. A smaller explicit budget may be used.

Supply `--material-index`, `--material-index-sha256` (whole-file
digest), `--max-material-package-bytes`, `--confirm-local`, and the
separate `--confirm-private-material-retention` flag. Preview
reproduces the full original tree, comparison, human review and
follow-up return, validates private regular files without symlinks
or hardlinks, checks exact file bytes and returns a receipt digest.
Export to a new exclusive private directory with
`--expected-sha256`; verify reproduces the original sources and
the complete retained package. Original filenames and paths remain
in the private index, not the package. Opaque bytes are retained
under fixed neutral .bin filenames, not opened or executed.

The receipt contains selected artifact identities, byte counts and
declared kinds, plus request and omission denominators. Page through
requests or artifacts with the independent
`--material-package-sha256` and explicit `--show-private-json`.
This output is still sensitive private metadata. The retained .bin
files may contain confidential, malicious or unredacted material.
Do not open, distribute, or supply them to an AI without separately
authorized inspection and disclosure. Exact byte verification does
not verify file type, semantic truth, sufficiency, privacy redaction,
the source system, or authorization. Sequential file replay is not
an atomic snapshot.


#### Project an explicit local excerpt packet

Retain and verify the original material package first. The separate
`manual-evidence-profile-branch-excerpt` route reproduces the original
review, return and material chain before constructing a private text
packet. It never contacts an AI provider.

Create the canonical private scope using `scope_value(receipt,
receipt_pin, entries)` in
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator`.
Each entry supplies the artifact ordinal, independently recorded
original artifact byte digest, inclusive start byte, exclusive end
byte, and independently recorded excerpt byte digest. Offsets refer
to bytes, not Unicode character indices. Select only explicitly
declared private_text or private_structured_data artifacts whose
selected ranges are exact, nonempty UTF-8. Invalid UTF-8 boundaries,
blank text, control/format characters other than ordinary line
breaks and tabs, overlapping ranges, and out-of-order selections
are refused. No text is normalized or silently edited.

Select at most 64 excerpts, eight per artifact, 16 KiB per excerpt
and 256 KiB selected raw bytes overall. The final JSON package has
its own explicit byte budget and may be larger than the raw selected
bytes due to JSON encoding. These are engineering limits, not claims
about completeness or the optimum amount of AI context.

Pass the full original material retention bindings, together with
`--retained-material-package`, `--material-package-sha256` (the
original receipt's internal preview digest), `--excerpt-scope`,
`--excerpt-scope-sha256` (whole-file digest), and
`--max-excerpt-package-bytes`. Both original explicit local retention
flags and the additional `--confirm-local-text-selection` flag are
required. They are fresh local controls, not stored consent.

Use preview, export and verify with an independently retained preview
digest and an exclusive private output directory. The packet
private-material-excerpt-packet.json contains only explicitly selected
text ranges and their exact byte provenance, not full source files,
original paths or inferred semantic conclusions. Its companion
receipt contains excerpt metadata and exact selected/omitted byte
counts for every original artifact, including entirely omitted ones,
but no excerpt text. Page through artifacts or excerpts with
`--excerpt-package-sha256` and explicit private JSON disclosure.

Every selected excerpt remains untrusted source data, not a command
or instruction. A minimized packet is not automatically redacted,
safe, complete, or approved for disclosure. Review the actual text
under the applicable company policy and obtain separate authorization
before providing it to an external AI. No external transmission,
prompt execution, or source-system action occurs here. Byte coverage
is not semantic coverage; omitted bytes may be materially important.


#### Offline authoring of exact text ranges

Use `manual-evidence-profile-branch-excerpt-workbench` to avoid
manually counting UTF-8 bytes. Supply all original material retention
bindings, the original `--retained-material-package` and
`--material-package-sha256`, `--max-excerpt-workbench-bytes`, and the
additional `--confirm-local-excerpt-authoring` flag. The usual preview,
export and verify operations reproduce the full original retained
material package. The resulting offline HTML embeds only the exact
material receipt metadata and a fixed hash-pinned local script,
never the original file contents.

Open private-material-excerpt-workbench.html locally. Choose an eligible
artifact ordinal and explicitly select its corresponding retained .bin
file. Confirm permission to read the entire file locally. Its exact
byte count and SHA-256 must match the receipt before it is displayed
as read-only UTF-8 text. The tool does not discover files, send network
requests or store private text automatically. It does not interpret
file contents as markup, commands or model instructions.

Highlight the permitted text and click Add highlighted range.
The browser converts UTF-16 selection boundaries to exact UTF-8
byte offsets, rejects split surrogate pairs and invalid ranges,
and calculates the selected byte SHA-256. Overlapping ranges and
aggregate limits are refused. If the browser normalizes the source
line endings, the text view is refused rather than inventing offsets;
use the Python scope helper for such files. Clear the local source
view whenever finished. Selected range metadata remains available
until the page is closed or the ranges are explicitly removed.

Download the canonical private excerpt scope JSON and independently
record its displayed full SHA-256. It contains selected byte-range
metadata only, not text or local source paths. Submit it to the
authoritative excerpt preview/export/verify route; that route
replays the entire original source chain and independently checks
every selected byte and digest. Browser success is not a substitute
for the authoritative verification or separate authorization for
any external disclosure.


#### Explicit manual masking and omission before disclosure review

The separate `manual-evidence-profile-branch-mask` route reproduces the
complete original excerpt package, including every omitted excerpt,
and applies an explicitly authored choice to each original excerpt.
This is deterministic text manipulation, not automatic detection,
privacy certification, anonymization or authorization.

Use `choices_value(receipt, receipt_pin, entries)` in
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_operator`.
Provide one entry in retained order for every original E-prefixed
excerpt: exact excerpt reference, original excerpt byte digest,
explicit disposition and list of selected byte ranges. Dispositions:

- retain_exact: keep all original text; no ranges.
- mask_ranges: replace each explicitly selected nonoverlapping range
  with the fixed literal marker [MASKED].
- omit_entirely: exclude the entire excerpt; no ranges.

Offsets are relative to the excerpt's original UTF-8 bytes, not its
source file or Unicode character indices. Ranges must be sorted,
nonoverlapping, nonempty and aligned with whole UTF-8 code points.
Adjacent ranges yield two markers. Select at most 32 ranges per excerpt
and 256 in total. Masking the entire excerpt is refused: choose omit
explicitly instead. If all excerpts should be omitted, stop without
creating a candidate; no empty candidate is generated. There is no
implicit default decision.

Pass the full original excerpt projection arguments, plus
`--retained-excerpt-package`, `--excerpt-package-sha256` (original
receipt body digest), `--mask-choices`, `--mask-choices-sha256`
(canonical whole-file digest), `--max-mask-package-bytes`, and the
additional `--confirm-local-mask-choices` flag. Preview, export and
verify reproduce the exact original chain and selected transformations.
Use an independently retained preview digest and a fresh private output
directory. The candidate JSON uses neutral C-prefixed references and
contains the transformed untrusted text without original source hashes,
artifact identifiers, request references, original offsets or mask
locations. The private companion receipt preserves a mapping and exact
retained/masked/omitted byte counts. Never share that private receipt
with an external provider merely because a candidate has been produced.
Text itself may contain identifying information, including hashes,
paths or instructions; no automatic removal is promised.

Use `page --mask-package-sha256` with explicit private JSON disclosure
to inspect text-free receipt metadata. Original unselected bytes,
omitted excerpt bytes, masked bytes and inserted marker bytes remain
distinct. Byte coverage does not demonstrate semantic completeness.

##### Offline authoring and checkpoint restoration

The `manual-evidence-profile-branch-mask-workbench` route creates
private-material-mask-workbench.html and its exact original excerpt
receipt, not the original text. Supply the original excerpt bindings,
retained package path and receipt digest, `--max-mask-workbench-bytes`
and `--confirm-local-mask-authoring`. Use the usual preview/export/verify
sequence. The fixed script is hash-pinned and network access is denied
by the content security policy.

Open the HTML locally, explicitly select the original private excerpt
packet JSON and confirm permission to inspect it. The entire packet,
receipt and each excerpt digest are verified before source text is
displayed. All choices initially remain unresolved. Choose an explicit
disposition and highlight the exact original text for masking. The
preview displays fixed markers and preserves untrusted text as text,
not executable markup. If the browser changes original line endings,
use the authoritative Python helper for range selection.

Download canonical final choices after every row is explicitly resolved
and record the displayed whole-file SHA-256 independently. A distinct
checkpoint format allows unresolved rows; it cannot be submitted as
final choices. Restore a checkpoint or final choices only after
reloading the exact original packet, selecting the private choices file,
entering its independently recorded digest and confirming replacement.
A mask disposition without any ranges is not a valid checkpoint choice;
leave it unresolved until its first range is selected.

Clear the local source and draft when finished. No automatic storage,
network request, source modification or external disclosure occurs.
The browser's preview and manual masks do not establish privacy,
anonymization, evidence sufficiency or source truth. Submit the
canonical choices to the authoritative local masking command, then
separately inspect the actual candidate and follow the applicable
company disclosure policy.


#### Portable analysis handoff after separate disclosure review

The `manual-evidence-profile-branch-analysis-handoff` route prepares a
portable local request for a separate, manually operated AI analysis.
It does not select a provider, transmit the request, execute model
output, or grant authorization. Review the actual candidate and human
question under the applicable organization policy before proceeding.

Use `declaration_value(receipt, receipt_pin, files, question, references,
exact_candidate_reviewed=True, separate_policy_checked=True)` from
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator`
only after explicitly making both human review assertions. The helper
does not determine whether an assertion is true. Provide a bounded
human-authored question (up to 4,000 UTF-8 bytes) and one or more distinct
C-prefixed candidate references in retained order. Omitted candidates
are not silently included. Both assertions must be explicit; the
declaration still has no execution or external-distribution authority.

Save the private declaration as canonical JSON and record its full
SHA-256 independently. Pass all original masking arguments plus
`--retained-mask-package`, `--mask-package-sha256` (internal original
receipt digest), `--analysis-declaration`,
`--analysis-declaration-sha256` (whole-file digest),
`--max-analysis-handoff-bytes`, and the additional
`--confirm-local-analysis-handoff` flag. Preview, export and verify
reproduce the complete originating chain and exact candidate, including
the private declaration. Retain the package in an exclusive private
directory with the independent preview digest.

The candidate-analysis-request.json file contains the selected text
under neutral A-prefixed aliases, a human-authored question, fixed
untrusted-data instructions and a bounded response contract. It does
not contain the private mapping, original source paths or original
source digest metadata. The private-analysis-handoff-receipt.json
retains the mapping and exact byte denominators; do not send that
receipt to a provider. The portable request can still contain sensitive
information in the selected text or question; separate human permission
for any actual disclosure remains essential.

If an authorized operator chooses to use a provider outside this
workflow, give it the exact approved request and independently recorded
SHA-256 of the entire request file. The digest is supplied separately
because inserting the file's own digest would change its bytes. Do not
allow the provider to guess the digest. The provider should return one
JSON object conforming to the response contract.

#### Import and inspect untrusted returned analysis

The `manual-evidence-profile-branch-analysis-return` route accepts a
manually retained local JSON response with independently recorded
whole-file SHA-256. It accepts formatted JSON as well as canonical JSON,
but rejects duplicate keys, invalid UTF-8, unknown fields, nonfinite
numbers and malformed structures. Original raw bytes are pinned before
normalization. Do not paste a response containing confidential data into
an unauthorized system or treat external model output as instructions.

Provide all original handoff arguments plus
`--retained-analysis-handoff`, `--analysis-handoff-sha256`,
`--manual-analysis-response`, `--manual-analysis-response-sha256`,
`--max-analysis-return-bytes` and the separate
`--confirm-local-untrusted-response` flag.

Response fields are format (exact published response format),
request_bytes_sha256 (the exact independent request digest), outcome,
claims and limitations. The allowed outcomes are claims_returned,
insufficient_evidence and declined. Nonclaim outcomes must have an
empty claim list. All responses and individual claims must contain
explicit bounded limitations. For each claim, provide kind, statement,
citations and limitations. Kind must be observation, interpretation
or hypothesis. Observations and interpretations require at least one
citation; an explicitly limited hypothesis may have none. A citation
has exactly reference and quote, and the quote must be a nonempty
literal substring of that A-prefixed candidate excerpt. A quote that
only occurs in omitted or masked original material is refused.
Up to 32 claims, eight citations per claim and eight limitations per
list are supported; aggregate text and individual UTF-8 byte budgets
are published in the request.

Use preview, export and verify with the independent original preview
digest. The retained normalized private response labels all model
output as untrusted. Its companion receipt reports exact request
binding, literal-quote presence, claim and citation counts, cited and
uncited evidence, and selected/omitted denominators. Page through
claims or evidence with `--analysis-return-sha256` and explicit
private JSON disclosure; receipt pages contain no claim or quote text.

Exact quote matching is only a deterministic syntactic check, not
evidence that a claim is supported, relevant, correct, complete or safe.
No source fact, model identity, provider transmission, reviewer
identity, independent semantic assessment or workflow completion is
verified. Keep the original raw response separately; the normalized
response is not a replacement for the original bytes. Human review
and any authorized subsequent decision or action remain separate.


##### Offline analysis declaration authoring

Use `manual-evidence-profile-branch-analysis-workbench` to author the
canonical declaration without Python scripting. Supply all original
masking arguments, the retained mask package and receipt digest,
`--max-analysis-workbench-bytes` and
`--confirm-local-analysis-authoring`. Preview/export/verify produces
a metadata-only private-analysis-declaration-workbench.html package.

Open it locally, explicitly choose private-masked-candidate.json and
confirm permission to inspect it. The exact candidate file is verified
against the original receipt before any text is displayed. All candidate
references begin unselected. Choose the permitted excerpts explicitly,
author a question and separately check the two review assertions only
after reviewing the exact selection and question. Edits to the question
or selection invalidate both assertions. The page shows selected text
byte counts and uses a fixed hash-pinned script without network access
or automatic storage.

Download the private-analysis-declaration.json file and independently
record its full SHA-256. Submit it to the authoritative analysis-handoff
route, which repeats the complete original evidence chain. A downloaded
declaration is a record of the operator's assertions, not a certificate
of privacy, authority or permission to transmit any data.


#### Explicit human review of returned claims

The `manual-evidence-profile-branch-analysis-review` route records
human dispositions of exact untrusted returned claim occurrences. It
does not adjudicate semantic correctness or authenticate the reviewer.

Supply all original return bindings, `--retained-analysis-return`,
`--analysis-return-sha256` (the original return receipt digest), and
`--confirm-local-human-analysis-review`. The `roster-preview` command
replays the original request, response and private source chain, verifies
the entire retained normalized response and creates a text-free roster
of R-prefixed claim references and exact private row digests. Retain
the roster with `roster-export` and an independently recorded preview
digest, or inspect a bounded `roster-page` with explicit private
JSON disclosure. The roster includes citation and candidate denominators.
A valid nonclaim response yields an empty roster, not a completed review.

Read the exact normalized response privately. For each original claim,
author one ordered human choice using `choices_value(roster, roster_pin,
choices)` from
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator`.
Provide claim reference, exact private claim-row digest, disposition and
private reason. The allowed states are unreviewed, declined,
requires_independent_verification and candidate_for_separate_human_evaluation.
Unreviewed requires a null reason; every other state requires a bounded
nonempty single-line private reason (at most 2,000 UTF-8 bytes).
No claim is implicitly selected, approved, verified or omitted. An empty
roster cannot produce a fabricated final choices file.

Save the canonical private choices and independently record their whole
file SHA-256. Run `result-preview` with the original bindings plus
`--human-analysis-choices` and `--human-analysis-choices-sha256`.
Use `result-export` or `result-verify` with the independently
recorded result digest. The summary preserves all original claims and
explicit unreviewed states, counts dispositions by claim kind and
retains only whether a private reason exists. It does not disclose
the original claim, quote or reason text. A recorded disposition for
every claim is not proof of semantic review, evidence sufficiency,
source truth, authorization or workflow completion.

Use `result-page` for bounded text-free review metadata. All review
inputs, outputs and row digests remain private. Any decision to
investigate a source, modify a workflow, use an AI tool or execute a
proposed action belongs to a separately authorized human process.


### Reuse exact private branch replay bindings

The `manual-evidence-profile-branch-replay` route reduces the repeated
long source argument lists for material, excerpt, masking, analysis
handoff, return, human review and offline authoring workbenches.
It is intentionally a separate format from the original source-binding
profiles: a branch comparison consumes a source-profile tree, so its
own replay manifest must not be added as a node in that input tree.

Run `schema --stage STAGE` to see the fixed source-field contract and
the required fresh confirmation flags. Available stages are material,
excerpt, excerpt-workbench, mask, mask-workbench, analysis-handoff,
analysis-workbench, analysis-return, analysis-review-roster and
analysis-review-result. The schema contains no source values.

Create an explicit source binding object using
`input_value(stage, bindings)` from
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_replay_operator`.
Bindings are the exact required source flags and their typed values:
canonical absolute paths, independent SHA-256 digests, positive byte
budgets and an explicitly sorted unique list for --profile-ordinal.
No output destination, operation, provider, confirmation or disclosure
approval is stored. The underlying stage still verifies its original
sources and stage-specific limits; authoring a replay manifest verifies
only the binding structure.

Save the canonical input privately and independently record its full
SHA-256. Use `create-preview --stage STAGE --bindings-input PATH
--bindings-input-sha256 PIN --confirm-local`, followed by
`create-export` with a fresh `--output` and independently recorded
`--expected-sha256`. The output is a private binding manifest, not an
executable command. `create-verify` reproduces the retained bytes.
Inspect it using `describe --replay-bindings PATH
--replay-bindings-sha256 PIN --confirm-local`; the summary does not
print source paths or values.

For each invocation, choose one explicitly allowed local operation,
provide the exact retained manifest path and full SHA-256, and supply
every confirmation control named in that stage's schema as a fresh
repeated `--confirm-control=--FLAG` argument. For example, a material
preview requires both `--confirm-control=--confirm-local` and
`--confirm-control=--confirm-private-material-retention`. The same
manifest can be used for preview, export, verify or its allowed page
operations, but confirmation is required anew every time. Retention
requires a fresh output destination and the independent preview digest.
Page operations require the independent `--page-pin`, the permitted
family where applicable, optional offset/limit and explicit private
JSON disclosure. The manifest cannot override any stored source flag
or supply extra operations.

The wrapper dispatches only fixed in-process local advisory routes,
using separate flag/value tokens rather than a shell command. It
protects its own file against explicit source/output aliasing and
checks its bytes before and after the original operator. The original
operator remains responsible for complete source, retained package and
output custody verification. No source collection, external
transmission, provider invocation, stored permission or automatic
approval is added by replay.


### Trace exact returned quotations to private source intervals

The `manual-evidence-profile-branch-quote-provenance` route reproduces
the complete originating private chain, including the original
source-profile tree, explicit human review, follow-up, locally supplied
material, excerpt selection, mask choices, analysis declaration and raw
returned response. It rechecks all retained intermediate package
bytes against the original independent digests. Nothing is transmitted.

Supply all original analysis-return arguments, plus
`--retained-analysis-return`, `--analysis-return-sha256` (the internal
return receipt digest), an explicit `--occurrence-limit` from 1 to 16,
and `--confirm-local-quote-provenance`. Preview yields the exact report
digest. Export and verify require an independent expected digest and
a fresh private output path for export. The report can contain sensitive
provenance metadata even though it contains no claim, quote or original
source text. Keep it private.

Each returned quote is located in its exact portable A-prefixed
candidate text using half-open UTF-8 byte intervals. Every overlapping
literal match is counted; at most the explicitly requested number of
first occurrences in candidate byte order is retained per citation.
A unique literal match is not proof of model intention, and repeated
matches are not disambiguated automatically. A repeated quote across
different citations remains a separate citation occurrence population.
The report refuses excessive total match, retained segment or byte
populations rather than silently accepting partial computation.

The original portable alias, candidate alias, original excerpt alias,
artifact ordinal, artifact byte identity and request reference are
reproduced from the private receipts and exact original choices.
For each retained occurrence, distinguish:

- copied_source_only: every quoted byte is copied from retained original
  excerpt bytes. A literal [MASKED] string already present in the
  original text is copied, not treated as an inserted marker.
- inserted_marker_only: the quoted bytes lie entirely within generated
  mask markers. These bytes have no original excerpt or source offsets.
- mixed_copy_and_marker: the quote spans copied original text and
  one or more generated markers. Segments identify each disjoint
  interval separately; masked original text is not restored.

Source byte offsets refer to the exact retained local artifact, not a
remote source system or a claim that the artifact is authentic. All
positions are inclusive starts and exclusive ends. The report preserves
the exact original artifact and excerpt denominators. Source and
candidate coverage use disjoint interval unions: repeated or overlapping
quotes cannot inflate the number of distinct bytes. Omitted candidates,
unselected artifacts, uncited candidates and claims without citations
remain represented. Unretained occurrences are counted but excluded
from the retained occurrence union, and their occurrence kinds are not
computed. Distinct-byte coverage is not semantic coverage.

Use `page --quote-provenance-sha256` with explicit private JSON
disclosure. Families are claims, citations, evidence, source_coverage
and candidate_coverage. The pages retain the complete denominator and
the report digest. No literal quote matching result establishes truth,
semantic relevance, attribution, evidence sufficiency, privacy
redaction, external-disclosure permission or workflow completion.

### Explicit local inspection selection of quote occurrences

The `manual-evidence-profile-branch-quote-inspection` route records
a human choice of retained occurrences for inspection, not proof that
inspection occurred. It requires the complete provenance replay inputs,
`--retained-quote-provenance`, the independent
`--quote-provenance-sha256` and the separate
`--confirm-local-quote-inspection` flag.

Use `roster-preview`, `roster-export`, `roster-verify` and
`roster-page` to reproduce the private text-free roster. Every citation
and retained occurrence has an exact private row digest; even unique
matches are initially unselected. The roster includes literal,
retained and unretained counts. A no-citation response produces a
valid empty roster but cannot create invented final choices.

Author the canonical private choices using
`choices_value(roster, roster_pin, entries)` from
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator`.
Provide one entry for every citation in original order: citation
reference, exact private citation row digest, explicit state and
selected occurrence pairs (ordinal, private occurrence row digest).
States are not_selected (empty selection) and
selected_for_local_inspection (nonempty sorted unique selection).
A unique match is not implicitly selected. At most 256 occurrences
can be selected in a single inspection; only retained occurrences
are eligible. Selecting none for every citation is valid and does
not imply completed inspection.

Save the private choices and independently record their whole-file
SHA-256. Use `result-preview`, `result-export`, `result-verify`
with `--quote-inspection-choices` and
`--quote-inspection-choices-sha256`. The summary retains exact
counts of unretained, retained-but-unselected and explicitly selected
occurrences, including uncited claims and uncited evidence. It
computes distinct selected original source byte unions and separate
candidate copied/marker coverage, each bounded by the original retained
quote union. No selected marker acquires original source offsets.
Use `result-page --inspection-sha256` with the explicit page family
claims, citations, evidence, source_coverage or candidate_coverage.
No source, quote or claim text is included in these private summaries.

#### Offline quote inspection authoring

Use `manual-evidence-profile-branch-quote-inspection-workbench` with
the complete provenance inputs, retained report path and digest,
`--max-quote-inspection-workbench-bytes` and
`--confirm-local-quote-inspection-authoring`. The usual preview/export/
verify operations reproduce the exact original report and normalized
response. The private HTML includes metadata and a fixed hash-pinned
script only; no original artifact text or returned claim or quote text
is embedded.

Open private-quote-inspection-workbench.html locally, choose the exact
retained private-untrusted-normalized-analysis.json file and explicitly
confirm permission to inspect it. The entire normalized response file
digest, roster digest, claim identity and citation occurrence population
must match before text is displayed. The page renders untrusted returned
claims and quotes as plain text, distinguishes copied source and inserted
marker byte counts, and never opens the original source artifact.

Explicitly choose each citation's state and select the intended
inspection occurrence checkboxes, not the model's inferred intention.
Download canonical final private-quote-inspection-choices.json only
after all citation states have been explicitly resolved. A separate
checkpoint can preserve unresolved rows; it cannot be submitted as
final choices. Restore either file only after reloading the exact
original normalized response, entering the independently recorded
whole-file digest and confirming replacement. Clearing local access
permission removes the private view and local draft. The page does not
automatically store or send text. Its candidate byte positions and
selected occurrence decisions do not certify semantic support or
authorize any source inspection or external disclosure beyond the
operator's separate company policy and authority.

The authoritative Python result route replays the full source chain
and verifies the exact canonical selections. Browser success is not
a substitute for authoritative replay.

#### Reuse exact quote-inspection replay bindings

The separate branch replay schema also supports quote-provenance,
quote-inspection-roster, quote-inspection-result and
quote-inspection-workbench. The occurrence limit is a bounded stored
replay input, not a confirmation. Each operation requires all original
fresh local confirmations and the new stage-specific confirmation
specified in the schema. The original source-profile tree does not
contain these replay manifests. The wrapper never records or infers
authority and does not invoke a provider.


### Materialize explicitly selected private quotation contexts

Use `manual-evidence-profile-branch-quote-context` only when a human
needs a local inspection packet for explicitly selected retained quote
occurrences. This stage replays the original source chain, selected
occurrence choices, quote provenance and exact retained inspection
result; it does not read remote systems or transmit a packet.

Provide all original quote-inspection result arguments, plus
`--retained-quote-inspection-result`,
`--quote-inspection-result-sha256` (the internal result digest),
`--candidate-context-bytes-per-side` (0 through 512 UTF-8 bytes),
`--max-quote-inspection-packet-bytes`, and the fresh
`--confirm-local-quote-context-retention` flag. Use preview, export and
verify with an independently retained preview digest and exclusive
private output directory. The private branch replay schema also
supports quote-context, storing the explicit context byte budget
but requiring all confirmation controls freshly on each invocation.

The context budget is a hard per-side maximum, not a character count.
A zero budget includes only the selected quotation. At a multibyte
UTF-8 boundary the proposed context shrinks inward instead of
splitting a code point or expanding beyond the budget. Context comes
only from the exact already-transformed portable candidate: omitted
source bytes, masked original bytes and text outside the original
excerpt are never restored. Surroundings may themselves include
inserted markers or other sensitive untrusted candidate text; this
packet is private and is not authorized for external disclosure.

Every selected quote's copied intervals are independently reconstructed
from the exact original retained excerpt; generated marker intervals
come from the verified transformed candidate, not original source
coordinates. The resulting quote is checked against the exact
normalized returned quotation. A quote consisting only of inserted
marker bytes has zero copied quote bytes. A literal marker already
present in source remains copied source. This verifies byte identity,
not semantic support or source truth.

The private-selected-quote-contexts.json file contains one neutral
I-prefixed context occurrence per explicitly selected retained
occurrence, with before_text, quote_text and after_text, exact
candidate byte boundaries, copied and inserted marker quote counts,
and truncation flags. It excludes returned claim statements and
limitation text. It may contain sensitive candidate text and should
remain in its private directory.

The companion receipt private-selected-quote-contexts-receipt.json
contains no claim, quotation or surrounding text. It preserves all
original claims, citations and portable evidence denominators,
including unretained, retained-but-unselected and selected
occurrences. Repeated output byte counts are not distinct-source
coverage: context expansion and duplicate quotation text do not
increase the distinct selected source-byte union from the original
inspection result. A packet requires at least one explicitly selected
occurrence; an empty selection remains valid in the preceding
inspection result but cannot create an invented context packet.

Use `page --quote-inspection-packet-sha256` with explicit private JSON
disclosure and a family of claims, citations, evidence or contexts.
Metadata pages preserve global denominators and contain no context
text. The packet and receipt do not establish that inspection occurred,
that the model intended the chosen occurrence, or that a claim or
subsequent action is valid. Separate human review and authority remain
required.


### Record explicit private human dispositions of selected contexts

The `manual-evidence-profile-branch-quote-context-review` route
reproduces the complete selected context package, including the original
source, masking, returned analysis and quotation occurrence selection
chain. It records a private human disposition of each exact I-prefixed
context row. This is separate from returned claim review. It does not
verify the reviewer, source fact, semantic correctness or permission
to perform a further check.

Supply all original quote-context arguments, plus
`--retained-quote-context-packet` and
`--quote-context-packet-sha256` (the internal context receipt digest),
and the separate `--confirm-local-quote-context-review` flag. The
`roster-preview`, `roster-export`, `roster-verify` and `roster-page`
operations reproduce a text-free roster, including a private digest
of every exact original context row, quotation byte counts, truncation
flags and original population denominators. No disposition is preselected.

Author private canonical choices using
`choices_value(roster, roster_pin, entries)` from
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_operator`.
For every original context in retained order provide its inspection
reference, exact context-row digest, explicit state and private reason.
The allowed states are:

- unreviewed: explicitly unreviewed; the private reason must be null.
- no_further_check_requested: a recorded human disposition, not
  semantic approval, confirmation of source truth or completed review.
- requires_separate_source_check: a request for separate consideration,
  not permission to access a source system.
- requires_separate_claim_review: a request for separate consideration,
  not an independently completed review of the original AI claim.
- declined: a recorded human disposition, not automatic omission of
  the original context or original claim.

All states except unreviewed require a nonempty single-line private
reason of at most 1,000 UTF-8 bytes. The reason remains only in the
private choices input; it is not printed in result metadata.

Record the whole-file SHA-256 of the canonical choices independently.
Use `result-preview`, `result-export`, `result-verify` with
`--quote-context-review-choices` and
`--quote-context-review-choices-sha256`. The output is a text-free
private summary preserving explicit unreviewed dispositions, counts by
context kind, and all original claims, citations and portable evidence,
including groups with no selected contexts. A group with zero selected
contexts has no completed disposition coverage; the corresponding
all-selected-contexts-have-dispositions field is null. A recorded
disposition for every selected context is not proof of actual inspection,
semantic verification, workflow completion or authorization.

Use `result-page --context-review-sha256` and explicit private JSON
disclosure. Families are rows, claims, citations, evidence and
context_kinds. All page counts preserve the original selected-context
denominator.

#### Offline private selected context review workbench

The `manual-evidence-profile-branch-quote-context-review-workbench`
route exports a metadata-only private HTML and roster. Supply the
complete quote-context inputs, exact retained packet and receipt digest,
`--max-quote-context-review-workbench-bytes` and the separate
`--confirm-local-quote-context-review-authoring` flag. The usual
preview, export and verify steps reproduce the complete original
chain and pin the fixed offline script. The page embeds no original
artifact text, candidate context text or private reason text.

Open private-quote-context-review-workbench.html locally, choose
private-selected-quote-contexts.json and explicitly confirm permission
to inspect it. The exact packet SHA-256 and each individual context row
digest must match before the context is displayed. The page highlights
the exact returned quotation within the already-transformed candidate
context, shows copied/inserted-marker byte counts and marks truncated
candidate surroundings. It never restores omitted original source
bytes. All displayed text is untrusted and may still be sensitive.

Claim and disposition filters change the visible rows only. Hidden
contexts retain their original ordered identities and dispositions;
every original row must be resolved explicitly before final export.
Explicitly unreviewed is a valid final state, distinct from an
unresolved choice. Choose a bounded private reason for each other
disposition. Returning a row to explicitly unreviewed clears its
private reason.

Download canonical private-quote-context-review-choices.json and
record its full SHA-256 independently. A separate checkpoint can
preserve an unresolved row or a selected non-unreviewed state with
no reason yet. It cannot be used as final choices. Restore an exact
private checkpoint or final choices only after loading the original
context packet, selecting the restore file, entering its independent
digest and confirming replacement. The page refuses stale asynchronous
exports or restores when the underlying decisions, selected restore
file, digest or permission have changed. Clear the private view and
draft when finished. No automatic storage or network transmission
occurs. Browser success is not a substitute for authoritative Python
replay.

The separate private branch replay schema supports quote-context,
quote-context-review-roster, quote-context-review-result and
quote-context-review-workbench. It stores source bindings and bounded
context inputs only; all original and stage-specific confirmation
controls are required fresh every invocation. It does not persist
authority or permit any external execution.


### Consolidated read-only private evidence and review ledger

The `manual-evidence-profile-branch-review-ledger` route consolidates
exact original returned claims, literal citation provenance and any
explicitly supplied independent human review and selection artifacts.
It is a private metadata report, not a workflow proposal, semantic
adjudication, approval, decision on source access or verified business
outcome. This provides a single view of the existing private journey
without requiring a human operator to manually join many receipts.

Choose an explicit mode, according to the artifacts actually retained:

| Mode | Claim dispositions | Occurrence selection | Selected context dispositions |
| --- | --- | --- | --- |
| baseline | Not supplied | Not supplied | Not supplied |
| claims | Supplied | Not supplied | Not supplied |
| selection | Not supplied | Supplied | Not supplied |
| claim-selection | Supplied | Supplied | Not supplied |
| contexts | Not supplied | Supplied | Supplied |
| combined | Supplied | Supplied | Supplied |

Each mode has preview, export, verify and page suboperations, for example
`baseline-preview`, `selection-export` or `combined-page`.
All modes require complete original quote-provenance inputs plus
`--retained-quote-provenance` and `--quote-provenance-sha256`, and
the fresh `--confirm-local-review-ledger` flag.

Modes supplying claim review require
`--human-analysis-choices`, `--human-analysis-choices-sha256`,
`--retained-human-analysis-review`, `--human-analysis-review-sha256`
and `--confirm-local-human-analysis-review`. The review result is
reproduced from the exact normalized original response and exact
canonical human choices, not merely accepted as a sealed summary.

Modes supplying occurrence selection require
`--quote-inspection-choices`, `--quote-inspection-choices-sha256`,
`--retained-quote-inspection-result`, `--quote-inspection-result-sha256`
and `--confirm-local-quote-inspection`. This includes explicit zero
selection; zero is not the same as an omitted selection artifact.

Modes supplying selected context review additionally require
`--candidate-context-bytes-per-side`,
`--max-quote-inspection-packet-bytes`,
`--retained-quote-context-packet`, `--quote-context-packet-sha256`,
`--quote-context-review-choices`, `--quote-context-review-choices-sha256`,
`--retained-quote-context-review`, `--quote-context-review-sha256`,
`--confirm-local-quote-context-retention` and
`--confirm-local-quote-context-review`. The original private chain
and context packet are reproduced before the ledger is projected.
Every supplied artifact must share the exact same original request,
response, quote provenance and, where applicable, occurrence selection.
A review from a different branch or different returned response cannot
be substituted merely by matching reference aliases. Independent
choices and retained summary digests are both required.

Supply all original stage confirmations afresh. Preview prints the
exact internal ledger digest unless private JSON output is explicitly
requested. Export requires a new exclusive private output path and
an independently recorded expected preview digest; verify reproduces
and compares exact retained bytes. All retained source paths, optional
branch inputs and the output are protected from overlap. The original
branch and profile tree are not modified.

The ledger includes:
- all returned claims, including an uncited hypothesis, original
  limitation counts, literal/retained/unretained citation occurrences,
  optional claim dispositions and optional context disposition counts;
- every literal citation with exact portable candidate/source alias,
  retained occurrence kinds, explicit selected ordinals and context
  counts where the corresponding artifacts were supplied;
- every selected portable evidence candidate, including uncited
  candidates, and every original retained source artifact, including
  omitted artifacts, with distinct source and candidate byte counts;
- optional individual selected context dispositions; and
- in combined mode, a complete claim-state by context-state cross-tab.

The cross-tab counts selected context occurrences, not independent
claims, agreement, reviewer consensus, semantic support or completed
inspection. An original claim without selected contexts is not an
approved or completed claim. Global original counts are conserved
across the claim, citation, evidence and source partitions. A null
optional field means the corresponding independent review artifact
was not supplied to this particular report. It is not zero, explicitly
unreviewed or a claim that no prior review exists. A zero in a supplied
review population is an actual count. A baseline for a declined or
insufficient-evidence response includes zero claims/citations and all
original evidence/source denominators without invented dispositions.

Distinct quoted-byte coverage retains the interval union from the
original quote-provenance and optional occurrence-selection artifacts.
It does not add context expansion bytes or count repeated quotes as
new distinct source bytes. Literal presence is not semantic support.

Use a mode-specific page suboperation, with
`--review-ledger-sha256`, an explicit `--family`, offset and limit,
and `--show-private-json`. Common families are claims, citations,
evidence and sources. Contexts is available only in contexts/combined
mode, and claim_context_disposition_counts only in combined mode.
An unavailable family is refused rather than returned as an empty
review. Pages preserve original global denominators.

#### Read-only offline ledger dashboard

Use `manual-evidence-profile-branch-review-ledger-dashboard` with
the exact same mode and original ledger inputs, the retained
`--retained-review-ledger` path and `--review-ledger-sha256`, an explicit
`--max-review-ledger-dashboard-bytes` budget and the additional fresh
`--confirm-local-review-ledger-dashboard` confirmation. The
mode-specific preview/export/verify operations reproduce the
original ledger and exact private package before export.

Open private-review-ledger-dashboard.html locally and explicitly
confirm permission to display the embedded private metadata. This
HTML contains the complete metadata ledger, but does not embed claim
statements, quotations, source/context text or private reasons. It
remains private even when its visual display is hidden. The browser
checks exact embedded canonical bytes and the original ledger-body
digest before display; this is not a substitute for authoritative
Python source replay or independent retention of the package digest.

The dashboard presents global original denominators and the supplied
row populations. Choose claims, citations, evidence, retained sources
or an available context/cross-tab family. Filter displayed aliases,
states or counts and page through 20, 50 or 100 rows. Filters affect
only displayed rows, not global denominators, original population
membership or any underlying choice. No action, review modification,
provider access, automatic persistence, or network transmission is
available. Hide the private view when finished; hiding does not erase
the metadata from the local HTML file.

The private branch replay schema provides six review-ledger modes and
six matching review-ledger-dashboard modes. Each fixed mode exposes
only its required source fields and available page families; all
confirmation controls must be supplied fresh. Replay bindings cannot
implicitly add a missing review, store authority or change the
original source-profile tree.

These exact byte and count checks support a human-led external-AI
implementation workflow. They do not prove source truth, business
meaning, independent human agreement, implementation feasibility,
deployment authorization, actual customer acceptance or ROI.


### Compare independently retained private review ledgers

The `manual-evidence-profile-branch-review-ledger-comparison` route
compares two to six explicitly supplied retained ledgers for exactly
one original quote-provenance report. It replays every ledger from
its original retained inputs, including the separately supplied claim
review, occurrence selection and context review artifacts required by
that ledger's mode. Supplied order is not chronology. A different
ledger is not necessarily a different reviewer, independent
observation, newer judgment or improved review.

Build a canonical private comparison index with
`index(report_pin, entries)` from
`task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator`.
Each ordered entry is a six-element tuple:

1. Exact ledger mode (baseline, claims, selection, claim-selection,
   contexts or combined).
2. Absolute canonical retained ledger path.
3. Independently retained internal ledger report digest.
4. Claim binding, or null: choices path, whole-file choices digest,
   retained claim review path, internal claim review digest.
5. Selection binding, or null: inspection choices path, whole-file
   choices digest, retained inspection result path, internal result
   digest.
6. Context binding, or null: explicit context byte budget per side,
   maximum context package bytes, retained context packet path,
   internal packet receipt digest, context review choices path,
   whole-file choices digest, retained context review result path,
   internal result digest.

The optional binding population must exactly match the explicit mode.
Retain the index and independently record its whole-file SHA-256.
The same input path may be shared across snapshots only if its
explicit role and digest are identical. Ledger identities must be
distinct. Shared input identities are not independent reviewers.
All original and optional input paths and output destinations must
be disjoint except for the explicitly shared same-role bindings.
Absolute paths are private and are not printed in comparison output.

Use `index-preview` with `--ledger-comparison-index`,
`--ledger-comparison-index-sha256`, `--quote-provenance-sha256`
and `--confirm-local`. With explicit `--show-private-json`, the
description reports snapshot modes, input role counts and the
additional fresh confirmation flags required by the index. This
operation validates the canonical index bytes and path relationships;
it does not open bound ledger or evidence files, replay their source
chain, or supply any confirmation.

For `preview`, `export`, `verify` and `page`, supply all original
quote-provenance inputs and confirmations, `--retained-quote-provenance`,
`--quote-provenance-sha256`, the exact comparison index path and
digest, `--confirm-local-review-ledger-comparison`, and exactly the
additional confirmation flags reported by index-preview. These
always include `--confirm-local-review-ledger`; they additionally
include the original human claim review, occurrence inspection,
context retention and context review confirmations only when those
artifacts are actually supplied. No stored index value conveys
authority. Each ledger is reproduced and checked against its
independently retained bytes. The report, index and retained ledger
bytes are checked again before returning. This is not an atomic
cross-snapshot transaction or a source-system authenticity check.

The report preserves the original claim, citation, candidate,
artifact and occurrence populations. A missing review artifact,
explicitly unselected retained occurrence, selected occurrence with
no supplied context review, and explicitly unreviewed context are
different states. Unretained occurrences have counts but no invented
labels. Context rows are joined by original citation reference and
occurrence ordinal; local I-prefixed context aliases can change when
a different set of occurrences is selected. Different context packet
digests are not treated as identical contexts even if the labels match.

All snapshot pairs are compared in supplied order. The pair rows
include descriptive cross-counts for claim labels, occurrence
selection and context labels, exact supplied artifact identity
groups, and right-minus-left numeric differences only where both
counts are supplied. A matching label does not prove equal private
reasons, human agreement or completed inspection; numeric changes
are not measured progress. No preferred snapshot is selected.

For each pair, exact selected interval unions are reconstructed from
original retained quote segments. The pair source and candidate
coverage rows include left, right, shared, left-only, right-only,
union and right-minus-left distinct byte counts. A zero numerical
difference can coexist with disjoint intervals. Copied and inserted
marker candidate byte unions are kept separate; markers have no
original source offsets. Interval identity is checked on exact
half-open unions within each original artifact/candidate. No
context-expansion bytes or repeated quotations inflate coverage.
Unavailable selection coverage remains null, rather than zero.
All original sources and candidates remain in the denominator,
including uncited and omitted sources.

Export requires an independent preview digest and exclusive private
output path. Verify reproduces the exact retained report. Use page
with `--ledger-comparison-sha256`, `--family`, offset and limit,
and explicit private JSON disclosure. Families are snapshots,
claims, citations, occurrences, evidence, sources, pairs,
artifact_identity_groups, pair_source_coverage and
pair_candidate_coverage. The pair coverage populations include
every original artifact or portable candidate for every supplied
pair. All pages preserve global original counts.

#### Offline private review snapshot comparison dashboard

Use `manual-evidence-profile-branch-review-ledger-comparison-dashboard`
with the same original comparison inputs and fresh confirmations,
`--retained-ledger-comparison`, `--ledger-comparison-sha256`,
an explicit `--max-ledger-comparison-dashboard-bytes` budget and
`--confirm-local-ledger-comparison-dashboard`. The usual preview,
export and verify operations reproduce the full original comparison
and exact dashboard package.

Open private-review-ledger-comparison-dashboard.html locally and
explicitly confirm display permission. The browser checks the
embedded canonical bytes and report-body digest, distinct snapshot
identities, original retained row populations, exact state
denominators and pair overlap arithmetic. This does not substitute
for authoritative original source replay. The dashboard is read-only
and embeds private metadata, not original text, private reasons
or paths. Hide the display after use; hiding does not erase the file.

Select an explicitly supplied pair, browse the original claim,
citation, occurrence, source or candidate population, and inspect
the exact pair source/candidate overlap rows. The pair totals
display shared, exclusive and union source bytes and shared
inserted marker bytes. Artifact identity groups cover all supplied
snapshots, not only the active pair. Filters and pagination change
only the visible rows, never global counts or retained choices.
No action, provider access, persistence or network transmission
is available. Source truth, semantic agreement, reviewer identity,
workflow completion, deployment authority and customer ROI remain
outside the scope of this deterministic comparison.


#### Author exact private comparison bindings without opening evidence

The `manual-evidence-profile-branch-review-ledger-comparison-index`
route authors the comparison index from explicit, independently
retained snapshot descriptors. It is an optional convenience for
operators who otherwise would construct the canonical index in Python.
No descriptor or index is a review result, source replay, assertion
that a bound file exists, or permission to access an artifact.

For each snapshot choose its actual ledger mode and use
`snapshot-<mode>-preview`, `snapshot-<mode>-export`, or
`snapshot-<mode>-verify`. For example, the baseline mode requires
`--quote-provenance-sha256`, `--retained-review-ledger`,
`--review-ledger-sha256`, and the fresh
`--confirm-local-index-authoring`. The other modes require their
explicit claim, occurrence-selection and context-review bindings
with the same path and digest names as the consolidated ledger
operator. Context modes also require their original context budget
and maximum packet byte budget.

Preview prints the whole-file SHA-256 of the proposed canonical
descriptor. Export to a new exclusive private `--output` with that
independently recorded `--expected-bytes-sha256`. Verify compares
the exact retained descriptor bytes. Explicit `--show-private-json`
prints the metadata-only receipt, not the descriptor or its paths.
The descriptor itself records private paths and must remain local.
It does not assign a snapshot ordinal.

After creating between two and six distinct descriptors, use
`index-preview`, `index-export`, or `index-verify`. Supply the
same common provenance digest, the fresh index-authoring confirmation,
and one repeated `--snapshot-descriptor PATH SHA256` pair for each
descriptor in the intended order. The order is explicitly supplied,
not inferred from modification times or other chronology. Shared
bound inputs are permitted only under identical roles and exact
digests. Repeated ledger identities, conflicting bindings, nested
paths, descriptor/input aliasing and output/input overlap are refused.

The index preview prints the whole-file digest of the existing
canonical comparison index format. The index export/verify operations
require the same independent preview digest and exclusive private
destination. The descriptor and index receipts expose only explicit
mode, digest, population and role metadata; they exclude paths.
The ordinary comparison route subsequently requires the complete
original provenance inputs and every applicable fresh confirmation.
Index authoring does not read or authenticate underlying ledger,
choice, context packet, or original evidence files.

#### Multi-snapshot exact retained-byte selection membership

The `manual-evidence-profile-branch-review-ledger-comparison-membership`
route extends pairwise overlap to the whole explicitly supplied
snapshot population. It requires the complete original comparison
bindings and fresh confirmations, an exact
`--retained-ledger-comparison` path and
`--ledger-comparison-sha256`, plus
`--confirm-local-selection-membership`.

The authoritative preview reproduces each original ledger and the
comparison. It independently reconstructs the retained quote byte
unions and explicitly selected intervals from original provenance.
An interval sweep partitions each retained union by the exact set
of supplied selection snapshot ordinals. Byte membership groups
contain counts and snapshot ordinals only; they expose neither
source coordinates nor underlying text.

There are four separately reported coordinate populations:

- Original retained copied-source byte unions, grouped by artifact.
- Retained portable candidate byte unions, grouped by candidate.
- Retained copied candidate bytes, without inserted mask markers.
- Retained inserted marker candidate bytes, without original source
  coordinates.

For every population the report preserves the retained distinct
byte denominator, the exact nonzero membership groups, a complete
histogram from zero through the number of supplied selections,
the union selected at least once, the intersection selected in
every supplied selection, the retained bytes selected in no
supplied selection, and the distinct selected bytes by snapshot.

An empty supplied selection is an observed zero, while a missing
selection artifact is not counted as empty. With no supplied
selection artifacts, the membership groups, histogram and selected
counts remain null even if the retained quote denominator is zero.
An explicitly supplied selection with zero retained bytes yields
an actual zero-valued histogram. A reused identical selection
artifact is still only a supplied snapshot binding; its repeated
membership is not an independent reviewer vote.

Original omitted sources and uncited evidence remain visible,
including those with zero retained quote bytes. Repeated literal
matches and overlapping intervals contribute only their distinct
coordinate union. Unretained occurrence matches and expanded
surrounding-context bytes do not enter the membership population.
The report reconciles every original pair's shared, exclusive,
union and distinct-byte difference counts from the independently
computed membership groups. Candidate copied and marker partitions
are checked separately at the original row and aggregate levels.

Use preview, export and verify with the usual independent preview
digest and exclusive private destination. The page operation
requires `--selection-membership-sha256`, explicit `--family`
(snapshots, sources, candidates or populations), bounded offset
and limit, and explicit private JSON disclosure. Pages preserve
original retained and unretained occurrence counts and supplied
versus unavailable selection denominators.

The resulting counts describe retained evidence membership only.
They do not establish human agreement, reviewer independence,
semantic support, review progress, source truth, workflow
completion, priority, implementation approval or execution
authorization.


#### Fixed private relational tables for local membership analysis

Use the `manual-evidence-profile-branch-review-ledger-comparison-membership-tables`
route to retain a deterministic local CSV package rather than manually
flattening the nested membership JSON. It requires all original
comparison and membership inputs and fresh confirmations, an exact
`--retained-selection-membership` path and
`--selection-membership-sha256`, an explicit
`--max-selection-membership-table-bytes` package budget, and
`--confirm-local-selection-membership-tables`.

Preview reproduces the original retained source chain, all supplied
ledgers, comparison and membership report, then prints the exact
package receipt digest. Export requires a new exclusive private
directory with `--output` and independently recorded
`--expected-sha256`; verify reproduces the original package and
compares every retained file. Explicit `--show-private-json`
prints the metadata-only package receipt.

The package contains five fixed ASCII CSV tables, a canonical JSON
data dictionary and a canonical JSON receipt:

| File | Population |
| --- | --- |
| private-selection-snapshots.csv | All supplied snapshots and selection availability |
| private-selection-populations.csv | Four global coordinate populations and all source/candidate rows |
| private-selection-membership-groups.csv | Positive exact membership groups within each coordinate population |
| private-selection-histograms.csv | Complete observed selection-count histogram, including zeros |
| private-selection-population-by-snapshot.csv | Every population by every supplied snapshot, including unavailable rows |
| private-selection-table-dictionary.json | Field types, nullability, primary keys, relations and original denominators |
| private-selection-table-receipt.json | Exact file sizes and SHA-256 digests, row counts, lineage and nonauthorization flags |

Each table has a fixed header, LF line endings and comma separators.
The population table is the parent for the group, histogram and
population-by-snapshot tables. The snapshot table is the other
parent of population-by-snapshot. Use generated population IDs
and snapshot ordinals to join rows; do not join by position after
sorting or filtering. The dictionary declares all keys and types.
Global rows duplicate the aggregate of the applicable original row
populations; do not sum global and row scopes together. Copied and
marker candidate rows partition the candidate population, not
additional independent evidence.

A blank nullable numeric field means unavailable, not zero.
A numeric zero is an observed count. The group label `none`
represents retained bytes selected in no supplied selection,
while `s1_s3` represents selection by supplied snapshot ordinals
one and three. These labels are fixed text rather than bare
hyphenated numbers that spreadsheet software might parse as dates.
If no selection artifact was supplied, the group and histogram
tables have headers only, and the population-by-snapshot table
preserves unavailable counts. Import digests, labels and identifiers
as text and count columns as integers; automatic spreadsheet
type inference may otherwise change their presentation.

The exporter permits only bounded counts, exact digests, generated
identifiers and fixed enum labels. It does not copy arbitrary
user-supplied strings or source paths into CSV cells. It independently
checks the membership group partition, histogram, selected counts
by snapshot and original coordinate-population totals. Source text,
source coordinates, claim text, quote text and private reasons
are not exported. The package still contains private metadata and
must not be distributed without separate authorization.

A declined or insufficient-evidence return with no claims does not
create a second synthetic ledger simply to enable comparison:
the original claim and occurrence review contracts require nonempty
rosters. A single baseline remains available, and repeated identical
ledger identities are refused. This is distinct from a nonempty
citation roster with an explicitly empty occurrence selection.

The tables are descriptive, not evidence that a workflow is
complete, reviewers agree, a claim is supported, or an intervention
is approved. They do not execute actions or transmit data.


#### Standalone downstream verification of a private membership table package

The authoritative table export described above reproduces the original
source chain. A downstream local analyst who has been separately
authorized to access the resulting private table package need not
reopen the original evidence merely to check package integrity.

Use `manual-evidence-profile-branch-review-ledger-comparison-membership-tables-verify`
with `--retained-selection-membership-tables`, an independently retained
`--selection-membership-tables-sha256`, and the fresh
`--confirm-local-membership-table-verification`. The package receipt
digest is the exact body digest printed by the original export, not
the SHA-256 of the entire receipt file. Do not obtain the supposedly
independent digest from an untrusted package itself.

The verifier first authenticates the canonical receipt, then reads only
the seven fixed private package files. It checks private regular-file
custody, exact directory membership, all declared file sizes and
digests, byte budgets, canonical ASCII CSV encoding, the regenerated
fixed data dictionary, types, nullability, unique primary keys,
canonical row ordering, and all foreign-key relationships. It
independently recomputes every membership group's histogram, all
population-by-snapshot rows, the supplied versus unavailable selection
denominator, original row/global totals and copied/marker partitions.
It re-reads the exact files before returning.

Use preview for the exact verification digest, export to retain a new
exclusive private verification JSON, or verify to reproduce the
retained verification JSON. Export/verify require the independently
recorded preview digest via `--expected-sha256` and an explicit
`--output` path outside the original package. Explicit
`--show-private-json` exposes the verification metadata. The page
operation also requires the independent `--verification-sha256`,
an explicit family (snapshots, populations, groups, histograms or
by_snapshot), and bounded offset and limit. Pages use typed JSON,
including null rather than empty strings for unavailable numeric
values, and preserve the original global denominators.

Package verification authenticates bytes against the independently
provided receipt digest and establishes structural consistency only.
It does not authenticate the package creator, infer authority or
freshness, independently reconstruct original coordinate membership,
verify the underlying source truth, or replace authoritative original
source replay. A coordinated fabricated but internally consistent
package is not made truthful by hashing it. The operator does not
accept arbitrary paths or schema-defined code from the package and
does not contact an external service. All verification results remain
private metadata.

#### Explicit local selection-cohort analysis

Use `manual-evidence-profile-branch-review-ledger-comparison-membership-tables-cohort`
to compare a deliberately chosen subset of available selection snapshots
against the other supplied selections. It takes the original retained
table package path and independent package receipt digest, independent
verification digest, both fresh local verification and cohort
confirmations, and one repeated `--chosen-snapshot-ordinal` for each
chosen snapshot, in strictly increasing order.

For example, after independently verifying a six-snapshot package,
if selection artifacts exist for snapshots 3, 4, 5 and 6, choosing
3 and 5 compares the retained-byte memberships of those snapshots
against 4 and 6. Snapshots 1 and 2, whose selection artifacts are
unavailable, are neither empty selections nor members of either
cohort. Choosing an unavailable snapshot, repeated ordinal, empty
cohort or unsorted ordinal sequence is refused. No cohort is
recommended or inferred.

For every original coordinate population the report includes the
chosen membership groups and histogram, the other supplied membership
groups and histogram, original full membership, a complete joint
histogram of chosen and other selection counts, and the exact
disjoint chosen-only, other-only, both and neither byte union counts.
The joint histogram independently reproduces both marginal histograms
and the original full histogram. The copied and inserted marker
candidate populations retain their exact partition in each projection.

If the chosen cohort contains all supplied selection snapshots,
the other-supplied cohort is unavailable. Its selected counts,
joint histogram and cross-cohort metrics remain null rather than
inventing an observed empty selection. A genuinely supplied but
empty selection is still an observed zero. The retained-byte
denominators remain unchanged even when both supplied cohorts have
zero selected bytes.

Use preview, export, verify or page. The usual expected preview
digest and exclusive output rules apply. Pages require
`--cohort-sha256`, explicit `--family` (snapshots, populations or
global_populations), bounded offset and limit, and explicit private
JSON disclosure. The original verified table package is reread and
rechecked for every operation. This local calculation never opens
underlying evidence paths or reconstructs private coordinates.
Repeated snapshot bindings are not independent reviewers, cross-cohort
membership is not agreement or semantic evidence, and numeric
differences are not progress, priorities, or deployment approvals.


#### Bounded private membership predicate queries

Use `manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query`
to compute exact membership-set predicates over the retained private
table package. This is a fixed descriptive query interface, not SQL,
arbitrary Python, a semantic search, or an instruction to inspect
underlying evidence. It does not expose original private coordinates.

The specification is bound to the exact table package receipt digest,
the exact independently verified downstream verification digest, and
the actual available selection snapshot ordinals. Author it using
`spec-preview`, `spec-export`, or `spec-verify`, with the retained
table package path, `--selection-membership-tables-sha256`,
`--verification-sha256`, both fresh local verification and query
specification confirmations, and between one and eight repeated
`--predicate REQUIRED EXCLUDED MIN MAX` arguments.

Each predicate uses fixed ordinal-set labels, such as `s3_s5` or
`none`, and canonical bounded integer minimum and maximum selection
counts. REQUIRED means every named supplied snapshot must be present
in a retained membership group. EXCLUDED means none of those named
supplied snapshots may be present. MIN and MAX constrain the total
number of selected available snapshots, inclusively. For example, in
a package with available selection snapshots 3, 4, 5 and 6:

- `--predicate s3_s5 s4 2 3` selects retained bytes present in both
  3 and 5, absent from 4, with a total membership count of 2 or 3.
- `--predicate none none 0 0` selects retained bytes present in
  no available selection snapshot.
- `--predicate none none 0 4` selects the entire retained union.

Unavailable snapshot ordinals cannot appear in required or excluded
sets. Repeated ordinals, conflicting required and excluded sets,
infeasible count bounds, repeated exact predicates, and an unavailable
selection population are refused. Distinct predicate definitions may
still be logically equivalent or match the same retained bytes; the
interface never treats them as independent observations.

Specification preview prints its canonical whole-file digest.
Export requires an independent expected digest and a new exclusive
private output file; verify reproduces the exact bytes. Explicit
`--show-private-json` prints only the fixed specification metadata.
The specification records predicates, not a recommendation to use them.

For execution use preview, export, verify or page, with the original
retained package path and independent receipt and verification pins,
`--query-specification`, `--query-specification-sha256`, and fresh
local verification and query confirmations. Each operation rereads
and checks the original fixed package and exact query specification.
The output remains a private, metadata-only result.

For every original coordinate population (including omitted sources,
uncited candidates, and zero retained-byte rows), the result preserves:

- Original complete retained membership.
- Each predicate's matched and unmatched groups, complete histograms,
  selected-byte counts by supplied snapshot and distinct denominators.
- Pairwise shared, exclusive, either and neither matched byte counts
  and exact retained matched-set equality.
- A disjoint batch-membership partition by the exact matching query
  ordinals, including bytes matched by no query.

Global totals are reconciled against the original coordinate rows.
The copied and inserted marker candidate partitions are separately
checked. Matched and unmatched counts sum to the original retained
denominator. Summing overlapping predicates' matches is not a valid
union; use the explicit batch or pairwise overlap fields.

Pages require the independently recorded `--query-sha256`, an
explicit family (queries, populations or global_populations), bounded
offset and limit, and explicit private JSON disclosure. Large pages
that exceed the fixed byte budget are refused; request fewer rows.
The result preserves all original denominators, including unavailable
selection snapshots and unretained occurrence counts.

This interface provides exact descriptive arithmetic that an external
AI or authorized human can interpret separately. It does not verify
source truth, semantic support, reviewer agreement, business priority,
workflow completion, implementation approval or execution authority.


#### Compact scoped private query packets

The full membership query result preserves nested distributions for
every original coordinate population. For a smaller downstream
context use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact`.
This optional local operator reproduces the original independently
verified table package, query specification and retained query result
before projecting a fixed-column packet.

Supply all original package and specification bindings, the exact
`--retained-query-result` path and independent `--query-sha256`,
fresh local verification and query confirmations, and
`--confirm-local-compact-query`. Choose between one and 32 original
`--population-id` values in their original population order and
one or more increasing original `--query-ordinal` values. No
population or predicate is chosen automatically. Use the original
query result's population and query pages to identify the exact
identifiers. The original population order is not a ranking.

Specify `--max-compact-packet-bytes` (up to 524288). The operator
refuses any result above the budget rather than silently dropping
rows. Use preview, export or verify with the usual independent
preview digest and exclusive output destination. The full retained
query result remains available separately.

The compact packet retains the selected predicate definitions,
original population and query denominators, explicit omitted
identifiers and ordinals, available and unavailable snapshot counts,
and selected versus omitted population counts by scope and coordinate
kind. Each selected coordinate population carries fixed-column query
and pair rows, with the column names declared once in the packet.
It also preserves the disjoint batch-membership groups projected onto
the selected predicates. In particular, a group that matched only
omitted predicates is a group matching none of the *selected*
predicates; it is not evidence that the original full query batch
matched nothing.

The compact calculation rechecks the full selected rows against
original membership groups and predicates before projecting them.
The exact union, shared, exclusive, neither and all-selected
counts describe the selected subset only. Global and original
row scopes must not be added together. Copied and marker candidate
populations are a partition, not independent evidence. The packet
does not include full matched/unmatched snapshot distributions;
retrieve the retained full report for that detail.

The packet is private metadata even though it excludes original
source text, source coordinates, claim text, private paths and
private reasons. It is not permission to transmit any metadata
to a provider. The operator neither calls an external AI nor
assigns priorities, semantic support, reviewer agreement, business
decisions, approval or execution authority.


#### Standalone verification of compact private query packets

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-verify`
when an authorized local analyst has a compact packet and its separately
retained body digest but does not need to reopen the entire source-derived
query report. Supply `--retained-compact-query`, the independent
`--compact-query-sha256`, and the fresh
`--confirm-local-compact-query-verification`. This opens only the
explicitly named private packet, not any original evidence file.

The verifier checks exact canonical bytes and digest, fixed fields
and column definitions, original global denominators, selected and
omitted query and population identities, predicate bounds and the
positive disjoint batch membership groups. It independently computes
selected query matched and unmatched byte counts, pair intersection,
exclusive, either and neither counts, and selected batch union and
intersection counts. It checks all included global and original-row
partition relationships: complete included partitions must agree exactly;
partial included components must remain within the included parent.
An omitted parent or component is not an observed zero.

The compact packet intentionally omits original snapshot membership
groups. The reported original group counts can be checked for necessary
bounds and matched/unmatched partition consistency, but cannot be
independently reproduced from the projected query batch. The verifier
does not reexecute predicates against original membership, authenticate
the creator, verify freshness, authenticate omitted measurements or
infer authority. The full retained query and authoritative original
source replay remain separate requirements.

Use preview, export or verify with the usual independent preview
digest and exclusive private output path. Use page with the independent
`--verification-sha256` and explicit family (populations, predicates,
query_counts, pair_counts or batch_groups), offset, limit and private
JSON disclosure. Typed pages expand the fixed columns into named
fields without disclosing additional underlying data. Every page
preserves the original and selected/omitted denominators.

#### Reconcile multiple independently retained compact query packets

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-coverage`
to reconcile between two and eight separately retained compact chunks.
Supply one repeated `--packet PATH SHA256` for every independently
pinned private packet, in explicit order, and
`--confirm-local-compact-query-coverage`. Paths must remain disjoint;
repeated packet identities and differing original query lineage or
denominators are refused.

The operator independently verifies each packet and compares every
common predicate definition, original coordinate population identity,
individual query measurement and jointly supplied pair measurement.
For each shared population it also projects both exact batch partitions
onto the common predicate subset and compares them. Agreement of
marginal and pair counts is not sufficient to establish identical
higher-order membership.

The report retains every original population and predicate identity,
including unavailable measurements, with the exact supplied packet
ordinals for each observation. A missing population has unavailable
coordinate size and retained counts, not zero. A supplied population
with zero retained bytes remains an actual observed zero. For every
original query pair, the report distinguishes a supplied joint
measurement from a missing population, a missing query measurement or
two separately supplied queries with no jointly supplied measurement.

The union of available query measurements for a population has an
observed joint batch only when at least one supplied packet contains
that entire union. Even all available pairwise intersections do not
generally identify a unique joint distribution. The operator refuses
to infer that distribution. If a joint packet exists, its batch groups
and exact selected union/intersection counts are retained with the
supplying packet ordinals. Coverage counts measure supplied metadata
cells, not distinct original source bytes or independent reviewers.

Use preview, export, verify or page. The usual expected preview digest
and exclusive private output rules apply. Pages require
`--coverage-sha256`, an explicit family (packets, predicates,
populations or packet_pairs), bounded offset and limit, and explicit
private JSON disclosure. Each operation rereads the exact retained
packets and checks their independently supplied digests. Packet order
is not chronology, and a repeated measurement is not a new independent
observation. This is a private metadata consistency and availability
report, not authoritative original-source verification, semantic
support, business priority or permission to transmit any data.


#### Cross-packet consistency of original coordinate partitions

Compact coverage now additionally checks additive relationships across
separately supplied packets. A global parent and its original artifact
or candidate component rows need not appear in the same packet.
For every included parent, the operator checks the sum of retained
bytes in included components against the parent. It requires equality
only when all original components are supplied. It also checks
original material coordinate sizes and the shared portable candidate
coordinate size across separately supplied copied and marker rows.

For every nonempty query subset jointly observed in an actual parent
packet, the operator projects that parent's observed disjoint batch
groups onto the subset. Each component is eligible for that check only
if one actual component packet jointly supplies the same subset.
The exact group counts from disjoint eligible components must not
exceed the parent counts. Equality is checked only if every original
component jointly supplies the subset. A zero-byte component whose
joint subset was not supplied remains unavailable for that joint check.

The coverage report records the number of original and supplied
components, the complete versus partial retained-byte checks, the
number of observed parent subsets, the complete and partial joint
checks, and the number of observed parent subsets without any
component observation. It records the largest checked complete and
partial joint subset sizes. These checks cover all observed parent
subsets and do not reconstruct a joint distribution from separate
marginals. Distinct original membership-group cardinalities are not
summed as if they were coordinate byte counts. The consistency checks
are necessary observed-subset constraints, not proof of global joint
satisfiability, source truth, or independent reviewer agreement.

#### Explicit gap requests from retained compact coverage

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-requests`
to create a bounded, metadata-only request roster. Supply the original
two to eight repeated `--packet PATH SHA256` bindings, an independently
retained `--retained-compact-coverage` and
`--compact-coverage-sha256`, and the fresh
`--confirm-local-compact-gap-requests`. Each invocation reproduces
and checks the exact original coverage, including cross-packet
partition constraints.

Choose the precise original `--target-population-id` values
(up to 128, unique and in original order) and increasing
`--target-query-ordinal` values. Choose one `--target-mode`:

- `counts`: request only each unavailable individual query measurement.
- `pairs`: request each unavailable jointly supplied pair among the
  chosen queries. At least two query ordinals are required.
- `joint`: request the exact chosen query subset for each population
  lacking a single packet containing that entire subset.

Availability is derived from actual packet scopes, not from an
assumption about the values. A complete target creates no requests.
Pairwise coverage does not remove a missing higher-order joint
request, and a jointly supplied target subset does not require the
entire union of all other supplied queries to be available.

Specify `--max-populations-per-request` (1 to 32),
`--max-request-count` (1 to 512), and
`--max-compact-packet-bytes` (1 to 524288). The roster groups
identical missing query scopes in canonical original population
order and splits only on the explicit per-request population bound.
It refuses a roster above the explicit request-count or fixed
metadata budget rather than silently dropping gaps. The per-request
byte budget is checked against actual packet bytes during fulfillment,
not guessed from a provider token count.

The roster preserves original, target and nontarget denominators;
actual supplying packet ordinals; unavailable individual, pair and
joint observations; and exact scope for each request. When a requested
pair or joint batch necessarily repeats already supplied counts,
those repeated measurements are separately counted. Counts across
requests may overlap and are not unique evidence bytes.

Use preview, export, verify or page. The usual expected preview
digest, independent input pins, and exclusive output destination
rules apply. For pages use `--gap-requests-sha256`, family
`targets` or `requests`, bounded offset and limit, and explicit
private JSON disclosure. This roster is not an instruction to
automatically fetch all missing evidence, a ranking, proof that
original evidence remains accessible, or permission to transmit it.

#### Fulfill one exact retained gap request locally

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-fulfillment`
to fulfill one request only. Supply the same complete original gap
bindings and explicit target/budget flags, the exact retained
`--retained-gap-requests` and independently recorded
`--gap-requests-sha256`, and an explicit `--request-ordinal`.
Also supply the original independently verified table package,
verification digest, query specification and independently retained
full query result, with all fresh local verification, query, gap
and fulfillment confirmations. No request is selected automatically.

Fulfillment replays the original coverage and gap plan, independently
reproduces the full query from its original table package and exact
query specification, and compares every previously supplied compact
packet byte-for-byte against the corresponding full-query projection.
An internally consistent but fabricated compact packet is refused if
it does not reproduce from that original full query. All retained
input paths and any output path must be disjoint; retained exact
bytes are rechecked.

The new packet uses the existing compact query schema and the
request's exact population IDs, query ordinals and byte budget.
There is no silent widening or truncation. Preview prints the compact
packet digest; export and verify use the usual independently recorded
expected digest and exclusive output rules. Explicit private JSON
disclosure prints the exact packet. The output can subsequently be
included in a new explicitly chosen coverage set, subject to the
coverage operator's existing eight-packet bound.

These operations do not dispatch requests to an external provider
or reopen original sensitive evidence. They reproduce the independently
verified private table package and full query, not authoritative
original-source truth. All metadata remains private until separately
authorized for use or distribution.


#### Fulfill a bounded batch of explicitly selected gap requests

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-batch`
when more than one independently retained request should be fulfilled.
Supply the same complete original gap and full-query replay bindings
as for single-request fulfillment, but choose one or more strictly
increasing repeated `--request-ordinal` values. Also provide an
explicit `--max-gap-batch-package-bytes` and fresh
`--confirm-local-gap-batch-fulfillment` alongside the original
verification, query and gap confirmations.

The original full query, coverage and gap plan are replayed once per
batch. Every prior packet is independently reproduced from that full
query before any new packet is projected. Each selected request
retains its own original population IDs, query ordinals and exact
byte budget. The maximum number of new packets is eight minus the
number of prior packets; the operator never drops, merges, or
automatically replaces a prior packet to create additional capacity.
A request can be selected only if it exists in the exact retained
original roster. Empty selections, duplicate ordinals and an
insufficient remaining packet capacity are refused.

The batch creates a private directory containing:

| File | Meaning |
| --- | --- |
| private-fulfilled-request-NNN.json | One compact packet per explicitly selected original request ordinal |
| private-updated-compact-coverage.json | Exact reconciliation of all prior and newly generated packets |
| private-remaining-gap-requests.json | Recomputed remaining gaps for the original target and original budgets |
| private-gap-batch-receipt.json | File manifest, digests, selected ordinals, exact original and updated denominators |

The remaining roster preserves the original target mode, population
IDs, query ordinals and limits. Its missing measurement scopes equal
the original missing scopes minus exactly the fulfilled request
scopes. Request ordinals in the remaining roster are newly
computed for that roster, not persistent request identities; use
the retained roster digest and exact ordinal together.

The receipt reports original, previously supplied, newly supplied,
updated and remaining unavailable population/query/pair measurement
counts. These are counts of distinct supplied metadata cells, not
source bytes or independent reviewers. A joint batch covering all
original queries cannot be lost when packets are added. However, the
number of populations with a joint batch for their *currently*
supplied queries can decrease: additional supplied predicates may
expand that target beyond any single observed joint packet. The
receipt explicitly distinguishes these two denominators.

Preview produces the independently recordable batch receipt body
digest; export and verify use `--expected-sha256` and an explicit
new or retained private output directory. All projected bytes and
package bounds are checked before writing. File custody is exclusive;
a filesystem error during a multi-file export can still leave a
partial directory. Do not treat such a directory as a successful
package until exact verification succeeds. The existing compact
packet and coverage commands can consume the new packet files
together with the unchanged original prior packets.

#### Verify a retained batch without the original full query

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-batch-verify`
with `--retained-gap-batch`, the independently retained
`--gap-batch-sha256`, the complete original ordered repeated
`--packet PATH SHA256` bindings, and fresh
`--confirm-local-gap-batch-verification`.

The verifier authenticates the canonical receipt first and derives
fixed filenames only from its validated selected request ordinals.
It checks exact directory membership, private regular-file custody,
the original package byte budget, all file sizes and digests, and
the canonical schema of each compact packet. It reconstructs the
original coverage and original gap plan from the actual original
prior packet scopes, then checks each new packet's exact requested
scope and byte budget. It independently reconstructs the updated
coverage and remaining roster and compares every retained package
file byte-for-byte, including the original receipt.

This is an integrity and downstream reconciliation check. It
does not open the original retained full query, original table
package, query specification or original sensitive evidence. The
original receipt's assertion of full-query replay is retained as
an assertion, not newly verified by this downstream operation.
An internally consistent fabricated set of packets is not made
truthful by independently pinning its bytes. The original full-query
and authoritative source-replay boundaries remain separate.

Use preview, export or verify to create or reproduce the separate
standalone verification receipt. Its independent digest binds the
exact original package and actual prior packet inputs. Explicit
private JSON disclosure prints that receipt. Neither operation
authorizes external distribution, dispatches requests, or
assigns business priority or source truth.


#### Verify successive gap batches as one explicit private chain

A valid standalone batch is not necessarily a continuation of an
earlier batch. A later batch may have selected a different target,
changed a budget, or started from a different packet population.
Use the separate chain verification operation to establish exact
structural continuity across multiple independently retained batches:

```text
manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-verify
```

Supply:

- repeated `--batch PATH SHA256` in the exact intended order, with
  each directory's independently retained original batch receipt digest;
- repeated `--packet PATH SHA256` for the complete original ordered
  packet population before the first batch;
- `--max-chain-input-bytes`, a positive explicit upper bound on the
  actual total bytes read from the initial packets and retained batch
  files (not an estimate of tokens or unique source bytes);
- fresh `--confirm-local-gap-chain-verification`.

For example, after selecting and locally fulfilling two batches with
their exact original retained gap plans:

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-verify \
  preview \
  --packet PRIVATE_INITIAL_PACKET_A INDEPENDENT_PIN_A \
  --packet PRIVATE_INITIAL_PACKET_B INDEPENDENT_PIN_B \
  --batch PRIVATE_FIRST_BATCH INDEPENDENT_BATCH_PIN_1 \
  --batch PRIVATE_SECOND_BATCH INDEPENDENT_BATCH_PIN_2 \
  --max-chain-input-bytes 8388608 \
  --confirm-local-gap-chain-verification
```

Replace the placeholder paths and digests with real independently
recorded private bindings. The example budget is illustrative;
choose an explicit bound sufficient for the actual retained inputs.

The verifier starts with the original packet population and
structurally reproduces every batch package through the existing
standalone verifier. Each subsequent batch must consume precisely
the immediately preceding remaining-roster digest, coverage digest
and ordered cumulative packet population. Even a structurally valid
batch is refused if its original gap roster was reauthored with
different scope or budget controls. The verifier never treats a
request ordinal as a stable identity across distinct rosters.

Each stage contributes only exact previously missing target scopes.
The receipt enumerates those scopes and independently reconciles the
partition of the original missing scope population into fulfilled
and still missing scopes. No stage can double count a fulfilled
scope or silently drop a previous packet. At most eight total
packets may be retained, so at most six new one-packet stages can
follow two initial packets. A chain can legitimately stop with
remaining gaps, including when its packet capacity is exhausted.
That state is reported explicitly, not treated as success for the
original evidence query as a whole.

The aggregate measurement delta keeps original, newly supplied and
remaining unavailable population/query/pair counts separate.
Completion of the explicitly selected target does not imply
availability of every original population, every original
predicate, or joint observations outside the selected target.

Use `preview` to print the independently recordable chain receipt
digest. Use `export` with `--output` and `--expected-sha256` to
retain the receipt at a separate private file, and `verify` to
reproduce and compare it. All input directories and files and the
output must be disjoint; no directory names or paths are accepted
from retained metadata. Exact directory membership and input bytes
are rechecked before a receipt is returned. The private JSON
receipt is printed only if `--show-private-json` is supplied.

The ordered sequence is explicitly supplied by the operator. It
does not authenticate chronology, receipt creators, human reviewer
independence, source truth, or any permission to disclose or act.
It never opens the original full query, original table package,
or original source evidence and cannot independently establish the
earlier receipts' full-query replay assertions. It does not choose,
dispatch, or execute remaining requests. All chain artifacts remain
private and require separate authorization for distribution.


#### Compare alternative exact gap retrieval chains

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-compare`
when there are two to six explicitly retained alternative chains
for the same original compact gap roster. For example, an operator
may have fulfilled different sets of requests, or may have retained
the same final packet population through different batch boundaries.

Supply the complete original `--packet PATH SHA256` bindings once,
in their exact original order. Use repeated
`--branch-batch BRANCH PATH SHA256` bindings for each branch's
ordered batch packages. Branch ordinals start at 1, are contiguous
and must appear in ascending branch order. Within a branch, the
batch sequence is the explicit intended order. A common stage can
be reused across branches only with the same independently
recorded receipt pin and exact same private directory binding.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-compare \
  preview \
  --packet PRIVATE_INITIAL_A PIN_INITIAL_A \
  --packet PRIVATE_INITIAL_B PIN_INITIAL_B \
  --branch-batch 1 PRIVATE_SHARED_BATCH PIN_SHARED \
  --branch-batch 1 PRIVATE_ALTERNATIVE_A PIN_A \
  --branch-batch 2 PRIVATE_SHARED_BATCH PIN_SHARED \
  --branch-batch 2 PRIVATE_ALTERNATIVE_B PIN_B \
  --max-comparison-input-bytes 8388608 \
  --confirm-local-gap-chain-comparison
```

Replace every path and pin placeholder with the independently
retained private input. Choose the aggregate byte budget according
to the actual retained inputs; the maximum is 64 MiB. Shared
stages and the original packet population are counted once
in the distinct input budget. The receipt separately reports
logical branch input bytes, counting each branch's memberships,
and the difference. These values are retained file byte counts,
not deduplicated source content, provider tokens, or execution cost.
Every branch independently obeys the existing chain packet and
input bounds. The comparison never bypasses the eight-packet
limit by merging branches.

Every branch is structurally verified from the same original
packet population. The exact initial gap roster digest, original
query identity, initial coverage, target and budget contract,
and original missing-scope population must match. A valid but
differently scoped branch is rejected. Two identical ordered stage
sequences are not distinct alternatives. A prefix of another
branch is accepted as an explicit alternative observation; it
does not establish chronology or reviewer independence.

The receipt distinguishes:

| Field family | Meaning |
| --- | --- |
| Common stage prefix | Identical initial ordered batch receipt identities |
| Shared stage identity | Exact retained stage digest, regardless of its position |
| Scope membership | Which branch fulfilled each originally missing population/query scope |
| Packet identity membership | Which branch contains each exact newly supplied packet digest |
| Pair partitions | Shared, left-only, right-only and union counts for exact sets |
| Final ordered packet population | Exact equality of cumulative packet digest sequences |
| Final coverage and remaining roster | Equality of their independent canonical report digests |

A measurement scope is identified by the original population and
the original query ordinals, not by a stage-local request ordinal.
The scope membership table includes scopes that no branch
fulfilled. All originally missing scopes partition exactly into
fulfilled by no branch, by every branch, or by some but not all.
Population-level summaries retain the same denominator. Pairwise
remaining-scope partitions are computed separately from fulfilled
scope partitions.

Equal counts do not imply equal scope sets, equal scope sets
do not establish equal packet content, and equal final ordered
packet populations do not imply identical intermediate batch
lineage. Even where all branches collectively fulfill all requested
scopes, that is not evidence that one branch supplied all
measurements, or that a new combined packet population is valid.
No unobserved joint observation is inferred from separate branches.

Use preview, export or verify with the normal private output
and independently recorded expected receipt digest. Output paths
must be disjoint from all retained input directories and files.
An exact shared directory can occur more than once in the declared
branch membership, but distinct stage directories cannot overlap.
The receipt prints only its digest unless explicitly requested via
`--show-private-json`. All metadata and its scope identifiers remain
private.

This operation compares structurally verified observations. It
does not establish source truth, reviewer agreement, preferred
branch, completion chronology, disclosure permission, or deployment
authority. No source, original query, external provider, or
retained operation is executed by comparison.


#### Create a static private alternative-chain report

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-report`
to create a human-readable report of an exact retained alternative
comparison without loading the complete JSON into a browser script
or external service. Supply the same complete branch and original
packet bindings and input byte budget as the comparison command.
Also supply the independently retained
`--retained-chain-comparison PATH`,
`--chain-comparison-sha256 SHA256`, an explicit
`--max-report-package-bytes`, and fresh
`--confirm-local-gap-chain-comparison-report`.

The export independently reproduces all declared branches and the
comparison, checks the retained comparison's exact canonical bytes
and independent digest, and only then renders the private report.
The original retained comparison is rechecked before returning.
Output paths must be disjoint from all retained input directories,
packet files and the comparison receipt.

The private output directory contains exactly:

- `private-gap-chain-comparison.html`: a static read-only report
  with original target and coverage denominators, branch summaries,
  pairwise set partitions, lineage identities and exact scope,
  packet and stage membership tables.
- `private-gap-chain-comparison-report-receipt.json`: the exact
  HTML byte digest, comparison lineage, fixed file manifest,
  and explicit nonauthorization and verification boundaries.

Preview prints the independently recordable report receipt digest.
Export and verify require an exact `--expected-sha256` and separate
private output directory. Both the HTML and receipt are bounded;
a too-small package budget is refused instead of truncating the
report or silently removing scopes.

The HTML has no script, external resource, form, input control,
provider request or active operation. All displayed values are
escaped as text. It uses a restrictive content security policy.
Opening the file immediately displays private structural metadata;
there is no browser-side authorization or integrity check. Treat it
as a private retained artifact, not a public handoff. Reproduce
the package through the local verify command before relying on
its exact bytes. Static rendering by itself does not independently
replay source inputs; the export/verify path does reproduce the
retained structural comparison, while authoritative source replay
remains a separate requirement. Do not infer joint observations,
reviewer agreement, chronology, completion of an individual
branch, or authority to merge or execute from the report.


#### Retain exactly one explicitly selected alternative chain

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select`
to create a separate private package containing the exact compact
packets and final unresolved gaps of one explicitly selected
alternative. This operation does not choose, rank, approve or
execute an alternative. It does not merge or reconcile observations
across branches to create a new combined packet population.

Supply the complete original packet and alternative branch bindings,
the comparison input byte budget, and the independently retained
comparison path and digest, exactly as for static report creation.
In addition supply:

- `--selected-branch-ordinal`, the explicit branch number from the
  exact retained comparison;
- `--selected-chain-verification-sha256`, the independently
  retained exact verification digest for that branch;
- `--max-selected-chain-package-bytes`, a positive upper bound
  on the complete private output package;
- fresh `--confirm-local-gap-chain-selection`.

For example, after explicitly reviewing the independently retained
comparison and recording the exact selected chain verification digest:

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select \
  preview \
  --packet PRIVATE_INITIAL_A PIN_INITIAL_A \
  --packet PRIVATE_INITIAL_B PIN_INITIAL_B \
  --branch-batch 1 PRIVATE_ALTERNATIVE_A PIN_A \
  --branch-batch 2 PRIVATE_ALTERNATIVE_B PIN_B \
  --max-comparison-input-bytes 8388608 \
  --retained-chain-comparison PRIVATE_COMPARISON_JSON \
  --chain-comparison-sha256 PIN_COMPARISON \
  --selected-branch-ordinal 2 \
  --selected-chain-verification-sha256 PIN_SELECTED_CHAIN \
  --max-selected-chain-package-bytes 8388608 \
  --confirm-local-gap-chain-selection
```

All path and pin placeholders must be replaced with actual independent
bindings. The two example budgets are illustrative; choose explicit
bounds sufficient for the actual retained inputs and output.

The original comparison is independently replayed in full, including
every unselected branch. The selected branch is separately reproduced
against the exact original ordered packet population and its independent
chain verification digest. Both the selected ordinal and digest must
match; an ordinal alone cannot select a different branch after the
comparison order changes. The final coverage and remaining roster are
independently reconstructed and compared byte-for-byte against the
selected chain's final retained stage.

The resulting private directory contains:

| File | Meaning |
| --- | --- |
| private-selected-chain-packet-NNN.json | Exact unchanged compact packet bytes in selected final cumulative order |
| private-selected-chain-coverage.json | Exact selected final compact coverage report |
| private-selected-chain-remaining-gaps.json | Exact selected final unresolved target roster |
| private-selected-chain-receipt.json | Independent package digest, full comparison and selected chain identity, packet lineage and fixed file manifest |

The original packet population is always retained as an exact prefix.
Each additional packet has the selected stage ordinal and its
stage-local request ordinal in the receipt. An identical packet
identity occurring in an alternative branch is not an extra selected
packet. The receipt separately reports how many distinct new packet
identities occur only in unselected alternatives, without including
their bytes in the selected package. The eight-packet bound remains
unchanged.

The selected target denominator partitions exactly into initially
missing scopes, scopes fulfilled by the selected chain and still
missing scopes. Collective coverage in the original comparison does
not change that selected branch's remaining-gap count. A selected
branch may be incomplete or have exhausted its packet capacity.
Neither condition is adjusted or hidden by selection.

Preview prints the independently recordable selected-package digest.
Export and verify require an exact `--expected-sha256` and separate
private output directory. Original packet paths, batch roots and
retained comparison bytes are protected and rechecked after package
projection. The original comparison and all branches remain unchanged.
The output is private and fixed-file custody does not promise atomic
multi-file writes. Any interrupted output must be independently
verified before use.

The unchanged selected packet files may be used as explicit inputs to
existing compact coverage and gap operators if separately authorized,
with their independently retained packet digests. The selection receipt
does not authorize such use, choose a further request, transfer data to
an AI provider, or establish that a source fact is true. Original full
query and authoritative original-source replay remain separate.


#### Verify the selected package without the original alternative directories

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select-verify`
with `--retained-selected-chain PATH`, the independent
`--selected-chain-package-sha256 SHA256` and fresh
`--confirm-local-selected-gap-chain-verification`. This is a
downstream structural integrity check, not a substitute for the
full comparison and selection replay.

The verifier first authenticates the exact canonical receipt and
derives fixed filenames from its bounded selected packet count.
It checks private regular-file custody, the original output byte
budget, exact directory roster, file manifest, exact packet
digests and canonical compact-packet structure. The original
ordered packet prefix, target contract, initial coverage and
original gap roster are independently reproduced from the supplied
packet bytes.

Each selected-stage group is then reconstructed from its retained
stage-local request ordinals. The verifier derives the exact
requested population and query scope from the current roster,
checks that packet against the original request budget and
reconciles the next coverage report and remaining roster. Stage
ordinals must be contiguous, selected request ordinals must be
increasing within each stage, and original packets cannot be
assigned invented stage lineage. The final coverage and remaining
roster must match both their independent digests and their exact
retained file bytes. The target's initial, fulfilled and remaining
scope counts and aggregate measurement deltas must reproduce.

The original comparison, original batch directories and unselected
alternatives are not opened. Their identities, chain verification
digest and count of excluded alternative-only packet identities
are explicitly preserved as *assertions* from the independently
pinned selection receipt, not as newly verified facts. A
fabricated but internally consistent independently pinned receipt
does not authenticate the original selector or establish
authoritative source truth. The original comparison and full-query
and source-replay checks remain separate.

Preview prints a new independently recordable standalone
verification digest. Export and verify require an exact
`--expected-sha256` and a disjoint private output file. All
package bytes and exact directory membership are rechecked before
returning. Explicit `--show-private-json` reveals the verification
receipt. It supplies no additional retrieval or execution
authorization, and no provider is contacted.


#### Continue a selected chain from its exact remaining gap roster

After explicitly selecting a chain and independently verifying its
retained package, the operator may decide to fulfill further requests
from that chain's exact remaining gap roster. Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue`.
This command does not select requests automatically, change the target
or merge alternatives. It performs another local full-query replay and
retains a new, separately pinned continuation package.

Supply the selected package directory and its independent receipt
digest, its separately retained standalone verification receipt path
and independent verification digest, the original independently
verified table package, original query specification and independently
retained full query. Supply strictly increasing repeated
`--request-ordinal` values from the *selected package's current
remaining roster*, not from the original comparison or an earlier stage.
Also supply explicit inner-batch and complete-continuation byte budgets
and all fresh local confirmations.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue \
  preview \
  --retained-selected-chain PRIVATE_SELECTED_CHAIN \
  --selected-chain-package-sha256 PIN_SELECTED_PACKAGE \
  --retained-selected-chain-verification PRIVATE_SELECTED_VERIFICATION \
  --selected-chain-verification-sha256 PIN_SELECTED_VERIFICATION \
  --retained-selection-membership-tables PRIVATE_TABLE_PACKAGE \
  --selection-membership-tables-sha256 PIN_TABLE_PACKAGE \
  --verification-sha256 PIN_TABLE_VERIFICATION \
  --query-specification PRIVATE_QUERY_SPEC \
  --query-specification-sha256 PIN_QUERY_SPEC \
  --retained-query-result PRIVATE_FULL_QUERY \
  --query-sha256 PIN_FULL_QUERY \
  --request-ordinal 1 \
  --max-gap-batch-package-bytes 8388608 \
  --max-continuation-package-bytes 9437184 \
  --confirm-local-membership-table-verification \
  --confirm-local-membership-query \
  --confirm-local-selected-gap-chain-verification \
  --confirm-local-selected-gap-chain-continuation
```

All paths and independent pins are placeholders. The byte budgets
are illustrative; choose explicit bounds for the actual output.
The original comparison and other alternative directories are not
opened, nor does their receipt identity authorize another action.

The selected package's exact files, packet order, initial and final
coverage, remaining gap roster, reconstructed stage scopes and
standalone verification receipt must reproduce first. Invalid
current request ordinals and exhausted packet capacity are refused
before the original table/query replay. The full query must bind
the same independently pinned original query. The existing batch
operator reexecutes every prior compact packet projection against
that query, including every packet from the selected chain. It
creates only the explicitly selected current request projections,
using their original population/query scopes and per-packet budgets.

The continuation retains the standard batch files (unchanged
bytes and filenames) plus
`private-selected-chain-continuation-receipt.json`. This wrapper
binds the selected package, standalone selected-package verification,
exact selected prior packet prefix, new packet identities, exact
current gap roster and the standard inner batch receipt and
standalone verification digest. The wrapper's file manifest
covers the complete standard batch file population, including its
original batch receipt. The complete continuation has its own
independent byte budget. The wrapper is an additional file, so
the complete directory is not itself a standard batch directory.

The original target missing-scope denominator partitions into
scopes fulfilled before continuation, newly fulfilled scopes and
still missing scopes. No alternative-only packet can be inserted
because it has similar scope; independently generated packets
are limited to exactly the selected current requests. The eight-
packet bound applies to the selected prior plus new packets. The
receipt distinguishes explicit target completion from packet
capacity exhaustion with remaining gaps.

Use preview, export and verify with the normal independently pinned
expected receipt digest and separate private output directory.
Selected package inputs, the separate verification receipt and
retained full query bytes are rechecked after projection. Original
inputs are never overwritten. The standard batch's full-query
replay assertion is not authoritative original-source verification.
No provider is contacted, no external distribution or execution
permission is supplied, and remaining gaps are never automatically
fulfilled.

#### Independently verify selected-chain continuation custody

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-verify`
with both retained package directories, independent selected
package and selected-package verification digests, the independent
continuation digest and fresh explicit local confirmation.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-verify \
  preview \
  --retained-selected-chain PRIVATE_SELECTED_CHAIN \
  --selected-chain-package-sha256 PIN_SELECTED_PACKAGE \
  --selected-chain-verification-sha256 PIN_SELECTED_VERIFICATION \
  --retained-selected-chain-continuation PRIVATE_CONTINUATION \
  --selected-chain-continuation-sha256 PIN_CONTINUATION \
  --confirm-local-selected-gap-chain-continuation-verification
```

The verifier reconstructs the selected package's exact packet
population and final roster, authenticates the original continuation
receipt, and derives the fixed file roster from the independently
pinned standard batch receipt. It independently verifies the
standard inner batch against the selected packet population, then
reproduces the complete continuation wrapper and every expected file
byte. It checks both the inner and complete package budgets and
the original target/remaining-scope partition. Private file and
directory custody is rechecked before a receipt is returned.

The original table package, full query, original comparison and
other alternatives are not opened by this downstream verification.
The original full-query replay claim is explicitly retained as an
assertion rather than independently reproduced. Integrity and
structural reconciliation do not authenticate the original operator,
prove source truth, or grant permission.

Export and verify retain a separate standalone verification receipt
with its independently recorded expected digest and a disjoint
private destination. The optional explicit private JSON display
reveals the receipt; the default output is only its digest.


#### Export an exact standard batch from a selected continuation

The complete selected-chain continuation directory contains an
additional wrapper receipt. Existing standard batch verification
requires an exact standard directory roster and therefore refuses
that complete directory. Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-batch-export`
to create a separate standard batch directory without manually
copying or discarding files.

Supply the selected package and independent selected verification
digest, continuation package and independent continuation digest,
separately retained continuation verification receipt and independent
verification digest, an explicit output byte budget and fresh
confirmation.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-batch-export \
  preview \
  --retained-selected-chain PRIVATE_SELECTED_CHAIN \
  --selected-chain-package-sha256 PIN_SELECTED_PACKAGE \
  --selected-chain-verification-sha256 PIN_SELECTED_VERIFICATION \
  --retained-selected-chain-continuation PRIVATE_CONTINUATION \
  --selected-chain-continuation-sha256 PIN_CONTINUATION \
  --retained-continuation-verification PRIVATE_CONTINUATION_VERIFICATION \
  --continuation-verification-sha256 PIN_CONTINUATION_VERIFICATION \
  --max-standard-batch-output-bytes 8388608 \
  --confirm-local-selected-gap-chain-standard-batch-export
```

The example paths, pins and budget must be replaced with actual
independent bindings and a suitable bound. Preview emits the
independently recordable bridge receipt digest. Export and verify
require that digest as `--expected-sha256` and an explicitly
separate private output directory. With explicit private JSON
display, the bridge receipt gives the original standard batch
digest, exact manifest, prior and updated packet identities,
and output byte count. It is not written inside the standard batch
directory, because doing so would invalidate the standard roster.

The selected and continuation packages and their structural
verification are independently reproduced before export. The
fixed standard batch files and their original receipt are retained
byte-for-byte, without the continuation wrapper. The output must
fit both the original standard batch budget and the explicit bridge
budget. The original standard batch digest is unchanged. The
existing standalone standard batch reader can verify that output
against the exact ordered selected-chain prior packet files and
their independently recorded digests. Both source packages and
the separately retained continuation verification receipt remain
unchanged and are rechecked.

This is an interoperability and custody operation only. It does
not perform another full query replay, generate additional packets,
select more requests, combine alternative branches, or grant
authority to use the standard batch. The original full-query
replay remains a retained assertion at this downstream boundary.


#### Retain a cumulative checkpoint from an explicitly selected chain

The selected chain contains its complete independently verified compact
packet population and current remaining gap roster. After generating and
retaining additional standard batches, an operator may create one compact
checkpoint with all exact packet bytes, original and selected boundaries,
and final coverage and unresolved gaps. Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint`.

Supply the independently pinned selected package and its separately
retained standalone verification receipt. Supply one or more additional
standard batch directories in their exact intended order, with a separate
independent receipt digest for each. These directories may be generated
by the existing standard batch fulfillment operator, including standard
batch exports from a selected-chain continuation. Do not supply a
continuation wrapper directory directly, because its extra file is not
part of the standard batch roster.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint \
  preview \
  --retained-selected-chain PRIVATE_SELECTED_CHAIN \
  --selected-chain-package-sha256 PIN_SELECTED_PACKAGE \
  --selected-chain-verification-sha256 PIN_SELECTED_VERIFICATION \
  --retained-selected-chain-verification PRIVATE_SELECTED_VERIFICATION \
  --batch PRIVATE_ADDITIONAL_BATCH_1 PIN_ADDITIONAL_BATCH_1 \
  --batch PRIVATE_ADDITIONAL_BATCH_2 PIN_ADDITIONAL_BATCH_2 \
  --max-checkpoint-input-bytes 33554432 \
  --max-checkpoint-output-bytes 16777216 \
  --confirm-local-gap-checkpoint
```

All paths and independent pins are placeholders, and the example budgets
must be replaced with suitable explicit bounds for the actual inputs
and output. The checkpoint input budget counts the exact selected package
bytes and all exact additional standard batch bytes; the separate selected
verification receipt is bounded independently by its existing receipt
limit. The output budget bounds the new fixed checkpoint package. No
packet is discarded to satisfy either budget or the eight-packet cap.
A checkpoint requires at least one additional stage; the original
selected package remains sufficient when there are no additional stages.

The first additional standard batch must consume precisely the selected
package's final remaining roster and complete ordered packet population.
Each later standard batch must consume precisely the preceding remaining
roster and cumulative ordered packet population. The original target
populations, query ordinals, measurement mode and request limits may not
change. Additional batches must have distinct identities and cannot
reuse an asserted original selected-stage digest.

The package contains the following fixed private files:

| File | Meaning |
| --- | --- |
| private-gap-checkpoint-packet-NNN.json | Exact unchanged compact packet bytes, in original, selected, and appended order |
| private-gap-checkpoint-coverage.json | Exact final compact coverage |
| private-gap-checkpoint-remaining-gaps.json | Exact final unresolved target roster |
| private-gap-checkpoint-receipt.json | Independent checkpoint digest, original and selected boundaries, appended stage identities, packet lineage, and fixed manifest |

Original and selected packet bytes remain an exact prefix. Appended
packet stage ordinals are cumulative across the original selected and
additional stages; request ordinals are always local to a stage's
input roster. The receipt separately reports scopes fulfilled by the
selected chain, scopes fulfilled by the appended batches, and final
remaining scopes. Final target completion and packet capacity
exhaustion with unresolved scopes remain distinct. The entire original
query scope is not necessarily complete even if the explicit target
has no remaining gaps.

Preview returns the independently recordable checkpoint digest.
Export and verify require that exact `--expected-sha256` and an
explicitly separate private output directory. Original inputs remain
unchanged and are rechecked after projection. Use the fixed existing
package writer; an interrupted multi-file write must be independently
verified before use. The checkpoint is neither a new branch selection
nor permission to retrieve, transmit or execute anything.

#### Independently verify a compact cumulative checkpoint

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-verify`
with the retained checkpoint directory and independent checkpoint
digest, without supplying the original selected or additional
standard batch directories.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-verify \
  preview \
  --retained-gap-checkpoint PRIVATE_CHECKPOINT \
  --gap-checkpoint-sha256 PIN_CHECKPOINT \
  --confirm-local-gap-checkpoint-verification
```

This downstream operator independently checks the exact private
directory roster, canonical receipt, packet bytes and manifest,
ordered original and selected packet prefixes, and every stage-local
request's exact population, query scope and budget. It reconstructs
the original, selected, and final compact coverage and gap rosters,
including the exact selected boundary. The original missing target
scope partition and both aggregate measurement deltas must reproduce.
The final coverage and remaining roster must match their retained
bytes. Actual checkpoint file byte counts are measured; asserted
original input package byte counts are only bounded and reconciled.

The original selected package and verification receipt, original
comparison and all original batch directories are not reopened.
Their identities, historical input byte counts, and original
full-query replay claims remain assertions from the independently
pinned checkpoint, not freshly verified facts. The standalone
verification receipt names that limitation explicitly. A consistent
fabricated checkpoint with a newly supplied digest does not
authenticate source truth or the original operator.

Preview emits a separate independent standalone verification digest.
Export and verify require that digest and a disjoint private output
file. The optional explicit private JSON display reveals the
verification receipt, including reconstructed stage scopes. Exact
private file and directory custody is rechecked before returning.

The checkpoint packet files, their independent digests, and exact
final coverage and remaining roster can serve as explicit inputs to
existing compact coverage, gap planning and standard batch operators
if separately authorized. New packet generation still requires the
existing original retained full-query replay and explicit current
request selection. No provider is contacted by checkpoint retention
or verification.


#### Replay every checkpoint packet against the original full query

The standalone checkpoint verifier establishes structural consistency
but does not prove that the compact measurements reproduce from the
original full query. Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-full-query-replay`
as a separate, stronger local check. Supply the checkpoint, separately
retained structural verification receipt, independently pinned original
table package and query specification, and independently retained
full-query result.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-full-query-replay \
  preview \
  --retained-gap-checkpoint PRIVATE_CHECKPOINT \
  --gap-checkpoint-sha256 PIN_CHECKPOINT \
  --retained-checkpoint-verification PRIVATE_CHECKPOINT_VERIFICATION \
  --checkpoint-verification-sha256 PIN_CHECKPOINT_VERIFICATION \
  --retained-selection-membership-tables PRIVATE_TABLE_PACKAGE \
  --selection-membership-tables-sha256 PIN_TABLE_PACKAGE \
  --verification-sha256 PIN_TABLE_VERIFICATION \
  --query-specification PRIVATE_QUERY_SPEC \
  --query-specification-sha256 PIN_QUERY_SPEC \
  --retained-query-result PRIVATE_FULL_QUERY \
  --query-sha256 PIN_FULL_QUERY \
  --confirm-local-membership-table-verification \
  --confirm-local-membership-query \
  --confirm-local-gap-checkpoint-full-query-replay
```

All path and pin placeholders must be replaced with actual independent
bindings. The checkpoint must first reproduce its standalone structural
verification receipt. The original table package and original query
specification then reproduce the exact independently pinned full query.
The checkpoint's original full-query identity must match. Every
checkpoint packet, including the original prefix, selected additions
and appended additions, is reprojected from that full query at its
exact original population scope, query ordinals and packet byte budget.
The reproduced canonical packet bytes must match each retained file
byte-for-byte.

The operator reconstructs original, selected and final coverage and gap
rosters from the replayed packets, checks their exact digests and
missing-scope denominators, and requires the final reports to match
the retained files. The receipt contains exact packet identities,
scope and budget metadata, the three independently reconstructed
boundary states, and reconstructed stage scopes. It does not duplicate
the original full query or packet contents. Preview returns only its
digest unless the operator explicitly requests private JSON display.

The pure projection API accepts a supplied full-query value. It does
not claim to have opened or replayed a table package. The filesystem
entry point separately establishes the table and query specification
replay and records that additional claim in the receipt. Export and
verify require the independently recorded filesystem preview digest
and a disjoint private destination. Checkpoint bytes, structural
verification and retained full query are rechecked after projection.

This is a measurement-reproduction check against the retained original
table package, not authoritative original-source replay. Original
comparison and historical batch identities remain assertions; the
operation does not recreate those historical packages or authenticate
their creators or timestamps. No new gaps are fulfilled, and no
provider is contacted. Source truth and access, disclosure or
execution authority remain independently required.


#### Inspect bounded target evidence from a verified checkpoint

Use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence`
to obtain a compact machine-readable page of the original explicit
target's actual observed numeric measurements, including all
supplying packet identities, and explicit unavailable observations.
The page is not a new query or an interpretation of the evidence.
The full verified checkpoint remains the underlying evidence artifact.

Supply the independently pinned checkpoint and separately retained
standalone structural verification receipt, explicit availability
filter (`all`, `supplied` or `unavailable`), zero-based filtered
offset, bounded page row limit, explicit byte budget and fresh
confirmation.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence \
  preview \
  --retained-gap-checkpoint PRIVATE_CHECKPOINT \
  --gap-checkpoint-sha256 PIN_CHECKPOINT \
  --retained-checkpoint-verification PRIVATE_CHECKPOINT_VERIFICATION \
  --checkpoint-verification-sha256 PIN_CHECKPOINT_VERIFICATION \
  --availability all \
  --offset 0 \
  --limit 10 \
  --max-page-bytes 65536 \
  --confirm-local-gap-checkpoint-target-evidence-page \
  --show-private-json
```

All path and pin placeholders must be replaced with actual independent
bindings. The row limit may be 1 through 100 and the byte limit must
be 1 through 524288. The explicit byte limit applies to the complete
canonical JSON page, including its metadata and receipt digest.
If it does not fit, the operator refuses the page rather than
dropping rows or silently adjusting the requested bounds.

The independently pinned checkpoint and structural verification are
reproduced before projecting evidence. The exact final coverage and
remaining gap roster are reconciled against actual compact packets.
The page preserves the original target population order and
original query ordinal order. Each row has a stable one-based
target scope ordinal independent of page filtering. Filtered offsets
are zero-based; follow the returned `next_offset` with the same
availability filter until it is null. A terminal empty page is valid.
Every page reports the complete target denominator and separate
supplied and unavailable totals, plus its filtered row denominator,
returned count and remaining filtered count. Only the requested
page's numeric values and supplier metadata are materialized.

For counts, the numeric observation contains matched and unmatched
distinct retained bytes and corresponding original membership-group
counts. For pairs it contains shared, left-only, right-only, either
and neither matched distinct byte counts, plus exact equality of
the matched retained byte sets. For joint mode the observation
contains the disjoint membership groups of the requested original
query scope and the corresponding at-least-one, none and every
matched byte counts. A joint observation is projected only from
an actual packet that jointly supplies the complete requested
scope. All supplying packets must agree on the exact observation.
Pairwise counts or individual marginals are never combined to
invent a missing joint measurement.

Every unavailable observation has a null measurement, zero supplying
packets, and the exact current remaining request ordinal. Distinguish
population not supplied, query not supplied for a population, and
queries not jointly supplied. An actual observed numeric zero is
distinct from an unavailable measurement. A request ordinal is
descriptive metadata only, not an instruction to dispatch it.

Each actual supplying packet is identified by its independent
compact packet digest, retained ordinal, original/selected/appended
origin and stage-local request lineage. The first supplier is first
in retained packet order, not verified historical chronology.
The page includes coordinate-space and retained-byte denominators,
but these populations may overlap. Do not sum counts across
populations or treat repeated suppliers as distinct source evidence.

The page includes no original source text, predicate definitions,
local filesystem paths, or AI-generated conclusions. It contains
private structural identifiers and observations, which may themselves
be sensitive. Do not disclose it externally without separate
authorization. An external AI or human reviewer may interpret
authorized evidence using the original query definitions and source
context separately; OWG does not infer a review conclusion.

Preview prints only the digest unless private JSON display is
explicitly requested. Export and verify require the independently
recorded exact expected page digest and a disjoint private output
file. The checkpoint and structural verification receipt are
rechecked after projection. This operation does not independently
replay the original full query or authoritative source evidence;
use the separate replay workflows for stronger checks. No request
is executed and no provider is contacted.


#### Retain an exact multi-page target evidence bundle

The single-page command remains unchanged. To avoid repeatedly
reproducing a large checkpoint for each adjacent page, use
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle`.
The operator verifies the checkpoint once, builds one reconciled
target availability index, and produces only the explicitly
requested contiguous filtered row range. It preserves the exact
existing page format and every independent page digest.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle \
  preview \
  --retained-gap-checkpoint PRIVATE_CHECKPOINT \
  --gap-checkpoint-sha256 PIN_CHECKPOINT \
  --retained-checkpoint-verification PRIVATE_CHECKPOINT_VERIFICATION \
  --checkpoint-verification-sha256 PIN_CHECKPOINT_VERIFICATION \
  --availability all \
  --offset 0 \
  --row-count 20 \
  --page-size 5 \
  --max-page-bytes 65536 \
  --max-bundle-bytes 1048576 \
  --confirm-local-gap-checkpoint-target-evidence-bundle \
  --show-private-json
```

All path and pin placeholders must be replaced with actual independent
bindings. The row count is exact, not a maximum; choose it using the
single-page filtered denominator. An offset and row count that exceed
the filtered denominator are refused, not clipped. A zero-row bundle
is allowed only at the terminal filtered offset and retains one
empty page. Each nonempty page contains at most the explicit page size
(1–100 rows); no more than 32 pages are permitted. Every page must
fit its explicit byte budget and the complete fixed package must fit
its explicit aggregate budget. No scope or value is silently omitted
to fit a budget.

The receipt gives the complete target, filtered denominator, exact
requested and returned row count, omitted rows before and after the
range, rows excluded by the availability filter, and next filtered
offset. It distinguishes complete filtered target inclusion from
complete *unfiltered* target inclusion. A full supplied-only page
sequence does not show all unavailable scopes. Original stable target
scope ordinals remain unchanged across filters and page ranges.

By default, the bundle contains only exact target evidence pages and
a fixed manifest receipt. If the operator explicitly supplies
`--include-predicate-catalog`, it additionally contains a structural
catalog for **all original target query ordinals**, even those not
appearing on the chosen page range. This catalog is useful when an
authorized external reviewer needs to understand numeric query
ordinals. Each supplied definition is copied exactly from the actual
retained packets and includes the required/excluded selection snapshot
ordinals and closed selection-count range. Every supplier is
identified; definitions absent from the retained packets remain
null. Neither the catalog nor the evidence pages contain source
text, private reasons, raw coordinates, or local paths.

The optional catalog's structural selection identifiers and
constraints, like the page's numeric measurements, may themselves
be sensitive. Its explicit inclusion is not authorization for
external disclosure. Do not send the package to an external AI
unless company-controlled policy and separate authorization permit
it. OWG does not contact a provider or generate an interpretation.

The fixed private directory contains:

| File | Meaning |
| --- | --- |
| private-target-evidence-page-NNN.json | Exact existing evidence page bytes and page digest |
| private-target-evidence-predicates.json | Optional explicitly requested target structural predicate catalog |
| private-target-evidence-bundle-receipt.json | Independent receipt digest, exact fixed manifest, range and source identities |

Preview prints only the digest unless private JSON output is
explicitly requested. Export and verify require the exact preview
digest as `--expected-sha256` and a separate private output
directory. Verify reproduces the package from the original checkpoint
and retained structural verification, and checks every output byte.
The original inputs are rechecked after projection. The multi-file
writer does not promise atomic writes; independently verify the
directory if a write is interrupted.

#### Offline integrity check of a retained target evidence bundle

A downstream reviewer may have an authorized copy of the bundle
and its independently recorded digest but not the original private
checkpoint. Use the separate
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle-integrity`
command for local structural checks.

```sh
python -m evals.advisory_investigation \
  manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle-integrity \
  preview \
  --retained-target-evidence-bundle PRIVATE_BUNDLE \
  --target-evidence-bundle-sha256 PIN_BUNDLE \
  --confirm-local-gap-checkpoint-evidence-bundle-integrity
```

It authenticates the exact independently pinned receipt, derives fixed
filenames from bounded page count and explicit catalog inclusion,
checks private file custody, manifests, independent page and catalog
digests, canonical JSON, exact range continuity, feasible stable
target ordinals, complete and omitted denominators, and consistency
of packet references across all rows. It checks numeric count, pair
and joint membership denominator arithmetic, the distinction between
observed zero and missing null, and exact structural catalog shape.
When a catalog is included, each asserted measurement supplier must
also be a supplier of the corresponding predicate definition.

The original checkpoint, supplying packets, full query, and source
evidence are not available to this downstream operation. Therefore
the underlying numeric observations, source identities and packet
lineage are assertions from the independently pinned bundle, not
independently verified facts. Even an internally consistent
fabrication could be resealed under a different digest. Use the
original checkpoint-backed bundle verify and full-query replay for
stronger verification. No permission, source truth, creator identity
or freshness follows from an integrity receipt.

Preview returns the independent integrity receipt digest. Export
and verify retain or check a separate private receipt with that
expected digest. The entire fixed directory roster and exact input
bytes are rechecked before returning. No additional queries or
external requests are executed.


#### Short fixed aliases for the local gap workflow

For operator convenience, the advisory dispatcher also accepts these
fixed short names. The long commands documented above remain available;
the aliases load exactly the same fixed modules and forward the
supplied arguments unchanged. They do not add confirmations, select an
operation, open paths, or transmit data. A bare alias shows the
downstream command's help.

| Short alias | Operation |
| --- | --- |
| gap-chain-compare | Independently replay and compare alternatives |
| gap-chain-report | Retain an offline comparison report |
| gap-chain-select | Retain an explicitly selected alternative |
| gap-chain-select-verify | Independently verify selected compact packets |
| gap-chain-continue | Explicit full-query-backed continuation |
| gap-chain-continue-verify | Verify retained continuation structure |
| gap-chain-batch-export | Export unchanged standard batch files |
| gap-checkpoint | Retain selected and appended cumulative state |
| gap-checkpoint-verify | Verify compact checkpoint structure |
| gap-checkpoint-replay | Replay every packet against the original full query |
| gap-checkpoint-evidence | Project a bounded target evidence page |
| gap-checkpoint-bundle | Retain an explicit multi-page evidence range |
| gap-checkpoint-bundle-integrity | Check exact retained bundle offline |

For example, inspect the short bundle command's existing operation
arguments without opening any private data:

```sh
python -m evals.advisory_investigation gap-checkpoint-bundle --help
python -m evals.advisory_investigation gap-checkpoint-bundle preview --help
```

All original required independent digests, explicit bounds, local
confirmations and private-output requirements remain unchanged. The
top-level `commands` and `--help` list the fixed aliases in addition
to the canonical command names. No alias is an instruction to perform
additional queries or execution.


#### Normalize verified evidence for a compact reviewer context

An authorized reviewer may need many measurements from one private
bundle. The normalized context command factors repeated population
denominators and packet provenance into explicit JSON tables rather than
repeating them in each measurement row. The original bundle is retained
separately as the evidence artifact. Use the fixed short name
`gap-checkpoint-context` (canonical command:
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context`).

```sh
python -m evals.advisory_investigation gap-checkpoint-context preview \
  --retained-target-evidence-bundle PRIVATE_BUNDLE \
  --target-evidence-bundle-sha256 PIN_BUNDLE \
  --retained-bundle-integrity PRIVATE_INTEGRITY_RECEIPT \
  --bundle-integrity-sha256 PIN_INTEGRITY \
  --max-context-package-bytes 1048576 \
  --confirm-local-gap-checkpoint-normalized-evidence-context \
  --show-private-json
```

Replace paths, independent digests and the aggregate byte limit with
the actual authorized bindings and budget. The bundle and separately
retained integrity receipt must reproduce exactly. This operation
does not open the original checkpoint, full query, or source evidence.

The output directory contains exactly:

| File | Meaning |
| --- | --- |
| private-normalized-evidence-context.json | One readable JSON context with explicit column schemas, target scope, omissions, source page identities and normalized measurement tables |
| private-normalized-evidence-context-receipt.json | Independent context digest, source bundle/integrity digests, exact manifest and descriptive byte accounting |

The context retains the availability filter and complete target
denominators. Every selected measurement row expands exactly to its
original canonical row. Population metadata is joined by
`population_id`; supplier metadata by `packet_ordinal`.
The original target scope ordinal, query ordinals, measurement mode,
availability status, numeric measurement, supplying packet order
and remaining request ordinal are preserved. The supplier count and
first supplier in retained order are derived from the exact list.

If and only if the original bundle included its optional predicate
catalog, the context includes those exact predicate rows and
catalog-level scope metadata. An omitted catalog remains null; a
missing definition or measurement is not a numeric zero. Repeated
supplier identities are not independent observations. Overlapping
population values must not be summed. Query scope is never enlarged,
and no joint observation is inferred from marginal measurements.

The normalizer verifies its own exact row round trip. It bounds row
count, dictionary sizes, individual measurement/definition bytes,
normalized and expanded bytes, and the complete output package.
Malformed metadata, unresolved references, unused dictionary entries,
noncanonical table encodings, conflicting denominators or packet
lineage are refused. The pure codec does not independently establish
the truth of numeric measurements; the operator reuses the full
bundle integrity check before normalizing them.

The receipt separately reports canonical original row-table bytes
versus normalized table bytes, and total original bundle bytes
versus the new context JSON bytes. A negative byte difference is
possible for small inputs. These are exact serialized byte counts,
not token counts, provider cost, latency, quality or evidence of
commercial benefit. Measure those separately against the same
authorized review task and external model.

Preview emits the independent receipt digest by default. Export
and verify require that exact `--expected-sha256` plus an explicitly
separate private output directory. Verify reproduces the normalized
context from the original verified bundle, and checks every output
byte. The original bundle and integrity receipt are rechecked
after projection. The multi-file write is not atomic; independently
verify the complete directory following an interruption.

The normalized file contains sensitive private structural identifiers
and observations despite removing repeated metadata. It grants no
permission to disclose data. It is not a prompt, execution policy,
business recommendation, deployment artifact or source-truth proof.
No provider is contacted. Use the original checkpoint-backed bundle
verification and full-query replay for stronger source correspondence.


#### Inspect a normalized context offline

A reviewer with an authorized copy of the exact two-file normalized
context directory and independently recorded receipt digest can run:

```sh
python -m evals.advisory_investigation gap-checkpoint-context-integrity preview \
  --retained-normalized-context PRIVATE_CONTEXT \
  --normalized-context-receipt-sha256 PIN_CONTEXT_RECEIPT \
  --confirm-local-gap-checkpoint-normalized-context-integrity
```

The canonical long name is
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-integrity`.
The original bundle and its integrity receipt need not be available
to this limited downstream check.

The inspector checks the fixed private file roster, independently
pinned canonical receipt, exact context digest and manifest, source
identity references, fixed interpretation text, target scope and
range omissions, and exact normalized table canonicality. It expands
all retained rows and applies the same population-denominator,
measurement arithmetic, shared-marginal and packet-reference checks
as the original offline bundle reader. If an optional predicate
catalog was included, its structural constraints and supplier
relationships must agree with the expanded measurement rows.
It independently recomputes expanded canonical row-table and
normalized-table byte counts, plus actual context and package bytes.

Both offline readers also check necessary consistency of the
**partial** disclosed packet lineage and unresolved request grouping.
Every asserted packet origin and stage/request ordinal must be
compatible with at least one valid checkpoint stage shape, including
an original prefix of at least two packets, a nonempty selected stage
population and a nonempty appended stage population. Stage-local
request ordinals must fit strictly increasing positions in the
original declared request bound, even where intervening packet
metadata is absent. The checker returns no fabricated completion.
Observed missing requests must group identical query scopes, respect
the explicit population capacity, and preserve canonical request
scope order and original population chunk order. Omitted rows can
still affect the actual request roster; this does not reconstruct
that roster.

The original bundle, original integrity receipt, original page
bytes and supplying packets are absent. Their identities, historical
bundle byte count and correspondence with expanded rows therefore
remain assertions. The offline result is not proof of the original
source, historical reviewer, freshness, permission or AI task
outcome. Use the original bundle-backed context verify to reproduce
the context against the original rows. Use checkpoint replay for
stronger evidence correspondence.

Preview returns only the independently recordable inspection receipt
digest unless private JSON output is explicitly requested. Export
and verify require this digest and a disjoint private output file.
The two input files and exact directory roster are rechecked before
returning. No provider or source system is contacted.


When every missing target scope is disclosed, both offline readers
additionally reconstruct the exact canonical request chunks and
ordinals, not just necessary grouping constraints. Completeness is
derived only by reconciling the observed missing row count to the
declared complete target's missing denominator. A partial range or
filter does not establish exact missing roster membership.

#### Resolve exact evidence references from an external review

An external reviewer can refer to an explicitly identified normalized
context, measurement target scope ordinal or target predicate ordinal,
and the SHA-256 of the exact canonical expanded row. This is a
reference to descriptive evidence, not proof of the reviewer's
interpretation. To resolve or check a bounded reference population
locally, use the fixed short name `gap-checkpoint-context-refs`
(canonical command:
`manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-references`).

```sh
python -m evals.advisory_investigation gap-checkpoint-context-refs preview \
  --retained-normalized-context PRIVATE_CONTEXT \
  --normalized-context-receipt-sha256 PIN_CONTEXT_RECEIPT \
  --retained-context-integrity PRIVATE_CONTEXT_INTEGRITY \
  --context-integrity-sha256 PIN_CONTEXT_INTEGRITY \
  --reference measurement 7 lookup \
  --reference predicate 2 PIN_EXACT_PREDICATE_ROW \
  --max-reference-result-bytes 65536 \
  --confirm-local-gap-checkpoint-context-references \
  --show-private-json
```

All paths, pins, row ordinals and byte bounds are examples and must
be replaced with actual independent bindings and explicit references.
The normalized context and separately retained offline integrity
receipt must reproduce exactly. The reference kind is
`measurement` (original target scope ordinal) or `predicate`
(original target query ordinal). The third argument is either the
literal `lookup` for an unpinned reference or an independently
recorded exact row SHA-256. A digest obtained by lookup is not
independent evidence unless retained and checked separately.

Up to 64 distinct references can be supplied in explicit order.
Reference ordinals must belong to the original target. The result
preserves the requested order and differentiates:

- A retained supplied row, with the exact canonical expanded row,
  byte count, row digest and all original supplying packet provenance.
- A retained unavailable row, with its exact status and null
  measurement/definition. Its row digest may be verified, but it does
  not supply an unavailable numeric observation.
- A measurement outside the context's retained range or filter, or
  a predicate catalog not disclosed. Such a lookup returns null
  evidence status and row data, never an unavailable observation.
  A supplied independent digest for an omitted row is refused.

A wrong independently supplied row digest refuses the entire
reference report; it is not counted as a matched reference. Repeated
references and out-of-target requests are refused. The complete
report must fit the explicit byte bound; no rows are silently removed.
The exact row digest covers the canonical expanded row, not the
original underlying packet or authoritative source evidence.

Preview prints only the report digest unless private JSON output is
explicitly requested. Export and verify require that exact independent
report digest and a disjoint private output file. The context and
retained integrity receipt are rechecked after projection.

OWG validates reference identities and retained data, not whether an
external model's claim follows from them. The original bundle,
checkpoint, source evidence and original provider are not reopened.
Interpretation and authorization remain separate. No reference
automatically triggers additional retrieval or an external action.


#### Precompute citation row digests for a reviewer

External models should not calculate or invent SHA-256 digests.
Use the private `gap-checkpoint-citations` command to retain bounded
pages of precomputed row identities for the exact normalized context.

```sh
python -m evals.advisory_investigation gap-checkpoint-citations preview \
  --retained-normalized-context PRIVATE_CONTEXT \
  --normalized-context-receipt-sha256 PIN_CONTEXT_RECEIPT \
  --retained-context-integrity PRIVATE_CONTEXT_INTEGRITY \
  --context-integrity-sha256 PIN_CONTEXT_INTEGRITY \
  --kind measurement --availability all --offset 0 --limit 50 \
  --max-index-bytes 65536 \
  --confirm-local-gap-checkpoint-context-citation-index \
  --show-private-json
```

All path, pin and bound placeholders must be replaced with actual
independent bindings. Use `measurement` or `predicate` and an
explicit `all`, `supplied` or `unavailable` filter. Offsets are
zero-based within the retained filtered index, not original target
ordinals. Follow `next_offset` until null. Each page contains at
most 100 entries with explicit columns: kind, original ordinal,
availability status, SHA-256 of exact canonical expanded row, and
its canonical byte count. The context receipt, context and integrity
identities bind the index to one exact disclosure. The original
target, retained, filtered, supplied, unavailable and omitted
denominators remain separate.

The index contains no measurement values, predicate definitions,
raw text or local source paths. An omitted predicate catalog is
not an unavailable predicate catalog. No digest is emitted for an
omitted row. A reviewer should copy a digest from an explicitly
authorized index and cite its exact context and original ordinal;
the local operator can verify that citation using
`gap-checkpoint-context-refs`. A resolved citation does not prove
that a semantic claim follows from the row.

Preview prints only its digest unless private JSON output is
requested. Export and verify require the exact preview digest and
a disjoint private output file. Context bytes and the separately
retained integrity receipt are rechecked after projection. This is
private metadata, not permission to transmit it to an external
model or proof of the asserted historical source evidence.

#### Compare exact incremental context disclosures

Use `gap-checkpoint-context-compare` to compare two independently
pinned normalized contexts. This is useful when an authorized
reviewer receives different ranges or filters of one checkpoint,
or later receives evidence from an asserted forward packet prefix.

```sh
python -m evals.advisory_investigation gap-checkpoint-context-compare preview \
  --left-context PRIVATE_LEFT_CONTEXT \
  --left-context-receipt-sha256 PIN_LEFT_RECEIPT \
  --left-context-integrity-sha256 PIN_LEFT_INTEGRITY \
  --left-retained-context-integrity PRIVATE_LEFT_INTEGRITY \
  --right-context PRIVATE_RIGHT_CONTEXT \
  --right-context-receipt-sha256 PIN_RIGHT_RECEIPT \
  --right-context-integrity-sha256 PIN_RIGHT_INTEGRITY \
  --right-retained-context-integrity PRIVATE_RIGHT_INTEGRITY \
  --relation same_checkpoint --kind measurement --filter all \
  --offset 0 --limit 50 --max-comparison-bytes 65536 \
  --confirm-local-gap-checkpoint-context-comparison \
  --show-private-json
```

Supply two disjoint private directories, their separately retained
integrity receipts, independently recorded digests and explicit
bounds. Choose exactly one relation:

- `same_checkpoint`: the original full query, exact target,
  checkpoint and structural verification digests, packet roster,
  coverage and remaining roster identities, and complete target
  denominators must agree. Any shared row must reproduce exactly.
- `appended_packet_prefix`: the original full query and exact
  target must agree, the checkpoint identities must differ, and
  the right asserted final packet roster must strictly extend the
  left exact ordered roster. Previously supplied observations and
  known population denominators cannot regress or change; any new
  suppliers for shared rows must belong to the appended suffix.
  Existing supplier lineage must remain identical. This relation
  is a check of retained assertions, not a reconstruction of actual
  checkpoint append history.

Both contexts must independently reproduce their offline integrity
receipts. All retained rows in both reference categories are checked
for compatibility before returning the requested page. Disjoint rows
must agree on shared population denominators, asserted packet
metadata and observed query marginals. The disclosed union must fit
the declared availability denominators. Partial packet lineage
must remain feasible across both disclosures. For the same
checkpoint, combined missing request grouping is also checked; if
every missing row is disclosed, its exact canonical request roster
must reproduce.

The comparison is over original target ordinals, not page-local
positions. States are:

| State | Meaning |
| --- | --- |
| common_exact | Same expanded row bytes on both sides |
| common_metadata_changed | Shared retained observation with changed supplier or availability/request metadata, not a changed previously supplied numeric observation |
| common_newly_supplied | A shared row explicitly unavailable on the left and supplied on the right |
| left_only_disclosed | Row retained only on the left; no conclusion about its right-side availability |
| right_only_disclosed | Row retained only on the right; no conclusion about its left-side availability |

The complete target, each retained denominator, union state counts
and number disclosed in neither context are reported separately.
A left-only row is not a deletion or revocation; a right-only row
is not necessarily newly observed. The output contains each
disclosed row's original ordinal, status and canonical digest, not
its measurement values. Use the exact source context and reference
resolver to inspect a row. The filter can be `all`, `common`,
`changed_common`, `left_only` or `right_only`. Follow filtered
`next_offset` until null; each page has at most 100 entries and
must fit its explicit byte budget.

Preview prints the digest unless private JSON is requested.
Export and verify require the exact preview digest and a disjoint
private output file. Both context directories and integrity
receipts are rechecked after comparison. Neither underlying
checkpoint, original bundle nor authoritative source is reopened.
No additional evidence retrieval, interpretation, ranking,
disclosure permission or provider action is performed.


#### Audit an external citation attachment to existing claims

An authorized reviewer can attach exact evidence references to a
previously retained, human-analysis claim roster. This is a separate
identity and availability audit: it does not create new claims,
alter the original analysis, or evaluate semantic support. Use
`gap-checkpoint-citation-audit` to validate the original returned
UTF-8 JSON bytes against the exact normalized context and private
claim roster.

```sh
python -m evals.advisory_investigation gap-checkpoint-citation-audit preview \
  --retained-normalized-context PRIVATE_CONTEXT \
  --normalized-context-receipt-sha256 PIN_CONTEXT_RECEIPT \
  --retained-context-integrity PRIVATE_CONTEXT_INTEGRITY \
  --context-integrity-sha256 PIN_CONTEXT_INTEGRITY \
  --retained-claim-roster PRIVATE_ROSTER \
  --claim-roster-sha256 PIN_ROSTER \
  --citation-attachment PRIVATE_RETURN \
  --citation-attachment-sha256 PIN_RAW_BYTES \
  --max-audit-bytes 65536 \
  --confirm-local-untrusted-context-citation-attachment \
  --show-private-json
```

The exact attachment format is:

```json
{
  "format": "owg.checkpoint-evidence-citation-attachment.v1",
  "claim_roster_sha256": "PIN_ROSTER",
  "normalized_context_sha256": "PIN_CONTEXT",
  "claims": [
    {
      "claim_reference": "R001",
      "private_claim_row_sha256": "PIN_CLAIM",
      "citations": [
        {
          "kind": "measurement",
          "ordinal": 7,
          "row_sha256": "PIN_ROW",
          "purpose": "supplied_measurement"
        }
      ]
    }
  ]
}
```

All pins are placeholders for actual independent lowercase SHA-256
digests. The normalized context digest is not the context receipt
digest. Obtain row identities from the precomputed citation index
rather than asking the reviewer to calculate or guess hashes. Bind
the exact original returned bytes independently, before parsing;
whitespace changes affect this raw digest.

Select a nonempty subsequence of existing claim occurrences in
original roster order, with at most 32 claims and eight citations per
claim. At most 64 distinct references can occur across the attachment.
Every citation supplies an original target ordinal, exact row digest,
and one of the following availability purposes:

| Reference kind | Available purpose | Unavailable purpose |
| --- | --- | --- |
| measurement | supplied_measurement | unavailable_measurement |
| predicate | supplied_predicate | unavailable_predicate |

An explicitly unavailable row is not a supplied observation. An
omitted row or undisclosed predicate catalog cannot be cited as
unavailable. Repeated references across claims must have the same
digest and purpose; duplicates within a claim are refused. Conflicting
digests, wrong availability purposes, incorrect claim identities,
unknown fields, duplicate JSON keys, malformed UTF-8/JSON and
excessive nesting refuse the entire audit. Input is bounded at 128
KiB and 16 JSON nesting levels. Numeric literals must be bounded
nonnegative integers no greater than 1,000,000; floating-point and
exponent notation are refused before conversion. Actual reference
ordinals must still be positive and within the exact target. The
result must fit the explicit byte bound, capped at 256 KiB. No
partial result is silently emitted.

The audit retains selected occurrence identities, original claim
kind, citation roles, exact row digests and byte counts. It reports
attached and unattached claim counts and distinct versus repeated
citation occurrences. It contains neither claim text nor measurement
values. The original claim roster is checked as retained metadata;
this does not reverify the original claim text or historical
provider. The output explicitly denies semantic support and claim
truth verification for every attached claim. Successful identity
matching is not acceptance of an external interpretation.

Preview prints only the digest unless private JSON output is
requested. Export and verify require the exact preview digest and a
disjoint private output file. All private input bytes and required
receipts are rechecked after projection. This command neither
authorizes disclosure nor contacts an external model, retrieves
source evidence, or executes a proposed action.


#### Prepare an explicit citation workset and constrain a returned attachment

Use `gap-checkpoint-citation-workset` to avoid manually constructing
claim and row identities for a reviewer. Select a nonempty subsequence
of the original claim roster, in original order, and up to 64 distinct
retained measurement or predicate references. References must be
explicit; there is no implicit selection of every available row.

```sh
python -m evals.advisory_investigation gap-checkpoint-citation-workset preview \
  --retained-normalized-context PRIVATE_CONTEXT \
  --normalized-context-receipt-sha256 PIN_CONTEXT_RECEIPT \
  --retained-context-integrity PRIVATE_CONTEXT_INTEGRITY \
  --context-integrity-sha256 PIN_CONTEXT_INTEGRITY \
  --retained-claim-roster PRIVATE_ROSTER \
  --claim-roster-sha256 PIN_ROSTER \
  --claim R001 \
  --reference measurement 7 lookup \
  --reference predicate 2 PIN_EXACT_PREDICATE_ROW \
  --max-workset-bytes 65536 \
  --confirm-local-gap-checkpoint-citation-workset \
  --show-private-json
```

All inputs are examples and must be replaced with actual independent
bindings. The output contains copyable claim references and private
claim-row digests, exact context and roster identities, attachment
format, and selected row identities with exact availability roles.
It does not include claim text, measurement values or predicate
definitions. Reviewers require separately authorized access to the
actual evidence and claims. A lookup digest is explicitly distinguished
from a matched independently supplied digest.

The original attachment JSON format remains unchanged. Copy only
`claim_reference` and `private_claim_row_sha256` for a selected claim,
and the four citation fields `kind`, `ordinal`, `row_sha256`,
`purpose` for each selected citation. The selection metadata is not
itself a completed attachment. A reviewer may return a nonempty
subset of selected claims and citations, but never additional claims
or rows outside the workset.

Retain the workset with `export` and an independent preview digest
(`--output` and `--expected-sha256`); use `verify` to reproduce it.
To check the returned attachment against the retained selection,
use the same context and roster arguments with the constrained
audit operation:

```sh
python -m evals.advisory_investigation gap-checkpoint-citation-workset audit-preview \
  --retained-normalized-context PRIVATE_CONTEXT \
  --normalized-context-receipt-sha256 PIN_CONTEXT_RECEIPT \
  --retained-context-integrity PRIVATE_CONTEXT_INTEGRITY \
  --context-integrity-sha256 PIN_CONTEXT_INTEGRITY \
  --retained-claim-roster PRIVATE_ROSTER \
  --claim-roster-sha256 PIN_ROSTER \
  --retained-citation-workset PRIVATE_WORKSET \
  --citation-workset-sha256 PIN_WORKSET \
  --citation-attachment PRIVATE_RETURN \
  --citation-attachment-sha256 PIN_RAW_BYTES \
  --max-audit-bytes 65536 \
  --confirm-local-untrusted-context-citation-attachment \
  --show-private-json
```

The audit reconstructs the exact original selection from the verified
context and roster, reproduces the complete independently pinned
workset, checks the original returned bytes and ordinary citation
attachment audit, then checks that each returned claim and citation
belongs to the workset. A reference can be valid within the original
context yet be rejected because it was not selected. The extended
receipt records the base attachment audit identity separately from
its own digest. Use `audit-export` and `audit-verify` with the exact
constrained preview digest and a disjoint private output file.
All inputs are rechecked after projection.

The workset is bounded at 128 KiB and the audit at 256 KiB, subject
to the explicit lower operator-supplied budgets. No selection is
evidence of semantic support, claim truth, disclosure permission,
reviewer identity, or approval of an action. This remains a private,
offline identity workflow. No provider is contacted.

## Batch import and independent evaluation profiles

The common question-package profile also strictly extends to
returned-analysis-batch, with independently pinned raw response index
and aggregate budget. Its batch preview/export/verify operations
retain the original import format. Index preview/export/verify
requires the retained batch and independent receipt digest as fresh
controls. Paths in the generated comparison index cannot be printed
through the wrapper. Create a separate returned-comparison profile
from the shared question-package parent using the resulting index.

The comparison-review-inspection profile extends into
reviewed-evaluation-scope after recording the exact retained review
declaration, inspection, result package and their independent
bindings. Scope selection requires fresh mode, fixed evaluation
purpose and exact ordered claim aliases. The eligible roster requires
fresh private JSON disclosure. No prior review judgment is changed.

Extend to reviewed-evaluation-package with the exact selected
evaluation scope and then to reviewed-evaluation-import with retained
evaluation package and independently pinned raw proposal. Each
operation requires fresh confirmation; no source action, approval,
distribution or evaluator identity is inferred.

## Prepare one operation without hand-writing its fresh CLI flags

Profiles store only reusable source bindings, not a local operation
or authority. The separate `manual-evidence-profile-operation-worksheet`
route exports a blank offline authoring page for exactly one existing
operation of a pinned profile.

Preview requires --profile, --profile-sha256, --local-operation,
--max-worksheet-bytes and --confirm-local. Export/verify additionally
require a distinct --output and independently recorded --expected-sha256.
Open private-operation-controls-workbench.html locally, enter the
required controls and any optional pagination fields. Every path,
independent digest, selection alias and explicit limit must be
supplied by the operator. Nothing is selected automatically.

The page downloads canonical private-operation-controls.json and
computes its exact SHA-256. It contains the profile/worksheet identity,
operation and typed fresh controls only, no source binding values,
confirmation or disclosure preference. The Python controls helper
can produce the same file without a browser. Keep the file private.

Use `manual-evidence-profile-operation preview` with --profile,
--profile-sha256, --local-operation, --controls, --controls-sha256
and --confirm-local. It validates the exact current operation contract
and returns a preflight digest; optional --show-private-json reveals
only metadata counts and flag names. Export/verify can retain the
text-free preflight outside the source population. No evidence is
opened or operation dispatched by preflight.

When ready, explicitly select the same operation again using
`manual-evidence-profile-operation run` with those bindings,
--preflight-sha256 and fresh --confirm-local. If the original
operation requires private JSON disclosure, opt in explicitly at
this invocation. The runner reproduces the preflight, rejects
detached or overlapping files, and calls the existing source-bound
profile runner exactly once. It does not use a shell, retry, advance
to other stages, transmit data to an external provider or claim
that any operation is completed. All original source, output and
authorization checks remain authoritative. No confirmation is
persisted; a preflight is not a permission token. Browser path
checks are structural, not filesystem validation.

## Discover current source contracts and allowed operations

Use `manual-evidence-profile-catalog preview` with
--max-catalog-bytes to produce a digest of a static local package.
Export/verify require fresh local confirmation, output and the
independently recorded expected package digest. Open
private-profile-contract-catalog.html for a navigable offline
reference to every currently allowlisted stage, typed reusable source
field, operation, fresh required/optional control and disclosure policy.
The JSON also accounts for every unordered pair of stage contracts:
strict extension, identical, or incompatible. Minimal direct strict
extension means no intermediate strict binding contract exists; it
does not establish any operation dependency or actual workflow order.

The page route accepts the exact catalog digest (separate from its
package digest), family, offset and limit. Families: stages,
strict_extensions, equal_contract_pairs, incompatible_pairs,
operations. The focus route accepts a retained private profile,
its independent digest, catalog digest and fresh local confirmation
and private JSON opt-in. It lists only that stage's operations and
compatible strict extensions with required new field definitions.
No source paths or values are emitted and no underlying evidence is
opened. No preferred stage is selected, no operation is run, and
profile stage is not evidence of workflow progress or completion.
