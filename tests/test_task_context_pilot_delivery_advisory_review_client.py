from copy import deepcopy
from hashlib import sha256
import pytest
from evals import task_context_pilot_delivery_advisory_review_client as client


def source():
    packet = {'format': 'test', 'observations': [{'reference': 't001'}]}
    value = {'format': client.HANDOFF, 'packet_bytes_sha256': client.digest(packet), 'packet': packet,
             'return_json_schema': {}, 'instructions': 'Copy digest', 'provider_delivery_verified': False,
             'external_distribution_authorized': False, 'execution_authorized': False}
    raw = client.canonical(value)
    return raw, sha256(raw).hexdigest()


def inputs():
    raw, pin = source()
    body, request = client.prepare(raw, pin, 'https://api.example.com/v1/chat/completions', 'test-model')
    approval = client.approval(request, request[client.PIN], 'operator', '2027-01-01', confirmed=True)
    return raw, pin, body, request, approval


def response(packet_pin, **changes):
    row = {'role': 'assistant', 'content': ' {"packet_bytes_sha256":"' + packet_pin + '"} '}
    row.update(changes)
    return client.canonical({'choices': [{'finish_reason': 'stop', 'message': row}]})


def invoke(material, transport, **kwargs):
    raw, pin, _, request, approval = material
    return client.send(raw, pin, request, request[client.PIN], approval, approval[client.APPROVAL_PIN], 'test-secret',
                       transport=transport, **kwargs)


def test_exact_request_and_one_mocked_transport():
    material = inputs()
    raw, pin, body, request, approval = material
    calls = []

    def transport(url, data, key, timeout):
        calls.append((url, data, key, timeout))
        return response(request['packet_bytes_sha256'])

    content, receipt = invoke(material, transport, confirmed=True)
    assert calls == [(request['endpoint'], body, 'test-secret', 60)]
    assert client.decode(body, client.MAX_REQUEST)['messages'][1]['content'] == raw.decode('ascii')
    assert client.decode(content, client.MAX_CONTENT)['packet_bytes_sha256'] == request['packet_bytes_sha256']
    assert receipt['response_bytes_sha256'] == sha256(content).hexdigest()
    assert b'test-secret' not in client.canonical(receipt)
    assert not receipt['original_return_schema_verified'] and not receipt['execution_authorized']


@pytest.mark.parametrize('url', ['http://api.example.com/v1/chat/completions', 'https://user@api.example.com/v1/chat/completions',
    'https://api.example.com:443/v1/chat/completions', 'https://API.example.com/v1/chat/completions',
    'https://api.example.com/v1/chat/completions?x=1', 'https://api.example.com/v1/chat/completions#x',
    'https://api.example.com/v1/../chat/completions', 'https://127.0.0.1/chat/completions',
    'https://localhost/chat/completions', 'https://api.example.com//chat/completions',
    'https://api.example.com/%2e/chat/completions', 'https://api.example.com/chat/completions\n'])
def test_invalid_destination(url):
    raw, pin = source()
    with pytest.raises(ValueError):
        client.prepare(raw, pin, url, 'test-model')


@pytest.mark.parametrize('field,value', [('endpoint', 'https://other.example.com/v1/chat/completions'),
    ('model', 'different'), ('request_bytes_sha256', '0' * 64), ('private_reviewer_label', '../bad'),
    ('exact_disclosure_intent_declared', False), ('execution_authorized', True)])
def test_changed_approval_never_reaches_transport(field, value):
    raw, pin, body, request, approval = inputs()
    approval[field] = value
    approval[client.APPROVAL_PIN] = client.digest({k: v for k, v in approval.items() if k != client.APPROVAL_PIN})
    with pytest.raises(ValueError):
        invoke((raw, pin, body, request, approval), lambda *_: pytest.fail('transmitted'), confirmed=True)


def test_unconfirmed_or_stale_request_never_reaches_transport():
    material = inputs()
    with pytest.raises(ValueError):
        invoke(material, lambda *_: pytest.fail('transmitted'))
    material[3]['model'] = 'another'
    with pytest.raises(ValueError):
        invoke(material, lambda *_: pytest.fail('transmitted'), confirmed=True)


@pytest.mark.parametrize('change', [{'tool_calls': [{}]}, {'function_call': {'name': 'x'}}, {'refusal': 'no'},
    {'role': 'user'}, {'content': '```json\n{}\n```'}, {'content': '{"packet_bytes_sha256":"wrong"}'},
    {'content': '{"x":1,"x":2}'}, {'content': None}])
def test_unusable_provider_response_refused(change):
    material = inputs()
    with pytest.raises(ValueError):
        invoke(material, lambda *_: response(material[3]['packet_bytes_sha256'], **change), confirmed=True)


def test_incomplete_multiple_and_oversize_response_refused():
    material = inputs()
    raw = response(material[3]['packet_bytes_sha256'])
    parsed = client.decode(raw, client.MAX_RESPONSE)
    parsed['choices'][0]['finish_reason'] = 'length'
    for value in (client.canonical(parsed), client.canonical({'choices': parsed['choices'] * 2}), b'x' * (client.MAX_RESPONSE + 1)):
        with pytest.raises(ValueError):
            invoke(material, lambda *_: value, confirmed=True)


def test_transport_failure_has_no_automatic_retry():
    material = inputs()
    calls = []

    def transport(*args):
        calls.append(args)
        raise ValueError('mock error')

    with pytest.raises(ValueError):
        invoke(material, transport, confirmed=True)
    assert len(calls) == 1
