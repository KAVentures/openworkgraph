"""Offline checks for the package-migration acceptance script and launcher copy rules."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import package_migration_acceptance as acceptance  # noqa: E402

LAUNCHER = ROOT / "platform" / "distribution" / "launchers" / "START_ON_MAC.command"


def test_script_uses_the_launchers_exclude_patterns():
    rsync = LAUNCHER.read_text(encoding="utf-8").split("rsync -a --delete", 1)[1].split('"$SOURCE_DIR/"', 1)[0]
    assert tuple(re.findall(r"--exclude '([^']+)'", rsync)) == acceptance.LAUNCHER_EXCLUDES


def test_every_tracked_file_reaches_an_upgraded_installation():
    # rsync patterns without a leading slash match at any depth: a tracked
    # "data/" folder or "config.json" anywhere in the tree would never be
    # copied into an existing installation, or removed from it.
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    skipped = [path for path in tracked.splitlines() if acceptance.excluded(path, is_dir=False)]
    # Optional clipboard and meeting programs are left out of installations on purpose.
    assert [path for path in skipped if not path.startswith("addons/")] == []


def test_launcher_copy_keeps_private_state_and_removes_stale_files(tmp_path):
    source, target = tmp_path / "new", tmp_path / "install"
    (source / "apps" / "desktop").mkdir(parents=True)
    (source / "apps" / "desktop" / "start.py").write_text("new start")
    (source / "apps" / "desktop" / "config.example.json").write_text("{}")
    (source / "server").mkdir()
    (source / "server" / "app.py").write_text("new")
    for private in ("data/workflow_observer.db", ".venv/bin/python", "config.json", "config.json.last-good",
                    ".config.json.lock", ".config-pending.tmp", "server/__pycache__/x.pyc"):
        (target / private).parent.mkdir(parents=True, exist_ok=True)
        (target / private).write_text("keep")
    (target / "server" / "removed.py").write_text("stale")

    acceptance.launcher_copy(source, target)

    assert (target / "server" / "app.py").read_text() == "new"
    assert (target / "start.py").read_text() == "new start"
    assert not (target / "server" / "removed.py").exists()
    for private in ("data/workflow_observer.db", ".venv/bin/python", "config.json", "config.json.last-good",
                    ".config.json.lock", ".config-pending.tmp", "server/__pycache__/x.pyc"):
        assert (target / private).read_text() == "keep"


def test_embedded_acceptance_scripts_compile():
    # The seed, verify, live and fresh-install legs run in the private
    # installation's interpreter; a syntax error would only show there.
    for name in ("SEED", "VERIFY", "LIVE", "FRESH"):
        compile(getattr(acceptance, name), f"<{name}>", "exec")


def test_fresh_install_leg_checks_ai_access_defaults_off():
    for key in ("fresh_ai_access_default_off", "fresh_capture_stored_while_ai_off", "fresh_bearer_cannot_enable_ai_access",
                "fresh_tool_refused_while_off", "fresh_tool_ok_after_enable"):
        assert f'"{key}"' in acceptance.FRESH


def test_live_leg_drives_saved_client_configurations():
    # The launcher file is what client installers save; secure_stdio is the
    # legacy entry point kept for configurations from before v0.87.
    assert '"mcp_server", "launcher.py"' in acceptance.LIVE
    assert '"mcp_server.secure_stdio"' in acceptance.LIVE
    assert (ROOT / "mcp_server" / "launcher.py").is_file()
    assert (ROOT / "mcp_server" / "secure_stdio.py").is_file()


def test_uninstall_leg_inputs_are_valid_and_the_launcher_copies_its_scripts():
    for relative, text in acceptance.CLIENT_FILES.items():
        assert acceptance._parsed(relative, text)
    launcher = LAUNCHER.read_text(encoding="utf-8")
    for name in acceptance.ROOT_COPIES:
        assert (ROOT / name).is_file()
        assert f'cp "$SOURCE_DIR/{name}" "$INSTALL_DIR/{Path(name).name}"' in launcher
