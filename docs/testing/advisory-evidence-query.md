# Bounded local evidence query and exact source navigation

The advisory status timeline is a complete private categorical report
over an explicitly declared snapshot population. The query tool provides
a smaller, deterministic view for an operator or a separately authorized
external AI context workflow. It does not transmit anything, authenticate
a new recipient or establish permission to share even the compact output.

## Query

Run:

    python -m evals.task_context_pilot_delivery_advisory_evidence_query --help

Provide the original descriptor, source, plan, prepared batch, workbench,
timeline index and timeline bundle flags with independently retained pins.
Select one query kind:

- `packet`: one observation per original packet per retained snapshot.
- `transition`: one observation per original packet per adjacent pair.
- `round`: one observation per explicitly declared retained intake round
  per snapshot. Repeated pins across snapshots are deliberately not deduplicated.

Filter with repeated `--packet-number`, `--first-snapshot`,
`--last-snapshot`, and `--selection all|selected|outside_selection`.
Transition queries may also use `--change changed|unchanged|appended|truncated|replaced`.
The changed filter includes categorical portfolio, chain, review-count,
member-count and local operation differences in addition to retained
round declaration changes. For transition windows both endpoints must
fall inside the requested range.

Page limits are `--max-rows` (1–100) and `--max-bytes` (4096–131072).
An observation is never partially emitted to satisfy a limit. The page
contains the exact original row population, matching rows, exclusions,
page offset and remaining matching count. A page's completeness concerns
only this explicitly declared query population, not historical completeness.

Run `preview --confirm-local` for the page digest. Add
`--show-private-json` to see the canonical page on stdout. Pass its exact
`next_cursor` JSON with `--cursor-json` to continue with identical query
arguments and source pins. Cursors are deterministic offsets bound to
query and timeline digests, not signed access tokens or proof of earlier
page receipt. For a full scan, start without a cursor and follow each
returned continuation in order.

To retain one page locally, use `export` with `--output` (a new private
file) and `--page-sha256` set to the preview digest. `verify` recomputes
the exact same canonical bytes. The page serialization uses sorted keys,
ASCII escaping, no whitespace or trailing newline; its page digest hashes
the canonical object without the digest field itself. The stdout display
adds a newline, so use export for exact retained bytes.

## Navigate original custody

Run:

    python -m evals.task_context_pilot_delivery_advisory_evidence_locator --help

Supply the exact same original source and query flags (including the
same cursor if applicable), the independent `--page-sha256`, and one
one-based `--row-number` within that page. Add `--confirm-local`.
The locator recomputes the original page rather than trusting a copied
row or a supplied path.

The result identifies exact status report, bundle, status index and
portfolio index references for each applicable snapshot. Selected
packets include original packet and fixed roster references; round
rows include the exact retained declaration and intake bundle.
Transition rows keep both endpoint sources distinct.

By default only the location digest is printed. `--show-private-json`
displays categorical references. The explicit additional
`--include-private-paths` flag includes canonical local paths for
operator inspection. That mode is private and is not suitable for
external AI distribution. Logical artifact digests and raw-byte
digests are separately labeled.

The query and locator do not export original response bodies, captured
content, member identities, reviewer identities or notes. Digests are
not anonymization or credentials. All results remain private until
separately authorized under the organization's actual data policy.
No provider activity, semantic truth, actual authorization, successful
outcome or independent chronology is inferred.
