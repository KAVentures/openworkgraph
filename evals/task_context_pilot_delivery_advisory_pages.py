"""Bounded local pages of a retained advisory reconciliation inventory.

This is a read-only projection of an independently pinned saved bundle, not
a fresh original-evidence recomputation. It does not expose model rationale,
human notes, identities, paths, or original action fingerprints in pages.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_human_review as human
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_delivery_review_worklist as worklist
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-page-query.v1'
PLAN = 'openworkgraph.delivery-advisory-page-plan.v1'
PAGE = 'openworkgraph.delivery-advisory-page.v1'
PLAN_PIN = 'advisory_page_plan_sha256'
PAGE_PIN = 'advisory_page_sha256'
MAX_PAGE_ITEMS = 50
MAX_PAGE_BYTES = 64 * 1024
MAX_PLAN_BYTES = 2 * 1024 * 1024
FLAGS = ('retained_original_failure_present', 'retained_adverse_feedback_present',
         'retained_blocked_feedback_present')
FILTER_FIELDS = ('coverage', 'disposition', 'source', 'continuity_state',
                 'action_type', 'original_review_step', 'advisory_concern', 'require_flags')
FILTER_VALUES = {
    'coverage': reconciliation.COVERAGE,
    'disposition': reconciliation.DECLARATION_STATES,
    'source': worklist.SOURCES,
    'continuity_state': continuity.STATES,
    'action_type': queue.ACTIONS,
    'original_review_step': continuity.CONTINUITY_ACTIONS,
    'advisory_concern': human.CONCERNS,
    'require_flags': FLAGS,
}
require = ab.require


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _pinned(value, field, pin):
    require(ab.pin(pin) and isinstance(value, dict) and value.get(field) == pin
            and ab.digest({k: v for k, v in value.items() if k != field}) == pin,
            'Independent structured digest differs')


def _canonical_file(path, limit):
    raw = batch._private_bytes(path, limit)
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Expected canonical retained JSON bytes')
    return raw, value


def _read_bundle(path, pin):
    """Check all saved bundle bytes and the exact independent receipt.

    This proves only correspondence to a retained pinned snapshot. Use the
    reconciliation verifier with its original descriptors to revalidate the
    underlying source population before making a new operational decision.
    """
    target = ws.private_dir(path)
    ws.exact_names(target, reconciliation.FILES)
    raw, receipt = _canonical_file(target / reconciliation.FILES[-1], ws.MAX_JSON)
    gate.exact(receipt, ('format', 'registered_continuity_bundle_sha256', 'index_bytes_sha256',
                         'advisory_reconciliation_sha256', 'files', 'execution_authorized',
                         reconciliation.PIN), 'retained reconciliation receipt')
    _pinned(receipt, reconciliation.PIN, pin)
    require(receipt['format'] == reconciliation.BUNDLE and receipt['execution_authorized'] is False
            and all(ab.pin(receipt[k]) for k in ('registered_continuity_bundle_sha256',
                                                 'index_bytes_sha256',
                                                 'advisory_reconciliation_sha256')),
            'Expected unresolved retained reconciliation')
    gate.exact(receipt['files'], reconciliation.FILES[:2], 'retained reconciliation file inventory')
    report_raw, report = _canonical_file(target / reconciliation.FILES[0], ws.MAX_JSON)
    html = batch._private_bytes(target / reconciliation.FILES[1], ws.MAX_JSON)
    require(receipt['files'] == {reconciliation.FILES[0]: collector.sha(report_raw),
                                 reconciliation.FILES[1]: collector.sha(html)},
            'Retained reconciliation bytes changed')
    _pinned(report, 'advisory_reconciliation_sha256', receipt['advisory_reconciliation_sha256'])
    require(report['format'] == reconciliation.FORMAT
            and report['registered_continuity_bundle_sha256']
            == receipt['registered_continuity_bundle_sha256']
            and report['index_bytes_sha256'] == receipt['index_bytes_sha256']
            and report['execution_authorized'] is False
            and report['original_decisions_overridden'] is False
            and report['resolved_original_action_count'] == 0,
            'Retained reconciliation report differs')
    require(batch._private_bytes(target / reconciliation.FILES[-1], ws.MAX_JSON) == raw
            and batch._private_bytes(target / reconciliation.FILES[0], ws.MAX_JSON) == report_raw
            and batch._private_bytes(target / reconciliation.FILES[1], ws.MAX_JSON) == html,
            'Retained reconciliation changed while reading')
    return report


def _ordered_subset(values, allowed, label, *, allow_empty=True):
    require(isinstance(values, list) and (allow_empty or bool(values))
            and all(isinstance(v, str) and v in allowed for v in values)
            and len(values) == len(set(values)), 'Invalid ' + label)
    return [v for v in allowed if v in values]


def _query(value):
    gate.exact(value, ('format', 'page_size', *FILTER_FIELDS), 'page query')
    require(value['format'] == SPEC and _integer(value['page_size'], 1, MAX_PAGE_ITEMS),
            'Invalid bounded page size')
    for key in FILTER_FIELDS:
        require(value[key] == _ordered_subset(value[key], FILTER_VALUES[key], key),
                'Use canonical categorical filter order')
    return value


def query(page_size=25, **filters):
    require(set(filters).issubset(FILTER_FIELDS), 'Unknown page query filter')
    value = {'format': SPEC, 'page_size': page_size}
    for key in FILTER_FIELDS:
        value[key] = _ordered_subset(filters.get(key, []), FILTER_VALUES[key], key)
    return _query(value)


def _summary_counts(rows):
    coverage = dict.fromkeys(reconciliation.COVERAGE, 0)
    coverage.update(Counter(row['coverage_state'] for row in rows))
    disposition = dict.fromkeys(reconciliation.DECLARATION_STATES, 0)
    disposition.update(Counter(row['declared_disposition_state'] for row in rows))
    return {
        'action_count': len(rows), 'coverage_state_counts': coverage,
        'declared_disposition_counts': disposition,
        'retained_flag_counts': {flag: sum(row[flag] for row in rows) for flag in FLAGS},
        'selected_observation_count': sum(row['selected_observation_count'] for row in rows),
        'declared_review_observation_count': sum(row['declared_review_observation_count'] for row in rows),
    }


def _row(row, ordinal, packet_count):
    """Emit an explicit allowlist; never copy unknown source fields."""
    require(isinstance(row, dict) and _integer(row['ordinal'], ordinal, ordinal)
            and row['source'] in worklist.SOURCES
            and row['action_type'] in queue.ACTIONS
            and row['continuity_state'] in continuity.STATES
            and row['coverage_state'] in reconciliation.COVERAGE
            and row['declared_disposition_state'] in reconciliation.DECLARATION_STATES
            and row['original_action_resolved'] is False and row['execution_authorized'] is False,
            'Invalid unresolved categorical action')
    require(all(type(row[k]) is bool for k in FLAGS)
            and (not row[FLAGS[2]] or row[FLAGS[1]]), 'Invalid original retained flag')
    selected, reviewed = row['selected_observation_count'], row['declared_review_observation_count']
    require(_integer(selected, 0, packet_count) and _integer(reviewed, 0, selected),
            'Invalid selected observation population')
    coverage = (reconciliation.COVERAGE[0] if not selected else
                reconciliation.COVERAGE[1] if not reviewed else
                reconciliation.COVERAGE[2] if reviewed < selected else reconciliation.COVERAGE[3])
    require(row['coverage_state'] == coverage, 'Original coverage counts do not reconcile')
    disposition = row['declared_disposition_state']
    if reviewed < 2:
        require(disposition == reconciliation.DECLARATION_STATES[reviewed],
                'Original declared disposition counts differ')
    else:
        require(disposition in reconciliation.DECLARATION_STATES[2:],
                'Original multiple declaration counts differ')
    steps = row['original_review_steps']
    _ordered_subset(steps, continuity.CONTINUITY_ACTIONS, 'original review steps', allow_empty=False)
    concerns = row['retained_advisory_concerns']
    require(concerns == _ordered_subset(concerns, human.CONCERNS, 'retained advisory concerns'),
            'Retained concern order differs')
    require(selected or not concerns, 'Unselected action cannot carry advisory review concerns')
    return {
        'ordinal': ordinal, 'source': row['source'], 'action_type': row['action_type'],
        'continuity_state': row['continuity_state'],
        **{flag: row[flag] for flag in FLAGS},
        'coverage_state': coverage, 'declared_disposition_state': disposition,
        'selected_observation_count': selected, 'declared_review_observation_count': reviewed,
        'original_review_steps': list(steps), 'retained_advisory_concerns': list(concerns),
        'original_action_resolved': False, 'execution_authorized': False,
    }


def _inventory(report):
    count = report['original_action_count']
    packet_count = report['packet_count']
    require(_integer(count, 1, reconciliation.MAX_ORIGINAL_ACTIONS)
            and _integer(packet_count, 1, reconciliation.MAX_PACKETS)
            and isinstance(report['actions'], list) and len(report['actions']) == count,
            'Original retained action population differs')
    rows = [_row(row, ordinal, packet_count)
            for ordinal, row in enumerate(report['actions'], 1)]
    counts = _summary_counts(rows)
    require(counts['coverage_state_counts'] == report['coverage_state_counts']
            and counts['declared_disposition_counts'] == report['declared_disposition_counts']
            and counts['selected_observation_count'] == report['selected_observation_count']
            and count - counts['coverage_state_counts']['not_selected']
            == report['selected_original_action_count'],
            'Original retained population totals differ')
    for flag, field in ((FLAGS[0], 'unselected_original_failure_count'),
                        (FLAGS[1], 'unselected_original_adverse_count')):
        require(report[field] == sum(row['coverage_state'] == 'not_selected' and row[flag]
                                     for row in rows), 'Unselected original concern counts differ')
    return rows, counts


def _matches(row, spec):
    scalar = (('coverage', 'coverage_state'), ('disposition', 'declared_disposition_state'),
              ('source', 'source'), ('continuity_state', 'continuity_state'),
              ('action_type', 'action_type'))
    if any(spec[k] and row[field] not in spec[k] for k, field in scalar):
        return False
    if spec['original_review_step'] and not set(spec['original_review_step']).intersection(
            row['original_review_steps']):
        return False
    if spec['advisory_concern'] and not set(spec['advisory_concern']).intersection(
            row['retained_advisory_concerns']):
        return False
    return all(row[flag] for flag in spec['require_flags'])


def _partition(rows, spec):
    included, omitted = [], []
    for row in rows:
        (included if _matches(row, spec) else omitted).append(row)
    require(len(included) + len(omitted) == len(rows), 'Filtered population differs')
    return included, omitted


def _page_body(source_pin, spec_pin, page_number, page_count, total, matched, omitted, rows):
    return {
        'format': PAGE, 'source_bundle_sha256': source_pin, 'query_sha256': spec_pin,
        'page_number': page_number, 'page_count': page_count, 'original_action_count': total,
        'matching_action_count': matched, 'omitted_action_count': omitted,
        'page_action_count': len(rows), 'actions': rows,
        'retained_snapshot_only': True, 'fresh_source_recomputation_performed': False,
        'representative_selection_verified': False, 'semantic_advice_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
    }


def _pages(rows, spec, source_pin, counts, omitted_count):
    """Build bounded deterministic pages; never silently truncate a row."""
    spec_pin = ab.digest(spec)
    size = spec['page_size']
    # The allowlisted categorical projection is bounded per row, so a page
    # size of at most fifty is also subject to an independent byte ceiling.
    chunks = [rows[start:start + size] for start in range(0, len(rows), size)]
    pages = []
    for index, chunk in enumerate(chunks, 1):
        page = queue._digest(_page_body(source_pin, spec_pin, index, len(chunks),
                                       counts['action_count'], len(rows), omitted_count, chunk), PAGE_PIN)
        raw = ws.json_bytes(page)
        require(len(raw) <= MAX_PAGE_BYTES,
                'Page exceeds byte budget; explicitly choose a smaller page size')
        pages.append((page, raw))
    return pages


def _plan(report, source_pin, spec):
    _query(spec)
    rows, counts = _inventory(report)
    included, omitted = _partition(rows, spec)
    pages = _pages(included, spec, source_pin, counts, len(omitted))
    included_counts, omitted_counts = _summary_counts(included), _summary_counts(omitted)
    for field in ('coverage_state_counts', 'declared_disposition_counts', 'retained_flag_counts'):
        require(all(counts[field][key] == included_counts[field][key] + omitted_counts[field][key]
                    for key in counts[field]), 'Filtered category totals do not reconcile')
    require(sum(len(p['actions']) for p, _ in pages) == len(included),
            'Bounded page inventory differs')
    value = queue._digest({
        'format': PLAN, 'source_bundle_sha256': source_pin, 'query': spec,
        'query_sha256': ab.digest(spec), 'original': counts,
        'matching': included_counts, 'omitted': omitted_counts,
        'page_count': len(pages),
        'pages': [{'page_number': p['page_number'], 'page_action_count': p['page_action_count'],
                   'page_sha256': p[PAGE_PIN], 'bytes_sha256': collector.sha(raw),
                   'bytes': len(raw)} for p, raw in pages],
        'retained_snapshot_only': True, 'fresh_source_recomputation_performed': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'interpretation': 'Original and omitted counts remain visible. Filters do not resolve or '
                          'rank actions. Pages are private categorical snapshots, not fresh evidence.',
    }, PLAN_PIN)
    require(len(ws.json_bytes(value)) <= MAX_PLAN_BYTES,
            'Page plan exceeds byte budget; choose a larger page size or explicit filter')
    return value, pages


def _save(target, raw, protected, limit):
    target = Path(target)
    output.disjoint_outputs([target], protected)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive private page artifact')
    require(len(raw) <= limit, 'Private page artifact exceeds byte budget')
    collector.save(target, raw)
    require(batch._private_bytes(target, limit) == raw, 'Saved page artifact differs')


def preview(source, source_pin, spec, *, confirmed=False):
    require(confirmed is True, 'Explicit local retained snapshot inspection required')
    return _plan(_read_bundle(source, source_pin), source_pin, spec)[0]


def export_plan(source, source_pin, spec, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent page plan preview digest required')
    value = preview(source, source_pin, spec, confirmed=True)
    require(value[PLAN_PIN] == expected, 'Original page plan preview changed')
    _save(target, ws.json_bytes(value), [source], MAX_PLAN_BYTES)
    return value


def _load_plan(source, source_pin, plan_path, plan_pin):
    require(ab.pin(plan_pin), 'Independent page plan digest required')
    output.disjoint_outputs([plan_path], [source])
    raw, value = _canonical_file(plan_path, MAX_PLAN_BYTES)
    _pinned(value, PLAN_PIN, plan_pin)
    require(value['format'] == PLAN and value['source_bundle_sha256'] == source_pin,
            'Original page plan source differs')
    computed, pages = _plan(_read_bundle(source, source_pin), source_pin, value['query'])
    require(ws.json_bytes(computed) == raw and computed[PLAN_PIN] == plan_pin,
            'Retained plan differs from exact snapshot recomputation')
    return computed, pages


def _page(source, source_pin, plan_path, plan_pin, page_number):
    plan, pages = _load_plan(source, source_pin, plan_path, plan_pin)
    require(_integer(page_number, 1, len(pages)), 'Requested page is outside the pinned plan')
    value, raw = pages[page_number - 1]
    require(plan['pages'][page_number - 1]['bytes_sha256'] == collector.sha(raw),
            'Page differs from retained plan')
    return value, raw


def export_page(source, source_pin, plan_path, plan_pin, page_number, target, *, confirmed=False):
    require(confirmed is True, 'Explicit private page export required')
    value, raw = _page(source, source_pin, plan_path, plan_pin, page_number)
    _save(target, raw, [source, plan_path], MAX_PAGE_BYTES)
    return value


def verify_page(source, source_pin, plan_path, plan_pin, page_number, target, *, confirmed=False):
    require(confirmed is True, 'Explicit private page verification required')
    output.disjoint_outputs([target], [source, plan_path])
    value, raw = _page(source, source_pin, plan_path, plan_pin, page_number)
    require(batch._private_bytes(target, MAX_PAGE_BYTES) == raw,
            'Saved page differs from exact retained plan')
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
            for key in FILTER_FIELDS:
                p.add_argument('--action-source' if key == 'source' else '--' + key.replace('_', '-'),
                               dest='filter_' + key, action='append', choices=FILTER_VALUES[key], default=[])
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
            spec = query(a.page_size, **{k: getattr(a, 'filter_' + k) for k in FILTER_FIELDS})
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
        parser.exit(2, 'Advisory page refused; inspect retained snapshot, filter and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
