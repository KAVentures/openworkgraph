"""Deterministic offline HTML rendering of a private customer-pilot review."""
from fractions import Fraction
from html import escape

from . import task_context_pilot_delivery_advisory_customer_pilot_review as review

MAX_HTML_BYTES = 1024 * 1024
STYLES = """
body {font: 16px system-ui, sans-serif; color: #233143; margin: auto; max-width: 1160px; padding: 2rem 1rem}
h1,h2 {line-height: 1.2}
section {margin: 2rem 0}
table {border-collapse: collapse; width: 100%; margin: 1rem 0}
th,td {border: 1px solid #d5dce5; padding: .5rem; text-align: left; vertical-align: top}
thead {background: #eef2f6}
tbody th {font-weight: 600}
.notice {background: #f4f6f8; padding: 1rem; border-left: 4px solid #65768a}
.scroll {overflow-x: auto}
code {overflow-wrap: anywhere}
@media print {body {padding: 0} section {break-inside: avoid} table {font-size: 10pt}}
"""


def _text(value):
    return escape(str(value), quote=True)


def _fraction(value, scale=1):
    if value is None:
        return 'Not established'
    a, b = value['numerator'], value['denominator']
    result = Fraction(a, b * scale)
    return str(result.numerator) if result.denominator == 1 else f'{result.numerator}/{result.denominator}'


def _summary(value, scale=1):
    if value['full_population_sum'] is None:
        return 'Not established (incomplete coverage)'
    return _fraction({'numerator': value['full_population_sum'], 'denominator': 1}, scale)


def _table(headers, rows, caption):
    parts = ['<div class="scroll"><table><caption>' + _text(caption) + '</caption><thead><tr>']
    parts.extend('<th scope="col">' + _text(item) + '</th>' for item in headers)
    parts.append('</tr></thead><tbody>')
    for row in rows:
        parts.append('<tr><th scope="row">' + _text(row[0]) + '</th>')
        parts.extend('<td>' + _text(item) + '</td>' for item in row[1:])
        parts.append('</tr>')
    parts.append('</tbody></table></div>')
    return '\n'.join(parts)


def render(value, expected):
    review._pinned(value, expected, review.PIN, review.FORMAT)
    review.require(value['original_source_bytes_reproduced_in_this_view'] is False,
                   'Expected retained snapshot review')
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             '<title>Private customer pilot review</title><style>' + STYLES + '</style></head><body>',
             '<h1>Private customer pilot review</h1>',
             '<p>Study: ' + _text(value['study_id']) + '</p>',
             '<p class="notice">Retained report comparison only. Original source bytes were not reproduced in this view. '
             'Reported and assessed outcomes are declarations, not independently verified business truth. '
             'No deployment approval, ROI, actual billing or commercial readiness is established.</p>',
             '<p>Frozen cases: ' + _text(value['frozen_case_count']) + '; frozen occurrences: '
             + _text(value['frozen_occurrence_count']) + '; currency: ' + _text(value['currency']) + '.</p>']
    evidence = value['evidence_coverage']
    if evidence is None:
        parts.append('<p>Evidence custody report not retained.</p>')
    else:
        parts.append('<p>Distinct declared artifacts: ' + _text(evidence['distinct_declared_artifact_count'])
                     + '; retained report says verified bytes: ' + _text(evidence['verified_artifact_count'])
                     + '; declared unavailable: ' + _text(evidence['declared_unavailable_artifact_count']) + '.</p>')
    currency = value['currency']
    rows = []
    for arm in value['arms']:
        outcome = arm['reported_outcome_counts']
        assessed = arm['assessor_qualification_counts']
        rows.append([arm['arm_id'], arm['mode'], arm['frozen_occurrence_count'],
                     f"{outcome['success']} / {outcome['failure']} / {outcome['cannot_assess'] + outcome['missing']}",
                     'Not assessed' if assessed is None else
                     f"{assessed['qualifies']} / {assessed['does_not_qualify']} / {assessed['unresolved']}",
                     arm['either_critical_failure_declared_count'],
                     _summary(arm['declared_total_human_minutes']),
                     _summary(arm['declared_total_cost_microunits'], 10 ** 6),
                     _fraction(arm['declared_cost_per_assessor_qualified_success_microunits'], 10 ** 6)])
    parts.append(_table(['Arm', 'Mode', 'Frozen', 'Reported success / failure / unknown',
                         'Qualified / not qualified / unresolved', 'Critical failure declarations',
                         'Full human minutes', 'Full declared cost (' + currency + ')',
                         'Declared cost per assessor-qualified success (' + currency + ')'], rows,
                        'Frozen comparison population — not a provider ranking'))
    for arm in value['arms']:
        parts.extend(['<section><h2>Acceptance criteria: ' + _text(arm['arm_id']) + '</h2>',
                      _table(['Declared criterion', 'Direction', 'Threshold (basis points)', 'Known yes',
                              'Known no', 'Unresolved', 'Possible fraction lower', 'Possible fraction upper', 'State'],
                             [[gate['criterion'], gate['direction'], gate['threshold_basis_points'],
                               gate['observed_yes_count'], gate['observed_no_count'], gate['unresolved_count'],
                               _fraction(gate['lower_fraction']), _fraction(gate['upper_fraction']), gate['state']]
                              for gate in arm['criteria']],
                             'Deterministic missingness bounds, not statistical confidence intervals'),
                      '</section>'])
    parts.extend(['<section><h2>Retained report identities</h2>',
                  _table(['Role', 'Logical or canonical digest'],
                         [[key, value[key]] for key in ('frozen_specification_sha256', 'measurement_report_sha256',
                                                       'acceptance_report_sha256', review.PIN)], 'Exact source identities'),
                  '</section><p>Private local artifact. Not authorized for external distribution.</p></body></html>'])
    raw = '\n'.join(parts).encode('utf-8')
    review.require(len(raw) <= MAX_HTML_BYTES, 'Offline review HTML exceeds private byte budget')
    return raw
