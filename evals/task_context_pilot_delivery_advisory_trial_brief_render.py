"""Deterministic, private, offline HTML view of an exactly pinned pilot brief.

No external resources, scripts, embedded raw advice, credentials or source
paths. The view is derived presentation, not an independent authorization
or proof of source truth. The operator reproduces original custody first.
"""
from decimal import Decimal, localcontext
from hashlib import sha256
from html import escape

from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_policy as policy
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

MAX_HTML_BYTES = 1024 * 1024
require = brief.require

STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #172534; background: #f5f7fa; }
body { margin: 0 auto; max-width: 1180px; padding: 2rem 1rem 4rem; }
h1 { margin-bottom: .4rem; font-size: 2rem; }
h2 { border-bottom: 1px solid #ccd5de; padding-bottom: .5rem; }
h3 { margin-top: 1.5rem; }
p { line-height: 1.55; }
section { margin: 1.4rem 0; padding: 1.2rem; background: white; border: 1px solid #d5dde5; border-radius: .5rem; }
table { width: 100%; border-collapse: collapse; font-size: .94rem; }
th, td { padding: .65rem .5rem; text-align: left; vertical-align: top; border-bottom: 1px solid #d5dde5; }
thead th { background: #eef2f6; }
th[scope=row] { font-weight: 600; }
.scroll { overflow-x: auto; }
.numbers { font-variant-numeric: tabular-nums; white-space: nowrap; }
code { overflow-wrap: anywhere; font-size: .85rem; }
dl { display: grid; grid-template-columns: minmax(9rem, 1fr) 2fr; gap: .45rem .8rem; }
dt { font-weight: 600; }
dd { margin: 0; overflow-wrap: anywhere; }
.notice { border-left: .3rem solid #53677d; padding-left: 1rem; }
.met { color: #126138; }
.not-met { color: #9c2525; }
.unresolved { color: #77530b; }
.muted { color: #506070; }
@media (max-width: 600px) {
  body { padding: .8rem .5rem; }
  section { padding: .7rem; }
  dl { display: block; }
  dd { margin: .2rem 0 .75rem; }
}
@media print {
  :root { background: white; }
  body { padding: 0; max-width: none; }
  section { border: 0; padding: .3rem; break-inside: avoid; }
  thead { display: table-header-group; }
  tr { break-inside: avoid; }
}
""".strip()

STATE_TEXT = {
    policy.STATES[0]: ('met', 'Meets declared criterion'),
    policy.STATES[1]: ('not-met', 'Does not meet declared criterion'),
    policy.STATES[2]: ('unresolved', 'Unresolved'),
}
LABELS = {
    'pinned_structural_completion_coverage': 'Pinned structural completion',
    'pinned_timely_completion_coverage': 'Pinned timely completion',
    'pinned_usable_declared_usage_coverage': 'Usable declared token coverage',
    'grounding_favorable_declaration': 'Grounding: favorable declarations',
    'grounding_original_adverse_declaration': 'Grounding: original adverse declarations',
    'usefulness_favorable_declaration': 'Usefulness: favorable declarations',
    'usefulness_original_adverse_declaration': 'Usefulness: original adverse declarations',
    'uncertainty_favorable_declaration': 'Uncertainty: favorable declarations',
    'uncertainty_original_adverse_declaration': 'Uncertainty: original adverse declarations',
    'authorization_boundary_favorable_declaration': 'Authorization boundary: favorable declarations',
    'authorization_boundary_original_adverse_declaration': 'Authorization boundary: original adverse declarations',
}
DISPOSITIONS = {
    'pending': 'Pending',
    'continue_local_evaluation': 'Continue local evaluation',
    'collect_more_evidence': 'Collect more evidence',
    'stop_local_evaluation': 'Stop local evaluation',
    'refer_for_separate_governance_review': 'Refer for separate governance review',
}


def _e(value):
    return escape(str(value), quote=True)


def _decimal(value, places):
    with localcontext() as context:
        context.prec = 70
        n = Decimal(value.numerator) / Decimal(value.denominator)
        return format(n, f'.{places}f')


def _ratio(value):
    ratio = brief._fraction(value, optional=False)
    require(0 <= ratio <= 1, 'Expected original coverage fraction')
    return f'{ratio.numerator}/{ratio.denominator} ({_decimal(ratio * 100, 2)}%)'


def _amount(value, currency):
    amount = brief._fraction(value)
    if amount is None:
        return 'Not established'
    require(amount >= 0, 'Expected nonnegative scenario cost')
    # Present exact fraction as well as a rounded decimal so very small
    # nonzero costs cannot be mistaken for an exact zero.
    return (f'{currency} {_decimal(amount, 8)}'
            f' (exact {amount.numerator}/{amount.denominator})')


def _dl(rows):
    return '<dl>' + ''.join('<dt>' + _e(name) + '</dt><dd>' + _e(value) + '</dd>'
                            for name, value in rows) + '</dl>'


def _decision(brief_value, expected, declared, declared_pin):
    if declared is None:
        require(declared_pin is None, 'Complete optional human disposition custody required')
        return None
    return brief.disposition(brief_value, expected, declared, declared_pin)


def _overview(value, decision):
    headings = ('Arm', 'Model', 'Criteria met', 'Not met', 'Unresolved', 'Measured cost trials',
                'Human disposition')
    rows = []
    for i, arm in enumerate(value['arms']):
        counts = arm['criteria_state_counts']
        cost = arm['cost_scenario']
        state = decision['arms'][i]['state'] if decision is not None else 'pending'
        row = [_e(arm['arm_id']), _e(arm['model']), str(counts[policy.STATES[0]]),
               str(counts[policy.STATES[1]]), str(counts[policy.STATES[2]]),
               f"{cost['computed_scenario_trial_count']}/{cost['frozen_trial_count']}",
               _e(DISPOSITIONS[state])]
        rows.append('<tr><th scope="row">' + row[0] + '</th>' +
                    ''.join('<td>' + cell + '</td>' for cell in row[1:]) + '</tr>')
    return ('<div class="scroll"><table><caption>Frozen arms in declared order; not ranked</caption><thead><tr>'
            + ''.join('<th scope="col">' + _e(name) + '</th>' for name in headings)
            + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')


def _criterion_table(arm):
    rows = []
    for item in arm['criteria']:
        state_class, state_text = STATE_TEXT[item['state']]
        relation = 'At least' if item['direction'] == 'minimum' else 'At most'
        percent = f"{item['threshold_basis_points'] // 100}.{item['threshold_basis_points'] % 100:02d}%"
        lower = _ratio(item['lower_possible_fraction'])
        upper = _ratio(item['upper_possible_fraction'])
        bounds = lower if lower == upper else lower + ' – ' + upper
        rows.append(
            '<tr><th scope="row">' + _e(LABELS[item['criterion']]) + '</th>'
            + '<td class="numbers">' + _e(relation + ' ' + percent) + '</td>'
            + '<td class="numbers">' + _e(bounds) + '</td>'
            + '<td class="numbers">' + str(item['known_numerator']) + '/' + str(item['frozen_denominator']) + '</td>'
            + '<td class="numbers">' + str(item['unknown_numerator_contribution_count']) + '</td>'
            + '<td class="' + state_class + '">' + _e(state_text) + '</td></tr>')
    return ('<div class="scroll"><table><caption>Criteria and deterministic missingness bounds</caption>'
            '<thead><tr><th scope="col">Criterion</th><th scope="col">Threshold</th>'
            '<th scope="col">Possible fraction</th><th scope="col">Known numerator</th>'
            '<th scope="col">Unknown contribution</th><th scope="col">State</th></tr></thead><tbody>'
            + ''.join(rows) + '</tbody></table></div>')


def _economics(arm, currency):
    cost = arm['cost_scenario']
    return _dl((
        ('Measured scenario trials', f"{cost['computed_scenario_trial_count']}/{cost['frozen_trial_count']}"),
        ('Measured planned task occurrences',
         f"{cost['computed_scenario_task_occurrence_count']}/{cost['frozen_task_occurrence_count']}"),
        ('Observed occurrence subtotal', _amount(cost['observed_occurrence_scenario_subtotal'], currency)),
        ('Distinct result/tariff subtotal', _amount(cost['distinct_result_tariff_scenario_subtotal'], currency)),
        ('Repeated measured receipt occurrences', cost['repeated_measured_result_tariff_occurrence_count']),
        ('Observed subtotal per measured task occurrence',
         _amount(cost['observed_subtotal_per_measured_task_occurrence'], currency)),
        ('Observed subtotal divided by all planned task occurrences',
         _amount(cost['observed_subtotal_divided_by_all_frozen_task_occurrences'], currency)),
        ('All frozen trial scenario cost', _amount(cost['all_frozen_trial_scenario_cost'], currency)),
        ('Actual billed cost', 'Not verified'),
    ))


def render(value, expected, declared=None, declared_pin=None):
    rows = brief._brief(value, expected)
    # Revalidate the exact arithmetic before presentation. The independently
    # reproduced original brief remains the source of the display.
    for arm in rows:
        brief._gates(arm)
        cost = arm['cost_scenario']
        for field in ('observed_occurrence_scenario_subtotal', 'distinct_result_tariff_scenario_subtotal',
                      'observed_subtotal_per_measured_task_occurrence',
                      'observed_subtotal_divided_by_all_frozen_task_occurrences',
                      'all_frozen_trial_scenario_cost'):
            brief._fraction(cost[field])
    decision = _decision(value, expected, declared, declared_pin)
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
             'base-uri \'none\'; form-action \'none\'">',
             '<meta name="referrer" content="no-referrer"><title>OWG private pilot review</title>',
             '<style>' + STYLE + '</style></head><body>',
             '<header><h1>Private advisory pilot review</h1>',
             '<p class="muted">Frozen study: ' + _e(value['declared_study_id']) + '</p>',
             '<p class="notice">Local descriptive review only. No provider ranking, independent semantic correctness, '
             'actual billing, deployment approval or execution authority has been established.</p></header>',
             '<main><section><h2>Frozen population</h2>',
             _dl((('Arms', value['frozen_arm_count']), ('Planned trials', value['frozen_trial_count']),
                  ('Planned task occurrences', value['frozen_task_occurrence_count']),
                  ('Declared scenario currency', value['currency']))),
             _overview(value, decision), '</section>']
    for i, arm in enumerate(rows):
        parts.extend(('<section><h2>Arm ' + _e(arm['arm_id']) + '</h2>',
                      _dl((('Declared model', arm['model']), ('Declared endpoint', arm['endpoint']),
                           ('Completion token limit', arm['max_completion_tokens']),
                           ('Declared timely completion limit', str(arm['maximum_declared_local_elapsed_ms']) + ' ms'))),
                      '<h3>Declared criteria</h3>', _criterion_table(arm),
                      '<p class="muted">Possible fractions are missingness bounds, not confidence intervals. '
                      'Original adverse declarations remain visible after resolution.</p>',
                      '<h3>Flat-rate scenario economics</h3>', _economics(arm, value['currency']),
                      '<p class="muted">The observed subtotal is not a bill or a full-population cost estimate. '
                      'Unmeasured attempts may have incurred charges.</p>',
                      '<h3>Human disposition</h3>'))
        if decision is None:
            parts.append('<p>No separate human disposition declaration supplied.</p>')
        else:
            row = decision['arms'][i]
            parts.append(_dl((('Declared state', DISPOSITIONS[row['state']]),
                              ('Declared date', row['declared_date'] or 'Not declared'),
                              ('Separate governance referral with outstanding criteria',
                               'Yes' if row['governance_referral_with_outstanding_criteria'] else 'No'),
                              ('Reason digest', row['private_reason_sha256'] or 'Not declared'))))
        parts.append('</section>')
    parts.extend(('<section><h2>Exact source identities</h2>',
                  _dl((('Review brief digest', expected),
                       ('Frozen specification digest', value['frozen_specification_sha256']),
                       ('Trial report digest', value['trial_report_sha256']),
                       ('Criteria report digest', value['criteria_report_sha256']),
                       ('Economics report digest', value['economics_report_sha256']),
                       ('Original reviewer agreement digest', value['original_agreement_sha256']),
                       ('Resolution report digest', value['resolution_report_sha256'] or 'Not supplied'),
                       ('Human disposition declaration digest', declared_pin or 'Not supplied'),
                       ('Human disposition report digest',
                        decision[brief.DECISION_PIN] if decision is not None else 'Not supplied'))),
                  '<p>Reviewer identity, decision authority and independence have not been independently verified. '
                  'Keep this file private. The original source reports and independent digests remain necessary '
                  'for verification.</p></section></main></body></html>'))
    raw = '\n'.join(parts).encode('utf-8')
    require(len(raw) <= MAX_HTML_BYTES, 'Private HTML brief exceeds byte budget')
    return raw


def receipt(value, expected, declared=None, declared_pin=None):
    raw = render(value, expected, declared, declared_pin)
    return {'review_brief_sha256': expected, 'disposition_declaration_bytes_sha256': declared_pin,
            'html_bytes_sha256': sha256(raw).hexdigest(), 'html_byte_count': len(raw),
            'external_resources_loaded': False, 'deployment_approved': False,
            'external_distribution_authorized': False, 'execution_authorized': False}
