"""Explicit conservative disclosure policy for the private delivery brief.

The original full delivery and suite reviews are recomputed. Gate states
remain visible; numeric detail is disclosed only if deliberately enabled
and every declared relevant panel meets the minimum. This convention is
not anonymization, a sharing permission, or differential privacy.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_brief as brief
from . import task_context_pilot_gate as gate
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-delivery-brief-disclosure-spec.v1'
FORMAT = 'openworkgraph.task-context-delivery-brief-disclosure.v1'
BUNDLE = 'openworkgraph.task-context-delivery-brief-disclosure-bundle.v1'
FILES = ('disclosure.json', 'disclosure.html', 'disclosure-receipt.json')
MODES = ('decisions_only', 'numeric_if_all_panels_meet_minimum')
PINS = ('suite_sha256', 'suite_review_sha256', 'delivery_handoff_review_sha256',
        'decision_brief_sha256')
POLICY_FIELDS = ('format', *PINS, 'mode', 'minimum_cases_for_numeric_detail')
DECISIONS = ('criteria_not_met', 'additional_evidence_required',
             'declared_criteria_met_review_required')
DELIVERY_STATES = ('blocked', 'additional_evidence_required',
                   'independent_implementation_review_required')
CUSTODY_KEYS = ('planned', 'covered_terminal', 'uncovered_terminal', 'missing', 'interrupted')
require = ab.require


def specification(suite_pin, suite_review_pin, delivery_pin, brief_pin, minimum_cases,
                  mode='decisions_only'):
    require(all(ab.pin(v) for v in (suite_pin, suite_review_pin, delivery_pin, brief_pin))
            and mode in MODES and gate.integer(minimum_cases, 1, 200),
            'Explicit disclosure mode, minimum cases and exact original digests required')
    return {'format': SPEC, **dict(zip(PINS, (suite_pin, suite_review_pin, delivery_pin, brief_pin))),
            'mode': mode, 'minimum_cases_for_numeric_detail': minimum_cases}


def _verify_policy(policy, policy_pin):
    gate.exact(policy, POLICY_FIELDS, 'delivery disclosure policy')
    expected = specification(*(policy[k] for k in PINS), policy['minimum_cases_for_numeric_detail'],
                             policy['mode'])
    require(ab.pin(policy_pin) and ab.digest(policy) == policy_pin
            and ws.same_json(expected, policy), 'Original disclosure policy or digest changed')


def _count(value):
    require(type(value) is int and value >= 0, 'Invalid original nonnegative count')
    return value


def _present(counts):
    """Preserve the existence of review requirements, not their magnitude."""
    require(isinstance(counts, dict), 'Original count object required')
    return [k for k, v in counts.items() if _count(v) > 0]


def _receipt_categories(counts):
    gate.exact(counts, CUSTODY_KEYS, 'original receipt counts')
    require(_count(counts['planned']) == sum(_count(counts[k]) for k in CUSTODY_KEYS[1:]),
            'Original receipt population does not reconcile')
    return [k for k in CUSTODY_KEYS[1:] if counts[k] > 0]


def _gates(value):
    require(isinstance(value, dict) and all(v in brief.STATES for v in value.values()),
            'Unknown original gate state')
    return dict(value)


def _small_panels(original, minimum):
    """One small relevant panel suppresses all numerical result tables.

    This avoids disclosing a total and its overlapping complement in the
    same release. It does not prevent inference from external knowledge,
    gate states, ordinal labels, or other releases.
    """
    categories = set()
    if _count(original['unique_holdout_cases']) < minimum:
        categories.add('holdout')
    for member in original['members']:
        joint = member['joint_evidence']
        if joint is not None and _count(joint['source_case_count']) < minimum:
            categories.add('joint_source')
        strata = member['output_strata']
        if strata is not None:
            for group in strata['groups']:
                require(group['kind'] in ('family', 'department', 'intersection', 'critical'),
                        'Unexpected original subgroup')
                if _count(group['case_count']) < minimum:
                    categories.add('output_strata')
    return sorted(categories)


def _group(group, disclose):
    require(group['decision'] in DECISIONS, 'Unknown original subgroup decision')
    result = {
        'kind': group['kind'], 'ordinal_identity': dict(group['ordinal_identity']),
        'explicitly_required_intersection': group['explicitly_required_intersection'],
        'gates': _gates(group['gates']), 'decision': group['decision'],
        'numeric_detail': None,
    }
    if disclose:
        result['numeric_detail'] = {k: group[k] for k in (
            'case_count', 'minimum_cases', 'arms', 'paired_candidate_minus_control',
            'unrecorded_attempts_by_arm')}
    return result


def _member(member, disclose):
    require(member['original_suite_decision'] in DECISIONS
            and member['original_output_only_decision'] in DECISIONS
            and member['delivery_disposition'] in DELIVERY_STATES
            and member['declared_effort_gate'] in (*brief.STATES, None),
            'Unknown original member disposition')
    source = member['joint_evidence']
    joint = None if source is None else {
        'joint_evidence_gates': _gates(source['joint_evidence_gates']),
        'document_coverage_gates': _gates(source['document_coverage_gates']),
        'source_case_count': source['source_case_count'] if disclose else None,
    }
    strata = member['output_strata']
    groups = None
    if strata is not None:
        require(strata['group_gates_decision'] in DECISIONS,
                'Unknown original subgroup decision')
        groups = {
            'scope': strata['scope'], 'group_gates_decision': strata['group_gates_decision'],
            'groups': [_group(g, disclose) for g in strata['groups']],
            'subgroup_cost_allocation_performed': False,
        }
    numeric = None
    if disclose:
        numeric = {k: member[k] for k in ('arms', 'primary_arm_paired_contrasts',
                                         'operational_obligation_counts',
                                         'required_receipt_counts', 'all_receipt_counts',
                                         'review_action_counts')}
    return {
        'provider_ordinal': member['provider_ordinal'],
        'original_suite_decision': member['original_suite_decision'],
        'original_output_only_decision': member['original_output_only_decision'],
        'delivery_disposition': member['delivery_disposition'],
        'declared_effort_gate': member['declared_effort_gate'],
        'joint_evidence': joint, 'output_strata': groups,
        'required_receipt_categories_present': _receipt_categories(member['required_receipt_counts']),
        'all_receipt_categories_present': _receipt_categories(member['all_receipt_counts']),
        'operational_obligation_states_present': _present(member['operational_obligation_counts']),
        'review_action_types_present': _present(member['review_action_counts']),
        'numeric_detail': numeric,
    }


def _project(original, policy, policy_pin):
    """Internal allowlisted projection of a freshly recomputed original brief."""
    _verify_policy(policy, policy_pin)
    require(original['format'] == brief.FORMAT
            and original['execution_authorized'] is False
            and original['decision_brief_sha256'] == ab.digest({
                k: v for k, v in original.items() if k != 'decision_brief_sha256'})
            and all(original[k] == policy[k] for k in PINS),
            'Original delivery brief differs from independently retained disclosure basis')
    require(all(original[k] in DECISIONS for k in (
        'original_suite_decision', 'original_relevance_decision',
        'original_receipt_acceptance_decision'))
        and original['delivery_disposition'] in DELIVERY_STATES
        and original['original_evidence_handoff_disposition'] in DELIVERY_STATES,
        'Unknown original aggregate disposition')
    minimum = policy['minimum_cases_for_numeric_detail']
    small = _small_panels(original, minimum)
    disclose = policy['mode'] == 'numeric_if_all_panels_meet_minimum' and not small
    members = [_member(m, disclose) for m in original['members']]
    require([m['provider_ordinal'] for m in members] == list(range(1, len(members) + 1))
            and len(members) == original['provider_count'],
            'Original member population changed')
    body = {
        'format': FORMAT, **{k: original[k] for k in PINS},
        'disclosure_policy_sha256': policy_pin,
        'mode': policy['mode'], 'minimum_cases_for_numeric_detail': minimum,
        'numeric_detail_suppressed': not disclose,
        'suppression_reasons': (['decisions_only_requested'] if policy['mode'] == 'decisions_only'
                                else ['one_or_more_panels_below_minimum'] if small else []),
        'primary_arm': original['primary_arm'], 'currency': original['currency'],
        'evidence_scope': original['evidence_scope'],
        'required_receipt_scope': original['required_receipt_scope'],
        'original_suite_decision': original['original_suite_decision'],
        'original_relevance_decision': original['original_relevance_decision'],
        'original_receipt_acceptance_decision': original['original_receipt_acceptance_decision'],
        'original_evidence_handoff_disposition': original['original_evidence_handoff_disposition'],
        'delivery_disposition': original['delivery_disposition'],
        'required_receipt_categories_present': _receipt_categories(original['required_receipt_counts']),
        'all_receipt_categories_present': _receipt_categories(original['all_planned_receipt_counts']),
        'review_action_types_present': _present(original['review_action_counts']),
        'numeric_detail': {k: original[k] for k in (
            'unique_holdout_cases', 'provider_count', 'required_receipt_counts',
            'all_planned_receipt_counts', 'review_action_counts')} if disclose else None,
        'members': members,
        'original_decisions_preserved': True, 'external_distribution_performed': False,
        'anonymization_verified': False, 'differential_privacy_verified': False,
        'provider_ranked': False, 'business_outcomes_verified': False,
        'cash_savings_inferred': False, 'execution_authorized': False,
        'interpretation': 'Private minimized projection. Numeric suppression is a disclosure convention, '
                          'not anonymity. Gate states, group presence, ordinal labels, digests and '
                          'other reports may still reveal sensitive information. No external sharing, '
                          'causal ROI, business outcome or deployment authorization.',
    }
    return brief._digest(body, 'delivery_disclosure_sha256')


def review(*args, policy, policy_pin, source_data=None, options=None, reconcile=None, confirmed=False):
    require(confirmed is True, 'Explicit private disclosure review required')
    _verify_policy(policy, policy_pin)
    original = brief.review(*args, source_data=source_data, options=options,
                            reconcile=reconcile, confirmed=True)
    return _project(original, policy, policy_pin)


def _show_categories(values):
    return ', '.join(brief._label(v) for v in values) if values else 'None'


def render_html(report):
    """Use only the minimized projection; never pass the full brief to HTML."""
    from html import escape
    require(report['format'] == FORMAT and report['execution_authorized'] is False
            and report['delivery_disclosure_sha256'] == ab.digest({
                k: v for k, v in report.items() if k != 'delivery_disclosure_sha256'}),
            'Expected exact minimized disclosure')
    table = brief._table
    label = brief._label
    headers = ('Original review', 'Disposition')
    summary = table(headers, [
        ('Suite', label(report['original_suite_decision'])),
        ('Relevance', label(report['original_relevance_decision'])),
        ('Receipt acceptance', label(report['original_receipt_acceptance_decision'])),
        ('Operational handoff', label(report['original_evidence_handoff_disposition'])),
        ('Delivery', label(report['delivery_disposition'])),
    ])
    categories = table(('Review population', 'Present categories'), [
        ('Required receipt custody', _show_categories(report['required_receipt_categories_present'])),
        ('All receipt custody', _show_categories(report['all_receipt_categories_present'])),
        ('Review requirements', _show_categories(report['review_action_types_present'])),
    ])
    sections = []
    for m in report['members']:
        rows = [('Original suite', label(m['original_suite_decision'])),
                ('Output only', label(m['original_output_only_decision'])),
                ('Delivery', label(m['delivery_disposition'])),
                ('Declared effort', label(m['declared_effort_gate'] or 'not required')),
                ('Operational states present', _show_categories(m['operational_obligation_states_present'])),
                ('Review requirements present', _show_categories(m['review_action_types_present']))]
        section = '<section><h2>Provider ' + str(m['provider_ordinal']) + '</h2>' + table(headers, rows)
        if m['joint_evidence'] is not None:
            joint = m['joint_evidence']
            section += '<h3>Original joint source gates</h3>' + table(('Gate', 'Disposition'), [
                (label(k), label(v)) for k, v in joint['joint_evidence_gates'].items()])
            section += '<h3>Original document coverage gates</h3>' + table(('Gate', 'Disposition'), [
                (label(k), label(v)) for k, v in joint['document_coverage_gates'].items()])
        if m['output_strata'] is not None:
            rows = []
            for group in m['output_strata']['groups']:
                details = ', '.join(label(k) + ': ' + label(v) for k, v in group['gates'].items())
                n = group['numeric_detail']
                rows.append((brief._group_label(group), label(group['decision']), details,
                             'Suppressed' if n is None else n['case_count']))
            section += '<h3>Original output strata</h3>' + table(
                ('Group', 'Decision', 'Gate states', 'Case count'), rows)
        if m['numeric_detail'] is not None:
            rows = []
            for arm, a in m['numeric_detail']['arms'].items():
                e = a['implementation_effort']
                rows.append((arm, brief._show_counts(a['stable_success']),
                             brief._show_counts(a['any_consequential_wrong_action']),
                             brief._fraction(a['declared_cost_per_qualified_success_minor']),
                             'Unknown' if e['complete_declared_person_minutes'] is None
                             else e['complete_declared_person_minutes']))
            section += '<h3>Declared finite-cohort numeric detail</h3>' + table(
                ('Arm', 'Stable success T/F/?', 'Wrong action T/F/?',
                 'Cost per success (minor units)', 'Implementation person-minutes'), rows)
        sections.append(section + '</section>')
    message = ('All numeric result tables suppressed under the explicit disclosure policy.'
               if report['numeric_detail_suppressed'] else
               'Numeric detail explicitly permitted; every declared relevant panel met the minimum.')
    raw = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width, initial-scale=1">'
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
           '<title>Private delivery disclosure</title><style>'
           'body{font:16px/1.5 system-ui,sans-serif;max-width:76rem;margin:2rem auto;padding:0 1rem}'
           'table{border-collapse:collapse;width:100%;margin-bottom:1.2rem}'
           'td,th{text-align:left;padding:.45rem;border-bottom:1px solid #c5cdd3;vertical-align:top}'
           'th{background:#edf1f4}section{margin:2rem 0}'
           '@media print{tr{break-inside:avoid}h2{break-after:avoid}}'
           '</style></head><body><main><h1>Private delivery disclosure</h1><p>'
           + escape(message) + '</p><p>Currency: ' + escape(report['currency'])
           + '. Primary arm: ' + escape(report['primary_arm']) + '.</p>' + summary + categories
           + ''.join(sections) + '<p>' + escape(report['interpretation'])
           + '</p></main></body></html>\n').encode()
    require(len(raw) <= ws.MAX_JSON, 'Disclosure HTML exceeds private byte budget')
    return raw


def _values(report):
    raw, html = ws.json_bytes(report), render_html(report)
    receipt = brief._digest({
        'format': BUNDLE, 'delivery_disclosure_sha256': report['delivery_disclosure_sha256'],
        'json_sha256': collector.sha(raw), 'html_sha256': collector.sha(html),
        'execution_authorized': False,
    }, 'delivery_disclosure_bundle_sha256')
    return raw, html, ws.json_bytes(receipt), receipt


def export(*args, policy, policy_pin, destination, source_data=None, options=None,
           reconcile=None, confirmed=False):
    require(confirmed is True, 'Explicit private disclosure export required')
    target = Path(destination)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], brief._protected(args, source_data))
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive disclosure directory')
    values = _values(review(*args, policy=policy, policy_pin=policy_pin, source_data=source_data,
                            options=options, reconcile=reconcile, confirmed=True))
    target.mkdir(mode=0o700)
    for name, raw in zip(FILES, values[:3]):
        collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values[:3])), 'Saved disclosure differs from computed bytes')
    return values[-1]


def verify(*args, policy, policy_pin, destination, bundle_pin, source_data=None,
           options=None, reconcile=None, confirmed=False):
    require(confirmed is True and ab.pin(bundle_pin), 'Explicit independent disclosure bundle digest required')
    target = ws.private_dir(destination)
    output.disjoint_outputs([target], brief._protected(args, source_data))
    ws.exact_names(target, FILES)
    values = _values(review(*args, policy=policy, policy_pin=policy_pin, source_data=source_data,
                            options=options, reconcile=reconcile, confirmed=True))
    require(values[-1]['delivery_disclosure_bundle_sha256'] == bundle_pin
            and all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                    for name, raw in zip(FILES, values[:3])),
            'Saved disclosure differs from exact current recomputation')
    return values[-1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('specification')
    for flag in ('suite', 'suite-review', 'delivery-review', 'brief'):
        p.add_argument('--' + flag + '-sha256', required=True)
    p.add_argument('--mode', choices=MODES, required=True)
    p.add_argument('--minimum-cases', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    for name in ('export', 'verify'):
        p = sub.add_parser(name)
        brief.add_review_arguments(p)
        p.add_argument('--disclosure-policy', type=Path, required=True)
        p.add_argument('--disclosure-policy-sha256', required=True)
        p.add_argument('--bundle', type=Path, required=True)
        if name == 'verify':
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'specification':
            policy = specification(a.suite_sha256, a.suite_review_sha256,
                                   a.delivery_review_sha256, a.brief_sha256, a.minimum_cases, a.mode)
            ws.private_dir(a.output.parent)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use a new disclosure policy')
            collector.save(a.output, ws.json_bytes(policy))
            print(ab.digest(policy))
            return 0
        args, opts, protected = brief.load_review_arguments(a)
        output.disjoint_outputs([a.bundle], [*protected, a.disclosure_policy])
        opts.update(policy=lineage._json(a.disclosure_policy),
                    policy_pin=a.disclosure_policy_sha256, destination=a.bundle)
        result = export(*args, **opts) if a.command == 'export' else verify(
            *args, bundle_pin=a.bundle_sha256, **opts)
        print(result['delivery_disclosure_bundle_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Delivery disclosure refused; inspect exact original reviews and independent policy pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
