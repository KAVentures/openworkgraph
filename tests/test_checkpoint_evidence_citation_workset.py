"""Dependency-free tests of exact copyable citation selection and returned scope."""
from copy import deepcopy
from hashlib import sha256
import pytest

from evals import checkpoint_evidence_citation_workset as workset
from evals import checkpoint_evidence_citation_attachment as attachment
from evals import checkpoint_evidence_context as codec


def pin(i):
    return '%064x' % i


def sources():
    roster = [{'claim_reference': 'R%03d' % i, 'private_claim_row_sha256': pin(i),
               'kind': kind} for i, kind in enumerate(
                   ('observation', 'interpretation', 'hypothesis'), 1)]
    rows = [
        {'target_scope_ordinal': 1, 'status': 'supplied', 'measurement': {'matched': 2}},
        {'target_scope_ordinal': 3, 'status': 'query_not_supplied_for_population', 'measurement': None},
        {'target_scope_ordinal': 4, 'status': 'supplied', 'measurement': {'matched': 9}},
    ]
    predicates = [
        {'query_ordinal': 2, 'status': 'supplied', 'predicate': {'name': 'private'}},
        {'query_ordinal': 5, 'status': 'unavailable', 'predicate': None},
    ]
    return roster, rows, predicates


def prepare(claims=None, references=None, *, source=None, maximum=workset.MAX_BYTES):
    roster, rows, predicates = source if source is not None else sources()
    return workset.prepare(pin(90), pin(91), roster, rows, predicates, 4, [2, 5],
                           ['R001', 'R003'] if claims is None else claims,
                           [('measurement', 3, None), ('predicate', 2, None)]
                           if references is None else references, maximum)


def raw_attachment(claims):
    return codec.canonical({'format': attachment.FORMAT, 'claim_roster_sha256': pin(90),
                            'normalized_context_sha256': pin(91), 'claims': claims})


def audit(claims):
    roster, rows, predicates = sources()
    raw = raw_attachment(claims)
    return attachment.project(raw, sha256(raw).hexdigest(), pin(90), pin(91),
                              roster, rows, predicates, 4, [2, 5])


def chosen_claim(ref, citation):
    return {'claim_reference': ref, 'private_claim_row_sha256': pin(int(ref[1:])),
            'citations': [{field: citation[field] for field in workset.COPY_FIELDS}]}


def test_preparation_preserves_exact_order_and_no_evidence_values():
    result = prepare()
    assert result['format'] == workset.FORMAT
    assert result['attachment_format'] == attachment.FORMAT
    assert result['claim_roster_sha256'] == pin(90)
    assert result['normalized_context_sha256'] == pin(91)
    assert result['original_claim_count'] == 3
    assert result['selected_claim_count'] == 2
    assert result['unselected_claim_count'] == 1
    assert [row['claim_reference'] for row in result['claims']] == ['R001', 'R003']
    assert [row['original_claim_kind'] for row in result['claims']] == ['observation', 'hypothesis']
    assert [row['purpose'] for row in result['citations']] == [
        'unavailable_measurement', 'supplied_predicate']
    roster, rows, predicates = sources()
    assert result['citations'][0]['row_sha256'] == sha256(codec.canonical(rows[1])).hexdigest()
    assert result['citations'][1]['row_sha256'] == sha256(codec.canonical(predicates[0])).hexdigest()
    assert result['citations'][0]['canonical_row_byte_count'] == len(codec.canonical(rows[1]))
    for flag in ('claim_text_included', 'measurement_values_included',
                 'predicate_definitions_included', 'semantic_support_verified',
                 'claim_truth_verified', 'external_disclosure_authorized'):
        assert result[flag] is False
    assert b'"matched"' not in codec.canonical(result)
    assert b'"name":"private"' not in codec.canonical(result)


def test_lookup_and_independent_digest_are_distinct():
    unpinned = prepare()
    expected = unpinned['citations'][0]['row_sha256']
    result = prepare(references=[('measurement', 3, expected)])
    assert result['citations'][0]['independent_row_digest_matched'] is True
    assert unpinned['citations'][0]['independent_row_digest_matched'] is None
    with pytest.raises(ValueError, match='expected selected citation digest differs'):
        prepare(references=[('measurement', 3, pin(999))])


@pytest.mark.parametrize('claims', [[], ['R000'], ['R004'], ['R002', 'R001'],
                                    ['R001', 'R001'], [1], ['R001', None], 'R001'])
def test_invalid_or_noncanonical_claim_selection_refused(claims):
    with pytest.raises(ValueError):
        prepare(claims=claims)


@pytest.mark.parametrize('references', [[], [('measurement', 2, None)], [('measurement', 5, None)],
    [('predicate', 1, None)], [('predicate', True, None)], [('unknown', 1, None)],
    [('measurement', 1, None), ('measurement', 1, None)], [('measurement', 1, 'wrong')]])
def test_invalid_or_omitted_reference_refused(references):
    with pytest.raises(ValueError):
        prepare(references=references)


def test_undisclosed_predicate_catalog_is_not_unavailable():
    roster, rows, _ = sources()
    with pytest.raises(ValueError, match='undisclosed catalog'):
        prepare(source=(roster, rows, None))
    result = prepare(source=(roster, rows, None), references=[('measurement', 1, None)])
    assert result['citations'][0]['purpose'] == 'supplied_measurement'


def test_unavailable_predicate_selection_is_exact_retained_status():
    result = prepare(references=[('predicate', 5, None)])
    assert result['citations'][0]['purpose'] == 'unavailable_predicate'
    assert result['citations'][0]['retained_evidence_status'] == 'unavailable'


def test_workset_and_audit_allow_selected_subsets_only():
    result = prepare()
    checked = audit([chosen_claim('R003', result['citations'][1])])
    constrained = workset.constrain(checked, result)
    assert constrained['workset_selected_claim_count'] == 2
    assert constrained['workset_selected_distinct_citation_count'] == 2
    assert constrained['all_attached_claims_within_selected_workset'] is True
    assert constrained['all_attached_citations_within_selected_workset'] is True
    assert constrained['workset_selection_is_semantic_support'] is False
    assert constrained['workset_selection_authorizes_external_disclosure'] is False


def test_reject_valid_audit_outside_selected_claim_or_row():
    result = prepare()
    outside_claim = audit([chosen_claim('R002', result['citations'][0])])
    with pytest.raises(ValueError, match='outside selected citation workset'):
        workset.constrain(outside_claim, result)
    other = prepare(references=[('measurement', 4, None)])
    outside_row = audit([chosen_claim('R001', other['citations'][0])])
    with pytest.raises(ValueError, match='outside selected citation workset'):
        workset.constrain(outside_row, result)


def test_source_and_citation_identity_binding():
    result = prepare()
    checked = audit([chosen_claim('R001', result['citations'][0])])
    for key in ('claim_roster_sha256', 'normalized_context_sha256'):
        changed = deepcopy(checked)
        changed[key] = pin(888)
        with pytest.raises(ValueError, match='exact citation workset sources'):
            workset.constrain(changed, result)
    changed = deepcopy(checked)
    changed['claims'][0]['citations'][0]['row_sha256'] = pin(888)
    with pytest.raises(ValueError, match='outside selected citation workset'):
        workset.constrain(changed, result)


def test_exact_budget_and_deterministic_output():
    result = prepare()
    exact = len(codec.canonical(result))
    assert prepare(maximum=exact) == result
    with pytest.raises(ValueError, match='byte budget'):
        prepare(maximum=exact-1)
    with pytest.raises(ValueError):
        prepare(maximum=workset.MAX_BYTES+1)
    assert prepare() == result


def test_full_bounded_reference_population():
    roster, _, _ = sources()
    rows = [{'target_scope_ordinal': i, 'status': 'supplied', 'measurement': {'matched': i}}
            for i in range(1, 66)]
    selected = [('measurement', i, None) for i in range(1, 65)]
    result = workset.prepare(pin(90), pin(91), roster, rows, None, 65, [2],
                             ['R001'], selected)
    assert result['selected_distinct_citation_count'] == 64
    with pytest.raises(ValueError, match='bounded evidence reference population'):
        workset.prepare(pin(90), pin(91), roster, rows, None, 65, [2],
                        ['R001'], selected+[('measurement', 65, None)])
