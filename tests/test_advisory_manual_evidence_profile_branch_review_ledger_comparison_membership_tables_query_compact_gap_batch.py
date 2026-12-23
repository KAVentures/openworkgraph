"""Bounded explicit batch fulfillment and exact updated coverage custody."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_operator as batch
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_fulfillment_operator as fulfillment
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator as gap
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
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
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage import bound, make
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests import requests
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_fulfillment import original_packets, retained_fulfillment


def original_plan(full, mode='counts', ids=None, ordinals=None, per=1, maximum=compact.MAX_BYTES):
    prior = original_packets(full)
    compared = coverage.project(prior)
    plan = requests(compared, ids or ['global-source', 'global-candidate', 'source-001'],
                    ordinals or [1, 2, 3, 4], mode, per=per, maximum=maximum)
    return prior, compared, plan


def run_batch(full, prior, plan, selected, maximum=batch.MAX_BYTES):
    return batch.project(plan, plan[gap.PIN], full, full[query.PIN],
                         prior, selected, maximum)


def unpack(files):
    return {name: json.loads(raw) for name, raw in files.items()}


def missing(plan):
    return {(row['population_id'], tuple(scope)) for row in plan['targets']
            for scope in row['missing_requested_query_scopes']}


@pytest.mark.parametrize('selected', [[1], [1, 2], [2, 4, 6], [1, 2, 3, 4, 5, 6]])
def test_batch_generates_only_selected_original_requests(full_query, selected):
    prior, compared, plan = original_plan(full_query)
    files, result = run_batch(full_query, prior, plan, selected)
    parsed = unpack(files)
    assert parsed[batch.RECEIPT] == result
    assert result['format'] == batch.FORMAT
    assert result['previous_packet_count'] == 2
    assert result['new_packet_count'] == len(selected)
    assert result['updated_packet_count'] == 2+len(selected)
    assert result['remaining_packet_capacity'] == 6-len(selected)
    assert result['selected_original_request_ordinals'] == selected
    assert result['unselected_original_request_ordinals'] == [
        n for n in range(1, plan['request_count']+1) if n not in selected]
    new = []
    cells = set()
    for ordinal, row in zip(selected, result['new_packets']):
        request = plan['requests'][ordinal-1]
        name = batch._packet_name(ordinal)
        expected = compact.project(full_query, full_query[query.PIN],
                                   request['population_ids'], request['query_ordinals'],
                                   request['maximum_compact_packet_bytes'])
        assert parsed[name] == expected
        assert row['name'] == name
        assert row['original_request_ordinal'] == ordinal
        assert row['compact_packet_sha256'] == expected[compact.PIN]
        assert row['compact_packet_bytes_sha256'] == sha256(files[name]).hexdigest()
        assert row['byte_count'] == len(files[name])
        new.append(bound(expected))
        cells.update((identity, tuple(request['query_ordinals'])) for identity in request['population_ids'])
    assert set(files) == {batch.RECEIPT, batch.COVERAGE, batch.REMAINING,
                          *(batch._packet_name(n) for n in selected)}
    assert parsed[batch.COVERAGE] == coverage.project([*prior, *new])
    assert missing(parsed[batch.REMAINING]) == missing(plan)-cells
    assert result['fulfilled_target_measurement_scope_count'] == len(cells)
    assert result['remaining_target_missing_measurement_scope_count'] == len(missing(plan)-cells)
    assert result['updated_compact_packet_sha256s'] == [expected for _, expected in [*prior, *new]]
    assert result['updated_compact_coverage_sha256'] == parsed[batch.COVERAGE][coverage.PIN]
    assert result['remaining_gap_requests_sha256'] == parsed[batch.REMAINING][gap.PIN]
    assert result['prior_packets_reproduced_from_original_full_query']
    assert all(result[field] is False for field in batch.FALSE_FIELDS)
    assert files == run_batch(full_query, prior, plan, selected)[0]
    for entry in result['files']:
        assert entry['bytes_sha256'] == sha256(files[entry['name']]).hexdigest()
        assert entry['byte_count'] == len(files[entry['name']])


@pytest.mark.parametrize('mode,ids,ordinals', [
    ('counts', ['global-candidate', 'source-001'], [1, 4]),
    ('pairs', ['global-source', 'global-candidate'], [1, 2, 3]),
    ('joint', ['global-source', 'global-candidate'], [1, 2, 3]),
])
def test_complete_target_can_be_fulfilled_without_inventing_other_requests(full_query, mode, ids, ordinals):
    prior, compared, plan = original_plan(full_query, mode, ids, ordinals, per=2)
    selected = list(range(1, plan['request_count']+1))
    assert 1 <= len(selected) <= batch.MAX_NEW_PACKETS
    files, result = run_batch(full_query, prior, plan, selected)
    assert result['remaining_request_count'] == 0
    assert result['remaining_target_missing_measurement_scope_count'] == 0
    remaining = json.loads(files[batch.REMAINING])
    assert remaining['request_count'] == 0
    assert remaining['requests'] == []
    assert remaining['target_populations_fully_available'] == len(ids)
    assert remaining['target_mode'] == mode
    assert remaining['target_query_ordinals'] == ordinals


def test_repeated_marginals_in_pair_requests_count_as_unique_measurement_cells(full_query):
    prior, compared, plan = original_plan(full_query, 'pairs',
        ['global-source', 'global-candidate'], [1, 2, 3, 4], per=1)
    selected = list(range(1, min(6, plan['request_count'])+1))
    files, result = run_batch(full_query, prior, plan, selected)
    after = json.loads(files[batch.COVERAGE])
    delta = result['coverage_measurement_delta']
    for family in ('population', 'query_measurement', 'pair_measurement'):
        a, b = compared['coverage_counts'], after['coverage_counts']
        key = 'supplied_'+family+'_count'
        assert delta[family]['newly_supplied_count'] == b[key]-a[key]
        assert delta[family]['previously_supplied_count'] + delta[family]['newly_supplied_count'] == b[key]
    assert result['remaining_target_missing_measurement_scope_count'] == (
        plan['target_missing_measurement_scope_count'] - result['fulfilled_target_measurement_scope_count'])
    assert delta['joint_batches_for_currently_supplied_queries']['target_scope_may_expand']


@pytest.mark.parametrize('selected', [[], [0], [True], [999], [2, 1], [1, 1], list(range(1, 8))])
def test_invalid_or_overcapacity_batch_selection_refused(full_query, selected):
    prior, _, plan = original_plan(full_query)
    with pytest.raises(ValueError):
        run_batch(full_query, prior, plan, selected)


def test_packet_cap_never_automatically_drops_previous_packets(full_query):
    prior = make(full_query, [
        (['global-source'], [1]),
        (['global-source'], [2]),
        (['global-source'], [3]),
        (['source-001'], [1]),
        (['source-001'], [2]),
        (['source-002'], [1]),
        (['global-candidate'], [2]),
    ])
    compared = coverage.project(prior)
    plan = requests(compared, ['global-source', 'source-003'], [4], 'counts', per=1)
    assert plan['request_count'] == 2
    with pytest.raises(ValueError, match='remaining packet capacity'):
        run_batch(full_query, prior, plan, [1, 2])
    _, result = run_batch(full_query, prior, plan, [1])
    assert result['updated_packet_count'] == 8
    assert result['remaining_packet_capacity'] == 0
    assert result['remaining_request_count'] == 1
    assert result['previous_compact_packet_sha256s'] == [expected for _, expected in prior]


def test_package_budget_exact_boundary_and_independent_packet_budget(full_query):
    prior, _, plan = original_plan(full_query)
    files, result = run_batch(full_query, prior, plan, [1, 2])
    # Receipt contains the explicit budget itself. Use a comfortably
    # smaller maximum to test refusal, rather than assuming byte length
    # remains unchanged when that numeric field changes.
    with pytest.raises(ValueError):
        run_batch(full_query, prior, plan, [1, 2], 1)
    with pytest.raises(ValueError):
        run_batch(full_query, prior, plan, [1, 2], batch.MAX_BYTES+1)
    _, _, tiny = original_plan(full_query, maximum=1)
    with pytest.raises(ValueError, match='explicit byte budget'):
        run_batch(full_query, prior, tiny, [1])


def test_batch_replays_original_plan_once(full_query, monkeypatch):
    prior, _, plan = original_plan(full_query)
    count = 0
    original = fulfillment._validate_replay

    def track(*args):
        nonlocal count
        count += 1
        return original(*args)

    monkeypatch.setattr(fulfillment, '_validate_replay', track)
    run_batch(full_query, prior, plan, [1, 2, 3])
    assert count == 1


@pytest.fixture
def retained_batch(retained_query_for_compact, tmp_path):
    query_args, full_path, full_pin, full = retained_query_for_compact
    prior, compared, plan = original_plan(full)
    bindings = []
    for i, (packet, expected) in enumerate(prior, 1):
        path = tmp_path/('batch-input-packet-%d.json' % i)
        path.write_bytes(compact.canonical(packet))
        path.chmod(0o600)
        bindings.append((path, expected))
    coverage_path = tmp_path/'batch-input-coverage.json'
    coverage.retain(bindings, target=coverage_path, expected=compared[coverage.PIN], confirmed=True)
    gap_args = (bindings, coverage_path, compared[coverage.PIN], plan['target_population_ids'],
                plan['target_query_ordinals'], plan['target_mode'],
                plan['max_populations_per_request'], plan['maximum_request_count'],
                plan['maximum_compact_packet_bytes'])
    plan_path = tmp_path/'batch-input-gap.json'
    gap.retain(*gap_args, target=plan_path, expected=plan[gap.PIN], confirmed=True)
    args = (gap_args, plan_path, plan[gap.PIN], query_args, full_path, full_pin,
            [1, 2], batch.MAX_BYTES)
    return args, full, prior, plan


def test_retained_batch_reproduces_every_file_and_remaining_roster(retained_batch, tmp_path):
    args, full, prior, plan = retained_batch
    with pytest.raises(ValueError):
        batch.preview(*args)
    result = batch.preview(*args, confirmed=True)
    target = tmp_path/'fulfilled-batch'
    with pytest.raises(ValueError):
        batch.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert batch.retain(*args, target=target, expected=result[batch.PIN], confirmed=True) == result
    assert batch.retain(*args, target=target, expected=result[batch.PIN],
                        confirmed=True, verify_existing=True) == result
    files, expected = run_batch(full, prior, plan, args[-2])
    assert result == expected
    assert {path.name for path in target.iterdir()} == set(files)
    for name, raw in files.items():
        assert (target/name).read_bytes() == raw
        assert str(tmp_path).encode() not in raw
    bindings = [*args[0][0], *[(target/entry['name'], entry['compact_packet_sha256'])
                              for entry in result['new_packets']]]
    compared = coverage.preview(bindings, confirmed=True)
    assert compared[coverage.PIN] == result['updated_compact_coverage_sha256']
    remaining = gap.preview(bindings, target/batch.COVERAGE, compared[coverage.PIN],
                            plan['target_population_ids'], plan['target_query_ordinals'],
                            plan['target_mode'], plan['max_populations_per_request'],
                            plan['maximum_request_count'], plan['maximum_compact_packet_bytes'],
                            confirmed=True)
    assert remaining[gap.PIN] == result['remaining_gap_requests_sha256']
    assert remaining == json.loads((target/batch.REMAINING).read_bytes())


@pytest.mark.parametrize('filename', [batch.RECEIPT, batch.COVERAGE, batch.REMAINING,
                                      'private-fulfilled-request-001.json'])
def test_exact_batch_verification_refuses_each_changed_output(retained_batch, tmp_path, filename):
    args, _, _, _ = retained_batch
    result = batch.preview(*args, confirmed=True)
    target = tmp_path/'tampered-batch'
    batch.retain(*args, target=target, expected=result[batch.PIN], confirmed=True)
    (target/filename).write_bytes(b'changed')
    with pytest.raises(ValueError):
        batch.retain(*args, target=target, expected=result[batch.PIN],
                     confirmed=True, verify_existing=True)


def test_extra_file_and_overlapping_root_refused(retained_batch, tmp_path):
    args, _, _, _ = retained_batch
    result = batch.preview(*args, confirmed=True)
    target = tmp_path/'extra-batch'
    batch.retain(*args, target=target, expected=result[batch.PIN], confirmed=True)
    (target/'unexpected.json').write_bytes(b'{}')
    with pytest.raises(ValueError):
        batch.retain(*args, target=target, expected=result[batch.PIN],
                     confirmed=True, verify_existing=True)
    with pytest.raises(ValueError):
        batch.retain(*args, target=args[3][0], expected=result[batch.PIN],
                     confirmed=True, verify_existing=True)


def test_cli_batch_preview_and_exact_retention(retained_batch, tmp_path, capsys):
    args, _, _, _ = retained_batch
    gap_args, plan_path, plan_pin, query_args, full_path, full_pin, selected, maximum = args
    bindings, coverage_path, coverage_pin, ids, ordinals, mode, per, limit, packet_max = gap_args
    root, package_pin, verification_pin, spec_path, spec_pin = query_args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-batch'
    argv = ['--retained-compact-coverage', str(coverage_path), '--compact-coverage-sha256', coverage_pin,
            '--target-mode', mode, '--max-populations-per-request', str(per),
            '--max-request-count', str(limit), '--max-compact-packet-bytes', str(packet_max),
            '--retained-gap-requests', str(plan_path), '--gap-requests-sha256', plan_pin,
            '--max-gap-batch-package-bytes', str(maximum),
            '--retained-selection-membership-tables', str(root),
            '--selection-membership-tables-sha256', package_pin, '--verification-sha256', verification_pin,
            '--query-specification', str(spec_path), '--query-specification-sha256', spec_pin,
            '--retained-query-result', str(full_path), '--query-sha256', full_pin,
            '--confirm-local-compact-gap-requests', '--confirm-local-membership-table-verification',
            '--confirm-local-membership-query', '--confirm-local-gap-batch-fulfillment']
    for path, expected in bindings:
        argv.extend(('--packet', str(path), expected))
    for identity in ids:
        argv.extend(('--target-population-id', identity))
    for n in ordinals:
        argv.extend(('--target-query-ordinal', str(n)))
    for n in selected:
        argv.extend(('--request-ordinal', str(n)))
    assert cli.main([route, 'preview', *argv]) == 0
    expected = capsys.readouterr().out.strip()
    target = tmp_path/'cli-batch'
    output = ['--output', str(target), '--expected-sha256', expected]
    assert cli.main([route, 'export', *argv, *output]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert cli.main([route, 'verify', *argv, *output, '--show-private-json']) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt[batch.PIN] == expected
    assert receipt['selected_original_request_ordinals'] == selected
