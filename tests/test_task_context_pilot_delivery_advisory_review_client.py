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


@pytest.mark.parametrize('content', ['test-secret', 'prefix test-secret suffix'])
def test_provider_echoed_credential_refused(content):
    material = inputs()
    packet = material[3]['packet_bytes_sha256']
    raw = client.canonical({'packet_bytes_sha256': packet, 'rationale': content}).decode('ascii')
    with pytest.raises(ValueError, match='Credential appears'):
        invoke(material, lambda *_: response(packet, content=raw), confirmed=True)


def test_escaped_credential_in_nested_content_refused():
    raw, pin, body, request, approval = inputs()
    key = 'escape"key'
    content = client.canonical({'packet_bytes_sha256': request['packet_bytes_sha256'], 'nested': [{'text': key}]}).decode('ascii')
    with pytest.raises(ValueError, match='Credential appears'):
        client.send(raw, pin, request, request[client.PIN], approval, approval[client.APPROVAL_PIN], key,
                    confirmed=True, transport=lambda *_: response(request['packet_bytes_sha256'], content=content))


@pytest.mark.parametrize('key', [None, '', 'short', 'bad\nkey-value', 'bad key-value'])
def test_invalid_credential_never_reaches_transport(key):
    raw, pin, body, request, approval = inputs()
    with pytest.raises(ValueError):
        client.send(raw, pin, request, request[client.PIN], approval, approval[client.APPROVAL_PIN], key,
                    confirmed=True, transport=lambda *_: pytest.fail('transmitted'))


def test_request_content_containing_credential_is_never_transmitted():
    raw, pin = source()
    handoff = client.decode(raw, client.MAX_HANDOFF)
    handoff['packet']['text'] = 'test-secret'
    handoff['packet_bytes_sha256'] = client.digest(handoff['packet'])
    raw = client.canonical(handoff)
    pin = sha256(raw).hexdigest()
    _, request = client.prepare(raw, pin, 'https://api.example.com/v1/chat/completions', 'test-model')
    approval = client.approval(request, request[client.PIN], 'operator', '2027-01-01', confirmed=True)
    with pytest.raises(ValueError, match='Credential appears'):
        client.send(raw, pin, request, request[client.PIN], approval, approval[client.APPROVAL_PIN], 'test-secret',
                    confirmed=True, transport=lambda *_: pytest.fail('transmitted'))


def test_http_configuration_refuses_redirect_and_ambient_proxy(monkeypatch):
    from email.message import Message
    calls = []
    headers = Message()
    headers['Content-Type'] = 'application/json; charset=utf-8'

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size):
            assert size == client.MAX_RESPONSE + 1
            return b'{}'

    Response.headers = headers

    class Opener:
        def open(self, request, timeout):
            calls.append((request, timeout))
            return Response()

    def build(*handlers):
        assert handlers[0].proxies == {}
        assert isinstance(handlers[1], client.HTTPSHandler)
        assert handlers[2].redirect_request(None, None, 302, '', {}, 'https://other.example.com') is None
        return Opener()

    monkeypatch.setattr(client, 'build_opener', build)
    assert client._http('https://api.example.com/v1/chat/completions', b'{}', 'test-secret', 12) == b'{}'
    request, timeout = calls[0]
    assert timeout == 12 and request.get_method() == 'POST'
    assert request.get_header('Authorization') == 'Bearer test-secret'
    assert request.data == b'{}'
    assert len(calls) == 1


def test_transport_error_does_not_echo_secret(monkeypatch):
    from urllib.error import URLError

    class Opener:
        def open(self, *args, **kwargs):
            raise URLError('test-secret')

    monkeypatch.setattr(client, 'build_opener', lambda *_: Opener())
    with pytest.raises(ValueError) as error:
        client._http('https://api.example.com/v1/chat/completions', b'{}', 'test-secret', 12)
    assert 'test-secret' not in str(error.value)


@pytest.mark.parametrize('provided,state,counts', [
    (None, 'not_reported', (None, None, None)),
    ({'prompt_tokens': 100, 'completion_tokens': 30, 'total_tokens': 130, 'details': {}},
     'reported_consistent', (100, 30, 130)),
    ({'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}, 'reported_consistent', (0, 0, 0)),
    ({'prompt_tokens': True, 'completion_tokens': 30, 'total_tokens': 31}, 'unsupported_or_inconsistent', (None, None, None)),
    ({'prompt_tokens': 100, 'completion_tokens': 30, 'total_tokens': 129}, 'unsupported_or_inconsistent', (None, None, None)),
    ({'input_tokens': 100, 'output_tokens': 30}, 'unsupported_or_inconsistent', (None, None, None)),
    ({'prompt_tokens': -1, 'completion_tokens': 30, 'total_tokens': 29}, 'unsupported_or_inconsistent', (None, None, None)),
])
def test_provider_usage_is_optional_and_not_inferred(provided, state, counts):
    value = client.usage(client.canonical({'usage': provided}))
    assert value == dict(zip(('state', 'prompt_tokens', 'completion_tokens', 'total_tokens'), (state, *counts)))
    assert client._usage(value) == value


def test_receipt_records_local_transport_duration_and_declared_usage(monkeypatch):
    material = inputs()
    timestamps = iter((1000000, 124456789))
    monkeypatch.setattr(client, 'monotonic_ns', lambda: next(timestamps))
    envelope = client.decode(response(material[3]['packet_bytes_sha256']), client.MAX_RESPONSE)
    envelope['usage'] = {'prompt_tokens': 100, 'completion_tokens': 30, 'total_tokens': 130}
    content, receipt = invoke(material, lambda *_: client.canonical(envelope), confirmed=True)
    assert receipt['local_transport_elapsed_ms'] == 123
    assert receipt['provider_declared_usage']['total_tokens'] == 130
    assert not receipt['local_elapsed_independently_verified']
    assert not receipt['provider_usage_independently_verified']
    request, approval = material[3:]
    assert client.validate_transport_receipt(request, request[client.PIN], approval[client.APPROVAL_PIN],
                                             receipt, receipt[client.RESULT_PIN], content) == receipt


@pytest.mark.parametrize('which', ['elapsed', 'usage', 'usage_authority', 'elapsed_authority', 'count', 'response', 'extra'])
def test_resigned_invalid_transport_receipt_refused(which):
    material = inputs()
    request, approval = material[3:]
    content, receipt = invoke(material, lambda *_: response(request['packet_bytes_sha256']), confirmed=True)
    if which == 'elapsed': receipt['local_transport_elapsed_ms'] = True
    elif which == 'usage': receipt['provider_declared_usage']['total_tokens'] = 0
    elif which == 'usage_authority': receipt['provider_usage_independently_verified'] = True
    elif which == 'elapsed_authority': receipt['local_elapsed_independently_verified'] = True
    elif which == 'count': receipt['response_byte_count'] += 1
    elif which == 'response': receipt['response_bytes_sha256'] = '0' * 64
    else: receipt['provider_billing_verified'] = True
    receipt[client.RESULT_PIN] = client.digest({k: v for k, v in receipt.items() if k != client.RESULT_PIN})
    with pytest.raises(ValueError):
        client.validate_transport_receipt(request, request[client.PIN], approval[client.APPROVAL_PIN],
                                          receipt, receipt[client.RESULT_PIN], content)
