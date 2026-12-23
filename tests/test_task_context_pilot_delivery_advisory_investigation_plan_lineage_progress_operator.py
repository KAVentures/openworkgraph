"""Retained version-stage evidence is independently reproduced against exact lineage."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def retained_progress(retained_chain, tmp_path):
    args, _ = retained_chain
    original = retained.preview(*args, confirmed=True)
    lineage_path = tmp_path / 'lineage.json'
    retained.export(*args, lineage_path, original[lineage.PIN], confirmed=True)
    _, plans, _ = args
    # Retain exact version-one evidence, and explicitly leave later versions unobserved.
    import json
    plan = json.loads(plans[0][2].read_bytes())
    pin = plans[0][-1]
    value = intake.declaration(plan, pin)
    row = value['tasks'][0]
    row['state'] = 'evidence_retained_declared'
    raw = planning.canonical(intake.metric_artifact(plan['tasks'][0], 'metric', [
        {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': 0}]))
    artifact = tmp_path / 'metric.json'
    shared._save(artifact, raw, intake.MAX_ARTIFACT_BYTES)
    from hashlib import sha256
    row['artifacts'][0].update(state='retained', bytes_sha256=sha256(raw).hexdigest(), byte_count=len(raw))
    dec, dpin = save(tmp_path / 'evidence-declaration.json', value)
    index, ipin = save(tmp_path / 'artifact-index.json', shared.artifact_index(
        pin, dpin, [shared.artifact_entry('a', 'metric', artifact)]))
    evidence = intake.project(plan, pin, value, dpin, {('a', 'metric'): raw})
    ep, _ = save(tmp_path / 'evidence.json', evidence)
    epin = evidence[intake.PIN]
    value = acceptance.declaration(plan, pin, evidence, epin)
    value['tasks'][0].update(state='accept_declared_evidence', review_date='2027-01-08', note='Local review')
    ad, apin = save(tmp_path / 'acceptance-declaration.json', value)
    review = acceptance.project(plan, pin, evidence, epin, value, apin)
    rp, _ = save(tmp_path / 'acceptance.json', review)
    stages = [operator.stage_source(pin, operator.history.evidence_entry(dec, dpin, index, ipin, ep, epin),
                                   operator.history.acceptance_entry(ad, apin, rp, review[acceptance.PIN])),
              *[operator.stage_source(row[-1]) for row in plans[1:]]]
    return (*args, lineage_path, original[lineage.PIN], stages), artifact


def test_retained_progress_round_trip(retained_progress, tmp_path):
    args, _ = retained_progress
    result = operator.preview(*args, confirmed=True)
    assert result['versions'][0]['all_planned_tasks_have_local_acceptance_declared']
    assert not result['versions'][1]['evidence_report_retained']
    assert result['task_histories'][0]['occurrences'][1]['earlier_acceptance_exists_but_current_version_not_accepted']
    assert not result['latest_version_all_planned_tasks_have_local_acceptance_declared']
    target = tmp_path / 'progress.json'
    assert operator.export(*args, target, result[progress.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[progress.PIN], confirmed=True) == result


@pytest.mark.parametrize('which', ['artifact', 'evidence', 'acceptance', 'lineage'])
def test_tampered_retained_stage_refused(retained_progress, which):
    args, artifact = retained_progress
    stage = args[-1][0]
    target = {'artifact': artifact, 'evidence': Path(stage['evidence']['report']),
              'acceptance': Path(stage['acceptance']['report']), 'lineage': args[3]}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_wrong_version_binding_and_output_alias_refused(retained_progress):
    args, artifact = retained_progress
    stages = args[-1]
    result = operator.preview(*args, confirmed=True)
    for target in (artifact, args[3], Path(stages[0]['evidence']['report'])):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[progress.PIN], confirmed=True)
    wrong = operator.stage_source(args[1][1][-1], stages[0]['evidence'], stages[0]['acceptance'])
    with pytest.raises(ValueError):
        operator.preview(*args[:-1], [stages[0], wrong, stages[2]], confirmed=True)


def test_cli_source_types_and_explicit_confirmation():
    with pytest.raises(ValueError):
        operator.preview()
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for operation in ('preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([source + '-' + operation, '--help'])
            assert exc.value.code == 0
