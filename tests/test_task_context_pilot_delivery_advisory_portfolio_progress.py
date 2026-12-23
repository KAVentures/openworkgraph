"""Immutable portfolio updates preserve existing packet custody and history."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_portfolio_progress as progress
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_portfolio import planned, progressed, revised
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def advance_export(planned, tmp_path):
    common, value = planned
    target = tmp_path / 'packet'
    planner.export_packet(*common[:6], 2, target, confirmed=True)
    patch_path = tmp_path / 'progress-patch.json'
    patch = progress.patch_template(*common, [2], patch_path, confirmed=True)
    replacement = copy.deepcopy(value['packets'][1])
    replacement.update(state='exported', packet_dir=str(target.resolve()))
    patch['changes'][0]['replacement'] = replacement
    return (*common, patch_path, pin(patch_path, patch)), patch


def test_export_advances_one_packet(advance_export, tmp_path):
    common, patch = advance_export
    old = common[6].read_bytes()
    receipt = progress.preview(*common, confirmed=True)
    target = tmp_path / 'progress'
    progress.export(*common, target, receipt[progress.PIN], confirmed=True)
    assert progress.verify(*common, target, receipt[progress.PIN], confirmed=True) == receipt
    assert common[6].read_bytes() == old
    assert receipt['changed_packet_count'] == 1
    assert receipt['previous_action_state_counts']['planned_not_exported'] == 3
    assert receipt['current_action_state_counts']['packet_exported'] == 1
    assert receipt['current_action_state_counts']['planned_not_exported'] == 2
    new_index = target / progress.FILES[0]
    assert ws.load_json(new_index)['packets'][0] == ws.load_json(common[6])['packets'][0]
    args = (*common[:6], new_index, receipt['revised_index_bytes_sha256'])
    current = portfolio.preview(*args, confirmed=True)
    assert current['advisory_portfolio_sha256'] == receipt['current_portfolio_sha256']
    assert receipt['retained_base_required'] and not receipt['execution_authorized']


def test_unfinished_patch_refused(planned, tmp_path):
    common, _ = planned
    target = tmp_path / 'patch.json'
    value = progress.patch_template(*common, [1], target, confirmed=True)
    assert value['changes'][0]['replacement'] is None
    with pytest.raises(ValueError):
        progress.preview(*common, target, collector.sha(target.read_bytes()), confirmed=True)


@pytest.mark.parametrize('which', ['wrong_pin', 'wrong_plan', 'wrong_base', 'wrong_row',
                                  'bad_state', 'bad_number', 'boolean_number', 'empty',
                                  'duplicate', 'missing_dir', 'unrelated_dir', 'extra_field',
                                  'noncanonical', 'no_change'])
def test_bad_patch_refused(advance_export, which):
    common, value = advance_export
    row = value['changes'][0]
    if which == 'wrong_pin':
        digest = '0'*64
    elif which == 'wrong_plan':
        value['plan_sha256'] = '0'*64
    elif which == 'wrong_base':
        value['base_index_bytes_sha256'] = '0'*64
    elif which == 'wrong_row':
        row['expected_row_sha256'] = '0'*64
    elif which == 'bad_state':
        row['replacement']['state'] = 'approved'
    elif which == 'bad_number':
        row['replacement']['packet_number'] = 1
    elif which == 'boolean_number':
        row['packet_number'] = True
    elif which == 'empty':
        value['changes'] = []
    elif which == 'duplicate':
        value['changes'].append(copy.deepcopy(row))
    elif which == 'missing_dir':
        row['replacement']['packet_dir'] = None
    elif which == 'unrelated_dir':
        row['replacement']['packet_dir'] = str(common[2].resolve())
    elif which == 'extra_field':
        row['approved'] = True
    elif which == 'no_change':
        row['replacement'] = ws.load_json(common[6])['packets'][1]
    else:
        common[-2].write_bytes(common[-2].read_bytes() + b' ')
        digest = collector.sha(common[-2].read_bytes())
    if which not in ('wrong_pin', 'noncanonical'):
        digest = pin(common[-2], value)
    with pytest.raises((ValueError, TypeError, OSError)):
        progress.preview(*common[:-1], digest, confirmed=True)


def test_review_cannot_regress_to_exported(progressed, tmp_path):
    common, value, _ = progressed
    patch_path = tmp_path / 'patch.json'
    patch = progress.patch_template(*common, [1], patch_path, confirmed=True)
    row = copy.deepcopy(value['packets'][0])
    row.update(state='exported', review_descriptor=None, review_descriptor_sha256=None)
    patch['changes'][0]['replacement'] = row
    with pytest.raises(ValueError):
        progress.preview(*common, patch_path, pin(patch_path, patch), confirmed=True)


def test_exported_custody_cannot_be_replaced(progressed, tmp_path):
    common, value, _ = progressed
    patch_path = tmp_path / 'patch.json'
    patch = progress.patch_template(*common, [2], patch_path, confirmed=True)
    row = copy.deepcopy(value['packets'][1])
    row['packet_dir'] = value['packets'][0]['packet_dir']
    patch['changes'][0]['replacement'] = row
    with pytest.raises(ValueError):
        progress.preview(*common, patch_path, pin(patch_path, patch), confirmed=True)


def test_review_update_preserves_withdrawal_chain(revised, tmp_path):
    common, value, _, _ = revised
    current = copy.deepcopy(value['packets'][0])
    prior = copy.deepcopy(current)
    original_descriptor = tmp_path / 'review-descriptor.json'
    from evals import task_context_pilot_delivery_advisory_registration as registration
    prior.update(review_descriptor=str(original_descriptor.resolve()),
                 review_descriptor_sha256=ws.load_json(original_descriptor)[registration.PIN],
                 revision_chain=None)
    before = copy.deepcopy(value)
    before['packets'][0] = prior
    index = tmp_path / 'before.json'
    collector.save(index, ws.json_bytes(before))
    args = (*common[:6], index, collector.sha(index.read_bytes()))
    path = tmp_path / 'patch.json'
    patch = progress.patch_template(*args, [1], path, confirmed=True)
    patch['changes'][0]['replacement'] = current
    patch_pin = pin(path, patch)
    receipt = progress.preview(*args, path, patch_pin, confirmed=True)
    assert receipt['previous_action_state_counts']['human_review_declared'] == 1
    assert receipt['current_action_state_counts']['human_review_declared'] == 0
    assert receipt['transitions'][0]['new_chain_state'] == 'verified_declared_chain'
    # Removing the chain while changing the declaration must be refused.
    current['revision_chain'] = None
    with pytest.raises(ValueError):
        progress.preview(*args, path, pin(path, patch), confirmed=True)


def test_previously_retained_chain_cannot_be_dropped(revised, tmp_path):
    common, value, _, _ = revised
    path = tmp_path / 'patch.json'
    patch = progress.patch_template(*common, [1], path, confirmed=True)
    row = copy.deepcopy(value['packets'][0])
    row['revision_chain'] = None
    patch['changes'][0]['replacement'] = row
    with pytest.raises(ValueError):
        progress.preview(*common, path, pin(path, patch), confirmed=True)


@pytest.mark.parametrize('name', progress.FILES)
def test_saved_progress_tamper_refused(advance_export, tmp_path, name):
    common, _ = advance_export
    receipt = progress.preview(*common, confirmed=True)
    target = tmp_path / 'progress'
    progress.export(*common, target, receipt[progress.PIN], confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        progress.verify(*common, target, receipt[progress.PIN], confirmed=True)


def test_wrong_preview_and_overlap(advance_export, tmp_path):
    common, patch = advance_export
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        progress.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = progress.preview(*common, confirmed=True)[progress.PIN]
    with pytest.raises(ValueError):
        progress.export(*common, Path(patch['changes'][0]['replacement']['packet_dir']) / 'nested',
                        digest, confirmed=True)
    with pytest.raises(ValueError):
        progress.preview(*common)


@pytest.mark.parametrize('numbers', [[], [0], [3], [True], [1, 1]])
def test_invalid_packet_selection(planned, tmp_path, numbers):
    common, _ = planned
    with pytest.raises(ValueError):
        progress.patch_template(*common, numbers, tmp_path / 'bad.json', confirmed=True)


def test_cli_round_trip(advance_export, tmp_path, capsys):
    common, _ = advance_export
    paths, pins, source, source_pin, plan, plan_pin, index, index_pin, patch, patch_pin = common
    flags = ['--source', str(source), '--source-sha256', source_pin, '--plan', str(plan),
             '--plan-sha256', plan_pin, '--index', str(index), '--index-sha256', index_pin,
             '--patch', str(patch), '--patch-sha256', patch_pin, '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert progress.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'progress'), '--bundle-sha256', digest])
    assert progress.main(['export', *flags]) == 0
    assert progress.main(['verify', *flags]) == 0
