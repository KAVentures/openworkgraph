"""Independent exhaustive reference checks for bounded partial lineage feasibility."""
from itertools import combinations, product
import random

import pytest

from evals import checkpoint_evidence_partial_lineage as lineage


def _row(ordinal, origin, stage=None, request=None):
    return {'packet_ordinal': ordinal, 'origin': origin,
            'stage_ordinal': stage, 'stage_request_ordinal': request}


def _compositions(n):
    if n == 0:
        yield ()
    for first in range(1, n+1):
        for rest in _compositions(n-first):
            yield (first, *rest)


def _complete_reference(total, maximum):
    """Enumerate positive stage sizes and explicit request combinations."""
    for original in range(2, total-1):
        for selected in range(1, total-original):
            appended = total-original-selected
            for selected_sizes in _compositions(selected):
                for appended_sizes in _compositions(appended):
                    sizes = selected_sizes+appended_sizes
                    if max(sizes) > maximum:
                        continue
                    choices = [list(combinations(range(1, maximum+1), size)) for size in sizes]
                    for requests in product(*choices):
                        rows = [('original', None, None)]*original
                        for stage, group in enumerate(requests, 1):
                            origin = 'selected_stage' if stage <= len(selected_sizes) else 'appended_stage'
                            rows.extend((origin, stage, request) for request in group)
                        yield tuple(rows)


def _observed(values, ordinals):
    return {i: _row(i, *values[i-1]) for i in ordinals}


def _matches(values, observed):
    return all(values[i-1] == (row['origin'], row['stage_ordinal'], row['stage_request_ordinal'])
               for i, row in observed.items())


def test_complete_reference_and_sparse_partial_subsets():
    rng = random.Random(1663)
    checked = 0
    for total in range(4, 9):
        complete = list(_complete_reference(total, 2))
        assert complete
        for values in complete:
            lineage.check_packet_lineage(total, _observed(values, range(1, total+1)), 2)
            ordinals = [i for i in range(1, total+1) if rng.choice((True, False))]
            lineage.check_packet_lineage(total, _observed(values, ordinals), 2)
            checked += 2
    assert checked > 1000


def test_random_partial_lineage_against_independent_complete_reference():
    rng = random.Random(247)
    for total in range(4, 7):
        maximum = 3
        complete = list(_complete_reference(total, maximum))
        for _ in range(600):
            observed = {}
            for ordinal in range(1, total+1):
                if rng.randrange(3) == 0:
                    continue
                origin = rng.choice(('original', 'selected_stage', 'appended_stage'))
                observed[ordinal] = _row(ordinal, origin,
                    None if origin == 'original' else rng.randrange(1, total-1),
                    None if origin == 'original' else rng.randrange(1, maximum+1))
            possible = any(_matches(values, observed) for values in complete)
            if possible:
                lineage.check_packet_lineage(total, observed, maximum)
            else:
                with pytest.raises(ValueError):
                    lineage.check_packet_lineage(total, observed, maximum)


@pytest.mark.parametrize('total,observed,maximum', [
    (4, {1: _row(1, 'appended_stage', 2, 1)}, 5),
    (4, {4: _row(4, 'selected_stage', 1, 1)}, 5),
    (4, {3: _row(3, 'original')}, 5),
    (5, {3: _row(3, 'selected_stage', 2, 1)}, 5),
    (6, {3: _row(3, 'selected_stage', 1, 1),
         5: _row(5, 'selected_stage', 1, 2)}, 5),
    (6, {4: _row(4, 'appended_stage', 2, 3),
         6: _row(6, 'appended_stage', 2, 5)}, 4),
    (6, {3: _row(3, 'selected_stage', 1, 4),
         5: _row(5, 'selected_stage', 1, 5)}, 5),
    (5, {3: _row(3, 'selected_stage', 1, 2),
         4: _row(4, 'selected_stage', 1, 1)}, 5),
    (5, {2: _row(1, 'original')}, 5),
    (5, {True: _row(1, 'original')}, 5),
    (5, {1: _row(1, 'original', 1, 1)}, 5),
    (3, {}, 5), (9, {}, 5), (4, {}, True),
])
def test_partial_lineage_refuses_impossible_or_malformed_observations(total, observed, maximum):
    with pytest.raises(ValueError):
        lineage.check_packet_lineage(total, observed, maximum)


def test_partial_lineage_accepts_unobserved_prefix_and_stage_gaps_without_fabrication():
    observed = {2: _row(2, 'original'), 5: _row(5, 'selected_stage', 2, 3),
                8: _row(8, 'appended_stage', 4, 5)}
    original = {key: dict(value) for key, value in observed.items()}
    assert lineage.check_packet_lineage(8, observed, 5) is None
    assert observed == original
    assert lineage.check_packet_lineage(4, {}, 1) is None


def _missing(identity, scope, ordinal):
    return {'status': 'query_not_supplied_for_population', 'population_id': identity,
            'query_ordinals': list(scope), 'remaining_request_ordinal': ordinal}


def _complete_requests(populations, scopes, missing, per_request):
    rows = []
    ordinal = 0
    for scope in sorted(scopes, key=lambda ids: (len(ids), ids)):
        members = [identity for identity in populations if (identity, scope) in missing]
        for offset in range(0, len(members), per_request):
            ordinal += 1
            rows.extend(_missing(identity, scope, ordinal)
                        for identity in members[offset:offset+per_request])
    return rows


def test_all_small_gap_rosters_and_sparse_observed_subsets():
    rng = random.Random(1663)
    populations = ['global-source', 'global-candidate', 'source-001', 'source-002']
    scopes = [(1,), (2,), (3,)]
    universe = list(product(populations, scopes))
    checked = 0
    for mask in range(1 << len(universe)):
        missing = {item for i, item in enumerate(universe) if mask & (1 << i)}
        for per in (1, 2, 3, 4):
            rows = _complete_requests(populations, scopes, missing, per)
            partial = [row for row in rows if rng.choice((True, False))]
            rng.shuffle(partial)
            lineage.check_missing_requests(rows, populations, scopes, per, 512, complete=True)
            lineage.check_missing_requests(partial, populations, scopes, per, 512)
            checked += 2
    assert checked == 32768


@pytest.mark.parametrize('rows,per', [
    ([_missing('a', (1,), 1), _missing('b', (2,), 1)], 2),
    ([_missing('a', (1,), 1), _missing('b', (1,), 1)], 1),
    ([_missing('a', (2,), 1), _missing('b', (1,), 2)], 2),
    ([_missing('a', (1,), 2), _missing('b', (1,), 1)], 2),
    ([_missing('a', (1,), 1), _missing('c', (1,), 1), _missing('b', (1,), 2)], 2),
    ([_missing('a', (1,), 1), _missing('a', (1,), 2)], 2),
    ([_missing('d', (1,), 1)], 2),
    ([_missing('a', (3,), 1)], 2),
    ([_missing('a', (1,), True)], 2),
])
def test_missing_request_groups_refuse_impossible_observations(rows, per):
    with pytest.raises(ValueError):
        lineage.check_missing_requests(rows, ['a', 'b', 'c'], [(1,), (2,)], per, 512)


def test_complete_missing_roster_must_reproduce_exact_chunking_and_ordinals():
    populations, scopes = ['a', 'b', 'c'], [(1,), (2,)]
    for rows in (
        [_missing('a', (1,), 2)],
        [_missing('a', (1,), 1), _missing('b', (1,), 2)],
        [_missing('a', (1,), 1), _missing('b', (2,), 3)],
    ):
        # Each could be feasible as a partial disclosure, but not as
        # the complete declared population of missing cells.
        lineage.check_missing_requests(rows, populations, scopes, 2, 512)
        with pytest.raises(ValueError, match='exact canonical request ordinals'):
            lineage.check_missing_requests(rows, populations, scopes, 2, 512, complete=True)
    rows = [_missing('a', (1,), 1), _missing('c', (1,), 1), _missing('b', (2,), 2)]
    lineage.check_missing_requests(rows, populations, scopes, 2, 512, complete=True)
    lineage.check_missing_requests([], populations, scopes, 2, 512, complete=True)
    with pytest.raises(ValueError):
        lineage.check_missing_requests(rows, populations, scopes, 2, 512, complete=1)
