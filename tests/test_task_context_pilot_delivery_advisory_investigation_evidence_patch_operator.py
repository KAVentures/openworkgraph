"""Round-trip evidence revisions with real plan, artifact and acceptance validation.

The retained_chain fixture replaces only the original human-review verifier.
All plan, revision, artifact and acceptance computations are real.
"""
from pathlib import Path
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_evidence_patch as patch
from evals import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def plan_source(retained_chain):
    (human, plans, _), _ = retained_chain
    spec, spec_pin, report, pin = plans[1]
    return (*human, spec, spec_pin), report, pin


def make_revision(plan_source, previous_source, task_id, artifact_value, tmp_path, label):
    base = operator.preview_base(plan_source, previous_source, confirmed=True)
    declaration = base['declaration']
    row = next(item for item in declaration['tasks'] if item['task_id'] == task_id)
    plan = json.loads(plan_source[1].read_bytes())
    original = next(item for item in plan['tasks'] if item['task_id'] == task_id)
    artifact = tmp_path / (label + '-metric.json')
    raw = patch.canonical(intake.metric_artifact(original, 'metric', [
        {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': artifact_value}]))
    shared._save(artifact, raw, intake.MAX_ARTIFACT_BYTES)
    edit = patch.task_edit(row, state='evidence_retained_declared', slots=[
        patch.slot_edit(row['artifacts'][0], 'retained', sha256(raw).hexdigest(), len(raw))])
    value = patch.patch(plan_source[-1], declaration, base['previous_declaration_sha256'], [edit])
    path, pin = save(tmp_path / (label + '-patch.json'), value)
    index = operator.replacement_index(plan_source[-1], pin, [shared.artifact_entry(task_id, 'metric', artifact)])
    ipath, ipin = save(tmp_path / (label + '-replacements.json'), index)
    return (plan_source, previous_source, path, pin, ipath, ipin), artifact


@pytest.fixture
def initial_revision(plan_source, tmp_path):
    return make_revision(plan_source, None, 'a', 0, tmp_path, 'initial')


def retain_revision(args, destination):
    preview = operator.preview(*args, confirmed=True)
    result = operator.export(*args, destination, preview[operator.PIN], confirmed=True)
    assert preview == result
    assert operator.verify(*args, destination, result[operator.PIN], confirmed=True) == result
    return result


def evidence_source(plan_source, destination, result):
    return ((*plan_source, destination / operator.DECLARATION, result['current_declaration_bytes_sha256'],
             destination / operator.INDEX, result['current_artifact_index_bytes_sha256']),
            destination / operator.EVIDENCE, result['current_evidence_sha256'])


def test_initial_revision_is_ordinary_usable_evidence_and_pending_acceptance(initial_revision, tmp_path):
    args, artifact = initial_revision
    target = tmp_path / 'revision'
    result = retain_revision(args, target)
    assert set(p.name for p in target.iterdir()) == set(operator.FILES)
    assert result['retained_artifact_count'] == 1
    assert result['previous_evidence_sha256'] is None
    assert result['exact_retained_artifact_bytes_verified']
    assert not result['previous_acceptance_carried_forward']
    assert not result['measurement_truth_verified']
    assert not result['execution_authorized']
    source = evidence_source(args[0], target, result)
    report = shared.verify('evidence', source[0], source[1], source[2], confirmed=True)
    assert report['tasks'][0]['evidence_disposition'] == 'declared_criteria_met'
    assert report['tasks'][1]['evidence_disposition'] == 'not_started_declared'
    template = json.loads((target / operator.ACCEPTANCE).read_bytes())
    assert all(row['state'] == 'pending' for row in template['tasks'])
    assert shared.preview_template('acceptance', source, confirmed=True)['declaration'] == template
    assert str(artifact) not in (target / operator.RECEIPT).read_text()


@pytest.fixture
def previous_revision(initial_revision, tmp_path):
    args, artifact = initial_revision
    target = tmp_path / 'revision-one'
    result = retain_revision(args, target)
    return args[0], evidence_source(args[0], target, result), target, artifact


def test_second_revision_retains_unchanged_artifact_and_requires_fresh_review(previous_revision, tmp_path):
    plan_source, previous, first, artifact = previous_revision
    args, second_artifact = make_revision(plan_source, previous, 'b', 0, tmp_path, 'second')
    second = tmp_path / 'revision-two'
    result = retain_revision(args, second)
    assert result['previous_evidence_sha256'] == previous[-1]
    assert result['retained_artifact_count'] == 2
    assert result['current_evidence_sha256'] != previous[-1]
    current_index = json.loads((second / operator.INDEX).read_bytes())
    assert [row['path'] for row in current_index['artifacts']] == [str(artifact), str(second_artifact)]
    original = json.loads((first / operator.DECLARATION).read_bytes())
    updated = json.loads((second / operator.DECLARATION).read_bytes())
    assert original['tasks'][0] == updated['tasks'][0]
    review = json.loads((second / operator.ACCEPTANCE).read_bytes())
    assert review['investigation_evidence_sha256'] == result['current_evidence_sha256']
    assert all(row['state'] == 'pending' for row in review['tasks'])
    assert (first / operator.DECLARATION).exists()


def test_explicit_artifact_removal_does_not_delete_original_bytes(previous_revision, tmp_path):
    plan_source, previous, first, artifact = previous_revision
    base = operator.preview_base(plan_source, previous, confirmed=True)
    row = base['declaration']['tasks'][0]
    edit = patch.task_edit(row, state='not_started_declared', slots=[
        patch.slot_edit(row['artifacts'][0], 'not_retained')])
    value = patch.patch(plan_source[-1], base['declaration'], base['previous_declaration_sha256'], [edit])
    path, pin = save(tmp_path / 'remove-patch.json', value)
    index, ipin = save(tmp_path / 'remove-index.json', operator.replacement_index(plan_source[-1], pin, []))
    result = retain_revision((plan_source, previous, path, pin, index, ipin), tmp_path / 'removed-revision')
    assert result['retained_artifact_count'] == 0
    assert artifact.is_file()
    assert (first / operator.EVIDENCE).is_file()


@pytest.mark.parametrize('which', ['patch', 'index', 'artifact', 'plan'])
def test_tampering_refused(initial_revision, which):
    args, artifact = initial_revision
    target = {'patch': args[2], 'index': args[4], 'artifact': artifact, 'plan': args[0][1]}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


@pytest.mark.parametrize('which', ['missing', 'wrong_slot', 'duplicate', 'bad_hash', 'old_path'])
def test_replacement_population_or_bytes_refused(previous_revision, tmp_path, which):
    plan_source, previous, first, artifact = previous_revision
    args, second_artifact = make_revision(plan_source, previous, 'b', 0, tmp_path, 'fault')
    index = json.loads(args[4].read_bytes())
    if which == 'missing':
        index['artifacts'] = []
    elif which == 'wrong_slot':
        index['artifacts'][0]['task_id'] = 'a'
    elif which == 'duplicate':
        index['artifacts'].append(dict(index['artifacts'][0]))
    elif which == 'old_path':
        index['artifacts'][0]['path'] = str(artifact)
    else:
        second_artifact.write_bytes(b'wrong')
    path, pin = save(tmp_path / 'faulty-index.json', index)
    with pytest.raises(ValueError):
        operator.preview(*args[:4], path, pin, confirmed=True)


def test_wrong_digest_and_output_alias_do_not_create_output(initial_revision, tmp_path):
    args, artifact = initial_revision
    result = operator.preview(*args, confirmed=True)
    for target in (args[2], args[4], artifact, args[0][1]):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[operator.PIN], confirmed=True)
    target = tmp_path / 'wrong-revision'
    with pytest.raises(ValueError):
        operator.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_bundle_verification_refuses_extra_or_changed_files(initial_revision, tmp_path):
    args, _ = initial_revision
    target = tmp_path / 'revision'
    result = retain_revision(args, target)
    extra = target / 'extra.json'
    extra.write_text('{}')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[operator.PIN], confirmed=True)
    extra.unlink()
    changed = target / operator.ACCEPTANCE
    changed.write_bytes(changed.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[operator.PIN], confirmed=True)


def test_cli_source_kinds_and_explicit_confirmation(initial_revision):
    args, _ = initial_revision
    with pytest.raises(ValueError):
        operator.preview(*args)
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for operation in ('preview-base', 'preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([source + '-' + operation, '--help'])
            assert exc.value.code == 0
