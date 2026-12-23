"""Independently declared passage relevance for the exact retained pilot context.

Labels partition every retained UTF-8 artifact byte, not the unseen universe
of company evidence. Unknown labels give finite-population bounds. Required
passages are explicit relevant segments, never inferred from model output.
No automatic labeling, live retrieval, semantic validation or execution.
"""
import argparse
from fractions import Fraction
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_context_evidence as evidence
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-relevance-spec.v1'
FORMAT = 'openworkgraph.task-context-relevance-review.v1'
CRITERIA = 'openworkgraph.task-context-relevance-criteria.v1'
LABELS = ('relevant', 'irrelevant', 'unknown')
MAX_SEGMENTS = 12000
MAX_SEGMENTS_PER_ARTIFACT = 128
require = ab.require


def template(enrollment_spec, evidence_spec, artifacts, plan, plan_pin, contexts, *, confirmed=False):
    """Provide an explicitly unknown exhaustive label partition, not suggested truth."""
    require(confirmed is True, 'Explicit private evidence inspection required')
    evidence.verify(enrollment_spec, evidence_spec, artifacts, plan, plan_pin, contexts, confirmed=True)
    rows = []
    for case in plan['cases']:
        rows.append({
            'case_id': case['case_id'], 'reviewer_id': None,
            'artifacts': [
                {'artifact_id': a['artifact_id'], 'content_sha256': a['content_sha256'],
                 'segments': [] if a['bytes'] is None else [
                     {'start': 0, 'end': a['bytes'], 'label': 'unknown', 'required': False}]}
                for a in case['artifact_inventory']],
        })
    result = {'format': SPEC, 'context_plan_sha256': plan_pin, 'cases': rows}
    ws.json_bytes(result)
    return result


def criteria(plan_pin, primary_arm, min_precision_bps, min_recall_bps,
             min_required_complete_bps, max_unavailable_case_bps):
    require(ab.pin(plan_pin) and primary_arm in ('observed', 'augmented')
            and all(gate.integer(v, 0, 10000) for v in (
                min_precision_bps, min_recall_bps, min_required_complete_bps, max_unavailable_case_bps)),
            'Invalid exact declared relevance thresholds')
    return {'format': CRITERIA, 'context_plan_sha256': plan_pin, 'primary_arm': primary_arm,
            'min_precision_bps': min_precision_bps, 'min_recall_bps': min_recall_bps,
            'min_required_complete_bps': min_required_complete_bps,
            'max_unavailable_case_bps': max_unavailable_case_bps}


def _criteria(value, pin, plan_pin):
    fields = ('primary_arm', 'min_precision_bps', 'min_recall_bps',
              'min_required_complete_bps', 'max_unavailable_case_bps')
    gate.exact(value, ('format', 'context_plan_sha256', *fields), 'relevance criteria')
    require(ab.pin(pin) and ab.digest(value) == pin
            and ws.same_json(value, criteria(plan_pin, *(value[k] for k in fields))),
            'Relevance criteria or independent digest changed')


def _labels(enrollment_spec, plan, plan_pin, retained, spec, pin):
    gate.exact(spec, ('format', 'context_plan_sha256', 'cases'), 'relevance specification')
    require(ab.pin(pin) and ab.digest(spec) == pin and spec['format'] == SPEC
            and spec['context_plan_sha256'] == plan_pin, 'Relevance specification or independent digest changed')
    cases = spec['cases']
    require(isinstance(cases, list) and len(cases) == len(plan['cases']),
            'Label every original case explicitly')
    count, result = 0, {}
    for approved, planned, row in zip(enrollment_spec['cases'], plan['cases'], cases):
        gate.exact(row, ('case_id', 'reviewer_id', 'artifacts'), 'case relevance')
        cid, reviewer = row['case_id'], row['reviewer_id']
        require(cid == approved['case_id'] == planned['case_id']
                and isinstance(reviewer, str) and ab.ID.fullmatch(reviewer)
                and reviewer.casefold() != approved['ground_truth_reviewer_id'].casefold(),
                'Declare a distinct relevance reviewer ID for every original case')
        labels = row['artifacts']
        require(isinstance(labels, list) and len(labels) == len(planned['artifact_inventory']),
                'Label every original artifact explicitly')
        by_id = {}
        for original, item in zip(planned['artifact_inventory'], labels):
            gate.exact(item, ('artifact_id', 'content_sha256', 'segments'), 'artifact relevance')
            aid, segments = item['artifact_id'], item['segments']
            require(aid == original['artifact_id'] and item['content_sha256'] == original['content_sha256']
                    and isinstance(segments, list), 'Label artifact lineage differs from original')
            if original['bytes'] is None:
                require(segments == [], 'Unavailable artifacts cannot be labeled as retained bytes')
            else:
                raw = retained[cid][aid]
                require(1 <= len(segments) <= MAX_SEGMENTS_PER_ARTIFACT,
                        'Retained artifact needs an exhaustive bounded label partition')
                count += len(segments)
                require(count <= MAX_SEGMENTS, 'Relevance segment count exceeds budget')
                last = 0
                for segment in segments:
                    gate.exact(segment, ('start', 'end', 'label', 'required'), 'relevance segment')
                    start, end = segment['start'], segment['end']
                    require(gate.integer(start, 0, len(raw)) and gate.integer(end, 1, len(raw))
                            and start == last < end and segment['label'] in LABELS
                            and type(segment['required']) is bool
                            and (not segment['required'] or segment['label'] == 'relevant'),
                            'Labels must form contiguous positive ranges; required segments must be relevant')
                    raw[start:end].decode('utf-8')
                    last = end
                require(last == len(raw), 'Relevance partition omits retained bytes')
            by_id[aid] = segments
        result[cid] = by_id
    return result


def _overlap(start, end, ranges):
    """Exact intersection with already validated disjoint selected ranges."""
    return sum(max(0, min(end, r['end']) - max(start, r['start'])) for r in ranges)


def _ratio(n, d):
    return Fraction(n, d) if d else None


def _precision(selected):
    total = sum(selected.values())
    if not total:
        return None
    return (Fraction(selected['relevant'], total),
            Fraction(selected['relevant'] + selected['unknown'], total))


def _recall(retained, selected):
    # To minimize recall, all unselected unknown bytes may be relevant
    # and selected unknown bytes irrelevant. Reverse for the maximum.
    r, u = retained['relevant'], retained['unknown']
    rs, us = selected['relevant'], selected['unknown']
    if r + u == 0:
        return None
    if r == 0:
        # A true relevant denominator might not exist at all. Preserve
        # the conservative interval rather than asserting perfect recall.
        return Fraction(0), Fraction(1)
    return Fraction(rs, r + u - us), Fraction(rs + us, r + us)


def _describe(pair):
    return None if pair is None else gate.describe(pair)


def _case(row, segments, fold):
    retained = dict.fromkeys(LABELS, 0)
    required_count, required_bytes = 0, 0
    for parts in segments.values():
        for seg in parts:
            size = seg['end'] - seg['start']
            retained[seg['label']] += size
            if seg['required']:
                required_count += 1
                required_bytes += size
    unavailable = sum(a['bytes'] is None for a in row['artifact_inventory'])
    arms = {}
    for arm in row['arms']:
        selected = dict.fromkeys(LABELS, 0)
        full = partial = absent = covered_required = 0
        for choice in arm['decisions']:
            for seg in segments[choice['artifact_id']]:
                size = seg['end'] - seg['start']
                covered = _overlap(seg['start'], seg['end'], choice['ranges'])
                require(0 <= covered <= size, 'Invalid exact intersection accounting')
                selected[seg['label']] += covered
                if seg['required']:
                    covered_required += covered
                    if covered == size:
                        full += 1
                    elif covered:
                        partial += 1
                    else:
                        absent += 1
        require(sum(selected.values()) == arm['selected_excerpt_bytes']
                and all(selected[k] <= retained[k] for k in LABELS)
                and full + partial + absent == required_count,
                'Selected-byte or required-passage accounting differs from original context')
        arms[arm['arm']] = {
            'selected_bytes_by_label': selected,
            'selected_bytes': sum(selected.values()),
            'precision_bounds': _describe(_precision(selected)),
            'retained_recall_bounds': _describe(_recall(retained, selected)),
            'required_passages_fully_selected': full,
            'required_passages_partially_selected': partial,
            'required_passages_not_selected': absent,
            'required_bytes_selected': covered_required,
            'all_declared_required_passages_selected': None if required_count == 0 else full == required_count,
        }
    return {'case_id': row['case_id'], 'fold': fold, 'retained_bytes_by_label': retained,
            'unavailable_artifact_count': unavailable, 'required_passages': required_count,
            'required_bytes': required_bytes, 'arms': arms}


def _interval(value):
    if value is None:
        return Fraction(0), Fraction(1)
    return gate.parse(value['lower']), gate.parse(value['upper'])


def _macro(rows, arm, metric):
    pairs = [_interval(row['arms'][arm][metric]) for row in rows]
    return (sum(p[0] for p in pairs) / len(rows), sum(p[1] for p in pairs) / len(rows))


def _paired(rows, primary, metric):
    pairs = []
    for row in rows:
        a = _interval(row['arms']['control'][metric])
        b = _interval(row['arms'][primary][metric])
        pairs.append((b[0] - a[1], b[1] - a[0]))
    return (sum(p[0] for p in pairs) / len(rows), sum(p[1] for p in pairs) / len(rows))


def _fold(rows, primary):
    if not rows:
        return None
    arms = {}
    for arm in ab.ARMS:
        selected = {k: sum(row['arms'][arm]['selected_bytes_by_label'][k] for row in rows) for k in LABELS}
        retained = {k: sum(row['retained_bytes_by_label'][k] for row in rows) for k in LABELS}
        required = [row['arms'][arm]['all_declared_required_passages_selected'] for row in rows]
        arms[arm] = {
            'selected_bytes_by_label': selected,
            'retained_bytes_by_label': retained,
            'pooled_byte_precision_bounds': _describe(_precision(selected)),
            'pooled_retained_byte_recall_bounds': _describe(_recall(retained, selected)),
            'macro_case_precision_bounds': gate.describe(_macro(rows, arm, 'precision_bounds')),
            'macro_case_retained_recall_bounds': gate.describe(_macro(rows, arm, 'retained_recall_bounds')),
            'cases_without_defined_precision': sum(row['arms'][arm]['precision_bounds'] is None for row in rows),
            'cases_without_defined_retained_recall': sum(row['arms'][arm]['retained_recall_bounds'] is None for row in rows),
            'cases_without_declared_required_passages': sum(v is None for v in required),
            'all_required_passages_selected_case_bounds': gate.describe(gate.bounds(required)),
            'required_passages_fully_selected': sum(row['arms'][arm]['required_passages_fully_selected'] for row in rows),
            'required_passages_partially_selected': sum(row['arms'][arm]['required_passages_partially_selected'] for row in rows),
            'required_passages_not_selected': sum(row['arms'][arm]['required_passages_not_selected'] for row in rows),
        }
    return {'unique_cases': len(rows), 'cases_with_unavailable_artifacts': sum(
                row['unavailable_artifact_count'] > 0 for row in rows),
            'unavailable_artifacts': sum(row['unavailable_artifact_count'] for row in rows),
            'arms': arms, 'primary_minus_control': {
                'macro_precision_outer_bounds': gate.describe(_paired(rows, primary, 'precision_bounds')),
                'macro_retained_recall_outer_bounds': gate.describe(_paired(rows, primary, 'retained_recall_bounds'))}}


def _decision(rows, spec):
    holdout = [row for row in rows if row['fold'] == 'holdout']
    require(bool(holdout), 'Holdout cases required for relevance review')
    arm = spec['primary_arm']
    unavailable = Fraction(sum(row['unavailable_artifact_count'] > 0 for row in holdout), len(holdout))
    metrics = {
        'minimum_macro_precision': (_macro(holdout, arm, 'precision_bounds'), 'min_precision_bps', True),
        'minimum_macro_retained_recall': (_macro(holdout, arm, 'retained_recall_bounds'), 'min_recall_bps', True),
        'minimum_required_complete_cases': (gate.bounds(
            row['arms'][arm]['all_declared_required_passages_selected'] for row in holdout),
            'min_required_complete_bps', True),
        'maximum_unavailable_cases': ((unavailable, unavailable), 'max_unavailable_case_bps', False),
    }
    states = {name: gate.threshold(pair, Fraction(spec[key], 10000), minimum)
              for name, (pair, key, minimum) in metrics.items()}
    status = ('criteria_not_met' if 'not_met' in states.values() else
              'additional_evidence_required' if 'unresolved' in states.values() else
              'declared_criteria_met_review_required')
    return states, status


def review(enrollment_spec, evidence_spec, artifacts, plan, plan_pin, contexts,
           labels, labels_pin, thresholds, thresholds_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private relevance review required')
    _criteria(thresholds, thresholds_pin, plan_pin)
    before = evidence.verify(enrollment_spec, evidence_spec, artifacts, plan, plan_pin, contexts, confirmed=True)
    retained = evidence._read(enrollment_spec, evidence_spec, artifacts)
    segments = _labels(enrollment_spec, plan, plan_pin, retained, labels, labels_pin)
    folds = {row['case_id']: row['fold'] for row in enrollment_spec['cases']}
    rows = [_case(row, segments[row['case_id']], folds[row['case_id']]) for row in plan['cases']]
    gates, decision = _decision(rows, thresholds)
    require(evidence.verify(enrollment_spec, evidence_spec, artifacts, plan, plan_pin, contexts,
                            confirmed=True) == before
            and evidence._read(enrollment_spec, evidence_spec, artifacts) == retained
            and ab.digest(labels) == labels_pin and ab.digest(thresholds) == thresholds_pin,
            'Original retained context or independent declarations changed during review')
    body = {
        'format': FORMAT, 'context_plan_sha256': plan_pin, 'context_export_sha256': before['context_export_sha256'],
        'relevance_specification_sha256': labels_pin, 'criteria_sha256': thresholds_pin,
        'primary_arm': thresholds['primary_arm'], 'unique_cases': len(rows),
        'by_fold': {fold: _fold([row for row in rows if row['fold'] == fold], thresholds['primary_arm'])
                    for fold in ('development', 'holdout')},
        'cases': rows, 'holdout_gates': gates, 'decision': decision,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'semantic_relevance_verified': False, 'unretained_evidence_coverage_verified': False,
        'provider_transmission_verified': False, 'business_outcomes_verified': False,
        'execution_authorized': False,
        'interpretation': 'Independent reviewer IDs and relevance labels are declared, not authenticated. '
                          'Byte-weighted retained-pool precision and recall are not retrieval ranking metrics '
                          'or semantic coverage. Unknown labels are bounded; undefined case rates contribute '
                          'a conservative zero-to-one interval. Paired differences are outer bounds, not '
                          'sharp shared-label bounds or confidence intervals. Unavailable evidence is separate.',
    }
    result = {**body, 'relevance_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _load(path):
    return collector.decode(batch._private_bytes(path, ws.MAX_JSON))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'review'):
        p = sub.add_parser(name)
        for flag in ('enrollment-spec', 'evidence-spec', 'artifacts', 'context-plan', 'contexts'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--context-plan-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'review':
            for flag in ('labels', 'criteria'):
                p.add_argument('--' + flag, type=Path, required=True)
                p.add_argument('--' + flag + '-sha256', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
        else:
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        protected = [a.enrollment_spec, a.evidence_spec, a.artifacts, a.context_plan, a.contexts]
        args = (_load(a.enrollment_spec), _load(a.evidence_spec), a.artifacts,
                _load(a.context_plan), a.context_plan_sha256, a.contexts)
        if a.command == 'template':
            result = template(*args, confirmed=True)
            pin = ab.digest(result)
        else:
            protected.extend((a.labels, a.criteria))
            result = review(*args, _load(a.labels), a.labels_sha256, _load(a.criteria),
                            a.criteria_sha256, confirmed=True)
            pin = result['relevance_review_sha256']
        target = a.output or a.verify_report
        output.disjoint_outputs([target], protected)
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved relevance review differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Relevance review refused; inspect exact retained contexts, partitions and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
