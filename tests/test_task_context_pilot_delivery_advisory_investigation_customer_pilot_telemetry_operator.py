"""Normalized telemetry packages feed existing customer-pilot declarations."""
from pathlib import Path
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from test_task_context_pilot_delivery_advisory_customer_pilot_telemetry import inputs, p
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path):
    spec, sources, _ = inputs()
    spec_args = save(tmp_path / 'spec.json', spec)
    rows = []
    paths = []
    for label, pin, raw in sources:
        path = tmp_path / (label + '.csv')
        path.write_bytes(raw)
        path.chmod(0o600)
        rows.append(operator.binding(label, path, pin))
        paths.append(path)
    authored = operator.author_index(*spec_args, rows, confirmed=True)
    index_path = tmp_path / 'source-index.json'
    operator.export_index(*spec_args, rows, index_path, authored['source_index_bytes_sha256'], confirmed=True)
    args = (*spec_args, index_path, authored['source_index_bytes_sha256'])
    return args, paths


def test_telemetry_round_trip_feeds_existing_customer_report(tmp_path):
    args, paths = retain(tmp_path)
    catalog = operator.preview_catalog(*args, confirmed=True)
    assert catalog['multiple_candidate_field_count'] == 2
    result = operator.preview(*args, confirmed=True)
    root = tmp_path / 'telemetry'
    assert operator.export(*args, root=root, expected=result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, root=root, expected=result[operator.PIN], confirmed=True) == result
    report = local.preview(*args[:2], root / operator.OBSERVATIONS, result['observations_bytes_sha256'],
                           None, None, root / operator.EVIDENCE_INDEX, result['evidence_index_bytes_sha256'],
                           confirmed=True)
    assert report['measurement']['arms'][0]['safety_counts'][pilot.SAFETY[1]] == 1
    assert report['evidence_custody']['verified_artifact_count'] == 2
    assert not report['source_system_outcomes_independently_verified']


def test_explicit_selection_still_preserves_critical_candidate(tmp_path):
    args, paths = retain(tmp_path)
    catalog = operator.preview_catalog(*args, confirmed=True)
    value = operator.template(*args, 'reviewer', confirmed=True)
    template = tmp_path / 'pending.json'
    operator.export_template(*args, 'reviewer', target=template, expected=value['template_bytes_sha256'], confirmed=True)
    selected = value['template']
    for row in selected['fields']:
        row.update(state='omit', private_reason='Local decision to omit ambiguous value')
    selection_args = save(tmp_path / 'selection.json', selected)
    args = (*args, *selection_args)
    result = operator.preview(*args, confirmed=True)
    root = tmp_path / 'selected'
    operator.export(*args, root=root, expected=result[operator.PIN], confirmed=True)
    observations = json.loads((root / operator.OBSERVATIONS).read_bytes())
    assert observations['occurrences'][0]['safety']['state'] == pilot.SAFETY[1]
    provenance = json.loads((root / operator.PROVENANCE).read_bytes())
    assert provenance['original_critical_failure_candidate_field_count'] == 1
    assert provenance['field_state_counts']['explicitly_omitted'] == 2


@pytest.mark.parametrize('which', ['spec', 'index', 'source'])
def test_exact_sources_required(tmp_path, which):
    args, paths = retain(tmp_path)
    path = {'spec': args[0], 'index': args[2], 'source': paths[0]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_output_boundary_and_partial_package_refused(tmp_path):
    args, paths = retain(tmp_path)
    result = operator.preview(*args, confirmed=True)
    for path in (*args[::2], *paths):
        with pytest.raises(ValueError):
            operator.export(*args, root=path, expected=result[operator.PIN], confirmed=True)
    root = tmp_path / 'telemetry'
    operator.export(*args, root=root, expected=result[operator.PIN], confirmed=True)
    (root / operator.CATALOG).unlink()
    with pytest.raises(ValueError):
        operator.verify(*args, root=root, expected=result[operator.PIN], confirmed=True)
