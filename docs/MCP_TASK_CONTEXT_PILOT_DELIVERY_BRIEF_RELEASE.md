# Explicit delivery brief disclosure policy

The [full private delivery brief](MCP_TASK_CONTEXT_PILOT_DELIVERY_BRIEF.md)
contains finite-cohort numeric results and operational review counts. This
separate workflow creates a more conservative private presentation for
authorized reviewers. It is not a public report or anonymization mechanism.
The original [suite-only minimized brief](MCP_TASK_CONTEXT_PILOT_DECISION_BRIEF.md)
remains available under its original API and disclosure policy.

## Choose a policy and retain the original digests

Complete the original delivery review and full delivery brief using their
original private artifacts. Retain the suite, suite review, delivery review
and full delivery brief digests independently. Use the canonical JSON
brief's decision_brief_sha256, not its HTML or bundle digest.

```sh
python -m evals.task_context_pilot_delivery_brief_release specification \
  --suite-sha256 "$SUITE_PIN" \
  --suite-review-sha256 "$SUITE_REVIEW_PIN" \
  --delivery-review-sha256 "$DELIVERY_REVIEW_PIN" \
  --brief-sha256 "$BRIEF_PIN" \
  --mode decisions_only --minimum-cases 5 \
  --output private/disclosure-policy.json --confirm-local
```

The example minimum is illustrative, not a privacy guarantee. Choose an
appropriate policy with the organization's authorized evidence owner.

- decisions_only: suppress all numeric result tables, regardless of cohort size.
- numeric_if_all_panels_meet_minimum: disclose numeric result tables only
  when the original holdout, every declared joint source panel and every
  declared output stratum meets the chosen minimum.

An unsampled required group counts as a small panel. A single small group
suppresses all numeric result tables rather than publishing an aggregate
and complementary overlapping group. This does not establish protection
against inference from other reports, auxiliary information or gate states.

The policy pins the exact original reviews and full private brief. Retain
the printed policy digest independently. Do not silently relax the policy
to make a previously suppressed result visible.

## Generate a private disclosure bundle

Use the complete original review arguments documented in the full
delivery brief guide. Substitute the release module and add the policy:

```sh
python -m evals.task_context_pilot_delivery_brief_release export \
  "${ORIGINAL_REVIEW_ARGS[@]}" \
  --disclosure-policy private/disclosure-policy.json \
  --disclosure-policy-sha256 "$DISCLOSURE_POLICY_PIN" \
  --bundle private-delivery-disclosure --confirm-local
```

ORIGINAL_REVIEW_ARGS denotes the original suite, member, lineage,
preparation, operational evidence, closure index, delivery policy,
delivery-plan and independently pinned delivery-review arguments.
Do not include the full brief's output bundle path in those arguments.

The module recomputes the original full delivery brief from its retained
artifacts. A self-hashed submitted summary is not a substitute.

The exclusive output directory contains:

| File | Purpose |
| --- | --- |
| disclosure.json | Allowlisted private disclosure |
| disclosure.html | Offline static human-readable report |
| disclosure-receipt.json | Exact JSON and HTML byte digests |

Original suite, relevance, receipt and delivery decisions remain visible.
Member, joint evidence, and output-stratum gate dispositions remain visible
even when numeric detail is suppressed. Outstanding receipt categories,
operational obligation states and review action types remain visible without
their counts in decisions-only mode. Missing outcomes do not become zero.

Numeric detail, when permitted, retains exact declared values, including
unknown costs and effort, paired finite-cohort bounds and original subgroup
numeric details. HTML presents a subset of the JSON details. No raw requests,
response text, provider/model identities, original case IDs, reviewer keys
or local paths are disclosed.

## Verify the exact private bundle

Repeat export with verify and supply --bundle-sha256 with the independent
bundle digest. Both original reviews, the original private brief, policy
and exact saved JSON and HTML bytes must reproduce. Changed inputs or a
different policy require a separately retained bundle.

Retain the original private artifacts and independent pins. The policy
never authorizes deleting original evidence or hiding failed gates.

## Remaining disclosure risk

Gate states, category presence, ordinal group labels, the number of groups
and members, digests and related reports may still reveal sensitive facts.
A gate-only report is not anonymous. Numeric suppression is not differential
privacy or proof of confidentiality. Keep both versions private; external
release, permission, and recipient review are outside this tool.

No provider request, workflow execution, source-system change, deployment
authorization, commercial ROI or verified business outcome is implied.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_decision_brief.py \
  tests/test_task_context_pilot_delivery_brief.py \
  tests/test_task_context_pilot_delivery_brief_release.py
```

Tests exercise the original suite-only brief API, full delivery brief,
decisions-only mode, small and empty panel suppression, original negative
gate retention, exact numeric permission, unknown versus zero values,
policy tampering, original artifact recomputation and the CLI.
