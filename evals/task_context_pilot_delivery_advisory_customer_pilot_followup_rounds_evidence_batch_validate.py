"""Independent structural reconciliation for a retained batch intake.

The validator detects inconsistent retained counts, selection boundaries,
packet/response identities and question references. Only reproduction of the
original local packet and response bytes establishes their exact provenance.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
digest = matrix.digest
canonical = matrix.canonical
ITEM_FIELDS = ('item_id', 'original_queue_priority', 'original_concerns', 'packet_ordinal', 'packet_sha256',
               'item_ref', 'response_sha256', 'response_state', 'questions', 'question_count',
               'original_item_retained', 'reviewer_declaration_modified', 'original_gate_resolved',
               'action_authorized')
QUESTION_FIELDS = ('question_sha256', 'kind', 'question', 'source_evidence_refs', 'proposal_text_untrusted',
                   'human_review_required', 'action_authorized')


def _counts(value, keys, maximum):
    matrix.exact(value, keys)
    for count in value.values():
        matrix.integer(count, 0, maximum)
    return value


def _question(value, selected_refs):
    matrix.exact(value, QUESTION_FIELDS)
    require(matrix.pin(value['question_sha256']) and value['kind'] in response.QUESTION_KINDS
            and value['proposal_text_untrusted'] is True and value['human_review_required'] is True
            and value['action_authorized'] is False, 'Invalid untrusted batch question')
    response._text(value['question'])
    rows = value['source_evidence_refs']
    require(isinstance(rows, list) and 1 <= len(rows) <= 4 + 2 * rounds.MAX_ROUNDS,
            'Invalid batch question evidence population')
    refs = []
    for row in rows:
        matrix.exact(row, ('evidence_ref', 'kind', 'round_ordinal'))
        require(matrix.pin(row['evidence_ref']) and row['kind'] in evidence.EVIDENCE_KINDS,
                'Invalid exact advisory question reference')
        if row['kind'] in evidence.EVIDENCE_KINDS[2:5]:
            matrix.integer(row['round_ordinal'], 1, rounds.MAX_ROUNDS)
        else:
            require(row['round_ordinal'] is None, 'Invalid non-round evidence reference ordinal')
        refs.append(row['evidence_ref'])
    require(len(refs) == len(set(refs)), 'Repeated batch question evidence reference')
    if selected_refs is not None:
        require(refs == [ref for ref in selected_refs if ref in refs],
                'Question references differ from exact planned evidence population')


def validate(value, expected, *, plan=None, spec=None, queue_value=None):
    """Validate all retained arithmetic, optionally binding the original plan/queue."""
    matrix.exact(value, ('format', 'batch_sha256', 'specification_bytes_sha256', 'queue_sha256',
                         'followup_sha256', 'rounds_sha256', 'frozen_inventory_count', 'selected_item_count',
                         'packet_count', 'returned_packet_count', 'missing_packet_count', 'all_selected_packets_returned',
                         'state_counts', 'question_kind_counts', 'question_count', 'packets', 'items',
                         'original_gate_state_counts', 'historical_adverse_no_longer_declared_count',
                         'all_proposal_text_untrusted', 'human_review_required', *intake.FALSE_FIELDS, intake.PIN))
    require(value['format'] == intake.FORMAT and matrix.pin(expected) and value[intake.PIN] == expected
            and digest({key: row for key, row in value.items() if key != intake.PIN}) == expected
            and len(canonical(value)) <= intake.MAX_BYTES and all(value[key] is False for key in intake.FALSE_FIELDS)
            and value['all_proposal_text_untrusted'] is True and value['human_review_required'] is True,
            'Exact nonauthorizing retained batch response intake required')
    for key in ('batch_sha256', 'specification_bytes_sha256', 'queue_sha256', 'followup_sha256', 'rounds_sha256'):
        require(matrix.pin(value[key]), 'Invalid retained intake source identity')
    count = matrix.integer(value['frozen_inventory_count'], 1, followup.MAX_ITEMS)
    selected = matrix.integer(value['selected_item_count'], 1, min(count, batch.MAX_SELECTED))
    packet_count = matrix.integer(value['packet_count'], 1, batch.MAX_PACKETS)
    returned = matrix.integer(value['returned_packet_count'], 0, packet_count)
    require(value['missing_packet_count'] == packet_count - returned
            and value['all_selected_packets_returned'] is (returned == packet_count),
            'Retained packet return denominator differs')
    require((plan is None) == (spec is None), 'Complete optional exact plan and specification required')
    expected_by_id = {}
    if plan is not None:
        batch.validate(plan, value['batch_sha256'], spec, value['specification_bytes_sha256'])
        for key in ('queue_sha256', 'followup_sha256', 'rounds_sha256', 'frozen_inventory_count',
                    'selected_item_count', 'packet_count', 'original_gate_state_counts',
                    'historical_adverse_no_longer_declared_count'):
            require(value[key] == plan[key], 'Retained intake differs from exact batch plan')
        for entry in plan['packets']:
            for row in entry['mapping']:
                expected_by_id[row['original_item_id']] = (entry, row)
    if queue_value is not None:
        queue.validate(queue_value, value['queue_sha256'])
        for key in ('followup_sha256', 'rounds_sha256', 'frozen_inventory_count',
                    'original_gate_state_counts', 'historical_adverse_no_longer_declared_count'):
            require(value[key] == queue_value[key], 'Retained intake differs from exact original queue')
        require([row['item_id'] for row in value['items']] == [row['item_id'] for row in queue_value['items']],
                'Intake does not retain exact original queue order')
    checkpoints = value['packets']
    require(isinstance(checkpoints, list) and len(checkpoints) == packet_count,
            'Invalid exact retained packet population')
    by_ordinal = {}
    packet_pins, response_pins = set(), set()
    for ordinal, row in enumerate(checkpoints, 1):
        matrix.exact(row, ('ordinal', 'packet_sha256', 'response_sha256', 'response_present',
                          'selected_item_count', 'response_state_counts', 'question_count',
                          'original_gate_resolved'))
        require(row['ordinal'] == ordinal and matrix.pin(row['packet_sha256'])
                and row['packet_sha256'] not in packet_pins and type(row['response_present']) is bool
                and row['original_gate_resolved'] is False, 'Invalid retained packet checkpoint')
        packet_pins.add(row['packet_sha256'])
        n = matrix.integer(row['selected_item_count'], 1, evidence.MAX_ITEMS)
        matrix.integer(row['question_count'], 0, n * response.MAX_QUESTIONS)
        if row['response_present']:
            pin = row['response_sha256']
            require(matrix.pin(pin) and pin not in response_pins, 'Repeated retained response identity')
            response_pins.add(pin)
            require(sum(_counts(row['response_state_counts'], response.STATES, n).values()) == n,
                    'Returned packet state denominator differs')
        else:
            require(row['response_sha256'] is None and row['response_state_counts'] is None
                    and row['question_count'] == 0, 'Missing response cannot declare review or questions')
        if plan is not None:
            planned = plan['packets'][ordinal - 1]
            require(row['packet_sha256'] == planned['packet_sha256']
                    and n == planned['selected_item_count'], 'Retained packet differs from planned identity')
        by_ordinal[ordinal] = row
    require(len(response_pins) == returned and sum(row['selected_item_count'] for row in checkpoints) == selected,
            'Original selected packet population differs')
    items = value['items']
    require(isinstance(items, list) and len(items) == count, 'Original queue item denominator differs')
    original_ids, item_refs, question_pins = set(), set(), set()
    states, kinds = Counter(), Counter()
    packet_states = {ordinal: Counter() for ordinal in by_ordinal}
    packet_questions = Counter()
    for i, row in enumerate(items):
        matrix.exact(row, ITEM_FIELDS)
        ident = row['item_id']
        state = row['response_state']
        require(matrix.pin(ident) and ident not in original_ids and state in intake.STATES
                and row['original_queue_priority'] in queue.PRIORITIES
                and row['original_concerns'] == [flag for flag in queue.CONCERNS if flag in row['original_concerns']]
                and row['original_item_retained'] is True and row['reviewer_declaration_modified'] is False
                and row['original_gate_resolved'] is False and row['action_authorized'] is False,
                'Invalid nonauthorizing retained intake item')
        original_ids.add(ident)
        if queue_value is not None:
            original = queue_value['items'][i]
            require(row['original_queue_priority'] == original['queue_priority']
                    and row['original_concerns'] == original['concerns'],
                    'Original queue concern or priority differs')
        states[state] += 1
        questions = row['questions']
        require(isinstance(questions, list) and len(questions) == row['question_count'],
                'Invalid item question denominator')
        if state == 'questions_proposed':
            matrix.integer(row['question_count'], 1, response.MAX_QUESTIONS)
        else:
            require(not questions, 'Non-question state cannot carry questions')
        if state == intake.STATES[0]:
            require(all(row[key] is None for key in ('packet_ordinal', 'packet_sha256', 'item_ref', 'response_sha256'))
                    and ident not in expected_by_id, 'Unselected item cannot inherit a packet response')
            continue
        ordinal = matrix.integer(row['packet_ordinal'], 1, packet_count)
        checkpoint = by_ordinal[ordinal]
        ref = row['item_ref']
        require(row['packet_sha256'] == checkpoint['packet_sha256']
                and row['response_sha256'] == checkpoint['response_sha256']
                and matrix.pin(ref) and ref not in item_refs
                and ((state in response.STATES) if checkpoint['response_present'] else state == intake.STATES[1]),
                'Item response state or exact packet identity differs')
        item_refs.add(ref)
        selected_refs = None
        if plan is not None:
            require(ident in expected_by_id, 'Unplanned selected item')
            entry, mapped = expected_by_id[ident]
            require(entry['ordinal'] == ordinal and mapped['item_ref'] == ref,
                    'Selected item differs from exact planned packet mapping')
            selected_refs = mapped['evidence_refs']
        packet_states[ordinal][state] += 1
        packet_questions[ordinal] += len(questions)
        for question in questions:
            _question(question, selected_refs)
            require(question['question_sha256'] not in question_pins, 'Repeated question identity')
            question_pins.add(question['question_sha256'])
            kinds[question['kind']] += 1
    require(len(item_refs) == selected and states[intake.STATES[0]] == count - selected,
            'Original selected/unselected population differs')
    for ordinal, row in by_ordinal.items():
        expected_states = row['response_state_counts'] if row['response_present'] else {
            intake.STATES[1]: row['selected_item_count']}
        expected_nonzero = {key: n for key, n in expected_states.items() if n}
        require(dict(packet_states[ordinal]) == expected_nonzero
                and packet_questions[ordinal] == row['question_count'], 'Packet response state or question arithmetic differs')
    require(value['state_counts'] == {key: states[key] for key in intake.STATES}
            and value['question_kind_counts'] == {key: kinds[key] for key in response.QUESTION_KINDS}
            and value['question_count'] == len(question_pins), 'Retained intake question or item totals differ')
    return value
