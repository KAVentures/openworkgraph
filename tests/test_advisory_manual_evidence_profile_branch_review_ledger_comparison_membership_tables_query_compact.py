"""Exact compact private query projection and omission denominators."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import json

import pytest

from evals import advisory_investigation as cli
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


@pytest.fixture
def full_query(complete):
    _, files, package_pin, verification = verified_package(complete)
    spec = bound_spec(package_pin, verification)
    return query.project(files, package_pin, verification[verifier.PIN], spec, query.digest(spec))


def project(full, ids, ordinals, maximum=compact.MAX_BYTES):
    return compact.project(full, full[query.PIN], ids, ordinals, maximum)


def by_id(value):
    return {row['population_id']: row for row in value['populations']}


def assert_population(compact_row, original, supplied, predicates, selected):
    groups = membership._counter(original['original_full_membership'])
    expanded, bitsets = reference(groups, supplied, predicates)
    active = {n: bitsets[n-1] for n in selected}
    retained = set(range(len(expanded)))
    assert compact_row['retained_distinct_byte_count'] == len(expanded)
    assert compact_row['original_membership_group_count'] == len(groups)
    assert compact_row['queries'] == [
        [n, len(active[n]), len(retained-active[n]),
         len({tuple(sorted(expanded[i])) for i in active[n]}),
         len({tuple(sorted(expanded[i])) for i in retained-active[n]})] for n in selected]
    expected_pairs = []
    for a, b in combinations(selected, 2):
        left, right = active[a], active[b]
        expected_pairs.append([a, b, len(left & right), len(left-right), len(right-left),
                               len(left | right), len(retained-(left | right)), left == right])
    assert compact_row['pairs'] == expected_pairs
    groups = Counter(tuple(n for n in selected if i in active[n]) for i in retained)
    assert compact_row['batch_membership'] == [
        [list(ids), groups[ids]] for ids in sorted(groups, key=lambda ids: (len(ids), ids))]
    assert compact_row['matched_at_least_one_selected_query_distinct_byte_count'] == len(
        set.union(*active.values()))
    assert compact_row['matched_no_selected_query_distinct_byte_count'] == len(
        retained-set.union(*active.values()))
    assert compact_row['matched_every_selected_query_distinct_byte_count'] == len(
        set.intersection(*active.values()))


@pytest.mark.parametrize('ids,ordinals', [
    (['global-source'], [1]),
    (['global-source', 'global-candidate'], [1, 2]),
    (['global-source', 'source-002', 'candidate-001-marker_candidate'], [1, 3, 4]),
    (['global-marker_candidate', 'source-001'], [2, 4]),
    (['candidate-001-candidate', 'candidate-001-copied_candidate'], [1, 2, 3, 4]),
])
def test_exact_compact_population_and_query_scope_against_independent_byte_oracle(full_query, ids, ordinals):
    value = project(full_query, ids, ordinals)
    assert value['selected_population_ids'] == ids
    assert value['selected_query_ordinals'] == ordinals
    assert value['selected_population_count'] == len(ids)
    assert value['omitted_population_count'] == 13-len(ids)
    assert value['original_population_count'] == 13
    assert value['original_query_count'] == 4
    assert value['selected_query_count'] == len(ordinals)
    assert value['omitted_query_count'] == 4-len(ordinals)
    assert value['selected_query_pair_count'] == len(list(combinations(ordinals, 2)))
    assert value['omitted_query_ordinals'] == [n for n in range(1, 5) if n not in ordinals]
    assert value['omitted_population_ids'] == [identity for identity in by_id(full_query) if identity not in ids]
    assert value['global_denominators'] == full_query['global_denominators']
    assert value['supplied_selection_snapshot_ordinals'] == [3, 4, 5, 6]
    assert value['missing_selection_snapshot_ordinals'] == [1, 2]
    assert value['selected_predicates'] == [full_query['queries'][n-1] for n in ordinals]
    assert value['query_columns'] == list(compact.QUERY_COLUMNS)
    assert value['pair_columns'] == list(compact.PAIR_COLUMNS)
    assert value['batch_membership_columns'] == list(compact.BATCH_COLUMNS)
    assert list(by_id(value)) == ids
    for identity, row in by_id(value).items():
        assert_population(row, by_id(full_query)[identity], [3, 4, 5, 6],
                          full_query['queries'], ordinals)
    for count in value['population_scope_counts']:
        assert count['selected_population_count'] + count['omitted_population_count'] == count['original_population_count']
    assert sum(row['original_population_count'] for row in value['population_scope_counts']) == 13
    assert sum(row['selected_population_count'] for row in value['population_scope_counts']) == len(ids)
    assert all(value[field] is False for field in compact.FALSE_FIELDS)
    assert value['global_and_row_populations_must_not_be_added']
    assert value['authoritative_original_source_replay_still_required']
    assert project(full_query, ids, ordinals) == value


def test_omitting_universal_predicate_changes_batch_without_inventing_unmatched_original_bytes(full_query):
    # Predicate 3 matched the entire original union. Selecting only
    # predicate 1 must instead count bytes that did not match predicate 1.
    original = by_id(full_query)['global-source']
    assert original['matched_no_query_distinct_byte_count'] == 0
    value = project(full_query, ['global-source'], [1])
    row = value['populations'][0]
    assert row['matched_no_selected_query_distinct_byte_count'] == original['query_results'][0]['unmatched']['distinct_byte_count']
    assert row['matched_at_least_one_selected_query_distinct_byte_count'] == original['query_results'][0]['matched']['distinct_byte_count']
    assert row['pairs'] == []
    assert value['omitted_predicates_are_unmatched'] is False
    assert value['omitted_query_ordinals'] == [2, 3, 4]


def test_all_selected_rows_retain_complete_counts_but_not_full_report(full_query):
    ids = list(by_id(full_query))
    value = project(full_query, ids, [1, 2, 3, 4])
    assert value['omitted_population_count'] == value['omitted_query_count'] == 0
    assert value['omitted_population_ids'] == value['omitted_query_ordinals'] == []
    for row in value['populations']:
        original = by_id(full_query)[row['population_id']]
        assert row['matched_at_least_one_selected_query_distinct_byte_count'] == original['matched_at_least_one_query_distinct_byte_count']
        assert row['matched_every_selected_query_distinct_byte_count'] == original['matched_every_query_distinct_byte_count']
        assert row['matched_no_selected_query_distinct_byte_count'] == original['matched_no_query_distinct_byte_count']
    # The compact contract deliberately omits original nested distributions.
    assert len(compact.canonical(value)) < len(query.canonical(full_query))
    assert value['compact_packet_is_complete_original_query_report'] is False
    assert value['original_report_retained_separately_for_full_detail']


@pytest.mark.parametrize('ids,ordinals', [
    ([], [1]), (['unknown'], [1]), (['source-999'], [1]),
    (['global-source', 'global-source'], [1]),
    (['source-001', 'global-source'], [1]),
    (['global-source'], []), (['global-source'], [0]), (['global-source'], [5]),
    (['global-source'], [2, 1]), (['global-source'], [1, 1]),
    (['global-source'], [True]), (['=1+1'], [1]),
])
def test_invalid_or_inferred_scope_refused(full_query, ids, ordinals):
    with pytest.raises(ValueError):
        project(full_query, ids, ordinals)


def test_packet_byte_budget_is_explicit_and_never_silently_truncates(full_query):
    args = (['global-source'], [1, 2, 3, 4])
    for maximum in (0, 1, compact.MAX_BYTES+1):
        with pytest.raises(ValueError):
            project(full_query, *args, maximum)
    with pytest.raises(ValueError):
        compact.project(full_query, '0'*64, *args, compact.MAX_BYTES)


@pytest.mark.parametrize('mutate', [
    lambda v: v['populations'][0]['query_results'][0]['matched'].update(distinct_byte_count=99),
    lambda v: v['populations'][0]['query_batch_membership_groups'][0].update(distinct_byte_count=99),
    lambda v: v['populations'][0]['query_pairs'][0].update(shared_matched_distinct_byte_count=99),
    lambda v: v['populations'][0].update(original_membership_group_count=99),
    lambda v: v['queries'][0].update(required_snapshot_ordinals=[1]),
    lambda v: v['populations'][1].update(population_id='global-source'),
    lambda v: v.update(query_pair_count=0),
    lambda v: v.update(missing_selection_snapshot_ordinals=[]),
    lambda v: v.update(execution_authorized=True),
])
def test_resealed_inconsistent_query_data_refused(full_query, mutate):
    changed = deepcopy(full_query)
    mutate(changed)
    # Keep global row aliases exact after changing an underlying row,
    # so arithmetic checks rather than alias checks exercise those cases.
    changed['global_populations'] = changed['populations'][:4]
    changed.pop(query.PIN)
    changed[query.PIN] = query.digest(changed)
    with pytest.raises(ValueError):
        project(changed, ['global-source'], [1, 2])


def test_packet_excludes_private_source_text_and_coordinates(full_query):
    value = project(full_query, ['global-source', 'source-002'], [1, 2])
    raw = compact.canonical(value)
    for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                       b'An unverified statement', b'before [MASKED] after',
                       b'Entirely omitted private artifact', b'Second retained candidate',
                       b'private suffix', b'[MASKED]', b'start_byte', b'end_byte_exclusive'):
        assert prohibited not in raw
    assert value['compact_packet_is_external_distribution_permission'] is False


@pytest.fixture
def retained_query_for_compact(retained_table_package, tmp_path):
    root, package_pin, _, _ = retained_table_package
    verification = verifier.preview(root, package_pin, confirmed=True)
    spec = bound_spec(package_pin, verification)
    spec_path, spec_pin = save(tmp_path/'compact-query-specification.json', spec)
    args = (root, package_pin, verification[verifier.PIN], spec_path, spec_pin)
    value = query.preview(*args, confirmed=True)
    path = tmp_path/'retained-full-query-for-compact.json'
    query.retain(*args, target=path, expected=value[query.PIN], confirmed=True)
    return args, path, value[query.PIN], value


def test_compact_full_replay_and_output_custody(retained_query_for_compact, tmp_path):
    args, path, query_pin, full = retained_query_for_compact
    bound = (args, path, query_pin, ['global-source', 'source-002'], [1, 3], compact.MAX_BYTES)
    with pytest.raises(ValueError):
        compact.preview(*bound)
    value = compact.preview(*bound, confirmed=True)
    assert value == project(full, ['global-source', 'source-002'], [1, 3])
    target = tmp_path/'exact-private-compact-query.json'
    with pytest.raises(ValueError):
        compact.retain(*bound, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert compact.retain(*bound, target=target, expected=value[compact.PIN], confirmed=True) == value
    assert compact.retain(*bound, target=target, expected=value[compact.PIN],
                          confirmed=True, verify=True) == value
    assert str(tmp_path).encode() not in target.read_bytes()
    for conflict in (path, args[3], args[0]/'nested-compact.json'):
        with pytest.raises(ValueError):
            compact.retain(*bound, target=conflict, expected=value[compact.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        compact.retain(*bound, target=target, expected=value[compact.PIN],
                        confirmed=True, verify=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        compact.preview(*bound, confirmed=True)


def test_cli_compact_packet_round_trip(retained_query_for_compact, tmp_path, capsys):
    args, path, query_pin, full = retained_query_for_compact
    root, package_pin, verification_pin, spec_path, spec_pin = args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact'
    argv = ['--retained-selection-membership-tables', str(root),
            '--selection-membership-tables-sha256', package_pin,
            '--verification-sha256', verification_pin,
            '--query-specification', str(spec_path), '--query-specification-sha256', spec_pin,
            '--retained-query-result', str(path), '--query-sha256', query_pin,
            '--population-id', 'global-source', '--query-ordinal', '1',
            '--max-compact-packet-bytes', str(compact.MAX_BYTES),
            '--confirm-local-membership-table-verification', '--confirm-local-membership-query',
            '--confirm-local-compact-query']
    assert cli.main([route, 'preview', *argv]) == 0
    expected = capsys.readouterr().out.strip()
    target = tmp_path/'cli-compact.json'
    args = ['--output', str(target), '--expected-sha256', expected]
    assert cli.main([route, 'export', *argv, *args]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert cli.main([route, 'verify', *argv, *args, '--show-private-json']) == 0
    value = json.loads(capsys.readouterr().out)
    assert value == project(full, ['global-source'], [1])
    assert value[compact.PIN] == expected
