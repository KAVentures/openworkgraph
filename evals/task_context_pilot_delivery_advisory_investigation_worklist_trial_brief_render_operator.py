"""Export and verify an offline HTML pilot view from exact retained sources."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator as retained
from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_brief_render as render
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = brief.require


def _declaration(path, expected):
    require((path is None) == (expected is None), 'Complete optional human disposition custody required')
    if path is None:
        return None, None
    return operator._canonical_file(path, expected, brief.MAX_DECLARATION_BYTES)


def _values(args, brief_path, brief_pin, declaration_path=None, declaration_pin=None, target=None):
    raw_declaration, declaration = _declaration(declaration_path, declaration_pin)
    protected = tuple(Path(path) for path in (declaration_path, target) if path is not None)
    value = retained._original(args, brief_path, brief_pin, protected)
    raw = render.render(value, brief_pin, declaration, declaration_pin)
    require(_declaration(declaration_path, declaration_pin) == (raw_declaration, declaration),
            'Original human disposition declaration changed during rendering')
    receipt = {'review_brief_sha256': brief_pin, 'disposition_declaration_bytes_sha256': declaration_pin,
               'html_bytes_sha256': sha256(raw).hexdigest(), 'html_byte_count': len(raw),
               'retained_sources_reproduced': True, 'external_resources_loaded': False,
               'deployment_approved': False, 'external_distribution_authorized': False,
               'execution_authorized': False}
    return raw, receipt


def preview(args, brief_path, brief_pin, declaration_path=None, declaration_pin=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private offline HTML preview required')
    return _values(args, brief_path, brief_pin, declaration_path, declaration_pin)[1]


def export(args, brief_path, brief_pin, declaration_path, declaration_pin, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private HTML byte digest required')
    raw, receipt = _values(args, brief_path, brief_pin, declaration_path, declaration_pin, target)
    require(receipt['html_bytes_sha256'] == expected, 'Original HTML preview changed')
    operator._save(target, raw, render.MAX_HTML_BYTES)
    return receipt


def verify(args, brief_path, brief_pin, declaration_path, declaration_pin, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained HTML byte digest required')
    raw, receipt = _values(args, brief_path, brief_pin, declaration_path, declaration_pin, target)
    require(receipt['html_bytes_sha256'] == expected and batch._private_bytes(target, render.MAX_HTML_BYTES) == raw,
            'Retained HTML differs from exact original offline rendering')
    return receipt


def _pair(p, flag, required=True):
    p.add_argument('--' + flag, type=Path, required=required)
    p.add_argument('--' + flag + '-sha256', required=required)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('source-index', 'specification', 'attempt-index', 'trial-report',
                     'selection', 'preparation-root', 'reviewer-index', 'agreement-report',
                     'criteria', 'tariff-roster', 'brief'):
            _pair(p, flag)
        _pair(p, 'resolution-declaration', required=False)
        _pair(p, 'disposition-declaration', required=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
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
    params = (args, a.brief, a.brief_sha256, a.disposition_declaration, a.disposition_declaration_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*params, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*params, a.output, a.expected_sha256, confirmed=True)
        print(brief.canonical(result).decode('ascii') if a.show_private_json else result['html_bytes_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Offline HTML rendering refused; inspect exact brief and optional disposition custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
