# Operate the verified private investigation workflow

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_operator --help

The commands are plan-preview-template, plan-export-template, plan-preview,
plan-export, plan-verify, and the same five operations with evidence- and
acceptance- prefixes. Every command uses the original retained mixed review
and human declaration flags and independent SHA-256 digests.

The plan template is an empty human-authored specification bound to the exact
retained human report. Add tasks using the planning helper functions, retain
a new canonical specification and independent byte digest, and preview or
export the plan report. Task declarations never authorize execution.

Use the evidence template for the exact retained plan. Declare missing or
retained required artifact slots. For each retained slot, include its exact
byte count and SHA-256 digest. Create a separate private canonical index
using artifact_entry(task_id, artifact_id, absolute_path) and
artifact_index(plan_report_pin, evidence_declaration_bytes_pin, entries).
The index must contain exactly the retained slots. It contains paths and
must not be distributed. Opaque artifact bytes are never executed.

The evidence commands verify the exact original plan and artifact bytes,
then derive categorical declared criterion dispositions. The acceptance
commands require the retained evidence report and exact original reviewer
declarations, with every original task represented.

Preview prints the independent digest; explicit --show-private-json
displays the local report or template. Export requires a new exclusive
private output and the exact preview digest. Verify recomputes original
sources and compares exact output bytes. No file is overwritten.

The workflow checks output boundaries and independently retained artifact
paths. It can be expensive because verification recomputes upstream
custody; it is an offline pilot reference path, not a latency claim.
A locally accepted evidence declaration is not verified measurement truth,
identity, production authorization, successful task execution or resolution
of an original action.
