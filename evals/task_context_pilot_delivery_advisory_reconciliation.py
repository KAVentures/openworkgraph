"""Reconcile selected human advisory reviews with the complete original action inventory.

Exact private packet custody binds local item numbers to original action payloads.
Neither advisory agreement nor declared human review closes an original action.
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
from . import task_context_pilot_delivery_advisory_human_review as human
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_delivery_registered_continuity as registered
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-reconciliation-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-reconciliation.v1'
BUNDLE = 'openworkgraph.delivery-advisory-reconciliation-bundle.v1'
PIN = 'advisory_reconciliation_bundle_sha256'
FILES = ('reconciliation.json', 'reconciliation.html', 'reconciliation-receipt.json')
MAX_PACKETS = 12
MAX_INDEX = 256 * 1024
MAX_ORIGINAL_ACTIONS = 48000
COVERAGE = ('not_selected', 'selected_pending_only', 'selected_partly_reviewed',
            'selected_all_declared_reviewed')
DECLARATION_STATES = ('no_declared_review', 'one_declared_review',
                      'same_declared_disposition', 'different_declared_dispositions')
PATH_FIELDS = ('packet_dir', 'history_index', 'history_bundle', 'human_template',
               'human_declaration', 'human_bundle')
PIN_FIELDS = ('custody_sha256', 'history_index_sha256', 'history_bundle_sha256',
              'human_template_sha256', 'human_declaration_sha256', 'human_bundle_sha256')
require = ab.require


def _index(path, pin, source_pin):
    require(ab.pin(pin) and ab.pin(source_pin), 'Independent reconciliation index and source pins required')
    raw = batch._private_bytes(path, MAX_INDEX)
    require(collector.sha(raw) == pin, 'Reconciliation index bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Reconciliation index must be canonical')
    return raw, _validate_index(value, source_pin)


def _validate_index(value, source_pin):
    require(ab.pin(source_pin), 'Independent registered continuity pin required')
    gate.exact(value, ('format', 'registered_continuity_bundle_sha256', 'packets'),
               'advisory reconciliation index')
    require(value['format'] == INDEX and value['registered_continuity_bundle_sha256'] == source_pin,
            'Original registered continuity differs')
    rows = value['packets']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_PACKETS,
            'Declare one to twelve independently retained packet review bundles')
    ids, bundles, custody = set(), set(), set()
    for row in rows:
        gate.exact(row, ('packet_id', 'ordinals', *PATH_FIELDS, *PIN_FIELDS),
                   'retained packet review declaration')
        pid = row['packet_id']
        require(comparison._member_id(pid) and pid.casefold() not in ids,
                'Invalid or duplicate packet identifier')
        ids.add(pid.casefold())
        require(all(ab.pin(row[k]) for k in PIN_FIELDS), 'Independent original artifact pins required')
        paths = [comparison._path(row[k]) for k in PATH_FIELDS]
        require(len(set(paths)) == len(paths) and paths[-1] not in bundles
                and row['custody_sha256'] not in custody,
                'Each packet requires distinct original custody and review bundle')
        bundles.add(paths[-1])
        custody.add(row['custody_sha256'])
        selected = row['ordinals']
        require(isinstance(selected, list) and 1 <= len(selected) <= advisory.MAX_SELECTED
                and all(type(i) is int and i > 0 for i in selected)
                and len(set(selected)) == len(selected), 'Explicit unique original ordinals required')
    return rows


def _original(paths, pins, source, source_pin, target=None):
    require(ab.pin(source_pin), 'Independent registered continuity pin required')
    source = ws.private_dir(source)
    raw, receipt = registered._compute(paths, pins, target=source)
    require(receipt[registered.PIN] == source_pin, 'Original registered continuity differs')
    registered._verify_files(source, raw)
    report = collector.decode(raw[registered.FILES.index('continuity.json')])
    require(report['format'] == continuity.FORMAT and report['execution_authorized'] is False
            and report['resolved_original_action_count'] == 0
            and 1 <= len(report['actions']) == report['distinct_exact_action_payload_count']
            <= MAX_ORIGINAL_ACTIONS,
            'Expected complete unresolved original action inventory')
    require(all(row['ordinal'] == i and row['original_action_resolved'] is False
                and row['execution_authorized'] is False
                for i, row in enumerate(report['actions'], 1)),
            'Original ordinal inventory differs')
    if target is not None:
        output.disjoint_outputs([target], [source])
        # Resolve all original private source paths before accepting an output.
        registered._compute(paths, pins, target=target)
    return report


def _review_packet(original, source_pin, row, target=None):
    packet_dir = ws.private_dir(comparison._path(row['packet_dir']))
    payloads, custody = advisory._project(original, source_pin, row['ordinals'])
    require(custody[advisory.PIN] == row['custody_sha256'], 'Original packet custody differs')
    advisory._saved(packet_dir, payloads)
    packet = packet_dir / advisory.FILES[0]
    index, history_bundle, template, declaration, bundle = [
        comparison._path(row[k]) for k in PATH_FIELDS[1:]]
    ws.private_dir(bundle)
    args = (packet, custody['packet_sha256'], index, row['history_index_sha256'],
            history_bundle, row['history_bundle_sha256'], template, row['human_template_sha256'],
            declaration, row['human_declaration_sha256'])
    values, receipt = human._values(*args, target=bundle)
    require(receipt[human.PIN] == row['human_bundle_sha256'], 'Retained human review digest differs')
    ws.exact_names(bundle, human.FILES)
    require(all(batch._private_bytes(bundle / name, ws.MAX_JSON) == raw
                for name, raw in zip(human.FILES, values)), 'Retained human review bytes differ')
    report = collector.decode(values[0])
    require(report['execution_authorized'] is False and report['resolved_original_action_count'] == 0
            and len(report['items']) == len(custody['mapping']), 'Retained human review population differs')
    # Reuse the source resolver to include every original comparison response path.
    _, _, protected = human._source(*args[:6], target=target)
    template_value = collector.decode(batch._private_bytes(template, ws.MAX_JSON))
    _, _, notes = human._read_declaration(declaration, row['human_declaration_sha256'], template_value)
    protected = [*protected, packet_dir, template, declaration, bundle, *notes]
    if target is not None:
        output.disjoint_outputs([target], protected)
    observations = []
    for item, mapping in zip(report['items'], custody['mapping']):
        require(item['item'] == mapping['item'] and item['original_action_resolved'] is False
                and item['execution_authorized'] is False and item['retained_concerns_resolved'] is False,
                'Original packet item correspondence differs')
        original_action = original['actions'][mapping['original_ordinal'] - 1]
        require(mapping['exact_action_payload_sha256'] == original_action['exact_action_payload_sha256']
                and all(item[k] == original_action[k] for k in ('source', 'continuity_state'))
                and item['action_type'] == original_action['original_action']['action'],
                'Original action payload correspondence differs')
        observations.append({
            'original_ordinal': mapping['original_ordinal'],
            'exact_action_payload_sha256': mapping['exact_action_payload_sha256'],
            'packet_id': row['packet_id'], 'packet_item': item['item'],
            'human_review': item['human_review'], 'retained_concerns': item['concerns'],
            'original_action_resolved': False, 'execution_authorized': False,
        })
    return observations, protected


def _action(original, observations):
    count = len(observations)
    declared = [r['human_review'] for r in observations if r['human_review']['state'] != 'pending']
    if not count:
        coverage = COVERAGE[0]
    elif not declared:
        coverage = COVERAGE[1]
    elif len(declared) != count:
        coverage = COVERAGE[2]
    else:
        coverage = COVERAGE[3]
    distinct = {(d['state'], d['selected_step']) for d in declared}
    if not declared:
        disposition = DECLARATION_STATES[0]
    elif len(declared) == 1:
        disposition = DECLARATION_STATES[1]
    elif len(distinct) == 1:
        disposition = DECLARATION_STATES[2]
    else:
        disposition = DECLARATION_STATES[3]
    retained = set(c for obs in observations for c in obs['retained_concerns'])
    require(retained.issubset(human.CONCERNS), 'Unexpected retained advisory concern')
    return {
        'ordinal': original['ordinal'], 'exact_action_payload_sha256': original['exact_action_payload_sha256'],
        'source': original['source'], 'action_type': original['original_action']['action'],
        'continuity_state': original['continuity_state'],
        'retained_original_failure_present': original['retained_original_failure_present'],
        'retained_adverse_feedback_present': original['retained_adverse_feedback_present'],
        'retained_blocked_feedback_present': original['retained_blocked_feedback_present'],
        'original_review_steps': original['continuity_review_actions'],
        'coverage_state': coverage, 'declared_disposition_state': disposition,
        'selected_observation_count': count, 'declared_review_observation_count': len(declared),
        'retained_advisory_concerns': [c for c in human.CONCERNS if c in retained],
        'observations': observations, 'original_action_resolved': False,
        'execution_authorized': False,
    }


def _project(original, source_pin, index_pin, declarations, observations):
    indexed = {}
    seen = set()
    for row in observations:
        key = (row['packet_id'], row['original_ordinal'])
        require(key not in seen and 1 <= row['original_ordinal'] <= len(original['actions']),
                'Duplicate or unknown original action observation')
        seen.add(key)
        indexed.setdefault(row['original_ordinal'], []).append(row)
    rows = [_action(action, indexed.get(action['ordinal'], [])) for action in original['actions']]
    coverage = dict.fromkeys(COVERAGE, 0)
    coverage.update(Counter(r['coverage_state'] for r in rows))
    dispositions = dict.fromkeys(DECLARATION_STATES, 0)
    dispositions.update(Counter(r['declared_disposition_state'] for r in rows))
    require(sum(coverage.values()) == len(rows) == sum(dispositions.values())
            and sum(r['selected_observation_count'] for r in rows) == len(observations),
            'Original action and selected observation populations do not reconcile')
    return queue._digest({
        'format': FORMAT, 'registered_continuity_bundle_sha256': source_pin,
        'index_bytes_sha256': index_pin, 'original_action_count': len(rows),
        'packet_count': len(declarations), 'selected_observation_count': len(observations),
        'selected_original_action_count': len(rows) - coverage['not_selected'],
        'coverage_state_counts': coverage, 'declared_disposition_counts': dispositions,
        'unselected_original_failure_count': sum(r['coverage_state'] == 'not_selected'
                                                 and r['retained_original_failure_present'] for r in rows),
        'unselected_original_adverse_count': sum(r['coverage_state'] == 'not_selected'
                                                 and r['retained_adverse_feedback_present'] for r in rows),
        'packets': [{'packet_id': p['packet_id'], 'selected_count': len(p['ordinals']),
                     'custody_sha256': p['custody_sha256'],
                     'human_bundle_sha256': p['human_bundle_sha256']} for p in declarations],
        'actions': rows, 'semantic_advice_verified': False,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'representative_selection_verified': False, 'original_decisions_overridden': False,
        'resolved_original_action_count': 0, 'execution_authorized': False,
    }, 'advisory_reconciliation_sha256')


def _html(report):
    def label(value):
        return escape(value.replace('_', ' '))
    rows = []
    for row in report['actions']:
        cells = (str(row['ordinal']), label(row['action_type']), label(row['coverage_state']),
                 label(row['declared_disposition_state']),
                 'Yes' if row['retained_original_failure_present'] else 'No',
                 str(row['selected_observation_count']), str(row['declared_review_observation_count']))
        rows.append('<tr>' + ''.join('<td>' + c + '</td>' for c in cells) + '</tr>')
    counts = ''.join('<li>' + label(k) + ': ' + str(v) + '</li>'
                     for k, v in report['coverage_state_counts'].items())
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
        '<title>Private advisory reconciliation</title><style>'
        'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
        'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
        'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
        '</style></head><body><main><h1>Private advisory reconciliation</h1>'
        '<p>Complete original action population. Unselected actions remain open. Declared human '
        'review and overlapping observations do not constitute approval.</p><h2>Coverage</h2><ul>'
        + counts + '</ul><div class="scroll"><table><thead><tr><th>Original ordinal</th>'
        '<th>Review type</th><th>Coverage</th><th>Declared dispositions</th><th>Original failure</th>'
        '<th>Selected observations</th><th>Declared reviews</th></tr></thead><tbody>'
        + ''.join(rows) + '</tbody></table></div><p>Private ordinal categories are not anonymous. '
        'No external distribution or execution authorization.</p></main></body></html>\n').encode()


def _values(paths, pins, source, source_pin, index, index_pin, target=None):
    original = _original(paths, pins, source, source_pin, target)
    raw, declarations = _index(index, index_pin, source_pin)
    if target is not None:
        output.disjoint_outputs([target], [index])
    observations = []
    for row in declarations:
        selected, protected = _review_packet(original, source_pin, row, target)
        output.disjoint_outputs([index], protected)
        observations.extend(selected)
    report = _project(original, source_pin, index_pin, declarations, observations)
    json_raw, html = ws.json_bytes(report), _html(report)
    require(len(html) <= ws.MAX_JSON, 'Reconciliation HTML exceeds private byte budget')
    receipt = queue._digest({
        'format': BUNDLE, 'registered_continuity_bundle_sha256': source_pin,
        'index_bytes_sha256': index_pin,
        'advisory_reconciliation_sha256': report['advisory_reconciliation_sha256'],
        'files': {FILES[0]: collector.sha(json_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(_index(index, index_pin, source_pin)[0] == raw
            and _original(paths, pins, source, source_pin, target) == original,
            'Original reconciliation inputs changed')
    again = [obs for row in declarations
             for obs in _review_packet(original, source_pin, row, target)[0]]
    require(again == observations, 'Retained packet review changed during reconciliation')
    return (json_raw, html, ws.json_bytes(receipt)), receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private reconciliation required')
    return _values(*args)[1]


def _bundle(args, target, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent reconciliation preview pin required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive reconciliation directory')
    values, receipt = _values(*args, target=target)
    require(receipt[PIN] == expected, 'Original reconciliation preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved reconciliation differs from recomputation')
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
        parser.exit(2, 'Advisory reconciliation refused; inspect exact original custody and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
