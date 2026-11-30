"""Retain earlier missing, adverse and changed advisory comparison observations."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_comparison as comparison
from evals import task_context_pilot_delivery_advisory_history as history
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_comparison import make_index, rewrite
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def retained(standalone, tmp_path):
    rounds = []
    packet, pin, _, _ = standalone
    for i, states in enumerate((['returned', 'returned', 'declared_failed'],
                                ['returned', 'not_received', 'returned'],
                                ['returned', 'returned', 'returned'])):
        root = tmp_path / ('round-' + str(i))
        root.mkdir(mode=0o700)
        _, _, ip, digest, declaration = make_index(root, standalone, states)
        if i == 0:
            row = declaration['members'][1]
            response = Path(row['response_path'])
            value = ws.load_json(response)
            value['items'][0].update(state='insufficient_context', suggested_step=None,
                                     rationale='<script>never render me</script>')
            response.write_bytes(ws.json_bytes(value))
            row['response_bytes_sha256'] = collector.sha(response.read_bytes())
            digest = rewrite(ip, declaration)
        common = (packet, pin, ip, digest)
        target = root / 'comparison'
        bundle_pin = comparison.preview(*common, confirmed=True)[comparison.PIN]
        comparison.export(*common, target, bundle_pin, confirmed=True)
        rounds.append({'round_id': 'round-' + str(i), 'index_path': str(ip.resolve()),
                       'index_sha256': digest, 'bundle_path': str(target.resolve()),
                       'bundle_sha256': bundle_pin})
    value = {'format': history.INDEX, 'packet_sha256': pin, 'rounds': rounds}
    index = tmp_path / 'history-index.json'
    collector.save(index, ws.json_bytes(value))
    return packet, pin, index, collector.sha(index.read_bytes()), value


def test_retain_history_and_verify(retained, tmp_path, capsys):
    packet, pin, index, digest, _ = retained
    common = (packet, pin, index, digest)
    flags = ['--packet', str(packet), '--packet-sha256', pin, '--index', str(index),
             '--index-sha256', digest, '--confirm-local']
    assert history.main(['preview', *flags]) == 0
    bundle_pin = capsys.readouterr().out.strip()
    target = tmp_path / 'history'
    assert history.main(['export', *flags, '--bundle', str(target), '--bundle-sha256', bundle_pin]) == 0
    assert history.verify(*common, target, bundle_pin, confirmed=True)[history.PIN] == bundle_pin
    report = ws.load_json(target / 'history.json')
    assert report['retained_disagreement_item_count'] == 1
    assert report['earlier_disagreement_not_current_count'] == 1
    assert report['retained_incomplete_item_count'] == 2
    assert report['members'][1]['retained_return_withdrawal_present']
    assert report['members'][2]['retained_failure_present']
    assert report['items'][0]['members'][1]['categorical_advice_changed']
    assert report['member_transition_counts']['return_received'] == 2
    assert report['resolved_original_action_count'] == 0
    assert not report['trusted_chronology_verified'] and not report['execution_authorized']
    html = (target / 'history.html').read_bytes()
    assert b'<script>' not in html and b'member-0' not in html and b'round-0' not in html


@pytest.mark.parametrize('which', ['wrong_pin', 'duplicate_id', 'duplicate_bundle',
                                  'bad_path', 'wrong_bundle_pin', 'missing_round',
                                  'extra_field', 'wrong_packet', 'too_many'])
def test_bad_history_index(retained, which):
    packet, pin, index, digest, value = retained
    a, b, _ = value['rounds']
    if which == 'wrong_pin':
        digest = '0'*64
    elif which == 'duplicate_id':
        b['round_id'] = a['round_id'].upper()
    elif which == 'duplicate_bundle':
        b['bundle_path'] = a['bundle_path']
    elif which == 'bad_path':
        a['index_path'] = 'relative'
    elif which == 'wrong_bundle_pin':
        a['bundle_sha256'] = '0'*64
    elif which == 'missing_round':
        value['rounds'] = [a]
    elif which == 'extra_field':
        a['approved'] = True
    elif which == 'wrong_packet':
        value['packet_sha256'] = '0'*64
    else:
        value['rounds'] *= 3
    if which != 'wrong_pin':
        digest = rewrite(index, value)
    with pytest.raises(ValueError):
        history.preview(packet, pin, index, digest, confirmed=True)


@pytest.mark.parametrize('name', comparison.FILES)
def test_retained_comparison_tampering(retained, name):
    packet, pin, index, digest, value = retained
    path = Path(value['rounds'][0]['bundle_path']) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        history.preview(packet, pin, index, digest, confirmed=True)


@pytest.mark.parametrize('name', history.FILES)
def test_saved_history_tampering(retained, tmp_path, name):
    common = retained[:4]
    bundle_pin = history.preview(*common, confirmed=True)[history.PIN]
    target = tmp_path / 'history'
    history.export(*common, target, bundle_pin, confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        history.verify(*common, target, bundle_pin, confirmed=True)


def test_wrong_preview_and_overlap_refused(retained, tmp_path):
    common = retained[:4]
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        history.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    bundle_pin = history.preview(*common, confirmed=True)[history.PIN]
    protected = Path(retained[4]['rounds'][0]['bundle_path']) / 'child'
    with pytest.raises(ValueError):
        history.export(*common, protected, bundle_pin, confirmed=True)
    with pytest.raises(ValueError):
        history.preview(*common)


def test_changed_member_population_refused(retained):
    packet, pin, index, digest, value = retained
    row = value['rounds'][1]
    source = Path(row['index_path'])
    declaration = ws.load_json(source)
    declaration['members'][0]['member_id'] = 'new-member'
    row['index_sha256'] = rewrite(source, declaration)
    bundle = source.parent / 'replacement'
    common = (packet, pin, source, row['index_sha256'])
    row['bundle_sha256'] = comparison.preview(*common, confirmed=True)[comparison.PIN]
    comparison.export(*common, bundle, row['bundle_sha256'], confirmed=True)
    row['bundle_path'] = str(bundle.resolve())
    digest = rewrite(index, value)
    with pytest.raises(ValueError):
        history.preview(packet, pin, index, digest, confirmed=True)


def test_retained_original_response_tampering(retained):
    packet, pin, index, digest, value = retained
    source = Path(value['rounds'][0]['index_path'])
    row = ws.load_json(source)['members'][0]
    response = Path(row['response_path'])
    response.write_bytes(response.read_bytes() + b' ')
    with pytest.raises(ValueError):
        history.preview(packet, pin, index, digest, confirmed=True)


@pytest.mark.parametrize('before,after,expected', [
    ('returned', 'returned', 'unchanged'),
    ('returned', 'not_received', 'return_no_longer_declared'),
    ('declared_failed', 'returned', 'return_received'),
    ('not_received', 'declared_failed', 'nonreturn_state_changed'),
    ('not_received', 'not_received', 'unchanged'),
])
def test_transition_exact_states(before, after, expected):
    def row(state):
        return {'state': state, 'response_bytes_sha256': 'a'*64 if state == 'returned' else None,
                'canonical_response_sha256': 'b'*64 if state == 'returned' else None}
    assert history._transition(row(before), row(after)) == expected


def test_exact_byte_replacement_not_semantic_change():
    a = {'state': 'returned', 'response_bytes_sha256': 'a'*64,
         'canonical_response_sha256': 'b'*64}
    b = {**a, 'response_bytes_sha256': 'c'*64}
    assert history._transition(a, b) == 'return_replaced'
