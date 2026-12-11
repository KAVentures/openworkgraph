"""Render a deterministic local dashboard with no active content."""
from . import task_context_pilot_delivery_advisory_customer_pilot_dashboard as dashboard
from . import task_context_pilot_delivery_advisory_customer_pilot_review_html as html

MAX_BYTES = 1024 * 1024


def _amount(value):
    return html._fraction({'numerator': value, 'denominator': 1}, 10 ** 6) if value is not None else 'Not established'


def _count(value):
    return 'Not retained' if value is None else str(value)


def _items(rows):
    if not rows:
        return '<p>No additional declared review item in this view. This is not deployment approval.</p>'
    return html._table(['Review item', 'Affected count (where applicable)'],
                       [[row['code'] + (': ' + row['criterion'] if 'criterion' in row else ''),
                         _count(row['affected_occurrence_or_source_count'])] for row in rows],
                       'Explicit retained review gaps — investigate with authorized source evidence')


def render(value, expected):
    dashboard.require(value.get('format') == dashboard.FORMAT and value.get(dashboard.PIN) == expected
                      and dashboard.digest({key: item for key, item in value.items() if key != dashboard.PIN}) == expected
                      and all(value[key] is False for key in ('execution_authorized', 'deployment_approved',
                          'external_distribution_authorized', 'commercial_readiness_established')),
                      'Exact nonauthorizing retained dashboard required')
    text = html._text
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             '<title>Private customer pilot decision dashboard</title><style>' + html.STYLES + '</style></head><body>',
             '<h1>Private customer pilot decision dashboard</h1>',
             '<p>Study: ' + text(value['study_id']) + '</p>',
             '<p class="notice">Retained-package view only. Original source bytes were not read in this view. '
             'Acceptance and cost ratios are declared, not independently verified business outcomes or actual billing. '
             'No ROI, provider ranking, commercial readiness or deployment approval is established.</p>',
             '<p>Frozen cases: ' + text(value['frozen_case_count']) + '; frozen occurrences: '
             + text(value['frozen_occurrence_count']) + '; currency: ' + text(value['currency']) + '.</p>',
             '<section><h2>Study-wide review gaps</h2>', _items(value['study_review_items']), '</section>']
    ledger = value['study_cost_ledger']
    currency = value['currency']
    if ledger is not None:
        parts.extend(['<section><h2>Declared cost allocation custody</h2>',
                      html._table(['Measure', 'Value'], [
                          ['Known declared source total (' + currency + ')', _amount(ledger['known_declared_source_total_microunits'])],
                          ['Known allocated subtotal (' + currency + ')', _amount(ledger['known_allocated_microunits'])],
                          ['Known unallocated balance (' + currency + ')', _amount(ledger['known_unallocated_microunits'])],
                          ['Unknown source pool totals', ledger['unknown_total_pool_count']],
                          ['All declared pools reconciled', ledger['all_declared_source_pools_reconciled']],
                          ['Declared cost evidence sources', _count(ledger['declared_distinct_source_count'])],
                          ['Retained report says verified source bytes', _count(ledger['verified_byte_source_count'])]],
                          'Declared cost inventory, not authenticated invoices'), '</section>'])
    provenance = value['telemetry_provenance']
    if provenance is not None:
        parts.extend(['<section><h2>Normalized telemetry provenance</h2>',
                      html._table(['Measure', 'Value'], [
                          ['Original imported evidence paths', provenance['original_imported_evidence_path_count']],
                          ['Reproduced declared trial usage derivatives', _count(provenance['declared_trial_usage_derivation_count'])],
                          ['Distinct emitted original trial results', _count(provenance['distinct_emitted_original_trial_result_count'])],
                          ['Reproduced declared selection revisions', _count(provenance['selection_revision_count'])],
                          ['Original import package digest', provenance['telemetry_package_sha256']],
                          ['Declared selection history digest', _count(provenance['selection_history_sha256'])]],
                          'Provenance retained by original package creation, not independent source truth'), '</section>'])
    parts.append('<section><h2>Frozen arm comparison</h2>')
    arms = []
    for row in value['arms']:
        econ = row['economics']
        arms.append([row['arm_id'], row['mode'], row['frozen_occurrence_count'],
                     row['critical_failure_declaration_count'], row['all_declared_acceptance_criteria_met'],
                     _amount(econ['fully_reconciled_declared_allocation_microunits']) if econ else 'Not retained',
                     html._fraction(econ['declared_cost_per_joint_qualified_outcome_microunits'], 10 ** 6) if econ else 'Not retained',
                     html._fraction(econ['strict_declared_cost_per_joint_qualified_outcome_microunits'], 10 ** 6) if econ else 'Not retained'])
    parts.extend([html._table(['Arm', 'Mode', 'Frozen', 'Critical failure declarations', 'All declared criteria met',
                              'Reconciled declared cost (' + currency + ')', 'Declared cost per joint qualified outcome (' + currency + ')',
                              'Strict evidence-covered declared cost per outcome (' + currency + ')'], arms,
                             'Full frozen denominators; missing or zero-success ratios are not established'), '</section>'])
    for row in value['arms']:
        parts.extend(['<section><h2>Review: ' + text(row['arm_id']) + '</h2>',
                      _items(row['review_items']),
                      html._table(['Criterion', 'State', 'Known yes', 'Known no', 'Unresolved'],
                                 [[gate['criterion'], gate['state'], gate['observed_yes_count'],
                                   gate['observed_no_count'], gate['unresolved_count']] for gate in row['criteria']],
                                 'Original declared acceptance criteria'), '</section>'])
    parts.extend(['<section><h2>Exact retained identities</h2>',
                  html._table(['Role', 'Digest'], [[key, value[key]] for key in (
                      'package_sha256', 'package_inspection_sha256', 'frozen_specification_sha256',
                      'observations_bytes_sha256', dashboard.PIN)], 'Private identity links'),
                  '</section><p>Private local artifact. Not authorized for external distribution.</p></body></html>'])
    raw = '\n'.join(parts).encode('utf-8')
    dashboard.require(len(raw) <= MAX_BYTES, 'Private decision dashboard HTML exceeds byte budget')
    return raw
