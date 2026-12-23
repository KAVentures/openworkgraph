"""Prepare and reconcile a private current-task advisory exchange.

The only intended external input is the minimized envelope. The custody
and the scope remain private. Export is local only; it is not provider
transmission or permission to distribute. A return is untrusted data.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from . import task_context_pilot_delivery_advisory_investigation_lineage_worklist as worklist
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from . import task_context_pilot_delivery_advisory_investigation_worklist_context as context
from . import task_context_pilot_delivery_advisory_review_handoff as handoff
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-investigation-worklist-exchange-bundle.v1'
PIN = 'advisory_investigation_worklist_exchange_sha256'
ENVELOPE = 'review-envelope.json'
CUSTODY = 'private-custody.json'
RECEIPT = 'exchange-receipt.json'
FILES = (ENVELOPE, CUSTODY, RECEIPT)
MAX_CUSTODY = 128 * 1024
MAX_REPORT = 256 * 1024
require = ab.require
canonical = exchange.canonical


def _root(value, verify=False):
    path = Path(value)
    require(path.is_absolute() and path.resolve() == path and path != path.parent
            and not path.is_symlink(), 'Use a canonical private absolute exchange directory')
    ws.private_dir(path.parent)
    if verify:
        ws.private_dir(path)
    else:
        require(not path.exists(), 'Use a new exclusive exchange directory')
    return path


def _worklist_material(scope_path, scope_pin, protected):
    original, (_, _, pin, report, plans, stages) = scoped._load(
        scope_path, scope_pin, additional=protected)
    plan, plan_pin = plans[-1]
    value = worklist.project(report, pin, plan, plan_pin, stages[-1])
    require(value[worklist.PIN] == value[exchange.WORKLIST_PIN],
            'Current worklist digest contract differs')
    return original, value, plan, plan_pin


def _worklist(scope_path, scope_pin, protected):
    return _worklist_material(scope_path, scope_pin, protected)[:2]


def _assemble(scope_pin, report, selection, challenge, max_bytes, plan=None, plan_pin=None, context_spec=None):
    if context_spec is None:
        envelope, custody = exchange.prepare(report, report[worklist.PIN], selection, challenge, max_bytes)
    else:
        spec, spec_pin = context_spec
        require(set(selection) == {row['task_id'] for row in spec['tasks']}
                and challenge == spec['challenge'] and max_bytes == spec['max_bytes'],
                'Context preparation must bind the explicit retained selection')
        envelope, custody = context.prepare(scope_pin, report, report[worklist.PIN], plan, plan_pin, spec, spec_pin)
    files = {ENVELOPE: canonical(envelope), CUSTODY: canonical(custody)}
    require(len(files[CUSTODY]) <= MAX_CUSTODY, 'Private exchange custody exceeds byte budget')
    result = {
        'format': FORMAT, 'scope_sha256': scope_pin, 'worklist_sha256': report[worklist.PIN],
        'current_plan_sha256': report['current_plan_sha256'],
        'packet_bytes_sha256': envelope['packet_bytes_sha256'],
        'envelope_bytes_sha256': collector.sha(files[ENVELOPE]),
        'private_custody_sha256': custody[exchange.CUSTODY_PIN],
        'selected_task_count': len(selection), 'total_current_task_count': report['current_planned_task_count'],
        'files': {name: {'bytes_sha256': collector.sha(raw), 'byte_count': len(raw)} for name, raw in files.items()},
        'provider_delivery_verified': False, 'semantic_advice_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
    }
    if context_spec is not None:
        result['context_spec_sha256'] = context_spec[1]
        result['human_authored_context_selected'] = True
    result[PIN] = exchange.digest(result)
    files[RECEIPT] = canonical(result)
    return files, result


def _values(scope_path, scope_pin, selection, challenge, max_bytes, protected=(), context_spec=None):
    protected = tuple(Path(path) for path in protected)
    operator._separate([Path(scope_path), *protected])
    material = _worklist_material(scope_path, scope_pin, protected)
    _, report, plan, plan_pin = material
    result = _assemble(scope_pin, report, selection, challenge, max_bytes, plan, plan_pin, context_spec)
    require(_worklist_material(scope_path, scope_pin, protected) == material,
            'Original retained worklist changed during exchange preparation')
    return result


def preview(scope_path, scope_pin, selection, challenge, max_bytes=exchange.MAX_PACKET, *, confirmed=False):
    require(confirmed is True, 'Explicit private task exchange preparation required')
    return _values(scope_path, scope_pin, selection, challenge, max_bytes)[1]


def _check(root, files):
    ws.exact_names(root, FILES)
    limits = {ENVELOPE: context.MAX_PACKET, CUSTODY: MAX_CUSTODY, RECEIPT: MAX_CUSTODY}
    require(all(batch._private_bytes(root / name, limits[name]) == files[name] for name in FILES),
            'Retained exchange bundle differs from exact recomputation')


def export(scope_path, scope_pin, selection, challenge, max_bytes, root, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent exchange preview digest required')
    root = _root(root)
    files, result = _values(scope_path, scope_pin, selection, challenge, max_bytes, protected=(root,))
    require(result[PIN] == expected, 'Original task exchange preview changed')
    root.mkdir(mode=0o700)
    for name in FILES:
        collector.save(root / name, files[name])
    _check(root, files)
    return result


def context_base(scope_path, scope_pin, *, confirmed=False):
    """Expose private exact task identities for an explicitly selected context spec."""
    require(confirmed is True, 'Explicit private task context selection inspection required')
    _, report, _, plan_pin = _worklist_material(scope_path, scope_pin, ())
    return {'scope_sha256': scope_pin, 'worklist_sha256': report[worklist.PIN], 'current_plan_sha256': plan_pin,
            'allowed_fields': list(context.FIELDS),
            'task_preconditions': [{'task_id': row['task_id'], 'task_sha256': row['task_sha256']}
                                   for row in report['tasks']],
            'human_authored_text_may_contain_sensitive_data': True,
            'external_distribution_authorized': False, 'execution_authorized': False}


def _context_values(scope_path, scope_pin, spec_path, spec_pin, target=None):
    spec_path = Path(spec_path)
    raw, spec = operator._canonical_file(spec_path, spec_pin, context.MAX_SPEC)
    context.validate(spec, spec_pin)
    require(spec['scope_sha256'] == scope_pin, 'Explicit context selection refers to another original scope')
    protected = (spec_path, *((Path(target),) if target is not None else ()))
    result = _values(scope_path, scope_pin, [row['task_id'] for row in spec['tasks']],
                     spec['challenge'], spec['max_bytes'], protected, (spec, spec_pin))
    require(operator._canonical_file(spec_path, spec_pin, context.MAX_SPEC)[0] == raw,
            'Original context selection changed during preparation')
    return result


def preview_context(scope_path, scope_pin, spec_path, spec_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private selected task context preparation required')
    return _context_values(scope_path, scope_pin, spec_path, spec_pin)[1]


def export_context(scope_path, scope_pin, spec_path, spec_pin, root, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent selected context preview required')
    root = _root(root)
    files, result = _context_values(scope_path, scope_pin, spec_path, spec_pin, root)
    require(result[PIN] == expected, 'Original selected context preview changed')
    root.mkdir(mode=0o700)
    for name in FILES:
        collector.save(root / name, files[name])
    _check(root, files)
    return result


def _retained(scope_path, scope_pin, root, expected, additional=()):
    require(ab.pin(expected), 'Independent retained task exchange digest required')
    root = _root(root, verify=True)
    operator._separate([root, *(Path(path) for path in additional)])
    ws.exact_names(root, FILES)
    raw = batch._private_bytes(root / CUSTODY, MAX_CUSTODY)
    custody = collector.decode(raw)
    require(canonical(custody) == raw, 'Retained exchange custody must be canonical')
    kind = custody.get('format')
    require(kind in (exchange.CUSTODY, context.CUSTODY), 'Explicit supported retained exchange custody required')
    exchange._pinned(custody, custody[exchange.CUSTODY_PIN], exchange.CUSTODY_PIN, kind)
    spec = None if kind == exchange.CUSTODY else (custody['context_spec'], custody['context_spec_sha256'])
    selection = [row['task_id'] for row in custody['mapping']]
    files, result = _values(scope_path, scope_pin, selection, custody['challenge'],
                            custody['max_bytes'], protected=(root, *additional), context_spec=spec)
    require(result[PIN] == expected, 'Retained task exchange digest differs')
    _check(root, files)
    return files, result


def verify(scope_path, scope_pin, root, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained task exchange inspection required')
    return _retained(scope_path, scope_pin, root, expected)[1]


def _handoff_values(scope_path, scope_pin, root, expected, max_handoff_bytes, target=None):
    additional = () if target is None else (target,)
    files, receipt = _retained(scope_path, scope_pin, root, expected, additional)
    envelope = collector.decode(files[ENVELOPE])
    raw = canonical(envelope['packet'])
    value = handoff.prepare(raw, receipt['packet_bytes_sha256'], max_handoff_bytes)
    data = canonical(value)
    return data, {'handoff_bytes_sha256': collector.sha(data), 'packet_bytes_sha256': receipt['packet_bytes_sha256'],
                  'byte_count': len(data), 'handoff': value, 'external_distribution_authorized': False,
                  'execution_authorized': False}


def preview_handoff(*args, confirmed=False):
    require(confirmed is True, 'Explicit private task review handoff preview required')
    return _handoff_values(*args)[1]


def export_handoff(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent task review handoff preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, result = _handoff_values(*params, target=target)
    require(result['handoff_bytes_sha256'] == expected, 'Original task review handoff preview changed')
    operator._save(target, raw, handoff.MAX_HANDOFF)
    return result


def verify_handoff(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained task review handoff byte digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, result = _handoff_values(*params, target=target)
    require(result['handoff_bytes_sha256'] == expected
            and batch._private_bytes(target, handoff.MAX_HANDOFF) == raw,
            'Retained task review handoff differs from exact recomputation')
    return result


def _response(path, expected):
    require(ab.pin(expected), 'Independent original response byte digest required')
    path = Path(path)
    require(path.is_absolute() and path.resolve() == path, 'Use a canonical private absolute response path')
    raw = batch._private_bytes(path, exchange.MAX_RETURN)
    require(collector.sha(raw) == expected, 'Original untrusted response bytes changed')
    # JSON need not be canonical on return. Do not repair malformed output,
    # strip Markdown fences, or silently change the original byte identity.
    return raw, collector.decode(raw)


def _review_material(scope_path, scope_pin, root, exchange_pin, response_path, response_pin, target=None, additional=()):
    root, response_path = Path(root), Path(response_path)
    additional = (response_path, *((Path(target),) if target is not None else ()),
                  *(Path(path) for path in additional))
    operator._separate([Path(scope_path), root, *additional])
    raw, response = _response(response_path, response_pin)
    files, receipt = _retained(scope_path, scope_pin, root, exchange_pin, additional)
    envelope = collector.decode(files[ENVELOPE])
    custody = collector.decode(files[CUSTODY])
    material = _worklist_material(scope_path, scope_pin, (root, *additional))
    _, report, plan, plan_pin = material
    if custody['format'] == context.CUSTODY:
        result = context.review(scope_pin, report, report[worklist.PIN], plan, plan_pin, envelope, custody,
                                custody[exchange.CUSTODY_PIN], response, response_pin)
    else:
        result = exchange.review(report, report[worklist.PIN], envelope, custody,
                                 custody[exchange.CUSTODY_PIN], response, response_pin)
    require(result['worklist_sha256'] == receipt['worklist_sha256'],
            'Returned advice is not bound to retained original worklist')
    # Bind this exact independently verified exchange and scope, not merely
    # a structurally compatible packet from another private source.
    result.pop(exchange.PIN)
    result['scope_sha256'] = scope_pin
    result['retained_exchange_sha256'] = exchange_pin
    result[exchange.PIN] = exchange.digest(result)
    require(len(canonical(result)) <= MAX_REPORT, 'Private returned advice report exceeds byte budget')
    require(_response(response_path, response_pin)[0] == raw
            and _retained(scope_path, scope_pin, root, exchange_pin, additional) == (files, receipt)
            and _worklist_material(scope_path, scope_pin, (root, *additional)) == material,
            'Original response or retained worklist changed during review')
    return result, report


@replay.unchanged_sources
def _review(*args, target=None):
    return _review_material(*args, target=target)[0]


def preview_return(*args, confirmed=False):
    require(confirmed is True, 'Explicit private untrusted response inspection required')
    return _review(*args)


def export_return(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent returned advice preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _review(*params, target=target)
    require(result[exchange.PIN] == expected, 'Original returned advice preview changed')
    operator._save(target, canonical(result), MAX_REPORT)
    return result


def verify_return(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent returned advice digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _review(*params, target=target)
    require(result[exchange.PIN] == expected and batch._private_bytes(target, MAX_REPORT) == canonical(result),
            'Retained returned advice differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify', 'preview-return', 'export-return', 'verify-return',
                      'preview-handoff', 'export-handoff', 'verify-handoff',
                      'context-base', 'preview-context', 'export-context'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--scope', type=Path, required=True)
        p.add_argument('--scope-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('preview', 'export'):
            p.add_argument('--task-id', action='append', required=True)
            p.add_argument('--challenge', required=True)
            p.add_argument('--max-bytes', type=int, default=exchange.MAX_PACKET)
        if operation not in ('preview', 'context-base', 'preview-context'):
            p.add_argument('--exchange-root', type=Path, required=True)
            p.add_argument('--exchange-sha256', required=True)
        if operation in ('preview-context', 'export-context'):
            p.add_argument('--context-spec', type=Path, required=True)
            p.add_argument('--context-spec-sha256', required=True)
        if operation.endswith('-return'):
            p.add_argument('--response', type=Path, required=True)
            p.add_argument('--response-sha256', required=True)
        if operation.endswith('-handoff'):
            p.add_argument('--max-handoff-bytes', type=int, default=handoff.MAX_HANDOFF)
        if operation in ('export-return', 'verify-return', 'export-handoff', 'verify-handoff'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = (a.scope, a.scope_sha256)
        if a.operation == 'context-base':
            value, field = context_base(*args, confirmed=True), 'worklist_sha256'
        elif a.operation in ('preview-context', 'export-context'):
            args = (*args, a.context_spec, a.context_spec_sha256)
            value = (preview_context(*args, confirmed=True) if a.operation == 'preview-context' else
                     export_context(*args, a.exchange_root, a.exchange_sha256, confirmed=True))
            field = PIN
        elif a.operation in ('preview', 'export'):
            args = (*args, a.task_id, a.challenge, a.max_bytes)
            value = (preview(*args, confirmed=True) if a.operation == 'preview' else
                     export(*args, a.exchange_root, a.exchange_sha256, confirmed=True))
            field = PIN
        else:
            args = (*args, a.exchange_root, a.exchange_sha256)
            if a.operation == 'verify':
                value, field = verify(*args, confirmed=True), PIN
            elif a.operation.endswith('-handoff'):
                args = (*args, a.max_handoff_bytes)
                action = {'preview-handoff': preview_handoff, 'export-handoff': export_handoff,
                          'verify-handoff': verify_handoff}[a.operation]
                if a.operation != 'preview-handoff':
                    args = (*args, a.output, a.expected_sha256)
                value, field = action(*args, confirmed=True), 'handoff_bytes_sha256'
            else:
                args = (*args, a.response, a.response_sha256)
                action = {'preview-return': preview_return, 'export-return': export_return,
                          'verify-return': verify_return}[a.operation]
                if a.operation != 'preview-return':
                    args = (*args, a.output, a.expected_sha256)
                value, field = action(*args, confirmed=True), exchange.PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private worklist exchange refused; inspect exact scope, selection and returned response custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
