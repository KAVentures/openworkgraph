"""Review retained mixed advisory proposals through explicit private human declarations."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_mixed_human_projection as human
from . import task_context_pilot_delivery_advisory_mixed_review as exchange
from . import task_context_pilot_delivery_advisory_mixed_review_projection as review
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

MAX_REPORT = 768 * 1024
require = ab.require


def _protected(args):
    common_args, context, _, _, _, packet, _, response, _ = args
    return [context, packet, response, common_args[1], common_args[3], common_args[5]]


def _source(args, retained, expected, target=None):
    require(len(args) == 9 and ab.pin(expected), 'Independent retained return report digest required')
    retained = Path(retained)
    output.disjoint_outputs([retained], _protected(args))
    if target is not None:
        output.disjoint_outputs([target], [retained, *_protected(args)])
    candidates = output.OutputTargets(retained, *((target,) if target is not None else ()))
    original = exchange._returned(*args, target=candidates)
    raw = human.canonical(original)
    require(original[review.RETURN_PIN] == expected
            and batch._private_bytes(retained, exchange.MAX_REPORT) == raw,
            'Original returned advice report differs from exact recomputation')
    return original


def _save(target, raw, limit):
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive private human review artifact')
    require(len(raw) <= limit, 'Private human review artifact exceeds byte budget')
    collector.save(target, raw)
    require(batch._private_bytes(target, limit) == raw, 'Saved private human review artifact differs')


def preview_template(args, retained, expected, reviewer_label, *, confirmed=False):
    require(confirmed is True, 'Explicit private human declaration authoring required')
    source = _source(args, retained, expected)
    value = human.declaration(source, expected, reviewer_label)
    raw = human.canonical(value)
    require(len(raw) <= human.MAX_DECLARATION, 'Human declaration exceeds byte budget')
    return {'declaration': value, 'declaration_bytes_sha256': collector.sha(raw),
            'execution_authorized': False}


def export_template(args, retained, expected, reviewer_label, target, declaration_pin,
                    *, confirmed=False):
    require(confirmed is True and ab.pin(declaration_pin), 'Independent human template preview required')
    source = _source(args, retained, expected, Path(target))
    raw = human.canonical(human.declaration(source, expected, reviewer_label))
    require(collector.sha(raw) == declaration_pin, 'Original human declaration template changed')
    _save(target, raw, human.MAX_DECLARATION)
    return declaration_pin


def _values(args, retained, expected, declaration, declaration_pin, target=None):
    require(ab.pin(declaration_pin), 'Independent human declaration byte digest required')
    output.disjoint_outputs([declaration], [retained, *_protected(args)])
    if target is not None:
        output.disjoint_outputs([target], [declaration])
    candidates = output.OutputTargets(declaration, *((target,) if target is not None else ()))
    report = _source(args, retained, expected, candidates)
    raw = batch._private_bytes(declaration, human.MAX_DECLARATION)
    require(collector.sha(raw) == declaration_pin, 'Original human declaration bytes changed')
    value = collector.decode(raw)
    require(human.canonical(value) == raw, 'Human declaration must use canonical compact JSON')
    result = human.review(report, expected, value, declaration_pin)
    require(len(human.canonical(result)) <= MAX_REPORT, 'Human review report exceeds private byte budget')
    require(batch._private_bytes(declaration, human.MAX_DECLARATION) == raw
            and _source(args, retained, expected, candidates) == report,
            'Original advice or human declaration changed during inspection')
    return result


def preview(args, retained, expected, declaration, declaration_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private human review inspection required')
    return _values(args, retained, expected, declaration, declaration_pin)


def export(args, retained, expected, declaration, declaration_pin, target, report_pin,
           *, confirmed=False):
    require(confirmed is True and ab.pin(report_pin), 'Independent human review preview required')
    result = _values(args, retained, expected, declaration, declaration_pin, Path(target))
    require(result[human.PIN] == report_pin, 'Original human review preview changed')
    _save(target, human.canonical(result), MAX_REPORT)
    return result


def verify(args, retained, expected, declaration, declaration_pin, target, report_pin,
           *, confirmed=False):
    require(confirmed is True and ab.pin(report_pin), 'Independent human review report digest required')
    result = _values(args, retained, expected, declaration, declaration_pin, Path(target))
    require(result[human.PIN] == report_pin
            and batch._private_bytes(target, MAX_REPORT) == human.canonical(result),
            'Saved human review report differs from original recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview-template', 'export-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index',
                     'timeline-bundle', 'context-plan', 'context-bundle', 'review-bundle',
                     'response', 'return-report'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--select', action='append', required=True)
        p.add_argument('--max-packet-bytes', type=int, default=review.MAX_PACKET)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name.endswith('-template'):
            p.add_argument('--reviewer-label', required=True)
        else:
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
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
        exchange_args = (args, a.context_bundle, a.context_bundle_sha256,
                         [exchange._selector(x) for x in a.select], a.max_packet_bytes,
                         a.review_bundle, a.review_bundle_sha256, a.response, a.response_sha256)
        params = (exchange_args, a.return_report, a.return_report_sha256)
        if a.command == 'preview-template':
            result = preview_template(*params, a.reviewer_label, confirmed=True)
            digest = result['declaration_bytes_sha256']
        elif a.command == 'export-template':
            digest = export_template(*params, a.reviewer_label, a.output,
                                     a.expected_sha256, confirmed=True)
        else:
            params = (*params, a.declaration, a.declaration_sha256)
            if a.command == 'preview':
                result = preview(*params, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*params, a.output, a.expected_sha256, confirmed=True)
            digest = result[human.PIN]
        if a.command.startswith('preview') and a.show_private_json:
            print(human.canonical(result).decode('ascii'))
        else:
            print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Human review refused; inspect exact source, declaration and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
