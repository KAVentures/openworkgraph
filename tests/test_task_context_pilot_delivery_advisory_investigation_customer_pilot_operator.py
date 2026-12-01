"""Local exact-byte customer pilot reproduction and CLI boundaries."""
from hashlib import sha256
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as operator
from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from evals import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from test_task_context_pilot_delivery_advisory_customer_pilot import material, fill, p
from test_task_context_pilot_delivery_advisory_customer_pilot_assessment import complete


def save(path, value):
    path.write_bytes(pilot.canonical(value))
    path.chmod(0o600)
    return path, p(value)


@pytest.fixture
def retained(tmp_path):
    spec, rows = material()
    fill(rows[0], 10)
    source = tmp_path / 'private-evidence.txt'
    raw = b'Explicit local evidence, not automatically verified business truth'
    source.write_bytes(raw)
    source.chmod(0o600)
    pin = sha256(raw).hexdigest()
    rows[0]['outcome']['source_sha256'] = pin
    observed = pilot.observations(spec, p(spec), rows)
    declaration = assess.template(spec, p(spec), observed, p(observed), 'collector', 'assessor')
    complete(declaration['occurrences'][0])
    declaration['occurrences'][0]['outcome']['evidence_sha256'] = pin
    index = custody.template(spec, p(spec), observed, p(observed), declaration, p(declaration))
    next(row for row in index['artifacts'] if row['evidence_bytes_sha256'] == pin)['path'] = str(source)
    args = (*save(tmp_path / 'spec.json', spec), *save(tmp_path / 'observations.json', observed),
            *save(tmp_path / 'assessment.json', declaration), *save(tmp_path / 'index.json', index))
    return args, source


def test_exact_local_round_trip(retained, tmp_path):
    args, source = retained
    result = operator.preview(*args, confirmed=True)
    assert result['measurement']['frozen_occurrence_count'] == 4
    assert result['evidence_custody']['verified_artifact_count'] == 1
    assert result['evidence_custody']['verified_byte_reference_count'] == 2
    assert result['evidence_custody']['declared_unavailable_artifact_count'] > 0
    assert not result['source_system_outcomes_independently_verified']
    assert not result['provider_contacted']
    assert str(source).encode() not in pilot.canonical(result)
    output = tmp_path / 'report.json'
    pin = result[operator.PIN]
    assert operator.export(*args, target=output, expected=pin, confirmed=True) == result
    assert operator.verify(*args, target=output, expected=pin, confirmed=True) == result


@pytest.mark.parametrize('which', ['spec', 'observations', 'assessment', 'index', 'artifact'])
def test_tampered_declared_artifact_refused(retained, which):
    args, source = retained
    path = {'spec': args[0], 'observations': args[2], 'assessment': args[4], 'index': args[6],
            'artifact': source}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_output_alias_and_missing_confirmation_refused(retained, tmp_path):
    args, source = retained
    result = operator.preview(*args, confirmed=True)
    for target in (*args[::2], source):
        with pytest.raises(ValueError):
            operator.export(*args, target=target, expected=result[operator.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args)
    with pytest.raises(ValueError):
        operator.export(*args, target=tmp_path / 'new.json', expected='0' * 64, confirmed=True)


def test_optional_evidence_and_assessment_remain_unavailable(retained):
    args, _ = retained
    result = operator.preview(*args[:4], confirmed=True)
    assert result['assessment'] is None and result['evidence_custody'] is None
    assert not result['declared_available_evidence_bytes_verified']


def test_templates_are_explicit_and_never_approve(retained, tmp_path):
    args, _ = retained
    observed = operator.preview_template('observations', *args[:2], confirmed=True)
    assert all(all(value is None for value in row['metrics'].values())
               for row in observed['template']['occurrences'])
    assessed = operator.preview_template('assessment', *args[:4], None, None, 'collector', 'assessor', confirmed=True)
    assert all(row['state'] == 'pending' for row in assessed['template']['occurrences'])
    evidence = operator.preview_template('evidence-index', *args[:6], confirmed=True)
    assert all(row['path'] is None for row in evidence['template']['artifacts'])
    path = tmp_path / 'blank-index.json'
    assert operator.export_template('evidence-index', *args[:6], target=path,
                                    expected=evidence['template_bytes_sha256'], confirmed=True) == evidence['template_bytes_sha256']
    assert not evidence['execution_authorized']
