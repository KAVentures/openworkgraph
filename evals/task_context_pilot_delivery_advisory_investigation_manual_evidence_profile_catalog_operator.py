"""Read-only exact local profile-contract discovery.

The catalog derives relationships from the existing typed argument
builders. A strict subset relationship describes reuse of unchanged
source bindings, not a workflow dependency, a recommended sequence,
a successful operation, or permission to access evidence.
"""
from collections import Counter
from html import escape
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-profile-contract-catalog.v1'
PIN = 'profile_contract_catalog_sha256'
PAGE = 'openworkgraph.delivery-advisory-profile-contract-catalog-page.v1'
PAGE_PIN = 'profile_contract_catalog_page_sha256'
FOCUS = 'openworkgraph.delivery-advisory-profile-contract-catalog-focus.v1'
FOCUS_PIN = 'profile_contract_catalog_focus_sha256'
PACKAGE = 'openworkgraph.delivery-advisory-profile-contract-catalog-package.v1'
PACKAGE_PIN = 'profile_contract_catalog_package_sha256'
CATALOG = 'private-profile-contract-catalog.json'
HTML = 'private-profile-contract-catalog.html'
RECEIPT = 'private-profile-contract-catalog-receipt.json'
MAX_STAGES = 100
MAX_OPERATIONS = 2000
MAX_REPORT_BYTES = 4 * 1024 * 1024
MAX_HTML_BYTES = 4 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 9 * 1024 * 1024
LIMITS = {CATALOG: MAX_REPORT_BYTES, HTML: MAX_HTML_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
FAMILIES = ('stages', 'strict_extensions', 'equal_contract_pairs', 'incompatible_pairs', 'operations')
FALSE_FIELDS = (
    'source_binding_values_included', 'source_artifacts_verified',
    'operation_completion_verified', 'workflow_dependencies_inferred',
    'preferred_next_stage_selected', 'operation_executed',
    'local_confirmation_stored', 'disclosure_permission_stored', 'execution_authorized',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _fields(stage, contract):
    return [{'flag': field.name, 'kind': field.kind, 'choices': list(field.choices)}
            for field in contract.values()]


def _strict(before, after):
    return set(before) < set(after) and all(before[name] == after[name] for name in before)


def _counts(fields):
    counts = Counter(field.kind for field in fields.values())
    require(set(counts) <= {'path', 'pin', 'positive_int', 'enum'}, 'Unsupported source contract field')
    return {kind: counts[kind] for kind in ('path', 'pin', 'positive_int', 'enum')}


def _op_rows(stage, schema):
    result = []
    for name, policy in schema['operations'].items():
        fields = []
        for flag in (*policy['required_fresh_flags'], *policy['optional_fresh_flags']):
            field = profile.FRESH_FIELDS[flag]
            choices = profile.PAGE_FAMILIES.get(stage, ()) if flag == '--family' else field.choices
            fields.append({'flag': flag, 'kind': field.kind, 'choices': list(choices),
                           'required': flag in policy['required_fresh_flags']})
        result.append({
            'stage': stage, 'local_operation': name,
            'required_fresh_field_count': len(policy['required_fresh_flags']),
            'optional_fresh_field_count': len(policy['optional_fresh_flags']),
            'fresh_fields': fields,
            'exclusive_or_existing_output_required': profile.STAGES[stage].operations[name].retention,
            'explicit_local_confirmation_required': True,
            'private_json_opt_in_allowed': policy['private_json_opt_in_allowed'],
            'explicit_private_json_required_at_invocation': profile.requires_private_json(stage, name),
            'operation_executed': False,
        })
    return result


def catalog():
    """Deterministic complete population of current allowlisted contracts."""
    stages = list(profile.STAGES)
    require(1 <= len(stages) <= MAX_STAGES, 'Bounded source profile stage population required')
    fields = {stage: profile.fields(stage) for stage in stages}
    successors = {stage: [other for other in stages if _strict(fields[stage], fields[other])]
                  for stage in stages}
    predecessors = {stage: [other for other in stages if stage in successors[other]] for stage in stages}
    immediate = {stage: [target for target in successors[stage]
                         if not any(target in successors[mid] for mid in successors[stage])]
                 for stage in stages}
    equal, incompatible, extensions = [], [], []
    for index, stage in enumerate(stages):
        before = fields[stage]
        for target in successors[stage]:
            after = fields[target]
            new = {name: field for name, field in after.items() if name not in before}
            extensions.append({
                'from_stage': stage, 'to_stage': target,
                'inherited_binding_count': len(before), 'new_binding_count': len(new),
                'target_binding_count': len(after), 'new_binding_kind_counts': _counts(new),
                'new_source_fields': _fields(target, new),
                'no_intermediate_strict_extension_contract': target in immediate[stage],
                'operation_prerequisite_or_completion_verified': False,
            })
        for target in stages[index+1:]:
            after = fields[target]
            shared = sorted(name for name in set(before)&set(after) if before[name] == after[name])
            changed = sorted(name for name in set(before)&set(after) if before[name] != after[name])
            if before == after:
                equal.append({'first_stage': stage, 'second_stage': target,
                              'identical_binding_contract_count': len(before),
                              'strict_extension_allowed': False})
            elif target not in successors[stage] and stage not in successors[target]:
                incompatible.append({
                    'first_stage': stage, 'second_stage': target,
                    'unchanged_shared_binding_count': len(shared),
                    'changed_shared_field_flags': changed,
                    'first_only_field_count': len(set(before)-set(after)),
                    'second_only_field_count': len(set(after)-set(before)),
                    'strict_extension_allowed': False,
                    'separate_source_profile_required': True,
                })
    rows, operations = [], []
    for stage in stages:
        contract, schema = fields[stage], profile.schema(stage)
        ops = _op_rows(stage, schema)
        operations.extend(ops)
        rows.append({
            'stage': stage, 'source_binding_count': len(contract),
            'source_binding_kind_counts': _counts(contract),
            'source_fields': _fields(stage, contract),
            'operation_count': len(ops), 'local_operations': [row['local_operation'] for row in ops],
            'strict_predecessor_count': len(predecessors[stage]),
            'strict_predecessor_stages': predecessors[stage],
            'strict_extension_count': len(successors[stage]),
            'strict_extension_stages': successors[stage],
            'immediate_strict_extension_stages': immediate[stage],
            'immediate_strict_predecessor_stages': [other for other in stages if stage in immediate[other]],
            'minimal_binding_contract_in_catalog': not predecessors[stage],
            'maximal_binding_contract_in_catalog': not successors[stage],
            'stage_is_not_operation_progress': True,
        })
    require(len(operations) <= MAX_OPERATIONS, 'Bounded operation roster required')
    require(len(extensions)+len(equal)+len(incompatible) == len(stages)*(len(stages)-1)//2,
            'Every unordered stage pair must have exactly one contract relation')
    result = {
        'format': FORMAT, 'stage_count': len(stages), 'operation_count': len(operations),
        'strict_extension_pair_count': len(extensions),
        'immediate_strict_extension_pair_count': sum(len(targets) for targets in immediate.values()),
        'equal_contract_pair_count': len(equal), 'incompatible_contract_pair_count': len(incompatible),
        'minimal_binding_contract_count': sum(row['minimal_binding_contract_in_catalog'] for row in rows),
        'maximal_binding_contract_count': sum(row['maximal_binding_contract_in_catalog'] for row in rows),
        'stages': rows, 'strict_extensions': extensions, 'equal_contract_pairs': equal,
        'incompatible_pairs': incompatible, 'operations': operations,
        'every_current_allowlisted_stage_accounted_for': True,
        'every_unordered_stage_pair_accounted_for': True,
        'strict_extension_relations_are_not_workflow_order': True,
        'original_operator_remains_authoritative': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Profile contract catalog exceeds byte budget')
    return result


def _current(report, expected):
    require(matrix.pin(expected) and report.get(PIN) == expected
            and report == catalog(), 'Independent exact current profile contract catalog required')
    return report


def page(report, expected, family, offset, limit):
    _current(report, expected)
    require(family in FAMILIES, 'Explicit profile catalog page family required')
    rows = report[family]
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset+limit, count)
    value = {
        'format': PAGE, 'profile_contract_catalog_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end-offset, 'remaining_row_count': count-end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'stage_count': report['stage_count'], 'operation_count': report['operation_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    value[PAGE_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_REPORT_BYTES, 'Profile catalog page exceeds byte budget')
    return value


def focus(value, expected, report, catalog_pin):
    """Report exact current-stage operations and possible strict reuse only."""
    value = profile.validate(value, expected)
    _current(report, catalog_pin)
    stage = value['stage']
    current = next(row for row in report['stages'] if row['stage'] == stage)
    extensions = [row for row in report['strict_extensions'] if row['from_stage'] == stage]
    ops = [row for row in report['operations'] if row['stage'] == stage]
    result = {
        'format': FOCUS, 'profile_contract_catalog_sha256': catalog_pin,
        'profile_bytes_sha256': expected, 'stage': stage,
        'parent_profile_bytes_sha256': value['parent_profile_bytes_sha256'],
        'source_binding_count': len(value['bindings']), 'operation_count': len(ops),
        'strict_extension_count': len(extensions),
        'immediate_strict_extension_count': len(current['immediate_strict_extension_stages']),
        'current_stage_operations': ops, 'strict_extensions': extensions,
        'no_strict_extension_in_current_catalog': not extensions,
        'source_profile_values_not_printed': True,
        'strict_extensions_are_not_recommendations_or_completed_operations': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[FOCUS_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private profile contract focus exceeds byte budget')
    return result


def focus_preview(path, expected, catalog_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private local profile contract inspection required')
    path = Path(profile._path(str(path)))
    raw, value = profile._read_profile(path, expected)
    operation._separate_sources(value, [path])
    result = focus(value, expected, catalog(), catalog_pin)
    reviewop._repeat(path, raw, profile.MAX_BYTES)
    return result


def _html(report):
    ops = {}
    extensions = {}
    for row in report['operations']:
        ops.setdefault(row['stage'], []).append(row)
    for row in report['strict_extensions']:
        extensions.setdefault(row['from_stage'], []).append(row)
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<meta name="referrer" content="no-referrer"><title>OWG local source profile contracts</title>',
        '<style>:root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}',
        'main{max-width:76rem;margin:auto}section{border-top:1px solid #87939d;padding:1rem 0}',
        'summary{font-weight:600;cursor:pointer}details{margin:.5rem 0;padding:.3rem 0}',
        'code{overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.3rem;border-bottom:1px solid #87939d}',
        '.notice{border-left:4px solid #87939d;padding:.8rem}a{overflow-wrap:anywhere}</style></head><body><main>',
        '<h1>Local source profile contract catalog</h1>',
        '<p class="notice">These relationships are derived from exact typed source fields. They do not establish workflow dependencies, '
        'operation completion, readiness, or a recommended next step. No source binding values or permissions are included. '
        'Every actual operation must be explicitly selected and independently validated.</p>',
        '<p>', str(report['stage_count']), ' stages · ', str(report['operation_count']), ' local operations · ',
        str(report['strict_extension_pair_count']), ' strict reuse pairs · ',
        str(report['incompatible_contract_pair_count']), ' nonextendable pairs</p>',
        '<p>Exact catalog digest: <code>', escape(report[PIN]), '</code></p><nav aria-label="Stage index"><ul>',
    ]
    for row in report['stages']:
        stage = escape(row['stage'])
        parts.extend(('<li><a href="#stage-', stage, '">', stage, '</a> — ',
                      str(row['source_binding_count']), ' source bindings</li>'))
    parts.append('</ul></nav>')
    for row in report['stages']:
        stage = row['stage']
        parts.extend(('<section id="stage-', escape(stage), '"><h2>', escape(stage), '</h2><p>',
                      str(row['source_binding_count']), ' exact source fields · ',
                      str(row['operation_count']), ' allowlisted operations</p>',
                      '<details><summary>Required reusable source bindings</summary>',
                      '<table><thead><tr><th>Flag</th><th>Type</th><th>Fixed choices</th></tr></thead><tbody>'))
        for field in row['source_fields']:
            parts.extend(('<tr><td><code>', escape(field['flag']), '</code></td><td>', escape(field['kind']),
                          '</td><td>', escape(', '.join(field['choices'])), '</td></tr>'))
        parts.extend(('</tbody></table></details><h3>Explicit local operations</h3>',))
        for op in ops[stage]:
            parts.extend(('<details><summary>', escape(op['local_operation']), ' — ',
                          str(op['required_fresh_field_count']), ' required fresh fields</summary><p>',
                          'Private JSON: ', 'explicitly required' if op['explicit_private_json_required_at_invocation']
                          else 'fresh opt-in allowed' if op['private_json_opt_in_allowed'] else 'not allowed',
                          '. Fresh local confirmation always required.</p><ul>'))
            for field in op['fresh_fields']:
                parts.extend(('<li><code>', escape(field['flag']), '</code> — ', escape(field['kind']),
                              ' (required)' if field['required'] else ' (optional)',
                              ': '+escape(', '.join(field['choices'])) if field['choices'] else '', '</li>'))
            parts.append('</ul></details>')
        parts.append('<h3>Strictly extend unchanged bindings</h3>')
        if stage not in extensions:
            parts.append('<p>No strict extension in the current catalog. This does not establish completion.</p>')
        for ext in extensions.get(stage, []):
            target = escape(ext['to_stage'])
            parts.extend(('<details><summary>', target, ' — ', str(ext['new_binding_count']),
                          ' additional fields</summary><p><a href="#stage-', target, '">Target contract</a>. ',
                          'Minimal direct contract extension.' if ext['no_intermediate_strict_extension_contract']
                          else 'Other strict intermediate contracts exist.', '</p><ul>'))
            for field in ext['new_source_fields']:
                parts.extend(('<li><code>', escape(field['flag']), '</code> — ', escape(field['kind']), '</li>'))
            parts.append('</ul></details>')
        parts.append('</section>')
    parts.append('<p>Use the exact profile, operation worksheet and fresh local preflight. No operation was run.</p></main></body></html>')
    raw = ''.join(parts).encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Profile contract catalog HTML exceeds byte budget')
    return raw


def project(maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    report = catalog()
    files = {CATALOG: canonical(report), HTML: _html(report)}
    receipt = {
        'format': PACKAGE, 'profile_contract_catalog_sha256': report[PIN],
        'stage_count': report['stage_count'], 'operation_count': report['operation_count'],
        'strict_extension_pair_count': report['strict_extension_pair_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'static_offline_catalog_only': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PACKAGE_PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    require(catalog() == report, 'Local source contract catalog changed during export')
    return files, receipt


def preview(maximum):
    return project(maximum)[1]


def retain(maximum, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact local catalog preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = project(maximum)
    require(receipt[PACKAGE_PIN] == expected, 'Original exact source contract catalog changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--max-catalog-bytes', type=int, required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--confirm-local', action='store_true', required=True)
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    p = sub.add_parser('page', allow_abbrev=False)
    p.add_argument('--catalog-sha256', required=True)
    p.add_argument('--family', choices=FAMILIES, required=True)
    p.add_argument('--offset', type=int, default=0)
    p.add_argument('--limit', type=int, default=20)
    p = sub.add_parser('focus', allow_abbrev=False)
    p.add_argument('--profile', type=Path, required=True)
    p.add_argument('--profile-sha256', required=True)
    p.add_argument('--catalog-sha256', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'page':
            print(canonical(page(catalog(), a.catalog_sha256, a.family, a.offset, a.limit)).decode('ascii'))
        elif a.operation == 'focus':
            print(canonical(focus_preview(a.profile, a.profile_sha256, a.catalog_sha256,
                                          confirmed=True)).decode('ascii'))
        else:
            result = (preview(a.max_catalog_bytes) if a.operation == 'preview'
                      else retain(a.max_catalog_bytes, target=a.output, expected=a.expected_sha256,
                                  verify=a.operation == 'verify', confirmed=True))
            print(canonical(result).decode('ascii') if a.show_private_json else result[PACKAGE_PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Local profile contract catalog refused; inspect exact current catalog and optional profile.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
