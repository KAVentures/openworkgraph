from __future__ import annotations

from datetime import datetime, timezone

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def trace_instant_microseconds(value: object) -> int | None:
    """Return an ISO timestamp as UTC microseconds, or None if malformed.

    Naive legacy evidence is interpreted as UTC, matching SQLite's date
    functions. New gateway input still requires an explicit timezone.
    """
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        delta = parsed.astimezone(timezone.utc) - _EPOCH
        return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    except (ValueError, TypeError, OverflowError):
        return None


def trace_utc_day(value: object) -> str | None:
    """Return the UTC calendar day without rounding subsecond timestamps."""
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).date().isoformat()
    except (ValueError, TypeError, OverflowError):
        return None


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
