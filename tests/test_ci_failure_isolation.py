import copy
import pytest
from scripts import ci_failure_isolation as iso
from scripts import ci_batch_supersession as sup
from scripts import ci_batch_audit as tree
from test_ci_batch_supersession import fixture, repin, pr, ref, run, MAIN, CAND, SOURCE, RID


def fixture_parent(shared=False):
    s,a,r=fixture()
    other={'pr':4,'head':'d'*40,'owner_release_ref':'5'*64,'review_clear_ref':'6'*64}
    a['sources'][0]['changed_paths']=1
    a['sources'].append({'pr':4,'head':other['head'],'candidate_contains_source':True,'changed_paths':1})
    a['paths']=[{'path':'a.py','status':'exact_source_entry','sources':[{'pr':2,'before':None,'after':['100644','blob','1'*40]}]},
                {'path':'b.py','status':'exact_source_entry','sources':[{'pr':4,'before':None,'after':['100644','blob','2'*40]}]}]
    if shared:
        a['paths'][0]['sources'].append(a['paths'][1]['sources'][0]);a['paths'].pop()
    repin(a,'audit_sha256');s['sources'].append(other);s['audit_sha256']=a['audit_sha256'];repin(s,'selection_sha256')
    p=pr(4,other['head'],'source2',False);r['pull_requests'].append(p);r['final_pull_requests'].append(copy.deepcopy(p))
    r['open_branches']['refs'].append(ref(4,other['head'],'source2'));r['final_open_branches']=copy.deepcopy(r['open_branches'])
    r['runs']['4']=[];r['run_coverage']['4']={'complete_as_reported':True};r['selection_sha256']=s['selection_sha256']
    r['runs']['3'][0]['conclusion']='failure';r['candidate_test_jobs'][0]['conclusion']='failure';repin(r,'snapshot_sha256')
    return s,a,r


def freeze(data,declared=None,ancestry=None):
    s,a,r=data
    return iso.build(s,s['selection_sha256'],a,r,r['snapshot_sha256'],declared or [],ancestry or [],2)


def child(parent,group,failed=False,wrong_job=False,missing_target=False):
    s,_,_=parent;child,a,r=fixture()
    member=group['source_prs'][0];record=next(x for x in s['sources'] if x['pr']==member)
    number=10+member;head=('%040x'%(100+member));branch='subset'+str(member)
    a.update(candidate_sha=head,sources=[{'pr':member,'head':record['head'],'candidate_contains_source':True}]);repin(a,'audit_sha256')
    child.update(candidate_pr=number,candidate_head=head,sources=[record],audit_sha256=a['audit_sha256']);repin(child,'selection_sha256')
    candidate=pr(number,head,branch,True);source=pr(member,record['head'],'source'+str(member),False)
    runs=[run(number,head,branch,100+i,100+i,name) for i,name in enumerate((*sup.MANDATORY,'special'))]
    jobs=[{'name':name,'run_id':100,'run_attempt':1,'head_sha':head,'status':'completed','conclusion':'success'} for name in sup.JOBS]
    if failed:runs[0]['conclusion']='failure';jobs[1 if wrong_job else 0]['conclusion']='failure'
    if missing_target:runs.pop(0)
    cv={'complete_as_reported':True};branches={'refs':[ref(member,record['head'],'source'+str(member)),ref(number,head,branch)],'coverage':cv}
    r.update(selection_sha256=child['selection_sha256'],pull_requests=[candidate,source],final_pull_requests=copy.deepcopy([candidate,source]),
             open_branches=branches,final_open_branches=copy.deepcopy(branches),runs={str(number):runs,str(member):[]},
             run_coverage={str(number):cv,str(member):cv},candidate_test_jobs=jobs,candidate_job_coverage=cv)
    repin(r,'snapshot_sha256')
    return {'group_id':group['group_id'],'selection':child,'audit':a,'snapshot':r}


def review(data,frozen,children):
    s,a,r=data;return iso.review(frozen,frozen['plan_sha256'],s,a,r,children)


def test_independent_source_partition_and_failure_targets():
    p=freeze(fixture_parent());assert p['partition_available'] and len(p['groups'])==2
    assert [g['source_prs'] for g in p['groups']]==[[2],[4]]
    assert p['failed_workflows'][0]['failed_native_jobs']==[sup.JOBS[0]]
    assert not p['ci_dispatched'] and not p['culprit_identified']


@pytest.mark.parametrize('kind',['shared','declared','ancestry'])
def test_dependent_sources_are_not_split(kind):
    d=fixture_parent(shared=kind=='shared')
    p=freeze(d,declared=[{'before':2,'after':4,'evidence_sha256':'7'*64}] if kind=='declared' else None,
             ancestry=[{'before':2,'after':4}] if kind=='ancestry' else None)
    assert not p['partition_available'] and len(p['components'])==1
    assert review(d,p,[])['status']=='no_safe_partition_available'


def test_failed_subset_is_not_culprit_proof():
    d=fixture_parent();p=freeze(d);c=child(d,p['groups'][0],failed=True)
    r=review(d,p,[c]);assert r['status']=='failure_observed_in_subset_not_culprit_proof'
    assert r['groups'][1]['status']=='not_tested' and not r['same_failure_signature_verified']


def test_passing_subsets_need_interaction_or_flakiness_review():
    d=fixture_parent();p=freeze(d);r=review(d,p,[child(d,g) for g in p['groups']])
    assert r['status']=='interaction_or_nonreproducible_failure_needs_review'
    assert not r['merge_authorized']


@pytest.mark.parametrize('case',['different_job','missing_target'])
def test_different_or_missing_failure_does_not_identify_target(case):
    d=fixture_parent();p=freeze(d);c=child(d,p['groups'][0],failed=case=='different_job',wrong_job=case=='different_job',missing_target=case=='missing_target')
    r=review(d,p,[c]);assert r['status']=='incomplete_diagnostic_evidence'
    assert r['groups'][0]['targets'][0]['status']==('different_native_failure_observed' if case=='different_job' else 'target_not_observed')


@pytest.mark.parametrize('bad',['main','source','audit','parent_pass','path_count','dependency'])
def test_fail_closed_on_stale_or_incomplete_parent(bad):
    d=fixture_parent();s,a,r=d
    if bad=='main':r['main_sha_after']='e'*40;repin(r,'snapshot_sha256')
    elif bad=='source':r['final_pull_requests'][1]['head']['sha']='e'*40;repin(r,'snapshot_sha256')
    elif bad=='audit':a['source_delta_preservation_established']=False
    elif bad=='parent_pass':r['runs']['3'][0]['conclusion']='success';repin(r,'snapshot_sha256')
    elif bad=='path_count':a['sources'][0]['changed_paths']=2;repin(a,'audit_sha256');s['audit_sha256']=a['audit_sha256'];repin(s,'selection_sha256');r['selection_sha256']=s['selection_sha256'];repin(r,'snapshot_sha256')
    with pytest.raises(ValueError):freeze(d,declared=[{'before':2,'after':99,'evidence_sha256':'7'*64}] if bad=='dependency' else None)


def test_subset_approval_lineage_must_be_identical():
    d=fixture_parent();p=freeze(d);c=child(d,p['groups'][0]);c['selection']['sources'][0]['owner_release_ref']='9'*64
    repin(c['selection'],'selection_sha256');c['snapshot']['selection_sha256']=c['selection']['selection_sha256'];repin(c['snapshot'],'snapshot_sha256')
    with pytest.raises(ValueError):review(d,p,[c])


def test_plan_tampering_refused():
    d=fixture_parent();p=freeze(d);p['groups'][0]['source_prs'].append(4)
    with pytest.raises(ValueError):review(d,p,[])


def test_audit_canonical_round_trip_with_git_entries():
    import json
    value={'entries':[(None,('100644','blob','a'*40))]}
    restored=json.loads(json.dumps(value))
    assert value!=restored and tree.digest(value)==tree.digest(restored)
