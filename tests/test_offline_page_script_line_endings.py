"""Offline pages must run when Git checked their scripts out with Windows line endings.

A page allows its script by hash. Browsers turn CRLF into LF before they check
it, so a script embedded and hashed with CRLF is blocked by its own page.
"""
import importlib
from pathlib import Path

import pytest

EVALS = Path(__file__).resolve().parents[1] / 'evals'
MODULES = sorted(path.stem for path in EVALS.glob('*.py') if "'sha256-" in path.read_text(encoding='utf-8')
                 or '\'sha256-"' in path.read_text(encoding='utf-8') or "\\'sha256-" in path.read_text(encoding='utf-8'))


def test_every_offline_page_is_covered():
    assert len(MODULES) == 14


@pytest.mark.parametrize('name', MODULES)
def test_script_is_the_same_with_windows_line_endings(name, tmp_path, monkeypatch):
    module = importlib.import_module('evals.' + name)
    load = module._script if hasattr(module, '_script') else module._asset
    expected = load()
    assert '\r' not in expected
    for source in EVALS.glob('*.js'):
        raw = source.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        (tmp_path / source.name).write_bytes(raw)
    if hasattr(module, 'SCRIPT_PATH'):
        monkeypatch.setattr(module, 'SCRIPT_PATH', tmp_path / module.SCRIPT_PATH.name)
    else:
        monkeypatch.setattr(module, '__file__', str(tmp_path / 'module.py'))
    assert load() == expected
