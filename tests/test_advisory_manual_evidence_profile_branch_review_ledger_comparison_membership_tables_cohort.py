"""Exact local cohort set arithmetic, with independent synthetic oracles."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import json
import random

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_cohort_operator as cohort
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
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
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification import (
    package, retained_table_package,
)


def typed_populations(value):
    return {row['population_id']: row for row in value['populations']}


def verified_package(complete, modes=tuple(ledger.MODES)):
    value, files, receipt = package(complete, modes)
    package_pin = receipt[tabular.PIN]
    _, verification = verifier.verify_files(files, package_pin)
    return value, files, package_pin, verification


def oracle(groups, chosen, other):
    """Expand only small synthetic counts into independent byte labels."""
    expanded = [set(group) for group, n in groups.items() for _ in range(n)]
    left, right = set(chosen), set(other)
    a = Counter(tuple(sorted(group & left)) for group in expanded)
    b = Counter(tuple(sorted(group & right)) for group in expanded)
    joint = Counter((len(group & left), len(group & right)) for group in expanded)
    cross = Counter((bool(group & left), bool(group & right)) for group in expanded)
    return a, b, joint, cross


def assert_oracle(value, groups, supplied, chosen):
    other = sorted(set(supplied)-set(chosen))
    a, b, joint, cross = oracle(groups, chosen, other)
    assert membership._counter(value['chosen_membership']) == a
    assert membership._counter(value['original_full_membership']) == groups
    assert value['retained_distinct_byte_count'] == sum(groups.values())
    assert value['chosen_selection_snapshot_count'] == len(chosen)
    assert value['other_supplied_selection_snapshot_count'] == len(other)
    if other:
        assert membership._counter(value['other_supplied_membership']) == b
        expected = {(i, j): joint[i, j] for i in range(len(chosen)+1)
                    for j in range(len(other)+1)}
        actual = {(row['chosen_selected_snapshot_count'], row['other_supplied_selected_snapshot_count']):
                  row['distinct_byte_count'] for row in value['joint_selection_count_histogram']}
        assert actual == expected
        metrics = value['cross_cohort_union_membership']
        assert metrics['selected_in_chosen_cohort_only_distinct_byte_count'] == cross[True, False]
        assert metrics['selected_in_other_supplied_only_distinct_byte_count'] == cross[False, True]
        assert metrics['selected_in_both_cohorts_distinct_byte_count'] == cross[True, True]
        assert metrics['selected_in_neither_cohort_distinct_byte_count'] == cross[False, False]
        assert metrics['selected_in_either_cohort_distinct_byte_count'] == sum(groups.values())-cross[False, False]
        assert metrics['chosen_minus_other_selected_union_byte_count'] == cross[True, False]-cross[False, True]
        assert metrics['exact_selected_union_sets_equal'] is (cross[True, False] == cross[False, True] == 0)
    else:
        assert value['joint_selection_count_histogram'] is None
        assert value['cross_cohort_union_membership'] is None
        assert value['other_supplied_membership']['membership_groups'] is None
        assert value['other_supplied_membership']['selected_at_least_once_distinct_byte_count'] is None
        assert value['chosen_membership'] == value['original_full_membership']


@pytest.mark.parametrize('groups,supplied,chosen', [
    (Counter(), [1], [1]),
    (Counter(), [1, 3], [3]),
    (Counter({(): 10}), [2], [2]),
    (Counter({(): 10}), [1, 3], [1]),
    (Counter({(1,): 5, (3,): 5}), [1, 3], [1]),
    (Counter({(1, 3): 5, (): 5}), [1, 3], [3]),
    (Counter({(1,): 2, (2,): 3, (3,): 4, (1, 3): 5, (1, 2, 3): 6, (): 7}),
     [1, 2, 3], [1, 3]),
    (Counter({(1, 3, 6): 3, (3,): 2, (6,): 1, (): 8}),
     [1, 3, 6], [1, 3, 6]),
])
def test_explicit_cohort_partition_matches_independent_byte_oracle(groups, supplied, chosen):
    value = cohort.describe(sum(groups.values()), groups, supplied, chosen)
    assert_oracle(value, groups, supplied, chosen)


def test_randomized_cohort_partitions_match_independent_oracle():
    rng = random.Random(490315)
    for _ in range(300):
        supplied = sorted(rng.sample(range(1, 7), rng.randint(1, 6)))
        chosen = sorted(rng.sample(supplied, rng.randint(1, len(supplied))))
        groups = Counter(tuple(n for n in supplied if rng.random() < .5)
                         for _ in range(rng.randrange(65)))
        value = cohort.describe(sum(groups.values()), groups, supplied, chosen)
        assert_oracle(value, groups, supplied, chosen)


@pytest.mark.parametrize('supplied,chosen', [
    ([], []), ([], [1]), ([1], []), ([1], [2]),
    ([1, 3], [3, 1]), ([1, 3], [1, 1]), ([1, 3], [True]),
    ([1, 3], [0]), ([1, 3], [7]), ([1, 1], [1]), ([3, 1], [1]),
])
def test_missing_or_invalid_selection_ordinals_cannot_enter_cohort(supplied, chosen):
    with pytest.raises(ValueError):
        cohort.describe(0, Counter(), supplied, chosen)


@pytest.mark.parametrize('groups', [
    Counter({(): 1}), Counter({(2,): 2}), Counter({(1,): -1, (): 3}),
    Counter({(1,): 2, (): 0}), Counter({(1, 1): 2}),
])
def test_invalid_original_membership_group_cannot_enter_cohort(groups):
    with pytest.raises(ValueError):
        cohort.describe(2, groups, [1, 3], [1])


@pytest.mark.parametrize('chosen', [[3], [4], [3, 5], [4, 5, 6], [3, 4, 5, 6]])
def test_complete_package_cohort_preserves_original_population_and_unavailable_selection(
        complete, chosen):
    value, files, package_pin, verification = verified_package(complete)
    result = cohort.project(files, package_pin, verification[verifier.PIN], chosen)
    outside = sorted(set([3, 4, 5, 6])-set(chosen))
    assert result['original_supplied_selection_snapshot_ordinals'] == [3, 4, 5, 6]
    assert result['chosen_snapshot_ordinals'] == chosen
    assert result['other_supplied_snapshot_ordinals'] == outside
    assert result['missing_selection_snapshot_ordinals'] == [1, 2]
    assert result['chosen_snapshot_count'] == len(chosen)
    assert result['other_supplied_snapshot_count'] == len(outside)
    assert result['original_population_count'] == 13
    assert len(result['populations']) == 13
    assert len(result['global_populations']) == 4
    assert len(result['snapshots']) == 6
    assert result['global_denominators'] == verification['global_denominators']
    for original, row in zip(value['populations'], result['global_populations']):
        assert row['population_id'] == 'global-'+original['population']
        assert row['original_full_membership'] == {key: item for key, item in original.items()
                                                 if key != 'population'}
        assert_oracle(row, membership._counter(row['original_full_membership']), [3, 4, 5, 6], chosen)
        # Reused exact selection artifacts do not imply independent votes.
        if outside:
            assert row['cross_cohort_union_membership']['exact_selected_union_sets_equal']
            assert row['cross_cohort_union_membership']['selected_in_chosen_cohort_only_distinct_byte_count'] == 0
            assert row['cross_cohort_union_membership']['selected_in_other_supplied_only_distinct_byte_count'] == 0
    for row in result['snapshots']:
        n = row['snapshot_ordinal']
        assert row['cohort_role'] == ('chosen' if n in chosen else 'other_supplied'
                                     if n in outside else 'selection_unavailable')
        if n <= 2:
            assert all(item is None for item in row['selected_distinct_byte_counts'].values())
    assert result['retained_byte_denominators_conserved']
    assert result['unavailable_selections_excluded_from_both_cohorts']
    assert result['authoritative_original_source_replay_still_required']
    assert all(result[field] is False for field in cohort.FALSE_FIELDS)


def test_distinct_snapshot_cohorts_compare_exact_intersection_and_exclusive_bytes(journey):
    report = trace(journey)
    report_pin = report[provenance.PIN]
    source = journey[0][3]
    ledgers = []
    for ordinal in (1, 2, 3):
        value = ledger.project('selection', report, report_pin, source,
            selection_binding=selection_binding(report, [[], [], [ordinal], []]))
        ledgers.append(snapshot(value))
    compared = comparison.project(report, report_pin, pin('index'), ledgers)
    value = membership.project(report, report_pin, compared, compared[comparison.PIN])
    files, receipt = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    package_pin = receipt[tabular.PIN]
    _, verification = verifier.verify_files(files, package_pin)
    result = cohort.project(files, package_pin, verification[verifier.PIN], [1, 3])
    source_row = typed_populations(result)['global-source']
    assert source_row['chosen_membership']['selected_at_least_once_distinct_byte_count'] == 4
    assert source_row['other_supplied_membership']['selected_at_least_once_distinct_byte_count'] == 2
    cross = source_row['cross_cohort_union_membership']
    assert cross['selected_in_both_cohorts_distinct_byte_count'] == 2
    assert cross['selected_in_chosen_cohort_only_distinct_byte_count'] == 2
    assert cross['selected_in_other_supplied_only_distinct_byte_count'] == 0
    assert cross['chosen_minus_other_selected_union_byte_count'] == 2
    assert not cross['exact_selected_union_sets_equal']
    assert typed_populations(result)['global-marker_candidate']['chosen_membership'][
        'selected_at_least_once_distinct_byte_count'] == 0
    assert_oracle(source_row, membership._counter(source_row['original_full_membership']),
                  [1, 2, 3], [1, 3])


def test_no_supplied_selection_and_wrong_verification_pin_refused(complete):
    _, files, package_pin, verification = verified_package(complete, ('baseline', 'claims'))
    with pytest.raises(ValueError):
        cohort.project(files, package_pin, verification[verifier.PIN], [1])
    _, files, package_pin, verification = verified_package(complete)
    for chosen in ([], [1], [2, 3], [3, 3], [6, 3]):
        with pytest.raises(ValueError):
            cohort.project(files, package_pin, verification[verifier.PIN], chosen)
    with pytest.raises(ValueError):
        cohort.project(files, package_pin, '0'*64, [3])


def test_cohort_metadata_does_not_export_private_coordinates_or_text(complete):
    _, files, package_pin, verification = verified_package(complete)
    value = cohort.project(files, package_pin, verification[verifier.PIN], [3, 4])
    raw = cohort.canonical(value)
    for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                       b'An unverified statement', b'before [MASKED] after',
                       b'Entirely omitted private artifact', b'Second retained candidate',
                       b'private suffix', b'[MASKED]', b'start_byte', b'end_byte_exclusive'):
        assert prohibited not in raw
    assert value['underlying_source_artifacts_opened'] is False
    assert value['original_coordinate_memberships_independently_reconstructed'] is False


@pytest.mark.parametrize('family', cohort.FAMILIES)
def test_cohort_pages_preserve_original_denominators_and_exact_rows(complete, family):
    _, files, package_pin, verification = verified_package(complete)
    value = cohort.project(files, package_pin, verification[verifier.PIN], [3, 5])
    offset, collected = 0, []
    while True:
        page = cohort.page(value, value[cohort.PIN], family, offset, 3)
        assert page['global_denominators'] == value['global_denominators']
        assert page['original_population_count'] == 13
        assert page['chosen_snapshot_ordinals'] == [3, 5]
        assert page['other_supplied_snapshot_ordinals'] == [4, 6]
        assert page['missing_selection_snapshot_ordinals'] == [1, 2]
        assert page['original_row_count'] == len(value[family])
        assert all(page[key] is False for key in cohort.FALSE_FIELDS)
        collected.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert collected == value[family]
    with pytest.raises(ValueError):
        cohort.page(value, '0'*64, family, 0, 3)
    with pytest.raises(ValueError):
        cohort.page(value, value[cohort.PIN], family, len(value[family])+1, 3)


def test_retained_cohort_exact_replay_and_output_custody(retained_table_package, tmp_path):
    root, package_pin, _, _ = retained_table_package
    verification = verifier.preview(root, package_pin, confirmed=True)
    args = (root, package_pin, verification[verifier.PIN], [3, 5])
    with pytest.raises(ValueError):
        cohort.preview(*args)
    result = cohort.preview(*args, confirmed=True)
    target = tmp_path/'exact-local-cohort.json'
    with pytest.raises(ValueError):
        cohort.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert cohort.retain(*args, target=target, expected=result[cohort.PIN], confirmed=True) == result
    assert cohort.retain(*args, target=target, expected=result[cohort.PIN],
                         confirmed=True, verify=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        cohort.retain(*args, target=root/'nested.json', expected=result[cohort.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        cohort.retain(*args, target=target, expected=result[cohort.PIN], confirmed=True, verify=True)
    (root/tabular.GROUPS).write_bytes(b'changed')
    with pytest.raises(ValueError):
        cohort.preview(*args, confirmed=True)


def test_cli_cohort_preview_and_page_use_exact_package_and_explicit_ordinals(retained_table_package, capsys):
    root, package_pin, _, _ = retained_table_package
    verification = verifier.preview(root, package_pin, confirmed=True)
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-cohort'
    args = ['--retained-selection-membership-tables', str(root),
            '--selection-membership-tables-sha256', package_pin,
            '--verification-sha256', verification[verifier.PIN],
            '--chosen-snapshot-ordinal', '3', '--chosen-snapshot-ordinal', '5',
            '--confirm-local-membership-table-verification', '--confirm-local-membership-cohort']
    assert cli.main([route, 'preview', *args]) == 0
    expected = capsys.readouterr().out.strip()
    assert cli.main([route, 'page', *args, '--cohort-sha256', expected,
                     '--family', 'global_populations', '--limit', '1', '--show-private-json']) == 0
    value = json.loads(capsys.readouterr().out)
    assert value['chosen_snapshot_ordinals'] == [3, 5]
    assert value['other_supplied_snapshot_ordinals'] == [4, 6]
    assert value['rows'][0]['population_id'] == 'global-source'
    assert value['next_offset'] == 1
