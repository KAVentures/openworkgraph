"""Exact retained passage accounting and conservative independent relevance gates."""
from fractions import Fraction
from itertools import product

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_gate as gate
from evals import task_context_pilot_relevance as relevance
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_context_evidence import approved, prepare
from test_task_context_pilot_enrollment import setup


@pytest.fixture
def study(approved):
    spec, es, root, contexts = approved[:4]
    plan, pin, _ = prepare(approved)
    args = (spec, es, root, plan, pin, contexts)
    labels = relevance.template(*args, confirmed=True)
    for row in labels['cases']:
        row['reviewer_id'] = 'independent_passage_reviewer'
        cid = row['case_id']
        for item in row['artifacts']:
            aid = item['artifact_id']
            if aid == 'missing':
                continue
            raw = (root / cid / (aid + '.txt')).read_bytes()
            if aid == 'extra':
                item['segments'] = [{'start': 0, 'end': len(raw), 'label': 'irrelevant', 'required': False}]
            else:
                split = raw.index(b'\n')
                item['segments'] = [
                    {'start': 0, 'end': split, 'label': 'relevant', 'required': True},
                    {'start': split, 'end': len(raw), 'label': 'irrelevant', 'required': False},
                ]
    return args, labels


def run(study, *, primary='augmented', minimum=10000, unavailable=10000):
    args, labels = study
    thresholds = relevance.criteria(args[4], primary, minimum, minimum, minimum, unavailable)
    return relevance.review(*args, labels, ab.digest(labels), thresholds, ab.digest(thresholds), confirmed=True)


def test_exact_required_passage_and_retained_pool_metrics(study):
    result = run(study)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert set(result['holdout_gates'].values()) == {'met'}
    assert not result['semantic_relevance_verified']
    assert not result['unretained_evidence_coverage_verified']
    assert not result['execution_authorized']
    assert result['unique_cases'] == 3
    for fold, count in (('development', 1), ('holdout', 2)):
        group = result['by_fold'][fold]
        assert group['unique_cases'] == count
        assert group['unavailable_artifacts'] == count
        assert group['cases_with_unavailable_artifacts'] == count
        for arm in ab.ARMS:
            m = group['arms'][arm]
            assert m['pooled_byte_precision_bounds'] == gate.describe((Fraction(1), Fraction(1)))
        augmented = group['arms']['augmented']
        assert augmented['pooled_retained_byte_recall_bounds'] == gate.describe((Fraction(1), Fraction(1)))
        assert augmented['required_passages_fully_selected'] == 3 * count
        assert group['arms']['control']['required_passages_not_selected'] == 2 * count
        assert group['arms']['observed']['required_passages_not_selected'] == count
    assert result == run(study)
    assert result['relevance_review_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'relevance_review_sha256'})
    encoded = collector.encode(result).decode()
    for secret in ('independent_passage_reviewer', 'WITHHELD', 'Private coordinator omission reason'):
        assert secret not in encoded


def test_known_omissions_and_unavailable_gate_are_not_hidden(study):
    observed = run(study, primary='observed')
    assert observed['decision'] == 'criteria_not_met'
    assert observed['holdout_gates']['minimum_required_complete_cases'] == 'not_met'
    assert observed['holdout_gates']['minimum_macro_retained_recall'] == 'not_met'
    absent = run(study, unavailable=0)
    assert absent['decision'] == 'criteria_not_met'
    assert absent['holdout_gates']['maximum_unavailable_cases'] == 'not_met'


def test_unknown_labels_and_missing_required_declarations_remain_unresolved(study):
    args, labels = study
    for row in labels['cases']:
        for artifact in row['artifacts']:
            for seg in artifact['segments']:
                seg.update(label='unknown', required=False)
    report = run(study, minimum=8000)
    assert report['decision'] == 'additional_evidence_required'
    assert report['holdout_gates']['minimum_macro_precision'] == 'unresolved'
    assert report['holdout_gates']['minimum_macro_retained_recall'] == 'unresolved'
    assert report['holdout_gates']['minimum_required_complete_cases'] == 'unresolved'
    for m in report['by_fold']['holdout']['arms'].values():
        assert m['cases_without_declared_required_passages'] == 2
        assert m['macro_case_precision_bounds'] == gate.describe((Fraction(0), Fraction(1)))


def test_partial_required_segment_and_irrelevant_selected_bytes(study):
    args, labels = study
    for row in labels['cases']:
        obs = next(a for a in row['artifacts'] if a['artifact_id'] == 'obs')
        length = obs['segments'][-1]['end']
        split = obs['segments'][0]['end']
        obs['segments'] = [
            {'start': 0, 'end': 3, 'label': 'irrelevant', 'required': False},
            {'start': 3, 'end': split + 1, 'label': 'relevant', 'required': True},
            {'start': split + 1, 'end': length, 'label': 'irrelevant', 'required': False},
        ]
    result = run(study)
    assert result['decision'] == 'criteria_not_met'
    for row in result['cases']:
        arm = row['arms']['augmented']
        assert arm['required_passages_partially_selected'] == 1
        assert arm['selected_bytes_by_label']['irrelevant'] == 3
        assert not arm['all_declared_required_passages_selected']
        assert gate.parse(arm['precision_bounds']['upper']) < 1


def test_recall_bounds_exhaustive_small_unknown_label_assignments():
    # Exhaustively test all retained counts up to three bytes in each group.
    # Known relevant present: formula must equal exact extremal assignments.
    for r, u, i in product(range(1, 4), range(4), range(4)):
        retained = {'relevant': r, 'unknown': u, 'irrelevant': i}
        for rs, us, ins in product(range(r+1), range(u+1), range(i+1)):
            selected = {'relevant': rs, 'unknown': us, 'irrelevant': ins}
            values = [Fraction(rs + x, r + x + y)
                      for x in range(us+1) for y in range(u-us+1)]
            assert relevance._recall(retained, selected) == (min(values), max(values))
    assert relevance._recall({'relevant': 0, 'unknown': 0, 'irrelevant': 2},
                             {'relevant': 0, 'unknown': 0, 'irrelevant': 1}) is None
    assert relevance._precision(dict.fromkeys(relevance.LABELS, 0)) is None


@pytest.mark.parametrize('bad', [
    'missing-case', 'case-order', 'missing-artifact', 'artifact-order', 'content-pin',
    'reviewer', 'ground-truth', 'empty-segments', 'gap', 'overlap', 'short',
    'overflow', 'unicode-split', 'bool-offset', 'unknown-label', 'required-unknown',
    'required-irrel', 'required-int', 'unavailable-label', 'extra-field',
    'wrong-context-pin', 'wrong-label-pin', 'wrong-criteria-pin', 'bool-threshold',
    'changed-context', 'changed-artifact',
])
def test_invalid_or_incomplete_declarations_refused(study, bad):
    args, labels = study
    row = labels['cases'][0]
    base = row['artifacts'][0]
    segs = base['segments']
    if bad == 'missing-case':
        labels['cases'].pop()
    elif bad == 'case-order':
        labels['cases'].reverse()
    elif bad == 'missing-artifact':
        row['artifacts'].pop()
    elif bad == 'artifact-order':
        row['artifacts'].reverse()
    elif bad == 'content-pin':
        base['content_sha256'] = '0'*64
    elif bad == 'reviewer':
        row['reviewer_id'] = None
    elif bad == 'ground-truth':
        row['reviewer_id'] = args[0]['cases'][0]['ground_truth_reviewer_id'].upper()
    elif bad == 'empty-segments':
        base['segments'] = []
    elif bad == 'gap':
        segs[1]['start'] += 1
    elif bad == 'overlap':
        segs[1]['start'] -= 1
    elif bad == 'short':
        segs[-1]['end'] -= 1
    elif bad == 'overflow':
        segs[-1]['end'] += 1
    elif bad == 'unicode-split':
        segs[0]['end'] = segs[1]['start'] = 1
    elif bad == 'bool-offset':
        segs[0]['start'] = False
    elif bad == 'unknown-label':
        segs[0]['label'] = 'not-a-label'
    elif bad == 'required-unknown':
        segs[0]['label'] = 'unknown'
    elif bad == 'required-irrel':
        segs[0]['label'] = 'irrelevant'
    elif bad == 'required-int':
        segs[0]['required'] = 1
    elif bad == 'unavailable-label':
        row['artifacts'][-1]['segments'] = [dict(segs[0])]
    elif bad == 'extra-field':
        segs[0]['extra'] = True
    elif bad == 'wrong-context-pin':
        labels['context_plan_sha256'] = '0'*64
    elif bad == 'changed-context':
        (args[5] / row['case_id'] / 'control.context').write_bytes(b'changed')
    elif bad == 'changed-artifact':
        (args[2] / row['case_id'] / 'base.txt').write_bytes(b'changed')
    thresholds = relevance.criteria(args[4], 'augmented', 10000, 10000, 10000, 10000)
    if bad == 'bool-threshold':
        thresholds['min_precision_bps'] = True
    lp = '0'*64 if bad == 'wrong-label-pin' else ab.digest(labels)
    tp = '0'*64 if bad == 'wrong-criteria-pin' else ab.digest(thresholds)
    with pytest.raises((ValueError, UnicodeError, OSError)):
        relevance.review(*args, labels, lp, thresholds, tp, confirmed=True)


def test_cli_template_and_exact_report_reproduction(study, tmp_path, capsys):
    args, labels = study
    spec, es, artifacts, plan, pin, contexts = args
    common = ['--artifacts', str(artifacts), '--contexts', str(contexts),
              '--context-plan-sha256', pin, '--confirm-local']
    for name, value in (('enrollment-spec', spec), ('evidence-spec', es), ('context-plan', plan)):
        p = tmp_path / (name + '.json')
        collector.save(p, ws.json_bytes(value))
        common.extend(('--' + name, str(p)))
    template = tmp_path / 'template.json'
    assert relevance.main(['template', *common, '--output', str(template)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(template))
    assert all(row['reviewer_id'] is None for row in ws.load_json(template)['cases'])
    criteria = relevance.criteria(pin, 'augmented', 10000, 10000, 10000, 10000)
    for name, value in (('labels', labels), ('criteria', criteria)):
        p = tmp_path / (name + '.json')
        collector.save(p, ws.json_bytes(value))
        common.extend(('--' + name, str(p), '--' + name + '-sha256', ab.digest(value)))
    report = tmp_path / 'relevance.json'
    assert relevance.main(['review', *common, '--output', str(report)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == ws.load_json(report)['relevance_review_sha256']
    assert relevance.main(['review', *common, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == digest
    report.write_bytes(report.read_bytes() + b'\n')
    with pytest.raises(SystemExit) as exc:
        relevance.main(['review', *common, '--verify-report', str(report)])
    assert exc.value.code == 2
