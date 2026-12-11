"""Author complete human declarations and immutable revision patches.

Explicit review decisions refer only to original listed investigation
steps. Notes remain independent pinned private artifacts. Withdrawals
are revisions, never a silent replacement of an earlier declaration.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_declaration_revision as revision
from . import task_context_pilot_delivery_advisory_human_review as human
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_round_authoring as round_author
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-review-authoring.v1'
REVISION_SPEC = 'openworkgraph.delivery-advisory-revision-authoring.v1'
FIELDS = ('item', 'state', 'reviewer_id', 'review_date', 'selected_step',
          'note_path', 'note_bytes_sha256')
require = ab.require


def _item(number):
    require(type(number) is int and number >= 1, 'Explicit positive original item number required')
    return number


def _metadata(reviewer, date, path, digest):
    require(comparison._member_id(reviewer) and ab.pin(digest),
            'Explicit declared reviewer and independent note digest required')
    handoff._date(date)
    return {'reviewer_id': reviewer, 'review_date': date,
            'note_path': str(round_author._path(path)), 'note_bytes_sha256': digest}


def pending(number):
    return {'item': _item(number), 'state': 'pending', 'reviewer_id': None,
            'review_date': None, 'selected_step': None, 'note_path': None,
            'note_bytes_sha256': None}


def decision(number, state, reviewer, date, path, digest, *, step=None):
    require(state in human.STATES[1:], 'Explicit supported human disposition required')
    require((state == 'investigate_listed_step' and isinstance(step, str) and bool(step))
            or (state != 'investigate_listed_step' and step is None),
            'Only listed investigation requires a selected step')
    return {'item': _item(number), 'state': state, 'selected_step': step,
            **_metadata(reviewer, date, path, digest)}


def withdraw(number, reviewer, date, path, digest):
    return {'item': _item(number), 'operation': 'withdraw', 'state': 'pending',
            'selected_step': None, **_metadata(reviewer, date, path, digest)}


def replace(row):
    gate.exact(row, FIELDS, 'explicit revised decision')
    require(row['state'] in human.STATES[1:], 'Use explicit withdrawal to return to pending')
    return {'operation': 'declare', **row}


def spec(rows, *, revise=False):
    require(type(revise) is bool and isinstance(rows, (list, tuple)) and bool(rows),
            'Explicit nonempty review authoring declarations required')
    value = {'format': REVISION_SPEC if revise else SPEC, 'items': list(rows)}
    _rows(value, revise)
    return value


def _rows(value, revise):
    gate.exact(value, ('format', 'items'), 'review authoring specification')
    require(value['format'] == (REVISION_SPEC if revise else SPEC)
            and isinstance(value['items'], list) and bool(value['items']),
            'Original review authoring specification differs')
    rows = value['items']
    numbers = []
    for row in rows:
        gate.exact(row, (*FIELDS, 'operation') if revise else FIELDS, 'authored review item')
        numbers.append(_item(row['item']))
        if revise:
            require(row['operation'] in revision.OPERATIONS, 'Unsupported revision operation')
    require(len(set(numbers)) == len(numbers), 'Duplicate original review item declaration')
    return sorted(rows, key=lambda r: r['item'])


def _template(args, target=None):
    packet, packet_pin, index, index_pin, source, source_pin, template_path, template_pin = args
    require(ab.pin(template_pin), 'Independent review template digest required')
    report, original, protected = human._source(packet, packet_pin, index, index_pin,
                                                  source, source_pin, target)
    template = human._template(report, original, source_pin)
    require(template[human.TEMPLATE_PIN] == template_pin
            and batch._private_bytes(template_path, ws.MAX_JSON) == ws.json_bytes(template),
            'Original human review template changed')
    output.disjoint_outputs([template_path], protected)
    return template, [*protected, template_path]


def _initial_values(args, value, target=None):
    template, protected = _template(args, target)
    rows = _rows(value, False)
    require([r['item'] for r in rows] == [r['item'] for r in template['items']],
            'Every original selected item requires one explicit declaration')
    declaration = {'format': human.DECLARATION, 'template_sha256': template[human.TEMPLATE_PIN],
                   'items': rows}
    reviewed, notes = human._validate_declaration(declaration, template)
    output.disjoint_outputs(notes, protected)
    protected.extend(notes)
    if target is not None:
        output.disjoint_outputs([target], protected)
    raw = ws.json_bytes(declaration)
    require(len(raw) <= human.MAX_DECLARATION, 'Authored declaration exceeds private byte budget')
    require(_template(args, target)[0] == template
            and human._validate_declaration(declaration, template) == (reviewed, notes),
            'Original human review inputs changed during authoring')
    return raw, protected


def _revision_values(args, value, target=None):
    template, base, base_raw, reviewed, notes, protected = revision._base(*args, target=target)
    rows = _rows(value, True)
    ids = revision._items([row['item'] for row in rows], len(base['items']))
    patch = revision._template_patch(template, base, args[-1], ids)
    patch['changes'] = [{**change, **row}
                        for change, row in zip(patch['changes'], rows)]
    result, transitions, new_notes, current_notes = revision._apply(
        template, base, reviewed, notes, patch)
    output.disjoint_outputs(new_notes, protected)
    protected.extend(new_notes)
    if target is not None:
        output.disjoint_outputs([target], protected)
    raw = ws.json_bytes(patch)
    require(len(raw) <= revision.MAX_PATCH, 'Authored revision patch exceeds private byte budget')
    require(revision._base(*args, target=target)[:5] == (template, base, base_raw, reviewed, notes)
            and revision._apply(template, base, reviewed, notes, patch)
            == (result, transitions, new_notes, current_notes),
            'Original human revision inputs changed during authoring')
    return raw, protected


def _compute(args, value, target=None):
    require(isinstance(value, dict), 'Explicit review authoring specification required')
    if value.get('format') == REVISION_SPEC:
        require(len(args) == 10, 'Original base declaration and digest required for revision')
        return _revision_values(args, value, target)
    require(len(args) == 8, 'Original review template and digest required')
    return _initial_values(args, value, target)


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private review authoring required')
    return collector.sha(_compute(args[:-1], args[-1])[0])


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent authoring preview digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _compute(args[:-3], args[-3], target)
    require(collector.sha(raw) == expected, 'Original review authoring preview changed')
    return intake._save(target, raw, protected, max(human.MAX_DECLARATION, revision.MAX_PATCH))


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent authored review digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _compute(args[:-3], args[-3], target)
    output.disjoint_outputs([target], protected)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, max(human.MAX_DECLARATION, revision.MAX_PATCH)) == raw,
            'Saved review authoring artifact differs')
    return expected


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify', 'preview-revision',
                 'export-revision', 'verify-revision'):
        p = sub.add_parser(name)
        revise = name.endswith('-revision')
        for flag in ('packet', 'index', 'source', 'template', *(['base'] if revise else [])):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--investigate', nargs=6, action='append', default=[],
                       metavar=('ITEM', 'REVIEWER', 'DATE', 'STEP', 'NOTE', 'SHA256'))
        for flag in ('decline', 'need-context', *(['withdraw'] if revise else [])):
            p.add_argument('--' + flag, nargs=5, action='append', default=[],
                           metavar=('ITEM', 'REVIEWER', 'DATE', 'NOTE', 'SHA256'))
        if not revise:
            p.add_argument('--pending', type=int, action='append', default=[])
        p.add_argument('--confirm-local', action='store_true', required=True)
        if not name.startswith('preview'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--output-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    revise = a.command.endswith('-revision')
    try:
        rows = [decision(int(n), 'investigate_listed_step', reviewer, date, path, digest, step=step)
                for n, reviewer, date, step, path, digest in a.investigate]
        for values, state in ((a.decline, 'decline_advice'), (a.need_context, 'need_more_context')):
            rows.extend(decision(int(n), state, reviewer, date, path, digest)
                        for n, reviewer, date, path, digest in values)
        common = (a.packet, a.packet_sha256, a.index, a.index_sha256,
                  a.source, a.source_sha256, a.template, a.template_sha256)
        if revise:
            rows = [replace(row) for row in rows]
            rows.extend(withdraw(int(n), reviewer, date, path, digest)
                        for n, reviewer, date, path, digest in a.withdraw)
            common = (*common, a.base, a.base_sha256)
        else:
            rows.extend(pending(n) for n in a.pending)
        args = (*common, spec(rows, revise=revise))
        if a.command.startswith('preview'):
            result = preview(*args, confirmed=True)
        else:
            operation = export if a.command.startswith('export') else verify
            result = operation(*args, a.output, a.output_sha256, confirmed=True)
        print(result)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Review authoring refused; inspect exact history, template, decisions and note pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
