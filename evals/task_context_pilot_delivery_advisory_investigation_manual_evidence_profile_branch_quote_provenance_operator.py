"""Trace literal returned quotations through exact retained text transformations.

The authoritative local replay first reproduces the original request,
response, masking choices and private source chain. This projection
enumerates literal quote occurrences in the supplied candidate text,
then maps each retained occurrence to copied original byte intervals
or inserted masking marker bytes. It never infers which occurrence
the model intended, checks semantic support, or verifies a source fact.

All outputs are private provenance metadata. Original source identities
and positions are not suitable for external disclosure. Masked bytes
are not read into the trace, and inserted markers never acquire source
coordinates. Overlapping matches are counted separately.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator as excerpt
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_operator as masking
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as human_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_batch as storage
from . import task_context_pilot_workspace as ws

PREFIX = handoff.PREFIX + '-quote-provenance'
FORMAT = PREFIX + '-report.v1'
PIN = 'branch_analysis_quote_provenance_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_quote_provenance_page_sha256'
MAX_BYTES = 4 * 1024 * 1024
MAX_PER_CITATION = 16
MAX_RETAINED_SEGMENTS = 16384
MAX_TOTAL_MATCHES = 1000000
MAX_INTERVALS = MAX_RETAINED_SEGMENTS
KINDS = ('copied_source_only', 'inserted_marker_only', 'mixed_copy_and_marker')
FALSE_FIELDS = (
    'claim_truth_verified', 'citation_semantic_support_verified',
    'source_truth_verified', 'source_system_accessed',
    'model_identity_verified', 'model_intended_occurrence_inferred',
    'occurrence_selection_is_model_attribution',
    'masking_proves_redaction', 'external_distribution_authorized',
    'provider_transmission_verified', 'execution_authorized',
    'workflow_completion_verified', 'profile_modified',
    'atomic_source_snapshot_verified',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private quote provenance exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private provenance object and independently retained digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private quote provenance object required')
    return value


def _parts(snapshot):
    require(isinstance(snapshot, (tuple, list)) and len(snapshot) == 3,
            'Exact retained files, receipt and independent report digest required')
    files, receipt, pin = snapshot
    require(type(files) is dict and type(receipt) is dict and matrix.pin(pin),
            'Exact retained package snapshot required')
    return files, receipt, pin


def _copy_segment(segments, original, start, end, output_start):
    if start == end:
        return output_start
    require(0 <= start < end <= original['excerpt_byte_count'],
            'Exact original excerpt copy bounds required')
    length = end - start
    segments.append({
        'kind': 'copied_source_bytes',
        'candidate_start_byte': output_start,
        'candidate_end_byte_exclusive': output_start + length,
        'original_excerpt_start_byte': start,
        'original_excerpt_end_byte_exclusive': end,
        'source_start_byte': original['start_byte'] + start,
        'source_end_byte_exclusive': original['start_byte'] + end,
    })
    return output_start + length


def _marker_segment(segments, output_start):
    end = output_start + len(masking.MARKER.encode('ascii'))
    segments.append({
        'kind': 'inserted_mask_marker',
        'candidate_start_byte': output_start,
        'candidate_end_byte_exclusive': end,
        'original_excerpt_start_byte': None,
        'original_excerpt_end_byte_exclusive': None,
        'source_start_byte': None,
        'source_end_byte_exclusive': None,
    })
    return end


def _segments(original, raw, choice, candidate):
    """Build disjoint exact byte mapping; do not map generated marker bytes."""
    require(type(raw) is bytes and type(candidate) is bytes
            and len(raw) == original['excerpt_byte_count']
            and sha256(raw).hexdigest() == original['excerpt_bytes_sha256'],
            'Exact original excerpt bytes required')
    require(choice['excerpt_reference'] == original['excerpt_reference']
            and choice['excerpt_bytes_sha256'] == original['excerpt_bytes_sha256']
            and choice['state'] in ('retain_exact', 'mask_ranges'),
            'Exact nonomitted original choice required')
    start = matrix.integer(original['start_byte'], 0, 4 * 1024 * 1024)
    require(original['end_byte_exclusive'] == start + len(raw),
            'Original source offset denominator differs')
    text, retained, masked, omitted = masking._transform(raw, choice)
    require(text is not None and candidate == text.encode('utf-8') and not omitted,
            'Exact retained candidate transformation required')
    segments = []
    previous_end = output_start = 0
    for bounds in choice['ranges']:
        start, end = bounds['start_byte'], bounds['end_byte_exclusive']
        output_start = _copy_segment(segments, original, previous_end, start, output_start)
        output_start = _marker_segment(segments, output_start)
        previous_end = end
    output_start = _copy_segment(segments, original, previous_end, len(raw), output_start)
    require(output_start == len(candidate) and segments,
            'Candidate byte map must cover exact transformed text')
    copied = markers = 0
    previous = 0
    for segment in segments:
        lo, hi = segment['candidate_start_byte'], segment['candidate_end_byte_exclusive']
        require(lo == previous and lo < hi <= len(candidate),
                'Candidate byte map must be disjoint and complete')
        if segment['kind'] == 'copied_source_bytes':
            a, b = segment['original_excerpt_start_byte'], segment['original_excerpt_end_byte_exclusive']
            require(candidate[lo:hi] == raw[a:b] and b - a == hi - lo,
                    'Copied source bytes differ from original')
            copied += hi - lo
        else:
            require(candidate[lo:hi] == masking.MARKER.encode('ascii'),
                    'Inserted marker bytes differ')
            markers += hi - lo
        previous = hi
    require(previous == len(candidate) and copied == retained
            and markers == len(masking.MARKER) * len(choice['ranges'])
            and retained + masked == len(raw),
            'Exact transformed provenance accounting required')
    return segments


def _candidate_map(excerpt_snapshot, mask_snapshot, choices, choices_pin):
    original_files, original_receipt, original_pin = _parts(excerpt_snapshot)
    mask_files, mask_receipt, mask_pin = _parts(mask_snapshot)
    metadata, raws = masking._check_packet(original_receipt, original_pin, original_files)
    exact_choices = masking.validate_choices(choices, choices_pin, original_receipt, original_pin)
    expected_files, expected_receipt = masking.project(
        original_receipt, original_pin, original_files, choices, choices_pin,
        mask_receipt['maximum_package_bytes'])
    require(expected_receipt[masking.PIN] == mask_pin and expected_receipt == mask_receipt
            and expected_files == mask_files, 'Original exact retained masking projection changed')
    candidates = handoff._check_candidate(mask_receipt, mask_pin, mask_files)
    mapped = {}
    candidate_index = 0
    for original, raw, choice, disposition in zip(metadata, raws, exact_choices, mask_receipt['choices']):
        if choice['state'] == 'omit_entirely':
            require(disposition['candidate_reference'] is None,
                    'Omitted original excerpt must not acquire candidate identity')
            continue
        candidate = candidates[candidate_index]
        candidate_index += 1
        ref = candidate['reference']
        require(disposition['candidate_reference'] == ref
                and disposition['original_excerpt_reference'] == original['excerpt_reference'],
                'Exact original-to-candidate reference map required')
        candidate_raw = candidate['text'].encode('utf-8')
        mapped[ref] = {
            'original': original,
            'candidate_raw': candidate_raw,
            'segments': _segments(original, raw, choice, candidate_raw),
        }
    require(candidate_index == len(candidates) and len(mapped) == len(candidates),
            'Every retained candidate must map to one exact original occurrence')
    return mapped


def _portable_map(mask_snapshot, handoff_snapshot, declaration, declaration_pin, candidate_map):
    mask_files, mask_receipt, mask_pin = _parts(mask_snapshot)
    request_files, request_receipt, request_pin = _parts(handoff_snapshot)
    expected_files, expected_receipt = handoff.project(
        mask_receipt, mask_pin, mask_files, declaration, declaration_pin,
        request_receipt['maximum_package_bytes'])
    require(expected_receipt[handoff.PIN] == request_pin and expected_receipt == request_receipt
            and expected_files == request_files, 'Original exact retained analysis handoff changed')
    evidence = returned._check_request(request_receipt, request_pin, request_files)
    result = {}
    for entry in request_receipt['private_reference_map']:
        ref, candidate = entry['portable_reference'], entry['candidate_reference']
        require(ref in evidence and ref not in result and candidate in candidate_map,
                'Exact selected portable reference map required')
        mapped = candidate_map[candidate]
        require(mapped['candidate_raw'] == evidence[ref].encode('utf-8')
                and entry['text_byte_count'] == len(mapped['candidate_raw']),
                'Exact portable text bytes differ from retained candidate')
        result[ref] = {**mapped, 'candidate_reference': candidate}
    require(list(result) == list(evidence), 'Exact ordered selected portable population required')
    return result


def _positions(raw, quote, limit):
    """Count all overlapping literal byte matches; retain only bounded prefix."""
    require(type(raw) is bytes and type(quote) is bytes and 0 < len(quote) <= returned.MAX_QUOTE_BYTES,
            'Explicit bounded quote bytes required')
    matrix.integer(limit, 1, MAX_PER_CITATION)
    count = 0
    starts = []
    offset = 0
    while True:
        found = raw.find(quote, offset)
        if found < 0:
            break
        count += 1
        if len(starts) < limit:
            starts.append(found)
        # Overlapping occurrences are distinct, not disambiguated.
        offset = found + 1
    require(count > 0, 'Exact supplied quote does not occur in portable candidate')
    return count, starts


def _occurrence(mapped, start, quote, ordinal):
    raw = mapped['candidate_raw']
    end = start + len(quote)
    require(raw[start:end] == quote, 'Retained literal quote occurrence changed')
    rows = []
    copied = markers = 0
    for segment in mapped['segments']:
        lo = max(start, segment['candidate_start_byte'])
        hi = min(end, segment['candidate_end_byte_exclusive'])
        if lo >= hi:
            continue
        if segment['kind'] == 'copied_source_bytes':
            delta = lo - segment['candidate_start_byte']
            source_start = segment['source_start_byte'] + delta
            original_start = segment['original_excerpt_start_byte'] + delta
            copied += hi - lo
        else:
            source_start = original_start = None
            markers += hi - lo
        rows.append({
            'kind': segment['kind'],
            'candidate_start_byte': lo,
            'candidate_end_byte_exclusive': hi,
            'quote_start_byte': lo - start,
            'quote_end_byte_exclusive': hi - start,
            'original_excerpt_start_byte': original_start,
            'original_excerpt_end_byte_exclusive': (
                None if original_start is None else original_start + hi - lo),
            'source_start_byte': source_start,
            'source_end_byte_exclusive': (
                None if source_start is None else source_start + hi - lo),
            'byte_count': hi - lo,
        })
    require(copied + markers == len(quote) and rows
            and rows[0]['quote_start_byte'] == 0
            and rows[-1]['quote_end_byte_exclusive'] == len(quote)
            and all(a['quote_end_byte_exclusive'] == b['quote_start_byte']
                    for a, b in zip(rows, rows[1:])),
            'Exact quote segment coverage required')
    kind = ('mixed_copy_and_marker' if copied and markers else
            'copied_source_only' if copied else 'inserted_marker_only')
    return {
        'occurrence_ordinal': ordinal,
        'candidate_start_byte': start,
        'candidate_end_byte_exclusive': end,
        'quote_byte_count': len(quote),
        'copied_source_byte_count': copied,
        'inserted_marker_byte_count': markers,
        'kind': kind,
        'segments': rows,
        'model_intended_occurrence_inferred': False,
        'citation_semantic_support_verified': False,
    }


def interval_union(intervals):
    """Return canonical union of nonempty half-open integer byte intervals."""
    require(isinstance(intervals, (list, tuple)) and len(intervals) <= MAX_INTERVALS,
            'Bounded exact interval population required')
    normalized = []
    for bounds in intervals:
        require(isinstance(bounds, (list, tuple)) and len(bounds) == 2,
                'Exact half-open byte interval required')
        start = matrix.integer(bounds[0], 0, 4 * 1024 * 1024)
        end = matrix.integer(bounds[1], start + 1, 4 * 1024 * 1024)
        normalized.append((start, end))
    result = []
    for start, end in sorted(normalized):
        if result and start <= result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result


def interval_bytes(intervals):
    return sum(end - start for start, end in intervals)


def _contains(outer, inner):
    """Check that canonical source coverage intervals contain each interval."""
    outer = interval_union(outer)
    inner = interval_union(inner)
    position = 0
    for start, end in inner:
        while position < len(outer) and outer[position][1] <= start:
            position += 1
        if position == len(outer) or outer[position][0] > start or outer[position][1] < end:
            return False
    return True


def _coverage(original_receipt, portable, citations):
    # All available original artifacts remain in the denominator, even
    # those with no selected excerpt, omitted candidate or cited quote.
    selected_intervals = defaultdict(list)
    candidate_intervals = defaultdict(list)
    copied_intervals = defaultdict(list)
    cited_candidate_intervals = defaultdict(list)
    cited_copy_intervals = defaultdict(list)
    cited_marker_intervals = defaultdict(list)
    for row in original_receipt['excerpts']:
        selected_intervals[row['artifact_ordinal']].append(
            (row['start_byte'], row['end_byte_exclusive']))
    for ref, mapped in portable.items():
        artifact = mapped['original']['artifact_ordinal']
        for segment in mapped['segments']:
            if segment['kind'] == 'copied_source_bytes':
                candidate_intervals[artifact].append(
                    (segment['source_start_byte'], segment['source_end_byte_exclusive']))
    for citation in citations:
        ref = citation['portable_reference']
        artifact = citation['original_artifact_ordinal']
        for occurrence in citation['occurrences']:
            cited_candidate_intervals[ref].append(
                (occurrence['candidate_start_byte'], occurrence['candidate_end_byte_exclusive']))
            for segment in occurrence['segments']:
                candidate_bounds = (segment['candidate_start_byte'], segment['candidate_end_byte_exclusive'])
                if segment['kind'] == 'copied_source_bytes':
                    copied_intervals[artifact].append((segment['source_start_byte'], segment['source_end_byte_exclusive']))
                    cited_copy_intervals[ref].append(candidate_bounds)
                else:
                    cited_marker_intervals[ref].append(candidate_bounds)
    source_rows = []
    for artifact in original_receipt['artifacts']:
        ordinal = artifact['artifact_ordinal']
        size = artifact['artifact_byte_count']
        selected = interval_union(selected_intervals[ordinal])
        candidates = interval_union(candidate_intervals[ordinal])
        copied = interval_union(copied_intervals[ordinal])
        require(interval_bytes(selected) == artifact['selected_byte_count']
                and _contains(selected, candidates) and _contains(candidates, copied)
                and all(end <= size for _, end in selected),
                'Retained copied quote coverage must remain within exact selected original bytes')
        source_rows.append({
            'artifact_ordinal': ordinal,
            'request_reference': artifact['request_reference'],
            'original_artifact_byte_count': size,
            'selected_excerpt_source_byte_count': interval_bytes(selected),
            'portable_copied_source_byte_count': interval_bytes(candidates),
            'retained_quote_distinct_copied_source_byte_count': interval_bytes(copied),
            'retained_quote_copied_source_intervals': [
                {'start_byte': start, 'end_byte_exclusive': end} for start, end in copied],
            'source_bytes_outside_retained_quote_union': size - interval_bytes(copied),
            'source_truth_verified': False,
        })
    candidate_rows = []
    for ref, mapped in portable.items():
        all_intervals = interval_union(cited_candidate_intervals[ref])
        copied = interval_union(cited_copy_intervals[ref])
        marker = interval_union(cited_marker_intervals[ref])
        copied_size, marker_size = interval_bytes(copied), interval_bytes(marker)
        size = len(mapped['candidate_raw'])
        require(copied_size + marker_size == interval_bytes(all_intervals)
                and all(end <= size for _, end in all_intervals)
                and _contains(all_intervals, copied) and _contains(all_intervals, marker),
                'Retained quote union must preserve copied and inserted candidate byte coverage')
        candidate_rows.append({
            'portable_reference': ref,
            'candidate_reference': mapped['candidate_reference'],
            'original_excerpt_reference': mapped['original']['excerpt_reference'],
            'candidate_text_byte_count': size,
            'retained_quote_distinct_candidate_byte_count': interval_bytes(all_intervals),
            'retained_quote_distinct_copied_byte_count': copied_size,
            'retained_quote_distinct_marker_byte_count': marker_size,
            'candidate_bytes_outside_retained_quote_union': size - interval_bytes(all_intervals),
            'retained_quote_candidate_intervals': [
                {'start_byte': start, 'end_byte_exclusive': end} for start, end in all_intervals],
            'semantic_relevance_verified': False,
        })
    return source_rows, candidate_rows


def project(excerpt_snapshot, mask_snapshot, handoff_snapshot, return_snapshot,
            choices, choices_pin, declaration, declaration_pin, occurrence_limit):
    matrix.integer(occurrence_limit, 1, MAX_PER_CITATION)
    _, original_receipt, original_pin = _parts(excerpt_snapshot)
    _, mask_receipt, mask_pin = _parts(mask_snapshot)
    _, request_receipt, request_pin = _parts(handoff_snapshot)
    return_files, return_receipt, return_pin = _parts(return_snapshot)
    normalized = human_review._normalized(return_receipt, return_pin, return_files)
    require(return_receipt['branch_followup_analysis_handoff_sha256'] == request_pin
            and normalized['request_bytes_sha256'] == request_receipt['portable_request_bytes_sha256'],
            'Exact returned analysis must bind original portable request')
    candidate_map = _candidate_map(excerpt_snapshot, mask_snapshot, choices, choices_pin)
    portable = _portable_map(mask_snapshot, handoff_snapshot, declaration, declaration_pin, candidate_map)
    claims = normalized['claims']
    citations = []
    claim_rows = []
    evidence_counts = Counter()
    retained_kinds = Counter()
    total_matches = total_retained = total_segments = 0
    for claim in claims:
        first = len(citations)
        for ordinal, citation in enumerate(claim['citations'], 1):
            require(citation['exact_quote_present_in_candidate'] is True
                    and citation['semantic_support_verified'] is False,
                    'Original untrusted citation must retain exact literal check only')
            reference = citation['reference']
            require(reference in portable, 'Citation must reference exact selected candidate')
            mapped = portable[reference]
            original = mapped['original']
            quote = citation['quote'].encode('utf-8')
            count, starts = _positions(mapped['candidate_raw'], quote, occurrence_limit)
            total_matches += count
            require(total_matches <= MAX_TOTAL_MATCHES,
                    'Exact literal match population exceeds report computation budget')
            retained = [_occurrence(mapped, start, quote, index)
                        for index, start in enumerate(starts, 1)]
            counts = Counter(row['kind'] for row in retained)
            total_retained += len(retained)
            total_segments += sum(len(row['segments']) for row in retained)
            require(total_segments <= MAX_RETAINED_SEGMENTS,
                    'Retained quote segment population exceeds report budget')
            retained_kinds.update(counts)
            evidence_counts[reference] += 1
            citations.append({
                'citation_reference': 'T%04d' % (len(citations) + 1),
                'claim_reference': claim['claim_reference'],
                'citation_ordinal': ordinal,
                'portable_reference': reference,
                'candidate_reference': mapped['candidate_reference'],
                'original_excerpt_reference': original['excerpt_reference'],
                'original_artifact_ordinal': original['artifact_ordinal'],
                'original_request_reference': original['request_reference'],
                'original_artifact_bytes_sha256': original['artifact_bytes_sha256'],
                'original_excerpt_start_byte': original['start_byte'],
                'original_excerpt_end_byte_exclusive': original['end_byte_exclusive'],
                'quote_byte_count': len(quote),
                'literal_occurrence_count': count,
                'retained_occurrence_count': len(retained),
                'omitted_occurrence_count': count - len(retained),
                'unique_literal_occurrence': count == 1,
                'retained_occurrence_kind_counts': {kind: counts[kind] for kind in KINDS},
                'occurrences': retained,
                'omitted_occurrence_kinds_not_computed': count > len(retained),
                'model_intended_occurrence_inferred': False,
                'citation_semantic_support_verified': False,
            })
        subset = citations[first:]
        claim_rows.append({
            'claim_reference': claim['claim_reference'],
            'kind': claim['kind'],
            'citation_count': len(subset),
            'literal_occurrence_count': sum(row['literal_occurrence_count'] for row in subset),
            'retained_occurrence_count': sum(row['retained_occurrence_count'] for row in subset),
            'omitted_occurrence_count': sum(row['omitted_occurrence_count'] for row in subset),
            'citation_references': [row['citation_reference'] for row in subset],
            'claim_truth_verified': False,
        })
    require(len(citations) == return_receipt['citation_count']
            and len(claim_rows) == return_receipt['claim_count']
            and len(evidence_counts) == return_receipt['cited_evidence_count']
            and len(portable) - len(evidence_counts) == return_receipt['uncited_evidence_count'],
            'Original exact returned citation and evidence denominators differ')
    source_coverage, candidate_coverage = _coverage(original_receipt, portable, citations)
    original_material_bytes = sum(row['original_artifact_byte_count'] for row in source_coverage)
    selected_source_bytes = sum(row['selected_excerpt_source_byte_count'] for row in source_coverage)
    portable_source_bytes = sum(row['portable_copied_source_byte_count'] for row in source_coverage)
    distinct_copied_bytes = sum(row['retained_quote_distinct_copied_source_byte_count']
                                for row in source_coverage)
    require(original_material_bytes == original_receipt['original_material_byte_count']
            and selected_source_bytes == original_receipt['selected_byte_count'],
            'Exact complete original artifact coverage denominators required')
    return _seal({
        'format': FORMAT,
        'branch_followup_excerpt_package_sha256': original_pin,
        'branch_followup_mask_package_sha256': mask_pin,
        'branch_followup_analysis_handoff_sha256': request_pin,
        'branch_followup_analysis_return_sha256': return_pin,
        'portable_request_bytes_sha256': request_receipt['portable_request_bytes_sha256'],
        'original_response_bytes_sha256': return_receipt['original_response_bytes_sha256'],
        'response_outcome': normalized['outcome'],
        'original_artifact_count': original_receipt['original_artifact_count'],
        'original_excerpt_count': mask_receipt['original_excerpt_count'],
        'original_candidate_count': request_receipt['original_candidate_count'],
        'selected_candidate_count': request_receipt['selected_candidate_count'],
        'omitted_candidate_count': request_receipt['omitted_candidate_count'],
        'claim_count': len(claim_rows),
        'citation_count': len(citations),
        'cited_evidence_count': len(evidence_counts),
        'uncited_evidence_count': len(portable) - len(evidence_counts),
        'literal_occurrence_count': total_matches,
        'retained_occurrence_count': total_retained,
        'omitted_occurrence_count': total_matches - total_retained,
        'retained_segment_count': total_segments,
        'retained_occurrence_kind_counts': {kind: retained_kinds[kind] for kind in KINDS},
        'occurrence_limit_per_citation': occurrence_limit,
        'original_material_byte_count': original_material_bytes,
        'selected_excerpt_source_byte_count': selected_source_bytes,
        'portable_distinct_copied_source_byte_count': portable_source_bytes,
        'retained_quote_distinct_copied_source_byte_count': distinct_copied_bytes,
        'original_material_bytes_outside_retained_quote_union': original_material_bytes - distinct_copied_bytes,
        'retained_quote_distinct_candidate_byte_count': sum(
            row['retained_quote_distinct_candidate_byte_count'] for row in candidate_coverage),
        'retained_quote_distinct_candidate_marker_byte_count': sum(
            row['retained_quote_distinct_marker_byte_count'] for row in candidate_coverage),
        'source_coverage': source_coverage,
        'candidate_coverage': candidate_coverage,
        'coverage_is_union_of_retained_occurrences_not_semantic_coverage': True,
        'omitted_occurrences_excluded_from_union': True,
        'claims': claim_rows,
        'citations': citations,
        'evidence': [{
            'portable_reference': ref,
            'citation_count': evidence_counts[ref],
            'cited_at_least_once': bool(evidence_counts[ref]),
            'semantic_relevance_verified': False,
        } for ref in portable],
        'overlapping_literal_matches_counted_separately': True,
        'retained_matches_are_first_in_candidate_byte_order': True,
        'inserted_marker_bytes_have_no_source_offsets': True,
        'source_offsets_refer_to_retained_artifact_bytes_not_source_system': True,
        'private_report_contains_no_claim_or_quote_or_original_text': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN)


def _snapshot(root, limits, receipt_name, expected):
    root = clientop._root(Path(root), verify=True)
    require(matrix.pin(expected), 'Independent exact retained report digest required')
    ws.exact_names(root, list(limits))
    files = {name: storage._private_bytes(root / name, limit) for name, limit in limits.items()}
    require(all(type(raw) is bytes and 0 < len(raw) <= limits[name]
                for name, raw in files.items()), 'Exact bounded private retained package required')
    receipt = json.loads(files[receipt_name])
    require(type(receipt) is dict and canonical(receipt) == files[receipt_name],
            'Canonical private retained receipt required')
    return root, (files, receipt, expected)


def preview(args, return_root, return_pin, occurrence_limit, *, confirmed=False,
            target=None, extras=()):
    require(confirmed is True and isinstance(args, (tuple, list)) and len(args) == 6
            and matrix.pin(return_pin), 'Explicit local quote provenance replay required')
    matrix.integer(occurrence_limit, 1, MAX_PER_CITATION)
    root = clientop._root(Path(return_root), verify=True)
    protected = [root, *map(review._path, extras)] + ([review._path(target)] if target is not None else [])
    files, receipt = returned._material(*args, extras=protected)
    require(receipt[returned.PIN] == return_pin, 'Original exact retained response changed')
    handoffop._write(root, files, returned.LIMITS, True)
    handoff_args, request_root, request_pin, _, _, _ = args
    mask_args, mask_root, mask_pin, declaration_path, declaration_pin, _ = handoff_args
    _, excerpt_root, excerpt_pin, choices_path, choices_pin, _ = mask_args
    # The complete authoritative replay above checked every original
    # source and path relationship, including the protected output.
    # Re-read the pinned intermediate retained packages, reproduce their
    # transforms and then repeat all consumed bytes before returning.
    excerpt_dir, original = _snapshot(excerpt_root, excerpt.LIMITS, excerpt.RECEIPT, excerpt_pin)
    mask_dir, masked = _snapshot(mask_root, masking.LIMITS, masking.RECEIPT, mask_pin)
    request_dir, request = _snapshot(request_root, handoff.LIMITS, handoff.RECEIPT, request_pin)
    choices_raw, choices = reviewop._read(choices_path, choices_pin, masking.MAX_CHOICES_BYTES)
    declaration_raw, declaration = reviewop._read(declaration_path, declaration_pin, handoff.MAX_DECLARATION_BYTES)
    result = project(original, masked, request, (files, receipt, return_pin),
                     choices, choices_pin, declaration, declaration_pin, occurrence_limit)
    handoffop._write(excerpt_dir, original[0], excerpt.LIMITS, True)
    handoffop._write(mask_dir, masked[0], masking.LIMITS, True)
    handoffop._write(request_dir, request[0], handoff.LIMITS, True)
    handoffop._write(root, files, returned.LIMITS, True)
    reviewop._repeat(choices_path, choices_raw, masking.MAX_CHOICES_BYTES)
    reviewop._repeat(declaration_path, declaration_raw, handoff.MAX_DECLARATION_BYTES)
    return result


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local quote provenance and independent preview pin required')
    target = review._path(target)
    result = preview(*args, confirmed=True, target=target)
    require(result[PIN] == expected, 'Original exact quote provenance preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    _check(value, expected, PIN, FORMAT)
    require(family in ('claims', 'citations', 'evidence', 'source_coverage', 'candidate_coverage'),
            'Explicit private provenance page family required')
    rows = value[family]
    require(isinstance(rows, list) and len(rows) <= handoff.MAX_OUTPUT_CLAIMS * returned.MAX_CITATIONS,
            'Exact bounded private provenance population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE,
        'branch_analysis_quote_provenance_sha256': expected,
        'branch_followup_analysis_return_sha256': value['branch_followup_analysis_return_sha256'],
        'family': family,
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'claim_count': value['claim_count'],
        'citation_count': value['citation_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'omitted_occurrence_count': value['omitted_occurrence_count'],
        'cited_evidence_count': value['cited_evidence_count'],
        'uncited_evidence_count': value['uncited_evidence_count'],
        'original_material_byte_count': value['original_material_byte_count'],
        'selected_excerpt_source_byte_count': value['selected_excerpt_source_byte_count'],
        'portable_distinct_copied_source_byte_count': value['portable_distinct_copied_source_byte_count'],
        'retained_quote_distinct_copied_source_byte_count': value['retained_quote_distinct_copied_source_byte_count'],
        'retained_quote_distinct_candidate_byte_count': value['retained_quote_distinct_candidate_byte_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def _flags(p):
    returned._flags(p)
    p.add_argument('--retained-analysis-return', type=Path, required=True)
    p.add_argument('--analysis-return-sha256', required=True)
    p.add_argument('--occurrence-limit', type=int, required=True)
    p.add_argument('--confirm-local-quote-provenance', action='store_true', required=True)


def _arguments(a):
    return (returned._arguments(a), a.retained_analysis_return, a.analysis_return_sha256,
            a.occurrence_limit)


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
            p.add_argument('--quote-provenance-sha256', required=True)
            p.add_argument('--family', choices=('claims', 'citations', 'evidence', 'source_coverage', 'candidate_coverage'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=10)
    a = parser.parse_args(argv)
    try:
        args = _arguments(a)
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        else:
            result = preview(*args, confirmed=True)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private quote provenance page disclosure required')
            result = page(result, a.quote_provenance_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private quote provenance refused; inspect exact source chain and literal matches.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
