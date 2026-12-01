# Local customer-pilot measurement and acceptance

This workflow complements the advisory response pilot. It measures explicitly
declared human implementation effort, costs, source-linked outcomes, quality
and critical failures across a frozen native-AI / native-AI-plus-OWG
comparison population. It does not execute customer work, query a provider,
authenticate a reviewer, or certify customer outcome truth.

## Freeze the declared comparison environment

Use:

    python -m evals.advisory_investigation customer-pilot-design template --confirm-local --show-private-json

Export the incomplete template to a new private file using export-template,
--output and its predicted --expected-sha256. Declare the same base client,
model, source-access policy, company documentation, execution environment
and review protocol identities in the common environment. Supply a separate
assistance configuration digest for the OWG arm and optionally the raw
evidence arm; the native baseline has no additional assistance. These are
declared exact identities, not authentication of real client setup or
proof of fair assignment. Explicitly declare the case population, workflow
families, exact source scope and outcome-contract pins. Do not retain secrets
in labels or source paths.

Use preview --definition EDITED --definition-sha256 EDITED_BYTES_SHA to
validate and freeze the design. Export/verify with the predicted frozen
specification byte digest. The edited design may be pretty JSON; the retained
specification is canonical JSON. The configuration digest for each arm binds
the declared common environment and its distinct assistance configuration.

## Collect observations without imputing missing data

    python -m evals.advisory_investigation customer-pilot template --kind observations --specification SPEC --specification-sha256 SPEC_SHA --confirm-local --show-private-json

Use export-template with the predicted template digest. Each frozen case
has one occurrence per arm, and every occurrence retains its slot even
when no telemetry is available. Fill in measurements using an integer
value, a source_linked or human_declared basis, and an exact evidence-byte
digest. Null means missing, not zero. A zero is an explicit observation.
Costs are declared integer currency microunits. Cost components must be
nonoverlapping; the tool cannot independently detect overlapping invoice
and allocated-seat charges, or prove that an omitted cost category is zero.
Record nonapplicable costs as zero only when explicitly justified. Effort
categories likewise require nonoverlapping measurement or allocation.
Reported success and safety judgments remain declarations, separate from
actual task execution or verified source-system truth.

## Separate assessment and byte custody

Use customer-pilot template --kind assessment with the exact specification
and observation path/digest pairs, and --collector-label / --assessor-label.
The distinct labels do not establish reviewer identity or independence.
Each assessment has an exact frozen occurrence, scope, outcome contract and
observation digest. Complete assessed or deferred rows with an explicit date
and reason; retain pending rows without invented judgments. Reported critical
failures remain visible even if the assessor disagrees.

Use customer-pilot template --kind evidence-index with the same exact
specification and observations and optional assessment path/digest pair.
The template has one entry for every distinct declared evidence byte digest.
Supply a canonical absolute private file path or retain null for unavailable
evidence. The operator reads only declared files, checks exact byte hashes
and bounded sizes twice, and reports reused references separately from
distinct artifact counts. It does not verify the logical scope identities
or the meaning of arbitrary evidence bytes. Explicitly retained unavailable
artifacts remain in reference coverage.

Run customer-pilot preview/export/verify with the exact source pairs and
optional assessment/evidence index. The preview returns a local report
logical digest; export and verify require it and a separate output path.
The report contains observed denominators, missingness, paired descriptive
cost/effort changes, assessor qualification, evidence coverage and source
identities. Full cost per assessor-qualified success requires complete
declared costs and no unresolved qualifications. It is not actual billing
or verified business value.

## Optional existing matched-investigation outcomes

The customer-pilot-outcomes command uses an independently pinned existing
cohort specification/report and bridge index. Author the case contracts
before freezing the customer specification with the outcome_bridge.contract()
and binding() helpers. Each case contract binds the exact scope, cohort
specification and one original cohort criterion per declared arm. All arms
of the case must share identical metric, unit, threshold, direction and
improvement semantics. No cohort case can be counted twice. The bridge
validates retained cohort arithmetic and preserves missing/noncomparable
rows and disagreements with reported outcomes. It does not rerun original
cohort sources: use the existing cohort verifier separately when fresh
source reproduction is required. A matched criterion is not business
success and no cross-arm causal inference is performed.

## Explicit acceptance criteria

Use customer-pilot-acceptance template with the frozen specification and
--criteria-id. Fill in every explicit basis-point threshold; the template
contains no defaults. Freeze the criteria before collection when feasible,
but no independent preregistration timestamp is established.

Preview/export/verify require the specification, observations and criteria
pairs, with optional assessment and evidence-index pairs. Optionally add
all three cohort-specification, cohort-report and bridge-index pairs.
The local acceptance operator freshly reproduces the customer declarations
and available evidence bytes. The matched cohort component checks the
pinned snapshot only. Deterministic missingness bounds keep unresolved
qualification, safety and disagreement observations separate. A favorable
assessor judgment does not erase original adverse evidence. A met gate
does not approve deployment, establish ROI, validate actual billing, prove
real source-system outcomes, or certify commercial readiness.

All source artifacts, manifests and reports remain private. The CLI
requires --confirm-local for every operation and does not transmit data.
Real customer acceptance requires the actual authorized client setup,
source-system reconciliation, representative consenting teams, verified
held-out outcomes, fair comparison and company governance.

## Offline retained customer review

Use customer-pilot-review preview/export/verify with the frozen specification,
retained measurement-report and retained acceptance-report path/digest pairs.
The acceptance report must bind exactly the measurement report, and the
retained occurrence/summary arithmetic is reconciled. The HTML has no
scripts, external resources, forms or raw evidence content. Missing full
cost and effort are visibly not established. The review does not reproduce
original source bytes, authenticate source truth or independently reproduce
the optional matched cohort report. It is not approved for distribution.

## Source-line cost allocations

Use customer-pilot-cost-ledger template --kind ledger with the frozen
specification pair and an explicit --ledger-id. Author the known source
lines, invoice/seat/labor/overhead/estimate classification, exact source
byte digest, line identity and declared allocation rows. Unknown pool totals
are null and cannot be allocated. Known source lines cannot be overallocated
or entered twice under different cost categories. A direct allocation binds
the entire known source line to one occurrence. Reused allocations require
an explicit allocated-declared basis. Unallocated known amounts and unknown
pool totals are separately visible; no missing costs are imputed.

Every occurrence/component has explicit coverage. Unreviewed and incomplete
coverage never imply a zero total; even complete declared zero requires a
source digest. Compare the allocated amounts to the original observation
cost fields without replacing them. Mismatches and incomplete declarations
remain visible. Full reconciled arm allocation is withheld when study-wide
unallocated or unknown pools remain. This is not a cost-per-outcome estimate
or proof that all underlying charges are distinct or complete.

Use template --kind evidence-index with the frozen specification and ledger
pairs to declare exact available source paths or explicit unavailable nulls.
Preview/export/verify also require the original observations pair and may
use the evidence index. Available byte hashes are checked twice. No source
billing system is contacted, invoice authenticity established, or actual
total cost verified. Distinct file/line identities do not prove underlying
charges never overlap across different source documents.

## Joined cost and qualification

Use customer-pilot-joint-economics preview/export/verify with exact specification,
observations, separate assessment and cost ledger pairs. Optional evidence-index
checks the original observation and assessment evidence bytes, not cost ledger
source files. Use the cost-ledger operator separately for those. A critical
failure declared by either reviewer or collector excludes joint qualification;
missing safety or assessment remains unresolved. Full cost ratios require
reconciled occurrence components and no unknown or unallocated study pools.
Best/worst possible denominator ratios are deterministic missingness bounds,
not confidence intervals or actual cost per verified business outcome. Zero
qualified outcomes never produces a division by zero or a zero-cost claim.

## Manifest-driven customer pilot package

Use customer-pilot-package author/export-manifest with --manifest-id and
explicit PATH SHA256 pairs for specification, observations and criteria.
Optional assessment, evidence-index, cost-ledger and cost-ledger-evidence-index
pairs are supported. Cohort-specification, cohort-report and bridge-index
must be provided together or all omitted. Only the cohort report uses a
logical digest; the other source roles use canonical-byte digests. Source
paths stay private. Authoring does not reproduce sources.

Preview/export/verify use --manifest and --manifest-sha256, and export or
verify additionally require --output-root and --expected-sha256. The package
retains measurement.json, acceptance.json, review.json, offline review.html,
optional cost-ledger.json and joint-economics.json, and a receipt written last.
It reuses the established operators and cross-checks the exact original
report identities. No raw evidence source files are copied. The output
root is exclusive; partial packages are not repaired or overwritten. Full
verification reproduces the declared inputs, not underlying business truth.

## Strict evidence-coverage economics

The separate customer-pilot-joint-evidence route requires the original
specification, observations, assessment and ledger pairs. Optional evidence-index
and ledger-evidence-index pairs must be complete when supplied. Without both
indexes, the strict full-population ratios remain unavailable. Every original
reported outcome/safety and assessor judgment source, cost observation,
allocation coverage declaration and allocated pool source must have available
exact bytes. All study-wide declared ledger pools must reconcile with no
unknown or unallocated balance. Critical failures remain visible even if
source evidence is unavailable. These strict ratios are still declared
calculations, not authenticated bills, source-system truth or ROI.

The complete customer package now includes joint-evidence.json whenever
both assessment and ledger are supplied. Without complete evidence indexes
strict ratios remain unavailable. For rapid retained-byte verification use
customer-pilot-package-inspect inspect/export/verify with the exact logical
receipt digest and package root. It checks canonical reports, exact artifact
bytes and identity links and rerenders HTML from the retained review. It does
not reopen original source files or recompute all original report arithmetic.

Within one package operation, repeated references to the same exact evidence
path/digest share one bounded read session. A fresh closing pass rereads
all distinct paths before issuing the receipt. Each index retains its
original byte budget; cross-index shared paths do not establish independent
sources. No cache survives preview, export or verify. Exact pins and protected
source/output boundaries are checked on each use.

## Normalize existing private telemetry exports

Use customer-pilot-telemetry author-index/export-index with the frozen
specification pair and repeated --source LABEL PATH SHA256 arguments. CSV
exports must use the exact header:

    occurrence_id,source_record_id,role,unit,value

For example, a source export may contain an integer minute measurement
under metrics.implementation_human_minutes, a provider token measurement
under metrics.provider_input_tokens, a cost in SEK_microunits (for a SEK
study) under costs_microunits.provider_billed, or a supported declared
outcome/safety state with unit state. No conversion or guessed field mapping
is performed. Source labels and record IDs must be bounded opaque identifiers.
The original CSV file is retained as the exact evidence byte source.

Use catalog to inspect all frozen fields and their exact candidates.
Duplicate candidates, even equal values, require explicit local selection;
use template/export-template to author an ambiguity declaration. A retained
critical-failure candidate is always conservatively preserved in generated
observations even when a selection is pending, omitted or favorable. The
separate provenance report retains selection and effective candidate pins.
No absent value becomes zero and no candidate is automatically summed.

Preview/export/verify produce an exclusive directory with observations.json,
evidence-index.json, telemetry-catalog.json, telemetry-provenance.json and a
receipt. The evidence index contains private original source paths; it is
not a distribution artifact. The observations and evidence index can feed
the existing customer-pilot command without manually transcribing values.
The original source index, CSV files and optional selection must remain
available for full verification. Byte custody is not source-system truth.

## Reuse retained advisory trial token usage

Use customer-pilot-trial-usage template/export-template with the exact
customer and advisory trial specification pairs. The mapping explicitly
assigns each customer occurrence to one complete original trial case/arm
replicate population or null. Use the assignment helper to bind exact
customer and trial arm/case identities; eligible case IDs require the same
source scope digest. Matching arm IDs or configurations are not independently
verified actual client equality. No original trial case/arm can be mapped twice.

Preview/export/verify also require the retained trial report logical digest
and exact mapping byte digest. Optional complete original trial source-index
and attempt-index pairs independently reproduce the original attempt custody;
without them this is only retained snapshot arithmetic verification. A
missing, unpinned, inconsistent or repeated exact result blocks complete
occurrence usage. Partial token subtotals remain in the projection only.

The exclusive output contains trial-usage.csv, trial-usage-projection.json
and a receipt. The CSV can feed the normalized telemetry importer, but it
is a derivative, not raw provider data. Retain the source trial report,
projection, mapping and receipt for provenance. Only complete declared
input/output token measurements are emitted; retries, human effort, costs
and outcomes are not inferred. No provider is contacted by this operation.

## Bind the original normalized import to later customer evidence

Use customer-pilot-telemetry-binding author/export-binding with the frozen
specification, original source-index, retained import-package root/logical
receipt digest and optional original selection pair. It fully reproduces
the original normalized source bytes and exact import outputs. The private
binding retains those exact source paths and identities.

Preview/export/verify with the frozen specification, binding, current
observations and current evidence-index pairs. The observations must be
exactly the imported bytes. The current evidence index may add assessment
references, but cannot drop or substitute the original imported source
paths. The original observation and evidence index may be read directly
from their expected filenames in the retained import directory. No other
protected source or output may nest inside the original directory. Keep
all original sources private; this verifies byte custody, not source truth.

The customer-pilot-package author/export-manifest command accepts an optional
--telemetry-binding PATH SHA256 pair together with the original evidence-index.
This produces a version-two manifest/receipt, with telemetry-binding.json
reproduced from the original import during full package verification. Version-one
manifests and receipts retain their original format and file roster when no
binding is supplied. The retained-package inspector checks the report identity
links but does not reopen original telemetry files.

For command-line trial mapping authoring, use customer-pilot-trial-usage
`author-mapping` / `export-mapping` with both frozen specifications, repeated
`--assign OCCURRENCE TRIAL_CASE TRIAL_ARM` and `--unmapped OCCURRENCE` for
all remaining slots. Every slot must appear exactly once; exact case and
arm identities are derived from the two pinned specifications, not guessed.
The focused suite exercises the complete actual dispatcher journey using
synthetic retained files. This is not actual customer acceptance.

## Explicit derivative provenance in normalized imports

Use customer-pilot-trial-usage-binding author/export-binding with the original
customer and trial specification, trial report, mapping and usage-package
pairs. Then use customer-pilot-telemetry author-index/export-index with
--derived-source LABEL CSV CSV_SHA256 BINDING BINDING_SHA256 instead of an
ordinary --source for a retained usage derivative. A version-two normalized
index retains this explicit classification. Every declared derivative is
reproduced from its pinned original trial report and optional attempt
sources; exact original result reuse across derivatives is refused.

The imported package adds trial-usage-bindings.json and a version-two
receipt. A later telemetry binding reproduces those originals again and
retains the derivation report digest. Ordinary CSV sources remain declared
rather than authenticated, and undisclosed copies in ordinary CSV cannot
be ruled out. Version-one source indexes and receipts remain unchanged.

## Bounded normalized telemetry review

Use customer-pilot-telemetry-query preview/export/verify with the frozen
specification and original normalized source index pairs, optional selection
pair, and --view fields or candidates. Filters include repeated --occurrence,
--case, --arm, --role, --state and --source; --critical-only retains every
candidate of a field with an original critical-failure candidate, not just
the favorable or selected one. Field pages retain the complete field
candidate count and roster digest without embedding the unbounded roster.
Candidate pages distinguish declared selection from effective observation.
The row and serialized page byte limits are enforced without cutting rows.
Source-filter exclusions and missing fields remain explicit.

Use cursor-template/export-cursor on a retained page's logical digest to
save its exact continuation. Pass the cursor path and byte digest with
the same query, source index and optional selection. Changes invalidate
continuations. The cursor is not access authority. The wrapper reproduces
original normalized sources, including declared usage derivatives, on
each request. Private review reasons and source file paths are not returned.

## Immutable normalized selection revisions

Use customer-pilot-telemetry-revision template/export-template with the
original specification, source index and previous-selection pairs and
--revision-id. The template is intentionally incomplete; add explicit
changes using the eligible original field and decision digests, state,
selected_candidate_sha256 (or null), and private_revision_reason. A patch
must bind the exact previous selection and catalog, and cannot change
unchanged fields, silently select a candidate, or remove an original
critical-failure effective candidate. A reopened pending field has no
reason in the selection declaration; the immutable patch retains it.

Preview/export/verify with the exact patch pair produce a new exclusive
revision directory with revised-selection.json, selection-revision.json
and a receipt. The revised selection can feed the original telemetry
import; retain previous selection and patch for revision reproduction.
The report contains exact transition identities, not private reasons.

## Verify an ordered selection revision history

Use customer-pilot-telemetry-revision-history author/export-index with the
original specification, source index and initial-selection pairs and
repeated --revision PATCH PATCH_SHA256 PACKAGE PACKAGE_SHA256 arguments in
original order. Each retained patch and package is reproduced against the
previous exact selection and original catalog. The initial selection,
patches and package roots must remain distinct. A reopened selection may
legitimately recreate an earlier exact selection digest; its recurrence is
recorded rather than hidden. Preview/export/verify with the exact history
index pair expose ordered transitions and per-field histories without
private reasons. This verifies the declared history, not that every past
review was disclosed or that the reviewer identity is authenticated.

A normalized import can optionally use --selection-history PATH and
--selection-history-sha256 with the exact current --selection pair.
Version-three import receipts retain selection-history.json and require
all declared original patches and retained revision packages to reproduce.
The current selection must match the latest declared revision exactly.
Version-one/two imports remain unchanged without history. A matching
initial selection digest may legitimately reappear after reopening;
original history is still retained in the version-three report.

For a history-backed import, include the same --selection-history pair
when authoring customer-pilot-telemetry-binding. The version-two binding
descriptor retains the exact history source; full customer package
verification reproduces the original history again. A retained customer
package inspection remains a byte/identity check only. No declared history
is assumed complete in the actual business.

## Consolidated retained customer decision dashboard

Use customer-pilot-dashboard preview/export/verify with --package-root,
--package-sha256 and explicit --confirm-local; export/verify require a
separate --output-root and --expected-sha256. The private dashboard contains
the reconciled cost inventory, declared versus strict joint qualified cost
ratios, evidence/assessment coverage, acceptance criteria, telemetry and
revision provenance and explicit review items. Ratios with unresolved or
zero-success denominators remain unavailable. HTML is deterministic, escaped,
local-only, and has no active or remote content. The dashboard reproduces
retained package byte/identity inspection, not original source custody or
independent business outcomes. Use full customer-pilot-package verify for
fresh original-source reproduction. No review item count confers permission.
