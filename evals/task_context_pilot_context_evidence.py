"""Assemble exact approved context excerpts from retained local evidence.

The coordinator declares the artifact population and all arm decisions.
Only selected UTF-8 byte ranges enter the model-facing context. Declared
common baseline excerpts must match across arms. No retrieval, automatic
selection, consent verification, source truth, or execution authority.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_enrollment as enrollment
from . import task_context_pilot_gate as gate
from . import task_context_pilot_requests as requests
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-evidence-context-spec.v1'
PLAN = 'openworkgraph.task-context-evidence-context-plan.v1'
RECEIPT = 'openworkgraph.task-context-evidence-context-receipt.v1'
CONTEXT = 'openworkgraph.task-context-selected-excerpts.v1'
ROLES = ('common_baseline', 'observed_work', 'reviewed_knowledge', 'other_approved')
STATES = ('included', 'omitted', 'unavailable')
MAX_ARTIFACT = 1024 * 1024
MAX_ARTIFACTS_PER_CASE = 64
MAX_ARTIFACTS = 2000
MAX_RANGES_PER_ARTIFACT = 32
MAX_TOTAL_RANGES = 12000
MAX_TOTAL_BYTES = enrollment.MAX_TOTAL_BYTES
require = ab.require


def _text(value, maximum):
    require(isinstance(value, str) and bool(value.strip()) and '\x00' not in value
            and len(value.encode('utf-8')) <= maximum, 'Invalid declared evidence text')


def _specification(enrollment_spec, spec):
    enrollment._specification(enrollment_spec)
    gate.exact(spec, ('format', 'enrollment_specification_sha256', 'cases'), 'context evidence specification')
    require(spec['format'] == SPEC and spec['enrollment_specification_sha256'] == ab.digest(enrollment_spec),
            'Context specification differs from approved enrollment')
    rows = spec['cases']
    ids = [row['case_id'] for row in enrollment_spec['cases']]
    require(isinstance(rows, list) and len(rows) == len(ids), 'Declare evidence for every original case')
    count, ranges_count = 0, 0
    for cid, row in zip(ids, rows):
        gate.exact(row, ('case_id', 'artifacts', 'arms'), 'case evidence')
        require(row['case_id'] == cid, 'Case evidence must follow original enrollment order')
        artifacts = row['artifacts']
        require(isinstance(artifacts, list) and 1 <= len(artifacts) <= MAX_ARTIFACTS_PER_CASE,
                'Declare one to 64 evidence artifacts per case')
        count += len(artifacts)
        require(count <= MAX_ARTIFACTS, 'Evidence artifact count exceeds budget')
        seen, by_id = set(), {}
        for item in artifacts:
            gate.exact(item, ('artifact_id', 'declared_role', 'content_sha256', 'allowed_arms'),
                       'retained evidence artifact')
            aid = item['artifact_id']
            role, pin, allowed = item['declared_role'], item['content_sha256'], item['allowed_arms']
            require(ws.safe_case_id(aid) and aid.casefold() not in seen and role in ROLES,
                    'Invalid or duplicate evidence artifact ID or role')
            seen.add(aid.casefold())
            require(pin is None or ab.pin(pin), 'Invalid independent retained artifact digest')
            require(isinstance(allowed, list) and all(arm in ab.ARMS for arm in allowed)
                    and allowed == [arm for arm in ab.ARMS if arm in allowed],
                    'Allowed arms must be distinct and in canonical order')
            if role == 'common_baseline':
                require(allowed == list(ab.ARMS), 'Common baseline must be eligible in every arm')
            if role in ('observed_work', 'reviewed_knowledge'):
                require('control' not in allowed, 'Declared OWG-only evidence cannot enter control')
            by_id[aid] = item
        # The same bytes must not be relabeled as another artifact to bypass
        # allowed arms or count them twice in the local case population.
        pins = [a['content_sha256'] for a in artifacts if a['content_sha256'] is not None]
        require(len(pins) == len(set(pins)), 'Duplicate exact evidence content in one case')
        arms = row['arms']
        gate.exact(arms, ab.ARMS, 'case arm decisions')
        for arm in ab.ARMS:
            decisions = arms[arm]
            require(isinstance(decisions, list) and len(decisions) == len(artifacts),
                    'Declare every artifact disposition in every arm')
            seen_ids = set()
            for decision in decisions:
                gate.exact(decision, ('artifact_id', 'state', 'ranges', 'reason'), 'arm evidence decision')
                aid, state, ranges = decision['artifact_id'], decision['state'], decision['ranges']
                require(isinstance(aid, str) and aid in by_id and aid not in seen_ids and state in STATES,
                        'Unexpected or duplicate arm evidence decision')
                seen_ids.add(aid)
                item = by_id[aid]
                available = item['content_sha256'] is not None
                if state == 'included':
                    require(available and arm in item['allowed_arms'] and decision['reason'] is None,
                            'Included evidence must be retained and explicitly eligible')
                    require(isinstance(ranges, list) and 1 <= len(ranges) <= MAX_RANGES_PER_ARTIFACT,
                            'Included evidence needs exact bounded byte ranges')
                    ranges_count += len(ranges)
                    require(ranges_count <= MAX_TOTAL_RANGES, 'Evidence range count exceeds budget')
                    last_end = 0
                    for segment in ranges:
                        gate.exact(segment, ('start', 'end'), 'evidence byte range')
                        start, end = segment['start'], segment['end']
                        require(gate.integer(start, 0, MAX_ARTIFACT)
                                and gate.integer(end, 1, MAX_ARTIFACT)
                                and last_end <= start < end,
                                'Evidence ranges must be ordered, positive and nonoverlapping')
                        last_end = end
                else:
                    require(ranges == [] and (state == 'unavailable') == (not available),
                            'Unavailable and omitted evidence must remain distinct and have no ranges')
                    _text(decision['reason'], 1024)
            require(seen_ids == set(by_id), 'Missing arm artifact decision')
        # Keep the declared common baseline exactly the same in all arms.
        # Missing baseline material is allowed but remains unavailable.
        for item in artifacts:
            if item['declared_role'] != 'common_baseline':
                continue
            aid = item['artifact_id']
            choices = [next(d for d in arms[arm] if d['artifact_id'] == aid) for arm in ab.ARMS]
            expected = 'included' if item['content_sha256'] is not None else 'unavailable'
            require(all(d['state'] == expected for d in choices)
                    and all(d['ranges'] == choices[0]['ranges'] for d in choices),
                    'Common baseline must include identical retained ranges in every arm')
        baseline_orders = [[d['artifact_id'] for d in arms[arm]
                            if by_id[d['artifact_id']]['declared_role'] == 'common_baseline']
                           for arm in ab.ARMS]
        require(all(order == baseline_orders[0] for order in baseline_orders),
                'Common baseline relative ordering must match across arms')
    ws.json_bytes(spec)


def _read(enrollment_spec, spec, artifacts_root):
    _specification(enrollment_spec, spec)
    root = ws.private_dir(artifacts_root)
    ws.exact_names(root, [r['case_id'] for r in spec['cases']])
    data, total = {}, 0
    for row in spec['cases']:
        cid = row['case_id']
        folder = ws.private_dir(root / cid)
        retained = [a for a in row['artifacts'] if a['content_sha256'] is not None]
        ws.exact_names(folder, [a['artifact_id'] + '.txt' for a in retained])
        files = {}
        for item in retained:
            aid = item['artifact_id']
            raw = batch._private_bytes(folder / (aid + '.txt'), MAX_ARTIFACT)
            require(collector.sha(raw) == item['content_sha256'], 'Retained evidence bytes differ from independent pin')
            requests._text(raw, MAX_ARTIFACT)
            total += len(raw)
            require(total <= MAX_TOTAL_BYTES, 'Retained evidence byte budget exceeded')
            files[aid] = raw
        data[cid] = files
    return data


def _derive(enrollment_spec, spec, data):
    by_case, files, total = [], {}, 0
    for row in spec['cases']:
        cid = row['case_id']
        catalog = {a['artifact_id']: a for a in row['artifacts']}
        retained = data[cid]
        inventory = [{**item, 'bytes': len(retained[item['artifact_id']])
                      if item['artifact_id'] in retained else None} for item in row['artifacts']]
        case_contexts, summaries = {}, []
        for arm in ab.ARMS:
            decisions, entries, included_bytes = [], [], 0
            counts = dict.fromkeys(STATES, 0)
            for choice in row['arms'][arm]:
                aid, state = choice['artifact_id'], choice['state']
                counts[state] += 1
                item = catalog[aid]
                projected = {'artifact_id': aid, 'declared_role': item['declared_role'],
                             'state': state, 'reason': choice['reason'], 'ranges': []}
                if state == 'included':
                    raw = retained[aid]
                    excerpts = []
                    for segment in choice['ranges']:
                        start, end = segment['start'], segment['end']
                        require(end <= len(raw), 'Selected byte range exceeds retained evidence')
                        selected = raw[start:end]
                        text = requests._text(selected, MAX_ARTIFACT)
                        # Strict decoding rejects byte ranges that split UTF-8.
                        included_bytes += len(selected)
                        excerpts.append(text)
                        projected['ranges'].append({**segment, 'sha256': collector.sha(selected),
                                                    'bytes': len(selected)})
                    # Model-facing identifiers are ordinal only. No declared
                    # roles, omitted artifact IDs, reasons, digests or offsets.
                    entries.append({'evidence': len(entries) + 1, 'excerpts': excerpts})
                decisions.append(projected)
            content = {'format': CONTEXT, 'evidence': entries,
                       'notice': 'Selected retained excerpts only; context may be incomplete.'}
            rendered = collector.encode(content)
            require(len(rendered) <= requests.MAX_CONTEXT, 'Rendered context exceeds original context byte budget')
            total += len(rendered)
            require(total <= MAX_TOTAL_BYTES, 'Rendered context aggregate exceeds byte budget')
            case_contexts[arm + '.context'] = rendered
            summaries.append({
                'arm': arm, 'decisions': decisions, 'artifact_dispositions': counts,
                'selected_excerpt_bytes': included_bytes, 'context_bytes': len(rendered),
                'context_sha256': collector.sha(rendered),
            })
        require(len({collector.sha(raw) for raw in case_contexts.values()}) == len(ab.ARMS),
                'Every arm needs distinct rendered contexts; do not invent experimental differences')
        files[cid] = case_contexts
        by_case.append({'case_id': cid, 'artifact_inventory': inventory, 'arms': summaries})
    body = {
        'format': PLAN, 'enrollment_specification_sha256': ab.digest(enrollment_spec),
        'evidence_specification_sha256': ab.digest(spec), 'cases': by_case,
        'context_count': len(by_case) * len(ab.ARMS), 'total_context_bytes': total,
        'declared_common_baseline_ranges_matched': True,
        'declared_owg_only_roles_excluded_from_control': True,
        'source_identity_verified': False, 'source_state_verified': False,
        'provenance_claims_verified': False, 'coverage_of_actual_business_evidence_verified': False,
        'semantic_arm_comparability_verified': False, 'consent_verified': False,
        'provider_transmission_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'context_plan_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result, files


def preflight(enrollment_spec, spec, artifacts_root, *, confirmed=False):
    require(confirmed is True, 'Explicit approval to inspect the retained evidence required')
    data = _read(enrollment_spec, spec, artifacts_root)
    result, _ = _derive(enrollment_spec, spec, data)
    require(_read(enrollment_spec, spec, artifacts_root) == data,
            'Retained evidence changed during context preflight')
    return result


def _verify_plan(enrollment_spec, spec, artifacts_root, plan, pin):
    require(isinstance(plan, dict) and ab.pin(pin) and plan.get('context_plan_sha256') == pin
            and ab.digest({k: v for k, v in plan.items() if k != 'context_plan_sha256'}) == pin,
            'Context plan or independent digest changed')
    data = _read(enrollment_spec, spec, artifacts_root)
    expected, files = _derive(enrollment_spec, spec, data)
    require(ws.same_json(expected, plan), 'Retained evidence or approved selection changed')
    return data, files


def _verify_files(destination, files):
    root = ws.private_dir(destination)
    ws.exact_names(root, files)
    for cid, expected in files.items():
        folder = ws.private_dir(root / cid)
        ws.exact_names(folder, expected)
        for name, raw in expected.items():
            require(batch._private_bytes(folder / name, requests.MAX_CONTEXT) == raw,
                    'Exported exact context bytes changed')


def _receipt(plan, pin):
    body = {'format': RECEIPT, 'context_plan_sha256': pin,
            'context_count': plan['context_count'], 'total_context_bytes': plan['total_context_bytes'],
            'enrollment_specification_sha256': plan['enrollment_specification_sha256'],
            'exact_local_context_inventory_verified': True,
            'provenance_claims_verified': False, 'consent_verified': False,
            'execution_authorized': False}
    return {**body, 'context_export_sha256': ab.digest(body)}


def export(enrollment_spec, spec, artifacts_root, plan, pin, destination, *, confirmed=False):
    require(confirmed is True, 'Explicit approved local context export required')
    data, files = _verify_plan(enrollment_spec, spec, artifacts_root, plan, pin)
    destination = Path(destination)
    ws.private_dir(destination.parent)
    output.disjoint_outputs([destination], [artifacts_root])
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive context directory')
    require(_read(enrollment_spec, spec, artifacts_root) == data, 'Retained evidence changed before export')
    destination.mkdir(mode=0o700)
    for cid, contexts in files.items():
        folder = destination / cid
        folder.mkdir(mode=0o700)
        for name, raw in contexts.items():
            collector.save(folder / name, raw)
    _verify_files(destination, files)
    require(_read(enrollment_spec, spec, artifacts_root) == data, 'Retained evidence changed during export')
    return _receipt(plan, pin)


def verify(enrollment_spec, spec, artifacts_root, plan, pin, destination, *, confirmed=False):
    require(confirmed is True, 'Explicit private context verification required')
    output.disjoint_outputs([destination], [artifacts_root])
    data, files = _verify_plan(enrollment_spec, spec, artifacts_root, plan, pin)
    _verify_files(destination, files)
    require(_read(enrollment_spec, spec, artifacts_root) == data,
            'Retained evidence changed during verification')
    _verify_files(destination, files)
    return _receipt(plan, pin)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preflight', 'export', 'verify'):
        p = sub.add_parser(name)
        for flag in ('enrollment-spec', 'evidence-spec', 'artifacts'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preflight':
            p.add_argument('--context-plan', type=Path, required=True)
            p.add_argument('--context-plan-sha256', required=True)
            p.add_argument('--contexts', type=Path, required=True)
        p.add_argument('--output' if name != 'export' else '--receipt', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        protected = [a.enrollment_spec, a.evidence_spec, a.artifacts]
        args = (ws.load_json(a.enrollment_spec), ws.load_json(a.evidence_spec), a.artifacts)
        target = a.receipt if a.command == 'export' else a.output
        if a.command != 'preflight':
            protected.append(a.context_plan)
            output.disjoint_outputs([a.contexts], protected)
            protected.append(a.contexts)
        output.disjoint_outputs([target], protected)
        require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
        ws.private_dir(target.parent)
        if a.command == 'preflight':
            result = preflight(*args, confirmed=True)
            digest = result['context_plan_sha256']
        else:
            args = (*args, ws.load_json(a.context_plan), a.context_plan_sha256, a.contexts)
            result = (export if a.command == 'export' else verify)(*args, confirmed=True)
            digest = result['context_export_sha256']
        collector.save(target, ws.json_bytes(result))
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Context assembly refused or interrupted; inspect retained evidence and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
