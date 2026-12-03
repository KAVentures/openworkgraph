"""Local exact pagination, minimized board and source reproduction tests."""
import json
from copy import deepcopy

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_query as query
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_board as board
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, review_args, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.mark.parametrize('limit', [1, 3, 100])
def test_query_pages_cover_complete_inventory(followup_input, limit):
    _, value = followup_input
    expected = value[followup.PIN]
    filters = query.specification(value, expected, limit=limit)
    pin = query.digest(filters)
    cursor = cursor_pin = None
    ids = []
    while True:
        result = query.page(value, expected, filters, pin, cursor=cursor, cursor_pin=cursor_pin)
        assert result['original_inventory_count'] == value['item_count']
        assert result['matching_item_count'] == value['item_count']
        assert result['excluded_item_count'] == 0
        assert result['page_offset'] == len(ids)
        assert len(result['rows']) <= limit
        assert not result['original_gate_resolved']
        ids.extend(row['item']['item_id'] for row in result['rows'])
        cursor, cursor_pin = result['next_cursor'], result['next_cursor_sha256']
        if cursor is None:
            break
    assert ids == [row['item_id'] for row in value['items']]


def test_filter_keeps_original_denominator_and_exact_subject(followup_input):
    _, value = followup_input
    expected = value[followup.PIN]
    original = next(row for row in value['items'] if row['subject'].get('criterion'))
    metric = original['subject']['criterion']
    arm = original['subject']['arm_id']
    filters = query.specification(value, expected, arm_id=arm, criterion=metric)
    result = query.page(value, expected, filters, query.digest(filters))
    assert result['matching_item_count'] == sum(row['subject'].get('criterion') == metric
        and row['subject'].get('arm_id') == arm for row in value['items'])
    assert result['matching_item_count'] + result['excluded_item_count'] == value['item_count']
    assert all(row['item']['subject']['criterion'] == metric for row in result['rows'])


@pytest.mark.parametrize('which', ['pin', 'filter', 'offset', 'previous', 'source', 'missing_cursor_pin'])
def test_stale_or_invalid_cursor_refused(followup_input, which):
    _, value = followup_input
    expected = value[followup.PIN]
    filters = query.specification(value, expected, limit=1)
    first = query.page(value, expected, filters, query.digest(filters))
    cursor = deepcopy(first['next_cursor'])
    cursor_pin = first['next_cursor_sha256']
    if which == 'pin':
        cursor_pin = '0' * 64
    elif which == 'filter':
        filters['limit'] = 2
    elif which == 'offset':
        cursor['next_offset'] = value['item_count']
    elif which == 'previous':
        cursor['previous_item_id'] = '0' * 64
    elif which == 'source':
        cursor['followup_sha256'] = '0' * 64
    else:
        cursor_pin = None
    if which in ('offset', 'previous', 'source'):
        cursor_pin = query.digest(cursor)
    with pytest.raises(ValueError):
        query.page(value, expected, filters, query.digest(filters), cursor=cursor, cursor_pin=cursor_pin)


def test_review_filters_without_identity_labels(followup_input, tmp_path):
    _, value = followup_input
    args, note = review_args(followup_input, tmp_path)
    reviewed = source.review_preview(*args, confirmed=True)
    filters = query.specification(value, value[followup.PIN], reviewed=reviewed, review_pin=reviewed[review.PIN],
                                  due_states=['past_declared_due'])
    result = query.page(value, value[followup.PIN], filters, query.digest(filters),
                        reviewed=reviewed, review_pin=reviewed[review.PIN])
    assert result['matching_item_count'] == 1
    assert result['rows'][0]['review_state'] == 'assigned'
    assert result['rows'][0]['due_state'] == 'past_declared_due'
    raw = query.canonical(result)
    assert b'reviewer_label' not in raw
    assert b'owner_label' not in raw
    assert b'note_bytes_sha256' not in raw
    assert note.read_bytes() not in raw


@pytest.mark.parametrize('mode,minimum,numeric', [('decisions_only', 1, False),
                                                   ('bounded_counts', 5, False),
                                                   ('bounded_counts', 4, True)])
def test_minimized_board_policy(followup_input, mode, minimum, numeric):
    _, value = followup_input
    expected = value[followup.PIN]
    policy = board.policy(value, expected, mode, minimum)
    report = board.project(value, expected, policy, board.digest(policy))
    raw = board.render(report, report[board.PIN])
    assert report['numeric_detail_shown'] is numeric
    assert (report['total_item_count'] is not None) is numeric
    assert all((row['item_count'] is not None) is numeric for row in report['sections'])
    assert b'Content-Security-Policy' in raw
    assert b'<script' not in raw and b'<form' not in raw and b'<a ' not in raw
    assert b'Numeric detail suppressed' in raw if not numeric else b'Aggregate item counts' in raw
    assert all(row['item_id'].encode() not in raw for row in value['items'])
    assert not report['anonymity_guaranteed']
    assert not report['external_distribution_authorized']


def test_resigned_suppressed_board_with_counts_refused(followup_input):
    _, value = followup_input
    expected = value[followup.PIN]
    policy = board.policy(value, expected, 'decisions_only', 1)
    report = board.project(value, expected, policy, board.digest(policy))
    report['sections'][0]['item_count'] = 1
    reseal(report, board.PIN)
    with pytest.raises(ValueError):
        board.render(report, report[board.PIN])


def test_query_and_board_local_round_trip(followup_input, tmp_path, capsys):
    args, value = followup_input
    base = (*args, value[followup.PIN])
    filters = save(tmp_path / 'filters.json', query.specification(value, value[followup.PIN], limit=2))
    first = op.query_preview(*base, *filters, confirmed=True)
    cursor = save(tmp_path / 'cursor.json', first['next_cursor'])
    second = op.query_preview(*base, *filters, cursor_path=cursor[0], cursor_pin=cursor[1], confirmed=True)
    assert second['page_offset'] == 2
    target = tmp_path / 'page.json'
    assert op.query_retain(*base, *filters, target=target, page_pin=first[query.PIN], confirmed=True) == first
    assert op.query_retain(*base, *filters, target=target, page_pin=first[query.PIN],
                           verify=True, confirmed=True) == first
    policy = save(tmp_path / 'policy.json', board.policy(value, value[followup.PIN], 'decisions_only', 1))
    result = op.board_preview(*base, *policy, confirmed=True)
    root = tmp_path / 'board'
    assert op.board_retain(*base, *policy, target=root, board_pin=result[op.PIN], confirmed=True) == result
    assert op.board_retain(*base, *policy, target=root, board_pin=result[op.PIN],
                           verify=True, confirmed=True) == result
    assert set(p.name for p in root.iterdir()) == set(op.LIMITS)
    assert str(tmp_path).encode() not in (root / op.REPORT).read_bytes()
    assert cli.main(['customer-pilot-followup-view', 'board-preview', '--index', str(args[0]),
                     '--index-sha256', args[1], '--followup-sha256', value[followup.PIN],
                     '--policy', str(policy[0]), '--policy-sha256', policy[1], '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == result[op.PIN]
    (root / op.HTML).write_bytes(b'tampered')
    with pytest.raises(ValueError):
        op.board_retain(*base, *policy, target=root, board_pin=result[op.PIN], verify=True, confirmed=True)


def test_review_bound_query_reproduces_notes(followup_input, tmp_path):
    args, value = followup_input
    original, note = review_args(followup_input, tmp_path)
    reviewed = source.review_preview(*original, confirmed=True)
    review_args_local = (*original[3:], reviewed[review.PIN])
    filters = save(tmp_path / 'filters.json', query.specification(
        value, value[followup.PIN], reviewed=reviewed, review_pin=reviewed[review.PIN],
        review_states=['review_submitted']))
    result = op.query_preview(*args, value[followup.PIN], *filters,
                              review_args=review_args_local, confirmed=True)
    assert result['matching_item_count'] == 1
    note.write_bytes(note.read_bytes() + b'!')
    with pytest.raises(ValueError):
        op.query_preview(*args, value[followup.PIN], *filters,
                         review_args=review_args_local, confirmed=True)


@pytest.mark.parametrize('which', ['due_state', 'state_count', 'note_count', 'note_total',
                                   'note_size', 'future_date', 'gate_count', 'identity', 'authority'])
def test_query_and_board_refuse_resigned_review_arithmetic(followup_input, tmp_path, which):
    _, value = followup_input
    args, _ = review_args(followup_input, tmp_path)
    reviewed = source.review_preview(*args, confirmed=True)
    expected = value[followup.PIN]
    if which == 'due_state':
        reviewed['items'][0]['due_state'] = 'not_assigned'
    elif which == 'state_count':
        reviewed['state_counts']['assigned'] += 1
    elif which == 'note_count':
        reviewed['note_count'] += 1
    elif which == 'note_total':
        reviewed['note_bytes_total'] += 1
    elif which == 'note_size':
        reviewed['items'][0]['retained_note_byte_count'] = 0
    elif which == 'future_date':
        reviewed['declared_inspection_date'] = '2026-01-01'
    elif which == 'gate_count':
        reviewed['original_gate_state_counts']['unresolved'] += 1
    elif which == 'identity':
        reviewed['items'][0]['declaration']['item_id'] = '0' * 64
    else:
        reviewed['original_gate_resolved'] = True
    reseal(reviewed, review.PIN)
    pin = reviewed[review.PIN]
    with pytest.raises(ValueError):
        query.specification(value, expected, reviewed=reviewed, review_pin=pin)
    policy = board.policy(value, expected, 'decisions_only', 1)
    with pytest.raises(ValueError):
        board.project(value, expected, policy, board.digest(policy), reviewed=reviewed, review_pin=pin)


def test_pure_retained_review_validation_reproduces_without_note_read_claim(followup_input, tmp_path):
    _, value = followup_input
    args, note = review_args(followup_input, tmp_path)
    reviewed = source.review_preview(*args, confirmed=True)
    note.unlink()
    assert review.validate_report(value, value[followup.PIN], reviewed, reviewed[review.PIN]) == reviewed
    assert not reviewed['note_truth_verified']
    with pytest.raises((ValueError, OSError)):
        source.review_preview(*args, confirmed=True)


@pytest.mark.parametrize('mode', ['decisions_only', 'bounded_counts'])
def test_valid_review_board_retains_disputed_and_overdue_categories(followup_input, tmp_path, mode):
    _, value = followup_input
    args, _ = review_args(followup_input, tmp_path)
    reviewed = source.review_preview(*args, confirmed=True)
    expected = value[followup.PIN]
    policy = board.policy(value, expected, mode, 1)
    report = board.project(value, expected, policy, board.digest(policy),
                           reviewed=reviewed, review_pin=reviewed[review.PIN])
    assert any(row['declared_overdue_review_present'] for row in report['sections'])
    assert not report['original_gate_resolved']
    raw = board.render(report, report[board.PIN])
    assert b'reviewer_label' not in raw and b'owner_label' not in raw
