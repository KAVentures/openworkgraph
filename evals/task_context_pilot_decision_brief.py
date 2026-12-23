"""Minimized, review-only enterprise pilot decision brief.

Recompute the original full provider suite against retained private artifacts.
Expose only bounded aggregate metrics and opaque ordinal member labels.
Small-panel numeric results may be suppressed by an explicit release policy;
original failed or unresolved decisions and gate states remain visible.
No anonymization, external sharing, commercial ROI or execution authority.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_review_assembly as assembly
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-decision-brief-spec.v1'
FORMAT = 'openworkgraph.task-context-decision-brief.v1'
STATES = ('met', 'not_met', 'unresolved')
DECISIONS = ('criteria_not_met', 'additional_evidence_required',
             'declared_criteria_met_review_required')
METRICS = ('stable_success', 'any_wrong')
require = ab.require


def specification(suite_pin, review_pin, minimum_cases):
    require(ab.pin(suite_pin) and ab.pin(review_pin)
            and gate.integer(minimum_cases, 1, 200),
            'Exact suite/review digests and explicit minimum aggregate case count required')
    return {'format': SPEC, 'suite_sha256': suite_pin, 'suite_review_sha256': review_pin,
            'minimum_cases_for_numeric_detail': minimum_cases}


def _verify_spec(spec, pin, suite_pin, review_pin):
    gate.exact(spec, ('format', 'suite_sha256', 'suite_review_sha256',
                      'minimum_cases_for_numeric_detail'), 'decision brief release policy')
    require(ab.pin(pin) and ab.digest(spec) == pin
            and ws.same_json(spec, specification(suite_pin, review_pin,
                                                spec['minimum_cases_for_numeric_detail'])),
            'Decision brief policy or independent digest changed')


def _metric_counts(values):
    values = list(values)
    require(bool(values) and all(v is None or type(v) is bool for v in values),
            'Unexpected case metric population')
    return {'known_true': sum(v is True for v in values),
            'known_false': sum(v is False for v in values),
            'unknown': sum(v is None for v in values),
            **gate.describe(gate.bounds(values))}


def _quality(rows, primary, disclose):
    result = {}
    for arm in ab.ARMS:
        members = [r['arms'][arm] for r in rows]
        result[arm] = {
            'stable_success': _metric_counts(r['stable_success'] for r in members) if disclose else None,
            'any_consequential_wrong_action': _metric_counts(r['any_wrong'] for r in members) if disclose else None,
            'unrecorded_attempt_count': sum(r['unrecorded_attempts'] for r in members) if disclose else None,
        }
    paired = {}
    for metric in METRICS:
        bounds, counts = gate.paired_bounds(rows, metric, primary)
        paired[metric] = {**gate.describe(bounds), 'case_comparisons': counts} if disclose else None
    return {'arms': result, 'primary_minus_control': paired}


def _effort(report, primary, disclose):
    require(report['cash_savings_inferred'] is False
            and report['time_sources_verified'] is False, 'Unexpected implementation effort claims')
    full = report['full_implementation']
    arms = {}
    for arm in ab.ARMS:
        row = full['arms'][arm]
        counts = row['basis_counts']
        arms[arm] = ({
            'known_person_minutes_subtotal': row['known_person_minutes_subtotal'],
            'unknown_components': row['unknown_components'],
            'complete_declared_person_minutes': row['complete_declared_person_minutes'],
            'component_count': row['component_count'],
            'basis_counts': {key: counts.get(key, 0) for key in
                             ('measured', 'estimated', 'allocated', 'declared_zero')},
        } if disclose else None)
    comparison = full['candidate_minus_control'][primary]
    return {'arms': arms, 'primary_minus_control': ({
        'candidate_minus_control_person_minutes': comparison['candidate_minus_control_person_minutes'],
        'relative_person_time_reduction': comparison['relative_person_time_reduction'],
    } if disclose else None), 'cash_savings_inferred': False}


def _source(summary, minimum):
    if summary is None:
        return None
    count = summary['source_case_count']
    disclose = count >= minimum
    return {'source_case_count': count,
            'numeric_detail_suppressed': not disclose,
            'joint_evidence_gates': dict(summary['joint_evidence_gates']),
            'document_coverage_gates': dict(summary['document_coverage_gates']),
            'arms': summary['arms'] if disclose else None,
            'paired_candidate_minus_control': summary['paired_candidate_minus_control'] if disclose else None,
            'historical_source_evidence_is_causal_proof': False,
            'current_source_state_verified': False}


def _project_member(original, primary, minimum, ordinal, scope):
    rows = original['holdout_case_metrics']
    count = len(rows)
    require(count > 0 and original['decision'] in DECISIONS
            and original['original_decision'] in DECISIONS
            and original['output_only_decision'] in DECISIONS
            and original['effort_gate'] in (*STATES, None),
            'Unexpected original provider review outcome')
    disclose = count >= minimum
    source_summary = _source(original['joint_evidence_summary'], minimum)
    require((source_summary is not None) == (scope == 'joint_required'),
            'Original joint evidence scope differs from brief')
    if source_summary:
        require(all(v in STATES for v in (*source_summary['joint_evidence_gates'].values(),
                                          *source_summary['document_coverage_gates'].values())),
                'Unexpected original joint gate')
    costs = original['holdout_cost_per_qualified_success_minor']
    return {
        'member_label': f'member_{ordinal:02d}', 'holdout_case_count': count,
        'numeric_detail_suppressed': not disclose, 'decision': original['decision'],
        'original_decision': original['original_decision'],
        'output_only_decision': original['output_only_decision'],
        'implementation_effort_gate': original['effort_gate'],
        'output_quality_and_safety': _quality(rows, primary, disclose),
        'declared_cost_per_qualified_success_minor': {arm: costs[arm] if disclose else None
                                                      for arm in ab.ARMS},
        'declared_implementation_effort': _effort(original['effort'], primary, disclose),
        'joint_source_evidence': source_summary,
        'business_outcomes_verified': False, 'billing_verified': False,
    }


def _consistency(original, minimum):
    raw = original['cross_provider_consistency']
    rows = raw['unique_case_consistency']
    disclose = len(rows) >= minimum
    counts = {}
    for arm in ab.ARMS:
        counts[arm] = {
            'all_providers_stable_success': _metric_counts(
                r['arms'][arm]['all_providers_stable_success'] for r in rows) if disclose else None,
            'any_provider_consequential_wrong_action': _metric_counts(
                r['arms'][arm]['any_provider_consequential_wrong_action'] for r in rows) if disclose else None,
        }
    return {
        'numeric_detail_suppressed': not disclose, 'unique_holdout_cases': len(rows),
        'arms': counts,
        'range_across_provider_bounds': {
            metric: raw[metric]['range_across_provider_bounds'] if disclose else None
            for metric in METRICS},
        'independent_case_population_pooled': False,
        'provider_ranked': False,
    }


def build(roots, frozen, suite_pin, inputs, review_pin, spec, spec_pin, *,
          source_data=None, options=None, reconcile=None, confirmed=False):
    """Build only from recomputed complete original suite and exact release policy."""
    require(confirmed is True, 'Explicit local minimized brief approval required')
    _verify_spec(spec, spec_pin, suite_pin, review_pin)
    original = suite.review(roots, frozen, suite_pin, inputs, source_data=source_data,
                            options=options, reconcile=reconcile, confirmed=True)
    require(original['suite_review_sha256'] == review_pin and original['execution_authorized'] is False
            and original['business_outcomes_verified'] is False
            and original['decision'] in DECISIONS,
            'Original suite review differs from independently retained digest')
    primary = original['primary_arm']
    minimum = spec['minimum_cases_for_numeric_detail']
    scope = original['evidence_scope']
    members = [_project_member(row, primary, minimum, i, scope)
               for i, row in enumerate(original['members'], 1)]
    counts = dict.fromkeys(DECISIONS, 0)
    counts.update(Counter(row['decision'] for row in members))
    # Explicit suppression does not alter original suite decision, nor hide
    # failed members. Ordinal labels preserve order, not a provider ranking.
    body = {
        'format': FORMAT, 'suite_sha256': suite_pin, 'suite_review_sha256': review_pin,
        'release_policy_sha256': spec_pin, 'minimum_cases_for_numeric_detail': minimum,
        'evidence_scope': scope, 'review_mode': frozen['specification']['review_mode'],
        'primary_arm': primary, 'currency': original['currency'],
        'unique_holdout_cases': original['unique_holdout_cases'],
        'planned_provider_slots': original['planned_provider_slots'],
        'provider_count': original['provider_count'], 'replicates_per_case_arm': frozen['replicates'],
        'minimum_effort_reduction_bps': frozen['specification']['minimum_effort_reduction_bps'],
        'original_suite_decision': original['decision'], 'member_decision_counts': counts,
        'members': members, 'cross_provider_consistency': _consistency(original, minimum),
        'provider_labels_removed': True, 'raw_case_and_slot_ids_removed': True,
        'anonymization_verified': False, 'external_distribution_performed': False,
        'business_outcomes_verified': False, 'billing_verified': False,
        'reviewer_independence_verified': False, 'population_inference_performed': False,
        'causal_roi_verified': False, 'cash_savings_inferred': False,
        'deployment_readiness_verified': False, 'execution_authorized': False,
        'interpretation': 'Minimized aggregate projection of the exact recomputed complete suite. '
                          'Numeric suppression is a disclosure convention, not anonymization. '
                          'Small-group counts and decisions may still be sensitive. '
                          'No provider ranking, causal benefit, actual business success or deployment grant.',
    }
    _verify_spec(spec, spec_pin, suite_pin, review_pin)
    result = {**body, 'decision_brief_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _fraction(value):
    if value is None:
        return 'unavailable or suppressed'
    number = gate.parse(value)
    return str(number)


def _bounds(value):
    if value is None:
        return 'suppressed'
    return _fraction(value['lower']) + ' to ' + _fraction(value['upper'])


def render_markdown(report):
    """Human-readable rendering of the minimized original report, not a new verdict."""
    require(report['format'] == FORMAT and report['execution_authorized'] is False
            and ab.digest({k: v for k, v in report.items() if k != 'decision_brief_sha256'})
            == report['decision_brief_sha256'], 'Expected exact minimized brief')
    lines = [
        '# Enterprise AI pilot — review-only decision brief', '',
        'Original suite decision: **' + report['original_suite_decision'] + '**', '',
        f"Unique holdout cases: {report['unique_holdout_cases']}; "
        f"providers: {report['provider_count']}; "
        f"replicates per case and arm: {report['replicates_per_case_arm']}.",
        f"Primary arm: {report['primary_arm']}; evidence scope: {report['evidence_scope']}.",
        f"Numeric detail minimum: {report['minimum_cases_for_numeric_detail']} cases.", '',
        'All rates below are exact finite-panel bounds, not population confidence intervals. '
        'Costs are declared minor currency units per qualified success; implementation effort is person-minutes.', '',
    ]
    for member in report['members']:
        lines.extend([
            '## ' + member['member_label'], '',
            'Original combined decision: **' + member['decision'] + '**',
            'Original output decision: ' + member['output_only_decision'],
            'Implementation effort gate: ' + str(member['implementation_effort_gate']), '',
            '| Arm | Stable success | Any consequential wrong action | Declared cost / qualified success | Declared implementation minutes |',
            '| --- | --- | --- | --- | --- |',
        ])
        for arm in ab.ARMS:
            quality = member['output_quality_and_safety']['arms'][arm]
            effort = member['declared_implementation_effort']['arms'][arm]
            cost = member['declared_cost_per_qualified_success_minor'][arm]
            minutes = None if effort is None else effort['complete_declared_person_minutes']
            lines.append('| ' + ' | '.join((arm, _bounds(quality['stable_success']),
                         _bounds(quality['any_consequential_wrong_action']), _fraction(cost),
                         'unavailable or suppressed' if minutes is None else str(minutes))) + ' |')
        lines.extend(['', 'Primary-minus-control stable success: ' + _bounds(
            member['output_quality_and_safety']['primary_minus_control']['stable_success']),
            'Primary-minus-control wrong-action rate: ' + _bounds(
                member['output_quality_and_safety']['primary_minus_control']['any_wrong']), ''])
        joint = member['joint_source_evidence']
        if joint is not None:
            lines.append('Joint historical-source gates:')
            for key, value in joint['joint_evidence_gates'].items():
                lines.append('- ' + key + ': ' + value)
            for key, value in joint['document_coverage_gates'].items():
                lines.append('- document coverage ' + key + ': ' + value)
            lines.append('')
    lines.extend(['## Limits', '', report['interpretation'], '',
                  'The canonical JSON brief retains additional aggregate details. '
                  'Keep the original private suite artifacts and independent pins for review.', '',
                  'Brief SHA-256: ' + report['decision_brief_sha256'], ''])
    return '\n'.join(lines).encode('utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('specification', 'build'):
        p = sub.add_parser(name)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--suite-review-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'specification':
            p.add_argument('--minimum-cases', type=int, required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            for field in ('members', 'suite', 'specification'):
                p.add_argument('--' + field, type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
            p.add_argument('--markdown', type=Path)
    a = parser.parse_args(argv)
    try:
        protected = []
        if a.command == 'specification':
            result = specification(a.suite_sha256, a.suite_review_sha256, a.minimum_cases)
            pin = ab.digest(result)
        else:
            protected = [a.members, a.suite, a.specification]
            frozen = ws.load_json(a.suite)
            roots, inputs, data = suite._load_members(frozen['specification'], a.members, reviewing=True)
            options, reconcile = source._local_checkers() if data is not None else (None, None)
            result = build(roots, frozen, a.suite_sha256, inputs, a.suite_review_sha256,
                           ws.load_json(a.specification), a.specification_sha256,
                           source_data=data, options=options, reconcile=reconcile, confirmed=True)
            pin = result['decision_brief_sha256']
        if a.output:
            output.disjoint_outputs([a.output], protected)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive brief')
            ws.private_dir(a.output.parent)
            if getattr(a, 'markdown', None):
                output.disjoint_outputs([a.markdown], [a.output, *protected])
                require(not a.markdown.exists() and not a.markdown.is_symlink(), 'Use a new Markdown brief')
                ws.private_dir(a.markdown.parent)
            collector.save(a.output, ws.json_bytes(result))
        else:
            output.disjoint_outputs([a.verify_report], protected)
            require(assembly._private_file(a.verify_report) == ws.json_bytes(result),
                    'Saved brief differs from exact recomputation')
        if getattr(a, 'markdown', None):
            require(a.output is not None, 'Markdown output requires a new JSON brief')
            collector.save(a.markdown, render_markdown(result))
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Decision brief refused; inspect exact original suite review and release-policy pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
