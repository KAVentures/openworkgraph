# Private manifest-driven pilot review package

The manifest records only exact private source roles, canonical absolute
paths and independent digests. It is not a command script. Use
trial_review_manifest.binding() and specification() to construct it.
The required roles are source_index, specification, attempt_index,
trial_report, selection, preparation_root, reviewer_index, agreement_report,
criteria and tariff_roster. Resolution and human disposition declarations
are optional and explicitly null when absent. Trial report, preparation
root and agreement report require logical report digests; the remaining
roles use canonical byte digests. Retain the exact manifest byte digest
independently. The manifest contains private paths and must remain local.

Run python -m evals.advisory_investigation pilot-package --help.

Preview requires only the manifest path, its byte digest and explicit local
confirmation. Export additionally requires a fresh private output directory
and the exact preview package digest. Verify requires the original manifest,
sources, output directory and package digest. Each operation reproduces
the original retained trial and reviewer sources once via the existing
brief operator. It does not call any model.

The complete package contains pilot-brief.json, pilot-review.html, optionally
pilot-disposition.json, and package-receipt.json. The receipt binds exact
byte counts and digests, and the original source identities without paths.
It is written last. An interrupted or altered package is invalid, and must
not be silently overwritten or repaired. Use a new directory for new output.

All files remain private. HTML contains no active content or remote assets.
No actual billing, model ranking, reviewer authority, independent correctness,
deployment approval, execution authority or external distribution is established.

## Fast retained package inspection

Use pilot-package-inspect inspect/export/verify with a private package root
and independently retained logical package digest. It verifies fixed names,
canonical JSON, exact receipt-listed bytes, brief identities and disposition
bindings. It does not open the original private sources or rerender HTML.
The receipt's assertion of prior reproduction is not independently verified
in this mode. It is not a safety certification of arbitrary HTML. Use
pilot-package verify for fresh complete source and presentation reproduction.
