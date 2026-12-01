"""Explicit local review and freshness of untrusted worklist advice.

A human disposition records intent to inspect, seek context or dismiss;
none of those declarations authorizes a task, revises evidence, or
changes an investigation plan. Freshness is exact source correspondence.
"""
from collections import Counter
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

DECLARATION = 'openworkgraph.delivery-advisory-investigation-worklist-advice-review-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-worklist-advice-review.v1'
PIN = 'advisory_investigation_worklist_advice_review_sha256'
FRESHNESS = 'openworkgraph.delivery-advisory-investigation-worklist-advice-freshness.v1'
FRESHNESS_PIN = 'advisory_investigation_worklist_advice_freshness_sha256'
STATES = ('pending', 'inspect_locally', 'seek_additional_context', 'dismiss')
FRESHNESS_STATES = ('exact_original_scope', 'same_worklist_distinct_scope', 'current_worklist_changed',
                    'new_plan_same_contract', 'task_contract_changed', 'task_not_in_current_plan')
MAX_DECLARATION = 256 * 1024
MAX_REPORT = 512 * 1024
require = scope.require
canonical = scope.canonical
digest = scope.digest
exact = scope.exact
pin = scope.facts.pin


def _source(report, expected, worklist, worklist_pin):
    exchange._pinned(report, expected, exchange.PIN, exchange.REPORT)
    original = exchange._source(worklist, worklist_pin)
    require(report['worklist_sha256'] == worklist_pin
            and report['current_plan_sha256'] == worklist['current_plan_sha256']
            and report['lineage_progress_sha256'] == worklist['lineage_progress_sha256']
            and all(pin(report[key]) for key in ('scope_sha256', 'retained_exchange_sha256',
                'private_custody_sha256', 'packet_bytes_sha256', 'response_bytes_sha256'))
            and all(report.get(key) is False for key in ('semantic_advice_verified', 'provider_identity_verified',
                'provider_delivery_verified', 'human_review_declared', 'actual_task_execution_verified'))
            and type(report.get('resolved_original_action_count')) is int and report['resolved_original_action_count'] == 0,
            'Original returned advice does not bind exact independently retained worklist')
    rows = report['dispositions']
    count = scope.facts.integer(report['selected_task_count'], 1, exchange.MAX_SELECTION)
    require(isinstance(rows, list) and len(rows) == count, 'Original advice population differs')
    seen = set()
    counts = dict.fromkeys(exchange.ADVICE, 0)
    order = list(original)
    previous_index = -1
    for number, row in enumerate(rows, 1):
        exact(row, ('original_task', 'untrusted_advice'))
        mapping, advice = row['original_task'], row['untrusted_advice']
        exact(mapping, ('reference', 'task_id', 'task_sha256', 'original_task_row_sha256'))
        exact(advice, ('reference', 'advice', 'priority', 'rationale', 'uncertainty'))
        name = mapping['task_id']
        require(name in original and name not in seen and mapping['reference'] == advice['reference'] == f't{number:03d}'
                and mapping['task_sha256'] == original[name]['task_sha256']
                and mapping['original_task_row_sha256'] == digest(original[name])
                and advice['advice'] in exchange.ADVICE and advice['priority'] in exchange.PRIORITIES
                and (advice['advice'] != exchange.ADVICE[-1] or advice['priority'] == exchange.PRIORITIES[-1])
                and order.index(name) > previous_index,
                'Original advisory task identity, order or response differs')
        exchange._text(advice['rationale'])
        exchange._text(advice['uncertainty'])
        counts[advice['advice']] += 1
        seen.add(name)
        previous_index = order.index(name)
    require(counts == report['disposition_counts'], 'Original advice denominator differs')
    return rows


def declaration(report, expected, worklist, worklist_pin, reviewer_label):
    rows = _source(report, expected, worklist, worklist_pin)
    scope.decision._reviewer(reviewer_label)
    return {'format': DECLARATION, 'scope_sha256': report['scope_sha256'],
            'worklist_sha256': worklist_pin, 'return_report_sha256': expected,
            'private_reviewer_label': reviewer_label, 'tasks': [
                {'reference': row['original_task']['reference'], 'task_sha256': row['original_task']['task_sha256'],
                 'untrusted_advice_sha256': digest(row['untrusted_advice']),
                 'state': 'pending', 'declared_review_date': None, 'private_note': None} for row in rows]}


def _day(value):
    require(isinstance(value, str) and len(value) == 10 and date.fromisoformat(value).isoformat() == value,
            'Explicit canonical declared review date required')
    return value


def project(report, expected, worklist, worklist_pin, value, declaration_pin):
    rows = _source(report, expected, worklist, worklist_pin)
    exact(value, ('format', 'scope_sha256', 'worklist_sha256', 'return_report_sha256', 'private_reviewer_label', 'tasks'))
    require(pin(declaration_pin) and digest(value) == declaration_pin and len(canonical(value)) <= MAX_DECLARATION
            and value['format'] == DECLARATION and value['scope_sha256'] == report['scope_sha256']
            and value['worklist_sha256'] == worklist_pin and value['return_report_sha256'] == expected,
            'Independent exact original human advice review declaration required')
    scope.decision._reviewer(value['private_reviewer_label'])
    original = declaration(report, expected, worklist, worklist_pin, value['private_reviewer_label'])
    changes = value['tasks']
    require(isinstance(changes, list) and len(changes) == len(rows), 'Every original advice row needs an explicit review state')
    result_rows = []
    for row, base, declared in zip(rows, original['tasks'], changes):
        exact(declared, tuple(base))
        require(all(declared[key] == base[key] for key in ('reference', 'task_sha256', 'untrusted_advice_sha256'))
                and declared['state'] in STATES, 'Human declaration does not bind exact original advisory row')
        if declared['state'] == STATES[0]:
            require(declared['declared_review_date'] is None and declared['private_note'] is None,
                    'Pending advice review cannot include decision metadata')
        else:
            _day(declared['declared_review_date'])
            exchange._text(declared['private_note'])
        # Review notes stay in the separately retained declaration. Neither
        # advice prose nor review notes are copied into the summary report.
        result_rows.append({'original_task': deepcopy(row['original_task']),
                            'untrusted_advice_sha256': declared['untrusted_advice_sha256'],
                            'declared_review_state': declared['state'], 'declared_review_date': declared['declared_review_date'],
                            'private_review_row_sha256': digest(declared), 'execution_authorized': False})
    counts = dict.fromkeys(STATES, 0)
    counts.update(Counter(row['declared_review_state'] for row in result_rows))
    result = {'format': FORMAT, 'scope_sha256': report['scope_sha256'], 'worklist_sha256': worklist_pin,
              'return_report_sha256': expected, 'declaration_sha256': declaration_pin,
              'current_plan_sha256': report['current_plan_sha256'], 'selected_task_count': len(rows),
              'review_state_counts': counts, 'tasks': result_rows,
              'all_selected_advice_reviewed': counts[STATES[0]] == 0,
              'reviewer_identity_verified': False, 'semantic_advice_verified': False,
              'actual_task_execution_verified': False, 'evidence_or_plan_modified': False,
              'production_deployment_approved': False, 'external_distribution_authorized': False,
              'execution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT, 'Private advice review exceeds byte budget')
    return result


def freshness(report, expected, original, original_pin, review, review_pin, current_scope_pin, current, current_pin):
    """Compare exact retained advice to a separately verified current worklist.

    This is not a chronology claim: either scope may be an explicit
    historical scope. A matching task contract is not matching evidence.
    """
    rows = _source(report, expected, original, original_pin)
    exchange._pinned(review, review_pin, PIN, FORMAT)
    require(pin(current_scope_pin) and review['scope_sha256'] == report['scope_sha256']
            and review['return_report_sha256'] == expected and review['worklist_sha256'] == original_pin
            and review['current_plan_sha256'] == original['current_plan_sha256']
            and review['selected_task_count'] == len(rows) and len(review['tasks']) == len(rows)
            and review.get('evidence_or_plan_modified') is False
            and review.get('semantic_advice_verified') is False,
            'Exact original reviewed advice report required')
    current_index = exchange._source(current, current_pin)
    same_scope = current_scope_pin == report['scope_sha256']
    require(not same_scope or current_pin == original_pin, 'Same scope cannot have changed exact worklist')
    same_plan = current['current_plan_sha256'] == original['current_plan_sha256']
    counts = dict.fromkeys(STATES, 0)
    output = []
    for row, reviewed in zip(rows, review['tasks']):
        mapping, advice = row['original_task'], row['untrusted_advice']
        require(reviewed['original_task'] == mapping and reviewed['untrusted_advice_sha256'] == digest(advice)
                and reviewed['declared_review_state'] in STATES and reviewed['execution_authorized'] is False
                and pin(reviewed['private_review_row_sha256']), 'Original human advice review row differs')
        if reviewed['declared_review_state'] == STATES[0]:
            require(reviewed['declared_review_date'] is None, 'Pending advice review cannot have a date')
        else:
            _day(reviewed['declared_review_date'])
        counts[reviewed['declared_review_state']] += 1
        name = mapping['task_id']
        item = current_index.get(name)
        if same_scope:
            state = FRESHNESS_STATES[0]
        elif current_pin == original_pin:
            state = FRESHNESS_STATES[1]
        elif item is None:
            state = FRESHNESS_STATES[-1]
        elif item['task_sha256'] != mapping['task_sha256']:
            state = FRESHNESS_STATES[-2]
        elif not same_plan:
            state = FRESHNESS_STATES[3]
        else:
            state = FRESHNESS_STATES[2]
        require(not same_plan or (item is not None and item['task_sha256'] == mapping['task_sha256']),
                'Same exact plan cannot remove or change a task contract')
        output.append({'reference': mapping['reference'], 'task_id': name,
                       'original_task_sha256': mapping['task_sha256'],
                       'current_task_sha256': item['task_sha256'] if item is not None else None,
                       'original_task_row_sha256': mapping['original_task_row_sha256'],
                       'current_task_row_sha256': digest(item) if item is not None else None,
                       'original_declared_review_state': reviewed['declared_review_state'],
                       'freshness': state, 'fresh_human_review_required': not same_scope,
                       'prior_review_carried_forward': False, 'execution_authorized': False})
    require(counts == review['review_state_counts'] and review['all_selected_advice_reviewed'] is (counts[STATES[0]] == 0),
            'Original advice review population does not reconcile')
    totals = dict.fromkeys(FRESHNESS_STATES, 0)
    totals.update(Counter(row['freshness'] for row in output))
    result = {'format': FRESHNESS, 'original_scope_sha256': report['scope_sha256'],
              'current_scope_sha256': current_scope_pin, 'original_worklist_sha256': original_pin,
              'current_worklist_sha256': current_pin, 'return_report_sha256': expected,
              'original_review_sha256': review_pin, 'selected_task_count': len(output),
              'freshness_counts': totals, 'tasks': output,
              'chronological_order_verified': False, 'prior_review_carried_forward': False,
              'semantic_advice_verified': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    result[FRESHNESS_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT, 'Private advice freshness report exceeds byte budget')
    return result
