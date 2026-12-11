"""Two independent declared relevance reviews on a common frozen partition.

The complete original submissions remain independently pinned. Every disputed
label or required flag needs an explicit third-person decision. Clearing a
required-passage allegation cannot silently result in favorable acceptance.
This is private retained-evidence review, not identity or blinding attestation.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_context_evidence as evidence
from . import task_context_pilot_gate as gate
from . import task_context_pilot_relevance as relevance
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-relevance-adjudication-spec.v1'
PLAN = 'openworkgraph.task-context-relevance-adjudication-plan.v1'
PACKET = 'openworkgraph.task-context-relevance-disputes.v1'
DECISIONS = 'openworkgraph.task-context-relevance-adjudicator-decisions.v1'
FORMAT = 'openworkgraph.task-context-relevance-adjudication-review.v1'
require = ab.require


def specification(partition, first_reviewer, second_reviewer, adjudicator):
    """The partition is the original relevance template with null reviewer IDs."""
    return {'format': SPEC, 'partition': partition,
            'reviewers': {'first': first_reviewer, 'second': second_reviewer,
                          'adjudicator': adjudicator}}


def _context(args):
    enrollment_spec, evidence_spec, artifacts, plan, plan_pin, contexts = args
    receipt = evidence.verify(*args, confirmed=True)
    retained = evidence._read(enrollment_spec, evidence_spec, artifacts)
    return receipt, retained


def _roster(enrollment_spec, value):
    gate.exact(value, ('first', 'second', 'adjudicator'), 'declared relevance reviewer roster')
    ids = list(value.values())
    require(all(isinstance(v, str) and ab.ID.fullmatch(v) for v in ids)
            and len({v.casefold() for v in ids}) == 3,
            'Declare three case-insensitively distinct reviewer IDs')
    ground_truth = {r['ground_truth_reviewer_id'].casefold() for r in enrollment_spec['cases']}
    require(not ground_truth.intersection(v.casefold() for v in ids),
            'Declared reviewer roster must be separate from ground-truth reviewers')


def _with_reviewer(partition, reviewer):
    return {**partition, 'cases': [{**row, 'reviewer_id': reviewer} for row in partition['cases']]}


def _geometry(labels):
    return [(row['case_id'], [
        (a['artifact_id'], a['content_sha256'], [(s['start'], s['end']) for s in a['segments']])
        for a in row['artifacts']]) for row in labels['cases']]


def _freeze(args, spec, retained, receipt):
    enrollment_spec, _, _, plan, plan_pin, _ = args
    gate.exact(spec, ('format', 'partition', 'reviewers'), 'relevance adjudication specification')
    require(spec['format'] == SPEC, 'Invalid relevance adjudication format')
    roster, partition = spec['reviewers'], spec['partition']
    _roster(enrollment_spec, roster)
    require(isinstance(partition, dict) and isinstance(partition.get('cases'), list),
            'Expected common retained passage partition')
    # Reuse the full original relevance validator for UTF-8 geometry,
    # exact population and independent retained content fingerprints.
    candidate = _with_reviewer(partition, roster['first'])
    relevance._labels(enrollment_spec, plan, plan_pin, retained, candidate, ab.digest(candidate))
    require(all(row['reviewer_id'] is None for row in partition['cases'])
            and all(s['label'] == 'unknown' and s['required'] is False
                    for row in partition['cases'] for a in row['artifacts'] for s in a['segments']),
            'Common partition must be unlabeled; reviewer judgments remain separate')
    body = {
        'format': PLAN, 'context_plan_sha256': plan_pin,
        'context_export_sha256': receipt['context_export_sha256'],
        'specification': spec, 'partition_sha256': ab.digest(partition),
        'segment_count': sum(len(a['segments']) for r in partition['cases'] for a in r['artifacts']),
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'prospective_registration_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'adjudication_plan_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def freeze(args, spec, *, confirmed=False):
    require(confirmed is True, 'Explicit private common partition approval required')
    receipt, retained = _context(args)
    result = _freeze(args, spec, retained, receipt)
    require(_context(args) == (receipt, retained), 'Retained context changed during freeze')
    return result


def _verify(args, plan, pin):
    require(isinstance(plan, dict) and ab.pin(pin) and plan.get('adjudication_plan_sha256') == pin
            and ab.digest({k: v for k, v in plan.items() if k != 'adjudication_plan_sha256'}) == pin,
            'Adjudication plan or independent digest changed')
    receipt, retained = _context(args)
    require(ws.same_json(_freeze(args, plan['specification'], retained, receipt), plan),
            'Adjudication plan no longer reproduces from original context')
    return receipt, retained


def reviewer_template(args, plan, pin, role, *, confirmed=False):
    require(confirmed is True and role in ('first', 'second'), 'Explicit reviewer role required')
    _verify(args, plan, pin)
    result = _with_reviewer(plan['specification']['partition'], plan['specification']['reviewers'][role])
    ws.json_bytes(result)
    return result


def _submission(args, plan, retained, value, pin, role):
    enrollment_spec, _, _, original, original_pin, _ = args
    relevance._labels(enrollment_spec, original, original_pin, retained, value, pin)
    reviewer = plan['specification']['reviewers'][role]
    require(all(r['reviewer_id'] == reviewer for r in value['cases'])
            and _geometry(value) == _geometry(plan['specification']['partition']),
            'Submission reviewer or exact common partition changed')


def _judgment(segment):
    return {'label': segment['label'], 'required': segment['required']}


def _aligned(first, second):
    for left, right in zip(first['cases'], second['cases']):
        for a, b in zip(left['artifacts'], right['artifacts']):
            for x, y in zip(a['segments'], b['segments']):
                yield left['case_id'], a['artifact_id'], x, y


def _disputes(plan, pin, first, first_pin, second, second_pin):
    entries = []
    counts = {'agree': 0, 'disagree': 0, 'label_disagreements': 0, 'required_disagreements': 0,
              'disputed_required_allegations': 0}
    for cid, aid, x, y in _aligned(first, second):
        a, b = _judgment(x), _judgment(y)
        if a == b:
            counts['agree'] += 1
            continue
        counts['disagree'] += 1
        counts['label_disagreements'] += int(a['label'] != b['label'])
        counts['required_disagreements'] += int(a['required'] != b['required'])
        counts['disputed_required_allegations'] += int(a['required'] or b['required'])
        location = {'case_id': cid, 'artifact_id': aid, 'start': x['start'], 'end': x['end']}
        dispute_id = ab.digest({'adjudication_plan_sha256': pin, **location})
        entries.append({'dispute_id': dispute_id, **location, 'first': a, 'second': b})
    require(counts['agree'] + counts['disagree'] == plan['segment_count'],
            'Incomplete aligned reviewer population')
    body = {'format': PACKET, 'adjudication_plan_sha256': pin,
            'first_submission_sha256': first_pin, 'second_submission_sha256': second_pin,
            'counts': counts, 'entries': entries,
            'reviewer_identity_verified': False, 'blinding_verified': False,
            'execution_authorized': False}
    result = {**body, 'dispute_packet_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def prepare_disputes(args, plan, pin, first, first_pin, second, second_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private comparison of original submissions required')
    receipt, retained = _verify(args, plan, pin)
    _submission(args, plan, retained, first, first_pin, 'first')
    _submission(args, plan, retained, second, second_pin, 'second')
    result = _disputes(plan, pin, first, first_pin, second, second_pin)
    require(_verify(args, plan, pin) == (receipt, retained)
            and ab.digest(first) == first_pin and ab.digest(second) == second_pin,
            'Original retained context or submissions changed during comparison')
    return result


def decision_template(plan, pin, packet, packet_pin):
    require(ab.pin(pin) and ab.pin(packet_pin)
            and packet['adjudication_plan_sha256'] == pin
            and packet['dispute_packet_sha256'] == packet_pin
            and ab.digest({k: v for k, v in packet.items() if k != 'dispute_packet_sha256'}) == packet_pin,
            'Exact independently retained dispute packet required')
    return {'format': DECISIONS, 'dispute_packet_sha256': packet_pin,
            'adjudicator_id': plan['specification']['reviewers']['adjudicator'],
            'entries': [{'dispute_id': e['dispute_id'], 'label': None,
                         'required': None, 'reason': None} for e in packet['entries']]}


def _decisions(plan, packet, packet_pin, decisions, decisions_pin):
    gate.exact(decisions, ('format', 'dispute_packet_sha256', 'adjudicator_id', 'entries'),
               'adjudicator decisions')
    require(ab.pin(decisions_pin) and ab.digest(decisions) == decisions_pin
            and decisions['format'] == DECISIONS
            and decisions['dispute_packet_sha256'] == packet_pin
            and decisions['adjudicator_id'] == plan['specification']['reviewers']['adjudicator'],
            'Adjudicator identity, packet or independent decisions digest changed')
    rows = decisions['entries']
    require(isinstance(rows, list) and len(rows) == len(packet['entries']),
            'Resolve every original dispute explicitly')
    indexed, cleared = {}, []
    for expected, row in zip(packet['entries'], rows):
        gate.exact(row, ('dispute_id', 'label', 'required', 'reason'), 'adjudicator decision')
        require(row['dispute_id'] == expected['dispute_id'] and row['label'] in relevance.LABELS
                and type(row['required']) is bool
                and (not row['required'] or row['label'] == 'relevant'),
                'Invalid or missing exact dispute judgment')
        reason = row['reason']
        require(isinstance(reason, str) and bool(reason.strip()) and '\x00' not in reason
                and len(reason.encode('utf-8')) <= 2048, 'Explicit bounded adjudication reason required')
        key = (expected['case_id'], expected['artifact_id'], expected['start'], expected['end'])
        indexed[key] = _judgment(row)
        if (expected['first']['required'] or expected['second']['required']) and not row['required']:
            cleared.append(expected['dispute_id'])
    return indexed, cleared


def _merge(plan, first, second, resolutions):
    resolved = {}
    for cid, aid, x, y in _aligned(first, second):
        key = (cid, aid, x['start'], x['end'])
        a, b = _judgment(x), _judgment(y)
        judgment = a if a == b else resolutions[key]
        resolved[key] = {'start': x['start'], 'end': x['end'], **judgment}
    partition = plan['specification']['partition']
    reviewer = plan['specification']['reviewers']['adjudicator']
    rows = []
    for row in partition['cases']:
        cid = row['case_id']
        artifacts = []
        for artifact in row['artifacts']:
            aid = artifact['artifact_id']
            segments = [resolved[(cid, aid, s['start'], s['end'])] for s in artifact['segments']]
            artifacts.append({**artifact, 'segments': segments})
        rows.append({**row, 'reviewer_id': reviewer, 'artifacts': artifacts})
    return {**partition, 'cases': rows}


def review(args, plan, pin, first, first_pin, second, second_pin, packet, packet_pin,
           decisions, decisions_pin, thresholds, thresholds_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private adjudicated relevance review required')
    expected = prepare_disputes(args, plan, pin, first, first_pin, second, second_pin, confirmed=True)
    require(ab.pin(packet_pin) and expected['dispute_packet_sha256'] == packet_pin
            and ws.same_json(expected, packet), 'Dispute packet differs from exact original submissions')
    indexed, cleared = _decisions(plan, packet, packet_pin, decisions, decisions_pin)
    final = _merge(plan, first, second, indexed)
    final_pin = ab.digest(final)
    original = relevance.review(*args, final, final_pin, thresholds, thresholds_pin, confirmed=True)
    require(prepare_disputes(args, plan, pin, first, first_pin, second, second_pin, confirmed=True)
            == expected and ab.digest(decisions) == decisions_pin,
            'Original adjudication inputs changed during review')
    decision = original['decision']
    if cleared and decision == 'declared_criteria_met_review_required':
        decision = 'additional_evidence_required'
    body = {
        'format': FORMAT, 'adjudication_plan_sha256': pin,
        'context_plan_sha256': args[4], 'dispute_packet_sha256': packet_pin,
        'first_submission_sha256': first_pin, 'second_submission_sha256': second_pin,
        'adjudicator_decisions_sha256': decisions_pin, 'final_labels_sha256': final_pin,
        'agreement_counts': packet['counts'], 'cleared_required_allegation_count': len(cleared),
        'cleared_required_dispute_ids': cleared,
        'original_relevance_review': original, 'original_decision': original['decision'],
        'decision': decision, 'additional_required_allegation_review_needed': bool(cleared),
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'blinding_verified': False, 'semantic_relevance_verified': False,
        'execution_authorized': False,
        'interpretation': 'Original agreeing labels are preserved; exact disagreements are adjudicated. '
                          'Final label artifact is attributed to the declared adjudicator for the '
                          'original validator, not a claim that the adjudicator independently labeled all passages. '
                          'Cleared required-passage allegations remain visible and cannot yield a favorable result.',
    }
    result = {**body, 'adjudicated_relevance_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result, final


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'reviewer-template', 'prepare-disputes', 'review'):
        p = sub.add_parser(name)
        for flag in ('enrollment-spec', 'evidence-spec', 'artifacts', 'context-plan', 'contexts'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--context-plan-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--output', type=Path, required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
        else:
            p.add_argument('--adjudication-plan', type=Path, required=True)
            p.add_argument('--adjudication-plan-sha256', required=True)
        if name == 'reviewer-template':
            p.add_argument('--role', choices=('first', 'second'), required=True)
        if name in ('prepare-disputes', 'review'):
            for flag in ('first', 'second'):
                p.add_argument('--' + flag, type=Path, required=True)
                p.add_argument('--' + flag + '-sha256', required=True)
        if name == 'prepare-disputes':
            p.add_argument('--decision-template', type=Path, required=True)
        if name == 'review':
            for flag in ('packet', 'decisions', 'criteria'):
                p.add_argument('--' + flag, type=Path, required=True)
                p.add_argument('--' + flag + '-sha256', required=True)
            p.add_argument('--final-labels', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        protected = [a.enrollment_spec, a.evidence_spec, a.artifacts, a.context_plan, a.contexts]
        for field in ('specification', 'adjudication_plan', 'first', 'second', 'packet', 'decisions', 'criteria'):
            if hasattr(a, field):
                protected.append(getattr(a, field))
        targets = [a.output]
        if a.command == 'prepare-disputes':
            targets.append(a.decision_template)
        if a.command == 'review':
            targets.append(a.final_labels)
        for target in targets:
            output.disjoint_outputs([target], protected + [p for p in targets if p != target])
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive artifact')
            ws.private_dir(target.parent)
        require(len(set(targets)) == len(targets), 'Output artifacts must be distinct')
        load = relevance._load
        args = (load(a.enrollment_spec), load(a.evidence_spec), a.artifacts,
                load(a.context_plan), a.context_plan_sha256, a.contexts)
        secondary = None
        if a.command == 'freeze':
            result = freeze(args, load(a.specification), confirmed=True)
            digest = result['adjudication_plan_sha256']
        else:
            plan, pin = load(a.adjudication_plan), a.adjudication_plan_sha256
            if a.command == 'reviewer-template':
                result = reviewer_template(args, plan, pin, a.role, confirmed=True)
                digest = ab.digest(result)
            else:
                base = (args, plan, pin, load(a.first), a.first_sha256, load(a.second), a.second_sha256)
                if a.command == 'prepare-disputes':
                    result = prepare_disputes(*base, confirmed=True)
                    digest = result['dispute_packet_sha256']
                    secondary = decision_template(plan, pin, result, digest)
                else:
                    result, secondary = review(*base, load(a.packet), a.packet_sha256,
                                               load(a.decisions), a.decisions_sha256,
                                               load(a.criteria), a.criteria_sha256, confirmed=True)
                    digest = result['adjudicated_relevance_sha256']
        raw = ws.json_bytes(result)
        other = None if secondary is None else ws.json_bytes(secondary)
        collector.save(a.output, raw)
        if other is not None:
            collector.save(targets[1], other)
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Relevance adjudication refused; inspect exact partition, submissions and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
