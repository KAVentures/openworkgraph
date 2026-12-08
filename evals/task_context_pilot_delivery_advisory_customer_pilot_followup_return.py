"""Independent local reviewer return for one exact retained packet.

A return is an explicit declaration, not proof of reviewer identity or source
truth. The packet and every note byte are independently pinned. A pending
declaration is distinct from a missing return and cannot imply clearance.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-return-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-return.v1'
PIN = 'advisory_customer_pilot_followup_return_sha256'
STATES = ('pending', *review.SUBMITTED)
MAX_BYTES = 4 * 1024 * 1024
MAX_NOTE_TOTAL = 8 * 1024 * 1024
FALSE_FIELDS = ('reviewer_identity_authenticated', 'note_truth_verified', 'original_gate_resolved',
                'deployment_approved', 'execution_authorized', 'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def template(packet, packet_pin):
    exchange.validate_packet(packet, packet_pin)
    return {'format': SPEC, 'packet_sha256': packet_pin, 'reviewer_label': packet['reviewer_label'],
            'rows': [{'review_item_id': row['review_item_id'], 'state': 'pending',
                      'review_date': None, 'note_bytes_sha256': None} for row in packet['items']]}


def validate_declaration(packet, packet_pin, declaration, declaration_pin):
    exchange.validate_packet(packet, packet_pin)
    matrix.exact(declaration, ('format', 'packet_sha256', 'reviewer_label', 'rows'))
    require(declaration['format'] == SPEC and declaration['packet_sha256'] == packet_pin
            and declaration['reviewer_label'] == packet['reviewer_label']
            and matrix.pin(declaration_pin) and digest(declaration) == declaration_pin
            and len(canonical(declaration)) <= MAX_BYTES, 'Exact reviewer return declaration required')
    rows = declaration['rows']
    require(isinstance(rows, list) and len(rows) == packet['item_count']
            and [row['review_item_id'] for row in rows] == [row['review_item_id'] for row in packet['items']],
            'Return must explicitly account for every packet item in exact order')
    pins = []
    for row in rows:
        matrix.exact(row, ('review_item_id', 'state', 'review_date', 'note_bytes_sha256'))
        require(row['state'] in STATES, 'Unsupported declared return state')
        if row['state'] == 'pending':
            require(row['review_date'] is None and row['note_bytes_sha256'] is None,
                    'Pending return item cannot contain a submitted note')
        else:
            review._date(row['review_date'])
            require(matrix.pin(row['note_bytes_sha256']), 'Exact submitted note digest required')
            pins.append(row['note_bytes_sha256'])
    require(len(set(pins)) == len(pins), 'Exact note bytes cannot support distinct packet items')
    return set(pins)


def note_filename(opaque):
    require(matrix.pin(opaque), 'Exact review item digest required')
    return 'note-' + opaque + '.txt'


def _note(raw, expected):
    require(type(raw) is bytes and 1 <= len(raw) <= review.MAX_NOTE_BYTES,
            'Invalid private review note size')
    require(sha256(raw).hexdigest() == expected, 'Declared review note bytes differ')
    # This is untrusted text; no execution or semantic interpretation.
    require(bool(raw.decode('utf-8', errors='strict').strip()), 'Empty review note refused')
    return len(raw)


def project(packet, packet_pin, declaration, declaration_pin, note_bytes):
    required = validate_declaration(packet, packet_pin, declaration, declaration_pin)
    require(isinstance(note_bytes, dict) and set(note_bytes) == required, 'Exact submitted note population required')
    sizes = {pin: _note(raw, pin) for pin, raw in note_bytes.items()}
    require(sum(sizes.values()) <= MAX_NOTE_TOTAL, 'Return note byte budget exceeded')
    rows = []
    for row in declaration['rows']:
        pin = row['note_bytes_sha256']
        rows.append({**deepcopy(row), 'note_byte_count': sizes[pin] if pin is not None else None,
                     'note_filename': note_filename(row['review_item_id']) if pin is not None else None})
    counts = Counter(row['state'] for row in rows)
    result = {'format': FORMAT, 'packet_sha256': packet_pin,
              'selection_sha256': packet['selection_sha256'], 'followup_sha256': packet['followup_sha256'],
              'base_review_sha256': packet['base_review_sha256'], 'declaration_sha256': declaration_pin,
              'reviewer_label': packet['reviewer_label'], 'item_count': len(rows),
              'state_counts': {state: counts[state] for state in STATES},
              'note_count': len(sizes), 'note_bytes_total': sum(sizes.values()), 'rows': rows,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Reviewer return report exceeds byte budget')
    return result


def validate_report(packet, packet_pin, result, expected, note_bytes):
    require(isinstance(result, dict) and matrix.pin(expected) and result.get(PIN) == expected
            and result.get('format') == FORMAT, 'Independent exact reviewer return digest required')
    declaration = {'format': SPEC, 'packet_sha256': packet_pin, 'reviewer_label': result['reviewer_label'],
                   'rows': [{key: row[key] for key in ('review_item_id', 'state', 'review_date', 'note_bytes_sha256')}
                            for row in result['rows']]}
    rebuilt = project(packet, packet_pin, declaration, result['declaration_sha256'], note_bytes)
    require(rebuilt == result, 'Retained reviewer return differs from exact reproduction')
    return result
