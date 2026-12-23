"""Original telemetry provenance is part of the versioned customer package."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from evals import task_context_pilot_delivery_advisory_customer_pilot_package_manifest as manifest
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path):
    args, original_source, paths, root, receipt = material(tmp_path)
    spec = json.loads(args[0].read_bytes())
    criteria = acceptance.specification(spec, args[1], 'criteria', [
        acceptance.arm_thresholds(arm['arm_id'], dict.fromkeys(acceptance.METRICS, 5000)) for arm in spec['arms']])
    sources = dict.fromkeys(manifest.FIELDS)
    for role, index in (('specification', 0), ('telemetry_binding', 2), ('observations', 4), ('evidence_index', 6)):
        sources[role] = manifest.binding(role, *args[index:index + 2])
    sources['criteria'] = manifest.binding('criteria', *save(tmp_path / 'criteria.json', criteria))
    value = manifest.specification('pilot', sources)
    return save(tmp_path / 'manifest.json', value), sources, paths, root


def test_versioned_package_reproduces_telemetry_import_and_retains_link(tmp_path):
    args, sources, paths, original_root = retain(tmp_path)
    receipt = package.preview(*args, confirmed=True)
    assert receipt['format'] == package.FORMAT_V2
    root = tmp_path / 'customer-package'
    assert package.export(*args, root, receipt[package.PIN], confirmed=True) == receipt
    assert package.verify(*args, root, receipt[package.PIN], confirmed=True) == receipt
    assert set(p.name for p in root.iterdir()) == set(package.BASE_FILES) | {package.RECEIPT, package.TELEMETRY}
    value = json.loads((root / package.TELEMETRY).read_bytes())
    assert value['telemetry_binding_bytes_sha256'] == sources['telemetry_binding']['sha256']
    assert value['original_normalized_sources_reproduced']
    measured = json.loads((root / package.MEASUREMENT).read_bytes())
    assert measured['measurement']['arms'][0]['safety_counts'][pilot.SAFETY[1]] == 1
    result = inspector.inspect(root, receipt[package.PIN], confirmed=True)
    assert result['verified_file_count'] == 5
    assert not result['original_source_bytes_read_in_this_operation']
    paths[0].write_bytes(paths[0].read_bytes() + b' ')
    with pytest.raises(ValueError):
        package.verify(*args, root, receipt[package.PIN], confirmed=True)
    assert inspector.inspect(root, receipt[package.PIN], confirmed=True) == result


def test_nested_output_in_original_import_is_refused(tmp_path):
    args, sources, paths, original_root = retain(tmp_path)
    receipt = package.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        package.export(*args, original_root / 'new', receipt[package.PIN], confirmed=True)


def test_dropped_imported_evidence_refused_even_with_new_manifest_pin(tmp_path):
    args, sources, paths, original_root = retain(tmp_path)
    evidence = json.loads(Path(sources['evidence_index']['path']).read_bytes())
    evidence['artifacts'][0]['path'] = None
    sources['evidence_index'] = manifest.binding('evidence_index', *save(tmp_path / 'changed-index.json', evidence))
    revised = save(tmp_path / 'new-manifest.json', manifest.specification('pilot', sources))
    with pytest.raises(ValueError):
        package.preview(*revised, confirmed=True)
