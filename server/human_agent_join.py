from __future__ import annotations

"""Describe human capture temporally overlapping agent runs.

Both streams are already in the local store; temporal overlap does not prove
that the same person initiated an agent run or that the activities are related.

* ``during``: while the agent ran, how much the person was engaged, away, and
  in which *kind* of app (terminal, editor, browser, communication, AI
  assistant, other). App categories only: no titles, no app names.
* ``after``: from the end of a run to the next turn in the same session (at most
  two hours), the same measures, plus what the hook saw change in the project
  between the turns (``between_turns``: files changed, how many of them the
  agent had edited, whether HEAD moved).

Human capture and agent observation are separate choices; when there is no
human evidence in a window, the fields say so rather than implying zero.
"""

from collections import defaultdict
from bisect import bisect_left
from datetime import datetime, timedelta
from itertools import groupby
import math
from typing import Any

MAX_AFTER_SECONDS = 2 * 3600
_CATEGORIES = (
    ("terminal", ("terminal", "iterm", "warp", "alacritty", "kitty", "ghostty", "wezterm", "hyper", "powershell", "cmd.exe", "konsole", "tmux")),
    ("editor", ("visual studio code", "code", "cursor", "pycharm", "intellij", "webstorm", "xcode", "sublime", "vim", "emacs", "zed",
                "android studio", "rider", "goland", "clion", "fleet", "windsurf", "nova", "phpstorm", "rubymine", "datagrip")),
    ("ai_assistant", ("claude", "chatgpt", "copilot", "gemini", "perplexity")),
    ("browser", ("chrome", "safari", "firefox", "arc", "edge", "brave", "opera", "vivaldi", "chromium")),
    ("communication", ("slack", "teams", "mail", "outlook", "zoom", "discord", "messages", "telegram", "whatsapp", "meet", "signal")),
)


def app_category(app: Any) -> str:
    name = str(app or "").strip().lower()
    if not name:
        return "other"
    for category, needles in _CATEGORIES:
        for needle in needles:
            if name == needle or name.startswith(needle + " ") or (len(needle) > 4 and needle in name):
                return category
    return "other"


def _ts(value: Any) -> float | None:
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return parsed.timestamp() if parsed.tzinfo else None
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _human_spans(raw_events: list[dict[str, Any]]) -> list[tuple[float, float, str, float | None]]:
    """(start, end, category, engaged fraction) for human focus and away spans."""
    spans: list[tuple[float, float, str, float | None]] = []
    for event in raw_events:
        if str(event.get("source") or "") == "agent" or str(event.get("event_type") or "").startswith("agent_"):
            continue
        kind = str(event.get("event_type") or "")
        if kind not in {"focus_span", "away_span"}:
            continue
        start = _ts(event.get("observed_at"))
        try:
            duration = float(event.get("duration_seconds") or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if start is None or not math.isfinite(duration) or duration <= 0:
            continue
        if kind == "away_span":
            spans.append((start, start + duration, "away", 0.0))
            continue
        meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
        activity = meta.get("activity") if isinstance(meta.get("activity"), dict) else {}
        try:
            engaged = float(activity.get("engaged_seconds"))
            fraction = engaged / duration if math.isfinite(engaged) and 0 <= engaged <= duration else None
        except (TypeError, ValueError, OverflowError):
            fraction = None
        spans.append((start, start + duration, app_category(event.get("app")), fraction))
    spans.sort(key=lambda span: (span[0], span[1], span[2]))
    return spans


class _SpanIndex:
    """Block index over start-sorted spans, preserving long overlaps."""

    BLOCK_SIZE = 128

    def __init__(self, spans: list[tuple[float, float, str, float | None]]) -> None:
        self.spans = spans
        self.starts = [span[0] for span in spans]
        self.max_ends = [max(span[1] for span in spans[i:i + self.BLOCK_SIZE])
                         for i in range(0, len(spans), self.BLOCK_SIZE)]

    def overlapping(self, start: float, end: float):
        right = bisect_left(self.starts, end)
        for block in range((right + self.BLOCK_SIZE - 1) // self.BLOCK_SIZE):
            if self.max_ends[block] <= start:
                continue
            begin = block * self.BLOCK_SIZE
            for span in self.spans[begin:min(begin + self.BLOCK_SIZE, right)]:
                if span[1] > start:
                    yield span


def _window(spans: list[tuple[float, float, str, float | None]], start: float, end: float,
            *, index: _SpanIndex | None = None) -> dict[str, Any] | None:
    if end <= start:
        return None
    by_category: dict[str, float] = defaultdict(float)
    engaged = away = observed = overlap_seconds = engagement_unknown = 0.0
    boundaries: list[tuple[float, int, int, str, float | None]] = []
    original_bounds: dict[int, tuple[float, float]] = {}
    for s, e, category, fraction in index.overlapping(start, end) if index is not None else spans:
        if e <= start:
            continue
        if s >= end:
            break
        left, right = max(s, start), min(e, end)
        if right <= left:
            continue
        identity = len(boundaries) // 2
        original_bounds[identity] = (s, e)
        boundaries.extend(((left, 1, identity, category, fraction),
                           (right, -1, identity, category, fraction)))
    active: dict[int, tuple[str, float | None, float, float]] = {}
    prior: float | None = None
    known_focus = False
    prorated = False
    boundaries.sort(key=lambda item: (item[0], item[1], item[2]))
    for when, changes in groupby(boundaries, key=lambda item: item[0]):
        if prior is not None and when > prior and active:
            duration = when - prior
            observed += duration
            if len(active) > 1:
                # Conflicting or duplicate sensors cannot establish how to
                # allocate this interval. Do not double-count or guess.
                overlap_seconds += duration
            else:
                category, fraction, span_start, span_end = next(iter(active.values()))
                if category == "away":
                    away += duration
                elif fraction is None:
                    engagement_unknown += duration
                else:
                    known_focus = True
                    engaged += duration * fraction
                    by_category[category] += duration * fraction
                    if 0 < fraction < 1 and (prior > span_start or when < span_end):
                        prorated = True
        for _at, kind, identity, category, fraction in changes:
            if kind == 1:
                original_start, original_end = original_bounds[identity]
                active[identity] = (category, fraction, original_start, original_end)
            else:
                active.pop(identity, None)
        prior = when
    if observed <= 0:
        return {"human_capture_observed": False}
    result = {
        "human_capture_observed": True,
        "engaged_seconds": round(engaged, 1) if known_focus or not (overlap_seconds or engagement_unknown) else None,
        "away_seconds": round(away, 1) if observed > overlap_seconds else None,
        "by_category": {k: round(v, 1) for k, v in sorted(by_category.items(), key=lambda kv: -kv[1]) if v >= 1},
    }
    if overlap_seconds or engagement_unknown:
        result.update({
            "overlapping_capture_seconds": round(overlap_seconds, 1),
            "engagement_unknown_seconds": round(engagement_unknown, 1),
            "activity_totals_incomplete": True,
            "uncertain_intervals_excluded_from_totals": True,
        })
    if prorated:
        result["engaged_seconds_prorated_from_partial_spans"] = True
    return result


def human_context(groups: list[list[dict[str, Any]]], raw_events: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Per agent-run group index: ``{"during": ..., "after": ...}`` when anything is known."""
    from .context_execution_linkage import _meta

    spans = _human_spans(raw_events)
    span_index = _SpanIndex(spans)
    runs: list[tuple[int, str, float, float, dict[str, Any] | None]] = []
    children: set[int] = set()
    for index, events in enumerate(groups):
        times = [_ts(event.get("observed_at")) for event in events]
        if not times or any(value is None for value in times):
            continue
        start, end = min(times), max(times)
        _first_meta, first_trace = _meta(events[0])
        run_id = str(first_trace.get("run_id") or "")
        if ":sub:" in run_id or run_id.startswith("sub:"):
            children.add(index)  # a subagent run lives inside its parent's turn
        between = None
        for event in events:
            meta, _trace = _meta(event)
            if meta.get("operation") == "run_started" and isinstance(meta.get("between_turns"), dict):
                between = meta["between_turns"]
                break
        runs.append((index, str(events[0].get("session_id") or ""), start, end, between))

    by_session: dict[str, list[tuple[int, str, float, float, dict[str, Any] | None]]] = defaultdict(list)
    for run in runs:
        by_session[run[1]].append(run)

    out: dict[int, dict[str, Any]] = {}
    for session_runs in by_session.values():
        session_runs.sort(key=lambda r: r[2])
        eligible = [(run[2], position, run) for position, run in enumerate(session_runs) if run[0] not in children]
        eligible_keys = [(at, position) for at, position, _run in eligible]
        for position, (index, _sid, start, end, _between) in enumerate(session_runs):
            context: dict[str, Any] = {}
            during = _window(spans, start, end, index=span_index) if spans else None
            if during is not None:
                context["during"] = during
            next_index = bisect_left(eligible_keys, (end, position + 1))
            following = None if index in children or next_index >= len(eligible) else eligible[next_index][2]
            if following is not None and following[2] - end <= MAX_AFTER_SECONDS:
                after = (_window(spans, end, following[2], index=span_index) if spans else None) or {}
                after["gap_seconds"] = round(following[2] - end, 1)
                if following[4]:
                    after["between_turns"] = following[4]
                context["after"] = after
            if context:
                context["association"] = {
                    "basis": "temporal_overlap_in_local_evidence",
                    "same_person_or_task_verified": False,
                    "activity_proves_agent_supervision": False,
                }
                out[index] = context
    return out


__all__ = ["app_category", "human_context"]
