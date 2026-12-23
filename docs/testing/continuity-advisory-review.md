# External AI advisory review of selected continuity concerns

The optional local advisory command reduces the context sent to a company's
existing external AI. It verifies the original registered continuity bundle
against independently retained original worklist descriptors and selected
action ordinals. It emits only categorical review facts, not original action
payloads, source contents, identifiers, dates, paths, or private evidence
digests. The selection can omit important context. It is not anonymous or
automatically authorized for external sharing.

Use the same ordered descriptor arguments and source pin from the existing
registered continuity workflow. Choose the exact original action ordinals
from the private continuity report, then run:

```sh
python -m evals.task_context_pilot_delivery_continuity_advisory preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --ordinal 1 --ordinal 3 --confirm-local
```

Retain the printed custody digest independently. Replace preview with export
and add --packet-dir NEW_PRIVATE_DIRECTORY --custody-sha256 CUSTODY_PIN.
Only the advisory-packet.json file may be considered for separate, authorized
sharing; never send private-custody.json. No provider is contacted by OWG.
Supply the exact packet file SHA-256 to the external AI alongside the packet.
Ask the existing AI to return the declared response shape. Its review order,
rationale and uncertainty are untrusted proposals, not findings.

Retain the returned JSON privately and independently pin its canonical JSON
digest (the same digest function used by OWG for structured input). Replace
export with review-return, retaining its flags, and add --response RETURN_JSON
--response-sha256 RETURN_PIN --output NEW_PRIVATE_REVIEW_JSON. The original
packet and source are recomputed; every selected item must be explicitly
represented and no new review action may be invented. Free text remains
untrusted and is never executed or rendered as markup. No gate is resolved,
no assignments transfer, and no deployment or outcome is authorized.
