"""Private operational handoff cannot override a failed or unresolved suite."""
import copy
import os
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_handoff as handoff
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_provider_suite import (
    study, all_inputs, make_workspace, prepare_inputs, spec_for, joint_setup,
)

FREEZE = '2026-10-01'
REVIEW = '2026-10-10'
AS_OF = '2026-10-20'


def specification(frozen):
    return {'format': handoff.SPEC, 'suite_sha256': frozen['suite_sha256'],
            'declared_freeze_date': FREEZE, 'members': [
                {'member_id': m['member_id'], 'operational_owner_id': m['member_id'] + '_owner',
                 'obligations': [{'obligation': name, 'reviewer_id': 'reviewer_' + str(i),
                                  'maximum_age_days': 10}
                                 for i, name in enumerate(handoff.OBLIGATIONS)]}
                for m in frozen['members']]}


def save(path, value):
    collector.save(path, collector.encode(value))


def complete(plan, suite_review_pin, evidence, *, pending=(), blocked=(), review_date=REVIEW):
    declarations = handoff.template(plan, suite_review_pin)
    reviewers = {(m['member_id'], c['obligation']): c['reviewer_id']
                 for m in plan['specification']['members'] for c in m['obligations']}
    for row in declarations['rows']:
        key = row['member_id'], row['obligation']
        if key in pending:
            continue
        raw = ('synthetic confidential evidence for ' + '/'.join(key)).encode()
        pin = collector.sha(raw)
        collector.save(evidence / (pin + '.bin'), raw)
        row.update(disposition='declared_blocked' if key in blocked else 'declared_satisfied',
                   reviewer_id=reviewers[key], review_date=review_date, evidence_sha256=pin)
    return declarations


def build(study, tmp_path, *, incomplete=(), failed=(), pending=(), blocked=(),
          review_date=REVIEW, joint_required=False):
    roots, _, spec = study
    sources = options = reconcile = None
    if joint_required:
        checks, sources, freeze_sources = joint_setup(study, tmp_path)
        options, reconcile = checks.options, checks.reconcile
        frozen = suite.freeze(roots, spec, source_inputs=freeze_sources, options=options,
                              confirmed=True)
    else:
        freeze_sources = None
        frozen = suite.freeze(roots, spec, confirmed=True)
    pin = frozen['suite_sha256']
    plan = handoff.freeze(roots, frozen, pin, specification(frozen),
                          source_inputs=freeze_sources, options=options, confirmed=True)
    inputs = all_inputs(study, incomplete=incomplete, failed=failed)
    original = suite.review(roots, frozen, pin, inputs, source_data=sources,
                            options=options, reconcile=reconcile, confirmed=True)
    evidence = tmp_path / 'evidence'
    evidence.mkdir(mode=0o700)
    declarations = complete(plan, original['suite_review_sha256'], evidence,
                            pending=pending, blocked=blocked, review_date=review_date)
    return {'roots': roots, 'frozen_suite': frozen, 'suite_pin': pin, 'plan': plan,
            'plan_pin': plan['handoff_sha256'], 'inputs': inputs,
            'suite_review_pin': original['suite_review_sha256'], 'declarations': declarations,
            'declaration_pin': ab.digest(declarations), 'evidence_dir': evidence, 'as_of': AS_OF,
            'source_data': sources, 'options': options, 'reconcile': reconcile,
            'confirmed': True}


def test_complete_handoff_is_review_required_not_deployment(study, tmp_path):
    args = build(study, tmp_path)
    result = handoff.review(**args)
    assert result['handoff_disposition'] == 'independent_implementation_review_required'
    assert result['original_suite_decision'] == 'declared_criteria_met_review_required'
    assert result['required_obligation_count'] == 12
    assert len(result['retained_evidence_inventory']) == 12
    assert all(m['obligation_counts']['declared_satisfied_current'] == 6 for m in result['members'])
    assert all(r['review_age_days'] == 10 for m in result['members'] for r in m['obligations'])
    assert result['evidence_bytes_checked']
    for key in ('execution_authorized', 'evidence_content_verified', 'permissions_verified',
                'deployment_readiness_verified', 'business_outcomes_verified',
                'reviewer_identity_verified', 'review_date_attested'):
        assert result[key] is False
    assert 'synthetic confidential evidence' not in str(result)
    assert result['handoff_review_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'handoff_review_sha256'})
    assert handoff.review(**args) == result


@pytest.mark.parametrize('which', ['pending', 'expired', 'blocked', 'failed', 'incomplete'])
def test_blockers_preserved_without_reclassifying_prior_decision(study, tmp_path, which):
    key = ('provider_b', handoff.OBLIGATIONS[0])
    kwargs = {}
    if which in ('pending', 'blocked'):
        kwargs[which] = (key,)
    elif which in ('failed', 'incomplete'):
        kwargs[which] = ('provider_b',)
    else:
        kwargs['review_date'] = FREEZE
    args = build(study, tmp_path, **kwargs)
    result = handoff.review(**args)
    expected = 'blocked' if which in ('blocked', 'failed') else 'additional_evidence_required'
    assert result['handoff_disposition'] == expected
    assert result['members'][1]['handoff_disposition'] == expected
    if which == 'blocked':
        assert result['members'][1]['obligation_counts']['declared_blocked'] == 1
        # A known block must remain blocked even after evidence expires.
        args['as_of'] = '2027-01-01'
        assert handoff.review(**args)['handoff_disposition'] == 'blocked'
    if which == 'failed':
        assert result['original_suite_decision'] == 'criteria_not_met'
    elif which == 'incomplete':
        assert result['original_suite_decision'] == 'additional_evidence_required'
    else:
        assert result['original_suite_decision'] == 'declared_criteria_met_review_required'


@pytest.mark.parametrize('bad', [
    'missing-member', 'missing-obligation', 'duplicate-obligation', 'unknown-obligation',
    'owner-reviewer', 'age-bool', 'age-zero', 'age-large', 'bad-date', 'wrong-suite',
    'extra-field', 'unknown-member',
])
def test_freeze_validates_full_prospective_scope(study, bad):
    roots, _, spec = study
    frozen = suite.freeze(roots, spec, confirmed=True)
    decl = specification(frozen)
    m = decl['members'][0]
    c = m['obligations'][0]
    if bad == 'missing-member':
        decl['members'].pop()
    elif bad == 'missing-obligation':
        m['obligations'].pop()
    elif bad == 'duplicate-obligation':
        m['obligations'][1] = copy.deepcopy(c)
    elif bad == 'unknown-obligation':
        c['obligation'] = 'unknown'
    elif bad == 'owner-reviewer':
        c['reviewer_id'] = m['operational_owner_id'].upper()
    elif bad == 'age-bool':
        c['maximum_age_days'] = True
    elif bad == 'age-zero':
        c['maximum_age_days'] = 0
    elif bad == 'age-large':
        c['maximum_age_days'] = 367
    elif bad == 'bad-date':
        decl['declared_freeze_date'] = '2026-02-30'
    elif bad == 'wrong-suite':
        decl['suite_sha256'] = '0'*64
    elif bad == 'extra-field':
        c['approved'] = True
    else:
        m['member_id'] = 'unknown'
    with pytest.raises(ValueError):
        handoff.freeze(roots, frozen, frozen['suite_sha256'], decl, confirmed=True)


@pytest.mark.parametrize('bad', [
    'plan-pin', 'suite-pin', 'result-pin', 'declaration-pin', 'wrong-reviewer',
    'missing-row', 'duplicate-row', 'duplicate-doc', 'pending-with-evidence',
    'future-review', 'before-freeze', 'bad-as-of', 'modified-evidence',
    'missing-evidence', 'extra-file', 'nonprivate-file', 'hardlink',
    'wrong-suite-in-declaration', 'wrong-handoff-in-declaration', 'tampered-plan',
])
def test_exact_artifacts_and_dates_are_required(study, tmp_path, bad):
    args = build(study, tmp_path)
    rows = args['declarations']['rows']
    row = rows[0]
    evidence = args['evidence_dir'] / (row['evidence_sha256'] + '.bin')
    if bad == 'plan-pin':
        args['plan_pin'] = '0'*64
    elif bad == 'suite-pin':
        args['suite_pin'] = '0'*64
    elif bad == 'result-pin':
        args['suite_review_pin'] = '0'*64
        args['declarations']['suite_review_sha256'] = '0'*64
    elif bad == 'declaration-pin':
        args['declaration_pin'] = '0'*64
    elif bad == 'wrong-reviewer':
        row['reviewer_id'] = 'different'
    elif bad == 'missing-row':
        rows.pop()
    elif bad == 'duplicate-row':
        rows[1] = copy.deepcopy(row)
    elif bad == 'duplicate-doc':
        rows[1]['evidence_sha256'] = row['evidence_sha256']
    elif bad == 'pending-with-evidence':
        row['disposition'] = 'pending'
    elif bad == 'future-review':
        row['review_date'] = '2026-10-21'
    elif bad == 'before-freeze':
        row['review_date'] = '2026-09-30'
    elif bad == 'bad-as-of':
        args['as_of'] = '2026-09-30'
    elif bad == 'modified-evidence':
        evidence.write_bytes(b'changed')
    elif bad == 'missing-evidence':
        evidence.unlink()
    elif bad == 'extra-file':
        collector.save(args['evidence_dir'] / 'extra.bin', b'extra')
    elif bad == 'nonprivate-file':
        if os.name != 'posix':
            pytest.skip('POSIX mode check')
        evidence.chmod(0o644)
    elif bad == 'hardlink':
        os.link(evidence, tmp_path / 'linked.bin')
    elif bad == 'wrong-suite-in-declaration':
        args['declarations']['suite_review_sha256'] = '0'*64
    elif bad == 'wrong-handoff-in-declaration':
        args['declarations']['handoff_sha256'] = '0'*64
    else:
        args['plan']['execution_authorized'] = 0
    if bad != 'declaration-pin':
        args['declaration_pin'] = ab.digest(args['declarations'])
    with pytest.raises((ValueError, OSError)):
        handoff.review(**args)


def test_joint_required_handoff_recomputes_source_gate(study, tmp_path):
    args = build(study, tmp_path, joint_required=True)
    result = handoff.review(**args)
    assert result['handoff_disposition'] == 'independent_implementation_review_required'
    assert all(ab.pin(m['joint_review_sha256']) for m in result['members'])
    b = args['source_data']['provider_b']
    row = b['assignments']['assignments'][0]
    (b['documents_dir'] / (row['document_sha256'] + '.json')).unlink()
    row['document_sha256'] = None
    b['assignments_sha256'] = ab.digest(b['assignments'])
    with pytest.raises(ValueError, match='suite decision differs'):
        handoff.review(**args)


def test_cli_end_to_end_and_exact_report_reproduction(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    spec = spec_for(roots, pins)
    frozen = suite.freeze(roots, spec, confirmed=True)
    suite_path = tmp_path / 'suite.json'
    save(suite_path, frozen)
    spec_path = tmp_path / 'handoff-spec.json'
    save(spec_path, specification(frozen))
    plan_path = tmp_path / 'handoff.json'
    common = ['--members', str(members), '--suite', str(suite_path),
              '--suite-sha256', frozen['suite_sha256'], '--confirm-local']
    assert handoff.main(['freeze', *common, '--specification', str(spec_path),
                         '--output', str(plan_path)]) == 0
    plan_pin = capsys.readouterr().out.strip()
    plan = ws.load_json(plan_path)
    assert plan['handoff_sha256'] == plan_pin
    inputs = {}
    for mid, root in roots.items():
        inputs[mid] = prepare_inputs(root, pins[mid])
        save(root.parent / 'review.json', inputs[mid])
    original = suite.review(roots, frozen, frozen['suite_sha256'], inputs, confirmed=True)
    result_pin = original['suite_review_sha256']
    tail = ['--handoff', str(plan_path), '--handoff-sha256', plan_pin,
            '--suite-review-sha256', result_pin]
    template_path = tmp_path / 'template.json'
    assert handoff.main(['template', *common, *tail, '--output', str(template_path)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(template_path))
    evidence = tmp_path / 'evidence'
    evidence.mkdir(mode=0o700)
    declarations = complete(plan, result_pin, evidence)
    declarations_path = tmp_path / 'declarations.json'
    save(declarations_path, declarations)
    args = ['review', *common, *tail, '--declarations', str(declarations_path),
            '--declarations-sha256', ab.digest(declarations), '--evidence', str(evidence),
            '--as-of', AS_OF]
    report = tmp_path / 'handoff-review.json'
    assert handoff.main([*args, '--output', str(report)]) == 0
    digest = capsys.readouterr().out.strip()
    assert ws.load_json(report)['handoff_review_sha256'] == digest
    assert handoff.main([*args, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == digest
    report.write_bytes(report.read_bytes() + b'\n')
    with pytest.raises(SystemExit) as exc:
        handoff.main([*args, '--verify-report', str(report)])
    assert exc.value.code == 2
