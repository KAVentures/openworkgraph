"""Independent context comparison tests; no original checkpoint is fabricated."""
from copy import deepcopy
from itertools import product
from hashlib import sha256
import random

import pytest

from evals import checkpoint_evidence_context_comparison as compare
from evals import checkpoint_evidence_context as codec


def pin(n):
    return '%064x' % n


def context(*, appended=False, catalog=True):
    size = 5 if appended else 4
    return {
        'full_query_sha256': pin(100),
        'target': {'target_query_ordinals': [1, 2]},
        'target_population_count': 3, 'target_query_count': 2,
        'target_measurement_scope_count': 6,
        'checkpoint_sha256': pin(101+appended),
        'checkpoint_structural_verification_sha256': pin(103+appended),
        'final_coverage_sha256': pin(105+appended),
        'final_gap_requests_sha256': pin(107+appended),
        'final_packet_sha256s': [pin(n) for n in range(1, size+1)],
        'remaining_packet_capacity': 8-size,
        'target_supplied_measurement_scope_count': 3+appended,
        'target_unavailable_measurement_scope_count': 3-appended,
        'predicate_catalog_included': catalog,
        'predicate_catalog_sha256': pin(109+appended) if catalog else None,
        'catalog_scope': {
            'original_query_count': 2, 'supplied_selection_snapshot_ordinals': [1, 2],
            'missing_selection_snapshot_ordinals': [],
            'target_predicate_definition_count': 2,
            'supplied_target_predicate_definition_count': 1+appended,
            'unavailable_target_predicate_definition_count': 1-appended,
        } if catalog else None,
    }


def packet(n):
    return {'packet_ordinal': n, 'compact_packet_sha256': pin(n),
            'origin': 'original' if n <= 2 else 'selected_stage' if n == 3 else 'appended_stage',
            'stage_ordinal': None if n <= 2 else n-2,
            'stage_request_ordinal': None if n <= 2 else 1}


def row(n, suppliers=(), status=None, request=1):
    supplied = bool(suppliers)
    packets = [packet(i) for i in suppliers]
    return {
        'target_scope_ordinal': n, 'population_id': 'source-%03d' % ((n-1)//2+1),
        'population_scope': 'artifact', 'population_kind': 'source',
        'query_ordinals': [(n-1)%2+1], 'measurement_mode': 'counts',
        'status': status or ('supplied' if supplied else 'query_not_supplied_for_population'),
        'measurement': {'matched': n-1} if supplied else None,
        'population_retained_distinct_byte_count': 10,
        'population_original_coordinate_space_bytes': 20,
        'population_original_membership_group_count': 3,
        'supplying_packet_count': len(packets), 'supplying_packets': packets,
        'first_supplied_in_retained_order': packets[0] if supplied else None,
        'remaining_request_ordinal': None if supplied else request,
    }


def predicate(n, suppliers=()):
    packets = [packet(i) for i in suppliers]
    return {'query_ordinal': n, 'status': 'supplied' if packets else 'unavailable',
            'predicate': {'query_ordinal': n} if packets else None,
            'supplying_packet_count': len(packets), 'supplying_packets': packets}


def project(a, before, b, after, *, relation='same_checkpoint', kind='measurement',
            filter_name='all', offset=0, limit=100, maximum=compare.MAX_BYTES,
            a_predicates=None, b_predicates=None):
    return compare.project(a, before, a_predicates, b, after, b_predicates,
                           relation, kind, filter_name, offset, limit, maximum)


def test_same_checkpoint_disclosure_is_not_observation_change():
    a, b = context(catalog=False), context(catalog=False)
    before = [row(1, [1]), row(2), row(3, [3])]
    after = [row(2), row(3, [3]), row(5)]
    result = project(a, before, b, after)
    assert result['comparison_state_counts'] == {
        'common_exact': 2, 'common_metadata_changed': 0, 'common_newly_supplied': 0,
        'left_only_disclosed': 1, 'right_only_disclosed': 1}
    assert result['not_disclosed_in_either_context_count'] == 2
    assert [entry[0] for entry in result['references']] == [1, 2, 3, 5]
    assert result['references'][0][3] is None
    assert result['references'][0][5] is None
    assert result['references'][-1][2] is None
    assert result['references'][-1][4] is None
    assert result['references'][1][4] == result['references'][1][5]
    for entry in result['references']:
        for column, source in ((4, before), (5, after)):
            value = next((r for r in source if r['target_scope_ordinal'] == entry[0]), None)
            assert entry[column] == (sha256(codec.canonical(value)).hexdigest() if value is not None else None)


def test_forward_append_preserves_old_observations_and_reports_newly_supplied():
    a, b = context(catalog=False), context(appended=True, catalog=False)
    before = [row(1, [1]), row(2), row(3, [3]), row(4, request=2)]
    after = [row(1, [1, 5]), row(2, [5]), row(3, [3]), row(4, request=1), row(6)]
    result = project(a, before, b, after, relation='appended_packet_prefix')
    assert result['comparison_state_counts'] == {
        'common_exact': 1, 'common_metadata_changed': 2, 'common_newly_supplied': 1,
        'left_only_disclosed': 0, 'right_only_disclosed': 1}
    assert result['left_packet_count'] == 4 and result['right_packet_count'] == 5
    changed = project(a, before, b, after, relation='appended_packet_prefix', filter_name='changed_common')
    assert [entry[0] for entry in changed['references']] == [1, 2, 4]
    assert changed['references'][1][1] == 'common_newly_supplied'


def test_predicate_omission_is_distinct_from_unavailable_and_append():
    a, b = context(catalog=False), context()
    predicates = [predicate(1, [1]), predicate(2)]
    value = project(a, [], b, [], kind='predicate', b_predicates=predicates)
    assert value['comparison_state_counts']['right_only_disclosed'] == 2
    assert value['references'][1][2] is None
    assert value['references'][1][3] == 'unavailable'
    assert value['not_disclosed_in_either_context_count'] == 0
    a, b = context(), context(appended=True)
    after = [predicate(1, [1, 5]), predicate(2, [5])]
    value = project(a, [], b, [], kind='predicate', relation='appended_packet_prefix',
                    a_predicates=predicates, b_predicates=after)
    assert value['comparison_state_counts']['common_newly_supplied'] == 1
    assert value['comparison_state_counts']['common_metadata_changed'] == 1


@pytest.mark.parametrize('mutate', [
    lambda a: a.update(full_query_sha256=pin(999)),
    lambda a: a['target'].update(target_query_ordinals=[2]),
    lambda a: a.update(target_measurement_scope_count=5),
    lambda a: a['final_packet_sha256s'].reverse(),
    lambda a: a['final_packet_sha256s'].__setitem__(1, pin(1)),
    lambda a: a.update(final_coverage_sha256=pin(999)),
])
def test_same_checkpoint_incompatible_context_refused(mutate):
    a, b = context(), context()
    mutate(b)
    with pytest.raises(ValueError):
        project(a, [], b, [])


@pytest.mark.parametrize('mutate', [
    lambda b: b.update(checkpoint_sha256=pin(101)),
    lambda b: b.update(final_packet_sha256s=[pin(n) for n in range(1, 5)]),
    lambda b: b['final_packet_sha256s'].__setitem__(1, pin(9)),
    lambda b: b.update(target_supplied_measurement_scope_count=2),
    lambda b: b['catalog_scope'].update(original_query_count=3),
    lambda b: b['catalog_scope'].update(supplied_target_predicate_definition_count=0),
])
def test_append_requires_compatible_asserted_rosters_and_denominators(mutate):
    a, b = context(), context(appended=True)
    mutate(b)
    with pytest.raises(ValueError):
        project(a, [], b, [], relation='appended_packet_prefix')


@pytest.mark.parametrize('mutate', [
    lambda row: row['measurement'].update(matched=999),
    lambda row: row.update(population_retained_distinct_byte_count=999),
    lambda row: row.update(population_id='source-999'),
    lambda row: row['supplying_packets'][0].update(stage_ordinal=9),
    lambda row: row['supplying_packets'].append(packet(2)),
    lambda row: row.update(status='query_not_supplied_for_population', measurement=None),
    lambda row: row.update(supplying_packets=[]),
])
def test_append_rejects_conflicting_common_rows_even_outside_requested_page(mutate):
    a, b = context(catalog=False), context(appended=True, catalog=False)
    before = [row(1, [1]), row(6, [1])]
    after = deepcopy(before)
    mutate(after[-1])
    with pytest.raises(ValueError):
        project(a, before, b, after, relation='appended_packet_prefix',
                filter_name='left_only', offset=0, limit=1)


def test_same_checkpoint_conflicts_and_old_missing_status_cannot_regress():
    a, b = context(catalog=False), context(catalog=False)
    with pytest.raises(ValueError):
        project(a, [row(1, [1])], b, [row(1, [1, 2])])
    b = context(appended=True, catalog=False)
    unavailable = row(1, status='population_not_supplied')
    unavailable.update(population_retained_distinct_byte_count=None,
                       population_original_coordinate_space_bytes=None,
                       population_original_membership_group_count=None)
    with pytest.raises(ValueError):
        project(a, [row(1)], b, [unavailable], relation='appended_packet_prefix')


def test_pagination_all_small_disclosure_pairs_and_filters():
    rng = random.Random(1663)
    a, b = context(catalog=False), context(catalog=False)
    original = [row(n, [1] if n%2 else ()) for n in range(1, 7)]
    for left_mask, right_mask in product(range(64), repeat=2):
        before = [r for i, r in enumerate(original) if left_mask & (1 << i)]
        after = [r for i, r in enumerate(original) if right_mask & (1 << i)]
        rng.shuffle(before)
        rng.shuffle(after)
        for filter_name in compare.FILTERS:
            expected = project(a, before, b, after, filter_name=filter_name)
            assert sum(expected['comparison_state_counts'].values())+expected['not_disclosed_in_either_context_count'] == 6
            collected, offset = [], 0
            while True:
                page = project(a, before, b, after, filter_name=filter_name, offset=offset, limit=2)
                collected.extend(page['references'])
                if page['next_offset'] is None:
                    break
                offset = page['next_offset']
            assert collected == expected['references']


def test_exact_budget_invalid_types_and_duplicate_rows():
    a, b = context(catalog=False), context(catalog=False)
    before = [row(1, [1])]
    expected = project(a, before, b, before)
    size = len(codec.canonical(expected))
    assert project(a, before, b, before, maximum=size) == expected
    for params in ({'maximum': size-1}, {'maximum': True}, {'offset': True},
                   {'offset': 2}, {'limit': 0}, {'kind': 'unknown'},
                   {'relation': 'unknown'}, {'filter_name': 'unknown'}):
        with pytest.raises(ValueError):
            project(a, before, b, before, **params)
    with pytest.raises(ValueError):
        project(a, before+before, b, before)


def test_disjoint_rows_must_agree_on_population_denominators_and_packet_metadata():
    a, b = context(catalog=False), context(catalog=False)
    before, after = [row(1, [1])], [row(2, [1])]
    changed = deepcopy(after)
    changed[0]['population_retained_distinct_byte_count'] = 999
    with pytest.raises(ValueError, match='Common population denominators'):
        project(a, before, b, changed)
    changed = deepcopy(after)
    changed[0]['supplying_packets'][0]['origin'] = 'selected_stage'
    with pytest.raises(ValueError, match='Common asserted packet provenance'):
        project(a, before, b, changed)
    assert project(a, before, b, after)['comparison_state_counts']['common_exact'] == 0


def test_disjoint_availability_union_cannot_exceed_declared_denominators():
    a, b = context(catalog=False), context(catalog=False)
    with pytest.raises(ValueError, match='Combined disclosed rows'):
        project(a, [row(1, [1]), row(2, [1])], b, [row(3, [1]), row(4, [1])])
    with pytest.raises(ValueError, match='Combined disclosed rows'):
        project(a, [row(1), row(2)], b, [row(3), row(4)])
    b = context(appended=True, catalog=False)
    with pytest.raises(ValueError, match='Combined disclosed rows'):
        project(a, [row(1, [1]), row(2, [1]), row(3, [1])],
                b, [row(4, [5]), row(5, [5])], relation='appended_packet_prefix')
    # Two explicitly witnessed new supplies contradict a global delta
    # of one even though the disclosed union fits both denominators.
    with pytest.raises(ValueError, match='Combined disclosed rows'):
        project(a, [row(1), row(2)], b, [row(1, [5]), row(2, [5])],
                relation='appended_packet_prefix')


def test_forward_append_population_availability_can_improve_but_not_regress_across_disjoint_rows():
    a, b = context(catalog=False), context(appended=True, catalog=False)
    missing = row(1, status='population_not_supplied')
    missing.update(population_retained_distinct_byte_count=None,
                   population_original_coordinate_space_bytes=None,
                   population_original_membership_group_count=None)
    result = project(a, [missing], b, [row(2, [5])], relation='appended_packet_prefix')
    assert result['comparison_state_counts']['right_only_disclosed'] == 1
    assert result['comparison_state_counts']['common_newly_supplied'] == 0
    with pytest.raises(ValueError, match='Common population denominators'):
        project(a, [row(2, [1])], b, [missing], relation='appended_packet_prefix')
