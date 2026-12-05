"""Reconcile an explicitly ordered chain of independently verified scope transitions.

This projection never discovers files, executes tasks, or establishes a complete
history. An operator must reproduce every scope and transition before calling it.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension as extension
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-ledger.v1'
PIN = 'advisory_investigation_lineage_ledger_sha256'
SUMMARY_FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-scope-summary.v1'
SUMMARY_PIN = 'advisory_investigation_lineage_scope_summary_sha256'
EXTENSION_FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-scope-extension-bundle.v1'
EXTENSION_PIN = 'advisory_investigation_lineage_scope_extension_bundle_sha256'
KINDS = (*scope.REVISIONS, 'plan_extension')
STATES = ('evidence_report_not_retained', 'declared_criteria_incomplete',
          'acceptance_report_not_retained', 'declared_acceptance_incomplete', 'local_acceptance_declared')
MAX_TRANSITIONS = 64
MAX_REPORT_BYTES = 512 * 1024
require = scope.require
canonical = scope.canonical
digest = scope.digest
exact = scope.exact


def _report_pin(stage, kind):
    row = stage[kind]
    return row['report_sha256'] if row is not None else None


def _snapshot(value, pin, summary, summary_pin):
    value = scope.source(value, pin)
    session._pinned(summary, summary_pin, SUMMARY_PIN, SUMMARY_FORMAT)
    stage = value['stages'][-1]
    evidence = _report_pin(stage, 'evidence')
    acceptance = _report_pin(stage, 'acceptance')
    require(summary['scope_sha256'] == pin
            and summary['plan_lineage_sha256'] == value['lineage_report']['sha256']
            and summary['lineage_progress_sha256'] == value['progress_report']['sha256']
            and summary['version_count'] == len(value['stages'])
            and summary['latest_plan_sha256'] == stage['investigation_plan_sha256']
            and summary['latest_evidence_sha256'] == evidence
            and summary['latest_acceptance_sha256'] == acceptance
            and summary.get('business_outcome_verified') is False
            and type(summary.get('resolved_original_action_count')) is int
            and summary['resolved_original_action_count'] == 0,
            'Summary does not bind the exact current scope')
    total = scope.facts.integer(summary['current_planned_task_count'], 0, 64)
    counts = summary['current_planned_task_progress_counts']
    exact(counts, STATES)
    for count in counts.values():
        scope.facts.integer(count, 0, total)
    accepted = scope.facts.integer(summary['current_local_acceptance_count'], 0, total)
    proposals = scope.facts.integer(summary['original_proposal_count'], 0, 100000)
    require(sum(counts.values()) == total and accepted == counts[STATES[-1]]
            and (evidence is not None or counts[STATES[0]] == total)
            and (evidence is None or counts[STATES[0]] == 0)
            and (acceptance is not None or accepted == counts[STATES[3]] == 0),
            'Current scope summary task denominators or missingness differ')
    return {'scope_sha256': pin, 'summary_sha256': summary_pin,
            'lineage_sha256': value['lineage_report']['sha256'],
            'progress_sha256': value['progress_report']['sha256'],
            'version_count': len(value['stages']), 'plan_sha256': stage['investigation_plan_sha256'],
            'evidence_sha256': evidence, 'acceptance_sha256': acceptance,
            'planned_task_count': total, 'local_acceptance_count': accepted,
            'task_progress_counts': deepcopy(counts), 'original_proposal_count': proposals}


def _revision(old, current, left, right, receipt, pin, kind):
    session._pinned(receipt, pin, session.PIN, session.FORMAT)
    require(receipt['kind'] == kind and receipt['local_revision_applied'] is True
            and receipt['earlier_scope_preserved'] is True
            and receipt['earlier_version_count_unchanged'] == left['version_count'] - 1
            and receipt['previous_lineage_progress_sha256'] == left['progress_sha256']
            and receipt['current_lineage_progress_sha256'] == right['progress_sha256']
            and receipt['current_plan_sha256'] == left['plan_sha256'] == right['plan_sha256']
            and receipt['current_evidence_sha256'] == right['evidence_sha256']
            and receipt['current_acceptance_sha256'] == right['acceptance_sha256']
            and left['planned_task_count'] == right['planned_task_count']
            and current == scope.replace_progress(old, left['scope_sha256'], kind,
                                                  current['progress_report'], current['stages']),
            'Revision does not preserve exact plan and prior version scope')
    lost = scope.facts.integer(receipt['local_acceptance_lost_count'], 0, left['local_acceptance_count'])
    gained = scope.facts.integer(receipt['local_acceptance_newly_declared_count'], 0,
                                 right['local_acceptance_count'])
    require(left['local_acceptance_count'] - lost + gained == right['local_acceptance_count'],
            'Revision local acceptance transition counts do not reconcile')
    if kind == KINDS[0]:
        require(gained == 0 and lost == left['local_acceptance_count'] and right['acceptance_sha256'] is None,
                'Evidence revision cannot inherit acceptance or create new acceptance')
    return lost, gained, 0


def _extension(old, current, left, right, receipt, pin):
    session._pinned(receipt, pin, EXTENSION_PIN, EXTENSION_FORMAT)
    old_args, new_args = old['source_arguments'], current['source_arguments']
    tail = new_args[len(old_args):]
    require(new_args[:len(old_args)] == old_args and len(tail) == 10
            and tail[0] == '--lineage-plan' and tail[5] == '--lineage-amendment',
            'Extension must append exactly one explicit plan and adjacent amendment')
    plan, amendment = extension.plan_entry(*tail[1:5]), extension.amendment_entry(*tail[6:10])
    require(current == extension.extend(old, left['scope_sha256'], plan, amendment,
                                         current['lineage_report'], current['progress_report'])
            and receipt['previous_plan_lineage_sha256'] == left['lineage_sha256']
            and receipt['current_plan_lineage_sha256'] == right['lineage_sha256']
            and receipt['previous_lineage_progress_sha256'] == left['progress_sha256']
            and receipt['current_lineage_progress_sha256'] == right['progress_sha256']
            and receipt['previous_version_count'] == left['version_count']
            and receipt['current_version_count'] == right['version_count'] == left['version_count'] + 1
            and receipt['retained_amendment_sha256'] == amendment['report_sha256']
            and receipt['current_plan_sha256'] == right['plan_sha256']
            and receipt['current_planned_task_count'] == right['planned_task_count']
            and receipt['current_evidence_sha256'] is right['evidence_sha256'] is None
            and receipt['current_acceptance_sha256'] is right['acceptance_sha256'] is None
            and receipt['earlier_task_occurrences_preserved'] is True
            and receipt['earlier_proposal_occurrences_preserved'] is True
            and receipt['prior_evidence_carried_forward'] is False
            and receipt['prior_acceptance_carried_forward'] is False,
            'Extension receipt does not bind exact unobserved new version')
    # Earlier acceptance remains historical; it is not withdrawn.
    return 0, 0, left['local_acceptance_count']


def snapshot(value, pin, summary, summary_pin):
    _snapshot(value, pin, summary, summary_pin)
    return {'scope': deepcopy(value), 'scope_sha256': pin,
            'summary': deepcopy(summary), 'summary_sha256': summary_pin}


def _unpack(value):
    exact(value, ('scope', 'scope_sha256', 'summary', 'summary_sha256'))
    return _snapshot(value['scope'], value['scope_sha256'], value['summary'], value['summary_sha256'])


def transition(kind, receipt, pin, current):
    require(kind in KINDS, 'Explicit supported transition kind required')
    _unpack(current)
    return {'kind': kind, 'receipt': deepcopy(receipt), 'receipt_sha256': pin, 'current': deepcopy(current)}


def project(initial, transitions):
    left = _unpack(initial)
    first = deepcopy(left)
    require(isinstance(transitions, list) and len(transitions) <= MAX_TRANSITIONS,
            'Explicit bounded ordered transition population required')
    old = initial['scope']
    seen_scopes, seen_receipts = {left['scope_sha256']}, set()
    first_progress_occurrence = {left['progress_sha256']: 0}
    rows = []
    for ordinal, item in enumerate(transitions, 1):
        exact(item, ('kind', 'receipt', 'receipt_sha256', 'current'))
        kind, receipt, pin = item['kind'], item['receipt'], item['receipt_sha256']
        require(kind in KINDS and scope.facts.pin(pin) and pin not in seen_receipts,
                'Unsupported or repeated retained transition')
        right = _unpack(item['current'])
        current = item['current']['scope']
        require(right['scope_sha256'] not in seen_scopes
                and receipt['original_scope_sha256'] == left['scope_sha256']
                and receipt['updated_scope_sha256'] == right['scope_sha256']
                and right['original_proposal_count'] == first['original_proposal_count']
                and all(receipt.get(key) is False for key in ('actual_task_execution_verified',
                        'business_outcome_verified', 'production_deployment_approved'))
                and type(receipt.get('resolved_original_action_count')) is int
                and receipt['resolved_original_action_count'] == 0,
                'Stale, repeated, forked or incompatible scope transition')
        if kind == KINDS[-1]:
            lost, gained, historical = _extension(old, current, left, right, receipt, pin)
        else:
            lost, gained, historical = _revision(old, current, left, right, receipt, pin, kind)
        recurring = first_progress_occurrence.get(right['progress_sha256'])
        rows.append({'transition_number': ordinal, 'kind': kind, 'receipt_sha256': pin,
                     'previous': deepcopy(left), 'current': deepcopy(right), 'local_acceptance_lost_count': lost,
                     'local_acceptance_newly_declared_count': gained,
                     'prior_version_local_acceptance_count_at_extension': historical,
                     'previous_occurrence_of_current_progress': recurring,
                     'execution_authorized': False})
        seen_scopes.add(right['scope_sha256'])
        first_progress_occurrence.setdefault(right['progress_sha256'], ordinal)
        seen_receipts.add(pin)
        old, left = current, right
    counts = dict.fromkeys(KINDS, 0)
    counts.update(Counter(row['kind'] for row in rows))
    result = {'format': FORMAT, 'initial': first, 'current': left, 'transition_count': len(rows),
              'transition_kind_counts': counts, 'transitions': rows,
              'recurring_progress_occurrence_count': sum(
                  row['previous_occurrence_of_current_progress'] is not None for row in rows),
              'local_acceptance_loss_occurrences': sum(row['local_acceptance_lost_count'] for row in rows),
              'local_acceptance_gain_occurrences': sum(row['local_acceptance_newly_declared_count'] for row in rows),
              'earlier_version_acceptance_occurrences_at_extension': sum(
                  row['prior_version_local_acceptance_count_at_extension'] for row in rows),
              'all_declared_transitions_reconciled': True, 'historical_completeness_verified': False,
              'chronological_order_verified': False, 'unique_accepted_task_count_inferred': False,
              'actual_task_execution_verified': False, 'measurement_truth_verified': False,
              'business_outcome_verified': False, 'production_deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False,
              'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private transition ledger exceeds byte budget')
    return result
