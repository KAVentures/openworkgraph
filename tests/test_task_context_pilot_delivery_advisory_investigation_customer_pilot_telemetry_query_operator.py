"""Exact source-backed bounded review pages and retained continuation files."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_query_operator as operator
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry_query as query
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator import retain


def test_paginated_private_query_round_trip(tmp_path):
    args, paths = retain(tmp_path)
    value = query.query('candidates', max_rows=2, max_bytes=4096)
    first = operator.preview(*args, value, confirmed=True)
    output = tmp_path / 'page.json'
    assert operator.export(*args, value, target=output, expected=first[query.PIN], confirmed=True) == first
    assert operator.verify(*args, value, target=output, expected=first[query.PIN], confirmed=True) == first
    cursor = operator.cursor_template(output, first[query.PIN], confirmed=True)
    cursor_path = tmp_path / 'cursor.json'
    assert operator.export_cursor(output, first[query.PIN], cursor_path, cursor['cursor_bytes_sha256'],
                                  confirmed=True) == cursor
    second = operator.preview(*args, value, None, None, cursor_path, cursor['cursor_bytes_sha256'], confirmed=True)
    assert second['matching_rows_before_page'] == 2
    assert set(row['candidate_sha256'] for row in first['rows']).isdisjoint(
        row['candidate_sha256'] for row in second['rows'])
    assert len(query.canonical(second)) <= value['max_bytes']
    assert str(tmp_path).encode() not in query.canonical(second)


def test_tampering_and_source_output_alias_refused(tmp_path):
    args, paths = retain(tmp_path)
    value = query.query('fields')
    result = operator.preview(*args, value, confirmed=True)
    for path in (*args[::2], *paths):
        with pytest.raises(ValueError):
            operator.export(*args, value, target=path, expected=result[query.PIN], confirmed=True)
    paths[0].write_bytes(paths[0].read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, value, confirmed=True)


def test_derivative_source_query_reopens_original_trial_report(tmp_path):
    from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_derivatives import retain
    args, _, original, _ = retain(tmp_path)
    value = query.query('candidates', roles=['metrics.provider_input_tokens'])
    result = operator.preview(*args, value, confirmed=True)
    assert result['matching_candidate_count'] == 4
    original[4].write_bytes(original[4].read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, value, confirmed=True)
