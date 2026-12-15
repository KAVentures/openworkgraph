# From retained advisory history to bounded private AI context

This workflow extends the advisory workbench operator journey without
adding another proprietary agent runtime. It complements, rather than
replaces, the existing raw evidence retrieval and reviewed deployment
paths. It deals only with verified categorical advisory status, not
the complete business-work capture population.

## 1. Retain the source

Retain the original independently verified workbench, portfolio
indexes, status indexes, status bundles and ordered timeline bundle.
Keep every independent digest and original private source artifact.
Do not hand-edit a retained index in place.

## 2. Inspect a compact page

Use the evidence query command to filter packet, transition or round
observations. Choose exact packet and snapshot ranges, page limits,
and any applicable change filter. Inspect the coverage fields rather
than assuming an empty or small page means a complete history.
Follow the cursor only with the same exact query and timeline pins.

## 3. Locate source material

For an observation requiring human inspection, use the evidence
locator with the independent page digest, identical query arguments
and one row ordinal. Use the private-path display only in a local
operator environment. A logical artifact digest is not a raw file
digest, credential or permission to expose the underlying evidence.

## 4. Prepare several queries at once

Create a private canonical context plan containing explicitly selected
queries. Preview and export a bounded context bundle. The receipt
contains every declared query, even those not emitted because of the
aggregate budget. It keeps matching, excluded, omitted-prefix,
returned and remaining populations separate.

## 5. Continue without repeating completed queries

Use the context resume command to derive the next plan from the
independently verified earlier bundle. Retain both plans and bundles.
Continue only as needed and under explicit new aggregate limits.
Do not infer that an exported page was actually read or used.

## 6. Reconcile retained coverage

Use the context chain command to verify the exact ordered population
of context plans and bundles, and produce a cumulative coverage
report. A valid partial chain retains its next cursors. No stage can
silently skip or repeat a query range. An earlier omitted prefix
remains visible even after all later ranges are complete.

The report measures the actual serialized bytes of the emitted
context files and their receipts. It is not a claim that the compact
view is semantically equivalent to unrestricted raw retrieval or
that any model provider charges by those bytes.

## 7. External review remains separately controlled

Only an organization-authorized workflow may decide which artifacts
can be shared with a particular external AI client. This local tool
does not determine that permission, send prompts, authorize actions,
accept model conclusions as facts, or execute a deployment.
Actual pilot evaluation must independently measure quality, errors,
costs and successful outcomes against the native AI baseline.

## Focused acceptance

Run the following in a complete stacked checkout:

    python -m pytest -q tests/test_task_context_pilot_delivery_advisory_evidence_projection.py tests/test_task_context_pilot_delivery_advisory_evidence_query.py tests/test_task_context_pilot_delivery_advisory_evidence_locator.py tests/test_task_context_pilot_delivery_advisory_evidence_bundle_projection.py tests/test_task_context_pilot_delivery_advisory_evidence_bundle.py tests/test_task_context_pilot_delivery_advisory_evidence_resume.py tests/test_task_context_pilot_delivery_advisory_evidence_chain_projection.py tests/test_task_context_pilot_delivery_advisory_evidence_chain.py

This focused suite uses deterministic private retained fixtures. It
does not establish real customer demand, ROI, live provider operation
or commercial deployment readiness.
