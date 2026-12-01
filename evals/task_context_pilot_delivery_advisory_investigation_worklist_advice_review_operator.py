"""Retain explicit human review of untrusted advice and compare its freshness.

All original scope, exchange, response, advice and review custody is
independently reproduced. A separate current scope is explicitly provided
for comparison, not discovered or assumed to be chronologically later.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_worklist_advice_review as review

require = ab.require
canonical = review.canonical


def _original(source, return_path, return_pin, additional=()):
    require(isinstance(source, (tuple, list)) and len(source) == 6 and ab.pin(return_pin),
            'Complete independent original scope and returned advice custody required')
    result, worklist = retained._review_material(*source, target=return_path, additional=additional)
    require(result[exchange.PIN] == return_pin
            and batch._private_bytes(return_path, retained.MAX_REPORT) == canonical(result),
            'Retained original returned advice differs from exact recomputation')
    return result, worklist


def _template(source, return_path, return_pin, reviewer, target=None):
    protected = () if target is None else (target,)
    result, worklist = _original(source, return_path, return_pin, protected)
    value = review.declaration(result, return_pin, worklist, worklist[exchange.WORKLIST_PIN], reviewer)
    raw = canonical(value)
    require(len(raw) <= review.MAX_DECLARATION, 'Private review declaration exceeds byte budget')
    return raw, value


def preview_template(source, return_path, return_pin, reviewer, *, confirmed=False):
    require(confirmed is True, 'Explicit private advice review template required')
    raw, value = _template(source, return_path, return_pin, reviewer)
    return {'declaration': value, 'declaration_bytes_sha256': review.digest(value), 'execution_authorized': False}


def export_template(source, return_path, return_pin, reviewer, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent private advice template preview required')
    raw, value = _template(source, return_path, return_pin, reviewer, target)
    require(review.digest(value) == expected, 'Original advice review template changed')
    operator._save(target, raw, review.MAX_DECLARATION)
    return expected


def _values(source, return_path, return_pin, declaration_path, declaration_pin, additional=()):
    declaration_path = Path(declaration_path)
    protected = (declaration_path, *additional)
    raw, value = operator._canonical_file(declaration_path, declaration_pin, review.MAX_DECLARATION)
    material = _original(source, return_path, return_pin, protected)
    returned, worklist = material
    result = review.project(returned, return_pin, worklist, worklist[exchange.WORKLIST_PIN], value, declaration_pin)
    require(_original(source, return_path, return_pin, protected) == material
            and operator._canonical_file(declaration_path, declaration_pin, review.MAX_DECLARATION)[0] == raw,
            'Original returned advice or review declaration changed during inspection')
    return returned, worklist, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private human advice review required')
    return _values(*args)[-1]


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent private human advice review preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, additional=(target,))[-1]
    require(result[review.PIN] == expected, 'Original human advice review preview changed')
    operator._save(target, canonical(result), review.MAX_REPORT)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained human advice review digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, additional=(target,))[-1]
    require(result[review.PIN] == expected and batch._private_bytes(target, review.MAX_REPORT) == canonical(result),
            'Retained human advice review differs from exact recomputation')
    return result


def _freshness(source, return_path, return_pin, declaration_path, declaration_pin,
               review_path, review_pin, current_scope, current_pin, target=None):
    require(ab.pin(review_pin) and ab.pin(current_pin), 'Independent original review and current scope digests required')
    current_scope, review_path = Path(current_scope), Path(review_path)
    # Both original and comparison scopes can reuse original historical
    # artifacts; only new outputs and distinct custody inputs must be
    # disjoint from each scope's protected source population.
    separate_current = () if current_scope == Path(source[0]) else (current_scope,)
    protected = (review_path, *separate_current, *((Path(target),) if target is not None else ()))
    original_args = (source, return_path, return_pin, declaration_path, declaration_pin)
    material = _values(*original_args, additional=protected)
    returned, original, reviewed = material
    require(reviewed[review.PIN] == review_pin
            and batch._private_bytes(review_path, review.MAX_REPORT) == canonical(reviewed),
            'Retained original human advice review differs')
    current_protected = (Path(return_path), Path(declaration_path), review_path,
                         *((Path(target),) if target is not None else ()))
    current_material = retained._worklist(current_scope, current_pin, current_protected)
    _, current = current_material
    result = review.freshness(returned, return_pin, original, original[exchange.WORKLIST_PIN],
                             reviewed, review_pin, current_pin, current, current[exchange.WORKLIST_PIN])
    require(_values(*original_args, additional=protected) == material
            and retained._worklist(current_scope, current_pin, current_protected) == current_material
            and batch._private_bytes(review_path, review.MAX_REPORT) == canonical(reviewed),
            'Original or comparison advice review sources changed during inspection')
    return result


def preview_freshness(*args, confirmed=False):
    require(confirmed is True, 'Explicit private comparison of original advice and current scope required')
    return _freshness(*args)


def export_freshness(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent private advice freshness preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _freshness(*params, target=target)
    require(result[review.FRESHNESS_PIN] == expected, 'Original advice freshness preview changed')
    operator._save(target, canonical(result), review.MAX_REPORT)
    return result


def verify_freshness(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained advice freshness digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _freshness(*params, target=target)
    require(result[review.FRESHNESS_PIN] == expected
            and batch._private_bytes(target, review.MAX_REPORT) == canonical(result),
            'Retained advice freshness differs from exact recomputation')
    return result


def _pair(p, flag):
    p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    commands = ('preview-template', 'export-template', 'preview', 'export', 'verify',
                'preview-freshness', 'export-freshness', 'verify-freshness')
    for operation in commands:
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('scope', 'exchange-root', 'response', 'return-report'):
            _pair(p, flag)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation.endswith('-template'):
            p.add_argument('--reviewer-label', required=True)
        else:
            _pair(p, 'declaration')
        if operation.endswith('-freshness'):
            _pair(p, 'review-report')
            _pair(p, 'current-scope')
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        source = (a.scope, a.scope_sha256, a.exchange_root, a.exchange_root_sha256, a.response, a.response_sha256)
        args = (source, a.return_report, a.return_report_sha256)
        operation = a.operation
        if operation.endswith('-template'):
            args = (*args, a.reviewer_label)
            if operation == 'preview-template':
                value = preview_template(*args, confirmed=True)
                field = 'declaration_bytes_sha256'
            else:
                value = export_template(*args, a.output, a.expected_sha256, confirmed=True)
                print(value)
                return 0
        else:
            args = (*args, a.declaration, a.declaration_sha256)
            field = review.PIN
            if operation.endswith('-freshness'):
                args = (*args, a.review_report, a.review_report_sha256, a.current_scope, a.current_scope_sha256)
                field = review.FRESHNESS_PIN
            action = {'preview': preview, 'export': export, 'verify': verify,
                      'preview-freshness': preview_freshness, 'export-freshness': export_freshness,
                      'verify-freshness': verify_freshness}[operation]
            if operation.startswith(('export', 'verify')):
                args = (*args, a.output, a.expected_sha256)
            value = action(*args, confirmed=True)
        print(canonical(value).decode('ascii') if a.show_private_json else value[field])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private advice review refused; inspect exact original and comparison custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
