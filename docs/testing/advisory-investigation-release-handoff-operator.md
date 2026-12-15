# Operate a local minimized release review

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_release_handoff_operator --help

All commands require the exact original retained release history and stage
roster, plus the retained chain report path and independent report digest.

First use preview-catalog to obtain row selectors for an explicit stage
number and page filename. Catalogs remain private. Export-catalog and
verify-catalog retain exact catalogs if needed.

Use preview, export and verify with repeated --release-select entries (stage,
page, row ordinal, row digest) and an explicit request byte budget.
Export writes two files into a new private directory: the minimized
release-review-request.json and private-custody.json. The latter must not
be shared with an external reviewer.

The request is not anonymized; numeric facts can remain sensitive.
A separate authorized disclosure decision is required before using it
outside the local environment. The operator never sends a request.

For a returned response, use preview-return, export-return and
verify-return with the exact --release-review-bundle directory and custody digest,
--release-response file and independent response byte digest. Original
chain sources and retained request bytes are reproduced. The returned
advice remains untrusted, with exact local references for human review.
