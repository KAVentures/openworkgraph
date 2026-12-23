from __future__ import annotations

import atexit
import os
import shutil
import socket
import tempfile
import time
from pathlib import Path

import pytest

from fixture_snapshots import pytest_fixture_setup, pytest_runtest_call  # noqa: F401

# Test storage must be selected before test modules import server.db because
# server.db fixes DATA_DIR/DB_PATH at import time.
_TEST_ROOT = Path(tempfile.mkdtemp(prefix="owg-test-"))
_LOCAL_DATA = _TEST_ROOT / "local"
_GATEWAY_DATA = _TEST_ROOT / "gateway"
_AUTH_DATA = _TEST_ROOT / "auth"
_SCRATCH = _TEST_ROOT / "tmp"
for path in (_LOCAL_DATA, _GATEWAY_DATA, _AUTH_DATA, _SCRATCH):
    path.mkdir(parents=True, exist_ok=True)

# Route ad-hoc tempfile use (including subprocesses, which inherit TMPDIR) into
# this run's root and remove it when the run ends, so repeated local and CI
# runs do not accumulate data under /tmp. pytest's own tmp_path is unaffected.
# Set OWG_KEEP_TEST_ROOT=1 to keep the directory for debugging.
os.environ["TMPDIR"] = str(_SCRATCH)

# Replies show times on the computer's own clock. Pin it, so the expected times hold on every computer.
os.environ["TZ"] = "UTC"
if hasattr(time, "tzset"):
    time.tzset()
tempfile.tempdir = None
if os.environ.get("OWG_KEEP_TEST_ROOT") != "1":
    atexit.register(shutil.rmtree, _TEST_ROOT, ignore_errors=True)

os.environ["WORKFLOW_OBSERVER_DATA"] = str(_LOCAL_DATA)
os.environ["WORKFLOW_OBSERVER_AUTH_DIR"] = str(_AUTH_DATA)
os.environ["OWG_GATEWAY_DATABASE_URL"] = f"sqlite:///{_GATEWAY_DATA / 'openworkgraph_gateway.db'}"


# These need the app's real port, 8787, and skip or fail when it is busy. When tests run in
# parallel they take turns, so none of them is skipped because of another.
_NEEDS_APP_PORT = {
    "test_linux_install_lifecycle.py",
    "test_macos_notarization_readiness_v0224.py",
    "test_windows_uninstall_integrations.py",
    "test_windows_upgrade_keeps_user_data.py",
}
_TURN_PORT = 48787  # held only as a sign; the system frees it even if a worker crashes


@pytest.fixture(autouse=True)
def _take_turns_on_the_app_port(request):
    if "PYTEST_XDIST_WORKER" not in os.environ or Path(str(request.fspath)).name not in _NEEDS_APP_PORT:
        yield
        return
    deadline = time.monotonic() + 1800
    while True:
        turn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            turn.bind(("127.0.0.1", _TURN_PORT))
            break
        except OSError:
            turn.close()
            assert time.monotonic() < deadline, "another test kept the app port for 30 minutes"
            time.sleep(0.2)
    try:
        yield
    finally:
        turn.close()


@pytest.fixture(autouse=True)
def _isolate_analytics_summary_cache():
    """Never let a cached analytics summary cross a pytest test boundary.

    Production invalidation is keyed to the append-only DB revision. Tests also
    monkeypatch event loaders and temporarily swap DB paths, operations that do
    not exist in production and therefore are not represented by that revision.
    Clearing only at test boundaries preserves the production cache contract
    while ensuring one synthetic fixture cannot answer a later monkeypatched test.
    """
    from server import analytics

    analytics.clear_summary_cache()
    try:
        yield
    finally:
        analytics.clear_summary_cache()


@pytest.fixture(autouse=True)
def _isolate_agent_ingestion_database(request):
    """Keep agent-ingestion persistence tests from polluting legacy analytics tests.

    The established test suite shares one temporary DB within a pytest process.
    Agent-ingestion tests intentionally write canonical rows, so give only those
    modules their own DB and clear the append-only analytics cache at both boundaries.
    """
    isolated_modules = {
        "test_agent_ingestion_v059.py",
        "test_agent_native_routes_v060.py",
        "test_agent_ingress_boundaries_v084.py",
        "test_agent_delivery_v098.py",
        "test_agent_coverage_v099.py",
        "test_agent_enrichment_v0100.py",
        "test_agent_session_continuity_v0109.py",
    }
    if Path(str(request.fspath)).name not in isolated_modules:
        yield
        return

    from server import analytics
    from server import db as server_db

    original = server_db.DB_PATH
    isolated_dir = Path(tempfile.mkdtemp(prefix="owg-agent-test-", dir=str(_TEST_ROOT)))
    server_db.DB_PATH = isolated_dir / "agent-evidence.db"
    # Their events have fixed dates. An earlier test that starts the app on an empty store leaves the
    # new-install policy ("keep 7 days") in the shared data folder, which would drop them.
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(isolated_dir))
    analytics.clear_summary_cache()
    server_db.init_db()
    try:
        yield
    finally:
        monkeypatch.undo()
        analytics.clear_summary_cache()
        server_db.DB_PATH = original


@pytest.fixture
def isolated_evidence_db(tmp_path, monkeypatch):
    """Redirect local evidence storage for one test without reloading server.db."""
    from server import db

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    return db


@pytest.fixture
def raw_main_app(monkeypatch):
    """server.main.app without the middleware that importing server.secure_app adds.

    secure_app installs its authentication middleware on the shared main.app object.
    Tests that check main's own origin and host guards would otherwise depend on
    whether an earlier in-process test imported secure_app.
    """
    from server import main

    def foreign(middleware):
        dispatch = getattr(middleware, "kwargs", {}).get("dispatch")
        return dispatch is not None and dispatch.__module__ != "server.main"

    monkeypatch.setattr(main.app, "user_middleware",
                        [m for m in main.app.user_middleware if not foreign(m)])
    monkeypatch.setattr(main.app, "middleware_stack", None)
    return main.app
