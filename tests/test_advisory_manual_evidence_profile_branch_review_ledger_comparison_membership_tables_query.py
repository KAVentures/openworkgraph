"""Deterministic private query language and membership partition regressions."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import json
import random

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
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


def definition(supplied, predicates):
    return query.specification(pin('package'), pin('verification'), supplied, predicates)


def raw_groups(rows, field='selected_snapshot_ordinals'):
    return Counter({tuple(row[field]): row['distinct_byte_count'] for row in rows})


def reference(groups, supplied, predicates):
    """Independent tiny oracle: expand every retained byte into a separate label."""
    expanded = [set(group) for group, size in groups.items() for _ in range(size)]
    bitsets = []
    for predicate in predicates:
        required = predicate['required_snapshot_ordinals']
        excluded = predicate['excluded_snapshot_ordinals']
        minimum = predicate['min_selected_snapshot_count']
        maximum = predicate['max_selected_snapshot_count']
        bitsets.append({i for i, group in enumerate(expanded)
                        if all(n in group for n in required)
                        and all(n not in group for n in excluded)
                        and minimum <= sum(n in group for n in supplied) <= maximum})
    return expanded, bitsets


def assert_reference(value, groups, supplied, predicates):
    expanded, bitsets = reference(groups, supplied, predicates)
    assert value['retained_distinct_byte_count'] == len(expanded)
    assert value['original_membership_group_count'] == len(groups)
    assert membership._counter(value['original_full_membership']) == groups
    assert len(value['query_results']) == len(predicates)
    universe = set(range(len(expanded)))
    for i, row in enumerate(value['query_results']):
        assert row['query_ordinal'] == i+1
        for family, indexes in (('matched', bitsets[i]), ('unmatched', universe-bitsets[i])):
            actual = row[family]
            expected = Counter(tuple(sorted(expanded[j])) for j in indexes)
            assert actual['distinct_byte_count'] == len(indexes)
            assert raw_groups(actual['membership_groups']) == expected
            assert row[family+'_membership_group_count'] == len(expected)
            assert actual['selected_snapshot_count_histogram'] == [
                {'selected_snapshot_count': k,
                 'distinct_byte_count': sum(len(expanded[j]) == k for j in indexes)}
                for k in range(len(supplied)+1)]
            assert actual['selected_distinct_byte_count_by_snapshot'] == [
                {'snapshot_ordinal': n, 'distinct_byte_count': sum(n in expanded[j] for j in indexes)}
                for n in supplied]
    assert len(value['query_pairs']) == len(list(combinations(predicates, 2)))
    for i, j in combinations(range(len(predicates)), 2):
        pair = next(row for row in value['query_pairs']
                    if (row['left_query_ordinal'], row['right_query_ordinal']) == (i+1, j+1))
        a, b = bitsets[i], bitsets[j]
        assert pair['left_matched_distinct_byte_count'] == len(a)
        assert pair['right_matched_distinct_byte_count'] == len(b)
        assert pair['shared_matched_distinct_byte_count'] == len(a & b)
        assert pair['left_only_matched_distinct_byte_count'] == len(a-b)
        assert pair['right_only_matched_distinct_byte_count'] == len(b-a)
        assert pair['either_matched_distinct_byte_count'] == len(a | b)
        assert pair['neither_matched_distinct_byte_count'] == len(universe-(a | b))
        assert pair['exact_matched_retained_byte_sets_equal'] is (a == b)
    batch = Counter(tuple(i+1 for i, indexes in enumerate(bitsets) if j in indexes)
                    for j in universe)
    assert raw_groups(value['query_batch_membership_groups'], 'matched_query_ordinals') == batch
    assert value['matched_at_least_one_query_distinct_byte_count'] == len(set.union(*bitsets))
    assert value['matched_no_query_distinct_byte_count'] == len(universe-set.union(*bitsets))
    assert value['matched_every_query_distinct_byte_count'] == len(set.intersection(*bitsets))


@pytest.mark.parametrize('supplied,groups,predicates', [
    ([1], Counter(), [([], [], 0, 1)]),
    ([1], Counter({(): 5, (1,): 3}), [([], [], 0, 0), ([1], [], 1, 1)]),
    ([1, 3], Counter({(): 2, (1,): 3, (3,): 4, (1, 3): 5}),
     [([1], [], 1, 2), ([3], [], 1, 2), ([], [], 0, 2)]),
    ([1, 3, 6], Counter({(1, 6): 4, (3, 6): 8, (1, 3, 6): 1, (): 3}),
     [([6], [3], 1, 2), ([], [], 2, 2), ([], [1, 3, 6], 0, 0)]),
    ([1, 2, 3], Counter({(1, 2): 5, (2, 3): 5}), [([1], [], 1, 3), ([3], [], 1, 3)]),
])
def test_query_batch_exact_counts_against_independent_byte_oracle(supplied, groups, predicates):
    spec = definition(supplied, predicates)
    value = query.describe(sum(groups.values()), groups, supplied, spec['queries'])
    assert_reference(value, groups, supplied, spec['queries'])


def test_randomized_query_batches_match_independent_expanded_byte_oracle():
    rng = random.Random(864297)
    for _ in range(300):
        supplied = sorted(rng.sample(range(1, 7), rng.randint(1, 6)))
        groups = Counter(tuple(n for n in supplied if rng.random() < .5)
                         for _ in range(rng.randrange(65)))
        predicates = []
        seen = set()
        for _ in range(rng.randint(1, 8)):
            required = [n for n in supplied if rng.random() < .3]
            excluded = [n for n in supplied if n not in required and rng.random() < .3]
            lo = rng.randint(0, len(supplied)-len(excluded))
            hi = rng.randint(max(lo, len(required)), len(supplied)-len(excluded))
            identity = (tuple(required), tuple(excluded), lo, hi)
            if identity not in seen:
                predicates.append((required, excluded, lo, hi))
                seen.add(identity)
        spec = definition(supplied, predicates)
        value = query.describe(sum(groups.values()), groups, supplied, spec['queries'])
        assert_reference(value, groups, supplied, spec['queries'])


@pytest.mark.parametrize('supplied,predicates', [
    ([], [([], [], 0, 0)]),
    ([1, 3], []),
    ([1, 3], [([2], [], 0, 2)]),
    ([1, 3], [([], [2], 0, 2)]),
    ([1, 3], [([1], [1], 0, 2)]),
    ([1, 3], [([1, 3], [], 0, 1)]),
    ([1, 3], [([], [1, 3], 1, 2)]),
    ([1, 3], [([3, 1], [], 0, 2)]),
    ([1, 3], [([1, 1], [], 0, 2)]),
    ([1, 3], [([True], [], 0, 2)]),
    ([1, 3], [([], [], -1, 2)]),
    ([1, 3], [([], [], 1, 0)]),
    ([1, 3], [([], [], 0, 3)]),
    ([1, 3], [([], [], 0, True)]),
    ([1, 3], [([], [], 0, 2)]*2),
    ([1, 3], [([], [], 0, 2)]*9),
])
def test_invalid_or_unavailable_query_predicates_refused(supplied, predicates):
    with pytest.raises(ValueError):
        definition(supplied, predicates)


@pytest.mark.parametrize('fields', [
    ('s2_s1', 'none', '0', '2'), ('s1_s1', 'none', '0', '2'),
    ('s7', 'none', '0', '2'), ('1', 'none', '0', '2'),
    ('none', 's1_s3', '00', '2'), ('none', 'none', '0', '1.0'),
    ('none', 'none', '0', '1e2'), ('none', 'none', '0', '-1'),
    ('none', 'none', '0', '=1+1'),
])
def test_cli_predicate_parser_rejects_noncanonical_values(fields):
    with pytest.raises(ValueError):
        query.parse_predicate(fields)


def test_cli_predicate_parser_accepts_only_fixed_ordinal_set_labels():
    assert query.parse_predicate(('s1_s3', 's6', '1', '3')) == ([1, 3], [6], 1, 3)
    assert query.parse_predicate(('none', 'none', '0', '0')) == ([], [], 0, 0)


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(extra='private'),
    lambda v: v.update(format='different'),
    lambda v: v.update(branch_analysis_review_selection_membership_tables_sha256='0'*64),
    lambda v: v.update(branch_analysis_review_selection_membership_tables_verification_sha256='0'*64),
    lambda v: v.update(supplied_selection_snapshot_ordinals=[1, 2, 3]),
    lambda v: v['queries'][0].update(query_ordinal=2),
    lambda v: v['queries'][0].update(required_snapshot_ordinals=[2]),
    lambda v: v['queries'][0].update(execution_authorized=True),
    lambda v: v['queries'][0].update(min_selected_snapshot_count=4),
])
def test_resealed_invalid_specification_refused(mutate):
    value = definition([1, 3], [([1], [], 0, 2)])
    mutate(value)
    with pytest.raises(ValueError):
        query.validate_specification(value, query.digest(value), pin('package'),
                                     pin('verification'), [1, 3])


def test_logically_equivalent_distinct_predicates_not_mistaken_for_disjoint_queries():
    spec = definition([1, 3], [([1], [], 0, 2), ([1], [], 1, 2)])
    groups = Counter({(): 1, (1,): 2, (3,): 3, (1, 3): 4})
    value = query.describe(10, groups, [1, 3], spec['queries'])
    pair = value['query_pairs'][0]
    assert pair['exact_matched_retained_byte_sets_equal']
    assert pair['shared_matched_distinct_byte_count'] == 6
    assert value['matched_at_least_one_query_distinct_byte_count'] == 6
    assert value['matched_every_query_distinct_byte_count'] == 6


def verified_package(complete, modes=tuple(ledger.MODES)):
    value, files, receipt = package(complete, modes)
    package_pin = receipt[tabular.PIN]
    _, verification = verifier.verify_files(files, package_pin)
    return value, files, package_pin, verification


def bound_spec(package_pin, verification):
    return query.specification(package_pin, verification[verifier.PIN],
        verification['supplied_selection_snapshot_ordinals'],
        [([3], [], 1, 4), ([], [3], 0, 3), ([], [], 0, 4), ([4, 6], [], 2, 4)])


def test_verified_full_package_query_preserves_all_original_populations(complete):
    value, files, package_pin, verification = verified_package(complete)
    spec = bound_spec(package_pin, verification)
    result = query.project(files, package_pin, verification[verifier.PIN], spec, query.digest(spec))
    assert result['query_count'] == 4
    assert result['query_pair_count'] == 6
    assert result['original_population_count'] == 13
    assert len(result['global_populations']) == 4
    assert result['global_denominators'] == verification['global_denominators']
    assert result['supplied_selection_snapshot_ordinals'] == [3, 4, 5, 6]
    assert result['missing_selection_snapshot_ordinals'] == [1, 2]
    for original, row in zip(value['populations'], result['global_populations']):
        assert row['population_id'] == 'global-'+original['population']
        assert row['original_full_membership'] == {key: item for key, item in original.items()
                                                 if key != 'population'}
        assert_reference(row, membership._counter(row['original_full_membership']),
                         [3, 4, 5, 6], spec['queries'])
        assert row['query_results'][2]['unmatched']['distinct_byte_count'] == 0
        assert row['matched_no_query_distinct_byte_count'] == 0
        assert row['matched_at_least_one_query_distinct_byte_count'] == row['retained_distinct_byte_count']
    assert all(result[field] is False for field in query.FALSE_FIELDS)
    assert result['authoritative_original_source_replay_still_required']
    assert result['query_batch_membership_and_pair_overlap_reconciled']


def test_distinct_snapshot_query_overlap_counts_match_original_source_coordinates(journey):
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
    spec = query.specification(package_pin, verification[verifier.PIN], [1, 2, 3],
                               [([1], [], 1, 3), ([2], [], 1, 3), ([3], [], 1, 3)])
    result = query.project(files, package_pin, verification[verifier.PIN], spec, query.digest(spec))
    source_row = result['global_populations'][0]
    assert source_row['population_id'] == 'global-source'
    assert [row['matched']['distinct_byte_count'] for row in source_row['query_results']] == [2, 2, 2]
    assert [row['shared_matched_distinct_byte_count'] for row in source_row['query_pairs']] == [1, 0, 1]
    assert source_row['matched_at_least_one_query_distinct_byte_count'] == 4
    assert source_row['matched_every_query_distinct_byte_count'] == 0
    assert_reference(source_row, membership._counter(source_row['original_full_membership']),
                     [1, 2, 3], spec['queries'])


def test_wrong_verification_pin_and_specification_pin_refused(complete):
    _, files, package_pin, verification = verified_package(complete)
    spec = bound_spec(package_pin, verification)
    with pytest.raises(ValueError):
        query.project(files, package_pin, '0'*64, spec, query.digest(spec))
    with pytest.raises(ValueError):
        query.project(files, package_pin, verification[verifier.PIN], spec, '0'*64)


@pytest.mark.parametrize('family', query.FAMILIES)
def test_query_pages_preserve_exact_global_denominators(complete, family):
    _, files, package_pin, verification = verified_package(complete)
    spec = bound_spec(package_pin, verification)
    value = query.project(files, package_pin, verification[verifier.PIN], spec, query.digest(spec))
    collected, offset = [], 0
    while True:
        page = query.page(value, value[query.PIN], family, offset, 1)
        assert page['query_count'] == 4
        assert page['query_pair_count'] == 6
        assert page['original_population_count'] == 13
        assert page['global_denominators'] == value['global_denominators']
        assert page['supplied_selection_snapshot_ordinals'] == [3, 4, 5, 6]
        assert page['missing_selection_snapshot_ordinals'] == [1, 2]
        assert all(page[key] is False for key in query.FALSE_FIELDS)
        collected.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert collected == value[family]
    with pytest.raises(ValueError):
        query.page(value, '0'*64, family, 0, 1)


def test_query_specification_authoring_and_retention_are_independently_pinned(retained_table_package, tmp_path):
    root, package_pin, _, _ = retained_table_package
    verification = verifier.preview(root, package_pin, confirmed=True)
    args = (root, package_pin, verification[verifier.PIN],
            [([3], [], 1, 4), ([], [3], 0, 3)])
    with pytest.raises(ValueError):
        query.specification_preview(*args)
    value = query.specification_preview(*args, confirmed=True)
    expected = query.digest(value)
    path = tmp_path/'exact-private-query-spec.json'
    with pytest.raises(ValueError):
        query.retain_specification(*args, target=path, expected='0'*64, confirmed=True)
    assert not path.exists()
    assert query.retain_specification(*args, target=path, expected=expected, confirmed=True) == value
    assert path.read_bytes() == query.canonical(value)
    assert query.retain_specification(*args, target=path, expected=expected,
                                     confirmed=True, verify=True) == value
    with pytest.raises(ValueError):
        query.retain_specification(*args, target=root/'nested-spec.json',
                                   expected=expected, confirmed=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        query.retain_specification(*args, target=path, expected=expected, confirmed=True, verify=True)


def test_retained_query_full_package_replay_and_output_custody(retained_table_package, tmp_path):
    root, package_pin, _, _ = retained_table_package
    verification = verifier.preview(root, package_pin, confirmed=True)
    spec = bound_spec(package_pin, verification)
    spec_path, spec_pin = save(tmp_path/'exact-query-spec.json', spec)
    args = (root, package_pin, verification[verifier.PIN], spec_path, spec_pin)
    with pytest.raises(ValueError):
        query.preview(*args)
    value = query.preview(*args, confirmed=True)
    target = tmp_path/'exact-query-result.json'
    with pytest.raises(ValueError):
        query.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert query.retain(*args, target=target, expected=value[query.PIN], confirmed=True) == value
    assert query.retain(*args, target=target, expected=value[query.PIN], confirmed=True, verify=True) == value
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        query.retain(*args, target=spec_path, expected=value[query.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        query.retain(*args, target=target, expected=value[query.PIN], confirmed=True, verify=True)
    spec_path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        query.preview(*args, confirmed=True)


def test_cli_specification_authoring_and_query_page_round_trip(retained_table_package, tmp_path, capsys):
    root, package_pin, _, _ = retained_table_package
    verification = verifier.preview(root, package_pin, confirmed=True)
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query'
    base = ['--retained-selection-membership-tables', str(root),
            '--selection-membership-tables-sha256', package_pin,
            '--verification-sha256', verification[verifier.PIN],
            '--confirm-local-membership-table-verification']
    author = [*base, '--confirm-local-membership-query-specification',
              '--predicate', 's3', 'none', '1', '4',
              '--predicate', 'none', 's3', '0', '3']
    assert cli.main([route, 'spec-preview', *author]) == 0
    expected = capsys.readouterr().out.strip()
    spec_path = tmp_path/'query-specification.json'
    assert cli.main([route, 'spec-export', *author, '--output', str(spec_path),
                     '--expected-sha256', expected]) == 0
    assert capsys.readouterr().out.strip() == expected
    args = [*base, '--query-specification', str(spec_path), '--query-specification-sha256', expected,
            '--confirm-local-membership-query']
    assert cli.main([route, 'preview', *args]) == 0
    result_pin = capsys.readouterr().out.strip()
    assert cli.main([route, 'page', *args, '--query-sha256', result_pin,
                     '--family', 'global_populations', '--limit', '1', '--show-private-json']) == 0
    value = json.loads(capsys.readouterr().out)
    assert value['rows'][0]['population_id'] == 'global-source'
    assert value['query_count'] == 2
    assert value['next_offset'] == 1
