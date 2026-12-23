"""Bounded categorical status over exact investigation plan/evidence/acceptance.

Status is a private deterministic coordination view, not an autonomous
decision engine. It does not expose owner labels, local notes, source
paths, raw artifact bodies or untrusted proposal text.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_mixed_human_projection as human

FORMAT = 'openworkgraph.delivery-advisory-investigation-status.v1'
QUERY = 'openworkgraph.delivery-advisory-investigation-status-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-investigation-status-cursor.v1'
PIN = 'advisory_investigation_status_sha256'
KINDS = ('proposal', 'task', 'criterion')
NEXT = ('await_original_human_declaration', 'obtain_more_original_context',
        'retain_declined_proposal', 'author_investigation_plan', 'inspect_planned_tasks',
        'await_task_evidence', 'inspect_declared_block', 'inspect_predecessor_evidence',
        'obtain_missing_artifact', 'obtain_missing_observation', 'inspect_unmet_threshold',
        'await_local_acceptance', 'inspect_declined_evidence', 'obtain_more_task_evidence',
        'inspect_predecessor_acceptance', 'retain_local_acceptance_declaration')
MAX_ROWS = 100
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
require = planning.require
digest = planning.digest
canonical = planning.canonical
exact = planning.exact


def query(kind, *, proposal_numbers=(), task_ids=(), next_operation='all',
          max_rows=20, max_bytes=16384):
    value = {'format': QUERY, 'kind': kind, 'proposal_numbers': list(proposal_numbers),
             'task_ids': list(task_ids), 'next_operation': next_operation,
             'max_rows': max_rows, 'max_bytes': max_bytes}
    _query(value)
    return value


def _query(value):
    exact(value, ('format', 'kind', 'proposal_numbers', 'task_ids', 'next_operation',
                  'max_rows', 'max_bytes'))
    require(value['format'] == QUERY and value['kind'] in KINDS,
            'Explicit supported investigation status view required')
    planning._distinct(value['proposal_numbers'], human.MAX_PROPOSALS,
                       lambda n: planning.integer(n, 1, human.MAX_PROPOSALS),
                       'Distinct original proposal filters required')
    planning._distinct(value['task_ids'], planning.MAX_TASKS, planning.identifier,
                       'Distinct original task filters required')
    require(value['kind'] != 'proposal' or not value['task_ids'],
            'Proposal views do not accept task filters')
    require(value['next_operation'] in ('all', *NEXT), 'Unknown local status operation')
    planning.integer(value['max_rows'], 1, MAX_ROWS)
    planning.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def _acceptance(plan, plan_pin, evidence, evidence_pin, review, review_pin):
    if review is None:
        require(review_pin is None, 'Missing acceptance report cannot carry a digest')
        return {}
    require(evidence is not None, 'Acceptance report requires exact evidence report')
    human._check_digest(review, acceptance.PIN, review_pin)
    require(review['format'] == acceptance.FORMAT
            and review['investigation_plan_sha256'] == plan_pin
            and review['investigation_evidence_sha256'] == evidence_pin
            and all(review.get(key) is False for key in
                    ('reviewer_identity_verified', 'reviewer_independence_verified',
                     'measurement_truth_verified', 'actual_task_execution_verified',
                     'policy_approval_verified', 'production_deployment_approved',
                     'historical_completeness_verified', 'external_distribution_authorized',
                     'execution_authorized'))
            and review['resolved_original_action_count'] == 0,
            'Expected exact unresolved investigation acceptance report')
    originals = acceptance.source(plan, plan_pin, evidence, evidence_pin)
    require(len(review['tasks']) == len(originals) == review['task_count'],
            'Original acceptance task population differs')
    result = {}
    counts = dict.fromkeys(acceptance.DISPOSITIONS, 0)
    for (task, observation), row in zip(originals, review['tasks']):
        require(row['task_id'] == task['task_id']
                and row['task_sha256'] == task['task_sha256']
                and row['task_evidence_sha256'] == digest(observation)
                and row['depends_on'] == task['depends_on']
                and row['acceptance_disposition'] in counts
                and row['execution_authorized'] is False,
                'Original acceptance task correspondence differs')
        result[row['task_id']] = row
        counts[row['acceptance_disposition']] += 1
    require(counts == review['acceptance_disposition_counts'],
            'Original acceptance disposition counts differ')
    return result


def _task_next(observation, review):
    if observation is None:
        return NEXT[5]
    state = observation['evidence_disposition']
    mapping = dict(zip(intake.TASK_DISPOSITIONS[:-1], NEXT[5:11]))
    if state != intake.TASK_DISPOSITIONS[-1]:
        return mapping[state]
    if review is None:
        return NEXT[11]
    return dict(zip(acceptance.DISPOSITIONS,
                    (NEXT[11], NEXT[12], NEXT[13], NEXT[10], NEXT[14], NEXT[15])))[review['acceptance_disposition']]


def _task(task, observation, review):
    return {
        'task_id': task['task_id'], 'task_sha256': task['task_sha256'],
        'proposal_numbers': list(task['proposal_numbers']), 'mode': task['mode'],
        'depends_on': list(task['depends_on']), 'declared_due_date': task['due_date'],
        'required_artifact_count': len(task['required_artifacts']),
        'retained_artifact_count': None if observation is None else observation['retained_artifact_count'],
        'criterion_count': len(task['criteria']),
        'criterion_counts': None if observation is None else observation['criterion_counts'],
        'evidence_disposition': None if observation is None else observation['evidence_disposition'],
        'acceptance_disposition': None if review is None else review['acceptance_disposition'],
        'task_evidence_sha256': None if observation is None else digest(observation),
        'task_acceptance_sha256': None if review is None else digest(review),
        'suggested_local_operation': _task_next(observation, review),
        'execution_authorized': False,
    }


def _criterion(task, original, observed, operation):
    return {
        'task_id': task['task_id'], 'task_sha256': task['task_sha256'],
        'proposal_numbers': list(task['proposal_numbers']),
        **{key: original[key] for key in planning.CRITERION_KEYS},
        'declared_observed_value': None if observed is None else observed['declared_observed_value'],
        'criterion_disposition': None if observed is None else observed['disposition'],
        'observation_artifact_bytes_sha256': None if observed is None else observed['observation_artifact_bytes_sha256'],
        'suggested_local_operation': operation,
        'measurement_truth_verified': False,
    }


def _population(plan, plan_pin, evidence, evidence_pin, review, review_pin):
    tasks = intake.source(plan, plan_pin)
    if evidence is None:
        require(evidence_pin is None, 'Missing evidence report cannot carry a digest')
        observations = {}
    else:
        originals = acceptance.source(plan, plan_pin, evidence, evidence_pin)
        observations = {task['task_id']: row for task, row in originals}
    reviews = _acceptance(plan, plan_pin, evidence, evidence_pin, review, review_pin)
    proposal_rows = plan['proposal_coverage']
    require(len(proposal_rows) == plan['original_proposal_count'], 'Original proposal coverage differs')
    proposals = []
    for number, row in enumerate(proposal_rows, 1):
        require(row['proposal_number'] == number and row['planning_state'] in planning.BLOCKERS,
                'Original proposal planning state differs')
        proposals.append({
            'proposal_number': number, 'proposal_sha256': row['proposal_sha256'],
            'declared_human_disposition': row['declared_human_disposition'],
            'planning_state': row['planning_state'], 'task_ids': list(row['task_ids']),
            'reference_count': len(row['references']),
            'suggested_local_operation': NEXT[planning.BLOCKERS.index(row['planning_state'])],
        })
    rows = []
    criteria = []
    for task in tasks:
        obs = observations.get(task['task_id'])
        decision = reviews.get(task['task_id'])
        row = _task(task, obs, decision)
        rows.append(row)
        values = [None] * len(task['criteria']) if obs is None else obs['criteria']
        for original, observed in zip(task['criteria'], values):
            state = None if observed is None else observed['disposition']
            operation = (NEXT[9] if state == 'missing_observation' else
                         NEXT[10] if state == 'threshold_not_met' else row['suggested_local_operation'])
            criteria.append(_criterion(task, original, observed, operation))
    return {'proposal': proposals, 'task': rows, 'criterion': criteria}


def _match(row, value):
    numbers = row.get('proposal_numbers', [row.get('proposal_number')])
    return ((not value['proposal_numbers'] or set(numbers).intersection(value['proposal_numbers']))
            and (not value['task_ids'] or row['task_id'] in value['task_ids'])
            and (value['next_operation'] == 'all' or
                 row['suggested_local_operation'] == value['next_operation']))


def _cursor(source, query_pin, offset):
    return {'format': CURSOR, 'source_sha256': source, 'query_sha256': query_pin, 'offset': offset}


def page(plan, plan_pin, evidence, evidence_pin, review, review_pin, value, cursor=None):
    """Emit complete rows with exact population accounting and bound cursors."""
    _query(value)
    populations = _population(plan, plan_pin, evidence, evidence_pin, review, review_pin)
    require(set(value['proposal_numbers']) <= {r['proposal_number'] for r in populations['proposal']}
            and set(value['task_ids']) <= {r['task_id'] for r in populations['task']},
            'Requested investigation filter outside original population')
    source = {'investigation_plan_sha256': plan_pin, 'investigation_evidence_sha256': evidence_pin,
              'investigation_acceptance_sha256': review_pin}
    source_pin = digest(source)
    query_pin = digest(value)
    population = populations[value['kind']]
    matching = [row for row in population if _match(row, value)]
    offset = 0
    if cursor is not None:
        exact(cursor, ('format', 'source_sha256', 'query_sha256', 'offset'))
        offset = planning.integer(cursor['offset'], 1, len(matching) - 1)
        require(cursor == _cursor(source_pin, query_pin, offset),
                'Cursor does not refer to exact verified investigation status')
    counts = dict.fromkeys(NEXT, 0)
    counts.update(Counter(row['suggested_local_operation'] for row in population))

    def body(rows):
        end = offset + len(rows)
        result = {
            'format': FORMAT, **source, 'source_sha256': source_pin,
            'query': value, 'query_sha256': query_pin,
            'coverage': {
                'original_proposal_count': len(populations['proposal']),
                'planned_task_count': len(populations['task']),
                'planned_criterion_count': len(populations['criterion']),
                'evidence_report_retained': evidence is not None,
                'acceptance_report_retained': review is not None,
                'total_rows_before_filters': len(population), 'matching_rows': len(matching),
                'excluded_by_filters': len(population) - len(matching),
                'rows_before_page': offset, 'returned_rows': len(rows),
                'remaining_matching_rows': len(matching) - end,
                'all_matching_rows_on_this_page': offset == 0 and end == len(matching),
                'unfiltered_local_operation_counts': counts,
            },
            'rows': rows,
            'next_cursor': _cursor(source_pin, query_pin, end) if end < len(matching) else None,
            'actual_task_execution_verified': False, 'measurement_truth_verified': False,
            'reviewer_identity_verified': False, 'production_deployment_approved': False,
            'historical_completeness_verified': False, 'external_distribution_authorized': False,
            'execution_authorized': False, 'resolved_original_action_count': 0,
            'interpretation': ('Categorical retained local coordination status, not an autonomous '
                               'decision, approval, verified outcome or authorization. Missing reports '
                               'remain distinct from explicit missing observations.'),
        }
        result[PIN] = digest(result)
        return result

    result = body([])
    require(len(canonical(result)) <= value['max_bytes'], 'Status metadata exceeds byte budget')
    for candidate in matching[offset:offset + value['max_rows']]:
        proposed = body([*result['rows'], candidate])
        if len(canonical(proposed)) > value['max_bytes']:
            break
        result = proposed
    require(result['rows'] or not matching[offset:], 'Next complete status row exceeds byte budget')
    return result
