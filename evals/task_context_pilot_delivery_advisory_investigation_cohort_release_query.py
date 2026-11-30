"""Retrieve bounded categorical release history without distributing source artifacts.

Only a verified retained history can be queried by the filesystem operator.
The pure projection validates source identity and row cardinalities; it does
not independently authenticate the original underlying outcome measurements.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_cohort_revision as revision
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair

FORMAT = 'openworkgraph.delivery-advisory-investigation-cohort-release-page.v1'
QUERY = 'openworkgraph.delivery-advisory-investigation-cohort-release-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-investigation-cohort-release-cursor.v1'
PIN = 'advisory_investigation_cohort_release_page_sha256'
KINDS = ('release', 'group_release', 'case_release', 'case_transition')
MAX_ROWS = 100
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
require = cohort.require
digest = cohort.digest
canonical = cohort.canonical
exact = cohort.exact


def query(kind, *, group_ids=(), case_ids=(), first_release=None, last_release=None,
          change='all', max_rows=20, max_bytes=16384):
    value = {'format': QUERY, 'kind': kind, 'group_ids': list(group_ids),
             'case_ids': list(case_ids), 'first_release': first_release,
             'last_release': last_release, 'change': change,
             'max_rows': max_rows, 'max_bytes': max_bytes}
    validate(value)
    return value


def _selectors(values, maximum):
    require(isinstance(values, list) and len(values) <= maximum,
            'Invalid bounded release history selectors')
    for value in values:
        cohort.identifier(value)
    require(len(set(values)) == len(values), 'Duplicate release history selector')


def validate(value):
    exact(value, ('format', 'kind', 'group_ids', 'case_ids', 'first_release',
                  'last_release', 'change', 'max_rows', 'max_bytes'))
    kind = value['kind']
    require(value['format'] == QUERY and kind in KINDS,
            'Explicit supported release history view required')
    _selectors(value['group_ids'], cohort.MAX_GROUPS)
    _selectors(value['case_ids'], cohort.MAX_CASES)
    require(kind != 'release' or not value['group_ids'] and not value['case_ids'],
            'Release-wide rows cannot use case/group selectors')
    require(kind in ('case_release', 'case_transition') or not value['case_ids'],
            'Case selectors require an explicit case view')
    require(value['change'] in ('all', *revision.CHANGES)
            and (kind == 'case_transition' or value['change'] == 'all'),
            'Change filtering requires the case transition view')
    for field in ('first_release', 'last_release'):
        if value[field] is not None:
            pair.integer(value[field], 1, history.MAX_RELEASES)
    require(value['first_release'] is None or value['last_release'] is None
            or value['first_release'] <= value['last_release'],
            'Invalid release range')
    pair.integer(value['max_rows'], 1, MAX_ROWS)
    pair.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def _source(report, expected):
    require(isinstance(report, dict) and pair.pin(expected)
            and report.get(history.PIN) == expected
            and digest({key: value for key, value in report.items() if key != history.PIN}) == expected
            and report['format'] == history.FORMAT
            and all(report.get(key) is False for key in
                    (*cohort.FALSE_FIELDS, 'chronological_order_verified', 'case_independence_verified'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected exact retained unresolved release history')
    n = pair.integer(report['release_count'], 2, history.MAX_RELEASES)
    cases, groups = report['case_histories'], report['groups']
    require(len(report['releases']) == n and len(report['transitions']) == n - 1
            and len(cases) == report['frozen_case_count']
            and len(groups) == report['group_count'],
            'Original release history population differs')
    group_ids = {row['group_id'] for row in groups}
    case_ids = {row['case_id'] for row in cases}
    require(len(group_ids) == len(groups) and len(case_ids) == len(cases),
            'Duplicate original release case/group identity')
    numbers = list(range(1, n + 1))
    require([row['release_number'] for row in report['releases']] == numbers,
            'Original release ordinal population differs')
    for row in groups:
        require([value['release_number'] for value in row['releases']] == numbers
                and row['frozen_case_count'] == sum(case['group_id'] == row['group_id'] for case in cases),
                'Original release group population differs')
    for row in cases:
        require(row['group_id'] in group_ids
                and [value['release_number'] for value in row['releases']] == numbers
                and [(value['from_release_number'], value['to_release_number'])
                     for value in row['transitions']] == list(zip(numbers, numbers[1:]))
                and all(value['change'] in revision.CHANGES for value in row['transitions']),
                'Original case release and transition population differs')
    return n, group_ids, case_ids


def _population(report, kind):
    if kind == 'release':
        yield from report['releases']
    elif kind == 'group_release':
        for group in report['groups']:
            for row in group['releases']:
                yield {'group_id': group['group_id'], 'metric': group['metric'],
                       'unit': group['unit'], **row}
    else:
        for case in report['case_histories']:
            identity = {key: case[key] for key in ('case_id', 'group_id', 'task_id', 'task_sha256',
                                                    'criterion_id', 'protocol_bytes_sha256')}
            for row in case['releases' if kind == 'case_release' else 'transitions']:
                yield {**identity, **row}


def _match(row, value, first, last):
    number = row['to_release_number'] if value['kind'] == 'case_transition' else row['release_number']
    return (first <= number <= last
            and (not value['group_ids'] or row['group_id'] in value['group_ids'])
            and (not value['case_ids'] or row['case_id'] in value['case_ids'])
            and (value['change'] == 'all' or row['change'] == value['change']))


def _cursor(source, query_pin, offset):
    return {'format': CURSOR, 'release_history_sha256': source,
            'query_sha256': query_pin, 'offset': offset}


def _prepare(report, scope, value):
    """Prepare one exact query against a previously checked source scope."""
    validate(value)
    n, groups, cases = scope
    require(set(value['group_ids']) <= groups and set(value['case_ids']) <= cases,
            'Requested selector outside exact frozen release history')
    first = value['first_release'] if value['first_release'] is not None else 1
    last = value['last_release'] if value['last_release'] is not None else n
    require(1 <= first <= last <= n, 'Requested range outside retained release history')
    population = list(_population(report, value['kind']))
    matches = [row for row in population if _match(row, value, first, last)]
    return n, first, last, len(population), matches


def _prepared_page(report, expected, value, prepared, cursor=None):
    """Emit the same canonical page from a prepared source/query inventory."""
    n, first, last, total, matches = prepared
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        exact(cursor, ('format', 'release_history_sha256', 'query_sha256', 'offset'))
        offset = pair.integer(cursor['offset'], 1, len(matches) - 1)
        require(cursor == _cursor(expected, query_pin, offset),
                'Cursor does not refer to exact retained release history and query')

    def body(rows):
        end = offset + len(rows)
        result = {
            'format': FORMAT, 'release_history_sha256': expected,
            'cohort_specification_sha256': report['cohort_specification_sha256'],
            'query': deepcopy(value), 'query_sha256': query_pin, 'effective_release_range': [first, last],
            'coverage': {'frozen_case_count': report['frozen_case_count'], 'release_count': n,
                         'total_rows_before_filters': total, 'matching_rows': len(matches),
                         'excluded_by_filters': total - len(matches),
                         'rows_before_page': offset, 'returned_rows': len(rows),
                         'remaining_matching_rows': len(matches) - end,
                         'all_matching_rows_on_this_page': offset == 0 and end == len(matches)},
            'rows': deepcopy(rows),
            'next_cursor': _cursor(expected, query_pin, end) if end < len(matches) else None,
            **dict.fromkeys(cohort.FALSE_FIELDS, False),
            'case_independence_verified': False, 'chronological_order_verified': False,
            'resolved_original_action_count': 0,
        }
        result[PIN] = digest(result)
        return result

    result = body([])
    require(len(canonical(result)) <= value['max_bytes'], 'Release page metadata exceeds byte budget')
    for row in matches[offset:offset + value['max_rows']]:
        candidate = body([*result['rows'], row])
        if len(canonical(candidate)) > value['max_bytes']:
            break
        result = candidate
    require(result['rows'] or not matches[offset:], 'Next complete release row exceeds byte budget')
    return result


def page(report, expected, value, cursor=None):
    """Emit complete rows, with fixed original population and exact continuation."""
    validate(value)
    prepared = _prepare(report, _source(report, expected), value)
    return _prepared_page(report, expected, value, prepared, cursor)
