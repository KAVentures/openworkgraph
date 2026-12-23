"""Exact multi-snapshot selection membership: synthetic retained source only."""
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
import random

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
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


def byte_set(intervals):
    return {i for start, end in intervals for i in range(start, end)}


def oracle(retained, selections, ordinals):
    if not ordinals:
        return None
    values = {n: byte_set(selections[n]) for n in ordinals}
    return Counter(tuple(n for n in ordinals if b in values[n]) for b in byte_set(retained))


@pytest.mark.parametrize('retained,selections,ordinals,expected', [
    ([], {}, [], None),
    ([[0, 3]], {}, [], None),
    ([], {2: []}, [2], Counter()),
    ([[0, 3]], {2: []}, [2], Counter({(): 3})),
    ([[0, 3]], {2: [[0, 3]]}, [2], Counter({(2,): 3})),
    ([[0, 3]], {2: [[0, 2]], 4: [[1, 3]]}, [2, 4],
     Counter({(2,): 1, (2, 4): 1, (4,): 1})),
    ([[0, 3], [5, 9]], {1: [[0, 3], [5, 7]], 6: [[5, 9]]}, [1, 6],
     Counter({(1,): 3, (1, 6): 2, (6,): 2})),
    ([[0, 10]], {1: [[1, 6]], 2: [[3, 5], [8, 10]], 6: [[5, 9]]}, [1, 2, 6],
     Counter({(): 1, (1,): 2, (1, 2): 2, (1, 6): 1, (6,): 2,
              (2, 6): 1, (2,): 1})),
])
def test_interval_sweep_matches_exact_explicit_memberships(retained, selections, ordinals, expected):
    assert membership.membership(retained, selections, ordinals) == expected
    assert oracle(retained, selections, ordinals) == expected


def runs(values):
    result = []
    for value in sorted(values):
        if result and result[-1][1] == value:
            result[-1][1] += 1
        else:
            result.append([value, value+1])
    return result


def test_randomized_small_sweep_matches_independent_byte_set_oracle():
    rng = random.Random(349105)
    for _ in range(250):
        original = {i for i in range(48) if rng.random() < .72}
        ordinals = sorted(rng.sample(range(1, 7), rng.randrange(7)))
        selections = {ordinal: runs({i for i in original if rng.random() < .45})
                      for ordinal in ordinals}
        retained = runs(original)
        result = membership.membership(retained, selections, ordinals)
        assert result == oracle(retained, selections, ordinals)
        description = membership._describe(len(original), result, ordinals)
        if ordinals:
            assert sum(row['distinct_byte_count'] for row in description[
                'selected_snapshot_count_histogram']) == len(original)
            assert description['selected_in_no_supplied_selection_distinct_byte_count'] == result[()]
            assert description['selected_in_every_supplied_selection_distinct_byte_count'] == result[tuple(ordinals)]
            for left, right in combinations(range(1, 7), 2):
                actual = membership._pair_from_membership(description, left, right, ordinals)
                a = selections.get(left)
                b = selections.get(right)
                assert actual == comparison._overlap(a, b)
        else:
            assert description['membership_groups'] is None
            assert description['selected_snapshot_count_histogram'] is None
            assert description['selected_in_no_supplied_selection_distinct_byte_count'] is None


def test_boundary_event_sweep_normalizes_duplicate_adjacent_and_overlapping_intervals():
    retained = [[0, 8], [2, 9], [9, 12], [20, 23]]
    selections = {1: [[2, 4], [3, 7], [7, 9], [20, 21]],
                  4: [[0, 2], [4, 8], [8, 10], [21, 23]],
                  6: [[0, 12], [20, 23]]}
    actual = membership.membership(retained, selections, [1, 4, 6])
    assert actual == oracle(retained, selections, [1, 4, 6])
    assert sum(actual.values()) == 15
    assert not actual[()]


@pytest.mark.parametrize('ordinals,selections', [
    ([1, 1], {1: []}), ([3, 2], {2: [], 3: []}), ([0], {0: []}),
    ([7], {7: []}), ([True], {True: []}), ([1], {}), ([], {1: []}),
    ([1], {1: [[2, 5]]}), ([1], {1: [[-1, 2]]}), ([1], {1: [[1, 1]]}),
])
def test_sweep_refuses_invalid_population_and_selection_outside_retained_union(ordinals, selections):
    with pytest.raises(ValueError):
        membership.membership([[0, 3]], selections, ordinals)


def report_for(complete, modes):
    compared = compare(complete, modes)
    return membership.project(complete[0], complete[1], compared, compared[comparison.PIN])


def populations(value):
    return {row['population']: row for row in value['populations']}


@pytest.mark.parametrize('modes,supplied', [
    (('baseline', 'claims'), []),
    (('baseline', 'selection'), [2]),
    (('claims', 'contexts'), [2]),
    (('claim-selection', 'combined'), [1, 2]),
    (tuple(ledger.MODES), [3, 4, 5, 6]),
])
def test_original_denominators_and_unavailable_selection_population(complete, modes, supplied):
    value = report_for(complete, modes)
    assert value['snapshot_count'] == len(modes)
    assert value['supplied_selection_snapshot_ordinals'] == supplied
    assert value['missing_selection_snapshot_ordinals'] == [
        n for n in range(1, len(modes)+1) if n not in supplied]
    assert value['supplied_selection_snapshot_count'] == len(supplied)
    assert value['claim_count'] == 2
    assert value['citation_count'] == 4
    assert value['literal_occurrence_count'] == value['retained_occurrence_count'] == 7
    assert value['unretained_occurrence_count'] == 0
    assert value['original_artifact_count'] == len(value['sources']) == 3
    assert value['selected_candidate_count'] == len(value['candidates']) == 2
    assert value['all_original_pair_overlap_denominators_rechecked']
    assert value['private_coordinates_and_text_excluded']
    assert all(value[key] is False for key in membership.FALSE_FIELDS)
    by_kind = populations(value)
    assert list(by_kind) == list(membership.KINDS)
    for population in by_kind.values():
        assert population['supplied_selection_snapshot_count'] == len(supplied)
        if supplied:
            assert sum(r['distinct_byte_count'] for r in population[
                'selected_snapshot_count_histogram']) == population['retained_distinct_byte_count']
            assert [r['snapshot_ordinal'] for r in population[
                'selected_distinct_byte_count_by_snapshot']] == supplied
        else:
            assert population['membership_groups'] is None
            assert population['selected_in_no_supplied_selection_distinct_byte_count'] is None
    assert by_kind['candidate']['retained_distinct_byte_count'] == (
        by_kind['copied_candidate']['retained_distinct_byte_count'] +
        by_kind['marker_candidate']['retained_distinct_byte_count'])


def test_same_reused_selection_is_not_independent_reviewer_consensus(complete):
    value = report_for(complete, tuple(ledger.MODES))
    assert value['snapshots'][2]['selection_artifact_sha256'] == value['snapshots'][5]['selection_artifact_sha256']
    for population in value['populations']:
        groups = population['membership_groups']
        assert all(row['selected_snapshot_ordinals'] in ([], [3, 4, 5, 6]) for row in groups)
        assert all(row['distinct_byte_count'] == 0 for row in
                   population['selected_snapshot_count_histogram'][1:-1])
        assert population['selected_at_least_once_distinct_byte_count'] == population[
            'selected_in_every_supplied_selection_distinct_byte_count']
    assert value['selection_frequency_is_reviewer_agreement'] is False
    assert value['independent_reviewers_verified'] is False


def test_three_distinct_selections_produce_exact_intersection_memberships(journey):
    report = trace(journey)
    report_pin = report[provenance.PIN]
    source = journey[0][3]
    ledgers = []
    for chosen in (1, 2, 3):
        value = ledger.project('selection', report, report_pin, source,
            selection_binding=selection_binding(report, [[], [], [chosen], []]))
        ledgers.append(snapshot(value))
    compared = comparison.project(report, report_pin, pin('index'), ledgers)
    value = membership.project(report, report_pin, compared, compared[comparison.PIN])
    source_value = populations(value)['source']
    groups = {tuple(row['selected_snapshot_ordinals']): row['distinct_byte_count']
              for row in source_value['membership_groups']}
    assert groups[(1,)] == groups[(1, 2)] == groups[(2, 3)] == groups[(3,)] == 1
    assert groups[()] == source_value['retained_distinct_byte_count'] - 4
    assert source_value['selected_at_least_once_distinct_byte_count'] == 4
    assert source_value['selected_in_every_supplied_selection_distinct_byte_count'] == 0
    assert source_value['selected_snapshot_count_histogram'][1]['distinct_byte_count'] == 2
    assert source_value['selected_snapshot_count_histogram'][2]['distinct_byte_count'] == 2
    assert populations(value)['marker_candidate']['selected_at_least_once_distinct_byte_count'] == 0


def test_explicit_empty_selection_keeps_observed_zero_separate_from_missing(journey):
    report = trace(journey)
    report_pin = report[provenance.PIN]
    source = journey[0][3]
    base = ledger.project('baseline', report, report_pin, source)
    empty = ledger.project('selection', report, report_pin, source,
        selection_binding=selection_binding(report, [[], [], [], []]))
    compared = comparison.project(report, report_pin, pin('index'), [snapshot(base), snapshot(empty)])
    value = membership.project(report, report_pin, compared, compared[comparison.PIN])
    assert value['supplied_selection_snapshot_ordinals'] == [2]
    assert value['snapshots'][0]['selected_distinct_byte_counts'] == dict.fromkeys(membership.KINDS)
    assert value['snapshots'][1]['selected_distinct_byte_counts'] == dict.fromkeys(membership.KINDS, 0)
    for row in value['populations']:
        assert row['selected_at_least_once_distinct_byte_count'] == 0
        assert row['selected_in_no_supplied_selection_distinct_byte_count'] == row['retained_distinct_byte_count']
        assert row['selected_in_every_supplied_selection_distinct_byte_count'] == 0


@pytest.mark.parametrize('outcome', ['declined', 'insufficient_evidence'])
def test_no_claim_response_does_not_fabricate_distinct_review_snapshots(material_summary, outcome):
    original = make_journey(material_summary, outcome=outcome)
    report = trace(original, 1)
    report_pin = report[provenance.PIN]
    source = original[0][3]
    base = ledger.project('baseline', report, report_pin, source)
    assert base['claim_count'] == base['citation_count'] == base['literal_occurrence_count'] == 0
    assert base['original_artifact_count'] == 3
    assert base['selected_candidate_count'] == 2
    # The existing review contracts require a nonempty roster. An empty
    # synthetic review would falsely create a second distinct ledger.
    with pytest.raises(ValueError, match='nonempty original claim roster'):
        claim_binding(source, [])
    with pytest.raises(ValueError, match='explicit choice per original citation'):
        selection_binding(report, [])
    with pytest.raises(ValueError, match='Repeated retained ledger identity'):
        comparison.project(report, report_pin, pin('index'), [snapshot(base), snapshot(base)])


def test_unretained_matches_do_not_acquire_membership_coordinates(journey):
    report = trace(journey, 1)
    report_pin = report[provenance.PIN]
    source = journey[0][3]
    base = ledger.project('baseline', report, report_pin, source)
    selected = ledger.project('selection', report, report_pin, source,
                              selection_binding=selection_binding(report, [[1], [1], [], []]))
    compared = comparison.project(report, report_pin, pin('index'), [snapshot(base), snapshot(selected)])
    value = membership.project(report, report_pin, compared, compared[comparison.PIN])
    assert value['literal_occurrence_count'] == 7
    assert value['retained_occurrence_count'] == 4
    assert value['unretained_occurrence_count'] == 3
    assert value['supplied_selection_snapshot_ordinals'] == [2]
    assert value['original_artifact_count'] == 3
    assert value['selected_candidate_count'] == 2
    assert value['unretained_matches_assigned_coordinates'] is False
    assert populations(value)['source']['retained_distinct_byte_count'] == report[
        'retained_quote_distinct_copied_source_byte_count']


@pytest.mark.parametrize('mutation', [
    lambda v: v['pairs'][0]['selected_source_overlap'].update(shared_distinct_byte_count=99),
    lambda v: v['pair_source_coverage'][0].update(artifact_ordinal=99),
    lambda v: v['pair_candidate_coverage'][0]['selected_marker_overlap'].update(union_distinct_byte_count=1),
    lambda v: v['snapshots'][1].update(inspection_selected_occurrence_count=99),
    lambda v: v['citations'][0]['snapshot_selected_occurrence_ordinals'].__setitem__(1, [99]),
    lambda v: v['citations'][0]['snapshot_selected_occurrence_ordinals'].__setitem__(0, []),
    lambda v: v.update(branch_analysis_quote_provenance_sha256='0'*64),
    lambda v: v.update(execution_authorized=True),
])
def test_resealed_inconsistent_comparison_cannot_change_exact_memberships(complete, mutation):
    compared = deepcopy(compare(complete, ('baseline', 'combined')))
    mutation(compared)
    compared.pop(comparison.PIN)
    compared[comparison.PIN] = comparison.digest(compared)
    with pytest.raises(ValueError):
        membership.project(complete[0], complete[1], compared, compared[comparison.PIN])


def test_private_coordinates_source_text_and_reason_text_excluded(complete):
    value = report_for(complete, tuple(ledger.MODES))
    raw = membership.canonical(value)
    for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                       b'An unverified statement', b'before [MASKED] after',
                       b'Entirely omitted private artifact', b'Second retained candidate',
                       b'private suffix', b'[MASKED]', b'start_byte', b'end_byte_exclusive'):
        assert prohibited not in raw
    assert value['context_expansion_bytes_excluded']
    assert value['unretained_matches_assigned_coordinates'] is False


@pytest.mark.parametrize('family', membership.FAMILIES)
def test_all_pages_preserve_exact_global_and_selection_denominators(complete, family):
    value = report_for(complete, tuple(ledger.MODES))
    offset, rows = 0, []
    while True:
        page = membership.page(value, value[membership.PIN], family, offset, 1)
        assert page['snapshot_count'] == 6
        assert page['supplied_selection_snapshot_ordinals'] == [3, 4, 5, 6]
        assert page['missing_selection_snapshot_ordinals'] == [1, 2]
        assert page['claim_count'] == 2
        assert page['citation_count'] == 4
        assert page['retained_occurrence_count'] == 7
        assert page['original_artifact_count'] == 3
        assert all(page[key] is False for key in membership.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == value[family]
    with pytest.raises(ValueError):
        membership.page(value, '0'*64, family, 0, 1)


def test_retained_membership_full_replay_and_output_custody(retained_comparison, tmp_path):
    args, controls, _ = retained_comparison
    compared = comparison.preview(*args, confirmed=True, confirmations=controls)
    path = tmp_path / 'exact-private-comparison-for-membership.json'
    comparison.retain(*args, target=path, expected=compared[comparison.PIN],
                      confirmed=True, confirmations=controls)
    bound = (args, path, compared[comparison.PIN])
    with pytest.raises(ValueError):
        membership.preview(*bound, confirmations=controls)
    value = membership.preview(*bound, confirmed=True, confirmations=controls)
    assert value['snapshot_count'] == 2
    assert value['supplied_selection_snapshot_ordinals'] == [2]
    target = tmp_path / 'exact-private-selection-membership.json'
    with pytest.raises(ValueError):
        membership.retain(*bound, target=target, expected='0'*64,
                          confirmed=True, confirmations=controls)
    assert not target.exists()
    assert membership.retain(*bound, target=target, expected=value[membership.PIN],
                             confirmed=True, confirmations=controls) == value
    assert membership.retain(*bound, target=target, expected=value[membership.PIN],
                             confirmed=True, confirmations=controls, verify=True) == value
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        membership.retain(*bound, target=path, expected=value[membership.PIN],
                          confirmed=True, confirmations=controls)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        membership.retain(*bound, target=target, expected=value[membership.PIN],
                          confirmed=True, confirmations=controls, verify=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        membership.preview(*bound, confirmed=True, confirmations=controls)
