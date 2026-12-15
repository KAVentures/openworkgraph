from copy import deepcopy
from datetime import datetime, timezone

import pytest
from scripts import ci_throughput_comparison as t
from scripts import ci_batch_supersession as sup
from test_ci_queue_inventory import run, job

NOW = datetime(2026, 1, 1, 13, tzinfo=timezone.utc)


def cohort(pr=9, head='a'*40, unit='source PR', units=2):
    return t.freeze({'repository':'owner/repo','label':'pilot','work_unit':unit,'coverage_review_sha256':'c'*64,
                     'members':[{'pr':pr,'head':head,'units':units,'expected_workflows':[{'id':100,'name':'tests'}]}]})


class Fake:
    repository = 'owner/repo'

    def __init__(self, c, retries=2, speed=600):
        self.member = c['members'][0]
        self.retries = retries
        self.speed = speed
        self.calls = []
        self.list_count = 0
        self.truncated = False
        self.moving = False
        self.ambiguous = False
        self.renamed = False
        self.no_merge = False
        self.empty_jobs = False

    def raw(self, attempt):
        m = self.member
        raw = run(2,'completed',run_attempt=attempt,head_sha=m['head'],
                  conclusion='success' if attempt==self.retries else 'failure')
        raw['pull_requests'][0]['number'] = m['pr']
        raw['pull_requests'][0]['head']['sha'] = m['head']
        return raw

    def get(self, route, **kw):
        self.calls.append((route, kw))
        if route == '':
            return {'id':7,'full_name':self.repository}
        if route.startswith('/pulls/'):
            ref = deepcopy(self.raw(1)['pull_requests'][0])
            return {**ref,'state':'open' if self.no_merge else 'closed','created_at':'2026-01-01T09:00:00Z',
                    'merged_at':None if self.no_merge else '2026-01-01T12:00:00Z','merge_commit_sha':'d'*40}
        if route == '/actions/runs':
            self.list_count += 1
            raw = self.raw(self.retries)
            if self.moving and self.list_count>1:
                raw['updated_at'] = '2026-01-01T11:01:00Z'
            if self.ambiguous:
                raw['pull_requests'] = []
            return {'total_count':2 if self.truncated else 1,'workflow_runs':[raw]}
        parts = route.split('/')
        assert parts[1:5] == ['actions','runs','2','attempts']
        attempt = int(parts[5])
        if len(parts)==6:
            return self.raw(attempt)
        assert parts[6] == 'jobs'
        minutes, seconds = divmod(self.speed, 60)
        jobs = [] if self.empty_jobs else [job(id=attempt+10,run_attempt=attempt,head_sha=self.member['head'],
                    conclusion='success' if attempt==self.retries else 'failure',
                    name='other' if self.renamed else 'pytest',completed_at='2026-01-01T10:%02d:%02dZ'%(31+minutes,seconds))]
        return {'total_count':len(jobs),'jobs':jobs}


def observation(c, **kwargs):
    return t.collect(Fake(c, **kwargs), c, c['cohort_sha256'], now=NOW)


def comparison(a,b,oa=None,ob=None):
    oa = oa or observation(a)
    ob = ob or observation(b)
    return t.compare(a,a['cohort_sha256'],oa,oa['observation_sha256'],b,b['cohort_sha256'],ob,ob['observation_sha256'])


def metrics(c,o):
    return t.observe_metrics(c,c['cohort_sha256'],o,o['observation_sha256'])


def resign(o):
    return sup.signed(t.OBSERVATION,{k:v for k,v in o.items() if k not in ('format','observation_sha256')},'observation_sha256')


def test_exact_history_retains_failed_attempt_and_both_job_costs():
    c=cohort();fake=Fake(c);o=t.collect(fake,c,c['cohort_sha256'],now=NOW)
    row=metrics(c,o)['members'][0]
    assert row['attempts']==2 and row['attempt_conclusions']=={'failure':1,'success':1}
    assert row['runner_job_seconds']==1200 and row['job_queue_seconds']==120
    assert row['time_to_merge_seconds']==10800 and not row['problems']
    assert o['records'][0]['attempts'][1]['run']['reported_queue_wait_seconds'] is None
    assert len([r for r,_ in fake.calls if r.endswith('/jobs')])==2


def test_normalized_observed_delta_not_a_causal_claim():
    a,b=cohort(),cohort(10,'e'*40)
    r=comparison(a,b,ob=observation(b,retries=1,speed=300))
    assert r['comparable_observed_metrics']
    assert r['observed_deltas']['runner_job_seconds_per_unit']=={'before':600,'after':150,'difference':-450,'percent_change':-75}
    assert not r['causal_improvement_verified'] and not r['coverage_equivalence_independently_verified']


@pytest.mark.parametrize('flag,problem',[('truncated','incomplete_run_pages'),('moving','scan_changed'),
    ('ambiguous','ambiguous_run_associations'),('no_merge','not_merged'),('empty_jobs','empty_job_inventory')])
def test_unusable_observations_do_not_claim_improvement(flag,problem):
    a,b=cohort(),cohort(10,'e'*40);fake=Fake(b);setattr(fake,flag,True)
    o=t.collect(fake,b,b['cohort_sha256'],now=NOW)
    assert problem in metrics(b,o)['members'][0]['problems']
    assert comparison(a,b,ob=o)['observed_deltas'] is None


def test_changed_job_signature_or_unit_blocks_comparison():
    a,b=cohort(),cohort(10,'e'*40);fake=Fake(b);fake.renamed=True
    r=comparison(a,b,ob=t.collect(fake,b,b['cohort_sha256'],now=NOW))
    assert 'successful_workflow_job_signatures_differ_or_heterogeneous' in r['comparison_blockers']
    assert comparison(a,cohort(10,'e'*40,'unrelated unit'))['observed_deltas'] is None


def test_missing_history_and_job_timing():
    c=cohort();o=observation(c);o['records'][0]['attempts'].pop(0)
    o['records'][0]['attempts'][0]['jobs'][0]['elapsed_seconds']=None
    r=metrics(c,resign(o))['members'][0]
    assert {'missing_historical_attempt','unknown_runner_job_duration'} <= set(r['problems'])


def test_tampering_and_overlap_rejected():
    c=cohort();o=observation(c);o['records'][0]['attempts'][0]['jobs'][0]['elapsed_seconds']=1
    with pytest.raises(ValueError): metrics(c,o)
    with pytest.raises(ValueError): comparison(c,c)


@pytest.mark.parametrize('field,value',[('units',False),('head','invalid'),('expected_workflows',[])])
def test_invalid_frozen_input(field,value):
    c=cohort();spec={k:v for k,v in c.items() if k not in ('format','cohort_sha256')}
    spec['members'][0][field]=value
    with pytest.raises(ValueError): t.freeze(spec)


def test_mismatched_attempt_rejected():
    class Bad(Fake):
        def raw(self,attempt):
            result=super().raw(attempt)
            if attempt==1: result['workflow_id']=123
            return result
    c=cohort()
    with pytest.raises(ValueError): t.collect(Bad(c),c,c['cohort_sha256'],now=NOW)
