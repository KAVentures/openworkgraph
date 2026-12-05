from shared.goal_page_boundaries import page_boundary_review


def test_boundary_windows_are_query_free_and_clipped_to_effective_bounds():
    rows = [{'event_id': 'a', 'observed_at': '2026-10-08T08:05:00Z'},
            {'event_id': 'b', 'observed_at': '2026-10-08T08:06:00+00:00'}]
    result = page_boundary_review(rows, has_previous=True, has_next=True,
        since='2026-10-08T08:04:00Z', until='2026-10-08T08:07:00Z', scope='all')
    assert result['same_work_or_handoff_inferred'] is False
    previous, following = result['previous'], result['next']
    assert previous['tool'] == following['tool'] == 'get_workflow_trace'
    assert previous['omit_query'] and following['omit_query']
    assert previous['trace_window'] == {'since': '2026-10-08T08:04:00+00:00',
        'until': '2026-10-08T08:05:00+00:00', 'scope': 'all'}
    assert following['trace_window'] == {'since': '2026-10-08T08:06:00+00:00',
        'until': '2026-10-08T08:07:00+00:00', 'scope': 'all'}


def test_boundary_refuses_ambiguous_time_and_zero_width_windows():
    row = {'event_id': 'a', 'observed_at': '2026-10-08T08:05:00Z'}
    invalid = page_boundary_review([row], has_previous=True, has_next=True,
                                   since='invalid', until=None)
    assert invalid['unavailable_reason'] == 'effective_time_bound_unparseable'
    assert invalid['previous'] is invalid['next'] is None
    zero = page_boundary_review([row], has_previous=True, has_next=True,
                                since=row['observed_at'], until=row['observed_at'])
    assert not zero['previous']['available'] and not zero['next']['available']
    assert zero['next']['continue_pages_instead'] is True
    undated = page_boundary_review([{'event_id': 'a', 'observed_at': '2026-10-08T08:05:00'}],
                                   has_previous=True, has_next=True, since=None, until=None)
    assert undated['unavailable_reason'] == 'page_has_no_dated_evidence'
