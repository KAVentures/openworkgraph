"""Resume a verified local advisory operator workbench.

Report explicit retained artifacts, coverage and categorical next local
operations. The absence of a declared intake or review is not evidence
of provider failure, and no operation is automatically executed.
"""
import argparse
from collections import Counter
from html import escape
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_batch as prepared
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_history as history
from . import task_context_pilot_delivery_advisory_index_authoring as index_author
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_portfolio_progress as progress
from . import task_context_pilot_delivery_advisory_workbench as workbench
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_replay as replay
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-workbench-status-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-workbench-status.v1'
BUNDLE = 'openworkgraph.delivery-advisory-workbench-status-bundle.v1'
PIN = 'advisory_workbench_status_bundle_sha256'
REPORT_PIN = 'advisory_workbench_status_sha256'
FILES = ('status.json', 'status.html', 'status-receipt.json')
MAX_INDEX = 256 * 1024
NEXT = ('outside_workbench', 'prepare_original_packet_custody',
        'declare_local_intake_round', 'retain_additional_round',
        'inspect_retained_history', 'inspect_registered_review')
require = ab.require


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _counts(values, allowed):
    result = dict.fromkeys(allowed, 0)
    require(all(v in result for v in values), 'Unknown status category')
    result.update(Counter(values))
    return result


def _read_workbench(args, source, source_pin, target, target_pin):
    target = ws.private_dir(target)
    raw = batch._private_bytes(target / workbench.SPEC_FILE, workbench.MAX_SPEC)
    spec = collector.decode(raw)
    require(ws.json_bytes(spec) == raw, 'Original workbench selection must be canonical')
    receipt = workbench.verify(*args, source, source_pin, spec, target, target_pin, confirmed=True)
    require(batch._private_bytes(target / workbench.SPEC_FILE, workbench.MAX_SPEC) == raw,
            'Original workbench selection changed during inspection')
    return receipt, spec


def _index(path, pin, workbench_pin, receipt):
    raw, value = intake._canonical_file(path, pin, MAX_INDEX)
    gate.exact(value, ('format', 'workbench_sha256', 'packets'), 'workbench status declaration')
    require(value['format'] == SPEC and value['workbench_sha256'] == workbench_pin,
            'Status declaration refers to another original workbench')
    rows = value['packets']
    require(isinstance(rows, list) and len(rows) == receipt['selected_packet_count'],
            'Every selected workbench packet requires an explicit intake declaration')
    seen_round_paths, seen_round_pins = set(), set()
    for row, header in zip(rows, receipt['packets']):
        gate.exact(row, ('packet_number', 'rounds'), 'declared packet intake status')
        require(type(row['packet_number']) is int and row['packet_number'] == header['packet_number']
                and isinstance(row['rounds'], list) and len(row['rounds']) <= history.MAX_ROUNDS,
                'Original workbench packet or round population differs')
        if row['rounds']:
            index_author._population(row['rounds'], history.MAX_ROUNDS, 1, 'round_id',
                                    ('declaration_path', 'intake_bundle'),
                                    ('declaration_sha256', 'intake_bundle_sha256'),
                                    ('intake_bundle_sha256',))
            for round_row in row['rounds']:
                paths = {comparison._path(round_row[k]) for k in ('declaration_path', 'intake_bundle')}
                digest = round_row['intake_bundle_sha256']
                require(not paths.intersection(seen_round_paths) and digest not in seen_round_pins,
                        'A retained round cannot be assigned to multiple workbench packets')
                seen_round_paths.update(paths)
                seen_round_pins.add(digest)
    return raw, rows


def _template(receipt, pin):
    require(receipt[workbench.PIN] == pin and ab.pin(pin),
            'Independent workbench receipt required')
    return {'format': SPEC, 'workbench_sha256': pin,
            'packets': [{'packet_number': row['packet_number'], 'rounds': []}
                        for row in receipt['packets']]}


def prepare_index(args, source, source_pin, desk, desk_pin, target, *, confirmed=False):
    require(confirmed is True, 'Explicit private workbench status declaration required')
    receipt, _ = _read_workbench(args, source, source_pin, desk, desk_pin)
    return intake._save(target, ws.json_bytes(_template(receipt, desk_pin)),
                        [source, desk, args[2], args[4]], MAX_INDEX)


def _rounds(packet_args, rows, target):
    packet, packet_pin, roster, roster_pin = packet_args
    original = intake._roster(*packet_args)
    protected = [packet, roster]
    result = []
    comparison_pins = set()
    for number, row in enumerate(rows, 1):
        declaration = comparison._path(row['declaration_path'])
        bundle = comparison._path(row['intake_bundle'])
        receipt, paths = intake._bundle((*packet_args, declaration, row['declaration_sha256']),
                                        bundle, row['intake_bundle_sha256'], True, True)
        require(receipt['round_id'] == row['round_id']
                and receipt['comparison_bundle_sha256'] not in comparison_pins,
                'Retained local round identifier or distinct comparison differs')
        comparison_pins.add(receipt['comparison_bundle_sha256'])
        _, declared, _ = intake._declaration(declaration, row['declaration_sha256'],
                                             packet_pin, roster_pin, original[3])
        states = [member['state'] for member in declared['members']]
        counts = _counts(states, comparison.STATES)
        require(counts == receipt['member_state_counts']
                and sum(counts.values()) == len(original[3]),
                'Retained round member population differs')
        result.append({
            'round_number': number, 'member_state_counts': counts,
            'member_states': states, 'declared_complete_return_population': counts['returned'] == len(states),
            'intake_bundle_sha256': receipt[intake.PIN],
            'comparison_bundle_sha256': receipt['comparison_bundle_sha256'],
        })
        protected.extend([bundle, *paths])
    require(intake._roster(*packet_args) == original,
            'Original fixed roster changed during inspection')
    if target is not None:
        output.disjoint_outputs([target], protected)
    return result, protected


def _next(selected, state, rounds):
    if not selected:
        return NEXT[0]
    if state == 'not_exported_declared':
        return NEXT[1]
    if state == 'review_registered':
        return NEXT[5]
    if not rounds:
        return NEXT[2]
    if len(rounds) == 1:
        return NEXT[3]
    return NEXT[4]


def _project(base, desk_receipt, declared, packet_rounds, index_pin, desk_pin):
    original, plan, _, _, rows, report, _ = base
    selected = {h['packet_number']: h for h in desk_receipt['packets']}
    statuses = {r['packet_number']: r for r in declared}
    require(set(selected) == set(statuses) == set(packet_rounds),
            'Original selected workbench packet population differs')
    result = []
    for row, packet in zip(rows, report['packets']):
        n = row['packet_number']
        require(type(n) is int and n == packet['packet_number'], 'Original packet correspondence differs')
        header = selected.get(n)
        rounds = packet_rounds.get(n, [])
        if header is not None:
            require(header['custody_sha256'] == packet['custody_sha256']
                    and header['packet_sha256'] == packet['packet_sha256']
                    and header['item_count'] == packet['item_count'],
                    'Original workbench custody differs from current portfolio')
        stage = _next(header is not None, packet['state'], rounds)
        latest = rounds[-1]['member_state_counts'] if rounds else None
        result.append({
            'packet_number': n, 'item_count': packet['item_count'],
            'workbench_selected': header is not None,
            'portfolio_state': packet['state'], 'chain_state': packet['chain_state'],
            'declared_human_review_count': packet['declared_review_count'],
            'retained_intake_round_count': len(rounds) if header is not None else None,
            'latest_declared_member_state_counts': latest,
            'retained_rounds': rounds, 'suggested_local_operation': stage,
            'prompt_bytes': header['prompt_bytes'] if header else None,
            'provider_delivery_verified': False, 'execution_authorized': False,
        })
    counts = _counts([r['suggested_local_operation'] for r in result], NEXT)
    require(sum(counts.values()) == plan['packet_count']
            and sum(r['item_count'] for r in result if r['workbench_selected'])
            == desk_receipt['selected_action_count'],
            'Workbench status population differs')
    return queue._digest({
        'format': FORMAT, 'workbench_sha256': desk_pin,
        'packet_plan_sha256': report['packet_plan_sha256'],
        'portfolio_sha256': report['advisory_portfolio_sha256'],
        'status_index_bytes_sha256': index_pin, 'original_action_count': len(original['actions']),
        'packet_count': len(result), 'selected_packet_count': len(selected),
        'outside_plan_action_count': report['action_state_counts']['outside_plan'],
        'action_state_counts': report['action_state_counts'],
        'suggested_local_operation_counts': counts,
        'retained_intake_round_observation_count': sum(
            r['retained_intake_round_count'] or 0 for r in result),
        'packets': result, 'historical_completeness_verified': False,
        'provider_delivery_verified': False, 'semantic_advice_verified': False,
        'external_distribution_authorized': False, 'resolved_original_action_count': 0,
        'execution_authorized': False,
        'interpretation': 'Suggested local operations are deterministic custody categories, not priorities. '
                          'Absent declared rounds do not establish failed delivery; registered reviews may '
                          'have been prepared through a different valid path. All actions remain unresolved.',
    }, REPORT_PIN)


def _html(report):
    def label(value):
        return value.replace('_', ' ') if value is not None else 'Not declared'
    def row(values, tag='td'):
        return '<tr>' + ''.join('<' + tag + '>' + escape(str(v)) + '</' + tag + '>' for v in values) + '</tr>'
    headers = ('Packet', 'Items', 'In workbench', 'Current portfolio', 'Retained local rounds',
               'Latest returned', 'Latest missing', 'Latest failed', 'Declared reviews', 'Next local operation')
    rows = []
    for packet in report['packets']:
        counts = packet['latest_declared_member_state_counts']
        rows.append(row((packet['packet_number'], packet['item_count'],
                         'Yes' if packet['workbench_selected'] else 'No', label(packet['portfolio_state']),
                         packet['retained_intake_round_count'] if packet['retained_intake_round_count'] is not None
                         else 'Not selected',
                         counts['returned'] if counts is not None else 'Not declared',
                         counts['not_received'] if counts is not None else 'Not declared',
                         counts['declared_failed'] if counts is not None else 'Not declared',
                         packet['declared_human_review_count'], label(packet['suggested_local_operation']))))
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>Private operator workbench status</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
            'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
            'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
            '</style></head><body><main><h1>Private operator workbench status</h1>'
            '<p>Local retained declarations only. Missing data does not establish provider failure. '
            'These operations are not priorities, approvals or instructions to execute.</p>'
            '<div class="scroll"><table><thead>' + row(headers, 'th') + '</thead><tbody>'
            + ''.join(rows) + '</tbody></table></div>'
            '<p>No original action resolved. No provider delivery verified.</p></main></body></html>\n').encode()


@replay.unchanged_sources
def _values(args, source, source_pin, desk, desk_pin, portfolio_index, portfolio_pin,
            status_index, status_pin, target=None):
    receipt, spec = _read_workbench(args, source, source_pin, desk, desk_pin)
    raw, declared = _index(status_index, status_pin, desk_pin, receipt)
    base = progress._base(args, portfolio_index, portfolio_pin, target)
    require(base[5]['packet_plan_sha256'] == receipt['packet_plan_sha256'],
            'Workbench and current portfolio plan differ')
    protected = [source, desk, status_index, *base[-1]]
    packet_rounds = {}
    for header, row in zip(receipt['packets'], declared):
        packet = Path(source) / header['original_relative_directory'] / advisory.FILES[0]
        roster = Path(desk) / header['workbench_relative_directory'] / workbench.ROSTER
        packet_args = (packet, header['packet_sha256'], roster, header['roster_bytes_sha256'])
        rounds, paths = _rounds(packet_args, row['rounds'], target)
        output.disjoint_outputs([status_index], paths)
        packet_rounds[row['packet_number']] = rounds
        protected.extend(paths)
    if target is not None:
        output.disjoint_outputs([target], protected)
    report = _project(base, receipt, declared, packet_rounds, status_pin, desk_pin)
    report_raw, html = ws.json_bytes(report), _html(report)
    require(len(html) <= ws.MAX_JSON, 'Workbench status HTML exceeds private byte budget')
    result = queue._digest({
        'format': BUNDLE, 'workbench_sha256': desk_pin,
        'portfolio_index_bytes_sha256': portfolio_pin, 'status_index_bytes_sha256': status_pin,
        REPORT_PIN: report[REPORT_PIN], 'files': {FILES[0]: collector.sha(report_raw),
                                               FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(_read_workbench(args, source, source_pin, desk, desk_pin) == (receipt, spec)
            and _index(status_index, status_pin, desk_pin, receipt)[0] == raw
            and progress._base(args, portfolio_index, portfolio_pin, target)[:6] == base[:6],
            'Original workbench status inputs changed during inspection')
    for header, row in zip(receipt['packets'], declared):
        packet = Path(source) / header['original_relative_directory'] / advisory.FILES[0]
        roster = Path(desk) / header['workbench_relative_directory'] / workbench.ROSTER
        args2 = (packet, header['packet_sha256'], roster, header['roster_bytes_sha256'])
        require(_rounds(args2, row['rounds'], target)[0] == packet_rounds[row['packet_number']],
                'Original retained local intake changed during inspection')
    return (report_raw, html, ws.json_bytes(result)), result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private workbench status inspection required')
    return _values(*args)[1]


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent status preview digest required')
    target = Path(destination)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive workbench status directory')
    values, receipt = _values(*args, target=target)
    require(receipt[PIN] == expected, 'Original workbench status preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)),
            'Saved workbench status differs from original recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare-index', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        flags = ('source', 'plan', 'batch', 'workbench')
        if name != 'prepare-index':
            flags += ('portfolio-index', 'status-index')
        for flag in flags:
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'prepare-index':
            p.add_argument('--output', type=Path, required=True)
        elif name != 'preview':
            p.add_argument('--bundle', type=Path, required=True)
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256, a.plan, a.plan_sha256),
              a.batch, a.batch_sha256, a.workbench, a.workbench_sha256)
    try:
        if a.command == 'prepare-index':
            digest = prepare_index(*common, a.output, confirmed=True)
        else:
            args = (*common, a.portfolio_index, a.portfolio_index_sha256,
                    a.status_index, a.status_index_sha256)
            if a.command == 'preview':
                receipt = preview(*args, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                receipt = operation(*args, a.bundle, a.bundle_sha256, confirmed=True)
            digest = receipt[PIN]
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Workbench status refused; inspect exact batch, portfolio and declared intake artifacts.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
