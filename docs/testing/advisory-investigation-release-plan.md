# Plan investigations from explicitly reviewed release advice

The shared investigation plan accepts two source types: the existing mixed
human review, and an exact retained release human decision. No release
proposal is relabelled as a mixed proposal. Release-origin plans bind the
original release decision, return and declaration digests; mixed plans retain
their existing format and canonical output.

Only explicitly investigate-marked original proposals may be planned.
Release tasks cannot have a due date before their declared review date.
Existing task, dependency, artifact, numeric criterion, evidence and
independent acceptance rules remain unchanged.

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_release_plan_operator --help

The commands accept original release chain, request, response and declaration
custody and the retained release decision report. Plan, evidence and
acceptance support preview-template, export-template, preview, export and
verify. Use canonical human-authored declarations and independent digests.
Original investigation flags identify the original release source. New
release request flags use the --release-select, --release-review-bundle,
--release-response and --release-return-report names; follow-up plan,
evidence and acceptance flags use the --followup- prefix to keep the
original and follow-up source identities distinct.

The Python API uses investigation_operator.release_review_source with the
original five decision source arguments. Pass the tagged source as the first
element of the normal investigation plan arguments. Existing downstream
Python history and outcome operators can reuse the same plan arguments.
Release-origin history CLI arguments are not introduced here.

No source artifact is executed. No declared task, review label, numeric
criterion or acceptance is authorization, authenticated reviewer identity,
or proof of real-world implementation success.

Nested release-review source verification is bounded to three release levels
per call; the context-local depth counter is reset even on verification failure.
