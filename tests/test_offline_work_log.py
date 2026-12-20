from copy import deepcopy
import json
import os

import pytest

from shared.offline_work_log import build_day_log, validate_day_log, write_new


def row(category="meeting", start="2026-12-12T09:00:00+01:00", end="2026-12-12T10:00:00+01:00"):
    return {"category": category, "started_at": start, "ended_at": end}


def build(rows):
    return build_day_log(day="2026-12-12", zone="Europe/Stockholm",
                         intervals=rows, confirm_self_report=True)


def test_self_report_separate_from_capture_and_verified_outcome(tmp_path):
    packet = build([row("paper_work", "2026-12-12T10:00:00+01:00", "2026-12-12T10:30:00+01:00"), row()])
    assert packet["summary"] == {"declared_interval_count": 2, "declared_elapsed_seconds": 5400,
                                 "declared_seconds_by_category": {"meeting": 3600, "paper_work": 1800}}
    assert packet["intervals"][0]["started_at"] == "2026-12-12T08:00:00+00:00"
    assert packet["provenance"] == "explicit_user_self_report_unverified"
    for key in ("capture_evidence", "verified_business_outcome", "labor_or_billing_verified",
                "automatic_upload", "ai_access_granted"):
        assert packet[key] is False
    assert packet["unreported_time_is_unknown"] is True
    target = tmp_path / "day.json"
    write_new(target, packet)
    assert validate_day_log(json.loads(target.read_text())) == packet
    if os.name == "posix":
        assert target.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        write_new(target, packet)


def test_requires_explicit_confirmation_and_minimized_fields():
    with pytest.raises(ValueError):
        build_day_log(day="2026-12-12", zone="Europe/Stockholm", intervals=[row()])
    with pytest.raises(ValueError):
        build([{**row(), "note": "private customer data"}])
    with pytest.raises(ValueError):
        build([row("private customer name")])


@pytest.mark.parametrize("rows", [
    [row(), row()],
    [row(), row("other", "2026-12-12T09:30:00+01:00", "2026-12-12T10:30:00+01:00")],
    [row(start="2026-12-12T09:00:00")],
    [row(start="2026-12-11T23:59:00+01:00")],
    [row(end="2026-12-13T00:01:00+01:00")],
    [row(end="2026-12-12T08:59:00+01:00")],
    [],
])
def test_invalid_or_overlapping_intervals_refused(rows):
    with pytest.raises(ValueError):
        build(rows)


def test_dst_elapsed_time_uses_real_instants():
    packet = build_day_log(day="2026-10-25", zone="Europe/Stockholm",
                           intervals=[row("meeting", "2026-10-25T02:00:00+02:00", "2026-10-25T02:30:00+01:00")],
                           confirm_self_report=True)
    assert packet["summary"]["declared_elapsed_seconds"] == 5400


def test_tampered_totals_or_permissions_rejected():
    original = build([row()])
    for key, value in (("capture_evidence", True), ("ai_access_granted", True),
                       ("summary", {"declared_elapsed_seconds": 999}), ("extra", "text")):
        packet = deepcopy(original)
        packet[key] = value
        with pytest.raises(ValueError):
            validate_day_log(packet)


def test_failed_sync_allows_retry_without_overwriting(tmp_path, monkeypatch):
    target = tmp_path / "declaration.json"
    packet = build([row()])

    def fail(_):
        raise OSError("sync failed")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fail)
        with pytest.raises(OSError, match="sync failed"):
            write_new(target, packet)
    assert not target.exists()
    write_new(target, packet)
    assert validate_day_log(json.loads(target.read_text())) == packet


@pytest.mark.skipif(os.name != "posix", reason="rename while open")
def test_failed_sync_preserves_replacement_file(tmp_path, monkeypatch):
    target = tmp_path / "declaration.json"

    def replace(_):
        target.rename(tmp_path / "original.json")
        target.write_text("unrelated")
        raise OSError("sync failed")

    monkeypatch.setattr(os, "fsync", replace)
    with pytest.raises(OSError, match="sync failed"):
        write_new(target, build([row()]))
    assert target.read_text() == "unrelated"
