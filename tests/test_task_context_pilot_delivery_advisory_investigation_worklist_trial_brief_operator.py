"""Integrated private pilot review brief and independent human disposition."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_policy_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_trial_brief as brief
from evals import task_context_pilot_delivery_advisory_trial_economics as economics
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_policy_operator import criteria_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_resolution_operator import original
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator import roster
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator import preparation, selection_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def brief_source(criteria_source, tmp_path):
    args, roster, artifact, calls = criteria_source
    source = args[0]
    _, spec = shared._canonical_file(source[2], source[3], matrix.MAX_SPEC_BYTES)
    prices = []
    for arm in spec['arms']:
        tariff = metrics.tariff(arm['endpoint'], arm['model'], 'USD', '2027-01-08', 3000000, 12000000)
        prices.append(economics.arm_tariff(arm['arm_id'], tariff, economics.digest(tariff)))
    tariffs = economics.specification(spec, source[3], 'flat-rates', prices)
    path, pin = save(tmp_path / 'tariff-roster.json', tariffs)
    return (*args[:-2], path, pin, *args[-2:]), roster, artifact, calls


def test_private_brief_and_disposition_round_trip(brief_source, tmp_path, monkeypatch):
    args, roster, artifact, calls = brief_source
    reproductions = []
    original_values = retained._values

    def counted(*params, **kwargs):
        reproductions.append(params)
        return original_values(*params, **kwargs)

    monkeypatch.setattr(retained, '_values', counted)
    result = operator.preview(*args, confirmed=True)
    assert len(reproductions) == 1
    assert result['frozen_trial_count'] == 4 and result['frozen_task_occurrence_count'] == 4
    assert all(row['cost_scenario']['computed_scenario_trial_count'] == 1 for row in result['arms'])
    assert not result['deployment_approved']
    path = tmp_path / 'brief.json'
    pin = result[brief.PIN]
    assert operator.export(*args, path, pin, confirmed=True) == result
    assert operator.verify(*args, path, pin, confirmed=True) == result
    template = operator.preview_template(*args, path, pin, 'owner', confirmed=True)
    pending = tmp_path / 'pending-disposition.json'
    assert operator.export_template(*args, path, pin, 'owner', pending,
                                    template['declaration_bytes_sha256'], confirmed=True) == template['declaration_bytes_sha256']
    declared = template['declaration']
    declared['arms'][0].update(state='refer_for_separate_governance_review', declared_date='2027-01-08',
                               private_reason='Separate governance review needed')
    declared_path, declared_pin = save(tmp_path / 'human-disposition.json', declared)
    decision_args = (*args, path, pin, declared_path, declared_pin)
    decision = operator.preview_disposition(*decision_args, confirmed=True)
    assert decision['arms'][0]['governance_referral_with_outstanding_criteria']
    assert not decision['deployment_approved'] and not decision['decision_authority_verified']
    target = tmp_path / 'disposition-report.json'
    assert operator.export_disposition(*decision_args, target, decision[brief.DECISION_PIN], confirmed=True) == decision
    assert operator.verify_disposition(*decision_args, target, decision[brief.DECISION_PIN], confirmed=True) == decision
    assert str(artifact).encode() not in path.read_bytes()
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['tariff', 'criteria', 'agreement', 'reviewer', 'artifact', 'trial_report'])
def test_exact_sources_required(brief_source, which):
    args, roster, artifact, calls = brief_source
    target = {'tariff': args[-4], 'criteria': args[-6], 'agreement': args[-8],
              'reviewer': Path(roster['declarations'][0]['path']),
              'artifact': artifact, 'trial_report': args[0][6]}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_confirmation_refused(brief_source, tmp_path):
    args, roster, artifact, calls = brief_source
    result = operator.preview(*args, confirmed=True)
    for path in (args[-4], args[-6], args[-8], args[0][2], args[0][6], artifact):
        with pytest.raises(ValueError):
            operator.export(*args, path, result[brief.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args)
    assert len(calls) == 3


def test_dispatcher_help_for_all_operations():
    parser = operator._parser()
    for name in ('preview', 'export', 'verify', 'preview-template', 'export-template',
                 'preview-disposition', 'export-disposition', 'verify-disposition'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
