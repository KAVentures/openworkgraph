import copy
import json
from pathlib import Path
import subprocess
import sys
import pytest
from scripts import ci_test_sharding as shard
from scripts import ci_test_inventory_plugin as plugin
from scripts.ci_batch_audit import digest

HEAD='a'*40
NODES=['tests/test_a.py::test_a[1]','tests/test_a.py::test_a[2]', 'tests/test_b.py::test_b','tests/test_c.py::test_c','tests/test_d.py::test_d']


def repin(r):r['inventory_sha256']=digest({k:v for k,v in r.items() if k!='inventory_sha256'});return r


def phases(ms=100):
    return {k:{'outcome':'passed','duration_ms':ms,'expected_failure':False} for k in plugin.PHASES}


def report(nodes,mode='execution',scope='scope',weights=None):
    state={'head':HEAD,'tracked_clean':True,'repository_databases_absent':True}
    rows=[{'nodeid':n,'phases':phases((weights or {}).get(n,100)) if mode=='execution' else {}} for n in nodes]
    return repin({'format':plugin.FORMAT,'commit_sha':HEAD,'checkout_scope':scope,'checkout_path_sha256':'b'*64,'mode':mode,
      'started_at':'2026-01-01T10:00:00Z','finished_at':'2026-01-01T10:00:10Z','wall_ms':10000,
      'before':state,'after':dict(state),'collection_completed':True,'exit_status':0,'collection_errors':0,'deselected_count':0,
      'duplicate_reports_or_nodeids':0,'unexpected_reports':0,'invalid_metadata':0,'tests':rows,
      'runner_isolation_verified':False,'full_suite_acceptance_verified':False})


@pytest.fixture
def dataset():
    c=report(NODES,'collection');b=report(NODES,weights={NODES[0]:500,NODES[1]:500})
    p=shard.plan(c,c['inventory_sha256'],b,b['inventory_sha256'],2,[])
    rows=[]
    for s in p['shards']:
        r=report(s['nodeids'],scope='shard'+str(s['shard']));r['wall_ms']=6000;repin(r)
        rows.append({'shard':s['shard'],'report':r,'inventory_sha256':r['inventory_sha256']})
    return c,b,p,rows


def compare(d):c,b,p,r=d;return shard.compare(p,p['plan_sha256'],c,b,r)


def test_exact_inventory_file_group_and_measured_weight(dataset):
    c,b,p,rows=dataset
    assert p['test_count']==5 and p['file_count']==4
    a=next(s for s in p['shards'] if 'tests/test_a.py' in s['files'])
    assert NODES[0] in a['nodeids'] and NODES[1] in a['nodeids']
    assert p['files'][0]['estimated_weight_ms']==3000
    r=compare(dataset)
    assert r['exact_test_inventory_equal'] and r['comparable_declared_pilot']
    assert r['baseline_minus_longest_ms']==4000 and r['sum_shard_wall_ms']==12000
    assert not r['required_check_replacement_authorized'] and not r['runner_isolation_verified']


def test_co_location_and_stability(dataset):
    c,b,_,_=dataset;groups=[['tests/test_a.py','tests/test_b.py']]
    p=shard.plan(c,c['inventory_sha256'],b,b['inventory_sha256'],2,groups)
    assert p==shard.plan(c,c['inventory_sha256'],b,b['inventory_sha256'],2,groups)
    assert any(set(groups[0])<=set(s['files']) for s in p['shards'])


def test_no_baseline_has_explicit_estimated_weights(dataset):
    c=dataset[0];p=shard.plan(c,c['inventory_sha256'],None,None,2,[])
    assert all(f['measured_test_count']==0 and f['fallback_test_count']==len(f['nodeids']) for f in p['files'])


def test_missing_shard_does_not_pass(dataset):
    dataset[3].pop();r=compare(dataset)
    assert r['missing_shards'] and r['missing_test_ids'] and not r['exact_test_inventory_equal']
    assert r['baseline_minus_longest_ms'] is None


def test_outcome_regression_blocks_comparison(dataset):
    row=dataset[3][0];row['report']['tests'][0]['phases']['call']['outcome']='skipped';repin(row['report']);row['inventory_sha256']=row['report']['inventory_sha256']
    r=compare(dataset);assert r['exact_test_inventory_equal'] and r['baseline_outcome_changes'] and not r['comparable_declared_pilot']


def test_reused_scope_blocks_comparison(dataset):
    a,b=dataset[3];b['report']['checkout_scope']=a['report']['checkout_scope'];repin(b['report']);b['inventory_sha256']=b['report']['inventory_sha256']
    r=compare(dataset);assert r['reused_checkout_scopes'] and not r['comparable_declared_pilot']


def test_duplicate_test_cross_shards_is_detected(dataset):
    a,b=dataset[3];b['report']['tests'].append(copy.deepcopy(a['report']['tests'][0]));repin(b['report']);b['inventory_sha256']=b['report']['inventory_sha256']
    r=compare(dataset);assert r['duplicate_test_ids'] and not r['exact_test_inventory_equal']


@pytest.mark.parametrize('bad',['changed_pin','different_commit','deselected','db_written','duplicate','wrong_mode','invalid_path'])
def test_invalid_inventory(dataset,bad):
    c=dataset[0];pin=c['inventory_sha256']
    if bad=='changed_pin':c['wall_ms']=2
    elif bad=='different_commit':c['after']['head']='c'*40;repin(c);pin=c['inventory_sha256']
    elif bad=='deselected':c['deselected_count']=1;repin(c);pin=c['inventory_sha256']
    elif bad=='db_written':c['after']['repository_databases_absent']=False;repin(c);pin=c['inventory_sha256']
    elif bad=='duplicate':c['tests'].append(c['tests'][0]);repin(c);pin=c['inventory_sha256']
    elif bad=='wrong_mode':c['mode']='execution';repin(c);pin=c['inventory_sha256']
    else:c['tests'][0]['nodeid']='../bad.py::x';repin(c);pin=c['inventory_sha256']
    with pytest.raises(ValueError):shard.inventory(c,pin,'collection')


@pytest.mark.parametrize('bad',['-bad.py::x','/abs.py::x','a/../b.py::x','a\\b.py::x','a.txt::x'])
def test_path_safety(bad):
    with pytest.raises(ValueError):shard.file_for(bad)


def test_actual_pytest_plugin_records_collection_and_phases(tmp_path):
    repo=tmp_path/'repo';repo.mkdir()
    def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL).decode().strip()
    git('init','-b','main');git('config','user.email','test@example.invalid');git('config','user.name','Test')
    (repo/'test_fixture.py').write_text('import pytest\n@pytest.mark.parametrize("x",[1,2])\ndef test_pass(x): assert x\n@pytest.mark.skip(reason="synthetic")\ndef test_skip(): pass\n')
    git('add','.');git('commit','-m','fixture');head=git('rev-parse','HEAD')
    import os
    env=os.environ.copy();env['PYTHONPATH']=str(Path(__file__).resolve().parents[1]);env.pop('PYTEST_ADDOPTS',None)
    reports=[]
    for mode in ('collection','execution'):
        out=tmp_path/(mode+'.json');cmd=[sys.executable,'-m','pytest','-q','-p','scripts.ci_test_inventory_plugin',
          '--owg-ci-record',str(out),'--owg-ci-commit',head,'--owg-ci-scope',mode]
        if mode=='collection':cmd.append('--collect-only')
        result=subprocess.run(cmd,cwd=repo,env=env,capture_output=True,text=True,timeout=30)
        assert result.returncode==0,result.stdout+result.stderr
        r=json.loads(out.read_text());nodes=shard.inventory(r,r['inventory_sha256'],mode);assert len(nodes)==3;reports.append(nodes)
    assert set(reports[0])==set(reports[1]);assert sorted(shard.outcome(p) for p in reports[1].values())==['passed','passed','skipped']
