"""Reproduce the exact multi-round review queue and bounded local pages."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as views
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator as roundsop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_decision_operator as decisionop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_query as query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _material(base, round_index, round_index_pin, rounds_pin, extras=(), *, include_context=False):
    raw, index = source._read_canonical(round_index, round_index_pin, roundsop.INDEX_LIMIT)
    initial_args, bindings = roundsop._index(index, round_index_pin, base[2])
    protected = [round_index, *extras]
    operator._separate(list(map(Path, protected)))
    value, initial, initial_pin = views._material(*base, initial_args, protected)
    report = roundsop._material(base, initial_args, bindings, protected)
    require(report[rounds.PIN] == rounds_pin, 'Original retained round preview changed')
    final_pin = report['final_selected_review_sha256']
    final = None
    if final_pin is not None:
        root = bindings[-1]['decision_package'][0]
        descriptor = batch._private_bytes(root / decisionop.SOURCE, decisionop.LIMITS[decisionop.SOURCE])
        final_args = roundsop._from_descriptor(descriptor)
        require(final_args[-1] == final_pin, 'Final retained selected review changed')
        _, final, actual_pin = views._material(*base, final_args, protected)
        require(actual_pin == final_pin
                and batch._private_bytes(root / decisionop.SOURCE, decisionop.LIMITS[decisionop.SOURCE]) == descriptor,
                'Final selected descriptor changed during inspection')
    result = queue.project(value, base[2], initial, initial_pin, report, rounds_pin, final, final_pin)
    queue.validate(result, result[queue.PIN])
    require(batch._private_bytes(Path(round_index), roundsop.INDEX_LIMIT) == raw
            and views._material(*base, initial_args, protected) == (value, initial, initial_pin),
            'Original retained round queue inputs changed')
    if include_context:
        return value, initial, initial_pin, report, final, final_pin, result
    return result


def preview(*base, round_index, round_index_pin, rounds_pin, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private round queue reproduction required')
    return _material(base, round_index, round_index_pin, rounds_pin, [target] if target is not None else [])


def retain(*base, round_index, round_index_pin, rounds_pin, target, expected, verify=False, confirmed=False):
    result = preview(*base, round_index=round_index, round_index_pin=round_index_pin,
                     rounds_pin=rounds_pin, target=target, confirmed=confirmed)
    return source._saved(result, queue.PIN, target, expected, queue.MAX_BYTES, verify)


def query_spec_preview(*base, round_index, round_index_pin, rounds_pin, queue_pin, filters,
                       target=None, confirmed=False):
    value = preview(*base, round_index=round_index, round_index_pin=round_index_pin,
                    rounds_pin=rounds_pin, target=target, confirmed=confirmed)
    require(value[queue.PIN] == queue_pin, 'Original round queue preview changed')
    spec = query.specification(value, queue_pin, **filters)
    pin = digest(spec)
    first = query.page(value, queue_pin, spec, pin)
    return spec, {'query_bytes_sha256': pin, 'queue_sha256': queue_pin,
                  'frozen_inventory_count': first['frozen_inventory_count'],
                  'matching_item_count': first['matching_item_count'],
                  'original_gate_resolved': False, 'execution_authorized': False}


def query_spec_retain(*base, round_index, round_index_pin, rounds_pin, queue_pin, filters,
                      target, expected, verify=False, confirmed=False):
    value, receipt = query_spec_preview(*base, round_index=round_index, round_index_pin=round_index_pin,
                                        rounds_pin=rounds_pin, queue_pin=queue_pin, filters=filters,
                                        target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['query_bytes_sha256'] == expected,
            'Original queue query specification changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, query.MAX_BYTES)
    require(batch._private_bytes(Path(target), query.MAX_BYTES) == raw,
            'Retained queue query specification differs')
    return receipt


def page_preview(*base, round_index, round_index_pin, rounds_pin, queue_pin, filters, filters_pin,
                 cursor=None, cursor_pin=None, target=None, confirmed=False):
    require(confirmed is True and (cursor is None) == (cursor_pin is None),
            'Explicit private round query and complete optional cursor required')
    raw, spec = source._read_canonical(filters, filters_pin, query.MAX_BYTES)
    extra = [filters]
    if cursor is not None:
        cursor_raw, continuation = source._read_canonical(cursor, cursor_pin, query.MAX_BYTES)
        extra.append(cursor)
    else:
        cursor_raw, continuation = None, None
    if target is not None:
        extra.append(target)
    value = _material(base, round_index, round_index_pin, rounds_pin, extra)
    require(value[queue.PIN] == queue_pin, 'Original round queue preview changed')
    result = query.page(value, queue_pin, spec, filters_pin, continuation, cursor_pin)
    require(batch._private_bytes(Path(filters), query.MAX_BYTES) == raw
            and (cursor is None or batch._private_bytes(Path(cursor), query.MAX_BYTES) == cursor_raw),
            'Original retained round query or cursor changed')
    return result


def page_retain(*base, target, expected, verify=False, confirmed=False, **kwargs):
    result = page_preview(*base, target=target, confirmed=confirmed, **kwargs)
    return source._saved(result, query.PIN, target, expected, query.MAX_BYTES, verify)


def _roster(values, allowed):
    require(len(values) == len(set(values)), 'Repeated query filter refused')
    return [key for key in allowed if key in values]


def _optional_state(value):
    return None if value == 'not_selected' else value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('preview', 'export', 'verify', 'query-spec-preview', 'query-spec-export',
             'query-spec-verify', 'page-preview', 'page-export', 'page-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--followup-sha256', required=True)
        p.add_argument('--round-index', type=Path, required=True)
        p.add_argument('--round-index-sha256', required=True)
        p.add_argument('--rounds-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith(('query-spec-', 'page-')):
            p.add_argument('--queue-sha256', required=True)
        if name.startswith('query-spec-'):
            p.add_argument('--priority', choices=queue.PRIORITIES, action='append', default=[])
            p.add_argument('--concern', choices=queue.CONCERNS, action='append', default=[])
            p.add_argument('--concern-match', choices=('any', 'all'), default='all')
            p.add_argument('--original-kind', choices=followup.KINDS, action='append', default=[])
            p.add_argument('--final-state', choices=('not_selected', *review.STATES), action='append', default=[])
            p.add_argument('--latest-round', type=int)
            p.add_argument('--arm-id')
            p.add_argument('--criterion')
            p.add_argument('--limit', type=int, default=50)
            p.add_argument('--detail-mode', choices=('category_only', 'exact_subject'), default='category_only')
        elif name.startswith('page-'):
            p.add_argument('--filters', type=Path, required=True)
            p.add_argument('--filters-sha256', required=True)
            p.add_argument('--cursor', type=Path)
            p.add_argument('--cursor-sha256')
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        base = (a.index, a.index_sha256, a.followup_sha256)
        kwargs = {'round_index': a.round_index, 'round_index_pin': a.round_index_sha256,
                  'rounds_pin': a.rounds_sha256, 'confirmed': True}
        if a.operation.startswith('query-spec-'):
            field = 'query_bytes_sha256'
            kwargs.update(queue_pin=a.queue_sha256,
                          filters={'priorities': _roster(a.priority, queue.PRIORITIES),
                                   'concerns': _roster(a.concern, queue.CONCERNS),
                                   'concern_match': a.concern_match,
                                   'original_kinds': _roster(a.original_kind, followup.KINDS),
                                   'final_states': _roster([_optional_state(row) for row in a.final_state],
                                                           (None, *review.STATES)),
                                   'latest_round': a.latest_round, 'arm_id': a.arm_id,
                                   'criterion': a.criterion, 'limit': a.limit, 'detail_mode': a.detail_mode})
            if a.operation == 'query-spec-preview':
                _, result = query_spec_preview(*base, **kwargs)
            else:
                result = query_spec_retain(*base, target=a.output, expected=a.expected_sha256,
                                           verify=a.operation == 'query-spec-verify', **kwargs)
        elif a.operation.startswith('page-'):
            field = query.PIN
            kwargs.update(queue_pin=a.queue_sha256, filters=a.filters, filters_pin=a.filters_sha256,
                          cursor=a.cursor, cursor_pin=a.cursor_sha256)
            if a.operation == 'page-preview':
                result = page_preview(*base, **kwargs)
            else:
                result = page_retain(*base, target=a.output, expected=a.expected_sha256,
                                     verify=a.operation == 'page-verify', **kwargs)
        else:
            field = queue.PIN
            if a.operation == 'preview':
                result = preview(*base, **kwargs)
            else:
                result = retain(*base, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', **kwargs)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private round review queue refused; inspect exact retained local sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
