"""Prepare copyable citation identities from verified local metadata.

A workset is an explicit bounded selection, not a claim interpretation
or permission to disclose. It contains no claim text, measurement values,
predicate definitions, or provider instructions. The caller must verify
the original context and private claim roster independently.
"""
from . import checkpoint_evidence_citation_attachment as attachment
from . import checkpoint_evidence_citation_index as citation_index
from . import checkpoint_evidence_context as codec
from . import checkpoint_evidence_references as refs

FORMAT = 'owg.checkpoint-evidence-citation-workset.v1'
MAX_BYTES = 128 * 1024
COPY_FIELDS = ('kind', 'ordinal', 'row_sha256', 'purpose')


def prepare(roster_pin, context_pin, roster_rows, rows, predicates,
            target_count, target_queries, selected_claims, selected_references,
            maximum=MAX_BYTES):
    """Build exact copyable claim and citation identities, never a draft claim."""
    refs._integer(maximum, 1, MAX_BYTES)
    refs._require(refs._pin(roster_pin) and refs._pin(context_pin),
                  'Exact claim roster and normalized context digests required')
    roster = attachment._roster(roster_rows)
    refs._require(isinstance(selected_claims, (tuple, list))
                  and 1 <= len(selected_claims) <= len(roster),
                  'Explicit nonempty selected claim occurrence population required')
    claims = []
    previous = 0
    for ref in selected_claims:
        refs._require(type(ref) is str and ref in roster,
                      'Unknown selected claim occurrence')
        ordinal, pin, kind = roster[ref]
        refs._require(ordinal > previous, 'Selected claims must preserve exact original order')
        previous = ordinal
        claims.append({'claim_reference': ref, 'private_claim_row_sha256': pin,
                       'original_claim_kind': kind})
    requests = refs.selection(selected_references, target_count, target_queries)
    measurements = refs._index(rows, 'target_scope_ordinal', range(1, target_count+1))
    catalog = None if predicates is None else refs._index(predicates, 'query_ordinal', target_queries)
    if catalog is not None:
        refs._require(set(catalog) == set(target_queries), 'Included catalog must cover exact target predicates')
    citations = []
    for kind, ordinal, expected in requests:
        table = measurements if kind == 'measurement' else catalog
        refs._require(table is not None and ordinal in table,
                      'Selected citation is outside retained context or undisclosed catalog')
        entry = citation_index._entry(kind, ordinal, table[ordinal])
        refs._require(expected is None or expected == entry[3],
                      'Independently expected selected citation digest differs')
        purpose = ('supplied_' if entry[2] == 'supplied' else 'unavailable_')+kind
        citations.append({'kind': kind, 'ordinal': ordinal, 'row_sha256': entry[3],
                          'purpose': purpose, 'retained_evidence_status': entry[2],
                          'canonical_row_byte_count': entry[4],
                          'independent_row_digest_matched': None if expected is None else True})
    result = {
        'format': FORMAT,
        'attachment_format': attachment.FORMAT,
        'claim_roster_sha256': roster_pin,
        'normalized_context_sha256': context_pin,
        'original_claim_count': len(roster),
        'selected_claim_count': len(claims),
        'unselected_claim_count': len(roster)-len(claims),
        'selected_distinct_citation_count': len(citations),
        'maximum_citations_per_claim': attachment.MAX_CITATIONS_PER_CLAIM,
        'maximum_distinct_citations': refs.MAX_REFERENCES,
        'claims': claims,
        'citations': citations,
        'claim_text_included': False,
        'measurement_values_included': False,
        'predicate_definitions_included': False,
        'semantic_support_verified': False,
        'claim_truth_verified': False,
        'external_disclosure_authorized': False,
    }
    refs._require(len(codec.canonical(result)) <= maximum,
                  'Exact citation workset exceeds explicit byte budget')
    return result


def constrain(audit, workset):
    """Require a validated attachment audit to stay inside its exact workset.

    The caller must reproduce and independently pin the workset before
    invoking this check. Subsets are allowed; unselected claims and rows
    are never implicitly approved. This function checks identities only.
    """
    refs._require(audit['claim_roster_sha256'] == workset['claim_roster_sha256']
                  and audit['normalized_context_sha256'] == workset['normalized_context_sha256'],
                  'Attachment audit does not bind exact citation workset sources')
    claims = {row['claim_reference']: row['private_claim_row_sha256'] for row in workset['claims']}
    citations = {(row['kind'], row['ordinal']): tuple(row[field] for field in COPY_FIELDS)
                 for row in workset['citations']}
    for row in audit['claims']:
        ref = row['claim_reference']
        refs._require(ref in claims and row['private_claim_row_sha256'] == claims[ref],
                      'Attached claim occurrence is outside selected citation workset')
        for citation in row['citations']:
            key = citation['kind'], citation['ordinal']
            refs._require(key in citations and tuple(citation[field] for field in COPY_FIELDS) == citations[key],
                          'Attached citation is outside selected citation workset')
    return {
        'workset_selected_claim_count': workset['selected_claim_count'],
        'workset_selected_distinct_citation_count': workset['selected_distinct_citation_count'],
        'all_attached_claims_within_selected_workset': True,
        'all_attached_citations_within_selected_workset': True,
        'workset_selection_is_semantic_support': False,
        'workset_selection_authorizes_external_disclosure': False,
    }
