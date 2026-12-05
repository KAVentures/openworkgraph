"""Compare optimized private path checks with the original pairwise semantics."""
import itertools
import random
from pathlib import Path

import pytest

from evals import task_context_pilot_path_boundaries as boundary


def brute_cross(left, right):
    left = [Path(path).resolve() for path in left]
    right = [Path(path).resolve() for path in right]
    return all(a != b and a not in b.parents and b not in a.parents
               for a in left for b in right)


def brute_population(values):
    return all(brute_cross([a], [b]) for a, b in itertools.combinations(values, 2))


def allowed(call, *args):
    try:
        call(*args)
    except ValueError:
        return False
    return True


def test_randomized_equivalence(tmp_path):
    rng = random.Random(261663)
    values = [tmp_path, tmp_path.parent]
    values.extend(tmp_path.joinpath(*parts) for length in range(1, 4)
                  for parts in itertools.product(('a', 'b', 'c'), repeat=length))
    for _ in range(300):
        left = rng.choices(values, k=rng.randrange(9))
        right = rng.choices(values, k=rng.randrange(9))
        assert allowed(boundary.disjoint_outputs, left, right) == brute_cross(left, right)
        assert allowed(boundary.disjoint_population, left) == brute_population(left)
        if left:
            assert allowed(boundary.disjoint_outputs, [boundary.OutputTargets(*left)], right) == brute_cross(left, right)


def test_empty_cross_and_population_are_valid(tmp_path):
    boundary.disjoint_outputs([], [tmp_path])
    boundary.disjoint_outputs([tmp_path], [])
    boundary.disjoint_population([])


def test_cross_allows_internal_duplicates_but_population_does_not(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    boundary.disjoint_outputs([a, a], [b, b])
    with pytest.raises(ValueError):
        boundary.disjoint_population([a, a])


def test_cross_allows_internal_nesting_but_population_does_not(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    boundary.disjoint_outputs([a, a / 'nested'], [b])
    with pytest.raises(ValueError):
        boundary.disjoint_population([a, a / 'nested'])


@pytest.mark.parametrize('bad', ['source', 'source/nested', 'source/nested/data', '.'])
def test_batch_rejects_one_overlapping_candidate(tmp_path, bad):
    protected = [tmp_path / 'source' / 'nested']
    safe = tmp_path / 'safe'
    with pytest.raises(ValueError):
        boundary.disjoint_outputs([boundary.OutputTargets(safe, tmp_path / bad)], protected)


def test_symlink_alias_and_normalized_path_are_rejected(tmp_path):
    target = tmp_path / 'target'
    target.mkdir()
    alias = tmp_path / 'alias'
    try:
        alias.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip('Symbolic links unavailable')
    with pytest.raises(ValueError):
        boundary.disjoint_population([alias, target])
    with pytest.raises(ValueError):
        boundary.disjoint_outputs([boundary.OutputTargets(tmp_path / 'safe', alias / 'child')], [target])
    with pytest.raises(ValueError):
        boundary.disjoint_population([target, tmp_path / 'a' / '..' / 'target'])


def test_flatten_candidate_batch(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    group = boundary.OutputTargets(a, boundary.OutputTargets(a, b), b)
    assert group.paths == (a, b)
    assert not a.exists() and not b.exists()
    with pytest.raises(TypeError):
        Path(group)
    with pytest.raises(TypeError):
        boundary.disjoint_outputs([tmp_path / 'safe'], [group])


def test_large_population_has_single_resolution_per_path(tmp_path, monkeypatch):
    original = Path.resolve
    seen = []

    def tracked(path, *args, **kwargs):
        seen.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'resolve', tracked)
    values = [tmp_path / 'files' / str(i) for i in range(500)]
    boundary.disjoint_population(values)
    assert len(seen) == len(values)
    seen.clear()
    other = [tmp_path / 'other' / str(i) for i in range(100)]
    boundary.disjoint_outputs([boundary.OutputTargets(*values)], other)
    assert len(seen) == len(values) + len(other)
