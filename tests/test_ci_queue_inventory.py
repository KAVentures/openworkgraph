from datetime import datetime, timezone
import copy
import pytest
from scripts import ci_queue_inventory as q

NOW=datetime(2026,1,1,12,tzinfo=timezone.utc)
SHA='a'*40


def run(ident=1,status='queued',**kwargs):
    return {'id':ident,'workflow_id':100,'name':'tests','head_sha':SHA,'head_branch':'feature',
            'event':'pull_request','head_repository':{'id':7},'run_attempt':1,'status':status,
            'conclusion':'success' if status=='completed' else None,'created_at':'2026-01-01T10:00:00Z',
            'run_started_at':'2026-01-01T10:30:00Z','updated_at':'2026-01-01T11:00:00Z',
            'pull_requests':[{'number':9,'head':{'ref':'feature','sha':SHA,'repo':{'id':7}},
                              'base':{'ref':'main','sha':'b'*40,'repo':{'id':7}}}],**kwargs}


def job(**kwargs):
    return {'id':5,'run_id':2,'head_sha':SHA,'run_attempt':1,'name':'pytest','status':'completed',
            'conclusion':'success','labels':['ubuntu-latest'],'created_at':'2026-01-01T10:30:00Z',
            'started_at':'2026-01-01T10:31:00Z','completed_at':'2026-01-01T10:41:00Z',
            'steps':[{'number':1,'name':'Test','status':'completed','conclusion':'success',
                      'started_at':'2026-01-01T10:32:00Z','completed_at':'2026-01-01T10:40:00Z'}],**kwargs}


class Fake:
    repository='owner/repo'
    def __init__(self):self.calls=[];self.main_calls=0
    def get(self,path,**query):
        self.calls.append((path,query))
        if path=='':return {'id':7,'full_name':self.repository}
        if path=='/branches/main':self.main_calls+=1;return {'commit':{'sha':'b'*40}}
        if path=='/actions/runs':
            data={'queued':[run()], 'completed':[run(2,'completed')]}.get(query['status'],[])
            return {'total_count':len(data),'workflow_runs':data}
        if path=='/actions/runs/2/attempts/1/jobs':return {'total_count':1,'jobs':[job()]}
        raise AssertionError(path)


def test_read_only_inventory_and_real_timing_arithmetic():
    fake=Fake();r=q.collect(fake,now=NOW)
    assert r['main_unchanged_during_scan'] and not r['writes_performed']
    assert r['summary']['status_counts']=={'queued':1,'completed':1}
    queued=next(x for x in r['runs'] if x['status']=='queued')
    assert queued['queue_age_seconds']==7200 and queued['reported_queue_wait_seconds'] is None
    group=r['job_groups'][0];assert group['jobs'][0]['elapsed_seconds']==600
    assert group['jobs'][0]['queue_wait_seconds']==60 and group['jobs'][0]['steps'][0]['elapsed_seconds']==480
    assert r['summary']['observed_job_elapsed']['sum_seconds']==600
    assert not r['summary']['billed_runner_minutes_verified']
    assert q.validate_inventory(r,r['inventory_sha256'])==r
    assert fake.main_calls==2


def test_truncated_and_duplicate_pages_not_complete():
    class Pages:
        def get(self,path,**query):return {'total_count':250,'runs':[{'id':i} for i in range(1,101)]}
    rows,coverage=q.pages(Pages(),'/actions/runs','runs',max_pages=2)
    assert len(rows)==100 and coverage['duplicate_rows']==100 and not coverage['complete_as_reported']


def test_count_change_not_complete():
    class Pages:
        def get(self,path,**query):
            n=query['page'];return {'total_count':101 if n==1 else 100,'runs':[{'id':i} for i in range(1,101)] if n==1 else []}
    _,coverage=q.pages(Pages(),'/actions/runs','runs',max_pages=2)
    assert not coverage['complete_as_reported'] and coverage['reported_totals']==[101,100]


def test_changed_main_is_visible():
    class Moving(Fake):
        def get(self,path,**query):
            v=super().get(path,**query)
            if path=='/branches/main' and self.main_calls==2:v['commit']['sha']='c'*40
            return v
    r=q.collect(Moving(),now=NOW);assert not r['main_unchanged_during_scan']


@pytest.mark.parametrize('bad',[{'head_sha':'z'*40},{'run_attempt':False},{'status':'bogus'}, {'conclusion':'success'}, {'created_at':'2026-01-01T10:00:00'}])
def test_bad_run_metadata(bad):
    with pytest.raises(ValueError):q.run_row(run(**bad),q.iso(NOW))


@pytest.mark.parametrize('bad',[{'run_id':99},{'run_attempt':2},{'head_sha':'b'*40},{'steps':[{'number':1},{'number':1}]}])
def test_bad_job_lineage(bad):
    with pytest.raises(ValueError):q.job_row(job(**bad),q.run_row(run(2,'completed'),q.iso(NOW)))


def test_negative_or_missing_durations_are_unknown():
    assert q.seconds('2026-01-01T12:00:00Z','2026-01-01T11:00:00Z') is None
    assert q.seconds(None,'2026-01-01T11:00:00Z') is None
    assert q.distribution([1,2,None,10])['p90_seconds']==10


def test_report_pin_and_json_duplicate_check():
    r=q.collect(Fake(),now=NOW);pin=r['inventory_sha256'];r['main_sha_after']='c'*40
    with pytest.raises(ValueError):q.validate_inventory(r,pin)
    with pytest.raises(ValueError):q.strict_json('{"a":1,"a":2}')


@pytest.mark.parametrize('name',['https://evil/repo','owner/repo/extra','owner/../repo'])
def test_bad_repo(name):
    with pytest.raises(ValueError):q.Api(name)
