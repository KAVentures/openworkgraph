"""Source-bound selection and private static dossier export.

Reopens the exact local clarification session, human declaration, reason
index and question association specification. The dossier path, selection
and export root participate in the original custody guard. No source path
is derived from untrusted proposal text.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_trace_operator as traceop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier_render as render
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

LIMITS = {render.HTML: render.MAX_HTML_BYTES, render.JSON: dossier.MAX_BYTES,
          render.RECEIPT: render.MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _context(args, trace_path, trace_spec_pin, trace_pin, extras=()):
    raw, spec = source._read_canonical(trace_path, trace_spec_pin, trace.MAX_SPEC_BYTES)
    context = traceop._context(*args, extras=[trace_path, *extras])
    projected = dossier._context(context, spec, trace_spec_pin)
    require(projected['trace'][trace.PIN] == trace_pin
            and storage._private_bytes(Path(trace_path), trace.MAX_SPEC_BYTES) == raw,
            'Original retained clarification trace changed')
    return projected, raw


def inventory(args, trace_path, trace_spec_pin, trace_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private dossier inventory inspection required')
    context, raw = _context(args, trace_path, trace_spec_pin, trace_pin)
    result = dossier._inventory_context(context)
    require(storage._private_bytes(Path(trace_path), trace.MAX_SPEC_BYTES) == raw,
            'Original retained trace specification changed during inspection')
    return result


def spec_preview(args, trace_path, trace_spec_pin, trace_pin, item_ids, source_mode, text_mode, maximum,
                 *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private dossier selection required')
    context, raw = _context(args, trace_path, trace_spec_pin, trace_pin,
                            [target] if target is not None else [])
    spec = dossier._specification_context(context, item_ids, source_mode, text_mode, maximum)
    expected = digest(spec)
    result = dossier._project_context(context, spec, expected)
    require(storage._private_bytes(Path(trace_path), trace.MAX_SPEC_BYTES) == raw,
            'Original retained trace specification changed during dossier selection')
    return spec, {'specification_bytes_sha256': expected, 'dossier_sha256': result[dossier.PIN],
                  'trace_sha256': trace_pin, 'selected_dossier_item_count': result['selected_dossier_item_count'],
                  'included_question_count': result['included_question_count'],
                  'included_claim_count': result['included_claim_count'],
                  'included_distinct_source_reference_count': result['included_distinct_source_reference_count'],
                  'dossier_byte_count': len(canonical(result)), 'source_truth_verified': False,
                  'execution_authorized': False, 'external_distribution_authorized': False}


def spec_retain(*args, target, expected, verify=False, confirmed=False):
    spec, receipt = spec_preview(*args, target=target, confirmed=confirmed)
    reviewop._save_value(spec, target, expected, dossier.MAX_SPEC_BYTES, verify)
    return receipt


@replay.unchanged_sources
def _material(args, trace_path, trace_spec_pin, trace_pin, spec_path, spec_pin, extras=()):
    raw, spec = source._read_canonical(spec_path, spec_pin, dossier.MAX_SPEC_BYTES)
    context, trace_raw = _context(args, trace_path, trace_spec_pin, trace_pin, [spec_path, *extras])
    require(storage._private_bytes(Path(spec_path), dossier.MAX_SPEC_BYTES) == raw
            and storage._private_bytes(Path(trace_path), trace.MAX_SPEC_BYTES) == trace_raw,
            'Original retained dossier or trace selection changed')
    return context, spec, spec_pin


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private dossier inspection required')
    material = _material(*args, extras=[target] if target is not None else [])
    return dossier._project_context(*material)


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, dossier.PIN, target, expected, dossier.MAX_BYTES, verify)


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private dossier package preview required')
    material = _material(*args)
    return render._package(dossier._project_context(*material), material[-1])[1]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private dossier package preview required')
    root = clientop._root(Path(target), verify=verify)
    material = _material(*args, extras=[root])
    files, receipt = render._package(dossier._project_context(*material), material[-1])
    require(receipt[render.PIN] == expected, 'Original dossier package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, content in files.items():
            operator._save(root / name, content, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == content for name, content in files.items()),
            'Retained private dossier package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def _flags(p):
    p.add_argument('--session', type=Path, required=True)
    p.add_argument('--session-sha256', required=True)
    p.add_argument('--clarification-declaration', type=Path, required=True)
    p.add_argument('--clarification-declaration-sha256', required=True)
    p.add_argument('--clarification-reason-index', type=Path, required=True)
    p.add_argument('--clarification-reason-index-sha256', required=True)
    p.add_argument('--clarification-review-sha256', required=True)
    p.add_argument('--trace-specification', type=Path, required=True)
    p.add_argument('--trace-specification-sha256', required=True)
    p.add_argument('--trace-sha256', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')


def _args(a):
    context = (a.session, a.session_sha256, a.clarification_declaration, a.clarification_declaration_sha256,
               a.clarification_reason_index, a.clarification_reason_index_sha256, a.clarification_review_sha256)
    return context, a.trace_specification, a.trace_specification_sha256, a.trace_sha256


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('inventory', 'spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify',
             'package-preview', 'package-export', 'package-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name.startswith('spec-'):
            p.add_argument('--item-id', action='append', required=True)
            p.add_argument('--source-detail-mode', choices=dossier.SOURCE_MODES, required=True)
            p.add_argument('--proposal-text-mode', choices=dossier.TEXT_MODES, required=True)
            p.add_argument('--max-dossier-bytes', type=int, required=True)
        elif name != 'inventory':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        if a.operation == 'inventory':
            require(a.show_private_json, 'Explicit private dossier inventory disclosure required')
            result = inventory(*args, confirmed=True)
            field = 'trace_sha256'
        elif a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            args += (a.item_id, a.source_detail_mode, a.proposal_text_mode, a.max_dossier_bytes)
            if a.operation == 'spec-preview':
                _, result = spec_preview(*args, confirmed=True)
            else:
                result = spec_retain(*args, target=a.output, expected=a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        else:
            args += (a.specification, a.specification_sha256)
            if a.operation.startswith('package-'):
                field = render.PIN
                if a.operation == 'package-preview':
                    result = package_preview(*args, confirmed=True)
                else:
                    result = package_retain(*args, target=a.output, expected=a.expected_sha256,
                                            verify=a.operation == 'package-verify', confirmed=True)
            else:
                field = dossier.PIN
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True)
                else:
                    result = retain(*args, target=a.output, expected=a.expected_sha256,
                                    verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private clarification dossier refused; inspect exact source, review, trace and selection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
