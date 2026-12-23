"""Import bounded manually returned analysis, verifying exact citations only.

The response is untrusted external model output. A matching request pin
and exact substring quote do not establish attribution, semantic
support, truth, relevance, independence or authorization. The private
receipt records structural checks and omission denominators; the
normalized response remains untrusted and requires separate human review.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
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

FORMAT = handoff.PREFIX + '-return-package.v1'
PIN = 'branch_followup_analysis_return_sha256'
PAGE = handoff.PREFIX + '-return-page.v1'
PAGE_PIN = 'branch_followup_analysis_return_page_sha256'
RESPONSE_FILE = 'private-untrusted-normalized-analysis.json'
RECEIPT = 'private-analysis-return-receipt.json'
MAX_RAW_BYTES = 512 * 1024
MAX_NORMALIZED_BYTES = 512 * 1024
MAX_RECEIPT_BYTES = 256 * 1024
MAX_PACKAGE_BYTES = MAX_NORMALIZED_BYTES + MAX_RECEIPT_BYTES
MAX_CITATIONS = handoff.MAX_OUTPUT_CITATIONS_PER_CLAIM
MAX_QUOTE_BYTES = handoff.MAX_OUTPUT_QUOTE_BYTES
MAX_STATEMENT_BYTES = handoff.MAX_OUTPUT_STATEMENT_BYTES
MAX_LIMITATION_BYTES = handoff.MAX_OUTPUT_LIMITATION_BYTES
MAX_LIMITATIONS = handoff.MAX_OUTPUT_LIMITATIONS
KINDS = ('observation', 'interpretation', 'hypothesis')
OUTCOMES = ('claims_returned', 'insufficient_evidence', 'declined')
LIMITS = {RESPONSE_FILE: MAX_NORMALIZED_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
FALSE_FIELDS = (
    'provider_identity_verified', 'model_identity_verified',
    'response_authenticity_verified', 'provider_transmission_verified',
    'model_prompt_execution_verified', 'citation_semantic_support_verified',
    'claim_truth_verified', 'source_truth_verified', 'evidence_sufficiency_verified',
    'human_review_completed', 'external_distribution_authorized',
    'execution_authorized', 'profile_modified', 'workflow_completion_verified',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'Duplicate JSON object key refused')
        result[key] = value
    return result


def _constant(value):
    raise ValueError('Nonfinite JSON number refused')


def _decode(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_RAW_BYTES,
            'Explicit bounded external response bytes required')
    # External providers may return formatted JSON rather than Python's
    # canonical encoding. Bind the original bytes separately, reject
    # duplicate keys, and normalize only after structural validation.
    return json.loads(raw.decode('utf-8', errors='strict'),
                      object_pairs_hook=_pairs, parse_constant=_constant)


def _check_request(receipt, receipt_pin, files):
    require(type(receipt) is dict and matrix.pin(receipt_pin),
            'Exact private handoff receipt and independent pin required')
    body = dict(receipt)
    actual = body.pop(handoff.PIN, None)
    require(actual == receipt_pin and digest(body) == receipt_pin
            and body.get('format') == handoff.FORMAT
            and all(body.get(key) is False for key in handoff.FALSE_FIELDS),
            'Exact nonauthorizing handoff receipt required')
    require(type(files) is dict and set(files) == set(handoff.LIMITS)
            and all(type(raw) is bytes and 0 < len(raw) <= handoff.LIMITS[name]
                    for name, raw in files.items())
            and files[handoff.RECEIPT] == canonical(receipt),
            'Exact complete retained handoff package required')
    raw = files[handoff.REQUEST_FILE]
    require(len(raw) == receipt['portable_request_byte_count']
            and sha256(raw).hexdigest() == receipt['portable_request_bytes_sha256']
            and handoffop._manifest({handoff.REQUEST_FILE: raw}) == receipt['files'],
            'Exact portable request bytes required')
    request = json.loads(raw)
    require(canonical(request) == raw and request['format'] == handoff.REQUEST
            and request['execution_authorized'] is False
            and request['external_distribution_authorized'] is False
            and request['response_contract']['format'] == handoff.RESPONSE_FORMAT,
            'Exact nonauthorizing portable request required')
    evidence = request['evidence']
    require(isinstance(evidence, list) and 0 < len(evidence) <= handoff.MAX_CANDIDATES
            and len(evidence) == receipt['selected_candidate_count'],
            'Exact bounded request evidence population required')
    rows = {}
    for ordinal, row in enumerate(evidence, 1):
        matrix.exact(row, ('reference', 'text', 'contains_explicit_mask_markers', 'untrusted_data'))
        require(row['reference'] == 'A%03d' % ordinal
                and type(row['text']) is str and bool(row['text'].strip())
                and type(row['contains_explicit_mask_markers']) is bool
                and row['untrusted_data'] is True, 'Exact portable evidence identity required')
        rows[row['reference']] = row['text']
    require(sum(len(text.encode('utf-8')) for text in rows.values())
            == receipt['selected_candidate_text_bytes'],
            'Exact portable evidence byte denominator required')
    return rows


def _text(value, maximum):
    require(type(value) is str and 0 < len(value.encode('utf-8')) <= maximum
            and bool(value.strip())
            and all(char in '\n\r\t' or char.isprintable() for char in value),
            'Bounded nonempty untrusted text required')
    return value


def _limitations(values):
    require(isinstance(values, list) and 0 < len(values) <= MAX_LIMITATIONS,
            'At least one explicit limitation required')
    result = [_text(value, MAX_LIMITATION_BYTES) for value in values]
    require(len(set(result)) == len(result), 'Duplicate limitation text refused')
    return result


def _validate_response(value, request_pin, evidence):
    matrix.exact(value, ('format', 'request_bytes_sha256', 'outcome', 'claims', 'limitations'))
    require(matrix.pin(request_pin) and value['format'] == handoff.RESPONSE_FORMAT
            and value['request_bytes_sha256'] == request_pin
            and type(value['outcome']) is str and value['outcome'] in OUTCOMES
            and isinstance(value['claims'], list)
            and len(value['claims']) <= handoff.MAX_OUTPUT_CLAIMS,
            'Exact request-bound response structure required')
    claims = value['claims']
    require(bool(claims) == (value['outcome'] == 'claims_returned'),
            'Claim population must match explicit response outcome')
    limitations = _limitations(value['limitations'])
    total = sum(len(text.encode('utf-8')) for text in limitations)
    result = []
    for ordinal, claim in enumerate(claims, 1):
        matrix.exact(claim, ('kind', 'statement', 'citations', 'limitations'))
        require(type(claim['kind']) is str and claim['kind'] in KINDS
                and isinstance(claim['citations'], list)
                and len(claim['citations']) <= MAX_CITATIONS,
                'Explicit bounded untrusted claim kind and citations required')
        require(claim['kind'] == 'hypothesis' or bool(claim['citations']),
                'Observations and interpretations require exact supplied quotes')
        statement = _text(claim['statement'], MAX_STATEMENT_BYTES)
        claim_limitations = _limitations(claim['limitations'])
        total += len(statement.encode('utf-8'))
        total += sum(len(text.encode('utf-8')) for text in claim_limitations)
        citations, seen = [], set()
        for citation in claim['citations']:
            matrix.exact(citation, ('reference', 'quote'))
            ref = citation['reference']
            require(type(ref) is str and ref in evidence,
                    'Citation must reference exact supplied portable evidence')
            quote = _text(citation['quote'], MAX_QUOTE_BYTES)
            require((ref, quote) not in seen and quote in evidence[ref],
                    'Exact nonduplicate quote must occur in the cited candidate text')
            seen.add((ref, quote))
            total += len(quote.encode('utf-8'))
            citations.append({'reference': ref, 'quote': quote,
                              'exact_quote_present_in_candidate': True,
                              'semantic_support_verified': False})
        require(total <= handoff.MAX_OUTPUT_TEXT_BYTES,
                'Aggregate untrusted response text byte limit exceeded')
        result.append({
            'claim_reference': 'R%03d' % ordinal,
            'kind': claim['kind'], 'statement': statement,
            'citations': citations, 'limitations': claim_limitations,
            'untrusted_model_output': True,
            'claim_truth_verified': False,
            'semantic_support_verified': False,
        })
    require(total <= handoff.MAX_OUTPUT_TEXT_BYTES,
            'Aggregate untrusted response text byte limit exceeded')
    return result, limitations, total


def project(receipt, receipt_pin, files, raw, raw_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    evidence = _check_request(receipt, receipt_pin, files)
    require(type(raw) is bytes and 0 < len(raw) <= MAX_RAW_BYTES
            and matrix.pin(raw_pin) and sha256(raw).hexdigest() == raw_pin,
            'Independently recorded exact original response bytes required')
    original = _decode(raw)
    claims, limitations, total = _validate_response(
        original, receipt['portable_request_bytes_sha256'], evidence)
    normalized = {
        'format': handoff.PREFIX + '-normalized-untrusted-response.v1',
        'request_bytes_sha256': receipt['portable_request_bytes_sha256'],
        'original_response_bytes_sha256': raw_pin,
        'outcome': original['outcome'],
        'claims': claims,
        'limitations': limitations,
        'all_text_is_untrusted_model_output': True,
        'exact_quote_presence_does_not_establish_semantic_support': True,
        'separate_human_review_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    output = {RESPONSE_FILE: canonical(normalized)}
    kinds = Counter(row['kind'] for row in claims)
    citation_counts = Counter(citation['reference'] for row in claims
                              for citation in row['citations'])
    claim_rows = [{
        'claim_reference': row['claim_reference'],
        'kind': row['kind'],
        'citation_count': len(row['citations']),
        'distinct_cited_reference_count': len({c['reference'] for c in row['citations']}),
        'cited_references': sorted({c['reference'] for c in row['citations']}),
        'limitation_count': len(row['limitations']),
        'all_supplied_quotes_present': all(c['exact_quote_present_in_candidate'] for c in row['citations'])
                                       if row['citations'] else None,
        'semantic_support_verified': False,
        'claim_truth_verified': False,
    } for row in claims]
    result = {
        'format': FORMAT,
        'branch_followup_analysis_handoff_sha256': receipt_pin,
        'portable_request_bytes_sha256': receipt['portable_request_bytes_sha256'],
        'original_response_bytes_sha256': raw_pin,
        'original_response_byte_count': len(raw),
        'normalized_response_bytes_sha256': sha256(output[RESPONSE_FILE]).hexdigest(),
        'normalized_response_byte_count': len(output[RESPONSE_FILE]),
        'original_candidate_count': receipt['original_candidate_count'],
        'selected_candidate_count': receipt['selected_candidate_count'],
        'omitted_candidate_count': receipt['omitted_candidate_count'],
        'selected_candidate_text_bytes': receipt['selected_candidate_text_bytes'],
        'omitted_candidate_text_bytes': receipt['omitted_candidate_text_bytes'],
        'response_outcome': original['outcome'],
        'claim_count': len(claims),
        'claim_kind_counts': {kind: kinds[kind] for kind in KINDS},
        'citation_count': sum(citation_counts.values()),
        'cited_evidence_count': len(citation_counts),
        'uncited_evidence_count': len(evidence) - len(citation_counts),
        'response_limitation_count': len(limitations),
        'total_untrusted_text_bytes': total,
        'claims': claim_rows,
        'evidence': [{
            'reference': ref, 'citation_count': citation_counts[ref],
            'cited_at_least_once': bool(citation_counts[ref]),
            'semantic_relevance_verified': False,
        } for ref in evidence],
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(output),
        'exact_response_request_binding_verified': True,
        'all_supplied_quotes_exactly_present': True if citation_counts else None,
        'receipt_contains_no_model_claim_or_quote_text': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    return output, result


@replay.unchanged_sources
def _material(args, handoff_root, receipt_pin, response_path, raw_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(receipt_pin)
            and matrix.pin(raw_pin), 'Complete original handoff and response bindings required')
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    root = clientop._root(Path(handoff_root), verify=True)
    response_path = review._path(response_path)
    protected = [root, response_path, *map(review._path, extras)]
    operator._separate(protected)
    files, receipt = handoff._material(*args, extras=protected)
    require(receipt[handoff.PIN] == receipt_pin, 'Original exact retained handoff changed')
    handoffop._write(root, files, handoff.LIMITS, True)
    ws.private_dir(response_path.parent)
    raw = storage._private_bytes(response_path, MAX_RAW_BYTES)
    output, result = project(receipt, receipt_pin, files, raw, raw_pin, maximum)
    reviewop._repeat(response_path, raw, MAX_RAW_BYTES)
    handoffop._write(root, files, handoff.LIMITS, True)
    return output, result


def preview(*args, confirmed=False, untrusted_response_confirmed=False):
    require(confirmed is True and untrusted_response_confirmed is True,
            'Explicit local untrusted response import confirmation required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False,
           untrusted_response_confirmed=False):
    require(confirmed is True and untrusted_response_confirmed is True and matrix.pin(expected),
            'Explicit local untrusted response import and independent preview pin required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _material(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact response import preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def page(result, expected, family, offset, limit):
    body = dict(result)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and body.get('format') == FORMAT
            and all(body.get(field) is False for field in FALSE_FIELDS),
            'Exact nonauthorizing untrusted response receipt required')
    require(family in ('claims', 'evidence'), 'Explicit untrusted return page family required')
    rows = result[family]
    require(isinstance(rows, list) and len(rows) <= handoff.MAX_CANDIDATES,
            'Exact bounded return metadata population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    value = {
        'format': PAGE,
        'branch_followup_analysis_return_sha256': expected,
        'portable_request_bytes_sha256': result['portable_request_bytes_sha256'],
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'response_outcome': result['response_outcome'],
        'claim_count': result['claim_count'],
        'citation_count': result['citation_count'],
        'selected_candidate_count': result['selected_candidate_count'],
        'omitted_candidate_count': result['omitted_candidate_count'],
        'cited_evidence_count': result['cited_evidence_count'],
        'uncited_evidence_count': result['uncited_evidence_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    value[PAGE_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_RECEIPT_BYTES, 'Private untrusted return page exceeds byte budget')
    return value


def _flags(p):
    handoff._flags(p)
    p.add_argument('--retained-analysis-handoff', type=Path, required=True)
    p.add_argument('--analysis-handoff-sha256', required=True)
    p.add_argument('--manual-analysis-response', type=Path, required=True)
    p.add_argument('--manual-analysis-response-sha256', required=True)
    p.add_argument('--max-analysis-return-bytes', type=int, required=True)
    p.add_argument('--confirm-local-untrusted-response', action='store_true', required=True)


def _arguments(a):
    return (handoff._arguments(a), a.retained_analysis_handoff, a.analysis_handoff_sha256,
            a.manual_analysis_response, a.manual_analysis_response_sha256,
            a.max_analysis_return_bytes)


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
            p.add_argument('--analysis-return-sha256', required=True)
            p.add_argument('--family', choices=('claims', 'evidence'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    controls = {'confirmed': True, 'untrusted_response_confirmed': True}
    try:
        args = _arguments(a)
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', **controls)
        else:
            result = preview(*args, **controls)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private untrusted response page disclosure required')
            result = page(result, a.analysis_return_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private untrusted response refused; inspect exact request binding, structure and quotes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
