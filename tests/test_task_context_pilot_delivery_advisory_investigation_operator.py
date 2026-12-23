"""Round trip of private investigations over original retained mixed human review."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_mixed_human as human_operator
from evals import task_context_pilot_delivery_advisory_mixed_human_projection as human
from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_operator as operator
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


def save(path, value):
    raw = planning.canonical(value)
    collector.save(path, raw)
    return path, collector.sha(raw)


def retain(stage, args, path):
    result = operator.preview(stage, args, confirmed=True)
    pin = result[operator._pin_field(stage)]
    assert operator.export(stage, args, path, pin, confirmed=True) == result
    assert operator.verify(stage, args, path, pin, confirmed=True) == result
    return path, pin, result


@pytest.fixture
def human_source(declaration, tmp_path):
    params, _ = declaration
    original = human_operator.preview(*params, confirmed=True)
    path = tmp_path / 'human-review.json'
    human_operator.export(*params, path, original[human.PIN], confirmed=True)
    return params, path, original[human.PIN]


@pytest.fixture
def investigation(human_source, tmp_path):
    template = operator.preview_template('plan', human_source, confirmed=True)
    path = tmp_path / 'investigation-template.json'
    operator.export_template('plan', human_source, path, template['declaration_bytes_sha256'],
                             confirmed=True)
    value = json.loads(path.read_bytes())
    value['tasks'] = [planning.task(
        'inspect', [1], mode='local_read_only_review', title='Inspect original evidence',
        objective='Check exact retained categorical evidence coverage',
        owner_label='owner', independent_reviewer_label='reviewer', due_date='2027-01-05',
        required_artifacts=[planning.artifact('metric', 'metric_observation', 'Declared observed missingness'),
                            planning.artifact('note', 'review_note', 'Retained local inspection note')],
        criteria=[planning.criterion('c1', 'missing_count', 'count', 'equal', 0, 'metric')],
        stop_conditions=['Stop on missing original custody'])]
    spec, pin = save(tmp_path / 'investigation-spec.json', value)
    args = (*human_source, spec, pin)
    target, digest, result = retain('plan', args, tmp_path / 'investigation-plan.json')
    return args, target, digest, result


@pytest.fixture
def investigation_evidence(investigation, tmp_path):
    plan_args, plan_path, plan_pin, plan_report = investigation
    base = (plan_args, plan_path, plan_pin)
    template = operator.preview_template('evidence', base, confirmed=True)
    pending = tmp_path / 'evidence-template.json'
    operator.export_template('evidence', base, pending, template['declaration_bytes_sha256'],
                             confirmed=True)
    value = json.loads(pending.read_bytes())
    row = value['tasks'][0]
    row['state'] = 'evidence_retained_declared'
    task = plan_report['tasks'][0]
    metric = intake.metric_artifact(task, 'metric', [
        {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': 0}])
    raw = [planning.canonical(metric), b'Private local inspection note, not executable.']
    entries = []
    for slot, content in zip(row['artifacts'], raw):
        path = tmp_path / (slot['artifact_id'] + '.artifact')
        collector.save(path, content)
        slot.update(state='retained', bytes_sha256=collector.sha(content), byte_count=len(content))
        entries.append(operator.artifact_entry('inspect', slot['artifact_id'], path))
    declaration_path, declaration_pin = save(tmp_path / 'investigation-evidence-declaration.json', value)
    index, index_pin = save(tmp_path / 'investigation-artifact-index.json',
                            operator.artifact_index(plan_pin, declaration_pin, entries))
    args = (*base, declaration_path, declaration_pin, index, index_pin)
    path, pin, result = retain('evidence', args, tmp_path / 'investigation-evidence.json')
    return args, path, pin, result


@pytest.fixture
def investigation_acceptance(investigation_evidence, tmp_path):
    args, path, pin, result = investigation_evidence
    base = (args, path, pin)
    template = operator.preview_template('acceptance', base, confirmed=True)
    pending = tmp_path / 'acceptance-template.json'
    operator.export_template('acceptance', base, pending, template['declaration_bytes_sha256'],
                             confirmed=True)
    value = json.loads(pending.read_bytes())
    value['tasks'][0].update(state='accept_declared_evidence', review_date='2027-01-05',
                             note='Review exact original declared evidence.')
    decision, decision_pin = save(tmp_path / 'acceptance-declaration.json', value)
    return (*base, decision, decision_pin)


def test_plan_round_trip_preserves_original_investigate_proposal(investigation, tmp_path):
    args, target, pin, result = investigation
    assert result['original_proposal_count'] == 1
    assert result['proposal_coverage'][0]['planning_state'] == 'investigation_planned'
    assert result['task_count'] == 1
    assert not result['execution_authorized']
    assert target.read_bytes() == planning.canonical(result)
    assert str(tmp_path).encode() not in target.read_bytes()


def test_evidence_round_trip_has_exact_bytes_but_no_truth_claim(investigation_evidence, tmp_path):
    args, target, pin, result = investigation_evidence
    assert result['retained_artifact_count'] == 2
    assert result['criterion_counts']['threshold_met'] == 1
    assert result['all_tasks_have_declared_criteria_met']
    assert not result['actual_task_execution_verified']
    assert not result['measurement_truth_verified']
    assert not result['artifact_authenticity_verified']
    assert b'Private local inspection note, not executable.' not in target.read_bytes()
    assert str(tmp_path).encode() not in target.read_bytes()


def test_acceptance_round_trip_does_not_authorize_deployment(investigation_acceptance, tmp_path):
    _, _, result = retain('acceptance', investigation_acceptance, tmp_path / 'accepted.json')
    assert result['all_tasks_have_local_acceptance_declared']
    assert not result['reviewer_identity_verified']
    assert not result['reviewer_independence_verified']
    assert not result['production_deployment_approved']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0


@pytest.mark.parametrize('which', ['human_report', 'plan_spec', 'plan_report',
                                  'evidence_declaration', 'artifact_index', 'metric', 'note'])
def test_tampered_upstream_artifacts_refuse_acceptance(investigation_acceptance, which):
    args = investigation_acceptance
    ev = args[0]
    paths = {'human_report': ev[0][1], 'plan_spec': ev[0][3], 'plan_report': ev[1],
             'evidence_declaration': ev[3], 'artifact_index': ev[5]}
    index = json.loads(ev[5].read_bytes())
    paths.update({row['artifact_id']: Path(row['path']) for row in index['artifacts']})
    path = paths[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview('acceptance', args, confirmed=True)


@pytest.mark.parametrize('fault', ['missing', 'extra', 'duplicate', 'relative_path', 'alias', 'source_alias'])
def test_artifact_index_requires_exact_distinct_paths(investigation_evidence, tmp_path, fault):
    args, target, pin, result = investigation_evidence
    value = json.loads(args[5].read_bytes())
    rows = value['artifacts']
    if fault == 'missing':
        rows.pop()
    elif fault == 'extra':
        extra = tmp_path / 'extra.artifact'
        collector.save(extra, b'extra')
        rows.append(operator.artifact_entry('inspect', 'extra', extra))
    elif fault == 'duplicate':
        rows.append(deepcopy(rows[0]))
    elif fault == 'relative_path':
        rows[0]['path'] = 'metric.artifact'
    elif fault == 'alias':
        rows[1]['path'] = rows[0]['path']
    else:
        rows[0]['path'] = str(args[1])
    path, digest = save(tmp_path / 'bad-index.json', value)
    with pytest.raises(ValueError):
        operator.preview('evidence', (*args[:-2], path, digest), confirmed=True)


def test_wrong_report_pin_and_protected_artifact_destination(investigation_evidence, tmp_path):
    args, target, pin, result = investigation_evidence
    value = json.loads(args[5].read_bytes())
    for path in (args[1], args[3], args[5], Path(value['artifacts'][0]['path'])):
        with pytest.raises(ValueError):
            operator.export('evidence', args, path, pin, confirmed=True)
    wrong = tmp_path / 'wrong-report.json'
    with pytest.raises(ValueError):
        operator.export('evidence', args, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_missing_artifact_index_is_valid_for_explicit_empty_declaration(investigation, tmp_path):
    args, path, pin, result = investigation
    declaration = intake.declaration(result, pin)
    dec, dpin = save(tmp_path / 'empty-declaration.json', declaration)
    index, ipin = save(tmp_path / 'empty-index.json', operator.artifact_index(pin, dpin, []))
    evidence = operator.preview('evidence', (args, path, pin, dec, dpin, index, ipin), confirmed=True)
    assert evidence['retained_artifact_count'] == 0
    assert evidence['tasks'][0]['criteria'][0]['declared_observed_value'] is None
    assert not evidence['all_tasks_have_declared_criteria_met']


def test_local_confirmation_required(investigation):
    args, target, pin, result = investigation
    with pytest.raises(ValueError):
        operator.preview('plan', args)


def test_all_cli_stage_parsers_present():
    parser = operator._parser()
    # Parsing --help proves every subcommand has a coherent argument schema.
    for stage in operator.STAGES:
        for action in ('preview-template', 'export-template', 'preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([stage + '-' + action, '--help'])
            assert exc.value.code == 0
