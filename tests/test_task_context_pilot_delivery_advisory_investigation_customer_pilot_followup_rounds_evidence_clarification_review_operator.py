"""Human clarification review retains exact claims, citations and reason custody."""
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_comparison as compare
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_worksheet as worksheet
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_comparison_operator as comparisonop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_worksheet_operator as worksheetop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_intake_operator as intakeop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator import planned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator import proposed
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator import reviewed
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator import selected
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_response_operator import (
    incremental, declarations)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def reconciled(incremental):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    _, declared = declarations(packet, extra)
    returned = response.project(packet, pin, extra, extra_pin, declared, response.digest(declared))
    return intake.project(packet, pin, source, source[index.PIN], mapping, spec, supplement.digest(spec),
                          extra, extra_pin, returned, returned[response.PIN])


def change(row, state, reason, citation_states):
    return {'claim_sha256': row['claim_sha256'], 'previous_declaration_row_sha256': review.digest(row),
            'state': state, 'reason_bytes_sha256': reason,
            'citations': [{'citation_row_sha256': original['citation_row_sha256'], 'state': value}
                          for original, value in zip(row['citations'], citation_states)]}


def human(value, review_id='review-a', label='reviewer-a', state='request_additional_evidence',
          citations=('declared_relevant', 'declared_insufficient')):
    pin = value[intake.PIN]
    blank = review.template(value, pin, review_id, label, '2026-01-08')
    raw = b'Human reason: inspect exact retained source separately.'
    reason = sha256(raw).hexdigest()
    changes = [change(blank['claims'][0], state, reason, citations)]
    declared = review.apply_decisions(value, pin, blank, review.digest(blank), changes)
    reasons = {reason: raw}
    return blank, declared, reasons, changes


def test_claim_and_citation_population_exactly_retained(reconciled):
    value = reconciled
    pin = value[intake.PIN]
    blank, declared, reasons, changes = human(value)
    result = review.project(value, pin, declared, review.digest(declared), reasons)
    assert review.validate_report(value, pin, declared, review.digest(declared), reasons,
                                  result, result[review.PIN]) == result
    assert result['claim_count'] == 2
    assert result['citation_count'] == 3
    assert result['claims_with_dispositions_count'] == 1
    assert result['citations_with_dispositions_count'] == 2
    assert result['citation_state_counts']['declared_relevant'] == 1
    assert result['citation_state_counts']['declared_insufficient'] == 1
    assert result['citation_state_counts']['unreviewed'] == 1
    assert result['claim_state_counts']['request_additional_evidence'] == 1
    assert result['claim_state_counts']['unreviewed'] == 1
    assert result['response_state_counts'] == value['state_counts']
    assert result['frozen_inventory_count'] == value['frozen_inventory_count']
    assert not result['all_proposed_claims_have_dispositions']
    assert not result['question_answered']
    assert not result['citation_relevance_independently_verified']
    assert not result['original_gate_resolved']
    assert b'Human reason:' not in review.canonical(result)
    assert b'A retained declaration requires human inspection.' not in review.canonical(result)
    assert b'reviewer-a' not in review.canonical(result)
    row = next(item for item in result['items'] if item['claims'])
    assert row['claims'][0]['original_claim_row_sha256'] == blank['claims'][0]['original_claim_row_sha256']
    assert row['claims'][0]['citations'][1]['private_source_reference_sha256']
    assert row['claims'][1]['reason_bytes_sha256'] is None
    assert blank['claims'][0]['state'] == 'unreviewed'


def test_guarded_amendment_refuses_stale_foreign_or_incomplete_citations(reconciled):
    value = reconciled
    pin = value[intake.PIN]
    blank, declared, reasons, changes = human(value)
    for mutation in (
        lambda x: x[0].update(previous_declaration_row_sha256='0' * 64),
        lambda x: x[0].update(claim_sha256='0' * 64),
        lambda x: x[0].update(state='approved'),
        lambda x: x[0].update(reason_bytes_sha256=None),
        lambda x: x[0]['citations'].reverse(),
        lambda x: x[0]['citations'].pop(),
        lambda x: x[0]['citations'][0].update(state='unreviewed'),
        lambda x: x[0]['citations'][0].update(citation_row_sha256='0' * 64),
        lambda x: x[0]['citations'][0].update(state='verified_truth'),
        lambda x: x.append(deepcopy(x[0])),
    ):
        bad = deepcopy(changes)
        mutation(bad)
        with pytest.raises(ValueError):
            review.apply_decisions(value, pin, blank, review.digest(blank), bad)
    with pytest.raises(ValueError):
        review.apply_decisions(value, pin, declared, review.digest(declared), changes)
    with pytest.raises(ValueError):
        review.project(value, pin, declared, review.digest(declared), {})
    with pytest.raises(ValueError):
        review.project(value, pin, declared, review.digest(declared), {next(iter(reasons)): b'Changed'})
    bad = deepcopy(declared)
    bad['claims'][1]['reason_bytes_sha256'] = next(iter(reasons))
    with pytest.raises(ValueError):
        review.project(value, pin, bad, review.digest(bad), reasons)


def test_resigned_original_intake_cannot_change_arithmetic_or_authority(reconciled):
    value = reconciled
    for mutation in (
        lambda x: x.update(question_answered=True),
        lambda x: x.update(claim_count=999),
        lambda x: x.update(citation_count=999),
        lambda x: x.update(original_packet_unselected_inventory_count=999),
        lambda x: x['state_counts'].update(not_supplemented=999),
        lambda x: x['items'].append(deepcopy(x['items'][0])),
        lambda x: next(item for item in x['items'] if item['claims'])['claims'][0].update(action_authorized=True),
        lambda x: next(item for item in x['items'] if item['claims'])['claims'][0]['source_citations'].reverse(),
    ):
        bad = deepcopy(value)
        mutation(bad)
        reseal(bad, intake.PIN)
        with pytest.raises(ValueError):
            review.template(bad, bad[intake.PIN], 'review-a', 'reviewer-a', '2026-01-08')


def test_empty_claim_population_does_not_establish_completed_review(incremental):
    packet, source, mapping, spec, extra = incremental
    pin, extra_pin = packet[evidence.PIN], extra[supplement.PIN]
    declared = response.template(packet, pin, extra, extra_pin)
    returned = response.project(packet, pin, extra, extra_pin, declared, response.digest(declared))
    value = intake.project(packet, pin, source, source[index.PIN], mapping, spec, supplement.digest(spec),
                           extra, extra_pin, returned, returned[response.PIN])
    template = review.template(value, value[intake.PIN], 'zero-claims', 'reviewer-a', '2026-01-08')
    result = review.project(value, value[intake.PIN], template, review.digest(template), {})
    assert result['claim_count'] == result['citation_count'] == 0
    assert not result['all_proposed_claims_have_dispositions']
    assert not result['question_answered']


def source_review(value, declared, reasons):
    pin = review.digest(declared)
    report = review.project(value, value[intake.PIN], declared, pin, reasons)
    return {'declaration': declared, 'declaration_sha256': pin, 'reasons': reasons,
            'review_sha256': report[review.PIN]}


def test_comparison_retains_explicit_disagreements_and_missingness(reconciled):
    value = reconciled
    _, a, reasons, _ = human(value)
    _, b, second_reasons, _ = human(value, 'review-b', 'reviewer-b', 'dismiss_as_not_useful',
                                    ('declared_unrelated', 'declared_insufficient'))
    blank = review.template(value, value[intake.PIN], 'review-c', 'reviewer-c', '2026-01-09')
    sources = [source_review(value, a, reasons), source_review(value, b, second_reasons),
               source_review(value, blank, {})]
    result = compare.project(value, value[intake.PIN], sources)
    assert compare.validate_report(value, value[intake.PIN], sources, result, result[compare.PIN]) == result
    assert result['review_count'] == 3
    assert len(result['pairs']) == 3
    assert result['claims_with_different_declared_states_count'] == 1
    assert result['citations_with_different_declared_states_count'] == 1
    assert result['shared_reason_digest_count'] == 1
    assert result['pairs'][0]['claim_pair_state_counts']['different_declared_state'] == 1
    assert result['pairs'][0]['citation_pair_state_counts']['same_declared_state'] == 1
    assert result['pairs'][0]['citation_pair_state_counts']['different_declared_state'] == 1
    assert result['pairs'][1]['claim_pair_state_counts']['only_first_reviewed'] == 1
    assert result['claim_review_coverage_counts'] == [
        {'declared_review_count': 0, 'claim_count': 1},
        {'declared_review_count': 1, 'claim_count': 0},
        {'declared_review_count': 2, 'claim_count': 1},
        {'declared_review_count': 3, 'claim_count': 0}]
    assert not result['reviewer_independence_verified']
    assert not result['consensus_selected']
    assert not result['agreement_establishes_truth']
    assert b'reviewer-a' not in compare.canonical(result)
    assert b'Human reason:' not in compare.canonical(result)
    bad = deepcopy(sources[1])
    bad['declaration']['reviewer_label'] = 'REVIEWER-A'
    bad = source_review(value, bad['declaration'], bad['reasons'])
    with pytest.raises(ValueError):
        compare.project(value, value[intake.PIN], [sources[0], bad])
    with pytest.raises(ValueError):
        compare.project(value, value[intake.PIN], [sources[0], sources[0]])


class ScriptInspector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.tags = []
        self.current = None
        self.policy = None

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == 'script':
            self.current = ''
        if tag == 'meta' and dict(attrs).get('http-equiv') == 'Content-Security-Policy':
            self.policy = dict(attrs)['content']

    def handle_data(self, data):
        if self.current is not None:
            self.current += data

    def handle_endtag(self, tag):
        if tag == 'script':
            self.scripts.append(self.current)
            self.current = None


def test_worksheet_embeds_untrusted_text_without_markup_or_reason_bytes(reconciled):
    value = deepcopy(reconciled)
    original = next(row for row in value['items'] if row['claims'])['claims'][0]
    original['text'] = '</script><img src=x onerror=alert(1)>'
    reseal(value, intake.PIN)
    pin = value[intake.PIN]
    blank, declared, reasons, _ = human(value)
    files, receipt = worksheet.project(value, pin, declared, review.digest(declared))
    raw = files[worksheet.HTML]
    parser = ScriptInspector()
    parser.feed(raw.decode('utf-8'))
    assert len(parser.scripts) == 2
    data = json.loads(parser.scripts[0])
    assert data['worklist']['rows'][0]['text'] == original['text']
    assert not any(tag == 'img' for tag, _ in parser.tags)
    assert "connect-src 'none'" in parser.policy
    assert "script-src 'sha256-" in parser.policy
    assert not any('src' in attrs or 'href' in attrs for _, attrs in parser.tags)
    assert receipt['html_bytes_sha256'] == sha256(raw).hexdigest()
    assert receipt['previous_reason_count'] == 1
    assert receipt['unreviewed_claim_count'] == 1
    assert b'Human reason:' not in raw
    assert not receipt['browser_authoritative']
    assert not receipt['original_declaration_modified']


def test_local_operator_artifacts_and_reason_custody(reconciled, tmp_path, monkeypatch):
    value = reconciled
    pin = value[intake.PIN]
    # The source-reproduction operator is covered separately in the parent
    # supplement integration journey. Here isolate local artifact custody.
    guarded = []
    def context(*args, extras=()):
        guarded.extend(extras)
        from evals import task_context_pilot_delivery_advisory_investigation_operator as operator
        operator._separate(list(map(type(tmp_path), extras)))
        return value
    monkeypatch.setattr(intakeop, '_material', context)
    args = ()
    blank, declared, reasons, changes = human(value)
    base_path, base_pin = save(tmp_path / 'human-blank.json', blank)
    change_path, change_pin = save(tmp_path / 'human-amendment.json', op.change_specification(base_pin, changes))
    reason_pin, raw = next(iter(reasons.items()))
    reason = tmp_path / 'human-reason.txt'
    reason.write_bytes(raw)
    reason.chmod(0o600)
    bindings = [(reason_pin, reason)]
    changed, receipt = op.amendment_preview(args, pin, base_path, base_pin, change_path, change_pin,
                                           bindings, confirmed=True)
    assert changed == declared
    declaration = tmp_path / 'human-amended.json'
    assert op.amendment_retain(args, pin, base_path, base_pin, change_path, change_pin, bindings,
                              target=declaration, expected=receipt['declaration_bytes_sha256'],
                              confirmed=True) == receipt
    declaration_pin = receipt['declaration_bytes_sha256']
    reason_index, reason_receipt = op.reason_index_preview(args, pin, declaration, declaration_pin,
                                                           bindings, confirmed=True)
    index_path, index_pin = save(tmp_path / 'human-reason-index.json', reason_index)
    result = op.preview(args, pin, declaration, declaration_pin, index_path, index_pin, confirmed=True)
    assert result[review.PIN] == reason_receipt['clarification_review_sha256']
    output = tmp_path / 'human-review.json'
    assert op.retain(args, pin, declaration, declaration_pin, index_path, index_pin, target=output,
                     expected=result[review.PIN], confirmed=True) == result
    assert op.retain(args, pin, declaration, declaration_pin, index_path, index_pin, target=output,
                     expected=result[review.PIN], verify=True, confirmed=True) == result
    worksheet_root = tmp_path / 'worksheet'
    page = worksheetop.preview(args, pin, declaration, declaration_pin, confirmed=True)
    assert worksheetop.retain(args, pin, declaration, declaration_pin, target=worksheet_root,
                              expected=page[worksheet.PIN], confirmed=True) == page
    assert worksheetop.retain(args, pin, declaration, declaration_pin, target=worksheet_root,
                              expected=page[worksheet.PIN], verify=True, confirmed=True) == page
    assert reason in guarded and base_path in guarded and change_path in guarded
    assert str(tmp_path).encode() not in output.read_bytes()
    with pytest.raises(ValueError):
        op.retain(args, pin, declaration, declaration_pin, index_path, index_pin, target=reason,
                  expected=result[review.PIN], confirmed=True)
    reason.write_bytes(b'changed')
    with pytest.raises(ValueError):
        op.preview(args, pin, declaration, declaration_pin, index_path, index_pin, confirmed=True)


@pytest.mark.parametrize('route', ['customer-pilot-followup-rounds-evidence-clarification-review',
                                   'customer-pilot-followup-rounds-evidence-clarification-comparison',
                                   'customer-pilot-followup-rounds-evidence-clarification-worksheet'])
def test_dispatcher_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_local_session_typed_binding_and_fixed_operations(reconciled, tmp_path, monkeypatch, capsys):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    # Distinct fixed top-level source roles. Real nested source custody is
    # tested by the actual supplement-to-human-review integration journey.
    paths = {name: str(tmp_path / ('source-' + name)) for name in session.PATHS}
    pins = {name: sha256(name.encode()).hexdigest() for name in session.PINS}
    pins['clarification_intake_sha256'] = reconciled[intake.PIN]
    descriptor = {'format': session.SPEC, 'paths': paths, 'pins': pins}
    session_pin = session.digest(descriptor)
    args, pin = session.arguments(descriptor, session_pin)
    assert session.specification(args, pin) == descriptor
    guarded = []

    def context(*source_args, extras=()):
        guarded.extend(extras)
        operator._separate([*map(type(tmp_path), paths.values()), *map(type(tmp_path), extras)])
        assert source_args == args
        return reconciled

    monkeypatch.setattr(intakeop, '_material', context)
    value, receipt = session.init_preview(args, pin, confirmed=True)
    assert value == descriptor
    assert receipt['session_bytes_sha256'] == session_pin
    session_path = tmp_path / 'private-session.json'
    assert session.init_retain(args, pin, session_path, session_pin, confirmed=True) == receipt
    assert session.init_retain(args, pin, session_path, session_pin, verify=True, confirmed=True) == receipt
    assert session.inspect(session_path, session_pin, confirmed=True) == receipt
    assert str(tmp_path).encode() not in session.canonical(receipt)
    params = ('review-session-a', 'reviewer-session-a', '2026-01-09')
    blank = session.execute(session_path, session_pin, 'template', params, confirmed=True)
    declaration = tmp_path / 'session-human-review.json'
    declaration_pin = blank['declaration_bytes_sha256']
    assert session.execute(session_path, session_pin, 'template', params, target=declaration,
                           output_pin=declaration_pin, confirmed=True) == blank
    worklist = session.execute(session_path, session_pin, 'worklist',
                               (declaration, declaration_pin), confirmed=True)
    assert worklist['claim_count'] == reconciled['claim_count']
    assert session_path in guarded
    worksheet_root = tmp_path / 'session-worksheet'
    page_params = (declaration, declaration_pin)
    page = session.execute(session_path, session_pin, 'worksheet', page_params, confirmed=True)
    assert session.execute(session_path, session_pin, 'worksheet', page_params, target=worksheet_root,
                           output_pin=page[worksheet.PIN], confirmed=True) == page
    assert session.execute(session_path, session_pin, 'worksheet', page_params, target=worksheet_root,
                           output_pin=page[worksheet.PIN], verify=True, confirmed=True) == page
    # The descriptor itself participates in every operation guard.
    with pytest.raises(ValueError):
        session.execute(session_path, session_pin, 'template', params, target=session_path,
                        output_pin=declaration_pin, confirmed=True)
    with pytest.raises(ValueError):
        session.execute(session_path, session_pin, 'run-shell', (), confirmed=True)
    with pytest.raises(ValueError):
        session.execute(session_path, session_pin, 'worklist', (declaration, declaration_pin),
                        target=tmp_path / 'invalid-output', output_pin=declaration_pin, confirmed=True)
    assert cli.main(['customer-pilot-followup-rounds-evidence-clarification-session', 'inspect',
                     '--session', str(session_path), '--session-sha256', session_pin, '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == session_pin
    session_path.write_bytes(session_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        session.inspect(session_path, session_pin, confirmed=True)


def test_session_refuses_unknown_roles_relative_paths_and_conflicting_bindings(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session

    value = {'format': session.SPEC,
             'paths': {key: str(tmp_path / key) for key in session.PATHS},
             'pins': {key: 'a' * 64 for key in session.PINS}}
    assert session.specification(*session.arguments(value, session.digest(value))) == value
    for mutation in (
        lambda x: x.update(command='anything'),
        lambda x: x['paths'].update(extra_path=str(tmp_path / 'extra')),
        lambda x: x['paths'].update(pilot_history_index='relative.json'),
        lambda x: x['paths'].update(round_index=x['paths']['pilot_history_index']),
        lambda x: x['paths'].update(round_index=x['paths']['batch_root'] + '/nested.json'),
        lambda x: x['pins'].update(followup_sha256='wrong'),
        lambda x: x['pins'].pop('queue_sha256'),
    ):
        bad = deepcopy(value)
        mutation(bad)
        with pytest.raises(ValueError):
            session.arguments(bad, session.digest(bad))
    with pytest.raises(ValueError):
        session.arguments(value, '0' * 64)


@pytest.fixture
def trace_inputs(selected, incremental, reconciled):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
    _, _, _, _, requested = selected
    _, _, _, selection, _ = incremental
    _, declared, reasons, _ = human(reconciled)
    return (reconciled, reconciled[intake.PIN], requested, requested[questionop.PIN],
            selection, supplement.digest(selection), declared, review.digest(declared), reasons)


def test_trace_never_infers_question_association_from_shared_sources(trace_inputs):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    args = list(trace_inputs)
    # Exercise multiple selected questions for one exact source population.
    # This synthetic projection test is not a source reproduction claim.
    requested = deepcopy(args[2])
    second = deepcopy(requested['question_links'][0])
    second['question_sha256'] = sha256(b'second exact human question').hexdigest()
    requested['question_links'].append(second)
    requested['selected_question_count'] += 1
    reseal(requested, questionop.PIN)
    args[2], args[3] = requested, requested[questionop.PIN]
    choices = trace.candidates(*args)
    assert len(choices['questions']) == 2
    assert all(len(row['possible_exact_same_item_reviewed_claims']) == 1 for row in choices['questions'])
    assert not choices['semantic_relevance_inferred']
    spec = trace.specification(*args, [])
    result = trace.project(*args, spec, trace.digest(spec))
    assert result['selected_question_count'] == 2
    assert result['questions_without_explicit_association_count'] == 2
    assert result['explicit_association_count'] == 0
    assert all(row['same_item_cited_source_reference_sha256s'] for row in result['questions'])
    assert all(not row['explicitly_associated_cited_source_reference_sha256s'] for row in result['questions'])
    first = choices['questions'][0]
    claim = first['possible_exact_same_item_reviewed_claims'][0]
    link = {'question_sha256': first['question_sha256'],
            'question_link_row_sha256': first['question_link_row_sha256'],
            'claim_sha256': claim['claim_sha256'],
            'reviewed_claim_row_sha256': claim['reviewed_claim_row_sha256'],
            'declared_association_state': 'inspect_together'}
    spec = trace.specification(*args, [link])
    result = trace.project(*args, spec, trace.digest(spec))
    assert trace.validate_report(*args, spec, trace.digest(spec), result, result[trace.PIN]) == result
    assert result['explicit_association_count'] == 1
    assert result['questions_without_explicit_association_count'] == 1
    assert result['claims_without_explicit_association_count'] == 1
    assert result['questions'][0]['explicitly_associated_cited_source_reference_sha256s']
    assert not result['questions'][1]['explicitly_associated_cited_source_reference_sha256s']
    assert result['questions'][1]['same_item_cited_source_reference_sha256s']
    assert not result['question_answered']
    assert not result['association_relevance_verified']
    assert not result['automatic_association_performed']
    assert b'Human reason:' not in trace.canonical(result)
    assert b'A retained declaration requires human inspection.' not in trace.canonical(result)


def test_trace_refuses_stale_unknown_or_unreviewed_claim_associations(trace_inputs):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    args = trace_inputs
    choices = trace.candidates(*args)
    question = choices['questions'][0]
    claim = question['possible_exact_same_item_reviewed_claims'][0]
    link = {'question_sha256': question['question_sha256'],
            'question_link_row_sha256': question['question_link_row_sha256'],
            'claim_sha256': claim['claim_sha256'], 'reviewed_claim_row_sha256': claim['reviewed_claim_row_sha256'],
            'declared_association_state': 'inspect_together'}
    for mutation in (
        lambda x: x.update(question_sha256='0' * 64),
        lambda x: x.update(question_link_row_sha256='0' * 64),
        lambda x: x.update(claim_sha256='0' * 64),
        lambda x: x.update(reviewed_claim_row_sha256='0' * 64),
        lambda x: x.update(declared_association_state='question_answered'),
    ):
        bad = deepcopy(link)
        mutation(bad)
        with pytest.raises(ValueError):
            trace.specification(*args, [bad])
    with pytest.raises(ValueError):
        trace.specification(*args, [link, link])
    reviewed = review.project(args[0], args[1], args[6], args[7], args[8])
    unreviewed = next(claim for row in reviewed['items'] for claim in row['claims']
                      if claim['declared_state'] == 'unreviewed')
    bad = {**link, 'claim_sha256': unreviewed['claim_sha256'],
           'reviewed_claim_row_sha256': trace.digest(unreviewed)}
    with pytest.raises(ValueError):
        trace.specification(*args, [bad])
    spec = trace.specification(*args, [link])
    result = trace.project(*args, spec, trace.digest(spec))
    bad = deepcopy(result)
    bad['question_answered'] = True
    reseal(bad, trace.PIN)
    with pytest.raises(ValueError):
        trace.validate_report(*args, spec, trace.digest(spec), bad, bad[trace.PIN])


def test_trace_partial_selection_retains_unselected_reference(selected):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    packet, source, mapping, pairs, requested = selected
    pin, index_pin = packet[evidence.PIN], source[index.PIN]
    spec = supplement.specification(packet, pin, source, index_pin, mapping, 'category_only', pairs[:1], 65536)
    extra = supplement.project(packet, pin, source, index_pin, mapping, spec, supplement.digest(spec))
    blank, declared = declarations(packet, extra)
    returned = response.project(packet, pin, extra, extra[supplement.PIN], declared, response.digest(declared))
    value = intake.project(packet, pin, source, index_pin, mapping, spec, supplement.digest(spec),
                           extra, extra[supplement.PIN], returned, returned[response.PIN])
    _, human_declared, reasons, _ = human(value)
    args = (value, value[intake.PIN], requested, requested[questionop.PIN], spec, supplement.digest(spec),
            human_declared, review.digest(human_declared), reasons)
    selection = trace.specification(*args, [])
    report = trace.project(*args, selection, trace.digest(selection))
    assert report['question_coverage_state_counts']['partial_source_selection'] == 1
    row = report['questions'][0]
    assert row['selected_source_reference_count'] == 1
    assert len(row['unselected_source_reference_sha256s']) == len(pairs) - 1
    assert not report['source_selection_establishes_complete_evidence']
    assert not report['question_answered']


def test_trace_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-trace', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def dossier_context(trace_inputs):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    args = trace_inputs
    choices = trace.candidates(*args)
    question = choices['questions'][0]
    claim = question['possible_exact_same_item_reviewed_claims'][0]
    link = {'question_sha256': question['question_sha256'],
            'question_link_row_sha256': question['question_link_row_sha256'],
            'claim_sha256': claim['claim_sha256'],
            'reviewed_claim_row_sha256': claim['reviewed_claim_row_sha256'],
            'declared_association_state': 'inspect_together'}
    spec = trace.specification(*args, [link])
    return args, spec, trace.digest(spec)


def test_dossier_exact_source_navigation_and_explicit_private_modes(dossier_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    args, spec, pin = dossier_context
    inventory = dossier.inventory(args, spec, pin)
    selected = [row['item_id'] for row in inventory['items']]
    policy = dossier.specification(args, spec, pin, selected, 'exact_retained_source',
                                  'include_untrusted_proposal_text', dossier.MAX_BYTES)
    expected = dossier.digest(policy)
    report = dossier.project(args, spec, pin, policy, expected)
    assert dossier.validate_report(args, spec, pin, policy, expected, report, report[dossier.PIN]) == report
    assert report['selected_dossier_item_count'] == len(selected)
    assert report['excluded_eligible_item_count'] == 0
    assert report['included_question_count'] == report['original_selected_question_count']
    assert report['included_claim_count'] == report['original_claim_count']
    assert report['included_citation_count'] == report['original_citation_count']
    assert report['included_distinct_source_reference_count'] == report['original_distinct_source_reference_count']
    assert report['included_source_membership_count'] == report['original_source_membership_count']
    assert report['frozen_inventory_count'] == args[0]['frozen_inventory_count']
    assert report['proposal_text_included']
    assert report['exact_retained_source_detail_included']
    assert not report['reason_text_included']
    assert not report['original_source_system_bytes_read']
    assert not report['question_answered']
    assert not report['source_truth_verified']
    by_pin = {row['source_reference_sha256']: row for row in report['sources']}
    for row in report['items']:
        for member in row['source_memberships']:
            entry = by_pin[member['source_reference_sha256']]
            assert member['source_ordinal'] == entry['source_ordinal']
            assert row['item_id'] in entry['selected_original_item_ids']
        for claim in row['claims']:
            assert claim['proposal_text_untrusted']
            assert claim['proposal_text']
            assert not claim['question_answered']
            for citation in claim['citations']:
                assert not citation['relevance_independently_verified']
                ref = citation['private_source_reference_sha256']
                if ref is not None:
                    assert ref in by_pin
                    assert by_pin[ref]['exact_retained_source']['source_reference_sha256'] == ref
    raw = dossier.canonical(report)
    assert b'Human reason:' not in raw
    assert b'A retained declaration requires human inspection.' in raw
    minimized = dossier.specification(args, spec, pin, selected, 'category_only', 'omit_proposal_text', dossier.MAX_BYTES)
    minimal = dossier.project(args, spec, pin, minimized, dossier.digest(minimized))
    assert minimal['included_citation_count'] == report['included_citation_count']
    assert minimal['included_distinct_source_reference_count'] == report['included_distinct_source_reference_count']
    assert all(row['exact_retained_source'] is None for row in minimal['sources'])
    assert all(claim['proposal_text'] is None for row in minimal['items'] for claim in row['claims'])
    assert b'A retained declaration requires human inspection.' not in dossier.canonical(minimal)
    assert minimal['private_stable_identifiers_included']


def test_dossier_selection_preserves_missing_and_excluded_denominators(dossier_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier

    args, spec, pin = dossier_context
    roster = dossier.inventory(args, spec, pin)['items']
    requested = next(row for row in roster if row['selected_original_question_count'])
    chosen = [requested['item_id']]
    policy = dossier.specification(args, spec, pin, chosen, 'category_only', 'omit_proposal_text', dossier.MAX_BYTES)
    result = dossier.project(args, spec, pin, policy, dossier.digest(policy))
    assert result['selected_dossier_item_count'] == 1
    assert result['excluded_eligible_item_count'] == len(roster) - 1
    assert result['included_question_count'] == requested['selected_original_question_count']
    assert result['included_claim_count'] == requested['original_claim_count']
    assert result['included_question_count'] + result['excluded_question_count'] == result['original_selected_question_count']
    assert result['included_claim_count'] + result['excluded_claim_count'] == result['original_claim_count']
    assert result['included_citation_count'] + result['excluded_citation_count'] == result['original_citation_count']
    for options in ([], ['0' * 64], chosen + chosen):
        with pytest.raises(ValueError):
            dossier.specification(args, spec, pin, options, 'category_only', 'omit_proposal_text', dossier.MAX_BYTES)
    with pytest.raises(ValueError):
        dossier.specification(args, spec, pin, chosen, 'everything', 'omit_proposal_text', dossier.MAX_BYTES)
    with pytest.raises(ValueError):
        dossier.specification(args, spec, pin, chosen, 'category_only', 'omit_proposal_text', dossier.MIN_BYTES - 1)
    bad = deepcopy(policy)
    bad['trace_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        dossier.project(args, spec, pin, bad, dossier.digest(bad))
    bad = deepcopy(result)
    bad['question_answered'] = True
    reseal(bad, dossier.PIN)
    with pytest.raises(ValueError):
        dossier.validate_report(args, spec, pin, policy, dossier.digest(policy), bad, bad[dossier.PIN])


def test_dossier_html_is_static_and_escapes_all_untrusted_text(dossier_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier_render as render

    args, spec, pin = dossier_context
    selected = [row['item_id'] for row in dossier.inventory(args, spec, pin)['items']]
    policy = dossier.specification(args, spec, pin, selected, 'exact_retained_source',
                                  'include_untrusted_proposal_text', dossier.MAX_BYTES)
    files, receipt = render.project(args, spec, pin, policy, dossier.digest(policy))
    assert set(files) == {render.JSON, render.HTML, render.RECEIPT}
    assert receipt['static_html_only']
    assert not receipt['network_requested']
    assert not receipt['external_distribution_authorized']
    for row in receipt['files']:
        assert row['byte_count'] == len(files[row['name']])
        assert row['bytes_sha256'] == sha256(files[row['name']]).hexdigest()
    value = json.loads(files[render.JSON])
    claim = next(claim for item in value['items'] for claim in item['claims'])
    claim['proposal_text'] = '</blockquote><img src=x onerror=alert(1)><script>doBad()</script>'
    reseal(value, dossier.PIN)
    html = render.render(value)
    parser = ScriptInspector()
    parser.feed(html.decode('utf-8'))
    assert not parser.scripts
    assert not any(tag in ('img', 'script', 'iframe', 'form', 'object') for tag, _ in parser.tags)
    assert all(not any(key.startswith('on') for key in attrs) for _, attrs in parser.tags)
    assert "script-src 'none'" in parser.policy
    assert "connect-src 'none'" in parser.policy
    assert b'&lt;img src=x onerror=alert(1)&gt;' in html
    ids = {attrs['id'] for _, attrs in parser.tags if 'id' in attrs}
    hrefs = [attrs['href'] for _, attrs in parser.tags if 'href' in attrs]
    assert hrefs and all(href.startswith('#') and href[1:] in ids for href in hrefs)


def test_local_dossier_package_guarded_and_exact(dossier_context, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier_render as render
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_trace_operator as traceop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_dossier_operator as dossierop
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    context, trace_spec, trace_pin = dossier_context
    guard = []
    def material(*args, extras=()):
        guard.extend(extras)
        operator._separate(list(map(type(tmp_path), extras)))
        return context
    monkeypatch.setattr(traceop, '_context', material)
    trace_path, trace_spec_pin = save(tmp_path / 'exact-trace-spec.json', trace_spec)
    trace_report = trace.project(*context, trace_spec, trace_pin)
    args = ((), trace_path, trace_spec_pin, trace_report[trace.PIN])
    selected = [row['item_id'] for row in dossierop.inventory(*args, confirmed=True)['items']]
    options = (*args, selected, 'category_only', 'omit_proposal_text', dossier.MAX_BYTES)
    spec, preview = dossierop.spec_preview(*options, confirmed=True)
    spec_path = tmp_path / 'dossier-spec.json'
    spec_pin = preview['specification_bytes_sha256']
    assert dossierop.spec_retain(*options, target=spec_path, expected=spec_pin, confirmed=True) == preview
    material_args = (*args, spec_path, spec_pin)
    value = dossierop.preview(*material_args, confirmed=True)
    assert value[dossier.PIN] == preview['dossier_sha256']
    target = tmp_path / 'dossier.json'
    assert dossierop.retain(*material_args, target=target, expected=value[dossier.PIN], confirmed=True) == value
    receipt = dossierop.package_preview(*material_args, confirmed=True)
    root = tmp_path / 'dossier-package'
    assert dossierop.package_retain(*material_args, target=root, expected=receipt[render.PIN],
                                    confirmed=True) == receipt
    assert dossierop.package_retain(*material_args, target=root, expected=receipt[render.PIN],
                                    verify=True, confirmed=True) == receipt
    assert set(path.name for path in root.iterdir()) == set(dossierop.LIMITS)
    assert trace_path in guard and spec_path in guard and root in guard
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        dossierop.retain(*material_args, target=trace_path, expected=value[dossier.PIN], confirmed=True)
    (root / render.HTML).write_bytes((root / render.HTML).read_bytes() + b' ')
    with pytest.raises(ValueError):
        dossierop.package_retain(*material_args, target=root, expected=receipt[render.PIN],
                                verify=True, confirmed=True)
    spec_path.write_bytes(spec_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        dossierop.preview(*material_args, confirmed=True)


def test_dossier_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-dossier', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_inspection_package_combines_exact_reports_and_budget(dossier_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_inspection as inspection

    args, spec, pin = dossier_context
    selected = [row['item_id'] for row in dossier.inventory(args, spec, pin)['items']]
    policy = dossier.specification(args, spec, pin, selected, 'exact_retained_source',
                                  'include_untrusted_proposal_text', dossier.MAX_BYTES)
    expected = dossier.digest(policy)
    maximum = inspection.MAX_PACKAGE_BYTES
    files, receipt = inspection.project(args, spec, pin, policy, expected, maximum)
    assert inspection.validate_report(args, spec, pin, policy, expected, maximum,
                                      receipt, receipt[inspection.PIN]) == files
    assert set(files) == set(inspection.LIMITS)
    assert json.loads(files[inspection.REVIEW])[review.PIN] == receipt['clarification_review_sha256']
    assert json.loads(files[inspection.TRACE])[trace.PIN] == receipt['trace_sha256']
    assert json.loads(files[inspection.JSON])[dossier.PIN] == receipt['dossier_sha256']
    assert files[inspection.SELECTION] == dossier.canonical(policy)
    assert receipt['payload_byte_count'] == sum(len(raw) for name, raw in files.items() if name != inspection.RECEIPT)
    assert b'Human reason:' not in b''.join(files.values())
    assert b'Which original evidence should be inspected?' not in b''.join(files.values())
    assert not receipt['question_answered']
    assert not receipt['external_distribution_authorized']
    for row in receipt['files']:
        assert row['bytes_sha256'] == sha256(files[row['name']]).hexdigest()
    for maximum in (inspection.MIN_PACKAGE_BYTES - 1, inspection.MAX_PACKAGE_BYTES + 1):
        with pytest.raises(ValueError):
            inspection.project(args, spec, pin, policy, expected, maximum)
    altered = deepcopy(receipt)
    altered['files'][0]['byte_count'] += 1
    reseal(altered, inspection.PIN)
    with pytest.raises(ValueError):
        inspection.validate_report(args, spec, pin, policy, expected, inspection.MAX_PACKAGE_BYTES,
                                   altered, altered[inspection.PIN])


def test_inspection_operator_reproduces_source_once_per_operation(dossier_context, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_inspection as inspection
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_trace_operator as traceop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_inspection_operator as inspectionop
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    context, trace_spec, trace_pin = dossier_context
    calls = []
    def material(*args, extras=()):
        calls.append(tuple(extras))
        operator._separate(list(map(type(tmp_path), extras)))
        return context
    monkeypatch.setattr(traceop, '_context', material)
    trace_path, trace_spec_pin = save(tmp_path / 'inspection-trace.json', trace_spec)
    trace_report = trace.project(*context, trace_spec, trace_pin)
    selected = [row['item_id'] for row in dossier.inventory(context, trace_spec, trace_pin)['items']]
    policy = dossier.specification(context, trace_spec, trace_pin, selected, 'category_only',
                                  'omit_proposal_text', dossier.MAX_BYTES)
    policy_path, policy_pin = save(tmp_path / 'inspection-policy.json', policy)
    args = ((), trace_path, trace_spec_pin, trace_report[trace.PIN], policy_path, policy_pin)
    receipt = inspectionop.preview(*args, maximum=inspection.MAX_PACKAGE_BYTES, confirmed=True)
    assert len(calls) == 1
    root = tmp_path / 'inspection-package'
    assert inspectionop.retain(*args, maximum=inspection.MAX_PACKAGE_BYTES, target=root,
                               expected=receipt[inspection.PIN], confirmed=True) == receipt
    assert len(calls) == 2 and root in calls[-1]
    assert inspectionop.retain(*args, maximum=inspection.MAX_PACKAGE_BYTES, target=root,
                               expected=receipt[inspection.PIN], verify=True, confirmed=True) == receipt
    assert len(calls) == 3
    assert all(trace_path in call and policy_path in call for call in calls)
    assert set(path.name for path in root.iterdir()) == set(inspection.LIMITS)
    (root / inspection.TRACE).write_bytes((root / inspection.TRACE).read_bytes() + b' ')
    with pytest.raises(ValueError):
        inspectionop.retain(*args, maximum=inspection.MAX_PACKAGE_BYTES, target=root,
                            expected=receipt[inspection.PIN], verify=True, confirmed=True)


@pytest.fixture
def original_question_context(reviewed):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as question_review
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    snapshots, original, intake_value, pin, result, blank, declared, reasons = reviewed
    ids = [row['question_sha256'] for row in declared['questions'] if row['state'] == 'request_source_evidence']
    spec = questionop.specification(result[question_review.PIN], pin, ids, drill.MAX_BYTES)
    requested = questionop.project(snapshots, original, original[followup.PIN], intake_value, pin,
                                   result, result[question_review.PIN], spec, questionop.digest(spec))
    return requested, requested[questionop.PIN], (result, intake_value, declared, reasons)


def test_private_original_question_and_reason_disclosure_is_explicit(original_question_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_question_context as context

    args = original_question_context
    inventory = context.inventory(*args)
    ids = [row['question_sha256'] for row in inventory['questions']]
    assert len(ids) == 1
    for question_mode in context.QUESTION_MODES:
        for reason_mode in context.REASON_MODES:
            spec = context.specification(*args, ids, question_mode, reason_mode, context.MAX_BYTES)
            pin = context.digest(spec)
            value = context.project(*args, spec, pin)
            assert context.validate_report(*args, spec, pin, value, value[context.PIN]) == value
            assert value['included_question_count'] == 1
            assert value['included_distinct_reason_count'] == 1
            row = value['questions'][0]
            assert row['human_declared_state'] == 'request_source_evidence'
            assert row['question_text_untrusted']
            assert row['question_sha256'] == ids[0]
            assert row['reason_bytes_sha256'] == value['reasons'][0]['reason_bytes_sha256']
            if question_mode == context.QUESTION_MODES[1]:
                assert row['question_text'] == 'Which original evidence should be inspected?'
            else:
                assert row['question_text'] is None
            if reason_mode == context.REASON_MODES[1]:
                assert value['reasons'][0]['declared_reason_text'] == 'Inspect more source evidence.'
            else:
                assert value['reasons'][0]['declared_reason_text'] is None
            assert all(not value[key] for key in context.FALSE_FIELDS)
            assert not value['question_answered']
            assert not value['source_truth_verified']
            assert not value['external_distribution_authorized']
    spec = context.specification(*args, ids, context.QUESTION_MODES[0], context.REASON_MODES[0], context.MAX_BYTES)
    minimal = context.project(*args, spec, context.digest(spec))
    assert b'Which original evidence should be inspected?' not in context.canonical(minimal)
    assert b'Inspect more source evidence.' not in context.canonical(minimal)
    assert b'Related question for inspection.' not in context.canonical(minimal)


def test_original_question_context_refuses_tampered_reason_and_unselected_question(original_question_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_question_context as context
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    requested, pin, material = original_question_context
    ids = [row['question_sha256'] for row in requested['question_links']]
    for selected in ([], ids + ids, ['0' * 64]):
        with pytest.raises(ValueError):
            context.specification(requested, pin, material, selected, context.QUESTION_MODES[0],
                                  context.REASON_MODES[0], context.MAX_BYTES)
    reviewed, original, declared, reasons = material
    modified = dict(reasons)
    modified[next(iter(modified))] = b'Tampered'
    with pytest.raises(ValueError):
        context.inventory(requested, pin, (reviewed, original, declared, modified))
    bad = deepcopy(requested)
    bad['question_links'][0]['human_disposition_sha256'] = '0' * 64
    reseal(bad, questionop.PIN)
    with pytest.raises(ValueError):
        context.inventory(bad, bad[questionop.PIN], material)
    bad = deepcopy(requested)
    bad['question_links'][0]['source_reference_sha256s'].reverse()
    reseal(bad, questionop.PIN)
    with pytest.raises(ValueError):
        context.inventory(bad, bad[questionop.PIN], material)


def test_private_question_context_operator_exact_local_output(original_question_context, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_question_context as context
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_question_context_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    material = original_question_context
    session_path = tmp_path / 'private-session.json'
    session_pin = 'a' * 64
    calls = []
    def reproduce(path, pin, extras=()):
        calls.append(tuple(extras))
        assert path == session_path and pin == session_pin
        operator._separate([session_path, *map(type(tmp_path), extras)])
        return material
    monkeypatch.setattr(op, '_material', reproduce)
    ids = [row['question_sha256'] for row in op.inventory(session_path, session_pin, confirmed=True)['questions']]
    args = (session_path, session_pin, ids, context.QUESTION_MODES[1], context.REASON_MODES[1], context.MAX_BYTES)
    spec, receipt = op.spec_preview(*args, confirmed=True)
    spec_path = tmp_path / 'question-context-spec.json'
    spec_pin = receipt['specification_bytes_sha256']
    assert not receipt['later_clarification_intake_reproduced']
    assert op.spec_retain(*args, target=spec_path, expected=spec_pin, confirmed=True) == receipt
    params = (session_path, session_pin, spec_path, spec_pin)
    value = op.preview(*params, confirmed=True)
    assert value[context.PIN] == receipt['question_context_sha256']
    target = tmp_path / 'private-question-context.json'
    assert op.retain(*params, target=target, expected=value[context.PIN], confirmed=True) == value
    assert op.retain(*params, target=target, expected=value[context.PIN], verify=True, confirmed=True) == value
    assert spec_path in calls[-1] and target in calls[-1]
    with pytest.raises(ValueError):
        op.retain(*params, target=session_path, expected=value[context.PIN], confirmed=True)
    spec_path.write_bytes(spec_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.preview(*params, confirmed=True)


@pytest.mark.parametrize('route', ['customer-pilot-followup-rounds-evidence-clarification-inspection',
                                   'customer-pilot-followup-rounds-evidence-clarification-question-context'])
def test_new_inspection_dispatcher_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def coverage_sessions(selected):
    return build_coverage_sessions(selected, partial=False)


@pytest.fixture
def incomplete_coverage_sessions(selected):
    return build_coverage_sessions(selected, partial=True)


def build_coverage_sessions(selected, *, partial):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    packet, source, mapping, pairs, requested = selected
    packet_pin, index_pin = packet[evidence.PIN], source[index.PIN]
    assert len(pairs) >= 2
    sessions = []
    # Two distinct supplements overlap in one retained source reference.
    # The first selects one snapshot, the second both retained snapshots.
    # They have distinct supplement/response/intake identities.
    populations = (pairs[:1], pairs[:1] if partial else pairs)
    for ordinal, chosen in enumerate(populations, 1):
        # Distinct exact selection identities even when deliberately
        # resending the same source membership in a prior session.
        maximum = 65536 + ordinal if partial else 65536
        spec = supplement.specification(packet, packet_pin, source, index_pin, mapping,
                                        'category_only', chosen, maximum)
        spec_pin = supplement.digest(spec)
        extra = supplement.project(packet, packet_pin, source, index_pin, mapping, spec, spec_pin)
        returned = response.template(packet, packet_pin, extra, extra[supplement.PIN])
        returned['items'][0].update(state='clarification_proposed', claims=[{
            'kind': 'identify_missing_evidence', 'text': 'Inspect the retained original declaration.',
            'evidence_refs': [{'kind': 'incremental_supplement',
                               'evidence_ref': row['supplement_evidence_ref']}
                              for row in extra['items'][0]['observations']]}])
        report = response.project(packet, packet_pin, extra, extra[supplement.PIN],
                                  returned, response.digest(returned))
        value = intake.project(packet, packet_pin, source, index_pin, mapping, spec, spec_pin,
                               extra, extra[supplement.PIN], report, report[response.PIN])
        pin = value[intake.PIN]
        blank = review.template(value, pin, 'coverage-review-' + str(ordinal),
                                'coverage-reviewer-' + str(ordinal), '2026-01-09')
        raw = b'Human requests separate source inspection.'
        reason = sha256(raw).hexdigest()
        row = blank['claims'][0]
        decision = change(row, 'request_additional_evidence', reason,
                          ('declared_insufficient',) * len(row['citations']))
        declared = review.apply_decisions(value, pin, blank, review.digest(blank), [decision])
        args = (value, pin, requested, requested[questionop.PIN], spec, spec_pin,
                declared, review.digest(declared), {reason: raw})
        choices = trace.candidates(*args)
        question = choices['questions'][0]
        claim = question['possible_exact_same_item_reviewed_claims'][0]
        link = {'question_sha256': question['question_sha256'],
                'question_link_row_sha256': question['question_link_row_sha256'],
                'claim_sha256': claim['claim_sha256'],
                'reviewed_claim_row_sha256': claim['reviewed_claim_row_sha256'],
                'declared_association_state': 'inspect_together' if ordinal == 1 else 'declared_not_relevant'}
        trace_spec = trace.specification(*args, [link])
        trace_pin = trace.digest(trace_spec)
        traced = trace.project(*args, trace_spec, trace_pin)
        sessions.append({'context': args, 'trace_specification': trace_spec,
                         'trace_specification_bytes_sha256': trace_pin, 'trace_sha256': traced[trace.PIN]})
    return sessions


def test_multi_session_coverage_deduplicates_source_memberships_without_conflating_associations(coverage_sessions):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    value = coverage.project(coverage_sessions)
    assert coverage.validate_report(coverage_sessions, value, value[coverage.PIN]) == value
    assert value['session_count'] == 2
    assert value['distinct_original_packet_count'] == 1
    assert value['original_selected_question_count'] == 1
    assert value['original_requested_item_count'] == 1
    assert value['selected_source_membership_count'] == value['original_source_membership_count']
    assert value['source_membership_selection_occurrence_count'] == value['original_source_membership_count'] + 1
    assert value['repeated_source_membership_selection_count'] == 1
    assert value['repeated_source_membership_citation_count'] == 1
    assert value['unselected_source_membership_count'] == 0
    assert value['distinct_selected_source_reference_count'] == value['original_distinct_source_reference_count']
    assert value['original_claim_count'] == 2
    assert value['explicit_association_count'] == 2
    assert value['combined_question_coverage_state_counts']['all_retained_source_references_selected'] == 1
    row = value['questions'][0]
    assert row['explicitly_associated_source_reference_sha256s'] == row['selected_source_reference_sha256s']
    assert len(row['inspect_together_source_reference_sha256s']) == 1
    assert row['association_state_counts']['declared_not_relevant'] == 1
    assert row['association_state_counts']['inspect_together'] == 1
    assert row['original_packet_session_ordinals'] == [1, 2]
    assert value['original_packets'][0]['session_ordinals'] == [1, 2]
    assert not value['question_answered']
    assert not value['source_truth_verified']
    assert not value['repeated_citation_is_new_evidence']
    assert not value['external_distribution_authorized']
    assert b'Human requests separate source inspection.' not in coverage.canonical(value)
    assert b'Inspect the retained original declaration.' not in coverage.canonical(value)


def test_multi_session_coverage_refuses_duplicate_or_stale_session(coverage_sessions):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    for sources in ([], coverage_sessions[:1], [coverage_sessions[0], coverage_sessions[0]],
                    [coverage_sessions[0]] * (coverage.MAX_SESSIONS + 1)):
        with pytest.raises(ValueError):
            coverage.project(sources)
    bad = deepcopy(coverage_sessions)
    bad[1]['trace_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        coverage.project(bad)
    bad = deepcopy(coverage_sessions)
    bad[1]['trace_specification']['associations'] = []
    with pytest.raises(ValueError):
        coverage.project(bad)
    value = coverage.project(coverage_sessions)
    bad = deepcopy(value)
    bad['repeated_source_membership_selection_count'] = 999
    reseal(bad, coverage.PIN)
    with pytest.raises(ValueError):
        coverage.validate_report(coverage_sessions, bad, bad[coverage.PIN])


def test_coverage_index_and_exact_separate_session_artifact_guards(coverage_sessions, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_trace_operator as traceop
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    bindings = []
    contexts = {}
    common_roles = {name: str(tmp_path / ('common-' + name)) for name in session.PATHS}
    for ordinal, entry in enumerate(coverage_sessions, 1):
        args = entry['context']
        value, pin, requested, requested_pin, selection, selection_pin, declared, declared_pin, reasons = args
        paths = dict(common_roles)
        for key in ('supplement_specification', 'supplement', 'clarification_response'):
            paths[key] = str(tmp_path / (key + '-' + str(ordinal)))
        pins = {name: sha256(name.encode()).hexdigest() for name in session.PINS}
        pins.update(clarification_intake_sha256=pin, supplement_specification_bytes_sha256=selection_pin,
                    supplement_sha256=value['supplement_sha256'], clarification_response_sha256=value['response_sha256'])
        descriptor = {'format': session.SPEC, 'paths': paths, 'pins': pins}
        session_path, session_pin = save(tmp_path / ('coverage-session-' + str(ordinal) + '.json'), descriptor)
        declaration_path, declaration_pin = save(tmp_path / ('coverage-declaration-' + str(ordinal) + '.json'), declared)
        reason_path, reason_pin = save(tmp_path / ('coverage-reason-index-' + str(ordinal) + '.json'),
                                       {'test_only': True, 'ordinal': ordinal})
        trace_path, trace_spec_pin = save(tmp_path / ('coverage-trace-' + str(ordinal) + '.json'),
                                         entry['trace_specification'])
        reviewed = review.project(value, pin, declared, declared_pin, reasons)
        bindings.append((session_path, session_pin, declaration_path, declaration_pin, reason_path, reason_pin,
                         reviewed[review.PIN], trace_path, trace_spec_pin, entry['trace_sha256']))
        contexts[session_path] = args
    seen = []
    def material(path, pin, declaration, declaration_pin, index_path, index_pin, review_pin, extras=()):
        seen.append((path, tuple(extras)))
        operator._separate([path, declaration, index_path, *map(type(tmp_path), extras)])
        return contexts[path]
    monkeypatch.setattr(traceop, '_context', material)
    index_value, receipt = op.index_preview(bindings, confirmed=True)
    assert len(seen) == 2
    index_path = tmp_path / 'combined-coverage-index.json'
    index_pin = receipt['coverage_index_bytes_sha256']
    assert op.index_retain(bindings, index_path, index_pin, confirmed=True) == receipt
    value = op.preview(index_path, index_pin, confirmed=True)
    assert value[coverage.PIN] == receipt['coverage_sha256']
    assert value == coverage.project(coverage_sessions)
    target = tmp_path / 'combined-coverage.json'
    assert op.retain(index_path, index_pin, target, value[coverage.PIN], confirmed=True) == value
    assert op.retain(index_path, index_pin, target, value[coverage.PIN], verify=True, confirmed=True) == value
    assert index_path in seen[-1][1] and target in seen[-1][1]
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        op.retain(index_path, index_pin, bindings[0][0], value[coverage.PIN], confirmed=True)
    with pytest.raises(ValueError):
        op.specification([bindings[0], bindings[0]])
    # Common source reuse must preserve the exact role and digest.
    changed = deepcopy(index_value)
    descriptor_path = type(tmp_path)(changed['sessions'][1]['session_path'])
    descriptor = json.loads(descriptor_path.read_bytes())
    descriptor['pins']['pilot_history_index_bytes_sha256'] = '0' * 64
    descriptor_path.write_bytes(session.canonical(descriptor))
    changed['sessions'][1]['session_bytes_sha256'] = session.digest(descriptor)
    with pytest.raises(ValueError):
        op._project(changed, op.digest(changed))


def test_coverage_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-coverage', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def continuation_material(incomplete_coverage_sessions, planned):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    report = coverage.project(incomplete_coverage_sessions)
    requested, requested_pin = incomplete_coverage_sessions[0]['context'][2:4]
    return report, report[coverage.PIN], requested, requested_pin, planned


def test_continuation_selects_only_previously_unselected_exact_memberships(continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation

    args = continuation_material
    inventory = continuation.inventory(*args)
    assert inventory['membership_state_counts']['unselected'] >= 1
    assert inventory['membership_state_counts']['selected_and_cited'] == 1
    assert inventory['packets_with_unselected_memberships_count'] == 1
    candidates = [row for packet in inventory['packets'] for row in packet['unselected_memberships']]
    selected = [(row['item_id'], row['source_reference_sha256'], row['previous_membership_row_sha256'])
                for row in candidates]
    spec = continuation.specification(*args, selected, 'category_only', 65536, 65536)
    pin = continuation.digest(spec)
    result, products = continuation.project(*args, spec, pin)
    assert continuation.validate_report(*args, spec, pin, result, result[continuation.PIN]) == products
    assert result['explicitly_selected_source_membership_count'] == len(selected)
    assert result['unselected_membership_count_if_retained_and_reconciled'] == 0
    assert result['supplement_count'] == 1
    assert result['prior_selected_membership_count'] == 1
    assert not result['coverage_report_modified']
    assert not result['coverage_reconciled_after_export']
    assert not result['question_answered']
    assert not result['provider_invoked']
    selection, output = products[0]
    assert output['supplement_evidence_count'] == len(selected)
    assert output['selection_sha256'] == continuation.digest(selection)
    packet = next(packet for packet in args[-1][-1] if packet[evidence.PIN] == output['packet_sha256'])
    assert supplement.validate_packet(packet, packet[evidence.PIN], output, output[supplement.PIN]) == output
    # The existing response client consumes the new supplement without
    # changes to its schema or original opaque item mapping.
    template = response.template(packet, packet[evidence.PIN], output, output[supplement.PIN])
    returned = response.project(packet, packet[evidence.PIN], output, output[supplement.PIN],
                                template, response.digest(template))
    assert returned['supplement_sha256'] == output[supplement.PIN]
    raw = continuation.canonical(output)
    for ident, ref, _ in selected:
        assert ident.encode() not in raw and ref.encode() not in raw
    assert b'Human requests separate source inspection.' not in raw


def test_continuation_refuses_previous_selection_stale_rows_and_disclosure_expansion(continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation

    args = continuation_material
    material = continuation._context(*args)
    unselected = next(row for row in material['by_pair'].values() if row['coverage_state'] == 'unselected')
    previous = next(row for row in material['by_pair'].values() if row['coverage_state'] == 'selected_and_cited')
    good = (unselected['item_id'], unselected['source_reference_sha256'], continuation.digest(unselected))
    already = (previous['item_id'], previous['source_reference_sha256'], continuation.digest(previous))
    for selection in ([], [good, good], [already], [good[:2]], [(good[0], good[1], '0' * 64)],
                      [('0' * 64, good[1], good[2])]):
        with pytest.raises(ValueError):
            continuation.specification(*args, selection, 'category_only', 65536, 65536)
    with pytest.raises(ValueError):
        continuation.specification(*args, [good], 'exact_source', 65536, 65536)
    with pytest.raises(ValueError):
        continuation.specification(*args, [good], 'category_only', 65536, 32768)
    spec = continuation.specification(*args, [good], 'category_only', 65536, 65536)
    stale = deepcopy(spec)
    stale['coverage_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        continuation.project(*args, stale, continuation.digest(stale))
    result, _ = continuation.project(*args, spec, continuation.digest(spec))
    bad = deepcopy(result)
    bad['coverage_reconciled_after_export'] = True
    reseal(bad, continuation.PIN)
    with pytest.raises(ValueError):
        continuation.validate_report(*args, spec, continuation.digest(spec), bad, bad[continuation.PIN])


def test_fully_selected_coverage_has_no_automatic_next_supplement(coverage_sessions, planned):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation

    report = coverage.project(coverage_sessions)
    requested, pin = coverage_sessions[0]['context'][2:4]
    args = (report, report[coverage.PIN], requested, pin, planned)
    inventory = continuation.inventory(*args)
    assert inventory['membership_state_counts']['unselected'] == 0
    assert inventory['packets_with_unselected_memberships_count'] == 0
    assert not inventory['automatic_selection_performed']
    with pytest.raises(ValueError):
        continuation.specification(*args, [], 'category_only', 65536, 65536)


def test_continuation_package_and_single_supplement_are_exact_private_exports(continuation_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    material = continuation._context(*continuation_material)
    calls = []
    coverage_index = tmp_path / 'exact-coverage-index.json'
    bindings = (coverage_index, 'a' * 64, continuation_material[1])
    def context(*args, extras=()):
        assert args == bindings
        calls.append(tuple(extras))
        operator._separate([coverage_index, *map(type(tmp_path), extras)])
        return material
    monkeypatch.setattr(op, '_context', context)
    inventory = op.inventory(*bindings, confirmed=True)
    rows = [row for packet in inventory['packets'] for row in packet['unselected_memberships']]
    chosen = [(row['item_id'], row['source_reference_sha256'], row['previous_membership_row_sha256']) for row in rows]
    options = (bindings, chosen, 'category_only', 65536, 65536)
    spec, receipt = op.spec_preview(*options, confirmed=True)
    spec_path = tmp_path / 'next-selection.json'
    spec_pin = receipt['specification_bytes_sha256']
    assert op.spec_retain(*options, spec_path, spec_pin, confirmed=True) == receipt
    args = (bindings, spec_path, spec_pin)
    plan = op.preview(*args, confirmed=True)
    assert plan[continuation.PIN] == receipt['continuation_sha256']
    package = op.package_preview(*args, confirmed=True)
    root = tmp_path / 'next-supplement-package'
    assert op.package_retain(*args, target=root, expected=package[op.PIN], confirmed=True) == package
    assert op.package_retain(*args, target=root, expected=package[op.PIN], verify=True, confirmed=True) == package
    assert set(path.name for path in root.iterdir()) == {op.PLAN, op.RECEIPT, 'private-selection-01.json', 'supplement-01.json'}
    assert spec_path in calls[-1] and root in calls[-1]
    packet = op.supplement_preview(*args, 1, confirmed=True)
    target = tmp_path / 'single-supplement.json'
    assert op.supplement_retain(*args, 1, target, packet[supplement.PIN], confirmed=True) == packet
    assert target.read_bytes() == (root / 'supplement-01.json').read_bytes()
    assert b'private_selection_and_plan_included' not in target.read_bytes()
    with pytest.raises(ValueError):
        op.supplement_preview(*args, 2, confirmed=True)
    with pytest.raises(ValueError):
        op.retain(*args, target=coverage_index, expected=plan[continuation.PIN], confirmed=True)
    (root / 'supplement-01.json').write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.package_retain(*args, target=root, expected=package[op.PIN], verify=True, confirmed=True)


def test_continuation_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-continuation', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def append_material(incomplete_coverage_sessions, continuation_material):
    return build_append_material(incomplete_coverage_sessions, continuation_material)


def build_append_material(incomplete_coverage_sessions, continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    args = continuation_material
    inventory = continuation.inventory(*args)
    rows = [row for packet in inventory['packets'] for row in packet['unselected_memberships']]
    selected = [(row['item_id'], row['source_reference_sha256'], row['previous_membership_row_sha256'])
                for row in rows]
    spec = continuation.specification(*args, selected, 'category_only', 65536, 65536)
    pin = continuation.digest(spec)
    plan, products = continuation.project(*args, spec, pin)
    requested, requested_pin, material = args[2:]
    plan_material = material[-2]
    new_sources = []
    for ordinal, (selection, extra) in enumerate(products, 1):
        packet_pin = extra['packet_sha256']
        entry, packet = next((entry, packet) for entry, packet in zip(plan_material['packets'], material[-1])
                             if packet[evidence.PIN] == packet_pin)
        returned = response.template(packet, packet_pin, extra, extra[supplement.PIN])
        returned['items'][0].update(state='clarification_proposed', claims=[{
            'kind': 'identify_missing_evidence', 'text': 'New retained source requires inspection.',
            'evidence_refs': [{'kind': 'incremental_supplement',
                               'evidence_ref': observation['supplement_evidence_ref']}
                              for observation in extra['items'][0]['observations']]}])
        report = response.project(packet, packet_pin, extra, extra[supplement.PIN], returned, response.digest(returned))
        source = requested['source_index']
        value = intake.project(packet, packet_pin, source, source[index.PIN], entry['mapping'],
                               selection, supplement.digest(selection), extra, extra[supplement.PIN],
                               report, report[response.PIN])
        expected = value[intake.PIN]
        blank = review.template(value, expected, 'append-review-' + str(ordinal),
                                'append-reviewer-' + str(ordinal), '2026-01-10')
        raw = b'Human inspects newly supplied retained declaration.'
        reason = sha256(raw).hexdigest()
        row = blank['claims'][0]
        decision = change(row, 'retain_for_human_inspection', reason,
                          ('declared_relevant',) * len(row['citations']))
        declared = review.apply_decisions(value, expected, blank, review.digest(blank), [decision])
        context = (value, expected, requested, requested_pin, selection, supplement.digest(selection),
                   declared, review.digest(declared), {reason: raw})
        trace_spec = trace.specification(*context, [])
        trace_pin = trace.digest(trace_spec)
        traced = trace.project(*context, trace_spec, trace_pin)
        new_sources.append({'context': context, 'trace_specification': trace_spec,
                            'trace_specification_bytes_sha256': trace_pin, 'trace_sha256': traced[trace.PIN]})
    return (incomplete_coverage_sessions, new_sources, requested, requested_pin, material,
            spec, pin, plan[continuation.PIN])


def test_continuation_append_preserves_prior_sessions_and_counts_only_retained_new_memberships(append_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    args = append_material
    prior = coverage.project(args[0])
    report, combined = append.project(*args)
    assert append.validate_report(*args, report, report[append.PIN]) == combined
    assert report['previous_coverage_sha256'] == prior[coverage.PIN]
    assert combined['sessions'][:prior['session_count']] == prior['sessions']
    assert report['previous_session_prefix_preserved']
    assert report['appended_session_count'] == len(args[1])
    assert report['newly_selected_source_membership_count'] == prior['unselected_source_membership_count']
    assert report['remaining_unselected_source_membership_count'] == 0
    assert report['pending_prepared_supplement_count'] == 0
    assert report['all_prepared_supplements_have_retained_sessions']
    assert not report['previous_index_modified']
    assert not report['question_answered']
    assert not report['execution_authorized']
    assert combined['repeated_source_membership_selection_count'] == prior['repeated_source_membership_selection_count']
    assert b'Human inspects newly supplied' not in append.canonical(report)


def test_continuation_append_refuses_unprepared_or_duplicate_returns(append_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append

    previous, appended, *rest = append_material
    for additions in ([], [previous[0]], appended + appended):
        with pytest.raises(ValueError):
            append.project(previous, additions, *rest)
    with pytest.raises(ValueError):
        append.project(previous, appended, *rest[:-1], '0' * 64)
    report, combined = append.project(*append_material)
    bad = deepcopy(report)
    bad['newly_selected_source_membership_count'] += 1
    reseal(bad, append.PIN)
    with pytest.raises(ValueError):
        append.validate_report(*append_material, bad, bad[append.PIN])


def test_append_package_contains_new_index_and_exact_receipt_without_mutating_previous(append_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_append_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    previous, appended, *rest = append_material
    report, combined = append.project(*append_material)
    bindings = []
    for ordinal, entry in enumerate(previous + appended, 1):
        paths = [tmp_path / (name + '-' + str(ordinal) + '.json') for name in ('session', 'declaration', 'reason-index', 'trace-spec')]
        p = sha256(str(ordinal).encode()).hexdigest()
        args = entry['context']
        reviewed = review.project(args[0], args[1], args[6], args[7], args[8])
        bindings.append((paths[0], p, paths[1], args[7], paths[2], p,
                         reviewed[review.PIN], paths[3], entry['trace_specification_bytes_sha256'],
                         entry['trace_sha256']))
    index_value = coverageop.specification(bindings[:len(previous)])
    index_path, index_pin = save(tmp_path / 'old-index.json', index_value)
    new_index = op._combined_index(index_value, bindings[len(previous):])
    assert new_index['sessions'][:len(previous)] == index_value['sessions']
    prior_raw = index_path.read_bytes()
    calls = []
    def material(args, new_bindings, extras=()):
        assert new_bindings == bindings[len(previous):]
        calls.append(tuple(extras))
        operator._separate([index_path, *map(type(tmp_path), extras)])
        return new_index, combined, report
    monkeypatch.setattr(op, '_material', material)
    params = (index_path, index_pin, report['previous_coverage_sha256'],
              tmp_path / 'continuation-spec.json', rest[-2], rest[-1])
    receipt = op.preview(params, bindings[len(previous):], confirmed=True)
    root = tmp_path / 'new-coverage-package'
    assert op.retain(params, bindings[len(previous):], root, receipt[op.PIN], confirmed=True) == receipt
    assert op.retain(params, bindings[len(previous):], root, receipt[op.PIN],
                     verify=True, confirmed=True) == receipt
    assert set(path.name for path in root.iterdir()) == set(op.LIMITS)
    assert index_path.read_bytes() == prior_raw
    assert json.loads((root / op.INDEX).read_bytes()) == new_index
    assert json.loads((root / op.COVERAGE).read_bytes())[coverage.PIN] == receipt['combined_coverage_sha256']
    assert json.loads((root / op.APPEND).read_bytes())[append.PIN] == receipt['append_sha256']
    assert root in calls[-1]
    (root / op.APPEND).write_bytes((root / op.APPEND).read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.retain(params, bindings[len(previous):], root, receipt[op.PIN], verify=True, confirmed=True)


def test_append_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-continuation-append', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def multi_packet_continuation(planned, reviewed):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as questions
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    snapshots, original, original_intake, pin, result, blank, declared, reasons = reviewed
    declared = deepcopy(declared)
    # First and third proposed questions belong to distinct original
    # packets, whose retained response population is part of the batch.
    requested_ids = [declared['questions'][0]['question_sha256'], declared['questions'][2]['question_sha256']]
    declared['questions'][2].update(state='request_source_evidence', reason_bytes_sha256=next(iter(reasons)),
                                    related_question_sha256=None)
    reviewed_value = questions.project(original_intake, pin, declared, questions.digest(declared), reasons)
    spec = questionop.specification(reviewed_value[questions.PIN], pin, requested_ids, drill.MAX_BYTES)
    requested = questionop.project(snapshots, original, original[followup.PIN], original_intake, pin,
                                   reviewed_value, reviewed_value[questions.PIN], spec, questionop.digest(spec))
    plan, packets = planned[-2:]
    ident = requested['question_links'][0]['item_id']
    entry, packet = next((entry, packet) for entry, packet in zip(plan['packets'], packets)
                         if ident in [row['original_item_id'] for row in entry['mapping']])
    source = requested['source_index']
    pairs = [(ident, ref) for ref in sorted(requested['question_links'][0]['source_reference_sha256s'])]
    prior = build_coverage_sessions((packet, source, entry['mapping'], pairs, requested), partial=True)
    report = coverage.project(prior)
    return prior, (report, report[coverage.PIN], requested, requested[questionop.PIN], planned)


def test_partial_continuation_returns_preserve_pending_packet_and_unselected_denominator(multi_packet_continuation):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    prior, material = multi_packet_continuation
    inventory = continuation.inventory(*material)
    assert inventory['packets_with_unselected_memberships_count'] == 2
    assert inventory['membership_state_counts']['selected_and_cited'] == 1
    assert any(not row['prior_session_ordinals'] and row['unselected_memberships']
               for row in inventory['packets'])
    args = build_append_material(prior, material)
    assert len(args[1]) == 2
    previous, appended, *rest = args
    partial, report = append.project(previous, appended[1:], *rest)
    assert partial['prepared_supplement_count'] == 2
    assert partial['retained_new_supplement_count'] == 1
    assert partial['pending_prepared_supplement_count'] == 1
    assert partial['pending'][0]['continuation_ordinal'] == 1
    assert partial['completed'][0]['continuation_ordinal'] == 2
    assert partial['remaining_unselected_source_membership_count'] == partial['pending'][0]['selected_source_membership_count']
    assert not partial['pending_supplements_counted_as_selected']
    assert report['sessions'][:len(previous)] == material[0]['sessions']
    complete, combined = append.project(*args)
    assert complete['remaining_unselected_source_membership_count'] == 0
    assert complete['pending_prepared_supplement_count'] == 0
    assert complete['combined_coverage_sha256'] == combined[coverage.PIN]
    with pytest.raises(ValueError):
        append.project(previous, list(reversed(appended)), *rest)


def test_new_continuation_session_authoring_reuses_only_original_bindings(continuation_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_operator as continuationop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_session_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    context = continuation._context(*continuation_material)
    prior = continuation_material[0]
    paths = {key: str(tmp_path / ('old-' + key)) for key in session.PATHS}
    pins = {key: sha256(key.encode()).hexdigest() for key in session.PINS}
    old_descriptor = {'format': session.SPEC, 'paths': paths, 'pins': pins}
    old_args, _ = session.arguments(old_descriptor, session.digest(old_descriptor))
    coverage_index = tmp_path / 'old-coverage-index.json'
    binding = (coverage_index, 'a' * 64, continuation_material[1])
    seen = []
    def material(*args, extras=(), include_anchor=False):
        assert args == binding and include_anchor
        operator._separate([coverage_index, *map(type(tmp_path), paths.values()), *map(type(tmp_path), extras)])
        seen.append(tuple(extras))
        return context, old_args
    monkeypatch.setattr(continuationop, '_context', material)
    rows = [row for packet in continuation._inventory(context)['packets'] for row in packet['unselected_memberships']]
    selected = [(row['item_id'], row['source_reference_sha256'], row['previous_membership_row_sha256']) for row in rows]
    spec = continuation._specification(context, selected, 'category_only', 65536, 65536)
    spec_path, spec_pin = save(tmp_path / 'continuation-spec.json', spec)
    plan, products = continuation._project(context, spec, spec_pin)
    selection, extra = products[0]
    selection_path, selection_pin = save(tmp_path / 'new-selection.json', selection)
    supplement_path, _ = save(tmp_path / 'new-supplement.json', extra)
    _, packet = context['packet_material'][extra['packet_sha256']]
    template = response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN])
    returned = response.project(packet, packet[evidence.PIN], extra, extra[supplement.PIN],
                                template, response.digest(template))
    response_path, _ = save(tmp_path / 'new-response.json', returned)
    args = (binding, spec_path, spec_pin, plan[continuation.PIN], 1,
            selection_path, supplement_path, response_path, returned[response.PIN])
    descriptor, receipt = op.preview(*args, confirmed=True)
    assert receipt['session_bytes_sha256'] == session.digest(descriptor)
    assert descriptor['pins']['supplement_sha256'] == extra[supplement.PIN]
    assert descriptor['pins']['supplement_specification_bytes_sha256'] == selection_pin
    assert descriptor['pins']['clarification_response_sha256'] == returned[response.PIN]
    assert descriptor['paths']['supplement'] == str(supplement_path)
    assert descriptor['paths']['clarification_response'] == str(response_path)
    assert descriptor['paths']['pilot_history_index'] == paths['pilot_history_index']
    assert descriptor['paths']['question_declaration'] == paths['question_declaration']
    assert receipt['claim_count'] == 0
    assert not receipt['prior_human_review_transferred']
    assert not receipt['human_clarification_review_completed']
    assert not receipt['coverage_reconciled_after_export']
    target = tmp_path / 'new-session.json'
    assert op.retain(*args, target=target, expected=receipt['session_bytes_sha256'], confirmed=True) == receipt
    assert op.retain(*args, target=target, expected=receipt['session_bytes_sha256'], verify=True, confirmed=True) == receipt
    assert json.loads(target.read_bytes()) == descriptor
    assert all(path in seen[-1] for path in (spec_path, selection_path, supplement_path, response_path, target))
    with pytest.raises(ValueError):
        op.retain(*args, target=supplement_path, expected=receipt['session_bytes_sha256'], confirmed=True)
    with pytest.raises(ValueError):
        op.preview(*args[:4], 2, *args[5:], confirmed=True)
    supplement_path.write_bytes(supplement_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.preview(*args, confirmed=True)


def test_continuation_session_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-continuation-session', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def late_continuation_material(multi_packet_continuation):
    prior, material = multi_packet_continuation
    baseline, appended, *rest = build_append_material(prior, material)
    assert len(appended) == 2
    return baseline, appended[1:], appended[:1], *rest


def test_resume_late_lower_ordinal_preserves_actual_arrival_order(late_continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_resume as resume
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_append as append
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    baseline, retained, new, *rest = late_continuation_material
    earlier, current = append.project(baseline, retained, *rest)
    report, combined = resume.project(*late_continuation_material)
    assert resume.validate_report(*late_continuation_material, report, report[resume.PIN]) == combined
    assert report['previous_coverage_sha256'] == current[coverage.PIN]
    assert report['previous_cumulative_append_sha256'] == earlier[append.PIN]
    assert combined['sessions'][:current['session_count']] == current['sessions']
    assert report['previously_completed'][0]['continuation_ordinal'] == 2
    assert report['newly_completed'][0]['continuation_ordinal'] == 1
    assert report['newly_completed'][0]['combined_session_ordinal'] == current['session_count'] + 1
    assert report['previous_pending_supplement_count'] == 1
    assert report['pending_prepared_supplement_count'] == 0
    assert report['newly_selected_source_membership_count'] == current['unselected_source_membership_count']
    assert report['remaining_unselected_source_membership_count'] == 0
    assert report['retained_arrival_order_preserved']
    assert report['previous_session_prefix_preserved']
    assert not report['previous_index_modified']
    assert not report['baseline_index_modified']
    assert not report['question_answered']
    assert not report['external_distribution_authorized']


def test_resume_rejects_repeated_unprepared_or_missing_returns(late_continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_resume as resume

    baseline, retained, new, *rest = late_continuation_material
    for earlier, later in (([], new), (retained, []), (retained, retained),
                           (retained, new + new), (retained, [baseline[0]])):
        with pytest.raises(ValueError):
            resume.project(baseline, earlier, later, *rest)
    with pytest.raises(ValueError):
        resume.project(baseline, retained, new, *rest[:-1], '0' * 64)
    report, _ = resume.project(*late_continuation_material)
    altered = deepcopy(report)
    altered['pending_prepared_supplement_count'] += 1
    reseal(altered, resume.PIN)
    with pytest.raises(ValueError):
        resume.validate_report(*late_continuation_material, altered, altered[resume.PIN])


def test_resume_index_prefix_and_package_preserve_both_original_indices(late_continuation_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_resume as resume
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_append_operator as appendop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_resume_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    baseline, retained, new, *rest = late_continuation_material
    report, combined = resume.project(*late_continuation_material)
    bindings = []
    for ordinal, entry in enumerate(baseline + retained + new, 1):
        paths = [tmp_path / (name + '-' + str(ordinal) + '.json')
                 for name in ('session', 'declaration', 'reason-index', 'trace-spec')]
        pin = sha256(('late-session-' + str(ordinal)).encode()).hexdigest()
        args = entry['context']
        reviewed = review.project(args[0], args[1], args[6], args[7], args[8])
        bindings.append((paths[0], pin, paths[1], args[7], paths[2], pin,
                         reviewed[review.PIN], paths[3], entry['trace_specification_bytes_sha256'],
                         entry['trace_sha256']))
    base_index = coverageop.specification(bindings[:len(baseline)])
    current_index = appendop._combined_index(base_index, bindings[len(baseline):-len(new)])
    next_index = appendop._combined_index(current_index, bindings[-len(new):])
    assert op._index_prefix(base_index, current_index) == (len(baseline), len(baseline) + len(retained))
    altered = deepcopy(current_index)
    altered['sessions'][0], altered['sessions'][1] = altered['sessions'][1], altered['sessions'][0]
    with pytest.raises(ValueError):
        op._index_prefix(base_index, altered)
    with pytest.raises(ValueError):
        op._index_prefix(base_index, base_index)
    base_path, base_pin = save(tmp_path / 'baseline-index.json', base_index)
    current_path, current_pin = save(tmp_path / 'current-index.json', current_index)
    base_raw, current_raw = base_path.read_bytes(), current_path.read_bytes()
    spec_path = tmp_path / 'continuation-spec.json'
    calls = []
    def material(args, new_bindings, extras=()):
        assert new_bindings == bindings[-len(new):]
        calls.append(tuple(extras))
        operator._separate([base_path, current_path, spec_path, *map(type(tmp_path), extras)])
        return next_index, combined, report
    monkeypatch.setattr(op, '_material', material)
    params = (base_path, base_pin, report['baseline_coverage_sha256'],
              current_path, current_pin, report['previous_coverage_sha256'],
              spec_path, rest[-2], rest[-1])
    receipt = op.preview(params, bindings[-len(new):], confirmed=True)
    root = tmp_path / 'late-return-package'
    assert op.retain(params, bindings[-len(new):], root, receipt[op.PIN], confirmed=True) == receipt
    assert op.retain(params, bindings[-len(new):], root, receipt[op.PIN], verify=True, confirmed=True) == receipt
    assert base_path.read_bytes() == base_raw and current_path.read_bytes() == current_raw
    assert json.loads((root / op.INDEX).read_bytes()) == next_index
    assert json.loads((root / op.RESUME).read_bytes()) == report
    assert root in calls[-1]
    (root / op.RESUME).write_bytes((root / op.RESUME).read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.retain(params, bindings[-len(new):], root, receipt[op.PIN], verify=True, confirmed=True)


def test_resume_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-continuation-resume', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_continuation_status_before_partial_and_after_late_return(late_continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_status as status

    baseline, retained, new, *rest = late_continuation_material
    before = status.project(baseline, [], *rest)
    assert before['pending_supplement_count'] == 2
    assert before['retained_supplement_count'] == 0
    assert before['reconciled_source_membership_count'] == 0
    assert before['retained_arrival_order'] == []
    assert before['cumulative_append_sha256'] is None
    assert before['pending_supplement_byte_count'] == before['prepared_supplement_byte_count']
    assert all(row['state'] == status.STATES[0] for row in before['supplements'])
    middle = status.project(baseline, retained, *rest)
    assert middle['pending_supplement_count'] == 1
    assert middle['retained_supplement_count'] == 1
    assert middle['retained_arrival_order'] == [2]
    assert [row['state'] for row in middle['supplements']] == list(status.STATES)
    assert middle['supplements'][0]['retained_session'] is None
    assert middle['pending_source_membership_count'] == middle['current_unselected_source_membership_count']
    assert middle['unselected_memberships_outside_this_plan_count'] == 0
    after = status.project(baseline, retained + new, *rest)
    assert status.validate_report(baseline, retained + new, *rest, after, after[status.PIN]) == after
    assert after['pending_supplement_count'] == 0
    assert after['retained_arrival_order'] == [2, 1]
    assert after['remaining_session_capacity'] == middle['remaining_session_capacity'] - 1
    assert after['retained_supplement_byte_count'] == after['prepared_supplement_byte_count']
    assert after['all_prepared_supplements_have_retained_sessions']
    assert not after['transmission_verified']
    assert not after['question_answered']
    assert not after['coverage_modified']
    assert not after['external_distribution_authorized']


def test_status_rejects_foreign_or_duplicate_returns_and_stale_plan(late_continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_status as status

    baseline, retained, new, *rest = late_continuation_material
    for additions in ([baseline[0]], retained + retained):
        with pytest.raises(ValueError):
            status.project(baseline, additions, *rest)
    with pytest.raises(ValueError):
        status.project(baseline, retained, *rest[:-1], '0' * 64)
    value = status.project(baseline, retained, *rest)
    altered = deepcopy(value)
    altered['pending_supplement_count'] = 0
    reseal(altered, status.PIN)
    with pytest.raises(ValueError):
        status.validate_report(baseline, retained, *rest, altered, altered[status.PIN])


def test_status_private_output_and_path_separation(late_continuation_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_status as status
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_status_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    baseline, retained, new, *rest = late_continuation_material
    report = status.project(baseline, retained, *rest)
    base_path, current_path, spec_path = (tmp_path / name for name in ('baseline.json', 'current.json', 'spec.json'))
    args = (base_path, 'a' * 64, report['baseline_coverage_sha256'], spec_path, rest[-2], rest[-1])
    current = (current_path, 'b' * 64, report['current_coverage_sha256'])
    calls = []
    def material(*actual, current=None, extras=()):
        assert actual == args and current is not None
        operator._separate([base_path, current_path, spec_path, *map(type(tmp_path), extras)])
        calls.append(tuple(extras))
        return report
    monkeypatch.setattr(op, '_material', material)
    assert op.preview(*args, current=current, confirmed=True) == report
    target = tmp_path / 'status.json'
    assert op.retain(*args, current=current, target=target, expected=report[status.PIN], confirmed=True) == report
    assert op.retain(*args, current=current, target=target, expected=report[status.PIN], verify=True,
                     confirmed=True) == report
    assert target in calls[-1]
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        op.retain(*args, current=current, target=current_path, expected=report[status.PIN], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.retain(*args, current=current, target=target, expected=report[status.PIN], verify=True, confirmed=True)


def test_status_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-continuation-status', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def parallel_plans(late_continuation_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation

    baseline, retained, new, requested, requested_pin, material, _, _, _ = late_continuation_material
    report = coverage.project(baseline)
    args = (report, report[coverage.PIN], requested, requested_pin, material)
    inventory = continuation.inventory(*args)
    plans = []
    for packet in inventory['packets']:
        rows = packet['unselected_memberships']
        if not rows:
            continue
        selected = [(row['item_id'], row['source_reference_sha256'], row['previous_membership_row_sha256'])
                    for row in rows]
        specification = continuation.specification(*args, selected, 'category_only', 65536, 65536)
        pin = continuation.digest(specification)
        plan, _ = continuation.project(*args, specification, pin)
        plans.append({'specification': specification, 'specification_bytes_sha256': pin,
                      'continuation_sha256': plan[continuation.PIN]})
    assert len(plans) == 2
    return baseline, retained, new, requested, requested_pin, material, plans


def test_parallel_plans_reserve_disjoint_memberships_and_reconcile_interleaved_returns(parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    baseline, retained, new, *rest = parallel_plans
    initial = portfolio.project(baseline, [], *rest)
    assert initial['plan_count'] == 2
    assert initial['prepared_supplement_count'] == 2
    assert initial['retained_supplement_count'] == 0
    assert initial['pending_supplement_count'] == 2
    assert initial['pending_source_membership_count'] == initial['prepared_source_membership_count']
    assert initial['exact_reservations_disjoint']
    middle = portfolio.project(baseline, retained, *rest)
    assert middle['pending_supplement_count'] == 1
    assert middle['retained_supplement_count'] == 1
    assert middle['retained_arrival_order'][0]['plan_ordinal'] == 2
    assert middle['plans'][0]['pending_supplement_count'] == 1
    assert middle['plans'][1]['retained_supplement_count'] == 1
    transition, complete, combined = portfolio.transition(*parallel_plans)
    assert portfolio.validate_report(baseline, retained + new, *rest,
                                     complete, complete[portfolio.PIN]) == complete
    assert transition['previous_portfolio_sha256'] == middle[portfolio.PIN]
    assert transition['current_portfolio_sha256'] == complete[portfolio.PIN]
    assert transition['new_session_count'] == 1
    assert transition['newly_retained_sessions'][0]['plan_ordinal'] == 1
    assert transition['previous_session_prefix_preserved']
    assert complete['pending_supplement_count'] == 0
    assert complete['pending_source_membership_count'] == 0
    assert complete['current_unselected_source_membership_count'] == 0
    assert complete['retained_source_membership_count'] == initial['prepared_source_membership_count']
    assert complete['all_prepared_supplements_have_retained_sessions']
    assert [row['plan_ordinal'] for row in complete['retained_arrival_order']] == [2, 1]
    assert combined['sessions'][:len(baseline) + len(retained)] == coverage.project(baseline + retained)['sessions']
    assert not complete['reservation_is_source_access_grant']
    assert not complete['transmission_verified']
    assert not complete['question_answered']
    assert not complete['external_distribution_authorized']
    assert b'Human inspects newly supplied' not in portfolio.canonical(complete)


def test_portfolio_refuses_overlapping_distinct_plans_and_foreign_returns(parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    for entries in ([], plans[:1], [plans[0], plans[0]], [plans[0]] * (portfolio.MAX_PLANS + 1)):
        with pytest.raises(ValueError):
            portfolio.project(baseline, [], requested, requested_pin, material, entries)
    prior = coverage.project(baseline)
    spec = deepcopy(plans[0]['specification'])
    spec['max_supplement_bytes'] = 65537
    spec['max_total_supplement_bytes'] = 65537
    pin = continuation.digest(spec)
    plan, _ = continuation.project(prior, prior[coverage.PIN], requested, requested_pin, material, spec, pin)
    conflicting = {'specification': spec, 'specification_bytes_sha256': pin, 'continuation_sha256': plan[continuation.PIN]}
    assert conflicting['continuation_sha256'] != plans[0]['continuation_sha256']
    with pytest.raises(ValueError, match='overlap'):
        portfolio.project(baseline, [], requested, requested_pin, material, [plans[0], conflicting])
    altered = deepcopy(plans)
    altered[0]['continuation_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        portfolio.project(baseline, retained, requested, requested_pin, material, altered)
    for entries in ([baseline[0]], retained + retained):
        with pytest.raises(ValueError):
            portfolio.project(baseline, entries, requested, requested_pin, material, plans)
    value = portfolio.project(baseline, retained, requested, requested_pin, material, plans)
    bad = deepcopy(value)
    bad['pending_source_membership_count'] = 999
    reseal(bad, portfolio.PIN)
    with pytest.raises(ValueError):
        portfolio.validate_report(baseline, retained, requested, requested_pin, material, plans, bad, bad[portfolio.PIN])


def test_portfolio_pending_payload_uses_original_schema_and_refuses_reconciled(parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    before, current = coverage.project(baseline), coverage.project(baseline + retained)
    report, products = portfolio._project(baseline, retained, requested, requested_pin, material, plans,
                                          baseline=before, current=current, include_products=True)
    spec, payload, row = portfolio._pending(report, products, 1, 1)
    assert payload[supplement.PIN] == row['supplement_sha256']
    assert payload['selection_sha256'] == portfolio.digest(spec)
    packet = next(packet for packet in material[-1] if packet[evidence.PIN] == payload['packet_sha256'])
    assert supplement.validate_packet(packet, packet[evidence.PIN], payload, payload[supplement.PIN]) == payload
    for member in spec['selected_references']:
        assert member['original_item_id'].encode() not in portfolio.canonical(payload)
        assert member['source_reference_sha256'].encode() not in portfolio.canonical(payload)
    with pytest.raises(ValueError):
        portfolio._pending(report, products, 2, 1)
    for plan_ordinal, supplement_ordinal in ((0, 1), (3, 1), (1, 0), (1, 2)):
        with pytest.raises(ValueError):
            portfolio._pending(report, products, plan_ordinal, supplement_ordinal)


@pytest.fixture
def portfolio_bindings(parallel_plans, tmp_path):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_append_operator as appendop

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    common = {key: str(tmp_path / ('common-' + key)) for key in session.PATHS}
    bindings = []
    for ordinal, entry in enumerate(baseline + retained + new, 1):
        args = entry['context']
        value, expected, _, _, selection, selection_pin, declared, declaration_pin, reasons = args
        paths = dict(common)
        for key in ('supplement_specification', 'supplement', 'clarification_response'):
            paths[key] = str(tmp_path / (key + '-' + str(ordinal) + '.json'))
        pins = {key: sha256(key.encode()).hexdigest() for key in session.PINS}
        pins.update(clarification_intake_sha256=expected, supplement_specification_bytes_sha256=selection_pin,
                    supplement_sha256=value['supplement_sha256'], clarification_response_sha256=value['response_sha256'],
                    question_drilldown_sha256=requested_pin, packet_sha256=value['packet_sha256'])
        descriptor = {'format': session.SPEC, 'paths': paths, 'pins': pins}
        session_path, session_pin = save(tmp_path / ('portfolio-session-' + str(ordinal) + '.json'), descriptor)
        declaration_path, declaration_pin = save(tmp_path / ('portfolio-declaration-' + str(ordinal) + '.json'), declared)
        reason_path, reason_pin = save(tmp_path / ('portfolio-reasons-' + str(ordinal) + '.json'), {'ordinal': ordinal})
        trace_path, trace_pin = save(tmp_path / ('portfolio-trace-' + str(ordinal) + '.json'), entry['trace_specification'])
        reviewed = review.project(value, expected, declared, declaration_pin, reasons)
        bindings.append((session_path, session_pin, declaration_path, declaration_pin, reason_path, reason_pin,
                         reviewed[review.PIN], trace_path, trace_pin, entry['trace_sha256']))
    base_index = coverageop.specification(bindings[:len(baseline)])
    current_index = appendop._combined_index(base_index, bindings[len(baseline):-len(new)])
    base_path, base_index_pin = save(tmp_path / 'portfolio-baseline.json', base_index)
    current_path, current_index_pin = save(tmp_path / 'portfolio-current.json', current_index)
    plan_bindings = []
    for ordinal, entry in enumerate(plans, 1):
        path, pin = save(tmp_path / ('portfolio-plan-' + str(ordinal) + '.json'), entry['specification'])
        plan_bindings.append((path, pin, entry['continuation_sha256']))
    base_report, current_report = coverage.project(baseline), coverage.project(baseline + retained)
    return ((base_path, base_index_pin, base_report[coverage.PIN], plan_bindings),
            (current_path, current_index_pin, current_report[coverage.PIN]),
            bindings[-len(new):], base_index, current_index)


def test_portfolio_operator_reproduces_exact_prefix_and_pending_export_paths(parallel_plans, portfolio_bindings, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as supplementop

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    args, current, new_bindings, base_index, current_index = portfolio_bindings
    calls = []
    def reproduce(index, expected, extras=(), *, include_sources=False):
        assert include_sources and coverageop.digest(index) == expected
        rows, paths = coverageop._index(index, expected)
        coverageop._descriptors(rows, paths, extras)
        count = len(index['sessions'])
        actual = (baseline + retained + new)[:count]
        calls.append(tuple(extras))
        return coverage.project(actual), actual
    monkeypatch.setattr(coverageop, '_project', reproduce)
    def batch_context(question_args, question_pin, extras=()):
        assert question_pin == requested_pin
        calls.append(tuple(extras))
        return material, requested
    monkeypatch.setattr(supplementop, '_batch_context', batch_context)
    base_raw, current_raw = args[0].read_bytes(), current[0].read_bytes()
    report = op.preview(*args, current=current, confirmed=True)
    expected_report = portfolio.project(baseline, retained, requested, requested_pin, material, plans)
    assert report == expected_report
    selection, payload, row = op.pending_preview(args, report[portfolio.PIN], 1, 1, current=current, confirmed=True)
    payload_path = tmp_path / 'pending-supplement.json'
    selection_path = tmp_path / 'pending-private-selection.json'
    assert op.pending_retain(args, report[portfolio.PIN], 1, 1, current=current, target=payload_path,
                             expected=payload[supplement.PIN], confirmed=True) == payload
    assert op.pending_retain(args, report[portfolio.PIN], 1, 1, current=current, target=selection_path,
                             expected=portfolio.digest(selection), private_selection=True, confirmed=True) == selection
    assert op.pending_retain(args, report[portfolio.PIN], 1, 1, current=current, target=payload_path,
                             expected=payload[supplement.PIN], verify=True, confirmed=True) == payload
    with pytest.raises(ValueError):
        op.pending_preview(args, report[portfolio.PIN], 2, 1, current=current, confirmed=True)
    with pytest.raises(ValueError):
        op.pending_preview(args, '0' * 64, 1, 1, current=current, confirmed=True)
    with pytest.raises(ValueError):
        op.pending_retain(args, report[portfolio.PIN], 1, 1, current=current, target=args[0],
                          expected=payload[supplement.PIN], confirmed=True)
    receipt = op.append_preview(args, new_bindings, report[portfolio.PIN], current=current, confirmed=True)
    root = tmp_path / 'portfolio-append-package'
    assert op.append_retain(args, new_bindings, report[portfolio.PIN], current=current, target=root,
                            expected=receipt[op.PIN], confirmed=True) == receipt
    assert op.append_retain(args, new_bindings, report[portfolio.PIN], current=current, target=root,
                            expected=receipt[op.PIN], verify=True, confirmed=True) == receipt
    assert args[0].read_bytes() == base_raw and current[0].read_bytes() == current_raw
    assert set(path.name for path in root.iterdir()) == set(op.LIMITS)
    next_index = json.loads((root / op.INDEX).read_bytes())
    assert next_index['sessions'][:len(current_index['sessions'])] == current_index['sessions']
    assert receipt['remaining_pending_supplement_count'] == 0
    assert any(root in call and current[0] in call for call in calls)
    (root / op.TRANSITION).write_bytes((root / op.TRANSITION).read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.append_retain(args, new_bindings, report[portfolio.PIN], current=current, target=root,
                         expected=receipt[op.PIN], verify=True, confirmed=True)


def test_portfolio_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-continuation-portfolio', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_portfolio_dashboard_exact_csv_and_static_html_for_each_state(parallel_plans):
    import csv
    from io import StringIO
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_render as dashboard

    baseline, retained, new, *rest = parallel_plans
    for additions in ([], retained, retained + new):
        report = portfolio.project(baseline, additions, *rest)
        files, receipt = dashboard.project(report, dashboard.MAX_PACKAGE_BYTES)
        assert set(files) == set(dashboard.LIMITS)
        assert files[dashboard.JSON] == dashboard.canonical(report)
        assert receipt['portfolio_sha256'] == report[portfolio.PIN]
        assert receipt['pending_supplement_count'] == report['pending_supplement_count']
        assert receipt['payload_byte_count'] == sum(len(raw) for name, raw in files.items() if name != dashboard.RECEIPT)
        for row in receipt['files']:
            assert row['bytes_sha256'] == sha256(files[row['name']]).hexdigest()
            assert row['byte_count'] == len(files[row['name']])
        supplements = list(csv.DictReader(StringIO(files[dashboard.SUPPLEMENTS].decode('ascii'))))
        memberships = list(csv.DictReader(StringIO(files[dashboard.MEMBERSHIPS].decode('ascii'))))
        arrivals = list(csv.DictReader(StringIO(files[dashboard.ARRIVALS].decode('ascii'))))
        assert len(supplements) == report['prepared_supplement_count']
        assert len(memberships) == report['prepared_source_membership_count']
        assert len(arrivals) == report['retained_supplement_count']
        assert sum(not row['retained_session_ordinal'] for row in supplements) == report['pending_supplement_count']
        assert sum(not row['retained_session_ordinal'] for row in memberships) == report['pending_source_membership_count']
        assert [int(row['plan_ordinal']) for row in arrivals] == [row['plan_ordinal'] for row in report['retained_arrival_order']]
        assert all(row['cited_in_retained_session'] in ('true', 'false') for row in memberships)
        assert not receipt['network_requested']
        assert not receipt['external_distribution_authorized']
        assert b'Human inspects newly supplied' not in b''.join(files.values())
        assert b'New retained source requires inspection.' not in b''.join(files.values())
        parser = ScriptInspector()
        parser.feed(files[dashboard.HTML].decode('utf-8'))
        assert not parser.scripts
        assert "script-src 'none'" in parser.policy
        assert "connect-src 'none'" in parser.policy
        assert not any(tag in ('img', 'script', 'iframe', 'form', 'object') for tag, _ in parser.tags)
        assert all(not any(key.startswith('on') for key in attrs) for _, attrs in parser.tags)
        ids = [attrs['id'] for _, attrs in parser.tags if 'id' in attrs]
        hrefs = [attrs['href'] for _, attrs in parser.tags if 'href' in attrs]
        assert len(ids) == len(set(ids))
        assert hrefs and all(href.startswith('#') and href[1:] in ids for href in hrefs)


def test_portfolio_dashboard_refuses_resealed_inconsistent_rows_and_formula_text(parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_render as dashboard

    baseline, retained, new, *rest = parallel_plans
    report = portfolio.project(baseline, retained, *rest)
    for mutation in (
        lambda x: x.update(question_answered=True),
        lambda x: x.update(pending_supplement_count=99),
        lambda x: x['plans'][0]['supplements'][0].update(supplement_sha256='=HYPERLINK("https://example.invalid")'),
        lambda x: x['plans'][0]['supplements'][0].update(supplement_byte_count=-1),
        lambda x: x['plans'][0]['supplements'][0].update(state='<script>alert(1)</script>'),
        lambda x: x['reserved_memberships'][0].update(item_id='@SUM(1,2)'),
        lambda x: x['reserved_memberships'].append(deepcopy(x['reserved_memberships'][0])),
        lambda x: x['retained_arrival_order'][0].update(combined_session_ordinal=99),
        lambda x: x['retained_arrival_order'][0].update(response_sha256='+1+2'),
    ):
        altered = deepcopy(report)
        mutation(altered)
        reseal(altered, portfolio.PIN)
        with pytest.raises(ValueError):
            dashboard.project(altered, dashboard.MAX_PACKAGE_BYTES)
    for maximum in (dashboard.MIN_PACKAGE_BYTES - 1, dashboard.MAX_PACKAGE_BYTES + 1):
        with pytest.raises(ValueError):
            dashboard.project(report, maximum)
    for value in ('=1+2', '+cmd', '-2', '@SUM(1,2)', '<script>'):
        with pytest.raises(ValueError):
            dashboard._csv(('value',), [{'value': value}])


def test_portfolio_dashboard_package_exact_private_reproduction(parallel_plans, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_render as dashboard
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    baseline, retained, new, *rest = parallel_plans
    report = portfolio.project(baseline, retained, *rest)
    baseline_path = tmp_path / 'baseline-index.json'
    current_path = tmp_path / 'current-index.json'
    params = (baseline_path, 'a' * 64, report['baseline_coverage_sha256'], [])
    current = (current_path, 'b' * 64, report['current_coverage_sha256'])
    calls = []
    def material(*args, current=None, extras=(), **kwargs):
        assert args == params
        operator._separate([baseline_path, current_path, *map(type(tmp_path), extras)])
        calls.append(tuple(extras))
        return None, None, report, None
    monkeypatch.setattr(op, '_material', material)
    receipt = op.dashboard_preview(*params, current=current, maximum=dashboard.MAX_PACKAGE_BYTES, confirmed=True)
    root = tmp_path / 'portfolio-dashboard'
    assert op.dashboard_retain(*params, current=current, maximum=dashboard.MAX_PACKAGE_BYTES, target=root,
                               expected=receipt[dashboard.PIN], confirmed=True) == receipt
    assert op.dashboard_retain(*params, current=current, maximum=dashboard.MAX_PACKAGE_BYTES, target=root,
                               expected=receipt[dashboard.PIN], verify=True, confirmed=True) == receipt
    assert len(calls) == 3 and root in calls[-1]
    assert set(path.name for path in root.iterdir()) == set(dashboard.LIMITS)
    assert str(tmp_path).encode() not in (root / dashboard.HTML).read_bytes()
    with pytest.raises(ValueError):
        op.dashboard_retain(*params, current=current, maximum=dashboard.MAX_PACKAGE_BYTES, target=root,
                            expected='0' * 64, verify=True, confirmed=True)
    (root / dashboard.MEMBERSHIPS).write_bytes((root / dashboard.MEMBERSHIPS).read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.dashboard_retain(*params, current=current, maximum=dashboard.MAX_PACKAGE_BYTES, target=root,
                            expected=receipt[dashboard.PIN], verify=True, confirmed=True)


@pytest.fixture
def portable_handoff_material(parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    base = coverage.project(baseline)
    report, products = portfolio._project(baseline, [], requested, requested_pin, material, plans,
                                          baseline=base, current=base, include_products=True)
    packets = {packet[evidence.PIN]: packet for packet in material[-1]}
    choices = [(plan['plan_ordinal'], row['continuation_ordinal'], row['supplement_sha256'])
               for plan in report['plans'] for row in plan['supplements']]
    return report, products, packets, choices


def _portable_pairs(material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    report, products, packets, choices = material
    pairs = []
    for plan_ordinal, supplement_ordinal, _ in choices:
        _, extra, prepared = portfolio._pending(report, products, plan_ordinal, supplement_ordinal)
        pairs.append((packets[prepared['packet_sha256']], extra))
    return pairs


@pytest.mark.parametrize('context_mode', ['existing_context', 'include_original_packets'])
def test_portable_pending_handoff_excludes_private_portfolio_and_source_mapping(portable_handoff_material, context_mode):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff

    report, products, packets, choices = portable_handoff_material
    pairs = _portable_pairs(portable_handoff_material)
    files, manifest = handoff.from_portfolio(report, products, packets, choices, context_mode,
                                             'category_only', handoff.MAX_BYTES)
    assert handoff.validate(manifest, manifest[handoff.PIN], files, pairs) == manifest
    assert manifest['job_count'] == len(choices) == 2
    assert manifest['distinct_packet_count'] == 2
    assert manifest['original_packet_context_required'] == (context_mode == 'existing_context')
    assert set(files) == set(handoff.expected_names(manifest, manifest[handoff.PIN]))
    assert manifest['payload_byte_count'] == sum(len(raw) for name, raw in files.items() if name != handoff.MANIFEST)
    assert manifest['original_packet_bytes_included'] == (
        sum(row['packet_byte_count'] for row in manifest['packets']) if context_mode == 'include_original_packets' else 0)
    for entry in manifest['files']:
        assert entry['bytes_sha256'] == sha256(files[entry['name']]).hexdigest()
    for row in report['reserved_memberships']:
        raw = b''.join(files.values())
        assert row['item_id'].encode() not in raw
        assert row['source_reference_sha256'].encode() not in raw
    for plan in report['plans']:
        assert plan['continuation_sha256'].encode() not in b''.join(files.values())
    assert all(not manifest[key] for key in handoff.FALSE_FIELDS)
    assert not manifest['private_portfolio_included']
    assert not manifest['external_distribution_authorized']


def test_handoff_deduplicates_same_packet_and_refuses_duplicate_supplement(selected):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff

    packet, source, mapping, pairs, requested = selected
    packet_pin, source_pin = packet[evidence.PIN], source[index.PIN]
    extras = []
    for chosen in (pairs[:1], pairs):
        spec = supplement.specification(packet, packet_pin, source, source_pin, mapping,
                                        'category_only', chosen, 65536)
        extras.append(supplement.project(packet, packet_pin, source, source_pin, mapping,
                                         spec, supplement.digest(spec)))
    files, report = handoff.assemble([(packet, extra) for extra in extras], 'include_original_packets',
                                     'category_only', handoff.MAX_BYTES)
    assert report['distinct_packet_count'] == 1
    assert report['job_count'] == 2
    assert report['original_packet_bytes_not_repeated'] == len(handoff.canonical(packet))
    assert report['original_packet_bytes_included'] == len(handoff.canonical(packet))
    assert [row['packet_ordinal'] for row in report['jobs']] == [1, 1]
    assert [name for name in files if name.startswith('packet-')] == ['packet-01.json']
    with pytest.raises(ValueError):
        handoff.assemble([(packet, extras[0]), (packet, extras[0])], 'include_original_packets',
                         'category_only', handoff.MAX_BYTES)


def test_handoff_rejects_stale_unordered_selection_and_resealed_path_injection(portable_handoff_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff

    report, products, packets, choices = portable_handoff_material
    for invalid in ([], choices + choices, list(reversed(choices)),
                    [(choices[0][0], choices[0][1], '0' * 64)]):
        with pytest.raises(ValueError):
            handoff.from_portfolio(report, products, packets, invalid, 'existing_context',
                                   'category_only', handoff.MAX_BYTES)
    files, manifest = handoff.from_portfolio(report, products, packets, choices, 'include_original_packets',
                                             'category_only', handoff.MAX_BYTES)
    for mutation in (
        lambda x: x['jobs'][0].update(supplement_name='../private.json'),
        lambda x: x['packets'][0].update(packet_name='/tmp/secret.json'),
        lambda x: x['files'][0].update(name='../elsewhere'),
        lambda x: x.update(provider_invoked=True),
        lambda x: x.update(payload_byte_count=0),
    ):
        altered = deepcopy(manifest)
        mutation(altered)
        reseal(altered, handoff.PIN)
        with pytest.raises(ValueError):
            handoff.expected_names(altered, altered[handoff.PIN])
    with pytest.raises(ValueError):
        handoff.from_portfolio(report, products, packets, choices, 'existing_context',
                               'category_only', handoff.MIN_BYTES - 1)
    bad_files = dict(files)
    bad_files[handoff.INSTRUCTIONS] += b'Unexpected instructions.'
    with pytest.raises(ValueError):
        handoff.validate(manifest, manifest[handoff.PIN], bad_files, _portable_pairs(portable_handoff_material))


def test_handoff_refuses_reconciled_portfolio_job(parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    base, current = coverage.project(baseline), coverage.project(baseline + retained)
    report, products = portfolio._project(baseline, retained, requested, requested_pin, material, plans,
                                          baseline=base, current=current, include_products=True)
    packets = {packet[evidence.PIN]: packet for packet in material[-1]}
    row = report['plans'][1]['supplements'][0]
    assert row['state'] == portfolio.STATES[1]
    with pytest.raises(ValueError):
        handoff.from_portfolio(report, products, packets, [(2, 1, row['supplement_sha256'])],
                               'existing_context', 'category_only', handoff.MAX_BYTES)


@pytest.mark.parametrize('context_mode', ['existing_context', 'include_original_packets'])
def test_portable_recipient_inspection_and_partial_return_round_trip(portable_handoff_material, tmp_path, monkeypatch, context_mode):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns_operator as returnsop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop

    report, products, packets, choices = portable_handoff_material
    calls = []
    def material(*args, current=None, extras=(), handoff_material=False):
        assert handoff_material
        calls.append(tuple(extras))
        return report, products, packets
    monkeypatch.setattr(portfolioop, '_material', material)
    params = ((), report[portfolio.PIN], choices, context_mode, 'category_only', handoff.MAX_BYTES)
    manifest = handoffop.preview(*params, confirmed=True)
    root = tmp_path / 'portable-handoff'
    assert handoffop.retain(*params, target=root, expected=manifest[handoff.PIN], confirmed=True) == manifest
    assert handoffop.retain(*params, target=root, expected=manifest[handoff.PIN],
                            verify=True, confirmed=True) == manifest
    assert root in calls[-1]
    packet_bindings = []
    if context_mode == 'existing_context':
        with pytest.raises(ValueError):
            handoffop.inspect(root, manifest[handoff.PIN], confirmed=True)
        for row in manifest['packets']:
            path, _ = save(tmp_path / ('original-' + str(row['packet_ordinal']) + '.json'),
                           packets[row['packet_sha256']])
            packet_bindings.append((path, row['packet_sha256']))
        with pytest.raises(ValueError):
            handoffop.inspect(root, manifest[handoff.PIN], list(reversed(packet_bindings)), confirmed=True)
    assert handoffop.inspect(root, manifest[handoff.PIN], packet_bindings, confirmed=True) == manifest
    pair = _portable_pairs(portable_handoff_material)[1]
    packet, extra = pair
    declared = response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN])
    declared['items'][0].update(state='clarification_proposed', claims=[{
        'kind': 'identify_missing_evidence', 'text': 'Retained declaration needs human inspection.',
        'evidence_refs': [{'kind': 'incremental_supplement',
                           'evidence_ref': extra['items'][0]['observations'][0]['supplement_evidence_ref']}]}])
    raw = json.dumps(declared, indent=2).encode('utf-8')
    path = tmp_path / 'returned-job-2.json'
    path.write_bytes(raw)
    path.chmod(0o600)
    bindings = [(2, path, sha256(raw).hexdigest())]
    args = (root, manifest[handoff.PIN], packet_bindings, bindings, returns.MAX_BYTES)
    receipt = returnsop.preview(*args, confirmed=True)
    assert receipt['retained_return_count'] == 1
    assert receipt['missing_return_count'] == 1
    assert receipt['jobs'][0]['state'] == returns.STATES[0]
    assert receipt['jobs'][1]['state'] == returns.STATES[1]
    assert receipt['claim_count'] == 1
    assert receipt['citation_count'] == 1
    assert not receipt['human_review_completed']
    assert not receipt['coverage_reconciled']
    target = tmp_path / 'private-returns'
    assert returnsop.retain(*args, target=target, expected=receipt[returns.PIN], confirmed=True) == receipt
    assert returnsop.retain(*args, target=target, expected=receipt[returns.PIN],
                             verify=True, confirmed=True) == receipt
    assert (target / 'raw-response-02.json').read_bytes() == raw
    returned = json.loads((target / 'response-02.json').read_bytes())
    assert response.validate_report(packet, packet[evidence.PIN], extra, extra[supplement.PIN],
                                    returned, receipt['jobs'][1]['response_sha256']) == returned
    assert (target / 'declaration-02.json').read_bytes() == response.canonical(declared)
    assert not (target / 'response-01.json').exists()
    assert path.read_bytes() == raw
    # The archive is independently reproducible even after the original
    # raw input has been removed. A later lower-ordinal job can be retained
    # without rewriting the previous archive or any previous job bytes.
    assert returnsop.inspect(root, manifest[handoff.PIN], packet_bindings, target,
                             receipt[returns.PIN], confirmed=True) == receipt
    old_files = {file.name: file.read_bytes() for file in target.iterdir()}
    packet1, extra1 = _portable_pairs(portable_handoff_material)[0]
    declared1 = response.template(packet1, packet1[evidence.PIN], extra1, extra1[supplement.PIN])
    raw1 = response.canonical(declared1)
    path1 = tmp_path / 'late-job-1.json'
    path1.write_bytes(raw1)
    path1.chmod(0o600)
    new = [(1, path1, sha256(raw1).hexdigest())]
    resume_args = (root, manifest[handoff.PIN], packet_bindings, target, receipt[returns.PIN],
                   new, returns.MAX_BYTES)
    next_receipt = returnsop.resume_preview(*resume_args, confirmed=True)
    assert next_receipt['retained_return_count'] == 2
    assert next_receipt['missing_return_count'] == 0
    assert next_receipt['jobs'][1] == receipt['jobs'][1]
    assert not next_receipt['human_review_completed']
    next_root = tmp_path / 'resumed-private-returns'
    assert returnsop.resume_retain(*resume_args, target=next_root, expected=next_receipt[returns.PIN],
                                    confirmed=True) == next_receipt
    assert returnsop.resume_retain(*resume_args, target=next_root, expected=next_receipt[returns.PIN],
                                    verify=True, confirmed=True) == next_receipt
    assert returnsop.inspect(root, manifest[handoff.PIN], packet_bindings, next_root,
                             next_receipt[returns.PIN], confirmed=True) == next_receipt
    assert {file.name: file.read_bytes() for file in target.iterdir()} == old_files
    assert all((next_root / name).read_bytes() == content
               for name, content in old_files.items() if name != returns.RECEIPT)
    with pytest.raises(ValueError):
        returnsop.resume_preview(root, manifest[handoff.PIN], packet_bindings, target, receipt[returns.PIN],
                                 bindings, returns.MAX_BYTES, confirmed=True)
    with pytest.raises(ValueError):
        returnsop.resume_retain(*resume_args, target=target, expected=next_receipt[returns.PIN],
                                verify=True, confirmed=True)
    # Archived input paths need not survive the archive's creation.
    path.rename(tmp_path / 'old-input-moved.json')
    assert returnsop.inspect(root, manifest[handoff.PIN], packet_bindings, target,
                             receipt[returns.PIN], confirmed=True) == receipt
    (tmp_path / 'old-input-moved.json').rename(path)
    with pytest.raises(ValueError):
        returnsop.preview(root, manifest[handoff.PIN], packet_bindings,
                          [(1, path, sha256(raw).hexdigest())], returns.MAX_BYTES, confirmed=True)
    with pytest.raises(ValueError):
        returnsop.retain(*args, target=root, expected=receipt[returns.PIN], verify=True, confirmed=True)
    (target / 'response-02.json').write_bytes((target / 'response-02.json').read_bytes() + b' ')
    with pytest.raises(ValueError):
        returnsop.retain(*args, target=target, expected=receipt[returns.PIN],
                         verify=True, confirmed=True)
    (root / handoff.INSTRUCTIONS).write_bytes(handoff.GUIDE + b'Unexpected instructions.')
    with pytest.raises(ValueError):
        handoffop.inspect(root, manifest[handoff.PIN], packet_bindings, confirmed=True)


def test_return_import_refuses_duplicate_keys_wrong_bytes_and_unordered_jobs(portable_handoff_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns

    pairs = _portable_pairs(portable_handoff_material)
    _, manifest = handoff.assemble(pairs, 'existing_context', 'category_only', handoff.MAX_BYTES)
    raw = [response.canonical(response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN]))
           for packet, extra in pairs]
    rows = [(i, body, sha256(body).hexdigest()) for i, body in enumerate(raw, 1)]
    for invalid in ([], rows + rows, list(reversed(rows)), [(1, raw[0], '0' * 64)],
                    [(1, raw[1], sha256(raw[1]).hexdigest())]):
        with pytest.raises(ValueError):
            returns.project(manifest, manifest[handoff.PIN], pairs, invalid, returns.MAX_BYTES)
    duplicate = b'{"format":"unexpected",' + raw[0][1:]
    with pytest.raises(ValueError):
        returns.project(manifest, manifest[handoff.PIN], pairs,
                        [(1, duplicate, sha256(duplicate).hexdigest())], returns.MAX_BYTES)
    files, limits, receipt = returns.project(manifest, manifest[handoff.PIN], pairs, rows, returns.MAX_BYTES)
    assert returns.validate(manifest, manifest[handoff.PIN], pairs, rows, returns.MAX_BYTES,
                            receipt, receipt[returns.PIN]) == (files, limits)
    assert receipt['all_jobs_have_retained_returns']
    assert receipt['missing_return_count'] == 0
    assert receipt['response_state_counts']['not_reviewed'] == receipt['original_supplemented_item_occurrence_count']
    assert not receipt['question_answered']


@pytest.mark.parametrize('route', ['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff',
                                   'customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-returns'])
def test_portable_handoff_dispatcher_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_retained_return_roster_refuses_forged_artifact_paths_and_archive_replacement(portable_handoff_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns

    pairs = _portable_pairs(portable_handoff_material)
    _, manifest = handoff.assemble(pairs, 'existing_context', 'category_only', handoff.MAX_BYTES)
    raw = [response.canonical(response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN]))
           for packet, extra in pairs]
    rows = [(i, body, sha256(body).hexdigest()) for i, body in enumerate(raw, 1)]
    files, limits, receipt = returns.project(manifest, manifest[handoff.PIN], pairs, rows[1:], returns.MAX_BYTES)
    roster, checked = returns.retained_roster(manifest, manifest[handoff.PIN], receipt, receipt[returns.PIN])
    assert roster == [(2, rows[1][2])] and checked == limits
    for mutation in (
        lambda x: x['jobs'][1]['files'][0].update(name='../secret.json'),
        lambda x: x['jobs'][1]['files'][1].update(bytes_sha256='0' * 64),
        lambda x: x['jobs'][0].update(response_sha256='1' * 64),
        lambda x: x.update(human_review_completed=True),
        lambda x: x.update(missing_return_count=0),
    ):
        altered = deepcopy(receipt)
        mutation(altered)
        reseal(altered, returns.PIN)
        with pytest.raises(ValueError):
            returns.retained_roster(manifest, manifest[handoff.PIN], altered, altered[returns.PIN])
    modified = dict(files)
    modified['response-02.json'] += b' '
    with pytest.raises(ValueError):
        returns.resume(manifest, manifest[handoff.PIN], pairs, receipt, receipt[returns.PIN],
                       modified, rows[:1], returns.MAX_BYTES)
    with pytest.raises(ValueError):
        returns.resume(manifest, manifest[handoff.PIN], pairs, receipt, receipt[returns.PIN],
                       files, rows[1:], returns.MAX_BYTES)
    combined_files, combined_limits, combined = returns.resume(
        manifest, manifest[handoff.PIN], pairs, receipt, receipt[returns.PIN], files, rows[:1], returns.MAX_BYTES)
    assert combined['jobs'][1] == receipt['jobs'][1]
    assert combined['all_jobs_have_retained_returns']
    assert returns.retained_roster(manifest, manifest[handoff.PIN], combined, combined[returns.PIN])[1] == combined_limits
    assert all(combined_files[name] == raw for name, raw in files.items() if name != returns.RECEIPT)


@pytest.fixture
def handoff_review_queue_material(parallel_plans, portable_handoff_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    report, products, packets, choices = portable_handoff_material
    pairs = _portable_pairs(portable_handoff_material)
    files, manifest = handoff.assemble(pairs, 'include_original_packets', 'category_only', handoff.MAX_BYTES)
    bindings = []
    for ordinal, (packet, extra) in enumerate(pairs, 1):
        declaration = response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN])
        # Exact same declaration as the independently retained fixture session.
        declaration['items'][0].update(state='clarification_proposed', claims=[{
            'kind': 'identify_missing_evidence', 'text': 'New retained source requires inspection.',
            'evidence_refs': [{'kind': 'incremental_supplement',
                               'evidence_ref': observation['supplement_evidence_ref']}
                              for observation in extra['items'][0]['observations']]}])
        raw = json.dumps(declaration, indent=2).encode('utf-8')
        bindings.append((ordinal, raw, sha256(raw).hexdigest()))
    archived, limits, receipt = returns.project(manifest, manifest[handoff.PIN], pairs, bindings, returns.MAX_BYTES)
    args = (report, report['advisory_customer_pilot_clarification_continuation_portfolio_sha256'],
            products, packets, material, requested, manifest, manifest[handoff.PIN],
            pairs, receipt, receipt[returns.PIN], archived)
    return args, files, bindings


def test_handoff_review_queue_exact_ready_rows_and_fresh_declarations(handoff_review_queue_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue

    args, _, _ = handoff_review_queue_material
    result, payloads = queue._context(*args)
    assert queue.validate_report(args, result, result[queue.PIN]) == result
    assert result['original_job_count'] == 2
    assert result['ready_for_human_review_count'] == 2
    assert result['ready_claim_count'] == 2
    assert result['ready_citation_count'] == sum(row['citation_count'] for row in result['jobs'])
    assert set(payloads) == {1, 2}
    assert not result['human_review_automatically_performed']
    assert not result['coverage_modified']
    assert not result['question_answered']
    assert not result['external_distribution_authorized']
    assert b'New retained source requires inspection.' not in queue.canonical(result)
    choices = [(row['job_ordinal'], queue.digest(row), 'handoff-review-' + str(row['job_ordinal']),
                'coordinator', '2026-01-11') for row in result['jobs']]
    spec = queue.selection(result, result[queue.PIN], choices)
    assert queue.validate_selection(result, result[queue.PIN], spec, queue.digest(spec)) == spec
    prepared = queue.templates(result, result[queue.PIN], payloads, spec, queue.digest(spec))
    for ordinal, selection, extra, returned, value, blank in prepared:
        assert blank['clarification_intake_sha256'] == value[intake.PIN]
        assert value['response_sha256'] == result['jobs'][ordinal - 1]['archived_response_sha256']
        assert all(row['state'] == review.STATES[0] and row['reason_bytes_sha256'] is None
                   for row in blank['claims'])
        assert all(citation['state'] == review.CITATION_STATES[0]
                   for claim in blank['claims'] for citation in claim['citations'])
    for invalid in ([], choices + choices, list(reversed(choices)),
                    [(1, '0' * 64, 'test', 'coordinator', '2026-01-11')],
                    [choices[0], (2, choices[1][1], choices[0][2], 'coordinator', '2026-01-11')]):
        with pytest.raises(ValueError):
            queue.selection(result, result[queue.PIN], invalid)
    with pytest.raises(ValueError):
        queue.selection(result, '0' * 64, choices)
    altered = deepcopy(result)
    altered['ready_claim_count'] += 1
    reseal(altered, queue.PIN)
    with pytest.raises(ValueError):
        queue.validate_report(args, altered, altered[queue.PIN])


def test_handoff_review_queue_distinguishes_missing_retained_and_conflicting_returns(
        handoff_review_queue_material, parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue

    args, _, bindings = handoff_review_queue_material
    report, _, packets, material, requested = args[0], args[2], args[3], args[4], args[5]
    manifest, handoff_pin, pairs = args[6:9]
    baseline, retained, new, _, requested_pin, _, plans = parallel_plans
    base, current = coverage.project(baseline), coverage.project(baseline + retained)
    middle, products = portfolio._project(baseline, retained, requested, requested_pin, material, plans,
                                          baseline=base, current=current, include_products=True)
    prefix = (middle, middle[portfolio.PIN], products, packets, material, requested, manifest, handoff_pin, pairs)
    ready = queue.project(*prefix, *args[9:])
    assert [row['state'] for row in ready['jobs']] == [queue.STATES[1], queue.STATES[2]]
    assert ready['ready_for_human_review_count'] == 1
    archived, _, receipt = returns.project(manifest, handoff_pin, pairs, bindings[:1], returns.MAX_BYTES)
    missing = queue.project(*prefix, receipt, receipt[returns.PIN], archived)
    assert missing['jobs'][1]['state'] == queue.STATES[3]
    assert missing['jobs'][1]['retained_session_ordinal'] is not None
    archived, _, receipt = returns.project(manifest, handoff_pin, pairs, bindings[1:], returns.MAX_BYTES)
    missing = queue.project(*prefix, receipt, receipt[returns.PIN], archived)
    assert missing['jobs'][0]['state'] == queue.STATES[0]
    assert missing['jobs'][1]['state'] == queue.STATES[2]
    assert missing['ready_for_human_review_count'] == 0
    packet, extra = pairs[1]
    raw = response.canonical(response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN]))
    archived, _, receipt = returns.project(manifest, handoff_pin, pairs,
                                           [bindings[0], (2, raw, sha256(raw).hexdigest())], returns.MAX_BYTES)
    conflict = queue.project(*prefix, receipt, receipt[returns.PIN], archived)
    assert conflict['jobs'][1]['state'] == queue.STATES[4]
    assert conflict['conflicting_retained_response_count'] == 1
    assert not conflict['jobs'][1]['fresh_human_review_preparation_available']
    with pytest.raises(ValueError):
        queue.selection(conflict, conflict[queue.PIN],
                        [(2, queue.digest(conflict['jobs'][1]), 'conflict', 'coordinator', '2026-01-11')])


def test_handoff_review_queue_refuses_wrong_portfolio_products_and_tampered_archive(handoff_review_queue_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue

    args, _, _ = handoff_review_queue_material
    for replacement in ({}, {pin: value for pin, value in list(args[2].items())[:1]}):
        bad = list(args)
        bad[2] = replacement
        with pytest.raises(ValueError):
            queue.project(*bad)
    bad = list(args)
    bad[1] = '0' * 64
    with pytest.raises(ValueError):
        queue.project(*bad)
    bad = list(args)
    bad[-1] = dict(args[-1])
    bad[-1]['response-01.json'] += b' '
    with pytest.raises(ValueError):
        queue.project(*bad)
    bad = list(args)
    bad[8] = list(reversed(args[8]))
    with pytest.raises(ValueError):
        queue.project(*bad)


def test_handoff_review_package_real_archives_and_exact_session_inputs(
        handoff_review_queue_material, portfolio_bindings, parallel_plans, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator as op
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
    from evals import task_context_pilot_delivery_advisory_investigation_operator as operator

    args, portable_files, _ = handoff_review_queue_material
    portfolio_args, _, _, base_index, _ = portfolio_bindings
    row = base_index['sessions'][0]
    _, _, _, anchor, _ = session._load(type(tmp_path)(row['session_path']), row['session_bytes_sha256'])
    handoff_root, archive_root = tmp_path / 'handoff', tmp_path / 'archive'
    for root, values in ((handoff_root, portable_files), (archive_root, args[-1])):
        root.mkdir(mode=0o700)
        for name, raw in values.items():
            path = root / name
            path.write_bytes(raw)
            path.chmod(0o600)
    calls = []
    def material(*actual, current=None, extras=(), review_material=False):
        assert actual == portfolio_args and review_material
        operator._separate([portfolio_args[0], *map(type(tmp_path), extras)])
        calls.append(tuple(extras))
        return args[0], args[2], args[3], args[4], args[5], anchor
    monkeypatch.setattr(portfolioop, '_material', material)
    params = (portfolio_args, args[1], handoff_root, args[7], [], archive_root, args[10])
    value = op.preview(*params, confirmed=True)
    assert value == queue.project(*args)
    candidates = op.candidates(*params, confirmed=True)
    assert candidates['ready_for_human_review_count'] == 2
    choices = [(row['job_ordinal'], row['queue_row_sha256'], 'handoff-' + str(row['job_ordinal']),
                'coordinator', '2026-01-11') for row in candidates['jobs']]
    spec, preview = op.selection_preview(params, value[queue.PIN], choices, confirmed=True)
    spec_path = tmp_path / 'review-selection.json'
    assert op.selection_retain(params, value[queue.PIN], choices, target=spec_path,
                               expected=preview['selection_bytes_sha256'], confirmed=True) == preview
    target = tmp_path / 'fresh-review-package'
    maximum = op.MAX_BYTES
    receipt = op.package_preview(params, spec_path, preview['selection_bytes_sha256'],
                                 target=target, maximum=maximum, confirmed=True)
    assert op.package_retain(params, spec_path, preview['selection_bytes_sha256'], target=target,
                             maximum=maximum, expected=receipt[op.PIN], confirmed=True) == receipt
    assert op.package_retain(params, spec_path, preview['selection_bytes_sha256'], target=target,
                             maximum=maximum, expected=receipt[op.PIN], verify=True, confirmed=True) == receipt
    assert receipt['selected_job_count'] == 2
    assert receipt['ready_jobs_not_selected_count'] == 0
    assert not receipt['human_review_completed']
    assert not receipt['coverage_modified']
    assert len(list(target.iterdir())) == 15
    for row in receipt['jobs']:
        path = target / row['session_name']
        _, _, descriptor, new_args, expected = session._load(path, row['session_bytes_sha256'])
        assert new_args[:2] == anchor[:2]
        assert expected == row['clarification_intake_sha256']
        assert new_args[3].parent == new_args[5].parent == new_args[7].parent == target
        assert new_args[3].exists() and new_args[5].exists() and new_args[7].exists()
        blank = json.loads((target / row['blank_review_name']).read_bytes())
        assert queue.digest(blank) == row['blank_review_bytes_sha256']
        assert all(claim['state'] == review.STATES[0] for claim in blank['claims'])
        for artifact in row['files']:
            assert sha256((target / artifact['name']).read_bytes()).hexdigest() == artifact['bytes_sha256']
    assert any(handoff_root in call and archive_root in call and target in call for call in calls)
    assert {path.name: path.read_bytes() for path in archive_root.iterdir()} == args[-1]
    assert {path.name: path.read_bytes() for path in handoff_root.iterdir()} == portable_files
    with pytest.raises(ValueError):
        op.package_retain(params, spec_path, preview['selection_bytes_sha256'], target=archive_root,
                          maximum=maximum, expected=receipt[op.PIN], verify=True, confirmed=True)
    with pytest.raises(ValueError):
        op.package_preview(params, spec_path, preview['selection_bytes_sha256'],
                           target=tmp_path / 'too-small', maximum=op.MIN_BYTES - 1, confirmed=True)
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress_operator as progressop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as humanop

    progress_args = (params, spec_path, preview['selection_bytes_sha256'], target, receipt[op.PIN], maximum)
    empty = progressop.preview(*progress_args, [], confirmed=True)
    assert empty['job_state_counts'][progress.STATES[0]] == 2
    assert empty['unreviewed_claim_count'] == 2
    assert empty['trace_authoring_inputs_available_count'] == 0
    human_bindings = []
    for ordinal in (1, 2):
        value = json.loads((target / ('private-intake-%02d.json' % ordinal)).read_bytes())
        blank = json.loads((target / ('blank-review-%02d.json' % ordinal)).read_bytes())
        if ordinal == 1:
            raw = b'Inspect the exact retained source separately.'
            reason_pin = sha256(raw).hexdigest()
            reason_path = tmp_path / 'human-reason.txt'
            reason_path.write_bytes(raw)
            reason_path.chmod(0o600)
            claim = blank['claims'][0]
            decision = change(claim, review.STATES[1], reason_pin,
                              (review.CITATION_STATES[1],) * len(claim['citations']))
            declared = review.apply_decisions(value, value[intake.PIN], blank, review.digest(blank), [decision])
            reasons = {reason_pin: raw}
            note_bindings = [(reason_pin, reason_path)]
        else:
            declared, reasons, note_bindings = blank, {}, []
        declaration_path, declaration_pin = save(tmp_path / ('human-declaration-%d.json' % ordinal), declared)
        notes = humanop.reason_index(declared, declaration_pin, note_bindings)
        notes_path, notes_pin = save(tmp_path / ('human-notes-%d.json' % ordinal), notes)
        projected = review.project(value, value[intake.PIN], declared, declaration_pin, reasons)
        human_bindings.append((ordinal, declaration_path, declaration_pin, notes_path, notes_pin, projected[review.PIN]))
    current = progressop.preview(*progress_args, human_bindings, confirmed=True)
    assert current['job_state_counts'][progress.STATES[4]] == 1
    assert current['job_state_counts'][progress.STATES[2]] == 1
    assert current['trace_authoring_inputs_available_count'] == 2
    assert current['claims_with_dispositions_count'] == 1
    assert current['unreviewed_claim_count'] == 1
    assert not current['coverage_modified']
    assert b'Inspect the exact retained source separately.' not in progress.canonical(current)
    report_path = tmp_path / 'human-progress.json'
    assert progressop.retain(*progress_args, human_bindings, target=report_path,
                             expected=current[progress.PIN], confirmed=True) == current
    assert progressop.retain(*progress_args, human_bindings, target=report_path,
                             expected=current[progress.PIN], verify=True, confirmed=True) == current
    assert str(tmp_path).encode() not in report_path.read_bytes()
    with pytest.raises(ValueError):
        progressop.preview(*progress_args, list(reversed(human_bindings)), confirmed=True)
    with pytest.raises(ValueError):
        progressop.retain(*progress_args, human_bindings, target=human_bindings[0][1],
                          expected=current[progress.PIN], verify=True, confirmed=True)
    # Independently reproduce the existing retained review package twice
    # using the real source-bound progress operator, not a history mock.
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as sourcehistoryop
    observations = sourcehistoryop.specification(receipt[op.PIN], [
        (empty[progress.PIN], []), (current[progress.PIN], human_bindings)])
    observation_path, observation_pin = save(tmp_path / 'source-history-observations.json', observations)
    history_report = sourcehistoryop.preview(*progress_args, observation_path, observation_pin, confirmed=True)
    assert history_report['source_bound_progress_reproduced_for_each_observation']
    assert history_report['source_history']['snapshot_progress_sha256'] == [empty[progress.PIN], current[progress.PIN]]
    assert history_report['source_history']['reproduced_review_observation_count'] == 2
    assert history_report['source_history']['transitions'][0]['citation_transition_counts']['binding_added'] == current['citation_count']
    assert not history_report['coverage_modified']
    assert str(tmp_path).encode() not in sourcehistoryop.canonical(history_report)
    reason_path.write_bytes(b'Changed reason')
    with pytest.raises(ValueError):
        progressop.preview(*progress_args, human_bindings, confirmed=True)
    reason_path.write_bytes(raw)
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch_operator as batchop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop

    trace_args = (*progress_args, human_bindings)
    trace_candidates = batchop.candidates(trace_args, current[progress.PIN], confirmed=True)
    assert trace_candidates['available_job_count'] == 2
    trace_choices = []
    for candidate in trace_candidates['jobs']:
        links = []
        if candidate['job_ordinal'] == 1:
            possible = [(question, claim) for question in candidate['candidate_population']['questions']
                        for claim in question['possible_exact_same_item_reviewed_claims']]
            assert possible
            question, claim = possible[0]
            links.append({'question_sha256': question['question_sha256'],
                          'question_link_row_sha256': question['question_link_row_sha256'],
                          'claim_sha256': claim['claim_sha256'],
                          'reviewed_claim_row_sha256': claim['reviewed_claim_row_sha256'],
                          'declared_association_state': trace.LINK_STATES[0]})
        trace_choices.append((candidate['job_ordinal'], candidate['progress_row_sha256'],
                              candidate['candidate_population_sha256'], links))
    trace_spec, trace_preview = batchop.selection_preview(trace_args, current[progress.PIN], trace_choices,
                                                          confirmed=True)
    assert trace_preview['selected_trace_job_count'] == 2
    assert trace_preview['explicit_association_count'] == 1
    trace_spec_path = tmp_path / 'human-trace-selection.json'
    trace_spec_pin = trace_preview['specification_bytes_sha256']
    assert batchop.selection_retain(trace_args, current[progress.PIN], trace_choices,
                                    target=trace_spec_path, output_pin=trace_spec_pin,
                                    confirmed=True) == trace_preview
    trace_target = tmp_path / 'human-trace-package'
    trace_maximum = batchop.MAX_BYTES
    trace_receipt = batchop.package_preview(trace_args, current[progress.PIN], trace_spec_path, trace_spec_pin,
                                            target=trace_target, maximum=trace_maximum, confirmed=True)
    assert batchop.package_retain(trace_args, current[progress.PIN], trace_spec_path, trace_spec_pin,
                                  target=trace_target, maximum=trace_maximum, output_pin=trace_receipt[batchop.PIN],
                                  confirmed=True) == trace_receipt
    assert batchop.package_retain(trace_args, current[progress.PIN], trace_spec_path, trace_spec_pin,
                                  target=trace_target, maximum=trace_maximum, output_pin=trace_receipt[batchop.PIN],
                                  verify=True, confirmed=True) == trace_receipt
    assert trace_receipt['explicit_association_count'] == 1
    assert not trace_receipt['coverage_modified']
    trace_batch = json.loads((trace_target / batchop.BATCH).read_bytes())
    assert trace_batch[batch.PIN] == trace_preview['trace_batch_sha256']
    assert trace_batch['jobs'][0]['explicit_association_count'] == 1
    assert trace_batch['jobs'][1]['explicit_association_count'] == 0
    exact_bindings = json.loads((trace_target / batchop.BINDINGS).read_bytes())
    assert exact_bindings['binding_count'] == 2
    assert queue.digest(exact_bindings) == trace_receipt['bindings_bytes_sha256']
    for original, row in zip(receipt['jobs'], exact_bindings['jobs']):
        binding = row['session_binding']
        assert set(binding) == set(coverageop.FIELDS)
        assert binding['session_path'] == str(target / original['session_name'])
        assert binding['session_bytes_sha256'] == original['session_bytes_sha256']
        assert binding['trace_specification_path'] == str(trace_target / batchop._name('trace-specification', row['job_ordinal']))
        assert queue.digest(json.loads(type(tmp_path)(binding['trace_specification_path']).read_bytes())) == binding['trace_specification_bytes_sha256']
    with pytest.raises(ValueError):
        batchop.selection_preview(trace_args, '0' * 64, trace_choices, confirmed=True)
    with pytest.raises(ValueError):
        batchop.selection_preview(trace_args, current[progress.PIN], list(reversed(trace_choices)), confirmed=True)
    with pytest.raises(ValueError):
        batchop.package_retain(trace_args, current[progress.PIN], trace_spec_path, trace_spec_pin,
                              target=target, maximum=trace_maximum, output_pin=trace_receipt[batchop.PIN],
                              verify=True, confirmed=True)
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_append_operator as appendop

    baseline, old_retained, _, requested, requested_pin, original_material, plans = parallel_plans
    base_report = coverage.project(baseline)
    latest_report = coverage.project(baseline + old_retained)
    latest = portfolio_bindings[1]
    latest_index = portfolio_bindings[4]
    latest_portfolio, latest_products = portfolio._project(
        baseline, old_retained, requested, requested_pin, original_material, plans,
        baseline=base_report, current=latest_report, include_products=True)
    _, contexts, _ = progressop._material(params, None, spec_path, preview['selection_bytes_sha256'],
                                           target, receipt[op.PIN], maximum, human_bindings,
                                           include_contexts=True)
    new_sources = {}
    new_binding_by_job = {}
    for entry in exact_bindings['jobs']:
        ordinal = entry['job_ordinal']
        binding = entry['session_binding']
        trace_specification = json.loads(type(tmp_path)(binding['trace_specification_path']).read_bytes())
        new_sources[ordinal] = {'context': contexts[ordinal], 'trace_specification': trace_specification,
                                'trace_specification_bytes_sha256': binding['trace_specification_bytes_sha256'],
                                'trace_sha256': binding['trace_sha256']}
        new_binding_by_job[ordinal] = tuple(binding[key] for key in coverageop.FIELDS)
    def reconcile_material(*actual, current=None, new_bindings=None, extras=(),
                           review_material=False, handoff_material=False):
        if review_material:
            return material(*actual, current=current, extras=extras, review_material=True)
        assert actual == portfolio_args
        operator._separate([portfolio_args[0], *map(type(tmp_path), extras)])
        previous = old_retained if current == latest else []
        if handoff_material:
            if current == latest:
                return latest_portfolio, latest_products, args[3]
            return args[0], args[2], args[3]
        assert new_bindings is not None
        ordinal_order = [next(ordinal for ordinal, binding in new_binding_by_job.items()
                              if tuple(map(str, binding)) == tuple(map(str, supplied)))
                         for supplied in new_bindings]
        transition, result, combined = portfolio.transition(
            baseline, previous, [new_sources[ordinal] for ordinal in ordinal_order],
            requested, requested_pin, original_material, plans)
        index = appendop._combined_index(latest_index if previous else base_index, new_bindings)
        return index, combined, result, transition
    monkeypatch.setattr(portfolioop, '_material', reconcile_material)
    reconcile_args = (trace_args, current[progress.PIN], trace_spec_path, trace_spec_pin,
                      trace_target, trace_receipt[batchop.PIN], trace_maximum)
    initial = reconcileop.preview(reconcile_args, args[1], confirmed=True)
    assert initial['pending_traced_job_count'] == 2
    latest_status = reconcileop.preview(reconcile_args, latest_portfolio[portfolio.PIN],
                                        latest=latest, confirmed=True)
    assert latest_status['pending_traced_job_count'] == 1
    assert latest_status['jobs'][1]['state'] == reconcile.STATES[2]
    with pytest.raises(ValueError):
        reconcile.selection(latest_status, latest_status[reconcile.PIN],
                            [(2, reconcile.digest(latest_status['jobs'][1]))])
    # Guard the existing authoritative append path with a later explicit
    # observation in which job 1's review binding is no longer supplied.
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard as traceguard
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard_operator as guardop
    later = progressop.preview(*progress_args, [human_bindings[1]], confirmed=True)
    guard_index = sourcehistoryop.specification(receipt[op.PIN], [
        (current[progress.PIN], human_bindings), (later[progress.PIN], [human_bindings[1]])])
    guard_index_path, guard_index_pin = save(tmp_path / 'guard-history-observations.json', guard_index)
    history_args = (*progress_args, guard_index_path, guard_index_pin)
    history_wrapper = sourcehistoryop.preview(*history_args, confirmed=True)
    guard_args = (history_args, history_wrapper[sourcehistoryop.PIN], trace_spec_path, trace_spec_pin,
                  trace_target, trace_receipt[batchop.PIN], trace_maximum, args[1])
    guarded = guardop.preview(*guard_args, confirmed=True)
    assert [row['state'] for row in guarded['jobs']] == [traceguard.STATES[1], traceguard.STATES[0]]
    assert guarded['blocked_pending_missing_or_changed_review_count'] == 1
    assert guarded['matching_pending_job_count'] == 1
    available_guarded = guardop.candidates(*guard_args, confirmed=True)
    assert [row['job_ordinal'] for row in available_guarded['jobs']] == [2]
    choices_guarded = [(2, available_guarded['jobs'][0]['guard_row_sha256'])]
    guarded_spec, guarded_preview = guardop.selection_preview(
        *guard_args, guarded[traceguard.PIN], choices_guarded, confirmed=True)
    guarded_path = tmp_path / 'guarded-append-selection.json'
    guarded_pin = guarded_preview['selection_bytes_sha256']
    assert guardop.selection_retain(*guard_args, guarded[traceguard.PIN], choices_guarded,
                                    target=guarded_path, expected=guarded_pin, confirmed=True) == guarded_preview
    assert guarded_path.read_bytes() == traceguard.canonical(guarded_spec)
    guarded_receipt = guardop.package_preview(*guard_args, guarded_path, guarded_pin, confirmed=True)
    assert guarded_receipt['newly_retained_job_ordinals'] == [2]
    assert guarded_receipt['last_supplied_review_match_required']
    assert not guarded_receipt['previous_index_modified']
    guarded_root = tmp_path / 'guarded-appended-coverage'
    assert guardop.package_retain(*guard_args, guarded_path, guarded_pin, target=guarded_root,
                                  expected=guarded_receipt[guardop.PIN], confirmed=True) == guarded_receipt
    assert set(path.name for path in guarded_root.iterdir()) == set(guardop.LIMITS)
    guarded_index = json.loads((guarded_root / portfolioop.INDEX).read_bytes())
    assert guarded_index['sessions'][:len(base_index['sessions'])] == base_index['sessions']
    assert guarded_index['sessions'][-1]['session_bytes_sha256'] == new_binding_by_job[2][1]
    with pytest.raises(ValueError):
        guardop.selection_preview(*guard_args, guarded[traceguard.PIN],
                                  [(1, traceguard.digest(guarded['jobs'][0]))], confirmed=True)
    # The current portfolio already has a conflicting retained job 2.
    # This additional guard cannot override that independent block.
    changed_guard_args = (*guard_args[:-1], latest_portfolio[portfolio.PIN])
    changed_guard = guardop.preview(*changed_guard_args, latest=latest, confirmed=True)
    assert changed_guard['matching_pending_job_count'] == 0
    with pytest.raises(ValueError):
        guardop.package_preview(*changed_guard_args, guarded_path, guarded_pin, latest=latest, confirmed=True)
    # A different retained declaration changes the exact reviewed claim
    # row. Reauthor its prior link explicitly, then verify the ordinary
    # replacement trace package against the existing authoritative route.
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor_operator as reauthorop
    first_value = json.loads((target / 'private-intake-01.json').read_bytes())
    first_blank = json.loads((target / 'blank-review-01.json').read_bytes())
    first_claim = first_blank['claims'][0]
    changed_decision = change(first_claim, review.STATES[2], reason_pin,
                              (review.CITATION_STATES[2],) * len(first_claim['citations']))
    changed_declaration = review.apply_decisions(first_value, first_value[intake.PIN], first_blank,
                                                  review.digest(first_blank), [changed_decision])
    changed_declaration_path, changed_declaration_pin = save(tmp_path / 'replacement-human-review.json',
                                                              changed_declaration)
    changed_notes = humanop.reason_index(changed_declaration, changed_declaration_pin,
                                          [(reason_pin, reason_path)])
    changed_notes_path, changed_notes_pin = save(tmp_path / 'replacement-human-notes.json', changed_notes)
    changed_report = review.project(first_value, first_value[intake.PIN], changed_declaration,
                                    changed_declaration_pin, {reason_pin: raw})
    replacement_bindings = [(1, changed_declaration_path, changed_declaration_pin, changed_notes_path,
                             changed_notes_pin, changed_report[review.PIN]), human_bindings[1]]
    replacement_progress = progressop.preview(*progress_args, replacement_bindings, confirmed=True)
    replacement_history = sourcehistoryop.specification(receipt[op.PIN], [
        (current[progress.PIN], human_bindings), (replacement_progress[progress.PIN], replacement_bindings)])
    replacement_index, replacement_index_pin = save(tmp_path / 'replacement-history.json', replacement_history)
    replacement_history_args = (*progress_args, replacement_index, replacement_index_pin)
    replacement_wrapper = sourcehistoryop.preview(*replacement_history_args, confirmed=True)
    reauthor_args = (replacement_history_args, replacement_wrapper[sourcehistoryop.PIN],
                     trace_spec_path, trace_spec_pin, trace_target, trace_receipt[batchop.PIN], trace_maximum)
    reauthor_status = reauthorop.preview(*reauthor_args, confirmed=True)
    assert reauthor_status['reauthor_candidate_count'] == 1
    assert reauthor_status['jobs'][0]['prior_associations'][0]['state'] == reauthor.PRIOR_STATES[1]
    reauthor_choice = _reauthor_choices(reauthor_status['jobs'][0])
    decision_value = reauthorop.choices_value(reauthor_status[reauthor.PIN], [reauthor_choice])
    decision_path, decision_pin = save(tmp_path / 'replacement-explicit-choices.json', decision_value)
    selected_args = (*reauthor_args, reauthor_status[reauthor.PIN], decision_path, decision_pin)
    reauthor_spec, reauthor_preview = reauthorop.selection_preview(*selected_args, confirmed=True)
    reauthor_path = tmp_path / 'replacement-selection.json'
    reauthor_pin = reauthor_preview['selection_bytes_sha256']
    assert reauthorop.selection_retain(*selected_args, target=reauthor_path, expected=reauthor_pin,
                                       confirmed=True) == reauthor_preview
    assert reauthor_path.read_bytes() == reauthor.canonical(reauthor_spec)
    replacement_root = tmp_path / 'replacement-trace-package'
    package_args = (*reauthor_args, reauthor_path, reauthor_pin)
    package_options = {'target': replacement_root, 'maximum': reauthorop.MAX_PACKAGE_BYTES,
                       'trace_maximum': trace_maximum, 'confirmed': True}
    replacement_receipt = reauthorop.package_preview(*package_args, **package_options)
    assert replacement_receipt['selected_job_count'] == 1
    assert replacement_receipt['replacement_association_count'] == 1
    assert not replacement_receipt['prior_trace_modified']
    assert reauthorop.package_retain(*package_args, expected=replacement_receipt[reauthorop.PIN],
                                     **package_options) == replacement_receipt
    assert reauthorop.package_retain(*package_args, expected=replacement_receipt[reauthorop.PIN],
                                     verify=True, **package_options) == replacement_receipt
    replacement_child = replacement_root / reauthorop.TRACE_DIR
    standard_spec = replacement_child / batchop.SELECTION
    # The standard verifier requires an independent selection file, not
    # one nested within the retained trace package it is verifying.
    standard_value = json.loads(standard_spec.read_bytes())
    standard_path, standard_pin = save(tmp_path / 'replacement-standard-selection.json', standard_value)
    standard_args = (*progress_args, replacement_bindings)
    standard = batchop.package_retain(standard_args, replacement_progress[progress.PIN], standard_path, standard_pin,
                                       target=replacement_child, maximum=trace_maximum,
                                       output_pin=replacement_receipt['replacement_trace_package_sha256'],
                                       verify=True, confirmed=True)
    assert standard[batchop.PIN] == replacement_receipt['replacement_trace_package_sha256']
    assert standard['jobs'][0]['clarification_review_sha256'] == changed_report[review.PIN]
    assert standard['jobs'][0]['trace_sha256'] != trace_receipt['jobs'][0]['trace_sha256']
    replacement_status = reconcileop.preview(
        (standard_args, replacement_progress[progress.PIN], standard_path, standard_pin,
         replacement_child, standard[batchop.PIN], trace_maximum), args[1], confirmed=True)
    assert replacement_status['pending_traced_job_count'] == 1
    assert replacement_status['jobs'][0]['job_ordinal'] == 1
    assert replacement_status['jobs'][0]['clarification_review_sha256'] == changed_report[review.PIN]
    # Independently reproduce the original and replacement standard trace
    # packages against their respective observations. Keep both occurrences
    # visible, but require the last supplied review for pending selection.
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
    multi_index = lineageop.specification(replacement_wrapper[sourcehistoryop.PIN], [
        (1, trace_spec_path, trace_spec_pin, trace_target, trace_receipt[batchop.PIN], trace_maximum),
        (2, standard_path, standard_pin, replacement_child, standard[batchop.PIN], trace_maximum),
    ])
    multi_path, multi_pin = save(tmp_path / 'multi-trace-package-index.json', multi_index)
    multi_args = (replacement_history_args, replacement_wrapper[sourcehistoryop.PIN], multi_path, multi_pin, args[1])
    multi = lineageop.preview(*multi_args, confirmed=True)
    assert multi['trace_occurrence_count'] == 3
    assert multi['distinct_matching_pending_job_count'] == 2
    assert [row['state'] for row in multi['occurrences']] == [
        lineage.STATES[2], lineage.STATES[0], lineage.STATES[0]]
    multi_choices = _occurrence_choices(multi, (1, 2), (2, 1))
    multi_spec, multi_preview = lineageop.selection_preview(
        *multi_args, multi[lineage.PIN], multi_choices, confirmed=True)
    multi_selection = tmp_path / 'multi-trace-selection.json'
    multi_selection_pin = multi_preview['selection_bytes_sha256']
    assert lineageop.selection_retain(*multi_args, multi[lineage.PIN], multi_choices,
                                        target=multi_selection, expected=multi_selection_pin,
                                        confirmed=True) == multi_preview
    assert multi_selection.read_bytes() == lineage.canonical(multi_spec)
    # Offline scoped review and a separate explicit decision declaration
    # produce precisely the same ordinary selection as the authoritative
    # interactive selector, without writing or mutating coverage.
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as lineageview
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_render as lineagerender
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as lineagedecision
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as lineageviewop
    scope_args = (multi_args, multi[lineage.PIN], [1, 2], 'exact_identity')
    review_scope, scope_receipt = lineageviewop.scope_preview(*scope_args, confirmed=True)
    review_scope_path = tmp_path / 'multi-review-scope.json'
    review_scope_pin = scope_receipt['scope_bytes_sha256']
    assert lineageviewop.scope_retain(*scope_args, target=review_scope_path,
                                        expected=review_scope_pin, confirmed=True) == scope_receipt
    assert review_scope_path.read_bytes() == lineageview.canonical(review_scope)
    review_args = (multi_args, review_scope_path, review_scope_pin, lineagerender.MAX_PACKAGE)
    review_receipt = lineageviewop.review_preview(*review_args, confirmed=True)
    review_root = tmp_path / 'multi-private-review'
    assert lineageviewop.review_retain(*review_args, target=review_root,
                                        expected=review_receipt[lineagerender.PIN], confirmed=True) == review_receipt
    assert lineageviewop.review_retain(*review_args, target=review_root,
                                        expected=review_receipt[lineagerender.PIN], verify=True,
                                        confirmed=True) == review_receipt
    template_pin = review_receipt['decision_template_bytes_sha256']
    decisions = _lineage_declaration_choices(multi, review_scope, {1: 2, 2: 1})
    declaration = lineagedecision.declaration(multi, multi[lineage.PIN], review_scope,
                                              review_scope_pin, template_pin, decisions, [2, 1])
    declaration_path, declaration_pin = save(tmp_path / 'multi-human-decision.json', declaration)
    import_args = (multi_args, review_scope_path, review_scope_pin, review_root,
                   review_receipt[lineagerender.PIN], lineagerender.MAX_PACKAGE,
                   declaration_path, declaration_pin, lineageviewop.MAX_PACKAGE_BYTES)
    import_receipt = lineageviewop.decision_preview(*import_args, confirmed=True)
    assert import_receipt['ordinary_lineage_selection_bytes_sha256'] == multi_selection_pin
    assert import_receipt['selected_job_count'] == 2
    import_root = tmp_path / 'multi-imported-decision'
    assert lineageviewop.decision_retain(*import_args, target=import_root,
                                         expected=import_receipt[lineageviewop.PIN], confirmed=True) == import_receipt
    assert lineageviewop.decision_retain(*import_args, target=import_root,
                                         expected=import_receipt[lineageviewop.PIN], verify=True,
                                         confirmed=True) == import_receipt
    assert (import_root / lineageviewop.SELECTION).read_bytes() == multi_selection.read_bytes()
    # An edited review package cannot supply a valid original template.
    template_path = review_root / lineagerender.TEMPLATE
    original_template = template_path.read_bytes()
    template_path.write_bytes(original_template + b' ')
    try:
        with pytest.raises(ValueError):
            lineageviewop.decision_preview(*import_args, confirmed=True)
    finally:
        template_path.write_bytes(original_template)
    # All-defer is a valid explicit outcome with no append selection.
    all_deferred = lineagedecision.declaration(multi, multi[lineage.PIN], review_scope,
                                               review_scope_pin, template_pin,
                                               _lineage_declaration_choices(multi, review_scope, {}), [])
    deferred_path, deferred_pin = save(tmp_path / 'multi-deferred-decision.json', all_deferred)
    deferred_args = (*import_args[:-3], deferred_path, deferred_pin, lineageviewop.MAX_PACKAGE_BYTES)
    deferred_receipt = lineageviewop.decision_preview(*deferred_args, confirmed=True)
    deferred_root = tmp_path / 'multi-deferred-import'
    assert lineageviewop.decision_retain(*deferred_args, target=deferred_root,
                                         expected=deferred_receipt[lineageviewop.PIN],
                                         confirmed=True) == deferred_receipt
    assert not deferred_receipt['append_selection_available']
    assert not (deferred_root / lineageviewop.SELECTION).exists()
    # Collate independently retained declarations using the exact same
    # immutable review package. A mixed select/defer result requires
    # explicit resolution; it is not automatically merged.
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation_operator as collationop
    worksheet_index = collationop.specification(multi[lineage.PIN], [
        (review_scope_path, review_scope_pin, review_root, review_receipt[lineagerender.PIN],
         lineagerender.MAX_PACKAGE, declaration_path, declaration_pin),
        (review_scope_path, review_scope_pin, review_root, review_receipt[lineagerender.PIN],
         lineagerender.MAX_PACKAGE, deferred_path, deferred_pin),
    ])
    worksheet_path, worksheet_pin = save(tmp_path / 'multi-worksheet-index.json', worksheet_index)
    collation_args = (multi_args, worksheet_path, worksheet_pin)
    collated = collationop.preview(*collation_args, confirmed=True)
    assert collated['declaration_count'] == 2
    assert collated['job_state_counts'][collation.STATES[5]] == 2
    assert collated['explicit_select_count'] == collated['explicit_defer_count'] == 2
    final_choices = _collation_choices(collated, {1: 2, 2: 1})
    choices_value = collationop.choices_value(collated[collation.PIN], final_choices, [2, 1])
    choices_path, choices_pin = save(tmp_path / 'multi-final-choices.json', choices_value)
    resolution_args = (*collation_args, collated[collation.PIN], choices_path, choices_pin)
    resolution, resolution_receipt = collationop.resolution_preview(*resolution_args, confirmed=True)
    resolution_path = tmp_path / 'multi-final-resolution.json'
    resolution_pin = resolution_receipt['resolution_bytes_sha256']
    assert collationop.resolution_retain(*resolution_args, target=resolution_path, expected=resolution_pin,
                                         confirmed=True) == resolution_receipt
    assert resolution_path.read_bytes() == collation.canonical(resolution)
    collation_package_args = (*collation_args, resolution_path, resolution_pin, collationop.MAX_PACKAGE_BYTES)
    collation_receipt = collationop.package_preview(*collation_package_args, confirmed=True)
    assert collation_receipt['ordinary_lineage_selection_bytes_sha256'] == multi_selection_pin
    collation_root = tmp_path / 'multi-collated-decision'
    assert collationop.package_retain(*collation_package_args, target=collation_root,
                                      expected=collation_receipt[collationop.PIN], confirmed=True) == collation_receipt
    assert collationop.package_retain(*collation_package_args, target=collation_root,
                                      expected=collation_receipt[collationop.PIN], verify=True,
                                      confirmed=True) == collation_receipt
    assert (collation_root / collationop.SELECTION).read_bytes() == multi_selection.read_bytes()
    # The fixture's portfolio source reproduction mock must now know
    # the new independently reproduced replacement binding and product.
    replacement_exact = json.loads((replacement_child / batchop.BINDINGS).read_bytes())['jobs'][0]['session_binding']
    _, replacement_contexts, _ = progressop._material(
        *progress_args[:1], None, *progress_args[1:], replacement_bindings, include_contexts=True)
    old_source, old_binding = new_sources[1], new_binding_by_job[1]
    new_sources[1] = {'context': replacement_contexts[1],
                      'trace_specification': json.loads((replacement_child / 'trace-specification-01.json').read_bytes()),
                      'trace_specification_bytes_sha256': replacement_exact['trace_specification_bytes_sha256'],
                      'trace_sha256': replacement_exact['trace_sha256']}
    new_binding_by_job[1] = tuple(replacement_exact[key] for key in coverageop.FIELDS)
    try:
        multi_package_args = (*multi_args, multi_selection, multi_selection_pin, lineageop.MAX_PACKAGE_BYTES)
        multi_receipt = lineageop.package_preview(*multi_package_args, confirmed=True)
        assert [row['job_ordinal'] for row in multi_receipt['newly_retained_occurrences']] == [2, 1]
        assert [row['package_ordinal'] for row in multi_receipt['newly_retained_occurrences']] == [1, 2]
        multi_root = tmp_path / 'multi-trace-appended-coverage'
        assert lineageop.package_retain(*multi_package_args, target=multi_root,
                                         expected=multi_receipt[lineageop.PIN], confirmed=True) == multi_receipt
        multi_coverage = json.loads((multi_root / portfolioop.INDEX).read_bytes())
        assert multi_coverage['sessions'][:len(base_index['sessions'])] == base_index['sessions']
        assert multi_coverage['sessions'][-1]['trace_sha256'] == replacement_exact['trace_sha256']
        assert not multi_receipt['previous_index_modified']
        assert set(path.name for path in multi_root.iterdir()) == set(lineageop.LIMITS)
        # The custody route source-reproduces the originating decision
        # and ordinary append together instead of trusting a detached
        # selection file. The standard append bytes must be preserved.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as custody
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append_operator as custodyop
        source_single = custodyop.specification(custody.KINDS[0], multi[lineage.PIN], import_root,
            import_receipt[lineageviewop.PIN], lineageviewop.MAX_PACKAGE_BYTES,
            (review_scope_path, review_scope_pin, review_root, review_receipt[lineagerender.PIN],
             lineagerender.MAX_PACKAGE, declaration_path, declaration_pin))
        source_path, source_pin = save(tmp_path / 'multi-single-custody-source.json', source_single)
        custody_args = (multi_args, source_path, source_pin, lineageop.MAX_PACKAGE_BYTES, custodyop.MAX_PACKAGE_BYTES)
        custody_receipt = custodyop.preview(*custody_args, confirmed=True)
        assert custody_receipt['ordinary_lineage_append_package_sha256'] == multi_receipt[lineageop.PIN]
        assert custody_receipt['new_session_count'] == 2
        custody_root = tmp_path / 'multi-single-custody'
        assert custodyop.retain(*custody_args, target=custody_root,
                                expected=custody_receipt[custodyop.PIN], confirmed=True) == custody_receipt
        assert set(path.name for path in custody_root.iterdir()) == set(custodyop.LIMITS)
        for name in lineageop.LIMITS:
            assert (custody_root / name).read_bytes() == (multi_root / name).read_bytes()
        audit_value = json.loads((custody_root / custodyop.AUDIT).read_bytes())
        assert audit_value['decision_provenance_kind'] == custody.KINDS[0]
        assert audit_value['declared_arrival_job_ordinals'] == [2, 1]
        assert audit_value['new_session_count'] == 2
        assert not audit_value['execution_authorized']
        source_collated = custodyop.specification(custody.KINDS[1], multi[lineage.PIN], collation_root,
            collation_receipt[collationop.PIN], collationop.MAX_PACKAGE_BYTES,
            (worksheet_path, worksheet_pin, resolution_path, resolution_pin))
        collated_path, collated_pin = save(tmp_path / 'multi-collated-custody-source.json', source_collated)
        collated_custody_args = (multi_args, collated_path, collated_pin,
                                 lineageop.MAX_PACKAGE_BYTES, custodyop.MAX_PACKAGE_BYTES)
        collated_custody = custodyop.preview(*collated_custody_args, confirmed=True)
        assert collated_custody['ordinary_lineage_append_package_sha256'] == multi_receipt[lineageop.PIN]
        assert collated_custody['decision_provenance_kind'] == custody.KINDS[1]
        assert collated_custody['decision_append_audit_sha256'] != custody_receipt['decision_append_audit_sha256']
        # Reordering the trace-package index changes the current lineage
        # and occurrence digests, even though its exact trace bytes
        # remain the same. Explicit refresh must reproduce both inputs.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_operator as refreshop
        reordered_index = lineageop.specification(replacement_wrapper[sourcehistoryop.PIN], [
            (2, standard_path, standard_pin, replacement_child, standard[batchop.PIN], trace_maximum),
            (1, trace_spec_path, trace_spec_pin, trace_target, trace_receipt[batchop.PIN], trace_maximum),
        ])
        reordered_path, reordered_pin = save(tmp_path / 'reordered-multi-trace-index.json', reordered_index)
        next_args = (*multi_args[:2], reordered_path, reordered_pin, multi_args[-1])
        refresh_args = (multi_args, next_args, source_path, source_pin)
        refreshed = refreshop.preview(*refresh_args, confirmed=True)
        assert refreshed['previous_selected_job_count'] == 2
        assert refreshed['job_state_counts'][refresh.STATES[6]] == 2
        assert refreshed['previous_trace_lineage_sha256'] != refreshed['current_trace_lineage_sha256']
        refresh_choices = _refresh_choices(refreshed, {1: 1, 2: 2})
        refresh_value = refreshop.choices_value(refreshed[refresh.PIN], refresh_choices, [2, 1])
        refresh_path, refresh_pin = save(tmp_path / 'multi-refreshed-human-choices.json', refresh_value)
        refreshed_selection, refreshed_preview = refreshop.selection_preview(
            *refresh_args, refreshed[refresh.PIN], refresh_path, refresh_pin, confirmed=True)
        assert refreshed_preview['selected_job_count'] == 2
        assert refreshed_preview['ordinary_lineage_selection_bytes_sha256'] != multi_selection_pin
        new_lineage = lineageop.preview(*next_args, confirmed=True)
        refreshed_spec, _ = refresh.resolve(refreshed, refreshed[refresh.PIN], new_lineage, new_lineage[lineage.PIN],
                                              refreshed_selection, refreshed_preview['refresh_selection_bytes_sha256'])
        assert refreshed_spec['selection_relation_counts'][refresh.SELECTION_RELATIONS[1]] == 2
        # Retain the actual fresh decision package, then reproduce it
        # jointly with the authoritative append. Compare ordinary append
        # artifacts byte-for-byte, rather than trusting a detached digest.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append as refreshaudit
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append_operator as refreshappendop
        refresh_selection_path, refresh_selection_pin = save(
            tmp_path / 'multi-fresh-selection.json', refreshed_selection)
        fresh_package_args = (*refresh_args, refresh_selection_path, refresh_selection_pin,
                              refreshop.MAX_PACKAGE_BYTES)
        fresh_receipt = refreshop.package_preview(*fresh_package_args, confirmed=True)
        fresh_root = tmp_path / 'multi-fresh-decision-package'
        assert refreshop.package_retain(*fresh_package_args, target=fresh_root,
                                        expected=fresh_receipt[refreshop.PIN], confirmed=True) == fresh_receipt
        fresh_append_args = (*refresh_args, fresh_root, fresh_receipt[refreshop.PIN],
                             refresh_selection_path, refresh_selection_pin, refreshop.MAX_PACKAGE_BYTES,
                             lineageop.MAX_PACKAGE_BYTES, refreshappendop.MAX_PACKAGE_BYTES)
        fresh_append = refreshappendop.preview(*fresh_append_args, confirmed=True)
        assert fresh_append['new_session_count'] == 2
        assert fresh_append['selection_relation_counts'][refresh.SELECTION_RELATIONS[1]] == 2
        assert fresh_append['original_refresh_package_sha256'] == fresh_receipt[refreshop.PIN]
        assert fresh_append['ordinary_lineage_selection_bytes_sha256'] != multi_selection_pin
        fresh_append_root = tmp_path / 'multi-fresh-append'
        assert refreshappendop.retain(*fresh_append_args, target=fresh_append_root,
                                       expected=fresh_append[refreshappendop.PIN], confirmed=True) == fresh_append
        assert set(path.name for path in fresh_append_root.iterdir()) == set(refreshappendop.LIMITS)
        fresh_audit = json.loads((fresh_append_root / refreshappendop.AUDIT).read_bytes())
        assert fresh_audit[refreshaudit.PIN] == fresh_append['refresh_append_audit_sha256']
        assert fresh_audit['declared_arrival_job_ordinals'] == [2, 1]
        assert fresh_audit['next_portfolio_sha256'] == multi_receipt['current_portfolio_sha256']
        for name in portfolioop.LIMITS:
            assert (fresh_append_root / name).read_bytes() == (multi_root / name).read_bytes()
        # Artifact-only integrity is intentionally weaker than source-bound
        # verification. No source path inside the retained index is read.
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrityop
        for kind, retained_root, retained_module, retained_receipt in (
                (integrityop.KINDS[0], multi_root, lineageop, multi_receipt),
                (integrityop.KINDS[1], custody_root, custodyop, custody_receipt),
                (integrityop.KINDS[2], fresh_append_root, refreshappendop, fresh_append)):
            outer_pin = retained_receipt[retained_module.PIN]
            args_integrity = (kind, retained_root, outer_pin, integrityop.MAX_INPUT_BYTES)
            integrity = integrityop.preview(*args_integrity, confirmed=True)
            assert integrity['artifact_only_integrity_verified']
            assert integrity['nested_receipts_recomputed_from_retained_artifacts']
            assert integrity['retained_selected_session_identities_cross_checked']
            assert integrity['new_session_count'] == 2
            assert integrity['retained_human_decision_audit_present'] is (kind != integrityop.KINDS[0])
            assert all(integrity[field] is False for field in integrityop.FALSE_FIELDS)
            assert integrity['next_portfolio_sha256'] == multi_receipt['current_portfolio_sha256']
            inspect_raw = {name: (retained_root / name).read_bytes() for name in retained_module.LIMITS}
            assert integrityop.project(kind, inspect_raw, outer_pin, integrityop.MAX_INPUT_BYTES) == integrity
            # The report deliberately omits original private path strings.
            private_index = json.loads(inspect_raw[portfolioop.INDEX])
            summary = integrityop.canonical(integrity)
            for binding in private_index['sessions']:
                assert binding['session_path'].encode() not in summary
            # Byte budgets include the receipt itself, unlike a package
            # producer's embedded maximum this inspection limit is external.
            with pytest.raises(ValueError):
                integrityop.project(kind, inspect_raw, outer_pin, sum(map(len, inspect_raw.values())) - 1)
            assert integrityop.project(kind, inspect_raw, outer_pin, sum(map(len, inspect_raw.values())))['artifact_only_integrity_verified']
            with pytest.raises(ValueError):
                integrityop.project(kind, inspect_raw, '0' * 64, integrityop.MAX_INPUT_BYTES)
            for name in inspect_raw:
                changed = dict(inspect_raw)
                changed[name] += b' '
                with pytest.raises(ValueError):
                    integrityop.project(kind, changed, outer_pin, integrityop.MAX_INPUT_BYTES)
            missing = dict(inspect_raw)
            del missing[portfolioop.INDEX]
            with pytest.raises(ValueError):
                integrityop.project(kind, missing, outer_pin, integrityop.MAX_INPUT_BYTES)
            extra = dict(inspect_raw, unexpected=b'{}')
            with pytest.raises(ValueError):
                integrityop.project(kind, extra, outer_pin, integrityop.MAX_INPUT_BYTES)
            # Even an internally resealed outer manifest is insufficient
            # if its nested lineage or coverage identities are inconsistent.
            edited = dict(inspect_raw)
            altered_index = deepcopy(private_index)
            altered_index['sessions'][-1]['trace_sha256'] = '0' * 64
            edited[portfolioop.INDEX] = integrityop.canonical(altered_index)
            with pytest.raises(ValueError):
                integrityop.project(kind, edited, outer_pin, integrityop.MAX_INPUT_BYTES)
            summary_path = tmp_path / ('artifact-only-' + kind + '.json')
            assert integrityop.retain(*args_integrity, target=summary_path,
                                        result_pin=integrity[integrityop.PIN], confirmed=True) == integrity
            assert integrityop.retain(*args_integrity, target=summary_path,
                                        result_pin=integrity[integrityop.PIN], verify=True,
                                        confirmed=True) == integrity
            with pytest.raises(ValueError):
                integrityop.retain(*args_integrity, target=retained_root / 'new.json',
                                    result_pin=integrity[integrityop.PIN], confirmed=True)
        # These are independently valid retained packages, but both
        # append the same sessions from the same previous portfolio.
        # They must not be accepted as consecutive history.
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_history_operator as appendhistory
        ordinary_files = {name: (multi_root / name).read_bytes() for name in lineageop.LIMITS}
        custody_files = {name: (custody_root / name).read_bytes() for name in custodyop.LIMITS}
        forked_history = [(integrityop.KINDS[0], ordinary_files, multi_receipt[lineageop.PIN],
                           integrityop.MAX_INPUT_BYTES),
                          (integrityop.KINDS[1], custody_files, custody_receipt[custodyop.PIN],
                           integrityop.MAX_INPUT_BYTES)]
        with pytest.raises(ValueError, match='Adjacent retained append packages'):
            appendhistory.project(forked_history, appendhistory.MAX_INPUT_BYTES)
        # Local external-AI context is derived from the exact retained
        # append, rather than blindly exposing the original private index.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoffview
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as handoffanalysis
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffviewop
        handoff_base = (integrityop.KINDS[2], fresh_append_root,
                        fresh_append[refreshappendop.PIN], integrityop.MAX_INPUT_BYTES)
        handoff_scope_args = (*handoff_base, [1, 2], 'occurrence_detail', 'identify_evidence_gaps')
        scoped_handoff = handoffviewop.scope_preview(*handoff_scope_args, confirmed=True)
        scoped_handoff_path, scoped_handoff_pin = save(tmp_path / 'compact-handoff-scope.json', scoped_handoff)
        handoff_package_args = (*handoff_base, scoped_handoff_path, scoped_handoff_pin,
                                handoffviewop.MAX_PACKAGE_BYTES)
        handoff_receipt = handoffviewop.package_preview(*handoff_package_args, confirmed=True)
        external_handoff_root = tmp_path / 'compact-external-handoff'
        assert handoffviewop.package_retain(*handoff_package_args, target=external_handoff_root,
                                            expected=handoff_receipt[handoffviewop.PIN],
                                            confirmed=True) == handoff_receipt
        context = json.loads((external_handoff_root / handoffviewop.CONTEXT).read_bytes())
        assert context['reference_roster'][0] == 'S'
        assert context['original']['prepared_job_count'] == 2
        assert context['selected']['newly_retained_job_count'] == 2
        assert context['omitted']['prepared_job_count'] == 0
        assert context['verification_level'] == 'retained_artifact_integrity_only'
        assert all(context[field] is False for field in handoffview.FALSE_FIELDS)
        private_index = json.loads((fresh_append_root / portfolioop.INDEX).read_bytes())
        context_raw = handoffview.canonical(context)
        for binding in private_index['sessions']:
            for key in ('session_path', 'session_bytes_sha256', 'trace_sha256', 'clarification_review_sha256'):
                assert binding[key].encode() not in context_raw
        for row in context['jobs']:
            assert row['retained_append_outcome'] == handoffview.OUTCOMES[0]
            assert sum(item['selected_in_retained_append'] for item in row['occurrences']) == 1
        response = handoffanalysis.blank(context, context[handoffview.PIN])
        assert all(row['assessment'] is None for row in response['jobs'])
        response['jobs'][0]['assessment'] = 'insufficient_evidence'
        response['jobs'][0]['claims'] = [{
            'kind': 'evidence_question', 'text': 'What source evidence remains necessary?',
            'references': ['J01', 'S'],
        }]
        response['jobs'][1]['assessment'] = 'analysis_provided'
        response['jobs'][1]['claims'] = [{
            'kind': 'retained_artifact_observation', 'text': 'The retained package records a selected occurrence.',
            'references': ['J02'],
        }]
        response_path, response_pin = save(tmp_path / 'external-ai-response.json', response)
        response_args = (*handoff_package_args, external_handoff_root, handoff_receipt[handoffviewop.PIN],
                         response_path, response_pin, handoffviewop.MAX_IMPORT_BYTES)
        response_receipt = handoffviewop.analysis_preview(*response_args, confirmed=True)
        assert response_receipt['total_claim_count'] == 2
        assert not response_receipt['semantic_claim_correctness_verified']
        response_root = tmp_path / 'private-imported-external-analysis'
        assert handoffviewop.analysis_retain(*response_args, target=response_root,
                                             expected=response_receipt[handoffviewop.IMPORT_PIN],
                                             confirmed=True) == response_receipt
        assert (response_root / handoffviewop.RESPONSE).read_bytes() == response_path.read_bytes()
        validation_raw = (response_root / handoffviewop.VALIDATION).read_bytes()
        assert b'What source evidence remains necessary?' not in validation_raw
        assert b'The retained package records a selected occurrence.' not in validation_raw
        assert set(item.name for item in response_root.iterdir()) == set(handoffviewop.IMPORT_LIMITS)
        with pytest.raises(ValueError):
            handoffviewop.analysis_preview(*response_args[:-2], '0' * 64, response_args[-1], confirmed=True)
        # Exact scoped context is required; changing the retained worksheet
        # without the original source changing still invalidates import.
        worksheet_path = external_handoff_root / handoffviewop.WORKSHEET
        original_worksheet = worksheet_path.read_bytes()
        worksheet_path.write_bytes(original_worksheet + b' ')
        try:
            with pytest.raises(ValueError):
                handoffviewop.analysis_preview(*response_args, confirmed=True)
        finally:
            worksheet_path.write_bytes(original_worksheet)
        # Real external AI clients return formatted JSON. Prepare it
        # without silently repairing any unsupported structure or claim.
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator as prepareop
        raw_model = json.dumps(response, indent=2, ensure_ascii=False).encode('utf-8')
        raw_path = tmp_path / 'raw-formatted-external-ai-response.json'
        raw_path.write_bytes(raw_model)
        raw_path.chmod(0o600)
        raw_pin = sha256(raw_model).hexdigest()
        preparation_args = (handoff_package_args, external_handoff_root, handoff_receipt[handoffviewop.PIN],
                            raw_path, raw_pin, prepareop.MAX_PACKAGE_BYTES)
        prepared_receipt = prepareop.preview(*preparation_args, confirmed=True)
        assert not prepared_receipt['raw_was_already_canonical']
        assert prepared_receipt['canonical_model_response_bytes_sha256'] == response_pin
        preparation_root = tmp_path / 'prepared-external-ai-response'
        assert prepareop.retain(*preparation_args, target=preparation_root,
                                 expected=prepared_receipt[prepareop.PIN], confirmed=True) == prepared_receipt
        assert (preparation_root / prepareop.CANONICAL).read_bytes() == response_path.read_bytes()
        assert raw_path.read_bytes() == raw_model
        assert not prepared_receipt['invalid_response_repaired']
        assert not prepared_receipt['semantic_claim_correctness_verified']
        # The returned model analysis remains untrusted. Human review
        # binds its exact claims and the original private handoff; even a
        # candidate-for-followup disposition is not business approval.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as humanreview
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review_operator as humanreviewop
        human_args = (response_args, response_root, response_receipt[handoffviewop.IMPORT_PIN],
                      humanreviewop.MAX_PACKAGE_BYTES)
        human_receipt = humanreviewop.preview(*human_args, confirmed=True)
        assert human_receipt['original_model_claim_count'] == 2
        human_root = tmp_path / 'human-model-claim-review'
        assert humanreviewop.retain(*human_args, target=human_root,
                                     expected=human_receipt[humanreviewop.PIN],
                                     confirmed=True) == human_receipt
        blank = json.loads((human_root / humanreviewop.WORKSHEET).read_bytes())
        assert all(row['disposition'] is None for row in blank['claims'])
        validated = json.loads((response_root / handoffviewop.VALIDATION).read_bytes())
        original_local = (context, context[handoffview.PIN], response, response_pin,
                          validated, validated[handoffanalysis.PIN])
        choices = [(blank['claims'][0]['claim_reference'], blank['claims'][0]['model_claim_sha256'],
                    humanreview.STATES[2], 'Need an independently verified source observation.'),
                   (blank['claims'][1]['claim_reference'], blank['claims'][1]['model_claim_sha256'],
                    humanreview.STATES[0], None)]
        human_declaration = humanreview.declaration(
            *original_local, human_receipt['review_template_bytes_sha256'], choices)
        human_declaration_path, human_declaration_pin = save(
            tmp_path / 'human-model-disposition.json', human_declaration)
        human_result_args = (*human_args, human_root, human_receipt[humanreviewop.PIN],
                             human_declaration_path, human_declaration_pin, humanreviewop.MAX_RESULT_BYTES)
        human_result = humanreviewop.result_preview(*human_result_args, confirmed=True)
        assert human_result['human_disposition_supplied_claim_count'] == 1
        assert human_result['unreviewed_claim_count'] == 1
        assert not human_result['human_disposition_is_business_approval']
        result_root = tmp_path / 'human-reviewed-untrusted-analysis'
        assert humanreviewop.result_retain(*human_result_args, target=result_root,
                                            expected=human_result[humanreviewop.RESULT_PIN],
                                            confirmed=True) == human_result
        assert (result_root / humanreviewop.DECLARATION).read_bytes() == human_declaration_path.read_bytes()
        result_raw = (result_root / humanreviewop.SUMMARY).read_bytes()
        assert b'Need an independently verified source observation.' not in result_raw
        assert b'What source evidence remains necessary?' not in result_raw
        assert set(item.name for item in result_root.iterdir()) == set(humanreviewop.RESULT_LIMITS)
        with pytest.raises(ValueError):
            humanreviewop.result_preview(*human_result_args[:-2], '0' * 64, human_result_args[-1], confirmed=True)
        # Compare two distinct retained responses against the same
        # exact handoff. No new provider invocation or inferred consensus.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare as compare
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_operator as compareop
        second_response = deepcopy(response)
        second_response['jobs'][0]['claims'][0]['text'] = 'Which additional retained evidence is available?'
        second_path, second_pin = save(tmp_path / 'second-external-ai-response.json', second_response)
        second_args = (*handoff_package_args, external_handoff_root, handoff_receipt[handoffviewop.PIN],
                       second_path, second_pin, handoffviewop.MAX_IMPORT_BYTES)
        second_receipt = handoffviewop.analysis_preview(*second_args, confirmed=True)
        second_root = tmp_path / 'second-imported-external-analysis'
        handoffviewop.analysis_retain(*second_args, target=second_root,
                                     expected=second_receipt[handoffviewop.IMPORT_PIN], confirmed=True)
        comparison_index = compareop.specification(handoff_receipt[handoffviewop.PIN], [
            (response_path, response_pin, response_root, response_receipt[handoffviewop.IMPORT_PIN],
             handoffviewop.MAX_IMPORT_BYTES),
            (second_path, second_pin, second_root, second_receipt[handoffviewop.IMPORT_PIN],
             handoffviewop.MAX_IMPORT_BYTES),
        ])
        comparison_path, comparison_pin = save(tmp_path / 'response-comparison-index.json', comparison_index)
        comparison_args = (handoff_package_args, external_handoff_root, handoff_receipt[handoffviewop.PIN],
                           comparison_path, comparison_pin, compareop.MAX_ANALYSIS_INPUT_BYTES,
                           compareop.MAX_PACKAGE_BYTES)
        comparison_receipt = compareop.package_preview(*comparison_args, confirmed=True)
        comparison_root = tmp_path / 'retained-ai-response-comparison'
        assert compareop.package_retain(*comparison_args, target=comparison_root,
                                        expected=comparison_receipt[compareop.PIN],
                                        confirmed=True) == comparison_receipt
        comparison = json.loads((comparison_root / compareop.REPORT).read_bytes())
        assert comparison['response_count'] == 2
        assert comparison['total_claim_occurrence_count'] == 4
        assert comparison['distinct_exact_claim_count'] == 3
        assert comparison['exact_claim_multi_response_group_count'] == 1
        assert comparison['reference_pattern_multi_response_group_count'] == 2
        assert comparison['job_assessment_relation_counts'][compare.ASSESSMENT_RELATIONS[1]] == 1
        assert comparison['job_assessment_relation_counts'][compare.ASSESSMENT_RELATIONS[2]] == 1
        assert all(comparison[field] is False for field in compare.FALSE_FIELDS)
        assert b'Which additional retained evidence is available?' not in compare.canonical(comparison)
        # Repeated exact bytes cannot be counted twice, even if retained
        # under an independently supplied receipt at another path.
        with pytest.raises(ValueError):
            compareop.specification(handoff_receipt[handoffviewop.PIN], [
                (response_path, response_pin, response_root, response_receipt[handoffviewop.IMPORT_PIN],
                 handoffviewop.MAX_IMPORT_BYTES),
                (second_path, response_pin, second_root, second_receipt[handoffviewop.IMPORT_PIN],
                 handoffviewop.MAX_IMPORT_BYTES),
            ])
        # A retained response package altered after preview invalidates the batch.
        second_file = second_root / handoffviewop.VALIDATION
        second_original = second_file.read_bytes()
        second_file.write_bytes(second_original + b' ')
        try:
            with pytest.raises(ValueError):
                compareop.package_preview(*comparison_args, confirmed=True)
        finally:
            second_file.write_bytes(second_original)
        # Provide a portable schema to clients with standard structured
        # output support, without changing the original handoff package.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_schema as requestschema
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_schema_operator as schemaop
        schema_args = (handoff_package_args, external_handoff_root, handoff_receipt[handoffviewop.PIN],
                       requestschema.MODES[0], requestschema.MAX_REQUEST_BYTES, schemaop.MAX_PACKAGE_BYTES)
        schema_receipt = schemaop.preview(*schema_args, confirmed=True)
        schema_root = tmp_path / 'portable-structured-ai-request'
        assert schemaop.retain(*schema_args, target=schema_root,
                                expected=schema_receipt[schemaop.PIN], confirmed=True) == schema_receipt
        schema_value = json.loads((schema_root / schemaop.SCHEMA).read_bytes())
        portable_value = json.loads((schema_root / schemaop.REQUEST).read_bytes())
        profile = json.loads((schema_root / schemaop.PROFILE).read_bytes())
        assert schema_value['$schema'] == requestschema.SCHEMA_VERSION
        assert portable_value['evidence_context'] == context
        assert portable_value['blank_worksheet'] is None
        assert portable_value['local_validation_remains_mandatory']
        assert profile['portable_request_bytes'] == (schema_root / schemaop.REQUEST).stat().st_size
        assert profile['response_schema_bytes'] == (schema_root / schemaop.SCHEMA).stat().st_size
        assert profile['exact_serialized_bytes_not_token_estimate']
        assert not schema_receipt['provider_invocation_performed']
        assert not schema_receipt['provider_specific_schema_support_verified']
        # The original fixed handoff package is not changed by exporting a schema.
        assert (external_handoff_root / handoffviewop.CONTEXT).read_bytes() == handoffview.canonical(context)
        # Compare-review keeps all original claim occurrences separate,
        # even where two different responses contain identical bytes.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review as cmpreview
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review_operator as cmpreviewop
        cmpreview_args = (comparison_args, comparison_root, comparison_receipt[compareop.PIN])
        worksheet = cmpreviewop.template_preview(*cmpreview_args, confirmed=True)
        assert worksheet['original_claim_occurrence_count'] == 4
        template_path, template_pin = save(tmp_path / 'comparison-human-review-template.json', worksheet)
        exact_group = comparison['exact_claim_groups'][0]['claim_references']
        choices = []
        for claim in worksheet['claims']:
            alias = claim['claim_reference']
            if alias == exact_group[0]:
                state, reason = cmpreview.STATES[2], 'Need further evidence before deciding.'
            elif alias == exact_group[1]:
                state, reason = cmpreview.STATES[3], 'Candidate for a separate followup review.'
            else:
                state, reason = cmpreview.STATES[0], None
            choices.append((alias, claim['exact_claim_sha256'], state, reason))
        authored = cmpreviewop.choices_value(template_pin, choices)
        choice_path, choice_pin = save(tmp_path / 'comparison-human-review-choices.json', authored)
        declaration_args = (*cmpreview_args, template_path, template_pin, choice_path, choice_pin)
        compared_declaration = cmpreviewop.declaration_preview(*declaration_args, confirmed=True)
        compared_declaration_path, compared_declaration_pin = save(
            tmp_path / 'comparison-human-declaration.json', compared_declaration)
        compare_review_args = (*cmpreview_args, template_path, template_pin,
                               compared_declaration_path, compared_declaration_pin, cmpreviewop.MAX_PACKAGE_BYTES)
        compare_review_receipt = cmpreviewop.package_preview(*compare_review_args, confirmed=True)
        assert compare_review_receipt['human_disposition_supplied_occurrence_count'] == 2
        assert compare_review_receipt['unreviewed_occurrence_count'] == 2
        compare_review_root = tmp_path / 'retained-human-comparison-review'
        assert cmpreviewop.package_retain(*compare_review_args, target=compare_review_root,
                                           expected=compare_review_receipt[cmpreviewop.PIN],
                                           confirmed=True) == compare_review_receipt
        compare_review_summary = json.loads((compare_review_root / cmpreviewop.REPORT).read_bytes())
        assert compare_review_summary['exact_claim_group_dispositions'][0]['disposition_relation'] == (
            'different_explicit_occurrence_dispositions')
        assert compare_review_summary['exact_claim_group_dispositions'][0]['disposition_counts'][cmpreview.STATES[2]] == 1
        assert compare_review_summary['exact_claim_group_dispositions'][0]['disposition_counts'][cmpreview.STATES[3]] == 1
        assert all(compare_review_summary[field] is False for field in cmpreview.FALSE_FIELDS)
        assert b'Need further evidence before deciding.' not in cmpreview.canonical(compare_review_summary)
        assert b'Candidate for a separate followup review.' not in cmpreview.canonical(compare_review_summary)
        # Export the actual offline workbench from independently
        # retained response packages; its template must be identical to
        # the authoritative declaration route's original worksheet.
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_workbench_operator as workbench
        workbench_args = (*cmpreview_args, workbench.MAX_PACKAGE_BYTES)
        workbench_receipt = workbench.preview(*workbench_args, confirmed=True)
        assert workbench_receipt['review_template_bytes_sha256'] == template_pin
        assert workbench_receipt['original_claim_occurrence_count'] == 4
        workbench_root = tmp_path / 'private-comparison-browser-workbench'
        assert workbench.retain(*workbench_args, target=workbench_root,
                               expected=workbench_receipt[workbench.PIN],
                               confirmed=True) == workbench_receipt
        assert (workbench_root / workbench.WORKSHEET).read_bytes() == template_path.read_bytes()
        page = (workbench_root / workbench.HTML).read_text(encoding='utf-8')
        data_text = page.split('<script type="application/json" id="workbench-data">', 1)[1].split('</script>', 1)[0]
        workbench_data = json.loads(data_text)
        assert workbench_data['template'] == worksheet
        assert workbench_data['evidence_context'] == context
        assert [row['claim_reference'] for row in workbench_data['claims']] == [
            row['claim_reference'] for row in comparison['claims']]
        assert 'Which additional retained evidence is available?' in page
        assert 'Need further evidence before deciding.' not in page
        assert workbench_receipt['original_model_text_included_for_local_review_only']
        assert not workbench_receipt['workbench_is_authoritative_declaration']
        assert workbench_receipt['authoritative_local_declaration_validation_required']
        assert workbench.retain(*workbench_args, target=workbench_root,
                               expected=workbench_receipt[workbench.PIN], verify=True,
                               confirmed=True) == workbench_receipt
        # Select a single reviewed occurrence for another human-controlled
        # AI handoff. The other eligible occurrence is explicitly omitted,
        # not treated as rejected, resolved or automatically selected.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup as followup
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_operator as followupop
        followup_args = (compare_review_args, compare_review_root, compare_review_receipt[cmpreviewop.PIN])
        candidate_roster = followupop.candidates_preview(*followup_args, confirmed=True)
        assert candidate_roster['eligible_followup_occurrence_count'] == 2
        assert candidate_roster['ineligible_occurrence_count'] == 2
        assert candidate_roster['explicit_scope_still_required']
        assert [row['claim_reference'] for row in candidate_roster['candidates']] == exact_group
        human_request = 'Describe what further independently retained evidence would be needed.'
        followup_choices = followupop.choices_value(
            compare_review_summary[cmpreview.PIN], followup.MODES[1], [(exact_group[0], human_request)])
        followup_choices_path, followup_choices_pin = save(
            tmp_path / 'human-followup-selection.json', followup_choices)
        followup_scope_args = (*followup_args, followup_choices_path, followup_choices_pin)
        followup_scope = followupop.scope_preview(*followup_scope_args, confirmed=True)
        followup_scope_path, followup_scope_pin = save(tmp_path / 'private-followup-scope.json', followup_scope)
        followup_package_args = (*followup_args, followup_scope_path, followup_scope_pin, followupop.MAX_PACKAGE_BYTES)
        followup_receipt = followupop.package_preview(*followup_package_args, confirmed=True)
        assert followup_receipt['selected_claim_occurrence_count'] == 1
        assert followup_receipt['omitted_claim_occurrence_count'] == 3
        assert followup_receipt['human_followup_request_text_included']
        followup_root = tmp_path / 'retained-human-followup-worklist'
        assert followupop.package_retain(*followup_package_args, target=followup_root,
                                        expected=followup_receipt[followupop.PIN],
                                        confirmed=True) == followup_receipt
        followup_raw = (followup_root / followupop.CONTEXT).read_bytes()
        followup_value = json.loads(followup_raw)
        assert followup_value['original']['eligible_followup_occurrence_count'] == 2
        assert followup_value['omitted']['eligible_followup_occurrence_count'] == 1
        assert followup_value['followup_items'][0]['original_claim_reference'] == exact_group[0]
        assert followup_value['followup_items'][0]['human_followup_request'] == human_request
        assert set(followup_value['reference_roster']) == set(
            followup_value['followup_items'][0]['referenced_evidence_aliases'])
        assert b'Need further evidence before deciding.' not in followup_raw
        assert b'Candidate for a separate followup review.' not in followup_raw
        assert b'The retained package records a selected occurrence.' not in followup_raw
        assert all(followup_value[field] is False for field in followup.FALSE_FIELDS)
        # The external AI may return an evidence proposal, not source
        # evidence or authority to retrieve it. Preserve raw formatting
        # and validate exact item-local references against the worklist.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis as evidenceplan
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis_operator as evidenceplanop
        plan_response = json.loads((followup_root / followupop.WORKSHEET).read_bytes())
        assert plan_response['items'][0]['assessment'] is None
        plan_response['items'][0]['assessment'] = evidenceplan.STATES[1]
        plan_response['items'][0]['requests'] = [{
            'request_kind': evidenceplan.KINDS[0],
            'question': 'Which independent source observation is available?',
            'desired_evidence': 'A human-supplied source observation for the selected item.',
            'proposed_access_class': evidenceplan.ACCESS_CLASSES[0],
            'references': followup_value['followup_items'][0]['referenced_evidence_aliases'],
        }]
        plan_raw = json.dumps(plan_response, indent=2, ensure_ascii=False).encode('utf-8')
        plan_path = tmp_path / 'raw-followup-evidence-plan.json'
        plan_path.write_bytes(plan_raw)
        plan_path.chmod(0o600)
        plan_pin = sha256(plan_raw).hexdigest()
        plan_args = (followup_package_args, followup_root, followup_receipt[followupop.PIN],
                     plan_path, plan_pin, evidenceplanop.MAX_PACKAGE_BYTES)
        plan_receipt = evidenceplanop.preview(*plan_args, confirmed=True)
        assert plan_receipt['proposed_request_count'] == 1
        assert plan_receipt['selected_followup_item_count'] == 1
        assert not plan_receipt['actual_evidence_retrieved']
        assert not plan_receipt['source_queries_executed']
        assert not plan_receipt['raw_was_already_canonical']
        plan_root = tmp_path / 'retained-untrusted-evidence-plan'
        assert evidenceplanop.retain(*plan_args, target=plan_root,
                                    expected=plan_receipt[evidenceplanop.PIN],
                                    confirmed=True) == plan_receipt
        assert (plan_root / evidenceplanop.RAW).read_bytes() == plan_raw
        assert (plan_root / evidenceplanop.CANONICAL).read_bytes() == evidenceplan.canonical(plan_response)
        plan_validation = (plan_root / evidenceplanop.VALIDATION).read_bytes()
        assert b'Which independent source observation is available?' not in plan_validation
        assert b'A human-supplied source observation' not in plan_validation
        assert plan_path.read_bytes() == plan_raw
        assert set(item.name for item in plan_root.iterdir()) == set(evidenceplanop.LIMITS)
        # Manual collection is a separate human-selected draft. Neither
        # model questions nor private review reasons are copied into it.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review as requestreview
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review_operator as requestreviewop
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection as manual
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection_operator as manualop
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_intake_operator as intakeop
        inspection_args = (plan_args, plan_root, plan_receipt[evidenceplanop.PIN],
                           requestreviewop.MAX_INSPECTION_BYTES)
        inspection_files, inspection_receipt, review_local = requestreviewop._inspection(*inspection_args)
        inspection_root = tmp_path / 'private-evidence-request-inspection'
        inspection_root.mkdir(mode=0o700)
        for name, raw in inspection_files.items():
            (inspection_root / name).write_bytes(raw)
            (inspection_root / name).chmod(0o600)
        request_template = json.loads(inspection_files[requestreviewop.WORKSHEET])
        original_request = request_template['requests'][0]
        request_choices = [(original_request['request_reference'], original_request['untrusted_request_sha256'],
                            requestreview.STATES[3], 'Private reason for manual review.',
                            'Please provide a separately authorized retained source observation.')]
        request_declaration = requestreview.declaration(
            *review_local, template_pin=inspection_receipt['review_template_bytes_sha256'], choices=request_choices)
        request_decl_path, request_decl_pin = save(tmp_path / 'private-request-dispositions.json', request_declaration)
        request_review_args = (inspection_args, inspection_root, inspection_receipt[requestreviewop.INSPECTION_PIN],
                               request_decl_path, request_decl_pin, requestreviewop.MAX_PACKAGE_BYTES)
        request_files, request_receipt, request_summary = requestreviewop._package(*request_review_args)
        request_root = tmp_path / 'retained-request-review'
        request_root.mkdir(mode=0o700)
        for name, raw in request_files.items():
            (request_root / name).write_bytes(raw)
            (request_root / name).chmod(0o600)
        assert request_summary['manual_collection_candidate_count'] == 1
        manual_args = (request_review_args, request_root, request_receipt[requestreviewop.PIN])
        manual_scope = manual.scope(
            review_local, inspection_receipt['review_template_bytes_sha256'], request_declaration,
            request_decl_pin, request_summary, request_summary[requestreview.PIN], request_receipt[requestreviewop.PIN],
            [original_request['request_reference']])
        manual_scope_path, manual_scope_pin = save(tmp_path / 'private-manual-scope.json', manual_scope)
        manual_package_args = (*manual_args, manual_scope_path, manual_scope_pin, manualop.MAX_PACKAGE_BYTES)
        manual_files, manual_receipt, manual_value = manualop._package(*manual_package_args)
        manual_root = tmp_path / 'retained-manual-collection'
        manual_root.mkdir(mode=0o700)
        for name, raw in manual_files.items():
            (manual_root / name).write_bytes(raw)
            (manual_root / name).chmod(0o600)
        assert manual_receipt['original_selected_collection_count'] == 1
        assert b'Private reason for manual review.' not in manual_files[manualop.CONTEXT]
        assert b'Which independent source observation is available?' not in manual_files[manualop.CONTEXT]
        assert b'Please provide a separately authorized retained source observation.' in manual_files[manualop.CONTEXT]
        return_template = manual.return_template(manual_value, manual_value[manual.PIN], manual_receipt[manualop.PIN])
        return_template_path, return_template_pin = save(tmp_path / 'private-return-template.json', return_template)
        opaque = b'Human-supplied test bytes, not source-authenticated.\\x00'
        opaque_path = tmp_path / 'private-original-evidence.bin'
        opaque_path.write_bytes(opaque)
        opaque_path.chmod(0o600)
        artifact_index = intakeop.artifact_index(manual_receipt[manualop.PIN], [
            (opaque_path, sha256(opaque).hexdigest(), len(opaque), manual.ARTIFACT_KINDS[0])])
        artifact_index_path, artifact_index_pin = save(tmp_path / 'private-artifact-index.json', artifact_index)
        returned = return_template['returns'][0]
        returned_declaration = manual.return_declaration(
            manual_value, manual_value[manual.PIN], manual_receipt[manualop.PIN], return_template_pin,
            [manual.artifact(1, opaque, manual.ARTIFACT_KINDS[0])],
            [(returned['collection_reference'], returned['collection_item_sha256'], manual.RETURN_STATES[3],
              'Private return note.', [1])])
        returned_path, returned_pin = save(tmp_path / 'private-return-declaration.json', returned_declaration)
        intake_args = (manual_package_args, manual_root, manual_receipt[manualop.PIN],
                       return_template_path, return_template_pin, artifact_index_path, artifact_index_pin,
                       returned_path, returned_pin, intakeop.MAX_PACKAGE_BYTES)
        intake_files, intake_limits, intake_receipt, intake_summary = intakeop._package(*intake_args)
        assert intake_receipt['distinct_returned_artifact_count'] == 1
        assert intake_summary['supplied_unverified_item_count'] == 1
        assert intake_files[intakeop._name(1)] == opaque
        assert b'Private return note.' not in intake_files[intakeop.REPORT]
        assert str(opaque_path).encode() not in intake_files[intakeop.REPORT]
        assert not intake_receipt['returned_artifacts_source_authenticated']
        intake_root = tmp_path / 'retained-opaque-intake'
        intakeop.handoffop._write(intake_root, intake_files, intake_limits, False)
        assert (intake_root / intakeop._name(1)).read_bytes() == opaque
        # The opaque return is not implicitly shared. Select metadata
        # only; the raw binary containing a NUL remains in local custody.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff as evidencehandoff
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff_operator as evidencehandoffop
        selected_evidence = evidencehandoff.scope(
            intake_summary, intake_summary[manual.RETURN_PIN], [opaque], intake_receipt[intakeop.PIN],
            evidencehandoff.MODES[0], [('A001', ['M001'], None, None)])
        selected_path, selected_pin = save(tmp_path / 'selected-returned-evidence-scope.json', selected_evidence)
        selected_files, selected_receipt, selected_report = evidencehandoffop._package(
            intake_args, intake_root, intake_receipt[intakeop.PIN], selected_path, selected_pin,
            evidencehandoffop.MAX_PACKAGE_BYTES)
        assert selected_report['selected_distinct_membership_count'] == 1
        assert selected_report['selected_excerpt_byte_count'] == 0
        assert selected_report['unselected_artifact_byte_count'] == len(opaque)
        assert selected_report['evidence'][0]['untrusted_exact_excerpt_text'] is None
        assert opaque not in selected_files[evidencehandoffop.CONTEXT]
        assert b'Private return note.' not in selected_files[evidencehandoffop.CONTEXT]
        assert not selected_receipt['distribution_permission_granted']
        # Explicit human questions and exact metadata-only response import.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as returnedquestions
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator as returnedquestionsop
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis as returnedanalysis
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_operator as returnedanalysisop
        selected_root = tmp_path / 'retained-selected-returned-evidence'
        evidencehandoffop.handoffop._write(selected_root, selected_files, evidencehandoffop.LIMITS, False)
        selected_args = (intake_args, intake_root, intake_receipt[intakeop.PIN], selected_path, selected_pin,
                         evidencehandoffop.MAX_PACKAGE_BYTES)
        question_spec = returnedquestions.scope(
            selected_report, selected_report[evidencehandoff.PIN], selected_receipt[evidencehandoffop.PIN],
            [('M001', 'What further verification would be required?', ['E001'])])
        question_path, question_pin = save(tmp_path / 'private-question-scope.json', question_spec)
        question_args = (selected_args, selected_root, selected_receipt[evidencehandoffop.PIN],
                         question_path, question_pin, returnedquestionsop.MAX_PACKAGE_BYTES)
        question_files, question_receipt, question_value = returnedquestionsop._package(*question_args)
        question_root = tmp_path / 'retained-returned-evidence-questions'
        returnedquestionsop.handoffop._write(question_root, question_files, returnedquestionsop.LIMITS, False)
        response = json.loads(question_files[returnedquestionsop.WORKSHEET])
        response['questions'][0]['assessment'] = returnedanalysis.STATES[1]
        response['questions'][0]['claims'] = [{
            'kind': returnedanalysis.KINDS[0], 'text': 'Only metadata is available.',
            'evidence_references': ['E001'], 'quotes': []}]
        returned_analysis_raw = json.dumps(response, indent=2).encode('utf-8')
        returned_analysis_path = tmp_path / 'private-raw-returned-analysis.json'
        returned_analysis_path.write_bytes(returned_analysis_raw)
        returned_analysis_path.chmod(0o600)
        returned_analysis_pin = sha256(returned_analysis_raw).hexdigest()
        returned_analysis_args = (question_args, question_root, question_receipt[returnedquestionsop.PIN],
                                  returned_analysis_path, returned_analysis_pin, returnedanalysisop.MAX_PACKAGE_BYTES)
        returned_analysis_files, returned_analysis_receipt, returned_analysis_summary = (
            returnedanalysisop._material(*returned_analysis_args))
        assert returned_analysis_summary['selected_human_question_count'] == 1
        assert returned_analysis_summary['untrusted_claim_count'] == 1
        assert returned_analysis_summary['exact_quote_occurrence_count'] == 0
        assert not returned_analysis_summary['model_claim_semantically_verified']
        assert returned_analysis_files[returnedanalysisop.RAW] == returned_analysis_raw
        assert b'Only metadata is available.' not in returned_analysis_files[returnedanalysisop.VALIDATION]
        assert b'What further verification would be required?' not in returned_analysis_files[returnedanalysisop.VALIDATION]
        assert not returned_analysis_receipt['raw_was_already_canonical']
        # Compare actual independently retained raw imports of the
        # same originating question. Common question replay is real,
        # not mocked; the second import is independently reproduced.
        from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as returnedcompare
        from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator as returnedcompareop
        first_analysis_root = tmp_path / 'retained-first-returned-analysis'
        returnedanalysisop.handoffop._write(first_analysis_root, returned_analysis_files,
                                           returnedanalysisop.LIMITS, False)
        second_response = json.loads(returned_analysis_raw)
        second_response['questions'][0]['claims'][0]['text'] = 'Source contents remain unavailable.'
        second_analysis_raw = json.dumps(second_response, indent=4).encode('utf-8')
        second_analysis_path = tmp_path / 'private-second-raw-returned-analysis.json'
        second_analysis_path.write_bytes(second_analysis_raw)
        second_analysis_path.chmod(0o600)
        second_analysis_pin = sha256(second_analysis_raw).hexdigest()
        second_files, second_receipt, _ = returnedanalysisop.project(
            question_value, question_value[returnedquestions.PIN], question_receipt[returnedquestionsop.PIN],
            question_receipt['response_schema_bytes_sha256'], question_receipt['blank_response_bytes_sha256'],
            second_analysis_raw, second_analysis_pin, returnedanalysisop.MAX_PACKAGE_BYTES)
        second_analysis_root = tmp_path / 'retained-second-returned-analysis'
        returnedanalysisop.handoffop._write(second_analysis_root, second_files, returnedanalysisop.LIMITS, False)
        comparison_index = returnedcompareop.index(question_receipt[returnedquestionsop.PIN], [
            (returned_analysis_path, returned_analysis_pin, first_analysis_root,
             returned_analysis_receipt[returnedanalysisop.PIN], returnedanalysisop.MAX_PACKAGE_BYTES),
            (second_analysis_path, second_analysis_pin, second_analysis_root,
             second_receipt[returnedanalysisop.PIN], returnedanalysisop.MAX_PACKAGE_BYTES)])
        comparison_index_path, comparison_index_pin = save(
            tmp_path / 'private-returned-comparison-index.json', comparison_index)
        comparison_args = (question_args, question_root, question_receipt[returnedquestionsop.PIN],
                           comparison_index_path, comparison_index_pin, returnedcompareop.MAX_PACKAGE_BYTES)
        comparison_files, comparison_receipt, comparison_value = returnedcompareop._material(*comparison_args)
        assert comparison_value['supplied_response_count'] == 2
        assert comparison_value['distinct_canonical_response_count'] == 2
        assert comparison_value['assessment_category_relation_counts'][returnedcompare.RELATIONS[1]] == 1
        assert comparison_value['distinct_question_local_exact_claim_count'] == 2
        assert comparison_value['quote_occurrence_count'] == 0
        assert b'Only metadata is available.' not in comparison_files[returnedcompareop.REPORT]
        assert b'Source contents remain unavailable.' not in comparison_files[returnedcompareop.REPORT]
        assert not comparison_receipt['semantic_agreement_verified']
        # Exact custody manifest and relation counts must agree even if
        # the edited outer receipt is newly sealed and independently supplied.
        refresh_raw = {name: (fresh_append_root / name).read_bytes() for name in refreshappendop.LIMITS}
        for field in ('new_session_count', 'outside_previous_scope_count', 'explicitly_deferred_job_count'):
            edited = dict(refresh_raw)
            outer = json.loads(edited[refreshappendop.RECEIPT])
            outer[field] += 1
            reseal(outer, refreshappendop.PIN)
            edited[refreshappendop.RECEIPT] = integrityop.canonical(outer)
            with pytest.raises(ValueError):
                integrityop.project(integrityop.KINDS[2], edited, outer[refreshappendop.PIN],
                                    integrityop.MAX_INPUT_BYTES)
        # The retained refresh output is immutable: editing even a
        # single byte must invalidate the entire source-bound append.
        artifact = fresh_root / refreshop.SELECTION
        original_fresh = artifact.read_bytes()
        artifact.write_bytes(original_fresh + b' ')
        try:
            with pytest.raises(ValueError):
                refreshappendop.preview(*fresh_append_args, confirmed=True)
        finally:
            artifact.write_bytes(original_fresh)
        # A retained all-defer result is valid but cannot produce append.
        source_deferred = custodyop.specification(custody.KINDS[0], multi[lineage.PIN], deferred_root,
            deferred_receipt[lineageviewop.PIN], lineageviewop.MAX_PACKAGE_BYTES,
            (review_scope_path, review_scope_pin, review_root, review_receipt[lineagerender.PIN],
             lineagerender.MAX_PACKAGE, deferred_path, deferred_pin))
        deferred_source_path, deferred_source_pin = save(tmp_path / 'multi-deferred-custody-source.json', source_deferred)
        with pytest.raises(ValueError):
            custodyop.preview(multi_args, deferred_source_path, deferred_source_pin,
                               lineageop.MAX_PACKAGE_BYTES, custodyop.MAX_PACKAGE_BYTES, confirmed=True)
        with pytest.raises(ValueError):
            lineageop.package_preview(*multi_args[:-1], latest_portfolio[portfolio.PIN],
                                       multi_selection, multi_selection_pin, lineageop.MAX_PACKAGE_BYTES,
                                       latest=latest, confirmed=True)
    finally:
        new_sources[1], new_binding_by_job[1] = old_source, old_binding
    available = reconcileop.candidates(reconcile_args, args[1], confirmed=True)
    choices = [(row['job_ordinal'], row['status_row_sha256']) for row in reversed(available['jobs'])]
    append_spec, append_preview = reconcileop.selection_preview(
        reconcile_args, args[1], initial[reconcile.PIN], choices, confirmed=True)
    append_path = tmp_path / 'handoff-append-selection.json'
    append_pin = append_preview['selection_bytes_sha256']
    assert reconcileop.selection_retain(reconcile_args, args[1], initial[reconcile.PIN], choices,
                                         target=append_path, expected=append_pin, confirmed=True) == append_preview
    appended_receipt = reconcileop.package_preview(reconcile_args, args[1], append_path, append_pin,
                                                   confirmed=True)
    assert appended_receipt['newly_retained_job_ordinals'] == [2, 1]
    assert appended_receipt['new_session_count'] == 2
    appended_root = tmp_path / 'handoff-appended-coverage'
    assert reconcileop.package_retain(reconcile_args, args[1], append_path, append_pin,
                                      target=appended_root, expected=appended_receipt[reconcileop.PIN],
                                      confirmed=True) == appended_receipt
    assert reconcileop.package_retain(reconcile_args, args[1], append_path, append_pin,
                                      target=appended_root, expected=appended_receipt[reconcileop.PIN],
                                      verify=True, confirmed=True) == appended_receipt
    retained_index = json.loads((appended_root / portfolioop.INDEX).read_bytes())
    assert retained_index['sessions'][:len(base_index['sessions'])] == base_index['sessions']
    assert retained_index['sessions'][-2]['session_bytes_sha256'] == new_binding_by_job[2][1]
    assert retained_index['sessions'][-1]['session_bytes_sha256'] == new_binding_by_job[1][1]
    assert not appended_receipt['previous_index_modified']
    assert set(path.name for path in appended_root.iterdir()) == set(reconcileop.LIMITS)
    with pytest.raises(ValueError):
        reconcileop.package_preview(reconcile_args, latest_portfolio[portfolio.PIN], append_path,
                                     append_pin, latest=latest, confirmed=True)
    with pytest.raises(ValueError):
        reconcileop.package_retain(reconcile_args, args[1], append_path, append_pin, target=trace_target,
                                      expected=appended_receipt[reconcileop.PIN], verify=True, confirmed=True)
    (appended_root / reconcileop.STATUS).write_bytes(b'{}')
    with pytest.raises(ValueError):
        reconcileop.package_retain(reconcile_args, args[1], append_path, append_pin,
                                      target=appended_root, expected=appended_receipt[reconcileop.PIN],
                                      verify=True, confirmed=True)
    (trace_target / 'trace-01.json').write_bytes(b'{}')
    with pytest.raises(ValueError):
        batchop.package_retain(trace_args, current[progress.PIN], trace_spec_path, trace_spec_pin,
                              target=trace_target, maximum=trace_maximum, output_pin=trace_receipt[batchop.PIN],
                              verify=True, confirmed=True)
    (target / 'blank-review-01.json').write_bytes(b'{}')
    with pytest.raises(ValueError):
        op.package_retain(params, spec_path, preview['selection_bytes_sha256'], target=target,
                          maximum=maximum, expected=receipt[op.PIN], verify=True, confirmed=True)


def test_handoff_review_queue_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-queue', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_review_progress_rejects_mismatched_review_assignment_and_binding(handoff_review_queue_material, tmp_path):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator as package
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session

    args, _, _ = handoff_review_queue_material
    result, payloads = queue._context(*args)
    choices = [(row['job_ordinal'], queue.digest(row), 'progress-' + str(row['job_ordinal']),
                'coordinator', '2026-01-11') for row in result['jobs']]
    spec = queue.selection(result, result[queue.PIN], choices)
    spec_pin = queue.digest(spec)
    prepared = queue.templates(result, result[queue.PIN], payloads, spec, spec_pin)
    descriptor = {'format': session.SPEC,
                  'paths': {key: str(tmp_path / ('original-' + key)) for key in session.PATHS},
                  'pins': {key: sha256(key.encode()).hexdigest() for key in session.PINS}}
    anchor, _ = session.arguments(descriptor, session.digest(descriptor))
    _, _, receipt = package._package(result, payloads, anchor, spec, spec_pin,
                                      tmp_path / 'review-package', package.MAX_BYTES)
    ordinal, _, _, _, value, blank = prepared[0]
    pin = review.digest(blank)
    reviewed = review.project(value, value[intake.PIN], blank, pin, {})
    binding = (ordinal, blank, pin, {}, reviewed[review.PIN])
    report = progress.project(prepared, receipt, receipt[package.PIN], [binding])
    assert progress.validate_report(prepared, receipt, receipt[package.PIN], [binding], report, report[progress.PIN]) == report
    assert report['job_state_counts'][progress.STATES[2]] == 1
    assert report['job_state_counts'][progress.STATES[0]] == 1
    wrong = deepcopy(blank)
    wrong['reviewer_label'] = 'another-reviewer'
    wrong_pin = review.digest(wrong)
    wrong_report = review.project(value, value[intake.PIN], wrong, wrong_pin, {})
    for entries in ([binding, binding],
                    [(ordinal, wrong, wrong_pin, {}, wrong_report[review.PIN])],
                    [(ordinal, blank, pin, {}, '0' * 64)],
                    [(3, blank, pin, {}, reviewed[review.PIN])]):
        with pytest.raises(ValueError):
            progress.project(prepared, receipt, receipt[package.PIN], entries)
    changed = deepcopy(report)
    changed['claims_with_dispositions_count'] += 1
    reseal(changed, progress.PIN)
    with pytest.raises(ValueError):
        progress.validate_report(prepared, receipt, receipt[package.PIN], [binding], changed, changed[progress.PIN])


def test_handoff_review_progress_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-progress', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_trace_batch_requires_explicit_job_and_candidate_identity(handoff_review_queue_material, tmp_path):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator as package
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop

    args, _, _ = handoff_review_queue_material
    result, payloads = queue._context(*args)
    choices = [(row['job_ordinal'], queue.digest(row), 'trace-' + str(row['job_ordinal']),
                'coordinator', '2026-01-11') for row in result['jobs']]
    spec = queue.selection(result, result[queue.PIN], choices)
    spec_pin = queue.digest(spec)
    prepared = queue.templates(result, result[queue.PIN], payloads, spec, spec_pin)
    descriptor = {'format': session.SPEC,
                  'paths': {key: str(tmp_path / ('original-' + key)) for key in session.PATHS},
                  'pins': {key: sha256(key.encode()).hexdigest() for key in session.PINS}}
    anchor, _ = session.arguments(descriptor, session.digest(descriptor))
    _, _, receipt = package._package(result, payloads, anchor, spec, spec_pin,
                                      tmp_path / 'review-package', package.MAX_BYTES)
    ordinal, selection, _, _, value, blank = prepared[0]
    pin = review.digest(blank)
    reviewed = review.project(value, value[intake.PIN], blank, pin, {})
    binding = (ordinal, blank, pin, {}, reviewed[review.PIN])
    report = progress.project(prepared, receipt, receipt[package.PIN], [binding])
    requested = args[5]
    context = (value, value[intake.PIN], requested, requested[questionop.PIN],
               selection, queue.digest(selection), blank, pin, {})
    contexts = {ordinal: context}
    candidate = batch.candidates(report, report[progress.PIN], contexts)['jobs'][0]
    valid = (ordinal, candidate['progress_row_sha256'], candidate['candidate_population_sha256'], [])
    for choices in ([], [valid, valid], [(2, *valid[1:])],
                    [(ordinal, '0' * 64, valid[2], [])],
                    [(ordinal, valid[1], '0' * 64, [])],
                    [(ordinal, valid[1], valid[2], None)]):
        with pytest.raises(ValueError):
            batch.specification(report, report[progress.PIN], contexts, choices)
    with pytest.raises(ValueError):
        batch.candidates(report, report[progress.PIN], {})
    spec = batch.specification(report, report[progress.PIN], contexts, [valid])
    spec_pin = batch.digest(spec)
    result, products = batch.project(report, report[progress.PIN], contexts, spec, spec_pin)
    assert result['selected_trace_job_count'] == 1
    assert result['explicit_association_count'] == 0
    assert products[0][2] == trace.project(*context, products[0][1], batch.digest(products[0][1]))
    assert batch.validate_report(report, report[progress.PIN], contexts, spec, spec_pin,
                                 result, result[batch.PIN]) == products
    altered = deepcopy(result)
    altered['coverage_modified'] = True
    reseal(altered, batch.PIN)
    with pytest.raises(ValueError):
        batch.validate_report(report, report[progress.PIN], contexts, spec, spec_pin,
                              altered, altered[batch.PIN])


def test_handoff_trace_batch_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-batch', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_traced_job_reconciliation_status_and_selection_require_exact_current_identity(parallel_plans):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile

    baseline, retained, new, requested, requested_pin, material, plans = parallel_plans
    report = portfolio.project(baseline, [], requested, requested_pin, material, plans)
    middle = portfolio.project(baseline, retained, requested, requested_pin, material, plans)
    final = portfolio.project(baseline, retained + new, requested, requested_pin, material, plans)
    jobs = []
    for ordinal, completion in enumerate(reversed(final['retained_arrival_order']), 1):
        keys = ('packet_sha256', 'supplement_sha256', 'selection_bytes_sha256',
                'clarification_intake_sha256', 'response_sha256', 'clarification_review_sha256', 'trace_sha256')
        jobs.append({'job_ordinal': ordinal, **{key: completion[key] for key in keys},
                     'session_bytes_sha256': sha256(('session-' + str(ordinal)).encode()).hexdigest(),
                     'trace_specification_bytes_sha256': sha256(('trace-' + str(ordinal)).encode()).hexdigest()})
    package_pin = 'a' * 64
    pending = reconcile.project(report, report[portfolio.PIN], package_pin, jobs)
    assert pending['pending_traced_job_count'] == 2
    intermediate = reconcile.project(middle, middle[portfolio.PIN], package_pin, jobs)
    assert [row['state'] for row in intermediate['jobs']] == [reconcile.STATES[0], reconcile.STATES[1]]
    complete = reconcile.project(final, final[portfolio.PIN], package_pin, jobs)
    assert complete['state_counts'][reconcile.STATES[1]] == 2
    assert complete['pending_traced_job_count'] == 0
    assert not complete['question_answered']
    chosen = [(row['job_ordinal'], reconcile.digest(row)) for row in reversed(pending['jobs'])]
    spec = reconcile.selection(pending, pending[reconcile.PIN], chosen)
    assert [row['job_ordinal'] for row in spec['selected_jobs']] == [2, 1]
    assert reconcile.validate_selection(pending, pending[reconcile.PIN], spec, reconcile.digest(spec)) == spec
    for invalid in ([], chosen + chosen, [(1, '0' * 64)], [(3, chosen[0][1])]):
        with pytest.raises(ValueError):
            reconcile.selection(pending, pending[reconcile.PIN], invalid)
    with pytest.raises(ValueError):
        reconcile.validate_selection(intermediate, intermediate[reconcile.PIN], spec, reconcile.digest(spec))
    with pytest.raises(ValueError):
        reconcile.project(report, '0' * 64, package_pin, jobs)
    for replacement in (jobs + jobs, list(reversed(jobs)), [{**jobs[0], 'supplement_sha256': '0' * 64}],
                        [{**jobs[0], 'selection_bytes_sha256': '0' * 64}]):
        with pytest.raises(ValueError):
            reconcile.project(report, report[portfolio.PIN], package_pin, replacement)


def test_handoff_reconcile_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-reconcile', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def partial_and_zero_claim_review_package(handoff_review_queue_material, tmp_path):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator as package
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session

    args, _, _ = handoff_review_queue_material
    pairs = args[8]
    raw_returns = []
    for ordinal, (packet, extra) in enumerate(pairs, 1):
        declaration = response.template(packet, packet[evidence.PIN], extra, extra[supplement.PIN])
        if ordinal == 1:
            ref = extra['items'][0]['observations'][0]['supplement_evidence_ref']
            declaration['items'][0].update(state='clarification_proposed', claims=[
                {'kind': 'identify_missing_evidence', 'text': 'First untrusted observation.',
                 'evidence_refs': [{'kind': 'incremental_supplement', 'evidence_ref': ref}]},
                {'kind': 'propose_human_review_question', 'text': 'Second untrusted observation.',
                 'evidence_refs': [{'kind': 'incremental_supplement', 'evidence_ref': ref}]}])
        raw = response.canonical(declaration)
        raw_returns.append((ordinal, raw, sha256(raw).hexdigest()))
    files, _, archive = returns.project(args[6], args[7], pairs, raw_returns, returns.MAX_BYTES)
    result, payloads = queue._context(*args[:9], archive, archive[returns.PIN], files)
    choices = [(row['job_ordinal'], queue.digest(row), 'partial-' + str(row['job_ordinal']),
                'coordinator', '2026-01-11') for row in result['jobs']]
    spec = queue.selection(result, result[queue.PIN], choices)
    pin = queue.digest(spec)
    prepared = queue.templates(result, result[queue.PIN], payloads, spec, pin)
    descriptor = {'format': session.SPEC,
                  'paths': {key: str(tmp_path / ('source-' + key)) for key in session.PATHS},
                  'pins': {key: sha256(key.encode()).hexdigest() for key in session.PINS}}
    anchor, _ = session.arguments(descriptor, session.digest(descriptor))
    _, _, receipt = package._package(result, payloads, anchor, spec, pin,
                                      tmp_path / 'review-package', package.MAX_BYTES)
    return prepared, receipt, receipt[package.PIN]


def test_progress_distinguishes_partial_dispositions_and_retained_zero_claim_response(partial_and_zero_claim_review_package):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress

    prepared, receipt, pin = partial_and_zero_claim_review_package
    assert receipt['selected_claim_count'] == 2
    assert receipt['selected_citation_count'] == 2
    first, second = prepared
    assert first[4]['claim_count'] == 2 and second[4]['claim_count'] == 0
    before = progress.project(prepared, receipt, pin, [])
    assert before['job_state_counts'][progress.STATES[0]] == 2
    assert before['retained_zero_claim_review_count'] == 0
    value, blank = first[4:]
    raw = b'Explicit local human reason for first claim.'
    reason = sha256(raw).hexdigest()
    row = blank['claims'][0]
    change1 = change(row, review.STATES[1], reason, (review.CITATION_STATES[1],))
    declared = review.apply_decisions(value, value[intake.PIN], blank, review.digest(blank), [change1])
    declared_pin = review.digest(declared)
    reviewed = review.project(value, value[intake.PIN], declared, declared_pin, {reason: raw})
    second_value, second_blank = second[4:]
    second_pin = review.digest(second_blank)
    second_review = review.project(second_value, second_value[intake.PIN], second_blank, second_pin, {})
    bindings = [(1, declared, declared_pin, {reason: raw}, reviewed[review.PIN]),
                (2, second_blank, second_pin, {}, second_review[review.PIN])]
    report = progress.project(prepared, receipt, pin, bindings)
    assert report['job_state_counts'][progress.STATES[3]] == 1
    assert report['job_state_counts'][progress.STATES[1]] == 1
    assert report['retained_zero_claim_review_count'] == 1
    assert report['unreviewed_claim_count'] == 1
    assert report['unreviewed_citation_count'] == 1
    assert report['jobs'][0]['claim_rows'][0]['declared_state'] == review.STATES[1]
    assert report['jobs'][0]['claim_rows'][1]['declared_state'] == review.STATES[0]
    assert not report['jobs'][1]['all_nonempty_claim_and_citation_dispositions_declared']
    assert report['trace_authoring_inputs_available_count'] == 2
    assert not report['question_answered']
    assert raw not in progress.canonical(report)
    remaining = declared['claims'][1]
    change2 = change(remaining, review.STATES[2], reason, (review.CITATION_STATES[2],))
    complete = review.apply_decisions(value, value[intake.PIN], declared, declared_pin, [change2])
    complete_pin = review.digest(complete)
    complete_review = review.project(value, value[intake.PIN], complete, complete_pin, {reason: raw})
    after = progress.project(prepared, receipt, pin,
                             [(1, complete, complete_pin, {reason: raw}, complete_review[review.PIN]), bindings[1]])
    assert after['job_state_counts'][progress.STATES[4]] == 1
    assert after['job_state_counts'][progress.STATES[1]] == 1
    assert after['claims_with_dispositions_count'] == 2
    assert after['citations_with_dispositions_count'] == 2
    assert after['jobs'][0]['unique_reason_count'] == 1
    assert after['nonempty_jobs_with_all_dispositions_declared_count'] == 1
    assert not after['source_truth_verified']
    assert not after['coverage_modified']


def test_review_progress_missing_bindings_never_count_blank_zero_claim_review(partial_and_zero_claim_review_package):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress

    prepared, receipt, pin = partial_and_zero_claim_review_package
    value, blank = prepared[0][4:]
    declaration_pin = review.digest(blank)
    reviewed = review.project(value, value[intake.PIN], blank, declaration_pin, {})
    report = progress.project(prepared, receipt, pin, [(1, blank, declaration_pin, {}, reviewed[review.PIN])])
    assert report['jobs'][1]['state'] == progress.STATES[0]
    assert report['jobs'][1]['claim_count'] == 0
    assert report['jobs'][1]['citation_count'] == 0
    assert report['jobs'][1]['clarification_review_sha256'] is None
    assert not report['jobs'][1]['trace_authoring_inputs_available']
    assert report['retained_zero_claim_review_count'] == 0
    assert report['jobs_without_retained_review_binding_count'] == 1
    bad = deepcopy(receipt)
    bad['selected_claim_count'] += 1
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator as package
    reseal(bad, package.PIN)
    with pytest.raises(ValueError):
        progress.project(prepared, bad, bad[package.PIN], [])


def test_trace_batch_cli_associations_cannot_target_unselected_job():
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch_operator as batchop

    jobs = [('1', 'a' * 64, 'b' * 64)]
    assert batchop._choices(jobs, []) == [(1, 'a' * 64, 'b' * 64, [])]
    with pytest.raises(ValueError):
        batchop._choices(jobs + jobs, [])
    with pytest.raises(ValueError):
        batchop._choices(jobs, [('2', 'a' * 64, 'b' * 64, 'c' * 64, 'd' * 64, 'inspect_together')])


@pytest.fixture
def retained_progress_history(partial_and_zero_claim_review_package):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress

    prepared, receipt, pin = partial_and_zero_claim_review_package
    before = progress.project(prepared, receipt, pin, [])
    value, blank = prepared[0][4:]
    raw = b'Explicit local human reason for this disposition.'
    reason = sha256(raw).hexdigest()
    first = change(blank['claims'][0], review.STATES[1], reason, (review.CITATION_STATES[1],))
    partial = review.apply_decisions(value, value[intake.PIN], blank, review.digest(blank), [first])
    partial_pin = review.digest(partial)
    partial_report = review.project(value, value[intake.PIN], partial, partial_pin, {reason: raw})
    second_value, second_blank = prepared[1][4:]
    second_pin = review.digest(second_blank)
    zero = review.project(second_value, second_value[intake.PIN], second_blank, second_pin, {})
    partial_binding = (1, partial, partial_pin, {reason: raw}, partial_report[review.PIN])
    zero_binding = (2, second_blank, second_pin, {}, zero[review.PIN])
    middle = progress.project(prepared, receipt, pin, [partial_binding, zero_binding])
    second = change(partial['claims'][1], review.STATES[2], reason, (review.CITATION_STATES[2],))
    complete = review.apply_decisions(value, value[intake.PIN], partial, partial_pin, [second])
    complete_pin = review.digest(complete)
    complete_report = review.project(value, value[intake.PIN], complete, complete_pin, {reason: raw})
    final = progress.project(prepared, receipt, pin, [
        (1, complete, complete_pin, {reason: raw}, complete_report[review.PIN]), zero_binding])
    missing = progress.project(prepared, receipt, pin, [zero_binding])
    return before, middle, final, missing


def _progress_history_pairs(reports):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
    return [(value, value[progress.PIN]) for value in reports]


def test_progress_history_preserves_missing_zero_and_changed_dispositions(retained_progress_history):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history

    before, middle, final, missing = retained_progress_history
    pairs = _progress_history_pairs([before, middle, final, missing, final, final])
    original = deepcopy(pairs)
    report = history.project(pairs)
    assert pairs == original
    assert report['snapshot_count'] == 6
    assert report['distinct_progress_artifact_count'] == 4
    assert report['transition_count'] == 5
    assert report['claim_count'] == report['citation_count'] == 2
    assert report['prepared_job_count'] == 2
    assert report['comparison_basis'] == 'retained_progress_artifacts_only'
    assert report['missing_binding_does_not_establish_revocation']
    assert all(report[field] is False for field in history.FALSE_FIELDS)
    added, changed, lost, restored, repeated = report['transitions']
    assert added['job_transition_counts']['binding_added'] == 2
    assert added['claim_transition_counts']['binding_added'] == 2
    assert added['jobs'][1]['after_state'] == 'retained_zero_claim_review'
    assert added['jobs'][1]['changed_claim_rows'] == []
    assert changed['job_transition_counts']['retained_review_identity_changed'] == 1
    assert changed['claim_transition_counts']['state_and_citation_count_changed'] == 1
    assert changed['jobs'][0]['unreviewed_claim_count_delta'] == -1
    assert changed['jobs'][0]['unreviewed_citation_count_delta'] == -1
    assert changed['jobs'][0]['citation_state_count_deltas']['declared_insufficient'] == 1
    assert lost['job_transition_counts']['binding_no_longer_supplied'] == 1
    assert lost['claim_transition_counts']['binding_no_longer_supplied'] == 2
    assert restored['job_transition_counts']['binding_added'] == 1
    assert repeated['identical_retained_artifact']
    assert repeated['job_transition_counts']['unchanged'] == 2
    assert not repeated['jobs'][0]['changed_claim_rows']
    assert history.digest({k: v for k, v in report.items() if k != history.PIN}) == report[history.PIN]
    assert history.project(pairs) == report
    assert b'Explicit local human reason' not in history.canonical(report)


@pytest.mark.parametrize('which', [
    'unsafe_flag', 'extra_field', 'job_total', 'claim_count', 'citation_total',
    'reason_count', 'wrong_state', 'unknown_claim_state', 'duplicate_claim',
    'wrong_claim_flag', 'duplicate_supplement', 'changed_source', 'changed_frozen_claim',
    'changed_prepared_package', 'forged_missing_binding', 'reordered_jobs',
])
def test_progress_history_rejects_resealed_inconsistent_or_foreign_artifacts(retained_progress_history, which):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history

    before, middle, _, _ = retained_progress_history
    bad = deepcopy(middle)
    first, second = bad['jobs']
    if which == 'unsafe_flag':
        bad['execution_authorized'] = True
    elif which == 'extra_field':
        bad['extra'] = None
    elif which == 'job_total':
        bad['prepared_job_count'] += 1
    elif which == 'claim_count':
        first['claim_count'] += 1
    elif which == 'citation_total':
        first['claim_rows'][0]['unreviewed_citation_count'] = 1
    elif which == 'reason_count':
        first['unique_reason_count'] = 0
    elif which == 'wrong_state':
        first['state'] = progress.STATES[4]
    elif which == 'unknown_claim_state':
        first['claim_rows'][0]['declared_state'] = 'not-a-state'
    elif which == 'duplicate_claim':
        first['claim_rows'][1] = deepcopy(first['claim_rows'][0])
    elif which == 'wrong_claim_flag':
        first['claim_rows'][0]['human_declaration_row_supplied'] = False
    elif which == 'duplicate_supplement':
        second['supplement_sha256'] = first['supplement_sha256']
    elif which == 'changed_source':
        first['session_bytes_sha256'] = 'a' * 64
    elif which == 'changed_frozen_claim':
        first['claim_rows'][0]['original_claim_row_sha256'] = 'b' * 64
    elif which == 'changed_prepared_package':
        bad['prepared_review_package_sha256'] = 'c' * 64
    elif which == 'forged_missing_binding':
        first['retained_review_supplied'] = False
    elif which == 'reordered_jobs':
        bad['jobs'].reverse()
    reseal(bad, progress.PIN)
    with pytest.raises(ValueError):
        history.project(_progress_history_pairs([before, bad]))


def test_progress_history_rejects_reused_review_identity_even_after_missing_binding(retained_progress_history):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history

    _, middle, final, missing = retained_progress_history
    forged = deepcopy(final)
    forged['jobs'][0]['clarification_review_sha256'] = middle['jobs'][0]['clarification_review_sha256']
    reseal(forged, progress.PIN)
    with pytest.raises(ValueError, match='conflicting retained rows'):
        history.project(_progress_history_pairs([middle, missing, forged]))


def test_progress_history_pagination_uses_exact_history_and_preserves_denominators(retained_progress_history):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history

    pairs = _progress_history_pairs(retained_progress_history)
    report = history.project(pairs)
    first = history.page(pairs, report[history.PIN], transition_ordinal=1, limit=1)
    second = history.page(pairs, report[history.PIN], transition_ordinal=1, offset=first['next_offset'], limit=1)
    whole = history.page(pairs, report[history.PIN], transition_ordinal=1, limit=100)
    assert first['matching_changed_claim_count'] == second['matching_changed_claim_count'] == 2
    assert first['rows'] + second['rows'] == whole['rows']
    assert first['next_offset'] == 1
    assert second['next_offset'] is None
    assert history.page(pairs, report[history.PIN], transition_ordinal=1, offset=2)['rows'] == []
    changed_only = history.page(pairs, report[history.PIN], transition_ordinal=2, changed_only=True)
    assert changed_only['matching_job_count'] == 1
    assert changed_only['matching_changed_claim_count'] == 1
    for invalid in ({'transition_ordinal': 0}, {'transition_ordinal': 4},
                    {'transition_ordinal': 1, 'offset': 3}, {'transition_ordinal': 1, 'limit': 0},
                    {'transition_ordinal': True}, {'transition_ordinal': 1, 'changed_only': 1}):
        with pytest.raises(ValueError):
            history.page(pairs, report[history.PIN], **invalid)
    with pytest.raises(ValueError):
        history.page(pairs, '0' * 64, transition_ordinal=1)
    with pytest.raises(ValueError):
        history.project([pairs[0]])
    with pytest.raises(ValueError):
        history.project([pairs[0]] * (history.MAX_SNAPSHOTS + 1))
    with pytest.raises(ValueError):
        history.project([pairs[0], (pairs[1][0], '0' * 64)])


def test_progress_history_private_artifact_round_trip_and_tamper(retained_progress_history, tmp_path):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history_operator as historyop

    bindings = []
    for ordinal, (value, logical) in enumerate(_progress_history_pairs(retained_progress_history), 1):
        path = tmp_path / ('progress-' + str(ordinal) + '.json')
        raw = history.canonical(value)
        path.write_bytes(raw)
        path.chmod(0o600)
        bindings.append((path, sha256(raw).hexdigest(), logical))
    before = [path.read_bytes() for path, _, _ in bindings]
    result = historyop.preview(bindings, confirmed=True)
    with pytest.raises(ValueError):
        historyop.preview(bindings)
    target = tmp_path / 'history.json'
    with pytest.raises(ValueError):
        historyop.retain(bindings, target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert historyop.retain(bindings, target=target, expected=result[history.PIN], confirmed=True) == result
    assert target.read_bytes() == history.canonical(result)
    assert historyop.retain(bindings, target=target, expected=result[history.PIN],
                            verify=True, confirmed=True) == result
    assert historyop.page(bindings, result[history.PIN], transition_ordinal=1,
                          limit=1, confirmed=True)['returned_count'] == 1
    with pytest.raises((ValueError, OSError)):
        historyop.retain(bindings, target=bindings[0][0], expected=result[history.PIN],
                         verify=True, confirmed=True)
    with pytest.raises((ValueError, OSError)):
        historyop.preview([bindings[0], bindings[0]], confirmed=True)
    assert [path.read_bytes() for path, _, _ in bindings] == before
    target.write_bytes(b'{}')
    with pytest.raises((ValueError, OSError)):
        historyop.retain(bindings, target=target, expected=result[history.PIN], verify=True, confirmed=True)
    bindings[0][0].write_bytes(b'{}')
    with pytest.raises((ValueError, OSError)):
        historyop.preview(bindings, confirmed=True)


def test_progress_history_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-history', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def exact_source_history_material(partial_and_zero_claim_review_package, tmp_path):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop

    prepared, receipt, pin = partial_and_zero_claim_review_package
    value, blank = prepared[0][4:]
    raw1, raw2 = b'First independently supplied human reason.', b'Second independently supplied human reason.'
    reason1, reason2 = sha256(raw1).hexdigest(), sha256(raw2).hexdigest()
    note_paths = {}
    for number, (note, raw) in enumerate(((reason1, raw1), (reason2, raw2)), 1):
        path = tmp_path / ('source-history-reason-%d.txt' % number)
        path.write_bytes(raw)
        path.chmod(0o600)
        note_paths[note] = path

    def observed(ordinal, value, blank, states, reason):
        if states is None:
            declared, reasons = blank, {}
        else:
            changes = [change(claim, review.STATES[1], reason, (state,))
                       for claim, state in zip(blank['claims'], states)]
            declared = review.apply_decisions(value, value[intake.PIN], blank, review.digest(blank), changes)
            reasons = {reason: raw1 if reason == reason1 else raw2}
        declared_pin = review.digest(declared)
        report = review.project(value, value[intake.PIN], declared, declared_pin, reasons)
        binding = (ordinal, declared, declared_pin, reasons, report[review.PIN])
        context = (value, value[intake.PIN], None, None, None, None, declared, declared_pin, reasons)
        return binding, context

    initial = progress.project(prepared, receipt, pin, [])
    left = observed(1, value, blank, (review.CITATION_STATES[1], review.CITATION_STATES[2]), reason1)
    right = observed(1, value, blank, (review.CITATION_STATES[2], review.CITATION_STATES[1]), reason2)
    same_citations = observed(1, value, blank, (review.CITATION_STATES[2], review.CITATION_STATES[1]), reason1)
    unreviewed = observed(1, value, blank, None, None)
    zero = observed(2, *prepared[1][4:], None, None)
    populations = [[], [left, zero], [right, zero], [same_citations, zero], [unreviewed, zero], [zero]]
    snapshots = []
    observed_files = []
    known = {}
    for population in populations:
        report = progress.project(prepared, receipt, pin, [entry[0] for entry in population])
        contexts = {entry[0][0]: entry[1] for entry in population}
        snapshots.append((report, report[progress.PIN], contexts))
        files = []
        for binding, _ in population:
            ordinal, declared, declared_pin, reasons, review_pin = binding
            if (ordinal, declared_pin) not in known:
                path, actual = save(tmp_path / ('source-history-declaration-%d-%s.json' % (ordinal, declared_pin)), declared)
                assert actual == declared_pin
                notes = op.reason_index(declared, declared_pin, [(key, note_paths[key]) for key in reasons])
                notes_path, notes_pin = save(tmp_path / ('source-history-notes-%d-%s.json' % (ordinal, declared_pin)), notes)
                known[(ordinal, declared_pin)] = (ordinal, path, declared_pin, notes_path, notes_pin, review_pin)
            files.append(known[(ordinal, declared_pin)])
        observed_files.append((report[progress.PIN], files))
    assert snapshots[0][0] == initial
    specification = historyop.specification(pin, observed_files)
    path, index_pin = save(tmp_path / 'exact-source-observations.json', specification)
    return snapshots, pin, path, index_pin, specification, observed_files, note_paths


def test_source_history_identifies_citation_changes_hidden_by_aggregate_counts(exact_source_history_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed

    snapshots, _, _, _, _, _, notes = exact_source_history_material
    original = deepcopy(snapshots)
    report = detailed.project(snapshots)
    assert snapshots == original
    assert report['snapshot_count'] == 6
    assert report['prepared_job_count'] == 2
    assert report['citation_count'] == report['known_citation_identity_count'] == 2
    assert report['unidentified_citation_count'] == 0
    assert report['reproduced_review_observation_count'] == 9
    assert all(report[key] is False for key in detailed.FALSE_FIELDS)
    added, swapped, reason_only, removed, missing = report['transitions']
    assert added['citation_transition_counts']['binding_added'] == 2
    assert added['reason_transition_counts']['not_comparable_missing_binding'] == 2
    assert added['exact_reason_changed_count'] == 0
    assert swapped['exact_citation_state_changed_count'] == 2
    assert swapped['citation_state_changes_in_jobs_with_unchanged_aggregate_counts'] == 2
    assert swapped['exact_reason_changed_count'] == 2
    assert swapped['reason_transition_counts']['reason_changed'] == 2
    assert reason_only['exact_citation_state_changed_count'] == 0
    assert reason_only['exact_reason_changed_count'] == 2
    assert reason_only['claim_transition_counts']['changed'] == 2
    assert removed['reason_transition_counts']['reason_removed'] == 2
    assert removed['exact_citation_state_changed_count'] == 2
    assert missing['citation_transition_counts']['binding_no_longer_supplied'] == 2
    assert missing['exact_citation_state_changed_count'] == 0
    assert missing['exact_reason_changed_count'] == 0
    for transition in report['transitions']:
        assert sum(transition['claim_transition_counts'].values()) == 2
        assert sum(transition['reason_transition_counts'].values()) == 2
        assert sum(transition['citation_transition_counts'].values()) == 2
    assert report['jobs'][1]['claim_count'] == 0
    assert report['jobs'][1]['observations_with_binding'] == 5
    assert report['jobs'][1]['citation_roster_observed']
    assert report['source_file_reproduction_claimed'] is False
    encoded = detailed.canonical(report)
    for pin, path in notes.items():
        assert pin.encode() not in encoded and path.read_bytes() not in encoded
        assert str(path).encode() not in encoded
    assert detailed.project(snapshots) == report


def test_source_history_missing_context_never_invents_original_citations(exact_source_history_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed

    snapshots = exact_source_history_material[0]
    result = detailed.project([snapshots[0], snapshots[-1]])
    assert result['known_citation_identity_count'] == 0
    assert result['unidentified_citation_count'] == result['citation_count'] == 2
    assert result['transitions'][0]['citation_transition_counts']['neither_binding_supplied'] == 2
    assert result['transitions'][0]['jobs'][0]['changed_claim_rows'] == []
    assert not result['jobs'][0]['citation_roster_observed']
    assert result['jobs'][1]['citation_roster_observed']


@pytest.mark.parametrize('which', [
    'missing', 'foreign', 'wrong_key_type', 'wrong_intake', 'wrong_declaration',
    'wrong_reason_bytes', 'wrong_reason_population', 'wrong_context_length',
    'wrong_progress_pin', 'foreign_report',
])
def test_source_history_refuses_unreproduced_or_foreign_review_contexts(exact_source_history_material, which):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed

    snapshots = deepcopy(exact_source_history_material[0][:3])
    value, pin, contexts = snapshots[1]
    ctx = list(contexts[1])
    if which == 'missing':
        del contexts[1]
    elif which == 'foreign':
        contexts[3] = contexts[1]
    elif which == 'wrong_key_type':
        contexts[True] = contexts.pop(1)
    elif which == 'wrong_intake':
        ctx[1] = 'a' * 64
        contexts[1] = ctx
    elif which == 'wrong_declaration':
        ctx[7] = 'b' * 64
        contexts[1] = ctx
    elif which == 'wrong_reason_bytes':
        key = next(iter(ctx[8]))
        ctx[8][key] = b'Changed'
        contexts[1] = ctx
    elif which == 'wrong_reason_population':
        ctx[8] = {}
        contexts[1] = ctx
    elif which == 'wrong_context_length':
        contexts[1] = ctx[:-1]
    elif which == 'wrong_progress_pin':
        snapshots[1] = (value, 'c' * 64, contexts)
    elif which == 'foreign_report':
        snapshots[1] = (snapshots[2][0], snapshots[2][1], contexts)
    with pytest.raises(ValueError):
        detailed.project(snapshots)


def test_source_history_pages_exact_citations_claims_and_reasons(exact_source_history_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed

    result = detailed.project(exact_source_history_material[0])
    pin = result[detailed.PIN]
    first = detailed.page(result, pin, transition_ordinal=2, limit=1)
    second = detailed.page(result, pin, transition_ordinal=2, offset=first['next_offset'], limit=1)
    all_rows = detailed.page(result, pin, transition_ordinal=2)
    assert first['matching_changed_row_count'] == second['matching_changed_row_count'] == 2
    assert first['rows'] + second['rows'] == all_rows['rows']
    assert second['next_offset'] is None
    assert {row['before_state'] for row in all_rows['rows']} == {review.CITATION_STATES[1], review.CITATION_STATES[2]}
    assert all(row['before_state'] != row['after_state'] for row in all_rows['rows'])
    assert detailed.page(result, pin, transition_ordinal=2, job_ordinal=2)['matching_changed_row_count'] == 0
    assert detailed.page(result, pin, transition_ordinal=2, mode='claims')['matching_changed_row_count'] == 2
    assert detailed.page(result, pin, transition_ordinal=3, mode='citations')['matching_changed_row_count'] == 0
    reason_rows = detailed.page(result, pin, transition_ordinal=3, mode='reasons')
    assert all(row['reason_transition'] == 'reason_changed' for row in reason_rows['rows'])
    assert detailed.page(result, pin, transition_ordinal=1)['matching_changed_row_count'] == 0
    assert detailed.page(result, pin, transition_ordinal=1, include_binding_changes=True)['matching_changed_row_count'] == 2
    assert detailed.page(result, pin, transition_ordinal=5, include_binding_changes=True)['matching_changed_row_count'] == 2
    assert detailed.page(result, pin, transition_ordinal=5, mode='reasons')['matching_changed_row_count'] == 0
    assert detailed.page(result, pin, transition_ordinal=5, mode='reasons', include_binding_changes=True)['matching_changed_row_count'] == 2
    for bad in ({'transition_ordinal': 0}, {'transition_ordinal': 6}, {'transition_ordinal': 2, 'job_ordinal': 3},
                {'transition_ordinal': 2, 'mode': 'anything'}, {'transition_ordinal': 2, 'offset': 3},
                {'transition_ordinal': 2, 'limit': True}, {'transition_ordinal': 2, 'include_binding_changes': 1}):
        with pytest.raises(ValueError):
            detailed.page(result, pin, **bad)
    with pytest.raises(ValueError):
        detailed.page(result, '0' * 64, transition_ordinal=2)


@pytest.mark.parametrize('which', ['foreign_package', 'wrong_ordinal', 'missing_digest',
                                   'relative_path', 'duplicate_job', 'reversed_jobs',
                                   'unexpected_field', 'too_few_observations', 'too_many_observations'])
def test_exact_source_history_index_refuses_invalid_observations(exact_source_history_material, which):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop

    _, pin, _, _, original, _, _ = exact_source_history_material
    value = deepcopy(original)
    if which == 'foreign_package':
        value['prepared_review_package_sha256'] = '0' * 64
    elif which == 'wrong_ordinal':
        value['observations'][1]['observation_ordinal'] = 1
    elif which == 'missing_digest':
        value['observations'][1]['reviews'][0]['declaration_bytes_sha256'] = None
    elif which == 'relative_path':
        value['observations'][1]['reviews'][0]['declaration_path'] = 'relative.json'
    elif which == 'duplicate_job':
        value['observations'][1]['reviews'].append(deepcopy(value['observations'][1]['reviews'][0]))
    elif which == 'reversed_jobs':
        value['observations'][1]['reviews'].reverse()
    elif which == 'unexpected_field':
        value['observations'][1]['reviews'][0]['reviewer_name'] = 'unexpected'
    elif which == 'too_few_observations':
        value['observations'] = value['observations'][:1]
    elif which == 'too_many_observations':
        value['observations'] *= 3
    with pytest.raises(ValueError):
        historyop.validate_specification(value, historyop.digest(value), pin)


def test_exact_source_history_preflight_guards_shared_paths_and_rereads_inputs(exact_source_history_material, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop

    _, pin, path, index_pin, spec, bindings, note_paths = exact_source_history_material
    parsed = historyop.validate_specification(spec, index_pin, pin)
    observed, paths = historyop._preflight(parsed, path, [])
    assert len(observed) == len(bindings)
    assert len(paths) == len(set(paths))
    assert set(note_paths.values()) <= set(paths)
    assert all(item[0] == 'reason' for name, item in paths.items() if name in note_paths.values())
    historyop._repeat(path, path.read_bytes(), paths)
    with pytest.raises((ValueError, OSError)):
        historyop._preflight(parsed, path, [next(iter(note_paths.values()))])
    with pytest.raises((ValueError, OSError)):
        historyop._preflight(parsed, path, [path])
    reason = next(iter(note_paths.values()))
    raw = reason.read_bytes()
    reason.write_bytes(b'Tampered reason')
    with pytest.raises((ValueError, OSError)):
        historyop._repeat(path, path.read_bytes(), paths)
    with pytest.raises((ValueError, OSError)):
        historyop._preflight(parsed, path, [])
    reason.write_bytes(raw)
    original = path.read_bytes()
    path.write_bytes(b'{}')
    with pytest.raises((ValueError, OSError)):
        historyop._repeat(path, original, paths)


def test_exact_source_history_operator_round_trip_and_exact_context_guards(exact_source_history_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress_operator as progressop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop

    snapshots, pin, path, index_pin, _, bindings, _ = exact_source_history_material
    calls = []
    observed = {value[0]: (snapshot, value[1]) for snapshot, value in zip(snapshots, bindings)}
    def material(args, current, selection_path, selection_pin, package_root, package_pin,
                 maximum, reviews, extras, *, include_contexts):
        assert args == ('original-source',) and package_pin == pin
        assert current is None and include_contexts
        assert path in extras
        matches = [(s, b) for s, b in observed.values() if list(b) == list(reviews)]
        assert len(matches) == 1
        snapshot, local = matches[0]
        assert all(row[1] not in extras and row[3] not in extras for row in local)
        calls.append(tuple(extras))
        return snapshot[0], snapshot[2], {}
    monkeypatch.setattr(progressop, '_material', material)
    params = (('original-source',), tmp_path / 'selection', 'a' * 64,
              tmp_path / 'prepared', pin, 1000000, path, index_pin)
    result = historyop.preview(*params, confirmed=True)
    assert len(calls) == len(snapshots)
    assert result['source_history'] == detailed.project(snapshots)
    assert result['source_bound_progress_reproduced_for_each_observation']
    assert result['original_review_inputs_reread_after_comparison']
    assert not result['cross_observation_atomic_snapshot_established']
    output = tmp_path / 'source-history.json'
    assert historyop.retain(*params, target=output, expected=result[historyop.PIN], confirmed=True) == result
    assert historyop.retain(*params, target=output, expected=result[historyop.PIN], verify=True, confirmed=True) == result
    assert output.read_bytes() == historyop.canonical(result)
    assert str(tmp_path).encode() not in output.read_bytes()
    assert historyop.page(*params, expected=result[historyop.PIN], transition_ordinal=2,
                          limit=1, confirmed=True)['page']['returned_count'] == 1
    assert any(output in call for call in calls)
    with pytest.raises(ValueError):
        historyop.preview(*params)
    with pytest.raises(ValueError):
        historyop.page(*params, expected='0' * 64, transition_ordinal=2, confirmed=True)
    with pytest.raises((ValueError, OSError)):
        historyop.retain(*params, target=path, expected=result[historyop.PIN], verify=True, confirmed=True)
    output.write_bytes(b'{}')
    with pytest.raises((ValueError, OSError)):
        historyop.retain(*params, target=output, expected=result[historyop.PIN], verify=True, confirmed=True)


def test_exact_source_history_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-source-history', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_source_history_review_package_explicit_scope_and_disclosure(exact_source_history_material):
    import csv
    from io import StringIO
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render as render

    report = detailed.project(exact_source_history_material[0])
    expected = report[detailed.PIN]
    for mode in render.MODES:
        spec = render.specification(report, expected, [2, 3], [1], mode)
        pin = render.digest(spec)
        files, receipt = render.project(report, expected, spec, pin, render.MAX_PACKAGE_BYTES)
        summary = json.loads(files[render.SUMMARY])
        assert summary['selected_job_observation_count'] == 2
        assert summary['original_job_observation_count'] == 10
        assert summary['omitted_job_observation_count'] == 8
        assert summary['selected_changed_claim_observation_count'] == 4
        assert summary['selected_changed_citation_observation_count'] == 2
        assert summary['selected_frozen_claim_observation_count'] == 4
        assert summary['selected_frozen_citation_observation_count'] == 4
        assert summary['original_changed_claim_observation_count'] == 10
        assert summary['omitted_changed_claim_observation_count'] == 6
        assert summary['original_changed_citation_observation_count'] == 8
        assert summary['omitted_changed_citation_observation_count'] == 6
        assert receipt[render.PIN] == render.digest({k: v for k, v in receipt.items() if k != render.PIN})
        assert set(files) == {row['name'] for row in receipt['files']} | {render.RECEIPT}
        for row in receipt['files']:
            assert len(files[row['name']]) == row['byte_count']
            assert sha256(files[row['name']]).hexdigest() == row['bytes_sha256']
        assert render.project(report, expected, spec, pin, render.MAX_PACKAGE_BYTES) == (files, receipt)
        csv_rows = list(csv.DictReader(StringIO(files[render.JOBS].decode())))
        assert [row['transition_ordinal'] for row in csv_rows] == ['2', '3']
        assert [row['exact_citation_state_changed_count'] for row in csv_rows] == ['2', '0']
        assert [row['exact_reason_changed_count'] for row in csv_rows] == ['2', '2']
        html = files[render.HTML]
        assert b'Content-Security-Policy' in html and b'<script' not in html
        assert b'http://' not in html and b'https://' not in html
        assert b'Missing review bindings do not establish revocation' in html
        all_bytes = b''.join(files.values())
        for note, path in exact_source_history_material[-1].items():
            assert note.encode() not in all_bytes and path.read_bytes() not in all_bytes
            assert str(path).encode() not in all_bytes
        one_claim = report['transitions'][1]['jobs'][0]['changed_claim_rows'][0]
        if mode == render.MODES[0]:
            assert set(files) == {render.SUMMARY, render.HTML, render.JOBS, render.RECEIPT}
            assert summary['exported_claim_detail_count'] == summary['exported_citation_detail_count'] == 0
            assert not summary['private_claim_and_citation_identifiers_included']
            assert one_claim['claim_sha256'].encode() not in all_bytes
        else:
            assert summary['exported_claim_detail_count'] == 4
            assert summary['exported_citation_detail_count'] == 2
            assert summary['private_claim_and_citation_identifiers_included']
            assert one_claim['claim_sha256'].encode() in all_bytes
            assert len(list(csv.DictReader(StringIO(files[render.CLAIMS].decode())))) == 4
            assert len(list(csv.DictReader(StringIO(files[render.CITATIONS].decode())))) == 2
        assert all(receipt[field] is False for field in detailed.FALSE_FIELDS)
        with pytest.raises(ValueError):
            render.project(report, expected, spec, pin, 1)


@pytest.mark.parametrize('which', ['foreign_history', 'out_of_range_transition', 'duplicate_transition',
                                   'unordered_transition', 'out_of_range_job', 'duplicate_job',
                                   'boolean_job', 'empty_scope', 'bad_disclosure'])
def test_source_history_review_scope_refuses_invalid_or_stale_selection(exact_source_history_material, which):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render as render

    report = detailed.project(exact_source_history_material[0])
    expected, transitions, jobs, mode = report[detailed.PIN], [2, 3], [1], render.MODES[0]
    if which == 'foreign_history':
        expected = '0' * 64
    elif which == 'out_of_range_transition':
        transitions = [6]
    elif which == 'duplicate_transition':
        transitions = [2, 2]
    elif which == 'unordered_transition':
        transitions = [3, 2]
    elif which == 'out_of_range_job':
        jobs = [3]
    elif which == 'duplicate_job':
        jobs = [1, 1]
    elif which == 'boolean_job':
        jobs = [True]
    elif which == 'empty_scope':
        jobs = []
    elif which == 'bad_disclosure':
        mode = 'all_private'
    with pytest.raises(ValueError):
        render.specification(report, expected, transitions, jobs, mode)


@pytest.mark.parametrize('which', ['unsafe_flag', 'wrong_denominator', 'wrong_transition_order',
                                   'wrong_job_order', 'missing_claim', 'missing_citation',
                                   'wrong_reason_count', 'unsafe_citation_state', 'unsafe_claim_identity',
                                   'changed_binding_flag', 'wrong_job_digest'])
def test_source_history_review_renderer_refuses_resealed_inconsistent_rows(exact_source_history_material, which):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render as render

    report = detailed.project(exact_source_history_material[0])
    transition = report['transitions'][1]
    job = transition['jobs'][0]
    claim = job['changed_claim_rows'][0]
    citation = claim['changed_citations'][0]
    if which == 'unsafe_flag':
        report['external_distribution_authorized'] = True
    elif which == 'wrong_denominator':
        report['citation_count'] += 1
    elif which == 'wrong_transition_order':
        transition['transition_ordinal'] = 1
    elif which == 'wrong_job_order':
        transition['jobs'].reverse()
    elif which == 'missing_claim':
        job['changed_claim_rows'].pop()
    elif which == 'missing_citation':
        claim['changed_citations'].pop()
    elif which == 'wrong_reason_count':
        job['exact_reason_changed_count'] = 0
    elif which == 'unsafe_citation_state':
        citation['after_state'] = '=IMPORTDATA("https://example.com")'
    elif which == 'unsafe_claim_identity':
        claim['claim_sha256'] = '<script>alert(1)</script>'
    elif which == 'changed_binding_flag':
        job['before_binding_supplied'] = False
    elif which == 'wrong_job_digest':
        job['supplement_sha256'] = '0' * 64
    reseal(report, detailed.PIN)
    with pytest.raises(ValueError):
        render.specification(report, report[detailed.PIN], [2], [1], render.MODES[1])


def test_source_history_review_package_exact_scope_guard_and_budget(exact_source_history_material, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render as render

    report = detailed.project(exact_source_history_material[0])
    pin = report[detailed.PIN]
    spec = render.specification(report, pin, [2], [1], render.MODES[1])
    scope_pin = render.digest(spec)
    with pytest.raises(ValueError):
        render.project(report, pin, spec, '0' * 64, render.MAX_PACKAGE_BYTES)
    changed = deepcopy(spec)
    changed['job_ordinals'] = [2]
    with pytest.raises(ValueError):
        render.project(report, pin, changed, scope_pin, render.MAX_PACKAGE_BYTES)
    monkeypatch.setattr(render, 'MAX_DETAIL_ROWS', 1)
    with pytest.raises(ValueError):
        render.project(report, pin, spec, scope_pin, render.MAX_PACKAGE_BYTES)
    summary = render.specification(report, pin, [2], [1], render.MODES[0])
    files, _ = render.project(report, pin, summary, render.digest(summary), render.MAX_PACKAGE_BYTES)
    assert render.CLAIMS not in files
    for value in ('=1+1', '+1', '-1', '@cmd', '\t=1', '<script>', 'arbitrary text', -1, 1.5):
        with pytest.raises(ValueError):
            render._cell(value)


def test_source_history_review_package_operator_round_trip(exact_source_history_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render as render
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render_operator as renderop

    snapshots, pin, path, index_pin, _, _, _ = exact_source_history_material
    report = detailed.project(snapshots)
    wrapper = {'source_history': report, 'source_history_sha256': report[detailed.PIN],
               'observation_index_bytes_sha256': index_pin}
    wrapper[historyop.PIN] = historyop.digest(wrapper)
    expected = wrapper[historyop.PIN]
    calls = []
    def material(args, current, selection_path, selection_pin, package_root, package_pin,
                 maximum, index_path, actual_index_pin, extras=()):
        assert args == ('original-source',) and package_pin == pin
        assert index_path == path and actual_index_pin == index_pin and current is None
        calls.append(tuple(extras))
        return wrapper
    monkeypatch.setattr(historyop, '_material', material)
    params = (('original-source',), tmp_path / 'selection', 'a' * 64,
              tmp_path / 'prepared', pin, 1000000, path, index_pin)
    spec, preview = renderop.scope_preview(params, expected, [2, 3], [1], render.MODES[1], confirmed=True)
    scope_path = tmp_path / 'rendered-source-scope.json'
    scope_pin = preview['scope_bytes_sha256']
    assert renderop.scope_retain(params, expected, [2, 3], [1], render.MODES[1], target=scope_path,
                                 expected_scope=scope_pin, confirmed=True) == preview
    assert scope_path.read_bytes() == render.canonical(spec)
    assert renderop.scope_retain(params, expected, [2, 3], [1], render.MODES[1], target=scope_path,
                                 expected_scope=scope_pin, verify=True, confirmed=True) == preview
    maximum = render.MAX_PACKAGE_BYTES
    receipt = renderop.package_preview(params, expected, scope_path, scope_pin, maximum, confirmed=True)
    target = tmp_path / 'source-history-review'
    assert renderop.package_retain(params, expected, scope_path, scope_pin, maximum, target=target,
                                   output_pin=receipt[renderop.PIN], confirmed=True) == receipt
    assert renderop.package_retain(params, expected, scope_path, scope_pin, maximum, target=target,
                                   output_pin=receipt[renderop.PIN], verify=True, confirmed=True) == receipt
    assert len(list(target.iterdir())) == 7
    assert receipt['source_bound_progress_reproduced_for_each_observation']
    assert not receipt['cross_observation_atomic_snapshot_established']
    assert not receipt['execution_authorized']
    assert any(scope_path in call and target in call for call in calls)
    assert (target / renderop.RECEIPT).read_bytes() == render.canonical(receipt)
    with pytest.raises(ValueError):
        renderop.package_preview(params, '0' * 64, scope_path, scope_pin, maximum, confirmed=True)
    with pytest.raises(ValueError):
        renderop.package_preview(params, expected, scope_path, scope_pin, maximum)
    extra = target / 'unlisted.txt'
    extra.write_text('Unexpected file')
    with pytest.raises((ValueError, OSError)):
        renderop.package_retain(params, expected, scope_path, scope_pin, maximum, target=target,
                                output_pin=receipt[renderop.PIN], verify=True, confirmed=True)
    extra.unlink()
    (target / render.HTML).write_bytes(b'<html>Changed</html>')
    with pytest.raises((ValueError, OSError)):
        renderop.package_retain(params, expected, scope_path, scope_pin, maximum, target=target,
                                output_pin=receipt[renderop.PIN], verify=True, confirmed=True)


def test_source_history_review_renderer_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-source-history-render', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def _source_history_guard_status(snapshot, states=None, capacity=10):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile

    states = states or [reconcile.STATES[0]] * len(snapshot['jobs'])
    jobs = []
    for row, state in zip(snapshot['jobs'], states):
        ordinal = row['job_ordinal']
        item = {key: row[key] for key in ('job_ordinal', 'packet_sha256', 'supplement_sha256',
                                         'clarification_intake_sha256', 'session_bytes_sha256',
                                         'clarification_review_sha256')}
        item.update(trace_sha256=sha256(('trace-%d' % ordinal).encode()).hexdigest(),
                    state=state, append_candidate=state == reconcile.STATES[0],
                    question_answered=False, execution_authorized=False)
        jobs.append(item)
    result = {'format': reconcile.FORMAT, 'trace_package_sha256': 'a' * 64,
              'traced_job_count': len(jobs),
              'state_counts': {state: states.count(state) for state in reconcile.STATES},
              'pending_traced_job_count': states.count(reconcile.STATES[0]),
              'remaining_session_capacity': capacity, 'jobs': jobs,
              'coverage_modified': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    reseal(result, reconcile.PIN)
    return result


def _guard_from_observations(observations, status=None):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard as guard
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile

    status = status if status is not None else _source_history_guard_status(observations[0][0])
    history = detailed.project(observations)
    snapshots = [row[0] for row in observations]
    return guard.project(status, status[reconcile.PIN], history, history[detailed.PIN], snapshots), status


def test_trace_review_guard_blocks_changed_or_missing_last_review(exact_source_history_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard as guard

    snapshots = exact_source_history_material[0]
    for last, expected_state in ((2, guard.STATES[2]), (5, guard.STATES[1])):
        result, status = _guard_from_observations([snapshots[1], snapshots[last]])
        assert result['jobs'][0]['state'] == expected_state
        assert not result['jobs'][0]['append_candidate']
        assert result['jobs'][1]['state'] == guard.STATES[0]
        assert result['matching_pending_job_count'] == 1
        assert result['blocked_pending_missing_or_changed_review_count'] == 1
        assert result['max_selectable_matching_job_count'] == 1
        assert all(result[key] is False for key in guard.FALSE_FIELDS)
        with pytest.raises(ValueError):
            guard.selection(result, result[guard.PIN], status, [(1, guard.digest(result['jobs'][0]))])
        choices = [(2, guard.digest(result['jobs'][1]))]
        spec = guard.selection(result, result[guard.PIN], status, choices)
        original, pin = guard.validate_selection(result, result[guard.PIN], status, spec, guard.digest(spec))
        assert original['selected_jobs'] == [{'job_ordinal': 2,
                                               'status_row_sha256': guard.digest(status['jobs'][1])}]
        assert guard.digest(original) == pin
        assert spec['selection_order_is_declared_retained_arrival_order']


def test_trace_review_guard_restored_binding_is_explicit_and_never_chronology_claim(exact_source_history_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard as guard
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile

    snapshots = exact_source_history_material[0]
    observations = [snapshots[1], snapshots[2], snapshots[5], snapshots[1]]
    result, status = _guard_from_observations(observations)
    first, second = result['jobs']
    assert first['state'] == second['state'] == guard.STATES[0]
    assert first['different_review_observation_count'] == 1
    assert first['missing_review_observation_count'] == 1
    assert first['matching_review_observation_count'] == 2
    assert first['matching_review_restored_after_different_or_missing_observation']
    assert not second['matching_review_restored_after_different_or_missing_observation']
    assert result['last_observation_is_explicit_not_independently_latest']
    assert not result['latest_review_chronology_verified']
    choices = [(row['job_ordinal'], guard.digest(row)) for row in reversed(result['jobs'])]
    spec = guard.selection(result, result[guard.PIN], status, choices)
    assert [row['job_ordinal'] for row in spec['selected_jobs']] == [2, 1]
    assert [row['job_ordinal'] for row in spec['existing_reconciliation_selection']['selected_jobs']] == [2, 1]
    retained_status = _source_history_guard_status(snapshots[1][0], [reconcile.STATES[1], reconcile.STATES[2]])
    retained, _ = _guard_from_observations(observations, retained_status)
    assert [row['state'] for row in retained['jobs']] == list(guard.STATES[3:])
    assert retained['max_selectable_matching_job_count'] == 0
    assert retained['pending_traced_job_count'] == 0
    with pytest.raises(ValueError):
        guard.selection(retained, retained[guard.PIN], retained_status,
                        [(1, guard.digest(retained['jobs'][0]))])
    limited_status = _source_history_guard_status(snapshots[1][0], capacity=1)
    limited, _ = _guard_from_observations(observations, limited_status)
    assert limited['matching_pending_job_count'] == 2
    assert limited['max_selectable_matching_job_count'] == 1
    with pytest.raises(ValueError):
        guard.selection(limited, limited[guard.PIN], limited_status,
                        [(row['job_ordinal'], guard.digest(row)) for row in limited['jobs']])


@pytest.mark.parametrize('which', [
    'foreign_trace_review', 'foreign_trace_session', 'foreign_supplement', 'unknown_job',
    'wrong_portfolio_state', 'wrong_append_flag', 'wrong_state_count', 'unsafe_flag',
    'reordered_jobs', 'duplicate_jobs', 'wrong_history_digest', 'wrong_observation_order',
    'foreign_prepared_package',
])
def test_trace_review_guard_refuses_inexact_resealed_inputs(exact_source_history_material, which):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard as guard
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile

    observations = exact_source_history_material[0][1:3]
    status = _source_history_guard_status(observations[0][0])
    history = detailed.project(observations)
    snapshots = [row[0] for row in observations]
    first = status['jobs'][0]
    if which == 'foreign_trace_review':
        first['clarification_review_sha256'] = '0' * 64
    elif which == 'foreign_trace_session':
        first['session_bytes_sha256'] = '0' * 64
    elif which == 'foreign_supplement':
        first['supplement_sha256'] = '0' * 64
    elif which == 'unknown_job':
        first['job_ordinal'] = 3
    elif which == 'wrong_portfolio_state':
        first['state'] = 'not-a-state'
    elif which == 'wrong_append_flag':
        first['append_candidate'] = False
    elif which == 'wrong_state_count':
        status['pending_traced_job_count'] = 1
    elif which == 'unsafe_flag':
        status['execution_authorized'] = True
    elif which == 'reordered_jobs':
        status['jobs'].reverse()
    elif which == 'duplicate_jobs':
        status['jobs'][1] = deepcopy(first)
    elif which == 'wrong_history_digest':
        history['aggregate_progress_history_sha256'] = '0' * 64
    elif which == 'wrong_observation_order':
        snapshots.reverse()
    elif which == 'foreign_prepared_package':
        history['prepared_review_package_sha256'] = '0' * 64
    reseal(status, reconcile.PIN)
    reseal(history, detailed.PIN)
    with pytest.raises(ValueError):
        guard.project(status, status[reconcile.PIN], history, history[detailed.PIN], snapshots)


def test_trace_review_guard_selection_refuses_stale_or_rewritten_original_spec(exact_source_history_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard as guard

    snapshots = exact_source_history_material[0]
    result, status = _guard_from_observations([snapshots[1], snapshots[1]])
    choices = [(row['job_ordinal'], guard.digest(row)) for row in result['jobs']]
    spec = guard.selection(result, result[guard.PIN], status, choices)
    for invalid in ([], [choices[0], choices[0]], [(1, '0' * 64)], [(True, choices[0][1])], [(3, choices[0][1])]):
        with pytest.raises(ValueError):
            guard.selection(result, result[guard.PIN], status, invalid)
    changed, _ = _guard_from_observations([snapshots[1], snapshots[2]], status)
    with pytest.raises(ValueError):
        guard.validate_selection(changed, changed[guard.PIN], status, spec, guard.digest(spec))
    for field in ('existing_reconciliation_selection', 'existing_reconciliation_selection_sha256',
                  'guard_sha256', 'selection_order_is_declared_retained_arrival_order'):
        bad = deepcopy(spec)
        bad[field] = None
        with pytest.raises(ValueError):
            guard.validate_selection(result, result[guard.PIN], status, bad, guard.digest(bad))


def test_trace_review_guard_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-guard', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def trace_reauthor_material(exact_source_history_material, partial_and_zero_claim_review_package, handoff_review_queue_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    prepared, _, _ = partial_and_zero_claim_review_package
    requested = handoff_review_queue_material[0][5]
    snapshots = []
    for value, pin, contexts in exact_source_history_material[0]:
        actual = {}
        for ordinal, context in contexts.items():
            selection = prepared[ordinal - 1][1]
            actual[ordinal] = (*context[:2], requested, requested[questionop.PIN],
                               selection, batch.digest(selection), *context[6:])
        snapshots.append((value, pin, actual))
    old, old_pin, old_contexts = snapshots[1]
    options = batch.candidates(old, old_pin, old_contexts)
    first, second = options['jobs']
    pairs = reauthor._candidate_rows(first['candidate_population'])
    assert len(pairs) >= 2
    link = reauthor._candidate_link(pairs[0], trace.LINK_STATES[0])
    old_spec = batch.specification(old, old_pin, old_contexts, [
        (1, first['progress_row_sha256'], first['candidate_population_sha256'], [link]),
        (2, second['progress_row_sha256'], second['candidate_population_sha256'], []),
    ])
    old_spec_pin = batch.digest(old_spec)
    old_batch, _ = batch.project(old, old_pin, old_contexts, old_spec, old_spec_pin)
    return (old, old_pin, old_spec, old_spec_pin, old_batch, old_batch[batch.PIN]), snapshots


def _reauthor_choices(row, *, decision='retain_declared_state', add=False):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    prior = row['prior_associations'][0]
    state = prior['original_declared_association_state']
    if decision == 'drop':
        pin, state = None, None
    else:
        pin = prior['current_candidate_row_sha256']
        if decision == 'replace_declared_state':
            state = next(value for value in trace.LINK_STATES if value != state)
    decisions = [{'prior_association_row_sha256': reauthor.digest(prior), 'decision': decision,
                  'candidate_row_sha256': pin, 'declared_association_state': state}]
    additions = []
    if add:
        candidate = next(item for item in row['current_candidates']
                         if reauthor._pair(item) != reauthor._pair(prior))
        additions.append({'question_sha256': candidate['question_sha256'],
                          'claim_sha256': candidate['claim_sha256'],
                          'candidate_row_sha256': reauthor.digest(candidate),
                          'declared_association_state': trace.LINK_STATES[2]})
    return (row['job_ordinal'], reauthor.digest(row), decisions, additions)


def test_trace_reauthor_reproduces_candidates_and_requires_explicit_prior_decisions(trace_reauthor_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    original, snapshots = trace_reauthor_material
    latest, latest_pin, contexts = snapshots[2]
    status = reauthor.project(*original, latest, latest_pin, contexts)
    first, second = status['jobs']
    assert first['state'] == reauthor.JOB_STATES[2]
    assert second['state'] == reauthor.JOB_STATES[0]
    assert status['reauthor_candidate_count'] == 1
    assert first['original_association_count'] == 1
    assert first['prior_associations'][0]['state'] == reauthor.PRIOR_STATES[1]
    assert first['current_candidates_not_previously_associated_count'] >= 1
    before = deepcopy(status)
    for decision, add, count in (('drop', False, 0), ('retain_declared_state', False, 1),
                                 ('replace_declared_state', True, 2), ('drop', True, 1)):
        choice = _reauthor_choices(first, decision=decision, add=add)
        spec, choices = reauthor.specification(status, status[reauthor.PIN], [choice])
        assert reauthor.validate_specification(status, status[reauthor.PIN], spec, reauthor.digest(spec)) == choices
        result, batch_spec, batch_report, products = reauthor.reauthor(
            status, status[reauthor.PIN], latest, latest_pin, contexts, spec, reauthor.digest(spec))
        assert result['replacement_association_count'] == count
        assert result['selected_job_count'] == 1
        assert result['original_traced_jobs_not_selected_count'] == 1
        assert result['prior_decision_counts'][decision] == 1
        assert batch_report[batch.PIN] == result['replacement_trace_batch_sha256']
        assert batch_spec == batch.specification(latest, latest_pin, contexts, choices)
        assert len(products) == 1 and products[0][0] == 1
        assert products[0][2] == trace.project(*contexts[1], products[0][1], batch.digest(products[0][1]))
        assert all(result[field] is False for field in reauthor.FALSE_FIELDS)
    assert status == before


def test_trace_reauthor_preserves_missing_and_unreviewed_candidate_distinction(trace_reauthor_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor

    original, snapshots = trace_reauthor_material
    missing = reauthor.project(*original, *snapshots[5])
    assert missing['jobs'][0]['state'] == reauthor.JOB_STATES[1]
    assert missing['jobs'][0]['prior_associations'][0]['state'] == reauthor.PRIOR_STATES[3]
    assert missing['reauthor_candidate_count'] == 0
    unreviewed = reauthor.project(*original, *snapshots[4])
    row = unreviewed['jobs'][0]
    assert row['state'] == reauthor.JOB_STATES[2]
    assert row['prior_associations'][0]['state'] == reauthor.PRIOR_STATES[2]
    assert row['current_candidate_count'] == 0
    with pytest.raises(ValueError):
        reauthor.specification(unreviewed, unreviewed[reauthor.PIN], [_reauthor_choices(row)])
    spec, choices = reauthor.specification(unreviewed, unreviewed[reauthor.PIN],
                                           [_reauthor_choices(row, decision='drop')])
    assert choices[0][-1] == []
    result, _, _, _ = reauthor.reauthor(unreviewed, unreviewed[reauthor.PIN], *snapshots[4],
                                       spec, reauthor.digest(spec))
    assert result['replacement_association_count'] == 0
    unchanged = reauthor.project(*original, *snapshots[1])
    assert unchanged['jobs'][0]['prior_associations'][0]['state'] == reauthor.PRIOR_STATES[0]
    assert unchanged['reauthor_candidate_count'] == 0


@pytest.mark.parametrize('bad', [
    'missing_prior', 'wrong_prior_pin', 'wrong_candidate_pin', 'drop_with_candidate',
    'retain_changed_state', 'replace_same_state', 'unknown_decision', 'duplicate_addition',
    'prior_as_addition', 'wrong_addition_pin', 'missing_additions', 'wrong_row_pin',
    'wrong_job', 'unchanged_job', 'duplicate_prior',
])
def test_trace_reauthor_refuses_stale_implicit_and_invalid_resolutions(trace_reauthor_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace

    original, snapshots = trace_reauthor_material
    status = reauthor.project(*original, *snapshots[2])
    first, second = status['jobs']
    choice = list(_reauthor_choices(first, add=True))
    prior, additions = choice[2:]
    if bad == 'missing_prior':
        prior.clear()
    elif bad == 'wrong_prior_pin':
        prior[0]['prior_association_row_sha256'] = '0' * 64
    elif bad == 'wrong_candidate_pin':
        prior[0]['candidate_row_sha256'] = '0' * 64
    elif bad == 'drop_with_candidate':
        prior[0]['decision'] = 'drop'
    elif bad == 'retain_changed_state':
        prior[0]['declared_association_state'] = trace.LINK_STATES[1]
    elif bad == 'replace_same_state':
        prior[0]['decision'] = 'replace_declared_state'
    elif bad == 'unknown_decision':
        prior[0]['decision'] = 'automatic'
    elif bad == 'duplicate_addition':
        additions.append(deepcopy(additions[0]))
    elif bad == 'prior_as_addition':
        original_link = first['prior_associations'][0]
        additions[0].update(question_sha256=original_link['question_sha256'],
                            claim_sha256=original_link['claim_sha256'],
                            candidate_row_sha256=original_link['current_candidate_row_sha256'])
    elif bad == 'wrong_addition_pin':
        additions[0]['candidate_row_sha256'] = '0' * 64
    elif bad == 'missing_additions':
        choice[3] = None
    elif bad == 'wrong_row_pin':
        choice[1] = '0' * 64
    elif bad == 'wrong_job':
        choice[0] = 3
    elif bad == 'unchanged_job':
        choice = [2, reauthor.digest(second), [], []]
    elif bad == 'duplicate_prior':
        prior.append(deepcopy(prior[0]))
    with pytest.raises(ValueError):
        reauthor.specification(status, status[reauthor.PIN], [choice])


@pytest.mark.parametrize('bad', ['old_spec_pin', 'old_batch_pin', 'old_batch_job_count',
                                   'old_review_identity', 'old_association_count', 'old_spec_progress',
                                   'last_progress_pin', 'missing_last_context', 'foreign_last_context'])
def test_trace_reauthor_refuses_inexact_original_or_latest_context(trace_reauthor_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch

    original, snapshots = trace_reauthor_material
    original = list(deepcopy(original))
    latest = list(deepcopy(snapshots[2]))
    if bad == 'old_spec_pin':
        original[3] = '0' * 64
    elif bad == 'old_batch_pin':
        original[5] = '0' * 64
    elif bad == 'old_batch_job_count':
        original[4]['selected_trace_job_count'] = 1
    elif bad == 'old_review_identity':
        original[4]['jobs'][0]['clarification_review_sha256'] = '0' * 64
    elif bad == 'old_association_count':
        original[4]['jobs'][0]['explicit_association_count'] = 0
    elif bad == 'old_spec_progress':
        original[2]['review_progress_sha256'] = '0' * 64
        original[3] = reauthor.digest(original[2])
        original[4]['specification_bytes_sha256'] = original[3]
    elif bad == 'last_progress_pin':
        latest[1] = '0' * 64
    elif bad == 'missing_last_context':
        del latest[2][1]
    elif bad == 'foreign_last_context':
        latest[2][1] = latest[2][2]
    if bad in ('old_batch_job_count', 'old_review_identity', 'old_association_count', 'old_spec_progress'):
        reseal(original[4], batch.PIN)
        original[5] = original[4][batch.PIN]
    with pytest.raises(ValueError):
        reauthor.project(*original, *latest)


def test_trace_reauthor_decision_file_and_stale_selection(trace_reauthor_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor as reauthor
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor_operator as reauthorop

    original, snapshots = trace_reauthor_material
    status = reauthor.project(*original, *snapshots[2])
    choice = _reauthor_choices(status['jobs'][0], add=True)
    value = reauthorop.choices_value(status[reauthor.PIN], [choice])
    pin = reauthor.digest(value)
    assert reauthorop._choices(value, pin, status[reauthor.PIN]) == [choice]
    for wrong in ('0' * 64, None):
        with pytest.raises(ValueError):
            reauthorop._choices(value, wrong, status[reauthor.PIN])
    spec, _ = reauthor.specification(status, status[reauthor.PIN], [choice])
    altered = deepcopy(spec)
    altered['selected_jobs'][0]['replacement_association_count'] += 1
    with pytest.raises(ValueError):
        reauthor.validate_specification(status, status[reauthor.PIN], altered, reauthor.digest(altered))
    later = reauthor.project(*original, *snapshots[3])
    with pytest.raises(ValueError):
        reauthor.validate_specification(later, later[reauthor.PIN], spec, reauthor.digest(spec))


def test_trace_reauthor_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-reauthor', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def multi_trace_lineage_material(exact_source_history_material, handoff_review_queue_material,
                                 partial_and_zero_claim_review_package):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    original = handoff_review_queue_material[0]
    current = original[0]
    prepared = partial_and_zero_claim_review_package[0]
    snapshots = exact_source_history_material[0][1:3]
    history = detailed.project(snapshots)
    progress_rows = [entry[0] for entry in snapshots]
    def job(observation, ordinal, label):
        row = progress_rows[observation - 1]['jobs'][ordinal - 1]
        value = prepared[ordinal - 1][4]
        result = {key: row[key] for key in lineage.IDENTITY_FIELDS}
        result.update(job_ordinal=ordinal, selection_bytes_sha256=value['selection_sha256'],
                      response_sha256=value['response_sha256'],
                      trace_sha256=sha256(('trace-' + label).encode()).hexdigest(),
                      trace_specification_bytes_sha256=sha256(('spec-' + label).encode()).hexdigest())
        return result
    old1, old2 = job(1, 1, 'old-one'), job(1, 2, 'old-two')
    replacement = job(2, 1, 'replacement')
    other = job(2, 1, 'alternative')
    packages = [(1, 'a' * 64, [old1, old2]), (2, 'b' * 64, [replacement]),
                (2, 'c' * 64, [other]), (2, 'd' * 64, [deepcopy(replacement)])]
    return current, original[1], history, history[detailed.PIN], progress_rows, packages


def _occurrence_choices(report, *pairs):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    by_pair = {(row['package_ordinal'], row['job_ordinal']): row for row in report['occurrences']}
    return [(package, job, lineage.digest(by_pair[package, job])) for package, job in pairs]


def test_multi_trace_lineage_preserves_alternatives_and_distinct_job_denominator(multi_trace_lineage_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile as reconcile

    source = multi_trace_lineage_material
    report, statuses = lineage.project(*source)
    assert report['trace_package_count'] == 4
    assert report['trace_occurrence_count'] == 5
    assert report['prepared_job_count'] == 2
    assert report['matching_pending_occurrence_count'] == 4
    assert report['distinct_matching_pending_job_count'] == 2
    assert report['max_selectable_distinct_job_count'] == 2
    first, second = report['jobs']
    assert first['state'] == lineage.JOB_STATES[3]
    assert first['matching_pending_occurrence_count'] == 3
    assert first['distinct_matching_pending_trace_count'] == 2
    assert first['multiple_matching_occurrences_require_explicit_choice']
    assert second['state'] == lineage.JOB_STATES[2]
    assert second['matching_pending_occurrence_count'] == 1
    assert report['occurrences'][0]['state'] == lineage.STATES[2]
    assert not report['occurrences'][0]['append_candidate']
    assert all(row['state'] == lineage.STATES[0] for row in report['occurrences'][1:])
    assert all(report[key] is False for key in lineage.FALSE_FIELDS)
    assert all(status[reconcile.PIN] == row['reconcile_status_sha256']
               for status, row in zip(statuses, report['packages']))
    assert lineage.project(*source) == (report, statuses)
    choices = _occurrence_choices(report, (1, 2), (3, 1))
    spec = lineage.selection(report, report[lineage.PIN], choices)
    chosen = lineage.validate_selection(report, report[lineage.PIN], spec, lineage.digest(spec))
    assert [(row['package_ordinal'], row['job_ordinal']) for row in chosen] == [(1, 2), (3, 1)]
    assert spec['selection_order_is_declared_retained_arrival_order']


def test_multi_trace_lineage_missing_last_review_and_unsupplied_job(multi_trace_lineage_material,
                                                            exact_source_history_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed

    current, pin, _, _, _, packages = multi_trace_lineage_material
    snapshots = [exact_source_history_material[0][1], exact_source_history_material[0][5]]
    history = detailed.project(snapshots)
    report, _ = lineage.project(current, pin, history, history[detailed.PIN],
                                [row[0] for row in snapshots], [packages[0]])
    assert report['occurrences'][0]['state'] == lineage.STATES[1]
    assert report['occurrences'][1]['state'] == lineage.STATES[0]
    assert report['jobs'][0]['state'] == lineage.JOB_STATES[1]
    one_job = (1, 'f' * 64, [packages[0][2][0]])
    report, _ = lineage.project(current, pin, history, history[detailed.PIN],
                                [row[0] for row in snapshots], [one_job])
    assert report['jobs'][1]['state'] == lineage.JOB_STATES[0]
    assert report['jobs'][1]['trace_occurrence_count'] == 0
    assert report['max_selectable_distinct_job_count'] == 0


@pytest.mark.parametrize('bad', ['duplicate_package', 'wrong_observation', 'out_of_range_observation',
                                   'foreign_job', 'foreign_review', 'foreign_session',
                                   'same_trace_inconsistent_spec', 'same_trace_inconsistent_response',
                                   'missing_packages', 'too_many_packages', 'reordered_history',
                                   'wrong_history_digest', 'wrong_portfolio_digest'])
def test_multi_trace_lineage_refuses_inexact_source_rosters(multi_trace_lineage_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    source = list(deepcopy(multi_trace_lineage_material))
    packages = source[-1]
    if bad == 'duplicate_package':
        packages.append(deepcopy(packages[0]))
    elif bad == 'wrong_observation':
        packages[1] = (1, *packages[1][1:])
    elif bad == 'out_of_range_observation':
        packages[1] = (3, *packages[1][1:])
    elif bad == 'foreign_job':
        packages[1][2][0]['job_ordinal'] = 3
    elif bad == 'foreign_review':
        packages[1][2][0]['clarification_review_sha256'] = '0' * 64
    elif bad == 'foreign_session':
        packages[1][2][0]['session_bytes_sha256'] = '0' * 64
    elif bad == 'same_trace_inconsistent_spec':
        packages[3][2][0]['trace_specification_bytes_sha256'] = '0' * 64
    elif bad == 'same_trace_inconsistent_response':
        packages[3][2][0]['response_sha256'] = '0' * 64
    elif bad == 'missing_packages':
        source[-1] = []
    elif bad == 'too_many_packages':
        source[-1] = packages * 4
    elif bad == 'reordered_history':
        source[4].reverse()
    elif bad == 'wrong_history_digest':
        source[3] = '0' * 64
    elif bad == 'wrong_portfolio_digest':
        source[1] = '0' * 64
    with pytest.raises(ValueError):
        lineage.project(*source)


def test_multi_trace_lineage_rejects_duplicate_job_stale_choices_and_capacity(multi_trace_lineage_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    source = list(deepcopy(multi_trace_lineage_material))
    report, _ = lineage.project(*source)
    valid = _occurrence_choices(report, (1, 2), (2, 1))
    spec = lineage.selection(report, report[lineage.PIN], valid)
    for choices in ([], _occurrence_choices(report, (2, 1), (3, 1)),
                    _occurrence_choices(report, (1, 1)), [(2, 1, '0' * 64)],
                    [(True, 2, valid[0][2])], [(5, 1, valid[1][2])]):
        with pytest.raises(ValueError):
            lineage.selection(report, report[lineage.PIN], choices)
    current = source[0]
    current['remaining_session_capacity'] = 1
    reseal(current, portfolio.PIN)
    source[1] = current[portfolio.PIN]
    smaller, _ = lineage.project(*source)
    assert smaller['max_selectable_distinct_job_count'] == 1
    with pytest.raises(ValueError):
        lineage.selection(smaller, smaller[lineage.PIN], _occurrence_choices(smaller, (1, 2), (2, 1)))
    with pytest.raises(ValueError):
        lineage.validate_selection(smaller, smaller[lineage.PIN], spec, lineage.digest(spec))
    bad = deepcopy(spec)
    bad['selected_occurrences'].reverse()
    with pytest.raises(ValueError):
        lineage.validate_selection(report, report[lineage.PIN], bad, lineage.digest(spec))


def test_multi_trace_lineage_exact_authoritative_transition(multi_trace_lineage_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    report, _ = lineage.project(*multi_trace_lineage_material)
    spec = lineage.selection(report, report[lineage.PIN], _occurrence_choices(report, (1, 2), (2, 1)))
    pin = lineage.digest(spec)
    chosen = lineage.validate_selection(report, report[lineage.PIN], spec, pin)
    result = {portfolio.PIN: 'f' * 64}
    transition = {'previous_portfolio_sha256': report['current_portfolio_sha256'],
                  'previous_coverage_sha256': report['current_coverage_sha256'],
                  'current_portfolio_sha256': result[portfolio.PIN],
                  'previous_session_prefix_preserved': True, 'previous_index_modified': False,
                  'new_session_count': 2, 'newly_retained_sessions': [
                      {key: row[key] for key in lineage.TRANSITION_FIELDS} for row in chosen]}
    assert lineage.validate_transition(report, spec, pin, result, transition) == chosen
    for field in lineage.TRANSITION_FIELDS:
        bad = deepcopy(transition)
        bad['newly_retained_sessions'][0][field] = None
        with pytest.raises(ValueError):
            lineage.validate_transition(report, spec, pin, result, bad)
    for bad in (dict(transition, newly_retained_sessions=list(reversed(transition['newly_retained_sessions']))),
                dict(transition, previous_session_prefix_preserved=False),
                dict(transition, previous_index_modified=True), dict(transition, new_session_count=1)):
        with pytest.raises(ValueError):
            lineage.validate_transition(report, spec, pin, result, bad)


def test_multi_trace_lineage_index_exact_paths_and_package_order(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop

    history_pin = 'a' * 64
    packages = [(1, tmp_path / 'selection-one.json', 'b' * 64, tmp_path / 'trace-one', 'c' * 64, 100000),
                (2, tmp_path / 'selection-two.json', 'd' * 64, tmp_path / 'trace-two', 'e' * 64, 100000)]
    value = lineageop.specification(history_pin, packages)
    pin = lineageop.digest(value)
    assert lineageop.validate_specification(value, pin, history_pin) == packages
    for changed in ([packages[0], packages[0]], [],
                    [(1, 'relative.json', *packages[0][2:])],
                    [(1, packages[0][3] / 'nested.json', *packages[0][2:])],
                    [(1, packages[0][1], 'invalid', *packages[0][3:])]):
        with pytest.raises((ValueError, OSError)):
            lineageop.specification(history_pin, changed)
    wrong = deepcopy(value)
    wrong['packages'].reverse()
    with pytest.raises(ValueError):
        lineageop.validate_specification(wrong, lineageop.digest(wrong), history_pin)
    with pytest.raises(ValueError):
        lineageop.validate_specification(value, pin, 'f' * 64)


def test_multi_trace_lineage_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def lineage_review_material(multi_trace_lineage_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view

    report, _ = lineage.project(*multi_trace_lineage_material)
    pin = report[lineage.PIN]
    spec = view.scope(report, pin, [1, 2], 'exact_identity')
    return report, pin, spec, view.digest(spec)


def _lineage_declaration_choices(report, spec, selected):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    rows = {(row['package_ordinal'], row['job_ordinal']): row for row in report['occurrences']}
    result = []
    for row in spec['jobs']:
        number = row['job_ordinal']
        package = selected.get(number)
        pin = lineage.digest(rows[package, number]) if package else None
        result.append((number, row['lineage_job_row_sha256'],
                       'select_occurrence' if package else 'defer', package, pin))
    return result


@pytest.mark.parametrize('jobs', [[1], [2], [1, 2]])
@pytest.mark.parametrize('mode', ['counts_only', 'exact_identity'])
def test_scoped_lineage_view_preserves_all_alternatives_and_denominators(lineage_review_material, jobs, mode):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    report, pin, _, _ = lineage_review_material
    scope = view.scope(report, pin, jobs, mode)
    scope_pin = view.digest(scope)
    result = view.project(report, pin, scope, scope_pin)
    assert view.validate_scope(report, pin, scope, scope_pin) == scope
    assert result['original']['prepared_job_count'] == 2
    assert result['selected']['prepared_job_count'] == len(jobs)
    assert result['omitted']['prepared_job_count'] == 2 - len(jobs)
    assert result['selected']['trace_occurrence_count'] == sum(row['job_ordinal'] in jobs for row in report['occurrences'])
    assert result['original']['trace_occurrence_count'] == 5
    assert result['selected']['trace_occurrence_count'] + result['omitted']['trace_occurrence_count'] == 5
    for field in ('prepared_job_state_counts', 'trace_occurrence_state_counts'):
        for state, count in result['original'][field].items():
            assert result['selected'][field][state] + result['omitted'][field][state] == count
    assert [row['job_ordinal'] for row in result['jobs']] == jobs
    assert result['capacity_shared_across_selected_and_omitted_jobs']
    assert all(result[field] is False for field in view.FALSE_FIELDS)
    assert sum(row['selected_occurrence_count'] for row in result['packages']) == result['selected']['trace_occurrence_count']
    assert sum(row['omitted_occurrence_count'] for row in result['packages']) == result['omitted']['trace_occurrence_count']
    assert result['private_stable_source_identifiers_included'] is (mode == 'exact_identity')
    for job in result['jobs']:
        expected = [row for row in report['occurrences'] if row['job_ordinal'] == job['job_ordinal']]
        assert len(job['occurrences']) == len(expected)
        for actual, original in zip(job['occurrences'], expected):
            assert actual['state'] == original['state']
            assert actual['append_candidate'] == original['append_candidate']
            assert ('trace_sha256' in actual) is (mode == 'exact_identity')
            if mode == 'exact_identity':
                assert actual['occurrence_row_sha256'] == lineage.digest(original)
    if mode == 'counts_only':
        raw = view.canonical(result)
        for row in report['occurrences']:
            for key in ('trace_sha256', 'supplement_sha256', 'clarification_review_sha256',
                        'trace_package_sha256', 'session_bytes_sha256'):
                assert row[key].encode() not in raw
    assert view.project(report, pin, scope, scope_pin) == result


@pytest.mark.parametrize('mutation', [
    'extra_field', 'bad_flag', 'wrong_package_count', 'duplicate_package_digest',
    'wrong_observation', 'wrong_package_roster', 'duplicate_job', 'wrong_job_state',
    'wrong_job_matching', 'wrong_job_distinct', 'wrong_job_digest_roster',
    'wrong_job_review_presence', 'unknown_occurrence', 'duplicate_occurrence',
    'wrong_occurrence_order', 'wrong_occurrence_review_relation', 'wrong_occurrence_eligibility',
    'wrong_occurrence_package', 'wrong_occurrence_job_pin', 'wrong_aggregate_count',
    'wrong_capacity', 'wrong_distinct_job_count', 'bool_ordinal', 'wrong_frozen_pin',
])
def test_scoped_lineage_rejects_resealed_inconsistent_reports(lineage_review_material, mutation):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view

    original, _, _, _ = lineage_review_material
    report = deepcopy(original)
    packages, jobs, occurrences = report['packages'], report['jobs'], report['occurrences']
    if mutation == 'extra_field':
        report['proposal_text'] = 'untrusted'
    elif mutation == 'bad_flag':
        report['execution_authorized'] = True
    elif mutation == 'wrong_package_count':
        report['trace_package_count'] -= 1
    elif mutation == 'duplicate_package_digest':
        packages[1]['trace_package_sha256'] = packages[0]['trace_package_sha256']
    elif mutation == 'wrong_observation':
        packages[1]['observation_ordinal'] = 1
    elif mutation == 'wrong_package_roster':
        packages[0]['occurrence_row_sha256s'].reverse()
    elif mutation == 'duplicate_job':
        jobs[1]['job_ordinal'] = 1
    elif mutation == 'wrong_job_state':
        jobs[0]['state'] = lineage.JOB_STATES[0]
    elif mutation == 'wrong_job_matching':
        jobs[0]['matching_pending_occurrence_count'] -= 1
    elif mutation == 'wrong_job_distinct':
        jobs[0]['distinct_matching_pending_trace_count'] = 1
    elif mutation == 'wrong_job_digest_roster':
        jobs[0]['matching_occurrence_row_sha256s'].reverse()
    elif mutation == 'wrong_job_review_presence':
        jobs[0]['last_review_binding_supplied'] = False
    elif mutation == 'unknown_occurrence':
        occurrences[0]['job_ordinal'] = 3
    elif mutation == 'duplicate_occurrence':
        occurrences[1] = deepcopy(occurrences[0])
    elif mutation == 'wrong_occurrence_order':
        occurrences.reverse()
    elif mutation == 'wrong_occurrence_review_relation':
        occurrences[0]['last_review_relation'] = lineage.RELATIONS[0]
    elif mutation == 'wrong_occurrence_eligibility':
        occurrences[0]['append_candidate'] = True
    elif mutation == 'wrong_occurrence_package':
        occurrences[0]['trace_package_sha256'] = '0' * 64
    elif mutation == 'wrong_occurrence_job_pin':
        occurrences[0]['supplement_sha256'] = '0' * 64
    elif mutation == 'wrong_aggregate_count':
        report['trace_occurrence_state_counts'][lineage.STATES[0]] += 1
    elif mutation == 'wrong_capacity':
        report['max_selectable_distinct_job_count'] = 3
    elif mutation == 'wrong_distinct_job_count':
        report['distinct_matching_pending_job_count'] = 1
    elif mutation == 'bool_ordinal':
        occurrences[0]['job_ordinal'] = True
    elif mutation == 'wrong_frozen_pin':
        report['frozen_population_sha256'] = 'not-a-pin'
    reseal(report, lineage.PIN)
    with pytest.raises(ValueError):
        view.validate_report(report, report[lineage.PIN])


def test_lineage_scope_rejects_implicit_unknown_and_stale_scope(lineage_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view

    report, pin, scope, scope_pin = lineage_review_material
    for choices in ([], [1, 1], [2, 1], [3], [True], ['1']):
        with pytest.raises(ValueError):
            view.scope(report, pin, choices, 'exact_identity')
    with pytest.raises(ValueError):
        view.scope(report, pin, [1], 'auto')
    with pytest.raises(ValueError):
        view.validate_scope(report, pin, scope, '0' * 64)
    altered = deepcopy(scope)
    altered['jobs'][0]['lineage_job_row_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        view.validate_scope(report, pin, altered, view.digest(altered))
    altered = deepcopy(scope)
    altered['jobs'].reverse()
    with pytest.raises(ValueError):
        view.validate_scope(report, pin, altered, view.digest(altered))


@pytest.mark.parametrize('mode', ['counts_only', 'exact_identity'])
def test_lineage_review_package_is_static_bounded_and_exact(lineage_review_material, mode):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_render as render
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
    import csv
    from io import StringIO

    report, pin, _, _ = lineage_review_material
    scope = view.scope(report, pin, [1], mode)
    scope_pin = view.digest(scope)
    files, limits, receipt = render.package(report, pin, scope, scope_pin, render.MAX_PACKAGE)
    assert set(files) == set(limits)
    assert (render.TEMPLATE in files) is (mode == 'exact_identity')
    assert receipt['original']['prepared_job_count'] == 2
    assert receipt['selected']['prepared_job_count'] == 1
    assert receipt['omitted']['prepared_job_count'] == 1
    for row in receipt['files']:
        raw = files[row['name']]
        assert row['byte_count'] == len(raw)
        assert row['bytes_sha256'] == sha256(raw).hexdigest()
    html = files[render.HTML]
    assert b'Content-Security-Policy' in html
    assert b'<script' not in html and b'<form' not in html and b'https://' not in html
    assert b'not additive' in html
    rows = list(csv.DictReader(StringIO(files[render.OCCURRENCES].decode('ascii'))))
    assert len(rows) == 4
    assert all(row['job_ordinal'] == '1' for row in rows)
    assert ('occurrence_row_sha256' in rows[0]) is (mode == 'exact_identity')
    if mode == 'exact_identity':
        blank = json.loads(files[render.TEMPLATE])
        assert all(row['decision'] is None and row['package_ordinal'] is None
                   and row['occurrence_row_sha256'] is None for row in blank['jobs'])
        assert blank['declared_arrival_job_ordinals'] == []
        assert receipt['decision_template_bytes_sha256'] == decision.digest(blank)
    else:
        assert receipt['decision_template_bytes_sha256'] is None
        for row in report['occurrences']:
            for key in ('trace_sha256', 'supplement_sha256', 'clarification_review_sha256',
                        'trace_package_sha256', 'session_bytes_sha256'):
                assert all(row[key].encode() not in raw for raw in files.values())
    # The receipt binds the requested maximum, so using the size of a
    # package generated with MAX_PACKAGE minus one is not necessarily
    # an insufficient bound: the new decimal maximum can be shorter.
    payload = receipt['payload_byte_count']
    assert payload == sum(len(raw) for name, raw in files.items() if name != render.RECEIPT)
    with pytest.raises(ValueError):
        render.package(report, pin, scope, scope_pin, payload - 1)
    # Find the exact self-consistent inclusive boundary by adjusting
    # for the decimal representation of the maximum in the receipt.
    boundary = sum(map(len, files.values()))
    for _ in range(10):
        candidate = deepcopy(receipt)
        candidate['maximum_package_bytes'] = boundary
        reseal(candidate, render.PIN)
        exact_size = payload + len(render.canonical(candidate))
        if exact_size == boundary:
            break
        boundary = exact_size
    else:
        pytest.fail('Unable to find the exact receipt-inclusive budget boundary')
    bounded, _, bounded_receipt = render.package(report, pin, scope, scope_pin, boundary)
    assert sum(map(len, bounded.values())) == boundary
    assert bounded_receipt['maximum_package_bytes'] == boundary
    # Lower the bound while retaining the same number of decimal digits,
    # so the receipt cannot shrink and hide an off-by-one error.
    assert len(str(boundary - 1)) == len(str(boundary))
    with pytest.raises(ValueError):
        render.package(report, pin, scope, scope_pin, boundary - 1)
    assert render.package(report, pin, scope, scope_pin, render.MAX_PACKAGE) == (files, limits, receipt)


@pytest.mark.parametrize('value', ['=cmd', '+SUM', '-1', '@foo', '\t=1', '<script>', 'x\ny', 'å', '', -1, 1.5])
def test_lineage_review_render_rejects_unsafe_cells(value):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_render as render

    with pytest.raises(ValueError):
        render._cell(value)


@pytest.mark.parametrize('selected,arrival', [
    ({}, []), ({1: 2}, [1]), ({2: 1}, [2]), ({1: 3, 2: 1}, [2, 1]),
    ({1: 4, 2: 1}, [1, 2]),
])
def test_lineage_human_decisions_reproduce_ordinary_selector(lineage_review_material, selected, arrival):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    report, pin, scope, scope_pin = lineage_review_material
    blank = decision.template(report, pin, scope, scope_pin)
    blank_pin = decision.digest(blank)
    choices = _lineage_declaration_choices(report, scope, selected)
    declaration = decision.declaration(report, pin, scope, scope_pin, blank_pin, choices, arrival)
    declaration_pin = decision.digest(declaration)
    result, spec = decision.project(report, pin, scope, scope_pin, blank_pin, declaration, declaration_pin)
    assert result['selected_job_count'] == len(selected)
    assert result['explicitly_deferred_job_count'] == 2 - len(selected)
    assert result['all_scoped_jobs_have_explicit_decisions']
    assert result['append_selection_available'] is bool(selected)
    assert result['all_scoped_jobs_deferred'] is (not selected)
    assert result['declared_arrival_job_ordinals'] == arrival
    assert all(result[field] is False for field in decision.FALSE_FIELDS)
    if selected:
        choices = _occurrence_choices(report, *((selected[job], job) for job in arrival))
        assert spec == lineage.selection(report, pin, choices)
        assert result['ordinary_lineage_selection_bytes_sha256'] == lineage.digest(spec)
    else:
        assert spec is None and result['ordinary_lineage_selection_bytes_sha256'] is None
    assert decision.project(report, pin, scope, scope_pin, blank_pin, declaration, declaration_pin) == (result, spec)


@pytest.mark.parametrize('mutation', [
    'missing_job', 'reordered_jobs', 'duplicate_job', 'unresolved', 'stale_occurrence',
    'wrong_occurrence_pin', 'wrong_job_pin', 'foreign_package', 'defer_with_occurrence',
    'select_without_occurrence', 'omitted_arrival', 'duplicate_arrival', 'foreign_arrival',
    'deferred_in_arrival', 'bool_arrival', 'wrong_template_pin', 'unknown_decision',
])
def test_lineage_decision_refuses_incomplete_stale_or_implicit_choices(lineage_review_material, mutation):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision

    report, pin, scope, scope_pin = lineage_review_material
    blank_pin = decision.digest(decision.template(report, pin, scope, scope_pin))
    choices = [list(row) for row in _lineage_declaration_choices(report, scope, {1: 2})]
    arrival = [1]
    if mutation == 'missing_job':
        choices.pop()
    elif mutation == 'reordered_jobs':
        choices.reverse()
    elif mutation == 'duplicate_job':
        choices[1] = choices[0]
    elif mutation == 'unresolved':
        choices[0][2] = None
    elif mutation == 'stale_occurrence':
        choices[0] = list(_lineage_declaration_choices(report, scope, {1: 1})[0])
    elif mutation == 'wrong_occurrence_pin':
        choices[0][4] = '0' * 64
    elif mutation == 'wrong_job_pin':
        choices[0][1] = '0' * 64
    elif mutation == 'foreign_package':
        choices[0][3] = 9
    elif mutation == 'defer_with_occurrence':
        choices[0][2] = 'defer'
    elif mutation == 'select_without_occurrence':
        choices[0][3:] = [None, None]
    elif mutation == 'omitted_arrival':
        arrival = []
    elif mutation == 'duplicate_arrival':
        arrival = [1, 1]
    elif mutation == 'foreign_arrival':
        arrival = [3]
    elif mutation == 'deferred_in_arrival':
        arrival = [1, 2]
    elif mutation == 'bool_arrival':
        arrival = [True]
    elif mutation == 'wrong_template_pin':
        blank_pin = '0' * 64
    elif mutation == 'unknown_decision':
        choices[0][2] = 'auto'
    with pytest.raises(ValueError):
        decision.declaration(report, pin, scope, scope_pin, blank_pin, choices, arrival)


def test_lineage_decision_cannot_expand_scope_or_authorize_action(lineage_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision

    report, pin, full_scope, _ = lineage_review_material
    scope = view.scope(report, pin, [1], 'exact_identity')
    scope_pin = view.digest(scope)
    blank_pin = decision.digest(decision.template(report, pin, scope, scope_pin))
    choices = _lineage_declaration_choices(report, scope, {1: 2})
    value = decision.declaration(report, pin, scope, scope_pin, blank_pin, choices, [1])
    result, _ = decision.project(report, pin, scope, scope_pin, blank_pin, value, decision.digest(value))
    assert result['omitted_prepared_job_count'] == 1
    assert result['omitted_jobs_have_no_inferred_decision']
    full = _lineage_declaration_choices(report, full_scope, {1: 2, 2: 1})
    with pytest.raises(ValueError):
        decision.declaration(report, pin, scope, scope_pin, blank_pin, full, [1, 2])
    for key in ('execution_authorized', 'automatic_selection_performed', 'external_distribution_authorized'):
        altered = deepcopy(value)
        altered[key] = True
        with pytest.raises(ValueError):
            decision.project(report, pin, scope, scope_pin, blank_pin, altered, decision.digest(altered))
    counts = view.scope(report, pin, [1], 'counts_only')
    with pytest.raises(ValueError):
        decision.template(report, pin, counts, view.digest(counts))


def test_lineage_review_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-review', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def _collation_declaration(report, pin, jobs, selected, arrival):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision

    scope = view.scope(report, pin, jobs, 'exact_identity')
    scope_pin = view.digest(scope)
    blank = decision.template(report, pin, scope, scope_pin)
    template_pin = decision.digest(blank)
    choices = _lineage_declaration_choices(report, scope, selected)
    value = decision.declaration(report, pin, scope, scope_pin, template_pin, choices, arrival)
    return scope, scope_pin, template_pin, value, decision.digest(value)


@pytest.mark.parametrize('selected,expected_state,expected_occurrences,expected_traces', [
    ([{1: 2}, {1: 2, 2: 1}], 'all_supplied_select_same_occurrence', 1, 1),
    ([{1: 2}, {1: 4, 2: 1}], 'all_supplied_select_same_trace_different_occurrences', 2, 1),
    ([{1: 2}, {1: 3, 2: 1}], 'different_selected_traces', 2, 2),
    ([{1: 2}, {2: 1}], 'mixed_defer_and_select', 1, 1),
    ([{}, {2: 1}], 'all_supplied_defer', 0, 0),
])
def test_lineage_collation_distinguishes_occurrences_traces_deferral_and_omission(
        lineage_review_material, selected, expected_state, expected_occurrences, expected_traces):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation

    report, pin, _, _ = lineage_review_material
    scopes = [[1], [1, 2]]
    declarations = [_collation_declaration(report, pin, scope, selection, sorted(selection))
                    for scope, selection in zip(scopes, selected)]
    result = collation.project(report, pin, declarations)
    first, second = result['jobs']
    assert first['state'] == expected_state
    assert first['distinct_declared_occurrence_count'] == expected_occurrences
    assert first['distinct_declared_trace_count'] == expected_traces
    assert first['supplied_decision_count'] == 2
    assert first['omitted_from_declaration_count'] == 0
    assert second['state'] == collation.STATES[2]
    assert second['supplied_decision_count'] == 1
    assert second['omitted_from_declaration_count'] == 1
    assert result['supplied_job_decision_count'] == 3
    assert result['omitted_job_declaration_pair_count'] == 1
    assert result['explicit_defer_count'] + result['explicit_select_count'] == 3
    assert sum(result['job_state_counts'].values()) == 2
    assert all(result[field] is False for field in collation.FALSE_FIELDS)
    assert collation.project(report, pin, declarations) == result


@pytest.fixture
def conflicting_lineage_collation(lineage_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation

    report, pin, _, _ = lineage_review_material
    declarations = [
        _collation_declaration(report, pin, [1, 2], {1: 2, 2: 1}, [2, 1]),
        _collation_declaration(report, pin, [1], {1: 3}, [1]),
        _collation_declaration(report, pin, [1], {}, []),
    ]
    status = collation.project(report, pin, declarations)
    return report, pin, declarations, status


def _collation_choices(status, selected):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation

    result = []
    for row in status['jobs']:
        if not row['supplied_decision_count']:
            continue
        package = selected.get(row['job_ordinal'])
        occurrence = next((item for item in row['declared_occurrences']
                           if item['package_ordinal'] == package), None)
        result.append((row['job_ordinal'], collation.digest(row),
                       'select_declared_occurrence' if occurrence else 'defer',
                       package if occurrence else None, occurrence['occurrence_row_sha256'] if occurrence else None))
    return result


@pytest.mark.parametrize('selected,arrival', [
    ({}, []), ({1: 2}, [1]), ({1: 3}, [1]), ({2: 1}, [2]), ({1: 3, 2: 1}, [2, 1]),
])
def test_lineage_collation_explicit_resolution_matches_ordinary_selector(conflicting_lineage_collation,
                                                                        selected, arrival):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    report, pin, _, status = conflicting_lineage_collation
    assert status['jobs'][0]['state'] == collation.STATES[5]
    assert status['jobs'][0]['explicit_defer_count'] == 1
    assert status['jobs'][0]['distinct_declared_trace_count'] == 2
    choices = _collation_choices(status, selected)
    spec = collation.resolution(status, status[collation.PIN], report, pin, choices, arrival)
    spec_pin = collation.digest(spec)
    result, ordinary = collation.resolve(status, status[collation.PIN], report, pin, spec, spec_pin)
    assert result['resolved_job_count'] == 2
    assert result['selected_job_count'] == len(selected)
    assert result['deferred_job_count'] == 2 - len(selected)
    assert result['append_selection_available'] is bool(selected)
    assert result['declared_arrival_job_ordinals'] == arrival
    assert all(result[field] is False for field in collation.FALSE_FIELDS)
    if selected:
        choices = _occurrence_choices(report, *((selected[job], job) for job in arrival))
        assert ordinary == lineage.selection(report, pin, choices)
        assert result['ordinary_lineage_selection_bytes_sha256'] == lineage.digest(ordinary)
    else:
        assert ordinary is None


def test_lineage_collation_unscoped_jobs_are_not_implicitly_resolved(lineage_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation

    report, pin, _, _ = lineage_review_material
    declarations = [_collation_declaration(report, pin, [1], {}, [])]
    status = collation.project(report, pin, declarations)
    assert status['jobs'][1]['state'] == collation.STATES[0]
    assert status['jobs'][1]['omitted_from_declaration_count'] == 1
    assert status['jobs'][1]['explicit_defer_count'] == 0
    assert status['jobs_with_supplied_decisions_count'] == 1
    spec = collation.resolution(status, status[collation.PIN], report, pin,
                                _collation_choices(status, {}), [])
    result, selection = collation.resolve(status, status[collation.PIN], report, pin, spec, collation.digest(spec))
    assert result['jobs_without_supplied_decision_count'] == 1
    assert result['deferred_job_count'] == 1 and selection is None


@pytest.mark.parametrize('bad', [
    'missing', 'duplicate', 'too_many', 'wrong_scope_pin', 'wrong_template_pin', 'wrong_declaration_pin',
    'unauthorized_declaration', 'wrong_lineage_pin',
])
def test_lineage_collation_refuses_unverified_or_duplicate_declarations(conflicting_lineage_collation, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation

    report, pin, declarations, _ = deepcopy(conflicting_lineage_collation)
    if bad == 'missing':
        declarations = []
    elif bad == 'duplicate':
        declarations.append(declarations[0])
    elif bad == 'too_many':
        declarations *= 5
    elif bad == 'wrong_scope_pin':
        declarations[0] = (declarations[0][0], '0' * 64, *declarations[0][2:])
    elif bad == 'wrong_template_pin':
        declarations[0] = (*declarations[0][:2], '0' * 64, *declarations[0][3:])
    elif bad == 'wrong_declaration_pin':
        declarations[0] = (*declarations[0][:4], '0' * 64)
    elif bad == 'unauthorized_declaration':
        declarations[0][3]['execution_authorized'] = True
        declarations[0] = (*declarations[0][:4], collation.digest(declarations[0][3]))
    elif bad == 'wrong_lineage_pin':
        pin = '0' * 64
    with pytest.raises(ValueError):
        collation.project(report, pin, declarations)


@pytest.mark.parametrize('bad', [
    'missing_job', 'reordered_jobs', 'duplicate_job', 'wrong_row_pin', 'unknown_resolution',
    'undeclared_same_trace_occurrence', 'stale_occurrence', 'wrong_occurrence_pin',
    'missing_arrival', 'duplicate_arrival', 'deferred_arrival', 'bool_arrival', 'defer_with_selection',
])
def test_lineage_collation_requires_exact_explicit_resolution_of_all_supplied_jobs(conflicting_lineage_collation, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    report, pin, _, status = conflicting_lineage_collation
    choices = [list(row) for row in _collation_choices(status, {1: 2})]
    arrival = [1]
    if bad == 'missing_job':
        choices.pop()
    elif bad == 'reordered_jobs':
        choices.reverse()
    elif bad == 'duplicate_job':
        choices[1] = choices[0]
    elif bad == 'wrong_row_pin':
        choices[0][1] = '0' * 64
    elif bad == 'unknown_resolution':
        choices[0][2] = 'auto'
    elif bad == 'undeclared_same_trace_occurrence':
        row = next(row for row in report['occurrences'] if row['package_ordinal'] == 4)
        choices[0][3:] = [4, lineage.digest(row)]
    elif bad == 'stale_occurrence':
        row = report['occurrences'][0]
        choices[0][3:] = [1, lineage.digest(row)]
    elif bad == 'wrong_occurrence_pin':
        choices[0][4] = '0' * 64
    elif bad == 'missing_arrival':
        arrival = []
    elif bad == 'duplicate_arrival':
        arrival = [1, 1]
    elif bad == 'deferred_arrival':
        arrival = [1, 2]
    elif bad == 'bool_arrival':
        arrival = [True]
    elif bad == 'defer_with_selection':
        choices[0][2] = 'defer'
    with pytest.raises(ValueError):
        collation.resolution(status, status[collation.PIN], report, pin, choices, arrival)


def test_lineage_collation_index_allows_exact_shared_review_but_not_role_alias(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation_operator as collationop

    scope, root = tmp_path / 'scope.json', tmp_path / 'review'
    entry = (scope, 'a' * 64, root, 'b' * 64, 100000,
             tmp_path / 'declaration1.json', 'c' * 64)
    second = (*entry[:5], tmp_path / 'declaration2.json', 'd' * 64)
    value = collationop.specification('e' * 64, [entry, second])
    parsed, paths = collationop.validate_specification(value, collationop.digest(value))
    assert parsed == [entry, second] and len(paths) == 4
    for bad in ([entry, entry],
                [entry, (scope, '0' * 64, *second[2:])],
                [entry, (*second[:4], 100001, *second[5:])],
                [entry, (*second[:5], scope, second[-1])],
                [entry, (*second[:5], root / 'nested.json', second[-1])]):
        with pytest.raises((ValueError, OSError)):
            collationop.specification('e' * 64, bad)


def test_lineage_collation_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-collation', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def decision_append_audit_material(multi_trace_lineage_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as audit
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    current, current_pin, *_ = multi_trace_lineage_material
    status, _ = lineage.project(*multi_trace_lineage_material)
    status_pin = status[lineage.PIN]
    def make(kind, selected, scopes):
        if kind == audit.KINDS[0]:
            scope, scope_pin, template_pin, value, value_pin = _collation_declaration(
                status, status_pin, scopes[0], selected, sorted(selected, reverse=True))
            result, selection = decision.project(status, status_pin, scope, scope_pin,
                                                 template_pin, value, value_pin)
            result_pin = result[decision.PIN]
        else:
            from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation

            declarations = [_collation_declaration(status, status_pin, jobs,
                {number: package for number, package in selected.items() if number in jobs},
                sorted((number for number in selected if number in jobs), reverse=True)) for jobs in scopes]
            collated = collation.project(status, status_pin, declarations)
            choices = _collation_choices(collated, selected)
            resolution = collation.resolution(collated, collated[collation.PIN], status, status_pin,
                                              choices, sorted(selected, reverse=True))
            result, selection = collation.resolve(collated, collated[collation.PIN], status,
                                                  status_pin, resolution, collation.digest(resolution))
            result_pin = result[collation.RESULT_PIN]
        selection_pin = lineage.digest(selection)
        chosen = lineage.validate_selection(status, status_pin, selection, selection_pin)
        next_portfolio = deepcopy(current)
        by_supplement = {row['supplement_sha256']: row for plan in next_portfolio['plans']
                         for row in plan['supplements']}
        changes = []
        for ordinal, occurrence in enumerate(chosen, 1):
            after = {key: occurrence[key] for key in lineage.TRANSITION_FIELDS}
            after.update(combined_session_ordinal=ordinal, question_answered=False, original_gate_resolved=False)
            row = by_supplement[occurrence['supplement_sha256']]
            row['state'] = portfolio.STATES[1]
            row['retained_session'] = after
            changes.append(after)
        next_portfolio['remaining_session_capacity'] -= len(chosen)
        next_portfolio['current_coverage_sha256'] = 'f' * 64
        reseal(next_portfolio, portfolio.PIN)
        transition = {'format': portfolio.TRANSITION_FORMAT,
                      'previous_portfolio_sha256': current_pin, 'current_portfolio_sha256': next_portfolio[portfolio.PIN],
                      'previous_coverage_sha256': status['current_coverage_sha256'],
                      'current_coverage_sha256': next_portfolio['current_coverage_sha256'],
                      'previous_session_prefix_preserved': True, 'previous_index_modified': False,
                      'new_session_count': len(changes), 'newly_retained_sessions': changes}
        reseal(transition, portfolio.TRANSITION_PIN)
        return (kind, result, result_pin, 'e' * 64, status, status_pin, selection,
                selection_pin, next_portfolio, transition)
    return make


@pytest.mark.parametrize('kind,selected,scopes,expected', [
    ('single_declaration', {1: 2}, [[1]], (1, 0, 1)),
    ('single_declaration', {2: 1}, [[1, 2]], (1, 1, 0)),
    ('single_declaration', {1: 3, 2: 1}, [[1, 2]], (2, 0, 0)),
    ('collated_declarations', {1: 2}, [[1]], (1, 0, 1)),
    ('collated_declarations', {1: 3}, [[1], [1, 2]], (1, 1, 0)),
    ('collated_declarations', {1: 4, 2: 1}, [[1], [1, 2]], (2, 0, 0)),
])
def test_decision_append_audit_exact_selected_deferred_and_omitted_denominators(
        decision_append_audit_material, kind, selected, scopes, expected):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as audit

    args = decision_append_audit_material(kind, selected, scopes)
    report = audit.project(*args)
    assert report['new_session_count'] == expected[0]
    assert report['explicitly_deferred_job_count'] == expected[1]
    assert report['outside_decision_scope_count'] == expected[2]
    assert report['job_state_counts'] == dict(zip(audit.STATES, expected))
    assert report['declared_arrival_job_ordinals'] == sorted(selected, reverse=True)
    assert report['next_session_capacity'] == report['previous_session_capacity'] - len(selected)
    assert all(report[field] is False for field in audit.FALSE_FIELDS)
    assert report['nonselected_job_retention_preserved']
    for row in report['jobs']:
        chosen = row['job_ordinal'] in selected
        assert row['newly_retained_by_this_decision'] is chosen
        assert row['next_portfolio_pending'] is (not chosen)
        assert (row['selected_occurrence_row_sha256'] is not None) is chosen
    assert audit.project(*args) == report


@pytest.mark.parametrize('bad', [
    'wrong_kind', 'wrong_origin_pin', 'wrong_result_pin', 'wrong_result_lineage', 'wrong_selected_count',
    'wrong_deferred_count', 'wrong_omitted_count', 'wrong_arrival', 'wrong_selected_trace',
    'wrong_selected_package', 'wrong_selected_occurrence', 'wrong_deferred_identity',
    'wrong_selection_pin', 'wrong_next_portfolio_pin', 'wrong_transition_pin',
    'wrong_transition_order', 'wrong_transition_session', 'wrong_previous_prefix',
    'wrong_next_trace', 'wrong_next_capacity', 'nonselected_job_changed', 'authorizing_result',
])
def test_decision_append_audit_refuses_detached_or_inconsistent_outcomes(decision_append_audit_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as audit
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    args = list(deepcopy(decision_append_audit_material(audit.KINDS[0], {1: 2}, [[1, 2]])))
    result, next_portfolio, transition = args[1], args[-2], args[-1]
    if bad == 'wrong_kind':
        args[0] = 'unknown'
    elif bad == 'wrong_origin_pin':
        args[3] = 'wrong'
    elif bad == 'wrong_result_pin':
        args[2] = '0' * 64
    elif bad == 'wrong_result_lineage':
        result['trace_lineage_sha256'] = '0' * 64
    elif bad == 'wrong_selected_count':
        result['selected_job_count'] = 2
    elif bad == 'wrong_deferred_count':
        result['explicitly_deferred_job_count'] = 0
    elif bad == 'wrong_omitted_count':
        result['omitted_prepared_job_count'] = 1
    elif bad == 'wrong_arrival':
        result['declared_arrival_job_ordinals'] = [2]
    elif bad == 'wrong_selected_trace':
        result['jobs'][0]['selected_trace_sha256'] = '0' * 64
    elif bad == 'wrong_selected_package':
        result['jobs'][0]['selected_package_ordinal'] = 4
    elif bad == 'wrong_selected_occurrence':
        result['jobs'][0]['selected_occurrence_row_sha256'] = '0' * 64
    elif bad == 'wrong_deferred_identity':
        result['jobs'][1]['selected_trace_sha256'] = '0' * 64
    elif bad == 'wrong_selection_pin':
        args[7] = '0' * 64
    elif bad == 'wrong_next_portfolio_pin':
        next_portfolio[portfolio.PIN] = '0' * 64
    elif bad == 'wrong_transition_pin':
        transition[portfolio.TRANSITION_PIN] = '0' * 64
    elif bad == 'wrong_transition_order':
        transition['newly_retained_sessions'][0]['supplement_sha256'] = '0' * 64
    elif bad == 'wrong_transition_session':
        transition['newly_retained_sessions'][0]['trace_sha256'] = '0' * 64
    elif bad == 'wrong_previous_prefix':
        transition['previous_session_prefix_preserved'] = False
    elif bad == 'wrong_next_trace':
        row = next(row for plan in next_portfolio['plans'] for row in plan['supplements']
                   if row['retained_session'] and row['supplement_sha256'] == args[4]['jobs'][0]['supplement_sha256'])
        row['retained_session']['trace_sha256'] = '0' * 64
    elif bad == 'wrong_next_capacity':
        next_portfolio['remaining_session_capacity'] += 1
    elif bad == 'nonselected_job_changed':
        row = next(row for plan in next_portfolio['plans'] for row in plan['supplements']
                   if row['supplement_sha256'] == args[4]['jobs'][1]['supplement_sha256'])
        row['retained_session'] = deepcopy(transition['newly_retained_sessions'][0])
        row['state'] = portfolio.STATES[1]
    elif bad == 'authorizing_result':
        result['execution_authorized'] = True
    if bad in ('wrong_result_lineage', 'wrong_selected_count', 'wrong_deferred_count', 'wrong_omitted_count',
               'wrong_arrival', 'wrong_selected_trace', 'wrong_selected_package', 'wrong_selected_occurrence',
               'wrong_deferred_identity', 'authorizing_result'):
        reseal(result, decision.PIN)
        args[2] = result[decision.PIN]
    if bad in ('wrong_next_trace', 'wrong_next_capacity', 'nonselected_job_changed'):
        reseal(next_portfolio, portfolio.PIN)
        transition['current_portfolio_sha256'] = next_portfolio[portfolio.PIN]
        reseal(transition, portfolio.TRANSITION_PIN)
    if bad in ('wrong_transition_order', 'wrong_transition_session', 'wrong_previous_prefix'):
        reseal(transition, portfolio.TRANSITION_PIN)
    with pytest.raises(ValueError):
        audit.project(*args)


def test_decision_append_source_requires_distinct_exact_private_paths(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append_operator as auditop
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as audit

    root = tmp_path / 'decision'
    scope = tmp_path / 'scope.json'
    review_root = tmp_path / 'review'
    declaration = tmp_path / 'declaration.json'
    common = ('a' * 64, root, 'b' * 64, 100000)
    origin = (scope, 'c' * 64, review_root, 'd' * 64, 100000, declaration, 'e' * 64)
    value = auditop.specification(audit.KINDS[0], *common, origin)
    kind, path, pin, maximum, parsed, paths = auditop.validate_specification(value, auditop.digest(value))
    assert kind == audit.KINDS[0] and path == root and pin == 'b' * 64 and maximum == 100000
    assert parsed == origin and set(paths) == {root, scope, review_root, declaration}
    collated = (tmp_path / 'worksheet.json', 'c' * 64, tmp_path / 'resolution.json', 'd' * 64)
    value = auditop.specification(audit.KINDS[1], *common, collated)
    assert auditop.validate_specification(value, auditop.digest(value))[4] == collated
    for changed in ((scope, 'invalid', *origin[2:]), (root / 'nested.json', *origin[1:]),
                    (scope, 'c' * 64, scope, *origin[3:]), (*origin[:5], 'relative.json', 'e' * 64)):
        with pytest.raises((ValueError, OSError)):
            auditop.specification(audit.KINDS[0], *common, changed)
    with pytest.raises(ValueError):
        auditop.specification('unknown', *common, origin)


def test_decision_append_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-append', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def refresh_lineage_material(multi_trace_lineage_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as origin

    old, _ = lineage.project(*multi_trace_lineage_material)
    old_pin = old[lineage.PIN]
    def make(selected, jobs, new_packages=None, current=None, kind=origin.KINDS[0]):
        if kind == origin.KINDS[0]:
            scope, scope_pin, template_pin, value, value_pin = _collation_declaration(
                old, old_pin, jobs, selected, sorted(selected, reverse=True))
            result, selection = decision.project(old, old_pin, scope, scope_pin, template_pin, value, value_pin)
            result_pin = result[decision.PIN]
        else:
            from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation

            declarations = [_collation_declaration(old, old_pin, jobs, selected, sorted(selected, reverse=True))]
            status = collation.project(old, old_pin, declarations)
            spec = collation.resolution(status, status[collation.PIN], old, old_pin,
                                        _collation_choices(status, selected), sorted(selected, reverse=True))
            result, selection = collation.resolve(status, status[collation.PIN], old, old_pin, spec, collation.digest(spec))
            result_pin = result[collation.RESULT_PIN]
        source = list(multi_trace_lineage_material)
        if current is not None:
            from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

            source[:2] = [current, current[portfolio.PIN]]
        source[-1] = new_packages if new_packages is not None else list(reversed(source[-1]))
        new, _ = lineage.project(*source)
        return (kind, result, result_pin, 'e' * 64, old, old_pin, selection,
                lineage.digest(selection) if selection is not None else None, new, new[lineage.PIN])
    return make


def _refresh_choices(status, selected):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh

    result = []
    for row in status['jobs']:
        if not row['refresh_decision_required']:
            continue
        package = selected.get(row['job_ordinal'])
        occurrence = next((item for item in row['current_occurrences'] if item['package_ordinal'] == package), None)
        result.append((row['job_ordinal'], refresh.digest(row), 'select_current_occurrence' if occurrence else 'defer',
                       package if occurrence else None, occurrence['occurrence_row_sha256'] if occurrence else None))
    return result


@pytest.mark.parametrize('kind', ['single_declaration', 'collated_declarations'])
@pytest.mark.parametrize('previous', [{1: 2}, {}])
def test_refresh_decision_explicit_reaffirmation_and_deferral(refresh_lineage_material, kind, previous):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    args = refresh_lineage_material(previous, [1, 2], kind=kind)
    status = refresh.project(*args)
    assert status['previous_selected_job_count'] == len(previous)
    assert status['previous_deferred_job_count'] == 2 - len(previous)
    assert status['jobs'][0]['state'] == (refresh.STATES[6] if previous else refresh.STATES[1])
    assert status['jobs'][1]['state'] == refresh.STATES[1]
    assert status['previous_omitted_job_count'] == 0
    assert status['current_trace_lineage_sha256'] != status['previous_trace_lineage_sha256']
    # Package ordinals are reversed. The exact original package is
    # now ordinal 3; ordinal 1 is the identical trace in another package.
    current, current_pin = args[-2:]
    for selected, arrival, relation in [
        ({}, [], refresh.SELECTION_RELATIONS[0]),
        ({1: 3}, [1], refresh.SELECTION_RELATIONS[1] if previous else refresh.SELECTION_RELATIONS[4]),
        ({1: 1}, [1], refresh.SELECTION_RELATIONS[2] if previous else refresh.SELECTION_RELATIONS[4]),
        ({1: 2, 2: 4}, [2, 1], refresh.SELECTION_RELATIONS[3] if previous else refresh.SELECTION_RELATIONS[4]),
    ]:
        choices = _refresh_choices(status, selected)
        spec = refresh.selection(status, status[refresh.PIN], current, current_pin, choices, arrival)
        result, ordinary = refresh.resolve(status, status[refresh.PIN], current, current_pin, spec, refresh.digest(spec))
        assert result['jobs'][0]['selection_relation'] == relation
        assert result['selected_job_count'] == len(selected)
        assert result['deferred_job_count'] == 2 - len(selected)
        assert result['append_selection_available'] is bool(selected)
        assert result['declared_arrival_job_ordinals'] == arrival
        assert all(result[field] is False for field in refresh.FALSE_FIELDS)
        if selected:
            ordinary_choices = _occurrence_choices(current, *((selected[job], job) for job in arrival))
            assert ordinary == lineage.selection(current, current_pin, ordinary_choices)
        else:
            assert ordinary is None


@pytest.mark.parametrize('retained_packages,expected', [
    ([0, 3], 'previous_package_missing_same_trace_alternative_eligible'),
    ([0, 2], 'previous_package_missing_no_same_trace_alternative'),
    ([0], 'previous_package_missing_no_same_trace_alternative'),
])
def test_refresh_decision_distinguishes_missing_package_from_same_trace_alternative(
        refresh_lineage_material, multi_trace_lineage_material, retained_packages, expected):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh

    packages = multi_trace_lineage_material[-1]
    args = refresh_lineage_material({1: 2}, [1], [packages[i] for i in retained_packages])
    report = refresh.project(*args)
    first, second = report['jobs']
    assert first['state'] == expected
    assert second['state'] == refresh.STATES[0]
    assert not second['refresh_decision_required']
    assert report['previous_omitted_job_count'] == 1
    assert first['current_matching_exact_prior_package_occurrence_count'] == 0
    assert first['current_matching_exact_prior_trace_occurrence_count'] == (1 if retained_packages == [0, 3] else 0)


def test_refresh_decision_retained_exact_session_is_not_reappended(
        refresh_lineage_material, decision_append_audit_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as origin

    appended = decision_append_audit_material(origin.KINDS[0], {1: 2}, [[1]])[-2]
    args = refresh_lineage_material({1: 2}, [1, 2], current=appended)
    report = refresh.project(*args)
    row = report['jobs'][0]
    assert row['state'] == refresh.STATES[2]
    assert not row['selection_refresh_available']
    assert not row['current_portfolio_pending']
    choices = _refresh_choices(report, {2: 4})
    new, pin = args[-2:]
    spec = refresh.selection(report, report[refresh.PIN], new, pin, choices, [2])
    result, _ = refresh.resolve(report, report[refresh.PIN], new, pin, spec, refresh.digest(spec))
    assert result['selected_job_count'] == 1 and result['deferred_job_count'] == 1
    with pytest.raises(ValueError):
        refresh.selection(report, report[refresh.PIN], new, pin, _refresh_choices(report, {1: 3}), [1])
    alternate = decision_append_audit_material(origin.KINDS[0], {1: 3}, [[1]])[-2]
    report = refresh.project(*refresh_lineage_material({1: 2}, [1], current=alternate))
    assert report['jobs'][0]['state'] == refresh.STATES[3]


@pytest.mark.parametrize('missing', [True, False])
def test_refresh_decision_missing_or_changed_last_review_remains_blocked(
        refresh_lineage_material, multi_trace_lineage_material, exact_source_history_material, missing):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed

    args = list(refresh_lineage_material({1: 2}, [1, 2]))
    current, current_pin, _, _, _, packages = multi_trace_lineage_material
    snapshots = [exact_source_history_material[0][1], exact_source_history_material[0][5 if missing else 1]]
    history = detailed.project(snapshots)
    new, _ = lineage.project(current, current_pin, history, history[detailed.PIN],
                             [entry[0] for entry in snapshots], [packages[0]])
    args[-2:] = [new, new[lineage.PIN]]
    report = refresh.project(*args)
    assert report['jobs'][0]['state'] == (refresh.STATES[4] if missing else refresh.STATES[5])
    assert not report['jobs'][0]['current_matching_exact_prior_trace_occurrence_count']
    # A different new trace may be explicitly selected if the now-current
    # review matches it; missing binding never permits a new selection.
    assert report['jobs'][0]['selection_refresh_available'] is (not missing)
    assert not report['prior_review_revoked']


@pytest.mark.parametrize('bad', [
    'missing_job', 'reordered_jobs', 'duplicate_job', 'wrong_row_pin', 'old_occurrence_digest',
    'wrong_package', 'defer_with_occurrence', 'select_without_occurrence', 'missing_arrival',
    'duplicate_arrival', 'deferred_arrival', 'bool_arrival', 'unknown_action',
])
def test_refresh_decision_refuses_implicit_or_stale_choices(refresh_lineage_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh

    args = refresh_lineage_material({1: 2}, [1, 2])
    status = refresh.project(*args)
    new, pin = args[-2:]
    choices = [list(row) for row in _refresh_choices(status, {1: 3})]
    arrival = [1]
    if bad == 'missing_job':
        choices.pop()
    elif bad == 'reordered_jobs':
        choices.reverse()
    elif bad == 'duplicate_job':
        choices[1] = choices[0]
    elif bad == 'wrong_row_pin':
        choices[0][1] = '0' * 64
    elif bad == 'old_occurrence_digest':
        choices[0][4] = status['jobs'][0]['previous_occurrence_row_sha256']
    elif bad == 'wrong_package':
        choices[0][3] = 9
    elif bad == 'defer_with_occurrence':
        choices[0][2] = 'defer'
    elif bad == 'select_without_occurrence':
        choices[0][3:] = [None, None]
    elif bad == 'missing_arrival':
        arrival = []
    elif bad == 'duplicate_arrival':
        arrival = [1, 1]
    elif bad == 'deferred_arrival':
        arrival = [1, 2]
    elif bad == 'bool_arrival':
        arrival = [True]
    elif bad == 'unknown_action':
        choices[0][2] = 'auto'
    with pytest.raises(ValueError):
        refresh.selection(status, status[refresh.PIN], new, pin, choices, arrival)


@pytest.mark.parametrize('bad', ['identical_lineage', 'different_frozen_population',
                                   'different_prepared_package', 'wrong_old_result_pin',
                                   'wrong_current_pin', 'expanded_job_scope'])
def test_refresh_decision_requires_exact_distinct_lineage_and_previous_scope(refresh_lineage_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    args = list(deepcopy(refresh_lineage_material({1: 2}, [1])))
    if bad == 'identical_lineage':
        args[-2:] = args[4:6]
    elif bad == 'different_frozen_population':
        args[-2]['frozen_population_sha256'] = '0' * 64
        reseal(args[-2], lineage.PIN)
        args[-1] = args[-2][lineage.PIN]
    elif bad == 'different_prepared_package':
        args[-2]['prepared_review_package_sha256'] = '0' * 64
        reseal(args[-2], lineage.PIN)
        args[-1] = args[-2][lineage.PIN]
    elif bad == 'wrong_old_result_pin':
        args[2] = '0' * 64
    elif bad == 'wrong_current_pin':
        args[-1] = '0' * 64
    elif bad == 'expanded_job_scope':
        status = refresh.project(*args)
        choices = _refresh_choices(status, {1: 3})
        row = status['jobs'][1]
        choices.append((2, refresh.digest(row), 'defer', None, None))
        with pytest.raises(ValueError):
            refresh.selection(status, status[refresh.PIN], args[-2], args[-1], choices, [1])
        return
    with pytest.raises(ValueError):
        refresh.project(*args)


def test_refresh_decision_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-refresh', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def refresh_append_audit_material(refresh_lineage_material, decision_append_audit_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as origin
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage

    def make(prior, scopes, selected, kind=origin.KINDS[0]):
        args = refresh_lineage_material(prior, scopes, kind=kind)
        current, current_pin = args[-2:]
        status = refresh.project(*args)
        order = sorted(selected, reverse=True)
        choices = _refresh_choices(status, selected)
        spec = refresh.selection(status, status[refresh.PIN], current, current_pin, choices, order)
        spec_pin = refresh.digest(spec)
        result, ordinary = refresh.resolve(status, status[refresh.PIN], current, current_pin, spec, spec_pin)
        # Reordering the source packages changes their occurrence digests
        # and ordinals, not the underlying authoritative transition.
        previous_packages = {number: 5 - package for number, package in selected.items()}
        if previous_packages:
            next_portfolio, transition = decision_append_audit_material(
                origin.KINDS[0], previous_packages, [sorted(previous_packages)])[-2:]
        else:
            next_portfolio, transition = decision_append_audit_material(
                origin.KINDS[0], {1: 2}, [[1]])[-2:]
        return (status, status[refresh.PIN], spec, spec_pin, result,
                result[refresh.RESULT_PIN], 'c' * 64, current, current_pin, ordinary,
                lineage.digest(ordinary) if ordinary is not None else None, next_portfolio, transition)
    return make


@pytest.mark.parametrize('kind', ['single_declaration', 'collated_declarations'])
@pytest.mark.parametrize('prior,scope,selected,relation', [
    ({1: 2}, [1, 2], {1: 3}, 'explicitly_reaffirmed_exact_prior_package_occurrence'),
    ({1: 2}, [1], {1: 1}, 'explicitly_selected_same_trace_different_package'),
    ({1: 2}, [1, 2], {1: 2, 2: 4}, 'explicitly_selected_different_trace'),
    ({}, [1, 2], {1: 3}, 'explicitly_selected_after_previous_deferral'),
])
def test_refresh_append_audit_binds_fresh_human_decisions_and_transition(
        refresh_append_audit_material, kind, prior, scope, selected, relation):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append as audit
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as origin

    args = refresh_append_audit_material(prior, scope, selected, kind)
    report = audit.project(*args)
    assert report['new_session_count'] == len(selected)
    assert report['outside_previous_scope_count'] == 2 - len(scope)
    assert report['explicitly_deferred_job_count'] == len(scope) - len(selected)
    assert report['job_state_counts'][origin.STATES[0]] == len(selected)
    assert report['declared_arrival_job_ordinals'] == sorted(selected, reverse=True)
    assert report['selection_relation_counts'][relation] >= 1
    assert report['jobs'][0]['refreshed_selection_relation'] == relation
    assert report['previous_session_prefix_preserved']
    assert report['nonselected_job_retention_preserved']
    assert all(report[field] is False for field in audit.FALSE_FIELDS)
    assert report['next_session_capacity'] == report['previous_session_capacity'] - len(selected)
    assert audit.project(*args) == report


def test_refresh_append_refuses_deferred_only_outcome(refresh_append_audit_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append as audit

    args = refresh_append_audit_material({1: 2}, [1, 2], {})
    assert args[9] is None
    with pytest.raises(ValueError):
        audit.project(*args)


@pytest.mark.parametrize('bad', [
    'refresh_status_pin', 'refresh_selection_pin', 'refresh_result_pin',
    'refresh_package_pin', 'current_lineage_pin', 'ordinary_selection_pin',
    'wrong_refresh_scope', 'wrong_result_selection_relation', 'wrong_result_order',
    'wrong_result_trace', 'wrong_result_count', 'wrong_result_flags',
    'wrong_ordinary_selection', 'wrong_transition_order', 'wrong_next_capacity',
    'wrong_transition_trace', 'wrong_transition_coverage', 'wrong_current_lineage',
])
def test_refresh_append_refuses_inexact_or_detached_artifacts(refresh_append_audit_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append as audit
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    args = list(deepcopy(refresh_append_audit_material({1: 2}, [1, 2], {1: 3, 2: 4})))
    status, _, spec, _, result, _, _, current, _, ordinary, _, next_portfolio, transition = args
    if bad == 'refresh_status_pin':
        args[1] = '0' * 64
    elif bad == 'refresh_selection_pin':
        args[3] = '0' * 64
    elif bad == 'refresh_result_pin':
        args[5] = '0' * 64
    elif bad == 'refresh_package_pin':
        args[6] = 'invalid'
    elif bad == 'current_lineage_pin':
        args[8] = '0' * 64
    elif bad == 'ordinary_selection_pin':
        args[10] = '0' * 64
    elif bad == 'wrong_refresh_scope':
        status['jobs'][0]['refresh_decision_required'] = False
        reseal(status, refresh.PIN)
        args[1] = status[refresh.PIN]
    elif bad == 'wrong_result_selection_relation':
        result['jobs'][0]['selection_relation'] = refresh.SELECTION_RELATIONS[3]
    elif bad == 'wrong_result_order':
        result['declared_arrival_job_ordinals'].reverse()
    elif bad == 'wrong_result_trace':
        result['jobs'][0]['selected_trace_sha256'] = '0' * 64
    elif bad == 'wrong_result_count':
        result['selected_job_count'] = 1
    elif bad == 'wrong_result_flags':
        result['execution_authorized'] = True
    elif bad == 'wrong_ordinary_selection':
        ordinary['selected_occurrences'].reverse()
        args[10] = lineage.digest(ordinary)
    elif bad == 'wrong_transition_order':
        transition['newly_retained_sessions'].reverse()
    elif bad == 'wrong_next_capacity':
        next_portfolio['remaining_session_capacity'] += 1
        reseal(next_portfolio, portfolio.PIN)
        transition['current_portfolio_sha256'] = next_portfolio[portfolio.PIN]
    elif bad == 'wrong_transition_trace':
        transition['newly_retained_sessions'][0]['trace_sha256'] = '0' * 64
    elif bad == 'wrong_transition_coverage':
        transition['current_coverage_sha256'] = '0' * 64
    elif bad == 'wrong_current_lineage':
        current['source_history_sha256'] = '0' * 64
        reseal(current, lineage.PIN)
        args[8] = current[lineage.PIN]
    if bad.startswith('wrong_result_'):
        reseal(result, refresh.RESULT_PIN)
        args[5] = result[refresh.RESULT_PIN]
    if bad.startswith('wrong_transition_') or bad == 'wrong_next_capacity':
        reseal(transition, portfolio.TRANSITION_PIN)
    with pytest.raises(ValueError):
        audit.project(*args)


def test_refresh_append_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-refresh-append', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()

@pytest.mark.parametrize('bad', [
    b'', b'{} ', b'[]', b'{"a":1,"a":1}', b'{"a":1, "b":2}', b'\xff',
])
def test_append_integrity_requires_exact_canonical_object_bytes(bad):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrity

    with pytest.raises((ValueError, UnicodeError)):
        integrity._json(bad)


def test_append_integrity_requires_explicit_kind_and_independent_digest(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrity

    with pytest.raises(ValueError):
        integrity.preview(integrity.KINDS[0], tmp_path, 'a' * 64, 100000)
    with pytest.raises(ValueError):
        integrity.project('unknown', {}, 'a' * 64, 100000)
    with pytest.raises(ValueError):
        integrity.project(integrity.KINDS[0], {}, 'invalid', 100000)
    with pytest.raises(ValueError):
        integrity.project(integrity.KINDS[0], {}, 'a' * 64, 0)


def test_append_integrity_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-integrity', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def append_history_chain_material(monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_history_operator as history
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrity

    # This fixture isolates chain arithmetic and exact adjacency from
    # individual source reproduction. The full integration above exercises
    # the real artifact integrity verifier on retained append packages.
    portfolioop, lineageop = history.portfolioop, history.lineageop
    portfolio, coverage = history.portfolio, history.coverage
    def pin(value):
        return sha256(value.encode()).hexdigest()
    def entry(number, before, added, membership_before, memberships_added, kind):
        after = before + added
        old_portfolio, new_portfolio = pin('portfolio-' + str(number - 1)), pin('portfolio-' + str(number))
        old_coverage, new_coverage = pin('coverage-' + str(number - 1)), pin('coverage-' + str(number))
        value = {
            portfolioop.INDEX: {'sessions': [{'binding': i, 'session_bytes_sha256': pin('binding-' + str(i))}
                                             for i in range(1, after + 1)]},
            portfolioop.COVERAGE: {coverage.PIN: new_coverage, 'session_count': after,
                                   'sessions': [{'session_ordinal': i, 'trace_sha256': pin('trace-' + str(i))}
                                                for i in range(1, after + 1)]},
            portfolioop.PORTFOLIO: {portfolio.PIN: new_portfolio,
                                   'remaining_session_capacity': coverage.MAX_SESSIONS - after,
                                   'pending_supplement_count': coverage.MAX_SESSIONS - after,
                                   'pending_source_membership_count': membership_before - memberships_added},
            portfolioop.TRANSITION: {portfolio.TRANSITION_PIN: pin('transition-' + str(number)),
                                     'baseline_coverage_sha256': pin('baseline'),
                                     'previous_portfolio_sha256': old_portfolio,
                                     'current_portfolio_sha256': new_portfolio,
                                     'previous_coverage_sha256': old_coverage,
                                     'current_coverage_sha256': new_coverage,
                                     'previous_session_count': before, 'new_session_count': added,
                                     'current_session_count': after,
                                     'newly_retained_source_membership_count': memberships_added},
            lineageop.STATUS: {'baseline_coverage_sha256': pin('baseline'),
                               'current_portfolio_sha256': old_portfolio,
                               'current_coverage_sha256': old_coverage,
                               'remaining_session_capacity': coverage.MAX_SESSIONS - before},
        }
        files = {name: history.canonical(row) for name, row in value.items()}
        return kind, files, pin('receipt-' + str(number)), 100000

    def verified(kind, files, expected, limit):
        assert kind in integrity.KINDS
        assert history.matrix.pin(expected)
        assert limit == 100000
        values = history._read_values(files)
        transition = values[portfolioop.TRANSITION]
        after = values[portfolioop.PORTFOLIO]
        result = {
            'verified_byte_count': sum(map(len, files.values())),
            'previous_portfolio_sha256': transition['previous_portfolio_sha256'],
            'next_portfolio_sha256': after[portfolio.PIN],
            'ordinary_lineage_receipt_sha256': pin('ordinary-' + expected),
            'portfolio_transition_sha256': transition[portfolio.TRANSITION_PIN],
            'previous_session_count': transition['previous_session_count'],
            'new_session_count': transition['new_session_count'],
            'next_session_count': transition['current_session_count'],
            'remaining_session_capacity': after['remaining_session_capacity'],
            'retained_human_decision_audit_present': kind != integrity.KINDS[0],
            'explicitly_deferred_job_count': None if kind == integrity.KINDS[0] else 0,
            'outside_decision_scope_count': None if kind == integrity.KINDS[0] else 1,
        }
        result[integrity.PIN] = history.digest(result)
        return result

    monkeypatch.setattr(integrity, 'project', verified)
    return [
        entry(1, 2, 1, 30, 3, integrity.KINDS[0]),
        entry(2, 3, 2, 27, 8, integrity.KINDS[1]),
        entry(3, 5, 1, 19, 4, integrity.KINDS[2]),
    ]


def test_append_history_exact_chain_and_paging(append_history_chain_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_history_operator as history
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrity

    entries = append_history_chain_material
    report = history.project(entries, history.MAX_INPUT_BYTES)
    assert report['package_count'] == 3 and report['adjacent_transition_count'] == 2
    assert report['package_kind_counts'] == dict.fromkeys(integrity.KINDS, 1)
    assert report['first_previous_session_count'] == 2
    assert report['cumulative_new_session_count'] == 4
    assert report['last_next_session_count'] == 6
    assert report['last_remaining_session_capacity'] == history.coverage.MAX_SESSIONS - 6
    assert report['cumulative_newly_retained_source_membership_count'] == 15
    assert report['last_pending_source_membership_count'] == 15
    assert [row['preserved_session_prefix_count'] for row in report['adjacent_transitions']] == [3, 5]
    assert all(report[field] is False for field in history.FALSE_FIELDS)
    assert report['first_previous_session_prefix_not_independently_reproduced']
    assert history.project(entries, history.MAX_INPUT_BYTES) == report
    page = history.page(report, report[history.PIN], 0, 2)
    assert page['returned_package_count'] == 2 and page['next_offset'] == 2
    assert page['remaining_package_count'] == 1
    assert page['original_package_count'] == 3
    assert page['cumulative_new_session_count'] == 4
    last = history.page(report, report[history.PIN], 2, 2)
    assert last['returned_package_count'] == 1 and last['next_offset'] is None
    assert last['packages'] == report['packages'][2:]
    empty = history.page(report, report[history.PIN], 3, 1)
    assert empty['returned_package_count'] == 0 and empty['packages'] == []
    for offset, limit in ((-1, 1), (4, 1), (0, 0), (0, 11), (True, 1)):
        with pytest.raises(ValueError):
            history.page(report, report[history.PIN], offset, limit)
    with pytest.raises(ValueError):
        history.page(report, '0' * 64, 0, 1)


@pytest.mark.parametrize('bad', [
    'reverse', 'skip', 'duplicate', 'portfolio', 'coverage', 'baseline', 'session_binding',
    'coverage_session', 'session_count', 'capacity', 'pending_supplement', 'pending_membership',
    'repeated_next_portfolio', 'repeated_next_coverage', 'too_small_budget',
])
def test_append_history_refuses_broken_or_replayed_chain(append_history_chain_material, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_history_operator as history

    entries = deepcopy(append_history_chain_material)
    p, l = history.portfolioop, history.lineageop
    if bad == 'reverse':
        entries.reverse()
    elif bad == 'skip':
        del entries[1]
    elif bad == 'duplicate':
        entries.insert(1, entries[0])
    elif bad == 'too_small_budget':
        with pytest.raises(ValueError):
            history.project(entries, 1)
        return
    else:
        files = entries[1][1]
        values = history._read_values(files)
        if bad == 'portfolio':
            values[p.TRANSITION]['previous_portfolio_sha256'] = '0' * 64
        elif bad == 'coverage':
            values[p.TRANSITION]['previous_coverage_sha256'] = '0' * 64
        elif bad == 'baseline':
            values[l.STATUS]['baseline_coverage_sha256'] = '0' * 64
        elif bad == 'session_binding':
            values[p.INDEX]['sessions'][0]['session_bytes_sha256'] = '0' * 64
        elif bad == 'coverage_session':
            values[p.COVERAGE]['sessions'][0]['trace_sha256'] = '0' * 64
        elif bad == 'session_count':
            values[p.TRANSITION]['previous_session_count'] -= 1
        elif bad == 'capacity':
            values[l.STATUS]['remaining_session_capacity'] += 1
        elif bad == 'pending_supplement':
            values[p.PORTFOLIO]['pending_supplement_count'] += 1
        elif bad == 'pending_membership':
            values[p.PORTFOLIO]['pending_source_membership_count'] += 1
        elif bad == 'repeated_next_portfolio':
            values[p.PORTFOLIO][history.portfolio.PIN] = values[p.TRANSITION]['previous_portfolio_sha256']
        elif bad == 'repeated_next_coverage':
            values[p.TRANSITION]['current_coverage_sha256'] = values[p.TRANSITION]['previous_coverage_sha256']
        for name, row in values.items():
            files[name] = history.canonical(row)
    with pytest.raises(ValueError):
        history.project(entries, history.MAX_INPUT_BYTES)


def test_append_history_index_pins_and_disjoint_paths(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_history_operator as history
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrity

    first = (integrity.KINDS[0], tmp_path / 'one', 'a' * 64, 100000)
    second = (integrity.KINDS[1], tmp_path / 'two', 'b' * 64, 100000)
    value = history.specification([first, second])
    assert history.validate_specification(value, history.digest(value)) == [first, second]
    with pytest.raises(ValueError):
        history.validate_specification(value, '0' * 64)
    for entries in ([first], [first, first], [first, (second[0], first[1] / 'nested', *second[2:])],
                    [first, (second[0], first[1], *second[2:])], [first, ('bad', *second[1:])],
                    [first, (*second[:2], 'invalid', second[-1])],
                    [first, (*second[:3], 0)]):
        with pytest.raises((ValueError, OSError)):
            history.specification(entries)
    altered = deepcopy(value)
    altered['packages'].reverse()
    with pytest.raises(ValueError):
        history.validate_specification(altered, history.digest(altered))


def test_append_history_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-history', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()

@pytest.fixture
def external_handoff_context(refresh_append_audit_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append as audit
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrity
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio

    args = refresh_append_audit_material({1: 2}, [1, 2], {1: 3})
    audit_value = audit.project(*args)
    current, current_pin, selection, selection_pin, next_portfolio, transition = args[7:]
    package_pin = 'a' * 64
    summary = {
        'format': integrity.FORMAT, 'outer_receipt_sha256': package_pin,
        'package_kind': handoff.KINDS[2], 'ordinary_lineage_selection_bytes_sha256': selection_pin,
        'artifact_only_integrity_verified': True, 'source_inputs_reproduced': False,
        'source_paths_followed': False, 'previous_portfolio_sha256': current['current_portfolio_sha256'],
        'next_portfolio_sha256': transition['current_portfolio_sha256'],
        'new_session_count': 1, 'previous_session_count': 2, 'next_session_count': 3,
        'remaining_session_capacity': next_portfolio['remaining_session_capacity'],
        'prepared_job_count': len(current['jobs']), 'retained_human_decision_audit_present': True,
    }
    summary[integrity.PIN] = handoff.digest(summary)
    def make(jobs, mode, task):
        spec = handoff.scope(handoff.KINDS[2], package_pin, current, current_pin, jobs, mode, task)
        return handoff.project(handoff.KINDS[2], package_pin, summary, summary[integrity.PIN],
                               current, current_pin, selection, selection_pin, next_portfolio, transition,
                               audit_value, spec, handoff.digest(spec))
    return make


@pytest.mark.parametrize('mode', ['job_summary', 'occurrence_detail'])
@pytest.mark.parametrize('jobs', [[1], [2], [1, 2]])
@pytest.mark.parametrize('task', ['identify_evidence_gaps', 'compare_retained_alternatives',
                                  'plan_further_human_review', 'summarize_retained_progress'])
def test_external_handoff_scope_and_denominator(external_handoff_context, mode, jobs, task):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff

    value = external_handoff_context(jobs, mode, task)
    assert value['analysis_task'] == task
    assert value['original']['prepared_job_count'] == 2
    assert value['selected']['prepared_job_count'] == len(jobs)
    assert value['omitted']['prepared_job_count'] == 2 - len(jobs)
    assert value['selected']['newly_retained_job_count'] == int(1 in jobs)
    assert value['selected']['remaining_pending_job_count'] == int(2 in jobs)
    assert value['original']['retained_append_outcome_counts'][handoff.OUTCOMES[2]] == 1
    assert [row['job_ordinal'] for row in value['jobs']] == jobs
    for key in ('trace_occurrence_count', 'matching_pending_occurrence_count_before_append',
                'jobs_with_matching_pending_occurrences_before_append', 'newly_retained_job_count',
                'remaining_pending_job_count', 'previously_retained_job_count'):
        assert value['selected'][key] + value['omitted'][key] == value['original'][key]
    assert all(value[key] is False for key in handoff.FALSE_FIELDS)
    assert value['all_occurrences_for_scoped_jobs_included'] is (mode == 'occurrence_detail')
    for row in value['jobs']:
        assert ('occurrences' in row) is (mode == 'occurrence_detail')
        assert ('selected_occurrence_reference' in row) is (mode == 'occurrence_detail')
        assert row['reference'] in value['reference_roster']
        if mode == 'occurrence_detail':
            assert len(row['occurrences']) == row['trace_occurrence_count']
            assert all(item['reference'] in value['reference_roster'] for item in row['occurrences'])
    assert value == external_handoff_context(jobs, mode, task)


@pytest.mark.parametrize('jobs', [[], [1, 1], [2, 1], [3], [True], ['1']])
def test_external_handoff_refuses_implicit_duplicate_or_foreign_scope(external_handoff_context, jobs):
    with pytest.raises(ValueError):
        external_handoff_context(jobs, 'job_summary', 'identify_evidence_gaps')


def _valid_external_analysis(context, handoff, analysis):
    value = analysis.blank(context, context[handoff.PIN])
    for row in value['jobs']:
        row['assessment'] = 'analysis_provided'
        row['claims'] = [{
            'kind': 'hypothesis', 'text': 'Further review may be needed for ' + row['job_reference'] + '.',
            'references': [row['job_reference'], 'S'],
        }]
    if len(value['jobs']) == 2:
        value['cross_job_claims'] = [{
            'kind': 'evidence_question', 'text': 'What shared evidence would permit a comparison?',
            'references': [row['job_reference'] for row in value['jobs']],
        }]
    return value


@pytest.mark.parametrize('mode', ['job_summary', 'occurrence_detail'])
@pytest.mark.parametrize('states', [('not_assessed', 'not_assessed'), ('insufficient_evidence', 'analysis_provided'),
                                    ('analysis_provided', 'analysis_provided')])
def test_external_analysis_requires_explicit_assessment_and_scoped_claims(external_handoff_context, mode, states):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis

    context = external_handoff_context([1, 2], mode, 'identify_evidence_gaps')
    response = _valid_external_analysis(context, handoff, analysis)
    for row, state in zip(response['jobs'], states):
        row['assessment'] = state
        if state == 'not_assessed':
            row['claims'] = []
        elif state == 'insufficient_evidence':
            row['claims'][0]['kind'] = 'evidence_question'
    if 'not_assessed' in states:
        response['cross_job_claims'] = []
    response_pin = analysis.digest(response)
    result = analysis.validate(context, context[handoff.PIN], response, response_pin)
    assert result['scoped_prepared_job_count'] == 2
    assert result['all_claim_references_structurally_in_scope']
    assert result['total_claim_count'] == sum(len(row['claims']) for row in response['jobs']) + len(response['cross_job_claims'])
    assert all(result[field] is False for field in analysis.FALSE_FIELDS)
    assert result['human_review_required_before_use']
    assert sum(result['job_assessment_counts'].values()) == 2
    assert sum(result['claim_kind_counts'].values()) == result['total_claim_count']
    for row in response['jobs']:
        for claim in row['claims']:
            assert claim['text'].encode() not in analysis.canonical(result)


@pytest.mark.parametrize('bad', [
    'blank', 'wrong_handoff', 'wrong_task', 'wrong_format', 'wrong_response_pin', 'authorizing',
    'extra_field', 'missing_job', 'reversed_jobs', 'duplicate_job', 'unknown_assessment',
    'unassessed_claims', 'insufficient_hypothesis', 'empty_analysis', 'unknown_kind', 'empty_text',
    'control_text', 'bidi_text', 'oversized_text', 'extra_claim_field', 'empty_refs', 'duplicate_refs',
    'summary_only_ref', 'foreign_job', 'unknown_occurrence', 'summary_mode_occurrence',
    'cross_one_job', 'cross_unassessed', 'cross_insufficient', 'duplicate_claim', 'too_many_claims',
])
def test_external_analysis_rejects_malformed_or_out_of_scope_response(external_handoff_context, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis

    context = external_handoff_context([1, 2], 'job_summary', 'identify_evidence_gaps')
    response = _valid_external_analysis(context, handoff, analysis)
    first, second = response['jobs']
    claim = first['claims'][0]
    if bad == 'blank':
        response = analysis.blank(context, context[handoff.PIN])
    elif bad == 'wrong_handoff':
        response['handoff_sha256'] = '0' * 64
    elif bad == 'wrong_task':
        response['analysis_task'] = handoff.TASKS[1]
    elif bad == 'wrong_format':
        response['format'] = 'unexpected'
    elif bad == 'authorizing':
        response['execution_authorized'] = True
    elif bad == 'extra_field':
        response['command'] = 'run something'
    elif bad == 'missing_job':
        response['jobs'].pop()
    elif bad == 'reversed_jobs':
        response['jobs'].reverse()
    elif bad == 'duplicate_job':
        response['jobs'][1] = deepcopy(first)
    elif bad == 'unknown_assessment':
        first['assessment'] = 'approved'
    elif bad == 'unassessed_claims':
        first['assessment'] = 'not_assessed'
    elif bad == 'insufficient_hypothesis':
        first['assessment'] = 'insufficient_evidence'
    elif bad == 'empty_analysis':
        first['claims'] = []
    elif bad == 'unknown_kind':
        claim['kind'] = 'verified_truth'
    elif bad == 'empty_text':
        claim['text'] = ''
    elif bad == 'control_text':
        claim['text'] = 'line one\nline two'
    elif bad == 'bidi_text':
        claim['text'] = 'text\u202e'
    elif bad == 'oversized_text':
        claim['text'] = 'x' * 1001
    elif bad == 'extra_claim_field':
        claim['execute'] = True
    elif bad == 'empty_refs':
        claim['references'] = []
    elif bad == 'duplicate_refs':
        claim['references'] = ['J01', 'J01']
    elif bad == 'summary_only_ref':
        claim['references'] = ['S']
    elif bad == 'foreign_job':
        claim['references'] = ['J01', 'J02']
    elif bad == 'unknown_occurrence':
        claim['references'] = ['J01-O99']
    elif bad == 'summary_mode_occurrence':
        claim['references'] = ['J01-O01']
    elif bad == 'cross_one_job':
        response['cross_job_claims'][0]['references'] = ['J01', 'S']
    elif bad == 'cross_unassessed':
        second['assessment'], second['claims'] = 'not_assessed', []
    elif bad == 'cross_insufficient':
        second['assessment'] = 'insufficient_evidence'
        second['claims'][0]['kind'] = 'evidence_question'
        response['cross_job_claims'][0]['kind'] = 'hypothesis'
    elif bad == 'duplicate_claim':
        first['claims'].append(deepcopy(claim))
    elif bad == 'too_many_claims':
        first['claims'] = [dict(claim, text='Claim ' + str(i)) for i in range(7)]
    pin = '0' * 64 if bad == 'wrong_response_pin' else analysis.digest(response)
    with pytest.raises(ValueError):
        analysis.validate(context, context[handoff.PIN], response, pin)


def test_external_analysis_accepts_exact_occurrence_alias_and_refuses_omitted_job(external_handoff_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis

    context = external_handoff_context([1], 'occurrence_detail', 'compare_retained_alternatives')
    value = _valid_external_analysis(context, handoff, analysis)
    occurrence = context['jobs'][0]['occurrences'][0]['reference']
    value['jobs'][0]['claims'][0]['references'] = [occurrence]
    result = analysis.validate(context, context[handoff.PIN], value, analysis.digest(value))
    assert result['referenced_distinct_alias_count'] == 1
    assert result['omitted_prepared_job_count'] == 1
    value['jobs'][0]['claims'][0]['references'].append('J02')
    with pytest.raises(ValueError):
        analysis.validate(context, context[handoff.PIN], value, analysis.digest(value))


def test_external_handoff_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()

@pytest.fixture
def model_claim_review_material(external_handoff_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review

    context = external_handoff_context([1, 2], 'occurrence_detail', 'identify_evidence_gaps')
    response = _valid_external_analysis(context, handoff, analysis)
    response['jobs'][0]['claims'][0]['text'] = '<script>alert("untrusted")</script>'
    context_pin = context[handoff.PIN]
    response_pin = analysis.digest(response)
    validated = analysis.validate(context, context_pin, response, response_pin)
    return context, context_pin, response, response_pin, validated, validated[analysis.PIN]


@pytest.mark.parametrize('states', [
    ('unreviewed', 'unreviewed', 'unreviewed'),
    ('rejected_for_followup', 'needs_more_evidence', 'candidate_for_human_followup'),
    ('candidate_for_human_followup', 'unreviewed', 'needs_more_evidence'),
])
def test_model_claim_review_preserves_denominators_and_untrusted_text(model_claim_review_material, states):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review

    original = model_claim_review_material
    blank = review.template(*original)
    assert [row['claim_reference'] for row in blank['claims']] == ['J01-C01', 'J02-C01', 'X-C01']
    assert all(row['disposition'] is None and row['review_reason'] is None for row in blank['claims'])
    choices = [(row['claim_reference'], row['model_claim_sha256'], state,
                None if state == 'unreviewed' else 'Private reviewer reason ' + row['claim_reference'])
               for row, state in zip(blank['claims'], states)]
    template_pin = review.digest(blank)
    declaration = review.declaration(*original, template_pin, choices)
    declaration_pin = review.digest(declaration)
    result = review.project(*original, template_pin, declaration, declaration_pin)
    assert result['original_model_claim_count'] == 3
    assert result['human_disposition_supplied_claim_count'] == sum(state != 'unreviewed' for state in states)
    assert result['unreviewed_claim_count'] == states.count('unreviewed')
    assert result['all_original_claims_have_nonunreviewed_disposition'] is all(
        state != 'unreviewed' for state in states)
    assert [row['disposition'] for row in result['claims']] == list(states)
    assert sum(result['claim_disposition_counts'].values()) == 3
    assert result['claim_group_disposition_counts']['cross_job'][states[2]] == 1
    assert all(result[field] is False for field in review.FALSE_FIELDS)
    assert result['further_company_controlled_approval_required']
    raw = review.canonical(result)
    assert b'<script>' not in raw and b'Private reviewer reason' not in raw
    assert result == review.project(*original, template_pin, declaration, declaration_pin)


@pytest.mark.parametrize('bad', [
    'missing_claim', 'extra_claim', 'reversed_claims', 'duplicate_claim', 'wrong_claim_digest',
    'wrong_claim_reference', 'unknown_disposition', 'null_reviewed_reason', 'unreviewed_reason',
    'empty_reason', 'oversized_reason', 'control_reason', 'wrong_template_pin',
])
def test_model_claim_review_refuses_incomplete_or_inexact_dispositions(model_claim_review_material, bad):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review

    original = model_claim_review_material
    blank = review.template(*original)
    choices = [[row['claim_reference'], row['model_claim_sha256'], 'needs_more_evidence',
                'Need further evidence.'] for row in blank['claims']]
    template_pin = review.digest(blank)
    if bad == 'missing_claim':
        choices.pop()
    elif bad == 'extra_claim':
        choices.append(choices[-1])
    elif bad == 'reversed_claims':
        choices.reverse()
    elif bad == 'duplicate_claim':
        choices[1] = choices[0]
    elif bad == 'wrong_claim_digest':
        choices[0][1] = '0' * 64
    elif bad == 'wrong_claim_reference':
        choices[0][0] = 'J09-C01'
    elif bad == 'unknown_disposition':
        choices[0][2] = 'approved'
    elif bad == 'null_reviewed_reason':
        choices[0][3] = None
    elif bad == 'unreviewed_reason':
        choices[0][2] = 'unreviewed'
    elif bad == 'empty_reason':
        choices[0][3] = ''
    elif bad == 'oversized_reason':
        choices[0][3] = 'a' * 1001
    elif bad == 'control_reason':
        choices[0][3] = 'a\nb'
    elif bad == 'wrong_template_pin':
        template_pin = '0' * 64
    with pytest.raises(ValueError):
        review.declaration(*original, template_pin, choices)


def test_model_claim_review_zero_claims_not_completed_human_review(external_handoff_context):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review

    context = external_handoff_context([1, 2], 'job_summary', 'summarize_retained_progress')
    pin = context[handoff.PIN]
    response = analysis.blank(context, pin)
    for row in response['jobs']:
        row['assessment'] = 'not_assessed'
    response_pin = analysis.digest(response)
    validated = analysis.validate(context, pin, response, response_pin)
    original = context, pin, response, response_pin, validated, validated[analysis.PIN]
    blank = review.template(*original)
    assert blank['claims'] == []
    template_pin = review.digest(blank)
    declaration = review.declaration(*original, template_pin, [])
    result = review.project(*original, template_pin, declaration, review.digest(declaration))
    assert result['zero_original_model_claims']
    assert not result['all_original_claims_have_nonunreviewed_disposition']
    assert result['human_disposition_supplied_claim_count'] == 0
    assert all(row['zero_original_claims'] for row in result['jobs'])
    assert all(not row['all_original_job_claims_have_nonunreviewed_disposition'] for row in result['jobs'])


def test_model_claim_review_static_html_escapes_all_untrusted_text(model_claim_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review_operator as op

    original = model_claim_review_material
    context, _, response, _, validated, _ = original
    raw = op._html(context, response, validated, review._roster(*original))
    assert b'<script>alert' not in raw
    assert b'&lt;script&gt;alert' in raw
    assert b'Content-Security-Policy' in raw
    assert b'form-action' in raw
    assert b'not instructions' in raw
    assert b'<form' not in raw and b'<script' not in raw


def test_model_claim_review_refuses_resealed_authorizing_declaration(model_claim_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review

    original = model_claim_review_material
    blank = review.template(*original)
    template_pin = review.digest(blank)
    choices = [(row['claim_reference'], row['model_claim_sha256'], 'unreviewed', None)
               for row in blank['claims']]
    declaration = review.declaration(*original, template_pin, choices)
    for key in ('execution_authorized', 'external_distribution_authorized'):
        altered = deepcopy(declaration)
        altered[key] = True
        with pytest.raises(ValueError):
            review.project(*original, template_pin, altered, review.digest(altered))
    with pytest.raises(ValueError):
        review.project(*original, template_pin, declaration, '0' * 64)


def test_model_claim_review_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-review', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()

@pytest.mark.parametrize('bad', [
    b'', b'[]', b'null', b'{"a":1,"a":2}', b'{"a":{"x":1,"x":2}}',
    b'{"a":NaN}', b'{"a":Infinity}', b'{"a":-Infinity}',
    b'{"a":1e9999}', b'{"a":1} {"b":2}', b'prefix {"a":1}',
    b'```json\\n{"a":1}\\n```', b'\xef\xbb\xbf{}', b'\xff{}',
])
def test_external_response_prepare_rejects_non_strict_json(bad):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator as op

    with pytest.raises((ValueError, UnicodeError)):
        op.parse(bad, sha256(bad).hexdigest())


def test_external_response_prepare_preserves_structure_without_repair(model_claim_review_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator as op
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis

    context, context_pin, response, response_pin, validated, validated_pin = model_claim_review_material
    raw = json.dumps(response, indent=4, ensure_ascii=False).encode('utf-8')
    raw_pin = sha256(raw).hexdigest()
    value, encoded, canonical_pin = op.parse(raw, raw_pin)
    assert value == response and encoded == analysis.canonical(response)
    assert canonical_pin == response_pin
    files, receipt = op.project(context, context_pin, 'a' * 64, raw, raw_pin, op.MAX_PACKAGE_BYTES)
    assert receipt['raw_model_response_bytes_sha256'] == raw_pin
    assert receipt['canonical_model_response_bytes_sha256'] == response_pin
    assert receipt['analysis_validation_sha256'] == validated_pin
    assert files[op.CANONICAL] == encoded
    assert files[op.VALIDATION] == analysis.canonical(validated)
    assert not receipt['raw_was_already_canonical']
    assert all(receipt[field] is False for field in op.FALSE_FIELDS)
    assert op.project(context, context_pin, 'a' * 64, raw, raw_pin, op.MAX_PACKAGE_BYTES) == (files, receipt)
    canonical_files, canonical_receipt = op.project(
        context, context_pin, 'a' * 64, encoded, response_pin, op.MAX_PACKAGE_BYTES)
    assert canonical_receipt['raw_was_already_canonical']
    assert canonical_files[op.CANONICAL] == encoded
    with pytest.raises(ValueError):
        op.project(context, context_pin, 'a' * 64, raw, raw_pin, 1)
    with pytest.raises(ValueError):
        op.parse(raw, '0' * 64)


def test_external_response_prepare_does_not_fix_invalid_claims(model_claim_review_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator as op

    context, context_pin, response, *_ = model_claim_review_material
    altered = deepcopy(response)
    altered['jobs'][0]['claims'][0]['references'] = ['J09']
    raw = json.dumps(altered, indent=2).encode('utf-8')
    with pytest.raises(ValueError):
        op.project(context, context_pin, 'a' * 64, raw, sha256(raw).hexdigest(), op.MAX_PACKAGE_BYTES)
    altered = deepcopy(response)
    altered['execution_authorized'] = True
    raw = json.dumps(altered, indent=2).encode('utf-8')
    with pytest.raises(ValueError):
        op.project(context, context_pin, 'a' * 64, raw, sha256(raw).hexdigest(), op.MAX_PACKAGE_BYTES)


def test_external_response_prepare_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-prepare', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
