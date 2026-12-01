"""Declared common environment and isolated assistance are frozen exactly."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_design as design
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_design_operator as operator

p = design.digest


def material():
    common = design.environment(**{name: p(name) for name in design.COMMON_FIELDS})
    cases = [pilot.case('case-a', 'invoices', p('scope-a'), p('contract-a')),
             pilot.case('case-b', 'support', p('scope-b'), p('contract-b'))]
    arms = [design.arm('native', pilot.MODES[0], None), design.arm('owg', pilot.MODES[1], p('owg'))]
    return design.design('pilot', 'SEK', design.ASSIGNMENT[0], common, cases, arms)


def test_same_declared_environment_and_distinct_configuration_digests():
    value = material()
    result = design.project(value, p(value))
    spec = result['frozen_specification']
    pilot.validate(spec, result['frozen_specification_sha256'])
    rows = result['arm_configurations']
    assert rows[0]['configuration']['common_environment'] == rows[1]['configuration']['common_environment']
    assert rows[0]['configuration_sha256'] != rows[1]['configuration_sha256']
    assert result['declared_common_environment_equal_across_arms']
    assert not result['real_client_configuration_verified']
    assert not result['real_source_access_verified']
    assert not result['causal_effect_established']


def test_optional_raw_evidence_arm_is_distinct():
    value = material()
    value['arms'].append(design.arm('raw', pilot.MODES[2], p('raw')))
    result = design.project(value, p(value))
    assert len(result['frozen_specification']['arms']) == 3
    assert len(pilot.slots(result['frozen_specification'], result['frozen_specification_sha256'])) == 6


@pytest.mark.parametrize('which', ['pin', 'mode', 'baseline_assistance', 'owg_missing', 'extra_arm_field',
                                   'missing_common', 'common_pin', 'duplicate_assistance', 'assignment', 'extra'])
def test_invalid_or_incomparable_design_refused(which):
    value = material()
    if which == 'mode': value['arms'][1]['mode'] = pilot.MODES[0]
    elif which == 'baseline_assistance': value['arms'][0]['assistance_configuration_sha256'] = p('bad')
    elif which == 'owg_missing': value['arms'][1]['assistance_configuration_sha256'] = None
    elif which == 'extra_arm_field': value['arms'][1]['model_configuration_sha256'] = p('different')
    elif which == 'missing_common': value['common_environment'].pop(design.COMMON_FIELDS[0])
    elif which == 'common_pin': value['common_environment'][design.COMMON_FIELDS[0]] = 'wrong'
    elif which == 'duplicate_assistance':
        value['arms'].append(design.arm('raw', pilot.MODES[2], p('owg')))
    elif which == 'assignment': value['assignment_method'] = 'randomized_verified'
    elif which == 'extra': value['deployment_approved'] = True
    with pytest.raises(ValueError):
        design.project(value, '0' * 64 if which == 'pin' else p(value))


def test_design_freeze_round_trip_and_tamper_refusal(tmp_path):
    value = material()
    path = tmp_path / 'edited-design.json'
    raw = json.dumps(value, indent=2).encode()
    path.write_bytes(raw)
    path.chmod(0o600)
    expected = sha256(raw).hexdigest()
    result = operator.preview(path, expected, confirmed=True)
    spec_pin = result['frozen_specification_sha256']
    target = tmp_path / 'spec.json'
    assert operator.export(path, expected, target, spec_pin, confirmed=True) == result
    assert operator.verify(path, expected, target, spec_pin, confirmed=True) == result
    with pytest.raises(ValueError):
        operator.export(path, expected, path, spec_pin, confirmed=True)
    path.write_bytes(raw + b' ')
    with pytest.raises(ValueError):
        operator.preview(path, expected, confirmed=True)


def test_template_never_defaults_configuration_or_population(tmp_path):
    value = operator.template(confirmed=True)
    assert not value['complete_declaration']
    assert value['editable_definition']['study_id'] is None
    assert all(pin is None for pin in value['editable_definition']['common_environment'].values())
    path = tmp_path / 'template.json'
    operator.export_template(path, value['definition_bytes_sha256'], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(path, value['definition_bytes_sha256'], confirmed=True)


def test_deterministic_without_mutating_sources():
    value = material()
    saved = deepcopy(value)
    result = design.project(value, p(value))
    assert result == design.project(value, p(value))
    result['arm_configurations'][0]['configuration']['common_environment'].clear()
    assert value == saved
