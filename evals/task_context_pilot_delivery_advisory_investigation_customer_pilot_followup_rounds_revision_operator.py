"""Retain historical review context beside a new, entirely unassigned pilot review."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_revision_operator as revisionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator as queueop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator as roundsop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_revision as revision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_revision as bridge
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-rounds-revision-package.v1'
PIN = 'advisory_customer_pilot_followup_rounds_revision_package_sha256'
REPORT = 'historical-review-context.json'
TEMPLATE = 'later-review-template.json'
NOTES = 'later-empty-note-index.json'
RECEIPT = 'revision-review-receipt.json'
LIMITS = {REPORT: bridge.MAX_BYTES, TEMPLATE: review.MAX_BYTES, NOTES: source.MAX_INDEX_BYTES,
          RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _material(earlier_index, earlier_pin, later_index, later_pin, earlier_followup_pin,
              later_followup_pin, revision_pin, round_index, round_index_pin, rounds_pin, target=None):
    raw_before, before_index = source._read_canonical(earlier_index, earlier_pin, historyop.MAX_INDEX_BYTES)
    raw_after, after_index = source._read_canonical(later_index, later_pin, historyop.MAX_INDEX_BYTES)
    earlier_roots = historyop._index(before_index, earlier_pin)
    later_roots = historyop._index(after_index, later_pin)
    n = len(earlier_roots)
    require(n < len(later_roots) and before_index['snapshots'] == after_index['snapshots'][:n],
            'Later history must extend exact earlier retained root and pin bindings')
    extras = [round_index] + ([target] if target is not None else [])
    operator._separate([Path(earlier_index), Path(later_index), *later_roots, *map(Path, extras)])
    changed = revisionop._material(earlier_index, earlier_pin, later_index, later_pin,
                                   earlier_followup_pin, later_followup_pin, target=target)
    require(changed[revision.PIN] == revision_pin, 'Original retained revision preview changed')
    base = (earlier_index, earlier_pin, earlier_followup_pin)
    protected = [later_index, *later_roots[n:]] + ([target] if target is not None else [])
    before, initial, initial_pin, prior_rounds, final, final_pin, old_queue = queueop._material(
        base, round_index, round_index_pin, rounds_pin, protected, include_context=True)
    after, _ = source._sources(later_index, later_pin, [earlier_index, round_index,
                                                      *([target] if target is not None else [])])
    require(before[followup.PIN] == earlier_followup_pin and after[followup.PIN] == later_followup_pin,
            'Original retained revision inventories changed')
    result, template = bridge.project(before, earlier_followup_pin, after, later_followup_pin, changed,
                                      revision_pin, initial, initial_pin, prior_rounds, rounds_pin,
                                      final, final_pin)
    require(result['earlier_queue_sha256'] == old_queue['advisory_customer_pilot_followup_rounds_queue_sha256'],
            'Original earlier queue preview differs')
    require(batch._private_bytes(Path(earlier_index), historyop.MAX_INDEX_BYTES) == raw_before
            and batch._private_bytes(Path(later_index), historyop.MAX_INDEX_BYTES) == raw_after
            and revisionop._material(earlier_index, earlier_pin, later_index, later_pin,
                                     earlier_followup_pin, later_followup_pin, target=target) == changed,
            'Original retained revision inputs changed during inspection')
    files = {REPORT: canonical(result), TEMPLATE: canonical(template),
             NOTES: canonical({'format': source.NOTE_SPEC, 'notes': []})}
    receipt = {'format': FORMAT, 'earlier_followup_sha256': earlier_followup_pin,
               'later_followup_sha256': later_followup_pin, 'revision_sha256': revision_pin,
               'earlier_rounds_sha256': rounds_pin, 'bridge_sha256': result[bridge.PIN],
               'later_template_bytes_sha256': result['later_template_bytes_sha256'],
               'later_empty_note_index_bytes_sha256': sha256(files[NOTES]).hexdigest(),
               'earlier_frozen_inventory_count': before['item_count'],
               'later_frozen_inventory_count': after['item_count'],
               'earlier_only_concern_count': result['bridge_state_counts'][bridge.BRIDGE_STATES[0]],
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'prior_review_transferred': False, 'prior_assignment_transferred': False,
               'note_bytes_copied': False, 'original_sources_modified': False,
               'original_gate_resolved': False, 'deployment_approved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Private revision bridge package exceeds byte budget')
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local round revision bridge required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private revision bridge preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(*args, target=root)
    require(receipt[PIN] == expected, 'Original round revision bridge preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, data in files.items():
            operator._save(root / name, data, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained revision bridge differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--earlier-index', type=Path, required=True)
        p.add_argument('--earlier-index-sha256', required=True)
        p.add_argument('--later-index', type=Path, required=True)
        p.add_argument('--later-index-sha256', required=True)
        p.add_argument('--earlier-followup-sha256', required=True)
        p.add_argument('--later-followup-sha256', required=True)
        p.add_argument('--revision-sha256', required=True)
        p.add_argument('--round-index', type=Path, required=True)
        p.add_argument('--round-index-sha256', required=True)
        p.add_argument('--rounds-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.earlier_index, a.earlier_index_sha256, a.later_index, a.later_index_sha256,
                a.earlier_followup_sha256, a.later_followup_sha256, a.revision_sha256,
                a.round_index, a.round_index_sha256, a.rounds_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private round revision bridge refused; inspect exact earlier and later retained sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
