"""Follow-up planning preserves explicit coverage gaps and existing packet custody."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_batch as prepared
from evals import task_context_pilot_delivery_advisory_campaign as campaign
from evals import task_context_pilot_delivery_advisory_followup as followup
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_campaign import overlapping
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def retained_campaign(overlapping, tmp_path):
    common, value = overlapping
    target = tmp_path / 'campaign'
    digest = campaign.preview(*common, confirmed=True)[campaign.PIN]
    campaign.export(*common, target, digest, confirmed=True)
    return (*common, target, digest), value


@pytest.fixture
def gap_plan(retained_campaign, tmp_path):
    common, value = retained_campaign
    spec = followup.selection(all_matches=True, coverage=['registered_pending_only',
                                                         'planned_not_exported_anywhere'])
    args = (*common, spec)
    target = tmp_path / 'followup'
    receipt = followup.preview(*args, confirmed=True)
    followup.export(*args, target, receipt[followup.PIN], confirmed=True)
    return args, target, receipt


def test_followup_plan_round_trip(gap_plan):
    args, target, receipt = gap_plan
    assert followup.verify(*args, target, receipt[followup.PIN], confirmed=True) == receipt
    value = ws.load_json(target / followup.REPORT_FILE)
    plan = ws.load_json(target / followup.PLAN_FILE)
    assert value['original']['action_count'] == 3
    assert value['matching']['action_count'] == value['selected']['action_count'] == 2
    assert value['deferred']['action_count'] == 0 and value['not_matching']['action_count'] == 1
    assert value['selected_original_ordinals'] == [1, 3]
    assert [r['selection_state'] for r in value['actions']] == ['selected', 'not_matching', 'selected']
    assert value['packet_plan_sha256'] == plan[planner.PIN] == receipt['packet_plan_sha256']
    assert value['packet_plan_available'] and not value['priority_inferred']
    assert value['fresh_source_recomputation_performed']
    assert not value['execution_authorized'] and not value['external_distribution_authorized']
    assert value['resolved_original_action_count'] == 0
    assert receipt['files'][followup.PLAN_FILE] == collector.sha((target / followup.PLAN_FILE).read_bytes())


def test_followup_plan_works_with_original_batch_and_portfolio(gap_plan, tmp_path):
    args, target, receipt = gap_plan
    common = (*args[:4], target / followup.PLAN_FILE, receipt['packet_plan_sha256'])
    batch_target = tmp_path / 'prepared'
    digest = prepared.preview(*common, batch_target, confirmed=True)[prepared.PIN]
    batch_receipt = prepared.export(*common, batch_target, digest, confirmed=True)
    assert batch_receipt['selected']['action_count'] == 2
    index_args = (*common, batch_target / prepared.INDEX, batch_receipt['portfolio_index_bytes_sha256'])
    result = portfolio.preview(*index_args, confirmed=True)
    assert result['execution_authorized'] is False


def test_explicit_subset_retains_matching_deferred(retained_campaign, tmp_path):
    common, _ = retained_campaign
    spec = followup.selection([3], coverage=['registered_pending_only', 'planned_not_exported_anywhere'])
    args = (*common, spec)
    receipt = followup.preview(*args, confirmed=True)
    target = tmp_path / 'followup'
    followup.export(*args, target, receipt[followup.PIN], confirmed=True)
    value = ws.load_json(target / followup.REPORT_FILE)
    assert value['matching']['action_count'] == 2
    assert value['deferred']['action_count'] == 1
    assert value['selected_original_ordinals'] == [3]
    assert [r['selection_state'] for r in value['actions']] == [
        'matching_deferred', 'not_matching', 'selected']
    for field, counts in value['matching'].items():
        if isinstance(counts, dict):
            assert all(n == value['selected'][field][k] + value['deferred'][field][k]
                       for k, n in counts.items())


def test_explicit_order_preserved_and_reused_plan_reported(retained_campaign, tmp_path):
    common, _ = retained_campaign
    args = (*common, followup.selection([2, 1]))
    receipt = followup.preview(*args, confirmed=True)
    target = tmp_path / 'followup'
    followup.export(*args, target, receipt[followup.PIN], confirmed=True)
    value = ws.load_json(target / followup.REPORT_FILE)
    assert value['selected_original_ordinals'] == [2, 1]
    assert value['plan_already_present_in_campaign']
    assert value['packet_reuse_observations'][0]['exact_custody_already_in_campaign']
    assert value['packet_reuse_observations'][0]['minimized_packet_bytes_already_in_campaign']
    assert not value['independent_review_verified']


def test_empty_filter_does_not_invent_packet_plan(retained_campaign, tmp_path):
    common, _ = retained_campaign
    args = (*common, followup.selection(all_matches=True, coverage=['outside_all_plans']))
    receipt = followup.preview(*args, confirmed=True)
    target = tmp_path / 'followup'
    followup.export(*args, target, receipt[followup.PIN], confirmed=True)
    assert followup.verify(*args, target, receipt[followup.PIN], confirmed=True) == receipt
    value = ws.load_json(target / followup.REPORT_FILE)
    assert not value['packet_plan_available'] and receipt['packet_plan_sha256'] is None
    assert value['matching']['action_count'] == 0 and value['packet_count'] == 0
    assert not (target / followup.PLAN_FILE).exists()
    assert value['not_matching']['action_count'] == 3


@pytest.mark.parametrize('filters,expected', [
    ({'history': ['unknown_only']}, [1, 2, 3]),
    ({'history': ['all_verified_declared']}, []),
    ({'require_flags': ['repeated_custody_present']}, [1, 2]),
    ({'require_flags': ['prior_review_no_longer_current_present']}, []),
    ({'coverage': ['declared_review_present'], 'disposition': ['one_distinct_categorical_disposition']}, [2]),
    ({'coverage': ['registered_pending_only'], 'disposition': ['different_categorical_dispositions']}, []),
])
def test_categorical_filters_do_not_infer_unknown_history(retained_campaign, filters, expected):
    common, _ = retained_campaign
    original, report = followup._source(common[:4], *common[4:])
    result, plan = followup._project(original, common[3], report, common[-1],
                                    followup.selection(all_matches=True, **filters))
    assert result['selected_original_ordinals'] == expected
    assert result['packet_plan_available'] == bool(expected)


@pytest.mark.parametrize('ordinals', [None, [], [True], [0], [1, 1], [1.0], ['1']])
def test_bad_ordinals(ordinals):
    with pytest.raises((ValueError, TypeError)):
        followup.selection(ordinals)


@pytest.mark.parametrize('filters', [
    {'coverage': ['approved']}, {'disposition': ['independent']},
    {'history': ['complete']}, {'require_flags': ['execution_authorized']},
    {'coverage': ['registered_pending_only'] * 2}, {'unknown': []},
    {'max_items': 0}, {'max_packet_bytes': 1}, {'max_packets': 13},
])
def test_bad_filters_and_limits(filters):
    with pytest.raises(ValueError):
        followup.selection([1], **filters)


def test_all_matches_requires_explicit_filter():
    with pytest.raises(ValueError):
        followup.selection(all_matches=True)
    with pytest.raises(ValueError):
        followup.selection([1], all_matches=True, coverage=['registered_pending_only'])


def test_explicit_selection_must_match_filter(retained_campaign):
    common, _ = retained_campaign
    with pytest.raises(ValueError):
        followup.preview(*common, followup.selection([2], coverage=['registered_pending_only']),
                         confirmed=True)


def test_capacity_refuses_without_truncating(retained_campaign):
    common, _ = retained_campaign
    spec = followup.selection(all_matches=True, history=['unknown_only'], max_items=1, max_packets=2)
    with pytest.raises(ValueError):
        followup.preview(*common, spec, confirmed=True)


@pytest.mark.parametrize('name', [followup.SPEC_FILE, followup.REPORT_FILE,
                                 followup.PLAN_FILE, followup.RECEIPT_FILE])
def test_saved_followup_tamper_refused(gap_plan, name):
    args, target, receipt = gap_plan
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        followup.verify(*args, target, receipt[followup.PIN], confirmed=True)


@pytest.mark.parametrize('name', campaign.FILES)
def test_retained_campaign_tamper_refused(retained_campaign, name):
    common, _ = retained_campaign
    path = common[-2] / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        followup.preview(*common, followup.selection([1]), confirmed=True)


def test_underlying_review_change_invalidates_followup(retained_campaign):
    common, value = retained_campaign
    index = ws.load_json(Path(value['portfolios'][0]['index_path']))
    path = Path(index['packets'][0]['review_descriptor'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        followup.preview(*common, followup.selection([1]), confirmed=True)


def test_wrong_preview_and_overlap(retained_campaign, tmp_path):
    common, _ = retained_campaign
    args = (*common, followup.selection([1]))
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        followup.export(*args, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = followup.preview(*args, confirmed=True)[followup.PIN]
    with pytest.raises(ValueError):
        followup.export(*args, common[-2] / 'nested', digest, confirmed=True)
    with pytest.raises(ValueError):
        followup.preview(*args)


def test_cli_round_trip(retained_campaign, tmp_path, capsys):
    common, _ = retained_campaign
    paths, pins, source, source_pin, index, index_pin, bundle, bundle_pin = common
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--campaign-index', str(index), '--campaign-index-sha256', index_pin,
             '--campaign', str(bundle), '--campaign-sha256', bundle_pin, '--confirm-local',
             '--all-matches', '--coverage', 'registered_pending_only']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert followup.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'followup'), '--bundle-sha256', digest])
    assert followup.main(['export', *flags]) == 0
    assert followup.main(['verify', *flags]) == 0
