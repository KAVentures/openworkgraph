"""Local customer acceptance reproduction preserves exact source custody."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_acceptance_operator as operator
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import retained, save
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_outcome_bridge_operator import retain


def criteria_for(sources, tmp_path):
    spec = operator.local._material(*sources[:2])[0]
    value = acceptance.specification(spec, sources[1], 'pilot', [
        acceptance.arm_thresholds(arm['arm_id'], {name: 10000 if name in acceptance.MINIMUMS else 0
                                                 for name in acceptance.METRICS}) for arm in spec['arms']])
    return save(tmp_path / 'criteria.json', value)


def test_local_acceptance_round_trip(retained, tmp_path):
    sources, evidence = retained
    criteria = criteria_for(sources, tmp_path)
    args = (sources, *criteria)
    result = operator.preview(*args, confirmed=True)
    assert result['customer_declarations_reproduced']
    assert result['declared_available_evidence_bytes_verified']
    assert not result['matched_cohort_snapshot_checked']
    assert not result['deployment_approved']
    path = tmp_path / 'acceptance.json'
    assert operator.export(*args, target=path, expected=result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, target=path, expected=result[operator.PIN], confirmed=True) == result
    with pytest.raises(ValueError):
        operator.export(*args, target=evidence, expected=result[operator.PIN], confirmed=True)
    evidence.write_bytes(evidence.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_optional_pinned_matched_cohort_is_not_fresh_source_verification(tmp_path):
    args = retain(tmp_path)
    sources = (*args[:4], None, None, None, None)
    criteria = criteria_for(sources, tmp_path)
    result = operator.preview(sources, *criteria, args[4:], confirmed=True)
    assert result['matched_cohort_snapshot_checked']
    assert not result['matched_cohort_original_sources_reproduced']
    assert not result['source_system_outcomes_independently_verified']
    arm = result['acceptance']['arms'][0]
    gate = next(row for row in arm['criteria'] if row['criterion'] == 'matched_outcome_criterion_met')
    assert gate['observed_yes_count'] == 1
    assert gate['unresolved_count'] == 1
    with pytest.raises(ValueError):
        operator.preview(sources, *criteria, args[4:-1], confirmed=True)


def test_incomplete_criteria_template_cannot_be_used_as_declaration(retained, tmp_path):
    sources, _ = retained
    result = operator.template(*sources[:2], 'pilot', confirmed=True)
    assert not result['complete_declaration']
    path = tmp_path / 'template.json'
    operator.export_template(*sources[:2], 'pilot', path, result['definition_bytes_sha256'], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(sources, path, result['definition_bytes_sha256'], confirmed=True)
