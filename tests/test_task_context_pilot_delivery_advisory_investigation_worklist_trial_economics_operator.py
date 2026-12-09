"""Frozen cost scenarios use exact independently reproduced retained trials."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_economics_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_trial_economics as economics
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def cost_source(observed_trial, tmp_path):
    args, roster, artifact, calls, _ = observed_trial
    _, spec = shared._canonical_file(args[2], args[3], matrix.MAX_SPEC_BYTES)
    report = retained.preview(*args, confirmed=True)
    target = tmp_path / 'matrix-report.json'
    retained.export(*args, target, report[matrix.PIN], confirmed=True)
    prices = []
    for arm in spec['arms']:
        value = metrics.tariff(arm['endpoint'], arm['model'], 'USD', '2027-01-08', 3000000, 12000000)
        prices.append(economics.arm_tariff(arm['arm_id'], value, economics.digest(value)))
    tariffs = economics.specification(spec, args[3], 'flat-rates', prices)
    path, pin = save(tmp_path / 'tariffs.json', tariffs)
    return (*args, target, report[matrix.PIN], path, pin), roster, artifact, calls


def test_private_economics_round_trip(cost_source, tmp_path):
    args, roster, artifact, calls = cost_source
    result = operator.preview(*args, confirmed=True)
    assert result['overall']['computed_scenario_trial_count'] == 1
    assert result['overall']['unmeasured_trial_count'] == 3
    assert result['overall']['observed_occurrence_cost_statistics']['sum'] == {'numerator': 27, 'denominator': 50000}
    assert result['overall']['all_frozen_trial_scenario_cost'] is None
    assert not result['actual_billed_cost_verified'] and not result['roi_established']
    target = tmp_path / 'economics.json'
    assert operator.export(*args, target, result[economics.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[economics.PIN], confirmed=True) == result
    assert str(artifact).encode() not in target.read_bytes()
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['tariff', 'matrix', 'artifact', 'attempt_index', 'response'])
def test_tampering_refused(cost_source, which):
    args, roster, artifact, calls = cost_source
    path = {'tariff': args[-2], 'matrix': args[-4], 'artifact': artifact, 'attempt_index': args[4],
            'response': Path(roster['trials'][0]['attempt']['result_root']) / 'response.json'}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_wrong_pin_refused(cost_source, tmp_path):
    args, roster, artifact, calls = cost_source
    result = operator.preview(*args, confirmed=True)
    for path in (args[0], args[2], args[4], args[6], args[8], artifact,
                 Path(roster['trials'][0]['attempt']['result_root'])):
        with pytest.raises(ValueError):
            operator.export(*args, path, result[economics.PIN], confirmed=True)
    target = tmp_path / 'wrong-economics.json'
    with pytest.raises(ValueError):
        operator.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()
    assert len(calls) == 3
