"""Bounded private retrieval of a verified investigation transition ledger."""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_lineage_ledger as ledger
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

QUERY = 'openworkgraph.delivery-advisory-investigation-lineage-ledger-query.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-ledger-page.v1'
CURSOR = 'openworkgraph.delivery-advisory-investigation-lineage-ledger-cursor.v1'
PIN = 'advisory_investigation_lineage_ledger_page_sha256'
VIEWS = ('transition', 'compact_transition')
FILTERS = ('all', 'acceptance_gained', 'acceptance_lost', 'earlier_acceptance_preserved', 'no_acceptance_change')
MIN_BYTES = 4096
MAX_BYTES = 128 * 1024
require = ledger.require
canonical = ledger.canonical
digest = ledger.digest
exact = ledger.exact


def query(view='compact_transition', *, kinds=(), versions=(), acceptance_filter='all', max_rows=20, max_bytes=16384):
    value = {'format': QUERY, 'view': view, 'kinds': list(kinds), 'versions': list(versions),
             'acceptance_filter': acceptance_filter, 'max_rows': max_rows, 'max_bytes': max_bytes}
    return validate(value)


def validate(value):
    exact(value, ('format', 'view', 'kinds', 'versions', 'acceptance_filter', 'max_rows', 'max_bytes'))
    require(value['format'] == QUERY and value['view'] in VIEWS and value['acceptance_filter'] in FILTERS,
            'Explicit supported transition query required')
    kinds, versions = value['kinds'], value['versions']
    require(isinstance(kinds, list) and len(kinds) <= len(ledger.KINDS)
            and all(kind in ledger.KINDS for kind in kinds) and len(set(kinds)) == len(kinds)
            and isinstance(versions, list) and len(versions) <= scope.MAX_VERSIONS,
            'Explicit bounded transition selector population required')
    for number in versions:
        scope.facts.integer(number, 1, scope.MAX_VERSIONS)
    require(len(set(versions)) == len(versions), 'Duplicate version selector')
    scope.facts.integer(value['max_rows'], 1, ledger.MAX_TRANSITIONS)
    scope.facts.integer(value['max_bytes'], MIN_BYTES, MAX_BYTES)
    return value


def _snapshot(value):
    exact(value, ('scope_sha256', 'summary_sha256', 'lineage_sha256', 'progress_sha256', 'version_count',
                  'plan_sha256', 'evidence_sha256', 'acceptance_sha256', 'planned_task_count',
                  'local_acceptance_count', 'task_progress_counts', 'original_proposal_count'))
    require(all(scope.facts.pin(value[key]) for key in ('scope_sha256', 'summary_sha256', 'lineage_sha256',
                                                       'progress_sha256', 'plan_sha256'))
            and all(value[key] is None or scope.facts.pin(value[key]) for key in ('evidence_sha256', 'acceptance_sha256'))
            and (value['evidence_sha256'] is not None or value['acceptance_sha256'] is None),
            'Invalid exact retained snapshot identity')
    scope.facts.integer(value['version_count'], 2, scope.MAX_VERSIONS)
    total = scope.facts.integer(value['planned_task_count'], 0, 64)
    accepted = scope.facts.integer(value['local_acceptance_count'], 0, total)
    scope.facts.integer(value['original_proposal_count'], 0, 100000)
    counts = value['task_progress_counts']
    exact(counts, ledger.STATES)
    for count in counts.values():
        scope.facts.integer(count, 0, total)
    require(sum(counts.values()) == total and counts[ledger.STATES[-1]] == accepted
            and (counts[ledger.STATES[0]] == total if value['evidence_sha256'] is None else counts[ledger.STATES[0]] == 0)
            and (value['acceptance_sha256'] is not None or counts[ledger.STATES[3]] == accepted == 0),
            'Retained ledger snapshot denominator or missingness differs')
    return value


def source(report, pin):
    session._pinned(report, pin, ledger.PIN, ledger.FORMAT)
    require(report['all_declared_transitions_reconciled'] is True
            and all(report.get(key) is False for key in ('historical_completeness_verified', 'chronological_order_verified',
                'unique_accepted_task_count_inferred', 'actual_task_execution_verified', 'measurement_truth_verified',
                'business_outcome_verified', 'production_deployment_approved'))
            and type(report.get('resolved_original_action_count')) is int and report['resolved_original_action_count'] == 0,
            'Original retained ledger cannot assert complete history or execution')
    previous = _snapshot(report['initial'])
    rows = report['transitions']
    count = scope.facts.integer(report['transition_count'], 0, ledger.MAX_TRANSITIONS)
    require(isinstance(rows, list) and len(rows) == count, 'Original transition population differs')
    seen_scopes, seen_receipts = {previous['scope_sha256']}, set()
    first_progress_occurrence = {previous['progress_sha256']: 0}
    recurrence_count = 0
    kinds = dict.fromkeys(ledger.KINDS, 0)
    lost_total = gained_total = historical_total = 0
    for number, row in enumerate(rows, 1):
        exact(row, ('transition_number', 'kind', 'receipt_sha256', 'previous', 'current', 'local_acceptance_lost_count',
                    'local_acceptance_newly_declared_count', 'prior_version_local_acceptance_count_at_extension',
                    'previous_occurrence_of_current_progress', 'execution_authorized'))
        current = _snapshot(row['current'])
        kind = row['kind']
        require(type(row['transition_number']) is int and row['transition_number'] == number and kind in kinds
                and row['previous'] == previous and row['execution_authorized'] is False
                and scope.facts.pin(row['receipt_sha256']) and row['receipt_sha256'] not in seen_receipts
                and current['scope_sha256'] not in seen_scopes
                and current['original_proposal_count'] == previous['original_proposal_count'],
                'Original ordered transition identities do not reconcile')
        lost = scope.facts.integer(row['local_acceptance_lost_count'], 0, previous['local_acceptance_count'])
        gained = scope.facts.integer(row['local_acceptance_newly_declared_count'], 0, current['local_acceptance_count'])
        historical = scope.facts.integer(row['prior_version_local_acceptance_count_at_extension'], 0,
                                         previous['local_acceptance_count'])
        if kind == ledger.KINDS[-1]:
            require(current['version_count'] == previous['version_count'] + 1 and current['plan_sha256'] != previous['plan_sha256']
                    and current['lineage_sha256'] != previous['lineage_sha256']
                    and current['evidence_sha256'] is current['acceptance_sha256'] is None
                    and lost == gained == 0 and historical == previous['local_acceptance_count'],
                    'Original extension does not preserve historical acceptance')
        else:
            require(current['version_count'] == previous['version_count'] and current['plan_sha256'] == previous['plan_sha256']
                    and current['lineage_sha256'] == previous['lineage_sha256']
                    and current['planned_task_count'] == previous['planned_task_count']
                    and current['local_acceptance_count'] == previous['local_acceptance_count'] - lost + gained
                    and historical == 0, 'Original revision acceptance counts do not reconcile')
            if kind == ledger.KINDS[0]:
                require(current['evidence_sha256'] is not None and current['evidence_sha256'] != previous['evidence_sha256']
                        and current['acceptance_sha256'] is None and gained == 0,
                        'Evidence revision cannot inherit acceptance')
            else:
                require(current['evidence_sha256'] == previous['evidence_sha256'] is not None
                        and current['acceptance_sha256'] is not None
                        and current['acceptance_sha256'] != previous['acceptance_sha256'],
                        'Acceptance revision must bind exact unchanged evidence')
        recurring = first_progress_occurrence.get(current['progress_sha256'])
        require(row['previous_occurrence_of_current_progress'] == recurring
                and (recurring is None or type(row['previous_occurrence_of_current_progress']) is int),
                'Original recurring progress occurrence differs')
        recurrence_count += int(recurring is not None)
        kinds[kind] += 1
        lost_total += lost
        gained_total += gained
        historical_total += historical
        seen_scopes.add(current['scope_sha256'])
        first_progress_occurrence.setdefault(current['progress_sha256'], number)
        seen_receipts.add(row['receipt_sha256'])
        previous = current
    require(report['current'] == previous and report['transition_kind_counts'] == kinds
            and report['recurring_progress_occurrence_count'] == recurrence_count
            and report['local_acceptance_loss_occurrences'] == lost_total
            and report['local_acceptance_gain_occurrences'] == gained_total
            and report['earlier_version_acceptance_occurrences_at_extension'] == historical_total,
            'Original transition ledger totals or current scope differ')
    return rows


def _match(row, value):
    if value['kinds'] and row['kind'] not in value['kinds']:
        return False
    if value['versions'] and row['current']['version_count'] not in value['versions']:
        return False
    lost, gained = row['local_acceptance_lost_count'], row['local_acceptance_newly_declared_count']
    historical = row['prior_version_local_acceptance_count_at_extension']
    return {'all': True, 'acceptance_gained': gained > 0, 'acceptance_lost': lost > 0,
            'earlier_acceptance_preserved': historical > 0,
            'no_acceptance_change': lost == gained == historical == 0}[value['acceptance_filter']]


def _compact(row):
    result = {key: deepcopy(value) for key, value in row.items() if key not in ('previous', 'current')}
    keys = ('scope_sha256', 'progress_sha256', 'version_count', 'plan_sha256', 'evidence_sha256', 'acceptance_sha256',
            'planned_task_count', 'local_acceptance_count')
    for name in ('previous', 'current'):
        result[name] = {key: row[name][key] for key in keys}
    return result


def _cursor(pin, query_pin, offset):
    return {'format': CURSOR, 'ledger_sha256': pin, 'query_sha256': query_pin, 'offset': offset}


def page(report, pin, value, cursor=None):
    validate(value)
    rows = source(report, pin)
    require(all(report['initial']['version_count'] <= number <= report['current']['version_count']
                for number in value['versions']), 'Version selector outside exact retained ledger')
    selected = [row for row in rows if _match(row, value)]
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        exact(cursor, ('format', 'ledger_sha256', 'query_sha256', 'offset'))
        offset = scope.facts.integer(cursor['offset'], 1, len(selected) - 1)
        require(cursor == _cursor(pin, query_pin, offset), 'Continuation does not bind exact retained source and query')
    project = _compact if value['view'] == VIEWS[1] else deepcopy

    def body(items):
        end = offset + len(items)
        result = {'format': FORMAT, 'ledger_sha256': pin, 'query_sha256': query_pin, 'query': deepcopy(value),
                  'total_transitions_before_filters': len(rows), 'matching_transitions': len(selected),
                  'excluded_by_filters': len(rows) - len(selected), 'rows_before_page': offset,
                  'returned_rows': len(items), 'remaining_matching_rows': len(selected) - end,
                  'rows': items, 'next_cursor': _cursor(pin, query_pin, end) if end < len(selected) else None,
                  'all_matching_rows_on_this_page': offset == 0 and end == len(selected),
                  'historical_completeness_verified': False, 'chronological_order_verified': False,
                  'actual_task_execution_verified': False, 'business_outcome_verified': False,
                  'execution_authorized': False, 'external_distribution_authorized': False}
        result[PIN] = digest(result)
        return result

    result = body([])
    require(len(canonical(result)) <= value['max_bytes'], 'Ledger page metadata exceeds byte budget')
    for row in selected[offset:offset + value['max_rows']]:
        candidate = body([*result['rows'], project(row)])
        if len(canonical(candidate)) > value['max_bytes']:
            break
        result = candidate
    require(result['rows'] or not selected[offset:], 'Next complete ledger row exceeds byte budget')
    return result
