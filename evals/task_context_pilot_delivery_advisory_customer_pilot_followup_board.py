"""Private minimized static follow-up board; no active content or raw identities."""
from collections import Counter
from html import escape

from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_query as query
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-board-policy.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-board.v1'
PIN = 'advisory_customer_pilot_followup_board_sha256'
MAX_BYTES = 2 * 1024 * 1024
MODES = ('decisions_only', 'bounded_counts')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def policy(value, expected, mode, minimum):
    followup.validate(value, expected)
    require(mode in MODES, 'Explicit private board disclosure mode required')
    matrix.integer(minimum, 1, 192)
    return {'format': SPEC, 'followup_sha256': expected, 'mode': mode,
            'minimum_frozen_occurrences': minimum}


def _validate_policy(value, expected, declared, declared_pin):
    matrix.exact(declared, ('format', 'followup_sha256', 'mode', 'minimum_frozen_occurrences'))
    require(declared == policy(value, expected, declared['mode'], declared['minimum_frozen_occurrences'])
            and matrix.pin(declared_pin) and digest(declared) == declared_pin,
            'Independent board disclosure policy required')


def project(value, expected, declared, declared_pin, *, reviewed=None, review_pin=None):
    _validate_policy(value, expected, declared, declared_pin)
    f = query.specification(value, expected, reviewed=reviewed, review_pin=review_pin)
    statuses = query._filters(value, expected, reviewed, review_pin, f)
    # This is not a privacy guarantee. The frozen overall cohort is only
    # a minimum disclosure guard; no per-arm or item-level counts are shown.
    numeric = (declared['mode'] == 'bounded_counts'
               and value['frozen_occurrence_count'] >= declared['minimum_frozen_occurrences'])
    sections = []
    for priority in followup.PRIORITIES:
        items = [row for row in value['items'] if row['priority'] == priority]
        states = Counter(statuses[row['item_id']]['declaration']['state']
                         for row in items if row['item_id'] in statuses)
        overdue = any(statuses[row['item_id']]['due_state'] == 'past_declared_due'
                      for row in items if row['item_id'] in statuses)
        sections.append({'priority': priority, 'review_required': bool(items),
                         'declared_review_available': any(row['item_id'] in statuses for row in items),
                         'declared_overdue_review_present': overdue,
                         'declared_dispute_present': bool(states['disputed']),
                         'declared_more_information_required': bool(states['further_information_required']),
                         'item_count': len(items) if numeric else None})
    result = {'format': FORMAT, 'followup_sha256': expected, 'review_sha256': review_pin,
              'disclosure_policy_sha256': declared_pin, 'numeric_detail_shown': numeric,
              'original_gate_not_met_present': value['current_gate_state_counts']['does_not_meet_declared_criterion'] > 0,
              'original_gate_unresolved_present': value['current_gate_state_counts']['unresolved'] > 0,
              'historical_adverse_changed_present': value['historical_adverse_no_longer_declared_count'] > 0,
              'review_required': bool(value['items']), 'sections': sections,
              'total_item_count': value['item_count'] if numeric else None,
              'original_gate_resolved': False, 'anonymity_guaranteed': False,
              'external_distribution_authorized': False, 'deployment_approved': False,
              'execution_authorized': False}
    result[PIN] = digest(result)
    return result


def render(value, expected):
    require(value.get('format') == FORMAT and matrix.pin(expected) and value.get(PIN) == expected
            and digest({key: item for key, item in value.items() if key != PIN}) == expected
            and all(value[key] is False for key in ('original_gate_resolved', 'anonymity_guaranteed',
                                                    'external_distribution_authorized',
                                                    'deployment_approved', 'execution_authorized')),
            'Exact minimized private board required')
    numeric = value['numeric_detail_shown']
    require(type(numeric) is bool and [row['priority'] for row in value['sections']] == list(followup.PRIORITIES),
            'Invalid board section population')
    def word(flag):
        require(type(flag) is bool, 'Invalid board flag')
        return 'Present' if flag else 'Not declared'
    rows = []
    for row in value['sections']:
        matrix.exact(row, ('priority', 'review_required', 'declared_review_available',
                           'declared_overdue_review_present', 'declared_dispute_present',
                           'declared_more_information_required', 'item_count'))
        count = row['item_count']
        if numeric:
            matrix.integer(count, 0, followup.MAX_ITEMS)
        else:
            require(count is None, 'Suppressed board must not contain numeric item counts')
        cells = [escape(row['priority'].replace('_', ' ').capitalize()),
                 word(row['review_required']), word(row['declared_review_available']),
                 word(row['declared_overdue_review_present']), word(row['declared_dispute_present']),
                 word(row['declared_more_information_required'])]
        if numeric:
            cells.append(str(count))
        rows.append('<tr>' + ''.join('<td>' + cell + '</td>' for cell in cells) + '</tr>')
    if numeric:
        require(value['total_item_count'] == sum(row['item_count'] for row in value['sections']),
                'Board count arithmetic differs')
    else:
        require(value['total_item_count'] is None, 'Suppressed board total must be null')
    summary = [('Original criterion not met', value['original_gate_not_met_present']),
               ('Original criterion unresolved', value['original_gate_unresolved_present']),
               ('Historical adverse declaration changed', value['historical_adverse_changed_present']),
               ('Follow-up review required', value['review_required'])]
    headers = ('Priority', 'Review required', 'Review declaration', 'Overdue', 'Dispute', 'More information')
    if numeric:
        headers += ('Items',)
    html = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            '<title>Private pilot follow-up</title><style>'
            'body{font-family:system-ui,sans-serif;max-width:76rem;margin:2rem auto;padding:0 1rem;'
            'color:#20252a;background:#fff}table{border-collapse:collapse;width:100%}'
            'th,td{text-align:left;padding:.6rem;border-bottom:1px solid #ccc}'
            'th{background:#eee}p{line-height:1.55}.table{overflow-x:auto}'
            '</style></head><body><main><h1>Private pilot follow-up</h1>'
            '<p>Review declarations only. No original gate is resolved. No deployment, '
            'execution or external distribution is authorized. This is not anonymization.</p><ul>'
            + ''.join('<li>' + label + ': ' + word(flag) + '</li>' for label, flag in summary)
            + '</ul><h2>Review inventory</h2><p>'
            + ('Aggregate item counts explicitly enabled.' if numeric else 'Numeric detail suppressed.')
            + '</p><div class="table"><table><thead><tr>'
            + ''.join('<th scope="col">' + label + '</th>' for label in headers)
            + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div></main></body></html>')
    raw = html.encode('utf-8')
    require(len(raw) <= MAX_BYTES, 'Minimized board exceeds byte budget')
    return raw
