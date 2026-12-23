"""Local transactional integration reservation registry (#1712).

A single trusted operator service can use one private SQLite registry to
coordinate selected batches. This is not a distributed lock across separate
registries, a remote merge queue, or permission to launch/skip/cancel CI.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

from scripts import ci_batch_audit as tree
from scripts import ci_batch_supersession as sup
from scripts import ci_queue_inventory as queue

FORMAT = 'owg.ci-integration-queue.v1'
EVENT = 'owg.ci-integration-queue-event.v1'
ACTIVE = ('selected','validation_reserved','validated_review_required')
RESERVED = ('validation_reserved','validated_review_required')
TERMINAL = ('failed','stale','retired')
MAX_HISTORY = 10000
MAX_BATCHES = 1000
MAX_ACTIVE = 20
MAX_SLOTS = 2
ZERO = '0'*64
require = tree.require

SCHEMA = '''
CREATE TABLE IF NOT EXISTS queue_settings (
    id INTEGER PRIMARY KEY CHECK(id=1),
    repository TEXT NOT NULL,
    main_sha TEXT NOT NULL,
    slot_limit INTEGER NOT NULL CHECK(slot_limit BETWEEN 1 AND 2),
    revision INTEGER NOT NULL CHECK(revision>=0),
    event_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS batches (
    selection_sha256 TEXT PRIMARY KEY,
    selection_json TEXT NOT NULL,
    audit_json TEXT NOT NULL,
    lane TEXT NOT NULL,
    candidate_pr INTEGER NOT NULL,
    candidate_head TEXT NOT NULL,
    main_sha TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('selected','validation_reserved','validated_review_required','failed','stale','retired')),
    revision INTEGER NOT NULL CHECK(revision>=1),
    last_evidence_sha256 TEXT NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS queue_events (
    revision INTEGER PRIMARY KEY CHECK(revision>=1),
    event_json TEXT NOT NULL,
    event_sha256 TEXT NOT NULL UNIQUE
);
'''


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)


def now():
    return queue.iso(datetime.now(timezone.utc))


def create_private(path):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)


def private_file(path):
    require(path.is_file() and not path.is_symlink(),'Expected existing regular private queue database')
    if os.name=='posix':require(path.stat().st_mode&0o077==0,'Queue database must be private (chmod 600)')


def selection_id(selection):
    return sup.pin(selection['selection_sha256'])


def validate_record(row):
    selection=queue.strict_json(row['selection_json']);audit=queue.strict_json(row['audit_json'])
    key=selection_id(selection);sup.validate_selection(selection,key)
    require(key==row['selection_sha256'] and selection['lane']==row['lane'] and
            selection['candidate_pr']==row['candidate_pr'] and selection['candidate_head']==row['candidate_head'] and
            selection['main_sha']==row['main_sha'],'Stored selection metadata changed')
    require(sup.audit_matches(audit,selection),'Stored tree audit is not exact or changed')
    sup.pin(row['last_evidence_sha256'])
    return selection,audit


class Registry:
    def __init__(self,path):
        self.path=Path(path).absolute()
        private_file(self.path)

    @classmethod
    def initialize(cls,path,repository,main,slots):
        path=Path(path).absolute();queue.repo_name(repository);tree.sha(main);queue.integer(slots,1,MAX_SLOTS)
        create_private(path)
        with sqlite3.connect(path,timeout=10) as db:
            db.executescript(SCHEMA)
            db.execute('INSERT INTO queue_settings VALUES(1,?,?,?,?,?)',(repository,main,slots,0,ZERO))
        return cls(path)

    @contextmanager
    def transaction(self,write=False):
        private_file(self.path)
        db=sqlite3.connect(self.path,timeout=10,isolation_level=None)
        db.row_factory=sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def settings(db):
        result=db.execute('SELECT * FROM queue_settings WHERE id=1').fetchone()
        require(result is not None,'Uninitialized queue')
        return dict(result)

    @staticmethod
    def all_batches(db):
        rows=[dict(r) for r in db.execute('SELECT * FROM batches ORDER BY selection_sha256 LIMIT ?', (MAX_BATCHES+1,))]
        require(len(rows)<=MAX_BATCHES,'Registry exceeds batch budget')
        return rows

    @staticmethod
    def events(db):
        rows=db.execute('SELECT * FROM queue_events ORDER BY revision LIMIT ?', (MAX_HISTORY+1,)).fetchall()
        require(len(rows)<=MAX_HISTORY,'Registry exceeds event budget')
        result=[];prev=ZERO
        for i,row in enumerate(rows,1):
            e=queue.strict_json(row['event_json']);sup.verify(e,row['event_sha256'],EVENT,'event_sha256')
            require(row['revision']==i and e['revision']==i and e['previous_event_sha256']==prev,'Broken event chain')
            prev=e['event_sha256'];result.append(e)
        return result,prev

    def checked(self,db):
        s=self.settings(db);events,tail=self.events(db);rows=self.all_batches(db)
        require(s['revision']==len(events) and s['event_sha256']==tail,'Registry revision or event tail changed')
        # Reconstruct the latest state of each selection from the append-only
        # event chain. This detects accidental row drift, not a malicious owner
        # capable of rewriting the entire private database.
        expected={};main=None
        for e in events:
            main=e['main_sha']
            for change in e['changes']:
                expected[change['selection_sha256']]=change
        require(main is None or s['main_sha']==main,'Registry main disagrees with event chain')
        require(set(expected)=={r['selection_sha256'] for r in rows},'Registry selection inventory changed')
        active=[]
        for row in rows:
            selection,_=validate_record(row);key=row['selection_sha256'];e=expected[key]
            require(all(row[k]==e[k] for k in ('state','revision','last_evidence_sha256','reason')),
                    'Stored batch state disagrees with event chain')
            require(selection['repository']==s['repository'],'Foreign repository in queue')
            if row['state'] in ACTIVE:active.append((row,selection))
        lanes=set();prs=set();heads=set()
        for row,selection in active:
            require(row['main_sha']==s['main_sha'],'Active batch based on stale main')
            members={selection['candidate_pr'],*(r['pr'] for r in selection['sources'])}
            commits={selection['candidate_head'],*(r['head'] for r in selection['sources'])}
            lane=row['lane'].casefold()
            require(lane not in lanes and not prs&members and not heads&commits,'Conflicting active queue selections')
            lanes.add(lane);prs.update(members);heads.update(commits)
        require(len(active)<=MAX_ACTIVE and sum(r['state'] in RESERVED for r,_ in active)<=s['slot_limit'],
                'Queue reservation bound exceeded')
        return s,rows,events

    @staticmethod
    def revision(s,expected):
        queue.integer(expected,0,MAX_HISTORY)
        require(s['revision']==expected,'Registry revision changed; inspect current queue')
        require(s['revision']<MAX_HISTORY,'Registry history limit reached; archive and review')

    @staticmethod
    def find(rows,key):
        sup.pin(key)
        row=next((r for r in rows if r['selection_sha256']==key),None)
        require(row is not None,'Unknown selected batch')
        return row

    @staticmethod
    def change(row,state,reason,evidence):
        require(state in (*ACTIVE,*TERMINAL),'Invalid queue state')
        sup.pin(evidence);queue.bounded_label(reason,240)
        return {'selection_sha256':row['selection_sha256'],'state':state,'revision':row['revision']+1,
                'last_evidence_sha256':evidence,'reason':reason}

    def append(self,db,s,action,changes,main=None):
        revision=s['revision']+1;current=main or s['main_sha'];tree.sha(current)
        event=sup.signed(EVENT,{'revision':revision,'previous_event_sha256':s['event_sha256'],
                    'main_sha':current,'action':action,'changes':changes,'recorded_at':now()},'event_sha256')
        db.execute('INSERT INTO queue_events VALUES(?,?,?)',(revision,canonical(event),event['event_sha256']))
        db.execute('UPDATE queue_settings SET main_sha=?,revision=?,event_sha256=? WHERE id=1',
                   (current,revision,event['event_sha256']))
        self.checked(db)
        return event

    @staticmethod
    def update(db,change):
        db.execute('UPDATE batches SET state=?,revision=?,last_evidence_sha256=?,reason=? WHERE selection_sha256=?',
                   (change['state'],change['revision'],change['last_evidence_sha256'],change['reason'],change['selection_sha256']))

    def register(self,selection,selection_pin,audit,expected):
        sup.validate_selection(selection,selection_pin)
        require(sup.audit_matches(audit,selection),'Exact tree/source preservation required; review extra changes separately')
        with self.transaction(True) as db:
            s,rows,_=self.checked(db);self.revision(s,expected)
            require(selection['repository']==s['repository'] and selection['main_sha']==s['main_sha'],'Selection uses stale main or another repository')
            require(len(rows)<MAX_BATCHES and not any(r['selection_sha256']==selection_pin for r in rows),'Selection already registered or registry full')
            active=[r for r in rows if r['state'] in ACTIVE]
            require(len(active)<MAX_ACTIVE,'Too many active selected batches')
            members={selection['candidate_pr'],*(r['pr'] for r in selection['sources'])}
            heads={selection['candidate_head'],*(r['head'] for r in selection['sources'])}
            for row in active:
                other,_=validate_record(row)
                require(row['lane'].casefold()!=selection['lane'].casefold(),'An active batch already owns this lane')
                require(not members&{other['candidate_pr'],*(r['pr'] for r in other['sources'])} and
                        not heads&{other['candidate_head'],*(r['head'] for r in other['sources'])},
                        'An active batch already reserves a source or candidate')
            change={'selection_sha256':selection_pin,'state':'selected','revision':1,
                    'last_evidence_sha256':selection['audit_sha256'],'reason':'exact_selection_registered'}
            db.execute('INSERT INTO batches VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                (selection_pin,canonical(selection),canonical(audit),selection['lane'],selection['candidate_pr'],
                 selection['candidate_head'],selection['main_sha'],'selected',1,change['last_evidence_sha256'],change['reason']))
            return self.append(db,s,'register',[change])

    def reserve(self,key,expected,snapshot,snapshot_pin):
        """Reserve capacity before a human marks a candidate ready."""
        with self.transaction(True) as db:
            s,rows,_=self.checked(db);self.revision(s,expected);row=self.find(rows,key)
            require(row['state']=='selected','Only a selected batch can reserve validation')
            require(sum(r['state'] in RESERVED for r in rows)<s['slot_limit'],'No validation slot available')
            selection,audit=validate_record(row)
            blockers=reservation_blockers(selection,key,snapshot,snapshot_pin)
            require(not blockers,'Reservation blocked: '+', '.join(blockers))
            change=self.change(row,'validation_reserved','validation_slot_reserved_locally',snapshot_pin)
            self.update(db,change);return self.append(db,s,'reserve',[change])

    def record_validation(self,key,expected,snapshot,snapshot_pin):
        with self.transaction(True) as db:
            s,rows,_=self.checked(db);self.revision(s,expected);row=self.find(rows,key)
            require(row['state']=='validation_reserved','No validation reservation')
            selection,audit=validate_record(row)
            report=sup.plan(selection,key,audit,snapshot,snapshot_pin)
            require(not report['blockers'],'Exact candidate acceptance diagnostic still blocked')
            change=self.change(row,'validated_review_required','exact_head_diagnostic_success_requires_human_review',report['plan_sha256'])
            self.update(db,change);return self.append(db,s,'validation',[change])

    def record_failure(self,key,expected,snapshot,snapshot_pin):
        with self.transaction(True) as db:
            s,rows,_=self.checked(db);self.revision(s,expected);row=self.find(rows,key)
            require(row['state']=='validation_reserved','No validation reservation')
            selection,audit=validate_record(row)
            blockers=reservation_blockers(selection,key,snapshot,snapshot_pin,allow_candidate_ready=True)
            require(not blockers,'Failure evidence scope changed')
            runs=sup.latest_runs(snapshot['runs'][str(selection['candidate_pr'])],selection['candidate_head'],
                                 selection['candidate_pr'],snapshot['repository_id'])
            failed=[r for r in runs.values() if r['status']=='completed' and r['conclusion'] in ('failure','timed_out')]
            require(failed,'No exact candidate workflow failure established')
            change=self.change(row,'failed','exact_candidate_workflow_failed',snapshot_pin)
            self.update(db,change);return self.append(db,s,'failure',[change])

    def refresh_main(self,main,expected,evidence):
        """A changed main makes all existing exact-tree reservations stale."""
        tree.sha(main);sup.pin(evidence)
        with self.transaction(True) as db:
            s,rows,_=self.checked(db);self.revision(s,expected)
            require(main!=s['main_sha'],'Main is unchanged')
            changes=[self.change(r,'stale','main_changed',evidence) for r in rows if r['state'] in ACTIVE]
            for c in changes:self.update(db,c)
            return self.append(db,s,'main_refresh',changes,main=main)

    def mark_stale(self,key,expected,snapshot,snapshot_pin):
        with self.transaction(True) as db:
            s,rows,_=self.checked(db);self.revision(s,expected);row=self.find(rows,key)
            require(row['state'] in ACTIVE,'Batch is no longer active')
            selection,_=validate_record(row)
            blockers=reservation_blockers(selection,key,snapshot,snapshot_pin,allow_candidate_ready=True)
            stale={'main_changed','selected_pr_identity_or_state_changed','pr_or_review_state_changed_during_scan'}
            require(stale&set(blockers),'No exact selection movement established')
            change=self.change(row,'stale','selected_head_or_main_changed',snapshot_pin)
            self.update(db,change);return self.append(db,s,'stale',[change])

    def retire(self,key,expected,evidence):
        """Release a local reservation explicitly; never close source PRs."""
        sup.pin(evidence)
        with self.transaction(True) as db:
            s,rows,_=self.checked(db);self.revision(s,expected);row=self.find(rows,key)
            require(row['state']!='retired','Batch already retired')
            change=self.change(row,'retired','operator_released_local_selection',evidence)
            self.update(db,change);return self.append(db,s,'retire',[change])

    def status(self):
        with self.transaction() as db:
            s,rows,events=self.checked(db)
            result=[]
            for row in rows:
                selection,_=validate_record(row)
                result.append({k:row[k] for k in ('selection_sha256','lane','candidate_pr','candidate_head','main_sha','state','revision','last_evidence_sha256','reason')}|
                              {'sources':[{k:r[k] for k in ('pr','head')} for r in selection['sources']]})
            reserved=sum(r['state'] in RESERVED for r in rows)
            body={'format':FORMAT,'repository':s['repository'],'main_sha':s['main_sha'],'revision':s['revision'],
                  'event_sha256':s['event_sha256'],'slot_limit':s['slot_limit'],'reserved_slots':reserved,
                  'available_slots':s['slot_limit']-reserved,'batches':result,'events':events,
                  'distributed_lock_verified':False,'remote_ci_dispatched':False,'remote_cancellation_performed':False,
                  'merge_authorized':False,'required_check_replacement_authorized':False}
            return {**body,'status_sha256':tree.digest(body)}


def reservation_blockers(selection,key,snapshot,snapshot_pin,allow_candidate_ready=False):
    sup.validate_selection(selection,key);sup.verify(snapshot,snapshot_pin,sup.SNAPSHOT,'snapshot_sha256')
    require(snapshot.get('selection_sha256')==key and snapshot.get('repository')==selection['repository'] and
            all(snapshot.get(k) is False for k in ('api_snapshot_atomic','writes_performed','cancellation_authorized')),
            'Snapshot belongs to another selection or has authority claims')
    blockers=[];rid=queue.integer(snapshot['repository_id'])
    if snapshot['main_sha_before']!=selection['main_sha'] or snapshot['main_sha_after']!=selection['main_sha']:
        blockers.append('main_changed')
    initial={r['number']:r for r in snapshot['pull_requests']};final={r['number']:r for r in snapshot['final_pull_requests']}
    members={selection['candidate_pr']:selection['candidate_head']}|{r['pr']:r['head'] for r in selection['sources']}
    require(len(initial)==len(snapshot['pull_requests']) and len(final)==len(snapshot['final_pull_requests']) and
            set(initial)==set(final)==set(members),'Snapshot selected PR population differs')
    if initial!=final:blockers.append('pr_or_review_state_changed_during_scan')
    if not sup.stable_branches(snapshot):blockers.append('open_branch_inventory_incomplete_or_changed')
    for number,head in members.items():
        pr=final[number];is_candidate=number==selection['candidate_pr']
        for b in sup.common_pr_blockers(pr,number,head,rid):
            blockers.append('selected_pr_identity_or_state_changed' if b=='pr_identity_or_state_changed' else '%s:%s'%(number,b))
        if is_candidate:
            if not allow_candidate_ready and pr.get('draft') is not True:blockers.append('candidate_already_ready_outside_reservation')
        elif pr.get('exact_merge_opt_in') is not False:blockers.append('source_independently_opted_in')
        if any(r['number']!=number and r['head']['repository_id']==rid and r['head']['ref']==pr['head']['ref']
               for r in snapshot['final_open_branches']['refs']):blockers.append('selected_branch_reused')
    return sorted(set(blockers))


def live_main(api):
    repo=api.get('');require(repo.get('full_name','').lower()==api.repository.lower(),'Repository identity changed')
    first=tree.sha(api.get('/branches/main')['commit']['sha'])
    second=tree.sha(api.get('/branches/main')['commit']['sha'])
    require(first==second,'Main changed during read')
    return first,tree.digest({'repository':api.repository,'main_sha':first,'observed_at':now()})


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True)
    sub=p.add_subparsers(dest='command',required=True)
    for mode in ('init','status','register','reserve','validation','failure','stale','refresh-main','retire'):
        a=sub.add_parser(mode);a.add_argument('--output',required=True)
        if mode not in ('init','status'):a.add_argument('--expected-revision',type=int,required=True)
        if mode=='init':a.add_argument('--repo',required=True);a.add_argument('--slots',type=int,default=2)
        elif mode=='register':
            for k in ('selection','selection-sha256','audit'):a.add_argument('--'+k,required=True)
        elif mode in ('reserve','validation','failure','stale'):
            a.add_argument('--selection-sha256',required=True);a.add_argument('--max-pages',type=int,default=5)
        elif mode=='retire':a.add_argument('--selection-sha256',required=True);a.add_argument('--operator-record-sha256',required=True)
    a=p.parse_args(argv)
    try:
        token=os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
        if a.command=='init':
            api=queue.Api(a.repo,token);head,_=live_main(api);registry=Registry.initialize(a.db,a.repo,head,a.slots);result=registry.status()
        else:
            registry=Registry(a.db)
            if a.command=='status':result=registry.status()
            elif a.command=='register':
                selection=queue.read_json(a.selection);audit=queue.read_json(a.audit)
                api=queue.Api(selection['repository'],token);head,_=live_main(api)
                require(head==selection['main_sha'],'Selected main changed')
                result=registry.register(selection,a.selection_sha256,audit,a.expected_revision)
            elif a.command=='retire':result=registry.retire(a.selection_sha256,a.expected_revision,a.operator_record_sha256)
            elif a.command=='refresh-main':
                status=registry.status();api=queue.Api(status['repository'],token);head,evidence=live_main(api)
                result=registry.refresh_main(head,a.expected_revision,evidence)
            else:
                # Copy the immutable selection from the checked registry and
                # read fresh GitHub state outside the SQLite write lock. CAS
                # rejects concurrent local changes when committing the result.
                with registry.transaction() as db:
                    settings,rows,_=registry.checked(db);registry.revision(settings,a.expected_revision)
                    selection,_=validate_record(registry.find(rows,a.selection_sha256))
                api=queue.Api(selection['repository'],token)
                snapshot=sup.scan(api,selection,a.selection_sha256,max_pages=a.max_pages)
                operation={'reserve':registry.reserve,'validation':registry.record_validation,
                           'failure':registry.record_failure,'stale':registry.mark_stale}[a.command]
                result=operation(a.selection_sha256,a.expected_revision,snapshot,snapshot['snapshot_sha256'])
        queue.write_json(a.output,result)
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        p.exit(2,'Queue operation refused: '+str(exc)+'\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
