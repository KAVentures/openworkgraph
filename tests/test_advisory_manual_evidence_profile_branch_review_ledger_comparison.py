"""Exact private review ledger comparison, synthetic source chain only."""
from copy import deepcopy
from itertools import combinations

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_operator as context_review
from test_advisory_manual_evidence_profile_branch import population, retained, pin, save
from test_advisory_manual_evidence_profile_branch_review import (
    roster_value, followup_queue, material_summary, retained_review, retained_followup,
    retained_material, retained_excerpt, retained_mask, retained_analysis_handoff,
    retained_human_analysis_review,
)
from test_advisory_manual_evidence_profile_branch_provenance import (
    journey, make_journey, trace, context_projection, reviewed_context_projection,
    retained_context_packet,
)
from test_advisory_manual_evidence_profile_branch_review_ledger import (
    complete, inputs, claim_binding, selection_binding, retained_ledger_inputs,
)


def snapshot(value):
    return value, value[ledger.PIN]


def ledger_for(complete, mode):
    args, kwargs = inputs(complete, mode)
    return ledger.project(*args, **kwargs)


def compare(complete, modes):
    report, report_pin, *_ = complete
    supplied = [snapshot(ledger_for(complete, mode)) for mode in modes]
    return comparison.project(report, report_pin, pin('comparison index'), supplied)


def cross(rows):
    return {(row['left_label'], row['right_label']): row['count'] for row in rows}


def occurrence(value, citation, ordinal):
    return next(row for row in value['occurrences']
                if row['citation_reference'] == citation and row['occurrence_ordinal'] == ordinal)


@pytest.mark.parametrize('modes', [
    ('baseline', 'claims'), ('baseline', 'selection'), ('claims', 'contexts'),
    ('claim-selection', 'combined'), ('contexts', 'combined'),
    tuple(ledger.MODES),
])
def test_all_original_populations_and_pair_denominators_are_preserved(complete, modes):
    result = compare(complete, modes)
    assert result['snapshot_count'] == len(modes)
    assert result['pair_count'] == len(list(combinations(modes, 2)))
    assert result['claim_count'] == len(result['claims']) == 2
    assert result['citation_count'] == len(result['citations']) == 4
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == len(result['occurrences']) == 7
    assert result['unretained_occurrence_count'] == 0
    assert result['original_artifact_count'] == len(result['sources']) == 3
    assert result['selected_candidate_count'] == len(result['evidence']) == 2
    assert [row['mode'] for row in result['snapshots']] == list(modes)
    assert [(row['left_snapshot_ordinal'], row['right_snapshot_ordinal']) for row in result['pairs']] == list(
        combinations(range(1, len(modes) + 1), 2))
    for pair in result['pairs']:
        assert sum(row['count'] for row in pair['claim_label_cross_counts']) == 2
        assert sum(row['count'] for row in pair['occurrence_selection_cross_counts']) == 7
        assert sum(row['count'] for row in pair['context_label_cross_counts']) == 7
        assert pair['supplied_order_is_not_chronology']
        assert pair['numeric_difference_is_not_progress']
    for row in result['claims']:
        assert sum(row['state_counts'].values()) == len(modes)
        assert sum(len(group['snapshot_ordinals']) for group in row['state_groups']) == len(modes)
    for row in result['occurrences']:
        assert sum(row['selection_counts'].values()) == len(modes)
        assert sum(row['context_state_counts'].values()) == len(modes)
    assert all(result[field] is False for field in comparison.FALSE_FIELDS)
    assert result == compare(complete, modes)


def test_missing_artifact_explicit_unreviewed_and_not_selected_remain_distinct(complete):
    result = compare(complete, ('baseline', 'claims', 'selection', 'combined'))
    first, hypothesis = result['claims']
    assert first['snapshot_states'] == [
        'claim_review_not_supplied', 'requires_independent_verification',
        'claim_review_not_supplied', 'requires_independent_verification']
    assert hypothesis['snapshot_states'] == [
        'claim_review_not_supplied', 'unreviewed', 'claim_review_not_supplied', 'unreviewed']
    assert hypothesis['state_counts']['unreviewed'] == 2
    assert hypothesis['state_counts']['claim_review_not_supplied'] == 2
    assert hypothesis['distinct_recorded_label_count'] == 0
    first_occurrence = occurrence(result, 'T0001', 1)
    assert first_occurrence['snapshot_selection_states'] == [
        'selection_not_supplied', 'selection_not_supplied', 'not_selected', 'not_selected']
    assert first_occurrence['snapshot_context_states'] == first_occurrence['snapshot_selection_states']
    second = occurrence(result, 'T0001', 2)
    assert second['snapshot_selection_states'] == [
        'selection_not_supplied', 'selection_not_supplied', 'selected', 'selected']
    assert second['snapshot_context_states'] == [
        'selection_not_supplied', 'selection_not_supplied', 'context_review_not_supplied',
        'no_further_check_requested']
    assert second['snapshot_context_packet_sha256'][:3] == [None] * 3
    assert comparison.matrix.pin(second['snapshot_context_packet_sha256'][3])
    overlap = occurrence(result, 'T0003', 2)
    assert overlap['snapshot_context_states'][3] == 'unreviewed'
    assert overlap['context_state_counts']['unreviewed'] == 1
    assert result['citations'][0]['snapshot_selected_occurrence_ordinals'] == [None, None, [2], [2]]
    assert result['citations'][0]['retained_occurrences_selected_at_least_once'] == 1
    assert result['citations'][0]['retained_occurrences_selected_in_every_supplied_selection'] == 1
    assert result['citations'][0]['all_supplied_selection_sets_equal']
    assert result['sources'][0]['snapshot_selected_occurrence_counts'] == [None, None, 0, 0]
    assert result['evidence'][1]['snapshot_context_disposition_counts'] == [
        None, None, None, dict.fromkeys(context_review.STATES, 0)]
    assert result['review_artifact_omission_inferred_as_unreviewed'] is False


def test_pair_cross_counts_use_original_occurrence_population_not_number_of_reviewers(complete):
    result = compare(complete, ('baseline', 'combined'))
    pair = result['pairs'][0]
    assert cross(pair['claim_label_cross_counts']) == {
        ('claim_review_not_supplied', 'requires_independent_verification'): 1,
        ('claim_review_not_supplied', 'unreviewed'): 1,
    }
    assert cross(pair['occurrence_selection_cross_counts']) == {
        ('selection_not_supplied', 'selected'): 4,
        ('selection_not_supplied', 'not_selected'): 3,
    }
    assert cross(pair['context_label_cross_counts']) == {
        ('selection_not_supplied', 'not_selected'): 3,
        ('selection_not_supplied', 'unreviewed'): 1,
        ('selection_not_supplied', 'no_further_check_requested'): 1,
        ('selection_not_supplied', 'requires_separate_source_check'): 1,
        ('selection_not_supplied', 'requires_separate_claim_review'): 1,
    }
    assert all(value is None for value in pair['right_minus_left_counts'].values())
    assert all(row['same_exact_digest'] is None for row in pair['artifact_identity'])
    assert not result['independent_reviewers_verified']
    assert not result['reviewer_consensus_inferred']


def alternate(complete, journey, selections, states, budget=8, claim_states=None):
    args, files, receipt = context_projection(journey, selections, context=budget)
    source, report, report_pin, chosen, chosen_pin, choices, choices_pin, _, _ = args
    _, review_choices, review_result = reviewed_context_projection(files, receipt, states)
    ctx = ((files, receipt, receipt[context.PIN]), review_result, review_result[context_review.PIN],
           review_choices, context_review.digest(review_choices))
    claim = complete[3] if claim_states is None else claim_binding(source[3], claim_states)
    return ledger.project('combined', report, report_pin, source[3],
                          claim_binding=claim,
                          selection_binding=(chosen, chosen_pin, choices, choices_pin),
                          context_binding=ctx)


def test_context_alias_shifts_do_not_change_original_occurrence_identity(complete, journey):
    left = ledger_for(complete, 'combined')
    # T0001 occurrence 1 is newly selected, while occurrence 2 remains
    # selected. The latter moves from I0001 to I0002 in the right ledger.
    right = alternate(complete, journey, [[1, 2], [1], [], []],
                      ['declined', 'no_further_check_requested', 'requires_separate_claim_review'])
    assert left['contexts'][0]['inspection_reference'] == right['contexts'][0]['inspection_reference'] == 'I0001'
    assert left['contexts'][0]['selected_occurrence_ordinal'] == 2
    assert right['contexts'][0]['selected_occurrence_ordinal'] == 1
    result = comparison.project(complete[0], complete[1], pin('index'),
                                [snapshot(left), snapshot(right)])
    first = occurrence(result, 'T0001', 1)
    second = occurrence(result, 'T0001', 2)
    assert first['snapshot_context_states'] == ['not_selected', 'declined']
    assert second['snapshot_context_states'] == ['no_further_check_requested'] * 2
    assert second['distinct_supplied_context_packet_count'] == 2
    assert result['citations'][0]['snapshot_selected_occurrence_ordinals'] == [[2], [1, 2]]
    assert result['citations'][0]['retained_occurrences_selected_at_least_once'] == 2
    assert result['citations'][0]['retained_occurrences_selected_in_every_supplied_selection'] == 1
    assert not result['citations'][0]['all_supplied_selection_sets_equal']
    pair = result['pairs'][0]
    assert pair['both_context_dispositions_supplied_same_packet_count'] == 0
    assert pair['both_context_dispositions_supplied_different_packet_count'] == 2
    assert pair['same_packet_same_context_label_count'] == 0
    assert pair['right_minus_left_counts']['inspection_selected_occurrence_count'] == -1
    assert result['snapshot_context_aliases_not_used_as_cross_snapshot_identity']


def test_same_packet_different_context_labels_are_counted_without_adjudication(complete, journey):
    left = ledger_for(complete, 'combined')
    right = alternate(complete, journey, [[2], [1], [1, 2], []],
                      ['declined', 'requires_separate_source_check',
                       'requires_separate_claim_review', 'unreviewed'],
                      claim_states=['declined', 'unreviewed'])
    assert left['branch_quote_inspection_packet_sha256'] == right['branch_quote_inspection_packet_sha256']
    result = comparison.project(complete[0], complete[1], pin('index'),
                                [snapshot(left), snapshot(right)])
    pair = result['pairs'][0]
    assert pair['both_context_dispositions_supplied_same_packet_count'] == 4
    assert pair['same_packet_same_context_label_count'] == 3
    assert pair['same_packet_different_context_label_count'] == 1
    assert pair['both_context_dispositions_supplied_different_packet_count'] == 0
    assert result['claims'][0]['distinct_recorded_label_count'] == 2
    assert result['claims'][0]['snapshot_states'] == ['requires_independent_verification', 'declined']
    assert not result['claims'][0]['all_supplied_labels_equal']
    assert pair['context_label_equality_not_private_reason_equality']
    assert not result['disposition_disagreement_semantically_resolved']


def test_equal_labels_on_different_context_budget_packets_do_not_imply_same_context(complete, journey):
    left = ledger_for(complete, 'combined')
    right = alternate(complete, journey, [[2], [1], [1, 2], []],
                      ['no_further_check_requested', 'requires_separate_source_check',
                       'requires_separate_claim_review', 'unreviewed'], budget=0)
    assert left['branch_quote_inspection_packet_sha256'] != right['branch_quote_inspection_packet_sha256']
    result = comparison.project(complete[0], complete[1], pin('index'),
                                [snapshot(left), snapshot(right)])
    pair = result['pairs'][0]
    assert pair['both_context_dispositions_supplied_different_packet_count'] == 4
    assert pair['same_packet_same_context_label_count'] == 0
    assert pair['same_packet_different_context_label_count'] == 0
    assert not result['different_context_packets_treated_as_identical']


def test_artifact_digest_groups_preserve_missing_population_and_reused_exact_inputs(complete):
    result = compare(complete, tuple(ledger.MODES))
    groups = result['artifact_identity_groups']
    claim = [row for row in groups if row['artifact'] == 'claim_review']
    selection = [row for row in groups if row['artifact'] == 'occurrence_selection']
    packet = [row for row in groups if row['artifact'] == 'context_packet']
    for group, missing, supplied in (
        (claim, [1, 3, 5], [2, 4, 6]),
        (selection, [1, 2], [3, 4, 5, 6]),
        (packet, [1, 2, 3, 4], [5, 6]),
    ):
        assert len(group) == 2
        assert group[0]['artifact_sha256'] is None
        assert group[0]['snapshot_ordinals'] == missing
        assert not group[0]['artifact_supplied']
        assert comparison.matrix.pin(group[1]['artifact_sha256'])
        assert group[1]['snapshot_ordinals'] == supplied
        assert group[1]['artifact_supplied']


def test_bounded_unretained_matches_have_no_invented_selection_labels(journey):
    report = trace(journey, 1)
    source = journey[0][3]
    left = ledger.project('baseline', report, report[provenance.PIN], source)
    right = ledger.project('selection', report, report[provenance.PIN], source,
                           selection_binding=selection_binding(report, [[1], [1], [], []]))
    result = comparison.project(report, report[provenance.PIN], pin('index'),
                                [snapshot(left), snapshot(right)])
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == len(result['occurrences']) == 4
    assert result['unretained_occurrence_count'] == 3
    assert [row['occurrence_ordinal'] for row in result['occurrences']] == [1, 1, 1, 1]
    assert result['citations'][2]['unretained_occurrence_count'] == 2
    assert result['unretained_occurrence_labels_not_inferred']


def test_explicit_zero_selection_does_not_infer_review_or_progress(journey):
    report = trace(journey)
    source = journey[0][3]
    left = ledger.project('selection', report, report[provenance.PIN], source,
                          selection_binding=selection_binding(report, [[], [], [], []]))
    right = ledger.project('selection', report, report[provenance.PIN], source,
                           selection_binding=selection_binding(report, [[2], [], [], []]))
    result = comparison.project(report, report[provenance.PIN], pin('index'),
                                [snapshot(left), snapshot(right)])
    pair = result['pairs'][0]
    assert pair['right_minus_left_counts']['inspection_selected_occurrence_count'] == 1
    assert pair['right_minus_left_counts']['inspection_selected_distinct_source_byte_count'] == 0
    assert pair['right_minus_left_counts']['recorded_context_disposition_count'] is None
    assert not result['review_progress_inferred']
    assert occurrence(result, 'T0001', 2)['snapshot_context_states'] == [
        'not_selected', 'context_review_not_supplied']


def test_private_text_and_paths_excluded(complete):
    result = compare(complete, tuple(ledger.MODES))
    raw = comparison.canonical(result)
    for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                       b'An unverified statement', b'before [MASKED] after',
                       b'Entirely omitted private artifact', b'Second retained candidate',
                       b'private suffix', b'[MASKED]'):
        assert prohibited not in raw
    assert result['private_claim_quote_context_reason_and_path_text_excluded']


def reseal(value):
    value.pop(ledger.PIN)
    value[ledger.PIN] = ledger.digest(value)
    return snapshot(value)


@pytest.mark.parametrize('mutation', [
    lambda v: v.update(branch_analysis_quote_provenance_sha256='0'*64),
    lambda v: v.update(branch_followup_analysis_return_sha256='0'*64),
    lambda v: v.update(normalized_response_bytes_sha256='0'*64),
    lambda v: v.update(original_artifact_count=99),
    lambda v: v['claims'][0].update(citation_count=99),
    lambda v: v['citations'][0].update(selected_occurrence_ordinals=[3]),
    lambda v: v['contexts'][0].update(selected_occurrence_ordinal=1),
    lambda v: v['contexts'][0].update(copied_quote_byte_count=99),
    lambda v: v['contexts'][0].update(context_private_reason_recorded=False),
    lambda v: v['sources'][1].update(inspection_selected_distinct_source_byte_count=99),
    lambda v: v['claims'][0].update(context_review_disposition_counts=dict.fromkeys(context_review.STATES, 0)),
    lambda v: v['claims'][0].update(claim_private_reason_recorded=False),
    lambda v: v.update(recorded_claim_disposition_count=99),
    lambda v: v.update(execution_authorized=True),
])
def test_resealed_inconsistent_ledger_metadata_refused(complete, mutation):
    left = ledger_for(complete, 'baseline')
    changed = deepcopy(ledger_for(complete, 'combined'))
    mutation(changed)
    with pytest.raises(ValueError):
        comparison.project(complete[0], complete[1], pin('index'), [snapshot(left), reseal(changed)])


def test_distinct_independent_ledger_pins_and_bounded_population_required(complete):
    left = ledger_for(complete, 'baseline')
    right = ledger_for(complete, 'combined')
    for supplied in ([snapshot(left)], [snapshot(left)] * 2, [snapshot(left)] * 7,
                     [snapshot(left), (right, '0'*64)]):
        with pytest.raises(ValueError):
            comparison.project(complete[0], complete[1], pin('index'), supplied)
    with pytest.raises(ValueError):
        comparison.project(complete[0], complete[1], 'bad', [snapshot(left), snapshot(right)])


@pytest.mark.parametrize('family', comparison.FAMILIES)
def test_all_pages_preserve_exact_global_denominators(complete, family):
    value = compare(complete, ('baseline', 'combined'))
    offset, rows = 0, []
    while True:
        page = comparison.page(value, value[comparison.PIN], family, offset, 1)
        assert page['snapshot_count'] == 2
        assert page['pair_count'] == 1
        assert page['claim_count'] == 2
        assert page['citation_count'] == 4
        assert page['literal_occurrence_count'] == page['retained_occurrence_count'] == 7
        assert page['original_artifact_count'] == 3
        assert all(page[key] is False for key in comparison.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == value[family]
    with pytest.raises(ValueError):
        comparison.page(value, '0'*64, family, 0, 1)
    with pytest.raises(ValueError):
        comparison.page(value, value[comparison.PIN], family, len(rows)+1, 1)


def synthetic_index(tmp_path, modes=('baseline', 'combined')):
    shared_claim = (tmp_path/'claim-choices.json', pin('claim choices'),
                    tmp_path/'claim-review.json', pin('claim review'))
    shared_selection = (tmp_path/'selection-choices.json', pin('selection choices'),
                        tmp_path/'selection-result.json', pin('selection result'))
    shared_context = (8, context.MAX_PACKAGE_BYTES,
                      tmp_path/'context-packet', pin('packet'),
                      tmp_path/'context-choices.json', pin('context choices'),
                      tmp_path/'context-review.json', pin('context review'))
    rows = []
    for i, mode in enumerate(modes):
        c, s, x = ledger.MODES[mode]
        rows.append((mode, tmp_path/('ledger-%s.json' % i), pin('ledger-%s' % i),
                     shared_claim if c else None, shared_selection if s else None,
                     shared_context if x else None))
    return comparison.index(pin('report'), rows)


def test_index_allows_exact_explicit_shared_inputs_without_assuming_independent_reviewers(tmp_path):
    value = synthetic_index(tmp_path, tuple(ledger.MODES))
    expected = comparison.digest(value)
    assert comparison.validate_index(value, expected, pin('report')) == value
    assert value['snapshots'][1]['claim'] == value['snapshots'][5]['claim']
    assert value['snapshots'][2]['selection'] == value['snapshots'][5]['selection']
    assert value['snapshots'][4]['contexts'] == value['snapshots'][5]['contexts']
    assert comparison.required_confirmations(value, expected, pin('report')) == comparison.CONFIRMATIONS
    assert comparison.required_confirmations(synthetic_index(tmp_path, ('baseline','claims')),
        comparison.digest(synthetic_index(tmp_path, ('baseline','claims'))), pin('report')) == comparison.CONFIRMATIONS[:2]


@pytest.mark.parametrize('mutation', [
    lambda v: v['snapshots'][1].update(ledger_sha256=v['snapshots'][0]['ledger_sha256']),
    lambda v: v['snapshots'][1].update(ledger_path=v['snapshots'][0]['ledger_path']),
    lambda v: v['snapshots'][1]['claim'].__setitem__(1, '0'*64),
    lambda v: v['snapshots'][1]['claim'].__setitem__(0, v['snapshots'][0]['ledger_path']),
    lambda v: v['snapshots'][1].update(ordinal=3),
    lambda v: v['snapshots'][0].update(mode='baseline'),
    lambda v: v['snapshots'][0]['claim'].__setitem__(0, 'relative.json'),
    lambda v: v['snapshots'][1].update(execution_authorized=True),
    lambda v: v['snapshots'][1]['contexts'].__setitem__(0, 513),
])
def test_index_rejects_repeated_identity_role_alias_and_inconsistent_shared_input(tmp_path, mutation):
    value = synthetic_index(tmp_path, ('claims','combined'))
    mutation(value)
    with pytest.raises(ValueError):
        comparison.validate_index(value, comparison.digest(value), pin('report'))


def test_index_refuses_nested_private_input_paths(tmp_path):
    value = synthetic_index(tmp_path)
    row = value['snapshots'][1]
    row['ledger_path'] = row['contexts'][2] + '/nested.json'
    with pytest.raises(ValueError):
        comparison.validate_index(value, comparison.digest(value), pin('report'))


@pytest.fixture
def retained_comparison(retained_ledger_inputs, tmp_path):
    args, kwargs = retained_ledger_inputs
    entries = []
    for mode in ('claims', 'combined'):
        c, s, x = ledger.MODES[mode]
        active = {key: kwargs[key] for key, enabled in
                  (('claim', c), ('selection', s), ('contexts', x)) if enabled}
        result = ledger.preview(mode, *args, **active, confirmed=True)
        path = tmp_path / ('comparison-retained-%s.json' % mode)
        ledger.retain(mode, *args, **active, target=path,
                      expected=result[ledger.PIN], confirmed=True)
        entries.append((mode, path, result[ledger.PIN],
                        active.get('claim'), active.get('selection'), active.get('contexts')))
    value = comparison.index(args[2], entries)
    index_path, index_pin = save(tmp_path/'exact-private-ledger-comparison-index.json', value)
    confirmations = comparison.required_confirmations(value, index_pin, args[2])
    return (*args, index_path, index_pin), confirmations, entries


def test_retained_comparison_replays_every_ledger_and_protects_original_sources(retained_comparison, tmp_path):
    args, confirmations, entries = retained_comparison
    with pytest.raises(ValueError):
        comparison.preview(*args, confirmations=confirmations)
    for controls in ((), confirmations[:-1], (*confirmations, confirmations[0]),
                     (*confirmations, '--execute')):
        with pytest.raises(ValueError):
            comparison.preview(*args, confirmed=True, confirmations=controls)
    result = comparison.preview(*args, confirmed=True, confirmations=confirmations)
    assert result['claim_count'] == result['citation_count'] == 1
    assert result['snapshot_count'] == 2
    assert result['snapshots'][0]['context_count'] is None
    assert result['snapshots'][1]['context_count'] == 1
    assert result['claims'][0]['snapshot_states'] == ['requires_independent_verification']*2
    target = tmp_path / 'exact-private-comparison.json'
    with pytest.raises(ValueError):
        comparison.retain(*args, target=target, expected='0'*64,
                          confirmed=True, confirmations=confirmations)
    assert not target.exists()
    assert comparison.retain(*args, target=target, expected=result[comparison.PIN],
                             confirmed=True, confirmations=confirmations) == result
    assert comparison.retain(*args, target=target, expected=result[comparison.PIN],
                             confirmed=True, confirmations=confirmations, verify=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    with pytest.raises(ValueError):
        comparison.retain(*args, target=entries[1][1], expected=result[comparison.PIN],
                          confirmed=True, confirmations=confirmations)
    entries[0][1].write_bytes(b'changed')
    with pytest.raises(ValueError):
        comparison.preview(*args, confirmed=True, confirmations=confirmations)


def test_index_description_discloses_only_required_confirmation_and_role_counts(tmp_path):
    value = synthetic_index(tmp_path, tuple(ledger.MODES))
    expected = comparison.digest(value)
    description = comparison.describe_index(value, expected, pin('report'))
    assert description['snapshot_count'] == 6
    assert description['fresh_additional_confirmation_flags'] == list(comparison.CONFIRMATIONS)
    assert description['distinct_bound_input_count'] == 13
    assert {row['role']: row['distinct_path_digest_count']
            for row in description['distinct_bound_input_counts_by_role']} == {
        'ledger': 6, 'claim_choices': 1, 'claim_review': 1, 'inspection_choices': 1,
        'inspection_result': 1, 'context_packet': 1, 'context_choices': 1, 'context_review': 1,
    }
    assert [row['bound_input_count'] for row in description['snapshots']] == [1, 3, 3, 5, 6, 8]
    assert description['base_provenance_confirmations_also_required']
    assert description['comparison_confirmation_also_required']
    assert description['underlying_ledger_files_opened'] is False
    assert description['underlying_source_chain_replayed'] is False
    assert description['confirmation_supplied_by_index'] is False
    assert str(tmp_path).encode() not in comparison.canonical(description)
    assert all(description[field] is False for field in comparison.FALSE_FIELDS)


def test_index_preview_and_dispatcher_do_not_open_unavailable_bound_artifacts(tmp_path, capsys):
    import json
    from evals import advisory_investigation as cli
    value = synthetic_index(tmp_path)
    path, expected = save(tmp_path / 'exact-private-index.json', value)
    with pytest.raises(ValueError):
        comparison.index_preview(path, expected, pin('report'))
    result = comparison.index_preview(path, expected, pin('report'), confirmed=True)
    assert result == comparison.describe_index(value, expected, pin('report'))
    argv = ['manual-evidence-profile-branch-review-ledger-comparison', 'index-preview',
            '--ledger-comparison-index', str(path), '--ledger-comparison-index-sha256', expected,
            '--quote-provenance-sha256', pin('report'), '--confirm-local']
    assert cli.main(argv) == 0
    assert capsys.readouterr().out.strip() == result[comparison.INDEX_DESCRIPTION_PIN]
    assert cli.main([*argv, '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert not any((tmp_path / ('ledger-%s.json' % i)).exists() for i in range(2))
    with pytest.raises(ValueError):
        comparison.index_preview(path, '0'*64, pin('report'), confirmed=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        comparison.index_preview(path, expected, pin('report'), confirmed=True)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_dashboard_operator as dashboard


@pytest.mark.parametrize('modes', [('baseline', 'combined'), tuple(ledger.MODES)])
def test_comparison_dashboard_metadata_only_package_and_fixed_script(complete, modes):
    import base64
    import json
    from hashlib import sha256
    result = compare(complete, modes)
    files, receipt = dashboard.project(result, result[comparison.PIN], dashboard.MAX_PACKAGE_BYTES)
    assert set(files) == set(dashboard.LIMITS)
    assert receipt['snapshot_count'] == len(modes)
    assert receipt['pair_count'] == len(list(combinations(modes, 2)))
    assert receipt['claim_count'] == 2
    assert receipt['citation_count'] == 4
    assert receipt['literal_occurrence_count'] == 7
    assert receipt['retained_occurrence_count'] == 7
    assert receipt['unretained_occurrence_count'] == 0
    assert receipt['private_metadata_embedded']
    assert not receipt['claim_quote_context_reason_and_path_text_embedded']
    assert not receipt['review_progress_inferred']
    assert not receipt['execution_authorized']
    assert not receipt['external_distribution_authorized']
    html = files[dashboard.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="dashboard-data">', 1)[1]
                      .split('</script>', 1)[0])
    assert data['report'] == result
    assert data['report_bytes_sha256'] == sha256(comparison.canonical(result)).hexdigest()
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    assert script == dashboard._script()
    script_pin = base64.b64encode(sha256(script.encode()).digest()).decode('ascii')
    assert "'sha256-" + script_pin + "'" in html
    assert "connect-src 'none'" in html
    assert receipt['fixed_script_bytes_sha256'] == sha256(script.encode()).hexdigest()
    for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                       b'An unverified statement', b'before [MASKED] after',
                       b'Entirely omitted private artifact', b'Second retained candidate',
                       b'private suffix'):
        assert prohibited not in files[dashboard.HTML]
        assert prohibited not in files[dashboard.RECEIPT]
    with pytest.raises(ValueError):
        dashboard.project(result, '0'*64, dashboard.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        dashboard.project(result, result[comparison.PIN], 1)


def test_authoritative_comparison_is_compatible_with_offline_pair_views(complete):
    import json
    import shutil
    import subprocess
    from pathlib import Path
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node required for cross-language comparison dashboard regression')
    result = compare(complete, tuple(ledger.MODES))
    files, _ = dashboard.project(result, result[comparison.PIN], dashboard.MAX_PACKAGE_BYTES)
    html = files[dashboard.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="dashboard-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(dashboard.__file__).with_name('pilot_profile_review_ledger_comparison_dashboard.js')
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const data=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const report=await api.verified(data,hash);
  const views=Object.fromEntries(['claims','citations','occurrences','evidence','sources','artifact_identity_groups','pair_source_coverage','pair_candidate_coverage']
    .map(family=>[family,api.view(report,family,1,6,'',0,1)]));
  const result={summary:Object.fromEntries(api.summary(report)),views,
    pairSummary:Object.fromEntries(api.pairSummary(report,5,6)),
    markers:api.view(report,'occurrences',1,6,'inserted marker only',0,20)};
  process.stdout.write(api.canonical(result));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    completed = subprocess.run([node, '-e', runner, str(script_path)],
        input=comparison.canonical(data), capture_output=True, check=True, timeout=30)
    value = json.loads(completed.stdout)
    assert value['summary']['Original snapshots'] == 6
    assert value['summary']['Original claims'] == 2
    assert value['summary']['Original citations'] == 4
    assert value['summary']['Retained occurrences'] == 7
    for family, view in value['views'].items():
        original_count = len(result[family])
        if family in ('pair_source_coverage', 'pair_candidate_coverage'):
            original_count = sum(row['left_snapshot_ordinal'] == 1 and row['right_snapshot_ordinal'] == 6
                                 for row in result[family])
        assert view['originalCount'] == original_count
        assert view['filteredCount'] == original_count
    assert value['views']['claims']['rows'][0][3:5] == [
        'claim review not supplied', 'requires independent verification']
    assert value['pairSummary']['Both context dispositions supplied, same packet'] == 4
    assert value['pairSummary']['Same packet, same context label'] == 4
    assert value['pairSummary']['Shared distinct source bytes'] == str(
        result['snapshots'][5]['inspection_selected_distinct_source_byte_count'])
    assert value['pairSummary']['Left-only distinct source bytes'] == '0'
    assert value['pairSummary']['Right-only distinct source bytes'] == '0'
    assert value['pairSummary']['Shared inserted marker bytes'] == '8'
    assert value['views']['pair_source_coverage']['rows'][0][1:3] == ['Not supplied', '0']
    assert value['markers']['filteredCount'] == 1
    assert value['markers']['originalCount'] == 7
    assert value['markers']['rows'][0][0:2] == ['T0001', '2']


def test_retained_comparison_dashboard_replays_all_original_ledgers_and_refuses_tampering(
        retained_comparison, tmp_path):
    args, confirmations, _ = retained_comparison
    value = comparison.preview(*args, confirmed=True, confirmations=confirmations)
    path = tmp_path / 'exact-private-comparison-for-dashboard.json'
    comparison.retain(*args, target=path, expected=value[comparison.PIN],
                      confirmed=True, confirmations=confirmations)
    dashboard_args = (args, path, value[comparison.PIN], dashboard.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        dashboard.preview(*dashboard_args, confirmations=confirmations)
    receipt = dashboard.preview(*dashboard_args, confirmed=True, confirmations=confirmations)
    root = tmp_path / 'exact-private-comparison-dashboard'
    with pytest.raises(ValueError):
        dashboard.retain(*dashboard_args, target=root, expected='0'*64,
                         confirmed=True, confirmations=confirmations)
    assert not root.exists()
    assert dashboard.retain(*dashboard_args, target=root, expected=receipt[dashboard.PIN],
                            confirmed=True, confirmations=confirmations) == receipt
    assert dashboard.retain(*dashboard_args, target=root, expected=receipt[dashboard.PIN],
                            confirmed=True, confirmations=confirmations, verify=True) == receipt
    assert str(tmp_path).encode() not in (root / dashboard.HTML).read_bytes()
    with pytest.raises(ValueError):
        dashboard.retain(*dashboard_args, target=root.parent, expected=receipt[dashboard.PIN],
                         confirmed=True, confirmations=confirmations, verify=True)
    (root/dashboard.HTML).write_bytes(b'changed')
    with pytest.raises(ValueError):
        dashboard.retain(*dashboard_args, target=root, expected=receipt[dashboard.PIN],
                         confirmed=True, confirmations=confirmations, verify=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        dashboard.preview(*dashboard_args, confirmed=True, confirmations=confirmations)


@pytest.mark.parametrize('left,right,expected', [
    ([], [], []),
    ([[0, 3]], [[3, 5]], []),
    ([[0, 3]], [[1, 4]], [[1, 3]]),
    ([[0, 5]], [[1, 2], [3, 4]], [[1, 2], [3, 4]]),
    ([[0, 3], [5, 9]], [[2, 7]], [[2, 3], [5, 7]]),
    ([[0, 3], [5, 9]], [[0, 3], [5, 9]], [[0, 3], [5, 9]]),
])
def test_exact_half_open_interval_intersection_does_not_double_count(left, right, expected):
    assert comparison._intersect(left, right) == expected
    assert comparison._intersect(right, left) == expected
    value = comparison._overlap(left, right)
    assert value['shared_distinct_byte_count'] == provenance.interval_bytes(expected)
    assert value['union_distinct_byte_count'] == (
        value['left_distinct_byte_count'] + value['right_distinct_byte_count']
        - value['shared_distinct_byte_count'])
    assert value['left_only_distinct_byte_count'] + value['shared_distinct_byte_count'] == value['left_distinct_byte_count']
    assert value['right_only_distinct_byte_count'] + value['shared_distinct_byte_count'] == value['right_distinct_byte_count']
    assert value['exact_interval_sets_equal'] is (left == right)


def test_missing_selection_is_not_zero_overlap():
    missing = comparison._overlap(None, [])
    assert missing['left_distinct_byte_count'] is None
    assert missing['right_distinct_byte_count'] == 0
    assert missing['shared_distinct_byte_count'] is None
    assert missing['union_distinct_byte_count'] is None
    assert missing['exact_interval_sets_equal'] is None
    empty = comparison._overlap([], [])
    assert empty['shared_distinct_byte_count'] == 0
    assert empty['union_distinct_byte_count'] == 0
    assert empty['exact_interval_sets_equal'] is True


@pytest.mark.parametrize('right_ordinal,shared,union', [(1, 2, 2), (2, 1, 3), (3, 0, 4)])
def test_equal_selected_byte_counts_can_have_different_exact_source_coverage(journey, right_ordinal, shared, union):
    report = trace(journey)
    source = journey[0][3]
    left = ledger.project('selection', report, report[provenance.PIN], source,
                          selection_binding=selection_binding(report, [[], [], [1], []]))
    right = ledger.project('claim-selection', report, report[provenance.PIN], source,
                           selection_binding=selection_binding(report, [[], [], [right_ordinal], []]),
                           claim_binding=claim_binding(source, ['declined', 'unreviewed']))
    result = comparison.project(report, report[provenance.PIN], pin('index'),
                                [snapshot(left), snapshot(right)])
    pair = result['pairs'][0]
    value = pair['selected_source_overlap']
    assert value['left_distinct_byte_count'] == value['right_distinct_byte_count'] == 2
    assert value['right_minus_left_distinct_byte_count'] == 0
    assert value['shared_distinct_byte_count'] == shared
    assert value['left_only_distinct_byte_count'] == value['right_only_distinct_byte_count'] == 2-shared
    assert value['union_distinct_byte_count'] == union
    assert value['exact_interval_sets_equal'] is (right_ordinal == 1)
    assert pair['selected_candidate_overlap'] == pair['selected_copied_overlap'] == value
    assert pair['selected_marker_overlap']['union_distinct_byte_count'] == 0
    assert pair['pair_overlap_compares_exact_original_coordinates_not_equal_counts']
    assert pair['pair_overlap_excludes_context_expansion_bytes']
    assert len(result['pair_source_coverage']) == 3
    assert len(result['pair_candidate_coverage']) == 2
    assert result['pair_source_coverage'][0]['selected_source_overlap']['union_distinct_byte_count'] == 0
    assert result['pair_source_coverage'][1]['selected_source_overlap'] == value
    assert result['pair_candidate_coverage'][0]['selected_candidate_overlap'] == value


def test_overlap_keeps_copied_source_and_inserted_marker_unions_separate(complete, journey):
    left = ledger_for(complete, 'combined')
    right = alternate(complete, journey, [[1, 2], [1], [], []],
                      ['declined', 'no_further_check_requested', 'requires_separate_claim_review'])
    value = comparison.project(complete[0], complete[1], pin('index'),
                               [snapshot(left), snapshot(right)])
    pair = value['pairs'][0]
    copied = pair['selected_source_overlap']
    assert copied['left_distinct_byte_count'] == len(b'before  after')+3
    assert copied['right_distinct_byte_count'] == len(b'before  after')+8
    assert copied['shared_distinct_byte_count'] == len(b'before  after')
    assert copied['left_only_distinct_byte_count'] == 3
    assert copied['right_only_distinct_byte_count'] == 8
    assert copied['union_distinct_byte_count'] == len(b'before  after')+11
    marker = pair['selected_marker_overlap']
    assert marker['left_distinct_byte_count'] == marker['right_distinct_byte_count'] == 8
    assert marker['shared_distinct_byte_count'] == marker['union_distinct_byte_count'] == 8
    assert marker['exact_interval_sets_equal'] is True
    assert pair['selected_copied_overlap'] == copied
    for field in comparison.OVERLAP_FIELDS:
        assert pair['selected_candidate_overlap'][field] == copied[field]+marker[field]


def test_pair_coverage_retains_all_original_artifacts_even_when_selection_unsupplied(complete):
    value = compare(complete, tuple(ledger.MODES))
    assert len(value['pair_source_coverage']) == 15*3
    assert len(value['pair_candidate_coverage']) == 15*2
    first = value['pairs'][0]
    assert all(x is None for x in first['selected_source_overlap'].values())
    baseline_combined = next(row for row in value['pairs']
                             if row['left_snapshot_ordinal'] == 1 and row['right_snapshot_ordinal'] == 6)
    metrics = baseline_combined['selected_source_overlap']
    assert metrics['left_distinct_byte_count'] is None
    assert metrics['right_distinct_byte_count'] > 0
    assert metrics['shared_distinct_byte_count'] is None
    assert metrics['right_only_distinct_byte_count'] is None
    assert metrics['exact_interval_sets_equal'] is None
    omitted = next(row for row in value['pair_source_coverage']
                   if row['left_snapshot_ordinal'] == 1 and row['right_snapshot_ordinal'] == 6
                   and row['artifact_ordinal'] == 1)
    assert omitted['selected_source_overlap']['right_distinct_byte_count'] == 0
    assert omitted['selected_source_overlap']['union_distinct_byte_count'] is None
