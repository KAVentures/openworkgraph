"""Round-trip current version revisions and verify preservation of older stages."""
from pathlib import Path
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_lineage_stage_update as update
from evals import task_context_pilot_delivery_advisory_investigation_lineage_stage_update_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as evidence_revision
from evals import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as acceptance_revision
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain
from test_task_context_pilot_delivery_advisory_investigation_evidence_patch_operator import make_revision, retain_revision
from test_task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator import make_patch, retain as retain_review


def make_evidence_update(source, tmp_path, label, value):
    original, report, pin = source
    plan, evidence, _ = operator._current_sources(original)
    revision, artifact = make_revision(plan, evidence, 'b', value, tmp_path, label)
    bundle = tmp_path / (label + '-revision')
    result = retain_revision(revision, bundle)
    args = (original, report, pin, 'evidence_revision', revision[2], revision[3],
            (revision[4], revision[5]), bundle, result[evidence_revision.PIN])
    return args, artifact


def apply_update(args, target):
    result = operator.preview(*args, confirmed=True)
    assert operator.export(*args, target, result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[operator.PIN], confirmed=True) == result
    return result


def updated_source(original, target, result):
    roster = json.loads((target / operator.STAGES).read_bytes())
    args = (*original[:-1], roster['stages'])
    pin = result['current_lineage_progress_sha256']
    path = target / operator.PROGRESS
    assert roster['lineage_progress_sha256'] == pin
    assert retained.verify(*args, path, pin, confirmed=True)[progress.PIN] == pin
    return args, path, pin


@pytest.fixture
def current_evidence_update(query_source, tmp_path):
    source, _ = query_source
    return make_evidence_update(source, tmp_path, 'current', 0)


def test_current_evidence_revision_preserves_earlier_versions(current_evidence_update, tmp_path):
    args, artifact = current_evidence_update
    original = json.loads(args[1].read_bytes())
    target = tmp_path / 'updated'
    result = apply_update(args, target)
    source = updated_source(args[0], target, result)
    current = json.loads(source[1].read_bytes())
    assert current['versions'][:-1] == original['versions'][:-1]
    assert current['versions'][-1]['evidence_report_retained']
    assert not current['versions'][-1]['acceptance_report_retained']
    assert source[0][-1][:-1] == args[0][-1][:-1]
    assert result['earlier_version_count_unchanged'] == 2
    assert result['current_acceptance_sha256'] is None
    assert not result['execution_authorized']
    assert artifact.is_file()


def test_evidence_acceptance_then_replacement_invalidates_previous_current_acceptance(current_evidence_update, tmp_path):
    args, _ = current_evidence_update
    target = tmp_path / 'evidence-updated'
    first = apply_update(args, target)
    source = updated_source(args[0], target, first)
    _, evidence, review = operator._current_sources(source[0])
    assert review is None
    revision = make_patch(evidence, None, tmp_path / 'current-review-patch.json',
                          {'b': {'state': 'accept_declared_evidence', 'review_date': '2027-01-07',
                                 'note': 'Inspect exact current evidence', 'reason': 'Explicit local review'}})
    bundle = tmp_path / 'current-review'
    result = retain_review(revision, bundle)
    review_args = (*source, 'acceptance_revision', revision[2], revision[3], None,
                   bundle, result[acceptance_revision.PIN])
    target = tmp_path / 'acceptance-updated'
    second = apply_update(review_args, target)
    assert second['local_acceptance_newly_declared_count'] == 1
    assert second['current_evidence_sha256'] == first['current_evidence_sha256']
    accepted = updated_source(source[0], target, second)
    prior = json.loads(accepted[1].read_bytes())
    assert prior['latest_version_all_planned_tasks_have_local_acceptance_declared']
    revise, _ = make_evidence_update(accepted, tmp_path, 'replacement', 1)
    target = tmp_path / 'replacement-updated'
    third = apply_update(revise, target)
    revised = updated_source(accepted[0], target, third)
    assert third['local_acceptance_lost_count'] == 1
    assert third['current_acceptance_sha256'] is None
    assert revised[0][-1][-1]['acceptance'] is None
    actual = json.loads(revised[1].read_bytes())
    assert not actual['latest_version_all_planned_tasks_have_local_acceptance_declared']
    assert actual['versions'][:-1] == prior['versions'][:-1]
    assert prior['latest_version_all_planned_tasks_have_local_acceptance_declared']


@pytest.mark.parametrize('which', ['progress', 'patch', 'replacement_index', 'artifact', 'revision_receipt'])
def test_tampered_original_sources_refused(current_evidence_update, which):
    args, artifact = current_evidence_update
    path = {'progress': args[1], 'patch': args[4], 'replacement_index': args[6][0],
            'artifact': artifact, 'revision_receipt': args[7] / evidence_revision.RECEIPT}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_wrong_revision_pin_and_output_alias_refused(current_evidence_update, tmp_path):
    args, artifact = current_evidence_update
    result = operator.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args[:-1], '0' * 64, confirmed=True)
    for path in (args[1], args[4], args[6][0], artifact, args[7], args[7] / evidence_revision.EVIDENCE):
        with pytest.raises(ValueError):
            operator.export(*args, path, result[operator.PIN], confirmed=True)
    destination = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        operator.export(*args, destination, '0' * 64, confirmed=True)
    assert not destination.exists()


def test_verify_refuses_extra_or_changed_bundle_files(current_evidence_update, tmp_path):
    args, _ = current_evidence_update
    target = tmp_path / 'updated'
    result = apply_update(args, target)
    extra = target / 'extra'
    extra.write_text('unexpected')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[operator.PIN], confirmed=True)
    extra.unlink()
    path = target / operator.STAGES
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[operator.PIN], confirmed=True)


def test_cli_source_and_revision_types_and_confirmation(current_evidence_update):
    args, _ = current_evidence_update
    with pytest.raises(ValueError):
        operator.preview(*args)
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for kind in update.KINDS:
            for operation in ('preview', 'export', 'verify'):
                with pytest.raises(SystemExit) as exc:
                    parser.parse_args([source + '-' + kind.replace('_', '-') + '-' + operation, '--help'])
                assert exc.value.code == 0
