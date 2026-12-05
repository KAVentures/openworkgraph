from copy import deepcopy
import subprocess

import pytest
from scripts import ci_workflow_contract as w
from scripts import ci_batch_audit as tree
from scripts import ci_batch_supersession as sup

BASE = '''name: tests
on:
  push:
    branches: [main]
  pull_request:
    paths: ['tests/**']
  workflow_dispatch:
jobs:
  pytest:
    strategy:
      matrix:
        os: [ubuntu-latest, windows-latest, macos-latest]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: python -m pytest -q
      - if: matrix.os == 'ubuntu-latest'
        run: python -m pytest -q
      - if: matrix.os == 'ubuntu-latest'
        shell: bash
        run: |
          test ! -e data/workflow_observer.db
          test ! -e data/gateway/openworkgraph_gateway.db
      - run: python scripts/helper.py
      - uses: ./.github/actions/local
'''


def base():
    return w.parse_workflow(BASE)


def change(doc, path, value):
    obj = doc
    for part in path[:-1]:
        obj = obj[part]
    obj[path[-1]] = value
    return doc


def test_yaml_on_off_not_boolean_and_no_code_execution():
    doc = base()
    assert 'on' in doc and 'pull_request' in doc['on']
    assert w.load_yaml('on: off\nflag: true\n') == {'on':'off','flag':True}


@pytest.mark.parametrize('bad',["a: 1\na: 2", 'a: &x [1]\nb: *x', 'a: !!python/object/apply:os.system [id]',
    'true: nope', 'a: .nan', 'a: [unterminated', 'a: {<<: nope}', 'a: '+ '['*70+'0'+']'*70])
def test_ambiguous_or_unsupported_yaml_rejected(bad):
    with pytest.raises(ValueError):
        w.load_yaml(bad)


def test_draft_cache_and_concurrency_only_classified_as_review():
    a=base();b=deepcopy(a)
    b['on']['pull_request']['types']=['opened','synchronize','reopened','ready_for_review']
    b['concurrency']={'group':'per-pr','cancel-in-progress':True}
    b['jobs']['pytest']['if']=w.DRAFT_GUARD
    b['jobs']['pytest']['steps'][0]['with'].update({'cache':'pip','cache-dependency-path':'pyproject.toml'})
    review,residual=w.classify(a,b)
    assert {r['kind'] for r in review}=={'trigger_extension_review','scheduling_review','draft_gate_review','cache_review'}
    assert not residual
    assert all(w.native_contract(b).values())


@pytest.mark.parametrize('path,value',[
    (('jobs','pytest','steps',1,'run'),'python -m pytest -q tests/test_small.py'),
    (('jobs','pytest','steps',2,'if'),'false'),
    (('jobs','pytest','steps',3,'run'),'echo ok'),
    (('jobs','pytest','strategy','matrix','os'),['ubuntu-latest']),
    (('jobs','pytest','continue-on-error'),True),
    (('jobs','pytest','runs-on'),'self-hosted'),
    (('jobs','pytest','steps',0,'uses'),'actions/setup-python@v6'),
    (('jobs','pytest','steps',0,'with','python-version'),'3.12'),
    (('on','pull_request','paths'),['other/**']),
    (('on','pull_request','types'),['opened']),
    (('on','push','branches'),['dev']),
    (('permissions',),{'contents':'write'}),
    (('jobs','pytest','if'),'false'),
    (('jobs','pytest','strategy','fail-fast'),True),
])
def test_coverage_sensitive_change_is_never_hidden(path,value):
    a=base();b=change(deepcopy(a),path,value)
    _,residual=w.classify(a,b)
    assert residual and all(r['kind']=='coverage_sensitive' for r in residual)


def test_nested_bool_int_type_change_not_hidden():
    a=base();a['env']={'flag':True};b=deepcopy(a);b['env']['flag']=1
    assert w.classify(a,b)[1]


def test_cache_change_cannot_hide_other_action_input_change():
    a=base();b=deepcopy(a)
    b['jobs']['pytest']['steps'][0]['with'].update({'cache':'pip','cache-dependency-path':'pyproject.toml','python-version':'3.12'})
    assert w.classify(a,b)[1]


def test_new_merge_group_event_only_review_not_readiness():
    a=base();b=deepcopy(a);b['on']['merge_group']={'types':['checks_requested']}
    review,residual=w.classify(a,b)
    assert review[0]['kind']=='trigger_extension_review' and not residual


def test_step_order_and_removal_are_coverage_sensitive():
    a=base();b=deepcopy(a);b['jobs']['pytest']['steps'].pop(2)
    assert w.classify(a,b)[1]
    assert not w.native_contract(b)['linux_full_suite_repeat_present']
    c=deepcopy(a);steps=c['jobs']['pytest']['steps'];steps[2],steps[3]=steps[3],steps[2]
    assert w.classify(a,c)[1]
    assert not w.native_contract(c)['full_repeat_and_database_order_preserved']


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        return subprocess.check_output(['git','-C',str(tmp_path),*args],stderr=subprocess.DEVNULL).decode().strip()
    git('init','-b','main');git('config','user.email','test@example.invalid');git('config','user.name','Test')
    def write(path,content):
        target=tmp_path/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(content,encoding='utf-8')
    write('.github/workflows/tests.yml',BASE)
    for name in sup.MANDATORY:
        if name!='tests':
            write('.github/workflows/'+name+'.yml',f'name: {name}\non: pull_request\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n')
    write('scripts/helper.py','print("helper")\n')
    write('scripts/nested.py','print("nested")\n')
    write('.github/actions/local/action.yml','name: local\nruns:\n  using: composite\n  steps:\n    - shell: bash\n      run: python scripts/nested.py\n')
    git('add','.');git('commit','-m','base');before=git('rev-parse','HEAD')
    def commit():
        git('add','-A');git('commit','-m','candidate');return git('rev-parse','HEAD')
    return tmp_path,write,before,commit


def run(repo,after):
    path,_,before,_=repo
    return w.audit(tree.Git(path),before,after)


def native(result):
    return next(row for row in result['workflow_changes'] if row['path']=='.github/workflows/tests.yml')


def test_actual_git_workflow_and_nested_action_dependency_inventory(repo):
    _,write,before,commit=repo
    write('scripts/nested.py','print("changed")\n');after=commit();r=run(repo,after)
    row=native(r)
    assert row['changed_local_references']==['scripts/nested.py']
    assert row['status']=='unchanged'
    assert 'explicit_local_workflow_dependency_changed' in r['coverage_sensitive_blockers']
    assert not r['test_coverage_equivalence_verified']


def test_exact_workflow_scheduling_change_does_not_claim_coverage(repo):
    _,write,before,commit=repo
    write('.github/workflows/tests.yml',BASE.replace('jobs:\n','concurrency:\n  group: example\njobs:\n',1))
    r=run(repo,commit())
    assert r['scheduling_or_cache_review_required'] and r['static_workflow_execution_fields_unchanged']
    assert not r['coverage_sensitive_blockers'] and not r['merge_authorized']


def test_deleted_required_workflow_and_duplicate_name(repo):
    path,write,before,commit=repo
    (path/'.github/workflows/scale-acceptance.yml').unlink()
    write('.github/workflows/duplicate.yml',BASE)
    r=run(repo,commit())
    assert 'tests' in r['duplicate_workflow_names']
    assert 'required_workflow_name_missing_or_ambiguous' in r['coverage_sensitive_blockers']
    assert not r['static_workflow_execution_fields_unchanged']


def test_local_action_changes_protected_configuration(repo):
    _,write,before,commit=repo
    write('.github/actions/local/action.yml','name: local\nruns:\n  using: composite\n  steps:\n    - shell: bash\n      run: echo replaced\n')
    r=run(repo,commit())
    assert 'other_github_configuration_changed' in r['coverage_sensitive_blockers']
    assert '.github/actions/local/action.yml' in native(r)['changed_local_references']


def test_read_only_even_if_worktree_differs(repo):
    path,write,before,commit=repo
    write('notes.txt','committed');after=commit()
    write('.github/workflows/tests.yml','malformed: [')
    r=run(repo,after)
    assert not r['coverage_sensitive_blockers']
    assert (path/'.github/workflows/tests.yml').read_text()=='malformed: ['


def test_invalid_yaml_in_commit_fails_closed(repo):
    _,write,before,commit=repo
    write('.github/workflows/tests.yml','on: pull_request\non: push\njobs: {}')
    with pytest.raises(ValueError):run(repo,commit())


def test_missing_native_repeat_detected_in_real_tree(repo):
    _,write,before,commit=repo
    write('.github/workflows/tests.yml',BASE.replace("      - if: matrix.os == 'ubuntu-latest'\n        run: python -m pytest -q\n",''))
    r=run(repo,commit())
    assert 'native_suite_contract_not_established' in r['coverage_sensitive_blockers']
    assert not r['native_contract_after']['linux_full_suite_repeat_present']
