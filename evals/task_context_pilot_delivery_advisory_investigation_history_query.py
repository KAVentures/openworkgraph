"""Bounded deterministic query projection of verified investigation history.

The filesystem-facing caller must reproduce the original history from
independently retained declarations. This projection provides exact
local observations, not inferred chronology or execution.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_history as history
from . import task_context_pilot_delivery_advisory_investigation_history_delta as delta
from . import task_context_pilot_delivery_advisory_mixed_human_projection as human

FORMAT = 'openworkgraph.delivery-advisory-investigation-history-page.v1'
QUERY = 'openworkgraph.delivery-advisory-investigation-history-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-investigation-history-cursor.v1'
PIN = 'advisory_investigation_history_page_sha256'
KINDS = ('snapshot_transition', 'task_snapshot', 'task_transition',
         'artifact_transition', 'criterion_transition')
MAX_ROWS = 100
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
QUERY_KEYS = ('format', 'kind', 'first_snapshot', 'last_snapshot', 'task_ids',
              'proposal_numbers', 'slot_ids', 'evidence_change', 'acceptance_change',
              'slot_change', 'max_rows', 'max_bytes')
CURSOR_KEYS = ('format', 'history_sha256', 'query_sha256', 'offset')
require = planning.require
digest = planning.digest
canonical = planning.canonical
exact = planning.exact


def query(kind, *, first_snapshot=None, last_snapshot=None, task_ids=(),
          proposal_numbers=(), slot_ids=(), evidence_change='all',
          acceptance_change='all', slot_change='all', max_rows=20, max_bytes=16384):
    value = {
        'format': QUERY, 'kind': kind, 'first_snapshot': first_snapshot,
        'last_snapshot': last_snapshot, 'task_ids': list(task_ids),
        'proposal_numbers': list(proposal_numbers), 'slot_ids': list(slot_ids),
        'evidence_change': evidence_change, 'acceptance_change': acceptance_change,
        'slot_change': slot_change, 'max_rows': max_rows, 'max_bytes': max_bytes,
    }
    validate(value)
    return value


def validate(value):
    exact(value, QUERY_KEYS)
    kind = value['kind']
    require(value['format'] == QUERY and kind in KINDS,
            'Explicit supported investigation history view required')
    for key in ('first_snapshot', 'last_snapshot'):
        if value[key] is not None:
            planning.integer(value[key], 1, history.MAX_SNAPSHOTS)
    if value['first_snapshot'] is not None and value['last_snapshot'] is not None:
        require(value['first_snapshot'] <= value['last_snapshot'], 'Invalid declared snapshot range')
    planning._distinct(value['task_ids'], planning.MAX_TASKS, planning.identifier,
                       'Distinct exact original task selectors required')
    planning._distinct(value['proposal_numbers'], human.MAX_PROPOSALS,
                       lambda n: planning.integer(n, 1, human.MAX_PROPOSALS),
                       'Distinct exact original proposal selectors required')
    planning._distinct(value['slot_ids'], planning.MAX_ARTIFACTS * planning.MAX_TASKS,
                       planning.identifier, 'Distinct explicit slot selectors required')
    require(kind != 'snapshot_transition' or not (
        value['task_ids'] or value['proposal_numbers'] or value['slot_ids']),
        'Aggregate transition views do not accept task, proposal or slot selectors')
    require(kind in ('artifact_transition', 'criterion_transition') or not value['slot_ids'],
            'Slot selectors require an artifact or criterion view')
    require(value['evidence_change'] in ('all', *history.EVIDENCE_CHANGES)
            and value['acceptance_change'] in ('all', *history.ACCEPTANCE_CHANGES),
            'Unsupported task evidence or acceptance transition category')
    require(kind in ('task_transition', 'artifact_transition', 'criterion_transition')
            or value['evidence_change'] == value['acceptance_change'] == 'all',
            'Task change filters require a task-dependent transition view')
    categories = (delta.ARTIFACT_CHANGES if kind == 'artifact_transition'
                  else history.CRITERION_CHANGES if kind == 'criterion_transition' else ())
    require(value['slot_change'] in ('all', *categories), 'Unsupported slot transition category')
    planning.integer(value['max_rows'], 1, MAX_ROWS)
    planning.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def _source(report, expected):
    human._check_digest(report, history.PIN, expected)
    require(report['format'] == history.FORMAT
            and all(report.get(key) is False for key in (
                'chronology_independently_verified', 'historical_completeness_verified',
                'actual_task_execution_verified', 'measurement_truth_verified',
                'artifact_authenticity_verified', 'reviewer_identity_verified',
                'production_deployment_approved', 'acceptance_transfer_authorized',
                'external_distribution_authorized', 'execution_authorized'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected exact unresolved investigation history')
    require(planning.pin(report['investigation_plan_sha256'])
            and isinstance(report['snapshots'], list)
            and 2 <= len(report['snapshots']) == report['snapshot_count'] <= history.MAX_SNAPSHOTS
            and len(report['transitions']) == report['transition_count'] == report['snapshot_count'] - 1
            and isinstance(report['task_histories'], list)
            and len(report['task_histories']) == report['task_count'] <= planning.MAX_TASKS,
            'Original retained history population differs')
    previous_date = None
    ids = set()
    for number, row in enumerate(report['snapshots'], 1):
        exact(row, ('snapshot_number', 'snapshot_id', 'declared_date',
                    'evidence_sha256', 'acceptance_sha256'))
        planning.identifier(row['snapshot_id'])
        planning.day(row['declared_date'])
        require(type(row['snapshot_number']) is int and row['snapshot_number'] == number
                and row['snapshot_id'].casefold() not in ids
                and (previous_date is None or row['declared_date'] >= previous_date)
                and (row['evidence_sha256'] is None or planning.pin(row['evidence_sha256']))
                and (row['acceptance_sha256'] is None or
                     planning.pin(row['acceptance_sha256']) and row['evidence_sha256'] is not None),
                'Retained history snapshot correspondence differs')
        ids.add(row['snapshot_id'].casefold())
        previous_date = row['declared_date']
    tasks = set()
    for task in report['task_histories']:
        key = planning.identifier(task['task_id'])
        require(key.casefold() not in tasks and planning.pin(task['task_sha256'])
                and task['execution_authorized'] is False
                and len(task['snapshots']) == report['snapshot_count']
                and len(task['transitions']) == report['transition_count'],
                'Original task history population differs')
        tasks.add(key.casefold())
        planning._distinct(task['original_proposal_numbers'], human.MAX_PROPOSALS,
                           lambda n: planning.integer(n, 1, human.MAX_PROPOSALS),
                           'Original task proposal population differs', minimum=1)
        planning.integer(task['required_artifact_count'], 1, planning.MAX_ARTIFACTS)
        planning.integer(task['criterion_count'], 1, planning.MAX_CRITERIA)
        require([row['snapshot_number'] for row in task['snapshots']] ==
                list(range(1, report['snapshot_count'] + 1)),
                'Original task snapshot order differs')
        for index, row in enumerate(task['transitions'], 1):
            require(row['before_snapshot_number'] == index
                    and row['after_snapshot_number'] == index + 1
                    and row['evidence_change'] in history.EVIDENCE_CHANGES
                    and row['acceptance_change'] in history.ACCEPTANCE_CHANGES
                    and row['acceptance_transfer_authorized'] is False
                    and len(row['artifact_changes']) == task['required_artifact_count']
                    and len(row['criterion_changes']) == task['criterion_count'],
                    'Original task transition population differs')
            require(row['artifact_change_counts'] == delta.counts(row['artifact_changes'])
                    and row['criterion_change_counts'] == history._counts(
                        history.CRITERION_CHANGES, row['criterion_changes']),
                    'Original task transition counts differ')
            require(row['before_evidence'] == task['snapshots'][index - 1]['evidence']
                    and row['after_evidence'] == task['snapshots'][index]['evidence']
                    and row['before_acceptance'] == task['snapshots'][index - 1]['acceptance']
                    and row['after_acceptance'] == task['snapshots'][index]['acceptance'],
                    'Original task adjacent source references differ')
    for index, row in enumerate(report['transitions'], 1):
        require(row['before_snapshot_number'] == index
                and row['after_snapshot_number'] == index + 1,
                'Aggregate history transition order differs')
        for key, categories, accessor in (
            ('evidence_change_counts', history.EVIDENCE_CHANGES, 'evidence_change'),
            ('acceptance_change_counts', history.ACCEPTANCE_CHANGES, 'acceptance_change'),
            ('artifact_change_counts', delta.ARTIFACT_CHANGES, 'artifact_change_counts'),
            ('criterion_change_counts', history.CRITERION_CHANGES, 'criterion_change_counts'),
        ):
            counts = dict.fromkeys(categories, 0)
            for task in report['task_histories']:
                change = task['transitions'][index - 1][accessor]
                if isinstance(change, str):
                    counts[change] += 1
                else:
                    for category, count in change.items():
                        counts[category] += count
            require(row[key] == counts, 'Aggregate history transition counts differ')
    return report


def _header(report, number):
    return deepcopy(report['snapshots'][number - 1])


def _task_header(task):
    return {key: deepcopy(task[key]) for key in ('task_id', 'task_sha256', 'original_proposal_numbers')}


def _transition_header(report, row):
    return {
        'before_snapshot': _header(report, row['before_snapshot_number']),
        'after_snapshot': _header(report, row['after_snapshot_number']),
    }


def _rows(report, kind):
    if kind == 'snapshot_transition':
        for row in report['transitions']:
            yield {**_transition_header(report, row), **deepcopy(row)}
        return
    for task in report['task_histories']:
        header = _task_header(task)
        if kind == 'task_snapshot':
            for row in task['snapshots']:
                yield {**header, 'snapshot': _header(report, row['snapshot_number']), **deepcopy(row)}
            continue
        for row in task['transitions']:
            common = {
                **header, **_transition_header(report, row),
                'before_snapshot_number': row['before_snapshot_number'],
                'after_snapshot_number': row['after_snapshot_number'],
                'evidence_change': row['evidence_change'], 'acceptance_change': row['acceptance_change'],
            }
            if kind == 'task_transition':
                yield {**common, **{key: deepcopy(row[key]) for key in
                                    ('before_evidence', 'after_evidence', 'before_acceptance',
                                     'after_acceptance', 'artifact_change_counts',
                                     'criterion_change_counts', 'acceptance_transfer_authorized')}}
            else:
                slot_rows = row['artifact_changes'] if kind == 'artifact_transition' else row['criterion_changes']
                for slot in slot_rows:
                    yield {**common, **deepcopy(slot)}


def _scope(report, value):
    first = value['first_snapshot'] or (1 if value['kind'] == 'task_snapshot' else 2)
    last = value['last_snapshot'] or report['snapshot_count']
    require(first <= last <= report['snapshot_count']
            and (value['kind'] == 'task_snapshot' or first >= 2),
            'Requested snapshot range outside retained history or transition endpoint scope')
    tasks = report['task_histories']
    require(set(value['task_ids']) <= {row['task_id'] for row in tasks}
            and set(value['proposal_numbers']) <= {
                n for row in tasks for n in row['original_proposal_numbers']},
            'Requested task or proposal outside retained task history')
    if value['slot_ids']:
        kind = value['kind']
        field = 'artifact_changes' if kind == 'artifact_transition' else 'criterion_changes'
        id_field = 'artifact_id' if kind == 'artifact_transition' else 'criterion_id'
        available = {slot[id_field] for task in tasks for slot in task['transitions'][0][field]}
        require(set(value['slot_ids']) <= available, 'Requested slot outside retained task history')
    return first, last


def _match(row, value, first, last):
    number = row['snapshot_number'] if value['kind'] == 'task_snapshot' else row['after_snapshot_number']
    if not first <= number <= last:
        return False
    if value['task_ids'] and row['task_id'] not in value['task_ids']:
        return False
    if value['proposal_numbers'] and not set(row['original_proposal_numbers']).intersection(value['proposal_numbers']):
        return False
    if value['slot_ids']:
        key = 'artifact_id' if value['kind'] == 'artifact_transition' else 'criterion_id'
        if row[key] not in value['slot_ids']:
            return False
    for key in ('evidence_change', 'acceptance_change'):
        if value[key] != 'all' and value[key] != row[key]:
            return False
    return value['slot_change'] == 'all' or value['slot_change'] == row['change']


def _cursor(source, query_pin, offset):
    return {'format': CURSOR, 'history_sha256': source, 'query_sha256': query_pin, 'offset': offset}


def page(report, expected, value, cursor=None):
    """Emit bounded exact categorical history rows and an independently bound cursor."""
    validate(value)
    _source(report, expected)
    first, last = _scope(report, value)
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        exact(cursor, CURSOR_KEYS)
        offset = planning.integer(cursor['offset'], 1)
        require(cursor == _cursor(expected, query_pin, offset),
                'Cursor does not refer to exact retained history query')
    population = matching = 0
    candidates = []
    changes = Counter()
    for row in _rows(report, value['kind']):
        population += 1
        if _match(row, value, first, last):
            if offset <= matching < offset + value['max_rows']:
                candidates.append(row)
            matching += 1
            if 'change' in row:
                changes[row['change']] += 1
    require(cursor is None or offset < matching, 'History cursor outside matching population')

    def body(rows):
        end = offset + len(rows)
        result = {
            'format': FORMAT, 'investigation_plan_sha256': report['investigation_plan_sha256'],
            'investigation_history_sha256': expected, 'query': value, 'query_sha256': query_pin,
            'effective_snapshot_endpoint_range': [first, last],
            'coverage': {
                'retained_snapshot_count': report['snapshot_count'],
                'original_task_count': report['task_count'],
                'total_rows_before_filters': population, 'matching_rows': matching,
                'excluded_by_filters': population - matching,
                'rows_before_page': offset, 'returned_rows': len(rows),
                'remaining_matching_rows': matching - end,
                'all_matching_rows_on_this_page': offset == 0 and end == matching,
                'matching_slot_change_counts': dict(changes),
            },
            'rows': rows,
            'next_cursor': _cursor(expected, query_pin, end) if end < matching else None,
            'chronology_independently_verified': False, 'historical_completeness_verified': False,
            'actual_task_execution_verified': False, 'measurement_truth_verified': False,
            'artifact_authenticity_verified': False, 'acceptance_transfer_authorized': False,
            'production_deployment_approved': False, 'external_distribution_authorized': False,
            'execution_authorized': False, 'resolved_original_action_count': 0,
            'interpretation': ('Bounded categorical rows from explicit retained local declarations. '
                               'Transition windows refer to the after snapshot. Pagination completeness '
                               'does not establish historical completeness or real-world outcome.'),
        }
        result[PIN] = digest(result)
        return result

    result = body([])
    require(len(canonical(result)) <= value['max_bytes'], 'History page metadata exceeds byte budget')
    for row in candidates:
        proposed = body([*result['rows'], row])
        if len(canonical(proposed)) > value['max_bytes']:
            break
        result = proposed
    require(result['rows'] or not candidates, 'Next complete history row exceeds byte budget')
    return result
