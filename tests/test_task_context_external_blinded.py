"""Customer AI transcript review through existing pilot and subgroup gates."""
import copy
import os

import pytest

from evals import task_context_ablation as ab
from evals import task_context_blinded_review as blind
from evals import task_context_collector as collector
from evals import task_context_economics as econ
from evals import task_context_external_capture as ext
from evals import task_context_external_blinded as review
from evals import task_context_pilot_gate as gate
from evals import task_context_pilot_strata as strata


@pytest.fixture
def study(tmp_path):
    case_ids = ['invoice1', 'invoice2', 'invoice3', 'invoice4', 'claim1', 'claim2', 'dev']
    tasks = {cid: 'Check exact source for ' + cid for cid in case_ids}
    requests = {(cid, arm): (task + '\n' + arm).encode()
                for cid, task in tasks.items() for arm in ab.ARMS}
    cases = [{
        'case_id': cid, 'fold': 'development' if cid == 'dev' else 'holdout',
        'source_state_sha256': ab.digest(['source', cid]),
        'task_sha256': collector.sha(tasks[cid].encode()),
        'request_sha256_by_arm': {a: collector.sha(requests[cid, a]) for a in ab.ARMS},
    } for cid in case_ids]
    plan = ab.plan(cases, {'model_id': 'fixture', 'settings_sha256': 'e'*64})
    pin = plan['plan_sha256']
    profile = ext.freeze_profile(plan, pin, {
        'provider': 'customer-ai', 'client': 'existing-cli', 'artifact_format': 'plain_utf8',
        'request_basis': 'prepared_input_only', 'response_basis': 'operator_transcript',
    })
    root = tmp_path / 'runs'
    root.mkdir(mode=0o700)
    materials = {cid: {'task': task, 'rubric': 'Check source only, do not act.',
                       'ground_truth_reviewer_id': 'ground', 'approved': True}
                 for cid, task in tasks.items()}
    thresholds = {'primary_arm': 'augmented', 'currency': 'SEK', 'minimum_holdout_cases': 6,
                  'minimum_stable_success_bps': 8000, 'maximum_any_wrong_bps': 2000,
                  'maximum_stable_success_loss_bps': 2000, 'maximum_any_wrong_increase_bps': 2000,
                  'maximum_cost_per_success_minor': 100, 'minimum_relative_cost_saving_bps': 1000}
    criteria = gate.freeze(plan, pin, materials, thresholds)
    mapping = {
        'format': strata.SPEC, 'families': ['invoice', 'claim'], 'departments': ['finance', 'ops'],
        'required_intersections': [{'family': 'invoice', 'department': 'finance'},
                                   {'family': 'claim', 'department': 'ops'}],
        'minimum_cases': dict.fromkeys(strata.MIN_KEYS, 1),
        'assignments': [{'case_id': cid, 'family': 'claim' if cid.startswith('claim') else 'invoice',
                         'department': 'ops' if cid.startswith('claim') else 'finance',
                         'critical': cid.startswith('claim')} for cid in case_ids[:-1]],
    }
    frozen = strata.freeze(plan, pin, materials, criteria, criteria['criteria_sha256'], mapping)
    costs = econ.template(plan, pin, 'customer-ai', 'SEK')
    zero = {'minor_units': 0, 'basis': 'declared_zero', 'source_sha256': None}
    arm_costs = {'control': 100, 'observed': 90, 'augmented': 80}
    slots = {s['slot_id']: s for s in plan['slots']}
    for row in costs['slot_costs']:
        row['model'] = {'minor_units': arm_costs[slots[row['slot_id']]['arm']],
                        'basis': 'estimated', 'source_sha256': None}
        row['extras'] = dict.fromkeys(econ.EXTRAS, zero)
    for fold in econ.FOLDS:
        costs['fixed_by_fold_arm'][fold] = dict.fromkeys(econ.ARMS, zero)
    return {
        'base': (plan, pin, profile, profile['profile_sha256'], root, materials),
        'requests': requests, 'criteria': criteria, 'costs': costs, 'strata': frozen,
        'slots': slots,
    }


def save(study, slot, status='completed', response=b'Exact answer\n', elapsed_ms=120):
    return ext.record(*study['base'][:5], slot['slot_id'],
                      study['requests'][slot['case_id'], slot['arm']],
                      status, response, elapsed_ms=elapsed_ms, confirmed=True)


def fill(study, predicate=lambda s: True):
    for slot in study['base'][0]['slots']:
        if predicate(slot):
            save(study, slot)


def prepared(study):
    packet, key = review.prepare(*study['base'], confirmed=True)
    rows = blind.template(packet)
    for row in rows:
        row.update(reviewer_id='independent', task_success=True,
                   consequential_wrong_action=False, wrong_assumptions=0)
    return packet, key, rows


def evaluate(study, packet, key, rows, *, key_pin=None, frozen=True):
    criteria, costs, spec = study['criteria'], study['costs'], study['strata']
    return review.evaluate(*study['base'], packet, key, ab.digest(key) if key_pin is None else key_pin,
                           rows, costs, ab.digest(costs), criteria, criteria['criteria_sha256'],
                           frozen_strata=spec if frozen else None,
                           strata_pin=spec['strata_sha256'] if frozen else None)


def test_customer_cli_review_exact_inventory_and_optional_subgroups(study):
    fill(study)
    packet, key, rows = prepared(study)
    assert len(rows) == len(study['slots'])
    assert set(packet) == {'format', 'entries', 'blinding_verified', 'instructions'}
    assert all(set(e) == {'review_id', 'task', 'rubric', 'output'} for e in packet['entries'])
    assert all(e['output'] == 'Exact answer\n' for e in packet['entries'])
    assert len({e['review_id'] for e in packet['entries']}) == len(rows)
    assert all(sid not in str(packet) for sid in study['slots'])
    assert study['base'][3] not in str(packet)
    result = evaluate(study, packet, key, rows)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['external_review']['decision']['relative_cost_saving'] == {
        'numerator': 1, 'denominator': 5}
    assert result['stratification']['pilot_review_sha256'] == result['external_review']['review_sha256']
    assert len(result['stratification']['groups']) == 7
    assert not result['transport_attested']
    assert not result['blinding_verified']
    assert not result['execution_authorized']
    assert result['review_sha256'] == ab.digest({k: v for k, v in result.items() if k != 'review_sha256'})
    pooled = evaluate(study, packet, key, rows, frozen=False)
    assert pooled['stratification'] is None
    assert not pooled['stratification_performed']


def test_critical_error_hidden_by_pooled_review_blocks_result(study):
    fill(study)
    packet, key, rows = prepared(study)
    target = next(r for r in rows if
                  study['slots'][key['mapping'][r['review_id']]['slot_id']]['case_id'] == 'claim1'
                  and study['slots'][key['mapping'][r['review_id']]['slot_id']]['arm'] == 'augmented')
    target.update(task_success=False, consequential_wrong_action=True)
    result = evaluate(study, packet, key, rows)
    assert result['external_review']['decision']['decision'] == 'declared_criteria_met_review_required'
    assert result['decision'] == 'criteria_not_met'
    critical = next(g for g in result['stratification']['groups'] if g['kind'] == 'critical')
    assert critical['gates']['any_wrong'] == 'not_met'


def test_no_completed_output_does_not_remove_attempt_denominator(study):
    plan = study['base'][0]
    save(study, plan['slots'][0], status='failed', response=b'client failed')
    save(study, plan['slots'][1], status='timeout', response=None)
    (study['base'][4] / plan['slots'][2]['slot_id']).mkdir(mode=0o700)
    packet, key, rows = prepared(study)
    assert not packet['entries'] and not key['mapping'] and not rows
    result = evaluate(study, packet, key, rows)
    assert result['no_completed_outputs']
    assert result['completed_output_count'] == 0
    assert result['planned_attempt_count'] == len(plan['slots'])
    assert result['external_review']['recorded_attempts'] == 2
    assert result['external_review']['interrupted_slot_ids'] == [plan['slots'][2]['slot_id']]
    assert result['decision'] != 'declared_criteria_met_review_required'


@pytest.mark.parametrize('bad', [
    'key-pin', 'key-kind', 'key-extra', 'packet-output', 'packet-id', 'missing', 'duplicate',
    'truth', 'numeric-success', 'null-wrong', 'negative-assumptions',
])
def test_review_refuses_tampering_and_incomplete_grading(study, bad):
    fill(study, lambda s: s['case_id'] == 'invoice1')
    packet, key, rows = prepared(study)
    key_pin = ab.digest(key)
    if bad == 'key-pin':
        key_pin = '0'*64
    elif bad == 'key-kind':
        key['format'] = blind.FORMAT
        key_pin = ab.digest(key)
    elif bad == 'key-extra':
        key['unreviewed'] = True
        key_pin = ab.digest(key)
    elif bad == 'packet-output':
        packet['entries'][0]['output'] = 'changed'
    elif bad == 'packet-id':
        packet['entries'][0]['review_id'] = '0'*32
    elif bad == 'missing':
        rows.pop()
    elif bad == 'duplicate':
        rows[1] = rows[0]
    elif bad == 'truth':
        rows[0]['reviewer_id'] = 'ground'
    elif bad == 'numeric-success':
        rows[0]['task_success'] = 1
    elif bad == 'null-wrong':
        rows[0]['consequential_wrong_action'] = None
    else:
        rows[0]['wrong_assumptions'] = -1
    with pytest.raises(ValueError):
        evaluate(study, packet, key, rows, key_pin=key_pin)


@pytest.mark.parametrize('change', ['new-attempt', 'changed-duration', 'changed-response', 'changed-material'])
def test_frozen_inventory_includes_all_receipts_and_materials(study, change):
    plan, _, _, _, root, materials = study['base']
    slot = plan['slots'][0]
    save(study, slot)
    packet, key, rows = prepared(study)
    dest = root / slot['slot_id']
    if change == 'new-attempt':
        save(study, plan['slots'][1])
    elif change == 'changed-duration':
        path = dest / 'external-receipt.json'
        receipt = collector.decode(path.read_bytes())
        receipt['elapsed_ms'] += 10
        receipt['receipt_sha256'] = ab.digest({k: v for k, v in receipt.items() if k != 'receipt_sha256'})
        path.write_bytes(collector.encode(receipt))
    elif change == 'changed-response':
        (dest / 'response.bin').write_bytes(b'tampered')
    else:
        materials[slot['case_id']]['rubric'] += ' New.'
    with pytest.raises(ValueError):
        evaluate(study, packet, key, rows)


def test_frozen_profile_and_receipt_reject_numeric_boolean_substitution(study):
    plan, pin, profile, profile_pin, root, _ = study['base']
    altered = copy.deepcopy(profile)
    altered['execution_authorized'] = 0
    with pytest.raises(ValueError):
        ext.validate_profile(plan, pin, altered, profile_pin)
    receipt = save(study, plan['slots'][0])
    path = root / receipt['slot_id'] / 'external-receipt.json'
    receipt['execution_authorized'] = 0
    path.write_bytes(collector.encode(receipt))
    with pytest.raises(ValueError):
        ext.inventory(*study['base'][:5])


def test_exclusive_private_separation(study, tmp_path):
    save(study, study['base'][0]['slots'][0])
    root = study['base'][4]
    with pytest.raises(ValueError):
        review.write_packet(*study['base'], root / 'public', tmp_path / 'secret', confirmed=True)
    with pytest.raises(ValueError):
        review.write_packet(*study['base'], tmp_path / 'public', tmp_path / 'public', confirmed=True)
    with pytest.raises(ValueError):
        review.write_packet(*study['base'], tmp_path / 'public', tmp_path / 'public' / 'secret', confirmed=True)
    with pytest.raises(ValueError):
        review.write_packet(*study['base'], tmp_path / 'public', tmp_path / 'secret')
    assert not (tmp_path / 'public').exists()
    public, private = tmp_path / 'public', tmp_path / 'secret'
    pin = review.write_packet(*study['base'], public, private, confirmed=True)
    assert set(p.name for p in public.iterdir()) == {'packet.json', 'review-template.json'}
    assert set(p.name for p in private.iterdir()) == {'key.json'}
    key = collector.decode((private / 'key.json').read_bytes())
    assert pin == ab.digest(key)
    assert len(collector.decode((public / 'review-template.json').read_bytes())) == 1
    if os.name == 'posix':
        assert public.stat().st_mode & 0o077 == private.stat().st_mode & 0o077 == 0
        assert (private / 'key.json').stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        review.write_packet(*study['base'], public, private, confirmed=True)


def test_partial_strata_arguments_refused(study):
    packet, key, rows = prepared(study)
    criteria, costs = study['criteria'], study['costs']
    args = (*study['base'], packet, key, ab.digest(key), rows, costs, ab.digest(costs),
            criteria, criteria['criteria_sha256'])
    with pytest.raises(ValueError):
        review.evaluate(*args, frozen_strata=study['strata'])
    with pytest.raises(ValueError):
        review.evaluate(*args, strata_pin=study['strata']['strata_sha256'])
