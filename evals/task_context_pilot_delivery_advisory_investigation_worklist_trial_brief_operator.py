"""One source-reproduced private pilot brief and explicit disposition operator.

Reproduce the original trial and reviewer sources through the policy operator
once per inspection, then compute the cost scenario from that same pinned
trial report. No provider is contacted and no disposition is inferred.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_policy_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_query_operator as trial_query
from . import task_context_pilot_delivery_advisory_trial_policy as policy
from . import task_context_pilot_delivery_advisory_trial_economics as economics
from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = brief.require
canonical = brief.canonical


def _values(source, selection_path, selection_pin, root, preparation_pin, reviewer_index, reviewer_index_pin,
            agreement_path, agreement_pin, policy_path, policy_pin, tariff_path, tariff_pin,
            resolution_path=None, resolution_pin=None, target=None, additional=()):
    require(isinstance(source, (tuple, list)) and len(source) == 8,
            'Exact trial source, specification, attempt index and trial report required')
    spec_path, spec_pin, report_path, report_pin = source[2], source[3], source[6], source[7]
    material = trial_query._report(spec_path, spec_pin, report_path, report_pin)
    _, spec, _, report = material
    raw, tariffs = operator._canonical_file(tariff_path, tariff_pin, economics.MAX_SPEC_BYTES)
    economics.validate(spec, spec_pin, tariffs, tariff_pin)
    protected = (Path(tariff_path), *((Path(target),) if target is not None else ()),
                 *(Path(path) for path in additional))
    criteria = retained._values(source, selection_path, selection_pin, root, preparation_pin,
                                reviewer_index, reviewer_index_pin, agreement_path, agreement_pin,
                                policy_path, policy_pin, resolution_path, resolution_pin, additional=protected)
    # The policy operator independently reproduced every retained attempt
    # while reproducing its reviewer agreement. Reuse that exact same
    # report identity; do not reopen the full source chain a second time.
    require(criteria['trial_report_sha256'] == report_pin
            and criteria['frozen_specification_sha256'] == spec_pin,
            'Criteria did not reproduce the exact original trial report')
    costs = economics.project(spec, spec_pin, report, report_pin, tariffs, tariff_pin)
    result = brief.project(spec, spec_pin, criteria, criteria[policy.PIN], costs, costs[economics.PIN])
    require(trial_query._report(spec_path, spec_pin, report_path, report_pin) == material
            and operator._canonical_file(tariff_path, tariff_pin, economics.MAX_SPEC_BYTES)[0] == raw,
            'Original frozen trial report or tariff roster changed during brief inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private pilot review brief inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent pilot brief preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[brief.PIN] == expected, 'Original pilot brief preview changed')
    operator._save(target, canonical(result), brief.MAX_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained pilot brief digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[brief.PIN] == expected
            and batch._private_bytes(target, brief.MAX_BYTES) == canonical(result),
            'Retained pilot brief differs from exact original sources')
    return result


def _original(args, path, expected, additional=()):
    path = Path(path)
    require(matrix.pin(expected), 'Independent retained pilot brief digest required')
    raw = batch._private_bytes(path, brief.MAX_BYTES)
    result = _values(*args, target=path, additional=additional)
    require(result[brief.PIN] == expected and canonical(result) == raw
            and batch._private_bytes(path, brief.MAX_BYTES) == raw,
            'Original retained pilot brief differs from exact source reproduction')
    return result


def _template(args, path, expected, owner, additional=()):
    value = _original(args, path, expected, additional)
    declaration = brief.declaration(value, expected, owner)
    return {'declaration': declaration, 'declaration_bytes_sha256': brief.digest(declaration),
            'deployment_approved': False, 'execution_authorized': False}


def preview_template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private pilot disposition template required')
    return _template(args[:-3], *args[-3:])


def export_template(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent pilot disposition template preview required')
    params, path, expected, owner, target, pin = args[:-5], *args[-5:]
    result = _template(params, path, expected, owner, (Path(target),))
    require(result['declaration_bytes_sha256'] == pin, 'Original pilot disposition template changed')
    operator._save(target, canonical(result['declaration']), brief.MAX_DECLARATION_BYTES)
    return pin


def _disposition(args, path, expected, declaration_path, declaration_pin, target=None):
    raw, declared = operator._canonical_file(declaration_path, declaration_pin, brief.MAX_DECLARATION_BYTES)
    protected = (Path(declaration_path), *((Path(target),) if target is not None else ()))
    value = _original(args, path, expected, protected)
    result = brief.disposition(value, expected, declared, declaration_pin)
    require(operator._canonical_file(declaration_path, declaration_pin, brief.MAX_DECLARATION_BYTES)[0] == raw,
            'Original human disposition declaration changed during inspection')
    return result


def preview_disposition(*args, confirmed=False):
    require(confirmed is True, 'Explicit private pilot disposition inspection required')
    return _disposition(args[:-4], *args[-4:])


def export_disposition(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent pilot disposition preview required')
    params, path, expected, declaration, pin, target, output_pin = args[:-6], *args[-6:]
    result = _disposition(params, path, expected, declaration, pin, target)
    require(result[brief.DECISION_PIN] == output_pin, 'Original pilot disposition preview changed')
    operator._save(target, canonical(result), brief.MAX_BYTES)
    return result


def verify_disposition(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained pilot disposition digest required')
    params, path, expected, declaration, pin, target, output_pin = args[:-6], *args[-6:]
    result = _disposition(params, path, expected, declaration, pin, target)
    require(result[brief.DECISION_PIN] == output_pin
            and batch._private_bytes(target, brief.MAX_BYTES) == canonical(result),
            'Retained pilot disposition differs from exact original sources')
    return result


def _pair(p, flag, required=True):
    p.add_argument('--' + flag, type=Path, required=required)
    p.add_argument('--' + flag + '-sha256', required=required)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('preview', 'export', 'verify', 'preview-template', 'export-template',
             'preview-disposition', 'export-disposition', 'verify-disposition')
    for operation in names:
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('source-index', 'specification', 'attempt-index', 'trial-report',
                     'selection', 'preparation-root', 'reviewer-index', 'agreement-report',
                     'criteria', 'tariff-roster'):
            _pair(p, flag)
        _pair(p, 'resolution-declaration', required=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation.endswith(('-template', '-disposition')):
            _pair(p, 'brief')
        if operation.endswith('-template'):
            p.add_argument('--owner-label', required=True)
        if operation.endswith('-disposition'):
            _pair(p, 'disposition-declaration')
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    source = (a.source_index, a.source_index_sha256, a.specification, a.specification_sha256,
              a.attempt_index, a.attempt_index_sha256, a.trial_report, a.trial_report_sha256)
    args = (source, a.selection, a.selection_sha256, a.preparation_root, a.preparation_root_sha256,
            a.reviewer_index, a.reviewer_index_sha256, a.agreement_report, a.agreement_report_sha256,
            a.criteria, a.criteria_sha256, a.tariff_roster, a.tariff_roster_sha256,
            a.resolution_declaration, a.resolution_declaration_sha256)
    try:
        if a.operation.endswith('-template'):
            args = (*args, a.brief, a.brief_sha256, a.owner_label)
            if a.operation == 'preview-template':
                result = preview_template(*args, confirmed=True)
                pin = result['declaration_bytes_sha256']
            else:
                pin = export_template(*args, a.output, a.expected_sha256, confirmed=True)
                result = {'declaration_bytes_sha256': pin}
        elif a.operation.endswith('-disposition'):
            args = (*args, a.brief, a.brief_sha256, a.disposition_declaration, a.disposition_declaration_sha256)
            action = {'preview-disposition': preview_disposition, 'export-disposition': export_disposition,
                      'verify-disposition': verify_disposition}[a.operation]
            result = (action(*args, confirmed=True) if a.operation == 'preview-disposition'
                      else action(*args, a.output, a.expected_sha256, confirmed=True))
            pin = result[brief.DECISION_PIN]
        else:
            action = {'preview': preview, 'export': export, 'verify': verify}[a.operation]
            result = (action(*args, confirmed=True) if a.operation == 'preview'
                      else action(*args, a.output, a.expected_sha256, confirmed=True))
            pin = result[brief.PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Pilot brief refused; inspect exact trial, criteria, tariff and disposition custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
