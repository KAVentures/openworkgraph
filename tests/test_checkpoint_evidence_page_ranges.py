"""Dependency-free exhaustive and adversarial evidence page range checks."""
from copy import deepcopy
import random

import pytest

from evals import checkpoint_evidence_page_ranges as ranges


def _page(statuses, availability, interval):
    supplied = sum(statuses)
    unavailable = len(statuses)-supplied
    selected = [(i, status) for i, status in enumerate(statuses, 1)
                if availability == 'all' or status == (availability == 'supplied')]
    total = len(selected)
    start, limit, count = interval
    return {
        'offset': start, 'limit': limit, 'returned_row_count': count,
        'remaining_filtered_row_count': total-start-count,
        'filtered_row_count': total, 'target_measurement_scope_count': len(statuses),
        'target_supplied_measurement_scope_count': supplied,
        'target_unavailable_measurement_scope_count': unavailable,
        'next_offset': start+count if start+count < total else None,
        'availability_filter': availability,
        'rows': [{'target_scope_ordinal': i,
                  'status': 'supplied' if status else 'population_not_supplied',
                  'measurement': {'count': 0} if status else None}
                 for i, status in selected[start:start+count]],
    }


def test_exhaustive_small_ranges_preserve_exact_offsets_and_counts():
    cases = 0
    for total in range(41):
        for offset in range(total+1):
            for count in range(total-offset+1):
                for size in (1, 2, 3, 7, 16, 100):
                    allowed = (count == 0 and offset == total) or (
                        count > 0 and (count+size-1)//size <= 8)
                    if allowed:
                        result = ranges.plan(total, offset, count, size, 8)
                        assert len(result) <= 8
                        assert [i for start, _, n in result for i in range(start, start+n)] == (
                            list(range(offset, offset+count)))
                        assert all(1 <= limit <= size for _, limit, _ in result)
                        assert sum(n for _, _, n in result) == count
                    else:
                        with pytest.raises(ValueError):
                            ranges.plan(total, offset, count, size, 8)
                    cases += 1
    assert cases == 74046


def test_seeded_filtered_pages_and_malformed_counters():
    rng = random.Random(1663)
    for _ in range(500):
        statuses = [rng.choice([True, False]) for _ in range(rng.randrange(200))]
        supplied = sum(statuses)
        unavailable = len(statuses)-supplied
        for availability in ('all', 'supplied', 'unavailable'):
            total = ranges.filtered_total(availability, supplied, unavailable)
            offset = rng.randrange(total+1)
            previous = 0
            for interval in ranges.plan(total, offset, total-offset, 100, 32):
                page = _page(statuses, availability, interval)
                previous = ranges.check_page(page, interval, total, availability,
                                             supplied, unavailable, previous)
                for key in ('offset', 'limit', 'returned_row_count', 'filtered_row_count',
                            'target_measurement_scope_count'):
                    changed = deepcopy(page)
                    changed[key] = True
                    with pytest.raises(ValueError):
                        ranges.check_page(changed, interval, total, availability, supplied, unavailable)


@pytest.mark.parametrize('args', [
    (True, 0, 0, 1, 1), (10, True, 1, 1, 1), (10, 0, True, 1, 1),
    (10, 0, 1, True, 1), (10, 0, 1, 1, True), (10, 0, 11, 1, 64),
    (10, 11, 0, 1, 1), (10, 1, 0, 1, 1), (10, 0, 1, 101, 1),
    (10, 0, 1, 1, 65), (10, 0, 2, 1, 1), (-1, 0, 0, 1, 1),
])
def test_range_rejects_invalid_bounds_and_types(args):
    with pytest.raises(ValueError):
        ranges.plan(*args)


def test_filtered_ordinal_feasibility_accounts_for_omitted_rows():
    statuses = [False]*5+[True]*5
    interval = (0, 1, 1)
    page = _page(statuses, 'supplied', interval)
    assert ranges.check_page(page, interval, 5, 'supplied', 5, 5) == 6
    page['rows'][0]['target_scope_ordinal'] = 7
    with pytest.raises(ValueError, match='impossible'):
        ranges.check_page(page, interval, 5, 'supplied', 5, 5)
    interval = (4, 1, 1)
    page = _page(statuses, 'supplied', interval)
    page['rows'][0]['target_scope_ordinal'] = 4
    with pytest.raises(ValueError, match='impossible'):
        ranges.check_page(page, interval, 5, 'supplied', 5, 5)


def test_page_rejects_duplicate_wrong_status_null_and_continuation():
    statuses = [True, False, True, False]
    interval = (0, 2, 2)
    original = _page(statuses, 'all', interval)
    for mutate in (
        lambda p: p.update(next_offset=3),
        lambda p: p['rows'][1].update(target_scope_ordinal=1),
        lambda p: p['rows'][0].update(measurement=None),
        lambda p: p['rows'][1].update(measurement=0),
        lambda p: p['rows'][1].update(status='unknown'),
    ):
        changed = deepcopy(original)
        mutate(changed)
        with pytest.raises(ValueError):
            ranges.check_page(changed, interval, 4, 'all', 2, 2)
    assert ranges.check_page(original, interval, 4, 'all', 2, 2) == 2
    with pytest.raises(ValueError):
        ranges.check_page(original, interval, 4, 'all', 2, 2, previous_scope_ordinal=1)


def test_terminal_empty_pages_and_unknown_filter():
    for availability in ('all', 'supplied', 'unavailable'):
        interval = ranges.plan(0, 0, 0, 12, 1)[0]
        page = _page([], availability, interval)
        assert interval == (0, 12, 0)
        assert ranges.check_page(page, interval, 0, availability, 0, 0) == 0
    with pytest.raises(ValueError):
        ranges.filtered_total('unknown', 0, 0)
