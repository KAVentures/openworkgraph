"""Original normalized import binds later observation and evidence custody."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as binding
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from evals import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator import retain
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def material(tmp_path):
    source, paths = retain(tmp_path)
    receipt = imported.preview(*source, confirmed=True)
    root = tmp_path / 'import'
    imported.export(*source, root=root, expected=receipt[imported.PIN], confirmed=True)
    value = binding.author(*source, root, receipt[imported.PIN], confirmed=True)
    path, pin = save(tmp_path / 'binding.json', value['binding'])
    args = (*source[:2], path, pin, root / imported.OBSERVATIONS, receipt['observations_bytes_sha256'],
            root / imported.EVIDENCE_INDEX, receipt['evidence_index_bytes_sha256'])
    return args, source, paths, root, receipt


def test_binding_reproduces_original_import_and_direct_artifact_paths(tmp_path):
    args, source, paths, root, receipt = material(tmp_path)
    result = binding.preview(*args, confirmed=True)
    assert result['original_normalized_sources_reproduced']
    assert result['original_imported_evidence_path_count'] == 2
    assert result['original_imported_evidence_paths_preserved']
    assert not result['source_truth_verified']
    target = tmp_path / 'binding-report.json'
    assert binding.export(*args, target=target, expected=result[binding.PIN], confirmed=True) == result
    assert binding.verify(*args, target=target, expected=result[binding.PIN], confirmed=True) == result


def test_later_assessment_evidence_index_must_preserve_imported_source_paths(tmp_path):
    args, source, paths, root, receipt = material(tmp_path)
    spec = json.loads(args[0].read_bytes())
    observed = json.loads(args[4].read_bytes())
    declared = assess.template(spec, args[1], observed, args[5], 'collector', 'assessor')
    index = custody.template(spec, args[1], observed, args[5], declared, custody.digest(declared))
    original = json.loads(args[6].read_bytes())
    by_pin = {row['evidence_bytes_sha256']: row for row in original['artifacts']}
    for row in index['artifacts']:
        row['path'] = by_pin[row['evidence_bytes_sha256']]['path']
    new = save(tmp_path / 'assessed-index.json', index)
    result = binding.preview(*args[:6], *new, confirmed=True)
    assert result['customer_evidence_index_bytes_sha256'] == new[1]
    index['artifacts'][0]['path'] = None
    new = save(tmp_path / 'substituted-index.json', index)
    with pytest.raises(ValueError):
        binding.preview(*args[:6], *new, confirmed=True)


@pytest.mark.parametrize('which', ['binding', 'source_index', 'csv', 'receipt', 'catalog', 'observations'])
def test_tampering_refused(tmp_path, which):
    args, source, paths, root, receipt = material(tmp_path)
    path = {'binding': args[2], 'source_index': source[2], 'csv': paths[0],
            'receipt': root / imported.RECEIPT, 'catalog': root / imported.CATALOG,
            'observations': args[4]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        binding.preview(*args, confirmed=True)


def test_output_boundary_refuses_original_package_and_sources(tmp_path):
    args, source, paths, root, receipt = material(tmp_path)
    result = binding.preview(*args, confirmed=True)
    for path in (*args[::2], *source[::2], *paths, root / 'extra.json'):
        with pytest.raises(ValueError):
            binding.export(*args, target=path, expected=result[binding.PIN], confirmed=True)
