"""Advisory packets disclose categorical facts only and do not close review actions."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_delivery_registered_continuity as registered
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def prepared(registered_pair, tmp_path):
    paths, pins = registered_pair
    source = tmp_path / 'registered'
    source_pin = registered.preview(paths, pins, confirmed=True)[registered.PIN]
    registered.export(paths, pins, source, source_pin, confirmed=True)
    common = (paths, pins, source, source_pin, [2, 1])
    custody = advisory.preview(*common, confirmed=True)
    target = tmp_path / 'packet'
    advisory.export(*common, target, custody[advisory.PIN], confirmed=True)
    packet = ws.load_json(target / advisory.FILES[0])
    return common, target, custody, packet


def response(packet, custody):
    return {
        'format': advisory.RETURN, 'packet_sha256': custody['packet_sha256'],
        'items': [
            {'item': row['item'], 'review_order': len(packet['items']) - i,
             'state': 'suggest_review_step', 'suggested_step': row['allowed_review_steps'][0],
             'rationale': 'Review the explicitly retained concern.',
             'uncertainty': 'Original evidence is not included.'}
            for i, row in enumerate(packet['items'])
        ],
    }


def test_minimized_packet_and_advisory_review(prepared, tmp_path):
    common, target, custody, packet = prepared
    assert len(packet['items']) == 2
    assert custody['original_action_count'] == 3
    assert [r['original_ordinal'] for r in custody['mapping']] == [2, 1]
    raw = (target / advisory.FILES[0]).read_bytes()
    assert collector.sha(raw) == custody['packet_sha256']
    for value in (str(tmp_path), common[3], 'exact_action_payload_sha256',
                  'responsible_owner_id', 'reviewer_id', 'snapshot_id',
                  'original_action_count', 'submission_sha256', 'current_note_sha256'):
        assert value.encode() not in raw
    assert not packet['execution_authorized'] and not custody['external_distribution_authorized']
    returned = response(packet, custody)
    returned['items'][0].update(state='insufficient_context', suggested_step=None)
    source = tmp_path / 'return.json'
    collector.save(source, ws.json_bytes(returned))
    destination = tmp_path / 'review.json'
    result = advisory.review_return(*common, target, custody[advisory.PIN], source,
                                    ab.digest(returned), destination, confirmed=True)
    assert ws.load_json(destination) == result
    assert result['unselected_action_count'] == 1
    assert [r['item'] for r in result['items']] == [2, 1]
    assert result['resolved_original_action_count'] == 0
    assert not result['semantic_advice_verified'] and not result['execution_authorized']


@pytest.mark.parametrize('which', ['missing', 'duplicate', 'boolean_item', 'boolean_order',
                                  'bad_order', 'bad_step', 'extra_field', 'bad_state',
                                  'wrong_packet', 'empty_text', 'long_text', 'false_closure',
                                  'insufficient_with_step', 'control_character'])
def test_invalid_return_is_refused(prepared, which):
    _, _, custody, packet = prepared
    returned = response(packet, custody)
    first, second = returned['items']
    if which == 'missing':
        returned['items'].pop()
    elif which == 'duplicate':
        second['item'] = first['item']
    elif which == 'boolean_item':
        first['item'] = True
    elif which == 'boolean_order':
        second['review_order'] = True
    elif which == 'bad_order':
        second['review_order'] = first['review_order']
    elif which == 'bad_step':
        first['suggested_step'] = 'close_gate'
    elif which == 'extra_field':
        first['approved'] = True
    elif which == 'bad_state':
        first['state'] = 'approved'
    elif which == 'wrong_packet':
        returned['packet_sha256'] = '0'*64
    elif which == 'empty_text':
        first['rationale'] = ' '
    elif which == 'long_text':
        first['uncertainty'] = 'a'*1001
    elif which == 'false_closure':
        returned['execution_authorized'] = True
    elif which == 'insufficient_with_step':
        first['state'] = 'insufficient_context'
    else:
        first['rationale'] = 'bad\x00text'
    with pytest.raises(ValueError):
        advisory._review(packet, custody, returned, ab.digest(returned))


@pytest.mark.parametrize('ordinals', [[], [0], [True], [1, 1], [4], [-1], [1.0], list(range(1, 102))])
def test_explicit_scope_required(prepared, ordinals):
    common, _, _, _ = prepared
    with pytest.raises(ValueError):
        advisory.preview(*common[:-1], ordinals, confirmed=True)


def test_wrong_pin_or_protected_output_refused(prepared, tmp_path):
    common, _, custody, _ = prepared
    destination = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        advisory.export(*common, destination, '0'*64, confirmed=True)
    assert not destination.exists()
    with pytest.raises(ValueError):
        advisory.export(*common, common[2] / 'nested', custody[advisory.PIN], confirmed=True)
    with pytest.raises(ValueError):
        advisory.preview(*common)


@pytest.mark.parametrize('name', advisory.FILES)
def test_packet_or_custody_tampering_refused(prepared, tmp_path, name):
    common, target, custody, packet = prepared
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    returned = response(packet, custody)
    source = tmp_path / 'return.json'
    collector.save(source, ws.json_bytes(returned))
    destination = tmp_path / 'review.json'
    with pytest.raises(ValueError):
        advisory.review_return(*common, target, custody[advisory.PIN], source,
                               ab.digest(returned), destination, confirmed=True)
    assert not destination.exists()


def test_original_bundle_tampering_refused(prepared):
    common, _, _, _ = prepared
    path = common[2] / 'continuity.json'
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        advisory.preview(*common, confirmed=True)
