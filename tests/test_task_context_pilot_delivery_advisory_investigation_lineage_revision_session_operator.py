"""Round-trip one-command revision sessions over real retained investigation stages.

The inherited fixture stubs only the original upstream human-review
reproduction. Source parsing, plan/evidence/review assembly, private
files, revision, update, and adopted scope use the real operators.
"""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_author as author
from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


def evidence_intent(source, tmp_path, label, value=0, malformed=False):
    base = scoped.revision_base(*source, 'evidence_revision', confirmed=True)
    _, manifest = scoped._manifest(*source)
    args, _, _ = scoped.compile_scope(manifest, source[-1])
    plan = json.loads(args[1][-1][2].read_bytes())
    original = next(row for row in plan['tasks'] if row['task_id'] == 'b')
    raw = (b'not an observation artifact' if malformed else
           author.canonical(intake.metric_artifact(original, 'metric', [
               {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': value}])))
    path = tmp_path / (label + '-metric.json')
    shared._save(path, raw, intake.MAX_ARTIFACT_BYTES)
    intent = {'format': author.FORMAT, 'scope_sha256': source[-1], 'kind': 'evidence_revision',
              'investigation_plan_sha256': base['investigation_plan_sha256'],
              'investigation_evidence_sha256': base['previous_evidence_sha256'],
              'previous_declaration_sha256': base['previous_declaration_sha256'],
              'declared_revision_date': None, 'task_edits': [
                  {'task_id': 'b', 'state': 'evidence_retained_declared', 'blocked_reason': None,
                   'artifact_edits': [{'artifact_id': 'metric', 'state': 'retained', 'path': str(path)}]}]}
    intent_path, intent_pin = save(tmp_path / (label + '-intent.json'), intent)
    return (*source, intent_path, intent_pin, tmp_path / (label + '-session')), path


def acceptance_intent(source, tmp_path, label, state='accept_declared_evidence'):
    base = scoped.revision_base(*source, 'acceptance_revision', confirmed=True)
    row = {'task_id': 'b', 'state': state, 'review_date': '2027-01-08' if state != 'pending' else None,
           'note': 'Explicit local review of retained evidence' if state != 'pending' else None,
           'reason': 'Explicit human-authored declaration'}
    intent = {'format': author.FORMAT, 'scope_sha256': source[-1], 'kind': 'acceptance_revision',
              'investigation_plan_sha256': base['investigation_plan_sha256'],
              'investigation_evidence_sha256': base['investigation_evidence_sha256'],
              'previous_declaration_sha256': base['previous_declaration_sha256'],
              'declared_revision_date': '2027-01-08', 'task_edits': [row]}
    path, pin = save(tmp_path / (label + '-intent.json'), intent)
    return (*source, path, pin, tmp_path / (label + '-session'))


def complete(args):
    frozen = operator.preview(*args, confirmed=True)
    assert frozen['predicted_result'] is not None
    assert not args[-1].exists()
    result = operator.run(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    assert result['retained_revision_sha256'] == frozen['predicted_result']['revision_sha256']
    assert result['current_lineage_progress_sha256'] == frozen['predicted_result']['progress_sha256']
    assert result['updated_scope_sha256'] == frozen['predicted_result']['adopted_scope_sha256']
    assert operator.verify(*args, frozen[session.PREFLIGHT_PIN], result[session.PIN], confirmed=True) == result
    return frozen, result, (args[-1] / session.SCOPE_FILE, result['updated_scope_sha256'])


@pytest.fixture
def prepared(scope_source, tmp_path):
    source, _, _ = scope_source
    return evidence_intent(source, tmp_path, 'initial')


def test_complete_evidence_session_and_exact_next_scope(prepared):
    args, artifact = prepared
    previous = scoped.inspect(*args[:2], confirmed=True)
    frozen, result, source = complete(args)
    assert set(p.name for p in args[-1].iterdir()) == set(frozen['layout'])
    assert result['current_evidence_sha256'] is not None
    assert result['current_acceptance_sha256'] is None
    assert result['earlier_version_count_unchanged'] == previous['version_count'] - 1
    assert result['local_revision_applied'] and not result['execution_authorized']
    assert scoped.inspect(*args[:2], confirmed=True) == previous
    summary = scoped.inspect(*source, confirmed=True)
    assert summary['latest_evidence_sha256'] == result['current_evidence_sha256']
    assert summary['latest_acceptance_sha256'] is None
    assert artifact.is_file()


def test_explicit_acceptance_and_evidence_replacement_are_distinct_sessions(prepared, tmp_path):
    args, _ = prepared
    _, first, source = complete(args)
    accepted = acceptance_intent(source, tmp_path, 'review')
    _, second, reviewed_scope = complete(accepted)
    assert second['current_evidence_sha256'] == first['current_evidence_sha256']
    assert second['current_acceptance_sha256'] is not None
    assert second['local_acceptance_newly_declared_count'] == 1
    replacement, _ = evidence_intent(reviewed_scope, tmp_path, 'replacement', value=1)
    frozen, third, updated_scope = complete(replacement)
    assert frozen['predicted_result']['local_acceptance_lost_count'] == 1
    assert third['local_acceptance_lost_count'] == 1
    assert third['current_acceptance_sha256'] is None
    assert scoped.inspect(*reviewed_scope, confirmed=True)['latest_acceptance_sha256'] == second['current_acceptance_sha256']
    assert scoped.inspect(*updated_scope, confirmed=True)['latest_acceptance_sha256'] is None
    assert not third['measurement_truth_verified']
    assert not third['production_deployment_approved']


def test_invalid_metric_bytes_fail_during_read_only_preview(scope_source, tmp_path):
    source, _, _ = scope_source
    args, _ = evidence_intent(source, tmp_path, 'invalid', malformed=True)
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert not args[-1].exists()


def test_invalid_acceptance_fails_before_creating_session(scope_source, tmp_path):
    source, _, _ = scope_source
    args, _ = evidence_intent(source, tmp_path, 'unmet', value=1)
    _, _, observed = complete(args)
    review = acceptance_intent(observed, tmp_path, 'invalid-review')
    with pytest.raises(ValueError):
        operator.preview(*review, confirmed=True)
    assert not review[-1].exists()


def test_wrong_or_stale_preflight_never_creates_directory(prepared):
    args, artifact = prepared
    frozen = operator.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        operator.run(*args, '0' * 64, confirmed=True)
    assert not args[-1].exists()
    artifact.write_bytes(artifact.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.run(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    assert not args[-1].exists()


def test_interrupted_session_is_not_complete_and_never_overwritten(prepared, monkeypatch):
    args, _ = prepared
    frozen = operator.preview(*args, confirmed=True)

    def interrupted(*args, **kwargs):
        raise OSError('simulated local write interruption')

    monkeypatch.setattr(scoped, 'retain_revision', interrupted)
    with pytest.raises(OSError):
        operator.run(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    root = args[-1]
    assert (root / session.PREFLIGHT_FILE).is_file()
    assert (root / 'authored').is_dir()
    assert not (root / session.RECEIPT_FILE).exists()
    snapshot = (root / 'authored' / 'patch.json').read_bytes()
    with pytest.raises(ValueError):
        operator.run(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.verify(*args, frozen[session.PREFLIGHT_PIN], '0' * 64, confirmed=True)
    assert (root / 'authored' / 'patch.json').read_bytes() == snapshot


@pytest.mark.parametrize('which', ['preflight', 'patch', 'revision', 'progress', 'scope', 'receipt', 'artifact', 'extra'])
def test_tampering_at_any_retained_stage_refused(prepared, which):
    args, artifact = prepared
    frozen, result, source = complete(args)
    root = args[-1]
    paths = {'preflight': root / session.PREFLIGHT_FILE, 'patch': root / 'authored' / 'patch.json',
             'revision': root / 'revision' / 'revision-receipt.json', 'progress': root / 'update' / 'progress-report.json',
             'scope': source[0], 'receipt': root / session.RECEIPT_FILE, 'artifact': artifact}
    if which == 'extra':
        (root / 'unexpected').write_text('unexpected')
    else:
        path = paths[which]
        path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, frozen[session.PREFLIGHT_PIN], result[session.PIN], confirmed=True)


def test_refuse_source_alias_symlink_and_unconfirmed_session(prepared, tmp_path):
    args, artifact = prepared
    with pytest.raises(ValueError):
        operator.preview(*args)
    for path in (args[0], artifact, args[2], tmp_path):
        with pytest.raises(ValueError):
            operator.preview(*args[:-1], path, confirmed=True)
    link = tmp_path / 'link'
    link.symlink_to(tmp_path / 'not-created', target_is_directory=True)
    with pytest.raises(ValueError):
        operator.preview(*args[:-1], link, confirmed=True)


def test_cli_operations_require_explicit_pins_and_confirmation(prepared):
    args, _ = prepared
    parser = operator._parser()
    for name in ('preview', 'run', 'verify', 'inspect-partial'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
    with pytest.raises(SystemExit):
        parser.parse_args(['run', '--scope', str(args[0]), '--scope-sha256', args[1],
                           '--intent', str(args[2]), '--intent-sha256', args[3],
                           '--session-root', str(args[4]), '--confirm-local'])


def test_checkpoint_of_interrupted_session_verifies_only_prefix(prepared, monkeypatch):
    args, _ = prepared
    frozen = operator.preview(*args, confirmed=True)
    original = scoped.retain_revision

    def interrupted(*args, **kwargs):
        raise OSError('simulated local write interruption')

    monkeypatch.setattr(scoped, 'retain_revision', interrupted)
    with pytest.raises(OSError):
        operator.run(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    monkeypatch.setattr(scoped, 'retain_revision', original)
    root = args[-1]
    before = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob('*') if path.is_file()}
    result = operator.inspect_partial(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    assert result['outcome'] == 'incomplete_verified_prefix'
    assert result['verified_prefix_count'] == 2
    assert result['first_unverified_stage'] == 'revision'
    assert not result['automatically_resumed'] and not result['files_changed']
    assert before == {str(path.relative_to(root)): path.read_bytes() for path in root.rglob('*') if path.is_file()}


def test_complete_checkpoint_reports_reproduced_but_not_independent_final_pin(prepared):
    args, _ = prepared
    frozen, receipt, _ = complete(args)
    result = operator.inspect_partial(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    assert result['outcome'] == 'complete_receipt_matches_recomputation'
    assert result['verified_prefix_count'] == 6
    assert result['stages'][-1]['verified_binding_sha256'] == receipt[session.PIN]
    assert not result['complete_receipt_independently_pinned_by_operator']


def test_checkpoint_does_not_read_unknown_names_or_trust_later_stage(prepared):
    args, _ = prepared
    frozen = operator.preview(*args, confirmed=True)
    root = args[-1]
    root.mkdir(mode=0o700)
    shared._save(root / session.PREFLIGHT_FILE, session.canonical(frozen), session.MAX_BYTES)
    (root / 'revision').mkdir(mode=0o700)
    (root / 'private-unexpected-name').write_text('sensitive local content')
    result = operator.inspect_partial(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    assert result['outcome'] == 'unexpected_entries_present'
    assert result['unexpected_entry_count'] == 1
    assert result['verified_prefix_count'] == 1
    assert result['stages'][2]['state'] == 'unverified_predecessor'
    assert b'private-unexpected-name' not in session.canonical(result)


def test_checkpoint_marks_corrupt_stage_and_blocks_later_stages(prepared):
    args, _ = prepared
    frozen, _, _ = complete(args)
    root = args[-1]
    patch = root / 'authored' / 'patch.json'
    patch.write_bytes(patch.read_bytes() + b' ')
    result = operator.inspect_partial(*args, frozen[session.PREFLIGHT_PIN], confirmed=True)
    assert result['outcome'] == 'invalid_retained_stage'
    assert result['verified_prefix_count'] == 1
    assert result['stages'][1]['state'] == 'invalid'
    assert all(row['state'] == 'unverified_predecessor' for row in result['stages'][2:])
