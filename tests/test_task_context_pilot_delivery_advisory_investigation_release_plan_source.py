"""Release decision source adapter retains exact review provenance and coverage."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_release_plan_source as adapter
from test_task_context_pilot_delivery_advisory_investigation_release_decision import original, declaration, review


def reviewed():
    source = original()
    value = declaration(source)
    for row, state in zip(value['proposals'], decision.STATES):
        if state != 'pending':
            row.update(state=state, declared_review_date='2027-01-05', note='Explicit local declaration')
    return review(source, value)


def resign(report):
    report[decision.PIN] = decision.digest({k: v for k, v in report.items() if k != decision.PIN})
    return report[decision.PIN]


def test_exact_release_source_and_origin():
    report = reviewed()
    pin = report[decision.PIN]
    rows = adapter.source(report, pin)
    assert rows == report['proposals']
    assert [row['declared_human_disposition'] for row in rows] == list(decision.STATES)
    assert adapter.origin(report, pin) == {
        'source_kind': 'release_review', 'release_decision_sha256': pin,
        'release_return_report_sha256': report['return_report_sha256'],
        'release_declaration_sha256': report['declaration_sha256']}
    rows[0]['references'].clear()
    assert report['proposals'][0]['references'] == ['r001']


def test_due_dates_and_only_investigate():
    report = reviewed()
    rows = adapter.source(report, report[decision.PIN])
    adapter.check_due_dates(rows, [{'proposal_numbers': [2], 'due_date': '2027-01-05'}])
    adapter.check_due_dates(rows, [{'proposal_numbers': [2], 'due_date': '2027-02-01'}])
    for numbers, due in (([2], '2027-01-04'), ([1], '2027-01-05'), ([3], '2027-01-05'),
                         ([4], '2027-01-05'), ([99], '2027-01-05')):
        with pytest.raises(ValueError):
            adapter.check_due_dates(rows, [{'proposal_numbers': numbers, 'due_date': due}])


@pytest.mark.parametrize('fault', ['wrong_pin', 'authority', 'chronology', 'missing_row', 'ordinal',
                                  'summary', 'human_flag', 'pending_date', 'missing_note',
                                  'wrong_proposal_digest', 'reference', 'reference_pin', 'category'])
def test_invalid_resigned_source_refused(fault):
    report = reviewed()
    row = report['proposals'][1]
    if fault == 'wrong_pin':
        with pytest.raises(ValueError):
            adapter.source(report, '0' * 64)
        return
    if fault == 'authority':
        report['execution_authorized'] = True
    elif fault == 'chronology':
        report['chronological_order_verified'] = True
    elif fault == 'missing_row':
        report['proposals'].pop()
    elif fault == 'ordinal':
        row['proposal_number'] = True
    elif fault == 'summary':
        report['disposition_counts']['decline'] = 0
    elif fault == 'human_flag':
        report['human_review_declared'] = False
    elif fault == 'pending_date':
        report['proposals'][0]['declared_review_date'] = '2027-01-05'
    elif fault == 'missing_note':
        row['private_decision_note'] = None
    elif fault == 'wrong_proposal_digest':
        row['proposal_sha256'] = '0' * 64
    elif fault == 'reference':
        row['references'] = ['r999']
    elif fault == 'reference_pin':
        row['original_untrusted_proposal']['original_references'][0]['row_sha256'] = 'bad'
        row['proposal_sha256'] = decision.digest(row['original_untrusted_proposal'])
    else:
        row['original_untrusted_proposal']['untrusted_advice']['category'] = 'execute'
        row['proposal_sha256'] = decision.digest(row['original_untrusted_proposal'])
    with pytest.raises(ValueError):
        adapter.source(report, resign(report))


def test_empty_proposals_remain_empty():
    report = review(original(0), declaration(original(0)))
    assert adapter.source(report, report[decision.PIN]) == []
    adapter.check_due_dates([], [])


def test_source_deterministic_without_mutation():
    report = reviewed()
    saved = deepcopy(report)
    assert adapter.source(report, report[decision.PIN]) == adapter.source(report, report[decision.PIN])
    assert report == saved
