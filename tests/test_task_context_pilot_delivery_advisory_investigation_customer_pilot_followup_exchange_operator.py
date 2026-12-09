"""Reviewer-scoped local packet selection, disclosure and exact custody."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def assigned(followup_input, tmp_path):
    args, value = followup_input
    expected = value[followup.PIN]
    declaration = review.template(value, expected)
    for i, label in enumerate(('reviewer-a', 'reviewer-b', 'reviewer-a', 'reviewer-c')):
        declaration['rows'][i].update(state='assigned', owner_label='owner-private',
                                      reviewer_label=label, due_date='2026-01-06')
    note = tmp_path / 'original-note.txt'
    note.write_bytes(b'Original review note remains private.')
    note.chmod(0o600)
    note_pin = sha256(note.read_bytes()).hexdigest()
    declaration['rows'][4].update(state='disputed', owner_label='owner-private',
                                  reviewer_label='reviewer-a', due_date='2026-01-06',
                                  review_date='2026-01-04', note_bytes_sha256=note_pin)
    declaration_args = save(tmp_path / 'assigned.json', declaration)
    notes = {'format': source.NOTE_SPEC, 'notes': [{'note_bytes_sha256': note_pin, 'path': str(note)}]}
    note_args = save(tmp_path / 'base-notes.json', notes)
    review_args = (*declaration_args, *note_args, '2026-01-05')
    base = source.review_preview(*args, expected, *review_args, confirmed=True)
    return (*args, expected, (*review_args, base[review.PIN])), value, base, note


@pytest.fixture
def selection(assigned, tmp_path):
    args, value, base, note = assigned
    selected = [row['item_id'] for row in value['items'][:3]]
    declared, receipt = op.selection_preview(*args, 'exchange-a', 'exact_subject_and_detail',
                                            selected, confirmed=True)
    path, pin = save(tmp_path / 'selection.json', declared)
    assert receipt['selection_bytes_sha256'] == pin
    return (*args, path, pin), value, base, note, declared


@pytest.mark.parametrize('mode', exchange.MODES)
def test_explicit_reviewer_partition_and_disclosure(assigned, mode):
    args, value, base, note = assigned
    selected = [row['item_id'] for row in value['items'][:3]]
    declared, summary = op.selection_preview(*args, 'exchange-a', mode, selected, confirmed=True)
    result = exchange.project(value, value[followup.PIN], base, base[review.PIN],
                              declared, exchange.digest(declared))
    assert summary['selected_item_count'] == 3
    assert summary['assigned_inventory_count'] == 4
    assert summary['unselected_assigned_item_count'] == 1
    assert len(result['packets']) == 2
    first, second = result['packets']
    assert first['reviewer_label'] == 'reviewer-a'
    assert second['reviewer_label'] == 'reviewer-b'
    assert first['item_count'] == 2 and second['item_count'] == 1
    assert not first['access_authorized']
    assert not first['external_distribution_authorized']
    assert b'reviewer-b' not in exchange.canonical(first)
    assert b'owner-private' not in exchange.canonical(first)
    assert note.read_bytes() not in exchange.canonical(first)
    assert all(ident.encode() not in exchange.canonical(first) for ident in selected)
    assert all((row['subject'] is None) is (mode == 'category_only') for row in first['items'])
    assert all((row['detail'] is None) is (mode == 'category_only') for row in first['items'])
    assert all(exchange.validate_packet(p, p[exchange.PIN]) == p for p in result['packets'])


@pytest.mark.parametrize('which', ['empty', 'duplicate', 'reversed', 'unassigned',
                                   'submitted', 'wrong_id', 'wrong_mode', 'wrong_base'])
def test_invalid_selection_refused(assigned, which):
    _, value, base, _ = assigned
    ids = [row['item_id'] for row in value['items'][:3]]
    mode = exchange.MODES[0]
    pin = base[review.PIN]
    if which == 'empty':
        ids = []
    elif which == 'duplicate':
        ids.append(ids[-1])
    elif which == 'reversed':
        ids.reverse()
    elif which == 'unassigned':
        ids = [value['items'][5]['item_id']]
    elif which == 'submitted':
        ids = [value['items'][4]['item_id']]
    elif which == 'wrong_id':
        ids = ['0' * 64]
    elif which == 'wrong_mode':
        mode = 'all_sources'
    else:
        pin = '0' * 64
    with pytest.raises(ValueError):
        exchange.specification(value, value[followup.PIN], base, pin, 'exchange-a', mode, ids)


def test_declared_reviewer_case_collision_refused(assigned):
    _, value, base, _ = assigned
    template = {'format': review.SPEC, 'followup_sha256': value[followup.PIN],
                'rows': [deepcopy(row['declaration']) for row in base['items']]}
    template['rows'][1]['reviewer_label'] = 'REVIEWER-A'
    notes = {row['declaration']['note_bytes_sha256']: row['retained_note_byte_count']
             for row in base['items'] if row['declaration']['state'] in review.SUBMITTED}
    base = review.project(value, value[followup.PIN], template, review.digest(template), notes, '2026-01-05')
    selected = [row['item_id'] for row in value['items'][:3]]
    declared = exchange.specification(value, value[followup.PIN], base, base[review.PIN],
                                       'exchange-a', exchange.MODES[0], selected)
    with pytest.raises(ValueError):
        exchange.project(value, value[followup.PIN], base, base[review.PIN], declared, exchange.digest(declared))


@pytest.mark.parametrize('which', ['authority', 'item_authority', 'duplicate', 'count',
                                   'source', 'mode', 'date', 'hidden_detail'])
def test_resigned_invalid_packet_refused(selection, which):
    args, _, _, _, _ = selection
    packet = op.packet_preview(*args, ordinal=1, confirmed=True)
    if which == 'authority':
        packet['access_authorized'] = True
    elif which == 'item_authority':
        packet['items'][0]['original_gate_resolution_authorized'] = True
    elif which == 'duplicate':
        packet['items'][1]['review_item_id'] = packet['items'][0]['review_item_id']
    elif which == 'count':
        packet['item_count'] += 1
    elif which == 'source':
        packet['followup_sha256'] = 'invalid'
    elif which == 'mode':
        packet['disclosure_mode'] = 'all_sources'
    elif which == 'date':
        packet['items'][0]['declared_due_date'] = '2026-02-31'
    else:
        packet['disclosure_mode'] = 'category_only'
    reseal(packet, exchange.PIN)
    with pytest.raises(ValueError):
        exchange.validate_packet(packet, packet[exchange.PIN])


def test_selection_and_packet_exact_round_trip(assigned, tmp_path):
    args, value, base, _ = assigned
    ids = [row['item_id'] for row in value['items'][:3]]
    inputs = (*args, 'exchange-a', 'category_only', ids)
    selection, receipt = op.selection_preview(*inputs, confirmed=True)
    path = tmp_path / 'selection.json'
    pin = receipt['selection_bytes_sha256']
    assert op.selection_retain(*inputs, target=path, expected=pin, confirmed=True) == receipt
    assert op.selection_retain(*inputs, target=path, expected=pin, verify=True, confirmed=True) == receipt
    assert json.loads(path.read_bytes()) == selection
    full = (*args, path, pin)
    summary = op.preview(*full, confirmed=True)
    assert summary['packets'] == receipt['packets']
    for row in summary['packets']:
        ordinal = row['packet_ordinal']
        expected = row['packet_sha256']
        packet = op.packet_preview(*full, ordinal=ordinal, confirmed=True)
        target = tmp_path / ('packet-' + str(ordinal) + '.json')
        assert op.packet_retain(*full, ordinal=ordinal, target=target,
                                expected=expected, confirmed=True) == packet
        assert op.packet_retain(*full, ordinal=ordinal, target=target,
                                expected=expected, verify=True, confirmed=True) == packet
        assert op.read_packet(target, expected)[1] == packet


@pytest.mark.parametrize('which', ['selection', 'original_note', 'output_alias', 'bad_ordinal', 'wrong_pin', 'no_confirm'])
def test_original_source_and_output_boundaries(selection, tmp_path, which):
    args, _, _, note, _ = selection
    result = op.packet_preview(*args, ordinal=1, confirmed=True)
    expected = result[exchange.PIN]
    target = tmp_path / 'packet.json'
    ordinal = 1
    confirmed = True
    if which == 'selection':
        args[-2].write_bytes(args[-2].read_bytes() + b' ')
    elif which == 'original_note':
        note.write_bytes(note.read_bytes() + b'!')
    elif which == 'output_alias':
        target = note
    elif which == 'bad_ordinal':
        ordinal = 3
    elif which == 'wrong_pin':
        expected = '0' * 64
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.packet_retain(*args, ordinal=ordinal, target=target, expected=expected, confirmed=confirmed)


def flags(args):
    index, index_pin, expected, reviewed, selection, selection_pin = args
    declaration, declaration_pin, note_index, note_pin, date, review_pin = reviewed
    return ['--index', str(index), '--index-sha256', index_pin, '--followup-sha256', expected,
            '--declaration', str(declaration), '--declaration-sha256', declaration_pin,
            '--note-index', str(note_index), '--note-index-sha256', note_pin, '--inspection-date', date,
            '--review-sha256', review_pin, '--selection', str(selection), '--selection-sha256', selection_pin,
            '--confirm-local']


def test_unified_cli_packet_preview_is_pin_by_default(selection, capsys):
    args, _, _, _, _ = selection
    value = op.packet_preview(*args, ordinal=1, confirmed=True)
    assert cli.main(['customer-pilot-followup-exchange', 'packet-preview',
                     '--ordinal', '1', *flags(args)]) == 0
    assert capsys.readouterr().out.strip() == value[exchange.PIN]
