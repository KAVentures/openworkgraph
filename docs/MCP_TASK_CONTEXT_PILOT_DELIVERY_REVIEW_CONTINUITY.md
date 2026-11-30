# Delivery review continuity across revised worklists

The [unified implementation review worklist](MCP_TASK_CONTEXT_PILOT_DELIVERY_REVIEW_WORKLIST.md)
joins an immutable delivery action queue with its original independently
retained intake or feedback history. This tool compares **distinct original
delivery reviews of the same frozen suite**.

A change in a delivery review can create new action IDs, remove an action,
or alter a declared assignment. None of those changes alone resolves an
earlier independent review requirement. This tool retains all supplied
original worklists and their exact action correspondence.

## Preserve reproducible original snapshots

Each snapshot requires the complete original review artifacts and all the
independently retained pins used by the worklist module. Keep the original
worklist report digest, not only its bundle digest.

If an original workspace inventory or operational evidence has changed,
retain a separately reproducible original snapshot of that evidence.
An old report without its original evidence is not sufficient. Unchanged
original artifacts can be shared across snapshots. This is not a storage
snapshot or an automatic versioning service.

The module accepts two to twelve distinct original delivery reviews,
in explicitly declared nondecreasing date order. Same-day reviews are
permitted, using the supplied order. Dates and ordering are declarations,
not trusted timestamps. Every snapshot must use the exact same frozen
suite. Changes to the suite itself require separate evaluation. For
multiple feedback observations on one immutable queue, use the original
[feedback history](MCP_TASK_CONTEXT_PILOT_DELIVERY_FEEDBACK_HISTORY.md).

## Create the private local index

The index has format
`openworkgraph.task-context-delivery-review-continuity-local-index.v1`
and a `snapshots` array. Every snapshot object contains exactly the fields
below. All paths are canonical absolute local paths. Every digest is the
original independently retained SHA-256, not a newly invented pin.

| Field | Meaning |
| --- | --- |
| snapshot_id | Unique local identifier |
| as_of | Original worklist declared inspection date |
| mode | intake or history |
| queue_as_of | Original action queue declared date |
| members | Original review-ready member directory |
| suite | Original frozen suite JSON |
| enrollment_spec | Original enrollment specification |
| evidence_spec | Original context evidence specification |
| context_plan | Original context selection plan |
| request_plan | Original prepared request plan |
| enrollment_plan | Original enrollment plan |
| pins | Original lineage pins |
| artifacts | Original retained artifacts directory |
| contexts | Original contexts directory |
| instruction | Original approved instruction file |
| requests | Original prepared requests directory |
| sources | Original retained source directory |
| policies | Original delivery policies |
| delivery_plan | Original delivery plan |
| delivery_plan_sha256 | Independent delivery plan digest |
| review_inputs | Original delivery review inputs |
| closure_index | Original receipt closure index |
| operational_evidence | Original operational evidence directory |
| delivery_review_sha256 | Independent delivery review digest |
| action_template | Original action template |
| action_template_sha256 | Independent action template digest |
| declarations | Original assignment declarations |
| declarations_sha256 | Independent assignment digest |
| submissions | Original submitted evidence directory |
| queue_sha256 | Independent action queue digest |
| feedback_basis_sha256 | Independent intake or history report digest |
| worklist_sha256 | Independent worklist report digest |
| intake_index | Original intake index, or null in history mode |
| intake_index_sha256 | Original intake index digest, or null in history mode |
| history_index | Original feedback history index, or null in intake mode |
| history_spec | Original feedback history specification, or null in intake mode |
| history_spec_sha256 | Original history specification digest, or null in intake mode |

The original worklist CLI documentation describes the corresponding
original artifacts and command arguments. Keep the private index
separate from any output directory.

## Freeze the declared continuity basis

```sh
python -m evals.task_context_pilot_delivery_review_continuity specification \
  --snapshot-index private/continuity-index.json \
  --output private/continuity-specification.json --confirm-local
```

This command recomputes all original worklists before retaining the
canonical continuity specification. The specification binds their order,
original delivery plan and review digests, original queues, original
feedback basis and exact worklist report digests.

Retain the printed specification digest independently. If any original
review no longer reproduces, investigate the missing or changed evidence
instead of omitting the earlier review or relaxing its digest.

## Export and verify

```sh
python -m evals.task_context_pilot_delivery_review_continuity export \
  --snapshot-index private/continuity-index.json \
  --continuity-spec private/continuity-specification.json \
  --continuity-spec-sha256 "$CONTINUITY_SPEC_PIN" \
  --bundle private-continuity --confirm-local
```

The new exclusive output directory must be disjoint from all original
artifacts, evidence directories and index paths. It contains:

| File | Purpose |
| --- | --- |
| continuity.json | Exact private action correspondence, retained observations, original references and review steps |
| continuity.html | Offline static ordinal-only human-readable continuity report |
| continuity-receipt.json | Exact canonical JSON and HTML byte digests |

Open the HTML locally. Retain the printed bundle digest independently.
To reproduce it, repeat the same command using verify and
`--bundle-sha256 "$CONTINUITY_BUNDLE_PIN"`.

The module checks the original attempt inventories before and after the
review. It does not provide an atomic filesystem snapshot or protect
against an adversarial concurrent file editor. Preserve immutable original
artifacts during review. Large retained populations that exceed the
observation or JSON byte budget are refused rather than silently truncated.

## Interpret exact correspondence

An action corresponds across reviews **only** when the complete original
action payload, original member ID and source are canonically identical.
The original review-bound action IDs remain distinct and are retained.
The tool does not infer a semantic match, changed target, or equivalent
operational obligation from partial similarity. A changed payload is a
separate action, even if a human could subsequently establish a relationship.

Every exact action payload in the supplied history is classified as:

- exact_action_still_present: present in the current review and at least
  one earlier review.
- earlier_action_not_in_current_review: present earlier but absent from
  the current original worklist. Independent reconciliation is required.
- new_in_current_review: first appears in the current review.

Each timeline preserves present and absent observations, original action
IDs, declared owners, reviewers, assignment states, deadlines, submission
digests, feedback states and note digests. An exact payload that disappears
and later reappears is explicitly identified. Assignment and submission
changes remain visible; nothing is transferred to a new original review.

Earlier original failures and retained adverse reviewer feedback remain
review items even when the new original review is favorable. The current
original delivery disposition is preserved exactly, not overwritten.
The continuity report is an additional independent reconciliation
worklist, not a substitute for any underlying review.

The tool does not establish historical completeness. If a snapshot uses
current-intake-only evidence, earlier adverse feedback outside that basis
may not have been retained. Prefer the original complete feedback history
where available.

## Privacy and limitations

The JSON contains sensitive exact original identifiers, declared reviewer
identities, and evidence references. The HTML omits those identifiers and
raw evidence, but counts and ordinal rows can still be sensitive.
Keep both private. No transmission, identity verification, authorization,
external ticket creation, retry, source mutation or deployment occurs.

No original action is marked resolved. No assignment, reviewer feedback,
permission, or approval is carried into a successor queue automatically.
Actual corrective work and independent review remain outside this tool.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_review_continuity.py \
  tests/test_task_context_pilot_delivery_review_worklist.py
```

Tests cover exact and nonmatching action payloads, vanished original failures
and retained reviewer blockers, reappearance, assignment changes, same-day
order, independent pins, immutable suite scope, original action population
integrity, privacy-minimized HTML, actual revised operational review
recomputation and local index export.
