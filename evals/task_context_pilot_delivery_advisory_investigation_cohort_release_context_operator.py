"""Retain and continue bounded release context using verified original custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_inspect as inspect
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

RESUME_FORMAT = 'openworkgraph.delivery-advisory-release-context-resume.v1'
RESUME_PIN = 'advisory_release_context_resume_sha256'
require = ab.require


def _plan(path, expected):
    raw, value = operator._canonical_file(path, expected, context.MAX_PLAN_BYTES)
    context.validate(value)
    return raw, value


def _source(args, plan_path, plan_pin, additional=()):
    require(isinstance(args, (tuple, list)) and len(args) == 3,
            'Explicit retained release history custody required')
    paths = [Path(plan_path), *(Path(path) for path in additional)]
    operator._separate(paths)
    raw, value = _plan(plan_path, plan_pin)
    original = inspect._retained(*args, additional=paths)
    require(_plan(plan_path, plan_pin)[0] == raw,
            'Release context plan changed during source inspection')
    return original, value, raw


def _values(args, plan_path, plan_pin, target=None):
    original, value, raw = _source(args, plan_path, plan_pin,
                                  additional=() if target is None else (target,))
    files, receipt = context.build(original, args[-1], value)
    require(receipt['plan_sha256'] == plan_pin
            and _plan(plan_path, plan_pin)[0] == raw,
            'Original release context plan changed during preparation')
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release context preparation required')
    return _values(*args)[1]


def _check(target, files):
    target = Path(target)
    require(not target.is_symlink(), 'Release context directory cannot be a symbolic link')
    ws.private_dir(target)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, context.MAX_TOTAL_BYTES) == raw
                for name, raw in files.items()),
            'Retained release context files differ from exact recomputation')


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent release context preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Release context directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive release context directory')
    files, receipt = _values(*args, target=target)
    require(receipt[context.PIN] == expected, 'Original release context preview changed')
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


def _resume(args, plan_path, plan_pin, prior, prior_pin, max_pages, max_total_bytes,
            target=None):
    require(ab.pin(prior_pin), 'Independent previous release context digest required')
    prior = Path(prior)
    additional = [prior, *((Path(target),) if target is not None else ())]
    operator._separate(additional)
    original, value, raw = _source(args, plan_path, plan_pin, additional=additional)
    files, receipt = context.build(original, args[-1], value)
    require(receipt[context.PIN] == prior_pin and receipt['plan_sha256'] == plan_pin,
            'Original release context receipt differs')
    _check(prior, files)
    resumed = context.resume(original, args[-1], value, receipt, prior_pin,
                             max_pages=max_pages, max_total_bytes=max_total_bytes)
    resumed_raw = context.canonical(resumed)
    result = {
        'format': RESUME_FORMAT, 'release_history_sha256': args[-1],
        'previous_plan_bytes_sha256': plan_pin, 'previous_bundle_sha256': prior_pin,
        'resumed_plan_bytes_sha256': collector.sha(resumed_raw),
        'resumed_query_count': len(resumed['queries']),
        'completed_queries_not_repeated': len(value['queries']) - len(resumed['queries']),
        'max_pages': max_pages, 'max_total_bytes': max_total_bytes,
        'prior_context_consumption_verified': False,
        'historical_completeness_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
    }
    result[RESUME_PIN] = context.digest(result)
    require(_plan(plan_path, plan_pin)[0] == raw, 'Original release context plan changed')
    _check(prior, files)
    return resumed_raw, result


def preview_resume(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release context continuation required')
    return _resume(*args)[1]


def export_resume(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release continuation preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, result = _resume(*params, target=target)
    require(result[RESUME_PIN] == expected, 'Original release continuation preview changed')
    operator._save(target, raw, context.MAX_PLAN_BYTES)
    return result


def verify_resume(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release continuation digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, result = _resume(*params, target=target)
    require(result[RESUME_PIN] == expected
            and batch._private_bytes(target, context.MAX_PLAN_BYTES) == raw,
            'Retained release continuation plan differs from exact recomputation')
    return result


def _flags(p):
    inspect._flags(p)
    p.add_argument('--release-context-plan', type=Path, required=True)
    p.add_argument('--release-context-plan-sha256', required=True)


def _args(a):
    return inspect._source_args(a), a.release_context_plan, a.release_context_plan_sha256


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify', 'preview-resume', 'export-resume', 'verify-resume'):
        p = sub.add_parser(name)
        _flags(p)
        if name.endswith('-resume'):
            p.add_argument('--previous-bundle', type=Path, required=True)
            p.add_argument('--previous-bundle-sha256', required=True)
            p.add_argument('--max-pages', type=int, default=12)
            p.add_argument('--max-total-bytes', type=int, default=128 * 1024)
        if name.startswith('preview'):
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        if a.command.endswith('-resume'):
            args = (*args, a.previous_bundle, a.previous_bundle_sha256, a.max_pages, a.max_total_bytes)
            operation = {'preview-resume': preview_resume, 'export-resume': export_resume,
                         'verify-resume': verify_resume}[a.command]
            field = RESUME_PIN
        else:
            operation = {'preview': preview, 'export': export, 'verify': verify}[a.command]
            field = context.PIN
        if not a.command.startswith('preview'):
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.command.startswith('preview') and a.show_private_json:
            print(context.canonical(result).decode('ascii'))
        else:
            print(result[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release context refused; inspect exact history, query plan, and bundle custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
