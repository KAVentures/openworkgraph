"""Prepare and inspect an exact private mixed evidence advisory exchange.

The packet is minimized, not anonymized or authorized for distribution.
The source mapping and returned advice remain private. All operations
recompute original mixed evidence; no provider or business action is invoked.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_mixed_context as context
from . import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from . import task_context_pilot_delivery_advisory_mixed_review_projection as review
from . import task_context_pilot_delivery_advisory_review_handoff as handoff
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

PACKET_FILE = 'review-packet.json'
CUSTODY_FILE = 'private-review-custody.json'
FILES = (PACKET_FILE, CUSTODY_FILE)
MAX_CUSTODY = 256 * 1024
MAX_REPORT = 512 * 1024
require = ab.require


def _values(args, source_bundle, source_pin, selectors, max_bytes, target=None):
    require(len(args) == 7 and ab.pin(source_pin), 'Independent mixed context custody required')
    source = Path(source_bundle)
    require(not source.is_symlink(), 'Mixed context cannot be a symbolic link')
    ws.private_dir(source)
    if target is not None:
        output.disjoint_outputs([target], [source, args[1], args[3], args[5]])
    candidates = output.OutputTargets(source, *((target,) if target is not None else ()))
    files, receipt, plan = context._values(*args, target=candidates)
    require(receipt[mixed.PIN] == source_pin, 'Original mixed context bundle digest differs')
    context._check(source, files)
    packet, custody = review.prepare(plan, files, receipt, selectors, max_bytes=max_bytes)
    custody_raw = evidence.canonical(custody)
    require(len(custody_raw) <= MAX_CUSTODY, 'Private review custody exceeds byte budget')
    context._check(source, files)
    return (packet, custody_raw), custody


def preview(args, source_bundle, source_pin, selectors, max_bytes, *, confirmed=False):
    require(confirmed is True, 'Explicit private review preparation required')
    return _values(args, source_bundle, source_pin, selectors, max_bytes)[1]


def _check(target, raw):
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, limit) == value
                for name, limit, value in zip(FILES, (review.MAX_PACKET, MAX_CUSTODY), raw)),
            'Saved review packet or private custody differs')


def _bundle(args, source_bundle, source_pin, selectors, max_bytes, destination, expected,
            verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent private review preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Private review directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive review directory')
    raw, custody = _values(args, source_bundle, source_pin, selectors, max_bytes, target)
    require(custody[review.PIN] == expected, 'Original private review preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, value in zip(FILES, raw):
            collector.save(target / name, value)
    _check(target, raw)
    return custody


def export(args, source_bundle, source_pin, selectors, max_bytes, target, expected, *, confirmed=False):
    return _bundle(args, source_bundle, source_pin, selectors, max_bytes, target, expected, False, confirmed)


def verify(args, source_bundle, source_pin, selectors, max_bytes, target, expected, *, confirmed=False):
    return _bundle(args, source_bundle, source_pin, selectors, max_bytes, target, expected, True, confirmed)


def _returned(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
              packet_pin, response_path, response_pin, target=None):
    require(ab.pin(packet_pin) and ab.pin(response_pin),
            'Independent private packet and exact response byte digests required')
    packet_dir = Path(packet_dir)
    require(not packet_dir.is_symlink(), 'Private packet directory cannot be a symbolic link')
    ws.private_dir(packet_dir)
    protected = [source_bundle, args[1], args[3], args[5], packet_dir]
    output.disjoint_outputs([response_path], protected)
    if target is not None:
        output.disjoint_outputs([target], [*protected, response_path])
    candidates = output.OutputTargets(packet_dir, response_path,
                                      *((target,) if target is not None else ()))
    raw, custody = _values(args, source_bundle, source_pin, selectors, max_bytes, candidates)
    require(custody[review.PIN] == packet_pin, 'Original review custody digest differs')
    _check(packet_dir, raw)
    response_raw = batch._private_bytes(response_path, review.MAX_RETURN)
    require(collector.sha(response_raw) == response_pin, 'Original returned response bytes changed')
    response = collector.decode(response_raw)
    result = review.review(raw[0], custody, response, response_pin)
    require(len(evidence.canonical(result)) <= MAX_REPORT,
            'Returned advice report exceeds private byte budget')
    require(batch._private_bytes(response_path, review.MAX_RETURN) == response_raw,
            'Original returned advice changed during review')
    _check(packet_dir, raw)
    return result


def preview_return(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
                   packet_pin, response_path, response_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit local returned advice inspection required')
    return _returned(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
                     packet_pin, response_path, response_pin)


def export_return(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
                  packet_pin, response_path, response_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent returned review preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive returned advice report')
    result = _returned(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
                       packet_pin, response_path, response_pin, target)
    require(result[review.RETURN_PIN] == expected, 'Original returned review preview changed')
    raw = evidence.canonical(result)
    collector.save(target, raw)
    require(batch._private_bytes(target, MAX_REPORT) == raw, 'Saved returned advice report differs')
    return result


def verify_return(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
                  packet_pin, response_path, response_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent returned review digest required')
    result = _returned(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
                       packet_pin, response_path, response_pin, Path(target))
    require(result[review.RETURN_PIN] == expected
            and batch._private_bytes(target, MAX_REPORT) == evidence.canonical(result),
            'Saved returned advice report differs from original recomputation')
    return result


def _handoff_values(args, source_bundle, source_pin, selectors, max_bytes, packet_dir,
                    packet_pin, max_handoff_bytes, target=None):
    """Wrap the exact original retained packet without altering its digest."""
    require(ab.pin(packet_pin), 'Independent private mixed review custody digest required')
    packet_dir = Path(packet_dir)
    require(not packet_dir.is_symlink(), 'Private packet directory cannot be a symbolic link')
    ws.private_dir(packet_dir)
    if target is not None:
        output.disjoint_outputs([target], [source_bundle, args[1], args[3], args[5], packet_dir])
    candidates = output.OutputTargets(packet_dir, *((target,) if target is not None else ()))
    raw, custody = _values(args, source_bundle, source_pin, selectors, max_bytes, candidates)
    require(custody[review.PIN] == packet_pin, 'Original review custody digest differs')
    _check(packet_dir, raw)
    # Ensure duplicated schema constants cannot silently drift from the
    # original return validator's exact vocabulary and bounds.
    require(tuple(review.STATES) == handoff.MIXED_STATES and tuple(review.PURPOSES) == handoff.MIXED_PURPOSES
            and review.RETURN == handoff.MIXED_RETURN and review.MAX_PROPOSALS == handoff.MAX_PROPOSALS,
            'Portable mixed return schema differs from original validator')
    value = handoff.prepare(raw[0], custody['packet_bytes_sha256'], max_handoff_bytes)
    data = evidence.canonical(value)
    _check(packet_dir, raw)
    return data, {'handoff_bytes_sha256': collector.sha(data), 'packet_bytes_sha256': custody['packet_bytes_sha256'],
                  'byte_count': len(data), 'handoff': value, 'external_distribution_authorized': False,
                  'execution_authorized': False}


def preview_handoff(*args, confirmed=False):
    require(confirmed is True, 'Explicit private mixed review handoff preview required')
    return _handoff_values(*args)[1]


def export_handoff(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent mixed review handoff preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(), 'Use a new exclusive handoff file')
    raw, result = _handoff_values(*params, target=target)
    require(result['handoff_bytes_sha256'] == expected, 'Original handoff preview changed')
    collector.save(target, raw)
    require(batch._private_bytes(target, handoff.MAX_HANDOFF) == raw, 'Retained handoff bytes differ')
    return result


def verify_handoff(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained mixed handoff byte digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, result = _handoff_values(*params, target=target)
    require(result['handoff_bytes_sha256'] == expected
            and batch._private_bytes(target, handoff.MAX_HANDOFF) == raw,
            'Retained mixed handoff differs from exact recomputation')
    return result


def _selector(raw):
    parts = raw.split(':')
    require(len(parts) == 2 and all(part.isascii() and part.isdecimal() for part in parts),
            'Review row selector must be PAGE:ROW')
    return tuple(int(part) for part in parts)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify', 'preview-return', 'export-return', 'verify-return',
                 'preview-handoff', 'export-handoff', 'verify-handoff'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index',
                     'timeline-bundle', 'context-plan', 'context-bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--select', action='append', required=True, help='Exact PAGE:ROW')
        p.add_argument('--max-packet-bytes', type=int, default=review.MAX_PACKET)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name.endswith(('-return', '-handoff')):
            for flag in (('review-bundle', 'response') if name.endswith('-return') else ('review-bundle',)):
                p.add_argument('--' + flag, type=Path, required=True)
                p.add_argument('--' + flag + '-sha256', required=True)
        if name.endswith('-handoff'):
            p.add_argument('--max-handoff-bytes', type=int, default=handoff.MAX_HANDOFF)
        if name.startswith('preview'):
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256, a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256, a.context_plan, a.context_plan_sha256)
    try:
        params = (args, a.context_bundle, a.context_bundle_sha256,
                  [_selector(x) for x in a.select], a.max_packet_bytes)
        if a.command.endswith('-return'):
            params = (*params, a.review_bundle, a.review_bundle_sha256,
                      a.response, a.response_sha256)
            field = review.RETURN_PIN
            operations = {'preview-return': preview_return, 'export-return': export_return,
                          'verify-return': verify_return}
        elif a.command.endswith('-handoff'):
            params = (*params, a.review_bundle, a.review_bundle_sha256, a.max_handoff_bytes)
            field = 'handoff_bytes_sha256'
            operations = {'preview-handoff': preview_handoff, 'export-handoff': export_handoff,
                          'verify-handoff': verify_handoff}
        else:
            field = review.PIN
            operations = {'preview': preview, 'export': export, 'verify': verify}
        operation = operations[a.command]
        if a.command.startswith('preview'):
            result = operation(*params, confirmed=True)
            if a.show_private_json:
                print(evidence.canonical(result).decode('ascii'))
                return 0
        else:
            result = operation(*params, a.output, a.expected_sha256, confirmed=True)
        print(result[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Mixed review refused; inspect exact source, selection and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
