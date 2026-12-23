"""Plan complete matched attempt blocks, then export an approved original batch.

A block is one case and replicate across all three arms and every provider.
Only wholly missing blocks are proposed. A mixed or interrupted block is
reported, never repaired or retried. This is local operator scheduling, not
provider execution, a reservation mechanism, or proof of execution order.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_suite_batch as sb
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.task-context-batch-planner-spec.v1'
PLAN = 'openworkgraph.task-context-batch-planner-preview.v1'
RECEIPT = 'openworkgraph.task-context-batch-planner-export.v1'
FOLDS = ('development', 'holdout')
STATES = ('missing', 'completed', 'failed', 'timeout', 'interrupted')
BLOCKS = ('eligible', 'terminal', 'mixed_requires_review', 'interrupted_requires_review')
REASONS = ('selected', 'other_fold', 'already_terminal', 'mixed_requires_review',
           'interrupted_requires_review', 'block_exceeds_budget', 'batch_budget_exhausted')
EXPORT_FILES = ('preview.json', 'suite-batch.json', 'export-receipt.json',
                'returns-template.json', 'requests', 'planner-export.json')
require = ab.require


def specification(suite_pin, fold, max_blocks, max_provider_slots, max_request_bytes,
                  max_member_request_bytes):
    require(ab.pin(suite_pin) and fold in FOLDS
            and gate.integer(max_blocks, 1, batch.MAX_SLOTS // len(ab.ARMS))
            and gate.integer(max_provider_slots, 1, sb.MAX_TOTAL_SLOTS)
            and gate.integer(max_request_bytes, 1, sb.MAX_TOTAL_REQUEST_BYTES)
            and gate.integer(max_member_request_bytes, 1, batch.MAX_BATCH_BYTES),
            'Invalid explicit matched block scheduling limits')
    return {'format': SPEC, 'suite_sha256': suite_pin, 'fold': fold,
            'max_blocks': max_blocks, 'max_provider_slots': max_provider_slots,
            'max_request_bytes': max_request_bytes,
            'max_member_request_bytes': max_member_request_bytes}


def _validate(frozen, pin, spec):
    fields = ('fold', 'max_blocks', 'max_provider_slots', 'max_request_bytes',
              'max_member_request_bytes')
    gate.exact(spec, ('format', 'suite_sha256', *fields), 'matched block planning specification')
    require(ws.same_json(spec, specification(pin, *(spec[k] for k in fields))),
            'Batch planning specification differs from approved suite')
    size = len(frozen['members']) * len(ab.ARMS)
    require(spec['max_provider_slots'] >= size,
            'Provider slot budget cannot fit one complete matched block')


def _block_state(counts, expected):
    require(sum(counts.values()) == expected and set(counts) == set(STATES),
            'Incomplete original block population')
    if counts['interrupted']:
        return 'interrupted_requires_review'
    if counts['missing'] == expected:
        return 'eligible'
    if counts['missing'] == 0:
        return 'terminal'
    return 'mixed_requires_review'


def _inventory(roots, frozen, pin, *, source_inputs, options):
    status = sb.status(roots, frozen, pin, source_inputs=source_inputs,
                       options=options, confirmed=True)
    members = [m['member_id'] for m in frozen['members']]
    cases, request_sizes, orders = None, {}, {}
    for member in frozen['members']:
        mid = member['member_id']
        _, artifacts, inputs = ws.open_workspace(roots[mid], member['workspace_sha256'])
        plan = artifacts['plan']
        current = [(r['case_id'], r['fold']) for r in plan['cases']]
        if cases is None:
            cases = current
        require(current == cases, 'Matched case order changed')
        sizes, member_order = {}, {}
        for slot in plan['slots']:
            key = (slot['case_id'], slot['arm'], slot['replicate'])
            raw = inputs[slot['case_id']][slot['arm'] + '.request']
            require(collector.sha(raw) == slot['request_sha256'] and key not in sizes,
                    'Original prepared request or slot population changed')
            sizes[key] = len(raw)
            member_order[key] = slot['order']
        request_sizes[mid] = sizes
        orders[mid] = member_order
    matrix = {}
    for row in status['matrix']:
        key = (row['case_id'], row['arm'], row['replicate'])
        require(key not in matrix and [m['member_id'] for m in row['members']] == members,
                'Original matched status population changed')
        matrix[key] = row
    expected = {(cid, arm, replicate) for cid, _ in cases for arm in ab.ARMS
                for replicate in range(1, frozen['replicates'] + 1)}
    require(set(matrix) == expected
            and all(set(rows) == expected for rows in request_sizes.values()),
            'Original matched slot population incomplete')
    blocks = []
    for cid, fold in cases:
        for replicate in range(1, frozen['replicates'] + 1):
            keys = [(cid, arm, replicate) for arm in ab.ARMS]
            counts = dict.fromkeys(STATES, 0)
            sizes = {mid: sum(request_sizes[mid][key] for key in keys) for mid in members}
            for key in keys:
                for row in matrix[key]['members']:
                    require(row['status'] in STATES, 'Unknown original attempt status')
                    counts[row['status']] += 1
            state = _block_state(counts, len(members) * len(ab.ARMS))
            blocks.append({
                'case_id': cid, 'fold': fold, 'replicate': replicate,
                'state': state, 'dispositions': counts,
                'request_bytes_by_member': sizes,
                'request_bytes': sum(sizes.values()),
                'provider_slots': len(members) * len(ab.ARMS),
                # Preserve actual original tuple ordering in the eventual
                # original batch; block order is a local scheduling rule.
                'selection': [{'case_id': key[0], 'arm': key[1], 'replicate': key[2]}
                              for key in keys],
                'first_member_minimum_slot_order': min(orders[members[0]][key] for key in keys),
            })
    blocks.sort(key=lambda r: r['first_member_minimum_slot_order'])
    require(sb.status(roots, frozen, pin, source_inputs=source_inputs, options=options,
                      confirmed=True) == status, 'Matched attempt inventory changed during planning')
    return status, blocks, members


def _fits(spec, block, count, slots, total, members):
    return (count + 1 <= spec['max_blocks']
            and (count + 1) * len(ab.ARMS) <= batch.MAX_SLOTS
            and slots + block['provider_slots'] <= spec['max_provider_slots']
            and total + block['request_bytes'] <= spec['max_request_bytes']
            and all(members[mid] + size <= spec['max_member_request_bytes']
                    for mid, size in block['request_bytes_by_member'].items()))


def _select(spec, blocks, members):
    count = slots = total = 0
    sizes = dict.fromkeys(members, 0)
    rows, selected = [], []
    counts = dict.fromkeys(REASONS, 0)
    for block in blocks:
        state = block['state']
        if block['fold'] != spec['fold']:
            reason = 'other_fold'
        elif state != 'eligible':
            reason = 'already_terminal' if state == 'terminal' else state
        elif not _fits(spec, block, 0, 0, 0, dict.fromkeys(members, 0)):
            reason = 'block_exceeds_budget'
        elif not _fits(spec, block, count, slots, total, sizes):
            reason = 'batch_budget_exhausted'
        else:
            reason = 'selected'
            count += 1
            slots += block['provider_slots']
            total += block['request_bytes']
            for mid, size in block['request_bytes_by_member'].items():
                sizes[mid] += size
            selected.extend(block['selection'])
        counts[reason] += 1
        rows.append({**block, 'disposition': reason})
    require(sum(counts.values()) == len(blocks), 'Incomplete block disposition accounting')
    return rows, counts, selected, sizes, slots, total


def preview(roots, frozen, pin, spec, *, source_inputs=None, options=None, confirmed=False):
    """Read-only proposed next batch; all excluded blocks remain visible."""
    require(confirmed is True, 'Explicit private matched scheduling inspection required')
    _validate(frozen, pin, spec)
    status, blocks, members = _inventory(roots, frozen, pin, source_inputs=source_inputs, options=options)
    rows, counts, selected, sizes, slots, total = _select(spec, blocks, members)
    original_spec = None if not selected else {
        'format': sb.SPEC, 'suite_sha256': pin, 'selection': selected}
    body = {
        'format': PLAN, 'suite_sha256': pin, 'specification': spec,
        'original_status_sha256': status['status_sha256'],
        'original_member_statuses': status['members'],
        'original_matched_tuple_count': status['matched_tuple_count'],
        'blocks': rows, 'block_dispositions': counts,
        'selected_block_count': counts['selected'],
        'selected_provider_slot_count': slots, 'selected_request_bytes': total,
        'selected_request_bytes_by_member': sizes,
        'original_batch_specification': original_spec,
        'selection_order': 'first_original_member_minimum_slot_order',
        'selection_strategy': 'first_fit_whole_blocks_with_explicit_fold_and_budgets',
        'reservation_created': False, 'retry_performed': False,
        'execution_order_verified': False, 'provider_transmission_verified': False,
        'execution_authorized': False,
        'interpretation': 'Proposed complete blocks only. Existing terminal, mixed and interrupted blocks '
                          'are not retried. Missing local receipts do not prove requests were not sent. '
                          'Coordinate outstanding exports before approving another batch.',
    }
    result = {**body, 'batch_planner_preview_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _verify_preview(roots, frozen, pin, proposed, proposed_pin, *, source_inputs, options):
    require(isinstance(proposed, dict) and ab.pin(proposed_pin)
            and proposed.get('batch_planner_preview_sha256') == proposed_pin
            and ab.digest({k: v for k, v in proposed.items() if k != 'batch_planner_preview_sha256'})
            == proposed_pin, 'Planner preview or independent digest changed')
    expected = preview(roots, frozen, pin, proposed['specification'],
                       source_inputs=source_inputs, options=options, confirmed=True)
    require(ws.same_json(expected, proposed), 'Current attempt inventory or approved proposal changed')
    return expected


def _receipt(proposed, proposed_pin, plan, exported, template):
    body = {'format': RECEIPT, 'suite_sha256': proposed['suite_sha256'],
            'batch_planner_preview_sha256': proposed_pin,
            'suite_batch_sha256': plan['suite_batch_sha256'],
            'export_receipt_sha256': exported['export_receipt_sha256'],
            'returns_template_sha256': ab.digest(template),
            'selected_block_count': proposed['selected_block_count'],
            'planned_provider_slot_count': plan['planned_provider_slot_count'],
            'request_bytes': plan['total_request_bytes'],
            'reservation_created': False, 'provider_transmission_verified': False,
            'execution_authorized': False}
    return {**body, 'planner_export_sha256': ab.digest(body)}


def export(roots, frozen, pin, proposed, proposed_pin, destination, *,
           source_inputs=None, options=None, confirmed=False):
    """Export exact original suite batch and return template after approving preview."""
    require(confirmed is True, 'Explicit approval of complete matched request blocks required')
    _verify_preview(roots, frozen, pin, proposed, proposed_pin,
                    source_inputs=source_inputs, options=options)
    require(proposed['original_batch_specification'] is not None, 'No eligible proposed block to export')
    destination = Path(destination)
    ws.private_dir(destination.parent)
    output.disjoint_outputs([destination], list(roots.values()))
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive batch exchange directory')
    plan = sb.freeze(roots, frozen, pin, proposed['original_batch_specification'],
                     source_inputs=source_inputs, options=options, confirmed=True)
    require(plan['planned_provider_slot_count'] == proposed['selected_provider_slot_count']
            and plan['total_request_bytes'] == proposed['selected_request_bytes']
            and {m['member_id']: m['batch']['request_bytes'] for m in plan['members']}
            == proposed['selected_request_bytes_by_member'],
            'Original batch differs from proposed size accounting')
    _verify_preview(roots, frozen, pin, proposed, proposed_pin,
                    source_inputs=source_inputs, options=options)
    destination.mkdir(mode=0o700)
    pp = plan['suite_batch_sha256']
    exported = sb.export_requests(roots, frozen, pin, plan, pp, destination / 'requests',
                                  source_inputs=source_inputs, options=options, confirmed=True)
    template = sb.returns_template(plan, pp)
    result = _receipt(proposed, proposed_pin, plan, exported, template)
    for name, value in (('preview.json', proposed), ('suite-batch.json', plan),
                        ('export-receipt.json', exported), ('returns-template.json', template)):
        collector.save(destination / name, ws.json_bytes(value))
    _verify_preview(roots, frozen, pin, proposed, proposed_pin,
                    source_inputs=source_inputs, options=options)
    collector.save(destination / 'planner-export.json', ws.json_bytes(result))
    ws.exact_names(destination, EXPORT_FILES)
    return result


def _load(path):
    return collector.decode(batch._private_bytes(path, ws.MAX_JSON))


@replay.unchanged_sources
def _verify_export(roots, frozen, pin, directory, proposed_pin, export_pin, *,
                   member_verifier, source_inputs=None, options=None, confirmed=False):
    """Verify an existing exchange before import, including exact request files.

    Original suite batch rules allow only receipt imports from this batch
    since its baseline. This is not a historical verifier after other batches.
    """
    require(confirmed is True and ab.pin(export_pin), 'Explicit private exchange verification required')
    directory = ws.private_dir(directory)
    output.disjoint_outputs([directory], list(roots.values()))
    ws.exact_names(directory, EXPORT_FILES)
    proposed, plan = _load(directory / 'preview.json'), _load(directory / 'suite-batch.json')
    require(ab.pin(proposed_pin) and proposed['batch_planner_preview_sha256'] == proposed_pin
            and ab.digest({k: v for k, v in proposed.items() if k != 'batch_planner_preview_sha256'})
            == proposed_pin, 'Retained planner preview or independent digest changed')
    _validate(frozen, pin, proposed['specification'])
    pp = plan['suite_batch_sha256']
    members = sb._verify_plan(roots, frozen, pin, plan, pp, member_verifier=member_verifier,
                    source_inputs=source_inputs, options=options)
    def keys(rows):
        return {(r['case_id'], r['arm'], r['replicate']) for r in rows}
    require(keys(plan['specification']['selection']) == keys(proposed['original_batch_specification']['selection'])
            and plan['planned_provider_slot_count'] == proposed['selected_provider_slot_count']
            and plan['total_request_bytes'] == proposed['selected_request_bytes']
            and {m['member_id']: m['batch']['request_bytes'] for m in plan['members']}
            == proposed['selected_request_bytes_by_member'],
            'Original batch no longer matches approved proposal')
    request_root = ws.private_dir(directory / 'requests')
    ws.exact_names(request_root, members)
    receipts = []
    for mid, row in members.items():
        b = row['batch']
        _, slots, raw, _ = member_verifier(roots[mid], row['workspace_sha256'], b, b['batch_sha256'])
        batch._request_inventory(request_root / mid, raw)
        body = {'format': batch.RESULT, 'batch_sha256': b['batch_sha256'],
                'request_count': len(slots), 'request_inventory_sha256': ab.digest(b['slots']),
                'provider_transmission_verified': False, 'execution_authorized': False}
        receipts.append({'member_id': mid, **body, 'export_receipt_sha256': ab.digest(body)})
    body = {'format': sb.RESULT, 'suite_batch_sha256': pp, 'member_exports': receipts,
            'provider_transmission_verified': False, 'execution_authorized': False}
    exported = {**body, 'export_receipt_sha256': ab.digest(body)}
    template = sb.returns_template(plan, pp)
    result = _receipt(proposed, proposed_pin, plan, exported, template)
    require(ws.same_json(exported, _load(directory / 'export-receipt.json'))
            and ws.same_json(template, _load(directory / 'returns-template.json'))
            and result['planner_export_sha256'] == export_pin
            and ws.same_json(result, _load(directory / 'planner-export.json')),
            'Retained export artifacts or independent export digest changed')
    sb._verify_plan(roots, frozen, pin, plan, pp, member_verifier=member_verifier,
                    source_inputs=source_inputs, options=options)
    return result



def verify_export(roots, frozen, pin, directory, proposed_pin, export_pin, *,
                  source_inputs=None, options=None, confirmed=False):
    return _verify_export(roots, frozen, pin, directory, proposed_pin, export_pin,
                          member_verifier=batch._verify, source_inputs=source_inputs,
                          options=options, confirmed=confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--members', type=Path, required=True)
        p.add_argument('--suite', type=Path, required=True)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'preview':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--preview-sha256', required=True)
            p.add_argument('--exchange', type=Path, required=True)
        if name == 'export':
            p.add_argument('--preview', type=Path, required=True)
        if name == 'verify':
            p.add_argument('--export-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        frozen = _load(a.suite)
        roots, _, sources = suite._load_members(frozen['specification'], a.members)
        options, _ = source._local_checkers() if sources is not None else (None, None)
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        base = (roots, frozen, a.suite_sha256)
        protected = [a.members, a.suite]
        if a.command == 'preview':
            output.disjoint_outputs([a.output], [*protected, a.specification])
            ws.private_dir(a.output.parent)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive preview')
            result = preview(*base, _load(a.specification), **opts)
            collector.save(a.output, ws.json_bytes(result))
            pin = result['batch_planner_preview_sha256']
        elif a.command == 'export':
            output.disjoint_outputs([a.exchange], [*protected, a.preview])
            result = export(*base, _load(a.preview), a.preview_sha256, a.exchange, **opts)
            pin = result['planner_export_sha256']
        else:
            output.disjoint_outputs([a.exchange], protected)
            result = verify_export(*base, a.exchange, a.preview_sha256, a.export_sha256, **opts)
            pin = result['planner_export_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Matched batch planner refused; inspect original suite, attempt status and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
