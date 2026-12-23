"""Create a static, private, human-readable alternative-chain comparison.

The local export path independently reproduces all explicitly retained
branches and the pinned comparison before creating the report. The HTML
contains structural scope and packet metadata only; it has no scripts,
external resources, input forms, or execution controls. Opening the
private HTML displays its metadata. It is not a portable public handoff.
"""
from hashlib import sha256
from html import escape
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_comparison_operator as comparison

single = comparison.single
chain = comparison.chain
matrix = comparison.matrix
canonical = comparison.canonical
digest = comparison.digest
require = comparison.require
handoff = single.handoffop

FORMAT = comparison.FORMAT + '-static-report.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_chain_comparison_report_sha256'
HTML = 'private-gap-chain-comparison.html'
RECEIPT = 'private-gap-chain-comparison-report-receipt.json'
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, RECEIPT: MAX_RECEIPT_BYTES}


def _show(value):
    if type(value) is bool:
        return 'Yes' if value else 'No'
    if isinstance(value, (tuple, list)):
        return ', '.join(map(_show, value)) if value else 'None'
    if value is None:
        return 'Not supplied'
    require(type(value) in (str, int), 'Unexpected static metadata value')
    return str(value)


def _cell(value):
    return escape(_show(value), quote=True)


def _table(title, headings, rows):
    output = ['<section><h2>', _cell(title), '</h2><div class="scroll"><table><thead><tr>']
    output.extend('<th scope="col">'+_cell(heading)+'</th>' for heading in headings)
    output.append('</tr></thead><tbody>')
    count = 0
    for row in rows:
        require(len(row) == len(headings), 'Exact static metadata row width required')
        output.append('<tr>')
        output.extend('<td>'+_cell(value)+'</td>' for value in row)
        output.append('</tr>')
        count += 1
    if not count:
        output.append('<tr><td colspan="'+str(len(headings))+'">No observations</td></tr>')
    output.append('</tbody></table></div><p>'+str(count)+' rows.</p></section>')
    return ''.join(output)


def _details(title, rows):
    return _table(title, ('Measure', 'Value'), rows)


def _partition(partition):
    return [partition[field] for field in ('left_count', 'right_count', 'shared_count',
                                           'left_only_count', 'right_only_count', 'union_count')]


def _html(value):
    # All dynamic metadata passes through _cell, including fixed-format
    # digests and population aliases. No dynamic HTML attributes, URLs,
    # embedded JSON, scripts or executable data are created.
    sections = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'style-src \'unsafe-inline\'; script-src \'none\'; connect-src \'none\'; '
        'object-src \'none\'; form-action \'none\'; base-uri \'none\'">',
        '<meta name="referrer" content="no-referrer">',
        '<title>Private OWG retrieval-chain comparison</title><style>',
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;'
        'line-height:1.55;margin:1.5rem}main{max-width:96rem;margin:auto}'
        'h1,h2{line-height:1.25}h2{margin-top:2rem}'
        '.notice{border-left:4px solid #87939d;padding:.8rem}section{margin-bottom:1.5rem}'
        '.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:.92rem}'
        'th,td{text-align:left;vertical-align:top;padding:.45rem .65rem;'
        'border-bottom:1px solid #87939d;overflow-wrap:anywhere}th{font-weight:600}'
        '@media print{body{margin:0}.scroll{overflow:visible}tr{break-inside:avoid}}',
        '</style></head><body><main><h1>Private evidence retrieval-chain comparison</h1>',
        '<p class="notice">Private structural metadata is displayed on opening this file. '
        'No source text, raw response, path, provider action or authorization is included. '
        'Branches are alternatives in supplied order, not a chronology or ranking. '
        'Shared measurements do not prove equal values, independent reviewer agreement, '
        'source truth or authority to merge, distribute or execute anything.</p>',
        _details('Exact retained comparison identity', (
            ('Comparison SHA-256', value[comparison.PIN]),
            ('Original full query SHA-256', value['full_query_sha256']),
            ('Initial gap roster SHA-256', value['initial_gap_requests_sha256']),
            ('Initial coverage SHA-256', value['initial_coverage_sha256']),
            ('Initial ordered packet digests', value['initial_packet_sha256s']),
        )),
        _details('Original target and aggregate denominators', (
            ('Measurement mode', value['target']['target_mode']),
            ('Selected original populations', value['target']['target_population_ids']),
            ('Selected original query ordinals', value['target']['target_query_ordinals']),
            ('Original target measurement scopes', value['target']['target_measurement_scope_count']),
            ('Initially missing scopes', value['initial_missing_scope_count']),
            ('Fulfilled in no branch', value['fulfilled_in_no_branch_count']),
            ('Fulfilled in some but not all branches', value['fulfilled_in_some_but_not_all_branches_count']),
            ('Fulfilled in every branch', value['fulfilled_in_every_branch_count']),
            ('Distinct retained stage identities', value['distinct_stage_count']),
            ('Stage memberships across branches', value['stage_membership_count']),
            ('Distinct new packet identities', value['distinct_new_packet_identity_count']),
            ('New packet memberships across branches', value['new_packet_identity_membership_count']),
            ('Distinct retained input bytes', value['distinct_input_byte_count']),
            ('Logical branch input bytes (includes repeated membership)', value['logical_branch_input_byte_count']),
        )),
        '<p>Collective coverage is descriptive; it does not produce a combined valid chain '
        'or establish that any single branch supplies all target measurements.</p>',
        _table('Independently verified branches',
               ('Branch', 'Stages', 'New packets', 'Remaining capacity', 'Fulfilled scopes',
                'Remaining scopes', 'Target fully supplied', 'Capacity exhausted with gaps'),
               ([row['branch_ordinal'], row['stage_count'], row['new_packet_count'],
                 row['remaining_packet_capacity'], row['newly_fulfilled_target_scope_count'],
                 row['remaining_target_missing_scope_count'], row['explicit_target_fully_supplied'],
                 row['packet_capacity_exhausted_with_target_gaps']]
                for row in value['branches'])),
        _table('Measurement availability change by branch',
               ('Branch', 'Measurement family', 'Original', 'Previously supplied',
                'Newly supplied', 'Updated supplied', 'Still unavailable'),
               ([row['branch_ordinal'], family, delta['original_count'],
                 delta['previously_supplied_count'], delta['newly_supplied_count'],
                 delta['updated_supplied_count'], delta['remaining_unavailable_count']]
                for row in value['branches'] for family in ('population', 'query_measurement', 'pair_measurement')
                for delta in [row['coverage_measurement_delta'][family]])),
        _table('Branch packet and coverage identities',
               ('Branch', 'Chain verification digest', 'Ordered batch receipt digests',
                'Final ordered packet digests', 'Final coverage digest', 'Final gap roster digest'),
               ([row['branch_ordinal'], row['chain_verification_sha256'], row['stage_sha256s'],
                 row['final_packet_sha256s'], row['final_coverage_sha256'],
                 row['final_gap_requests_sha256']] for row in value['branches'])),
        _table('Pairwise exact set partitions',
               ('Left', 'Right', 'Population', 'Left count', 'Right count', 'Shared',
                'Left only', 'Right only', 'Union'),
               ([row['left_branch_ordinal'], row['right_branch_ordinal'], label, *_partition(row[field])]
                for row in value['pairs'] for label, field in (
                    ('Fulfilled target scopes', 'fulfilled_scope_partition'),
                    ('Remaining target scopes', 'remaining_scope_partition'),
                    ('New packet identities', 'new_packet_identity_partition')))),
        _table('Pairwise lineage equality',
               ('Left', 'Right', 'Common stage prefix', 'Shared stage identities',
                'Left is prefix', 'Right is prefix', 'Same fulfilled scopes',
                'Same packet set', 'Same packet order', 'Same coverage', 'Same gap roster'),
               ([row['left_branch_ordinal'], row['right_branch_ordinal'],
                 row['common_stage_prefix_count'], row['exact_shared_stage_identity_count'],
                 row['left_is_exact_stage_prefix_of_right'], row['right_is_exact_stage_prefix_of_left'],
                 row['same_fulfilled_scope_set'], row['same_final_packet_identity_set'],
                 row['same_final_ordered_packet_population'], row['same_final_coverage_digest'],
                 row['same_final_remaining_roster_digest']] for row in value['pairs'])),
        _table('Exact missing-scope membership',
               ('Original population', 'Original query ordinals', 'Fulfilled in branches'),
               ([row['population_id'], row['query_ordinals'], row['fulfilled_in_branch_ordinals']]
                for row in value['scope_memberships'])),
        _table('Scope membership counts',
               ('Fulfilled in branches', 'Distinct original scopes'),
               ([row['branch_ordinals'], row['count']] for row in value['scope_membership_counts'])),
        _table('Population-level missing-scope denominators',
               ('Original population', 'Initially missing', 'Fulfilled in no branch',
                'Fulfilled in every branch'),
               ([row['population_id'], row['initial_missing_scope_count'],
                 row['fulfilled_in_no_branch_count'], row['fulfilled_in_every_branch_count']]
                for row in value['population_rows'])),
        _table('Exact retained stage identities and memberships',
               ('Batch receipt digest', 'Branch and stage ordinals', 'Retained file bytes'),
               ([row['batch_sha256'],
                 ['Branch %d, stage %d' % (item['branch_ordinal'], item['stage_ordinal'])
                  for item in row['occurrences']], row['package_byte_count']]
                for row in value['stages'])),
        _table('Exact new packet identity memberships',
               ('Compact packet digest', 'Containing branches'),
               ([row['compact_packet_sha256'], row['branch_ordinals']]
                for row in value['new_packet_identities'])),
        '<p>The report is static and contains no browser-side verification. '
        'Reproduce its private package with the local verify command before relying on its '
        'exact bytes. Authoritative original-source replay remains a separate requirement.</p>',
        '</main></body></html>',
    ]
    raw = ''.join(sections).encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Static private report exceeds HTML byte budget')
    return raw


def project(value, expected, maximum):
    """Render a pinned comparison value; this function alone does not replay inputs."""
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(type(value) is dict and matrix.pin(expected)
            and value.get(comparison.PIN) == expected
            and value.get('format') == comparison.FORMAT
            and digest({key: item for key, item in value.items() if key != comparison.PIN}) == expected
            and len(canonical(value)) <= comparison.MAX_RECEIPT_BYTES
            and all(value.get(field) is False for field in comparison.FALSE_FIELDS)
            and value.get('authoritative_original_source_replay_still_required') is True,
            'Exact pinned nonauthorizing comparison required')
    files = {HTML: _html(value)}
    receipt = {
        'format': FORMAT,
        'comparison_sha256': expected,
        'comparison_bytes_sha256': digest(value),
        'full_query_sha256': value['full_query_sha256'],
        'initial_gap_requests_sha256': value['initial_gap_requests_sha256'],
        'branch_count': value['branch_count'],
        'pair_count': value['pair_count'],
        'initial_missing_scope_count': value['initial_missing_scope_count'],
        'distinct_stage_count': value['distinct_stage_count'],
        'distinct_new_packet_identity_count': value['distinct_new_packet_identity_count'],
        'html_bytes_sha256': sha256(files[HTML]).hexdigest(),
        'maximum_package_bytes': maximum,
        'files': handoff._manifest(files),
        'private_metadata_visible_on_open': True,
        'original_source_text_embedded': False,
        'browser_side_verification_performed': False,
        'input_branch_replay_performed_by_renderer': False,
        'browser_script_embedded': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'authoritative_original_source_replay_still_required': True,
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoff._bounded(files, LIMITS, maximum)
    return files, receipt


def _package(branches, packets, input_maximum, retained, comparison_pin, output_maximum, *, extras=()):
    retained = single.review._path(retained)
    require(matrix.pin(comparison_pin), 'Independent retained comparison digest required')
    value = comparison.preview(branches, packets, input_maximum, confirmed=True,
                               extras=[retained, *extras])
    require(value[comparison.PIN] == comparison_pin, 'Original exact comparison replay differs')
    raw = canonical(value)
    single.reviewop._repeat(retained, raw, comparison.MAX_RECEIPT_BYTES)
    files, receipt = project(value, comparison_pin, output_maximum)
    single.reviewop._repeat(retained, raw, comparison.MAX_RECEIPT_BYTES)
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit local private static comparison report confirmation required')
    return _package(*args)[1]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private report retention and independently recorded preview digest required')
    root = single.clientop._root(Path(target), verify=verify_existing)
    files, receipt = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact static comparison report preview changed')
    handoff._write(root, files, LIMITS, verify_existing)
    return receipt


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--branch-batch', nargs=3, action='append', required=True,
                       metavar=('BRANCH', 'PATH', 'SHA256'))
        p.add_argument('--packet', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--max-comparison-input-bytes', type=int, required=True)
        p.add_argument('--retained-chain-comparison', type=Path, required=True)
        p.add_argument('--chain-comparison-sha256', required=True)
        p.add_argument('--max-report-package-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-chain-comparison-report', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (comparison._cli_branches(a.branch_batch), a.packet, a.max_comparison_input_bytes,
                a.retained_chain_comparison, a.chain_comparison_sha256, a.max_report_package_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap chain comparison report refused; inspect exact inputs and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
