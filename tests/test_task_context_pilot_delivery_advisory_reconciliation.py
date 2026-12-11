"""The complete original action population remains visible after advisory review."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_human_review as human_review
from evals import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_human_review import human, declare, pin
from test_task_context_pilot_delivery_advisory_history import retained
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def reconciled(human, prepared, tmp_path):
    common, note = declare(human, tmp_path)
    review_pin = human_review.preview(*common, confirmed=True)[human_review.PIN]
    target = tmp_path / 'human-review'
    human_review.export(*common, target, review_pin, confirmed=True)
    original, packet_dir, custody, _ = prepared
    paths, pins, source, source_pin, ordinals = original
    row = {
        'packet_id': 'selected-advice', 'ordinals': ordinals,
        'packet_dir': str(packet_dir.resolve()), 'custody_sha256': custody['advisory_custody_sha256'],
        'history_index': str(common[2].resolve()), 'history_index_sha256': common[3],
        'history_bundle': str(common[4].resolve()), 'history_bundle_sha256': common[5],
        'human_template': str(common[6].resolve()), 'human_template_sha256': common[7],
        'human_declaration': str(common[8].resolve()), 'human_declaration_sha256': common[9],
        'human_bundle': str(target.resolve()), 'human_bundle_sha256': review_pin,
    }
    value = {'format': reconciliation.INDEX, 'registered_continuity_bundle_sha256': source_pin,
             'packets': [row]}
    index = tmp_path / 'reconciliation-index.json'
    collector.save(index, ws.json_bytes(value))
    return (paths, pins, source, source_pin, index, collector.sha(index.read_bytes())), value


def test_reconcile_selected_and_unselected_actions(reconciled, tmp_path):
    common, _ = reconciled
    digest = reconciliation.preview(*common, confirmed=True)[reconciliation.PIN]
    target = tmp_path / 'reconciliation'
    reconciliation.export(*common, target, digest, confirmed=True)
    assert reconciliation.verify(*common, target, digest, confirmed=True)[reconciliation.PIN] == digest
    report = ws.load_json(target / reconciliation.FILES[0])
    assert report['original_action_count'] == 3
    assert report['selected_original_action_count'] == 2
    assert report['selected_observation_count'] == 2
    assert report['coverage_state_counts'] == {'not_selected': 1, 'selected_pending_only': 1,
                                             'selected_partly_reviewed': 0,
                                             'selected_all_declared_reviewed': 1}
    assert [row['ordinal'] for row in report['actions']] == [1, 2, 3]
    assert report['actions'][1]['observations'][0]['human_review']['state'] == 'investigate_listed_step'
    assert report['actions'][2]['observations'] == []
    assert not report['execution_authorized'] and report['resolved_original_action_count'] == 0
    assert all(not row['original_action_resolved'] for row in report['actions'])
    html = (target / reconciliation.FILES[1]).read_bytes()
    assert b'declared-person' not in html and b'selected-advice' not in html


@pytest.mark.parametrize('which', ['wrong_pin', 'wrong_source', 'wrong_custody', 'wrong_review_pin',
                                  'bad_packet_id', 'duplicate_packet', 'bad_ordinal',
                                  'reordered_selection', 'extra_field', 'bad_path', 'empty',
                                  'boolean_ordinal', 'too_many'])
def test_bad_reconciliation_declaration(reconciled, which):
    common, value = reconciled
    row = value['packets'][0]
    if which == 'wrong_pin':
        digest = '0'*64
    elif which == 'wrong_source':
        value['registered_continuity_bundle_sha256'] = '0'*64
    elif which == 'wrong_custody':
        row['custody_sha256'] = '0'*64
    elif which == 'wrong_review_pin':
        row['human_bundle_sha256'] = '0'*64
    elif which == 'bad_packet_id':
        row['packet_id'] = '../other'
    elif which == 'duplicate_packet':
        value['packets'].append(dict(row))
    elif which == 'bad_ordinal':
        row['ordinals'] = [999]
    elif which == 'reordered_selection':
        row['ordinals'] = list(reversed(row['ordinals']))
    elif which == 'extra_field':
        row['approved'] = True
    elif which == 'bad_path':
        row['history_bundle'] = 'relative'
    elif which == 'empty':
        value['packets'] = []
    elif which == 'boolean_ordinal':
        row['ordinals'] = [True]
    else:
        value['packets'] *= 13
    if which != 'wrong_pin':
        digest = pin(common[4], value)
    with pytest.raises(ValueError):
        reconciliation.preview(*common[:-1], digest, confirmed=True)


@pytest.mark.parametrize('name', reconciliation.FILES)
def test_saved_reconciliation_tampering(reconciled, tmp_path, name):
    common, _ = reconciled
    digest = reconciliation.preview(*common, confirmed=True)[reconciliation.PIN]
    target = tmp_path / 'reconciliation'
    reconciliation.export(*common, target, digest, confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        reconciliation.verify(*common, target, digest, confirmed=True)


@pytest.mark.parametrize('key,name', [('packet_dir', 'private-custody.json'),
                                      ('human_bundle', 'human-review.json'),
                                      ('history_bundle', 'history.json')])
def test_original_bundle_tampering(reconciled, key, name):
    common, value = reconciled
    path = Path(value['packets'][0][key]) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        reconciliation.preview(*common, confirmed=True)


def test_wrong_preview_and_overlap(reconciled, tmp_path):
    common, value = reconciled
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        reconciliation.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = reconciliation.preview(*common, confirmed=True)[reconciliation.PIN]
    target = Path(value['packets'][0]['human_bundle']) / 'nested'
    with pytest.raises(ValueError):
        reconciliation.export(*common, target, digest, confirmed=True)
    with pytest.raises(ValueError):
        reconciliation.preview(*common)


def test_cli(reconciled, tmp_path, capsys):
    common, _ = reconciled
    paths, pins, source, source_pin, index, index_pin = common
    flags = ['--confirm-local', '--source', str(source), '--source-sha256', source_pin,
             '--index', str(index), '--index-sha256', index_pin]
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert reconciliation.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'reconciliation'), '--bundle-sha256', digest])
    assert reconciliation.main(['export', *flags]) == 0
    assert reconciliation.main(['verify', *flags]) == 0


@pytest.mark.parametrize('states,coverage,disposition', [
    ([], 'not_selected', 'no_declared_review'),
    (['pending'], 'selected_pending_only', 'no_declared_review'),
    (['pending', 'decline_advice'], 'selected_partly_reviewed', 'one_declared_review'),
    (['decline_advice'], 'selected_all_declared_reviewed', 'one_declared_review'),
    (['decline_advice', 'decline_advice'], 'selected_all_declared_reviewed', 'same_declared_disposition'),
    (['decline_advice', 'need_more_context'], 'selected_all_declared_reviewed', 'different_declared_dispositions'),
])
def test_overlapping_observations_do_not_become_votes(reconciled, states, coverage, disposition):
    common, _ = reconciled
    original = reconciliation._original(*common[:4])
    observations = [{'human_review': {'state': state, 'selected_step': None},
                     'retained_concerns': []} for state in states]
    row = reconciliation._action(original['actions'][0], observations)
    assert row['coverage_state'] == coverage
    assert row['declared_disposition_state'] == disposition
    assert row['selected_observation_count'] == len(states)
    assert not row['original_action_resolved'] and not row['execution_authorized']
