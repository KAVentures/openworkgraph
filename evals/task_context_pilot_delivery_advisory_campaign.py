"""Reconcile several distinct planned advisory portfolios on one original source.

Overlapping plans can describe the same original action and reuse the exact
same custody. Count observations separately from distinct exact custody.
No semantic equivalence, independence, approval or priority is inferred.
"""
import argparse
from collections import Counter
from html import escape
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_packet_plan as planner
from . import task_context_pilot_delivery_advisory_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_portfolio_progress as progress
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-campaign-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-campaign.v1'
BUNDLE = 'openworkgraph.delivery-advisory-campaign-bundle.v1'
PIN = 'advisory_campaign_bundle_sha256'
REPORT_PIN = 'advisory_campaign_sha256'
FILES = ('campaign.json', 'campaign.html', 'campaign-receipt.json')
MAX_PORTFOLIOS = 8
MAX_INDEX = 256 * 1024
COVERAGE = ('outside_all_plans', 'planned_not_exported_anywhere', 'exported_not_registered',
            'registered_pending_only', 'declared_review_present')
DISPOSITIONS = ('none', 'one_distinct_categorical_disposition', 'different_categorical_dispositions')
STABLE = ('source', 'action_type', 'continuity_state', 'retained_original_failure_present',
          'retained_adverse_feedback_present', 'original_review_steps')
require = ab.require


def _index(path, pin, source_pin):
    require(ab.pin(pin) and ab.pin(source_pin), 'Independent campaign and original source pins required')
    raw = batch._private_bytes(path, MAX_INDEX)
    require(collector.sha(raw) == pin, 'Campaign declaration bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Campaign declaration must be canonical')
    gate.exact(value, ('format', 'registered_continuity_bundle_sha256', 'portfolios'),
               'advisory campaign declaration')
    require(value['format'] == INDEX and value['registered_continuity_bundle_sha256'] == source_pin,
            'Campaign refers to a different original registered continuity')
    rows = value['portfolios']
    require(isinstance(rows, list) and 2 <= len(rows) <= MAX_PORTFOLIOS,
            'Declare two to eight distinct retained portfolio plans')
    ids, plans, plan_pins, indices, bundles, bundle_pins = set(), set(), set(), set(), set(), set()
    for row in rows:
        gate.exact(row, ('portfolio_id', 'plan_path', 'plan_sha256', 'index_path',
                         'index_sha256', 'bundle_path', 'bundle_sha256'), 'retained campaign portfolio')
        pid = row['portfolio_id']
        require(comparison._member_id(pid) and pid.casefold() not in ids,
                'Invalid or duplicate campaign portfolio identifier')
        plan, index, bundle = [comparison._path(row[key])
                               for key in ('plan_path', 'index_path', 'bundle_path')]
        require(plan not in plans and index not in indices and bundle not in bundles
                and all(ab.pin(row[k]) for k in ('plan_sha256', 'index_sha256', 'bundle_sha256'))
                and row['plan_sha256'] not in plan_pins and row['bundle_sha256'] not in bundle_pins,
                'Campaign requires distinct retained plans and portfolio bundles')
        ids.add(pid.casefold())
        plans.add(plan)
        plan_pins.add(row['plan_sha256'])
        indices.add(index)
        bundles.add(bundle)
        bundle_pins.add(row['bundle_sha256'])
    require(len(plans | indices | bundles) == len(plans) + len(indices) + len(bundles),
            'Campaign artifact roles overlap')
    output.disjoint_outputs([*plans, *indices], bundles)
    for bundle in bundles:
        output.disjoint_outputs([bundle], bundles - {bundle})
    return raw, rows


def _load(source_args, row, target):
    plan, index, bundle = [comparison._path(row[key])
                           for key in ('plan_path', 'index_path', 'bundle_path')]
    ws.private_dir(bundle)
    args = (*source_args, plan, row['plan_sha256'])
    values, receipt = portfolio._values(args, index, row['index_sha256'], target=target)
    require(receipt[portfolio.PIN] == row['bundle_sha256']
            and receipt['packet_plan_sha256'] == row['plan_sha256']
            and receipt['index_bytes_sha256'] == row['index_sha256']
            and receipt['execution_authorized'] is False,
            'Retained portfolio receipt differs from original recomputation')
    ws.exact_names(bundle, portfolio.FILES)
    require(all(batch._private_bytes(bundle / name, ws.MAX_JSON) == raw
                for name, raw in zip(portfolio.FILES, values)), 'Retained portfolio files differ')
    report = collector.decode(values[0])
    base = progress._base(args, index, row['index_sha256'], target)
    require(ws.same_json(report, base[5]), 'Retained portfolio report differs from original base')
    protected = [plan, index, bundle, *base[-1]]
    if target is not None:
        output.disjoint_outputs([target], protected)
    return report, protected


def _stable(original):
    return {'source': original['source'], 'action_type': original['original_action']['action'],
            'continuity_state': original['continuity_state'],
            'retained_original_failure_present': original['retained_original_failure_present'],
            'retained_adverse_feedback_present': original['retained_adverse_feedback_present'],
            'original_review_steps': original['continuity_review_actions']}


def _observation(number, report, row):
    packet_number = row['packet_number']
    if packet_number is None:
        require(row['state'] == 'outside_plan', 'Outside-plan action has inconsistent coverage')
        return None
    require(type(packet_number) is int and 1 <= packet_number <= len(report['packets']),
            'Original packet correspondence differs')
    packet = report['packets'][packet_number - 1]
    require(packet['packet_number'] == packet_number and ab.pin(packet['custody_sha256'])
            and ab.pin(packet['packet_sha256']), 'Original packet custody differs')
    return {
        'portfolio_number': number, 'packet_number': packet_number,
        'custody_sha256': packet['custody_sha256'], 'packet_sha256': packet['packet_sha256'],
        'state': row['state'], 'chain_state': row['chain_state'],
        'human_review_state': row['human_review_state'], 'selected_step': row['selected_step'],
        'retained_advisory_concerns': row['retained_advisory_concerns'],
        'prior_review_no_longer_current': row['prior_review_no_longer_current'],
        'retained_declared_disposition_change': row['retained_declared_disposition_change'],
        'retained_withdrawal_count': row['retained_withdrawal_count'],
        'retained_date_reversal_count': row['retained_date_reversal_count'],
    }


def _coverage(observations):
    states = {o['state'] for o in observations}
    if not states:
        return COVERAGE[0]
    if states == {'planned_not_exported'}:
        return COVERAGE[1]
    if states.issubset({'planned_not_exported', 'packet_exported'}):
        return COVERAGE[2]
    if 'human_review_declared' not in states:
        return COVERAGE[3]
    return COVERAGE[4]


def _custody_groups(observations):
    """Retain multiplicity and conflicts for identical exact original custody."""
    groups = {}
    for observation in observations:
        groups.setdefault(observation['custody_sha256'], []).append(observation)
    result = []
    for pin, rows in groups.items():
        require(len({r['packet_sha256'] for r in rows}) == 1,
                'One exact original custody maps to different minimized packet bytes')
        declarations = {(r['human_review_state'], r['selected_step']) for r in rows
                        if r['state'] == 'human_review_declared'}
        result.append({
            'custody_sha256': pin, 'packet_sha256': rows[0]['packet_sha256'],
            'portfolio_observation_count': len(rows),
            'registered_observation_count': sum(r['state'] in ('review_pending', 'human_review_declared')
                                                for r in rows),
            'declared_review_observation_count': sum(r['state'] == 'human_review_declared' for r in rows),
            'different_current_declared_dispositions': len(declarations) > 1,
            'portfolio_numbers': [r['portfolio_number'] for r in rows],
        })
    return result


def _action(original, reports):
    ordinal = original['ordinal']
    stable = _stable(original)
    observations = []
    for number, report in enumerate(reports, 1):
        row = report['actions'][ordinal - 1]
        require(type(row['ordinal']) is int and row['ordinal'] == ordinal
                and all(ws.same_json(row[k], stable[k]) for k in STABLE)
                and row['original_action_resolved'] is False and row['execution_authorized'] is False,
                'Original action population differs across planned portfolios')
        observation = _observation(number, report, row)
        if observation is not None:
            observations.append(observation)
    groups = _custody_groups(observations)
    declared = [r for r in observations if r['state'] == 'human_review_declared']
    dispositions = {(r['human_review_state'], r['selected_step']) for r in declared}
    verified = [r for r in observations if r['chain_state'] == 'verified_declared_chain']
    # Summing chain counts across overlapping plans could duplicate historical
    # events. Expose observed maxima and count of known observations instead.
    retained_withdrawals = [r['retained_withdrawal_count'] for r in verified]
    retained_reversals = [r['retained_date_reversal_count'] for r in verified]
    return {
        'ordinal': ordinal, **stable, 'coverage_state': _coverage(observations),
        'disposition_state': DISPOSITIONS[min(len(dispositions), 2)],
        'selected_portfolio_count': len(observations),
        'distinct_exact_custody_count': len(groups),
        'repeated_custody_observation_count': len(observations) - len(groups),
        'declared_review_observation_count': len(declared),
        'distinct_custody_with_declared_review_count': sum(g['declared_review_observation_count'] > 0
                                                          for g in groups),
        'verified_chain_observation_count': len(verified),
        'unknown_chain_observation_count': len(observations) - len(verified),
        'any_prior_review_no_longer_current_in_declared_chains': (
            any(r['prior_review_no_longer_current'] for r in verified) if verified else None),
        'max_retained_withdrawal_count_in_one_declared_chain': max(retained_withdrawals, default=None),
        'max_retained_date_reversal_count_in_one_declared_chain': max(retained_reversals, default=None),
        'custody_groups': groups, 'observations': observations,
        'independent_review_verified': False, 'original_action_resolved': False,
        'execution_authorized': False,
    }


def _project(original, source_pin, rows, reports, index_pin):
    total = len(original['actions'])
    require(len(rows) == len(reports) and all(
        report['registered_continuity_bundle_sha256'] == source_pin
        and report['original_action_count'] == len(report['actions']) == total
        and report['packet_plan_sha256'] == row['plan_sha256']
        and report['execution_authorized'] is False and report['resolved_original_action_count'] == 0
        for row, report in zip(rows, reports)), 'Campaign original population differs')
    actions = [_action(row, reports) for row in original['actions']]
    counts = dict.fromkeys(COVERAGE, 0)
    counts.update(Counter(row['coverage_state'] for row in actions))
    dispositions = dict.fromkeys(DISPOSITIONS, 0)
    dispositions.update(Counter(row['disposition_state'] for row in actions))
    selected = sum(r['selected_portfolio_count'] for r in actions)
    require(sum(counts.values()) == sum(dispositions.values()) == total
            and selected == sum(total - r['action_state_counts']['outside_plan'] for r in reports)
            and sum(r['declared_review_observation_count'] for r in actions)
            == sum(r['action_state_counts']['human_review_declared'] for r in reports),
            'Campaign observation totals differ')
    return queue._digest({
        'format': FORMAT, 'registered_continuity_bundle_sha256': source_pin,
        'index_bytes_sha256': index_pin, 'original_action_count': total,
        'portfolio_count': len(reports), 'coverage_state_counts': counts,
        'disposition_state_counts': dispositions, 'selected_portfolio_observation_count': selected,
        'repeated_custody_observation_count': sum(r['repeated_custody_observation_count'] for r in actions),
        'original_failure_without_current_review_count': sum(
            r['retained_original_failure_present'] and r['coverage_state'] != COVERAGE[4] for r in actions),
        'portfolios': [{
            'portfolio_number': i, 'portfolio_id': row['portfolio_id'],
            'plan_sha256': row['plan_sha256'], 'portfolio_bundle_sha256': row['bundle_sha256'],
            'action_state_counts': report['action_state_counts'],
            'packet_state_counts': report['packet_state_counts'],
        } for i, (row, report) in enumerate(zip(rows, reports), 1)],
        'actions': actions, 'representative_selection_verified': False,
        'independent_review_verified': False, 'semantic_advice_verified': False,
        'historical_completeness_verified': False, 'external_distribution_authorized': False,
        'resolved_original_action_count': 0, 'execution_authorized': False,
        'interpretation': 'Portfolio observations are not independent votes. Repeated exact custody '
                          'is shown explicitly. Historical event maxima are not deduplicated event totals.',
    }, REPORT_PIN)


def _html(report):
    def label(value):
        return value.replace('_', ' ')
    def table(headers, rows):
        def cells(tag, items):
            return ''.join('<' + tag + '>' + escape(str(item)) + '</' + tag + '>' for item in items)
        return ('<div class="scroll"><table><thead><tr>' + cells('th', headers)
                + '</tr></thead><tbody>'
                + ''.join('<tr>' + cells('td', r) + '</tr>' for r in rows) + '</tbody></table></div>')
    counts = table(('Coverage', 'Original actions'),
                   [(label(k), v) for k, v in report['coverage_state_counts'].items()])
    rows = table(('Ordinal', 'Review type', 'Coverage', 'Disposition categories',
                  'Selected portfolios', 'Distinct custody', 'Repeated custody observations',
                  'Original failure', 'Known chain observations'),
                 [(r['ordinal'], label(r['action_type']), label(r['coverage_state']),
                   label(r['disposition_state']), r['selected_portfolio_count'],
                   r['distinct_exact_custody_count'], r['repeated_custody_observation_count'],
                   'Yes' if r['retained_original_failure_present'] else 'No',
                   r['verified_chain_observation_count']) for r in report['actions']])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>Private cross-plan advisory coverage</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
            'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
            'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
            '</style></head><body><main><h1>Private cross-plan advisory coverage</h1>'
            '<p>Overlapping plans are not independent votes. All original actions remain unresolved.</p>'
            '<h2>Complete original coverage</h2>' + counts + '<h2>Original actions</h2>' + rows
            + '</main></body></html>\n').encode()


def _values(args, index, index_pin, target=None):
    original = reconciliation._original(*args, target=target)
    raw, rows = _index(index, index_pin, args[3])
    reports, protected = [], [args[2], index]
    for row in rows:
        report, inputs = _load(args, row, target)
        output.disjoint_outputs([index], inputs)
        reports.append(report)
        protected.extend(inputs)
    if target is not None:
        output.disjoint_outputs([target], protected)
    report = _project(original, args[3], rows, reports, index_pin)
    json_raw, html = ws.json_bytes(report), _html(report)
    require(len(html) <= ws.MAX_JSON, 'Campaign HTML exceeds private byte budget')
    receipt = queue._digest({
        'format': BUNDLE, 'registered_continuity_bundle_sha256': args[3],
        'index_bytes_sha256': index_pin, REPORT_PIN: report[REPORT_PIN],
        'files': {FILES[0]: collector.sha(json_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(_index(index, index_pin, args[3])[0] == raw
            and reconciliation._original(*args, target=target) == original,
            'Original campaign changed during inspection')
    require([_load(args, row, target)[0] for row in rows] == reports,
            'Retained portfolio changed during campaign verification')
    return (json_raw, html, ws.json_bytes(receipt)), receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private campaign review required')
    return _values(args[:-2], *args[-2:])[1]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent campaign preview digest required')
    target = Path(destination)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive campaign directory')
    values, receipt = _values(args[:-2], *args[-2:], target=target)
    require(receipt[PIN] == expected, 'Original campaign preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved campaign differs from recomputation')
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
        for flag in ('source', 'index'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256, a.index, a.index_sha256)
    try:
        if a.command == 'preview':
            result = preview(*common, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*common, a.bundle, a.bundle_sha256, confirmed=True)
        print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory campaign refused; inspect exact source and retained portfolios.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
