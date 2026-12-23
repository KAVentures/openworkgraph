"""Import customer-operated AI attempt artifacts without invoking any model.

The existing ablation scorer, economics and case-level gates are reused.
An exact file digest is not proof of what a provider actually received.
External and loopback attempt stores are intentionally not interchangeable.
"""
import argparse
from pathlib import Path
import re

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_economics as econ
from . import task_context_pilot_gate as gate
from . import task_context_pilot_replay as replay

PROFILE = 'openworkgraph.task-context-external-profile.v1'
RECEIPT = 'openworkgraph.task-context-external-attempt.v1'
RESULT = 'openworkgraph.task-context-external-review.v1'
FORMATS = ('plain_utf8', 'openai_chat_json')
REQUEST_BASES = ('prepared_input_only', 'declared_provider_request_export')
RESPONSE_BASES = ('operator_transcript', 'declared_provider_response_export')
STATUSES = ('completed', 'failed', 'timeout')
LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}\Z')
require = ab.require


def label(value):
    return isinstance(value, str) and LABEL.fullmatch(value) is not None


def freeze_profile(plan, plan_pin, spec):
    econ.validate_plan(plan, plan_pin)
    gate.exact(spec, ('provider', 'client', 'artifact_format', 'request_basis', 'response_basis'), 'external profile')
    require(label(spec['provider']) and label(spec['client']) and spec['artifact_format'] in FORMATS
            and spec['request_basis'] in REQUEST_BASES and spec['response_basis'] in RESPONSE_BASES,
            'Invalid external capture profile')
    require(spec['artifact_format'] != 'plain_utf8' or spec['response_basis'] == 'operator_transcript',
            'Plain text is an operator transcript, not an authenticated provider envelope')
    body = {'format': PROFILE, 'plan_sha256': plan_pin, 'model_id': plan['settings']['model_id'],
            'settings_sha256': plan['settings']['settings_sha256'], 'profile': dict(spec),
            'transport_attested': False, 'model_identity_verified': False,
            'execution_authorized': False}
    return {**body, 'profile_sha256': ab.digest(body)}


def validate_profile(plan, plan_pin, profile, profile_pin):
    require(isinstance(profile, dict) and ab.pin(profile_pin)
            and profile == freeze_profile(plan, plan_pin, profile['profile'])
            and profile['profile_sha256'] == profile_pin
            and ab.digest({k: v for k, v in profile.items() if k != 'profile_sha256'}) == profile_pin,
            'External profile changed')


def validate_outcome(status, elapsed_ms, raw, fmt, model):
    require(status in STATUSES and (elapsed_ms is None or gate.integer(elapsed_ms, 0, 10**9)),
            'Invalid declared disposition or duration')
    require(raw is None or isinstance(raw, bytes) and 0 < len(raw) <= collector.MAX_REPLY,
            'Invalid external response size')
    if status != 'completed':
        return None
    require(raw is not None, 'Completed attempt requires exact external response bytes')
    if fmt == 'plain_utf8':
        value = raw.decode('utf-8')
        require(bool(value.strip()) and '\x00' not in value, 'Invalid text transcript')
        return raw
    return collector.completion(raw, model)


def receipt_for(plan, plan_pin, slot, profile, profile_pin, status, elapsed_ms, request, response, output):
    body = {'format': RECEIPT, 'plan_sha256': plan_pin, 'profile_sha256': profile_pin,
            **{k: slot[k] for k in ('slot_id', 'request_sha256', 'source_state_sha256')},
            **plan['settings'], 'status': status, 'elapsed_ms': elapsed_ms,
            'request_bytes': len(request), 'response_bytes': None if response is None else len(response),
            'response_sha256': None if response is None else collector.sha(response),
            'output_sha256': None if output is None else collector.sha(output),
            'request_basis': profile['profile']['request_basis'],
            'response_basis': profile['profile']['response_basis'],
            'operator_declared_capture': True, 'transport_attested': False,
            'model_identity_verified': False, 'inference_location_verified': False,
            'execution_order_verified': False, 'execution_authorized': False}
    return {**body, 'receipt_sha256': ab.digest(body)}


def record(plan, plan_pin, profile, profile_pin, root, slot_id, request, status, response=None,
           elapsed_ms=None, *, confirmed=False):
    require(confirmed is True, 'Explicit local artifact import confirmation required')
    validate_profile(plan, plan_pin, profile, profile_pin)
    slot = collector.slot_for(plan, plan_pin, slot_id)
    require(isinstance(request, bytes) and 0 < len(request) <= collector.MAX_REQUEST
            and collector.sha(request) == slot['request_sha256'], 'Exact frozen request artifact required')
    output = validate_outcome(status, elapsed_ms, response, profile['profile']['artifact_format'],
                              plan['settings']['model_id'])
    require(output is None or len(output) <= collector.MAX_REPLY, 'Output exceeds bound')
    root = collector.root_dir(root)
    # The profile is external; import order is not asserted to be execution order.
    dest = root / slot_id
    receipt = receipt_for(plan, plan_pin, slot, profile, profile_pin, status, elapsed_ms,
                          request, response, output)
    dest.mkdir(mode=0o700)
    collector.save(dest / 'request.json', request)
    if response is not None:
        collector.save(dest / 'response.bin', response)
    if output is not None:
        collector.save(dest / 'output.txt', output)
    collector.save(dest / 'external-receipt.json', collector.encode(receipt))
    return receipt


def present(path):
    # A dangling symlink is still an unexpected path.
    replay.note(path)
    return path.exists() or path.is_symlink()


def read_response_usage(raw, fmt, model):
    if raw is None or fmt != 'openai_chat_json':
        return None, None
    try:
        value = collector.decode(raw)
        if isinstance(value, dict) and value.get('model') == model:
            return model, value.get('usage')
    except (ValueError, TypeError, RecursionError, OverflowError):
        pass
    return None, None


def inventory(plan, plan_pin, profile, profile_pin, root):
    validate_profile(plan, plan_pin, profile, profile_pin)
    root = collector.root_dir(root)
    slots = {s['slot_id']: s for s in plan['slots']}
    require(all(p.name in slots and p.is_dir() and not p.is_symlink() for p in root.iterdir()),
            'Use a separate external run directory with exact planned slot directories only')
    rows, interrupted, snapshots, receipts = [], [], [], []
    fmt = profile['profile']['artifact_format']
    model = plan['settings']['model_id']
    for sid, slot in slots.items():
        dest = root / sid
        if not present(dest):
            continue
        require(dest.is_dir() and not dest.is_symlink(), 'Invalid external attempt directory')
        manifest = dest / 'external-receipt.json'
        if not present(manifest):
            # Never mistake an ordinary loopback attempt for an external import.
            require(not present(dest / 'receipt.json') and not present(dest / 'started.json'),
                    'Loopback attempt directory is not an external artifact')
            interrupted.append(sid)
            continue
        saved = collector.decode(collector.load(manifest, collector.MAX_MANIFEST))
        require(isinstance(saved, dict) and saved.get('format') == RECEIPT, 'Invalid external receipt')
        request = collector.load(dest / 'request.json', collector.MAX_REQUEST)
        require(collector.sha(request) == slot['request_sha256'], 'Frozen external request changed')
        response = collector.load(dest / 'response.bin', collector.MAX_REPLY) if present(dest / 'response.bin') else None
        output = validate_outcome(saved.get('status'), saved.get('elapsed_ms'), response, fmt, model)
        expected = receipt_for(plan, plan_pin, slot, profile, profile_pin, saved['status'],
                               saved['elapsed_ms'], request, response, output)
        require(saved == expected and ab.digest({k: v for k, v in saved.items()
                                                if k != 'receipt_sha256'}) == expected['receipt_sha256'],
                'External attempt receipt changed')
        if output is not None:
            require(collector.load(dest / 'output.txt', collector.MAX_REPLY) == output,
                    'External output changed')
        else:
            require(not present(dest / 'output.txt'), 'Failed external attempt cannot have graded output')
        allowed = {'request.json', 'external-receipt.json'}
        if response is not None:
            allowed.add('response.bin')
        if output is not None:
            allowed.add('output.txt')
        require({p.name for p in dest.iterdir()} == allowed, 'Unexpected external attempt file')
        lineage = {**{k: slot[k] for k in ('slot_id', 'request_sha256', 'source_state_sha256')}, **plan['settings']}
        rows.append({**lineage, 'status': saved['status'], 'output_sha256': saved['output_sha256']})
        response_model, usage = read_response_usage(response, fmt, model)
        snapshots.append({'slot_id': sid, 'request_sha256': slot['request_sha256'],
                          'request_bytes': saved['request_bytes'], 'response_sha256': saved['response_sha256'],
                          'response_bytes': saved['response_bytes'], 'response_model': response_model,
                          'response_usage': usage, 'elapsed_ms': saved['elapsed_ms']})
        receipts.append(saved)
    return {'rows': rows, 'interrupted': interrupted, 'snapshots': snapshots, 'receipts': receipts}


def review_template(plan, plan_pin, profile, profile_pin, root):
    current = inventory(plan, plan_pin, profile, profile_pin, root)
    return {r['slot_id']: {'reviewer_id': None, 'output_sha256': r['output_sha256'],
                           'task_success': None, 'consequential_wrong_action': None, 'wrong_assumptions': None}
            for r in current['rows'] if r['status'] == 'completed'}


def evaluate(plan, plan_pin, profile, profile_pin, root, materials, reviews, costs, costs_pin,
             criteria, criteria_pin):
    validate_profile(plan, plan_pin, profile, profile_pin)
    require(criteria == gate.freeze(plan, plan_pin, materials, criteria['thresholds'])
            and criteria['criteria_sha256'] == criteria_pin, 'Frozen pilot criteria changed')
    blind.approved_cases(plan, materials)
    require(costs.get('provider') == profile['profile']['provider'], 'Cost provider differs from frozen profile')
    current = inventory(plan, plan_pin, profile, profile_pin, root)
    slots = {s['slot_id']: s for s in plan['slots']}
    completed = {r['slot_id'] for r in current['rows'] if r['status'] == 'completed'}
    require(isinstance(reviews, dict) and set(reviews) == completed, 'Review every completed external output exactly once')
    for sid, item in reviews.items():
        require(isinstance(item, dict) and item.get('reviewer_id') != materials[slots[sid]['case_id']]['ground_truth_reviewer_id'],
                'Declared output reviewer must differ from ground-truth reviewer')
    attempts = [{**r, 'review': reviews.get(r['slot_id'])} for r in current['rows']]
    # Existing scorer and accounting consume the same normalized population.
    # The external wrapper retains the separate provenance and does not attest it.
    collected = {'format': 'openworkgraph.task-context-collected-evaluation.v1',
                 'report': ab.score(plan, plan_pin, attempts), 'interrupted_slot_ids': current['interrupted'],
                 'attempts': attempts, 'transport_attested': False}
    economics = econ.analyze(plan, plan_pin, collected, current['snapshots'], costs, costs_pin)
    decision = gate.assess(plan, plan_pin, materials, criteria, criteria_pin, economics)
    require(inventory(plan, plan_pin, profile, profile_pin, root) == current, 'External artifact inventory changed during evaluation')
    body = {'format': RESULT, 'plan_sha256': plan_pin, 'profile_sha256': profile_pin,
            'profile': profile['profile'], 'review_input_sha256': ab.digest(reviews),
            'external_receipt_inventory_sha256': ab.digest(current['receipts']),
            'receipt_pins': {r['slot_id']: r['receipt_sha256'] for r in current['receipts']},
            'planned_slots': len(slots), 'recorded_attempts': len(attempts),
            'interrupted_slot_ids': current['interrupted'], 'economics': economics, 'decision': decision,
            'model_invoked_by_importer': False, 'transport_attested': False,
            'actual_request_transmission_verified': False, 'model_identity_verified': False,
            'execution_order_verified': False, 'reviewer_independence_verified': False,
            'blinding_verified': False, 'billing_verified': False, 'execution_authorized': False,
            'interpretation': 'Operator-supplied external artifacts, not provider-attested runs. '
                              'Request bytes may be prepared inputs rather than actual transmitted bytes; '
                              'the reviewed response may be a selected transcript. No causal benefit or deployment permission is established.'}
    result = {**body, 'review_sha256': ab.digest(body)}
    require(len(collector.encode(result)) <= econ.MAX_BYTES, 'External review exceeds byte budget')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'record', 'review-template', 'review'):
        p = commands.add_parser(name)
        p.add_argument('--plan', type=Path, required=True)
        p.add_argument('--plan-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--spec', type=Path, required=True)
        else:
            p.add_argument('--profile', type=Path, required=True)
            p.add_argument('--profile-sha256', required=True)
            p.add_argument('--directory', type=Path, required=True)
        if name == 'record':
            p.add_argument('--slot', required=True)
            p.add_argument('--request', type=Path, required=True)
            p.add_argument('--response', type=Path)
            p.add_argument('--status', choices=STATUSES, required=True)
            p.add_argument('--elapsed-ms', type=int)
        else:
            p.add_argument('--output', type=Path, required=True)
        if name == 'review':
            for arg in ('materials', 'reviews', 'costs', 'criteria'):
                p.add_argument('--' + arg, type=Path, required=True)
            for arg in ('costs-sha256', 'criteria-sha256'):
                p.add_argument('--' + arg, required=True)
    a = parser.parse_args(argv)
    def load(path):
        return collector.decode(collector.load(path, collector.MAX_MANIFEST))
    try:
        plan = load(a.plan)
        if a.command == 'freeze':
            result = freeze_profile(plan, a.plan_sha256, load(a.spec))
        else:
            profile = load(a.profile)
            base = (plan, a.plan_sha256, profile, a.profile_sha256, a.directory)
            if a.command == 'record':
                receipt = record(*base, a.slot, collector.load(a.request, collector.MAX_REQUEST), a.status,
                                 collector.load(a.response, collector.MAX_REPLY) if a.response else None,
                                 a.elapsed_ms, confirmed=True)
                print(receipt['receipt_sha256'])
                return 0
            if a.command == 'review-template':
                result = review_template(*base)
            else:
                result = evaluate(*base, load(a.materials), load(a.reviews), load(a.costs), a.costs_sha256,
                                  load(a.criteria), a.criteria_sha256)
        collector.save(a.output, collector.encode(result))
        if a.command != 'review-template':
            print(result['profile_sha256'] if a.command == 'freeze' else result['review_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'External artifact import refused; check independent pins, private files and declared disposition.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
