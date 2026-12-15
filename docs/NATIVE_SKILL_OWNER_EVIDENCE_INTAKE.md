# Reconcile original owner-submitted evidence

After retaining a submitted owner review and recomputing the current
portfolio and owner follow-up, open **Reconcile original owner-submitted
evidence**. Select a current submitted action. The existing owner history
is replayed, and the original exact return supplies the full submitted
reference inventory. Historical or superseded owner submissions are not
eligible for a current intake.

For each reference, choose an explicit disposition:

- Not examined: no independent reference review claimed.
- Original unavailable: record the independent review digest.
- Reference not raw SHA-256: record that the reference cannot be compared
  as a raw file digest (for example a canonical JSON document pin).
- Compared raw SHA-256: select the original local file (1 byte to 16 MiB),
  calculate its exact byte hash, and independently retain the reference
  review record. Matching and differing hashes are distinguished.

Enter a separate declared reviewer label, overall independent review
record and declared review UTC minute no earlier than the current
follow-up. Explicitly freeze and download the complete minimized intake.
Every original reference is included; missing and unexamined references
cannot disappear from the denominator. Filenames, file bytes and contents
are not exported or uploaded. The report still contains sensitive
company reference and assignment identifiers.

Retain the original intake and its independently stored pin. Revalidation
replays the exact current portfolio and owner history, including the
original submitted references. A new portfolio report, owner return or
action invalidates the exact current comparison; retain older documents
as historical records, not current approvals.

A raw digest match establishes only a local byte comparison in the
operator UI. The exported declarations are not signatures or proof of
the reviewer's identity, authenticity, evidence adequacy, work completion,
permission or source truth. Even all matches require a separate fresh
project review. No external task, source, model or runtime is contacted.

## Regression

```sh
node --test tests/js/implementation_delivery_skill_owner_evidence.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
```

The existing native skill library browser regression now exercises the
actual coordinator intake with a matching three-byte synthetic original,
one unavailable reference, a minimized artifact round trip, and download
invalidation after an edited reference. This is a synthetic regression,
not a real owner review or customer result.
