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

## Author and preflight a manifest

Use pilot-manifest author/export with a declared manifest ID and explicit
PATH SHA256 pair for each required role. Optional declarations can be omitted.
The author operation reports the predicted canonical manifest byte digest;
export requires that digest and a fresh private destination. No hashes are
automatically promoted to independent custody evidence.

Use pilot-manifest preflight to diagnose missing, invalid/unreadable and
shallow-verified roles, including direct preparation receipt and packet
bytes. It checks cross-bindings among the frozen roster, attempt index,
trial report, selection, preparation, reviewer agreement, criteria and
tariffs. A human disposition's exact brief binding requires full reproduction.
The diagnostic does not echo private paths or exception text. It does not
open all transitive evidence or prove original custody; use pilot-package
preview/verify for that. A manifest can be retained even with missing
prerequisites, solely for diagnostics, without implying readiness.

## Author the underlying pilot declarations

The pilot-author command exposes editable definitions for source-index,
attempt-index, selection, reviewer-index, criteria and tariff-roster.
Use template --kind KIND plus the applicable exact source path/digest pairs;
export-template retains an intentionally incomplete editable definition.
Fill it in locally, retaining an independent SHA-256 digest of the edited
file (pretty JSON is accepted). Preview --definition PATH and
--definition-sha256 DIGEST validates the exact edited content and returns the
canonical declaration digest. Export/verify require that digest and a fresh
private output. The resulting canonical files feed the existing trials,
trial-adjudication, trial-agreement, trial-policy and trial-economics commands.

No unanswered attempt becomes absent: replace each unanswered object with
explicit null or the exact request, approval and result path/digest custody.
No reviewer, selection, threshold, currency or rate is filled automatically.
Tariff definition rows omit the computed tariff digest; it is derived from
exact declared values during authoring. No current prices are fetched.
Source/attempt index and reviewer roster authoring checks shape and path
boundaries, not original transitive evidence. Subsequent retained-source
operators must reproduce the original sources before any package is valid.

For a staged command-by-command workflow, see [the operator journey](advisory-pilot-operator-journey.md).
