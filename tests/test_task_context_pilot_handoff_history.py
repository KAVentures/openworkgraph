"""Historical operational handoff review retains prior blocks and exact chronology."""
import copy
import os
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_handoff as handoff
from evals import task_context_pilot_handoff_history as history
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_provider_suite import study, make_workspace, prepare_inputs, spec_for
from test_task_context_pilot_handoff import build, specification, complete, save

TARGET = ('provider_b', handoff.OBLIGATIONS[0])


def row_for(declarations, key=TARGET):
    return next(r for r in declarations['rows'] if (r['member_id'], r['obligation']) == key)


def first_snapshot(args):
    result = handoff.review(**args)
    return {
        'snapshot_id': 'initial', 'roots': args['roots'], 'inputs': args['inputs'],
        'suite_review_sha256': args['suite_review_pin'], 'declarations': args['declarations'],
        'declarations_sha256': args['declaration_pin'], 'evidence_dir': args['evidence_dir'],
        'as_of': args['as_of'], 'handoff_review_sha256': result['handoff_review_sha256'],
        'source_data': args['source_data'],
    }


def next_snapshot(args, previous, tmp_path, snapshot_id, as_of, change=None):
    """Copy original synthetic evidence; retain new review artifact for a changed row."""
    declarations = copy.deepcopy(previous['declarations'])
    evidence = tmp_path / (snapshot_id + '-evidence')
    shutil.copytree(previous['evidence_dir'], evidence)
    if change:
        change(declarations, evidence)
    pin = ab.digest(declarations)
    call = {**args, 'declarations': declarations, 'declaration_pin': pin,
            'evidence_dir': evidence, 'as_of': as_of}
    result = handoff.review(**call)
    return {**previous, 'snapshot_id': snapshot_id, 'as_of': as_of,
            'declarations': declarations, 'declarations_sha256': pin,
            'evidence_dir': evidence, 'handoff_review_sha256': result['handoff_review_sha256']}


def pending(declarations, evidence):
    r = row_for(declarations)
    if r['evidence_sha256']:
        (evidence / (r['evidence_sha256'] + '.bin')).unlink()
    r.update(disposition='pending', reviewer_id=None, review_date=None, evidence_sha256=None)


def new_review(date, disposition='declared_satisfied', raw=None, key=TARGET):
    def change(declarations, evidence):
        r = row_for(declarations, key)
        if r['evidence_sha256']:
            (evidence / (r['evidence_sha256'] + '.bin')).unlink()
        reviewer = 'reviewer_' + str(handoff.OBLIGATIONS.index(key[1]))
        data = raw or ('new independent declared review ' + '/'.join(key) + date + disposition).encode()
        pin = collector.sha(data)
        collector.save(evidence / (pin + '.bin'), data)
        r.update(disposition=disposition, reviewer_id=reviewer, review_date=date, evidence_sha256=pin)
    return change


def base(args, snapshots):
    spec = history.specification(args['suite_pin'], args['plan_pin'], snapshots)
    return (args['frozen_suite'], args['suite_pin'], args['plan'], args['plan_pin'],
            snapshots, spec, ab.digest(spec))


def fill_notes(template, directory):
    directory.mkdir(mode=0o700)
    for t in template['transitions']:
        for row in t['changes']:
            raw = ('synthetic remediation note ' + t['current_snapshot_id'] + '/'
                   + row['member_id'] + '/' + row['obligation']).encode()
            pin = collector.sha(raw)
            collector.save(directory / (pin + '.bin'), raw)
            row['remediation_note_sha256'] = pin
    return template


def prepared(args, snapshots, tmp_path):
    b = base(args, snapshots)
    template = history.prepare_changes(*b, options=args['options'], reconcile=args['reconcile'],
                                       confirmed=True)
    notes = tmp_path / 'notes'
    changes = fill_notes(template, notes)
    return b, changes, ab.digest(changes), notes


def evaluate(args, prepared):
    b, changes, pin, notes = prepared
    return history.review(*b, changes, pin, notes, options=args['options'],
                          reconcile=args['reconcile'], confirmed=True)


def work(result, key=TARGET):
    return next(r for r in result['current_worklist']['actions']
                if (r['member_id'], r['obligation']) == key)


def test_current_review_expires_without_changing_original_declaration(study, tmp_path):
    args = build(study, tmp_path)
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21')
    p = prepared(args, [a, b], tmp_path)
    result = evaluate(args, p)
    assert result['snapshot_count'] == 2
    assert result['transitions'][0]['changes'] == []
    assert result['retained_note_inventory'] == []
    assert result['current_handoff_disposition'] == 'additional_evidence_required'
    assert result['current_worklist']['blocking_action_count'] == 12
    assert work(result)['action'] == 'renew_expired_review'
    assert work(result)['due_date'] == '2026-10-21'
    assert not result['execution_authorized'] and not result['deployment_readiness_verified']
    assert evaluate(args, p) == result


def test_withdrawn_block_survives_and_new_corrective_review_closes_it(study, tmp_path):
    args = build(study, tmp_path, blocked=(TARGET,))
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'withdrawn', '2026-10-21', pending)
    c = next_snapshot(args, b, tmp_path, 'corrective', '2026-10-22', new_review('2026-10-22'))
    p = prepared(args, [a, b, c], tmp_path)
    result = evaluate(args, p)
    assert result['history'][0]['unresolved_declared_blocks'][0]['snapshot_id'] == 'initial'
    assert result['history'][1]['original_handoff_disposition'] == 'additional_evidence_required'
    assert result['history'][1]['unresolved_declared_blocks'][0]['snapshot_id'] == 'initial'
    assert result['history'][2]['unresolved_declared_blocks'] == []
    assert result['transitions'][0]['changes'][0]['required_reason'] == 'block_review_withdrawn'
    assert result['transitions'][1]['changes'][0]['required_reason'] == 'corrective_action_review'
    assert work(result)['action'] == 'schedule_next_review'
    assert work(result)['due_date'] == '2026-11-02'
    assert result['current_handoff_disposition'] == 'additional_evidence_required'
    assert not result['remediation_content_verified']
    assert 'synthetic remediation note' not in str(result)


def test_withdrawal_alone_is_still_blocked(study, tmp_path):
    args = build(study, tmp_path, blocked=(TARGET,))
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'withdrawn', '2026-10-21', pending)
    result = evaluate(args, prepared(args, [a, b], tmp_path))
    assert result['current_handoff_disposition'] == 'blocked'
    assert work(result)['action'] == 'resolve_declared_block'
    assert work(result)['prior_unresolved_block']['snapshot_id'] == 'initial'
    assert work(result)['current_declared_state'] == 'pending'


def test_corrective_review_requires_later_date(study, tmp_path):
    args = build(study, tmp_path, blocked=(TARGET,))
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21', new_review('2026-10-10'))
    with pytest.raises(ValueError, match='postdate'):
        history.prepare_changes(*base(args, [a, b]), confirmed=True)


def test_repeat_review_requires_new_evidence_and_date(study, tmp_path):
    args = build(study, tmp_path)
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21', new_review('2026-10-10'))
    with pytest.raises(ValueError, match='later review date'):
        history.prepare_changes(*base(args, [a, b]), confirmed=True)


def test_new_block_and_repeat_block_remain_visible(study, tmp_path):
    args = build(study, tmp_path)
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'blocked', '2026-10-21',
                      new_review('2026-10-21', 'declared_blocked'))
    c = next_snapshot(args, b, tmp_path, 'rechecked', '2026-10-22',
                      new_review('2026-10-22', 'declared_blocked'))
    result = evaluate(args, prepared(args, [a, b, c], tmp_path))
    assert result['current_handoff_disposition'] == 'blocked'
    assert result['transitions'][0]['changes'][0]['required_reason'] == 'new_block'
    assert result['transitions'][1]['changes'][0]['required_reason'] == 'repeat_review'
    assert work(result)['prior_unresolved_block']['snapshot_id'] == 'rechecked'


def test_failed_original_suite_creates_separate_review_action(study, tmp_path):
    args = build(study, tmp_path, failed=('provider_b',))
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21')
    result = evaluate(args, prepared(args, [a, b], tmp_path))
    assert result['current_handoff_disposition'] == 'blocked'
    assert work(result, ('provider_b', None))['action'] == 'review_original_suite'
    assert result['history'][-1]['original_suite_decision'] == 'criteria_not_met'


@pytest.mark.parametrize('bad', ['one', 'duplicate-id', 'same-date', 'backwards-date',
                                 'wrong-pin', 'unsafe-id', 'bad-date'])
def test_snapshot_headers_validate_exact_order(study, tmp_path, bad):
    args = build(study, tmp_path)
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21')
    snapshots = [a, b]
    if bad == 'one':
        snapshots.pop()
    elif bad == 'duplicate-id':
        b['snapshot_id'] = 'INITIAL'
    elif bad == 'same-date':
        b['as_of'] = a['as_of']
    elif bad == 'backwards-date':
        b['as_of'] = '2026-10-19'
    elif bad == 'wrong-pin':
        b['handoff_review_sha256'] = 'x'
    elif bad == 'unsafe-id':
        b['snapshot_id'] = '../other'
    else:
        b['as_of'] = '2026-10-32'
    with pytest.raises(ValueError):
        base(args, snapshots)


@pytest.mark.parametrize('bad', ['spec-pin', 'changes-pin', 'wrong-reason', 'missing-change',
                                 'wrong-result-pin', 'wrong-declaration-digest', 'missing-note',
                                 'extra-note', 'modified-note', 'reuse-review-evidence', 'same-directory'])
def test_changed_artifacts_and_unexpected_remediation_refused(study, tmp_path, bad):
    args = build(study, tmp_path)
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21', new_review('2026-10-21'))
    p = list(prepared(args, [a, b], tmp_path))
    base_args, changes, pin, notes = p
    t = changes['transitions'][0]
    row = t['changes'][0]
    file = notes / (row['remediation_note_sha256'] + '.bin')
    if bad == 'spec-pin':
        p[0] = (*base_args[:-1], '0'*64)
    elif bad == 'changes-pin':
        p[2] = '0'*64
    elif bad == 'wrong-reason':
        row['required_reason'] = 'new_block'
    elif bad == 'missing-change':
        t['changes'] = []
    elif bad == 'wrong-result-pin':
        t['current_handoff_review_sha256'] = '0'*64
    elif bad == 'wrong-declaration-digest':
        row['current_declaration_sha256'] = '0'*64
    elif bad == 'missing-note':
        file.unlink()
    elif bad == 'extra-note':
        collector.save(notes / 'extra.bin', b'extra')
    elif bad == 'modified-note':
        file.write_bytes(b'changed')
    elif bad == 'reuse-review-evidence':
        row['remediation_note_sha256'] = row_for(b['declarations'])['evidence_sha256']
    else:
        p[3] = a['evidence_dir']
    if bad != 'changes-pin':
        p[2] = ab.digest(changes)
    with pytest.raises((ValueError, OSError)):
        evaluate(args, p)


def test_report_pin_requires_actual_historical_recomputation(study, tmp_path):
    args = build(study, tmp_path)
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21')
    b['handoff_review_sha256'] = '0'*64
    with pytest.raises(ValueError, match='no longer reproduces'):
        history.prepare_changes(*base(args, [a, b]), confirmed=True)


def test_cli_history_index_and_exact_reproduction(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    frozen = suite.freeze(roots, spec_for(roots, pins), confirmed=True)
    suite_pin = frozen['suite_sha256']
    plan = handoff.freeze(roots, frozen, suite_pin, specification(frozen), confirmed=True)
    plan_pin = plan['handoff_sha256']
    inputs = {}
    for mid, root in roots.items():
        inputs[mid] = prepare_inputs(root, pins[mid])
        save(root.parent / 'review.json', inputs[mid])
    original = suite.review(roots, frozen, suite_pin, inputs, confirmed=True)
    evidence = tmp_path / 'evidence'
    evidence.mkdir(mode=0o700)
    declarations = complete(plan, original['suite_review_sha256'], evidence, blocked=(TARGET,))
    args = {'roots': roots, 'frozen_suite': frozen, 'suite_pin': suite_pin,
            'plan': plan, 'plan_pin': plan_pin, 'inputs': inputs,
            'suite_review_pin': original['suite_review_sha256'], 'declarations': declarations,
            'declaration_pin': ab.digest(declarations), 'evidence_dir': evidence,
            'as_of': '2026-10-20', 'source_data': None, 'options': None,
            'reconcile': None, 'confirmed': True}
    a = first_snapshot(args)
    b = next_snapshot(args, a, tmp_path, 'later', '2026-10-21', pending)
    index = {'format': history.INDEX, 'snapshots': []}
    for s in (a, b):
        declaration_path = tmp_path / (s['snapshot_id'] + '-decl.json')
        save(declaration_path, s['declarations'])
        index['snapshots'].append({
            'snapshot_id': s['snapshot_id'], 'members_directory': str(members),
            'declarations_file': str(declaration_path), 'evidence_directory': str(s['evidence_dir']),
            **{k: s[k] for k in ('as_of', 'suite_review_sha256', 'declarations_sha256',
                                 'handoff_review_sha256')},
        })
    ip, sp, hp = (tmp_path / name for name in ('index.json', 'suite.json', 'handoff.json'))
    save(ip, index)
    save(sp, frozen)
    save(hp, plan)
    common = ['--index', str(ip), '--suite', str(sp), '--suite-sha256', suite_pin,
              '--handoff', str(hp), '--handoff-sha256', plan_pin, '--confirm-local']
    spec_file = tmp_path / 'history-spec.json'
    assert history.main(['specification', *common, '--output', str(spec_file)]) == 0
    spec_pin = capsys.readouterr().out.strip()
    common += ['--history-spec', str(spec_file), '--history-spec-sha256', spec_pin]
    template_file = tmp_path / 'changes-template.json'
    assert history.main(['prepare-changes', *common, '--output', str(template_file)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(template_file))
    notes = tmp_path / 'notes'
    changes = fill_notes(ws.load_json(template_file), notes)
    changes_file = tmp_path / 'changes.json'
    save(changes_file, changes)
    common += ['--changes', str(changes_file), '--changes-sha256', ab.digest(changes), '--notes', str(notes)]
    result_file = tmp_path / 'history.json'
    assert history.main(['review', *common, '--output', str(result_file)]) == 0
    pin = capsys.readouterr().out.strip()
    assert ws.load_json(result_file)['current_handoff_disposition'] == 'blocked'
    assert history.main(['review', *common, '--verify-report', str(result_file)]) == 0
    assert capsys.readouterr().out.strip() == pin
