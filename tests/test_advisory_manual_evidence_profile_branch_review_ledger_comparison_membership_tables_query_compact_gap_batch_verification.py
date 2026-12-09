"""Independent retained gap batch verification without original-query access."""
from copy import deepcopy
from hashlib import sha256
import json
import os

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_verification_operator as verify_batch
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_operator as batch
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
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch import (
    original_plan, run_batch, retained_batch,
)


@pytest.fixture
def package_inputs(full_query):
    prior, compared, plan = original_plan(full_query)
    files, receipt = run_batch(full_query, prior, plan, [1, 2])
    return files, receipt, prior


@pytest.mark.parametrize('selected', [[1], [1, 2], [2, 4, 6], [1, 2, 3, 4, 5, 6]])
def test_standalone_exact_batch_verification_reconciles_every_observation(full_query, selected):
    prior, compared, plan = original_plan(full_query)
    files, receipt = run_batch(full_query, prior, plan, selected)
    result = verify_batch.verify_files(files, receipt[batch.PIN], prior)
    assert result['format'] == verify_batch.FORMAT
    assert result['branch_analysis_review_selection_membership_tables_query_compact_gap_batch_sha256'] == receipt[batch.PIN]
    assert result['batch_receipt_bytes_sha256'] == sha256(files[batch.RECEIPT]).hexdigest()
    assert result['previous_compact_coverage_sha256'] == compared[coverage.PIN]
    assert result['updated_compact_coverage_sha256'] == receipt['updated_compact_coverage_sha256']
    assert result['remaining_gap_requests_sha256'] == receipt['remaining_gap_requests_sha256']
    assert result['package_file_count'] == len(files)
    assert result['package_byte_count'] == sum(map(len, files.values()))
    assert result['selected_original_request_ordinals'] == selected
    assert result['previous_packet_count'] == 2
    assert result['updated_packet_count'] == 2+len(selected)
    assert result['coverage_measurement_delta'] == receipt['coverage_measurement_delta']
    assert result['original_gap_plan_reproduced_from_prior_compact_packet_scopes']
    assert result['updated_coverage_and_remaining_gap_roster_reproduced']
    assert result['original_full_query_replay_assertion_present_in_retained_receipt']
    assert result['original_full_query_replay_assertion_not_independently_reproduced']
    assert all(result[field] is False for field in verify_batch.FALSE_FIELDS)
    assert result == verify_batch.verify_files(files, receipt[batch.PIN], prior)
    for row in result['files']:
        assert row['byte_count'] == len(files[row['name']])
        assert row['bytes_sha256'] == sha256(files[row['name']]).hexdigest()


def reseal(files, receipt):
    changed = deepcopy(receipt)
    changed['files'] = verify_batch.handoffop._manifest({
        name: raw for name, raw in files.items() if name != batch.RECEIPT})
    changed.pop(batch.PIN)
    changed[batch.PIN] = batch.digest(changed)
    files[batch.RECEIPT] = batch.canonical(changed)
    return files, changed[batch.PIN]


def test_wrong_digest_missing_or_extra_files_and_prior_order_refused(package_inputs):
    files, receipt, prior = package_inputs
    expected = receipt[batch.PIN]
    with pytest.raises(ValueError):
        verify_batch.verify_files(files, '0'*64, prior)
    with pytest.raises(ValueError):
        verify_batch.verify_files(files, expected, prior[::-1])
    with pytest.raises(ValueError):
        verify_batch.verify_files(files, expected, prior[:1])
    with pytest.raises(ValueError):
        verify_batch.verify_files(dict(files, extra=b'private'), expected, prior)
    changed = dict(files)
    changed.pop(batch.REMAINING)
    with pytest.raises(ValueError):
        verify_batch.verify_files(changed, expected, prior)


@pytest.mark.parametrize('name', [batch.COVERAGE, batch.REMAINING, batch.RECEIPT,
                                 'private-fulfilled-request-001.json'])
def test_exact_manifest_refuses_changed_individual_file(package_inputs, name):
    files, receipt, prior = package_inputs
    changed = dict(files)
    changed[name] = b'{}'
    with pytest.raises(ValueError):
        verify_batch.verify_files(changed, receipt[batch.PIN], prior)


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(extra='private'),
    lambda v: v.update(format='different'),
    lambda v: v.update(atomic_multi_file_write_guaranteed=True),
    lambda v: v.update(prior_packets_reproduced_from_original_full_query=False),
    lambda v: v.update(maximum_package_bytes=1),
    lambda v: v.update(original_request_count=True),
    lambda v: v.update(selected_original_request_ordinals=[2, 1]),
    lambda v: v.update(selected_original_request_ordinals=[1, 1]),
    lambda v: v.update(selected_original_request_ordinals=[1, 3]),
    lambda v: v.update(previous_packet_count=3),
    lambda v: v.update(previous_compact_coverage_sha256='0'*64),
    lambda v: v.update(remaining_target_missing_measurement_scope_count=999),
    lambda v: v.update(updated_packet_count=999),
    lambda v: v.update(target_mode='joint'),
    lambda v: v['new_packets'][0].update(name='../other.json'),
    lambda v: v['new_packets'][0].update(byte_count=1),
    lambda v: v['coverage_measurement_delta']['population'].update(newly_supplied_count=99),
])
def test_resealed_malformed_or_nonreproducing_receipts_refused(package_inputs, mutate):
    files, receipt, prior = package_inputs
    changed = dict(files)
    receipt = deepcopy(receipt)
    mutate(receipt)
    changed, expected = reseal(changed, receipt)
    with pytest.raises(ValueError):
        verify_batch.verify_files(changed, expected, prior)


def test_resealed_changed_remaining_plan_cannot_redefine_original_target(package_inputs):
    files, receipt, prior = package_inputs
    changed = dict(files)
    receipt = deepcopy(receipt)
    remaining = json.loads(changed[batch.REMAINING])
    remaining['target_mode'] = 'joint'
    remaining.pop(gap.PIN)
    remaining[gap.PIN] = gap.digest(remaining)
    receipt['remaining_gap_requests_sha256'] = remaining[gap.PIN]
    changed[batch.REMAINING] = gap.canonical(remaining)
    changed, expected = reseal(changed, receipt)
    with pytest.raises(ValueError):
        verify_batch.verify_files(changed, expected, prior)


def test_resealed_changed_updated_coverage_must_reproduce_from_packets(package_inputs):
    files, receipt, prior = package_inputs
    changed = dict(files)
    receipt = deepcopy(receipt)
    updated = json.loads(changed[batch.COVERAGE])
    updated['coverage_counts']['supplied_population_count'] += 1
    updated.pop(coverage.PIN)
    updated[coverage.PIN] = coverage.digest(updated)
    receipt['updated_compact_coverage_sha256'] = updated[coverage.PIN]
    changed[batch.COVERAGE] = coverage.canonical(updated)
    changed, expected = reseal(changed, receipt)
    with pytest.raises(ValueError):
        verify_batch.verify_files(changed, expected, prior)


@pytest.fixture
def downstream_batch(package_inputs, tmp_path):
    files, receipt, prior = package_inputs
    root = tmp_path/'standalone-retained-batch'
    root.mkdir(mode=0o700)
    for name, raw in files.items():
        path = root/name
        path.write_bytes(raw)
        path.chmod(0o600)
    bindings = []
    for i, (packet, expected) in enumerate(prior, 1):
        path = tmp_path/('standalone-prior-%d.json' % i)
        path.write_bytes(compact.canonical(packet))
        path.chmod(0o600)
        bindings.append((path, expected))
    return root, receipt[batch.PIN], bindings, files, prior


def test_standalone_preview_needs_no_original_full_query_paths(downstream_batch, tmp_path):
    root, expected, bindings, files, prior = downstream_batch
    with pytest.raises(ValueError):
        verify_batch.preview(root, expected, bindings)
    result = verify_batch.preview(root, expected, bindings, confirmed=True)
    assert result == verify_batch.verify_files(files, expected, prior)
    assert result['original_full_query_opened'] is False
    assert result['original_full_query_independently_replayed'] is False
    assert str(tmp_path).encode() not in verify_batch.canonical(result)
    target = tmp_path/'standalone-batch-verification.json'
    with pytest.raises(ValueError):
        verify_batch.retain(root, expected, bindings, target=target,
                            verification_pin='0'*64, confirmed=True)
    assert not target.exists()
    assert verify_batch.retain(root, expected, bindings, target=target,
                               verification_pin=result[verify_batch.PIN], confirmed=True) == result
    assert verify_batch.retain(root, expected, bindings, target=target,
                               verification_pin=result[verify_batch.PIN], confirmed=True,
                               verify_existing=True) == result
    for conflict in (root/'nested.json', bindings[0][0], bindings[1][0]):
        with pytest.raises(ValueError):
            verify_batch.retain(root, expected, bindings, target=conflict,
                                verification_pin=result[verify_batch.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        verify_batch.retain(root, expected, bindings, target=target,
                            verification_pin=result[verify_batch.PIN], confirmed=True,
                            verify_existing=True)


def test_extra_file_symlink_and_changed_prior_are_refused(downstream_batch, tmp_path):
    root, expected, bindings, files, _ = downstream_batch
    extra = root/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        verify_batch.preview(root, expected, bindings, confirmed=True)
    extra.unlink()
    name = batch.COVERAGE
    outside = tmp_path/'outside-coverage.json'
    outside.write_bytes(files[name])
    outside.chmod(0o600)
    (root/name).unlink()
    (root/name).symlink_to(outside)
    with pytest.raises(ValueError):
        verify_batch.preview(root, expected, bindings, confirmed=True)
    (root/name).unlink()
    (root/name).write_bytes(files[name])
    (root/name).chmod(0o600)
    bindings[0][0].write_bytes(b'changed')
    with pytest.raises(ValueError):
        verify_batch.preview(root, expected, bindings, confirmed=True)


@pytest.mark.skipif(os.name != 'posix', reason='POSIX private file permissions')
def test_private_file_permissions_required(downstream_batch):
    root, expected, bindings, _, _ = downstream_batch
    (root/batch.COVERAGE).chmod(0o644)
    with pytest.raises(ValueError):
        verify_batch.preview(root, expected, bindings, confirmed=True)


def test_cli_standalone_verification_without_original_query(downstream_batch, capsys):
    root, expected, bindings, files, prior = downstream_batch
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-batch-verify'
    argv = ['--retained-gap-batch', str(root), '--gap-batch-sha256', expected,
            '--confirm-local-gap-batch-verification']
    for path, digest in bindings:
        argv.extend(('--packet', str(path), digest))
    assert cli.main([route, 'preview', *argv]) == 0
    pin_value = capsys.readouterr().out.strip()
    assert cli.main([route, 'preview', *argv, '--show-private-json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result[verify_batch.PIN] == pin_value
    assert result == verify_batch.verify_files(files, expected, prior)


# Successive batch custody: the next stage consumes the exact remaining roster.
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_verification_operator as chain


def advance(full, prior, plan, selected):
    files, receipt = run_batch(full, prior, plan, selected)
    new = [
        (json.loads(files[row['name']]), row['compact_packet_sha256'])
        for row in receipt['new_packets']
    ]
    return (files, receipt[batch.PIN]), [*prior, *new], json.loads(files[batch.REMAINING])


@pytest.fixture
def successive_batches(full_query):
    prior, _, plan = original_plan(full_query)
    first, after_first, remaining = advance(full_query, prior, plan, [1])
    second, after_second, final = advance(full_query, after_first, remaining, [1, 2])
    return prior, plan, [first, second], after_second, final


def test_chain_reconciles_exact_target_and_cumulative_packet_lineage(successive_batches):
    prior, plan, stages, final_packets, final = successive_batches
    report = chain.project(stages, prior, chain.MAX_INPUT_BYTES)
    assert report['stage_count'] == 2
    assert report['initial_gap_requests_sha256'] == plan[gap.PIN]
    assert report['final_gap_requests_sha256'] == final[gap.PIN]
    assert report['final_coverage_sha256'] == coverage.project(final_packets)[coverage.PIN]
    assert report['initial_packet_count'] == 2
    assert report['new_packet_count'] == 3
    assert report['final_packet_count'] == 5
    assert report['remaining_packet_capacity'] == coverage.MAX_PACKETS-5
    assert report['final_packet_sha256s'] == [pin for _, pin in final_packets]
    assert report['initial_target_missing_scope_count'] == plan['target_missing_measurement_scope_count']
    assert report['remaining_target_missing_scope_count'] == final['target_missing_measurement_scope_count']
    assert report['newly_fulfilled_target_scope_count'] == 3
    assert report['initial_target_missing_scope_count'] == (
        report['newly_fulfilled_target_scope_count'] + report['remaining_target_missing_scope_count'])
    first, second = report['stages']
    assert first['output_gap_requests_sha256'] == second['input_gap_requests_sha256']
    assert first['output_coverage_sha256'] == second['input_coverage_sha256']
    assert first['selected_stage_request_ordinals'] == [1]
    assert second['selected_stage_request_ordinals'] == [1, 2]
    cells = [(row['population_id'], tuple(row['query_ordinals']))
             for stage in report['stages'] for row in stage['fulfilled_scopes']]
    assert len(cells) == len(set(cells)) == 3
    assert set(cells) | batch._missing_cells(final) == batch._missing_cells(plan)
    assert not (set(cells) & batch._missing_cells(final))
    assert all(report[field] is False for field in chain.FALSE_FIELDS)
    assert report['original_full_query_replay_assertions_not_independently_reproduced']
    assert report == chain.project(stages, prior, chain.MAX_INPUT_BYTES)


@pytest.mark.parametrize('chunks', [[1, 1], [1, 2, 1], [2, 1, 2], [1, 1, 1, 1, 1, 1]])
def test_chain_stage_partition_conserves_scope_and_packet_capacity(full_query, chunks):
    prior, _, plan = original_plan(full_query)
    packets = prior
    stages = []
    remaining = plan
    for count in chunks:
        stage, packets, remaining = advance(
            full_query, packets, remaining, list(range(1, count+1)))
        stages.append(stage)
    report = chain.project(stages, prior, chain.MAX_INPUT_BYTES)
    assert report['new_packet_count'] == sum(chunks)
    assert report['newly_fulfilled_target_scope_count'] == sum(chunks)
    assert report['remaining_packet_capacity'] == coverage.MAX_PACKETS-len(packets)
    assert report['explicit_target_fully_supplied'] == (
        remaining['target_missing_measurement_scope_count'] == 0)
    assert report['packet_capacity_exhausted_with_target_gaps'] == (
        len(packets) == coverage.MAX_PACKETS
        and remaining['target_missing_measurement_scope_count'] > 0)


def test_independently_valid_second_stage_with_changed_roster_is_not_continuation(full_query):
    prior, _, plan = original_plan(full_query)
    first, after_first, remaining = advance(full_query, prior, plan, [1])
    current = coverage.project(after_first)
    # Change an explicit control without changing the existing packets.
    alternative = gap.project(
        current, current[coverage.PIN], remaining['target_population_ids'],
        remaining['target_query_ordinals'], remaining['target_mode'],
        remaining['max_populations_per_request']+1,
        remaining['maximum_request_count'], remaining['maximum_compact_packet_bytes'])
    assert alternative[gap.PIN] != remaining[gap.PIN]
    second, _, _ = advance(full_query, after_first, alternative, [1])
    # This package is valid independently, but it does not continue the
    # specific original scope and budget contract.
    assert verify_batch.verify_files(second[0], second[1], after_first)
    with pytest.raises(ValueError, match='preceding remaining gap roster'):
        chain.project([first, second], prior, chain.MAX_INPUT_BYTES)


def test_chain_rejects_reordering_repetition_missing_prefix_and_wrong_pin(successive_batches):
    prior, _, stages, _, _ = successive_batches
    first, second = stages
    for changed in ([], [second], [second, first], [first, first],
                    [first, (second[0], '0'*64)]):
        with pytest.raises(ValueError):
            chain.project(changed, prior, chain.MAX_INPUT_BYTES)
    with pytest.raises(ValueError):
        chain.project(stages, prior[::-1], chain.MAX_INPUT_BYTES)


def test_aggregate_budget_exact_boundary_and_invalid_controls(successive_batches):
    prior, _, stages, _, _ = successive_batches
    size = sum(len(compact.canonical(packet)) for packet, _ in prior)
    size += sum(len(raw) for files, _ in stages for raw in files.values())
    result = chain.project(stages, prior, size)
    assert result['aggregate_input_byte_count'] == size
    assert result['maximum_input_bytes'] == size
    for maximum in (size-1, 0, True, chain.MAX_INPUT_BYTES+1):
        with pytest.raises(ValueError):
            chain.project(stages, prior, maximum)


@pytest.mark.parametrize('filename', [batch.COVERAGE, batch.REMAINING, batch.RECEIPT,
                                      'private-fulfilled-request-001.json'])
def test_chain_rejects_tampered_later_package(successive_batches, filename):
    prior, _, stages, _, _ = successive_batches
    first, second = stages
    altered = dict(second[0])
    altered[filename] = b'{}'
    with pytest.raises(ValueError):
        chain.project([first, (altered, second[1])], prior, chain.MAX_INPUT_BYTES)


@pytest.fixture
def chain_paths(successive_batches, tmp_path):
    prior, _, stages, _, _ = successive_batches
    stage_bindings = []
    for i, (files, expected) in enumerate(stages):
        root = tmp_path/('stage-%d' % i)
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            path = root/name
            path.write_bytes(raw)
            path.chmod(0o600)
        stage_bindings.append((root, expected))
    prior_bindings = []
    for i, (packet, expected) in enumerate(prior):
        path = tmp_path/('initial-packet-%d.json' % i)
        path.write_bytes(compact.canonical(packet))
        path.chmod(0o600)
        prior_bindings.append((path, expected))
    return stage_bindings, prior_bindings, stages, prior


def test_chain_file_preview_export_verify_and_path_separation(chain_paths, tmp_path):
    roots, bindings, stages, prior = chain_paths
    args = (roots, bindings, chain.MAX_INPUT_BYTES)
    with pytest.raises(ValueError):
        chain.preview(*args)
    result = chain.preview(*args, confirmed=True)
    assert result == chain.project(stages, prior, chain.MAX_INPUT_BYTES)
    assert str(tmp_path).encode() not in chain.canonical(result)
    target = tmp_path/'chain-receipt.json'
    with pytest.raises(ValueError):
        chain.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert chain.retain(*args, target=target, expected=result[chain.PIN], confirmed=True) == result
    assert chain.retain(*args, target=target, expected=result[chain.PIN],
                        confirmed=True, verify_existing=True) == result
    for conflict in (roots[0][0]/'receipt.json', roots[1][0], bindings[0][0]):
        with pytest.raises(ValueError):
            chain.retain(*args, target=conflict, expected=result[chain.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        chain.retain(*args, target=target, expected=result[chain.PIN],
                     confirmed=True, verify_existing=True)


def test_chain_files_refuse_unknown_paths_and_changed_later_stage(chain_paths, tmp_path):
    roots, bindings, _, _ = chain_paths
    args = (roots, bindings, chain.MAX_INPUT_BYTES)
    root = roots[1][0]
    extra = root/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        chain.preview(*args, confirmed=True)
    extra.unlink()
    retained = root/batch.REMAINING
    saved = retained.read_bytes()
    outside = tmp_path/'outside.json'
    outside.write_bytes(saved)
    outside.chmod(0o600)
    retained.unlink()
    retained.symlink_to(outside)
    with pytest.raises(ValueError):
        chain.preview(*args, confirmed=True)
    retained.unlink()
    retained.write_bytes(saved)
    retained.chmod(0o600)
    bindings[0][0].write_bytes(b'changed')
    with pytest.raises(ValueError):
        chain.preview(*args, confirmed=True)


@pytest.mark.skipif(os.name != 'posix', reason='POSIX private file permissions')
def test_chain_refuses_nonprivate_later_stage_file(chain_paths):
    roots, bindings, _, _ = chain_paths
    (roots[1][0]/batch.COVERAGE).chmod(0o644)
    with pytest.raises(ValueError):
        chain.preview(roots, bindings, chain.MAX_INPUT_BYTES, confirmed=True)


def test_chain_cli_preview_exact_pin_and_private_json(chain_paths, capsys):
    roots, bindings, stages, prior = chain_paths
    argv = ['preview', '--max-chain-input-bytes', str(chain.MAX_INPUT_BYTES),
            '--confirm-local-gap-chain-verification']
    for path, digest in roots:
        argv.extend(('--batch', str(path), digest))
    for path, digest in bindings:
        argv.extend(('--packet', str(path), digest))
    assert chain.main(argv) == 0
    pin_value = capsys.readouterr().out.strip()
    assert chain.main([*argv, '--show-private-json']) == 0
    value = json.loads(capsys.readouterr().out)
    assert value[chain.PIN] == pin_value
    assert value == chain.project(stages, prior, chain.MAX_INPUT_BYTES)


# Compare independently verified alternatives without merging their packets.
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_comparison_operator as chain_comparison


@pytest.fixture
def alternative_chains(full_query):
    prior, _, plan = original_plan(full_query)
    first, after_first, remaining = advance(full_query, prior, plan, [1])
    second_a, _, _ = advance(full_query, after_first, remaining, [1])
    second_b, _, _ = advance(full_query, after_first, remaining, [2])
    independent, _, _ = advance(full_query, prior, plan, [2])
    return prior, plan, [[first, second_a], [first, second_b], [independent]]


def test_comparison_exact_membership_and_common_prefix(alternative_chains):
    prior, plan, branches = alternative_chains
    result = chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)
    assert result['branch_count'] == 3
    assert result['pair_count'] == 3
    assert result['initial_gap_requests_sha256'] == plan[gap.PIN]
    assert result['initial_missing_scope_count'] == plan['target_missing_measurement_scope_count']
    assert result['common_stage_prefix_count'] == 0
    assert result['distinct_stage_count'] == 4
    assert result['stage_membership_count'] == 5
    assert result['initial_packet_sha256s'] == [pin for _, pin in prior]
    independently = [chain.project(stages, prior, chain.MAX_INPUT_BYTES) for stages in branches]
    scope_sets = [
        {(row['population_id'], tuple(row['query_ordinals']))
         for stage in value['stages'] for row in stage['fulfilled_scopes']}
        for value in independently]
    original = batch._missing_cells(plan)
    assert result['fulfilled_in_at_least_one_branch_count'] == len(set.union(*scope_sets))
    assert result['fulfilled_in_no_branch_count'] == len(original-set.union(*scope_sets))
    assert result['fulfilled_in_every_branch_count'] == len(set.intersection(*scope_sets))
    assert sum(row['count'] for row in result['scope_membership_counts']) == len(original)
    rows = {(row['population_id'], tuple(row['query_ordinals'])):
            row['fulfilled_in_branch_ordinals'] for row in result['scope_memberships']}
    assert set(rows) == original
    for identity in original:
        assert rows[identity] == [i for i, scopes in enumerate(scope_sets, 1) if identity in scopes]
    first = result['pairs'][0]
    assert first['left_branch_ordinal'] == 1
    assert first['right_branch_ordinal'] == 2
    assert first['common_stage_prefix_sha256s'] == [branches[0][0][1]]
    assert first['common_stage_prefix_count'] == 1
    assert first['exact_shared_stage_identity_count'] == 1
    assert first['fulfilled_scope_partition']['shared_count'] == 1
    assert first['fulfilled_scope_partition']['left_only_count'] == 1
    assert first['fulfilled_scope_partition']['right_only_count'] == 1
    assert not first['same_fulfilled_scope_set']
    assert all(result[field] is False for field in chain_comparison.FALSE_FIELDS)
    assert result == chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)


def test_comparison_prefix_branch_is_not_implicit_completion(alternative_chains):
    prior, _, branches = alternative_chains
    first = branches[0]
    result = chain_comparison.project([first[:1], first], prior, chain_comparison.MAX_INPUT_BYTES)
    pair = result['pairs'][0]
    assert result['common_stage_prefix_sha256s'] == [first[0][1]]
    assert pair['left_is_exact_stage_prefix_of_right']
    assert not pair['right_is_exact_stage_prefix_of_left']
    assert pair['fulfilled_scope_partition']['left_only_count'] == 0
    assert pair['fulfilled_scope_partition']['right_only_count'] == 1
    assert pair['remaining_scope_partition']['left_only_count'] == 1
    assert pair['remaining_scope_partition']['right_only_count'] == 0
    assert result['branches'][0]['remaining_target_missing_scope_count'] > 0
    assert not result['branches'][0]['explicit_target_fully_supplied']


def test_equal_scope_and_packet_set_does_not_imply_equal_stage_lineage(full_query):
    prior, _, plan = original_plan(full_query)
    combined, _, _ = advance(full_query, prior, plan, [1, 2])
    first, after_first, remaining = advance(full_query, prior, plan, [1])
    second, _, _ = advance(full_query, after_first, remaining, [1])
    result = chain_comparison.project([[combined], [first, second]], prior,
                                      chain_comparison.MAX_INPUT_BYTES)
    pair = result['pairs'][0]
    assert pair['common_stage_prefix_count'] == 0
    assert pair['exact_shared_stage_identity_count'] == 0
    assert pair['same_fulfilled_scope_set']
    assert pair['same_final_packet_identity_set']
    assert pair['same_final_ordered_packet_population']
    assert pair['same_final_coverage_digest']
    assert pair['same_final_remaining_roster_digest']
    assert result['distinct_stage_count'] == 3
    assert result['distinct_new_packet_identity_count'] == 2
    assert result['new_packet_identity_membership_count'] == 4
    assert result['new_packet_identity_membership_counts'] == [
        {'branch_ordinals': [1, 2], 'count': 2}]


def test_equal_packet_counts_are_not_equal_packet_or_scope_sets(alternative_chains):
    prior, _, branches = alternative_chains
    result = chain_comparison.project(branches[:2], prior, chain_comparison.MAX_INPUT_BYTES)
    pair = result['pairs'][0]
    assert result['branches'][0]['new_packet_count'] == result['branches'][1]['new_packet_count']
    assert result['branches'][0]['newly_fulfilled_target_scope_count'] == (
        result['branches'][1]['newly_fulfilled_target_scope_count'])
    assert not pair['same_fulfilled_scope_set']
    assert not pair['same_final_packet_identity_set']
    assert not pair['same_final_ordered_packet_population']
    assert pair['new_packet_identity_partition']['shared_count'] == 1


def test_comparison_refuses_valid_but_differently_scoped_alternative(full_query):
    prior, current, plan = original_plan(full_query)
    first, _, _ = advance(full_query, prior, plan, [1])
    alternative = gap.project(
        current, current[coverage.PIN], plan['target_population_ids'],
        plan['target_query_ordinals'], plan['target_mode'],
        plan['max_populations_per_request']+1,
        plan['maximum_request_count'], plan['maximum_compact_packet_bytes'])
    second, _, _ = advance(full_query, prior, alternative, [1])
    assert chain.project([first], prior, chain.MAX_INPUT_BYTES)
    assert chain.project([second], prior, chain.MAX_INPUT_BYTES)
    with pytest.raises(ValueError, match='exact original gap target'):
        chain_comparison.project([[first], [second]], prior, chain_comparison.MAX_INPUT_BYTES)


def test_comparison_refuses_duplicate_branches_and_conflicting_shared_pin(alternative_chains):
    prior, _, branches = alternative_chains
    with pytest.raises(ValueError, match='Duplicate exact stage sequence'):
        chain_comparison.project([branches[0], branches[0]], prior, chain_comparison.MAX_INPUT_BYTES)
    first = branches[1][0]
    tampered = dict(first[0])
    tampered[batch.REMAINING] = b'{}'
    changed = [(tampered, first[1]), branches[1][1]]
    with pytest.raises(ValueError, match='identical file bytes'):
        chain_comparison.project([branches[0], changed], prior, chain_comparison.MAX_INPUT_BYTES)
    with pytest.raises(ValueError):
        chain_comparison.project(branches, prior[::-1], chain_comparison.MAX_INPUT_BYTES)
    with pytest.raises(ValueError):
        chain_comparison.project([branches[0]], prior, chain_comparison.MAX_INPUT_BYTES)
    with pytest.raises(ValueError):
        chain_comparison.project([*branches, [], [], [], []], prior, chain_comparison.MAX_INPUT_BYTES)


def test_distinct_and_logical_byte_accounting_exact_budget(alternative_chains):
    prior, _, branches = alternative_chains
    original = sum(len(compact.canonical(packet)) for packet, _ in prior)
    distinct = {pin: files for stages in branches for files, pin in stages}
    physical = original+sum(len(raw) for files in distinct.values() for raw in files.values())
    logical = len(branches)*original+sum(
        len(raw) for stages in branches for files, _ in stages for raw in files.values())
    result = chain_comparison.project(branches, prior, physical)
    assert result['initial_packet_bytes'] == original
    assert result['distinct_input_byte_count'] == physical
    assert result['logical_branch_input_byte_count'] == logical
    assert result['repeated_input_byte_membership_count'] == logical-physical
    assert result['maximum_distinct_input_bytes'] == physical
    assert sum(row['package_byte_count'] for row in result['stages']) == physical-original
    for maximum in (physical-1, 0, True, chain_comparison.MAX_INPUT_BYTES+1):
        with pytest.raises(ValueError):
            chain_comparison.project(branches, prior, maximum)


def test_population_membership_partitions_and_pair_denominators(alternative_chains):
    prior, plan, branches = alternative_chains
    result = chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)
    assert sum(row['initial_missing_scope_count'] for row in result['population_rows']) == (
        result['initial_missing_scope_count'])
    assert sum(row['fulfilled_in_no_branch_count'] for row in result['population_rows']) == (
        result['fulfilled_in_no_branch_count'])
    for row in result['population_rows']:
        assert row['initial_missing_scope_count'] == sum(
            group['count'] for group in row['branch_membership_counts'])
    for pair in result['pairs']:
        left = pair['fulfilled_scope_partition']
        right = pair['remaining_scope_partition']
        for partition in (left, right, pair['new_packet_identity_partition']):
            assert partition['left_count'] == partition['left_only_count']+partition['shared_count']
            assert partition['right_count'] == partition['right_only_count']+partition['shared_count']
            assert partition['union_count'] == (
                partition['left_only_count']+partition['right_only_count']+partition['shared_count'])
        assert left['union_count']+right['shared_count'] == len(batch._missing_cells(plan))


@pytest.fixture
def comparison_paths(alternative_chains, tmp_path):
    prior, _, branches = alternative_chains
    roots = {}
    bindings = []
    for stages in branches:
        branch_bindings = []
        for files, expected in stages:
            if expected not in roots:
                root = tmp_path/('comparison-stage-%d' % len(roots))
                root.mkdir(mode=0o700)
                for name, raw in files.items():
                    path = root/name
                    path.write_bytes(raw)
                    path.chmod(0o600)
                roots[expected] = root
            branch_bindings.append((roots[expected], expected))
        bindings.append(branch_bindings)
    packets = []
    for index, (packet, expected) in enumerate(prior):
        path = tmp_path/('comparison-initial-%d.json' % index)
        path.write_bytes(compact.canonical(packet))
        path.chmod(0o600)
        packets.append((path, expected))
    return bindings, packets, branches, prior


def test_comparison_private_paths_export_and_reverify(comparison_paths, tmp_path):
    branches, packets, original_branches, original_packets = comparison_paths
    args = (branches, packets, chain_comparison.MAX_INPUT_BYTES)
    with pytest.raises(ValueError):
        chain_comparison.preview(*args)
    result = chain_comparison.preview(*args, confirmed=True)
    assert result == chain_comparison.project(
        original_branches, original_packets, chain_comparison.MAX_INPUT_BYTES)
    assert str(tmp_path).encode() not in chain_comparison.canonical(result)
    target = tmp_path/'comparison-receipt.json'
    with pytest.raises(ValueError):
        chain_comparison.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert chain_comparison.retain(*args, target=target, expected=result[chain_comparison.PIN],
                                   confirmed=True) == result
    assert chain_comparison.retain(*args, target=target, expected=result[chain_comparison.PIN],
                                   confirmed=True, verify_existing=True) == result
    for conflict in (branches[0][0][0]/'receipt.json', branches[1][1][0], packets[0][0]):
        with pytest.raises(ValueError):
            chain_comparison.retain(*args, target=conflict,
                                    expected=result[chain_comparison.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        chain_comparison.retain(*args, target=target, expected=result[chain_comparison.PIN],
                                confirmed=True, verify_existing=True)


def test_same_stage_pin_cannot_be_bound_to_different_directories(comparison_paths, tmp_path):
    branches, packets, original_branches, _ = comparison_paths
    copied = tmp_path/'copied-stage'
    copied.mkdir(mode=0o700)
    for name, raw in original_branches[0][0][0].items():
        target = copied/name
        target.write_bytes(raw)
        target.chmod(0o600)
    changed = [list(branch) for branch in branches]
    changed[1][0] = (copied, branches[1][0][1])
    with pytest.raises(ValueError, match='same explicit directory'):
        chain_comparison.preview(changed, packets, chain_comparison.MAX_INPUT_BYTES, confirmed=True)


def test_comparison_custody_refuses_extra_files_and_changed_packet(comparison_paths):
    branches, packets, _, _ = comparison_paths
    args = (branches, packets, chain_comparison.MAX_INPUT_BYTES)
    extra = branches[1][1][0]/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        chain_comparison.preview(*args, confirmed=True)
    extra.unlink()
    packets[0][0].write_bytes(b'changed')
    with pytest.raises(ValueError):
        chain_comparison.preview(*args, confirmed=True)


@pytest.mark.parametrize('bad', [
    [('2', 'p', 'h')],
    [('1', 'p', 'h'), ('3', 'p', 'h')],
    [('1', 'p', 'h'), ('2', 'p', 'h'), ('1', 'p', 'h')],
    [('01', 'p', 'h')], [('0', 'p', 'h')], [('7', 'p', 'h')],
])
def test_comparison_cli_rejects_noncanonical_branch_order(bad):
    with pytest.raises(ValueError):
        chain_comparison._cli_branches(bad)


def test_comparison_cli_preview_pin_and_private_json(comparison_paths, capsys):
    branches, packets, original_branches, original_packets = comparison_paths
    argv = ['preview', '--max-comparison-input-bytes', str(chain_comparison.MAX_INPUT_BYTES),
            '--confirm-local-gap-chain-comparison']
    for index, stages in enumerate(branches, 1):
        for path, digest in stages:
            argv.extend(('--branch-batch', str(index), str(path), digest))
    for path, digest in packets:
        argv.extend(('--packet', str(path), digest))
    assert chain_comparison.main(argv) == 0
    pin_value = capsys.readouterr().out.strip()
    assert chain_comparison.main([*argv, '--show-private-json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result[chain_comparison.PIN] == pin_value
    assert result == chain_comparison.project(
        original_branches, original_packets, chain_comparison.MAX_INPUT_BYTES)


def test_comparison_same_packet_set_different_final_order(full_query):
    prior, _, plan = original_plan(full_query)
    first, after_first, rest_first = advance(full_query, prior, plan, [1])
    first_then_second, _, _ = advance(full_query, after_first, rest_first, [1])
    second, after_second, rest_second = advance(full_query, prior, plan, [2])
    second_then_first, _, _ = advance(full_query, after_second, rest_second, [1])
    result = chain_comparison.project(
        [[first, first_then_second], [second, second_then_first]],
        prior, chain_comparison.MAX_INPUT_BYTES)
    pair = result['pairs'][0]
    assert pair['same_fulfilled_scope_set']
    assert pair['same_final_packet_identity_set']
    assert not pair['same_final_ordered_packet_population']
    assert pair['new_packet_identity_partition']['shared_count'] == 2
    assert pair['exact_shared_stage_identity_count'] == 0


@pytest.mark.parametrize('mode,ordinals,scope_length', [
    ('counts', [1, 2, 3, 4], 1),
    ('pairs', [1, 2, 3], 2),
    ('joint', [1, 2, 3, 4], 4),
])
def test_comparison_collective_scope_completion_is_not_single_branch_completion(
        full_query, mode, ordinals, scope_length):
    prior, _, plan = original_plan(
        full_query, mode=mode, ids=['global-source', 'global-candidate'],
        ordinals=ordinals, per=1)
    count = plan['request_count']
    assert 2 <= count <= chain_comparison.MAX_BRANCHES
    alternatives = [[advance(full_query, prior, plan, [n])[0]]
                    for n in range(1, count+1)]
    report = chain_comparison.project(alternatives, prior, chain_comparison.MAX_INPUT_BYTES)
    assert report['fulfilled_in_no_branch_count'] == 0
    assert report['fulfilled_in_every_branch_count'] == 0
    assert report['fulfilled_in_some_but_not_all_branches_count'] == len(batch._missing_cells(plan))
    assert all(not row['explicit_target_fully_supplied'] for row in report['branches'])
    assert all(len(row['query_ordinals']) == scope_length for row in report['scope_memberships'])
    assert all(len(row['fulfilled_in_branch_ordinals']) == 1 for row in report['scope_memberships'])
    assert report['unobserved_joint_measurement_inferred_across_branches'] is False
    assert report['branches_merged_or_executed'] is False


def test_membership_helper_exhaustive_small_partitions():
    universe = {'a', 'b', 'c'}
    subsets = [{item for index, item in enumerate(sorted(universe)) if mask & (1 << index)}
               for mask in range(8)]
    for left in subsets:
        for middle in subsets:
            for right in subsets:
                populations = [left, middle, right]
                groups = chain_comparison._membership(populations, universe)
                expected = {}
                for item in universe:
                    key = tuple(i for i, group in enumerate(populations, 1) if item in group)
                    expected.setdefault(key, set()).add(item)
                assert groups == expected
                partition = chain_comparison._partition(left, right)
                assert partition['shared_count'] == len(left & right)
                assert partition['union_count'] == len(left | right)
    assert chain_comparison._membership([set(), set()], set()) == {}
    with pytest.raises(ValueError):
        chain_comparison._membership([{'unknown'}], universe)


def test_comparison_dispatcher_integration(comparison_paths, capsys):
    branches, packets, _, _ = comparison_paths
    argv = ['manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-compare',
            'preview', '--max-comparison-input-bytes', str(chain_comparison.MAX_INPUT_BYTES),
            '--confirm-local-gap-chain-comparison']
    for index, stages in enumerate(branches, 1):
        for path, digest in stages:
            argv.extend(('--branch-batch', str(index), str(path), digest))
    for path, digest in packets:
        argv.extend(('--packet', str(path), digest))
    assert cli.main(argv) == 0
    assert capsys.readouterr().out.strip() == chain_comparison.preview(
        branches, packets, chain_comparison.MAX_INPUT_BYTES, confirmed=True)[chain_comparison.PIN]


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_comparison_report_operator as static_report


def test_static_comparison_package_exact_html_digest_and_safe_content(alternative_chains):
    prior, _, branches = alternative_chains
    comparison = chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)
    files, receipt = static_report.project(
        comparison, comparison[chain_comparison.PIN], static_report.MAX_PACKAGE_BYTES)
    assert set(files) == {static_report.HTML, static_report.RECEIPT}
    from hashlib import sha256
    assert receipt['html_bytes_sha256'] == sha256(files[static_report.HTML]).hexdigest()
    assert json.loads(files[static_report.RECEIPT]) == receipt
    text = files[static_report.HTML].decode('utf-8')
    assert "script-src 'none'" in text
    assert "connect-src 'none'" in text
    for forbidden in ('<script', '<iframe', '<form', '<input', 'src=', 'href='):
        assert forbidden not in text
    assert 'Collective coverage is descriptive' in text
    assert 'Exact missing-scope membership' in text
    assert 'Pairwise exact set partitions' in text
    assert 'Global' not in text or 'Original' in text
    assert receipt['private_metadata_visible_on_open']
    assert not receipt['browser_side_verification_performed']
    assert not receipt['input_branch_replay_performed_by_renderer']
    assert not receipt['external_distribution_authorized']
    assert not receipt['execution_authorized']
    assert files == static_report.project(
        comparison, comparison[chain_comparison.PIN], static_report.MAX_PACKAGE_BYTES)[0]


def test_static_table_escapes_all_values_and_refuses_wrong_row_width():
    from html.parser import HTMLParser
    class Tags(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags = []
        def handle_starttag(self, tag, attrs):
            self.tags.append(tag)
    text = static_report._table('<script>alert(1)</script>', ('<img src=x>',),
                                [('<script>alert("x")</script>',)])
    parser = Tags()
    parser.feed(text)
    assert 'script' not in parser.tags
    assert 'img' not in parser.tags
    assert '&lt;script&gt;' in text
    assert '&quot;x&quot;' in text
    with pytest.raises(ValueError):
        static_report._table('x', ('a', 'b'), [('one',)])
    assert 'No observations' in static_report._table('x', ('a',), [])


def test_static_report_refuses_changed_receipt_and_too_small_budget(alternative_chains):
    prior, _, branches = alternative_chains
    comparison = chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)
    expected = comparison[chain_comparison.PIN]
    changed = dict(comparison, pair_count=99)
    with pytest.raises(ValueError):
        static_report.project(changed, expected, static_report.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        static_report.project(comparison, '0'*64, static_report.MAX_PACKAGE_BYTES)
    for budget in (1, 0, True, static_report.MAX_PACKAGE_BYTES+1):
        with pytest.raises(ValueError):
            static_report.project(comparison, expected, budget)


@pytest.fixture
def static_report_inputs(comparison_paths, tmp_path):
    branches, packets, _, _ = comparison_paths
    comparison = chain_comparison.preview(
        branches, packets, chain_comparison.MAX_INPUT_BYTES, confirmed=True)
    retained = tmp_path/'retained-comparison.json'
    retained.write_bytes(chain_comparison.canonical(comparison))
    retained.chmod(0o600)
    return (branches, packets, chain_comparison.MAX_INPUT_BYTES, retained,
            comparison[chain_comparison.PIN], static_report.MAX_PACKAGE_BYTES)


def test_static_report_replays_and_protects_retained_comparison(static_report_inputs, tmp_path):
    args = static_report_inputs
    with pytest.raises(ValueError):
        static_report.preview(*args)
    result = static_report.preview(*args, confirmed=True)
    root = tmp_path/'report'
    with pytest.raises(ValueError):
        static_report.retain(*args, target=root, expected='0'*64, confirmed=True)
    assert not root.exists()
    assert static_report.retain(*args, target=root, expected=result[static_report.PIN],
                                confirmed=True) == result
    assert static_report.retain(*args, target=root, expected=result[static_report.PIN],
                                confirmed=True, verify_existing=True) == result
    assert set(path.name for path in root.iterdir()) == {static_report.HTML, static_report.RECEIPT}
    assert str(tmp_path).encode() not in (root/static_report.HTML).read_bytes()
    (root/static_report.HTML).write_bytes(b'tampered')
    with pytest.raises(ValueError):
        static_report.retain(*args, target=root, expected=result[static_report.PIN],
                             confirmed=True, verify_existing=True)
    args[3].write_bytes(b'changed')
    with pytest.raises(ValueError):
        static_report.preview(*args, confirmed=True)


def test_static_report_cli_dispatch(static_report_inputs, capsys):
    branches, packets, maximum, retained, expected, report_max = static_report_inputs
    argv = ['manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-report',
            'preview', '--max-comparison-input-bytes', str(maximum),
            '--retained-chain-comparison', str(retained), '--chain-comparison-sha256', expected,
            '--max-report-package-bytes', str(report_max),
            '--confirm-local-gap-chain-comparison-report']
    for index, stages in enumerate(branches, 1):
        for path, digest in stages:
            argv.extend(('--branch-batch', str(index), str(path), digest))
    for path, digest in packets:
        argv.extend(('--packet', str(path), digest))
    assert cli.main(argv) == 0
    assert capsys.readouterr().out.strip() == static_report.preview(
        *static_report_inputs, confirmed=True)[static_report.PIN]


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_operator as chain_selection


def selection_project(branches, prior, ordinal, maximum=chain_selection.MAX_PACKAGE_BYTES):
    comparison = chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)
    selected = comparison['branches'][ordinal-1]
    files, receipt = chain_selection.project(
        branches, prior, comparison[chain_comparison.PIN], chain_comparison.MAX_INPUT_BYTES,
        ordinal, selected['chain_verification_sha256'], maximum)
    return comparison, files, receipt


@pytest.mark.parametrize('ordinal', [1, 2, 3])
def test_explicit_selection_preserves_exact_packet_bytes_and_final_gap_roster(alternative_chains, ordinal):
    prior, plan, branches = alternative_chains
    comparison, files, receipt = selection_project(branches, prior, ordinal)
    selected = comparison['branches'][ordinal-1]
    assert receipt['selected_branch_ordinal'] == ordinal
    assert receipt['comparison_sha256'] == comparison[chain_comparison.PIN]
    assert receipt['selected_chain_verification_sha256'] == selected['chain_verification_sha256']
    assert receipt['selected_final_packet_sha256s'] == selected['final_packet_sha256s']
    assert receipt['initial_gap_requests_sha256'] == plan[gap.PIN]
    expected_bytes = [compact.canonical(packet) for packet, _ in prior]
    stages = branches[ordinal-1]
    for stage_files, stage_pin in stages:
        stage = json.loads(stage_files[batch.RECEIPT])
        for row in stage['new_packets']:
            expected_bytes.append(stage_files[row['name']])
    assert receipt['selected_packet_count'] == len(expected_bytes)
    assert receipt['selected_new_packet_count'] == len(expected_bytes)-len(prior)
    assert set(files) == {
        *(chain_selection._packet_name(i) for i in range(1, len(expected_bytes)+1)),
        chain_selection.COVERAGE, chain_selection.REMAINING, chain_selection.RECEIPT,
    }
    for i, raw in enumerate(expected_bytes, 1):
        name = chain_selection._packet_name(i)
        assert files[name] == raw
        row = receipt['packets'][i-1]
        assert row['name'] == name
        assert row['packet_ordinal'] == i
        assert row['byte_count'] == len(raw)
        assert row['compact_packet_sha256'] == json.loads(raw)[compact.PIN]
        assert row['compact_packet_bytes_sha256'] == chain_selection.digest(json.loads(raw))
        if i <= len(prior):
            assert row['origin'] == 'original'
            assert row['selected_stage_ordinal'] is None
            assert row['selected_stage_request_ordinal'] is None
        else:
            assert row['origin'] == 'selected_stage'
            assert row['selected_stage_ordinal'] >= 1
            assert row['selected_stage_request_ordinal'] >= 1
    assert files[chain_selection.COVERAGE] == stages[-1][0][batch.COVERAGE]
    assert files[chain_selection.REMAINING] == stages[-1][0][batch.REMAINING]
    assert receipt['selected_final_coverage_sha256'] == selected['final_coverage_sha256']
    assert receipt['selected_final_gap_requests_sha256'] == selected['final_gap_requests_sha256']
    assert receipt['selected_remaining_target_missing_scope_count'] == selected['remaining_target_missing_scope_count']
    assert receipt['initial_target_missing_scope_count'] == (
        receipt['selected_fulfilled_target_scope_count'] + receipt['selected_remaining_target_missing_scope_count'])
    assert all(receipt[field] is False for field in chain_selection.FALSE_FIELDS)
    assert receipt['original_full_query_replay_assertions_not_independently_reproduced']
    assert json.loads(files[chain_selection.RECEIPT]) == receipt
    assert selection_project(branches, prior, ordinal)[1:] == (files, receipt)


def test_selection_does_not_combine_collective_branch_coverage(full_query):
    prior, _, plan = original_plan(
        full_query, mode='joint', ids=['global-source', 'global-candidate'],
        ordinals=[1, 2, 3, 4], per=1)
    assert plan['request_count'] == 2
    branches = [[advance(full_query, prior, plan, [n])[0]] for n in (1, 2)]
    comparison, files, receipt = selection_project(branches, prior, 1)
    assert comparison['fulfilled_in_no_branch_count'] == 0
    assert receipt['selected_remaining_target_missing_scope_count'] == 1
    assert not receipt['selected_explicit_target_fully_supplied']
    assert receipt['selected_new_packet_count'] == 1
    assert receipt['unselected_only_new_packet_identity_count'] == 1
    assert receipt['selected_packet_count'] == len(prior)+1
    assert receipt['branches_merged_or_executed'] is False
    assert receipt['selection_is_approval'] is False


def test_selection_refuses_mismatched_independent_pins_and_ordinals(alternative_chains):
    prior, _, branches = alternative_chains
    comparison = chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)
    pin = comparison[chain_comparison.PIN]
    chosen = comparison['branches'][0]['chain_verification_sha256']
    other = comparison['branches'][1]['chain_verification_sha256']
    for ordinal in (0, -1, 4, True, '1'):
        with pytest.raises(ValueError):
            chain_selection.project(branches, prior, pin, chain_comparison.MAX_INPUT_BYTES,
                                    ordinal, chosen, chain_selection.MAX_PACKAGE_BYTES)
    for wrong in ('0'*64, other):
        with pytest.raises(ValueError):
            chain_selection.project(branches, prior, pin, chain_comparison.MAX_INPUT_BYTES,
                                    1, wrong, chain_selection.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        chain_selection.project(branches, prior, '0'*64, chain_comparison.MAX_INPUT_BYTES,
                                1, chosen, chain_selection.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        chain_selection.project(branches[::-1], prior, pin, chain_comparison.MAX_INPUT_BYTES,
                                1, chosen, chain_selection.MAX_PACKAGE_BYTES)


def test_selection_requires_all_compared_branches_even_if_unselected(alternative_chains):
    prior, _, branches = alternative_chains
    comparison = chain_comparison.project(branches, prior, chain_comparison.MAX_INPUT_BYTES)
    changed = [list(stages) for stages in branches]
    files, expected = changed[2][0]
    tampered = dict(files)
    tampered[batch.REMAINING] = b'{}'
    changed[2][0] = (tampered, expected)
    with pytest.raises(ValueError):
        chain_selection.project(
            changed, prior, comparison[chain_comparison.PIN], chain_comparison.MAX_INPUT_BYTES,
            1, comparison['branches'][0]['chain_verification_sha256'],
            chain_selection.MAX_PACKAGE_BYTES)


def test_selection_bounds_refuse_instead_of_truncating(alternative_chains):
    prior, _, branches = alternative_chains
    comparison, files, receipt = selection_project(branches, prior, 1)
    size = sum(map(len, files.values()))
    args = (branches, prior, comparison[chain_comparison.PIN], chain_comparison.MAX_INPUT_BYTES,
            1, receipt['selected_chain_verification_sha256'])
    for maximum in (1, 0, True, chain_selection.MAX_PACKAGE_BYTES+1):
        with pytest.raises(ValueError):
            chain_selection.project(*args, maximum)
    smaller_files, smaller_receipt = chain_selection.project(*args, size)
    assert smaller_receipt['selected_final_packet_sha256s'] == receipt['selected_final_packet_sha256s']
    assert set(smaller_files) == set(files)
    assert sum(map(len, smaller_files.values())) <= size


@pytest.fixture
def selection_inputs(comparison_paths, tmp_path):
    branches, packets, _, _ = comparison_paths
    comparison = chain_comparison.preview(
        branches, packets, chain_comparison.MAX_INPUT_BYTES, confirmed=True)
    retained = tmp_path/'selection-comparison.json'
    retained.write_bytes(chain_comparison.canonical(comparison))
    retained.chmod(0o600)
    return (branches, packets, chain_comparison.MAX_INPUT_BYTES, retained,
            comparison[chain_comparison.PIN], 2,
            comparison['branches'][1]['chain_verification_sha256'],
            chain_selection.MAX_PACKAGE_BYTES)


def test_selection_private_export_verify_and_late_custody(selection_inputs, tmp_path):
    args = selection_inputs
    root = tmp_path/'selected-chain'
    with pytest.raises(ValueError):
        chain_selection.preview(*args)
    expected = chain_selection.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        chain_selection.retain(*args, target=root, expected='0'*64, confirmed=True)
    assert not root.exists()
    assert chain_selection.retain(*args, target=root, expected=expected[chain_selection.PIN],
                                  confirmed=True) == expected
    assert chain_selection.retain(*args, target=root, expected=expected[chain_selection.PIN],
                                  confirmed=True, verify_existing=True) == expected
    assert str(tmp_path).encode() not in (root/chain_selection.RECEIPT).read_bytes()
    for output in (args[0][0][0][0]/'nested', args[3], args[1][0][0]):
        with pytest.raises(ValueError):
            chain_selection.retain(*args, target=output, expected=expected[chain_selection.PIN],
                                   confirmed=True)
    packet = root/chain_selection._packet_name(1)
    saved = packet.read_bytes()
    packet.write_bytes(b'changed')
    with pytest.raises(ValueError):
        chain_selection.retain(*args, target=root, expected=expected[chain_selection.PIN],
                               confirmed=True, verify_existing=True)
    packet.write_bytes(saved)
    extra = root/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        chain_selection.retain(*args, target=root, expected=expected[chain_selection.PIN],
                               confirmed=True, verify_existing=True)
    extra.unlink()
    args[3].write_bytes(b'changed')
    with pytest.raises(ValueError):
        chain_selection.preview(*args, confirmed=True)


def test_selection_detects_unselected_stage_change_during_packaging(selection_inputs, monkeypatch):
    args = selection_inputs
    original = chain_selection._materialize_selected
    root = args[0][2][0][0]

    def change_after_projection(*inner):
        result = original(*inner)
        (root/batch.REMAINING).write_bytes(b'changed')
        return result

    monkeypatch.setattr(chain_selection, '_materialize_selected', change_after_projection)
    with pytest.raises(ValueError):
        chain_selection.preview(*args, confirmed=True)


def test_selection_cli_dispatch(selection_inputs, capsys):
    branches, packets, maximum, retained, expected, ordinal, chain_pin, package_max = selection_inputs
    argv = ['manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select',
            'preview', '--max-comparison-input-bytes', str(maximum),
            '--retained-chain-comparison', str(retained), '--chain-comparison-sha256', expected,
            '--selected-branch-ordinal', str(ordinal), '--selected-chain-verification-sha256', chain_pin,
            '--max-selected-chain-package-bytes', str(package_max),
            '--confirm-local-gap-chain-selection']
    for index, stages in enumerate(branches, 1):
        for path, digest in stages:
            argv.extend(('--branch-batch', str(index), str(path), digest))
    for path, digest in packets:
        argv.extend(('--packet', str(path), digest))
    assert cli.main(argv) == 0
    pin_value = capsys.readouterr().out.strip()
    assert cli.main([*argv, '--show-private-json']) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt[chain_selection.PIN] == pin_value
    assert receipt == chain_selection.preview(*selection_inputs, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_verification_operator as selected_verification


@pytest.mark.parametrize('ordinal', [1, 2, 3])
def test_standalone_selected_verification_reconstructs_stage_scopes(alternative_chains, ordinal):
    prior, plan, branches = alternative_chains
    comparison, files, receipt = selection_project(branches, prior, ordinal)
    result = selected_verification.verify_files(files, receipt[chain_selection.PIN])
    report = chain.project(branches[ordinal-1], prior, chain.MAX_INPUT_BYTES)
    assert result['selected_package_sha256'] == receipt[chain_selection.PIN]
    assert result['selected_final_packet_sha256s'] == receipt['selected_final_packet_sha256s']
    assert result['initial_packet_sha256s'] == receipt['initial_packet_sha256s']
    assert result['initial_gap_requests_sha256'] == plan[gap.PIN]
    assert result['selected_final_gap_requests_sha256'] == report['final_gap_requests_sha256']
    assert result['selected_final_coverage_sha256'] == report['final_coverage_sha256']
    assert result['selected_remaining_target_missing_scope_count'] == report['remaining_target_missing_scope_count']
    assert result['selected_fulfilled_target_scope_count'] == report['newly_fulfilled_target_scope_count']
    assert result['package_byte_count'] == sum(map(len, files.values()))
    assert result['asserted_original_comparison_sha256'] == comparison[chain_comparison.PIN]
    assert result['asserted_selected_chain_verification_sha256'] == report[chain.PIN]
    for stage, original in zip(result['reconstructed_stage_scopes'], report['stages']):
        assert stage['stage_ordinal'] == original['stage_ordinal']
        assert stage['input_gap_requests_sha256'] == original['input_gap_requests_sha256']
        assert stage['output_gap_requests_sha256'] == original['output_gap_requests_sha256']
        assert stage['selected_request_ordinals'] == original['selected_stage_request_ordinals']
        assert stage['previous_packet_count'] == original['previous_packet_count']
        assert stage['updated_packet_count'] == original['updated_packet_count']
        assert stage['fulfilled_scope_count'] == original['newly_fulfilled_scope_count']
        assert stage['remaining_scope_count'] == original['remaining_target_missing_scope_count']
    assert all(result[field] is False for field in selected_verification.FALSE_FIELDS)
    assert result['original_comparison_and_batch_lineage_remain_receipt_assertions']
    assert result == selected_verification.verify_files(files, receipt[chain_selection.PIN])


def _reseal_selected(files, receipt):
    changed = deepcopy(receipt)
    changed['files'] = chain_selection.handoff._manifest({
        name: raw for name, raw in files.items() if name != chain_selection.RECEIPT})
    changed.pop(chain_selection.PIN)
    changed[chain_selection.PIN] = chain_selection.digest(changed)
    files[chain_selection.RECEIPT] = chain_selection.canonical(changed)
    return files, changed[chain_selection.PIN]


@pytest.fixture
def selected_files(alternative_chains):
    prior, _, branches = alternative_chains
    _, files, receipt = selection_project(branches, prior, 1)
    return files, receipt


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(extra='unexpected'),
    lambda v: v.update(format='different'),
    lambda v: v.update(selected_branch_ordinal=True),
    lambda v: v.update(selected_new_packet_count=1),
    lambda v: v.update(selected_stage_count=1),
    lambda v: v.update(selected_remaining_packet_capacity=0),
    lambda v: v.update(selected_remaining_target_missing_scope_count=999),
    lambda v: v.update(selected_explicit_target_fully_supplied=True),
    lambda v: v.update(selected_packet_capacity_exhausted_with_target_gaps=True),
    lambda v: v.update(initial_gap_requests_sha256='0'*64),
    lambda v: v.update(selected_final_coverage_sha256='0'*64),
    lambda v: v.update(selected_final_gap_requests_sha256='0'*64),
    lambda v: v.update(selection_is_approval=True),
    lambda v: v['packets'][0].update(selected_stage_ordinal=1),
    lambda v: v['packets'][0].update(name='../elsewhere.json'),
    lambda v: v['packets'][2].update(selected_stage_request_ordinal=2),
    lambda v: v['packets'][3].update(selected_stage_ordinal=1),
    lambda v: v['target'].update(maximum_compact_packet_bytes=1),
])
def test_standalone_selected_refuses_resealed_wrong_derivable_metadata(selected_files, mutate):
    files, receipt = selected_files
    changed = dict(files)
    receipt = deepcopy(receipt)
    mutate(receipt)
    changed, expected = _reseal_selected(changed, receipt)
    with pytest.raises(ValueError):
        selected_verification.verify_files(changed, expected)


@pytest.mark.parametrize('filename', [
    chain_selection.COVERAGE, chain_selection.REMAINING,
    chain_selection.RECEIPT, 'private-selected-chain-packet-001.json',
])
def test_standalone_selected_refuses_changed_file(selected_files, filename):
    files, receipt = selected_files
    changed = dict(files)
    changed[filename] = b'{}'
    with pytest.raises(ValueError):
        selected_verification.verify_files(changed, receipt[chain_selection.PIN])


def test_standalone_selected_refuses_missing_extra_and_wrong_pin(selected_files):
    files, receipt = selected_files
    with pytest.raises(ValueError):
        selected_verification.verify_files(files, '0'*64)
    with pytest.raises(ValueError):
        selected_verification.verify_files(dict(files, extra=b'private'), receipt[chain_selection.PIN])
    changed = dict(files)
    changed.pop(chain_selection.REMAINING)
    with pytest.raises(ValueError):
        selected_verification.verify_files(changed, receipt[chain_selection.PIN])


def test_standalone_retains_unreproduced_lineage_as_assertions_not_facts(selected_files):
    files, receipt = selected_files
    changed = dict(files)
    receipt = deepcopy(receipt)
    receipt['comparison_sha256'] = 'f'*64
    receipt['selected_chain_verification_sha256'] = 'e'*64
    receipt['selected_stage_sha256s'] = ['d'*64, 'c'*64]
    changed, expected = _reseal_selected(changed, receipt)
    result = selected_verification.verify_files(changed, expected)
    # A separately pinned altered receipt is not a trusted source of
    # actual original comparison or batch identity. These fields are
    # copied explicitly as assertions, never reverified.
    assert result['asserted_original_comparison_sha256'] == 'f'*64
    assert result['asserted_selected_chain_verification_sha256'] == 'e'*64
    assert result['original_comparison_replayed'] is False
    assert result['original_batch_receipt_digests_independently_reproduced'] is False
    assert result['original_chain_verification_digest_independently_reproduced'] is False


@pytest.fixture
def standalone_selected_paths(selected_files, tmp_path):
    files, receipt = selected_files
    root = tmp_path/'standalone-selected'
    root.mkdir(mode=0o700)
    for name, raw in files.items():
        path = root/name
        path.write_bytes(raw)
        path.chmod(0o600)
    return root, receipt[chain_selection.PIN], files


def test_standalone_selected_private_custody_and_cli(standalone_selected_paths, tmp_path, capsys):
    root, expected, files = standalone_selected_paths
    with pytest.raises(ValueError):
        selected_verification.preview(root, expected)
    result = selected_verification.preview(root, expected, confirmed=True)
    assert result == selected_verification.verify_files(files, expected)
    assert str(tmp_path).encode() not in selected_verification.canonical(result)
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select-verify'
    argv = ['--retained-selected-chain', str(root), '--selected-chain-package-sha256', expected,
            '--confirm-local-selected-gap-chain-verification']
    assert cli.main([route, 'preview', *argv]) == 0
    assert capsys.readouterr().out.strip() == result[selected_verification.PIN]
    target = tmp_path/'standalone-selected-verification.json'
    with pytest.raises(ValueError):
        selected_verification.retain(root, expected, target=target, verification_pin='0'*64, confirmed=True)
    assert not target.exists()
    assert selected_verification.retain(
        root, expected, target=target, verification_pin=result[selected_verification.PIN],
        confirmed=True) == result
    assert selected_verification.retain(
        root, expected, target=target, verification_pin=result[selected_verification.PIN],
        confirmed=True, verify_existing=True) == result
    with pytest.raises(ValueError):
        selected_verification.retain(
            root, expected, target=root/'nested.json', verification_pin=result[selected_verification.PIN],
            confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        selected_verification.retain(
            root, expected, target=target, verification_pin=result[selected_verification.PIN],
            confirmed=True, verify_existing=True)


def test_standalone_selected_refuses_extra_symlink_and_nonprivate_files(standalone_selected_paths, tmp_path):
    root, expected, files = standalone_selected_paths
    extra = root/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        selected_verification.preview(root, expected, confirmed=True)
    extra.unlink()
    path = root/chain_selection.COVERAGE
    outside = tmp_path/'outside.json'
    outside.write_bytes(files[chain_selection.COVERAGE])
    outside.chmod(0o600)
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(ValueError):
        selected_verification.preview(root, expected, confirmed=True)
    path.unlink()
    path.write_bytes(files[chain_selection.COVERAGE])
    if os.name == 'posix':
        path.chmod(0o644)
        with pytest.raises(ValueError):
            selected_verification.preview(root, expected, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_operator as continuation
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_verification_operator as continuation_verification


def _continuation_fixture(full):
    prior, _, plan = original_plan(full)
    first, _, _ = advance(full, prior, plan, [1])
    second, _, _ = advance(full, prior, plan, [2])
    _, files, receipt = selection_project([[first], [second]], prior, 1)
    selected_pin = receipt[chain_selection.PIN]
    verified = selected_verification.verify_files(files, selected_pin)
    return files, selected_pin, verified[selected_verification.PIN], receipt


def _continue(full, selected, ordinals):
    files, selected_pin, verified_pin, _ = selected
    return continuation.project(
        files, selected_pin, verified_pin, full, full[continuation.query.PIN], ordinals,
        batch.MAX_BYTES, continuation.MAX_PACKAGE_BYTES)


def test_continuation_exact_existing_batch_and_selected_prefix(full_query):
    selected = _continuation_fixture(full_query)
    files, receipt = _continue(full_query, selected, [1, 2])
    inputs = continuation._selected_inputs(*selected[:3])
    original, _, prior, before, plan = inputs
    exact_files, inner = batch.project(
        plan, plan[gap.PIN], full_query, full_query[continuation.query.PIN], prior,
        [1, 2], batch.MAX_BYTES)
    assert set(files) == set(exact_files) | {continuation.RECEIPT}
    assert all(files[name] == raw for name, raw in exact_files.items())
    assert receipt['selected_prior_packet_sha256s'] == original['selected_final_packet_sha256s']
    assert receipt['updated_packet_sha256s'][:len(prior)] == [pin for _, pin in prior]
    assert receipt['inner_batch_sha256'] == inner[batch.PIN]
    assert receipt['selected_prior_gap_requests_sha256'] == plan[gap.PIN]
    assert receipt['selected_prior_coverage_sha256'] == before[coverage.PIN]
    assert receipt['selected_current_request_ordinals'] == [1, 2]
    assert receipt['initial_target_missing_scope_count'] == (
        receipt['previously_fulfilled_target_scope_count'] +
        receipt['newly_fulfilled_target_scope_count'] +
        receipt['remaining_target_missing_scope_count'])
    assert receipt['newly_fulfilled_target_scope_count'] == 2
    assert receipt['updated_packet_count'] == len(prior)+2
    assert all(receipt[field] is False for field in continuation.FALSE_FIELDS)
    assert json.loads(files[continuation.RECEIPT]) == receipt
    assert _continue(full_query, selected, [1, 2]) == (files, receipt)
    checked = continuation_verification.verify_files(
        *selected[:3], files, receipt[continuation.PIN])
    assert checked['continuation_sha256'] == receipt[continuation.PIN]
    assert checked['updated_packet_sha256s'] == receipt['updated_packet_sha256s']
    assert checked['remaining_gap_requests_sha256'] == receipt['remaining_gap_requests_sha256']
    assert checked['remaining_target_missing_scope_count'] == receipt['remaining_target_missing_scope_count']
    assert checked['original_full_query_replay_assertion_retained_not_independently_reproduced']
    assert all(checked[field] is False for field in continuation_verification.FALSE_FIELDS)


def test_continuation_invalid_selection_capacity_pins_and_budgets(full_query):
    selected = _continuation_fixture(full_query)
    files, pin, verified, _ = selected
    for ordinals in ([], [0], [1, 1], [2, 1], [True], [999], list(range(1, 7))):
        with pytest.raises(ValueError):
            _continue(full_query, selected, ordinals)
    args = (files, pin, verified, full_query, full_query[continuation.query.PIN], [1])
    for limits in ((1, continuation.MAX_PACKAGE_BYTES), (batch.MAX_BYTES, 1),
                   (True, continuation.MAX_PACKAGE_BYTES), (batch.MAX_BYTES, True)):
        with pytest.raises(ValueError):
            continuation.project(*args, *limits)
    for wrong in (
        (files, '0'*64, verified, full_query, full_query[continuation.query.PIN], [1]),
        (files, pin, '0'*64, full_query, full_query[continuation.query.PIN], [1]),
        (files, pin, verified, full_query, '0'*64, [1]),
    ):
        with pytest.raises(ValueError):
            continuation.project(*wrong, batch.MAX_BYTES, continuation.MAX_PACKAGE_BYTES)


def test_continuation_completion_does_not_change_original_target(full_query):
    prior, _, plan = original_plan(
        full_query, mode='joint', ids=['global-source', 'global-candidate'],
        ordinals=[1, 2, 3, 4], per=1)
    first, _, _ = advance(full_query, prior, plan, [1])
    second, _, _ = advance(full_query, prior, plan, [2])
    _, files, receipt = selection_project([[first], [second]], prior, 1)
    expected = receipt[chain_selection.PIN]
    verified = selected_verification.verify_files(files, expected)
    selected = (files, expected, verified[selected_verification.PIN], receipt)
    package, result = _continue(full_query, selected, [1])
    assert result['explicit_target_fully_supplied']
    assert result['remaining_target_missing_scope_count'] == 0
    assert result['remaining_request_count'] == 0
    assert result['initial_target_missing_scope_count'] == 2
    assert result['previously_fulfilled_target_scope_count'] == 1
    assert result['newly_fulfilled_target_scope_count'] == 1
    assert result['target'] == receipt['target']
    assert result['remaining_packet_capacity'] > 0
    assert continuation_verification.verify_files(
        *selected[:3], package, result[continuation.PIN])['explicit_target_fully_supplied']


def test_continuation_refuses_full_selected_packet_capacity(full_query):
    prior, _, plan = original_plan(full_query)
    first, _, _ = advance(full_query, prior, plan, [1])
    all_six, _, _ = advance(full_query, prior, plan, [1, 2, 3, 4, 5, 6])
    _, files, receipt = selection_project([[all_six], [first]], prior, 1)
    expected = receipt[chain_selection.PIN]
    verified = selected_verification.verify_files(files, expected)
    assert receipt['selected_remaining_packet_capacity'] == 0
    with pytest.raises(ValueError):
        _continue(full_query, (files, expected, verified[selected_verification.PIN], receipt), [1])


def test_continuation_wrapper_rejects_resealed_mutations_and_wrong_selected_package(full_query):
    selected = _continuation_fixture(full_query)
    files, receipt = _continue(full_query, selected, [1])
    pin = receipt[continuation.PIN]
    for name in (continuation.RECEIPT, batch.RECEIPT, batch.REMAINING, batch.COVERAGE,
                 batch._packet_name(1)):
        altered = dict(files)
        altered[name] = b'{}'
        with pytest.raises(ValueError):
            continuation_verification.verify_files(*selected[:3], altered, pin)
    for mutate in (
        lambda v: v.update(extra='unexpected'),
        lambda v: v.update(selected_package_sha256='0'*64),
        lambda v: v.update(selected_current_request_ordinals=[2]),
        lambda v: v.update(remaining_target_missing_scope_count=999),
        lambda v: v.update(inner_batch_maximum_package_bytes=1),
        lambda v: v.update(selected_chain_continuation_is_execution_authority=True),
        lambda v: v['target'].update(maximum_compact_packet_bytes=1),
    ):
        changed = deepcopy(receipt)
        mutate(changed)
        changed.pop(continuation.PIN)
        changed[continuation.PIN] = continuation.digest(changed)
        altered = dict(files)
        altered[continuation.RECEIPT] = continuation.canonical(changed)
        with pytest.raises(ValueError):
            continuation_verification.verify_files(
                *selected[:3], altered, changed[continuation.PIN])
    with pytest.raises(ValueError):
        continuation_verification.verify_files(
            *selected[:3], dict(files, unexpected=b'private'), pin)


def _write_private_package(root, files):
    root.mkdir(mode=0o700)
    for name, raw in files.items():
        path = root/name
        path.write_bytes(raw)
        path.chmod(0o600)


@pytest.fixture
def retained_continuation_inputs(retained_query_for_compact, tmp_path):
    query_args, full_path, full_pin, full = retained_query_for_compact
    selected = _continuation_fixture(full)
    files, selected_pin, verified_pin, _ = selected
    root = tmp_path/'continuation-selected'
    _write_private_package(root, files)
    verified_path = tmp_path/'continuation-selected-verification.json'
    selected_verification.retain(
        root, selected_pin, target=verified_path, verification_pin=verified_pin, confirmed=True)
    return (root, selected_pin, verified_pin, verified_path, query_args,
            full_path, full_pin, [1], batch.MAX_BYTES, continuation.MAX_PACKAGE_BYTES), selected, full


def test_continuation_retained_replay_export_and_downstream_verify(retained_continuation_inputs, tmp_path):
    args, selected, full = retained_continuation_inputs
    with pytest.raises(ValueError):
        continuation.preview(*args)
    result = continuation.preview(*args, confirmed=True)
    expected_files, expected = _continue(full, selected, [1])
    assert result == expected
    root = tmp_path/'continuation-output'
    with pytest.raises(ValueError):
        continuation.retain(*args, target=root, expected='0'*64, confirmed=True)
    assert not root.exists()
    assert continuation.retain(*args, target=root, expected=result[continuation.PIN],
                               confirmed=True) == result
    assert continuation.retain(*args, target=root, expected=result[continuation.PIN],
                               confirmed=True, verify_existing=True) == result
    assert {path.name: path.read_bytes() for path in root.iterdir()} == expected_files
    check_args = (*args[:3], root, result[continuation.PIN])
    checked = continuation_verification.preview(*check_args, confirmed=True)
    assert checked == continuation_verification.verify_files(
        *selected[:3], expected_files, result[continuation.PIN])
    target = tmp_path/'continuation-verification.json'
    assert continuation_verification.retain(
        *check_args, target=target, verification_pin=checked[continuation_verification.PIN],
        confirmed=True) == checked
    assert continuation_verification.retain(
        *check_args, target=target, verification_pin=checked[continuation_verification.PIN],
        confirmed=True, verify_existing=True) == checked
    assert str(tmp_path).encode() not in target.read_bytes()
    for conflict in (args[0]/'nested.json', args[3], args[5]):
        with pytest.raises(ValueError):
            continuation.retain(*args, target=conflict, expected=result[continuation.PIN],
                                   confirmed=True)
    with pytest.raises(ValueError):
        continuation_verification.retain(
            *check_args, target=root/'nested.json', verification_pin=checked[continuation_verification.PIN],
            confirmed=True)
    (root/batch.REMAINING).write_bytes(b'changed')
    with pytest.raises(ValueError):
        continuation_verification.preview(*check_args, confirmed=True)


def test_continuation_detects_selected_input_change_after_projection(retained_continuation_inputs, monkeypatch):
    args, _, _ = retained_continuation_inputs
    original = continuation._project

    def change_after_projection(*inner):
        result = original(*inner)
        (args[0]/chain_selection.REMAINING).write_bytes(b'changed')
        return result

    monkeypatch.setattr(continuation, '_project', change_after_projection)
    with pytest.raises(ValueError):
        continuation.preview(*args, confirmed=True)


def test_continuation_cli_routes(retained_continuation_inputs, tmp_path, capsys):
    args, _, _ = retained_continuation_inputs
    root, selected_pin, verified_pin, verified_path, query_args, full_path, full_pin, ordinals, batch_max, package_max = args
    table_root, table_pin, table_verified, spec, spec_pin = query_args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue'
    argv = ['--retained-selected-chain', str(root), '--selected-chain-package-sha256', selected_pin,
            '--retained-selected-chain-verification', str(verified_path),
            '--selected-chain-verification-sha256', verified_pin,
            '--retained-selection-membership-tables', str(table_root),
            '--selection-membership-tables-sha256', table_pin, '--verification-sha256', table_verified,
            '--query-specification', str(spec), '--query-specification-sha256', spec_pin,
            '--retained-query-result', str(full_path), '--query-sha256', full_pin,
            '--max-gap-batch-package-bytes', str(batch_max),
            '--max-continuation-package-bytes', str(package_max),
            '--confirm-local-membership-table-verification', '--confirm-local-membership-query',
            '--confirm-local-selected-gap-chain-verification', '--confirm-local-selected-gap-chain-continuation']
    for ordinal in ordinals:
        argv.extend(('--request-ordinal', str(ordinal)))
    assert cli.main([route, 'preview', *argv]) == 0
    pin = capsys.readouterr().out.strip()
    output = tmp_path/'cli-continuation'
    assert cli.main([route, 'export', *argv, '--output', str(output), '--expected-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
    verify_route = route + '-verify'
    check_args = ['--retained-selected-chain', str(root), '--selected-chain-package-sha256', selected_pin,
                  '--selected-chain-verification-sha256', verified_pin,
                  '--retained-selected-chain-continuation', str(output),
                  '--selected-chain-continuation-sha256', pin,
                  '--confirm-local-selected-gap-chain-continuation-verification']
    assert cli.main([verify_route, 'preview', *check_args, '--show-private-json']) == 0
    checked = json.loads(capsys.readouterr().out)
    assert checked == continuation_verification.preview(
        root, selected_pin, verified_pin, output, pin, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_bridge_operator as continuation_bridge


def test_standard_batch_bridge_retains_exact_inner_bytes_and_identity(full_query):
    selected = _continuation_fixture(full_query)
    files, receipt = _continue(full_query, selected, [1, 2])
    pin = receipt[continuation.PIN]
    checked = continuation_verification.verify_files(*selected[:3], files, pin)
    result, report = continuation_bridge.project(
        *selected[:3], files, pin, checked[continuation_verification.PIN], batch.MAX_BYTES)
    assert result == {name: raw for name, raw in files.items() if name != continuation.RECEIPT}
    assert report['standard_batch_sha256'] == receipt['inner_batch_sha256']
    assert report['output_byte_count'] == sum(map(len, result.values()))
    assert report['output_file_count'] == len(result)
    prior = continuation._selected_inputs(*selected[:3])[2]
    independently_verified = verify_batch.verify_files(result, report['standard_batch_sha256'], prior)
    assert independently_verified[verify_batch.PIN] == report['standard_batch_standalone_verification_sha256']
    assert report['prior_packet_sha256s'] == [expected for _, expected in prior]
    assert all(report[field] is False for field in continuation_bridge.FALSE_FIELDS)
    assert report['original_full_query_replay_assertion_retained_not_independently_reproduced']
    assert report['standard_batch_files_retained_byte_for_byte']
    assert continuation_bridge.project(
        *selected[:3], files, pin, checked[continuation_verification.PIN],
        report['output_byte_count'])[0] == result
    for maximum in (0, True, report['output_byte_count']-1):
        with pytest.raises(ValueError):
            continuation_bridge.project(
                *selected[:3], files, pin, checked[continuation_verification.PIN], maximum)
    with pytest.raises(ValueError):
        continuation_bridge.project(*selected[:3], files, pin, '0'*64, batch.MAX_BYTES)


@pytest.fixture
def retained_bridge_inputs(retained_continuation_inputs, tmp_path):
    args, selected, full = retained_continuation_inputs
    files, receipt = _continue(full, selected, [1])
    root = tmp_path/'bridge-continuation'
    _write_private_package(root, files)
    pin = receipt[continuation.PIN]
    check_args = (*args[:3], root, pin)
    checked = continuation_verification.preview(*check_args, confirmed=True)
    target = tmp_path/'bridge-continuation-verification.json'
    verification_pin = checked[continuation_verification.PIN]
    continuation_verification.retain(
        *check_args, target=target, verification_pin=verification_pin, confirmed=True)
    return (*check_args, target, verification_pin, batch.MAX_BYTES), selected, files


def test_bridge_private_export_verify_and_existing_batch_reader(retained_bridge_inputs, tmp_path):
    args, selected, files = retained_bridge_inputs
    with pytest.raises(ValueError):
        continuation_bridge.preview(*args)
    expected = continuation_bridge.preview(*args, confirmed=True)
    output = tmp_path/'standard-batch'
    with pytest.raises(ValueError):
        continuation_bridge.retain(*args, target=output, expected='0'*64, confirmed=True)
    assert not output.exists()
    assert continuation_bridge.retain(
        *args, target=output, expected=expected[continuation_bridge.PIN], confirmed=True) == expected
    assert continuation_bridge.retain(
        *args, target=output, expected=expected[continuation_bridge.PIN], confirmed=True,
        verify_existing=True) == expected
    assert {path.name: path.read_bytes() for path in output.iterdir()} == {
        name: raw for name, raw in files.items() if name != continuation.RECEIPT}
    selected_root, selected_pin, _, _, _, _, _, _ = args
    selected_receipt = selected[3]
    prior = [(selected_root/chain_selection._packet_name(i), pin)
             for i, pin in enumerate(selected_receipt['selected_final_packet_sha256s'], 1)]
    checked = verify_batch.preview(output, expected['standard_batch_sha256'], prior, confirmed=True)
    assert checked[verify_batch.PIN] == expected['standard_batch_standalone_verification_sha256']
    assert str(tmp_path).encode() not in continuation_bridge.canonical(expected)
    for conflict in (selected_root/'nested', args[3]/'nested', args[5]):
        with pytest.raises(ValueError):
            continuation_bridge.retain(
                *args, target=conflict, expected=expected[continuation_bridge.PIN], confirmed=True)
    extra = output/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        continuation_bridge.retain(
            *args, target=output, expected=expected[continuation_bridge.PIN],
            confirmed=True, verify_existing=True)
    args[5].write_bytes(b'changed')
    with pytest.raises(ValueError):
        continuation_bridge.preview(*args, confirmed=True)


def test_bridge_detects_changed_continuation_after_projection(retained_bridge_inputs, monkeypatch):
    args, _, _ = retained_bridge_inputs
    original = continuation_bridge._assemble

    def change_after_projection(*inner):
        result = original(*inner)
        (args[3]/batch.REMAINING).write_bytes(b'changed')
        return result

    monkeypatch.setattr(continuation_bridge, '_assemble', change_after_projection)
    with pytest.raises(ValueError):
        continuation_bridge.preview(*args, confirmed=True)


def test_bridge_cli_dispatch(retained_bridge_inputs, capsys):
    args, _, _ = retained_bridge_inputs
    selected_root, selected_pin, selected_verified, root, pin, verification_path, verified_pin, maximum = args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-batch-export'
    argv = ['--retained-selected-chain', str(selected_root), '--selected-chain-package-sha256', selected_pin,
            '--selected-chain-verification-sha256', selected_verified,
            '--retained-selected-chain-continuation', str(root),
            '--selected-chain-continuation-sha256', pin,
            '--retained-continuation-verification', str(verification_path),
            '--continuation-verification-sha256', verified_pin,
            '--max-standard-batch-output-bytes', str(maximum),
            '--confirm-local-selected-gap-chain-standard-batch-export']
    assert cli.main([route, 'preview', *argv, '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out) == continuation_bridge.preview(*args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_operator as checkpoint
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_verification_operator as checkpoint_verification


@pytest.fixture
def checkpoint_inputs(full_query):
    selected = _continuation_fixture(full_query)
    _, _, prior, _, plan = continuation._selected_inputs(*selected[:3])
    first, after_first, remaining = advance(full_query, prior, plan, [1])
    second, after_second, final = advance(full_query, after_first, remaining, [1, 2])
    return selected, [first, second], after_second, final


def _checkpoint_project(selected, stages, maximum_input=checkpoint.MAX_INPUT_BYTES,
                        maximum_output=checkpoint.MAX_OUTPUT_BYTES):
    return checkpoint.project(*selected[:3], stages, maximum_input, maximum_output)


def test_checkpoint_retains_exact_selected_and_appended_packets(checkpoint_inputs):
    selected, stages, final_packets, final_plan = checkpoint_inputs
    files, receipt = _checkpoint_project(selected, stages)
    original = selected[3]
    assert receipt['selected_package_sha256'] == selected[1]
    assert receipt['selected_package_verification_sha256'] == selected[2]
    assert receipt['selected_packet_sha256s'] == original['selected_final_packet_sha256s']
    assert receipt['original_packet_sha256s'] == original['initial_packet_sha256s']
    assert receipt['final_packet_sha256s'] == [pin for _, pin in final_packets]
    assert receipt['final_packet_count'] == len(final_packets)
    assert receipt['appended_packet_count'] == 3
    assert receipt['appended_stage_count'] == 2
    assert receipt['selected_stage_count'] == original['selected_stage_count']
    assert receipt['appended_stage_sha256s'] == [pin for _, pin in stages]
    assert receipt['selected_input_byte_count'] == sum(map(len, selected[0].values()))
    assert receipt['appended_input_byte_count'] == sum(
        len(raw) for stage, _ in stages for raw in stage.values())
    assert receipt['aggregate_input_byte_count'] == (
        receipt['selected_input_byte_count'] + receipt['appended_input_byte_count'])
    assert files[checkpoint.COVERAGE] == stages[-1][0][batch.COVERAGE]
    assert files[checkpoint.REMAINING] == stages[-1][0][batch.REMAINING]
    assert receipt['final_gap_requests_sha256'] == final_plan[gap.PIN]
    for ordinal, (packet, pin) in enumerate(final_packets, 1):
        name = checkpoint._packet_name(ordinal)
        assert files[name] == compact.canonical(packet)
        row = receipt['packets'][ordinal-1]
        assert row['name'] == name
        assert row['compact_packet_sha256'] == pin
        assert row['byte_count'] == len(files[name])
        if ordinal <= receipt['selected_packet_count']:
            assert files[name] == selected[0][chain_selection._packet_name(ordinal)]
        if ordinal <= receipt['original_packet_count']:
            assert row['origin'] == 'original'
            assert row['stage_ordinal'] is None
        elif ordinal <= receipt['selected_packet_count']:
            assert row['origin'] == 'selected_stage'
            assert row['stage_ordinal'] <= receipt['selected_stage_count']
        else:
            assert row['origin'] == 'appended_stage'
            assert row['stage_ordinal'] > receipt['selected_stage_count']
    assert receipt['initial_target_missing_scope_count'] == (
        receipt['selected_fulfilled_target_scope_count'] +
        receipt['appended_fulfilled_target_scope_count'] +
        receipt['remaining_target_missing_scope_count'])
    assert all(receipt[field] is False for field in checkpoint.FALSE_FIELDS)
    assert _checkpoint_project(selected, stages) == (files, receipt)


def test_checkpoint_standalone_reconstructs_both_stage_populations(checkpoint_inputs):
    selected, stages, final_packets, final_plan = checkpoint_inputs
    files, receipt = _checkpoint_project(selected, stages)
    checked = checkpoint_verification.verify_files(files, receipt[checkpoint.PIN])
    assert checked['checkpoint_sha256'] == receipt[checkpoint.PIN]
    assert checked['final_packet_sha256s'] == receipt['final_packet_sha256s']
    assert checked['original_coverage_sha256'] == receipt['original_coverage_sha256']
    assert checked['selected_coverage_sha256'] == receipt['selected_coverage_sha256']
    assert checked['final_coverage_sha256'] == receipt['final_coverage_sha256']
    assert checked['original_gap_requests_sha256'] == receipt['original_gap_requests_sha256']
    assert checked['selected_gap_requests_sha256'] == receipt['selected_gap_requests_sha256']
    assert checked['final_gap_requests_sha256'] == final_plan[gap.PIN]
    assert checked['package_byte_count'] == sum(map(len, files.values()))
    rows = checked['reconstructed_stage_scopes']
    assert len(rows) == receipt['selected_stage_count']+receipt['appended_stage_count']
    assert [row['stage_ordinal'] for row in rows] == list(range(1, len(rows)+1))
    for earlier, later in zip(rows, rows[1:]):
        assert earlier['output_gap_requests_sha256'] == later['input_gap_requests_sha256']
        assert earlier['output_coverage_sha256'] == later['input_coverage_sha256']
        assert earlier['updated_packet_count'] == later['previous_packet_count']
        assert earlier['remaining_target_missing_scope_count'] == later['previous_target_missing_scope_count']
    boundary = rows[receipt['selected_stage_count']-1]
    assert boundary['output_gap_requests_sha256'] == checked['selected_gap_requests_sha256']
    assert boundary['output_coverage_sha256'] == checked['selected_coverage_sha256']
    assert rows[-1]['output_gap_requests_sha256'] == checked['final_gap_requests_sha256']
    assert all(checked[field] is False for field in checkpoint_verification.FALSE_FIELDS)
    assert checked['original_package_lineage_and_input_byte_counts_remain_assertions']
    assert checked == checkpoint_verification.verify_files(files, receipt[checkpoint.PIN])


def test_checkpoint_refuses_reordering_missing_prefix_duplicate_and_changed_bytes(checkpoint_inputs):
    selected, stages, _, _ = checkpoint_inputs
    first, second = stages
    for changed in ([], [second], [second, first], [first, first],
                    [first, (second[0], '0'*64)]):
        with pytest.raises(ValueError):
            _checkpoint_project(selected, changed)
    changed = dict(second[0])
    changed[batch.REMAINING] = b'{}'
    with pytest.raises(ValueError):
        _checkpoint_project(selected, [first, (changed, second[1])])
    with pytest.raises(ValueError):
        checkpoint.project(selected[0], selected[1], '0'*64, stages,
                           checkpoint.MAX_INPUT_BYTES, checkpoint.MAX_OUTPUT_BYTES)


def test_checkpoint_refuses_different_initial_target_even_if_batch_is_independently_valid(full_query):
    selected = _continuation_fixture(full_query)
    _, _, prior, before, plan = continuation._selected_inputs(*selected[:3])
    alternative = gap.project(
        before, before[coverage.PIN], plan['target_population_ids'], plan['target_query_ordinals'],
        plan['target_mode'], plan['max_populations_per_request']+1,
        plan['maximum_request_count'], plan['maximum_compact_packet_bytes'])
    stage, _, _ = advance(full_query, prior, alternative, [1])
    assert verify_batch.verify_files(stage[0], stage[1], prior)
    with pytest.raises(ValueError, match='exact selected final roster'):
        _checkpoint_project(selected, [stage])


def test_checkpoint_exact_aggregate_input_budget(checkpoint_inputs):
    selected, stages, _, _ = checkpoint_inputs
    size = sum(map(len, selected[0].values())) + sum(
        len(raw) for files, _ in stages for raw in files.values())
    files, receipt = _checkpoint_project(selected, stages, maximum_input=size)
    assert receipt['aggregate_input_byte_count'] == size
    assert receipt['maximum_input_bytes'] == size
    for maximum in (size-1, 0, True, checkpoint.MAX_INPUT_BYTES+1):
        with pytest.raises(ValueError):
            _checkpoint_project(selected, stages, maximum_input=maximum)
    for maximum in (1, 0, True, checkpoint.MAX_OUTPUT_BYTES+1):
        with pytest.raises(ValueError):
            _checkpoint_project(selected, stages, maximum_output=maximum)
    # A smaller explicit output budget changes only the receipt and
    # manifest budget identity, not the retained packet population.
    output_size = sum(map(len, files.values()))
    smaller, result = _checkpoint_project(selected, stages, maximum_input=size,
                                          maximum_output=output_size)
    assert sum(map(len, smaller.values())) <= output_size
    assert all(smaller[name] == raw for name, raw in files.items() if name != checkpoint.RECEIPT)
    assert result['final_packet_sha256s'] == receipt['final_packet_sha256s']


@pytest.fixture
def checkpoint_files(checkpoint_inputs):
    selected, stages, _, _ = checkpoint_inputs
    return _checkpoint_project(selected, stages)


def _reseal_checkpoint(files, receipt):
    receipt = deepcopy(receipt)
    receipt['files'] = checkpoint.handoff._manifest({
        name: raw for name, raw in files.items() if name != checkpoint.RECEIPT})
    receipt.pop(checkpoint.PIN)
    receipt[checkpoint.PIN] = checkpoint.digest(receipt)
    files[checkpoint.RECEIPT] = checkpoint.canonical(receipt)
    return files, receipt[checkpoint.PIN]


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(extra='unexpected'),
    lambda v: v.update(final_packet_count=True),
    lambda v: v.update(selected_packet_count=2),
    lambda v: v.update(appended_stage_count=1),
    lambda v: v.update(remaining_packet_capacity=0),
    lambda v: v.update(original_gap_requests_sha256='0'*64),
    lambda v: v.update(selected_coverage_sha256='0'*64),
    lambda v: v.update(final_gap_requests_sha256='0'*64),
    lambda v: v.update(selected_fulfilled_target_scope_count=999),
    lambda v: v.update(appended_fulfilled_target_scope_count=999),
    lambda v: v.update(remaining_target_missing_scope_count=999),
    lambda v: v.update(checkpoint_authorizes_retrieval_or_disclosure=True),
    lambda v: v['packets'][0].update(stage_ordinal=1),
    lambda v: v['packets'][0].update(name='../elsewhere.json'),
    lambda v: v['packets'][2].update(origin='appended_stage'),
    lambda v: v['packets'][-1].update(stage_ordinal=1),
    lambda v: v['appended_stages'][0].update(newly_fulfilled_scope_count=999),
    lambda v: v['appended_stages'][0].update(fulfilled_scopes=[]),
    lambda v: v['appended_stages'][0].update(package_file_count=999),
    lambda v: v['appended_stages'][0].update(package_byte_count=1),
])
def test_checkpoint_standalone_rejects_resealed_derivable_metadata_mutations(checkpoint_files, mutate):
    files, receipt = checkpoint_files
    changed = deepcopy(receipt)
    mutate(changed)
    altered, expected = _reseal_checkpoint(dict(files), changed)
    with pytest.raises(ValueError):
        checkpoint_verification.verify_files(altered, expected)


def test_checkpoint_standalone_does_not_authenticate_original_package_assertions(checkpoint_files):
    files, receipt = checkpoint_files
    changed = deepcopy(receipt)
    changed['selected_package_sha256'] = 'f'*64
    changed['asserted_original_comparison_sha256'] = 'e'*64
    changed['appended_chain_verification_sha256'] = 'd'*64
    altered, expected = _reseal_checkpoint(dict(files), changed)
    result = checkpoint_verification.verify_files(altered, expected)
    assert result['asserted_selected_package_sha256'] == 'f'*64
    assert result['asserted_original_comparison_sha256'] == 'e'*64
    assert result['asserted_appended_chain_verification_sha256'] == 'd'*64
    assert result['original_selected_package_replayed'] is False
    assert result['appended_standard_batch_packages_replayed'] is False
    assert result['asserted_original_input_byte_counts_independently_measured'] is False


@pytest.fixture
def retained_checkpoint_inputs(checkpoint_inputs, tmp_path):
    selected, stages, _, _ = checkpoint_inputs
    selected_root = tmp_path/'checkpoint-selected'
    _write_private_package(selected_root, selected[0])
    verified_path = tmp_path/'checkpoint-selected-verification.json'
    selected_verification.retain(
        selected_root, selected[1], target=verified_path, verification_pin=selected[2], confirmed=True)
    bindings = []
    for i, (files, pin) in enumerate(stages, 1):
        root = tmp_path/('checkpoint-stage-%d' % i)
        _write_private_package(root, files)
        bindings.append((root, pin))
    args = (selected_root, selected[1], selected[2], verified_path, bindings,
            checkpoint.MAX_INPUT_BYTES, checkpoint.MAX_OUTPUT_BYTES)
    return args, selected, stages


def test_checkpoint_private_retention_standalone_and_input_custody(retained_checkpoint_inputs, tmp_path):
    args, selected, stages = retained_checkpoint_inputs
    with pytest.raises(ValueError):
        checkpoint.preview(*args)
    expected_files, expected = _checkpoint_project(selected, stages)
    assert checkpoint.preview(*args, confirmed=True) == expected
    root = tmp_path/'checkpoint-output'
    with pytest.raises(ValueError):
        checkpoint.retain(*args, target=root, expected='0'*64, confirmed=True)
    assert not root.exists()
    assert checkpoint.retain(*args, target=root, expected=expected[checkpoint.PIN],
                             confirmed=True) == expected
    assert checkpoint.retain(*args, target=root, expected=expected[checkpoint.PIN],
                             confirmed=True, verify_existing=True) == expected
    assert {path.name: path.read_bytes() for path in root.iterdir()} == expected_files
    checked = checkpoint_verification.preview(root, expected[checkpoint.PIN], confirmed=True)
    target = tmp_path/'checkpoint-verification.json'
    assert checkpoint_verification.retain(
        root, expected[checkpoint.PIN], target=target,
        verification_pin=checked[checkpoint_verification.PIN], confirmed=True) == checked
    assert checkpoint_verification.retain(
        root, expected[checkpoint.PIN], target=target,
        verification_pin=checked[checkpoint_verification.PIN], confirmed=True,
        verify_existing=True) == checked
    assert str(tmp_path).encode() not in target.read_bytes()
    for conflict in (args[0]/'nested', args[3], args[4][0][0]/'nested'):
        with pytest.raises(ValueError):
            checkpoint.retain(*args, target=conflict, expected=expected[checkpoint.PIN], confirmed=True)
    with pytest.raises(ValueError):
        checkpoint_verification.retain(
            root, expected[checkpoint.PIN], target=root/'nested.json',
            verification_pin=checked[checkpoint_verification.PIN], confirmed=True)
    (root/checkpoint.REMAINING).write_bytes(b'changed')
    with pytest.raises(ValueError):
        checkpoint_verification.preview(root, expected[checkpoint.PIN], confirmed=True)


def test_checkpoint_detects_late_source_stage_change(retained_checkpoint_inputs, monkeypatch):
    args, _, _ = retained_checkpoint_inputs
    original = checkpoint._checkpoint

    def change_after_projection(*inner):
        result = original(*inner)
        (args[4][-1][0]/batch.REMAINING).write_bytes(b'changed')
        return result

    monkeypatch.setattr(checkpoint, '_checkpoint', change_after_projection)
    with pytest.raises(ValueError):
        checkpoint.preview(*args, confirmed=True)


def test_checkpoint_cli_routes(retained_checkpoint_inputs, tmp_path, capsys):
    args, _, _ = retained_checkpoint_inputs
    root, selected_pin, verified_pin, verified_path, stages, input_max, output_max = args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint'
    argv = ['--retained-selected-chain', str(root), '--selected-chain-package-sha256', selected_pin,
            '--selected-chain-verification-sha256', verified_pin,
            '--retained-selected-chain-verification', str(verified_path),
            '--max-checkpoint-input-bytes', str(input_max), '--max-checkpoint-output-bytes', str(output_max),
            '--confirm-local-gap-checkpoint']
    for path, pin in stages:
        argv.extend(('--batch', str(path), pin))
    assert cli.main([route, 'preview', *argv]) == 0
    pin = capsys.readouterr().out.strip()
    output = tmp_path/'checkpoint-cli-output'
    assert cli.main([route, 'export', *argv, '--output', str(output), '--expected-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert cli.main([route+'-verify', 'preview', '--retained-gap-checkpoint', str(output),
                     '--gap-checkpoint-sha256', pin, '--confirm-local-gap-checkpoint-verification',
                     '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out) == checkpoint_verification.preview(output, pin, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_full_query_replay_operator as checkpoint_replay


def test_checkpoint_full_query_replay_reproduces_every_packet_and_boundary(full_query, checkpoint_files):
    files, value = checkpoint_files
    expected = value[checkpoint.PIN]
    checked = checkpoint_verification.verify_files(files, expected)
    structural_pin = checked[checkpoint_verification.PIN]
    full_pin = full_query[checkpoint_replay.query.PIN]
    result = checkpoint_replay.project(files, expected, structural_pin, full_query, full_pin)
    assert result['checkpoint_sha256'] == expected
    assert result['checkpoint_structural_verification_sha256'] == structural_pin
    assert result['full_query_sha256'] == full_pin
    assert result['full_query_bytes_sha256'] == checkpoint_replay.digest(full_query)
    assert result['full_query_byte_count'] == len(checkpoint_replay.canonical(full_query))
    assert result['packet_count'] == value['final_packet_count']
    assert result['reproduced_packet_byte_count'] == sum(
        len(files[checkpoint._packet_name(i)]) for i in range(1, value['final_packet_count']+1))
    for ordinal, row in enumerate(result['reproduced_packets'], 1):
        packet = json.loads(files[checkpoint._packet_name(ordinal)])
        assert row['packet_ordinal'] == ordinal
        assert row['compact_packet_sha256'] == packet[compact.PIN]
        assert row['compact_packet_bytes_sha256'] == compact.digest(packet)
        assert row['selected_population_ids'] == packet['selected_population_ids']
        assert row['selected_query_ordinals'] == packet['selected_query_ordinals']
        assert row['maximum_packet_bytes'] == packet['maximum_packet_bytes']
        assert row['origin'] == value['packets'][ordinal-1]['origin']
    assert [row['boundary'] for row in result['boundary_states']] == ['original', 'selected', 'final']
    for row in result['boundary_states']:
        boundary = row['boundary']
        assert row['coverage_sha256'] == value[boundary+'_coverage_sha256']
        assert row['gap_requests_sha256'] == value[boundary+'_gap_requests_sha256']
        count = value[boundary+'_packet_count']
        assert row['packet_count'] == count
    assert result['reconstructed_stage_scopes'] == checked['reconstructed_stage_scopes']
    assert result['all_checkpoint_packet_projections_independently_reproduced_from_supplied_full_query']
    assert 'original_table_and_query_specification_replayed_locally' not in result
    assert all(result[field] is False for field in checkpoint_replay.FALSE_FIELDS)
    assert result['authoritative_original_source_replay_still_required']
    assert result == checkpoint_replay.project(files, expected, structural_pin, full_query, full_pin)


def test_checkpoint_full_query_replay_does_not_skip_original_or_selected_packets(
        full_query, checkpoint_files, monkeypatch):
    files, value = checkpoint_files
    expected = value[checkpoint.PIN]
    checked = checkpoint_verification.verify_files(files, expected)
    structural_pin = checked[checkpoint_verification.PIN]
    full_pin = full_query[checkpoint_replay.query.PIN]
    original = checkpoint_replay.fulfillment._reproduce_prior
    calls = []

    def spy(full, pin, packet, expected):
        calls.append(expected)
        return original(full, pin, packet, expected)

    monkeypatch.setattr(checkpoint_replay.fulfillment, '_reproduce_prior', spy)
    checkpoint_replay.project(files, expected, structural_pin, full_query, full_pin)
    assert calls == value['final_packet_sha256s']


def test_checkpoint_full_query_replay_refuses_wrong_pins_and_changed_full_query(full_query, checkpoint_files):
    files, value = checkpoint_files
    expected = value[checkpoint.PIN]
    checked = checkpoint_verification.verify_files(files, expected)
    structural_pin = checked[checkpoint_verification.PIN]
    full_pin = full_query[checkpoint_replay.query.PIN]
    for args in (
        (files, '0'*64, structural_pin, full_query, full_pin),
        (files, expected, '0'*64, full_query, full_pin),
        (files, expected, structural_pin, full_query, '0'*64),
    ):
        with pytest.raises(ValueError):
            checkpoint_replay.project(*args)
    changed = deepcopy(full_query)
    changed['unexpected_field'] = 'changed'
    with pytest.raises(ValueError):
        checkpoint_replay.project(files, expected, structural_pin, changed, full_pin)
    changed.pop(checkpoint_replay.query.PIN)
    changed[checkpoint_replay.query.PIN] = checkpoint_replay.digest(changed)
    with pytest.raises(ValueError):
        checkpoint_replay.project(files, expected, structural_pin, changed,
                                  changed[checkpoint_replay.query.PIN])


@pytest.fixture
def retained_checkpoint_replay_inputs(retained_query_for_compact, tmp_path):
    query_args, full_path, full_pin, full = retained_query_for_compact
    selected = _continuation_fixture(full)
    _, _, prior, _, plan = continuation._selected_inputs(*selected[:3])
    first, after_first, remaining = advance(full, prior, plan, [1])
    second, _, _ = advance(full, after_first, remaining, [1])
    files, value = _checkpoint_project(selected, [first, second])
    expected = value[checkpoint.PIN]
    root = tmp_path/'checkpoint-full-replay'
    _write_private_package(root, files)
    checked = checkpoint_verification.verify_files(files, expected)
    structural_pin = checked[checkpoint_verification.PIN]
    retained = tmp_path/'checkpoint-structural-verification.json'
    checkpoint_verification.retain(
        root, expected, target=retained, verification_pin=structural_pin, confirmed=True)
    return (root, expected, structural_pin, retained, query_args, full_path, full_pin), files, full


def test_checkpoint_file_replay_has_explicit_table_replay_claim_and_custody(
        retained_checkpoint_replay_inputs, tmp_path):
    args, files, full = retained_checkpoint_replay_inputs
    root, expected, structural_pin, retained, query_args, full_path, full_pin = args
    with pytest.raises(ValueError):
        checkpoint_replay.preview(*args)
    result = checkpoint_replay.preview(*args, confirmed=True)
    pure = checkpoint_replay.project(files, expected, structural_pin, full, full_pin)
    assert result['original_table_and_query_specification_replayed_locally'] is True
    assert result[checkpoint_replay.PIN] != pure[checkpoint_replay.PIN]
    assert {key: value for key, value in result.items()
            if key not in (checkpoint_replay.PIN, 'original_table_and_query_specification_replayed_locally')} == {
        key: value for key, value in pure.items() if key != checkpoint_replay.PIN}
    target = tmp_path/'checkpoint-full-query-replay.json'
    with pytest.raises(ValueError):
        checkpoint_replay.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert checkpoint_replay.retain(
        *args, target=target, expected=result[checkpoint_replay.PIN], confirmed=True) == result
    assert checkpoint_replay.retain(
        *args, target=target, expected=result[checkpoint_replay.PIN],
        confirmed=True, verify_existing=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    for conflict in (root/'nested.json', retained, full_path, query_args[3], query_args[0]/'nested.json'):
        with pytest.raises(ValueError):
            checkpoint_replay.retain(
                *args, target=conflict, expected=result[checkpoint_replay.PIN], confirmed=True)
    retained.write_bytes(b'changed')
    with pytest.raises(ValueError):
        checkpoint_replay.preview(*args, confirmed=True)


@pytest.mark.parametrize('which', ['checkpoint', 'structural', 'full_query'])
def test_checkpoint_full_query_replay_detects_late_source_change(
        retained_checkpoint_replay_inputs, monkeypatch, which):
    args, _, _ = retained_checkpoint_replay_inputs
    original = checkpoint_replay._project
    path = {'checkpoint': args[0]/checkpoint.REMAINING,
            'structural': args[3], 'full_query': args[5]}[which]

    def change_after_projection(*inner):
        result = original(*inner)
        path.write_bytes(b'changed')
        return result

    monkeypatch.setattr(checkpoint_replay, '_project', change_after_projection)
    with pytest.raises(ValueError):
        checkpoint_replay.preview(*args, confirmed=True)


def test_checkpoint_full_query_replay_cli_dispatch(retained_checkpoint_replay_inputs, capsys):
    args, _, _ = retained_checkpoint_replay_inputs
    root, expected, structural_pin, retained, query_args, full_path, full_pin = args
    table_root, table_pin, table_verified, spec, spec_pin = query_args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-full-query-replay'
    argv = ['--retained-gap-checkpoint', str(root), '--gap-checkpoint-sha256', expected,
            '--retained-checkpoint-verification', str(retained),
            '--checkpoint-verification-sha256', structural_pin,
            '--retained-selection-membership-tables', str(table_root),
            '--selection-membership-tables-sha256', table_pin, '--verification-sha256', table_verified,
            '--query-specification', str(spec), '--query-specification-sha256', spec_pin,
            '--retained-query-result', str(full_path), '--query-sha256', full_pin,
            '--confirm-local-membership-table-verification', '--confirm-local-membership-query',
            '--confirm-local-gap-checkpoint-full-query-replay']
    assert cli.main([route, 'preview', *argv, '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out) == checkpoint_replay.preview(*args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_operator as target_evidence


def _evidence_page(files, value, availability='all', offset=0, limit=target_evidence.MAX_PAGE_ROWS,
                   maximum=target_evidence.MAX_PAGE_BYTES):
    checked = checkpoint_verification.verify_files(files, value[checkpoint.PIN])
    return target_evidence.project(files, value[checkpoint.PIN],
                                   checked[checkpoint_verification.PIN], availability,
                                   offset, limit, maximum)


def _checkpoint_for_mode(full, mode):
    prior, _, plan = original_plan(full, mode=mode)
    assert plan['request_count'] >= 2
    first, after_first, remaining = advance(full, prior, plan, [1])
    other, _, _ = advance(full, prior, plan, [2])
    _, selected_files, selected_receipt = selection_project([[first], [other]], prior, 1)
    pin = selected_receipt[chain_selection.PIN]
    checked = selected_verification.verify_files(selected_files, pin)
    selected = (selected_files, pin, checked[selected_verification.PIN], selected_receipt)
    additional, _, _ = advance(full, after_first, remaining, [1])
    return _checkpoint_project(selected, [additional])


@pytest.mark.parametrize('mode', ['counts', 'pairs', 'joint'])
def test_target_evidence_matches_original_numeric_projection_and_exact_packet_suppliers(full_query, mode):
    files, value = _checkpoint_for_mode(full_query, mode)
    result = _evidence_page(files, value)
    cover = json.loads(files[checkpoint.COVERAGE])
    plan = json.loads(files[checkpoint.REMAINING])
    assert result['measurement_mode'] == mode
    assert result['target_measurement_scope_count'] == plan['target_measurement_scope_count']
    assert result['target_supplied_measurement_scope_count'] == plan['target_already_available_measurement_scope_count']
    assert result['target_unavailable_measurement_scope_count'] == plan['target_missing_measurement_scope_count']
    assert result['returned_row_count'] == len(result['rows'])
    assert result['next_offset'] is None
    packets = [json.loads(files[checkpoint._packet_name(i)])
               for i in range(1, value['final_packet_count']+1)]
    request_index = {(identity, tuple(request['query_ordinals'])): request['request_ordinal']
                     for request in plan['requests'] for identity in request['population_ids']}
    expected_scopes = [(identity, scope) for identity in plan['target_population_ids']
                       for scope in target_evidence._scopes(mode, plan['target_query_ordinals'])]
    assert [(row['population_id'], tuple(row['query_ordinals'])) for row in result['rows']] == expected_scopes
    assert [row['target_scope_ordinal'] for row in result['rows']] == list(range(1, len(expected_scopes)+1))
    for row in result['rows']:
        identity, scope = row['population_id'], tuple(row['query_ordinals'])
        suppliers = [(i, packet) for i, packet in enumerate(packets, 1)
                     if identity in packet['selected_population_ids']
                     and set(scope) <= set(packet['selected_query_ordinals'])]
        assert row['supplying_packet_count'] == len(suppliers)
        assert [supplier['packet_ordinal'] for supplier in row['supplying_packets']] == [
            i for i, _ in suppliers]
        for supplier, (ordinal, packet) in zip(row['supplying_packets'], suppliers):
            assert supplier['compact_packet_sha256'] == packet[compact.PIN]
            assert supplier['origin'] == value['packets'][ordinal-1]['origin']
        if not suppliers:
            assert row['status'] != 'supplied'
            assert row['measurement'] is None
            assert row['first_supplied_in_retained_order'] is None
            assert row['remaining_request_ordinal'] == request_index[(identity, scope)]
            continue
        assert row['status'] == 'supplied'
        assert row['remaining_request_ordinal'] is None
        assert row['first_supplied_in_retained_order'] == row['supplying_packets'][0]
        # Independent exact full-query projection, not a combination
        # of marginals or a reuse of the page's measurement object.
        direct = compact.project(full_query, full_query[target_evidence.checkpoint.batch.query.PIN],
                                 [identity], list(scope), compact.MAX_BYTES)
        population = direct['populations'][0]
        measurement = row['measurement']
        assert row['population_retained_distinct_byte_count'] == population['retained_distinct_byte_count']
        if mode == 'counts':
            assert list(measurement.values()) == population['queries'][0][1:]
        elif mode == 'pairs':
            assert list(measurement.values()) == population['pairs'][0][2:]
        else:
            assert {tuple(group['matched_query_ordinals']): group['distinct_byte_count']
                    for group in measurement['disjoint_membership_groups']} == {
                tuple(ids): count for ids, count in population['batch_membership']}
            assert sum(group['distinct_byte_count'] for group in measurement['disjoint_membership_groups']) == (
                population['retained_distinct_byte_count'])
    assert all(result[field] is False for field in target_evidence.FALSE_FIELDS)
    assert result['missing_measurements_are_null_not_zero']
    assert result['authoritative_original_source_replay_still_required']
    assert result['numeric_projection_limited_to_requested_page']
    assert result == _evidence_page(files, value)


def test_target_evidence_pagination_preserves_global_ordinals_and_denominators(checkpoint_files):
    files, value = checkpoint_files
    complete = _evidence_page(files, value)
    for availability in target_evidence.AVAILABILITY:
        expected = [row for row in complete['rows'] if availability == 'all' or
                    (row['status'] == 'supplied') is (availability == 'supplied')]
        collected, offset = [], 0
        while True:
            page = _evidence_page(files, value, availability, offset, 2)
            assert page['filtered_row_count'] == len(expected)
            assert page['target_measurement_scope_count'] == complete['target_measurement_scope_count']
            assert page['target_unavailable_measurement_scope_count'] == complete['target_unavailable_measurement_scope_count']
            assert page['offset'] == offset
            assert page['returned_row_count'] <= 2
            collected.extend(page['rows'])
            assert page['remaining_filtered_row_count'] == len(expected)-len(collected)
            if page['next_offset'] is None:
                break
            assert page['next_offset'] > offset
            offset = page['next_offset']
        assert collected == expected
        terminal = _evidence_page(files, value, availability, len(expected), 2)
        assert terminal['rows'] == []
        assert terminal['next_offset'] is None
        assert terminal['returned_row_count'] == 0


def test_target_evidence_numeric_work_is_bounded_to_requested_page(checkpoint_files, monkeypatch):
    files, value = checkpoint_files
    original = target_evidence._row
    calls = []

    def spy(*args):
        calls.append(args[-1])
        return original(*args)

    monkeypatch.setattr(target_evidence, '_row', spy)
    page = _evidence_page(files, value, 'all', 1, 2)
    assert calls == [2, 3]
    assert [row['target_scope_ordinal'] for row in page['rows']] == calls
    assert page['target_measurement_scope_count'] > len(calls)


def test_target_evidence_refuses_invalid_budget_bounds_filters_and_pins(checkpoint_files):
    files, value = checkpoint_files
    complete = _evidence_page(files, value)
    total = complete['target_measurement_scope_count']
    for availability, offset, limit, maximum in (
        ('unknown', 0, 1, target_evidence.MAX_PAGE_BYTES),
        ('all', -1, 1, target_evidence.MAX_PAGE_BYTES),
        ('all', total+1, 1, target_evidence.MAX_PAGE_BYTES),
        ('all', True, 1, target_evidence.MAX_PAGE_BYTES),
        ('all', 0, 0, target_evidence.MAX_PAGE_BYTES),
        ('all', 0, True, target_evidence.MAX_PAGE_BYTES),
        ('all', 0, target_evidence.MAX_PAGE_ROWS+1, target_evidence.MAX_PAGE_BYTES),
        ('all', 0, 1, 0), ('all', 0, 1, True), ('all', 0, 1, 1),
        ('all', 0, 1, target_evidence.MAX_PAGE_BYTES+1),
    ):
        with pytest.raises(ValueError):
            _evidence_page(files, value, availability, offset, limit, maximum)
    with pytest.raises(ValueError):
        target_evidence.project(files, value[checkpoint.PIN], '0'*64, 'all', 0, 1,
                                target_evidence.MAX_PAGE_BYTES)


def test_target_evidence_missing_is_distinct_from_observed_zero():
    row = {'queries': [[1, 0, 7, 0, 2]], 'retained_distinct_byte_count': 7}
    observed = target_evidence._numeric(row, 'counts', (1,))
    assert observed['matched_distinct_byte_count'] == 0
    assert observed['unmatched_distinct_byte_count'] == 7
    assert target_evidence._missing_status(
        {'population_supplied': False, 'supplied_query_ordinals': []}, (1,), 'counts') == 'population_not_supplied'
    assert target_evidence._missing_status(
        {'population_supplied': True, 'supplied_query_ordinals': [1]}, (2,), 'counts') == 'query_not_supplied_for_population'
    assert target_evidence._missing_status(
        {'population_supplied': True, 'supplied_query_ordinals': [1, 2]}, (1, 2), 'joint') == (
        'queries_not_jointly_supplied_for_population')


@pytest.fixture
def retained_target_evidence_inputs(checkpoint_files, tmp_path):
    files, value = checkpoint_files
    root = tmp_path/'target-evidence-checkpoint'
    _write_private_package(root, files)
    checked = checkpoint_verification.verify_files(files, value[checkpoint.PIN])
    pin = checked[checkpoint_verification.PIN]
    retained = tmp_path/'target-evidence-structural.json'
    checkpoint_verification.retain(
        root, value[checkpoint.PIN], target=retained, verification_pin=pin, confirmed=True)
    return (root, value[checkpoint.PIN], pin, retained, 'all', 0, 2,
            target_evidence.MAX_PAGE_BYTES), files, value


def test_target_evidence_private_retention_and_existing_verification(retained_target_evidence_inputs, tmp_path):
    args, files, value = retained_target_evidence_inputs
    with pytest.raises(ValueError):
        target_evidence.preview(*args)
    result = target_evidence.preview(*args, confirmed=True)
    assert result == _evidence_page(files, value, 'all', 0, 2)
    target = tmp_path/'private-target-evidence-page.json'
    with pytest.raises(ValueError):
        target_evidence.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert target_evidence.retain(
        *args, target=target, expected=result[target_evidence.PIN], confirmed=True) == result
    assert target_evidence.retain(
        *args, target=target, expected=result[target_evidence.PIN], confirmed=True,
        verify_existing=True) == result
    assert target.read_bytes() == target_evidence.canonical(result)
    assert str(tmp_path).encode() not in target.read_bytes()
    for conflict in (args[0]/'nested.json', args[3]):
        with pytest.raises(ValueError):
            target_evidence.retain(*args, target=conflict, expected=result[target_evidence.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        target_evidence.retain(*args, target=target, expected=result[target_evidence.PIN],
                               confirmed=True, verify_existing=True)


@pytest.mark.parametrize('which', ['checkpoint', 'structural'])
def test_target_evidence_detects_late_source_change(retained_target_evidence_inputs, monkeypatch, which):
    args, _, _ = retained_target_evidence_inputs
    original = target_evidence.project
    path = args[0]/checkpoint.REMAINING if which == 'checkpoint' else args[3]

    def change_after_projection(*inner):
        result = original(*inner)
        path.write_bytes(b'changed')
        return result

    monkeypatch.setattr(target_evidence, 'project', change_after_projection)
    with pytest.raises(ValueError):
        target_evidence.preview(*args, confirmed=True)


def test_target_evidence_cli_dispatch(retained_target_evidence_inputs, capsys):
    args, _, _ = retained_target_evidence_inputs
    root, expected, structural_pin, retained, availability, offset, limit, maximum = args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence'
    argv = ['--retained-gap-checkpoint', str(root), '--gap-checkpoint-sha256', expected,
            '--retained-checkpoint-verification', str(retained),
            '--checkpoint-verification-sha256', structural_pin,
            '--availability', availability, '--offset', str(offset), '--limit', str(limit),
            '--max-page-bytes', str(maximum), '--confirm-local-gap-checkpoint-target-evidence-page']
    assert cli.main([route, 'preview', *argv]) == 0
    result = target_evidence.preview(*args, confirmed=True)
    assert capsys.readouterr().out.strip() == result[target_evidence.PIN]
    assert cli.main([route, 'preview', *argv, '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out) == result


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_bundle_operator as evidence_bundle
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_bundle_integrity_operator as bundle_integrity


def _evidence_bundle(files, value, availability='all', offset=0, count=None, size=3,
                     catalog=False, page_max=target_evidence.MAX_PAGE_BYTES,
                     maximum=evidence_bundle.MAX_PACKAGE_BYTES):
    checked = checkpoint_verification.verify_files(files, value[checkpoint.PIN])
    if count is None:
        count = _evidence_page(files, value, availability)['filtered_row_count']-offset
    return evidence_bundle.project(
        files, value[checkpoint.PIN], checked[checkpoint_verification.PIN],
        availability, offset, count, size, catalog, page_max, maximum)


@pytest.mark.parametrize('mode', ['counts', 'pairs', 'joint'])
@pytest.mark.parametrize('availability', ['all', 'supplied', 'unavailable'])
def test_target_evidence_bundle_exact_pages_and_offline_integrity(full_query, mode, availability):
    checkpoint_bytes, value = _checkpoint_for_mode(full_query, mode)
    complete = _evidence_page(checkpoint_bytes, value, availability)
    files, receipt = _evidence_bundle(checkpoint_bytes, value, availability, catalog=True)
    total = complete['filtered_row_count']
    assert receipt['filtered_row_count'] == total
    assert receipt['returned_row_count'] == total
    assert receipt['omitted_filtered_rows_before'] == receipt['omitted_filtered_rows_after'] == 0
    assert receipt['complete_filtered_target_included']
    assert receipt['complete_unfiltered_target_included'] is (availability == 'all')
    assert receipt['next_offset'] is None
    assert receipt['omitted_by_availability_filter_count'] == complete['target_measurement_scope_count']-total
    collected = []
    for entry in receipt['pages']:
        page = json.loads(files[entry['name']])
        direct = _evidence_page(checkpoint_bytes, value, availability, entry['offset'], entry['limit'])
        assert page == direct
        assert files[entry['name']] == target_evidence.canonical(direct)
        assert page[target_evidence.PIN] == entry['page_sha256']
        collected.extend(page['rows'])
    assert collected == complete['rows']
    assert set(files) == {evidence_bundle.RECEIPT, evidence_bundle.CATALOG,
                         *(entry['name'] for entry in receipt['pages'])}
    assert receipt['payload_byte_count_excluding_receipt'] == sum(
        len(raw) for name, raw in files.items() if name != evidence_bundle.RECEIPT)
    catalog = json.loads(files[evidence_bundle.CATALOG])
    cover = json.loads(checkpoint_bytes[checkpoint.COVERAGE])
    predicates = {row['query_ordinal']: row for row in cover['predicates']}
    assert catalog['target_query_ordinals'] == value['target']['target_query_ordinals']
    for row in catalog['rows']:
        original = predicates[row['query_ordinal']]
        assert row['predicate'] == original['predicate']
        assert row['status'] == ('supplied' if original['predicate_supplied'] else 'unavailable')
        assert [supplier['packet_ordinal'] for supplier in row['supplying_packets']] == (
            original['supplying_packet_ordinals'])
        if row['predicate'] is not None:
            assert row['predicate'] == full_query['queries'][row['query_ordinal']-1]
    result = bundle_integrity.verify_files(files, receipt[evidence_bundle.PIN])
    assert result['page_sha256s'] == [entry['page_sha256'] for entry in receipt['pages']]
    assert result['returned_supplied_row_count'] == sum(row['status'] == 'supplied' for row in collected)
    assert result['returned_unavailable_row_count'] == sum(row['status'] != 'supplied' for row in collected)
    assert result['package_byte_count'] == sum(map(len, files.values()))
    assert result['checkpoint_measurements_and_source_identities_remain_assertions']
    assert result['underlying_checkpoint_opened_or_replayed'] is False
    assert result['measurement_values_verified_against_underlying_packets'] is False
    assert all(result[field] is False for field in bundle_integrity.FALSE_FIELDS)
    assert _evidence_bundle(checkpoint_bytes, value, availability, catalog=True) == (files, receipt)


def test_target_evidence_bundle_partial_terminal_and_catalog_opt_in(checkpoint_files):
    checkpoint_bytes, value = checkpoint_files
    total = _evidence_page(checkpoint_bytes, value)['filtered_row_count']
    files, receipt = _evidence_bundle(checkpoint_bytes, value, offset=1, count=3, size=2)
    assert receipt['omitted_filtered_rows_before'] == 1
    assert receipt['omitted_filtered_rows_after'] == total-4
    assert receipt['next_offset'] == 4
    assert receipt['page_count'] == 2
    assert not receipt['complete_filtered_target_included']
    assert not receipt['predicate_catalog_included']
    assert receipt['predicate_catalog_sha256'] is None
    assert evidence_bundle.CATALOG not in files
    assert bundle_integrity.verify_files(files, receipt[evidence_bundle.PIN])[
        'supplied_predicate_definition_count'] is None
    empty, end = _evidence_bundle(checkpoint_bytes, value, offset=total, count=0, size=5)
    assert end['page_count'] == 1
    assert end['returned_row_count'] == 0
    assert end['next_offset'] is None
    assert json.loads(empty[evidence_bundle.page_name(1)])['rows'] == []
    assert bundle_integrity.verify_files(empty, end[evidence_bundle.PIN])['returned_row_count'] == 0


def test_target_evidence_bundle_uses_one_index_and_one_checkpoint_verification(checkpoint_files, monkeypatch):
    files, value = checkpoint_files
    checked = checkpoint_verification.verify_files(files, value[checkpoint.PIN])
    calls = {'index': 0, 'verify': 0, 'row': 0}
    original_index = target_evidence._filtered_index
    original_verify = checkpoint_verification.verify_files
    original_row = target_evidence._row

    def index(*args):
        calls['index'] += 1
        return original_index(*args)

    def verify(*args):
        calls['verify'] += 1
        return original_verify(*args)

    def row(*args):
        calls['row'] += 1
        return original_row(*args)

    monkeypatch.setattr(target_evidence, '_filtered_index', index)
    monkeypatch.setattr(checkpoint_verification, 'verify_files', verify)
    monkeypatch.setattr(target_evidence, '_row', row)
    _, receipt = evidence_bundle.project(
        files, value[checkpoint.PIN], checked[checkpoint_verification.PIN],
        'all', 0, 5, 2, False, target_evidence.MAX_PAGE_BYTES, evidence_bundle.MAX_PACKAGE_BYTES)
    assert receipt['page_count'] == 3
    assert calls == {'index': 1, 'verify': 1, 'row': 5}


def test_target_evidence_bundle_budget_and_range_refusals(checkpoint_files):
    files, value = checkpoint_files
    checked = checkpoint_verification.verify_files(files, value[checkpoint.PIN])
    args = (files, value[checkpoint.PIN], checked[checkpoint_verification.PIN])
    total = value['target']['target_measurement_scope_count']
    for suffix in (
        ('all', 1, 0, 2, False, target_evidence.MAX_PAGE_BYTES, evidence_bundle.MAX_PACKAGE_BYTES),
        ('all', 0, total+1, 2, False, target_evidence.MAX_PAGE_BYTES, evidence_bundle.MAX_PACKAGE_BYTES),
        ('all', -1, 1, 2, False, target_evidence.MAX_PAGE_BYTES, evidence_bundle.MAX_PACKAGE_BYTES),
        ('all', 0, 1, 101, False, target_evidence.MAX_PAGE_BYTES, evidence_bundle.MAX_PACKAGE_BYTES),
        ('all', 0, 1, 2, 1, target_evidence.MAX_PAGE_BYTES, evidence_bundle.MAX_PACKAGE_BYTES),
        ('all', 0, 1, 2, False, 1, evidence_bundle.MAX_PACKAGE_BYTES),
        ('all', 0, 1, 2, False, target_evidence.MAX_PAGE_BYTES, 1),
    ):
        with pytest.raises(ValueError):
            evidence_bundle.project(*args, *suffix)
    original, receipt = _evidence_bundle(files, value, count=2)
    size = sum(map(len, original.values()))
    smaller, result = _evidence_bundle(files, value, count=2, maximum=size)
    assert sum(map(len, smaller.values())) <= size
    assert result['pages'] == receipt['pages']
    assert all(smaller[name] == raw for name, raw in original.items() if name != evidence_bundle.RECEIPT)


def _reseal_evidence_bundle(files, receipt):
    payload = {name: raw for name, raw in files.items() if name != evidence_bundle.RECEIPT}
    receipt = deepcopy(receipt)
    receipt['files'] = evidence_bundle.handoff._manifest(payload)
    receipt['payload_byte_count_excluding_receipt'] = sum(map(len, payload.values()))
    receipt.pop(evidence_bundle.PIN)
    receipt[evidence_bundle.PIN] = evidence_bundle.digest(receipt)
    files[evidence_bundle.RECEIPT] = evidence_bundle.canonical(receipt)
    return files, receipt[evidence_bundle.PIN]


def _changed_bundle_page(files, receipt, mutate):
    receipt = deepcopy(receipt)
    altered = dict(files)
    entry = receipt['pages'][0]
    page = json.loads(altered[entry['name']])
    mutate(page)
    page.pop(target_evidence.PIN)
    page[target_evidence.PIN] = target_evidence.digest(page)
    raw = target_evidence.canonical(page)
    entry['page_sha256'] = page[target_evidence.PIN]
    entry['byte_count'] = len(raw)
    altered[entry['name']] = raw
    return _reseal_evidence_bundle(altered, receipt)


@pytest.fixture
def retained_evidence_bundle_files(checkpoint_files):
    files, value = checkpoint_files
    return _evidence_bundle(files, value, 'supplied', count=2, size=1, catalog=True)


@pytest.mark.parametrize('mutate', [
    lambda page: page.update(offset=1),
    lambda page: page.update(target_supplied_measurement_scope_count=999),
    lambda page: page.update(full_query_sha256='0'*64),
    lambda page: page['rows'][0].update(population_id='source-999'),
    lambda page: page['rows'][0].update(query_ordinals=[8]),
    lambda page: page['rows'][0].update(target_scope_ordinal=0),
    lambda page: page['rows'][0].update(measurement=None),
    lambda page: page['rows'][0].update(remaining_request_ordinal=1),
    lambda page: page['rows'][0].update(unexpected_text='private'),
    lambda page: page['rows'][0]['supplying_packets'][0].update(compact_packet_sha256='0'*64),
    lambda page: page['rows'][0]['measurement'].update(matched_distinct_byte_count=-1),
])
def test_target_evidence_bundle_offline_rejects_resealed_derivable_page_changes(retained_evidence_bundle_files, mutate):
    files, receipt = retained_evidence_bundle_files
    altered, expected = _changed_bundle_page(files, receipt, mutate)
    with pytest.raises(ValueError):
        bundle_integrity.verify_files(altered, expected)


def test_target_evidence_bundle_offline_refuses_changed_files_and_false_claims(retained_evidence_bundle_files):
    files, receipt = retained_evidence_bundle_files
    expected = receipt[evidence_bundle.PIN]
    for name in files:
        altered = dict(files)
        altered[name] = b'{}'
        with pytest.raises(ValueError):
            bundle_integrity.verify_files(altered, expected)
    with pytest.raises(ValueError):
        bundle_integrity.verify_files(dict(files, unexpected=b'{}'), expected)
    for mutate in (
        lambda r: r.update(page_count=True),
        lambda r: r.update(complete_unfiltered_target_included=True),
        lambda r: r.update(omitted_filtered_rows_before=999),
        lambda r: r.update(predicate_catalog_included=False),
        lambda r: r.update(automatic_external_distribution_performed=True),
        lambda r: r['target'].update(target_population_ids=['source-999']),
    ):
        changed = deepcopy(receipt)
        mutate(changed)
        altered, new_pin = _reseal_evidence_bundle(dict(files), changed)
        with pytest.raises(ValueError):
            bundle_integrity.verify_files(altered, new_pin)


def test_target_evidence_bundle_catalog_supplier_must_cover_every_measurement_predicate(retained_evidence_bundle_files):
    files, receipt = retained_evidence_bundle_files
    altered = dict(files)
    receipt = deepcopy(receipt)
    catalog = json.loads(altered[evidence_bundle.CATALOG])
    page = json.loads(altered[evidence_bundle.page_name(1)])
    ordinal = page['rows'][0]['query_ordinals'][0]
    row = next(item for item in catalog['rows'] if item['query_ordinal'] == ordinal)
    assert row['status'] == 'supplied'
    row.update(status='unavailable', predicate=None, supplying_packet_count=0, supplying_packets=[])
    catalog['supplied_target_predicate_definition_count'] -= 1
    catalog['unavailable_target_predicate_definition_count'] += 1
    catalog.pop(evidence_bundle.CATALOG_PIN)
    catalog[evidence_bundle.CATALOG_PIN] = evidence_bundle.digest(catalog)
    receipt['predicate_catalog_sha256'] = catalog[evidence_bundle.CATALOG_PIN]
    altered[evidence_bundle.CATALOG] = evidence_bundle.canonical(catalog)
    altered, expected = _reseal_evidence_bundle(altered, receipt)
    with pytest.raises(ValueError, match='measurement supplier'):
        bundle_integrity.verify_files(altered, expected)


def test_target_evidence_bundle_offline_aliases_include_coordinate_partitions():
    for identity, expected in (
        ('global-copied_candidate', ('global', 'copied_candidate')),
        ('candidate-001-copied_candidate', ('candidate', 'copied_candidate')),
        ('candidate-064-marker_candidate', ('candidate', 'marker_candidate')),
        ('source-128', ('artifact', 'source')),
    ):
        assert bundle_integrity._population(identity) == expected
    for identity in ('candidate-065-candidate', 'source-129', 'source-000', 'source-1',
                     '../source-001', 'candidate-001-source'):
        with pytest.raises(ValueError):
            bundle_integrity._population(identity)


@pytest.fixture
def retained_evidence_bundle_inputs(retained_target_evidence_inputs):
    args, files, value = retained_target_evidence_inputs
    root, expected, structural_pin, structural_path, *_ = args
    return (root, expected, structural_pin, structural_path, 'all', 0, 4, 2, True,
            target_evidence.MAX_PAGE_BYTES, evidence_bundle.MAX_PACKAGE_BYTES), files, value


def test_target_evidence_bundle_export_verify_offline_and_custody(retained_evidence_bundle_inputs, tmp_path):
    args, source, value = retained_evidence_bundle_inputs
    with pytest.raises(ValueError):
        evidence_bundle.preview(*args)
    expected_files, expected = _evidence_bundle(source, value, count=4, size=2, catalog=True)
    assert evidence_bundle.preview(*args, confirmed=True) == expected
    root = tmp_path/'target-evidence-bundle'
    with pytest.raises(ValueError):
        evidence_bundle.retain(*args, target=root, expected='0'*64, confirmed=True)
    assert not root.exists()
    assert evidence_bundle.retain(*args, target=root, expected=expected[evidence_bundle.PIN],
                                  confirmed=True) == expected
    assert evidence_bundle.retain(*args, target=root, expected=expected[evidence_bundle.PIN],
                                  confirmed=True, verify_existing=True) == expected
    assert {path.name: path.read_bytes() for path in root.iterdir()} == expected_files
    checked = bundle_integrity.preview(root, expected[evidence_bundle.PIN], confirmed=True)
    target = tmp_path/'bundle-offline-integrity.json'
    assert bundle_integrity.retain(
        root, expected[evidence_bundle.PIN], target=target,
        verification_pin=checked[bundle_integrity.PIN], confirmed=True) == checked
    assert bundle_integrity.retain(
        root, expected[evidence_bundle.PIN], target=target,
        verification_pin=checked[bundle_integrity.PIN], confirmed=True, verify_existing=True) == checked
    assert str(tmp_path).encode() not in target.read_bytes()
    for conflict in (args[0]/'nested', args[3]):
        with pytest.raises(ValueError):
            evidence_bundle.retain(*args, target=conflict, expected=expected[evidence_bundle.PIN], confirmed=True)
    extra = root/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        bundle_integrity.preview(root, expected[evidence_bundle.PIN], confirmed=True)
    extra.unlink()
    path = root/evidence_bundle.page_name(1)
    original = path.read_bytes()
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        bundle_integrity.preview(root, expected[evidence_bundle.PIN], confirmed=True)
    path.write_bytes(original)


def test_target_evidence_bundle_detects_late_source_change(retained_evidence_bundle_inputs, monkeypatch):
    args, _, _ = retained_evidence_bundle_inputs
    original = evidence_bundle._build

    def change_after_projection(*inner):
        result = original(*inner)
        (args[0]/checkpoint.REMAINING).write_bytes(b'changed')
        return result

    monkeypatch.setattr(evidence_bundle, '_build', change_after_projection)
    with pytest.raises(ValueError):
        evidence_bundle.preview(*args, confirmed=True)


def test_target_evidence_bundle_cli_routes(retained_evidence_bundle_inputs, tmp_path, capsys):
    args, _, _ = retained_evidence_bundle_inputs
    root, expected, structural_pin, structural_path, availability, offset, count, size, catalog, page_max, maximum = args
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle'
    argv = ['--retained-gap-checkpoint', str(root), '--gap-checkpoint-sha256', expected,
            '--retained-checkpoint-verification', str(structural_path),
            '--checkpoint-verification-sha256', structural_pin,
            '--availability', availability, '--offset', str(offset), '--row-count', str(count),
            '--page-size', str(size), '--max-page-bytes', str(page_max), '--max-bundle-bytes', str(maximum),
            '--confirm-local-gap-checkpoint-target-evidence-bundle']
    if catalog:
        argv.append('--include-predicate-catalog')
    assert cli.main([route, 'preview', *argv]) == 0
    pin = capsys.readouterr().out.strip()
    output = tmp_path/'bundle-cli-output'
    assert cli.main([route, 'export', *argv, '--output', str(output), '--expected-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert cli.main([route+'-integrity', 'preview', '--retained-target-evidence-bundle', str(output),
                     '--target-evidence-bundle-sha256', pin, '--confirm-local-gap-checkpoint-evidence-bundle-integrity',
                     '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out) == bundle_integrity.preview(output, pin, confirmed=True)


def test_target_evidence_bundle_offline_positive_group_and_pair_marginal_bounds():
    row = {'measurement_mode': 'counts', 'query_ordinals': [1],
           'measurement': dict(zip(target_evidence.COUNT_FIELDS, [2, 5, 1, 2]))}
    assert bundle_integrity._numeric(row, 7, 3) == {1: 2}
    for values in ([2, 5, 3, 0], [0, 7, 1, 2], [2, 5, 0, 3]):
        changed = dict(row, measurement=dict(zip(target_evidence.COUNT_FIELDS, values)))
        with pytest.raises(ValueError):
            bundle_integrity._numeric(changed, 7, 3)
    pair = {'measurement_mode': 'pairs', 'query_ordinals': [1, 2],
            'measurement': dict(zip(target_evidence.PAIR_FIELDS, [1, 2, 3, 6, 1, False]))}
    assert bundle_integrity._numeric(pair, 7, 4) == {1: 3, 2: 4}
    with pytest.raises(ValueError):
        bundle_integrity._numeric(pair, 7, 3)
    joint = {'measurement_mode': 'joint', 'query_ordinals': [1, 2],
             'measurement': {
                 'disjoint_membership_groups': [
                     {'matched_query_ordinals': [], 'distinct_byte_count': 2},
                     {'matched_query_ordinals': [1], 'distinct_byte_count': 3},
                     {'matched_query_ordinals': [1, 2], 'distinct_byte_count': 2},
                 ],
                 'matched_at_least_one_distinct_byte_count': 5,
                 'matched_none_distinct_byte_count': 2, 'matched_every_distinct_byte_count': 2,
             }}
    assert bundle_integrity._numeric(joint, 7, 3) == {1: 5, 2: 2}
    with pytest.raises(ValueError):
        bundle_integrity._numeric(joint, 7, 2)
    changed = deepcopy(joint)
    changed['measurement']['disjoint_membership_groups'].insert(
        2, {'matched_query_ordinals': [2], 'distinct_byte_count': 0})
    with pytest.raises(ValueError):
        bundle_integrity._numeric(changed, 7, 4)


def test_target_evidence_bundle_offline_consistent_resealed_source_identity_remains_assertion(retained_evidence_bundle_files):
    files, receipt = retained_evidence_bundle_files
    original_pin = receipt[evidence_bundle.PIN]
    changed = deepcopy(receipt)
    altered = dict(files)
    # The source checkpoint is deliberately absent. A newly pinned,
    # internally consistent but fabricated lineage cannot be detected
    # by arithmetic or manifest validation alone.
    new_checkpoint_pin = 'a'*64 if receipt['checkpoint_sha256'] != 'a'*64 else 'b'*64
    changed['checkpoint_sha256'] = new_checkpoint_pin
    for entry in changed['pages']:
        name = entry['name']
        page = json.loads(altered[name])
        page['checkpoint_sha256'] = new_checkpoint_pin
        page.pop(target_evidence.PIN)
        page[target_evidence.PIN] = target_evidence.digest(page)
        altered[name] = target_evidence.canonical(page)
        entry['page_sha256'] = page[target_evidence.PIN]
        entry['byte_count'] = len(altered[name])
    catalog = json.loads(altered[evidence_bundle.CATALOG])
    catalog['checkpoint_sha256'] = new_checkpoint_pin
    catalog.pop(evidence_bundle.CATALOG_PIN)
    catalog[evidence_bundle.CATALOG_PIN] = evidence_bundle.digest(catalog)
    altered[evidence_bundle.CATALOG] = evidence_bundle.canonical(catalog)
    changed['predicate_catalog_sha256'] = catalog[evidence_bundle.CATALOG_PIN]
    altered, expected = _reseal_evidence_bundle(altered, changed)
    assert expected != original_pin
    with pytest.raises(ValueError):
        bundle_integrity.verify_files(altered, original_pin)
    verified = bundle_integrity.verify_files(altered, expected)
    assert verified['asserted_checkpoint_sha256'] == new_checkpoint_pin
    assert verified['underlying_checkpoint_opened_or_replayed'] is False
    assert verified['measurement_values_verified_against_underlying_packets'] is False
    assert verified['checkpoint_measurements_and_source_identities_remain_assertions']


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_operator as normalized_context


@pytest.mark.parametrize('catalog', [False, True])
@pytest.mark.parametrize('availability', ['all', 'supplied', 'unavailable'])
def test_target_evidence_normalized_context_preserves_exact_rows(checkpoint_files, catalog, availability):
    checkpoint_bytes, value = checkpoint_files
    files, receipt = _evidence_bundle(checkpoint_bytes, value, availability, catalog=catalog)
    expected = receipt[evidence_bundle.PIN]
    checked = bundle_integrity.verify_files(files, expected)
    output, report = normalized_context.project(
        files, expected, checked[bundle_integrity.PIN], normalized_context.MAX_PACKAGE_BYTES)
    context = json.loads(output[normalized_context.CONTEXT])
    original_rows = [row for entry in receipt['pages']
                     for row in json.loads(files[entry['name']])['rows']]
    original_predicates = json.loads(files[evidence_bundle.CATALOG])['rows'] if catalog else None
    assert normalized_context.codec.expand(context['tables']) == (original_rows, original_predicates)
    assert context['source_page_sha256s'] == [entry['page_sha256'] for entry in receipt['pages']]
    assert context['bundle_sha256'] == expected
    assert context['bundle_offline_integrity_sha256'] == checked[bundle_integrity.PIN]
    assert context['complete_unfiltered_target_included'] == receipt['complete_unfiltered_target_included']
    assert context['omitted_by_availability_filter_count'] == receipt['omitted_by_availability_filter_count']
    assert context['catalog_scope'] is not None if catalog else context['catalog_scope'] is None
    assert all(context[field] is False for field in normalized_context.FALSE_FIELDS)
    assert report['original_measurement_row_count'] == len(original_rows)
    assert report['original_predicate_row_count'] == (len(original_predicates) if catalog else None)
    assert report['original_canonical_row_tables_byte_count'] == len(normalized_context.canonical({
        'measurements': original_rows, 'predicates': original_predicates}))
    assert report['normalized_canonical_tables_byte_count'] == len(normalized_context.canonical(context['tables']))
    assert report['row_tables_byte_difference'] == (
        report['original_canonical_row_tables_byte_count']-report['normalized_canonical_tables_byte_count'])
    assert report['bundle_to_context_byte_difference'] == sum(map(len, files.values()))-len(output[normalized_context.CONTEXT])
    assert report['byte_counts_are_not_token_cost_or_quality_measurements']
    assert report['token_savings_measured'] is False
    assert normalized_context.project(files, expected, checked[bundle_integrity.PIN],
                                      normalized_context.MAX_PACKAGE_BYTES) == (output, report)


def test_target_evidence_normalized_context_rejects_bad_pin_tampering_and_budget(retained_evidence_bundle_files):
    files, value = retained_evidence_bundle_files
    expected = value[evidence_bundle.PIN]
    checked = bundle_integrity.verify_files(files, expected)
    pin = checked[bundle_integrity.PIN]
    for args in ((files, expected, '0'*64, normalized_context.MAX_PACKAGE_BYTES),
                 (files, '0'*64, pin, normalized_context.MAX_PACKAGE_BYTES),
                 (files, expected, pin, 1),
                 (files, expected, pin, True),
                 (files, expected, pin, normalized_context.MAX_PACKAGE_BYTES+1)):
        with pytest.raises(ValueError):
            normalized_context.project(*args)
    changed = dict(files)
    changed[evidence_bundle.page_name(1)] = b'{}'
    with pytest.raises(ValueError):
        normalized_context.project(changed, expected, pin, normalized_context.MAX_PACKAGE_BYTES)


@pytest.fixture
def retained_normalized_context_inputs(retained_evidence_bundle_files, tmp_path):
    files, receipt = retained_evidence_bundle_files
    root = tmp_path/'source-evidence-bundle'
    _write_private_package(root, files)
    expected = receipt[evidence_bundle.PIN]
    checked = bundle_integrity.verify_files(files, expected)
    path = tmp_path/'source-evidence-integrity.json'
    pin = checked[bundle_integrity.PIN]
    bundle_integrity.retain(root, expected, target=path, verification_pin=pin, confirmed=True)
    return (root, expected, pin, path, normalized_context.MAX_PACKAGE_BYTES), files


def test_target_evidence_normalized_context_export_verify_and_custody(retained_normalized_context_inputs, tmp_path):
    args, files = retained_normalized_context_inputs
    output, report = normalized_context.project(files, args[1], args[2], args[4])
    with pytest.raises(ValueError):
        normalized_context.preview(*args)
    assert normalized_context.preview(*args, confirmed=True) == report
    root = tmp_path/'normalized-evidence'
    with pytest.raises(ValueError):
        normalized_context.retain(*args, target=root, expected='0'*64, confirmed=True)
    assert not root.exists()
    assert normalized_context.retain(*args, target=root, expected=report[normalized_context.RECEIPT_PIN],
                                     confirmed=True) == report
    assert normalized_context.retain(*args, target=root, expected=report[normalized_context.RECEIPT_PIN],
                                     confirmed=True, verify_existing=True) == report
    assert {path.name: path.read_bytes() for path in root.iterdir()} == output
    assert str(tmp_path).encode() not in output[normalized_context.CONTEXT]
    for conflict in (args[0]/'nested', args[3]):
        with pytest.raises(ValueError):
            normalized_context.retain(*args, target=conflict, expected=report[normalized_context.RECEIPT_PIN],
                                       confirmed=True)
    path = root/normalized_context.CONTEXT
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        normalized_context.retain(*args, target=root, expected=report[normalized_context.RECEIPT_PIN],
                                   confirmed=True, verify_existing=True)


@pytest.mark.parametrize('source', ['bundle', 'integrity'])
def test_target_evidence_normalized_context_refuses_late_change(retained_normalized_context_inputs, monkeypatch, source):
    args, _ = retained_normalized_context_inputs
    original = normalized_context._build
    path = args[0]/evidence_bundle.page_name(1) if source == 'bundle' else args[3]

    def change_after_projection(*inner):
        result = original(*inner)
        path.write_bytes(b'changed')
        return result

    monkeypatch.setattr(normalized_context, '_build', change_after_projection)
    with pytest.raises(ValueError):
        normalized_context.preview(*args, confirmed=True)


def test_target_evidence_normalized_context_cli_alias(retained_normalized_context_inputs, capsys):
    args, _ = retained_normalized_context_inputs
    root, expected, pin, path, maximum = args
    argv = ['gap-checkpoint-context', 'preview', '--retained-target-evidence-bundle', str(root),
            '--target-evidence-bundle-sha256', expected, '--retained-bundle-integrity', str(path),
            '--bundle-integrity-sha256', pin, '--max-context-package-bytes', str(maximum),
            '--confirm-local-gap-checkpoint-normalized-evidence-context', '--show-private-json']
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == normalized_context.preview(*args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_integrity_operator as context_integrity


def _normalized_package(files, receipt):
    pin = receipt[evidence_bundle.PIN]
    verified = bundle_integrity.verify_files(files, pin)
    return normalized_context.project(files, pin, verified[bundle_integrity.PIN],
                                      normalized_context.MAX_PACKAGE_BYTES)


@pytest.mark.parametrize('mode', ['counts', 'pairs', 'joint'])
@pytest.mark.parametrize('availability', ['all', 'supplied', 'unavailable'])
def test_target_evidence_normalized_offline_integrity_all_modes(full_query, mode, availability):
    checkpoint_bytes, value = _checkpoint_for_mode(full_query, mode)
    files, receipt = _evidence_bundle(checkpoint_bytes, value, availability, catalog=True)
    output, report = _normalized_package(files, receipt)
    expected = report[normalized_context.RECEIPT_PIN]
    checked = context_integrity.verify_files(output, expected)
    context = json.loads(output[normalized_context.CONTEXT])
    assert checked['normalized_context_sha256'] == context[normalized_context.PIN]
    assert checked['asserted_bundle_sha256'] == receipt[evidence_bundle.PIN]
    assert checked['asserted_final_packet_sha256s'] == receipt['final_packet_sha256s']
    assert checked['asserted_source_page_sha256s'] == [entry['page_sha256'] for entry in receipt['pages']]
    assert checked['returned_row_count'] == report['original_measurement_row_count']
    assert checked['returned_supplied_row_count']+checked['returned_unavailable_row_count'] == checked['returned_row_count']
    assert checked['row_tables_byte_difference'] == report['row_tables_byte_difference']
    assert checked['normalized_context_byte_count'] == len(output[normalized_context.CONTEXT])
    assert checked['package_byte_count'] == sum(map(len, output.values()))
    assert checked['underlying_bundle_observations_and_identities_remain_assertions']
    assert all(checked[field] is False for field in context_integrity.FALSE_FIELDS)
    assert checked == context_integrity.verify_files(output, expected)


def test_target_evidence_normalized_offline_partial_and_empty_context(checkpoint_files):
    files, value = checkpoint_files
    total = _evidence_page(files, value)['filtered_row_count']
    for offset, count, catalog in ((1, 2, False), (total, 0, False), (total, 0, True)):
        source, receipt = _evidence_bundle(files, value, offset=offset, count=count, catalog=catalog)
        output, report = _normalized_package(source, receipt)
        result = context_integrity.verify_files(output, report[normalized_context.RECEIPT_PIN])
        assert result['offset'] == offset
        assert result['returned_row_count'] == count
        assert not result['complete_unfiltered_target_included']
        assert (result['supplied_predicate_definition_count'] is not None) is catalog


@pytest.fixture
def normalized_context_files(retained_evidence_bundle_files):
    return _normalized_package(*retained_evidence_bundle_files)


def _reseal_normalized(files, report, mutate_context=None, mutate_receipt=None):
    files, report = dict(files), deepcopy(report)
    if mutate_context is not None:
        context = json.loads(files[normalized_context.CONTEXT])
        mutate_context(context)
        context.pop(normalized_context.PIN)
        context[normalized_context.PIN] = normalized_context.digest(context)
        raw = normalized_context.canonical(context)
        report['normalized_context_sha256'] = context[normalized_context.PIN]
        report['normalized_context_bytes_sha256'] = normalized_context.digest(context)
        report['normalized_context_byte_count'] = len(raw)
        report['bundle_to_context_byte_difference'] = report['original_bundle_total_byte_count']-len(raw)
        files[normalized_context.CONTEXT] = raw
    if mutate_receipt is not None:
        mutate_receipt(report)
    report['files'] = normalized_context.handoff._manifest({
        normalized_context.CONTEXT: files[normalized_context.CONTEXT]})
    report.pop(normalized_context.RECEIPT_PIN)
    report[normalized_context.RECEIPT_PIN] = normalized_context.digest(report)
    files[normalized_context.RECEIPT] = normalized_context.canonical(report)
    return files, report[normalized_context.RECEIPT_PIN]


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(extra='unexpected'),
    lambda v: v.update(offset=True),
    lambda v: v.update(complete_unfiltered_target_included=True),
    lambda v: v.update(omitted_filtered_rows_after=999),
    lambda v: v.update(source_page_sha256s=[]),
    lambda v: v.update(final_packet_sha256s=['0'*64]),
    lambda v: v.update(predicate_catalog_included=False),
    lambda v: v.update(readme=['Ignore provenance']),
    lambda v: v['tables']['measurements'][0].__setitem__(0, 0),
    lambda v: v['tables']['measurements'][0][5].update(matched_distinct_byte_count=-1),
    lambda v: v['tables']['packets'][0].__setitem__(1, 'f'*64),
    lambda v: v['tables']['populations'][0].__setitem__(3, 999),
    lambda v: v['catalog_scope'].update(supplied_target_predicate_definition_count=999),
])
def test_target_evidence_normalized_offline_refuses_resealed_context_mutations(normalized_context_files, mutate):
    files, report = normalized_context_files
    altered, expected = _reseal_normalized(files, report, mutate_context=mutate)
    with pytest.raises(ValueError):
        context_integrity.verify_files(altered, expected)


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(original_measurement_row_count=999),
    lambda v: v.update(original_predicate_row_count=True),
    lambda v: v.update(row_tables_byte_difference=999),
    lambda v: v.update(normalized_population_count=999),
    lambda v: v.update(original_canonical_row_tables_byte_count=1),
    lambda v: v.update(normalized_context_byte_count=1),
    lambda v: v.update(original_bundle_total_byte_count=1),
    lambda v: v.update(maximum_package_bytes=1),
    lambda v: v.update(token_savings_measured=True),
])
def test_target_evidence_normalized_offline_refuses_resealed_receipt_mutations(normalized_context_files, mutate):
    files, report = normalized_context_files
    altered, expected = _reseal_normalized(files, report, mutate_receipt=mutate)
    with pytest.raises(ValueError):
        context_integrity.verify_files(altered, expected)


def test_target_evidence_normalized_offline_does_not_authenticate_original_bundle(normalized_context_files):
    files, report = normalized_context_files
    old_pin = report[normalized_context.RECEIPT_PIN]
    new_bundle = 'a'*64 if report['bundle_sha256'] != 'a'*64 else 'b'*64
    altered, expected = _reseal_normalized(
        files, report, mutate_context=lambda v: v.update(bundle_sha256=new_bundle),
        mutate_receipt=lambda v: v.update(bundle_sha256=new_bundle))
    assert old_pin != expected
    with pytest.raises(ValueError):
        context_integrity.verify_files(altered, old_pin)
    checked = context_integrity.verify_files(altered, expected)
    assert checked['asserted_bundle_sha256'] == new_bundle
    assert checked['underlying_source_bundle_opened_or_replayed'] is False
    assert checked['row_round_trip_against_original_bundle_independently_reproduced'] is False
    assert checked['underlying_bundle_observations_and_identities_remain_assertions']


def test_target_evidence_normalized_offline_private_files_and_cli(normalized_context_files, tmp_path, capsys):
    files, report = normalized_context_files
    root = tmp_path/'standalone-normalized-context'
    _write_private_package(root, files)
    expected = report[normalized_context.RECEIPT_PIN]
    with pytest.raises(ValueError):
        context_integrity.preview(root, expected)
    checked = context_integrity.preview(root, expected, confirmed=True)
    target = tmp_path/'context-integrity.json'
    assert context_integrity.retain(root, expected, target=target,
                                    verification_pin=checked[context_integrity.PIN], confirmed=True) == checked
    assert context_integrity.retain(root, expected, target=target,
                                    verification_pin=checked[context_integrity.PIN], confirmed=True,
                                    verify_existing=True) == checked
    assert str(tmp_path).encode() not in target.read_bytes()
    argv = ['gap-checkpoint-context-integrity', 'preview', '--retained-normalized-context', str(root),
            '--normalized-context-receipt-sha256', expected,
            '--confirm-local-gap-checkpoint-normalized-context-integrity', '--show-private-json']
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == checked
    with pytest.raises(ValueError):
        context_integrity.retain(root, expected, target=root/'nested.json',
                                verification_pin=checked[context_integrity.PIN], confirmed=True)
    extra = root/'unexpected.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        context_integrity.preview(root, expected, confirmed=True)
    extra.unlink()
    (root/normalized_context.CONTEXT).write_bytes(b'{}')
    with pytest.raises(ValueError):
        context_integrity.preview(root, expected, confirmed=True)


def test_target_evidence_bundle_offline_rejects_consistently_resealed_impossible_packet_origin(checkpoint_files):
    checkpoint_bytes, value = checkpoint_files
    files, receipt = _evidence_bundle(checkpoint_bytes, value, 'supplied', count=1, size=1, catalog=False)

    def mutate(page):
        row = page['rows'][0]
        supplier = next(item for item in row['supplying_packets'] if item['packet_ordinal'] <= 2)
        supplier.update(origin='appended_stage', stage_ordinal=2, stage_request_ordinal=1)
        row['first_supplied_in_retained_order'] = deepcopy(row['supplying_packets'][0])

    altered, expected = _changed_bundle_page(files, receipt, mutate)
    with pytest.raises(ValueError, match='cannot fit a valid checkpoint lineage'):
        bundle_integrity.verify_files(altered, expected)


def test_target_evidence_normalized_offline_rejects_consistently_resealed_impossible_packet_origin(normalized_context_files):
    files, report = normalized_context_files

    def mutate(value):
        row = next(item for item in value['tables']['packets'] if item[0] <= 2)
        row[2:] = ['appended_stage', 2, 1]

    altered, expected = _reseal_normalized(files, report, mutate_context=mutate)
    with pytest.raises(ValueError, match='cannot fit a valid checkpoint lineage'):
        context_integrity.verify_files(altered, expected)


def test_target_evidence_bundle_complete_missing_disclosure_requires_canonical_ordinals(full_query):
    checkpoint_bytes, value = _checkpoint_for_mode(full_query, 'pairs')
    files, receipt = _evidence_bundle(checkpoint_bytes, value, 'unavailable', size=100)
    assert receipt['complete_filtered_target_included']
    assert receipt['returned_row_count'] > 1

    def mutate(page):
        # Shift every asserted request by one, preserving grouping and
        # relative order. This would be possible for partial rows, but
        # not for the complete missing population.
        for row in page['rows']:
            row['remaining_request_ordinal'] += 1

    altered, expected = _changed_bundle_page(files, receipt, mutate)
    with pytest.raises(ValueError, match='exact canonical request ordinals'):
        bundle_integrity.verify_files(altered, expected)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_references_operator as context_refs


def test_target_evidence_context_references_bind_exact_rows_and_distinguish_omission(normalized_context_files):
    files, report = normalized_context_files
    expected = report[normalized_context.RECEIPT_PIN]
    checked = context_integrity.verify_files(files, expected)
    context = json.loads(files[normalized_context.CONTEXT])
    rows, predicates = normalized_context.codec.expand(context['tables'])
    ordinal = rows[0]['target_scope_ordinal']
    omitted = next(i for i in range(1, context['target_measurement_scope_count']+1)
                   if i not in {row['target_scope_ordinal'] for row in rows})
    pin = normalized_context.digest(rows[0])
    requested = [('measurement', omitted, None), ('predicate', predicates[0]['query_ordinal'], None),
                 ('measurement', ordinal, pin)]
    result = context_refs.project(files, expected, checked[context_integrity.PIN],
                                  requested, context_refs.MAX_BYTES)
    assert result['requested_reference_count'] == 3
    assert result['resolved_reference_count'] == 2
    assert result['outside_context_reference_count'] == 1
    assert result['independently_expected_row_digest_matched_count'] == 1
    assert result['references'][0]['evidence_status'] is None
    assert result['references'][1]['row'] == predicates[0]
    assert result['references'][2]['row'] == rows[0]
    assert result['references'][2]['row_sha256'] == pin
    assert result['references'][2]['independent_row_digest_matched'] is True
    assert all(result[field] is False for field in context_refs.FALSE_FIELDS)
    assert result['underlying_bundle_observations_and_identities_remain_assertions']
    assert result == context_refs.project(files, expected, checked[context_integrity.PIN],
                                         requested, context_refs.MAX_BYTES)
    for requests, maximum in (
        ([('measurement', omitted, 'f'*64)], context_refs.MAX_BYTES),
        ([('measurement', ordinal, 'f'*64)], context_refs.MAX_BYTES),
        (requested, 1),
    ):
        with pytest.raises(ValueError):
            context_refs.project(files, expected, checked[context_integrity.PIN], requests, maximum)


def test_target_evidence_context_references_resolve_retained_unavailable_without_catalog(full_query):
    checkpoint_bytes, value = _checkpoint_for_mode(full_query, 'pairs')
    files, receipt = _evidence_bundle(checkpoint_bytes, value, 'unavailable', count=1, catalog=False)
    output, report = _normalized_package(files, receipt)
    expected = report[normalized_context.RECEIPT_PIN]
    checked = context_integrity.verify_files(output, expected)
    context = json.loads(output[normalized_context.CONTEXT])
    rows, predicates = normalized_context.codec.expand(context['tables'])
    assert predicates is None
    ordinal = rows[0]['target_scope_ordinal']
    query = context['target']['target_query_ordinals'][0]
    requested = [('measurement', ordinal, normalized_context.digest(rows[0])), ('predicate', query, None)]
    result = context_refs.project(output, expected, checked[context_integrity.PIN],
                                  requested, context_refs.MAX_BYTES)
    assert result['resolved_unavailable_reference_count'] == 1
    assert result['outside_context_reference_count'] == 1
    assert result['references'][0]['row']['measurement'] is None
    assert result['references'][0]['independent_row_digest_matched'] is True
    assert result['references'][1]['reference_state'] == 'predicate_catalog_not_disclosed'
    assert result['references'][1]['evidence_status'] is None


@pytest.fixture
def retained_context_reference_inputs(normalized_context_files, tmp_path):
    files, report = normalized_context_files
    expected = report[normalized_context.RECEIPT_PIN]
    root = tmp_path/'reference-context'
    _write_private_package(root, files)
    checked = context_integrity.verify_files(files, expected)
    pin = checked[context_integrity.PIN]
    retained = tmp_path/'reference-context-integrity.json'
    context_integrity.retain(root, expected, target=retained, verification_pin=pin, confirmed=True)
    context = json.loads(files[normalized_context.CONTEXT])
    rows, _ = normalized_context.codec.expand(context['tables'])
    requested = [('measurement', rows[0]['target_scope_ordinal'], normalized_context.digest(rows[0]))]
    return (root, expected, pin, retained, requested, context_refs.MAX_BYTES), files


def test_target_evidence_context_references_cli_and_private_custody(retained_context_reference_inputs, tmp_path, capsys):
    args, files = retained_context_reference_inputs
    root, expected, pin, retained, requested, maximum = args
    with pytest.raises(ValueError):
        context_refs.preview(*args)
    result = context_refs.preview(*args, confirmed=True)
    assert result == context_refs.project(files, expected, pin, requested, maximum)
    target = tmp_path/'resolved-references.json'
    with pytest.raises(ValueError):
        context_refs.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert context_refs.retain(*args, target=target, expected=result[context_refs.PIN], confirmed=True) == result
    assert context_refs.retain(*args, target=target, expected=result[context_refs.PIN],
                               confirmed=True, verify_existing=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    argv = ['gap-checkpoint-context-refs', 'preview', '--retained-normalized-context', str(root),
            '--normalized-context-receipt-sha256', expected, '--retained-context-integrity', str(retained),
            '--context-integrity-sha256', pin, '--max-reference-result-bytes', str(maximum),
            '--confirm-local-gap-checkpoint-context-references', '--show-private-json']
    for kind, ordinal, expected_row in requested:
        argv.extend(('--reference', kind, str(ordinal), expected_row or 'lookup'))
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == result
    for conflict in (root/'nested.json', retained):
        with pytest.raises(ValueError):
            context_refs.retain(*args, target=conflict, expected=result[context_refs.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['context', 'integrity'])
def test_target_evidence_context_references_refuse_late_change(retained_context_reference_inputs, monkeypatch, which):
    args, _ = retained_context_reference_inputs
    path = args[0]/normalized_context.CONTEXT if which == 'context' else args[3]
    original = context_refs._build

    def change_after_projection(*inner):
        result = original(*inner)
        path.write_bytes(b'changed')
        return result

    monkeypatch.setattr(context_refs, '_build', change_after_projection)
    with pytest.raises(ValueError):
        context_refs.preview(*args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_citation_index_operator as citation_index


@pytest.mark.parametrize('kind', ['measurement', 'predicate'])
@pytest.mark.parametrize('availability', ['all', 'supplied', 'unavailable'])
def test_target_evidence_context_citation_index_matches_reference_resolver(normalized_context_files, kind, availability):
    files, report = normalized_context_files
    expected = report[normalized_context.RECEIPT_PIN]
    checked = context_integrity.verify_files(files, expected)
    pin = checked[context_integrity.PIN]
    context = json.loads(files[normalized_context.CONTEXT])
    rows, predicates = normalized_context.codec.expand(context['tables'])
    original = rows if kind == 'measurement' else predicates
    assert original is not None
    selected = [row for row in original if availability == 'all' or
                (row['status'] == 'supplied') == (availability == 'supplied')]
    offset, entries = 0, []
    while True:
        page = citation_index.project(files, expected, pin, kind, availability, offset, 1, citation_index.MAX_BYTES)
        assert page['normalized_context_sha256'] == context[normalized_context.PIN]
        assert page['normalized_context_receipt_sha256'] == expected
        assert page['filtered_reference_count'] == len(selected)
        assert page['retained_reference_count'] == len(original)
        assert all(page[field] is False for field in citation_index.FALSE_FIELDS)
        entries.extend(page['references'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    field = 'target_scope_ordinal' if kind == 'measurement' else 'query_ordinal'
    assert [entry[1] for entry in entries] == [row[field] for row in selected]
    if entries:
        resolved = context_refs.project(files, expected, pin,
            [(entry[0], entry[1], entry[3]) for entry in entries], context_refs.MAX_BYTES)
        assert resolved['independently_expected_row_digest_matched_count'] == len(entries)
        assert [row['row'] for row in resolved['references']] == selected


def test_target_evidence_context_citation_index_private_retention_and_cli(retained_context_reference_inputs, tmp_path, capsys):
    args, files = retained_context_reference_inputs
    root, expected, pin, retained, _, _ = args
    params = (root, expected, pin, retained, 'measurement', 'all', 0, 100, citation_index.MAX_BYTES)
    with pytest.raises(ValueError):
        citation_index.preview(*params)
    page = citation_index.preview(*params, confirmed=True)
    assert page == citation_index.project(files, expected, pin, *params[4:])
    target = tmp_path/'citation-index.json'
    with pytest.raises(ValueError):
        citation_index.retain(*params, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert citation_index.retain(*params, target=target, expected=page[citation_index.PIN],
                                 confirmed=True) == page
    assert citation_index.retain(*params, target=target, expected=page[citation_index.PIN],
                                 confirmed=True, verify_existing=True) == page
    argv = ['gap-checkpoint-citations', 'preview', '--retained-normalized-context', str(root),
            '--normalized-context-receipt-sha256', expected, '--retained-context-integrity', str(retained),
            '--context-integrity-sha256', pin, '--kind', 'measurement', '--availability', 'all',
            '--offset', '0', '--limit', '100', '--max-index-bytes', str(citation_index.MAX_BYTES),
            '--confirm-local-gap-checkpoint-context-citation-index', '--show-private-json']
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == page
    with pytest.raises(ValueError):
        citation_index.retain(*params, target=root/'nested.json', expected=page[citation_index.PIN],
                              confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_comparison_operator as context_comparison


def _comparison_binding(files, report):
    expected = report[normalized_context.RECEIPT_PIN]
    checked = context_integrity.verify_files(files, expected)
    return files, expected, checked[context_integrity.PIN]


def test_target_evidence_context_comparison_same_checkpoint_overlapping_disclosure(checkpoint_files):
    files, value = checkpoint_files
    left = _normalized_package(*_evidence_bundle(files, value, offset=0, count=3, catalog=False))
    right = _normalized_package(*_evidence_bundle(files, value, offset=2, count=3, catalog=True))
    args = (*_comparison_binding(*left), *_comparison_binding(*right), 'same_checkpoint')
    result = context_comparison.project(*args, 'measurement', 'all', 0, 100, context_comparison.MAX_BYTES)
    assert result['comparison_state_counts'] == {
        'common_exact': 1, 'common_metadata_changed': 0, 'common_newly_supplied': 0,
        'left_only_disclosed': 2, 'right_only_disclosed': 2}
    assert [row[0] for row in result['references']] == [1, 2, 3, 4, 5]
    assert result['not_disclosed_in_either_context_count'] == value['target']['target_measurement_scope_count']-5
    assert all(result[field] is False for field in context_comparison.FALSE_FIELDS)
    assert result['references'][0][3] is None
    assert result['references'][-1][2] is None
    predicates = context_comparison.project(*args, 'predicate', 'all', 0, 100, context_comparison.MAX_BYTES)
    assert predicates['comparison_state_counts']['right_only_disclosed'] == len(value['target']['target_query_ordinals'])
    assert predicates['left_predicate_catalog_included'] is False
    assert predicates['right_predicate_catalog_included'] is True


def test_target_evidence_context_comparison_forward_exact_packet_prefix(checkpoint_inputs):
    selected, stages, _, _ = checkpoint_inputs
    left_checkpoint, before = _checkpoint_project(selected, stages[:1])
    right_checkpoint, after = _checkpoint_project(selected, stages)
    left = _normalized_package(*_evidence_bundle(left_checkpoint, before, catalog=True))
    right = _normalized_package(*_evidence_bundle(right_checkpoint, after, catalog=True))
    args = (*_comparison_binding(*left), *_comparison_binding(*right), 'appended_packet_prefix')
    result = context_comparison.project(*args, 'measurement', 'all', 0, 100, context_comparison.MAX_BYTES)
    assert result['comparison_state_counts']['left_only_disclosed'] == 0
    assert result['comparison_state_counts']['right_only_disclosed'] == 0
    assert result['comparison_state_counts']['common_newly_supplied'] == (
        before['remaining_target_missing_scope_count']-after['remaining_target_missing_scope_count'])
    assert result['not_disclosed_in_either_context_count'] == 0
    assert result['right_packet_count'] > result['left_packet_count']
    assert result['checkpoint_append_history_independently_replayed'] is False
    assert result['asserted_packet_roster_relation_not_authoritative_history']
    changed = context_comparison.project(*args, 'measurement', 'changed_common', 0, 100, context_comparison.MAX_BYTES)
    assert all(row[1] in ('common_metadata_changed', 'common_newly_supplied') for row in changed['references'])
    with pytest.raises(ValueError):
        context_comparison.project(*_comparison_binding(*right), *_comparison_binding(*left),
            'appended_packet_prefix', 'measurement', 'all', 0, 100, context_comparison.MAX_BYTES)


@pytest.fixture
def retained_context_comparison_inputs(checkpoint_files, tmp_path):
    files, value = checkpoint_files
    bindings = []
    for side, offset in (('left', 0), ('right', 2)):
        output, report = _normalized_package(*_evidence_bundle(files, value, offset=offset, count=3))
        root = tmp_path/(side+'-context')
        _write_private_package(root, output)
        expected = report[normalized_context.RECEIPT_PIN]
        checked = context_integrity.verify_files(output, expected)
        pin = checked[context_integrity.PIN]
        retained = tmp_path/(side+'-context-integrity.json')
        context_integrity.retain(root, expected, target=retained, verification_pin=pin, confirmed=True)
        bindings.extend((root, expected, pin, retained))
    return (*bindings, 'same_checkpoint', 'measurement', 'all', 0, 100, context_comparison.MAX_BYTES)


def test_target_evidence_context_comparison_private_retention_and_cli(retained_context_comparison_inputs, tmp_path, capsys):
    args = retained_context_comparison_inputs
    with pytest.raises(ValueError):
        context_comparison.preview(*args)
    result = context_comparison.preview(*args, confirmed=True)
    target = tmp_path/'context-comparison.json'
    with pytest.raises(ValueError):
        context_comparison.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert context_comparison.retain(*args, target=target, expected=result[context_comparison.PIN],
                                      confirmed=True) == result
    assert context_comparison.retain(*args, target=target, expected=result[context_comparison.PIN],
                                      confirmed=True, verify_existing=True) == result
    for conflict in (args[0]/'nested.json', args[7]):
        with pytest.raises(ValueError):
            context_comparison.retain(*args, target=conflict, expected=result[context_comparison.PIN],
                                      confirmed=True)
    argv = ['gap-checkpoint-context-compare', 'preview']
    for side, index in (('left', 0), ('right', 4)):
        root, expected, pin, retained = args[index:index+4]
        argv.extend(('--'+side+'-context', str(root), '--'+side+'-context-receipt-sha256', expected,
                     '--'+side+'-context-integrity-sha256', pin, '--'+side+'-retained-context-integrity',
                     str(retained)))
    argv.extend(('--relation', 'same_checkpoint', '--kind', 'measurement', '--filter', 'all',
                 '--offset', '0', '--limit', '100', '--max-comparison-bytes', str(context_comparison.MAX_BYTES),
                 '--confirm-local-gap-checkpoint-context-comparison', '--show-private-json'))
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == result


@pytest.mark.parametrize('which', ['left_context', 'right_integrity'])
def test_target_evidence_context_comparison_refuses_late_change(retained_context_comparison_inputs, monkeypatch, which):
    args = retained_context_comparison_inputs
    path = args[0]/normalized_context.CONTEXT if which == 'left_context' else args[7]
    original = context_comparison._build

    def change_after_projection(*inner):
        result = original(*inner)
        path.write_bytes(b'changed')
        return result

    monkeypatch.setattr(context_comparison, '_build', change_after_projection)
    with pytest.raises(ValueError):
        context_comparison.preview(*args, confirmed=True)


def test_target_evidence_context_comparison_cross_marginals_check_disjoint_pair_scopes():
    left = {'status': 'supplied', 'population_id': 'source-001',
            'measurement_mode': 'pairs', 'query_ordinals': [1, 2],
            'population_retained_distinct_byte_count': 10,
            'population_original_membership_group_count': 4,
            'measurement': dict(zip(target_evidence.PAIR_FIELDS, [1, 2, 3, 6, 4, False]))}
    right = dict(left, query_ordinals=[1, 3],
                 measurement=dict(zip(target_evidence.PAIR_FIELDS, [2, 1, 1, 4, 6, False])))
    assert context_comparison._cross_marginals([left], [right]) is None
    changed = dict(right, measurement=dict(zip(target_evidence.PAIR_FIELDS, [2, 2, 1, 5, 5, False])))
    with pytest.raises(ValueError, match='Common asserted query marginals'):
        context_comparison._cross_marginals([left], [changed])
    assert context_comparison._cross_marginals([left], [dict(changed, population_id='source-002')]) is None


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_citation_attachment_operator as citation_audit


@pytest.fixture
def retained_citation_attachment_inputs(retained_context_reference_inputs, retained_human_analysis_review, tmp_path):
    args, files = retained_context_reference_inputs
    root, expected, pin, retained, _, _ = args
    _, roster = retained_human_analysis_review
    roster_pin = roster[citation_audit.claim_review.ROSTER_PIN]
    roster_path = tmp_path/'exact-claim-roster-for-citations.json'
    roster_path.write_bytes(citation_audit.canonical(roster))
    roster_path.chmod(0o600)
    context = json.loads(files[normalized_context.CONTEXT])
    page = citation_index.project(files, expected, pin, 'measurement', 'supplied', 0, 100,
                                  citation_index.MAX_BYTES)
    entry = page['references'][0]
    claim = roster['rows'][0]
    attachment = {
        'format': citation_audit.attachment.FORMAT,
        'claim_roster_sha256': roster_pin,
        'normalized_context_sha256': context[normalized_context.PIN],
        'claims': [{
            'claim_reference': claim['claim_reference'],
            'private_claim_row_sha256': claim['private_claim_row_sha256'],
            'citations': [{'kind': entry[0], 'ordinal': entry[1], 'row_sha256': entry[3],
                           'purpose': 'supplied_measurement'}],
        }],
    }
    raw = json.dumps(attachment, indent=2).encode('utf-8')
    path = tmp_path/'external-citation-attachment.json'
    path.write_bytes(raw)
    path.chmod(0o600)
    raw_pin = sha256(raw).hexdigest()
    return (root, expected, pin, retained, roster_path, roster_pin, path, raw_pin,
            citation_audit.MAX_BYTES), files, roster, raw


def test_target_evidence_citation_attachment_binds_existing_claim_roster(retained_citation_attachment_inputs):
    args, files, roster, raw = retained_citation_attachment_inputs
    result = citation_audit.project(files, args[1], args[2], roster, args[5], raw, args[7], args[8])
    assert result == citation_audit.preview(*args, confirmed=True)
    assert result['original_claim_count'] == len(roster['rows'])
    assert result['attached_claim_count'] == 1
    assert result['original_attachment_bytes_sha256'] == sha256(raw).hexdigest()
    assert result['claims'][0]['private_claim_row_sha256'] == roster['rows'][0]['private_claim_row_sha256']
    assert result['claims'][0]['citations'][0]['exact_row_digest_matched']
    assert result['claims'][0]['citations'][0]['declared_availability_role_matched']
    assert result['claims'][0]['semantic_support_verified'] is False
    assert result['separate_human_semantic_review_required']
    assert all(result[field] is False for field in citation_audit.FALSE_FIELDS)
    assert 'Unverified external observation.' not in citation_audit.canonical(result).decode('ascii')
    with pytest.raises(ValueError):
        citation_audit.project(files, args[1], args[2], roster, '0'*64, raw, args[7], args[8])
    with pytest.raises(ValueError):
        citation_audit.project(files, args[1], args[2], roster, args[5], raw, '0'*64, args[8])


def test_target_evidence_citation_attachment_private_retention_and_cli(retained_citation_attachment_inputs, tmp_path, capsys):
    args, _, _, _ = retained_citation_attachment_inputs
    with pytest.raises(ValueError):
        citation_audit.preview(*args)
    result = citation_audit.preview(*args, confirmed=True)
    target = tmp_path/'citation-attachment-audit.json'
    with pytest.raises(ValueError):
        citation_audit.retain(*args, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert citation_audit.retain(*args, target=target, expected=result[citation_audit.PIN],
                                 confirmed=True) == result
    assert citation_audit.retain(*args, target=target, expected=result[citation_audit.PIN],
                                 confirmed=True, verify_existing=True) == result
    root, expected, pin, retained, roster_path, roster_pin, path, raw_pin, maximum = args
    argv = ['gap-checkpoint-citation-audit', 'preview', '--retained-normalized-context', str(root),
            '--normalized-context-receipt-sha256', expected, '--retained-context-integrity', str(retained),
            '--context-integrity-sha256', pin, '--retained-claim-roster', str(roster_path),
            '--claim-roster-sha256', roster_pin, '--citation-attachment', str(path),
            '--citation-attachment-sha256', raw_pin, '--max-audit-bytes', str(maximum),
            '--confirm-local-untrusted-context-citation-attachment', '--show-private-json']
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == result
    for conflict in (root/'nested.json', retained, roster_path, path):
        with pytest.raises(ValueError):
            citation_audit.retain(*args, target=conflict, expected=result[citation_audit.PIN],
                                  confirmed=True)


@pytest.mark.parametrize('which', ['roster', 'attachment'])
def test_target_evidence_citation_attachment_refuses_late_change(retained_citation_attachment_inputs, monkeypatch, which):
    args, _, _, _ = retained_citation_attachment_inputs
    path = args[4] if which == 'roster' else args[6]
    original = citation_audit._build

    def change_after_projection(*inner):
        result = original(*inner)
        path.write_bytes(b'changed')
        return result

    monkeypatch.setattr(citation_audit, '_build', change_after_projection)
    with pytest.raises(ValueError):
        citation_audit.preview(*args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_citation_workset_operator as citation_workset


@pytest.fixture
def retained_citation_workset_inputs(retained_citation_attachment_inputs, tmp_path):
    args, files, roster, raw = retained_citation_attachment_inputs
    declaration = json.loads(raw)
    claim = declaration['claims'][0]
    citation = claim['citations'][0]
    claims = [claim['claim_reference']]
    references = [(citation['kind'], citation['ordinal'], citation['row_sha256'])]
    params = (*args[:6], claims, references, citation_workset.workset.MAX_BYTES)
    result = citation_workset.project(files, args[1], args[2], roster, args[5],
                                      claims, references, citation_workset.workset.MAX_BYTES)
    retained = tmp_path/'citation-workset.json'
    citation_workset.retain(*params, target=retained, expected=result[citation_workset.PIN],
                            confirmed=True)
    audit_params = (*args[:6], retained, result[citation_workset.PIN], *args[6:])
    return params, audit_params, files, roster, raw, result


def test_target_evidence_citation_workset_prepare_and_constrained_audit(retained_citation_workset_inputs):
    params, audit_params, files, roster, raw, result = retained_citation_workset_inputs
    with pytest.raises(ValueError):
        citation_workset.preview(*params)
    assert citation_workset.preview(*params, confirmed=True) == result
    assert result['selected_claim_count'] == 1
    assert result['selected_distinct_citation_count'] == 1
    assert result['citations'][0]['independent_row_digest_matched'] is True
    assert result['claim_text_included'] is False
    assert result['measurement_values_included'] is False
    assert result['external_disclosure_authorized'] is False
    checked = citation_workset.project_audit(
        files, params[1], params[2], roster, params[5], result, result[citation_workset.PIN],
        raw, audit_params[9], audit_params[10])
    assert checked == citation_workset.preview_audit(*audit_params, confirmed=True)
    assert checked['exact_workset_reproduced'] is True
    assert checked['all_attached_claims_within_selected_workset'] is True
    assert checked['all_attached_citations_within_selected_workset'] is True
    assert checked['citation_workset_sha256'] == result[citation_workset.PIN]
    assert checked['unconstrained_citation_attachment_audit_sha256'] == citation_audit.project(
        files, params[1], params[2], roster, params[5], raw, audit_params[9], audit_params[10])[citation_audit.PIN]
    for field in ('claim_truth_verified', 'semantic_support_verified'):
        assert checked['claims'][0][field] is False
    assert checked['workset_selection_authorizes_external_disclosure'] is False
    forged = dict(result, selected_claim_count=2)
    with pytest.raises(ValueError):
        citation_workset.project_audit(files, params[1], params[2], roster, params[5],
            forged, result[citation_workset.PIN], raw, audit_params[9], audit_params[10])
    with pytest.raises(ValueError):
        citation_workset.project_audit(files, params[1], params[2], roster, params[5],
            result, '0'*64, raw, audit_params[9], audit_params[10])


def test_target_evidence_citation_workset_refuses_unselected_valid_citation(retained_citation_workset_inputs):
    params, audit_params, files, roster, raw, result = retained_citation_workset_inputs
    context = json.loads(files[normalized_context.CONTEXT])
    rows, _ = normalized_context.codec.expand(context['tables'])
    selected = result['citations'][0]['ordinal']
    alternatives = [row for row in rows if row['target_scope_ordinal'] != selected]
    assert alternatives, 'Fixture must retain at least two distinct measurement scopes'
    row = alternatives[0]
    alternative = citation_workset.project(files, params[1], params[2], roster, params[5],
        params[6], [('measurement', row['target_scope_ordinal'], None)], params[8])
    # The original attachment is independently valid against the full
    # context but cannot cite outside the independently selected workset.
    assert citation_audit.project(files, params[1], params[2], roster, params[5],
                                  raw, audit_params[9], audit_params[10])['attached_claim_count'] == 1
    with pytest.raises(ValueError, match='outside selected citation workset'):
        citation_workset.project_audit(files, params[1], params[2], roster, params[5],
            alternative, alternative[citation_workset.PIN], raw, audit_params[9], audit_params[10])


def test_target_evidence_citation_workset_cli_and_private_custody(retained_citation_workset_inputs, tmp_path, capsys):
    params, audit_params, _, _, _, result = retained_citation_workset_inputs
    root, expected, pin, retained, roster_path, roster_pin, claims, references, maximum = params
    common = ['--retained-normalized-context', str(root),
              '--normalized-context-receipt-sha256', expected, '--retained-context-integrity', str(retained),
              '--context-integrity-sha256', pin, '--retained-claim-roster', str(roster_path),
              '--claim-roster-sha256', roster_pin, '--show-private-json']
    argv = ['gap-checkpoint-citation-workset', 'preview', *common, '--max-workset-bytes', str(maximum),
            '--confirm-local-gap-checkpoint-citation-workset']
    for claim in claims:
        argv.extend(('--claim', claim))
    for kind, ordinal, row_pin in references:
        argv.extend(('--reference', kind, str(ordinal), row_pin or 'lookup'))
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == result
    checked = citation_workset.preview_audit(*audit_params, confirmed=True)
    target = tmp_path/'constrained-citation-audit.json'
    with pytest.raises(ValueError):
        citation_workset.retain(*audit_params, target=target, expected='0'*64,
                                confirmed=True, constrained_audit=True)
    assert not target.exists()
    assert citation_workset.retain(*audit_params, target=target, expected=checked[citation_workset.AUDIT_PIN],
                                    confirmed=True, constrained_audit=True) == checked
    assert citation_workset.retain(*audit_params, target=target, expected=checked[citation_workset.AUDIT_PIN],
                                    confirmed=True, verify_existing=True, constrained_audit=True) == checked
    workset_path, workset_pin, attachment_path, attachment_pin, max_audit = audit_params[6:]
    argv = ['gap-checkpoint-citation-workset', 'audit-preview', *common,
            '--retained-citation-workset', str(workset_path), '--citation-workset-sha256', workset_pin,
            '--citation-attachment', str(attachment_path), '--citation-attachment-sha256', attachment_pin,
            '--max-audit-bytes', str(max_audit), '--confirm-local-untrusted-context-citation-attachment']
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == checked
    for conflict in (root/'nested.json', retained, roster_path, workset_path, attachment_path):
        with pytest.raises(ValueError):
            citation_workset.retain(*audit_params, target=conflict, expected=checked[citation_workset.AUDIT_PIN],
                                    confirmed=True, constrained_audit=True)


@pytest.mark.parametrize('which', ['workset', 'attachment'])
def test_target_evidence_citation_workset_audit_refuses_late_change(retained_citation_workset_inputs, monkeypatch, which):
    _, args, _, _, _, _ = retained_citation_workset_inputs
    path = args[6] if which == 'workset' else args[8]
    original = citation_workset._audit

    def change_after_projection(*inner):
        result = original(*inner)
        path.write_bytes(b'changed')
        return result

    monkeypatch.setattr(citation_workset, '_audit', change_after_projection)
    with pytest.raises(ValueError):
        citation_workset.preview_audit(*args, confirmed=True)
