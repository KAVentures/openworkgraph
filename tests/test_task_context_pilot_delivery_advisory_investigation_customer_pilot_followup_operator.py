"""Focused regressions for exact retained follow-up and human review custody."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator import (
    pair, change_observation, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def history(tmp_path):
    roots = pair(tmp_path)
    return save(tmp_path / 'history-index.json', historyop.specification(roots)), roots


@pytest.fixture
def followup_input(history):
    args, roots = history
    return args, op.preview(*args, confirmed=True)


def test_inventory_export_and_verify(followup_input, tmp_path, capsys):
    args, value = followup_input
    expected = value[followup.PIN]
    target = tmp_path / 'followup.json'
    assert followup.validate(value, expected) == value
    assert op.retain(*args, target, expected, confirmed=True) == value
    assert op.retain(*args, target, expected, verify=True, confirmed=True) == value
    assert value['item_count'] > 0
    assert value['item_count'] == sum(value['item_counts_by_kind'].values())
    assert value['item_count'] == sum(value['item_counts_by_priority'].values())
    assert value['original_history_recomputed']
    assert not value['original_gates_overridden']
    assert not value['execution_authorized']
    assert str(tmp_path).encode() not in target.read_bytes()
    assert cli.main(['customer-pilot-followup', 'preview', '--index', str(args[0]),
                     '--index-sha256', args[1], '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == expected


def test_original_adverse_item_persists_even_after_favorable_declaration(history):
    _, roots = history
    first, second = [historyop._load(*row) for row in roots]
    metric = 'either_critical_failure_declared'
    change_observation(first, 0, metric, True)
    change_observation(second, 0, metric, False)
    value = followup.project([first, second])
    ident = first['acceptance']['occurrences'][0]['occurrence_id']
    row = next(item for item in value['items'] if item['kind'] == 'historical_adverse'
               and item['subject']['occurrence_id'] == ident and item['subject']['criterion'] == metric)
    assert row['priority'] == 'critical_safety_review'
    assert row['detail']['current_disposition'] == 'favorable'
    assert row['detail']['original_adverse_snapshot_ordinals'] == [1]
    assert row['detail']['adverse_no_longer_declared_requires_review']
    assert not row['original_gate_resolution_authorized']


@pytest.mark.parametrize('which', ['pin', 'count', 'order', 'duplicate', 'authority', 'item_id', 'summary'])
def test_resigned_invalid_inventory_refused(followup_input, which):
    _, value = followup_input
    value = deepcopy(value)
    if which == 'pin':
        with pytest.raises(ValueError):
            followup.validate(value, '0' * 64)
        return
    if which == 'count':
        value['item_count'] += 1
    elif which == 'order':
        value['items'].reverse()
    elif which == 'duplicate':
        value['items'][1] = deepcopy(value['items'][0])
    elif which == 'authority':
        value['items'][0]['original_gate_resolution_authorized'] = True
    elif which == 'item_id':
        value['items'][0]['item_id'] = '0' * 64
    else:
        value['item_counts_by_priority'][followup.PRIORITIES[0]] += 1
    reseal(value, followup.PIN)
    with pytest.raises(ValueError):
        followup.validate(value, value[followup.PIN])


def declared(value, root):
    template = review.template(value, value[followup.PIN])
    note = root / 'review-note.txt'
    note.write_bytes(b'Private note; original outcome is not established.')
    note.chmod(0o600)
    pin = sha256(note.read_bytes()).hexdigest()
    template['rows'][0].update(state='review_submitted', owner_label='owner', reviewer_label='reviewer',
                               due_date='2026-01-03', review_date='2026-01-04', note_bytes_sha256=pin)
    template['rows'][1].update(state='assigned', owner_label='owner', reviewer_label='reviewer',
                               due_date='2026-01-03')
    paths = {'format': op.NOTE_SPEC, 'notes': [{'note_bytes_sha256': pin, 'path': str(note)}]}
    return template, paths, note


def review_args(followup_input, tmp_path):
    args, value = followup_input
    template, paths, note = declared(value, tmp_path)
    declaration = save(tmp_path / 'declaration.json', template)
    note_index = save(tmp_path / 'note-index.json', paths)
    return (*args, value[followup.PIN], *declaration, *note_index, '2026-01-05'), note


def test_exact_review_round_trip(followup_input, tmp_path):
    args, note = review_args(followup_input, tmp_path)
    result = op.review_preview(*args, confirmed=True)
    target = tmp_path / 'review.json'
    expected = result[review.PIN]
    assert op.retain_review(*args, target=target, expected=expected, confirmed=True) == result
    assert op.retain_review(*args, target=target, expected=expected, verify=True, confirmed=True) == result
    assert result['state_counts']['review_submitted'] == 1
    assert result['state_counts']['assigned'] == 1
    assert result['past_declared_due_count'] == 1
    assert result['items'][0]['due_state'] == 'declared_review_after_due'
    assert result['items'][1]['due_state'] == 'past_declared_due'
    assert result['note_count'] == 1
    assert result['note_bytes_total'] == len(note.read_bytes())
    assert note.read_bytes() not in target.read_bytes()
    assert str(tmp_path).encode() not in target.read_bytes()
    assert not result['original_gate_resolved']
    assert not result['reviewer_identity_authenticated']


@pytest.mark.parametrize('which', ['note', 'declaration', 'index', 'wrong_followup', 'nested_output', 'no_confirmation'])
def test_local_source_mutation_or_boundary_refused(followup_input, tmp_path, which):
    args, note = review_args(followup_input, tmp_path)
    args = list(args)
    result = op.review_preview(*args, confirmed=True)
    target = tmp_path / 'review.json'
    confirmed = True
    if which == 'note':
        note.write_bytes(note.read_bytes() + b'!')
    elif which == 'declaration':
        args[3].write_bytes(args[3].read_bytes() + b' ')
    elif which == 'index':
        args[5].write_bytes(args[5].read_bytes() + b' ')
    elif which == 'wrong_followup':
        args[2] = '0' * 64
    elif which == 'nested_output':
        target = note
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain_review(*args, target=target, expected=result[review.PIN], confirmed=confirmed)


@pytest.mark.parametrize('which', ['same_reviewer', 'missing_item', 'wrong_order', 'unassigned_note',
                                   'assigned_note', 'invalid_date', 'duplicate_note', 'future_review'])
def test_invalid_human_declarations_fail_closed(followup_input, tmp_path, which):
    _, value = followup_input
    template, paths, note = declared(value, tmp_path)
    first, second = template['rows'][:2]
    inventory = {first['note_bytes_sha256']: len(note.read_bytes())}
    if which == 'same_reviewer':
        first['reviewer_label'] = 'OWNER'
    elif which == 'missing_item':
        template['rows'].pop()
    elif which == 'wrong_order':
        template['rows'].reverse()
    elif which == 'unassigned_note':
        first['state'] = 'unassigned'
    elif which == 'assigned_note':
        first['state'] = 'assigned'
    elif which == 'invalid_date':
        first['due_date'] = '2026-02-31'
    elif which == 'duplicate_note':
        second.update(state='review_submitted', review_date=first['review_date'],
                      note_bytes_sha256=first['note_bytes_sha256'])
    else:
        first['review_date'] = '2026-01-06'
    with pytest.raises(ValueError):
        review.project(value, value[followup.PIN], template, review.digest(template),
                       inventory, '2026-01-05')


def test_empty_note_inventory_and_explicit_unassigned_items(followup_input):
    _, value = followup_input
    template = review.template(value, value[followup.PIN])
    result = review.project(value, value[followup.PIN], template, review.digest(template), {}, '2026-01-01')
    assert result['state_counts']['unassigned'] == value['item_count']
    assert result['note_count'] == 0
    assert all(row['original_item_remains_in_inventory'] for row in result['items'])
