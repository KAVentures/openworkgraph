"""Explicit gap scopes derived from independently supplied compact packets."""
from copy import deepcopy
from itertools import combinations
import json
import random

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator as gap
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from test_advisory_manual_evidence_profile_branch import population, retained, pin, save
from test_advisory_manual_evidence_profile_branch_review import (
    roster_value, followup_queue, material_summary, retained_review, retained_followup,
    retained_material, retained_excerpt, retained_mask, retained_analysis_handoff,
    retained_human_analysis_review,
)
from test_advisory_manual_evidence_profile_branch_provenance import (
    journey, make_journey, trace, context_projection, reviewed_context_projection,
    retained_context_packet,
)
from test_advisory_manual_evidence_profile_branch_review_ledger import (
    complete, inputs, claim_binding, selection_binding, retained_ledger_inputs,
)
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison import (
    compare, ledger_for, snapshot, alternate, retained_comparison,
)
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification import (
    package, retained_table_package,
)
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query import (
    verified_package, bound_spec, reference,
)
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact import (
    full_query, project, by_id, assert_population, retained_query_for_compact,
)
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage import (
    bound, make, retained_packets,
)


@pytest.fixture
def sparse_coverage(full_query):
    return coverage.project(make(full_query, [
        (['global-source', 'source-002'], [1, 2]),
        (['global-source', 'global-candidate'], [2, 3]),
    ]))


def requests(value, ids, ordinals, mode, per=32, limit=512, maximum=compact.MAX_BYTES):
    return gap.project(value, value[coverage.PIN], ids, ordinals, mode, per, limit, maximum)


def request_cells(value):
    return [(identity, tuple(row['query_ordinals'])) for row in value['requests']
            for identity in row['population_ids']]


def test_counts_request_only_unavailable_individual_measurements(sparse_coverage):
    result = requests(sparse_coverage, ['global-source', 'global-candidate', 'source-001'],
                      [1, 2, 3, 4], 'counts')
    assert result['target_measurement_scope_count'] == 12
    assert result['target_missing_measurement_scope_count'] == 7
    assert result['target_already_available_measurement_scope_count'] == 5
    assert result['target_populations_with_any_requested_gap'] == 3
    assert result['target_populations_fully_available'] == 0
    assert result['request_count'] == 4
    assert request_cells(result) == [
        ('global-candidate', (1,)), ('source-001', (1,)), ('source-001', (2,)),
        ('source-001', (3,)), ('global-source', (4,)), ('global-candidate', (4,)),
        ('source-001', (4,)),
    ]
    assert all(row['already_supplied_query_measurements_repeated_by_request'] == 0
               for row in result['requests'])
    assert all(row['pair_measurement_count'] == 0 for row in result['requests'])
    assert all(result[field] is False for field in gap.FALSE_FIELDS)


def test_pair_request_never_infers_joint_measurement_from_separate_marginals(sparse_coverage):
    result = requests(sparse_coverage, ['global-source', 'global-candidate'],
                      [1, 2, 3], 'pairs')
    assert result['target_measurement_scope_count'] == 6
    assert result['target_missing_measurement_scope_count'] == 3
    assert request_cells(result) == [
        ('global-candidate', (1, 2)),
        ('global-source', (1, 3)), ('global-candidate', (1, 3)),
    ]
    assert result['requests'][1]['currently_unavailable_query_measurement_count'] == 1
    assert result['requests'][1]['already_supplied_query_measurements_repeated_by_request'] == 3
    assert result['requests'][1]['currently_unavailable_pair_measurement_count'] == 2


def test_joint_request_for_exact_subset_not_union_of_all_observed_queries(sparse_coverage):
    complete = requests(sparse_coverage, ['global-source'], [1, 2], 'joint')
    assert complete['target_missing_measurement_scope_count'] == 0
    assert complete['request_count'] == 0
    assert complete['targets'][0]['target_joint_supplying_packet_ordinals'] == [1]
    result = requests(sparse_coverage, ['global-source'], [1, 2, 3], 'joint')
    assert result['target_missing_measurement_scope_count'] == 1
    assert request_cells(result) == [('global-source', (1, 2, 3))]
    row = result['requests'][0]
    assert row['currently_unavailable_query_measurement_count'] == 0
    assert row['currently_unavailable_pair_measurement_count'] == 1
    assert row['already_supplied_query_measurements_repeated_by_request'] == 3
    assert row['already_supplied_pair_measurements_repeated_by_request'] == 2
    assert row['requested_joint_batch_population_count'] == 1


def test_all_pair_measurements_do_not_preclude_a_missing_joint_request(full_query):
    value = coverage.project(make(full_query, [
        (['global-source'], [1, 2]),
        (['global-source'], [1, 3]),
        (['global-source'], [2, 3]),
    ]))
    pair = requests(value, ['global-source'], [1, 2, 3], 'pairs')
    assert pair['request_count'] == 0
    joint = requests(value, ['global-source'], [1, 2, 3], 'joint')
    assert joint['request_count'] == 1
    row = joint['requests'][0]
    assert row['currently_unavailable_query_measurement_count'] == 0
    assert row['currently_unavailable_pair_measurement_count'] == 0
    assert row['requested_joint_batch_population_count'] == 1


def test_complete_target_and_zero_population_distinct_from_unavailable(full_query):
    value = coverage.project(make(full_query, [
        (['source-001'], [1, 2]),
        (['global-source'], [1]),
    ]))
    result = requests(value, ['source-001', 'source-003'], [1], 'counts')
    assert result['targets'][0]['requested_measurement_already_fully_available']
    assert result['targets'][0]['population_already_supplied']
    assert not result['targets'][1]['population_already_supplied']
    assert request_cells(result) == [('source-003', (1,))]


def test_exact_batch_size_and_count_budgets_are_refused_not_truncated(sparse_coverage):
    ids = ['global-source', 'global-candidate', 'source-001']
    result = requests(sparse_coverage, ids, [4], 'counts', per=2, limit=2, maximum=12345)
    assert result['request_count'] == 2
    assert [row['population_ids'] for row in result['requests']] == [ids[:2], ids[2:]]
    assert all(row['maximum_compact_packet_bytes'] == 12345 for row in result['requests'])
    with pytest.raises(ValueError, match='request count budget exceeded'):
        requests(sparse_coverage, ids, [4], 'counts', per=2, limit=1)


@pytest.mark.parametrize('ids,ordinals,mode,per,limit,maximum', [
    ([], [1], 'counts', 1, 1, 100),
    (['unknown'], [1], 'counts', 1, 1, 100),
    (['global-source']*2, [1], 'counts', 1, 1, 100),
    (['source-001', 'global-source'], [1], 'counts', 1, 1, 100),
    (['global-source'], [], 'counts', 1, 1, 100),
    (['global-source'], [1, 1], 'counts', 1, 1, 100),
    (['global-source'], [2, 1], 'counts', 1, 1, 100),
    (['global-source'], [True], 'counts', 1, 1, 100),
    (['global-source'], [5], 'counts', 1, 1, 100),
    (['global-source'], [1], 'pairs', 1, 1, 100),
    (['global-source'], [1], 'automatic', 1, 1, 100),
    (['global-source'], [1], 'counts', 0, 1, 100),
    (['global-source'], [1], 'counts', 33, 1, 100),
    (['global-source'], [1], 'counts', 1, 0, 100),
    (['global-source'], [1], 'counts', 1, 513, 100),
    (['global-source'], [1], 'counts', 1, 1, 0),
    (['global-source'], [1], 'counts', 1, 1, compact.MAX_BYTES+1),
])
def test_invalid_or_inferred_target_scope_refused(sparse_coverage, ids, ordinals, mode, per, limit, maximum):
    with pytest.raises(ValueError):
        requests(sparse_coverage, ids, ordinals, mode, per, limit, maximum)


@pytest.mark.parametrize('mutate', [
    lambda v: v['populations'][0].update(supplied_query_ordinals=[1, 2]),
    lambda v: v['populations'][0]['query_measurements'][0].update(supplying_packet_ordinals=[2]),
    lambda v: v['populations'][0]['pair_measurements'][0].update(supplying_packet_ordinals=[2]),
    lambda v: v['populations'][0].update(unavailable_pair_measurements=[]),
    lambda v: v['packets'][1].update(selected_population_ids=['source-999']),
    lambda v: v['packets'][1].update(selected_query_ordinals=[3, 2]),
    lambda v: v.update(non_joint_pair_overlap_inferred=True),
])
def test_resealed_inconsistent_coverage_availability_refused(sparse_coverage, mutate):
    changed = deepcopy(sparse_coverage)
    mutate(changed)
    changed.pop(coverage.PIN)
    changed[coverage.PIN] = coverage.digest(changed)
    with pytest.raises(ValueError):
        requests(changed, ['global-source'], [1, 2, 3], 'joint')


def test_deterministic_requests_cover_exact_target_cells_against_independent_scope_oracle(full_query):
    rng = random.Random(163810)
    ids = list(by_id(full_query))
    for _ in range(20):
        scopes = []
        while len(scopes) < 3:
            chosen = sorted(rng.sample(ids, rng.randint(1, len(ids))), key=ids.index)
            ordinals = sorted(rng.sample(range(1, 5), rng.randint(1, 4)))
            if (chosen, ordinals) not in scopes:
                scopes.append((chosen, ordinals))
        value = coverage.project(make(full_query, scopes))
        selected = sorted(rng.sample(ids, rng.randint(1, len(ids))), key=ids.index)
        ordinals = sorted(rng.sample(range(1, 5), rng.randint(2, 4)))
        for mode, shapes in (
            ('counts', [(n,) for n in ordinals]),
            ('pairs', list(combinations(ordinals, 2))),
            ('joint', [tuple(ordinals)]),
        ):
            expected = {(identity, shape) for identity in selected for shape in shapes
                        if not any(identity in supplied and set(shape) <= set(queries)
                                   for supplied, queries in scopes)}
            result = requests(value, selected, ordinals, mode, per=3)
            actual = request_cells(result)
            assert len(actual) == len(set(actual)) == len(expected)
            assert set(actual) == expected
            assert result['target_missing_measurement_scope_count'] == len(expected)
            assert result['target_measurement_scope_count'] == len(selected)*len(shapes)
            assert all(row['population_count'] <= 3 for row in result['requests'])


@pytest.fixture
def retained_gap_input(retained_packets, tmp_path):
    bindings, packets = retained_packets
    value = coverage.preview(bindings, confirmed=True)
    path = tmp_path/'exact-retained-coverage-for-gap.json'
    coverage.retain(bindings, target=path, expected=value[coverage.PIN], confirmed=True)
    return bindings, path, value[coverage.PIN]


def test_exact_retention_and_no_overlap_with_any_input(retained_gap_input, tmp_path):
    bindings, path, coverage_pin = retained_gap_input
    args = (bindings, path, coverage_pin, ['global-source'], [1, 2, 3],
            'joint', 2, 8, compact.MAX_BYTES)
    with pytest.raises(ValueError):
        gap.preview(*args)
    result = gap.preview(*args, confirmed=True)
    target = tmp_path/'private-gap-requests.json'
    with pytest.raises(ValueError):
        gap.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert gap.retain(*args, target=target, expected=result[gap.PIN], confirmed=True) == result
    assert gap.retain(*args, target=target, expected=result[gap.PIN], confirmed=True,
                      verify_existing=True) == result
    for conflict in (path, bindings[0][0], bindings[1][0]):
        with pytest.raises(ValueError):
            gap.retain(*args, target=conflict, expected=result[gap.PIN], confirmed=True)
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        gap.retain(*args, target=target, expected=result[gap.PIN], confirmed=True, verify_existing=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        gap.preview(*args, confirmed=True)


@pytest.mark.parametrize('family', gap.FAMILIES)
def test_gap_pages_preserve_exact_target_denominators(sparse_coverage, family):
    result = requests(sparse_coverage, ['global-source', 'global-candidate', 'source-001'],
                      [1, 2, 3, 4], 'pairs', per=1)
    collected, offset = [], 0
    while True:
        page = gap.page(result, result[gap.PIN], family, offset, 2)
        assert page['target_mode'] == 'pairs'
        assert page['target_population_count'] == 3
        assert page['target_query_count'] == 4
        assert page['target_measurement_scope_count'] == 18
        assert page['request_count'] == result['request_count']
        assert all(page[key] is False for key in gap.FALSE_FIELDS)
        collected.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert collected == result[family]
    with pytest.raises(ValueError):
        gap.page(result, '0'*64, family, 0, 2)


def test_cli_gap_requests_and_explicit_private_page(retained_gap_input, capsys):
    bindings, path, coverage_pin = retained_gap_input
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-requests'
    args = ['--retained-compact-coverage', str(path), '--compact-coverage-sha256', coverage_pin,
            '--target-population-id', 'global-source',
            '--target-query-ordinal', '1', '--target-query-ordinal', '2', '--target-query-ordinal', '3',
            '--target-mode', 'joint', '--max-populations-per-request', '1',
            '--max-request-count', '8', '--max-compact-packet-bytes', str(compact.MAX_BYTES),
            '--confirm-local-compact-gap-requests']
    for packet, expected in bindings:
        args.extend(('--packet', str(packet), expected))
    assert cli.main([route, 'preview', *args]) == 0
    expected = capsys.readouterr().out.strip()
    assert cli.main([route, 'page', *args, '--gap-requests-sha256', expected,
                     '--family', 'requests', '--limit', '1', '--show-private-json']) == 0
    page = json.loads(capsys.readouterr().out)
    assert page['rows'][0]['population_ids'] == ['global-source']
    assert page['rows'][0]['query_ordinals'] == [1, 2, 3]
    assert page['rows'][0]['request_dispatched'] is False
