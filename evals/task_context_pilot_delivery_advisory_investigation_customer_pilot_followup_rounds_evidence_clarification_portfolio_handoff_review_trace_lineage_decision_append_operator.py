"""Source-reproduced human-decision-to-append custody package.

Both supported origin kinds must reproduce the retained decision package,
not just its detached ordinary selection. The authoritative portfolio
append is built against the same independently current lineage. A new
exclusive directory preserves the standard append artifacts plus an
audit of every selected, deferred and outside-scope prepared job.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation_operator as collationop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_render as render
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as audit
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-append-source.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-append-package.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_decision_append_package_sha256'
AUDIT = 'private-lineage-decision-append-audit.json'
RECEIPT = 'private-lineage-decision-append-receipt.json'
MAX_SPEC_BYTES = 64 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 256 * 1024 * 1024
LIMITS = {**lineageop.LIMITS, AUDIT: audit.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
COMMON = ('format', 'kind', 'trace_lineage_sha256', 'decision_package_path',
          'decision_package_sha256', 'maximum_decision_package_bytes')
SINGLE = ('scope_path', 'scope_bytes_sha256', 'review_package_path', 'review_package_sha256',
          'maximum_review_bytes', 'declaration_path', 'declaration_bytes_sha256')
COLLATED = ('worksheet_index_path', 'worksheet_index_bytes_sha256',
            'resolution_path', 'resolution_bytes_sha256')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def specification(kind, lineage_pin, decision_root, decision_pin, decision_maximum, origin):
    require(kind in audit.KINDS, 'Explicit supported human decision provenance kind required')
    fields = SINGLE if kind == audit.KINDS[0] else COLLATED
    require(isinstance(origin, (list, tuple)) and len(origin) == len(fields),
            'Complete exact originating human decision bindings required')
    result = dict(zip(COMMON, (SPEC, kind, lineage_pin, decision_root, decision_pin, decision_maximum)))
    result.update(dict(zip(fields, origin)))
    for key in (*COMMON, *fields):
        if key.endswith('_path') and isinstance(result[key], Path):
            result[key] = str(result[key])
    validate_specification(result, digest(result))
    return result


def validate_specification(value, expected):
    require(isinstance(value, dict) and value.get('kind') in audit.KINDS,
            'Explicit supported human decision provenance kind required')
    kind = value['kind']
    fields = SINGLE if kind == audit.KINDS[0] else COLLATED
    matrix.exact(value, (*COMMON, *fields))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == SPEC and len(canonical(value)) <= MAX_SPEC_BYTES,
            'Independent exact private decision append source required')
    paths = {}
    for key in (*COMMON, *fields):
        if key.endswith('_sha256'):
            require(matrix.pin(value[key]), 'Independent exact decision source digest required')
        elif key.endswith('_path'):
            paths[key] = historyop._path(value[key])
    operator._separate(list(paths.values()))
    maximum = matrix.integer(value['maximum_decision_package_bytes'], 1,
                             reviewop.MAX_PACKAGE_BYTES if kind == audit.KINDS[0] else collationop.MAX_PACKAGE_BYTES)
    if kind == audit.KINDS[0]:
        matrix.integer(value['maximum_review_bytes'], 1, render.MAX_PACKAGE)
    args = tuple(paths[key] if key in paths else value[key] for key in fields)
    return kind, paths['decision_package_path'], value['decision_package_sha256'], maximum, args, tuple(paths.values())


def _origin(args, current, latest, kind, root, expected, maximum, origin, extras, *, allow_empty=False):
    root = clientop._root(root, verify=True)
    if kind == audit.KINDS[0]:
        files, limits, receipt = reviewop._decision(args, current, latest, *origin, maximum, [root, *extras])
        receipt_pin, result_name, selection_name = reviewop.PIN, reviewop.RESULT, reviewop.SELECTION
        result_pin = 'decision_result_sha256'
        field = decision.PIN
    else:
        files, limits, receipt = collationop._material(args, current, latest, *origin, maximum, [root, *extras])
        receipt_pin, result_name, selection_name = collationop.PIN, collationop.RESULT, collationop.SELECTION
        result_pin = 'collation_result_sha256'
        field = collation.RESULT_PIN
    has_selection = selection_name in files
    require(receipt[receipt_pin] == expected and receipt['append_selection_available'] is has_selection
            and (receipt['selected_job_count'] > 0) is has_selection
            and (has_selection or allow_empty is True),
            'Exact retained human decision package with explicit required selection availability')
    reconcileop._repeat(root, files, limits)
    result = json.loads(files[result_name])
    selection = json.loads(files[selection_name]) if has_selection else None
    selection_pin = digest(selection) if has_selection else None
    require(result[field] == receipt[result_pin]
            and selection_pin == receipt['ordinary_lineage_selection_bytes_sha256']
            and canonical(result) == files[result_name]
            and (not has_selection or canonical(selection) == files[selection_name]),
            'Exact originating human decision result or ordinary selection differs')
    return result, result[field], selection, selection_pin, (root, files, limits)


def _assemble(kind, origin_pin, source_pin, decision_result, result_pin, status, selection,
              selection_pin, material, history_pin, index_pin, append_maximum, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    standard, append_receipt = lineageop._package(status, selection, selection_pin, material,
                                                  history_pin, index_pin, append_maximum)
    _, _, next_portfolio, transition = material
    report = audit.project(kind, decision_result, result_pin, origin_pin, status,
                           status[lineage.PIN], selection, selection_pin, next_portfolio, transition)
    require(report['new_session_count'] == append_receipt['new_session_count']
            and report['next_portfolio_sha256'] == append_receipt['current_portfolio_sha256']
            and report['previous_portfolio_sha256'] == append_receipt['previous_portfolio_sha256'],
            'Exact custody audit and ordinary append receipt differ')
    files = {**standard, AUDIT: canonical(report)}
    receipt = {
        'format': FORMAT, 'decision_provenance_kind': kind, 'decision_source_bytes_sha256': source_pin,
        'original_decision_package_sha256': origin_pin, 'original_decision_result_sha256': result_pin,
        'ordinary_lineage_selection_bytes_sha256': selection_pin,
        'ordinary_lineage_append_package_sha256': append_receipt[lineageop.PIN],
        'decision_append_audit_sha256': report[audit.PIN],
        'previous_portfolio_sha256': report['previous_portfolio_sha256'],
        'next_portfolio_sha256': report['next_portfolio_sha256'],
        'next_coverage_index_bytes_sha256': append_receipt['next_coverage_index_bytes_sha256'],
        'next_coverage_sha256': report['next_coverage_sha256'],
        'portfolio_transition_sha256': report['portfolio_transition_sha256'],
        'new_session_count': report['new_session_count'],
        'explicitly_deferred_job_count': report['explicitly_deferred_job_count'],
        'outside_decision_scope_count': report['outside_decision_scope_count'],
        'maximum_append_bytes': append_maximum, 'maximum_package_bytes': maximum,
        'payload_byte_count': sum(map(len, files.values())),
        'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                  for name, raw in sorted(files.items())],
        'original_decision_package_source_reproduced': True,
        'authoritative_portfolio_transition_reproduced': True,
        'ordinary_append_artifacts_preserved': True,
        **dict.fromkeys(audit.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(LIMITS) and all(0 < len(raw) <= LIMITS[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Complete private decision append custody package exceeds byte budget')
    return files, receipt


@replay.unchanged_sources
def _material(args, current, latest, source_path, source_pin, append_maximum, maximum, extras=()):
    source_path = Path(source_path)
    raw, spec = reviewop._read(source_path, source_pin, MAX_SPEC_BYTES)
    kind, root, origin_pin, decision_maximum, origin, paths = validate_specification(spec, source_pin)
    operator._separate([source_path, *paths, *extras])
    protected = [source_path, *extras]
    result, result_pin, selection, selection_pin, original = _origin(
        args, current, latest, kind, root, origin_pin, decision_maximum, origin, protected)
    require(result['trace_lineage_sha256'] == spec['trace_lineage_sha256'],
            'Original retained human decision binds a different lineage')
    history, history_pin, index, index_pin, portfolio_pin = args
    # Reproduce the independently current lineage. The ordinary selection
    # stays in memory because its original private package was reproduced
    # above; it must not be copied out as an unbound detached selection.
    status, bindings, _, portfolio_args, latest_current, lineage_inputs = lineageop._context(
        history, current, history_pin, index, index_pin, latest, portfolio_pin, [*paths, *protected])
    require(status[lineage.PIN] == spec['trace_lineage_sha256'],
            'Exact independently current lineage changed after human decision reproduction')
    chosen = lineage.validate_selection(status, status[lineage.PIN], selection, selection_pin)
    selected = [bindings[row['package_ordinal'], row['job_ordinal']] for row in chosen]
    material = portfolioop._append_material(portfolio_args, selected, portfolio_pin, latest_current,
                                            [Path(index), Path(history[6]), *paths, *protected])
    files, receipt = _assemble(kind, origin_pin, source_pin, result, result_pin, status, selection,
                               selection_pin, material, history_pin, index_pin, append_maximum, maximum)
    lineageop._repeat(*lineage_inputs)
    reconcileop._repeat(*original)
    reviewop._repeat(source_path, raw, MAX_SPEC_BYTES)
    # Rerun the originating source reproduction after the append projection.
    # This verifies the actual declarations and review files, not only the
    # output receipt. The sequential checks are not a transactional snapshot.
    second = _origin(args, current, latest, kind, root, origin_pin, decision_maximum, origin, protected)
    require(second[:4] == (result, result_pin, selection, selection_pin),
            'Original human decision sources changed during append projection')
    reconcileop._repeat(*original)
    reviewop._repeat(source_path, raw, MAX_SPEC_BYTES)
    return files, receipt


def preview(args, source_path, source_pin, append_maximum, maximum, *,
            current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private human decision append preview required')
    return _material(args, current, latest, source_path, source_pin, append_maximum, maximum)[1]


def retain(args, source_path, source_pin, append_maximum, maximum, *,
           current=None, latest=None, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Independent exact private human decision append preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(args, current, latest, source_path, source_pin, append_maximum, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact decision append custody preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    reconcileop._repeat(root, files, LIMITS)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        reviewop._flags(p)
        p.add_argument('--decision-source', type=Path, required=True)
        p.add_argument('--decision-source-sha256', required=True)
        p.add_argument('--max-append-bytes', type=int, required=True)
        p.add_argument('--max-package-bytes', type=int, required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, current, latest = reviewop._arguments(a)
        params = (args, a.decision_source, a.decision_source_sha256, a.max_append_bytes, a.max_package_bytes)
        common = {'current': current, 'latest': latest, 'confirmed': True}
        result = (preview(*params, **common) if a.operation == 'preview'
                  else retain(*params, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', **common))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private decision append refused; inspect exact source, decision, current lineage and transition.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
