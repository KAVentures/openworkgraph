"""Unified private preparation for an approved matched enterprise pilot.

Compose original excerpt, request, enrollment and suite contracts without
selecting evidence, invoking providers or granting permission. Preflight
writes nothing. Preparation requires the exact independent preflight pin.
Finalization still requires the original joint source registration.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_context_evidence as evidence
from . import task_context_pilot_enrollment as enrollment
from . import task_context_pilot_gate as gate
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_requests as requests
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

PLAN = 'openworkgraph.task-context-unified-preparation-plan.v1'
RECEIPT = 'openworkgraph.task-context-unified-preparation-receipt.v1'
FINAL = 'openworkgraph.task-context-unified-preparation-final.v1'
FIELDS = ('context_plan', 'request_plan', 'enrollment_plan')
INPUT_PATHS = ('artifacts', 'instruction', 'sources')
PLAN_FILES = tuple(k.replace('_', '-') + '.json' for k in FIELDS)
BASE_FILES = ('contexts', 'requests', 'members', 'preparation-plan.json', 'preparation-receipt.json',
              *PLAN_FILES, 'context-export.json', 'request-export.json', 'enrollment-receipt.json')
FINAL_FILES = ('suite.json', 'input-lineage-pins.json', 'finalization.json')
require = ab.require


def _paths(paths):
    gate.exact(paths, INPUT_PATHS, 'original approved input paths')
    result = {k: Path(v) for k, v in paths.items()}
    for key, path in result.items():
        output.disjoint_outputs([path], [v for k, v in result.items() if k != key])
    return result


def _common_sources(spec, root):
    root = ws.private_dir(root)
    ids = [row['case_id'] for row in spec['cases']]
    ws.exact_names(root, ids)
    result, total = {}, 0
    for cid in ids:
        folder = ws.private_dir(root / cid)
        ws.exact_names(folder, ['source.bin'])
        raw = batch._private_bytes(folder / 'source.bin', ws.MAX_SOURCE)
        total += len(raw)
        require(total <= enrollment.MAX_TOTAL_BYTES, 'Common source input budget exceeded')
        result[cid] = raw
    return result


def _derive(spec, evidence_spec, paths):
    paths = _paths(paths)
    member_specs = enrollment._specification(spec)
    raw = evidence._read(spec, evidence_spec, paths['artifacts'])
    cp, context_files = evidence._derive(spec, evidence_spec, raw)
    # Use the exact output of the existing renderer as the input of the
    # existing request constructor. No alternate format is introduced.
    contexts = {cid: {a: row[a + '.context'] for a in ab.ARMS}
                for cid, row in context_files.items()}
    instruction = batch._private_bytes(paths['instruction'], requests.MAX_INSTRUCTION)
    requests._text(instruction, requests.MAX_INSTRUCTION)
    require(sum(len(v) for row in contexts.values() for v in row.values()) + len(instruction)
            <= requests.MAX_TOTAL_BYTES, 'Approved context input budget exceeded')
    rp, request_files = requests._derive(spec, member_specs, instruction, contexts)
    common = _common_sources(spec, paths['sources'])
    total = sum(len(v) for v in common.values()) * len(member_specs)
    require(total <= enrollment.MAX_TOTAL_BYTES, 'Enrollment replicated input budget exceeded')
    data = {}
    for mid, member_spec in member_specs.items():
        inputs = {}
        for cid, files in request_files[mid].items():
            total += sum(len(v) for v in files.values())
            require(total <= enrollment.MAX_TOTAL_BYTES, 'Enrollment input budget exceeded')
            inputs[cid] = {'source.bin': common[cid], **files}
        ws.validate_inputs(member_spec, inputs)
        data[mid] = inputs
    ep = enrollment._derive(spec, member_specs, data, total)
    plans = dict(zip(FIELDS, (cp, rp, ep)))
    body = {
        'format': PLAN, 'enrollment_specification_sha256': ab.digest(spec),
        'evidence_specification_sha256': ab.digest(evidence_spec),
        'context_plan_sha256': cp['context_plan_sha256'],
        'request_plan_sha256': rp['request_plan_sha256'],
        'enrollment_sha256': ep['enrollment_sha256'],
        'common_case_count': ep['common_case_count'], 'unique_holdout_cases': ep['unique_holdout_cases'],
        'planned_provider_slots': ep['planned_provider_slots'],
        'provider_count': len(ep['members']), 'evidence_scope': ep['evidence_scope'],
        'review_mode': ep['review_mode'],
        'context_bytes': cp['total_context_bytes'], 'request_bytes': rp['total_request_bytes'],
        'replicated_workspace_input_bytes': total,
        'joint_source_registration_required': ep['evidence_scope'] == 'joint_required',
        'semantic_coverage_verified': False, 'provider_transmission_verified': False,
        'execution_authorized': False,
    }
    result = {**body, 'unified_preparation_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result, plans


def preflight(spec, evidence_spec, paths, *, confirmed=False):
    """Derive all three exact original plans in memory, without writing inputs."""
    require(confirmed is True, 'Explicit private preparation preflight required')
    result, plans = _derive(spec, evidence_spec, paths)
    require(_derive(spec, evidence_spec, paths) == (result, plans),
            'Original approved preparation changed during preflight')
    return result


def _verify_plan(spec, evidence_spec, paths, plan, pin):
    require(isinstance(plan, dict) and ab.pin(pin) and plan.get('unified_preparation_sha256') == pin
            and ab.digest({k: v for k, v in plan.items() if k != 'unified_preparation_sha256'}) == pin,
            'Unified preparation plan or independent digest changed')
    expected, plans = _derive(spec, evidence_spec, paths)
    require(ws.same_json(expected, plan), 'Original preparation no longer reproduces')
    return plans


def _save(root, name, value):
    collector.save(root / name, ws.json_bytes(value))


def _read(root, name):
    return collector.decode(batch._private_bytes(root / name, ws.MAX_JSON))


def _receipt(plan, pin, receipts):
    cp, rp, ep = receipts
    body = {'format': RECEIPT, 'unified_preparation_sha256': pin,
            'context_export_sha256': cp['context_export_sha256'],
            'request_export_sha256': rp['request_export_sha256'],
            'enrollment_preparation_sha256': ep['preparation_sha256'],
            'prepared_members': ep['prepared_members'],
            'joint_source_registration_required': plan['joint_source_registration_required'],
            'suite_frozen': False, 'atomic_preparation_verified': False,
            'provider_transmission_verified': False, 'execution_authorized': False}
    return {**body, 'unified_preparation_receipt_sha256': ab.digest(body)}


def _verify_exports(spec, es, paths, root, plan, pin, plans):
    require(ws.same_json(_read(root, 'preparation-plan.json'), plan),
            'Retained unified preparation plan changed')
    for k, name in zip(FIELDS, PLAN_FILES):
        require(ws.same_json(_read(root, name), plans[k]), 'Retained original stage plan changed')
    cp = evidence.verify(spec, es, paths['artifacts'], plans['context_plan'],
                         plan['context_plan_sha256'], root / 'contexts', confirmed=True)
    rp = requests.verify(spec, paths['instruction'], root / 'contexts', plans['request_plan'],
                         plan['request_plan_sha256'], root / 'requests', confirmed=True)
    ep = enrollment.preflight(spec, paths['sources'], root / 'requests', confirmed=True)
    require(ws.same_json(ep, plans['enrollment_plan']), 'Original enrollment changed')
    require(ws.same_json(cp, _read(root, 'context-export.json'))
            and ws.same_json(rp, _read(root, 'request-export.json')), 'Retained export receipt changed')
    # Reconstruct the original enrollment preparation receipt from its
    # exact contract rather than trust a self-consistent saved receipt.
    body = {'format': enrollment.RECEIPT, 'enrollment_sha256': plan['enrollment_sha256'],
            'prepared_members': [{'member_id': m['member_id'], 'workspace_sha256': m['workspace_sha256']}
                                 for m in ep['members']],
            'prepared_member_count': len(ep['members']),
            'joint_source_registration_required': plan['joint_source_registration_required'],
            'suite_frozen': False, 'atomic_preparation_verified': False,
            'execution_authorized': False}
    er = {**body, 'preparation_sha256': ab.digest(body)}
    require(ws.same_json(er, _read(root, 'enrollment-receipt.json')),
            'Retained original enrollment receipt changed')
    return _receipt(plan, pin, (cp, rp, er))


def prepare(spec, es, paths, plan, pin, destination, *, confirmed=False):
    require(confirmed is True, 'Explicit private matched pilot preparation required')
    paths = _paths(paths)
    plans = _verify_plan(spec, es, paths, plan, pin)
    destination = Path(destination)
    ws.private_dir(destination.parent)
    output.disjoint_outputs([destination], list(paths.values()))
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive preparation directory')
    destination.mkdir(mode=0o700)
    cp = evidence.export(spec, es, paths['artifacts'], plans['context_plan'], plan['context_plan_sha256'],
                         destination / 'contexts', confirmed=True)
    rp = requests.export(spec, paths['instruction'], destination / 'contexts', plans['request_plan'],
                         plan['request_plan_sha256'], destination / 'requests', confirmed=True)
    ep = enrollment.prepare(spec, paths['sources'], destination / 'requests', plans['enrollment_plan'],
                            plan['enrollment_sha256'], destination / 'members', confirmed=True)
    for k, name in zip(FIELDS, PLAN_FILES):
        _save(destination, name, plans[k])
    for name, value in (('preparation-plan.json', plan), ('context-export.json', cp),
                        ('request-export.json', rp), ('enrollment-receipt.json', ep)):
        _save(destination, name, value)
    result = _receipt(plan, pin, (cp, rp, ep))
    require(_verify_exports(spec, es, paths, destination, plan, pin, plans) == result
            and _verify_plan(spec, es, paths, plan, pin) == plans,
            'Original stage exports changed during preparation')
    enrollment._verify_workspaces(destination / 'members', plans['enrollment_plan'],
                                  plan['enrollment_sha256'], registered=False)
    _save(destination, 'preparation-receipt.json', result)
    ws.exact_names(destination, BASE_FILES)
    return result


def _prepared(spec, es, paths, plan, pin, root, receipt_pin, *, finalized=False):
    root = ws.private_dir(root)
    paths = _paths(paths)
    output.disjoint_outputs([root], list(paths.values()))
    ws.exact_names(root, BASE_FILES + FINAL_FILES if finalized else BASE_FILES)
    plans = _verify_plan(spec, es, paths, plan, pin)
    expected = _verify_exports(spec, es, paths, root, plan, pin, plans)
    require(ab.pin(receipt_pin) and expected['unified_preparation_receipt_sha256'] == receipt_pin
            and ws.same_json(expected, _read(root, 'preparation-receipt.json')),
            'Prepared bundle receipt or independent digest changed')
    return root, paths, plans


def _lineage(spec, es, paths, root, plans, frozen, *, source_inputs, options):
    pins = {'context_sha256': plans['context_plan']['context_plan_sha256'],
            'request_sha256': plans['request_plan']['request_plan_sha256'],
            'enrollment_sha256': plans['enrollment_plan']['enrollment_sha256'],
            'suite_sha256': frozen['suite_sha256']}
    roots = {m['member_id']: root / 'members' / m['member_id'] / 'workspace'
             for m in frozen['members']}
    locations = {**paths, 'contexts': root / 'contexts', 'requests': root / 'requests'}
    audit = lineage.audit(roots, frozen, spec, es, *(plans[k] for k in FIELDS),
                          pins, locations, source_inputs=source_inputs, options=options, confirmed=True)
    return pins, audit


def _final(plan, receipt_pin, pins, audit):
    body = {'format': FINAL, 'unified_preparation_sha256': plan['unified_preparation_sha256'],
            'unified_preparation_receipt_sha256': receipt_pin,
            'suite_sha256': pins['suite_sha256'], 'input_lineage_sha256': audit['input_lineage_sha256'],
            'input_lineage_pins': pins, 'evidence_scope': plan['evidence_scope'],
            'planned_provider_slots': plan['planned_provider_slots'],
            'original_suite_frozen': True, 'prospective_registration_verified': False,
            'provider_transmission_verified': False, 'execution_authorized': False}
    return {**body, 'unified_finalization_sha256': ab.digest(body)}


def finalize(spec, es, paths, plan, pin, root, receipt_pin, registration_pins=None, *,
             options=None, confirmed=False):
    require(confirmed is True, 'Explicit original matched suite finalization required')
    root, paths, plans = _prepared(spec, es, paths, plan, pin, root, receipt_pin)
    frozen = enrollment.finalize(root / 'members', plans['enrollment_plan'],
                                 plan['enrollment_sha256'], registration_pins,
                                 options=options, confirmed=True)
    _, _, sources = suite._load_members(frozen['specification'], root / 'members')
    pins, audit = _lineage(spec, es, paths, root, plans, frozen, source_inputs=sources, options=options)
    require(enrollment.finalize(root / 'members', plans['enrollment_plan'], plan['enrollment_sha256'],
                                registration_pins, options=options, confirmed=True) == frozen,
            'Original suite changed during finalization')
    result = _final(plan, receipt_pin, pins, audit)
    _save(root, 'suite.json', frozen)
    _save(root, 'input-lineage-pins.json', pins)
    _save(root, 'finalization.json', result)
    ws.exact_names(root, BASE_FILES + FINAL_FILES)
    return result


def verify(spec, es, paths, plan, pin, root, receipt_pin, final_pin, *,
           reviewing=False, options=None, confirmed=False):
    """Verify immutable prepared inputs after finalization, even after attempts."""
    require(confirmed is True, 'Explicit private finalized preparation verification required')
    root, paths, plans = _prepared(spec, es, paths, plan, pin, root, receipt_pin, finalized=True)
    frozen = _read(root, 'suite.json')
    _, _, sources = suite._load_members(frozen['specification'], root / 'members', reviewing=reviewing)
    if sources is not None:
        sources = {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
                   for mid, row in sources.items()}
    pins, audit = _lineage(spec, es, paths, root, plans, frozen, source_inputs=sources, options=options)
    result = _final(plan, receipt_pin, pins, audit)
    require(ab.pin(final_pin) and result['unified_finalization_sha256'] == final_pin
            and ws.same_json(result, _read(root, 'finalization.json'))
            and ws.same_json(pins, _read(root, 'input-lineage-pins.json')),
            'Original finalized preparation or independent finalization digest changed')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preflight', 'prepare', 'finalize', 'verify'):
        p = sub.add_parser(name)
        for flag in ('enrollment-spec', 'evidence-spec', *INPUT_PATHS):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'preflight':
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--plan', type=Path, required=True)
            p.add_argument('--plan-sha256', required=True)
            p.add_argument('--bundle', type=Path, required=True)
        if name in ('finalize', 'verify'):
            p.add_argument('--receipt-sha256', required=True)
        if name == 'finalize':
            p.add_argument('--registration-pins', type=Path)
        if name == 'verify':
            p.add_argument('--finalization-sha256', required=True)
            p.add_argument('--review-ready', action='store_true')
    a = parser.parse_args(argv)
    try:
        paths = {k: getattr(a, k) for k in INPUT_PATHS}
        protected = [a.enrollment_spec, a.evidence_spec, *paths.values()]
        spec, es = lineage._json(a.enrollment_spec), lineage._json(a.evidence_spec)
        if a.command == 'preflight':
            output.disjoint_outputs([a.output], protected)
            ws.private_dir(a.output.parent)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive plan')
            result = preflight(spec, es, paths, confirmed=True)
            collector.save(a.output, ws.json_bytes(result))
            pin = result['unified_preparation_sha256']
        else:
            protected.append(a.plan)
            output.disjoint_outputs([a.bundle], protected)
            plan = lineage._json(a.plan)
            args = (spec, es, paths, plan, a.plan_sha256, a.bundle)
            if a.command == 'prepare':
                result = prepare(*args, confirmed=True)
                pin = result['unified_preparation_receipt_sha256']
            else:
                options, _ = source._local_checkers() if plan['evidence_scope'] == 'joint_required' else (None, None)
                if a.command == 'finalize':
                    if a.registration_pins is not None:
                        output.disjoint_outputs([a.bundle], [a.registration_pins])
                    registration = None if a.registration_pins is None else lineage._json(a.registration_pins)
                    result = finalize(*args, a.receipt_sha256, registration, options=options, confirmed=True)
                else:
                    result = verify(*args, a.receipt_sha256, a.finalization_sha256,
                                    reviewing=a.review_ready, options=options, confirmed=True)
                pin = result['unified_finalization_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Unified preparation refused or interrupted; inspect original inputs and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
