"""Round ledger arithmetic, private queue concerns and bounded navigation."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds as rounds
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_validate as validator
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_query as query
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as views
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator as roundsop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_decision_operator as decisionop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import (
    two_rounds, build_round)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_decision as decision


@pytest.fixture
def material(two_rounds):
    args, index, _, _, value = two_rounds
    base = args[:3]
    initial_args, bindings = roundsop._index(index, args[4], base[2])
    _, initial, initial_pin = views._material(*base, initial_args, [])
    report = roundsop.preview(*args, confirmed=True)
    root = bindings[-1]['decision_package'][0]
    final_args = roundsop._from_descriptor((root / decisionop.SOURCE).read_bytes())
    _, final, final_pin = views._material(*base, final_args, [])
    params = (value, base[2], initial, initial_pin, report, report[rounds.PIN], final, final_pin)
    return args, params


def test_reconcile_exact_report_and_final_row_hashes(material):
    _, params = material
    value, expected, initial, initial_pin, report, report_pin, final, final_pin = params
    assert validator.validate(*params) == report
    # Pure arithmetic can be checked without a final report, but the
    # queue itself requires the exact final selected report.
    assert validator.validate(*params[:6]) == report
    with pytest.raises(ValueError):
        queue.project(*params[:6])
    with pytest.raises(ValueError):
        validator.validate(*params[:-1], initial_pin)
    assert final_pin == report['final_selected_review_sha256']


def test_resigned_tampering_in_transition_ledger_refused(material):
    _, params = material
    value, expected, initial, initial_pin, report, report_pin, final, final_pin = params
    def cases():
        yield lambda x: x.update(original_gate_resolved=True)
        yield lambda x: x.update(final_selected_review_sha256='0' * 64)
        yield lambda x: x.update(frozen_inventory_count=x['frozen_inventory_count'] + 1)
        yield lambda x: x['decision_action_counts'].update(candidate_selected=3)
        yield lambda x: x['checkpoints'][1].update(incoming_review_sha256='0' * 64)
        yield lambda x: x['checkpoints'][1].update(assignment_sha256=None)
        yield lambda x: x['checkpoints'][0].update(selected_review_sha256='0' * 64)
        yield lambda x: x['checkpoints'][0].update(declared_round_date_reversed=True)
        yield lambda x: x['checkpoints'][0].update(declared_decision_date='2026-01-01')
        yield lambda x: x['checkpoints'][0]['candidate_review_state_counts'].update(disputed=0)
        yield lambda x: x['checkpoints'][0]['intake_state_counts'].update(selected_missing_return=8)
        yield lambda x: x['checkpoints'][0]['changes'][0].update(prior_row_sha256='0' * 64)
        yield lambda x: x['checkpoints'][0]['changes'][0].update(candidate_note_bytes_sha256=None)
        yield lambda x: x['checkpoints'][0]['changes'][0].update(return_sha256=None)
        yield lambda x: x['checkpoints'][0]['changes'][0].update(selected_state='review_submitted')
        yield lambda x: x['checkpoints'][0]['changes'].append(deepcopy(x['checkpoints'][0]['changes'][0]))
        yield lambda x: x['checkpoints'][0]['acknowledged_concerns'].remove('candidate_dispute_present')
        yield lambda x: x['retained_submission_history'].clear()
        yield lambda x: x.update(historical_candidate_adverse_not_in_final_selection_count=0)
        yield lambda x: x.update(unselected_candidate_submission_item_count=0)
    for mutate in cases():
        bad = deepcopy(report)
        mutate(bad)
        reseal(bad, rounds.PIN)
        with pytest.raises(ValueError):
            validator.validate(value, expected, initial, initial_pin, bad, bad[rounds.PIN], final, final_pin)


def test_queue_retains_original_and_unselected_adverse_concerns(material):
    _, params = material
    value = params[0]
    result = queue.project(*params)
    assert queue.validate(result, result[queue.PIN]) == result
    assert result['item_count'] == value['item_count']
    assert result['item_count'] == sum(result['queue_priority_counts'].values())
    assert result['concern_counts_can_overlap']
    row = next(item for item in result['items'] if item['item_id'] == value['items'][0]['item_id'])
    assert row['final_review_state'] == 'review_submitted'
    assert row['candidate_submission_count'] == 2
    assert row['selected_submission_observation_count'] == 1
    assert row['latest_selected_exchange']['round_ordinal'] == 2
    assert 'historical_candidate_adverse_not_selected' in row['concerns']
    assert 'historical_unselected_submission' in row['concerns']
    assert row['original_item_retained']
    assert not row['action_authorized']
    assert not result['original_gate_resolved']
    assert all(not row['original_gate_resolved'] for row in result['items'])


def test_queue_resigned_arithmetic_and_authority_refused(material):
    _, params = material
    result = queue.project(*params)
    for mutate in (
        lambda x: x.update(item_count=x['item_count'] + 1),
        lambda x: x['items'].reverse(),
        lambda x: x['items'][0].update(action_authorized=True),
        lambda x: x['items'][0].update(original_item_retained=False),
        lambda x: x['items'][0].update(concerns=['invented_concern']),
        lambda x: x['items'][0].update(candidate_submission_count=9),
        lambda x: x['items'][0].update(historical_reused_note_sha256s=['not-a-pin']),
        lambda x: x['queue_priority_counts'].update(critical_safety_review=999),
        lambda x: x['concern_counts'].update(final_assigned=999),
        lambda x: x.update(original_sources_reproduced=True),
    ):
        bad = deepcopy(result)
        mutate(bad)
        reseal(bad, queue.PIN)
        with pytest.raises(ValueError):
            queue.validate(bad, bad[queue.PIN])


def test_queue_pagination_retains_denominator_and_canonical_order(material):
    _, params = material
    value = queue.project(*params)
    expected = value[queue.PIN]
    for limit in (1, 3, 100):
        spec = query.specification(value, expected, limit=limit)
        cursor = cursor_pin = None
        found = []
        while True:
            result = query.page(value, expected, spec, query.digest(spec), cursor, cursor_pin)
            assert result['frozen_inventory_count'] == value['item_count']
            assert result['matching_item_count'] == value['item_count']
            assert result['excluded_item_count'] == 0
            assert result['page_offset'] == len(found)
            assert all(row['subject'] is None for row in result['items'])
            assert all('historical_reused_note_sha256s' not in row for row in result['items'])
            found.extend(row['item_id'] for row in result['items'])
            cursor, cursor_pin = result['next_cursor'], result['next_cursor_sha256']
            if cursor is None:
                break
        assert found == [row['item_id'] for row in value['items']]


def test_filtered_queue_retains_original_counts_and_explicit_subject(material):
    _, params = material
    value = queue.project(*params)
    expected = value[queue.PIN]
    concerns = ['historical_candidate_adverse_not_selected', 'historical_unselected_submission']
    spec = query.specification(value, expected, concerns=concerns, concern_match='all',
                               latest_round=2, final_states=['review_submitted'], detail_mode='exact_subject')
    result = query.page(value, expected, spec, query.digest(spec))
    assert result['matching_item_count'] == 1
    assert result['excluded_item_count'] == value['item_count'] - 1
    assert result['items'][0]['subject'] is not None
    assert all(key in result['items'][0]['concerns'] for key in concerns)
    assert not result['original_gate_resolved']
    empty = query.specification(value, expected, concerns=['historical_note_reused_across_items'])
    result = query.page(value, expected, empty, query.digest(empty))
    assert result['matching_item_count'] == 0
    assert result['items'] == [] and result['next_cursor'] is None


def test_stale_query_cursor_or_filter_refused(material):
    _, params = material
    value = queue.project(*params)
    expected = value[queue.PIN]
    spec = query.specification(value, expected, limit=1)
    result = query.page(value, expected, spec, query.digest(spec))
    cursor = result['next_cursor']
    cursor_pin = result['next_cursor_sha256']
    for mutate in (
        lambda x: x.update(previous_item_id='0' * 64),
        lambda x: x.update(next_offset=value['item_count']),
        lambda x: x.update(queue_sha256='0' * 64),
        lambda x: x.update(query_sha256='0' * 64),
    ):
        bad = deepcopy(cursor)
        mutate(bad)
        with pytest.raises(ValueError):
            query.page(value, expected, spec, query.digest(spec), bad, query.digest(bad))
    changed = query.specification(value, expected, limit=2)
    with pytest.raises(ValueError):
        query.page(value, expected, changed, query.digest(changed), cursor, cursor_pin)
    with pytest.raises(ValueError):
        query.page(value, expected, spec, query.digest(spec), cursor)
    for kwargs in ({'limit': 0}, {'limit': 101}, {'latest_round': 3}, {'final_states': ['approved']},
                   {'concerns': ['final_assigned', 'final_assigned']}, {'criterion': 'unknown-criterion'}):
        with pytest.raises(ValueError):
            query.specification(value, expected, **kwargs)


def test_source_reproduced_queue_and_page_local_round_trip(material, tmp_path, capsys):
    args, params = material
    base = args[:3]
    kwargs = {'round_index': args[3], 'round_index_pin': args[4], 'rounds_pin': params[5], 'confirmed': True}
    value = op.preview(*base, **kwargs)
    expected = value[queue.PIN]
    target = tmp_path / 'queue.json'
    assert value == queue.project(*params)
    assert op.retain(*base, target=target, expected=expected, **kwargs) == value
    assert op.retain(*base, target=target, expected=expected, verify=True, **kwargs) == value
    filters = {'limit': 1}
    spec, receipt = op.query_spec_preview(*base, queue_pin=expected, filters=filters, **kwargs)
    spec_path = tmp_path / 'query.json'
    spec_pin = receipt['query_bytes_sha256']
    assert op.query_spec_retain(*base, queue_pin=expected, filters=filters, target=spec_path,
                                expected=spec_pin, **kwargs) == receipt
    page_args = {**kwargs, 'queue_pin': expected, 'filters': spec_path, 'filters_pin': spec_pin}
    first = op.page_preview(*base, **page_args)
    target = tmp_path / 'first-page.json'
    assert op.page_retain(*base, target=target, expected=first[query.PIN], **page_args) == first
    assert op.page_retain(*base, target=target, expected=first[query.PIN], verify=True, **page_args) == first
    cursor = save(tmp_path / 'cursor.json', first['next_cursor'])
    second = op.page_preview(*base, cursor=cursor[0], cursor_pin=cursor[1], **page_args)
    assert second['page_offset'] == 1
    assert second['items'][0]['item_id'] != first['items'][0]['item_id']
    assert str(tmp_path).encode() not in target.read_bytes()
    assert cli.main(['customer-pilot-followup-rounds-queue', 'preview', '--index', str(base[0]),
                     '--index-sha256', base[1], '--followup-sha256', base[2], '--round-index', str(args[3]),
                     '--round-index-sha256', args[4], '--rounds-sha256', params[5], '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == expected
    spec_path.write_bytes(spec_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.page_preview(*base, **page_args)


def test_deferred_selection_queue_retains_all_items(followup_input, tmp_path):
    args, value = followup_input
    base = (*args, value[followup.PIN])
    first, selected, _ = build_round(base, None, value, tmp_path / 'round-one', 1,
                                     decision.ACTIONS[2], 'disputed', amend=True)
    assert selected is None
    index = roundsop.specification(base[2], None, [first])
    index_path, pin = save(tmp_path / 'deferred-round-index.json', index)
    report = roundsop.preview(*base, index_path, pin, confirmed=True)
    result = op.preview(*base, round_index=index_path, round_index_pin=pin,
                        rounds_pin=report[rounds.PIN], confirmed=True)
    assert result['final_selected_review_sha256'] is None
    assert result['concern_counts']['final_review_not_selected'] == value['item_count']
    assert result['concern_counts']['historical_candidate_adverse_not_selected'] == 1
    assert all(row['final_review_state'] is None and row['final_due_state'] is None for row in result['items'])
