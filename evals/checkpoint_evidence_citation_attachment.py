"""Validate untrusted citation attachments to exact existing claim occurrences.

This is not a new claim schema or semantic reviewer. The original claim
roster and normalized context must be independently verified by the
caller. The attachment only binds selected existing claim identities to
exact retained measurement/predicate row digests and availability roles.
No claim text, arbitrary instruction, or action is accepted.
"""
from hashlib import sha256
import json

from . import checkpoint_evidence_citation_index as citation_index
from . import checkpoint_evidence_context as codec
from . import checkpoint_evidence_references as refs

FORMAT = 'owg.checkpoint-evidence-citation-attachment.v1'
MAX_RAW_BYTES = 128 * 1024
MAX_JSON_DEPTH = 16
MAX_RESULT_BYTES = 256 * 1024
MAX_CLAIMS = 32
MAX_CITATIONS_PER_CLAIM = 8
PURPOSES = {
    'supplied_measurement': ('measurement', True),
    'unavailable_measurement': ('measurement', False),
    'supplied_predicate': ('predicate', True),
    'unavailable_predicate': ('predicate', False),
}
TOP_FIELDS = ('format', 'claim_roster_sha256', 'normalized_context_sha256', 'claims')
CLAIM_FIELDS = ('claim_reference', 'private_claim_row_sha256', 'citations')
CITATION_FIELDS = ('kind', 'ordinal', 'row_sha256', 'purpose')


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        refs._require(key not in result, 'Duplicate JSON object key refused')
        result[key] = value
    return result


def _constant(_):
    raise ValueError('Nonfinite JSON number refused')


def _parse_ordinal_number(value):
    # The only numeric field in the attachment format is a bounded ordinal.
    # Limit integer conversion work before invoking the interpreter parser.
    refs._require(len(value) <= 7 and value.isascii() and value.isdecimal(),
                  'Bounded nonnegative JSON integer required')
    number = int(value)
    refs._require(number <= 1000000, 'Bounded nonnegative JSON integer required')
    return number


def _parse_float(_):
    raise ValueError('JSON floating-point number refused')


def _bounded_depth(text):
    """Bound nesting independently of interpreter recursion configuration."""
    depth = 0
    in_string = False
    escaped = False
    for character in text:
        if in_string:
            if escaped:
                escaped = False
            elif character == '\\':
                escaped = True
            elif character == '"':
                in_string = False
        elif character == '"':
            in_string = True
        elif character in '[{':
            depth += 1
            refs._require(depth <= MAX_JSON_DEPTH,
                          'Malformed or excessively nested citation attachment JSON')
        elif character in ']}':
            depth -= 1
            refs._require(depth >= 0,
                          'Malformed or excessively nested citation attachment JSON')


def decode(raw, expected):
    """Bind the exact original formatted UTF-8 bytes before parsing."""
    refs._require(type(raw) is bytes and 0 < len(raw) <= MAX_RAW_BYTES
                  and refs._pin(expected) and sha256(raw).hexdigest() == expected,
                  'Independent exact original citation attachment bytes required')
    try:
        text = raw.decode('utf-8', errors='strict')
        _bounded_depth(text)
        return json.loads(text,
                          object_pairs_hook=_pairs, parse_constant=_constant,
                          parse_int=_parse_ordinal_number, parse_float=_parse_float)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        # Do not echo fragments of the untrusted response in diagnostics.
        raise ValueError('Malformed or excessively nested citation attachment JSON') from None


def _roster(rows):
    refs._require(type(rows) is list and 1 <= len(rows) <= MAX_CLAIMS,
                  'Exact nonempty bounded original claim roster required')
    result = {}
    for ordinal, row in enumerate(rows, 1):
        ref = 'R%03d' % ordinal
        refs._require(type(row) is dict and row.get('claim_reference') == ref
                      and refs._pin(row.get('private_claim_row_sha256'))
                      and row.get('kind') in ('observation', 'interpretation', 'hypothesis'),
                      'Exact ordered original claim occurrence metadata required')
        result[ref] = (ordinal, row['private_claim_row_sha256'], row['kind'])
    return result


def _exact(value, fields):
    refs._require(type(value) is dict and set(value) == set(fields),
                  'Unexpected citation attachment object fields')


def _selection(value, roster_pin, context_pin, roster, target_count, target_queries):
    _exact(value, TOP_FIELDS)
    refs._require(refs._pin(roster_pin) and refs._pin(context_pin)
                  and value['format'] == FORMAT
                  and value['claim_roster_sha256'] == roster_pin
                  and value['normalized_context_sha256'] == context_pin,
                  'Exact existing claim roster and normalized context binding required')
    claims = value['claims']
    refs._require(type(claims) is list and 1 <= len(claims) <= len(roster),
                  'Explicit nonempty selected claim occurrence population required')
    selected, distinct = [], {}
    previous = 0
    for claim in claims:
        _exact(claim, CLAIM_FIELDS)
        ref = claim['claim_reference']
        refs._require(type(ref) is str and ref in roster,
                      'Attachment references an unknown original claim occurrence')
        ordinal, expected, kind = roster[ref]
        refs._require(ordinal > previous and claim['private_claim_row_sha256'] == expected,
                      'Selected claims must preserve exact original order and private row digest')
        previous = ordinal
        citations = claim['citations']
        refs._require(type(citations) is list and 1 <= len(citations) <= MAX_CITATIONS_PER_CLAIM,
                      'Explicit bounded citation population per selected claim required')
        seen = set()
        for citation in citations:
            _exact(citation, CITATION_FIELDS)
            key = citation['kind'], citation['ordinal']
            purpose = citation['purpose']
            refs._require(type(purpose) is str and purpose in PURPOSES and PURPOSES[purpose][0] == key[0],
                          'Citation purpose must match explicit reference kind')
            refs.selection([(*key, citation['row_sha256'])], target_count, target_queries)
            refs._require(refs._pin(citation['row_sha256']),
                          'Every returned citation requires a copied exact row digest')
            refs._require(key not in seen, 'Duplicate citation within one claim refused')
            seen.add(key)
            binding = citation['row_sha256'], purpose
            refs._require(key not in distinct or distinct[key] == binding,
                          'Conflicting digest or availability role for repeated citation')
            distinct[key] = binding
            refs._require(len(distinct) <= refs.MAX_REFERENCES, 'Distinct citation population exceeds bound')
        selected.append((ref, expected, kind, citations))
    return selected, distinct


def project(raw, raw_pin, roster_pin, context_pin, roster_rows,
            rows, predicates, target_count, target_queries, maximum=MAX_RESULT_BYTES):
    """Check exact references and declared availability roles, not semantics."""
    refs._integer(maximum, 1, MAX_RESULT_BYTES)
    roster = _roster(roster_rows)
    selected, distinct = _selection(decode(raw, raw_pin), roster_pin, context_pin,
                                    roster, target_count, target_queries)
    measurements = refs._index(rows, 'target_scope_ordinal', range(1, target_count+1))
    catalog = None if predicates is None else refs._index(predicates, 'query_ordinal', target_queries)
    if catalog is not None:
        refs._require(set(catalog) == set(target_queries), 'Included catalog must cover exact target predicates')
    verified = {}
    for (kind, ordinal), (expected, purpose) in distinct.items():
        table = measurements if kind == 'measurement' else catalog
        refs._require(table is not None and ordinal in table,
                      'Returned citation is outside the retained context or undisclosed catalog')
        entry = citation_index._entry(kind, ordinal, table[ordinal])
        refs._require(entry[3] == expected, 'Returned citation row digest differs')
        refs._require((entry[2] == 'supplied') is PURPOSES[purpose][1],
                      'Declared citation availability role differs from exact retained row')
        verified[kind, ordinal] = (entry[2], entry[4])
    result = []
    for ref, expected, kind, citations in selected:
        checks = []
        for citation in citations:
            status, size = verified[citation['kind'], citation['ordinal']]
            checks.append(dict(citation, retained_evidence_status=status, canonical_row_byte_count=size,
                               exact_row_digest_matched=True, declared_availability_role_matched=True))
        result.append({
            'claim_reference': ref, 'private_claim_row_sha256': expected, 'original_claim_kind': kind,
            'citation_count': len(checks), 'citations': checks,
            'semantic_support_verified': False, 'claim_truth_verified': False,
        })
    output = {
        'original_attachment_bytes_sha256': raw_pin, 'original_attachment_byte_count': len(raw),
        'claim_roster_sha256': roster_pin, 'normalized_context_sha256': context_pin,
        'original_claim_count': len(roster), 'attached_claim_count': len(result),
        'unattached_claim_count': len(roster)-len(result),
        'citation_occurrence_count': sum(row['citation_count'] for row in result),
        'distinct_citation_count': len(verified), 'claims': result,
    }
    refs._require(len(codec.canonical(output)) <= maximum,
                  'Exact citation attachment audit exceeds explicit byte budget')
    return output
