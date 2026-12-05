"""Operator journey across the actual independently pinned advisory artifacts.

The original source fixture supplies deterministic registered continuity.
All subsequent preparation, local intake, history, review, registration
and progress APIs are exercised without mocking their implementation.
"""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_batch as prepared
from evals import task_context_pilot_delivery_advisory_comparison as comparison
from evals import task_context_pilot_delivery_advisory_history as history
from evals import task_context_pilot_delivery_advisory_human_review as human
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_portfolio_progress as progress
from evals import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from evals import task_context_pilot_delivery_advisory_registration as registration
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_intake import build_round
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_continuity_advisory import response
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def journey(original, tmp_path):
    spec = planner.selection([2, 1], max_items=2)
    plan = planner.preview(*original, spec, confirmed=True)
    plan_path = tmp_path / 'plan.json'
    planner.export_plan(*original, spec, plan_path, plan[planner.PIN], confirmed=True)
    plan_args = (*original, plan_path, plan[planner.PIN])
    target = tmp_path / 'prepared'
    receipt = prepared.preview(*plan_args, target, confirmed=True)
    prepared.export(*plan_args, target, receipt[prepared.PIN], confirmed=True)
    prepared.verify(*plan_args, target, receipt[prepared.PIN], confirmed=True)
    base_index = target / prepared.INDEX
    portfolio_args = (*plan_args, base_index, receipt['portfolio_index_bytes_sha256'])
    packet_dir = target / receipt['packets'][0]['relative_directory']
    packet = packet_dir / advisory.FILES[0]
    packet_value = ws.load_json(packet)
    custody = ws.load_json(packet_dir / advisory.FILES[1])
    packet_pin = custody['packet_sha256']
    roster_path = tmp_path / 'roster.json'
    roster_pin = comparison.template(packet, packet_pin, ['member-a', 'member-b', 'member-c'],
                                     roster_path, confirmed=True)
    roster = (packet, packet_pin, roster_path, roster_pin)
    return_value = response(packet_value, custody)
    round_rows, original_returns = [], []
    for rid, states, disagree in (
            ('journey-first', ['returned', 'returned', 'declared_failed'], True),
            ('journey-second', ['returned'] * 3, False)):
        args, _, paths = build_round((roster, return_value), tmp_path, rid, states,
                                     disagree=disagree)
        round_receipt = intake.preview(*args, confirmed=True)
        bundle = tmp_path / (rid + '-bundle')
        intake.export(*args, bundle, round_receipt[intake.PIN], confirmed=True)
        round_rows.append({'round_id': rid, 'declaration_path': str(args[-2].resolve()),
                           'declaration_sha256': args[-1], 'intake_bundle': str(bundle.resolve()),
                           'intake_bundle_sha256': round_receipt[intake.PIN]})
        original_returns.extend(paths)
    history_spec = tmp_path / 'history-spec.json'
    collector.save(history_spec, ws.json_bytes({
        'format': intake.HISTORY_SPEC, 'packet_sha256': packet_pin,
        'roster_bytes_sha256': roster_pin, 'rounds': round_rows,
    }))
    intake_args = (*roster, history_spec, collector.sha(history_spec.read_bytes()))
    history_index = tmp_path / 'history-index.json'
    index_pin = intake.preview_history(*intake_args, confirmed=True)
    intake.export_history(*intake_args, history_index, index_pin, confirmed=True)
    history_args = (packet, packet_pin, history_index, index_pin)
    history_target = tmp_path / 'history'
    history_pin = history.preview(*history_args, confirmed=True)[history.PIN]
    history.export(*history_args, history_target, history_pin, confirmed=True)
    human_args = (*history_args, history_target, history_pin)
    template = tmp_path / 'template.json'
    review = human.template(*human_args, template, confirmed=True)
    human_args = (*human_args, template, review[human.TEMPLATE_PIN])
    declaration = tmp_path / 'declaration.json'
    human.declaration_template(*human_args, declaration, confirmed=True)
    value = ws.load_json(declaration)
    note = tmp_path / 'human-note.txt'
    collector.save(note, b'Local reviewer chose an investigation, not approval.')
    value['items'][0].update(state='investigate_listed_step', reviewer_id='local-reviewer',
                             review_date='2026-03-01',
                             selected_step=review['items'][0]['allowed_review_steps'][0],
                             note_path=str(note.resolve()), note_bytes_sha256=collector.sha(note.read_bytes()))
    declaration_pin = pin(declaration, value)
    human_args = (*human_args, declaration, declaration_pin)
    human_target = tmp_path / 'human-review'
    human_pin = human.preview(*human_args, confirmed=True)[human.PIN]
    human.export(*human_args, human_target, human_pin, confirmed=True)
    descriptor = tmp_path / 'packet-review.json'
    artifact_paths = [packet_dir, history_index, history_target, template, declaration, human_target]
    artifact_pins = [custody[advisory.PIN], index_pin, history_pin, review[human.TEMPLATE_PIN],
                     declaration_pin, human_pin]
    registered = registration.record(*original, 'journey-packet', artifact_paths, artifact_pins,
                                     descriptor, confirmed=True)
    patch = tmp_path / 'portfolio-update.json'
    update = progress.patch_template(*portfolio_args, [1], patch, confirmed=True)
    current = ws.load_json(base_index)['packets'][0]
    current.update(state='review_registered', review_descriptor=str(descriptor.resolve()),
                   review_descriptor_sha256=registered[registration.PIN])
    update['changes'][0]['replacement'] = current
    patch_pin = pin(patch, update)
    update_args = (*portfolio_args, patch, patch_pin)
    update_receipt = progress.preview(*update_args, confirmed=True)
    update_target = tmp_path / 'progress'
    progress.export(*update_args, update_target, update_receipt[progress.PIN], confirmed=True)
    updated_args = (*plan_args, update_target / progress.FILES[0],
                    update_receipt['revised_index_bytes_sha256'])
    report_target = tmp_path / 'portfolio'
    report_pin = portfolio.preview(*updated_args, confirmed=True)[portfolio.PIN]
    portfolio.export(*updated_args, report_target, report_pin, confirmed=True)
    return {
        'plan_args': plan_args, 'batch_target': target, 'batch_receipt': receipt,
        'portfolio_args': portfolio_args, 'update_args': update_args, 'update_receipt': update_receipt,
        'update_target': update_target, 'updated_args': updated_args,
        'report_target': report_target, 'report_pin': report_pin,
        'original_returns': original_returns, 'note': note, 'descriptor': descriptor,
        'registered': registered, 'packet_dir': packet_dir, 'intake_args': intake_args,
        'history_index': history_index, 'history_index_pin': index_pin,
    }


def test_full_operator_journey(journey):
    j = journey
    assert progress.verify(*j['update_args'], j['update_target'],
                           j['update_receipt'][progress.PIN], confirmed=True) == j['update_receipt']
    assert portfolio.verify(*j['updated_args'], j['report_target'], j['report_pin'],
                            confirmed=True)[portfolio.PIN] == j['report_pin']
    report = ws.load_json(j['report_target'] / portfolio.FILES[0])
    assert report['action_state_counts'] == {
        'outside_plan': 1, 'planned_not_exported': 0, 'packet_exported': 0,
        'review_pending': 1, 'human_review_declared': 1}
    assert [r['state'] for r in report['actions']] == [
        'review_pending', 'human_review_declared', 'outside_plan']
    assert 'retained_disagreement' in report['actions'][1]['retained_advisory_concerns']
    assert report['actions'][1]['selected_step'] in report['actions'][1]['original_review_steps']
    assert report['actions'][1]['chain_state'] == 'not_declared'
    assert report['actions'][2]['packet_number'] is None
    assert report['resolved_original_action_count'] == 0
    assert not report['execution_authorized'] and not report['external_distribution_authorized']
    assert all(not row['original_action_resolved'] for row in report['actions'])
    assert ws.load_json(j['batch_target'] / prepared.INDEX)['packets'][0]['state'] == 'exported'
    assert prepared.verify(*j['plan_args'], j['batch_target'],
                           j['batch_receipt'][prepared.PIN], confirmed=True) == j['batch_receipt']


def test_same_registered_review_can_use_existing_reconciliation(journey, tmp_path):
    j = journey
    original = j['plan_args'][:4]
    args = (*original, [j['descriptor']], [j['registered'][registration.PIN]])
    digest = registration.preview_index(*args, confirmed=True)
    path = tmp_path / 'reconciliation-index.json'
    registration.export_index(*args, path, digest, confirmed=True)
    receipt = reconciliation.preview(*original, path, digest, confirmed=True)
    target = tmp_path / 'reconciliation'
    reconciliation.export(*original, path, digest, target, receipt[reconciliation.PIN], confirmed=True)
    report = ws.load_json(target / reconciliation.FILES[0])
    assert report['selected_original_action_count'] == 2
    assert report['coverage_state_counts']['not_selected'] == 1
    assert report['resolved_original_action_count'] == 0


@pytest.mark.parametrize('which', ['earlier_return', 'later_return', 'note', 'descriptor', 'custody'])
def test_tampering_invalidates_progress_and_portfolio(journey, which):
    j = journey
    path = {'earlier_return': j['original_returns'][0], 'later_return': j['original_returns'][-1],
            'note': j['note'], 'descriptor': j['descriptor'],
            'custody': j['packet_dir'] / advisory.FILES[1]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        progress.verify(*j['update_args'], j['update_target'],
                        j['update_receipt'][progress.PIN], confirmed=True)
    with pytest.raises(ValueError):
        portfolio.verify(*j['updated_args'], j['report_target'], j['report_pin'], confirmed=True)


def test_intake_history_index_can_be_verified_after_review(journey):
    j = journey
    assert intake.verify_history(*j['intake_args'], j['history_index'],
                                 j['history_index_pin'], confirmed=True) == j['history_index_pin']
