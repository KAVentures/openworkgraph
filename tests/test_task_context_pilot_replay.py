"""A reused pilot check must notice every change a full check would notice."""
import os
import threading
import time

import pytest

from evals import task_context_pilot_replay as replay

MODES = [pytest.param(True, marks=pytest.mark.skipif(os.name != 'posix', reason='needs change times')),
         False]


@pytest.fixture(params=MODES, ids=['change-times', 'before-and-after'])
def source(tmp_path, request, monkeypatch):
    monkeypatch.setattr(replay, 'CHANGE_TIMES', request.param)
    replay.clear()
    root = tmp_path / 'source'
    root.mkdir()
    (root / 'a.json').write_bytes(b'one')
    (root / 'b.json').write_bytes(b'two')
    calls = []

    @replay.unchanged_sources
    def check(folder, target=None):
        calls.append(target)
        replay.note(folder / 'receipt.json')
        names = sorted(path.name for path in folder.iterdir())
        return {'names': names, 'raw': [(folder / name).read_bytes() for name in names]}

    settle()
    yield root, check, calls
    replay.clear()
    for path in (root, root / 'a.json'):  # Windows does not delete what is read-only
        if path.exists():
            path.chmod(0o700)


def settle():
    time.sleep(0.08)


def prime(calls, function, *args):
    """Compute until the result can be reused, then forget how many calls that took."""
    result = function(*args)
    if not replay.CHANGE_TIMES:
        assert function(*args) == result
    calls.clear()
    return result


def test_unchanged_sources_are_checked_but_not_recomputed(source):
    root, check, calls = source
    first = prime(calls, check, root)
    assert check(root) == first and calls == []


def test_callers_cannot_change_a_reused_result(source):
    root, check, calls = source
    prime(calls, check, root)['raw'].clear()
    check(root)['raw'].clear()
    assert check(root)['raw'] == [b'one', b'two'] and calls == []


def same_size(root):
    (root / 'a.json').write_bytes(b'ONE')


def same_size_and_time(root):
    path = root / 'a.json'
    info = path.stat()
    path.write_bytes(b'ONE')
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))


# Windows keeps only the read-only flag of a mode.
def permissions(root):
    if os.name == 'nt':
        return (root / 'a.json').chmod(0o444)
    (root / 'a.json').chmod(0o644 if (root / 'a.json').stat().st_mode & 0o777 != 0o644 else 0o600)


def folder_permissions(root):
    root.chmod(0o555 if os.name == 'nt' else 0o711)


def replaced(root):
    (root / 'new').write_bytes(b'one')
    os.replace(root / 'new', root / 'a.json')


def hard_link(root):
    os.link(root / 'a.json', root.parent / 'alias')


def added(root):
    (root / 'c.json').write_bytes(b'three')


def moved_behind_link(root):
    real = root.parent / 'elsewhere'
    root.rename(real)
    root.symlink_to(real)


@pytest.mark.parametrize('change', [same_size, same_size_and_time, permissions, folder_permissions,
                                    replaced, hard_link, added, moved_behind_link])
def test_every_change_to_the_sources_forces_a_new_check(source, change):
    root, check, calls = source
    prime(calls, check, root)
    change(root)
    result = check(root)
    assert len(calls) == 1
    assert result['raw'] == [path.read_bytes() for path in sorted(root.iterdir())]


def test_removed_source_is_refused_again(source):
    root, check, calls = source
    prime(calls, check, root)
    (root / 'a.json').unlink()
    assert check(root)['names'] == ['b.json'] and len(calls) == 1


def test_a_file_that_appears_where_absence_mattered_forces_a_new_check(source, tmp_path):
    calls = []
    missing = tmp_path / 'source' / 'receipt.json'

    @replay.unchanged_sources
    def interrupted():
        calls.append(1)
        replay.note(missing)
        return not missing.exists()

    assert prime(calls, interrupted) and interrupted() and calls == []
    missing.write_bytes(b'{}')
    assert not interrupted() and len(calls) == 1


def test_a_different_or_redirected_target_forces_a_new_check(source, tmp_path):
    root, check, calls = source
    target = tmp_path / 'out'
    prime(calls, check, root, target)
    check(root, target)
    assert calls == []
    target.symlink_to(root)
    check(root, target)
    check(root, tmp_path / 'other')
    assert len(calls) == 2


def test_relative_paths_are_not_confused_between_folders(source, tmp_path, monkeypatch):
    calls = []

    @replay.unchanged_sources
    def named(path):
        calls.append(1)
        return str(path.resolve())

    from pathlib import Path
    results = []
    for name in ('x', 'y'):
        (tmp_path / name).mkdir()
        monkeypatch.chdir(tmp_path / name)
        results.append(named(Path('report.json')))
    assert results == [str(tmp_path / name / 'report.json') for name in ('x', 'y')]


def test_changes_below_a_nested_check_reach_the_outer_check(source):
    root, check, calls = source
    outer_calls = []

    @replay.unchanged_sources
    def outer(folder):
        outer_calls.append(1)
        return check(folder)['raw']

    prime(calls, check, root)
    prime(outer_calls, outer, root)
    outer(root)
    assert calls == outer_calls == []
    same_size(root)
    assert outer(root) == [b'ONE', b'two'] and len(outer_calls) == 1


def test_a_source_changed_during_the_check_is_not_reused(source):
    root, _, _ = source
    contents = iter([b'11111', b'22222', b'33333', b'44444'])
    calls = []

    @replay.unchanged_sources
    def disturbed():
        calls.append(1)
        raw = (root / 'a.json').read_bytes()
        (root / 'b.json').read_bytes()
        editor = threading.Thread(target=(root / 'a.json').write_bytes, args=(next(contents),))
        editor.start()  # someone else edits the file after it was read
        editor.join()
        return raw

    results = [disturbed() for _ in range(3)]
    assert results == [b'one', b'11111', b'22222'] and len(calls) == 3


def test_refusals_writes_and_just_changed_files_are_never_reused(source, tmp_path):
    root, check, calls = source
    counts = {'refuse': 0, 'write': 0}

    @replay.unchanged_sources
    def refuse():
        counts['refuse'] += 1
        raise ValueError('refused')

    @replay.unchanged_sources
    def write():
        counts['write'] += 1
        (tmp_path / 'log').write_bytes(b'x')
        return True

    for _ in range(2):
        with pytest.raises(ValueError):
            refuse()
        write()
    assert counts == {'refuse': 2, 'write': 2}
    same_size(root)
    check(root)
    check(root)
    assert len(calls) == 2
