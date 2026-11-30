"""Deterministic human investigation declarations over exact mixed advisory returns.

This pure projection validates local declarations, not reviewer identity,
semantic correctness or permission. No original action is resolved.
"""
from copy import deepcopy
from hashlib import sha256
import json
import re

RETURN_REPORT = 'openworkgraph.delivery-advisory-mixed-review-return-report.v1'
RETURN_PIN = 'advisory_mixed_review_return_sha256'
TEMPLATE = 'openworkgraph.delivery-advisory-mixed-human-template.v1'
DECLARATION = 'openworkgraph.delivery-advisory-mixed-human-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-mixed-human-review.v1'
TEMPLATE_PIN = 'advisory_mixed_human_template_sha256'
PIN = 'advisory_mixed_human_review_sha256'
STATES = ('pending', 'investigate', 'need_more_context', 'decline')
MAX_PROPOSALS = 32
MAX_NOTE = 2000
MAX_DECLARATION = 256 * 1024
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(value):
    return sha256(canonical(value)).hexdigest()


def pin(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def exact(value, fields):
    require(isinstance(value, dict) and set(value) == set(fields), 'Unexpected human review declaration fields')


def _check_digest(value, field, expected):
    require(isinstance(value, dict) and pin(expected) and value.get(field) == expected
            and digest({k: v for k, v in value.items() if k != field}) == expected,
            'Independent retained review digest differs')


def _source(report, expected):
    _check_digest(report, RETURN_PIN, expected)
    require(report['format'] == RETURN_REPORT
            and all(report.get(key) is False for key in (
                'semantic_advice_verified', 'provider_identity_verified', 'provider_delivery_verified',
                'human_review_declared', 'historical_completeness_verified',
                'external_distribution_authorized', 'execution_authorized'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected an unresolved structurally validated mixed advisory return')
    proposals = report['proposals']
    require(isinstance(proposals, list) and 0 <= len(proposals) <= MAX_PROPOSALS
            and report['proposal_count'] == len(proposals), 'Original proposal population differs')
    for number, row in enumerate(proposals, 1):
        exact(row, ('untrusted_advice', 'original_references'))
        proposal = row['untrusted_advice']
        require(type(proposal['proposal_number']) is int and proposal['proposal_number'] == number
                and isinstance(proposal['references'], list) and bool(proposal['references'])
                and len(set(proposal['references'])) == len(proposal['references'])
                and proposal['references'] == [ref['reference'] for ref in row['original_references']],
                'Original proposal reference population differs')
    return proposals


def template(report, expected):
    proposals = _source(report, expected)
    result = {
        'format': TEMPLATE, 'original_return_sha256': expected,
        'proposal_count': len(proposals),
        'proposals': [{'proposal_number': number, 'proposal_sha256': digest(row),
                       'references': list(row['untrusted_advice']['references'])}
                      for number, row in enumerate(proposals, 1)],
        'reviewer_identity_verified': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
    }
    result[TEMPLATE_PIN] = digest(result)
    return result


def declaration(report, expected, reviewer_label):
    require(isinstance(reviewer_label, str) and ID.fullmatch(reviewer_label),
            'Explicit private local reviewer label required')
    original = template(report, expected)
    return {
        'format': DECLARATION, 'original_return_sha256': expected,
        'template_sha256': original[TEMPLATE_PIN], 'reviewer_label': reviewer_label,
        'proposals': [{**row, 'state': 'pending', 'note': None} for row in original['proposals']],
    }


def _note(value, state):
    if state == 'pending':
        require(value is None, 'Pending proposal cannot contain a declared decision note')
        return None
    require(isinstance(value, str) and 1 <= len(value) <= MAX_NOTE and bool(value.strip())
            and all(ord(c) >= 32 or c in '\n\t' for c in value),
            'Explicit bounded private decision note required')
    return value


def review(report, expected, value, declaration_pin):
    """Keep every original proposal, including pending and declined proposals."""
    original = template(report, expected)
    require(pin(declaration_pin) and digest(value) == declaration_pin
            and len(canonical(value)) <= MAX_DECLARATION,
            'Independent exact human declaration digest required')
    exact(value, ('format', 'original_return_sha256', 'template_sha256', 'reviewer_label', 'proposals'))
    require(value['format'] == DECLARATION and value['original_return_sha256'] == expected
            and value['template_sha256'] == original[TEMPLATE_PIN]
            and isinstance(value['reviewer_label'], str) and ID.fullmatch(value['reviewer_label']),
            'Human declaration does not bind the exact original template')
    rows = value['proposals']
    require(isinstance(rows, list) and len(rows) == original['proposal_count'],
            'Every original proposal requires an explicit declaration')
    counts = dict.fromkeys(STATES, 0)
    results = []
    for row, header, source in zip(rows, original['proposals'], report['proposals']):
        exact(row, ('proposal_number', 'proposal_sha256', 'references', 'state', 'note'))
        require(type(row['proposal_number']) is int
                and all(row[key] == header[key] for key in header)
                and row['state'] in STATES, 'Original proposal declaration correspondence differs')
        state = row['state']
        note = _note(row['note'], state)
        counts[state] += 1
        results.append({
            **deepcopy(header), 'declared_human_disposition': state,
            'private_decision_note': note, 'original_untrusted_proposal': deepcopy(source),
            'original_action_resolved': False, 'execution_authorized': False,
        })
    result = {
        'format': FORMAT, 'original_return_sha256': expected,
        'template_sha256': original[TEMPLATE_PIN], 'declaration_sha256': declaration_pin,
        'private_reviewer_label': value['reviewer_label'],
        'proposal_count': len(results), 'disposition_counts': counts,
        'all_proposals_have_nonpending_declarations': counts['pending'] == 0 and bool(results),
        'no_original_proposals': not results,
        'proposals': results, 'reviewer_identity_verified': False,
        'semantic_advice_verified': False, 'historical_completeness_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Local declared human investigation choices only. An investigate disposition '
                           'is not an approval to execute, close a gate or change original business policy.'),
    }
    result[PIN] = digest(result)
    return result
