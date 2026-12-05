"""Bound hosted goal discovery to model-visible evidence before ranking."""
from __future__ import annotations

from typing import Any, Callable

from shared.evidence import rich_evidence_row
from shared.time_utils import normalize_optional_timestamp


class VisibleGoalDB:
    """Project evidence before goal selection without changing the source DB.

    Query-dependent SQL against raw titles can disclose hidden names through
    counts and inferred matches. For lexical probes, scan authorized chronology
    in bounded chunks and match only projected values. If the bound prevents a
    complete probe, the caller must explicitly report incomplete coverage.
    """

    SCAN_LIMIT = 2000
    CHUNK_SIZE = 250

    def __init__(self, source: Any, cleaner: Any, contains: Callable[[Any, str], bool],
                 *, since: str | None = None, until: str | None = None):
        self.source = source
        self.cleaner = cleaner
        self.contains = contains
        self.since = normalize_optional_timestamp(since)
        self.until = normalize_optional_timestamp(until)
        self.probe_scan_capped = False
        self.probe_candidates_scanned = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self.source, name)

    def _project(self, row: dict[str, Any]) -> dict[str, Any]:
        return self.cleaner.event(rich_evidence_row(row, include_identity=False), detail='rich')

    @staticmethod
    def _with_cursor_id(safe: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        # Internal keyset continuation must use the exact source ID. It is not
        # searched or scored and the public output is projected again.
        return safe | {'event_id': row.get('event_id')}

    def recent_rows(self, **kwargs: Any) -> list[dict[str, Any]]:
        return [self._with_cursor_id(self._project(row), row) for row in self.source.recent_rows(**kwargs)]

    def trace_rows(self, **kwargs: Any) -> list[dict[str, Any]]:
        kwargs = dict(kwargs)
        # Candidate-neighborhood expansion may request a wider window than the
        # person's selected range. Intersect every underlying read again.
        for key, limit in (('since', self.since), ('until', self.until)):
            if limit:
                requested = normalize_optional_timestamp(kwargs.get(key))
                kwargs[key] = (max if key == 'since' else min)(requested, limit) if requested else limit
        query = kwargs.get('query')
        if not query:
            return [self._with_cursor_id(self._project(row), row) for row in self.source.trace_rows(**kwargs)]
        target = max(1, min(int(kwargs.get('limit', 101)), 5001))
        params = dict(kwargs, query=None)
        found: list[dict[str, Any]] = []
        examined = 0
        while examined < self.SCAN_LIMIT and len(found) < target:
            requested = min(self.CHUNK_SIZE, self.SCAN_LIMIT - examined)
            batch = self.source.trace_rows(**(params | {'limit': requested}))
            examined += len(batch)
            self.probe_candidates_scanned += len(batch)
            for row in batch:
                safe = self._project(row)
                # Identifiers are provenance, not lexical evidence of a goal.
                content = {key: value for key, value in safe.items()
                           if key not in ('event_id', 'session_id', 'observed_at')}
                if self.contains(content, str(query).casefold()):
                    found.append(self._with_cursor_id(safe, row))
                    if len(found) == target:
                        break
            if len(found) >= target or len(batch) < requested:
                break
            params['after_at'] = batch[-1]['observed_at']
            params['after_event_id'] = batch[-1]['event_id']
        if examined >= self.SCAN_LIMIT and len(found) < target and len(batch) == requested:
            self.probe_scan_capped = True
        return found
