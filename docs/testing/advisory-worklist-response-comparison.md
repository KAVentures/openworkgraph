# Compare multiple returns to one exact worklist packet

Use the same original retained worklist exchange for each manually submitted
or explicitly transmitted provider response. Retain the ordinary return
report for each response, including the original raw response bytes and
independent byte and logical report digests.

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_worklist_comparison_operator --help

The private canonical index contains the exact scope and exchange path/pin
pairs and two to eight explicitly ordered response entries. Each entry
contains a declared source label, the raw response path and byte digest,
and the retained return report path and logical digest. Use index() and
response_entry() in the operator Python API to author this exact shape.
Labels are operator declarations, not verified provider identity.

Preview reproduces the common exchange once per pass and applies the same
original return validator to every exact response. Each reproduced result
must match its separately retained original report and digest. A second
pass checks changes across the comparison population. Export/verify
require an independent report digest and use a separate private output.

The output keeps the full selected task population, categorical advice and
priority counts, per-source advice digests and pairwise agreement counts.
Raw advice prose, private source paths and original artifact bodies are
not copied. Identical response bytes are explicitly counted and must not
be interpreted as independent model evidence. The report does not rank
providers, establish semantic correctness, determine which advice should
be accepted, execute a task, or authorize distribution.
