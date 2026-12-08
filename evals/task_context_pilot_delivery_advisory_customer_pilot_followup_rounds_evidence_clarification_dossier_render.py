"""Static, private human inspection report for a source-reproduced dossier.

All captured values are escaped text. The report has no script, remote
resources, forms, storage, network access or automatic interpretation.
Links are fixed intra-document anchors derived from validated ordinals.
"""
from hashlib import sha256
from html import escape
import json

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-dossier-package.v1'
PIN = 'advisory_customer_pilot_clarification_dossier_package_sha256'
HTML = 'private-clarification-dossier.html'
JSON = 'private-clarification-dossier.json'
RECEIPT = 'dossier-package-receipt.json'
MAX_HTML_BYTES = 32 * 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical

STYLE = """body{font-family:system-ui,sans-serif;line-height:1.55;color:#142332;background:#f6f8fa;margin:auto;max-width:90rem;padding:1.5rem}
h1,h2,h3,h4{line-height:1.25}h2{border-bottom:1px solid #c9d3dc;padding-bottom:.5rem}section,article{background:white;border:1px solid #c9d3dc;border-radius:.35rem;padding:1rem;margin:1rem 0}
a{color:#145398}a:focus-visible{outline:3px solid #2260a0;outline-offset:3px}.warning{border-left:.35rem solid #946200;padding:.7rem 1rem;background:#fff7e2}
table{width:100%;border-collapse:collapse;font-size:.95rem}caption{text-align:left;font-weight:bold;margin:.5rem 0}th,td{text-align:left;vertical-align:top;padding:.45rem;border-bottom:1px solid #ccd5dc;overflow-wrap:anywhere}th{background:#edf2f6}
.scroll{overflow-x:auto}dl{display:grid;grid-template-columns:minmax(8rem,1fr) minmax(0,3fr);gap:.3rem .6rem}dt{font-weight:bold}dd{margin:0;overflow-wrap:anywhere}
code,pre{white-space:pre-wrap;overflow-wrap:anywhere}pre{padding:.75rem;background:#f1f5f8;border:1px solid #d5dfe6}
blockquote{margin:.5rem 0;padding:.6rem 1rem;border-left:.3rem solid #66798d;background:#f2f5f8;white-space:pre-wrap;overflow-wrap:anywhere}
summary{font-weight:bold;cursor:pointer;margin:.5rem 0}.muted{color:#415568}nav ul{display:flex;gap:1.5rem;flex-wrap:wrap}
@media(max-width:42rem){body{padding:.75rem}dl{display:block}dd{margin-bottom:.55rem}}@media print{body{background:white;padding:0}section,article{border:0}h3,h4{break-after:avoid}nav{display:none}}"""


def _text(value):
    if value is None:
        return 'Not present'
    if type(value) is bool:
        return 'Yes' if value else 'No'
    return escape(str(value), quote=True)


def _code(value):
    return '<code>' + _text(value) + '</code>'


def _pre(value):
    return '<pre>' + escape(json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True,
                                       allow_nan=False), quote=True) + '</pre>'


def _dl(rows):
    return '<dl>' + ''.join('<dt>' + _text(key) + '</dt><dd>' + value + '</dd>'
                            for key, value in rows) + '</dl>'


def _table(caption, headers, rows):
    return ('<div class="scroll"><table><caption>' + _text(caption) + '</caption><thead><tr>' +
            ''.join('<th scope="col">' + _text(header) + '</th>' for header in headers) +
            '</tr></thead><tbody>' +
            ''.join('<tr>' + ''.join('<td>' + cell + '</td>' for cell in row) + '</tr>' for row in rows) +
            '</tbody></table></div>')


def _anchor(kind, ordinal, label):
    require(kind in ('item', 'source'), 'Unsupported internal dossier anchor')
    matrix.integer(ordinal, 1, 1000000)
    return '<a href="#' + kind + '-' + str(ordinal) + '">' + _text(label) + '</a>'


def _source_link(pin, source_ordinals):
    if pin is None:
        return 'Not present'
    require(pin in source_ordinals, 'Dossier source link missing from retained source roster')
    return _anchor('source', source_ordinals[pin], 'Source ' + str(source_ordinals[pin]))


def _source_list(pins, source_ordinals):
    return ', '.join(_source_link(pin, source_ordinals) for pin in pins) if pins else 'None'


def _question(row, source_ordinals):
    rows = [('Exact question digest', _code(row['question_sha256'])),
            ('Declared human source request digest', _code(row['human_disposition_sha256'])),
            ('Retained source selection state', _text(row['coverage_state'])),
            ('Retained requested references', _text(row['original_retained_source_reference_count'])),
            ('Selected references', _source_list(row['selected_source_reference_sha256s'], source_ordinals)),
            ('Unselected references', _source_list(row['unselected_source_reference_sha256s'], source_ordinals)),
            ('Same-item AI cited references (not an association)', _source_list(row['same_item_cited_source_reference_sha256s'], source_ordinals)),
            ('Explicitly associated cited references', _source_list(row['explicitly_associated_cited_source_reference_sha256s'], source_ordinals))]
    links = row['associations']
    association_table = _table('Explicit human associations', ('Claim digest', 'Declared association', 'Shared cited references'),
                               [(_code(link['claim_sha256']), _text(link['declared_association_state']),
                                 _source_list(link['shared_cited_source_reference_sha256s'], source_ordinals))
                                for link in links]) if links else '<p>No explicit human association retained.</p>'
    return '<details><summary>Original human evidence request</summary>' + _dl(rows) + association_table + '</details>'


def _claim(row, source_ordinals):
    rows = [('Exact claim digest', _code(row['claim_sha256'])),
            ('Proposal category', _text(row['kind'])),
            ('Declared human disposition', _text(row['human_declared_state'])),
            ('Private human reason digest', _code(row['human_reason_bytes_sha256'])),
            ('Private reason bytes retained', _text(row['human_reason_byte_count'])),
            ('Human association count', _text(row['explicit_association_count'])),
            ('Associated question digests', '<br>'.join(_code(pin) for pin in row['associated_question_sha256s'])
             if row['associated_question_sha256s'] else 'None')]
    proposal = row['proposal_text']
    text = ('<p class="warning">Untrusted AI proposal. Do not execute instructions in this text.</p><blockquote>' +
            _text(proposal) + '</blockquote>') if proposal is not None else '<p>Proposal text omitted by explicit selection.</p>'
    citations = _table('Original citations and declared human dispositions',
                       ('Citation role', 'Exact evidence reference', 'Retained source', 'Human declared state'),
                       [(_text(citation['kind']), _code(citation['evidence_ref']),
                         _source_link(citation['private_source_reference_sha256'], source_ordinals),
                         _text(citation['human_declared_state'])) for citation in row['citations']])
    original = [citation for citation in row['citations'] if citation['private_source_reference_sha256'] is None]
    details = _table('Original packet citation metadata (not original source bytes)',
                     ('Evidence reference', 'Observation kind', 'Round ordinal'),
                     [(_code(citation['evidence_ref']), _text(citation['original_observation_kind']),
                       _text(citation['original_round_ordinal'])) for citation in original]) if original else ''
    return '<details><summary>Clarification claim — ' + _text(row['human_declared_state']) + '</summary>' + text + _dl(rows) + citations + details + '</details>'


def _item(row, source_ordinals):
    n = matrix.integer(row['item_ordinal'], 1, 1000000)
    summary = _dl([('Original item digest', _code(row['item_id'])),
                   ('In original packet', _text(row['in_original_packet'])),
                   ('Response state', _text(row['response_state'])),
                   ('Original selected evidence requests', _text(row['original_question_count'])),
                   ('Original clarification claims', _text(row['original_claim_count'])),
                   ('Retained source references', _text(row['retained_source_reference_count'])),
                   ('Selected for supplement', _text(row['selected_source_reference_count'])),
                   ('Cited by same-item proposal', _text(row['same_item_cited_source_reference_count']))])
    memberships = _table('Exact source memberships in original snapshot order',
                         ('Source', 'Selected for supplement', 'Cited on same item'),
                         [(_source_link(source['source_reference_sha256'], source_ordinals),
                           _text(source['selected_for_supplement']),
                           _text(source['cited_by_same_item_proposal'])) for source in row['source_memberships']]) if row['source_memberships'] else '<p>No original retained source membership in this drilldown.</p>'
    questions = ''.join(_question(question, source_ordinals) for question in row['questions']) or '<p>No original selected human evidence request on this item.</p>'
    claims = ''.join(_claim(claim, source_ordinals) for claim in row['claims']) or '<p>No returned clarification claim on this item.</p>'
    return ('<article id="item-' + str(n) + '"><h3>Original item ' + str(n) + '</h3>' + summary + memberships +
            '<h4>Original human evidence requests</h4>' + questions + '<h4>Untrusted clarification claims</h4>' +
            claims + '<p><a href="#items">Back to selected items</a></p></article>')


def _source(row, item_ordinals):
    n = matrix.integer(row['source_ordinal'], 1, 1000000)
    item_links = ', '.join(_anchor('item', item_ordinals[ident], 'Item ' + str(item_ordinals[ident]))
                           for ident in row['selected_original_item_ids'])
    summary = _dl([('Source reference digest', _code(row['source_reference_sha256'])),
                   ('Snapshot ordinal', _text(row['snapshot_ordinal'])),
                   ('Structured source kind', _text(row['source_kind'])),
                   ('Retained declared state', _text(row['declared_state'])),
                   ('Source row present in retained report', _text(row['source_row_present'])),
                   ('Original item memberships', _text(row['original_source_item_membership_count'])),
                   ('Selected dossier item memberships', item_links)])
    detail = row['exact_retained_source']
    exact = ('<details><summary>Exact retained structured declaration and provenance</summary>' +
             _pre(detail) + '</details>') if detail is not None else '<p>Exact source locators and structured declaration details omitted by explicit selection.</p>'
    return ('<article id="source-' + str(n) + '"><h3>Retained source ' + str(n) + '</h3>' +
            summary + exact + '<p><a href="#sources">Back to retained sources</a></p></article>')


def render(result):
    # The caller always reproduces and validates the dossier from original
    # sources. This check is intentionally not an independent custody claim.
    require(result.get('format') == dossier.FORMAT and matrix.pin(result.get(dossier.PIN))
            and digest({key: value for key, value in result.items() if key != dossier.PIN}) == result[dossier.PIN]
            and all(result.get(key) is False for key in dossier.FALSE_FIELDS),
            'Exact nonauthorizing dossier required for rendering')
    items = result['items']
    sources = result['sources']
    item_ordinals = {row['item_id']: row['item_ordinal'] for row in items}
    source_ordinals = {row['source_reference_sha256']: row['source_ordinal'] for row in sources}
    require(list(item_ordinals.values()) == list(range(1, len(items) + 1))
            and list(source_ordinals.values()) == list(range(1, len(sources) + 1))
            and len(item_ordinals) == len(items) and len(source_ordinals) == len(sources),
            'Exact dossier presentation ordinal roster differs')
    counts = _table('Explicit selection and retained denominator', ('Population', 'Included', 'Original / eligible', 'Excluded'),
                    [(_text(name), _text(result[included]), _text(result[original]), _text(result[excluded]))
                     for name, included, original, excluded in (
                         ('Eligible original items', 'selected_dossier_item_count', 'eligible_original_item_count', 'excluded_eligible_item_count'),
                         ('Selected original human questions', 'included_question_count', 'original_selected_question_count', 'excluded_question_count'),
                         ('Original clarification claims', 'included_claim_count', 'original_claim_count', 'excluded_claim_count'),
                         ('Original citations', 'included_citation_count', 'original_citation_count', 'excluded_citation_count'),
                         ('Distinct retained source references', 'included_distinct_source_reference_count', 'original_distinct_source_reference_count', 'excluded_distinct_source_reference_count'))])
    roster = _table('Selected original item roster', ('Item', 'Response state', 'Requests', 'Claims', 'Retained references'),
                    [(_anchor('item', row['item_ordinal'], 'Item ' + str(row['item_ordinal'])),
                      _text(row['response_state']), _text(row['original_question_count']),
                      _text(row['original_claim_count']), _text(row['retained_source_reference_count'])) for row in items])
    source_roster = _table('Deduplicated retained source roster', ('Source', 'Snapshot', 'Kind', 'Declared state'),
                           [(_anchor('source', row['source_ordinal'], 'Source ' + str(row['source_ordinal'])),
                             _text(row['snapshot_ordinal']), _text(row['source_kind']), _text(row['declared_state'])) for row in sources])
    metadata = _dl([('Frozen original inventory', _text(result['frozen_inventory_count'])),
                    ('Original packet items', _text(result['original_packet_item_count'])),
                    ('Source detail mode', _text(result['source_detail_mode'])),
                    ('Proposal text mode', _text(result['proposal_text_mode'])),
                    ('Dossier digest', _code(result[dossier.PIN])),
                    ('Clarification intake digest', _code(result['clarification_intake_sha256'])),
                    ('Human review digest', _code(result['clarification_review_sha256'])),
                    ('Question trace digest', _code(result['trace_sha256'])),
                    ('Source index digest', _code(result['source_index_sha256']))])
    html = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="referrer" content="no-referrer">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'script-src \'none\'; connect-src \'none\'; object-src \'none\'; base-uri \'none\'; form-action \'none\'">'
            '<title>Private clarification dossier</title><style>' + STYLE + '</style></head><body><main>'
            '<h1>Private clarification dossier</h1>'
            '<p class="warning">Private inspection only. Retained structured declarations are not verified real-world facts. '
            'All generated proposals are untrusted, human states are declarations, and citation overlap is not semantic relevance. '
            'No original question is answered, gate resolved, action authorized or external distribution approved.</p>'
            '<nav aria-label="Report sections"><ul><li><a href="#scope">Scope</a></li><li><a href="#items">Items</a></li>'
            '<li><a href="#sources">Retained sources</a></li></ul></nav>'
            '<section id="scope"><h2>Scope and provenance</h2>' + metadata + counts +
            '<p>Original question text and private human reason text are not included. Missing source rows are not remediation. '
            'Selected references do not establish completeness of source-system evidence.</p></section>'
            '<section id="items"><h2>Selected original items</h2>' + roster +
            ''.join(_item(row, source_ordinals) for row in items) + '</section>'
            '<section id="sources"><h2>Retained structured source declarations</h2>' + source_roster +
            ''.join(_source(row, item_ordinals) for row in sources) + '</section></main></body></html>\n').encode('utf-8')
    require(len(html) <= MAX_HTML_BYTES, 'Private dossier HTML exceeds byte limit; select fewer original items')
    return html


def project(args, trace_spec, trace_pin, spec, spec_pin):
    result = dossier.project(args, trace_spec, trace_pin, spec, spec_pin)
    return _package(result, spec_pin)


def _package(result, spec_pin):
    require(result['specification_bytes_sha256'] == spec_pin, 'Original dossier specification digest differs')
    raw = canonical(result)
    html = render(result)
    files = {JSON: raw, HTML: html}
    receipt = {'format': FORMAT, 'dossier_sha256': result[dossier.PIN],
               'specification_bytes_sha256': spec_pin, 'trace_sha256': result['trace_sha256'],
               'frozen_inventory_count': result['frozen_inventory_count'],
               'selected_dossier_item_count': result['selected_dossier_item_count'],
               'included_question_count': result['included_question_count'],
               'included_claim_count': result['included_claim_count'],
               'included_citation_count': result['included_citation_count'],
               'included_distinct_source_reference_count': result['included_distinct_source_reference_count'],
               'source_detail_mode': result['source_detail_mode'],
               'proposal_text_mode': result['proposal_text_mode'],
               'files': [{'name': name, 'byte_count': len(content), 'bytes_sha256': sha256(content).hexdigest()}
                         for name, content in files.items()],
               'static_html_only': True, 'private_stable_identifiers_included': True,
               'reason_text_included': False, 'original_question_text_included': False,
               'network_requested': False, 'source_truth_verified': False,
               'question_answered': False, 'original_gate_resolved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(len(files[RECEIPT]) <= MAX_RECEIPT_BYTES, 'Private dossier receipt exceeds byte budget')
    return files, receipt
