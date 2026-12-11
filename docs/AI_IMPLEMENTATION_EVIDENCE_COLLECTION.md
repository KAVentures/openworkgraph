# Guided multi-window implementation evidence collection

Use **Collect selected work across multiple windows** in the external proposal
editor to assemble a deliberate selection of original observed-work examples.
This is not a representative-sampling algorithm. Specify a scope and selection
rationale, one to eight work windows, one to twelve exact execution IDs per
window, a declared purpose (routine, exception, handoff, different actor,
reference, uncertain or other), and an expected reported actor class.
Each window covers at most seven days. The local navigation query can show
bounded candidate families and execution IDs; grouping is a navigation hint
and never determines business meaning or actual cross-actor handoffs.

Freeze the exact plan before collection. Overlapping periods and repeated
requested IDs are reported, not silently deduplicated. Identical retrieval
requests are refused. Retain the plan and its independent SHA-256 if work is
interrupted. Reopening a frozen plan never performs source queries automatically.

Explicitly retrieve each window or the outstanding planned windows, through
the existing authorized local workflow-evidence route. Reads run sequentially,
not as an atomic store snapshot. Cancel outstanding reads if needed. Each
frozen window retains a declared state, including not attempted, refused,
interrupted, oversized or invalid response. Failed reads are not zero work.
A returned original must match the exact frozen explicit execution IDs and
requested timestamps. The original UTF-8 bytes are retained separately.
Download individual original responses or explicitly import previously
retained originals; their authenticity is not established by structural
validation. Individual responses are limited to 2 MiB; aggregate originals and
the encoded request are bounded to 8 MiB.

Inspect all frozen read dispositions before preparing a packet. The server
replays the existing canonical packet producer against every retained original.
It exposes observed/returned counts, source limits, truncation, membership
flags, empty executions, reported actor counts, actor expectation mismatches,
and repeated run/event reference occurrences (same or different selected
payload digest). Counts are bundle-scoped and not unique business cases.
Raw observed strings are not copied into the report.

Select the retrieved windows explicitly. All excluded windows remain in the
receipt and require an omission explanation and confirmation. Review selected
actor mismatches and repeated references explicitly. The existing ordinary
packet producer refuses a too-small byte budget or duplicate canonical source;
it never silently drops selected events. Packet bundle order is the frozen
plan order, independent of response or import order. Inspect and download the
receipt, then explicitly replace the proposal editor's original files and
packet. Prior proposal inputs and confirmations are cleared. Request an AI
proposal from the new packet using your existing authorized AI environment.

No external sharing or AI request is performed by collection. Neither
selection purposes nor reported actor classes verify actual employee identity,
consent coverage, company representativeness, business process identity,
permissions, source truth or deployment. Existing local evidence-access and
retention rules remain in force.

### Collection-aware external AI handoff

After preparing the selected ordinary packet, explicitly prepare a
collection-aware authoring handoff. The local server replays the original
plan, every retained read and the exact selected packet receipt. Choose the
original or, if available, the existing reversible compact representation.
The handoff keeps the exact packet text and matching ordinary AI instructions,
augmented with selected-bundle purpose and reported actor counts, source coverage
flags, aggregate repeated-reference counts, and omitted planned window counts
by declared purpose and read state. Omitted windows are explicitly not absence
of work. The private plan and report, excluded raw sources, excluded reference
identifiers in structured context fields and raw failure notes are not attached.
The overall scope/rationale/omission notes are omitted by default; include them
only after inspecting their sensitivity. This is not a redaction guarantee.
AI proposals must cite original packet-local events, not the collection context.
No external model call, sharing or action occurs.

If an ordinary original proposal has already been structurally reviewed,
use the collection as fresh revision evidence instead of replacing that
original editor. The existing fresh-revision panel receives the exact
selected source texts and prepared different packet; the original proposal,
original evidence and structural preview remain unchanged. Previous fresh
comparison/authoring/candidate state is cleared. Compare and review again.
The collection context can be downloaded separately (without another copy
of the selected evidence) and supplied with the fresh revision handoff under
appropriate sharing authorization. Neither path transfers approval.

### Resume a private collection

After freezing a plan, explicitly download a private collection checkpoint at
any stage. It contains original raw source texts, all read dispositions and
private failure notes, the exact frozen plan, and optional retained inspection
and selected packet lineage. Keep the checkpoint locally and retain its digest
independently. It is not suitable for external AI sharing; its captured and
human-authored contents are not scanned for credentials. The bounded checkpoint
and encoded restore request must fit the 6 MiB and 8 MiB limits respectively.
Restoring replays every retained stage against the ordinary producers before
replacing the private collection draft. The ordinary original editor remains
unchanged. No live query, final editor selection, sharing or approval is
restored. Prepare new authoring output explicitly or select the restored packet
only after a new confirmation. The production dashboard acceptance fixture
exercises the original collection, partial scope, authoring, private replay
and fresh revision transfer using synthetic retained original responses.
