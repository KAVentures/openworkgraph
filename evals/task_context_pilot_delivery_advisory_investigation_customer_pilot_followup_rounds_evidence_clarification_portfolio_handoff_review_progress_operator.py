"""Source-bound inspection of private human review progress.

The package is reproduced against the exact portfolio bindings used
when it was prepared, not a possibly advanced current portfolio.
Explicit later human declarations and reason indices are read locally
and guarded against every original source and prepared artifact.
Nothing is modified or counted as a reconciled coverage session.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator as package
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical


def _bindings(rows):
    require(isinstance(rows, (list, tuple)) and len(rows) <= handoff.MAX_JOBS,
            'Explicit bounded retained human review binding population required')
    parsed, paths, notes = [], [], {}
    seen = set()
    for row in rows:
        require(isinstance(row, (list, tuple)) and len(row) == 6,
                'Complete job, declaration and reason index paths/digests and review digest required')
        ordinal, declaration_path, declaration_pin, reason_path, reason_pin, review_pin = row
        matrix.integer(ordinal, 1, handoff.MAX_JOBS)
        require(ordinal not in seen and matrix.pin(review_pin),
                'Distinct independently retained human review job required')
        seen.add(ordinal)
        declaration_path, reason_path = Path(declaration_path), Path(reason_path)
        raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
        index_raw, index = source._read_canonical(reason_path, reason_pin, reviewop.INDEX_LIMIT)
        reasons = reviewop._index(index, reason_pin, declaration_pin, review.reasons_required(declared))
        paths.extend((declaration_path, reason_path))
        for pin, path in reasons.items():
            require(path not in notes or notes[path] == pin,
                    'Shared exact private reason path must retain the same independent byte digest')
            notes[path] = pin
        parsed.append((ordinal, declaration_path, raw, declared, declaration_pin,
                       reason_path, index_raw, reasons, review_pin))
    require([row[0] for row in parsed] == sorted(seen),
            'Explicit retained review bindings must retain original job order')
    protected = [*paths, *notes]
    operator._separate(protected)
    return parsed, protected


@replay.unchanged_sources
def _material(args, current, spec_path, spec_pin, package_root, package_pin, maximum, bindings, extras=(), *, include_contexts=False):
    require(matrix.pin(package_pin), 'Independent immutable prepared review package digest required')
    root = clientop._root(Path(package_root), verify=True)
    parsed, protected = _bindings(bindings)
    files, limits, receipt, prepared, requested = package._package_material(
        args, current, spec_path, spec_pin, root, maximum, [*protected, *extras], include_prepared=True)
    require(receipt[package.PIN] == package_pin, 'Original prepared review package changed')
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Original prepared private review artifacts differ')
    values = []
    retained_notes = []
    for ordinal, declaration_path, raw, declared, declaration_pin, reason_path, index_raw, reasons, review_pin in parsed:
        actual = reviewop._read_reasons(reasons)
        values.append((ordinal, declared, declaration_pin, actual, review_pin))
        retained_notes.append((reasons, actual))
    result = progress.project(prepared, receipt, package_pin, values)
    for (_, declaration_path, raw, _, _, reason_path, index_raw, _, _), (notes, actual) in zip(parsed, retained_notes):
        require(storage._private_bytes(declaration_path, review.MAX_BYTES) == raw
                and storage._private_bytes(reason_path, reviewop.INDEX_LIMIT) == index_raw
                and reviewop._read_reasons(notes) == actual,
                'Original retained human declaration or reason bytes changed')
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Original prepared private review package changed during inspection')
    clientop.ws.exact_names(root, tuple(limits))
    if include_contexts:
        from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
        from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
        selected = {row[0]: row for row in prepared}
        original = {row['job_ordinal']: row for row in receipt['jobs']}
        contexts, bindings_by_job = {}, {}
        for (ordinal, declaration_path, _, declared, declaration_pin, reason_path, _, _, review_pin), (_, actual) in zip(parsed, retained_notes):
            _, selection, _, _, value, _ = selected[ordinal]
            row = original[ordinal]
            contexts[ordinal] = (value, value[intake.PIN], requested, requested[questionop.PIN],
                                 selection, matrix.digest(selection), declared, declaration_pin, actual)
            # Use the exact independently supplied reason-index byte digest,
            # not a logical identity inferred from a reason file name.
            reason_pin = next(binding[4] for binding in bindings if binding[0] == ordinal)
            bindings_by_job[ordinal] = (root / row['session_name'], row['session_bytes_sha256'],
                                       declaration_path, declaration_pin, reason_path, reason_pin, review_pin)
        return result, contexts, bindings_by_job
    return result


def preview(args, spec_path, spec_pin, package_root, package_pin, maximum, bindings, *,
            current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private retained human review progress required')
    return _material(args, current, spec_path, spec_pin, package_root, package_pin,
                     maximum, bindings, [target] if target is not None else [])


def retain(*args, current=None, target, expected, verify=False, confirmed=False):
    value = preview(*args, current=current, target=target, confirmed=confirmed)
    return source._saved(value, progress.PIN, target, expected, progress.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        handoffop._portfolio_flags(p)
        handoffop._recipient_flags(p)
        p.add_argument('--return-archive', type=Path, required=True)
        p.add_argument('--return-archive-sha256', required=True)
        p.add_argument('--selection', type=Path, required=True)
        p.add_argument('--selection-sha256', required=True)
        p.add_argument('--prepared-review-package', type=Path, required=True)
        p.add_argument('--prepared-review-package-sha256', required=True)
        p.add_argument('--max-total-bytes', type=int, required=True)
        p.add_argument('--review', nargs=6, action='append', default=[],
                       metavar=('JOB', 'DECLARATION', 'DECLARATION_SHA256',
                                'REASON_INDEX', 'REASON_INDEX_SHA256', 'REVIEW_SHA256'))
        handoffop._confirmation(p)
        if name != 'preview':
            handoffop._output(p)
    a = parser.parse_args(argv)
    try:
        args, current = handoffop._portfolio_args(a)
        queue_args = (args, a.portfolio_sha256, a.handoff, a.handoff_sha256, a.original_packet,
                      a.return_archive, a.return_archive_sha256)
        bindings = [(int(ordinal), Path(declaration), declaration_pin, Path(reason), reason_pin, review_pin)
                    for ordinal, declaration, declaration_pin, reason, reason_pin, review_pin in a.review]
        params = (queue_args, a.selection, a.selection_sha256, a.prepared_review_package,
                  a.prepared_review_package_sha256, a.max_total_bytes, bindings)
        if a.operation == 'preview':
            result = preview(*params, current=current, confirmed=True)
        else:
            result = retain(*params, current=current, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[progress.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private review progress refused; inspect exact prepared package and human review bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
