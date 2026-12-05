"""Partition an exact failed integration batch for independent diagnosis (#1712).

Shared edits, source ancestry and declared dependencies remain together. This
only proposes diagnostic subsets; it never constructs branches or starts CI.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import subprocess

from scripts import ci_batch_audit as tree
from scripts import ci_batch_supersession as sup
from scripts import ci_queue_inventory as queue
from scripts.ci_integration_queue import reservation_blockers

PLAN = 'owg.ci-failure-isolation-plan.v1'
REVIEW = 'owg.ci-failure-isolation-review.v1'
MAX_GROUPS = 8
FAILURES = ('failure', 'timed_out')
require = tree.require


def identity(selection):
    return {r['pr']:r for r in selection['sources']}


def target_failures(selection, snapshot):
    number=selection['candidate_pr'];head=selection['candidate_head'];rid=snapshot['repository_id']
    coverage=snapshot['run_coverage'][str(number)]
    require(coverage['complete_as_reported'] is True,'Candidate run inventory incomplete')
    raw=snapshot['runs'][str(number)]
    require(not any(r['head_sha']==head and r['event']=='pull_request' and not sup.exact_run(r,head,number,rid) for r in raw),
            'Ambiguous exact-head workflow association')
    latest=sup.latest_runs(raw,head,number,rid)
    failures=[]
    for name,r in sorted(latest.items()):
        if r['status']!='completed' or r['conclusion'] not in FAILURES or name in sup.PROTECTED:
            continue
        failed_jobs=[];complete=False
        if name=='tests':
            jobs=snapshot['candidate_test_jobs'];cv=snapshot['candidate_job_coverage']
            complete=bool(cv and cv['complete_as_reported'] and all(j['run_id']==r['id'] and
                j['run_attempt']==r['run_attempt'] and j['head_sha']==head for j in jobs))
            if complete:
                failed_jobs=sorted({j['name'] for j in jobs if j['status']=='completed' and j['conclusion'] in FAILURES})
        failures.append({'workflow_id':r['workflow_id'],'workflow_name':name,'run_id':r['id'],'run_attempt':r['run_attempt'],
                         'conclusion':r['conclusion'],'failed_native_jobs':failed_jobs,'native_job_inventory_complete':complete})
    require(failures,'No exact candidate workflow failure or timeout established')
    return failures


def frozen_sources(selection,audit):
    require(sup.audit_matches(audit,selection),'Exact parent source preservation required')
    sources=identity(selection);paths=audit.get('paths')
    require(isinstance(paths,list) and len(paths)<=tree.MAX_CHANGED,'Missing exact changed-path inventory')
    counts=defaultdict(set);seen=set();shared=[]
    for row in paths:
        require(isinstance(row,dict) and isinstance(row.get('path'),str) and row['path'] not in seen and
                row.get('status') in ('exact_source_entry','exact_nonoverlapping_union'),'Invalid preserved path')
        seen.add(row['path']);members=[]
        for entry in row['sources']:
            n=entry['pr'];require(n in sources and n not in members,'Unexpected or duplicate source path member')
            require(entry.get('before')!=entry.get('after'),'Unchanged path in source delta')
            members.append(n);counts[n].add(row['path'])
        require(members,'Path without source membership')
        if len(members)>1:shared.append((row['path'],sorted(members)))
    for row in audit['sources']:
        require(row.get('changed_paths')==len(counts[row['pr']]),'Source path count differs from audit')
    return sources,counts,shared


def ancestry_edges(git,selection):
    sources=identity(selection);rows=[];numbers=sorted(sources)
    for i,a in enumerate(numbers):
        for b in numbers[i+1:]:
            if git.ancestor(sources[a]['head'],sources[b]['head']):rows.append({'before':a,'after':b})
            elif git.ancestor(sources[b]['head'],sources[a]['head']):rows.append({'before':b,'after':a})
    return sorted(rows,key=lambda r:(r['before'],r['after']))


def dependency_edges(sources,declared,ancestry,shared):
    require(isinstance(declared,list) and len(declared)<=400,'Invalid dependency declarations')
    reasons=defaultdict(list);seen=set()
    for row in declared:
        sup.exact(row,('before','after','evidence_sha256'))
        a,b=row['before'],row['after'];sup.pin(row['evidence_sha256'])
        require(type(a) is int and type(b) is int and a in sources and b in sources and a!=b and (a,b) not in seen,
                'Invalid or duplicate declared dependency')
        seen.add((a,b));reasons[tuple(sorted((a,b)))].append({'kind':'declared_dependency',**row})
    require(isinstance(ancestry,list) and len(ancestry)<=400,'Invalid ancestry inventory')
    seen=set()
    for row in ancestry:
        sup.exact(row,('before','after'));a,b=row['before'],row['after']
        require(a in sources and b in sources and a!=b and (a,b) not in seen and (b,a) not in seen,'Invalid ancestry edge')
        seen.add((a,b));reasons[tuple(sorted((a,b)))].append({'kind':'source_ancestry',**row})
    for path,members in shared:
        # Connect every member to the first, without a quadratic list of
        # edges for the same shared path. Connectivity preserves all edits.
        for n in members[1:]:reasons[(members[0],n)].append({'kind':'shared_changed_path','path':path})
    return [{'sources':list(edge),'reasons':rows} for edge,rows in sorted(reasons.items())]


def components(sources,counts,edges):
    adjacent={n:set() for n in sources}
    for e in edges:
        a,b=e['sources'];adjacent[a].add(b);adjacent[b].add(a)
    seen=set();out=[]
    for start in sorted(sources):
        if start in seen:continue
        todo=[start];members=set()
        while todo:
            n=todo.pop()
            if n in members:continue
            members.add(n);todo.extend(adjacent[n]-members)
        seen.update(members)
        paths=set().union(*(counts[n] for n in members))
        out.append({'component_id':tree.digest(sorted(members)),'source_prs':sorted(members),
                    'changed_path_count':len(paths),'weight':max(1,len(paths))})
    return out


def partition(comps,count):
    queue.integer(count,2,MAX_GROUPS)
    if len(comps)<2:return []
    count=min(count,len(comps))
    rows=[{'component_ids':[],'source_prs':[],'estimated_weight':0} for _ in range(count)]
    for c in sorted(comps,key=lambda r:(-r['weight'],r['source_prs'])):
        group=min(rows,key=lambda r:(r['estimated_weight'],len(r['source_prs']),rows.index(r)))
        group['component_ids'].append(c['component_id']);group['source_prs'].extend(c['source_prs']);group['estimated_weight']+=c['weight']
    for g in rows:
        g['component_ids'].sort();g['source_prs'].sort();g['group_id']=tree.digest(g['source_prs'])
    return sorted(rows,key=lambda g:g['source_prs'])


def build(selection,selection_pin,audit,snapshot,snapshot_pin,declared,ancestry,group_count):
    sup.validate_selection(selection,selection_pin)
    require(not reservation_blockers(selection,selection_pin,snapshot,snapshot_pin,allow_candidate_ready=True),
            'Parent PR, main or inherited review state changed')
    sources,counts,shared=frozen_sources(selection,audit)
    failures=target_failures(selection,snapshot)
    edges=dependency_edges(sources,declared,ancestry,shared)
    comps=components(sources,counts,edges);groups=partition(comps,group_count)
    body={'selection_sha256':selection_pin,'audit_sha256':selection['audit_sha256'],'snapshot_sha256':snapshot_pin,
          'repository':selection['repository'],'main_sha':selection['main_sha'],'parent_candidate_pr':selection['candidate_pr'],
          'parent_candidate_head':selection['candidate_head'],'failed_workflows':failures,'declared_dependencies':declared,
          'source_ancestry':ancestry,'dependency_edges':edges,'components':comps,'requested_groups':group_count,
          'groups':groups,'partition_available':bool(groups),'weights_are_changed_path_counts':True,
          'dependency_completeness_verified':False,'culprit_identified':False,'functional_independence_verified':False,
          'branches_created':False,'ci_dispatched':False,'merge_authorized':False}
    return sup.signed(PLAN,body,'plan_sha256')


def validate_plan(frozen,pin,selection,audit,snapshot):
    sup.verify(frozen,pin,PLAN,'plan_sha256')
    expected=build(selection,frozen['selection_sha256'],audit,snapshot,frozen['snapshot_sha256'],
        frozen['declared_dependencies'],frozen['source_ancestry'],frozen['requested_groups'])
    require(expected==frozen,'Original failed batch or partition changed')
    return {r['group_id']:r for r in frozen['groups']}


def compare_target(target,child,child_snapshot,latest):
    name=target['workflow_name'];run=latest.get(name)
    if run is None or run['workflow_id']!=target['workflow_id']:
        return {'workflow_name':name,'status':'target_not_observed','run_id':None,'native_jobs':[]}
    status='target_pending_or_unknown'
    if sup.success(run):status='target_passed'
    elif run['status']=='completed' and run['conclusion'] in FAILURES:status='target_failed'
    job_rows=[]
    if name=='tests' and target['failed_native_jobs']:
        coverage=child_snapshot['candidate_job_coverage'];jobs=child_snapshot['candidate_test_jobs']
        valid=coverage and coverage['complete_as_reported'] and all(j['run_id']==run['id'] and
            j['run_attempt']==run['run_attempt'] and j['head_sha']==child['candidate_head'] for j in jobs)
        if not valid:status='target_native_job_inventory_unknown'
        else:
            by_name=defaultdict(list)
            for j in jobs:by_name[j['name']].append(j)
            for n in target['failed_native_jobs']:
                matches=by_name[n]
                j=matches[0] if len(matches)==1 else None
                state='passed' if sup.success(j) else 'failed' if j and j['status']=='completed' and j['conclusion'] in FAILURES else 'unknown'
                job_rows.append({'name':n,'status':state})
            if any(j['status']=='unknown' for j in job_rows):status='target_native_job_inventory_unknown'
            elif status=='target_failed' and not any(j['status']=='failed' for j in job_rows):status='different_native_failure_observed'
            elif status=='target_passed' and any(j['status']!='passed' for j in job_rows):status='target_native_job_inventory_unknown'
    return {'workflow_name':name,'status':status,'run_id':run['id'],'run_attempt':run['run_attempt'],'native_jobs':job_rows}


def inspect_child(parent,group,child,audit,snapshot,expected_targets):
    key=child['selection_sha256'];sup.validate_selection(child,key)
    source=identity(parent)
    require(child['repository']==parent['repository'] and child['main_sha']==parent['main_sha'] and
            child['candidate_pr'] not in ({parent['candidate_pr']}|set(source)) and
            child['candidate_head'] not in ({parent['candidate_head'],parent['main_sha']}|{r['head'] for r in source.values()}),
            'Subset candidate must be distinct and use the exact parent main')
    require(child['sources']==[source[n] for n in group['source_prs']],'Subset sources or inherited approval records changed')
    require(sup.audit_matches(audit,child),'Subset does not preserve exact source delta')
    require(not reservation_blockers(child,key,snapshot,snapshot['snapshot_sha256'],allow_candidate_ready=True),
            'Subset selection moved or has inherited review blockers')
    number=child['candidate_pr'];head=child['candidate_head'];rid=snapshot['repository_id']
    require(snapshot['run_coverage'][str(number)]['complete_as_reported'],'Subset run inventory incomplete')
    raw=snapshot['runs'][str(number)]
    require(not any(r['head_sha']==head and r['event']=='pull_request' and not sup.exact_run(r,head,number,rid) for r in raw),
            'Ambiguous subset run association')
    latest=sup.latest_runs(raw,head,number,rid)
    targets=[compare_target(t,child,snapshot,latest) for t in expected_targets]
    result=sup.plan(child,key,audit,snapshot,snapshot['snapshot_sha256'])
    failed=any(t['status']=='target_failed' for t in targets)
    passed=all(t['status']=='target_passed' for t in targets) and not result['blockers']
    status='target_failure_observed' if failed else 'all_targets_and_candidate_diagnostic_passed' if passed else 'additional_evidence_required'
    return {'group_id':group['group_id'],'source_prs':group['source_prs'],'candidate_pr':number,'candidate_head':head,
            'selection_sha256':key,'audit_sha256':child['audit_sha256'],'snapshot_sha256':snapshot['snapshot_sha256'],
            'status':status,'targets':targets,'candidate_diagnostic_blockers':result['blockers']}


def review(frozen,pin,selection,audit,snapshot,results):
    groups=validate_plan(frozen,pin,selection,audit,snapshot)
    require(isinstance(results,list) and len(results)<=len(groups),'Invalid subset inventory')
    by_group={};prs=set();heads=set()
    for item in results:
        sup.exact(item,('group_id','selection','audit','snapshot'))
        gid=item['group_id'];require(gid in groups and gid not in by_group,'Unexpected or duplicate group')
        row=inspect_child(selection,groups[gid],item['selection'],item['audit'],item['snapshot'],frozen['failed_workflows'])
        require(row['candidate_pr'] not in prs and row['candidate_head'] not in heads,'Subset candidate reused across groups')
        prs.add(row['candidate_pr']);heads.add(row['candidate_head']);by_group[gid]=row
    rows=[];next_steps=[]
    for gid,group in groups.items():
        row=by_group.get(gid,{'group_id':gid,'source_prs':group['source_prs'],'status':'not_tested','targets':[]})
        rows.append(row)
        if row['status']=='target_failure_observed':
            next_steps.append({'group_id':gid,'suggestion':'partition_remaining_independent_components' if len(group['component_ids'])>1
                else 'inspect_failed_workflow_in_indivisible_component','source_prs':group['source_prs']})
        elif row['status'] in ('not_tested','additional_evidence_required'):
            next_steps.append({'group_id':gid,'suggestion':'complete_exact_subset_evidence','source_prs':group['source_prs']})
    if not groups:status='no_safe_partition_available'
    elif all(r['status']=='all_targets_and_candidate_diagnostic_passed' for r in rows):status='interaction_or_nonreproducible_failure_needs_review'
    elif any(r['status']=='target_failure_observed' for r in rows):status='failure_observed_in_subset_not_culprit_proof'
    else:status='incomplete_diagnostic_evidence'
    if status=='interaction_or_nonreproducible_failure_needs_review':
        next_steps.append({'group_id':None,'suggestion':'inspect_cross_group_interactions_or_flakiness_before_new_batch','source_prs':sorted(identity(selection))})
    return sup.signed(REVIEW,{'plan_sha256':pin,'status':status,'groups':rows,'next_steps':next_steps,
        'same_failure_signature_verified':False,'culprit_identified':False,'functional_equivalence_verified':False,
        'dependency_completeness_verified':False,'ci_dispatched':False,'merge_authorized':False},'review_sha256')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    for mode in ('plan','review'):
        a=sub.add_parser(mode)
        for k in ('selection','audit','snapshot','output'):a.add_argument('--'+k,required=True)
        if mode=='plan':
            for k in ('repo','selection-sha256','snapshot-sha256','dependencies'):a.add_argument('--'+k,required=True)
            a.add_argument('--groups',type=int,default=2)
        else:
            for k in ('plan','plan-sha256','results'):a.add_argument('--'+k,required=True)
    a=p.parse_args(argv)
    try:
        read=queue.read_json;selection,audit,snapshot=read(a.selection),read(a.audit),read(a.snapshot)
        if a.command=='plan':
            git=tree.Git(a.repo)
            recomputed=tree.audit(git,selection['main_sha'],selection['candidate_head'],
                [{k:r[k] for k in ('pr','head')} for r in selection['sources']])
            require(tree.digest(recomputed)==tree.digest(audit),'Local exact tree audit changed')
            result=build(selection,a.selection_sha256,audit,snapshot,a.snapshot_sha256,read(a.dependencies),
                ancestry_edges(git,selection),a.groups)
        else:result=review(read(a.plan),a.plan_sha256,selection,audit,snapshot,read(a.results))
        queue.write_json(a.output,result)
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError,subprocess.SubprocessError) as exc:
        p.exit(2,'Failure isolation refused: '+str(exc)+'\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
