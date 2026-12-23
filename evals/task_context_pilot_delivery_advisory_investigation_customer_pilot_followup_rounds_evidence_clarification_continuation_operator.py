"""Prepare compatible new local supplements from exact frozen coverage.

The private continuation plan and selection files are coordinator-only.
An individually selected supplement can be exported separately using
its independent preview digest. No network or provider is invoked.
Every operation reproduces prior sessions and the exact original batch.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as supplementop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-package.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_package_sha256'
PLAN = 'private-continuation-plan.json'
RECEIPT = 'private-continuation-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _context(index_path, index_pin, coverage_pin, extras=(), *, include_anchor=False):
    raw, index = source._read_canonical(index_path, index_pin, coverageop.MAX_INDEX_BYTES)
    rows, _ = coverageop._index(index, index_pin)
    protected = [index_path, *extras]
    report = coverageop._project(index, index_pin, protected)
    require(report[coverage.PIN] == coverage_pin, 'Original multi-session coverage changed')
    # The first explicit retained session anchors the common original
    # question drilldown and packet batch. All coverage sessions have
    # already been reproduced against this exact question drilldown.
    anchor = rows[0]
    path, session_raw, descriptor, args, _ = session._load(
        Path(anchor['session_path']), anchor['session_bytes_sha256'])
    question_args, question_pin, _, supplement_spec, _, supplement_path, _, response_path, _ = args
    # Protect the later anchor artifacts as well; the original batch
    # reproduction opens the common original source roles itself.
    batch_material, requested = supplementop._batch_context(
        question_args, question_pin, [path, supplement_spec, supplement_path, response_path, *protected])
    require(question_pin == report['question_drilldown_sha256'],
            'Original continuation anchor request differs from combined coverage')
    session._repeat(path, session_raw)
    require(storage._private_bytes(Path(index_path), coverageop.MAX_INDEX_BYTES) == raw,
            'Original retained coverage index changed during continuation')
    context = continuation._context(report, coverage_pin, requested, question_pin, batch_material)
    return (context, args) if include_anchor else context


def inventory(*args, confirmed=False):
    require(confirmed is True, 'Explicit private continuation inventory inspection required')
    return continuation._inventory(_context(*args))


def spec_preview(args, selections, mode, per, total, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private continuation selection required')
    context = _context(*args, extras=[target] if target is not None else [])
    spec = continuation._specification(context, selections, mode, per, total)
    pin = digest(spec)
    result, products = continuation._project(context, spec, pin)
    return spec, {'specification_bytes_sha256': pin, 'continuation_sha256': result[continuation.PIN],
                  'coverage_sha256': result['coverage_sha256'],
                  'previously_unselected_source_membership_count': result['previously_unselected_source_membership_count'],
                  'explicitly_selected_source_membership_count': result['explicitly_selected_source_membership_count'],
                  'supplement_count': len(products), 'total_supplement_byte_count': result['total_supplement_byte_count'],
                  'coverage_report_modified': False, 'new_session_completed': False,
                  'execution_authorized': False, 'external_distribution_authorized': False}


def spec_retain(args, selections, mode, per, total, target, expected, *, verify=False, confirmed=False):
    spec, receipt = spec_preview(args, selections, mode, per, total, target=target, confirmed=confirmed)
    reviewop._save_value(spec, target, expected, continuation.MAX_SPEC_BYTES, verify)
    return receipt


@replay.unchanged_sources
def _material(args, spec_path, spec_pin, extras=()):
    raw, spec = source._read_canonical(spec_path, spec_pin, continuation.MAX_SPEC_BYTES)
    context = _context(*args, extras=[spec_path, *extras])
    result = continuation._project(context, spec, spec_pin)
    require(storage._private_bytes(Path(spec_path), continuation.MAX_SPEC_BYTES) == raw,
            'Original retained continuation specification changed')
    return result


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private continuation plan required')
    return _material(*args, extras=[target] if target is not None else [])[0]


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, continuation.PIN, target, expected, continuation.MAX_PLAN_BYTES, verify)


def _name(prefix, ordinal):
    require(prefix in ('private-selection', 'supplement'), 'Invalid fixed continuation artifact role')
    return prefix + '-' + str(matrix.integer(ordinal, 1, batch.MAX_PACKETS)).zfill(2) + '.json'


def _files(plan, products):
    require(len(products) == plan['supplement_count'] == len(plan['supplements']),
            'Exact continuation product population differs')
    files = {PLAN: canonical(plan)}
    limits = {PLAN: continuation.MAX_PLAN_BYTES}
    entries = []
    for row, (selection, result) in zip(plan['supplements'], products):
        ordinal = row['ordinal']
        selection_name = _name('private-selection', ordinal)
        supplement_name = _name('supplement', ordinal)
        selection_raw, raw = canonical(selection), canonical(result)
        require(digest(selection) == row['selection_bytes_sha256']
                and result[supplement.PIN] == row['supplement_sha256']
                and sha256(raw).hexdigest() == row['supplement_bytes_sha256']
                and len(raw) == row['supplement_byte_count'],
                'Exact continuation product differs from plan')
        files[selection_name], files[supplement_name] = selection_raw, raw
        limits[selection_name], limits[supplement_name] = supplement.MAX_SPEC_BYTES, supplement.MAX_BYTES
        entries.append({'ordinal': ordinal, 'original_packet_ordinal': row['original_packet_ordinal'],
                        'packet_sha256': row['packet_sha256'],
                        'selection_name': selection_name, 'selection_bytes_sha256': row['selection_bytes_sha256'],
                        'selection_byte_count': len(selection_raw), 'supplement_name': supplement_name,
                        'supplement_sha256': row['supplement_sha256'],
                        'supplement_bytes_sha256': row['supplement_bytes_sha256'],
                        'supplement_byte_count': len(raw)})
    receipt = {'format': FORMAT, 'continuation_sha256': plan[continuation.PIN],
               'coverage_sha256': plan['coverage_sha256'], 'original_batch_sha256': plan['original_batch_sha256'],
               'specification_bytes_sha256': plan['specification_bytes_sha256'],
               'plan_bytes_sha256': sha256(files[PLAN]).hexdigest(), 'plan_byte_count': len(files[PLAN]),
               'supplement_count': len(entries), 'total_supplement_byte_count': plan['total_supplement_byte_count'],
               'explicitly_selected_source_membership_count': plan['explicitly_selected_source_membership_count'],
               'files': entries, 'private_selection_and_plan_included': True,
               'original_packet_repeated': False, 'provider_invoked': False,
               'coverage_report_modified': False, 'new_session_completed': False,
               'source_truth_verified': False, 'question_answered': False,
               'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    limits[RECEIPT] = MAX_RECEIPT_BYTES
    require(all(0 < len(raw) <= limits[name] for name, raw in files.items()),
            'Continuation package exceeds private artifact limit')
    return files, limits, receipt


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private continuation package preview required')
    plan, products = _material(*args)
    return _files(plan, products)[2]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private continuation package preview required')
    root = clientop._root(Path(target), verify=verify)
    plan, products = _material(*args, extras=[root])
    files, limits, receipt = _files(plan, products)
    require(receipt[PIN] == expected, 'Original private continuation package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, limits[name]) == raw for name, raw in files.items()),
            'Retained private continuation package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def supplement_preview(args, spec_path, spec_pin, ordinal, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit single continuation supplement selection required')
    plan, products = _material(args, spec_path, spec_pin, [target] if target is not None else [])
    chosen = matrix.integer(ordinal, 1, plan['supplement_count']) - 1
    return products[chosen][1]


def supplement_retain(args, spec_path, spec_pin, ordinal, target, expected, *, verify=False, confirmed=False):
    result = supplement_preview(args, spec_path, spec_pin, ordinal, target=target, confirmed=confirmed)
    return source._saved(result, supplement.PIN, target, expected, supplement.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('inventory', 'spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify',
             'package-preview', 'package-export', 'package-verify',
             'supplement-preview', 'supplement-export', 'supplement-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--coverage-index', type=Path, required=True)
        p.add_argument('--coverage-index-sha256', required=True)
        p.add_argument('--coverage-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('spec-'):
            p.add_argument('--membership', nargs=3, action='append', required=True,
                           metavar=('ITEM_ID', 'SOURCE_REFERENCE_SHA256', 'PREVIOUS_MEMBERSHIP_ROW_SHA256'))
            p.add_argument('--mode', choices=supplement.MODES, required=True)
            p.add_argument('--max-supplement-bytes', type=int, required=True)
            p.add_argument('--max-total-supplement-bytes', type=int, required=True)
        elif name != 'inventory':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
        if name.startswith('supplement-'):
            p.add_argument('--ordinal', type=int, required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.coverage_index, a.coverage_index_sha256, a.coverage_sha256)
        if a.operation == 'inventory':
            require(a.show_private_json, 'Explicit private continuation inventory disclosure required')
            result = inventory(*args, confirmed=True)
            field = 'coverage_sha256'
        elif a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            params = (args, a.membership, a.mode, a.max_supplement_bytes, a.max_total_supplement_bytes)
            if a.operation == 'spec-preview':
                _, result = spec_preview(*params, confirmed=True)
            else:
                result = spec_retain(*params, a.output, a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        else:
            params = (args, a.specification, a.specification_sha256)
            if a.operation.startswith('package-'):
                field = PIN
                if a.operation == 'package-preview':
                    result = package_preview(*params, confirmed=True)
                else:
                    result = package_retain(*params, target=a.output, expected=a.expected_sha256,
                                            verify=a.operation == 'package-verify', confirmed=True)
            elif a.operation.startswith('supplement-'):
                field = supplement.PIN
                if a.operation == 'supplement-preview':
                    result = supplement_preview(*params, a.ordinal, confirmed=True)
                else:
                    result = supplement_retain(*params, a.ordinal, a.output, a.expected_sha256,
                                               verify=a.operation == 'supplement-verify', confirmed=True)
            else:
                field = continuation.PIN
                if a.operation == 'preview':
                    result = preview(*params, confirmed=True)
                else:
                    result = retain(*params, target=a.output, expected=a.expected_sha256,
                                    verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private continuation refused; inspect exact coverage, original batch and selection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
