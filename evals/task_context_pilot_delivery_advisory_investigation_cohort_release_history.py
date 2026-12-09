"""Frozen cohort release history: explicit retained observations, not chronology.

All releases share the exact same frozen roster. Callers independently
reproduce source cohort reports. The declared ordering is local operator
metadata, not a trusted timeline or evidence of actual business impact.
"""
from collections import Counter
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_matched_control as control
from . import task_context_pilot_delivery_advisory_investigation_cohort_revision as revision
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair

FORMAT = 'openworkgraph.delivery-advisory-investigation-cohort-release-history.v1'
PIN = 'advisory_investigation_cohort_release_history_sha256'
MAX_RELEASES = 12
MAX_REPORT_BYTES = 8 * 1024 * 1024
require = cohort.require
digest = cohort.digest
canonical = cohort.canonical
exact = cohort.exact
POLICIES = revision.POLICIES


def _day(value):
    require(isinstance(value, str) and len(value) == 10, 'Explicit ISO release date required')
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value, 'Expected canonical release date')
    return value


def release(label, declared_date, report, report_pin):
    cohort.identifier(label)
    _day(declared_date)
    require(isinstance(report, dict) and pair.pin(report_pin),
            'Explicit complete retained cohort release and independent pin required')
    return {'release_id': label, 'declared_date': declared_date,
            'report': report, 'report_sha256': report_pin}


def _header(number, value):
    report = value['report']
    return {
        'release_number': number, 'release_id': value['release_id'],
        'declared_date': value['declared_date'], 'cohort_report_sha256': value['report_sha256'],
        'retained_report_case_count': report['retained_report_case_count'],
        'missing_report_case_count': report['missing_report_case_count'],
        'comparable_case_count': report['comparable_case_count'],
        'all_frozen_cases_comparable': report['all_frozen_cases_comparable'],
        'all_frozen_declared_change_criteria_met': report['all_frozen_declared_change_criteria_met'],
    }


def _row(number, row):
    return {
        'release_number': number, 'case_sha256': digest(row),
        'outcome_report_sha256': row['outcome_report_sha256'],
        'baseline_snapshot_sha256': row['baseline_snapshot_sha256'],
        'followup_snapshot_sha256': row['followup_snapshot_sha256'],
        'pair_comparable': row['pair_comparable'], 'disposition': row['disposition'],
        'directional_improvement': row['directional_improvement'],
    }


def _case(original, inventories):
    rows = [_row(number, cases[original['case_id']])
            for number, cases in enumerate(inventories, 1)]
    changes = []
    observed = False
    last_retained = None
    nonadjacent_reappearances = 0
    replaced_after_gap = 0
    for number, cases in enumerate(inventories, 1):
        row = cases[original['case_id']]
        pin = row['outcome_report_sha256']
        if number > 1:
            before = inventories[number - 2][original['case_id']]
            change = revision._change(before, row)
            reappeared = pin is not None and before['outcome_report_sha256'] is None and observed
            replaced = reappeared and pin != last_retained
            nonadjacent_reappearances += reappeared
            replaced_after_gap += replaced
            changes.append({
                'from_release_number': number - 1, 'to_release_number': number,
                'change': change, 'reappeared_after_unretained_release': reappeared,
                'different_report_after_unretained_release': replaced,
                'last_previously_retained_report_sha256': last_retained if reappeared else None,
            })
        if pin is not None:
            observed = True
            last_retained = pin
    retained = [row['release_number'] for row in rows if row['outcome_report_sha256'] is not None]
    counts = dict.fromkeys(revision.CHANGES, 0)
    counts.update(Counter(row['change'] for row in changes))
    return {
        'case_id': original['case_id'], 'group_id': original['group_id'],
        'investigation_plan_sha256': original['investigation_plan_sha256'],
        'protocol_bytes_sha256': original['protocol_bytes_sha256'],
        'task_id': original['task_id'], 'task_sha256': original['task_sha256'],
        'criterion_id': original['criterion_id'],
        'retained_release_count': len(retained),
        'comparable_release_count': sum(row['pair_comparable'] for row in rows),
        'first_retained_release_number': retained[0] if retained else None,
        'last_retained_release_number': retained[-1] if retained else None,
        'distinct_retained_outcome_report_count': len({
            row['outcome_report_sha256'] for row in rows if row['outcome_report_sha256'] is not None}),
        'reappearance_after_gap_count': nonadjacent_reappearances,
        'replacement_after_gap_count': replaced_after_gap,
        'change_counts': counts, 'releases': rows, 'transitions': changes,
    }


def _group(group, cases, reports):
    selected = [row for row in cases if row['group_id'] == group['group_id']]
    counts = dict.fromkeys(revision.CHANGES, 0)
    for row in selected:
        for key, count in row['change_counts'].items():
            counts[key] += count
    series = []
    for number, report in enumerate(reports, 1):
        summary = next(row for row in report['groups'] if row['group_id'] == group['group_id'])
        series.append({
            'release_number': number, 'frozen_case_count': summary['declared_case_count'],
            'retained_report_count': summary['retained_report_count'],
            'comparable_case_count': summary['comparable_case_count'],
            'declared_success_fraction_all_frozen_cases': summary['declared_success_fraction_all_frozen_cases'],
            'declared_success_fraction_comparable_cases_only': summary['declared_success_fraction_comparable_cases_only'],
        })
    require(all(row['frozen_case_count'] == len(selected) for row in series),
            'Frozen release group denominator changed')
    return {
        **deepcopy(group), 'frozen_case_count': len(selected),
        'case_transition_counts': counts,
        'cases_ever_retained_count': sum(row['retained_release_count'] > 0 for row in selected),
        'cases_never_retained_count': sum(row['retained_release_count'] == 0 for row in selected),
        'cases_retained_in_every_release_count': sum(
            row['retained_release_count'] == len(reports) for row in selected),
        'cases_reappearing_after_gap_count': sum(row['reappearance_after_gap_count'] > 0 for row in selected),
        'cases_replaced_after_gap_count': sum(row['replacement_after_gap_count'] > 0 for row in selected),
        'releases': series,
    }


def project(spec, spec_pin, releases, *, policy='report_all_changes'):
    """Reconcile complete frozen case inventory across explicitly retained releases."""
    cohort.validate(spec)
    require(pair.pin(spec_pin) and digest(spec) == spec_pin,
            'Independent exact frozen cohort specification required')
    require(policy in POLICIES and isinstance(releases, (list, tuple))
            and 2 <= len(releases) <= MAX_RELEASES,
            'Explicit bounded retained release population and policy required')
    labels = set()
    prior = None
    inventories, reports, headers = [], [], []
    for number, value in enumerate(releases, 1):
        exact(value, ('release_id', 'declared_date', 'report', 'report_sha256'))
        label = cohort.identifier(value['release_id']).casefold()
        declared_date = _day(value['declared_date'])
        require(label not in labels and (prior is None or prior <= declared_date),
                'Duplicate release label or backwards declared date')
        labels.add(label)
        prior = declared_date
        report, pin = value['report'], value['report_sha256']
        inventories.append(control._source(spec, spec_pin, report, pin))
        reports.append(report)
        headers.append(_header(number, value))
    # Repeated report pins must represent the same original full report.
    pinned = {}
    for value in releases:
        pin, report = value['report_sha256'], value['report']
        require(pin not in pinned or pinned[pin] == report,
                'Same retained cohort digest has inconsistent release contents')
        pinned[pin] = report
    transitions = []
    for number, (old, new) in enumerate(zip(releases, releases[1:]), 1):
        comparison = revision.compare(
            spec, spec_pin, old['report'], old['report_sha256'],
            new['report'], new['report_sha256'], policy=policy)
        transitions.append({
            'from_release_number': number, 'to_release_number': number + 1,
            'revision_sha256': comparison[revision.PIN],
            'previous_retained_reports_preserved': comparison['previous_retained_reports_preserved'],
            'summary': comparison['summary'], 'groups': comparison['groups'],
        })
    rows = [_case(original, inventories) for original in spec['cases']]
    groups = [_group(group, rows, reports) for group in spec['groups']]
    counts = dict.fromkeys(revision.CHANGES, 0)
    for row in rows:
        for key, count in row['change_counts'].items():
            counts[key] += count
    require(sum(counts.values()) == len(rows) * (len(releases) - 1),
            'Frozen release transition population differs')
    result = {
        'format': FORMAT, 'cohort_specification_sha256': spec_pin, 'policy': policy,
        'frozen_case_count': len(rows), 'release_count': len(releases),
        'transition_count': len(transitions), 'group_count': len(groups),
        'distinct_retained_cohort_report_count': len(pinned),
        'case_transition_counts': counts,
        'all_previous_retained_reports_preserved': all(
            row['previous_retained_reports_preserved'] for row in transitions),
        'cases_ever_retained_count': sum(row['retained_release_count'] > 0 for row in rows),
        'cases_never_retained_count': sum(row['retained_release_count'] == 0 for row in rows),
        'cases_reappearing_after_gap_count': sum(row['reappearance_after_gap_count'] > 0 for row in rows),
        'cases_replaced_after_gap_count': sum(row['replacement_after_gap_count'] > 0 for row in rows),
        'releases': headers, 'transitions': transitions, 'groups': groups, 'case_histories': rows,
        **dict.fromkeys(cohort.FALSE_FIELDS, False),
        'case_independence_verified': False, 'chronological_order_verified': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Declared release ordering and exact retained report custody only. '
                           'A missing report is not a failed intervention or a measured zero. '
                           'Repeated releases do not add independent cases or prove causal impact.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Cohort release history exceeds byte budget')
    return result
