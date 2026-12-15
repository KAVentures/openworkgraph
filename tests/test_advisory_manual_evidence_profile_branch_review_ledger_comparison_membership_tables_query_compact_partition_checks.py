"""Cross-packet partition constraints and exact observed-subset projection."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import random

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_partition_checks as partitions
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
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification import rebuild, seal
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage import bound, make


def relations(result):
    return {(row['relation_kind'], row['parent_population_id']): row
            for row in result['cross_packet_partition_checks']['relations']}


def test_complete_split_scope_reconciles_every_observed_parent_subset(full_query):
    ids = list(by_id(full_query))
    first = project(full_query, ids[:4], [1, 2, 3, 4])
    second = project(full_query, ids[4:], [1, 2, 3, 4])
    result = coverage.project([bound(first), bound(second)])
    report = result['cross_packet_partition_checks']
    assert report['relation_count'] == 7
    assert report['complete_retained_byte_partitions_checked'] == 7
    assert report['joint_query_subset_checks_performed'] == 7*15
    assert report['complete_joint_partition_checks_performed'] == 7*15
    assert report['partial_joint_subset_bound_checks_performed'] == 0
    assert report['global_joint_satisfiability_proven'] is False
    for relation in report['relations']:
        assert relation['largest_complete_joint_query_subset_size'] == 4
        assert relation['observed_parent_joint_query_subset_count'] == 15
        assert relation['parent_query_subsets_without_component_observation_count'] == 0
        assert relation['complete_retained_byte_partition_checked']
    sizes = report['coordinate_size_checks']
    assert sizes['complete_original_artifact_size_partition_checked']
    assert sizes['supplied_artifact_coordinate_byte_count'] == sizes['original_material_byte_count']
    assert all(row['multiple_reported_coordinate_sizes_reconciled']
               for row in sizes['candidate_coordinate_size_checks'])


def test_partial_split_scope_checks_only_actually_joint_subsets(full_query):
    result = coverage.project(make(full_query, [
        (['global-source'], [1, 2, 3]),
        (['source-001', 'source-002', 'source-003'], [1, 2]),
        (['source-002'], [3]),
    ]))
    source = relations(result)['global_coordinate_partition', 'global-source']
    assert source['complete_retained_byte_partition_checked']
    assert source['observed_parent_joint_query_subset_count'] == 7
    assert source['joint_query_subset_checks_performed'] == 4
    assert source['complete_joint_partition_checks_performed'] == 3
    assert source['partial_joint_subset_bound_checks_performed'] == 1
    assert source['parent_query_subsets_without_component_observation_count'] == 3
    assert source['largest_complete_joint_query_subset_size'] == 2
    assert source['largest_partial_joint_query_subset_size'] == 1
    assert not source['joint_distribution_constructed_from_marginals']
    assert not source['missing_components_counted_as_zero']


def test_missing_parent_does_not_fabricate_complete_relationship(full_query):
    result = coverage.project(make(full_query, [
        (['source-001', 'source-002'], [1, 2]),
        (['source-003'], [1, 2]),
    ]))
    source = relations(result)['global_coordinate_partition', 'global-source']
    assert not source['parent_population_supplied']
    assert source['supplied_component_population_count'] == 3
    assert not source['complete_retained_byte_partition_checked']
    assert source['joint_query_subset_checks_performed'] == 0
    assert result['cross_packet_partition_checks']['coordinate_size_checks'][
        'complete_original_artifact_size_partition_checked']


def test_separate_zero_component_still_requires_actual_joint_observation(full_query):
    result = coverage.project(make(full_query, [
        (['global-source'], [1, 2]),
        (['source-002', 'source-003'], [1, 2]),
        (['source-001'], [1]),
    ]))
    source = relations(result)['global_coordinate_partition', 'global-source']
    assert source['complete_retained_byte_partition_checked']
    assert source['complete_joint_partition_checks_performed'] == 1
    assert source['partial_joint_subset_bound_checks_performed'] == 2
    assert source['largest_complete_joint_query_subset_size'] == 1


def checked(packet):
    value, expected = seal(packet)
    verify.project(value, expected)
    return value, expected


def altered_row(packet, selected, batch, groups):
    return rebuild(packet['populations'][0], selected, Counter(batch), groups)


def test_individually_valid_split_component_can_exceed_parent_retained_count(full_query):
    parent = project(full_query, ['global-source'], [1])
    child = project(full_query, ['source-002'], [1])
    altered_row(parent, [1], {(1,): 1}, 1)
    altered_row(child, [1], {(1,): 2}, 1)
    with pytest.raises(ValueError, match='component retained bytes exceed parent'):
        coverage.project([checked(parent), checked(child)])


def test_individually_valid_split_component_can_conflict_on_exact_common_joint_subset(full_query):
    parent = project(full_query, ['global-source'], [1, 2, 3])
    child = project(full_query, ['source-002'], [1, 3])
    altered_row(parent, [1, 2, 3], {(1, 3): 2}, 1)
    altered_row(child, [1, 3], {(3,): 1}, 1)
    with pytest.raises(ValueError, match='joint membership exceeds parent'):
        coverage.project([checked(parent), checked(child)])


def test_complete_split_components_must_equal_parent_retained_denominator(full_query):
    parent = project(full_query, ['global-source'], [1])
    children = project(full_query, ['source-001', 'source-002', 'source-003'], [2])
    altered_row(parent, [1], {(1,): 1}, 1)
    for row in children['populations']:
        rebuild(row, [2], Counter(), 0)
    with pytest.raises(ValueError, match='complete component retained bytes differ'):
        coverage.project([checked(parent), checked(children)])


def test_split_marker_partition_rejects_conflict_without_global_parent(full_query):
    parent = project(full_query, ['candidate-001-candidate'], [1, 3])
    marker = project(full_query, ['candidate-001-marker_candidate'], [1, 3])
    altered_row(parent, [1, 3], {(1, 3): 2}, 1)
    altered_row(marker, [1, 3], {(3,): 1}, 1)
    with pytest.raises(ValueError, match='joint membership exceeds parent'):
        coverage.project([checked(parent), checked(marker)])


def test_split_coordinate_size_consistency_even_without_query_overlap(full_query):
    total = project(full_query, ['candidate-001-candidate'], [1])
    copied = project(full_query, ['candidate-001-copied_candidate'], [2])
    copied['populations'][0]['original_coordinate_space_bytes'] += 1
    with pytest.raises(ValueError, match='candidate coordinate sizes differ'):
        coverage.project([bound(total), checked(copied)])


def test_split_original_material_sizes_cannot_exceed_original_denominator(full_query):
    first = project(full_query, ['source-001'], [1])
    second = project(full_query, ['source-002'], [2])
    first['populations'][0]['original_coordinate_space_bytes'] = (
        first['global_denominators']['original_material_byte_count'])
    with pytest.raises(ValueError, match='artifact sizes exceed original material bytes'):
        coverage.project([checked(first), bound(second)])


@pytest.mark.parametrize('ordinals', [[], [1], [1, 3, 8], list(range(1, 9))])
def test_query_mask_and_all_observed_subsets_are_exact(ordinals):
    mask = partitions._mask(ordinals)
    assert partitions._ordinals(mask) == ordinals
    expected = {partitions._mask(part) for size in range(1, len(ordinals)+1)
                for part in combinations(ordinals, size)}
    actual = list(partitions._submasks(mask))
    assert len(actual) == len(set(actual)) == len(expected)
    assert set(actual) == expected


@pytest.mark.parametrize('ordinals', [[0], [9], [True], [2, 1], [1, 1]])
def test_invalid_query_mask_refused(ordinals):
    with pytest.raises(ValueError):
        partitions._mask(ordinals)


def test_randomized_mask_projection_matches_independent_tuple_oracle():
    rng = random.Random(986432)
    for _ in range(300):
        ordinals = sorted(rng.sample(range(1, 9), rng.randint(1, 8)))
        selected = sorted(rng.sample(ordinals, rng.randint(1, len(ordinals))))
        tuples = Counter(tuple(n for n in ordinals if rng.random() < .5)
                         for _ in range(rng.randrange(100)))
        expected = Counter()
        for ids, size in tuples.items():
            expected[tuple(n for n in ids if n in selected)] += size
        encoded = Counter({partitions._mask(ids): size for ids, size in tuples.items()})
        actual = partitions._project(encoded, partitions._mask(selected))
        assert {tuple(partitions._ordinals(mask)): size for mask, size in actual.items()} == dict(expected)
        assert sum(actual.values()) == sum(tuples.values())
