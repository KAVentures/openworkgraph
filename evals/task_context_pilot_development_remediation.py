"""Development-only retained-context remediation and revision comparison.

The authoring worklist accepts only development labels; no holdout relevance
labels are supplied, inferred, or emitted. Compare proposed development
selections on the same retained corpus without changing any holdout selection
or declared artifact eligibility. Never edit, promote or execute a revision.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_context_evidence as evidence
from . import task_context_pilot_gate as gate
from . import task_context_pilot_relevance as relevance
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-development-relevance-spec.v1'
WORKLIST = 'openworkgraph.task-context-development-remediation.v1'
COMPARE = 'openworkgraph.task-context-development-revision-comparison.v1'
MAX_ACTIONS = 48000
MAX_RANGES = 100000
ACTIONS = ('review_missing_required_passage', 'review_missing_relevant_passage',
           'review_ineligible_required_passage', 'record_ineligible_relevant_passage',
           'review_selected_irrelevant_passage', 'review_selected_unknown_passage',
           'review_unselected_unknown_passage', 'investigate_unavailable_artifact')
require = ab.require


def _development(enrollment_spec, plan):
    ids = [row['case_id'] for row in enrollment_spec['cases'] if row['fold'] == 'development']
    require(bool(ids), 'At least one original development case is required')
    rows = [row for row in plan['cases'] if row['case_id'] in ids]
    require([row['case_id'] for row in rows] == ids, 'Original development case population changed')
    return ids, rows


def _verify(args):
    enrollment_spec, evidence_spec, artifacts, plan, plan_pin, contexts = args
    receipt = evidence.verify(*args, confirmed=True)
    retained = evidence._read(enrollment_spec, evidence_spec, artifacts)
    ids, rows = _development(enrollment_spec, plan)
    return receipt, retained, ids, rows


def template(args, *, confirmed=False):
    """Emit only the original development-case unknown label template."""
    require(confirmed is True, 'Explicit private development evidence inspection required')
    receipt, retained, ids, rows = _verify(args)
    plan_pin = args[4]
    result = {
        'format': SPEC, 'context_plan_sha256': plan_pin,
        'cases': [
            {'case_id': row['case_id'], 'reviewer_id': None, 'artifacts': [
                {'artifact_id': a['artifact_id'], 'content_sha256': a['content_sha256'],
                 'segments': [] if a['bytes'] is None else [
                     {'start': 0, 'end': a['bytes'], 'label': 'unknown', 'required': False}]}
                for a in row['artifact_inventory']]}
            for row in rows],
    }
    require(_verify(args) == (receipt, retained, ids, rows),
            'Retained preparation changed during development template')
    ws.json_bytes(result)
    return result


def _labels(args, rows, ids, retained, labels, labels_pin):
    enrollment_spec, _, _, plan, plan_pin, _ = args
    gate.exact(labels, ('format', 'context_plan_sha256', 'cases'), 'development relevance labels')
    require(ab.pin(labels_pin) and ab.digest(labels) == labels_pin and labels['format'] == SPEC
            and labels['context_plan_sha256'] == plan_pin
            and isinstance(labels['cases'], list)
            and [r['case_id'] for r in labels['cases']] == ids,
            'Development labels must contain exactly the original development cases and independent digest')
    # The original relevance validator checks every segment and content
    # fingerprint. Project the already verified development subset rather
    # than inventing placeholder judgments for held-out cases.
    projected_spec = {'cases': [r for r in enrollment_spec['cases'] if r['case_id'] in ids]}
    projected_plan = {'cases': rows}
    projected_labels = {**labels, 'format': relevance.SPEC}
    return relevance._labels(projected_spec, projected_plan, plan_pin,
                             {cid: retained[cid] for cid in ids}, projected_labels,
                             ab.digest(projected_labels))


def _partition(start, end, ranges):
    """Return exact selected intersections and remaining half-open spans."""
    selected, missing = [], []
    cursor = start
    for span in ranges:
        lo, hi = max(start, span['start']), min(end, span['end'])
        if lo >= hi:
            continue
        if cursor < lo:
            missing.append({'start': cursor, 'end': lo})
        selected.append({'start': lo, 'end': hi})
        cursor = hi
    if cursor < end:
        missing.append({'start': cursor, 'end': end})
    require(sum(s['end'] - s['start'] for s in selected + missing) == end - start,
            'Invalid exact development passage partition')
    return selected, missing


def _span_bytes(spans):
    return sum(s['end'] - s['start'] for s in spans)


def _entry(action, artifact, choice, arm, segment, ranges, retained):
    aid = artifact['artifact_id']
    raw = retained.get(aid)
    require(action in ACTIONS and (raw is not None or not ranges),
            'Invalid development remediation entry')
    projected = [{**span, 'bytes': span['end'] - span['start'],
                  'sha256': collector.sha(raw[span['start']:span['end']])} for span in ranges]
    return {
        'action': action, 'artifact_id': aid, 'declared_role': artifact['declared_role'],
        'artifact_sha256': artifact['content_sha256'], 'arm': arm,
        'original_artifact_disposition': choice['state'],
        'arm_eligible_under_original_declaration': arm in artifact['allowed_arms'],
        'common_baseline_change_requires_all_arms': artifact['declared_role'] == 'common_baseline',
        'original_segment': None if segment is None else dict(segment),
        'affected_ranges': projected, 'affected_bytes': _span_bytes(ranges),
    }


def _actions(row, labels, retained):
    catalog = {a['artifact_id']: a for a in row['artifact_inventory']}
    results = []
    for arm in row['arms']:
        name = arm['arm']
        for choice in arm['decisions']:
            aid = choice['artifact_id']
            artifact = catalog[aid]
            eligible = name in artifact['allowed_arms']
            if choice['state'] == 'unavailable':
                results.append(_entry('investigate_unavailable_artifact', artifact, choice, name,
                                      None, [], retained))
                continue
            for segment in labels[aid]:
                selected, missing = _partition(segment['start'], segment['end'], choice['ranges'])
                label = segment['label']
                if label == 'relevant' and missing:
                    if segment['required']:
                        action = ('review_missing_required_passage' if eligible
                                  else 'review_ineligible_required_passage')
                    else:
                        action = ('review_missing_relevant_passage' if eligible
                                  else 'record_ineligible_relevant_passage')
                    results.append(_entry(action, artifact, choice, name, segment, missing, retained))
                elif label == 'irrelevant' and selected:
                    results.append(_entry('review_selected_irrelevant_passage', artifact, choice, name,
                                          segment, selected, retained))
                elif label == 'unknown':
                    for action, spans in (('review_selected_unknown_passage', selected),
                                          ('review_unselected_unknown_passage', missing)):
                        if spans:
                            results.append(_entry(action, artifact, choice, name, segment, spans, retained))
                require(len(results) <= MAX_ACTIONS, 'Development remediation action budget exceeded')
    return results


def _worklist(args, rows, ids, retained, labels, labels_pin):
    indexed = _labels(args, rows, ids, retained, labels, labels_pin)
    cases, count, ranges = [], 0, 0
    counts = dict.fromkeys(ACTIONS, 0)
    for row in rows:
        cid = row['case_id']
        actions = _actions(row, indexed[cid], retained[cid])
        count += len(actions)
        ranges += sum(len(a['affected_ranges']) for a in actions)
        require(count <= MAX_ACTIONS and ranges <= MAX_RANGES,
                'Total development remediation worklist budget exceeded')
        for action in actions:
            counts[action['action']] += 1
        cases.append({
            'case_id': cid, 'review_actions': actions,
            'original_development_metrics': relevance._case(row, indexed[cid], 'development'),
        })
    return cases, counts, indexed


def worklist(args, labels, labels_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private development remediation inspection required')
    receipt, retained, ids, rows = _verify(args)
    cases, counts, _ = _worklist(args, rows, ids, retained, labels, labels_pin)
    require(_verify(args) == (receipt, retained, ids, rows) and ab.digest(labels) == labels_pin,
            'Original development inputs changed during remediation inspection')
    body = {
        'format': WORKLIST, 'context_plan_sha256': args[4],
        'development_labels_sha256': labels_pin, 'development_case_count': len(ids),
        'cases': cases, 'action_counts': counts,
        'holdout_labels_supplied': False, 'holdout_metrics_emitted': False,
        'automatic_selection_performed': False, 'semantic_relevance_verified': False,
        'fresh_holdout_validation_performed': False, 'execution_authorized': False,
        'interpretation': 'Private development-only inspection hints over declared retained passage labels. '
                          'Ineligible evidence is not a recommendation to change permission or experimental '
                          'scope. Common baseline changes must preserve all-arm consistency. '
                          'Never tune a reused holdout on observed outcomes; fresh validation is required.',
    }
    result = {**body, 'development_remediation_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _validate_candidate(original_spec, candidate_spec, ids):
    gate.exact(candidate_spec, ('format', 'enrollment_specification_sha256', 'cases'),
               'candidate context specification')
    require(all(ws.same_json(candidate_spec[k], original_spec[k]) for k in
                ('format', 'enrollment_specification_sha256'))
            and isinstance(candidate_spec['cases'], list)
            and len(candidate_spec['cases']) == len(original_spec['cases']),
            'Candidate differs from original enrollment or case population')
    for before, after in zip(original_spec['cases'], candidate_spec['cases']):
        gate.exact(after, ('case_id', 'artifacts', 'arms'), 'candidate case evidence')
        require(after['case_id'] == before['case_id'], 'Candidate case order changed')
        if before['case_id'] not in ids:
            require(ws.same_json(before, after), 'Candidate may not change original holdout selection')
        else:
            require(ws.same_json(before['artifacts'], after['artifacts']),
                    'Candidate may not change retained artifact population, role or arm eligibility')


def candidate_preflight(args, candidate_spec, *, confirmed=False):
    """Validate proposed selection before any candidate context export."""
    require(confirmed is True, 'Explicit development-only candidate inspection required')
    original_receipt, retained, ids, rows = _verify(args)
    enrollment_spec, original_spec, artifacts, _, _, _ = args
    _validate_candidate(original_spec, candidate_spec, ids)
    candidate = evidence.preflight(enrollment_spec, candidate_spec, artifacts, confirmed=True)
    require(_verify(args) == (original_receipt, retained, ids, rows),
            'Original context changed during candidate preflight')
    _validate_candidate(original_spec, candidate_spec, ids)
    return candidate


def _difference(a, b):
    """Bytes covered in a but not b (both exact disjoint range populations)."""
    return [span for r in a for span in _partition(r['start'], r['end'], b)[1]]


def _changes(before, after, labels, retained):
    changes = []
    for a, b in zip(before['arms'], after['arms']):
        require(a['arm'] == b['arm'], 'Original arm order changed')
        old = {r['artifact_id']: r for r in a['decisions']}
        new = {r['artifact_id']: r for r in b['decisions']}
        require(set(old) == set(new), 'Original artifact decisions changed population')
        gained, lost = dict.fromkeys(relevance.LABELS, 0), dict.fromkeys(relevance.LABELS, 0)
        changed = []
        for aid, previous in old.items():
            current = new[aid]
            added = _difference(current['ranges'], previous['ranges'])
            removed = _difference(previous['ranges'], current['ranges'])
            geometry_changed = not ws.same_json(previous['ranges'], current['ranges'])
            reason_changed = previous['reason'] != current['reason']
            if not geometry_changed and not reason_changed and previous['state'] == current['state']:
                continue
            for seg in labels[aid]:
                label = seg['label']
                gained[label] += relevance._overlap(seg['start'], seg['end'], added)
                lost[label] += relevance._overlap(seg['start'], seg['end'], removed)
            raw = retained.get(aid)
            def project(spans):
                return [{**span, 'bytes': span['end'] - span['start'],
                         'sha256': collector.sha(raw[span['start']:span['end']])} for span in spans]
            changed.append({'artifact_id': aid, 'old_state': previous['state'],
                            'new_state': current['state'], 'range_geometry_changed': geometry_changed,
                            'private_reason_changed': reason_changed,
                            'gained_ranges': project(added), 'lost_ranges': project(removed)})
        require(sum(gained.values()) - sum(lost.values())
                == b['selected_excerpt_bytes'] - a['selected_excerpt_bytes'],
                'Candidate selected byte change does not reconcile')
        changes.append({
            'arm': a['arm'], 'old_context_sha256': a['context_sha256'],
            'new_context_sha256': b['context_sha256'],
            'decision_order_changed': list(old) != list(new),
            'old_selected_excerpt_bytes': a['selected_excerpt_bytes'],
            'new_selected_excerpt_bytes': b['selected_excerpt_bytes'],
            'gained_bytes_by_label': gained, 'lost_bytes_by_label': lost,
            'changed_artifacts': changed,
        })
    return changes


def compare(args, labels, labels_pin, candidate_spec, candidate_plan, candidate_pin,
            candidate_contexts, *, confirmed=False):
    """Compare only development selections, with original holdout bytes unchanged."""
    require(confirmed is True, 'Explicit private development-only comparison required')
    receipt, retained, ids, rows = _verify(args)
    enrollment_spec, original_spec, artifacts, old_plan, old_pin, contexts = args
    output.disjoint_outputs([candidate_contexts], [contexts, artifacts])
    _validate_candidate(original_spec, candidate_spec, ids)
    candidate_receipt = evidence.verify(enrollment_spec, candidate_spec, artifacts,
                                        candidate_plan, candidate_pin, candidate_contexts, confirmed=True)
    _, revised_rows = _development(enrollment_spec, candidate_plan)
    original_holdout = [row for row in old_plan['cases'] if row['case_id'] not in ids]
    candidate_holdout = [row for row in candidate_plan['cases'] if row['case_id'] not in ids]
    require(ws.same_json(original_holdout, candidate_holdout),
            'Candidate original holdout context bytes or plan changed')
    indexed = _labels(args, rows, ids, retained, labels, labels_pin)
    results, total_ranges = [], 0
    for old, new in zip(rows, revised_rows):
        cid = old['case_id']
        require(cid == new['case_id'], 'Candidate development case order changed')
        a = relevance._case(old, indexed[cid], 'development')
        b = relevance._case(new, indexed[cid], 'development')
        changes = _changes(old, new, indexed[cid], retained[cid])
        total_ranges += sum(len(c['gained_ranges']) + len(c['lost_ranges'])
                            for arm in changes for c in arm['changed_artifacts'])
        require(total_ranges <= MAX_RANGES, 'Candidate revision range budget exceeded')
        results.append({'case_id': cid, 'original_metrics': a, 'candidate_metrics': b,
                        'selection_changes': changes})
    require(_verify(args) == (receipt, retained, ids, rows)
            and ab.digest(labels) == labels_pin
            and evidence.verify(enrollment_spec, candidate_spec, artifacts, candidate_plan,
                                candidate_pin, candidate_contexts, confirmed=True) == candidate_receipt,
            'Original or candidate preparation changed during development comparison')
    _validate_candidate(original_spec, candidate_spec, ids)
    primary = enrollment_spec['criteria']['primary_arm']
    body = {
        'format': COMPARE, 'original_context_plan_sha256': old_pin,
        'candidate_context_plan_sha256': candidate_pin,
        'original_context_export_sha256': receipt['context_export_sha256'],
        'candidate_context_export_sha256': candidate_receipt['context_export_sha256'],
        'development_labels_sha256': labels_pin, 'development_case_count': len(ids),
        'primary_arm': primary, 'cases': results,
        'original_development_summary': relevance._fold([r['original_metrics'] for r in results], primary),
        'candidate_development_summary': relevance._fold([r['candidate_metrics'] for r in results], primary),
        'original_holdout_selection_unchanged': True,
        'original_artifact_population_and_eligibility_unchanged': True,
        'holdout_labels_supplied': False, 'holdout_metrics_emitted': False,
        'automatic_selection_performed': False, 'fresh_holdout_validation_performed': False,
        'candidate_approved_for_deployment': False, 'execution_authorized': False,
        'interpretation': 'Development-only comparison of exact selections under fixed declared labels. '
                          'It is not a holdout performance estimate or evidence of improved business outcomes. '
                          'Do not reuse exposed holdouts for tuning; validate a new version on a fresh panel.',
    }
    result = {**body, 'development_revision_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _load(path):
    return collector.decode(batch._private_bytes(path, ws.MAX_JSON))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'worklist', 'candidate-preflight', 'compare'):
        p = sub.add_parser(name)
        for flag in ('enrollment-spec', 'evidence-spec', 'artifacts', 'context-plan', 'contexts'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--context-plan-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name in ('worklist', 'compare'):
            p.add_argument('--labels', type=Path, required=True)
            p.add_argument('--labels-sha256', required=True)
        if name in ('candidate-preflight', 'compare'):
            p.add_argument('--candidate-spec', type=Path, required=True)
        if name == 'compare':
            p.add_argument('--candidate-plan', type=Path, required=True)
            p.add_argument('--candidate-plan-sha256', required=True)
            p.add_argument('--candidate-contexts', type=Path, required=True)
        group = p.add_mutually_exclusive_group(required=True)
        group.add_argument('--output', type=Path)
        group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        protected = [a.enrollment_spec, a.evidence_spec, a.artifacts, a.context_plan, a.contexts]
        for field in ('labels', 'candidate_spec', 'candidate_plan', 'candidate_contexts'):
            if hasattr(a, field):
                protected.append(getattr(a, field))
        target = a.output or a.verify_report
        output.disjoint_outputs([target], protected)
        args = (_load(a.enrollment_spec), _load(a.evidence_spec), a.artifacts,
                _load(a.context_plan), a.context_plan_sha256, a.contexts)
        if a.command == 'template':
            result = template(args, confirmed=True)
            pin = ab.digest(result)
        elif a.command == 'worklist':
            result = worklist(args, _load(a.labels), a.labels_sha256, confirmed=True)
            pin = result['development_remediation_sha256']
        elif a.command == 'candidate-preflight':
            result = candidate_preflight(args, _load(a.candidate_spec), confirmed=True)
            pin = result['context_plan_sha256']
        else:
            result = compare(args, _load(a.labels), a.labels_sha256, _load(a.candidate_spec),
                             _load(a.candidate_plan), a.candidate_plan_sha256, a.candidate_contexts,
                             confirmed=True)
            pin = result['development_revision_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved development report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Development remediation refused; inspect exact original context, labels and candidate scope.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
