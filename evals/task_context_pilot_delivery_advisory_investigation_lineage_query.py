"""Bounded retrieval of version-specific investigation progress.

The caller independently reproduces the retained progress report. Queries
preserve version, task and proposal denominators and never treat historical
acceptance as current acceptance. Only complete rows are emitted.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

SOURCE_FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-progress.v1'
SOURCE_PIN = 'advisory_investigation_lineage_progress_sha256'
QUERY = 'openworkgraph.delivery-advisory-investigation-lineage-query.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-page.v1'
CURSOR = 'openworkgraph.delivery-advisory-investigation-lineage-cursor.v1'
PIN = 'advisory_investigation_lineage_page_sha256'
KINDS = ('version', 'task_occurrence', 'proposal_occurrence', 'task_summary')
TASK_STATES = ('task_not_planned_in_version', 'evidence_report_not_retained', 'declared_criteria_incomplete',
               'acceptance_report_not_retained', 'declared_acceptance_incomplete', 'local_acceptance_declared')
PROPOSAL_STATES = ('pending_human_declaration', 'more_context_declared', 'declined',
                   'investigation_not_planned', *TASK_STATES[1:])
MAX_TASK_IDS = lineage.MAX_VERSIONS * 64
MAX_ROWS = 100
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
require = lineage.require
digest = lineage.digest
canonical = lineage.canonical
exact = decision.exact


def _distinct(values, maximum, check):
    require(isinstance(values, list) and len(values) <= maximum, 'Invalid bounded lineage selector population')
    for value in values:
        check(value)
    require(len(set(values)) == len(values), 'Duplicate lineage selector')
    return values


def query(kind, *, versions=(), task_ids=(), proposal_numbers=(), state='all', latest_only=False,
          earlier_acceptance_uninherited_only=False, max_rows=20, max_bytes=16384):
    result = {'format': QUERY, 'kind': kind, 'versions': list(versions), 'task_ids': list(task_ids),
              'proposal_numbers': list(proposal_numbers), 'state': state, 'latest_only': latest_only,
              'earlier_acceptance_uninherited_only': earlier_acceptance_uninherited_only,
              'max_rows': max_rows, 'max_bytes': max_bytes}
    validate(result)
    return result


def validate(value):
    exact(value, ('format', 'kind', 'versions', 'task_ids', 'proposal_numbers', 'state', 'latest_only',
                  'earlier_acceptance_uninherited_only', 'max_rows', 'max_bytes'))
    kind = value['kind']
    require(value['format'] == QUERY and kind in KINDS, 'Explicit supported lineage query required')
    _distinct(value['versions'], lineage.MAX_VERSIONS, lambda n: facts.integer(n, 1, lineage.MAX_VERSIONS))
    _distinct(value['task_ids'], MAX_TASK_IDS, decision._reviewer)
    _distinct(value['proposal_numbers'], decision.MAX_PROPOSALS, lambda n: facts.integer(n, 1, decision.MAX_PROPOSALS))
    require(type(value['latest_only']) is bool and type(value['earlier_acceptance_uninherited_only']) is bool
            and (not value['latest_only'] or not value['versions']), 'Conflicting explicit version selectors')
    require(kind in ('task_occurrence', 'task_summary') or not value['task_ids'], 'Task selectors not valid for this view')
    require(kind == 'proposal_occurrence' or not value['proposal_numbers'], 'Proposal selectors not valid for this view')
    require(kind == 'task_occurrence' or not value['earlier_acceptance_uninherited_only'],
            'Historical acceptance filter requires task occurrence view')
    require(kind != 'task_summary' or (not value['versions'] and not value['latest_only']),
            'Task summary covers the complete original version population')
    states = TASK_STATES if kind == 'task_occurrence' else PROPOSAL_STATES if kind == 'proposal_occurrence' else ()
    require(value['state'] in ('all', *states), 'Invalid lineage progress state filter')
    facts.integer(value['max_rows'], 1, MAX_ROWS)
    facts.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def _counts(rows, allowed):
    result = dict.fromkeys(allowed, 0)
    result.update(Counter(row['progress_state'] for row in rows))
    require(set(result) == set(allowed), 'Unsupported retained lineage progress state')
    return result


def _source(report, expected):
    lineage._pinned(report, expected, SOURCE_PIN, SOURCE_FORMAT)
    require(all(report.get(key) is False for key in ('prior_evidence_carried_forward',
            'prior_acceptance_carried_forward', 'actual_task_execution_verified', 'measurement_truth_verified',
            'reviewer_identity_verified', 'historical_completeness_verified', 'chronological_order_verified',
            'business_outcome_verified', 'production_deployment_approved')),
            'Retained lineage progress must remain unresolved and nonauthoritative')
    size = facts.integer(report['version_count'], 2, lineage.MAX_VERSIONS)
    versions = report['versions']
    require(isinstance(versions, list) and len(versions) == size
            and [row['version_number'] for row in versions] == list(range(1, size + 1))
            and report['latest_version_number'] == size
            and report['latest_version_plan_sha256'] == versions[-1]['investigation_plan_sha256'],
            'Original version population differs')
    pins = [row['investigation_plan_sha256'] for row in versions]
    require(all(facts.pin(pin) for pin in pins) and len(set(pins)) == size, 'Original version digest population differs')
    tasks, proposals = report['task_histories'], report['proposal_histories']
    require(isinstance(tasks, list) and len(tasks) == report['distinct_task_id_count'] <= MAX_TASK_IDS
            and isinstance(proposals, list) and len(proposals) == report['original_proposal_count'] <= decision.MAX_PROPOSALS,
            'Original task or proposal denominator differs')
    names = [decision._reviewer(row['task_id']) for row in tasks]
    require(len(set(name.casefold() for name in names)) == len(names), 'Duplicate original task identity')
    task_rows, summaries = [], []
    per_version = [[] for _ in versions]
    for history in tasks:
        rows = history['occurrences']
        require(isinstance(rows, list) and len(rows) == size, 'Incomplete rectangular task occurrence population')
        earlier = None
        for number, (row, version) in enumerate(zip(rows, versions), 1):
            state = row['progress_state']
            retained = row['task_sha256'] is not None
            require(type(row['version_number']) is int and row['version_number'] == number
                    and row['investigation_plan_sha256'] == version['investigation_plan_sha256']
                    and row['version_evidence_sha256'] == version['version_evidence_sha256']
                    and row['version_acceptance_sha256'] == version['version_acceptance_sha256']
                    and state in TASK_STATES and retained == (state != TASK_STATES[0])
                    and (not retained or facts.pin(row['task_sha256']))
                    and row['previous_version_local_acceptance_inherited'] is False
                    and row['execution_authorized'] is False
                    and row['last_earlier_version_with_local_acceptance'] == earlier
                    and row['earlier_acceptance_exists_but_current_version_not_accepted'] is (
                        earlier is not None and retained and state != TASK_STATES[-1]),
                    'Original task occurrence or earlier acceptance correspondence differs')
            if state == TASK_STATES[-1]:
                require(facts.pin(row['task_evidence_sha256']) and facts.pin(row['task_acceptance_sha256'])
                        and facts.pin(version['version_evidence_sha256']) and facts.pin(version['version_acceptance_sha256']),
                        'Accepted occurrence requires version-specific evidence and acceptance')
                earlier = number
            projected = {'task_id': history['task_id'], **deepcopy(row)}
            task_rows.append(projected)
            if retained:
                per_version[number - 1].append(projected)
        counts = _counts(rows, TASK_STATES)
        require(counts == history['progress_state_counts']
                and size - counts[TASK_STATES[0]] == history['retained_version_count']
                and counts[TASK_STATES[-1]] == history['local_acceptance_declared_version_count'],
                'Original task history counts differ')
        summaries.append({key: deepcopy(item) for key, item in history.items() if key != 'occurrences'})
    require(_counts(task_rows, TASK_STATES) == report['task_occurrence_progress_counts'],
            'Original rectangular occurrence counts differ')
    for version, rows in zip(versions, per_version):
        counts = _counts(rows, TASK_STATES[1:])
        require(counts == version['planned_task_progress_counts'] and len(rows) == version['task_count']
                and counts[TASK_STATES[-1]] == version['planned_tasks_with_local_acceptance_declared']
                and version['all_planned_tasks_have_local_acceptance_declared'] is (
                    bool(rows) and counts[TASK_STATES[-1]] == len(rows)), 'Original version progress denominator differs')
    require(report['latest_version_all_planned_tasks_have_local_acceptance_declared'] is
            versions[-1]['all_planned_tasks_have_local_acceptance_declared'], 'Latest version acceptance differs')
    proposal_rows = []
    by_version = [{row['task_id']: row for row in rows} for rows in per_version]
    for number, history in enumerate(proposals, 1):
        require(type(history['proposal_number']) is int and history['proposal_number'] == number
                and len(history['versions']) == size, 'Original proposal occurrence population differs')
        for ordinal, row in enumerate(history['versions'], 1):
            require(row['version_number'] == ordinal and row['progress_state'] in PROPOSAL_STATES
                    and isinstance(row['task_ids'], list) and len(set(row['task_ids'])) == len(row['task_ids'])
                    and set(row['task_ids']) <= set(by_version[ordinal - 1])
                    and row['linked_task_count'] == len(row['task_ids'])
                    and row['linked_accepted_task_count'] == sum(by_version[ordinal - 1][name]['progress_state'] == TASK_STATES[-1]
                                                               for name in row['task_ids'])
                    and row['execution_authorized'] is False and row['original_action_resolved'] is False,
                    'Original proposal occurrence task membership differs')
            proposal_rows.append({**{key: deepcopy(item) for key, item in history.items() if key != 'versions'},
                                  **deepcopy(row)})
    for number, version in enumerate(versions, 1):
        require(_counts([row for row in proposal_rows if row['version_number'] == number], PROPOSAL_STATES)
                == version['proposal_progress_counts'], 'Original proposal progress denominator differs')
    return {'version': versions, 'task_occurrence': task_rows, 'proposal_occurrence': proposal_rows,
            'task_summary': summaries}, set(names), size, len(proposals)


def _match(row, value, latest):
    return ((not value['versions'] or row['version_number'] in value['versions'])
            and (not value['latest_only'] or row['version_number'] == latest)
            and (not value['task_ids'] or row['task_id'] in value['task_ids'])
            and (not value['proposal_numbers'] or row['proposal_number'] in value['proposal_numbers'])
            and (value['state'] == 'all' or row['progress_state'] == value['state'])
            and (not value['earlier_acceptance_uninherited_only'] or
                 row['earlier_acceptance_exists_but_current_version_not_accepted']))


def _cursor(expected, query_pin, offset):
    return {'format': CURSOR, 'lineage_progress_sha256': expected, 'query_sha256': query_pin, 'offset': offset}


def page(report, expected, value, cursor=None):
    validate(value)
    population, names, size, proposals = _source(report, expected)
    require(set(value['task_ids']) <= names and all(n <= size for n in value['versions'])
            and all(n <= proposals for n in value['proposal_numbers']), 'Selector outside exact original lineage')
    rows = population[value['kind']]
    matching = [row for row in rows if _match(row, value, size)]
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        exact(cursor, ('format', 'lineage_progress_sha256', 'query_sha256', 'offset'))
        offset = facts.integer(cursor['offset'], 1, len(matching) - 1)
        require(cursor == _cursor(expected, query_pin, offset), 'Lineage cursor differs from exact source or query')

    def body(selected):
        end = offset + len(selected)
        result = {'format': FORMAT, 'lineage_progress_sha256': expected, 'query': deepcopy(value),
                  'query_sha256': query_pin, 'version_count': size, 'distinct_task_id_count': len(names),
                  'original_proposal_count': proposals, 'total_rows_before_filters': len(rows),
                  'matching_rows': len(matching), 'excluded_by_filters': len(rows) - len(matching),
                  'rows_before_page': offset, 'returned_rows': len(selected),
                  'remaining_matching_rows': len(matching) - end, 'rows': deepcopy(selected),
                  'next_cursor': _cursor(expected, query_pin, end) if end < len(matching) else None,
                  'all_matching_rows_on_this_page': offset == 0 and end == len(matching),
                  'execution_authorized': False, 'external_distribution_authorized': False,
                  'business_outcome_verified': False, 'prior_acceptance_carried_forward': False,
                  'historical_completeness_verified': False, 'resolved_original_action_count': 0}
        result[PIN] = digest(result)
        return result

    result = body([])
    require(len(canonical(result)) <= value['max_bytes'], 'Lineage page metadata exceeds byte budget')
    for row in matching[offset:offset + value['max_rows']]:
        candidate = body([*result['rows'], row])
        if len(canonical(candidate)) > value['max_bytes']:
            break
        result = candidate
    require(result['rows'] or not matching[offset:], 'Next complete lineage row exceeds byte budget')
    return result
