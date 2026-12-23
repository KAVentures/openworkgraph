"""Local strict coverage operator verifies declared available bytes."""
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_evidence_operator as operator
from evals import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from evals import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_cost_ledger_operator as costop
from test_task_context_pilot_delivery_advisory_customer_pilot_joint_economics import inputs, p
from test_task_context_pilot_delivery_advisory_customer_pilot_assessment import complete
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path):
    spec, observations, _, cost = inputs()
    artifact = tmp_path / 'evidence.txt'
    raw = b'Declared evidence content'
    artifact.write_bytes(raw)
    artifact.chmod(0o600)
    pin = sha256(raw).hexdigest()
    observations['occurrences'][0]['safety']['source_sha256'] = pin
    assessed = assess.template(spec, p(spec), observations, p(observations), 'collector', 'assessor')
    for row in assessed['occurrences']:
        complete(row)
    cost['coverage'][0]['components'][0]['source_bytes_sha256'] = pin
    index = custody.template(spec, p(spec), observations, p(observations), assessed, p(assessed))
    cost_index = {'format': costop.INDEX, 'frozen_specification_sha256': p(spec),
                  'ledger_bytes_sha256': p(cost),
                  'artifacts': [custody.artifact(item) for item in ledger.source_pins(spec, p(spec), cost, p(cost))]}
    for value in (index, cost_index):
        next(row for row in value['artifacts'] if row['evidence_bytes_sha256'] == pin)['path'] = str(artifact)
    args = tuple(item for name, value in zip(('spec', 'observations', 'assessment', 'ledger', 'index', 'cost-index'),
                                             (spec, observations, assessed, cost, index, cost_index))
                 for item in save(tmp_path / (name + '.json'), value))
    return args, artifact


def test_two_indexes_same_evidence_file_keeps_coverage_roles_separate(tmp_path):
    args, artifact = retain(tmp_path)
    result = operator.preview(*args, confirmed=True)
    assert result['observation_assessment_available_bytes_verified']
    assert result['ledger_available_bytes_verified']
    assert result['coverage']['available_ledger_distinct_source_count'] == 1
    assert not result['coverage']['all_declared_ledger_source_bytes_available_and_allocations_reconciled']
    assert not result['source_system_truth_verified']
    target = tmp_path / 'report.json'
    assert operator.export(*args, target=target, expected=result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, target=target, expected=result[operator.PIN], confirmed=True) == result
    with pytest.raises(ValueError):
        operator.export(*args, target=artifact, expected=result[operator.PIN], confirmed=True)
    artifact.write_bytes(artifact.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
