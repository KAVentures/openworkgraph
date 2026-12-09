# Exact append-only follow-up revision review

An existing follow-up item identity is bound to the exact retained history.
When a new customer-pilot package is appended, the new inventory has new
item identities. The revision review links exact categorical subjects across
those inventories without transferring an earlier assignment, review note,
approval, or gate disposition.

## Retain both history indexes

The earlier index must contain two or more retained customer-pilot package
roots and their independently retained receipt digests. The later index must
preserve the entire earlier list in exactly the same order, with exactly the
same roots and package digests, then append one or more distinct packages.
The total is bounded at twelve. Changed old packages, replaced prefixes,
reordered entries, equal indexes and truncated histories are refused. Both
original follow-up previews must be independently retained.

## Preview and retain the revision

```sh
python -m evals.advisory_investigation customer-pilot-followup-revision preview \
  --earlier-index "$EARLIER_INDEX" --earlier-index-sha256 "$EARLIER_INDEX_PIN" \
  --later-index "$LATER_INDEX" --later-index-sha256 "$LATER_INDEX_PIN" \
  --earlier-followup-sha256 "$EARLIER_FOLLOWUP_PIN" \
  --later-followup-sha256 "$LATER_FOLLOWUP_PIN" --confirm-local
```

Use export or verify with the same arguments and --output and
--expected-sha256. The output must be outside all original package roots
and must not alias an original index. Export writes an exclusive artifact,
and verification compares exact reproduced bytes. Preview defaults to a
digest rather than private JSON.

## Interpret the exact subject correspondence

Each item is associated by an exact digest of its category and full original
subject. No semantic or fuzzy correspondence is attempted. Each row has one
of four dispositions:

- retained_unchanged_detail: exact subject remains and detail is unchanged.
- retained_changed_detail: exact subject remains but original detail or
  priority differs.
- earlier_only: exact subject is not present in the new inventory.
- later_only: exact subject was not present in the original inventory.

Both frozen inventory counts reconcile to the retained and one-sided rows.
The report includes separate category counts and original criterion state
count deltas. Historical adverse items cannot disappear. Their original
snapshot ordinal lists must be exact prefixes of the later lists. An item
that was previously unresolved but is now absent is still an explicit
review requirement. A new favorable declaration is not verified clearance.

Review notes, assignment, prior decisions and approval are not transferred
to new item identities. The source history ordering is not authenticated
chronology; source-system truth, real cost savings, causal effects,
deployment, execution and external distribution are not established.

## Regression scope

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_revision_operator.py
```

Tests use synthetic local packages and never invoke an external provider.
