"""Batch candidate boundaries retain the single-path custody semantics."""
from pathlib import Path

import pytest

from evals import task_context_pilot_workspace_review as output


def test_candidate_batch_preserves_single_target_behavior(tmp_path):
    protected = [tmp_path / 'sources' / 'source.json', tmp_path / 'retained']
    candidates = [tmp_path / 'outputs' / 'one.json', tmp_path / 'outputs' / 'two.json']
    for candidate in candidates:
        output.disjoint_outputs([candidate], protected)
    output.disjoint_outputs([output.OutputTargets(*candidates)], protected)


@pytest.mark.parametrize('bad', [
    'sources/source.json', 'sources', 'sources/source.json/child',
    'retained', 'retained/nested.json',
])
def test_one_bad_candidate_refuses_entire_batch(tmp_path, bad):
    protected = [tmp_path / 'sources' / 'source.json', tmp_path / 'retained']
    safe = tmp_path / 'outputs' / 'safe.json'
    target = tmp_path / bad
    with pytest.raises(ValueError):
        output.disjoint_outputs([target], protected)
    with pytest.raises(ValueError):
        output.disjoint_outputs([output.OutputTargets(safe, target)], protected)
    with pytest.raises(ValueError):
        output.disjoint_outputs([output.OutputTargets(target, safe)], protected)


def test_nested_batches_flatten_and_do_not_create_paths(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    candidates = output.OutputTargets(a, output.OutputTargets(a, b), b)
    assert candidates.paths == (a, b)
    output.disjoint_outputs([candidates], [tmp_path / 'protected'])
    assert not a.exists() and not b.exists()


def test_symlink_alias_refused_in_batch(tmp_path):
    source = tmp_path / 'retained'
    source.mkdir()
    alias = tmp_path / 'alias'
    try:
        alias.symlink_to(source, target_is_directory=True)
    except OSError:
        pytest.skip('Symbolic links unavailable')
    with pytest.raises(ValueError):
        output.disjoint_outputs([output.OutputTargets(tmp_path / 'safe', alias / 'child')], [source])


@pytest.mark.parametrize('invalid', [(), (None,), (['a', 'b'],)])
def test_invalid_candidate_population_refused(invalid):
    with pytest.raises((ValueError, TypeError)):
        output.OutputTargets(*invalid)


def test_batch_is_not_a_writable_path_or_protected_source(tmp_path):
    candidates = output.OutputTargets(tmp_path / 'a', tmp_path / 'b')
    with pytest.raises(TypeError):
        Path(candidates)
    with pytest.raises(TypeError):
        output.disjoint_outputs([tmp_path / 'c'], [candidates])
