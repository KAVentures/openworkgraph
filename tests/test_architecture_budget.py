from pathlib import Path

import pytest

from scripts import check_architecture_budget as guard


@pytest.fixture
def source_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    for name in ("server", "gateway"):
        (tmp_path / name).mkdir()
    return tmp_path


def test_counts_files_not_matches_and_ignores_cache(source_tree, capsys):
    server = source_tree / "server"
    (server / "routes.py").write_text('@app.get("/")\n@app.post("/")\n', encoding="utf-8")
    cache = server / "__pycache__"
    cache.mkdir()
    (cache / "ignored.py").write_bytes(b"\xff")
    assert guard.count_files(guard.REGISTRAR) == (1, [str(Path("server") / "routes.py")])
    assert guard.main() == 0
    assert "import_registrars: 1" in capsys.readouterr().out


def test_invalid_utf8_fails_instead_of_skipping(source_tree, capsys):
    (source_tree / "gateway" / "broken.py").write_bytes(b"\xff")
    assert guard.main() == 1
    result = capsys.readouterr()
    assert "Architecture budget scan incomplete" in result.err
    assert "broken.py" in result.err
    assert "(budget" not in result.out


def test_missing_source_root_fails(source_tree, capsys):
    (source_tree / "gateway").rmdir()
    assert guard.main() == 1
    assert "Architecture budget scan incomplete" in capsys.readouterr().err


def test_unreadable_source_fails(source_tree, monkeypatch, capsys):
    file = source_tree / "server" / "routes.py"
    file.touch()
    original = Path.read_text

    def denied(path, *args, **kwargs):
        if path == file:
            raise PermissionError("denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", denied)
    assert guard.main() == 1
    assert "routes.py" in capsys.readouterr().err


def test_budget_excess_still_fails(source_tree, monkeypatch, capsys):
    (source_tree / "server" / "routes.py").write_text('@app.get("/")', encoding="utf-8")
    monkeypatch.setitem(guard.BUDGETS, "import_registrars", 0)
    assert guard.main() == 1
    assert "Architecture budget exceeded" in capsys.readouterr().err


def test_directory_traversal_error_fails(source_tree, monkeypatch, capsys):
    def failed_walk(root, *, onerror):
        onerror(PermissionError("cannot enumerate source directory"))
        yield  # pragma: no cover

    monkeypatch.setattr(guard.os, "walk", failed_walk)
    assert guard.main() == 1
    assert "Architecture budget scan incomplete" in capsys.readouterr().err
