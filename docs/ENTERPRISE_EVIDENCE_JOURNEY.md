# From published connector evidence to a local process log

Use this workflow when you need to connect events from several sources, review exceptions and retain an approved sample for local analysis.

1. **Check the source samples.** In the Gateway, select the exact publication revisions covered by the grants. Review the [quality policy and report](CONNECTOR_PUBLICATION_QUALITY.md). A passing result describes the selected sample only.
2. **Review how cases link.** Select the same publications in Reviewed cross-source cases. Preview the linkage and inspect unmatched or excluded rows. Review time zones and precision before drawing conclusions about event order. Tied timestamps and business dates may leave the order unknown.
3. **Investigate exceptions.** Build [conformance rules](CONNECTOR_LINKED_CONFORMANCE.md) from the linked activity catalog. Optionally save a [review queue](CONNECTOR_EXCEPTION_TRIAGE.md) and record a disposition. A [follow-up request](CONNECTOR_EXCEPTION_FOLLOWUPS.md) can track work without changing the source evidence. Reported completion does not verify remediation.
4. **Approve the intended disclosure.** Choose an ordinary source bundle for source events or a derived JSON or CSV export for a linked view. To reconstruct the linkage offline, use a [portable package](CONNECTOR_PORTABLE_LINKAGE.md). It contains all selected source rows, including rows excluded from the projection. Review that wider disclosure separately. Keep the original quality report bytes so numeric values survive verification.
5. **Verify and import.** In local Enterprise connector operations, select the [ordinary bundle](CONNECTOR_BUNDLE_IMPORT.md) or portable package. Verify manifests and any [quality report](CONNECTOR_QUALITY_VERIFIED_IMPORT.md). For portable linkage, review the reconstructed case namespace. Confirm origin and retention before approving the import.
6. **Check the receipt.** Compare the retained receipt with the reviewed scope and resulting process log. Use a new log when scope, policy or projection changes invalidate append compatibility.

Revisit the preview and approvals after a plan change. Offline digests cannot authenticate the sender or confirm a live grant. Revocation blocks live access and leaves previously downloaded copies subject to their own retention controls.

The integrated regression in [test_enterprise_evidence_journey.py](../tests/test_enterprise_evidence_journey.py) covers publication through local import. It also checks that saved-review and exception-queue deletion requests reach their specific handlers before the generic publication deletion route.
