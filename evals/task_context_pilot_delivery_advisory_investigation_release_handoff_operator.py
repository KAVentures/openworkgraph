"""Operate private minimized release review requests and returned advice custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_chain as chain
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from . import task_context_pilot_workspace as ws

require = ab.require


def _source(base, additional=()):
    require(isinstance(base, (tuple, list)) and len(base) == 4 and ab.pin(base[-1]),
            'Explicit retained release chain source and independent report digest required')
    args, rows, chain_path, chain_pin = base
    protected = [Path(chain_path), *(Path(path) for path in additional)]
    operator._separate(protected)
    original, stages, sources = retained._material(args, rows, additional=protected)
    report = chain.audit(original, args[-1], stages)
    require(report[chain.PIN] == chain_pin
            and batch._private_bytes(chain_path, chain.MAX_REPORT_BYTES) == chain.canonical(report),
            'Retained release context chain differs from exact recomputation')
    return original, stages, sources, report


def _recheck(base, original, stages, sources, report):
    retained._recheck(base[0], stages, sources, original)
    require(batch._private_bytes(base[2], chain.MAX_REPORT_BYTES) == chain.canonical(report),
            'Retained release context chain changed during review preparation')


def _catalog(base, stage_number, page_file, target=None):
    original, stages, sources, report = _source(
        base, additional=() if target is None else (target,))
    value = handoff.catalog(original, base[0][-1], stages, base[-1], stage_number, page_file)
    _recheck(base, original, stages, sources, report)
    return value


def preview_catalog(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release row catalog inspection required')
    return _catalog(*args)


def export_catalog(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release row catalog preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _catalog(*params, target=target)
    require(result[handoff.CATALOG_PIN] == expected, 'Original release row catalog preview changed')
    operator._save(target, handoff.canonical(result), handoff.MAX_REPORT_BYTES)
    return result


def verify_catalog(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained row catalog digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _catalog(*params, target=target)
    require(result[handoff.CATALOG_PIN] == expected
            and batch._private_bytes(target, handoff.MAX_REPORT_BYTES) == handoff.canonical(result),
            'Retained release row catalog differs from exact recomputation')
    return result


def _values(base, selectors, max_bytes, additional=()):
    original, stages, sources, report = _source(base, additional=additional)
    files, custody = handoff.prepare(original, base[0][-1], stages, base[-1], selectors,
                                     max_bytes=max_bytes)
    _recheck(base, original, stages, sources, report)
    return files, custody


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private minimized release review preparation required')
    return _values(*args)[1]


def _check(target, files):
    target = Path(target)
    require(not target.is_symlink(), 'Release review directory cannot be a symbolic link')
    ws.private_dir(target)
    ws.exact_names(target, files)
    require(all(batch._private_bytes(target / name, handoff.MAX_REPORT_BYTES) == raw
                for name, raw in files.items()),
            'Retained release review request or custody differs from exact recomputation')


def _bundle(args, destination, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent release review custody preview required')
    target = Path(destination)
    require(not target.is_symlink(), 'Release review directory cannot be a symbolic link')
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists(), 'Use a new exclusive release review directory')
    files, custody = _values(*args, additional=(target,))
    require(custody[handoff.PIN] == expected, 'Original release review custody preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(target / name, raw)
    _check(target, files)
    return custody


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def _returned(base, selectors, max_bytes, bundle, bundle_pin, response, response_pin, target=None, *,
              additional=()):
    require(ab.pin(bundle_pin) and ab.pin(response_pin),
            'Independent retained request and original response digests required')
    paths = [Path(bundle), Path(response), *((Path(target),) if target is not None else ()),
             *(Path(path) for path in additional)]
    operator._separate(paths)
    files, custody = _values(base, selectors, max_bytes, additional=paths)
    require(custody[handoff.PIN] == bundle_pin, 'Original retained release review custody digest differs')
    _check(bundle, files)
    raw = batch._private_bytes(response, handoff.MAX_RETURN_BYTES)
    result = handoff.review(files[handoff.REQUEST_FILE], custody, bundle_pin, raw, response_pin)
    require(batch._private_bytes(response, handoff.MAX_RETURN_BYTES) == raw,
            'Original returned advice changed during inspection')
    _check(bundle, files)
    return result


def preview_return(*args, confirmed=False):
    require(confirmed is True, 'Explicit private returned release advice inspection required')
    return _returned(*args)


def export_return(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release review return preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _returned(*params, target=target)
    require(result[handoff.RETURN_PIN] == expected, 'Original release review return preview changed')
    operator._save(target, handoff.canonical(result), handoff.MAX_REPORT_BYTES)
    return result


def verify_return(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained release return report digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _returned(*params, target=target)
    require(result[handoff.RETURN_PIN] == expected
            and batch._private_bytes(target, handoff.MAX_REPORT_BYTES) == handoff.canonical(result),
            'Retained release review return differs from exact recomputation')
    return result


def _flags(p):
    retained._flags(p)
    p.add_argument('--chain-report', type=Path, required=True)
    p.add_argument('--chain-report-sha256', required=True)


def _select(values):
    stage, page, row, pin = values
    require(stage.isascii() and stage.isdecimal() and row.isascii() and row.isdecimal(),
            'Explicit integer stage and row ordinals required')
    return handoff.selector(int(stage), page, int(row), pin)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for suffix in ('-catalog', '', '-return'):
        for prefix in ('preview', 'export', 'verify'):
            name = prefix + suffix
            p = sub.add_parser(name)
            _flags(p)
            if suffix == '-catalog':
                p.add_argument('--stage-number', type=int, required=True)
                p.add_argument('--page-file', required=True)
            else:
                p.add_argument('--release-select', nargs=4, action='append', required=True, metavar='FIELD',
                               help='STAGE PAGE ROW ROW_SHA')
                p.add_argument('--max-request-bytes', type=int, default=handoff.MAX_REQUEST_BYTES)
            if suffix == '-return':
                for flag in ('release-review-bundle', 'release-response'):
                    p.add_argument('--' + flag, type=Path, required=True)
                    p.add_argument('--' + flag + '-sha256', required=True)
            if prefix == 'preview':
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def _args(a):
    base = (*retained._args(a), a.chain_report, a.chain_report_sha256)
    if a.command.endswith('-catalog'):
        return base, a.stage_number, a.page_file
    args = (base, [_select(row) for row in a.release_select], a.max_request_bytes)
    if a.command.endswith('-return'):
        args = (*args, a.release_review_bundle, a.release_review_bundle_sha256, a.release_response, a.release_response_sha256)
    return args


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        operations = {
            'preview-catalog': (preview_catalog, handoff.CATALOG_PIN),
            'export-catalog': (export_catalog, handoff.CATALOG_PIN),
            'verify-catalog': (verify_catalog, handoff.CATALOG_PIN),
            'preview': (preview, handoff.PIN), 'export': (export, handoff.PIN),
            'verify': (verify, handoff.PIN),
            'preview-return': (preview_return, handoff.RETURN_PIN),
            'export-return': (export_return, handoff.RETURN_PIN),
            'verify-return': (verify_return, handoff.RETURN_PIN),
        }
        operation, field = operations[a.command]
        if not a.command.startswith('preview'):
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.command.startswith('preview') and a.show_private_json:
            print(handoff.canonical(result).decode('ascii'))
        else:
            print(result[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release review refused; inspect exact chain, selected rows and private custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
