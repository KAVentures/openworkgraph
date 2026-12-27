"""Windows refuses to replace a file while another program reads it. Settings that others read must wait, not fail."""
from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WRITERS = ["shared.capture_control", "shared.config_file", "shared.discovery_scope", "shared.evidence_deletion",
           "shared.history_policy", "shared.recording_limits", "server.evidence_delete", "server.work_text_capture"]


@pytest.mark.parametrize("name", WRITERS)
def test_files_that_other_programs_read_are_replaced_with_patience(name):
    calls = [ast.unparse(node.func) for node in ast.walk(ast.parse((ROOT / f"{name.replace('.', '/')}.py").read_text(encoding="utf-8")))
             if isinstance(node, ast.Call)]
    assert "replace_file" in calls
    assert calls.count("os.replace") == (1 if name == "shared.config_file" else 0)


def test_it_waits_for_the_reader(tmp_path, monkeypatch):
    config_file = importlib.import_module("shared.config_file")
    source, target, tries = tmp_path / "new", tmp_path / "settings.json", []
    source.write_text("new"), target.write_text("old")
    real = config_file.os.replace

    class Windows:
        name = "nt"

        @staticmethod
        def replace(old, new):
            tries.append(old)
            if len(tries) < 4:
                raise PermissionError(13, "being used by another process")
            real(old, new)

    monkeypatch.setattr(config_file, "os", Windows)
    monkeypatch.setattr(config_file.time, "sleep", lambda _seconds: None)
    config_file.replace_file(str(source), target)
    assert target.read_text() == "new" and len(tries) == 4
