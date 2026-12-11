# Publish explicitly human-reviewed knowledge from an implementation proposal

The existing external proposal editor now offers a direct path to the
existing versioned workflow knowledge store. After ordinary structural
review, open **Publish explicitly reviewed workflow knowledge**. Load the
original cited reference inventory and an exact opaque workflow ID. The
local server recomputes the original structural preview, original packet
and proposal digests. Select up to 96 exact original cited event references.
No event payload is persisted by this publication route.

For a new workflow, choose an unused workflow ID. For an existing plain
knowledge workflow, inspect the exact current revision and content digest.
You can explicitly copy the current reviewed text into an editable draft.
A workflow with a process graph or reviewed execution grouping cannot be
replaced by plain knowledge here; use the existing corresponding editor.

Write the human-reviewed title, procedure, explanations, decision rules and
unresolved questions. The panel never automatically copies an AI-authored
proposal into reviewed knowledge. Enter the independently retained human
review record digest. Preview the exact text to be stored, source lineage
references, prior revision and proposed textual additions/removals. The
preview separately lists original proposal questions and proposed approvals
not retained verbatim. This is a textual omission check, not a judgment that
a question was resolved or a rule is correct.

After reviewing every material change and omission, explicitly confirm
publication of the exact reviewed content. The local authenticated server
recomputes the original evidence/structural preview and publication pin,
then rechecks the exact current knowledge revision and content digest inside
a SQLite write transaction. It uses the existing append-only
`KnowledgeWrite` and `KnowledgeStore.save_in_transaction` contracts.
Concurrent revisions or same-revision replacement refuse; no fallback write.
No new table, graph, grouping, provider operation or model request is created.

The resulting record is ordinary user-reviewed knowledge, not observed
evidence, organization policy or execution permission. Its lineage references
include original packet, original proposal, structural review, independently
retained human-review digest and selected exact packet-local event references.
The original raw captured payloads and original proposal body are not added
to the stored record. Human-entered text may itself contain sensitive content:
review it under company policy. Existing AI access, redaction and retrieval
rules continue to apply. Publication does not authorize external sharing.

Download the saved receipt and retain its exact revision and digest. The
existing reviewed knowledge catalog and task companion can retrieve the
record under their existing authorization and revision controls. Refresh the
catalog before reuse. No source authenticity, semantic correctness, current
applicability, deployment or business outcome is independently verified.
