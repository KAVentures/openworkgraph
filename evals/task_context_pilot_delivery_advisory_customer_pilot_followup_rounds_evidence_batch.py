"""Plan a complete explicit batch of bounded evidence-only advisory capsules.

The coordinator chooses the exact original queue items and disclosure mode.
The planner packs them in canonical queue order under measured canonical JSON
byte limits. This is not a token estimate, opportunity ranking or semantic
selection. No provider is invoked and nothing is sent to an external party.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-batch-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-batch.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_batch_sha256'
MAX_PACKETS = 32
MAX_SELECTED = MAX_PACKETS * evidence.MAX_ITEMS
MAX_TOTAL_PACKET_BYTES = MAX_PACKETS * evidence.MAX_BYTES
MAX_PLAN_BYTES = 16 * 1024 * 1024
MAX_SPEC_BYTES = 256 * 1024
FALSE_FIELDS = ('token_count_established', 'semantic_selection_performed',
                'provider_invoked', 'recipient_authenticated', 'original_gate_resolved',
                'execution_authorized', 'deployment_approved', 'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _validate_spec(value, expected, spec, spec_pin):
    queue.validate(value, expected)
    matrix.exact(spec, ('format', 'queue_sha256', 'batch_id', 'mode', 'selected_item_ids',
                        'max_items_per_packet', 'max_packet_bytes', 'max_packets',
                        'max_total_packet_bytes'))
    require(spec['format'] == SPEC and spec['queue_sha256'] == expected
            and matrix.pin(spec_pin) and digest(spec) == spec_pin
            and len(canonical(spec)) <= MAX_SPEC_BYTES,
            'Independent exact evidence batch specification required')
    matrix.label(spec['batch_id'])
    require(spec['mode'] in evidence.MODES, 'Explicit batch evidence disclosure mode required')
    per_packet = matrix.integer(spec['max_items_per_packet'], 1, evidence.MAX_ITEMS)
    per_bytes = matrix.integer(spec['max_packet_bytes'], evidence.MIN_BYTES, evidence.MAX_BYTES)
    packet_count = matrix.integer(spec['max_packets'], 1, MAX_PACKETS)
    matrix.integer(spec['max_total_packet_bytes'], per_bytes, min(MAX_TOTAL_PACKET_BYTES, per_bytes * packet_count))
    ids = spec['selected_item_ids']
    require(isinstance(ids, list) and 1 <= len(ids) <= min(MAX_SELECTED, per_packet * packet_count)
            and all(matrix.pin(ident) for ident in ids) and len(ids) == len(set(ids)),
            'Bounded distinct explicit batch item roster required')
    selected = set(ids)
    require(ids == [row['item_id'] for row in value['items'] if row['item_id'] in selected],
            'Batch selection must retain exact queue order')
    return spec


def specification(value, expected, batch_id, mode, selected_item_ids, *,
                  max_items_per_packet, max_packet_bytes, max_packets, max_total_packet_bytes):
    result = {'format': SPEC, 'queue_sha256': expected, 'batch_id': batch_id, 'mode': mode,
              'selected_item_ids': list(selected_item_ids), 'max_items_per_packet': max_items_per_packet,
              'max_packet_bytes': max_packet_bytes, 'max_packets': max_packets,
              'max_total_packet_bytes': max_total_packet_bytes}
    return _validate_spec(value, expected, result, digest(result))


def _capsule_id(spec_pin, ordinal):
    return 'batch-' + spec_pin[:40] + '-' + str(ordinal)


def _capsule(original, original_pin, report, report_pin, value, expected, spec, spec_pin, ordinal, ids):
    selection = evidence.specification(value, expected, _capsule_id(spec_pin, ordinal), spec['mode'],
                                       ids, spec['max_packet_bytes'])
    selection_pin = digest(selection)
    packet, mapping = evidence.project(original, original_pin, report, report_pin, value,
                                       expected, selection, selection_pin)
    return selection, packet, mapping


def _fit(*args):
    try:
        return _capsule(*args)
    except ValueError as exc:
        # This is the one expected size refusal from the existing producer.
        # All other validation errors propagate rather than masquerading as
        # a packet that merely needs a smaller population.
        if str(exc) != 'Explicit evidence selection exceeds byte budget; choose fewer items, no silent truncation':
            raise
        return None


def _packet_entry(ordinal, material):
    selection, packet, mapping = material
    raw = canonical(packet)
    return {'ordinal': ordinal, 'selection': deepcopy(selection),
            'selection_bytes_sha256': digest(selection),
            'packet_sha256': packet[evidence.PIN], 'packet_bytes_sha256': sha256(raw).hexdigest(),
            'packet_byte_count': len(raw), 'selected_item_count': len(mapping),
            'evidence_count': packet['evidence_count'],
            'mapping': deepcopy(mapping), 'external_distribution_authorized': False}


def project(original, original_pin, report, report_pin, value, expected, spec, spec_pin):
    _validate_spec(value, expected, spec, spec_pin)
    followup.validate(original, original_pin)
    require(value['followup_sha256'] == original_pin
            and value['rounds_sha256'] == report_pin
            and report.get(rounds.PIN) == report_pin,
            'Batch queue and original retained rounds differ')
    selected = spec['selected_item_ids']
    materials = []
    offset = 0
    while offset < len(selected):
        ordinal = len(materials) + 1
        require(ordinal <= spec['max_packets'], 'Explicit batch exceeds packet count budget')
        maximum = min(spec['max_items_per_packet'], len(selected) - offset)
        # All generated reference digests have constant length. Appending
        # an evidence item strictly increases canonical packet bytes: the
        # only shrinking scalar is the unselected count, by at most one
        # decimal digit. Probe the largest prefix first, then binary search.
        # This produces the same exact maximal prefixes as greedy packing
        # with far fewer repeated whole-inventory validations.
        def fit(count):
            return _fit(original, original_pin, report, report_pin, value, expected, spec, spec_pin,
                        ordinal, selected[offset:offset + count])

        retained = fit(maximum)
        chosen = maximum
        if retained is None:
            low, high = 1, maximum - 1
            retained = None
            chosen = 0
            while low <= high:
                middle = (low + high) // 2
                proposed = fit(middle)
                if proposed is None:
                    high = middle - 1
                else:
                    retained, chosen = proposed, middle
                    low = middle + 1
            require(retained is not None, 'One selected evidence item exceeds packet byte budget')
        materials.append(retained)
        offset += chosen
    entries = [_packet_entry(i, item) for i, item in enumerate(materials, 1)]
    total = sum(row['packet_byte_count'] for row in entries)
    require(total <= spec['max_total_packet_bytes'],
            'Explicit evidence batch exceeds total byte budget; no partial batch is produced')
    mapping = [row for entry in entries for row in entry['mapping']]
    require([row['original_item_id'] for row in mapping] == selected,
            'Batch failed to partition the exact original selected population')
    require(len({row['item_ref'] for row in mapping}) == len(mapping),
            'Repeated batch capsule item reference')
    selected_set = set(selected)
    priority_counts = Counter(row['queue_priority'] for row in value['items'] if row['item_id'] in selected_set)
    concern_counts = Counter(flag for row in value['items'] if row['item_id'] in selected_set for flag in row['concerns'])
    result = {'format': FORMAT, 'specification_bytes_sha256': spec_pin,
              'queue_sha256': expected, 'followup_sha256': original_pin, 'rounds_sha256': report_pin,
              'mode': spec['mode'], 'frozen_inventory_count': value['frozen_inventory_count'],
              'selected_item_count': len(selected), 'unselected_item_count': value['item_count'] - len(selected),
              'selected_queue_priority_counts': {key: priority_counts[key] for key in queue.PRIORITIES},
              'selected_concern_counts': {key: concern_counts[key] for key in queue.CONCERNS},
              'concern_counts_can_overlap': True, 'packet_count': len(entries),
              'total_packet_byte_count': total, 'total_evidence_count': sum(row['evidence_count'] for row in entries),
              'max_packets': spec['max_packets'], 'max_items_per_packet': spec['max_items_per_packet'],
              'max_packet_bytes': spec['max_packet_bytes'], 'max_total_packet_bytes': spec['max_total_packet_bytes'],
              'packets': entries, 'all_explicitly_selected_items_retained': True,
              'original_gate_state_counts': deepcopy(value['original_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_PLAN_BYTES, 'Private evidence batch plan exceeds byte budget')
    validate(result, result[PIN], spec, spec_pin)
    return result, [packet for _, packet, _ in materials]


def validate(plan, expected, spec, spec_pin):
    """Check exact plan shape and the declared partition; not original source truth."""
    matrix.exact(plan, ('format', 'specification_bytes_sha256', 'queue_sha256', 'followup_sha256', 'rounds_sha256',
                        'mode', 'frozen_inventory_count', 'selected_item_count', 'unselected_item_count',
                        'selected_queue_priority_counts', 'selected_concern_counts', 'concern_counts_can_overlap',
                        'packet_count', 'total_packet_byte_count', 'total_evidence_count', 'max_packets',
                        'max_items_per_packet', 'max_packet_bytes', 'max_total_packet_bytes', 'packets',
                        'all_explicitly_selected_items_retained', 'original_gate_state_counts',
                        'historical_adverse_no_longer_declared_count', *FALSE_FIELDS, PIN))
    require(plan['format'] == FORMAT and matrix.pin(expected) and plan[PIN] == expected
            and digest({key: row for key, row in plan.items() if key != PIN}) == expected
            and len(canonical(plan)) <= MAX_PLAN_BYTES and all(plan[key] is False for key in FALSE_FIELDS),
            'Exact nonauthorizing evidence batch plan required')
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and plan['specification_bytes_sha256'] == spec_pin,
            'Exact evidence batch specification differs')
    for key in ('queue_sha256', 'mode', 'max_items_per_packet', 'max_packet_bytes', 'max_packets', 'max_total_packet_bytes'):
        require(plan[key] == spec[key], 'Batch plan differs from explicit selection bounds')
    for key in ('queue_sha256', 'followup_sha256', 'rounds_sha256'):
        require(matrix.pin(plan[key]), 'Invalid retained batch source identity')
    require(plan['mode'] in evidence.MODES and plan['all_explicitly_selected_items_retained'] is True
            and plan['concern_counts_can_overlap'] is True, 'Invalid batch selection claims')
    count = matrix.integer(plan['packet_count'], 1, matrix.integer(plan['max_packets'], 1, MAX_PACKETS))
    per_count = matrix.integer(plan['max_items_per_packet'], 1, evidence.MAX_ITEMS)
    per_bytes = matrix.integer(plan['max_packet_bytes'], evidence.MIN_BYTES, evidence.MAX_BYTES)
    maximum = matrix.integer(plan['max_total_packet_bytes'], per_bytes, min(MAX_TOTAL_PACKET_BYTES, plan['max_packets'] * per_bytes))
    population = matrix.integer(plan['frozen_inventory_count'], 1, followup.MAX_ITEMS)
    selected = matrix.integer(plan['selected_item_count'], 1, min(population, MAX_SELECTED))
    require(plan['unselected_item_count'] == population - selected, 'Batch denominator differs')
    packets = plan['packets']
    require(isinstance(packets, list) and len(packets) == count, 'Invalid packet population')
    identities, refs, evidence_refs, packet_pins = [], [], [], []
    total = observations = 0
    for i, row in enumerate(packets, 1):
        matrix.exact(row, ('ordinal', 'selection', 'selection_bytes_sha256', 'packet_sha256', 'packet_bytes_sha256',
                          'packet_byte_count', 'selected_item_count', 'evidence_count', 'mapping',
                          'external_distribution_authorized'))
        require(row['ordinal'] == i and row['external_distribution_authorized'] is False,
                'Invalid nonauthorizing packet ordinal')
        for field in ('selection_bytes_sha256', 'packet_sha256', 'packet_bytes_sha256'):
            require(matrix.pin(row[field]), 'Invalid retained packet identity')
        packet_pins.append(row['packet_sha256'])
        selection = row['selection']
        matrix.exact(selection, ('format', 'queue_sha256', 'capsule_id', 'mode',
                                 'selected_item_ids', 'max_packet_bytes'))
        require(selection['format'] == evidence.SPEC and selection['queue_sha256'] == plan['queue_sha256']
                and selection['mode'] == plan['mode'] and selection['max_packet_bytes'] == per_bytes
                and selection['capsule_id'] == _capsule_id(spec_pin, i)
                and digest(selection) == row['selection_bytes_sha256'], 'Exact packet selection differs')
        n = matrix.integer(row['selected_item_count'], 1, per_count)
        mapping = row['mapping']
        require(isinstance(mapping, list) and len(mapping) == n
                and [item['original_item_id'] for item in mapping] == selection['selected_item_ids'],
                'Packet mapping population differs')
        observed = 0
        for item in mapping:
            matrix.exact(item, ('item_ref', 'original_item_id', 'evidence_refs'))
            ident, ref = item['original_item_id'], item['item_ref']
            require(matrix.pin(ident) and ref == evidence._item_ref(row['selection_bytes_sha256'], ident),
                    'Exact capsule item identity differs')
            roster = item['evidence_refs']
            require(isinstance(roster, list) and 2 <= len(roster) <= 4 + 2 * rounds.MAX_ROUNDS
                    and all(matrix.pin(pin) for pin in roster), 'Invalid original evidence reference roster')
            identities.append(ident)
            refs.append(ref)
            evidence_refs.extend(roster)
            observed += len(roster)
        require(row['evidence_count'] == observed, 'Packet evidence count differs')
        total += matrix.integer(row['packet_byte_count'], 1, per_bytes)
        observations += observed
    require(identities == spec['selected_item_ids'] and len(identities) == selected
            and len(set(identities)) == selected and len(set(refs)) == selected
            and len(set(evidence_refs)) == len(evidence_refs) and len(set(packet_pins)) == count,
            'Batch does not retain a distinct exact selected partition')
    require(plan['total_packet_byte_count'] == total <= maximum
            and plan['total_evidence_count'] == observations, 'Batch byte or evidence denominator differs')
    for field, roster in (('selected_queue_priority_counts', queue.PRIORITIES), ('selected_concern_counts', queue.CONCERNS)):
        matrix.exact(plan[field], roster)
        for n in plan[field].values():
            matrix.integer(n, 0, selected)
    require(sum(plan['selected_queue_priority_counts'].values()) == selected,
            'Selected priority count denominator differs')
    return plan
