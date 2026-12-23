"""End-to-end retained input audit uses the original exact preparation chain."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_context_evidence as evidence
from evals import task_context_pilot_enrollment as enrollment
from evals import task_context_pilot_input_lineage as lineage
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_requests as requests
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_context_evidence import approved, prepare
from test_task_context_pilot_enrollment import setup
from test_task_context_pilot_provider_suite import joint_setup, spec_for


def build(approved, *, joint=False, tmp_path=None):
    spec, es, artifacts, contexts, instruction, rendered, sources, destination = approved
    if joint:
        spec['evidence_scope'] = 'joint_required'
        es['enrollment_specification_sha256'] = ab.digest(spec)
    cp, cpin, _ = prepare(approved)
    rp = requests.preflight(spec, instruction, contexts, confirmed=True)
    rpin = rp['request_plan_sha256']
    requests.export(spec, instruction, contexts, rp, rpin, rendered, confirmed=True)
    ep = enrollment.preflight(spec, sources, rendered, confirmed=True)
    epin = ep['enrollment_sha256']
    enrollment.prepare(spec, sources, rendered, ep, epin, destination, confirmed=True)
    roots = {m['member_id']: destination / m['member_id'] / 'workspace' for m in ep['members']}
    workspace_pins = {m['member_id']: m['workspace_sha256'] for m in ep['members']}
    opts = {}
    registration = None
    if joint:
        original = spec_for(roots, workspace_pins)
        checks, _, source_inputs = joint_setup((roots, workspace_pins, original), tmp_path)
        registration = {}
        for mid, data in source_inputs.items():
            collector.save(roots[mid].parent / 'source-plan.json', ws.json_bytes(data['source_plan']))
            collector.save(roots[mid].parent / 'joint-criteria.json', ws.json_bytes(data['joint_criteria']))
            registration[mid] = {'source_plan_sha256': data['source_plan']['source_plan_sha256'],
                                 'joint_criteria_sha256': data['joint_criteria']['joint_criteria_sha256']}
        opts = {'source_inputs': source_inputs, 'options': checks.options}
    frozen = enrollment.finalize(destination, ep, epin, registration,
                                 options=opts.get('options'), confirmed=True)
    pins = {'context_sha256': cpin, 'request_sha256': rpin,
            'enrollment_sha256': epin, 'suite_sha256': frozen['suite_sha256']}
    paths = {'artifacts': artifacts, 'contexts': contexts, 'instruction': instruction,
             'requests': rendered, 'sources': sources}
    return (roots, frozen, spec, es, cp, rp, ep, pins, paths), opts


@pytest.fixture
def chain(approved):
    return build(approved)[0]


def run(chain, **opts):
    return lineage.audit(*chain, confirmed=True, **opts)


def test_exact_lineage_and_unique_case_accounting_survive_attempt_collection(chain):
    roots, frozen, spec, es, cp, rp, ep, pins, paths = chain
    result = run(chain)
    assert result['exact_retained_input_lineage_verified']
    assert result['unique_case_count'] == 3 and result['unique_holdout_cases'] == 2
    assert result['planned_provider_slots'] == 36
    assert result['replicated_workspace_input_bytes'] == ep['replicated_input_bytes']
    assert len(result['members']) == 2
    assert not result['semantic_coverage_verified'] and not result['provider_token_usage_measured']
    assert not result['attempt_inventory_verified'] and not result['execution_authorized']
    for fold, case_count in (('development', 1), ('holdout', 2)):
        group = result['unique_case_context_accounting_by_fold'][fold]
        assert group['cases'] == case_count
        assert group['retained_artifacts'] == 4 * case_count
        assert group['unavailable_artifacts'] == case_count
        assert group['arms']['control']['included'] == case_count
        assert group['arms']['control']['by_declared_role']['observed_work']['omitted'] == case_count
        assert group['arms']['augmented']['included'] == 3 * case_count
        assert group['arms']['augmented']['by_declared_role']['common_baseline']['unavailable'] == case_count
        assert group['arms']['augmented']['selected_excerpt_bytes'] > group['arms']['control']['selected_excerpt_bytes']
    assert sum(m['prepared_request_bytes'] for m in result['members']) == rp['total_request_bytes']
    assert result == run(chain)
    serialized = collector.encode(result).decode()
    for secret in ('WITHHELD', 'Private coordinator omission reason', 'private-source-', 'reviewed knowledge.'):
        assert secret not in serialized
    assert result['input_lineage_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'input_lineage_sha256'})
    member = frozen['members'][0]
    root, pin = roots[member['member_id']], member['workspace_sha256']
    sid = ws.status(root, pin)['next_missing_slot']['slot_id']
    ws.import_attempt(root, pin, sid, 'failed', confirmed=True)
    assert run(chain) == result


@pytest.mark.parametrize('bad', [
    'artifact', 'context', 'instruction', 'request', 'source', 'workspace',
    'context-pin', 'request-pin', 'enrollment-pin', 'suite-pin', 'missing-pin',
    'extra-pin', 'context-plan', 'request-plan', 'enrollment-plan', 'suite',
    'scope', 'missing-member', 'overlap',
])
def test_each_exact_stage_is_required(chain, bad):
    args = list(chain)
    roots, frozen, spec, es, cp, rp, ep, pins, paths = args
    if bad == 'artifact':
        (paths['artifacts'] / 'invoice1' / 'base.txt').write_bytes(b'changed')
    elif bad == 'context':
        (paths['contexts'] / 'invoice1' / 'control.context').write_bytes(b'changed')
    elif bad == 'instruction':
        paths['instruction'].write_bytes(b'changed')
    elif bad == 'request':
        (paths['requests'] / 'provider_a' / 'invoice1' / 'control.request').write_bytes(b'changed')
    elif bad == 'source':
        (paths['sources'] / 'invoice1' / 'source.bin').write_bytes(b'changed')
    elif bad == 'workspace':
        (roots['provider_a'] / 'inputs' / 'invoice1' / 'control.request').write_bytes(b'changed')
    elif bad in ('context-pin', 'request-pin', 'enrollment-pin', 'suite-pin'):
        pins[bad.replace('-pin', '_sha256')] = '0'*64
    elif bad == 'missing-pin':
        pins.pop('suite_sha256')
    elif bad == 'extra-pin':
        pins['extra'] = '0'*64
    elif bad in ('context-plan', 'request-plan', 'enrollment-plan', 'suite'):
        {'context-plan': cp, 'request-plan': rp, 'enrollment-plan': ep,
         'suite': frozen}[bad]['execution_authorized'] = 0
    elif bad == 'scope':
        changed = copy.deepcopy(frozen['specification'])
        changed['minimum_effort_reduction_bps'] = 0
        args[1] = suite.freeze(roots, changed, confirmed=True)
        pins['suite_sha256'] = args[1]['suite_sha256']
    elif bad == 'missing-member':
        roots.pop('provider_b')
    else:
        paths['sources'] = paths['artifacts']
    with pytest.raises((ValueError, OSError, KeyError)):
        run(args)


def test_joint_required_original_source_registration_preserved(approved, tmp_path):
    chain, opts = build(approved, joint=True, tmp_path=tmp_path)
    result = run(chain, **opts)
    assert result['evidence_scope'] == 'joint_required'
    assert not result['source_state_verified']
    with pytest.raises(ValueError):
        run(chain)
    opts['source_inputs']['provider_b']['joint_criteria']['execution_authorized'] = 0
    with pytest.raises(ValueError):
        run(chain, **opts)


def test_cli_exact_report_verification(chain, tmp_path, capsys):
    roots, frozen, spec, es, cp, rp, ep, pins, paths = chain
    common = ['--members', str(next(iter(roots.values())).parent.parent), '--confirm-local']
    for flag, value in (('suite', frozen), ('enrollment-spec', spec), ('evidence-spec', es),
                        ('context-plan', cp), ('request-plan', rp), ('enrollment-plan', ep), ('pins', pins)):
        path = tmp_path / (flag + '.json')
        collector.save(path, ws.json_bytes(value))
        common.extend(('--' + flag, str(path)))
    for flag, path in paths.items():
        common.extend(('--' + flag, str(path)))
    report = tmp_path / 'lineage.json'
    assert lineage.main([*common, '--output', str(report)]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(report)['input_lineage_sha256']
    assert lineage.main([*common, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == pin
    report.write_bytes(report.read_bytes() + b'\n')
    with pytest.raises(SystemExit) as exc:
        lineage.main([*common, '--verify-report', str(report)])
    assert exc.value.code == 2
