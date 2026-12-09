# Local advisory operator workbench

The workbench prepares fixed-roster prompt and response templates for an
explicitly selected subset of an independently verified local packet batch.
It does not call a model or transmit files. Each selected packet retains
its original packet number and distinct private custody.

Run the workbench module with the same original descriptor, source and
plan flags as advisory-batch.md, plus --batch BATCH --batch-sha256 BATCH_PIN,
repeat --member for two to eight distinct declared member IDs, and choose
--all-packets or repeated --packet-number. Use --confirm-local.

Run preview, retain the printed digest, then export with
--bundle NEW_WORKBENCH --bundle-sha256 PREVIEW_PIN. Verify reproduces the
entire workbench, including the original batch and exact file inventory.
The receipt identifies each packet's prompt bundle and fixed roster digest
and explicitly reconciles omitted prepared packets and outside-plan actions.

The minimized prompt and response template are compatible with the existing
advisory exchange. A roster starts with every planned member not_received.
The workbench never automatically copies a previous return. Do not
distribute the workbench, roster, receipt or custody. Separately authorize
any minimized prompt content before sharing it with an existing AI client.

The workbench's packet_args API returns the original packet path and pin,
plus the prepared roster path and pin for the existing intake module.
Neither export nor verification establishes delivery, reviewer identity,
semantic quality, independent review, approval or permission to execute.
