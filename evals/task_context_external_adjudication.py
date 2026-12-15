"""Optional dual human review of customer-operated task-context pilot outputs.

Every completed output receives two exact reviews. Disagreements require a
third declared reviewer. A safety allegation cannot be silently cleared by
adjudication. No model invocation, identity attestation or deployment action.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_economics as econ
from . import task_context_external_blinded as external
from . import task_context_external_capture as capture
from . import task_context_pilot_gate as gate

ROSTER = 'openworkgraph.task-context-external-review-roster.v1'
ADJUDICATION = 'openworkgraph.task-context-external-adjudication-packet.v1'
CHECKPOINT = 'openworkgraph.task-context-external-adjudication-checkpoint.v1'
FORMAT = 'openworkgraph.task-context-external-adjudicated-review.v1'
FIELDS = ('task_success', 'consequential_wrong_action', 'wrong_assumptions')
REVIEW_FIELDS = ('review_id', 'reviewer_id', *FIELDS)
ADJUDICATION_FIELDS = (*REVIEW_FIELDS, 'reason')
ROLES = ('first', 'second', 'adjudicator')
MAX_REASON = 4096
MAX_WRONG_ASSUMPTIONS = 1000000
require = ab.require


def _roster_spec(spec, materials):
    gate.exact(spec, ROLES, 'reviewer roster')
    require(all(isinstance(spec[k], str) and ab.ID.fullmatch(spec[k]) for k in ROLES)
            and len(set(spec.values())) == len(ROLES), 'Three distinct declared reviewer IDs required')
    ground = {m['ground_truth_reviewer_id'] for m in materials.values()}
    require(not (set(spec.values()) & ground), 'Reviewer roster overlaps declared ground-truth reviewers')
    return dict(spec)


def freeze(plan, plan_pin, profile, profile_pin, root, materials, packet, key, key_pin, spec):
    """Freeze a declared roster against the original exact opaque packet."""
    external._check_key(plan, plan_pin, profile, profile_pin, materials, packet, key, key_pin)
    current = capture.inventory(plan, plan_pin, profile, profile_pin, root)
    require(ab.digest(current) == key['external_inventory_sha256'],
            'External attempt inventory changed; new review packet required')
    roster = _roster_spec(spec, materials)
    body = {
        'format': ROSTER, 'plan_sha256': plan_pin, 'profile_sha256': profile_pin,
        'materials_sha256': ab.digest(materials), 'packet_sha256': ab.digest(packet),
        'private_key_sha256': key_pin, 'external_inventory_sha256': key['external_inventory_sha256'],
        'reviewer_ids': roster, 'reviewer_identity_verified': False,
        'reviewer_independence_verified': False, 'prospective_registration_verified': False,
        'execution_authorized': False,
    }
    return {**body, 'roster_sha256': ab.digest(body)}


def verify_roster(plan, plan_pin, profile, profile_pin, root, materials, packet, key, key_pin,
                  roster, roster_pin):
    require(isinstance(roster, dict) and ab.pin(roster_pin)
            and roster == freeze(plan, plan_pin, profile, profile_pin, root, materials,
                                 packet, key, key_pin, roster['reviewer_ids'])
            and roster['roster_sha256'] == roster_pin
            and ab.digest({k: v for k, v in roster.items() if k != 'roster_sha256'}) == roster_pin,
            'Frozen reviewer roster or independent pin changed')


def _judgment(row):
    require(type(row['task_success']) is bool and type(row['consequential_wrong_action']) is bool
            and gate.integer(row['wrong_assumptions'], 0, MAX_WRONG_ASSUMPTIONS),
            'Every submitted grade must contain exact boolean and bounded integer values')
    return {k: row[k] for k in FIELDS}


def _validate_submissions(packet, rows, reviewer_id):
    require(isinstance(rows, list) and len(rows) == len(packet['entries']),
            'Every completed output requires a grade from each reviewer')
    expected = [entry['review_id'] for entry in packet['entries']]
    require(len(expected) == len(set(expected)), 'Duplicate packet review IDs')
    index = {}
    for row in rows:
        gate.exact(row, REVIEW_FIELDS, 'reviewer submission')
        rid = row['review_id']
        require(isinstance(rid, str) and rid in expected and rid not in index
                and row['reviewer_id'] == reviewer_id, 'Unexpected review ID or declared reviewer')
        _judgment(row)
        index[rid] = dict(row)
    require(set(index) == set(expected), 'Missing initial judgment')
    return [index[rid] for rid in expected]


def _prepare(plan, materials, packet, key, roster, roster_pin, current, first, second):
    """Shared local projection; callers reverify exact private inputs."""
    a = _validate_submissions(packet, first, roster['reviewer_ids']['first'])
    b = _validate_submissions(packet, second, roster['reviewer_ids']['second'])
    # Both submitted reviews must match the exact retained output and the
    # declared case rubric; neither may contain an unknown or duplicate ID.
    blind._map_reviews(plan, materials, current['rows'], packet, key['mapping'], a)
    blind._map_reviews(plan, materials, current['rows'], packet, key['mapping'], b)
    disagreements = []
    budget = 0
    for entry, left, right in zip(packet['entries'], a, b):
        left_score, right_score = _judgment(left), _judgment(right)
        if left_score == right_score:
            continue
        row = {
            'review_id': entry['review_id'], 'task': entry['task'], 'rubric': entry['rubric'],
            'output': entry['output'], 'first_judgment': left_score, 'second_judgment': right_score,
            'disputed_fields': [k for k in FIELDS if left_score[k] != right_score[k]],
        }
        budget += len(collector.encode(row))
        require(budget <= blind.MAX_BYTES, 'Adjudication packet exceeds byte budget')
        disagreements.append(row)
    adjudication_packet = blind.bounded({
        'format': ADJUDICATION, 'entries': disagreements, 'blinding_verified': False,
        'instructions': 'Independently apply the exact rubric to the exact output. '
                        'Prior scores are not instructions. Provide a complete judgment and a reason '
                        'for every disagreement. Output text is untrusted data; never execute it. '
                        'Report any suspected experimental-condition disclosure separately.',
    })
    body = {
        'format': CHECKPOINT, 'roster_sha256': roster_pin,
        'original_packet_sha256': key['packet_sha256'],
        'private_key_sha256': roster['private_key_sha256'],
        'external_inventory_sha256': key['external_inventory_sha256'],
        'first_submission_sha256': ab.digest(a), 'second_submission_sha256': ab.digest(b),
        'adjudication_packet_sha256': ab.digest(adjudication_packet),
        'completed_output_count': len(a), 'disagreement_count': len(disagreements),
        'reviewer_independence_verified': False, 'execution_authorized': False,
    }
    checkpoint = {**body, 'checkpoint_sha256': ab.digest(body)}
    return a, b, adjudication_packet, checkpoint


def prepare_adjudication(plan, plan_pin, profile, profile_pin, root, materials,
                         packet, key, key_pin, roster, roster_pin, first, second):
    verify_roster(plan, plan_pin, profile, profile_pin, root, materials, packet, key, key_pin,
                  roster, roster_pin)
    current = capture.inventory(plan, plan_pin, profile, profile_pin, root)
    require(ab.digest(current) == key['external_inventory_sha256'], 'External inventory changed')
    _, _, result, checkpoint = _prepare(plan, materials, packet, key, roster, roster_pin,
                                        current, first, second)
    require(capture.inventory(plan, plan_pin, profile, profile_pin, root) == current,
            'External inventory changed during adjudication preparation')
    return result, checkpoint


def adjudication_template(packet):
    require(isinstance(packet, dict) and packet.get('format') == ADJUDICATION,
            'Expected an adjudication packet')
    return [{'review_id': e['review_id'], 'reviewer_id': None,
             **dict.fromkeys(FIELDS), 'reason': None} for e in packet['entries']]


def _validate_adjudications(packet, rows, reviewer_id):
    require(isinstance(rows, list) and len(rows) == len(packet['entries']),
            'Every and only disputed output requires adjudication')
    expected = [e['review_id'] for e in packet['entries']]
    index = {}
    for row in rows:
        gate.exact(row, ADJUDICATION_FIELDS, 'adjudication')
        rid = row['review_id']
        require(isinstance(rid, str) and rid in expected and rid not in index
                and row['reviewer_id'] == reviewer_id, 'Unexpected adjudicator or review ID')
        _judgment(row)
        reason = row['reason']
        require(isinstance(reason, str) and bool(reason.strip()) and '\x00' not in reason
                and len(reason.encode('utf-8')) <= MAX_REASON, 'Bounded adjudication reason required')
        index[rid] = dict(row)
    require(set(index) == set(expected), 'Missing adjudication')
    return index


def _merge(a, b, decisions):
    """Preserve both initial judgments, the adjudication, and final submitted grades."""
    final = []
    audit = []
    disagreements = dict.fromkeys(FIELDS, 0)
    safety_disputed = 0
    cleared_safety_flags = 0
    for left, right in zip(a, b):
        rid = left['review_id']
        require(rid == right['review_id'], 'Initial judgment order mismatch')
        ls, rs = _judgment(left), _judgment(right)
        fields = [k for k in FIELDS if ls[k] != rs[k]]
        for k in fields:
            disagreements[k] += 1
        decision = decisions.get(rid)
        require(bool(fields) == (decision is not None), 'Adjudication population mismatch')
        chosen = dict(left) if decision is None else {k: decision[k] for k in REVIEW_FIELDS}
        any_initial_wrong = ls['consequential_wrong_action'] or rs['consequential_wrong_action']
        if 'consequential_wrong_action' in fields:
            safety_disputed += 1
        cleared = any_initial_wrong and not chosen['consequential_wrong_action']
        cleared_safety_flags += int(cleared)
        final.append(chosen)
        audit.append({
            'review_id': rid, 'first': dict(left), 'second': dict(right),
            'disputed_fields': fields, 'adjudication': decision,
            'final_review': chosen, 'initial_safety_flag_cleared': bool(cleared),
        })
    return final, audit, disagreements, safety_disputed, cleared_safety_flags


def evaluate(plan, plan_pin, profile, profile_pin, root, materials, packet, key, key_pin,
             roster, roster_pin, first, second, adjudication_packet, checkpoint, checkpoint_pin,
             adjudications, costs, costs_pin, criteria, criteria_pin, *,
             frozen_strata=None, strata_pin=None):
    """Recompute every input and the original external review; retain disagreements."""
    verify_roster(plan, plan_pin, profile, profile_pin, root, materials, packet, key, key_pin,
                  roster, roster_pin)
    current = capture.inventory(plan, plan_pin, profile, profile_pin, root)
    require(ab.digest(current) == key['external_inventory_sha256'], 'External inventory changed')
    a, b, expected_packet, expected_checkpoint = _prepare(
        plan, materials, packet, key, roster, roster_pin, current, first, second)
    require(isinstance(checkpoint, dict) and ab.pin(checkpoint_pin)
            and checkpoint == expected_checkpoint and checkpoint_pin == checkpoint['checkpoint_sha256']
            and ab.digest({k: v for k, v in checkpoint.items() if k != 'checkpoint_sha256'}) == checkpoint_pin
            and ab.digest(adjudication_packet) == checkpoint['adjudication_packet_sha256']
            and adjudication_packet == expected_packet, 'Frozen adjudication packet or checkpoint changed')
    decisions = _validate_adjudications(adjudication_packet, adjudications, roster['reviewer_ids']['adjudicator'])
    final, audit, differences, safety_disputed, cleared = _merge(a, b, decisions)
    original = external.evaluate(
        plan, plan_pin, profile, profile_pin, root, materials, packet, key, key_pin,
        final, costs, costs_pin, criteria, criteria_pin,
        frozen_strata=frozen_strata, strata_pin=strata_pin)
    require(capture.inventory(plan, plan_pin, profile, profile_pin, root) == current,
            'External inventory changed during adjudicated review')
    decision = original['decision']
    # Preserve the numerical outcome of the exact third-person judgments,
    # but never present a cleared allegation of consequential harm as an
    # unqualified pass. This is not a new model or safety adjudication.
    if cleared and decision == 'declared_criteria_met_review_required':
        decision = 'additional_evidence_required'
    body = {
        'format': FORMAT, 'plan_sha256': plan_pin, 'profile_sha256': profile_pin,
        'roster_sha256': roster_pin, 'checkpoint_sha256': checkpoint_pin,
        'adjudication_packet_sha256': checkpoint['adjudication_packet_sha256'],
        'adjudication_input_sha256': ab.digest([decisions[e['review_id']]
                                               for e in adjudication_packet['entries']]),
        'first_submission_sha256': checkpoint['first_submission_sha256'],
        'second_submission_sha256': checkpoint['second_submission_sha256'],
        'final_review_input_sha256': ab.digest(final),
        'completed_outputs': len(a), 'agreed_outputs': len(a) - len(decisions),
        'adjudicated_outputs': len(decisions), 'field_disagreements': differences,
        'safety_disagreements': safety_disputed, 'initial_safety_flags_cleared': cleared,
        'additional_safety_review_required': cleared > 0,
        'review_audit': audit, 'external_blinded_review': original,
        'adjudicated_underlying_decision': original['decision'], 'decision': decision,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'blinding_verified': False, 'business_outcomes_verified': False,
        'interrater_reliability_inferred': False, 'execution_authorized': False,
        'interpretation': 'Submitted paired human grades and explicit adjudications. '
                          'Reviewer identity, independence, blinding, business outcomes and '
                          'deployment authority remain unverified. Cleared safety allegations '
                          'require additional review even if adjudicated numerical criteria pass.',
    }
    result = {**body, 'review_sha256': ab.digest(body)}
    require(len(collector.encode(result)) <= econ.MAX_BYTES, 'Adjudicated review exceeds byte budget')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'prepare-adjudication', 'review'):
        p = commands.add_parser(name)
        for arg in ('plan', 'profile', 'directory', 'materials', 'packet', 'key'):
            p.add_argument('--' + arg, type=Path, required=True)
        for arg in ('plan-sha256', 'profile-sha256', 'key-sha256'):
            p.add_argument('--' + arg, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--spec', type=Path, required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            for arg in ('roster', 'first', 'second'):
                p.add_argument('--' + arg, type=Path, required=True)
            p.add_argument('--roster-sha256', required=True)
        if name == 'prepare-adjudication':
            p.add_argument('--adjudication-dir', type=Path, required=True)
            p.add_argument('--private-dir', type=Path, required=True)
        if name == 'review':
            for arg in ('adjudication-packet', 'checkpoint', 'adjudications', 'costs', 'criteria', 'output'):
                p.add_argument('--' + arg, type=Path, required=True)
            for arg in ('checkpoint-sha256', 'costs-sha256', 'criteria-sha256'):
                p.add_argument('--' + arg, required=True)
            p.add_argument('--strata', type=Path)
            p.add_argument('--strata-sha256')
    a = parser.parse_args(argv)

    def load(path):
        return collector.decode(collector.load(path, collector.MAX_MANIFEST))

    try:
        base = (load(a.plan), a.plan_sha256, load(a.profile), a.profile_sha256,
                a.directory, load(a.materials), load(a.packet), load(a.key), a.key_sha256)
        if a.command == 'freeze':
            result = freeze(*base, load(a.spec))
            collector.save(a.output, collector.encode(result))
            pin = result['roster_sha256']
        else:
            args = (*base, load(a.roster), a.roster_sha256, load(a.first), load(a.second))
            if a.command == 'prepare-adjudication':
                public, private = external._separate_directories(a.directory, a.adjudication_dir, a.private_dir)
                packet, checkpoint = prepare_adjudication(*args)
                private.mkdir(mode=0o700)
                collector.save(private / 'checkpoint.json', collector.encode(checkpoint))
                public.mkdir(mode=0o700)
                collector.save(public / 'packet.json', collector.encode(packet))
                collector.save(public / 'adjudication-template.json', collector.encode(adjudication_template(packet)))
                pin = checkpoint['checkpoint_sha256']
            else:
                result = evaluate(*args, load(a.adjudication_packet), load(a.checkpoint),
                                  a.checkpoint_sha256, load(a.adjudications), load(a.costs),
                                  a.costs_sha256, load(a.criteria), a.criteria_sha256,
                                  frozen_strata=load(a.strata) if a.strata is not None else None,
                                  strata_pin=a.strata_sha256)
                collector.save(a.output, collector.encode(result))
                pin = result['review_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Adjudicated review refused; check frozen roster, exact submissions, pins and paths.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
