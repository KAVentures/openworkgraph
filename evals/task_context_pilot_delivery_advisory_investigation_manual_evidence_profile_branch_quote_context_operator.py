"""Materialize only explicitly selected private quote inspection contexts.

This packet is for local human inspection, not external disclosure.
Context is drawn exclusively from the exact already-masked portable
candidate. The original source chain is reproduced, but no original
unselected or masked bytes are included in output. The copied
segments of each selected quotation are independently reconstructed
from the original excerpt, and inserted markers from the verified
candidate transformation. No inspection, semantic support, source
truth, authorization or model intention is inferred.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator as excerpt
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_operator as masking
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as human_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator as inspection
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_batch as storage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_replay as replay

PREFIX = inspection.PREFIX + '-packet'
FORMAT = PREFIX + '-receipt.v1'
PACKET = PREFIX + '.v1'
PIN = 'branch_quote_inspection_packet_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_quote_inspection_packet_page_sha256'
PACKET_FILE = 'private-selected-quote-contexts.json'
RECEIPT = 'private-selected-quote-contexts-receipt.json'
MAX_CONTEXT_BYTES = 512
MAX_PACKET_BYTES = 8 * 1024 * 1024
MAX_RECEIPT_BYTES = 2 * 1024 * 1024
MAX_PACKAGE_BYTES = MAX_PACKET_BYTES + MAX_RECEIPT_BYTES
MAX_OUTPUT_TEXT_BYTES = inspection.MAX_SELECTED_OCCURRENCES * (
    returned.MAX_QUOTE_BYTES + 2 * MAX_CONTEXT_BYTES)
LIMITS = {PACKET_FILE: MAX_PACKET_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
FALSE_FIELDS = (*inspection.FALSE_FIELDS,
                'human_context_review_completed',
                'candidate_context_proves_semantic_support',
                'all_candidate_context_safe_for_disclosure_verified',
                'private_packet_distribution_authorized',
                'masked_source_bytes_restored')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _check(value, expected, key, format_name, maximum=MAX_RECEIPT_BYTES):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private selected quote context object and independent pin required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= maximum,
            'Exact nonauthorizing private selected quote context object required')
    return value


def _boundary(raw, offset):
    return 0 <= offset <= len(raw) and (offset == len(raw) or raw[offset] & 0xC0 != 0x80)


def _context(raw, start, end, context_bytes):
    """Expand only within candidate bytes, never beyond UTF-8 boundaries.

    The explicit context budget is a hard per-side byte maximum.
    Incomplete multibyte code points at a proposed boundary are
    excluded rather than expanding past the user's budget.
    """
    require(type(raw) is bytes and 0 < len(raw) <= excerpt.MAX_EXCERPT_BYTES +
            masking.MAX_RANGES_PER_EXCERPT * len(masking.MARKER.encode('ascii')),
            'Exact bounded transformed candidate bytes required')
    matrix.integer(context_bytes, 0, MAX_CONTEXT_BYTES)
    matrix.integer(start, 0, len(raw) - 1)
    matrix.integer(end, start + 1, len(raw))
    require(_boundary(raw, start) and _boundary(raw, end),
            'Selected literal quotation must align with UTF-8 boundaries')
    raw.decode('utf-8', errors='strict')
    left = max(0, start - context_bytes)
    right = min(len(raw), end + context_bytes)
    while left < start and not _boundary(raw, left):
        left += 1
    while right > end and not _boundary(raw, right):
        right -= 1
    require(0 <= left <= start < end <= right <= len(raw)
            and start - left <= context_bytes and right - end <= context_bytes,
            'Exact bounded candidate context required')
    before, quote, after = raw[left:start], raw[start:end], raw[end:right]
    require(before + quote + after == raw[left:right],
            'Exact transformed context partition required')
    return {
        'candidate_context_start_byte': left,
        'candidate_quote_start_byte': start,
        'candidate_quote_end_byte_exclusive': end,
        'candidate_context_end_byte_exclusive': right,
        'before_byte_count': len(before),
        'quote_byte_count': len(quote),
        'after_byte_count': len(after),
        'candidate_context_byte_count': right - left,
        'before_text': before.decode('utf-8', errors='strict'),
        'quote_text': quote.decode('utf-8', errors='strict'),
        'after_text': after.decode('utf-8', errors='strict'),
        'context_left_truncated_by_budget': left > 0,
        'context_right_truncated_by_budget': right < len(raw),
    }


def _proof(mapped, original, original_raw, occurrence, quote):
    """Verify every selected quote segment against exact copied/marker bytes.

    Original bytes are used only for the already-copied source segments.
    The reconstructed quote itself remains candidate text. Generated
    markers do not receive source coordinates, even when the quote
    covers only a substring of the marker.
    """
    require(type(original_raw) is bytes and type(quote) is bytes
            and original == mapped['original']
            and len(original_raw) == original['excerpt_byte_count']
            and sha256(original_raw).hexdigest() == original['excerpt_bytes_sha256'],
            'Exact original excerpt bytes required for selected copied segments')
    rebuilt = provenance._occurrence(mapped, occurrence['candidate_start_byte'], quote,
                                    occurrence['occurrence_ordinal'])
    require(rebuilt == occurrence, 'Exact selected literal occurrence changed')
    raw = mapped['candidate_raw']
    quote_start = occurrence['candidate_start_byte']
    copied = markers = 0
    pieces = []
    for segment in occurrence['segments']:
        lo = segment['candidate_start_byte']
        hi = segment['candidate_end_byte_exclusive']
        require(lo == quote_start + segment['quote_start_byte']
                and hi == quote_start + segment['quote_end_byte_exclusive']
                and hi - lo == segment['byte_count'],
                'Exact candidate/quote segment coordinates required')
        actual = raw[lo:hi]
        if segment['kind'] == 'copied_source_bytes':
            a, b = segment['original_excerpt_start_byte'], segment['original_excerpt_end_byte_exclusive']
            require(type(a) is int and type(b) is int and 0 <= a < b <= len(original_raw)
                    and b - a == hi - lo
                    and segment['source_start_byte'] == original['start_byte'] + a
                    and segment['source_end_byte_exclusive'] == original['start_byte'] + b
                    and original_raw[a:b] == actual,
                    'Exact copied quote segment must match original retained excerpt bytes')
            pieces.append(original_raw[a:b])
            copied += len(actual)
        else:
            require(segment['kind'] == 'inserted_mask_marker'
                    and all(segment[name] is None for name in (
                        'original_excerpt_start_byte', 'original_excerpt_end_byte_exclusive',
                        'source_start_byte', 'source_end_byte_exclusive')),
                    'Inserted marker segment must not acquire original source coordinates')
            # The exact marker slice was already checked by the
            # authoritative transformation and occurrence reproduction.
            pieces.append(actual)
            markers += len(actual)
    require(b''.join(pieces) == quote and copied + markers == len(quote)
            and copied == occurrence['copied_source_byte_count']
            and markers == occurrence['inserted_marker_byte_count'],
            'Exact selected quote reconstruction and byte accounting required')
    return copied, markers


def _journey(journey, report, expected):
    require(isinstance(journey, (tuple, list)) and len(journey) == 8,
            'Exact excerpt, mask, handoff, return, choices and declaration bindings required')
    provenance._check(report, expected, provenance.PIN, provenance.FORMAT)
    reproduced = provenance.project(*journey, report['occurrence_limit_per_citation'])
    require(reproduced == report and reproduced[provenance.PIN] == expected,
            'Exact original complete quotation provenance projection changed')
    original, masked, request, response, mask_choices, mask_choices_pin, declaration, declaration_pin = journey
    original_files, original_receipt, original_pin = provenance._parts(original)
    metadata, raw_rows = masking._check_packet(original_receipt, original_pin, original_files)
    originals = {row['excerpt_reference']: (row, raw)
                 for row, raw in zip(metadata, raw_rows)}
    require(len(originals) == len(metadata), 'Exact unique original excerpt identities required')
    candidate_map = provenance._candidate_map(original, masked, mask_choices, mask_choices_pin)
    portable = provenance._portable_map(masked, request, declaration, declaration_pin, candidate_map)
    response_files, response_receipt, response_pin = provenance._parts(response)
    normalized = human_review._normalized(response_receipt, response_pin, response_files)
    rows = [(claim['claim_reference'], citation) for claim in normalized['claims']
            for citation in claim['citations']]
    require(len(rows) == report['citation_count'],
            'Exact original normalized citation population required')
    return originals, portable, rows


def project(journey, report, report_pin, selected_result, selected_pin, choices,
            choices_pin, context_bytes, maximum):
    matrix.integer(context_bytes, 0, MAX_CONTEXT_BYTES)
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    inspection._check(selected_result, selected_pin, inspection.PIN, inspection.FORMAT)
    provenance._check(report, report_pin, provenance.PIN, provenance.FORMAT)
    roster = inspection.roster(report, report_pin)
    exact = inspection.project(report, report_pin, roster, roster[inspection.ROSTER_PIN],
                               choices, choices_pin)
    require(exact == selected_result and exact[inspection.PIN] == selected_pin,
            'Exact original complete inspection selection changed')
    originals, portable, normalized_rows = _journey(journey, report, report_pin)
    require(selected_result['inspection_selected_occurrence_count'] > 0,
            'At least one explicitly selected retained quotation occurrence required')
    packets, receipt_rows = [], []
    kinds = Counter()
    claim_counts, citation_counts, portable_counts = Counter(), Counter(), Counter()
    total_before = total_quote = total_after = total_copied = total_markers = 0
    for citation, choice, normalized_row in zip(report['citations'], choices['choices'], normalized_rows):
        claim_ref, returned_citation = normalized_row
        require(citation['claim_reference'] == claim_ref
                and citation['portable_reference'] == returned_citation['reference']
                and returned_citation['exact_quote_present_in_candidate'] is True
                and returned_citation['semantic_support_verified'] is False,
                'Exact normalized returned citation required')
        quote = returned_citation['quote'].encode('utf-8')
        require(len(quote) == citation['quote_byte_count'],
                'Exact normalized quotation byte count required')
        mapped = portable[citation['portable_reference']]
        original, original_raw = originals[citation['original_excerpt_reference']]
        require(mapped['original'] == original
                and mapped['candidate_reference'] == citation['candidate_reference']
                and original['artifact_ordinal'] == citation['original_artifact_ordinal'],
                'Exact original private source and portable candidate lineage required')
        for selected in choice['selected_occurrences']:
            occurrence = citation['occurrences'][selected['occurrence_ordinal'] - 1]
            require(digest(occurrence) == selected['private_occurrence_row_sha256'],
                    'Exact selected occurrence row digest required')
            copied, markers = _proof(mapped, original, original_raw, occurrence, quote)
            context = _context(mapped['candidate_raw'], occurrence['candidate_start_byte'],
                               occurrence['candidate_end_byte_exclusive'], context_bytes)
            require(context['quote_text'].encode('utf-8') == quote,
                    'Context quotation must match original normalized returned quote')
            alias = 'I%04d' % (len(packets) + 1)
            require(len(packets) < inspection.MAX_SELECTED_OCCURRENCES,
                    'Selected private quote context population exceeds budget')
            info = {
                'inspection_reference': alias,
                'citation_reference': citation['citation_reference'],
                'claim_reference': claim_ref,
                'portable_reference': citation['portable_reference'],
                'selected_occurrence_ordinal': occurrence['occurrence_ordinal'],
                'kind': occurrence['kind'],
                'copied_quote_byte_count': copied,
                'inserted_marker_quote_byte_count': markers,
                'untrusted_candidate_text': True,
                'literal_quote_reconstructed_from_exact_segments': True,
                'semantic_support_verified': False,
                'human_inspection_completion_verified': False,
            }
            packets.append({**info, **context})
            receipt_rows.append({
                **info,
                'private_occurrence_row_sha256': selected['private_occurrence_row_sha256'],
                'original_excerpt_reference': original['excerpt_reference'],
                'original_artifact_ordinal': original['artifact_ordinal'],
                'candidate_reference': mapped['candidate_reference'],
                'context_candidate_start_byte': context['candidate_context_start_byte'],
                'quote_candidate_start_byte': context['candidate_quote_start_byte'],
                'quote_candidate_end_byte_exclusive': context['candidate_quote_end_byte_exclusive'],
                'context_candidate_end_byte_exclusive': context['candidate_context_end_byte_exclusive'],
                'before_byte_count': context['before_byte_count'],
                'quote_byte_count': context['quote_byte_count'],
                'after_byte_count': context['after_byte_count'],
                'context_byte_count': context['candidate_context_byte_count'],
                'context_left_truncated_by_budget': context['context_left_truncated_by_budget'],
                'context_right_truncated_by_budget': context['context_right_truncated_by_budget'],
            })
            kinds[occurrence['kind']] += 1
            claim_counts[claim_ref] += 1
            citation_counts[citation['citation_reference']] += 1
            portable_counts[citation['portable_reference']] += 1
            total_before += context['before_byte_count']
            total_quote += context['quote_byte_count']
            total_after += context['after_byte_count']
            total_copied += copied
            total_markers += markers
            require(total_before + total_quote + total_after <= MAX_OUTPUT_TEXT_BYTES,
                    'Aggregate private context text exceeds explicit computation budget')
    require(len(packets) == selected_result['inspection_selected_occurrence_count']
            and total_copied + total_markers == total_quote
            and dict(kinds) == {kind: count for kind, count in
                                selected_result['selected_occurrence_kind_counts'].items() if count},
            'Exact complete selected occurrence and quote byte denominators required')
    packet = {
        'format': PACKET,
        'context_budget_bytes_per_side': context_bytes,
        'selected_occurrence_count': len(packets),
        'contexts': packets,
        'context_drawn_only_from_exact_transformed_portable_candidate': True,
        'all_context_text_untrusted': True,
        'original_unselected_and_masked_bytes_not_restored': True,
        'local_private_inspection_only': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    output = {PACKET_FILE: canonical(packet)}
    result = {
        'format': FORMAT,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'branch_quote_inspection_sha256': selected_pin,
        'branch_quote_inspection_roster_sha256': roster[inspection.ROSTER_PIN],
        'private_inspection_choices_bytes_sha256': choices_pin,
        'branch_followup_analysis_return_sha256': report['branch_followup_analysis_return_sha256'],
        'portable_request_bytes_sha256': report['portable_request_bytes_sha256'],
        'original_material_byte_count': report['original_material_byte_count'],
        'claim_count': report['claim_count'],
        'citation_count': report['citation_count'],
        'selected_candidate_count': report['selected_candidate_count'],
        'omitted_candidate_count': report['omitted_candidate_count'],
        'literal_occurrence_count': report['literal_occurrence_count'],
        'retained_occurrence_count': report['retained_occurrence_count'],
        'unretained_occurrence_count': report['omitted_occurrence_count'],
        'inspection_selected_occurrence_count': len(packets),
        'retained_unselected_occurrence_count': selected_result['retained_unselected_occurrence_count'],
        'context_budget_bytes_per_side': context_bytes,
        'before_text_byte_count_with_repetitions': total_before,
        'quote_text_byte_count_with_repetitions': total_quote,
        'after_text_byte_count_with_repetitions': total_after,
        'copied_quote_byte_count_with_repetitions': total_copied,
        'inserted_marker_quote_byte_count_with_repetitions': total_markers,
        'context_text_byte_count_with_repetitions': total_before + total_quote + total_after,
        'inspection_selected_distinct_source_byte_count': selected_result[
            'inspection_selected_distinct_source_byte_count'],
        'inspection_selected_distinct_candidate_byte_count': selected_result[
            'inspection_selected_distinct_candidate_byte_count'],
        'inspection_selected_distinct_marker_byte_count': selected_result[
            'inspection_selected_distinct_marker_byte_count'],
        'selected_occurrence_kind_counts': {kind: kinds[kind] for kind in provenance.KINDS},
        'claims': [{
            'claim_reference': row['claim_reference'],
            'kind': row['kind'],
            'citation_count': row['citation_count'],
            'selected_context_count': claim_counts[row['claim_reference']],
            'claim_truth_verified': False,
        } for row in report['claims']],
        'citations': [{
            'citation_reference': row['citation_reference'],
            'claim_reference': row['claim_reference'],
            'literal_occurrence_count': row['literal_occurrence_count'],
            'retained_occurrence_count': row['retained_occurrence_count'],
            'selected_context_count': citation_counts[row['citation_reference']],
            'citation_semantic_support_verified': False,
        } for row in report['citations']],
        'evidence': [{
            'portable_reference': row['portable_reference'],
            'citation_count': row['citation_count'],
            'selected_context_count': portable_counts[row['portable_reference']],
            'semantic_relevance_verified': False,
        } for row in report['evidence']],
        'contexts': receipt_rows,
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(output),
        'context_text_excluded_from_receipt': True,
        'claim_statement_and_limitation_text_excluded_from_packet': True,
        'context_contains_only_already_transformed_candidate_text': True,
        'context_expansion_excluded_from_distinct_selected_quote_coverage': True,
        'repeated_text_byte_counts_not_distinct_source_coverage': True,
        'literal_quote_segments_reconstructed_not_semantically_verified': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    check_packet(result, result[PIN], output)
    return output, result


def check_packet(receipt, expected, files):
    """Validate a retained private packet independently of its source replay.

    This checks the exact pinned file identity and structural byte
    accounting. Callers requiring authoritative original lineage must
    separately replay the full original context projection.
    """
    _check(receipt, expected, PIN, FORMAT)
    require(type(files) is dict and set(files) == set(LIMITS)
            and all(type(raw) is bytes and 0 < len(raw) <= LIMITS[name]
                    for name, raw in files.items())
            and files[RECEIPT] == canonical(receipt)
            and handoffop._manifest({PACKET_FILE: files[PACKET_FILE]}) == receipt['files'],
            'Exact complete retained private context package required')
    packet = json.loads(files[PACKET_FILE])
    matrix.exact(packet, ('format', 'context_budget_bytes_per_side', 'selected_occurrence_count',
                          'contexts', 'context_drawn_only_from_exact_transformed_portable_candidate',
                          'all_context_text_untrusted', 'original_unselected_and_masked_bytes_not_restored',
                          'local_private_inspection_only', *FALSE_FIELDS))
    require(canonical(packet) == files[PACKET_FILE] and packet['format'] == PACKET
            and all(packet[key] is False for key in FALSE_FIELDS)
            and all(packet[key] is True for key in (
                'context_drawn_only_from_exact_transformed_portable_candidate',
                'all_context_text_untrusted', 'original_unselected_and_masked_bytes_not_restored',
                'local_private_inspection_only')),
            'Exact canonical nonauthorizing private context packet required')
    budget = matrix.integer(packet['context_budget_bytes_per_side'], 0, MAX_CONTEXT_BYTES)
    require(budget == receipt['context_budget_bytes_per_side'],
            'Exact private context budget differs')
    rows = packet['contexts']
    count = matrix.integer(packet['selected_occurrence_count'], 1, inspection.MAX_SELECTED_OCCURRENCES)
    require(isinstance(rows, list) and len(rows) == count
            and isinstance(receipt['contexts'], list) and len(receipt['contexts']) == count
            and count == receipt['inspection_selected_occurrence_count'],
            'Exact original private context row population required')
    totals = Counter()
    kinds = Counter()
    selected_claims, selected_citations, selected_evidence = Counter(), Counter(), Counter()
    seen = set()
    for ordinal, (row, info) in enumerate(zip(rows, receipt['contexts']), 1):
        matrix.exact(row, (
            'inspection_reference', 'citation_reference', 'claim_reference',
            'portable_reference', 'selected_occurrence_ordinal', 'kind',
            'copied_quote_byte_count', 'inserted_marker_quote_byte_count',
            'untrusted_candidate_text', 'literal_quote_reconstructed_from_exact_segments',
            'semantic_support_verified', 'human_inspection_completion_verified',
            'candidate_context_start_byte', 'candidate_quote_start_byte',
            'candidate_quote_end_byte_exclusive', 'candidate_context_end_byte_exclusive',
            'before_byte_count', 'quote_byte_count', 'after_byte_count',
            'candidate_context_byte_count', 'before_text', 'quote_text', 'after_text',
            'context_left_truncated_by_budget', 'context_right_truncated_by_budget',
        ))
        require(row['inspection_reference'] == info['inspection_reference'] == 'I%04d' % ordinal
                and all(row[name] == info[name] for name in (
                    'citation_reference', 'claim_reference', 'portable_reference',
                    'selected_occurrence_ordinal', 'kind', 'copied_quote_byte_count',
                    'inserted_marker_quote_byte_count', 'untrusted_candidate_text',
                    'literal_quote_reconstructed_from_exact_segments', 'semantic_support_verified',
                    'human_inspection_completion_verified', 'before_byte_count',
                    'quote_byte_count', 'after_byte_count', 'context_left_truncated_by_budget',
                    'context_right_truncated_by_budget')),
                'Exact private context row metadata differs')
        require(row['untrusted_candidate_text'] is True
                and row['literal_quote_reconstructed_from_exact_segments'] is True
                and row['semantic_support_verified'] is False
                and row['human_inspection_completion_verified'] is False
                and type(row['context_left_truncated_by_budget']) is bool
                and type(row['context_right_truncated_by_budget']) is bool
                and matrix.pin(info['private_occurrence_row_sha256']),
                'Exact nonauthorizing context row and original occurrence pin required')
        occurrence = matrix.integer(row['selected_occurrence_ordinal'], 1, provenance.MAX_PER_CITATION)
        identity = (row['citation_reference'], occurrence)
        require(identity not in seen, 'Duplicate selected quotation context occurrence refused')
        seen.add(identity)
        max_candidate = excerpt.MAX_EXCERPT_BYTES + masking.MAX_RANGES_PER_EXCERPT * len(masking.MARKER)
        lo = matrix.integer(row['candidate_context_start_byte'], 0, max_candidate - 1)
        start = matrix.integer(row['candidate_quote_start_byte'], lo, max_candidate - 1)
        end = matrix.integer(row['candidate_quote_end_byte_exclusive'], start + 1, max_candidate)
        hi = matrix.integer(row['candidate_context_end_byte_exclusive'], end, max_candidate)
        require((lo, start, end, hi) == (
            info['context_candidate_start_byte'], info['quote_candidate_start_byte'],
            info['quote_candidate_end_byte_exclusive'], info['context_candidate_end_byte_exclusive']),
            'Exact retained private context coordinates differ')
        for field in ('before_text', 'quote_text', 'after_text'):
            require(type(row[field]) is str, 'Exact untrusted context text field required')
        before, quote, after = (len(row[name].encode('utf-8')) for name in (
            'before_text', 'quote_text', 'after_text'))
        require(before == matrix.integer(row['before_byte_count'], 0, budget) == start - lo
                and quote == matrix.integer(row['quote_byte_count'], 1, returned.MAX_QUOTE_BYTES) == end - start
                and after == matrix.integer(row['after_byte_count'], 0, budget) == hi - end
                and before + quote + after == hi - lo == row['candidate_context_byte_count']
                == info['context_byte_count']
                and row['context_left_truncated_by_budget'] == (lo > 0),
                'Exact context UTF-8 byte partition and bounds required')
        copied = matrix.integer(row['copied_quote_byte_count'], 0, quote)
        markers = matrix.integer(row['inserted_marker_quote_byte_count'], 0, quote)
        kind = ('mixed_copy_and_marker' if copied and markers else
                'copied_source_only' if copied else 'inserted_marker_only')
        require(copied + markers == quote and row['kind'] == kind,
                'Exact copied/inserted marker byte accounting required')
        totals.update(before=before, quote=quote, after=after, copied=copied, markers=markers)
        kinds[kind] += 1
        selected_claims[row['claim_reference']] += 1
        selected_citations[row['citation_reference']] += 1
        selected_evidence[row['portable_reference']] += 1
    require(receipt['selected_occurrence_kind_counts'] == {kind: kinds[kind] for kind in provenance.KINDS}
            and totals['before'] == receipt['before_text_byte_count_with_repetitions']
            and totals['quote'] == receipt['quote_text_byte_count_with_repetitions']
            and totals['after'] == receipt['after_text_byte_count_with_repetitions']
            and totals['copied'] == receipt['copied_quote_byte_count_with_repetitions']
            and totals['markers'] == receipt['inserted_marker_quote_byte_count_with_repetitions']
            and sum(totals[key] for key in ('before', 'quote', 'after')) ==
            receipt['context_text_byte_count_with_repetitions'] <= MAX_OUTPUT_TEXT_BYTES,
            'Exact private context aggregate text denominator required')
    for family, key, counts, denominator in (
        ('claims', 'claim_reference', selected_claims, receipt['claim_count']),
        ('citations', 'citation_reference', selected_citations, receipt['citation_count']),
        ('evidence', 'portable_reference', selected_evidence, receipt['selected_candidate_count']),
    ):
        population = receipt[family]
        require(isinstance(population, list) and len(population) == denominator
                and len({row[key] for row in population}) == denominator
                and set(counts) <= {row[key] for row in population}
                and all(row['selected_context_count'] == counts[row[key]] for row in population),
                'Exact original claim, citation and evidence denominators required')
    handoffop._bounded(files, LIMITS, receipt['maximum_package_bytes'])
    return rows


def _read_report(path, expected, maximum, checker, key, format_name):
    path = review._path(path)
    ws.private_dir(path.parent)
    raw = storage._private_bytes(path, maximum)
    require(type(raw) is bytes and 0 < len(raw) <= maximum,
            'Exact bounded private retained report required')
    value = json.loads(raw)
    require(type(value) is dict and canonical(value) == raw,
            'Exact canonical private retained report required')
    checker(value, expected, key, format_name)
    return path, raw, value


@replay.unchanged_sources
def _material(args, result_path, result_pin, context_bytes, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 5 and matrix.pin(result_pin),
            'Complete exact retained inspection result bindings required')
    matrix.integer(context_bytes, 0, MAX_CONTEXT_BYTES)
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    result_path = review._path(result_path)
    protected = [result_path, *map(review._path, extras)]
    operator._separate(protected)
    exact = inspection.result_preview(*args, confirmed=True, extras=protected)
    require(exact[inspection.PIN] == result_pin, 'Original exact retained inspection selection changed')
    exact_raw = canonical(exact)
    reviewop._repeat(result_path, exact_raw, inspection.MAX_BYTES)
    provenance_args, report_path, report_pin, choices_path, choices_pin = args
    report_path, report_raw, report = _read_report(
        report_path, report_pin, provenance.MAX_BYTES, provenance._check,
        provenance.PIN, provenance.FORMAT)
    choices_raw, choices = reviewop._read(choices_path, choices_pin, inspection.MAX_CHOICES_BYTES)
    return_args, return_root, return_pin, occurrence_limit = provenance_args
    require(occurrence_limit == report['occurrence_limit_per_citation'],
            'Exact original occurrence limit required')
    handoff_args, request_root, request_pin, _, _, _ = return_args
    mask_args, mask_root, mask_pin, declaration_path, declaration_pin, _ = handoff_args
    _, excerpt_root, excerpt_pin, mask_choices_path, mask_choices_pin, _ = mask_args
    excerpt_dir, original = provenance._snapshot(excerpt_root, excerpt.LIMITS, excerpt.RECEIPT, excerpt_pin)
    mask_dir, masked = provenance._snapshot(mask_root, masking.LIMITS, masking.RECEIPT, mask_pin)
    request_dir, request = provenance._snapshot(request_root, handoff.LIMITS, handoff.RECEIPT, request_pin)
    return_dir, response = provenance._snapshot(return_root, returned.LIMITS, returned.RECEIPT, return_pin)
    mask_choices_raw, mask_choices = reviewop._read(mask_choices_path, mask_choices_pin, masking.MAX_CHOICES_BYTES)
    declaration_raw, declaration = reviewop._read(declaration_path, declaration_pin, handoff.MAX_DECLARATION_BYTES)
    journey = (original, masked, request, response, mask_choices, mask_choices_pin,
               declaration, declaration_pin)
    output, receipt = project(journey, report, report_pin, exact, result_pin, choices,
                              choices_pin, context_bytes, maximum)
    for root, snapshot, limits in (
        (excerpt_dir, original, excerpt.LIMITS), (mask_dir, masked, masking.LIMITS),
        (request_dir, request, handoff.LIMITS), (return_dir, response, returned.LIMITS),
    ):
        handoffop._write(root, snapshot[0], limits, True)
    for path, raw, limit in (
        (report_path, report_raw, provenance.MAX_BYTES),
        (result_path, exact_raw, inspection.MAX_BYTES),
        (choices_path, choices_raw, inspection.MAX_CHOICES_BYTES),
        (mask_choices_path, mask_choices_raw, masking.MAX_CHOICES_BYTES),
        (declaration_path, declaration_raw, handoff.MAX_DECLARATION_BYTES),
    ):
        reviewop._repeat(path, raw, limit)
    return output, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local selected quote context preparation required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local context retention and independently retained preview required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _material(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact selected quote context preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def page(value, expected, family, offset, limit):
    _check(value, expected, PIN, FORMAT)
    require(family in ('claims', 'citations', 'evidence', 'contexts'),
            'Explicit private quote context page family required')
    rows = value[family]
    require(isinstance(rows, list) and len(rows) <= inspection.MAX_SELECTED_OCCURRENCES,
            'Exact bounded selected quote context metadata population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    result = {
        'format': PAGE,
        'branch_quote_inspection_packet_sha256': expected,
        'branch_quote_inspection_sha256': value['branch_quote_inspection_sha256'],
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'family': family,
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'claim_count': value['claim_count'],
        'citation_count': value['citation_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'inspection_selected_occurrence_count': value['inspection_selected_occurrence_count'],
        'retained_unselected_occurrence_count': value['retained_unselected_occurrence_count'],
        'original_material_byte_count': value['original_material_byte_count'],
        'inspection_selected_distinct_source_byte_count': value[
            'inspection_selected_distinct_source_byte_count'],
        'context_text_byte_count_with_repetitions': value['context_text_byte_count_with_repetitions'],
        'context_budget_bytes_per_side': value['context_budget_bytes_per_side'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES, 'Private context metadata page exceeds byte budget')
    return result


def _flags(p):
    inspection._flags(p, 'result')
    p.add_argument('--retained-quote-inspection-result', type=Path, required=True)
    p.add_argument('--quote-inspection-result-sha256', required=True)
    p.add_argument('--candidate-context-bytes-per-side', type=int, required=True)
    p.add_argument('--max-quote-inspection-packet-bytes', type=int, required=True)
    p.add_argument('--confirm-local-quote-context-retention', action='store_true', required=True)


def _arguments(a):
    return (inspection._arguments(a, 'result'), a.retained_quote_inspection_result,
            a.quote_inspection_result_sha256, a.candidate_context_bytes_per_side,
            a.max_quote_inspection_packet_bytes)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        _flags(p)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--quote-inspection-packet-sha256', required=True)
            p.add_argument('--family', choices=('claims', 'citations', 'evidence', 'contexts'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _arguments(a)
        if a.operation in ('export', 'verify'):
            value = retain(*args, target=a.output, expected=a.expected_sha256,
                           verify=a.operation == 'verify', confirmed=True)
        else:
            value = preview(*args, confirmed=True)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private quote context metadata disclosure required')
            value = page(value, a.quote_inspection_packet_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private selected quote context refused; inspect exact retained selection and source chain.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
