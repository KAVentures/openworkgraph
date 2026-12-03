"""Only explicit human evidence-request dispositions lead to original source drilldown."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator as reviewop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator import planned, retained
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator import (
    proposed, declarations, change, review_sources)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def reviewed(proposed, history):
    intake, pin = proposed
    _, roots = history
    snapshots = [historyop._load(*row) for row in roots]
    original = followup.project(snapshots)
    blank, declared, reasons, changes = declarations(intake, pin)
    result = review.project(intake, pin, declared, review.digest(declared), reasons)
    return snapshots, original, intake, pin, result, blank, declared, reasons


def test_explicit_human_request_links_to_exact_original_source_population(reviewed):
    snapshots, original, intake, pin, result, blank, declared, reasons = reviewed
    question = declared['questions'][0]['question_sha256']
    spec = op.specification(result[review.PIN], pin, [question], drill.MAX_BYTES)
    report = op.project(snapshots, original, original[followup.PIN], intake, pin, result, result[review.PIN],
                        spec, op.digest(spec))
    assert report['selected_question_count'] == 1
    assert report['selected_original_item_count'] == 1
    assert report['frozen_inventory_count'] == original['item_count']
    row = report['question_links'][0]
    assert row['question_sha256'] == question
    assert row['reason_bytes_sha256'] == declared['questions'][0]['reason_bytes_sha256']
    assert row['item_id'] == next(item['item_id'] for item in intake['items']
                                  if any(q['question_sha256'] == question for q in item['questions']))
    assert row['source_reference_sha256s'] == report['source_index']['item_memberships'][0]['source_reference_sha256s']
    assert report['drilldown_sha256'] == report['drilldown'][drill.PIN]
    assert report['source_index_sha256'] == report['source_index'][index.PIN]
    assert not report['question_answered']
    assert not row['source_evidence_granted']
    assert not report['access_authorized']
    assert not report['original_declaration_modified']
    assert b'Which original evidence should be inspected?' not in op.canonical(report)
    assert b'Inspect more source evidence.' not in op.canonical(report)


def test_no_automatic_question_selection_or_review_transfer(reviewed):
    snapshots, original, intake, pin, result, blank, declared, reasons = reviewed
    for ids in ([declared['questions'][1]['question_sha256']],
                [declared['questions'][2]['question_sha256']],
                ['0' * 64], [declared['questions'][0]['question_sha256']] * 2):
        with pytest.raises(ValueError):
            spec = op.specification(result[review.PIN], pin, ids, drill.MAX_BYTES)
            op.project(snapshots, original, original[followup.PIN], intake, pin, result, result[review.PIN],
                       spec, op.digest(spec))
    question = declared['questions'][0]['question_sha256']
    bad = deepcopy(result)
    bad['execution_authorized'] = True
    reseal(bad, review.PIN)
    spec = op.specification(bad[review.PIN], pin, [question], drill.MAX_BYTES)
    with pytest.raises(ValueError):
        op.project(snapshots, original, original[followup.PIN], intake, pin, bad, bad[review.PIN],
                   spec, op.digest(spec))


def test_multiple_explicit_questions_deduplicate_original_item_without_dropping_links(reviewed):
    snapshots, original, intake, pin, result, blank, declared, reasons = reviewed
    declared = deepcopy(declared)
    declared['questions'][1].update(state='request_source_evidence', related_question_sha256=None)
    result = review.project(intake, pin, declared, review.digest(declared), reasons)
    ids = [row['question_sha256'] for row in declared['questions'][:2]]
    spec = op.specification(result[review.PIN], pin, ids, drill.MAX_BYTES)
    report = op.project(snapshots, original, original[followup.PIN], intake, pin, result, result[review.PIN],
                        spec, op.digest(spec))
    assert report['selected_question_count'] == 2
    assert report['selected_original_item_count'] == 1
    assert report['question_links'][0]['source_reference_sha256s'] == report['question_links'][1]['source_reference_sha256s']
    assert report['distinct_source_reference_count'] == len(snapshots)
    spec = op.specification(result[review.PIN], pin, list(reversed(ids)), drill.MAX_BYTES)
    with pytest.raises(ValueError):
        op.project(snapshots, original, original[followup.PIN], intake, pin, result, result[review.PIN],
                   spec, op.digest(spec))


def test_local_question_drilldown_reproduces_human_reason_and_original_pilot(review_sources, tmp_path):
    intake_args, intake_pin = review_sources
    value = reviewop._context(intake_args, intake_pin)
    template = review.template(value, intake_pin, 'source-review', 'local-human', '2026-01-08')
    reason = tmp_path / 'source-request-reason.txt'
    reason.write_bytes(b'Inspect retained original declarations.')
    reason.chmod(0o600)
    reason_pin = sha256(reason.read_bytes()).hexdigest()
    changes = [change(template['questions'][0], 'request_source_evidence', reason_pin)]
    declared = review.apply_decisions(value, intake_pin, template, review.digest(template), changes)
    declaration_path, declaration_pin = save(tmp_path / 'source-request-declaration.json', declared)
    reason_index = reviewop.reason_index(declared, declaration_pin, [(reason_pin, reason)])
    index_path, index_pin = save(tmp_path / 'source-request-reason-index.json', reason_index)
    args = (intake_args, intake_pin, declaration_path, declaration_pin, index_path, index_pin)
    review_pin = review.project(value, intake_pin, declared, declaration_pin,
                                {reason_pin: reason.read_bytes()})[review.PIN]
    ids = [declared['questions'][0]['question_sha256']]
    spec, receipt = op.spec_preview(args, review_pin, ids, drill.MAX_BYTES, confirmed=True)
    spec_path, spec_pin = save(tmp_path / 'question-source-spec.json', spec)
    assert spec_pin == receipt['specification_bytes_sha256']
    result = op.preview(args, review_pin, spec_path, spec_pin, confirmed=True)
    assert result[op.PIN] == receipt['question_drilldown_sha256']
    target = tmp_path / 'question-source-drilldown.json'
    assert op.retain(args, review_pin, spec_path, spec_pin, target, result[op.PIN], confirmed=True) == result
    assert op.retain(args, review_pin, spec_path, spec_pin, target, result[op.PIN],
                     verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    assert reason.read_bytes() not in target.read_bytes()
    with pytest.raises(ValueError):
        op.retain(args, review_pin, spec_path, spec_pin, reason, result[op.PIN], confirmed=True)
    reason.write_bytes(b'Changed reason.')
    with pytest.raises(ValueError):
        op.preview(args, review_pin, spec_path, spec_pin, confirmed=True)


def test_question_drilldown_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-question-drilldown', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
