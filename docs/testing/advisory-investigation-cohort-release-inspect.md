# Inspect verified frozen release history

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_cohort_release_inspect --help

The commands accept the same original plan, cohort specification,
release roster and policy as the release history operator, plus the
exact retained release history path and independent report digest.

Select a release, group_release, case_release or case_transition view.
Use explicit group/case IDs, release range and (for case transitions)
a change category. The cursor JSON from a previous page is valid only
for that exact history and query. The original source reports are
independently reproduced before retrieval.

Preview prints the page digest, unless --show-private-json is explicitly
selected. Export and verify require the independent preview digest.
The output is private and no original retained path can be overwritten.
The data is not authority, independently verified chronology or actual ROI.
