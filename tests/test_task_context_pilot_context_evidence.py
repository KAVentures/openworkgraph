"""Exact selected context provenance, explicit omissions and original enrollment."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_context_evidence as evidence
from evals import task_context_pilot_enrollment as enrollment
from evals import task_context_pilot_requests as requests
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_enrollment import setup
from test_task_context_pilot_provider_suite import all_inputs


@pytest.fixture
def approved(setup, tmp_path):
    spec, sources, _, destination = setup
    root, contexts, rendered = [tmp_path / name for name in ('artifacts', 'contexts', 'rendered')]
    root.mkdir(mode=0o700)
    instruction = tmp_path / 'instruction.txt'
    collector.save(instruction, b'Answer the approved task from selected evidence.')
    rows = []
    for case in spec['cases']:
        cid = case['case_id']
        folder = root / cid
        folder.mkdir(mode=0o700)
        materials = {
            'base': ('Å😀 common baseline for ' + cid + '\nWITHHELD BASELINE TAIL').encode(),
            'obs': b'Observed workflow example.\nWITHHELD OBSERVED TAIL',
            'knowledge': b'Approved reviewed knowledge.\nWITHHELD KNOWLEDGE TAIL',
            'extra': b'Unselected artifact not disclosed to the model.',
        }
        roles = {'base': 'common_baseline', 'obs': 'observed_work',
                 'knowledge': 'reviewed_knowledge', 'extra': 'other_approved',
                 'missing': 'common_baseline'}
        allowed = {'base': list(ab.ARMS), 'obs': ['observed', 'augmented'],
                   'knowledge': ['augmented'], 'extra': [], 'missing': list(ab.ARMS)}
        artifacts = []
        for aid, role in roles.items():
            raw = materials.get(aid)
            if raw is not None:
                collector.save(folder / (aid + '.txt'), raw)
            artifacts.append({'artifact_id': aid, 'declared_role': role,
                              'content_sha256': None if raw is None else collector.sha(raw),
                              'allowed_arms': allowed[aid]})
        arms = {}
        for arm in ab.ARMS:
            arms[arm] = []
            for item in artifacts:
                aid = item['artifact_id']
                if aid not in materials:
                    state, ranges, reason = 'unavailable', [], 'Original source not retained.'
                elif arm not in allowed[aid]:
                    state, ranges, reason = 'omitted', [], 'Private coordinator omission reason.'
                else:
                    state, reason = 'included', None
                    ranges = [{'start': 0, 'end': materials[aid].index(b'\n')}]
                arms[arm].append({'artifact_id': aid, 'state': state, 'ranges': ranges,
                                  'reason': reason})
        rows.append({'case_id': cid, 'artifacts': artifacts, 'arms': arms})
    es = {'format': evidence.SPEC, 'enrollment_specification_sha256': ab.digest(spec), 'cases': rows}
    return spec, es, root, contexts, instruction, rendered, sources, destination


def prepare(approved):
    spec, es, root, contexts = approved[:4]
    plan = evidence.preflight(spec, es, root, confirmed=True)
    pin = plan['context_plan_sha256']
    receipt = evidence.export(spec, es, root, plan, pin, contexts, confirmed=True)
    return plan, pin, receipt


def test_exact_excerpt_provenance_and_original_full_review(approved):
    spec, es, root, contexts, instruction, rendered, sources, destination = approved
    plan, pin, receipt = prepare(approved)
    assert plan['context_count'] == 9
    assert plan['declared_common_baseline_ranges_matched']
    assert plan['declared_owg_only_roles_excluded_from_control']
    assert not plan['provenance_claims_verified'] and not plan['consent_verified']
    assert receipt['exact_local_context_inventory_verified']
    assert not receipt['execution_authorized']
    assert evidence.verify(spec, es, root, plan, pin, contexts, confirmed=True) == receipt
    for case in plan['cases']:
        cid = case['case_id']
        for i, arm in enumerate(case['arms']):
            raw = (contexts / cid / (arm['arm'] + '.context')).read_bytes()
            body = collector.decode(raw)
            assert collector.sha(raw) == arm['context_sha256']
            assert len(body['evidence']) == i + 1
            assert arm['artifact_dispositions']['unavailable'] == 1
            assert arm['artifact_dispositions']['included'] == i + 1
            assert 'Å😀' in body['evidence'][0]['excerpts'][0]
            assert 'WITHHELD' not in raw.decode()
            assert 'Private coordinator omission reason' not in raw.decode()
            assert 'Original source not retained' not in raw.decode()
            assert 'Unselected artifact' not in raw.decode()
            for item in arm['decisions']:
                if item['state'] == 'included':
                    data = (root / cid / (item['artifact_id'] + '.txt')).read_bytes()
                    for segment in item['ranges']:
                        selected = data[segment['start']:segment['end']]
                        assert collector.sha(selected) == segment['sha256']
                        assert len(selected) == segment['bytes']
            assert all(set(entry) == {'evidence', 'excerpts'} for entry in body['evidence'])
    rp = requests.preflight(spec, instruction, contexts, confirmed=True)
    requests.export(spec, instruction, contexts, rp, rp['request_plan_sha256'], rendered, confirmed=True)
    ep = enrollment.preflight(spec, sources, rendered, confirmed=True)
    enrollment.prepare(spec, sources, rendered, ep, ep['enrollment_sha256'], destination, confirmed=True)
    frozen = enrollment.finalize(destination, ep, ep['enrollment_sha256'], confirmed=True)
    roots = {m['member_id']: destination / m['member_id'] / 'workspace' for m in frozen['members']}
    pins = {m['member_id']: m['workspace_sha256'] for m in frozen['members']}
    result = suite.review(roots, frozen, frozen['suite_sha256'],
                          all_inputs((roots, pins, frozen['specification'])), confirmed=True)
    assert result['decision'] == 'declared_criteria_met_review_required'


@pytest.mark.parametrize('bad', [
    'missing-case', 'wrong-case-order', 'duplicate-artifact', 'duplicate-content',
    'role', 'allowed-order', 'control-owg', 'baseline-eligibility', 'missing-decision',
    'duplicate-decision', 'ineligible-include', 'unavailable-include', 'missing-as-omitted',
    'retained-as-missing', 'omission-reason', 'omission-range', 'included-reason',
    'baseline-range', 'baseline-omission', 'overlap', 'reversed-range', 'bool-offset',
    'range-overflow', 'unicode-split', 'changed-content', 'extra-file', 'missing-file',
    'symlink', 'hardlink', 'nonprivate', 'wrong-enrollment', 'identical-arms',
])
def test_preflight_refuses_invalid_evidence_and_inconsistent_arms(approved, tmp_path, bad):
    spec, es, root, contexts = approved[:4]
    row = es['cases'][0]
    artifacts, arms = row['artifacts'], row['arms']
    base, obs, knowledge, extra, missing = artifacts
    folder = root / row['case_id']
    path = folder / 'obs.txt'
    if bad == 'missing-case':
        es['cases'].pop()
    elif bad == 'wrong-case-order':
        es['cases'].reverse()
    elif bad == 'duplicate-artifact':
        obs['artifact_id'] = base['artifact_id'].upper()
    elif bad == 'duplicate-content':
        obs['content_sha256'] = base['content_sha256']
    elif bad == 'role':
        obs['declared_role'] = 'unknown'
    elif bad == 'allowed-order':
        obs['allowed_arms'].reverse()
    elif bad == 'control-owg':
        obs['allowed_arms'] = list(ab.ARMS)
    elif bad == 'baseline-eligibility':
        base['allowed_arms'] = ['control']
    elif bad == 'missing-decision':
        arms['observed'].pop()
    elif bad == 'duplicate-decision':
        arms['observed'][1] = copy.deepcopy(arms['observed'][0])
    elif bad == 'ineligible-include':
        arms['control'][1] = copy.deepcopy(arms['observed'][1])
    elif bad == 'unavailable-include':
        arms['observed'][-1].update(state='included', reason=None, ranges=[{'start': 0, 'end': 1}])
    elif bad == 'missing-as-omitted':
        arms['observed'][-1]['state'] = 'omitted'
    elif bad == 'retained-as-missing':
        arms['control'][1]['state'] = 'unavailable'
    elif bad == 'omission-reason':
        arms['control'][1]['reason'] = ''
    elif bad == 'omission-range':
        arms['control'][1]['ranges'] = [{'start': 0, 'end': 1}]
    elif bad == 'included-reason':
        arms['observed'][1]['reason'] = 'unnecessary'
    elif bad == 'baseline-range':
        arms['observed'][0]['ranges'][0]['end'] -= 1
    elif bad == 'baseline-omission':
        arms['control'][0].update(state='omitted', reason='omitted', ranges=[])
    elif bad == 'overlap':
        arms['observed'][1]['ranges'] = [{'start': 0, 'end': 5}, {'start': 4, 'end': 9}]
    elif bad == 'reversed-range':
        arms['observed'][1]['ranges'] = [{'start': 5, 'end': 2}]
    elif bad == 'bool-offset':
        arms['observed'][1]['ranges'][0]['start'] = False
    elif bad == 'range-overflow':
        arms['observed'][1]['ranges'][0]['end'] = 99999
    elif bad == 'unicode-split':
        for arm in ab.ARMS:
            arms[arm][0]['ranges'] = [{'start': 1, 'end': 5}]
    elif bad == 'changed-content':
        path.write_bytes(b'changed retained evidence')
    elif bad == 'extra-file':
        collector.save(folder / 'unexpected.txt', b'not approved')
    elif bad == 'missing-file':
        path.unlink()
    elif bad == 'symlink':
        path.unlink()
        path.symlink_to(folder / 'base.txt')
    elif bad == 'hardlink':
        os.link(path, tmp_path / 'outside.txt')
    elif bad == 'nonprivate':
        if os.name != 'posix':
            pytest.skip('POSIX mode check')
        path.chmod(0o644)
    elif bad == 'wrong-enrollment':
        es['enrollment_specification_sha256'] = '0'*64
    else:
        arms['observed'][1].update(state='omitted', reason='not selected', ranges=[])
    with pytest.raises((ValueError, OSError, UnicodeError)):
        evidence.preflight(spec, es, root, confirmed=True)
    assert not contexts.exists()


@pytest.mark.parametrize('bad', ['context-spec', 'enrollment', 'plan', 'pin', 'occupied'])
def test_export_requires_exact_independently_pinned_plan(approved, bad):
    spec, es, root, contexts = approved[:4]
    plan = evidence.preflight(spec, es, root, confirmed=True)
    pin = plan['context_plan_sha256']
    if bad == 'context-spec':
        es['cases'][0]['arms']['control'][1]['reason'] = 'changed'
    elif bad == 'enrollment':
        spec['review_mode'] = 'dual'
        es['enrollment_specification_sha256'] = ab.digest(spec)
    elif bad == 'plan':
        plan['execution_authorized'] = 0
    elif bad == 'pin':
        pin = '0'*64
    else:
        contexts.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        evidence.export(spec, es, root, plan, pin, contexts, confirmed=True)
    assert not contexts.exists() or not list(contexts.iterdir())


@pytest.mark.parametrize('bad', ['changed', 'missing', 'extra'])
def test_verify_rejects_modified_export(approved, bad):
    spec, es, root, contexts = approved[:4]
    plan, pin, _ = prepare(approved)
    path = contexts / 'invoice1' / 'control.context'
    if bad == 'changed':
        path.write_bytes(b'changed')
    elif bad == 'missing':
        path.unlink()
    else:
        collector.save(path.parent / 'extra.context', b'unexpected')
    with pytest.raises((ValueError, OSError)):
        evidence.verify(spec, es, root, plan, pin, contexts, confirmed=True)


def test_cli_preflight_export_verify(approved, tmp_path, capsys):
    spec, es, root, contexts = approved[:4]
    sp, ep, pp, rp, vp = [tmp_path / (name + '.json') for name in
                          ('enrollment', 'evidence', 'plan', 'receipt', 'verification')]
    collector.save(sp, ws.json_bytes(spec))
    collector.save(ep, ws.json_bytes(es))
    common = ['--enrollment-spec', str(sp), '--evidence-spec', str(ep),
              '--artifacts', str(root), '--confirm-local']
    assert evidence.main(['preflight', *common, '--output', str(pp)]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(pp)['context_plan_sha256']
    tail = ['--context-plan', str(pp), '--context-plan-sha256', pin, '--contexts', str(contexts)]
    assert evidence.main(['export', *common, *tail, '--receipt', str(rp)]) == 0
    receipt = capsys.readouterr().out.strip()
    assert receipt == ws.load_json(rp)['context_export_sha256']
    assert evidence.main(['verify', *common, *tail, '--output', str(vp)]) == 0
    assert capsys.readouterr().out.strip() == receipt
    assert rp.read_bytes() == vp.read_bytes()
