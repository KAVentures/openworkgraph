"""Reconcile compact private chunks without inferring unavailable joint counts."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator as verify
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
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification import (
    rebuild, seal,
)


def bound(packet):
    return packet, packet[compact.PIN]


def make(full_query, scopes):
    return [bound(project(full_query, ids, ordinals)) for ids, ordinals in scopes]


def row(result, identity):
    return next(row for row in result['populations'] if row['population_id'] == identity)


def pair_map(row, field='pair_measurements'):
    return {(r['left_query_ordinal'], r['right_query_ordinal']): r for r in row[field]}


def test_separate_query_packets_do_not_infer_joint_pair_or_batch(full_query):
    result = coverage.project(make(full_query, [
        (['global-source', 'source-002'], [1]),
        (['global-source', 'global-candidate'], [2]),
    ]))
    assert result['packet_count'] == 2
    assert result['packet_pair_count'] == 1
    assert result['original_population_count'] == 13
    assert result['original_query_count'] == 4
    assert result['supplied_predicate_definition_count'] == 2
    assert result['unavailable_predicate_definition_count'] == 2
    assert result['packet_pairs'][0]['common_population_ids'] == ['global-source']
    assert result['packet_pairs'][0]['common_query_ordinals'] == []
    source = row(result, 'global-source')
    assert source['population_supplied']
    assert source['supplying_packet_ordinals'] == [1, 2]
    assert source['supplied_query_ordinals'] == [1, 2]
    assert source['unavailable_query_ordinals'] == [3, 4]
    assert [r['query_ordinal'] for r in source['query_measurements']] == [1, 2]
    assert [r['supplying_packet_ordinals'] for r in source['query_measurements']] == [[1], [2]]
    assert source['pair_measurements'] == []
    assert pair_map(source, 'unavailable_pair_measurements')[(1, 2)]['status'] == (
        'queries_not_jointly_supplied_for_population')
    assert pair_map(source, 'unavailable_pair_measurements')[(1, 3)]['status'] == (
        'query_not_supplied_for_population')
    assert source['joint_batch_for_supplied_queries'] is None
    assert not source['joint_batch_for_all_original_queries_supplied']
    omitted = row(result, 'source-001')
    assert not omitted['population_supplied']
    assert omitted['original_coordinate_space_bytes'] is None
    assert omitted['retained_distinct_byte_count'] is None
    assert omitted['original_membership_group_count'] is None
    assert omitted['unavailable_query_ordinals'] == [1, 2, 3, 4]
    assert all(r['status'] == 'population_not_supplied' for r in omitted['unavailable_pair_measurements'])
    assert omitted['joint_batch_for_supplied_queries'] is None
    assert row(result, 'source-002')['joint_batch_for_supplied_queries']['query_ordinals'] == [1]
    assert result['coverage_counts']['supplied_population_count'] == 3
    assert result['coverage_counts']['supplied_query_measurement_count'] == 4
    assert result['coverage_counts']['supplied_pair_measurement_count'] == 0
    assert all(result[field] is False for field in coverage.FALSE_FIELDS)


def test_all_pairwise_intersections_still_do_not_supply_a_joint_batch(full_query):
    result = coverage.project(make(full_query, [
        (['global-source'], [1, 2]),
        (['global-source'], [1, 3]),
        (['global-source'], [2, 3]),
    ]))
    source = row(result, 'global-source')
    assert source['supplied_query_ordinals'] == [1, 2, 3]
    assert list(pair_map(source)) == [(1, 2), (1, 3), (2, 3)]
    assert source['joint_batch_for_supplied_queries'] is None
    assert not source['joint_batch_for_all_original_queries_supplied']
    assert result['coverage_counts']['supplied_pair_measurement_count'] == 3
    assert result['coverage_counts']['populations_with_joint_batch_for_supplied_queries'] == 0
    assert result['non_joint_batch_distribution_inferred'] is False
    assert [pair['common_population_batch_projection_count'] for pair in result['packet_pairs']] == [1, 1, 1]


def test_joint_packet_resolves_only_actual_supplied_batch_and_keeps_original_pair_ids(full_query):
    packets = make(full_query, [
        (['global-source'], [1, 3]),
        (['global-source', 'source-002'], [1, 2, 3]),
        (['global-source'], [2]),
    ])
    result = coverage.project(packets)
    source = row(result, 'global-source')
    assert source['joint_batch_for_supplied_queries']['supplying_packet_ordinals'] == [2]
    assert source['joint_batch_for_supplied_queries']['groups'] == packets[1][0]['populations'][0]['batch_membership']
    assert source['joint_batch_for_supplied_queries']['query_ordinals'] == [1, 2, 3]
    assert not source['joint_batch_for_all_original_queries_supplied']
    assert pair_map(source)[(1, 3)]['supplying_packet_ordinals'] == [1, 2]
    assert pair_map(source)[(1, 2)]['supplying_packet_ordinals'] == [2]
    assert pair_map(source, 'unavailable_pair_measurements')[(1, 4)]['status'] == 'query_not_supplied_for_population'
    assert result['packet_pairs'][0]['common_query_ordinals'] == [1, 3]
    assert result['packet_pairs'][0]['common_pair_measurement_count'] == 1
    assert result['packet_pairs'][0]['all_jointly_supplied_measurements_reconciled']


def test_full_coverage_does_not_sum_overlapping_population_or_query_counts(full_query):
    ids = list(by_id(full_query))
    first = project(full_query, ids[:6], [1, 2, 3, 4])
    second = project(full_query, ids[6:], [1, 2, 3, 4])
    result = coverage.project([bound(first), bound(second)])
    counts = result['coverage_counts']
    assert counts['original_population_count'] == counts['supplied_population_count'] == 13
    assert counts['unavailable_population_count'] == 0
    assert counts['original_query_measurement_count'] == counts['supplied_query_measurement_count'] == 52
    assert counts['original_pair_measurement_count'] == counts['supplied_pair_measurement_count'] == 78
    assert counts['populations_with_joint_batch_for_all_original_queries'] == 13
    assert counts['unavailable_query_measurement_count'] == counts['unavailable_pair_measurement_count'] == 0
    for result_row in result['populations']:
        original = by_id(full_query)[result_row['population_id']]
        assert result_row['retained_distinct_byte_count'] == original['retained_distinct_byte_count']
        assert result_row['joint_batch_for_all_original_queries_supplied']
        assert result_row['joint_batch_for_supplied_queries']['matched_at_least_one_supplied_query_distinct_byte_count'] == (
            original['matched_at_least_one_query_distinct_byte_count'])
    for key in ('original_population_count', 'supplied_population_count',
                'original_query_measurement_count', 'supplied_query_measurement_count',
                'original_pair_measurement_count', 'supplied_pair_measurement_count'):
        assert sum(r[key] for r in result['coverage_counts_by_scope']) == counts[key]
    assert result['measurement_counts_are_not_distinct_source_byte_counts']


def test_distinct_observed_zero_population_is_not_an_omitted_population(full_query):
    result = coverage.project(make(full_query, [
        (['source-001'], [1, 2]),
        (['global-source'], [1]),
    ]))
    supplied = row(result, 'source-001')
    missing = row(result, 'source-003')
    assert supplied['population_supplied']
    assert supplied['retained_distinct_byte_count'] == 0
    assert supplied['query_measurements'][0]['measurement'][1] == 0
    assert supplied['joint_batch_for_supplied_queries']['groups'] == []
    assert supplied['joint_batch_for_supplied_queries']['matched_at_least_one_supplied_query_distinct_byte_count'] == 0
    assert not missing['population_supplied']
    assert missing['retained_distinct_byte_count'] is None
    assert missing['joint_batch_for_supplied_queries'] is None


def test_repeated_or_mixed_lineage_packet_rejected(full_query):
    first, second = make(full_query, [(['global-source'], [1]), (['global-candidate'], [2])])
    with pytest.raises(ValueError):
        coverage.project([first])
    with pytest.raises(ValueError, match='Repeated compact packet'):
        coverage.project([first, first])
    with pytest.raises(ValueError):
        coverage.project([first]*9)
    value = deepcopy(second[0])
    value['branch_analysis_review_selection_membership_tables_query_sha256'] = '0'*64
    changed = seal(value)
    verify.project(*changed)
    with pytest.raises(ValueError, match='same original query'):
        coverage.project([first, changed])
    with pytest.raises(ValueError):
        coverage.project([first, (second[0], '0'*64)])


def test_resealed_common_predicate_definition_disagreement_rejected(full_query):
    first, second = make(full_query, [(['global-source'], [1]), (['global-candidate'], [1, 2])])
    value = deepcopy(second[0])
    value['selected_predicates'][0]['min_selected_snapshot_count'] = 0
    changed = seal(value)
    verify.project(*changed)
    with pytest.raises(ValueError, match='predicate definition'):
        coverage.project([first, changed])


def test_resealed_common_original_population_disagreement_rejected(full_query):
    first, second = make(full_query, [(['global-source'], [1]), (['global-source'], [2])])
    value = deepcopy(second[0])
    row_value = value['populations'][0]
    rebuild(row_value, [2], Counter({(2,): row_value['retained_distinct_byte_count']+1}), 1)
    changed = seal(value)
    verify.project(*changed)
    with pytest.raises(ValueError, match='population metadata'):
        coverage.project([first, changed])


def test_resealed_joint_disagreement_with_identical_marginals_and_pairs_rejected(full_query):
    # The even and odd parity distributions have identical individual
    # query counts and pair intersections. Their triple membership
    # partitions are different, which the common-batch check must catch.
    left = project(full_query, ['global-source'], [1, 2, 3])
    right = deepcopy(left)
    even = Counter({(): 1, (1, 2): 1, (1, 3): 1, (2, 3): 1})
    odd = Counter({(1,): 1, (2,): 1, (3,): 1, (1, 2, 3): 1})
    rebuild(left['populations'][0], [1, 2, 3], even, 4)
    rebuild(right['populations'][0], [1, 2, 3], odd, 4)
    first, second = seal(left), seal(right)
    verify.project(*first)
    verify.project(*second)
    assert left['populations'][0]['queries'] == right['populations'][0]['queries']
    assert left['populations'][0]['pairs'] == right['populations'][0]['pairs']
    with pytest.raises(ValueError, match='projected batch'):
        coverage.project([first, second])


@pytest.fixture
def retained_packets(full_query, tmp_path):
    packets = make(full_query, [
        (['global-source', 'source-002'], [1, 2]),
        (['global-source', 'global-candidate'], [2, 3]),
    ])
    paths = []
    for i, (packet, expected) in enumerate(packets, 1):
        path = tmp_path/('compact-packet-%d.json' % i)
        path.write_bytes(compact.canonical(packet))
        path.chmod(0o600)
        paths.append((path, expected))
    return paths, packets


@pytest.mark.parametrize('family', coverage.FAMILIES)
def test_all_pages_preserve_exact_global_coverage_denominators(retained_packets, family):
    paths, packets = retained_packets
    result = coverage.preview(paths, confirmed=True)
    offset, collected = 0, []
    while True:
        page = coverage.page(result, result[coverage.PIN], family, offset, 2)
        assert page['global_denominators'] == result['global_denominators']
        assert page['coverage_counts'] == result['coverage_counts']
        assert page['original_population_count'] == 13
        assert page['packet_count'] == 2
        assert page['original_query_count'] == 4
        assert all(page[key] is False for key in coverage.FALSE_FIELDS)
        collected.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert collected == result[family]
    with pytest.raises(ValueError):
        coverage.page(result, '0'*64, family, 0, 2)


def test_retention_and_output_custody_require_independent_pins(retained_packets, tmp_path):
    paths, packets = retained_packets
    with pytest.raises(ValueError):
        coverage.preview(paths)
    result = coverage.preview(paths, confirmed=True)
    assert result == coverage.project(packets)
    target = tmp_path/'exact-private-coverage.json'
    with pytest.raises(ValueError):
        coverage.retain(paths, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert coverage.retain(paths, target=target, expected=result[coverage.PIN],
                           confirmed=True) == result
    assert coverage.retain(paths, target=target, expected=result[coverage.PIN],
                           confirmed=True, verify_existing=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        coverage.retain(paths, target=paths[0][0], expected=result[coverage.PIN], confirmed=True)
    with pytest.raises(ValueError):
        coverage.preview([paths[0], paths[0]], confirmed=True)
    paths[1][0].write_bytes(b'changed')
    with pytest.raises(ValueError):
        coverage.preview(paths, confirmed=True)


def test_cli_coverage_and_original_population_page(retained_packets, capsys):
    paths, packets = retained_packets
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-coverage'
    args = ['--confirm-local-compact-query-coverage']
    for path, expected in paths:
        args.extend(('--packet', str(path), expected))
    assert cli.main([route, 'preview', *args]) == 0
    expected = capsys.readouterr().out.strip()
    assert cli.main([route, 'page', *args, '--coverage-sha256', expected,
                     '--family', 'populations', '--limit', '1', '--show-private-json']) == 0
    page = json.loads(capsys.readouterr().out)
    assert page['rows'][0]['population_id'] == 'global-source'
    assert page['rows'][0]['joint_batch_for_supplied_queries'] is None
    assert page['rows'][0]['supplied_query_ordinals'] == [1, 2, 3]
    assert page['next_offset'] == 1
