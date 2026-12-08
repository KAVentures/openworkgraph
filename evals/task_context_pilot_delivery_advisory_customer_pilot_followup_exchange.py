"""Reviewer-scoped local handoff for an exact private follow-up declaration.

Only explicitly selected, currently assigned items may be exported. A packet
is a review aid, never an identity credential, access grant, or instruction to
execute business operations. Original findings and gates are preserved.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-exchange-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-exchange.v1'
PIN = 'advisory_customer_pilot_followup_exchange_sha256'
MAX_SELECTED = 128
MAX_PACKETS = 32
MAX_BYTES = 4 * 1024 * 1024
MODES = ('category_only', 'exact_subject_and_detail')
FALSE_FIELDS = ('reviewer_identity_authenticated', 'access_authorized', 'original_gate_resolved',
                'deployment_approved', 'execution_authorized', 'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _unique(values, message):
    require(len(values) == len(set(values)), message)


def _selection(value, expected, reviewed, review_pin, declared, declared_pin):
    review.validate_report(value, expected, reviewed, review_pin)
    matrix.exact(declared, ('format', 'followup_sha256', 'base_review_sha256',
                           'exchange_id', 'mode', 'selected_item_ids'))
    require(declared['format'] == SPEC and declared['followup_sha256'] == expected
            and declared['base_review_sha256'] == review_pin and matrix.pin(declared_pin)
            and digest(declared) == declared_pin, 'Independent exact exchange selection required')
    matrix.label(declared['exchange_id'])
    require(declared['mode'] in MODES, 'Explicit handoff disclosure mode required')
    selected = declared['selected_item_ids']
    require(isinstance(selected, list) and 1 <= len(selected) <= MAX_SELECTED
            and all(matrix.pin(ident) for ident in selected), 'Bounded explicit selected items required')
    _unique(selected, 'Repeated exchange item identity')
    by_id = {row['item_id']: row for row in reviewed['items']}
    require(all(ident in by_id and by_id[ident]['declaration']['state'] == 'assigned'
                for ident in selected), 'Only exact currently assigned items may be selected')
    require(selected == [row['item_id'] for row in value['items'] if row['item_id'] in set(selected)],
            'Exchange selection must retain canonical original inventory order')
    return by_id


def specification(value, expected, reviewed, review_pin, exchange_id, mode, selected_item_ids):
    result = {'format': SPEC, 'followup_sha256': expected, 'base_review_sha256': review_pin,
              'exchange_id': exchange_id, 'mode': mode, 'selected_item_ids': list(selected_item_ids)}
    _selection(value, expected, reviewed, review_pin, result, digest(result))
    return result


def _opaque(selection_pin, reviewer, item):
    return digest({'selection_sha256': selection_pin, 'reviewer_label': reviewer, 'item_id': item})


def project(value, expected, reviewed, review_pin, declared, declared_pin):
    status = _selection(value, expected, reviewed, review_pin, declared, declared_pin)
    wanted = set(declared['selected_item_ids'])
    grouped = {}
    mapping = []
    for item in value['items']:
        ident = item['item_id']
        if ident not in wanted:
            continue
        row = status[ident]['declaration']
        recipient = row['reviewer_label']
        opaque = _opaque(declared_pin, recipient, ident)
        projected = {'review_item_id': opaque, 'kind': item['kind'], 'priority': item['priority'],
                     'declared_due_date': row['due_date'],
                     'subject': deepcopy(item['subject']) if declared['mode'] == MODES[1] else None,
                     'detail': deepcopy(item['detail']) if declared['mode'] == MODES[1] else None,
                     'original_gate_resolution_authorized': False}
        grouped.setdefault(recipient, []).append(projected)
        mapping.append({'item_id': ident, 'reviewer_label': recipient, 'review_item_id': opaque})
    require(1 <= len(grouped) <= MAX_PACKETS, 'Reviewer packet count exceeds budget')
    # Case variants must not inadvertently create separate declared recipients.
    _unique([label.casefold() for label in grouped], 'Ambiguous declared reviewer labels')
    packets = []
    for ordinal, (recipient, rows) in enumerate(grouped.items(), 1):
        packet = {'format': FORMAT, 'selection_sha256': declared_pin,
                  'followup_sha256': expected, 'base_review_sha256': review_pin,
                  'packet_ordinal': ordinal, 'reviewer_label': recipient,
                  'disclosure_mode': declared['mode'], 'item_count': len(rows), 'items': rows,
                  **dict.fromkeys(FALSE_FIELDS, False)}
        packet[PIN] = digest(packet)
        validate_packet(packet, packet[PIN])
        packets.append(packet)
    result = {'selection_sha256': declared_pin, 'followup_sha256': expected,
              'base_review_sha256': review_pin, 'frozen_inventory_count': value['item_count'],
              'assigned_inventory_count': sum(row['declaration']['state'] == 'assigned' for row in status.values()),
              'selected_item_count': len(mapping), 'packets': packets, 'mapping': mapping}
    require(len(canonical(result)) <= MAX_BYTES, 'Private exchange exceeds byte budget')
    return result


def validate_packet(value, expected):
    matrix.exact(value, ('format', 'selection_sha256', 'followup_sha256', 'base_review_sha256',
                         'packet_ordinal', 'reviewer_label', 'disclosure_mode', 'item_count', 'items',
                         *FALSE_FIELDS, PIN))
    require(value['format'] == FORMAT and matrix.pin(expected) and value[PIN] == expected
            and digest({key: item for key, item in value.items() if key != PIN}) == expected
            and all(value[key] is False for key in FALSE_FIELDS),
            'Exact nonauthorizing reviewer packet required')
    for key in ('selection_sha256', 'followup_sha256', 'base_review_sha256'):
        require(matrix.pin(value[key]), 'Invalid packet source digest')
    matrix.label(value['reviewer_label'])
    matrix.integer(value['packet_ordinal'], 1, MAX_PACKETS)
    require(value['disclosure_mode'] in MODES, 'Unsupported packet disclosure mode')
    rows = value['items']
    require(isinstance(rows, list) and len(rows) == matrix.integer(value['item_count'], 1, MAX_SELECTED),
            'Packet item population differs')
    for row in rows:
        matrix.exact(row, ('review_item_id', 'kind', 'priority', 'declared_due_date',
                           'subject', 'detail', 'original_gate_resolution_authorized'))
        require(matrix.pin(row['review_item_id']) and row['kind'] in followup.KINDS
                and row['priority'] in followup.PRIORITIES and row['original_gate_resolution_authorized'] is False,
                'Invalid packet item')
        review._date(row['declared_due_date'])
        if value['disclosure_mode'] == MODES[0]:
            require(row['subject'] is None and row['detail'] is None, 'Category-only packet exposes private detail')
        else:
            require(isinstance(row['subject'], dict) and isinstance(row['detail'], dict),
                    'Explicit exact subject and detail required')
    _unique([row['review_item_id'] for row in rows], 'Repeated packet review identity')
    require(len(canonical(value)) <= MAX_BYTES, 'Reviewer packet exceeds byte budget')
    return value


def packet_for(exchange, ordinal):
    matrix.integer(ordinal, 1, len(exchange['packets']))
    return deepcopy(exchange['packets'][ordinal - 1])


def summary(exchange):
    return {'selection_sha256': exchange['selection_sha256'], 'followup_sha256': exchange['followup_sha256'],
            'base_review_sha256': exchange['base_review_sha256'],
            'frozen_inventory_count': exchange['frozen_inventory_count'],
            'assigned_inventory_count': exchange['assigned_inventory_count'],
            'selected_item_count': exchange['selected_item_count'],
            'unselected_assigned_item_count': exchange['assigned_inventory_count'] - exchange['selected_item_count'],
            'packets': [{'packet_ordinal': packet['packet_ordinal'], 'packet_sha256': packet[PIN],
                         'item_count': packet['item_count']} for packet in exchange['packets']],
            'original_gate_resolved': False, 'external_distribution_authorized': False}
