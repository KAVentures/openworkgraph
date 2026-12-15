"""Coordinator intake preserves original states and does not adopt candidate."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_return as returned
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_return_operator as returnop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import (
    assigned, selection, flags)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_return_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def package_for(args, ordinal, parent, *, state='disputed', raw=b'Independent private review note.'):
    parent.mkdir(mode=0o700)
    packet = exchangeop.packet_preview(*args, ordinal=ordinal, confirmed=True)
    path = parent / 'packet.json'
    packet_pin = packet[exchange.PIN]
    exchangeop.packet_retain(*args, ordinal=ordinal, target=path, expected=packet_pin, confirmed=True)
    result_args, _, _ = material((path, packet_pin, packet), parent, state=state, raw=raw)
    report = returnop.preview(*result_args, confirmed=True)
    root = parent / 'return-package'
    returnop.retain(*result_args, target=root, expected=report[returned.PIN], confirmed=True)
    return packet_pin, report[returned.PIN], root


@pytest.fixture
def partial(selection, tmp_path):
    args, value, base, note, declared = selection
    binding = package_for(args, 1, tmp_path / 'reviewer-a')
    index, receipt = op.index_preview(*args, [binding], confirmed=True)
    index_args = save(tmp_path / 'return-index.json', index)
    assert index_args[1] == receipt['return_index_bytes_sha256']
    return (*args, *index_args, '2026-01-07'), value, base, note, declared, binding


def test_partial_candidate_keeps_missing_pending_and_submitted_distinct(partial, tmp_path):
    args, value, base, note, _, binding = partial
    result = op.preview(*args, confirmed=True)
    root = tmp_path / 'candidate'
    assert op.retain(*args, target=root, expected=result[op.PIN], confirmed=True) == result
    assert op.retain(*args, target=root, expected=result[op.PIN], verify=True, confirmed=True) == result
    report = json.loads((root / op.REPORT).read_bytes())
    candidate = json.loads((root / op.DECLARATION).read_bytes())
    assert report['state_counts']['selected_missing_return'] == 1
    assert report['state_counts']['selected_pending'] == 1
    assert report['state_counts']['selected_submitted'] == 1
    assert report['state_counts']['unselected'] == value['item_count'] - 3
    assert report['frozen_inventory_count'] == value['item_count']
    assert not report['all_selected_packets_returned']
    assert not report['all_selected_items_submitted']
    assert candidate['rows'][0]['state'] == 'disputed'
    assert candidate['rows'][1]['state'] == 'assigned'
    assert candidate['rows'][2]['state'] == 'assigned'
    assert candidate['rows'][3] == base['items'][3]['declaration']
    assert candidate['rows'][4] == base['items'][4]['declaration']
    assert not report['candidate_adopted']
    assert not result['note_bytes_copied']
    assert not result['original_sources_modified']
    assert not result['original_gate_resolved']
    assert set(p.name for p in root.iterdir()) == set(op.LIMITS)
    assert note.read_bytes() not in (root / op.REVIEW).read_bytes()
    assert str(tmp_path).encode() not in (root / op.RECEIPT).read_bytes()
    # Candidate is usable by the original operator only when explicitly selected.
    reviewed = source.review_preview(*args[:3], root / op.DECLARATION,
                                     result['candidate_declaration_bytes_sha256'], root / op.NOTES,
                                     result['candidate_note_index_bytes_sha256'], '2026-01-07', confirmed=True)
    assert reviewed[review.PIN] == result['candidate_review_sha256']
    assert json.loads((root / op.REVIEW).read_bytes()) == reviewed
    original = source.review_preview(*args[:3], *args[3][:-1], confirmed=True)
    assert original == base


def test_all_missing_returns_do_not_manufacture_pending(selection, tmp_path):
    args, value, base, _, _ = selection
    index = op.specification(args[-1], [])
    material = (*args, *save(tmp_path / 'empty-return-index.json', index), '2026-01-07')
    result = op.preview(*material, confirmed=True)
    root = tmp_path / 'candidate'
    op.retain(*material, target=root, expected=result[op.PIN], confirmed=True)
    report = json.loads((root / op.REPORT).read_bytes())
    assert report['state_counts']['selected_missing_return'] == 3
    assert report['state_counts']['selected_pending'] == 0
    assert report['state_counts']['selected_submitted'] == 0
    assert report['new_note_count'] == 0
    assert not report['all_selected_packets_returned']
    assert report['candidate_declaration_sha256'] == base['declaration_sha256']


def test_complete_packet_return_population_can_still_have_pending_items(selection, tmp_path):
    args, _, _, _, _ = selection
    bindings = [package_for(args, 1, tmp_path / 'a'),
                package_for(args, 2, tmp_path / 'b', state='review_submitted', raw=b'Distinct second note.')]
    index = op.specification(args[-1], bindings)
    material = (*args, *save(tmp_path / 'both.json', index), '2026-01-07')
    result = op.preview(*material, confirmed=True)
    root = tmp_path / 'candidate'
    op.retain(*material, target=root, expected=result[op.PIN], confirmed=True)
    report = json.loads((root / op.REPORT).read_bytes())
    assert report['all_selected_packets_returned']
    assert not report['all_selected_items_submitted']
    assert report['state_counts']['selected_pending'] == 1
    assert report['state_counts']['selected_submitted'] == 2


@pytest.mark.parametrize('which', ['duplicate_return_note', 'original_note_reuse', 'future_date',
                                   'earlier_date', 'wrong_packet'])
def test_intake_refuses_incompatible_returns(selection, tmp_path, which):
    args, _, _, note, _ = selection
    day = '2026-01-07'
    raw = note.read_bytes() if which == 'original_note_reuse' else b'Independent private review note.'
    first = package_for(args, 1, tmp_path / 'a', raw=raw)
    bindings = [first]
    if which == 'duplicate_return_note':
        bindings.append(package_for(args, 2, tmp_path / 'b', raw=raw))
    elif which == 'future_date':
        day = '2026-01-05'
    elif which == 'earlier_date':
        day = '2026-01-04'
    elif which == 'wrong_packet':
        bindings = [('0' * 64, first[1], first[2])]
    index = op.specification(args[-1], bindings)
    material = (*args, *save(tmp_path / 'incompatible.json', index), day)
    with pytest.raises(ValueError):
        op.preview(*material, confirmed=True)


@pytest.mark.parametrize('which', ['original_note', 'return_note', 'index', 'candidate_output',
                                   'wrong_pin', 'overlap', 'no_confirmation'])
def test_intake_exact_source_and_output_boundary(partial, tmp_path, which):
    args, _, _, note, _, binding = partial
    result = op.preview(*args, confirmed=True)
    root = tmp_path / 'candidate'
    pin = result[op.PIN]
    confirmed = True
    verify = False
    if which == 'original_note':
        note.write_bytes(note.read_bytes() + b'!')
    elif which == 'return_note':
        path = next(p for p in binding[2].iterdir() if p.name.startswith('note-'))
        path.write_bytes(path.read_bytes() + b'!')
    elif which == 'index':
        args[-3].write_bytes(args[-3].read_bytes() + b' ')
    elif which == 'candidate_output':
        op.retain(*args, target=root, expected=pin, confirmed=True)
        (root / op.DECLARATION).write_bytes(b'tampered')
        verify = True
    elif which == 'wrong_pin':
        pin = '0' * 64
    elif which == 'overlap':
        root = binding[2] / 'candidate'
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain(*args, target=root, expected=pin, verify=verify, confirmed=confirmed)


def test_return_index_authoring_and_cli(partial, tmp_path, capsys):
    args, _, _, _, _, binding = partial
    base = args[:-3]
    index, receipt = op.index_preview(*base, [binding], confirmed=True)
    target = tmp_path / 'authored-index.json'
    pin = receipt['return_index_bytes_sha256']
    assert op.index_retain(*base, [binding], target=target, expected=pin, confirmed=True) == receipt
    assert op.index_retain(*base, [binding], target=target, expected=pin, verify=True, confirmed=True) == receipt
    assert json.loads(target.read_bytes()) == index
    expected = op.preview(*args, confirmed=True)[op.PIN]
    assert cli.main(['customer-pilot-followup-intake', 'preview', *flags(base),
                     '--return-index', str(args[-3]), '--return-index-sha256', args[-2],
                     '--candidate-inspection-date', args[-1]]) == 0
    assert capsys.readouterr().out.strip() == expected
