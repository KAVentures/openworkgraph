# Join selected runtime findings with original source evidence

The existing runtime window comparison and selected source-review
workflow remain the original producers. This local handoff adds no
provider, runtime, telemetry store or approval workflow.

In a selected source review, recompute the full frozen case report and
open the existing source improvement panel. Explicitly freeze and
download the **private source review checkpoint**. It contains original
cohort and case evidence documents (including private source bytes)
and the minimized report. Keep it locally with an independently
retained checkpoint digest and the original runtime mapping and snapshot.
It cannot refresh current local associations or authenticate sources.

For a later comparison, retain the two original mappings and snapshots.
Prepare the selected runtime improvement context as before, then open
**Join selected runtime findings with exact source evidence**. Import
a private checkpoint using its independently retained digest. OWG
reconstructs the exact source report against the selected comparison
mapping and snapshot, verifies the complete original case population,
and refuses checkpoints outside the chosen target/window scope.
Retain at most one checkpoint per selected target/window. If a
checkpoint is not selected for inclusion, remove it before freezing.

Choose an explicit source disposition for both windows of each selected
target. A missing runtime snapshot cannot have a linked source review;
a retained snapshot with no selected source review is different from
a selected cohort with missing case evidence. Enter the reviewed
investigation focus for included checkpoints or an explicit missing
reason. Enter a reviewed opaque label, independent review digest and
declared UTC minute at or after the original comparison context and
retained source-export times.

The minimized joint handoff keeps the original selected runtime
metrics, lineage, source-cohort denominators, independent review
references, reported status/outcome/source transition partitions and
missing dispositions. It flags reuse of the same reviewed source record
or run digest across included cohorts without exporting those identifiers.
The full private checkpoint population remains local. The aggregate
private input budget is below 8 MiB; use a narrower selection rather
than truncating evidence. The final handoff is bounded to 1 MiB.

No source cohort is a representative sample. No source transition rate
difference or pooled success rate is computed, even when both windows
have selected source evidence. Reported transitions, reported outcomes,
actual execution, source truth, business success and causation are
different questions. Keep original human-work evidence and reviewed
proposal for the existing external-AI proposal revision contract.
No AI is called, workflow changed, deployment verified or approval granted.
Retain the final independent digest; exact revalidation requires the
original comparison, selected runtime context and private checkpoints.

```sh
node --test tests/js/implementation_delivery_skill_run_source.test.mjs tests/js/implementation_delivery_skill_runtime_comparison.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
```

Focused regression cases exercise checkpoint reconstruction and deterministic ordering,
missing case evidence, exact window/snapshot binding, duplicate source and run
reference warnings, empty or unavailable source reviews, complete selection,
and tamper rejection. These are synthetic inputs, not customer observations.

To resume a source review itself, select the exact original retained runtime
snapshot, clear any existing source draft after exporting it, and restore the
private checkpoint. This restores the frozen cohort and case evidence without
refreshing current source associations. Recompute the full report explicitly;
the exact unchanged inputs reproduce its original report digest.

The existing production browser regression now authors an intentionally
missing-evidence source cohort from the real isolated local runtime snapshot,
exports/restores the private checkpoint, recomputes the original digest,
then combines it with the selected runtime feedback and revalidates the joint
artifact. This fixture performs no source-provider read and claims no outcome.
