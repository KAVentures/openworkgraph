"""Bounded private trial retrieval over an exactly pinned frozen matrix.

The pure projection recomputes every original trial and aggregate using the
frozen specification. It does not reopen the retained attempt directories.
The caller must separately reproduce them when fresh custody is required.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

QUERY = 'openworkgraph.delivery-advisory-trial-query.v1'
FORMAT = 'openworkgraph.delivery-advisory-trial-page.v1'
CURSOR = 'openworkgraph.delivery-advisory-trial-cursor.v1'
PIN = 'advisory_trial_page_sha256'
VIEWS = ('compact', 'full')
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def query(view='compact', *, cases=(), arms=(), states=(), replicates=(), max_rows=20, max_bytes=16384):
    value = {'format': QUERY, 'view': view, 'cases': list(cases), 'arms': list(arms), 'states': list(states),
             'replicates': list(replicates), 'max_rows': max_rows, 'max_bytes': max_bytes}
    return validate(value)


def validate(value):
    matrix.exact(value, ('format', 'view', 'cases', 'arms', 'states', 'replicates', 'max_rows', 'max_bytes'))
    require(value['format'] == QUERY and value['view'] in VIEWS, 'Explicit supported trial query required')
    for key, maximum in (('cases', matrix.MAX_CASES), ('arms', matrix.MAX_ARMS), ('states', len(matrix.STATES)),
                         ('replicates', matrix.MAX_REPLICATES)):
        items = value[key]
        require(isinstance(items, list) and len(items) <= maximum, 'Explicit bounded selector population required')
        for item in items:
            if key == 'replicates':
                matrix.integer(item, 1, matrix.MAX_REPLICATES)
            elif key == 'states':
                require(item in matrix.STATES, 'Explicit supported trial state required')
            else:
                matrix.label(item)
        require(len(set(items)) == len(items), 'Repeated query selector')
    matrix.integer(value['max_rows'], 1, matrix.MAX_TRIALS)
    matrix.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def source(specification, spec_pin, report, report_pin):
    matrix.validate(specification, spec_pin)
    require(isinstance(report, dict) and report.get('format') == matrix.FORMAT
            and matrix.pin(report_pin) and report.get(matrix.PIN) == report_pin
            and report.get('frozen_specification_sha256') == spec_pin
            and digest({key: value for key, value in report.items() if key != matrix.PIN}) == report_pin,
            'Independent exact original retained trial report required')
    rows = report['trials']
    require(isinstance(rows, list) and len(rows) == len(matrix.trials(specification, spec_pin)),
            'Original retained trial population differs')
    observations = []
    for row in rows:
        require(isinstance(row, dict) and all(key in row for key in matrix.TRIAL_FIELDS), 'Original trial observation incomplete')
        observations.append({key: row[key] for key in matrix.TRIAL_FIELDS})
    actual = matrix.project(specification, spec_pin, observations)
    require(canonical(actual) == canonical(report), 'Original trial report differs from exact roster recomputation')
    return rows


def _selectors(specification, value):
    require(set(value['cases']) <= {row['case_id'] for row in specification['cases']}
            and set(value['arms']) <= {row['arm_id'] for row in specification['arms']}
            and all(n <= specification['replicates'] for n in value['replicates']),
            'Query selector is outside the frozen roster')


def _matches(row, value):
    return all(not value[key] or row[field] in value[key] for key, field in (
        ('cases', 'case_id'), ('arms', 'arm_id'), ('states', 'state'), ('replicates', 'replicate')))


def _compact(row):
    fields = ('trial_id', 'case_id', 'arm_id', 'replicate', 'request_sha256', 'state', 'inspection_sha256',
              'client_result_sha256', 'response_bytes_sha256', 'local_transport_elapsed_ms',
              'provider_declared_usage', 'earlier_trial_with_same_result', 'earlier_trial_with_same_response')
    return {key: deepcopy(row[key]) for key in fields}


def _cursor(spec_pin, report_pin, query_pin, offset):
    return {'format': CURSOR, 'frozen_specification_sha256': spec_pin, 'trial_report_sha256': report_pin,
            'query_sha256': query_pin, 'offset': offset}


def page(specification, spec_pin, report, report_pin, value, cursor=None):
    validate(value)
    rows = source(specification, spec_pin, report, report_pin)
    _selectors(specification, value)
    selected = [row for row in rows if _matches(row, value)]
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        matrix.exact(cursor, ('format', 'frozen_specification_sha256', 'trial_report_sha256', 'query_sha256', 'offset'))
        offset = matrix.integer(cursor['offset'], 1, len(selected) - 1)
        require(cursor == _cursor(spec_pin, report_pin, query_pin, offset), 'Continuation differs from exact frozen report and query')
    render = _compact if value['view'] == VIEWS[0] else deepcopy

    def body(items):
        end = offset + len(items)
        result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin, 'trial_report_sha256': report_pin,
                  'query_sha256': query_pin, 'query': deepcopy(value), 'frozen_trial_count': len(rows),
                  'matching_trial_count': len(selected), 'excluded_by_filters': len(rows) - len(selected),
                  'matching_trials_before_page': offset, 'returned_trial_count': len(items),
                  'remaining_matching_trial_count': len(selected) - end, 'rows': items,
                  'next_cursor': _cursor(spec_pin, report_pin, query_pin, end) if end < len(selected) else None,
                  'all_matching_trials_on_this_page': offset == 0 and end == len(selected),
                  'original_roster_reprojected': True, 'retained_attempt_sources_reproduced': False,
                  'historical_completeness_verified': False, 'semantic_correctness_verified': False,
                  'provider_ranking_established': False, 'execution_authorized': False,
                  'external_distribution_authorized': False}
        result[PIN] = digest(result)
        return result

    result = body([])
    require(len(canonical(result)) <= value['max_bytes'], 'Trial page metadata exceeds byte budget')
    for row in selected[offset:offset + value['max_rows']]:
        candidate = body([*result['rows'], render(row)])
        if len(canonical(candidate)) > value['max_bytes']:
            break
        result = candidate
    require(result['rows'] or not selected[offset:], 'Next complete trial row exceeds byte budget')
    return result
