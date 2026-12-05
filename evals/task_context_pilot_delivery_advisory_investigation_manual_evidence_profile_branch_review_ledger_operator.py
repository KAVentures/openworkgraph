"""Consolidated private evidence and human-disposition ledger.

A deterministic read-only join across the original returned claims, literal
quotation provenance, optionally supplied inspection selections, and separately
recorded human claim/context dispositions. Missing review artifacts remain
distinct from explicitly unreviewed entries. Every denominator is retained,
including uncited claims, omitted matches and evidence without selected
contexts. No semantic adjudication, prioritization, authority or execution.

Pure projections require independently pinned exact inputs and reproduce each
supplied review from its original choices. The local CLI additionally replays
the complete original retained source chain before exposing any metadata.
"""
from collections import Counter, defaultdict
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as claim_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator as inspection
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_operator as context_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = provenance.PREFIX + '-private-review-ledger'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_ledger_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_ledger_page_sha256'
MAX_BYTES = 4 * 1024 * 1024
FAMILIES = ('claims', 'citations', 'evidence', 'sources', 'contexts',
            'claim_context_disposition_counts')
MODES = {
    'baseline': (False, False, False),
    'claims': (True, False, False),
    'selection': (False, True, False),
    'claim-selection': (True, True, False),
    'contexts': (False, True, True),
    'combined': (True, True, True),
}
FALSE_FIELDS = tuple(dict.fromkeys((
    *provenance.FALSE_FIELDS, *claim_review.FALSE_FIELDS, *context_review.FALSE_FIELDS,
    'review_artifact_omission_inferred_as_unreviewed',
    'claim_and_context_states_treated_as_equivalent',
    'disposition_disagreement_semantically_resolved',
    'automatic_followup_prioritized',
    'ledger_is_approved_implementation_plan',
    'ledger_is_verified_business_outcome',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private review ledger exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private review ledger and independent digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private review ledger required')
    return value


def _mode(mode, claims, selection, contexts):
    require(type(mode) is str and mode in MODES
            and MODES[mode] == (claims is not None, selection is not None, contexts is not None),
            'Explicit review ledger mode must match supplied independent review artifacts')
    return MODES[mode]


def _ordered(rows, key, population, maximum):
    require(isinstance(rows, list) and len(rows) == len(population) <= maximum
            and [row[key] for row in rows] == population
            and len(set(population)) == len(population),
            'Exact complete ordered private ledger population required')
    return {row[key]: row for row in rows}


def _nonnegative(value, maximum=provenance.MAX_TOTAL_MATCHES):
    return matrix.integer(value, 0, maximum)


def _lineage(report, pin, snapshot):
    provenance._check(report, pin, provenance.PIN, provenance.FORMAT)
    files, receipt, return_pin = provenance._parts(snapshot)
    value = claim_review.roster(receipt, return_pin, files)
    require(report['branch_followup_analysis_return_sha256'] == return_pin
            and report['branch_followup_analysis_handoff_sha256']
            == receipt['branch_followup_analysis_handoff_sha256']
            and report['portable_request_bytes_sha256'] == receipt['portable_request_bytes_sha256']
            and report['original_response_bytes_sha256'] == receipt['original_response_bytes_sha256']
            and report['response_outcome'] == receipt['response_outcome']
            and report['claim_count'] == receipt['claim_count'],
            'Exact common returned response lineage required')
    for key in ('citation_count', 'original_candidate_count', 'selected_candidate_count',
                'omitted_candidate_count', 'cited_evidence_count', 'uncited_evidence_count'):
        require(report[key] == receipt[key], 'Original returned analysis denominator changed')
    require(receipt['original_candidate_count'] ==
            receipt['selected_candidate_count'] + receipt['omitted_candidate_count']
            and receipt['selected_candidate_count'] ==
            receipt['cited_evidence_count'] + receipt['uncited_evidence_count'],
            'Exact original candidate and evidence denominators required')
    claim_ids = [row['claim_reference'] for row in value['rows']]
    claims = _ordered(report['claims'], 'claim_reference', claim_ids, handoff.MAX_OUTPUT_CLAIMS)
    citations = _ordered(report['citations'], 'citation_reference',
                         ['T%04d' % i for i in range(1, receipt['citation_count'] + 1)],
                         handoff.MAX_OUTPUT_CLAIMS * returned.MAX_CITATIONS)
    evidence_ids = [row['reference'] for row in receipt['evidence']]
    evidence = _ordered(report['evidence'], 'portable_reference', evidence_ids, handoff.MAX_CANDIDATES)
    candidate = _ordered(report['candidate_coverage'], 'portable_reference',
                         evidence_ids, handoff.MAX_CANDIDATES)
    artifact_ids = list(range(1, _nonnegative(report['original_artifact_count'], 128) + 1))
    sources = _ordered(report['source_coverage'], 'artifact_ordinal', artifact_ids, 128)
    normalized = claim_review._normalized(receipt, return_pin, files)
    flattened = [(row['claim_reference'], i, cit) for row in normalized['claims']
                 for i, cit in enumerate(row['citations'], 1)]
    require(len(flattened) == len(citations), 'Exact normalized citation population required')
    by_claim = defaultdict(list)
    by_evidence = defaultdict(list)
    by_source = defaultdict(list)
    kind_counts = Counter()
    for (ref, row), (claim_ref, ordinal, cit) in zip(citations.items(), flattened):
        require(row['claim_reference'] == claim_ref and row['citation_ordinal'] == ordinal
                and row['portable_reference'] == cit['reference']
                and row['quote_byte_count'] == len(cit['quote'].encode('utf-8'))
                and row['claim_reference'] in claims and row['portable_reference'] in evidence
                and row['original_artifact_ordinal'] in sources,
                'Exact normalized and original quote lineage required')
        require(row['candidate_reference'] == candidate[row['portable_reference']]['candidate_reference']
                and row['original_excerpt_reference']
                == candidate[row['portable_reference']]['original_excerpt_reference']
                and row['original_request_reference']
                == sources[row['original_artifact_ordinal']]['request_reference'],
                'Exact original candidate and source aliases required')
        count = _nonnegative(row['literal_occurrence_count'])
        retained = matrix.integer(row['retained_occurrence_count'], 1, provenance.MAX_PER_CITATION)
        omitted = _nonnegative(row['omitted_occurrence_count'])
        require(count == retained + omitted
                and isinstance(row['occurrences'], list) and len(row['occurrences']) == retained
                and row['unique_literal_occurrence'] == (count == 1)
                and row['omitted_occurrence_kinds_not_computed'] == (omitted > 0),
                'Exact literal and retained occurrence denominators required')
        kinds = Counter()
        for i, occurrence in enumerate(row['occurrences'], 1):
            require(occurrence['occurrence_ordinal'] == i
                    and occurrence['kind'] in provenance.KINDS
                    and occurrence['quote_byte_count'] == row['quote_byte_count']
                    and occurrence['candidate_end_byte_exclusive']
                    - occurrence['candidate_start_byte'] == row['quote_byte_count']
                    and occurrence['copied_source_byte_count']
                    + occurrence['inserted_marker_byte_count'] == row['quote_byte_count']
                    and occurrence['model_intended_occurrence_inferred'] is False
                    and occurrence['citation_semantic_support_verified'] is False,
                    'Exact nonauthorizing retained occurrence metadata required')
            kinds[occurrence['kind']] += 1
        require(row['retained_occurrence_kind_counts'] == {kind: kinds[kind] for kind in provenance.KINDS},
                'Exact original retained occurrence kind denominator required')
        kind_counts.update(kinds)
        by_claim[claim_ref].append(ref)
        by_evidence[row['portable_reference']].append(ref)
        by_source[row['original_artifact_ordinal']].append(ref)
    for row in value['rows']:
        ref = row['claim_reference']
        original = claims[ref]
        require(original['kind'] == row['kind']
                and original['citation_count'] == row['citation_count'] == len(by_claim[ref])
                and original['citation_references'] == by_claim[ref],
                'Exact original claim and citation denominator required')
        for key in ('literal_occurrence_count', 'retained_occurrence_count', 'omitted_occurrence_count'):
            require(original[key] == sum(citations[c][key] for c in by_claim[ref]),
                    'Original claim occurrence denominator changed')
    for row in receipt['evidence']:
        ref = row['reference']
        require(row['citation_count'] == evidence[ref]['citation_count'] == len(by_evidence[ref])
                and evidence[ref]['cited_at_least_once'] == bool(by_evidence[ref]),
                'Exact original portable evidence citation denominator required')
    for key in ('literal_occurrence_count', 'retained_occurrence_count', 'omitted_occurrence_count'):
        require(report[key] == sum(row[key] for row in citations.values()),
                'Exact complete original occurrence denominator required')
    require(report['retained_occurrence_kind_counts'] ==
            {kind: kind_counts[kind] for kind in provenance.KINDS},
            'Exact complete retained occurrence kind denominator required')
    for key in ('original_material_byte_count', 'selected_excerpt_source_byte_count',
                'portable_distinct_copied_source_byte_count',
                'retained_quote_distinct_copied_source_byte_count'):
        source_key = {
            'original_material_byte_count': 'original_artifact_byte_count',
            'selected_excerpt_source_byte_count': 'selected_excerpt_source_byte_count',
            'portable_distinct_copied_source_byte_count': 'portable_copied_source_byte_count',
            'retained_quote_distinct_copied_source_byte_count': 'retained_quote_distinct_copied_source_byte_count',
        }[key]
        require(report[key] == sum(row[source_key] for row in sources.values()),
                'Exact original retained source coverage denominator required')
    return value, receipt, claims, citations, evidence, candidate, sources, by_claim, by_evidence, by_source


def _claim_material(value, binding):
    if binding is None:
        return None
    require(isinstance(binding, (tuple, list)) and len(binding) == 4,
            'Exact claim review summary, choices and independent digests required')
    result, pin, choices, choices_pin = binding
    claim_review._check(result, pin, claim_review.PIN, claim_review.FORMAT)
    require(claim_review.project(value, value[claim_review.ROSTER_PIN], choices, choices_pin) == result,
            'Exact original independently supplied human claim disposition changed')
    return result


def _selection_material(report, report_pin, binding):
    if binding is None:
        return None
    require(isinstance(binding, (tuple, list)) and len(binding) == 4,
            'Exact occurrence selection summary, choices and independent digests required')
    result, pin, choices, choices_pin = binding
    inspection._check(result, pin, inspection.PIN, inspection.FORMAT)
    value = inspection.roster(report, report_pin)
    require(inspection.project(report, report_pin, value, value[inspection.ROSTER_PIN],
                               choices, choices_pin) == result,
            'Exact original independently supplied occurrence selection changed')
    return result


def _context_material(report, report_pin, selection, binding, citations):
    if binding is None:
        return None
    require(selection is not None and isinstance(binding, (tuple, list)) and len(binding) == 5,
            'Exact retained context packet, context review, choices and independent digests required')
    snapshot, result, pin, choices, choices_pin = binding
    files, receipt, receipt_pin = provenance._parts(snapshot)
    context_review._check(result, pin, context_review.PIN, context_review.FORMAT)
    packet_rows = context.check_packet(receipt, receipt_pin, files)
    require(receipt['branch_analysis_quote_provenance_sha256'] == report_pin
            and receipt['branch_quote_inspection_sha256'] == selection[inspection.PIN]
            and receipt['branch_quote_inspection_roster_sha256'] == selection['branch_quote_inspection_roster_sha256']
            and receipt['private_inspection_choices_bytes_sha256'] ==
            selection['private_inspection_choices_bytes_sha256']
            and receipt['branch_followup_analysis_return_sha256'] ==
            report['branch_followup_analysis_return_sha256']
            and receipt['portable_request_bytes_sha256'] == report['portable_request_bytes_sha256'],
            'Exact common provenance, selection and context packet lineage required')
    for key in ('literal_occurrence_count', 'retained_occurrence_count', 'unretained_occurrence_count',
                'inspection_selected_occurrence_count', 'retained_unselected_occurrence_count',
                'claim_count', 'citation_count', 'selected_candidate_count', 'omitted_candidate_count',
                'original_material_byte_count', 'inspection_selected_distinct_source_byte_count',
                'inspection_selected_distinct_candidate_byte_count',
                'inspection_selected_distinct_marker_byte_count', 'selected_occurrence_kind_counts'):
        require(receipt[key] == selection[key], 'Original selection and context denominator differs')
    selected = [(row['citation_reference'], ordinal)
                for row in selection['citations'] for ordinal in row['selected_occurrence_ordinals']]
    require(len(selected) == len(packet_rows) == len(receipt['contexts']),
            'Exact selected context population required')
    for (citation_ref, ordinal), row, metadata in zip(selected, packet_rows, receipt['contexts']):
        citation = citations[citation_ref]
        occurrence = citation['occurrences'][ordinal - 1]
        require(row['citation_reference'] == citation_ref and row['selected_occurrence_ordinal'] == ordinal
                and row['claim_reference'] == citation['claim_reference']
                and row['portable_reference'] == citation['portable_reference']
                and row['kind'] == occurrence['kind']
                and row['copied_quote_byte_count'] == occurrence['copied_source_byte_count']
                and row['inserted_marker_quote_byte_count'] == occurrence['inserted_marker_byte_count']
                and metadata['original_artifact_ordinal'] == citation['original_artifact_ordinal']
                and metadata['original_excerpt_reference'] == citation['original_excerpt_reference']
                and metadata['candidate_reference'] == citation['candidate_reference']
                and metadata['private_occurrence_row_sha256'] == digest(occurrence)
                and row['candidate_quote_start_byte'] == occurrence['candidate_start_byte']
                and row['candidate_quote_end_byte_exclusive'] == occurrence['candidate_end_byte_exclusive'],
                'Exact original selected occurrence and context identity required')
    value = context_review.roster(receipt, receipt_pin, files)
    require(context_review.project(receipt, receipt_pin, files, value,
                                   value[context_review.ROSTER_PIN], choices, choices_pin) == result,
            'Exact original independently supplied context dispositions changed')
    return result


def _summed(citation_ids, citations, key):
    return sum(citations[ref][key] for ref in citation_ids)


def _kinds(citation_ids, citations):
    result = Counter()
    for ref in citation_ids:
        result.update(citations[ref]['retained_occurrence_kind_counts'])
    return {kind: result[kind] for kind in provenance.KINDS}


def _group_counts(citation_ids, citations, selection_rows, context_by_citation):
    result = {
        'citation_count': len(citation_ids),
        'literal_occurrence_count': _summed(citation_ids, citations, 'literal_occurrence_count'),
        'retained_occurrence_count': _summed(citation_ids, citations, 'retained_occurrence_count'),
        'unretained_occurrence_count': _summed(citation_ids, citations, 'omitted_occurrence_count'),
        'retained_occurrence_kind_counts': _kinds(citation_ids, citations),
        'citation_references': list(citation_ids),
    }
    selected = None if selection_rows is None else sum(
        selection_rows[ref]['inspection_selected_occurrence_count'] for ref in citation_ids)
    selected_kinds = None
    if selection_rows is not None:
        counter = Counter()
        for ref in citation_ids:
            counter.update(selection_rows[ref]['selected_occurrence_kind_counts'])
        selected_kinds = {kind: counter[kind] for kind in provenance.KINDS}
        require(sum(selected_kinds.values()) == selected,
                'Exact selected occurrence kind denominator required')
    result.update(
        inspection_selected_occurrence_count=selected,
        retained_unselected_occurrence_count=(None if selected is None else
                                               result['retained_occurrence_count'] - selected),
        selected_occurrence_kind_counts=selected_kinds,
        occurrence_selection_artifact_supplied=selection_rows is not None,
        context_review_artifact_supplied=context_by_citation is not None,
    )
    if context_by_citation is None:
        result.update(context_count=None, context_review_disposition_counts=None,
                      explicitly_unreviewed_context_count=None, recorded_context_disposition_count=None)
    else:
        contexts = [row for ref in citation_ids for row in context_by_citation[ref]]
        counter = Counter(row['state'] for row in contexts)
        require(len(contexts) == selected, 'Exact selected context group denominator required')
        result.update(
            context_count=len(contexts),
            context_review_disposition_counts={state: counter[state] for state in context_review.STATES},
            explicitly_unreviewed_context_count=counter['unreviewed'],
            recorded_context_disposition_count=len(contexts) - counter['unreviewed'],
        )
    return result


def _claim_state(row):
    return None if row is None else row['state']


def _coverage_row(original, selection_row, source=False):
    if source:
        original_keys = ('artifact_ordinal', 'request_reference', 'original_artifact_byte_count',
                         'selected_excerpt_source_byte_count', 'portable_copied_source_byte_count',
                         'retained_quote_distinct_copied_source_byte_count',
                         'source_bytes_outside_retained_quote_union')
        selected_keys = ('inspection_selected_distinct_source_byte_count',
                         'retained_quote_source_bytes_outside_inspection_selection',
                         'original_source_bytes_outside_inspection_selection')
    else:
        original_keys = ('portable_reference', 'candidate_reference', 'original_excerpt_reference',
                         'candidate_text_byte_count', 'retained_quote_distinct_candidate_byte_count',
                         'retained_quote_distinct_copied_byte_count', 'retained_quote_distinct_marker_byte_count',
                         'candidate_bytes_outside_retained_quote_union')
        selected_keys = ('inspection_selected_distinct_candidate_byte_count',
                         'inspection_selected_distinct_copied_byte_count',
                         'inspection_selected_distinct_marker_byte_count',
                         'retained_quote_candidate_bytes_outside_inspection_selection',
                         'candidate_bytes_outside_inspection_selection')
    result = {key: original[key] for key in original_keys}
    result.update({key: None if selection_row is None else selection_row[key] for key in selected_keys})
    return result


def project(mode, report, report_pin, response_snapshot, *,
            claim_binding=None, selection_binding=None, context_binding=None):
    """Join independently retained exact artifacts; no text is included."""
    _mode(mode, claim_binding, selection_binding, context_binding)
    (claim_roster, return_receipt, claims, citations, evidence, candidate, sources,
     by_claim, by_evidence, by_source) = _lineage(report, report_pin, response_snapshot)
    claim_result = _claim_material(claim_roster, claim_binding)
    selected = _selection_material(report, report_pin, selection_binding)
    context_result = _context_material(report, report_pin, selected, context_binding, citations)
    claim_rows = None if claim_result is None else _ordered(
        claim_result['rows'], 'claim_reference', list(claims), handoff.MAX_OUTPUT_CLAIMS)
    selection_rows = None if selected is None else _ordered(
        selected['citations'], 'citation_reference', list(citations),
        handoff.MAX_OUTPUT_CLAIMS * returned.MAX_CITATIONS)
    selected_sources = None if selected is None else _ordered(
        selected['source_coverage'], 'artifact_ordinal', list(sources), 128)
    selected_candidates = None if selected is None else _ordered(
        selected['candidate_coverage'], 'portable_reference', list(evidence), handoff.MAX_CANDIDATES)
    context_rows = []
    context_by_citation = None
    if context_result is not None:
        context_by_citation = defaultdict(list)
        for row in context_result['rows']:
            ref = row['citation_reference']
            require(ref in citations and row['state'] in context_review.STATES
                    and row['claim_reference'] == citations[ref]['claim_reference']
                    and row['portable_reference'] == citations[ref]['portable_reference'],
                    'Exact context disposition and citation linkage required')
            context_by_citation[ref].append(row)
            context_rows.append({
                'inspection_reference': row['inspection_reference'],
                'claim_reference': row['claim_reference'],
                'citation_reference': ref,
                'portable_reference': row['portable_reference'],
                'original_artifact_ordinal': citations[ref]['original_artifact_ordinal'],
                'selected_occurrence_ordinal': row['selected_occurrence_ordinal'],
                'kind': row['kind'],
                'copied_quote_byte_count': row['copied_quote_byte_count'],
                'inserted_marker_quote_byte_count': row['inserted_marker_quote_byte_count'],
                'context_review_state': row['state'],
                'context_private_reason_recorded': row['private_reason_recorded'],
                'claim_review_state': _claim_state(None if claim_rows is None else claim_rows[row['claim_reference']]),
                'semantic_support_verified': False,
                'human_inspection_completion_verified': False,
            })
        require(len(context_rows) == selected['inspection_selected_occurrence_count'],
                'Exact complete context disposition population required')
    claims_out = []
    for original in claim_roster['rows']:
        ref = original['claim_reference']
        human = None if claim_rows is None else claim_rows[ref]
        counts = _group_counts(by_claim[ref], citations, selection_rows, context_by_citation)
        require(counts['citation_count'] == original['citation_count'],
                'Exact original claim citation denominator required')
        claims_out.append({
            'claim_reference': ref,
            'kind': original['kind'],
            'limitation_count': original['limitation_count'],
            'distinct_cited_evidence_count': len(original['cited_references']),
            'cited_portable_references': original['cited_references'],
            'all_supplied_quotes_present': original['all_supplied_quotes_present'],
            'has_no_supplied_citations': not counts['citation_count'],
            'claim_review_artifact_supplied': human is not None,
            'claim_review_state': _claim_state(human),
            'claim_private_reason_recorded': None if human is None else human['private_reason_recorded'],
            **counts,
            'claim_truth_verified': False,
            'semantic_support_verified': False,
        })
    citations_out = []
    for ref, row in citations.items():
        choice = None if selection_rows is None else selection_rows[ref]
        citations_out.append({
            'citation_reference': ref,
            'claim_reference': row['claim_reference'],
            'citation_ordinal': row['citation_ordinal'],
            'portable_reference': row['portable_reference'],
            'candidate_reference': row['candidate_reference'],
            'original_excerpt_reference': row['original_excerpt_reference'],
            'original_artifact_ordinal': row['original_artifact_ordinal'],
            'quote_byte_count': row['quote_byte_count'],
            'unique_literal_occurrence': row['unique_literal_occurrence'],
            'occurrence_selection_state': None if choice is None else choice['state'],
            'selected_occurrence_ordinals': None if choice is None else choice['selected_occurrence_ordinals'],
            'claim_review_state': _claim_state(None if claim_rows is None else claim_rows[row['claim_reference']]),
            **_group_counts([ref], citations, selection_rows, context_by_citation),
            'model_intended_occurrence_inferred': False,
            'citation_semantic_support_verified': False,
        })
    evidence_out = [{
        **_coverage_row(candidate[ref], None if selected_candidates is None else selected_candidates[ref]),
        'cited_at_least_once': row['cited_at_least_once'],
        **_group_counts(by_evidence[ref], citations, selection_rows, context_by_citation),
        'semantic_relevance_verified': False,
    } for ref, row in evidence.items()]
    sources_out = [{
        **_coverage_row(row, None if selected_sources is None else selected_sources[ordinal], source=True),
        **_group_counts(by_source[ordinal], citations, selection_rows, context_by_citation),
        'source_truth_verified': False,
    } for ordinal, row in sources.items()]
    cross_tab = []
    if claim_result is not None and context_result is not None:
        counter = Counter((row['claim_review_state'], row['context_review_state']) for row in context_rows)
        cross_tab = [{
            'claim_review_state': c_state,
            'context_review_state': x_state,
            'selected_context_occurrence_count': counter[c_state, x_state],
        } for c_state in claim_review.STATES for x_state in context_review.STATES]
        require(sum(row['selected_context_occurrence_count'] for row in cross_tab) == len(context_rows),
                'Exact context occurrence cross-tab denominator required')
    all_counts = _group_counts(list(citations), citations, selection_rows, context_by_citation)
    for rows in (claims_out, evidence_out, sources_out):
        for key in ('citation_count', 'literal_occurrence_count', 'retained_occurrence_count',
                    'unretained_occurrence_count', 'inspection_selected_occurrence_count',
                    'retained_unselected_occurrence_count', 'context_count',
                    'explicitly_unreviewed_context_count', 'recorded_context_disposition_count'):
            if all_counts[key] is not None:
                require(sum(row[key] for row in rows) == all_counts[key],
                        'Exact full group partition denominator required')
    return _seal({
        'format': FORMAT,
        'mode': mode,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'branch_followup_analysis_return_sha256': return_receipt[returned.PIN],
        'portable_request_bytes_sha256': report['portable_request_bytes_sha256'],
        'normalized_response_bytes_sha256': return_receipt['normalized_response_bytes_sha256'],
        'response_outcome': report['response_outcome'],
        'claim_review_artifact_supplied': claim_result is not None,
        'branch_analysis_human_review_sha256': None if claim_result is None else claim_result[claim_review.PIN],
        'occurrence_selection_artifact_supplied': selected is not None,
        'branch_quote_inspection_sha256': None if selected is None else selected[inspection.PIN],
        'context_review_artifact_supplied': context_result is not None,
        'branch_quote_context_review_sha256': None if context_result is None else context_result[context_review.PIN],
        'branch_quote_inspection_packet_sha256': None if context_result is None else context_result['branch_quote_inspection_packet_sha256'],
        'claim_count': len(claims),
        'claims_without_citations_count': sum(not row['citation_count'] for row in claims_out),
        'response_limitation_count': return_receipt['response_limitation_count'],
        'original_candidate_count': report['original_candidate_count'],
        'selected_candidate_count': report['selected_candidate_count'],
        'omitted_candidate_count': report['omitted_candidate_count'],
        'cited_evidence_count': report['cited_evidence_count'],
        'uncited_evidence_count': report['uncited_evidence_count'],
        'original_artifact_count': report['original_artifact_count'],
        'original_excerpt_count': report['original_excerpt_count'],
        'original_material_byte_count': report['original_material_byte_count'],
        'selected_excerpt_source_byte_count': report['selected_excerpt_source_byte_count'],
        'portable_distinct_copied_source_byte_count': report['portable_distinct_copied_source_byte_count'],
        'retained_quote_distinct_copied_source_byte_count': report['retained_quote_distinct_copied_source_byte_count'],
        'inspection_selected_distinct_source_byte_count': None if selected is None else selected['inspection_selected_distinct_source_byte_count'],
        'claim_review_disposition_counts': None if claim_result is None else claim_result['disposition_counts'],
        'explicitly_unreviewed_claim_count': None if claim_result is None else claim_result['explicitly_unreviewed_claim_count'],
        'recorded_claim_disposition_count': None if claim_result is None else claim_result['disposition_recorded_count'],
        'claims_without_selected_occurrences_count': None if selected is None else sum(
            not row['inspection_selected_occurrence_count'] for row in claims_out),
        **{key: val for key, val in all_counts.items() if key != 'citation_references'},
        'claims': claims_out,
        'citations': citations_out,
        'evidence': evidence_out,
        'sources': sources_out,
        'contexts': context_rows if context_result is not None else None,
        'claim_context_disposition_counts': cross_tab if claim_result is not None and context_result is not None else None,
        'null_optional_counts_mean_artifact_not_supplied': True,
        'explicitly_unreviewed_distinct_from_omitted_review_artifact': True,
        'cross_tab_counts_selected_context_occurrences_not_distinct_claims': True,
        'context_expansion_excluded_from_original_distinct_quote_coverage': True,
        'private_claim_quote_context_and_reason_text_excluded': True,
        'only_descriptive_deterministic_counts_and_recorded_dispositions': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN)


def _bindings(value, size, path_indexes, pin_indexes):
    require(isinstance(value, (tuple, list)) and len(value) == size,
            'Explicit complete independent review ledger bindings required')
    values = list(value)
    for index in path_indexes:
        values[index] = review._path(values[index])
    for index in pin_indexes:
        require(matrix.pin(values[index]), 'Independent exact retained digest required')
    return tuple(values)


def _read_binding(binding, module, key, repeat):
    choices_path, choices_pin, summary_path, summary_pin = binding
    raw, choices = reviewop._read(choices_path, choices_pin, module.MAX_CHOICES_BYTES)
    summary_path, summary_raw, summary = context._read_report(
        summary_path, summary_pin, module.MAX_BYTES, module._check, key, module.FORMAT)
    repeat.extend(((choices_path, raw, module.MAX_CHOICES_BYTES),
                   (summary_path, summary_raw, module.MAX_BYTES)))
    return summary, summary_pin, choices, choices_pin


def preview(mode, provenance_args, report_path, report_pin, *,
            claim=None, selection=None, contexts=None, confirmed=False, target=None, extras=()):
    require(confirmed is True, 'Explicit private local consolidated review ledger confirmation required')
    _mode(mode, claim, selection, contexts)
    require(isinstance(provenance_args, (tuple, list)) and len(provenance_args) == 4
            and matrix.pin(report_pin), 'Complete exact retained provenance bindings required')
    report_path = review._path(report_path)
    claim = None if claim is None else _bindings(claim, 4, (0, 2), (1, 3))
    selection = None if selection is None else _bindings(selection, 4, (0, 2), (1, 3))
    contexts = None if contexts is None else _bindings(contexts, 8, (2, 4, 6), (3, 5, 7))
    extras = list(map(review._path, extras))
    protected = [report_path, *extras]
    for binding in (claim, selection):
        if binding is not None:
            protected.extend((binding[0], binding[2]))
    if contexts is not None:
        matrix.integer(contexts[0], 0, context.MAX_CONTEXT_BYTES)
        matrix.integer(contexts[1], 1, context.MAX_PACKAGE_BYTES)
        protected.extend((contexts[2], contexts[4], contexts[6]))
    if target is not None:
        target = review._path(target)
        protected.append(target)
    operator._separate(protected)
    extras = [*extras, *([] if target is None else [target]), *([] if claim is None else [claim[0], claim[2]])]
    exact_report = exact_selection = None
    context_snapshot = None
    if contexts is not None:
        choices_path, choices_pin, selection_path, selection_pin = selection
        budget, maximum, packet_root, packet_pin, review_choices_path, _, review_result_path, _ = contexts
        inspection_args = (provenance_args, report_path, report_pin, choices_path, choices_pin)
        context_args = (inspection_args, selection_path, selection_pin, budget, maximum)
        root, files, receipt = context_review._material(
            context_args, packet_root, packet_pin,
            extras=[*extras, review_choices_path, review_result_path])
        context_snapshot = (files, receipt, packet_pin)
    elif selection is not None:
        choices_path, choices_pin, selection_path, selection_pin = selection
        exact_selection = inspection.result_preview(
            provenance_args, report_path, report_pin, choices_path, choices_pin,
            confirmed=True, extras=[*extras, selection_path])
        require(exact_selection[inspection.PIN] == selection_pin, 'Original exact retained selection changed')
    else:
        exact_report = provenance.preview(*provenance_args, confirmed=True,
                                          extras=[report_path, *extras])
        require(exact_report[provenance.PIN] == report_pin, 'Original exact retained provenance changed')
    # All source paths, optional independent branch inputs, and output
    # were included in the authoritative replay's protected population.
    _, report_raw, report = context._read_report(report_path, report_pin, provenance.MAX_BYTES,
                                                  provenance._check, provenance.PIN, provenance.FORMAT)
    if exact_report is not None:
        require(report == exact_report, 'Exact original retained provenance changed after replay')
    repeat = [(report_path, report_raw, provenance.MAX_BYTES)]
    claim_binding = None if claim is None else _read_binding(claim, claim_review, claim_review.PIN, repeat)
    selection_binding = None if selection is None else _read_binding(selection, inspection, inspection.PIN, repeat)
    if exact_selection is not None:
        require(selection_binding[0] == exact_selection, 'Exact original retained selection changed after replay')
    context_binding = None
    if contexts is not None:
        context_binding = (context_snapshot, *_read_binding(contexts[4:], context_review, context_review.PIN, repeat))
    _, return_root, return_pin, limit = provenance_args
    require(report['occurrence_limit_per_citation'] == limit,
            'Original exact retained occurrence limit differs')
    response_root, response = provenance._snapshot(return_root, returned.LIMITS, returned.RECEIPT, return_pin)
    result = project(mode, report, report_pin, response, claim_binding=claim_binding,
                     selection_binding=selection_binding, context_binding=context_binding)
    handoffop._write(response_root, response[0], returned.LIMITS, True)
    if context_snapshot is not None:
        handoffop._write(root, context_snapshot[0], context.LIMITS, True)
    for path, raw, maximum in repeat:
        reviewop._repeat(path, raw, maximum)
    return result


def retain(mode, provenance_args, report_path, report_pin, *,
           claim=None, selection=None, contexts=None, target, expected,
           verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local ledger retention and independent preview digest required')
    target = review._path(target)
    result = preview(mode, provenance_args, report_path, report_pin, claim=claim,
                     selection=selection, contexts=contexts, confirmed=True, target=target)
    require(result[PIN] == expected, 'Original exact private review ledger preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    _check(value, expected, PIN, FORMAT)
    require(family in FAMILIES, 'Explicit private ledger page family required')
    rows = value[family]
    require(rows is not None, 'Requested review family was not supplied to this ledger')
    require(isinstance(rows, list) and len(rows) <= inspection.MAX_SELECTED_OCCURRENCES,
            'Exact bounded private ledger row population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE,
        'branch_analysis_review_ledger_sha256': expected,
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'branch_followup_analysis_return_sha256': value['branch_followup_analysis_return_sha256'],
        'mode': value['mode'],
        'family': family,
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        **{key: value[key] for key in (
            'claim_review_artifact_supplied', 'occurrence_selection_artifact_supplied',
            'context_review_artifact_supplied', 'response_outcome', 'claim_count', 'citation_count',
            'literal_occurrence_count', 'retained_occurrence_count', 'unretained_occurrence_count',
            'inspection_selected_occurrence_count', 'retained_unselected_occurrence_count',
            'context_count', 'explicitly_unreviewed_claim_count', 'recorded_claim_disposition_count',
            'explicitly_unreviewed_context_count', 'recorded_context_disposition_count',
            'original_candidate_count', 'selected_candidate_count', 'omitted_candidate_count',
            'original_artifact_count', 'original_material_byte_count',
            'retained_quote_distinct_copied_source_byte_count',
            'inspection_selected_distinct_source_byte_count')},
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def _path_pair(p, path_flag, pin_flag):
    p.add_argument(path_flag, type=Path, required=True)
    p.add_argument(pin_flag, required=True)


def _flags(p, mode):
    claim, selection, contexts = MODES[mode]
    provenance._flags(p)
    _path_pair(p, '--retained-quote-provenance', '--quote-provenance-sha256')
    if selection:
        _path_pair(p, '--quote-inspection-choices', '--quote-inspection-choices-sha256')
        _path_pair(p, '--retained-quote-inspection-result', '--quote-inspection-result-sha256')
        p.add_argument('--confirm-local-quote-inspection', action='store_true', required=True)
    if contexts:
        p.add_argument('--candidate-context-bytes-per-side', type=int, required=True)
        p.add_argument('--max-quote-inspection-packet-bytes', type=int, required=True)
        _path_pair(p, '--retained-quote-context-packet', '--quote-context-packet-sha256')
        _path_pair(p, '--quote-context-review-choices', '--quote-context-review-choices-sha256')
        _path_pair(p, '--retained-quote-context-review', '--quote-context-review-sha256')
        p.add_argument('--confirm-local-quote-context-retention', action='store_true', required=True)
        p.add_argument('--confirm-local-quote-context-review', action='store_true', required=True)
    if claim:
        _path_pair(p, '--human-analysis-choices', '--human-analysis-choices-sha256')
        _path_pair(p, '--retained-human-analysis-review', '--human-analysis-review-sha256')
        p.add_argument('--confirm-local-human-analysis-review', action='store_true', required=True)
    p.add_argument('--confirm-local-review-ledger', action='store_true', required=True)


def _baseline_flags(p):
    _flags(p, 'baseline')


def _claims_flags(p):
    _flags(p, 'claims')


def _selection_flags(p):
    _flags(p, 'selection')


def _claim_selection_flags(p):
    _flags(p, 'claim-selection')


def _contexts_flags(p):
    _flags(p, 'contexts')


def _combined_flags(p):
    _flags(p, 'combined')


def _arguments(a, mode):
    has_claim, has_selection, has_contexts = MODES[mode]
    args = (mode, provenance._arguments(a), a.retained_quote_provenance, a.quote_provenance_sha256)
    kwargs = {}
    if has_claim:
        kwargs['claim'] = (a.human_analysis_choices, a.human_analysis_choices_sha256,
                           a.retained_human_analysis_review, a.human_analysis_review_sha256)
    if has_selection:
        kwargs['selection'] = (a.quote_inspection_choices, a.quote_inspection_choices_sha256,
                               a.retained_quote_inspection_result, a.quote_inspection_result_sha256)
    if has_contexts:
        kwargs['contexts'] = (a.candidate_context_bytes_per_side, a.max_quote_inspection_packet_bytes,
                              a.retained_quote_context_packet, a.quote_context_packet_sha256,
                              a.quote_context_review_choices, a.quote_context_review_choices_sha256,
                              a.retained_quote_context_review, a.quote_context_review_sha256)
    return args, kwargs


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for mode in MODES:
        for operation in ('preview', 'export', 'verify', 'page'):
            p = sub.add_parser(mode + '-' + operation, allow_abbrev=False)
            _flags(p, mode)
            if operation in ('export', 'verify'):
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
            if operation == 'page':
                p.add_argument('--review-ledger-sha256', required=True)
                p.add_argument('--family', choices=FAMILIES, required=True)
                p.add_argument('--offset', type=int, default=0)
                p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    mode, operation = a.operation.rsplit('-', 1)
    try:
        args, kwargs = _arguments(a, mode)
        if operation in ('export', 'verify'):
            value = retain(*args, **kwargs, target=a.output, expected=a.expected_sha256,
                           verify=operation == 'verify', confirmed=True)
        else:
            value = preview(*args, **kwargs, confirmed=True)
        key = PIN
        if operation == 'page':
            require(a.show_private_json, 'Explicit private review ledger metadata disclosure required')
            value = page(value, a.review_ledger_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private review ledger refused; inspect exact retained bindings and explicit mode.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
