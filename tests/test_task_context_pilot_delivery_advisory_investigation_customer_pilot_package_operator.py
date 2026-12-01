"""Single private package integrates existing customer pilot operators."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from evals import task_context_pilot_delivery_advisory_customer_pilot_package_manifest as manifest
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_joint_economics as joint
from test_task_context_pilot_delivery_advisory_customer_pilot_joint_economics import inputs, p
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path, full=True):
    spec, observations, assessed, cost = inputs()
    criteria = acceptance.specification(spec, p(spec), 'criteria', [
        acceptance.arm_thresholds(arm['arm_id'], dict.fromkeys(acceptance.METRICS, 5000)) for arm in spec['arms']])
    values = {'specification': spec, 'observations': observations, 'criteria': criteria}
    if full:
        values.update(assessment=assessed, cost_ledger=cost)
    sources = dict.fromkeys(manifest.FIELDS)
    for role, value in values.items():
        sources[role] = manifest.binding(role, *save(tmp_path / (role + '.json'), value))
    value = manifest.specification('pilot', sources)
    return save(tmp_path / 'manifest.json', value), sources


@pytest.mark.parametrize('full', [False, True])
def test_private_customer_package_round_trip(tmp_path, full):
    args, sources = retain(tmp_path, full)
    result = package.preview(*args, confirmed=True)
    root = tmp_path / 'package'
    assert package.export(*args, root, result[package.PIN], confirmed=True) == result
    assert package.verify(*args, root, result[package.PIN], confirmed=True) == result
    assert result['original_customer_declarations_reproduced']
    assert not result['provider_contacted']
    assert not result['source_system_outcomes_independently_verified']
    assert set(p.name for p in root.iterdir()) == set(package.BASE_FILES) | {package.RECEIPT} | (
        {package.LEDGER, package.JOINT, package.EVIDENCE} if full else set())
    assert str(tmp_path).encode() not in package.canonical(result)
    if full:
        joined = json.loads((root / package.JOINT).read_bytes())['joint_economics']
        assert all(row['joint_qualification_counts'][joint.STATES[0]] == 2 for row in joined['arms'])
        evidence = json.loads((root / package.EVIDENCE).read_bytes())
        assert evidence['joint_economics_sha256'] == joined[joint.PIN]
        assert not any(row['strict_full_population_evidence_and_reconciliation_gate_met']
                       for row in evidence['coverage']['arms'])


@pytest.mark.parametrize('source', ['specification', 'observations', 'criteria', 'assessment', 'cost_ledger'])
def test_tampered_source_refused(tmp_path, source):
    from pathlib import Path
    args, sources = retain(tmp_path)
    path = Path(sources[source]['path'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        package.preview(*args, confirmed=True)


def test_partial_or_extra_package_refused(tmp_path):
    args, _ = retain(tmp_path)
    result = package.preview(*args, confirmed=True)
    root = tmp_path / 'package'
    package.export(*args, root, result[package.PIN], confirmed=True)
    (root / 'extra').write_text('unexpected')
    with pytest.raises(ValueError):
        package.verify(*args, root, result[package.PIN], confirmed=True)
    (root / 'extra').unlink()
    (root / package.HTML).unlink()
    with pytest.raises(ValueError):
        package.verify(*args, root, result[package.PIN], confirmed=True)
    with pytest.raises(ValueError):
        package.export(*args, root, result[package.PIN], confirmed=True)


def test_authoring_has_no_source_reproduction_claim(tmp_path):
    _, sources = retain(tmp_path)
    result = package.author('another', sources, confirmed=True)
    assert not result['source_artifacts_reproduced']
    target = tmp_path / 'new-manifest.json'
    assert package.export_manifest('another', sources, target, result['manifest_bytes_sha256'],
                                   confirmed=True) == result
    with pytest.raises(ValueError):
        package.export_manifest('another', sources, sources['criteria']['path'],
                                result['manifest_bytes_sha256'], confirmed=True)
