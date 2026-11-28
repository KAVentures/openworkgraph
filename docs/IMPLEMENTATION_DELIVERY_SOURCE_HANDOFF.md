# Source outcome evidence handoff for prospective implementation studies (#1663)

This is the connection between the existing project source-check workflow and the prospective delivery study. It does not create a new source reader, a new project database, or an automatic outcome grader. The project/source owner still performs the existing authorized reads and retained-document reconciliation. The study's independent reviewers still apply the frozen rubric, and the company separately controls any deployment approval.

## Use the existing source-check path first

1. In the existing project and confirmed process specification, select the exact previously observed record and terminal operation. The supported original provider operations are GitHub pull request merged, Stripe invoice paid, Stripe refund processor succeeded and Jira issue resolved.
2. Perform an explicitly authorized source check through the existing project controls. Preserve the downloaded original project source-check JSON exactly, including its original bytes. Its operation flag describes only the reported provider operation; it is not a claim that the agent caused it or that a customer/business objective was met.
3. In the existing project source cohort review, declare the complete case inventory, including cases with no source document. Include exact record/operation selections and the original source-check exports where available. Run retained local reconciliation. Download the private source cohort declaration and the resulting cohort review report. Independently retain the report's canonical review_sha256.
4. In the delivery-study coordinator, assign the completed review-pending attempt to the existing independent acceptance packet. Use the SHA-256 of the original project source-check export bytes as source_check_sha256, not the digest of a new inspection summary or the canonical pin of the cohort report. Keep the existing source_state_sha256 from the frozen study scope unchanged.

## Independent source evidence custodian

Open the prospective implementation pilot workbench and choose **Source outcome evidence custodian (unblinded)**. Use a separate authorized session from the independent blinded grader. The original source artifacts can reveal a company, project, source record, treatment or operational timing. Selecting this UI role does not authenticate identity, independence, authority or blinding.

Load the original blinded delivery reviewer packet with its independently retained canonical packet pin. Select the exact opaque blind item. Provide:

- Original project source-check JSON (exact original bytes).
- Original private source cohort declaration.
- Original retained source cohort review and its independently retained canonical review pin.
- Exact declared source cohort case ID matching the original export.
- Optionally the original frozen source-state receipt, but only when that receipt is the exact frozen source-state artifact pinned in this acceptance item. Do not change the study's existing frozen source artifact to enable this optional comparison.

The local browser verifies the byte hash of the original source export against both the acceptance packet and the declared cohort case. It verifies the complete cohort declaration's canonical hash, exact ordered case and document inventory, status counts, retained reference flags, project/idea/specification and declared run lineage, the original receipt's record and operation scope, and the independently retained cohort pin. Duplicates, conflicting status/authority claims, wrong-record substitutions, source-byte substitutions and inconsistent counts are refused. The existing reconciliation report is still an unsigned retained artifact: the browser does not prove its origin or rerun the source check against the live provider.

The result displays one of three source evidence dispositions:

- **Expected provider operation reported**: the exact retained source receipt reports the expected operation and the supplied retained review has no local-reference flag.
- **Expected provider operation not established**: the retained operation receipt did not establish the operation. This is not a proven failed business outcome.
- **Retained local reference needs review**: the retained source review flags a changed/stale local association. Even a positive historical operation report remains explicitly flagged.

The full declared cohort counts (including missing original documents) remain visible. Missing original source checks cannot be replaced with a report or invented pin; leave that acceptance item unresolved using the existing delivery review workflow.

## Optional baseline state comparison

If the existing frozen source-state artifact is exactly an original current-source-state receipt, the custodian can compare it against the retained post-state operation receipt. Original bytes must match the existing frozen source_state_sha256 pin. Provider, source type, exact record and timezone-aware read timestamps must agree for a meaningful comparison; timestamps are compared without losing sub-millisecond precision. The comparison distinguishes an earlier nonexpected state, an earlier already-expected state, a baseline not earlier than the post-state read, a different source record/type, an unavailable baseline, and an unestablished post state.

An earlier different reported state is not proof of an agent-caused transition, of when the operation occurred, or of a business outcome. The code does not establish that the earlier read preceded the specific attempt. An earlier already-expected state cannot by itself support execution success. A broader frozen source-state artifact may not be a current-state receipt; in that case omit this optional comparison rather than altering the original frozen artifact.

## Minimized receipt and data handling

Download the minimized inspection receipt only if authorized. It is bound to the exact existing blinded packet and item; it contains the source-check byte hash, report canonical and file hashes, declaration byte hash, selected declaration row digest, frozen source-state pin, provider operation type and limited dispositions/counts. It omits original project/record/run identifiers, original content and read timestamps. The retained operation type, digests and statuses can still be sensitive and may reveal treatment; the export confers no sharing authority.

Do not use the minimized inspection receipt as a replacement for the original source-check artifact or as an automatic grade. Independent source-outcome grading, authorization review, exception and rollback review, and company deployment approval continue through the existing process. Neither a matching pin nor a consistent retained cohort proves source authenticity, current state, business success or causation.

All inspection inputs are processed in the browser with WebCrypto, strict bounded JSON parsing and explicit confirmation. No new data endpoint or provider request is made. Clearing selections or changing roles clears the mounted state. Previously exported artifacts remain under the user's control.

## Verification

Run the focused Node test suite:

    node --test tests/js/implementation_delivery_source_inspection.test.mjs

The existing static module allowlist regression covers the new browser modules. The existing production dashboard study regression exercises source-custodian selection, original source and cohort handoff, baseline comparison, mismatch refusal, clearing and separation from the blinded grader. Synthetic fixtures do not establish an actual live source read, real customer acceptance, or end-to-end business success.
