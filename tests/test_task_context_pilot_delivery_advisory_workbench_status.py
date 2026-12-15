"""Resume a local workbench without claiming missing intake was failed delivery."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_batch as prepared
from evals import task_context_pilot_delivery_advisory_index_authoring as index_author
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_delivery_advisory_workbench as workbench
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair
from test_task_context_pilot_delivery_continuity_advisory import response
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_advisory_intake import build_round


@pytest.fixture
def declared(kit, tmp_path):
    args, desk, receipt = kit
    plan_args, source, source_pin, spec = args[:6], *args[6:]
    common = (plan_args, source, source_pin, desk, receipt[workbench.PIN])
    target = tmp_path / 'status-index.json'
    digest = status.prepare_index(*common, target, confirmed=True)
    base = source / prepared.INDEX
    base_pin = collector.sha(base.read_bytes())
    return (*common, base, base_pin, target, digest), ws.load_json(target)


def report(common, target):
    digest = status.preview(*common, confirmed=True)[status.PIN]
    receipt = status.export(*common, target, digest, confirmed=True)
    assert status.verify(*common, target, digest, confirmed=True) == receipt
    return ws.load_json(target / status.FILES[0])


def test_no_declared_rounds_not_failed_delivery(declared, tmp_path):
    common, value = declared
    result = report(common, tmp_path / 'status')
    assert result['original_action_count'] == 3 and result['packet_count'] == 2
    assert result['selected_packet_count'] == 2
    assert result['retained_intake_round_observation_count'] == 0
    assert result['suggested_local_operation_counts']['declare_local_intake_round'] == 2
    assert all(r['latest_declared_member_state_counts'] is None for r in result['packets'])
    assert not result['provider_delivery_verified'] and not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    html = (tmp_path / 'status' / status.FILES[1]).read_bytes()
    assert b'Not declared' in html and str(tmp_path).encode() not in html


@pytest.fixture
def rounds(declared, tmp_path):
    common, value = declared
    plan_args, source, source_pin, desk, desk_pin = common[:5]
    receipt, spec = status._read_workbench(plan_args, source, source_pin, desk, desk_pin)
    header = receipt['packets'][0]
    packet_args = workbench.packet_args(plan_args, source, source_pin, spec, desk, desk_pin,
                                        header['packet_number'], confirmed=True)
    from evals import task_context_pilot_delivery_continuity_advisory as advisory
    custody = ws.load_json(Path(packet_args[0]).parent / advisory.FILES[1])
    response_value = response(ws.load_json(packet_args[0]), custody)
    paths = []
    for rid, states in (('first-local', ['returned', 'declared_failed']),
                        ('second-local', ['returned', 'returned'])):
        args, _, returns = build_round((packet_args, response_value), tmp_path, rid, states)
        receipt = intake.preview(*args, confirmed=True)
        target = tmp_path / (rid + '-intake')
        intake.export(*args, target, receipt[intake.PIN], confirmed=True)
        value['packets'][0]['rounds'].append(index_author.round_entry(
            rid, args[-2], args[-1], target, receipt[intake.PIN]))
        paths.extend(returns)
    digest = pin(common[-2], value)
    return (*common[:-1], digest), value, paths


def test_retained_rounds_show_exact_declared_missingness(rounds, tmp_path):
    common, value, paths = rounds
    result = report(common, tmp_path / 'status')
    first, second = result['packets']
    assert first['retained_intake_round_count'] == 2
    assert first['retained_rounds'][0]['member_states'] == ['returned', 'declared_failed']
    assert first['retained_rounds'][1]['member_states'] == ['returned', 'returned']
    assert first['latest_declared_member_state_counts']['returned'] == 2
    assert first['suggested_local_operation'] == 'inspect_retained_history'
    assert second['suggested_local_operation'] == 'declare_local_intake_round'
    assert second['latest_declared_member_state_counts'] is None
    assert not result['provider_delivery_verified']
    assert result['retained_intake_round_observation_count'] == 2
    raw = (tmp_path / 'status' / status.FILES[0]).read_bytes()
    assert str(tmp_path).encode() not in raw and b'member-a' not in raw


def test_single_round_indicates_additional_round(rounds, tmp_path):
    common, value, paths = rounds
    value['packets'][0]['rounds'].pop()
    args = (*common[:-1], pin(common[-2], value))
    result = report(args, tmp_path / 'status')
    assert result['packets'][0]['suggested_local_operation'] == 'retain_additional_round'


@pytest.mark.parametrize('which', ['missing_packet', 'duplicate_packet', 'wrong_order',
                                  'wrong_workbench', 'wrong_round_id', 'wrong_round_pin',
                                  'duplicate_round', 'unknown_field', 'wrong_status_pin',
                                  'wrong_portfolio_pin', 'wrong_desk_pin'])
def test_bad_status_declarations_refused(rounds, which):
    common, value, paths = rounds
    args = list(common)
    first, second = value['packets']
    if which == 'missing_packet':
        value['packets'].pop()
    elif which == 'duplicate_packet':
        second['packet_number'] = first['packet_number']
    elif which == 'wrong_order':
        value['packets'].reverse()
    elif which == 'wrong_workbench':
        value['workbench_sha256'] = '0'*64
    elif which == 'wrong_round_id':
        first['rounds'][0]['round_id'] = 'invented'
    elif which == 'wrong_round_pin':
        first['rounds'][0]['intake_bundle_sha256'] = '0'*64
    elif which == 'duplicate_round':
        first['rounds'].append(first['rounds'][0])
    elif which == 'unknown_field':
        first['approved'] = True
    elif which == 'wrong_status_pin':
        args[-1] = '0'*64
    elif which == 'wrong_portfolio_pin':
        args[-3] = '0'*64
    else:
        args[4] = '0'*64
    if which not in ('wrong_status_pin', 'wrong_portfolio_pin', 'wrong_desk_pin'):
        args[-1] = pin(common[-2], value)
    with pytest.raises(ValueError):
        status.preview(*args, confirmed=True)


@pytest.mark.parametrize('name', status.FILES)
def test_saved_status_tamper_refused(rounds, tmp_path, name):
    common, _, _ = rounds
    digest = status.preview(*common, confirmed=True)[status.PIN]
    target = tmp_path / 'status'
    status.export(*common, target, digest, confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        status.verify(*common, target, digest, confirmed=True)


def test_return_tamper_invalidates_status(rounds):
    common, _, paths = rounds
    paths[0].write_bytes(paths[0].read_bytes() + b' ')
    with pytest.raises(ValueError):
        status.preview(*common, confirmed=True)


def test_status_does_not_overwrite_prior_artifacts(declared, tmp_path):
    common, _ = declared
    digest = status.preview(*common, confirmed=True)[status.PIN]
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        status.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        status.export(*common, common[3] / 'nested', digest, confirmed=True)
    with pytest.raises(ValueError):
        status.export(*common, common[1] / 'nested', digest, confirmed=True)
    with pytest.raises(ValueError):
        status.preview(*common)


@pytest.mark.parametrize('selected,state,rounds,expected', [
    (False, 'exported', [], 'outside_workbench'),
    (True, 'not_exported_declared', [], 'prepare_original_packet_custody'),
    (True, 'exported', [], 'declare_local_intake_round'),
    (True, 'exported', [{}], 'retain_additional_round'),
    (True, 'exported', [{}, {}], 'inspect_retained_history'),
    (True, 'review_registered', [], 'inspect_registered_review'),
])
def test_local_operation_categories(selected, state, rounds, expected):
    assert status._next(selected, state, rounds) == expected


def test_cli_round_trip(declared, tmp_path, capsys):
    common, _ = declared
    plan_args, source, source_pin, desk, desk_pin, index, index_pin, path, digest = common
    descriptors, pins, original, original_pin, plan, plan_pin = plan_args
    flags = ['--source', str(original), '--source-sha256', original_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(source), '--batch-sha256', source_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin, '--confirm-local']
    for d, p in zip(descriptors, pins):
        flags.extend(['--descriptor', str(d), '--descriptor-sha256', p])
    assert status.main(['prepare-index', *flags, '--output', str(tmp_path / 'new-index.json')]) == 0
    assert capsys.readouterr().out.strip() == digest
    flags.extend(['--portfolio-index', str(index), '--portfolio-index-sha256', index_pin,
                  '--status-index', str(path), '--status-index-sha256', digest])
    assert status.main(['preview', *flags]) == 0
    receipt = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'status'), '--bundle-sha256', receipt])
    assert status.main(['export', *flags]) == 0
    assert status.main(['verify', *flags]) == 0


def test_retained_round_cannot_be_assigned_to_multiple_packets(rounds):
    common, value, _ = rounds
    value['packets'][1]['rounds'] = [dict(value['packets'][0]['rounds'][0])]
    args = (*common[:-1], pin(common[-2], value))
    with pytest.raises(ValueError, match='multiple workbench packets'):
        status.preview(*args, confirmed=True)
