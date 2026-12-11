"""Standalone minimized advisory exchange, without coordinator custody.

No provider is contacted. Independent pins and categorical validation do
not establish original source provenance, identity, advice quality or approval.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_delivery_review_worklist as worklist
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

PROMPT_FORMAT = 'openworkgraph.delivery-advisory-prompt.v1'
RETURN_FORMAT = 'openworkgraph.delivery-advisory-normalized-return.v1'
PROMPT_FILES = ('prompt.txt', 'response-template.json', 'prompt-receipt.json')
RETURN_FILES = ('response.json', 'return-receipt.json')
PROMPT_PIN = 'advisory_prompt_bundle_sha256'
RETURN_PIN = 'advisory_return_bundle_sha256'
require = ab.require


def _response_shape():
    return {
        'format': advisory.RETURN,
        'packet_sha256': 'SHA-256 of exact canonical packet bytes',
        'items': [{'item': 'integer', 'review_order': 'integer permutation starting at 1',
                   'state': list(advisory.ADVICE_STATES),
                   'suggested_step': 'listed review step or null',
                   'rationale': 'nonempty text, at most 1000 characters',
                   'uncertainty': 'nonempty text, at most 1000 characters'}],
    }


def _category(item, index):
    gate.exact(item, ('item', 'source', 'action_type', 'continuity_state', 'flags',
                      'observations', 'allowed_review_steps'), 'minimized advisory item')
    require(type(item['item']) is int and item['item'] == index
            and item['source'] in worklist.SOURCES and item['action_type'] in queue.ACTIONS
            and item['continuity_state'] in continuity.STATES, 'Invalid original categorical item')
    flags = item['flags']
    gate.exact(flags, advisory.FLAGS, 'minimized advisory flags')
    require(all(type(v) is bool for v in flags.values()), 'Original flags must be booleans')
    require(not flags['retained_blocked_feedback_present']
            or flags['retained_adverse_feedback_present'], 'Inconsistent retained feedback')
    steps = item['allowed_review_steps']
    require(isinstance(steps, list) and bool(steps)
            and all(s in continuity.CONTINUITY_ACTIONS for s in steps)
            and len(set(steps)) == len(steps), 'Unexpected original review step')
    observations = item['observations']
    require(isinstance(observations, list)
            and 2 <= len(observations) <= continuity.MAX_SNAPSHOTS,
            'Invalid original observation population')
    appeared = previous_present = reappeared = False
    for obs in observations:
        gate.exact(obs, ('transition', 'present', 'assignment_status', 'feedback_state'),
                   'minimized advisory observation')
        require(type(obs['present']) is bool, 'Presence must be boolean')
        if obs['present']:
            transition = ('first_seen' if not appeared else
                          'exact_action_retained' if previous_present else 'exact_action_reappeared')
            require(obs['assignment_status'] in queue.STATUSES
                    and obs['feedback_state'] in worklist.FEEDBACK_STATES,
                    'Unexpected original observation state')
            require((obs['assignment_status'] == 'review_submitted')
                    == (obs['feedback_state'] != 'not_submitted'), 'Inconsistent submitted feedback')
        else:
            transition = 'not_in_this_review'
            require(obs['assignment_status'] is None and obs['feedback_state'] is None,
                    'Absent observation may not contain original states')
        require(obs['transition'] == transition, 'Original observation transition differs')
        appeared = appeared or obs['present']
        previous_present = obs['present']
        reappeared = reappeared or transition == 'exact_action_reappeared'
    current = observations[-1]['present']
    earlier = any(o['present'] for o in observations[:-1])
    state = ('exact_action_still_present' if earlier and current else
             'new_in_current_review' if current else 'earlier_action_not_in_current_review')
    require(appeared and current == flags['present_in_current_review']
            and reappeared == flags['reappeared_after_absence']
            and item['continuity_state'] == state, 'Categorical history differs')
    expected = []
    if not current:
        expected.append(continuity.CONTINUITY_ACTIONS[0])
    for key, step in zip(
            ('retained_original_failure_present', 'retained_adverse_feedback_present',
             'retained_withdrawal_present', 'retained_date_reversal_present'),
            continuity.CONTINUITY_ACTIONS[1:5]):
        if flags[key]:
            expected.append(step)
    if current and earlier:
        expected.append(continuity.CONTINUITY_ACTIONS[5])
    if continuity.CONTINUITY_ACTIONS[6] in steps:
        require(sum(o['present'] for o in observations) >= 2,
                'Assignment change requires two observations')
        expected.append(continuity.CONTINUITY_ACTIONS[6])
    if current and not earlier:
        expected.append(continuity.CONTINUITY_ACTIONS[7])
    require(steps == expected, 'Original review step population differs')


def read_packet(path, pin):
    require(ab.pin(pin), 'Independent exact packet digest required')
    raw = batch._private_bytes(path, advisory.MAX_PACKET)
    require(collector.sha(raw) == pin, 'Original packet bytes changed')
    packet = collector.decode(raw)
    require(ws.json_bytes(packet) == raw, 'Original packet must be canonical')
    gate.exact(packet, ('format', 'instructions', 'selected_items_only',
                        'historical_completeness_verified', 'execution_authorized',
                        'items', 'response_shape'), 'minimized advisory packet')
    require(packet['format'] == advisory.PACKET
            and packet['instructions'] == advisory.INSTRUCTIONS
            and packet['selected_items_only'] is True
            and packet['historical_completeness_verified'] is False
            and packet['execution_authorized'] is False
            and ws.same_json(packet['response_shape'], _response_shape()), 'Unexpected packet contract')
    items = packet['items']
    require(isinstance(items, list) and 1 <= len(items) <= advisory.MAX_SELECTED,
            'Invalid selected item population')
    for i, item in enumerate(items, 1):
        _category(item, i)
        require(len(item['observations']) == len(items[0]['observations']),
                'Different original snapshot populations')
    return raw, packet


def _prompt_values(path, pin):
    raw, packet = read_packet(path, pin)
    prompt = (
        'Review the following minimized categorical advisory packet.\n'
        'Use the exact packet_sha256 supplied below; do not calculate it yourself.\n'
        'Return a single JSON object using response_shape, without Markdown or extra keys.\n'
        'Review order must be a complete permutation from 1 through the selected item count.\n'
        'Use insufficient_context when categories do not justify a listed step.\n'
        'This is not the full original record.\n'
        'packet_sha256: ' + pin + '\nBEGIN CANONICAL ADVISORY PACKET\n'
    ).encode() + raw + b'\nEND CANONICAL ADVISORY PACKET\n'
    require(len(prompt) <= advisory.MAX_PACKET + 4096, 'Prompt exceeds byte budget')
    # Blank fields deliberately fail return validation until explicitly completed.
    template = ws.json_bytes({
        'format': advisory.RETURN, 'packet_sha256': pin,
        'items': [{'item': i['item'], 'review_order': None, 'state': None,
                   'suggested_step': None, 'rationale': '', 'uncertainty': ''}
                  for i in packet['items']],
    })
    receipt = queue._digest({
        'format': PROMPT_FORMAT, 'packet_sha256': pin,
        'selected_item_count': len(packet['items']),
        'files': {PROMPT_FILES[0]: collector.sha(prompt), PROMPT_FILES[1]: collector.sha(template)},
        'source_provenance_verified': False, 'external_distribution_authorized': False,
        'execution_authorized': False,
    }, PROMPT_PIN)
    require(read_packet(path, pin)[0] == raw, 'Original packet changed during preparation')
    return (prompt, template, ws.json_bytes(receipt)), receipt


def _response_values(path, pin, response_path, raw_pin):
    require(ab.pin(raw_pin), 'Independent original response byte digest required')
    raw, packet = read_packet(path, pin)
    original = batch._private_bytes(response_path, advisory.MAX_RETURN)
    require(collector.sha(original) == raw_pin, 'Original response bytes changed')
    response = collector.decode(original)
    canonical_pin = ab.digest(response)
    validated = advisory.validate_response(packet, pin, response, canonical_pin)
    canonical = ws.json_bytes(response)
    require(len(canonical) <= advisory.MAX_RETURN, 'Normalized response exceeds byte budget')
    receipt = queue._digest({
        'format': RETURN_FORMAT, 'packet_sha256': pin,
        'original_response_bytes_sha256': raw_pin,
        'canonical_response_bytes_sha256': collector.sha(canonical),
        'canonical_response_sha256': canonical_pin,
        'selected_item_count': len(validated),
        'insufficient_context_count': sum(r['state'] == 'insufficient_context'
                                          for r in validated.values()),
        'source_provenance_verified': False, 'semantic_advice_verified': False,
        'reviewer_identity_verified': False, 'execution_authorized': False,
        'original_decisions_overridden': False,
    }, RETURN_PIN)
    require(read_packet(path, pin)[0] == raw
            and batch._private_bytes(response_path, advisory.MAX_RETURN) == original,
            'Original exchange inputs changed during validation')
    return (canonical, ws.json_bytes(receipt)), receipt


def _operate(compute, protected, names, field, target, expected, verify, confirmed):
    require(confirmed is True and ab.pin(expected), 'Explicit local operation and independent preview pin required')
    target = Path(target)
    output.disjoint_outputs([target], protected)
    if verify:
        ws.private_dir(target)
    else:
        ws.private_dir(target.parent)
        require(not target.exists() and not target.is_symlink(),
                'Use a new exclusive local exchange directory')
    values, receipt = compute()
    require(receipt[field] == expected, 'Original exchange preview changed')
    if not verify:
        target.mkdir(mode=0o700)
        for name, raw in zip(names, values):
            collector.save(target / name, raw)
    ws.exact_names(target, names)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(names, values)), 'Saved exchange differs from exact recomputation')
    return receipt


def preview_prompt(path, pin, *, confirmed=False):
    require(confirmed is True, 'Explicit local preparation required')
    return _prompt_values(path, pin)[1]


def export_prompt(path, pin, target, expected, *, confirmed=False):
    return _operate(lambda: _prompt_values(path, pin), [path], PROMPT_FILES, PROMPT_PIN,
                    target, expected, False, confirmed)


def verify_prompt(path, pin, target, expected, *, confirmed=False):
    return _operate(lambda: _prompt_values(path, pin), [path], PROMPT_FILES, PROMPT_PIN,
                    target, expected, True, confirmed)


def preview_return(path, pin, response_path, raw_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit local validation required')
    return _response_values(path, pin, response_path, raw_pin)[1]


def export_return(path, pin, response_path, raw_pin, target, expected, *, confirmed=False):
    return _operate(lambda: _response_values(path, pin, response_path, raw_pin),
                    [path, response_path], RETURN_FILES, RETURN_PIN, target, expected, False, confirmed)


def verify_return(path, pin, response_path, raw_pin, target, expected, *, confirmed=False):
    return _operate(lambda: _response_values(path, pin, response_path, raw_pin),
                    [path, response_path], RETURN_FILES, RETURN_PIN, target, expected, True, confirmed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for kind in ('prompt', 'return'):
        for operation in ('preview', 'export', 'verify'):
            p = commands.add_parser(operation + '-' + kind)
            p.add_argument('--packet', type=Path, required=True)
            p.add_argument('--packet-sha256', required=True)
            p.add_argument('--confirm-local', action='store_true', required=True)
            if kind == 'return':
                p.add_argument('--response', type=Path, required=True)
                p.add_argument('--response-bytes-sha256', required=True)
            if operation != 'preview':
                p.add_argument('--bundle', type=Path, required=True)
                p.add_argument('--bundle-sha256', required=True)
    p = commands.add_parser('response-digest')
    p.add_argument('--response', type=Path, required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'response-digest':
            print(collector.sha(batch._private_bytes(a.response, advisory.MAX_RETURN)))
            return 0
        operation, kind = a.command.split('-')
        args = [a.packet, a.packet_sha256]
        if kind == 'return':
            args.extend([a.response, a.response_bytes_sha256])
        if operation != 'preview':
            args.extend([a.bundle, a.bundle_sha256])
        functions = {
            'preview-prompt': preview_prompt, 'export-prompt': export_prompt,
            'verify-prompt': verify_prompt, 'preview-return': preview_return,
            'export-return': export_return, 'verify-return': verify_return,
        }
        receipt = functions[a.command](*args, confirmed=True)
        print(receipt[PROMPT_PIN if kind == 'prompt' else RETURN_PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory exchange refused; inspect exact packet and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
