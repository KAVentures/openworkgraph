"""Conservative, read-only supersession review for integration batches (#1712).

Never cancels a workflow, changes a PR, launches CI, or authorizes a merge.
Independent owner/reviewer declarations remain declarations, not credentials.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import os
import re

from scripts import ci_batch_audit as tree
from scripts import ci_queue_inventory as queue

SELECTION = 'owg.ci-selected-batch.v1'
SNAPSHOT = 'owg.ci-selected-batch-snapshot.v1'
PLAN = 'owg.ci-supersession-dry-run.v1'
RECHECK = 'owg.ci-supersession-recheck.v1'
MAX_RUNS = 100
MAX_SOURCES = 20
OPT_IN = '<!-- OWG-MERGE-ON-GREEN:'
BLOCKER = re.compile(r'\b(?:INCOMPLETE|NOT YET ACCEPTED|DO NOT MERGE)\b', re.I)
# Mirror the existing trusted coordinator as an additional diagnostic only.
# The coordinator remains authoritative and must be checked independently.
MANDATORY = ('tests','scale-acceptance','explorer-accessibility','starter-runtimes',
             'packaged-launch-smoke','tester-release')
JOBS = ('pytest (ubuntu-latest, 3.11)','pytest (macos-latest, 3.11)',
        'pytest (windows-latest, 3.11)','process-collaboration','browser-js',
        'gateway-container','chatgpt-plugin-container')
PROTECTED = {'draft-smoke','owg-opt-in-merge-on-green','cancel-closed-pr-ci'}
ACTIVE = ('queued','in_progress')
require = tree.require
integer = queue.integer
exact = queue.exact_keys


def pin(value):
    require(isinstance(value,str) and re.fullmatch(r'[a-f0-9]{64}',value), 'Expected retained SHA-256')
    return value


def signed(format_name, body, field):
    result={'format':format_name,**body}
    return {**result,field:tree.digest(result)}


def verify(value, expected, format_name, field):
    require(isinstance(value,dict) and value.get('format')==format_name and
            value.get(field)==pin(expected) and tree.digest({k:v for k,v in value.items() if k!=field})==expected,
            'Document or independent pin changed')
    return value


def validate_selection(value, expected):
    verify(value,expected,SELECTION,'selection_sha256')
    exact(value,('format','repository','lane','main_sha','candidate_pr','candidate_head','audit_sha256',
                 'candidate_review_ref','candidate_acceptance_ref','sources','specialized_workflows',
                 'max_runs','selection_sha256'))
    queue.repo_name(value['repository']);queue.bounded_label(value['lane'],80)
    tree.sha(value['main_sha']);tree.sha(value['candidate_head']);integer(value['candidate_pr'],2)
    pin(value['audit_sha256']);pin(value['candidate_review_ref']);pin(value['candidate_acceptance_ref'])
    integer(value['max_runs'],1,MAX_RUNS)
    sources=value['sources']
    require(isinstance(sources,list) and 1<=len(sources)<=MAX_SOURCES,'Select bounded source heads')
    seen={value['candidate_pr']};heads={value['candidate_head'],value['main_sha']}
    for r in sources:
        exact(r,('pr','head','owner_release_ref','review_clear_ref'))
        pr=integer(r['pr'],2);head=tree.sha(r['head'])
        require(pr not in seen and head not in heads,'Duplicate or protected PR/head')
        pin(r['owner_release_ref']);pin(r['review_clear_ref']);seen.add(pr);heads.add(head)
    require(sources==sorted(sources,key=lambda r:r['pr']),'Source inventory must be canonical')
    workflows=value['specialized_workflows']
    require(isinstance(workflows,list) and len(workflows)<=200 and all(isinstance(n,str) and 0<len(n)<=500 for n in workflows)
            and workflows==sorted(set(workflows)) and not (set(workflows)&(set(MANDATORY)|PROTECTED)),
            'Invalid exact applicable specialized workflow list')
    return value


def freeze_selection(spec):
    exact(spec,('repository','lane','main_sha','candidate_pr','candidate_head','audit_sha256',
                'candidate_review_ref','candidate_acceptance_ref','sources','specialized_workflows','max_runs'))
    result=signed(SELECTION,{**spec,'sources':sorted(spec['sources'],key=lambda r:r['pr']),
                             'specialized_workflows':sorted(spec['specialized_workflows'])},'selection_sha256')
    return validate_selection(result,result['selection_sha256'])


def audit_matches(audit, selection):
    verify(audit,selection['audit_sha256'],tree.FORMAT,'audit_sha256')
    require(audit.get('main_sha')==selection['main_sha'] and audit.get('candidate_sha')==selection['candidate_head'] and
            [(r['pr'],r['head']) for r in audit['sources']]==[(r['pr'],r['head']) for r in selection['sources']],
            'Tree audit scope differs from selected batch')
    require(audit.get('functional_equivalence_verified') is False and audit.get('cancellation_authorized') is False and
            audit.get('merge_authorized') is False,'Unexpected tree audit authority claim')
    return (audit.get('source_delta_preservation_established') is True and
            audit.get('candidate_contains_main') is True and not audit.get('manual_review_paths') and
            not audit.get('candidate_extra_paths') and all(r['candidate_contains_source'] is True for r in audit['sources']))


def list_pages(api, route, *, max_pages, query=None, key='id'):
    """REST list endpoint without total_count; a full last page is uncertain."""
    integer(max_pages,1,queue.MAX_PAGES);rows=[];seen=set();duplicates=0;short=False
    for n in range(1,max_pages+1):
        batch=api.get(route,**(query or {}),page=n,per_page=queue.PAGE)
        require(isinstance(batch,list) and len(batch)<=queue.PAGE,'Invalid REST list page')
        for item in batch:
            ident=integer(item.get(key))
            if ident in seen:duplicates+=1
            else:rows.append(item);seen.add(ident)
        short=len(batch)<queue.PAGE
        if short:break
    return rows,{'pages_read':n,'duplicates':duplicates,'complete_as_reported':short and not duplicates}


def review_states(rows):
    require(isinstance(rows,list) and len(rows)<=3000,'Review list exceeds budget')
    result={}
    # Use submitted time and review id rather than API ordering.
    for row in sorted(rows,key=lambda r:(r.get('submitted_at') or '',r.get('id',0))):
        login=(row.get('user') or {}).get('login');status=row.get('state')
        if login and status in ('APPROVED','CHANGES_REQUESTED','DISMISSED'):
            result[queue.bounded_label(login,100)]={'state':status,'commit_id':row.get('commit_id')}
    return result


def pr_state(raw,reviews,coverage):
    ref=queue.pr_ref(raw)
    body=raw.get('body') or ''
    require(isinstance(body,str) and len(body)<=1024*1024,'Invalid PR description')
    requested=raw.get('requested_reviewers');teams=raw.get('requested_teams')
    require(isinstance(requested,list) and isinstance(teams,list),'Missing review request inventory')
    return {**ref,'state':raw.get('state'),'draft':raw.get('draft'),'mergeable':raw.get('mergeable'),
            'mergeable_state':raw.get('mergeable_state'),'exact_merge_opt_in':OPT_IN+ref['head']['sha']+' -->' in body,
            'author_blocker':bool(BLOCKER.search(body)),'requested_review_count':len(requested)+len(teams),
            'latest_review_states':review_states(reviews),'review_coverage':coverage,
            'unresolved_threads_independently_verified':False}


def fetch_pr(api,number,max_pages):
    raw=api.get('/pulls/%s'%number)
    require(raw.get('number')==number,'Wrong PR response')
    rows,coverage=list_pages(api,'/pulls/%s/reviews'%number,max_pages=max_pages)
    return pr_state(raw,rows,coverage)


def branch_inventory(api,max_pages):
    rows,coverage=list_pages(api,'/pulls',max_pages=max_pages,query={'state':'open'},key='number')
    return {'refs':[queue.pr_ref(r) for r in rows],'coverage':coverage}


def scan(api, selection, selection_pin, *, max_pages=5):
    validate_selection(selection,selection_pin)
    require(api.repository.lower()==selection['repository'].lower(),'Wrong selected repository')
    start=queue.iso(datetime.now(timezone.utc));repo=api.get('');rid=integer(repo['id'])
    require(repo.get('full_name','').lower()==selection['repository'].lower(),'Repository identity changed')
    first=tree.sha(api.get('/branches/main')['commit']['sha'])
    numbers=[selection['candidate_pr']]+[r['pr'] for r in selection['sources']]
    prs=[fetch_pr(api,n,max_pages) for n in numbers]
    branches=branch_inventory(api,max_pages)
    runs={};coverage={}
    for pr in prs:
        # head_sha filter plus event avoids collecting unrelated branch history.
        rows,cv=queue.pages(api,'/actions/runs','workflow_runs',max_pages=max_pages,
            query={'head_sha':pr['head']['sha'],'event':'pull_request'})
        runs[str(pr['number'])]=[queue.run_row(r,start) for r in rows];coverage[str(pr['number'])]=cv
    # Candidate native job inventory is tied to the latest exact-head tests attempt.
    candidate_runs=runs[str(selection['candidate_pr'])]
    chosen=latest_runs(candidate_runs,selection['candidate_head'],selection['candidate_pr'],rid)
    selected=chosen.get('tests');jobs=[];job_coverage=None
    if selected:
        rows,job_coverage=queue.pages(api,'/actions/runs/%s/attempts/%s/jobs'%(selected['id'],selected['run_attempt']),
                                      'jobs',max_pages=max_pages)
        jobs=[queue.job_row(r,selected) for r in rows]
    # Re-read all PR identity and blockers and main before returning. This
    # cannot create an atomic API snapshot; changed inputs fail closed.
    final_prs=[fetch_pr(api,n,max_pages) for n in numbers]
    final_branches=branch_inventory(api,max_pages)
    final=tree.sha(api.get('/branches/main')['commit']['sha'])
    body={'selection_sha256':selection_pin,'repository':selection['repository'],'repository_id':rid,
          'observed_at':start,'finished_at':queue.iso(datetime.now(timezone.utc)),
          'main_sha_before':first,'main_sha_after':final,'pull_requests':prs,'final_pull_requests':final_prs,
          'open_branches':branches,'final_open_branches':final_branches,'runs':runs,'run_coverage':coverage,
          'candidate_test_jobs':jobs,'candidate_job_coverage':job_coverage,
          'api_snapshot_atomic':False,'writes_performed':False,'cancellation_authorized':False}
    return signed(SNAPSHOT,body,'snapshot_sha256')


def same_pr_ref(ref,number,head,rid):
    return (ref.get('number')==number and ref.get('head',{}).get('sha')==head and
            ref.get('head',{}).get('repository_id')==rid and ref.get('base',{}).get('repository_id')==rid and
            ref.get('base',{}).get('ref')=='main')


def exact_run(run,head,number,rid):
    return (run.get('head_sha')==head and run.get('head_repository_id')==rid and run.get('event')=='pull_request' and
            isinstance(run.get('pull_requests'),list) and len(run['pull_requests'])==1 and
            same_pr_ref(run['pull_requests'][0],number,head,rid) and
            run.get('head_branch')==run['pull_requests'][0]['head']['ref'])


def latest_runs(runs,head,number,rid):
    grouped={}
    for run in runs:
        if not exact_run(run,head,number,rid):continue
        name=run['name'];key=(run['id'],run['run_attempt'])
        previous=grouped.get(name)
        if previous is None or key>(previous['id'],previous['run_attempt']):grouped[name]=run
    return grouped


def success(run):
    return run is not None and run.get('status')=='completed' and run.get('conclusion')=='success'


def common_pr_blockers(pr,number,head,rid):
    blockers=[]
    if not same_pr_ref(pr,number,head,rid) or pr.get('state')!='open':blockers.append('pr_identity_or_state_changed')
    if pr.get('author_blocker') is not False:blockers.append('author_acceptance_blocker')
    if pr.get('requested_review_count')!=0:blockers.append('reviews_still_requested')
    if not pr.get('review_coverage',{}).get('complete_as_reported'):blockers.append('review_inventory_incomplete')
    if any(v.get('state')=='CHANGES_REQUESTED' for v in pr.get('latest_review_states',{}).values()):
        blockers.append('changes_requested')
    return blockers


def stable_branches(snapshot):
    a,b=snapshot['open_branches'],snapshot['final_open_branches']
    if not a['coverage']['complete_as_reported'] or not b['coverage']['complete_as_reported']:return False
    return sorted(a['refs'],key=lambda r:r['number'])==sorted(b['refs'],key=lambda r:r['number'])


def candidate_gate(selection,snapshot,pr,rid):
    head=selection['candidate_head'];number=selection['candidate_pr']
    blockers=common_pr_blockers(pr,number,head,rid)
    if pr.get('draft') is not False or pr.get('exact_merge_opt_in') is not True: blockers.append('candidate_not_ready_and_opted_in')
    if pr.get('mergeable') is not True or pr.get('mergeable_state')!='clean':blockers.append('candidate_not_cleanly_mergeable')
    if not snapshot['run_coverage'][str(number)]['complete_as_reported']:blockers.append('candidate_run_inventory_incomplete')
    raw=snapshot['runs'][str(number)];latest=latest_runs(raw,head,number,rid)
    expected=set(MANDATORY)|set(selection['specialized_workflows'])
    actual=set(latest)-PROTECTED
    if actual-expected:blockers.append('unreviewed_specialized_workflows')
    for name in sorted(expected):
        if not success(latest.get(name)):blockers.append('candidate_workflow_not_successful:'+name)
    # Ambiguous exact-head PR run could supersede a known successful attempt.
    if any(r['head_sha']==head and r['event']=='pull_request' and not exact_run(r,head,number,rid) for r in raw):
        blockers.append('ambiguous_candidate_run_association')
    tests=latest.get('tests');jobs=snapshot['candidate_test_jobs'];cv=snapshot['candidate_job_coverage']
    if not tests or not cv or not cv['complete_as_reported']:blockers.append('candidate_job_inventory_incomplete')
    elif any(j['run_id']!=tests['id'] or j['run_attempt']!=tests['run_attempt'] or j['head_sha']!=head for j in jobs):
        blockers.append('candidate_job_lineage_changed')
    else:
        by_name=defaultdict(list)
        for job in jobs:by_name[job['name']].append(job)
        for name in JOBS:
            if len(by_name[name])!=1 or not success(by_name[name][0]):blockers.append('candidate_native_job_not_successful:'+name)
        if any(not success(j) for j in jobs):blockers.append('candidate_additional_job_not_successful')
    return blockers,latest


def plan(selection,selection_pin,audit,snapshot,snapshot_pin):
    validate_selection(selection,selection_pin);verify(snapshot,snapshot_pin,SNAPSHOT,'snapshot_sha256')
    require(snapshot.get('selection_sha256')==selection_pin and snapshot.get('repository')==selection['repository'] and
            all(snapshot.get(k) is False for k in ('api_snapshot_atomic','writes_performed','cancellation_authorized')),
            'Snapshot scope or authority mismatch')
    rid=integer(snapshot['repository_id']);numbers={selection['candidate_pr'],*(r['pr'] for r in selection['sources'])}
    initial={r['number']:r for r in snapshot['pull_requests']};final={r['number']:r for r in snapshot['final_pull_requests']}
    require(len(initial)==len(snapshot['pull_requests']) and len(final)==len(snapshot['final_pull_requests']) and
            set(initial)==set(final)==numbers,'Selected PR inventory changed')
    blockers=[]
    if not audit_matches(audit,selection):blockers.append('tree_preservation_or_extra_changes_require_review')
    if snapshot['main_sha_before']!=selection['main_sha'] or snapshot['main_sha_after']!=selection['main_sha']:
        blockers.append('main_changed')
    if initial!=final:blockers.append('pr_or_review_state_changed_during_scan')
    if not stable_branches(snapshot):blockers.append('open_branch_inventory_incomplete_or_changed')
    cg,latest=candidate_gate(selection,snapshot,final[selection['candidate_pr']],rid);blockers.extend(cg)
    source_status=[];rows=[]
    for source in selection['sources']:
        n,head=source['pr'],source['head'];pr=final[n];local=common_pr_blockers(pr,n,head,rid)
        if pr.get('exact_merge_opt_in') is not False:local.append('source_independently_opted_in')
        if not snapshot['run_coverage'][str(n)]['complete_as_reported']:local.append('source_run_inventory_incomplete')
        # A same-repository open PR reusing the source branch makes exact
        # supersession unsafe, even if an old workflow association is present.
        reused=[r['number'] for r in snapshot['final_open_branches']['refs'] if r['number']!=n and
                r['head']['repository_id']==rid and r['head']['ref']==pr['head']['ref']]
        if reused:local.append('source_branch_reused_by_open_pr')
        source_status.append({'pr':n,'head':head,'blockers':local,'owner_release_declared':True,'review_clear_declared':True})
        if local:blockers.extend('source_%s:%s'%(n,b) for b in local)
        for run in snapshot['runs'][str(n)]:
            if run['status'] not in ACTIVE:continue
            reasons=[]
            if not exact_run(run,head,n,rid):reasons.append('unrelated_or_ambiguous_run')
            if run['head_sha'] in (selection['main_sha'],selection['candidate_head']):reasons.append('protected_head')
            if run['name'] in PROTECTED:reasons.append('protected_or_lightweight_workflow')
            candidate=latest.get(run['name'])
            if not success(candidate) or candidate['workflow_id']!=run['workflow_id']:
                reasons.append('same_workflow_not_successful_on_candidate')
            rows.append({'source_pr':n,'source_head':head,'run_id':run['id'],'run_attempt':run['run_attempt'],
                         'workflow_id':run['workflow_id'],'workflow_name':run['name'],'status':run['status'],
                         'created_at':run['created_at'],'candidate_run_id':candidate['id'] if candidate else None,
                         'reasons':reasons})
    counts=Counter(r['run_id'] for r in rows)
    for r in rows:
        if counts[r['run_id']]!=1:r['reasons'].append('duplicate_run_association')
    rows.sort(key=lambda r:(r['created_at'],r['run_id'],r['source_pr']))
    eligible=[];deferred=[]
    for r in rows:
        if blockers or r['reasons']:continue
        if len(eligible)<selection['max_runs']:eligible.append(r)
        else:deferred.append(r['run_id'])
    body={'selection_sha256':selection_pin,'audit_sha256':selection['audit_sha256'],'snapshot_sha256':snapshot_pin,
          'repository':selection['repository'],'repository_id':rid,'main_sha':selection['main_sha'],'candidate_pr':selection['candidate_pr'],
          'candidate_head':selection['candidate_head'],'blockers':sorted(set(blockers)),'source_status':source_status,
          'considered_runs':rows,'manual_review_candidates':eligible,'deferred_run_ids':deferred,
          'owner_release_independently_verified':False,'review_thread_resolution_independently_verified':False,
          'candidate_acceptance_independently_verified':False,'api_snapshot_atomic':False,
          'cancellation_authorized':False,'writes_performed':False,'merge_authorized':False}
    return signed(PLAN,body,'plan_sha256')


def recheck(old,old_pin,new,new_pin,run_details):
    verify(old,old_pin,PLAN,'plan_sha256');verify(new,new_pin,PLAN,'plan_sha256')
    require(old['selection_sha256']==new['selection_sha256'] and old['audit_sha256']==new['audit_sha256'], 'Selected batch changed')
    expected={r['run_id']:r for r in old['manual_review_candidates']}
    current={r['run_id']:r for r in new['manual_review_candidates']}
    require(isinstance(run_details,list) and len(run_details)<=MAX_RUNS,'Invalid immediate run inventory')
    details={r['id']:r for r in run_details}
    require(len(details)==len(run_details) and set(details)==set(expected),'Immediate run inventory differs')
    unchanged=[];stale=[]
    for ident,row in expected.items():
        d=details[ident];other=current.get(ident)
        if other!=row or d['run_attempt']!=row['run_attempt'] or d['status']!=row['status'] or \
           d['workflow_id']!=row['workflow_id'] or not exact_run(d,row['source_head'],row['source_pr'],old['repository_id']):
            stale.append(ident)
        else:unchanged.append(ident)
    return signed(RECHECK,{'old_plan_sha256':old_pin,'new_plan_sha256':new_pin,'unchanged_run_ids':unchanged,
        'stale_run_ids':stale,'new_unapproved_run_ids':sorted(set(current)-set(expected)),
        'requires_fresh_human_review':bool(stale or new['blockers'] or set(current)!=set(expected)),
        'cancellation_authorized':False,'writes_performed':False},'recheck_sha256')


def live_recheck(api,old,old_pin,selection,selection_pin,audit,*,max_pages=5):
    verify(old,old_pin,PLAN,'plan_sha256')
    validate_selection(selection,selection_pin)
    require(old['selection_sha256']==selection_pin,'Selected batch changed')
    fresh=scan(api,selection,selection_pin,max_pages=max_pages)
    new=plan(selection,selection_pin,audit,fresh,fresh['snapshot_sha256'])
    now=queue.iso(datetime.now(timezone.utc));details=[]
    for r in old['manual_review_candidates']:
        raw=api.get('/actions/runs/%s'%integer(r['run_id']))
        details.append(queue.run_row(raw,now))
    result=recheck(old,old_pin,new,new['plan_sha256'],details)
    current=[fetch_pr(api,r['number'],max_pages) for r in fresh['final_pull_requests']]
    branches=branch_inventory(api,max_pages)
    main=tree.sha(api.get('/branches/main')['commit']['sha'])
    stable=(current==fresh['final_pull_requests'] and main==selection['main_sha'] and
            branches['coverage']['complete_as_reported'] and
            sorted(branches['refs'],key=lambda r:r['number'])==
            sorted(fresh['final_open_branches']['refs'],key=lambda r:r['number']))
    body={k:v for k,v in result.items() if k not in ('format','recheck_sha256')}
    body['immediate_pr_branch_main_recheck_matches']=stable
    body['requires_fresh_human_review']=body['requires_fresh_human_review'] or not stable
    if not stable:
        body['stale_run_ids']=sorted(set(body['stale_run_ids'])|set(body['unchanged_run_ids']))
        body['unchanged_run_ids']=[]
    return signed(RECHECK,body,'recheck_sha256')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    for mode in ('freeze','scan','plan','recheck'):
        a=sub.add_parser(mode);a.add_argument('--output',required=True)
        if mode=='freeze':a.add_argument('--spec',required=True)
        elif mode=='scan':
            a.add_argument('--selection',required=True);a.add_argument('--selection-sha256',required=True)
            a.add_argument('--max-pages',type=int,default=5)
        elif mode=='plan':
            for k in ('selection','selection-sha256','audit','snapshot','snapshot-sha256'):a.add_argument('--'+k,required=True)
        else:
            for k in ('old-plan','old-plan-sha256','selection','selection-sha256','audit'):a.add_argument('--'+k,required=True)
            a.add_argument('--max-pages',type=int,default=5)
    a=p.parse_args(argv)
    try:
        read=queue.read_json
        if a.command=='freeze':result=freeze_selection(read(a.spec))
        elif a.command=='scan':
            selection=read(a.selection);validate_selection(selection,a.selection_sha256)
            api=queue.Api(selection['repository'],os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN'))
            result=scan(api,selection,a.selection_sha256,max_pages=a.max_pages)
        elif a.command=='plan':result=plan(read(a.selection),a.selection_sha256,read(a.audit),read(a.snapshot),a.snapshot_sha256)
        else:
            old=verify(read(a.old_plan),a.old_plan_sha256,PLAN,'plan_sha256')
            api=queue.Api(old['repository'],os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN'))
            result=live_recheck(api,old,a.old_plan_sha256,read(a.selection),a.selection_sha256,read(a.audit),max_pages=a.max_pages)
        queue.write_json(a.output,result)
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError) as exc:
        p.exit(2,'Supersession review refused: '+str(exc)+'\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
