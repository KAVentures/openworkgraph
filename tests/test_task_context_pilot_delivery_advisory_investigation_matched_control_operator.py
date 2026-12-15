"""Verified matched-control reporting over retained and missing outcome sources."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_matched_control as control
from evals import task_context_pilot_delivery_advisory_investigation_matched_control_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_cohort_operator import (
    frozen, indexed_cohort, retained_cohort,
)
from test_task_context_pilot_delivery_advisory_investigation_outcome_operator import (
    retained_histories, retained_protocol,
)
from test_task_context_pilot_delivery_advisory_investigation_history_operator import retained_history
from test_task_context_pilot_delivery_advisory_investigation_operator import (
    investigation, investigation_evidence, investigation_acceptance, human_source, save,
)
from test_task_context_pilot_delivery_advisory_mixed_human import declaration
from test_task_context_pilot_delivery_advisory_mixed_review import retained_packet, retained_return
from test_task_context_pilot_delivery_advisory_mixed_context import planned_mixed
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def retained_control(retained_cohort, tmp_path):
    args, target, pin = retained_cohort
    spec, spec_pin = args[1:3]
    pairs = [control.match('p1', 'c1', 'i1')]
    params = (spec, spec_pin, 'control', 'intervention', pairs, 0, True)
    preview = operator.preview_protocol(*params, confirmed=True)
    protocol = tmp_path / 'matched-control-protocol.json'
    expected = preview['protocol_bytes_sha256']
    operator.export_protocol(*params, protocol, expected, confirmed=True)
    return args, target, pin, protocol, expected


def test_exact_control_round_trip_with_unresolved_pair(retained_control, tmp_path):
    result = operator.preview(*retained_control, confirmed=True)
    assert result['frozen_pair_count'] == 1
    assert result['comparable_pair_count'] == 0
    assert result['pairs'][0]['control']['pair_comparable']
    assert result['pairs'][0]['intervention']['disposition'] == 'report_not_retained'
    assert result['unresolved_pair_success_sensitivity_bounds']['upper_if_every_unresolved_pair_met_criterion'] == {
        'numerator': 1, 'denominator': 1}
    assert not result['execution_authorized']
    assert not result['causal_effect_established']
    target = tmp_path / 'matched-control.json'
    assert operator.export(*retained_control, target, result[control.PIN], confirmed=True) == result
    assert operator.verify(*retained_control, target, result[control.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()


@pytest.mark.parametrize('which', ['cohort', 'protocol'])
def test_tampered_retained_report_or_protocol_refused(retained_control, which):
    path = retained_control[1 if which == 'cohort' else 3]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*retained_control, confirmed=True)


def test_wrong_protocol_pin_and_protected_destinations(retained_control, tmp_path):
    result = operator.preview(*retained_control, confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*retained_control[:-1], '0' * 64, confirmed=True)
    for target in (retained_control[1], retained_control[3], retained_control[0][1],
                   retained_control[0][3]):
        with pytest.raises(ValueError):
            operator.export(*retained_control, target, result[control.PIN], confirmed=True)


def test_explicit_confirmation_and_cli(retained_control):
    with pytest.raises(ValueError):
        operator.preview(*retained_control)
    parser = operator._parser()
    for name in ('preview-protocol', 'export-protocol', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
