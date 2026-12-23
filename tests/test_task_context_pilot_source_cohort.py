"""Historical source checks remain separate from task grades and causal outcomes."""
import copy
import json

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_source_cohort as src
from test_task_context_pilot_workspace import setup, prepare


class Checks:
    """Fixture of retained server adapter outputs; shared cohort checker is real."""
    def __init__(self):
        self.basis = {'current_idea_revision': 3, 'spec_sha256': 'a'*64,
                      'process_reference': {'workflow_id': 'workflow_a', 'revision': 1},
                      'expectations': [{'terminal_activity_id': 'review', 'operation': 'github_pr_merged'}],
                      'source_read_performed': False, 'execution_authorized': False}
        self.documents = {}
        self.options_calls = 0
        self.review_calls = 0

    def options(self, idea, project):
        assert idea == 'idea_a' and project == 'project_a'
        self.options_calls += 1
        return copy.deepcopy(self.basis)

    def reconcile(self, idea, project, raw):
        assert idea == 'idea_a' and project == 'project_a'
        self.review_calls += 1
        return copy.deepcopy(self.documents[collector.sha(raw)])

    def retain(self, folder, target, status):
        verified = status != 'unknown'
        doc = {'format': 'openworkgraph.project-source-check-export.v1',
               'idea_id': target['idea_id'], 'project_id': target['project_id'],
               'spec_sha256': self.basis['spec_sha256'],
               'process_reference': self.basis['process_reference'],
               'terminal_activity_id': target['terminal_activity_id'],
               'receipt': {'resource_ref': target['resource_ref'],
                           'expected_operation': target['expected_operation'],
                           'operation_verified': verified, 'private': 'SECRET_SOURCE_CONTENT'}}
        raw = (json.dumps(doc, indent=2) + '\n').encode()
        pin = collector.sha(raw)
        (folder / (pin + '.json')).write_bytes(raw)
        self.documents[pin] = {
            'format': 'openworkgraph.project-source-check-review.v1',
            'project_id': target['project_id'], 'document_sha256': pin,
            'exact_retained_export_bytes_match': True, 'current_idea_revision': 3,
            'source_read_performed': False, 'execution_authorized': False,
            'historical_source_operation_reported_verified': verified,
            'idea_revision_matches_export': status != 'stale',
            'process_reference_is_current': True,
            'process_expectation_status': 'retained_expectation_matches',
            'run_attribution_status': 'no_run_selected_at_export',
        }
        return pin


@pytest.fixture
def study(setup, tmp_path):
    root, pin, _ = prepare(setup)
    plan = ws.open_workspace(root, pin)[1]['plan']
    scope = [{'case_id': c['case_id'],
              'basis': 'source_operation_required' if c['case_id'] == 'claim2'
              else 'read_only_information_task'} for c in plan['cases'] if c['fold'] == 'holdout']
    targets = [{'slot_id': s['slot_id'], 'idea_id': 'idea_a', 'project_id': 'project_a',
                'idea_revision': 3, 'terminal_activity_id': 'review',
                'expected_operation': 'github_pr_merged', 'resource_ref': 'owg:r:' + f'{i:032x}'}
               for i, s in enumerate(plan['slots']) if s['case_id'] == 'claim2']
    spec = {'format': src.SPEC, 'case_scope': scope, 'targets': targets}
    documents = tmp_path / 'documents'
    documents.mkdir(mode=0o700)
    return root, pin, spec, documents, Checks()


def freeze(study):
    root, pin, spec, _, checks = study
    return src.freeze(root, pin, spec, options=checks.options, confirmed=True)


def evaluate(study, frozen, declarations, *, source_pin=None, declarations_pin=None):
    root, pin, _, docs, checks = study
    return src.review(root, pin, frozen, source_pin or frozen['source_plan_sha256'],
                      declarations, declarations_pin or ab.digest(declarations), docs,
                      options=checks.options, reconcile=checks.reconcile, confirmed=True)


def test_all_holdout_slots_and_source_statuses_preserved(study, tmp_path):
    root, pin, _, folder, checks = study
    frozen = freeze(study)
    assert frozen['applicable_slot_count'] == 6 and frozen['holdout_slot_count'] == 12
    assert not frozen['prospective_registration_verified']
    template = src.document_template(frozen)
    targets = frozen['specification']['targets']
    modes = ['verified', 'unknown', 'stale', None, 'verified', None]
    for row, target, mode in zip(template['assignments'], targets, modes):
        if mode is not None:
            row['document_sha256'] = checks.retain(folder, target, mode)
    answer = tmp_path / 'answer.txt'
    answer.write_text('reviewed answer')
    ws.import_attempt(root, pin, targets[0]['slot_id'], 'completed', answer, confirmed=True)
    ws.import_attempt(root, pin, targets[1]['slot_id'], 'failed', confirmed=True)
    result = evaluate(study, frozen, template)
    rows = result['slots']
    assert len(rows) == 12
    assert result['applicable_slots'] == 6
    assert {r['case_id'] for r in rows} == {'claim2', 'invoice1'}
    by_slot = {r['slot_id']: r for r in rows}
    statuses = ['historical_operation_reported_verified', 'historical_operation_not_established',
                'local_reference_needs_review', 'missing_document',
                'historical_operation_reported_verified', 'missing_document']
    assert [by_slot[t['slot_id']]['status'] for t in targets] == statuses
    assert by_slot[targets[0]['slot_id']]['attempt_disposition'] == 'completed'
    assert by_slot[targets[1]['slot_id']]['attempt_disposition'] == 'failed'
    assert by_slot[targets[2]['slot_id']]['historical_operation_reported_verified'] is True
    assert all(r['status'] == 'not_applicable' for r in rows if r['case_id'] == 'invoice1')
    assert all(result['by_arm'][a]['planned_holdout_slots'] == 4 for a in ab.ARMS)
    assert all(result['by_arm'][a]['applicable_slots'] == 2 for a in ab.ARMS)
    assert sum(sum(result['by_arm'][a]['dispositions'].values()) for a in ab.ARMS) == 12
    assert 'SECRET_SOURCE_CONTENT' not in str(result) and 'owg:r:' not in str(result)
    assert not result['source_read_performed'] and not result['agent_causality_verified']
    assert not result['business_outcomes_verified'] and not result['execution_authorized']
    assert not result['quality_or_safety_gate_overridden']
    assert checks.review_calls == 4
    assert result['source_review_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'source_review_sha256'})


def test_all_verified_is_not_agent_success_or_deployment_permission(study):
    _, _, _, folder, checks = study
    frozen = freeze(study)
    template = src.document_template(frozen)
    for row, target in zip(template['assignments'], frozen['specification']['targets']):
        row['document_sha256'] = checks.retain(folder, target, 'verified')
    result = evaluate(study, frozen, template)
    for arm in ab.ARMS:
        assert result['by_arm'][arm]['all_applicable_historical_operations_reported_verified_without_reference_warning']
    assert all(r['attempt_disposition'] == 'missing' for r in result['slots'])
    assert not result['agent_causality_verified'] and not result['business_outcomes_verified']


def test_all_missing_documents_preserve_denominator_without_reconcile(study):
    frozen = freeze(study)
    result = evaluate(study, frozen, src.document_template(frozen))
    assert all(result['by_arm'][a]['dispositions']['missing_document'] == 2 for a in ab.ARMS)
    assert study[-1].review_calls == 0
    assert result['applicable_slots'] == 6


@pytest.mark.parametrize('bad', [
    'missing-scope', 'duplicate-scope', 'development-scope', 'no-applicable', 'missing-target',
    'duplicate-target', 'reused-resource', 'unknown-slot', 'unknown-operation', 'invalid-resource',
    'revision', 'terminal', 'unknown-field', 'numeric-revision',
])
def test_preflight_refuses_invalid_or_incomplete_declarations(study, bad):
    spec = study[2]
    targets = spec['targets']
    if bad == 'missing-scope':
        spec['case_scope'].pop()
    elif bad == 'duplicate-scope':
        spec['case_scope'][1] = spec['case_scope'][0]
    elif bad == 'development-scope':
        spec['case_scope'][0]['case_id'] = 'dev1'
    elif bad == 'no-applicable':
        spec['case_scope'][1]['basis'] = 'no_supported_source_operation'
    elif bad == 'missing-target':
        targets.pop()
    elif bad == 'duplicate-target':
        targets[1] = targets[0]
    elif bad == 'reused-resource':
        targets[1]['resource_ref'] = targets[0]['resource_ref']
    elif bad == 'unknown-slot':
        targets[0]['slot_id'] = 'f'*64
    elif bad == 'unknown-operation':
        targets[0]['expected_operation'] = 'unknown'
    elif bad == 'invalid-resource':
        targets[0]['resource_ref'] = 'invoice123'
    elif bad == 'revision':
        targets[0]['idea_revision'] = 4
    elif bad == 'terminal':
        targets[0]['terminal_activity_id'] = 'unknown'
    elif bad == 'unknown-field':
        targets[0]['unexpected'] = True
    else:
        targets[0]['idea_revision'] = True
    with pytest.raises(ValueError):
        freeze(study)


def test_exact_pins_and_canonical_order(study):
    root, pin, spec, _, checks = study
    frozen = freeze(study)
    spec['case_scope'].reverse()
    spec['targets'].reverse()
    assert freeze(study) == frozen
    with pytest.raises(ValueError):
        src.verify_plan(root, pin, frozen, '0'*64, options=checks.options)
    frozen['execution_authorized'] = 0
    with pytest.raises(ValueError):
        src.verify_plan(root, pin, frozen, frozen['source_plan_sha256'], options=checks.options)


@pytest.mark.parametrize('bad', [
    'wrong-pin', 'missing-assignment', 'duplicate-slot', 'reused-pin', 'unassigned-doc',
    'changed-bytes', 'retention-mismatch', 'wrong-resource', 'local-revision', 'local-spec',
    'source-read', 'extra-file', 'symlink',
])
def test_document_and_project_custody_refused(study, tmp_path, bad):
    _, _, _, folder, checks = study
    frozen = freeze(study)
    template = src.document_template(frozen)
    row = template['assignments'][0]
    target = frozen['specification']['targets'][0]
    pin = checks.retain(folder, target, 'verified')
    row['document_sha256'] = pin
    path = folder / (pin + '.json')
    explicit_pin = None
    if bad == 'wrong-pin':
        explicit_pin = '0'*64
    elif bad == 'missing-assignment':
        template['assignments'].pop()
    elif bad == 'duplicate-slot':
        template['assignments'][1]['slot_id'] = row['slot_id']
    elif bad == 'reused-pin':
        template['assignments'][1]['document_sha256'] = pin
    elif bad == 'unassigned-doc':
        row['document_sha256'] = None
    elif bad == 'changed-bytes':
        path.write_bytes(path.read_bytes() + b' ')
    elif bad == 'retention-mismatch':
        checks.documents[pin]['exact_retained_export_bytes_match'] = False
    elif bad == 'wrong-resource':
        template['assignments'][0]['document_sha256'] = None
        template['assignments'][1]['document_sha256'] = pin
    elif bad == 'local-revision':
        checks.basis['current_idea_revision'] = 4
    elif bad == 'local-spec':
        checks.basis['spec_sha256'] = 'b'*64
    elif bad == 'source-read':
        checks.basis['source_read_performed'] = True
    elif bad == 'extra-file':
        (folder / 'extra.json').write_text('{}')
    else:
        backup = tmp_path / 'backup.json'
        backup.write_bytes(path.read_bytes())
        path.unlink()
        try:
            path.symlink_to(backup)
        except (OSError, NotImplementedError):
            pytest.skip('Symlink unavailable')
    with pytest.raises(ValueError):
        evaluate(study, frozen, template, declarations_pin=explicit_pin)


def test_changed_receipt_basis_during_review_refused(study):
    _, _, _, folder, checks = study
    frozen = freeze(study)
    template = src.document_template(frozen)
    template['assignments'][0]['document_sha256'] = checks.retain(
        folder, frozen['specification']['targets'][0], 'verified')
    original = checks.reconcile

    def changing(*args):
        result = original(*args)
        checks.basis['spec_sha256'] = 'b'*64
        return result

    checks.reconcile = changing
    with pytest.raises(ValueError):
        evaluate(study, frozen, template)


def test_cli_freeze_template_and_reconcile_original_documents(study, tmp_path, monkeypatch, capsys):
    root, pin, spec, _, checks = study
    monkeypatch.setattr(src, '_local_checkers', lambda: (checks.options, checks.reconcile))
    specification = tmp_path / 'source-spec.json'
    specification.write_bytes(collector.encode(spec))
    frozen_file, declarations, out = [tmp_path / name for name in
                                     ('frozen.json', 'assignments.json', 'source-report.json')]
    common = ['--workspace', str(root), '--workspace-sha256', pin, '--confirm-local']
    assert src.main(['freeze', *common, '--specification', str(specification),
                     '--output', str(frozen_file)]) == 0
    source_pin = capsys.readouterr().out.strip()
    args = [*common, '--source-plan', str(frozen_file), '--source-plan-sha256', source_pin]
    assert src.main(['template', *args, '--output', str(declarations)]) == 0
    dp = capsys.readouterr().out.strip()
    assert dp == ab.digest(ws.load_json(declarations))
    assert src.main(['review', *args, '--assignments', str(declarations),
                     '--assignments-sha256', dp, '--documents', str(study[3]),
                     '--output', str(out)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(out)['source_review_sha256']
