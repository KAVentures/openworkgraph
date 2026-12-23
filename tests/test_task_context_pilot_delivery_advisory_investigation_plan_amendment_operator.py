"""Exact retained plan amendments verify original source and both plan versions."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_release_plan_operator import followup_source, followup_plan
from test_task_context_pilot_delivery_advisory_investigation_release_decision_operator import retained_release_return, decision_source
from test_task_context_pilot_delivery_advisory_investigation_release_handoff_operator import review_source, retained_review, returned_review
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator import chain_sources
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator import context_source, retained_context
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_inspect import retained_release_history
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_operator import release_sources
from test_task_context_pilot_delivery_advisory_investigation_cohort_revision_operator import releases
from test_task_context_pilot_delivery_advisory_investigation_cohort_operator import frozen, indexed_cohort, retained_cohort
from test_task_context_pilot_delivery_advisory_investigation_outcome_operator import retained_histories, retained_protocol
from test_task_context_pilot_delivery_advisory_investigation_history_operator import retained_history
from test_task_context_pilot_delivery_advisory_investigation_operator import (
    investigation, investigation_evidence, investigation_acceptance, human_source, save, retain,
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
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task


@pytest.fixture
def amendment_plans(followup_plan, tmp_path):
    args, report_path, report_pin, report = followup_plan
    human = args[:3]
    previous = operator.retained_plan(args[3], args[4], report_path, report_pin)
    value = json.loads(args[3].read_bytes())
    value['tasks'][0]['title'] = 'Changed investigation title'
    value['tasks'].append(task(number=1, name='additional', depends_on=['followup']))
    spec, spec_pin = save(tmp_path / 'amended-spec.json', value)
    current_path, current_pin, _ = retain('plan', (*human, spec, spec_pin),
                                           tmp_path / 'amended-plan.json')
    current = operator.retained_plan(spec, spec_pin, current_path, current_pin)
    return human, previous, current


@pytest.fixture
def amendment_source(amendment_plans, tmp_path):
    args = (*amendment_plans, 'reviewer', '2027-01-06', 'allow_explicit_task_amendments')
    preview = operator.preview_template(*args, confirmed=True)
    path = tmp_path / 'amendment-template.json'
    pin = preview['declaration_bytes_sha256']
    assert operator.export_template(*args, path, pin, confirmed=True) == pin
    assert operator.verify_template(*args, path, pin, confirmed=True) == pin
    value = json.loads(path.read_bytes())
    value['private_overall_reason'] = 'Explicit local investigation amendment'
    for row in value['task_changes']:
        if row['contract_change'] != 'unchanged_contract':
            row['private_reason'] = 'Explicit task amendment reason'
    declaration, declaration_pin = save(tmp_path / 'amendment-declaration.json', value)
    return (*amendment_plans, declaration, declaration_pin)


def test_amendment_round_trip(amendment_source, tmp_path):
    result = operator.preview(*amendment_source, confirmed=True)
    assert result['previous_task_count'] == 1
    assert result['current_task_count'] == 2
    assert result['task_change_counts']['changed_contract'] == 1
    assert result['task_change_counts']['new_task'] == 1
    assert not result['previous_evidence_carried_forward']
    assert not result['execution_authorized']
    target = tmp_path / 'amendment.json'
    assert operator.export(*amendment_source, target, result[amendment.PIN], confirmed=True) == result
    assert operator.verify(*amendment_source, target, result[amendment.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()


@pytest.mark.parametrize('which', ['human', 'previous_spec', 'previous_report',
                                  'current_spec', 'current_report', 'declaration'])
def test_tampered_original_sources_refused(amendment_source, which):
    human, previous, current, declaration, _ = amendment_source
    paths = {'human': human[1], 'previous_spec': previous[0], 'previous_report': previous[2],
             'current_spec': current[0], 'current_report': current[2], 'declaration': declaration}
    target = paths[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*amendment_source, confirmed=True)


def test_amendment_cannot_overwrite_original_source(amendment_source):
    result = operator.preview(*amendment_source, confirmed=True)
    human, previous, current, declaration, _ = amendment_source
    for target in (human[1], previous[0], previous[2], current[0], current[2], declaration):
        with pytest.raises(ValueError):
            operator.export(*amendment_source, target, result[amendment.PIN], confirmed=True)


def test_cli_parsers_for_both_original_review_types():
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for action in ('preview-template', 'export-template', 'verify-template', 'preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([source + '-' + action, '--help'])
            assert exc.value.code == 0
