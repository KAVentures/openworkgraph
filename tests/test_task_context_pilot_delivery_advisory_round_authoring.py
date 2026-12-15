"""Round authoring accepts only explicit states and exact original response bytes."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_comparison as comparison
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_delivery_advisory_round_authoring as author
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_intake import roster
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def declared(roster, tmp_path):
    common, value = roster
    path = tmp_path / 'exact-response.json'
    collector.save(path, ws.json_bytes(value) + b' ')
    digest = collector.sha(path.read_bytes())
    # Input order is not roster order.
    rows = [author.member('member-c', 'declared_failed'),
            author.member('member-a', 'returned', path, digest),
            author.member('member-b', 'not_received')]
    return (*common, author.spec('round-1', rows)), path


def test_round_authoring_and_intake_are_compatible(declared, tmp_path):
    common, path = declared
    target = tmp_path / 'declaration.json'
    digest = author.preview(*common, confirmed=True)
    assert author.export(*common, target, digest, confirmed=True) == digest
    assert author.verify(*common, target, digest, confirmed=True) == digest
    value = ws.load_json(target)
    assert [r['member_id'] for r in value['members']] == ['member-a', 'member-b', 'member-c']
    assert [r['state'] for r in value['members']] == ['returned', 'not_received', 'declared_failed']
    assert value['members'][0]['response_bytes_sha256'] == collector.sha(path.read_bytes())
    assert value['members'][0]['response_path'] == str(path.resolve())
    assert all(r['response_path'] is None for r in value['members'][1:])
    args = (*common[:4], target, digest)
    receipt = intake.preview(*args, confirmed=True)
    bundle = tmp_path / 'intake'
    intake.export(*args, bundle, receipt[intake.PIN], confirmed=True)
    assert intake.verify(*args, bundle, receipt[intake.PIN], confirmed=True) == receipt
    assert receipt['member_state_counts'] == {'returned': 1, 'not_received': 1, 'declared_failed': 1}
    assert not receipt['execution_authorized']


def test_all_missing_is_explicit(roster):
    common, _ = roster
    value = author.spec('round-1', [author.member(m, 'not_received') for m in
                                    ('member-a', 'member-b', 'member-c')])
    assert len(author.preview(*common, value, confirmed=True)) == 64


def test_reorder_input_preserves_exact_declaration(declared):
    common, path = declared
    reverse = dict(common[-1], members=list(reversed(common[-1]['members'])))
    assert author.preview(*common, confirmed=True) == author.preview(*common[:-1], reverse, confirmed=True)


@pytest.mark.parametrize('which', [
    'missing', 'extra', 'duplicate', 'case_mismatch', 'wrong_state', 'wrong_pin',
    'synthetic_failure', 'synthetic_missing', 'wrong_round', 'extra_field', 'wrong_format',
    'duplicate_return_path', 'wrong_packet_pin', 'wrong_roster_pin',
])
def test_bad_authoring_refused(declared, which):
    common, path = declared
    value = copy.deepcopy(common[-1])
    first, second, third = value['members']
    args = list(common[:-1])
    if which == 'missing':
        value['members'].pop()
    elif which == 'extra':
        value['members'].append(author.member('member-d', 'not_received'))
    elif which == 'duplicate':
        third['member_id'] = first['member_id']
    elif which == 'case_mismatch':
        third['member_id'] = 'MEMBER-B'
    elif which == 'wrong_state':
        third['state'] = 'approved'
    elif which == 'wrong_pin':
        second['response_bytes_sha256'] = '0'*64
    elif which == 'synthetic_failure':
        first['response_path'] = str(path.resolve())
    elif which == 'synthetic_missing':
        third['response_bytes_sha256'] = '0'*64
    elif which == 'wrong_round':
        value['round_id'] = '../other'
    elif which == 'extra_field':
        second['approved'] = True
    elif which == 'wrong_format':
        value['format'] = 'other'
    elif which == 'duplicate_return_path':
        first.update(state='returned', response_path=second['response_path'],
                     response_bytes_sha256=second['response_bytes_sha256'])
    elif which == 'wrong_packet_pin':
        args[1] = '0'*64
    else:
        args[3] = '0'*64
    with pytest.raises(ValueError):
        author.preview(*args, value, confirmed=True)


@pytest.mark.parametrize('args', [
    ('../member', 'not_received'), (True, 'not_received'), ('one', 'approved'),
    ('one', 'returned'), ('one', 'declared_failed', 'file', '0'*64),
    ('one', 'not_received', None, '0'*64),
])
def test_bad_member(args):
    with pytest.raises(ValueError):
        author.member(*args)


def test_wrong_packet_response_refused(declared):
    common, path = declared
    response = ws.load_json(path)
    response['packet_sha256'] = '0'*64
    path.write_bytes(ws.json_bytes(response))
    common[-1]['members'][1]['response_bytes_sha256'] = collector.sha(path.read_bytes())
    with pytest.raises(ValueError):
        author.preview(*common, confirmed=True)


def test_response_tamper_after_preview_refused(declared, tmp_path):
    common, path = declared
    digest = author.preview(*common, confirmed=True)
    path.write_bytes(path.read_bytes() + b' ')
    target = tmp_path / 'declaration.json'
    with pytest.raises(ValueError):
        author.export(*common, target, digest, confirmed=True)
    assert not target.exists()


def test_symlink_response_refused(declared, tmp_path):
    common, path = declared
    link = tmp_path / 'link.json'
    link.symlink_to(path)
    with pytest.raises(ValueError):
        author.member('member-a', 'returned', link, collector.sha(path.read_bytes()))


def test_wrong_preview_and_overlap(declared, tmp_path):
    common, path = declared
    target = tmp_path / 'declaration.json'
    with pytest.raises(ValueError):
        author.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = author.preview(*common, confirmed=True)
    with pytest.raises(ValueError):
        author.export(*common, path, digest, confirmed=True)
    with pytest.raises(ValueError):
        author.export(*common, common[2], digest, confirmed=True)
    with pytest.raises(ValueError):
        author.preview(*common)


def test_saved_declaration_tamper_refused(declared, tmp_path):
    common, path = declared
    target = tmp_path / 'declaration.json'
    digest = author.preview(*common, confirmed=True)
    author.export(*common, target, digest, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        author.verify(*common, target, digest, confirmed=True)


def test_cli_round_trip(declared, tmp_path, capsys):
    common, path = declared
    flags = ['--packet', str(common[0]), '--packet-sha256', common[1],
             '--roster', str(common[2]), '--roster-sha256', common[3],
             '--round-id', 'round-1', '--returned', 'member-a', str(path),
             collector.sha(path.read_bytes()), '--not-received', 'member-b',
             '--failed', 'member-c', '--confirm-local']
    assert author.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == author.preview(*common, confirmed=True)
    flags.extend(['--output', str(tmp_path / 'round.json'), '--declaration-sha256', digest])
    assert author.main(['export', *flags]) == 0
    assert author.main(['verify', *flags]) == 0


def test_cli_requires_explicit_complete_roster(declared, capsys):
    common, path = declared
    flags = ['--packet', str(common[0]), '--packet-sha256', common[1],
             '--roster', str(common[2]), '--roster-sha256', common[3],
             '--round-id', 'round-1', '--not-received', 'member-a', '--confirm-local']
    with pytest.raises(SystemExit) as exc:
        author.main(['preview', *flags])
    assert exc.value.code == 2
    assert not capsys.readouterr().out
