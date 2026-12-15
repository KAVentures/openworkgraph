"""Retained multi-round local review lineage and explicit selected-source continuity."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_assignment as assignment
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_assignment_operator as assignmentop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as intakeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_decision_operator as decisionop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator import package_for
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def pair(path, pin):
    return {'path': str(path), 'bytes_sha256': pin}


def package(root, pin):
    return {'root': str(root), 'package_sha256': pin}


def initial(args):
    if args is None:
        return None
    d, dp, n, np, day, pin = args
    return {'declaration': pair(d, dp), 'note_index': pair(n, np),
            'inspection_date': day, 'review_sha256': pin}


def assign(base, prior, root, row_index, amendment_id, day):
    roster = assignmentop.inventory(*base, prior, confirmed=True)
    row = roster['rows'][row_index]
    action = 'assign' if row['state'] == 'unassigned' else 'reassign'
    change = assignment.change(row['item_id'], row['previous_row_sha256'], action,
                               'round-owner', 'round-reviewer', '2026-01-15')
    value, receipt = assignmentop.patch_preview(*base, prior, amendment_id, day, [change], confirmed=True)
    patch = save(root / 'amendment.json', value)
    result = assignmentop.preview(*base, prior, *patch, confirmed=True)
    package_root = root / 'assigned'
    assignmentop.retain(*base, prior, *patch, target=package_root,
                        expected=result[assignmentop.PIN], confirmed=True)
    binding = {'amendment': pair(*patch), 'package': package(package_root, result[assignmentop.PIN])}
    args = (package_root / assignmentop.DECLARATION, result['candidate_declaration_bytes_sha256'],
            package_root / assignmentop.NOTES, result['candidate_note_index_bytes_sha256'],
            result['declared_inspection_date'], result['candidate_review_sha256'])
    return binding, args


def build_round(base, prior, value, root, number, action, state, *, amend=False):
    root.mkdir(mode=0o700)
    binding, assigned_args = None, prior
    if amend:
        binding, assigned_args = assign(base, prior, root, 0, 'assignment-' + str(number), '2026-01-06')
    wanted = [value['items'][0]['item_id']]
    selection, _ = exchangeop.selection_preview(*base, assigned_args, 'exchange-' + str(number),
                                                  'category_only', wanted, confirmed=True)
    selected = save(root / 'selection.json', selection)
    exchange_base = (*base, assigned_args, *selected)
    return_binding = package_for(exchange_base, 1, root / 'reviewer', state=state,
                                 raw=('Private note for round ' + str(number)).encode())
    index = intakeop.specification(selected[1], [return_binding])
    return_index = save(root / 'return-index.json', index)
    intake_args = (*return_index, '2026-01-07')
    candidate = intakeop.preview(*exchange_base, *intake_args, confirmed=True)
    candidate_root = root / 'candidate'
    intakeop.retain(*exchange_base, *intake_args, target=candidate_root,
                     expected=candidate[intakeop.PIN], confirmed=True)
    decision_args = (exchange_base, intake_args, candidate_root, candidate[intakeop.PIN])
    context = decisionop.context_preview(*decision_args, confirmed=True)
    reason = root / 'reason.txt'
    reason.write_bytes(b'Explicitly retain the selected local review for further inspection.')
    reason.chmod(0o600)
    declared, _ = decisionop.declaration_preview(
        *decision_args, 'decision-' + str(number), 'coordinator', '2026-01-08', action,
        reason, sha256(reason.read_bytes()).hexdigest(), context['applicable_acknowledgments'], confirmed=True)
    declaration = save(root / 'decision-declaration.json', declared)
    decision_receipt = decisionop.preview(*decision_args, *declaration, reason, confirmed=True)
    decision_root = root / 'decision'
    decisionop.retain(*decision_args, *declaration, reason, target=decision_root,
                       expected=decision_receipt[decisionop.PIN], confirmed=True)
    roster = {'assignment': binding, 'selection': pair(*selected),
              'return_index': pair(*return_index), 'candidate_inspection_date': intake_args[-1],
              'candidate_package': package(candidate_root, candidate[intakeop.PIN]),
              'intake_history': None, 'decision_declaration': pair(*declaration), 'reason': str(reason),
              'decision_package': package(decision_root, decision_receipt[decisionop.PIN])}
    next_args = op._from_descriptor((decision_root / decisionop.SOURCE).read_bytes())         if (decision_root / decisionop.SOURCE).exists() else None
    return roster, next_args, decision_receipt


@pytest.fixture
def two_rounds(assigned, tmp_path):
    args, value, original, note = assigned
    base, first_review = args[:3], args[3]
    first, selected, first_decision = build_round(
        base, first_review, value, tmp_path / 'round-one', 1, decision.ACTIONS[1], 'disputed')
    second, final, second_decision = build_round(
        base, selected, value, tmp_path / 'round-two', 2, decision.ACTIONS[0], 'review_submitted', amend=True)
    index = op.specification(base[2], initial(first_review), [first, second])
    index_args = save(tmp_path / 'round-index.json', index)
    return (*base, *index_args), index, first_decision, second_decision, value


def test_exact_round_chain_retains_unselected_prior_dispute(two_rounds, tmp_path):
    args, index, first, final, value = two_rounds
    result = op.preview(*args, confirmed=True)
    assert result['round_count'] == 2
    assert result['decision_action_counts']['base_retained'] == 1
    assert result['decision_action_counts']['candidate_selected'] == 1
    assert result['final_selected_review_sha256'] == final['selected_review_sha256']
    assert result['checkpoints'][1]['incoming_review_sha256'] == first['selected_review_sha256']
    assert result['checkpoints'][1]['assignment_sha256'] is not None
    item = next(row for row in result['retained_submission_history']
                if row['item_id'] == value['items'][0]['item_id'])
    assert [row['state'] for row in item['candidate_submissions']] == ['disputed', 'review_submitted']
    assert [row['selected_in_round'] for row in item['candidate_submissions']] == [False, True]
    assert item['historical_candidate_adverse_not_in_final_selection']
    assert item['unselected_candidate_submission_present']
    assert result['historical_candidate_adverse_not_in_final_selection_count'] == 1
    assert result['unselected_candidate_submission_item_count'] == 1
    assert not result['complete_review_history_established']
    assert not result['original_gate_resolved']
    output = tmp_path / 'round-report.json'
    assert op.retain(*args, target=output, expected=result[rounds.PIN], confirmed=True) == result
    assert op.retain(*args, target=output, expected=result[rounds.PIN], verify=True, confirmed=True) == result
    raw = output.read_bytes()
    assert str(tmp_path).encode() not in raw
    assert b'round-owner' not in raw and b'round-reviewer' not in raw
    assert b'Private note for round' not in raw


def test_round_index_authoring_and_cli(two_rounds, tmp_path, capsys):
    args, index, _, _, _ = two_rounds
    base = args[:3]
    created, receipt = op.index_preview(*base, index['initial_review'], index['rounds'], confirmed=True)
    assert created == index
    output = tmp_path / 'authored-round-index.json'
    pin = receipt['round_index_bytes_sha256']
    assert op.index_retain(*base, index['initial_review'], index['rounds'],
                           target=output, expected=pin, confirmed=True) == receipt
    assert op.index_retain(*base, index['initial_review'], index['rounds'],
                           target=output, expected=pin, verify=True, confirmed=True) == receipt
    assert cli.main(['customer-pilot-followup-rounds', 'preview', '--index', str(base[0]),
                     '--index-sha256', base[1], '--followup-sha256', base[2],
                     '--round-index', str(output), '--round-index-sha256', pin, '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == receipt['rounds_sha256']


@pytest.mark.parametrize('which', ['selection', 'candidate', 'decision', 'reason', 'original_index',
                                   'wrong_pin', 'output_alias', 'reverse_rounds', 'no_confirmation'])
def test_exact_retained_round_sources_fail_closed(two_rounds, tmp_path, which):
    args, index, _, _, _ = two_rounds
    args = list(args)
    output = tmp_path / 'report.json'
    confirmed = True
    result = op.preview(*args, confirmed=True)
    first = index['rounds'][0]
    if which == 'selection':
        path = Path(first['selection']['path'])
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'candidate':
        (Path(first['candidate_package']['root']) / intakeop.REPORT).write_bytes(b'tampered')
    elif which == 'decision':
        (Path(first['decision_package']['root']) / decisionop.REPORT).write_bytes(b'tampered')
    elif which == 'reason':
        path = Path(first['reason'])
        path.write_bytes(path.read_bytes() + b'!')
    elif which == 'original_index':
        args[0].write_bytes(args[0].read_bytes() + b' ')
    elif which == 'wrong_pin':
        args[4] = '0' * 64
    elif which == 'output_alias':
        output = Path(first['decision_package']['root']) / 'report.json'
    elif which == 'reverse_rounds':
        index['rounds'].reverse()
        args[3], args[4] = save(tmp_path / 'reversed-round-index.json', index)
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain(*args, target=output, expected=result[rounds.PIN], confirmed=confirmed)


def test_initial_assignment_and_deferred_selection_terminate_chain(followup_input, tmp_path):
    args, value = followup_input
    base = (*args, value[followup.PIN])
    first, selected, receipt = build_round(base, None, value, tmp_path / 'round-one', 1,
                                           decision.ACTIONS[2], 'disputed', amend=True)
    assert selected is None
    index = op.specification(base[2], None, [first])
    index_args = save(tmp_path / 'deferred-index.json', index)
    result = op.preview(*base, *index_args, confirmed=True)
    assert result['initial_review_sha256'] is None
    assert result['final_selected_review_sha256'] is None
    assert result['final_selection_deferred']
    assert result['decision_action_counts']['selection_deferred'] == 1
    assert result['historical_candidate_adverse_not_in_final_selection_count'] == 1
    # The source roots must be different, even if a second round is never
    # reached. A deferred round cannot supply the incoming review.
    second, _, _ = build_round(base, None, value, tmp_path / 'round-two', 2,
                                decision.ACTIONS[0], 'review_submitted', amend=True)
    later = op.specification(base[2], None, [first, second])
    with pytest.raises(ValueError):
        op.preview(*base, *save(tmp_path / 'invalid-chain.json', later), confirmed=True)


@pytest.mark.parametrize('which', ['repeat_root', 'no_initial_assignment', 'wrong_format', 'bad_path', 'empty'])
def test_round_index_shape_refuses_invalid_sources(two_rounds, which):
    args, index, _, _, _ = two_rounds
    index = deepcopy(index)
    if which == 'repeat_root':
        index['rounds'][1]['decision_package'] = index['rounds'][0]['decision_package']
    elif which == 'no_initial_assignment':
        index['initial_review'] = None
    elif which == 'wrong_format':
        index['format'] = 'wrong'
    elif which == 'bad_path':
        index['rounds'][0]['reason'] = 'relative.txt'
    else:
        index['rounds'] = []
    with pytest.raises(ValueError):
        op._index(index, op.digest(index), args[2])
