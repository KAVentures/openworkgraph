"""Source-bound collation of independently retained human decision worksheets.

Reproduce one exact lineage and each original scoped review package.
Identical review inputs may be shared only with identical role and pins.
Human declarations remain distinct. All original input bytes are reread
after projection. No prior decision, review or coverage is overwritten.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_render as render
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-collation-inputs.v1'
CHOICES = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-collation-choices.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-collation-package.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_collation_package_sha256'
STATUS = 'private-decision-collation.json'
RESOLUTION = 'private-collation-resolution.json'
RESULT = 'private-collation-result.json'
SELECTION = 'private-collation-append-selection.json'
RECEIPT = 'private-collation-receipt.json'
MAX_INDEX_BYTES = 512 * 1024
MAX_REVIEW_INPUT_BYTES = 192 * 1024 * 1024
MAX_PACKAGE_BYTES = 32 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
FIELDS = ('declaration_ordinal', 'scope_path', 'scope_bytes_sha256', 'review_package_path',
          'review_package_sha256', 'maximum_review_bytes', 'declaration_path', 'declaration_bytes_sha256')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def specification(lineage_pin, inputs):
    require(matrix.pin(lineage_pin) and isinstance(inputs, (tuple, list))
            and 1 <= len(inputs) <= collation.MAX_DECLARATIONS,
            'Explicit bounded worksheet input roster required')
    rows = []
    for ordinal, entry in enumerate(inputs, 1):
        require(isinstance(entry, (list, tuple)) and len(entry) == len(FIELDS) - 1,
                'Exact scope, review package and declaration paths and digests required')
        row = dict(zip(FIELDS, (ordinal, *entry)))
        for key in ('scope_path', 'review_package_path', 'declaration_path'):
            if isinstance(row[key], Path):
                row[key] = str(row[key])
        rows.append(row)
    result = {'format': SPEC, 'trace_lineage_sha256': lineage_pin, 'declarations': rows}
    validate_specification(result, digest(result))
    return result


def _remember(paths, path, role, pin, maximum):
    entry = role, pin, maximum
    require(path not in paths or paths[path] == entry,
            'Shared review input must retain identical role, digest and byte limit')
    paths[path] = entry


def validate_specification(value, expected):
    matrix.exact(value, ('format', 'trace_lineage_sha256', 'declarations'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == SPEC and matrix.pin(value['trace_lineage_sha256'])
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Independent exact worksheet input index required')
    rows = value['declarations']
    require(isinstance(rows, list) and 1 <= len(rows) <= collation.MAX_DECLARATIONS,
            'Explicit complete bounded declaration roster required')
    paths, parsed, seen = {}, [], set()
    for ordinal, row in enumerate(rows, 1):
        matrix.exact(row, FIELDS)
        require(matrix.integer(row['declaration_ordinal'], 1, collation.MAX_DECLARATIONS) == ordinal
                and all(matrix.pin(row[key]) for key in ('scope_bytes_sha256',
                           'review_package_sha256', 'declaration_bytes_sha256'))
                and row['declaration_bytes_sha256'] not in seen,
                'Distinct retained declaration digest and declared order required')
        seen.add(row['declaration_bytes_sha256'])
        scope = historyop._path(row['scope_path'])
        root = historyop._path(row['review_package_path'])
        declared = historyop._path(row['declaration_path'])
        maximum = matrix.integer(row['maximum_review_bytes'], 1, render.MAX_PACKAGE)
        _remember(paths, scope, 'scope', row['scope_bytes_sha256'], review.MAX_SCOPE_BYTES)
        _remember(paths, root, 'review_package', row['review_package_sha256'], maximum)
        _remember(paths, declared, 'declaration', row['declaration_bytes_sha256'], decision.MAX_DECLARATION_BYTES)
        parsed.append((scope, row['scope_bytes_sha256'], root, row['review_package_sha256'],
                       maximum, declared, row['declaration_bytes_sha256']))
    operator._separate(list(paths))
    return parsed, paths


def _repeat(index_path, index_raw, raw_inputs, packages, lineage_inputs):
    reviewop._repeat(index_path, index_raw, MAX_INDEX_BYTES)
    for path, (raw, maximum) in raw_inputs.items():
        reviewop._repeat(path, raw, maximum)
    for root, (files, limits, _) in packages.items():
        reconcileop._repeat(root, files, limits)
    lineageop._repeat(*lineage_inputs)


def _context(args, current, latest, index_path, index_pin, extras=()):
    index_path = Path(index_path)
    index_raw, value = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    entries, paths = validate_specification(value, index_pin)
    operator._separate([index_path, *paths, *extras])
    report, lineage_inputs = reviewop._lineage(args, current, latest, [index_path, *paths, *extras])
    lineage_pin = value['trace_lineage_sha256']
    require(report[lineage.PIN] == lineage_pin, 'Original exact source lineage changed')
    raw_inputs, packages, parsed = {}, {}, []
    total = 0

    def read(path, pin, maximum):
        nonlocal total
        raw, value = reviewop._read(path, pin, maximum)
        if path in raw_inputs:
            require(raw_inputs[path] == (raw, maximum), 'Shared private review input changed')
        else:
            total += len(raw)
            raw_inputs[path] = raw, maximum
        return value

    for scope_path, scope_pin, root, review_pin, maximum, declared_path, declared_pin in entries:
        scope = read(scope_path, scope_pin, review.MAX_SCOPE_BYTES)
        root = clientop._root(root, verify=True)
        if root not in packages:
            files, limits, receipt = render.package(report, lineage_pin, scope, scope_pin, maximum)
            require(receipt[render.PIN] == review_pin and receipt['blank_decision_template_included'] is True
                    and render.TEMPLATE in files,
                    'Exact original private identity review package required')
            reconcileop._repeat(root, files, limits)
            packages[root] = files, limits, receipt
            total += sum(map(len, files.values()))
        else:
            files, limits, receipt = packages[root]
            require(receipt['scope_bytes_sha256'] == scope_pin and receipt[render.PIN] == review_pin,
                    'Shared review package binds different scope')
        require(total <= MAX_REVIEW_INPUT_BYTES, 'Combined distinct private review inputs exceed byte budget')
        template_pin = receipt['decision_template_bytes_sha256']
        require(sha256(files[render.TEMPLATE]).hexdigest() == template_pin,
                'Exact original blank worksheet identity differs')
        declared = read(declared_path, declared_pin, decision.MAX_DECLARATION_BYTES)
        require(total <= MAX_REVIEW_INPUT_BYTES, 'Combined distinct private review inputs exceed byte budget')
        parsed.append((scope, scope_pin, template_pin, declared, declared_pin))
    result = collation.project(report, lineage_pin, parsed)
    repeats = index_path, index_raw, raw_inputs, packages, lineage_inputs
    _repeat(*repeats)
    return report, result, repeats


def preview(args, index_path, index_pin, *, current=None, latest=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private multi-declaration collation required')
    return _context(args, current, latest, index_path, index_pin,
                    [Path(target)] if target is not None else [])[1]


def status_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    result = preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and result[collation.PIN] == expected,
            'Independent exact private collation preview required')
    raw = canonical(result)
    if not verify:
        operator._save(Path(target), raw, collation.MAX_BYTES)
    reviewop._repeat(target, raw, collation.MAX_BYTES)
    return result


def choices_value(collation_pin, choices, arrival):
    require(matrix.pin(collation_pin) and isinstance(choices, (list, tuple))
            and 1 <= len(choices) <= review.MAX_JOBS and isinstance(arrival, (list, tuple)),
            'Explicit bounded final human resolution input required')
    rows = []
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == 5,
                'Exact job, collation row, resolution and nullable occurrence required')
        number, row_pin, action, package, occurrence_pin = choice
        matrix.integer(number, 1, review.MAX_JOBS)
        require(matrix.pin(row_pin) and action in collation.RESOLUTIONS,
                'Explicit exact collation job resolution required')
        rows.append({'job_ordinal': number, 'collation_job_row_sha256': row_pin,
                     'resolution': action, 'package_ordinal': package, 'occurrence_row_sha256': occurrence_pin})
    result = {'format': CHOICES, 'decision_collation_sha256': collation_pin,
              'jobs': rows, 'declared_arrival_job_ordinals': list(arrival)}
    require(len(canonical(result)) <= collation.MAX_SPEC_BYTES, 'Private collation choices exceed byte budget')
    return result


def _choices(value, expected, collation_pin):
    matrix.exact(value, ('format', 'decision_collation_sha256', 'jobs', 'declared_arrival_job_ordinals'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == CHOICES
            and value['decision_collation_sha256'] == collation_pin and isinstance(value['jobs'], list),
            'Exact private final human collation choice file required')
    fields = ('job_ordinal', 'collation_job_row_sha256', 'resolution', 'package_ordinal', 'occurrence_row_sha256')
    choices = []
    for row in value['jobs']:
        matrix.exact(row, fields)
        choices.append(tuple(row[key] for key in fields))
    arrival = value['declared_arrival_job_ordinals']
    require(choices_value(collation_pin, choices, arrival) == value, 'Exact final choices differ')
    return choices, arrival


def resolution_preview(args, index_path, index_pin, collation_pin, choices_path, choices_pin, *,
                       current=None, latest=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private collation resolution required')
    choices_path = Path(choices_path)
    raw, value = reviewop._read(choices_path, choices_pin, collation.MAX_SPEC_BYTES)
    choices, arrival = _choices(value, choices_pin, collation_pin)
    report, result, repeats = _context(args, current, latest, index_path, index_pin,
                                        [choices_path, *([Path(target)] if target is not None else [])])
    spec = collation.resolution(result, collation_pin, report, report[lineage.PIN], choices, arrival)
    pin = digest(spec)
    resolved, ordinary = collation.resolve(result, collation_pin, report, report[lineage.PIN], spec, pin)
    reviewop._repeat(choices_path, raw, collation.MAX_SPEC_BYTES)
    _repeat(*repeats)
    return spec, {'resolution_bytes_sha256': pin, 'decision_collation_sha256': collation_pin,
                  'collation_result_sha256': resolved[collation.RESULT_PIN],
                  'ordinary_lineage_selection_bytes_sha256': digest(ordinary) if ordinary is not None else None,
                  'selected_job_count': resolved['selected_job_count'],
                  'execution_authorized': False, 'external_distribution_authorized': False}


def resolution_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    spec, receipt = resolution_preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['resolution_bytes_sha256'] == expected,
            'Original exact collation resolution preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, collation.MAX_SPEC_BYTES)
    reviewop._repeat(target, raw, collation.MAX_SPEC_BYTES)
    return receipt


def _package(status, spec, spec_pin, result, ordinary, index_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    files = {STATUS: canonical(status), RESOLUTION: canonical(spec), RESULT: canonical(result)}
    limits = {STATUS: collation.MAX_BYTES, RESOLUTION: collation.MAX_SPEC_BYTES,
              RESULT: collation.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
    if ordinary is not None:
        require(digest(ordinary) == result['ordinary_lineage_selection_bytes_sha256'],
                'Exact ordinary resolved selection identity differs')
        files[SELECTION] = canonical(ordinary)
        limits[SELECTION] = lineage.MAX_SPEC_BYTES
    receipt = {
        'format': FORMAT, 'worksheet_index_bytes_sha256': index_pin,
        'decision_collation_sha256': status[collation.PIN], 'resolution_bytes_sha256': spec_pin,
        'collation_result_sha256': result[collation.RESULT_PIN],
        'ordinary_lineage_selection_bytes_sha256': result['ordinary_lineage_selection_bytes_sha256'],
        'append_selection_available': ordinary is not None,
        'selected_job_count': result['selected_job_count'], 'deferred_job_count': result['deferred_job_count'],
        'jobs_without_supplied_decision_count': result['jobs_without_supplied_decision_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                  for name, raw in sorted(files.items())],
        'source_lineage_reproduced': True, 'original_review_packages_reproduced': True,
        'atomic_source_snapshot_established': False, **dict.fromkeys(collation.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(limits) and all(0 < len(raw) <= limits[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Complete private collation package exceeds byte budget')
    return files, limits, receipt


@replay.unchanged_sources
def _material(args, current, latest, index_path, index_pin, resolution_path, resolution_pin, maximum, extras=()):
    path = Path(resolution_path)
    raw, spec = reviewop._read(path, resolution_pin, collation.MAX_SPEC_BYTES)
    report, status, repeats = _context(args, current, latest, index_path, index_pin, [path, *extras])
    result, ordinary = collation.resolve(status, status[collation.PIN], report, report[lineage.PIN], spec, resolution_pin)
    files = _package(status, spec, resolution_pin, result, ordinary, index_pin, maximum)
    reviewop._repeat(path, raw, collation.MAX_SPEC_BYTES)
    _repeat(*repeats)
    return files


def package_preview(args, index_path, index_pin, resolution_path, resolution_pin, maximum, *,
                    current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private collation package preview required')
    return _material(args, current, latest, index_path, index_pin, resolution_path, resolution_pin, maximum)[2]


def package_retain(args, index_path, index_pin, resolution_path, resolution_pin, maximum, *,
                   current=None, latest=None, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact collation package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt = _material(args, current, latest, index_path, index_pin,
                                       resolution_path, resolution_pin, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact collation package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    reconcileop._repeat(root, files, limits)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for family in ('status', 'resolution', 'package'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            reviewop._flags(p)
            p.add_argument('--worksheet-index', type=Path, required=True)
            p.add_argument('--worksheet-index-sha256', required=True)
            if family == 'resolution':
                p.add_argument('--collation-sha256', required=True)
                p.add_argument('--choices', type=Path, required=True)
                p.add_argument('--choices-sha256', required=True)
            if family == 'package':
                p.add_argument('--resolution', type=Path, required=True)
                p.add_argument('--resolution-sha256', required=True)
                p.add_argument('--max-package-bytes', type=int, required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, current, latest = reviewop._arguments(a)
        family, operation = a.operation.split('-')
        common = {'current': current, 'latest': latest, 'confirmed': True}
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        params = (args, a.worksheet_index, a.worksheet_index_sha256)
        if family == 'status':
            field = collation.PIN
            result = (preview(*params, **common) if operation == 'preview'
                      else status_retain(*params, **common, **retention))
        elif family == 'resolution':
            params = (*params, a.collation_sha256, a.choices, a.choices_sha256)
            field = 'resolution_bytes_sha256'
            if operation == 'preview':
                _, result = resolution_preview(*params, **common)
            else:
                result = resolution_retain(*params, **common, **retention)
        else:
            params = (*params, a.resolution, a.resolution_sha256, a.max_package_bytes)
            field = PIN
            result = (package_preview(*params, **common) if operation == 'preview'
                      else package_retain(*params, **common, **retention))
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private multi-declaration collation refused; inspect exact source, review and resolution bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
