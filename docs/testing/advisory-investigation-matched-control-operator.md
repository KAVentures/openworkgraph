# Operate a matched-control comparison over verified cohorts

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_matched_control_operator --help

Author a protocol from the frozen cohort specification and its independent
byte digest. Supply the control group, intervention group, explicit pairs,
minimum incremental improvement and explicit intervention criterion
requirement. Every case in the selected groups must appear exactly once.
Protocol preview/export is a declaration step and does not verify when
the protocol was created.

Use preview, export and verify with the original history operator plan
flags, retained cohort index, cohort report, protocol and independent pins.
The CLI accepts one original plan; the Python API accepts the original
cohort arguments, including an explicit mapping of multiple plan bases.

The operator recomputes all retained outcomes, verifies exact cohort report
bytes, independently evaluates the matched-control protocol and rechecks
source custody before emitting a new private report. A missing intervention
case remains missing, with the original pair denominator retained.

No provider request, real experiment, randomized assignment, statistical
inference, causal effect, business value, ROI or deployment permission is
established by these commands.
