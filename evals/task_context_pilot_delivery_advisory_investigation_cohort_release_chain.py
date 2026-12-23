"""Reconcile exact retained release context bundles across continuation stages.

Every stage is reproduced against the same independently verified release
history. A continuation must preserve the initial query identities and
advance each exact cursor without gaps. Context retention does not prove
that an external agent consumed any preceding page.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-release-context-chain.v1'
PIN = 'advisory_release_context_chain_sha256'
MAX_STAGES = 12
MAX_REPORT_BYTES = 2 * 1024 * 1024
MAX_CHAIN_BYTES = 4 * 1024 * 1024
require = cohort.require
digest = cohort.digest
canonical = cohort.canonical


def stage(plan, files, receipt, expected):
    require(isinstance(plan, dict) and isinstance(files, dict) and isinstance(receipt, dict)
            and pair.pin(expected), 'Complete retained release context stage required')
    return (plan, files, receipt, expected)


@replay.unchanged_sources
def _material(report, source_pin, value):
    require(isinstance(value, (tuple, list)) and len(value) == 4,
            'Complete retained release context stage required')
    plan, files, receipt, expected = stage(*value)
    original_files, original_receipt = context.build(report, source_pin, plan)
    require(expected == original_receipt[context.PIN]
            and receipt == original_receipt and files == original_files
            and all(type(raw) is bytes for raw in files.values()),
            'Original release context stage differs from exact recomputation')
    return plan, receipt, files


def _initial(plan, receipt):
    states = {}
    for number, (entry, coverage) in enumerate(zip(plan['queries'], receipt['queries']), 1):
        query_pin = coverage['query_sha256']
        require(query_pin == digest(entry['query'])
                and query_pin not in states
                and coverage['query_number'] == number
                and coverage['start_cursor'] == entry['start_cursor'],
                'Original initial release query population differs')
        states[query_pin] = {
            'original_query_number': number,
            'query': deepcopy(entry['query']), 'query_sha256': query_pin,
            'initial_start_cursor': deepcopy(entry['start_cursor']),
            'resume_cursor': deepcopy(entry['start_cursor']),
            'effective_release_range': coverage['effective_release_range'],
            'total_rows_before_filters': coverage['total_rows_before_filters'],
            'matching_rows': coverage['matching_rows'],
            'excluded_by_filters': coverage['excluded_by_filters'],
            'rows_before_initial_start': coverage['rows_before_start'],
            'emitted_rows': 0, 'page_count': 0,
            'completed_stage_number': None, 'stage_observations': [],
        }
    return states


def _consume(states, receipt, number):
    active = [key for key, state in states.items() if state['completed_stage_number'] is None]
    require(active == [row['query_sha256'] for row in receipt['queries']],
            'Continuation omitted or repeated an original query')
    refs = []
    for row in receipt['queries']:
        state = states[row['query_sha256']]
        require(all(row[key] == state[key] for key in ('query', 'effective_release_range',
                    'total_rows_before_filters', 'matching_rows', 'excluded_by_filters'))
                and row['start_cursor'] == state['resume_cursor']
                and row['rows_before_start'] == state['rows_before_initial_start'] + state['emitted_rows'],
                'Continuation changed original query identity, population or offset')
        state['emitted_rows'] += row['emitted_rows']
        state['page_count'] += row['page_count']
        state['resume_cursor'] = deepcopy(row['resume_cursor'])
        if row['disposition'] in context.DISPOSITIONS[2:]:
            require(row['remaining_rows'] == 0 and row['resume_cursor'] is None
                    and row['page_count'] >= 1,
                    'Completed continuation query does not have an exact retained terminal page')
            state['completed_stage_number'] = number
        require(state['matching_rows'] == state['rows_before_initial_start']
                + state['emitted_rows'] + row['remaining_rows'],
                'Cumulative release query population does not reconcile')
        state['stage_observations'].append({
            'stage_number': number, 'stage_query_number': row['query_number'],
            'rows_before_stage': row['rows_before_start'], 'emitted_rows': row['emitted_rows'],
            'remaining_rows_after_stage': row['remaining_rows'],
            'page_count': row['page_count'], 'disposition': row['disposition'],
        })
    for ref in receipt['pages']:
        row = receipt['queries'][ref['query_number'] - 1]
        state = states[row['query_sha256']]
        refs.append({
            'stage_number': number, 'original_query_number': state['original_query_number'],
            'query_sha256': state['query_sha256'], **deepcopy(ref),
        })
    return refs


def _next_plan(previous, receipt, value):
    """Enforce exact active query continuation, permitting only new budgets."""
    remaining = [context.entry(row['query'], row['resume_cursor']) for row in receipt['queries']
                 if row['disposition'] in context.DISPOSITIONS[:2]]
    require(bool(remaining), 'A complete release context cannot have another continuation stage')
    recomputed = context.plan(remaining, max_pages=value['max_pages'],
                             max_total_bytes=value['max_total_bytes'])
    require(recomputed == value, 'Continuation plan does not preserve exact unfinished queries')
    require(receipt['any_page_emitted'] or previous != value,
            'Repeated zero-progress release context stage')


def _summary(state):
    remaining = state['matching_rows'] - state['rows_before_initial_start'] - state['emitted_rows']
    require(remaining >= 0, 'Negative cumulative query remainder')
    done = state['completed_stage_number'] is not None
    disposition = ('complete_matching_population' if done and state['rows_before_initial_start'] == 0
                   else 'complete_from_declared_cursor' if done
                   else 'partial_budget_limited' if state['page_count'] else 'not_emitted')
    return {**deepcopy(state), 'remaining_rows': remaining, 'disposition': disposition}


def audit(report, source_pin, stages):
    """Return exact cumulative coverage and per-stage provenance, without imputation."""
    require(isinstance(stages, (tuple, list)) and 1 <= len(stages) <= MAX_STAGES,
            'Explicit bounded release context stage population required')
    states = None
    headers, refs = [], []
    seen = set()
    prior_plan = prior_receipt = None
    total_bytes = 0
    for number, row in enumerate(stages, 1):
        plan, receipt, files = _material(report, source_pin, row)
        require(receipt[context.PIN] not in seen, 'Duplicate exact retained release context stage')
        seen.add(receipt[context.PIN])
        if states is None:
            states = _initial(plan, receipt)
        else:
            _next_plan(prior_plan, prior_receipt, plan)
        size = sum(map(len, files.values()))
        total_bytes += size
        require(total_bytes <= MAX_CHAIN_BYTES, 'Release context chain exceeds aggregate byte budget')
        refs.extend(_consume(states, receipt, number))
        headers.append({
            'stage_number': number, 'plan_sha256': receipt['plan_sha256'],
            'bundle_sha256': receipt[context.PIN], 'query_count': receipt['query_count'],
            'page_count': receipt['page_count'], 'page_file_bytes': receipt['page_file_bytes'],
            'total_retained_file_bytes': size, 'any_page_emitted': receipt['any_page_emitted'],
            'all_queries_complete_from_declared_start': receipt['all_queries_complete_from_declared_start'],
        })
        prior_plan, prior_receipt = plan, receipt
    queries = [_summary(state) for state in states.values()]
    require(sum(row['page_count'] for row in queries) == len(refs)
            == sum(row['page_count'] for row in headers),
            'Original cumulative page inventory differs')
    result = {
        'format': FORMAT, 'release_history_sha256': source_pin,
        'cohort_specification_sha256': report['cohort_specification_sha256'],
        'initial_plan_sha256': headers[0]['plan_sha256'],
        'stage_count': len(headers), 'query_count': len(queries), 'page_count': len(refs),
        'zero_page_stage_count': sum(not row['any_page_emitted'] for row in headers),
        'total_retained_file_bytes': total_bytes,
        'all_queries_complete_from_initial_start': all(row['completed_stage_number'] is not None for row in queries),
        'all_initial_query_populations_included': all(
            row['disposition'] == 'complete_matching_population' for row in queries),
        'stages': headers, 'queries': queries, 'pages': refs,
        **dict.fromkeys(cohort.FALSE_FIELDS, False),
        'case_independence_verified': False, 'chronological_order_verified': False,
        'prior_context_consumption_verified': False, 'resolved_original_action_count': 0,
        'interpretation': ('Exact retained release context continuation. Initial cursor prefixes '
                           'remain omitted. Query populations may overlap; repeated query rows '
                           'do not establish distinct cases or outcomes. Retained pages do not '
                           'prove prior external AI consumption or authorization.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Release context chain report exceeds byte budget')
    return result
