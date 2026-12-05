# Hosted MCP evidence presentation contract

These rules apply to both Claude and ChatGPT over the **same OAuth-protected OWG MCP server**. This document does not grant any new access or affect local capture.

## Owner identifiers and redaction

**Policy: tokenize the authenticated owner's own identifiers in every model-facing hosted MCP tool**, including profile, observed titles, target labels, metadata, goal examples and optional shared-text snippets.

- `get_profile.id` stays a stable opaque account identifier. `get_profile.name` is an `OWNER_…` token when identity name hints are available; `get_profile.email` is `null` (not a fabricated email address).
- The public redactor uses identity hints from the *validated* OAuth token, solely to detect the owner in observed text. This never changes permission checks or actor/tenant scoping.
- Known emails become `EMAIL_…`; owner aliases become `OWNER_…`. Observed titles and target captions now **redact detected person, owner and organization spans** while preserving remaining UI text (including Swedish interface labels and PR numbers). Ambiguous single-word titlecase captions can still become opaque `TITLE_…` / `TARGET_…` tokens. Rich nested target metadata follows the same rule. `ORG_…` covers company-suffix expressions. This is deliberately more conservative than person-name dictionaries.
- Original evidence is kept in the authorized store. By default, `search_work` scans bounded authorized chronology without a query-dependent raw SQL prefilter and matches only redacted model-visible fields. A private-term classifier cannot reliably identify all names, including lowercase and multilingual names. To use `include_private_matches=true`, the **person must first turn on private-name search on the separately authenticated `/work-text` account settings page**. The default is OFF; a model-supplied flag cannot grant permission. The owner can revoke permission at any time. Opting in discloses whether a private term appears in permitted observations even when output remains pseudonymized; enterprise/mapped accounts cannot opt in. Other fields or separately opted-in shared text need their own privacy review.
- Redaction is a presentation transformation only. Original Gateway evidence is not rewritten or retroactively rescanned. The local application retains its existing access policies.
- Legacy personal-chat and private-browsing events are suppressed before hosted
  presentation and derivation. New syncs exclude personal-chat content, and
  Gateway ingestion stores only structural evidence for such events. Existing
  source records are not deleted by these protections.

Hosted `search_work` continuations are bound to the same signed-in person,
exact search text and private-search mode. Pass the returned cursor back with
those same inputs; changing them or using a cursor from before the cursor
encryption upgrade requires a fresh search. The encrypted cursor does not expose
raw continuation identifiers, and private-search consent is checked again on
every page.
Hosted `get_goal_context` also performs lexical candidate selection and ranking
on redacted values. Its bounded visible-evidence scans report when the cap was
reached, so a missing candidate is not evidence that the underlying work is
absent. Candidate-neighborhood reads remain within the requested date range.
For a resumable chronological traversal, call `get_goal_context` with
`incremental=true` and an `event_limit` from 1 to 200. Follow
`incremental_page.next_cursor` with the same goal and mode; optional
`seen_event_ids` can suppress repeated examples. Omit date filters on later
pages to inherit the cursor's original bounds. Every page ranks only its own
redacted evidence, so neighborhoods can cross page boundaries; use
query-free trace drilldown for surrounding events and verify with live sources.
`incremental_page.boundary_review` supplies query-free `trace_window` values
clipped to the effective date range for inspecting the adjoining evidence.
The windows do not assert that the events are the same task or a handoff.
If `more_examples.has_more` is true, review the page window or repeat the same
page with returned event IDs added to `seen_event_ids` before advancing. A
first-page repeat starts a new traversal, and any review window is a new read;
both can differ if evidence or permissions change. Equal-time events can make
the review window overlap adjacent pages, so deduplicate by event ID.
`uncited_source_rows` counts page events absent from returned examples; it is
not a relevance judgment. Review the page window to inspect those observations,
including exceptions that do not contain goal words.
Completing the cursor does not prove that uncaptured or unsynced work is absent.
Hosted `get_workflow_trace` also uses tool-bound continuations. Repeat the
same query on each page when a query was supplied; query-free traversals
continue with just the cursor. A search cursor cannot be used as a trace
cursor, and older unbound trace cursors require a fresh traversal. This keeps
private-name query checks effective on every request. Omit date and session
filters to inherit the cursor's original values, or repeat those values; start
a new traversal to change them. Omitting them is preferred when retention
policy has narrowed the effective date range. Current retention and access
policies still apply to every page. Filtered trace requests scan bounded
chronology and match redacted values; they do not prefilter raw private text.
Follow the cursor when the candidate scan limit is reached, even if a page has
no matching rows.

## Bounded search continuation

Hosted search cursors are opaque navigation hints, not authorization or query-policy evidence. Every effective raw trace query, including a query inherited from a continuation cursor, passes the current private-name restriction before accessing evidence. A visible-only search explicitly disables raw SQL prefiltering; a cursor cannot reinstate it.

Sparse matcher-backed pages may contain fewer matches than requested, including zero, while `has_more` remains true. Follow the returned cursor to continue scanning; when the 2,000-candidate scan bound is reached and all matches have been returned, continuation advances past the last examined candidate rather than rescanning the nonmatching suffix. Dense and query-free pages retain the small initial read. The candidate scan count is not a completeness or recorder-health guarantee.

## Repeated workflow candidates

Human candidate windows can cover unrelated websites, but genuine workflows can also cross Gmail, Sheets, and CRM. Hosted discovery **splits inferred executions on measured idle gaps (75 seconds), not on quick host changes**, and ranks by distinctiveness. Thus Gmail → Sheets → Salesforce may remain one candidate when continuous, but unrelated work after idle should not be merged. Selected execution lookup still accepts split legacy references where available. Neither split nor unsplit grouping is verified business task identity; inspect the unfiltered raw trace.

Each cluster has `cluster_quality` between 0 and 1. This is a **structural specificity score, not probability or confidence that the executions share a business task**. Generic `action:click` / `action:scroll` and single-surface similarity score low. Shared copy/paste, edit, submit or agent tool sequences are more informative.

Hosted `find_repeated_workflows` **includes low-specificity candidates by default**, explicitly reports their count and ranks distinctive patterns first. A caller may still pass `include_low_specificity=false` as an intentional precision filter, but that must never be confused with evidence absence. Canonical `get_workflow_trace` is unaffected. The local workflow behavior remains unchanged.

`surface_labels` maps each structural `surface:…` key to a vetted readable product surface where safely known; unknown/hard-to-identify surfaces remain `Other surface (redacted)`, not a guessed vendor.

## Complete evidence drilldown

`get_workflow_evidence` deliberately excerpts 12 events per execution in compact mode (100 in rich mode), rather than returning unlimited raw rows. An excerpt marked `events_truncated=true` now contains a `trace_lookup` with `since`, `until` and `session_id` if a single session is known. Call `get_workflow_trace` with those filters and follow its `next_cursor` while `has_more` is true. Use **no query** so unmatched surrounding actions are not dropped. Human boundaries and membership remain inferred even with exact filters; verify events against the source system before substantive claims.

## Payload size

Existing `detail="compact"` and `detail="rich"` remain supported. Compact now omits repeated explanatory prose while retaining observed evidence, pagination, suppression counters, required boolean authority flags and the short `_openworkgraph_security.handling` prompt-injection guidance. The **opt-in** `detail="minimal"` mode is even smaller and is accepted by tools already exposing a `detail` parameter. It projects compact events and elides repetitive explanatory fields, keeping evidence, IDs, pagination, flags and a short `contract_version` marker. Static safety instructions remain in the MCP server's instructions. Minimal does **not** weaken authentication, text-consent checks or privacy redaction. Use compact/rich if existing clients rely on verbose contracts.

## Historical goal search and coverage

`get_goal_context` samples the latest 500 actor-scoped synced rows plus up to four lexical probes over the **full permitted synced time range**. Each lexical probe pages up to 300 matching events, with a shared budget of at most 800 matching rows across probes; this is still bounded and does **not** guarantee recall. The response explicitly includes:

- `recent_tail_capped`, `lexical_probes_capped`, and `source_limit_reached`;
- `lexical_search_indexed=false` (the current LIKE search does not have a dedicated full-text index);
- `all_matching_history_found=false` and `complete_work_history=false`.

Every goal-context response also includes up to ten query-free recent raw events even when inferred or lexical examples are empty. A missing result cannot prove the work never happened. For older or uncertain cases, perform date-bounded, query-free `get_workflow_trace` pagination or use a connected source-system search. Do not silently infer that the 500-event recent tail is the entire historical record.

## Release gate

Test these contracts with synthetic users in the real Claude and ChatGPT connector sessions: OAuth and stable profile ID; profile/name/title consistency, foreign-account isolation; generic click false positives; real distinct workflows; truncated 100+ event drilldowns; stable cursor pagination; compact/rich/minimal compatibility; same-origin tool selection; optional work text disabled/enabled; and empty or sparse history. Only deploy after the repository's cross-platform regression suite passes.

## Adversarial multilingual name detection (PR #195)

- Hosted text projection now treats greetings such as `Välkommen Michaela!` and `Hello Zorina!` as contextual **PERSON** mentions, without converting `Välkommen till oss på mottagningen` or `Hello World` into sensitive tokens. The action verb `Jobbar` likewise stays readable in `Jobbar på Capio idag`, while the healthcare organization becomes an **ORG** token.
- Organization words are detected from a shared, reviewable `ORGANIZATIONS` lexicon in `server/contextual_redaction.py`; there is no one-off `Capio` regex in the hosted projector. The list is *not* complete for all possible employers or hospitals.
- `tests/fixtures/hosted_redaction_adversarial.json` is a synthetic multilingual collection for Gmail/Slack/calendar-style captions. The parameterized tests and a seeded wrapper fuzz test enforce no first-name leakage and readable safe UI/PR/path/date strings. None of these fixtures contain user transcripts or private observed text.
- A **separate optional local-only** audit (`python -m evals.optional_spacy_ner_audit --model sv_core_news_sm`) can compare spaCy PERSON/ORG predictions with the synthetic corpus if compatible language dependencies are manually installed. It is not a production MCP dependency and will not send data off-device. The official Swedish spaCy pipeline advertises NER, but is trained on news text and distributes under CC BY-SA 4.0. Before any production opt-in, independently check model licensing with legal counsel, memory and serverless cold-start costs, PII recall on consented work data, false positives in UI labels, and tail latency. Source: https://spacy.io/models/sv

This regression corpus catches known adversarial language patterns, **not** all possible proper nouns. Never describe it as a guarantee of perfect anonymization. Low false-positive rates and high redaction recall can conflict; neither can be established by a synthetic corpus alone.
