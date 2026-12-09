# Minimized mixed evidence review exchange

The mixed context bundle remains a private operator artifact. This
exchange prepares a smaller explicitly selected categorical packet
with opaque reference IDs, and retains exact page-row provenance
in a separate private custody file.

Run:

    python -m evals.task_context_pilot_delivery_advisory_mixed_review --help

Provide original descriptor, source, plan, batch, workbench, timeline
index and bundle, context plan and mixed context bundle flags, with
independent pins. Repeat --select PAGE:ROW using one-based ordinals
from the actual mixed bundle receipt and retained page files. For a
compact group, selecting the row includes its matching occurrences.
Selection order determines opaque reference IDs. Duplicate selectors
and rows outside the retained page are refused.

Preview with --confirm-local, optionally --show-private-json, to
inspect exact private custody and the packet digest. Export to a new
private directory with --expected-sha256 set to the preview custody
digest. Verify reproduces both exact files:

- review-packet.json: explicitly selected categorical facts and a
  strict returned-advice response contract.
- private-review-custody.json: original source, page, query and row
  digests and mappings. Keep this file local.

The packet removes raw source digests, identities, paths, response prose,
and other non-allowlisted fields. It is still potentially sensitive:
only a separately authorized organization workflow may decide whether
to share it with a particular AI recipient. The command does not
contact a provider or authorize sharing.

Returned advice must contain one disposition per opaque reference,
and may contain bounded proposals referencing only selected opaque
references. An investigation disposition requires a linked proposal.
Unknown references, extra fields, duplicate dispositions, and proposals
contradicting no-suggestion dispositions are refused.

Retain the original returned JSON bytes locally, with their independent
SHA-256 digest. Use preview-return with the same original selection
and source flags, plus --review-bundle, --review-bundle-sha256,
--response and --response-sha256. Export-return creates a new private
report with --expected-sha256 from the returned-advice preview.
Verify-return reproduces the exact report.

The returned report preserves untrusted text with original local
reference mappings. Schema validity does not establish semantic truth,
provider identity, actual delivery, human approval or permission to
execute. No original action is resolved.
