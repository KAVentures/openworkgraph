"""Matched multi-provider batch operations preserve independent original receipts."""
import copy
import shutil

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch as batch
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_suite_batch as sb
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_provider_suite import (
    study, make_workspace, spec_for, all_inputs, joint_setup,
)


def specification(frozen, roots, count=None):
    member = frozen['members'][0]
    plan = ws.open_workspace(roots[member['member_id']], member['workspace_sha256'])[1]['plan']
    rows = [{k: s[k] for k in ('case_id', 'arm', 'replicate')} for s in plan['slots']]
    return {'format': sb.SPEC, 'suite_sha256': frozen['suite_sha256'],
            'selection': rows if count is None else rows[:count]}


def make_exchange(study, tmp_path, count=3, *, source_inputs=None, options=None):
    roots, pins, spec = study
    opts = {'source_inputs': source_inputs, 'options': options}
    frozen = suite.freeze(roots, spec, confirmed=True, **opts)
    pin = frozen['suite_sha256']
    plan = sb.freeze(roots, frozen, pin, specification(frozen, roots, count),
                     confirmed=True, **opts)
    pp = plan['suite_batch_sha256']
    requests, returns = tmp_path / 'requests', tmp_path / 'returns'
    receipt = sb.export_requests(roots, frozen, pin, plan, pp, requests, confirmed=True, **opts)
    assert len(receipt['member_exports']) == len(roots)
    returns.mkdir(mode=0o700)
    for mid in roots:
        (returns / mid).mkdir(mode=0o700)
    declarations = sb.returns_template(plan, pp)
    return roots, frozen, pin, plan, pp, requests, returns, declarations


def respond(args, mid, index, status='completed', raw=b'Exact answer.', elapsed=12):
    row = args[-1][mid]['rows'][index]
    row.update(status=status, elapsed_ms=elapsed,
               response_sha256=None if raw is None else collector.sha(raw))
    if raw is not None:
        collector.save(args[-2] / mid / (row['slot_id'] + '.response'), raw)


def pins(args):
    return {mid: ab.digest(value) for mid, value in args[-1].items()}


def preflight(args, **opts):
    return sb.preflight(*args, pins(args), confirmed=True, **opts)


def import_all(args, pf=None, **opts):
    pf = pf or preflight(args, **opts)
    return sb.import_returns(*args, pins(args), pf['suite_preflight_sha256'], confirmed=True, **opts)


def test_matched_status_and_distinct_provider_requests(study, tmp_path):
    roots, workspace_pins, spec = study
    frozen = suite.freeze(roots, spec, confirmed=True)
    before = sb.status(roots, frozen, frozen['suite_sha256'], confirmed=True)
    assert before['matched_tuple_count'] == 18
    assert before['all_members_missing_count'] == 18
    assert before['all_members_terminal_count'] == before['mixed_disposition_count'] == 0
    args = make_exchange(study, tmp_path)
    plan = args[3]
    assert plan['matched_tuple_count'] == 3 and plan['planned_provider_slot_count'] == 6
    assert plan['member_count'] == 2
    for member in plan['members']:
        assert {(r['case_id'], r['arm'], r['replicate']) for r in member['batch']['slots']} == {
            (r['case_id'], r['arm'], r['replicate']) for r in plan['specification']['selection']}
    a, b = plan['members']
    assert {s['slot_id'] for s in a['batch']['slots']}.isdisjoint(
        {s['slot_id'] for s in b['batch']['slots']})
    for m in plan['members']:
        for row in m['batch']['slots']:
            raw = (args[-3] / m['member_id'] / (row['slot_id'] + '.request')).read_bytes()
            assert collector.sha(raw) == row['request_sha256']
            assert m['member_id'].encode() in raw
    for mid in roots:
        respond(args, mid, 0)
    respond(args, 'provider_b', 1, 'timeout', None)
    pf = preflight(args)
    assert pf['provider_slot_counts'] == {'already_imported_exactly': 0, 'ready_for_import': 3, 'pending': 3}
    result = import_all(args, pf)
    assert result['final_provider_slot_counts'] == {
        'already_imported_exactly': 3, 'ready_for_import': 0, 'pending': 3}
    assert not result['atomic_suite_import_verified'] and not result['execution_authorized']
    after = sb.status(roots, frozen, frozen['suite_sha256'], confirmed=True)
    assert after['all_members_missing_count'] == 16
    assert after['all_members_terminal_count'] == 1
    assert after['mixed_disposition_count'] == 1
    assert import_all(args)['final_provider_slot_counts'] == result['final_provider_slot_counts']


def test_complete_matched_batch_original_suite_review(study, tmp_path):
    args = make_exchange(study, tmp_path, count=None)
    for mid in args[0]:
        for i, _ in enumerate(args[-1][mid]['rows']):
            respond(args, mid, i, raw=(mid + ' exact response ' + str(i)).encode())
    result = import_all(args)
    assert result['final_provider_slot_counts']['already_imported_exactly'] == 36
    original = suite.review(args[0], args[1], args[2], all_inputs(study, incomplete=tuple(args[0])),
                            confirmed=True)
    assert original['decision'] == 'declared_criteria_met_review_required'
    assert original['unique_holdout_cases'] == 2
    assert original['provider_count'] == 2


def test_invalid_later_provider_preflight_never_imports_earlier_member(study, tmp_path):
    args = make_exchange(study, tmp_path)
    respond(args, 'provider_a', 0)
    respond(args, 'provider_b', 0)
    row = args[-1]['provider_b']['rows'][0]
    path = args[-2] / 'provider_b' / (row['slot_id'] + '.response')
    path.write_bytes(b'changed')
    with pytest.raises(ValueError, match='response bytes changed'):
        import_all(args)
    assert all(not list((root / 'runs').iterdir()) for root in args[0].values())


def test_partial_member_io_failure_requires_new_suite_preflight(study, tmp_path, monkeypatch):
    args = make_exchange(study, tmp_path)
    for mid in args[0]:
        respond(args, mid, 0)
    pf = preflight(args)
    original = batch.import_returns

    def stop_second(*a, **k):
        if a[0] == args[0]['provider_b']:
            raise OSError('synthetic before member import')
        return original(*a, **k)

    with monkeypatch.context() as patch:
        patch.setattr(batch, 'import_returns', stop_second)
        with pytest.raises(OSError):
            import_all(args, pf)
    assert ws.status(args[0]['provider_a'], study[1]['provider_a'])['dispositions']['completed'] == 1
    assert ws.status(args[0]['provider_b'], study[1]['provider_b'])['dispositions']['completed'] == 0
    with pytest.raises(ValueError, match='Suite preflight changed'):
        import_all(args, pf)
    result = import_all(args)
    assert result['member_imports'][0]['newly_imported_slot_ids'] == []
    assert len(result['member_imports'][1]['newly_imported_slot_ids']) == 1


@pytest.mark.parametrize('bad', [
    'missing-member', 'extra-member', 'missing-pin', 'wrong-pin', 'extra-response-dir',
    'missing-request-dir', 'modified-plan', 'wrong-plan-pin', 'wrong-suite-pin',
    'swapped-declarations', 'wrong-preflight-pin',
])
def test_exact_suite_population_and_pins(study, tmp_path, bad):
    args = list(make_exchange(study, tmp_path))
    respond(args, 'provider_a', 0)
    p = pins(args)
    if bad == 'missing-member':
        args[-1].pop('provider_b')
    elif bad == 'extra-member':
        args[-1]['extra'] = args[-1]['provider_a']
    elif bad == 'missing-pin':
        p.pop('provider_b')
    elif bad == 'wrong-pin':
        p['provider_b'] = '0'*64
    elif bad == 'extra-response-dir':
        (args[-2] / 'extra').mkdir(mode=0o700)
    elif bad == 'missing-request-dir':
        shutil.rmtree(args[-3] / 'provider_b')
    elif bad == 'modified-plan':
        args[3]['execution_authorized'] = 0
    elif bad == 'wrong-plan-pin':
        args[4] = '0'*64
    elif bad == 'wrong-suite-pin':
        args[2] = '0'*64
    elif bad == 'swapped-declarations':
        args[-1]['provider_a'], args[-1]['provider_b'] = args[-1]['provider_b'], args[-1]['provider_a']
        p = pins(args)
    with pytest.raises((ValueError, OSError)):
        if bad == 'wrong-preflight-pin':
            sb.import_returns(*args, p, '0'*64, confirmed=True)
        else:
            sb.preflight(*args, p, confirmed=True)
    assert all(not list((root / 'runs').iterdir()) for root in args[0].values())


@pytest.mark.parametrize('bad', [
    'unknown-case', 'unknown-arm', 'wrong-replicate', 'bool-replicate', 'duplicate',
    'empty', 'wrong-suite', 'occupied-member', 'extra-field',
])
def test_invalid_matched_selection_refused(study, bad):
    roots, workspace_pins, spec = study
    frozen = suite.freeze(roots, spec, confirmed=True)
    selection = specification(frozen, roots, 3)
    row = selection['selection'][0]
    if bad == 'unknown-case':
        row['case_id'] = 'missing'
    elif bad == 'unknown-arm':
        row['arm'] = 'unknown'
    elif bad == 'wrong-replicate':
        row['replicate'] = 3
    elif bad == 'bool-replicate':
        row['replicate'] = True
    elif bad == 'duplicate':
        selection['selection'][1] = copy.deepcopy(row)
    elif bad == 'empty':
        selection['selection'] = []
    elif bad == 'wrong-suite':
        selection['suite_sha256'] = '0'*64
    elif bad == 'occupied-member':
        sid = next(s['slot_id'] for s in ws.status(roots['provider_b'],
                                                  workspace_pins['provider_b'])['slots']
                   if (s['case_id'], s['arm'], s['replicate']) ==
                   (row['case_id'], row['arm'], row['replicate']))
        ws.import_attempt(roots['provider_b'], workspace_pins['provider_b'], sid,
                          'failed', confirmed=True)
    else:
        row['slot_id'] = '0'*64
    with pytest.raises(ValueError):
        sb.freeze(roots, frozen, frozen['suite_sha256'], selection, confirmed=True)


def test_joint_required_scope_not_bypassed(study, tmp_path):
    checks, data, frozen_source = joint_setup(study, tmp_path)
    args = make_exchange(study, tmp_path, source_inputs=frozen_source, options=checks.options)
    assert args[3]['evidence_scope'] == 'joint_required'
    respond(args, 'provider_a', 0)
    with pytest.raises(ValueError):
        preflight(args)
    result = import_all(args, source_inputs=frozen_source, options=checks.options)
    assert result['final_provider_slot_counts']['already_imported_exactly'] == 1
    assert not result['business_outcomes_verified']


def test_complete_cli_status_freeze_export_template_preflight_import(tmp_path, capsys):
    members = tmp_path / 'members'
    members.mkdir(mode=0o700)
    roots, workspace_pins = {}, {}
    for mid in ('provider_a', 'provider_b'):
        roots[mid], workspace_pins[mid] = make_workspace(members / mid, mid)
        shutil.move(str(members / mid / 'inputs'), str(tmp_path / (mid + '-inputs')))
    frozen = suite.freeze(roots, spec_for(roots, workspace_pins), confirmed=True)
    pin = frozen['suite_sha256']
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, collector.encode(value))
        return path
    suite_path = write('suite', frozen)
    spec_path = write('selection', specification(frozen, roots, 2))
    common = ['--members', str(members), '--suite', str(suite_path),
              '--suite-sha256', pin, '--confirm-local']
    status_path = tmp_path / 'status.json'
    assert sb.main(['status', *common, '--output', str(status_path)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(status_path)['status_sha256']
    plan_path = tmp_path / 'plan.json'
    assert sb.main(['freeze', *common, '--specification', str(spec_path),
                    '--output', str(plan_path)]) == 0
    pp = capsys.readouterr().out.strip()
    plan = ws.load_json(plan_path)
    common += ['--suite-batch', str(plan_path), '--suite-batch-sha256', pp]
    requests, returns = tmp_path / 'requests', tmp_path / 'returns'
    receipt = tmp_path / 'export.json'
    assert sb.main(['export', *common, '--output', str(requests), '--receipt', str(receipt)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(receipt)['export_receipt_sha256']
    template = tmp_path / 'template.json'
    assert sb.main(['template', *common, '--output', str(template)]) == 0
    declarations = ws.load_json(template)
    assert capsys.readouterr().out.strip() == ab.digest(declarations)
    returns.mkdir(mode=0o700)
    for mid in roots:
        (returns / mid).mkdir(mode=0o700)
    args = (roots, frozen, pin, plan, pp, requests, returns, declarations)
    respond(args, 'provider_a', 0)
    declared = write('declarations', declarations)
    declared_pins = write('pins', pins(args))
    common += ['--requests', str(requests), '--returns', str(returns),
               '--declarations', str(declared), '--declaration-pins', str(declared_pins)]
    preflight_path = tmp_path / 'preflight.json'
    assert sb.main(['preflight', *common, '--output', str(preflight_path)]) == 0
    pf = capsys.readouterr().out.strip()
    assert pf == ws.load_json(preflight_path)['suite_preflight_sha256']
    result = tmp_path / 'import.json'
    assert sb.main(['import', *common, '--suite-preflight-sha256', pf,
                    '--output', str(result)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(result)['suite_import_receipt_sha256']
