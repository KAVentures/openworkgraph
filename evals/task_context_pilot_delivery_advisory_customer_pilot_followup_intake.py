"""Reconcile reviewer returns into a new candidate declaration without adoption."""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_return as returned
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-intake.v1'
PIN = 'advisory_customer_pilot_followup_intake_sha256'
MAX_BYTES = 16 * 1024 * 1024
STATES = ('unselected', 'selected_missing_return', 'selected_pending', 'selected_submitted')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def project(value, expected, base, base_pin, selection, selection_pin, returns, inspection_date):
    """Returns is an exact packet-pin map of (report, independent pin, note bytes)."""
    original = exchange.project(value, expected, base, base_pin, selection, selection_pin)
    day = review._date(inspection_date)
    require(day >= review._date(base['declared_inspection_date']),
            'Candidate declared inspection date precedes original review')
    packets = {packet[exchange.PIN]: packet for packet in original['packets']}
    require(isinstance(returns, dict) and set(returns) <= set(packets),
            'Return does not belong to an exact selected reviewer packet')
    notes = {}
    base_notes = {}
    for row in base['items']:
        pin = row['declaration']['note_bytes_sha256']
        if pin is not None:
            base_notes[pin] = row['retained_note_byte_count']
    mapped = {}
    packet_summaries = []
    for packet_pin, packet in packets.items():
        record = returns.get(packet_pin)
        if record is None:
            for row in packet['items']:
                mapped[row['review_item_id']] = (None, None)
            packet_summaries.append({'packet_sha256': packet_pin, 'return_sha256': None,
                                     'packet_item_count': packet['item_count'],
                                     'declared_return_item_count': 0, 'return_present': False})
            continue
        report, pin, raw_notes = record
        returned.validate_report(packet, packet_pin, report, pin, raw_notes)
        for key, raw in raw_notes.items():
            require(key not in base_notes and key not in notes,
                    'Returned note duplicates another retained review note')
            notes[key] = raw
        for row in report['rows']:
            mapped[row['review_item_id']] = (row, pin)
        packet_summaries.append({'packet_sha256': packet_pin, 'return_sha256': pin,
                                 'packet_item_count': packet['item_count'],
                                 'declared_return_item_count': report['item_count'], 'return_present': True})
    require(sum(len(raw) for raw in notes.values()) + sum(base_notes.values()) <= review.MAX_TOTAL_NOTE_BYTES,
            'Combined candidate review note byte budget exceeded')
    by_original = {row['item_id']: row for row in original['mapping']}
    candidate = {'format': review.SPEC, 'followup_sha256': expected, 'rows': []}
    states = []
    for row in base['items']:
        declared = deepcopy(row['declaration'])
        ident = declared['item_id']
        item = by_original.get(ident)
        return_pin = None
        if item is None:
            state = STATES[0]
        else:
            result, return_pin = mapped[item['review_item_id']]
            require(declared['state'] == 'assigned', 'Original submitted declaration cannot be overwritten')
            if result is None:
                state = STATES[1]
            elif result['state'] == 'pending':
                state = STATES[2]
            else:
                state = STATES[3]
                require(review._date(result['review_date']) <= day,
                        'Returned review date follows candidate inspection date')
                declared.update(state=result['state'], review_date=result['review_date'],
                                note_bytes_sha256=result['note_bytes_sha256'])
        candidate['rows'].append(declared)
        states.append({'item_id': ident, 'state': state, 'original_state': row['declaration']['state'],
                       'candidate_state': declared['state'], 'return_sha256': return_pin,
                       'original_gate_resolved': False})
    sizes = {**base_notes, **{pin: len(raw) for pin, raw in notes.items()}}
    candidate_pin = digest(candidate)
    candidate_report = review.project(value, expected, candidate, candidate_pin, sizes, inspection_date)
    counts = Counter(row['state'] for row in states)
    require(sum(counts.values()) == value['item_count']
            and sum(counts[state] for state in STATES[1:]) == original['selected_item_count'],
            'Original intake inventory reconciliation differs')
    report = {'format': FORMAT, 'followup_sha256': expected, 'base_review_sha256': base_pin,
              'selection_sha256': selection_pin, 'candidate_declaration_sha256': candidate_pin,
              'candidate_review_sha256': candidate_report[review.PIN],
              'declared_inspection_date': inspection_date, 'frozen_inventory_count': value['item_count'],
              'selected_item_count': original['selected_item_count'],
              'state_counts': {state: counts[state] for state in STATES},
              'packets': packet_summaries, 'items': states,
              'new_note_count': len(notes), 'retained_original_note_count': len(base_notes),
              'candidate_note_bytes_total': sum(sizes.values()),
              'all_selected_packets_returned': all(row['return_present'] for row in packet_summaries),
              'all_selected_items_submitted': counts[STATES[3]] == original['selected_item_count'],
              'candidate_adopted': False, 'original_declaration_modified': False,
              'reviewer_identity_authenticated': False, 'note_truth_verified': False,
              'original_gate_resolved': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Private intake report exceeds byte budget')
    return report, candidate, candidate_report, notes
