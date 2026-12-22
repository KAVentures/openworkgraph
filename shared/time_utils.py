from __future__ import annotations

from datetime import datetime, time, timezone


def normalize_timestamp(value: str) -> str:
    """Parse an ISO-8601 timestamp and return a canonical UTC string.

    OpenWorkGraph accepts offsets such as ``+02:00`` and ``Z`` at API boundaries,
    but stores/compares timestamps in one UTC representation so lexical ordering
    is chronological. Naive timestamps are rejected because their instant is
    ambiguous.
    """
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("timestamp is required")
    candidate = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        parsed = datetime.fromisoformat(candidate)
    except Exception as exc:
        raise ValueError("timestamp must be valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone offset or Z")
    utc = parsed.astimezone(timezone.utc)
    # Fixed-width microseconds make text ordering safe in SQLite/PostgreSQL TEXT.
    return utc.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def normalize_optional_timestamp(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    return normalize_timestamp(str(value))


def complete_query_bound(value: str, *, end: bool = False) -> str:
    """Read a search bound the way people and AI apps write it.

    A plain date as the end means that whole day, and a time without a zone is
    UTC, like the times OpenWorkGraph returns. Anything else is returned as it
    is. For search bounds only: a recorded event must state its exact instant.
    """
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw)
    except ValueError:
        return value
    if parsed.tzinfo is not None:
        return value
    if end and len(raw) <= 10:  # YYYY-MM-DD, YYYYMMDD or YYYY-Www-D
        parsed = datetime.combine(parsed, time.max)
    return parsed.replace(tzinfo=timezone.utc).isoformat()


def normalize_query_bound(value: str | None, *, end: bool = False) -> str | None:
    if value is None or not str(value).strip():
        return None
    return normalize_timestamp(complete_query_bound(str(value), end=end))
