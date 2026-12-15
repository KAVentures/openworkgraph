"""Deterministic offline review files for explicitly scoped lineage.

Only the validated projection is rendered. The review has no scripts,
external resources, network, automatic choice, form submission or
embedded original evidence. A blank JSON template is emitted only in
exact-identity mode. The receipt binds every payload byte.
"""
import csv
from hashlib import sha256
from html import escape
from io import StringIO

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-review-package.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_review_package_sha256'
VIEW = 'private-lineage-view.json'
HTML = 'private-lineage-review.html'
JOBS = 'private-lineage-jobs.csv'
OCCURRENCES = 'private-lineage-occurrences.csv'
PACKAGES = 'private-lineage-packages.csv'
TEMPLATE = 'private-blank-decisions.json'
RECEIPT = 'private-lineage-review-receipt.json'
MAX_HTML = 8 * 1024 * 1024
MAX_CSV = 4 * 1024 * 1024
MAX_RECEIPT = 64 * 1024
MAX_PACKAGE = 32 * 1024 * 1024
BASE_LIMITS = {VIEW: review.MAX_BYTES, HTML: MAX_HTML, JOBS: MAX_CSV,
               OCCURRENCES: MAX_CSV, PACKAGES: MAX_CSV, RECEIPT: MAX_RECEIPT}
JOB_COLUMNS = ('job_ordinal', 'state', 'portfolio_pending', 'last_review_binding_supplied',
               'trace_occurrence_count', 'matching_pending_occurrence_count',
               'distinct_matching_pending_trace_count', 'multiple_matching_occurrences_require_explicit_choice')
JOB_EXACT = ('supplement_sha256', 'last_supplied_review_sha256', 'retained_trace_sha256',
             'lineage_job_row_sha256')
OCCURRENCE_COLUMNS = ('job_ordinal', 'package_ordinal', 'observation_ordinal', 'state',
                      'last_review_relation', 'portfolio_state', 'append_candidate',
                      'selected_source_membership_count')
OCCURRENCE_EXACT = ('trace_sha256', 'clarification_review_sha256', 'trace_package_sha256',
                    'occurrence_row_sha256')
PACKAGE_COLUMNS = ('package_ordinal', 'observation_ordinal', 'original_occurrence_count',
                   'selected_occurrence_count', 'omitted_occurrence_count',
                   'selected_matching_pending_occurrence_count')
PACKAGE_EXACT = ('trace_package_sha256', 'observation_progress_sha256')
LABELS = {
    'job_ordinal': 'Job', 'package_ordinal': 'Package', 'observation_ordinal': 'Observation',
    'state': 'State', 'portfolio_pending': 'Portfolio pending',
    'last_review_binding_supplied': 'Last review supplied',
    'trace_occurrence_count': 'Occurrences',
    'matching_pending_occurrence_count': 'Matching pending occurrences',
    'distinct_matching_pending_trace_count': 'Distinct matching traces',
    'multiple_matching_occurrences_require_explicit_choice': 'Multiple alternatives',
    'supplement_sha256': 'Supplement SHA-256', 'last_supplied_review_sha256': 'Last review SHA-256',
    'retained_trace_sha256': 'Retained trace SHA-256', 'lineage_job_row_sha256': 'Exact job row SHA-256',
    'last_review_relation': 'Last review relation', 'portfolio_state': 'Portfolio state',
    'append_candidate': 'Structurally eligible', 'selected_source_membership_count': 'Source memberships',
    'trace_sha256': 'Trace SHA-256', 'clarification_review_sha256': 'Review SHA-256',
    'trace_package_sha256': 'Package SHA-256', 'occurrence_row_sha256': 'Exact occurrence row SHA-256',
    'original_occurrence_count': 'Original occurrences', 'selected_occurrence_count': 'Scoped occurrences',
    'omitted_occurrence_count': 'Omitted occurrences',
    'selected_matching_pending_occurrence_count': 'Scoped matching pending',
    'observation_progress_sha256': 'Observation progress SHA-256',
}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _cell(value):
    if value is None:
        return ''
    if type(value) is bool:
        return 'true' if value else 'false'
    if type(value) is int:
        require(value >= 0, 'Nonnegative private review count required')
        return str(value)
    require(isinstance(value, str) and 1 <= len(value) <= 128 and value.isascii()
            and value[0].isalnum() and all(char.isalnum() or char == '_' for char in value),
            'Only exact digest or enumerated safe review cells permitted')
    return value


def _csv(columns, rows):
    stream = StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_cell(row[key]) for key in columns])
    raw = stream.getvalue().encode('ascii')
    require(0 < len(raw) <= MAX_CSV, 'Private review CSV exceeds byte budget')
    return raw


def _table(columns, rows):
    head = ''.join('<th scope="col">' + escape(LABELS[key]) + '</th>' for key in columns)
    parts = ['<div class="table"><table><thead><tr>', head, '</tr></thead><tbody>']
    for row in rows:
        parts.append('<tr>')
        for key in columns:
            value = _cell(row[key])
            if not value:
                value = 'Not supplied'
            cls = ' class="digest"' if key.endswith('sha256') else ''
            parts.append('<td' + cls + '>' + escape(value) + '</td>')
        parts.append('</tr>')
    if not rows:
        parts.append('<tr><td colspan="' + str(len(columns)) + '">No occurrences in this scope.</td></tr>')
    parts.append('</tbody></table></div>')
    return ''.join(parts)


def _metrics(value):
    rows = [('Prepared jobs', 'prepared_job_count'),
            ('Trace occurrences', 'trace_occurrence_count'),
            ('Distinct eligible pending jobs', 'distinct_matching_pending_job_count'),
            ('Eligible pending occurrences', 'matching_pending_occurrence_count'),
            ('Max selectable with shared capacity', 'max_selectable_distinct_job_count_with_shared_capacity')]
    return '<table><thead><tr><th>Measure</th><th>Original</th><th>Scoped</th><th>Omitted</th></tr></thead><tbody>' + ''.join(
        '<tr><th scope="row">' + escape(label) + '</th>' + ''.join(
            '<td>' + _cell(value[group][key]) + '</td>' for group in ('original', 'selected', 'omitted')
        ) + '</tr>' for label, key in rows) + '</tbody></table>'


def _states(value, key, states):
    return '<table><thead><tr><th>State</th><th>Original</th><th>Scoped</th><th>Omitted</th></tr></thead><tbody>' + ''.join(
        '<tr><th scope="row">' + escape(state) + '</th>' + ''.join(
            '<td>' + _cell(value[group][key][state]) + '</td>' for group in ('original', 'selected', 'omitted')
        ) + '</tr>' for state in states) + '</tbody></table>'


def _html(value, job_columns, occurrence_columns, package_columns):
    exact = value['disclosure_mode'] == review.MODES[1]
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<title>Private trace alternative review</title><style>',
        'body{font-family:system-ui,sans-serif;line-height:1.55;margin:2rem;color:#17212b;background:#fff}',
        'main{max-width:90rem;margin:auto}h1,h2,h3{line-height:1.2}p{max-width:80ch}',
        'table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #c8d1d8;padding:.5rem;text-align:left;vertical-align:top}',
        'th{background:#edf1f4}.table{overflow-x:auto}.digest{font-family:monospace;overflow-wrap:anywhere;min-width:12rem}',
        '.notice{border-left:4px solid #64748b;padding:.75rem 1rem;background:#f3f5f7}',
        '@media print{body{margin:0}.table{overflow:visible}th,td{font-size:9pt}.digest{min-width:0}tr{break-inside:avoid}}',
        '</style></head><body><main><h1>Private trace alternative review</h1>',
        '<p class="notice">Structural eligibility is not approval. No trace is automatically chosen, ranked, or treated as semantically correct. ',
        'The last explicitly supplied observation is not independently verified latest chronology. Keep this package private.</p>',
        '<p>Disclosure mode: <strong>', escape(value['disclosure_mode']), '</strong>. ',
        'Shared remaining session capacity: <strong>', _cell(value['remaining_session_capacity']), '</strong>.</p>',
        '<h2>Scope and denominator</h2>', _metrics(value),
        '<p>Selected and omitted jobs share the same capacity; their maximum selectable counts are not additive.</p>',
        '<h3>Prepared job states</h3>', _states(value, 'prepared_job_state_counts', lineage.JOB_STATES),
        '<h3>Trace occurrence states</h3>', _states(value, 'trace_occurrence_state_counts', lineage.STATES),
        '<h2>Declared package roster</h2>', _table(package_columns, value['packages']),
        '<p>Package and observation ordinals reflect explicit input order, not actual chronology or ancestry.</p>',
        '<h2>Scoped jobs</h2>', _table(job_columns, value['jobs']),
    ]
    for job in value['jobs']:
        parts.extend(('<h3>Job ', _cell(job['job_ordinal']), ' — all supplied alternatives</h3>',
                      _table(occurrence_columns, job['occurrences'])))
    if exact:
        parts.append('<h2>Human decisions</h2><p>The separate blank JSON worksheet has no choices filled in. Every scoped job requires an explicit defer or exact eligible occurrence decision. Explicitly declare the selected arrival order. Verify the decision through the source-bound importer; this page does not submit or append anything.</p>')
    else:
        parts.append('<h2>Counts-only disclosure</h2><p>Stable source identifiers and a decision worksheet are omitted. Use a separately authorized exact-identity scope for decision authoring.</p>')
    parts.extend(('<h2>Artifact bindings</h2><p class="digest">Lineage SHA-256: ',
                  escape(value['trace_lineage_sha256']), '</p><p class="digest">Scope SHA-256: ',
                  escape(value['scope_bytes_sha256']), '</p><p class="digest">View SHA-256: ',
                  escape(value[review.PIN]), '</p></main></body></html>'))
    raw = ''.join(parts).encode('utf-8')
    require(0 < len(raw) <= MAX_HTML, 'Private review HTML exceeds byte budget')
    return raw


def package(report, expected, scope, scope_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE)
    value = review.project(report, expected, scope, scope_pin)
    exact = value['disclosure_mode'] == review.MODES[1]
    jc = JOB_COLUMNS + (JOB_EXACT if exact else ())
    oc = OCCURRENCE_COLUMNS + (OCCURRENCE_EXACT if exact else ())
    pc = PACKAGE_COLUMNS + (PACKAGE_EXACT if exact else ())
    rows = [occurrence for job in value['jobs'] for occurrence in job['occurrences']]
    files = {VIEW: canonical(value), HTML: _html(value, jc, oc, pc),
             JOBS: _csv(jc, value['jobs']), OCCURRENCES: _csv(oc, rows),
             PACKAGES: _csv(pc, value['packages'])}
    limits = dict(BASE_LIMITS)
    template_pin = None
    if exact:
        blank = decision.template(report, expected, scope, scope_pin)
        files[TEMPLATE] = canonical(blank)
        limits[TEMPLATE] = decision.MAX_TEMPLATE_BYTES
        template_pin = digest(blank)
    receipt = {
        'format': FORMAT, 'trace_lineage_sha256': expected, 'scope_bytes_sha256': scope_pin,
        'scoped_view_sha256': value[review.PIN], 'decision_template_bytes_sha256': template_pin,
        'disclosure_mode': value['disclosure_mode'], 'original': value['original'],
        'selected': value['selected'], 'omitted': value['omitted'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                  for name, raw in sorted(files.items())],
        'private_stable_source_identifiers_included': exact,
        'private_artifact_digests_included': True, 'blank_decision_template_included': exact,
        'static_offline_review_only': True, 'network_request_performed': False,
        **dict.fromkeys(review.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(limits) and all(0 < len(raw) <= limits[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Complete private review package exceeds byte budget; no rows silently omitted')
    return files, limits, receipt
