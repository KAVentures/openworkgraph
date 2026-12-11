"""Bounded field and candidate pages preserve adverse and missing evidence."""
import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry_query as query
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from test_task_context_pilot_delivery_advisory_customer_pilot_telemetry import inputs, p


def material():
    spec, _, value = inputs()
    return spec, p(spec), p('index'), value, value[telemetry.CATALOG_PIN]


def test_fields_include_missing_population_and_no_unbounded_rosters():
    args = material()
    value = query.query(max_rows=100, max_bytes=query.MAX_BYTES)
    result = query.page(*args, value)
    assert result['frozen_field_count'] == 4 * len(telemetry.ROLES)
    assert result['original_candidate_count'] == 6
    assert result['matching_field_count'] == result['frozen_field_count']
    assert any(row['state'] == 'missing' for row in result['rows'])
    assert all('candidate_sha256s' not in row for row in result['rows'])
    assert len(query.canonical(result)) <= value['max_bytes']


def test_candidate_pages_preserve_exact_roster_without_duplicates():
    args = material()
    value = query.query('candidates', max_rows=1, max_bytes=4096)
    result = query.page(*args, value)
    rows = result['rows'][:]
    while result['next_cursor'] is not None:
        result = query.page(*args, value, cursor=result['next_cursor'])
        assert len(query.canonical(result)) <= value['max_bytes']
        rows.extend(result['rows'])
    assert len(rows) == len({row['candidate_sha256'] for row in rows}) == 6
    assert result['remaining_matching_row_count'] == 0


def test_critical_field_returns_both_favorable_and_adverse_candidates():
    args = material()
    result = query.page(*args, query.query('candidates', critical_only=True))
    assert result['matching_field_count'] == 1
    assert result['matching_candidate_count'] == 2
    assert sum(row['critical_failure_candidate'] for row in result['rows']) == 1
    assert sum(row['effective_in_observations'] for row in result['rows']) == 1
    assert next(row for row in result['rows'] if row['effective_in_observations'])['critical_failure_candidate']


def test_source_filter_keeps_total_field_denominator_and_candidates():
    args = material()
    result = query.page(*args, query.query(sources=['collector-a'], roles=['safety']))
    assert result['matching_field_count'] == result['matching_candidate_count'] == 1
    row = result['rows'][0]
    assert row['candidate_count'] == 2
    assert row['candidate_rows_omitted_by_source_filter'] == 1
    assert row['matching_candidate_count'] == 1


def test_empty_result_is_not_unknown_or_zero_population():
    args = material()
    result = query.page(*args, query.query('candidates', occurrences=['c0004'], roles=['safety']))
    assert result['rows'] == []
    assert result['matching_candidate_count'] == 0
    assert result['frozen_occurrence_count'] == 4
    assert result['original_candidate_count'] == 6
    assert result['next_cursor'] is None


@pytest.mark.parametrize('which', ['index', 'catalog', 'query', 'selection', 'offset'])
def test_cursor_cannot_be_reused_after_source_query_or_selection_change(which):
    args = list(material())
    value = query.query('candidates', max_rows=1)
    result = query.page(*args, value)
    cursor = result['next_cursor']
    kwargs = {}
    if which == 'index':
        args[2] = p('different index')
    elif which == 'catalog':
        cursor['telemetry_catalog_sha256'] = p('different catalog')
    elif which == 'query':
        value = query.query('candidates', max_rows=2)
    elif which == 'selection':
        declaration = telemetry.selection_template(args[0], args[1], args[3], args[4], 'reviewer')
        kwargs = {'declaration': declaration, 'declaration_pin': p(declaration)}
    else:
        cursor['offset'] = 99999
    with pytest.raises(ValueError):
        query.page(*args, value, cursor=cursor, **kwargs)


@pytest.mark.parametrize('kwargs', [{'occurrences': ['unknown']}, {'sources': ['unknown']},
                                  {'roles': ['unknown']}, {'states': ['unknown']},
                                  {'arms': ['unknown']}, {'cases': ['unknown']},
                                  {'max_rows': 0}, {'max_bytes': 1}, {'critical_only': 1},
                                  {'occurrences': ['c0001', 'c0001']}])
def test_invalid_selectors_refused(kwargs):
    with pytest.raises(ValueError):
        query.page(*material(), query.query(**kwargs))


def test_review_reason_remains_private_and_effective_safety_not_selected():
    args = material()
    declaration = telemetry.selection_template(args[0], args[1], args[3], args[4], 'reviewer')
    group = next(row for row in args[3]['groups'] if row['occurrence_id'] == 'c0001' and row['role'] == 'safety')
    row = next(row for row in declaration['fields'] if row['role'] == 'safety')
    row.update(state='select', selected_candidate_sha256=group['candidate_sha256s'][-1],
               private_reason='Local private explanation')
    result = query.page(*args, query.query('candidates', critical_only=True),
                        declaration=declaration, declaration_pin=p(declaration))
    assert b'Local private explanation' not in query.canonical(result)
    assert next(row for row in result['rows'] if row['selected_by_declaration'])['critical_failure_candidate'] is False
    assert next(row for row in result['rows'] if row['effective_in_observations'])['critical_failure_candidate'] is True
