"""Compare pinned queue-pressure samples without claiming a causal reduction.

Queue length is sampled, not reconstructed from a partial list of runs. A
reported total may be usable even when individual rows are capped, provided
all returned page totals agree and no status transition was observed. Missing
samples and changed measurement protocols remain visible and block deltas.
"""
from __future__ import annotations

import argparse
from datetime import timedelta
from statistics import median

from scripts import ci_queue_inventory as q
from scripts import ci_batch_supersession as sup
from scripts.ci_batch_audit import require

PLAN = 'owg.ci-queue-pressure-plan.v1'
REVIEW = 'owg.ci-queue-pressure-review.v1'
MAX_SAMPLES = 168
MAX_INTERVAL_SECONDS = 7 * 86400


def freeze(spec):
    q.exact_keys(spec, ('repository', 'repository_id', 'before_start', 'after_start',
                        'interval_seconds', 'sample_count', 'tolerance_seconds', 'protocol_sha256'))
    repository = q.repo_name(spec['repository'])
    rid = q.integer(spec['repository_id'])
    before = q.stamp(spec['before_start'])
    after = q.stamp(spec['after_start'])
    interval = q.integer(spec['interval_seconds'], 60, MAX_INTERVAL_SECONDS)
    count = q.integer(spec['sample_count'], 2, MAX_SAMPLES)
    tolerance = q.integer(spec['tolerance_seconds'], 0, min(interval // 4, 3600))
    require(after - before > timedelta(seconds=(count - 1) * interval + tolerance * 2), 'Sampling windows overlap')
    require((after - before).total_seconds() % (7 * 86400) == 0,
            'Match UTC weekday and time-of-day in both windows')
    body = {'repository': repository, 'repository_id': rid,
            'before_start': q.iso(before), 'after_start': q.iso(after),
            'interval_seconds': interval, 'sample_count': count,
            'tolerance_seconds': tolerance, 'protocol_sha256': sup.pin(spec['protocol_sha256'])}
    body['slots'] = [{'slot': i + 1, 'before': q.iso(before + timedelta(seconds=i * interval)),
                      'after': q.iso(after + timedelta(seconds=i * interval))} for i in range(count)]
    return sup.signed(PLAN, body, 'plan_sha256')


def validate_plan(plan, expected):
    sup.verify(plan, expected, PLAN, 'plan_sha256')
    require(freeze({k: v for k, v in plan.items() if k not in ('format', 'slots', 'plan_sha256')}) == plan,
            'Sampling plan changed')


def coverage_count(coverage):
    """Use reported counts, never infer total from page length."""
    totals = coverage['reported_totals']
    require(isinstance(totals, list) and 0 < len(totals) <= q.MAX_PAGES, 'Invalid reported totals')
    for value in totals:
        q.integer(value, 0)
    count = q.integer(coverage['unique_rows'], 0)
    duplicates = q.integer(coverage['duplicate_rows'], 0)
    pages = q.integer(coverage['pages_read'], 1, q.MAX_PAGES)
    require(pages == len(totals) and coverage['atomic_snapshot_verified'] is False,
            'Invalid pagination evidence')
    if len(set(totals)) != 1 or duplicates or count > totals[0]:
        return None
    if coverage['complete_as_reported'] is True and count != totals[0]:
        return None
    if type(coverage['complete_as_reported']) is not bool:
        return None
    return totals[0]


def sample(plan, side, slot, inventory, pin):
    q.validate_inventory(inventory, pin)
    require(inventory['repository'] == plan['repository'] and inventory['repository_id'] == plan['repository_id'],
            'Queue sample repository differs')
    expected = q.stamp(plan['slots'][slot - 1][side])
    observed = q.stamp(inventory['observed_at'])
    offset = round((observed - expected).total_seconds(), 3)
    blockers = []
    if abs(offset) > plan['tolerance_seconds']:
        blockers.append('sample_outside_frozen_window')
    if inventory['main_unchanged_during_scan'] is not True or inventory['main_sha_before'] != inventory['main_sha_after']:
        blockers.append('main_changed_during_scan')
    if inventory['observed_status_transitions']:
        blockers.append('status_transitions_during_scan')
    coverage = inventory['coverage']
    q.exact_keys(coverage, q.STATUSES)
    counts = {}
    for state in q.ACTIVE:
        count = coverage_count(coverage[state])
        counts[state] = count
        if count is None:
            blockers.append('unstable_reported_total:' + state)
    run_ids = set()
    seen_states = {}
    for run in inventory['runs']:
        key = (q.integer(run['id']), q.integer(run['run_attempt'], 1, 1000))
        require(key not in run_ids and run['status'] in q.STATUSES, 'Duplicate or invalid observed run')
        run_ids.add(key)
        seen_states[run['status']] = seen_states.get(run['status'], 0) + 1
    for state in q.ACTIVE:
        if counts[state] is not None and seen_states.get(state, 0) != coverage[state]['unique_rows']:
            blockers.append('observed_rows_disagree_with_coverage:' + state)
    # Report active states separately. Their sum is not an atomic total.
    return {'side': side, 'slot': slot, 'scheduled_at': q.iso(expected), 'observed_at': q.iso(observed),
            'offset_seconds': offset, 'inventory_sha256': pin, 'main_sha': inventory['main_sha_after'],
            'reported_counts': counts, 'blockers': blockers,
            'queued_run_count': counts['queued'], 'running_run_count': counts['in_progress'],
            'enumeration_complete': all(coverage[state]['complete_as_reported'] is True for state in q.ACTIVE)}


def metric(rows, key):
    values = [r[key] for r in rows]
    known = [v for v in values if v is not None]
    if not known:
        return {'observed_samples': 0, 'missing_samples': len(values), 'median': None, 'peak': None, 'mean': None}
    return {'observed_samples': len(known), 'missing_samples': len(values) - len(known),
            'median': median(known), 'peak': max(known), 'mean': round(sum(known) / len(known), 3)}


def paired(rows, field):
    values = [p['after'][field] - p['before'][field] for p in rows]
    before = [p['before'][field] for p in rows]
    after = [p['after'][field] for p in rows]
    return {'pairs': len(values), 'mean_paired_difference': round(sum(values) / len(values), 3),
            'median_paired_difference': median(values), 'lower_after_pairs': sum(v < 0 for v in values),
            'higher_after_pairs': sum(v > 0 for v in values), 'equal_pairs': sum(v == 0 for v in values),
            'before_mean': round(sum(before) / len(before), 3), 'after_mean': round(sum(after) / len(after), 3)}


def compare(plan, expected, inputs):
    validate_plan(plan, expected)
    require(isinstance(inputs, list) and len(inputs) <= plan['sample_count'] * 2, 'Too many queue samples')
    seen = {}
    pins = set()
    for raw in inputs:
        q.exact_keys(raw, ('side', 'slot', 'inventory', 'inventory_sha256'))
        side = raw['side']
        require(side in ('before', 'after'), 'Invalid sample side')
        slot = q.integer(raw['slot'], 1, plan['sample_count'])
        pin = sup.pin(raw['inventory_sha256'])
        require((side, slot) not in seen and pin not in pins, 'Reused slot or queue inventory')
        seen[(side, slot)] = sample(plan, side, slot, raw['inventory'], pin)
        pins.add(pin)
    rows = []
    missing = []
    blocked = []
    for i in range(1, plan['sample_count'] + 1):
        pair = {'slot': i}
        for side in ('before', 'after'):
            row = seen.get((side, i))
            pair[side] = row
            if row is None:
                missing.append({'side': side, 'slot': i})
            elif row['blockers']:
                blocked.append({'side': side, 'slot': i, 'reasons': row['blockers']})
        rows.append(pair)
    summaries = {}
    for side in ('before', 'after'):
        accepted = [r[side] for r in rows if r[side] is not None and not r[side]['blockers']]
        summaries[side] = {field: metric(accepted, field) for field in ('queued_run_count', 'running_run_count')}
        summaries[side]['valid_sample_count'] = len(accepted)
        summaries[side]['expected_sample_count'] = plan['sample_count']
    comparable = not missing and not blocked
    deltas = {key: paired(rows, key) for key in ('queued_run_count', 'running_run_count')} if comparable else None
    body = {'plan_sha256': expected, 'samples': rows, 'missing_samples': missing, 'blocked_samples': blocked,
            'summaries': summaries, 'comparable_declared_sampling_windows': comparable,
            'observed_paired_deltas': deltas, 'protocol_independently_verified': False,
            'api_snapshot_atomic': False, 'causal_improvement_verified': False,
            'billing_verified': False, 'writes_performed': False}
    return sup.signed(REVIEW, body, 'review_sha256')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('freeze')
    a.add_argument('--spec', required=True)
    a.add_argument('--output', required=True)
    b = sub.add_parser('compare')
    b.add_argument('--plan', required=True)
    b.add_argument('--plan-sha256', required=True)
    b.add_argument('--samples', required=True)
    b.add_argument('--output', required=True)
    args = p.parse_args(argv)
    try:
        if args.command == 'freeze':
            result = freeze(q.read_json(args.spec))
        else:
            result = compare(q.read_json(args.plan), args.plan_sha256, q.read_json(args.samples))
        q.write_json(args.output, result)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, RecursionError) as exc:
        p.exit(2, 'Queue-pressure review refused: ' + str(exc) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
