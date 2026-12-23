"""Author exact private follow-up input declarations without manual path copying.

All output is canonical JSON with independent byte pins. Authoring does not
submit a reviewer declaration, authorize disclosure, modify a source, or
resolve any original pilot criterion.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as views
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_review_history_operator as review_history
from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_query as query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_board as board
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review_history as history_model
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-author-preview.v1'
KINDS = ('history-index', 'review-template', 'note-index', 'query', 'board-policy', 'review-history-index')
LIMITS = {'history-index': historyop.MAX_INDEX_BYTES, 'review-template': review.MAX_BYTES,
          'note-index': source.MAX_INDEX_BYTES, 'query': query.MAX_BYTES,
          'board-policy': board.MAX_BYTES, 'review-history-index': review_history.MAX_INDEX_BYTES}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _separate(paths, target):
    operator._separate([*map(Path, paths), *([Path(target)] if target is not None else [])])


def _absolute(path):
    return str(Path(path).absolute())


def _inventory(index_path, index_pin, expected, target=None, extras=()):
    protected = [*extras, *([target] if target is not None else [])]
    value, paths = source._sources(index_path, index_pin, protected)
    require(value[followup.PIN] == expected, 'Original follow-up preview changed')
    return value, paths


def history_index(snapshots, target=None):
    value = historyop.specification(snapshots)
    roots = historyop._index(value, digest(value))
    _separate(roots, target)
    # Author only indexes a reproducible exact history. The operator still
    # requires the independent pin and reopens every source at use time.
    inputs = [historyop._load(root, row['package_sha256']) for root, row in zip(roots, value['snapshots'])]
    result = continuity.project(inputs)
    require(all(historyop._load(root, row['package_sha256']) == original
                for root, row, original in zip(roots, value['snapshots'], inputs)),
            'Original package changed during index authoring')
    return value, {'original_history_sha256': result[continuity.PIN],
                   'original_snapshot_count': result['snapshot_count']}


def review_template(index_path, index_pin, expected, target=None):
    value, _ = _inventory(index_path, index_pin, expected, target)
    return review.template(value, expected), {'original_followup_sha256': expected,
                                              'original_item_count': value['item_count']}


def note_index(index_path, index_pin, expected, declaration_path, declaration_pin, notes, target=None):
    raw, declaration = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    value, paths = _inventory(index_path, index_pin, expected, target,
                              [declaration_path, *[path for _, path in notes]])
    review.validate(value, expected, declaration, declaration_pin)
    required = {row['note_bytes_sha256'] for row in declaration['rows'] if row['state'] in review.SUBMITTED}
    index = {'format': source.NOTE_SPEC, 'notes': [
        {'note_bytes_sha256': pin, 'path': _absolute(path)} for pin, path in notes]}
    by_pin = source._note_index(index, digest(index), required)
    total = 0
    for pin, path in by_pin.items():
        data = batch._private_bytes(path, review.MAX_NOTE_BYTES)
        require(sha256(data).hexdigest() == pin and len(data) > 0, 'Exact submitted note bytes required')
        total += len(data)
        require(total <= review.MAX_TOTAL_NOTE_BYTES, 'Combined note bytes exceed budget')
    require(batch._private_bytes(Path(declaration_path), review.MAX_BYTES) == raw,
            'Original declaration changed during note index authoring')
    for pin, path in by_pin.items():
        require(sha256(batch._private_bytes(path, review.MAX_NOTE_BYTES)).hexdigest() == pin,
                'Original submitted note changed during authoring')
    return index, {'original_followup_sha256': expected, 'original_declaration_sha256': declaration_pin,
                   'declared_note_count': len(by_pin), 'declared_note_bytes_total': total}


def query_spec(index_path, index_pin, expected, filters, review_args=None, target=None):
    extra = [target] if target is not None else []
    value, reviewed, review_pin = views._material(index_path, index_pin, expected, review_args, extra)
    spec = query.specification(value, expected, reviewed=reviewed, review_pin=review_pin, **filters)
    # Show the original matching population in the nonauthorizing preview,
    # including zero results; do not emit any actual item rows.
    first = query.page(value, expected, spec, digest(spec), reviewed=reviewed, review_pin=review_pin)
    return spec, {'original_followup_sha256': expected, 'original_review_sha256': review_pin,
                  'original_inventory_count': first['original_inventory_count'],
                  'matching_item_count': first['matching_item_count']}


def board_policy(index_path, index_pin, expected, mode, minimum, target=None):
    value, _ = _inventory(index_path, index_pin, expected, target)
    policy = board.policy(value, expected, mode, minimum)
    return policy, {'original_followup_sha256': expected,
                    'numeric_detail_would_be_shown': mode == 'bounded_counts'
                    and value['frozen_occurrence_count'] >= minimum}


def review_history_index(index_path, index_pin, expected, bindings, target=None):
    value, protected = _inventory(index_path, index_pin, expected, target)
    index = review_history.specification(expected, bindings)
    reports = []
    for row in index['reviews']:
        args = review_history._binding(row)
        declaration, declaration_pin, notes, notes_pin, _ = args
        _, declared = source._read_canonical(declaration, declaration_pin, review.MAX_BYTES)
        _, note_index = source._read_canonical(notes, notes_pin, source.MAX_INDEX_BYTES)
        required = {item['note_bytes_sha256'] for item in declared['rows'] if item['state'] in review.SUBMITTED}
        note_paths = source._note_index(note_index, notes_pin, required)
        operator._separate([*protected, declaration, notes, *note_paths.values()])
        result = source._review(index_path, index_pin, expected, *args)
        require(result[review.PIN] == row['review_sha256'], 'Original review preview changed')
        reports.append((result, row['review_sha256']))
    result = history_model.project(value, expected, reports)
    for row, (original, _) in zip(index['reviews'], reports):
        require(source._review(index_path, index_pin, expected, *review_history._binding(row)) == original,
                'Original review changed during index authoring')
    return index, {'original_followup_sha256': expected,
                   'original_review_history_sha256': result[history_model.PIN],
                   'original_review_snapshot_count': result['snapshot_count']}


_BUILDERS = {'history-index': history_index, 'review-template': review_template,
             'note-index': note_index, 'query': query_spec, 'board-policy': board_policy,
             'review-history-index': review_history_index}


def _build(kind, args, target):
    require(kind in KINDS, 'Explicit supported private declaration kind required')
    value, metadata = _BUILDERS[kind](*args, target=target)
    raw = canonical(value)
    require(0 < len(raw) <= LIMITS[kind], 'Private authored declaration exceeds byte budget')
    receipt = {'format': FORMAT, 'kind': kind, 'declaration_bytes_sha256': sha256(raw).hexdigest(),
               'declaration_byte_count': len(raw), 'metadata': metadata,
               'original_sources_modified': False, 'review_submitted': False,
               'original_gate_resolved': False, 'deployment_approved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    return raw, receipt


def preview(kind, args, *, confirmed=False):
    require(confirmed is True, 'Explicit private declaration authoring required')
    return _build(kind, args, None)[1]


def retain(kind, args, target, expected, *, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private author preview required')
    raw, receipt = _build(kind, args, target)
    require(receipt['declaration_bytes_sha256'] == expected, 'Original authored declaration bytes changed')
    if not verify:
        operator._save(Path(target), raw, LIMITS[kind])
    require(batch._private_bytes(Path(target), LIMITS[kind]) == raw,
            'Retained authored declaration differs from exact reproduction')
    return receipt


def _flags(parser, kind):
    if kind == 'history-index':
        parser.add_argument('--snapshot', nargs=2, action='append', required=True,
                            metavar=('ROOT', 'PACKAGE_SHA256'))
        return
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--index-sha256', required=True)
    parser.add_argument('--followup-sha256', required=True)
    if kind == 'note-index':
        parser.add_argument('--declaration', type=Path, required=True)
        parser.add_argument('--declaration-sha256', required=True)
        parser.add_argument('--note', nargs=2, action='append', default=[],
                            metavar=('BYTES_SHA256', 'PATH'))
    elif kind == 'query':
        parser.add_argument('--kind', choices=followup.KINDS, action='append', default=[])
        parser.add_argument('--priority', choices=followup.PRIORITIES, action='append', default=[])
        parser.add_argument('--arm-id')
        parser.add_argument('--criterion')
        parser.add_argument('--review-state', choices=review.STATES, action='append', default=[])
        parser.add_argument('--due-state', choices=query.DUE_STATES, action='append', default=[])
        parser.add_argument('--limit', type=int, default=50)
        parser.add_argument('--declaration', type=Path)
        parser.add_argument('--declaration-sha256')
        parser.add_argument('--note-index', type=Path)
        parser.add_argument('--note-index-sha256')
        parser.add_argument('--inspection-date')
        parser.add_argument('--review-sha256')
    elif kind == 'board-policy':
        parser.add_argument('--mode', choices=board.MODES, required=True)
        parser.add_argument('--minimum-frozen-occurrences', type=int, required=True)
    elif kind == 'review-history-index':
        parser.add_argument('--review', nargs=6, action='append', required=True,
                            metavar=('DECLARATION', 'DECLARATION_SHA256', 'NOTE_INDEX',
                                     'NOTE_INDEX_SHA256', 'INSPECTION_DATE', 'REVIEW_SHA256'))


def _canonical_roster(values, allowed):
    require(len(values) == len(set(values)), 'Repeated authoring filter')
    return [value for value in allowed if value in values]


def _arguments(a):
    if a.artifact == 'history-index':
        return (a.snapshot,)
    args = (a.index, a.index_sha256, a.followup_sha256)
    if a.artifact == 'note-index':
        args += (a.declaration, a.declaration_sha256, a.note)
    elif a.artifact == 'query':
        optional = (a.declaration, a.declaration_sha256, a.note_index, a.note_index_sha256,
                    a.inspection_date, a.review_sha256)
        require(all(item is None for item in optional) or all(item is not None for item in optional),
                'Complete optional review group required')
        filters = {'kinds': _canonical_roster(a.kind, followup.KINDS),
                   'priorities': _canonical_roster(a.priority, followup.PRIORITIES),
                   'arm_id': a.arm_id, 'criterion': a.criterion,
                   'review_states': _canonical_roster(a.review_state, review.STATES),
                   'due_states': _canonical_roster(a.due_state, query.DUE_STATES), 'limit': a.limit}
        args += (filters, optional if optional[0] is not None else None)
    elif a.artifact == 'board-policy':
        args += (a.mode, a.minimum_frozen_occurrences)
    elif a.artifact == 'review-history-index':
        rows = [{'declaration_path': _absolute(d), 'declaration_sha256': dp,
                 'note_index_path': _absolute(n), 'note_index_sha256': np,
                 'inspection_date': date, 'review_sha256': rp} for d, dp, n, np, date, rp in a.review]
        args += (rows,)
    return args


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        kinds = p.add_subparsers(dest='artifact', required=True)
        for kind in KINDS:
            q = kinds.add_parser(kind, allow_abbrev=False)
            _flags(q, kind)
            q.add_argument('--confirm-local', action='store_true', required=True)
            q.add_argument('--show-private-json', action='store_true')
            if operation != 'preview':
                q.add_argument('--output', type=Path, required=True)
                q.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = _arguments(a)
        if a.operation == 'preview':
            result = preview(a.artifact, args, confirmed=True)
        else:
            result = retain(a.artifact, args, a.output, a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result['declaration_bytes_sha256'])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private declaration authoring refused; inspect exact local sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
