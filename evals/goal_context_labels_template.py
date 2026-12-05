"""Build a labels file for ``evals.goal_context_quality --labels`` from saved trace pages.

Run with:
    python -m evals.goal_context_labels_template --goal "Approve a supplier invoice" page1.json [page2.json ...] > labels.json

Each input is a saved ``get_workflow_trace`` response (an object with ``rows``) or a plain list of rows. Rows keep
only the fields the benchmark reads. ``relevant`` and ``exceptions`` start empty: the owner marks them.
``suggested_relevant`` (goal-context citations) and ``suggested_exceptions`` (lexical exception hints) are hints to
review, never labels; the benchmark ignores them, so copying them unreviewed would grade the ranking against itself.
"""
from __future__ import annotations

import json
import sys
from typing import Any

from gateway.goal_context import _looks_exceptional, build_goal_context

_FIELDS = ("event_id", "observed_at", "app", "event_type", "window_title", "session_id")


def _rows(payload: Any) -> list[dict[str, Any]]:
    rows = payload.get("rows") if isinstance(payload, dict) else payload
    if isinstance(payload, dict) and isinstance(payload.get("trace"), dict):
        rows = payload["trace"].get("rows")
    return [row for row in rows or [] if isinstance(row, dict) and row.get("event_id") and row.get("observed_at")]


def build_template(goal: str, pages: list[Any], *, name: str = "my_scenario") -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    pages_with_more = pages_without_pagination = duplicate_rows = unusable_rows = 0
    for page in pages:
        envelope = page.get("trace") if isinstance(page, dict) and isinstance(page.get("trace"), dict) else page
        if not isinstance(envelope, dict) or not isinstance(envelope.get("has_more"), bool):
            pages_without_pagination += 1
        elif envelope["has_more"]:
            pages_with_more += 1
        raw_rows = envelope.get("rows") if isinstance(envelope, dict) else envelope
        if not isinstance(raw_rows, list):
            raise ValueError("each saved page must contain a rows list")
        usable = _rows(page)
        unusable_rows += len(raw_rows) - len(usable)
        for row in usable:
            event_id = str(row["event_id"])
            projected = {key: row.get(key) for key in _FIELDS if row.get(key) is not None}
            previous = seen.get(event_id)
            if previous is not None:
                duplicate_rows += 1
                if any(previous[key] != value for key, value in projected.items() if key in previous):
                    raise ValueError("conflicting trace rows for the same event ID; review the saved pages")
                # Preserve the first page's projection; do not silently merge
                # fields collected under potentially different access settings.
                continue
            seen[event_id] = projected
    rows = sorted(seen.values(), key=lambda r: (str(r.get("observed_at")), str(r.get("event_id"))))
    if not rows:
        raise ValueError("no trace rows with event_id and observed_at in the given pages")
    context = build_goal_context(goal, rows, max_examples=8)
    cited = sorted({str(e["event_id"]) for ex in context["examples"] for e in ex["events"] if e.get("event_id")})
    return [{
        "name": name, "goal": goal, "rows": rows,
        "relevant": [], "exceptions": [],
        "suggested_relevant": cited,
        "suggested_exceptions": [str(r["event_id"]) for r in rows if _looks_exceptional(r)],
        "input_page_coverage": {
            "pages_supplied": len(pages), "pages_reporting_more": pages_with_more,
            "pages_without_pagination_metadata": pages_without_pagination,
            "duplicate_rows": duplicate_rows, "rows_missing_identity_or_timestamp": unusable_rows,
            "page_sequence_verified": False,
            "history_completeness_verified": False,
        },
        "labelling_note": "Mark relevant and exceptions yourself; suggestions come from the ranking being measured.",
    }]


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--goal", required=True)
    parser.add_argument("--name", default="my_scenario")
    parser.add_argument("pages", nargs="+", help="saved get_workflow_trace JSON files")
    args = parser.parse_args(argv)
    pages = []
    for path in args.pages:
        with open(path, encoding="utf-8") as handle:
            pages.append(json.load(handle))
    json.dump(build_template(args.goal, pages, name=args.name), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
