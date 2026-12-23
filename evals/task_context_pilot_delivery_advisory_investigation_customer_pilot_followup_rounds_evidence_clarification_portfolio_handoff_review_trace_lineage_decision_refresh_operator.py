"""Independently reproduce previous and new lineage for explicit decision refresh.

Original retained single-declaration or collation decision packages are
immutable. A new review/trace/portfolio observation invalidates the old
ordinary selection. The refreshed selection is produced only from a new
explicit human decision for each previously resolved job.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append_operator as originop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

CHOICES = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-refresh-choices.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-refresh-package.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_decision_refresh_package_sha256'
STATUS = 'private-decision-refresh-status.json'
DECISIONS = 'private-decision-refresh-selection.json'
RESULT = 'private-decision-refresh-result.json'
SELECTION = 'private-decision-refresh-append-selection.json'
RECEIPT = 'private-decision-refresh-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 64 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(old_args, new_args, current, old_latest, new_latest, source_path, source_pin, extras=()):
    require(isinstance(old_args, (tuple, list)) and isinstance(new_args, (tuple, list))
            and len(old_args) == len(new_args) == 5
            and tuple(old_args[0][:6]) == tuple(new_args[0][:6]),
            'Previous and new lineage must bind the same original review preparation')
    source_path = Path(source_path)
    raw, descriptor = reviewop._read(source_path, source_pin, originop.MAX_SPEC_BYTES)
    kind, root, origin_pin, maximum, origin, paths = originop.validate_specification(descriptor, source_pin)
    protected = [source_path, *extras]
    operator._separate([*paths, *protected])
    old_result, result_pin, selection, selection_pin, retained = originop._origin(
        old_args, current, old_latest, kind, root, origin_pin, maximum, origin,
        protected, allow_empty=True)
    require(old_result['trace_lineage_sha256'] == descriptor['trace_lineage_sha256'],
            'Previous decision package binds a different retained lineage')
    # The same immutable trace packages and review inputs may legitimately
    # occur in both observations. Each observation guards its own source
    # inputs and every output/origin path; no cross-observation path alias
    # is assumed to prove source identity or chronology.
    old, old_inputs = reviewop._lineage(old_args, current, old_latest, [*paths, *protected])
    require(old[lineage.PIN] == descriptor['trace_lineage_sha256'],
            'Previous source-bound lineage differs from retained decision')
    new, new_inputs = reviewop._lineage(new_args, current, new_latest, [*paths, *protected])
    result = refresh.project(kind, old_result, result_pin, origin_pin,
                             old, old[lineage.PIN], selection, selection_pin, new, new[lineage.PIN])
    repeated = (old_args, current, old_latest, kind, root, origin_pin, maximum, origin, protected,
                old_result, result_pin, selection, selection_pin, retained,
                old_inputs, new_inputs, source_path, raw)
    _repeat(*repeated)
    return new, result, repeated


def _repeat(old_args, current, old_latest, kind, root, origin_pin, maximum, origin, protected,
            old_result, result_pin, selection, selection_pin, retained, old_inputs, new_inputs,
            source_path, raw):
    lineageop._repeat(*old_inputs)
    lineageop._repeat(*new_inputs)
    reconcileop._repeat(*retained)
    reviewop._repeat(source_path, raw, originop.MAX_SPEC_BYTES)
    again = originop._origin(old_args, current, old_latest, kind, root, origin_pin, maximum,
                             origin, protected, allow_empty=True)
    require(again[:4] == (old_result, result_pin, selection, selection_pin),
            'Original retained human decision sources changed during refresh')
    lineageop._repeat(*old_inputs)
    lineageop._repeat(*new_inputs)
    reviewop._repeat(source_path, raw, originop.MAX_SPEC_BYTES)


def preview(old_args, new_args, source_path, source_pin, *, current=None, old_latest=None,
            new_latest=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private changed-lineage decision refresh required')
    return _context(old_args, new_args, current, old_latest, new_latest, source_path, source_pin,
                    [Path(target)] if target is not None else [])[1]


def status_retain(*args, current=None, old_latest=None, new_latest=None, target, expected,
                  verify=False, confirmed=False):
    result = preview(*args, current=current, old_latest=old_latest, new_latest=new_latest,
                     target=target, confirmed=confirmed)
    require(matrix.pin(expected) and result[refresh.PIN] == expected,
            'Independent exact private refresh status preview required')
    raw = canonical(result)
    if not verify:
        operator._save(Path(target), raw, refresh.MAX_BYTES)
    reviewop._repeat(target, raw, refresh.MAX_BYTES)
    return result


def choices_value(status_pin, choices, arrival):
    require(matrix.pin(status_pin) and isinstance(choices, (list, tuple))
            and 1 <= len(choices) <= view.MAX_JOBS and isinstance(arrival, (list, tuple)),
            'Explicit bounded fresh human decision inputs required')
    rows = []
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == 5,
                'Exact job, refresh row, decision and nullable occurrence required')
        number, row_pin, action, package, occurrence_pin = choice
        matrix.integer(number, 1, view.MAX_JOBS)
        require(matrix.pin(row_pin) and action in refresh.ACTIONS, 'Explicit exact fresh human decision required')
        rows.append({'job_ordinal': number, 'refresh_job_row_sha256': row_pin, 'decision': action,
                     'package_ordinal': package, 'occurrence_row_sha256': occurrence_pin})
    result = {'format': CHOICES, 'decision_refresh_sha256': status_pin, 'jobs': rows,
              'declared_arrival_job_ordinals': list(arrival)}
    require(len(canonical(result)) <= refresh.MAX_SPEC_BYTES, 'Private refresh choices exceed byte budget')
    return result


def _choices(value, expected, status_pin):
    matrix.exact(value, ('format', 'decision_refresh_sha256', 'jobs', 'declared_arrival_job_ordinals'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == CHOICES
            and value['decision_refresh_sha256'] == status_pin and isinstance(value['jobs'], list),
            'Exact private refreshed human choices file required')
    fields = ('job_ordinal', 'refresh_job_row_sha256', 'decision', 'package_ordinal', 'occurrence_row_sha256')
    choices = []
    for row in value['jobs']:
        matrix.exact(row, fields)
        choices.append(tuple(row[key] for key in fields))
    arrival = value['declared_arrival_job_ordinals']
    require(choices_value(status_pin, choices, arrival) == value, 'Exact refreshed human choices differ')
    return choices, arrival


def selection_preview(old_args, new_args, source_path, source_pin, status_pin, choices_path, choices_pin, *,
                      current=None, old_latest=None, new_latest=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private fresh human decisions required')
    choices_path = Path(choices_path)
    raw, value = reviewop._read(choices_path, choices_pin, refresh.MAX_SPEC_BYTES)
    choices, arrival = _choices(value, choices_pin, status_pin)
    new, status, repeated = _context(old_args, new_args, current, old_latest, new_latest, source_path,
                                     source_pin, [choices_path, *([Path(target)] if target is not None else [])])
    spec = refresh.selection(status, status_pin, new, new[lineage.PIN], choices, arrival)
    pin = digest(spec)
    result, ordinary = refresh.resolve(status, status_pin, new, new[lineage.PIN], spec, pin)
    reviewop._repeat(choices_path, raw, refresh.MAX_SPEC_BYTES)
    _repeat(*repeated)
    return spec, {'refresh_selection_bytes_sha256': pin, 'decision_refresh_sha256': status_pin,
                  'refresh_result_sha256': result[refresh.RESULT_PIN],
                  'ordinary_lineage_selection_bytes_sha256': digest(ordinary) if ordinary is not None else None,
                  'selected_job_count': result['selected_job_count'],
                  'execution_authorized': False, 'external_distribution_authorized': False}


def selection_retain(*args, current=None, old_latest=None, new_latest=None, target, expected,
                     verify=False, confirmed=False):
    spec, receipt = selection_preview(*args, current=current, old_latest=old_latest, new_latest=new_latest,
                                      target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['refresh_selection_bytes_sha256'] == expected,
            'Original exact refresh selection preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, refresh.MAX_SPEC_BYTES)
    reviewop._repeat(target, raw, refresh.MAX_SPEC_BYTES)
    return receipt


def _package(status, spec, spec_pin, result, ordinary, source_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    files = {STATUS: canonical(status), DECISIONS: canonical(spec), RESULT: canonical(result)}
    limits = {STATUS: refresh.MAX_BYTES, DECISIONS: refresh.MAX_SPEC_BYTES,
              RESULT: refresh.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
    if ordinary is not None:
        require(digest(ordinary) == result['ordinary_lineage_selection_bytes_sha256'],
                'Exact fresh ordinary selection differs')
        files[SELECTION] = canonical(ordinary)
        limits[SELECTION] = lineage.MAX_SPEC_BYTES
    receipt = {
        'format': FORMAT, 'original_decision_source_bytes_sha256': source_pin,
        'previous_decision_package_sha256': status['previous_decision_package_sha256'],
        'previous_trace_lineage_sha256': status['previous_trace_lineage_sha256'],
        'current_trace_lineage_sha256': status['current_trace_lineage_sha256'],
        'decision_refresh_sha256': status[refresh.PIN], 'refresh_selection_bytes_sha256': spec_pin,
        'refresh_result_sha256': result[refresh.RESULT_PIN],
        'ordinary_lineage_selection_bytes_sha256': result['ordinary_lineage_selection_bytes_sha256'],
        'append_selection_available': ordinary is not None,
        'selected_job_count': result['selected_job_count'], 'deferred_job_count': result['deferred_job_count'],
        'outside_previous_scope_count': result['outside_previous_scope_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                  for name, raw in sorted(files.items())],
        'previous_lineage_reproduced': True, 'current_lineage_reproduced': True,
        'original_decision_source_reproduced': True, 'atomic_source_snapshot_established': False,
        **dict.fromkeys(refresh.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(limits) and all(0 < len(raw) <= limits[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Complete private decision refresh package exceeds byte budget')
    return files, limits, receipt


@replay.unchanged_sources
def _material(old_args, new_args, current, old_latest, new_latest, source_path, source_pin,
              selection_path, selection_pin, maximum, extras=()):
    path = Path(selection_path)
    raw, spec = reviewop._read(path, selection_pin, refresh.MAX_SPEC_BYTES)
    new, status, repeated = _context(old_args, new_args, current, old_latest, new_latest, source_path,
                                     source_pin, [path, *extras])
    result, ordinary = refresh.resolve(status, status[refresh.PIN], new, new[lineage.PIN], spec, selection_pin)
    package = _package(status, spec, selection_pin, result, ordinary, source_pin, maximum)
    reviewop._repeat(path, raw, refresh.MAX_SPEC_BYTES)
    _repeat(*repeated)
    return package


def package_preview(old_args, new_args, source_path, source_pin, selection_path, selection_pin, maximum, *,
                    current=None, old_latest=None, new_latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private decision refresh package preview required')
    return _material(old_args, new_args, current, old_latest, new_latest, source_path, source_pin,
                     selection_path, selection_pin, maximum)[2]


def package_retain(old_args, new_args, source_path, source_pin, selection_path, selection_pin, maximum, *,
                   current=None, old_latest=None, new_latest=None, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact refresh package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt = _material(old_args, new_args, current, old_latest, new_latest, source_path,
                                       source_pin, selection_path, selection_pin, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact private refresh package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    reconcileop._repeat(root, files, limits)
    return receipt


def _flags(parser):
    reviewop._flags(parser)
    parser.add_argument('--next-observation-index', type=Path, required=True)
    parser.add_argument('--next-observation-index-sha256', required=True)
    parser.add_argument('--next-reproduction-sha256', required=True)
    parser.add_argument('--next-trace-package-index', type=Path, required=True)
    parser.add_argument('--next-trace-package-index-sha256', required=True)
    parser.add_argument('--next-coverage-index', type=Path)
    parser.add_argument('--next-coverage-index-sha256')
    parser.add_argument('--next-coverage-sha256')
    parser.add_argument('--next-portfolio-sha256', required=True)
    parser.add_argument('--decision-source', type=Path, required=True)
    parser.add_argument('--decision-source-sha256', required=True)


def _arguments(a):
    old, current, old_latest = reviewop._arguments(a)
    new_history = (*old[0][:6], a.next_observation_index, a.next_observation_index_sha256)
    new = (new_history, a.next_reproduction_sha256, a.next_trace_package_index,
           a.next_trace_package_index_sha256, a.next_portfolio_sha256)
    new_latest = (a.next_coverage_index, a.next_coverage_index_sha256, a.next_coverage_sha256)
    require(all(value is None for value in new_latest) or all(value is not None for value in new_latest),
            'Supply all next coverage bindings or none')
    return old, new, current, old_latest, new_latest if new_latest[0] is not None else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for family in ('status', 'selection', 'package'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            _flags(p)
            if family == 'selection':
                p.add_argument('--refresh-sha256', required=True)
                p.add_argument('--choices', type=Path, required=True)
                p.add_argument('--choices-sha256', required=True)
            if family == 'package':
                p.add_argument('--refresh-selection', type=Path, required=True)
                p.add_argument('--refresh-selection-sha256', required=True)
                p.add_argument('--max-package-bytes', type=int, required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        old, new, current, old_latest, new_latest = _arguments(a)
        family, operation = a.operation.split('-')
        common = {'current': current, 'old_latest': old_latest, 'new_latest': new_latest, 'confirmed': True}
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        params = (old, new, a.decision_source, a.decision_source_sha256)
        if family == 'status':
            field = refresh.PIN
            result = (preview(*params, **common) if operation == 'preview'
                      else status_retain(*params, **common, **retention))
        elif family == 'selection':
            params = (*params, a.refresh_sha256, a.choices, a.choices_sha256)
            field = 'refresh_selection_bytes_sha256'
            if operation == 'preview':
                _, result = selection_preview(*params, **common)
            else:
                result = selection_retain(*params, **common, **retention)
        else:
            params = (*params, a.refresh_selection, a.refresh_selection_sha256, a.max_package_bytes)
            field = PIN
            result = (package_preview(*params, **common) if operation == 'preview'
                      else package_retain(*params, **common, **retention))
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private decision refresh refused; inspect exact previous and current lineage and decisions.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
