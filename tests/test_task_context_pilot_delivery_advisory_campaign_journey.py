"""Round trip from an overlapping campaign to a new independently verified plan.

The third portfolio is prepared from an explicit coverage gap, not from an
automatically inferred priority. Existing original review custody is retained.
"""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_batch as prepared
from evals import task_context_pilot_delivery_advisory_campaign as campaign
from evals import task_context_pilot_delivery_advisory_followup as followup
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_portfolio_progress as progress
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_campaign import overlapping, registered
from test_task_context_pilot_delivery_advisory_followup import retained_campaign, gap_plan
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def next_campaign(retained_campaign, tmp_path):
    common, value = retained_campaign
    # Action 1 has a pending review; action 3 has only been planned.
    spec = followup.selection([3, 1], coverage=['registered_pending_only',
                                               'planned_not_exported_anywhere'])
    args = (*common, spec)
    plan_dir = tmp_path / 'next-selection'
    selection_receipt = followup.preview(*args, confirmed=True)
    followup.export(*args, plan_dir, selection_receipt[followup.PIN], confirmed=True)
    plan_path = plan_dir / followup.PLAN_FILE
    plan_args = (*common[:4], plan_path, selection_receipt['packet_plan_sha256'])
    packet_plan = ws.load_json(plan_path)
    assert packet_plan['packets'][0]['original_ordinals'] == [3, 1]
    batch = tmp_path / 'next-batch'
    batch_receipt = prepared.preview(*plan_args, batch, confirmed=True)
    prepared.export(*plan_args, batch, batch_receipt[prepared.PIN], confirmed=True)
    prepared.verify(*plan_args, batch, batch_receipt[prepared.PIN], confirmed=True)
    index = batch / prepared.INDEX
    portfolio_args = (*plan_args, index, batch_receipt['portfolio_index_bytes_sha256'])
    portfolio_dir = tmp_path / 'next-portfolio'
    portfolio_receipt = portfolio.preview(*portfolio_args, confirmed=True)
    portfolio.export(*portfolio_args, portfolio_dir, portfolio_receipt[portfolio.PIN], confirmed=True)
    new_row = {'portfolio_id': 'followup-plan', 'plan_path': str(plan_path.resolve()),
               'plan_sha256': selection_receipt['packet_plan_sha256'],
               'index_path': str(index.resolve()), 'index_sha256': portfolio_args[-1],
               'bundle_path': str(portfolio_dir.resolve()), 'bundle_sha256': portfolio_receipt[portfolio.PIN]}
    declared = copy.deepcopy(value)
    declared['portfolios'].append(new_row)
    new_index = tmp_path / 'next-campaign-index.json'
    collector.save(new_index, ws.json_bytes(declared))
    new_args = (*common[:4], new_index, collector.sha(new_index.read_bytes()))
    new_bundle = tmp_path / 'next-campaign'
    new_receipt = campaign.preview(*new_args, confirmed=True)
    campaign.export(*new_args, new_bundle, new_receipt[campaign.PIN], confirmed=True)
    return {
        'original_campaign': common, 'selection_args': args, 'selection_dir': plan_dir,
        'selection_receipt': selection_receipt, 'plan_args': plan_args, 'batch': batch,
        'batch_receipt': batch_receipt, 'portfolio_args': portfolio_args,
        'portfolio_dir': portfolio_dir, 'portfolio_receipt': portfolio_receipt,
        'campaign_args': new_args, 'campaign_bundle': new_bundle, 'campaign_receipt': new_receipt,
        'declaration': declared,
    }


def test_followup_becomes_third_portfolio_without_double_counting_originals(next_campaign):
    j = next_campaign
    receipt = j['campaign_receipt']
    assert campaign.verify(*j['campaign_args'], j['campaign_bundle'], receipt[campaign.PIN],
                           confirmed=True) == receipt
    old_report = ws.load_json(j['original_campaign'][-2] / campaign.FILES[0])
    new_report = ws.load_json(j['campaign_bundle'] / campaign.FILES[0])
    assert old_report['portfolio_count'] == 2 and new_report['portfolio_count'] == 3
    assert old_report['original_action_count'] == new_report['original_action_count'] == 3
    assert old_report['selected_portfolio_observation_count'] == 5
    assert new_report['selected_portfolio_observation_count'] == 7
    assert old_report['repeated_custody_observation_count'] == new_report['repeated_custody_observation_count'] == 2
    first, second, third = new_report['actions']
    assert first['coverage_state'] == 'registered_pending_only'
    assert first['distinct_exact_custody_count'] == 2
    assert first['selected_portfolio_count'] == 3
    assert second['coverage_state'] == 'declared_review_present'
    assert second == old_report['actions'][1]
    assert third['coverage_state'] == 'exported_not_registered'
    assert third['declared_review_observation_count'] == 0
    assert [r['portfolio_number'] for r in third['observations']] == [2, 3]
    assert new_report['resolved_original_action_count'] == 0
    assert not new_report['independent_review_verified']
    assert not new_report['execution_authorized']


def test_prior_campaign_is_unchanged_after_followup(next_campaign):
    j = next_campaign
    common = j['original_campaign']
    assert campaign.verify(*common[:-2], common[-2], common[-1], confirmed=True)[campaign.PIN] == common[-1]
    assert followup.verify(*j['selection_args'], j['selection_dir'],
                           j['selection_receipt'][followup.PIN], confirmed=True) == j['selection_receipt']
    assert prepared.verify(*j['plan_args'], j['batch'],
                           j['batch_receipt'][prepared.PIN], confirmed=True) == j['batch_receipt']
    assert portfolio.verify(*j['portfolio_args'], j['portfolio_dir'],
                            j['portfolio_receipt'][portfolio.PIN], confirmed=True) == j['portfolio_receipt']


def test_new_campaign_supports_second_gap_selection(next_campaign, tmp_path):
    j = next_campaign
    common = (*j['campaign_args'], j['campaign_bundle'], j['campaign_receipt'][campaign.PIN])
    args = (*common, followup.selection(all_matches=True, coverage=['exported_not_registered']))
    target = tmp_path / 'second-selection'
    digest = followup.preview(*args, confirmed=True)[followup.PIN]
    followup.export(*args, target, digest, confirmed=True)
    value = ws.load_json(target / followup.REPORT_FILE)
    assert value['selected_original_ordinals'] == [3]
    assert value['matching']['action_count'] == 1
    assert value['not_matching']['action_count'] == 2
    assert not value['priority_inferred']


@pytest.mark.parametrize('which', ['new_packet', 'new_index', 'old_portfolio'])
def test_tampering_invalidates_new_campaign(next_campaign, which):
    j = next_campaign
    if which == 'new_packet':
        path = j['batch'] / j['batch_receipt']['packets'][0]['relative_directory'] / advisory.FILES[0]
    elif which == 'new_index':
        path = j['portfolio_args'][-2]
    else:
        path = Path(j['declaration']['portfolios'][0]['bundle_path']) / portfolio.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        campaign.verify(*j['campaign_args'], j['campaign_bundle'],
                        j['campaign_receipt'][campaign.PIN], confirmed=True)


def test_same_plan_cannot_be_registered_as_another_distinct_campaign_member(next_campaign, tmp_path):
    j = next_campaign
    value = copy.deepcopy(j['declaration'])
    duplicate = dict(value['portfolios'][-1], portfolio_id='copied-followup')
    value['portfolios'].append(duplicate)
    path = tmp_path / 'duplicate-campaign.json'
    collector.save(path, ws.json_bytes(value))
    with pytest.raises(ValueError):
        campaign.preview(*j['campaign_args'][:4], path, collector.sha(path.read_bytes()), confirmed=True)


def test_followup_does_not_transfer_previous_response_custody(next_campaign):
    j = next_campaign
    index = ws.load_json(j['portfolio_args'][-2])
    assert index['packets'][0]['state'] == 'exported'
    assert index['packets'][0]['review_descriptor'] is None
    assert index['packets'][0]['review_descriptor_sha256'] is None
    assert index['packets'][0]['revision_chain'] is None
    report = ws.load_json(j['portfolio_dir'] / portfolio.FILES[0])
    assert all(r['human_review_state'] is None for r in report['actions'])
    assert report['action_state_counts']['human_review_declared'] == 0
