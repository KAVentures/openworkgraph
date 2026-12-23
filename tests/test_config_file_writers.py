"""Every writer of config.json shares one lock and never overwrites a damaged file.

The never-record lists, screen capture, AI context and Gateway settings live in
the same file. Two saves of different sections must both survive, and a save
over a file that cannot be parsed must be refused instead of replacing the
user's other settings with that one section.
"""
from __future__ import annotations

import asyncio
import json
import os
import threading
from pathlib import Path

import pytest

# basic_mode_routes registers middleware, which must happen before any test starts the app.
from server import ai_context, basic_mode_routes, capture_exclusions, screen_capture_settings

DAMAGED = b'{"owner_aliases": ["Alex"], "excluded_apps": ["Payroll"'


@pytest.fixture
def config(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "config.json"
    monkeypatch.setenv("WORKFLOW_OBSERVER_CONFIG", str(path))
    monkeypatch.setattr(capture_exclusions, "_config_path", lambda: path)
    if hasattr(screen_capture_settings, "_config_path"):
        monkeypatch.setattr(screen_capture_settings, "_config_path", lambda: path)
    monkeypatch.setattr(ai_context, "effective_detail", lambda: {})
    return path


def _both_read_before_either_writes(monkeypatch) -> None:
    """Hold each writer at its replace until the other has also read, if it can."""
    barrier = threading.Barrier(2, timeout=1.0)
    real_replace = os.replace

    def replace(src, dst, *args, **kwargs):
        if Path(dst).name == "config.json":
            try:
                barrier.wait()
            except threading.BrokenBarrierError:
                pass  # A correct lock keeps the other writer out until this one is done.
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "replace", replace)


def _run_concurrently(*calls) -> None:
    errors: list[BaseException] = []

    def run(call):
        try:
            call()
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(call,)) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not errors, errors


def test_concurrent_saves_of_different_sections_keep_both_changes(config, monkeypatch):
    config.write_text(json.dumps({"owner_aliases": ["Alex"]}), encoding="utf-8")
    _both_read_before_either_writes(monkeypatch)

    _run_concurrently(
        lambda: capture_exclusions.update({"apps": ["Acme Payroll"]}),
        lambda: ai_context.save_user_settings(always_redact=["Project Falcon"]),
    )

    saved = json.loads(config.read_text(encoding="utf-8"))
    assert saved["excluded_apps"] == ["Acme Payroll"]
    assert saved["ai_context"]["always_redact"] == ["Project Falcon"]
    assert saved["owner_aliases"] == ["Alex"]


def test_concurrent_never_record_and_gateway_saves_keep_both_changes(config, monkeypatch):
    from connector.control import set_local_agent_sharing

    config.write_text(json.dumps({"gateway": {"enabled": True, "url": "https://gw.example"}}), encoding="utf-8")
    _both_read_before_either_writes(monkeypatch)

    _run_concurrently(
        lambda: capture_exclusions.update({"title_words": ["salary"]}),
        lambda: set_local_agent_sharing(config, True),
    )

    saved = json.loads(config.read_text(encoding="utf-8"))
    assert saved["excluded_title_patterns"] == ["salary"]
    assert saved["gateway"]["local_policy"]["allow_agent_events"] is True
    assert saved["gateway"]["url"] == "https://gw.example"


def _assert_refused_and_kept(config: Path, save) -> None:
    with pytest.raises(Exception) as caught:
        save()
    assert "damaged" in str(caught.value)
    assert config.read_bytes() == DAMAGED
    assert sorted(p.name for p in config.parent.iterdir() if not p.name.endswith(".lock")) == ["config.json"]


@pytest.mark.parametrize("save", [
    lambda path: capture_exclusions.update({"apps": ["Acme Payroll"]}),
    lambda path: screen_capture_settings.update({"ocr_enabled": True}),
    lambda path: ai_context.save_user_settings(detail="redacted"),
], ids=["never_record", "screen_capture", "ai_context"])
def test_save_over_a_damaged_file_is_refused_and_keeps_it(config, save):
    config.write_bytes(DAMAGED)
    _assert_refused_and_kept(config, lambda: save(config))


def test_gateway_saves_over_a_damaged_file_are_refused_before_any_change(config, tmp_path, monkeypatch):
    from connector import service
    from connector.control import set_local_agent_sharing

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    contacted: list[str] = []

    class NoNetwork:
        def __init__(self, *args, **kwargs):
            contacted.append("gateway")
            raise AssertionError("the Gateway must not be contacted when the config cannot be saved")

    monkeypatch.setattr(service.httpx, "Client", NoNetwork)
    config.write_bytes(DAMAGED)

    _assert_refused_and_kept(config, lambda: set_local_agent_sharing(config, True))
    _assert_refused_and_kept(config, lambda: service.enroll_endpoint(
        config, gateway_url="https://gw.example", organization_id="org", enrollment_token="t"))
    _assert_refused_and_kept(config, lambda: service.disconnect_endpoint(config, require_remote_revoke=False))
    assert contacted == []


def test_missing_file_is_created_with_only_the_saved_section(config):
    capture_exclusions.update({"hosts": ["https://Bank.example/login"]})
    assert json.loads(config.read_text(encoding="utf-8")) == {"excluded_browser_host_patterns": ["bank.example"]}


class _Request:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


@pytest.mark.parametrize("route,payload", [
    ("put_capture_exclusions", {"apps": ["Acme Payroll"]}),
    ("put_screen_capture", {"ocr_enabled": True}),
])
def test_privacy_routes_report_a_damaged_settings_file(config, route, payload):
    from fastapi import HTTPException

    config.write_bytes(DAMAGED)
    with pytest.raises(HTTPException) as caught:
        asyncio.run(getattr(basic_mode_routes, route)(_Request(payload)))
    assert caught.value.status_code == 409
    assert "damaged" in caught.value.detail and "left unchanged" in caught.value.detail
    assert config.read_bytes() == DAMAGED


def test_ai_context_route_reports_a_damaged_settings_file(config, monkeypatch):
    from server import ai_context_routes

    monkeypatch.setattr(ai_context_routes, "_is_ai_request", lambda request: False)
    config.write_bytes(DAMAGED)
    response = asyncio.run(ai_context_routes.update_ai_context(_Request({"never_redact": ["Acme"]})))
    assert response.status_code == 409
    assert "damaged" in json.loads(response.body)["detail"]
    assert config.read_bytes() == DAMAGED


def test_writers_in_separate_processes_do_not_lose_updates(tmp_path):
    import subprocess
    import sys

    path = tmp_path / "config.json"
    path.write_text(json.dumps({"keep": True}), encoding="utf-8")
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from shared.config_file import update_config\n"
        "path, tag = Path(sys.argv[1]), sys.argv[2]\n"
        "for i in range(40):\n"
        "    update_config(path, lambda cfg, i=i: cfg.__setitem__(f'{tag}{i}', i))\n"
    )
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(root)}
    procs = [subprocess.Popen([sys.executable, "-c", code, str(path), tag], cwd=root, env=env)
             for tag in ("a", "b")]
    assert [proc.wait(timeout=120) for proc in procs] == [0, 0]
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["keep"] is True
    assert sorted(k for k in saved if k != "keep") == sorted([f"a{i}" for i in range(40)] + [f"b{i}" for i in range(40)])


def test_nested_update_in_one_thread_does_not_deadlock(tmp_path):
    from shared.config_file import update_config

    path = tmp_path / "config.json"

    def outer(cfg):
        update_config(path, lambda inner: inner.__setitem__("inner", 1))
        cfg["outer"] = 1

    update_config(path, outer)
    assert json.loads(path.read_text(encoding="utf-8"))["outer"] == 1
