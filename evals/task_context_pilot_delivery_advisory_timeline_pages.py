"""Bounded private context pages for an independently pinned portfolio timeline.

The source is an exact retained snapshot, not fresh source recomputation.
Only enumerated categories and counts are emitted. Unknown revision history
remains distinct from a verified zero and omitted populations are explicit.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_human_review as human
from . import task_context_pilot_delivery_advisory_pages as pages
from . import task_context_pilot_delivery_advisory_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_portfolio_timeline as timeline
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_delivery_review_worklist as worklist
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-timeline-page-query.v1'
PLAN = 'openworkgraph.delivery-advisory-timeline-page-plan.v1'
PAGE = 'openworkgraph.delivery-advisory-timeline-page.v1'
PLAN_PIN = 'advisory_timeline_page_plan_sha256'
PAGE_PIN = 'advisory_timeline_page_sha256'
MAX_PAGE_ITEMS = 50
MAX_PAGE_BYTES = 64 * 1024
MAX_PLAN_BYTES = 2 * 1024 * 1024
FLAGS = ('retained_original_failure_present', 'retained_adverse_feedback_present',
         'ever_reviewed_in_declared_snapshots', 'review_no_longer_current_in_snapshots')
NULLABLE_FLAGS = ('prior_review_no_longer_current_in_chain', 'retained_declared_disposition_change')
NULLABLE_COUNTS = ('retained_withdrawal_count', 'retained_date_reversal_count')
HISTORY = ('unknown', 'verified_declared')
FILTER_VALUES = {
    'state': portfolio.ACTION_STATES, 'initial_state': portfolio.ACTION_STATES,
    'chain_state': portfolio.CHAIN_STATES, 'source': worklist.SOURCES,
    'action_type': queue.ACTIONS, 'continuity_state': continuity.STATES,
    'concern': human.CONCERNS, 'require_flags': FLAGS,
    'history': HISTORY, 'require_chain_flags': NULLABLE_FLAGS,
}
require = ab.require


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _read_bundle(path, pin):
    target = ws.private_dir(path)
    ws.exact_names(target, timeline.FILES)
    raw, receipt = pages._canonical_file(target / timeline.FILES[-1], ws.MAX_JSON)
    gate.exact(receipt, ('format', 'packet_plan_sha256', 'timeline_index_bytes_sha256',
                         'initial_index_bytes_sha256', 'current_index_bytes_sha256',
                         timeline.REPORT_PIN, 'files', 'execution_authorized', timeline.PIN),
               'retained timeline receipt')
    pages._pinned(receipt, timeline.PIN, pin)
    require(receipt['format'] == timeline.BUNDLE and receipt['execution_authorized'] is False
            and all(ab.pin(receipt[k]) for k in ('packet_plan_sha256', 'timeline_index_bytes_sha256',
                   'initial_index_bytes_sha256', 'current_index_bytes_sha256', timeline.REPORT_PIN)),
            'Expected an unresolved retained timeline receipt')
    gate.exact(receipt['files'], timeline.FILES[:2], 'retained timeline file inventory')
    report_raw, report = pages._canonical_file(target / timeline.FILES[0], ws.MAX_JSON)
    html = batch._private_bytes(target / timeline.FILES[1], ws.MAX_JSON)
    require(receipt['files'] == {timeline.FILES[0]: collector.sha(report_raw),
                                 timeline.FILES[1]: collector.sha(html)},
            'Retained timeline files changed')
    pages._pinned(report, timeline.REPORT_PIN, receipt[timeline.REPORT_PIN])
    require(report['format'] == timeline.FORMAT
            and all(report[k] == receipt[k] for k in ('packet_plan_sha256', 'timeline_index_bytes_sha256',
                    'initial_index_bytes_sha256', 'current_index_bytes_sha256'))
            and report['execution_authorized'] is False and report['resolved_original_action_count'] == 0
            and report['historical_completeness_verified'] is False
            and report['trusted_chronology_verified'] is False
            and report['external_distribution_authorized'] is False,
            'Retained timeline report differs')
    require(batch._private_bytes(target / timeline.FILES[-1], ws.MAX_JSON) == raw
            and batch._private_bytes(target / timeline.FILES[0], ws.MAX_JSON) == report_raw
            and batch._private_bytes(target / timeline.FILES[1], ws.MAX_JSON) == html,
            'Retained timeline changed while reading')
    return report


def _query(value):
    gate.exact(value, ('format', 'page_size', *FILTER_VALUES), 'timeline page query')
    require(value['format'] == SPEC and _integer(value['page_size'], 1, MAX_PAGE_ITEMS),
            'Invalid bounded timeline page size')
    for key, allowed in FILTER_VALUES.items():
        require(value[key] == pages._ordered_subset(value[key], allowed, key),
                'Use canonical categorical filter order')
    return value


def query(page_size=25, **filters):
    require(set(filters).issubset(FILTER_VALUES), 'Unknown timeline query filter')
    return _query({'format': SPEC, 'page_size': page_size,
                   **{key: pages._ordered_subset(filters.get(key, []), allowed, key)
                      for key, allowed in FILTER_VALUES.items()}})


def _row(row, ordinal, updates, packets):
    """Project an explicit allowlist; never copy paths, identifiers or fingerprints."""
    require(isinstance(row, dict) and _integer(row['ordinal'], ordinal, ordinal)
            and row['source'] in worklist.SOURCES and row['action_type'] in queue.ACTIONS
            and row['continuity_state'] in continuity.STATES
            and row['initial_state'] in portfolio.ACTION_STATES
            and row['current_state'] in portfolio.ACTION_STATES
            and row['current_chain_state'] in portfolio.CHAIN_STATES
            and row['execution_authorized'] is False and row['original_action_resolved'] is False,
            'Invalid unresolved categorical timeline row')
    history = row['state_history']
    require(isinstance(history, list) and len(history) == updates + 1
            and all(state in portfolio.ACTION_STATES for state in history)
            and history[0] == row['initial_state'] and history[-1] == row['current_state'],
            'Timeline state history differs')
    packet = row['packet_number']
    if packet is None:
        require(all(s == 'outside_plan' for s in history), 'Outside-plan state differs')
    else:
        require(_integer(packet, 1, packets) and 'outside_plan' not in history,
                'Planned packet correspondence differs')
        levels = {'planned_not_exported': 0, 'packet_exported': 1,
                  'review_pending': 2, 'human_review_declared': 2}
        require(all(levels[a] <= levels[b] for a, b in zip(history, history[1:])),
                'Retained packet progress regressed')
    require(all(type(row[k]) is bool for k in FLAGS), 'Invalid categorical timeline flag')
    ever = 'human_review_declared' in history
    require(row['ever_reviewed_in_declared_snapshots'] is ever
            and row['review_no_longer_current_in_snapshots'] is (ever and history[-1] != 'human_review_declared'),
            'Retained prior review flag differs')
    chain = row['current_chain_state']
    state, review, step = row['current_state'], row['current_human_review_state'], row['current_selected_step']
    if state in portfolio.ACTION_STATES[:3]:
        require(review is None and step is None and chain == portfolio.CHAIN_STATES[0],
                'Unreviewed action cannot carry current human review')
    else:
        require(review in human.STATES and (review == 'pending') == (state == 'review_pending')
                and chain in portfolio.CHAIN_STATES[1:], 'Current review categories differ')
    steps = row['original_review_steps']
    pages._ordered_subset(steps, continuity.CONTINUITY_ACTIONS, 'original review steps', allow_empty=False)
    require((review == 'investigate_listed_step' and step in steps)
            or (review != 'investigate_listed_step' and step is None),
            'Selected step is not an original listed investigation')
    concerns = row['retained_advisory_concerns']
    require(concerns == pages._ordered_subset(concerns, human.CONCERNS, 'retained concerns')
            and (review is not None or not concerns), 'Retained advisory concern differs')
    verified = chain == 'verified_declared_chain'
    if verified:
        require(all(type(row[k]) is bool for k in NULLABLE_FLAGS)
                and all(_integer(row[k], 0, 8) for k in NULLABLE_COUNTS),
                'Verified declared chain categories differ')
        require(not row['prior_review_no_longer_current_in_chain']
                or (review == 'pending' and row['retained_withdrawal_count'] > 0),
                'Retained withdrawal state differs')
    else:
        require(all(row[k] is None for k in (*NULLABLE_FLAGS, *NULLABLE_COUNTS)),
                'Unknown revision history must remain unknown')
    changes = row['changes']
    require(isinstance(changes, list) and len(changes) <= updates,
            'Invalid retained action change population')
    indices = []
    for change in changes:
        gate.exact(change, ('update_number', 'changed_fields', 'previous_state', 'new_state',
                            'previous_human_review_state', 'new_human_review_state',
                            'previous_chain_state', 'new_chain_state'), 'retained categorical change')
        number = change['update_number']
        require(_integer(number, 1, updates) and (not indices or number > indices[-1])
                and change['previous_state'] == history[number - 1] and change['new_state'] == history[number]
                and change['previous_human_review_state'] in (None, *human.STATES)
                and change['new_human_review_state'] in (None, *human.STATES)
                and change['previous_chain_state'] in portfolio.CHAIN_STATES
                and change['new_chain_state'] in portfolio.CHAIN_STATES,
                'Invalid retained categorical change')
        fields = change['changed_fields']
        require(isinstance(fields, list) and bool(fields)
                and fields == pages._ordered_subset(fields, timeline.CHANGE_FIELDS, 'changed fields'),
                'Unexpected categorical change fields')
        indices.append(number)
    require(all(a == b or i in indices for i, (a, b) in enumerate(zip(history, history[1:]), 1)),
            'State transition omitted from retained changes')
    return {
        'ordinal': ordinal, 'packet_number': packet, 'source': row['source'],
        'action_type': row['action_type'], 'continuity_state': row['continuity_state'],
        'initial_state': history[0], 'current_state': history[-1], 'state_history': list(history),
        'current_human_review_state': review, 'current_selected_step': step,
        'current_chain_state': chain, 'history_availability': HISTORY[int(verified)],
        'original_review_steps': list(steps), 'retained_advisory_concerns': list(concerns),
        **{k: row[k] for k in (*FLAGS, *NULLABLE_FLAGS, *NULLABLE_COUNTS)},
        'changed_update_numbers': indices, 'original_action_resolved': False, 'execution_authorized': False,
    }


def _counts(rows):
    states = dict.fromkeys(portfolio.ACTION_STATES, 0)
    states.update(Counter(row['current_state'] for row in rows))
    histories = dict.fromkeys(HISTORY, 0)
    histories.update(Counter(row['history_availability'] for row in rows))
    return {
        'action_count': len(rows), 'current_action_state_counts': states,
        'history_availability_counts': histories,
        'flag_counts': {flag: sum(row[flag] for row in rows) for flag in FLAGS},
        'known_chain_flag_counts': {flag: sum(row[flag] is True for row in rows) for flag in NULLABLE_FLAGS},
        'known_chain_event_counts': {key: sum(row[key] for row in rows if row[key] is not None)
                                     for key in NULLABLE_COUNTS},
    }


def _inventory(report):
    count, updates, packets = report['original_action_count'], report['update_count'], report['packet_count']
    require(_integer(count, 1, 48000) and _integer(updates, 1, timeline.MAX_UPDATES)
            and _integer(packets, 1, 12) and isinstance(report['actions'], list)
            and len(report['actions']) == count, 'Retained timeline population differs')
    rows = [_row(row, ordinal, updates, packets) for ordinal, row in enumerate(report['actions'], 1)]
    counts = _counts(rows)
    require(counts['current_action_state_counts'] == report['current_action_state_counts']
            and counts['history_availability_counts'][HISTORY[1]] == report['verified_chain_action_count']
            and counts['known_chain_event_counts']['retained_withdrawal_count']
            == report['retained_withdrawal_count_in_declared_chains']
            and counts['flag_counts']['ever_reviewed_in_declared_snapshots']
            == report['ever_reviewed_in_declared_snapshots_count']
            and counts['flag_counts']['review_no_longer_current_in_snapshots']
            == report['review_no_longer_current_in_snapshots_count'],
            'Retained timeline totals differ')
    return rows, counts


def _matches(row, spec):
    fields = ('current_state', 'initial_state', 'current_chain_state', 'source',
              'action_type', 'continuity_state', 'history_availability')
    keys = ('state', 'initial_state', 'chain_state', 'source', 'action_type', 'continuity_state', 'history')
    if any(spec[key] and row[field] not in spec[key] for key, field in zip(keys, fields)):
        return False
    if spec['concern'] and not set(spec['concern']).intersection(row['retained_advisory_concerns']):
        return False
    return (all(row[k] is True for k in spec['require_flags'])
            and all(row[k] is True for k in spec['require_chain_flags']))


def _plan(report, source_pin, spec):
    _query(spec)
    rows, counts = _inventory(report)
    included, omitted = [], []
    for row in rows:
        (included if _matches(row, spec) else omitted).append(row)
    matching, missing = _counts(included), _counts(omitted)
    require(matching['action_count'] + missing['action_count'] == counts['action_count'],
            'Filtered timeline population differs')
    for field in counts:
        if isinstance(counts[field], dict):
            require(all(v == matching[field][k] + missing[field][k] for k, v in counts[field].items()),
                    'Filtered timeline category totals differ')
    size = spec['page_size']
    chunks = [included[i:i + size] for i in range(0, len(included), size)]
    outputs = []
    for number, chunk in enumerate(chunks, 1):
        value = queue._digest({
            'format': PAGE, 'source_bundle_sha256': source_pin, 'query_sha256': ab.digest(spec),
            'page_number': number, 'page_count': len(chunks),
            'update_count': report['update_count'], 'original_action_count': len(rows),
            'matching_action_count': len(included), 'omitted_action_count': len(omitted),
            'page_action_count': len(chunk), 'actions': chunk,
            'retained_snapshot_only': True, 'fresh_source_recomputation_performed': False,
            'historical_completeness_verified': False, 'external_distribution_authorized': False,
            'execution_authorized': False,
        }, PAGE_PIN)
        raw = ws.json_bytes(value)
        require(len(raw) <= MAX_PAGE_BYTES, 'Page exceeds byte budget; choose a smaller page size')
        outputs.append((value, raw))
    result = queue._digest({
        'format': PLAN, 'source_bundle_sha256': source_pin, 'query': spec,
        'query_sha256': ab.digest(spec), 'original': counts, 'matching': matching, 'omitted': missing,
        'page_count': len(outputs), 'pages': [{
            'page_number': value['page_number'], 'page_action_count': value['page_action_count'],
            'page_sha256': value[PAGE_PIN], 'bytes_sha256': collector.sha(raw), 'bytes': len(raw),
        } for value, raw in outputs],
        'retained_snapshot_only': True, 'fresh_source_recomputation_performed': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'interpretation': 'Unknown historical counts remain unknown; known chain event sums '
                          'cover only the explicitly verified declared chains. Omitted actions stay unresolved.',
    }, PLAN_PIN)
    require(len(ws.json_bytes(result)) <= MAX_PLAN_BYTES,
            'Page plan exceeds byte budget; choose a larger page size or explicit filter')
    return result, outputs


def preview(source, source_pin, spec, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained timeline inspection required')
    return _plan(_read_bundle(source, source_pin), source_pin, spec)[0]


def export_plan(source, source_pin, spec, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent page plan preview digest required')
    value = preview(source, source_pin, spec, confirmed=True)
    require(value[PLAN_PIN] == expected, 'Original timeline page plan changed')
    pages._save(target, ws.json_bytes(value), [source], MAX_PLAN_BYTES)
    return value


def _load_plan(source, source_pin, path, pin):
    output.disjoint_outputs([path], [source])
    raw, value = pages._canonical_file(path, MAX_PLAN_BYTES)
    pages._pinned(value, PLAN_PIN, pin)
    require(value['format'] == PLAN and value['source_bundle_sha256'] == source_pin,
            'Page plan refers to another retained timeline')
    computed, outputs = _plan(_read_bundle(source, source_pin), source_pin, value['query'])
    require(ws.json_bytes(computed) == raw and computed[PLAN_PIN] == pin,
            'Saved page plan differs from retained timeline recomputation')
    return computed, outputs


def _page(source, source_pin, plan, plan_pin, number):
    value, outputs = _load_plan(source, source_pin, plan, plan_pin)
    require(_integer(number, 1, len(outputs)), 'Requested page outside pinned plan')
    result, raw = outputs[number - 1]
    require(value['pages'][number - 1]['bytes_sha256'] == collector.sha(raw),
            'Page bytes differ from retained plan')
    return result, raw


def export_page(source, source_pin, plan, plan_pin, number, target, *, confirmed=False):
    require(confirmed is True, 'Explicit private page export required')
    value, raw = _page(source, source_pin, plan, plan_pin, number)
    pages._save(target, raw, [source, plan], MAX_PAGE_BYTES)
    return value


def verify_page(source, source_pin, plan, plan_pin, number, target, *, confirmed=False):
    require(confirmed is True, 'Explicit private page verification required')
    output.disjoint_outputs([target], [source, plan])
    value, raw = _page(source, source_pin, plan, plan_pin, number)
    require(batch._private_bytes(target, MAX_PAGE_BYTES) == raw,
            'Saved timeline page differs from exact retained plan')
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export-plan', 'export-page', 'verify-page'):
        p = sub.add_parser(name)
        p.add_argument('--source', type=Path, required=True)
        p.add_argument('--source-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name in ('preview', 'export-plan'):
            p.add_argument('--page-size', type=int, default=25)
            for key, allowed in FILTER_VALUES.items():
                p.add_argument('--action-source' if key == 'source' else '--' + key.replace('_', '-'),
                               dest='filter_' + key, action='append', choices=allowed, default=[])
            if name == 'export-plan':
                p.add_argument('--plan-sha256', required=True)
                p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--plan', type=Path, required=True)
            p.add_argument('--plan-sha256', required=True)
            p.add_argument('--page-number', type=int, required=True)
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    common = (a.source, a.source_sha256)
    try:
        if a.command in ('preview', 'export-plan'):
            spec = query(a.page_size, **{k: getattr(a, 'filter_' + k) for k in FILTER_VALUES})
            if a.command == 'preview':
                result = preview(*common, spec, confirmed=True)
            else:
                result = export_plan(*common, spec, a.output, a.plan_sha256, confirmed=True)
            pin = result[PLAN_PIN]
        else:
            operation = export_page if a.command == 'export-page' else verify_page
            result = operation(*common, a.plan, a.plan_sha256, a.page_number, a.output, confirmed=True)
            pin = result[PAGE_PIN]
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Timeline page refused; inspect exact retained snapshot and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
