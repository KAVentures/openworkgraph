"""Workspace-bound operator review session for customer-operated AI pilots.

Reuses the existing exact external artifact, blinded review, adjudication,
cost and subgroup gates. No provider invocation, business action, or
assertion that a human identity, source outcome or actual model was verified.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_economics as econ
from . import task_context_external_adjudication as adjudication
from . import task_context_external_blinded as external
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as workspace

SESSION = 'openworkgraph.task-context-workspace-review-session.v1'
RESULT = 'openworkgraph.task-context-workspace-review-result.v1'
MODES = ('single', 'dual')
require = ab.require


def context(root, workspace_pin):
    manifest, artifacts, _ = workspace.open_workspace(root, workspace_pin)
    plan, profile = artifacts['plan'], artifacts['profile']
    base = (plan, manifest['plan_sha256'], profile, manifest['profile_sha256'],
            Path(root) / 'runs', artifacts['materials'])
    return manifest, artifacts, base


def review_options(artifacts, manifest):
    # A workspace with predeclared strata cannot silently switch to a
    # pooled-only analysis at the operator review stage.
    return {'frozen_strata': artifacts.get('strata'), 'strata_pin': manifest['strata_sha256']}


def _session_body(root, workspace_pin, packet, key, key_pin, mode, roster_spec, allow_incomplete):
    require(mode in MODES and type(allow_incomplete) is bool,
            'Invalid review mode or incomplete-inventory confirmation')
    require((mode == 'dual') == (roster_spec is not None),
            'Dual mode requires a declared roster; single mode does not')
    manifest, artifacts, base = context(root, workspace_pin)
    plan, pp, profile, fp, runs, materials = base
    external._check_key(plan, pp, profile, fp, materials, packet, key, key_pin)
    status = workspace.status(root, workspace_pin)
    require(status['external_inventory_sha256'] == key['external_inventory_sha256'],
            'Review packet differs from the current retained attempt inventory')
    require(allow_incomplete or status['all_slots_have_terminal_receipts'],
            'Incomplete planned inventory; explicitly confirm if proceeding without all terminal receipts')
    roster = adjudication.freeze(*base, packet, key, key_pin, roster_spec) if mode == 'dual' else None
    body = {
        'format': SESSION, 'workspace_sha256': workspace_pin,
        'plan_sha256': manifest['plan_sha256'], 'profile_sha256': manifest['profile_sha256'],
        'criteria_sha256': manifest['criteria_sha256'], 'strata_sha256': manifest['strata_sha256'],
        'review_mode': mode, 'incomplete_inventory_explicitly_allowed': allow_incomplete,
        'all_slots_have_terminal_receipts': status['all_slots_have_terminal_receipts'],
        'planned_attempt_count': status['planned_attempt_count'],
        'dispositions': status['dispositions'], 'status_sha256': status['status_sha256'],
        'external_inventory_sha256': key['external_inventory_sha256'],
        'packet_sha256': key['packet_sha256'], 'private_key_sha256': key_pin,
        'reviewer_roster': roster,
        'provider_transmission_verified': False, 'reviewer_independence_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
    }
    return {**body, 'session_sha256': ab.digest(body)}


def prepare_session(root, workspace_pin, mode, *, roster_spec=None,
                    allow_incomplete=False, confirmed=False):
    """Prepare a fresh opaque packet and immutable private review session."""
    require(confirmed is True, 'Inspect exact task and output materials before preparing review')
    require(mode in MODES and type(allow_incomplete) is bool
            and (mode == 'dual') == (roster_spec is not None), 'Invalid review configuration')
    status = workspace.status(root, workspace_pin)
    require(allow_incomplete or status['all_slots_have_terminal_receipts'],
            'Incomplete planned inventory; explicit confirmation required')
    _, _, base = context(root, workspace_pin)
    packet, key = external.prepare(*base, confirmed=True)
    session = _session_body(root, workspace_pin, packet, key, ab.digest(key),
                            mode, roster_spec, allow_incomplete)
    require(session['status_sha256'] == status['status_sha256'],
            'Retained attempt inventory changed during session preparation')
    return packet, key, session


def verify_session(root, workspace_pin, packet, key, key_pin, session, session_pin):
    require(isinstance(session, dict) and ab.pin(session_pin)
            and session.get('session_sha256') == session_pin
            and ab.digest({k: v for k, v in session.items() if k != 'session_sha256'}) == session_pin,
            'Frozen review session or independent digest changed')
    roster = session['reviewer_roster']
    spec = None if roster is None else roster['reviewer_ids']
    expected = _session_body(root, workspace_pin, packet, key, key_pin, session['review_mode'],
                             spec, session['incomplete_inventory_explicitly_allowed'])
    require(workspace.same_json(expected, session),
            'Review session cannot reproduce against exact workspace and retained attempts')
    return context(root, workspace_pin)


def write_session(root, workspace_pin, mode, review_dir, private_dir, *,
                  roster_spec=None, allow_incomplete=False, confirmed=False):
    public, private = external._separate_directories(root, review_dir, private_dir)
    packet, key, session = prepare_session(root, workspace_pin, mode, roster_spec=roster_spec,
                                            allow_incomplete=allow_incomplete, confirmed=confirmed)
    private.mkdir(mode=0o700)
    collector.save(private / 'key.json', collector.encode(key))
    collector.save(private / 'session.json', collector.encode(session))
    public.mkdir(mode=0o700)
    collector.save(public / 'packet.json', collector.encode(packet))
    collector.save(public / 'review-template.json', collector.encode(blind.template(packet)))
    return session


def prepare_disputes(root, workspace_pin, packet, key, key_pin, session, session_pin,
                     first, second, *, confirmed=False):
    require(confirmed is True, 'Inspect disputed review material before preparation')
    _, _, base = verify_session(root, workspace_pin, packet, key, key_pin, session, session_pin)
    require(session['review_mode'] == 'dual', 'Review session is not dual-review mode')
    roster = session['reviewer_roster']
    result = adjudication.prepare_adjudication(*base, packet, key, key_pin, roster,
                                                roster['roster_sha256'], first, second)
    verify_session(root, workspace_pin, packet, key, key_pin, session, session_pin)
    return result


def _wrap(root, workspace_pin, packet, key, key_pin, session, session_pin, original):
    verify_session(root, workspace_pin, packet, key, key_pin, session, session_pin)
    require(original['execution_authorized'] is False
            and ab.digest({k: v for k, v in original.items()
                           if k != 'review_sha256'}) == original['review_sha256'],
            'Original recomputed review digest changed')
    body = {
        'format': RESULT, 'workspace_sha256': workspace_pin,
        'review_session_sha256': session_pin, 'review_mode': session['review_mode'],
        'plan_sha256': session['plan_sha256'], 'profile_sha256': session['profile_sha256'],
        'criteria_sha256': session['criteria_sha256'], 'strata_sha256': session['strata_sha256'],
        'retained_inventory_sha256': session['external_inventory_sha256'],
        'original_review_sha256': original['review_sha256'], 'original_review': original,
        'all_slots_have_terminal_receipts': session['all_slots_have_terminal_receipts'],
        'dispositions': session['dispositions'],
        'decision': original['decision'],
        'provider_transmission_verified': False, 'reviewer_independence_verified': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Recomputed review of a frozen local workspace and attempt inventory. '
                          'No provider or business outcome attestation or permission to deploy.',
    }
    result = {**body, 'workspace_review_sha256': ab.digest(body)}
    require(len(collector.encode(result)) <= econ.MAX_BYTES, 'Workspace review exceeds byte budget')
    return result


def review_single(root, workspace_pin, packet, key, key_pin, session, session_pin,
                  reviews, costs, costs_pin):
    manifest, artifacts, base = verify_session(root, workspace_pin, packet, key, key_pin,
                                                 session, session_pin)
    require(session['review_mode'] == 'single', 'Cannot bypass dual-review session with single grades')
    original = external.evaluate(*base, packet, key, key_pin, reviews, costs, costs_pin,
                                 artifacts['criteria'], manifest['criteria_sha256'],
                                 **review_options(artifacts, manifest))
    return _wrap(root, workspace_pin, packet, key, key_pin, session, session_pin, original)


def review_dual(root, workspace_pin, packet, key, key_pin, session, session_pin, first, second,
                dispute_packet, checkpoint, checkpoint_pin, decisions, costs, costs_pin):
    manifest, artifacts, base = verify_session(root, workspace_pin, packet, key, key_pin,
                                                 session, session_pin)
    require(session['review_mode'] == 'dual', 'Review session is not dual-review mode')
    roster = session['reviewer_roster']
    original = adjudication.evaluate(
        *base, packet, key, key_pin, roster, roster['roster_sha256'], first, second,
        dispute_packet, checkpoint, checkpoint_pin, decisions, costs, costs_pin,
        artifacts['criteria'], manifest['criteria_sha256'], **review_options(artifacts, manifest))
    return _wrap(root, workspace_pin, packet, key, key_pin, session, session_pin, original)


def verify_saved_report(saved_path, report):
    raw = collector.load(Path(saved_path), econ.MAX_BYTES)
    require(raw == collector.encode(report), 'Saved workspace review differs from exact recomputation')
    return report['workspace_review_sha256']


class OutputTargets:
    """Explicit batch of candidate paths for read-only source boundary checks.

    This is not a filesystem path or a write target. It permits callers that
    traverse independently verified source custody to check several candidate
    paths in one traversal without changing single-path behavior.
    """
    __slots__ = ('_paths',)

    def __init__(self, *paths):
        flat = []
        for path in paths:
            if isinstance(path, OutputTargets):
                flat.extend(path.paths)
            else:
                require(path is not None, 'Explicit candidate path required')
                flat.append(Path(path))
        require(bool(flat), 'Explicit nonempty candidate path population required')
        self._paths = tuple(dict.fromkeys(flat))

    @property
    def paths(self):
        return self._paths


def disjoint_outputs(paths, protected):
    """Prevent accidentally nesting coordinator artifacts in reviewer custody."""
    # Expand only the explicit candidate-path wrapper on the output side.
    # An arbitrary iterable or a wrapper in protected custody is not accepted.
    candidates = []
    for path in paths:
        candidates.extend(path.paths if isinstance(path, OutputTargets) else (path,))
    resolved = [Path(p).resolve() for p in candidates]
    private = [Path(p).resolve() for p in protected]
    require(all(a != b and a not in b.parents and b not in a.parents
                for a in resolved for b in private), 'Review outputs and protected directories must be disjoint')


def save_report(path, root, public_dir, report):
    path = Path(path)
    require(not path.exists() and not path.is_symlink() and path.parent.is_dir(),
            'Use a new exclusive report file')
    disjoint_outputs([path], [root, public_dir])
    collector.save(path, collector.encode(report))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare', 'prepare-disputes', 'review-single', 'review-dual'):
        p = sub.add_parser(name)
        p.add_argument('--workspace', type=Path, required=True)
        p.add_argument('--workspace-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'prepare':
            p.add_argument('--mode', choices=MODES, required=True)
            p.add_argument('--roster-spec', type=Path)
            p.add_argument('--review-dir', type=Path, required=True)
            p.add_argument('--private-dir', type=Path, required=True)
            p.add_argument('--allow-incomplete', action='store_true')
        else:
            p.add_argument('--packet', type=Path, required=True)
            p.add_argument('--key', type=Path, required=True)
            p.add_argument('--key-sha256', required=True)
            p.add_argument('--session', type=Path, required=True)
            p.add_argument('--session-sha256', required=True)
        if name in ('prepare-disputes', 'review-dual'):
            p.add_argument('--first', type=Path, required=True)
            p.add_argument('--second', type=Path, required=True)
        if name == 'prepare-disputes':
            p.add_argument('--dispute-dir', type=Path, required=True)
            p.add_argument('--private-dir', type=Path, required=True)
        if name == 'review-single':
            p.add_argument('--reviews', type=Path, required=True)
        if name == 'review-dual':
            p.add_argument('--dispute-packet', type=Path, required=True)
            p.add_argument('--checkpoint', type=Path, required=True)
            p.add_argument('--checkpoint-sha256', required=True)
            p.add_argument('--decisions', type=Path, required=True)
        if name.startswith('review-'):
            p.add_argument('--costs', type=Path, required=True)
            p.add_argument('--costs-sha256', required=True)
            target = p.add_mutually_exclusive_group(required=True)
            target.add_argument('--output', type=Path)
            target.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    load = workspace.load_json
    try:
        if a.command == 'prepare':
            session = write_session(a.workspace, a.workspace_sha256, a.mode,
                                    a.review_dir, a.private_dir,
                                    roster_spec=load(a.roster_spec) if a.roster_spec else None,
                                    allow_incomplete=a.allow_incomplete, confirmed=True)
            pin = session['session_sha256']
        else:
            # Reviewer and coordinator inputs must not share a directory or
            # be nested. Key and session can be in the same private directory.
            disjoint_outputs([a.packet.parent], [a.key.parent, a.session.parent, a.workspace])
            base = (a.workspace, a.workspace_sha256, load(a.packet), load(a.key), a.key_sha256,
                    load(a.session), a.session_sha256)
            if a.command == 'prepare-disputes':
                public, private = external._separate_directories(a.workspace, a.dispute_dir, a.private_dir)
                disjoint_outputs([public, private], [a.packet.parent, a.key.parent, a.session.parent])
                packet, checkpoint = prepare_disputes(*base, load(a.first), load(a.second), confirmed=True)
                private.mkdir(mode=0o700)
                collector.save(private / 'checkpoint.json', collector.encode(checkpoint))
                public.mkdir(mode=0o700)
                collector.save(public / 'packet.json', collector.encode(packet))
                collector.save(public / 'adjudication-template.json',
                               collector.encode(adjudication.adjudication_template(packet)))
                pin = checkpoint['checkpoint_sha256']
            else:
                costs = load(a.costs)
                if a.command == 'review-single':
                    result = review_single(*base, load(a.reviews), costs, a.costs_sha256)
                else:
                    disjoint_outputs([a.dispute_packet.parent], [a.checkpoint.parent, a.workspace,
                                                               a.key.parent, a.session.parent])
                    result = review_dual(*base, load(a.first), load(a.second), load(a.dispute_packet),
                                         load(a.checkpoint), a.checkpoint_sha256,
                                         load(a.decisions), costs, a.costs_sha256)
                if a.verify_report:
                    pin = verify_saved_report(a.verify_report, result)
                else:
                    if a.command == 'review-dual':
                        disjoint_outputs([a.output], [a.dispute_packet.parent])
                    save_report(a.output, a.workspace, a.packet.parent, result)
                    pin = result['workspace_review_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Workspace review refused; check independent pins, review mode, artifact custody and inventory.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
