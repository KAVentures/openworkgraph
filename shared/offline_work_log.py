"""Explicit, portable offline-work day declaration, never captured telemetry.

The user chooses a new local file. No microphone, recorder, network, evidence
store, or AI permission is used. Intervals are self-reported, not verified
working time, employee performance, or independently confirmed outcomes.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

FORMAT = "owg.offline-work-day.v1"
CATEGORIES = ("meeting", "phone_call", "paper_work", "field_work",
              "in_person_service", "training", "travel_for_work", "other")
MAX_INTERVALS = 96
MAX_BYTES = 64 * 1024


def _instant(value: Any) -> datetime:
    if type(value) is not str or len(value) > 40 or "T" not in value:
        raise ValueError("invalid timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.microsecond:
        raise ValueError("timestamp needs an explicit offset and whole seconds")
    return parsed.astimezone(timezone.utc)


def _day_bounds(day: str, zone: str) -> tuple[datetime, datetime]:
    if type(day) is not str or len(day) != 10 or type(zone) is not str or not 1 <= len(zone) <= 80:
        raise ValueError("invalid date or time zone")
    local_day = date.fromisoformat(day)
    if local_day.isoformat() != day:
        raise ValueError("use ISO calendar date")
    tz = ZoneInfo(zone)
    start = datetime.combine(local_day, time.min, tz).astimezone(timezone.utc)
    end = datetime.combine(local_day + timedelta(days=1), time.min, tz).astimezone(timezone.utc)
    if end <= start:
        raise ValueError("calendar day does not have positive elapsed time")
    return start, end


def build_day_log(*, day: str, zone: str, intervals: Any,
                  confirm_self_report: bool = False) -> dict:
    if confirm_self_report is not True:
        raise ValueError("explicit self-report confirmation required")
    start, end = _day_bounds(day, zone)
    if not isinstance(intervals, list) or not 1 <= len(intervals) <= MAX_INTERVALS:
        raise ValueError("invalid interval count")
    rows = []
    for item in intervals:
        if not isinstance(item, dict) or set(item) != {"category", "started_at", "ended_at"}:
            raise ValueError("only fixed-category intervals are allowed")
        category = item["category"]
        if type(category) is not str or category not in CATEGORIES:
            raise ValueError("invalid offline work category")
        a, b = _instant(item["started_at"]), _instant(item["ended_at"])
        if not start <= a < b <= end:
            raise ValueError("interval must be positive and within the selected local day")
        rows.append((a, b, category))
    rows.sort()
    if any(right[0] < left[1] for left, right in zip(rows, rows[1:])):
        raise ValueError("overlapping or duplicate declared intervals")
    totals: Counter[str] = Counter()
    output = []
    for a, b, category in rows:
        seconds = int((b - a).total_seconds())
        totals[category] += seconds
        output.append({"category": category, "started_at": a.isoformat(),
                       "ended_at": b.isoformat(), "declared_elapsed_seconds": seconds})
    return {
        "format": FORMAT,
        "local_day": day,
        "time_zone": zone,
        "provenance": "explicit_user_self_report_unverified",
        "intervals": output,
        "summary": {
            "declared_interval_count": len(output),
            "declared_elapsed_seconds": sum(totals.values()),
            "declared_seconds_by_category": dict(sorted(totals.items())),
        },
        "capture_evidence": False,
        "verified_business_outcome": False,
        "labor_or_billing_verified": False,
        "unreported_time_is_unknown": True,
        "automatic_upload": False,
        "ai_access_granted": False,
    }


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _read(stream) -> Any:
    raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("day log input exceeds size limit")
    return json.loads(raw, object_pairs_hook=_unique_pairs)


def validate_day_log(packet: Any) -> dict:
    if not isinstance(packet, dict):
        raise ValueError("invalid day log")
    rows = packet.get("intervals")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_INTERVALS:
        raise ValueError("invalid day log intervals")
    minimal = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"category", "started_at", "ended_at", "declared_elapsed_seconds"}:
            raise ValueError("invalid day log interval")
        minimal.append({key: row[key] for key in ("category", "started_at", "ended_at")})
    expected = build_day_log(day=packet.get("local_day"), zone=packet.get("time_zone"),
                             intervals=minimal, confirm_self_report=True)
    # Canonical serialization distinguishes booleans from integers and rejects
    # tampered derived totals, provenance, extra fields or permissions.
    if json.dumps(packet, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True, allow_nan=False):
        raise ValueError("day log does not match canonical declaration")
    return expected


def write_new(path: Path, packet: dict) -> None:
    raw = (json.dumps(validate_day_log(packet), indent=2, allow_nan=False) + "\n").encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("day log exceeds size limit")
    if not path.is_absolute():
        raise ValueError("use an explicit absolute output path")
    # New private regular file only. The caller must select a private local
    # directory; no claim of protection against same-user malware or backups.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    created = None
    try:
        with os.fdopen(fd, "wb") as target:
            created = os.fstat(target.fileno())
            if target.write(raw) != len(raw):
                raise OSError("incomplete declaration write")
            target.flush()
            os.fsync(target.fileno())
    except OSError:
        # Close before unlinking on Windows. Do not remove a replacement
        # file if the original name changed during error recovery.
        try:
            if created is not None and os.path.samestat(created, path.lstat()):
                path.unlink()
        except FileNotFoundError:
            pass
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    record = sub.add_parser("record", help="create a private day log from JSON intervals on stdin")
    record.add_argument("--day", required=True)
    record.add_argument("--zone", required=True)
    record.add_argument("--out", type=Path, required=True)
    record.add_argument("--confirm-self-report", action="store_true")
    review = sub.add_parser("review", help="validate and show aggregate totals from an existing declaration")
    review.add_argument("--input", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "record":
            if args.confirm_self_report is not True:
                raise ValueError("confirmation required")
            packet = build_day_log(day=args.day, zone=args.zone, intervals=_read(sys.stdin.buffer),
                                   confirm_self_report=True)
            write_new(args.out, packet)
        else:
            with args.input.open("rb") as source:
                packet = validate_day_log(_read(source))
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, UnicodeError, ZoneInfoNotFoundError):
        print("Offline work declaration refused; check date, intervals, confirmation and file path.", file=sys.stderr)
        return 2
    print(json.dumps({"format": FORMAT, "provenance": packet["provenance"],
                      "summary": packet["summary"], "unreported_time_is_unknown": True},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
