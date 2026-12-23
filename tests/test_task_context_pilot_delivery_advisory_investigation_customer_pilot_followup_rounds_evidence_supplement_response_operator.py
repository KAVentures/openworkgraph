"""Incremental manual clarification uses exact supplied packet/supplement references."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_client as client
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_client_operator as clientop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_response_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator import planned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator import proposed
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator import reviewed
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator import selected
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def incremental(selected):
    packet, source, mapping, pairs, report = selected
    packet_pin, index_pin = packet[evidence.PIN], source[index.PIN]
    spec = supplement.specification(packet, packet_pin, source, index_pin, mapping,
                                    'category_only', pairs, 65536)
    extra = supplement.project(packet, packet_pin, source, index_pin, mapping, spec, supplement.digest(spec))
    return packet, source, mapping, spec, extra


def declarations(packet, extra):
    blank = response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN])
    declared = deepcopy(blank)
    item = declared['items'][0]['item_ref']
    original = next(row for row in packet['items'] if row['item_ref'] == item)
    additions = extra['items'][0]['observations']
    first = {'kind': 'original_packet', 'evidence_ref': original['observations'][0]['evidence_ref']}
    second = {'kind': 'incremental_supplement', 'evidence_ref': additions[0]['supplement_evidence_ref']}
    declared['items'][0].update(state='clarification_proposed', claims=[
        {'kind': 'describe_retained_declaration', 'text': 'A retained declaration requires human inspection.',
         'evidence_refs': [first, second]},
        {'kind': 'identify_missing_evidence', 'text': 'Inspect the original source-system evidence separately.',
         'evidence_refs': [second]}])
    return blank, declared


def test_exact_incremental_declaration_and_scoped_citations(incremental):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    blank, declared = declarations(packet, extra)
    assert len(blank['items']) == extra['supplemented_packet_item_count']
    assert all(row['state'] == 'not_reviewed' and not row['claims'] for row in blank['items'])
    result = response.project(packet, pin, extra, extra_pin, declared, response.digest(declared))
    assert response.validate_report(packet, pin, extra, extra_pin, result, result[response.PIN]) == result
    assert result['claim_count'] == 2
    assert result['citation_count'] == 3
    assert result['citation_kind_counts'] == {'original_packet': 1, 'incremental_supplement': 2}
    assert result['state_counts']['clarification_proposed'] == 1
    assert result['original_packet_item_count'] == packet['selected_item_count']
    assert result['frozen_inventory_count'] == packet['frozen_inventory_count']
    assert not result['proposal_text_verified']
    assert not result['question_answered']
    assert not result['human_disposition_modified']
    assert not result['original_gate_resolved']
    assert result['all_proposal_text_untrusted']


def test_fabricated_foreign_duplicate_or_reordered_citations_refused(incremental):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    _, value = declarations(packet, extra)
    original_item = next(row for row in packet['items'] if row['item_ref'] != value['items'][0]['item_ref'])
    foreign = original_item['observations'][0]['evidence_ref']
    for mutate in (
        lambda x: x.update(packet_sha256='0' * 64),
        lambda x: x.update(supplement_sha256='0' * 64),
        lambda x: x['items'].clear(),
        lambda x: x['items'][0].update(item_ref=original_item['item_ref']),
        lambda x: x['items'][0].update(state='approved'),
        lambda x: x['items'][0].update(state='not_reviewed'),
        lambda x: x['items'][0]['claims'][0].update(kind='execute'),
        lambda x: x['items'][0]['claims'][0].update(text='x' * 2049),
        lambda x: x['items'][0]['claims'][0].update(text='line one\nline two'),
        lambda x: x['items'][0]['claims'][0]['evidence_refs'].reverse(),
        lambda x: x['items'][0]['claims'][0]['evidence_refs'][0].update(evidence_ref=foreign),
        lambda x: x['items'][0]['claims'][0]['evidence_refs'][1].update(evidence_ref='0' * 64),
        lambda x: x['items'][0]['claims'][0]['evidence_refs'][1].update(kind='original_packet'),
        lambda x: x['items'][0]['claims'][0]['evidence_refs'].pop(),
        lambda x: x['items'][0]['claims'][0]['evidence_refs'].append(
            deepcopy(x['items'][0]['claims'][0]['evidence_refs'][1])),
        lambda x: x['items'][0]['claims'].append(deepcopy(x['items'][0]['claims'][0])),
    ):
        bad = deepcopy(value)
        mutate(bad)
        with pytest.raises(ValueError):
            response.project(packet, pin, extra, extra_pin, bad, response.digest(bad))


def test_missing_context_and_additional_evidence_declarations_remain_unknown(incremental):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    blank, declared = declarations(packet, extra)
    result = response.project(packet, pin, extra, extra_pin, blank, response.digest(blank))
    assert result['claim_count'] == 0
    assert result['state_counts']['not_reviewed'] == len(blank['items'])
    assert not result['question_answered']
    declared['items'][0].update(state='additional_evidence_needed', claims=[declared['items'][0]['claims'][1]])
    result = response.project(packet, pin, extra, extra_pin, declared, response.digest(declared))
    assert result['state_counts']['additional_evidence_needed'] == 1
    bad = deepcopy(declared)
    bad['items'][0]['claims'][0]['kind'] = 'describe_declared_change'
    with pytest.raises(ValueError):
        response.project(packet, pin, extra, extra_pin, bad, response.digest(bad))
    bad['items'][0]['state'] = 'clarification_proposed'
    with pytest.raises(ValueError):
        response.project(packet, pin, extra, extra_pin, bad, response.digest(bad))


def test_incremental_client_omits_original_packet_and_measures_actual_bytes(incremental):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    files, receipt = client.project(packet, pin, extra, extra_pin, client.MAX_BYTES)
    assert client.validate(packet, pin, extra, extra_pin, client.MAX_BYTES,
                           receipt, receipt[client.PIN]) == files
    prompt = files[client.PROMPT]
    assert supplement.canonical(extra) in prompt
    assert evidence.canonical(packet) not in prompt
    assert files[client.TEMPLATE] in prompt
    assert receipt['original_packet_byte_count_not_repeated'] == len(evidence.canonical(packet))
    assert receipt['prompt_byte_count'] == len(prompt)
    assert receipt['prompt_bytes_sha256'] == sha256(prompt).hexdigest()
    assert not receipt['original_packet_included']
    assert receipt['original_packet_context_required']
    assert not receipt['token_count_established']
    assert not receipt['provider_invoked']
    assert not receipt['prompt_injection_prevented']
    assert all(row['original_item_id'].encode() not in prompt for row in mapping)
    for value in (0, client.MIN_BYTES - 1, client.MAX_BYTES + 1):
        with pytest.raises(ValueError):
            client.project(packet, pin, extra, extra_pin, value)


def test_coordinator_reconciles_exact_private_source_reference(incremental):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    _, declared = declarations(packet, extra)
    returned = response.project(packet, pin, extra, extra_pin, declared, response.digest(declared))
    args = (packet, pin, source, source[index.PIN], mapping, spec, supplement.digest(spec),
            extra, extra_pin, returned, returned[response.PIN])
    result = intake.project(*args)
    assert result['state_counts']['not_supplemented'] == packet['selected_item_count'] - 1
    assert result['state_counts']['clarification_proposed'] == 1
    assert result['claim_count'] == 2
    assert result['citation_count'] == 3
    assert [row['item_id'] for row in result['items']] == [row['original_item_id'] for row in mapping]
    row = next(row for row in result['items'] if row['response_state'] == 'clarification_proposed')
    original, local = row['claims'][0]['source_citations']
    assert original['private_source_reference_sha256'] is None
    assert local['private_source_reference_sha256'] in [
        ref['source_reference_sha256'] for ref in spec['selected_references']]
    assert local['source_snapshot_ordinal'] is not None
    assert local['source_kind'] is not None
    assert not result['human_disposition_modified']
    assert not result['question_answered']
    assert not result['original_gate_resolved']
    bad = deepcopy(returned)
    bad['items'][0]['claims'][0]['action_authorized'] = True
    reseal(bad, response.PIN)
    with pytest.raises(ValueError):
        intake.project(*args[:-2], bad, bad[response.PIN])


def test_local_incremental_handoff_raw_import_and_report_verification(incremental, tmp_path, capsys):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    packet_path, _ = save(tmp_path / 'original-packet.json', packet)
    extra_path, _ = save(tmp_path / 'incremental-evidence.json', extra)
    args = (packet_path, pin, extra_path, extra_pin)
    handoff = clientop.preview(*args, client.MAX_BYTES, confirmed=True)
    root = tmp_path / 'incremental-handoff'
    assert clientop.retain(*args, client.MAX_BYTES, target=root,
                           expected=handoff[client.PIN], confirmed=True) == handoff
    assert clientop.retain(*args, client.MAX_BYTES, target=root,
                           expected=handoff[client.PIN], verify=True, confirmed=True) == handoff
    assert set(p.name for p in root.iterdir()) == set(clientop.LIMITS)
    assert str(tmp_path).encode() not in (root / client.PROMPT).read_bytes()
    blank, declared = declarations(packet, extra)
    template, template_receipt = op.template_preview(*args, confirmed=True)
    assert template == blank
    raw = json.dumps(declared, ensure_ascii=False, indent=2).encode()
    raw_path = tmp_path / 'raw-clarification.json'
    raw_path.write_bytes(raw)
    raw_path.chmod(0o600)
    raw_pin = sha256(raw).hexdigest()
    value, receipt = op.raw_preview(*args, raw_path, raw_pin, confirmed=True)
    assert value == declared
    declaration = tmp_path / 'canonical-clarification.json'
    declaration_pin = receipt['declaration_bytes_sha256']
    assert op.raw_retain(*args, raw_path, raw_pin, target=declaration, expected=declaration_pin,
                         confirmed=True) == receipt
    result = op.preview(*args, declaration, declaration_pin, confirmed=True)
    target = tmp_path / 'clarification-report.json'
    report_pin = result[response.PIN]
    assert report_pin == receipt['response_sha256']
    assert op.retain(*args, declaration, declaration_pin, target=target, expected=report_pin,
                     confirmed=True) == result
    assert op.inspect(*args, target, report_pin, confirmed=True) == result
    assert cli.main(['customer-pilot-followup-rounds-evidence-supplement-response', 'inspect',
                     '--packet', str(packet_path), '--packet-sha256', pin, '--supplement', str(extra_path),
                     '--supplement-sha256', extra_pin, '--response', str(target), '--response-sha256', report_pin,
                     '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == report_pin
    raw_path.write_bytes(raw + b' ')
    with pytest.raises(ValueError):
        op.raw_preview(*args, raw_path, raw_pin, confirmed=True)
    extra_path.write_bytes(extra_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.inspect(*args, target, report_pin, confirmed=True)


@pytest.mark.parametrize('raw', [b'{"items":[],"items":[]}', b'{"value":NaN}', b'[]', b'\xef\xbb\xbf{}',
                                  b'\xff', b''])
def test_raw_import_refuses_invalid_or_duplicate_json(raw):
    with pytest.raises((ValueError, UnicodeError)):
        op.decode_raw(raw, sha256(raw).hexdigest())


@pytest.mark.parametrize('route', ['customer-pilot-followup-rounds-evidence-supplement-client',
                                   'customer-pilot-followup-rounds-evidence-supplement-response',
                                   'customer-pilot-followup-rounds-evidence-supplement-intake'])
def test_new_routes_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
