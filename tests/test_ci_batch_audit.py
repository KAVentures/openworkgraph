import subprocess

import pytest
from scripts import ci_batch_audit as audit


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(tmp_path), *args], stderr=subprocess.DEVNULL).decode().strip()
    git('init', '-b', 'main'); git('config', 'user.email', 'test@example.invalid'); git('config', 'user.name', 'Test')
    (tmp_path/'shared.txt').write_text('one\ntwo\nthree\nfour\nfive\n')
    (tmp_path/'remove.txt').write_text('obsolete\n')
    git('add','.'); git('commit','-m','base'); main=git('rev-parse','HEAD')
    git('checkout','-b','source-a'); (tmp_path/'shared.txt').write_text('ONE\ntwo\nthree\nfour\nfive\n')
    (tmp_path/'a.txt').write_text('A\n'); git('add','.'); git('commit','-m','A'); a=git('rev-parse','HEAD')
    git('checkout','-b','source-b',main); (tmp_path/'shared.txt').write_text('one\ntwo\nthree\nfour\nFIVE\n')
    (tmp_path/'remove.txt').unlink(); git('add','-A'); git('commit','-m','B'); b=git('rev-parse','HEAD')
    git('checkout','-b','candidate',main); git('merge','--no-edit',a); git('merge','--no-edit',b)
    return tmp_path,git,main,a,b,git('rev-parse','HEAD')


def run(repo, candidate=None):
    path,_,main,a,b,head=repo
    return audit.audit(audit.Git(path),main,candidate or head,[{'pr':2,'head':a},{'pr':3,'head':b}])


def test_exact_tree_union_and_deleted_file(repo):
    result=run(repo)
    assert result['source_delta_preservation_established']
    rows={r['path']:r for r in result['paths']}
    assert rows['shared.txt']['status']=='exact_nonoverlapping_union'
    assert rows['a.txt']['status']=='exact_source_entry'
    assert rows['remove.txt']['candidate'] is None
    assert not result['cancellation_authorized'] and not result['merge_authorized']


def test_lost_source_edit_is_not_preserved(repo):
    path,git,*_=repo
    (path/'shared.txt').write_text('ONE\ntwo\nthree\nfour\nfive\n')
    git('commit','-am','lost B')
    r=run(repo,git('rev-parse','HEAD'))
    assert not r['source_delta_preservation_established'] and r['manual_review_paths']==['shared.txt']


def test_extra_candidate_change_is_visible(repo):
    path,git,*_=repo
    (path/'extra.txt').write_text('new\n');git('add','.');git('commit','-m','extra')
    r=run(repo,git('rev-parse','HEAD'))
    assert r['source_delta_preservation_established'] and r['candidate_extra_paths']==['extra.txt']
    assert r['candidate_extra_changes_require_review']


def test_missing_source_ancestry_blocks(repo):
    path,git,main,a,b,_=repo
    git('checkout','-b','manual',main)
    (path/'shared.txt').write_text('ONE\ntwo\nthree\nfour\nFIVE\n');(path/'a.txt').write_text('A\n');(path/'remove.txt').unlink()
    git('add','-A');git('commit','-m','manual copy')
    r=run(repo,git('rev-parse','HEAD'))
    assert not r['manual_review_paths'] and not r['source_delta_preservation_established']


@pytest.mark.parametrize('bad',[None,'main','--help','f'*39])
def test_sha_validation(bad):
    with pytest.raises(ValueError):audit.sha(bad)


def test_overlap_and_boundary_rejected():
    base=[b'a\n',b'b\n',b'c\n']
    with pytest.raises(ValueError):audit.merged_lines(base,[[b'A\n',b'b\n',b'c\n'],[b'B\n',b'b\n',b'c\n']])
    with pytest.raises(ValueError):audit.merged_lines(base,[[b'A\n',b'b\n',b'c\n'],[b'x\n',*base]])


def test_identical_edit_deduplicated():
    base=[b'a\n',b'b\n'];new=[b'A\n',b'b\n']
    assert audit.merged_lines(base,[new,new])==(new,1)
