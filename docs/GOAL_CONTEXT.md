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

## Related words and windows (local MCP)

Titles are matched by word. A person who says "Vehicle Vibrations Course" may have its files under "Fahrzeugschwingungen", and
OpenWorkGraph cannot know that the two are one thing. The connected AI can, so `get_goal_context` takes up to 8 `related_words`:
synonyms, other languages, tools, files, sites or names. They count like the goal's own words and use the same access, history and
redaction rules. Words joined in a file name (`Offer_Contoso_v2.docx`) are matched one by one.

`windows` lists every window whose title matched (`matching`, with the number of days and the last one) and what was open within
8 minutes of the best matches on at least two occasions (`often_open_nearby`). The second list shows what this person calls
things. It is not proof of the same work.

## Cross-app transitions

Each example carries `app_transitions`: the consecutive app changes among its events in time order
(`from_app`, `to_app`, both event ids and the gap in seconds) plus `apps_in_order`. These are observed
adjacencies inside one example window; `causal_handoff_inferred` is always false, so a client must check the
raw trace before claiming the same work item moved between apps. Each example also lists `exception_like_event_ids`
(errors, rejections, cancellations, reverts by lexical hint, not relevance) so a client does not skim past them.
A `relevance` block shows the anchor score, which of the goal's own words it matched, which expanded terms (app
hints, synonyms) matched and which goal words did not, so a client can judge the match rather than trust the rank.
`more_examples` says how many matching anchors were not returned (`has_more`); pass every returned event id as
`seen_event_ids` on the next call to page through them without repeats. `representativeness` compares the distinct
sessions, days and apps among the returned anchors with those among all matching anchors; low coverage means the
examples show only part of how this work was done, so ask for more or page the trace. Examples are chosen from
different sessions first (the best match of each session in score order), then the rest.

## Quality vs cost benchmark

`python -m evals.goal_context_quality` scores three retrieval policies on labelled synthetic scenarios: every raw
row (the unrestricted baseline), only the events cited by goal-context examples, and the cited events plus the
rows listed in `context_budget.omitted_exception_like_rows`. It reports recall of relevant events, recall of
exceptions, precision and payload bytes (with a labelled bytes/4 token estimate) against raw. On the bundled
fixtures, ranking alone misses exceptions that share no words with the goal; following the omitted-exception
list recovers them at a little over a quarter of the raw payload. Paging with `seen_event_ids` until
`more_examples.has_more` is false does not: exceptions that share no words with the goal never match, so only the
omitted-exception list surfaces them.

`python -m evals.mcp_evidence_quality` measures the tools instead of the ranking function: it starts the service and
the stdio MCP server on temporary data, stores a synthetic history of several weeks (interleaved cases, rare
exceptions, equal timestamps, idle gaps) and reports paging losses and repeats, exception and handoff recall, bytes
against rich rows, and seconds per call.

To measure the same on your own evidence, export trace rows, mark which event ids are relevant to a goal and which
are exceptions, and run `python -m evals.goal_context_quality --labels labels.json` (a JSON list of
`{name, goal, rows, relevant, exceptions}`). Labels naming ids that are not in the rows are rejected. The report
says `owner_labelled: true`; it measures retrieval against your marking, not whether the marking is right. To start a labels file from saved
`get_workflow_trace` responses, run `python -m evals.goal_context_labels_template --goal "..." page1.json ... >
labels.json`: it keeps only the fields the benchmark reads, leaves `relevant` and `exceptions` empty for you to mark,
and adds `suggested_relevant` and `suggested_exceptions` as hints the benchmark ignores. The fixtures are synthetic and do not measure
semantic answer quality, real client behaviour or customer data.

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
  projection) and of the answer itself. `raw_estimated_tokens` and `answer_estimated_tokens` are bytes / 4, a
  labelled estimate, not a model tokenizer count. `answer_to_raw_ratio` is answer bytes over raw bytes.
- `raw_rows_cited` and `raw_rows_cited_share`: how many raw rows the examples show.
- `exception_like_rows`, `exception_like_rows_cited` and `omitted_exception_like_rows` (newest first, at most
  10, IDs and timestamps only): rows whose event type, action, target or title mention an error, failure,
  rejection, cancellation, timeout, bounce or revert. Detection is a lexical hint, not relevance: it lists what
  to open with `get_workflow_trace` so compacting does not silently drop exceptions. `omitted_exception_like_rows_total`
  counts all of them; when more than 10, `more_omitted_exceptions_via` gives the call that reaches the rest
  (`get_workflow_trace`, no query, `until` the oldest listed time).
- `exception_search_complete` is false when a source limit was reached, so exceptions outside the considered rows
  may exist. The local tool then looks through the whole requested window for exception-like rows as well, reports
  `exception_like_rows_in_window`, and points at `get_workflow_trace(exceptions_only=true)`, which lists them all,
  paginated. The hint knows failure words in English and Swedish and an agent's recorded status. "Credit hold
  placed" has neither, so an empty list still does not prove that nothing went wrong.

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

`search_work` (evidence layer) adds `completeness`: `all_lexical_matches_in_window`, `partial_more_pages` (with
`next_cursor`) or `no_lexical_match_in_window`, the total, the searched window, and what a lexical search never
covers (synonyms, uncaptured work, other dates, source systems). In the local tools every word of a query must occur
in a row, in any order; words in double quotes stay together. `partial_rows_added_while_paging` means a device stored
rows earlier in the order than the reader had already come; `rows_added_behind_cursor` counts them, and a new read
without a cursor shows them. "Complete" means every lexical match in that
window, never that the work is fully known. `match_fields.by_event_id` names the returned fields (never their
values) that contain a query word, so a client can tell a title hit from an app-name hit; an empty list means the
match was in a field compact mode does not return. Hosted `search_work` already reports the same per row as
`matched_fields`.

## Capture gaps

`coverage.capture_gaps` lists the longest silent stretches (two hours or more, up to ten, longest first) between
consecutive considered rows, with their total. A gap means no considered evidence in that window: the observer may
have been off, paused, filtered or outside the retrieval sample. It is not evidence that no work happened. Page
`get_workflow_trace` without a query over a gap's `from`/`until`, or use a live source system, before concluding
anything about that time. When retrieval was capped (`source_limit_reached`), `gaps_may_be_sampling_artifacts` is true: a gap may only be rows the sample skipped. Compact query-free `get_workflow_trace` pages carry the same `capture_gaps` for their own rows.

## Visits, whole periods and saved history (local MCP)

The desktop recorder writes a row at least every two minutes, and one per click and scroll. In compact mode
`get_workflow_trace`, `search_work` and `get_current_work_context` therefore merge consecutive rows about the same
window into one row with `event_type: "window_visit"`. It has the first row's `event_id`, `observed_at`, `until`, the
added-up `duration_seconds` and `rows_merged`. `limit` and `returned` count these visits; `total` and
`recorded_rows_read` count recorded rows. A labelled click, copy or paste, break or agent action is never merged, and
neither are rows about different resources or rows more than ten minutes apart. To see every recorded row, ask for the
visit's period with `detail="rich"`.

`detail="plain"` returns the period as short lines of text in `recording`: one per visit with its time, app, window title and the
buttons pressed, under a line for each day. Nothing is grouped, ranked or left out except clipboard events, the
titles' extra words (120 characters are kept) and more than six buttons in one visit, which are counted. A reply stops
after about 16,000 characters or 6,000 recorded rows; follow `next_cursor` for the rest. `query`, `limit` and
`exceptions_only` do not apply.

The first query-free page of a trace also has `period_overview`: observed seconds, visits and first and last sighting
per window title for the whole requested period, not only that page. `covers_whole_period` is false when the period
holds more than about 2,000 recorded rows.

A local trace of one or two whole days starts with `day_timeline`: what was open, in order, with start and end times.
Visits under two minutes are named inside the stretch they interrupted (`glanced_at`), or together between stretches
(`brief_visits`), so nothing seen is hidden. The single rows are then left out (`rows_left_out`); send `limit=25` to
read them. AI agents' actions are marked `by_ai_agent` and get no minutes. A form or message sent in the browser is
listed under `submitted`: it was submitted, which does not show that it was accepted.

Three days to two weeks get `days_summary` instead: the titles each day was mostly spent on. Both read rows that took
time and leave clicks and scrolls out, so a busy day does not outgrow them (up to 6,000 such rows).

When a trace call has `since`, the local reply starts with `days_covered`, which names the weekdays: "Saturday
2026-12-12 (UTC)". An AI app that worked out "Monday" as the wrong date can see it. When nothing matched, `empty_period_hint` says to send the day in words.

When the current recording has no match and no `since` was given, `get_workflow_trace` and `get_goal_context` search
the saved history the person shares with AI apps, and `scope_hint` says so. If saved history is not shared, nothing
older is read, and the hint says that earlier work may exist but cannot be seen. `get_goal_context` also searches it when
the current recording shares only some of the goal's words, and uses it when a title there shares more of them.

Goal search matches words, so a question about a time ("which file was I in yesterday?") often matches nothing. When
the goal names a day or week in English and no dates were given, the local reply starts with its `day_timeline` or
`days_summary`. If that cannot be read in full, `named_period` holds the `get_workflow_trace` call instead. Whole
days given as `since` and `until` are answered the same way. When no title shares a word with the goal but the days are shown,
`status` is `see_days_shown`. If only part of a day was given and nothing matches in it,
all dates are searched and `outside_dates` says so first: agents often send a guessed moment. When no
period is named, `around_best_match`
shows what was open just before and after the best match, which often answers "what did I do after that call?". Both
read only what the saved-history setting allows. The hosted Gateway does not do this yet.

When the person lets local AI apps read [copied text, meeting transcripts or desktop app text](CAPTURED_CONTENT.md) and some match,
`captured_text` says how many and how to read them. It never quotes them. `search_work` and `get_workflow_trace` also give
`calls_near_this_work`: when a call was transcribed during or up to 10 minutes before the work shown, and how to read it.

A number that names one thing, such as "order 7139", "invoices 455 and 456" or "ticket #4412", is looked up by itself, and
work whose title or button names it comes before everything else. Years, dates, amounts and quantities are left out. The number
must have at least three digits. The word before it is recognized in English, Swedish and German, and partly in French and Spanish;
other numbers count from four digits when nothing after them makes them a quantity. The hosted Gateway does not do this yet.

When the goal names something that is not recorded, `get_goal_context` starts with `name_check`: `not_found` for names
nothing recorded matches, `only_in_message_titles` for names seen only in mail, calendar, chat or meeting titles.
`search_work` does this too, and so does a local trace with a query. It says what was searched and that this does not
show the work did not happen. No rows are left out because of it. On the hosted Gateway it uses only what the caller
may see, so it cannot reveal that a hidden name was recorded.

`since` and `until` also take the day in words, such as "Monday", "yesterday" or "last week", because small
models often work out the wrong date. "Monday" means the most recent Monday before today.

A plain date is accepted for `since` and `until`, locally and on the hosted Gateway. As `until` it includes that whole
day. On the person's own computer, days and times are local time: replies carry the offset, such as `+01:00`, and a time
sent without a zone is read as local. The hosted Gateway uses UTC days.
