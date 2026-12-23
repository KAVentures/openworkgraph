"""Standalone compact packet verification and typed metadata pages."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator as verify
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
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


@pytest.mark.parametrize('ids,ordinals', [
    (['global-source'], [1]),
    (['global-source', 'global-candidate'], [1, 2]),
    (['global-source', 'source-002', 'candidate-001-marker_candidate'], [1, 3, 4]),
    (['global-marker_candidate', 'source-001'], [2, 4]),
    (['candidate-001-candidate', 'candidate-001-copied_candidate'], [1, 2, 3, 4]),
])
def test_verifies_exact_compact_packet_and_explicit_scope_without_source_replay(full_query, ids, ordinals):
    packet = project(full_query, ids, ordinals)
    result = verify.project(packet, packet[compact.PIN])
    assert result['format'] == verify.FORMAT
    assert result['branch_analysis_review_selection_membership_tables_query_compact_sha256'] == packet[compact.PIN]
    assert result['compact_packet_bytes_sha256'] == compact.digest(packet)
    assert result['compact_packet_byte_count'] == len(compact.canonical(packet))
    assert result['selected_population_ids'] == ids
    assert result['selected_query_ordinals'] == ordinals
    assert result['original_population_count'] == 13
    assert result['omitted_population_count'] == 13-len(ids)
    assert result['selected_query_pair_count'] == len(list(combinations(ordinals, 2)))
    assert result['supplied_selection_snapshot_ordinals'] == [3, 4, 5, 6]
    assert result['missing_selection_snapshot_ordinals'] == [1, 2]
    assert result['selected_batch_union_and_pair_arithmetic_recomputed']
    assert result['reported_original_group_count_bounds_checked_only']
    assert result['omitted_data_requires_original_full_query']
    assert all(result[field] is False for field in verify.FALSE_FIELDS)
    assert verify.project(packet, packet[compact.PIN]) == result


def test_all_original_populations_check_complete_global_and_candidate_partitions(full_query):
    packet = project(full_query, list(by_id(full_query)), [1, 2, 3, 4])
    result = verify.project(packet, packet[compact.PIN])
    assert len(result['selected_global_population_partition_checks']) == 4
    for row in result['selected_global_population_partition_checks']:
        assert row['global_row_selected']
        assert row['complete_global_partition_checked']
        assert row['selected_component_subset_bound_checked']
        assert row['selected_component_count'] == row['original_component_count']
    assert len(result['selected_candidate_partition_checks']) == 3
    assert all(row['complete_partition_checked'] for row in result['selected_candidate_partition_checks'])


def test_partial_original_populations_check_bounds_not_fabricated_equality(full_query):
    packet = project(full_query, ['global-source', 'global-candidate', 'source-002',
                                  'candidate-001-candidate', 'candidate-001-copied_candidate'], [1, 3])
    result = verify.project(packet, packet[compact.PIN])
    source, candidate, copied, marker = result['selected_global_population_partition_checks']
    assert source['global_row_selected']
    assert source['selected_component_count'] == 1
    assert source['original_component_count'] == 3
    assert source['selected_component_subset_bound_checked']
    assert not source['complete_global_partition_checked']
    assert candidate['selected_component_subset_bound_checked']
    assert not candidate['complete_global_partition_checked']
    assert not copied['global_row_selected']
    assert not marker['global_row_selected']
    child = result['selected_candidate_partition_checks'][1]
    assert child['candidate_selected'] and child['copied_selected']
    assert not child['marker_selected'] and not child['complete_partition_checked']


def seal(value):
    value.pop(compact.PIN)
    value[compact.PIN] = compact.digest(value)
    return value, value[compact.PIN]


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(extra='private'),
    lambda v: v.update(format='different'),
    lambda v: v.update(execution_authorized=True),
    lambda v: v.update(maximum_packet_bytes=1),
    lambda v: v.update(original_query_count=99),
    lambda v: v.update(selected_query_count=True),
    lambda v: v.update(selected_population_count=999),
    lambda v: v.update(omitted_query_ordinals=[]),
    lambda v: v.update(omitted_population_ids=[]),
    lambda v: v.update(missing_selection_snapshot_ordinals=[]),
    lambda v: v['global_denominators'].update(pair_count=0),
    lambda v: v['global_denominators'].update(unretained_occurrence_count=99),
    lambda v: v['global_denominators'].update(snapshot_count=True),
    lambda v: v['selected_predicates'][0].update(required_snapshot_ordinals=[1]),
    lambda v: v['selected_predicates'][0].update(query_ordinal=99),
    lambda v: v['selected_predicates'][0].update(max_selected_snapshot_count=True),
    lambda v: v['population_scope_counts'][0].update(selected_population_count=True),
    lambda v: v['population_scope_counts'][0].update(omitted_population_count=99),
    lambda v: v['query_columns'].__setitem__(0, 'untrusted'),
    lambda v: v['populations'][0].update(extra='private'),
    lambda v: v['populations'][0].update(original_coordinate_space_bytes=0),
    lambda v: v['populations'][0].update(retained_distinct_byte_count=999),
    lambda v: v['populations'][0].update(original_membership_group_count=99),
    lambda v: v['populations'][0].update(matched_no_selected_query_distinct_byte_count=999),
    lambda v: v['populations'][0]['queries'][0].__setitem__(0, True),
    lambda v: v['populations'][0]['queries'][0].__setitem__(1, 99),
    lambda v: v['populations'][0]['queries'][0].__setitem__(3, 99),
    lambda v: v['populations'][0]['pairs'][0].__setitem__(2, 99),
    lambda v: v['populations'][0]['pairs'][0].__setitem__(-1, 1),
    lambda v: v['populations'][0]['batch_membership'][0].__setitem__(1, 0),
    lambda v: v['populations'][0]['batch_membership'][0].__setitem__(0, [99]),
    lambda v: v['populations'][0]['batch_membership'].append(deepcopy(v['populations'][0]['batch_membership'][0])),
])
def test_resealed_malformed_or_inconsistent_packet_refused(full_query, mutate):
    value = project(full_query, ['global-source', 'source-002'], [1, 2])
    mutate(value)
    value, expected = seal(value)
    with pytest.raises(ValueError):
        verify.project(value, expected)


def rebuild(row, selected, batch, groups):
    """Build internally valid compact row with deliberately altered counts."""
    row['batch_membership'] = [[list(ids), size] for ids, size in sorted(
        batch.items(), key=lambda entry: (len(entry[0]), entry[0]))]
    retained = sum(batch.values())
    row['retained_distinct_byte_count'] = retained
    row['original_membership_group_count'] = groups
    row['matched_no_selected_query_distinct_byte_count'] = batch[()]
    row['matched_at_least_one_selected_query_distinct_byte_count'] = retained-batch[()]
    row['matched_every_selected_query_distinct_byte_count'] = batch[tuple(selected)]
    row['queries'] = []
    for n in selected:
        a = sum(size for ids, size in batch.items() if n in ids)
        group_count = sum(n in ids for ids in batch)
        row['queries'].append([n, a, retained-a, group_count, groups-group_count])
    row['pairs'] = []
    for a, b in combinations(selected, 2):
        left = sum(size for ids, size in batch.items() if a in ids)
        right = sum(size for ids, size in batch.items() if b in ids)
        shared = sum(size for ids, size in batch.items() if a in ids and b in ids)
        union = left+right-shared
        row['pairs'].append([a, b, shared, left-shared, right-shared, union, retained-union,
                             left == right == shared])
    return row


def test_internally_consistent_child_still_cannot_exceed_global_counts(full_query):
    value = project(full_query, ['global-source', 'source-002'], [1])
    parent, child = value['populations']
    count = parent['retained_distinct_byte_count']+1
    child['original_coordinate_space_bytes'] = max(child['original_coordinate_space_bytes'], count)
    rebuild(child, [1], Counter({(1,): count}), 1)
    value, expected = seal(value)
    with pytest.raises(ValueError, match='exceed selected global membership'):
        verify.project(value, expected)


def test_internally_consistent_marker_cannot_exceed_selected_candidate_union(full_query):
    value = project(full_query, ['global-candidate', 'global-marker_candidate'], [1])
    total, marker = value['populations']
    rebuild(marker, [1], Counter({(1,): total['retained_distinct_byte_count']+1}), 1)
    value, expected = seal(value)
    with pytest.raises(ValueError, match='exceed selected candidate union'):
        verify.project(value, expected)


def test_exact_packet_pin_and_original_report_boundary(full_query):
    value = project(full_query, ['global-source'], [1])
    with pytest.raises(ValueError):
        verify.project(value, '0'*64)
    with pytest.raises(ValueError):
        verify.project(full_query, full_query[query.PIN])
    result = verify.project(value, value[compact.PIN])
    assert result['original_snapshot_membership_groups_reconstructed'] is False
    assert result['original_membership_group_counts_independently_reproduced'] is False
    assert result['selected_predicates_reexecuted_against_original_membership'] is False
    assert result['omitted_predicate_arithmetic_verified'] is False
    assert result['omitted_population_arithmetic_verified'] is False


@pytest.fixture
def standalone_compact(full_query, tmp_path):
    packet = project(full_query, ['global-source', 'source-002'], [1, 3, 4])
    path = tmp_path/'standalone-compact.json'
    path.write_bytes(compact.canonical(packet))
    path.chmod(0o600)
    return path, packet[compact.PIN], packet


def test_standalone_file_preview_and_receipt_custody(standalone_compact, tmp_path):
    path, expected, packet = standalone_compact
    with pytest.raises(ValueError):
        verify.preview(path, expected)
    value = verify.preview(path, expected, confirmed=True)
    assert value == verify.project(packet, expected)
    target = tmp_path/'compact-verification.json'
    with pytest.raises(ValueError):
        verify.retain(path, expected, target=target, verification_pin='0'*64, confirmed=True)
    assert not target.exists()
    assert verify.retain(path, expected, target=target, verification_pin=value[verify.PIN],
                         confirmed=True) == value
    assert verify.retain(path, expected, target=target, verification_pin=value[verify.PIN],
                         confirmed=True, verify=True) == value
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        verify.retain(path, expected, target=path, verification_pin=value[verify.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        verify.retain(path, expected, target=target, verification_pin=value[verify.PIN],
                      confirmed=True, verify=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        verify.preview(path, expected, confirmed=True)


@pytest.mark.parametrize('family', verify.FAMILIES)
def test_typed_pages_preserve_exact_scope_and_original_denominators(standalone_compact, family):
    path, expected, packet = standalone_compact
    value = verify.preview(path, expected, confirmed=True)
    rows = verify._rows(packet, family)
    collected, offset = [], 0
    while True:
        page = verify.page(path, expected, value[verify.PIN], family, offset, 2, confirmed=True)
        assert page['global_denominators'] == packet['global_denominators']
        assert page['original_population_count'] == 13
        assert page['selected_population_count'] == 2
        assert page['omitted_population_count'] == 11
        assert page['selected_query_ordinals'] == [1, 3, 4]
        assert page['selected_population_ids'] == ['global-source', 'source-002']
        assert page['original_row_count'] == len(rows)
        assert all(page[key] is False for key in verify.FALSE_FIELDS)
        collected.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert collected == rows
    with pytest.raises(ValueError):
        verify.page(path, expected, '0'*64, family, 0, 2, confirmed=True)
    with pytest.raises(ValueError):
        verify.page(path, expected, value[verify.PIN], family, len(rows)+1, 2, confirmed=True)


def test_cli_standalone_packet_verification_and_typed_pair_page(standalone_compact, capsys):
    path, expected, packet = standalone_compact
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-verify'
    args = ['--retained-compact-query', str(path), '--compact-query-sha256', expected,
            '--confirm-local-compact-query-verification']
    assert cli.main([route, 'preview', *args]) == 0
    result_pin = capsys.readouterr().out.strip()
    assert cli.main([route, 'page', *args, '--verification-sha256', result_pin,
                     '--family', 'pair_counts', '--limit', '1', '--show-private-json']) == 0
    page = json.loads(capsys.readouterr().out)
    assert page['rows'][0]['population_id'] == 'global-source'
    assert page['rows'][0]['left_query_ordinal'] == 1
    assert page['rows'][0]['right_query_ordinal'] == 3
    assert page['next_offset'] == 1
