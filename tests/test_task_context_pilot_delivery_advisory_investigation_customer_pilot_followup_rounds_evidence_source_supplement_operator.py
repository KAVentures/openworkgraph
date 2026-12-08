"""Explicit incremental supplements never expand original packet scope or disclosure."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator as reviewop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator import planned, retained
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator import (
    proposed, declarations, change, review_sources)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator import reviewed
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def selected(planned, reviewed):
    _, _, _, _, plan, packets = planned
    snapshots, original, intake, pin, result, blank, declared, reasons = reviewed
    question = declared['questions'][0]['question_sha256']
    spec = questionop.specification(result[review.PIN], pin, [question], drill.MAX_BYTES)
    report = questionop.project(snapshots, original, original[followup.PIN], intake, pin,
                                result, result[review.PIN], spec, questionop.digest(spec))
    ident = report['question_links'][0]['item_id']
    entry, packet = next((entry, packet) for entry, packet in zip(plan['packets'], packets)
                         if ident in [row['original_item_id'] for row in entry['mapping']])
    source = report['source_index']
    pairs = [(ident, ref) for ref in sorted(report['question_links'][0]['source_reference_sha256s'])]
    return packet, source, entry['mapping'], pairs, report


def test_category_only_incremental_supplement_retains_original_opaque_ref(selected):
    packet, source, mapping, pairs, report = selected
    pin, index_pin = packet[evidence.PIN], source[index.PIN]
    spec = supplement.specification(packet, pin, source, index_pin, mapping, 'category_only', pairs, 65536)
    result = supplement.project(packet, pin, source, index_pin, mapping, spec, supplement.digest(spec))
    assert supplement.validate_packet(packet, pin, result, result[supplement.PIN]) == result
    assert result['original_packet_item_count'] == packet['selected_item_count']
    assert result['frozen_inventory_count'] == packet['frozen_inventory_count']
    assert result['supplemented_packet_item_count'] == 1
    assert result['supplement_evidence_count'] == len(pairs)
    assert result['original_packet_not_repeated']
    item = next(row for row in mapping if row['original_item_id'] == pairs[0][0])
    assert result['items'][0]['item_ref'] == item['item_ref']
    raw = supplement.canonical(result)
    assert all(obs['exact_source'] is None for obs in result['items'][0]['observations'])
    assert all(ident.encode() not in raw and ref.encode() not in raw for ident, ref in pairs)
    assert all(row['original_item_id'].encode() not in raw for row in mapping)
    assert b'Which original evidence should be inspected?' not in raw
    assert not result['external_distribution_authorized']
    assert not result['source_truth_verified']
    assert not result['access_authorized']
    assert not result['original_gate_resolved']


def test_refuse_scope_expansion_and_noncanonical_selection(selected):
    packet, source, mapping, pairs, _ = selected
    pin, index_pin = packet[evidence.PIN], source[index.PIN]
    other = next(row['original_item_id'] for row in mapping if row['original_item_id'] != pairs[0][0])
    for selection in ([], pairs + pairs, list(reversed(pairs)), [(other, pairs[0][1])],
                      [(pairs[0][0], '0' * 64)]):
        with pytest.raises(ValueError):
            supplement.specification(packet, pin, source, index_pin, mapping, 'category_only', selection, 65536)
    with pytest.raises(ValueError):
        supplement.specification(packet, pin, source, index_pin, mapping, 'exact_source', pairs, 65536)
    changed = deepcopy(mapping)
    changed[0]['original_item_id'] = '0' * 64
    with pytest.raises(ValueError):
        supplement.specification(packet, pin, source, index_pin, changed, 'category_only', pairs, 65536)


def test_resigned_supplement_tampering_refused(selected):
    packet, source, mapping, pairs, _ = selected
    pin, index_pin = packet[evidence.PIN], source[index.PIN]
    spec = supplement.specification(packet, pin, source, index_pin, mapping, 'category_only', pairs, 65536)
    result = supplement.project(packet, pin, source, index_pin, mapping, spec, supplement.digest(spec))
    for mutation in (
        lambda x: x.update(execution_authorized=True),
        lambda x: x.update(original_packet_not_repeated=False),
        lambda x: x.update(original_packet_item_count=999),
        lambda x: x.update(supplement_evidence_count=999),
        lambda x: x['items'][0].update(item_ref='0' * 64),
        lambda x: x['items'][0].update(action_authorized=True),
        lambda x: x['items'][0]['observations'][0].update(exact_source={'secret': 'private'}),
        lambda x: x['items'][0]['observations'][0].update(declared_state='approved'),
        lambda x: x['items'][0]['observations'].append(deepcopy(x['items'][0]['observations'][0])),
    ):
        bad = deepcopy(result)
        mutation(bad)
        reseal(bad, supplement.PIN)
        with pytest.raises(ValueError):
            supplement.validate_packet(packet, pin, bad, bad[supplement.PIN])


def test_local_supplement_only_for_human_requested_original_packet(review_sources, tmp_path):
    intake_args, intake_pin = review_sources
    value = reviewop._context(intake_args, intake_pin)
    template = review.template(value, intake_pin, 'supplement-review', 'local-human', '2026-01-08')
    reason = tmp_path / 'supplement-reason.txt'
    reason.write_bytes(b'Inspect retained original declarations.')
    reason.chmod(0o600)
    reason_pin = sha256(reason.read_bytes()).hexdigest()
    changes = [change(template['questions'][0], 'request_source_evidence', reason_pin)]
    declared = review.apply_decisions(value, intake_pin, template, review.digest(template), changes)
    declaration_path, declaration_pin = save(tmp_path / 'supplement-human-declaration.json', declared)
    reason_index = reviewop.reason_index(declared, declaration_pin, [(reason_pin, reason)])
    reason_path, reason_index_pin = save(tmp_path / 'supplement-reason-index.json', reason_index)
    review_args = (intake_args, intake_pin, declaration_path, declaration_pin, reason_path, reason_index_pin)
    review_pin = review.project(value, intake_pin, declared, declaration_pin, {reason_pin: reason.read_bytes()})[review.PIN]
    ids = [declared['questions'][0]['question_sha256']]
    spec, receipt = questionop.spec_preview(review_args, review_pin, ids, drill.MAX_BYTES, confirmed=True)
    question_path, question_pin = save(tmp_path / 'supplement-question-spec.json', spec)
    args = (review_args, review_pin, question_path, question_pin)
    drilldown_pin = receipt['question_drilldown_sha256']
    report = questionop.preview(*args, confirmed=True)
    link = report['question_links'][0]
    packet_pin = next(row['packet_sha256'] for row in value['items'] if row['item_id'] == link['item_id'])
    pairs = [(link['item_id'], pin) for pin in sorted(link['source_reference_sha256s'])]
    spec, preview = op.spec_preview(args, drilldown_pin, packet_pin, 'category_only', pairs, 65536, confirmed=True)
    path, pin = save(tmp_path / 'incremental-supplement-spec.json', spec)
    result = op.preview(args, drilldown_pin, packet_pin, path, pin, confirmed=True)
    assert result[supplement.PIN] == preview['supplement_sha256']
    target = tmp_path / 'incremental-supplement.json'
    assert op.retain(args, drilldown_pin, packet_pin, path, pin, target,
                     result[supplement.PIN], confirmed=True) == result
    assert op.retain(args, drilldown_pin, packet_pin, path, pin, target,
                     result[supplement.PIN], verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    assert reason.read_bytes() not in target.read_bytes()
    # Continue the same source-bound journey with a real retained response
    # rather than duplicating every costly source fixture in a new test.
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as clarification
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake_model
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_intake_operator as intakeop
    packet, _, _, _ = op._context(args, drilldown_pin, packet_pin)
    returned = clarification.template(packet, packet_pin, result, result[supplement.PIN])
    returned['items'][0].update(state='clarification_proposed', claims=[{
        'kind': 'identify_missing_evidence', 'text': 'Inspect the retained declaration and original source separately.',
        'evidence_refs': [{'kind': 'incremental_supplement',
                           'evidence_ref': result['items'][0]['observations'][0]['supplement_evidence_ref']}]}])
    report = clarification.project(packet, packet_pin, result, result[supplement.PIN],
                                    returned, clarification.digest(returned))
    report_path, _ = save(tmp_path / 'incremental-clarification-report.json', report)
    intake_args = (args, drilldown_pin, packet_pin, path, pin, target, result[supplement.PIN],
                   report_path, report[clarification.PIN])
    reconciled = intakeop.preview(*intake_args, confirmed=True)
    assert reconciled['claim_count'] == 1
    assert reconciled['citation_count'] == 1
    assert not reconciled['question_answered']
    output = tmp_path / 'incremental-clarification-intake.json'
    assert intakeop.retain(*intake_args, target=output, expected=reconciled[intake_model.PIN],
                           confirmed=True) == reconciled
    assert intakeop.retain(*intake_args, target=output, expected=reconciled[intake_model.PIN],
                           verify=True, confirmed=True) == reconciled
    assert str(tmp_path).encode() not in output.read_bytes()
    # Continue with exact human claim and citation disposition against the
    # actual source-reproduced intake, not a mocked source context.
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as human
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_comparison as compare
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as humanop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_comparison_operator as compareop
    human_pin = reconciled[intake_model.PIN]
    reason_file = tmp_path / 'human-clarification-reason.txt'
    reason_file.write_bytes(b'Human requests additional original source evidence.')
    reason_file.chmod(0o600)
    reason_digest = sha256(reason_file.read_bytes()).hexdigest()
    human_bindings = []
    for ordinal, state, citation_state in (
            (1, 'request_additional_evidence', 'declared_insufficient'),
            (2, 'retain_for_human_inspection', 'declared_relevant')):
        blank = human.template(reconciled, human_pin, 'human-review-' + str(ordinal),
                               'reviewer-' + str(ordinal), '2026-01-09')
        row = blank['claims'][0]
        changes = [{'claim_sha256': row['claim_sha256'],
                    'previous_declaration_row_sha256': human.digest(row), 'state': state,
                    'reason_bytes_sha256': reason_digest, 'citations': [
                        {'citation_row_sha256': citation['citation_row_sha256'], 'state': citation_state}
                        for citation in row['citations']]}]
        declaration = human.apply_decisions(reconciled, human_pin, blank, human.digest(blank), changes)
        declaration_file, declaration_digest = save(tmp_path / ('human-review-' + str(ordinal) + '.json'), declaration)
        bindings = [(reason_digest, reason_file)]
        reason_index = humanop.reason_index(declaration, declaration_digest, bindings)
        index_file, index_digest = save(tmp_path / ('human-reasons-' + str(ordinal) + '.json'), reason_index)
        expected = human.project(reconciled, human_pin, declaration, declaration_digest,
                                 {reason_digest: reason_file.read_bytes()})
        verified = humanop.preview(intake_args, human_pin, declaration_file, declaration_digest,
                                   index_file, index_digest, confirmed=True)
        assert verified == expected
        assert verified['claims_with_dispositions_count'] == 1
        assert not verified['question_answered']
        human_bindings.append((declaration_file, declaration_digest, index_file, index_digest,
                               verified[human.PIN]))
    comparison_index = compareop.specification(human_pin, human_bindings)
    comparison_path, comparison_pin = save(tmp_path / 'clarification-comparison-index.json', comparison_index)
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
    session_spec = session.specification(intake_args, human_pin)
    session_path, session_pin = save(tmp_path / 'clarification-session.json', session_spec)
    assert session.arguments(session_spec, session_pin) == (intake_args, human_pin)
    compared = session.execute(session_path, session_pin, 'comparison',
                               (comparison_path, comparison_pin), confirmed=True)
    assert compared == compareop.preview(intake_args, human_pin, comparison_path, comparison_pin, confirmed=True)
    comparison_output = tmp_path / 'human-clarification-comparison.json'
    assert session.execute(session_path, session_pin, 'comparison', (comparison_path, comparison_pin),
                           target=comparison_output, output_pin=compared[compare.PIN], confirmed=True) == compared
    assert compared['claims_with_different_declared_states_count'] == 1
    assert compared['citations_with_different_declared_states_count'] == 1
    assert compared['shared_reason_digest_count'] == 1
    assert not compared['consensus_selected']
    assert not compared['reviewer_independence_verified']
    assert not compared['question_answered']
    assert str(tmp_path).encode() not in compare.canonical(compared)
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_trace_operator as traceop
    trace_args = (session_path, session_pin, *human_bindings[0])
    choices = traceop.candidates(*trace_args, confirmed=True)
    question = choices['questions'][0]
    claim = question['possible_exact_same_item_reviewed_claims'][0]
    association = {'question_sha256': question['question_sha256'],
                   'question_link_row_sha256': question['question_link_row_sha256'],
                   'claim_sha256': claim['claim_sha256'],
                   'reviewed_claim_row_sha256': claim['reviewed_claim_row_sha256'],
                   'declared_association_state': 'inspect_together'}
    trace_spec, trace_receipt = traceop.spec_preview(trace_args, [association], confirmed=True)
    trace_path, trace_pin = save(tmp_path / 'human-clarification-trace-spec.json', trace_spec)
    trace_report = traceop.preview(trace_args, trace_path, trace_pin, confirmed=True)
    assert trace_report[trace.PIN] == trace_receipt['trace_sha256']
    assert trace_report['explicit_association_count'] == 1
    assert not trace_report['question_answered']
    assert trace_report['questions'][0]['explicitly_associated_cited_source_reference_sha256s']
    trace_target = tmp_path / 'human-clarification-trace.json'
    assert traceop.retain(trace_args, trace_path, trace_pin, trace_target,
                          trace_report[trace.PIN], confirmed=True) == trace_report
    assert str(tmp_path).encode() not in trace_target.read_bytes()
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_inspection as inspection
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_dossier_operator as dossierop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_inspection_operator as inspectionop
    dossier_args = (trace_args, trace_path, trace_pin, trace_report[trace.PIN])
    selected = [trace_report['questions'][0]['item_id']]
    policy, dossier_receipt = dossierop.spec_preview(*dossier_args, selected, 'exact_retained_source',
                                                     'include_untrusted_proposal_text', dossier.MAX_BYTES,
                                                     confirmed=True)
    policy_path, policy_pin = save(tmp_path / 'source-dossier-policy.json', policy)
    package_args = (*dossier_args, policy_path, policy_pin)
    receipt = inspectionop.preview(*package_args, maximum=inspection.MAX_PACKAGE_BYTES, confirmed=True)
    assert receipt['dossier_sha256'] == dossier_receipt['dossier_sha256']
    assert receipt['clarification_review_sha256'] == human_bindings[0][-1]
    assert receipt['trace_sha256'] == trace_report[trace.PIN]
    assert receipt['included_claim_count'] == 1
    assert receipt['included_question_count'] == 1
    assert not receipt['question_answered']
    package_root = tmp_path / 'source-clarification-inspection'
    assert inspectionop.retain(*package_args, maximum=inspection.MAX_PACKAGE_BYTES, target=package_root,
                               expected=receipt[inspection.PIN], confirmed=True) == receipt
    assert set(path.name for path in package_root.iterdir()) == set(inspection.LIMITS)
    assert str(tmp_path).encode() not in (package_root / inspection.HTML).read_bytes()
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_question_context as question_context
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_question_context_operator as question_contextop
    question_policy, question_receipt = question_contextop.spec_preview(
        session_path, session_pin, [question['question_sha256']], question_context.QUESTION_MODES[1],
        question_context.REASON_MODES[1], question_context.MAX_BYTES, confirmed=True)
    question_policy_path, question_policy_pin = save(tmp_path / 'original-question-context-policy.json', question_policy)
    question_value = question_contextop.preview(session_path, session_pin, question_policy_path,
                                                question_policy_pin, confirmed=True)
    assert question_value[question_context.PIN] == question_receipt['question_context_sha256']
    assert question_value['questions'][0]['question_text']
    assert question_value['reasons'][0]['declared_reason_text'] == reason.read_text()
    assert not question_value['question_answered']
    reason_file.write_bytes(b'Changed human reason')
    with pytest.raises(ValueError):
        compareop.preview(intake_args, human_pin, comparison_path, comparison_pin, confirmed=True)
    report_path.write_bytes(report_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        intakeop.preview(*intake_args, confirmed=True)
    with pytest.raises(ValueError):
        op.retain(args, drilldown_pin, packet_pin, path, pin, reason, result[supplement.PIN], confirmed=True)


def test_supplement_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-source-supplement', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
