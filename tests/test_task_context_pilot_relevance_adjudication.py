"""Original relevance labels survive exact three-person adjudication."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_relevance as relevance
from evals import task_context_pilot_relevance_adjudication as adj
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_relevance import study
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


@pytest.fixture
def panel(study):
    args, original = study
    partition = copy.deepcopy(original)
    for row in partition['cases']:
        row['reviewer_id'] = None
        for artifact in row['artifacts']:
            for segment in artifact['segments']:
                segment.update(label='unknown', required=False)
    specification = adj.specification(partition, 'reviewer_one', 'reviewer_two', 'reviewer_three')
    plan = adj.freeze(args, specification, confirmed=True)
    pin = plan['adjudication_plan_sha256']
    submissions = []
    for role in ('first', 'second'):
        labels = copy.deepcopy(original)
        for row in labels['cases']:
            row['reviewer_id'] = plan['specification']['reviewers'][role]
        submissions.append(labels)
    return args, plan, pin, *submissions


def disputes(panel):
    args, plan, pin, first, second = panel
    packet = adj.prepare_disputes(args, plan, pin, first, ab.digest(first),
                                 second, ab.digest(second), confirmed=True)
    decisions = adj.decision_template(plan, pin, packet, packet['dispute_packet_sha256'])
    return packet, decisions


def finish(panel, packet, decisions, *, minimum=10000):
    args, plan, pin, first, second = panel
    criteria = relevance.criteria(args[4], 'augmented', minimum, minimum, minimum, 10000)
    return adj.review(args, plan, pin, first, ab.digest(first), second, ab.digest(second),
                      packet, packet['dispute_packet_sha256'], decisions, ab.digest(decisions),
                      criteria, ab.digest(criteria), confirmed=True)


def change(panel, case=0, artifact=1, segment=0, *, label='unknown', required=False):
    panel[-1]['cases'][case]['artifacts'][artifact]['segments'][segment].update(
        label=label, required=required)


def resolve(packet, decisions, *, side='first'):
    for dispute, decision in zip(packet['entries'], decisions['entries']):
        decision.update(**dispute[side], reason='Independent inspection of exact retained passage.')
    return decisions


def test_agreement_preserves_original_partition_and_scores(panel):
    args, plan, pin, first, second = panel
    packet, decisions = disputes(panel)
    assert packet['counts']['agree'] == plan['segment_count']
    assert packet['entries'] == decisions['entries'] == []
    result, final = finish(panel, packet, decisions)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['original_decision'] == result['decision']
    assert result['cleared_required_allegation_count'] == 0
    assert adj._geometry(final) == adj._geometry(first)
    assert all(row['reviewer_id'] == 'reviewer_three' for row in final['cases'])
    assert all(adj._judgment(x) == adj._judgment(y) for _, _, x, y in adj._aligned(first, final))
    assert result['final_labels_sha256'] == ab.digest(final)
    assert not result['reviewer_independence_verified']
    assert not result['execution_authorized']
    assert finish(panel, packet, decisions) == (result, final)


def test_disputed_required_passage_cannot_silently_disappear(panel):
    change(panel, case=1, artifact=1, label='relevant', required=False)
    packet, decisions = disputes(panel)
    assert packet['counts']['disagree'] == 1
    assert packet['counts']['required_disagreements'] == 1
    assert packet['counts']['disputed_required_allegations'] == 1
    result, final = finish(panel, packet, resolve(packet, decisions, side='second'))
    assert result['original_decision'] == 'declared_criteria_met_review_required'
    assert result['decision'] == 'additional_evidence_required'
    assert result['additional_required_allegation_review_needed']
    assert result['cleared_required_dispute_ids'] == [packet['entries'][0]['dispute_id']]
    assert not final['cases'][1]['artifacts'][1]['segments'][0]['required']


def test_confirmed_required_passage_keeps_original_decision(panel):
    change(panel, case=1, artifact=1, label='unknown')
    packet, decisions = disputes(panel)
    assert packet['counts']['label_disagreements'] == 1
    result, final = finish(panel, packet, resolve(packet, decisions))
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['cleared_required_allegation_count'] == 0
    assert final['cases'][1]['artifacts'][1]['segments'][0]['required']


def test_known_failure_survives_cleared_allegation(panel):
    # The unselected extra artifact becomes explicitly required in both
    # submissions; the original holdout recall and required gates fail.
    for submission in panel[-2:]:
        submission['cases'][1]['artifacts'][3]['segments'][0].update(label='relevant', required=True)
    change(panel, case=1, artifact=1, label='relevant', required=False)
    packet, decisions = disputes(panel)
    result, _ = finish(panel, packet, resolve(packet, decisions, side='second'))
    assert result['original_decision'] == result['decision'] == 'criteria_not_met'
    assert result['additional_required_allegation_review_needed']


@pytest.mark.parametrize('bad', [
    'same-reviewer', 'same-reviewer-case', 'ground-truth', 'labelled-partition',
    'assigned-partition', 'missing-partition', 'changed-plan', 'wrong-plan-pin',
])
def test_freeze_and_template_refuse_invalid_roster_or_partition(panel, bad):
    args, plan, pin, _, _ = panel
    spec = copy.deepcopy(plan['specification'])
    if bad == 'same-reviewer':
        spec['reviewers']['second'] = spec['reviewers']['first']
    elif bad == 'same-reviewer-case':
        spec['reviewers']['second'] = spec['reviewers']['first'].upper()
    elif bad == 'ground-truth':
        spec['reviewers']['adjudicator'] = args[0]['cases'][0]['ground_truth_reviewer_id']
    elif bad == 'labelled-partition':
        spec['partition']['cases'][0]['artifacts'][0]['segments'][0]['label'] = 'relevant'
    elif bad == 'assigned-partition':
        spec['partition']['cases'][0]['reviewer_id'] = 'reviewer_one'
    elif bad == 'missing-partition':
        spec['partition']['cases'].pop()
    elif bad == 'changed-plan':
        plan['execution_authorized'] = True
    else:
        pin = '0'*64
    with pytest.raises(ValueError):
        if bad in ('changed-plan', 'wrong-plan-pin'):
            adj.reviewer_template(args, plan, pin, 'first', confirmed=True)
        else:
            adj.freeze(args, spec, confirmed=True)


@pytest.mark.parametrize('bad', [
    'wrong-reviewer', 'wrong-partition', 'missing-segment', 'first-pin', 'second-pin',
    'changed-context', 'changed-artifact',
])
def test_complete_submissions_and_exact_context_required(panel, bad):
    args, plan, pin, first, second = panel
    first_pin, second_pin = ab.digest(first), ab.digest(second)
    if bad == 'wrong-reviewer':
        second['cases'][0]['reviewer_id'] = 'reviewer_one'
        second_pin = ab.digest(second)
    elif bad == 'wrong-partition':
        segments = second['cases'][0]['artifacts'][1]['segments']
        segments[0]['end'] += 1
        segments[1]['start'] += 1
        second_pin = ab.digest(second)
    elif bad == 'missing-segment':
        first['cases'][0]['artifacts'][1]['segments'].pop()
        first_pin = ab.digest(first)
    elif bad == 'first-pin':
        first_pin = '0'*64
    elif bad == 'second-pin':
        second_pin = '0'*64
    elif bad == 'changed-context':
        (args[5] / args[0]['cases'][0]['case_id'] / 'control.context').write_bytes(b'changed')
    else:
        (args[2] / args[0]['cases'][0]['case_id'] / 'base.txt').write_bytes(b'changed')
    with pytest.raises(ValueError):
        adj.prepare_disputes(args, plan, pin, first, first_pin, second, second_pin, confirmed=True)


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'wrong-id', 'unknown-required', 'bool', 'empty-reason',
    'wrong-adjudicator', 'wrong-packet', 'wrong-pin', 'changed-packet',
])
def test_no_implicit_or_unpinned_dispute_resolution(panel, bad):
    change(panel)
    packet, decisions = disputes(panel)
    resolve(packet, decisions)
    args, plan, pin, first, second = panel
    if bad == 'missing':
        decisions['entries'].pop()
    elif bad == 'extra':
        decisions['entries'].append(copy.deepcopy(decisions['entries'][0]))
    elif bad == 'wrong-id':
        decisions['entries'][0]['dispute_id'] = '0'*64
    elif bad == 'unknown-required':
        decisions['entries'][0].update(label='unknown', required=True)
    elif bad == 'bool':
        decisions['entries'][0]['required'] = 1
    elif bad == 'empty-reason':
        decisions['entries'][0]['reason'] = ' '
    elif bad == 'wrong-adjudicator':
        decisions['adjudicator_id'] = 'reviewer_one'
    elif bad == 'wrong-packet':
        decisions['dispute_packet_sha256'] = '0'*64
    elif bad == 'changed-packet':
        packet['entries'][0]['first']['required'] = False
    criteria = relevance.criteria(args[4], 'augmented', 10000, 10000, 10000, 10000)
    dp = '0'*64 if bad == 'wrong-pin' else ab.digest(decisions)
    with pytest.raises(ValueError):
        adj.review(args, plan, pin, first, ab.digest(first), second, ab.digest(second),
                   packet, packet['dispute_packet_sha256'], decisions, dp,
                   criteria, ab.digest(criteria), confirmed=True)


def test_cli_complete_private_workflow(panel, tmp_path, capsys):
    args, plan, pin, first, second = panel
    spec, es, artifacts, original, original_pin, contexts = args
    common = ['--artifacts', str(artifacts), '--contexts', str(contexts),
              '--context-plan-sha256', original_pin, '--confirm-local']
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return path
    for name, value in (('enrollment-spec', spec), ('evidence-spec', es), ('context-plan', original)):
        common.extend(('--' + name, str(write(name, value))))
    frozen_path = tmp_path / 'frozen.json'
    assert adj.main(['freeze', *common, '--specification', str(write('specification', plan['specification'])),
                     '--output', str(frozen_path)]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert ws.load_json(frozen_path) == plan
    common.extend(('--adjudication-plan', str(frozen_path), '--adjudication-plan-sha256', pin))
    template = tmp_path / 'reviewer.json'
    assert adj.main(['reviewer-template', *common, '--role', 'first', '--output', str(template)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(template))
    assert all(row['reviewer_id'] == 'reviewer_one' for row in ws.load_json(template)['cases'])
    change(panel, case=1)
    for name, value in (('first', first), ('second', second)):
        common.extend(('--' + name, str(write(name, value)), '--' + name + '-sha256', ab.digest(value)))
    packet_path, template_path = tmp_path / 'packet.json', tmp_path / 'decisions-template.json'
    assert adj.main(['prepare-disputes', *common, '--output', str(packet_path),
                     '--decision-template', str(template_path)]) == 0
    packet, decisions = ws.load_json(packet_path), ws.load_json(template_path)
    assert capsys.readouterr().out.strip() == packet['dispute_packet_sha256']
    resolve(packet, decisions)
    criteria = relevance.criteria(original_pin, 'augmented', 10000, 10000, 10000, 10000)
    for name, path, digest in (
        ('packet', packet_path, packet['dispute_packet_sha256']),
        ('decisions', write('decisions', decisions), ab.digest(decisions)),
        ('criteria', write('criteria', criteria), ab.digest(criteria)),
    ):
        common.extend(('--' + name, str(path), '--' + name + '-sha256', digest))
    report, labels = tmp_path / 'report.json', tmp_path / 'final.json'
    assert adj.main(['review', *common, '--output', str(report), '--final-labels', str(labels)]) == 0
    result, final = ws.load_json(report), ws.load_json(labels)
    assert capsys.readouterr().out.strip() == result['adjudicated_relevance_sha256']
    assert result['final_labels_sha256'] == ab.digest(final)
    assert result['decision'] == 'declared_criteria_met_review_required'
