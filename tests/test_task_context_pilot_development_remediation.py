"""Development-only remediation, scope isolation and exact candidate comparison."""
import copy
from itertools import product

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_context_evidence as evidence
from evals import task_context_pilot_development_remediation as dev
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_context_evidence import approved, prepare
from test_task_context_pilot_enrollment import setup


@pytest.fixture
def study(approved):
    spec, es, root, contexts = approved[:4]
    plan, pin, _ = prepare(approved)
    args = (spec, es, root, plan, pin, contexts)
    labels = dev.template(args, confirmed=True)
    for row in labels['cases']:
        row['reviewer_id'] = 'development_reviewer'
        cid = row['case_id']
        for item in row['artifacts']:
            aid = item['artifact_id']
            if aid == 'missing':
                continue
            raw = (root / cid / (aid + '.txt')).read_bytes()
            if aid == 'extra':
                item['segments'][0]['label'] = 'unknown'
            else:
                split = raw.index(b'\n')
                if aid == 'obs':
                    split += 1
                start = 5 if aid == 'knowledge' else 0
                item['segments'] = (
                    [{'start': 0, 'end': start, 'label': 'irrelevant', 'required': False}]
                    if start else []) + [
                    {'start': start, 'end': split, 'label': 'relevant', 'required': True},
                    {'start': split, 'end': len(raw), 'label': 'irrelevant', 'required': False},
                ]
    return args, labels


def run(study):
    args, labels = study
    return dev.worklist(args, labels, ab.digest(labels), confirmed=True)


def candidate(study, tmp_path):
    args, labels = study
    spec, es, root, old, pin, contexts = args
    proposed = copy.deepcopy(es)
    cid = labels['cases'][0]['case_id']
    row = next(r for r in proposed['cases'] if r['case_id'] == cid)
    for arm in ('observed', 'augmented'):
        selected = next(r for r in row['arms'][arm] if r['artifact_id'] == 'obs')
        selected['ranges'][0]['end'] += 1
    selected = next(r for r in row['arms']['augmented'] if r['artifact_id'] == 'knowledge')
    selected['ranges'][0]['start'] = 5
    new = dev.candidate_preflight(args, proposed, confirmed=True)
    np = new['context_plan_sha256']
    dest = tmp_path / 'candidate-contexts'
    evidence.export(spec, proposed, root, new, np, dest, confirmed=True)
    return proposed, new, np, dest


def compare(study, new):
    args, labels = study
    return dev.compare(args, labels, ab.digest(labels), *new, confirmed=True)


def test_development_template_and_exact_private_worklist(study):
    args, labels = study
    template = dev.template(args, confirmed=True)
    assert template['format'] == dev.SPEC
    assert [r['case_id'] for r in template['cases']] == ['dev1']
    assert template['cases'][0]['reviewer_id'] is None
    result = run(study)
    assert result['development_case_count'] == 1
    assert not result['holdout_labels_supplied'] and not result['holdout_metrics_emitted']
    assert not result['automatic_selection_performed']
    actions = result['cases'][0]['review_actions']
    counts = result['action_counts']
    assert sum(counts.values()) == len(actions)
    assert counts['investigate_unavailable_artifact'] == 3
    assert counts['review_missing_required_passage'] == 2
    assert counts['review_ineligible_required_passage'] == 3
    assert counts['review_selected_irrelevant_passage'] == 1
    assert counts['review_unselected_unknown_passage'] == 3
    for action in actions:
        if action['affected_ranges']:
            raw = (args[2] / 'dev1' / (action['artifact_id'] + '.txt')).read_bytes()
            assert action['affected_bytes'] == sum(r['bytes'] for r in action['affected_ranges'])
            for span in action['affected_ranges']:
                assert collector.sha(raw[span['start']:span['end']]) == span['sha256']
        if action['action'] == 'review_ineligible_required_passage':
            assert not action['arm_eligible_under_original_declaration']
        if action['action'] == 'review_missing_required_passage':
            assert action['affected_bytes'] == 1
    encoded = collector.encode(result).decode()
    for secret in ('invoice1', 'claim2', 'development_reviewer', 'WITHHELD',
                   'Private coordinator omission reason'):
        assert secret not in encoded
    assert result == run(study)


def test_exact_partition_and_difference_exhaustive_small_intervals():
    # Compare against a simple set-of-bytes oracle over every subset of
    # a six-byte artifact. The implementation uses bounded intervals.
    def ranges(bits):
        return [{'start': i, 'end': i+1} for i, v in enumerate(bits) if v]
    def positions(spans):
        return {i for span in spans for i in range(span['start'], span['end'])}
    for bits in product((False, True), repeat=6):
        original = ranges(bits)
        expected = positions(original)
        for start in range(6):
            for end in range(start+1, 7):
                selected, missing = dev._partition(start, end, original)
                domain = set(range(start, end))
                assert positions(selected) == domain & expected
                assert positions(missing) == domain - expected
        for other in product((False, True), repeat=6):
            b = ranges(other)
            assert positions(dev._difference(original, b)) == expected - positions(b)


def test_candidate_development_improvement_and_exact_heldout_bytes(study, tmp_path):
    revised = candidate(study, tmp_path)
    result = compare(study, revised)
    assert result['original_holdout_selection_unchanged']
    assert result['original_artifact_population_and_eligibility_unchanged']
    assert not result['fresh_holdout_validation_performed']
    assert not result['candidate_approved_for_deployment']
    assert not result['execution_authorized']
    row = result['cases'][0]
    changes = {a['arm']: a for a in row['selection_changes']}
    assert changes['control']['changed_artifacts'] == []
    assert changes['observed']['gained_bytes_by_label']['relevant'] == 1
    assert changes['augmented']['gained_bytes_by_label']['relevant'] == 1
    assert changes['augmented']['lost_bytes_by_label']['irrelevant'] == 5
    assert changes['augmented']['new_selected_excerpt_bytes'] == changes['augmented']['old_selected_excerpt_bytes'] - 4
    before, after = row['original_metrics']['arms']['augmented'], row['candidate_metrics']['arms']['augmented']
    assert before['required_passages_partially_selected'] == 1
    assert after['required_passages_partially_selected'] == 0
    assert after['all_declared_required_passages_selected']
    args, labels = study
    for case in args[0]['cases']:
        if case['fold'] == 'holdout':
            for arm in ab.ARMS:
                filename = arm + '.context'
                assert (args[5] / case['case_id'] / filename).read_bytes() == (
                    revised[-1] / case['case_id'] / filename).read_bytes()
    assert result == compare(study, revised)


@pytest.mark.parametrize('bad', [
    'holdout-label', 'missing-label', 'wrong-format', 'wrong-plan-pin',
    'wrong-label-pin', 'reviewer', 'geometry', 'artifact-pin',
    'changed-original-context',
])
def test_development_labels_do_not_accept_heldout_judgments(study, bad):
    args, labels = study
    if bad == 'holdout-label':
        row = copy.deepcopy(labels['cases'][0])
        row['case_id'] = 'invoice1'
        labels['cases'].append(row)
    elif bad == 'missing-label':
        labels['cases'] = []
    elif bad == 'wrong-format':
        labels['format'] = 'wrong'
    elif bad == 'wrong-plan-pin':
        labels['context_plan_sha256'] = '0'*64
    elif bad == 'reviewer':
        labels['cases'][0]['reviewer_id'] = next(c['ground_truth_reviewer_id'] for c in args[0]['cases']
                                                  if c['fold'] == 'development')
    elif bad == 'geometry':
        labels['cases'][0]['artifacts'][0]['segments'][0]['end'] -= 1
    elif bad == 'artifact-pin':
        labels['cases'][0]['artifacts'][0]['content_sha256'] = '0'*64
    elif bad == 'changed-original-context':
        (args[5] / 'dev1' / 'control.context').write_bytes(b'changed')
    pin = '0'*64 if bad == 'wrong-label-pin' else ab.digest(labels)
    with pytest.raises(ValueError):
        dev.worklist(args, labels, pin, confirmed=True)


@pytest.mark.parametrize('bad', [
    'holdout-reason', 'holdout-selection', 'holdout-role', 'dev-eligibility',
    'dev-pin', 'dev-role', 'missing-case', 'case-order', 'control-contamination',
    'baseline-mismatch', 'wrong-enrollment',
])
def test_candidate_preflight_refuses_changes_to_heldout_or_artifact_scope(study, bad):
    args, labels = study
    proposed = copy.deepcopy(args[1])
    heldout = next(r for r in proposed['cases'] if r['case_id'] == 'invoice1')
    development = next(r for r in proposed['cases'] if r['case_id'] == 'dev1')
    if bad == 'holdout-reason':
        heldout['arms']['control'][1]['reason'] = 'changed'
    elif bad == 'holdout-selection':
        heldout['arms']['augmented'][1]['ranges'][0]['end'] += 1
    elif bad == 'holdout-role':
        heldout['artifacts'][1]['declared_role'] = 'other_approved'
    elif bad == 'dev-eligibility':
        development['artifacts'][1]['allowed_arms'] = list(ab.ARMS)
    elif bad == 'dev-pin':
        development['artifacts'][1]['content_sha256'] = '0'*64
    elif bad == 'dev-role':
        development['artifacts'][1]['declared_role'] = 'other_approved'
    elif bad == 'missing-case':
        proposed['cases'].pop()
    elif bad == 'case-order':
        proposed['cases'].reverse()
    elif bad == 'control-contamination':
        development['arms']['control'][1] = copy.deepcopy(development['arms']['observed'][1])
    elif bad == 'baseline-mismatch':
        development['arms']['control'][0]['ranges'][0]['end'] -= 1
    else:
        proposed['enrollment_specification_sha256'] = '0'*64
    with pytest.raises(ValueError):
        dev.candidate_preflight(args, proposed, confirmed=True)


@pytest.mark.parametrize('bad', ['pin', 'candidate-context', 'original-context', 'candidate-spec', 'overlap'])
def test_exact_original_and_candidate_bytes_required(study, tmp_path, bad):
    new = list(candidate(study, tmp_path))
    args, labels = study
    if bad == 'pin':
        new[2] = '0'*64
    elif bad == 'candidate-context':
        (new[3] / 'dev1' / 'augmented.context').write_bytes(b'changed')
    elif bad == 'original-context':
        (args[5] / 'dev1' / 'augmented.context').write_bytes(b'changed')
    elif bad == 'candidate-spec':
        new[0]['cases'][0]['arms']['control'][1]['reason'] = 'changed'
    else:
        new[3] = args[5]
    with pytest.raises(ValueError):
        compare(study, new)


def test_same_selected_bytes_with_changed_order_and_reason(study, tmp_path):
    args, labels = study
    proposed = copy.deepcopy(args[1])
    row = next(r for r in proposed['cases'] if r['case_id'] == 'dev1')
    arm = row['arms']['augmented']
    arm[1], arm[2] = arm[2], arm[1]
    row['arms']['control'][1]['reason'] = 'new private reason'
    new = dev.candidate_preflight(args, proposed, confirmed=True)
    pin = new['context_plan_sha256']
    destination = tmp_path / 'new-contexts'
    evidence.export(args[0], proposed, args[2], new, pin, destination, confirmed=True)
    result = compare(study, (proposed, new, pin, destination))
    changes = {a['arm']: a for a in result['cases'][0]['selection_changes']}
    assert changes['augmented']['decision_order_changed']
    assert changes['augmented']['old_context_sha256'] != changes['augmented']['new_context_sha256']
    assert sum(changes['augmented']['gained_bytes_by_label'].values()) == 0
    assert sum(changes['augmented']['lost_bytes_by_label'].values()) == 0
    control = changes['control']['changed_artifacts']
    assert len(control) == 1 and control[0]['private_reason_changed']
    assert 'new private reason' not in str(result)


def test_cli_template_worklist_preflight_and_comparison(study, tmp_path, capsys):
    args, labels = study
    spec, es, root, plan, pin, contexts = args
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return path
    common = ['--artifacts', str(root), '--contexts', str(contexts),
              '--context-plan-sha256', pin, '--confirm-local']
    for name, value in (('enrollment-spec', spec), ('evidence-spec', es), ('context-plan', plan)):
        common.extend(('--' + name, str(write(name, value))))
    template = tmp_path / 'template.json'
    assert dev.main(['template', *common, '--output', str(template)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(template))
    assert len(ws.load_json(template)['cases']) == 1
    label_flags = ['--labels', str(write('labels', labels)), '--labels-sha256', ab.digest(labels)]
    worklist = tmp_path / 'worklist.json'
    assert dev.main(['worklist', *common, *label_flags, '--output', str(worklist)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == ws.load_json(worklist)['development_remediation_sha256']
    proposed, new, np, dest = candidate(study, tmp_path)
    spec_flags = ['--candidate-spec', str(write('candidate-spec', proposed))]
    new_plan = tmp_path / 'new-plan.json'
    assert dev.main(['candidate-preflight', *common, *spec_flags, '--output', str(new_plan)]) == 0
    assert capsys.readouterr().out.strip() == np
    assert ws.load_json(new_plan) == new
    flags = ['compare', *common, *label_flags, *spec_flags,
             '--candidate-plan', str(new_plan), '--candidate-plan-sha256', np,
             '--candidate-contexts', str(dest)]
    report = tmp_path / 'comparison.json'
    assert dev.main([*flags, '--output', str(report)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == ws.load_json(report)['development_revision_sha256']
    assert dev.main([*flags, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == digest
