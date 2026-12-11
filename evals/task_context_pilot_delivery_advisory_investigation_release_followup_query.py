"""Retrieve exact bounded categorical views of retained release follow-up coverage.

The caller must independently reproduce the original coverage from its
retained source chain. This projection validates the independent report
digest and reconciles fact/proposal/task membership and denominators.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

SOURCE_FORMAT = 'openworkgraph.delivery-advisory-release-followup-coverage.v1'
SOURCE_PIN = 'advisory_release_followup_coverage_sha256'
QUERY = 'openworkgraph.delivery-advisory-release-followup-query.v1'
FORMAT = 'openworkgraph.delivery-advisory-release-followup-page.v1'
CURSOR = 'openworkgraph.delivery-advisory-release-followup-cursor.v1'
PIN = 'advisory_release_followup_page_sha256'
FACT_STATES = ('unreferenced_by_returned_advice', 'no_investigate_declaration',
               'investigation_unplanned', 'followup_evidence_unobserved',
               'followup_criteria_incomplete', 'followup_acceptance_unobserved',
               'followup_acceptance_incomplete', 'all_linked_local_acceptance_declared')
PROPOSAL_STATES = ('pending_human_declaration', 'more_context_declared', 'declined',
                   *FACT_STATES[2:])
KINDS = ('fact', 'proposal', 'task', 'fact_proposal', 'proposal_task', 'fact_task')
MAX_TASKS = 64
MAX_ROWS = 100
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
MAX_EDGES = decision.MAX_PROPOSALS * decision.MAX_REFERENCES + decision.MAX_PROPOSALS * MAX_TASKS
require = facts.require
digest = decision.digest
canonical = decision.canonical
exact = decision.exact


def _identifier(value):
    return decision._reviewer(value)


def _distinct(values, maximum, validate):
    require(isinstance(values, list) and len(values) <= maximum,
            'Invalid bounded follow-up selectors')
    for value in values:
        validate(value)
    require(len(set(values)) == len(values), 'Duplicate exact follow-up selector')
    return values


def _number(value):
    return facts.integer(value, 1, decision.MAX_PROPOSALS)


def query(kind, *, references=(), proposal_numbers=(), task_ids=(), state='all',
          max_rows=20, max_bytes=16384):
    value = {'format': QUERY, 'kind': kind, 'references': list(references),
             'proposal_numbers': list(proposal_numbers), 'task_ids': list(task_ids),
             'state': state, 'max_rows': max_rows, 'max_bytes': max_bytes}
    validate(value)
    return value


def validate(value):
    exact(value, ('format', 'kind', 'references', 'proposal_numbers', 'task_ids',
                  'state', 'max_rows', 'max_bytes'))
    kind = value['kind']
    require(value['format'] == QUERY and kind in KINDS,
            'Explicit supported follow-up query view required')
    _distinct(value['references'], decision.MAX_REFERENCES, decision._reference)
    _distinct(value['proposal_numbers'], decision.MAX_PROPOSALS, _number)
    _distinct(value['task_ids'], MAX_TASKS, _identifier)
    require(kind not in ('task', 'proposal_task') or not value['references'],
            'This follow-up view does not accept fact reference selectors')
    require(kind not in ('fact', 'fact_proposal') or not value['task_ids'],
            'This follow-up view does not accept task selectors')
    require(kind != 'fact_task' or not value['proposal_numbers'],
            'Fact-task view uses exact distinct edges, not proposal filters')
    states = FACT_STATES if kind in ('fact', 'fact_task', 'fact_proposal') else (
        PROPOSAL_STATES if kind in ('proposal', 'proposal_task') else ())
    require(value['state'] in ('all', *states), 'Unsupported follow-up state filter for this view')
    facts.integer(value['max_rows'], 1, MAX_ROWS)
    facts.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def _population(report, expected):
    require(isinstance(report, dict) and facts.pin(expected)
            and report.get(SOURCE_PIN) == expected
            and digest({key: value for key, value in report.items() if key != SOURCE_PIN}) == expected
            and report['format'] == SOURCE_FORMAT
            and all(report.get(key) is False for key in (
                'execution_authorized', 'external_distribution_authorized', 'business_outcome_verified',
                'causal_effect_established', 'roi_established', 'case_independence_verified',
                'reviewer_identity_verified', 'semantic_advice_verified', 'historical_completeness_verified'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected exact retained unresolved follow-up coverage')
    fact_rows, proposal_rows, tasks = report['facts'], report['proposals'], report['tasks']
    require(isinstance(fact_rows, list) and 1 <= len(fact_rows) <= decision.MAX_REFERENCES
            and isinstance(proposal_rows, list) and len(proposal_rows) <= decision.MAX_PROPOSALS
            and isinstance(tasks, list) and len(tasks) <= MAX_TASKS
            and (report['selected_fact_count'], report['original_proposal_count'], report['distinct_planned_task_count'])
                == (len(fact_rows), len(proposal_rows), len(tasks)),
            'Original follow-up population differs')
    refs = {row['reference']: row for row in fact_rows}
    proposals = {row['proposal_number']: row for row in proposal_rows}
    task_map = {row['task_id']: row for row in tasks}
    require(list(refs) == ['r' + str(n).zfill(3) for n in range(1, len(fact_rows) + 1)]
            and list(proposals) == list(range(1, len(proposal_rows) + 1))
            and len(task_map) == len(tasks),
            'Duplicate or noncanonical original follow-up identities')
    fact_proposal, proposal_task, fact_task = [], [], []
    for row in proposal_rows:
        number = _number(row['proposal_number'])
        _distinct(row['references'], decision.MAX_REFERENCES, decision._reference)
        _distinct(row['task_ids'], MAX_TASKS, _identifier)
        require(bool(row['references']) and set(row['references']) <= set(refs)
                and set(row['task_ids']) <= set(task_map)
                and row['followup_state'] in PROPOSAL_STATES
                and row['linked_task_count'] == len(row['task_ids'])
                and row['execution_authorized'] is False,
                'Original proposal relationship or coverage differs')
        for name in row['task_ids']:
            require(number in task_map[name]['proposal_numbers'],
                    'Original task does not link declared proposal')
            proposal_task.append({'proposal_number': number, 'task_id': name,
                                  'followup_state': row['followup_state'],
                                  'proposal_sha256': row['proposal_sha256'],
                                  'task_sha256': task_map[name]['task_sha256']})
    for row in tasks:
        _identifier(row['task_id'])
        _distinct(row['proposal_numbers'], decision.MAX_PROPOSALS, _number)
        require(bool(row['proposal_numbers'])
                and all(number in proposals and row['task_id'] in proposals[number]['task_ids']
                        for number in row['proposal_numbers'])
                and row['execution_authorized'] is False,
                'Original task proposal relationship differs')
    for row in fact_rows:
        name = decision._reference(row['reference'])
        linked = [proposal for proposal in proposal_rows if name in proposal['references']]
        eligible = [proposal for proposal in linked if proposal['declared_human_disposition'] == 'investigate']
        ids = list(dict.fromkeys(task for proposal in eligible for task in proposal['task_ids']))
        require(row['linked_proposal_numbers'] == [proposal['proposal_number'] for proposal in linked]
                and row['investigate_proposal_numbers'] == [proposal['proposal_number'] for proposal in eligible]
                and row['linked_task_ids'] == ids
                and row['linked_proposal_count'] == len(linked)
                and row['investigate_proposal_count'] == len(eligible)
                and row['distinct_linked_task_count'] == len(ids)
                and row['followup_state'] in FACT_STATES
                and row['execution_authorized'] is False,
                'Original selected fact relationship or coverage differs')
        for proposal in linked:
            fact_proposal.append({
                'reference': name, 'proposal_number': proposal['proposal_number'],
                'fact_sha256': row['fact_sha256'], 'proposal_sha256': proposal['proposal_sha256'],
                'followup_state': row['followup_state'],
                'proposal_followup_state': proposal['followup_state'],
            })
        for task in ids:
            fact_task.append({'reference': name, 'task_id': task, 'fact_sha256': row['fact_sha256'],
                              'task_sha256': task_map[task]['task_sha256'],
                              'followup_state': row['followup_state']})
    require((len(fact_proposal), len(proposal_task), len(fact_task)) == (
        report['fact_proposal_edge_count'], report['proposal_task_edge_count'],
        report['fact_task_edge_count']) and len(fact_proposal) + len(proposal_task) <= MAX_EDGES,
        'Original follow-up edge populations differ')
    for rows, field, states in ((fact_rows, 'fact_followup_state_counts', FACT_STATES),
                                (proposal_rows, 'proposal_followup_state_counts', PROPOSAL_STATES)):
        counts = dict.fromkeys(states, 0)
        counts.update(Counter(row['followup_state'] for row in rows))
        require(report[field] == counts, 'Original follow-up state counts differ')
    return {'fact': fact_rows, 'proposal': proposal_rows, 'task': tasks,
            'fact_proposal': fact_proposal, 'proposal_task': proposal_task, 'fact_task': fact_task}, refs, proposals, task_map


def _match(row, value):
    refs = row.get('references', [row.get('reference')])
    numbers = row.get('linked_proposal_numbers', row.get('proposal_numbers', [row.get('proposal_number')]))
    ids = row.get('task_ids', [row.get('task_id')])
    return ((not value['references'] or set(refs).intersection(value['references']))
            and (not value['proposal_numbers'] or set(numbers).intersection(value['proposal_numbers']))
            and (not value['task_ids'] or set(ids).intersection(value['task_ids']))
            and (value['state'] == 'all' or row['followup_state'] == value['state']))


def _cursor(source_pin, query_pin, offset):
    return {'format': CURSOR, 'followup_coverage_sha256': source_pin,
            'query_sha256': query_pin, 'offset': offset}


def page(report, expected, value, cursor=None):
    """Emit complete rows with source-bound cursors and exact byte limits."""
    validate(value)
    population, refs, proposals, tasks = _population(report, expected)
    require(set(value['references']) <= set(refs) and set(value['proposal_numbers']) <= set(proposals)
            and set(value['task_ids']) <= set(tasks), 'Requested selector outside exact follow-up source')
    original = population[value['kind']]
    matching = [row for row in original if _match(row, value)]
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        exact(cursor, ('format', 'followup_coverage_sha256', 'query_sha256', 'offset'))
        offset = facts.integer(cursor['offset'], 1, len(matching) - 1)
        require(cursor == _cursor(expected, query_pin, offset),
                'Follow-up cursor does not bind this exact source and query')

    def body(rows):
        end = offset + len(rows)
        result = {
            'format': FORMAT, 'followup_coverage_sha256': expected,
            'query': deepcopy(value), 'query_sha256': query_pin,
            'coverage': {'selected_fact_count': report['selected_fact_count'],
                         'original_proposal_count': report['original_proposal_count'],
                         'distinct_planned_task_count': report['distinct_planned_task_count'],
                         'total_rows_before_filters': len(original), 'matching_rows': len(matching),
                         'excluded_by_filters': len(original) - len(matching),
                         'rows_before_page': offset, 'returned_rows': len(rows),
                         'remaining_matching_rows': len(matching) - end,
                         'all_matching_rows_on_this_page': offset == 0 and end == len(matching)},
            'rows': deepcopy(rows),
            'next_cursor': _cursor(expected, query_pin, end) if end < len(matching) else None,
            'execution_authorized': False, 'external_distribution_authorized': False,
            'business_outcome_verified': False, 'causal_effect_established': False,
            'case_independence_verified': False, 'historical_completeness_verified': False,
            'resolved_original_action_count': 0,
        }
        result[PIN] = digest(result)
        return result

    result = body([])
    require(len(canonical(result)) <= value['max_bytes'], 'Follow-up page metadata exceeds byte budget')
    for row in matching[offset:offset + value['max_rows']]:
        candidate = body([*result['rows'], row])
        if len(canonical(candidate)) > value['max_bytes']:
            break
        result = candidate
    require(result['rows'] or not matching[offset:], 'Next complete follow-up row exceeds byte budget')
    return result
