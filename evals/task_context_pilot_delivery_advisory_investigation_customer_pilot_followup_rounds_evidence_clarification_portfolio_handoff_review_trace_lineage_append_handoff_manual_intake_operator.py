"""Local byte-exact intake of explicitly returned manual evidence artifacts.

No arbitrary discovery, archive extraction, document parsing or external
source access. Explicit canonical private paths are supplied only in a
local index; the retained package uses fixed opaque artifact filenames.
Preserve private return notes separately from the text-free summary.
An independently verified byte digest is not source authentication.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection_operator as collectionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection as collection
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

INDEX = 'openworkgraph.delivery-advisory-manual-evidence-artifact-index.v1'
CHOICES = 'openworkgraph.delivery-advisory-manual-evidence-return-choices.v1'
FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-intake-package.v1'
PIN = 'advisory_manual_evidence_intake_package_sha256'
DECLARATION = 'private-manual-evidence-return-declaration.json'
REPORT = 'private-manual-evidence-intake-summary.json'
RECEIPT = 'private-manual-evidence-intake-receipt.json'
MAX_INDEX_BYTES = 512 * 1024
MAX_RECEIPT_BYTES = 256 * 1024
MAX_PACKAGE_BYTES = 40 * 1024 * 1024
INDEX_FIELDS = (*collection.ARTIFACT_FIELDS, 'artifact_path')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def artifact_index(collection_package_pin, entries):
    require(matrix.pin(collection_package_pin) and isinstance(entries, (list, tuple))
            and len(entries) <= collection.MAX_ARTIFACTS,
            'Explicit bounded artifact index for exact retained collection package required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Exact private artifact path, independent digest, byte count and declared kind required')
        path, pin, size, kind = entry
        rows.append(dict(zip(INDEX_FIELDS, (ordinal, pin, size, kind, str(path)))))
    value = {'format': INDEX, 'original_collection_package_sha256': collection_package_pin, 'artifacts': rows}
    validate_index(value, digest(value), collection_package_pin)
    return value


def validate_index(value, expected, collection_package_pin):
    matrix.exact(value, ('format', 'original_collection_package_sha256', 'artifacts'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == INDEX
            and matrix.pin(collection_package_pin)
            and value['original_collection_package_sha256'] == collection_package_pin
            and isinstance(value['artifacts'], list) and len(canonical(value)) <= MAX_INDEX_BYTES
            and len(value['artifacts']) <= collection.MAX_ARTIFACTS,
            'Independent exact bounded private artifact index required')
    descriptors, paths = [], []
    for row in value['artifacts']:
        matrix.exact(row, INDEX_FIELDS)
        path = historyop._path(row['artifact_path'])
        paths.append(path)
        descriptors.append({key: row[key] for key in collection.ARTIFACT_FIELDS})
    collection._artifacts(descriptors)
    operator._separate(paths)
    return descriptors, paths


def _read_artifacts(descriptors, paths):
    raw = []
    for descriptor, path in zip(descriptors, paths):
        ws.private_dir(path.parent)
        value = storage._private_bytes(path, descriptor['byte_count'])
        require(collection.artifact(descriptor['artifact_ordinal'], value,
                                    descriptor['declared_artifact_kind']) == descriptor,
                'Exact independently declared private returned artifact bytes differ')
        raw.append(value)
    return raw


def _repeat_artifacts(descriptors, paths, raw):
    require(_read_artifacts(descriptors, paths) == raw, 'Returned artifact bytes changed during intake')


def choices_value(template_pin, choices):
    require(matrix.pin(template_pin) and isinstance(choices, (tuple, list))
            and len(choices) <= collection.MAX_SELECTED, 'Explicit bounded return choices required')
    rows = []
    for choice in choices:
        require(isinstance(choice, (tuple, list)) and len(choice) == len(collection.RETURN_FIELDS),
                'Exact item alias, digest, state, note and artifact membership required')
        rows.append(dict(zip(collection.RETURN_FIELDS, choice)))
    value = {'format': CHOICES, 'return_template_bytes_sha256': template_pin, 'returns': rows}
    require(len(canonical(value)) <= collection.MAX_RETURN_SPEC_BYTES, 'Private return choices exceed byte budget')
    return value


def _choices(value, expected, template_pin):
    matrix.exact(value, ('format', 'return_template_bytes_sha256', 'returns'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == CHOICES
            and value['return_template_bytes_sha256'] == template_pin and isinstance(value['returns'], list),
            'Independent exact private return choices for this worksheet required')
    choices = []
    for row in value['returns']:
        matrix.exact(row, collection.RETURN_FIELDS)
        choices.append(tuple(row[key] for key in collection.RETURN_FIELDS))
    require(choices_value(template_pin, choices) == value, 'Exact retained return choices differ')
    return choices


def _context(args, collection_root, collection_pin, template_path, template_pin,
             index_path, index_pin, extras=()):
    template_path, index_path = Path(template_path), Path(index_path)
    template_raw, blank = reviewop._read(template_path, template_pin, collection.MAX_RETURN_SPEC_BYTES)
    index_raw, index = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    descriptors, paths = validate_index(index, index_pin, collection_pin)
    protected = [template_path, index_path, *paths, *map(Path, extras)]
    # The upstream collection replay checks the complete original input
    # population and all new paths before the opaque files are read.
    operator._separate([Path(collection_root), *protected])
    value, retained = collectionop._verified_collection(args, collection_root, collection_pin, protected)
    expected = value[collection.PIN]
    require(collection.return_template(value, expected, collection_pin) == blank,
            'Original exact retained return worksheet differs')
    raw = _read_artifacts(descriptors, paths)
    return (value, expected, collection_pin, template_pin), descriptors, raw, (
        retained, template_path, template_raw, index_path, index_raw, descriptors, paths, raw)


def _repeat(repeated):
    retained, template_path, template_raw, index_path, index_raw, descriptors, paths, raw = repeated
    reconcileop._repeat(retained[0], retained[1], collectionop.LIMITS)
    reviewop._repeat(template_path, template_raw, collection.MAX_RETURN_SPEC_BYTES)
    reviewop._repeat(index_path, index_raw, MAX_INDEX_BYTES)
    _repeat_artifacts(descriptors, paths, raw)
    reconcileop._repeat(retained[0], retained[1], collectionop.LIMITS)


def declaration_preview(args, collection_root, collection_pin, template_path, template_pin,
                        index_path, index_pin, choices_path, choices_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local manual evidence return declaration required')
    choices_path = Path(choices_path)
    extras = [choices_path, *([Path(target)] if target is not None else [])]
    raw_choices, value = reviewop._read(choices_path, choices_pin, collection.MAX_RETURN_SPEC_BYTES)
    local, descriptors, _, repeated = _context(
        args, collection_root, collection_pin, template_path, template_pin, index_path, index_pin, extras)
    choices = _choices(value, choices_pin, template_pin)
    result = collection.return_declaration(*local, descriptors, choices)
    _repeat(repeated)
    reviewop._repeat(choices_path, raw_choices, collection.MAX_RETURN_SPEC_BYTES)
    return result


def declaration_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact manual return declaration preview required')
    value = declaration_preview(*args, confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact private return declaration changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, collection.MAX_RETURN_SPEC_BYTES)
    reviewop._repeat(Path(target), raw, collection.MAX_RETURN_SPEC_BYTES)
    return value


def _name(ordinal):
    return 'private-evidence-%03d.bin' % matrix.integer(ordinal, 1, collection.MAX_ARTIFACTS)


def _limits(count):
    matrix.integer(count, 0, collection.MAX_ARTIFACTS)
    return {DECLARATION: collection.MAX_RETURN_SPEC_BYTES, REPORT: collection.MAX_RETURN_BYTES,
            RECEIPT: MAX_RECEIPT_BYTES,
            **{_name(ordinal): collection.MAX_ARTIFACT_BYTES for ordinal in range(1, count + 1)}}


def project(local, declared, declared_pin, raw, index_pin, maximum):
    """Build opaque retained bytes and a path-free receipt after source replay."""
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(matrix.pin(index_pin), 'Independent exact original local artifact index digest required')
    summary = collection.intake(*local, declared, declared_pin, raw)
    files = {DECLARATION: canonical(declared), REPORT: canonical(summary)}
    files.update({_name(ordinal): value for ordinal, value in enumerate(raw, 1)})
    limits = _limits(len(raw))
    receipt = {
        'format': FORMAT, 'original_collection_package_sha256': local[2],
        'collection_sha256': local[1], 'return_template_bytes_sha256': local[3],
        'return_declaration_bytes_sha256': declared_pin, 'local_artifact_index_bytes_sha256': index_pin,
        'manual_evidence_intake_sha256': summary[collection.RETURN_PIN],
        'original_proposed_request_count': summary['original_proposed_request_count'],
        'original_selected_collection_count': summary['original_selected_collection_count'],
        'original_omitted_request_count': summary['original_omitted_request_count'],
        'return_state_counts': summary['return_state_counts'],
        'distinct_returned_artifact_count': summary['distinct_returned_artifact_count'],
        'returned_artifact_membership_count': summary['returned_artifact_membership_count'],
        'distinct_returned_artifact_byte_count': summary['distinct_returned_artifact_byte_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'original_collection_reproduced_by_source_bound_operator': True,
        'original_local_artifact_paths_not_copied': True, 'opaque_artifacts_retained_under_fixed_names': True,
        'declared_artifact_kind_not_content_classification': True, 'private_notes_retained_separately': True,
        'returned_artifact_bytes_integrity_verified': True,
        'separate_source_verification_and_human_review_required': True,
        **dict.fromkeys(collection.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, limits, maximum)
    return files, limits, receipt, summary


def _package(args, collection_root, collection_pin, template_path, template_pin,
             index_path, index_pin, declaration_path, declaration_pin, maximum, extras=()):
    declaration_path = Path(declaration_path)
    declared_raw, declared = reviewop._read(declaration_path, declaration_pin, collection.MAX_RETURN_SPEC_BYTES)
    local, descriptors, raw, repeated = _context(
        args, collection_root, collection_pin, template_path, template_pin,
        index_path, index_pin, [declaration_path, *extras])
    require(declared['artifacts'] == descriptors,
            'Exact retained return declaration and independent local artifact index differ')
    files, limits, receipt, summary = project(local, declared, declaration_pin, raw, index_pin, maximum)
    require(files[DECLARATION] == declared_raw, 'Original exact return declaration bytes changed')
    _repeat(repeated)
    reviewop._repeat(declaration_path, declared_raw, collection.MAX_RETURN_SPEC_BYTES)
    return files, limits, receipt, summary


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local opaque evidence intake preview required')
    return _package(*args)[2]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact manual evidence intake preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt, _ = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private evidence intake preview changed')
    handoffop._write(root, files, limits, verify)
    return receipt


def _return_flags(p):
    collectionop._template_flags(p)
    p.add_argument('--return-template', type=Path, required=True)
    p.add_argument('--return-template-sha256', required=True)
    p.add_argument('--artifact-index', type=Path, required=True)
    p.add_argument('--artifact-index-sha256', required=True)


def _intake_only_flags(p):
    p.add_argument('--return-declaration', type=Path, required=True)
    p.add_argument('--return-declaration-sha256', required=True)
    p.add_argument('--max-intake-bytes', type=int, required=True)


def _intake_flags(p):
    _return_flags(p)
    _intake_only_flags(p)


def _return_arguments(a):
    return (*collectionop._template_arguments(a), a.return_template, a.return_template_sha256,
            a.artifact_index, a.artifact_index_sha256)


def _intake_arguments(a):
    return (*_return_arguments(a), a.return_declaration, a.return_declaration_sha256, a.max_intake_bytes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for family in ('declaration', 'intake'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            _return_flags(p)
            if family == 'declaration':
                p.add_argument('--return-choices', type=Path, required=True)
                p.add_argument('--return-choices-sha256', required=True)
            else:
                _intake_only_flags(p)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        family, operation = a.operation.split('-')
        require(not (family == 'declaration' and a.show_private_json),
                'Private return notes must not be printed')
        args = _return_arguments(a)
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        if family == 'declaration':
            args = (*args, a.return_choices, a.return_choices_sha256)
            result = (declaration_preview(*args, confirmed=True) if operation == 'preview'
                      else declaration_retain(*args, confirmed=True, **retention))
            field = digest(result)
        else:
            args = (*args, a.return_declaration, a.return_declaration_sha256, a.max_intake_bytes)
            result = (package_preview(*args, confirmed=True) if operation == 'preview'
                      else package_retain(*args, confirmed=True, **retention))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private manual evidence intake refused; inspect exact collection, return and artifact bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
