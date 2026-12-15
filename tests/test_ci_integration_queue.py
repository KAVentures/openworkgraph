import copy
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import pytest
from scripts import ci_integration_queue as q
from scripts import ci_batch_supersession as sup
from scripts import ci_batch_audit as tree
from test_ci_batch_supersession import fixture, repin, MAIN, CAND, SOURCE, ref, pr


def variant(index,lane=None,source_pr=None):
    selection,audit,snapshot=fixture()
    n=10+index*2;m=n+1;head=('%040x'%(100+index*2));src=('%040x'%(101+index*2))
    if source_pr is not None:n=source_pr
    audit.update(candidate_sha=head,sources=[{'pr':n,'head':src,'candidate_contains_source':True}]);repin(audit,'audit_sha256')
    spec={k:v for k,v in selection.items() if k not in ('format','selection_sha256')}
    spec.update(lane=lane or 'lane'+str(index),candidate_pr=m,candidate_head=head,audit_sha256=audit['audit_sha256'],
                sources=[{'pr':n,'head':src,'owner_release_ref':'3'*64,'review_clear_ref':'4'*64}])
    selection=sup.freeze_selection(spec)
    candidate=pr(m,head,'candidate'+str(index),False);candidate['draft']=True
    source=pr(n,src,'source'+str(index),False)
    branches={'refs':[ref(n,src,'source'+str(index)),ref(m,head,'candidate'+str(index))],
              'coverage':{'complete_as_reported':True}}
    snapshot.update(selection_sha256=selection['selection_sha256'],pull_requests=[candidate,source],
                    final_pull_requests=copy.deepcopy([candidate,source]),open_branches=branches,
                    final_open_branches=copy.deepcopy(branches),runs={str(m):[],str(n):[]},
                    run_coverage={str(m):{'complete_as_reported':True},str(n):{'complete_as_reported':True}})
    repin(snapshot,'snapshot_sha256')
    return selection,audit,snapshot


@pytest.fixture
def registry(tmp_path):return q.Registry.initialize(tmp_path/'queue.db','owner/repo',MAIN,2)


def register(reg,data,rev):s,a,_=data;return reg.register(s,s['selection_sha256'],a,rev)


def reserve(reg,data,rev):s,_,r=data;return reg.reserve(s['selection_sha256'],rev,r,r['snapshot_sha256'])


def test_select_reserve_two_slots_and_release(registry):
    a,b,c=[variant(i) for i in range(3)]
    for i,d in enumerate((a,b,c)):register(registry,d,i)
    reserve(registry,a,3);reserve(registry,b,4)
    with pytest.raises(ValueError,match='No validation slot'):reserve(registry,c,5)
    assert registry.status()['reserved_slots']==2
    registry.retire(a[0]['selection_sha256'],5,'5'*64)
    reserve(registry,c,6);status=registry.status()
    assert status['revision']==7 and status['reserved_slots']==2 and len(status['events'])==7
    assert not status['merge_authorized'] and not status['remote_ci_dispatched']


def test_lane_and_source_collisions_fail(registry):
    a=variant(1);register(registry,a,0)
    with pytest.raises(ValueError,match='lane'):register(registry,variant(2,lane='LANE1'),1)
    with pytest.raises(ValueError,match='source or candidate'):register(registry,variant(3,source_pr=a[0]['sources'][0]['pr']),1)
    assert registry.status()['revision']==1


def test_compare_and_swap_concurrent_claim(registry):
    a,b=variant(0),variant(1);register(registry,a,0);register(registry,b,1)
    def attempt(data):
        try:reserve(registry,data,2);return True
        except ValueError:return False
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(attempt,(a,b)))
    assert sorted(results)==[False,True] and registry.status()['reserved_slots']==1


def test_main_movement_invalidates_every_active_selection(registry):
    a,b=variant(0),variant(1);register(registry,a,0);register(registry,b,1);reserve(registry,a,2)
    registry.refresh_main('d'*40,3,'5'*64);status=registry.status()
    assert status['reserved_slots']==0 and status['main_sha']=='d'*40
    assert {r['state'] for r in status['batches']}=={'stale'}
    with pytest.raises(ValueError):register(registry,variant(2),4)


def test_source_movement_is_stale_not_reserved(registry):
    d=variant(0);register(registry,d,0);s,_,r=d
    r['final_pull_requests'][1]['head']['sha']='d'*40;repin(r,'snapshot_sha256')
    with pytest.raises(ValueError):reserve(registry,d,1)
    registry.mark_stale(s['selection_sha256'],1,r,r['snapshot_sha256'])
    assert registry.status()['batches'][0]['state']=='stale'


def test_exact_validation_and_failed_workflow_transitions(registry):
    s,a,r=fixture();key=s['selection_sha256'];registry.register(s,key,a,0)
    ready=copy.deepcopy(r)
    for side in ('pull_requests','final_pull_requests'):
        r[side][0]['draft']=True;r[side][0]['exact_merge_opt_in']=False
    repin(r,'snapshot_sha256');registry.reserve(key,1,r,r['snapshot_sha256'])
    registry.record_validation(key,2,ready,ready['snapshot_sha256'])
    assert registry.status()['batches'][0]['state']=='validated_review_required'
    assert registry.status()['reserved_slots']==1


def test_record_failure_releases_capacity(registry):
    s,a,r=fixture();key=s['selection_sha256'];registry.register(s,key,a,0)
    for side in ('pull_requests','final_pull_requests'):
        r[side][0]['draft']=True;r[side][0]['exact_merge_opt_in']=False
    repin(r,'snapshot_sha256');registry.reserve(key,1,r,r['snapshot_sha256'])
    with pytest.raises(ValueError,match='No exact candidate'):registry.record_failure(key,2,r,r['snapshot_sha256'])
    r['runs']['3'][0]['conclusion']='failure';repin(r,'snapshot_sha256')
    registry.record_failure(key,2,r,r['snapshot_sha256'])
    assert registry.status()['batches'][0]['state']=='failed' and registry.status()['reserved_slots']==0


def test_changed_registry_row_is_detected(registry):
    d=variant(0);register(registry,d,0)
    with sqlite3.connect(registry.path) as db:db.execute("UPDATE batches SET state='retired'")
    with pytest.raises(ValueError,match='event chain'):registry.status()


def test_private_file_and_initialization_refuse_overwrite(registry):
    with pytest.raises(FileExistsError):q.Registry.initialize(registry.path,'owner/repo',MAIN,1)
    assert registry.status()['revision']==0
