# Operate retained investigation history

The history index explicitly lists two to twelve ordered snapshots of one
frozen investigation plan. Each snapshot supplies the original evidence
declaration, artifact index and retained evidence report, with independent
pins, and optionally the original acceptance declaration and retained
acceptance report. Missing reports use null entries.

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_history_operator --help

Use the original retained investigation plan flags and pins. The
preview-index and export-index commands accept repeated --snapshot tuples:
ID DATE EVIDENCE_DECLARATION EVIDENCE_DECLARATION_PIN ARTIFACT_INDEX
ARTIFACT_INDEX_PIN EVIDENCE_REPORT EVIDENCE_REPORT_PIN
ACCEPTANCE_DECLARATION ACCEPTANCE_DECLARATION_PIN ACCEPTANCE_REPORT
ACCEPTANCE_REPORT_PIN. Use a dash for every field of a wholly absent
evidence or acceptance source.

Preview-index verifies the sources and emits a byte digest. Export-index
requires a new private destination and that independent digest. Preview,
export and verify use the retained history index and its independent pin.
All stage sources are reproduced; repeated exact source tuples may be reused
within one pass but a second independent pass verifies that they have not
changed during inspection.

Source paths cannot be reused with conflicting roles or pins. Repeated
exact retained references are allowed, as they do not represent distinct
attempts. Output paths are checked against the original plan, all retained
snapshot metadata and artifact files. The index contains private paths;
do not share it. The categorical report omits private notes and raw bytes.
No execution, actual chronology, business outcome or approval is inferred.
