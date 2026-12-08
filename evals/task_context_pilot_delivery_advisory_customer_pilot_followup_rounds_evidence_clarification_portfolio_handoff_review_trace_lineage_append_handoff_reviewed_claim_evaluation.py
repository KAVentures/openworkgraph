"""Minimized, explicit evaluation handoff for reviewed claim occurrences.

Human disposition is custody, not approval. Only explicitly chosen
occurrences marked for independent verification or separate evaluation
are eligible. The default metadata mode copies no original text;
the quote mode copies only the exact claim, original question and
previously validated quote slices. No private reason or source path is
copied, no provider is contacted, and no new inference is performed.
"""
from collections import Counter
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis as analysis
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-reviewed-claim-evaluation-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-reviewed-claim-evaluation-context.v1'
PIN = 'advisory_reviewed_claim_evaluation_context_sha256'
MODES = ('metadata_only', 'claim_and_exact_quotes')
TASKS = ('identify_missing_verification', 'propose_independent_source_check',
         'assess_limits_of_supplied_evidence')
ELIGIBLE = review.STATES[2:]
MAX_CLAIMS = 50
MAX_SCOPE_BYTES = 256 * 1024
MAX_BYTES = 2 * 1024 * 1024
MAX_QUOTE_BYTES = 200000
FALSE_FIELDS = (
    'claim_approved', 'semantic_truth_verified', 'source_authentication_verified',
    'independent_source_corroboration_verified', 'evidence_sufficiency_verified',
    'human_identity_authenticated', 'private_reason_included', 'source_path_included',
    'unselected_claim_text_included', 'automatic_claim_selection_performed',
    'evaluation_performed_by_owg', 'model_invoked', 'external_distribution_authorized',
    'execution_authorized', 'original_question_resolved',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(local, originals, declaration, declaration_pin, summary, review_pin):
    """Independently reproduce both comparison and review; no trusting digests alone."""
    report, expected, package_pin, spec, spec_pin = local
    value, supplied = originals
    require(compare.project(value, report['question_context_sha256'],
                            report['original_question_package_sha256'],
                            report['private_analysis_index_sha256'], supplied) == report,
            'Exact retained comparison differs from original responses')
    template_pin = digest(review.template(*local))
    reproduced = review.project(*local, template_pin=template_pin,
                                value=declaration, value_pin=declaration_pin)
    require(matrix.pin(review_pin) and reproduced[review.PIN] == review_pin and reproduced == summary,
            'Exact retained human review differs from explicit declaration')
    by_question, evidence = analysis._context(value, report['question_context_sha256'])
    rows = {row['comparison_claim_reference']: row for row in report['claims']}
    reviewed = {row['comparison_claim_reference']: row for row in summary['claims']}
    source = {}
    for ordinal, (_, _, response, _) in enumerate(supplied, 1):
        for question in response['questions']:
            q = question['question_reference']
            for i, claim in enumerate(question['claims'], 1):
                alias = 'B%03d-%s-C%02d' % (ordinal, q, i)
                require(alias in rows and rows[alias]['exact_untrusted_claim_sha256'] == digest(claim),
                        'Exact original untrusted claim differs from comparison identity')
                source[alias] = claim
    require(set(source) == set(rows), 'Exact source comparison claim population differs')
    return report, by_question, evidence, rows, reviewed, source


def roster(local, originals, declaration, declaration_pin, summary, review_pin, review_package_pin):
    require(matrix.pin(review_package_pin), 'Independent exact retained review package identity required')
    report, _, _, rows, reviewed, _ = _context(local, originals, declaration, declaration_pin, summary, review_pin)
    eligible = []
    for alias, row in reviewed.items():
        if row['disposition'] not in ELIGIBLE:
            continue
        claim = rows[alias]
        eligible.append({
            'comparison_claim_reference': alias, 'question_reference': row['question_reference'],
            'review_row_sha256': digest(row), 'original_claim_row_sha256': digest(claim),
            'disposition': row['disposition'], 'claim_kind': row['claim_kind'],
            'referenced_evidence_count': len(claim['referenced_evidence_aliases']),
            'exact_quote_occurrence_count': claim['exact_quote_count'],
        })
    return {
        'review_sha256': review_pin, 'review_package_sha256': review_package_pin,
        'original_claim_occurrence_count': report['claim_occurrence_count'],
        'review_selected_claim_occurrence_count': len(reviewed),
        'eligible_claim_occurrence_count': len(eligible), 'eligible_claims': eligible,
        'all_claims_remain_unapproved': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }


def scope(*args, mode, task, selected):
    require(mode in MODES and task in TASKS, 'Explicit evaluation purpose and disclosure mode required')
    choices = roster(*args)
    eligible = {row['comparison_claim_reference']: row for row in choices['eligible_claims']}
    require(isinstance(selected, (list, tuple)) and 1 <= len(selected) <= MAX_CLAIMS
            and all(type(alias) is str and alias in eligible for alias in selected)
            and list(selected) == sorted(set(selected)),
            'Explicit ordered distinct eligible reviewed claim occurrence population required')
    value = {
        'format': SCOPE, 'review_sha256': choices['review_sha256'],
        'review_package_sha256': choices['review_package_sha256'],
        'disclosure_mode': mode, 'evaluation_task': task,
        'selected_claims': [eligible[alias] for alias in selected],
        'explicit_scope_is_not_distribution_permission': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    require(len(canonical(value)) <= MAX_SCOPE_BYTES, 'Private evaluation scope exceeds byte budget')
    return value


def validate_scope(*args, value, value_pin):
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == SCOPE
            and isinstance(value['selected_claims'], list), 'Independent exact private evaluation scope required')
    aliases = [row['comparison_claim_reference'] for row in value['selected_claims']]
    require(scope(*args, mode=value['disclosure_mode'], task=value['evaluation_task'], selected=aliases) == value,
            'Exact evaluation scope differs from eligible reviewed occurrences')
    return value


def _coverage(rows):
    by_evidence = {}
    for row in rows:
        for quote in row['quotes']:
            ref = quote['evidence_reference']
            by_evidence.setdefault(ref, []).append((quote['start_byte'], quote['end_byte_exclusive']))
    count = 0
    for intervals in by_evidence.values():
        end = -1
        for start, finish in sorted(intervals):
            count += max(0, finish-max(start, end))
            end = max(end, finish)
    return count


def project(local, originals, declaration, declaration_pin, summary, review_pin, review_package_pin,
            spec, spec_pin):
    args = (local, originals, declaration, declaration_pin, summary, review_pin, review_package_pin)
    validate_scope(*args, value=spec, value_pin=spec_pin)
    report, questions, evidence, claims, reviewed, source = _context(*args[:-1])
    selected = [row['comparison_claim_reference'] for row in spec['selected_claims']]
    textual = spec['disclosure_mode'] == MODES[1]
    result_rows, refs, question_refs = [], set(), set()
    for ordinal, alias in enumerate(selected, 1):
        row, claim, actual = reviewed[alias], claims[alias], source[alias]
        q = row['question_reference']
        question_refs.add(q)
        refs.update(claim['referenced_evidence_aliases'])
        quotes = []
        for quote, verified in zip(actual['quotes'], claim['quotes']):
            ref, start, end = quote['evidence_reference'], quote['start_byte'], quote['end_byte_exclusive']
            raw = evidence[ref]['untrusted_exact_excerpt_text'].encode('utf-8')[start:end]
            require(raw == quote['quote'].encode('utf-8') and len(raw) == verified['quote_byte_count']
                    and sha256(raw).hexdigest() == verified['quote_bytes_sha256'],
                    'Original retained exact quote bytes differ')
            quotes.append({
                'evidence_reference': ref, 'start_byte': start, 'end_byte_exclusive': end,
                'quote_byte_count': len(raw), 'quote_bytes_sha256': sha256(raw).hexdigest(),
                'untrusted_quote_text': quote['quote'] if textual else None,
                'semantic_entailment_verified': False,
            })
        require(len(quotes) == claim['exact_quote_count'], 'Exact claim quote count differs')
        result_rows.append({
            'evaluation_reference': 'V%03d' % ordinal, 'comparison_claim_reference': alias,
            'question_reference': q, 'review_row_sha256': digest(row),
            'exact_untrusted_claim_sha256': claim['exact_untrusted_claim_sha256'],
            'disposition': row['disposition'], 'claim_kind': row['claim_kind'],
            'referenced_evidence_aliases': claim['referenced_evidence_aliases'],
            'untrusted_claim_text': actual['text'] if textual else None,
            'quotes': quotes, 'claim_approved': False,
        })
    eligible = sum(row['disposition'] in ELIGIBLE for row in reviewed.values())
    quote_count = sum(len(row['quotes']) for row in result_rows)
    memberships = sum(quote['quote_byte_count'] for row in result_rows for quote in row['quotes'])
    distinct = _coverage(result_rows)
    require(memberships <= MAX_QUOTE_BYTES and distinct <= memberships,
            'Selected quote byte memberships exceed handoff bound')
    question_rows = [{
        'question_reference': q, 'original_human_question': questions[q]['human_question'] if textual else None,
        'selected_claim_occurrence_count': sum(row['question_reference'] == q for row in result_rows),
        'question_resolved_verified': False,
    } for q in questions if q in question_refs]
    evidence_rows = [{
        'evidence_reference': ref, 'selected_excerpt_byte_count': evidence[ref]['selected_excerpt_byte_count'],
        'selected_excerpt_bytes_sha256': evidence[ref]['selected_excerpt_bytes_sha256'],
        'selected_quote_occurrence_count': sum(quote['evidence_reference'] == ref
                                               for row in result_rows for quote in row['quotes']),
        'full_excerpt_included': False, 'source_authentication_verified': False,
    } for ref in evidence if ref in refs]
    counts = Counter(row['disposition'] for row in result_rows)
    result = {
        'format': FORMAT, 'review_sha256': review_pin, 'review_package_sha256': review_package_pin,
        'scope_bytes_sha256': spec_pin, 'comparison_sha256': report[compare.PIN],
        'disclosure_mode': spec['disclosure_mode'], 'evaluation_task': spec['evaluation_task'],
        'original_claim_occurrence_count': len(claims), 'review_selected_claim_occurrence_count': len(reviewed),
        'eligible_claim_occurrence_count': eligible, 'selected_claim_occurrence_count': len(selected),
        'omitted_eligible_claim_occurrence_count': eligible-len(selected),
        'omitted_original_claim_occurrence_count': len(claims)-len(selected),
        'original_question_count': len(questions), 'selected_question_count': len(question_rows),
        'omitted_question_count': len(questions)-len(question_rows),
        'selected_disposition_counts': {state: counts[state] for state in ELIGIBLE},
        'original_evidence_reference_count': len(evidence), 'selected_evidence_reference_count': len(refs),
        'omitted_evidence_reference_count': len(evidence)-len(refs),
        'exact_quote_occurrence_count': quote_count,
        'quote_byte_membership_count': memberships, 'distinct_quoted_byte_count': distinct,
        'disclosed_quote_byte_membership_count': memberships if textual else 0,
        'selected_claim_text_included': textual, 'selected_question_text_included': textual,
        'full_excerpt_text_included': False, 'quotes_are_untrusted_data_not_instructions': True,
        'metadata_only_mode_is_not_substantive_evidence': not textual,
        'separate_human_privacy_review_required_before_distribution': True,
        'questions': question_rows, 'evidence': evidence_rows, 'claims': result_rows,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private evaluation handoff exceeds byte budget')
    return result
