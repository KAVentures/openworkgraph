# Bring a BPMN design into the process catalog

For organizations migrating many diagrams, the [offline BPMN portfolio migration assessment](BPMN_PORTFOLIO_MIGRATION.md) provides a bounded JSON inventory and CSV remediation worklist using this same importer, without saving any drafts.


Open **Evidence → Process catalog → Import a BPMN design as an unreviewed
draft**. Choose an authorized UTF-8 `.bpmn` or `.xml` file and explicitly select
**Preview selected BPMN**. Selecting a file makes no request. Preview parses
the selected file through the authenticated local dashboard API, without saving
a design, recording source evidence, calling providers or executing XML.

The supported BPMN 2.0 subset is one process containing plain start/end events,
tasks, exclusive gateways and supported paired parallel gateways connected by
sequence flows. An exclusive gateway with
multiple outgoing routes becomes a decision with unconfirmed branch descriptions;
a gateway with one outgoing route becomes a merge/routing node. Routing nodes
are not source-log activities and need no business-tool mapping in generated
projects. Import supports exclusive loops when the graph has an unambiguous
entry and a route to a terminal.

### Pools, message flows and lanes

A collaboration is accepted when exactly one pool holds the imported process and every
other pool is a black box (a participant without a process), such as Customer or Bank.
Message flows between the process and those pools do not change the internal control
flow. Each becomes a note on its task, for example "Receives Service request from
Customer (message flow; no control-flow effect)", which the review guard keeps visible.
Lane names, including nested lanes, become the existing descriptive responsibility
labels of the tasks and gateways they contain. They are not verified identities or
permissions. Root `message`, `error` and `escalation` definitions are read for names
only.

Collaborations where another pool has its own process, conversations, pool multiplicity,
payload schemas, and message flows that do not connect the process with another pool are
refused.

### Boundary events, task loops and call activities

These are rewritten into tasks, exclusive gateways and rule-guarded transitions with the
same control flow. The preview lists them in `lowered_constructs` and adds a warning per
kind. Every generated rule starts unconfirmed.

- **Interrupting error, timer and escalation boundary events:** the task is followed by an
  exclusive "Outcome of <task>" choice. One branch is "<task> completed normally"; the
  others read, for example, "Error Declined (CardDeclined) raised by Charge card" or
  "Timer (PT2H) elapsed during Charge card". The task needs exactly one plain outgoing
  transition.
- **Standard loops and sequential multi-instance tasks:** the task is followed by an
  exclusive "Repeat <task>" choice that runs it again ("Another iteration/instance of …
  is needed", including any loop condition or cardinality text) or continues.
- **Call activities:** imported as one step. The called process is named in a review note
  and is not expanded.

Refused, because a rewrite would change their meaning: non-interrupting boundary events,
message, signal and other boundary triggers, parallel multi-instance tasks, loops that
test before the first run, and call activities with data mappings or extensions.

### Embedded subprocesses

A plain embedded `subProcess` is inlined into the parent graph, which is exact for
these semantics: one plain start event and one plain end event inside, a single
plain internal transition out of the start and into the end, one incoming and one
plain outgoing transition in the parent, at least one inner step, and at most three
levels of nesting. Inner tasks, exclusive choices and paired parallel regions follow
the normal rules. The preview reports each subprocess as `inlined_subprocesses`
(label and the positional activity IDs it contained) and adds the warning
`embedded_subprocesses_inlined_grouping_not_saved_in_model`. The saved model and
exports are flat, so the grouping is for review only. Subprocess documentation
becomes a review note.

Event subprocesses (`triggeredByEvent`), transactions, call activities, loop or
multi-instance subprocesses, boundary events, triggered start events, several
start/end events, empty subprocesses and conditional or labelled entry/exit
transitions are rejected.

Paired inclusive gateways, single-process collaborations with black-box pools, and lanes are supported (see [inclusive gateways](PARALLEL_PROCESS_MODELS.md#inclusive-or-gateways)). Conditional parallel regions, unpaired inclusive gateways, other subprocess semantics, event
triggers, message collaborations, external imports, executable extensions, scripts
and loop characteristics are rejected. Their semantics are not flattened into an
incorrect serial graph.
Tasks with implicit branching are rejected; use an explicit gateway.
[Parallel regions](PARALLEL_PROCESS_MODELS.md) require disjoint unconditional
branch chains, which may contain complete nested paired regions, and a complete
paired join. Exports, analysis and newly generated SDK projects preserve every
branch. Customer-authorized SDK tool calls use a serial token-valid schedule.
A process needs one plain start event, or one structurally unambiguous entry
when no start event is supplied. All imported nodes must be reachable and able
to reach a terminal. Multiple processes, ambiguous entries, duplicate IDs or
transitions, disconnected fragments and invalid references are rejected.

## Files with more than one process

Choose **Inspect BPMN file**, select an independent process, then preview it.
The preview uses the exact inspected file and includes only the selected
process in the draft. Multi-process collaborations and processes that call
another process in the file are listed with the reason they cannot be selected.

`POST /v1/process-catalog/import-bpmn/inspect` returns the document SHA-256 and
process choices. To preview a choice, send the same XML to the usual import
endpoint with `process_id` and `expected_source_sha256` as query parameters.

## Review and save

Preview displays the graph, unconfirmed rules, warnings, labels needing correction
and bounded source documentation. **Open imported draft in editor** makes a
separate unsaved model. Review its business goal, structural labels, exclusive
branch rules, responsibilities and any manual-review guards; then use the
existing exact-graph review and Save action. Opening a draft never saves it.
Editing or replacing files invalidates pending previews; replacing the current
catalog draft retains the existing discard-confirmation control.

The imported baseline is explicitly `user_declared_design`, with zero observed
support and no asserted observed execution. It is not a reconstructed AS-IS
case path. All implementations start `unmapped`, all branch descriptions start
`user_confirmed: false`, source-state expectations are empty and execution/outcome
flags remain false. An input `isExecutable=true` flag changes none of those facts.
No script, condition language, source endpoint, credential or tool implementation
is executed or configured. Condition expressions and branch documentation are
untrusted descriptive text for human review, never evaluated policy.

Source XML IDs map to new positional graph identifiers. Original IDs and source
file hashes are returned only in the ephemeral preview; original IDs are not
saved or encoded as guessable hashes in the model. Missing or unsupported labels
receive structural placeholders ("Imported step 3"), with bounded original labels
shown for human correction. Labels in any script are kept as written ("受理",
"Rechnung prüfen"); labels with punctuation, markup or invisible formatting
characters such as bidirectional overrides become placeholders. Arbitrary
HTML-looking labels and documentation stay inert text, never HTML or agent
instructions.

OWG's own exported, explicitly formatted responsibility labels and unevaluated
manual-review conditions are preserved through import as descriptive declarations
and nonexecuting guards. Their authenticated actor, organization roles, source
identity, design-review status and execution permissions are never imported.
Malformed recognized OWG review documentation is rejected rather than silently
dropping a guard. Generic source documentation is shown separately and not
automatically saved into knowledge. If unstructured documentation or placeholder
labels need interpretation, a **Review original BPMN documentation and labels**
manual guard is attached to the entry. Generated planners must request human
clarification until an implementer explicitly resolves that guard through a
reviewed model update. An overall design-review checkbox does not remove it.

Source diagram geometry is ignored and recomputed by the shared OWG renderer.
Exported BPMN includes portable geometry and remains `isExecutable=false`.
The imported exclusive merge is exported as an exclusive gateway, preserving
its routing role. Full business-policy validation, conditional parallel semantics,
interprocess messages and executable BPMN deployment are outside this increment.

## Bounds and API

`POST /v1/process-catalog/import-bpmn` requires a local dashboard session and XML
content (`application/bpmn+xml`, `application/xml` or `text/xml`). Ordinary AI
bearer credentials cannot upload a design here. The actual request stream is
bounded to 128 KiB. XML must use UTF-8; DTD/entity declarations, malformed XML
and invalid control bytes are rejected. There is no external XML resolution.

Bounds: 3,000 XML elements, 40 graph nodes, 100 transitions, 40 rule descriptions,
12 manual guards, 40 separate documentation notes, 200-character XML IDs and
2,000-character branch descriptions. Documentation notes display at most 2,000
characters each, with explicit truncation flags; label corrections show at most
240 characters with their own truncation flag. Existing strict process-model
validation runs before any preview is returned. Errors use fixed messages that
do not echo source payloads. Successful responses use `Cache-Control: no-store`.

The response `openworkgraph.bpmn-draft-import.v1` contains the unreviewed model,
source SHA256, ephemeral source-ID mapping, label corrections, documentation
notes, warnings and explicit false retention/execution/outcome flags. A separate
catalog Save creates an immutable reviewed-knowledge revision. No new data store,
normal observation, AI-access mode, sharing permission or automatic deployment
is introduced. Unmodified existing models keep their previous serialization and
hashes; routing and declared-design coverage are additive model values.

Validation covers branch/merge language, loops/terminal constraints, generated
agent mapping requirements, source IDs, inert labels/notes, preserved manual
guards/responsibilities, malformed/unsupported XML, bounds, authentication and
no persistence during preview. Actual Chromium exercises preview → edit → review
→ save → nonexecuting export and mobile. The external bpmn-js modeler imports,
exports and reimports an imported exclusive-merge fixture with finite geometry,
correct endpoints, no import warnings and no execution enablement.
