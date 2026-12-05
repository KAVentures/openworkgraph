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
