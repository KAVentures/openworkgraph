"""Standalone reviewer return packages enforce exact packet and note identities."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_return as returned
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_return_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import (
    assigned, selection)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def packet(selection, tmp_path):
    args, _, _, _, _ = selection
    value = exchangeop.packet_preview(*args, ordinal=1, confirmed=True)
    path = tmp_path / 'packet.json'
    exchangeop.packet_retain(*args, ordinal=1, target=path, expected=value[exchange.PIN], confirmed=True)
    return path, value[exchange.PIN], value


def material(packet, root, *, state='disputed', raw=b'Independent private review note.'):
    path, pin, value = packet
    declaration = returned.template(value, pin)
    note = root / 'review-note.txt'
    note.write_bytes(raw)
    note.chmod(0o600)
    note_pin = sha256(raw).hexdigest()
    declaration['rows'][0].update(state=state, review_date='2026-01-06', note_bytes_sha256=note_pin)
    declaration_args = save(root / 'return-declaration.json', declaration)
    index, receipt = op.note_index_preview(path, pin, *declaration_args, [(note_pin, note)], confirmed=True)
    note_index = save(root / 'return-note-index.json', index)
    assert note_index[1] == receipt['note_index_bytes_sha256']
    return (path, pin, *declaration_args, *note_index), declaration, note


@pytest.fixture
def returned_input(packet, tmp_path):
    root = tmp_path / 'reviewer'
    root.mkdir(mode=0o700)
    return material(packet, root)


def test_standalone_return_template_and_index(packet, returned_input, tmp_path):
    path, pin, value = packet
    template, receipt = op.template_preview(path, pin, confirmed=True)
    target = tmp_path / 'template.json'
    expected = receipt['declaration_bytes_sha256']
    assert op.template_retain(path, pin, target, expected, confirmed=True) == receipt
    assert op.template_retain(path, pin, target, expected, verify=True, confirmed=True) == receipt
    assert json.loads(target.read_bytes()) == template
    assert all(row['state'] == 'pending' for row in template['rows'])
    args, declaration, note = returned_input
    note_pin = declaration['rows'][0]['note_bytes_sha256']
    flags = (*args[:4], [(note_pin, note)])
    index, summary = op.note_index_preview(*flags, confirmed=True)
    target = tmp_path / 'authored-note-index.json'
    expected = summary['note_index_bytes_sha256']
    assert op.note_index_retain(*flags, target=target, expected=expected, confirmed=True) == summary
    assert op.note_index_retain(*flags, target=target, expected=expected, verify=True, confirmed=True) == summary
    assert json.loads(target.read_bytes()) == index


def test_return_package_round_trip_and_independent_inspection(packet, returned_input, tmp_path):
    path, pin, value = packet
    args, declaration, note = returned_input
    result = op.preview(*args, confirmed=True)
    expected = result[returned.PIN]
    target = tmp_path / 'return-package'
    assert op.retain(*args, target=target, expected=expected, confirmed=True) == result
    assert op.retain(*args, target=target, expected=expected, verify=True, confirmed=True) == result
    assert result['state_counts']['disputed'] == 1
    assert result['state_counts']['pending'] == 1
    assert result['note_count'] == 1
    assert not result['original_gate_resolved']
    assert not result['reviewer_identity_authenticated']
    assert note.read_bytes() not in (target / op.REPORT).read_bytes()
    assert str(tmp_path).encode() not in (target / op.REPORT).read_bytes()
    original_note = note.read_bytes()
    # Reviewer-local authoring source files are not needed for standalone intake.
    for original in (args[2], args[4], note):
        original.unlink()
    inspected, retained_pin, notes, paths = op.read_package(target, value, pin, expected)
    assert inspected == result and retained_pin == expected
    assert list(notes.values()) == [original_note]
    assert set(p.name for p in target.iterdir()) == {op.REPORT, *[p.name for p in paths.values()]}


@pytest.mark.parametrize('which', ['missing', 'extra', 'wrong_reviewer', 'wrong_packet', 'wrong_item',
                                   'invalid_state', 'pending_note', 'duplicate_note', 'invalid_date'])
def test_explicit_return_population_refuses_invalid_declaration(packet, returned_input, which):
    _, pin, value = packet
    _, declaration, note = returned_input
    d = deepcopy(declaration)
    if which == 'missing':
        d['rows'].pop()
    elif which == 'extra':
        d['rows'].append(deepcopy(d['rows'][0]))
    elif which == 'wrong_reviewer':
        d['reviewer_label'] = 'wrong-reviewer'
    elif which == 'wrong_packet':
        d['packet_sha256'] = '0' * 64
    elif which == 'wrong_item':
        d['rows'][0]['review_item_id'] = '0' * 64
    elif which == 'invalid_state':
        d['rows'][0]['state'] = 'approved'
    elif which == 'pending_note':
        d['rows'][0]['state'] = 'pending'
    elif which == 'duplicate_note':
        d['rows'][1].update(state='review_submitted', review_date='2026-01-06',
                            note_bytes_sha256=d['rows'][0]['note_bytes_sha256'])
    else:
        d['rows'][0]['review_date'] = '2026-02-31'
    with pytest.raises(ValueError):
        returned.validate_declaration(value, pin, d, returned.digest(d))


@pytest.mark.parametrize('raw', [b'', b'  \n\t', b'\xff', b'x' * (64 * 1024 + 1)])
def test_invalid_note_bytes_refused(packet, raw):
    _, pin, value = packet
    d = returned.template(value, pin)
    note_pin = sha256(raw).hexdigest()
    d['rows'][0].update(state='review_submitted', review_date='2026-01-06', note_bytes_sha256=note_pin)
    with pytest.raises((ValueError, UnicodeError)):
        returned.project(value, pin, d, returned.digest(d), {note_pin: raw})


@pytest.mark.parametrize('which', ['extra', 'missing', 'note_tamper', 'wrong_pin', 'filename', 'authority', 'symlink'])
def test_retained_return_package_refuses_changed_bytes(packet, returned_input, tmp_path, which):
    _, pin, value = packet
    args, _, _ = returned_input
    result = op.preview(*args, confirmed=True)
    expected = result[returned.PIN]
    root = tmp_path / 'return-package'
    op.retain(*args, target=root, expected=expected, confirmed=True)
    filename = result['rows'][0]['note_filename']
    if which == 'extra':
        (root / 'extra').write_bytes(b'extra')
    elif which == 'missing':
        (root / filename).unlink()
    elif which == 'note_tamper':
        (root / filename).write_bytes(b'tampered')
    elif which == 'wrong_pin':
        expected = '0' * 64
    elif which in ('filename', 'authority'):
        if which == 'filename':
            result['rows'][0]['note_filename'] = '../review-note.txt'
        else:
            result['original_gate_resolved'] = True
        reseal(result, returned.PIN)
        expected = result[returned.PIN]
        (root / op.REPORT).write_bytes(returned.canonical(result))
    else:
        moved = tmp_path / 'moved.txt'
        (root / filename).rename(moved)
        (root / filename).symlink_to(moved)
    with pytest.raises((ValueError, OSError)):
        op.read_package(root, value, pin, expected)


def test_explicit_all_pending_return_has_no_notes(packet, tmp_path):
    path, pin, value = packet
    declaration = save(tmp_path / 'pending.json', returned.template(value, pin))
    index, _ = op.note_index_preview(path, pin, *declaration, [], confirmed=True)
    args = (path, pin, *declaration, *save(tmp_path / 'empty-index.json', index))
    result = op.preview(*args, confirmed=True)
    root = tmp_path / 'pending-return'
    op.retain(*args, target=root, expected=result[returned.PIN], confirmed=True)
    assert result['state_counts']['pending'] == value['item_count']
    assert result['note_count'] == 0
    assert set(p.name for p in root.iterdir()) == {op.REPORT}


def test_return_cli_preview(packet, returned_input, capsys):
    args, _, _ = returned_input
    result = op.preview(*args, confirmed=True)
    path, pin, decl, decl_pin, index, index_pin = args
    assert cli.main(['customer-pilot-followup-return', 'preview', '--packet', str(path),
                     '--packet-sha256', pin, '--declaration', str(decl), '--declaration-sha256', decl_pin,
                     '--note-index', str(index), '--note-index-sha256', index_pin, '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == result[returned.PIN]
