"""Original quality decisions and exact planned receipt custody remain separate."""
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_history as history
from evals import task_context_pilot_batch_closure as closure
from evals import task_context_pilot_batch_planner as planner
from evals import task_context_pilot_history_acceptance as acceptance
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_batch_closure import import_all
from test_task_context_pilot_batch_history import external_attempt
from test_task_context_pilot_batch_planner import start, spec
from test_task_context_pilot_provider_suite import study, make_workspace, spec_for, all_inputs, joint_setup


def policy(base, scope='holdout', **opts):
    specification = acceptance.specification(base[2], scope)
    result = acceptance.freeze(*base, specification, ab.digest(specification), confirmed=True, **opts)
    return result, result['history_acceptance_policy_sha256']


def closed_fold(base, parent, fold, *, blocks=42, fail=None, opts=None):
    opts = opts or {}
    parent.mkdir(mode=0o700)
    proposed = planner.preview(*base, spec(base, fold=fold, blocks=blocks), confirmed=True, **opts)
    pp = proposed['batch_planner_preview_sha256']
    exchange = parent / 'exchange'
    exported = planner.export(*base, proposed, pp, exchange, confirmed=True, **opts)
    ep = exported['planner_export_sha256']
    plan = ws.load_json(exchange / 'suite-batch.json')
    declarations = ws.load_json(exchange / 'returns-template.json')
    returns = parent / 'returns'
    returns.mkdir(mode=0o700)
    for mid, declaration in declarations.items():
        folder = returns / mid
        folder.mkdir(mode=0o700)
        for row in declaration['rows']:
            if mid == fail:
                row.update(status='failed')
            else:
                raw = b'Exact approved-source answer.\n'
                row.update(status='completed', elapsed_ms=30, response_sha256=collector.sha(raw))
                collector.save(folder / (row['slot_id'] + '.response'), raw)
    pins = {mid: ab.digest(value) for mid, value in declarations.items()}
    args = (*base, plan, plan['suite_batch_sha256'], exchange / 'requests', returns, declarations, pins)
    import_all(args, **opts)
    report = closure.close(*base, exchange, pp, ep, returns, declarations, pins, confirmed=True, **opts)
    row = {'exchange_id': fold, 'closed_exchange_sha256': report['closed_exchange_sha256'],
           'batch_planner_preview_sha256': pp, 'planner_export_sha256': ep}
    entry = {'exchange': exchange, 'returns': returns, 'declarations': declarations,
             'declaration_pins': pins, 'closed': report}
    return row, entry


def collected(base, tmp_path, *, development=True, blocks=42, fail=None, opts=None):
    rows, entries = [], {}
    for fold in (('development', 'holdout') if development else ('holdout',)):
        row, entry = closed_fold(base, tmp_path / fold, fold, blocks=blocks, fail=fail, opts=opts)
        rows.append(row)
        entries[fold] = entry
    return history.specification(base[2], rows), entries


def review_args(base, pol, history_spec, entries, *, source_data=None, options=None, reconcile=None):
    roots, frozen, pin = base
    pins = {m['member_id']: m['workspace_sha256'] for m in frozen['members']}
    inputs = all_inputs((roots, pins, frozen['specification']),
                        frozen['specification']['review_mode'], incomplete=tuple(roots))
    sp = ab.digest(history_spec)
    sources = acceptance._source_inputs(frozen, source_data)
    h = history.audit(*base, history_spec, sp, entries, source_inputs=sources,
                      options=options, confirmed=True)
    s = suite.review(*base, inputs, source_data=source_data, options=options,
                     reconcile=reconcile, confirmed=True)
    return (*base, *pol, history_spec, sp, entries, h['closed_exchange_history_sha256'],
            inputs, s['suite_review_sha256']), h, s


def review(args, **opts):
    return acceptance.review(*args, confirmed=True, **opts)


def test_all_planned_closed_and_original_quality_met(study, tmp_path):
    base = start(study)
    pol = policy(base, 'all_planned')
    hs, entries = collected(base, tmp_path)
    args, h, s = review_args(base, pol, hs, entries)
    result = review(args)
    assert s['decision'] == result['decision'] == 'declared_criteria_met_review_required'
    assert result['required_counts'] == {'planned': 36, 'covered_terminal': 36,
                                         'uncovered_terminal': 0, 'missing': 0, 'interrupted': 0}
    assert result['all_required_planned_slots_covered']
    assert result['all_current_terminal_receipts_covered']
    assert result['original_suite_review_sha256'] == s['suite_review_sha256']
    assert result['closed_exchange_history_sha256'] == h['closed_exchange_history_sha256']
    assert all(not m['unresolved_slots'] for m in result['members'])
    assert not result['execution_authorized'] and not result['original_suite_overridden']
    assert result == review(args)


def test_holdout_complete_vs_all_planned_incomplete(study, tmp_path):
    base = start(study)
    holdout = policy(base)
    all_planned = policy(base, 'all_planned')
    hs, entries = collected(base, tmp_path, development=False)
    args, _, original = review_args(base, holdout, hs, entries)
    result = review(args)
    assert result['required_counts']['covered_terminal'] == 24
    assert result['all_planned_counts']['missing'] == 12
    assert result['all_required_planned_slots_covered']
    assert result['decision'] == original['decision']
    result = review((*args[:3], *all_planned, *args[5:]))
    assert result['decision'] == 'additional_evidence_required'
    assert not result['all_required_planned_slots_covered']
    assert result['required_counts']['missing'] == 12


@pytest.mark.parametrize('which', ['untracked', 'interrupted', 'missing-holdout', 'failed'])
def test_original_failure_or_custody_gap_never_passes(study, tmp_path, which):
    base = start(study)
    pol = policy(base)
    hs, entries = collected(base, tmp_path, development=False,
                            blocks=1 if which == 'missing-holdout' else 42,
                            fail='provider_b' if which == 'failed' else None)
    if which in ('untracked', 'interrupted'):
        external_attempt(base, 'provider_a', interrupted=which == 'interrupted')
    args, _, original = review_args(base, pol, hs, entries)
    result = review(args)
    assert result['original_suite_decision'] == original['decision']
    if which == 'failed':
        assert result['decision'] == original['decision'] == 'criteria_not_met'
        assert result['all_required_planned_slots_covered']
    else:
        assert result['decision'] != 'declared_criteria_met_review_required'
        key = {'untracked': 'uncovered_terminal', 'interrupted': 'interrupted',
               'missing-holdout': 'missing'}[which]
        assert result['all_planned_counts'][key] > 0
        assert any(row['custody'] == key for m in result['members'] for row in m['unresolved_slots'])


def test_exact_pins_required_and_policy_cannot_freeze_late(study, tmp_path):
    base = start(study)
    pol = policy(base)
    hs, entries = collected(base, tmp_path, development=False, blocks=1)
    args, _, _ = review_args(base, pol, hs, entries)
    for i in (4, 6, 8, 10):
        bad = list(args)
        bad[i] = '0'*64
        with pytest.raises(ValueError):
            review(bad)
    with pytest.raises(ValueError, match='before collecting'):
        policy(base)
    entries['holdout']['closed']['execution_authorized'] = True
    with pytest.raises(ValueError):
        review(args)


def test_joint_required_original_source_gate_preserved(study, tmp_path):
    registration = tmp_path / 'registration'
    registration.mkdir(mode=0o700)
    checks, data, sources = joint_setup(study, registration)
    opts = {'source_inputs': sources, 'options': checks.options}
    base = start(study, **opts)
    pol = policy(base, **opts)
    hs, entries = collected(base, tmp_path, opts=opts)
    review_opts = {'source_data': data, 'options': checks.options, 'reconcile': checks.reconcile}
    args, _, original = review_args(base, pol, hs, entries, **review_opts)
    result = review(args, **review_opts)
    assert result['evidence_scope'] == 'joint_required'
    assert result['decision'] == original['decision']
    with pytest.raises(ValueError):
        review(args)


def test_cli_freeze_and_review_exact_report(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    base = start((roots, pins, spec_for(roots, pins)))
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    common = ['--members', str(members), '--suite', write('suite', base[1]),
              '--suite-sha256', base[2], '--confirm-local']
    specification = acceptance.specification(base[2], 'holdout')
    target = tmp_path / 'policy.json'
    assert acceptance.main(['freeze', *common, '--specification', write('spec', specification),
                            '--specification-sha256', ab.digest(specification), '--output', str(target)]) == 0
    pin = capsys.readouterr().out.strip()
    pol = ws.load_json(target), pin
    hs, entries = collected(base, tmp_path, development=False, blocks=1)
    args, _, _ = review_args(base, pol, hs, entries)
    for mid, value in args[9].items():
        collector.save(roots[mid].parent / 'review.json', ws.json_bytes(value))
    index = {eid: {k: str(v) if k in ('exchange', 'returns') else write(eid + '-' + k, v)
                   for k, v in entry.items()} for eid, entry in entries.items()}
    flags = ['review', *common, '--policy', str(target), '--policy-sha256', pin,
             '--history-specification', write('history-spec', hs),
             '--history-specification-sha256', args[6], '--index', write('index', index),
             '--history-review-sha256', args[8], '--suite-review-sha256', args[10]]
    report = tmp_path / 'acceptance.json'
    assert acceptance.main([*flags, '--output', str(report)]) == 0
    rp = capsys.readouterr().out.strip()
    assert rp == ws.load_json(report)['history_acceptance_sha256']
    assert acceptance.main([*flags, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == rp
