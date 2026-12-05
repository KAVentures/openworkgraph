"""Author an immutable revision of a human advisory declaration.

The base declaration and all of its notes remain independently pinned.
Explicit replacement or withdrawal is recorded; no original evidence,
review gate, or previously retained human note is silently discarded.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_human_review as human
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

PATCH = 'openworkgraph.delivery-advisory-declaration-revision-patch.v1'
FORMAT = 'openworkgraph.delivery-advisory-declaration-revision.v1'
PIN = 'advisory_declaration_revision_sha256'
FILES = ('declaration.json', 'revision-receipt.json')
OPERATIONS = ('declare', 'withdraw')
MAX_PATCH = 256 * 1024
require = ab.require


def _base(packet, packet_pin, index, index_pin, source, source_pin,
          template_path, template_pin, base_path, base_pin, target=None):
    require(ab.pin(template_pin) and ab.pin(base_pin), 'Independent template and base pins required')
    report, original_packet, protected = human._source(
        packet, packet_pin, index, index_pin, source, source_pin, target)
    template = human._template(report, original_packet, source_pin)
    template_raw = ws.json_bytes(template)
    require(template[human.TEMPLATE_PIN] == template_pin
            and batch._private_bytes(template_path, ws.MAX_JSON) == template_raw,
            'Original review template changed')
    raw, reviewed, notes = human._read_declaration(base_path, base_pin, template)
    base = collector.decode(raw)
    local = [template_path, base_path, *notes]
    require(len({Path(p).resolve() for p in local}) == len(local), 'Base review inputs overlap')
    output.disjoint_outputs(local, protected)
    protected = [*protected, *local]
    if target is not None:
        output.disjoint_outputs([target], protected)
    return template, base, raw, reviewed, notes, protected


def _items(items, count):
    require(isinstance(items, (list, tuple)) and 1 <= len(items) <= count
            and all(type(i) is int and 1 <= i <= count for i in items)
            and len(set(items)) == len(items), 'Explicit unique original item numbers required')
    return sorted(items)


def _template_patch(template, base, base_pin, items):
    selected = _items(items, len(base['items']))
    return {'format': PATCH, 'template_sha256': template[human.TEMPLATE_PIN],
            'base_declaration_bytes_sha256': base_pin,
            'changes': [
                {'item': i, 'expected_row_sha256': ab.digest(base['items'][i - 1]),
                 'operation': None, 'state': None, 'reviewer_id': None,
                 'review_date': None, 'selected_step': None, 'note_path': None,
                 'note_bytes_sha256': None} for i in selected]}


def patch_template(*args, confirmed=False):
    """Emit a deliberately incomplete patch for explicit selected items."""
    require(confirmed is True, 'Explicit private revision preparation required')
    base_args, items, target = args[:-2], args[-2], Path(args[-1])
    template, base, _, _, _, protected = _base(*base_args, target=target)
    value = _template_patch(template, base, base_args[-1], items)
    raw = ws.json_bytes(value)
    require(len(raw) <= MAX_PATCH, 'Patch template exceeds private byte budget')
    human._save_file(target, raw, protected)
    return value


def _read_patch(path, pin, template, base_pin):
    require(ab.pin(pin), 'Independent patch byte digest required')
    raw = batch._private_bytes(path, MAX_PATCH)
    require(collector.sha(raw) == pin, 'Original revision patch changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Revision patch must be canonical')
    gate.exact(value, ('format', 'template_sha256', 'base_declaration_bytes_sha256',
                       'changes'), 'revision patch')
    require(value['format'] == PATCH and value['template_sha256'] == template[human.TEMPLATE_PIN]
            and value['base_declaration_bytes_sha256'] == base_pin,
            'Patch refers to another original declaration')
    return raw, value


def _note(row):
    require(ab.pin(row['note_bytes_sha256']), 'Independent revision note byte digest required')
    path = comparison._path(row['note_path'])
    raw = batch._private_bytes(path, human.MAX_NOTE)
    require(collector.sha(raw) == row['note_bytes_sha256'], 'Original revision note bytes changed')
    text = raw.decode('utf-8')
    require(bool(text.strip()) and all(ord(c) >= 32 or c in '\n\t\r' for c in text),
            'Revision note must be nonempty plain UTF-8 text')
    return path, len(raw)


def _apply(template, base, base_reviewed, base_notes, patch):
    changes = patch['changes']
    require(isinstance(changes, list) and bool(changes)
            and len(changes) <= len(base['items']), 'Explicit nonempty revision required')
    for change in changes:
        gate.exact(change, ('item', 'expected_row_sha256', 'operation', 'state', 'reviewer_id',
                           'review_date', 'selected_step', 'note_path', 'note_bytes_sha256'),
                   'revision change')
    ids = [row['item'] for row in changes]
    require(ids == _items(ids, len(base['items'])), 'Changes must be unique and in original item order')
    result = {**base, 'items': [dict(row) for row in base['items']]}
    note_paths = set(base_notes)
    note_digests = {row['note_bytes_sha256'] for row in base_reviewed if row['note_bytes_sha256']}
    total = sum(row['note_bytes'] or 0 for row in base_reviewed)
    revision_notes, transitions = [], []
    for change in changes:
        i = change['item']
        prior = base['items'][i - 1]
        require(ab.pin(change['expected_row_sha256'])
                and change['expected_row_sha256'] == ab.digest(prior)
                and change['operation'] in OPERATIONS
                and comparison._member_id(change['reviewer_id']),
                'Stale original item or invalid declared revision operation')
        date = handoff._date(change['review_date'])
        note, size = _note(change)
        digest = change['note_bytes_sha256']
        require(note not in note_paths and digest not in note_digests,
                'Revision requires a new distinct note, retaining all original notes')
        note_paths.add(note)
        note_digests.add(digest)
        revision_notes.append(note)
        total += size
        require(total <= human.MAX_NOTES, 'Base and revision notes exceed combined budget')
        if change['operation'] == 'withdraw':
            require(prior['state'] != 'pending' and change['state'] == 'pending'
                    and change['selected_step'] is None,
                    'Only an existing declared review may be explicitly withdrawn')
            next_row = {'item': i, 'state': 'pending', 'reviewer_id': None, 'review_date': None,
                        'selected_step': None, 'note_path': None, 'note_bytes_sha256': None}
        else:
            require(change['state'] in human.STATES[1:], 'Declare a supported nonpending review state')
            if change['state'] == 'investigate_listed_step':
                require(change['selected_step'] in template['items'][i - 1]['allowed_review_steps'],
                        'Selected step must be an original listed investigation')
            else:
                require(change['selected_step'] is None, 'Declined or incomplete advice has no step')
            next_row = {k: change[k] for k in ('item', 'state', 'reviewer_id', 'review_date',
                                               'selected_step', 'note_path', 'note_bytes_sha256')}
        result['items'][i - 1] = next_row
        transitions.append({
            'item': i, 'operation': change['operation'],
            'previous_row_sha256': ab.digest(prior), 'new_row_sha256': ab.digest(next_row),
            'previous_state': prior['state'], 'new_state': next_row['state'],
            'previous_selected_step': prior['selected_step'], 'new_selected_step': next_row['selected_step'],
            'previous_note_bytes_sha256': prior['note_bytes_sha256'],
            'revision_note_bytes_sha256': digest, 'revision_note_bytes': size,
            'declared_revision_reviewer_id': change['reviewer_id'],
            'declared_revision_date': change['review_date'],
            'declared_date_reversal_present': prior['review_date'] is not None
            and date < handoff._date(prior['review_date']),
            'original_action_resolved': False, 'execution_authorized': False,
        })
    reviewed, current_notes = human._validate_declaration(result, template)
    require(len(reviewed) == len(base_reviewed)
            and all(result['items'][i] == base['items'][i]
                    for i in range(len(base['items'])) if i + 1 not in ids),
            'Revision changed an unselected original item')
    return result, transitions, revision_notes, current_notes


def _values(base_args, patch_path, patch_pin, target=None):
    template, base, base_raw, base_reviewed, base_notes, protected = _base(*base_args, target=target)
    patch_raw, patch = _read_patch(patch_path, patch_pin, template, base_args[-1])
    result, transitions, revision_notes, _ = _apply(
        template, base, base_reviewed, base_notes, patch)
    local = [patch_path, *revision_notes]
    require(len({Path(p).resolve() for p in local}) == len(local), 'Revision inputs overlap')
    output.disjoint_outputs(local, protected)
    protected = [*protected, *local]
    if target is not None:
        output.disjoint_outputs([target], protected)
    raw = ws.json_bytes(result)
    require(len(raw) <= human.MAX_DECLARATION, 'Revised declaration exceeds private byte budget')
    receipt = queue._digest({
        'format': FORMAT, 'template_sha256': template[human.TEMPLATE_PIN],
        'base_declaration_bytes_sha256': base_args[-1],
        'revision_patch_bytes_sha256': patch_pin,
        'revised_declaration_bytes_sha256': collector.sha(raw),
        'original_selected_item_count': len(base['items']), 'changed_item_count': len(transitions),
        'unchanged_item_count': len(base['items']) - len(transitions),
        'explicit_withdrawal_count': sum(r['operation'] == 'withdraw' for r in transitions),
        'declared_date_reversal_count': sum(r['declared_date_reversal_present'] for r in transitions),
        'transitions': transitions, 'base_declaration_retained_required': True,
        'reviewer_identity_verified': False, 'trusted_chronology_verified': False,
        'semantic_advice_verified': False, 'resolved_original_action_count': 0,
        'execution_authorized': False,
    }, PIN)
    again = _base(*base_args, target=target)
    require(again[:5] == (template, base, base_raw, base_reviewed, base_notes)
            and _read_patch(patch_path, patch_pin, template, base_args[-1]) == (patch_raw, patch)
            and _apply(template, base, base_reviewed, base_notes, patch)[:3]
            == (result, transitions, revision_notes),
            'Original review revision inputs changed during inspection')
    return (raw, ws.json_bytes(receipt)), receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private declaration revision required')
    return _values(args[:-2], args[-2], args[-1])[1]


def _bundle(args, target, expected, *, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent revision preview digest required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive revision directory')
    values, receipt = _values(args[:-2], args[-2], args[-1], target)
    require(receipt[PIN] == expected, 'Original revision preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved revision differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], verify=False, confirmed=confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], verify=True, confirmed=confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('patch-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        for flag in ('packet', 'index', 'source', 'template', 'base'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'patch-template':
            p.add_argument('--item', type=int, action='append', required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--patch', type=Path, required=True)
            p.add_argument('--patch-sha256', required=True)
            if name != 'preview':
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.packet, a.packet_sha256, a.index, a.index_sha256, a.source, a.source_sha256,
              a.template, a.template_sha256, a.base, a.base_sha256)
    try:
        if a.command == 'patch-template':
            value = patch_template(*common, a.item, a.output, confirmed=True)
            print(collector.sha(ws.json_bytes(value)))
        else:
            args = (*common, a.patch, a.patch_sha256)
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*args, a.bundle, a.bundle_sha256, confirmed=True)
            print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory declaration revision refused; inspect base, patch and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
