"""Exact row-normalization contract, independent of OWG checkpoint fixtures."""
from copy import deepcopy
from itertools import combinations
import random

import pytest

from evals import checkpoint_evidence_context as codec


def _packet(n):
    return {'packet_ordinal': n, 'compact_packet_sha256': '%064x' % n,
            'origin': 'original' if n <= 2 else 'selected_stage' if n <= 4 else 'appended_stage',
            'stage_ordinal': None if n <= 2 else (n-1)//2,
            'stage_request_ordinal': None if n <= 2 else (n-1)%2+1}


def _row(n, identity, scope, mode, suppliers, measurement):
    packets = [_packet(i) for i in suppliers]
    return {
        'target_scope_ordinal': n, 'population_id': identity,
        'population_scope': 'global' if identity.startswith('global-') else 'artifact',
        'population_kind': 'source', 'query_ordinals': scope,
        'measurement_mode': mode,
        'status': 'supplied' if packets else 'query_not_supplied_for_population',
        'measurement': measurement if packets else None,
        'population_retained_distinct_byte_count': 17,
        'population_original_coordinate_space_bytes': None if identity.startswith('global-') else 25,
        'population_original_membership_group_count': 4,
        'supplying_packet_count': len(packets), 'supplying_packets': packets,
        'first_supplied_in_retained_order': packets[0] if packets else None,
        'remaining_request_ordinal': None if packets else 1,
    }


def _predicate(n, suppliers):
    packets = [_packet(i) for i in suppliers]
    return {
        'query_ordinal': n, 'status': 'supplied' if packets else 'unavailable',
        'predicate': {'query_ordinal': n, 'required_snapshot_ordinals': [1],
                      'excluded_snapshot_ordinals': [], 'min_selected_snapshot_count': 1,
                      'max_selected_snapshot_count': 3} if packets else None,
        'supplying_packet_count': len(packets), 'supplying_packets': packets,
    }


def _observations():
    return [
        _row(1, 'global-source', [1], 'counts', [1, 3], {'matched': 0, 'unmatched': 17}),
        _row(2, 'global-source', [2], 'counts', [], None),
        _row(4, 'source-001', [1, 2], 'pairs', [3, 5], {'both': 1, 'left': 3, 'right': 2}),
        _row(7, 'source-002', [1, 2, 3], 'joint', [6], {'groups': [[[], 9], [[1], 8]]}),
    ]


def test_exact_round_trip_preserves_null_zero_and_all_supplier_fields():
    rows = _observations()
    predicates = [_predicate(1, [1, 3, 6]), _predicate(2, []), _predicate(3, [8])]
    value = codec.pack(rows, predicates)
    assert codec.expand(value) == (rows, predicates)
    assert codec.canonical(codec.expand(value)) == codec.canonical((rows, predicates))
    assert len(value['populations']) == 3
    assert [row[0] for row in value['packets']] == [1, 3, 5, 6, 8]
    assert [row[0] for row in value['measurements']] == [1, 2, 4, 7]
    assert value['measurements'][1][5] is None
    assert value['measurements'][0][5]['matched'] == 0
    assert codec.pack(rows, predicates) == value


@pytest.mark.parametrize('predicates', [None, []])
def test_empty_context_retains_undisclosed_distinction(predicates):
    value = codec.pack([], predicates)
    assert codec.expand(value) == ([], predicates)
    assert value['predicates'] == predicates
    assert value['populations'] == value['packets'] == value['measurements'] == []


def test_all_supplier_subsets_and_random_sparse_scope_ranges():
    rng = random.Random(1663)
    subsets = [list(scope) for size in range(9)
               for scope in combinations(range(1, 9), size)]
    for suppliers in subsets:
        rows = [_row(1, 'global-source', [1], 'counts', suppliers, {'matched': 0})]
        predicates = [_predicate(1, suppliers)]
        assert codec.expand(codec.pack(rows, predicates)) == (rows, predicates)
    for _ in range(500):
        rows = []
        ordinal = 0
        for i in range(rng.randrange(1, 30)):
            ordinal += rng.randrange(1, 4)
            population = 'source-%03d' % rng.randrange(1, 8)
            scope = sorted(rng.sample(range(1, 9), rng.randrange(1, 9)))
            suppliers = rng.choice(subsets)
            rows.append(_row(ordinal, population, scope, 'joint', suppliers,
                             {'groups': [[[], rng.randrange(18)]]}))
        predicates = [_predicate(n, rng.choice(subsets)) for n in range(1, rng.randrange(2, 10))]
        value = codec.pack(rows, predicates)
        assert codec.expand(value) == (rows, predicates)
        assert codec.canonical(codec.pack(*codec.expand(value))) == codec.canonical(value)


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(extra='unrecognized'),
    lambda v: v['population_columns'].reverse(),
    lambda v: v['packet_columns'].append('extra'),
    lambda v: v['measurements'][0].pop(),
    lambda v: v['measurements'][0].__setitem__(1, 'source-999'),
    lambda v: v['measurements'][0].__setitem__(0, True),
    lambda v: v['measurements'][0].__setitem__(6, [1, 1]),
    lambda v: v['measurements'][0].__setitem__(6, [8]),
    lambda v: v['measurements'][1].__setitem__(0, 1),
    lambda v: v['packets'].reverse(),
    lambda v: v['packets'].append(deepcopy(v['packets'][0])),
    lambda v: v['packets'].append([8, 'f'*64, 'appended_stage', 4, 1]),
    lambda v: v['populations'].append(['source-999', 'artifact', 'source', 17, 25, 4]),
    lambda v: v['populations'].reverse(),
    lambda v: v['predicates'][0].__setitem__(3, [0]),
])
def test_decoder_rejects_noncanonical_unused_or_invalid_references(mutate):
    value = codec.pack(_observations(), [_predicate(1, [1, 3])])
    mutate(value)
    with pytest.raises(ValueError):
        codec.expand(value)


def test_packer_refuses_conflicting_population_or_packet_metadata():
    rows = _observations()
    changed = deepcopy(rows)
    changed[1]['population_retained_distinct_byte_count'] = 999
    with pytest.raises(ValueError, match='Conflicting'):
        codec.pack(changed)
    changed = deepcopy(rows)
    changed[2]['supplying_packets'][0]['compact_packet_sha256'] = 'f'*64
    changed[2]['first_supplied_in_retained_order'] = changed[2]['supplying_packets'][0]
    with pytest.raises(ValueError, match='Conflicting'):
        codec.pack(changed)
    changed = deepcopy(rows)
    changed[0]['first_supplied_in_retained_order'] = changed[0]['supplying_packets'][1]
    with pytest.raises(ValueError, match='First supplier'):
        codec.pack(changed)
    changed = deepcopy(rows)
    changed[0]['supplying_packet_count'] = True
    with pytest.raises(ValueError):
        codec.pack(changed)


def test_repeated_metadata_is_factored_not_measured_as_token_savings():
    rows = [_row(n, 'global-source', [n%8+1], 'counts', list(range(1, 9)),
                 {'matched': 0, 'unmatched': 17}) for n in range(1, 101)]
    normalized = codec.pack(rows)
    raw = codec.canonical({'measurements': rows, 'predicates': None})
    assert len(codec.canonical(normalized)) < len(raw)//3
    assert codec.expand(normalized) == (rows, None)


def test_bounded_row_and_dictionary_sizes_and_json_numbers():
    with pytest.raises(ValueError):
        codec.pack([{}]*(codec.MAX_ROWS+1))
    with pytest.raises(ValueError):
        codec.pack([], [{}]*(codec.MAX_QUERIES+1))
    rows = [_row(n, 'source-%03d' % n, [1], 'counts', [1], {'matched': 0})
            for n in range(1, codec.MAX_POPULATIONS+2)]
    with pytest.raises(ValueError):
        codec.pack(rows)
    changed = _observations()
    changed[0]['measurement']['matched'] = float('nan')
    with pytest.raises(ValueError):
        codec.pack(changed)


@pytest.mark.parametrize('mutate', [
    lambda v: v['packets'][0].__setitem__(1, 'f'*10000),
    lambda v: v['packets'][0].__setitem__(2, 'unknown'),
    lambda v: v['packets'][0].__setitem__(3, 1),
    lambda v: v['populations'][0].__setitem__(2, 'unknown'),
    lambda v: v['populations'][0].__setitem__(4, 17),
    lambda v: v['populations'][0].__setitem__(5, 18),
    lambda v: v['measurements'][0].__setitem__(2, [1, 1]),
    lambda v: v['measurements'][0].__setitem__(4, 'population_not_supplied'),
    lambda v: v['measurements'][1].__setitem__(5, {'matched': 0}),
    lambda v: v['measurements'][0].__setitem__(7, 1),
    lambda v: v['predicates'][0][2].update(query_ordinal=8),
])
def test_expansion_refuses_invalid_metadata_and_availability(mutate):
    value = codec.pack(_observations(), [_predicate(1, [1, 3])])
    mutate(value)
    with pytest.raises(ValueError):
        codec.expand(value)


def test_normalized_values_do_not_share_mutable_measurements_or_predicates():
    rows = _observations()
    predicates = [_predicate(1, [1, 3])]
    value = codec.pack(rows, predicates)
    expected = deepcopy(value)
    rows[0]['measurement']['matched'] = 1
    predicates[0]['predicate']['required_snapshot_ordinals'].append(2)
    assert value == expected
    expanded, expanded_predicates = codec.expand(value)
    expanded[0]['measurement']['matched'] = 2
    expanded_predicates[0]['predicate']['required_snapshot_ordinals'].append(3)
    assert value == expected


def test_expanded_bytes_and_individual_measurements_are_bounded(monkeypatch):
    rows = _observations()
    value = codec.pack(rows)
    monkeypatch.setattr(codec, 'MAX_EXPANDED_BYTES', 128)
    with pytest.raises(ValueError, match='Expanded evidence'):
        codec.pack(rows)
    with pytest.raises(ValueError, match='Expanded evidence'):
        codec.expand(value)
    monkeypatch.setattr(codec, 'MAX_EXPANDED_BYTES', 32*1024*1024)
    monkeypatch.setattr(codec, 'MAX_MEASUREMENT_BYTES', 1)
    with pytest.raises(ValueError, match='supplied measurement'):
        codec.pack(rows)


def test_unsupplied_population_and_zero_denominator_remain_distinct():
    missing = _row(1, 'source-001', [1], 'counts', [], None)
    missing.update(status='population_not_supplied', population_retained_distinct_byte_count=None,
                   population_original_coordinate_space_bytes=None,
                   population_original_membership_group_count=None)
    empty = _row(2, 'source-002', [1], 'counts', [1], {'matched': 0})
    empty.update(population_retained_distinct_byte_count=0,
                 population_original_coordinate_space_bytes=0,
                 population_original_membership_group_count=0)
    assert codec.expand(codec.pack([missing, empty])) == ([missing, empty], None)
