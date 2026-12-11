"""Round intake retains declared roster missingness and raw response custody."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_comparison as comparison
from evals import task_context_pilot_delivery_advisory_history as history
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def roster(standalone, tmp_path):
    packet, packet_pin, _, response = standalone
    target = tmp_path / 'roster.json'
    digest = comparison.template(packet, packet_pin, ['member-a', 'member-b', 'member-c'],
                                 target, confirmed=True)
    return (packet, packet_pin, target, digest), response


def build_round(roster, tmp_path, rid, states, *, disagree=False):
    common, response = roster
    target = tmp_path / (rid + '-declaration.json')
    intake.template(*common, rid, target, confirmed=True)
    value = ws.load_json(target)
    paths = []
    for i, (row, state) in enumerate(zip(value['members'], states)):
        row['state'] = state
        if state != 'returned':
            continue
        path = tmp_path / (rid + '-response-' + str(i) + '.json')
        returned = copy.deepcopy(response)
        if disagree and i == 1:
            returned['items'][0].update(state='insufficient_context', suggested_step=None)
        raw = ws.json_bytes(returned)
        # Exact response bytes can include whitespace; retain them, do not
        # silently replace them with a normalized response.
        raw += b' ' * i
        collector.save(path, raw)
        paths.append(path)
        row.update(response_path=str(path.resolve()), response_bytes_sha256=collector.sha(raw))
    digest = pin(target, value)
    return (*common, target, digest), value, paths


@pytest.fixture
def first_round(roster, tmp_path):
    return build_round(roster, tmp_path, 'first-intake', ['returned', 'returned', 'declared_failed'],
                       disagree=True)


@pytest.fixture
def exported(first_round, tmp_path):
    common, value, paths = first_round
    target = tmp_path / 'first-intake-bundle'
    receipt = intake.preview(*common, confirmed=True)
    intake.export(*common, target, receipt[intake.PIN], confirmed=True)
    return common, value, paths, target, receipt


def test_round_intake_retains_exact_response_bytes(exported):
    common, value, paths, target, receipt = exported
    assert intake.verify(*common, target, receipt[intake.PIN], confirmed=True) == receipt
    assert receipt['member_state_counts'] == {'not_received': 0, 'declared_failed': 1, 'returned': 2}
    index = ws.load_json(target / intake.INDEX)
    assert index['members'] == value['members']
    assert collector.sha((target / intake.INDEX).read_bytes()) == receipt['comparison_index_bytes_sha256']
    assert comparison.verify(*common[:2], target / intake.INDEX, receipt['comparison_index_bytes_sha256'],
                             target / intake.COMPARISON, receipt['comparison_bundle_sha256'],
                             confirmed=True)['execution_authorized'] is False
    report = ws.load_json(target / intake.COMPARISON / comparison.FILES[0])
    assert report['items'][0]['comparison_state'] == 'returned_advice_disagrees'
    assert report['members'][1]['response_bytes_sha256'] == collector.sha(paths[1].read_bytes())
    assert not receipt['provider_identity_verified'] and not receipt['semantic_advice_verified']


def test_all_missing_is_explicit(roster, tmp_path):
    common, response = roster
    target = tmp_path / 'missing.json'
    digest = intake.template(*common, 'missing-round', target, confirmed=True)
    receipt = intake.preview(*common, target, digest, confirmed=True)
    assert receipt['member_state_counts']['not_received'] == 3
    assert receipt['member_state_counts']['returned'] == 0


@pytest.mark.parametrize('which', ['pin', 'packet_pin', 'roster_pin', 'round_id',
                                  'missing_member', 'reorder', 'rename', 'bad_state',
                                  'failure_with_response', 'missing_response', 'wrong_response_pin',
                                  'duplicate_response', 'wrong_response_packet', 'extra_field',
                                  'noncanonical'])
def test_bad_round_refused(first_round, which):
    common, value, paths = first_round
    first, second, third = value['members']
    if which == 'pin':
        digest = '0'*64
    elif which == 'packet_pin':
        value['packet_sha256'] = '0'*64
    elif which == 'roster_pin':
        value['roster_bytes_sha256'] = '0'*64
    elif which == 'round_id':
        value['round_id'] = '../other'
    elif which == 'missing_member':
        value['members'].pop()
    elif which == 'reorder':
        value['members'].reverse()
    elif which == 'rename':
        first['member_id'] = 'new-member'
    elif which == 'bad_state':
        third['state'] = 'approved'
    elif which == 'failure_with_response':
        third['response_path'] = first['response_path']
        third['response_bytes_sha256'] = first['response_bytes_sha256']
    elif which == 'missing_response':
        first['response_path'] = None
    elif which == 'wrong_response_pin':
        first['response_bytes_sha256'] = '0'*64
    elif which == 'duplicate_response':
        second['response_path'] = first['response_path']
        second['response_bytes_sha256'] = first['response_bytes_sha256']
    elif which == 'wrong_response_packet':
        response = ws.load_json(paths[0])
        response['packet_sha256'] = '0'*64
        first['response_bytes_sha256'] = pin(paths[0], response)
    elif which == 'extra_field':
        first['approved'] = True
    else:
        common[-2].write_bytes(common[-2].read_bytes() + b' ')
        digest = collector.sha(common[-2].read_bytes())
    if which not in ('pin', 'noncanonical'):
        digest = pin(common[-2], value)
    with pytest.raises((ValueError, OSError, TypeError)):
        intake.preview(*common[:-1], digest, confirmed=True)


@pytest.mark.parametrize('name', [intake.INDEX, intake.RECEIPT,
                                 *[intake.COMPARISON + '/' + n for n in comparison.FILES]])
def test_saved_intake_tamper_refused(exported, name):
    common, _, _, target, receipt = exported
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        intake.verify(*common, target, receipt[intake.PIN], confirmed=True)


def test_wrong_preview_and_overlap(first_round, tmp_path):
    common, _, paths = first_round
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        intake.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = intake.preview(*common, confirmed=True)[intake.PIN]
    with pytest.raises(ValueError):
        intake.export(*common, paths[0], digest, confirmed=True)
    with pytest.raises(ValueError):
        intake.preview(*common)


def test_roster_must_be_original_unreturned_template(first_round, tmp_path):
    common, _, _ = first_round
    value = ws.load_json(common[2])
    value['members'][0]['state'] = 'declared_failed'
    digest = pin(common[2], value)
    with pytest.raises(ValueError):
        intake.template(*common[:3], digest, 'new-round', tmp_path / 'new.json', confirmed=True)


@pytest.fixture
def history_inputs(roster, first_round, tmp_path):
    first, _, _ = first_round
    second, _, _ = build_round(roster, tmp_path, 'second-intake', ['returned'] * 3)
    rows = []
    for args, rid in ((first, 'first-intake'), (second, 'second-intake')):
        receipt = intake.preview(*args, confirmed=True)
        bundle = tmp_path / (rid + '-bundle')
        intake.export(*args, bundle, receipt[intake.PIN], confirmed=True)
        rows.append({'round_id': rid, 'declaration_path': str(args[-2].resolve()),
                     'declaration_sha256': args[-1], 'intake_bundle': str(bundle.resolve()),
                     'intake_bundle_sha256': receipt[intake.PIN]})
    common, _ = roster
    spec = {'format': intake.HISTORY_SPEC, 'packet_sha256': common[1],
            'roster_bytes_sha256': common[3], 'rounds': rows}
    target = tmp_path / 'history-intake.json'
    collector.save(target, ws.json_bytes(spec))
    return (*common, target, collector.sha(target.read_bytes())), spec


def test_intake_history_composes_directly_into_history(history_inputs, tmp_path):
    common, spec = history_inputs
    digest = intake.preview_history(*common, confirmed=True)
    target = tmp_path / 'history-index.json'
    assert intake.export_history(*common, target, digest, confirmed=True) == digest
    assert intake.verify_history(*common, target, digest, confirmed=True) == digest
    args = (*common[:2], target, digest)
    receipt = history.preview(*args, confirmed=True)
    bundle = tmp_path / 'history'
    history.export(*args, bundle, receipt[history.PIN], confirmed=True)
    report = ws.load_json(bundle / history.FILES[0])
    assert report['retained_disagreement_item_count'] == 1
    assert report['earlier_disagreement_not_current_count'] == 1
    assert report['members'][2]['retained_failure_present']
    assert not report['execution_authorized']


@pytest.mark.parametrize('which', ['wrong_pin', 'wrong_roster', 'wrong_packet', 'wrong_id',
                                  'duplicate_id', 'duplicate_bundle', 'duplicate_declaration',
                                  'wrong_bundle_pin', 'wrong_declaration_pin', 'one_round',
                                  'too_many', 'extra_field'])
def test_bad_history_spec_refused(history_inputs, which):
    common, value = history_inputs
    first, second = value['rounds']
    if which == 'wrong_pin':
        digest = '0'*64
    elif which == 'wrong_roster':
        value['roster_bytes_sha256'] = '0'*64
    elif which == 'wrong_packet':
        value['packet_sha256'] = '0'*64
    elif which == 'wrong_id':
        first['round_id'] = 'unknown-round'
    elif which == 'duplicate_id':
        second['round_id'] = first['round_id'].upper()
    elif which == 'duplicate_bundle':
        second['intake_bundle'] = first['intake_bundle']
    elif which == 'duplicate_declaration':
        second['declaration_path'] = first['declaration_path']
    elif which == 'wrong_bundle_pin':
        first['intake_bundle_sha256'] = '0'*64
    elif which == 'wrong_declaration_pin':
        first['declaration_sha256'] = '0'*64
    elif which == 'one_round':
        value['rounds'] = [first]
    elif which == 'too_many':
        value['rounds'] *= 5
    else:
        first['approved'] = True
    if which != 'wrong_pin':
        digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        intake.preview_history(*common[:-1], digest, confirmed=True)


def test_history_preserves_declared_order(history_inputs, tmp_path):
    common, value = history_inputs
    value['rounds'].reverse()
    digest = pin(common[-2], value)
    args = (*common[:-1], digest)
    preview = intake.preview_history(*args, confirmed=True)
    target = tmp_path / 'reversed-index.json'
    intake.export_history(*args, target, preview, confirmed=True)
    assert [r['round_id'] for r in ws.load_json(target)['rounds']] == ['second-intake', 'first-intake']


def test_original_response_tamper_refuses_entire_history(history_inputs):
    common, value = history_inputs
    declaration = ws.load_json(Path(value['rounds'][0]['declaration_path']))
    path = Path(declaration['members'][0]['response_path'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        intake.preview_history(*common, confirmed=True)


def test_history_wrong_preview_and_overlap(history_inputs, tmp_path):
    common, spec = history_inputs
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        intake.export_history(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = intake.preview_history(*common, confirmed=True)
    with pytest.raises(ValueError):
        intake.export_history(*common, common[-2], digest, confirmed=True)
    with pytest.raises(ValueError):
        intake.preview_history(*common)


def test_saved_history_index_tamper_refused(history_inputs, tmp_path):
    common, _ = history_inputs
    digest = intake.preview_history(*common, confirmed=True)
    target = tmp_path / 'index.json'
    intake.export_history(*common, target, digest, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        intake.verify_history(*common, target, digest, confirmed=True)


def test_cli_round_trip(first_round, tmp_path, capsys):
    common, _, _ = first_round
    flags = ['--confirm-local']
    for name, val in zip(('packet', 'packet-sha256', 'roster', 'roster-sha256',
                          'declaration', 'declaration-sha256'), common):
        flags.extend(['--' + name, str(val)])
    assert intake.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'intake'), '--bundle-sha256', digest])
    assert intake.main(['export', *flags]) == 0
    assert intake.main(['verify', *flags]) == 0


def test_cli_history_round_trip(history_inputs, tmp_path, capsys):
    common, _ = history_inputs
    flags = ['--confirm-local']
    for name, val in zip(('packet', 'packet-sha256', 'roster', 'roster-sha256',
                          'history-spec', 'history-spec-sha256'), common):
        flags.extend(['--' + name, str(val)])
    assert intake.main(['preview-history', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--output', str(tmp_path / 'history-index.json'), '--index-sha256', digest])
    assert intake.main(['export-history', *flags]) == 0
    assert intake.main(['verify-history', *flags]) == 0
