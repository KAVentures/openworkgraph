"""Review history preserves exact declarations, notes and adverse changes."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review_history as history_model
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_review_history_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, declared, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def create_reviews(value, root):
    template, paths, note = declared(value, root)
    first = template['rows'][0]
    first['state'] = 'disputed'
    pin = first['note_bytes_sha256']
    inventory = {pin: len(note.read_bytes())}
    second = deepcopy(template)
    second['rows'][0].update(state='assigned', review_date=None, note_bytes_sha256=None)
    third = deepcopy(template)
    third['rows'][0]['state'] = 'review_submitted'
    reports = []
    for declaration, day, notes in ((template, '2026-01-05', inventory),
                                    (second, '2026-01-06', {}),
                                    (third, '2026-01-04', inventory)):
        result = review.project(value, value[followup.PIN], declaration,
                                review.digest(declaration), notes, day)
        reports.append((result, result[review.PIN]))
    return reports, (template, second, third), paths, note


def test_dispute_and_withdrawal_survive_later_submission(followup_input, tmp_path):
    _, value = followup_input
    reports, _, _, _ = create_reviews(value, tmp_path)
    result = history_model.project(value, value[followup.PIN], reports)
    row = result['retained_submission_and_adverse_history'][0]
    assert row['current_state'] == 'review_submitted'
    assert row['adverse_declarations'][0]['ordinal'] == 1
    assert row['withdrawal_ordinals'] == [2]
    assert row['prior_adverse_not_currently_declared']
    assert result['prior_adverse_not_currently_declared_count'] == 1
    assert result['submission_withdrawal_item_count'] == 1
    assert result['declared_date_reversal_present']
    assert result['transitions'][0]['changes'][0]['previous_submission_withdrawn']
    assert not result['original_gate_resolved']
    assert not result['authenticated_chronology']


@pytest.mark.parametrize('which', ['pin', 'same', 'count', 'note_count', 'due_state', 'declared_date',
                                   'source', 'state_count', 'original_gate'])
def test_resigned_invalid_review_history_refused(followup_input, tmp_path, which):
    _, value = followup_input
    reports, _, _, _ = create_reviews(value, tmp_path)
    bad = deepcopy(reports[1][0])
    if which == 'same':
        reports[1] = reports[0]
    elif which == 'pin':
        reports[1] = (bad, '0' * 64)
    else:
        if which == 'count':
            bad['item_count'] += 1
        elif which == 'note_count':
            bad['note_count'] += 1
        elif which == 'due_state':
            bad['items'][0]['due_state'] = 'not_assigned'
        elif which == 'declared_date':
            bad['declared_inspection_date'] = '2026-02-31'
        elif which == 'source':
            bad['followup_sha256'] = '0' * 64
        elif which == 'state_count':
            bad['state_counts']['assigned'] += 1
        else:
            bad['original_gate_resolved'] = True
        reseal(bad, review.PIN)
        reports[1] = (bad, bad[review.PIN])
    with pytest.raises(ValueError):
        history_model.project(value, value[followup.PIN], reports)


def retain_sources(followup_input, root):
    args, value = followup_input
    reports, declarations, paths, note = create_reviews(value, root)
    bindings = []
    for i, (declaration, (report, pin)) in enumerate(zip(declarations, reports)):
        local = save(root / ('declaration-' + str(i) + '.json'), declaration)
        selected = paths if i != 1 else {'format': source.NOTE_SPEC, 'notes': []}
        index = save(root / ('notes-' + str(i) + '.json'), selected)
        bindings.append({'declaration_path': str(local[0]), 'declaration_sha256': local[1],
                         'note_index_path': str(index[0]), 'note_index_sha256': index[1],
                         'inspection_date': report['declared_inspection_date'], 'review_sha256': pin})
    retained = save(root / 'review-history-index.json', op.specification(value[followup.PIN], bindings))
    return (*args, value[followup.PIN], *retained), note, reports, bindings


def test_exact_original_history_round_trip(followup_input, tmp_path, capsys):
    args, note, reports, _ = retain_sources(followup_input, tmp_path)
    result = op.preview(*args, confirmed=True)
    target = tmp_path / 'review-history.json'
    assert op.retain(*args, target=target, expected=result[history_model.PIN], confirmed=True) == result
    assert op.retain(*args, target=target, expected=result[history_model.PIN], verify=True,
                     confirmed=True) == result
    assert [row['review_sha256'] for row in result['checkpoints']] == [pin for _, pin in reports]
    assert note.read_bytes() not in target.read_bytes()
    assert str(tmp_path).encode() not in target.read_bytes()
    assert cli.main(['customer-pilot-followup-review-history', 'preview', '--index', str(args[0]),
                     '--index-sha256', args[1], '--followup-sha256', args[2], '--review-index',
                     str(args[3]), '--review-index-sha256', args[4], '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == result[history_model.PIN]


@pytest.mark.parametrize('which', ['note', 'index', 'declaration', 'wrong_pin', 'output_alias', 'confirm'])
def test_original_source_change_or_alias_refused(followup_input, tmp_path, which):
    args, note, _, bindings = retain_sources(followup_input, tmp_path)
    result = op.preview(*args, confirmed=True)
    args = list(args)
    target = tmp_path / 'review-history.json'
    confirmed = True
    if which == 'note':
        note.write_bytes(note.read_bytes() + b'!')
    elif which == 'index':
        args[3].write_bytes(args[3].read_bytes() + b' ')
    elif which == 'declaration':
        path = Path(bindings[0]['declaration_path'])
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'wrong_pin':
        args[4] = '0' * 64
    elif which == 'output_alias':
        target = note
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain(*args, target=target, expected=result[history_model.PIN], confirmed=confirmed)
