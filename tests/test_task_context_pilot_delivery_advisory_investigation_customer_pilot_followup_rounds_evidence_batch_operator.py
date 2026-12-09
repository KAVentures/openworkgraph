"""Batch evidence partition, measured byte limits and exact partial returns."""
from copy import deepcopy
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_validate as validator
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_intake_operator as intakeop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def specification(projected, **kwargs):
    ids = [row['item_id'] for row in projected['items'][:5]]
    parameters = {'max_items_per_packet': 2, 'max_packet_bytes': 65536,
                  'max_packets': 4, 'max_total_packet_bytes': 262144}
    parameters.update(kwargs)
    return batch.specification(projected, projected[queue.PIN], 'batch-a', 'category_only', ids, **parameters)


def project(params, value, spec):
    original, expected, _, _, report, report_pin, _, _ = params
    return batch.project(original, expected, report, report_pin, value, value[queue.PIN], spec, batch.digest(spec))


@pytest.fixture
def planned(capsule):
    base, params, projected, _, _, _ = capsule
    spec = specification(projected)
    plan, packets = project(params, projected, spec)
    return base, params, projected, spec, plan, packets


def response_for(packet, *, questions=True, suffix=''):
    declared = response.template(packet, packet[evidence.PIN])
    if questions:
        refs = [row['evidence_ref'] for row in packet['items'][0]['observations']]
        declared['items'][0].update(state='questions_proposed', questions=[
            {'kind': 'request_missing_evidence', 'question': 'Which original evidence should be inspected?' + suffix,
             'evidence_refs': [refs[0]]},
            {'kind': 'review_adverse_history', 'question': 'Which historical concern needs clarification?' + suffix,
             'evidence_refs': refs[:2]}])
    else:
        declared['items'][0]['state'] = 'no_additional_questions_proposed'
    return response.project(packet, packet[evidence.PIN], declared, response.digest(declared))


def returned(packet, value):
    return {'packet_sha256': packet[evidence.PIN], 'response_sha256': value[response.PIN], 'response': value}


def reconcile(projected, plan, spec, packets, returns):
    return intake.project(projected, projected[queue.PIN], plan, plan[batch.PIN],
                          spec, batch.digest(spec), packets, returns)


def test_deterministic_exact_batch_partition_and_bytes(planned):
    _, params, projected, spec, plan, packets = planned
    assert project(params, projected, spec) == (plan, packets)
    assert batch.validate(plan, plan[batch.PIN], spec, batch.digest(spec)) == plan
    assert plan['packet_count'] == 3
    assert [row['selected_item_count'] for row in plan['packets']] == [2, 2, 1]
    assert plan['frozen_inventory_count'] == projected['item_count']
    assert plan['selected_item_count'] == 5
    assert plan['unselected_item_count'] == projected['item_count'] - 5
    assert plan['total_packet_byte_count'] == sum(len(batch.canonical(packet)) for packet in packets)
    assert plan['total_evidence_count'] == sum(packet['evidence_count'] for packet in packets)
    assert plan['all_explicitly_selected_items_retained']
    assert not plan['token_count_established']
    assert not plan['provider_invoked']
    assert not plan['external_distribution_authorized']
    ids = []
    refs = []
    for entry, packet in zip(plan['packets'], packets):
        evidence.validate_packet(packet, entry['packet_sha256'])
        assert entry['packet_bytes_sha256'] == batch.digest(packet)
        assert len(batch.canonical(packet)) == entry['packet_byte_count']
        assert packet['selection_sha256'] == entry['selection_bytes_sha256']
        assert packet['mode'] == 'category_only'
        ids.extend(row['original_item_id'] for row in entry['mapping'])
        refs.extend(row['item_ref'] for row in entry['mapping'])
        raw = batch.canonical(packet)
        assert all(ident.encode() not in raw for ident in spec['selected_item_ids'])
        assert b'round-owner' not in raw and b'round-reviewer' not in raw
        assert b'Private note for round' not in raw
    assert ids == spec['selected_item_ids']
    assert len(set(refs)) == 5


def test_byte_budget_measures_actual_serialized_capsules(planned):
    _, params, projected, spec, plan, packets = planned
    single_spec = specification(projected, max_items_per_packet=1, max_packets=5,
                                max_total_packet_bytes=327680)
    _, single = project(params, projected, single_spec)
    largest = max(len(batch.canonical(row)) for row in single)
    limit = max(evidence.MIN_BYTES, largest + 8)
    bounded_spec = specification(projected, max_items_per_packet=5, max_packets=5,
                                 max_packet_bytes=limit, max_total_packet_bytes=5 * limit)
    bounded, result = project(params, projected, bounded_spec)
    assert all(len(batch.canonical(packet)) <= limit for packet in result)
    assert 1 <= bounded['packet_count'] <= 5
    assert bounded['selected_item_count'] == 5
    assert bounded['total_packet_byte_count'] <= 5 * limit
    # The total budget may be lower than the sum of individually valid packets.
    smaller = specification(projected, max_items_per_packet=1, max_packets=5,
                             max_packet_bytes=limit, max_total_packet_bytes=limit)
    with pytest.raises(ValueError, match='total byte budget'):
        project(params, projected, smaller)


def test_batch_selection_refuses_invalid_or_unordered_inputs(planned):
    _, _, projected, spec, _, _ = planned
    ids = spec['selected_item_ids']
    for changed in (
        {'selected_item_ids': []}, {'selected_item_ids': ids + ids},
        {'selected_item_ids': list(reversed(ids))}, {'selected_item_ids': ['0' * 64]},
        {'max_packets': 0}, {'max_packets': 33}, {'max_items_per_packet': 0},
        {'max_items_per_packet': 65}, {'max_packet_bytes': 1},
        {'max_packet_bytes': evidence.MAX_BYTES + 1}, {'max_total_packet_bytes': 1},
        {'max_packets': 1}, {'mode': 'everything'}, {'batch_id': '../untrusted'},
    ):
        bad = {**spec, **changed}
        with pytest.raises(ValueError):
            batch._validate_spec(projected, projected[queue.PIN], bad, batch.digest(bad))


def test_resigned_batch_plan_cannot_change_exact_partition_or_counts(planned):
    _, _, projected, spec, plan, _ = planned
    mutations = (
        lambda x: x.update(provider_invoked=True),
        lambda x: x.update(selected_item_count=6),
        lambda x: x.update(packet_count=4),
        lambda x: x.update(total_packet_byte_count=1),
        lambda x: x.update(total_evidence_count=0),
        lambda x: x['packets'].reverse(),
        lambda x: x['packets'][0].update(ordinal=2),
        lambda x: x['packets'][0].update(packet_byte_count=65537),
        lambda x: x['packets'][0].update(packet_sha256=x['packets'][1]['packet_sha256']),
        lambda x: x['packets'][0]['mapping'][0].update(item_ref='0' * 64),
        lambda x: x['packets'][0]['mapping'][0].update(original_item_id='0' * 64),
        lambda x: x['packets'][0]['mapping'][0]['evidence_refs'].append(
            x['packets'][0]['mapping'][0]['evidence_refs'][0]),
        lambda x: x['selected_queue_priority_counts'].update(critical_safety_review=999),
    )
    for mutate in mutations:
        bad = deepcopy(plan)
        mutate(bad)
        reseal(bad, batch.PIN)
        with pytest.raises(ValueError):
            batch.validate(bad, bad[batch.PIN], spec, batch.digest(spec))


def test_partial_return_reconciles_every_original_item(planned):
    _, _, projected, spec, plan, packets = planned
    first = response_for(packets[0])
    last = response_for(packets[2], questions=False)
    returns = [returned(packets[0], first), returned(packets[2], last)]
    result = reconcile(projected, plan, spec, packets, returns)
    assert intake.validate_report(projected, projected[queue.PIN], plan, plan[batch.PIN],
                                  spec, batch.digest(spec), packets, returns, result, result[intake.PIN]) == result
    assert validator.validate(result, result[intake.PIN], plan=plan, spec=spec, queue_value=projected) == result
    assert result['returned_packet_count'] == 2
    assert result['missing_packet_count'] == 1
    assert result['state_counts']['selected_response_missing'] == 2
    assert result['state_counts']['not_reviewed'] == 1
    assert result['state_counts']['no_additional_questions_proposed'] == 1
    assert result['state_counts']['questions_proposed'] == 1
    assert result['state_counts']['not_selected'] == projected['item_count'] - 5
    assert result['question_count'] == 2
    assert not result['all_selected_packets_returned']
    assert not result['complete_response_population_established']
    assert not result['proposal_text_verified']
    assert not result['original_gate_resolved']
    assert [row['item_id'] for row in result['items']] == [row['item_id'] for row in projected['items']]
    requested = next(row for row in result['items'] if row['response_state'] == 'questions_proposed')
    assert requested['item_id'] == plan['packets'][0]['mapping'][0]['original_item_id']
    assert requested['questions'][0]['source_evidence_refs'][0]['evidence_ref'] == packets[0]['items'][0]['observations'][0]['evidence_ref']
    empty = reconcile(projected, plan, spec, packets, [])
    assert empty['state_counts']['selected_response_missing'] == 5
    assert empty['question_count'] == 0
    complete = reconcile(projected, plan, spec, packets, [
        returned(packet, response_for(packet, questions=False)) for packet in packets])
    assert complete['all_selected_packets_returned']
    assert complete['state_counts']['selected_response_missing'] == 0
    assert not complete['complete_response_population_established']


def test_invalid_return_packet_bindings_refused(planned):
    _, _, projected, spec, plan, packets = planned
    first = returned(packets[0], response_for(packets[0]))
    second = returned(packets[1], response_for(packets[1]))
    for rows in ([first, first], [second, first], [{**first, 'packet_sha256': '0' * 64}],
                 [{**first, 'packet_sha256': packets[1][evidence.PIN]}],
                 [{**first, 'response_sha256': '0' * 64}]):
        with pytest.raises(ValueError):
            reconcile(projected, plan, spec, packets, rows)
    bad = deepcopy(packets)
    bad[0], bad[1] = bad[1], bad[0]
    with pytest.raises(ValueError):
        reconcile(projected, plan, spec, bad, [])


def test_resigned_batch_intake_arithmetic_and_reference_tampering(planned):
    _, _, projected, spec, plan, packets = planned
    result = reconcile(projected, plan, spec, packets, [returned(packets[0], response_for(packets[0]))])
    target = next(i for i, row in enumerate(result['items']) if row['response_state'] == 'questions_proposed')
    missing = next(i for i, row in enumerate(result['items']) if row['response_state'] == 'selected_response_missing')
    foreign = packets[1]['items'][0]['observations'][0]['evidence_ref']
    for mutate in (
        lambda x: x.update(execution_authorized=True),
        lambda x: x.update(returned_packet_count=3),
        lambda x: x.update(missing_packet_count=0),
        lambda x: x.update(question_count=100),
        lambda x: x.update(complete_response_population_established=True),
        lambda x: x['packets'][0].update(response_present=False),
        lambda x: x['items'].reverse(),
        lambda x: x['items'][missing].update(response_state='not_reviewed'),
        lambda x: x['items'][target].update(reviewer_declaration_modified=True),
        lambda x: x['items'][target]['questions'][0].update(action_authorized=True),
        lambda x: x['items'][target]['questions'][0]['source_evidence_refs'][0].update(evidence_ref=foreign),
        lambda x: x['state_counts'].update(not_selected=999),
        lambda x: x['question_kind_counts'].update(request_missing_evidence=999),
    ):
        bad = deepcopy(result)
        mutate(bad)
        reseal(bad, intake.PIN)
        with pytest.raises(ValueError):
            validator.validate(bad, bad[intake.PIN], plan=plan, spec=spec, queue_value=projected)


@pytest.fixture
def retained(planned, tmp_path):
    base, params, projected, spec, plan, packets = planned
    path, pin = save(tmp_path / 'batch-spec.json', spec)
    args = (*base, path, pin)
    receipt = op.preview(*args, confirmed=True)
    root = tmp_path / 'batch'
    op.retain(*args, target=root, expected=receipt[op.PIN], confirmed=True)
    first = response_for(packets[0])
    first_path, first_pin = save(tmp_path / 'response-one.json', first)
    binding = (packets[0][evidence.PIN], first[response.PIN], first_path)
    return args, root, receipt, plan, packets, binding


def test_local_batch_package_and_response_index_round_trip(retained, tmp_path):
    args, root, receipt, plan, packets, binding = retained
    assert op.retain(*args, target=root, expected=receipt[op.PIN], verify=True, confirmed=True) == receipt
    assert set(p.name for p in root.iterdir()) == {op.PLAN, op.RECEIPT, 'packet-01.json', 'packet-02.json', 'packet-03.json'}
    assert json.loads((root / op.PLAN).read_bytes()) == plan
    assert str(tmp_path).encode() not in (root / op.PLAN).read_bytes()
    target = tmp_path / 'recipient-packet.json'
    assert op.packet_retain(args, root, receipt[op.PIN], 1, target, packets[0][evidence.PIN],
                            confirmed=True) == packets[0]
    assert op.packet_retain(args, root, receipt[op.PIN], 1, target, packets[0][evidence.PIN],
                            verify=True, confirmed=True) == packets[0]
    index, summary = intakeop.index_preview(args, root, receipt[op.PIN], [binding], confirmed=True)
    index_path = tmp_path / 'return-index.json'
    index_pin = summary['response_index_bytes_sha256']
    assert intakeop.index_retain(args, root, receipt[op.PIN], [binding], index_path,
                                 index_pin, confirmed=True) == summary
    assert intakeop.index_retain(args, root, receipt[op.PIN], [binding], index_path,
                                 index_pin, verify=True, confirmed=True) == summary
    assert json.loads(index_path.read_bytes()) == index
    intake_args = (args, root, receipt[op.PIN], index_path, index_pin)
    result = intakeop.preview(*intake_args, confirmed=True)
    assert result[intake.PIN] == summary['batch_intake_sha256']
    assert result['returned_packet_count'] == 1
    assert result['missing_packet_count'] == 2
    output = tmp_path / 'intake.json'
    assert intakeop.retain(*intake_args, target=output, expected=result[intake.PIN], confirmed=True) == result
    assert intakeop.retain(*intake_args, target=output, expected=result[intake.PIN],
                           verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in output.read_bytes()
    binding[2].write_bytes(binding[2].read_bytes() + b' ')
    with pytest.raises(ValueError):
        intakeop.preview(*intake_args, confirmed=True)


def test_batch_package_refuses_missing_extra_or_changed_files(retained, tmp_path):
    args, root, receipt, plan, packets, binding = retained
    with pytest.raises(ValueError):
        op.packet_preview(args, root, receipt[op.PIN], 0, confirmed=True)
    with pytest.raises(ValueError):
        op.packet_preview(args, root, receipt[op.PIN], 4, confirmed=True)
    with pytest.raises(ValueError):
        op.packet_preview(args, root, '0' * 64, 1, confirmed=True)
    with pytest.raises(ValueError):
        op.packet_preview(args, root, receipt[op.PIN], 1, confirmed=False)
    with pytest.raises(ValueError):
        op.packet_retain(args, root, receipt[op.PIN], 1, root / 'copy.json',
                         packets[0][evidence.PIN], confirmed=True)
    original = root / 'packet-01.json'
    raw = original.read_bytes()
    original.write_bytes(raw + b' ')
    with pytest.raises(ValueError):
        op.packet_preview(args, root, receipt[op.PIN], 1, confirmed=True)
    original.write_bytes(raw)
    (root / 'extra.json').write_bytes(b'{}')
    with pytest.raises(ValueError):
        op.packet_preview(args, root, receipt[op.PIN], 1, confirmed=True)


@pytest.mark.parametrize('route', ['customer-pilot-followup-rounds-evidence-batch',
                                   'customer-pilot-followup-rounds-evidence-batch-intake'])
def test_dispatcher_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
