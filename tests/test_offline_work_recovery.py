"""Interrupt actual journal writes in a disposable process and restart."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = r'''
import os, sys
from pathlib import Path
from server import offline_work_store as store
from shared.history_policy import update_retention
mode, day = sys.argv[1:]
def save():
    return store.save_day(day=day, zone="UTC", confirm_self_report=True, intervals=[
        {"category":"meeting", "started_at":day+"T09:00:00+00:00", "ended_at":day+"T10:00:00+00:00"}])
if mode in {"published_restart", "retry"}:
    days = store.list_days()["days"]
    if mode == "retry":
        assert days == []
        save()
    else:
        assert len(days) == 1
        assert days[0]["intervals"][0]["category"] == "meeting"
    assert [row["local_day"] for row in store.list_days()["days"]] == [day]
    assert store.delete_range(day+"T09:00:00Z", day+"T10:00:00Z") == 1
    assert store.list_days()["days"] == []
else:
    update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=7)
    if mode == "partial":
        def partial(path, packet):
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.write(fd, b'{"partial":')
            os._exit(73)
        store.contract.write_new = partial
    elif mode == "synced":
        write = store.contract.write_new
        def synced(*args):
            write(*args)
            os._exit(73)
        store.contract.write_new = synced
    elif mode == "linked":
        link = os.link
        def linked(*args):
            link(*args)
            os._exit(73)
        os.link = linked
    elif mode == "published":
        publish = store._publish
        def published(*args):
            publish(*args)
            os._exit(73)
        store._publish = published
    save()
'''


@pytest.mark.parametrize("stage", ["partial", "synced", "linked", "published"])
def test_restart_after_process_exit(tmp_path, stage):
    if stage == "linked" and os.name == "nt":
        pytest.skip("Windows publishes by exclusive rename")
    env = dict(os.environ, WORKFLOW_OBSERVER_DATA=str(tmp_path / "data"),
               WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path / "auth"),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path / "config.json"))
    day = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
    directory = tmp_path / "auth" / "offline-work-days"
    target = directory / (day + ".json")

    def run(mode, code):
        result = subprocess.run([sys.executable, "-c", SCRIPT, mode, day], cwd=ROOT, env=env,
                                text=True, capture_output=True, timeout=60)
        assert result.returncode == code, result.stderr + result.stdout

    run(stage, 73)
    assert target.exists() == (stage in {"linked", "published"})
    assert (directory / ".owg-day-v1.pending").exists() == (stage != "published")
    run("published_restart" if target.exists() else "retry", 0)
    assert not list(directory.iterdir())


@pytest.mark.skipif(os.name != "posix", reason="POSIX link checks")
@pytest.mark.parametrize("kind", ["symlink", "hardlink"])
def test_recovery_refuses_unrelated_links(tmp_path, kind):
    from server.offline_work_store import _recover
    from shared.offline_work_log import build_day_log, write_new

    directory = tmp_path / "journal"
    directory.mkdir()
    original = tmp_path / "portable.json"
    packet = build_day_log(day="2026-09-10", zone="UTC", confirm_self_report=True, intervals=[
        {"category": "meeting", "started_at": "2026-09-10T09:00:00Z", "ended_at": "2026-09-10T10:00:00Z"}])
    write_new(original, packet)
    pending = directory / ".owg-day-v1.pending"
    if kind == "symlink":
        pending.symlink_to(original)
    else:
        os.link(original, pending)
    with pytest.raises((ValueError, FileNotFoundError)):
        _recover(directory)
    assert original.is_file() and pending.exists()


def test_other_process_cannot_recover_an_active_save(tmp_path, monkeypatch):
    from server import offline_work_store as store

    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    writer = r'''
import sys
from server import offline_work_store as store
with store._journal():
    pending = store._directory(create=True) / ".owg-day-v1.pending"
    pending.touch(mode=0o600)
    print("locked", flush=True)
    sys.stdin.readline()
    assert pending.exists()
'''
    # Shorten only the contender's lock timeout, never the active writer's.
    from functools import partial
    monkeypatch.setattr(store, "_registry_writer", partial(store._registry_writer, timeout=0.1))
    with subprocess.Popen([sys.executable, "-c", writer], cwd=ROOT, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as process:
        try:
            assert process.stdout.readline().strip() == "locked"
            with pytest.raises(ValueError, match="journal unavailable"):
                store.list_days()
        finally:
            process.communicate("\n", timeout=15)
        assert process.returncode == 0
    assert store.prune() == 0
    assert not (tmp_path / "auth/offline-work-days/.owg-day-v1.pending").exists()
