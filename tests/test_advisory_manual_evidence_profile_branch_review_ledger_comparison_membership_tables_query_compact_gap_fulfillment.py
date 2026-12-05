"""Fulfill explicitly selected gap requests through original query replay."""
from collections import Counter
from copy import deepcopy
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_fulfillment_operator as fulfillment
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator as gap
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator as verify
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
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
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests import requests


def original_packets(full):
    return make(full, [
        (['global-source', 'source-002'], [1, 2]),
        (['global-source', 'global-candidate'], [2, 3]),
    ])


@pytest.mark.parametrize('mode,ids,ordinals,number', [
    ('counts', ['global-source'], [4], 1),
    ('counts', ['global-candidate', 'source-001'], [1, 4], 2),
    ('pairs', ['global-source', 'global-candidate'], [1, 2, 3], 2),
    ('joint', ['global-source'], [1, 2, 3], 1),
    ('joint', ['global-source', 'global-candidate'], [1, 2, 3, 4], 1),
])
def test_exact_gap_request_fulfills_only_chosen_projection(full_query, mode, ids, ordinals, number):
    prior = original_packets(full_query)
    compared = coverage.project(prior)
    plan = requests(compared, ids, ordinals, mode)
    value = fulfillment.project(plan, plan[gap.PIN], full_query, full_query[query.PIN], prior, number)
    request = plan['requests'][number-1]
    expected = project(full_query, request['population_ids'], request['query_ordinals'])
    assert value == expected
    assert value['selected_population_ids'] == request['population_ids']
    assert value['selected_query_ordinals'] == request['query_ordinals']
    assert value['maximum_packet_bytes'] == request['maximum_compact_packet_bytes']
    assert value[compact.PIN] not in {expected for _, expected in prior}
    assert all(value[field] is False for field in compact.FALSE_FIELDS)
    updated = coverage.project([*prior, bound(value)])
    after = requests(updated, ids, ordinals, mode)
    before_cells = {(row['population_id'], tuple(scope)) for row in plan['targets']
                    for scope in row['missing_requested_query_scopes']}
    after_cells = {(row['population_id'], tuple(scope)) for row in after['targets']
                   for scope in row['missing_requested_query_scopes']}
    fulfilled_cells = {(identity, tuple(request['query_ordinals'])) for identity in request['population_ids']}
    assert fulfilled_cells <= before_cells
    assert after_cells == before_cells - fulfilled_cells
    assert after['target_missing_measurement_scope_count'] == (
        plan['target_missing_measurement_scope_count'] - len(fulfilled_cells))


def test_complete_target_cannot_fabricate_request(full_query):
    prior = original_packets(full_query)
    compared = coverage.project(prior)
    plan = requests(compared, ['global-source'], [1, 2], 'joint')
    assert plan['request_count'] == 0
    with pytest.raises(ValueError):
        fulfillment.project(plan, plan[gap.PIN], full_query, full_query[query.PIN], prior, 1)


def test_wrong_original_query_and_request_ordinal_refused(full_query):
    prior = original_packets(full_query)
    compared = coverage.project(prior)
    plan = requests(compared, ['global-source'], [1, 2, 3], 'joint')
    for ordinal in (0, 2, True):
        with pytest.raises(ValueError):
            fulfillment.project(plan, plan[gap.PIN], full_query, full_query[query.PIN], prior, ordinal)
    with pytest.raises(ValueError):
        fulfillment.project(plan, '0'*64, full_query, full_query[query.PIN], prior, 1)
    with pytest.raises(ValueError):
        fulfillment.project(plan, plan[gap.PIN], full_query, '0'*64, prior, 1)
    with pytest.raises(ValueError):
        fulfillment.project(plan, plan[gap.PIN], full_query, full_query[query.PIN], prior[:1], 1)


def test_individually_consistent_but_false_prior_packet_cannot_be_fulfilled(full_query):
    # There is no parent or shared row to catch this fabricated packet
    # through downstream consistency checks alone. The exact full query
    # must reproduce each previously supplied compact packet.
    first = project(full_query, ['global-source'], [1])
    second = project(full_query, ['global-candidate'], [2])
    changed = deepcopy(first)
    row = changed['populations'][0]
    rebuild(row, [1], Counter({(1,): row['retained_distinct_byte_count']+1}), 1)
    altered = seal(changed)
    verify.project(*altered)
    prior = [altered, bound(second)]
    compared = coverage.project(prior)
    plan = requests(compared, ['global-source'], [1, 2, 3], 'joint')
    with pytest.raises(ValueError, match='does not reproduce from original full query'):
        fulfillment.project(plan, plan[gap.PIN], full_query, full_query[query.PIN], prior, 1)


def test_resealed_plan_cannot_change_exact_original_request_scope(full_query):
    prior = original_packets(full_query)
    compared = coverage.project(prior)
    plan = requests(compared, ['global-source'], [1, 2, 3], 'joint')
    changed = deepcopy(plan)
    changed['requests'][0]['population_ids'] = ['global-candidate']
    changed.pop(gap.PIN)
    changed[gap.PIN] = gap.digest(changed)
    with pytest.raises(ValueError, match='gap request plan differs'):
        fulfillment.project(changed, changed[gap.PIN], full_query, full_query[query.PIN], prior, 1)


def test_packet_byte_budget_refused_without_scope_adjustment(full_query):
    prior = original_packets(full_query)
    compared = coverage.project(prior)
    plan = requests(compared, ['global-source'], [1, 2, 3], 'joint', maximum=1)
    with pytest.raises(ValueError, match='explicit byte budget'):
        fulfillment.project(plan, plan[gap.PIN], full_query, full_query[query.PIN], prior, 1)


@pytest.fixture
def retained_fulfillment(retained_query_for_compact, tmp_path):
    query_args, full_path, full_pin, full = retained_query_for_compact
    prior = original_packets(full)
    bindings = []
    for i, (packet, expected) in enumerate(prior, 1):
        path = tmp_path/('fulfillment-original-packet-%d.json' % i)
        path.write_bytes(compact.canonical(packet))
        path.chmod(0o600)
        bindings.append((path, expected))
    compared = coverage.preview(bindings, confirmed=True)
    coverage_path = tmp_path/'fulfillment-original-coverage.json'
    coverage.retain(bindings, target=coverage_path, expected=compared[coverage.PIN], confirmed=True)
    gap_args = (bindings, coverage_path, compared[coverage.PIN],
                ['global-source'], [1, 2, 3], 'joint', 1, 8, compact.MAX_BYTES)
    plan = gap.preview(*gap_args, confirmed=True)
    plan_path = tmp_path/'fulfillment-original-plan.json'
    gap.retain(*gap_args, target=plan_path, expected=plan[gap.PIN], confirmed=True)
    return (gap_args, plan_path, plan[gap.PIN], query_args, full_path, full_pin, 1), full, prior


def test_retained_fulfillment_exact_replay_and_output_custody(retained_fulfillment, tmp_path):
    args, full, prior = retained_fulfillment
    with pytest.raises(ValueError):
        fulfillment.preview(*args)
    result = fulfillment.preview(*args, confirmed=True)
    assert result == project(full, ['global-source'], [1, 2, 3])
    target = tmp_path/'fulfilled-private-compact-packet.json'
    with pytest.raises(ValueError):
        fulfillment.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert fulfillment.retain(*args, target=target, expected=result[compact.PIN], confirmed=True) == result
    assert fulfillment.retain(*args, target=target, expected=result[compact.PIN], confirmed=True,
                              verify_existing=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    gap_args, plan_path, plan_pin, query_args, full_path, full_pin, ordinal = args
    for conflict in (plan_path, full_path, gap_args[1], gap_args[0][0][0],
                     query_args[3], query_args[0]/'nested-compact.json'):
        with pytest.raises(ValueError):
            fulfillment.retain(*args, target=conflict, expected=result[compact.PIN], confirmed=True)
    updated = coverage.preview([*gap_args[0], (target, result[compact.PIN])], confirmed=True)
    remaining = requests(updated, ['global-source'], [1, 2, 3], 'joint')
    assert remaining['request_count'] == 0
    assert remaining['target_populations_fully_available'] == 1
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        fulfillment.retain(*args, target=target, expected=result[compact.PIN], confirmed=True,
                          verify_existing=True)


@pytest.mark.parametrize('which', ['plan', 'coverage', 'full', 'prior'])
def test_fulfillment_refuses_changed_independently_retained_inputs(retained_fulfillment, which):
    args, full, prior = retained_fulfillment
    gap_args, plan_path, _, _, full_path, _, _ = args
    path = {'plan': plan_path, 'coverage': gap_args[1], 'full': full_path,
            'prior': gap_args[0][0][0]}[which]
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        fulfillment.preview(*args, confirmed=True)


def test_cli_fulfillment_returns_existing_compact_packet_format(retained_fulfillment, capsys):
    args, full, prior = retained_fulfillment
    gap_args, plan_path, plan_pin, query_args, full_path, full_pin, ordinal = args
    bindings, coverage_path, coverage_pin, ids, ordinals, mode, per, limit, maximum = gap_args
    root, package_pin, verification_pin, spec_path, spec_pin = query_args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-fulfillment'
    argv = ['--retained-compact-coverage', str(coverage_path), '--compact-coverage-sha256', coverage_pin,
            '--target-mode', mode, '--max-populations-per-request', str(per),
            '--max-request-count', str(limit), '--max-compact-packet-bytes', str(maximum),
            '--retained-gap-requests', str(plan_path), '--gap-requests-sha256', plan_pin,
            '--request-ordinal', str(ordinal), '--retained-selection-membership-tables', str(root),
            '--selection-membership-tables-sha256', package_pin, '--verification-sha256', verification_pin,
            '--query-specification', str(spec_path), '--query-specification-sha256', spec_pin,
            '--retained-query-result', str(full_path), '--query-sha256', full_pin,
            '--confirm-local-compact-gap-requests', '--confirm-local-membership-table-verification',
            '--confirm-local-membership-query', '--confirm-local-gap-request-fulfillment']
    for path, expected in bindings:
        argv.extend(('--packet', str(path), expected))
    for identity in ids:
        argv.extend(('--target-population-id', identity))
    for n in ordinals:
        argv.extend(('--target-query-ordinal', str(n)))
    assert cli.main([route, 'preview', *argv, '--show-private-json']) == 0
    value = json.loads(capsys.readouterr().out)
    assert value == project(full, ['global-source'], [1, 2, 3])
    assert value['format'] == compact.FORMAT


def test_retained_coverage_reread_detects_change_after_original_replay(retained_fulfillment):
    args, full, prior = retained_fulfillment
    gap_args, plan_path, plan_pin, query_args, full_path, full_pin, ordinal = args
    plan, loaded_full, loaded_prior, recheck = fulfillment._load(
        gap_args, plan_path, plan_pin, query_args, full_path, full_pin, confirmed=True)
    assert loaded_full == full
    assert loaded_prior == prior
    assert plan[gap.PIN] == plan_pin
    recheck()
    # Mutate after original gap and full-query replay, immediately before
    # final custody check. Neither the old independent digest nor a new
    # internally consistent digest for changed content permits this change.
    coverage_path = gap_args[1]
    original = coverage_path.read_bytes()
    changed = json.loads(original)
    changed['unexpected_private_field'] = 'changed'
    changed.pop(coverage.PIN)
    changed[coverage.PIN] = coverage.digest(changed)
    coverage_path.write_bytes(coverage.canonical(changed))
    with pytest.raises(ValueError):
        recheck()
    coverage_path.write_bytes(original)
    recheck()


def test_retained_coverage_reread_passes_explicit_verifier_budget(retained_fulfillment, monkeypatch):
    args, _, _ = retained_fulfillment
    gap_args, plan_path, plan_pin, query_args, full_path, full_pin, ordinal = args
    _, _, _, recheck = fulfillment._load(
        gap_args, plan_path, plan_pin, query_args, full_path, full_pin, confirmed=True)
    original = fulfillment.verifier._check
    calls = []

    def spy(value, expected, key, format_name, maximum):
        calls.append((expected, key, format_name, maximum))
        return original(value, expected, key, format_name, maximum)

    monkeypatch.setattr(fulfillment.verifier, '_check', spy)
    recheck()
    assert calls == [(gap_args[2], coverage.PIN, coverage.FORMAT, coverage.MAX_BYTES)]
