"""Private decision brief over recomputed delivery and matched suite reviews.

Keep the declared finite-cohort evidence, costs, effort, and outstanding
review actions together. This does not rank providers, pool independent
samples, claim cash savings, authorize deployment or invoke an agent.
"""
import argparse
from collections import Counter
from html import escape
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_history as history
from . import task_context_pilot_delivery_handoff as delivery
from . import task_context_pilot_evidence_acceptance as acceptance
from . import task_context_pilot_evidence_handoff as handoff
from . import task_context_pilot_gate as gate
from . import task_context_pilot_history_acceptance as custody
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_strata as strata
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.task-context-delivery-brief.v1'
BUNDLE = 'openworkgraph.task-context-delivery-brief-bundle.v1'
FILES = ('decision-brief.json', 'decision-brief.html', 'brief-receipt.json')
METRICS = ('stable_success', 'any_wrong')
STATES = ('met', 'not_met', 'unresolved')
require = ab.require


def _digest(body, field):
    result = {**body, field: ab.digest(body)}
    ws.json_bytes(result)
    return result


def _counts(values):
    counts = {'true': 0, 'false': 0, 'unknown': 0}
    for value in values:
        gate.interval(value)
        counts['unknown' if value is None else 'true' if value else 'false'] += 1
    require(sum(counts.values()) > 0, 'Empty original holdout population')
    return {**counts, 'finite_cohort_bounds': gate.describe(gate.bounds(values))}


def _money(value):
    parsed = gate.parse(value)
    require(parsed is None or parsed >= 0, 'Invalid original declared cost')
    return gate.rational(parsed)


def _effort(original):
    complete = original['complete_declared_person_minutes']
    known = original['known_person_minutes_subtotal']
    missing = original['unknown_components']
    count = original['component_count']
    bases = original['basis_counts']
    require(all(type(v) is int and v >= 0 for v in (known, missing, count))
            and isinstance(bases, dict)
            and all(type(v) is int and v >= 0 for v in bases.values())
            and sum(bases.values()) + missing == count
            and ((complete is None and missing > 0) or
                 (type(complete) is int and complete == known and missing == 0)),
            'Original declared effort does not reconcile')
    return {'known_person_minutes_subtotal': known,
            'complete_declared_person_minutes': complete,
            'unknown_components': missing, 'component_count': count,
            'basis_counts': dict(bases)}


def _arms(member, frozen):
    rows = member['holdout_case_metrics']
    require([row['case_id'] for row in rows] == frozen['holdout_case_ids'],
            'Original holdout case population changed')
    full = member['effort']['full_implementation']['arms']
    result = {}
    for arm in ab.ARMS:
        values = [row['arms'][arm] for row in rows]
        result[arm] = {
            'stable_success': _counts([r['stable_success'] for r in values]),
            'any_consequential_wrong_action': _counts([r['any_wrong'] for r in values]),
            'unrecorded_holdout_attempts': sum(r['unrecorded_attempts'] for r in values),
            'declared_cost_per_qualified_success_minor': _money(
                member['holdout_cost_per_qualified_success_minor'][arm]),
            'implementation_effort': _effort(full[arm]),
        }
    return result


def _gates(value):
    require(isinstance(value, dict) and all(v in STATES for v in value.values()),
            'Unknown original joint gate disposition')
    return dict(value)


def _joint(member, scope):
    value = member['joint_evidence_summary']
    if scope == 'output_only':
        require(value is None, 'Unexpected joint evidence in output-only review')
        return None
    require(isinstance(value, dict), 'Missing mandatory original joint evidence')
    return {'source_case_count': value['source_case_count'],
            'joint_evidence_gates': _gates(value['joint_evidence_gates']),
            'document_coverage_gates': _gates(value['document_coverage_gates'])}


def _strata_groups(frozen, member, artifact):
    """Reuse the original output-only subgroup evaluator; never allocate costs."""
    if artifact is None:
        return None
    plan, materials, criteria = artifact['plan'], artifact['materials'], artifact['criteria']
    original = artifact['strata']
    strata.verify_frozen(plan, plan['plan_sha256'], materials, criteria,
                         criteria['criteria_sha256'], original, original['strata_sha256'])
    require(criteria['thresholds']['primary_arm'] == frozen['primary_arm']
            and criteria['holdout_case_ids'] == frozen['holdout_case_ids'],
            'Original strata criteria population changed')
    spec = original['specification']
    rows = {r['case_id']: r for r in member['holdout_case_metrics']}
    require(len(rows) == len(member['holdout_case_metrics'])
            and set(rows) == set(frozen['holdout_case_ids']), 'Original strata rows differ')
    families = {label: i for i, label in enumerate(spec['families'], 1)}
    departments = {label: i for i, label in enumerate(spec['departments'], 1)}
    required = {(r['family'], r['department']) for r in spec['required_intersections']}
    groups = []
    for kind, identity, ids in strata.group_inventory(spec):
        result = strata.assess_group(kind, identity, [rows[cid] for cid in ids],
                                     spec['minimum_cases'][kind], criteria['thresholds'])
        labels = {}
        if 'family' in identity:
            labels['family_ordinal'] = families[identity['family']]
        if 'department' in identity:
            labels['department_ordinal'] = departments[identity['department']]
        if kind == 'critical':
            labels['critical'] = True
        groups.append({
            'kind': kind, 'ordinal_identity': labels,
            'explicitly_required_intersection': (identity['family'], identity['department']) in required
                if kind == 'intersection' else None,
            'case_count': result['case_count'], 'minimum_cases': result['minimum_cases'],
            'arms': result['arms'],
            'paired_candidate_minus_control': result['paired_candidate_minus_control'],
            'unrecorded_attempts_by_arm': result['unrecorded_attempts_by_arm'],
            'gates': result['gates'], 'decision': result['decision'],
        })
    require(bool(groups) and sum(g['case_count'] for g in groups if g['kind'] == 'family') == len(rows)
            and sum(g['case_count'] for g in groups if g['kind'] == 'department') == len(rows),
            'Original strata group coverage differs')
    result = strata.disposition([v for g in groups for v in g['gates'].values()])
    require(result != 'criteria_not_met' or member['output_only_decision'] == 'criteria_not_met',
            'Original output decision does not preserve a known subgroup failure')
    require(result != 'additional_evidence_required'
            or member['output_only_decision'] != 'declared_criteria_met_review_required',
            'Original output decision does not preserve unresolved subgroup evidence')
    return {
        'scope': 'original_output_only_strata', 'groups': groups,
        'group_gates_decision': result, 'subgroup_cost_allocation_performed': False,
        'sampling_representative_verified': False,
    }


def _strata_artifacts(roots, frozen):
    artifacts = {}
    for member in frozen['members']:
        mid = member['member_id']
        manifest, value, _ = ws.open_workspace(roots[mid], member['workspace_sha256'])
        require(manifest['strata_sha256'] == member['strata_sha256'],
                'Original workspace strata digest differs')
        if member['strata_sha256'] is None:
            require('strata' not in value, 'Unexpected strata artifact')
            artifacts[mid] = None
        else:
            require(value['strata']['strata_sha256'] == member['strata_sha256'],
                    'Original strata artifact digest differs')
            artifacts[mid] = value
    return artifacts


def _actions(original):
    names = (*handoff.ACTIONS, *delivery.CUSTODY_ACTIONS.values(), delivery.HISTORY_ACTION)
    counts = dict.fromkeys(names, 0)
    for row in original['shared_review_actions']:
        require(row['action'] in counts, 'Unknown original shared review action')
        counts[row['action']] += 1
    members = []
    for member in original['members']:
        local = dict.fromkeys(names, 0)
        for row in member['operational_review_actions'] + member['receipt_review_actions']:
            require(row['action'] in local, 'Unknown original member review action')
            local[row['action']] += 1
            counts[row['action']] += 1
        members.append(local)
    require(counts == original['action_counts'], 'Original review action population changed')
    return counts, members


def _project(frozen, original, reviewed, as_of, strata_artifacts=None):
    require(original['suite_sha256'] == reviewed['suite_sha256'] == frozen['suite_sha256']
            and reviewed['suite_review_sha256'] == original['suite_review_sha256']
            and reviewed['decision'] == original['original_suite_decision']
            and reviewed['evidence_scope'] == original['evidence_scope']
            and reviewed['execution_authorized'] is False
            and original['execution_authorized'] is False,
            'Original review identity or disposition differs')
    ids = [m['member_id'] for m in frozen['members']]
    require([m['member_id'] for m in reviewed['members']] == ids
            and [m['member_id'] for m in original['members']] == ids,
            'Original delivery member population changed')
    counts, member_counts = _actions(original)
    if strata_artifacts is not None:
        require(set(strata_artifacts) == set(ids), 'Incomplete original strata artifact population')
    primary = reviewed['primary_arm']
    require(primary in ('observed', 'augmented'), 'Invalid original primary arm')
    members = []
    for i, (m, d, actions) in enumerate(zip(reviewed['members'], original['members'], member_counts), 1):
        require(m['decision'] == d['original_member_decision']
                and m['effort_gate'] in (*STATES, None),
                'Original provider decision differs from delivery handoff')
        contrasts = {}
        for metric in METRICS:
            bounds, comparison = gate.paired_bounds(m['holdout_case_metrics'], metric, primary)
            contrasts[metric] = {'finite_cohort_candidate_minus_control': gate.describe(bounds),
                                 'case_comparisons': comparison}
        arms = _arms(m, frozen)
        members.append({
            'provider_ordinal': i, 'original_suite_decision': m['decision'],
            'original_output_only_decision': m['output_only_decision'],
            'delivery_disposition': d['delivery_handoff_disposition'],
            'declared_effort_gate': m['effort_gate'], 'arms': arms,
            'primary_arm_paired_contrasts': contrasts,
            'joint_evidence': _joint(m, reviewed['evidence_scope']),
            'output_strata': None if strata_artifacts is None else _strata_groups(
                frozen, m, strata_artifacts[m['member_id']]),
            'operational_obligation_counts': d['obligation_counts'],
            'required_receipt_counts': d['required_receipt_counts'],
            'all_receipt_counts': d['receipt_counts'],
            'review_action_counts': actions,
        })
    return _digest({
        'format': FORMAT, 'suite_sha256': reviewed['suite_sha256'],
        'suite_review_sha256': reviewed['suite_review_sha256'],
        'delivery_handoff_review_sha256': original['delivery_handoff_review_sha256'],
        'declared_review_as_of_date': as_of,
        'primary_arm': primary, 'currency': reviewed['currency'],
        'evidence_scope': reviewed['evidence_scope'],
        'required_receipt_scope': original['required_receipt_scope'],
        'provider_count': len(members), 'unique_holdout_cases': reviewed['unique_holdout_cases'],
        'original_suite_decision': reviewed['decision'],
        'original_relevance_decision': original['original_relevance_decision'],
        'original_receipt_acceptance_decision': original['original_receipt_acceptance_decision'],
        'original_evidence_handoff_disposition': original['original_evidence_handoff_disposition'],
        'delivery_disposition': original['delivery_handoff_disposition'],
        'required_receipt_counts': original['required_receipt_counts'],
        'all_planned_receipt_counts': original['all_planned_receipt_counts'],
        'review_action_counts': counts, 'members': members,
        'provider_ranked': False, 'independent_case_population_pooled': False,
        'population_inference_performed': False, 'cash_savings_inferred': False,
        'provider_transmission_verified': False, 'business_outcomes_verified': False,
        'deployment_readiness_verified': False, 'execution_authorized': False,
        'interpretation': 'Original declared finite-cohort evidence only. Unknown outcomes remain unknown. '
                          'Costs are declared minor units per qualified success; effort includes both '
                          'folds and is declared person-time, not verified savings. No implementation approval.',
    }, 'decision_brief_sha256')


def review(roots, frozen, preparation, policies, plan, plan_pin, review_inputs, suite_inputs,
           entries, evidence_dir, delivery_pin, *, source_data=None, options=None,
           reconcile=None, confirmed=False):
    require(confirmed is True and ab.pin(delivery_pin),
            'Explicit private decision review and original independent delivery digest required')
    before = custody._statuses(roots, frozen)
    opts = {'source_data': source_data, 'options': options, 'reconcile': reconcile, 'confirmed': True}
    original = delivery.review(roots, frozen, preparation, policies, plan, plan_pin, review_inputs,
                               suite_inputs, entries, evidence_dir, **opts)
    require(original['delivery_handoff_review_sha256'] == delivery_pin,
            'Original delivery handoff differs from independently retained digest')
    reviewed = suite.review(roots, frozen, plan['suite_sha256'], suite_inputs, **opts)
    require(reviewed['suite_review_sha256'] == review_inputs['result_pins']['suite_review_sha256']
            and all(m['retained_inventory_sha256'] == before[m['member_id']]['external_inventory_sha256']
                    for m in reviewed['members'])
            and custody._statuses(roots, frozen) == before,
            'Original suite review or retained attempt inventory changed')
    artifacts = _strata_artifacts(roots, frozen)
    result = _project(frozen, original, reviewed, review_inputs['handoff_inputs']['as_of'], artifacts)
    require(custody._statuses(roots, frozen) == before, 'Original attempt inventory changed during brief projection')
    return result


def _label(value):
    return str(value).replace('_', ' ')


def _fraction(value):
    v = gate.parse(value)
    return 'Unknown' if v is None else str(v.numerator) if v.denominator == 1 else str(v)


def _bound(value):
    return _fraction(value['lower']) + ' to ' + _fraction(value['upper'])


def _table(headers, rows):
    def cells(tag, items):
        return ''.join(f'<{tag}>{escape(str(v))}</{tag}>' for v in items)
    return ('<table><thead><tr>' + cells('th', headers) + '</tr></thead><tbody>'
            + ''.join('<tr>' + cells('td', r) + '</tr>' for r in rows) + '</tbody></table>')


def _show_counts(value):
    return f"{value['true']} / {value['false']} / {value['unknown']}"


def _group_label(group):
    identity = group['ordinal_identity']
    if group['kind'] == 'critical':
        return 'Critical cases'
    if group['kind'] == 'family':
        return 'Family ' + str(identity['family_ordinal'])
    if group['kind'] == 'department':
        return 'Department ' + str(identity['department_ordinal'])
    return ('Family ' + str(identity['family_ordinal']) + ' / Department '
            + str(identity['department_ordinal']))


def _strata_html(member, primary):
    value = member['output_strata']
    if value is None:
        return '<p>No original output strata were declared.</p>'
    rows = []
    for group in value['groups']:
        arms = group['arms']
        bounds = ('No sampled cases', 'No sampled cases') if arms is None else (
            _bound(arms[primary]['stable_success']), _bound(arms[primary]['any_wrong']))
        unresolved = ', '.join(_label(k) + ': ' + _label(v)
                               for k, v in group['gates'].items() if v != 'met')
        rows.append((_group_label(group), group['case_count'], group['minimum_cases'],
                     *bounds, _label(group['decision']), unresolved or 'None'))
    return ('<h3>Original output strata</h3><p>Groups may overlap. No subgroup costs or '
            'representative population estimates. Critical cases retain the original zero wrong-action gate.</p>'
            '<div class="scroll">' + _table(('Group', 'Cases', 'Minimum', 'Primary stable success bounds',
                                             'Primary wrong action bounds', 'Group decision', 'Unresolved or failed gates'),
                                            rows) + '</div>')


def render_html(report):
    """No scripts, remote assets, raw evidence, exact provider or case identities."""
    headline = _table(('Review', 'Original disposition'), [
        ('Suite', _label(report['original_suite_decision'])),
        ('Relevance', _label(report['original_relevance_decision'])),
        ('Receipt acceptance', _label(report['original_receipt_acceptance_decision'])),
        ('Delivery', _label(report['delivery_disposition']))])
    receipt = _table(('Custody', 'Required slots', 'All planned slots'),
                     [(_label(k), v, report['all_planned_receipt_counts'][k])
                      for k, v in report['required_receipt_counts'].items()])
    actions = _table(('Review requirement', 'Count'),
                     [(_label(k), v) for k, v in report['review_action_counts'].items() if v])
    sections = []
    for m in report['members']:
        rows = []
        for arm, a in m['arms'].items():
            e = a['implementation_effort']
            total = e['complete_declared_person_minutes']
            rows.append((arm, _show_counts(a['stable_success']),
                         _show_counts(a['any_consequential_wrong_action']),
                         a['unrecorded_holdout_attempts'],
                         _fraction(a['declared_cost_per_qualified_success_minor']),
                         'Unknown' if total is None else total, e['unknown_components']))
        contrasts = _table(('Paired metric', 'Candidate minus control: finite-cohort bounds'),
                           [(_label(k), _bound(v['finite_cohort_candidate_minus_control']))
                            for k, v in m['primary_arm_paired_contrasts'].items()])
        joint = m['joint_evidence']
        source_table = '<p>Joint source evidence not required in this original output-only evaluation.</p>'
        if joint is not None:
            source_table = '<p>Original source-case count: ' + escape(str(joint['source_case_count'])) + '</p>'
            source_table += _table(('Original joint gate', 'Disposition'),
                                   [(_label(k), _label(v)) for k, v in joint['joint_evidence_gates'].items()])
            source_table += _table(('Original document gate', 'Disposition'),
                                   [(_label(k), _label(v)) for k, v in joint['document_coverage_gates'].items()])
        sections.append('<section><h2>Provider ' + str(m['provider_ordinal']) + '</h2><p>'
                        + escape(_label(m['delivery_disposition'])) + '</p><p>Declared effort gate: '
                        + escape(_label(m['declared_effort_gate'] or 'not required')) + '</p>'
                        + '<div class="scroll">' + _table(
                            ('Arm', 'Stable success T/F/?', 'Wrong action T/F/?',
                             'Unrecorded attempts', 'Cost per success (minor units)',
                             'Implementation person-minutes', 'Unknown effort components'), rows)
                        + '</div>' + contrasts + source_table + _strata_html(m, report['primary_arm']) + '</section>')
    raw = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width, initial-scale=1">'
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
           '<title>Enterprise pilot decision brief</title><style>'
           'body{font:16px/1.5 system-ui,sans-serif;max-width:76rem;margin:2rem auto;padding:0 1rem;color:#17212a}'
           'h1,h2{line-height:1.2}table{border-collapse:collapse;width:100%;margin-bottom:1.2rem}'
           'td,th{text-align:left;padding:.45rem;border-bottom:1px solid #c5cdd3;vertical-align:top}'
           'th{background:#edf1f4}.scroll{overflow-x:auto}section{margin:2rem 0}'
           '@media print{tr{break-inside:avoid}h2{break-after:avoid}}'
           '</style></head><body><main><h1>Enterprise pilot decision brief</h1>'
           '<p>Private finite-cohort decision support, not approval to deploy. Unknown is not zero. '
           'No provider ranking or pooled independent sample is implied.</p><p>'
           + escape(str(report['provider_count'])) + ' providers; '
           + escape(str(report['unique_holdout_cases'])) + ' unique holdout cases. Primary arm: '
           + escape(report['primary_arm']) + '. Currency: ' + escape(report['currency'])
           + ' (minor units). Declared review date: ' + escape(report['declared_review_as_of_date'])
           + '.</p>' + headline + '<h2>Receipt custody</h2>' + receipt
           + '<h2>Review requirements</h2>' + actions + ''.join(sections)
           + '<p>Stable success requires all replicates to qualify. Wrong action means any consequential '
           'wrong action across replicates. Bounds are finite-cohort missing-evidence bounds, not confidence '
           'intervals. Declared implementation effort covers both folds and excludes task runtime. '
           'Costs and time are not independently verified cash savings. Original evidence and independent '
           'implementation review remain required.</p></main></body></html>\n').encode()
    require(len(raw) <= ws.MAX_JSON, 'Decision brief HTML exceeds private byte budget')
    return raw


def _values(report):
    raw = ws.json_bytes(report)
    html = render_html(report)
    receipt = _digest({'format': BUNDLE, 'decision_brief_sha256': report['decision_brief_sha256'],
                       'json_sha256': collector.sha(raw), 'html_sha256': collector.sha(html),
                       'execution_authorized': False}, 'decision_brief_bundle_sha256')
    return raw, html, ws.json_bytes(receipt), receipt


def _protected(args, source_data):
    roots, _, prep, _, _, _, _, _, entries, evidence_dir, _ = args
    paths = [*roots.values(), *prep['paths'].values(), evidence_dir]
    paths.extend(v for e in entries.values() for v in (e['exchange'], e['returns']))
    if source_data is not None:
        paths.extend(row['documents_dir'] for row in source_data.values())
    return paths


def export(*args, destination, source_data=None, options=None, reconcile=None, confirmed=False):
    require(confirmed is True, 'Explicit private decision brief export required')
    target = Path(destination)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], _protected(args, source_data))
    require(not target.exists() and not target.is_symlink(), 'Use a new exclusive brief directory')
    values = _values(review(*args, source_data=source_data, options=options,
                            reconcile=reconcile, confirmed=True))
    target.mkdir(mode=0o700)
    for name, raw in zip(FILES, values[:3]):
        collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values[:3])), 'Saved brief differs from original computed bytes')
    return values[-1]


def verify(*args, destination, bundle_pin, source_data=None, options=None, reconcile=None, confirmed=False):
    require(confirmed is True and ab.pin(bundle_pin), 'Explicit independent brief digest required')
    target = ws.private_dir(destination)
    output.disjoint_outputs([target], _protected(args, source_data))
    ws.exact_names(target, FILES)
    values = _values(review(*args, source_data=source_data, options=options,
                            reconcile=reconcile, confirmed=True))
    require(values[-1]['decision_brief_bundle_sha256'] == bundle_pin
            and all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                    for name, raw in zip(FILES, values[:3])),
            'Saved decision brief differs from exact current recomputation')
    return values[-1]


def add_review_arguments(parser):
    """Common original review arguments for private delivery projections."""
    for flag in ('members', 'suite', 'enrollment-spec', 'evidence-spec', 'context-plan',
                 'request-plan', 'enrollment-plan', 'pins', *lineage.PATH_FIELDS,
                 'policies', 'delivery-plan', 'review-inputs', 'closure-index',
                 'operational-evidence'):
        parser.add_argument('--' + flag, type=Path, required=True)
    for flag in ('delivery-plan', 'delivery-review'):
        parser.add_argument('--' + flag + '-sha256', required=True)
    parser.add_argument('--confirm-local', action='store_true', required=True)


def load_review_arguments(a):
    """Resolve the same exact original local inputs for every delivery projection."""
    frozen = lineage._json(a.suite)
    roots, inputs, data = suite._load_members(frozen['specification'], a.members, reviewing=True)
    options, reconcile = source._local_checkers() if data is not None else (None, None)
    prep = acceptance._load_preparation(a)
    ri = lineage._json(a.review_inputs)
    entries, paths = history._load_entries(a.closure_index, ri['history_specification'])
    protected = [a.members, a.suite, a.policies, a.delivery_plan, a.review_inputs,
                 a.operational_evidence, *paths, *prep['paths'].values(),
                 *(getattr(a, k) for k in acceptance.PREPARATION if k != 'paths')]
    args = (roots, frozen, prep, lineage._json(a.policies), lineage._json(a.delivery_plan),
            a.delivery_plan_sha256, ri, inputs, entries, a.operational_evidence,
            a.delivery_review_sha256)
    opts = {'source_data': data, 'options': options, 'reconcile': reconcile, 'confirmed': True}
    return args, opts, protected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('export', 'verify'):
        p = sub.add_parser(name)
        add_review_arguments(p)
        p.add_argument('--bundle', type=Path, required=True)
        if name == 'verify':
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, opts, protected = load_review_arguments(a)
        output.disjoint_outputs([a.bundle], protected)
        result = export(*args, destination=a.bundle, **opts) if a.command == 'export' else verify(
            *args, destination=a.bundle, bundle_pin=a.bundle_sha256, **opts)
        print(result['decision_brief_bundle_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Decision brief refused; inspect exact original reviews and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
