"""Private bounded batch exchange for customer-operated task-context pilots.

Export exact prepared requests for explicitly selected missing slots. Import
declared returns only after validating the whole exchange and original receipt
inventory. No provider invocation, retries, or business execution authority.
"""
import argparse
from collections import Counter
import os
from pathlib import Path
import stat

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_external_capture as capture
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as review

SPEC = 'openworkgraph.task-context-batch-spec.v1'
PLAN = 'openworkgraph.task-context-batch-plan.v1'
RETURNS = 'openworkgraph.task-context-batch-returns.v1'
RESULT = 'openworkgraph.task-context-batch-import.v1'
MAX_SLOTS = 128
MAX_BATCH_BYTES = 64 * 1024 * 1024
DISPOSITIONS = ('pending', *capture.STATUSES)
require = ab.require


def _context(root, workspace_pin):
    manifest, artifacts, inputs = ws.open_workspace(root, workspace_pin)
    plan, plan_pin, profile, profile_pin, runs = ws._external_args(root, artifacts)
    current = capture.inventory(plan, plan_pin, profile, profile_pin, runs)
    return manifest, artifacts, inputs, current


def _baseline(current):
    return {'receipts': [{'slot_id': r['slot_id'], 'receipt_sha256': r['receipt_sha256']}
                         for r in current['receipts']],
            'interrupted_slot_ids': list(current['interrupted'])}


def _request(slot, inputs):
    raw = inputs[slot['case_id']][slot['arm'] + '.request']
    require(collector.sha(raw) == slot['request_sha256'], 'Frozen request changed')
    return raw


def _selected(specification, workspace_pin, plan, inputs):
    gate.exact(specification, ('format', 'workspace_sha256', 'slot_ids'), 'batch specification')
    require(specification['format'] == SPEC and specification['workspace_sha256'] == workspace_pin,
            'Batch specification belongs to a different workspace')
    ids = specification['slot_ids']
    require(isinstance(ids, list) and 1 <= len(ids) <= MAX_SLOTS
            and all(ab.pin(sid) for sid in ids) and len(ids) == len(set(ids)),
            'Select one to 128 distinct exact planned slots')
    slots = [slot for slot in plan['slots'] if slot['slot_id'] in set(ids)]
    require(len(slots) == len(ids), 'Unknown planned slot')
    raw = {s['slot_id']: _request(s, inputs) for s in slots}
    require(sum(len(r) for r in raw.values()) <= MAX_BATCH_BYTES,
            'Batch request byte budget exceeded')
    return slots, raw


def _body(manifest, specification, slots, raw, baseline):
    return {
        'format': PLAN, 'workspace_sha256': manifest['workspace_sha256'],
        'plan_sha256': manifest['plan_sha256'], 'profile_sha256': manifest['profile_sha256'],
        'request_encoding': manifest['request_encoding'],
        'specification': {'format': SPEC, 'workspace_sha256': manifest['workspace_sha256'],
                          'slot_ids': [s['slot_id'] for s in slots]},
        'baseline_inventory': baseline,
        'baseline_inventory_sha256': ab.digest(baseline),
        'slots': [{'slot_id': s['slot_id'], 'case_id': s['case_id'], 'arm': s['arm'],
                   'replicate': s['replicate'], 'order': s['order'],
                   'request_sha256': s['request_sha256'], 'request_bytes': len(raw[s['slot_id']])}
                  for s in slots],
        'slot_count': len(slots), 'request_bytes': sum(map(len, raw.values())),
        'provider_transmission_verified': False, 'execution_order_verified': False,
        'execution_authorized': False,
    }


def freeze(root, workspace_pin, specification, *, confirmed=False):
    require(confirmed is True, 'Explicit local batch selection approval required')
    manifest, artifacts, inputs, current = _context(root, workspace_pin)
    slots, raw = _selected(specification, workspace_pin, artifacts['plan'], inputs)
    baseline = _baseline(current)
    occupied = {r['slot_id'] for r in baseline['receipts']} | set(baseline['interrupted_slot_ids'])
    require(not occupied.intersection(raw), 'Batch must contain only previously missing slots')
    body = _body(manifest, specification, slots, raw, baseline)
    require(capture.inventory(*ws._external_args(root, artifacts)) == current,
            'Attempt inventory changed during batch preparation')
    result = {**body, 'batch_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _verify_baseline(baseline, plan, selected):
    gate.exact(baseline, ('receipts', 'interrupted_slot_ids'), 'baseline inventory')
    ids = {s['slot_id'] for s in plan['slots']}
    receipts, interrupted = baseline['receipts'], baseline['interrupted_slot_ids']
    require(isinstance(receipts, list) and isinstance(interrupted, list)
            and len(receipts) + len(interrupted) <= len(ids), 'Invalid baseline inventory size')
    seen = set()
    for row in receipts:
        gate.exact(row, ('slot_id', 'receipt_sha256'), 'baseline receipt')
        sid = row['slot_id']
        require(ab.pin(sid) and sid in ids and sid not in seen and ab.pin(row['receipt_sha256']),
                'Invalid or duplicate baseline receipt')
        seen.add(sid)
    for sid in interrupted:
        require(ab.pin(sid) and sid in ids and sid not in seen,
                'Invalid or duplicate baseline interruption')
        seen.add(sid)
    require(not seen.intersection(selected), 'Batch selection overlaps baseline inventory')


def _verify_plan(root, workspace_pin, frozen, pin):
    require(isinstance(frozen, dict) and ab.pin(pin) and frozen.get('batch_sha256') == pin
            and ab.digest({k: v for k, v in frozen.items() if k != 'batch_sha256'}) == pin,
            'Batch plan or independently retained digest changed')
    manifest, artifacts, inputs, current = _context(root, workspace_pin)
    slots, raw = _selected(frozen['specification'], workspace_pin, artifacts['plan'], inputs)
    baseline = frozen['baseline_inventory']
    _verify_baseline(baseline, artifacts['plan'], raw)
    body = _body(manifest, frozen['specification'], slots, raw, baseline)
    require(ws.same_json(frozen, {**body, 'batch_sha256': ab.digest(body)}),
            'Batch no longer reproduces from frozen workspace inputs')
    return artifacts, slots, raw, current


def _verify(root, workspace_pin, frozen, pin):
    artifacts, slots, raw, current = _verify_plan(root, workspace_pin, frozen, pin)
    baseline = frozen['baseline_inventory']
    old = {r['slot_id']: r['receipt_sha256'] for r in baseline['receipts']}
    now = {r['slot_id']: r['receipt_sha256'] for r in current['receipts']}
    require(all(now.get(sid) == receipt for sid, receipt in old.items())
            and set(now) - set(old) <= set(raw)
            and current['interrupted'] == baseline['interrupted_slot_ids'],
            'Baseline receipt changed, unrelated attempt added, or interrupted import detected')
    return artifacts, slots, raw, current


def _private_bytes(path, limit):
    path = Path(path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and info.st_nlink == 1
            and (os.name != 'posix' or info.st_mode & 0o077 == 0),
            'Expected private regular file without symbolic or hard links')
    raw = collector.load(path, limit)
    after = path.lstat()
    require((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode, info.st_nlink)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode, after.st_nlink),
            'Exchange file changed while reading')
    return raw


def _request_inventory(directory, raw):
    directory = ws.private_dir(directory)
    ws.exact_names(directory, [sid + '.request' for sid in raw])
    for sid, expected in raw.items():
        require(_private_bytes(directory / (sid + '.request'), collector.MAX_REQUEST) == expected,
                'Exported request bytes differ from frozen slot')


def export_requests(root, workspace_pin, frozen, pin, destination, *, confirmed=False):
    require(confirmed is True, 'Inspect and approve exact batch requests before local export')
    artifacts, slots, raw, current = _verify(root, workspace_pin, frozen, pin)
    require(_baseline(current) == frozen['baseline_inventory'],
            'Do not export again after any batch receipt was imported')
    dest = Path(destination)
    ws.private_dir(dest.parent)
    review.disjoint_outputs([dest], [root])
    require(not dest.exists() and not dest.is_symlink(), 'Use a new exclusive request directory')
    dest.mkdir(mode=0o700)
    for sid, data in raw.items():
        collector.save(dest / (sid + '.request'), data)
    _request_inventory(dest, raw)
    require(capture.inventory(*ws._external_args(root, artifacts)) == current,
            'Attempt inventory changed during batch export')
    body = {'format': RESULT, 'batch_sha256': pin, 'request_count': len(slots),
            'request_inventory_sha256': ab.digest(frozen['slots']),
            'provider_transmission_verified': False, 'execution_authorized': False}
    return {**body, 'export_receipt_sha256': ab.digest(body)}


def returns_template(frozen, pin):
    require(isinstance(frozen, dict) and ab.pin(pin) and frozen.get('batch_sha256') == pin
            and ab.digest({k: v for k, v in frozen.items() if k != 'batch_sha256'}) == pin,
            'Exact independently retained batch plan required')
    return {'format': RETURNS, 'batch_sha256': pin,
            'rows': [{'slot_id': s['slot_id'], 'status': 'pending',
                      'elapsed_ms': None, 'response_sha256': None}
                     for s in frozen['slots']]}


def _read_returns(frozen, pin, declaration, declaration_pin, directory, artifacts, raw):
    gate.exact(declaration, ('format', 'batch_sha256', 'rows'), 'batch return declaration')
    require(ab.pin(declaration_pin) and ab.digest(declaration) == declaration_pin
            and declaration['format'] == RETURNS and declaration['batch_sha256'] == pin,
            'Batch return declaration or independently retained digest changed')
    expected = [s['slot_id'] for s in frozen['slots']]
    rows = declaration['rows']
    require(isinstance(rows, list) and len(rows) == len(expected),
            'Declare every selected slot explicitly')
    indexed, files = {}, []
    for row in rows:
        gate.exact(row, ('slot_id', 'status', 'elapsed_ms', 'response_sha256'), 'returned attempt')
        sid, status = row['slot_id'], row['status']
        require(ab.pin(sid) and sid in raw and sid not in indexed and status in DISPOSITIONS,
                'Invalid or duplicate returned slot')
        elapsed, response = row['elapsed_ms'], row['response_sha256']
        require(elapsed is None or gate.integer(elapsed, 0, 10**9), 'Invalid elapsed time')
        require(response is None or ab.pin(response), 'Invalid exact response digest')
        require(status != 'pending' or (elapsed is None and response is None),
                'Pending slot cannot declare an attempt')
        require(status != 'completed' or response is not None, 'Completed slot requires response bytes')
        if response is not None:
            files.append(sid + '.response')
        indexed[sid] = row
    require(set(indexed) == set(expected), 'Returned slot population changed')
    directory = ws.private_dir(directory)
    ws.exact_names(directory, files)
    data, total = {}, 0
    plan, profile = artifacts['plan'], artifacts['profile']
    slots = {s['slot_id']: s for s in plan['slots']}
    receipts = {}
    for sid in expected:
        row = indexed[sid]
        if row['status'] == 'pending':
            continue
        response = None
        if row['response_sha256'] is not None:
            response = _private_bytes(directory / (sid + '.response'), collector.MAX_REPLY)
            require(collector.sha(response) == row['response_sha256'], 'Returned response bytes changed')
            total += len(response)
            require(total <= MAX_BATCH_BYTES, 'Batch response byte budget exceeded')
        output = capture.validate_outcome(row['status'], row['elapsed_ms'], response,
                                          profile['profile']['artifact_format'],
                                          plan['settings']['model_id'])
        require(output is None or len(output) <= collector.MAX_REPLY, 'Output exceeds bound')
        receipts[sid] = capture.receipt_for(plan, plan['plan_sha256'], slots[sid], profile,
                                           profile['profile_sha256'], row['status'],
                                           row['elapsed_ms'], raw[sid], response, output)
        data[sid] = response
    return indexed, data, receipts


def _preflight(root, workspace_pin, frozen, pin, requests, returns, declaration, declaration_pin):
    review.disjoint_outputs([requests, returns], [root])
    review.disjoint_outputs([requests], [returns])
    artifacts, slots, raw, current = _verify(root, workspace_pin, frozen, pin)
    _request_inventory(requests, raw)
    indexed, responses, expected = _read_returns(frozen, pin, declaration, declaration_pin,
                                                  returns, artifacts, raw)
    baseline_ids = {r['slot_id'] for r in frozen['baseline_inventory']['receipts']}
    existing = {r['slot_id']: r for r in current['receipts'] if r['slot_id'] not in baseline_ids}
    require(all(sid in expected and ws.same_json(expected[sid], receipt)
                for sid, receipt in existing.items()),
            'Existing batch receipt differs from exact returned declaration')
    return artifacts, slots, raw, current, indexed, responses, expected, existing


def _projection(frozen, pin, declaration_pin, indexed, expected, existing, current):
    rows = [{'slot_id': s['slot_id'], 'declared_status': indexed[s['slot_id']]['status'],
             'receipt_sha256': expected[s['slot_id']]['receipt_sha256'] if s['slot_id'] in expected else None,
             'state': 'already_imported_exactly' if s['slot_id'] in existing else
                      'ready_for_import' if s['slot_id'] in expected else 'pending'}
            for s in frozen['slots']]
    counts = dict.fromkeys(('already_imported_exactly', 'ready_for_import', 'pending'), 0)
    counts.update(Counter(row['state'] for row in rows))
    body = {'format': RESULT, 'batch_sha256': pin, 'returns_sha256': declaration_pin,
            'workspace_inventory_sha256': ab.digest(current), 'rows': rows, 'counts': counts,
            'provider_transmission_verified': False, 'execution_order_verified': False,
            'business_outcomes_verified': False, 'execution_authorized': False}
    return {**body, 'preflight_sha256': ab.digest(body)}


def preflight(root, workspace_pin, frozen, pin, requests, returns, declaration, declaration_pin, *,
              confirmed=False):
    require(confirmed is True, 'Explicit private batch preflight required')
    artifacts, _, raw, current, indexed, responses, expected, existing = _preflight(
        root, workspace_pin, frozen, pin, requests, returns, declaration, declaration_pin)
    require(capture.inventory(*ws._external_args(root, artifacts)) == current,
            'Attempt inventory changed during preflight')
    require(_read_returns(frozen, pin, declaration, declaration_pin, returns, artifacts, raw)
            == (indexed, responses, expected), 'Return artifacts changed during preflight')
    _request_inventory(requests, raw)
    return _projection(frozen, pin, declaration_pin, indexed, expected, existing, current)


def import_returns(root, workspace_pin, frozen, pin, requests, returns, declaration, declaration_pin,
                   expected_preflight_pin, *, confirmed=False):
    """Import exact missing returned attempts. Never retry interrupted directories.

    A filesystem failure may leave a partially imported batch. Re-run preflight
    and resume only if every existing receipt exactly matches the declaration;
    interrupted directories require separate manual investigation.
    """
    require(confirmed is True and ab.pin(expected_preflight_pin),
            'Explicit local import and independently retained preflight digest required')
    artifacts, slots, raw, current, indexed, responses, expected, existing = _preflight(
        root, workspace_pin, frozen, pin, requests, returns, declaration, declaration_pin)
    before = _projection(frozen, pin, declaration_pin, indexed, expected, existing, current)
    require(before['preflight_sha256'] == expected_preflight_pin,
            'Preflight changed; inspect current batch state before importing')
    require(_read_returns(frozen, pin, declaration, declaration_pin, returns, artifacts, raw)
            == (indexed, responses, expected), 'Return artifacts changed before import')
    _request_inventory(requests, raw)
    base = ws._external_args(root, artifacts)
    require(capture.inventory(*base) == current, 'Attempt inventory changed before import')
    imported = []
    for slot in slots:
        sid = slot['slot_id']
        if sid not in expected or sid in existing:
            continue
        row = indexed[sid]
        receipt = capture.record(*base, sid, raw[sid], row['status'], responses[sid],
                                 elapsed_ms=row['elapsed_ms'], confirmed=True)
        require(ws.same_json(receipt, expected[sid]), 'Unexpected imported receipt')
        imported.append(sid)
    final = preflight(root, workspace_pin, frozen, pin, requests, returns, declaration,
                      declaration_pin, confirmed=True)
    require(final['counts']['ready_for_import'] == 0, 'Returned attempts remain unimported')
    body = {'format': RESULT, 'batch_sha256': pin, 'returns_sha256': declaration_pin,
            'preflight_sha256': expected_preflight_pin,
            'final_preflight_sha256': final['preflight_sha256'],
            'newly_imported_slot_ids': imported,
            'already_imported_slot_count': len(existing),
            'pending_slot_count': final['counts']['pending'],
            'final_workspace_inventory_sha256': final['workspace_inventory_sha256'],
            'provider_transmission_verified': False, 'business_outcomes_verified': False,
            'atomic_batch_import_verified': False, 'execution_authorized': False}
    return {**body, 'import_receipt_sha256': ab.digest(body)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'export', 'template', 'preflight', 'import'):
        p = sub.add_parser(name)
        p.add_argument('--workspace', type=Path, required=True)
        p.add_argument('--workspace-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--output', type=Path, required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
        else:
            p.add_argument('--batch', type=Path, required=True)
            p.add_argument('--batch-sha256', required=True)
        if name == 'export':
            p.add_argument('--receipt', type=Path, required=True)
        if name in ('preflight', 'import'):
            p.add_argument('--requests', type=Path, required=True)
            p.add_argument('--returns', type=Path, required=True)
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
        if name == 'import':
            p.add_argument('--preflight-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        protected = [a.workspace]
        for name in ('specification', 'batch', 'requests', 'returns', 'declaration'):
            if hasattr(a, name):
                protected.append(getattr(a, name))
        review.disjoint_outputs([a.output], protected)
        require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive output')
        ws.private_dir(a.output.parent)
        base = (a.workspace, a.workspace_sha256)
        if a.command == 'freeze':
            spec = collector.decode(_private_bytes(a.specification, ws.MAX_JSON))
            result = freeze(*base, spec, confirmed=True)
            pin = result['batch_sha256']
        else:
            frozen = collector.decode(_private_bytes(a.batch, ws.MAX_JSON))
            base = (*base, frozen, a.batch_sha256)
            if a.command == 'export':
                review.disjoint_outputs([a.receipt], [a.output, *protected])
                require(not a.receipt.exists() and not a.receipt.is_symlink(), 'Use a new receipt file')
                ws.private_dir(a.receipt.parent)
                result = export_requests(*base, a.output, confirmed=True)
                collector.save(a.receipt, ws.json_bytes(result))
                print(result['export_receipt_sha256'])
                return 0
            if a.command == 'template':
                _verify(*base)
                result = returns_template(frozen, a.batch_sha256)
                pin = ab.digest(result)
            else:
                declaration = collector.decode(_private_bytes(a.declaration, ws.MAX_JSON))
                args = (*base, a.requests, a.returns, declaration, a.declaration_sha256)
                if a.command == 'preflight':
                    result = preflight(*args, confirmed=True)
                    pin = result['preflight_sha256']
                else:
                    result = import_returns(*args, a.preflight_sha256, confirmed=True)
                    pin = result['import_receipt_sha256']
        collector.save(a.output, ws.json_bytes(result))
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Batch exchange refused or interrupted; inspect exact workspace and retained receipts before retrying.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
