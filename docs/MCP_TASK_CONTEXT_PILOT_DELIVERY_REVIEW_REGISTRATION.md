# Register verified worklist snapshots for continuity

The [delivery review continuity tool](MCP_TASK_CONTEXT_PILOT_DELIVERY_REVIEW_CONTINUITY.md)
recomputes original delivery reviews and their independently pinned worklists.
Its private local index contains many original artifact paths. This helper
records those paths directly from the original worklist arguments instead of
requiring operators to copy every field manually.

Registration does not create a workspace snapshot, authorize implementation,
or establish trusted chronology. It is local custody metadata.

## Record a verified worklist

Retain the original worklist bundle and its independent bundle digest.
Use the exact original worklist arguments, including the original queue,
intake or history inputs, and independently retained feedback basis digest.

For example, define ORIGINAL_WORKLIST_ARGS as the argument array previously
used with the worklist export command, excluding its output bundle path.
The same input arguments are supported in both intake and history mode.

```sh
python -m evals.task_context_pilot_delivery_review_registration record \
  "${ORIGINAL_WORKLIST_ARGS[@]}" \
  --snapshot-id review-001 \
  --worklist-bundle private-worklist \
  --worklist-bundle-sha256 "$WORKLIST_BUNDLE_PIN" \
  --output private/review-001-descriptor.json
```

Include the original --confirm-local flag. Use the actual original independent
digest, not a new digest copied from an unverified bundle. The command
recomputes the entire original worklist and verifies its exact saved bundle
bytes against that digest.

The descriptor records the original suite digest, worklist report and bundle
digests, original review and assignment pins, declared snapshot date, and
canonical absolute local artifact paths. It contains no claim of execution
authority. Its own independently retainable digest is printed.

In intake mode the declared snapshot date is the original inspection date.
In history mode it is the last original history inspection date. Registration
does not invent a new observation or use the system clock as a trusted date.

## Assemble an explicit ordered index

After retaining at least two distinct original delivery review descriptors:

```sh
python -m evals.task_context_pilot_delivery_review_registration assemble-index \
  --descriptor private/review-001-descriptor.json \
  --descriptor-sha256 "$FIRST_DESCRIPTOR_PIN" \
  --descriptor private/review-002-descriptor.json \
  --descriptor-sha256 "$SECOND_DESCRIPTOR_PIN" \
  --output private/continuity-index.json --confirm-local
```

Supply paths and pins in corresponding order. The helper accepts two to twelve
descriptors, requires exact canonical private bytes and independent digests,
and rejects duplicate original reviews, queues, worklists or snapshot IDs.
Declared dates cannot go backwards; same-day review order is explicit.

Every descriptor must declare the same frozen suite digest. The resulting
index is directly compatible with the original continuity tool. The index
digest is printed for separate retention.

Assembly checks descriptor custody but does not recompute the original
worklists again. It cannot certify that their artifacts still reproduce.
The original continuity specification and export commands must still be run;
they independently verify the full frozen suite and every original review.

## Preserve evidence

Keep each descriptor and original worklist bundle in private storage.
Do not overwrite earlier descriptor files or delete original evidence.
If a workspace inventory changes, retain the original reproducible artifacts
before changing it. Paths in a descriptor refer to original local custody;
they are not portable archives or copies of underlying data.

The helper performs no network request, model call, source write, review
approval, external distribution or deployment. Descriptor and index paths
are sensitive. Keep them separate from any externally shared presentation.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_review_registration.py \
  tests/test_task_context_pilot_delivery_review_continuity.py
```

Tests cover exact descriptor bytes, original independent pins, incompatible
basis modes, distinct review populations, declared order, canonical paths,
exclusive output, original index compatibility and registration from a real
recomputed original worklist bundle.
