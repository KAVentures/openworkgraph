# Human clarification review and explicit citation dispositions

The incremental clarification intake maps untrusted generated proposal text
and citations to the original local evidence. It does not evaluate that
text. This workflow adds an explicit human review layer without modifying
the original pilot declaration, acceptance criteria, reviewer assignment,
question disposition or source evidence.

## Source-bound review

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-review --help
```

Supply the exact source-bound supplement-intake arguments, plus the
independently retained clarification-intake digest. The source inputs
include the original pilot history, round, queue, evidence batch, human
question review and reason index, source drilldown, selected supplement
and original clarification response. The operator reproduces these sources
and protects all declaration, reason and output paths against them.

Use template-preview/export/verify with a declared review ID, reviewer
label and ISO review date. The template retains every original claim
and every exact citation, all initially unreviewed. A declared identity
or date is not authentication.

Worklist with explicit --show-private-json reveals the original untrusted
proposal text, exact claim row digest, each original citation and its
row digest, and the previous declaration row digest. To amend, construct
a canonical JSON object with exactly:

- format: openworkgraph.delivery-advisory-customer-pilot-clarification-amendment.v1
- previous_declaration_bytes_sha256: original retained declaration digest
- changes: a nonempty array in original claim order, with exactly
  claim_sha256, previous_declaration_row_sha256, state, reason_bytes_sha256
  and citations per row.
- citations: exact original order, each with citation_row_sha256 and state.

Only an unreviewed claim can be amended. Allowed claim dispositions are
retain_for_human_inspection, request_additional_evidence,
dismiss_as_not_useful and flag_untrusted_content. Each amended claim
must explicitly disposition every citation: declared_relevant,
declared_insufficient, declared_unrelated or cannot_determine. None of
these declarations establishes citation relevance, claim truth or that a
question has been answered.

Retain exact private nonempty UTF-8 reason bytes (up to 16 KiB per reason,
4 MiB total). Compute their byte digests. Supply every previous and new
reason binding, one per distinct digest, with an absolute private file
path, to amendment-preview/export/verify. The old declaration is never
overwritten. Author the reason-index-preview/export/verify for the new
declaration and then preview/export/verify the final review report.
Reports contain hashes, states and counts, not reason text or generated
proposal text. An empty claim population is not a completed review.

## Offline authoring worksheet

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-worksheet --help
```

The exact prior declaration and original source-bound intake produce a
private offline HTML worksheet and receipt. Open the HTML locally. The
proposal is rendered as untrusted text, not markup. Fixed bundled
JavaScript and a hash-pinned content security policy restrict external
resources; no provider, remote service or browser persistence is used.

Previously dispositioned rows are read-only. Choose dispositions for
one or more unreviewed claims, each original citation, and type exact
private reasons. Prepare the preview and download the amendment JSON
and each reason separately. The amendment is canonical ASCII JSON;
the reason bytes are UTF-8. Any draft edit invalidates the prepared
downloads. SHA-256 support is required for local authoring; if it is
unavailable, use the authoritative CLI.

The browser cannot establish source custody, semantic correctness or
the complete prior reason-byte budget. Retain all previous reason
bindings and use the exact source-bound amendment CLI to validate the
downloaded files. Move the files into an appropriate private directory
with the local tool's required permissions. Do not send the worksheet
or reason files to an external AI client.

## Compare separate declared reviewers

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-comparison --help
```

Index-preview/export/verify accepts two to four exact declaration path,
declaration byte digest, reason index path, reason index byte digest
and review report digest bindings in explicit order. The review IDs and
reviewer labels must be distinct (case-insensitive); that does not
establish human independence. Every original claim and citation retains
each reviewer's explicit state, including unreviewed. Pairwise and
multi-review counts distinguish absent review, only one reviewed,
matching declarations and differing declarations. Shared reason digests
are reported; reason text and reviewer labels are excluded.

The comparison report never selects consensus, resolves disagreement,
transfers prior review, or interprets agreement as source truth. Humans
must separately resolve or investigate the outstanding questions. All
original gates and adverse declarations remain unchanged.

## Reuse a private local clarification session

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-session --help
```

The full source-bound argument roster is lengthy. Use init-preview with
the complete original clarification-intake and source flags once, then
init-export with an independently retained preview digest and a private
output path. The exact canonical session descriptor retains 11 named
source path roles and 19 independently pinned digests. It is local and
private, not a command, portable external packet, cache, source-system
access grant or credential. Do not copy it into an external AI client.

For subsequent operations, supply --session, --session-sha256 and
--confirm-local instead of repeating all original source flags. Use
inspect to reproduce the original intake, or template-preview/export,
worklist, amendment-preview/export, reason-index-preview/export,
review-preview/export, worksheet-preview/export, comparison-index-
preview/export and comparison-preview/export as appropriate. All
exported artifacts still require their independent preview digests and
exclusive private output paths; matching verify operations reopen them.

Every operation reopens the original retained source population with the
session descriptor and all operation-specific paths in the same custody
guard. The descriptor is reread afterwards. Unknown fields, noncanonical
paths, stale digests, role aliases and arbitrary commands are refused.
No prior verification is cached, no source path is inferred from generated
text, and the original declaration and evidence remain unchanged.

## Trace explicit question-to-clarification associations

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-trace --help
```

A single original review item can have several independently declared
human evidence requests. A supplement contains item-level observations;
a citation to one of them does not establish that any original question
has been answered. The trace reproduces the session and exact human
claim review with its reason bytes, and retains the original selected
question roster, including requests outside this particular packet.

Candidates with --show-private-json list exact same-item reviewed claim
and requested-source overlaps, not semantically ranked recommendations.
For each explicitly chosen association, provide the original question
digest and question-link row digest, claim digest and reviewed-claim row
digest, and one declared association state: inspect_together,
declared_not_relevant or cannot_determine. Only an already dispositioned
same-item claim with at least one exact shared supplemental reference is
eligible. Zero associations are permitted. Order the associations by
original question and claim order. Retain the independent specification
and report digests through spec-preview/export and preview/export/verify.

The private report distinguishes requested sources, selected sources,
unselected sources, same-item cited sources and explicitly associated
cited sources. It preserves all original selected requests and all
original claims even when not associated. Selection of all retained
references is not complete source-system evidence; citation overlap is
not semantic relevance. No request is marked answered or original
human disposition modified. The trace does not contain proposal or reason
text and is not authorized for external distribution.

## Inspect a private clarification dossier

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-dossier --help
```

The dossier combines the already retained original human request trace,
returned clarification claims, declared human citation dispositions
and retained structured source declarations. It is an inspection
projection, not another AI inference or approval layer.

Supply the private session and exact human clarification declaration,
reason index, review digest, trace specification and independent trace
digest. Inventory with explicit --show-private-json lists eligible
original packet items, followed by selected original request items
outside that packet. It includes response state, requested source and
claim counts without interpreting the content. Select one to 64 exact
item IDs in that order; unselected items remain in the denominator.

Choose category_only or exact_retained_source and omit_proposal_text
or include_untrusted_proposal_text explicitly. The exact source mode
includes retained structured locators, observations and report/row
provenance, not raw original source-system files. Even category-only
mode retains stable private item and source digests and must not be
treated as anonymous or authorized for sharing. Proposal text remains
untrusted; original question and human reason text are omitted.

The report includes a deduplicated source roster, with every original
selected item membership accounted for, exact source selection and
same-item citations, and explicitly declared question associations.
Included and excluded denominators remain visible. Missing source
rows do not establish remediation. Request selection, citation overlap,
human association and semantic relevance remain distinct.

Use spec-preview/export/verify with an explicit dossier byte limit
(16 KiB to 16 MiB), then preview/export/verify for canonical JSON.
Package-preview/export/verify creates a private directory containing
the exact dossier JSON, static offline HTML and independent receipt
with actual file byte counts and digests. The HTML has no script,
remote resources or forms; captured text is escaped and only fixed
internal links navigate between selected items and source rows.
Oversized reports are refused rather than silently truncated.
The source-bound command reproduces original sources on every
invocation. Inspect the dossier locally; no external distribution,
source access, question resolution or original gate change is approved.

## Single-reproduction private inspection package

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-inspection --help
```

With the same exact session, human review, trace specification and
dossier selection bindings, preview/export/verify the private inspection
package. It contains the full human review report and explicit question
trace, the exact dossier selection, bounded dossier JSON and static
HTML, and a receipt of actual file digests and byte counts. The dossier
selection limits the dossier itself; the review and trace retain their
entire original denominators and stable private identifiers. It is not
a reduced external disclosure packet.

Each operation reproduces the original sources once and reuses the
validated in-memory context for the related projections, without
caching across operations. The 64 KiB to 80 MiB total package byte
limit includes the receipt; individual artifact limits remain enforced.
The command refuses an oversized package rather than dropping artifacts.
No source paths or private reason text are included. No source truth,
question resolution or external distribution is established.

## Inspect original request text and human reasons locally

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-question-context --help
```

The dossier omits the original question text and reason text. When a
local coordinator explicitly needs those bytes, use the separate
question-context route with the exact private session binding.
Inventory with --show-private-json lists only the original selected
human evidence requests and their source/reason counts. Choose one to
64 exact question digests in original order, and explicit modes
omit_question_text or include_untrusted_question_text, and
omit_reason_text or include_declared_reason_text.

The operation reproduces the original question review, its private
reason bytes, and exact original source drilldown. It protects later
supplement and response paths, but does not inspect their contents or
claim that the later clarification intake was reproduced. Original
question text is untrusted; human reason text is a declaration, not
verified fact. Reasons are deduplicated by exact digest, keeping all
selected question memberships and original source denominators.
Only explicitly selected questions and reasons are included; other
human review reasons remain excluded. Use a private 16 KiB to 8 MiB
byte limit and independent specification/report digests. Do not copy
this local context into an external AI client.

## Reconcile retained evidence coverage across multiple supplements

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-coverage --help
```

A single original human request can lead to multiple separately
retained supplements. Use index-preview/export/verify with two to
twelve exact session bindings, each containing the session path and
digest, clarification declaration path and digest, reason-index path
and digest, human review digest, trace specification path and digest,
and independent trace report digest. The session order is explicitly
declared, not an inferred chronology. All sessions must reproduce the
same exact original human evidence-request drilldown. Repeated
supplement, response, intake or trace identities are refused.

Preview/export/verify reproduces each source-bound session separately
and retains the original frozen request population. It reports exact
selected and cited source memberships, distinct source references,
repeated session selections/citations, and per-question coverage.
The same source reference can belong to more than one original item;
the membership denominator is kept separately from the distinct
reference denominator. Repeated selections of the same item/source
pair do not count as new evidence. All original selected questions
and unselected source memberships remain visible.

A declared association of inspect_together remains distinct from
declared_not_relevant or cannot_determine. Combined coverage never
resolves disagreement or establishes that a question was answered.
Session source reproduction is sequential, not an atomic snapshot.
Exact common top-level source roles can be reused only with identical
digests. The output excludes proposal and reason text, and retains
private stable identifiers. It is not authorized for external sharing.

## Prepare the next explicit evidence supplement

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-continuation --help
```

The continuation route uses the exact private coverage index and
independently retained coverage digest. It reproduces all prior sessions
and the original question request and full batch. Inventory with
--show-private-json lists the original packet roster, counts of
unselected, selected-not-cited and selected-and-cited source memberships,
and exact previously unselected membership rows. These are inspection
choices, not relevance recommendations. A source previously sent but
not cited is not treated as never sent.

Choose explicit --membership ITEM_ID SOURCE_REFERENCE_SHA256
PREVIOUS_MEMBERSHIP_ROW_SHA256 triples from the inventory, in original
packet/item order and source digest order. Each must still be unselected
in the exact retained coverage. Provide explicit --mode,
--max-supplement-bytes and --max-total-supplement-bytes. The mode cannot
expand the original capsule's disclosure. No membership is automatically
chosen, silently truncated or resent. When no unselected membership
remains, the inventory is empty and a new supplement is refused.

Use spec-preview/export/verify to retain the independent selection.
Preview/export/verify creates the private plan with one supplement per
original packet represented in the selection. Package-preview/export/
verify retains the exact private plan, private selection for each
supplement, standard supplement JSON and exact receipt. The package is
coordinator-only. Use supplement-preview/export/verify with the explicit
continuation ordinal and supplement digest to isolate a standard
supplement without the private mapping or plan. The matching original
packet must already be available to the recipient. Existing response
authoring and coordinator intake accept these supplements unchanged.

The coverage report is not edited when a supplement is generated.
Reproduce the new response, human review and question trace and add the
new independently retained session to an updated coverage index before
counting the newly selected references as part of the retained coverage.
No source access, external distribution, answered question, source truth
or action is authorized by the continuation plan.

## Append newly returned continuation sessions without rewriting history

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-continuation-append --help
```

Supply the exact prior coverage index and digest, prior coverage report
digest, continuation specification path and digest, and independent
continuation plan digest. For each explicitly returned supplement,
supply a complete new session binding (the same ten fields accepted
by the original coverage index). The binding must refer to the exact
prepared supplement and selection. Provide new bindings in continuation
ordinal order; some prepared supplements may remain pending.

Preview/export/verify produces a new private package containing the
new append-only coverage index, the combined coverage report, the
append reconciliation report and a receipt. The previous index and
every prior session remain unchanged. No pending supplement is
counted as selected. New source membership counts are reconciled
against the exact prior membership history. The new index can be
used in later coverage and continuation operations.

The new coverage index contains private absolute source paths. Do
not share the package with an external AI client. This is sequential
local source reproduction, not an atomic snapshot, and does not
establish source truth, answered questions, or permission to act.

## Initialize the next human review session from the returned supplement

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-continuation-session --help
```

Once a continuation supplement has a separately retained clarification
response, use this route to avoid re-entering the full original
source roster. Supply the original coverage index and digest, coverage
report digest, continuation specification path and digest, plan
digest, continuation ordinal, exact private selection path, supplement
path, and exact returned clarification response path and logical digest.
The command reproduces the prior coverage and plan, verifies the
prepared selection/supplement bytes, and reconciles the returned
response against the original packet. It inherits only the immutable
original request and batch bindings into a new private session.
No human claim disposition or association transfers to that session.

Preview/export/verify retains the new independent session descriptor
and receipt. Use the existing clarification session operations to
author the fresh human review and trace. Then append that new exact
session using the continuation-append route. No prepared or returned
supplement is automatically counted as a completed reviewed session.

## Resume a partially reconciled continuation

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-continuation-resume --help
```

If only some prepared supplements had returned at the first append,
retain the original baseline coverage index and the current index from
the append package. The resume route takes both exact indices and
independent coverage digests, the original continuation specification
and plan digests, and the newly returned session bindings. The current
index must retain the exact baseline prefix and contain only returns
from this same continuation plan after that prefix. Interleaved
unrelated sessions are refused rather than attributed to the plan.

Newly supplied returns must be previously pending supplements, in
continuation ordinal order within that operation. Across operations,
the actual retained arrival order is preserved: a packet with a lower
ordinal can return after a higher ordinal. The route independently
reconciles all prior and new returns against the original plan, checks
that no already selected membership changes, and writes a new private
index, coverage, resume report and receipt. Neither original index is
modified. Pending supplements remain uncounted. No source truth,
question resolution or permission to act follows from this report.

## Inspect the status of an outstanding continuation

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-continuation-status --help
```

With the baseline index and coverage digest, original continuation
specification and plan digests, optionally supply all three current
index bindings. Without a current index the status is the initial
prepared state. With a current index, the exact baseline prefix and
each retained continuation return are reproduced. The report lists
prepared supplements without retained sessions separately from
reconciled supplements; preparation does not establish transmission.

The private report preserves continuation ordinal order for the
prepared roster and actual arrival order for the reconciled sessions.
It includes exact pending membership and byte counts, unselected
memberships outside the plan, and remaining session capacity. A
capacity shortfall is exposed rather than hidden. Preview/export/
verify does not create a new session or alter either index.

## Coordinate several disjoint continuation plans

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-continuation-portfolio --help
```

Two to eight independently prepared plans can be inspected together
when they share the exact same baseline coverage and frozen original
request. Supply each explicit plan specification path, specification
byte digest and continuation report digest with --plan. The portfolio
refuses any exact source membership reserved by two plans, even when
neither supplement has returned. It also refuses preparation beyond
the remaining retained-session capacity. Reservations are logical
local selections, not access grants, dispatch or transmission.

The read-only preview/export/verify report records planned and
reconciled supplement counts, pending source memberships and bytes,
and exact retained arrival order across all plans. The optional
current coverage index must preserve the baseline binding prefix
and contain only exact returns from those plans. Unrelated or
unprepared returns are refused.

Pending-preview/export/verify takes the independent current portfolio
digest, explicit plan ordinal and supplement ordinal. It reproduces
the standard compatible supplement and refuses a supplement which
already has a retained session. Pending-selection-preview/export/
verify can retain the corresponding private selection separately for
the coordinator. The payload is not automatically sent. Private
selections and portfolio metadata must stay local.

Append-preview/export/verify takes the exact previous portfolio
digest and explicit new session bindings. Returns may interleave
across plans in the declared retained arrival order. The new private
package contains a new coverage index, combined coverage, portfolio,
transition report and receipt. The previous index and existing
session prefix remain unchanged. No pending reservation counts as
selected until an exact retained session is reconciled. This is
sequential local reproduction, not an atomic snapshot, verified
transmission, a finding of source truth or a permission to act.

### Offline portfolio dashboard and audit tables

Use dashboard-preview/export/verify on the portfolio route with the
same exact baseline, plan and optional current bindings and explicit
--max-package-bytes (64 KiB to 112 MiB). Each operation reproduces
the original sources, then exports the canonical private portfolio,
a static HTML dashboard, supplements CSV, reserved source membership
CSV, retained arrival CSV, and exact file receipt. Open the HTML
locally to see the pending roster, retained order, capacity and
individual plan memberships. The CSV cells contain only exact
digests, fixed categorical labels, ordinals and counts; no formula-
prefixed untrusted text is accepted. No browser scripts or network
resources are included. The receipt and total package budget cover
all artifacts; nothing is silently truncated.

These outputs are local coordinator artifacts. Although they omit
source paths, proposal text and human reason text, the stable private
identifiers and exact original memberships remain sensitive. They
are not anonymous or authorized for sharing with an external party.

## Portable handoff of multiple pending supplements

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff --help
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-returns --help
```

The coordinator uses the existing exact baseline, optional current
coverage and plan bindings, plus the independent portfolio digest.
Select one to ten explicitly pending jobs with --job PLAN_ORDINAL
SUPPLEMENT_ORDINAL SUPPLEMENT_SHA256 in portfolio order. Already
reconciled jobs, duplicate jobs and stale digests are refused. Choose
existing_context to omit original packets when the recipient already
has them, or include_original_packets to include each exact original
packet once. The category_only disclosure mode refuses an exact
subject packet or exact source supplement. retain_existing_disclosure
preserves the original disclosure modes without expanding either.
Supply an explicit total package limit (16 KiB to 16 MiB).

Preview/export/verify yields one fixed instruction file, a manifest,
a supplement and blank response template for each selected job, and
optional deduplicated original packet files. The manifest contains
opaque packet/supplement identities, fixed file names, byte counts
and byte digests, but not the private portfolio or source mapping.
This is not anonymization; independently authorize any disclosure.
The instructions do not guarantee AI compliance. No provider is
contacted and no transmission is claimed.

A recipient can independently inspect the exact package using its
manifest digest and, in existing_context mode, the original packets
with --original-packet PATH SHA256 in manifest order. No coordinator
coverage indices or local paths are needed. The recipient must use
the matching original packet and supplement for each job and return
a separate raw JSON declaration per job.

The returns route imports explicit --return JOB_ORDINAL RAW_PATH
RAW_BYTES_SHA256 bindings in manifest order. It retains original
raw bytes, the canonical declaration and the standard clarification
response separately in a new private package. Missing jobs remain
missing, not filled with not_reviewed declarations. The standard
response reports can be used with the existing continuation-session
route and exact private selections, followed by new human review
and question trace. A valid raw response is not a completed human
review or reconciled coverage session. No original file is modified.

### Inspect or resume an archived return package

The returns route's inspect operation needs the exact original
handoff, independently available packet context if applicable, and
--previous-returns PATH and --previous-returns-sha256. The original
raw input paths are no longer required: all retained raw bytes,
canonical declarations and response reports are independently
reproduced from the archive and compared byte for byte.

Use resume-preview/export/verify with the same prior archive
bindings and explicit new --return bindings for previously missing
jobs. The new private archive retains every previous response file
and job row unchanged, adds the newly returned jobs in manifest
order, and records the remaining missing population. A lower
ordinal may arrive after a higher one. Already retained jobs cannot
be replaced and the previous archive is not modified. Return
retention still does not establish human review or source coverage.

## Convert returned handoff jobs into fresh private human review sessions

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-queue --help
```

Supply the exact original portfolio baseline, plan bindings and optional
current coverage index, the independent current portfolio digest, the
portable handoff and its digest, and the private raw return archive and
its digest. Supply the original packet bindings if the handoff used
existing-context mode. The operator reproduces the portable archive and
local original sources separately; independently supplied packet files
must not overlap the private coordinator source population.

Preview/export/verify produces a private queue containing the entire
original job roster. It distinguishes missing returns, ready untrusted
returns, retained sessions matching an archived response, retained
sessions without an archived return, and retained sessions whose exact
response differs. A different return cannot replace a reconciled session.
No missing return implies that a supplement was not transmitted.

Use candidates with --show-private-json to obtain the exact ready row
digests. Select explicit job ordinals, row digests, fresh review IDs,
reviewer labels and declared dates via selection-preview/export/verify.
Only ready rows can be selected. No prior human review state transfers.

Package-preview/export/verify requires the same absolute destination
directory at preview and export, because session descriptors bind the
new local files by absolute path. Provide the exact retained selection
and a 64 KiB to 128 MiB package byte limit. The package contains
separate private selection, supplement, standard response, session
descriptor, private intake and blank declaration files for each chosen
job, plus the queue, selection and independent receipt. The package is
private and location-bound; do not move it after creating it. Keep the
original prepared package unchanged and author subsequent review
artifacts at disjoint paths. The review queue and receipt are snapshots
of the supplied current portfolio, not locks preventing simultaneous
review on another machine. Reproduce current coverage before append.

Use the existing session review/worksheet operations with the session
and declaration digests in the receipt. Then retain a human declaration,
reason index, review and trace and append through the portfolio route.
This command neither performs human review nor modifies coverage.

### Inspect retained human review progress

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-progress --help
```

Use the original preparation-time portfolio and archive bindings,
the exact review selection, original prepared package location and
digest, and the same package byte limit. The prepared files are
reproduced before any human dispositions are counted. The optional
--review bindings identify a job ordinal, independently retained
human declaration path and byte digest, private reason-index path
and byte digest, and exact human review report digest.

Write human declaration and reason artifacts separately from the
immutable prepared directory. A missing review binding is not evidence
of no review elsewhere. The report distinguishes absent bindings,
retained zero-claim reviews, wholly unreviewed declarations, partial
dispositions and nonempty fully dispositioned declarations. Counts
include all prepared claims and citations, even absent bindings.
Trace authoring inputs can be available before all dispositions are
declared; this is not a finding of readiness to act.

Reviewer ID, label and date must match the original explicit assignment.
Shared reason paths must retain the identical digest. The output
contains only private identifiers, exact declared states and counts,
not proposal text, reason text or source paths. It changes no review
or coverage state and does not authenticate the reviewer or verify
the meaning of any disposition.

### Author exact per-job traces and retain new session bindings

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-batch --help
```

Use the same preparation-time portfolio, archive, review selection,
prepared package and independently retained human review bindings as
the progress route. Supply the exact progress digest. Candidates with
--show-private-json lists the same-item reviewed claim citation overlap
for each retained review, and binds both the progress row and candidate
population digests. Overlap is not a semantic recommendation.

Select explicit --job JOB PROGRESS_ROW_SHA256 CANDIDATE_POPULATION_SHA256
triples, then optional --association JOB QUESTION QUESTION_ROW CLAIM
REVIEWED_CLAIM_ROW STATE rows. Selecting a job without associations
explicitly retains an empty association list. No automatic association
is inferred. The selection is reproduced and independently pinned
before a package can be retained.

Package-preview/export/verify requires the same absolute destination
and a 64 KiB to 128 MiB package byte limit. It includes the batch trace
report, selection, independent trace specification and trace report
for each chosen job, private new session bindings and a receipt.
Each new session binding has the existing ten exact fields, including
the original prepared session and the newly retained trace specification.
The bindings are not a complete coverage index and do not imply that
a question is answered. Reproduce the latest portfolio and explicitly
append appropriate session bindings through its append route. Do not
move or share the location-bound private trace package.

### Reconcile selected traced jobs against the independently latest portfolio

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-reconcile --help
```

Supply the same preparation-time portfolio and review package
bindings used for batch trace export, the trace selection and
immutable trace package digests and location, and the original
trace package byte limit. Supply the latest portfolio digest and,
if it has advanced, all three latest coverage index bindings.
Preparation-time and latest bindings are deliberately separate.

Preview and candidates distinguish still-pending traced sessions,
retained sessions with the same exact logical response/intake/review/
trace identities, and retained sessions with different identities.
No retained session is replaced. A retained matching logical result
does not authenticate its original local path or reviewer.

Select still-pending jobs using exact status row digests. The order
of --job entries is the explicitly declared new retained arrival
order and need not equal manifest order. Selection-preview/export/
verify pins that order to the exact latest portfolio. If the
portfolio advances, reproduce status and author a fresh selection;
the old selection is refused instead of silently filtering jobs.

Package-preview/export/verify independently reproduces the immutable
trace package and the selected current/new source-bound sessions.
It uses the existing portfolio append operation to validate the
transition, and verifies the exact selected supplement, response,
review and trace identities and arrival order. The new private
directory includes the normal portfolio append artifacts, original
selected status, append selection, and reconciliation receipt.
Neither old index nor either prepared package is modified. No
automated association or authority to act is conferred. As with all
coverage operations, sequential source checks do not establish an
atomic snapshot or protect against concurrent updates elsewhere.
