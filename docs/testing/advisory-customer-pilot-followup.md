# Private follow-up inventory and declared human reviews

Use the continuity index from the retained customer-pilot review workflow.
The follow-up operator reproduces the original history, verifies the exact
latest acceptance and dashboard identities, and creates a deterministic
inventory of unresolved evidence, adverse observations and unmet gates.
A historical adverse item remains in the inventory if a newer declaration
is favorable. An unresolved historical item also has a distinct current
missing-information item. No automatic task execution or gate resolution
occurs.

## Preview and retain

```sh
python -m evals.advisory_investigation customer-pilot-followup preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --confirm-local
python -m evals.advisory_investigation customer-pilot-followup export \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --confirm-local \
  --output "$FOLLOWUP" --expected-sha256 "$FOLLOWUP_PIN"
python -m evals.advisory_investigation customer-pilot-followup verify \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --confirm-local \
  --output "$FOLLOWUP" --expected-sha256 "$FOLLOWUP_PIN"
```

All variables refer to independently retained local digests or paths.
Default command output is the logical digest, not raw content. Preview the
private JSON only when the local environment is suitable. The report retains
original item identities and original gate states, but does not contain
original source paths or note contents.

## Explicit reviewer declarations

Use the template operation with the same index flags and the original
follow-up pin:

```sh
python -m evals.advisory_investigation customer-pilot-followup template \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --confirm-local \
  --followup-sha256 "$FOLLOWUP_PIN" --show-private-json
```

Save the output locally and edit the canonical object. Every item must be
retained in original order. Use these explicit states:

- unassigned: no owner, reviewer, dates or note.
- assigned: distinct declared owner and reviewer labels and a due date.
- review_submitted, further_information_required, disputed: same assignment
  and a declared review date and independently retained note byte digest.

A submission is not approval. The reviewer labels are self-declared and
not authenticated. The same note bytes cannot be counted for distinct items.
Use an explicitly selected inspection date in ISO YYYY-MM-DD format; due-date
states are descriptive, not trusted timestamps. Future review declarations
relative to that date are refused.

Create a separate canonical note index with the format
`openworkgraph.delivery-advisory-customer-pilot-followup-note-index.v1`
and a notes array. Every entry has note_bytes_sha256 and path (absolute
local file path). Include every submitted note once, or an empty array
if there are none. Do not include additional note paths. Store all notes,
the index, the declaration and any output in disjoint private locations.

The declaration and note index use their canonical-byte SHA-256. A retained
review report uses the logical report SHA-256 printed by preview.

```sh
python -m evals.advisory_investigation customer-pilot-followup review-preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --confirm-local \
  --followup-sha256 "$FOLLOWUP_PIN" \
  --declaration "$DECLARATION" --declaration-sha256 "$DECLARATION_PIN" \
  --note-index "$NOTE_INDEX" --note-index-sha256 "$NOTE_INDEX_PIN" \
  --inspection-date "$INSPECTION_DATE"
```

Use review-export or review-verify with the same arguments plus output and
expected-sha256 to save or independently reproduce the exact report.
The operator verifies note bytes twice without emitting their text.
No original business truth, independence, source authenticity, semantic
correctness, approval, external distribution or deployment is established.

## Regression scope

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator.py
```

Fixtures use synthetic packages and local private files, never provider calls.
