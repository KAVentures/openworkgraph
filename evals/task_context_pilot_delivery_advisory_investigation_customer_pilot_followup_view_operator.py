"""Reproduce bounded private query pages and minimized offline follow-up boards."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_query as query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_board as board
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-board-package.v1'
PIN = 'advisory_customer_pilot_followup_board_package_sha256'
REPORT = 'private-board.json'
HTML = 'private-board.html'
RECEIPT = 'private-board-receipt.json'
LIMITS = {REPORT: board.MAX_BYTES, HTML: board.MAX_BYTES, RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _material(index_path, index_pin, expected, review_args, extra):
    # The optional report is independently reproduced from the original
    # declarations and note bytes, not accepted on a self-reported digest.
    if review_args is None:
        value, _ = source._sources(index_path, index_pin, extra)
        reviewed, review_pin = None, None
    else:
        declaration, declaration_pin, notes, notes_pin, day, review_pin = review_args
        value, _ = source._sources(index_path, index_pin, [*extra, declaration, notes])
        reviewed = source._review(index_path, index_pin, expected, declaration, declaration_pin,
                                  notes, notes_pin, day)
        # Disallow aliasing output or policy/query sources with note paths.
        _, note_index = source._read_canonical(notes, notes_pin, source.MAX_INDEX_BYTES)
        required = {row['declaration']['note_bytes_sha256'] for row in reviewed['items']
                    if row['declaration']['state'] in review.SUBMITTED}
        note_paths = source._note_index(note_index, notes_pin, required)
        operator._separate([*extra, declaration, notes, *note_paths.values()])
        require(reviewed[review.PIN] == review_pin, 'Original review preview changed')
        # A second exact original history reproduction detects change between
        # the inventory and the review; no atomic filesystem claim.
        require(source._sources(index_path, index_pin, [*extra, declaration, notes])[0] == value,
                'Original follow-up changed while reproducing review')
    require(value[followup.PIN] == expected, 'Original follow-up preview changed')
    return value, reviewed, review_pin


def query_preview(index_path, index_pin, expected, filters_path, filters_pin, *,
                  review_args=None, cursor_path=None, cursor_pin=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private query required')
    require((cursor_path is None) == (cursor_pin is None), 'Complete optional cursor required')
    extra = [filters_path]
    raw, filters = source._read_canonical(filters_path, filters_pin, query.MAX_BYTES)
    if cursor_path is not None:
        cursor_raw, cursor = source._read_canonical(cursor_path, cursor_pin, query.MAX_BYTES)
        extra.append(cursor_path)
    else:
        cursor_raw, cursor = None, None
    if target is not None:
        extra.append(target)
    value, reviewed, review_pin = _material(index_path, index_pin, expected, review_args, extra)
    result = query.page(value, expected, filters, filters_pin, reviewed=reviewed, review_pin=review_pin,
                        cursor=cursor, cursor_pin=cursor_pin)
    require(batch._private_bytes(Path(filters_path), query.MAX_BYTES) == raw
            and (cursor_path is None or batch._private_bytes(Path(cursor_path), query.MAX_BYTES) == cursor_raw),
            'Original query or continuation changed')
    return result


def query_retain(*args, target, page_pin, verify=False, confirmed=False, **kwargs):
    result = query_preview(*args, target=target, confirmed=confirmed, **kwargs)
    return source._saved(result, query.PIN, target, page_pin, query.MAX_BYTES, verify)


def _board(index_path, index_pin, expected, policy_path, policy_pin, review_args, target):
    raw, declared = source._read_canonical(policy_path, policy_pin, board.MAX_BYTES)
    extra = [policy_path] + ([target] if target is not None else [])
    value, reviewed, review_pin = _material(index_path, index_pin, expected, review_args, extra)
    report = board.project(value, expected, declared, policy_pin, reviewed=reviewed, review_pin=review_pin)
    files = {REPORT: canonical(report), HTML: board.render(report, report[board.PIN])}
    receipt = {'format': FORMAT, 'followup_sha256': expected, 'review_sha256': review_pin,
               'policy_sha256': policy_pin, 'board_sha256': report[board.PIN],
               'numeric_detail_shown': report['numeric_detail_shown'],
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'original_gate_resolved': False, 'external_distribution_authorized': False,
               'deployment_approved': False, 'execution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Private board package exceeds byte budget')
    require(batch._private_bytes(Path(policy_path), board.MAX_BYTES) == raw, 'Original policy changed')
    return files, receipt


def board_preview(*args, review_args=None, confirmed=False):
    require(confirmed is True, 'Explicit private board preview required')
    return _board(*args, review_args, None)[1]


def board_retain(*args, target, board_pin, review_args=None, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(board_pin), 'Independent private board preview required')
    target = clientop._root(Path(target), verify=verify)
    files, receipt = _board(*args, review_args, target)
    require(receipt[PIN] == board_pin, 'Original board preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, data in files.items():
            operator._save(target / name, data, LIMITS[name])
    clientop.ws.exact_names(target, tuple(files))
    require(all(batch._private_bytes(target / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained private board differs from exact reproduction')
    clientop.ws.exact_names(target, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('query-preview', 'query-export', 'query-verify', 'board-preview', 'board-export', 'board-verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--followup-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        p.add_argument('--declaration', type=Path)
        p.add_argument('--declaration-sha256')
        p.add_argument('--note-index', type=Path)
        p.add_argument('--note-index-sha256')
        p.add_argument('--inspection-date')
        p.add_argument('--review-sha256')
        if name.startswith('query-'):
            p.add_argument('--filters', type=Path, required=True)
            p.add_argument('--filters-sha256', required=True)
            p.add_argument('--cursor', type=Path)
            p.add_argument('--cursor-sha256')
        else:
            p.add_argument('--policy', type=Path, required=True)
            p.add_argument('--policy-sha256', required=True)
        if not name.endswith('preview'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        optional = (a.declaration, a.declaration_sha256, a.note_index, a.note_index_sha256,
                    a.inspection_date, a.review_sha256)
        require(all(item is None for item in optional) or all(item is not None for item in optional),
                'Complete optional original review inputs required')
        kwargs = {'review_args': optional if optional[0] is not None else None, 'confirmed': True}
        args = (a.index, a.index_sha256, a.followup_sha256)
        if a.operation.startswith('query-'):
            field = query.PIN
            args += (a.filters, a.filters_sha256)
            kwargs.update(cursor_path=a.cursor, cursor_pin=a.cursor_sha256)
            if a.operation == 'query-preview':
                result = query_preview(*args, **kwargs)
            else:
                result = query_retain(*args, target=a.output, page_pin=a.expected_sha256,
                                      verify=a.operation == 'query-verify', **kwargs)
        else:
            field = PIN
            args += (a.policy, a.policy_sha256)
            if a.operation == 'board-preview':
                result = board_preview(*args, **kwargs)
            else:
                result = board_retain(*args, target=a.output, board_pin=a.expected_sha256,
                                      verify=a.operation == 'board-verify', **kwargs)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private follow-up view refused; inspect exact local sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
