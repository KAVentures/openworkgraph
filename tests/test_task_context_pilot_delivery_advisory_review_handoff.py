"""Portable handoff exposes copyable pins without changing original packet bytes."""
from copy import deepcopy
from hashlib import sha256

import pytest
from evals import task_context_pilot_delivery_advisory_review_handoff as handoff
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as worklist
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange import material


def raw_packet(kind):
    if kind == worklist.PACKET:
        args = material()
        packet = args[2]['packet']
    else:
        packet = {'format': handoff.MIXED, 'instructions': 'Selected observations only',
                  'selected_observation_count': 2, 'selected_observations_only': True,
                  'historical_completeness_verified': False, 'execution_authorized': False,
                  'observations': [{'reference': 'r001', 'view': 'test', 'facts': {'count': 1}},
                                   {'reference': 'r002', 'view': 'test', 'facts': {'count': 2}}],
                  'response_shape': {}}
    raw = handoff.canonical(packet)
    return raw, sha256(raw).hexdigest()


@pytest.mark.parametrize('kind', [handoff.MIXED, worklist.PACKET])
def test_exact_packet_digest_copy_and_schema(kind):
    raw, pin = raw_packet(kind)
    result = handoff.prepare(raw, pin)
    assert result['packet_bytes_sha256'] == pin
    assert handoff.canonical(result['packet']) == raw
    schema = result['return_json_schema']
    assert schema['properties']['packet_bytes_sha256']['enum'] == [pin]
    assert schema['properties']['dispositions']['minItems'] == 2
    assert schema['properties']['dispositions']['maxItems'] == 2
    prefix = 'r' if kind == handoff.MIXED else 't'
    assert schema['properties']['dispositions']['items']['properties']['reference']['enum'] == [prefix+'001', prefix+'002']
    assert schema['additionalProperties'] is False
    assert not result['execution_authorized'] and not result['external_distribution_authorized']
    assert handoff.verify(result, sha256(handoff.canonical(result)).hexdigest(), raw, pin) == result
    assert b'/secret/path' not in handoff.canonical(result)


@pytest.mark.parametrize('kind', [handoff.MIXED, worklist.PACKET])
def test_schema_accepts_expected_return_and_rejects_bad_pin(kind):
    # Optional independent schema conformance check. The runtime does not
    # depend on jsonschema and the original local validator remains final.
    jsonschema = pytest.importorskip('jsonschema')
    raw, pin = raw_packet(kind)
    schema = handoff.prepare(raw, pin)['return_json_schema']
    jsonschema.Draft202012Validator.check_schema(schema)
    if kind == worklist.PACKET:
        response = material()[5]
    else:
        response = {'format': handoff.MIXED_RETURN, 'packet_bytes_sha256': pin,
                    'dispositions': [{'reference': 'r001', 'state': 'need_more_context', 'rationale': 'Inspect', 'uncertainty': 'Missing'},
                                     {'reference': 'r002', 'state': 'no_suggestion', 'rationale': 'None', 'uncertainty': 'Missing'}],
                    'proposals': []}
    jsonschema.validate(response, schema)
    response = deepcopy(response)
    response['packet_bytes_sha256'] = '0'*64
    with pytest.raises(jsonschema.ValidationError): jsonschema.validate(response, schema)


@pytest.mark.parametrize('which', ['pin', 'noncanonical', 'duplicate', 'format', 'authority', 'reference', 'count', 'extra', 'budget'])
def test_invalid_packet_or_wrapper_budget_refused(which):
    raw, pin = raw_packet(handoff.MIXED)
    import json
    value = json.loads(raw)
    if which == 'pin': pin = '0'*64
    elif which == 'noncanonical': raw += b' '; pin = sha256(raw).hexdigest()
    elif which == 'duplicate': raw = b'{"format":"extra",' + raw[1:]; pin = sha256(raw).hexdigest()
    elif which == 'budget':
        with pytest.raises(ValueError): handoff.prepare(raw, pin, 0)
        return
    else:
        if which == 'format': value['format'] = 'unknown'
        elif which == 'authority': value['execution_authorized'] = True
        elif which == 'reference': value['observations'][1]['reference'] = 'r001'
        elif which == 'count': value['selected_observation_count'] = True
        else: value['private_mapping'] = {}
        raw = handoff.canonical(value); pin = sha256(raw).hexdigest()
    with pytest.raises(ValueError): handoff.prepare(raw, pin)


def test_retained_wrapper_cannot_change_schema_or_packet():
    raw, pin = raw_packet(worklist.PACKET)
    result = handoff.prepare(raw, pin)
    result['return_json_schema']['properties']['packet_bytes_sha256']['enum'] = ['0'*64]
    with pytest.raises(ValueError):
        handoff.verify(result, sha256(handoff.canonical(result)).hexdigest(), raw, pin)


def test_selected_contract_context_handoff_preserves_exact_packet_and_schema():
    from evals import task_context_pilot_delivery_advisory_investigation_worklist_context as context
    from test_task_context_pilot_delivery_advisory_investigation_worklist_context import material as context_material
    envelope, custody = context.prepare(*context_material())
    raw = handoff.canonical(envelope['packet'])
    value = handoff.prepare(raw, envelope['packet_bytes_sha256'])
    assert value['packet'] == envelope['packet']
    assert value['return_json_schema']['properties']['packet_bytes_sha256']['enum'] == [envelope['packet_bytes_sha256']]
    assert value['packet']['human_authored_text_may_contain_sensitive_data']
    assert custody[worklist.CUSTODY_PIN].encode() not in handoff.canonical(value)
    assert b'private-criterion' not in handoff.canonical(value)
    assert not value['external_distribution_authorized']
