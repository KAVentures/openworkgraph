"""Explicit coordinator selection retains every original review and concern."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history_model
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as intakeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_history_operator as historyop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_decision_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import (
    assigned, selection, flags)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator import partial
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_history_operator import intakes
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def candidate(partial, tmp_path):
    args, value, base, note, declared, binding = partial
    preview = intakeop.preview(*args, confirmed=True)
    root = tmp_path / 'candidate'
    intakeop.retain(*args, target=root, expected=preview[intakeop.PIN], confirmed=True)
    return (args[:-3], args[-3:], root, preview[intakeop.PIN]), preview, base, note


def reason_file(tmp_path):
    note = tmp_path / 'decision-reason.txt'
    note.write_bytes(b'Private reason: retain original concerns for further local review.')
    note.chmod(0o600)
    return note, sha256(note.read_bytes()).hexdigest()


def author(args, context, tmp_path, action):
    reason, pin = reason_file(tmp_path)
    declared, receipt = op.declaration_preview(
        *args, 'decision-a', 'coordinator', '2026-01-08', action, reason, pin,
        context['applicable_acknowledgments'], confirmed=True)
    path, declared_pin = save(tmp_path / 'decision.json', declared)
    assert declared_pin == receipt['declaration_bytes_sha256']
    return (*args, path, declared_pin, reason), declared, receipt


@pytest.mark.parametrize('action', decision.ACTIONS)
def test_explicit_decision_round_trip(candidate, tmp_path, action):
    args, preview, base, original_note = candidate
    context = op.context_preview(*args, confirmed=True)
    assert 'selected_packets_missing' in context['applicable_acknowledgments']
    assert 'selected_items_pending' in context['applicable_acknowledgments']
    assert 'candidate_dispute_present' in context['applicable_acknowledgments']
    assert 'no_intake_history_provided' in context['applicable_acknowledgments']
    decision_args, declared, author_receipt = author(args, context, tmp_path, action)
    result = op.preview(*decision_args, confirmed=True)
    root = tmp_path / 'decision-output'
    expected = result[op.PIN]
    assert op.retain(*decision_args, target=root, expected=expected, confirmed=True) == result
    assert op.retain(*decision_args, target=root, expected=expected, verify=True, confirmed=True) == result
    report = json.loads((root / op.REPORT).read_bytes())
    assert report['action'] == action
    assert report['decision_declaration_bytes_sha256'] == decision_args[-2]
    assert report[decision.PIN] == author_receipt['decision_sha256']
    assert report['acknowledged_concerns'] == context['applicable_acknowledgments']
    assert not report['original_gate_resolved']
    assert not report['coordinator_identity_authenticated']
    assert not report['complete_intake_history_established']
    assert not result['original_sources_modified']
    assert str(tmp_path).encode() not in (root / op.REPORT).read_bytes()
    assert decision_args[-1].read_bytes() not in (root / op.REPORT).read_bytes()
    expected_review = (preview['candidate_review_sha256'] if action == decision.ACTIONS[0] else
                       base[review.PIN] if action == decision.ACTIONS[1] else None)
    assert report['selected_review_sha256'] == expected_review
    assert (root / op.SOURCE).exists() is (expected_review is not None)
    if expected_review is not None:
        descriptor = json.loads((root / op.SOURCE).read_bytes())
        assert descriptor['selected_review_sha256'] == expected_review
        reviewed = source.review_preview(*args[0][:3], Path(descriptor['declaration_path']),
                                         descriptor['declaration_bytes_sha256'],
                                         Path(descriptor['note_index_path']), descriptor['note_index_bytes_sha256'],
                                         descriptor['declared_inspection_date'], confirmed=True)
        assert reviewed[review.PIN] == expected_review
    else:
        assert result['source_descriptor_bytes_sha256'] is None
    original = source.review_preview(*args[0][:3], *args[0][3][:-1], confirmed=True)
    assert original == base


@pytest.mark.parametrize('which', ['missing_ack', 'extra_ack', 'reversed_ack', 'wrong_reason',
                                   'wrong_context', 'invalid_date', 'action', 'early_date'])
def test_exact_explicit_concern_acknowledgment(candidate, tmp_path, which):
    args, _, _, _ = candidate
    context = op.context_preview(*args, confirmed=True)
    decision_args, declared, _ = author(args, context, tmp_path, decision.ACTIONS[0])
    reason = decision_args[-1].read_bytes()
    if which == 'missing_ack':
        declared['acknowledged_concerns'].pop()
    elif which == 'extra_ack':
        declared['acknowledged_concerns'].append('unsupported_concern')
    elif which == 'reversed_ack':
        declared['acknowledged_concerns'].reverse()
    elif which == 'wrong_reason':
        reason += b'!'
    elif which == 'wrong_context':
        declared['context_sha256'] = '0' * 64
    elif which == 'invalid_date':
        declared['declared_decision_date'] = '2026-02-31'
    elif which == 'action':
        declared['action'] = 'approve_deployment'
    else:
        declared['declared_decision_date'] = '2026-01-06'
    with pytest.raises(ValueError):
        decision.project(context, declared, decision.digest(declared), reason)


@pytest.mark.parametrize('which', ['candidate', 'reason', 'declaration', 'wrong_pin', 'output_alias', 'no_confirm'])
def test_exact_candidate_decision_source_boundaries(candidate, tmp_path, which):
    args, _, _, note = candidate
    context = op.context_preview(*args, confirmed=True)
    decision_args, _, _ = author(args, context, tmp_path, decision.ACTIONS[0])
    result = op.preview(*decision_args, confirmed=True)
    output = tmp_path / 'decision-output'
    pin = result[op.PIN]
    confirmed = True
    if which == 'candidate':
        (args[2] / intakeop.REPORT).write_bytes(b'tampered')
    elif which == 'reason':
        decision_args[-1].write_bytes(decision_args[-1].read_bytes() + b'!')
    elif which == 'declaration':
        decision_args[-3].write_bytes(decision_args[-3].read_bytes() + b' ')
    elif which == 'wrong_pin':
        pin = '0' * 64
    elif which == 'output_alias':
        output = args[2] / 'decision-output'
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain(*decision_args, target=output, expected=pin, confirmed=confirmed)


def test_decision_history_requires_exact_final_checkpoint(intakes, tmp_path):
    base, value, original, declared, rows, snapshots = intakes
    history_index, history_receipt = historyop.index_preview(*base, rows=rows, confirmed=True)
    path, pin = save(tmp_path / 'intake-history.json', history_index)
    history_args = (path, pin, history_receipt['intake_history_sha256'])
    final = rows[-1]
    intake_args = (Path(final['return_index_path']), final['return_index_bytes_sha256'], final['inspection_date'])
    root = tmp_path / 'final-candidate'
    intakeop.retain(*base, *intake_args, target=root, expected=final['intake_package_sha256'], confirmed=True)
    args = (base, intake_args, root, final['intake_package_sha256'])
    context = op.context_preview(*args, history_args=history_args, confirmed=True)
    assert 'historical_submission_withdrawn' in context['applicable_acknowledgments']
    assert 'historical_adverse_not_currently_declared' in context['applicable_acknowledgments']
    assert 'declared_date_reversal_present' in context['applicable_acknowledgments']
    assert 'no_intake_history_provided' not in context['applicable_acknowledgments']
    reason, reason_pin = reason_file(tmp_path)
    d, _ = op.declaration_preview(*args, 'decision-a', 'coordinator', '2026-01-10',
                                  decision.ACTIONS[0], reason, reason_pin,
                                  context['applicable_acknowledgments'], history_args=history_args,
                                  confirmed=True)
    declaration = save(tmp_path / 'history-bound-decision.json', d)
    result = op.preview(*args, *declaration, reason, history_args=history_args, confirmed=True)
    assert result['selected_review_sha256'] == snapshots[-1][3]
    first = rows[0]
    earlier = (Path(first['return_index_path']), first['return_index_bytes_sha256'], first['inspection_date'])
    other = tmp_path / 'earlier-candidate'
    intakeop.retain(*base, *earlier, target=other, expected=first['intake_package_sha256'], confirmed=True)
    with pytest.raises(ValueError):
        op.context_preview(base, earlier, other, first['intake_package_sha256'],
                           history_args=history_args, confirmed=True)


def test_authoring_and_context_cli(candidate, tmp_path, capsys):
    args, _, _, _ = candidate
    context = op.context_preview(*args, confirmed=True)
    reason, pin = reason_file(tmp_path)
    values = (*args, 'decision-a', 'coordinator', '2026-01-08', decision.ACTIONS[2],
              reason, pin, context['applicable_acknowledgments'])
    declared, receipt = op.declaration_preview(*values, confirmed=True)
    path = tmp_path / 'authored-decision.json'
    expected = receipt['declaration_bytes_sha256']
    assert op.declaration_retain(*values, target=path, expected=expected, confirmed=True) == receipt
    assert op.declaration_retain(*values, target=path, expected=expected, verify=True, confirmed=True) == receipt
    assert json.loads(path.read_bytes()) == declared
    base, intake_args, root, candidate_pin = args
    cli_flags = [*flags(base), '--return-index', str(intake_args[0]),
                 '--return-index-sha256', intake_args[1], '--candidate-inspection-date', intake_args[2],
                 '--candidate-root', str(root), '--candidate-sha256', candidate_pin]
    assert cli.main(['customer-pilot-followup-intake-decision', 'context', *cli_flags]) == 0
    assert capsys.readouterr().out.strip() == decision.digest(context)
