"""Independently verify and compare an explicitly ordered status timeline.

This is a private local evidence projection, not a workflow scheduler, a
provider audit, a policy decision, or an authorization to execute.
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
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_status_continuity as continuity
from . import task_context_pilot_delivery_advisory_workbench_status as status
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_replay as replay
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-status-timeline-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-status-timeline.v1'
BUNDLE = 'openworkgraph.delivery-advisory-status-timeline-bundle.v1'
PIN = 'advisory_status_timeline_bundle_sha256'
REPORT_PIN = 'advisory_status_timeline_sha256'
FILES = ('timeline.json', 'timeline.html', 'timeline-receipt.json')
MAX_SNAPSHOTS = 12
MAX_INDEX = 256 * 1024
ARTIFACTS = ('portfolio_index', 'status_index', 'bundle')
ENTRY_KEYS = ('snapshot_id', *(key for name in ARTIFACTS
                               for key in (name, name + '_sha256')))
require = ab.require


def _path(value):
    return comparison._path(value)


def snapshot_entry(identifier, portfolio, portfolio_pin, index, index_pin,
                   bundle, bundle_pin):
    """Build a declaration, not a verification receipt."""
    require(comparison._member_id(identifier), 'Explicit snapshot identifier required')
    result = {'snapshot_id': identifier}
    for name, path, digest in zip(ARTIFACTS, (portfolio, index, bundle),
                                  (portfolio_pin, index_pin, bundle_pin)):
        require(ab.pin(digest), 'Independent snapshot artifact digest required')
        result[name] = str(_path(str(path)))
        result[name + '_sha256'] = digest
    return result


def _entries(rows):
    require(isinstance(rows, list) and 2 <= len(rows) <= MAX_SNAPSHOTS,
            'Explicit bounded population of at least two snapshots required')
    identifiers, bundles, pins = set(), set(), set()
    file_pins = {}
    paths = {}
    for row in rows:
        gate.exact(row, ENTRY_KEYS, 'retained timeline snapshot')
        identifier = row['snapshot_id']
        require(comparison._member_id(identifier)
                and identifier.casefold() not in identifiers,
                'Distinct snapshot identifiers required')
        identifiers.add(identifier.casefold())
        for name in ARTIFACTS:
            path, pin = _path(row[name]), row[name + '_sha256']
            require(ab.pin(pin), 'Independent snapshot artifact digest required')
            if name == 'bundle':
                require(path not in bundles and pin not in pins,
                        'Distinct verified status bundles required')
                bundles.add(path)
                pins.add(pin)
            else:
                require(path not in file_pins or file_pins[path] == pin,
                        'Reused immutable index path must retain its exact digest')
                file_pins[path] = pin
            require(path not in paths or paths[path] == name,
                    'Snapshot artifact roles cannot alias')
            paths[path] = name
    all_paths = sorted(paths)
    for position, path in enumerate(all_paths):
        output.disjoint_outputs([path], all_paths[position + 1:])
    return rows


def _tuple(row):
    return tuple(value for name in ARTIFACTS
                 for value in (_path(row[name]), row[name + '_sha256']))


def _index(path, digest, desk_pin):
    raw, value = intake._canonical_file(path, digest, MAX_INDEX)
    gate.exact(value, ('format', 'workbench_sha256', 'snapshots'),
               'advisory status timeline declaration')
    require(value['format'] == INDEX and value['workbench_sha256'] == desk_pin,
            'Timeline refers to another original workbench')
    return raw, _entries(value['snapshots'])


def _paths(rows):
    return list({_path(row[name]) for row in rows for name in ARTIFACTS})


def _read(common, row, target=None):
    snapshot = _tuple(row)
    if target is not None:
        # Reuse source-side protection checks, including response files,
        # original packet custody, review artifacts and all descriptors.
        status._values(*common, *snapshot[:4], target=target)
        output.disjoint_outputs([target], [snapshot[4]])
    return continuity._read(common, snapshot)


def _pairwise(reports, rows):
    return [continuity._project(left, right, before['bundle_sha256'],
                                after['bundle_sha256'])
            for left, right, before, after in zip(
                reports, reports[1:], rows, rows[1:])]


def _packet_series(reports, transitions):
    result = []
    for position, initial in enumerate(reports[0]['packets']):
        observations = [report['packets'][position] for report in reports]
        changes = [pair['packets'][position] for pair in transitions]
        selected = initial['workbench_selected']
        ever = set()
        previous = set()
        losses, returns, additions = [], [], []
        for number, row in enumerate(observations, 1):
            current = set(continuity._round_pins(row['retained_rounds']))
            if number > 1:
                losses.append(len(previous - current))
                returns.append(len((current - previous) & ever))
                additions.append(len(current - ever))
            ever.update(current)
            previous = current
        states = [row['portfolio_state'] for row in observations]
        chains = [row['chain_state'] for row in observations]
        series = [row['round_change'] for row in changes]
        result.append({
            'packet_number': initial['packet_number'],
            'item_count': initial['item_count'],
            'workbench_selected': selected,
            'portfolio_states': states,
            'chain_states': chains,
            'suggested_local_operations': [
                row['suggested_local_operation'] for row in observations],
            'declared_human_review_counts': [
                row['declared_human_review_count'] for row in observations],
            'retained_round_counts': [
                row['retained_intake_round_count'] for row in observations],
            'latest_declared_member_counts': [
                row['latest_declared_member_state_counts'] for row in observations],
            'adjacent_round_changes': series,
            'distinct_observed_round_pin_count': len(ever) if selected else None,
            'removed_round_observation_counts': losses if selected else None,
            'reappearing_round_observation_counts': returns if selected else None,
            'newly_observed_round_pin_counts': additions if selected else None,
            'portfolio_state_change_count': sum(
                a != b for a, b in zip(states, states[1:])),
            'chain_state_change_count': sum(
                a != b for a, b in zip(chains, chains[1:])),
            'declared_round_prefix_preserved': (
                not any(change in ('truncated', 'replaced') for change in series)
                if selected else None),
        })
    return result


def _projection(common, rows, reports, index_pin):
    require(len(rows) == len(reports) >= 2, 'Timeline population differs')
    transitions = _pairwise(reports, rows)
    first, last = reports[0], reports[-1]
    packet_series = _packet_series(reports, transitions)
    counts = dict.fromkeys(continuity.ROUND_CHANGES, 0)
    for pair in transitions:
        for key, amount in pair['round_change_counts'].items():
            counts[key] += amount
    require(sum(counts.values()) == len(packet_series) * len(transitions),
            'Timeline transition population differs')
    headers = []
    for number, (row, report) in enumerate(zip(rows, reports), 1):
        headers.append({
            'snapshot_number': number,
            'status_bundle_sha256': row['bundle_sha256'],
            'status_report_sha256': report[status.REPORT_PIN],
            'portfolio_sha256': report['portfolio_sha256'],
            'retained_round_observation_count': report['retained_intake_round_observation_count'],
            'action_state_counts': report['action_state_counts'],
            'suggested_local_operation_counts': report['suggested_local_operation_counts'],
        })
    adjacent = []
    for number, pair in enumerate(transitions, 1):
        adjacent.append({
            'before_snapshot_number': number,
            'after_snapshot_number': number + 1,
            'continuity_sha256': pair[continuity.PIN],
            'round_change_counts': pair['round_change_counts'],
            'retained_round_observation_delta': pair['retained_round_observation_delta'],
            'portfolio_state_changed_packet_count': pair['portfolio_state_changed_packet_count'],
            'chain_state_changed_packet_count': pair['chain_state_changed_packet_count'],
            'declared_round_prefix_preserved': pair['declared_round_prefix_preserved'],
        })
    end = continuity._project(first, last, rows[0]['bundle_sha256'],
                              rows[-1]['bundle_sha256'])
    return queue._digest({
        'format': FORMAT,
        'workbench_sha256': common[-1],
        'packet_plan_sha256': first['packet_plan_sha256'],
        'index_bytes_sha256': index_pin,
        'snapshot_count': len(rows),
        'packet_count': len(packet_series),
        'selected_packet_count': first['selected_packet_count'],
        'original_action_count': first['original_action_count'],
        'adjacent_transition_count': len(transitions),
        'adjacent_round_change_counts': counts,
        'end_to_end_round_change_counts': end['round_change_counts'],
        'end_to_end_continuity_sha256': end[continuity.PIN],
        'adjacent_prefix_preserved': all(pair['declared_round_prefix_preserved']
                                         for pair in transitions),
        'end_to_end_prefix_preserved': end['declared_round_prefix_preserved'],
        'retained_round_observation_delta': end['retained_round_observation_delta'],
        'action_state_count_delta': end['action_state_count_delta'],
        'snapshots': headers,
        'transitions': adjacent,
        'packets': packet_series,
        'chronology_independently_verified': False,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': (
            'Explicitly ordered retained local declarations only. Intermediate '
            'losses and reappearances remain visible even if the endpoints agree. '
            'Observed round pins are not provider attempts or proof of historical completeness.'),
    }, REPORT_PIN)


def _html(report):
    def cell(value, tag='td'):
        return '<' + tag + '>' + escape(str(value)) + '</' + tag + '>'

    def row(values, tag='td'):
        return '<tr>' + ''.join(cell(value, tag) for value in values) + '</tr>'

    def series(values):
        if values is None:
            return 'Not selected'
        return ' / '.join('Not declared' if value is None else str(value)
                          for value in values)

    head = ('Packet', 'Items', 'Rounds by snapshot', 'Adjacent declaration changes',
            'Removed per transition', 'Reappearing per transition',
            'Portfolio state by snapshot', 'Chain state by snapshot')
    rows = [row((p['packet_number'], p['item_count'],
                 series(p['retained_round_counts']),
                 series(p['adjacent_round_changes']),
                 series(p['removed_round_observation_counts']),
                 series(p['reappearing_round_observation_counts']),
                 series(p['portfolio_states']), series(p['chain_states'])))
            for p in report['packets']]
    transitions = [row((t['before_snapshot_number'], t['after_snapshot_number'],
                        t['retained_round_observation_delta'],
                        t['round_change_counts']['appended'],
                        t['round_change_counts']['truncated'],
                        t['round_change_counts']['replaced']))
                   for t in report['transitions']]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" '
            'content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>Private advisory status timeline</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
            'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
            'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
            '</style></head><body><main><h1>Private advisory status timeline</h1>'
            '<p>Caller-ordered local observations. No provider delivery, independent chronology '
            'or historical completeness is verified.</p><h2>Adjacent transitions</h2>'
            '<div class="scroll"><table><thead>'
            + row(('Before', 'After', 'Net round observations', 'Appended packets',
                   'Truncated packets', 'Replaced packets'), 'th')
            + '</thead><tbody>' + ''.join(transitions) + '</tbody></table></div>'
            '<h2>Packet observations</h2><div class="scroll"><table><thead>'
            + row(head, 'th') + '</thead><tbody>' + ''.join(rows)
            + '</tbody></table></div><p>No original action resolved. No execution authorized.'
            '</p></main></body></html>\n').encode('utf-8')


def _validated(common, rows, target=None):
    require(len(common) == 5 and ab.pin(common[-1]), 'Original workbench pin required')
    rows = _entries(rows)
    if target is not None:
        output.disjoint_outputs([target], _paths(rows))
    return [_read(common, row, target) for row in rows]


def _author_values(common, rows, target=None):
    reports = _validated(common, rows, target)
    value = {'format': INDEX, 'workbench_sha256': common[-1], 'snapshots': rows}
    raw = ws.json_bytes(value)
    require(len(raw) <= MAX_INDEX, 'Timeline index exceeds private byte budget')
    _projection(common, rows, reports, collector.sha(raw))
    require(_validated(common, rows, target) == reports,
            'Original snapshots changed during timeline authoring')
    return raw


def preview_index(common, rows, *, confirmed=False):
    require(confirmed is True, 'Explicit private timeline authoring required')
    return collector.sha(_author_values(common, rows))


def export_index(common, rows, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent timeline index preview required')
    raw = _author_values(common, rows, target)
    require(collector.sha(raw) == expected, 'Original timeline index preview changed')
    return intake._save(target, raw, _paths(rows), MAX_INDEX)


def verify_index(common, rows, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent timeline index pin required')
    raw = _author_values(common, rows, target)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, MAX_INDEX) == raw,
            'Saved timeline index differs from original declarations')
    return expected


@replay.unchanged_sources
def _verified_values(common, index, index_pin, target=None):
    """Return exact material and the source reports from the same recomputation."""
    raw, rows = _index(index, index_pin, common[-1])
    output.disjoint_outputs([index], _paths(rows))
    if target is not None:
        output.disjoint_outputs([target], [index])
    candidates = output.OutputTargets(index, *((target,) if target is not None else ()))
    reports = _validated(common, rows, candidates)
    report = _projection(common, rows, reports, index_pin)
    report_raw, html = ws.json_bytes(report), _html(report)
    require(len(report_raw) <= ws.MAX_JSON and len(html) <= ws.MAX_JSON,
            'Timeline report exceeds private byte budget')
    receipt = queue._digest({
        'format': BUNDLE,
        'workbench_sha256': common[-1],
        'index_bytes_sha256': index_pin,
        REPORT_PIN: report[REPORT_PIN],
        'files': {FILES[0]: collector.sha(report_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(_index(index, index_pin, common[-1])[0] == raw
            and _validated(common, rows, candidates) == reports,
            'Original timeline inputs changed during inspection')
    return (report_raw, html, ws.json_bytes(receipt)), receipt, report, reports


def _values(common, index, index_pin, target=None):
    return _verified_values(common, index, index_pin, target)[:2]


def preview(common, index, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private timeline inspection required')
    return _values(common, index, index_pin)[1]


def _bundle(common, index, index_pin, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent timeline bundle preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Timeline output cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive timeline directory')
    values, receipt = _values(common, index, index_pin, target)
    require(receipt[PIN] == expected, 'Original timeline preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)),
            'Saved timeline bundle differs from original recomputation')
    return receipt


def export(common, index, index_pin, destination, expected, *, confirmed=False):
    return _bundle(common, index, index_pin, destination, expected, False, confirmed)


def verify(common, index, index_pin, destination, expected, *, confirmed=False):
    return _bundle(common, index, index_pin, destination, expected, True, confirmed)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview-index', 'export-index', 'verify-index',
                 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name.endswith('-index'):
            p.add_argument('--snapshot', nargs=7, action='append', required=True,
                           help='ID and portfolio index, status index, bundle paths and pins')
            if name != 'preview-index':
                p.add_argument('--index', type=Path, required=True)
                p.add_argument('--index-sha256', required=True)
        else:
            p.add_argument('--index', type=Path, required=True)
            p.add_argument('--index-sha256', required=True)
            if name != 'preview':
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    try:
        if a.command.endswith('-index'):
            rows = [snapshot_entry(*entry) for entry in a.snapshot]
            if a.command == 'preview-index':
                digest = preview_index(common, rows, confirmed=True)
            else:
                operation = export_index if a.command == 'export-index' else verify_index
                digest = operation(common, rows, a.index, a.index_sha256, confirmed=True)
        elif a.command == 'preview':
            digest = preview(common, a.index, a.index_sha256, confirmed=True)[PIN]
        else:
            operation = export if a.command == 'export' else verify
            digest = operation(common, a.index, a.index_sha256, a.bundle,
                               a.bundle_sha256, confirmed=True)[PIN]
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Timeline refused; inspect original snapshots and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
