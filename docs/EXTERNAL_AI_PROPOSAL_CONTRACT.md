# External AI workflow proposal return contract (P0 #1663)

The existing OWG workflow evidence export already provides observed work
examples and drafting guidance to an external AI. This local command adds
a structured return path for the AI's interpretation without introducing
a model, a new source store or another agent runtime.

## Prepare a proposal request

Export the existing workflow evidence with canonical excerpts included.
For a ZIP export, extract WORKFLOW_EVIDENCE.json locally. Review its
representation and authorization before sharing it with your existing AI.

From the OWG repository:

```sh
python -m shared.external_ai_proposal prepare \
  --evidence WORKFLOW_EVIDENCE.json --output proposal-request.json \
  --confirm-local-review
```

The request contains the exact canonical JSON evidence digest, the required
proposal shape, instructions and coverage metadata, not copies of captured
event text. Keep the independently printed evidence digest. Give the
authorized external AI the request and original evidence export. Ask it to
return a JSON object following proposal_shape with each section populated
by one to twenty entries. Each entry has kind, text and citations. Each
citation is an exact execution_id and event_ref pair from that excerpt.
`runs_without_record_reference` lists the excerpted runs whose events carry no
exact record reference; the instructions ask the AI to record their case or
record as unknown rather than infer it.

The goal, actors, trigger, inputs, outputs, variants, exceptions, policy,
unknowns, current tools, redesign and human approval sections are required.
Entries distinguish observed, inferred, proposed and unknown. Observations
and interpretations require evidence references. Policy and human approval
entries must be proposed or unknown; an observed action is not permission.
Unknowns should describe missing business facts or evidence, not invent them.

## Review the external AI's returned proposal

Save the AI's returned JSON locally, then run:

```sh
python -m shared.external_ai_proposal review \
  --evidence WORKFLOW_EVIDENCE.json --evidence-sha256 EXACT_EVIDENCE_PIN \
  --proposal proposal.json --output proposal-review.json \
  --confirm-local-review
```

The validator rejects changed evidence, missing sections, unsupported fields,
fabricated or cross-execution references, ambiguous event identifiers,
inconsistent excerpt coverage and observed/inferred approval assertions.
When the export reaches a source limit, contains a truncated excerpt or has
an empty excerpt, the unknowns section must include an unknown entry.
The report records entry kinds, citation counts, excerpt coverage, uncited
execution counts and exact proposal/evidence/review digests. It does not
copy proposal text or captured event text. Both commands refuse overwriting
an existing output; outputs may still contain sensitive opaque identifiers
and should be handled locally.

A passing review means only that the proposal structure and citation
membership match the supplied artifact. It does not prove that the AI
interpreted the references correctly, the workflow is complete, the evidence
is authentic or still authorized, a policy is valid, or a business outcome
occurred. Human review of the original evidence and material ambiguities
is still required. Do not execute the draft or silently import it as approved
knowledge. This offline first slice does not provide dashboard approval,
live source checking, an MCP write surface, or verified target-client
deployment. Those remain separate P0 delivery work.

## Validation

```sh
python -m pytest -q tests/test_external_ai_proposal.py
```

The tests cover exact execution/event membership, cross-execution and
fabricated citations, required sections and authority boundaries, coverage
and stale pins, no captured/claim text in the report, and exclusive CLI
output. Fixtures match the existing workflow evidence export shape; actual
authenticated export and target-client acceptance still need integration
validation.

## Local workspace integration

The workflow-evidence export archive (`GET /v1/workflow-evidence/export`) now
includes `PROPOSAL_REQUEST.json` (the `prepare` output pinned to that exact
`WORKFLOW_EVIDENCE.json`) whenever at least one run was selected. Give both
files to the external AI.

`POST /v1/workflow-evidence/proposal-review` runs the same structural `review`
in the local workspace. It requires a local dashboard session (an API bearer
token is refused), accepts JSON
`{"evidence": ..., "evidence_sha256": ..., "proposal": ...}` up to 16 MiB,
rejects duplicate keys and extra fields, stores nothing and authorizes nothing.
A refusal returns 422 with the reason.

## Gateway (organization) integration

`GET /v1/workflow-evidence?execution_ids=...&include_proposal_request=true`
adds `proposal_request` (the `prepare` output). Its `evidence_sha256` pins the
bundle as it was before that key was attached.

`POST /v1/workflow-evidence/proposal-review` (scope `evidence:read`) takes
`{"execution_ids", "since"?, "until"?, "max_events_per_run"?, "evidence_sha256",
"proposal", "actor_id"?}`. The caller never supplies evidence: the gateway
rebuilds the actor-scoped bundle from synced events, so a citation to an event
the caller cannot read, or a changed selection, is refused (422 for review
failures, 400 for an unknown selection). Each review is audited as
`workflow_evidence.proposal_review` with the proposal digest only.

## Hosted plugin (ChatGPT / Claude)

The hosted `get_workflow_evidence` tool takes three optional arguments; no new
tool is added. With explicit `execution_ids`:

1. `include_proposal_request=true` returns `proposal_request`. Hosted responses
   expose `event_id`, so its `citation_shape` is `{execution_id, event_id}`.
2. Calling again with the same `execution_ids`/`since`/`until` plus
   `proposal_json` and `evidence_sha256` returns the structural review. The
   server rebuilds the evidence, translates `event_id` citations to canonical
   refs, and refuses citations outside that rebuilt, actor-scoped bundle.

Proposal pins always cover the rich (100 events per run) window, so compact and
rich calls pin the same bundle. Reviews are audited as
`plugin.workflow_proposal.review` with the proposal digest only.

## Local MCP

The local `get_workflow_evidence` MCP tool accepts the same optional
`include_proposal_request`, `proposal_json` and `evidence_sha256` arguments.
Local bundles keep `event_ref`, so citations use `{execution_id, event_ref}`.


Local MCP pins the exact protected evidence bundle, including the prompt-injection protection metadata and reported detail level, before attaching the trusted `proposal_request` and `mcp_tool_semantics` fields. Use the returned `review_parameters` (explicit selected IDs, normalized dates and all retrieval budgets) rather than reconstructing them from memory. The proposal request's empty section template and server-authored instructions are not observed text and are attached after protection. Review rebuilds the same protected bundle and requires the canonical citation inventory to survive protection unchanged. Changing detail, selected evidence or its protection can invalidate the pin; prepare again. `stored_through` is the last event row stored when the evidence was prepared, and the review reads no further, so work recorded while the AI was writing does not change the evidence. A time bound could not do that: a window is stored when it ends but dated when it began. Deleted, expired, revoked or changed rows still make the review refuse, and the refusal names the failed check without quoting evidence. Old local MCP proposal pins issued before this upgrade must be refreshed. Local MCP checks current AI access again before release; this does not establish a transactional permission lock. The review still validates structure and citation membership, not semantic truth or execution authorization.

Proposal preparation and review also opt into a local API response-level privacy check. The API returns an opaque process-keyed marker for the effective detail/redaction settings (including managed policy and migration state); the MCP adapter verifies the exact evidence response's detail level and rechecks the marker with AI access before releasing the result. A settings change or server restart during the request may require preparing again. The marker is not included in the proposal bundle, is not a transferable credential, and does not guarantee atomic authorization or detect every possible redaction dependency change. Older local servers without the marker require an update for this opt-in proposal path; ordinary MCP reads are unchanged.

The proposal transport goes through the same saved-history permission guard as ordinary workflow evidence. Replay parameters report the effective dates actually sent after clipping to the selected history grant or current recording boundary. Before release, the guard checks whether those dates still fit the current grant; narrowed or expired history access can require preparation again. This is a conservative end-of-read check, not an atomic history lease or database snapshot.

Malformed selected-range grants, missing/naive history boundaries, and unknown grant modes fail closed for proposal retrieval; the ordinary navigation contract is not changed. The opted-in middleware uses the same effective settings snapshot for projection and its opaque marker, refusing non-JSON proposal responses even at Full detail. Final policy and history checks remain best-effort, not an atomic authorization snapshot.

Local proposal preparation and review verify that the returned selector, canonical execution inventory, authorized time window and source/excerpt budgets agree with the effective query before and after the MCP projection. Missing, substituted or out-of-budget selections are refused, not silently accepted as a smaller evidence package.

The protected bundle includes `local_mcp_replay_parameters` before hashing. It binds the effective normalized time window, selected execution prefix and all retrieval limits, even when changing a limit would produce identical evidence rows. It is included in the hash; the duplicate convenience descriptor under `proposal_request` is not. Canonical run order must match the explicit selection.

The opted-in local HTTP workflow-evidence response additionally compares a private structural fingerprint before and after contextual redaction: exact canonical occurrence order, citation identifiers, membership uncertainty, selection and source coverage. Text redaction is allowed, but if structural identity changes the response is refused rather than silently restoring an identifier that privacy policy removed. This comparison fingerprint is not returned to the model. Both HTTP and MCP use the same local structural identity helper; neither comparison substitutes the original value or returns the private fingerprint.

Local proposal HTTP responses have a 16 MiB serialized-byte ceiling, aligned with the offline reviewer's file limit. Both the incoming response to contextual redaction and the final serialized projection are checked; the local MCP client also streams and bounds the response before decoding JSON. Excessively large responses fail closed without a visibility marker or partial evidence; narrow the selection and retry. Ordinary navigation is unchanged. The ceiling does not bound database reconstruction, per-chunk decompression, intermediate Python allocations or total process RSS.

The local MCP adapter also checks the canonical ASCII JSON size of its protected evidence object before hashing and of the complete result before release. This includes server-authored schema, replay controls and semantics, not just the HTTP response. Counting uses the shared reviewer's JSON encoding conventions without joining encoded chunks. An over-budget result is refused before the final authorization check or success audit; ordinary reads remain unchanged. This object ceiling is not a bound on the outer MCP protocol envelope or peak memory.

Only successful opted-in proposal HTTP responses receive the privacy visibility marker. Unsuccessful responses retain their error status (unexpected redirects become a refusal) but omit route error content, even at Full detail. The proposal transport sanitizes connection/protocol/decoding failures, and the final access check requires a literal boolean `enabled: true`; ambiguous truthy values do not authorize release. Ordinary navigation/access semantics are unchanged.

Local proposal preparation/review now starts with the same strict, opted-in AI-access and privacy-marker handshake used before release. It compares that initial effective privacy marker/detail with the actual evidence response before projection or hashing. Missing verification metadata or a changed policy requires retrying. Supplying an evidence pin without a proposal body is rejected instead of falling back to ordinary navigation. The three checks are conservative observations, not an atomic permission lock; they cannot detect every transient change between observations.

Local proposal input and opted-in HTTP/MCP responses share a strict UTF-8 JSON object decoder. Duplicate keys (including escape-equivalent keys), nonfinite numbers, unpaired surrogates, non-object roots and excessive decoded complexity are refused. Authored proposals retain their 32-level/50,000-value limit; evidence/access responses are limited to 64 levels and 1,000,000 values in addition to the serialized byte budget. This is a decoded-structure bound, not a transient allocation or reconstruction bound. Ordinary navigation decoding is unchanged.

The opaque local proposal visibility marker also binds the existing history generation, human/agent retention settings and range-deletion tombstone registry. The opted-in API samples these before evidence reconstruction and after projection; a changed boundary refuses the result, and the same marker is compared by the initial and final MCP access checks. An unavailable deletion registry fails closed before reconstruction. This conservatively invalidates in-flight proposals even for unrelated history changes; it is not an atomic purge lock, a proof that a previously partial deletion finished, a per-row tombstone filter, or recall of already delivered evidence. Ordinary navigation remains unchanged.

Opted-in proposal retrieval additionally checks the actual bounded raw source rows against the existing range-deletion registry before deriving workflow executions or summaries. A row overlapping a prior tombstone (including duration overlap), unclassifiable source interval when tombstones exist, or unavailable registry causes refusal of the entire selection; no evidence is silently discarded, no row is modified, and ordinary navigation remains unchanged. This protects the proposal path against retained rows from a partial range purge; it does not attest that all stores were cleaned, cover deleted evidence outside this source query, or recall previously disclosed data.

The proposal source guard also independently verifies actual observation start timestamps against the exact effective half-open retrieval window (inclusive since, exclusive until), using timezone-aware instants rather than SQLite julianday() rounding. An out-of-window or unclassifiable bounded row refuses the whole selection before reconstruction. This does not clip duration intervals at the retrieval window, prove completeness (SQL rounding can still omit rows), or alter ordinary navigation. Narrow or shift the selection and retry if the underlying query returns a boundary-ambiguous row.

Bounded proposal reads now use an indexed coarse SQLite time prefilter widened by one second, followed by exact integer UTC microsecond predicates and ordering before LIMIT. This recovers eligible rows at rounded boundaries and makes ties deterministic by event ID. The independent post-query window check remains in place. Ordinary reads and unbounded proposal reads keep the existing query; malformed or SQLite-unsupported legacy timestamps are not included in the bounded query. The returned-row budget does not bound the number of candidate rows scanned or the time/memory spent sorting; narrow very large windows if necessary.
