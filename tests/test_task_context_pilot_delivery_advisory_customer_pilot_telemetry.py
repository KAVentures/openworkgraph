"""Normalize exact CSV values, keep ambiguity and original critical candidates."""
import csv
from copy import deepcopy
from hashlib import sha256
import io

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from test_task_context_pilot_delivery_advisory_customer_pilot import material, p


def source(label, rows, header=telemetry.HEADER):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(header)
    writer.writerows(rows)
    raw = stream.getvalue().encode('utf-8')
    return label, sha256(raw).hexdigest(), raw


def inputs():
    spec, _ = material()
    sources = [
        source('collector-a', [('c0001', 'r1', 'metrics.implementation_human_minutes', 'minutes', '15'),
                               ('c0001', 'r2', 'safety', 'state', pilot.SAFETY[1]),
                               ('c0001', 'r3', 'costs_microunits.provider_billed', 'SEK_microunits', '0')]),
        source('collector-b', [('c0001', 'r1', 'metrics.implementation_human_minutes', 'minutes', '15'),
                               ('c0001', 'r2', 'safety', 'state', pilot.SAFETY[0]),
                               ('c0002', 'r3', 'outcome', 'state', 'success')])]
    value = telemetry.catalog(spec, p(spec), sources)
    return spec, sources, value


def test_equal_candidates_still_require_explicit_review():
    spec, sources, value = inputs()
    result = telemetry.project(spec, p(spec), value, value[telemetry.CATALOG_PIN])
    rows = result['observations']['occurrences']
    assert rows[0]['metrics']['implementation_human_minutes'] is None
    assert rows[0]['safety']['state'] == pilot.SAFETY[1]
    assert rows[0]['costs_microunits']['provider_billed']['value'] == 0
    assert rows[1]['outcome']['state'] == 'success'
    assert rows[1]['outcome']['source_sha256'] == sources[1][1]
    assert result['field_state_counts']['ambiguous_pending'] == 2
    assert result['original_critical_failure_candidate_field_count'] == 1
    assert not result['source_truth_verified']


def test_explicit_selection_preserves_original_adverse_candidate():
    spec, sources, value = inputs()
    expected = value[telemetry.CATALOG_PIN]
    declaration = telemetry.selection_template(spec, p(spec), value, expected, 'reviewer')
    groups = {(row['occurrence_id'], row['role']): row for row in value['groups']}
    for row in declaration['fields']:
        group = groups[row['occurrence_id'], row['role']]
        row.update(state='select', selected_candidate_sha256=group['candidate_sha256s'][-1],
                   private_reason='Local source review')
    result = telemetry.project(spec, p(spec), value, expected, declaration, p(declaration))
    assert result['observations']['occurrences'][0]['safety']['state'] == pilot.SAFETY[1]
    safety = next(row for row in result['fields'] if row['occurrence_id'] == 'c0001' and row['role'] == 'safety')
    assert safety['critical_failure_preserved_over_selection']
    assert safety['selected_candidate_sha256'] != safety['effective_candidate_sha256']
    assert result['original_critical_failure_candidate_field_count'] == 1
    assert result['field_state_counts']['explicitly_selected'] == 2
    assert b'Local source review' not in telemetry.canonical(result)


def test_empty_source_population_preserves_all_frozen_slots():
    spec, _ = material()
    value = telemetry.catalog(spec, p(spec), [])
    result = telemetry.project(spec, p(spec), value, value[telemetry.CATALOG_PIN])
    assert result['frozen_occurrence_count'] == 4
    assert result['field_state_counts']['missing'] == 4 * len(telemetry.ROLES)
    assert all(row['outcome'] is None for row in result['observations']['occurrences'])


@pytest.mark.parametrize('which', ['header', 'occurrence', 'role', 'unit', 'negative', 'bool', 'decimal',
                                   'leading_zero', 'oversize', 'duplicate', 'record_id', 'state'])
def test_invalid_csv_refused(which):
    spec, _ = material()
    row = ['c0001', 'r1', 'metrics.implementation_human_minutes', 'minutes', '15']
    header = telemetry.HEADER
    if which == 'header': header = (*header, 'extra')
    elif which == 'occurrence': row[0] = 'unknown'
    elif which == 'role': row[2] = 'extra'
    elif which == 'unit': row[3] = 'seconds'
    elif which == 'negative': row[4] = '-1'
    elif which == 'bool': row[4] = 'True'
    elif which == 'decimal': row[4] = '1.5'
    elif which == 'leading_zero': row[4] = '015'
    elif which == 'oversize': row[4] = str(pilot.MAX_METRIC + 1)
    elif which == 'record_id': row[1] = 'contains spaces'
    elif which == 'state': row[2:] = ['outcome', 'state', 'approved']
    rows = [row, row] if which == 'duplicate' else [row]
    with pytest.raises(ValueError):
        telemetry.catalog(spec, p(spec), [source('a', rows, header)])


def test_duplicate_source_bytes_or_labels_are_refused():
    spec, sources, _ = inputs()
    label, pin, raw = sources[0]
    for duplicate in [('other', pin, raw), ('COLLECTOR-A', sources[1][1], sources[1][2])]:
        with pytest.raises(ValueError):
            telemetry.catalog(spec, p(spec), [sources[0], duplicate])


@pytest.mark.parametrize('which', ['pin', 'candidate', 'roster', 'wrong_choice', 'pending_reason', 'extra_field'])
def test_exact_selection_and_catalog_identity_required(which):
    spec, sources, value = inputs()
    expected = value[telemetry.CATALOG_PIN]
    declaration = telemetry.selection_template(spec, p(spec), value, expected, 'reviewer')
    if which == 'candidate':
        value['candidates'][0]['value'] = 999
        value[telemetry.CATALOG_PIN] = p({key: item for key, item in value.items() if key != telemetry.CATALOG_PIN})
        expected = value[telemetry.CATALOG_PIN]
    elif which == 'roster': declaration['fields'][0]['candidate_roster_sha256'] = '0' * 64
    elif which == 'wrong_choice':
        declaration['fields'][0].update(state='select', selected_candidate_sha256='0' * 64, private_reason='reason')
    elif which == 'pending_reason': declaration['fields'][0]['private_reason'] = 'not pending'
    elif which == 'extra_field': declaration['fields'].append(deepcopy(declaration['fields'][0]))
    with pytest.raises(ValueError):
        telemetry.project(spec, p(spec), value, '0' * 64 if which == 'pin' else expected,
                          declaration, p(declaration))


def test_deterministic_without_mutating_sources():
    spec, sources, value = inputs()
    saved = deepcopy(value)
    result = telemetry.project(spec, p(spec), value, value[telemetry.CATALOG_PIN])
    assert result == telemetry.project(spec, p(spec), value, value[telemetry.CATALOG_PIN])
    result['observations']['occurrences'][0]['metrics'].clear()
    assert value == saved
