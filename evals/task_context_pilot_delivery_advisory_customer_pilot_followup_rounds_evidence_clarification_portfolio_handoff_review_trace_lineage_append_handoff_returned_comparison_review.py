"""Explicit scoped human inspection of returned-analysis comparisons.

Every claim occurrence in the selected question population receives
its own disposition. Repeated canonical claim bytes do not transfer
human judgments. A candidate for separate evaluation is not approval.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as text_policy
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-returned-comparison-review-scope.v1'
TEMPLATE = 'openworkgraph.delivery-advisory-returned-comparison-review-template.v1'
SPEC = 'openworkgraph.delivery-advisory-returned-comparison-review-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-returned-comparison-review.v1'
PIN = 'advisory_returned_comparison_review_sha256'
STATES = ('unreviewed', 'declined', 'requires_independent_verification', 'candidate_for_separate_evaluation')
FIELDS = ('comparison_claim_reference', 'claim_row_sha256', 'disposition', 'private_reason')
MAX_SCOPE_BYTES = 256 * 1024
MAX_TEMPLATE_BYTES = 512 * 1024
MAX_DECLARATION_BYTES = 8 * 1024 * 1024
MAX_REPORT_BYTES = 4 * 1024 * 1024
FALSE_FIELDS = (*compare.FALSE_FIELDS, 'human_identity_authenticated',
                'candidate_is_approved_knowledge', 'private_reason_transferred',
                'repeated_claim_disposition_transferred', 'unreviewed_claim_inferred_resolved')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(report, expected):
    body = dict(report)
    pin = body.pop(compare.PIN, None)
    require(matrix.pin(expected) and pin == expected and digest(body) == expected
            and report['format'] == compare.FORMAT
            and all(report.get(field) is False for field in compare.FALSE_FIELDS),
            'Exact nonauthorizing comparison report required')
    rows = report['questions']
    require(isinstance(rows, list) and 1 <= len(rows) == report['selected_human_question_count'] <= compare.questions.MAX_QUESTIONS,
            'Exact retained question population required')
    roster = {}
    for ordinal, row in enumerate(rows, 1):
        alias = 'Q%03d' % ordinal
        require(row['question_reference'] == alias and row['question_resolved_verified'] is False,
                'Exact nonauthorizing question roster required')
        roster[alias] = row
    claims = report['claims']
    require(isinstance(claims, list) and len(claims) == report['claim_occurrence_count'] <= compare.MAX_CLAIMS,
            'Exact retained claim occurrence population required')
    by_alias, counts = {}, Counter()
    for row in claims:
        alias = row['comparison_claim_reference']
        question = row['question_reference']
        require(alias not in by_alias and question in roster
                and row['claim_is_untrusted_model_output'] is True
                and row['semantic_correctness_verified'] is False
                and row['execution_authorized'] is False
                and matrix.pin(row['exact_untrusted_claim_sha256']),
                'Exact nonauthorizing comparison claim occurrence required')
        by_alias[alias] = row
        counts[question] += 1
    require(all(counts[question] == row['claim_occurrence_count'] for question, row in roster.items()),
            'Exact per-question claim denominator differs')
    return roster, by_alias


def scope(report, expected, package_pin, selected):
    roster, _ = _context(report, expected)
    require(matrix.pin(package_pin) and isinstance(selected, (tuple, list))
            and 1 <= len(selected) <= len(roster)
            and all(type(alias) is str and alias in roster for alias in selected)
            and list(selected) == sorted(set(selected)),
            'Explicit distinct ordered selected question aliases required')
    value = {
        'format': SCOPE, 'comparison_sha256': expected, 'comparison_package_sha256': package_pin,
        'selected_questions': [{'question_reference': alias, 'question_row_sha256': digest(roster[alias])}
                               for alias in selected],
        'execution_authorized': False,
    }
    require(len(canonical(value)) <= MAX_SCOPE_BYTES, 'Private review scope exceeds byte budget')
    return value


def validate_scope(report, expected, package_pin, value, value_pin):
    matrix.exact(value, ('format', 'comparison_sha256', 'comparison_package_sha256',
                         'selected_questions', 'execution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == SCOPE
            and isinstance(value['selected_questions'], list), 'Independent exact review scope required')
    aliases = []
    for row in value['selected_questions']:
        matrix.exact(row, ('question_reference', 'question_row_sha256'))
        aliases.append(row['question_reference'])
    require(scope(report, expected, package_pin, aliases) == value,
            'Exact retained review scope differs from original question population')
    return value


def template(report, expected, package_pin, spec, spec_pin):
    roster, claims = _context(report, expected)
    validate_scope(report, expected, package_pin, spec, spec_pin)
    selected = {row['question_reference'] for row in spec['selected_questions']}
    rows = [{ 'comparison_claim_reference': alias, 'claim_row_sha256': digest(row),
              'disposition': None, 'private_reason': None}
            for alias, row in claims.items() if row['question_reference'] in selected]
    value = {
        'format': TEMPLATE, 'comparison_sha256': expected, 'comparison_package_sha256': package_pin,
        'scope_bytes_sha256': spec_pin, 'selected_question_references': sorted(selected),
        'original_question_count': len(roster), 'selected_question_count': len(selected),
        'original_claim_occurrence_count': len(claims), 'selected_claim_occurrence_count': len(rows),
        'claims': rows, 'explicit_disposition_required_per_selected_occurrence': True,
        'execution_authorized': False,
    }
    require(len(canonical(value)) <= MAX_TEMPLATE_BYTES, 'Private review worksheet exceeds byte budget')
    return value


def declaration(*args, template_pin, choices):
    blank = template(*args)
    require(matrix.pin(template_pin) and digest(blank) == template_pin,
            'Independent exact blank review worksheet required')
    require(isinstance(choices, (list, tuple)) and len(choices) == len(blank['claims']),
            'Every selected claim occurrence requires explicit human disposition')
    rows = []
    for original, choice in zip(blank['claims'], choices):
        require(isinstance(choice, (list, tuple)) and len(choice) == len(FIELDS),
                'Exact claim alias, digest, disposition and private reason required')
        row = dict(zip(FIELDS, choice))
        state, reason = row['disposition'], row['private_reason']
        require(all(row[key] == original[key] for key in FIELDS[:2]) and state in STATES,
                'Exact ordered selected claim occurrence required')
        if state == STATES[0]:
            require(reason is None, 'Unreviewed claim cannot carry private reason')
        else:
            text_policy._text(reason)
        rows.append(row)
    result = {
        'format': SPEC, 'comparison_sha256': blank['comparison_sha256'],
        'comparison_package_sha256': blank['comparison_package_sha256'],
        'scope_bytes_sha256': blank['scope_bytes_sha256'], 'review_template_bytes_sha256': template_pin,
        'claims': rows, 'candidate_is_not_approval': True, 'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_DECLARATION_BYTES, 'Private review declaration exceeds byte budget')
    return result


def validate_declaration(*args, template_pin, value, value_pin):
    matrix.exact(value, ('format', 'comparison_sha256', 'comparison_package_sha256',
                         'scope_bytes_sha256', 'review_template_bytes_sha256', 'claims',
                         'candidate_is_not_approval', 'execution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == SPEC
            and isinstance(value['claims'], list), 'Independent exact retained review declaration required')
    choices = []
    for row in value['claims']:
        matrix.exact(row, FIELDS)
        choices.append(tuple(row[key] for key in FIELDS))
    require(declaration(*args, template_pin=template_pin, choices=choices) == value,
            'Exact retained review declaration differs from explicit dispositions')
    return value


def _denominator(rows):
    counts = Counter(row['disposition'] for row in rows)
    return {
        'selected_claim_occurrence_count': len(rows),
        'disposition_counts': {state: counts[state] for state in STATES},
        'nonunreviewed_disposition_count': len(rows)-counts[STATES[0]],
        'zero_selected_claims': not rows,
        'all_selected_claims_explicitly_reviewed': bool(rows) and not counts[STATES[0]],
    }


def project(*args, template_pin, value, value_pin):
    report, expected, package_pin, spec, spec_pin = args
    roster, claims = _context(report, expected)
    declared = validate_declaration(*args, template_pin=template_pin, value=value, value_pin=value_pin)
    selected = {row['question_reference'] for row in spec['selected_questions']}
    reviewed = []
    for choice in declared['claims']:
        original = claims[choice['comparison_claim_reference']]
        reviewed.append({
            'comparison_claim_reference': choice['comparison_claim_reference'],
            'question_reference': original['question_reference'],
            'response_reference': original['response_reference'],
            'claim_kind': original['claim_kind'],
            'claim_row_sha256': choice['claim_row_sha256'],
            'exact_untrusted_claim_sha256': original['exact_untrusted_claim_sha256'],
            'disposition': choice['disposition'],
            'private_reason_supplied': choice['private_reason'] is not None,
            'claim_approved': False,
        })
    rows = []
    for alias in roster:
        if alias in selected:
            local = [row for row in reviewed if row['question_reference'] == alias]
            require(len(local) == roster[alias]['claim_occurrence_count'],
                    'Exact selected question claim denominator differs')
            rows.append({'question_reference': alias, **_denominator(local),
                         'question_resolved_verified': False})
    by_alias = {row['comparison_claim_reference']: row for row in reviewed}
    groups = []
    for group in report['exact_claim_groups']:
        refs = group['comparison_claim_references']
        if group['question_reference'] not in selected:
            continue
        require(all(ref in by_alias for ref in refs), 'Exact selected repeated claim population differs')
        local = [by_alias[ref] for ref in refs]
        groups.append({
            'question_reference': group['question_reference'],
            'exact_untrusted_claim_sha256': group['exact_untrusted_claim_sha256'],
            'comparison_claim_references': refs, **_denominator(local),
            'mixed_explicit_dispositions': len({row['disposition'] for row in local}) > 1,
            'dispositions_not_transferred_between_occurrences': True,
        })
    result = {
        'format': FORMAT, 'comparison_sha256': expected, 'comparison_package_sha256': package_pin,
        'scope_bytes_sha256': spec_pin, 'review_template_bytes_sha256': template_pin,
        'human_review_declaration_bytes_sha256': value_pin,
        'original_question_count': len(roster), 'selected_question_count': len(selected),
        'omitted_question_count': len(roster)-len(selected),
        'original_claim_occurrence_count': len(claims),
        'omitted_claim_occurrence_count': len(claims)-len(reviewed),
        'supplied_response_count': report['supplied_response_count'],
        **_denominator(reviewed),
        'questions': rows, 'claims': reviewed, 'exact_claim_groups': groups,
        'every_selected_claim_occurrence_accounted_for': True,
        'zero_claim_questions_not_counted_as_review_completed': True,
        'private_reason_retained_separately': True,
        'separate_human_evaluation_and_source_verification_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private comparison review exceeds byte budget')
    return result
