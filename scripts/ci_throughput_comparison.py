"""Read-only, pinned before/after CI cohort measurement for issue #1712.

Measures observed runner-job elapsed time, not billed minutes. The operator
freezes comparable work units and independent coverage review references before
collection. Failed/retried attempts remain in the denominator; partial or
changed observations cannot produce a comparable-cohort result.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import os
from statistics import median

from scripts import ci_queue_inventory as q
from scripts import ci_batch_supersession as sup
from scripts.ci_batch_audit import digest, require, sha

COHORT = 'owg.ci-throughput-cohort.v1'
OBSERVATION = 'owg.ci-throughput-observation.v1'
COMPARISON = 'owg.ci-throughput-comparison.v1'
MAX_PRS = 30
MAX_RUNS = 100
MAX_ATTEMPTS = 10
MAX_WORKFLOWS = 30


def freeze(spec):
    q.exact_keys(spec, ('repository', 'label', 'work_unit', 'coverage_review_sha256', 'members'))
    repo = q.repo_name(spec['repository'])
    label = q.bounded_label(spec['label'], 100)
    unit = q.bounded_label(spec['work_unit'], 100)
    review = sup.pin(spec['coverage_review_sha256'])
    require(isinstance(spec['members'], list) and 0 < len(spec['members']) <= MAX_PRS, 'Invalid cohort members')
    members = []
    seen = set()
    for raw in spec['members']:
        q.exact_keys(raw, ('pr', 'head', 'units', 'expected_workflows'))
        pr = q.integer(raw['pr'])
        require(pr not in seen, 'Duplicate PR')
        seen.add(pr)
        head = sha(raw['head'])
        units = q.integer(raw['units'], 1, 1000)
        workflows = raw['expected_workflows']
        require(isinstance(workflows, list) and 0 < len(workflows) <= MAX_WORKFLOWS, 'Invalid expected workflow list')
        mapped = {}
        names = set()
        for w in workflows:
            q.exact_keys(w, ('id', 'name'))
            wid = q.integer(w['id'])
            name = q.bounded_label(w['name'])
            require(wid not in mapped and name not in names, 'Duplicate expected workflow identity')
            mapped[wid] = name
            names.add(name)
        members.append({'pr': pr, 'head': head, 'units': units,
                        'expected_workflows': [{'id': wid, 'name': name} for wid, name in sorted(mapped.items())]})
    body = {'repository': repo, 'label': label, 'work_unit': unit,
            'coverage_review_sha256': review, 'members': sorted(members, key=lambda x: x['pr'])}
    return sup.signed(COHORT, body, 'cohort_sha256')


def validate_cohort(value, expected):
    sup.verify(value, expected, COHORT, 'cohort_sha256')
    require(freeze({k: v for k, v in value.items() if k not in ('format', 'cohort_sha256')}) == value,
            'Noncanonical frozen cohort')
    return value


def pr_row(raw, member, rid):
    ref = q.pr_ref(raw)
    require(sup.same_pr_ref(ref, member['pr'], member['head'], rid), 'PR head, repository or base changed')
    require(raw.get('state') in ('open', 'closed'), 'Unexpected PR state')
    created = q.iso(q.stamp(raw.get('created_at')))
    merged = q.optional_stamp(raw.get('merged_at'))
    merge_commit = raw.get('merge_commit_sha')
    require(merged is None or raw['state'] == 'closed', 'Merged PR still open')
    if merged:
        merge_commit = sha(merge_commit)
        require(q.seconds(created, merged) is not None, 'Invalid merge time')
    else:
        merge_commit = None
    return {'ref': ref, 'state': raw['state'], 'created_at': created,
            'merged_at': merged, 'merge_commit_sha': merge_commit}


def scan_attempt(api, run, attempt, member, rid, now, max_pages):
    path = '/actions/runs/%s/attempts/%s' % (run['id'], attempt)
    raw = q.run_row(api.get(path), now)
    require(raw['id'] == run['id'] and raw['run_attempt'] == attempt and
            raw['workflow_id'] == run['workflow_id'] and raw['name'] == run['name'] and
            sup.exact_run(raw, member['head'], member['pr'], rid), 'Attempt identity changed')
    data, coverage = q.pages(api, path + '/jobs', 'jobs', max_pages=max_pages)
    jobs = [q.job_row(row, raw) for row in data]
    # Queue duration on a rerun is not reliably derivable from run.created_at,
    # which may be the first submission. Use per-job timestamps instead.
    raw['reported_queue_wait_seconds'] = None if attempt > 1 else raw['reported_queue_wait_seconds']
    return {'run': raw, 'jobs': sorted(jobs, key=lambda j: j['id']), 'job_coverage': coverage}


def scan_member(api, member, rid, now, max_pages):
    route = '/pulls/%s' % member['pr']
    initial = pr_row(api.get(route), member, rid)
    data, coverage = q.pages(api, '/actions/runs', 'workflow_runs', max_pages=max_pages,
                             query={'head_sha': member['head'], 'event': 'pull_request'})
    require(len(data) <= MAX_RUNS, 'Run budget exceeded; narrow cohort')
    runs = [q.run_row(row, now) for row in data]
    attempts = []
    ambiguous = []
    excluded = []
    for row in sorted(runs, key=lambda r: r['id']):
        if not sup.exact_run(row, member['head'], member['pr'], rid):
            ambiguous.append(row['id'])
            continue
        if row['name'] in sup.PROTECTED:
            excluded.append({'id': row['id'], 'name': row['name']})
            continue
        require(row['run_attempt'] <= MAX_ATTEMPTS, 'Attempt budget exceeded')
        for number in range(1, row['run_attempt'] + 1):
            attempts.append(scan_attempt(api, row, number, member, rid, now, max_pages))
        latest = attempts[-1]['run']
        require((latest['status'], latest['conclusion'], latest['updated_at']) ==
                (row['status'], row['conclusion'], row['updated_at']), 'Latest attempt changed during scan')
    # Re-list run identities and re-read PR after scanning jobs. Even unchanged
    # observations are not an atomic API snapshot.
    again, final_coverage = q.pages(api, '/actions/runs', 'workflow_runs', max_pages=max_pages,
                                   query={'head_sha': member['head'], 'event': 'pull_request'})
    final_runs = [q.run_row(row, now) for row in again]
    stable = sorted(runs, key=lambda r: r['id']) == sorted(final_runs, key=lambda r: r['id'])
    final = pr_row(api.get(route), member, rid)
    return {'member': member, 'pr': initial, 'final_pr': final,
            'run_coverage': coverage, 'final_run_coverage': final_coverage,
            'runs_unchanged': stable, 'ambiguous_run_ids': ambiguous,
            'excluded_protected_runs': excluded, 'attempts': attempts}


def collect(api, cohort, cohort_pin, *, max_pages=5, now=None):
    validate_cohort(cohort, cohort_pin)
    require(api.repository.lower() == cohort['repository'].lower(), 'Wrong repository')
    q.integer(max_pages, 1, q.MAX_PAGES)
    now = q.iso(now or datetime.now(timezone.utc))
    repo = api.get('')
    rid = q.integer(repo.get('id'))
    require(repo.get('full_name', '').lower() == api.repository.lower(), 'Repository identity changed')
    records = [scan_member(api, member, rid, now, max_pages) for member in cohort['members']]
    body = {'cohort_sha256': cohort_pin, 'repository': cohort['repository'], 'repository_id': rid,
            'observed_at': now, 'records': records, 'api_snapshot_atomic': False,
            'billed_runner_minutes_verified': False, 'writes_performed': False}
    return sup.signed(OBSERVATION, body, 'observation_sha256')


def signature(jobs):
    # Job names, runner labels and ordered step names are diagnostics, not proof
    # that the tests executed the same commands. Review the workflow-tree audit.
    return sorted([{'name': j['name'], 'labels': sorted(j['labels']),
                    'steps': [s['name'] for s in sorted(j['steps'], key=lambda s: s['number'])]}
                   for j in jobs], key=lambda j: (j['name'], j['labels'], j['steps']))


def total(values):
    return round(sum(values), 3) if values and all(v is not None for v in values) else None


def member_metrics(record, rid, now):
    m = record['member']
    expected = {w['id']: w['name'] for w in m['expected_workflows']}
    problems = []
    if not record['run_coverage']['complete_as_reported'] or not record['final_run_coverage']['complete_as_reported']:
        problems.append('incomplete_run_pages')
    if not record['runs_unchanged'] or record['pr'] != record['final_pr']:
        problems.append('scan_changed')
    if record['ambiguous_run_ids']:
        problems.append('ambiguous_run_associations')
    if record['pr']['merged_at'] is None:
        problems.append('not_merged')
    elif q.seconds(record['pr']['merged_at'], now) is None:
        problems.append('merge_after_observation')
    runs = defaultdict(list)
    seen = set()
    jobs_seen = set()
    all_jobs = []
    for item in record['attempts']:
        r = item['run']
        key = (r['id'], r['run_attempt'])
        require(key not in seen and sup.exact_run(r, m['head'], m['pr'], rid), 'Duplicate or foreign attempt')
        seen.add(key)
        runs[r['workflow_id']].append(item)
        if r['status'] != 'completed':
            problems.append('unfinished_attempt')
        if not item['job_coverage']['complete_as_reported']:
            problems.append('incomplete_job_pages')
        if not item['jobs']:
            problems.append('empty_job_inventory')
        if expected.get(r['workflow_id']) != r['name']:
            problems.append('unexpected_workflow')
        for job in item['jobs']:
            require(job['id'] not in jobs_seen and job['run_id'] == r['id'] and
                    job['run_attempt'] == r['run_attempt'] and job['head_sha'] == m['head'], 'Duplicate or foreign job')
            jobs_seen.add(job['id'])
            all_jobs.append(job)
            if job['status'] != 'completed':
                problems.append('unfinished_job')
    for run_id in {key[0] for key in seen}:
        numbers = sorted(n for i, n in seen if i == run_id)
        if numbers != list(range(1, max(numbers) + 1)):
            problems.append('missing_historical_attempt')
    contracts = []
    for wid, name in sorted(expected.items()):
        observed = runs.get(wid, [])
        latest = max(observed, key=lambda i: (i['run']['id'], i['run']['run_attempt'])) if observed else None
        if latest is None or not sup.success(latest['run']):
            problems.append('missing_successful_expected_workflow:' + name)
            continue
        contracts.append({'id': wid, 'name': name, 'successful_job_signature': signature(latest['jobs'])})
    elapsed = total([j['elapsed_seconds'] for j in all_jobs])
    queued = total([j['queue_wait_seconds'] for j in all_jobs])
    if elapsed is None:
        problems.append('unknown_runner_job_duration')
    if queued is None:
        problems.append('unknown_job_queue_duration')
    pr = record['pr']
    end = pr['merged_at']
    end_to_end = q.seconds(pr['created_at'], end)
    if end is not None:
        for item in record['attempts']:
            if q.seconds(item['run']['updated_at'], end) is None:
                problems.append('attempt_after_merge_or_unknown_end')
    return {'pr': m['pr'], 'head': m['head'], 'units': m['units'], 'problems': sorted(set(problems)),
            'attempts': len(seen), 'job_count': len(all_jobs),
            'attempt_conclusions': dict(Counter(i['run']['conclusion'] or 'unknown' for i in record['attempts'])),
            'runner_job_seconds': elapsed, 'job_queue_seconds': queued, 'time_to_merge_seconds': end_to_end,
            'contracts': contracts}


def observe_metrics(cohort, cohort_pin, observation, observation_pin):
    validate_cohort(cohort, cohort_pin)
    sup.verify(observation, observation_pin, OBSERVATION, 'observation_sha256')
    require(observation['cohort_sha256'] == cohort_pin and observation['repository'] == cohort['repository'] and
            all(observation[k] is False for k in ('api_snapshot_atomic', 'writes_performed', 'billed_runner_minutes_verified')),
            'Observation scope changed')
    rid = q.integer(observation['repository_id'])
    now = q.iso(q.stamp(observation['observed_at']))
    require([r['member'] for r in observation['records']] == cohort['members'], 'Cohort membership changed')
    rows = [member_metrics(r, rid, now) for r in observation['records']]
    units = sum(r['units'] for r in rows)
    work = total([r['runner_job_seconds'] for r in rows])
    waiting = total([r['job_queue_seconds'] for r in rows])
    lead = [r['time_to_merge_seconds'] for r in rows]
    # Compare every member's successful workflow/job signature, not a union that
    # could conceal a missing job on one member. Heterogeneous cohorts are visible.
    contracts = sorted(set(digest(r['contracts']) for r in rows))
    return {'members': rows, 'units': units, 'pr_count': len(rows), 'attempts': sum(r['attempts'] for r in rows),
            'runner_job_seconds': work, 'job_queue_seconds': waiting,
            'runner_job_seconds_per_unit': round(work / units, 3) if work is not None else None,
            'job_queue_seconds_per_unit': round(waiting / units, 3) if waiting is not None else None,
            'median_pr_time_to_merge_seconds': median(lead) if all(v is not None for v in lead) else None,
            'contract_digests': contracts, 'complete_observed_cohort': all(not r['problems'] for r in rows)}


def delta(before, after):
    if before is None or after is None:
        return None
    return {'before': before, 'after': after, 'difference': round(after - before, 3),
            'percent_change': round((after - before) / before * 100, 2) if before else None}


def compare(before, before_pin, before_obs, before_obs_pin, after, after_pin, after_obs, after_obs_pin):
    a = observe_metrics(before, before_pin, before_obs, before_obs_pin)
    b = observe_metrics(after, after_pin, after_obs, after_obs_pin)
    require(before['repository'] == after['repository'] and before_obs['repository_id'] == after_obs['repository_id'],
            'Repository scope differs')
    require(not ({r['pr'] for r in before['members']} & {r['pr'] for r in after['members']}), 'Cohorts overlap')
    require(q.seconds(before_obs['observed_at'], after_obs['observed_at']) is not None, 'Observation order reversed')
    blockers = []
    if not a['complete_observed_cohort'] or not b['complete_observed_cohort']:
        blockers.append('incomplete_or_changed_observation')
    if before['work_unit'] != after['work_unit']:
        blockers.append('different_declared_work_unit')
    if len(a['contract_digests']) != 1 or a['contract_digests'] != b['contract_digests']:
        blockers.append('successful_workflow_job_signatures_differ_or_heterogeneous')
    metrics = {k: delta(a[k], b[k]) for k in ('runner_job_seconds_per_unit', 'job_queue_seconds_per_unit',
                                              'median_pr_time_to_merge_seconds')}
    return sup.signed(COMPARISON, {'before_cohort_sha256': before_pin, 'after_cohort_sha256': after_pin,
                                  'before_observation_sha256': before_obs_pin, 'after_observation_sha256': after_obs_pin,
                                  'before': a, 'after': b, 'comparison_blockers': blockers,
                                  'comparable_observed_metrics': not blockers,
                                  'observed_deltas': metrics if not blockers else None,
                                  'coverage_equivalence_independently_verified': False,
                                  'causal_improvement_verified': False, 'billed_runner_minutes_verified': False,
                                  'writes_performed': False}, 'comparison_sha256')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='command', required=True)
    freeze_cmd = cmds.add_parser('freeze')
    freeze_cmd.add_argument('--spec', required=True)
    scan = cmds.add_parser('scan')
    scan.add_argument('--cohort', required=True)
    scan.add_argument('--cohort-sha256', required=True)
    scan.add_argument('--max-pages', type=int, default=5)
    review = cmds.add_parser('compare')
    for side in ('before', 'after'):
        for suffix in ('cohort', 'cohort-sha256', 'observation', 'observation-sha256'):
            review.add_argument('--' + side + '-' + suffix, required=True)
    for cmd in (freeze_cmd, scan, review):
        cmd.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            out = freeze(q.read_json(args.spec))
        elif args.command == 'scan':
            cohort = q.read_json(args.cohort)
            api = q.Api(cohort['repository'], os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN'))
            out = collect(api, cohort, args.cohort_sha256, max_pages=args.max_pages)
        else:
            values = []
            for side in ('before', 'after'):
                values.extend((q.read_json(getattr(args, side + '_cohort')), getattr(args, side + '_cohort_sha256'),
                               q.read_json(getattr(args, side + '_observation')), getattr(args, side + '_observation_sha256')))
            out = compare(*values)
        q.write_json(args.output, out)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, RecursionError) as exc:
        parser.exit(2, 'Throughput review refused: ' + str(exc) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
