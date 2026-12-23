"""Compare exact same-packet advisory returns without hiding missing attempts."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_comparison as comparison
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def make_index(tmp_path, standalone, states):
    packet, pin, _, response = standalone
    members = []
    for i, state in enumerate(states):
        row = {'member_id': 'member-' + str(i), 'state': state,
               'response_path': None, 'response_bytes_sha256': None}
        if state == 'returned':
            raw = ws.json_bytes(response)
            target = tmp_path / ('response-' + str(i) + '.json')
            collector.save(target, raw)
            row.update(response_path=str(target.resolve()), response_bytes_sha256=collector.sha(raw))
        members.append(row)
    index = {'format': comparison.INDEX, 'packet_sha256': pin, 'members': members}
    path = tmp_path / 'index.json'
    collector.save(path, ws.json_bytes(index))
    return packet, pin, path, collector.sha(path.read_bytes()), index


def rewrite(path, index):
    path.write_bytes(ws.json_bytes(index))
    return collector.sha(path.read_bytes())


@pytest.mark.parametrize('states,expected', [
    (['not_received', 'declared_failed'], 'no_returned_advice'),
    (['returned', 'not_received'], 'single_return_only'),
    (['returned', 'returned', 'declared_failed'], 'returned_advice_agrees_incomplete_population'),
    (['returned', 'returned'], 'all_declared_returns_agree'),
])
def test_complete_population(standalone, tmp_path, states, expected):
    packet, pin, path, ip, _ = make_index(tmp_path, standalone, states)
    common = (packet, pin, path, ip)
    digest = comparison.preview(*common, confirmed=True)[comparison.PIN]
    target = tmp_path / 'comparison'
    comparison.export(*common, target, digest, confirmed=True)
    assert comparison.verify(*common, target, digest, confirmed=True)[comparison.PIN] == digest
    report = ws.load_json(target / 'comparison.json')
    assert all(r['comparison_state'] == expected for r in report['items'])
    assert report['declared_member_count'] == len(states)
    assert report['member_state_counts']['declared_failed'] == states.count('declared_failed')
    assert report['member_state_counts']['not_received'] == states.count('not_received')
    assert report['all_declared_members_returned'] == all(s == 'returned' for s in states)
    assert not report['semantic_advice_verified'] and not report['execution_authorized']
    assert report['resolved_original_action_count'] == 0
    assert b'member-0' not in (target / 'comparison.html').read_bytes()


def test_disagreement_and_untrusted_text_preserved(standalone, tmp_path):
    packet, pin, path, ip, index = make_index(tmp_path, standalone, ['returned', 'returned'])
    member = index['members'][1]
    response_path = Path(member['response_path'])
    value = ws.load_json(response_path)
    row = value['items'][0]
    row.update(state='insufficient_context', suggested_step=None, rationale='<script>bad</script>')
    response_path.write_bytes(ws.json_bytes(value))
    member['response_bytes_sha256'] = collector.sha(response_path.read_bytes())
    ip = rewrite(path, index)
    common = (packet, pin, path, ip)
    digest = comparison.preview(*common, confirmed=True)[comparison.PIN]
    target = tmp_path / 'comparison'
    comparison.export(*common, target, digest, confirmed=True)
    report = ws.load_json(target / 'comparison.json')
    assert report['items'][0]['comparison_state'] == 'returned_advice_disagrees'
    assert report['items'][1]['comparison_state'] == 'all_declared_returns_agree'
    assert report['items'][0]['members'][1]['untrusted_advice']['rationale'] == '<script>bad</script>'
    assert b'<script>' not in (target / 'comparison.html').read_bytes()
    assert all(not row['original_action_resolved'] for row in report['items'])


@pytest.mark.parametrize('which', [
    'duplicate_member', 'duplicate_path', 'missing_with_response', 'invalid_state',
    'wrong_packet', 'extra_field', 'boolean_id', 'relative_path', 'too_few',
    'too_many', 'missing_digest', 'wrong_response_digest', 'changed_response',
    'wrong_index_digest', 'noncanonical_index',
])
def test_invalid_declarations_refused(standalone, tmp_path, which):
    packet, pin, path, ip, index = make_index(tmp_path, standalone, ['returned', 'returned'])
    a, b = index['members']
    if which == 'duplicate_member':
        b['member_id'] = a['member_id'].upper()
    elif which == 'duplicate_path':
        b['response_path'] = a['response_path']
    elif which == 'missing_with_response':
        a['state'] = 'not_received'
    elif which == 'invalid_state':
        a['state'] = 'approved'
    elif which == 'wrong_packet':
        index['packet_sha256'] = '0'*64
    elif which == 'extra_field':
        a['approved'] = True
    elif which == 'boolean_id':
        a['member_id'] = True
    elif which == 'relative_path':
        a['response_path'] = 'relative.json'
    elif which == 'too_few':
        index['members'].pop()
    elif which == 'too_many':
        index['members'] *= 5
    elif which == 'missing_digest':
        a['response_bytes_sha256'] = None
    elif which == 'wrong_response_digest':
        a['response_bytes_sha256'] = '0'*64
    elif which == 'changed_response':
        response = Path(a['response_path'])
        response.write_bytes(response.read_bytes() + b' ')
    elif which == 'wrong_index_digest':
        ip = '0'*64
    else:
        path.write_bytes(path.read_bytes() + b' ')
        ip = collector.sha(path.read_bytes())
    if which not in ('wrong_index_digest', 'noncanonical_index'):
        ip = rewrite(path, index)
    with pytest.raises(ValueError):
        comparison.preview(packet, pin, path, ip, confirmed=True)


@pytest.mark.parametrize('name', comparison.FILES)
def test_saved_comparison_tamper_refused(standalone, tmp_path, name):
    packet, pin, path, ip, _ = make_index(tmp_path, standalone, ['returned', 'not_received'])
    common = (packet, pin, path, ip)
    digest = comparison.preview(*common, confirmed=True)[comparison.PIN]
    target = tmp_path / 'comparison'
    comparison.export(*common, target, digest, confirmed=True)
    p = target / name
    p.write_bytes(p.read_bytes() + b' ')
    with pytest.raises(ValueError):
        comparison.verify(*common, target, digest, confirmed=True)


def test_cli_template_and_preview(standalone, tmp_path, capsys):
    packet, pin, _, _ = standalone
    common = ['--packet', str(packet), '--packet-sha256', pin, '--confirm-local']
    path = tmp_path / 'index.json'
    assert comparison.main(['template', *common, '--member', 'first', '--member', 'second',
                            '--output', str(path)]) == 0
    ip = capsys.readouterr().out.strip()
    assert comparison.main(['index-digest', *common, '--index', str(path)]) == 0
    assert capsys.readouterr().out.strip() == ip
    assert comparison.main(['preview', *common, '--index', str(path), '--index-sha256', ip]) == 0
    digest = capsys.readouterr().out.strip()
    assert comparison.main(['export', *common, '--index', str(path), '--index-sha256', ip,
                            '--bundle', str(tmp_path / 'comparison'), '--bundle-sha256', digest]) == 0
    with pytest.raises(ValueError):
        comparison.export(packet, pin, path, ip, tmp_path, digest, confirmed=True)
    with pytest.raises(ValueError):
        comparison.preview(packet, pin, path, ip)
