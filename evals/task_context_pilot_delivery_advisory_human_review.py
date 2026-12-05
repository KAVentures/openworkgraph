"""Human review of the declared advisory history, without resolving original gates.

A reviewer may choose a listed investigation step or explicitly decline advice.
All selected items retain historical concerns, even if a reviewer prefers a step.
Original worklist, feedback and execution authorization are never modified.
"""
import argparse
from collections import Counter
from html import escape
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_delivery_advisory_history as history
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

TEMPLATE = 'openworkgraph.delivery-advisory-human-review-template.v1'
DECLARATION = 'openworkgraph.delivery-advisory-human-review-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-human-review.v1'
BUNDLE = 'openworkgraph.delivery-advisory-human-review-bundle.v1'
PIN = 'advisory_human_review_bundle_sha256'
TEMPLATE_PIN = 'advisory_human_review_template_sha256'
FILES = ('human-review.json', 'human-review.html', 'human-review-receipt.json')
STATES = ('pending', 'investigate_listed_step', 'decline_advice', 'need_more_context')
CONCERNS = ('retained_disagreement', 'retained_incomplete_population',
            'changed_categorical_advice', 'earlier_advice_no_longer_declared',
            'retained_original_failure', 'retained_adverse_feedback',
            'retained_blocked_feedback', 'retained_withdrawal', 'retained_date_reversal')
MAX_DECLARATION = 256 * 1024
MAX_NOTE = 32 * 1024
MAX_NOTES = 2 * 1024 * 1024
require = ab.require


def _source(packet, packet_pin, index, index_pin, source, source_pin, target=None):
    require(ab.pin(source_pin), 'Independent history bundle digest required')
    source = ws.private_dir(source)
    raw, receipt = history._values(packet, packet_pin, index, index_pin, source)
    require(receipt[history.PIN] == source_pin, 'Original history digest differs')
    ws.exact_names(source, history.FILES)
    require(all(batch._private_bytes(source / name, ws.MAX_JSON) == value
                for name, value in zip(history.FILES, raw)),
            'Original retained history bytes differ')
    _, rounds = history._index(index, index_pin, packet_pin)
    protected = [packet, index, source]
    for row in rounds:
        ip, bp = comparison._path(row['index_path']), comparison._path(row['bundle_path'])
        _, members = comparison._load_index(ip, row['index_sha256'], packet_pin)
        protected.extend([ip, bp, *(comparison._path(m['response_path']) for m in members
                                    if m['state'] == 'returned')])
    if target is not None:
        output.disjoint_outputs([target], protected)
    _, original_packet = exchange.read_packet(packet, packet_pin)
    return collector.decode(raw[0]), original_packet, protected


def _concerns(row):
    flags = row['flags']
    values = (row['retained_disagreement_present'], row['retained_incomplete_population_present'],
              any(m['categorical_advice_changed'] for m in row['members']),
              any(m['earlier_advice_no_longer_declared'] for m in row['members']),
              flags['retained_original_failure_present'], flags['retained_adverse_feedback_present'],
              flags['retained_blocked_feedback_present'], flags['retained_withdrawal_present'],
              flags['retained_date_reversal_present'])
    require(all(type(v) is bool for v in values), 'Original history concern flags differ')
    return [name for name, flag in zip(CONCERNS, values) if flag]


def _template(report, packet, source_pin):
    require(report['format'] == history.FORMAT and report['execution_authorized'] is False
            and report['resolved_original_action_count'] == 0
            and report['selected_item_count'] == len(packet['items']) == len(report['items']),
            'Original advisory history population differs')
    rows = []
    for item, row in zip(packet['items'], report['items']):
        require(item['item'] == row['item'] and row['original_action_resolved'] is False
                and row['execution_authorized'] is False
                and all(item[k] == row[k] for k in ('source', 'action_type', 'continuity_state', 'flags')),
                'Original advisory item correspondence differs')
        steps = item['allowed_review_steps']
        counts = dict.fromkeys(steps, 0)
        insufficient = 0
        # These are retained observations, not votes or independent evidence.
        for member in row['members']:
            for observation in member['rounds']:
                advice = observation['untrusted_advice']
                if advice is None:
                    continue
                if advice['state'] == 'insufficient_context':
                    insufficient += 1
                else:
                    require(advice['suggested_step'] in counts, 'Original listed review step differs')
                    counts[advice['suggested_step']] += 1
        rows.append({
            'item': item['item'], 'source': item['source'], 'action_type': item['action_type'],
            'continuity_state': item['continuity_state'], 'concerns': _concerns(row),
            'current_comparison_state': row['current_comparison_state'],
            'allowed_review_steps': list(steps),
            'retained_step_observation_counts': counts,
            'retained_insufficient_context_observation_count': insufficient,
            'original_action_resolved': False, 'execution_authorized': False,
        })
    return queue._digest({
        'format': TEMPLATE, 'advisory_history_bundle_sha256': source_pin,
        'packet_sha256': report['packet_sha256'], 'items': rows,
        'selected_item_count': len(rows), 'execution_authorized': False,
        'interpretation': 'Observation counts can include repeated responses from the same declared member. '
                          'They are not independent votes, evidence or authority.',
    }, TEMPLATE_PIN)


def _declaration(template):
    return {'format': DECLARATION, 'template_sha256': template[TEMPLATE_PIN],
            'items': [{'item': row['item'], 'state': 'pending', 'reviewer_id': None,
                       'review_date': None, 'selected_step': None, 'note_path': None,
                       'note_bytes_sha256': None} for row in template['items']]}


def _save_file(path, raw, protected):
    target = Path(path)
    output.disjoint_outputs([target], protected)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(), 'Use a new exclusive private file')
    collector.save(target, raw)
    require(batch._private_bytes(target, ws.MAX_JSON) == raw, 'Saved file differs')


def template(packet, packet_pin, index, index_pin, source, source_pin, target,
             *, confirmed=False):
    require(confirmed is True, 'Explicit private review preparation required')
    report, original_packet, protected = _source(packet, packet_pin, index, index_pin,
                                                  source, source_pin, target)
    value = _template(report, original_packet, source_pin)
    _save_file(target, ws.json_bytes(value), protected)
    return value


def declaration_template(packet, packet_pin, index, index_pin, source, source_pin,
                         template_path, template_pin, target, *, confirmed=False):
    require(confirmed is True and ab.pin(template_pin), 'Independent original template pin required')
    report, original_packet, protected = _source(packet, packet_pin, index, index_pin,
                                                  source, source_pin, target)
    value = _template(report, original_packet, source_pin)
    require(value[TEMPLATE_PIN] == template_pin
            and batch._private_bytes(template_path, ws.MAX_JSON) == ws.json_bytes(value),
            'Original human review template differs')
    declaration = _declaration(value)
    _save_file(target, ws.json_bytes(declaration), [*protected, template_path])
    return collector.sha(ws.json_bytes(declaration))


def _read_declaration(path, pin, template):
    require(ab.pin(pin), 'Independent exact declaration byte digest required')
    raw = batch._private_bytes(path, MAX_DECLARATION)
    require(collector.sha(raw) == pin, 'Human review declaration bytes changed')
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Human review declaration must be canonical')
    reviewed, notes = _validate_declaration(value, template)
    return raw, reviewed, notes


def _validate_declaration(value, template):
    """Validate complete declaration and note custody without writing a file."""
    gate.exact(value, ('format', 'template_sha256', 'items'), 'human review declaration')
    require(value['format'] == DECLARATION and value['template_sha256'] == template[TEMPLATE_PIN],
            'Human review declaration refers to another template')
    items = value['items']
    require(isinstance(items, list) and len(items) == len(template['items']),
            'Every selected item requires an explicit declaration')
    notes, note_digests, total, reviewed = [], set(), 0, []
    for row, original in zip(items, template['items']):
        gate.exact(row, ('item', 'state', 'reviewer_id', 'review_date', 'selected_step',
                         'note_path', 'note_bytes_sha256'), 'human review item')
        require(type(row['item']) is int and row['item'] == original['item']
                and row['state'] in STATES, 'Original review item population differs')
        state = row['state']
        if state == 'pending':
            require(all(row[k] is None for k in ('reviewer_id', 'review_date', 'selected_step',
                                                'note_path', 'note_bytes_sha256')),
                    'Pending item cannot carry synthetic review evidence')
            size = None
        else:
            require(comparison._member_id(row['reviewer_id']),
                    'Explicit declared reviewer identifier required')
            handoff._date(row['review_date'])
            if state == 'investigate_listed_step':
                require(row['selected_step'] in original['allowed_review_steps'],
                        'Select an original listed investigation step')
            else:
                require(row['selected_step'] is None, 'Declined or incomplete advice has no selected step')
            note = comparison._path(row['note_path'])
            require(note not in notes and ab.pin(row['note_bytes_sha256']),
                    'Each reviewed item requires distinct independently pinned notes')
            note_raw = batch._private_bytes(note, MAX_NOTE)
            digest = collector.sha(note_raw)
            require(digest == row['note_bytes_sha256'] and digest not in note_digests,
                    'Original note bytes changed or note was reused')
            text = note_raw.decode('utf-8')
            require(bool(text.strip()) and all(ord(c) >= 32 or c in '\n\t\r' for c in text),
                    'Review note must be nonempty plain UTF-8 text')
            size = len(note_raw)
            total += size
            require(total <= MAX_NOTES, 'Review notes exceed combined budget')
            notes.append(note)
            note_digests.add(digest)
        reviewed.append({
            'item': row['item'], 'state': state, 'reviewer_id': row['reviewer_id'],
            'review_date': row['review_date'], 'selected_step': row['selected_step'],
            'note_bytes_sha256': row['note_bytes_sha256'], 'note_bytes': size,
        })
    return reviewed, notes


def _report(template, declaration_pin, reviewed):
    states = dict.fromkeys(STATES, 0)
    concerns = dict.fromkeys(CONCERNS, 0)
    rows = []
    for item, declaration in zip(template['items'], reviewed):
        states[declaration['state']] += 1
        concerns.update({key: concerns[key] + 1 for key in item['concerns']})
        rows.append({**item, 'human_review': declaration,
                     'retained_concerns_resolved': False,
                     'original_action_resolved': False, 'execution_authorized': False})
    require(sum(states.values()) == template['selected_item_count'], 'Selected population differs')
    return queue._digest({
        'format': FORMAT, 'template_sha256': template[TEMPLATE_PIN],
        'advisory_history_bundle_sha256': template['advisory_history_bundle_sha256'],
        'declaration_bytes_sha256': declaration_pin, 'selected_item_count': len(rows),
        'human_review_state_counts': states, 'retained_concern_counts': concerns,
        'items': rows, 'all_selected_items_have_declared_review': states['pending'] == 0,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'semantic_advice_verified': False, 'note_content_verified': False,
        'original_decisions_overridden': False, 'resolved_original_action_count': 0,
        'execution_authorized': False,
    }, 'advisory_human_review_sha256')


def _html(report):
    def label(value):
        return escape(value.replace('_', ' '))
    rows = []
    for row in report['items']:
        review = row['human_review']
        cells = (str(row['item']), label(row['action_type']),
                 label(row['current_comparison_state']), label(review['state']),
                 label(review['selected_step']) if review['selected_step'] else 'None',
                 ', '.join(label(v) for v in row['concerns']) or 'None retained in selected history')
        rows.append('<tr>' + ''.join('<td>' + c + '</td>' for c in cells) + '</tr>')
    counts = ''.join('<li>' + label(k) + ': ' + str(v) + '</li>'
                     for k, v in report['human_review_state_counts'].items())
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
        '<title>Private human advisory review</title><style>'
        'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
        'table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem;'
        'border-bottom:1px solid #c5cdd3;vertical-align:top}.scroll{overflow-x:auto}'
        '</style></head><body><main><h1>Private human advisory review</h1>'
        '<p>Declared review is not approval. All original concerns and actions remain open.</p>'
        '<h2>Selected review coverage</h2><ul>' + counts
        + '</ul><div class="scroll"><table><thead><tr><th>Item</th><th>Review type</th>'
        '<th>Comparison</th><th>Declared review</th><th>Selected investigation</th>'
        '<th>Retained concerns</th></tr></thead><tbody>' + ''.join(rows)
        + '</tbody></table></div><p>Private categories are not anonymous. '
        'No external distribution or execution authorization.</p></main></body></html>\n').encode()


def _values(packet, packet_pin, index, index_pin, source, source_pin,
            template_path, template_pin, declaration_path, declaration_pin, target=None):
    require(ab.pin(template_pin), 'Independent template pin required')
    report, original_packet, protected = _source(packet, packet_pin, index, index_pin,
                                                  source, source_pin, target)
    original = _template(report, original_packet, source_pin)
    template_raw = ws.json_bytes(original)
    require(original[TEMPLATE_PIN] == template_pin
            and batch._private_bytes(template_path, ws.MAX_JSON) == template_raw,
            'Original human review template differs')
    raw, reviewed, notes = _read_declaration(declaration_path, declaration_pin, original)
    declared_inputs = [template_path, declaration_path, *notes]
    output.disjoint_outputs(declared_inputs, protected)
    require(len({Path(p).resolve() for p in declared_inputs}) == len(declared_inputs),
            'Human review inputs overlap')
    if target is not None:
        output.disjoint_outputs([target], declared_inputs)
    value = _report(original, declaration_pin, reviewed)
    json_raw, html = ws.json_bytes(value), _html(value)
    require(len(html) <= ws.MAX_JSON, 'Human review HTML exceeds byte budget')
    receipt = queue._digest({
        'format': BUNDLE, 'advisory_history_bundle_sha256': source_pin,
        'template_sha256': template_pin, 'declaration_bytes_sha256': declaration_pin,
        'advisory_human_review_sha256': value['advisory_human_review_sha256'],
        'files': {FILES[0]: collector.sha(json_raw), FILES[1]: collector.sha(html)},
        'execution_authorized': False,
    }, PIN)
    require(batch._private_bytes(template_path, ws.MAX_JSON) == template_raw
            and _read_declaration(declaration_path, declaration_pin, original) == (raw, reviewed, notes)
            and _source(packet, packet_pin, index, index_pin, source, source_pin, target)[:2]
            == (report, original_packet), 'Original review inputs changed during inspection')
    return (json_raw, html, ws.json_bytes(receipt)), receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private human review required')
    return _values(*args)[1]


def _bundle(args, target, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Independent human review preview pin required')
    target = Path(target)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive review directory')
    values, receipt = _values(*args, target=target)
    require(receipt[PIN] == expected, 'Human review preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(FILES, values):
            collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values)), 'Saved human review differs from recomputation')
    return receipt


def export(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], False, confirmed)


def verify(*args, confirmed=False):
    return _bundle(args[:-2], args[-2], args[-1], True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'declaration-template', 'preview', 'export', 'verify'):
        p = commands.add_parser(name)
        for flag in ('packet', 'index', 'source'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'template':
            p.add_argument('--template', type=Path, required=True)
            p.add_argument('--template-sha256', required=True)
        if name in ('template', 'declaration-template'):
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--declaration', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
            if name != 'preview':
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    common = (a.packet, a.packet_sha256, a.index, a.index_sha256, a.source, a.source_sha256)
    try:
        if a.command == 'template':
            pin = template(*common, a.output, confirmed=True)[TEMPLATE_PIN]
        elif a.command == 'declaration-template':
            pin = declaration_template(*common, a.template, a.template_sha256, a.output, confirmed=True)
        else:
            args = (*common, a.template, a.template_sha256, a.declaration, a.declaration_sha256)
            if a.command == 'preview':
                pin = preview(*args, confirmed=True)[PIN]
            else:
                operation = export if a.command == 'export' else verify
                pin = operation(*args, a.bundle, a.bundle_sha256, confirmed=True)[PIN]
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Human advisory review refused; inspect exact history and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
