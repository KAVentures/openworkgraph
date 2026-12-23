"""Joint review of exact output grades and historical retained source evidence.

The two original reviewers are recomputed from their private inputs. A clean
historical source operation is not proof of agent causality or business success.
This optional finite-cohort gate is for prospectively declared action cases.
"""
import argparse
from fractions import Fraction
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.task-context-joint-evidence-spec.v1'
CRITERIA = 'openworkgraph.task-context-joint-evidence-criteria.v1'
FORMAT = 'openworkgraph.task-context-joint-evidence-review.v1'
DISPOSITIONS = ('declared_criteria_met_review_required',
                'additional_evidence_required', 'criteria_not_met')
THRESHOLDS = ('minimum_source_cases', 'minimum_document_coverage_bps',
              'minimum_primary_joint_success_bps', 'maximum_primary_joint_success_loss_bps')
require = ab.require


def freeze(root, workspace_pin, source_plan, source_pin, spec, *, options, confirmed=False):
    """Pin explicit evidence coverage and joint-success thresholds before review."""
    require(confirmed is True, 'Explicit joint evidence criteria approval required')
    source.verify_plan(root, workspace_pin, source_plan, source_pin, options=options)
    manifest, artifacts, _ = ws.open_workspace(root, workspace_pin)
    gate.exact(spec, ('format', *THRESHOLDS), 'joint evidence criteria')
    require(spec['format'] == SPEC, 'Invalid joint evidence criteria format')
    applicable = [r['case_id'] for r in source_plan['specification']['case_scope']
                  if r['basis'] == 'source_operation_required']
    require(gate.integer(spec['minimum_source_cases'], 1, len(applicable))
            and gate.integer(spec['minimum_document_coverage_bps'], 1, 10000)
            and gate.integer(spec['minimum_primary_joint_success_bps'], 1, 10000)
            and gate.integer(spec['maximum_primary_joint_success_loss_bps'], 0, 10000),
            'Invalid source evidence thresholds')
    body = {
        'format': CRITERIA, 'workspace_sha256': workspace_pin,
        'plan_sha256': manifest['plan_sha256'], 'criteria_sha256': manifest['criteria_sha256'],
        'source_plan_sha256': source_pin,
        'primary_arm': artifacts['criteria']['thresholds']['primary_arm'],
        'source_case_ids': applicable, 'thresholds': dict(spec),
        'prospective_registration_verified': False,
        'semantic_case_association_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'joint_criteria_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def verify_criteria(root, workspace_pin, source_plan, source_pin, frozen, frozen_pin, *, options):
    require(isinstance(frozen, dict) and ab.pin(frozen_pin)
            and frozen.get('joint_criteria_sha256') == frozen_pin
            and ab.digest({k: v for k, v in frozen.items() if k != 'joint_criteria_sha256'}) == frozen_pin,
            'Joint criteria or independent digest changed')
    expected = freeze(root, workspace_pin, source_plan, source_pin, frozen['thresholds'],
                      options=options, confirmed=True)
    require(ws.same_json(frozen, expected), 'Joint criteria do not reproduce')


def _economics(workspace_review):
    """Extract economics only from an already recomputed workspace result."""
    require(workspace_review['format'] == output.RESULT
            and workspace_review['execution_authorized'] is False
            and workspace_review['business_outcomes_verified'] is False
            and workspace_review['decision'] in DISPOSITIONS
            and ab.digest({k: v for k, v in workspace_review.items()
                           if k != 'workspace_review_sha256'}) == workspace_review['workspace_review_sha256'],
            'Expected exact recomputed private workspace review')
    review = workspace_review['original_review']
    if workspace_review['review_mode'] == 'dual':
        review = review['external_blinded_review']
    require(review['execution_authorized'] is False
            and review['business_outcomes_verified'] is False, 'Unexpected output review assertions')
    external = review['external_review']
    return external['economics']


def _source_slots(plan, source_report, applicable):
    require(source_report['format'] == source.REPORT
            and source_report['source_read_performed'] is False
            and source_report['execution_authorized'] is False
            and source_report['business_outcomes_verified'] is False
            and source_report['agent_causality_verified'] is False
            and ab.digest({k: v for k, v in source_report.items()
                           if k != 'source_review_sha256'}) == source_report['source_review_sha256'],
            'Expected exact recomputed historical source review')
    holdout = {c['case_id'] for c in plan['cases'] if c['fold'] == 'holdout'}
    slots = {s['slot_id']: s for s in plan['slots'] if s['case_id'] in holdout}
    result = {}
    for row in source_report['slots']:
        sid = row['slot_id']
        require(sid in slots and sid not in result, 'Unexpected or duplicate source slot')
        slot = slots[sid]
        require(all(row[k] == slot[k] for k in ('case_id', 'arm', 'replicate')),
                'Source slot identity changed')
        is_applicable = slot['case_id'] in applicable
        require((row['source_applicability'] == 'source_operation_required') is is_applicable
                and (row['status'] != 'not_applicable') is is_applicable
                and row['status'] in source.STATUSES,
                'Source applicability changed after freezing')
        if is_applicable:
            status = row['status']
            pin = row['document_sha256']
            warning = row['local_reference_needs_review']
            verified = row['historical_operation_reported_verified']
            if status == 'missing_document':
                require(pin is None and warning is None and verified is None,
                        'Missing source document must remain unknown')
            else:
                require(ab.pin(pin) and type(warning) is bool and type(verified) is bool,
                        'Invalid retained source evidence disposition')
                require((warning and status == 'local_reference_needs_review')
                        or (not warning and status == ('historical_operation_reported_verified'
                                                       if verified else 'historical_operation_not_established')),
                        'Historical source disposition inconsistent')
        result[sid] = row
    require(set(result) == set(slots), 'Source review omitted holdout slots')
    return result


def _joined_rows(plan, report, source_report, applicable):
    """Join original quality results and source observations without imputation."""
    gate.case_rows(plan, report)  # Existing strict population/quality validation.
    graded = {r['slot_id']: r for r in report['slots']}
    evidence = _source_slots(plan, source_report, applicable)
    rows = []
    for slot in plan['slots']:
        cid, sid, arm = slot['case_id'], slot['slot_id'], slot['arm']
        if cid not in applicable:
            continue
        grade, retained = graded[sid], evidence[sid]
        require(grade['status'] == retained['attempt_disposition'],
                'Attempt disposition differs between output and source reviews')
        status = retained['status']
        known_document = status in ('historical_operation_reported_verified',
                                    'historical_operation_not_established')
        # A non-established operation is not a proven failed operation.
        # Missing or stale evidence stays unknown; never infer causal success.
        clean = True if status == 'historical_operation_reported_verified' else None
        qualified = grade['qualified_success']
        joint = gate.all_true([qualified, clean])
        rows.append({
            'slot_id': sid, 'case_id': cid, 'arm': arm, 'replicate': slot['replicate'],
            'attempt_disposition': grade['status'], 'output_qualified_success': qualified,
            'consequential_wrong_action': grade['consequential_wrong_action'],
            'historical_source_status': status,
            'source_document_sha256': retained['document_sha256'],
            'source_document_reviewed_without_reference_warning': known_document,
            'clean_historical_operation_evidence': clean,
            'joint_output_and_historical_evidence': joint,
        })
    return rows


def _case_rows(plan, rows, applicable):
    result = []
    for cid in applicable:
        arms = {}
        for arm in ab.ARMS:
            members = [r for r in rows if r['case_id'] == cid and r['arm'] == arm]
            require(len(members) == plan['replicates'], 'Joint replicate population changed')
            arms[arm] = {
                'stable_success': gate.all_true([r['joint_output_and_historical_evidence'] for r in members]),
                'all_documents_reviewed': all(r['source_document_reviewed_without_reference_warning']
                                              for r in members),
                'any_wrong': gate.any_true([r['consequential_wrong_action'] for r in members]),
                'slot_ids': [r['slot_id'] for r in members],
            }
        result.append({'case_id': cid, 'arms': arms})
    return result


def _combine(plan, frozen, workspace_review, source_report):
    """Project two freshly recomputed reviews, never accept an uploaded decision."""
    report = _economics(workspace_review)
    require(workspace_review['workspace_sha256'] == source_report['workspace_sha256'] == frozen['workspace_sha256']
            and workspace_review['plan_sha256'] == source_report['plan_sha256'] == frozen['plan_sha256']
            and workspace_review['criteria_sha256'] == frozen['criteria_sha256']
            and source_report['source_plan_sha256'] == frozen['source_plan_sha256']
            and workspace_review['retained_inventory_sha256'] == source_report['external_inventory_sha256'],
            'Workspace, source or attempt inventory mismatch between recomputed reviews')
    applicable = frozen['source_case_ids']
    rows = _joined_rows(plan, report, source_report, applicable)
    cases = _case_rows(plan, rows, applicable)
    primary = frozen['primary_arm']
    spec = frozen['thresholds']
    arm_summary = {}
    coverage_gates = {}
    for arm in ab.ARMS:
        members = [r['arms'][arm] for r in cases]
        coverage = gate.bounds(r['all_documents_reviewed'] for r in members)
        arm_summary[arm] = {
            'stable_joint_output_and_historical_evidence': gate.describe(
                gate.bounds(r['stable_success'] for r in members)),
            'all_replicate_documents_reviewed_without_reference_warning': gate.describe(coverage),
            'any_consequential_wrong_action': gate.describe(gate.bounds(r['any_wrong'] for r in members)),
        }
        coverage_gates[arm] = gate.threshold(coverage,
            Fraction(spec['minimum_document_coverage_bps'], 10000), True)
    contrasts = {}
    for arm in ('observed', 'augmented'):
        bounds, counts = gate.paired_bounds(cases, 'stable_success', arm)
        contrasts[arm] = {**gate.describe(bounds), 'case_comparisons': counts}
    success = gate.bounds(r['arms'][primary]['stable_success'] for r in cases)
    paired, _ = gate.paired_bounds(cases, 'stable_success', primary)
    quality_gates = {
        'source_case_count': 'met' if len(cases) >= spec['minimum_source_cases'] else 'not_met',
        'primary_stable_joint_evidence': gate.threshold(success,
            Fraction(spec['minimum_primary_joint_success_bps'], 10000), True),
        'primary_stable_joint_evidence_loss': gate.threshold(paired,
            -Fraction(spec['maximum_primary_joint_success_loss_bps'], 10000), True),
    }
    original = workspace_review['decision']
    # Preserve a known quality/cost/safety failure. A lack of retained
    # documents is an evidence deficit, not proof the business task failed.
    if original == 'criteria_not_met' or 'not_met' in quality_gates.values():
        decision = 'criteria_not_met'
    elif (original == 'additional_evidence_required'
          or any(v != 'met' for v in quality_gates.values())
          or any(v != 'met' for v in coverage_gates.values())):
        decision = 'additional_evidence_required'
    else:
        decision = 'declared_criteria_met_review_required'
    body = {
        'format': FORMAT, 'workspace_sha256': frozen['workspace_sha256'],
        'plan_sha256': frozen['plan_sha256'], 'criteria_sha256': frozen['criteria_sha256'],
        'joint_criteria_sha256': frozen['joint_criteria_sha256'],
        'source_plan_sha256': frozen['source_plan_sha256'],
        'workspace_review_sha256': workspace_review['workspace_review_sha256'],
        'source_review_sha256': source_report['source_review_sha256'],
        'external_inventory_sha256': source_report['external_inventory_sha256'],
        'primary_arm': primary, 'source_case_count': len(cases),
        'source_case_rows': cases, 'source_slot_rows': rows,
        'arms': arm_summary, 'paired_candidate_minus_control': contrasts,
        'joint_evidence_gates': quality_gates, 'document_coverage_gates': coverage_gates,
        'original_workspace_decision': original, 'decision': decision,
        'historical_source_evidence_is_causal_proof': False,
        'source_target_association_verified': False, 'current_source_state_verified': False,
        'business_outcomes_verified': False, 'source_read_performed': False,
        'population_inference_performed': False, 'execution_authorized': False,
        'interpretation': 'Conjunction of submitted output qualification and clean historical source evidence; '
                          'not verified business success or causality. Missing source evidence stays unknown. '
                          'Document coverage measures retained review availability, not outcome quality.',
    }
    result = {**body, 'joint_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


@replay.unchanged_sources
def _review(root, workspace_pin, source_plan, source_pin, criteria, criteria_pin,
            declarations, declarations_pin, documents, output_args, *, mode,
            options, reconcile, confirmed):
    require(confirmed is True and mode in output.MODES, 'Explicit local joint review required')
    verify_criteria(root, workspace_pin, source_plan, source_pin, criteria, criteria_pin, options=options)
    before = ws.status(root, workspace_pin)
    original = (output.review_single if mode == 'single' else output.review_dual)(
        root, workspace_pin, *output_args)
    retained = source.review(root, workspace_pin, source_plan, source_pin, declarations,
                             declarations_pin, documents, options=options, reconcile=reconcile,
                             confirmed=True)
    require(ws.status(root, workspace_pin) == before
            and original['retained_inventory_sha256'] == before['external_inventory_sha256']
            and retained['attempt_status_sha256'] == before['status_sha256'],
            'Attempt inventory changed between source and output reviews')
    _, artifacts, _ = ws.open_workspace(root, workspace_pin)
    verify_criteria(root, workspace_pin, source_plan, source_pin, criteria, criteria_pin, options=options)
    return _combine(artifacts['plan'], criteria, original, retained)


def review_single(root, workspace_pin, source_plan, source_pin, criteria, criteria_pin,
                  declarations, declarations_pin, documents, packet, key, key_pin,
                  session, session_pin, reviews, costs, costs_pin, *, options, reconcile,
                  confirmed=False):
    return _review(root, workspace_pin, source_plan, source_pin, criteria, criteria_pin,
                   declarations, declarations_pin, documents,
                   (packet, key, key_pin, session, session_pin, reviews, costs, costs_pin),
                   mode='single', options=options, reconcile=reconcile, confirmed=confirmed)


def review_dual(root, workspace_pin, source_plan, source_pin, criteria, criteria_pin,
                declarations, declarations_pin, documents, packet, key, key_pin, session,
                session_pin, first, second, dispute_packet, checkpoint, checkpoint_pin,
                decisions, costs, costs_pin, *, options, reconcile, confirmed=False):
    return _review(root, workspace_pin, source_plan, source_pin, criteria, criteria_pin,
                   declarations, declarations_pin, documents,
                   (packet, key, key_pin, session, session_pin, first, second, dispute_packet,
                    checkpoint, checkpoint_pin, decisions, costs, costs_pin),
                   mode='dual', options=options, reconcile=reconcile, confirmed=confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review-single', 'review-dual'):
        p = sub.add_parser(name)
        for arg in ('workspace', 'source-plan'):
            p.add_argument('--' + arg, type=Path, required=True)
        for arg in ('workspace-sha256', 'source-plan-sha256'):
            p.add_argument('--' + arg, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            for arg in ('joint-criteria', 'assignments', 'documents', 'packet', 'key',
                        'session', 'costs'):
                p.add_argument('--' + arg, type=Path, required=True)
            for arg in ('joint-criteria-sha256', 'assignments-sha256', 'key-sha256',
                        'session-sha256', 'costs-sha256'):
                p.add_argument('--' + arg, required=True)
            dest = p.add_mutually_exclusive_group(required=True)
            dest.add_argument('--output', type=Path)
            dest.add_argument('--verify-report', type=Path)
            if name == 'review-single':
                p.add_argument('--reviews', type=Path, required=True)
            else:
                for arg in ('first', 'second', 'dispute-packet', 'checkpoint', 'decisions'):
                    p.add_argument('--' + arg, type=Path, required=True)
                p.add_argument('--checkpoint-sha256', required=True)
    a = parser.parse_args(argv)
    load = ws.load_json
    try:
        options, reconcile = source._local_checkers()
        base = (a.workspace, a.workspace_sha256, load(a.source_plan), a.source_plan_sha256)
        if a.command == 'freeze':
            result = freeze(*base, load(a.specification), options=options, confirmed=True)
            protected = [a.workspace]
            pin = result['joint_criteria_sha256']
        else:
            protected = [a.workspace, a.documents, a.packet.parent]
            output.disjoint_outputs([a.packet.parent], [a.key.parent, a.session.parent, a.workspace, a.documents])
            base += (load(a.joint_criteria), a.joint_criteria_sha256, load(a.assignments),
                     a.assignments_sha256, a.documents, load(a.packet), load(a.key), a.key_sha256,
                     load(a.session), a.session_sha256)
            tail = (load(a.costs), a.costs_sha256)
            if a.command == 'review-single':
                result = review_single(*base, load(a.reviews), *tail, options=options,
                                       reconcile=reconcile, confirmed=True)
            else:
                output.disjoint_outputs([a.dispute_packet.parent],
                    [a.packet.parent, a.key.parent, a.session.parent, a.checkpoint.parent,
                     a.workspace, a.documents])
                protected.append(a.dispute_packet.parent)
                result = review_dual(*base, load(a.first), load(a.second), load(a.dispute_packet),
                    load(a.checkpoint), a.checkpoint_sha256, load(a.decisions), *tail,
                    options=options, reconcile=reconcile, confirmed=True)
            pin = result['joint_review_sha256']
        if a.output:
            output.disjoint_outputs([a.output], protected)
            require(not a.output.exists() and not a.output.is_symlink() and a.output.parent.is_dir(),
                    'Use new exclusive private output')
            collector.save(a.output, ws.json_bytes(result))
        else:
            require(collector.load(a.verify_report, ws.MAX_JSON) == ws.json_bytes(result),
                    'Saved joint report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Joint evidence review refused; check exact independent pins and private inputs.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
