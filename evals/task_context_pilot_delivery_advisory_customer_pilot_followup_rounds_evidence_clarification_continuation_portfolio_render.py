"""Offline private portfolio dashboard and machine-readable audit tables.

The authoritative caller reproduces all original sources first. The
presentation accepts only a structurally consistent retained portfolio.
No proposal text, human reason text, local file path, executable script,
or external resource is included. CSV cells are limited to validated
identifiers, fixed categorical labels, ordinals and counts.
"""
import csv
from collections import Counter
from hashlib import sha256
from html import escape
from io import StringIO

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-portfolio-dashboard.v1'
PIN = 'advisory_customer_pilot_clarification_portfolio_dashboard_sha256'
JSON = 'private-portfolio.json'
HTML = 'private-portfolio.html'
SUPPLEMENTS = 'private-supplements.csv'
MEMBERSHIPS = 'private-source-memberships.csv'
ARRIVALS = 'private-retained-arrivals.csv'
RECEIPT = 'private-portfolio-dashboard-receipt.json'
MAX_HTML_BYTES = 32 * 1024 * 1024
MAX_CSV_BYTES = 16 * 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MIN_PACKAGE_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 112 * 1024 * 1024
LIMITS = {JSON: portfolio.MAX_BYTES, HTML: MAX_HTML_BYTES, SUPPLEMENTS: MAX_CSV_BYTES,
          MEMBERSHIPS: MAX_CSV_BYTES, ARRIVALS: MAX_CSV_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical

FALSE_FIELDS = ('reservation_is_source_access_grant', 'transmission_verified',
                'pending_supplements_counted_as_selected', 'automatic_selection_performed',
                'source_truth_verified', 'question_answered', 'original_gate_resolved',
                'execution_authorized', 'external_distribution_authorized',
                'atomic_source_snapshot_established')
SUPPLEMENT_FIELDS = ('plan_ordinal', 'continuation_ordinal', 'original_packet_ordinal',
                     'packet_sha256', 'supplement_sha256', 'selection_bytes_sha256',
                     'supplement_bytes_sha256', 'supplement_byte_count', 'state',
                     'selected_source_membership_count', 'cited_source_membership_count',
                     'retained_session_ordinal')
MEMBERSHIP_FIELDS = ('item_id', 'source_reference_sha256', 'plan_ordinal', 'continuation_ordinal',
                     'supplement_sha256', 'state', 'retained_session_ordinal', 'cited_in_retained_session')
ARRIVAL_FIELDS = ('combined_session_ordinal', 'plan_ordinal', 'continuation_ordinal',
                  'packet_sha256', 'supplement_sha256', 'selection_bytes_sha256',
                  'clarification_intake_sha256', 'response_sha256', 'clarification_review_sha256',
                  'trace_sha256', 'selected_source_membership_count', 'cited_source_membership_count',
                  'claim_count', 'citation_count')


def _pin(value):
    require(matrix.pin(value), 'Exact private portfolio digest required for presentation')
    return value


def _integer(value, low=0, high=1000000000):
    return matrix.integer(value, low, high)


def _identity(row):
    return row['plan_ordinal'], row['continuation_ordinal']


def _validate(report):
    """Validate presentation denominators; not an independent custody claim."""
    require(isinstance(report, dict) and report.get('format') == portfolio.FORMAT
            and matrix.pin(report.get(portfolio.PIN))
            and digest({key: value for key, value in report.items() if key != portfolio.PIN}) == report[portfolio.PIN]
            and len(canonical(report)) <= portfolio.MAX_BYTES
            and all(report.get(key) is False for key in FALSE_FIELDS)
            and report['exact_reservations_disjoint'] is True
            and report['retained_arrival_order_preserved'] is True,
            'Exact nonauthorizing private portfolio required for presentation')
    for key in ('baseline_coverage_sha256', 'current_coverage_sha256', 'question_drilldown_sha256'):
        _pin(report[key])
    base = _integer(report['baseline_session_count'], 2, coverage.MAX_SESSIONS)
    current = _integer(report['current_session_count'], base, coverage.MAX_SESSIONS)
    count = _integer(report['plan_count'], 2, portfolio.MAX_PLANS)
    prepared = _integer(report['prepared_supplement_count'], count, coverage.MAX_SESSIONS - base)
    retained = _integer(report['retained_supplement_count'], 0, prepared)
    require(retained == current - base and report['pending_supplement_count'] == prepared - retained
            and report['remaining_session_capacity'] == coverage.MAX_SESSIONS - current,
            'Portfolio session capacity arithmetic differs')
    require(isinstance(report['plans'], list) and len(report['plans']) == count
            and isinstance(report['retained_arrival_order'], list)
            and len(report['retained_arrival_order']) == retained,
            'Exact portfolio plan and arrival rosters required')
    rows, by_identity, by_pin = [], {}, {}
    plan_pins = set()
    for ordinal, plan in enumerate(report['plans'], 1):
        require(_integer(plan['plan_ordinal'], 1, count) == ordinal
                and _pin(plan['continuation_sha256']) not in plan_pins,
                'Exact distinct portfolio plan order required')
        plan_pins.add(plan['continuation_sha256'])
        _pin(plan['specification_bytes_sha256'])
        n = _integer(plan['prepared_supplement_count'], 1, prepared)
        require(isinstance(plan['supplements'], list) and len(plan['supplements']) == n,
                'Exact prepared supplement roster required')
        states = Counter()
        for supplement_ordinal, source in enumerate(plan['supplements'], 1):
            require(_integer(source['continuation_ordinal'], 1, n) == supplement_ordinal
                    and source['state'] in portfolio.STATES
                    and source['transmission_verified'] is False
                    and source['external_distribution_authorized'] is False,
                    'Exact nonauthorizing prepared supplement required')
            pin = _pin(source['supplement_sha256'])
            require(pin not in by_pin, 'Repeated prepared supplement digest')
            for key in ('packet_sha256', 'selection_bytes_sha256', 'supplement_bytes_sha256'):
                _pin(source[key])
            _integer(source['original_packet_ordinal'], 1, 32)
            _integer(source['supplement_byte_count'], 1, 512 * 1024)
            selected = _integer(source['selected_source_membership_count'], 1, 128)
            cited = _integer(source['cited_source_membership_count'], 0, selected)
            completion = source['retained_session']
            if source['state'] == portfolio.STATES[0]:
                require(completion is None and cited == 0, 'Pending supplement cannot claim retained citations')
                session_ordinal = None
            else:
                require(isinstance(completion, dict)
                        and completion['plan_ordinal'] == ordinal
                        and completion['continuation_ordinal'] == supplement_ordinal
                        and completion['supplement_sha256'] == pin
                        and completion['selected_source_membership_count'] == selected
                        and completion['cited_source_membership_count'] == cited,
                        'Retained portfolio completion identity differs')
                session_ordinal = _integer(completion['combined_session_ordinal'], base + 1, current)
            row = {key: source[key] for key in SUPPLEMENT_FIELDS
                   if key not in ('plan_ordinal', 'retained_session_ordinal')}
            row['plan_ordinal'] = ordinal
            row['retained_session_ordinal'] = session_ordinal
            rows.append(row)
            by_identity[ordinal, supplement_ordinal] = row
            by_pin[pin] = row
            states[source['state']] += 1
        require(plan['retained_supplement_count'] == states[portfolio.STATES[1]]
                and plan['pending_supplement_count'] == states[portfolio.STATES[0]],
                'Portfolio plan supplement count arithmetic differs')
        local = [row for row in rows if row['plan_ordinal'] == ordinal]
        require(plan['prepared_source_membership_count'] == sum(row['selected_source_membership_count'] for row in local)
                and plan['retained_source_membership_count'] == sum(row['selected_source_membership_count'] for row in local if row['retained_session_ordinal'] is not None)
                and plan['pending_source_membership_count'] == sum(row['selected_source_membership_count'] for row in local if row['retained_session_ordinal'] is None)
                and plan['prepared_supplement_byte_count'] == sum(row['supplement_byte_count'] for row in local)
                and plan['pending_supplement_byte_count'] == sum(row['supplement_byte_count'] for row in local if row['retained_session_ordinal'] is None),
                'Portfolio plan source membership and byte arithmetic differs')
    require(len(rows) == prepared and sum(row['retained_session_ordinal'] is not None for row in rows) == retained,
            'Portfolio prepared/retained supplement denominator differs')
    arrival = []
    arrival_pins = set()
    for ordinal, source in enumerate(report['retained_arrival_order'], base + 1):
        require(_integer(source['combined_session_ordinal'], base + 1, current) == ordinal,
                'Portfolio retained arrival order differs')
        pin = _pin(source['supplement_sha256'])
        require(pin in by_pin and pin not in arrival_pins, 'Unknown or repeated retained supplement')
        arrival_pins.add(pin)
        row = by_pin[pin]
        require(row['retained_session_ordinal'] == ordinal and _identity(row) == _identity(source)
                and all(source[key] == row[key] for key in ('packet_sha256', 'selection_bytes_sha256',
                    'selected_source_membership_count', 'cited_source_membership_count')),
                'Retained arrival and prepared supplement differ')
        for key in ('clarification_intake_sha256', 'response_sha256', 'clarification_review_sha256', 'trace_sha256'):
            _pin(source[key])
        _integer(source['claim_count'])
        _integer(source['citation_count'])
        require(source['question_answered'] is False and source['original_gate_resolved'] is False,
                'Retained arrival cannot establish original question resolution')
        require(source == report['plans'][row['plan_ordinal'] - 1]['supplements'][row['continuation_ordinal'] - 1]['retained_session'],
                'Prepared supplement retained session differs from arrival roster')
        arrival.append({key: source[key] for key in ARRIVAL_FIELDS})
    require(isinstance(report['reserved_memberships'], list), 'Exact reserved membership roster required')
    membership, seen, per_supplement, cited_counts = [], set(), Counter(), Counter()
    for source in report['reserved_memberships']:
        pair = _pin(source['item_id']), _pin(source['source_reference_sha256'])
        require(pair not in seen and source['source_truth_verified'] is False
                and type(source['cited_in_retained_session']) is bool,
                'Distinct nonauthorizing reserved source membership required')
        seen.add(pair)
        pin = _pin(source['supplement_sha256'])
        require(pin in by_pin and _identity(source) == _identity(by_pin[pin])
                and source['state'] == by_pin[pin]['state']
                and source['retained_session_ordinal'] == by_pin[pin]['retained_session_ordinal']
                and (source['retained_session_ordinal'] is not None or not source['cited_in_retained_session']),
                'Reserved membership and prepared supplement state differ')
        per_supplement[pin] += 1
        cited_counts[pin] += int(source['cited_in_retained_session'])
        membership.append({key: source[key] for key in MEMBERSHIP_FIELDS})
    require(all(per_supplement[pin] == row['selected_source_membership_count']
                and cited_counts[pin] == row['cited_source_membership_count'] for pin, row in by_pin.items()),
            'Portfolio reserved source membership arithmetic differs')
    pending_count = sum(row['retained_session_ordinal'] is None for row in membership)
    require(len(membership) == report['prepared_source_membership_count']
            and pending_count == report['pending_source_membership_count']
            and len(membership) - pending_count == report['retained_source_membership_count']
            and _integer(report['current_unselected_source_membership_count']) - pending_count == report['unselected_memberships_outside_portfolio_count']
            and _integer(report['unselected_memberships_outside_portfolio_count']) >= 0
            and report['prepared_supplement_byte_count'] == sum(row['supplement_byte_count'] for row in rows)
            and report['pending_supplement_byte_count'] == sum(row['supplement_byte_count'] for row in rows if row['retained_session_ordinal'] is None)
            and report['all_prepared_supplements_have_retained_sessions'] is (retained == prepared),
            'Portfolio dashboard original denominator arithmetic differs')
    return rows, membership, arrival


def _csv(fields, rows):
    stream = StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\r\n', quoting=csv.QUOTE_MINIMAL)
    writer.writeheader()
    for row in rows:
        matrix.exact(row, fields)
        # No free-text cells, paths or formula-prefixed user text. All
        # identifier values are digests and categories are fixed tokens.
        clean = {}
        for key in fields:
            value = row[key]
            if value is None:
                clean[key] = ''
            elif type(value) is bool:
                clean[key] = 'true' if value else 'false'
            elif type(value) is int:
                clean[key] = _integer(value)
            else:
                require(matrix.pin(value) or value in portfolio.STATES,
                        'Unsafe or unsupported CSV cell in private portfolio')
                clean[key] = value
        writer.writerow(clean)
    raw = stream.getvalue().encode('ascii')
    require(len(raw) <= MAX_CSV_BYTES, 'Private portfolio CSV exceeds byte budget')
    return raw


STYLE = """body{font-family:system-ui,sans-serif;line-height:1.55;color:#162636;background:#f4f7fa;max-width:90rem;margin:auto;padding:1.5rem}
h1,h2,h3{line-height:1.25}h2{border-bottom:1px solid #ccd5de;padding-bottom:.5rem}section,article{background:white;border:1px solid #cad4de;border-radius:.35rem;padding:1rem;margin:1rem 0}
a{color:#184e87}a:focus-visible{outline:3px solid #184e87;outline-offset:3px}.warning{border-left:.35rem solid #946200;padding:.75rem 1rem;background:#fff7e2}
table{width:100%;border-collapse:collapse;font-size:.95rem}caption{text-align:left;font-weight:bold;margin:.5rem 0}th,td{text-align:left;vertical-align:top;padding:.45rem;border-bottom:1px solid #ccd5dc;overflow-wrap:anywhere}th{background:#edf2f6}.scroll{overflow-x:auto}
dl{display:grid;grid-template-columns:minmax(10rem,1fr) minmax(0,3fr);gap:.3rem .6rem}dt{font-weight:bold}dd{margin:0;overflow-wrap:anywhere}code{overflow-wrap:anywhere}
nav ul{display:flex;gap:1.5rem;flex-wrap:wrap}summary{font-weight:bold;cursor:pointer;margin:.5rem 0}
@media(max-width:42rem){body{padding:.75rem}dl{display:block}dd{margin-bottom:.55rem}}@media print{body{background:white;padding:0}section,article{border:0}nav{display:none}}"""


def _text(value):
    if value is None:
        return 'Not retained'
    if type(value) is bool:
        return 'Yes' if value else 'No'
    return escape(str(value), quote=True)


def _code(value):
    return '<code>' + _text(value) + '</code>'


def _dl(rows):
    return '<dl>' + ''.join('<dt>' + _text(key) + '</dt><dd>' + value + '</dd>'
                            for key, value in rows) + '</dl>'


def _table(caption, headers, rows):
    return ('<div class="scroll"><table><caption>' + _text(caption) + '</caption><thead><tr>' +
            ''.join('<th scope="col">' + _text(header) + '</th>' for header in headers) +
            '</tr></thead><tbody>' +
            ''.join('<tr>' + ''.join('<td>' + cell + '</td>' for cell in row) + '</tr>' for row in rows) +
            '</tbody></table></div>')


def _label(state):
    return 'Prepared — no retained session' if state == portfolio.STATES[0] else 'Retained session reconciled'


def _anchor(plan, supplement):
    return 'plan-' + str(_integer(plan, 1, portfolio.MAX_PLANS)) + '-supplement-' + str(_integer(supplement, 1, 32))


def _link(row):
    anchor = _anchor(*_identity(row))
    label = 'Plan ' + str(row['plan_ordinal']) + ' / supplement ' + str(row['continuation_ordinal'])
    return '<a href="#' + anchor + '">' + _text(label) + '</a>'


def _render(report, rows, membership, arrival):
    summary = _dl([('Baseline coverage digest', _code(report['baseline_coverage_sha256'])),
                   ('Current coverage digest', _code(report['current_coverage_sha256'])),
                   ('Portfolio digest', _code(report[portfolio.PIN])),
                   ('Original frozen inventory', _text(report['frozen_inventory_count'])),
                   ('Original baseline sessions', _text(report['baseline_session_count'])),
                   ('Current retained sessions', _text(report['current_session_count'])),
                   ('Remaining session capacity', _text(report['remaining_session_capacity'])),
                   ('Unselected memberships outside portfolio', _text(report['unselected_memberships_outside_portfolio_count']))])
    counts = _table('Prepared and retained denominators', ('Population', 'Prepared', 'Retained', 'Pending'), [
        ('Supplements', _text(report['prepared_supplement_count']), _text(report['retained_supplement_count']), _text(report['pending_supplement_count'])),
        ('Source memberships', _text(report['prepared_source_membership_count']), _text(report['retained_source_membership_count']), _text(report['pending_source_membership_count'])),
        ('Supplement bytes', _text(report['prepared_supplement_byte_count']),
         _text(report['prepared_supplement_byte_count'] - report['pending_supplement_byte_count']), _text(report['pending_supplement_byte_count']))])
    pending = [row for row in rows if row['state'] == portfolio.STATES[0]]
    pending_table = (_table('Explicit pending supplements', ('Prepared supplement', 'Original packet', 'Source memberships', 'Bytes'),
                            [(_link(row), _text(row['original_packet_ordinal']), _text(row['selected_source_membership_count']),
                              _text(row['supplement_byte_count'])) for row in pending])
                     if pending else '<p>All prepared supplements have a retained session. This does not establish that the original questions are answered.</p>')
    arrival_table = (_table('Actual retained session order', ('Session ordinal', 'Prepared supplement', 'Selected memberships', 'Cited memberships', 'Claims'),
                            [(_text(row['combined_session_ordinal']), _link(row), _text(row['selected_source_membership_count']),
                              _text(row['cited_source_membership_count']), _text(row['claim_count'])) for row in arrival])
                     if arrival else '<p>No returned session has been retained for these plans.</p>')
    members = {}
    for row in membership:
        members.setdefault(row['supplement_sha256'], []).append(row)
    plans_html = []
    for plan in report['plans']:
        ordinal = plan['plan_ordinal']
        local = [row for row in rows if row['plan_ordinal'] == ordinal]
        plan_summary = _dl([('Plan digest', _code(plan['continuation_sha256'])),
                            ('Specification byte digest', _code(plan['specification_bytes_sha256'])),
                            ('Prepared supplements', _text(plan['prepared_supplement_count'])),
                            ('Retained supplements', _text(plan['retained_supplement_count'])),
                            ('Pending supplements', _text(plan['pending_supplement_count']))])
        content = []
        for row in local:
            metadata = _dl([('State', _text(_label(row['state']))),
                            ('Original packet digest', _code(row['packet_sha256'])),
                            ('Supplement digest', _code(row['supplement_sha256'])),
                            ('Supplement byte digest', _code(row['supplement_bytes_sha256'])),
                            ('Private selection byte digest', _code(row['selection_bytes_sha256'])),
                            ('Retained session ordinal', _text(row['retained_session_ordinal'])),
                            ('Payload bytes', _text(row['supplement_byte_count']))])
            table = _table('Exact reserved source memberships', ('Original item digest', 'Retained source reference digest', 'State', 'Cited in retained session'),
                           [(_code(member['item_id']), _code(member['source_reference_sha256']),
                             _text(_label(member['state'])), _text(member['cited_in_retained_session']))
                            for member in members[row['supplement_sha256']]])
            content.append('<details id="' + _anchor(*_identity(row)) + '"><summary>Supplement ' +
                           str(row['continuation_ordinal']) + ' — ' + _text(_label(row['state'])) +
                           '</summary>' + metadata + table + '</details>')
        plans_html.append('<article><h3>Plan ' + str(ordinal) + '</h3>' + plan_summary +
                          ''.join(content) + '</article>')
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="referrer" content="no-referrer">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'script-src \'none\'; connect-src \'none\'; object-src \'none\'; base-uri \'none\'; form-action \'none\'">'
            '<title>Private continuation portfolio</title><style>' + STYLE + '</style></head><body><main>'
            '<h1>Private continuation portfolio</h1>'
            '<p class="warning">Local coordinator inspection only. Preparation is not transmission. A retained session is not verified evidence or an answered question. '
            'No source access, external distribution, original gate resolution or execution is authorized.</p>'
            '<nav aria-label="Report sections"><ul><li><a href="#scope">Scope</a></li><li><a href="#pending">Pending</a></li>'
            '<li><a href="#arrivals">Retained arrivals</a></li><li><a href="#plans">Plans and memberships</a></li></ul></nav>'
            '<section id="scope"><h2>Scope and coverage</h2>' + summary + counts + '</section>'
            '<section id="pending"><h2>Pending work</h2>' + pending_table + '</section>'
            '<section id="arrivals"><h2>Retained arrival order</h2>' + arrival_table + '</section>'
            '<section id="plans"><h2>Prepared plans and source memberships</h2>' + ''.join(plans_html) +
            '</section></main></body></html>\n').encode('utf-8')


def project(report, maximum):
    matrix.integer(maximum, MIN_PACKAGE_BYTES, MAX_PACKAGE_BYTES)
    rows, memberships, arrivals = _validate(report)
    html = _render(report, rows, memberships, arrivals)
    files = {JSON: canonical(report), HTML: html,
             SUPPLEMENTS: _csv(SUPPLEMENT_FIELDS, rows),
             MEMBERSHIPS: _csv(MEMBERSHIP_FIELDS, memberships),
             ARRIVALS: _csv(ARRIVAL_FIELDS, arrivals)}
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items()),
            'Private portfolio dashboard artifact exceeds byte limit')
    entries = [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
               for name, raw in files.items()]
    receipt = {'format': FORMAT, 'portfolio_sha256': report[portfolio.PIN],
               'baseline_coverage_sha256': report['baseline_coverage_sha256'],
               'current_coverage_sha256': report['current_coverage_sha256'],
               'plan_count': report['plan_count'], 'prepared_supplement_count': len(rows),
               'retained_supplement_count': len(arrivals), 'pending_supplement_count': report['pending_supplement_count'],
               'prepared_source_membership_count': len(memberships),
               'pending_source_membership_count': report['pending_source_membership_count'],
               'files': entries, 'payload_byte_count': sum(row['byte_count'] for row in entries),
               'max_package_bytes': maximum, 'private_stable_identifiers_included': True,
               'static_html_only': True, 'proposal_text_included': False, 'reason_text_included': False,
               'local_source_paths_included': False, 'network_requested': False,
               'source_truth_verified': False, 'question_answered': False,
               'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(len(files[RECEIPT]) <= MAX_RECEIPT_BYTES and sum(map(len, files.values())) <= maximum,
            'Private portfolio dashboard exceeds explicit byte budget; no artifacts silently omitted')
    return files, receipt
