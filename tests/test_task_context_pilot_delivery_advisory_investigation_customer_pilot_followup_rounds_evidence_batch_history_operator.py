"""Frozen batch history preserves missing, revised and withdrawn questions."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_history as history_model
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator as batchop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_intake_operator as intakeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_history_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator import (
    planned, retained, response_for, returned, reconcile)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def revised(packet):
    value = response.template(packet, packet[evidence.PIN])
    original = response_for(packet)
    first = original['items'][0]['questions'][0]
    value['items'][0].update(state='questions_proposed', questions=[
        {key: first[key] for key in ('kind', 'question', 'evidence_refs')}])
    return response.project(packet, packet[evidence.PIN], value, response.digest(value))


def snapshot(value, date):
    return {'declared_inspection_date': date, 'intake': value, 'intake_sha256': value[intake.PIN]}


@pytest.fixture
def histories(planned):
    _, _, value, spec, plan, packets = planned
    first = returned(packets[0], response_for(packets[0]))
    second = returned(packets[1], response_for(packets[1]))
    changed = returned(packets[0], revised(packets[0]))
    reports = [
        reconcile(value, plan, spec, packets, [first]),
        reconcile(value, plan, spec, packets, [changed, second]),
        reconcile(value, plan, spec, packets, [second]),
    ]
    snapshots = [snapshot(row, day) for row, day in zip(reports, ('2026-01-08', '2026-01-09', '2026-01-07'))]
    args = (plan, plan[batch.PIN], spec, batch.digest(spec), value, plan['queue_sha256'], snapshots)
    return args, reports


def test_response_replacement_retains_old_exact_question_identity(histories):
    args, reports = histories
    result = history_model.project(*args)
    assert history_model.validate_report(*args, result, result[history_model.PIN]) == result
    assert result['snapshot_count'] == 3
    assert result['distinct_question_content_count'] == 4
    assert result['current_question_count'] == 2
    assert result['historical_question_content_absent_now_count'] == 2
    assert result['question_content_with_identity_change_count'] == 1
    assert result['declared_date_reversal_present']
    assert result['historical_return_withdrawal_present']
    assert result['transitions'][0]['packet_transition_counts']['response_replaced'] == 1
    assert result['transitions'][0]['packet_transition_counts']['newly_returned'] == 1
    assert result['transitions'][0]['withdrawn_question_content_count'] == 1
    assert result['transitions'][0]['retained_content_new_question_identity_count'] == 1
    assert result['transitions'][1]['packet_transition_counts']['return_withdrawn'] == 1
    record = next(row for row in result['retained_question_content_history'] if row['question_identity_changed'])
    assert record['present_snapshot_ordinals'] == [1, 2]
    assert record['absent_after_first_snapshot_ordinals'] == [3]
    assert record['current_question_sha256'] is None
    assert record['withdrawn_in_current_snapshot']
    assert len({row['question_sha256'] for row in record['observations']}) == 2
    assert not result['semantic_equivalence_established']
    assert not result['prior_human_review_transferred']
    assert not result['original_gate_resolved']
    assert b'Which original evidence should be inspected?' not in history_model.canonical(result)


def test_history_rejects_repeated_or_mismatched_intake_and_tampered_result(histories):
    args, reports = histories
    bad_snapshots = [deepcopy(args[-1][0]), deepcopy(args[-1][0])]
    with pytest.raises(ValueError):
        history_model.project(*args[:-1], bad_snapshots)
    bad_snapshots = deepcopy(args[-1])
    bad_snapshots[0]['declared_inspection_date'] = '2026-02-31'
    with pytest.raises(ValueError):
        history_model.project(*args[:-1], bad_snapshots)
    bad_snapshots = deepcopy(args[-1])
    bad_snapshots[0]['intake']['batch_sha256'] = '0' * 64
    reseal(bad_snapshots[0]['intake'], intake.PIN)
    bad_snapshots[0]['intake_sha256'] = bad_snapshots[0]['intake'][intake.PIN]
    with pytest.raises(ValueError):
        history_model.project(*args[:-1], bad_snapshots)
    result = history_model.project(*args)
    for mutate in (
        lambda x: x.update(authenticated_chronology=True),
        lambda x: x.update(prior_human_review_transferred=True),
        lambda x: x['retained_question_content_history'].clear(),
        lambda x: x['transitions'][0]['packet_transition_counts'].update(response_replaced=0),
        lambda x: x['checkpoints'][2].update(declared_date_reversed=False),
    ):
        bad = deepcopy(result)
        mutate(bad)
        reseal(bad, history_model.PIN)
        with pytest.raises(ValueError):
            history_model.validate_report(*args, bad, bad[history_model.PIN])


def test_batch_history_exact_local_response_indexes(retained, tmp_path):
    args, root, receipt, plan, packets, binding = retained
    amended = revised(packets[0])
    amended_path, _ = save(tmp_path / 'revised-response.json', amended)
    late = response_for(packets[1], questions=False)
    late_path, _ = save(tmp_path / 'late-response.json', late)
    amended_binding = (packets[0][evidence.PIN], amended[response.PIN], amended_path)
    late_binding = (packets[1][evidence.PIN], late[response.PIN], late_path)
    bindings = []
    package_pin = receipt[batchop.PIN]
    for ordinal, (returns, day) in enumerate((
        ([binding], '2026-01-08'), ([amended_binding, late_binding], '2026-01-09'),
        ([late_binding], '2026-01-07')), 1):
        index, preview = intakeop.index_preview(args, root, package_pin, returns, confirmed=True)
        path, pin = save(tmp_path / ('response-index-' + str(ordinal) + '.json'), index)
        bindings.append((path, pin, day, preview['batch_intake_sha256']))
    index, summary = op.index_preview(args, root, package_pin, bindings, confirmed=True)
    path, pin = save(tmp_path / 'batch-response-history-index.json', index)
    assert pin == summary['history_index_bytes_sha256']
    result = op.preview(args, root, package_pin, path, pin, confirmed=True)
    assert result[history_model.PIN] == summary['history_sha256']
    assert result['snapshot_count'] == 3
    assert result['current_question_count'] == 0
    assert result['historical_question_content_absent_now_count'] == 2
    assert result['historical_return_withdrawal_present']
    output = tmp_path / 'history-report.json'
    assert op.retain(args, root, package_pin, path, pin, target=output,
                     expected=result[history_model.PIN], confirmed=True) == result
    assert op.retain(args, root, package_pin, path, pin, target=output,
                     expected=result[history_model.PIN], verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in output.read_bytes()
    with pytest.raises(ValueError):
        op.retain(args, root, package_pin, path, pin, target=root / 'nested.json',
                  expected=result[history_model.PIN], confirmed=True)
    late_path.write_bytes(late_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.preview(args, root, package_pin, path, pin, confirmed=True)


def test_history_index_rejects_duplicate_intake_and_path(retained, tmp_path):
    args, root, receipt, plan, packets, binding = retained
    value, preview = intakeop.index_preview(args, root, receipt[batchop.PIN], [binding], confirmed=True)
    path, pin = save(tmp_path / 'response-index.json', value)
    row = (path, pin, '2026-01-08', preview['batch_intake_sha256'])
    for rows in ([row], [row, row], [row, (path, pin, '2026-01-09', '0' * 64)],
                 [row, (Path('relative.json'), pin, '2026-01-09', '0' * 64)]):
        with pytest.raises(ValueError):
            op.specification(receipt[batchop.PIN], rows)


def test_batch_history_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-batch-history', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
