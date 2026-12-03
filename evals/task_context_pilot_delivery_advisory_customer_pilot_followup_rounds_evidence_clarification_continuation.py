"""Explicit next-supplement planning over frozen original request coverage.

This planner makes previously unselected retained source memberships
available for a human's explicit selection. It does not decide which
questions matter, rank evidence, resend data by default, or select new
source-system access. It reuses the established supplement schema and
original opaque packet references, so the existing clarification client
and response intake can consume the resulting supplement unchanged.

The inputs must be independently reproduced in the local operator.
Structural checks here are not a claim of source custody.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_sha256'
MAX_SELECTED = batch.MAX_PACKETS * supplement.MAX_REFERENCES
MAX_TOTAL_BYTES = batch.MAX_PACKETS * supplement.MAX_BYTES
MAX_SPEC_BYTES = 512 * 1024
MAX_PLAN_BYTES = 16 * 1024 * 1024
FALSE_FIELDS = ('automatic_selection_performed', 'semantic_relevance_inferred',
                'prior_review_transferred', 'new_source_system_evidence_established',
                'original_source_system_bytes_read', 'source_truth_verified',
                'question_answered', 'original_gate_resolved', 'access_authorized',
                'execution_authorized', 'deployment_approved', 'external_distribution_authorized',
                'provider_invoked', 'recipient_authenticated')
STATES = ('unselected', 'selected_not_cited', 'selected_and_cited')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _logical(value, pin, field, fmt, limit):
    require(isinstance(value, dict) and value.get('format') == fmt
            and matrix.pin(pin) and value.get(field) == pin
            and digest({key: row for key, row in value.items() if key != field}) == pin
            and len(canonical(value)) <= limit,
            'Independent exact retained continuation source required')


def _context(report, expected, requested, requested_pin, material):
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    _logical(report, expected, coverage.PIN, coverage.FORMAT, coverage.MAX_BYTES)
    _logical(requested, requested_pin, questionop.PIN, questionop.FORMAT, questionop.MAX_BYTES)
    require(all(report.get(key) is False for key in coverage.FALSE_FIELDS)
            and all(requested.get(key) is False for key in ('question_answered', 'source_truth_verified',
                    'original_gate_resolved', 'execution_authorized', 'external_distribution_authorized'))
            and report['question_drilldown_sha256'] == requested_pin
            and report['source_index_sha256'] == requested['source_index_sha256']
            and report['question_review_sha256'] == requested['question_review_sha256']
            and report['batch_intake_sha256'] == requested['intake_sha256']
            and report['followup_sha256'] == requested['followup_sha256']
            and report['frozen_inventory_count'] == requested['frozen_inventory_count'],
            'Combined coverage and frozen original request differ')
    require(isinstance(material, (tuple, list)) and len(material) == 6,
            'Exact reproduced original batch material required')
    original, rounds, queue, batch_spec, plan, packets = material
    batch.validate(plan, plan[batch.PIN], batch_spec, digest(batch_spec))
    require(plan['followup_sha256'] == requested['followup_sha256']
            and plan['frozen_inventory_count'] == requested['frozen_inventory_count']
            and isinstance(packets, list) and len(packets) == plan['packet_count'],
            'Original retained batch and human request inventory differ')
    source_index = requested['source_index']
    refs, order = query._index(source_index, requested['source_index_sha256'])
    require(source_index[index.PIN] == report['source_index_sha256']
            and source_index['followup_sha256'] == plan['followup_sha256']
            and source_index['frozen_inventory_count'] == plan['frozen_inventory_count'],
            'Original retained source index differs from frozen batch')
    membership = {row['item_id']: row['source_reference_sha256s']
                  for row in source_index['item_memberships']}
    question_by_item = {}
    seen_questions = set()
    for row in requested['question_links']:
        ident, item = row['question_sha256'], row['item_id']
        require(matrix.pin(ident) and ident not in seen_questions and item in membership
                and row['source_reference_sha256s'] == membership[item],
                'Exact original human request source membership differs')
        seen_questions.add(ident)
        question_by_item.setdefault(item, []).append(ident)
    require(len(seen_questions) == report['original_selected_question_count'] == requested['selected_question_count']
            and set(question_by_item) == set(order),
            'Original selected question and source item denominators differ')
    session_count = matrix.integer(report['session_count'], 2, coverage.MAX_SESSIONS)
    packet_by_item = {}
    packet_material = {}
    for entry, packet in zip(plan['packets'], packets):
        pin = entry['packet_sha256']
        evidence.validate_packet(packet, pin)
        raw = canonical(packet)
        require(sha256(raw).hexdigest() == entry['packet_bytes_sha256']
                and len(raw) == entry['packet_byte_count']
                and packet['selection_sha256'] == entry['selection_bytes_sha256']
                and packet['selected_item_count'] == len(entry['mapping']),
                'Exact retained original packet differs from planned packet')
        packet_material[pin] = (entry, packet)
        for mapped, packet_row in zip(entry['mapping'], packet['items']):
            ident = mapped['original_item_id']
            require(ident not in packet_by_item and mapped['item_ref'] == packet_row['item_ref']
                    and mapped['item_ref'] == evidence._item_ref(packet['selection_sha256'], ident)
                    and mapped['evidence_refs'] == [row['evidence_ref'] for row in packet_row['observations']],
                    'Exact original packet item membership differs')
            packet_by_item[ident] = pin
    require(set(order) <= set(packet_by_item),
            'A selected original evidence request is absent from the retained batch')
    # Every retained prior session must refer to an exact packet in the
    # original batch; no new packet can be derived from proposal content.
    prior_packets = {row['packet_sha256'] for row in report['sessions']}
    require(prior_packets <= set(packet_material)
            and len(prior_packets) == report['distinct_original_packet_count'],
            'Prior coverage session refers to a foreign original packet')
    rows = report['items']
    require(isinstance(rows, list) and [row['item_id'] for row in rows] == order
            and len(rows) == report['original_requested_item_count'],
            'Exact original combined coverage item roster differs')
    by_pair = {}
    for row in rows:
        ident = row['item_id']
        original_refs = membership[ident]
        observed = row['source_memberships']
        require([entry['source_reference_sha256'] for entry in observed] == original_refs
                and row['original_retained_source_reference_count'] == len(original_refs),
                'Combined retained source membership denominator differs')
        selected_pins, cited_pins = [], []
        for entry in observed:
            pin = entry['source_reference_sha256']
            source = refs[pin]['source']
            selected = entry['selected_session_ordinals']
            cited = entry['cited_session_ordinals']
            for ordinals in (selected, cited):
                require(isinstance(ordinals, list) and all(type(n) is int and 1 <= n <= session_count for n in ordinals)
                        and ordinals == sorted(set(ordinals)), 'Invalid retained source session roster')
            require(set(cited) <= set(selected) and entry['item_id'] == ident
                    and entry['selected_session_count'] == len(selected)
                    and entry['cited_session_count'] == len(cited)
                    and entry['snapshot_ordinal'] == source['snapshot_ordinal']
                    and entry['source_kind'] == source['source_kind']
                    and entry['declared_state'] == query._state(source),
                    'Combined source state or session membership differs')
            if selected:
                selected_pins.append(pin)
            if cited:
                cited_pins.append(pin)
            state = STATES[2] if cited else STATES[1] if selected else STATES[0]
            by_pair[ident, pin] = {'item_id': ident, 'source_reference_sha256': pin,
                                  'packet_sha256': packet_by_item[ident],
                                  'snapshot_ordinal': source['snapshot_ordinal'],
                                  'source_kind': source['source_kind'], 'declared_state': query._state(source),
                                  'source_row_present': source['source_row_sha256'] is not None,
                                  'coverage_state': state, 'selected_session_ordinals': list(selected),
                                  'cited_session_ordinals': list(cited),
                                  'original_question_sha256s': list(question_by_item[ident])}
        require(row['selected_source_reference_sha256s'] == selected_pins
                and row['cited_source_reference_sha256s'] == cited_pins
                and row['unselected_source_reference_sha256s'] == [pin for pin in original_refs if pin not in selected_pins],
                'Combined coverage selection/citation arithmetic differs')
    counts = Counter(row['coverage_state'] for row in by_pair.values())
    require(len(by_pair) == report['original_source_membership_count']
            and counts[STATES[0]] == report['unselected_source_membership_count']
            and counts[STATES[1]] + counts[STATES[2]] == report['selected_source_membership_count']
            and counts[STATES[2]] == report['cited_source_membership_count'],
            'Combined original source membership totals differ')
    # Original packet item order, then source digest order, matches
    # the established supplement specification exactly.
    ordered = []
    for entry in plan['packets']:
        for mapped in entry['mapping']:
            ident = mapped['original_item_id']
            for pin in sorted(membership.get(ident, [])):
                ordered.append((ident, pin))
    require(set(ordered) == set(by_pair) and len(ordered) == len(by_pair),
            'Original packet source membership order differs')
    return {'report': report, 'requested': requested, 'source_index': source_index,
            'plan': plan, 'packet_material': packet_material,
            'by_pair': by_pair, 'order': ordered, 'counts': counts}


def _inventory(context):
    report, plan = context['report'], context['plan']
    rows = []
    for entry in plan['packets']:
        pin = entry['packet_sha256']
        local = [deepcopy(context['by_pair'][pair]) for pair in context['order']
                 if context['by_pair'][pair]['packet_sha256'] == pin]
        counts = Counter(row['coverage_state'] for row in local)
        rows.append({'packet_ordinal': entry['ordinal'], 'packet_sha256': pin,
                     'original_packet_item_count': entry['selected_item_count'],
                     'prior_session_ordinals': [row['session_ordinal'] for row in report['sessions']
                                               if row['packet_sha256'] == pin],
                     'requested_source_membership_count': len(local),
                     'membership_state_counts': {key: counts[key] for key in STATES},
                     'unselected_memberships': [{**row, 'previous_membership_row_sha256': digest(row)}
                                                for row in local if row['coverage_state'] == STATES[0]]})
    return {'coverage_sha256': report[coverage.PIN], 'original_batch_sha256': plan[batch.PIN],
            'question_drilldown_sha256': report['question_drilldown_sha256'],
            'frozen_inventory_count': report['frozen_inventory_count'],
            'original_packet_count': plan['packet_count'],
            'prior_session_count': report['session_count'],
            'original_source_membership_count': len(context['order']),
            'membership_state_counts': {key: context['counts'][key] for key in STATES},
            'packets_with_unselected_memberships_count': sum(bool(row['unselected_memberships']) for row in rows),
            'packets': rows, **dict.fromkeys(FALSE_FIELDS, False)}


def inventory(report, expected, requested, requested_pin, material):
    return _inventory(_context(report, expected, requested, requested_pin, material))


def _spec(context, spec, expected):
    matrix.exact(spec, ('format', 'coverage_sha256', 'original_batch_sha256', 'question_drilldown_sha256',
                        'selected_memberships', 'mode', 'max_supplement_bytes', 'max_total_supplement_bytes'))
    report, plan = context['report'], context['plan']
    require(spec['format'] == SPEC and matrix.pin(expected) and digest(spec) == expected
            and spec['coverage_sha256'] == report[coverage.PIN]
            and spec['original_batch_sha256'] == plan[batch.PIN]
            and spec['question_drilldown_sha256'] == report['question_drilldown_sha256']
            and len(canonical(spec)) <= MAX_SPEC_BYTES,
            'Independent exact continuation selection required')
    require(spec['mode'] in supplement.MODES
            and (plan['mode'] == 'exact_subject' or spec['mode'] == supplement.MODES[0]),
            'Continuation cannot increase original capsule disclosure')
    per = matrix.integer(spec['max_supplement_bytes'], supplement.MIN_BYTES, supplement.MAX_BYTES)
    matrix.integer(spec['max_total_supplement_bytes'], per, min(MAX_TOTAL_BYTES, per * plan['packet_count']))
    selected = spec['selected_memberships']
    require(isinstance(selected, list) and 1 <= len(selected) <= min(MAX_SELECTED, context['counts'][STATES[0]]),
            'Explicit bounded unselected source membership selection required')
    pairs = []
    for row in selected:
        matrix.exact(row, ('item_id', 'source_reference_sha256', 'previous_membership_row_sha256'))
        pair = row['item_id'], row['source_reference_sha256']
        require(pair in context['by_pair']
                and context['by_pair'][pair]['coverage_state'] == STATES[0]
                and row['previous_membership_row_sha256'] == digest(context['by_pair'][pair]),
                'Continuation may select only exact previously unselected retained source memberships')
        pairs.append(pair)
    selected_set = set(pairs)
    require(len(pairs) == len(selected_set)
            and pairs == [pair for pair in context['order'] if pair in selected_set],
            'Explicit continuation selection must retain exact original packet and reference order')
    return pairs


def _specification(context, selections, mode, per, total):
    report, plan = context['report'], context['plan']
    require(isinstance(selections, (tuple, list)) and all(isinstance(row, (tuple, list)) and len(row) == 3 for row in selections),
            'Complete explicit guarded continuation membership required')
    spec = {'format': SPEC, 'coverage_sha256': report[coverage.PIN],
            'original_batch_sha256': plan[batch.PIN], 'question_drilldown_sha256': report['question_drilldown_sha256'],
            'selected_memberships': [dict(zip(('item_id', 'source_reference_sha256',
                                               'previous_membership_row_sha256'), row)) for row in selections],
            'mode': mode, 'max_supplement_bytes': per, 'max_total_supplement_bytes': total}
    _spec(context, spec, digest(spec))
    return spec


def specification(report, expected, requested, requested_pin, material, selections, mode, per, total):
    return _specification(_context(report, expected, requested, requested_pin, material), selections, mode, per, total)


def _project(context, spec, expected):
    pairs = _spec(context, spec, expected)
    report, plan = context['report'], context['plan']
    grouped = {}
    for pair in pairs:
        grouped.setdefault(context['by_pair'][pair]['packet_sha256'], []).append(pair)
    source_index = context['source_index']
    prior_supplements = {row['supplement_sha256'] for row in report['sessions']}
    selected_ref_ids = {pin for _, pin in pairs}
    entries, products = [], []
    total_bytes = 0
    for ordinal, (packet_pin, chosen) in enumerate(grouped.items(), 1):
        entry, packet = context['packet_material'][packet_pin]
        require(len(chosen) <= supplement.MAX_REFERENCES,
                'Too many selected references for one original packet; explicitly select a smaller population')
        selection = supplement.specification(packet, packet_pin, source_index, source_index[index.PIN],
                                             entry['mapping'], spec['mode'], chosen, spec['max_supplement_bytes'])
        selection_pin = digest(selection)
        result = supplement.project(packet, packet_pin, source_index, source_index[index.PIN],
                                    entry['mapping'], selection, selection_pin)
        require(result[supplement.PIN] not in prior_supplements,
                'Continuation would recreate an already retained supplement')
        raw = canonical(result)
        total_bytes += len(raw)
        entries.append({'ordinal': ordinal, 'original_packet_ordinal': entry['ordinal'],
                        'packet_sha256': packet_pin, 'selection_bytes_sha256': selection_pin,
                        'supplement_sha256': result[supplement.PIN], 'supplement_bytes_sha256': sha256(raw).hexdigest(),
                        'supplement_byte_count': len(raw), 'selected_source_membership_count': len(chosen),
                        'selected_distinct_source_reference_count': len({pin for _, pin in chosen}),
                        'selected_memberships': [{'item_id': ident, 'source_reference_sha256': pin}
                                                 for ident, pin in chosen],
                        'external_distribution_authorized': False})
        products.append((selection, result))
    require(total_bytes <= spec['max_total_supplement_bytes'],
            'Continuation exceeds explicit total supplement byte limit; no membership silently omitted')
    before = context['counts'][STATES[0]]
    result = {'format': FORMAT, 'specification_bytes_sha256': expected, 'coverage_sha256': report[coverage.PIN],
              'question_drilldown_sha256': report['question_drilldown_sha256'],
              'original_batch_sha256': plan[batch.PIN], 'frozen_inventory_count': report['frozen_inventory_count'],
              'prior_session_count': report['session_count'], 'original_packet_count': plan['packet_count'],
              'original_source_membership_count': len(context['order']),
              'previously_unselected_source_membership_count': before,
              'explicitly_selected_source_membership_count': len(pairs),
              'explicitly_selected_distinct_source_reference_count': len(selected_ref_ids),
              'unselected_membership_count_if_retained_and_reconciled': before - len(pairs),
              'prior_selected_membership_count': len(context['order']) - before,
              'supplement_count': len(entries), 'total_supplement_byte_count': total_bytes,
              'max_supplement_bytes': spec['max_supplement_bytes'],
              'max_total_supplement_bytes': spec['max_total_supplement_bytes'],
              'mode': spec['mode'], 'supplements': entries,
              'all_explicitly_selected_memberships_retained': True,
              'coverage_report_modified': False, 'original_packet_repeated': False,
              'new_session_completed': False, 'coverage_reconciled_after_export': False,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_PLAN_BYTES, 'Private continuation plan exceeds byte budget')
    return result, products


def project(report, expected, requested, requested_pin, material, spec, spec_pin):
    return _project(_context(report, expected, requested, requested_pin, material), spec, spec_pin)


def validate_report(report, expected, requested, requested_pin, material, spec, spec_pin, result, result_pin):
    rebuilt, products = project(report, expected, requested, requested_pin, material, spec, spec_pin)
    require(matrix.pin(result_pin) and result.get(PIN) == result_pin and rebuilt == result,
            'Exact retained continuation plan differs from source reproduction')
    return products
