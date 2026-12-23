"""Release-origin investigations retain independently reproduced original source custody."""
import json

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_release_plan_operator as cli
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_release_decision_operator as retained
from test_task_context_pilot_delivery_advisory_investigation_release_decision_operator import (
    retained_release_return, decision_source,
)
from test_task_context_pilot_delivery_advisory_investigation_release_handoff_operator import (
    review_source, retained_review, returned_review,
)
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator import chain_sources
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator import (
    context_source, retained_context,
)
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_inspect import retained_release_history
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_operator import release_sources
from test_task_context_pilot_delivery_advisory_investigation_cohort_revision_operator import releases
from test_task_context_pilot_delivery_advisory_investigation_cohort_operator import (
    frozen, indexed_cohort, retained_cohort,
)
from test_task_context_pilot_delivery_advisory_investigation_outcome_operator import (
    retained_histories, retained_protocol,
)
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
def followup_source(decision_source, tmp_path):
    result = retained.preview(*decision_source, confirmed=True)
    target = tmp_path / 'followup-decision.json'
    retained.export(*decision_source, target, result[decision.PIN], confirmed=True)
    return operator.release_review_source(*decision_source), target, result[decision.PIN]


@pytest.fixture
def followup_plan(followup_source, tmp_path):
    template = operator.preview_template('plan', followup_source, confirmed=True)
    value = template['declaration']
    value['tasks'] = [task(number=1)]
    spec, pin = save(tmp_path / 'followup-spec.json', value)
    args = (*followup_source, spec, pin)
    path, expected, result = retain('plan', args, tmp_path / 'followup-plan.json')
    return args, path, expected, result


def test_exact_release_followup_plan_round_trip(followup_plan):
    args, path, pin, result = followup_plan
    assert result['release_review_origin']['release_decision_sha256'] == args[2]
    assert result['proposal_coverage'][0]['planning_state'] == 'investigation_planned'
    assert result['tasks'][0]['original_proposals'][0]['references'] == ['r001', 'r002']
    assert not result['execution_authorized']
    assert operator.verify('plan', args, path, pin, confirmed=True) == result


def test_shared_evidence_acceptance_round_trip(followup_plan, tmp_path):
    args, path, pin, plan = followup_plan
    base = (args, path, pin)
    template = operator.preview_template('evidence', base, confirmed=True)
    value = template['declaration']
    row = value['tasks'][0]
    row['state'] = 'evidence_retained_declared'
    raw = planning.canonical(intake.metric_artifact(plan['tasks'][0], 'metric', [
        {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': 0}]))
    artifact = tmp_path / 'followup-metric.json'
    collector.save(artifact, raw)
    row['artifacts'][0].update(state='retained', bytes_sha256=collector.sha(raw), byte_count=len(raw))
    dec, dpin = save(tmp_path / 'followup-evidence-declaration.json', value)
    index, ipin = save(tmp_path / 'followup-artifact-index.json',
                       operator.artifact_index(pin, dpin, [operator.artifact_entry('followup', 'metric', artifact)]))
    ev_args = (*base, dec, dpin, index, ipin)
    ev, epin, evidence = retain('evidence', ev_args, tmp_path / 'followup-evidence.json')
    assert evidence['all_tasks_have_declared_criteria_met']
    base = (ev_args, ev, epin)
    template = operator.preview_template('acceptance', base, confirmed=True)
    value = template['declaration']
    value['tasks'][0].update(state='accept_declared_evidence', review_date='2027-01-06',
                             note='Review exact original metric bytes')
    declaration, dpin = save(tmp_path / 'followup-acceptance-declaration.json', value)
    _, _, result = retain('acceptance', (*base, declaration, dpin), tmp_path / 'followup-acceptance.json')
    assert result['all_tasks_have_local_acceptance_declared']
    assert not result['execution_authorized']


@pytest.mark.parametrize('which', ['decision', 'declaration', 'return', 'spec'])
def test_tampered_followup_sources_refused(followup_plan, which):
    args, path, pin, result = followup_plan
    params = args[0]['decision_args']
    paths = {'decision': args[1], 'declaration': params[3], 'return': params[1], 'spec': args[3]}
    target = paths[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview('plan', args, confirmed=True)


def test_followup_output_cannot_alias_original_return_or_declaration(followup_plan):
    args, path, pin, result = followup_plan
    params = args[0]['decision_args']
    returned = params[0]
    for target in (args[1], params[1], params[3], returned[3], returned[-2], args[3]):
        with pytest.raises(ValueError):
            operator.export('plan', args, target, pin, confirmed=True)


def test_release_followup_parser_has_no_original_source_flag_collisions():
    parser = cli._parser()
    for stage in operator.STAGES:
        for action in ('preview-template', 'export-template', 'preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([stage + '-' + action, '--help'])
            assert exc.value.code == 0


def test_tagged_source_requires_exact_shape():
    with pytest.raises(ValueError):
        operator.release_review_source('incomplete')
    with pytest.raises(ValueError):
        operator._release_args({'source_kind': 'other', 'decision_args': (1, 2, 3, 4, 5)})
