"""Opt-in pytest inventory and timing recorder for isolated trusted CI pilots.

Load explicitly with -p scripts.ci_test_inventory_plugin. This plugin never
selects, deselects or retries tests, and is inactive without a report path.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import subprocess
import time

from scripts.ci_batch_audit import digest, require, sha
from scripts.ci_queue_inventory import write_json

FORMAT = 'owg.ci-test-execution-inventory.v1'
DATABASES = ('data/workflow_observer.db', 'data/gateway/openworkgraph_gateway.db')
PHASES = ('setup', 'call', 'teardown')
MAX_TESTS = 100_000
MAX_ID = 4096


def pytest_addoption(parser):
    group = parser.getgroup('owg-ci-inventory')
    group.addoption('--owg-ci-record', metavar='PATH', default=None)
    group.addoption('--owg-ci-commit', metavar='SHA', default=None)
    group.addoption('--owg-ci-scope', metavar='OPAQUE_ID', default=None)


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), '--no-replace-objects', *args],
                                   stderr=subprocess.DEVNULL, timeout=30)


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')


def state(root):
    return {'head':git(root,'rev-parse','HEAD').decode().strip(),
            'tracked_clean':not git(root,'status','--porcelain','--untracked-files=no'),
            'repository_databases_absent':all(not (root/p).exists() and not (root/p).is_symlink() for p in DATABASES)}


def valid_nodeid(nodeid):
    return isinstance(nodeid,str) and 0<len(nodeid)<=MAX_ID and '\x00' not in nodeid


class Recorder:
    def __init__(self, config, path, commit, scope):
        self.config=config
        self.path=Path(path).absolute()
        self.root=Path(config.rootpath).resolve()
        self.commit=sha(commit)
        require(isinstance(scope,str) and 0<len(scope)<=120 and scope.isascii() and all(c.isalnum() or c in '-_.' for c in scope),
                'Use an opaque runner/checkout scope')
        require(not self.path.resolve().is_relative_to(self.root), 'Keep reports outside checkout')
        require(not self.path.exists() and not self.path.is_symlink(), 'Report must not already exist')
        require(not config.getoption('numprocesses', default=0), 'Use serial pytest within each isolated shard')
        self.scope=scope
        self.before=state(self.root)
        require(self.before['head']==commit and self.before['tracked_clean'] and self.before['repository_databases_absent'],
                'Expected exact clean checkout without repository databases')
        self.nodeids=[];self.phases={};self.collection_errors=0;self.deselected=0;self.duplicates=0
        self.unexpected_reports=0;self.invalid_metadata=0;self.collected=False
        self.started_at=utc_now();self.start=time.monotonic()

    def pytest_collection_finish(self, session):
        self.nodeids=[item.nodeid for item in session.items]
        self.collected=True
        if len(self.nodeids)>MAX_TESTS or any(not valid_nodeid(n) for n in self.nodeids):
            self.invalid_metadata+=1
            self.nodeids=[]
        self.duplicates+=len(self.nodeids)-len(set(self.nodeids))
        self.nodeid_set=set(self.nodeids)

    def pytest_collectreport(self, report):
        if report.failed:self.collection_errors+=1

    def pytest_deselected(self, items):
        self.deselected+=len(items)

    def pytest_runtest_logreport(self, report):
        nodeid=report.nodeid
        if not self.collected or nodeid not in self.nodeid_set or report.when not in PHASES:
            self.unexpected_reports+=1;return
        phases=self.phases.setdefault(nodeid,{})
        if report.when in phases:
            self.duplicates+=1;return
        if report.outcome not in ('passed','failed','skipped') or not 0<=report.duration<=10**7:
            self.invalid_metadata+=1;return
        phases[report.when]={'outcome':report.outcome,'duration_ms':round(report.duration*1000),
                             'expected_failure':hasattr(report,'wasxfail')}

    def pytest_sessionfinish(self, session, exitstatus):
        elapsed=round((time.monotonic()-self.start)*1000)
        rows=[{'nodeid':n,'phases':self.phases.get(n,{})} for n in self.nodeids]
        after=state(self.root)
        body={'format':FORMAT,'commit_sha':self.commit,'checkout_scope':self.scope,
              'checkout_path_sha256':hashlib.sha256(os.fsencode(self.root)).hexdigest(),
              'mode':'collection' if self.config.option.collectonly else 'execution',
              'started_at':self.started_at,'finished_at':utc_now(),'wall_ms':elapsed,
              'before':self.before,'after':after,'collection_completed':self.collected,
              'exit_status':int(exitstatus),'collection_errors':self.collection_errors,
              'deselected_count':self.deselected,'duplicate_reports_or_nodeids':self.duplicates,
              'unexpected_reports':self.unexpected_reports,'invalid_metadata':self.invalid_metadata,
              'tests':rows,'runner_isolation_verified':False,'full_suite_acceptance_verified':False}
        write_json(self.path,{**body,'inventory_sha256':digest(body)})


def pytest_configure(config):
    path=config.getoption('--owg-ci-record')
    if path:
        import pytest
        try:
            recorder=Recorder(config,path,config.getoption('--owg-ci-commit'),config.getoption('--owg-ci-scope'))
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            raise pytest.UsageError('CI inventory refused: '+str(exc)) from None
        config.pluginmanager.register(recorder,'owg-ci-recorder')
