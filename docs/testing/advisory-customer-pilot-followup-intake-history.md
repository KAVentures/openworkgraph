# Candidate intake history

The coordinator may receive updated reviewer returns for one frozen selection.
A new candidate intake is not a replacement for a prior candidate. Keep the
original return indexes, all return packages and their independent preview
digests. The history operator reopens every exact source and reproduces all
original candidate intake and review reports.

Use customer-pilot-followup-intake-history index-preview with the original
follow-up, original review and selection arguments, followed by two to eight
ordered --intake RETURN_INDEX INDEX_SHA256 DATE INTAKE_PACKAGE_SHA256 groups.
Use index-export to retain the canonical index bytes under their independent
preview digest. Each intake must bind the same original selection and original
review. Repeated exact intake identities are refused.

```sh
python -m evals.advisory_investigation customer-pilot-followup-intake-history --help
```

Preview, export or verify the history using the original coordinator arguments
and --history-index and --history-index-sha256. The report retains exact prior
and current intake states, candidate declaration states, return and note
digests, changes in due-state, withdrawal ordinals and declared date reversals.
Neither previous disputes nor prior submissions are silently cleared by a
missing, pending or newly favorable return.

All original inventory items and note counts reconcile. Missing returns remain
different from explicitly pending returns. No report authenticates dates,
identity or note truth, adopts any candidate, approves deployment, clears an
original gate, or authorizes external distribution. No original source is
modified or copied.
