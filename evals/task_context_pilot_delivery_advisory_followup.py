"""Plan explicit follow-up review from a freshly verified advisory campaign.

A follow-up selection is a deterministic filter or an explicit ordered
subset of that filter. It is not a priority judgment. Matching but deferred
actions remain visible. Exact reused custody is reported without inferring
independent evidence or permission to reuse prior model responses.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_campaign as campaign
from . import task_context_pilot_delivery_advisory_pages as pages
from . import task_context_pilot_delivery_advisory_packet_plan as planner
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-followup-selection.v1'
FORMAT = 'openworkgraph.delivery-advisory-followup-report.v1'
BUNDLE = 'openworkgraph.delivery-advisory-followup-bundle.v1'
PIN = 'advisory_followup_bundle_sha256'
REPORT_PIN = 'advisory_followup_report_sha256'
SPEC_FILE = 'selection.json'
REPORT_FILE = 'followup.json'
PLAN_FILE = 'packet-plan.json'
RECEIPT_FILE = 'followup-receipt.json'
HISTORY = ('no_observations', 'unknown_only', 'partly_verified', 'all_verified_declared')
FLAGS = ('retained_original_failure_present', 'retained_adverse_feedback_present',
         'repeated_custody_present', 'prior_review_no_longer_current_present')
SELECTION_STATES = ('not_matching', 'matching_deferred', 'selected')
FILTERS = {'coverage': campaign.COVERAGE, 'disposition': campaign.DISPOSITIONS,
           'history': HISTORY, 'require_flags': FLAGS}
LIMITS = ('max_items', 'max_packet_bytes', 'max_packets')
require = ab.require


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _spec(value):
    gate.exact(value, ('format', 'mode', 'ordinals', *FILTERS, *LIMITS), 'follow-up selection')
    require(value['format'] == SPEC and value['mode'] in ('explicit', 'all_matches'),
            'Explicit follow-up selection mode required')
    for key, allowed in FILTERS.items():
        require(value[key] == pages._ordered_subset(value[key], allowed, key),
                'Use canonical categorical filter order')
    ordinals = value['ordinals']
    require(isinstance(ordinals, list), 'Original ordered ordinal selection required')
    if value['mode'] == 'all_matches':
        require(not ordinals and any(value[k] for k in FILTERS),
                'All-matches selection requires at least one explicit categorical filter')
    else:
        require(1 <= len(ordinals) <= planner.MAX_SELECTION
                and all(_integer(i, 1, reconciliation.MAX_ORIGINAL_ACTIONS) for i in ordinals)
                and len(set(ordinals)) == len(ordinals), 'Explicit unique original ordinals required')
    planner.selection([1], **{k: value[k] for k in LIMITS})
    return value


def selection(ordinals=None, *, all_matches=False, max_items=planner.DEFAULT_PACKET_ITEMS,
              max_packet_bytes=planner.DEFAULT_PACKET_BYTES, max_packets=reconciliation.MAX_PACKETS,
              **filters):
    require(type(all_matches) is bool and not (all_matches and ordinals is not None)
            and set(filters).issubset(FILTERS), 'Invalid explicit follow-up selection')
    return _spec({
        'format': SPEC, 'mode': 'all_matches' if all_matches else 'explicit',
        'ordinals': [] if ordinals is None else list(ordinals),
        'max_items': max_items, 'max_packet_bytes': max_packet_bytes, 'max_packets': max_packets,
        **{k: pages._ordered_subset(filters.get(k, []), allowed, k) for k, allowed in FILTERS.items()},
    })


def _history(row):
    selected, verified, unknown = (row[k] for k in ('selected_portfolio_count',
                            'verified_chain_observation_count', 'unknown_chain_observation_count'))
    require(_integer(selected, 0, campaign.MAX_PORTFOLIOS)
            and _integer(verified, 0, selected) and _integer(unknown, 0, selected)
            and verified + unknown == selected, 'Original chain observation counts differ')
    if not selected:
        return HISTORY[0]
    if not verified:
        return HISTORY[1]
    if unknown:
        return HISTORY[2]
    return HISTORY[3]


def _row(row, original):
    ordinal = original['ordinal']
    stable = campaign._stable(original)
    require(type(row['ordinal']) is int and row['ordinal'] == ordinal
            and all(ws.same_json(row[k], stable[k]) for k in campaign.STABLE)
            and row['coverage_state'] in campaign.COVERAGE
            and row['disposition_state'] in campaign.DISPOSITIONS
            and row['original_action_resolved'] is False
            and row['execution_authorized'] is False,
            'Original campaign action population differs')
    selected, distinct, repeated = (row[k] for k in (
        'selected_portfolio_count', 'distinct_exact_custody_count', 'repeated_custody_observation_count'))
    require(_integer(selected, 0, campaign.MAX_PORTFOLIOS)
            and _integer(distinct, 0, selected) and _integer(repeated, 0, selected)
            and distinct + repeated == selected, 'Original exact custody counts differ')
    history = _history(row)
    prior = row['any_prior_review_no_longer_current_in_declared_chains']
    require((prior is None) == (history in HISTORY[:2])
            and (prior is None or type(prior) is bool), 'Unknown historical review state differs')
    require(all(type(row[k]) is bool for k in FLAGS[:2]), 'Original retained flag differs')
    return {
        'ordinal': ordinal, 'coverage_state': row['coverage_state'],
        'disposition_state': row['disposition_state'], 'history_availability': history,
        'retained_original_failure_present': row[FLAGS[0]],
        'retained_adverse_feedback_present': row[FLAGS[1]],
        'repeated_custody_present': repeated > 0,
        'prior_review_no_longer_current_present': prior,
    }


def _matches(row, spec):
    fields = ('coverage_state', 'disposition_state', 'history_availability')
    if any(spec[k] and row[field] not in spec[k]
           for k, field in zip(('coverage', 'disposition', 'history'), fields)):
        return False
    return all(row[k] is True for k in spec['require_flags'])


def _counts(rows):
    coverage = dict.fromkeys(campaign.COVERAGE, 0)
    coverage.update(Counter(row['coverage_state'] for row in rows))
    dispositions = dict.fromkeys(campaign.DISPOSITIONS, 0)
    dispositions.update(Counter(row['disposition_state'] for row in rows))
    histories = dict.fromkeys(HISTORY, 0)
    histories.update(Counter(row['history_availability'] for row in rows))
    return {'action_count': len(rows), 'coverage_state_counts': coverage,
            'disposition_state_counts': dispositions, 'history_availability_counts': histories,
            'known_true_flag_counts': {flag: sum(row[flag] is True for row in rows) for flag in FLAGS}}


def _partition(original, report, spec):
    require(report['original_action_count'] == len(report['actions']) == len(original['actions']),
            'Original campaign action count differs')
    rows = [_row(row, source) for row, source in zip(report['actions'], original['actions'])]
    matching = [row for row in rows if _matches(row, spec)]
    matching_ordinals = {row['ordinal'] for row in matching}
    if spec['mode'] == 'all_matches':
        ordinals = [row['ordinal'] for row in matching]
    else:
        ordinals = spec['ordinals']
        require(set(ordinals).issubset(matching_ordinals),
                'Explicit selected action must match the declared filter')
    selected_set = set(ordinals)
    selected = [rows[i - 1] for i in ordinals]
    deferred = [row for row in matching if row['ordinal'] not in selected_set]
    omitted = [row for row in rows if row['ordinal'] not in matching_ordinals]
    counts = {'original': _counts(rows), 'matching': _counts(matching),
              'selected': _counts(selected), 'deferred': _counts(deferred),
              'not_matching': _counts(omitted)}
    require(counts['original']['coverage_state_counts'] == report['coverage_state_counts']
            and counts['original']['disposition_state_counts'] == report['disposition_state_counts'],
            'Original campaign totals differ')
    for total, left, right in (('original', 'matching', 'not_matching'),
                               ('matching', 'selected', 'deferred')):
        for key, value in counts[total].items():
            if isinstance(value, dict):
                require(all(n == counts[left][key][k] + counts[right][key][k] for k, n in value.items()),
                        'Follow-up categorical totals differ')
            else:
                require(value == counts[left][key] + counts[right][key],
                        'Follow-up action totals differ')
    selection_rows = [{
        **row, 'selection_state': ('selected' if row['ordinal'] in selected_set else
                                    'matching_deferred' if row['ordinal'] in matching_ordinals else
                                    'not_matching'),
        'original_action_resolved': False, 'execution_authorized': False,
    } for row in rows]
    return ordinals, counts, selection_rows


def _reused(report, plan):
    if plan is None:
        return []
    custody = {group['custody_sha256'] for row in report['actions'] for group in row['custody_groups']}
    packets = {group['packet_sha256'] for row in report['actions'] for group in row['custody_groups']}
    return [{
        'packet_number': header['packet_number'], 'item_count': header['item_count'],
        'exact_custody_already_in_campaign': header['custody_sha256'] in custody,
        'minimized_packet_bytes_already_in_campaign': header['packet_sha256'] in packets,
    } for header in plan['packets']]


def _project(original, source_pin, report, campaign_pin, spec):
    _spec(spec)
    require(report['format'] == campaign.FORMAT
            and report['registered_continuity_bundle_sha256'] == source_pin
            and report['execution_authorized'] is False and report['resolved_original_action_count'] == 0,
            'Expected an unresolved verified campaign')
    ordinals, counts, rows = _partition(original, report, spec)
    plan = None
    if ordinals:
        packet_spec = planner.selection(ordinals, **{k: spec[k] for k in LIMITS})
        plan, _ = planner._plan(original, source_pin, packet_spec)
        require(plan['selected']['action_count'] == len(ordinals)
                and [i for h in plan['packets'] for i in h['original_ordinals']] == ordinals,
                'Follow-up plan changed original selection')
    reused = _reused(report, plan)
    result = queue._digest({
        'format': FORMAT, 'registered_continuity_bundle_sha256': source_pin,
        'campaign_bundle_sha256': campaign_pin, 'campaign_report_sha256': report[campaign.REPORT_PIN],
        'selection_sha256': ab.digest(spec), **counts,
        'selected_original_ordinals': ordinals, 'actions': rows,
        'packet_plan_available': plan is not None,
        'packet_plan_sha256': plan[planner.PIN] if plan else None,
        'packet_count': plan['packet_count'] if plan else 0,
        'total_minimized_packet_bytes': plan['total_minimized_packet_bytes'] if plan else 0,
        'plan_already_present_in_campaign': bool(plan and any(
            row['plan_sha256'] == plan[planner.PIN] for row in report['portfolios'])),
        'packet_reuse_observations': reused,
        'fresh_source_recomputation_performed': True, 'priority_inferred': False,
        'independent_review_verified': False, 'external_distribution_authorized': False,
        'execution_authorized': False, 'resolved_original_action_count': 0,
        'interpretation': 'Matching deferred and nonmatching actions remain open. No automatic ranking. '
                          'Repeated exact custody or minimized bytes do not authorize reuse of prior advice.',
    }, REPORT_PIN)
    return result, plan


def _source(args, index, index_pin, source, source_pin, target=None):
    require(ab.pin(source_pin), 'Independent retained campaign bundle pin required')
    source = ws.private_dir(source)
    if target is not None:
        output.disjoint_outputs([target], [source, index, args[2]])
    output.disjoint_outputs([source], [index, args[2]])
    values, receipt = campaign._values(args, index, index_pin, target=target)
    require(receipt[campaign.PIN] == source_pin, 'Retained campaign receipt differs')
    ws.exact_names(source, campaign.FILES)
    require(all(batch._private_bytes(source / name, ws.MAX_JSON) == raw
                for name, raw in zip(campaign.FILES, values)), 'Retained campaign bytes differ')
    original = reconciliation._original(*args, target=target)
    return original, collector.decode(values[0])


def _values(args, index, index_pin, source, source_pin, spec, target=None):
    original, report = _source(args, index, index_pin, source, source_pin, target)
    result, plan = _project(original, args[3], report, source_pin, spec)
    files = {SPEC_FILE: ws.json_bytes(spec), REPORT_FILE: ws.json_bytes(result)}
    if plan is not None:
        files[PLAN_FILE] = ws.json_bytes(plan)
    receipt = queue._digest({
        'format': BUNDLE, 'registered_continuity_bundle_sha256': args[3],
        'campaign_bundle_sha256': source_pin, 'selection_sha256': ab.digest(spec),
        REPORT_PIN: result[REPORT_PIN], 'packet_plan_sha256': result['packet_plan_sha256'],
        'selected_action_count': result['selected']['action_count'],
        'matching_deferred_action_count': result['deferred']['action_count'],
        'files': {name: collector.sha(raw) for name, raw in files.items()},
        'execution_authorized': False,
    }, PIN)
    files[RECEIPT_FILE] = ws.json_bytes(receipt)
    require(_source(args, index, index_pin, source, source_pin, target) == (original, report),
            'Original campaign changed during follow-up selection')
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private follow-up selection required')
    return _values(args[:-5], *args[-5:])[1]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent follow-up preview digest required')
    target = Path(destination)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive follow-up directory')
    files, receipt = _values(args[:-5], *args[-5:], target=target)
    require(receipt[PIN] == expected, 'Original follow-up preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(target / name, raw)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw for name, raw in files.items()),
            'Saved follow-up differs from original recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'campaign-index', 'campaign'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        group = p.add_mutually_exclusive_group(required=True)
        group.add_argument('--ordinal', type=int, action='append')
        group.add_argument('--all-matches', action='store_true')
        p.add_argument('--max-items', type=int, default=planner.DEFAULT_PACKET_ITEMS)
        p.add_argument('--max-packet-bytes', type=int, default=planner.DEFAULT_PACKET_BYTES)
        p.add_argument('--max-packets', type=int, default=reconciliation.MAX_PACKETS)
        for key, allowed in FILTERS.items():
            p.add_argument('--' + key.replace('_', '-'), action='append', choices=allowed, default=[])
        if name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        spec = selection(a.ordinal, all_matches=a.all_matches,
                         max_items=a.max_items, max_packet_bytes=a.max_packet_bytes,
                         max_packets=a.max_packets, **{k: getattr(a, k) for k in FILTERS})
        common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
                  a.campaign_index, a.campaign_index_sha256, a.campaign, a.campaign_sha256, spec)
        if a.command == 'preview':
            result = preview(*common, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*common, a.bundle, a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory follow-up refused; inspect campaign, explicit selection and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
