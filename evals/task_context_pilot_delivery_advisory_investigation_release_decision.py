"""Explicit private human dispositions over retained release review advice.

The caller must independently reproduce the original return report from its
complete source custody. A local reviewer label does not authenticate a
person, establish advice truth, or authorize an action.
"""
from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
import re

from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

RETURN_FORMAT = 'openworkgraph.delivery-advisory-release-review-return.v1'
RETURN_PIN = 'advisory_release_review_return_sha256'
TEMPLATE = 'openworkgraph.delivery-advisory-release-review-decision-template.v1'
DECLARATION = 'openworkgraph.delivery-advisory-release-review-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-release-review-human-dispositions.v1'
TEMPLATE_PIN = 'advisory_release_review_decision_template_sha256'
PIN = 'advisory_release_review_human_dispositions_sha256'
STATES = ('pending', 'investigate', 'need_more_context', 'decline')
MAX_PROPOSALS = 32
MAX_REFERENCES = 64
MAX_NOTE = 2000
MAX_DECLARATION_BYTES = 256 * 1024
MAX_REPORT_BYTES = 1024 * 1024
LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
REFERENCE = re.compile(r'r[0-9]{3}\Z')
FALSE_FIELDS = ('semantic_advice_verified', 'provider_identity_verified', 'provider_delivery_verified',
                'human_review_declared', 'historical_completeness_verified',
                'measurement_truth_verified', 'case_independence_verified', 'causal_effect_established',
                'business_outcome_verified', 'roi_established', 'production_deployment_approved',
                'external_distribution_authorized', 'execution_authorized')
require = facts.require


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(value):
    return sha256(canonical(value)).hexdigest()


def exact(value, fields):
    require(isinstance(value, dict) and set(value) == set(fields), 'Unexpected release decision fields')


def _reference(value):
    require(isinstance(value, str) and REFERENCE.fullmatch(value)
            and 1 <= int(value[1:]) <= MAX_REFERENCES, 'Invalid original opaque reference')
    return value


def _reviewer(value):
    require(isinstance(value, str) and LABEL.fullmatch(value), 'Explicit bounded local reviewer label required')
    return value


def _source(report, expected):
    require(isinstance(report, dict) and facts.pin(expected) and report.get(RETURN_PIN) == expected
            and digest({key: value for key, value in report.items() if key != RETURN_PIN}) == expected
            and report['format'] == RETURN_FORMAT
            and all(report.get(key) is False for key in FALSE_FIELDS)
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected exact retained unresolved release advice report')
    for key in ('release_history_sha256', 'release_context_chain_sha256', 'custody_sha256',
                'packet_bytes_sha256', 'response_bytes_sha256'):
        require(facts.pin(report[key]), 'Original release review source digest differs')
    rows = report['proposals']
    require(isinstance(rows, list) and 0 <= len(rows) <= MAX_PROPOSALS
            and type(report['proposal_count']) is int and report['proposal_count'] == len(rows),
            'Original returned proposal population differs')
    for number, row in enumerate(rows, 1):
        exact(row, ('untrusted_advice', 'original_references'))
        original = row['untrusted_advice']
        exact(original, ('proposal_number', 'category', 'references', 'rationale', 'uncertainty'))
        require(type(original['proposal_number']) is int and original['proposal_number'] == number
                and isinstance(original['references'], list) and 1 <= len(original['references']) <= MAX_REFERENCES,
                'Original proposal ordinal or reference population differs')
        references = [_reference(value) for value in original['references']]
        require(len(set(references)) == len(references) and isinstance(row['original_references'], list)
                and [item['reference'] for item in row['original_references']] == references,
                'Original proposal reference correspondence differs')
        require(all(facts.pin(item['row_sha256']) and facts.pin(item['page_sha256'])
                    and facts.pin(item['fact_sha256']) for item in row['original_references']),
                'Original proposal lacks exact retained row references')
    return rows


def template(report, expected):
    rows = _source(report, expected)
    result = {
        'format': TEMPLATE, 'return_report_sha256': expected,
        'proposal_count': len(rows),
        'proposals': [{'proposal_number': number, 'proposal_sha256': digest(row),
                       'references': list(row['untrusted_advice']['references'])}
                      for number, row in enumerate(rows, 1)],
        'reviewer_identity_verified': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
    }
    result[TEMPLATE_PIN] = digest(result)
    return result


def declaration(report, expected, reviewer_label):
    original = template(report, expected)
    return {'format': DECLARATION, 'return_report_sha256': expected,
            'template_sha256': original[TEMPLATE_PIN], 'reviewer_label': _reviewer(reviewer_label),
            'proposals': [{**row, 'state': 'pending', 'declared_review_date': None, 'note': None}
                          for row in original['proposals']]}


def _decision(row):
    state = row['state']
    require(state in STATES, 'Unsupported explicit release proposal disposition')
    day, note = row['declared_review_date'], row['note']
    if state == 'pending':
        require(day is None and note is None, 'Pending disposition cannot contain a declared decision')
    else:
        require(isinstance(day, str) and len(day) == 10 and date.fromisoformat(day).isoformat() == day,
                'Explicit canonical local review date required')
        require(isinstance(note, str) and 1 <= len(note) <= MAX_NOTE and bool(note.strip())
                and all((ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) or c in '\n\t' for c in note),
                'Explicit bounded private decision note required')
    return state, day, note


def review(report, expected, value, declaration_pin):
    """Keep every original proposal, including pending and declined declarations."""
    original = template(report, expected)
    exact(value, ('format', 'return_report_sha256', 'template_sha256', 'reviewer_label', 'proposals'))
    require(facts.pin(declaration_pin) and digest(value) == declaration_pin
            and len(canonical(value)) <= MAX_DECLARATION_BYTES
            and value['format'] == DECLARATION and value['return_report_sha256'] == expected
            and value['template_sha256'] == original[TEMPLATE_PIN],
            'Independent exact original human decision declaration required')
    reviewer = _reviewer(value['reviewer_label'])
    rows = value['proposals']
    require(isinstance(rows, list) and len(rows) == original['proposal_count'],
            'Every original release proposal requires an explicit declaration')
    counts = dict.fromkeys(STATES, 0)
    results = []
    for row, header, source in zip(rows, original['proposals'], report['proposals']):
        exact(row, ('proposal_number', 'proposal_sha256', 'references', 'state', 'declared_review_date', 'note'))
        require(type(row['proposal_number']) is int and all(row[key] == header[key] for key in header),
                'Original proposal decision identity differs')
        state, day, note = _decision(row)
        counts[state] += 1
        results.append({**deepcopy(header), 'declared_human_disposition': state,
                        'declared_review_date': day, 'private_decision_note': note,
                        'original_untrusted_proposal': deepcopy(source),
                        'original_action_resolved': False, 'execution_authorized': False})
    result = {
        'format': FORMAT, 'return_report_sha256': expected,
        'template_sha256': original[TEMPLATE_PIN], 'declaration_sha256': declaration_pin,
        'private_reviewer_label': reviewer, 'proposal_count': len(results), 'disposition_counts': counts,
        'all_proposals_have_nonpending_declarations': bool(results) and counts['pending'] == 0,
        'no_original_proposals': not results, 'proposals': results,
        **dict.fromkeys(FALSE_FIELDS, False), 'reviewer_identity_verified': False,
        'local_declaration_retained': True, 'human_review_declared': counts['pending'] < len(results),
        'chronological_order_verified': False, 'resolved_original_action_count': 0,
        'interpretation': ('Explicit local human investigation declarations only. A declared investigate '
                           'decision is not permission, verified reviewer identity, validated advice, '
                           'actual execution, or resolution of an original business action.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private release decision report exceeds byte budget')
    return result
