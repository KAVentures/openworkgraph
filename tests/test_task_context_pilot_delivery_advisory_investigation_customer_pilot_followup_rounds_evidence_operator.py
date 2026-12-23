"""Bounded evidence-only advisory capsules and source-cited untrusted question intake."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_intake as intake
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_response_operator as responseop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def capsule(material):
    args, params = material
    value, original_pin, initial, initial_pin, report, report_pin, final, final_pin = params
    projected = queue.project(*params)
    queue_pin = projected[queue.PIN]
    old = value['items'][0]['item_id']
    other = next(row['item_id'] for row in projected['items'] if row['item_id'] != old)
    selected = [row['item_id'] for row in projected['items'] if row['item_id'] in (old, other)]
    spec = evidence.specification(projected, queue_pin, 'local-capsule', 'category_only', selected, 65536)
    packet, mapping = evidence.project(value, original_pin, report, report_pin, projected,
                                       queue_pin, spec, evidence.digest(spec))
    return (args[:3], args[3], args[4], report_pin, queue_pin), params, projected, spec, packet, mapping


def test_capsule_exact_selection_preserves_disputed_candidate_history(capsule):
    base, params, projected, spec, packet, mapping = capsule
    value = params[0]
    assert evidence.validate_packet(packet, packet[evidence.PIN]) == packet
    assert packet['frozen_inventory_count'] == value['item_count']
    assert packet['selected_item_count'] == 2
    assert packet['unselected_item_count'] == value['item_count'] - 2
    assert packet['allowed_advisory_tasks'] == list(evidence.TASKS)
    assert packet['evidence_count'] == sum(row['evidence_count'] for row in packet['items'])
    ident = value['items'][0]['item_id']
    ref = next(row['item_ref'] for row in mapping if row['original_item_id'] == ident)
    original = next(row for row in packet['items'] if row['item_ref'] == ref)
    candidates = [row for row in original['observations'] if row['kind'] == evidence.EVIDENCE_KINDS[3]]
    assert [row['value']['declared_state'] for row in candidates] == ['disputed', 'review_submitted']
    assert [row['value']['selected_in_round'] for row in candidates] == [False, True]
    raw = evidence.canonical(packet)
    assert b'round-owner' not in raw and b'round-reviewer' not in raw
    assert b'Private note for round' not in raw
    assert all(row['original_item_id'].encode() not in raw for row in mapping)
    for history_row in params[4]['retained_submission_history']:
        for note in history_row['candidate_submissions']:
            assert note['note_bytes_sha256'].encode() not in raw
    assert not packet['execution_authorized']
    assert not packet['external_distribution_authorized']


def test_explicit_exact_subject_disclosure(capsule):
    base, params, projected, spec, packet, mapping = capsule
    original, original_pin, _, _, report, report_pin, _, _ = params
    spec = evidence.specification(projected, projected[queue.PIN], 'exact-capsule',
                                  'exact_subject', spec['selected_item_ids'], 65536)
    result, mapping = evidence.project(original, original_pin, report, report_pin, projected,
                                       projected[queue.PIN], spec, evidence.digest(spec))
    by_id = {row['item_id']: row for row in original['items']}
    for row, identity in zip(result['items'], mapping):
        expected = by_id[identity['original_item_id']]
        observation = row['observations'][0]['value']
        assert observation['exact_subject'] == expected['subject']
        assert observation['exact_original_detail'] == expected['detail']
    assert result[evidence.PIN] != packet[evidence.PIN]


def test_selection_refuses_silent_truncation_or_invalid_population(capsule):
    _, params, projected, spec, packet, mapping = capsule
    original, original_pin, _, _, report, report_pin, _, _ = params
    for ids, mode, budget in (
        ([], 'category_only', 65536),
        (spec['selected_item_ids'] * 2, 'category_only', 65536),
        (list(reversed(spec['selected_item_ids'])), 'category_only', 65536),
        (['0' * 64], 'category_only', 65536),
        (spec['selected_item_ids'], 'all_sources', 65536),
        (spec['selected_item_ids'], 'category_only', 1),
    ):
        with pytest.raises(ValueError):
            evidence.specification(projected, projected[queue.PIN], 'invalid', mode, ids, budget)
    ids = [row['item_id'] for row in projected['items']][:evidence.MAX_ITEMS]
    assert len(ids) >= 5
    limited = evidence.specification(projected, projected[queue.PIN], 'limited',
                                     'exact_subject', ids, evidence.MIN_BYTES)
    with pytest.raises(ValueError):
        evidence.project(original, original_pin, report, report_pin, projected,
                         projected[queue.PIN], limited, evidence.digest(limited))


def test_resigned_invalid_packet_shape_or_evidence_ref_refused(capsule):
    _, _, _, _, packet, _ = capsule
    for mutate in (
        lambda x: x.update(access_authorized=True),
        lambda x: x.update(raw_note_bytes_included=True),
        lambda x: x.update(selected_item_count=3),
        lambda x: x.update(evidence_count=0),
        lambda x: x.update(allowed_advisory_tasks=['execute']),
        lambda x: x['items'][0].update(action_authorized=True),
        lambda x: x['items'][0]['observations'][0].update(evidence_ref='0' * 64),
        lambda x: x['items'][0]['observations'][0]['value'].update(exact_subject={'private': 'data'}),
        lambda x: x['items'][0]['observations'].reverse(),
        lambda x: x['items'][0]['observations'][0].update(ordinal=1),
        lambda x: x['items'][1].update(item_ref=x['items'][0]['item_ref']),
    ):
        bad = deepcopy(packet)
        mutate(bad)
        reseal(bad, evidence.PIN)
        with pytest.raises(ValueError):
            evidence.validate_packet(bad, bad[evidence.PIN])


def advisory_questions(packet):
    declaration = response.template(packet, packet[evidence.PIN])
    refs = [row['evidence_ref'] for row in packet['items'][0]['observations']]
    declaration['items'][0].update(state='questions_proposed', questions=[
        {'kind': 'request_missing_evidence', 'question': 'Which original evidence should a human inspect?',
         'evidence_refs': [refs[0]]},
        {'kind': 'review_adverse_history', 'question': 'Does the retained record require further clarification?',
         'evidence_refs': refs[:2]}])
    declaration['items'][1]['state'] = 'no_additional_questions_proposed'
    return declaration


def test_response_requires_exact_item_population_and_scoped_citations(capsule):
    _, _, _, _, packet, _ = capsule
    expected = packet[evidence.PIN]
    declaration = advisory_questions(packet)
    pin = response.digest(declaration)
    report = response.project(packet, expected, declaration, pin)
    assert response.validate_report(packet, expected, report, report[response.PIN]) == report
    assert report['question_count'] == 2
    assert report['state_counts']['no_additional_questions_proposed'] == 1
    assert not report['proposal_text_verified']
    assert report['all_proposal_text_untrusted']
    assert report['items'][0]['questions'][0]['proposal_text_untrusted']
    assert not report['items'][0]['questions'][0]['action_authorized']
    foreign = packet['items'][1]['observations'][0]['evidence_ref']
    for mutate in (
        lambda x: x.update(packet_sha256='0' * 64),
        lambda x: x['items'].pop(),
        lambda x: x['items'].reverse(),
        lambda x: x['items'][0].update(state='approved'),
        lambda x: x['items'][0].update(state='not_reviewed'),
        lambda x: x['items'][0]['questions'][0].update(evidence_refs=[foreign]),
        lambda x: x['items'][0]['questions'][0].update(evidence_refs=['0' * 64]),
        lambda x: x['items'][0]['questions'][0].update(evidence_refs=[]),
        lambda x: x['items'][0]['questions'][0].update(question='x' * 1025),
        lambda x: x['items'][0]['questions'][0].update(question='line one\nline two'),
        lambda x: x['items'][0]['questions'][0].update(question=''),
        lambda x: x['items'][0]['questions'][0].update(kind='authorize_action'),
        lambda x: x['items'][0]['questions'].append(deepcopy(x['items'][0]['questions'][0])),
    ):
        bad = deepcopy(declaration)
        mutate(bad)
        with pytest.raises(ValueError):
            response.project(packet, expected, bad, response.digest(bad))


def test_raw_json_duplicate_keys_nonfinite_and_nonobject_refused():
    for raw in (b'{"items":[],"items":[]}', b'{"a":NaN}', b'{"a":Infinity}',
                b'[]', b'\xef\xbb\xbf{}', b'{"a":}', b'\xff', b''):
        with pytest.raises((ValueError, UnicodeError)):
            responseop.decode_raw(raw, sha256(raw).hexdigest())
    raw = b'{ "items" : [] }'
    assert responseop.decode_raw(raw, sha256(raw).hexdigest()) == {'items': []}
    with pytest.raises(ValueError):
        responseop.decode_raw(raw, '0' * 64)


def test_coordinator_reconciles_untrusted_questions_without_changing_original_items(capsule):
    base, params, projected, spec, packet, mapping = capsule
    original, original_pin, _, _, report, report_pin, _, _ = params
    declaration = advisory_questions(packet)
    returned = response.project(packet, packet[evidence.PIN], declaration, response.digest(declaration))
    result = intake.project(original, original_pin, report, report_pin, projected, projected[queue.PIN],
                            spec, evidence.digest(spec), packet[evidence.PIN], returned, returned[response.PIN])
    assert result['frozen_inventory_count'] == original['item_count']
    assert result['state_counts']['not_selected'] == original['item_count'] - 2
    assert result['question_count'] == 2
    assert [row['item_id'] for row in result['items']] == [row['item_id'] for row in projected['items']]
    assert all(row['original_item_retained'] for row in result['items'])
    assert all(not row['reviewer_declaration_modified'] for row in result['items'])
    row = next(row for row in result['items'] if row['item_ref'] == packet['items'][0]['item_ref'])
    assert row['item_id'] == mapping[0]['original_item_id']
    assert row['questions'][0]['source_evidence_refs'][0]['kind'] == evidence.EVIDENCE_KINDS[0]
    assert row['questions'][0]['human_review_required']
    assert not result['original_declaration_modified']
    assert not result['original_gate_resolved']
    bad = deepcopy(returned)
    bad['items'][0]['questions'][0]['action_authorized'] = True
    reseal(bad, response.PIN)
    with pytest.raises(ValueError):
        intake.project(original, original_pin, report, report_pin, projected, projected[queue.PIN],
                       spec, evidence.digest(spec), packet[evidence.PIN], bad, bad[response.PIN])


def test_complete_local_evidence_response_and_intake_round_trip(capsule, tmp_path, capsys):
    base, params, projected, spec, packet, mapping = capsule
    args = (*base, spec['capsule_id'], spec['mode'], spec['selected_item_ids'], spec['max_packet_bytes'])
    value, receipt = op.selection_preview(*args, confirmed=True)
    assert value == spec
    selection = tmp_path / 'evidence-selection.json'
    selection_pin = receipt['selection_bytes_sha256']
    assert op.selection_retain(*args, target=selection, expected=selection_pin, confirmed=True) == receipt
    assert op.selection_retain(*args, target=selection, expected=selection_pin, verify=True, confirmed=True) == receipt
    packet_args = (*base, selection, selection_pin)
    packet_path = tmp_path / 'evidence.json'
    pin = packet[evidence.PIN]
    assert op.retain(*packet_args, target=packet_path, expected=pin, confirmed=True) == packet
    assert op.retain(*packet_args, target=packet_path, expected=pin, verify=True, confirmed=True) == packet
    template, template_receipt = responseop.template_preview(packet_path, pin, confirmed=True)
    template_path = tmp_path / 'response-template.json'
    assert responseop.template_retain(packet_path, pin, template_path, template_receipt['declaration_bytes_sha256'],
                                      confirmed=True) == template_receipt
    assert all(row['state'] == 'not_reviewed' for row in template['items'])
    declaration = advisory_questions(packet)
    raw = json.dumps(declaration, indent=2, ensure_ascii=False).encode()
    raw_path = tmp_path / 'raw-response.json'
    raw_path.write_bytes(raw)
    raw_path.chmod(0o600)
    raw_pin = sha256(raw).hexdigest()
    value, receipt = responseop.raw_preview(packet_path, pin, raw_path, raw_pin, confirmed=True)
    assert value == declaration
    canonical_path = tmp_path / 'canonical-response.json'
    declaration_pin = receipt['declaration_bytes_sha256']
    assert responseop.raw_retain(packet_path, pin, raw_path, raw_pin, canonical_path, declaration_pin,
                                 confirmed=True) == receipt
    assert responseop.raw_retain(packet_path, pin, raw_path, raw_pin, canonical_path, declaration_pin,
                                 verify=True, confirmed=True) == receipt
    response_args = (packet_path, pin, canonical_path, declaration_pin)
    report = responseop.preview(*response_args, confirmed=True)
    report_path = tmp_path / 'response-report.json'
    report_pin = report[response.PIN]
    assert responseop.retain(*response_args, target=report_path, expected=report_pin, confirmed=True) == report
    assert responseop.inspect(packet_path, pin, report_path, report_pin, confirmed=True) == report
    intake_args = (*packet_args, packet_path, pin, report_path, report_pin)
    result = op.intake_preview(*intake_args, confirmed=True)
    output = tmp_path / 'question-intake.json'
    assert op.intake_retain(*intake_args, target=output, expected=result[intake.PIN], confirmed=True) == result
    assert op.intake_retain(*intake_args, target=output, expected=result[intake.PIN],
                            verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in packet_path.read_bytes()
    assert not result['execution_authorized']
    assert cli.main(['customer-pilot-followup-rounds-evidence-response', 'inspect',
                     '--packet', str(packet_path), '--packet-sha256', pin, '--response', str(report_path),
                     '--response-sha256', report_pin, '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == report_pin
    raw_path.write_bytes(raw + b' ')
    with pytest.raises(ValueError):
        responseop.raw_preview(packet_path, pin, raw_path, raw_pin, confirmed=True)
    report_path.write_bytes(report_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.intake_preview(*intake_args, confirmed=True)


@pytest.mark.parametrize('route', ['customer-pilot-followup-rounds-evidence',
                                   'customer-pilot-followup-rounds-evidence-response'])
def test_evidence_command_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
