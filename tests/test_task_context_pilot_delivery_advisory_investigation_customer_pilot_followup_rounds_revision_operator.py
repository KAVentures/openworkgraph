"""Exact historical review context survives pilot revisions without authority transfer."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_revision as revision
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_revision as bridge
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_revision_operator as revisionop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator as roundsop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator as queueop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_revision_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_assignment_operator as assignmentop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator import make
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def extended_rounds(two_rounds, history, tmp_path):
    round_args, index, _, _, before = two_rounds
    earlier, roots = history
    parent = tmp_path / 'third-pilot'
    parent.mkdir(mode=0o700)
    root, receipt, args, sources = make(parent, True)
    args[0].unlink()
    for row in sources.values():
        if row is not None:
            Path(row['path']).unlink()
    all_roots = [*roots, (root, receipt[package.PIN])]
    later = save(tmp_path / 'later-pilot-index.json', historyop.specification(all_roots))
    after = source.preview(*later, confirmed=True)
    revision_args = (*earlier, *later, before[followup.PIN], after[followup.PIN])
    changed = revisionop.preview(*revision_args, confirmed=True)
    prior = roundsop.preview(*round_args, confirmed=True)
    args = (*revision_args, changed[revision.PIN], *round_args[3:], prior[rounds.PIN])
    return args, before, after, changed, all_roots, prior


def test_new_inventory_starts_unassigned_with_exact_historical_context(extended_rounds, tmp_path):
    args, before, after, changed, roots, prior = extended_rounds
    result = op.preview(*args, confirmed=True)
    root = tmp_path / 'bridge'
    assert op.retain(*args, target=root, expected=result[op.PIN], confirmed=True) == result
    assert op.retain(*args, target=root, expected=result[op.PIN], verify=True, confirmed=True) == result
    report = json.loads((root / op.REPORT).read_bytes())
    template = json.loads((root / op.TEMPLATE).read_bytes())
    assert bridge.validate(report, report[bridge.PIN], template, result['later_template_bytes_sha256']) == report
    assert report['earlier_frozen_inventory_count'] == before['item_count']
    assert report['later_frozen_inventory_count'] == after['item_count']
    assert report['earlier_round_count'] == 2
    assert report['subject_count'] == changed['exact_subject_count']
    assert [row['item_id'] for row in template['rows']] == [row['item_id'] for row in after['items']]
    assert all(row['state'] == 'unassigned' for row in template['rows'])
    assert all(row['note_bytes_sha256'] is None for row in template['rows'])
    old = next(row for row in report['rows'] if row['earlier_item_id'] == before['items'][0]['item_id'])
    context = old['earlier_review_context']
    assert context['final_review_state'] == 'review_submitted'
    assert [row['state'] for row in context['candidate_submissions']] == ['disputed', 'review_submitted']
    assert 'earlier_candidate_adverse_not_selected' in old['flags']
    assert 'earlier_unselected_candidate_submission' in old['flags']
    assert not old['prior_review_transferred']
    assert not report['prior_assignment_transferred']
    assert not report['original_gate_resolved']
    assert not result['note_bytes_copied']
    assert not result['original_sources_modified']
    assert str(tmp_path).encode() not in (root / op.REPORT).read_bytes()
    assert b'round-owner' not in (root / op.REPORT).read_bytes()
    assert b'Private note for round' not in (root / op.REPORT).read_bytes()
    assert set(p.name for p in root.iterdir()) == set(op.LIMITS)
    # The fresh template can be explicitly inspected with the original
    # later follow-up source, without carrying forward any reviewer.
    later_base = (args[2], args[3], args[5])
    reviewed = source.review_preview(*later_base, root / op.TEMPLATE, result['later_template_bytes_sha256'],
                                     root / op.NOTES, result['later_empty_note_index_bytes_sha256'],
                                     '2026-01-10', confirmed=True)
    assert reviewed['state_counts']['unassigned'] == after['item_count']
    assert reviewed['note_count'] == 0
    roster = assignmentop.inventory(*later_base, confirmed=True)
    assert all(row['assignment_amendment_allowed'] for row in roster['rows'])


def test_pure_bridge_refuses_resigned_invalid_inventory_and_authority(extended_rounds):
    args, before, after, changed, roots, prior = extended_rounds
    files, receipt = op._material(*args)
    result = json.loads(files[op.REPORT])
    template = json.loads(files[op.TEMPLATE])
    for mutate in (
        lambda x: x.update(prior_review_transferred=True),
        lambda x: x.update(later_frozen_inventory_count=x['later_frozen_inventory_count'] + 1),
        lambda x: x['rows'].reverse(),
        lambda x: x['rows'][0].update(subject_sha256='0' * 64),
        lambda x: x['rows'][0].update(action_authorized=True),
        lambda x: x['rows'][0].update(bridge_state='not_a_state'),
        lambda x: x['flag_counts'].update(earlier_review_submitted=999),
        lambda x: x['bridge_state_counts'].update(matched_changed_unassigned=999),
    ):
        bad = deepcopy(result)
        mutate(bad)
        reseal(bad, bridge.PIN)
        with pytest.raises(ValueError):
            bridge.validate(bad, bad[bridge.PIN], template, receipt['later_template_bytes_sha256'])
    modified = deepcopy(template)
    modified['rows'][0].update(state='assigned', owner_label='owner', reviewer_label='reviewer',
                               due_date='2026-01-11')
    pin = bridge.digest(modified)
    bad = deepcopy(result)
    bad['later_template_bytes_sha256'] = pin
    reseal(bad, bridge.PIN)
    with pytest.raises(ValueError):
        bridge.validate(bad, bad[bridge.PIN], modified, pin)


def test_pure_bridge_rejects_replaced_exact_subject_correspondence(extended_rounds):
    args, before, after, changed, roots, prior = extended_rounds
    base = (args[0], args[1], args[4])
    material = queueop._material(base, args[7], args[8], args[9], include_context=True)
    _, initial, initial_pin, prior, final, final_pin, _ = material
    bad = deepcopy(changed)
    bad['rows'][0]['subject'] = {'code': 'invented'}
    reseal(bad, revision.PIN)
    with pytest.raises(ValueError):
        bridge.project(before, args[4], after, args[5], bad, bad[revision.PIN],
                       initial, initial_pin, prior, args[9], final, final_pin)


def test_bridge_output_and_source_boundaries(extended_rounds, tmp_path):
    args, _, _, _, roots, _ = extended_rounds
    result = op.preview(*args, confirmed=True)
    for position in (4, 5, 6, 8, 9):
        bad = list(args)
        bad[position] = '0' * 64
        with pytest.raises(ValueError):
            op.preview(*bad, confirmed=True)
    with pytest.raises(ValueError):
        op.retain(*args, target=roots[-1][0] / 'bridge', expected=result[op.PIN], confirmed=True)
    with pytest.raises(ValueError):
        op.preview(*args, confirmed=False)
    root = tmp_path / 'bridge'
    op.retain(*args, target=root, expected=result[op.PIN], confirmed=True)
    (root / op.TEMPLATE).write_bytes(b'tampered')
    with pytest.raises(ValueError):
        op.retain(*args, target=root, expected=result[op.PIN], verify=True, confirmed=True)


def test_bridge_unified_dispatcher(extended_rounds, capsys):
    args, _, _, _, _, _ = extended_rounds
    expected = op.preview(*args, confirmed=True)[op.PIN]
    flags = ['--earlier-index', str(args[0]), '--earlier-index-sha256', args[1],
             '--later-index', str(args[2]), '--later-index-sha256', args[3],
             '--earlier-followup-sha256', args[4], '--later-followup-sha256', args[5],
             '--revision-sha256', args[6], '--round-index', str(args[7]),
             '--round-index-sha256', args[8], '--rounds-sha256', args[9], '--confirm-local']
    assert cli.main(['customer-pilot-followup-rounds-revision', 'preview', *flags]) == 0
    assert capsys.readouterr().out.strip() == expected
