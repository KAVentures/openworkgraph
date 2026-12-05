"""Exact append-only inventory changes never transfer earlier review authority."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_revision as revision
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_revision_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator import (
    pair, change_observation, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator import make
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def extended(tmp_path):
    roots = pair(tmp_path)
    parent = tmp_path / 'third'
    parent.mkdir(mode=0o700)
    root, receipt, args, sources = make(parent, True)
    args[0].unlink()
    for item in sources.values():
        if item is not None:
            Path(item['path']).unlink()
    roots.append((root, receipt[package.PIN]))
    earlier = save(tmp_path / 'earlier-index.json', historyop.specification(roots[:2]))
    later = save(tmp_path / 'later-index.json', historyop.specification(roots))
    before = source.preview(*earlier, confirmed=True)
    after = source.preview(*later, confirmed=True)
    return (*earlier, *later, before[followup.PIN], after[followup.PIN]), roots, before, after


def test_exact_append_only_inventory_round_trip(extended, tmp_path, capsys):
    args, roots, before, after = extended
    result = op.preview(*args, confirmed=True)
    target = tmp_path / 'revision.json'
    expected = result[revision.PIN]
    assert revision.validate(result, expected) == result
    assert op.retain(*args, target=target, expected=expected, confirmed=True) == result
    assert op.retain(*args, target=target, expected=expected, verify=True, confirmed=True) == result
    assert result['earlier_snapshot_count'] == 2
    assert result['later_snapshot_count'] == 3
    assert result['appended_package_sha256s'] == [roots[-1][1]]
    assert result['earlier_item_count'] == before['item_count']
    assert result['later_item_count'] == after['item_count']
    assert result['exact_earlier_history_prefix_checked']
    assert not result['original_review_transferred']
    assert not result['original_gate_resolved']
    assert str(tmp_path).encode() not in target.read_bytes()
    assert cli.main(['customer-pilot-followup-revision', 'preview',
                     '--earlier-index', str(args[0]), '--earlier-index-sha256', args[1],
                     '--later-index', str(args[2]), '--later-index-sha256', args[3],
                     '--earlier-followup-sha256', args[4], '--later-followup-sha256', args[5],
                     '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == expected


def test_exact_subject_mapping_preserves_historical_adverse(extended):
    _, roots, _, _ = extended
    inputs = [historyop._load(*row) for row in roots]
    metric = 'either_critical_failure_declared'
    change_observation(inputs[0], 0, metric, True)
    change_observation(inputs[1], 0, metric, None)
    change_observation(inputs[2], 0, metric, False)
    result = revision.project(inputs[:2], inputs)
    ident = inputs[0]['acceptance']['occurrences'][0]['occurrence_id']
    subject = [row for row in result['rows'] if row['subject'].get('occurrence_id') == ident
               and row['subject'].get('criterion') == metric]
    adverse = next(row for row in subject if row['kind'] == 'historical_adverse')
    missing = next(row for row in subject if row['kind'] == 'current_unknown')
    assert adverse['earlier_detail']['original_adverse_snapshot_ordinals'] == [1]
    assert adverse['later_detail']['original_adverse_snapshot_ordinals'] == [1]
    assert adverse['later_detail']['current_disposition'] == 'favorable'
    assert adverse['earlier_item_id'] != adverse['later_item_id']
    assert adverse['state'] == 'retained_changed_detail'
    assert missing['state'] == 'earlier_only'
    assert missing['earlier_only_requires_explicit_review']
    assert not any(row['earlier_review_transferred'] or row['original_gate_resolved'] for row in subject)


def test_later_adverse_occurrence_is_new_exact_subject(extended):
    _, roots, _, _ = extended
    inputs = [historyop._load(*row) for row in roots]
    metric = 'either_critical_failure_declared'
    for value, state in zip(inputs, (False, False, True)):
        change_observation(value, 0, metric, state)
    result = revision.project(inputs[:2], inputs)
    ident = inputs[0]['acceptance']['occurrences'][0]['occurrence_id']
    row = next(row for row in result['rows'] if row['kind'] == 'historical_adverse'
               and row['subject']['occurrence_id'] == ident and row['subject']['criterion'] == metric)
    assert row['state'] == 'later_only'
    assert row['earlier_item_id'] is None
    assert row['later_detail']['original_adverse_snapshot_ordinals'] == [3]


@pytest.mark.parametrize('which', ['reordered', 'replaced', 'same', 'truncated', 'changed_prefix'])
def test_nonextension_refused(extended, which):
    _, roots, _, _ = extended
    inputs = [historyop._load(*row) for row in roots]
    earlier = inputs[:2]
    later = list(inputs)
    if which == 'reordered':
        later = [inputs[1], inputs[0], inputs[2]]
    elif which == 'replaced':
        later = [inputs[0], inputs[2], inputs[1]]
    elif which == 'same':
        later = inputs[:2]
    elif which == 'truncated':
        later = inputs[:1]
    else:
        earlier = deepcopy(earlier)
        earlier[0]['acceptance']['occurrences'][0]['criteria_values'][acceptance.METRICS[0]] = False
        # Force a different exact prefix regardless of the initial state.
        earlier[0]['package_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        revision.project(earlier, later)


@pytest.mark.parametrize('which', ['pin', 'count', 'authority', 'subject', 'order',
                                   'gate_delta', 'appended', 'missing_item'])
def test_resigned_invalid_revision_refused(extended, which):
    args, _, _, _ = extended
    result = op.preview(*args, confirmed=True)
    if which == 'pin':
        with pytest.raises(ValueError):
            revision.validate(result, '0' * 64)
        return
    if which == 'count':
        result['earlier_item_count'] += 1
    elif which == 'authority':
        result['rows'][0]['earlier_review_transferred'] = True
    elif which == 'subject':
        result['rows'][0]['subject_sha256'] = '0' * 64
    elif which == 'order':
        result['rows'].reverse()
    elif which == 'gate_delta':
        result['gate_state_count_deltas'][0]['declared_count_delta'] += 1
    elif which == 'appended':
        result['appended_package_sha256s'] = []
    else:
        result['rows'][0]['earlier_item_id'] = None
        result['rows'][0]['later_item_id'] = None
    reseal(result, revision.PIN)
    with pytest.raises(ValueError):
        revision.validate(result, result[revision.PIN])


@pytest.mark.parametrize('which', ['earlier_index', 'later_index', 'package', 'followup_pin', 'output_alias',
                                   'missing_confirmation', 'changed_output'])
def test_exact_sources_and_exclusive_output(extended, tmp_path, which):
    args, roots, _, _ = extended
    result = op.preview(*args, confirmed=True)
    args = list(args)
    target = tmp_path / 'revision.json'
    confirmed = True
    verify = False
    if which == 'earlier_index':
        args[0].write_bytes(args[0].read_bytes() + b' ')
    elif which == 'later_index':
        args[2].write_bytes(args[2].read_bytes() + b' ')
    elif which == 'package':
        path = roots[2][0] / package.HTML
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'followup_pin':
        args[4] = '0' * 64
    elif which == 'output_alias':
        target = roots[2][0] / 'review-output.json'
    elif which == 'changed_output':
        op.retain(*args, target=target, expected=result[revision.PIN], confirmed=True)
        target.write_bytes(target.read_bytes() + b' ')
        verify = True
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain(*args, target=target, expected=result[revision.PIN], verify=verify, confirmed=confirmed)
