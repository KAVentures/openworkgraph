"""Bounded read-only GitHub Actions queue and job timing inventory.

Uses GET requests only. No cancellation, checkout, CI dispatch or secrets in
output. Counts are API snapshots, not estimates of billable minutes.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from statistics import median
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts.ci_batch_audit import digest, require, sha

FORMAT = 'owg.ci-queue-inventory.v1'
REPO = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z')
ACTIVE = ('queued', 'in_progress', 'waiting', 'requested', 'pending')
STATUSES = (*ACTIVE, 'completed')
MAX_BYTES = 16 * 1024 * 1024
PAGE = 100
MAX_PAGES = 30
MAX_JOB_RUNS = 100
MAX_REQUESTS = 500


def repo_name(value):
    require(isinstance(value, str) and REPO.fullmatch(value) and '..' not in value.split('/'), 'Invalid repository')
    return value


def integer(value, minimum=1, maximum=2**53-1):
    require(type(value) is int and minimum <= value <= maximum, 'Invalid bounded integer')
    return value


def stamp(value):
    require(isinstance(value, str) and len(value) <= 35, 'Invalid timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(parsed.tzinfo is not None, 'Timestamp needs offset')
    return parsed.astimezone(timezone.utc)


def iso(value):
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def seconds(start, end):
    if start is None or end is None:
        return None
    delta = (stamp(end) - stamp(start)).total_seconds()
    return round(delta, 3) if delta >= 0 else None


def bounded_label(value, limit=500):
    require(isinstance(value, str) and 0 < len(value) <= limit and not any(ord(c) < 32 for c in value), 'Invalid metadata label')
    return value


def optional_label(value, limit=500):
    return None if value is None else bounded_label(value, limit)


def optional_stamp(value):
    return None if value is None else iso(stamp(value))


def exact_keys(value, keys):
    require(isinstance(value, dict) and set(value) == set(keys), 'Unexpected document fields')


def strict_json(raw):
    def pairs(items):
        value = {}
        for k, v in items:
            require(k not in value, 'Duplicate JSON key')
            value[k] = v
        return value
    def constant(_):
        raise ValueError('Nonfinite JSON')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Api:
    """Fixed host/repository, GET-only, bounded calls, no auth redirects."""
    def __init__(self, repository, token=None):
        self.repository = repo_name(repository)
        self.token = token
        self.opener = build_opener(NoRedirect())
        self.requests = 0

    def get(self, suffix, **query):
        require(isinstance(suffix, str) and (suffix == '' or suffix.startswith('/')) and
                not suffix.startswith('//') and '..' not in suffix and
                not any(c in suffix for c in ('?', '#', '\\', '%')), 'Invalid API route')
        self.requests += 1
        require(self.requests <= MAX_REQUESTS, 'API request budget exhausted')
        url = 'https://api.github.com/repos/' + self.repository + suffix
        if query:
            url += '?' + urlencode(query)
        require(urlsplit(url).netloc == 'api.github.com', 'Unexpected API host')
        headers = {'Accept':'application/vnd.github+json', 'X-GitHub-Api-Version':'2022-11-28',
                   'User-Agent':'openworkgraph-ci-audit'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        request = Request(url, headers=headers, method='GET')
        try:
            with self.opener.open(request, timeout=30) as response:
                raw = response.read(MAX_BYTES + 1)
        except HTTPError as exc:
            raise ValueError('GitHub API refused GET (HTTP %s)' % exc.code) from None
        except URLError:
            raise ValueError('GitHub API unavailable') from None
        require(len(raw) <= MAX_BYTES, 'API response exceeds budget')
        return strict_json(raw.decode('utf-8'))


def pages(api, suffix, key, *, max_pages, query=None):
    """Track total_count, duplicates and page truncation; never assume complete."""
    integer(max_pages, 1, MAX_PAGES)
    rows = []; seen = set(); totals = []; duplicates = 0; final_short = False
    for number in range(1, max_pages+1):
        value = api.get(suffix, **(query or {}), per_page=PAGE, page=number)
        require(isinstance(value, dict) and isinstance(value.get(key), list), 'Malformed API page')
        total = integer(value.get('total_count'), 0)
        totals.append(total)
        batch = value[key]
        require(len(batch) <= PAGE, 'Oversized API page')
        for row in batch:
            require(isinstance(row, dict), 'Malformed API row')
            ident = integer(row.get('id'))
            if ident in seen:
                duplicates += 1
            else:
                rows.append(row); seen.add(ident)
        final_short = len(batch) < PAGE
        if final_short or len(rows) >= total:
            break
    complete = len(set(totals)) == 1 and not duplicates and len(rows) == totals[0]
    return rows, {'reported_totals':totals, 'unique_rows':len(rows), 'duplicate_rows':duplicates,
                  'pages_read':len(totals), 'last_page_short':final_short,
                  'complete_as_reported':complete, 'atomic_snapshot_verified':False}


def pr_ref(value):
    require(isinstance(value, dict), 'Malformed pull request reference')
    head, base = value.get('head'), value.get('base')
    require(isinstance(head, dict) and isinstance(base, dict), 'Missing PR head/base')
    def side(x):
        repo = x.get('repo')
        return {'ref':bounded_label(x.get('ref')), 'sha':sha(x.get('sha')),
                'repository_id':integer(repo.get('id')) if isinstance(repo,dict) and repo.get('id') is not None else None}
    return {'number':integer(value.get('number')), 'head':side(head), 'base':side(base)}


def run_row(value, now):
    status = value.get('status')
    require(status in STATUSES, 'Unknown workflow status')
    conclusion = optional_label(value.get('conclusion'), 80)
    require(status == 'completed' or conclusion is None, 'Active workflow has conclusion')
    repo = value.get('head_repository')
    refs = value.get('pull_requests')
    require(isinstance(refs,list) and len(refs)<=100, 'Malformed workflow PR references')
    created = iso(stamp(value.get('created_at')))
    started = optional_stamp(value.get('run_started_at'))
    updated = optional_stamp(value.get('updated_at'))
    # GitHub sometimes repeats created_at in run_started_at for queued runs.
    # Only running/completed workflow attempts have meaningful start estimates.
    queue_age = seconds(created,now) if status in ('queued','waiting','requested','pending') else None
    wait = seconds(created,started) if status in ('in_progress','completed') else None
    return {'id':integer(value.get('id')), 'workflow_id':integer(value.get('workflow_id')),
            'name':bounded_label(value.get('name')), 'head_sha':sha(value.get('head_sha')),
            'head_branch':optional_label(value.get('head_branch')), 'event':bounded_label(value.get('event'),80),
            'head_repository_id':integer(repo.get('id')) if isinstance(repo,dict) and repo.get('id') is not None else None,
            'run_attempt':integer(value.get('run_attempt'),1,1000), 'status':status, 'conclusion':conclusion,
            'created_at':created, 'run_started_at':started,'updated_at':updated,
            'queue_age_seconds':queue_age,'reported_queue_wait_seconds':wait,
            'workflow_elapsed_seconds':seconds(started,updated) if status=='completed' else None,
            'pull_requests':[pr_ref(ref) for ref in refs]}


def job_row(value, run):
    require(integer(value.get('run_id')) == run['id'] and sha(value.get('head_sha')) == run['head_sha'],
            'Job does not belong to selected exact run')
    # Attempt is absent in older REST job payloads. The caller uses the
    # attempt-specific endpoint, rather than attributing all reruns to latest.
    attempt = value.get('run_attempt', run['run_attempt'])
    require(attempt == run['run_attempt'], 'Job belongs to another run attempt')
    status = value.get('status')
    require(status in STATUSES, 'Unknown job status')
    created = optional_stamp(value.get('created_at'))
    started = optional_stamp(value.get('started_at'))
    completed = optional_stamp(value.get('completed_at'))
    conclusion = optional_label(value.get('conclusion'),80)
    labels = value.get('labels', [])
    require(isinstance(labels,list) and len(labels)<=30, 'Invalid runner labels')
    steps = value.get('steps', [])
    require(isinstance(steps,list) and len(steps)<=1000, 'Invalid step inventory')
    step_rows = []
    seen = set()
    for step in steps:
        number = integer(step.get('number'),1,10000)
        require(number not in seen,'Duplicate step number'); seen.add(number)
        start = optional_stamp(step.get('started_at')); end=optional_stamp(step.get('completed_at'))
        step_rows.append({'number':number,'name':bounded_label(step.get('name')),
                          'status':bounded_label(step.get('status'),80),
                          'conclusion':optional_label(step.get('conclusion'),80),
                          'elapsed_seconds':seconds(start,end)})
    return {'id':integer(value.get('id')), 'run_id':run['id'],'run_attempt':attempt,
            'head_sha':run['head_sha'],'name':bounded_label(value.get('name')),
            'status':status,'conclusion':conclusion,'labels':[bounded_label(x) for x in labels],
            'created_at':created,'started_at':started,'completed_at':completed,
            'queue_wait_seconds':seconds(created,started),
            'elapsed_seconds':seconds(started,completed) if status=='completed' else None,
            'steps':step_rows}


def distribution(values):
    known=sorted(x for x in values if x is not None)
    return {'known':len(known),'unknown':len(values)-len(known),
            'sum_seconds':round(sum(known),3) if known else None,
            'median_seconds':median(known) if known else None,
            'max_seconds':known[-1] if known else None,
            'p90_seconds':known[(9*len(known)+9)//10-1] if known else None}


def summarize(runs, job_groups):
    by_workflow = defaultdict(list)
    for run in runs:
        by_workflow[(run['workflow_id'],run['name'])].append(run)
    workflows = []
    for (wid,name),rows in sorted(by_workflow.items()):
        workflows.append({'workflow_id':wid,'name':name,'attempts':len(rows),
                          'status_counts':dict(Counter(r['status'] for r in rows)),
                          'conclusion_counts':dict(Counter(r['conclusion'] or 'unknown' for r in rows)),
                          'queue_age':distribution([r['queue_age_seconds'] for r in rows if r['status']!='completed']),
                          'reported_wait':distribution([r['reported_queue_wait_seconds'] for r in rows]),
                          'workflow_elapsed':distribution([r['workflow_elapsed_seconds'] for r in rows])})
    by_job = defaultdict(list)
    for group in job_groups:
        for job in group['jobs']:
            by_job[(group['workflow_id'],job['name'],tuple(sorted(job['labels'])))].append(job)
    jobs = []
    for (wid,name,labels),rows in sorted(by_job.items()):
        jobs.append({'workflow_id':wid,'name':name,'runner_labels':list(labels),'attempts':len(rows),
                     'conclusion_counts':dict(Counter(j['conclusion'] or 'unknown' for j in rows)),
                     'queue_wait':distribution([j['queue_wait_seconds'] for j in rows]),
                     'elapsed':distribution([j['elapsed_seconds'] for j in rows]),
                     'successful_elapsed':distribution([j['elapsed_seconds'] for j in rows if j['conclusion']=='success'])})
    return {'observed_run_count':len(runs),'status_counts':dict(Counter(r['status'] for r in runs)),
            'workflow_metrics':workflows,'job_metrics':jobs,
            'observed_job_elapsed':distribution([j['elapsed_seconds'] for g in job_groups for j in g['jobs']]),
            'billed_runner_minutes_verified':False,'throughput_improvement_verified':False}


def collect(api, *, max_pages=5, completed_pages=2, job_runs=10, now=None):
    integer(job_runs,0,MAX_JOB_RUNS)
    now=iso(now or datetime.now(timezone.utc))
    repo=api.get(''); repo_id=integer(repo.get('id'))
    require(repo.get('full_name','').lower()==api.repository.lower(),'Repository identity changed')
    initial_main=sha(api.get('/branches/main')['commit']['sha'])
    inventories={}; records={}; transitions=[]
    for status in STATUSES:
        data, coverage=pages(api,'/actions/runs','workflow_runs',max_pages=completed_pages if status=='completed' else max_pages,
                             query={'status':status})
        inventories[status]=coverage
        for raw in data:
            run=run_row(raw,now)
            if run['status'] != status:
                transitions.append({'run_id':run['id'],'queried_status':status,'observed_status':run['status']})
            key=run['id'],run['run_attempt']
            if key in records:
                transitions.append({'run_id':run['id'],'queried_status':status,'observed_status':run['status']})
                continue
            records[key]=run
    runs=sorted(records.values(),key=lambda x:(x['created_at'],x['id'],x['run_attempt']),reverse=True)
    selected=[r for r in runs if r['status']=='completed'][:job_runs]
    groups=[]
    for run in selected:
        data,coverage=pages(api,'/actions/runs/%s/attempts/%s/jobs'%(run['id'],run['run_attempt']),
                            'jobs',max_pages=max_pages)
        groups.append({'run_id':run['id'],'run_attempt':run['run_attempt'],'workflow_id':run['workflow_id'],
                       'head_sha':run['head_sha'],'coverage':coverage,'jobs':[job_row(x,run) for x in data]})
    final_main=sha(api.get('/branches/main')['commit']['sha'])
    body={'format':FORMAT,'repository':api.repository,'repository_id':repo_id,'observed_at':now,
          'main_sha_before':initial_main,'main_sha_after':final_main,'main_unchanged_during_scan':initial_main==final_main,
          'coverage':inventories,'observed_status_transitions':transitions,'runs':runs,'job_groups':groups,
          'summary':summarize(runs,groups),'api_snapshot_atomic':False,'writes_performed':False,
          'cancellation_authorized':False,'merge_authorized':False}
    return {**body,'inventory_sha256':digest(body)}


def validate_inventory(value, expected):
    require(isinstance(value,dict) and value.get('format')==FORMAT and
            value.get('inventory_sha256')==expected and digest({k:v for k,v in value.items() if k!='inventory_sha256'})==expected and
            all(value.get(k) is False for k in ('api_snapshot_atomic','writes_performed','cancellation_authorized','merge_authorized')),
            'Inventory pin or metadata changed')
    return value


def read_json(path, limit=64*1024*1024):
    with Path(path).open('rb') as stream:
        raw=stream.read(limit+1)
    require(0<len(raw)<=limit,'Input exceeds budget')
    return strict_json(raw.decode('utf-8'))


def write_json(path,value):
    raw=json.dumps(value,ensure_ascii=True,allow_nan=False,indent=2).encode()+b'\n'
    require(len(raw)<=64*1024*1024,'Output exceeds budget')
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'wb') as stream:stream.write(raw)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--active-pages',type=int,default=5)
    parser.add_argument('--completed-pages',type=int,default=2)
    parser.add_argument('--job-runs',type=int,default=10)
    args=parser.parse_args(argv)
    try:
        api=Api(args.repo,os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN'))
        write_json(args.output,collect(api,max_pages=args.active_pages,completed_pages=args.completed_pages,job_runs=args.job_runs))
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError) as exc:
        parser.exit(2,'Queue inventory refused: '+str(exc)+'\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
