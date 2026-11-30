"""Retain and continue mixed bounded context from one independently verified timeline."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as limits
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_query as items
from . import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

RESUME_FORMAT = 'openworkgraph.delivery-advisory-mixed-context-resume.v1'
RESUME_PIN = 'advisory_mixed_context_resume_sha256'
require = ab.require


def _plan(path, pin):
    require(ab.pin(pin), 'Independent mixed plan byte digest required')
    raw = batch._private_bytes(path, limits.MAX_PLAN_BYTES)
    require(collector.sha(raw) == pin, 'Original mixed plan bytes changed')
    value = collector.decode(raw)
    mixed.validate(value)
    require(evidence.canonical(value) == raw, 'Mixed plan must be canonical compact JSON')
    return raw, value


def _values(common, index, index_pin, source_bundle, source_pin, plan, plan_pin, target=None):
    raw, value = _plan(plan, plan_pin)
    if target is not None:
        output.disjoint_outputs([target], [plan, index, source_bundle])
    candidates = output.OutputTargets(plan, *((target,) if target is not None else ()))
    source, reports, originals, rounds, receipt = items._load(
        common, index, index_pin, source_bundle, source_pin, candidates)
    files, packed = mixed.build((source, reports, originals, rounds), receipt[timeline.PIN],
                                receipt[timeline.REPORT_PIN], value)
    require(packed['plan_sha256'] == plan_pin and _plan(plan, plan_pin)[0] == raw,
            'Original mixed plan changed during preparation')
    return files, packed, value


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private mixed context preparation required')
    return _values(*args)[1]


def _check(target, files):
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, limits.MAX_TOTAL_BYTES) == raw
                for name, raw in files.items()), 'Saved mixed context differs from recomputation')


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent mixed bundle preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Mixed context directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive mixed context directory')
    files, receipt, _ = _values(*args, target=target)
    require(receipt[mixed.PIN] == expected, 'Original mixed context preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(target / name, raw)
    _check(target, files)
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def _resume(args, prior, prior_pin, max_pages, max_total_bytes, target=None):
    require(ab.pin(prior_pin), 'Independent previous mixed context pin required')
    prior = Path(prior)
    ws.private_dir(prior)
    if target is not None:
        output.disjoint_outputs([target], [prior, args[-2], args[1], args[3]])
    candidates = output.OutputTargets(prior, *((target,) if target is not None else ()))
    files, receipt, value = _values(*args, target=candidates)
    require(receipt[mixed.PIN] == prior_pin, 'Original mixed context digest differs')
    _check(prior, files)
    resumed = mixed.resume(value, receipt, max_pages=max_pages, max_total_bytes=max_total_bytes)
    raw = evidence.canonical(resumed)
    result = {
        'format': RESUME_FORMAT, 'timeline_bundle_sha256': args[4],
        'previous_plan_bytes_sha256': args[-1], 'previous_bundle_sha256': prior_pin,
        'resumed_plan_bytes_sha256': collector.sha(raw),
        'resumed_query_count': len(resumed['queries']),
        'completed_queries_not_repeated': len(value['queries']) - len(resumed['queries']),
        'max_pages': max_pages, 'max_total_bytes': max_total_bytes,
        'prior_context_consumption_verified': False, 'historical_completeness_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
    }
    result[RESUME_PIN] = evidence.digest(result)
    _check(prior, files)
    return raw, result


def preview_resume(args, prior, prior_pin, max_pages, max_total_bytes, *, confirmed=False):
    require(confirmed is True, 'Explicit private mixed continuation required')
    return _resume(args, prior, prior_pin, max_pages, max_total_bytes)[1]


def export_resume(args, prior, prior_pin, max_pages, max_total_bytes, target, expected,
                  *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent mixed resume preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(), 'Use a new exclusive mixed plan path')
    raw, result = _resume(args, prior, prior_pin, max_pages, max_total_bytes, target)
    require(result[RESUME_PIN] == expected, 'Original mixed resume preview changed')
    collector.save(target, raw)
    require(_plan(target, result['resumed_plan_bytes_sha256'])[0] == raw,
            'Saved mixed continuation plan differs')
    return result


def verify_resume(args, prior, prior_pin, max_pages, max_total_bytes, target, expected,
                  *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent mixed resume digest required')
    raw, result = _resume(args, prior, prior_pin, max_pages, max_total_bytes, Path(target))
    require(result[RESUME_PIN] == expected
            and _plan(target, result['resumed_plan_bytes_sha256'])[0] == raw,
            'Saved mixed continuation plan differs')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify', 'preview-resume', 'export-resume', 'verify-resume'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index',
                     'timeline-bundle', 'context-plan'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name.endswith('-resume'):
            p.add_argument('--previous-bundle', type=Path, required=True)
            p.add_argument('--previous-bundle-sha256', required=True)
            p.add_argument('--max-pages', type=int, required=True)
            p.add_argument('--max-total-bytes', type=int, required=True)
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
        if a.command.endswith('-resume'):
            extra = (args, a.previous_bundle, a.previous_bundle_sha256, a.max_pages, a.max_total_bytes)
            if a.command == 'preview-resume':
                result = preview_resume(*extra, confirmed=True)
                field = RESUME_PIN
            else:
                operation = export_resume if a.command == 'export-resume' else verify_resume
                result = operation(*extra, a.output, a.expected_sha256, confirmed=True)
                field = 'resumed_plan_bytes_sha256'
        else:
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*args, a.output, a.expected_sha256, confirmed=True)
            field = mixed.PIN
        if a.command.startswith('preview') and a.show_private_json:
            print(evidence.canonical(result).decode('ascii'))
        else:
            print(result[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Mixed context refused; inspect exact source, plan and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
