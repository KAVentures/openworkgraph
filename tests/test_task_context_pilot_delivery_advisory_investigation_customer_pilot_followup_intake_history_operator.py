"""Frozen exchange intake history retains withdrawal, disputes and missing returns."""
from copy import deepcopy
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history_model
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as intakeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_history_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import (
    assigned, selection, flags)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator import package_for
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def intakes(selection, tmp_path):
    base, value, original, note, declared = selection
    first = package_for(base, 1, tmp_path / 'first', state='disputed')
    third = package_for(base, 1, tmp_path / 'third', state='review_submitted', raw=b'Revised private note.')
    rows, snapshots = [], []
    for i, (bindings, day) in enumerate((([first], '2026-01-08'),
                                         ([], '2026-01-09'),
                                         ([third], '2026-01-07'))):
        path, pin = save(tmp_path / ('return-index-' + str(i) + '.json'), intakeop.specification(base[-1], bindings))
        files, receipt = intakeop._material(*base, path, pin, day)
        report = json.loads(files[intakeop.REPORT])
        candidate = json.loads(files[intakeop.REVIEW])
        rows.append({'return_index_path': str(path), 'return_index_bytes_sha256': pin,
                     'inspection_date': day, 'intake_package_sha256': receipt[intakeop.PIN]})
        snapshots.append((report, report[intake.PIN], candidate, candidate[review.PIN]))
    return base, value, original, declared, rows, snapshots


def test_withdrawal_and_dispute_persist_after_revised_return(intakes):
    base, value, original, declared, rows, snapshots = intakes
    result = history_model.project(value, base[2], original, base[3][-1], declared, base[-1], snapshots)
    assert result['snapshot_count'] == 3
    assert result['prior_submission_withdrawal_item_count'] == 1
    assert result['historical_adverse_not_currently_declared_count'] == 1
    assert result['declared_date_reversal_present']
    assert result['transitions'][0]['packet_changes'][0]['previous_return_withdrawn']
    item = result['retained_submission_history'][0]
    assert item['withdrawal_ordinals'] == [2]
    assert [row['state'] for row in item['submitted_declarations']] == ['disputed', 'review_submitted']
    assert item['current_candidate_state'] == 'review_submitted'
    assert item['historical_adverse_not_currently_declared']
    assert not result['candidate_adopted']
    assert not result['original_gate_resolved']


@pytest.mark.parametrize('which', ['pin', 'same', 'count', 'return_presence', 'return_binding',
                                   'candidate_state', 'authority', 'note_count', 'base', 'missing_pending'])
def test_resigned_invalid_intake_refused(intakes, which):
    base, value, original, declared, rows, snapshots = intakes
    snapshots = deepcopy(snapshots)
    report, pin, candidate, candidate_pin = snapshots[0]
    if which == 'same':
        snapshots[1] = snapshots[0]
    elif which == 'pin':
        snapshots[0] = (report, '0' * 64, candidate, candidate_pin)
    else:
        if which == 'count':
            report['state_counts']['selected_pending'] += 1
        elif which == 'return_presence':
            report['packets'][0]['return_present'] = False
        elif which == 'return_binding':
            report['items'][0]['return_sha256'] = '0' * 64
        elif which == 'candidate_state':
            report['items'][0]['candidate_state'] = 'assigned'
        elif which == 'authority':
            report['candidate_adopted'] = True
        elif which == 'note_count':
            report['new_note_count'] += 1
        elif which == 'base':
            report['base_review_sha256'] = '0' * 64
        else:
            report['items'][1]['state'] = 'selected_pending'
        reseal(report, intake.PIN)
        snapshots[0] = (report, report[intake.PIN], candidate, candidate_pin)
    with pytest.raises(ValueError):
        history_model.project(value, base[2], original, base[3][-1], declared, base[-1], snapshots)


def test_exact_intake_history_index_round_trip(intakes, tmp_path, capsys):
    base, value, original, declared, rows, snapshots = intakes
    index, receipt = op.index_preview(*base, rows=rows, confirmed=True)
    target = tmp_path / 'history-index-intake.json'
    pin = receipt['history_index_bytes_sha256']
    assert op.index_retain(*base, rows=rows, target=target, expected=pin, confirmed=True) == receipt
    assert op.index_retain(*base, rows=rows, target=target, expected=pin, verify=True, confirmed=True) == receipt
    assert json.loads(target.read_bytes()) == index
    result = op.preview(*base, history_index=target, history_index_pin=pin, confirmed=True)
    expected = result[history_model.PIN]
    assert expected == receipt['intake_history_sha256']
    output = tmp_path / 'intake-history.json'
    assert op.retain(*base, history_index=target, history_index_pin=pin, target=output,
                     expected=expected, confirmed=True) == result
    assert op.retain(*base, history_index=target, history_index_pin=pin, target=output,
                     expected=expected, verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in output.read_bytes()
    assert cli.main(['customer-pilot-followup-intake-history', 'preview', *flags(base),
                     '--history-index', str(target), '--history-index-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == expected


@pytest.mark.parametrize('which', ['wrong_pin', 'changed_index', 'return_index', 'output_alias', 'no_confirm'])
def test_history_source_boundaries_fail_closed(intakes, tmp_path, which):
    from pathlib import Path
    base, _, _, _, rows, _ = intakes
    target, pin = save(tmp_path / 'intake-history-index.json', op.specification(base[-1], rows))
    result = op.preview(*base, history_index=target, history_index_pin=pin, confirmed=True)
    output = tmp_path / 'intake-history.json'
    confirmed = True
    if which == 'wrong_pin':
        pin = '0' * 64
    elif which == 'changed_index':
        target.write_bytes(target.read_bytes() + b' ')
    elif which == 'return_index':
        path = Path(rows[0]['return_index_path'])
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'output_alias':
        output = Path(rows[0]['return_index_path'])
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain(*base, history_index=target, history_index_pin=pin, target=output,
                  expected=result[history_model.PIN], confirmed=confirmed)
