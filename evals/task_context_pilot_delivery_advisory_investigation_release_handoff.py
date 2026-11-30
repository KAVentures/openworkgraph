"""Prepare explicit minimized release facts and validate untrusted returned advice.

An independently reproduced context chain binds selected row ordinals and
digests. The request contains only packet-local aliases and allowlisted
facts; original provenance remains in a separate private custody artifact.
No provider is invoked and no permission or advice correctness is inferred.
"""
from copy import deepcopy
from hashlib import sha256
import json
import re

from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_chain as chain
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

REQUEST = 'openworkgraph.delivery-advisory-release-review-request.v1'
PACKET = 'openworkgraph.delivery-advisory-release-review-packet.v1'
CUSTODY = 'openworkgraph.delivery-advisory-release-review-custody.v1'
RESPONSE = 'openworkgraph.delivery-advisory-release-review-response.v1'
RETURN_REPORT = 'openworkgraph.delivery-advisory-release-review-return.v1'
CATALOG = 'openworkgraph.delivery-advisory-release-review-row-catalog.v1'
PIN = 'advisory_release_review_custody_sha256'
RETURN_PIN = 'advisory_release_review_return_sha256'
CATALOG_PIN = 'advisory_release_review_catalog_sha256'
REQUEST_FILE = 'release-review-request.json'
CUSTODY_FILE = 'private-custody.json'
MAX_SELECTION = 64
MAX_REQUEST_BYTES = 128 * 1024
MAX_RETURN_BYTES = 128 * 1024
MAX_REPORT_BYTES = 512 * 1024
MAX_PROPOSALS = 32
MAX_TEXT = 1000
PAGE_NAME = re.compile(r'page-[0-9]{3}\.json\Z')
SELECTOR_KEYS = ('stage_number', 'page_file', 'row_number', 'row_sha256')
CATEGORIES = ('investigate_missingness', 'investigate_retention',
              'investigate_metric_definition', 'investigate_comparability', 'request_more_context')
require = cohort.require
digest = cohort.digest
canonical = cohort.canonical
exact = cohort.exact
pin = facts.pin


def _bytes_pin(raw):
    return sha256(raw).hexdigest()


def _decode(raw, maximum, *, canonical_required=False):
    require(type(raw) is bytes and 0 < len(raw) <= maximum, 'Invalid bounded review JSON bytes')
    def pairs(values):
        result = {}
        for key, value in values:
            require(key not in result, 'Duplicate review JSON field')
            result[key] = value
        return result
    def constant(value):
        raise ValueError('Nonfinite review JSON value')
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs, parse_constant=constant)
    if canonical_required:
        require(canonical(value) == raw, 'Review JSON must use exact canonical compact bytes')
    return value


def _page_name(value):
    require(isinstance(value, str) and PAGE_NAME.fullmatch(value)
            and 1 <= int(value[5:8]) <= 48, 'Explicit bounded retained page filename required')
    return value


def selector(stage_number, page_file, row_number, row_sha256):
    result = {'stage_number': stage_number, 'page_file': page_file,
              'row_number': row_number, 'row_sha256': row_sha256}
    _selector(result)
    return result


def _selector(row):
    exact(row, SELECTOR_KEYS)
    facts.integer(row['stage_number'], 1, chain.MAX_STAGES)
    _page_name(row['page_file'])
    facts.integer(row['row_number'], 1, query.MAX_ROWS)
    require(pin(row['row_sha256']), 'Independent exact original row digest required')
    return row


def _original(report, source_pin, stages, chain_pin):
    result = chain.audit(report, source_pin, stages)
    require(pin(chain_pin) and result[chain.PIN] == chain_pin,
            'Independent exact retained release context chain digest required')
    return result


def _page(stages, original, stage_number, page_file):
    facts.integer(stage_number, 1, len(stages))
    _page_name(page_file)
    found = [row for row in original['pages']
             if row['stage_number'] == stage_number and row['file'] == page_file]
    require(len(found) == 1, 'Selected page is not part of the exact retained chain')
    ref = found[0]
    raw = stages[stage_number - 1][1][page_file]
    require(len(raw) == ref['file_bytes'] and _bytes_pin(raw) == ref['file_bytes_sha256'],
            'Selected original page bytes differ')
    page = _decode(raw, query.MAX_BYTES, canonical_required=True)
    require(page[query.PIN] == ref['page_sha256']
            and page['query_sha256'] == ref['query_sha256']
            and len(page['rows']) == ref['emitted_rows'],
            'Selected original page correspondence differs')
    return page, ref


def catalog(report, source_pin, stages, chain_pin, stage_number, page_file):
    """Provide private exact row selectors for one explicitly retained page."""
    original = _original(report, source_pin, stages, chain_pin)
    page, ref = _page(stages, original, stage_number, page_file)
    result = {
        'format': CATALOG, 'release_context_chain_sha256': chain_pin,
        'stage_number': stage_number, 'page_file': page_file,
        'page_sha256': ref['page_sha256'], 'kind': page['query']['kind'],
        'original_query_number': ref['original_query_number'],
        'row_count': len(page['rows']),
        'selectors': [selector(stage_number, page_file, n, digest(row))
                      for n, row in enumerate(page['rows'], 1)],
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
    }
    result[CATALOG_PIN] = digest(result)
    return result


def _selection(selectors):
    require(isinstance(selectors, (tuple, list)) and 1 <= len(selectors) <= MAX_SELECTION,
            'Explicit bounded original row selection required')
    seen = set()
    for row in selectors:
        _selector(row)
        key = (row['stage_number'], row['page_file'], row['row_number'])
        require(key not in seen, 'Duplicate selected original row location')
        seen.add(key)
    return list(selectors)


def _alias(mapping, key, prefix):
    if key not in mapping:
        mapping[key] = prefix + str(len(mapping) + 1).zfill(3)
    return mapping[key]


def _selected(report, stages, original, selectors):
    groups = {row['group_id']: row for row in report['groups']}
    case_groups = {row['case_id']: row['group_id'] for row in report['case_histories']}
    group_aliases, case_aliases, page_cache = {}, {}, {}
    public, custody = [], []
    seen = set()
    for number, selection in enumerate(_selection(selectors), 1):
        key = (selection['stage_number'], selection['page_file'])
        if key not in page_cache:
            page_cache[key] = _page(stages, original, *key)
        page, ref = page_cache[key]
        ordinal = facts.integer(selection['row_number'], 1, len(page['rows']))
        row = page['rows'][ordinal - 1]
        kind = page['query']['kind']
        row_pin = digest(row)
        require(row_pin == selection['row_sha256'], 'Selected original row digest differs')
        identity = (kind, row_pin)
        require(identity not in seen, 'Same exact original row selected across overlapping queries')
        seen.add(identity)
        if kind == 'release':
            value = facts.fact(kind, row, frozen_case_count=report['frozen_case_count'])
        else:
            group_id = row['group_id']
            group = groups[group_id]
            group_alias = _alias(group_aliases, group_id, 'g')
            case_alias = None
            if kind.startswith('case_'):
                case_id = row['case_id']
                require(case_groups[case_id] == group_id, 'Original case group differs')
                case_alias = _alias(case_aliases, case_id, 'c')
            value = facts.fact(kind, row, group=group, group_alias=group_alias, case_alias=case_alias)
        reference = 'r' + str(number).zfill(3)
        public.append({'reference': reference, 'fact': value})
        custody.append({
            'reference': reference, **deepcopy(selection), 'kind': kind,
            'original_query_number': ref['original_query_number'],
            'query_sha256': ref['query_sha256'], 'page_sha256': ref['page_sha256'],
            'fact_sha256': digest(value),
        })
    return public, custody, group_aliases, case_aliases


def _contract():
    return {
        'format': RESPONSE,
        'packet_bytes_sha256': 'Copy the exact digest from the enclosing request.',
        'proposals': [{
            'proposal_number': 'Consecutive integer starting at 1.',
            'category': list(CATEGORIES),
            'references': 'Nonempty distinct reference IDs from this packet only.',
            'rationale': 'Nonempty text, at most 1000 characters.',
            'uncertainty': 'Nonempty text, at most 1000 characters.',
        }],
        'maximum_proposals': MAX_PROPOSALS,
        'empty_proposals_permitted': True,
    }


def prepare(report, source_pin, stages, chain_pin, selectors, *, max_bytes=MAX_REQUEST_BYTES):
    """Produce canonical request bytes and independent private original row custody."""
    facts.integer(max_bytes, 4096, MAX_REQUEST_BYTES)
    original = _original(report, source_pin, stages, chain_pin)
    public, refs, groups, cases = _selected(report, stages, original, selectors)
    packet = {
        'format': PACKET, 'selected_rows_only': True, 'selected_fact_count': len(public),
        'facts': public,
        'instructions': ('Review only the explicitly selected facts. Missing reports and noncomparable '
                         'observations are not zero measurements. Do not aggregate different metrics or '
                         'count repeated releases as independent cases. Propose bounded investigation '
                         'questions only. Do not infer causation, ROI, authority, or verified chronology. '
                         'Return only the declared response JSON and echo the supplied packet digest.'),
        'response_contract': _contract(),
        'measurement_truth_verified': False, 'case_independence_verified': False,
        'causal_effect_established': False, 'execution_authorized': False,
    }
    packet_pin = _bytes_pin(canonical(packet))
    request = {'format': REQUEST, 'packet_bytes_sha256': packet_pin, 'packet': packet}
    request_raw = canonical(request)
    require(len(request_raw) <= max_bytes, 'Selected release review request exceeds byte budget')
    result = {
        'format': CUSTODY, 'release_history_sha256': source_pin,
        'release_context_chain_sha256': chain_pin, 'selection_sha256': digest(list(selectors)),
        'packet_bytes_sha256': packet_pin, 'request_bytes_sha256': _bytes_pin(request_raw),
        'request_byte_count': len(request_raw), 'selected_fact_count': len(refs),
        'references': refs, 'private_group_aliases': groups, 'private_case_aliases': cases,
        **dict.fromkeys(cohort.FALSE_FIELDS, False),
        'case_independence_verified': False, 'provider_delivery_verified': False,
        'prior_context_consumption_verified': False, 'resolved_original_action_count': 0,
        'interpretation': ('Private original row mapping; never include this artifact in external '
                           'review material. Request preparation alone does not authorize distribution.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private release review custody exceeds byte budget')
    return {REQUEST_FILE: request_raw, CUSTODY_FILE: canonical(result)}, result


def _text(value):
    require(isinstance(value, str) and 1 <= len(value) <= MAX_TEXT and bool(value.strip())
            and all((ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) or c in '\n\t' for c in value),
            'Expected bounded nonempty untrusted review text')
    return value


def _request(request_raw):
    request = _decode(request_raw, MAX_REQUEST_BYTES, canonical_required=True)
    exact(request, ('format', 'packet_bytes_sha256', 'packet'))
    packet = request['packet']
    require(request['format'] == REQUEST and packet['format'] == PACKET
            and request['packet_bytes_sha256'] == _bytes_pin(canonical(packet))
            and packet['execution_authorized'] is False,
            'Exact minimized review request digest differs')
    rows = packet['facts']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_SELECTION
            and packet['selected_fact_count'] == len(rows)
            and [row['reference'] for row in rows] == ['r' + str(n).zfill(3) for n in range(1, len(rows) + 1)],
            'Original selected fact population differs')
    return request


def validate_return(request_raw, response_raw):
    request = _request(request_raw)
    value = _decode(response_raw, MAX_RETURN_BYTES)
    exact(value, ('format', 'packet_bytes_sha256', 'proposals'))
    require(value['format'] == RESPONSE and value['packet_bytes_sha256'] == request['packet_bytes_sha256'],
            'Returned advice must bind the supplied exact packet digest')
    available = {row['reference'] for row in request['packet']['facts']}
    rows = value['proposals']
    require(isinstance(rows, list) and len(rows) <= MAX_PROPOSALS,
            'Bounded returned proposal population required')
    for number, row in enumerate(rows, 1):
        exact(row, ('proposal_number', 'category', 'references', 'rationale', 'uncertainty'))
        require(type(row['proposal_number']) is int and row['proposal_number'] == number
                and row['category'] in CATEGORIES
                and isinstance(row['references'], list) and 1 <= len(row['references']) <= MAX_SELECTION
                and len(set(row['references'])) == len(row['references'])
                and set(row['references']) <= available,
                'Returned proposal has invalid ordinal, category or original reference')
        _text(row['rationale'])
        _text(row['uncertainty'])
    return value


def review(request_raw, custody, custody_pin, response_raw, response_pin):
    """Bind structurally valid but untrusted proposals to exact local row references."""
    require(pin(custody_pin) and custody.get(PIN) == custody_pin
            and digest({key: value for key, value in custody.items() if key != PIN}) == custody_pin
            and custody['format'] == CUSTODY
            and custody['request_bytes_sha256'] == _bytes_pin(request_raw)
            and custody['request_byte_count'] == len(request_raw)
            and all(custody.get(key) is False for key in
                    (*cohort.FALSE_FIELDS, 'case_independence_verified', 'provider_delivery_verified',
                     'prior_context_consumption_verified'))
            and custody['resolved_original_action_count'] == 0,
            'Independent original private review custody digest differs')
    require(pin(response_pin) and _bytes_pin(response_raw) == response_pin,
            'Independent exact original response byte digest required')
    request = _request(request_raw)
    facts_by_ref = {row['reference']: row['fact'] for row in request['packet']['facts']}
    references = custody['references']
    require(custody['packet_bytes_sha256'] == request['packet_bytes_sha256']
            and len(references) == len(facts_by_ref) == custody['selected_fact_count']
            and [row['reference'] for row in references] == list(facts_by_ref)
            and all(row['fact_sha256'] == digest(facts_by_ref[row['reference']]) for row in references),
            'Original request and private fact correspondence differs')
    lookup = {row['reference']: row for row in references}
    response = validate_return(request_raw, response_raw)
    result = {
        'format': RETURN_REPORT, 'release_history_sha256': custody['release_history_sha256'],
        'release_context_chain_sha256': custody['release_context_chain_sha256'],
        'custody_sha256': custody_pin, 'packet_bytes_sha256': custody['packet_bytes_sha256'],
        'response_bytes_sha256': response_pin, 'proposal_count': len(response['proposals']),
        'proposals': [{'untrusted_advice': deepcopy(row),
                       'original_references': [deepcopy(lookup[key]) for key in row['references']]}
                      for row in response['proposals']],
        **dict.fromkeys(cohort.FALSE_FIELDS, False),
        'semantic_advice_verified': False, 'provider_identity_verified': False,
        'provider_delivery_verified': False, 'human_review_declared': False,
        'case_independence_verified': False, 'resolved_original_action_count': 0,
        'interpretation': ('Structurally validated untrusted proposals only. Exact row references '
                           'do not verify the truth, relevance or safety of the advice.'),
    }
    result[RETURN_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private review return report exceeds byte budget')
    return result
