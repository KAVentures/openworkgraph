"""Bounded private offline exact citation history review package.

A source-bound caller independently reproduces the history before rendering.
The selected transition/job scope is explicit; omitted rows retain their
denominators. Counts-only mode does not export private stable claim, citation,
item, or supplement identifiers. Exact-identity mode is opt-in. Neither mode
exports proposal text, reason digests, reason text, or original source paths.
"""
import csv
from collections import Counter
from hashlib import sha256
from html import escape
from io import StringIO

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-review-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-review-package.v1'
PIN = 'advisory_customer_pilot_clarification_source_history_review_package_sha256'
SUMMARY_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-review-summary.v1'
SUMMARY_PIN = 'advisory_customer_pilot_clarification_source_history_review_summary_sha256'
SUMMARY = 'private-history-summary.json'
HTML = 'private-history-review.html'
JOBS = 'private-history-jobs.csv'
CLAIMS = 'private-history-changed-claims.csv'
CITATIONS = 'private-history-changed-citations.csv'
RECEIPT = 'private-history-review-receipt.json'
MODES = ('counts_only', 'exact_identity')
MAX_SPEC_BYTES = 16 * 1024
MAX_SUMMARY_BYTES = 2 * 1024 * 1024
MAX_HTML_BYTES = 16 * 1024 * 1024
MAX_CSV_BYTES = 16 * 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 64 * 1024 * 1024
MAX_DETAIL_ROWS = 10000
LIMITS = {SUMMARY: MAX_SUMMARY_BYTES, HTML: MAX_HTML_BYTES, JOBS: MAX_CSV_BYTES,
          CLAIMS: MAX_CSV_BYTES, CITATIONS: MAX_CSV_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
JOB_FIELDS = ('transition_ordinal', 'job_ordinal', 'claim_count', 'citation_count',
              'before_binding_supplied', 'after_binding_supplied', 'known_citation_identity_count',
              'unidentified_citation_count', 'exact_citation_state_changed_count', 'exact_reason_changed_count',
              'claim_binding_added_count', 'claim_binding_missing_count', 'claim_changed_count',
              'citation_binding_added_count', 'citation_binding_missing_count')
CLAIM_FIELDS = ('transition_ordinal', 'job_ordinal', 'claim_sha256', 'original_claim_row_sha256',
                'transition', 'before_state', 'after_state', 'reason_transition',
                'before_reason_present', 'after_reason_present', 'citation_count')
CITATION_FIELDS = ('transition_ordinal', 'job_ordinal', 'claim_sha256', 'citation_row_sha256',
                   'transition', 'before_state', 'after_state')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _counts(value, states, expected):
    matrix.exact(value, states)
    require(sum(matrix.integer(count, 0, expected) for count in value.values()) == expected,
            'Exact private history presentation denominator differs')
    return Counter(value)


def _identity(value):
    require(matrix.pin(value), 'Exact private history presentation identity required')
    return value


def _selected(values, allowed, name):
    require(isinstance(values, (list, tuple)) and 1 <= len(values) <= len(allowed),
            'Explicit nonempty bounded ' + name + ' scope required')
    require(all(type(value) is int and value in allowed for value in values)
            and list(values) == sorted(set(values)),
            'Distinct ordered ' + name + ' scope required')
    return list(values)


def _validate_report(report, expected):
    require(isinstance(report, dict) and report.get('format') == history.FORMAT
            and matrix.pin(expected) and report.get(history.PIN) == expected
            and digest({key: value for key, value in report.items() if key != history.PIN}) == expected
            and len(canonical(report)) <= history.MAX_BYTES
            and all(report.get(key) is False for key in history.FALSE_FIELDS)
            and all(report.get(key) is False for key in ('reason_digests_included', 'proposal_text_included',
                                                       'reason_text_included', 'source_paths_included')),
            'Exact nonauthorizing private source history required for presentation')
    n = matrix.integer(report['snapshot_count'], 2, 12)
    require(report['transition_count'] == n - 1
            and len(report['snapshot_progress_sha256']) == n
            and all(matrix.pin(pin) for pin in report['snapshot_progress_sha256']),
            'Exact observation roster required')
    job_count = matrix.integer(report['prepared_job_count'], 1, 10)
    claims = matrix.integer(report['claim_count'], 0, 1000000)
    citations = matrix.integer(report['citation_count'], 0, 1000000)
    jobs = report['jobs']
    require(isinstance(jobs, list) and len(jobs) == job_count,
            'Exact frozen prepared job roster required')
    by_job, supplements = {}, set()
    for row in jobs:
        ordinal = matrix.integer(row['job_ordinal'], 1, 10)
        pin = _identity(row['supplement_sha256'])
        require(ordinal not in by_job and pin not in supplements,
                'Distinct frozen prepared job identities required')
        supplements.add(pin)
        c = matrix.integer(row['claim_count'], 0, claims)
        t = matrix.integer(row['citation_count'], 0, citations)
        supplied = matrix.integer(row['observations_with_binding'], 0, n)
        require(row['observations_without_binding'] == n - supplied
                and row['citation_roster_observed'] is (supplied > 0)
                and row['known_citation_identity_count'] == (t if supplied else 0),
                'Exact prepared observation and citation roster availability differs')
        by_job[ordinal] = row
    require(list(by_job) == sorted(by_job)
            and sum(row['claim_count'] for row in jobs) == claims
            and sum(row['citation_count'] for row in jobs) == citations
            and sum(row['known_citation_identity_count'] for row in jobs) == report['known_citation_identity_count']
            and report['unidentified_citation_count'] == citations - report['known_citation_identity_count'],
            'Exact frozen presentation denominator differs')
    require(isinstance(report['transitions'], list) and len(report['transitions']) == n - 1,
            'Every adjacent observation transition required')
    for ordinal, transition in enumerate(report['transitions'], 1):
        require(transition['transition_ordinal'] == ordinal
                and transition['before_progress_sha256'] == report['snapshot_progress_sha256'][ordinal - 1]
                and transition['after_progress_sha256'] == report['snapshot_progress_sha256'][ordinal]
                and transition['claim_count'] == claims and transition['citation_count'] == citations
                and [row['job_ordinal'] for row in transition['jobs']] == list(by_job),
                'Exact adjacent transition and prepared job order required')
        claim_counts, citation_counts, reason_counts = Counter(), Counter(), Counter()
        for row in transition['jobs']:
            original = by_job[row['job_ordinal']]
            require(all(row[key] == original[key] for key in ('supplement_sha256', 'claim_count',
                                                             'citation_count', 'known_citation_identity_count'))
                    and row['unidentified_citation_count'] == row['citation_count'] - row['known_citation_identity_count'],
                    'Original prepared job and transition denominator differs')
            a, b, c = _validate_job(row)
            claim_counts.update(a)
            citation_counts.update(b)
            reason_counts.update(c)
        require(_counts(transition['claim_transition_counts'], history.CLAIM_TRANSITIONS, claims) == claim_counts
                and _counts(transition['citation_transition_counts'], history.CITATION_TRANSITIONS, citations) == citation_counts
                and _counts(transition['reason_transition_counts'], history.REASON_TRANSITIONS, claims) == reason_counts
                and transition['exact_citation_state_changed_count'] == citation_counts[history.CITATION_TRANSITIONS[1]]
                and transition['exact_reason_changed_count'] == sum(reason_counts[state] for state in history.REASON_TRANSITIONS[2:5])
                and transition['unidentified_citation_count'] == report['unidentified_citation_count'],
                'Exact aggregate source transition denominator differs')
        matrix.integer(transition['citation_state_changes_in_jobs_with_unchanged_aggregate_counts'],
                       0, transition['exact_citation_state_changed_count'])
    return list(by_job)


def _validate_job(row):
    claims, citations = row['claim_count'], row['citation_count']
    before, after = row['before_binding_supplied'], row['after_binding_supplied']
    require(type(before) is type(after) is bool,
            'Explicit source binding availability required')
    a = _counts(row['claim_transition_counts'], history.CLAIM_TRANSITIONS, claims)
    b = _counts(row['citation_transition_counts'], history.CITATION_TRANSITIONS, citations)
    c = _counts(row['reason_transition_counts'], history.REASON_TRANSITIONS, claims)
    if not before or not after:
        index = 2 if after else 3 if before else 4
        require(a[history.CLAIM_TRANSITIONS[index]] == claims
                and b[history.CITATION_TRANSITIONS[index]] == citations
                and c[history.REASON_TRANSITIONS[-1]] == claims,
                'Missing review binding cannot establish a changed disposition')
    else:
        require(sum(a[key] for key in history.CLAIM_TRANSITIONS[:2]) == claims
                and sum(b[key] for key in history.CITATION_TRANSITIONS[:2]) == citations
                and not c[history.REASON_TRANSITIONS[-1]],
                'Both retained bindings require comparable dispositions')
    require(row['exact_citation_state_changed_count'] == b[history.CITATION_TRANSITIONS[1]]
            and row['exact_reason_changed_count'] == sum(c[key] for key in history.REASON_TRANSITIONS[2:5]),
            'Exact changed disposition counts differ')
    details = row['changed_claim_rows']
    expected = sum(a[key] for key in history.CLAIM_TRANSITIONS[1:4])
    require(isinstance(details, list) and len(details) == expected,
            'Exact changed claim population required')
    seen, seen_claims, seen_citations, changed_reasons = set(), Counter(), Counter(), Counter()
    for claim in details:
        pin = _identity(claim['claim_sha256'])
        _identity(claim['original_claim_row_sha256'])
        require(pin not in seen and claim['transition'] in history.CLAIM_TRANSITIONS[1:4]
                and claim['reason_transition'] in history.REASON_TRANSITIONS
                and claim['before_state'] in (*review.STATES, history.MISSING)
                and claim['after_state'] in (*review.STATES, history.MISSING),
                'Distinct exact changed claim required')
        seen.add(pin)
        seen_claims[claim['transition']] += 1
        changed_reasons[claim['reason_transition']] += 1
        require((claim['before_state'] == history.MISSING) is (not before)
                and (claim['after_state'] == history.MISSING) is (not after)
                and (type(claim['before_reason_present']) is bool if before else claim['before_reason_present'] is None)
                and (type(claim['after_reason_present']) is bool if after else claim['after_reason_present'] is None),
                'Changed claim binding state differs')
        n = matrix.integer(claim['citation_count'], 1, citations)
        local = _counts(claim['citation_transition_counts'], history.CITATION_TRANSITIONS, n)
        seen_local = Counter()
        pins = set()
        for citation in claim['changed_citations']:
            citation_pin = _identity(citation['citation_row_sha256'])
            require(citation_pin not in pins and citation['transition'] in history.CITATION_TRANSITIONS[1:4]
                    and citation['before_state'] in (*review.CITATION_STATES, history.MISSING)
                    and citation['after_state'] in (*review.CITATION_STATES, history.MISSING)
                    and citation['before_state'] != citation['after_state']
                    and (citation['before_state'] == history.MISSING) is (not before)
                    and (citation['after_state'] == history.MISSING) is (not after),
                    'Exact changed citation state or binding differs')
            pins.add(citation_pin)
            seen_local[citation['transition']] += 1
        require(all(seen_local[key] == local[key] for key in history.CITATION_TRANSITIONS[1:4]),
                'Exact changed citation population differs')
        seen_citations.update(seen_local)
    require(all(seen_claims[key] == a[key] for key in history.CLAIM_TRANSITIONS[1:4])
            and all(seen_citations[key] == b[key] for key in history.CITATION_TRANSITIONS[1:4])
            and all(changed_reasons[key] == c[key] for key in history.REASON_TRANSITIONS[2:5]),
            'Exact changed claim, citation or reason detail totals differ')
    return a, b, c


def specification(report, expected, transitions, jobs, mode):
    job_ordinals = _validate_report(report, expected)
    require(mode in MODES, 'Explicit supported private history presentation disclosure required')
    result = {'format': SPEC, 'source_history_sha256': expected,
              'transition_ordinals': _selected(transitions, list(range(1, report['transition_count'] + 1)), 'transition'),
              'job_ordinals': _selected(jobs, job_ordinals, 'job'), 'disclosure_mode': mode}
    require(len(canonical(result)) <= MAX_SPEC_BYTES, 'Private history scope exceeds byte budget')
    return result


def _scope(report, expected, spec, spec_pin):
    matrix.exact(spec, ('format', 'source_history_sha256', 'transition_ordinals', 'job_ordinals', 'disclosure_mode'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin
            and specification(report, expected, spec['transition_ordinals'], spec['job_ordinals'],
                              spec['disclosure_mode']) == spec,
            'Exact private history presentation scope changed')
    return spec


def _job_row(transition, row):
    a, b = row['claim_transition_counts'], row['citation_transition_counts']
    return {
        'transition_ordinal': transition, **{key: row[key] for key in JOB_FIELDS[1:10]},
        'claim_binding_added_count': a[history.CLAIM_TRANSITIONS[2]],
        'claim_binding_missing_count': a[history.CLAIM_TRANSITIONS[3]],
        'claim_changed_count': a[history.CLAIM_TRANSITIONS[1]],
        'citation_binding_added_count': b[history.CITATION_TRANSITIONS[2]],
        'citation_binding_missing_count': b[history.CITATION_TRANSITIONS[3]],
    }


def _rows(report, spec):
    exact = spec['disclosure_mode'] == MODES[1]
    selected = set(spec['job_ordinals'])
    jobs, claims, citations = [], [], []
    total_claims = total_citations = 0
    for ordinal in spec['transition_ordinals']:
        for row in report['transitions'][ordinal - 1]['jobs']:
            if row['job_ordinal'] not in selected:
                continue
            jobs.append(_job_row(ordinal, row))
            total_claims += len(row['changed_claim_rows'])
            for claim in row['changed_claim_rows']:
                total_citations += len(claim['changed_citations'])
                if not exact:
                    continue
                common = {'transition_ordinal': ordinal, 'job_ordinal': row['job_ordinal']}
                claims.append({**common, **{key: claim[key] for key in CLAIM_FIELDS[2:]}})
                for citation in claim['changed_citations']:
                    citations.append({**common, 'claim_sha256': claim['claim_sha256'],
                                      **{key: citation[key] for key in CITATION_FIELDS[3:]}})
                require(len(claims) + len(citations) <= MAX_DETAIL_ROWS,
                        'Exact selected history detail exceeds row budget; choose a narrower scope')
    require(len(jobs) == len(spec['transition_ordinals']) * len(selected),
            'Explicit selected transition/job population differs')
    require((len(claims), len(citations)) == ((total_claims, total_citations) if exact else (0, 0)),
            'Exact selected disclosure population differs')
    return jobs, claims, citations, total_claims, total_citations


def _cell(value):
    # No free-form captured strings are allowed. Fixed state names,
    # lowercase SHA-256 digests, and nonnegative numbers cannot be CSV
    # formula prefixes. Explicitly refuse even if a future caller errs.
    if value is None:
        return ''
    if type(value) is bool:
        return 'true' if value else 'false'
    if type(value) is int:
        require(value >= 0, 'Nonnegative presentation number required')
        return str(value)
    require(isinstance(value, str) and 1 <= len(value) <= 128 and value.isascii()
            and all(c.isalnum() or c == '_' for c in value) and value[0].isalnum(),
            'Unsafe private history presentation cell')
    return value


def _csv(fields, rows):
    output = StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(fields)
    for row in rows:
        matrix.exact(row, fields)
        writer.writerow([_cell(row[key]) for key in fields])
    raw = output.getvalue().encode('ascii')
    require(len(raw) <= MAX_CSV_BYTES, 'Selected private history CSV exceeds byte budget')
    return raw


def _table(fields, rows):
    columns = ''.join('<th scope="col">' + escape(key.replace('_', ' ')) + '</th>' for key in fields)
    values = []
    for row in rows:
        values.append('<tr>' + ''.join('<td>' + escape(_cell(row[key])) + '</td>' for key in fields) + '</tr>')
    return '<div class="table"><table><thead><tr>' + columns + '</tr></thead><tbody>' + ''.join(values) + '</tbody></table></div>'


def _html(summary, jobs, claims, citations):
    title = 'Private exact citation history review'
    description = ('Source-bound observations in declared order. Missing review bindings do not establish revocation. '
                   'Declared disposition and reason differences do not establish correctness, approval or source truth.')
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<title>' + title + '</title>',
             '<style>body{font:16px system-ui,sans-serif;max-width:90rem;margin:auto;padding:1.5rem;color:#17233a;background:#fff}'
             'h1,h2{line-height:1.2}.table{overflow-x:auto;margin-bottom:1.5rem}table{border-collapse:collapse;width:100%}'
             'th,td{text-align:left;padding:.6rem;border-bottom:1px solid #d5dce5;overflow-wrap:anywhere;vertical-align:top}'
             'th{background:#edf1f7}code{overflow-wrap:anywhere}p{max-width:75ch}a{color:inherit}</style></head><body>',
             '<h1>' + title + '</h1><p>' + escape(description) + '</p>',
             '<p>Disclosure: <strong>' + escape(summary['disclosure_mode'].replace('_', ' ')) + '</strong></p>',
             '<p>Selected transition/job observations: ' + str(summary['selected_job_observation_count'])
             + ' of ' + str(summary['original_job_observation_count']) + '. Selected changed claim observations: '
             + str(summary['selected_changed_claim_observation_count']) + '. Selected changed citation observations: '
             + str(summary['selected_changed_citation_observation_count']) + '.</p>',
             '<p>Counts are observation occurrences, not independent evidence. No automatic decision or coverage update.</p>',
             '<h2>Selected job observations</h2>', _table(JOB_FIELDS, jobs)]
    if summary['disclosure_mode'] == MODES[1]:
        parts.extend(['<h2>Changed claims</h2>', _table(CLAIM_FIELDS, claims),
                      '<h2>Changed citations</h2>', _table(CITATION_FIELDS, citations)])
    else:
        parts.append('<p>Private stable claim and citation identifiers omitted. Detail CSV files are not included.</p>')
    parts.extend(['<p>Exact scope SHA-256: <code>' + escape(summary['scope_bytes_sha256']) + '</code></p>',
                  '</body></html>'])
    raw = ''.join(parts).encode('utf-8')
    require(len(raw) <= MAX_HTML_BYTES, 'Selected private history HTML exceeds byte budget')
    return raw


def project(report, expected, spec, spec_pin, maximum):
    maximum = matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    _scope(report, expected, spec, spec_pin)
    jobs, claims, citations, total_claims, total_citations = _rows(report, spec)
    exact = spec['disclosure_mode'] == MODES[1]
    original_jobs = report['transition_count'] * report['prepared_job_count']
    original_claims = sum(len(row['changed_claim_rows']) for t in report['transitions'] for row in t['jobs'])
    original_citations = sum(len(claim['changed_citations']) for t in report['transitions']
                             for row in t['jobs'] for claim in row['changed_claim_rows'])
    summary = {
        'format': SUMMARY_FORMAT, 'source_history_sha256': expected, 'scope_bytes_sha256': spec_pin,
        'disclosure_mode': spec['disclosure_mode'], 'selected_transition_ordinals': spec['transition_ordinals'],
        'selected_job_ordinals': spec['job_ordinals'],
        'original_job_observation_count': original_jobs, 'selected_job_observation_count': len(jobs),
        'omitted_job_observation_count': original_jobs - len(jobs),
        'original_changed_claim_observation_count': original_claims,
        'selected_changed_claim_observation_count': total_claims,
        'omitted_changed_claim_observation_count': original_claims - total_claims,
        'original_changed_citation_observation_count': original_citations,
        'selected_changed_citation_observation_count': total_citations,
        'omitted_changed_citation_observation_count': original_citations - total_citations,
        'exported_claim_detail_count': len(claims), 'exported_citation_detail_count': len(citations),
        'selected_frozen_claim_observation_count': sum(row['claim_count'] for row in jobs),
        'selected_frozen_citation_observation_count': sum(row['citation_count'] for row in jobs),
        'selected_unidentified_citation_observation_count': sum(row['unidentified_citation_count'] for row in jobs),
        'private_claim_and_citation_identifiers_included': exact,
        'repeated_observations_are_not_independent_evidence': True,
        'source_history_reproduction_required_before_render': True,
        'source_reproduction_claimed_by_renderer': False, **dict.fromkeys(history.FALSE_FIELDS, False),
    }
    summary[SUMMARY_PIN] = digest(summary)
    files = {SUMMARY: canonical(summary), JOBS: _csv(JOB_FIELDS, jobs),
             HTML: _html(summary, jobs, claims, citations)}
    if exact:
        files[CLAIMS] = _csv(CLAIM_FIELDS, claims)
        files[CITATIONS] = _csv(CITATION_FIELDS, citations)
    receipt = {'format': FORMAT, 'source_history_sha256': expected, 'scope_bytes_sha256': spec_pin,
               'summary_sha256': summary[SUMMARY_PIN], 'disclosure_mode': spec['disclosure_mode'],
               'selected_job_observation_count': len(jobs), 'selected_changed_claim_observation_count': total_claims,
               'selected_changed_citation_observation_count': total_citations,
               'exported_claim_detail_count': len(claims), 'exported_citation_detail_count': len(citations),
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in sorted(files.items())],
               'maximum_package_bytes': maximum, 'network_resources_included': False,
               'executable_scripts_included': False, 'proposal_text_included': False,
               'reason_text_included': False, 'reason_digests_included': False, 'source_paths_included': False,
               **dict.fromkeys(history.FALSE_FIELDS, False)}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Private selected review package exceeds exact byte budget')
    return files, receipt
