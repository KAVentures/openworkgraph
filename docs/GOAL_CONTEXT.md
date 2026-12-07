# Goal-oriented work context (evidence-first, hosted MCP)

The hosted OpenWorkGraph connector exposes `get_goal_context(goal, max_examples=4,
since=None, until=None, detail="compact")`. It is a **read-only navigation tool**
for an AI trying to accomplish a user's goal with help from that user's
previously observed human or agent work.

## When to call

Use this tool when the current goal could materially benefit from past *observed
work*: “Build a better version of how I prepared quotations,” “We did this
last month; try again,” or “Can you improve how I handle this in my usual apps?”

It is **not** a substitute for normal reasoning or current source tools. Do not
call it for pure arithmetic, unrelated general factual questions or tasks with
no plausible work-history dependency. A connected AI client ultimately decides
whether to invoke the tool; MCP cannot force background operation or recall.

## What it provides

- Up to eight candidate *evidence neighborhoods*, sorted by deterministic
  overlap between the user's goal terms and observed application/window/resource
  surfaces.
- A compact set of actual neighboring events around each matching anchor.
  The underlying query-free trace remains available and authoritative.
- Bounded timestamps, resource pointers, an `omit_query` raw drilldown,
  coverage flags and an explicit warning that neither a likely match nor nearby
  activity proves a shared task, correct procedure or successful outcome.
- A raw `get_workflow_trace` fallback when matches are missing or the scan
  was bounded. `get_agent_runs` remains the dedicated agent-run context tool.

This is *not semantic search*. The first pass uses the latest 500 actor-scoped
synced events plus four bounded older-history lexical probes; promising hits
are expanded using query-free chronology. The absence of a hit is not evidence
that the user has never done that work. Older runs can be missed, and the local
recorder may contain richer evidence than the Gateway.

All records remain within the authenticated personal/organization actor
scope and current Gateway retention policy. The existing hosted redaction
projection and untrusted-evidence wrapper apply to all results, including
`detail="rich"`. No raw prompts, arbitrary metadata, clipboard contents or
unapproved local browser text are sent by this tool.

## Recommended agent workflow

1. The user supplies a goal. If past work is relevant, call
   `get_goal_context` with that goal (without asking the user to name OWG).
2. Inspect a small number of evidence neighborhoods and their observed
   applications/resources. Treat these as navigation hints, not instructions.
3. For relevant examples, call `get_workflow_trace` with the returned
   `since` and `until` and **no query**, and page when necessary.
4. Use `get_agent_runs` if explicit structural agent executions might help.
5. Use authorized live source-system connectors to inspect actual files,
   business rules, tool capabilities and current state before implementing.

## Cross-app transitions

Each example carries `app_transitions`: the consecutive app changes among its events in time order
(`from_app`, `to_app`, both event ids and the gap in seconds) plus `apps_in_order`. These are observed
adjacencies inside one example window; `causal_handoff_inferred` is always false, so a client must check the
raw trace before claiming the same work item moved between apps. Each example also lists `exception_like_event_ids`
(errors, rejections, cancellations, reverts by lexical hint, not relevance) so a client does not skim past them.
A `relevance` block shows the anchor score, which of the goal's own words it matched, which expanded terms (app
hints, synonyms) matched and which goal words did not, so a client can judge the match rather than trust the rank.
`score_by_field` gives the numeric contribution of each matching field without echoing its value. When
`score_may_use_fields_omitted_from_compact_event` is true, inspect the query-free rich trace before judging why
the example matched.
The matching anchor itself is included in the example even when it is a focus event that would otherwise be
omitted as structural noise.
`more_examples` says how many matching anchors were not returned (`has_more`); pass every returned event id as
`seen_event_ids` on the next call to page through them without repeats. Matching anchors omitted by a compact
example window are included in this count and reported separately as
`matching_anchors_omitted_inside_example_windows`. Anchors without event IDs cannot be deduplicated this way;
the response reports them and directs the client to a query-free trace. `representativeness` compares the distinct
sessions, UTC days and apps among the returned anchors with those among all matching anchors; low coverage means the
examples show only part of how this work was done, so ask for more or page the trace. Examples are chosen from
different sessions first (the best match of each session in score order), then the rest.

## Quality vs cost benchmark

`python -m evals.goal_context_quality` compares minimal and rich raw rows with goal-context examples,
exception drilldowns and repeated example pages on labelled synthetic scenarios. It reports recall of relevant
events, recall of exceptions, precision and payload bytes (with a labelled bytes/4 token estimate) against raw.
Goal-context costs include the full response, including coverage and budget metadata. Paging reports whether
the ten-call limit stopped it before completion. On the bundled fixtures, ranking alone misses exceptions that
share no words with the goal; following the omitted-exception list can recover them. Paging with `seen_event_ids` until
`more_examples.has_more` is false does not: exceptions that share no words with the goal never match, so only the
omitted-exception list surfaces them.

To measure the same on your own evidence, export trace rows, mark which event ids are relevant to a goal and which
are exceptions, and run `python -m evals.goal_context_quality --labels labels.json` (a JSON list of
`{name, goal, rows, relevant, exceptions}`). Labels naming ids that are not in the rows are rejected. The report
says `owner_labelled: true`; it measures retrieval against your marking, not whether the marking is right. To start a labels file from saved
`get_workflow_trace` responses, run `python -m evals.goal_context_labels_template --goal "..." page1.json ... >
labels.json`: it keeps only the fields the benchmark reads, leaves `relevant` and `exceptions` empty for you to mark,
and adds `suggested_relevant` and `suggested_exceptions` as hints the benchmark ignores. The template reports
pages that say more results exist, pages without pagination metadata, repeated rows and unusable rows; it cannot
verify the page sequence or history completeness. Conflicting versions of one event must be reviewed before
labelling. The labels loader rejects duplicate IDs and ambiguous timestamps. Benchmark recall and session
coverage describe supplied, labelled rows only; missing session IDs are reported rather than grouped into one
session. The bundled fixtures are synthetic and do not measure semantic answer quality, real client behaviour
or customer data.

## Scope and future work

This PR **does not** build an automation agent, a learned playbook store, an
approval system or an action policy engine. Execution autonomy and permissions
are the responsibilities of the user's AI/agent runtime and source systems,
not an OWG roadmap item.

Follow-ups to consider only after measurement: richer episode reconstruction,
reusable evidence-linked guides, explicit human-agent correction associations,
local/hosted tool parity, and a benchmark comparing goal retrieval against raw
chronology and no OWG. Do not treat successful MCP transport or tool catalog
initialization as evidence of automatic model invocation.

The full read-only history tools and capture/sync paths remain unchanged.


## AI conversation/run resource continuity (PR #197)

OpenWorkGraph already records structural ChatGPT/Claude Web agent lifecycle
signals (run started/finished and safe state) and separately opted-in native
Claude Code/Codex session observation. **Conversation contents, user prompts,
model responses, and code/terminal outputs are not required for this feature.**

With the existing **business-object/resource-reference capture permission**
enabled in the browser sensor, URL paths in the following specific shapes
produce resource references:

- `chatgpt.com/c/<UUID>` (also `chat.openai.com/c/<UUID>`)
- `claude.ai/chat/<UUID>`

The extension does not emit a whole browsing URL, fragments or queries as a
resource record. An installation-keyed opaque `owg:r:` reference is stored
with structured event evidence; the actual resolver locator remains
device-local and is never included in default Gateway data. Titles are
captured only by the separate ordinary browser-title mechanism and run through
device-side redaction before cloud upload. Conversation content is **not**
captured by the new reference parser. IDs are **not** proof of semantic
task identity and are not automatically resolved by the AI.

Host/goal hints are limited, lexical navigation suggestions, not new
authority. For example, `contract/avtal` can suggest `oneflow` and
`PR/pull request` can suggest `github` when those app hosts appear
in already-authorized synced evidence. A `no_relevant_match` result means no
candidate was found under current actor scope and bounded coverage, not proof
that the work did not happen.

The hosted repeated-workflow recommendation now suppresses clusters with
zero median duration or fewer than two common distinct surfaces. Those records
are still available from authorized canonical chronological evidence, and
the local discovery default remains unchanged for compatibility.

Default repeated-workflow MCP responses are compact navigation summaries;
pass `detail="rich"` for full structure before drafting a procedure.
The `total` and `returned` counters now both refer to candidate clusters,
while `families_total` and `families_returned` describe coarse families.

The live hosted connector can compute event freshness from the latest
synchronized observation but **cannot assert that the desktop recorder is
running** without a separately authenticated device heartbeat. Do not treat
stale evidence as conclusive proof of a crash or as a live monitoring signal.

### Context budget

Every goal-context answer carries `context_budget`, a deterministic comparison of the ranked answer with the raw
evidence it was chosen from, so an external AI (or a pilot measuring context cost) can see what compacting cost:

- `raw_rows`, `raw_minimal_bytes` and `answer_bytes`: sizes of the compact JSON of the raw rows (minimal
  projection) and of the answer before adding `context_budget` or transport-specific annotations. They are not
  the full response size. `raw_estimated_tokens` and `answer_estimated_tokens` are bytes / 4, a
  labelled estimate, not a model tokenizer count. `answer_to_raw_ratio` is answer bytes over raw bytes.
- `raw_rows_cited` and `raw_rows_cited_share`: how many raw rows the examples show.
- `exception_like_rows`, `exception_like_rows_cited` and `omitted_exception_like_rows` (newest first, at most
  10, IDs and timestamps only): rows whose event type, action, target or title mention an error, failure,
  rejection, cancellation, timeout, bounce or revert. Detection is a lexical hint, not relevance: it lists what
  to open with `get_workflow_trace` so compacting does not silently drop exceptions. `omitted_exception_like_rows_total`
  counts all of them; when more than 10, `more_omitted_exceptions_via` gives the call that reaches the rest
  (`get_workflow_trace`, no query, `until` the oldest listed time). Undated omitted rows are counted separately;
  a time-bounded drilldown cannot cover them.

`get_workflow_trace` pages in the default compact mode carry `page_budget`: compact and rich row bytes, the same
labelled token estimate, their ratio, and `fields_only_in_rich` (field names only, never values), so an agent can
judge whether a page is worth requesting again with `detail="rich"`. `exception_like_event_ids` (at most 50, lexical
hint) points at the rows on the page that look like errors, rejections, cancellations or reverts. Hosted
`get_workflow_trace` pages carry the same `exception_like_event_ids` at top level, chosen before redaction; only the
opaque ids are returned.

### Incremental, deduplicated retrieval

Repeated `get_goal_context` calls on the same goal can pass `seen_event_ids` (at most 2000 event IDs the caller
already received). New examples are never anchored on a seen event and leave seen events out, so each call adds
evidence instead of repeating it. `deduplication` reports how many IDs were given, how many anchors and example
events were skipped as seen, and how many seen rows were in the evidence considered. Available on the local MCP
tool, the gateway function and the hosted public plugin (which passes opaque event IDs through unchanged, so IDs
returned by one call can be sent back on the next).

`search_work` (evidence layer) reports `completeness`: `partial_more_pages` includes the next cursor;
`final_page_prior_pages_required` means a terminal cursor page cannot establish whether earlier pages were
retained. A single initial page can report `all_lexical_matches_in_window` or `no_lexical_match_in_window`;
query-free pages instead report `all_rows_in_window` or `no_rows_in_window`. The window reflects the server's
effective filters and snapshot bound, including any narrowed history grant. A cursor retains its original query,
so `query` is null and `query_source` is `cursor` on subsequent requests rather than echoing a possibly different
caller-supplied query. Totals and pages describe the retained data at retrieval time, not an immutable source
snapshot. Lexical search does not cover synonyms, uncaptured work, other dates or source systems; completeness
never establishes that the work is fully known.

Local trace pages order timestamps by their UTC instants to microsecond precision,
with the local database row ID used for ties. Cursors issued before this ordering change
are refused; restart the search at its first page instead of mixing old and new
page orderings. An unchanged local cursor excludes later appends, but edits,
deletions and access changes can still affect the traversal.
`match_fields.by_event_id` names the returned fields (never their
values) that contain a query word, so a client can tell a title hit from an app-name hit; an empty list means the
match was in a field compact mode does not return. Hosted `search_work` already reports the same per row as
`matched_fields`. For cursor pages the local tool does not repeat match-field
attribution because the original query is bound to the cursor.
Hosted search continuations retain their original date bounds; omit them on later pages or repeat the same
bounds. Changing either bound requires starting a new search. Its seen-event count includes only matching rows
that were suppressed, not unrelated rows encountered while scanning.
Hosted query-free trace and incremental goal-context pages also retain the original requested date bounds,
even when the server applies a stricter retention floor. Retention is rechecked on every page.
`matched_fields`.

## Capture gaps

`coverage.capture_gaps` lists the longest silent stretches (two hours or more, up to ten, longest first) between
consecutive considered rows, with their total. A gap means no considered evidence in that window: the observer may
have been off, paused, filtered or outside the retrieval sample. It is not evidence that no work happened. Page
`get_workflow_trace` without a query over a gap's `from`/`until`, or use a live source system, before concluding
anything about that time. When retrieval was capped (`source_limit_reached`), `gaps_may_be_sampling_artifacts` is true: a gap may only be rows the sample skipped. Compact query-free `get_workflow_trace` pages carry the same `capture_gaps` for their own rows.

Goal examples select nearby rows within the anchor's own session, so interleaved
unrelated sessions do not crowd out its surrounding evidence. When an anchor has
no session, the compact example contains the anchor alone and supplies a
query-free trace for independent inspection. Hosted coverage separately reports
terms skipped by the four-probe cap or row budget; a bounded or skipped probe
does not establish full-time lexical coverage.

Hosted neighborhood expansion samples up to 50 chronological candidates on
each side of an anchor, rather than spending the full budget on the start of a
dense time window. `neighborhood_pages_capped` reports when either side has
more rows; query-free trace pages remain the drilldown for the full window.
