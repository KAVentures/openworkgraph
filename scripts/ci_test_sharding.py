"""Plan and verify a measured, isolated pytest file-sharding pilot (#1712).

Does not alter CI workflows or required checks. Execute only on trusted code.
The existing complete native suite and repeat remain mandatory.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import os
from pathlib import Path, PurePosixPath
from statistics import median
import subprocess
import sys

from scripts.ci_batch_audit import digest, require, sha
from scripts.ci_queue_inventory import integer, read_json, seconds, write_json
from scripts.ci_test_inventory_plugin import FORMAT as INVENTORY, PHASES, MAX_TESTS, valid_nodeid

PLAN = 'owg.ci-file-sharding-plan.v1'
REVIEW = 'owg.ci-file-sharding-review.v1'
MAX_SHARDS = 32
MAX_FILES = 10000
MAX_REPORTS = 100000


def file_for(nodeid):
    require(valid_nodeid(nodeid),'Invalid test ID')
    path=nodeid.split('::',1)[0]
    p=PurePosixPath(path)
    require(path==p.as_posix() and not p.is_absolute() and not path.startswith('-') and
            '\\' not in path and all(x not in ('','.','..') for x in p.parts) and p.suffix=='.py',
            'Expected a canonical relative Python test-file path')
    return path


def validate_phase(value):
    require(isinstance(value,dict) and set(value)=={'outcome','duration_ms','expected_failure'} and
            value['outcome'] in ('passed','failed','skipped') and type(value['expected_failure']) is bool,
            'Invalid phase report')
    integer(value['duration_ms'],0,10**10)


def outcome(phases):
    if any(v['outcome']=='failed' for v in phases.values()):return 'failed'
    if 'setup' not in phases or 'teardown' not in phases:return 'incomplete'
    if phases['setup']['outcome']=='skipped':return 'xfailed' if phases['setup']['expected_failure'] else 'skipped'
    if 'call' not in phases:return 'incomplete'
    call=phases['call']
    if call['expected_failure']:return 'xfailed' if call['outcome']=='skipped' else 'xpassed'
    return call['outcome']


def inventory(value,pin,mode):
    require(isinstance(value,dict) and value.get('format')==INVENTORY and value.get('mode')==mode and
            value.get('inventory_sha256')==pin and digest({k:v for k,v in value.items() if k!='inventory_sha256'})==pin and
            value.get('runner_isolation_verified') is False and value.get('full_suite_acceptance_verified') is False,
            'Inventory pin or format changed')
    head=sha(value['commit_sha'])
    require(value.get('collection_completed') is True and
            all(type(value.get(k)) is int and value[k]==0 for k in ('collection_errors','deselected_count',
                'duplicate_reports_or_nodeids','unexpected_reports','invalid_metadata')),
            'Collection is incomplete or filtered')
    for key in ('before','after'):
        state=value[key]
        require(state.get('head')==head and state.get('tracked_clean') is True and state.get('repository_databases_absent') is True,
                'Checkout changed or repository database assertion failed')
    require(isinstance(value.get('checkout_scope'),str) and bool(value['checkout_scope']) and
            isinstance(value.get('checkout_path_sha256'),str) and len(value['checkout_path_sha256'])==64,
            'Missing declared checkout identity')
    integer(value['wall_ms'],0,10**12);integer(value['exit_status'],0,255)
    require(seconds(value['started_at'],value['finished_at']) is not None,'Invalid execution interval')
    rows=value.get('tests')
    require(isinstance(rows,list) and 0<len(rows)<=MAX_TESTS,'Invalid test inventory')
    index={}
    for row in rows:
        require(isinstance(row,dict) and set(row)=={'nodeid','phases'},'Invalid test row')
        n=row['nodeid'];file_for(n)
        require(n not in index and isinstance(row['phases'],dict) and set(row['phases'])<=set(PHASES),'Duplicate node or invalid phases')
        if mode=='collection':require(not row['phases'],'Collection report contains executed tests')
        for phase in row['phases'].values():validate_phase(phase)
        index[n]=row['phases']
    if mode=='collection':require(value['exit_status']==0,'Collection failed')
    return index


def weight_by_file(nodes, baseline):
    grouped=defaultdict(list)
    for n in nodes:grouped[file_for(n)].append(n)
    require(len(grouped)<=MAX_FILES,'Too many test files')
    known=[sum(v['duration_ms'] for v in phases.values()) for phases in baseline.values()
           if outcome(phases)!='incomplete']
    fallback=max(1,int(median(known))) if known else 1000
    rows={}
    for file,ids in grouped.items():
        weight=0;measured=0
        for n in ids:
            phases=baseline.get(n,{})
            if outcome(phases)=='incomplete':weight+=fallback
            else:weight+=max(1,sum(v['duration_ms'] for v in phases.values()));measured+=1
        rows[file]={'nodeids':ids,'estimated_weight_ms':weight,'measured_test_count':measured,
                    'fallback_test_count':len(ids)-measured}
    return rows,fallback


def units(files, groups):
    require(isinstance(groups,list) and len(groups)<=MAX_FILES,'Invalid co-location groups')
    used=set();result=[]
    for group in groups:
        require(isinstance(group,list) and len(group)>=2 and len(set(group))==len(group) and
                all(f in files and f not in used for f in group),'Co-location groups must be disjoint known files')
        used.update(group);result.append(sorted(group))
    result.extend([[f] for f in files if f not in used])
    return result


def plan(collection,collection_pin,baseline,baseline_pin,shard_count,groups):
    nodes=inventory(collection,collection_pin,'collection')
    history={}
    if baseline is not None:
        history=inventory(baseline,baseline_pin,'execution')
        require(baseline['commit_sha']==collection['commit_sha'] and set(history)==set(nodes),
                'Baseline must cover exactly the same tree and test IDs')
    else:require(baseline_pin is None,'Baseline missing')
    files,fallback=weight_by_file(nodes,history);blocks=units(files,groups)
    integer(shard_count,1,min(MAX_SHARDS,len(blocks)))
    def weight(block):return sum(files[f]['estimated_weight_ms'] for f in block)
    assignments=[{'shard':i,'files':[],'estimated_weight_ms':0} for i in range(1,shard_count+1)]
    for block in sorted(blocks,key=lambda b:(-weight(b),b)):
        target=min(assignments,key=lambda r:(r['estimated_weight_ms'],r['shard']))
        target['files'].extend(block);target['estimated_weight_ms']+=weight(block)
    for row in assignments:
        # Preserve the original collection's file order within each shard.
        selected=set(row['files']);row['files']=[f for f in files if f in selected]
        row['nodeids']=[n for n in nodes if file_for(n) in selected]
        row['test_count']=len(row['nodeids'])
    body={'format':PLAN,'commit_sha':collection['commit_sha'],'collection_sha256':collection_pin,
          'baseline_sha256':baseline_pin,'test_count':len(nodes),'file_count':len(files),
          'shard_count':shard_count,'co_located_groups':groups,'fallback_weight_per_test_ms':fallback,
          'files':[{'file':f,**r} for f,r in files.items()],'shards':assignments,
          'estimated_weights_only':True,'required_check_replacement_authorized':False}
    return {**body,'plan_sha256':digest(body)}


def validate_plan(frozen,pin,collection,baseline):
    require(isinstance(frozen,dict) and frozen.get('format')==PLAN and frozen.get('plan_sha256')==pin,
            'Wrong frozen plan pin')
    expected=plan(collection,frozen['collection_sha256'],baseline,frozen['baseline_sha256'],
                  frozen['shard_count'],frozen['co_located_groups'])
    require(frozen==expected,'Frozen plan or original inventory changed')
    return {r['shard']:r for r in frozen['shards']}


def compare(frozen,pin,collection,baseline,shard_results):
    shards=validate_plan(frozen,pin,collection,baseline)
    require(isinstance(shard_results,list) and len(shard_results)<=len(shards),'Invalid shard report inventory')
    index={};all_nodes={};scopes=set();reused=[];mismatches=[];missing=[];statuses=[];wall=[];starts=[];ends=[]
    for row in shard_results:
        require(isinstance(row,dict) and set(row)=={'shard','report','inventory_sha256'},'Invalid shard report')
        shard=row['shard'];integer(shard,1,len(shards));require(shard not in index,'Duplicate shard report')
        report=row['report'];nodes=inventory(report,row['inventory_sha256'],'execution')
        require(report['commit_sha']==frozen['commit_sha'],'Shard tested a different commit')
        wanted=set(shards[shard]['nodeids']);actual=set(nodes)
        if wanted!=actual:mismatches.append({'shard':shard,'missing_ids':sorted(wanted-actual),'unexpected_ids':sorted(actual-wanted)})
        scope=report['checkout_scope']
        if scope in scopes:reused.append(scope)
        scopes.add(scope);index[shard]=report
        for n,phases in nodes.items():all_nodes.setdefault(n,[]).append(outcome(phases))
        statuses.append({'shard':shard,'exit_status':report['exit_status'],'outcomes':dict(Counter(outcome(p) for p in nodes.values())),
                         'inventory_sha256':row['inventory_sha256'],'wall_ms':report['wall_ms']})
        wall.append(report['wall_ms']);starts.append(report['started_at']);ends.append(report['finished_at'])
    missing=sorted(set(shards)-set(index));wanted={n for r in shards.values() for n in r['nodeids']}
    absent=sorted(wanted-set(all_nodes));extra=sorted(set(all_nodes)-wanted);duplicates=sorted(n for n,v in all_nodes.items() if len(v)!=1)
    full=not (missing or mismatches or absent or extra or duplicates)
    outcomes_complete=full and all(v[0]!='incomplete' for v in all_nodes.values())
    all_pass=outcomes_complete and all(r['exit_status']==0 for r in statuses) and all(v[0]!='failed' for v in all_nodes.values())
    baseline_nodes=inventory(baseline,frozen['baseline_sha256'],'execution') if baseline is not None else None
    changed=[]
    if baseline_nodes is not None:
        changed=[{'nodeid':n,'baseline':outcome(baseline_nodes[n]),'shard':v[0]} for n,v in sorted(all_nodes.items())
                 if n in baseline_nodes and len(v)==1 and outcome(baseline_nodes[n])!=v[0]]
    comparable=all_pass and not reused and baseline_nodes is not None and baseline['exit_status']==0 and not changed and \
        all(outcome(p) not in ('incomplete','failed') for p in baseline_nodes.values())
    total=sum(wall) if not missing else None
    longest=max(wall) if wall and not missing else None
    # Cross-runner clocks and queue delays are not attested by pytest. This
    # envelope is an observed timestamp span, not a measured CI queue speedup.
    envelope=seconds(min(starts),max(ends)) if starts and not missing else None
    base_wall=baseline['wall_ms'] if baseline is not None else None
    body={'format':REVIEW,'plan_sha256':pin,'commit_sha':frozen['commit_sha'],'planned_shards':len(shards),
          'shard_results':sorted(statuses,key=lambda r:r['shard']),'missing_shards':missing,'per_shard_mismatches':mismatches,
          'missing_test_ids':absent,'unexpected_test_ids':extra,'duplicate_test_ids':duplicates,
          'exact_test_inventory_equal':full,'all_planned_outcomes_complete':outcomes_complete,
          'all_shards_report_success':all_pass,'reused_checkout_scopes':reused,'baseline_outcome_changes':changed,
          'comparable_declared_pilot':comparable,'baseline_wall_ms':base_wall,'sum_shard_wall_ms':total,
          'longest_shard_wall_ms':longest,'reported_timestamp_envelope_seconds':envelope,
          'baseline_minus_longest_ms':base_wall-longest if comparable and longest is not None else None,
          'runner_isolation_verified':False,'cross_runner_clocks_verified':False,'billed_runner_minutes_verified':False,
          'full_suite_acceptance_verified':False,'required_check_replacement_authorized':False}
    return {**body,'review_sha256':digest(body)}


def run_shard(repo,frozen,pin,collection,baseline,shard,scope,output,confirmed):
    require(confirmed is True,'Explicit trusted checkout confirmation required')
    assignments=validate_plan(frozen,pin,collection,baseline)
    integer(shard,1,len(assignments));root=Path(repo).resolve(strict=True)
    out=Path(output).absolute();require(not out.resolve().is_relative_to(root),'Keep report outside checkout')
    require(not out.exists() and not out.is_symlink(),'Report already exists')
    for file in assignments[shard]['files']:
        candidate=root/file
        require(candidate.is_file() and candidate.resolve().is_relative_to(root) and not candidate.is_symlink(),
                'Test file missing or unsafe')
    command=[sys.executable,'-m','pytest','-q','-p','scripts.ci_test_inventory_plugin',
             '--owg-ci-record',str(out),'--owg-ci-commit',frozen['commit_sha'],'--owg-ci-scope',scope,
             *assignments[shard]['files']]
    # The runner has explicitly selected a trusted checkout. No shell is used.
    env=os.environ.copy();env.pop('PYTEST_ADDOPTS',None)
    return subprocess.run(command,cwd=root,env=env,check=False).returncode


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    for mode in ('plan','run-shard','review'):
        a=sub.add_parser(mode);a.add_argument('--collection',required=True);a.add_argument('--baseline')
        a.add_argument('--output',required=True)
        if mode=='plan':
            a.add_argument('--collection-sha256',required=True);a.add_argument('--baseline-sha256')
            a.add_argument('--shards',type=int,required=True);a.add_argument('--co-locate')
        else:
            a.add_argument('--plan',required=True);a.add_argument('--plan-sha256',required=True)
            if mode=='run-shard':
                a.add_argument('--repo',required=True);a.add_argument('--shard',type=int,required=True)
                a.add_argument('--scope',required=True);a.add_argument('--confirm-trusted-checkout',action='store_true',required=True)
            else:a.add_argument('--reports',required=True,help='JSON list of {shard,report,inventory_sha256} objects')
    a=p.parse_args(argv)
    try:
        collection=read_json(a.collection);baseline=read_json(a.baseline) if a.baseline else None
        if a.command=='plan':
            groups=read_json(a.co_locate) if a.co_locate else []
            result=plan(collection,a.collection_sha256,baseline,a.baseline_sha256,a.shards,groups)
        else:
            frozen=read_json(a.plan)
            if a.command=='run-shard':return run_shard(a.repo,frozen,a.plan_sha256,collection,baseline,a.shard,a.scope,a.output,a.confirm_trusted_checkout)
            result=compare(frozen,a.plan_sha256,collection,baseline,read_json(a.reports))
        write_json(a.output,result)
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError,subprocess.SubprocessError) as exc:
        p.exit(2,'Sharding pilot refused: '+str(exc)+'\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
