"""Exercise the retained worklist client with a mocked provider, never a network call."""
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_worklist_advice_review_operator as human
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from evals import task_context_pilot_delivery_advisory_review_client as client
from evals import task_context_pilot_delivery_advisory_review_handoff as handoff
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared, selected_context
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain


URL = 'https://api.example.com/v1/chat/completions'
MODEL = 'mock-model'
KEY = 'fake-provider-secret'


def prepare(source, tmp_path):
    preview = clientop.preview(source, URL, MODEL, confirmed=True)
    assert not preview['network_request_attempted']
    request_root = tmp_path / 'request'
    pin = preview['receipt'][client.PIN]
    result = clientop.export(source, URL, MODEL, 4096, handoff.MAX_HANDOFF,
                             request_root, pin, confirmed=True)
    assert result == preview['receipt']
    assert clientop.verify_request(source, request_root, pin, confirmed=True) == result
    args = (source, request_root, pin, handoff.MAX_HANDOFF)
    approval_path = tmp_path / 'approval.json'
    approval = clientop.declare(*args, 'operator', '2027-01-08', approval_path, confirmed=True)
    return (*args, approval_path, approval[client.APPROVAL_PIN], tmp_path / 'result'), result


@pytest.fixture
def approved(prepared, tmp_path):
    args, original, artifact = prepared
    request_args, receipt = prepare(args[:4], tmp_path)
    return request_args, receipt, args[4].read_bytes(), artifact


def provider(content, calls):
    def invoke(url, body, key, timeout):
        calls.append((url, body, key, timeout))
        return client.canonical({'id': 'private-provider-id', 'choices': [
            {'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': content.decode('utf-8')}}]})
    return invoke


def test_exact_request_and_response_into_ordinary_human_review(approved, tmp_path):
    args, receipt, raw, artifact = approved
    previous = scoped.inspect(*args[0][:2], confirmed=True)
    calls = []
    result = clientop.send(*args, KEY, confirmed=True, transport=provider(raw, calls))
    assert len(calls) == 1
    assert calls[0] == (URL, (args[1] / clientop.REQUEST).read_bytes(), KEY, 60)
    assert set(p.name for p in args[-1].iterdir()) == set(clientop.RESULT_FILES)
    assert (args[-1] / clientop.RESPONSE).read_bytes() == raw
    assert result['original_return_schema_verified'] and not result['semantic_advice_verified']
    assert not result['provider_delivery_independently_verified'] and not result['execution_authorized']
    assert clientop.verify(*args, result[clientop.PIN], confirmed=True) == result
    assert len(calls) == 1
    for path in args[-1].iterdir():
        assert KEY.encode() not in path.read_bytes()
        assert b'private-provider-id' not in path.read_bytes()
    body = calls[0][1]
    for private in (str(tmp_path), str(artifact), args[0][1], previous['latest_plan_sha256']):
        assert private.encode() not in body
    source = (*args[0], args[-1] / clientop.RESPONSE, result['response_bytes_sha256'])
    report = args[-1] / clientop.RETURN_REPORT
    assert retained.verify_return(*source, report, result['return_report_sha256'], confirmed=True)[exchange.PIN] == result['return_report_sha256']
    template = human.preview_template(source, report, result['return_report_sha256'], 'reviewer', confirmed=True)
    assert template['declaration']['tasks'][0]['state'] == 'pending'
    assert scoped.inspect(*args[0][:2], confirmed=True) == previous


@pytest.mark.parametrize('which', ['request', 'receipt', 'approval', 'artifact', 'scope'])
def test_tampering_is_refused_before_network_boundary(approved, which):
    args, receipt, raw, artifact = approved
    target = {'request': args[1] / clientop.REQUEST, 'receipt': args[1] / clientop.REQUEST_RECEIPT,
              'approval': args[4], 'artifact': artifact, 'scope': args[0][0]}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        clientop.send(*args, KEY, confirmed=True, transport=lambda *_: pytest.fail('transmitted'))
    assert not args[-1].exists()


def test_explicit_transmission_confirmation_and_credential_required(approved):
    args, _, _, _ = approved
    for key, confirmed in ((KEY, False), (None, True), ('bad\nkey', True)):
        with pytest.raises(ValueError):
            clientop.send(*args, key, confirmed=confirmed, transport=lambda *_: pytest.fail('transmitted'))
        assert not args[-1].exists()


def test_interrupted_attempt_blocks_same_directory_retry(approved):
    args, _, _, _ = approved
    calls = []

    def interrupted(*values):
        calls.append(values)
        raise ValueError('mock timeout')

    with pytest.raises(ValueError):
        clientop.send(*args, KEY, confirmed=True, transport=interrupted)
    assert len(calls) == 1
    assert set(p.name for p in args[-1].iterdir()) == {clientop.ATTEMPT_FILE}
    marker = json.loads((args[-1] / clientop.ATTEMPT_FILE).read_bytes())
    assert marker['request_may_have_been_transmitted']
    assert not marker['automatic_retry_authorized']
    with pytest.raises(ValueError):
        clientop.send(*args, KEY, confirmed=True, transport=interrupted)
    assert len(calls) == 1


def test_schema_invalid_response_cannot_be_promoted(approved):
    args, receipt, _, _ = approved
    raw = client.canonical({'packet_bytes_sha256': receipt['packet_bytes_sha256'], 'wrong': True})
    calls = []
    with pytest.raises(ValueError):
        clientop.send(*args, KEY, confirmed=True, transport=provider(raw, calls))
    assert len(calls) == 1
    assert (args[-1] / clientop.RESPONSE).read_bytes() == raw
    assert not (args[-1] / clientop.RECEIPT).exists()
    assert not (args[-1] / clientop.RETURN_REPORT).exists()


@pytest.mark.parametrize('which', clientop.RESULT_FILES)
def test_result_verification_refuses_changed_bytes(approved, which):
    args, _, raw, _ = approved
    calls = []
    result = clientop.send(*args, KEY, confirmed=True, transport=provider(raw, calls))
    target = args[-1] / which
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        clientop.verify(*args, result[clientop.PIN], confirmed=True)
    assert len(calls) == 1


def test_selected_context_is_explicitly_part_of_exact_reviewed_bytes(selected_context, tmp_path):
    args, root, receipt, _ = selected_context
    source = (*args[:2], root, receipt[retained.PIN])
    request_args, request = prepare(source, tmp_path)
    packet = json.loads(json.loads((request_args[1] / clientop.REQUEST).read_bytes())['messages'][1]['content'])['packet']
    assert 'selected_contract_context' in packet['observations'][0]
    assert request['packet_bytes_sha256'] == receipt['packet_bytes_sha256']
    assert not request['external_distribution_authorized']


def test_cli_has_separate_disclosure_and_transmission_confirmations():
    parser = clientop._parser()
    for name in ('preview', 'export', 'verify-request', 'declare', 'send', 'verify', 'inspect-attempt'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
    with pytest.raises(SystemExit):
        parser.parse_args(['send', '--confirm-local'])


def test_inspect_partial_attempt_never_recontacts_provider(approved):
    args, _, _, _ = approved
    calls = []

    def interrupted(*values):
        calls.append(values)
        raise ValueError('mock timeout')

    with pytest.raises(ValueError):
        clientop.send(*args, KEY, confirmed=True, transport=interrupted)
    before = (args[-1] / clientop.ATTEMPT_FILE).read_bytes()
    inspection = clientop.inspect_attempt(*args, confirmed=True)
    assert inspection['outcome'] == 'incomplete_attempt'
    assert inspection['stages'][0]['state'] == 'locally_reproduced'
    assert all(row['state'] == 'absent' for row in inspection['stages'][1:])
    assert inspection['request_may_have_been_transmitted']
    assert not inspection['nontransmission_established']
    assert not inspection['automatic_retry_authorized']
    assert (args[-1] / clientop.ATTEMPT_FILE).read_bytes() == before
    assert len(calls) == 1


def test_inspect_completed_attempt_distinguishes_independent_receipt_pin(approved):
    args, _, raw, _ = approved
    calls = []
    result = clientop.send(*args, KEY, confirmed=True, transport=provider(raw, calls))
    inspection = clientop.inspect_attempt(*args, confirmed=True)
    assert inspection['complete_local_receipt_reproduced']
    assert not inspection['complete_receipt_independently_pinned']
    assert inspection['complete_result_sha256'] == result[clientop.PIN]
    assert inspection['stages'][1]['state'] == 'packet_binding_checked_only'
    pinned = clientop.inspect_attempt(*args, expected=result[clientop.PIN], confirmed=True)
    assert pinned['complete_receipt_independently_pinned']
    wrong = clientop.inspect_attempt(*args, expected='0' * 64, confirmed=True)
    assert wrong['outcome'] == 'invalid_retained_stage'
    assert not wrong['complete_local_receipt_reproduced']
    assert len(calls) == 1


def test_inspect_unexpected_names_and_missing_predecessor(approved):
    args, _, raw, _ = approved
    calls = []
    result = clientop.send(*args, KEY, confirmed=True, transport=provider(raw, calls))
    (args[-1] / clientop.TRANSPORT_RECEIPT).unlink()
    (args[-1] / 'private-unexpected-filename').write_text('private unexpected content')
    inspection = clientop.inspect_attempt(*args, expected=result[clientop.PIN], confirmed=True)
    assert inspection['outcome'] == 'unexpected_entries'
    assert inspection['unexpected_entry_count'] == 1
    assert inspection['stages'][2]['state'] == 'absent'
    assert all(row['state'] == 'present_unverified_predecessor' for row in inspection['stages'][3:])
    assert b'private-unexpected-filename' not in client.canonical(inspection)
    assert not inspection['complete_local_receipt_reproduced']
    assert len(calls) == 1
