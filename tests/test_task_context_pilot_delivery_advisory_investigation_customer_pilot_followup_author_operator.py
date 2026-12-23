"""Private declaration authoring produces exact usable source bytes."""
import json
from hashlib import sha256

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_query as query
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_board as board
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_author_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as views
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_review_history_operator as historyop
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review_history as history_model
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, declared, review_args)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_review_history_operator import retain_sources
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def roundtrip(kind, args, target):
    receipt = op.preview(kind, args, confirmed=True)
    expected = receipt['declaration_bytes_sha256']
    assert op.retain(kind, args, target, expected, confirmed=True) == receipt
    assert op.retain(kind, args, target, expected, verify=True, confirmed=True) == receipt
    raw = target.read_bytes()
    assert sha256(raw).hexdigest() == expected
    assert receipt['declaration_byte_count'] == len(raw)
    assert not receipt['original_sources_modified']
    assert not receipt['review_submitted']
    assert not receipt['original_gate_resolved']
    assert not receipt['external_distribution_authorized']
    assert str(target.parent).encode() not in op.canonical(receipt)
    return receipt, expected, json.loads(raw)


def test_history_index_authoring_reproduces_original(followup_input, history, tmp_path):
    args, original = followup_input
    _, roots = history
    target = tmp_path / 'authored-index.json'
    receipt, pin, _ = roundtrip('history-index', (roots,), target)
    assert receipt['metadata']['original_snapshot_count'] == 2
    assert source.preview(target, pin, confirmed=True) == original


def test_review_template_authoring(followup_input, tmp_path):
    args, original = followup_input
    base = (*args, original[followup.PIN])
    receipt, pin, value = roundtrip('review-template', base, tmp_path / 'template.json')
    assert review.validate(original, original[followup.PIN], value, pin) == value
    assert all(row['state'] == 'unassigned' for row in value['rows'])
    assert receipt['metadata']['original_item_count'] == original['item_count']


def test_note_index_authoring_binds_exact_notes(followup_input, tmp_path):
    args, value = followup_input
    template, paths, note = declared(value, tmp_path)
    declaration = save(tmp_path / 'declaration.json', template)
    note_pin = template['rows'][0]['note_bytes_sha256']
    base = (*args, value[followup.PIN], *declaration, [(note_pin, note)])
    target = tmp_path / 'authored-notes.json'
    receipt, pin, authored = roundtrip('note-index', base, target)
    assert authored == paths
    assert receipt['metadata']['declared_note_bytes_total'] == len(note.read_bytes())
    original = source.review_preview(*args, value[followup.PIN], *declaration, target, pin,
                                     '2026-01-05', confirmed=True)
    assert original['note_count'] == 1
    note.write_bytes(note.read_bytes() + b'!')
    with pytest.raises(ValueError):
        op.preview('note-index', base, confirmed=True)


@pytest.mark.parametrize('which', ['extra', 'missing', 'wrong', 'duplicate', 'alias'])
def test_invalid_note_authoring_refused(followup_input, tmp_path, which):
    args, value = followup_input
    template, paths, note = declared(value, tmp_path)
    declaration = save(tmp_path / 'declaration.json', template)
    pin = template['rows'][0]['note_bytes_sha256']
    notes = [(pin, note)]
    if which == 'extra':
        extra = tmp_path / 'extra.txt'
        extra.write_bytes(b'other')
        extra.chmod(0o600)
        notes.append((sha256(extra.read_bytes()).hexdigest(), extra))
    elif which == 'missing':
        notes = []
    elif which == 'wrong':
        notes = [('0' * 64, note)]
    elif which == 'duplicate':
        notes.append((pin, note))
    else:
        notes = [(pin, declaration[0])]
    with pytest.raises(ValueError):
        op.preview('note-index', (*args, value[followup.PIN], *declaration, notes), confirmed=True)


def test_query_authoring_uses_explicit_filter_and_original_review(followup_input, tmp_path):
    args, value = followup_input
    original_args, _ = review_args(followup_input, tmp_path)
    reviewed = source.review_preview(*original_args, confirmed=True)
    bound = (*original_args[3:], reviewed[review.PIN])
    base = (*args, value[followup.PIN])
    target = tmp_path / 'filters.json'
    receipt, pin, _ = roundtrip('query', (*base, {'review_states': ['review_submitted']}, bound), target)
    page = views.query_preview(*base, target, pin, review_args=bound, confirmed=True)
    assert page['matching_item_count'] == receipt['metadata']['matching_item_count'] == 1


@pytest.mark.parametrize('mode,minimum,numeric', [('decisions_only', 1, False), ('bounded_counts', 4, True),
                                                   ('bounded_counts', 5, False)])
def test_board_policy_authoring(followup_input, tmp_path, mode, minimum, numeric):
    args, value = followup_input
    base = (*args, value[followup.PIN])
    target = tmp_path / 'policy.json'
    receipt, pin, _ = roundtrip('board-policy', (*base, mode, minimum), target)
    result = views.board_preview(*base, target, pin, confirmed=True)
    assert result['numeric_detail_shown'] is numeric
    assert receipt['metadata']['numeric_detail_would_be_shown'] is numeric


def test_review_history_index_authoring(followup_input, tmp_path):
    args, value = followup_input
    original_args, _, _, bindings = retain_sources(followup_input, tmp_path)
    target = tmp_path / 'authored-history.json'
    base = (*args, value[followup.PIN])
    receipt, pin, _ = roundtrip('review-history-index', (*base, bindings), target)
    result = historyop.preview(*base, target, pin, confirmed=True)
    assert result == historyop.preview(*original_args, confirmed=True)
    assert receipt['metadata']['original_review_history_sha256'] == result[history_model.PIN]


@pytest.mark.parametrize('which', ['wrong_pin', 'existing', 'source_alias', 'changed_output', 'confirmation'])
def test_exclusive_authoring_boundaries(followup_input, tmp_path, which):
    args, value = followup_input
    base = (*args, value[followup.PIN])
    receipt = op.preview('review-template', base, confirmed=True)
    pin = receipt['declaration_bytes_sha256']
    target = tmp_path / 'authored.json'
    confirmed = True
    verify = False
    if which == 'wrong_pin':
        pin = '0' * 64
    elif which == 'existing':
        target.write_bytes(b'original')
    elif which == 'source_alias':
        target = args[0]
    elif which == 'changed_output':
        op.retain('review-template', base, target, pin, confirmed=True)
        target.write_bytes(target.read_bytes() + b' ')
        verify = True
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain('review-template', base, target, pin, verify=verify, confirmed=confirmed)


def test_authoring_cli_outputs_only_pin_by_default(followup_input, tmp_path, capsys):
    args, value = followup_input
    flags = ['--index', str(args[0]), '--index-sha256', args[1],
             '--followup-sha256', value[followup.PIN], '--confirm-local']
    assert cli.main(['customer-pilot-followup-author', 'preview', 'board-policy',
                     '--mode', 'decisions_only', '--minimum-frozen-occurrences', '1', *flags]) == 0
    pin = capsys.readouterr().out.strip()
    target = tmp_path / 'policy.json'
    assert cli.main(['customer-pilot-followup-author', 'export', 'board-policy',
                     '--mode', 'decisions_only', '--minimum-frozen-occurrences', '1',
                     '--output', str(target), '--expected-sha256', pin, *flags]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert sha256(target.read_bytes()).hexdigest() == pin
