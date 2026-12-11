"""Bounded local review of normalized telemetry fields and exact candidates.

The original frozen catalog and optional explicit selection are reprojected.
Fields and candidates have independent denominators. A field may have no
candidates, and an adverse effective candidate may differ from the selected
candidate. Queries never include original file paths or private review reasons.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

QUERY = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-query.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-page.v1'
CURSOR = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-cursor.v1'
PIN = 'advisory_customer_pilot_telemetry_page_sha256'
VIEWS = ('fields', 'candidates')
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
MAX_ROWS = 100
MAX_SELECTORS = 192
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def query(view='fields', *, occurrences=(), cases=(), arms=(), roles=(), states=(),
          sources=(), critical_only=False, max_rows=20, max_bytes=16384):
    value = {'format': QUERY, 'view': view, 'occurrences': list(occurrences),
             'cases': list(cases), 'arms': list(arms), 'roles': list(roles),
             'states': list(states), 'sources': list(sources), 'critical_only': critical_only,
             'max_rows': max_rows, 'max_bytes': max_bytes}
    return validate(value)


def validate(value):
    matrix.exact(value, ('format', 'view', 'occurrences', 'cases', 'arms', 'roles',
                         'states', 'sources', 'critical_only', 'max_rows', 'max_bytes'))
    require(value['format'] == QUERY and value['view'] in VIEWS and type(value['critical_only']) is bool,
            'Explicit supported telemetry query required')
    for key in ('occurrences', 'cases', 'arms', 'roles', 'states', 'sources'):
        items = value[key]
        require(isinstance(items, list) and len(items) <= MAX_SELECTORS,
                'Bounded telemetry query selectors required')
        for item in items:
            if key == 'roles':
                require(item in telemetry.ROLES, 'Unknown normalized field role')
            elif key == 'states':
                require(item in telemetry.STATES, 'Unknown normalized selection state')
            else:
                matrix.label(item)
        require(len(set(items)) == len(items), 'Repeated telemetry selector')
    matrix.integer(value['max_rows'], 1, MAX_ROWS)
    matrix.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def _selectors(spec, spec_pin, catalog, value):
    slots = pilot.slots(spec, spec_pin)
    known = {'occurrences': {row['occurrence_id'] for row in slots},
             'cases': {row['case_id'] for row in slots}, 'arms': {row['arm_id'] for row in slots},
             'sources': {row['source_label'] for row in catalog['sources']}}
    require(all(set(value[key]) <= items for key, items in known.items()),
            'Telemetry query selector outside frozen population')


def _field_matches(row, value):
    return (not value['critical_only'] or row['original_critical_failure_candidate_present']) and all(
        not value[key] or row[field] in value[key] for key, field in (
            ('occurrences', 'occurrence_id'), ('cases', 'case_id'), ('arms', 'arm_id'),
            ('roles', 'role'), ('states', 'state')))


def _source_matches(row, value):
    return not value['sources'] or row['source_label'] in value['sources']


def _population(catalog, projected, value):
    candidates = {}
    for row in catalog['candidates']:
        candidates.setdefault((row['occurrence_id'], row['role']), []).append(row)
    groups = {(row['occurrence_id'], row['role']): row for row in catalog['groups']}
    matched_fields, matched_candidates = [], []
    for field in projected['fields']:
        key = (field['occurrence_id'], field['role'])
        originals = candidates.get(key, [])
        if not _field_matches(field, value):
            continue
        selected = [row for row in originals if _source_matches(row, value)]
        if value['sources'] and not selected:
            continue
        group = groups[key]
        # Never include the unbounded candidate roster in a field row.
        # The exact roster digest and total remain available for drilldown.
        matched_fields.append({**deepcopy(field), 'unit': group['unit'],
                               'distinct_value_count': group['distinct_value_count'],
                               'matching_candidate_count': len(selected),
                               'candidate_rows_omitted_by_source_filter': len(originals) - len(selected)})
        for row in selected:
            matched_candidates.append({**deepcopy(row), 'case_id': field['case_id'], 'arm_id': field['arm_id'],
                                       'field_state': field['state'],
                                       'field_candidate_roster_sha256': field['candidate_roster_sha256'],
                                       'field_candidate_count': field['candidate_count'],
                                       'selected_by_declaration': row['candidate_sha256'] == field['selected_candidate_sha256'],
                                       'effective_in_observations': row['candidate_sha256'] == field['effective_candidate_sha256'],
                                       'critical_failure_candidate': row['role'] == 'safety' and
                                           row['value'] == pilot.SAFETY[1]})
    return matched_fields, matched_candidates


def _cursor(spec_pin, index_pin, catalog_pin, selection_pin, query_pin, offset):
    return {'format': CURSOR, 'frozen_specification_sha256': spec_pin,
            'source_index_bytes_sha256': index_pin, 'telemetry_catalog_sha256': catalog_pin,
            'selection_declaration_bytes_sha256': selection_pin, 'query_sha256': query_pin,
            'offset': offset}


def page(spec, spec_pin, index_pin, catalog, catalog_pin, value, *,
         declaration=None, declaration_pin=None, cursor=None):
    """The index digest is a caller-bound identity, not a byte-custody claim.

    The local wrapper independently reproduces the original normalized
    sources and any declared trial derivatives on each request.
    """
    validate(value)
    require(matrix.pin(index_pin), 'Exact normalized source index identity required')
    projected = telemetry.project(spec, spec_pin, catalog, catalog_pin, declaration, declaration_pin)
    _selectors(spec, spec_pin, catalog, value)
    fields, candidates = _population(catalog, projected, value)
    selected = fields if value['view'] == VIEWS[0] else candidates
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        matrix.exact(cursor, ('format', 'frozen_specification_sha256', 'source_index_bytes_sha256',
                             'telemetry_catalog_sha256', 'selection_declaration_bytes_sha256',
                             'query_sha256', 'offset'))
        offset = matrix.integer(cursor['offset'], 1, len(selected) - 1)
        require(cursor == _cursor(spec_pin, index_pin, catalog_pin, declaration_pin, query_pin, offset),
                'Continuation differs from exact telemetry sources, selection or query')
    total_rows = projected['frozen_field_count'] if value['view'] == VIEWS[0] else catalog['source_record_count']

    def build(rows):
        end = offset + len(rows)
        result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
                  'source_index_bytes_sha256': index_pin, 'telemetry_catalog_sha256': catalog_pin,
                  'selection_declaration_bytes_sha256': declaration_pin,
                  'telemetry_import_sha256': projected[telemetry.PIN],
                  'query_sha256': query_pin, 'query': deepcopy(value),
                  'frozen_occurrence_count': projected['frozen_occurrence_count'],
                  'frozen_field_count': projected['frozen_field_count'],
                  'original_candidate_count': catalog['source_record_count'],
                  'matching_field_count': len(fields), 'matching_candidate_count': len(candidates),
                  'view_population_count': total_rows, 'matching_row_count': len(selected),
                  'excluded_by_filters': total_rows - len(selected), 'matching_rows_before_page': offset,
                  'returned_row_count': len(rows), 'remaining_matching_row_count': len(selected) - end,
                  'rows': rows, 'all_matching_rows_on_this_page': offset == 0 and end == len(selected),
                  'next_cursor': _cursor(spec_pin, index_pin, catalog_pin, declaration_pin, query_pin, end)
                      if end < len(selected) else None,
                  'cursor_is_logical_continuation_not_access_authority': True,
                  'original_source_bytes_read_in_pure_projection': False,
                  'original_critical_failure_candidate_field_count':
                      projected['original_critical_failure_candidate_field_count'],
                  'private_review_reasons_included': False, 'original_file_paths_included': False,
                  'source_truth_verified': False, 'deployment_approved': False,
                  'execution_authorized': False, 'external_distribution_authorized': False}
        result[PIN] = digest(result)
        return result

    result = build([])
    require(len(canonical(result)) <= value['max_bytes'], 'Telemetry page metadata exceeds byte budget')
    for row in selected[offset:offset + value['max_rows']]:
        candidate = build([*result['rows'], row])
        if len(canonical(candidate)) > value['max_bytes']:
            break
        result = candidate
    require(result['rows'] or not selected[offset:], 'Next complete telemetry row exceeds byte budget')
    return result
