"""Operate explicit human dispositions over independently reproduced release advice."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator as chain
from . import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from . import task_context_pilot_delivery_advisory_investigation_release_handoff_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision

require = ab.require
canonical = decision.canonical


def _source(args, return_path, expected, additional=()):
    require(isinstance(args, (tuple, list)) and len(args) == 7 and ab.pin(expected),
            'Exact retained release advice source and independent report digest required')
    paths = [Path(return_path), *(Path(path) for path in additional)]
    operator._separate(paths)
    original = retained._returned(*args, target=paths[0], additional=paths[1:])
    require(original[handoff.RETURN_PIN] == expected
            and batch._private_bytes(return_path, handoff.MAX_REPORT_BYTES) == canonical(original),
            'Retained release advice differs from exact original recomputation')
    return original


def _template(args, return_path, expected, reviewer_label, target=None):
    original = _source(args, return_path, expected,
                       additional=() if target is None else (target,))
    value = decision.declaration(original, expected, reviewer_label)
    raw = canonical(value)
    require(len(raw) <= decision.MAX_DECLARATION_BYTES,
            'Human release declaration template exceeds private byte budget')
    require(batch._private_bytes(return_path, handoff.MAX_REPORT_BYTES) == canonical(original),
            'Original returned advice changed during declaration authoring')
    return raw, value


def preview_template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release decision template required')
    raw, value = _template(*args)
    return {'declaration': value, 'declaration_bytes_sha256': collector.sha(raw),
            'execution_authorized': False}


def export_template(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release decision template preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, _ = _template(*params, target=target)
    require(collector.sha(raw) == expected, 'Original release decision template preview changed')
    operator._save(target, raw, decision.MAX_DECLARATION_BYTES)
    return expected


def verify_template(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained decision template digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    raw, _ = _template(*params, target=target)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, decision.MAX_DECLARATION_BYTES) == raw,
            'Retained release decision template differs from exact recomputation')
    return expected


def _values(args, return_path, expected, declaration, declaration_pin, target=None, *, additional=()):
    paths = [Path(declaration), *((Path(target),) if target is not None else ()),
             *(Path(path) for path in additional)]
    operator._separate(paths)
    original = _source(args, return_path, expected, additional=paths)
    raw, value = operator._canonical_file(declaration, declaration_pin,
                                           decision.MAX_DECLARATION_BYTES)
    result = decision.review(original, expected, value, declaration_pin)
    require(operator._canonical_file(declaration, declaration_pin,
                                     decision.MAX_DECLARATION_BYTES)[0] == raw
            and batch._private_bytes(return_path, handoff.MAX_REPORT_BYTES) == canonical(original),
            'Original release human decision inputs changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private release decision inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release decision preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[decision.PIN] == expected, 'Original release decision preview changed')
    operator._save(target, canonical(result), decision.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release decision report digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[decision.PIN] == expected
            and batch._private_bytes(target, decision.MAX_REPORT_BYTES) == canonical(result),
            'Retained release decision differs from exact recomputation')
    return result


def _flags(p):
    retained._flags(p)
    p.add_argument('--release-select', nargs=4, action='append', required=True, metavar='FIELD',
                   help='STAGE PAGE ROW ROW_SHA')
    p.add_argument('--max-request-bytes', type=int, default=handoff.MAX_REQUEST_BYTES)
    for flag in ('release-review-bundle', 'release-response', 'release-return-report'):
        p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for suffix in ('-template', ''):
        for prefix in ('preview', 'export', 'verify'):
            p = sub.add_parser(prefix + suffix)
            _flags(p)
            if suffix:
                p.add_argument('--reviewer-label', required=True)
            else:
                p.add_argument('--declaration', type=Path, required=True)
                p.add_argument('--declaration-sha256', required=True)
            if prefix == 'preview':
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def _args(a):
    base = (*chain._args(a), a.chain_report, a.chain_report_sha256)
    args = (base, [retained._select(row) for row in a.release_select], a.max_request_bytes,
            a.release_review_bundle, a.release_review_bundle_sha256, a.release_response, a.release_response_sha256)
    params = (args, a.release_return_report, a.release_return_report_sha256)
    if a.command.endswith('-template'):
        return (*params, a.reviewer_label)
    return (*params, a.declaration, a.declaration_sha256)


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        operation = {'preview-template': preview_template, 'export-template': export_template,
                     'verify-template': verify_template, 'preview': preview,
                     'export': export, 'verify': verify}[a.command]
        if not a.command.startswith('preview'):
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.command.startswith('preview') and a.show_private_json:
            print(canonical(result).decode('ascii'))
        elif isinstance(result, str):
            print(result)
        else:
            field = 'declaration_bytes_sha256' if a.command.endswith('-template') else decision.PIN
            print(result[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release decision refused; inspect exact returned advice and declaration custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
