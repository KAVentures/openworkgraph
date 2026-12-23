"""Opaque human review and subgroup acceptance for customer-operated AI captures.

This is an offline adapter over external_capture, blinded_review, economics,
and pilot_strata. A local transcript is not authenticated provider evidence.
The review packet excludes experiment labels but its contents may reveal them.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_economics as econ
from . import task_context_external_capture as ext
from . import task_context_pilot_gate as gate
from . import task_context_pilot_strata as strata

KEY = 'openworkgraph.task-context-external-blinded-key.v1'
FORMAT = 'openworkgraph.task-context-external-blinded-review.v1'
KEY_FIELDS = ('format', 'plan_sha256', 'profile_sha256', 'packet_sha256',
              'materials_sha256', 'external_inventory_sha256', 'mapping')
require = ab.require


def prepare(plan, plan_pin, profile, profile_pin, root, materials, *, confirmed=False):
    """Freeze the complete external inventory, including ungraded attempts."""
    require(confirmed is True, 'Explicit review-material inspection required')
    blind.approved_cases(plan, materials)
    current = ext.inventory(plan, plan_pin, profile, profile_pin, root)
    packet, mapping = blind._prepare_entries(
        plan, current['rows'], materials,
        lambda sid: collector.load(Path(root) / sid / 'output.txt', collector.MAX_REPLY),
        allow_empty=True,
    )
    # A study with no completed attempts is still reportable; there is no
    # output to send to a reviewer. Missing attempts are not deleted.
    key = blind.bounded({
        'format': KEY, 'plan_sha256': plan_pin, 'profile_sha256': profile_pin,
        'packet_sha256': ab.digest(packet), 'materials_sha256': ab.digest(materials),
        'external_inventory_sha256': ab.digest(current), 'mapping': mapping,
    })
    require(ext.inventory(plan, plan_pin, profile, profile_pin, root) == current,
            'External inventory changed during packet preparation')
    return packet, key


def _check_key(plan, plan_pin, profile, profile_pin, materials, packet, key, key_pin):
    ext.validate_profile(plan, plan_pin, profile, profile_pin)
    blind.approved_cases(plan, materials)
    gate.exact(key, KEY_FIELDS, 'external blinded private key')
    require(ab.pin(key_pin) and ab.digest(key) == key_pin and key['format'] == KEY
            and key['plan_sha256'] == plan_pin and key['profile_sha256'] == profile_pin
            and key['materials_sha256'] == ab.digest(materials)
            and key['packet_sha256'] == ab.digest(packet)
            and ab.pin(key['external_inventory_sha256']),
            'Frozen external review key, packet or materials changed')
    blind.bounded(packet)
    blind.bounded(key)


def _review_inventory(plan, plan_pin, profile, profile_pin, root, materials,
                      packet, key, key_pin, reviews):
    _check_key(plan, plan_pin, profile, profile_pin, materials, packet, key, key_pin)
    current = ext.inventory(plan, plan_pin, profile, profile_pin, root)
    require(ab.digest(current) == key['external_inventory_sha256'],
            'External inventory changed; new review packet required')
    mapped = blind._map_reviews(plan, materials, current['rows'], packet, key['mapping'], reviews)
    return current, mapped


def evaluate(plan, plan_pin, profile, profile_pin, root, materials,
             packet, key, key_pin, reviews, costs, costs_pin, criteria, criteria_pin,
             *, frozen_strata=None, strata_pin=None):
    """Recompute original external evaluation and optional preregistered strata.

    The blinded key is distinct from the loopback key, even though reviewers
    use the same opaque packet schema. The original external artifact and
    its provenance flags are retained unchanged in the result.
    """
    strata.criteria_check(plan, plan_pin, materials, criteria, criteria_pin)
    require((frozen_strata is None) == (strata_pin is None), 'Supply both strata and independent pin')
    if frozen_strata is not None:
        strata.verify_frozen(plan, plan_pin, materials, criteria, criteria_pin, frozen_strata, strata_pin)
    current, mapped = _review_inventory(plan, plan_pin, profile, profile_pin, root, materials,
                                        packet, key, key_pin, reviews)
    original = ext.evaluate(plan, plan_pin, profile, profile_pin, root, materials, mapped,
                            costs, costs_pin, criteria, criteria_pin)
    # Recheck the full frozen inventory, not merely the completed output
    # hashes. External response usage and receipt changes also matter.
    require(ext.inventory(plan, plan_pin, profile, profile_pin, root) == current
            and original['external_receipt_inventory_sha256'] == ab.digest(current['receipts'])
            and original['receipt_pins'] == {r['slot_id']: r['receipt_sha256'] for r in current['receipts']}
            and original['review_input_sha256'] == ab.digest(mapped)
            and original['review_sha256'] == ab.digest({k: v for k, v in original.items()
                                                       if k != 'review_sha256'}),
            'External evidence changed during blinded evaluation')
    decision = original['decision']
    require(all(original[k] is False for k in (
        'actual_request_transmission_verified', 'model_identity_verified',
        'execution_order_verified', 'reviewer_independence_verified',
        'blinding_verified', 'billing_verified', 'execution_authorized',
        'transport_attested', 'model_invoked_by_importer')),
        'Unexpected external provenance assertion')
    subgroup_report = None
    if frozen_strata is not None:
        subgroup_report = strata._project_decision(plan_pin, criteria, criteria_pin,
                                                   frozen_strata, strata_pin,
                                                   original['review_sha256'], decision)
    body = {
        'format': FORMAT, 'plan_sha256': plan_pin, 'profile_sha256': profile_pin,
        'criteria_sha256': criteria_pin, 'private_key_sha256': key_pin,
        'blinded_packet_sha256': key['packet_sha256'],
        'external_inventory_sha256': key['external_inventory_sha256'],
        'opaque_reviews_sha256': ab.digest(reviews),
        'completed_output_count': len(mapped),
        'planned_attempt_count': len(plan['slots']),
        'no_completed_outputs': not bool(mapped),
        'external_review': original, 'stratification': subgroup_report,
        'decision': decision['decision'] if subgroup_report is None else subgroup_report['decision'],
        'stratification_performed': subgroup_report is not None,
        'model_invoked_by_reviewer': False, 'transport_attested': False,
        'blinding_verified': False, 'reviewer_independence_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Opaque review of operator-supplied external artifacts; '
                          'provider transmission, blinding, independent judgment, '
                          'business outcomes and rollout authority are not verified.',
    }
    result = {**body, 'review_sha256': ab.digest(body)}
    require(len(collector.encode(result)) <= econ.MAX_BYTES, 'Combined external review exceeds byte budget')
    return result


def _separate_directories(root, review_dir, private_dir):
    """Check that outputs are distinct new directories outside attempt custody."""
    original = [Path(p) for p in (review_dir, private_dir)]
    require(all(not p.exists() and not p.is_symlink() for p in original),
            'Use new review and private directories')
    root = Path(root).resolve()
    public, private = [p.resolve() for p in original]
    paths = (root, public, private)
    require(all(a != b and a not in b.parents
                for a in paths for b in paths if a is not b),
            'Attempt, review and private directories must be disjoint and nonnested')
    require(public.parent.is_dir() and private.parent.is_dir(), 'Output parent directory missing')
    return public, private


def write_packet(plan, plan_pin, profile, profile_pin, root, materials,
                 review_dir, private_dir, *, confirmed=False):
    public, private = _separate_directories(root, review_dir, private_dir)
    packet, key = prepare(plan, plan_pin, profile, profile_pin, root, materials, confirmed=confirmed)
    # These are exclusive local writes, not an atomic two-directory
    # transaction. On interruption, preserve partial custody and use new paths.
    private.mkdir(mode=0o700)
    collector.save(private / 'key.json', collector.encode(key))
    public.mkdir(mode=0o700)
    collector.save(public / 'packet.json', collector.encode(packet))
    collector.save(public / 'review-template.json', collector.encode(blind.template(packet)))
    return ab.digest(key)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare', 'review'):
        p = commands.add_parser(name)
        for arg in ('plan', 'profile', 'directory', 'materials'):
            p.add_argument('--' + arg, type=Path, required=True)
        for arg in ('plan-sha256', 'profile-sha256'):
            p.add_argument('--' + arg, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'prepare':
            p.add_argument('--review-dir', type=Path, required=True)
            p.add_argument('--private-dir', type=Path, required=True)
        else:
            for arg in ('packet', 'key', 'reviews', 'costs', 'criteria', 'output'):
                p.add_argument('--' + arg, type=Path, required=True)
            for arg in ('key-sha256', 'costs-sha256', 'criteria-sha256'):
                p.add_argument('--' + arg, required=True)
            p.add_argument('--strata', type=Path)
            p.add_argument('--strata-sha256')
    a = parser.parse_args(argv)

    def load(path):
        return collector.decode(collector.load(path, collector.MAX_MANIFEST))

    try:
        base = (load(a.plan), a.plan_sha256, load(a.profile), a.profile_sha256,
                a.directory, load(a.materials))
        if a.command == 'prepare':
            pin = write_packet(*base, a.review_dir, a.private_dir, confirmed=a.confirm_local)
        else:
            result = evaluate(*base, load(a.packet), load(a.key), a.key_sha256,
                              load(a.reviews), load(a.costs), a.costs_sha256,
                              load(a.criteria), a.criteria_sha256,
                              frozen_strata=load(a.strata) if a.strata is not None else None,
                              strata_pin=a.strata_sha256)
            collector.save(a.output, collector.encode(result))
            pin = result['review_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'External blinded review refused; check exact pins, private artifacts and paths.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
