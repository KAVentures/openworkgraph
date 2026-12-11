"""Byte custody retains all declared evidence references and explicit absence."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from evals import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from test_task_context_pilot_delivery_advisory_customer_pilot import material, fill, p
from test_task_context_pilot_delivery_advisory_customer_pilot_assessment import complete


def inputs():
    spec, rows = material()
    fill(rows[0], 10)
    observed = pilot.observations(spec, p(spec), rows)
    declared = assess.template(spec, p(spec), observed, p(observed), 'collector', 'assessor')
    complete(declared['occurrences'][0])
    return spec, p(spec), observed, p(observed), declared, p(declared)


def prepared():
    args = inputs()
    value = custody.template(*args)
    return args, value


def test_references_and_explicit_missing_inventory():
    args, value = prepared()
    refs = custody.references(*args)
    assert len(refs) == len(pilot.METRICS) + len(pilot.COSTS) + 3 + 3
    assert len(value['artifacts']) < len(refs)
    result = custody.project(*args[:4], value, p(value), {}, *args[4:])
    assert result['verified_artifact_count'] == 0
    assert result['declared_reference_count'] == len(refs)
    assert result['reused_reference_count'] > 0
    assert result['occurrences'][0]['has_declared_evidence']
    assert not result['occurrences'][1]['has_declared_evidence']
    assert not result['source_system_truth_verified']
    assert not result['independent_source_count_established']


def test_shared_artifact_is_one_byte_identity_not_multiple_independent_sources(tmp_path):
    args, value = prepared()
    row = next(row for row in value['artifacts'] if row['evidence_bytes_sha256'] == p('outcome'))
    row['path'] = str(tmp_path / 'outcome')
    result = custody.project(*args[:4], value, p(value), {p('outcome'): 123}, *args[4:])
    assert result['verified_artifact_count'] == 1
    assert result['verified_byte_reference_count'] == 2
    assert result['verified_artifact_byte_count'] == 123
    assert str(tmp_path).encode() not in custody.canonical(result)


@pytest.mark.parametrize('which', ['order', 'missing', 'extra', 'wrong_pin', 'relative', 'duplicate_path',
                                   'missing_size', 'extra_size', 'oversize'])
def test_exact_inventory_validation(tmp_path, which):
    args, value = prepared()
    sizes = {}
    rows = value['artifacts']
    if which == 'order': rows.reverse()
    elif which == 'missing': rows.pop()
    elif which == 'extra': rows.append(custody.artifact(p('extra')))
    elif which == 'relative': rows[0]['path'] = 'relative'
    elif which == 'duplicate_path':
        rows[0]['path'] = rows[1]['path'] = str(tmp_path / 'same')
    elif which == 'missing_size':
        rows[0]['path'] = str(tmp_path / 'source')
    elif which == 'extra_size': sizes[p('extra')] = 123
    elif which == 'oversize':
        rows[0]['path'] = str(tmp_path / 'source')
        sizes[rows[0]['evidence_bytes_sha256']] = custody.MAX_ARTIFACT_BYTES + 1
    with pytest.raises(ValueError):
        custody.project(*args[:4], value, '0' * 64 if which == 'wrong_pin' else p(value), sizes, *args[4:])


def test_empty_population_is_not_verified_evidence():
    spec, rows = material()
    observed = pilot.observations(spec, p(spec), rows)
    args = (spec, p(spec), observed, p(observed))
    index = custody.template(*args)
    result = custody.project(*args, index, p(index), {})
    assert result['distinct_declared_artifact_count'] == 0
    assert not any(row['all_declared_reference_bytes_available'] for row in result['occurrences'])


def test_deterministic_without_mutating_sources():
    args, value = prepared()
    saved = deepcopy((args, value))
    result = custody.project(*args[:4], value, p(value), {}, *args[4:])
    assert result == custody.project(*args[:4], value, p(value), {}, *args[4:])
    assert (args, value) == saved
