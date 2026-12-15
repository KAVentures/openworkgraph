"""Portable JSON-schema handoff for an independently reproduced advisory packet.

This wrapper never changes the original packet bytes or original return
schema. It is not a provider request, transport, or disclosure permission.
The caller must reproduce the minimized packet and its private custody.
"""
from copy import deepcopy
from hashlib import sha256
import json

from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange as worklist
from . import task_context_pilot_delivery_advisory_investigation_worklist_context as context

FORMAT = 'openworkgraph.delivery-advisory-review-handoff.v1'
MIXED = 'openworkgraph.delivery-advisory-mixed-review-packet.v1'
MIXED_RETURN = 'openworkgraph.delivery-advisory-mixed-review-return.v1'
MIXED_STATES = ('suggest_investigation', 'need_more_context', 'no_suggestion')
MIXED_PURPOSES = ('inspect_original_exception', 'reconcile_retained_declaration',
                  'inspect_advice_disagreement', 'request_original_evidence',
                  'review_missingness', 'other_human_review')
MAX_HANDOFF = 160 * 1024
MIN_HANDOFF = 4096
MAX_PACKET = 128 * 1024
MAX_PROPOSALS = 32
INSTRUCTIONS = ('Use only the supplied minimized observations. Copy packet_bytes_sha256 verbatim. '
                'Return one disposition per selected reference. Do not execute actions or infer authorization. '
                'The JSON schema checks structure only; exact reference coverage and additional semantic '
                'consistency constraints are checked by the original local return validator.')
require = scope.require
canonical = scope.canonical
exact = scope.exact


def _enum(values):
    return {'type': 'string', 'enum': list(values)}


def _object(fields):
    return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}


def _array(items, minimum, maximum, unique=False):
    value = {'type': 'array', 'items': items, 'minItems': minimum, 'maxItems': maximum}
    if unique:
        value['uniqueItems'] = True
    return value


def _schema(kind, expected, refs):
    text = {'type': 'string', 'minLength': 1, 'maxLength': 1000}
    disposition = {'reference': _enum(refs), 'rationale': text, 'uncertainty': deepcopy(text)}
    if kind == MIXED:
        disposition['state'] = _enum(MIXED_STATES)
        proposals = _object({'proposal_number': {'type': 'integer', 'minimum': 1, 'maximum': MAX_PROPOSALS},
                             'purpose': _enum(MIXED_PURPOSES), 'references': _array(_enum(refs), 1, len(refs), True),
                             'suggested_human_investigation': deepcopy(text), 'uncertainty': deepcopy(text)})
        fields = {'format': _enum((MIXED_RETURN,)), 'packet_bytes_sha256': _enum((expected,)),
                  'dispositions': _array(_object(disposition), len(refs), len(refs)),
                  'proposals': _array(proposals, 0, MAX_PROPOSALS)}
    else:
        require(kind in (worklist.PACKET, context.PACKET), 'Unsupported advisory packet kind')
        disposition['advice'] = _enum(worklist.ADVICE)
        disposition['priority'] = _enum(worklist.PRIORITIES)
        fields = {'format': _enum((worklist.RETURN,)), 'packet_bytes_sha256': _enum((expected,)),
                  'dispositions': _array(_object(disposition), len(refs), len(refs))}
    return {'$schema': 'https://json-schema.org/draft/2020-12/schema', **_object(fields)}


def _decode(raw):
    def pairs(items):
        value = {}
        for key, item in items:
            require(key not in value, 'Duplicate original JSON packet key')
            value[key] = item
        return value
    value = json.loads(raw.decode('ascii'), object_pairs_hook=pairs)
    require(isinstance(value, dict) and canonical(value) == raw, 'Exact canonical minimized packet bytes required')
    return value


def prepare(raw, expected, max_bytes=MAX_HANDOFF):
    """Wrap only independently reproduced minimized packet bytes."""
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_PACKET
            and scope.facts.pin(expected) and sha256(raw).hexdigest() == expected,
            'Independent exact original packet byte digest required')
    scope.facts.integer(max_bytes, MIN_HANDOFF, MAX_HANDOFF)
    packet = _decode(raw)
    kind = packet['format']
    require(kind in (MIXED, worklist.PACKET, context.PACKET) and packet['execution_authorized'] is False
            and packet['historical_completeness_verified'] is False,
            'Only a minimized nonauthorizing advisory packet can be wrapped')
    observations = packet['observations']
    if kind == MIXED:
        exact(packet, ('format', 'instructions', 'selected_observation_count', 'selected_observations_only',
                       'historical_completeness_verified', 'execution_authorized', 'observations', 'response_shape'))
        count, prefix, maximum = packet['selected_observation_count'], 'r', 64
        require(packet['selected_observations_only'] is True, 'Mixed packet must be explicitly selected only')
    else:
        keys = ('format', 'challenge', 'instructions', 'selected_task_count', 'total_current_task_count',
                'observations', 'response_shape', 'historical_completeness_verified',
                'execution_authorized', 'external_distribution_authorized')
        if kind == context.PACKET:
            keys += ('context_instructions', 'human_authored_text_may_contain_sensitive_data', 'measurement_truth_verified')
            require(packet['context_instructions'] == context.INSTRUCTIONS
                    and packet['human_authored_text_may_contain_sensitive_data'] is True
                    and packet['measurement_truth_verified'] is False,
                    'Original selected contract context warnings differ')
        exact(packet, keys)
        count, prefix, maximum = packet['selected_task_count'], 't', worklist.MAX_SELECTION
        require(packet['external_distribution_authorized'] is False
                and packet['response_shape'] == worklist.response_shape(), 'Original worklist packet contract differs')
        worklist._challenge(packet['challenge'])
        scope.facts.integer(packet['total_current_task_count'], count, 64)
    scope.facts.integer(count, 1, maximum)
    require(isinstance(observations, list) and len(observations) == count,
            'Original selected packet denominator differs')
    refs = [f'{prefix}{n:03d}' for n in range(1, count + 1)]
    require([row['reference'] for row in observations] == refs,
            'Original selected packet reference population differs')
    result = {'format': FORMAT, 'packet_bytes_sha256': expected, 'packet': packet,
              'return_json_schema': _schema(kind, expected, refs), 'instructions': INSTRUCTIONS,
              'provider_delivery_verified': False, 'external_distribution_authorized': False,
              'execution_authorized': False}
    require(len(canonical(result)) <= max_bytes, 'Complete handoff exceeds explicit byte budget')
    return result


def verify(value, expected, raw, packet_pin, max_bytes=MAX_HANDOFF):
    require(scope.facts.pin(expected) and sha256(canonical(value)).hexdigest() == expected
            and canonical(value) == canonical(prepare(raw, packet_pin, max_bytes)),
            'Retained handoff differs from exact independently reproduced packet')
    return value
