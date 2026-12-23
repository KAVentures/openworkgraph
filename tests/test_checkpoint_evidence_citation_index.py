"""Independent citation index paging and exact row identity checks."""
from hashlib import sha256
import random

import pytest

from evals import checkpoint_evidence_citation_index as index
from evals import checkpoint_evidence_context as codec
from evals import checkpoint_evidence_references as refs


def rows_for(count):
    return [{'target_scope_ordinal': i, 'status': 'supplied' if i % 3 else
             'query_not_supplied_for_population', 'measurement': {'matched': i-1} if i % 3 else None}
            for i in range(1, count+1) if i % 7]


def predicates_for():
    return [{'query_ordinal': 1, 'status': 'supplied', 'predicate': {'query_ordinal': 1}},
            {'query_ordinal': 3, 'status': 'unavailable', 'predicate': None}]


@pytest.mark.parametrize('kind', refs.KINDS)
@pytest.mark.parametrize('availability', index.FILTERS)
def test_index_pages_match_exact_reference_resolution(kind, availability):
    rows, predicates = rows_for(300), predicates_for()
    original = rows if kind == 'measurement' else predicates
    field = 'target_scope_ordinal' if kind == 'measurement' else 'query_ordinal'
    filtered = [row for row in original if availability == 'all' or
                (row['status'] == 'supplied') == (availability == 'supplied')]
    offset, entries = 0, []
    while True:
        page = index.project(rows, predicates, 300, [1, 3], kind, availability, offset, 13)
        assert page['columns'] == list(index.COLUMNS)
        assert page['filtered_reference_count'] == len(filtered)
        assert page['retained_reference_count'] == len(original)
        assert page['outside_context_reference_count'] == (300 if kind == 'measurement' else 2)-len(original)
        assert page['returned_reference_count'] == len(page['references'])
        entries.extend(page['references'])
        requests = [(row[0], row[1], row[3]) for row in page['references']]
        if requests:
            resolved = refs.resolve(rows, predicates, 300, [1, 3], requests)
            assert all(row['independent_row_digest_matched'] is True for row in resolved)
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert entries == [[kind, row[field], row['status'], sha256(codec.canonical(row)).hexdigest(),
                        len(codec.canonical(row))] for row in filtered]


def test_empty_catalog_disclosure_and_terminal_offsets():
    page = index.project([], None, 10, [1, 3], 'predicate', 'all', 0, 5)
    assert page['predicate_catalog_disclosed'] is False
    assert page['target_reference_count'] == page['outside_context_reference_count'] == 2
    assert page['retained_unavailable_reference_count'] == 0
    assert page['references'] == [] and page['next_offset'] is None
    page = index.project(rows_for(10), predicates_for(), 10, [1, 3], 'predicate', 'all', 2, 5)
    assert page['predicate_catalog_disclosed'] is True
    assert page['references'] == [] and page['next_offset'] is None


@pytest.mark.parametrize('args', [
    ('unknown', 'all', 0, 1, index.MAX_BYTES),
    ('measurement', 'unknown', 0, 1, index.MAX_BYTES),
    ('measurement', 'all', -1, 1, index.MAX_BYTES),
    ('measurement', 'all', True, 1, index.MAX_BYTES),
    ('measurement', 'all', 0, True, index.MAX_BYTES),
    ('measurement', 'all', 0, 101, index.MAX_BYTES),
    ('measurement', 'all', 0, 1, True),
    ('measurement', 'all', 0, 1, 1),
])
def test_bad_arguments(args):
    with pytest.raises(ValueError):
        index.project(rows_for(10), predicates_for(), 10, [1, 3], *args)


def test_invalid_target_catalog_and_unseen_status_rejected_even_off_page():
    for target in ([], None, [3, 1], [True], [1, 1]):
        with pytest.raises(ValueError):
            index.project([], None, 10, target, 'predicate', 'all', 0, 1)
    rows = rows_for(10)
    rows[-1]['status'] = 'unknown'
    with pytest.raises(ValueError):
        index.project(rows, None, 10, [1, 3], 'measurement', 'supplied', 0, 1)
    with pytest.raises(ValueError):
        index.project([], predicates_for()[:1], 10, [1, 3], 'predicate', 'all', 0, 1)


def test_exact_budget_and_random_sparse_order():
    rng = random.Random(1663)
    for count in range(1, 101):
        rows = rows_for(count)
        rng.shuffle(rows)
        page = index.project(rows, None, count, [1], 'measurement', 'all', 0, 100)
        size = len(codec.canonical(page))
        assert index.project(rows, None, count, [1], 'measurement', 'all', 0, 100, size) == page
        with pytest.raises(ValueError):
            index.project(rows, None, count, [1], 'measurement', 'all', 0, 100, size-1)
        assert [row[1] for row in page['references']] == sorted(row['target_scope_ordinal'] for row in rows)
