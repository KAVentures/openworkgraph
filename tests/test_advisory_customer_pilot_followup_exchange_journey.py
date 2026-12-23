"""Exercise the actual fixed CLI dispatcher for the local coordinator/reviewer journey.

Synthetic retained packages only; every stage is pinned and no external
reviewer transfer, provider request or business action is performed.
"""
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_return as returned
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history_model
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_assignment_operator as assignmentop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as intakeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_decision_operator as decisionop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def invoke(capsys, route, operation, flags, *, private=True):
    assert cli.main([route, operation, *map(str, flags), '--confirm-local',
                     *(['--show-private-json'] if private else [])]) == 0
    result = capsys.readouterr()
    assert result.err == ''
    return json.loads(result.out) if private else result.out.strip()


def source_flags(args, value):
    return ['--index', args[0], '--index-sha256', args[1], '--followup-sha256', value[followup.PIN]]


def review_flags(root, receipt):
    return ['--declaration', root / assignmentop.DECLARATION,
            '--declaration-sha256', receipt['candidate_declaration_bytes_sha256'],
            '--note-index', root / assignmentop.NOTES,
            '--note-index-sha256', receipt['candidate_note_index_bytes_sha256'],
            '--inspection-date', receipt['declared_inspection_date'],
            '--review-sha256', receipt['candidate_review_sha256']]


def retain(capsys, route, flags, root, pin, operation='export'):
    return invoke(capsys, route, operation, [*flags, '--output', root, '--expected-sha256', pin])


def artifact(capsys, route, flags, root, key, prefix=''):
    p = prefix + '-' if prefix else ''
    result = invoke(capsys, route, p + 'preview', flags)
    assert retain(capsys, route, flags, root, result[key], p + 'export') == result
    assert retain(capsys, route, flags, root, result[key], p + 'verify') == result
    return result


def test_complete_local_coordinator_reviewer_and_second_round_journey(followup_input, tmp_path, capsys):
    args, value = followup_input
    source = source_flags(args, value)
    assignment = 'customer-pilot-followup-assignment'
    exchange_route = 'customer-pilot-followup-exchange'
    return_route = 'customer-pilot-followup-return'
    intake_route = 'customer-pilot-followup-intake'
    history_route = 'customer-pilot-followup-intake-history'
    decision_route = 'customer-pilot-followup-intake-decision'

    # Initial assignment uses the actual guarded CLI. No manual creation of
    # a base assignment declaration or guessed row identities is needed.
    roster = invoke(capsys, assignment, 'inventory', source)
    first, second, third = roster['rows'][:3]
    assert all(row['state'] == 'unassigned' for row in roster['rows'])
    patch_flags = [*source, '--amendment-id', 'first-assignment', '--amendment-date', '2026-01-05']
    for row, label in ((first, 'reviewer-a'), (second, 'reviewer-b'), (third, 'reviewer-a')):
        patch_flags.extend(['--assign', row['item_id'], row['previous_row_sha256'],
                            'owner-local', label, '2026-01-06'])
    patch = tmp_path / 'assignment-patch.json'
    patch_receipt = artifact(capsys, assignment, patch_flags, patch, 'amendment_bytes_sha256', 'patch')
    assignment_root = tmp_path / 'assignment'
    assignment_flags = [*source, '--amendment', patch,
                        '--amendment-sha256', patch_receipt['amendment_bytes_sha256']]
    assigned = artifact(capsys, assignment, assignment_flags, assignment_root, assignmentop.PIN)
    reviewed_flags = [*source, *review_flags(assignment_root, assigned)]
    base = invoke(capsys, 'customer-pilot-followup', 'review-preview',
                  [x for i, x in enumerate(reviewed_flags) if i not in (len(reviewed_flags)-2, len(reviewed_flags)-1)])
    assert base[review.PIN] == assigned['candidate_review_sha256']
    assert base['state_counts']['assigned'] == 3

    # Freeze and retain two reviewer-specific packets. The coordinator
    # does not share the combined inventory or original review paths.
    selected_flags = [*reviewed_flags, '--exchange-id', 'first-exchange',
                      '--mode', 'exact_subject_and_detail']
    for row in (first, second, third):
        selected_flags.extend(['--item-id', row['item_id']])
    selection_path = tmp_path / 'selection.json'
    selected = artifact(capsys, exchange_route, selected_flags, selection_path,
                        'selection_bytes_sha256', 'selection')
    plan_flags = [*reviewed_flags, '--selection', selection_path,
                  '--selection-sha256', selected['selection_bytes_sha256']]
    plan = invoke(capsys, exchange_route, 'preview', plan_flags)
    assert plan['selected_item_count'] == 3
    assert len(plan['packets']) == 2
    first_packet, second_packet = plan['packets']
    assert first_packet['item_count'] == 2
    assert second_packet['item_count'] == 1
    packet_root = tmp_path / 'reviewer-a'
    packet_root.mkdir(mode=0o700)
    packet_file = packet_root / 'packet.json'
    packet_flags = [*plan_flags, '--ordinal', first_packet['packet_ordinal']]
    packet = artifact(capsys, exchange_route, packet_flags, packet_file, exchange.PIN, 'packet')
    assert packet[exchange.PIN] == first_packet['packet_sha256']
    assert b'reviewer-b' not in packet_file.read_bytes()
    assert b'owner-local' not in packet_file.read_bytes()
    assert str(tmp_path).encode() not in packet_file.read_bytes()

    # Build an empty-return candidate before any response arrives. It is
    # deliberately retained as an earlier history checkpoint.
    empty_index = tmp_path / 'empty-return-index.json'
    empty = artifact(capsys, intake_route, plan_flags, empty_index,
                     'return_index_bytes_sha256', 'index')
    early_flags = [*plan_flags, '--return-index', empty_index,
                   '--return-index-sha256', empty['return_index_bytes_sha256'],
                   '--candidate-inspection-date', '2026-01-06']
    early_root = tmp_path / 'early-candidate'
    early = artifact(capsys, intake_route, early_flags, early_root, intakeop.PIN)
    early_report = json.loads((early_root / intakeop.REPORT).read_bytes())
    assert early_report['state_counts']['selected_missing_return'] == 3
    assert early_report['state_counts']['selected_pending'] == 0

    # Standalone reviewer-side operations need only the exact packet.
    # Return the first item as disputed and explicitly leave the other
    # pending. No source-system or original coordinator file is required.
    reviewer_flags = ['--packet', packet_file, '--packet-sha256', packet[exchange.PIN]]
    template_path = packet_root / 'template.json'
    template = artifact(capsys, return_route, reviewer_flags, template_path,
                        'declaration_bytes_sha256', 'template')
    declaration = json.loads(template_path.read_bytes())
    assert all(row['state'] == 'pending' for row in declaration['rows'])
    note = packet_root / 'note.txt'
    note.write_bytes(b'Independent declared concern for further review.')
    note.chmod(0o600)
    note_pin = sha256(note.read_bytes()).hexdigest()
    declaration['rows'][0].update(state='disputed', review_date='2026-01-06', note_bytes_sha256=note_pin)
    declaration_path, declaration_pin = save(packet_root / 'edited-declaration.json', declaration)
    declared_flags = [*reviewer_flags, '--declaration', declaration_path,
                      '--declaration-sha256', declaration_pin]
    note_index = packet_root / 'note-index.json'
    note_summary = artifact(capsys, return_route, [*declared_flags, '--note', note_pin, note],
                            note_index, 'note_index_bytes_sha256', 'note-index')
    returned_flags = [*declared_flags, '--note-index', note_index,
                      '--note-index-sha256', note_summary['note_index_bytes_sha256']]
    return_root = packet_root / 'return-package'
    result = artifact(capsys, return_route, returned_flags, return_root, returned.PIN)
    standalone = invoke(capsys, return_route, 'inspect', [*reviewer_flags, '--return-root', return_root,
                                                        '--return-sha256', result[returned.PIN]])
    assert standalone == result
    assert result['state_counts']['disputed'] == 1
    assert result['state_counts']['pending'] == 1

    # Reconcile the exact partial return, preserving the absent second
    # reviewer, explicit pending item and original unselected population.
    index_flags = [*plan_flags, '--return', packet[exchange.PIN], result[returned.PIN], return_root]
    index_path = tmp_path / 'partial-return-index.json'
    index = artifact(capsys, intake_route, index_flags, index_path,
                     'return_index_bytes_sha256', 'index')
    latest_flags = [*plan_flags, '--return-index', index_path,
                    '--return-index-sha256', index['return_index_bytes_sha256'],
                    '--candidate-inspection-date', '2026-01-07']
    candidate_root = tmp_path / 'candidate'
    candidate = artifact(capsys, intake_route, latest_flags, candidate_root, intakeop.PIN)
    report = json.loads((candidate_root / intakeop.REPORT).read_bytes())
    assert report['state_counts']['selected_missing_return'] == 1
    assert report['state_counts']['selected_pending'] == 1
    assert report['state_counts']['selected_submitted'] == 1
    assert not report['candidate_adopted']
    assert not candidate['original_sources_modified']
    assert json.loads((assignment_root / assignmentop.DECLARATION).read_bytes())['rows'][0]['state'] == 'assigned'

    # Reproduce both exact intake snapshots. The selected candidate must
    # be the final one when the history is declared.
    history_flags = [*plan_flags, '--intake', empty_index, empty['return_index_bytes_sha256'],
                     '2026-01-06', early[intakeop.PIN], '--intake', index_path,
                     index['return_index_bytes_sha256'], '2026-01-07', candidate[intakeop.PIN]]
    history_index = tmp_path / 'intake-history-index.json'
    history_receipt = artifact(capsys, history_route, history_flags, history_index,
                               'history_index_bytes_sha256', 'index')
    history_args = [*plan_flags, '--history-index', history_index,
                    '--history-index-sha256', history_receipt['history_index_bytes_sha256']]
    history_value = invoke(capsys, history_route, 'preview', history_args)
    assert history_value[history_model.PIN] == history_receipt['intake_history_sha256']
    assert history_value['snapshot_count'] == 2
    assert history_value['checkpoints'][0]['state_counts']['selected_missing_return'] == 3
    assert history_value['checkpoints'][1]['state_counts']['selected_missing_return'] == 1

    # Explicit human selection for further inspection of the candidate,
    # with every applicable concern acknowledged and a private reason.
    decision_flags = [*latest_flags, '--candidate-root', candidate_root,
                      '--candidate-sha256', candidate[intakeop.PIN], '--history-index', history_index,
                      '--history-index-sha256', history_receipt['history_index_bytes_sha256'],
                      '--intake-history-sha256', history_value[history_model.PIN]]
    context = invoke(capsys, decision_route, 'context', decision_flags)
    assert 'selected_packets_missing' in context['applicable_acknowledgments']
    assert 'selected_items_pending' in context['applicable_acknowledgments']
    assert 'candidate_dispute_present' in context['applicable_acknowledgments']
    assert 'no_intake_history_provided' not in context['applicable_acknowledgments']
    reason = tmp_path / 'reason.txt'
    reason.write_bytes(b'Continue local review with the declared concern retained.')
    reason.chmod(0o600)
    reason_pin = sha256(reason.read_bytes()).hexdigest()
    declaration_flags = [*decision_flags, '--decision-id', 'review-selection', '--coordinator-label', 'coordinator',
                         '--decision-date', '2026-01-08', '--action', decision.ACTIONS[0],
                         '--reason', reason, '--reason-sha256', reason_pin]
    for concern in context['applicable_acknowledgments']:
        declaration_flags.extend(['--acknowledge', concern])
    decision_declaration = tmp_path / 'decision-declaration.json'
    decision_receipt = artifact(capsys, decision_route, declaration_flags, decision_declaration,
                                'declaration_bytes_sha256', 'declaration')
    final_decision_flags = [*decision_flags, '--decision-declaration', decision_declaration,
                            '--decision-declaration-sha256', decision_receipt['declaration_bytes_sha256'],
                            '--reason', reason]
    final_root = tmp_path / 'decision'
    final = artifact(capsys, decision_route, final_decision_flags, final_root, decisionop.PIN)
    descriptor = json.loads((final_root / decisionop.SOURCE).read_bytes())
    assert final['selected_review_sha256'] == candidate['candidate_review_sha256']
    assert not final['original_gate_resolved']
    assert not final['execution_authorized']

    # Use the selected source explicitly, not via a hidden active state.
    # A new assignment amendment must retain the disputed review; the
    # absent reviewer assignment can be moved to another reviewer.
    current_flags = [*source, '--declaration', descriptor['declaration_path'],
                     '--declaration-sha256', descriptor['declaration_bytes_sha256'],
                     '--note-index', descriptor['note_index_path'],
                     '--note-index-sha256', descriptor['note_index_bytes_sha256'],
                     '--inspection-date', descriptor['declared_inspection_date'],
                     '--review-sha256', descriptor['selected_review_sha256']]
    current = invoke(capsys, assignment, 'inventory', current_flags)
    assert current['rows'][0]['state'] == 'disputed'
    assert not current['rows'][0]['assignment_amendment_allowed']
    assert current['rows'][1]['state'] == 'assigned'
    second_patch_flags = [*current_flags, '--amendment-id', 'second-assignment',
                          '--amendment-date', '2026-01-08', '--reassign',
                          current['rows'][1]['item_id'], current['rows'][1]['previous_row_sha256'],
                          'owner-local', 'reviewer-c', '2026-01-10']
    second_patch = tmp_path / 'second-patch.json'
    second_patch_receipt = artifact(capsys, assignment, second_patch_flags, second_patch,
                                   'amendment_bytes_sha256', 'patch')
    amended_root = tmp_path / 'second-assignment'
    amended = artifact(capsys, assignment, [*current_flags, '--amendment', second_patch,
                                            '--amendment-sha256', second_patch_receipt['amendment_bytes_sha256']],
                       amended_root, assignmentop.PIN)
    amended_declaration = json.loads((amended_root / assignmentop.DECLARATION).read_bytes())
    original_candidate = json.loads((candidate_root / intakeop.DECLARATION).read_bytes())
    assert amended_declaration['rows'][0] == original_candidate['rows'][0]
    assert amended_declaration['rows'][1]['reviewer_label'] == 'reviewer-c'
    next_flags = [*source, *review_flags(amended_root, amended), '--exchange-id', 'second-exchange',
                  '--mode', 'category_only', '--item-id', current['rows'][1]['item_id']]
    next_selection = invoke(capsys, exchange_route, 'selection-preview', next_flags)
    assert next_selection['selected_item_count'] == 1
    assert next_selection['packets'][0]['packet_sha256'] != second_packet['packet_sha256']
    assert not next_selection['original_gate_resolved']


@pytest.mark.parametrize('route', [
    'customer-pilot-followup-assignment', 'customer-pilot-followup-exchange',
    'customer-pilot-followup-return', 'customer-pilot-followup-intake',
    'customer-pilot-followup-intake-history', 'customer-pilot-followup-intake-decision'])
def test_new_route_help_is_discoverable(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
