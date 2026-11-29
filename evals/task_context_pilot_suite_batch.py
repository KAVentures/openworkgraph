"""Coordinate exact matched pilot attempt batches across declared providers.

The coordinator selects common case/arm/replicate tuples, maps them to each
provider's original frozen slots, and reuses the private per-workspace batch
exchange. No provider invocation, retries, or automatic business execution.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-suite-batch-spec.v1'
PLAN = 'openworkgraph.task-context-suite-batch-plan.v1'
RESULT = 'openworkgraph.task-context-suite-batch-result.v1'
MAX_TOTAL_SLOTS = 512
MAX_TOTAL_REQUEST_BYTES = 128 * 1024 * 1024
MAX_TOTAL_RETURN_BYTES = 128 * 1024 * 1024
require = ab.require


def _member_map(frozen):
    return {m['member_id']: m for m in frozen['members']}


def _key(slot):
    return slot['case_id'], slot['arm'], slot['replicate']


def _slots(artifacts):
    result = {_key(s): s for s in artifacts['plan']['slots']}
    require(len(result) == len(artifacts['plan']['slots']), 'Duplicate matched slot tuple')
    return result


def _selection(frozen, specification, first):
    gate.exact(specification, ('format', 'suite_sha256', 'selection'), 'suite batch specification')
    require(specification['format'] == SPEC and specification['suite_sha256'] == frozen['suite_sha256'],
            'Batch selection belongs to a different suite')
    rows = specification['selection']
    require(isinstance(rows, list) and 1 <= len(rows) <= batch.MAX_SLOTS
            and len(rows) * len(frozen['members']) <= MAX_TOTAL_SLOTS,
            'Invalid matched batch selection size')
    seen = set()
    for row in rows:
        gate.exact(row, ('case_id', 'arm', 'replicate'), 'matched selection row')
        require(ws.safe_case_id(row['case_id']) and row['arm'] in ab.ARMS
                and gate.integer(row['replicate'], 1, frozen['replicates']),
                'Invalid matched case, arm or replicate')
        key = _key(row)
        require(key in first and key not in seen, 'Unknown or duplicate matched slot tuple')
        seen.add(key)
    return [dict(zip(('case_id', 'arm', 'replicate'), key)) for key in first if key in seen]


def _projection(frozen, pin, specification, members):
    return {'format': PLAN, 'suite_sha256': pin, 'specification': specification,
            'members': members, 'member_count': len(members),
            'matched_tuple_count': len(specification['selection']),
            'planned_provider_slot_count': sum(m['batch']['slot_count'] for m in members),
            'total_request_bytes': sum(m['batch']['request_bytes'] for m in members),
            'evidence_scope': frozen['specification']['evidence_scope'],
            'matched_execution_verified': False, 'provider_transmission_verified': False,
            'execution_authorized': False}


def status(roots, frozen, pin, *, source_inputs=None, options=None, confirmed=False):
    """Read-only matched readiness matrix with every original tuple visible."""
    require(confirmed is True, 'Explicit local suite batch inspection required')
    suite.verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    members = _member_map(frozen)
    statuses = {mid: ws.status(roots[mid], m['workspace_sha256']) for mid, m in members.items()}
    maps = {mid: {_key(row): row for row in state['slots']} for mid, state in statuses.items()}
    first = next(iter(maps.values()))
    require(all(set(rows) == set(first) for rows in maps.values()),
            'Matched slot populations differ')
    matrix = []
    for key in first:
        rows = [{'member_id': mid, 'slot_id': rows[key]['slot_id'],
                 'status': rows[key]['status']} for mid, rows in maps.items()]
        matrix.append({'case_id': key[0], 'arm': key[1], 'replicate': key[2],
                       'members': rows,
                       'all_members_missing': all(r['status'] == 'missing' for r in rows),
                       'all_members_terminal': all(r['status'] in batch.capture.STATUSES for r in rows),
                       'mixed_dispositions': len({r['status'] for r in rows}) > 1})
    require(all(ws.status(roots[mid], m['workspace_sha256'])['status_sha256']
                == statuses[mid]['status_sha256'] for mid, m in members.items()),
            'Suite attempt inventory changed during inspection')
    body = {'format': RESULT, 'suite_sha256': pin,
            'members': [{'member_id': mid, 'status_sha256': state['status_sha256'],
                         'dispositions': state['dispositions']}
                        for mid, state in statuses.items()],
            'matched_tuple_count': len(matrix),
            'all_members_missing_count': sum(r['all_members_missing'] for r in matrix),
            'all_members_terminal_count': sum(r['all_members_terminal'] for r in matrix),
            'mixed_disposition_count': sum(r['mixed_dispositions'] for r in matrix),
            'matrix': matrix, 'execution_authorized': False,
            'business_outcomes_verified': False}
    result = {**body, 'status_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def freeze(roots, frozen, pin, specification, *, source_inputs=None, options=None, confirmed=False):
    require(confirmed is True, 'Explicit matched batch selection approval required')
    suite.verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    members = _member_map(frozen)
    opened = {mid: ws.open_workspace(roots[mid], m['workspace_sha256'])[1] for mid, m in members.items()}
    maps = {mid: _slots(artifacts) for mid, artifacts in opened.items()}
    first = next(iter(maps.values()))
    require(all(set(rows) == set(first) for rows in maps.values()), 'Matched slot populations differ')
    selection = _selection(frozen, specification, first)
    entries = []
    for mid, m in members.items():
        spec = {'format': batch.SPEC, 'workspace_sha256': m['workspace_sha256'],
                'slot_ids': [maps[mid][_key(row)]['slot_id'] for row in selection]}
        plan = batch.freeze(roots[mid], m['workspace_sha256'], spec, confirmed=True)
        entries.append({'member_id': mid, 'workspace_sha256': m['workspace_sha256'], 'batch': plan})
    normalized = {'format': SPEC, 'suite_sha256': pin, 'selection': selection}
    body = _projection(frozen, pin, normalized, entries)
    require(body['total_request_bytes'] <= MAX_TOTAL_REQUEST_BYTES, 'Suite request byte budget exceeded')
    for row in entries:
        mid, b = row['member_id'], row['batch']
        _, _, _, current = batch._verify(roots[mid], row['workspace_sha256'], b, b['batch_sha256'])
        require(batch._baseline(current) == b['baseline_inventory'],
                'Suite batch inventory changed during freeze')
    result = {**body, 'suite_batch_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _verify_plan(roots, frozen, pin, plan, plan_pin, *, member_verifier, source_inputs=None, options=None):
    suite.verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    require(isinstance(plan, dict) and ab.pin(plan_pin) and plan.get('suite_batch_sha256') == plan_pin
            and ab.digest({k: v for k, v in plan.items() if k != 'suite_batch_sha256'}) == plan_pin,
            'Suite batch plan or independent digest changed')
    members = _member_map(frozen)
    rows = plan['members']
    require(isinstance(rows, list) and len(rows) == len(members), 'Incomplete member batch population')
    maps = {}
    for mid, m in members.items():
        artifacts = ws.open_workspace(roots[mid], m['workspace_sha256'])[1]
        maps[mid] = _slots(artifacts)
    first = next(iter(maps.values()))
    require(all(set(rows) == set(first) for rows in maps.values()), 'Matched slot populations differ')
    selection = _selection(frozen, plan['specification'], first)
    indexed = {}
    for mid, row in zip(members, rows):
        gate.exact(row, ('member_id', 'workspace_sha256', 'batch'), 'suite member batch')
        require(row['member_id'] == mid and row['workspace_sha256'] == members[mid]['workspace_sha256'],
                'Member batch identity changed')
        b = row['batch']
        _, slots, _, _ = member_verifier(roots[mid], row['workspace_sha256'], b, b['batch_sha256'])
        require({_key(s) for s in slots} == {_key(s) for s in selection},
                'Member batch differs from matched tuple selection')
        indexed[mid] = row
    spec = {'format': SPEC, 'suite_sha256': pin, 'selection': selection}
    body = _projection(frozen, pin, spec, rows)
    require(body['total_request_bytes'] <= MAX_TOTAL_REQUEST_BYTES
            and ws.same_json(plan, {**body, 'suite_batch_sha256': ab.digest(body)}),
            'Suite batch does not reproduce from original members')
    return indexed


def verify(roots, frozen, pin, plan, plan_pin, *, source_inputs=None, options=None):
    return _verify_plan(roots, frozen, pin, plan, plan_pin, member_verifier=batch._verify,
                        source_inputs=source_inputs, options=options)


def export_requests(roots, frozen, pin, plan, plan_pin, destination, *,
                    source_inputs=None, options=None, confirmed=False):
    require(confirmed is True, 'Explicit local export approval for every member required')
    members = verify(roots, frozen, pin, plan, plan_pin, source_inputs=source_inputs, options=options)
    for mid, row in members.items():
        b = row['batch']
        _, _, _, current = batch._verify(roots[mid], row['workspace_sha256'], b, b['batch_sha256'])
        require(batch._baseline(current) == b['baseline_inventory'],
                'Do not export a suite batch again after receipt import')
    destination = Path(destination)
    ws.private_dir(destination.parent)
    output.disjoint_outputs([destination], list(roots.values()))
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive suite request directory')
    destination.mkdir(mode=0o700)
    receipts = []
    for mid, row in members.items():
        b = row['batch']
        receipt = batch.export_requests(roots[mid], row['workspace_sha256'], b, b['batch_sha256'],
                                        destination / mid, confirmed=True)
        receipts.append({'member_id': mid, **receipt})
    ws.exact_names(destination, members)
    verify(roots, frozen, pin, plan, plan_pin, source_inputs=source_inputs, options=options)
    body = {'format': RESULT, 'suite_batch_sha256': plan_pin, 'member_exports': receipts,
            'provider_transmission_verified': False, 'execution_authorized': False}
    return {**body, 'export_receipt_sha256': ab.digest(body)}


def returns_template(plan, plan_pin):
    require(isinstance(plan, dict) and ab.pin(plan_pin) and plan.get('suite_batch_sha256') == plan_pin
            and ab.digest({k: v for k, v in plan.items() if k != 'suite_batch_sha256'}) == plan_pin,
            'Exact independently retained suite batch required')
    return {row['member_id']: batch.returns_template(row['batch'], row['batch']['batch_sha256'])
            for row in plan['members']}


def _exchange_dirs(roots, members, requests, returns):
    request_root, return_root = ws.private_dir(requests), ws.private_dir(returns)
    output.disjoint_outputs([request_root, return_root], list(roots.values()))
    output.disjoint_outputs([request_root], [return_root])
    for root in (request_root, return_root):
        ws.exact_names(root, members)
        for mid in members:
            ws.private_dir(root / mid)
    return request_root, return_root


def _preflight(roots, frozen, pin, plan, plan_pin, requests, returns, declarations, declaration_pins,
               *, source_inputs, options):
    members = verify(roots, frozen, pin, plan, plan_pin, source_inputs=source_inputs, options=options)
    require(isinstance(declarations, dict) and set(declarations) == set(members)
            and isinstance(declaration_pins, dict) and set(declaration_pins) == set(members)
            and all(ab.pin(v) for v in declaration_pins.values()),
            'Exact return declaration and independent digest for every provider required')
    request_root, return_root = _exchange_dirs(roots, members, requests, returns)
    reports, total = [], 0
    for mid, row in members.items():
        b = row['batch']
        args = (roots[mid], row['workspace_sha256'], b, b['batch_sha256'],
                request_root / mid, return_root / mid, declarations[mid], declaration_pins[mid])
        report = batch.preflight(*args, confirmed=True)
        # Per-member preflight validates all files and limits. Bound the total
        # retained exchange without loading all providers' responses at once.
        for path in (return_root / mid).iterdir():
            total += path.stat().st_size
            require(total <= MAX_TOTAL_RETURN_BYTES, 'Suite response byte budget exceeded')
        reports.append({'member_id': mid, 'preflight': report})
    verify(roots, frozen, pin, plan, plan_pin, source_inputs=source_inputs, options=options)
    for row in reports:
        mid, report = row['member_id'], row['preflight']
        require(ws.status(roots[mid], members[mid]['workspace_sha256'])['external_inventory_sha256']
                == report['workspace_inventory_sha256'],
                'Member attempt inventory changed during suite preflight')
    return members, request_root, return_root, reports


def _result(plan, plan_pin, reports):
    totals = dict.fromkeys(('already_imported_exactly', 'ready_for_import', 'pending'), 0)
    for row in reports:
        for key in totals:
            totals[key] += row['preflight']['counts'][key]
    body = {'format': RESULT, 'suite_batch_sha256': plan_pin,
            'matched_tuple_count': plan['matched_tuple_count'],
            'member_preflights': reports, 'provider_slot_counts': totals,
            'provider_transmission_verified': False, 'matched_execution_verified': False,
            'business_outcomes_verified': False, 'execution_authorized': False}
    return {**body, 'suite_preflight_sha256': ab.digest(body)}


def preflight(roots, frozen, pin, plan, plan_pin, requests, returns, declarations, declaration_pins, *,
              source_inputs=None, options=None, confirmed=False):
    require(confirmed is True, 'Explicit local suite batch preflight required')
    _, _, _, reports = _preflight(roots, frozen, pin, plan, plan_pin, requests, returns,
                                   declarations, declaration_pins, source_inputs=source_inputs,
                                   options=options)
    result = _result(plan, plan_pin, reports)
    ws.json_bytes(result)
    return result


def import_returns(roots, frozen, pin, plan, plan_pin, requests, returns, declarations, declaration_pins,
                   expected_preflight_pin, *, source_inputs=None, options=None, confirmed=False):
    require(confirmed is True and ab.pin(expected_preflight_pin),
            'Explicit suite import and independently retained suite preflight required')
    members, request_root, return_root, reports = _preflight(
        roots, frozen, pin, plan, plan_pin, requests, returns, declarations, declaration_pins,
        source_inputs=source_inputs, options=options)
    before = _result(plan, plan_pin, reports)
    require(before['suite_preflight_sha256'] == expected_preflight_pin,
            'Suite preflight changed; inspect all member returns before importing')
    receipts = []
    for row in reports:
        mid, report = row['member_id'], row['preflight']
        member = members[mid]
        b = member['batch']
        receipt = batch.import_returns(
            roots[mid], member['workspace_sha256'], b, b['batch_sha256'],
            request_root / mid, return_root / mid, declarations[mid], declaration_pins[mid],
            report['preflight_sha256'], confirmed=True)
        receipts.append({'member_id': mid, **receipt})
    final = preflight(roots, frozen, pin, plan, plan_pin, requests, returns, declarations,
                      declaration_pins, source_inputs=source_inputs, options=options, confirmed=True)
    require(final['provider_slot_counts']['ready_for_import'] == 0,
            'Suite has terminal returns remaining unimported')
    body = {'format': RESULT, 'suite_batch_sha256': plan_pin,
            'suite_preflight_sha256': expected_preflight_pin,
            'final_suite_preflight_sha256': final['suite_preflight_sha256'],
            'member_imports': receipts, 'final_provider_slot_counts': final['provider_slot_counts'],
            'provider_transmission_verified': False, 'matched_execution_verified': False,
            'atomic_suite_import_verified': False, 'business_outcomes_verified': False,
            'execution_authorized': False}
    return {**body, 'suite_import_receipt_sha256': ab.digest(body)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('status', 'freeze', 'export', 'template', 'preflight', 'import'):
        p = sub.add_parser(name)
        p.add_argument('--members', type=Path, required=True)
        p.add_argument('--suite', type=Path, required=True)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--output', type=Path, required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
        elif name != 'status':
            p.add_argument('--suite-batch', type=Path, required=True)
            p.add_argument('--suite-batch-sha256', required=True)
        if name == 'export':
            p.add_argument('--receipt', type=Path, required=True)
        if name in ('preflight', 'import'):
            for flag in ('requests', 'returns', 'declarations', 'declaration-pins'):
                p.add_argument('--' + flag, type=Path, required=True)
        if name == 'import':
            p.add_argument('--suite-preflight-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        frozen = ws.load_json(a.suite)
        roots, _, sources = suite._load_members(frozen['specification'], a.members)
        options, _ = source._local_checkers() if sources is not None else (None, None)
        opts = {'source_inputs': sources, 'options': options, 'confirmed': True}
        protected = [a.members, a.suite]
        for field in ('specification', 'suite_batch', 'requests', 'returns', 'declarations', 'declaration_pins'):
            if hasattr(a, field):
                protected.append(getattr(a, field))
        output.disjoint_outputs([a.output], protected)
        require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive output')
        ws.private_dir(a.output.parent)
        base = (roots, frozen, a.suite_sha256)
        if a.command == 'status':
            result = status(*base, **opts)
            digest = result['status_sha256']
        elif a.command == 'freeze':
            result = freeze(*base, ws.load_json(a.specification), **opts)
            digest = result['suite_batch_sha256']
        else:
            plan = ws.load_json(a.suite_batch)
            base = (*base, plan, a.suite_batch_sha256)
            if a.command == 'export':
                output.disjoint_outputs([a.receipt], [a.output, *protected])
                require(not a.receipt.exists() and not a.receipt.is_symlink(), 'Use a new receipt file')
                ws.private_dir(a.receipt.parent)
                result = export_requests(*base, a.output, **opts)
                collector.save(a.receipt, ws.json_bytes(result))
                print(result['export_receipt_sha256'])
                return 0
            if a.command == 'template':
                verify(*base, source_inputs=sources, options=options)
                result = returns_template(plan, a.suite_batch_sha256)
                digest = ab.digest(result)
            else:
                args = (*base, a.requests, a.returns, ws.load_json(a.declarations),
                        ws.load_json(a.declaration_pins))
                if a.command == 'preflight':
                    result = preflight(*args, **opts)
                    digest = result['suite_preflight_sha256']
                else:
                    result = import_returns(*args, a.suite_preflight_sha256, **opts)
                    digest = result['suite_import_receipt_sha256']
        collector.save(a.output, ws.json_bytes(result))
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Suite batch refused or interrupted; inspect every member and exact retained returns.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
