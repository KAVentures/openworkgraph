# Tracking a reviewed AI proposal as an automation idea

See `EXTERNAL_AI_PROPOSAL_CONTRACT.md` for the proposal format and review.

`POST /v1/automation-pipeline/from-proposal` (local dashboard session, JSON up
to 16 MiB) takes `{"title", "evidence", "evidence_sha256", "proposal"}`, re-runs
the structural review server-side (a client-asserted review is never accepted)
and creates an automation-pipeline idea with source kind
`external_ai_proposal`. The idea keeps the goal text as its description and a
`proposal_review` summary of digests and counts; the evidence and other
proposal sections are not stored. The idea then follows the normal
assess → approve → project → journey flow; nothing is authorized by creation.

In the dashboard, the automation pipeline card has an **Add from an AI
proposal** section: choose the exported `WORKFLOW_EVIDENCE.json` and the
proposal JSON, name the idea, and choose **Check and add idea**. Files are read
in the browser and sent only to the local workspace.

The proposal is pinned to the exact evidence the AI read. If it read that evidence over
MCP, choose the saved `get_workflow_evidence` result (the whole JSON object, including
`proposal_request`), not a new dashboard export: the two are different documents and the
import refuses the wrong one.

## Implementation ranking

`GET /v1/automation-pipeline/ranking[?team=][&order=]` (dashboard session) ranks open ideas by
modeled hours per month × ease score / 100; unassessed ideas come last. `order=payback` ranks by
the upper payback months (shortest first) and `order=modeled_value` by modeled monthly value within
each currency (values in different currencies are never compared); ideas without the needed inputs
come last, and ties go to fewer unknowns. The CSV export takes the same `order`.

Planning takes up to ten reviewer-entered `risks` (description, likelihood and impact of
low/medium/high, optional mitigation). They appear in `entered_assumptions` and the CSV
`assumed_risks` column as judgments, never as calculations; a high-impact risk without a
mitigation is listed as an unknown. Each entry keeps
four kinds of input apart: `deterministic` (calculated values), `entered_assumptions`
(the reviewer's inputs and budget), `observed_evidence` (pinned evidence digest and cited
event counts, or a linked process) and `ai_authored` (proposal digest and goal summary,
never marked verified). `unknowns` lists what a reviewer still has to resolve: missing
assessment, budget or owner, compliance review, unfinished dependencies, no evidence link,
and the proposal's review-attention findings. No savings are claimed and ranking authorizes nothing.

Planning accepts an optional cost range (`budget.amount_high`, with `amount` as the low end)
and an optional `hourly_cost` of the human work. From these, `deterministic` adds
`cost_range`, `modeled_monthly_value` (modeled hours × hourly cost) and
`payback_months_range` (cost range ÷ monthly value). Currencies are never converted: when the
budget and hourly cost differ, payback is left out and listed as an unknown, as is a missing
hourly cost. These are calculations on entered assumptions, not measured savings.

When the pinned evidence export carries trace windows, the idea keeps an
`observed_human_baseline`: the median, minimum and maximum minutes of its human runs (agent
runs excluded). Membership is inferred, so this is an indication, not a measured case
time. The ranking lists an unknown when the assessment's minutes per case is more than twice,
or less than half, that median.

## Shadow evaluation on a process-linked idea

`POST /v1/automation-pipeline/{idea_id}/shadow-evaluation` with
`{"report": <openworkgraph.shadow-evaluation.v1>, "expected_revision": n}` (dashboard
session, 256 KiB) records a shadow-run summary on an idea added from a saved process.
The report must name the idea's exact process revision and its specification hash is
rechecked against the current export. Only counts, case categories and digests are kept;
per-case rows are not stored. The summary stays a customer-supplied, unverified
evaluation. Attaching one to an approved idea returns it to assessing, as a new assessment does. The ranking lists "no shadow evaluation",
unmatched cases and a missing exception case as unknowns.

`GET /v1/automation-pipeline/ranking.csv[?team=]` exports the same ranking for spreadsheet review, with
columns prefixed `calculated_`, `assumed_`, `observed_`, `shadow_` and `ai_` so the kinds of input stay
apart; typed text is guarded against spreadsheet formulas. The ranking view has a download button.

## Linking a saved process

An idea from an AI proposal has no process, so it cannot take a shadow evaluation or export an
agent project. Once a person has designed and saved the process in the process catalog,
`POST /v1/automation-pipeline/{idea_id}/process-link` with `workflow_id`, `revision`,
`content_sha256` and `expected_revision` links that exact revision (dashboard session). The
revision is resolved from the local catalog, so a changed or unknown revision is refused. A link
is set once; a different process is a new idea. Linking an approved idea returns it to
assessing, like a new assessment or shadow evaluation.

## Human baseline beside reported runs

The observed human baseline also records `distinct_contributors`, the number of distinct actors
(else devices) its runs came from, as a count only. When every observed human run comes from one
person or device, the ranking lists that as an unknown. The baseline also records
`observed_span_days` between its first and last human run. Because the evidence holds a sample of
runs, the observed runs per 30 days (or per span, if longer) are a floor on volume: when the
assumed cases per month fall below that floor, the ranking lists it as an unknown.

The idea journey (`GET /v1/automation-pipeline/{id}/journey`) includes `baseline_comparison`.
The human side is the observed median of human runs from the pinned evidence (membership
inferred) or, without one, the reviewer's entered minutes per case. The automation side counts
only runs whose own report declared the specification of a linked, matching project: status
counts, succeeded and handed-to-human shares, and the median reported duration (given only
when one specification is involved, since medians cannot be merged). `reported_minus_human_minutes`
is a side-by-side difference over different cases and clocks; `same_cases_compared`,
`durations_measured_by_owg` and `savings_claimed` are always false, and handed-to-human runs
are listed as an unknown because their human time is not reported.

An approval made with a shadow evaluation pins that evaluation's `spec_sha256` and `suite_sha256`
in the history entry. While the idea stays approved or implemented, `baseline_comparison` reports
`approved_spec_sha256` and `runs_on_unapproved_spec`, the reported runs that declared a different
specification; such runs are listed as an unknown and noted on the journey's runs stage.

## Review attention on record references

`review_attention.runs_without_record_reference` lists the excerpted runs whose events carry no
exact record reference (computed from the pinned evidence's own events). Their case link is
unknown, not absent; the ranking lists their count as an unknown.

## Evidence drift since review

An idea from an AI proposal keeps a content-free `evidence_fingerprint`: the family keys of the
reviewed runs, a digest and a hashed step set per step sequence, and the end of the latest run.
`GET /v1/automation-pipeline/{id}/evidence-drift` (dashboard session) derives runs from local
evidence observed after that point. A run is related when it has a reviewed family key or shares
at least 60% of its steps (Jaccard) with a reviewed step sequence, since family keys follow exact
structure. The result counts related runs and those that followed a step sequence the review
never saw, with up to 20 of their execution IDs. Drift is a prompt to re-review: the review,
approval and idea are unchanged, and no drift does not prove the process is unchanged. The
proposal review panel has a **Check for evidence drift since review** button.

`GET /v1/automation-pipeline/evidence-drift` checks every AI-proposal idea that a newer revision
does not supersede, reading local evidence once from the earliest reviewed end time; each idea
still counts only runs that started after its own reviewed evidence. Ideas with the most runs on
unseen step sequences sort first. An idea whose reviewed evidence has no timezone-aware end time
is listed with `checkable: false` and no counts. The ranking area has a **Check evidence drift
for AI-proposal ideas** button whose rows open each idea.

## Revising an idea from a newer proposal

When drift or review calls for a new proposal, send it to `from-proposal` with
`"supersedes": {"idea_id": ..., "expected_revision": n}`. The new idea goes through the same
citation review, starts unassessed and records `supersedes` (the earlier idea and its proposal
digest). The earlier idea keeps its state, assessment and any approval; it only gains
`superseded_by` and a history note, so a revision never changes a decision silently. An idea can
be revised once, unless its revision is deleted; revise the latest idea instead. The ranking lists
a superseded idea as an unknown. In the dashboard, **Add a revised proposal for this idea** fills
the proposal section for this.

## Journey timeline

The journey also returns `timeline`: when the idea was added, first approved, first exported as
an agent project, and when the first reported run started (as reported by the automation), with
elapsed hours from the idea to each. A time before the idea existed gives no hours rather than a
negative value. This is calendar time for pilot comparison, not implementation effort
(`elapsed_time_is_implementation_effort` is always false). Approval history keeps its latest 100
entries, so a very old first approval can fall out of it.
