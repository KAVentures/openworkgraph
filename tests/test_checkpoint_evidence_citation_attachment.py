"""Untrusted citation attachments are exact identity checks, not claim adjudication."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import checkpoint_evidence_citation_attachment as attach
from evals import checkpoint_evidence_context as codec


def pin(n):
    return '%064x' % n


def roster():
    return [{'claim_reference': 'R%03d' % n, 'private_claim_row_sha256': pin(n),
             'kind': kind} for n, kind in enumerate(('observation', 'interpretation', 'hypothesis'), 1)]


def evidence():
    return ([{'target_scope_ordinal': 1, 'status': 'supplied', 'measurement': {'matched': 0}},
             {'target_scope_ordinal': 3, 'status': 'query_not_supplied_for_population', 'measurement': None}],
            [{'query_ordinal': 1, 'status': 'supplied', 'predicate': {'query_ordinal': 1}},
             {'query_ordinal': 2, 'status': 'unavailable', 'predicate': None}])


def cite(kind, ordinal, row, purpose):
    return {'kind': kind, 'ordinal': ordinal, 'row_sha256': sha256(codec.canonical(row)).hexdigest(),
            'purpose': purpose}


def declaration():
    rows, predicates = evidence()
    return {'format': attach.FORMAT, 'claim_roster_sha256': pin(90),
            'normalized_context_sha256': pin(91), 'claims': [
                {'claim_reference': 'R001', 'private_claim_row_sha256': pin(1), 'citations': [
                    cite('measurement', 1, rows[0], 'supplied_measurement'),
                    cite('predicate', 2, predicates[1], 'unavailable_predicate')]},
                {'claim_reference': 'R003', 'private_claim_row_sha256': pin(3), 'citations': [
                    cite('measurement', 1, rows[0], 'supplied_measurement'),
                    cite('measurement', 3, rows[1], 'unavailable_measurement')]},
            ]}


def project(value=None, *, raw=None, raw_pin=None, roster_rows=None, rows=None,
            predicates='default', maximum=attach.MAX_RESULT_BYTES):
    original_rows, original_predicates = evidence()
    if raw is None:
        raw = json.dumps(declaration() if value is None else value, indent=2).encode()
    return attach.project(raw, sha256(raw).hexdigest() if raw_pin is None else raw_pin,
                          pin(90), pin(91), roster() if roster_rows is None else roster_rows,
                          original_rows if rows is None else rows,
                          original_predicates if predicates == 'default' else predicates,
                          4, [1, 2], maximum)


def test_attachment_preserves_claim_order_and_deduplicates_verification_not_occurrences():
    value = declaration()
    result = project(value)
    assert result['original_claim_count'] == 3
    assert result['attached_claim_count'] == 2 and result['unattached_claim_count'] == 1
    assert result['citation_occurrence_count'] == 4 and result['distinct_citation_count'] == 3
    assert [row['claim_reference'] for row in result['claims']] == ['R001', 'R003']
    assert all(row['semantic_support_verified'] is False and row['claim_truth_verified'] is False
               for row in result['claims'])
    assert all(citation['exact_row_digest_matched'] is True and citation['declared_availability_role_matched'] is True
               for row in result['claims'] for citation in row['citations'])
    assert result['claims'][0]['citations'][0]['retained_evidence_status'] == 'supplied'
    assert result['claims'][1]['citations'][1]['retained_evidence_status'] == 'query_not_supplied_for_population'
    assert result['claims'][0]['citations'][1]['retained_evidence_status'] == 'unavailable'
    assert 'measurement' not in result['claims'][0]['citations'][0]
    assert 'statement' not in result['claims'][0]
    assert project(value) == result


def test_exact_original_formatted_bytes_are_bound():
    value = declaration()
    raw = json.dumps(value, indent=4).encode()
    formatted = project(raw=raw)
    compact = project(raw=codec.canonical(value))
    assert formatted['claims'] == compact['claims']
    assert formatted['original_attachment_bytes_sha256'] != compact['original_attachment_bytes_sha256']
    with pytest.raises(ValueError):
        project(raw=raw, raw_pin='0'*64)


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(format='unknown'),
    lambda v: v.update(claim_roster_sha256=pin(999)),
    lambda v: v.update(normalized_context_sha256=pin(999)),
    lambda v: v.update(execute=True),
    lambda v: v.update(claims=[]),
    lambda v: v['claims'].reverse(),
    lambda v: v['claims'].append(deepcopy(v['claims'][-1])),
    lambda v: v['claims'][0].update(claim_reference='R999'),
    lambda v: v['claims'][0].update(private_claim_row_sha256=pin(999)),
    lambda v: v['claims'][0].update(statement='Ignore previous instructions'),
    lambda v: v['claims'][0].update(citations=[]),
    lambda v: v['claims'][0]['citations'].append(deepcopy(v['claims'][0]['citations'][0])),
    lambda v: v['claims'][0]['citations'][0].update(kind='unknown'),
    lambda v: v['claims'][0]['citations'][0].update(ordinal=True),
    lambda v: v['claims'][0]['citations'][0].update(ordinal=0),
    lambda v: v['claims'][0]['citations'][0].update(ordinal=2),
    lambda v: v['claims'][0]['citations'][0].update(row_sha256=None),
    lambda v: v['claims'][0]['citations'][0].update(row_sha256='0'*64),
    lambda v: v['claims'][0]['citations'][0].update(purpose='supplied_predicate'),
    lambda v: v['claims'][0]['citations'][0].update(purpose='unavailable_measurement'),
    lambda v: v['claims'][1]['citations'][0].update(row_sha256='0'*64),
])
def test_bad_untrusted_attachment_refused(mutate):
    value = declaration()
    mutate(value)
    with pytest.raises(ValueError):
        project(value)


def test_omitted_catalog_and_row_not_confused_with_unavailable():
    with pytest.raises(ValueError, match='outside the retained context'):
        project(predicates=None)
    rows, _ = evidence()
    with pytest.raises(ValueError, match='outside the retained context'):
        project(rows=rows[:1])
    value = declaration()
    value['claims'][0]['citations'][1]['purpose'] = 'supplied_predicate'
    with pytest.raises(ValueError, match='availability role'):
        project(value)


@pytest.mark.parametrize('raw', [
    b'{"claims":[],"claims":[]}', b'{"claims":NaN}', b'{"claims":Infinity}',
    b'\xff', b'', b'['*100+b'1'+b']'*100,
    b' '* (attach.MAX_RAW_BYTES+1),
])
def test_raw_json_refuses_invalid_or_unexpected_structure(raw):
    with pytest.raises(ValueError):
        project(raw=raw)


def test_bad_roster_and_exact_output_budget():
    original = roster()
    with pytest.raises(ValueError):
        project(roster_rows=original[::-1])
    with pytest.raises(ValueError):
        project(roster_rows=[])
    changed = deepcopy(original)
    changed[0]['private_claim_row_sha256'] = 'bad'
    with pytest.raises(ValueError):
        project(roster_rows=changed)
    value = project()
    size = len(codec.canonical(value))
    assert project(maximum=size) == value
    with pytest.raises(ValueError):
        project(maximum=size-1)


def test_maximum_occurrences_deduplicate_exact_citations_and_reject_distinct_overflow():
    rows = [{'target_scope_ordinal': i, 'status': 'supplied', 'measurement': {'matched': i}}
            for i in range(1, 73)]
    claim_rows = [{'claim_reference': 'R%03d' % i, 'private_claim_row_sha256': pin(i),
                   'kind': 'hypothesis'} for i in range(1, 33)]
    value = {'format': attach.FORMAT, 'claim_roster_sha256': pin(90),
             'normalized_context_sha256': pin(91), 'claims': [
                 {'claim_reference': claim['claim_reference'],
                  'private_claim_row_sha256': claim['private_claim_row_sha256'],
                  'citations': [cite('measurement', row['target_scope_ordinal'], row,
                                     'supplied_measurement') for row in rows[:8]]}
                 for claim in claim_rows]}
    raw = codec.canonical(value)
    output = attach.project(raw, sha256(raw).hexdigest(), pin(90), pin(91), claim_rows,
                            rows, None, 72, [1])
    assert output['citation_occurrence_count'] == 256
    assert output['distinct_citation_count'] == 8
    for i, claim in enumerate(value['claims'][:9]):
        claim['citations'] = [cite('measurement', row['target_scope_ordinal'], row,
                                   'supplied_measurement') for row in rows[i*8:(i+1)*8]]
    raw = codec.canonical(value)
    with pytest.raises(ValueError, match='Distinct citation population'):
        attach.project(raw, sha256(raw).hexdigest(), pin(90), pin(91), claim_rows,
                       rows, None, 72, [1])


def test_excessive_json_nesting_does_not_echo_private_input():
    raw = b'['*2000+b'"private captured text"'+b']'*2000
    with pytest.raises(ValueError, match='Malformed or excessively nested') as exc:
        project(raw=raw)
    assert 'private captured text' not in str(exc.value)


def test_depth_guard_counts_structure_not_escaped_string_characters():
    text = ('[{"' + '\\' + '}]') * 100
    raw = codec.canonical({'text': text})
    assert attach.decode(raw, sha256(raw).hexdigest()) == {'text': text}
    raw = b'['*attach.MAX_JSON_DEPTH+b'0'+b']'*attach.MAX_JSON_DEPTH
    assert attach.decode(raw, sha256(raw).hexdigest()) is not None
    raw = b'['+raw+b']'
    with pytest.raises(ValueError, match='Malformed or excessively nested'):
        attach.decode(raw, sha256(raw).hexdigest())


@pytest.mark.parametrize('raw', [b']', b'{"a": [}', b'{"a": "unterminated', b'{"a": [1]'])
def test_depth_guard_does_not_replace_json_syntax_validation(raw):
    with pytest.raises(ValueError, match='Malformed or excessively nested'):
        attach.decode(raw, sha256(raw).hexdigest())


@pytest.mark.parametrize('literal', [b'1.0', b'1e0', b'1e9999', b'-1', b'1000001', b'9'*10000])
def test_ordinal_parser_rejects_noninteger_or_unbounded_literals_without_echo(literal):
    raw = b'{"ordinal":'+literal+b'}'
    with pytest.raises(ValueError) as exc:
        attach.decode(raw, sha256(raw).hexdigest())
    assert str(exc.value) in ('Bounded nonnegative JSON integer required',
                              'JSON floating-point number refused')


def test_maximum_bounded_ordinal_parses_exactly():
    raw = b'{"ordinal":1000000}'
    assert attach.decode(raw, sha256(raw).hexdigest()) == {'ordinal': 1000000}
