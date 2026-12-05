"""Exact fresh-panel screening, independent original review and custody."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_context_evidence as evidence
from evals import task_context_pilot_successor_panel as successor
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup
from test_task_context_pilot_input_lineage import build
from test_task_context_pilot_evidence_acceptance import original_inputs


def _chain(approved):
    args, _ = build(approved)
    return dict(zip(successor.CHAIN_FIELDS, args))


def next_inputs(approved, tmp_path, *, collision=None, common=False, mutate=None):
    original, original_es, original_root, _, instruction, _, source_root, _ = approved
    spec, es = copy.deepcopy(original), copy.deepcopy(original_es)
    folder = tmp_path / 'successor'
    folder.mkdir(mode=0o700)
    artifacts, sources = folder / 'artifacts', folder / 'sources'
    artifacts.mkdir(mode=0o700)
    sources.mkdir(mode=0o700)
    new_instruction = folder / 'instruction.txt'
    collector.save(new_instruction, instruction.read_bytes())
    mapping = {c['case_id']: 'new_' + c['case_id'] for c in spec['cases']}
    if collision == 'case':
        mapping['invoice1'] = 'INVOICE1'
    for case in spec['cases']:
        old = case['case_id']
        case['case_id'] = mapping[old]
        case['task'] += ' revised case ' + case['case_id']
        if collision == 'request' and old == 'invoice1':
            case['task'] = next(c['task'] for c in original['cases'] if c['case_id'] == old)
        if spec['strata'] is not None:
            for assignment in spec['strata']['assignments']:
                if assignment['case_id'] == old:
                    assignment['case_id'] = mapping[old]
    for row in es['cases']:
        old = row['case_id']
        cid = mapping[old]
        row['case_id'] = cid
        af, sf = artifacts / cid, sources / cid
        af.mkdir(mode=0o700)
        sf.mkdir(mode=0o700)
        raw_source = ('new source record ' + cid).encode()
        if collision == 'source' and old == 'invoice1':
            raw_source = (source_root / 'claim2' / 'source.bin').read_bytes()
        if collision == 'within-source' and old in ('invoice1', 'claim2'):
            raw_source = b'new common source state'
        if collision == 'cross-role-source' and old == 'invoice1':
            raw_source = (original_root / 'claim2' / 'obs.txt').read_bytes()
        collector.save(sf / 'source.bin', raw_source)
        for item in row['artifacts']:
            aid = item['artifact_id']
            if item['content_sha256'] is None:
                continue
            raw = (original_root / old / (aid + '.txt')).read_bytes()
            unchanged = (common and old == 'invoice1' and aid == 'base')
            unchanged |= (collision == 'artifact' and old == 'invoice1' and aid == 'obs')
            unchanged |= (collision == 'request' and old == 'invoice1' and aid == 'base')
            if not unchanged:
                raw = ('New case ' + cid + ' ').encode() + raw
            if collision == 'within-artifact' and aid == 'obs' and old in ('invoice1', 'dev1'):
                raw = b'new shared observed work\nprivate tail'
            if collision == 'relabel' and old == 'invoice1' and aid == 'base':
                raw = (original_root / 'claim2' / 'obs.txt').read_bytes()
            item['content_sha256'] = collector.sha(raw)
            collector.save(af / (aid + '.txt'), raw)
            for decisions in row['arms'].values():
                for choice in decisions:
                    if choice['artifact_id'] == aid and choice['state'] == 'included':
                        choice['ranges'] = [{'start': 0, 'end': raw.index(b'\n') if b'\n' in raw else len(raw)}]
    if mutate:
        mutate(spec)
    es['enrollment_specification_sha256'] = ab.digest(spec)
    return (spec, es, artifacts, folder / 'contexts', new_instruction,
            folder / 'rendered', sources, folder / 'members')


def panels(approved, tmp_path, **kwargs):
    new_inputs = next_inputs(approved, tmp_path, **kwargs)
    return _chain(approved), _chain(new_inputs)


def freeze(old, new, allowed=()):
    spec = successor.specification(old, new, sorted(allowed))
    pin = ab.digest(spec)
    plan = successor.freeze(old, new, spec, pin, confirmed=True)
    return spec, pin, plan, plan['successor_panel_sha256']


def finish(old, new, policy, *, failed=(), incomplete=()):
    inputs = original_inputs(new['roots'], new['frozen'], failed=failed, incomplete=incomplete)
    original = suite.review(new['roots'], new['frozen'], new['frozen']['suite_sha256'],
                            inputs, confirmed=True)
    result = successor.review(old, new, *policy, inputs, original['suite_review_sha256'], confirmed=True)
    return result, inputs, original


def test_clean_exact_screen_and_original_review(approved, tmp_path):
    old, new = panels(approved, tmp_path)
    policy = freeze(old, new)
    plan = policy[2]
    assert plan['decision'] == 'exact_screen_clear_independent_review_required'
    assert plan['exact_collision_count'] == 0
    assert plan['successor_holdout_cases'] == 2
    assert not plan['fresh_holdout_attested']
    assert not plan['semantic_independence_verified']
    assert successor.verify(old, new, *policy) == plan
    result, inputs, original = finish(old, new, policy)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['original_successor_suite_review_sha256'] == original['suite_review_sha256']
    assert not result['original_suite_overridden']
    assert not result['execution_authorized']
    assert result == successor.review(old, new, *policy, inputs, original['suite_review_sha256'],
                                     confirmed=True)


@pytest.mark.parametrize('bad,kind', [
    ('case', 'prior_case_id'), ('source', 'prior_source_state'),
    ('request', 'prior_request'), ('artifact', 'prior_nonbaseline_artifact'),
    ('within-source', 'successor_source_state'), ('within-artifact', 'successor_nonbaseline_artifact'),
    ('cross-role-source', 'prior_source_state'), ('relabel', 'prior_nonbaseline_artifact'),
])
def test_exact_reuse_remains_explicit(approved, tmp_path, bad, kind):
    old, new = panels(approved, tmp_path, collision=bad)
    plan = freeze(old, new)[2]
    assert plan['decision'] == 'exact_reuse_detected'
    assert plan['exact_collision_counts'][kind] >= 1
    assert sum(plan['exact_collision_counts'].values()) == plan['exact_collision_count']
    assert all(row['kind'] in successor.COLLISIONS for row in plan['collisions'])
    assert not plan['execution_authorized']


def test_shared_baseline_requires_explicit_exact_allowlist(approved, tmp_path):
    old, new = panels(approved, tmp_path, common=True)
    common = old['context_plan']['cases'][0]['artifact_inventory'][0]['content_sha256']
    rejected = freeze(old, new)[2]
    assert rejected['exact_collision_counts']['unapproved_shared_baseline'] == 1
    approved_policy = freeze(old, new, [common])
    assert approved_policy[2]['exact_collision_count'] == 0
    assert approved_policy[2]['allowed_shared_baseline_sha256'] == [common]
    with pytest.raises(ValueError, match='unused'):
        freeze(old, new, [common, '0'*64])


def test_known_reuse_blocks_favorable_original_suite(approved, tmp_path):
    old, new = panels(approved, tmp_path, collision='source')
    policy = freeze(old, new)
    result, _, original = finish(old, new, policy)
    assert original['decision'] == 'declared_criteria_met_review_required'
    assert result['decision'] == 'criteria_not_met'
    assert result['original_successor_suite_decision'] == original['decision']


@pytest.mark.parametrize('which', ['failed', 'incomplete'])
def test_clear_screen_does_not_override_original_failure(approved, tmp_path, which):
    old, new = panels(approved, tmp_path)
    policy = freeze(old, new)
    result, _, original = finish(old, new, policy, **{which: ('provider_b',)})
    assert result['decision'] == original['decision']
    assert result['decision'] != 'declared_criteria_met_review_required'


@pytest.mark.parametrize('field', ['criteria', 'configuration', 'scope', 'strata', 'replicates'])
def test_original_evaluation_policy_is_preserved(approved, tmp_path, field):
    def mutate(spec):
        if field == 'criteria':
            spec['criteria']['minimum_stable_success_bps'] = 9000
        elif field == 'configuration':
            spec['members'][0]['settings']['temperature'] = 1
        elif field == 'scope':
            spec['minimum_effort_reduction_bps'] = 0
        elif field == 'strata':
            spec['strata']['minimum_cases']['family'] = 2
        else:
            spec['replicates'] = 3
    old, new = panels(approved, tmp_path, mutate=mutate)
    with pytest.raises(ValueError, match='Successor'):
        freeze(old, new)


@pytest.mark.parametrize('bad', ['spec-pin', 'plan-pin', 'source', 'context', 'same-root', 'attempt'])
def test_exact_original_inputs_and_pre_attempt_scope_required(approved, tmp_path, bad):
    old, new = panels(approved, tmp_path)
    spec, sp, plan, pp = freeze(old, new)
    if bad == 'spec-pin':
        sp = '0'*64
    elif bad == 'plan-pin':
        pp = '0'*64
    elif bad == 'source':
        (old['paths']['sources'] / 'invoice1' / 'source.bin').write_bytes(b'changed')
    elif bad == 'context':
        (new['paths']['contexts'] / 'new_invoice1' / 'control.context').write_bytes(b'changed')
    elif bad == 'same-root':
        new['paths']['sources'] = old['paths']['sources']
    else:
        member = new['frozen']['members'][0]
        root, pin = new['roots'][member['member_id']], member['workspace_sha256']
        sid = ws.status(root, pin)['next_missing_slot']['slot_id']
        ws.import_attempt(root, pin, sid, 'failed', confirmed=True)
        with pytest.raises(ValueError, match='before collecting'):
            successor.freeze(old, new, spec, sp, confirmed=True)
        assert successor.verify(old, new, spec, sp, plan, pp) == plan
        return
    with pytest.raises(ValueError):
        successor.verify(old, new, spec, sp, plan, pp)


def test_cli_freeze_review_exact_reproduction(approved, tmp_path, capsys):
    old, new = panels(approved, tmp_path)
    def write(path, value):
        collector.save(path, ws.json_bytes(value))
        return str(path)
    def index(chain, prefix):
        folder = tmp_path / prefix
        folder.mkdir(mode=0o700)
        value = {'members': str(next(iter(chain['roots'].values())).parent.parent),
                 'suite': write(folder / 'suite.json', chain['frozen']),
                 'paths': {k: str(v) for k, v in chain['paths'].items()}}
        for k in successor.CHAIN_FIELDS:
            if k not in ('roots', 'frozen', 'paths'):
                value[k] = write(folder / (k + '.json'), chain[k])
        return write(folder / 'index.json', value)
    old_index, new_index = index(old, 'old-index'), index(new, 'new-index')
    spec = successor.specification(old, new)
    sp = ab.digest(spec)
    flags = ['--previous-index', old_index, '--successor-index', new_index,
             '--specification', write(tmp_path / 'successor-spec.json', spec),
             '--specification-sha256', sp, '--confirm-local']
    plan_path = tmp_path / 'successor-plan.json'
    assert successor.main(['freeze', *flags, '--output', str(plan_path)]) == 0
    pp = capsys.readouterr().out.strip()
    plan = ws.load_json(plan_path)
    assert pp == plan['successor_panel_sha256']
    inputs = original_inputs(new['roots'], new['frozen'])
    for mid, value in inputs.items():
        write(new['roots'][mid].parent / 'review.json', value)
    original = suite.review(new['roots'], new['frozen'], new['frozen']['suite_sha256'],
                            inputs, confirmed=True)
    flags.extend(('--plan', str(plan_path), '--plan-sha256', pp,
                  '--suite-review-sha256', original['suite_review_sha256']))
    report = tmp_path / 'successor-review.json'
    assert successor.main(['review', *flags, '--output', str(report)]) == 0
    rp = capsys.readouterr().out.strip()
    assert rp == ws.load_json(report)['successor_panel_review_sha256']
    assert successor.main(['review', *flags, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == rp
