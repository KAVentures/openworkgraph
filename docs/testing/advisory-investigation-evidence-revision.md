# Author a plan-bound evidence revision

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_evidence_patch_operator --help

Select mixed- or release-prefixed commands according to the original
review source. Supply the independently retained plan and, optionally,
all six prior evidence declaration, artifact index and report arguments.
Without prior evidence, the base is the ordinary empty evidence declaration.
Use preview-base with --show-private-json to obtain the exact private
base declaration and each task/slot digest precondition.

Author an explicit evidence patch with the original plan digest, base
declaration digest, task IDs and task digests, exact previous task
declaration digests, and only the changed artifact slots. Each changed slot
has its prior slot digest and new state, exact byte digest and byte count
(or null values for not_retained). Use patch.task_edit, patch.slot_edit
and patch.patch in the Python API. No new or removed task/slot identities
are permitted. A stale patch or no-op edit is refused.

Supply a canonical replacement index (replacement_index in the Python API)
mapping exactly the changed retained slots to new private absolute paths.
Unchanged retained slots keep their original registered paths. Removed
slots are not in the current index. The original source files are preserved.

Preview, export, and verify reproduce the original plan and prior evidence,
then independently verify every resulting retained artifact's exact bytes.
Export writes a new exclusive private directory containing the complete
ordinary evidence declaration, artifact index, evidence report, patch
report, fresh pending acceptance template and revision receipt.

The new ordinary evidence declaration/index/report can be used directly
with existing investigation acceptance, history and version-stage tools.
The index references original private artifact paths; it is not portable
without those files. Acceptance is never copied from a prior report.
No artifacts are executed and no measurement truth, approval or business
outcome is established.
