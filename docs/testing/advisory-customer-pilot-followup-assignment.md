# Guarded follow-up assignment amendments

Use the assignment operator to create a new candidate review declaration
without editing canonical JSON by hand. The original follow-up inventory,
all previous submitted reviews and note identities remain intact.

```sh
python -m evals.advisory_investigation customer-pilot-followup-assignment --help
```

Every operation takes the exact original history index, its byte digest
and the independently retained follow-up digest. An optional original
review group comprises declaration, declaration-sha256, note-index,
note-index-sha256, inspection-date and review-sha256. The whole group is
required if supplied. Without it, every original item starts unassigned.

Use inventory with --show-private-json to get the complete bounded original
item roster, including each item ID, previous declaration row digest,
current state and whether assignment amendment is allowed. No raw note
bytes or owner/reviewer labels are included in this roster.

Use patch-preview with an explicit amendment ID and ISO amendment date,
plus one or more of these flags:

- --assign ITEM_ID PREVIOUS_ROW_SHA256 OWNER REVIEWER DUE_DATE
- --reassign ITEM_ID PREVIOUS_ROW_SHA256 OWNER REVIEWER DUE_DATE
- --change-due-date ITEM_ID PREVIOUS_ROW_SHA256 DUE_DATE
- --unassign ITEM_ID PREVIOUS_ROW_SHA256

The patch refuses repeated items, no-op changes, stale row digests,
ambiguous owner/reviewer labels, and any amendment of submitted,
disputed or further-information-requested reviews. A new assignment
requires an originally unassigned row. Reassignment must change a
declared owner or reviewer. The declared amendment date may not precede
the original review's declared inspection date.

Use patch-export with the independent preview byte digest to retain the
canonical amendment. Then preview or export a new candidate package with
the exact amendment path and byte digest. Verify reproduces the package
from original inputs and compares all retained bytes.

The candidate directory retains the full new declaration, original note
index (or an empty one for initial assignment), candidate review report,
assignment amendment report and exact receipt. The declaration and note
index are compatible with the original review and exchange commands
when explicitly selected. No notes are copied or existing files changed.

The candidate is not automatically adopted. No reviewer identity or access
permission is verified. Assignment is not an approval, original gate
resolution, external transfer, execution or deployment authorization.
