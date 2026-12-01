# Private advisory pilot: end-to-end operator journey

This is the local pilot workflow for testing whether an external AI can use
OWG evidence to produce useful, grounded advisory returns. It starts with
an existing exact, reviewed investigation scope. It is not a new agent
runtime, deployment approval workflow, or proof of customer ROI.

## Prerequisites and custody conventions

Use a consenting, authorized representative workflow population and the
existing investigation and exchange commands. Preserve coverage, exclusions,
exceptions and independent source digests. The evidence must already satisfy
the organization's retention and disclosure controls. No observed human
action or AI advice is authorization to perform an action.

Keep all artifacts in a private local directory. On POSIX, the directory
should have mode 0700 and retained files mode 0600. Use canonical absolute
paths and new output files/directories. Do not copy private artifacts to a
shared drive, provider or public issue without separate authorization.

The commands below use placeholders such as SPEC and SPEC_SHA. Substitute
actual local paths and independently retained digests. Do not use a file's
raw hash where the command requires its logical report digest. Canonical
declarations use their exact byte hash; generated logical reports use their
named digest field. The preview output gives the expected independent
digest for a subsequent explicitly confirmed export. Do not derive a
trusted expected digest from an already suspect artifact.

Each command supports --help. Use the fixed CLI:

    python -m evals.advisory_investigation commands

By default, the new authoring and package commands print only a digest.
Use --show-private-json only in a private terminal to inspect full results.
Avoid copying these results into public logs.

## Stage 1: retain exact selected evidence and advisory packets

Use the existing scope command to inspect a retained scope and verify its
exact source custody. The exchange workflow prepares the minimized advisory
packet and portable handoff. Review the selected evidence, the untrusted
content boundary, missing information and the applicable disclosure policy
before using any external client. Record separate scope and exchange logical
digests and retain the original sources. Do not substitute a generic summary
for the exact packet.

## Stage 2: author and freeze the pilot population

Start a source-index definition:

    python -m evals.advisory_investigation pilot-author template --kind source-index --confirm-local --show-private-json

Export the intentionally incomplete definition to a new file using its
template digest and the export-template operation. Fill in the declared
study ID, every selected case's scope/exchange path and digest, every arm's
explicit endpoint, model, completion token limit and replicate count.
No case or arm is selected automatically.

Preview the edited definition using its exact byte digest:

    python -m evals.advisory_investigation pilot-author preview --kind source-index --definition EDITED --definition-sha256 EDITED_SHA --confirm-local --show-private-json

Use export with --output SOURCE_INDEX and --expected-sha256 the predicted
canonical declaration digest. Then freeze via:

    python -m evals.advisory_investigation trials preview-freeze --source-index SOURCE_INDEX --source-index-sha256 SOURCE_INDEX_SHA --confirm-local --show-private-json

Use export-freeze with --output SPEC and the predicted specification byte
digest, then verify-freeze. It independently derives each exact case/arm
request without transmission.

Freeze the criteria and tariff definitions against the retained study before
collecting observations when feasible. The software cannot independently
establish preregistration chronology.

    python -m evals.advisory_investigation pilot-author template --kind criteria --specification SPEC --specification-sha256 SPEC_SHA --confirm-local --show-private-json

Repeat with --kind tariff-roster. Export and edit each definition, supply
explicit integer basis-point thresholds, timing limit and declared rates,
then preview/export the edited definitions. No threshold or tariff is
selected for you. Rates use integer currency microunits per million tokens.
An explicitly declared zero rate is not the same as missing usage.

## Stage 3: collect individually authorized local attempt receipts

Use the existing client preview/export and explicit approval workflow for
each intended case/arm attempt. Only the existing separately confirmed
client send operation may transmit. Inspect the exact request and applicable
company disclosure policy. Do not put credentials in the manifest, definition,
shell history or public logs. The new pilot authoring and package commands
never contact a provider or dispatch a batch.

Retain each result separately, including interrupted attempts and invalid
stages. Do not overwrite or silently retry an existing attempt. The frozen
case/arm/replicate population remains the denominator even if collection
stops early.

## Stage 4: account for every frozen slot

    python -m evals.advisory_investigation pilot-author template --kind attempt-index --specification SPEC --specification-sha256 SPEC_SHA --confirm-local --show-private-json

Replace each unanswered object with an explicit null (no retained attempt
in this declared roster) or the exact retained request directory/digest,
approval path/digest, result directory and optional independently retained
complete result digest. An unanswered object is invalid; null is an
explicit declaration and does not prove nontransmission.

Preview/export the canonical attempt index. Reproduce the original matrix:

    python -m evals.advisory_investigation trials preview --source-index SOURCE_INDEX --source-index-sha256 SOURCE_INDEX_SHA --specification SPEC --specification-sha256 SPEC_SHA --attempt-index ATTEMPTS --attempt-index-sha256 ATTEMPTS_SHA --confirm-local --show-private-json

Export with the predicted trial report logical digest and a fresh output.
Check frozen denominators, missing attempts, unpinned completions, duplicate
receipts and provider-declared usage missingness. Structural completion
does not establish advice correctness.

## Stage 5: obtain explicit human review

    python -m evals.advisory_investigation pilot-author template --kind selection --specification SPEC --specification-sha256 SPEC_SHA --trial-report MATRIX --trial-report-sha256 MATRIX_LOGICAL_SHA --confirm-local --show-private-json

Select explicitly among the eligible pinned-completed trials, provide a
private shuffle seed and bounded packet byte budget. Export the canonical
selection. Use trial-adjudication preview-prepare/export-prepare with the
original source roles; it creates a label-masked review packet, private
mapping and receipt. Supply only the permitted review packet to reviewers.
Never disclose the private mapping or seed to reviewers who should remain
masked. Text may reveal model or organizational identity; label omission
is not verified blinding.

Use the adjudication template operation for each declared reviewer. Retain
separate canonical declarations with explicit grounding, usefulness,
uncertainty and authorization-boundary judgments. Pending and cannot-assess
remain distinct. Do not fill missing judgments or infer consensus.

    python -m evals.advisory_investigation pilot-author template --kind reviewer-index --preparation-root PREPARATION --preparation-root-sha256 PREPARATION_LOGICAL_SHA --confirm-local --show-private-json

Fill in each reviewer declaration's exact path and byte digest. Preview and
export the canonical reviewer index. Run trial-agreement preview/export.
If needed, use trial-resolution to retain a separate explicit discrepancy
resolution declaration. It cannot erase original adverse reviewer counts.

## Stage 6: author the final source manifest

The following command requires all original sources. Optional resolution and
human disposition declarations can be added as extra path/digest pairs.
The manifest is not a script and never contains output destinations.

    python -m evals.advisory_investigation pilot-manifest author \
      --manifest-id pilot-review \
      --source-index SOURCE_INDEX SOURCE_INDEX_SHA \
      --specification SPEC SPEC_SHA \
      --attempt-index ATTEMPTS ATTEMPTS_SHA \
      --trial-report MATRIX MATRIX_LOGICAL_SHA \
      --selection SELECTION SELECTION_SHA \
      --preparation-root PREPARATION PREPARATION_LOGICAL_SHA \
      --reviewer-index REVIEWERS REVIEWERS_SHA \
      --agreement-report AGREEMENT AGREEMENT_LOGICAL_SHA \
      --criteria CRITERIA CRITERIA_SHA \
      --tariff-roster TARIFFS TARIFFS_SHA \
      --confirm-local --show-private-json

Use the same arguments with export, a fresh --output MANIFEST and the
predicted --expected-sha256 MANIFEST_SHA. Check the retained top-level roles:

    python -m evals.advisory_investigation pilot-manifest preflight --manifest MANIFEST --manifest-sha256 MANIFEST_SHA --confirm-local --show-private-json

A successful shallow preflight checks direct roles and cross-bindings only.
It does not reproduce all retained exchanges or attempts.

## Stage 7: reproduce and inspect one private package

    python -m evals.advisory_investigation pilot-package preview --manifest MANIFEST --manifest-sha256 MANIFEST_SHA --confirm-local --show-private-json

The package operation reproduces the original sources through the brief
operator. It does not contact a provider. Export with:

    python -m evals.advisory_investigation pilot-package export --manifest MANIFEST --manifest-sha256 MANIFEST_SHA --output-root NEW_PACKAGE --expected-sha256 PACKAGE_LOGICAL_SHA --confirm-local

Verify using the same arguments with verify instead of export. Open the
locally retained pilot-review.html only after verifying the package from
original sources. The HTML has no remote dependencies or active content.
The package contains private labels and digests, not an anonymized report.

For a faster check of an already trusted package's exact retained bytes:

    python -m evals.advisory_investigation pilot-package-inspect inspect --package-root NEW_PACKAGE --package-sha256 PACKAGE_LOGICAL_SHA --confirm-local --show-private-json

This does not independently establish source truth or HTML safety.
Use full package verify when fresh original custody is necessary.

## Stage 8: record explicit human disposition and compare snapshots

Use pilot-package-review preview-template with --manifest MANIFEST,
--manifest-sha256 MANIFEST_SHA, --package-root NEW_PACKAGE,
--package-root-sha256 PACKAGE_LOGICAL_SHA, --owner-label an explicit local
label and --confirm-local. Export-template creates one pending human
disposition per exact arm. Record an explicit declared owner, date and reason
for each nonpending disposition and retain the exact canonical declaration.

Use preview-revision with the original manifest/package arguments and
--disposition-declaration DECLARATION --disposition-declaration-sha256
DECLARATION_SHA. Export-revision requires a fresh output manifest and the
predicted revision logical digest. It replaces only the disposition source
binding; verify-revision reproduces the original sources and exact revision.
Use the reported new manifest byte digest for a new pilot-package export.
The original package and source manifest remain unchanged. No disposition
is deployment approval.

Compare two retained briefs using trial-brief-revision only under unchanged
study, criteria and tariff identities. Missing data, changed evidence,
and decreased adverse declaration counts need investigation. Cost scenario
changes do not establish actual bills or savings.

## Actual customer acceptance is still separate

Before claiming the P0 loop is delivered, independently demonstrate the
actual target AI client's setup and invocation, authorized evidence access,
held-out representative human-work examples, independent source-system
outcomes, and company-controlled skill approval. Compare native AI against
native AI plus OWG with comparable sources, human review and workflow
families. Retain adverse outcomes, missing telemetry, setup and maintenance
overhead. Measure implementation labor, time to usable skill, total cost
per quality-qualified successful outcome, intervention, errors and safety.

The advisory pilot toolchain assesses retained response and reviewer
evidence. Mocked CI demonstrates software behavior, not actual client
acceptance, representative customer evidence, ROI, product-market fit,
or production readiness. Do not bypass those separate acceptance gates.
