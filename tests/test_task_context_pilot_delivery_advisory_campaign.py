"""Campaign coverage across exact distinct plans, including repeated custody."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_campaign as campaign
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_registration as registration
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_multi_packet import build_packet
from test_task_context_pilot_delivery_advisory_portfolio import register
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def make_portfolio(original, tmp_path, name, spec, registered=None):
    plan = planner.preview(*original, spec, confirmed=True)
    plan_path = tmp_path / (name + '-plan.json')
    planner.export_plan(*original, spec, plan_path, plan[planner.PIN], confirmed=True)
    args = (*original, plan_path, plan[planner.PIN])
    index = tmp_path / (name + '-index.json')
    portfolio.prepare_index(*args, index, confirmed=True)
    value = ws.load_json(index)
    if registered:
        row, descriptor, descriptor_pin = registered
        value['packets'][0].update(state='review_registered', packet_dir=row['packet_dir'],
                                   review_descriptor=str(descriptor.resolve()),
                                   review_descriptor_sha256=descriptor_pin)
    index_pin = pin(index, value)
    args = (*args, index, index_pin)
    bundle = tmp_path / (name + '-portfolio')
    receipt = portfolio.preview(*args, confirmed=True)
    portfolio.export(*args, bundle, receipt[portfolio.PIN], confirmed=True)
    return {'portfolio_id': name, 'plan_path': str(plan_path.resolve()),
            'plan_sha256': plan[planner.PIN], 'index_path': str(index.resolve()),
            'index_sha256': index_pin, 'bundle_path': str(bundle.resolve()),
            'bundle_sha256': receipt[portfolio.PIN]}


def registered(original, tmp_path, name, ordinals, states):
    row = build_packet(tmp_path / name, original, ordinals, states)
    descriptor = tmp_path / (name + '-descriptor.json')
    digest = register(original, row, descriptor)
    return row, descriptor, digest


def declaration(original, rows, tmp_path):
    value = {'format': campaign.INDEX, 'registered_continuity_bundle_sha256': original[3],
             'portfolios': rows}
    path = tmp_path / 'campaign-index.json'
    collector.save(path, ws.json_bytes(value))
    return (*original, path, collector.sha(path.read_bytes())), value


@pytest.fixture
def overlapping(original, tmp_path):
    review = registered(original, tmp_path, 'shared-review', [2, 1],
                        ['investigate_listed_step', 'pending'])
    first = make_portfolio(original, tmp_path, 'first-plan', planner.selection([2, 1]), review)
    second = make_portfolio(original, tmp_path, 'second-plan',
                            planner.selection([2, 1, 3], max_items=2), review)
    return declaration(original, [first, second], tmp_path)


def report(common, target):
    digest = campaign.preview(*common, confirmed=True)[campaign.PIN]
    receipt = campaign.export(*common, target, digest, confirmed=True)
    assert campaign.verify(*common, target, digest, confirmed=True) == receipt
    return ws.load_json(target / campaign.FILES[0])


def test_repeated_exact_custody_is_not_independent(overlapping, tmp_path):
    common, value = overlapping
    target = tmp_path / 'campaign'
    result = report(common, target)
    assert result['original_action_count'] == 3 and result['portfolio_count'] == 2
    assert result['selected_portfolio_observation_count'] == 5
    assert result['repeated_custody_observation_count'] == 2
    first, second, third = result['actions']
    assert first['coverage_state'] == 'registered_pending_only'
    assert second['coverage_state'] == 'declared_review_present'
    assert third['coverage_state'] == 'planned_not_exported_anywhere'
    assert second['selected_portfolio_count'] == 2
    assert second['distinct_exact_custody_count'] == 1
    assert second['declared_review_observation_count'] == 2
    assert second['distinct_custody_with_declared_review_count'] == 1
    assert second['custody_groups'][0]['portfolio_numbers'] == [1, 2]
    assert second['unknown_chain_observation_count'] == 2
    assert second['max_retained_withdrawal_count_in_one_declared_chain'] is None
    assert result['resolved_original_action_count'] == 0
    assert not result['independent_review_verified'] and not result['execution_authorized']
    html = (target / campaign.FILES[1]).read_bytes()
    assert b'shared-review' not in html and b'first-plan' not in html
    assert str(tmp_path).encode() not in html


def test_distinct_plans_preserve_conflicting_declarations(original, tmp_path):
    a = registered(original, tmp_path, 'review-a', [2, 1], ['investigate_listed_step', 'pending'])
    b = registered(original, tmp_path, 'review-b', [3, 2], ['need_more_context', 'decline_advice'])
    first = make_portfolio(original, tmp_path, 'plan-a', planner.selection([2, 1]), a)
    second = make_portfolio(original, tmp_path, 'plan-b', planner.selection([3, 2]), b)
    common, _ = declaration(original, [first, second], tmp_path)
    result = report(common, tmp_path / 'campaign')
    row = result['actions'][1]
    assert row['distinct_exact_custody_count'] == 2
    assert row['repeated_custody_observation_count'] == 0
    assert row['disposition_state'] == 'different_categorical_dispositions'
    assert row['distinct_custody_with_declared_review_count'] == 2
    assert not row['independent_review_verified']


def test_outside_all_plans_remains_visible(original, tmp_path):
    first = make_portfolio(original, tmp_path, 'plan-a', planner.selection([2]))
    second = make_portfolio(original, tmp_path, 'plan-b', planner.selection([2], max_items=1))
    common, _ = declaration(original, [first, second], tmp_path)
    result = report(common, tmp_path / 'campaign')
    assert result['coverage_state_counts']['outside_all_plans'] == 2
    assert result['coverage_state_counts']['planned_not_exported_anywhere'] == 1
    assert result['actions'][0]['observations'] == []
    assert result['actions'][0]['distinct_exact_custody_count'] == 0


@pytest.mark.parametrize('which', [
    'pin', 'source', 'format', 'one_plan', 'too_many', 'duplicate_id',
    'duplicate_plan', 'duplicate_plan_pin', 'duplicate_index', 'duplicate_bundle',
    'duplicate_bundle_pin', 'wrong_plan_pin', 'wrong_index_pin', 'wrong_bundle_pin',
    'relative_path', 'extra_field', 'boolean_id', 'noncanonical',
])
def test_bad_campaign_declaration_refused(overlapping, which):
    common, value = overlapping
    a, b = value['portfolios']
    if which == 'pin':
        digest = '0'*64
    elif which == 'source':
        value['registered_continuity_bundle_sha256'] = '0'*64
    elif which == 'format':
        value['format'] = 'other'
    elif which == 'one_plan':
        value['portfolios'] = [a]
    elif which == 'too_many':
        value['portfolios'] *= 5
    elif which == 'duplicate_id':
        b['portfolio_id'] = a['portfolio_id'].upper()
    elif which == 'duplicate_plan':
        b['plan_path'] = a['plan_path']
    elif which == 'duplicate_plan_pin':
        b['plan_sha256'] = a['plan_sha256']
    elif which == 'duplicate_index':
        b['index_path'] = a['index_path']
    elif which == 'duplicate_bundle':
        b['bundle_path'] = a['bundle_path']
    elif which == 'duplicate_bundle_pin':
        b['bundle_sha256'] = a['bundle_sha256']
    elif which == 'wrong_plan_pin':
        a['plan_sha256'] = '0'*64
    elif which == 'wrong_index_pin':
        a['index_sha256'] = '0'*64
    elif which == 'wrong_bundle_pin':
        a['bundle_sha256'] = '0'*64
    elif which == 'relative_path':
        a['index_path'] = 'relative'
    elif which == 'extra_field':
        a['approved'] = True
    elif which == 'boolean_id':
        a['portfolio_id'] = True
    else:
        common[-2].write_bytes(common[-2].read_bytes() + b' ')
        digest = collector.sha(common[-2].read_bytes())
    if which not in ('pin', 'noncanonical'):
        digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        campaign.preview(*common[:-1], digest, confirmed=True)


@pytest.mark.parametrize('name', portfolio.FILES)
def test_retained_portfolio_tamper_refused(overlapping, name):
    common, value = overlapping
    path = Path(value['portfolios'][1]['bundle_path']) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        campaign.preview(*common, confirmed=True)


@pytest.mark.parametrize('name', campaign.FILES)
def test_saved_campaign_tamper_refused(overlapping, tmp_path, name):
    common, _ = overlapping
    digest = campaign.preview(*common, confirmed=True)[campaign.PIN]
    target = tmp_path / 'campaign'
    campaign.export(*common, target, digest, confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        campaign.verify(*common, target, digest, confirmed=True)


def test_wrong_preview_and_overlap(overlapping, tmp_path):
    common, value = overlapping
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        campaign.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = campaign.preview(*common, confirmed=True)[campaign.PIN]
    protected = Path(value['portfolios'][0]['bundle_path']) / 'nested'
    with pytest.raises(ValueError):
        campaign.export(*common, protected, digest, confirmed=True)
    with pytest.raises(ValueError):
        campaign.preview(*common)


def test_same_custody_conflicting_observations_are_retained():
    rows = [
        {'custody_sha256': 'a'*64, 'packet_sha256': 'b'*64, 'portfolio_number': 1,
         'state': 'human_review_declared', 'human_review_state': 'decline_advice', 'selected_step': None},
        {'custody_sha256': 'a'*64, 'packet_sha256': 'b'*64, 'portfolio_number': 2,
         'state': 'human_review_declared', 'human_review_state': 'need_more_context', 'selected_step': None},
    ]
    groups = campaign._custody_groups(rows)
    assert len(groups) == 1 and groups[0]['different_current_declared_dispositions']
    assert groups[0]['declared_review_observation_count'] == 2
    rows[1]['packet_sha256'] = 'c'*64
    with pytest.raises(ValueError):
        campaign._custody_groups(rows)


def test_tampered_shared_descriptor_invalidates_all_portfolios(overlapping):
    common, value = overlapping
    index = ws.load_json(Path(value['portfolios'][0]['index_path']))
    path = Path(index['packets'][0]['review_descriptor'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        campaign.preview(*common, confirmed=True)


def test_cli_round_trip(overlapping, tmp_path, capsys):
    common, _ = overlapping
    paths, pins, source, source_pin, index, index_pin = common
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--index', str(index), '--index-sha256', index_pin, '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert campaign.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'campaign'), '--bundle-sha256', digest])
    assert campaign.main(['export', *flags]) == 0
    assert campaign.main(['verify', *flags]) == 0
