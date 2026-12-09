# Retained human follow-up review history

This operator compares two to twelve explicit review snapshots for the same
exact follow-up inventory. Each snapshot independently reproduces its original
declaration and private note bytes. A new review may not rewrite the prior
review, erase a previous dispute or silently claim that an original gate is
resolved.

Create a canonical index using the helper
`task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_review_history_operator.specification`.
Every row includes the absolute declaration_path, declaration_sha256,
note_index_path, note_index_sha256, inspection_date and review_sha256.
The original review digest must have been retained independently. A later
inspection date may use the same immutable note or declaration, but duplicate
review identities are refused. Review order and dates are declared, not trusted
chronology.

```sh
python -m evals.advisory_investigation customer-pilot-followup-review-history preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --followup-sha256 "$FOLLOWUP_PIN" \
  --review-index "$REVIEW_INDEX" --review-index-sha256 "$REVIEW_INDEX_PIN" --confirm-local
```

Export or verify with the same arguments and --output and --expected-sha256.
The output retains original submission note digests, dispute and information
requests, withdrawals, changed review fields and declared date reversals.
It never includes note contents, source paths or owner/reviewer labels.
A retained historical concern that no longer appears in the latest declaration
is reported separately, not cleared.

No original gate is resolved. No identity authentication, note truth, provider
call, deployment, execution or external distribution is established.
