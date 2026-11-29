# Reconcile changed HTTP field reviews

`reconcile_http_field_reviews.py` turns explicit decisions on a verified
field-review comparison into a disabled HTTP binding proposal. It independently
recomputes both original field reviews and the comparison from the exact
specifications, authorized case suites, reviewed operation catalogs,
selections, prior choices and recorded pins. A changed input or comparison is
refused. The command never contacts a model, source or business provider.

Prepare a local JSON decision file covering **every activity selected in the
new review**. For example:

```json
{
  "activities": {
    "readback": {"action": "carry"},
    "resolve": {"action": "replace", "arguments": {
      "issue": "/issue",
      "expected_version": "/new_version",
      "request_id": "/request_id"
    }},
    "notify": {"action": "defer"}
  }
}
```

- `carry` explicitly selects a complete prior choice that remains individually
  supported in the comparison. It is refused if the old choice is incomplete,
  the specification or operation changed, the new activity has no reviewed
  route, or any chosen path lost full support.
- `replace` requires an explicit choice for every new operation argument. Each
  path must have full support in the new review.
- `defer` leaves that activity unmapped. It does not accept argument choices.

At least one activity must be carried or replaced to create a proposal.
Activities not selected in the new field review remain listed as unmapped by
the existing proposal tool. For each included activity, reconciliation invokes
the existing `propose_http_bindings.py` implementation, including actual
combined HTTP request construction for every relevant reviewed case. Any
failure refuses the whole output; no partial proposal is written.

Provide the same `--before-*` and `--after-*` inputs described in
`DIRECT_HTTP_FIELD_REVIEW_COMPARISON.md`, then add:

```sh
  --previous-choices old-choices.json \
  --comparison comparison.json --comparison-sha256 EXACT_COMPARISON_PIN \
  --decisions decisions.json --output reconciled-bindings.json \
  --confirm-disabled-reconciliation
```

The output is the existing disabled customer-binding format with exact input,
comparison and decision digests plus the explicit activity dispositions. It
contains mapping paths and names, which may be sensitive, but no case values.
The new file is created exclusively and bounded to the existing proposal limit.
A changed operation catalog is reported, not treated as provider verification.
The result remains disabled and unmapped: business semantics, result predicates,
source mapping, fresh preconditions, write controls, idempotency and execution
authorization still require the normal independent review. A successful
reconciliation is not an approval or proof of provider behavior.
