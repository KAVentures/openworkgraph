# Explicit local acceptance revisions

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator --help

Select mixed- or release-prefixed commands and supply exact retained
evidence. Optionally provide all previous acceptance declaration and
report custody arguments. Without these, the comparison base is the
ordinary pending acceptance template evaluated against current evidence;
it is not claimed to be a previously retained report.

Preview-base supplies the original declaration, exact per-task
preconditions and original evidence digest. Author a canonical patch
using acceptance_patch.edit and acceptance_patch.patch, or their
documented JSON field names. Every edit binds the original task,
task evidence, reviewer label and exact previous declaration digest.
Every changed decision requires an explicit private reason. A withdrawal
to pending is explicit, with null decision metadata and a reason retained
in the original patch. Declared revision dates must not move backwards
relative to the existing declarations.

The operator reproduces the previous acceptance and evaluates the complete
new declaration with the shared acceptance evaluator. Its impact report
distinguishes directly edited rows, unedited descendant disposition
changes and unedited predecessor-gap changes. A dependent declaration
may remain accept_declared_evidence yet no longer have reconciled local
acceptance after a predecessor is withdrawn.

Export writes a new private directory with the ordinary acceptance
declaration/report, patch and impact reports, and a receipt binding the
exact files. The ordinary report can be used in existing retained history
and version-stage tools. Previous files are not changed. The input
patch remains necessary for independent verification, including private
revision reasons. No reviewer identity, measurement truth, execution or
deployment approval is established.
