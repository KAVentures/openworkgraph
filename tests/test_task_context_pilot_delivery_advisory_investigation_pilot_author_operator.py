"""Author editable pilot definitions without implicit absence or pricing."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_pilot_author_operator as author
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as trialop
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from evals import task_context_pilot_delivery_advisory_trial_policy as policy
from evals import task_context_pilot_delivery_advisory_trial_economics as economics
from test_task_context_pilot_delivery_advisory_trial_matrix import material, p


def save(path, value, pretty=False):
    raw = (json.dumps(value, indent=2).encode() if pretty else author.canonical(value))
    path.write_bytes(raw)
    path.chmod(0o600)
    return path, sha256(raw).hexdigest()


@pytest.fixture
def frozen(tmp_path):
    spec, rows = material()
    spec_path, spec_pin = save(tmp_path / 'spec.json', spec)
    report = matrix.project(spec, spec_pin, rows)
    report_path, _ = save(tmp_path / 'trial-report.json', report)
    return (spec_path, spec_pin), (spec_path, spec_pin, report_path, report[matrix.PIN]), spec, report


def test_attempt_template_never_imputes_absence(frozen, tmp_path):
    source, _, spec, _ = frozen
    result = author.template('attempt-index', *source, confirmed=True)
    assert not result['complete_declaration']
    value = result['editable_definition']
    assert len(value['trials']) == len(matrix.trials(spec, p(spec)))
    assert all(row['attempt'] == {'unanswered': True} for row in value['trials'])
    path, pin = save(tmp_path / 'unanswered.json', value)
    with pytest.raises(ValueError):
        author.preview('attempt-index', source, path, pin, confirmed=True)
    for row in value['trials']:
        row['attempt'] = None
    path, pin = save(tmp_path / 'explicit-absence.json', value, pretty=True)
    result = author.preview('attempt-index', source, path, pin, confirmed=True)
    assert result['complete_declaration']
    assert not result['original_transitive_sources_reproduced']
    assert result['declaration'] == value
    assert result['definition_bytes_sha256'] != result['declaration_bytes_sha256']
    target = tmp_path / 'attempts.json'
    assert author.export('attempt-index', source, path, pin, target,
                         result['declaration_bytes_sha256'], confirmed=True) == result
    assert author.verify('attempt-index', source, path, pin, target,
                         result['declaration_bytes_sha256'], confirmed=True) == result


def test_attempt_roster_cannot_relabel_or_omit_slots(frozen, tmp_path):
    source, _, _, _ = frozen
    value = author.template('attempt-index', *source, confirmed=True)['editable_definition']
    for row in value['trials']:
        row['attempt'] = None
    for change in ('omit', 'reverse', 'wrong_pin'):
        edited = deepcopy(value)
        if change == 'omit': edited['trials'].pop()
        elif change == 'reverse': edited['trials'].reverse()
        else: edited['frozen_specification_sha256'] = '0' * 64
        path, pin = save(tmp_path / (change + '.json'), edited)
        with pytest.raises(ValueError):
            author.preview('attempt-index', source, path, pin, confirmed=True)


def test_selection_has_explicit_seed_and_only_pinned_completed_trials(frozen, tmp_path):
    _, source, _, report = frozen
    result = author.template('selection', *source, confirmed=True)
    value = result['editable_definition']
    assert value['selected_trial_ids'] == []
    assert value['private_shuffle_seed'] is None
    assert result['guidance']['eligible_pinned_trial_ids'] == [
        row['trial_id'] for row in report['trials'] if row['state'] == 'complete_pinned']
    value.update(private_shuffle_seed='a' * 64, max_bytes=65536, selected_trial_ids=['v0001'])
    path, pin = save(tmp_path / 'selection.json', value)
    assert author.preview('selection', source, path, pin, confirmed=True)['declaration'] == value
    value['selected_trial_ids'] = ['v0004']
    path, pin = save(tmp_path / 'unavailable.json', value)
    with pytest.raises(ValueError):
        author.preview('selection', source, path, pin, confirmed=True)


def test_criteria_template_has_no_invented_thresholds(frozen, tmp_path):
    source, _, spec, _ = frozen
    value = author.template('criteria', *source, confirmed=True)['editable_definition']
    assert all(row['minimum_completion_bps'] is None for row in value['arm_criteria'])
    value['declared_policy_id'] = 'operator-policy'
    path, pin = save(tmp_path / 'incomplete.json', value)
    with pytest.raises(ValueError):
        author.preview('criteria', source, path, pin, confirmed=True)
    value['arm_criteria'] = [
        policy.criteria(row['arm_id'], minimum_completion_bps=5000, minimum_timely_completion_bps=2500,
                        maximum_elapsed_ms=1500, minimum_usage_coverage_bps=5000,
                        minimum_favorable_bps=dict.fromkeys(review.DIMENSIONS, 8000),
                        maximum_original_adverse_bps=dict.fromkeys(review.DIMENSIONS, 0))
        for row in spec['arms']]
    path, pin = save(tmp_path / 'criteria.json', value)
    assert author.preview('criteria', source, path, pin, confirmed=True)['declaration'] == value


def test_tariff_roster_derives_digest_from_exact_declared_rates(frozen, tmp_path):
    source, _, spec, _ = frozen
    value = author.template('tariff-roster', *source, confirmed=True)['editable_definition']
    assert all(row['tariff']['input_microunits_per_million_tokens'] is None for row in value['arm_tariffs'])
    value['declared_scenario_id'] = 'flat'
    for row in value['arm_tariffs']:
        row['tariff'].update(currency='USD', declared_rate_date='2027-01-08',
                             input_microunits_per_million_tokens=1000000,
                             output_microunits_per_million_tokens=4000000)
    path, pin = save(tmp_path / 'tariffs.json', value, pretty=True)
    result = author.preview('tariff-roster', source, path, pin, confirmed=True)
    declaration = result['declaration']
    economics.validate(spec, source[1], declaration, result['declaration_bytes_sha256'])
    for row in declaration['arm_tariffs']:
        assert row['tariff_bytes_sha256'] == p(row['tariff'])
    assert all('tariff_bytes_sha256' not in row for row in value['arm_tariffs'])
    value['arm_tariffs'][0]['tariff']['currency'] = 'EUR'
    path, pin = save(tmp_path / 'mixed.json', value)
    with pytest.raises(ValueError):
        author.preview('tariff-roster', source, path, pin, confirmed=True)


def test_source_index_template_rejects_unfilled_case_and_arm(tmp_path):
    value = author.template('source-index', confirmed=True)['editable_definition']
    path, pin = save(tmp_path / 'incomplete.json', value)
    with pytest.raises(ValueError):
        author.preview('source-index', (), path, pin, confirmed=True)
    value.update(declared_study_id='study', replicates=2)
    value['cases'] = [trialop.case_source('case-a', tmp_path / 'scope.json', p('scope'),
                                         tmp_path / 'exchange', p('exchange'))]
    value['arms'] = [matrix.arm('arm-a', 'https://api.example.com/v1/chat/completions', 'mock', 4096)]
    path, pin = save(tmp_path / 'source-definition.json', value)
    result = author.preview('source-index', (), path, pin, confirmed=True)
    assert result['declaration'] == value
    assert not result['execution_authorized']
    with pytest.raises(ValueError):
        author.export('source-index', (), path, pin, tmp_path / 'exchange',
                      result['declaration_bytes_sha256'], confirmed=True)


def test_edited_definition_pin_and_source_role_are_explicit(frozen, tmp_path):
    source, report_source, _, _ = frozen
    result = author.template('criteria', *source, confirmed=True)
    value = result['editable_definition']
    path = tmp_path / 'template.json'
    assert author.export_template('criteria', source, path, result['definition_bytes_sha256'],
                                  confirmed=True) == result['definition_bytes_sha256']
    with pytest.raises(ValueError):
        author.preview('criteria', source, path, '0' * 64, confirmed=True)
    with pytest.raises(ValueError):
        author.template('criteria', *report_source, confirmed=True)
    with pytest.raises(ValueError):
        author.template('criteria', confirmed=True)
    with pytest.raises(ValueError):
        author.template('source-index', *source, confirmed=True)
    with pytest.raises(ValueError):
        author.template('criteria', *source)


def test_template_cannot_overwrite_original_source(frozen):
    source, _, _, _ = frozen
    result = author.template('attempt-index', *source, confirmed=True)
    with pytest.raises(ValueError):
        author.export_template('attempt-index', source, source[0], result['definition_bytes_sha256'], confirmed=True)
