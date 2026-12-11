from copy import deepcopy
from datetime import datetime

import pytest
from scripts import ci_queue_pressure as p
from scripts import ci_queue_inventory as q
from scripts.ci_batch_audit import digest
from test_ci_queue_inventory import Fake


def spec():
    return {'repository':'owner/repo','repository_id':7,'before_start':'2026-01-01T12:00:00Z',
            'after_start':'2026-01-08T12:00:00Z','interval_seconds':3600,'sample_count':2,
            'tolerance_seconds':60,'protocol_sha256':'c'*64}


def sign(i):
    i['inventory_sha256']=digest({k:v for k,v in i.items() if k!='inventory_sha256'})
    return i


def sample(plan, side, slot, queued):
    at=plan['slots'][slot-1][side]
    i=q.collect(Fake(),now=datetime.fromisoformat(at.replace('Z','+00:00')))
    i['coverage']['queued']['reported_totals']=[queued]
    i['coverage']['queued']['complete_as_reported']=False
    sign(i)
    return {'side':side,'slot':slot,'inventory':i,'inventory_sha256':i['inventory_sha256']}


def inputs(plan):
    return [sample(plan,'before',1,1000),sample(plan,'before',2,800),sample(plan,'after',1,500),sample(plan,'after',2,900)]


def change(row, callback):
    callback(row['inventory'])
    sign(row['inventory'])
    row['inventory_sha256']=row['inventory']['inventory_sha256']


def compare(plan, rows):
    return p.compare(plan,plan['plan_sha256'],rows)


def test_matched_time_windows_use_reported_totals_not_visible_rows():
    plan=p.freeze(spec());r=compare(plan,inputs(plan))
    assert r['comparable_declared_sampling_windows']
    assert r['observed_paired_deltas']['queued_run_count']=={'pairs':2,'mean_paired_difference':-200,
        'median_paired_difference':-200,'lower_after_pairs':1,'higher_after_pairs':1,'equal_pairs':0,'before_mean':900,'after_mean':700}
    assert not r['samples'][0]['before']['enumeration_complete']
    assert not r['causal_improvement_verified'] and not r['api_snapshot_atomic']


@pytest.mark.parametrize('bad',[{'after_start':'2026-01-02T12:00:00Z'},{'after_start':'2026-01-01T12:00:00Z'},
    {'sample_count':0},{'sample_count':169},{'tolerance_seconds':1000},{'interval_seconds':0},{'repository_id':False}])
def test_invalid_or_unmatched_sampling_windows(bad):
    with pytest.raises(ValueError):p.freeze({**spec(),**bad})


def test_missing_sample_does_not_reduce_denominator():
    plan=p.freeze(spec());rows=inputs(plan);rows.pop()
    r=compare(plan,rows)
    assert r['missing_samples']==[{'side':'after','slot':2}]
    assert r['summaries']['after']['expected_sample_count']==2
    assert r['observed_paired_deltas'] is None


@pytest.mark.parametrize('mutation,blocker',[
    (lambda i:i.update(observed_at='2026-01-01T12:02:00Z'),'sample_outside_frozen_window'),
    (lambda i:i.update(main_unchanged_during_scan=False),'main_changed_during_scan'),
    (lambda i:i.update(observed_status_transitions=[{'run_id':1}]),'status_transitions_during_scan'),
    (lambda i:i['coverage']['queued'].update(reported_totals=[1000,999],pages_read=2),'unstable_reported_total:queued'),
    (lambda i:i['coverage']['queued'].update(duplicate_rows=1),'unstable_reported_total:queued'),
    (lambda i:i['coverage']['queued'].update(complete_as_reported=True),'unstable_reported_total:queued'),
    (lambda i:i['coverage']['queued'].update(unique_rows=2),'observed_rows_disagree_with_coverage:queued')])
def test_changed_or_unstable_sample_blocks_paired_delta(mutation,blocker):
    plan=p.freeze(spec());rows=inputs(plan);change(rows[0],mutation)
    r=compare(plan,rows)
    assert blocker in r['blocked_samples'][0]['reasons']
    assert r['observed_paired_deltas'] is None


def test_mismatched_repository_pin_or_duplicate_sample_rejected():
    plan=p.freeze(spec());rows=inputs(plan)
    rows[0]['inventory']['repository_id']=8
    with pytest.raises(ValueError):compare(plan,rows)
    change(rows[0],lambda i:None)
    with pytest.raises(ValueError):compare(plan,rows)
    rows=inputs(plan);rows[1]=deepcopy(rows[0])
    with pytest.raises(ValueError):compare(plan,rows)


def test_changed_plan_rejected_even_with_old_slot_schedule():
    plan=p.freeze(spec());rows=inputs(plan);plan['tolerance_seconds']=120
    with pytest.raises(ValueError):compare(plan,rows)


def test_zero_count_is_known_not_unknown():
    cv={'reported_totals':[0],'unique_rows':0,'duplicate_rows':0,'pages_read':1,'complete_as_reported':True,'atomic_snapshot_verified':False}
    assert p.coverage_count(cv)==0
    cv['reported_totals']=[1]
    assert p.coverage_count(cv) is None
