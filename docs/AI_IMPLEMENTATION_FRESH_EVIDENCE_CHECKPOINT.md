# Pause and resume private fresh-evidence revisions

The fresh-evidence revision panel can save a private checkpoint after
an exact old/fresh comparison, an authoring handoff, or a returned
candidate structural review. The checkpoint retains both ordered original
source-file JSON texts, the exact original proposal and human-entered
idea details, the original ordinary structural preview pin, fresh packet
budget and pin, the comparison pin, and optional authoring and returned
candidate pins. No external model request, approval or final selection
confirmation is retained. The source and proposal texts may contain
sensitive information; credentials are not requested or added by the
checkpoint format, but the contents are not scanned for credentials.

Explicitly download the private checkpoint and retain its SHA-256 digest
independently. The local server replays the original packet, original
ordinary structural preview, fresh packet and every retained downstream
stage before returning a checkpoint. Do not send the private checkpoint
to an external AI; use the purpose-limited authoring file instead.

To resume, choose the original private checkpoint and independently retained
digest. Explicitly confirm replacement of the current ordinary editor and
fresh revision inputs. The local server reconstructs and checks the exact
checkpoint and all retained stages; no partial restoration is attempted if
validation fails. After successful replay, OWG restores the original ordinary
editor inputs. Request the original ordinary structural review again.
Only when its exact preview, original packet and proposal digests match
does the fresh revision panel resume the retained fresh comparison,
authoring and returned candidate. A different original review or evidence
selection cancels restoration. All final review/selection checkboxes
remain unchecked.

The private checkpoint is bounded below 6 MiB and its encoded restore
request must fit the existing 8 MiB request budget. Exact raw JSON texts
are retained; no captured numeric payload is rewritten by the browser.
The endpoints are authenticated and read-only; no database, source,
provider, external AI, skill or portfolio action is taken. Restoring
a checkpoint is not a statement of current policy, source authenticity,
semantic correctness, access authorization or deployment readiness.

Regression coverage exercises comparison-only, authoring and reviewed candidate
stages, exact original source strings and numeric representation, changed
source/proposal/preview/authoring pins, resealed unsupported authority,
checkpoint/restore request budgets and session revocation. The production
browser fixture restores a complete synthetic checkpoint, requires exact
ordinary original review again and checks that final candidate selection
is still disabled until explicit confirmation.
