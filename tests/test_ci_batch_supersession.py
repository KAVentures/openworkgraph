import copy
import pytest
from scripts import ci_batch_supersession as sup
from scripts import ci_batch_audit as tree

MAIN='a'*40;CAND='b'*40;SOURCE='c'*40;RID=123


def ref(n,head,branch):
    return {'number':n,'head':{'sha':head,'ref':branch,'repository_id':RID},
            'base':{'sha':MAIN,'ref':'main','repository_id':RID}}


def pr(n,head,branch,selected):
    return {**ref(n,head,branch),'state':'open','draft':False,'mergeable':True,'mergeable_state':'clean',
            'exact_merge_opt_in':selected,'author_blocker':False,'requested_review_count':0,
            'latest_review_states':{},'review_coverage':{'complete_as_reported':True},
            'unresolved_threads_independently_verified':False}


def run(n,head,branch,ident,wid,name,status='completed'):
    return {'id':ident,'run_attempt':1,'workflow_id':wid,'name':name,'head_sha':head,'head_branch':branch,
            'head_repository_id':RID,'event':'pull_request','status':status,'conclusion':'success' if status=='completed' else None,
            'pull_requests':[ref(n,head,branch)],'created_at':'2026-01-01T10:00:00Z'}


def fixture():
    audit=sup.signed(tree.FORMAT,{'main_sha':MAIN,'candidate_sha':CAND,'sources':[{'pr':2,'head':SOURCE,'candidate_contains_source':True}],
        'source_delta_preservation_established':True,'candidate_contains_main':True,'manual_review_paths':[],
        'candidate_extra_paths':[],'functional_equivalence_verified':False,'cancellation_authorized':False,'merge_authorized':False},'audit_sha256')
    s=sup.freeze_selection({'repository':'owner/repo','lane':'analytics','main_sha':MAIN,'candidate_pr':3,'candidate_head':CAND,
        'audit_sha256':audit['audit_sha256'],'candidate_review_ref':'1'*64,'candidate_acceptance_ref':'2'*64,
        'sources':[{'pr':2,'head':SOURCE,'owner_release_ref':'3'*64,'review_clear_ref':'4'*64}],
        'specialized_workflows':['special'],'max_runs':2})
    candidate=pr(3,CAND,'candidate',True);source=pr(2,SOURCE,'source',False)
    runs=[run(3,CAND,'candidate',10+i,100+i,name) for i,name in enumerate((*sup.MANDATORY,'special'))]
    old=[run(2,SOURCE,'source',50,100,'tests','queued'),run(2,SOURCE,'source',51,106,'special','in_progress')]
    jobs=[{'name':name,'run_id':10,'run_attempt':1,'head_sha':CAND,'status':'completed','conclusion':'success'} for name in sup.JOBS]
    coverage={'complete_as_reported':True};branches={'refs':[ref(2,SOURCE,'source'),ref(3,CAND,'candidate')],'coverage':coverage}
    snap=sup.signed(sup.SNAPSHOT,{'selection_sha256':s['selection_sha256'],'repository':s['repository'],'repository_id':RID,
        'main_sha_before':MAIN,'main_sha_after':MAIN,'pull_requests':[candidate,source],
        'final_pull_requests':copy.deepcopy([candidate,source]),'open_branches':branches,'final_open_branches':copy.deepcopy(branches),
        'runs':{'3':runs,'2':old},'run_coverage':{'3':coverage,'2':coverage},'candidate_test_jobs':jobs,
        'candidate_job_coverage':coverage,'api_snapshot_atomic':False,'writes_performed':False,'cancellation_authorized':False},'snapshot_sha256')
    return s,audit,snap


def repin(doc,key):doc[key]=tree.digest({k:v for k,v in doc.items() if k!=key});return doc


def plan(data):
    s,a,r=data;return sup.plan(s,s['selection_sha256'],a,r,r['snapshot_sha256'])


def test_exact_candidate_success_only_yields_manual_review():
    p=plan(fixture());assert [r['run_id'] for r in p['manual_review_candidates']]==[50,51]
    assert p['blockers']==[] and not p['cancellation_authorized'] and not p['owner_release_independently_verified']


@pytest.mark.parametrize('bad',['main','draft','opt_in','source_opt_in','review','author','source_review','branch','coverage','job','specialized','ambiguous','changed_pr'])
def test_inherited_or_live_blockers_fail_closed(bad):
    data=fixture();s,a,r=data;initial=r['pull_requests'];final=r['final_pull_requests']
    if bad=='main':r['main_sha_after']='d'*40
    elif bad=='draft':initial[0]['draft']=final[0]['draft']=True
    elif bad=='opt_in':initial[0]['exact_merge_opt_in']=final[0]['exact_merge_opt_in']=False
    elif bad=='source_opt_in':initial[1]['exact_merge_opt_in']=final[1]['exact_merge_opt_in']=True
    elif bad=='review':initial[0]['requested_review_count']=final[0]['requested_review_count']=1
    elif bad=='author':initial[1]['author_blocker']=final[1]['author_blocker']=True
    elif bad=='source_review':initial[1]['latest_review_states']=final[1]['latest_review_states']={'user':{'state':'CHANGES_REQUESTED'}}
    elif bad=='branch':
        r['open_branches']['refs'].append(ref(4,'d'*40,'source'));r['final_open_branches']=copy.deepcopy(r['open_branches'])
    elif bad=='coverage':r['run_coverage']['2']={'complete_as_reported':False}
    elif bad=='job':r['candidate_test_jobs'][0]['conclusion']='failure'
    elif bad=='specialized':r['runs']['3'][-1]['conclusion']='failure'
    elif bad=='ambiguous':r['runs']['3'][0]['pull_requests']=[]
    else:final[0]['head']['sha']='d'*40
    repin(r,'snapshot_sha256');p=plan(data)
    assert p['blockers'] and p['manual_review_candidates']==[]


def test_wrong_run_identity_or_workflow_is_not_selected():
    d=fixture();r=d[2];r['runs']['2'][0]['head_sha']=MAIN;r['runs']['2'][1]['workflow_id']=999
    repin(r,'snapshot_sha256');p=plan(d);assert not p['manual_review_candidates'] and not p['blockers']
    assert 'protected_head' in p['considered_runs'][0]['reasons']
    assert 'same_workflow_not_successful_on_candidate' in p['considered_runs'][1]['reasons']


def test_extra_candidate_changes_prevent_supersession():
    s,a,r=fixture();a['candidate_extra_paths']=['extra.py'];repin(a,'audit_sha256');s['audit_sha256']=a['audit_sha256'];repin(s,'selection_sha256')
    r['selection_sha256']=s['selection_sha256'];repin(r,'snapshot_sha256')
    assert plan((s,a,r))['manual_review_candidates']==[]


def test_cap_and_duplicate_run_association():
    d=fixture();r=d[2];r['runs']['2'].append(run(2,SOURCE,'source',52,100,'tests','queued'));repin(r,'snapshot_sha256')
    p=plan(d);assert p['deferred_run_ids']==[52]
    r['runs']['2'].append(copy.deepcopy(r['runs']['2'][0]));repin(r,'snapshot_sha256')
    p=plan(d);assert [x['run_id'] for x in p['manual_review_candidates']]==[51,52]


def test_recheck_refuses_changed_attempt_and_never_acts():
    d=fixture();p=plan(d);details=copy.deepcopy(d[2]['runs']['2']);details[0]['run_attempt']=2
    r=sup.recheck(p,p['plan_sha256'],p,p['plan_sha256'],details)
    assert r['stale_run_ids']==[50] and r['unchanged_run_ids']==[51] and r['requires_fresh_human_review']
    assert not r['cancellation_authorized']


def test_selection_pin_cannot_be_replaced_silently():
    s,a,r=fixture();s['lane']='other'
    with pytest.raises(ValueError):plan((s,a,r))


def test_latest_review_changes_requested_and_dismissed():
    rows=[{'id':2,'submitted_at':'2026-01-02','user':{'login':'u'},'state':'DISMISSED'},
          {'id':1,'submitted_at':'2026-01-01','user':{'login':'u'},'state':'CHANGES_REQUESTED'}]
    assert sup.review_states(rows)['u']['state']=='DISMISSED'


def test_recheck_refuses_changed_run_association():
    d=fixture();p=plan(d);details=copy.deepcopy(d[2]['runs']['2']);details[0]['pull_requests']=[]
    r=sup.recheck(p,p['plan_sha256'],p,p['plan_sha256'],details)
    assert r['stale_run_ids']==[50] and r['requires_fresh_human_review']


def test_immediate_main_recheck_fails_closed(monkeypatch):
    selection,audit,snapshot=fixture();p=plan((selection,audit,snapshot))
    monkeypatch.setattr(sup,'scan',lambda *args,**kwargs:snapshot)
    monkeypatch.setattr(sup,'fetch_pr',lambda api,n,max_pages:next(x for x in snapshot['final_pull_requests'] if x['number']==n))
    monkeypatch.setattr(sup,'branch_inventory',lambda *args,**kwargs:snapshot['final_open_branches'])
    monkeypatch.setattr(sup.queue,'run_row',lambda raw,now:raw)
    class Api:
        def get(self,path):
            if path=='/branches/main':return {'commit':{'sha':'d'*40}}
            return next(x for x in snapshot['runs']['2'] if str(x['id'])==path.split('/')[-1])
    r=sup.live_recheck(Api(),p,p['plan_sha256'],selection,selection['selection_sha256'],audit)
    assert r['stale_run_ids']==[50,51] and not r['immediate_pr_branch_main_recheck_matches']
    assert not r['cancellation_authorized']
