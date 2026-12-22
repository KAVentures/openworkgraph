"""A damaged config.json must never turn the never-record lists off.

The lists live in config.json. Read paths used to treat a file they could not
parse as ``{}``, so a torn or hand-broken file silently dropped the user's own
exclusions and the server recorded windows the user asked never to record,
while the recorder refused to start with a JSON traceback. Now the lists from
the last readable file apply (``config.json.last-good``), and with no copy
every window is treated as excluded.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from shared.config_file import (
    EXCLUDE_EVERYTHING,
    last_good_path,
    read_config_fail_closed,
    update_config,
)

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = {"excluded_apps": ["ReviewDesk"], "excluded_title_patterns": ["medical"],
            "excluded_browser_host_patterns": ["payroll.example"], "owner_aliases": ["Alex"],
            "ai_context": {"detail": "full", "never_redact": ["Acme"], "always_redact": ["Project Falcon"]},
            "screen_capture_mode": "full"}


def _write(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def _truncate(path: Path) -> None:
    raw = path.read_bytes()
    path.write_bytes(raw[: len(raw) // 2])


def _run(code: str, tmp_path: Path) -> str:
    env = os.environ.copy()
    env.update({"WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"), "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
                "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"), "PYTHONPATH": str(ROOT)})
    # The server reads ROOT/config.json; point it at this test's file.
    prelude = (f"import server.main as _m; from pathlib import Path as _P; "
               f"_m.CONFIG_PATH = _P({str(tmp_path / 'config.json')!r})\n")
    result = subprocess.run([sys.executable, "-c", prelude + code], cwd=ROOT, env=env, text=True,
                            capture_output=True, timeout=240)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    return result.stdout.strip()


_INGEST = r'''
import json
from server.db import init_db, connect
from server.main import EventBatch, ingest, _runtime_config
init_db()
if READ_FIRST:
    _runtime_config()  # an ordinary request while the file is still readable
raw = _m.CONFIG_PATH.read_bytes()
_m.CONFIG_PATH.write_bytes(raw[: len(raw) // 2])
events = [{"event_id": eid, "observed_at": "2026-12-19T10:00:00+00:00", "device_id": "d", "session_id": "s",
           "app": app, "window_title": title, "event_type": "focus_span", "duration_seconds": 30,
           "metadata": {"source": "desktop", "target": {"label": "Send to Anna"}}}
          for eid, app, title in [("x1", "ReviewDesk", "Chat with Anna"), ("x2", "Mail", "Q4 pipeline")]]
ingest(EventBatch(events=events))
with connect() as conn:
    rows = {r[0]: [r[1], r[2]] for r in conn.execute("SELECT event_id, app, window_title FROM events")}
print(json.dumps(rows))
'''


def test_excluded_app_stays_excluded_at_ingest_after_config_is_truncated(tmp_path):
    _write(tmp_path / "config.json", SETTINGS)
    rows = json.loads(_run("READ_FIRST = True\n" + _INGEST, tmp_path).splitlines()[-1])
    assert rows["x1"] == ["Excluded", ""]
    # Apps the user did not exclude are still recorded from the last-good lists.
    assert rows["x2"][0] == "Mail"


def test_with_no_last_good_copy_ingest_records_no_app_or_title(tmp_path):
    _write(tmp_path / "config.json", SETTINGS)
    rows = json.loads(_run("READ_FIRST = False\n" + _INGEST, tmp_path).splitlines()[-1])
    assert rows == {"x1": ["Excluded", ""], "x2": ["Excluded", ""]}


def test_a_successful_save_or_read_keeps_an_atomic_last_good_copy(tmp_path):
    path = tmp_path / "config.json"
    update_config(path, lambda cfg: cfg.update(SETTINGS))
    copy = json.loads(last_good_path(path).read_text(encoding="utf-8"))
    assert copy["settings"]["excluded_apps"] == ["ReviewDesk"]
    # Only privacy settings are copied.
    assert "owner_aliases" not in copy["settings"] and "screen_capture_mode" not in copy["settings"]

    _write(path, {**SETTINGS, "excluded_apps": ["ReviewDesk", "Payroll"]})  # edited by hand
    assert read_config_fail_closed(path).damaged is False
    assert json.loads(last_good_path(path).read_text(encoding="utf-8"))["settings"]["excluded_apps"] == [
        "ReviewDesk", "Payroll"]

    _truncate(path)
    read = read_config_fail_closed(path)
    assert read.damaged and read.last_good
    assert read.values["excluded_apps"] == ["ReviewDesk", "Payroll"]
    assert read.status()["never_record_lists"] == "last_saved_lists"
    # A damaged file never replaces the copy.
    assert json.loads(last_good_path(path).read_text(encoding="utf-8"))["settings"]["excluded_apps"] == [
        "ReviewDesk", "Payroll"]


def test_a_damaged_last_good_copy_counts_as_no_copy(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{", encoding="utf-8")
    last_good_path(path).write_text("{", encoding="utf-8")
    read = read_config_fail_closed(path)
    assert read.damaged and not read.last_good
    assert read.values["excluded_title_patterns"] == [EXCLUDE_EVERYTHING]
    assert read.status()["never_record_lists"] == "everything_excluded"


def test_a_missing_config_is_a_fresh_install_not_damage(tmp_path):
    read = read_config_fail_closed(tmp_path / "config.json")
    assert read.damaged is False and read.values == {}
    assert not last_good_path(tmp_path / "config.json").exists()


@pytest.fixture
def collector_paths(tmp_path, monkeypatch):
    from collector import main as collector

    monkeypatch.setattr(collector, "_HOST_EXCLUDED_WINDOWS", {"patterns": (), "windows": {}})
    monkeypatch.setattr(collector, "capture_business_context", lambda *_: {})
    return collector, tmp_path / "config.json"


def test_recorder_starts_on_a_torn_config_with_a_plain_message_and_the_last_good_lists(collector_paths, capsys):
    collector, path = collector_paths
    _write(path, SETTINGS)
    assert read_config_fail_closed(path).damaged is False  # e.g. the server read it earlier
    _truncate(path)

    cfg = collector.load_config(path)  # used to raise JSONDecodeError

    err = capsys.readouterr().err
    assert "settings file config.json is damaged" in err and "Traceback" not in err
    assert cfg["excluded_apps"] == ["ReviewDesk"]
    assert cfg["screen_capture_mode"] == "off"
    assert cfg["settings_file"]["damaged"] is True
    hit = collector._public_window(SimpleNamespace(app="ReviewDesk", title="Chat with Anna"), cfg)
    assert hit["excluded"] is True and hit["app"] == "Excluded" and hit["window_title"] == ""
    miss = collector._public_window(SimpleNamespace(app="Mail", title="Q4 pipeline"), cfg)
    assert miss["excluded"] is False


def test_recorder_with_no_copy_keeps_only_active_time_until_the_file_is_repaired(collector_paths):
    collector, path = collector_paths
    path.write_text('{"excluded_apps": ["ReviewDesk"', encoding="utf-8")

    cfg = collector.load_config(path)
    cache: dict = {}
    window = SimpleNamespace(app="Mail", title="Q4 pipeline")
    state = collector._live_public_window(path, cfg, cache, window)
    assert state["excluded"] is True and state["app"] == "Excluded" and state["window_title"] == ""
    assert state["business_context"] == {}
    assert cfg["settings_file"]["never_record_lists"] == "everything_excluded"
    untitled = collector._public_window(SimpleNamespace(app="Mail", title=""), cfg)
    assert untitled["excluded"] is True

    # Repaired: the file's lists apply, lists it leaves out return to the defaults.
    time.sleep(0.01)
    _write(path, {"excluded_apps": ["ReviewDesk"]})
    assert collector._live_public_window(path, cfg, cache, window)["app"] == "Mail"
    assert collector._live_public_window(
        path, cfg, cache, SimpleNamespace(app="ReviewDesk", title="x"))["excluded"] is True
    assert EXCLUDE_EVERYTHING not in cfg["excluded_title_patterns"]
    assert "password" in cfg["excluded_title_patterns"]
    assert cfg["settings_file"] == {"state": "ok", "damaged": False}


def test_damage_while_running_keeps_the_lists_in_memory_and_stops_full_screen_capture(collector_paths):
    collector, path = collector_paths
    _write(path, SETTINGS)
    cfg = collector.load_config(path)
    assert cfg["screen_capture_mode"] == "full"
    cache: dict = {}
    collector.refresh_live_exclusions(path, cfg, cache)

    time.sleep(0.01)
    _truncate(path)
    collector.refresh_live_exclusions(path, cfg, cache)
    assert cfg["excluded_apps"] == ["ReviewDesk"]
    assert cfg["screen_capture_mode"] == "off"
    assert cfg["settings_file"]["damaged"] is True


def test_status_endpoints_report_the_damaged_settings_file(tmp_path):
    _write(tmp_path / "config.json", SETTINGS)
    out = _run(r'''
import json
from server import capture_exclusions, enterprise_app
capture_exclusions._config_path = lambda: _m.CONFIG_PATH
capture_exclusions.current()
raw = _m.CONFIG_PATH.read_bytes()
_m.CONFIG_PATH.write_bytes(raw[: len(raw) // 2])
lists = capture_exclusions.current()
status = enterprise_app._capture_status()
print(json.dumps({"lists": lists, "status": status["settings_file"]}))
''', tmp_path)
    data = json.loads(out.splitlines()[-1])
    assert data["lists"]["apps"] == ["ReviewDesk"]  # the lists in force, not the defaults
    assert data["lists"]["settings_file"]["damaged"] is True
    assert "damaged" in data["lists"]["settings_file"]["message"]
    assert data["status"]["state"] == "damaged"


def test_ai_context_stays_redacted_and_keeps_always_redact_phrases(tmp_path, monkeypatch):
    from server import ai_context

    path = tmp_path / "config.json"
    monkeypatch.setenv("WORKFLOW_OBSERVER_CONFIG", str(path))
    _write(path, SETTINGS)
    assert ai_context.user_settings()["detail"] == "full"
    read_config_fail_closed(path)
    _truncate(path)
    settings = ai_context.user_settings()
    assert settings["detail"] == "redacted"
    assert settings["always_redact"] == ["Project Falcon"]
    assert settings["never_redact"] == []


def test_stored_history_is_not_rewritten_when_no_lists_can_be_read(tmp_path):
    _write(tmp_path / "config.json", {"excluded_title_patterns": []})
    out = _run(r'''
import json
from server.db import init_db, connect, harden_existing_browser_events
from server.main import _runtime_config
init_db()
with connect() as conn:
    conn.execute("INSERT INTO events(event_id, observed_at, device_id, session_id, app, window_title, event_type, metadata_json) "
                 "VALUES ('b1', '2026-12-19T10:00:00+00:00', 'd', 's', 'Browser', 'Quarterly plan', 'browser_click', "
                 "'{\"source\": \"browser_extension\", \"page\": {\"hostname\": \"docs.example\", \"title\": \"Quarterly plan\"}}')")
_m.CONFIG_PATH.write_text("{", encoding="utf-8")  # damaged, and never read while it was fine
harden_existing_browser_events(_runtime_config(), time_budget_seconds=None)
with connect() as conn:
    print(json.dumps(list(conn.execute("SELECT app, window_title FROM events WHERE event_id = 'b1'").fetchone())))
''', tmp_path)
    assert json.loads(out.splitlines()[-1]) == ["Browser", "Quarterly plan"]


_BROWSER_CONTEXT = r'''
import json
from server import work_text_capture
from server.browser_signal_routes import browser_context_with_signal_settings
work_text_capture.get_policy = lambda: {"capture_enabled": True}
if READ_FIRST:
    browser_context_with_signal_settings()  # read once while the file is fine
_m.CONFIG_PATH.write_text("{", encoding="utf-8")
print(json.dumps(browser_context_with_signal_settings()))
'''


@pytest.mark.parametrize("read_first", [False, True])
def test_browser_extension_is_told_explicitly_when_everything_is_excluded(tmp_path, read_first):
    # The match-everything title pattern is a server-side regular expression;
    # the extension gets a plain flag so it stops collecting titles, web
    # addresses and work text instead of relying on how it reads the pattern.
    _write(tmp_path / "config.json", SETTINGS)
    context = json.loads(_run(f"READ_FIRST = {read_first}\n" + _BROWSER_CONTEXT, tmp_path).splitlines()[-1])
    if read_first:  # the saved lists apply; nothing extra is withheld
        assert context["never_record_everything"] is False
        assert context["excluded_title_patterns"] == ["medical"]
        assert context["work_text_capture"] is True
    else:
        assert context["never_record_everything"] is True
        assert context["excluded_title_patterns"] == [EXCLUDE_EVERYTHING]
        assert context["work_text_capture"] is False
