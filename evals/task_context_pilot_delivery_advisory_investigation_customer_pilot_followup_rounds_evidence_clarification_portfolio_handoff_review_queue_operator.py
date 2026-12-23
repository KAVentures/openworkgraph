"""Source-bound private human review queue and batch session initialization.

A portable handoff and its raw return archive are independently verified.
The local portfolio is then reproduced against its actual original sources.
Only explicitly selected ready rows may initialize new sessions. The
new private package contains separate session inputs and untouched blank
declarations, never a completed human disposition or updated coverage.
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
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns_operator as returnsop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-review-package.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_review_package_sha256'
RECEIPT = 'private-review-package-receipt.json'
QUEUE = 'private-review-queue.json'
SELECTION = 'private-review-selection.json'
MAX_RECEIPT_BYTES = 128 * 1024
MIN_BYTES = 64 * 1024
MAX_BYTES = 128 * 1024 * 1024
ROLES = {'private-selection': supplement.MAX_SPEC_BYTES, 'supplement': supplement.MAX_BYTES,
         'response': response.MAX_BYTES, 'session': session.MAX_BYTES,
         'private-intake': intake.MAX_BYTES, 'blank-review': review.MAX_BYTES}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _material(args, current, portfolio_pin, handoff_root, handoff_pin, original_packets,
              archive_root, archive_pin, extras=(), *, include_requested=False):
    handoff_root, archive_root = Path(handoff_root), Path(archive_root)
    manifest, pairs, retained = handoffop._read(handoff_root, handoff_pin, original_packets,
                                                [archive_root, *extras])
    archive, archived = returnsop._archive(archive_root, archive_pin, manifest, handoff_pin, pairs)
    # Guard the entire portable and archived input roots in the private
    # reproduction, including independently supplied packet paths. These
    # paths must not alias any coordinator source or output population.
    independent = [Path(row[0]) for row in original_packets]
    report, products, packets, material, requested, anchor = portfolioop._material(
        *args, current=current, extras=[handoff_root, archive_root, *independent, *extras],
        review_material=True)
    value, payloads = queue._context(report, portfolio_pin, products, packets, material, requested,
                                     manifest, handoff_pin, pairs, archive, archive_pin, archived[2])
    returnsop._repeat_archive(archived)
    handoffop._repeat(retained)
    return (value, payloads, anchor, requested) if include_requested else (value, payloads, anchor)


def preview(*args, current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit local private review queue inspection required')
    return _material(args[0], current, *args[1:], extras=[target] if target is not None else [])[0]


def retain(*args, current=None, target, expected, verify=False, confirmed=False):
    result = preview(*args, current=current, target=target, confirmed=confirmed)
    return source._saved(result, queue.PIN, target, expected, queue.MAX_BYTES, verify)


def candidates(*args, current=None, confirmed=False):
    result = preview(*args, current=current, confirmed=confirmed)
    return {'review_queue_sha256': result[queue.PIN],
            'ready_for_human_review_count': result['ready_for_human_review_count'],
            'jobs': [{'job_ordinal': row['job_ordinal'], 'queue_row_sha256': digest(row),
                      'claim_count': row['claim_count'], 'citation_count': row['citation_count'],
                      'packet_sha256': row['packet_sha256'], 'supplement_sha256': row['supplement_sha256']}
                     for row in result['jobs'] if row['state'] == queue.STATES[1]],
            'human_review_automatically_performed': False, 'coverage_modified': False,
            'execution_authorized': False, 'external_distribution_authorized': False}


def selection_preview(args, queue_pin, choices, *, current=None, target=None, confirmed=False):
    result = preview(*args, current=current, target=target, confirmed=confirmed)
    spec = queue.selection(result, queue_pin, choices)
    # Validate date metadata even during specification authoring.
    for row in spec['jobs']:
        review.dates._date(row['declared_review_date'])
    return spec, {'selection_bytes_sha256': digest(spec), 'review_queue_sha256': queue_pin,
                  'selected_job_count': len(spec['jobs']), 'human_review_automatically_performed': False,
                  'execution_authorized': False, 'external_distribution_authorized': False}


def selection_retain(args, queue_pin, choices, *, current=None, target, expected, verify=False, confirmed=False):
    spec, receipt = selection_preview(args, queue_pin, choices, current=current, target=target,
                                      confirmed=confirmed)
    reviewop._save_value(spec, target, expected, queue.MAX_SPEC_BYTES, verify)
    return receipt


def _name(role, ordinal):
    require(role in ROLES, 'Unknown fixed private review artifact role')
    return role + '-' + str(matrix.integer(ordinal, 1, handoff.MAX_JOBS)).zfill(2) + '.json'


def _package(result, payloads, anchor, spec, spec_pin, root, maximum):
    matrix.integer(maximum, MIN_BYTES, MAX_BYTES)
    prepared = queue.templates(result, result[queue.PIN], payloads, spec, spec_pin)
    files = {QUEUE: canonical(result), SELECTION: canonical(spec)}
    limits = {QUEUE: queue.MAX_BYTES, SELECTION: queue.MAX_SPEC_BYTES}
    entries = []
    for ordinal, selection, extra, returned, value, blank in prepared:
        row = result['jobs'][ordinal - 1]
        selection_name = _name('private-selection', ordinal)
        supplement_name = _name('supplement', ordinal)
        response_name = _name('response', ordinal)
        new_args = (anchor[0], anchor[1], row['packet_sha256'],
                    root / selection_name, row['selection_bytes_sha256'],
                    root / supplement_name, row['supplement_sha256'],
                    root / response_name, row['archived_response_sha256'])
        descriptor = session.specification(new_args, value[intake.PIN])
        descriptor_pin = digest(descriptor)
        require(session.arguments(descriptor, descriptor_pin) == (new_args, value[intake.PIN]),
                'New exact handoff review session failed descriptor round trip')
        values = {'private-selection': selection, 'supplement': extra, 'response': returned,
                  'session': descriptor, 'private-intake': value, 'blank-review': blank}
        artifacts = []
        for role, artifact in values.items():
            name = _name(role, ordinal)
            raw = canonical(artifact)
            require(0 < len(raw) <= ROLES[role], 'Private review artifact exceeds byte limit')
            files[name], limits[name] = raw, ROLES[role]
            artifacts.append({'role': role, 'name': name, 'byte_count': len(raw),
                              'bytes_sha256': sha256(raw).hexdigest()})
        entries.append({'job_ordinal': ordinal, 'packet_sha256': row['packet_sha256'],
                        'supplement_sha256': row['supplement_sha256'],
                        'response_sha256': row['archived_response_sha256'],
                        'clarification_intake_sha256': value[intake.PIN],
                        'session_name': _name('session', ordinal),
                        'session_bytes_sha256': descriptor_pin,
                        'blank_review_name': _name('blank-review', ordinal),
                        'blank_review_bytes_sha256': digest(blank),
                        'claim_count': value['claim_count'], 'citation_count': value['citation_count'],
                        'files': artifacts, 'human_review_completed': False})
    receipt = {'format': FORMAT, 'review_queue_sha256': result[queue.PIN],
               'selection_bytes_sha256': spec_pin, 'handoff_sha256': result['handoff_sha256'],
               'return_archive_sha256': result['return_archive_sha256'],
               'portfolio_sha256': result['portfolio_sha256'],
               'original_job_count': result['original_job_count'],
               'ready_job_count': result['ready_for_human_review_count'],
               'selected_job_count': len(entries),
               'ready_jobs_not_selected_count': result['ready_for_human_review_count'] - len(entries),
               'selected_claim_count': sum(row['claim_count'] for row in entries),
               'selected_citation_count': sum(row['citation_count'] for row in entries),
               'jobs': entries, 'max_total_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in files.items()],
               'private_source_paths_included_in_descriptors': True,
               'output_location_bound': True, 'untrusted_proposal_text_included_in_private_intake': True,
               'blank_declarations_only': True, 'prior_human_review_transferred': False,
               'human_review_completed': False, 'coverage_modified': False, 'source_truth_verified': False,
               'question_answered': False, 'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT], limits[RECEIPT] = canonical(receipt), MAX_RECEIPT_BYTES
    require(all(0 < len(raw) <= limits[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Private review package exceeds total byte budget; no selected jobs silently omitted')
    return files, limits, receipt


def _package_material(args, current, spec_path, spec_pin, root, maximum, extras=(), *, include_prepared=False):
    raw, spec = source._read_canonical(spec_path, spec_pin, queue.MAX_SPEC_BYTES)
    value, payloads, anchor, requested = _material(
        args[0], current, *args[1:], extras=[spec_path, root, *extras], include_requested=True)
    files, limits, receipt = _package(value, payloads, anchor, spec, spec_pin, root, maximum)
    require(storage._private_bytes(Path(spec_path), queue.MAX_SPEC_BYTES) == raw,
            'Original retained review selection changed')
    if include_prepared:
        prepared = queue.templates(value, value[queue.PIN], payloads, spec, spec_pin)
        return files, limits, receipt, prepared, requested
    return files, limits, receipt


def package_preview(args, spec_path, spec_pin, *, current=None, target, maximum, confirmed=False):
    require(confirmed is True, 'Explicit private review package preview required')
    root = clientop._root(Path(target), verify=False)
    return _package_material(args, current, spec_path, spec_pin, root, maximum)[2]


def package_retain(args, spec_path, spec_pin, *, current=None, target, maximum, expected,
                   verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private review package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt = _package_material(args, current, spec_path, spec_pin, root, maximum)
    require(receipt[PIN] == expected, 'Original private review package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Retained private review package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('preview', 'export', 'verify', 'candidates', 'selection-preview', 'selection-export',
             'selection-verify', 'package-preview', 'package-export', 'package-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        handoffop._portfolio_flags(p)
        handoffop._recipient_flags(p)
        p.add_argument('--return-archive', type=Path, required=True)
        p.add_argument('--return-archive-sha256', required=True)
        handoffop._confirmation(p)
        if name.startswith('selection-'):
            p.add_argument('--queue-sha256', required=True)
            p.add_argument('--job', nargs=5, action='append', required=True,
                           metavar=('JOB', 'ROW_SHA256', 'REVIEW_ID', 'REVIEWER_LABEL', 'DECLARED_DATE'))
        if name.startswith('package-'):
            p.add_argument('--selection', type=Path, required=True)
            p.add_argument('--selection-sha256', required=True)
            p.add_argument('--max-total-bytes', type=int, required=True)
        if name.endswith(('export', 'verify')):
            handoffop._output(p)
        elif name == 'package-preview':
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        args, current = handoffop._portfolio_args(a)
        params = (args, a.portfolio_sha256, a.handoff, a.handoff_sha256, a.original_packet,
                  a.return_archive, a.return_archive_sha256)
        if a.operation == 'candidates':
            require(a.show_private_json, 'Explicit private candidate disclosure required')
            result = candidates(*params, current=current, confirmed=True)
            field = 'review_queue_sha256'
        elif a.operation.startswith('selection-'):
            choices = [(int(ordinal), pin, review_id, reviewer, date)
                       for ordinal, pin, review_id, reviewer, date in a.job]
            field = 'selection_bytes_sha256'
            if a.operation == 'selection-preview':
                _, result = selection_preview(params, a.queue_sha256, choices, current=current, confirmed=True)
            else:
                result = selection_retain(params, a.queue_sha256, choices, current=current, target=a.output,
                                          expected=a.expected_sha256, verify=a.operation == 'selection-verify',
                                          confirmed=True)
        elif a.operation.startswith('package-'):
            field = PIN
            common = {'current': current, 'target': a.output, 'maximum': a.max_total_bytes, 'confirmed': True}
            if a.operation == 'package-preview':
                result = package_preview(params, a.selection, a.selection_sha256, **common)
            else:
                result = package_retain(params, a.selection, a.selection_sha256, expected=a.expected_sha256,
                                        verify=a.operation == 'package-verify', **common)
        else:
            field = queue.PIN
            if a.operation == 'preview':
                result = preview(*params, current=current, confirmed=True)
            else:
                result = retain(*params, current=current, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private handoff review queue refused; inspect exact source, archive and selection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
