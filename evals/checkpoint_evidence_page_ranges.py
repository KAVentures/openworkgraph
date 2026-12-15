"""Exact bounded page range planning for checkpoint evidence exports.

This module deliberately has no OWG dependencies so its arithmetic can
be tested independently of the checkpoint fixtures and environment.
"""


def _integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('Invalid bounded page range integer')
    return value


def plan(total, offset, count, page_size, max_pages):
    """Return exact (offset, limit, returned count) tuples.

    A nonempty range is never truncated to fit. A zero-row range is
    allowed only at the terminal offset and returns one empty page
    with the requested positive page size. The caller must enforce
    any separate byte bounds for the actual serialized pages.
    """
    _integer(total, 0, 1000000)
    _integer(offset, 0, total)
    _integer(count, 0, total-offset)
    _integer(page_size, 1, 100)
    _integer(max_pages, 1, 64)
    if count == 0:
        if offset != total:
            raise ValueError('Empty range requires terminal filtered offset')
        return [(offset, page_size, 0)]
    needed = (count+page_size-1)//page_size
    if needed > max_pages:
        raise ValueError('Explicit evidence range exceeds page count budget')
    result = []
    remaining = count
    cursor = offset
    while remaining:
        size = min(page_size, remaining)
        result.append((cursor, size, size))
        cursor += size
        remaining -= size
    return result


def filtered_total(availability, supplied, unavailable):
    _integer(supplied, 0, 1000000)
    _integer(unavailable, 0, 1000000-supplied)
    if availability == 'all':
        return supplied+unavailable
    if availability == 'supplied':
        return supplied
    if availability == 'unavailable':
        return unavailable
    raise ValueError('Unknown availability filter')


def check_page(page, expected_range, total, availability, supplied, unavailable,
               previous_scope_ordinal=0):
    """Check page continuity and stable target-scope ordinals.

    This checks only exact shape, range arithmetic and status, not
    numeric source facts. The caller separately authenticates bytes,
    fixed fields, and source identities before trusting a page.
    """
    start, limit, count = expected_range
    if total != filtered_total(availability, supplied, unavailable):
        raise ValueError('Filtered target denominator differs')
    for key, expected in (
        ('offset', start), ('limit', limit), ('returned_row_count', count),
        ('remaining_filtered_row_count', total-start-count),
        ('filtered_row_count', total),
        ('target_measurement_scope_count', supplied+unavailable),
        ('target_supplied_measurement_scope_count', supplied),
        ('target_unavailable_measurement_scope_count', unavailable),
    ):
        _integer(page[key], expected, expected)
    next_offset = start+count if start+count < total else None
    if page['next_offset'] != next_offset or (
            next_offset is not None and type(page['next_offset']) is not int):
        raise ValueError('Page continuation offset differs')
    if page['availability_filter'] != availability:
        raise ValueError('Page availability filter differs')
    rows = page['rows']
    if type(rows) is not list or len(rows) != count:
        raise ValueError('Exact requested page row population required')
    last = _integer(previous_scope_ordinal, 0, supplied+unavailable)
    for position, row in enumerate(rows):
        ordinal = _integer(row['target_scope_ordinal'], last+1, supplied+unavailable)
        filtered_ordinal = start+position+1
        # Even without the omitted rows, a filtered ordinal must be
        # feasible given the declared complete target denominator and
        # the number of filtered rows before and after this one.
        if not filtered_ordinal <= ordinal <= supplied+unavailable-(total-filtered_ordinal):
            raise ValueError('Filtered target ordinal is impossible for declared denominators')
        if availability == 'all' and ordinal != filtered_ordinal:
            raise ValueError('Unfiltered page must retain exact target ordinal')
        status = row['status']
        if status not in ('supplied', 'population_not_supplied',
                          'query_not_supplied_for_population',
                          'queries_not_jointly_supplied_for_population'):
            raise ValueError('Unknown evidence availability status')
        if availability != 'all' and (status == 'supplied') != (availability == 'supplied'):
            raise ValueError('Row differs from requested availability filter')
        if (row['measurement'] is not None) != (status == 'supplied'):
            raise ValueError('Missing observation must be null, not zero')
        last = ordinal
    return last
