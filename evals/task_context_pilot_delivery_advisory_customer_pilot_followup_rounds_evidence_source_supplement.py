"""Explicit bounded incremental evidence supplement for one existing capsule.

The coordinator selects original packet-scoped items and exact source
references after an independently reproduced human evidence-request
drilldown. The supplement uses the original opaque item references and
new supplement-scoped evidence references. No raw text, private paths,
coordinator mapping, or automatic external access is provided.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-source-supplement-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-source-supplement.v1'
PIN = 'advisory_customer_pilot_source_supplement_sha256'
MAX_REFERENCES = 128
MIN_BYTES = 4096
MAX_BYTES = 512 * 1024
MAX_SPEC_BYTES = 64 * 1024
MODES = ('category_only', 'exact_source')
FALSE_FIELDS = ('raw_note_bytes_included', 'reason_text_included', 'proposal_text_included',
                'original_source_system_bytes_read', 'source_truth_verified',
                'recipient_authenticated', 'original_gate_resolved', 'access_authorized',
                'execution_authorized', 'deployment_approved', 'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _selection(packet, packet_pin, source_index, index_pin, mapping, spec, spec_pin):
    evidence.validate_packet(packet, packet_pin)
    refs, members = query._index(source_index, index_pin)
    matrix.exact(spec, ('format', 'packet_sha256', 'source_index_sha256', 'mode',
                        'selected_references', 'max_supplement_bytes'))
    require(spec['format'] == SPEC and spec['packet_sha256'] == packet_pin
            and spec['source_index_sha256'] == index_pin and matrix.pin(spec_pin) and digest(spec) == spec_pin
            and source_index['followup_sha256'] == packet['followup_sha256']
            and source_index['frozen_inventory_count'] == packet['frozen_inventory_count']
            and len(canonical(spec)) <= MAX_SPEC_BYTES,
            'Independent exact related incremental supplement selection required')
    require(spec['mode'] in MODES and
            (packet['mode'] == 'exact_subject' or spec['mode'] == MODES[0]),
            'A supplement cannot increase original capsule disclosure without a new capsule')
    matrix.integer(spec['max_supplement_bytes'], MIN_BYTES, MAX_BYTES)
    require(isinstance(mapping, list) and len(mapping) == packet['selected_item_count']
            and [row['item_ref'] for row in mapping] == [row['item_ref'] for row in packet['items']],
            'Exact original packet mapping required')
    original = {}
    for row, item in zip(mapping, packet['items']):
        matrix.exact(row, ('item_ref', 'original_item_id', 'evidence_refs'))
        ident = row['original_item_id']
        require(matrix.pin(ident) and ident not in original
                and row['item_ref'] == evidence._item_ref(packet['selection_sha256'], ident)
                and row['evidence_refs'] == [obs['evidence_ref'] for obs in item['observations']],
                'Exact original packet item mapping differs')
        original[ident] = row['item_ref']
    allowed = {ref: {ident for ident in row['original_item_ids'] if ident in original}
               for ref, row in refs.items()}
    selected = spec['selected_references']
    require(isinstance(selected, list) and 1 <= len(selected) <= MAX_REFERENCES,
            'Explicit bounded supplemental evidence reference selection required')
    pairs = []
    for row in selected:
        matrix.exact(row, ('original_item_id', 'source_reference_sha256'))
        ident, pin = row['original_item_id'], row['source_reference_sha256']
        require(pin in allowed and ident in allowed[pin],
                'Supplemental source must belong to the exact selected packet item')
        pairs.append((ident, pin))
    require(len(set(pairs)) == len(pairs), 'Repeated exact supplemental source membership')
    original_order = {ident: i for i, ident in enumerate(original)}
    require(pairs == sorted(pairs, key=lambda pair: (original_order[pair[0]], pair[1])),
            'Supplemental sources must follow packet item order and exact reference digest order')
    return refs, original, pairs


def specification(packet, packet_pin, source_index, index_pin, mapping, mode, pairs, maximum):
    spec = {'format': SPEC, 'packet_sha256': packet_pin, 'source_index_sha256': index_pin,
            'mode': mode, 'selected_references': [
                {'original_item_id': ident, 'source_reference_sha256': pin} for ident, pin in pairs],
            'max_supplement_bytes': maximum}
    _selection(packet, packet_pin, source_index, index_pin, mapping, spec, digest(spec))
    return spec


def _body(source, mode):
    # Category-only observations retain the snapshot ordinal and declared
    # state, never exact locators, source hashes or business identifiers.
    # Exact-source mode is limited to the already exact-subject capsule.
    return {'snapshot_ordinal': source['snapshot_ordinal'], 'source_kind': source['source_kind'],
            'declared_state': query._state(source),
            'source_row_present': source['source_row_sha256'] is not None,
            'exact_source': deepcopy(source) if mode == MODES[1] else None}


def project(packet, packet_pin, source_index, index_pin, mapping, spec, spec_pin):
    refs, original, pairs = _selection(packet, packet_pin, source_index, index_pin, mapping, spec, spec_pin)
    by_item = {}
    for ident, pin in pairs:
        item_ref = original[ident]
        body = _body(refs[pin]['source'], spec['mode'])
        ref = digest({'supplement_selection_sha256': spec_pin, 'item_ref': item_ref,
                      'private_source_reference_sha256': pin, 'observation': body})
        by_item.setdefault(item_ref, []).append({'supplement_evidence_ref': ref, **body})
    items = [{'item_ref': row['item_ref'], 'supplement_evidence_count': len(by_item[row['item_ref']]),
              'observations': by_item[row['item_ref']], 'original_gate_resolved': False,
              'action_authorized': False}
             for row in packet['items'] if row['item_ref'] in by_item]
    counts = Counter(obs['source_kind'] for row in items for obs in row['observations'])
    result = {'format': FORMAT, 'packet_sha256': packet_pin, 'selection_sha256': spec_pin,
              'source_index_sha256': index_pin, 'mode': spec['mode'],
              'frozen_inventory_count': packet['frozen_inventory_count'],
              'original_packet_item_count': packet['selected_item_count'],
              'supplemented_packet_item_count': len(items),
              'unsupplemented_packet_item_count': packet['selected_item_count'] - len(items),
              'supplement_evidence_count': len(pairs),
              'source_kind_counts': {key: counts[key] for key in drill.SOURCE_KINDS},
              'original_packet_not_repeated': True, 'max_supplement_bytes': spec['max_supplement_bytes'],
              'items': items, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= spec['max_supplement_bytes'],
            'Explicit incremental supplement exceeds byte budget; no evidence silently truncated')
    validate_packet(packet, packet_pin, result, result[PIN])
    return result


def validate_packet(packet, packet_pin, value, expected):
    """Standalone shape check; coordinator must reproduce exact private mapping."""
    evidence.validate_packet(packet, packet_pin)
    matrix.exact(value, ('format', 'packet_sha256', 'selection_sha256', 'source_index_sha256', 'mode',
                        'frozen_inventory_count', 'original_packet_item_count', 'supplemented_packet_item_count',
                        'unsupplemented_packet_item_count', 'supplement_evidence_count', 'source_kind_counts',
                        'original_packet_not_repeated', 'max_supplement_bytes', 'items', *FALSE_FIELDS, PIN))
    require(value['format'] == FORMAT and value['packet_sha256'] == packet_pin
            and matrix.pin(expected) and value[PIN] == expected
            and digest({key: row for key, row in value.items() if key != PIN}) == expected
            and all(value[key] is False for key in FALSE_FIELDS)
            and value['original_packet_not_repeated'] is True,
            'Exact nonauthorizing incremental evidence supplement required')
    require(matrix.pin(value['selection_sha256']) and matrix.pin(value['source_index_sha256']),
            'Invalid retained supplement source identities')
    require(value['mode'] in MODES and (packet['mode'] == 'exact_subject' or value['mode'] == MODES[0]),
            'Supplement disclosure exceeds original packet')
    require(value['frozen_inventory_count'] == packet['frozen_inventory_count']
            and value['original_packet_item_count'] == packet['selected_item_count']
            and len(canonical(value)) <= matrix.integer(value['max_supplement_bytes'], MIN_BYTES, MAX_BYTES),
            'Original packet denominator or supplement byte budget differs')
    rows = value['items']
    n = matrix.integer(value['supplemented_packet_item_count'], 1, packet['selected_item_count'])
    require(isinstance(rows, list) and len(rows) == n
            and value['unsupplemented_packet_item_count'] == packet['selected_item_count'] - n,
            'Original packet supplement population differs')
    identities = [row['item_ref'] for row in rows]
    require(len(set(identities)) == n
            and identities == [row['item_ref'] for row in packet['items'] if row['item_ref'] in identities],
            'Supplement item references must retain exact original packet order')
    refs, counts = set(), Counter()
    for row in rows:
        matrix.exact(row, ('item_ref', 'supplement_evidence_count', 'observations',
                           'original_gate_resolved', 'action_authorized'))
        require(row['original_gate_resolved'] is False and row['action_authorized'] is False,
                'Supplement cannot authorize original review actions')
        observations = row['observations']
        require(isinstance(observations, list) and len(observations) == row['supplement_evidence_count']
                and 1 <= len(observations) <= MAX_REFERENCES, 'Invalid supplement observation population')
        for obs in observations:
            matrix.exact(obs, ('supplement_evidence_ref', 'snapshot_ordinal', 'source_kind',
                               'declared_state', 'source_row_present', 'exact_source'))
            ref = obs['supplement_evidence_ref']
            require(matrix.pin(ref) and ref not in refs and obs['source_kind'] in drill.SOURCE_KINDS
                    and obs['declared_state'] in query.STATES and type(obs['source_row_present']) is bool,
                    'Invalid retained supplemental evidence reference')
            matrix.integer(obs['snapshot_ordinal'], 1, 12)
            if value['mode'] == MODES[0]:
                require(obs['exact_source'] is None, 'Category-only supplement cannot include original source detail')
            else:
                index._reference(obs['exact_source'], 12)
                require(_body(obs['exact_source'], MODES[1]) ==
                        {key: item for key, item in obs.items() if key != 'supplement_evidence_ref'},
                        'Exact supplemental source projection differs')
            refs.add(ref)
            counts[obs['source_kind']] += 1
    require(len(refs) == matrix.integer(value['supplement_evidence_count'], 1, MAX_REFERENCES)
            and value['source_kind_counts'] == {key: counts[key] for key in drill.SOURCE_KINDS},
            'Supplement evidence count arithmetic differs')
    return value
