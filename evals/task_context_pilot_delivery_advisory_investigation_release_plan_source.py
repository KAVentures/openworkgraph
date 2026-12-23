"""Validate the release-review source of an ordinary investigation plan.

This adapter never converts a release proposal into a mixed-review proposal.
It preserves the original review digest, proposal identities and private
references, while permitting reuse of the common investigation contract.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

KIND = 'release_review'
require = facts.require
ROW_FIELDS = ('proposal_number', 'proposal_sha256', 'references',
              'declared_human_disposition', 'declared_review_date',
              'private_decision_note', 'original_untrusted_proposal',
              'original_action_resolved', 'execution_authorized')
CATEGORIES = ('investigate_missingness', 'investigate_retention',
              'investigate_metric_definition', 'investigate_comparability',
              'request_more_context')


def source(report, expected):
    require(isinstance(report, dict) and facts.pin(expected)
            and report.get(decision.PIN) == expected
            and decision.digest({key: value for key, value in report.items() if key != decision.PIN}) == expected
            and report['format'] == decision.FORMAT,
            'Independent retained release decision digest differs')
    require(all(report.get(key) is False for key in decision.FALSE_FIELDS if key != 'human_review_declared')
            and report.get('reviewer_identity_verified') is False
            and report.get('chronological_order_verified') is False
            and report.get('local_declaration_retained') is True
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected unresolved original release review declarations')
    for key in ('return_report_sha256', 'template_sha256', 'declaration_sha256'):
        require(facts.pin(report[key]), 'Original release decision source pin differs')
    decision._reviewer(report['private_reviewer_label'])
    rows = report['proposals']
    require(isinstance(rows, list) and 0 <= len(rows) <= decision.MAX_PROPOSALS
            and type(report['proposal_count']) is int and report['proposal_count'] == len(rows),
            'Original release proposal population differs')
    counts = dict.fromkeys(decision.STATES, 0)
    for number, row in enumerate(rows, 1):
        decision.exact(row, ROW_FIELDS)
        state = row['declared_human_disposition']
        require(type(row['proposal_number']) is int and row['proposal_number'] == number
                and facts.pin(row['proposal_sha256'])
                and row['original_action_resolved'] is False
                and row['execution_authorized'] is False,
                'Original release proposal identity or authority differs')
        decision._decision({'state': state, 'declared_review_date': row['declared_review_date'],
                            'note': row['private_decision_note']})
        original = row['original_untrusted_proposal']
        decision.exact(original, ('untrusted_advice', 'original_references'))
        advice = original['untrusted_advice']
        decision.exact(advice, ('proposal_number', 'category', 'references', 'rationale', 'uncertainty'))
        require(decision.digest(original) == row['proposal_sha256']
                and type(advice['proposal_number']) is int and advice['proposal_number'] == number
                and advice['category'] in CATEGORIES
                and isinstance(row['references'], list) and 1 <= len(row['references']) <= decision.MAX_REFERENCES
                and row['references'] == advice['references'],
                'Original release proposal digest, category or reference population differs')
        references = [decision._reference(value) for value in row['references']]
        retained = original['original_references']
        require(len(set(references)) == len(references) and isinstance(retained, list)
                and [item['reference'] for item in retained] == references,
                'Original release reference correspondence differs')
        require(all(facts.pin(item['row_sha256']) and facts.pin(item['page_sha256'])
                    and facts.pin(item['fact_sha256']) for item in retained),
                'Original release proposal lacks exact retained reference pins')
        counts[state] += 1
    require(report['disposition_counts'] == counts
            and report['human_review_declared'] is (counts['pending'] < len(rows))
            and report['all_proposals_have_nonpending_declarations'] is (bool(rows) and counts['pending'] == 0)
            and report['no_original_proposals'] is (not rows),
            'Original release decision coverage differs')
    return deepcopy(rows)


def origin(report, expected):
    source(report, expected)
    return {'source_kind': KIND, 'release_decision_sha256': expected,
            'release_return_report_sha256': report['return_report_sha256'],
            'release_declaration_sha256': report['declaration_sha256']}


def check_due_dates(rows, tasks):
    """A proposed task cannot predate its explicitly declared review date."""
    eligible = {row['proposal_number']: row['declared_review_date'] for row in rows
                if row['declared_human_disposition'] == 'investigate'}
    for task in tasks:
        for number in task['proposal_numbers']:
            require(number in eligible and eligible[number] <= task['due_date'],
                    'Task due date predates its declared release review or refers to an ineligible proposal')
