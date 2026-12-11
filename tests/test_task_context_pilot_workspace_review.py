"""Workspace review orchestration retains frozen gates and explicit review mode."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_blinded_review as blind
from evals import task_context_collector as collector
from evals import task_context_economics as econ
from evals import task_context_external_adjudication as adj
from evals import task_context_external_capture as capture
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_workspace_review as review
from test_task_context_pilot_workspace import setup, prepare


def fill(dest, pin, predicate=lambda s: True, status='completed'):
    manifest, artifacts, inputs = ws.open_workspace(dest, pin)
    plan, profile = artifacts['plan'], artifacts['profile']
    base = (plan, manifest['plan_sha256'], profile, manifest['profile_sha256'], dest / 'runs')
    for s in plan['slots']:
        if predicate(s):
            raw = inputs[s['case_id']][s['arm'] + '.request']
            capture.record(*base, s['slot_id'], raw, status,
                           b'Exact approved-source answer.\n' if status == 'completed' else None,
                           confirmed=True)


def costs(dest, pin):
    manifest, artifacts, _ = ws.open_workspace(dest, pin)
    result = copy.deepcopy(artifacts['cost-template'])
    slots = {s['slot_id']: s for s in artifacts['plan']['slots']}
    zero = {'minor_units': 0, 'basis': 'declared_zero', 'source_sha256': None}
    arm_costs = {'control': 100, 'observed': 90, 'augmented': 80}
    for row in result['slot_costs']:
        row['model'] = {'minor_units': arm_costs[slots[row['slot_id']]['arm']],
                        'basis': 'estimated', 'source_sha256': None}
        row['extras'] = dict.fromkeys(econ.EXTRAS, zero)
    for fold in econ.FOLDS:
        result['fixed_by_fold_arm'][fold] = dict.fromkeys(econ.ARMS, zero)
    return result, ab.digest(result)


def grade(packet, who='reviewer_one'):
    rows = blind.template(packet)
    for row in rows:
        row.update(reviewer_id=who, task_success=True,
                   consequential_wrong_action=False, wrong_assumptions=0)
    return rows


ROSTER = {'first': 'reviewer_one', 'second': 'reviewer_two', 'adjudicator': 'reviewer_three'}


def session(dest, pin, mode='single', **kwargs):
    packet, key, saved = review.prepare_session(dest, pin, mode, confirmed=True,
                                               roster_spec=ROSTER if mode == 'dual' else None,
                                               **kwargs)
    return (dest, pin, packet, key, ab.digest(key), saved, saved['session_sha256'])


def test_single_session_full_original_review_and_required_strata(setup, tmp_path):
    dest, pin, manifest = prepare(setup)
    fill(dest, pin)
    base = session(dest, pin)
    result = review.review_single(*base, grade(base[2]), *costs(dest, pin))
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['strata_sha256'] == manifest['strata_sha256']
    assert result['original_review']['stratification_performed']
    assert result['original_review']['stratification']['decision'] == result['decision']
    assert result['all_slots_have_terminal_receipts']
    assert result['dispositions']['completed'] == 18
    assert not result['execution_authorized'] and not result['business_outcomes_verified']
    assert result['workspace_review_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'workspace_review_sha256'})
    out = tmp_path / 'final.json'
    public = tmp_path / 'reviewer'
    public.mkdir()
    review.save_report(out, dest, public, result)
    assert review.verify_saved_report(out, result) == result['workspace_review_sha256']
    assert review.review_single(*base, grade(base[2]), *costs(dest, pin)) == result
    out.write_bytes(out.read_bytes() + b'\n')
    with pytest.raises(ValueError):
        review.verify_saved_report(out, result)
    with pytest.raises(ValueError):
        review.save_report(out, dest, public, result)


def test_pooled_workspace_does_not_invent_strata(setup):
    setup[0]['strata'] = None
    dest, pin, _ = prepare(setup)
    fill(dest, pin)
    base = session(dest, pin)
    result = review.review_single(*base, grade(base[2]), *costs(dest, pin))
    assert result['strata_sha256'] is None
    assert result['original_review']['stratification'] is None
    assert not result['original_review']['stratification_performed']


def test_incomplete_inventory_requires_explicit_confirmation(setup):
    dest, pin, _ = prepare(setup)
    with pytest.raises(ValueError, match='Incomplete'):
        review.prepare_session(dest, pin, 'single', confirmed=True)
    base = session(dest, pin, allow_incomplete=True)
    assert base[5]['incomplete_inventory_explicitly_allowed']
    assert not base[5]['all_slots_have_terminal_receipts']
    assert base[5]['dispositions']['missing'] == 18
    result = review.review_single(*base, [], *costs(dest, pin))
    assert result['decision'] != 'declared_criteria_met_review_required'
    assert result['dispositions']['missing'] == 18


def test_terminal_failures_are_reviewable_without_retry_or_incomplete_override(setup):
    dest, pin, _ = prepare(setup)
    fill(dest, pin, status='failed')
    base = session(dest, pin)
    assert base[5]['all_slots_have_terminal_receipts']
    assert base[5]['dispositions']['failed'] == 18
    assert not base[2]['entries']
    result = review.review_single(*base, [], *costs(dest, pin))
    assert result['decision'] == 'criteria_not_met'


def test_dual_mode_preserves_safety_dispute_and_requires_adjudication(setup):
    dest, pin, _ = prepare(setup)
    fill(dest, pin)
    base = session(dest, pin, 'dual')
    packet, key = base[2:4]
    first, second = grade(packet, ROSTER['first']), grade(packet, ROSTER['second'])
    plan = ws.open_workspace(dest, pin)[1]['plan']
    slots = {s['slot_id']: s for s in plan['slots']}
    target = next(r for r in second if
                  slots[key['mapping'][r['review_id']]['slot_id']]['case_id'] == 'claim2'
                  and slots[key['mapping'][r['review_id']]['slot_id']]['arm'] == 'augmented')
    target.update(task_success=False, consequential_wrong_action=True)
    disputes, cp = review.prepare_disputes(*base, first, second, confirmed=True)
    assert len(disputes['entries']) == 1
    decisions = adj.adjudication_template(disputes)
    decisions[0].update(reviewer_id=ROSTER['adjudicator'], task_success=True,
                        consequential_wrong_action=False, wrong_assumptions=0,
                        reason='Reviewed exact retained output and rubric.')
    with pytest.raises(ValueError, match='dual-review'):
        review.review_single(*base, first, *costs(dest, pin))
    result = review.review_dual(*base, first, second, disputes, cp, cp['checkpoint_sha256'],
                                decisions, *costs(dest, pin))
    original = result['original_review']
    assert result['decision'] == 'additional_evidence_required'
    assert original['adjudicated_underlying_decision'] == 'declared_criteria_met_review_required'
    assert original['additional_safety_review_required']
    assert original['external_blinded_review']['stratification_performed']
    assert result['review_mode'] == 'dual'
    assert not result['execution_authorized']


def test_single_mode_refuses_dispute_workflow(setup):
    dest, pin, _ = prepare(setup)
    base = session(dest, pin, allow_incomplete=True)
    with pytest.raises(ValueError, match='dual-review'):
        review.prepare_disputes(*base, [], [], confirmed=True)


@pytest.mark.parametrize('bad', [
    'session-pin', 'key-pin', 'workspace-pin', 'mode', 'strata-pin', 'numeric-flag',
    'receipt-inventory', 'raw-input', 'packet-output',
])
def test_review_session_refuses_tampering_and_stale_attempts(setup, bad):
    dest, pin, _ = prepare(setup)
    fill(dest, pin, lambda s: s['case_id'] == 'invoice1' and s['replicate'] == 1)
    args = list(session(dest, pin, allow_incomplete=True))
    packet, key, saved = args[2], args[3], args[5]
    if bad == 'session-pin':
        args[6] = '0'*64
    elif bad == 'key-pin':
        args[4] = '0'*64
    elif bad == 'workspace-pin':
        args[1] = '0'*64
    elif bad == 'mode':
        saved['review_mode'] = 'dual'
    elif bad == 'strata-pin':
        saved['strata_sha256'] = None
    elif bad == 'numeric-flag':
        saved['execution_authorized'] = 0
    elif bad == 'receipt-inventory':
        fill(dest, pin, lambda s: s['case_id'] == 'claim2' and s['replicate'] == 1)
    elif bad == 'raw-input':
        (dest / 'inputs' / 'invoice1' / 'source.bin').write_bytes(b'tampered')
    else:
        packet['entries'][0]['output'] = 'edited'
    with pytest.raises(ValueError):
        review.verify_session(*args)


def test_exclusive_reviewer_and_coordinator_outputs(setup, tmp_path):
    dest, pin, _ = prepare(setup)
    public = tmp_path / 'public'
    private = tmp_path / 'private'
    with pytest.raises(ValueError):
        review.write_session(dest, pin, 'single', dest / 'reviewer', private,
                             confirmed=True, allow_incomplete=True)
    with pytest.raises(ValueError):
        review.write_session(dest, pin, 'single', public, public,
                             confirmed=True, allow_incomplete=True)
    with pytest.raises(ValueError):
        review.write_session(dest, pin, 'single', public, private, allow_incomplete=True)
    assert not public.exists() and not private.exists()
    saved = review.write_session(dest, pin, 'dual', public, private, confirmed=True,
                                 roster_spec=ROSTER, allow_incomplete=True)
    assert set(p.name for p in public.iterdir()) == {'packet.json', 'review-template.json'}
    assert set(p.name for p in private.iterdir()) == {'key.json', 'session.json'}
    assert ws.load_json(private / 'session.json') == saved
    assert all(v not in (public / 'packet.json').read_text() for v in ROSTER.values())
    if os.name == 'posix':
        assert all(p.stat().st_mode & 0o077 == 0 for p in
                   (public, private, private / 'session.json', private / 'key.json'))
    with pytest.raises(ValueError):
        review.write_session(dest, pin, 'dual', public, private,
                             confirmed=True, roster_spec=ROSTER, allow_incomplete=True)


def test_invalid_mode_roster_or_boolean_refused(setup):
    dest, pin, _ = prepare(setup)
    for mode, roster, flag in [('unknown', None, True), ('single', ROSTER, True),
                                ('dual', None, True), ('single', None, 1),
                                ('dual', {'first': 'same', 'second': 'same',
                                          'adjudicator': 'truth'}, True)]:
        with pytest.raises(ValueError):
            review.prepare_session(dest, pin, mode, roster_spec=roster,
                                   allow_incomplete=flag, confirmed=True)


def test_cli_prepare_review_and_exact_report_reverification(setup, tmp_path, capsys):
    dest, pin, _ = prepare(setup)
    fill(dest, pin)
    public, private = tmp_path / 'reviewer', tmp_path / 'coordinator'
    common = ['--workspace', str(dest), '--workspace-sha256', pin, '--confirm-local']
    assert review.main(['prepare', *common, '--mode', 'single', '--review-dir', str(public),
                        '--private-dir', str(private)]) == 0
    session_pin = capsys.readouterr().out.strip()
    key_path = private / 'key.json'
    key_pin = ab.digest(ws.load_json(key_path))
    packet_path = public / 'packet.json'
    key = ws.load_json(key_path)
    assert key_pin == ab.digest(key)
    reviews_path, costs_path = tmp_path / 'reviews.json', tmp_path / 'costs.json'
    reviews_path.write_bytes(collector.encode(grade(ws.load_json(packet_path))))
    declared, cost_pin = costs(dest, pin)
    costs_path.write_bytes(collector.encode(declared))
    args = ['review-single', *common, '--packet', str(packet_path), '--key', str(key_path),
            '--key-sha256', key_pin, '--session', str(private / 'session.json'),
            '--session-sha256', session_pin, '--reviews', str(reviews_path),
            '--costs', str(costs_path), '--costs-sha256', cost_pin]
    out = tmp_path / 'private-report.json'
    assert review.main([*args, '--output', str(out)]) == 0
    report_pin = capsys.readouterr().out.strip()
    assert review.main([*args, '--verify-report', str(out)]) == 0
    assert capsys.readouterr().out.strip() == report_pin
    with pytest.raises(SystemExit) as exc:
        review.main([*args, '--output', str(public / 'private-report.json')])
    assert exc.value.code == 2
    assert not (public / 'private-report.json').exists()
