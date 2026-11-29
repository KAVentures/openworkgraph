# Compare reviewed HTTP field mappings

The generated project includes `compare_http_field_reviews.py` for reviewing
changes between two suite-wide field reviews. It recomputes both reviews from
their original specification, authorized case suite, reviewed operation
catalog and explicit activity selection. Each recomputed review must match the
supplied review document and independently recorded review digest. A changed
suite, specification, catalog, selection, review or digest refuses comparison.

Supply a JSON file containing the prior explicit choices in the same
`argument_choices` shape accepted by `propose_http_bindings.py`. Choices may be
partial, but every named activity, argument and path must have appeared with
full support in the earlier review. Empty choices do not cause any new mapping
to be inferred. Run the local comparison with both sets of paths and pins:

```sh
python compare_http_field_reviews.py \
  --before-spec old-spec.json --before-cases old-cases.json \
  --before-operations old-operations.json --before-operations-sha256 OLD_CATALOG_PIN \
  --before-selection old-selection.json --before-field-review old-review.json \
  --before-field-review-sha256 OLD_REVIEW_PIN \
  --after-spec new-spec.json --after-cases new-cases.json \
  --after-operations new-operations.json --after-operations-sha256 NEW_CATALOG_PIN \
  --after-selection new-selection.json --after-field-review new-review.json \
  --after-field-review-sha256 NEW_REVIEW_PIN \
  --choices old-choices.json --output comparison.json --confirm-local-comparison
```

The report compares per-argument candidate paths, types, wire roles and case
counts, and identifies each prior choice that remains individually supported,
loses support, loses its activity or argument, changes operation, has no
reviewed route, or belongs to a changed specification. It also explicitly
reports whether the complete operation catalog changed. An activity worklist
identifies missing or no-longer-supported choices. Complete-activity
choices are unreviewed hints only. They must be explicitly reviewed and
submitted to the normal proposal and full-request rehearsal; comparison does
not validate combined requests or create enabled bindings.

The case-population overlap counts the multiset intersection of exact input
hashes without reporting individual hashes, IDs or values. It is not a measure
of case identity, semantic similarity, independent samples, or representative
coverage. Field names, operation names, selected paths, counts and hashes in the
report can be sensitive. Outputs are bounded, written exclusively with the
existing local artifact helper and never overwrite an existing report. The
comparison makes no model call, provider call, business write or authorization
decision.
