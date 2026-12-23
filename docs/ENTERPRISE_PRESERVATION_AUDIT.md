# Enterprise predecessor preservation audit

Refs #1638 and #1572. This audit compares the behavior and test assertions of the 41 consolidated PRs and 13 divergent alternatives with the integrated code at `02a0a1d8`. The [preservation inventory tool](PR_PRESERVATION_INVENTORY.md) covers paths and ancestry only.

## Result

Five things were missing. All are restored with tests. Everything else is present or was replaced on purpose.

| Missing | From | Restored in |
| --- | --- | --- |
| A scheduled run is skipped while a historical window is unresolved. It had become a failure, so five due runs paused the schedule. | #1594 | `run_scheduled` in `server/enterprise_rest_feed.py`; `test_schedule_waits_for_historical_intent_without_counting_failures` |
| The quality report downloads with the server's exact bytes. The page rewrote the JSON, which can turn `1900000000.0` into `1900000000` and break the digest. | #1625 | `gateway/connector_publication_quality.html`; `connector_crosswalks.cjs` |
| The follow-up worklist downloads with the server's exact bytes. | #1629 | `gateway/connector_exception_triage.html`; `connector_crosswalks.cjs` |
| Test: real Gateway downloads are imported in a separate local dashboard browser, and the temporal panel closes when the plan changes. | #1625, #1629 | `connector_crosswalks.cjs` |
| Test: the browser runs an ordinary SQL window from the profile card. | #1575 | `enterprise_connectors.cjs` |

The old import test needed a workflow variable to pass files between two scripts. It now runs inside one script, so the workflow needs no change. That script starts a local dashboard on port 8787 because the local API accepts browser writes only from that port.

## Deliberate replacements to know about

- **Expired routine lease (#1573, #1604).** A new run used to replace it. Now an operator must reconcile it (#1621).
- **Follow-ups (#1629).** Reviewed packets (#1630) with deadlines and a worklist (#1808) replace per-item plans, and the reviewed packet lifecycle is kept: each step is recorded, and the same results are reachable with separate requests. The worklist export again names rule ID, evidence outcome, disposition, item revision and observation time. These parts of the #1629 contract did not carry over:
  - A request must be in progress before it can be reported complete.
  - One transaction cannot mix different transitions for different items.
  - Routes and action codes have new names.
- **Unattached quality data (#1610, #1613).** An empty `quality_review` still fails, now as `quality_report_integrity_failure`. Imports with a valid report became possible in #1617.
- **HubSpot row budget (#1585).** Versions outside the window count against a separate scan budget.
- **Worker history (#1577).** The history row keeps `outcome` for the lifecycle event and adds `receipt_outcome`.
- **Delete route order (#1625, #1629, #1630).** The test now sends requests and checks which handler answered, instead of inspecting the route list.

## Per-PR record

"Present" means no unexplained difference remains. "Extended" means later PRs added to the same behavior. Test names are files under `tests/`; `.cjs` files are under `tests/browser/`.

| PR | Unique behavior | Lives in | Covered by | Verdict |
| --- | --- | --- | --- | --- |
| #1573 | Customer REST feeds, atomic checkpoints, schedules, operations report | `server/enterprise_rest_feed.py`, `server/enterprise_connector_operations.py` | `test_enterprise_rest_feed.py`, `enterprise_connectors.cjs` | Extended; lease replacement changed by #1621 |
| #1574 | Google Workspace audit and OAuth renewal | `server/google_workspace_audit.py` | `test_google_workspace_audit.py` | Present |
| #1575 | PostgreSQL and SQLite feeds, schema pins | `server/enterprise_sql_feed.py` | `test_enterprise_sql_feed.py`, `enterprise_connectors.cjs` | Browser run restored |
| #1576 | Slack audit and channel feeds | `server/slack_native_feed.py` | `test_slack_native_feed.py` | Present |
| #1577 | Gateway jobs, scoped workers, receipts | `gateway/connector_jobs.py`, `server/enterprise_connector_worker.py` | `test_gateway_connector_jobs.py`, `test_enterprise_connector_worker.py` | Extended; history row changed |
| #1578 | Snapshots, disclosure grants, exports | `gateway/connector_event_publications.py`, `shared/connector_event_snapshot.py` | `test_connector_event_publications.py` | Extended with integrity and exclusion checks |
| #1579 | Salesforce field history | `server/salesforce_history_feed.py` | `test_salesforce_history_feed.py` | Present |
| #1580 | ServiceNow audit and creation feeds | `server/servicenow_operations_feed.py` | `test_servicenow_operations_feed.py` | Present |
| #1581 | SAP procurement evidence | `server/sap_procurement_feed.py` | `test_sap_procurement_feed.py` | Present |
| #1582 | Reviewed cross-source cases | `gateway/connector_case_review.py`, `shared/connector_case_projection.py` | `test_connector_case_review.py` | Present; projection now shared |
| #1583 | Private crosswalks, saved plans | `shared/connector_crosswalk.py`, `gateway/connector_review_plans.py` | `test_connector_crosswalks.py`, `connector_crosswalks.cjs` | Present |
| #1584 | Dataverse audit | `server/dataverse_audit_feed.py` | `test_dataverse_audit_feed.py` | Present |
| #1585 | HubSpot property history | `server/hubspot_history_feed.py` | `test_hubspot_history_feed.py` | Row budget changed |
| #1586 | Secret files, credential rotation | `server/enterprise_connector_secrets.py`, `server/enterprise_connector_rotation.py` | `test_enterprise_connector_credentials.py` | Present |
| #1587 | Worker deployment and readiness | `server/enterprise_connector_deployment.py` | `test_enterprise_connector_deployment.py` | Present |
| #1589 | Integration of #1573–#1587 | Modules above | Tests above | As above |
| #1591 | Databricks | `server/databricks_event_feed.py` | `test_databricks_event_feed.py` | Present |
| #1592 | Temporal review | `gateway/connector_temporal_review.py` | `test_connector_temporal_review.py` | Present |
| #1593 | Snowflake | `server/snowflake_event_feed.py` | `test_snowflake_event_feed.py` | Present |
| #1594 | Historical reconciliation | `server/enterprise_connector_history.py` | `test_enterprise_connector_history.py` | Schedule skip restored; rest extended |
| #1595 | NetSuite | `server/netsuite_event_feed.py` | `test_netsuite_event_feed.py` | Present |
| #1596 | Connector fleet | `gateway/connector_fleet.py` | `test_connector_fleet.py`, `connector_fleet.cjs` | Extended by #1619 |
| #1597 | Workday | `server/workday_raas_feed.py` | `test_workday_raas_feed.py` | Present |
| #1598 | Oracle Fusion | `server/oracle_fusion_procurement_feed.py` | `test_oracle_fusion_procurement_feed.py` | Present |
| #1600 | Batch crosswalk preparation | `server/enterprise_crosswalk_batch.py` | `test_enterprise_crosswalk_batch.py` | Extended |
| #1601 | BigQuery | `server/bigquery_event_feed.py` | `test_bigquery_event_feed.py` | Present |
| #1602 | Publication quality gates | `gateway/connector_publication_quality.py`, `shared/connector_quality_verification.py` | `test_connector_publication_quality.py` | Present; calculation now shared |
| #1603 | Reviewed ingestion tuning | `server/enterprise_ingestion_tuning.py` | `test_enterprise_ingestion_tuning.py` | Present |
| #1604 | Ingestion run history | `server/enterprise_ingestion_run_history.py` | `test_enterprise_ingestion_run_history.py` | Lease replacement changed by #1621 |
| #1605 | Conformance rules and worklist | `gateway/connector_linked_conformance.py` | `test_connector_linked_conformance.py`, `connector_crosswalks.cjs` | Present |
| #1606 | Source onboarding | `server/enterprise_source_onboarding.py` | `test_enterprise_source_onboarding.py` | Present |
| #1607 | Exception triage queues | `gateway/connector_exception_triage.py` | `test_connector_exception_triage.py` | Extended by follow-ups |
| #1608 | Retained integrity review | `server/enterprise_retained_integrity.py` | `test_enterprise_retained_integrity.py` | Present |
| #1609 | Zendesk | `server/zendesk_ticket_audit_feed.py` | `test_zendesk_ticket_audit_feed.py` | Present |
| #1610 | Verified bundle import | `shared/connector_bundle_import.py`, `server/enterprise_connector_bundle_import.py` | `test_connector_bundle_import.py`, `enterprise_connectors.cjs` | Extended; error code changed |
| #1611 | Committed coverage | `server/enterprise_ingestion_coverage.py` | `test_enterprise_ingestion_coverage.py` | Extended by #1615 |
| #1612 | Service levels and alerts | `server/enterprise_ingestion_service_levels.py` | `test_enterprise_ingestion_service_levels.py` | Extended by #1616 |
| #1613 | Portable reviewed linkage | `shared/connector_portable_linkage.py`, `gateway/connector_portable_linkage.py` | `test_connector_portable_linkage.py` | Extended; error code changed |
| #1614 | Case exclusions | `server/enterprise_case_exclusions.py` | `test_enterprise_case_exclusions.py` | Present |
| #1615 | History with all providers | `server/enterprise_connector_history.py` | `test_enterprise_connector_history.py` | Present |
| #1616 | Monitoring with recovery and coverage | `server/enterprise_ingestion_service_levels.py` | `test_enterprise_ingestion_service_levels.py` | Present |
| #1617 | Quality-verified import | `shared/connector_quality_verification.py` | `test_connector_quality_verified_import.py`, `test_connector_quality_verifier_pure.py` | Present |
| #1619 | Fleet for all providers, support export | `gateway/connector_fleet.py` | `test_connector_fleet.py`, `connector_fleet.cjs` | Present |
| #1620 | Reviewed catch-up queue | `server/enterprise_reviewed_catchup.py` | `test_enterprise_reviewed_catchup.py` | Present |
| #1621 | Routine intent reconciliation | `server/enterprise_routine_reconciliation.py` | `test_enterprise_routine_reconciliation.py` | Present |
| #1623 | Sixteen-provider integration | Modules above | Tests above | As above |
| #1624 | Quality and import integration | Modules above | Tests above | As above |
| #1625 | Evidence journey, exact report bytes, browser import | Quality page and case review page | `test_enterprise_evidence_journey.py`, `connector_crosswalks.cjs` | Bytes and browser import restored |
| #1627 | Conformance, temporal and triage integration | Modules above | Tests above | As above |
| #1629 | Per-item follow-ups, exact worklist bytes | `gateway/connector_exception_followups.py` | `test_connector_exception_followups.py`, `connector_crosswalks.cjs` | Replaced by #1630 and #1808; bytes and worklist fields restored |
| #1630 | Follow-up packets | `gateway/connector_exception_followups.py` | `test_connector_exception_followups.py` | Extended by #1808 |
| #1631 | Follow-up reassessment | `gateway/connector_followup_reassessment.py` | `test_connector_followup_reassessment.py` | Present |
| #1633 | Guided reassessment | `gateway/connector_guided_reassessment.py` | `test_connector_guided_reassessment.py` | Present |
| #1634 | Guided mapping | `gateway/connector_guided_reassessment.py` | `test_connector_guided_reassessment.py`, `test_connector_mapping_feasibility.py` | Extended by #1635 |

## Method

1. For each PR, take the original diff from its merge base to the source commit in #1638. Repeat for the closed PR head where it differs, and for the 13 divergent heads.
2. Find each added Python statement, or line in other files, that no longer appears in the same current file. This left 1,020 differences.
3. Repeat inside each function, counting repeats, to catch code that moved or lost a copy. Also look for removed code that came back. This left 340 and 5 differences.
4. Read the differences by hand. Search separately for lost error codes, limits, setting names and interface text.
5. Find the 38 old test functions that had changed or disappeared. Run 33 of them, with their variants, against a copy of the current code: 49 cases passed and 14 failed. Each failure was read:

| Failures | Reason |
| --- | --- |
| 3 | The old route-order tests call renamed builders |
| 2 | Expired lease now needs reconciliation |
| 4 | The operations report has more count fields, and the old test compared the whole set |
| 2 | Empty `quality_review` has a new error code |
| 1 | Worker history row has the new field |
| 2 | The old Google test depends on fixtures that changed; the current test has the same assertions |

The other five are #1629 follow-up tests for a module that was replaced. They were compared by reading against `test_connector_exception_followups.py`.

## Limits

- Matching text does not prove matching behavior when code around it changed. Reading and tests reduce that risk but do not remove it.
- Tests with unchanged text were not run at their old commits. They run in the current suite.
- The runs for this audit used SQLite and Chromium. PostgreSQL and the full suite are left to CI on the exact commit.
- No live provider was contacted. Provider behavior rests on synthetic fixtures.
- This record does not authorize retiring a PR or deleting a branch.
