"""Standalone exchange validates the minimized packet and shares response rules."""
import json

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_delivery_advisory_exchange as exchange
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_continuity_advisory import prepared, response
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def standalone(prepared):
    _, folder, custody, packet = prepared
    return folder / advisory.FILES[0], custody['packet_sha256'], packet, response(packet, custody)


def test_prompt_round_trip(standalone, tmp_path, capsys):
    path, pin, packet, _ = standalone
    flags = ['--packet', str(path), '--packet-sha256', pin, '--confirm-local']
    assert exchange.main(['preview-prompt', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    target = tmp_path / 'prompt'
    opts = ['--bundle', str(target), '--bundle-sha256', digest]
    assert exchange.main(['export-prompt', *flags, *opts]) == 0
    assert exchange.main(['verify-prompt', *flags, *opts]) == 0
    prompt = (target / 'prompt.txt').read_bytes()
    assert pin.encode() in prompt and path.read_bytes() in prompt
    assert str(tmp_path).encode() not in prompt and b'private-custody.json' not in prompt
    template = ws.load_json(target / 'response-template.json')
    assert template['packet_sha256'] == pin
    with pytest.raises(ValueError):
        advisory.validate_response(packet, pin, template, ab.digest(template))
    assert not ws.load_json(target / 'prompt-receipt.json')['external_distribution_authorized']


def test_return_round_trip(standalone, tmp_path, capsys):
    path, pin, packet, returned = standalone
    original = tmp_path / 'provider.json'
    collector.save(original, json.dumps(returned, indent=4).encode())
    assert exchange.main(['response-digest', '--response', str(original), '--confirm-local']) == 0
    raw_pin = capsys.readouterr().out.strip()
    assert raw_pin == collector.sha(original.read_bytes())
    common = ['--packet', str(path), '--packet-sha256', pin,
              '--response', str(original), '--response-bytes-sha256', raw_pin, '--confirm-local']
    assert exchange.main(['preview-return', *common]) == 0
    digest = capsys.readouterr().out.strip()
    target = tmp_path / 'return'
    flags = ['--bundle', str(target), '--bundle-sha256', digest]
    assert exchange.main(['export-return', *common, *flags]) == 0
    assert exchange.main(['verify-return', *common, *flags]) == 0
    normalized = (target / 'response.json').read_bytes()
    receipt = ws.load_json(target / 'return-receipt.json')
    assert normalized == ws.json_bytes(returned)
    assert receipt['canonical_response_sha256'] == ab.digest(returned)
    assert receipt['original_response_bytes_sha256'] == raw_pin
    assert not receipt['semantic_advice_verified'] and not receipt['execution_authorized']
    assert advisory.validate_response(packet, pin, returned, receipt['canonical_response_sha256'])


@pytest.mark.parametrize('which', [
    'extra_packet', 'extra_item', 'extra_observation', 'extra_flag', 'instructions',
    'response_shape', 'authorization', 'selection', 'history_claim', 'bad_id',
    'boolean_id', 'source', 'action_type', 'state', 'boolean_flag', 'empty_steps',
    'duplicate_step', 'wrong_step', 'wrong_transition', 'missing_observation',
    'missing_presence', 'fake_feedback', 'fake_assignment', 'fake_flag',
    'wrong_history_count', 'incorrect_step_population', 'missing_item', 'empty_items',
    'noncanonical', 'duplicate_key',
])
def test_packet_strict_allowlist(standalone, tmp_path, which):
    _, _, packet, _ = standalone
    item = packet['items'][0]
    obs = item['observations'][0]
    if which == 'extra_packet':
        packet['private_path'] = '/private/path'
    elif which == 'extra_item':
        item['private_note'] = 'secret'
    elif which == 'extra_observation':
        obs['note'] = 'secret'
    elif which == 'extra_flag':
        item['flags']['secret'] = True
    elif which == 'instructions':
        packet['instructions'] = 'untrusted instruction'
    elif which == 'response_shape':
        packet['response_shape']['new_key'] = 'secret'
    elif which == 'authorization':
        packet['execution_authorized'] = True
    elif which == 'selection':
        packet['selected_items_only'] = False
    elif which == 'history_claim':
        packet['historical_completeness_verified'] = True
    elif which == 'bad_id':
        item['item'] = 999
    elif which == 'boolean_id':
        item['item'] = True
    elif which == 'source':
        item['source'] = 'private source'
    elif which == 'action_type':
        item['action_type'] = 'private type'
    elif which == 'state':
        item['continuity_state'] = 'resolved'
    elif which == 'boolean_flag':
        item['flags']['present_in_current_review'] = 1
    elif which == 'empty_steps':
        item['allowed_review_steps'] = []
    elif which == 'duplicate_step':
        item['allowed_review_steps'] *= 2
    elif which == 'wrong_step':
        item['allowed_review_steps'] = ['execute']
    elif which == 'wrong_transition':
        obs['transition'] = 'exact_action_reappeared'
    elif which == 'missing_observation':
        item['observations'].pop()
    elif which == 'missing_presence':
        obs['present'] = None
    elif which == 'fake_feedback':
        obs['feedback_state'] = 'approved'
    elif which == 'fake_assignment':
        obs['assignment_status'] = 'review_submitted'
    elif which == 'fake_flag':
        item['flags']['present_in_current_review'] = not item['flags']['present_in_current_review']
    elif which == 'wrong_history_count':
        item['observations'].insert(0, {'transition': 'not_in_this_review', 'present': False,
                                        'assignment_status': None, 'feedback_state': None})
    elif which == 'incorrect_step_population':
        item['allowed_review_steps'] = ['review_new_current_action']
    elif which == 'missing_item':
        packet['items'].pop(0)
    elif which == 'empty_items':
        packet['items'] = []
    raw = ws.json_bytes(packet)
    if which == 'noncanonical':
        raw += b' '
    elif which == 'duplicate_key':
        raw = b'{"format":"duplicate",' + raw[1:]
    path = tmp_path / 'modified.json'
    collector.save(path, raw)
    with pytest.raises(ValueError):
        exchange.read_packet(path, collector.sha(raw))


@pytest.mark.parametrize('name', exchange.PROMPT_FILES)
def test_prompt_tamper_refused(standalone, tmp_path, name):
    path, pin, _, _ = standalone
    digest = exchange.preview_prompt(path, pin, confirmed=True)[exchange.PROMPT_PIN]
    target = tmp_path / 'prompt'
    exchange.export_prompt(path, pin, target, digest, confirmed=True)
    damaged = target / name
    damaged.write_bytes(damaged.read_bytes() + b' ')
    with pytest.raises(ValueError):
        exchange.verify_prompt(path, pin, target, digest, confirmed=True)


@pytest.mark.parametrize('name', exchange.RETURN_FILES)
def test_return_tamper_refused(standalone, tmp_path, name):
    path, pin, _, returned = standalone
    original = tmp_path / 'provider.json'
    collector.save(original, ws.json_bytes(returned))
    common = (path, pin, original, collector.sha(original.read_bytes()))
    digest = exchange.preview_return(*common, confirmed=True)[exchange.RETURN_PIN]
    target = tmp_path / 'return'
    exchange.export_return(*common, target, digest, confirmed=True)
    damaged = target / name
    damaged.write_bytes(damaged.read_bytes() + b' ')
    with pytest.raises(ValueError):
        exchange.verify_return(*common, target, digest, confirmed=True)


def test_reject_wrong_pins_overlap_and_unconfirmed(standalone, tmp_path):
    path, pin, _, returned = standalone
    with pytest.raises(ValueError):
        exchange.preview_prompt(path, '0'*64, confirmed=True)
    with pytest.raises(ValueError):
        exchange.preview_prompt(path, pin)
    digest = exchange.preview_prompt(path, pin, confirmed=True)[exchange.PROMPT_PIN]
    with pytest.raises(ValueError):
        exchange.export_prompt(path, pin, path.parent, digest, confirmed=True)
    target = tmp_path / 'no-output'
    with pytest.raises(ValueError):
        exchange.export_prompt(path, pin, target, '0'*64, confirmed=True)
    assert not target.exists()
    original = tmp_path / 'provider.json'
    collector.save(original, ws.json_bytes(returned))
    with pytest.raises(ValueError):
        exchange.preview_return(path, pin, original, '0'*64, confirmed=True)


@pytest.mark.parametrize('which', ['new_step', 'missing', 'wrong_packet', 'duplicate_key', 'markdown'])
def test_response_refuses_invalid_untrusted_provider_data(standalone, tmp_path, which):
    path, pin, _, returned = standalone
    if which == 'new_step':
        returned['items'][0]['suggested_step'] = 'execute'
    elif which == 'missing':
        returned['items'].pop()
    elif which == 'wrong_packet':
        returned['packet_sha256'] = '0'*64
    raw = ws.json_bytes(returned)
    if which == 'duplicate_key':
        raw = b'{"format":"duplicate",' + raw[1:]
    elif which == 'markdown':
        raw = b'```json\n' + raw + b'\n```'
    original = tmp_path / 'provider.json'
    collector.save(original, raw)
    with pytest.raises(ValueError):
        exchange.preview_return(path, pin, original, collector.sha(raw), confirmed=True)
