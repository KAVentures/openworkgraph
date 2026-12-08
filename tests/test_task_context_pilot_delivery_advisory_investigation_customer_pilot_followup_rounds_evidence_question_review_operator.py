"""Exact human question review, guarded amendments and private reason custody."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as review
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator as batchop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_intake_operator as intakeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator import (
    planned, retained, response_for, returned, reconcile)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def proposed(planned):
    _, _, projected, spec, plan, packets = planned
    returns = [returned(packets[0], response_for(packets[0])),
               returned(packets[1], response_for(packets[1]))]
    result = reconcile(projected, plan, spec, packets, returns)
    return result, result[intake.PIN]


def change(row, state, reason, related=None):
    return {'question_sha256': row['question_sha256'], 'previous_declaration_row_sha256': review.digest(row),
            'state': state, 'reason_bytes_sha256': reason, 'related_question_sha256': related}


def declarations(value, expected):
    blank = review.template(value, expected, 'human-review-a', 'local-human', '2026-01-08')
    reasons = {sha256(raw).hexdigest(): raw for raw in (b'Inspect more source evidence.', b'Related question for inspection.')}
    one, two = reasons
    changes = [change(blank['questions'][0], 'request_source_evidence', one),
               change(blank['questions'][1], 'refer_to_existing_question', two,
                      blank['questions'][0]['question_sha256'])]
    result = review.apply_decisions(value, expected, blank, review.digest(blank), changes)
    return blank, result, reasons, changes


def test_disposition_retains_unreviewed_and_unreturned_inventory(proposed):
    value, expected = proposed
    blank, declared, reasons, _ = declarations(value, expected)
    report = review.project(value, expected, declared, review.digest(declared), reasons)
    assert review.validate_report(value, expected, declared, review.digest(declared), reasons,
                                  report, report[review.PIN]) == report
    assert report['question_count'] == 4
    assert report['questions_with_dispositions_count'] == 2
    assert report['question_state_counts']['request_source_evidence'] == 1
    assert report['question_state_counts']['refer_to_existing_question'] == 1
    assert report['question_state_counts']['unreviewed'] == 2
    assert report['response_state_counts'] == value['state_counts']
    assert report['missing_packet_count'] == 1
    assert report['frozen_inventory_count'] == value['frozen_inventory_count']
    assert not report['all_proposed_questions_have_dispositions']
    assert not report['proposal_text_verified']
    assert not report['original_gate_resolved']
    assert not report['access_authorized']
    raw = review.canonical(report)
    assert b'local-human' not in raw
    assert b'Inspect more source evidence.' not in raw
    assert b'Which original evidence should be inspected?' not in raw
    assert blank['questions'][0]['state'] == 'unreviewed'
    requested = next(row for row in report['items'] if row['question_state_counts']['request_source_evidence'])
    assert requested['all_proposed_questions_have_dispositions']
    assert requested['questions'][1]['related_question_sha256'] == requested['questions'][0]['question_sha256']
    assert all(not row['reviewer_declaration_modified'] for row in report['items'])


def test_zero_question_batch_does_not_claim_human_review_complete(planned):
    _, _, projected, spec, plan, packets = planned
    value = reconcile(projected, plan, spec, packets, [])
    expected = value[intake.PIN]
    blank = review.template(value, expected, 'no-questions', 'local-human', '2026-01-08')
    assert blank['questions'] == []
    result = review.project(value, expected, blank, review.digest(blank), {})
    assert result['question_count'] == 0
    assert not result['all_proposed_questions_have_dispositions']
    assert result['missing_packet_count'] == 3
    assert result['response_state_counts']['selected_response_missing'] == 5


def test_guarded_amendment_refuses_stale_or_already_reviewed_rows(proposed):
    value, expected = proposed
    blank, declared, reasons, changes = declarations(value, expected)
    for proposed_changes in (
        [], [changes[0], changes[0]], list(reversed(changes)),
        [{**changes[0], 'previous_declaration_row_sha256': '0' * 64}],
        [{**changes[0], 'state': 'approved'}],
        [{**changes[0], 'state': 'unreviewed'}],
        [{**changes[0], 'related_question_sha256': blank['questions'][1]['question_sha256']}],
        [{**changes[0], 'state': 'refer_to_existing_question',
          'related_question_sha256': blank['questions'][1]['question_sha256']}],
    ):
        with pytest.raises(ValueError):
            review.apply_decisions(value, expected, blank, review.digest(blank), proposed_changes)
    with pytest.raises(ValueError):
        review.apply_decisions(value, expected, declared, review.digest(declared),
                               [change(declared['questions'][0], 'dismiss_as_not_useful', next(iter(reasons)))])
    across_item = change(blank['questions'][2], 'refer_to_existing_question', next(iter(reasons)),
                         blank['questions'][0]['question_sha256'])
    with pytest.raises(ValueError):
        review.apply_decisions(value, expected, blank, review.digest(blank), [changes[0], across_item])


def test_human_reason_exact_population_and_private_byte_validation(proposed):
    value, expected = proposed
    blank, declared, reasons, changes = declarations(value, expected)
    pin = review.digest(declared)
    first = next(iter(reasons))
    for bad in ({}, {first: reasons[first]}, {**reasons, '0' * 64: b'extra'},
                {**reasons, first: b'tampered'}, {**reasons, first: 'not bytes'}):
        with pytest.raises(ValueError):
            review.project(value, expected, declared, pin, bad)
    for raw in (b' ', b'\xff', b'x' * (review.MAX_REASON_BYTES + 1)):
        digest = sha256(raw).hexdigest()
        mutated = deepcopy(declared)
        mutated['questions'][0]['reason_bytes_sha256'] = digest
        revised = {key: data for key, data in reasons.items() if key != first}
        revised[digest] = raw
        with pytest.raises(ValueError):
            review.project(value, expected, mutated, review.digest(mutated), revised)


def test_reason_digest_reuse_is_reported_without_claiming_independence(proposed):
    value, expected = proposed
    blank, declared, reasons, changes = declarations(value, expected)
    first = next(iter(reasons))
    updated = deepcopy(declared)
    updated['questions'][1]['reason_bytes_sha256'] = first
    report = review.project(value, expected, updated, review.digest(updated), {first: reasons[first]})
    assert report['unique_reason_count'] == 1
    assert report['reused_reason_digest_count'] == 1
    rows = [question for row in report['items'] for question in row['questions']]
    assert rows[0]['reason_digest_reused']
    assert rows[1]['reason_digest_reused']
    assert not report['reviewer_identity_authenticated']


def test_resigned_declaration_or_report_cannot_change_original_question_identity(proposed):
    value, expected = proposed
    blank, declared, reasons, changes = declarations(value, expected)
    for mutate in (
        lambda x: x.update(intake_sha256='0' * 64),
        lambda x: x.update(declared_review_date='2026-02-31'),
        lambda x: x['questions'].pop(),
        lambda x: x['questions'].reverse(),
        lambda x: x['questions'][0].update(previous_question_sha256='0' * 64),
        lambda x: x['questions'][0].update(question_sha256='0' * 64),
        lambda x: x['questions'][0].update(state='execute'),
        lambda x: x['questions'][0].update(reason_bytes_sha256=None),
    ):
        bad = deepcopy(declared)
        mutate(bad)
        with pytest.raises(ValueError):
            review.project(value, expected, bad, review.digest(bad), reasons)
    result = review.project(value, expected, declared, review.digest(declared), reasons)
    bad = deepcopy(result)
    bad['original_gate_resolved'] = True
    reseal(bad, review.PIN)
    with pytest.raises(ValueError):
        review.validate_report(value, expected, declared, review.digest(declared), reasons, bad, bad[review.PIN])


@pytest.fixture
def review_sources(retained, tmp_path):
    args, root, receipt, plan, packets, binding = retained
    second_path, _ = save(tmp_path / 'response-two.json', response_for(packets[1]))
    second = json.loads(second_path.read_bytes())
    bindings = [binding, (packets[1][evidence.PIN], second[response.PIN], second_path)]
    index, summary = intakeop.index_preview(args, root, receipt[batchop.PIN], bindings, confirmed=True)
    path, pin = save(tmp_path / 'responses.json', index)
    intake_args = (args, root, receipt[batchop.PIN], path, pin)
    return intake_args, summary['batch_intake_sha256']


def test_local_guarded_authoring_and_retained_reason_round_trip(review_sources, tmp_path):
    args, expected = review_sources
    value, summary = op.template_preview(args, expected, 'human-review-a', 'local-human', '2026-01-08',
                                         confirmed=True)
    path = tmp_path / 'blank.json'
    pin = summary['declaration_bytes_sha256']
    assert op.template_retain(args, expected, 'human-review-a', 'local-human', '2026-01-08',
                              path, pin, confirmed=True) == summary
    rows = op.worklist(args, expected, path, pin, confirmed=True)['rows']
    assert rows[0]['previous_declaration_row_sha256'] == review.digest(value['questions'][0])
    assert rows[0]['proposal_text_untrusted']
    reason_path = tmp_path / 'reason.txt'
    reason_path.write_bytes(b'Inspect more source evidence.')
    reason_path.chmod(0o600)
    reason_pin = sha256(reason_path.read_bytes()).hexdigest()
    changes = [change(value['questions'][0], 'request_source_evidence', reason_pin)]
    bindings = [(reason_pin, reason_path)]
    amended, amended_receipt = op.amendment_preview(args, expected, path, pin, changes, bindings, confirmed=True)
    amended_path = tmp_path / 'amended.json'
    amended_pin = amended_receipt['declaration_bytes_sha256']
    assert op.amendment_retain(args, expected, path, pin, changes, bindings, amended_path, amended_pin,
                               confirmed=True) == amended_receipt
    assert op.amendment_retain(args, expected, path, pin, changes, bindings, amended_path, amended_pin,
                               verify=True, confirmed=True) == amended_receipt
    index, summary = op.reason_index_preview(args, expected, amended_path, amended_pin, bindings, confirmed=True)
    index_path = tmp_path / 'reasons.json'
    index_pin = summary['reason_index_bytes_sha256']
    assert op.reason_index_retain(args, expected, amended_path, amended_pin, bindings, index_path,
                                  index_pin, confirmed=True) == summary
    report_args = (args, expected, amended_path, amended_pin, index_path, index_pin)
    result = op.preview(*report_args, confirmed=True)
    assert result[review.PIN] == amended_receipt['review_sha256'] == summary['review_sha256']
    output = tmp_path / 'review-report.json'
    assert op.retain(*report_args, target=output, expected=result[review.PIN], confirmed=True) == result
    assert op.retain(*report_args, target=output, expected=result[review.PIN], verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in output.read_bytes()
    assert reason_path.read_bytes() not in output.read_bytes()
    assert json.loads(path.read_bytes()) == value
    assert json.loads(amended_path.read_bytes()) == amended
    assert json.loads(index_path.read_bytes()) == index
    assert result['question_state_counts']['request_source_evidence'] == 1
    assert result['question_state_counts']['unreviewed'] == 3
    with pytest.raises(ValueError):
        op.retain(*report_args, target=reason_path, expected=result[review.PIN], confirmed=True)
    reason_path.write_bytes(b'Changed reason.')
    with pytest.raises(ValueError):
        op.preview(*report_args, confirmed=True)


def test_question_review_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-question-review', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
