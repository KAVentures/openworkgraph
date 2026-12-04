"""Exact private quote provenance regressions with synthetic local inputs."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_material_operator as material
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator as excerpt
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_operator as masking
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from test_advisory_manual_evidence_profile_branch import population, retained, pin, save
from test_advisory_manual_evidence_profile_branch_review import (
    roster_value, followup_queue, material_summary, material_descriptor, scope_entry,
    mask_entry, mask_choices, declare, response_value, retained_review, retained_followup,
    retained_material, retained_excerpt, retained_mask, retained_analysis_handoff,
    retained_human_analysis_review,
)


def snapshot(files, receipt, key):
    return files, receipt, receipt[key]


def make_journey(summary, *, selected=('C001', 'C002'), claims=None, outcome='claims_returned'):
    # All inputs are synthetic. The original source includes both a literal
    # marker and a selected sensitive span replaced by an inserted marker.
    omitted = b'Entirely omitted private artifact'
    visible = b'prefix outside excerpt|literal [MASKED]; before SECRET after; aaaa; ' + 'Résumé 🧪'.encode() + b'|private suffix'
    second = b'Second retained candidate'
    rows = [material_descriptor(summary['rows'][0], ordinal, raw)
            for ordinal, raw in enumerate((omitted, visible, second), 1)]
    mf, mr = material.project(summary, summary['branch_followup_return_summary_sha256'],
                              pin('synthetic material index'), rows, [omitted, visible, second],
                              material.MAX_PACKAGE_BYTES)
    start = visible.index(b'literal')
    end = visible.index(b'|private suffix')
    scope = excerpt.scope_value(mr, mr[material.PIN], [
        scope_entry(mr, mf, 1, 0, len(omitted)),
        scope_entry(mr, mf, 2, start, end),
        scope_entry(mr, mf, 3, 0, len(second))])
    ef, er = excerpt.project(mr, mr[material.PIN], mf, scope, excerpt.digest(scope),
                            excerpt.MAX_PACKAGE_BYTES)
    a = visible.index(b'SECRET') - start
    b = a + len(b'SECRET')
    choices = mask_choices(er, [
        mask_entry(er, 1, 'omit_entirely'),
        mask_entry(er, 2, 'mask_ranges', [(a, b)]),
        mask_entry(er, 3, 'retain_exact')])
    cp = masking.digest(choices)
    cf, cr = masking.project(er, er[excerpt.PIN], ef, choices, cp, masking.MAX_PACKAGE_BYTES)
    declaration = declare(cr, cf, list(selected), 'What can be investigated from the supplied data?')
    dp = handoff.digest(declaration)
    hf, hr = handoff.project(cr, cr[masking.PIN], cf, declaration, dp, handoff.MAX_PACKAGE_BYTES)
    if claims is None and outcome == 'claims_returned':
        claims = [{
            'kind': 'observation',
            'statement': 'An unverified statement; no semantic conclusion.',
            'citations': [
                {'reference': 'A001', 'quote': '[MASKED]'},
                {'reference': 'A001', 'quote': 'before [MASKED] after'},
                {'reference': 'A001', 'quote': 'aa'},
                {'reference': 'A001', 'quote': 'Résumé 🧪'},
            ],
            'limitations': ['Synthetic text only.'],
        }, {
            'kind': 'hypothesis', 'statement': 'An uncited hypothesis.',
            'citations': [], 'limitations': ['No quote.'],
        }]
    value = response_value(hr, outcome=outcome, claims=claims)
    raw = returned.canonical(value)
    rf, rr = returned.project(hr, hr[handoff.PIN], hf, raw, sha256(raw).hexdigest(),
                              returned.MAX_PACKAGE_BYTES)
    args = (snapshot(ef, er, excerpt.PIN), snapshot(cf, cr, masking.PIN),
            snapshot(hf, hr, handoff.PIN), snapshot(rf, rr, returned.PIN),
            choices, cp, declaration, dp)
    return args, visible, start


@pytest.fixture
def journey(material_summary):
    return make_journey(material_summary)


def trace(journey, limit=16):
    args, _, _ = journey
    return provenance.project(*args, limit)


def test_literal_marker_and_generated_marker_are_distinct_provenance_occurrences(journey):
    result = trace(journey)
    _, original, start = journey
    row = result['citations'][0]
    assert row['portable_reference'] == 'A001'
    assert row['candidate_reference'] == 'C001'
    assert row['original_excerpt_reference'] == 'E002'
    assert row['original_artifact_ordinal'] == 2
    assert row['original_excerpt_start_byte'] == start
    assert row['literal_occurrence_count'] == 2
    assert not row['unique_literal_occurrence']
    copied, inserted = row['occurrences']
    assert copied['kind'] == 'copied_source_only'
    assert copied['copied_source_byte_count'] == len(b'[MASKED]')
    assert copied['inserted_marker_byte_count'] == 0
    segment = copied['segments'][0]
    assert original[segment['source_start_byte']:segment['source_end_byte_exclusive']] == b'[MASKED]'
    assert inserted['kind'] == 'inserted_marker_only'
    assert inserted['copied_source_byte_count'] == 0
    assert inserted['inserted_marker_byte_count'] == len(b'[MASKED]')
    segment = inserted['segments'][0]
    assert segment['source_start_byte'] is None
    assert segment['source_end_byte_exclusive'] is None
    assert segment['original_excerpt_start_byte'] is None
    assert segment['original_excerpt_end_byte_exclusive'] is None
    assert row['model_intended_occurrence_inferred'] is False
    assert row['citation_semantic_support_verified'] is False


def test_mixed_quote_has_exact_disjoint_copy_and_marker_intervals(journey):
    result = trace(journey)
    _, original, _ = journey
    row = result['citations'][1]
    assert row['literal_occurrence_count'] == 1
    assert row['unique_literal_occurrence']
    occurrence = row['occurrences'][0]
    assert occurrence['kind'] == 'mixed_copy_and_marker'
    assert occurrence['copied_source_byte_count'] == len(b'before  after')
    assert occurrence['inserted_marker_byte_count'] == len(b'[MASKED]')
    segments = occurrence['segments']
    assert [s['kind'] for s in segments] == [
        'copied_source_bytes', 'inserted_mask_marker', 'copied_source_bytes']
    reconstructed = b''.join(
        original[s['source_start_byte']:s['source_end_byte_exclusive']]
        if s['kind'] == 'copied_source_bytes' else b'[MASKED]'[
            s['candidate_start_byte'] - segments[1]['candidate_start_byte']:
            s['candidate_end_byte_exclusive'] - segments[1]['candidate_start_byte']]
        for s in segments)
    assert reconstructed == b'before [MASKED] after'
    assert segments[0]['quote_start_byte'] == 0
    assert segments[-1]['quote_end_byte_exclusive'] == len(reconstructed)
    assert all(a['quote_end_byte_exclusive'] == b['quote_start_byte']
               for a, b in zip(segments, segments[1:]))
    assert segments[1]['source_start_byte'] is None
    assert segments[0]['source_end_byte_exclusive'] < segments[2]['source_start_byte']


def test_overlapping_literal_matches_counted_without_guessing_intended_occurrence(journey):
    complete = trace(journey, 16)
    bounded = trace(journey, 1)
    row = complete['citations'][2]
    assert row['literal_occurrence_count'] == 3
    assert row['retained_occurrence_count'] == 3
    starts = [item['candidate_start_byte'] for item in row['occurrences']]
    assert starts == list(range(starts[0], starts[0] + 3))
    assert bounded['citations'][2]['literal_occurrence_count'] == 3
    assert bounded['citations'][2]['retained_occurrence_count'] == 1
    assert bounded['citations'][2]['omitted_occurrence_count'] == 2
    assert bounded['citations'][2]['omitted_occurrence_kinds_not_computed']
    assert bounded['citations'][2]['occurrences'][0] == row['occurrences'][0]
    assert complete['literal_occurrence_count'] == bounded['literal_occurrence_count']
    assert complete['literal_occurrence_count'] == 7
    assert bounded['retained_occurrence_count'] == 4
    assert bounded['omitted_occurrence_count'] == 3


def test_multibyte_quote_offsets_are_exact_original_bytes(journey):
    result = trace(journey)
    _, original, _ = journey
    row = result['citations'][3]
    occurrence = row['occurrences'][0]
    segment = occurrence['segments'][0]
    raw = 'Résumé 🧪'.encode()
    assert occurrence['kind'] == 'copied_source_only'
    assert row['quote_byte_count'] == len(raw)
    assert original[segment['source_start_byte']:segment['source_end_byte_exclusive']] == raw
    assert segment['source_start_byte'] == original.index(raw)
    assert segment['source_end_byte_exclusive'] == original.index(raw) + len(raw)


def test_metadata_preserves_all_claims_uncited_candidates_and_does_not_disclose_text(journey):
    result = trace(journey)
    args, _, _ = journey
    assert result['claim_count'] == 2
    assert result['citation_count'] == 4
    assert result['claims'][1]['kind'] == 'hypothesis'
    assert result['claims'][1]['citation_count'] == 0
    assert result['claims'][1]['citation_references'] == []
    assert result['cited_evidence_count'] == 1
    assert result['uncited_evidence_count'] == 1
    assert result['evidence'][1] == {
        'portable_reference': 'A002', 'citation_count': 0,
        'cited_at_least_once': False, 'semantic_relevance_verified': False}
    assert result['original_artifact_count'] == 3
    assert result['original_excerpt_count'] == 3
    assert result['original_candidate_count'] == 2
    assert result['selected_candidate_count'] == 2
    assert result['retained_occurrence_kind_counts'] == {
        'copied_source_only': 5, 'inserted_marker_only': 1, 'mixed_copy_and_marker': 1}
    raw = provenance.canonical(result)
    for prohibited in (b'SECRET', b'Entirely omitted private artifact', b'Second retained candidate',
                       b'An unverified statement', b'before [MASKED] after', b'private suffix'):
        assert prohibited not in raw
    assert all(result[field] is False for field in provenance.FALSE_FIELDS)
    assert result == provenance.project(*args, 16)


def test_selected_portable_alias_does_not_assume_candidate_or_excerpt_ordinal(material_summary):
    claims = [{
        'kind': 'observation', 'statement': 'Unverified statement.',
        'citations': [{'reference': 'A001', 'quote': 'Second retained'}],
        'limitations': ['Literal supplied excerpt only.'],
    }]
    args, _, _ = make_journey(material_summary, selected=('C002',), claims=claims)
    result = provenance.project(*args, 1)
    row = result['citations'][0]
    assert row['portable_reference'] == 'A001'
    assert row['candidate_reference'] == 'C002'
    assert row['original_excerpt_reference'] == 'E003'
    assert row['original_artifact_ordinal'] == 3
    assert row['occurrences'][0]['segments'][0]['source_start_byte'] == 0
    assert result['omitted_candidate_count'] == 1


@pytest.mark.parametrize('outcome', ['insufficient_evidence', 'declined'])
def test_nonclaim_return_is_valid_with_zero_occurrences_not_semantic_coverage(material_summary, outcome):
    args, _, _ = make_journey(material_summary, outcome=outcome)
    result = provenance.project(*args, 1)
    assert result['response_outcome'] == outcome
    assert result['claims'] == []
    assert result['citations'] == []
    assert result['literal_occurrence_count'] == 0
    assert result['retained_occurrence_count'] == 0
    assert result['uncited_evidence_count'] == 2
    assert result['cited_evidence_count'] == 0
    assert not result['citation_semantic_support_verified']


@pytest.mark.parametrize('limit', [0, -1, 17, True, None, '2'])
def test_occurrence_budget_is_explicit_and_bounded(journey, limit):
    args, _, _ = journey
    with pytest.raises(ValueError):
        provenance.project(*args, limit)


@pytest.mark.parametrize('index', [0, 1, 2, 3])
def test_each_independent_original_report_pin_is_required(journey, index):
    args, _, _ = journey
    changed = list(args)
    files, receipt, _ = changed[index]
    changed[index] = (files, receipt, '0' * 64)
    with pytest.raises(ValueError):
        provenance.project(*changed, 1)


@pytest.mark.parametrize('index,filename', [
    (0, excerpt.PACKET_FILE),
    (1, masking.PACKET_FILE),
    (2, handoff.REQUEST_FILE),
    (3, returned.RESPONSE_FILE),
])
def test_any_intermediate_retained_packet_mutation_fails(journey, index, filename):
    args, _, _ = journey
    changed = list(args)
    files, receipt, expected = changed[index]
    changed[index] = ({**files, filename: files[filename] + b' '}, receipt, expected)
    with pytest.raises(ValueError):
        provenance.project(*changed, 1)


def test_original_mask_choices_and_declaration_require_exact_independent_pins(journey):
    args, _, _ = journey
    changed = list(args)
    choices = deepcopy(changed[4])
    choices['choices'][1]['ranges'][0]['start_byte'] += 1
    changed[4] = choices
    with pytest.raises(ValueError):
        provenance.project(*changed, 1)
    changed[5] = masking.digest(choices)
    with pytest.raises(ValueError):
        provenance.project(*changed, 1)
    changed = list(args)
    declaration = deepcopy(changed[6])
    declaration['selected_candidate_references'] = ['C002']
    changed[6] = declaration
    changed[7] = handoff.digest(declaration)
    with pytest.raises(ValueError):
        provenance.project(*changed, 1)


def test_exact_report_computation_and_segment_budgets_fail_closed(journey, monkeypatch):
    args, _, _ = journey
    monkeypatch.setattr(provenance, 'MAX_TOTAL_MATCHES', 1)
    with pytest.raises(ValueError):
        provenance.project(*args, 1)
    monkeypatch.setattr(provenance, 'MAX_TOTAL_MATCHES', 1000000)
    monkeypatch.setattr(provenance, 'MAX_RETAINED_SEGMENTS', 1)
    with pytest.raises(ValueError):
        provenance.project(*args, 1)


@pytest.mark.parametrize('family', ['claims', 'citations', 'evidence'])
def test_private_provenance_pages_preserve_exact_global_denominators(journey, family):
    result = trace(journey, 1)
    offset = 0
    rows = []
    while True:
        page = provenance.page(result, result[provenance.PIN], family, offset, 1)
        assert page['claim_count'] == result['claim_count']
        assert page['citation_count'] == result['citation_count']
        assert page['literal_occurrence_count'] == 7
        assert page['retained_occurrence_count'] == 4
        assert page['omitted_occurrence_count'] == 3
        assert all(page[key] is False for key in provenance.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == result[family]
    with pytest.raises(ValueError):
        provenance.page(result, '0' * 64, family, 0, 1)
    with pytest.raises(ValueError):
        provenance.page(result, result[provenance.PIN], family, len(rows) + 1, 1)


def test_resealed_report_cannot_add_authority(journey):
    result = trace(journey)
    for field in provenance.FALSE_FIELDS:
        altered = deepcopy(result)
        altered[field] = True
        altered.pop(provenance.PIN)
        altered[provenance.PIN] = provenance.digest(altered)
        with pytest.raises(ValueError):
            provenance.page(altered, altered[provenance.PIN], 'claims', 0, 1)


def test_real_local_quote_provenance_round_trip_and_tamper_refusal(retained_human_analysis_review, tmp_path):
    common, roster = retained_human_analysis_review
    args = (*common, 2)
    with pytest.raises(ValueError):
        provenance.preview(*args)
    result = provenance.preview(*args, confirmed=True)
    assert result['claim_count'] == 1
    assert result['citation_count'] == 1
    assert result['citations'][0]['occurrences'][0]['kind'] == 'mixed_copy_and_marker'
    target = tmp_path / 'exact-private-quote-provenance.json'
    with pytest.raises(ValueError):
        provenance.retain(*args, target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert provenance.retain(*args, target=target, expected=result[provenance.PIN], confirmed=True) == result
    assert provenance.retain(*args, target=target, expected=result[provenance.PIN],
                             confirmed=True, verify=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        provenance.retain(*args, target=target, expected=result[provenance.PIN],
                          confirmed=True, verify=True)


@pytest.mark.parametrize('intervals,expected', [
    ([], []),
    ([(0, 3)], [[0, 3]]),
    ([(2, 5), (0, 3), (2, 5), (5, 6), (9, 10)], [[0, 6], [9, 10]]),
    ([(7, 8), (2, 9), (3, 5)], [[2, 9]]),
    ([(0, 1), (2, 3), (4, 5)], [[0, 1], [2, 3], [4, 5]]),
])
def test_exact_half_open_interval_union_is_canonical(intervals, expected):
    assert provenance.interval_union(intervals) == expected
    assert provenance.interval_union(expected) == expected
    assert provenance.interval_bytes(expected) == sum(b - a for a, b in expected)


@pytest.mark.parametrize('intervals', [
    [(0, 0)], [(-1, 2)], [(4, 3)], [(False, 1)], [(1, True)],
    [(0, 4 * 1024 * 1024 + 1)], [(1, 2, 3)], ['bad'], None,
])
def test_interval_union_rejects_malformed_or_unbounded_offsets(intervals):
    with pytest.raises(ValueError):
        provenance.interval_union(intervals)


def test_exact_union_counts_each_distinct_copied_byte_once(journey):
    result = trace(journey)
    _, original, _ = journey
    copied = result['source_coverage'][1]
    assert copied['artifact_ordinal'] == 2
    assert copied['original_artifact_byte_count'] == len(original)
    expected_ranges = provenance.interval_union([
        (segment['source_start_byte'], segment['source_end_byte_exclusive'])
        for citation in result['citations'] for occurrence in citation['occurrences']
        for segment in occurrence['segments'] if segment['kind'] == 'copied_source_bytes'])
    assert copied['retained_quote_copied_source_intervals'] == [
        {'start_byte': start, 'end_byte_exclusive': end} for start, end in expected_ranges]
    assert copied['retained_quote_distinct_copied_source_byte_count'] == provenance.interval_bytes(expected_ranges)
    assert copied['source_bytes_outside_retained_quote_union'] == len(original) - provenance.interval_bytes(expected_ranges)
    assert copied['portable_copied_source_byte_count'] == copied['selected_excerpt_source_byte_count'] - len(b'SECRET')
    assert result['source_coverage'][0]['portable_copied_source_byte_count'] == 0
    assert result['source_coverage'][0]['retained_quote_distinct_copied_source_byte_count'] == 0
    assert result['source_coverage'][2]['retained_quote_distinct_copied_source_byte_count'] == 0
    assert result['source_coverage'][2]['portable_copied_source_byte_count'] == len(b'Second retained candidate')
    candidate = result['candidate_coverage'][0]
    assert candidate['retained_quote_distinct_copied_byte_count'] == copied['retained_quote_distinct_copied_source_byte_count']
    assert candidate['retained_quote_distinct_marker_byte_count'] == len(b'[MASKED]')
    assert candidate['retained_quote_distinct_candidate_byte_count'] == (
        candidate['retained_quote_distinct_copied_byte_count'] + candidate['retained_quote_distinct_marker_byte_count'])
    repeated_copy = sum(
        item['copied_source_byte_count']
        for citation in result['citations'] for item in citation['occurrences'])
    assert repeated_copy > result['retained_quote_distinct_copied_source_byte_count']
    assert result['candidate_coverage'][1]['retained_quote_distinct_candidate_byte_count'] == 0
    assert result['original_material_byte_count'] == sum(row['original_artifact_byte_count']
                                                        for row in result['source_coverage'])
    assert result['coverage_is_union_of_retained_occurrences_not_semantic_coverage']
    assert result['omitted_occurrences_excluded_from_union']


def test_bounded_occurrence_retention_does_not_claim_coverage_of_omitted_matches(journey):
    full, bounded = trace(journey, 16), trace(journey, 1)
    assert full['literal_occurrence_count'] == bounded['literal_occurrence_count']
    assert bounded['retained_quote_distinct_copied_source_byte_count'] < full['retained_quote_distinct_copied_source_byte_count']
    assert bounded['retained_quote_distinct_candidate_byte_count'] < full['retained_quote_distinct_candidate_byte_count']
    assert bounded['portable_distinct_copied_source_byte_count'] == full['portable_distinct_copied_source_byte_count']
    assert bounded['original_material_byte_count'] == full['original_material_byte_count']


@pytest.mark.parametrize('family', ['source_coverage', 'candidate_coverage'])
def test_coverage_pages_keep_omitted_source_and_candidate_denominators(journey, family):
    result = trace(journey)
    page = provenance.page(result, result[provenance.PIN], family, 0, 100)
    assert page['rows'] == result[family]
    for key in ('original_material_byte_count', 'selected_excerpt_source_byte_count',
                'portable_distinct_copied_source_byte_count',
                'retained_quote_distinct_copied_source_byte_count',
                'retained_quote_distinct_candidate_byte_count'):
        assert page[key] == result[key]
    assert page['original_row_count'] == len(result[family])
    assert page['remaining_row_count'] == 0
