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


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator as inspection


def inspection_choices(value, selections):
    entries = []
    for row, ordinals in zip(value['rows'], selections):
        selected = [(ordinal, row['occurrences'][ordinal - 1]['private_occurrence_row_sha256'])
                    for ordinal in ordinals]
        state = 'selected_for_local_inspection' if selected else 'not_selected'
        entries.append((row['citation_reference'], row['private_citation_row_sha256'], state, selected))
    return inspection.choices_value(value, value[inspection.ROSTER_PIN], entries)


def inspect_projection(report, selections):
    value = inspection.roster(report, report[provenance.PIN])
    choices = inspection_choices(value, selections)
    return inspection.project(report, report[provenance.PIN], value,
                              value[inspection.ROSTER_PIN], choices, inspection.digest(choices))


def test_inspection_roster_is_complete_but_never_preselects_unique_matches(journey):
    report = trace(journey)
    value = inspection.roster(report, report[provenance.PIN])
    assert value['citation_count'] == 4
    assert value['literal_occurrence_count'] == 7
    assert value['retained_occurrence_count'] == 7
    assert value['unretained_occurrence_count'] == 0
    assert value['every_occurrence_initially_unselected']
    for original, row in zip(report['citations'], value['rows']):
        assert row['private_citation_row_sha256'] == inspection.digest(original)
        assert row['unique_literal_occurrence'] == original['unique_literal_occurrence']
        for original_occurrence, occurrence in zip(original['occurrences'], row['occurrences']):
            assert occurrence['private_occurrence_row_sha256'] == inspection.digest(original_occurrence)
            assert occurrence['default_selected'] is False
    assert all(value[key] is False for key in inspection.FALSE_FIELDS)
    assert b'before [MASKED] after' not in inspection.canonical(value)


def test_select_inserted_marker_without_claiming_source_byte_coverage(journey):
    report = trace(journey)
    result = inspect_projection(report, [[2], [], [], []])
    assert result['inspection_selected_occurrence_count'] == 1
    assert result['retained_unselected_occurrence_count'] == 6
    assert result['unretained_occurrence_count'] == 0
    assert result['citations_selected_for_inspection_count'] == 1
    assert result['citations_not_selected_count'] == 3
    assert result['inspection_selected_distinct_source_byte_count'] == 0
    assert result['inspection_selected_distinct_candidate_byte_count'] == len(b'[MASKED]')
    assert result['inspection_selected_distinct_marker_byte_count'] == len(b'[MASKED]')
    assert result['selected_occurrence_kind_counts'] == {
        'copied_source_only': 0, 'inserted_marker_only': 1, 'mixed_copy_and_marker': 0}
    assert result['citations'][0]['selected_occurrence_ordinals'] == [2]
    assert all(row['inspection_selected_distinct_source_byte_count'] == 0
               for row in result['source_coverage'])
    assert all(result[field] is False for field in inspection.FALSE_FIELDS)


def test_select_overlapping_quotes_union_deduplicates_distinct_source_bytes(journey):
    report = trace(journey)
    result = inspect_projection(report, [[], [], [1, 2, 3], []])
    row = result['source_coverage'][1]
    assert result['inspection_selected_occurrence_count'] == 3
    assert result['inspection_selected_distinct_source_byte_count'] == 4
    assert result['inspection_selected_distinct_candidate_byte_count'] == 4
    assert result['inspection_selected_distinct_marker_byte_count'] == 0
    assert row['inspection_selected_distinct_source_byte_count'] == 4
    assert len(row['inspection_selected_source_intervals']) == 1
    bounds = row['inspection_selected_source_intervals'][0]
    _, original, _ = journey
    assert original[bounds['start_byte']:bounds['end_byte_exclusive']] == b'aaaa'
    assert row['original_source_bytes_outside_inspection_selection'] == len(original) - 4
    assert row['retained_quote_source_bytes_outside_inspection_selection'] == (
        row['retained_quote_distinct_copied_source_byte_count'] - 4)


def test_explicit_mixed_quote_selection_preserves_marker_and_copy_distinctions(journey):
    report = trace(journey)
    result = inspect_projection(report, [[], [1], [], []])
    assert result['selected_occurrence_kind_counts']['mixed_copy_and_marker'] == 1
    assert result['inspection_selected_distinct_source_byte_count'] == len(b'before  after')
    assert result['inspection_selected_distinct_candidate_byte_count'] == len(b'before [MASKED] after')
    assert result['inspection_selected_distinct_marker_byte_count'] == len(b'[MASKED]')
    assert result['claims'][0]['inspection_selected_occurrence_count'] == 1
    assert result['claims'][1]['inspection_selected_occurrence_count'] == 0
    assert result['evidence'][1]['inspection_selected_occurrence_count'] == 0


def test_selecting_all_retained_matches_reproduces_retained_union_not_unretained_matches(journey):
    report = trace(journey, 1)
    result = inspect_projection(report, [[1], [1], [1], [1]])
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == 4
    assert result['inspection_selected_occurrence_count'] == 4
    assert result['retained_unselected_occurrence_count'] == 0
    assert result['unretained_occurrence_count'] == 3
    assert result['inspection_selected_distinct_source_byte_count'] == report[
        'retained_quote_distinct_copied_source_byte_count']
    assert result['inspection_selected_distinct_candidate_byte_count'] == report[
        'retained_quote_distinct_candidate_byte_count']
    assert result['inspection_selected_distinct_marker_byte_count'] == report[
        'retained_quote_distinct_candidate_marker_byte_count']
    assert result['human_inspection_completion_verified'] is False


def test_explicit_no_selection_is_valid_and_not_completed_review(journey):
    report = trace(journey, 1)
    result = inspect_projection(report, [[], [], [], []])
    assert result['every_citation_has_explicit_selection_state']
    assert result['inspection_selected_occurrence_count'] == 0
    assert result['citations_not_selected_count'] == 4
    assert result['retained_unselected_occurrence_count'] == 4
    assert result['unretained_occurrence_count'] == 3
    assert result['inspection_selected_distinct_source_byte_count'] == 0
    assert result['human_inspection_completion_verified'] is False
    assert result['selection_is_not_inspection_completion']


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'reorder', 'wrong_reference', 'wrong_citation_pin',
    'wrong_occurrence_pin', 'duplicate', 'unordered', 'unretained', 'bool_ordinal',
    'select_without_occurrence', 'not_selected_with_occurrence', 'invalid_state',
    'extra_field', 'wrong_roster', 'wrong_choices_pin',
])
def test_inspection_choices_refuse_implicit_or_inexact_occurrences(journey, bad):
    report = trace(journey)
    value = inspection.roster(report, report[provenance.PIN])
    choices = inspection_choices(value, [[1, 2], [], [], []])
    rows = choices['choices']
    selected = rows[0]['selected_occurrences']
    if bad == 'missing':
        rows.pop()
    elif bad == 'extra':
        rows.append(deepcopy(rows[0]))
    elif bad == 'reorder':
        rows.reverse()
    elif bad == 'wrong_reference':
        rows[0]['citation_reference'] = 'T9999'
    elif bad == 'wrong_citation_pin':
        rows[0]['private_citation_row_sha256'] = '0' * 64
    elif bad == 'wrong_occurrence_pin':
        selected[0]['private_occurrence_row_sha256'] = '0' * 64
    elif bad == 'duplicate':
        selected.append(deepcopy(selected[0]))
    elif bad == 'unordered':
        selected.reverse()
    elif bad == 'unretained':
        selected[0]['occurrence_ordinal'] = 3
    elif bad == 'bool_ordinal':
        selected[0]['occurrence_ordinal'] = True
    elif bad == 'select_without_occurrence':
        selected.clear()
    elif bad == 'not_selected_with_occurrence':
        rows[0]['state'] = 'not_selected'
    elif bad == 'invalid_state':
        rows[0]['state'] = 'model_intended_occurrence'
    elif bad == 'extra_field':
        rows[0]['claim_truth_verified'] = True
    elif bad == 'wrong_roster':
        choices['branch_quote_inspection_roster_sha256'] = '0' * 64
    expected = '0' * 64 if bad == 'wrong_choices_pin' else inspection.digest(choices)
    with pytest.raises(ValueError):
        inspection.project(report, report[provenance.PIN], value,
                           value[inspection.ROSTER_PIN], choices, expected)


def test_unretained_occurrence_cannot_be_selected_even_with_real_original_digest(journey):
    full, bounded = trace(journey), trace(journey, 1)
    value = inspection.roster(bounded, bounded[provenance.PIN])
    choices = inspection_choices(value, [[1], [], [], []])
    choices['choices'][0]['selected_occurrences'] = [{
        'occurrence_ordinal': 2,
        'private_occurrence_row_sha256': inspection.digest(full['citations'][0]['occurrences'][1]),
    }]
    with pytest.raises(ValueError):
        inspection.project(bounded, bounded[provenance.PIN], value,
                           value[inspection.ROSTER_PIN], choices, inspection.digest(choices))


def test_empty_citation_roster_does_not_invent_final_inspection_choices(material_summary):
    args, _, _ = make_journey(material_summary, outcome='declined')
    report = provenance.project(*args, 1)
    value = inspection.roster(report, report[provenance.PIN])
    assert value['rows'] == []
    assert value['citation_count'] == 0
    assert value['response_outcome'] == 'declined'
    with pytest.raises(ValueError):
        inspection.choices_value(value, value[inspection.ROSTER_PIN], [])


def test_inspection_report_rejects_resealed_unrelated_roster(journey):
    report = trace(journey)
    value = inspection.roster(report, report[provenance.PIN])
    altered = deepcopy(value)
    altered['rows'][0]['occurrences'][0]['default_selected'] = True
    altered.pop(inspection.ROSTER_PIN)
    altered[inspection.ROSTER_PIN] = inspection.digest(altered)
    choices = inspection_choices(altered, [[1], [], [], []])
    with pytest.raises(ValueError):
        inspection.project(report, report[provenance.PIN], altered,
                           altered[inspection.ROSTER_PIN], choices, inspection.digest(choices))


@pytest.mark.parametrize('family', ['roster', 'claims', 'citations', 'evidence',
                                   'source_coverage', 'candidate_coverage'])
def test_private_inspection_pages_preserve_all_denominators(journey, family):
    report = trace(journey, 1)
    roster = inspection.roster(report, report[provenance.PIN])
    result = inspect_projection(report, [[1], [], [], []])
    value, key = (roster, inspection.ROSTER_PIN) if family == 'roster' else (result, inspection.PIN)
    rows, offset = [], 0
    while True:
        page = inspection.page(value, value[key], family, offset, 1)
        assert page['literal_occurrence_count'] == 7
        assert page['retained_occurrence_count'] == 4
        assert page['unretained_occurrence_count'] == 3
        assert page['original_material_byte_count'] == report['original_material_byte_count']
        assert page['inspection_selected_occurrence_count'] == (None if family == 'roster' else 1)
        assert all(page[key] is False for key in inspection.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == (value['rows'] if family == 'roster' else value[family])


def test_retained_inspection_round_trip_and_original_report_custody(retained_human_analysis_review, tmp_path):
    common, _ = retained_human_analysis_review
    args = (*common, 2)
    report = provenance.preview(*args, confirmed=True)
    path = tmp_path / 'exact-retained-private-provenance.json'
    provenance.retain(*args, target=path, expected=report[provenance.PIN], confirmed=True)
    common = (args, path, report[provenance.PIN])
    roster = inspection.roster_preview(*common, confirmed=True)
    choices = inspection_choices(roster, [[1]])
    choices_path, choices_pin = save(tmp_path / 'exact-inspection-choices.json', choices)
    result_args = (*common, choices_path, choices_pin)
    with pytest.raises(ValueError):
        inspection.result_preview(*result_args)
    result = inspection.result_preview(*result_args, confirmed=True)
    assert result['inspection_selected_occurrence_count'] == 1
    assert result['selected_occurrence_kind_counts']['mixed_copy_and_marker'] == 1
    target = tmp_path / 'exact-private-inspection-summary.json'
    with pytest.raises(ValueError):
        inspection.retain(inspection.result_preview, result_args, inspection.PIN,
                          target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert inspection.retain(inspection.result_preview, result_args, inspection.PIN,
                             target=target, expected=result[inspection.PIN], confirmed=True) == result
    assert inspection.retain(inspection.result_preview, result_args, inspection.PIN,
                             target=target, expected=result[inspection.PIN],
                             verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        inspection.result_preview(*result_args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_workbench_operator as inspection_workbench


def test_inspection_workbench_metadata_only_and_exact_script_binding(journey):
    import base64
    args, _, _ = journey
    report = trace(journey, 1)
    output, result = inspection_workbench.project(report, report[provenance.PIN], args[3],
                                                  inspection_workbench.MAX_PACKAGE_BYTES)
    assert set(output) == set(inspection_workbench.LIMITS)
    value = inspection.roster(report, report[provenance.PIN])
    assert output[inspection_workbench.ROSTER_FILE] == inspection.canonical(value)
    assert result['citation_count'] == 4
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == 4
    assert result['unretained_occurrence_count'] == 3
    assert not result['claim_text_embedded']
    assert not result['quote_text_embedded']
    assert not result['source_artifact_text_embedded']
    assert not result['execution_authorized']
    assert not result['external_distribution_authorized']
    html = output[inspection_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    assert data['roster'] == value
    assert data['normalized_response_bytes_sha256'] == sha256(args[3][0][returned.RESPONSE_FILE]).hexdigest()
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    csp = base64.b64encode(sha256(script.encode()).digest()).decode()
    assert "'sha256-" + csp + "'" in html
    assert "connect-src 'none'" in html
    assert script == inspection_workbench._script()
    for raw in (b'An unverified statement', b'before [MASKED] after', b'Entirely omitted private artifact'):
        assert raw not in output[inspection_workbench.HTML]
        assert raw not in output[inspection_workbench.RECEIPT]
    with pytest.raises(ValueError):
        inspection_workbench.project(report, '0' * 64, args[3], inspection_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        inspection_workbench.project(report, report[provenance.PIN], args[3], 1)


def test_inspection_workbench_retained_original_report_and_exact_package(retained_human_analysis_review, tmp_path):
    common, _ = retained_human_analysis_review
    args = (*common, 2)
    report = provenance.preview(*args, confirmed=True)
    path = tmp_path / 'exact-provenance-for-inspection-workbench.json'
    provenance.retain(*args, target=path, expected=report[provenance.PIN], confirmed=True)
    workbench_args = (args, path, report[provenance.PIN], inspection_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        inspection_workbench.preview(*workbench_args)
    receipt = inspection_workbench.preview(*workbench_args, confirmed=True)
    target = tmp_path / 'exact-private-inspection-workbench'
    with pytest.raises(ValueError):
        inspection_workbench.retain(*workbench_args, target=target, expected='0' * 64,
                                     confirmed=True)
    assert not target.exists()
    assert inspection_workbench.retain(*workbench_args, target=target,
                                        expected=receipt[inspection_workbench.PIN],
                                        confirmed=True) == receipt
    assert inspection_workbench.retain(*workbench_args, target=target,
                                        expected=receipt[inspection_workbench.PIN],
                                        confirmed=True, verify=True) == receipt
    assert str(tmp_path).encode() not in (target / inspection_workbench.HTML).read_bytes()
    (target / inspection_workbench.HTML).write_bytes(b'changed')
    with pytest.raises(ValueError):
        inspection_workbench.retain(*workbench_args, target=target,
                                     expected=receipt[inspection_workbench.PIN],
                                     confirmed=True, verify=True)


def test_browser_inspection_choices_match_authoritative_python(journey):
    from pathlib import Path
    import shutil
    import subprocess
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node required for cross-language canonical quote inspection regression')
    args, _, _ = journey
    report = trace(journey)
    output, _ = inspection_workbench.project(report, report[provenance.PIN], args[3],
                                             inspection_workbench.MAX_PACKAGE_BYTES)
    html = output[inspection_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(inspection_workbench.__file__).with_name('pilot_profile_quote_inspection_workbench.js')
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const value=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const loaded=await api.load(value.data,Uint8Array.from(value.raw),hash);
  const rows=api.blank(value.data.roster);
  for(let i=0;i<rows.length;i++){
    const selected=i===0?[2]:i===2?[1,2]:[];
    rows[i].state=selected.length?'selected_for_local_inspection':'not_selected';
    rows[i].selected_occurrences=selected.map(n=>({occurrence_ordinal:n,
      private_occurrence_row_sha256:value.data.roster.rows[i].occurrences[n-1].private_occurrence_row_sha256}));
  }
  const output=await api.prepare(value.data,loaded,rows,false,hash);
  const restored=await api.restore(value.data,loaded,output.bytes,output.sha,hash);
  if(restored.checkpoint||restored.unresolved!==0)throw Error('wrong restoration');
  process.stdout.write(Buffer.from(output.bytes));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    completed = subprocess.run(
        [node, '-e', runner, str(script_path)],
        input=inspection.canonical({'data': data, 'raw': list(args[3][0][returned.RESPONSE_FILE])}),
        capture_output=True, check=True, timeout=30)
    value = inspection.roster(report, report[provenance.PIN])
    expected = inspection_choices(value, [[2], [], [1, 2], []])
    assert completed.stdout == inspection.canonical(expected)
    choices = json.loads(completed.stdout)
    result = inspection.project(report, report[provenance.PIN], value,
                                value[inspection.ROSTER_PIN], choices,
                                sha256(completed.stdout).hexdigest())
    assert result['inspection_selected_occurrence_count'] == 3
    assert result['inspection_selected_distinct_source_byte_count'] == 3
    assert result['inspection_selected_distinct_marker_byte_count'] == len(b'[MASKED]')
    assert result['human_inspection_completion_verified'] is False


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as quote_context


def context_projection(journey, selections, context=16, occurrence_limit=16,
                       maximum=quote_context.MAX_PACKAGE_BYTES):
    args, _, _ = journey
    report = trace(journey, occurrence_limit)
    roster = inspection.roster(report, report[provenance.PIN])
    choices = inspection_choices(roster, selections)
    chosen = inspection.project(report, report[provenance.PIN], roster,
                                roster[inspection.ROSTER_PIN], choices,
                                inspection.digest(choices))
    bindings = (args, report, report[provenance.PIN], chosen,
                chosen[inspection.PIN], choices, inspection.digest(choices),
                context, maximum)
    files, result = quote_context.project(*bindings)
    return bindings, files, result


@pytest.mark.parametrize('budget,left,right', [
    (0, '', ''),
    (1, '', ''),
    (2, '', 'é'),
    (3, '', 'é!'),
    (4, '🧪', 'é!'),
    (5, 'a🧪', 'é!'),
])
def test_context_budget_is_strict_and_excludes_partial_utf8_codepoints(budget, left, right):
    raw = 'a🧪Qé!'.encode()
    start = raw.index(b'Q')
    result = quote_context._context(raw, start, start + 1, budget)
    assert result['before_text'] == left
    assert result['quote_text'] == 'Q'
    assert result['after_text'] == right
    assert result['before_byte_count'] <= budget
    assert result['after_byte_count'] <= budget
    assert result['candidate_context_byte_count'] == len((left + 'Q' + right).encode())
    assert result['context_left_truncated_by_budget'] == (budget < 5)
    assert result['context_right_truncated_by_budget'] == (budget < 3)


@pytest.mark.parametrize('start,end,budget', [
    (1, 2, 0), (0, 3, 5), (0, 0, 0), (-1, 4, 0),
    (0, 20, 0), (False, 4, 0), (0, 4, -1), (0, 4, 513),
    (0, 4, True), (0, 4, '4'),
])
def test_context_rejects_noncanonical_bounds_and_budgets(start, end, budget):
    with pytest.raises(ValueError):
        quote_context._context('🧪x'.encode(), start, end, budget)


def test_packet_retains_only_explicitly_selected_occurrences_and_candidate_context(journey):
    _, files, receipt = context_projection(journey, [[2], [1], [], []], context=512)
    packet = json.loads(files[quote_context.PACKET_FILE])
    assert [row['inspection_reference'] for row in packet['contexts']] == ['I0001', 'I0002']
    assert [row['citation_reference'] for row in packet['contexts']] == ['T0001', 'T0002']
    first, mixed = packet['contexts']
    assert first['selected_occurrence_ordinal'] == 2
    assert first['quote_text'] == '[MASKED]'
    assert first['kind'] == 'inserted_marker_only'
    assert first['copied_quote_byte_count'] == 0
    assert first['inserted_marker_quote_byte_count'] == 8
    assert mixed['quote_text'] == 'before [MASKED] after'
    assert mixed['kind'] == 'mixed_copy_and_marker'
    assert mixed['copied_quote_byte_count'] == len(b'before  after')
    assert mixed['inserted_marker_quote_byte_count'] == 8
    expected = 'literal [MASKED]; before [MASKED] after; aaaa; Résumé 🧪'
    for row in packet['contexts']:
        assert row['before_text'] + row['quote_text'] + row['after_text'] == expected
        assert row['literal_quote_reconstructed_from_exact_segments']
        assert row['untrusted_candidate_text']
        assert not row['semantic_support_verified']
        assert not row['human_inspection_completion_verified']
    for forbidden in ('SECRET', 'prefix outside excerpt', 'private suffix',
                      'Entirely omitted private artifact', 'Second retained candidate',
                      'An unverified statement; no semantic conclusion.'):
        assert forbidden.encode() not in files[quote_context.PACKET_FILE]
        assert forbidden.encode() not in files[quote_context.RECEIPT]
    assert receipt['literal_occurrence_count'] == 7
    assert receipt['retained_occurrence_count'] == 7
    assert receipt['inspection_selected_occurrence_count'] == 2
    assert receipt['retained_unselected_occurrence_count'] == 5
    assert receipt['inserted_marker_quote_byte_count_with_repetitions'] == 16
    assert receipt['inspection_selected_distinct_marker_byte_count'] == 8
    assert receipt['inspection_selected_distinct_source_byte_count'] == len(b'before  after')
    assert receipt['context_expansion_excluded_from_distinct_selected_quote_coverage']
    assert all(receipt[field] is False and packet[field] is False
               for field in quote_context.FALSE_FIELDS)


def test_zero_context_exports_just_selected_quote_not_surroundings(journey):
    _, files, result = context_projection(journey, [[], [], [], [1]], context=0)
    packet = json.loads(files[quote_context.PACKET_FILE])
    row = packet['contexts'][0]
    assert row['quote_text'] == 'Résumé 🧪'
    assert row['before_text'] == row['after_text'] == ''
    assert row['context_left_truncated_by_budget']
    assert not row['context_right_truncated_by_budget']
    assert result['quote_text_byte_count_with_repetitions'] == len('Résumé 🧪'.encode())
    assert result['before_text_byte_count_with_repetitions'] == 0
    assert result['after_text_byte_count_with_repetitions'] == 0
    assert b'[MASKED]' not in files[quote_context.PACKET_FILE]


def test_context_repeated_output_counts_are_distinct_from_selected_union(journey):
    _, files, result = context_projection(journey, [[], [], [1, 2, 3], []], context=0)
    assert result['inspection_selected_occurrence_count'] == 3
    assert result['quote_text_byte_count_with_repetitions'] == 6
    assert result['copied_quote_byte_count_with_repetitions'] == 6
    assert result['inspection_selected_distinct_source_byte_count'] == 4
    assert result['inspection_selected_distinct_candidate_byte_count'] == 4
    assert result['inspection_selected_distinct_marker_byte_count'] == 0
    assert result['context_text_byte_count_with_repetitions'] == 6
    assert [row['quote_text'] for row in json.loads(files[quote_context.PACKET_FILE])['contexts']] == ['aa'] * 3


def test_context_does_not_count_unretained_matches_as_selected(journey):
    _, files, result = context_projection(journey, [[1], [], [], []],
                                         context=0, occurrence_limit=1)
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == 4
    assert result['unretained_occurrence_count'] == 3
    assert result['inspection_selected_occurrence_count'] == 1
    assert result['retained_unselected_occurrence_count'] == 3
    row = json.loads(files[quote_context.PACKET_FILE])['contexts'][0]
    assert row['kind'] == 'copied_source_only'
    assert row['quote_text'] == '[MASKED]'
    assert row['copied_quote_byte_count'] == 8
    assert row['inserted_marker_quote_byte_count'] == 0


def test_context_refuses_empty_explicit_selection(journey):
    with pytest.raises(ValueError, match='At least one explicitly selected'):
        context_projection(journey, [[], [], [], []])


@pytest.mark.parametrize('index', [2, 4, 6])
def test_context_requires_independent_report_selection_and_choices_pins(journey, index):
    bindings, _, _ = context_projection(journey, [[1], [], [], []])
    changed = list(bindings)
    changed[index] = '0' * 64
    with pytest.raises(ValueError):
        quote_context.project(*changed)


def test_resealed_provenance_or_selection_cannot_change_exact_context(journey):
    bindings, _, _ = context_projection(journey, [[1], [], [], []])
    changed = list(bindings)
    report = deepcopy(changed[1])
    report['citations'][0]['occurrences'][0]['segments'][0]['source_start_byte'] += 1
    report.pop(provenance.PIN)
    report[provenance.PIN] = provenance.digest(report)
    changed[1:3] = [report, report[provenance.PIN]]
    with pytest.raises(ValueError):
        quote_context.project(*changed)
    changed = list(bindings)
    selection = deepcopy(changed[3])
    selection['inspection_selected_occurrence_count'] += 1
    selection.pop(inspection.PIN)
    selection[inspection.PIN] = inspection.digest(selection)
    changed[3:5] = [selection, selection[inspection.PIN]]
    with pytest.raises(ValueError):
        quote_context.project(*changed)


def test_context_replays_every_original_snapshot_even_when_not_selected(journey):
    bindings, _, _ = context_projection(journey, [[1], [], [], []])
    for index, filename in ((0, excerpt.PACKET_FILE), (1, masking.PACKET_FILE),
                            (2, handoff.REQUEST_FILE), (3, returned.RESPONSE_FILE)):
        changed = list(bindings)
        original = list(changed[0])
        files, receipt, expected = original[index]
        original[index] = ({**files, filename: files[filename] + b' '}, receipt, expected)
        changed[0] = original
        with pytest.raises(ValueError):
            quote_context.project(*changed)


def test_context_rejects_explicit_package_budget_and_computation_limit(journey, monkeypatch):
    bindings, _, _ = context_projection(journey, [[1], [], [], []])
    changed = list(bindings)
    changed[-1] = 1
    with pytest.raises(ValueError):
        quote_context.project(*changed)
    monkeypatch.setattr(quote_context, 'MAX_OUTPUT_TEXT_BYTES', 1)
    with pytest.raises(ValueError):
        quote_context.project(*bindings)


@pytest.mark.parametrize('family', ['claims', 'citations', 'evidence', 'contexts'])
def test_context_receipt_and_pages_remain_text_free_and_preserve_denominators(journey, family):
    _, files, receipt = context_projection(journey, [[2], [], [], []])
    rows = []
    offset = 0
    while True:
        page = quote_context.page(receipt, receipt[quote_context.PIN], family, offset, 1)
        assert page['claim_count'] == 2
        assert page['citation_count'] == 4
        assert page['literal_occurrence_count'] == 7
        assert page['inspection_selected_occurrence_count'] == 1
        assert page['retained_unselected_occurrence_count'] == 6
        assert page['context_budget_bytes_per_side'] == 16
        assert all(page[key] is False for key in quote_context.FALSE_FIELDS)
        assert b'[MASKED]' not in quote_context.canonical(page)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == receipt[family]
    assert b'[MASKED]' not in files[quote_context.RECEIPT]


def test_retained_selected_context_replays_full_chain_and_refuses_tampered_output(
        retained_human_analysis_review, tmp_path):
    common, _ = retained_human_analysis_review
    provenance_args = (*common, 2)
    report = provenance.preview(*provenance_args, confirmed=True)
    report_path = tmp_path / 'exact-provenance-for-quote-context.json'
    provenance.retain(*provenance_args, target=report_path,
                      expected=report[provenance.PIN], confirmed=True)
    roster = inspection.roster(report, report[provenance.PIN])
    choices = inspection_choices(roster, [[1]])
    choices_path, choices_pin = save(tmp_path / 'exact-selection-for-context.json', choices)
    inspection_args = (provenance_args, report_path, report[provenance.PIN], choices_path, choices_pin)
    selection = inspection.result_preview(*inspection_args, confirmed=True)
    result_path = tmp_path / 'exact-retained-inspection-for-context.json'
    inspection.retain(inspection.result_preview, inspection_args, inspection.PIN,
                      target=result_path, expected=selection[inspection.PIN], confirmed=True)
    args = (inspection_args, result_path, selection[inspection.PIN], 32,
            quote_context.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        quote_context.preview(*args)
    result = quote_context.preview(*args, confirmed=True)
    target = tmp_path / 'exact-retained-private-quote-contexts'
    with pytest.raises(ValueError):
        quote_context.retain(*args, target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert quote_context.retain(*args, target=target, expected=result[quote_context.PIN],
                                confirmed=True) == result
    assert quote_context.retain(*args, target=target, expected=result[quote_context.PIN],
                                confirmed=True, verify=True) == result
    value = json.loads((target / quote_context.PACKET_FILE).read_bytes())
    assert value['contexts'][0]['kind'] == 'mixed_copy_and_marker'
    assert value['contexts'][0]['quote_text'].startswith('[MASKED]')
    assert str(tmp_path).encode() not in (target / quote_context.PACKET_FILE).read_bytes()
    (target / quote_context.PACKET_FILE).write_bytes(b'changed')
    with pytest.raises(ValueError):
        quote_context.retain(*args, target=target, expected=result[quote_context.PIN],
                             confirmed=True, verify=True)
    result_path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        quote_context.preview(*args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_operator as context_review


@pytest.fixture
def private_context_source(journey):
    _, files, receipt = context_projection(journey, [[2], [1], [1, 2], []], context=8)
    return files, receipt


def context_review_choices(value, states, reason='Private context review reason'):
    entries = [(row['inspection_reference'], row['private_context_row_sha256'], state,
                None if state == 'unreviewed' else reason)
               for row, state in zip(value['rows'], states)]
    return context_review.choices_value(value, value[context_review.ROSTER_PIN], entries)


def reviewed_context_projection(files, receipt, states):
    value = context_review.roster(receipt, receipt[quote_context.PIN], files)
    choices = context_review_choices(value, states)
    result = context_review.project(receipt, receipt[quote_context.PIN], files,
                                    value, value[context_review.ROSTER_PIN],
                                    choices, context_review.digest(choices))
    return value, choices, result


def reseal_context_package(files, receipt, packet):
    altered = deepcopy(receipt)
    altered.pop(quote_context.PIN)
    content = quote_context.canonical(packet)
    altered['files'] = quote_context.handoffop._manifest({quote_context.PACKET_FILE: content})
    altered[quote_context.PIN] = quote_context.digest(altered)
    return {quote_context.PACKET_FILE: content, quote_context.RECEIPT: quote_context.canonical(altered)}, altered


@pytest.mark.parametrize('bad', [
    'wrong_flag', 'unknown_field', 'duplicate_occurrence', 'wrong_alias', 'bad_counts',
    'wrong_coordinates', 'different_kind', 'wrong_source_count', 'wrong_text_size',
    'wrong_context_budget', 'wrong_selection_population', 'missing_receipt',
    'unexpected_file', 'wrong_receipt_digest',
])
def test_context_packet_structural_recheck_refuses_mutation_and_resealed_inconsistency(
        private_context_source, bad):
    files, receipt = private_context_source
    packet = json.loads(files[quote_context.PACKET_FILE])
    row = packet['contexts'][0]
    if bad == 'wrong_flag':
        packet['execution_authorized'] = True
    elif bad == 'unknown_field':
        row['external_distribution_authorized'] = True
    elif bad == 'duplicate_occurrence':
        packet['contexts'][1]['citation_reference'] = row['citation_reference']
        packet['contexts'][1]['selected_occurrence_ordinal'] = row['selected_occurrence_ordinal']
    elif bad == 'wrong_alias':
        row['inspection_reference'] = 'I9999'
    elif bad == 'bad_counts':
        row['quote_byte_count'] += 1
    elif bad == 'wrong_coordinates':
        row['candidate_quote_start_byte'] += 1
    elif bad == 'different_kind':
        row['kind'] = 'copied_source_only'
    elif bad == 'wrong_source_count':
        row['copied_quote_byte_count'] = 1
    elif bad == 'wrong_text_size':
        row['before_text'] += '🧪'
    elif bad == 'wrong_context_budget':
        packet['context_budget_bytes_per_side'] = 513
    elif bad == 'wrong_selection_population':
        packet['contexts'].pop()
    altered_files, altered = reseal_context_package(files, receipt, packet)
    if bad == 'missing_receipt':
        altered_files.pop(quote_context.RECEIPT)
    elif bad == 'unexpected_file':
        altered_files['unexpected.json'] = b'{}'
    expected = '0' * 64 if bad == 'wrong_receipt_digest' else altered[quote_context.PIN]
    with pytest.raises(ValueError):
        quote_context.check_packet(altered, expected, altered_files)


def test_context_roster_is_text_free_and_every_exact_occurrence_starts_without_disposition(private_context_source):
    files, receipt = private_context_source
    packet = json.loads(files[quote_context.PACKET_FILE])
    value = context_review.roster(receipt, receipt[quote_context.PIN], files)
    assert value['original_context_count'] == 4
    assert value['literal_occurrence_count'] == 7
    assert value['retained_occurrence_count'] == 7
    assert value['retained_unselected_occurrence_count'] == 3
    assert value['context_packet_bytes_sha256'] == sha256(files[quote_context.PACKET_FILE]).hexdigest()
    for original, row in zip(packet['contexts'], value['rows']):
        assert row['inspection_reference'] == original['inspection_reference']
        assert row['private_context_row_sha256'] == context_review.digest(original)
        assert row['default_disposition'] is None
        assert 'quote_text' not in row and 'before_text' not in row and 'after_text' not in row
    assert all(value[key] is False for key in context_review.FALSE_FIELDS)
    assert b'[MASKED]' not in context_review.canonical(value)


def test_context_dispositions_preserve_explicitly_unreviewed_and_original_group_denominators(
        private_context_source):
    files, receipt = private_context_source
    states = ['no_further_check_requested', 'requires_separate_source_check',
              'requires_separate_claim_review', 'unreviewed']
    value, choices, result = reviewed_context_projection(files, receipt, states)
    assert result['original_context_count'] == 4
    assert result['explicitly_unreviewed_context_count'] == 1
    assert result['disposition_recorded_count'] == 3
    assert result['every_original_context_has_explicit_disposition']
    assert not result['every_original_context_has_recorded_disposition']
    assert [row['state'] for row in result['rows']] == states
    assert [row['private_reason_recorded'] for row in result['rows']] == [True, True, True, False]
    assert result['disposition_counts'] == {state: states.count(state) for state in context_review.STATES}
    assert result['claim_count'] == 2
    assert result['claims_without_selected_context_count'] == 1
    assert result['citations_without_selected_context_count'] == 1
    assert result['evidence_without_selected_context_count'] == 1
    assert result['claims'][0]['selected_context_count'] == 4
    assert result['claims'][1]['selected_context_count'] == 0
    assert result['claims'][1]['all_selected_contexts_have_recorded_dispositions'] is None
    assert result['claims'][1]['no_selected_contexts_is_not_completed_review']
    assert result['citations'][2]['selected_context_count'] == 2
    assert result['citations'][2]['explicitly_unreviewed_context_count'] == 1
    assert result['citations'][3]['selected_context_count'] == 0
    assert result['evidence'][1]['selected_context_count'] == 0
    assert result['private_context_review_choices_bytes_sha256'] == context_review.digest(choices)
    assert b'Private context review reason' not in context_review.canonical(result)
    assert b'[MASKED]' not in context_review.canonical(result)
    assert all(result[field] is False for field in context_review.FALSE_FIELDS)


def test_all_recorded_dispositions_never_mean_verified_inspection_or_semantic_approval(private_context_source):
    files, receipt = private_context_source
    _, _, result = reviewed_context_projection(files, receipt, ['no_further_check_requested'] * 4)
    assert result['every_original_context_has_recorded_disposition']
    assert result['disposition_recorded_count'] == 4
    assert result['disposition_counts']['no_further_check_requested'] == 4
    assert result['no_further_check_is_semantic_approval'] is False
    assert result['human_context_review_completed'] is False
    assert result['human_inspection_completion_verified'] is False
    assert result['claim_truth_verified'] is False
    assert result['workflow_completion_verified'] is False


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'reorder', 'wrong_ref', 'wrong_context_pin', 'wrong_roster',
    'extra_field', 'unknown_state', 'no_reason', 'unreviewed_reason', 'overlong_reason',
    'multiline_reason', 'padded_reason', 'wrong_choices_pin',
])
def test_context_review_rejects_implicit_inexact_or_unbounded_dispositions(private_context_source, bad):
    files, receipt = private_context_source
    value = context_review.roster(receipt, receipt[quote_context.PIN], files)
    choices = context_review_choices(value, ['declined', 'requires_separate_source_check',
                                              'requires_separate_claim_review', 'unreviewed'])
    rows = choices['choices']
    if bad == 'missing':
        rows.pop()
    elif bad == 'extra':
        rows.append(dict(rows[0]))
    elif bad == 'reorder':
        rows.reverse()
    elif bad == 'wrong_ref':
        rows[0]['inspection_reference'] = 'I9999'
    elif bad == 'wrong_context_pin':
        rows[0]['private_context_row_sha256'] = '0' * 64
    elif bad == 'wrong_roster':
        choices['branch_quote_context_review_roster_sha256'] = '0' * 64
    elif bad == 'extra_field':
        rows[0]['execution_authorized'] = True
    elif bad == 'unknown_state':
        rows[0]['state'] = 'verified_source_fact'
    elif bad == 'no_reason':
        rows[0]['private_reason'] = None
    elif bad == 'unreviewed_reason':
        rows[3]['private_reason'] = 'Not permitted'
    elif bad == 'overlong_reason':
        rows[0]['private_reason'] = '🧪' * 251
    elif bad == 'multiline_reason':
        rows[0]['private_reason'] = 'Line\nbreak'
    elif bad == 'padded_reason':
        rows[0]['private_reason'] = ' padded '
    expected = '0' * 64 if bad == 'wrong_choices_pin' else context_review.digest(choices)
    with pytest.raises(ValueError):
        context_review.project(receipt, receipt[quote_context.PIN], files, value,
                                value[context_review.ROSTER_PIN], choices, expected)


@pytest.mark.parametrize('family', ['roster', 'rows', 'claims', 'citations', 'evidence', 'context_kinds'])
def test_private_context_review_pages_preserve_exact_global_denominators(private_context_source, family):
    files, receipt = private_context_source
    roster, _, result = reviewed_context_projection(
        files, receipt, ['declined', 'requires_separate_source_check',
                         'requires_separate_claim_review', 'unreviewed'])
    value, key = (roster, context_review.ROSTER_PIN) if family == 'roster' else (result, context_review.PIN)
    offset = 0
    rows = []
    while True:
        page = context_review.page(value, value[key], family, offset, 1)
        assert page['claim_count'] == 2
        assert page['citation_count'] == 4
        assert page['literal_occurrence_count'] == 7
        assert page['retained_occurrence_count'] == 7
        assert page['retained_unselected_occurrence_count'] == 3
        assert page['original_context_count'] == 4
        assert page['explicitly_unreviewed_context_count'] == (None if family == 'roster' else 1)
        assert all(page[key] is False for key in context_review.FALSE_FIELDS)
        assert b'Private context review reason' not in context_review.canonical(page)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == (value['rows'] if family == 'roster' else value[family])


@pytest.fixture
def retained_context_packet(retained_human_analysis_review, tmp_path):
    common, _ = retained_human_analysis_review
    provenance_args = (*common, 2)
    report = provenance.preview(*provenance_args, confirmed=True)
    report_path = tmp_path / 'exact-provenance-for-context-review.json'
    provenance.retain(*provenance_args, target=report_path,
                      expected=report[provenance.PIN], confirmed=True)
    value = inspection.roster(report, report[provenance.PIN])
    choices = inspection_choices(value, [[1]])
    choices_path, choices_pin = save(tmp_path / 'exact-selection-for-context-review.json', choices)
    args = (provenance_args, report_path, report[provenance.PIN], choices_path, choices_pin)
    selection = inspection.result_preview(*args, confirmed=True)
    result_path = tmp_path / 'exact-selection-result-for-context-review.json'
    inspection.retain(inspection.result_preview, args, inspection.PIN, target=result_path,
                      expected=selection[inspection.PIN], confirmed=True)
    context_args = (args, result_path, selection[inspection.PIN], 8, quote_context.MAX_PACKAGE_BYTES)
    receipt = quote_context.preview(*context_args, confirmed=True)
    root = tmp_path / 'retained-context-packet-for-review'
    quote_context.retain(*context_args, target=root, expected=receipt[quote_context.PIN], confirmed=True)
    return context_args, root, receipt[quote_context.PIN]


def test_retained_context_review_replays_full_chain_and_keeps_reason_private(retained_context_packet, tmp_path):
    args = retained_context_packet
    value = context_review.roster_preview(*args, confirmed=True)
    choices = context_review_choices(value, ['requires_separate_source_check'])
    choices_path, choices_pin = save(tmp_path / 'exact-private-context-review-choices.json', choices)
    result_args = (*args, choices_path, choices_pin)
    with pytest.raises(ValueError):
        context_review.result_preview(*result_args)
    result = context_review.result_preview(*result_args, confirmed=True)
    target = tmp_path / 'private-context-review-summary.json'
    with pytest.raises(ValueError):
        context_review.retain(context_review.result_preview, result_args, context_review.PIN,
                              target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert context_review.retain(context_review.result_preview, result_args, context_review.PIN,
                                 target=target, expected=result[context_review.PIN],
                                 confirmed=True) == result
    assert context_review.retain(context_review.result_preview, result_args, context_review.PIN,
                                 target=target, expected=result[context_review.PIN],
                                 verify=True, confirmed=True) == result
    assert b'Private context review reason' not in target.read_bytes()
    assert str(tmp_path).encode() not in target.read_bytes()
    assert result['separate_source_check_authorized'] is False
    (args[1] / quote_context.PACKET_FILE).write_bytes(b'changed')
    with pytest.raises(ValueError):
        context_review.result_preview(*result_args, confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_workbench_operator as context_review_workbench


def test_context_review_workbench_metadata_only_and_exact_script_binding(private_context_source):
    import base64
    files, receipt = private_context_source
    output, result = context_review_workbench.project(receipt, receipt[quote_context.PIN], files,
                                                        context_review_workbench.MAX_PACKAGE_BYTES)
    assert set(output) == set(context_review_workbench.LIMITS)
    value = context_review.roster(receipt, receipt[quote_context.PIN], files)
    assert output[context_review_workbench.ROSTER_FILE] == context_review.canonical(value)
    assert result['original_context_count'] == 4
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == 7
    assert result['retained_unselected_occurrence_count'] == 3
    assert result['context_text_embedded'] is False
    assert result['private_reason_text_embedded'] is False
    assert result['source_artifact_text_embedded'] is False
    assert result['filters_do_not_change_original_choice_population'] is True
    assert result['human_context_review_completed'] is False
    assert result['external_distribution_authorized'] is False
    assert result['execution_authorized'] is False
    html = output[context_review_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    assert data['roster'] == value
    assert data['context_packet_bytes_sha256'] == sha256(files[quote_context.PACKET_FILE]).hexdigest()
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    csp = base64.b64encode(sha256(script.encode('utf-8')).digest()).decode('ascii')
    assert "'sha256-" + csp + "'" in html
    assert "connect-src 'none'" in html
    assert script == context_review_workbench._script()
    for raw in (b'SECRET', b'before [MASKED] after', b'Entirely omitted private artifact'):
        assert raw not in output[context_review_workbench.HTML]
        assert raw not in output[context_review_workbench.RECEIPT]
    with pytest.raises(ValueError):
        context_review_workbench.project(receipt, '0' * 64, files,
                                         context_review_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        context_review_workbench.project(receipt, receipt[quote_context.PIN], files, 1)


def test_context_review_workbench_retained_original_packet_and_output_custody(retained_context_packet, tmp_path):
    args = (*retained_context_packet, context_review_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        context_review_workbench.preview(*args)
    result = context_review_workbench.preview(*args, confirmed=True)
    target = tmp_path / 'exact-private-context-review-workbench'
    with pytest.raises(ValueError):
        context_review_workbench.retain(*args, target=target, expected='0' * 64,
                                        confirmed=True)
    assert not target.exists()
    assert context_review_workbench.retain(*args, target=target,
                                          expected=result[context_review_workbench.PIN],
                                          confirmed=True) == result
    assert context_review_workbench.retain(*args, target=target,
                                          expected=result[context_review_workbench.PIN],
                                          confirmed=True, verify=True) == result
    assert str(tmp_path).encode() not in (target / context_review_workbench.HTML).read_bytes()
    (target / context_review_workbench.HTML).write_bytes(b'changed')
    with pytest.raises(ValueError):
        context_review_workbench.retain(*args, target=target,
                                         expected=result[context_review_workbench.PIN],
                                         confirmed=True, verify=True)


def test_browser_context_review_choices_match_authoritative_python(private_context_source):
    from pathlib import Path
    import shutil
    import subprocess
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node required for cross-language canonical context review regression')
    files, receipt = private_context_source
    output, _ = context_review_workbench.project(receipt, receipt[quote_context.PIN], files,
                                                 context_review_workbench.MAX_PACKAGE_BYTES)
    html = output[context_review_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(context_review_workbench.__file__).with_name(
        'pilot_profile_quote_context_review_workbench.js')
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const value=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const loaded=await api.load(value.data,Uint8Array.from(value.raw),hash);
  const rows=api.blank(value.data.roster);
  const states=['no_further_check_requested','requires_separate_source_check',
    'requires_separate_claim_review','unreviewed'];
  rows.forEach((row,i)=>{
    row.state=states[i];
    row.private_reason=i===3?null:value.reason;
  });
  const result=await api.prepare(value.data,loaded,rows,false,hash);
  const restored=await api.restore(value.data,loaded,result.bytes,result.sha,hash);
  if(restored.checkpoint||restored.unresolved!==0)throw Error('wrong restoration');
  process.stdout.write(Buffer.from(result.bytes));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    reason = 'Private separate review requested 🧪'
    completed = subprocess.run(
        [node, '-e', runner, str(script_path)],
        input=context_review.canonical({'data': data, 'raw': list(files[quote_context.PACKET_FILE]),
                                         'reason': reason}),
        capture_output=True, check=True, timeout=30)
    value = context_review.roster(receipt, receipt[quote_context.PIN], files)
    expected = context_review_choices(value, ['no_further_check_requested',
        'requires_separate_source_check', 'requires_separate_claim_review', 'unreviewed'], reason)
    assert completed.stdout == context_review.canonical(expected)
    choices = json.loads(completed.stdout)
    result = context_review.project(receipt, receipt[quote_context.PIN], files,
                                    value, value[context_review.ROSTER_PIN], choices,
                                    sha256(completed.stdout).hexdigest())
    assert result['original_context_count'] == 4
    assert result['disposition_recorded_count'] == 3
    assert result['explicitly_unreviewed_context_count'] == 1
    assert result['human_context_review_completed'] is False
    assert reason.encode() not in context_review.canonical(result)
