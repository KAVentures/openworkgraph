"""Inspect explicit divergent source profiles without merging or executing them.

The supplied tree is replayed from its pinned private index. This report
describes exact binding equality, contract differences and common ancestry
only. A compatible source contract is not a recommendation to reuse a
binding or permission to access any referenced source.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_history_operator as history
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_tree_operator as tree
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-profile-branch-comparison.v1'
PIN = 'manual_evidence_profile_branch_comparison_sha256'
PAGE = 'openworkgraph.delivery-advisory-manual-evidence-profile-branch-comparison-page.v1'
PAGE_PIN = 'manual_evidence_profile_branch_comparison_page_sha256'
MAX_BYTES = 512 * 1024
MAX_SELECTION = 16
FAMILIES = ('selected_profiles', 'field_comparison', 'pair_comparison')
FALSE_FIELDS = (*tree.FALSE_FIELDS, 'binding_values_recommended',
                'source_contracts_merged', 'source_artifact_identity_verified',
                'cross_branch_reuse_authorized', 'profile_selection_is_approval')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _selection(ordinals, count):
    require(isinstance(ordinals, (list, tuple))
            and 2 <= len(ordinals) <= MAX_SELECTION,
            'Explicit selection of two to sixteen supplied profiles required')
    result = [matrix.integer(ordinal, 1, count) for ordinal in ordinals]
    require(result == sorted(set(result)),
            'Unique selected ordinals in retained tree order required')
    return result


def _lineage(rows, ordinal):
    result = []
    while ordinal is not None:
        result.append(ordinal)
        ordinal = rows[ordinal - 1]['parent_profile_ordinal']
    return tuple(reversed(result))


def _common_ancestor(lineages):
    shared = set(lineages[0])
    for lineage in lineages[1:]:
        shared.intersection_update(lineage)
    return max(shared)


def _identity(value, field):
    # The value is used only in private memory, never hashed separately
    # or emitted. Type equality avoids conflating booleans and integers.
    binding = value['bindings'][field]
    return type(binding), binding


def _field_comparison(values, selected, common):
    contracts = {ordinal: profile.fields(values[ordinal - 1]['stage'])
                 for ordinal in selected}
    base = profile.fields(values[common - 1]['stage'])
    names = sorted(set().union(*(set(fields) for fields in contracts.values())))
    result = []
    for name in names:
        present = [ordinal for ordinal in selected if name in contracts[ordinal]]
        missing = [ordinal for ordinal in selected if name not in contracts[ordinal]]
        groups = {}
        # Group by exact equality only; expose ordinal memberships, not
        # values, per-value hashes, paths, or inferred artifact identity.
        for ordinal in present:
            key = (contracts[ordinal][name], _identity(values[ordinal - 1], name))
            groups.setdefault(key, []).append(ordinal)
        kinds = sorted({contracts[ordinal][name].kind for ordinal in present})
        inherited = name in base
        if inherited:
            require(not missing and len(groups) == 1,
                    'Common ancestor field not identically retained')
        result.append({
            'flag': name,
            'binding_kinds': kinds,
            'inherited_from_common_ancestor': inherited,
            'present_profile_ordinals': present,
            'absent_profile_ordinals': missing,
            'distinct_exact_binding_group_count': len(groups),
            'exact_binding_groups': list(groups.values()),
            'shared_identically_across_selection': not missing and len(groups) == 1,
            'different_exact_bindings_present': len(groups) > 1,
            'artifact_identity_or_truth_verified': False,
        })
    return result


def _pair(values, rows, left, right, lineages):
    a, b = values[left - 1], values[right - 1]
    af, bf = profile.fields(a['stage']), profile.fields(b['stage'])
    common = _common_ancestor([lineages[left], lineages[right]])
    shared = set(af) & set(bf)
    equal = sorted(name for name in shared
                   if af[name] == bf[name] and _identity(a, name) == _identity(b, name))
    different = sorted(shared - set(equal))
    left_only = sorted(set(af) - set(bf))
    right_only = sorted(set(bf) - set(af))
    base = profile.fields(values[common - 1]['stage'])
    require(set(base) <= set(equal), 'Common ancestor binding differs')
    relation = 'divergent'
    if left in lineages[right]:
        relation = 'left_is_ancestor'
    elif right in lineages[left]:
        relation = 'right_is_ancestor'
    return {
        'left_profile_ordinal': left,
        'right_profile_ordinal': right,
        'left_stage': rows[left - 1]['stage'],
        'right_stage': rows[right - 1]['stage'],
        'common_ancestor_ordinal': common,
        'relationship': relation,
        'left_edges_from_common_ancestor': len(lineages[left]) - len(lineages[common]),
        'right_edges_from_common_ancestor': len(lineages[right]) - len(lineages[common]),
        'common_ancestor_binding_count': len(base),
        'shared_flag_count': len(shared),
        'equal_shared_binding_count': len(equal),
        'equal_shared_new_binding_count': len(equal) - len(base),
        'different_shared_binding_count': len(different),
        'left_only_binding_count': len(left_only),
        'right_only_binding_count': len(right_only),
        'equal_shared_flags': equal,
        'different_shared_flags': different,
        'left_only_flags': left_only,
        'right_only_flags': right_only,
        'same_source_contract': af == bf,
        'same_exact_binding_population': af == bf and not different,
        'branch_merge_or_reuse_authorized': False,
    }


def project(values, pins, index_pin, ordinals):
    """Reproduce every tree edge before inspecting the explicit selection."""
    report = tree.project(values, pins, index_pin)
    return _project_verified(values, report, ordinals)


def _project_verified(values, report, ordinals):
    rows = report['profiles']
    selected = _selection(ordinals, len(rows))
    lineages = {ordinal: _lineage(rows, ordinal)
                for ordinal in range(1, len(rows) + 1)}
    common = _common_ancestor([lineages[ordinal] for ordinal in selected])
    fields = _field_comparison(values, selected, common)
    pairs = [_pair(values, rows, left, right, lineages)
             for i, left in enumerate(selected) for right in selected[i+1:]]
    selections = [{
        'profile_ordinal': ordinal,
        'stage': rows[ordinal - 1]['stage'],
        'profile_bytes_sha256': rows[ordinal - 1]['profile_bytes_sha256'],
        'depth_from_root': rows[ordinal - 1]['depth_from_root'],
        'lineage_ordinals': list(lineages[ordinal]),
        'binding_count': rows[ordinal - 1]['total_binding_count'],
        'is_leaf_in_supplied_tree': rows[ordinal - 1]['is_leaf_in_supplied_tree'],
    } for ordinal in selected]
    result = {
        'format': FORMAT,
        'profile_tree_sha256': report[tree.PIN],
        'private_profile_tree_index_sha256': report['private_profile_tree_index_sha256'],
        'supplied_profile_count': len(rows),
        'selected_profile_count': len(selected),
        'omitted_profile_count': len(rows) - len(selected),
        'common_ancestor_ordinal': common,
        'common_ancestor_stage': rows[common - 1]['stage'],
        'common_ancestor_binding_count': rows[common - 1]['total_binding_count'],
        'selected_binding_membership_count': sum(row['binding_count'] for row in selections),
        'distinct_selected_flag_count': len(fields),
        'distinct_exact_binding_group_count': sum(row['distinct_exact_binding_group_count'] for row in fields),
        'shared_identical_flag_count': sum(row['shared_identically_across_selection'] for row in fields),
        'different_binding_flag_count': sum(row['different_exact_bindings_present'] for row in fields),
        'partially_present_flag_count': sum(bool(row['absent_profile_ordinals']) for row in fields),
        'pair_count': len(pairs),
        'divergent_pair_count': sum(row['relationship'] == 'divergent' for row in pairs),
        'selected_profiles': selections,
        'field_comparison': fields,
        'pair_comparison': pairs,
        'entire_supplied_tree_reproduced': True,
        'selected_ordinals_explicit': True,
        'exact_equality_is_not_source_truth': True,
        'branch_order_is_not_preference': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private branch report exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    body = dict(report)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and report['format'] == FORMAT
            and all(report.get(name) is False for name in FALSE_FIELDS),
            'Exact nonauthorizing branch comparison required')
    require(family in FAMILIES, 'Explicit branch comparison page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= max(profile.MAX_BINDINGS * MAX_SELECTION,
                                                         MAX_SELECTION * (MAX_SELECTION - 1) // 2),
            'Bounded branch comparison rows required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    result = {
        'format': PAGE,
        'branch_comparison_sha256': expected,
        'profile_tree_sha256': report['profile_tree_sha256'],
        'family': family,
        'offset': offset,
        'limit': limit,
        'original_row_count': len(rows),
        'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'selected_profile_count': report['selected_profile_count'],
        'omitted_profile_count': report['omitted_profile_count'],
        'common_ancestor_ordinal': report['common_ancestor_ordinal'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private branch page exceeds byte budget')
    return result


def preview(index_path, index_pin, tree_pin, ordinals, *, confirmed=False, target=None):
    require(confirmed is True and matrix.pin(tree_pin),
            'Explicit local comparison and independent tree report pin required')
    index_path = Path(profile._path(str(index_path)))
    raw, index = reviewop._read(index_path, index_pin, tree.MAX_INDEX_BYTES)
    paths, pins = tree.validate_index(index, index_pin)
    protected = [index_path, *paths]
    if target is not None:
        protected.append(Path(profile._path(str(target))))
    operator._separate(protected)
    values, originals = [], []
    checked_paths = set()
    for path, pin in zip(paths, pins):
        original, value = profile._read_profile(path, pin)
        values.append(value)
        originals.append(original)
        for name, binding in value['bindings'].items():
            if profile.fields(value['stage'])[name].kind == 'path' and binding not in checked_paths:
                for private in protected:
                    operator._separate([Path(binding), private])
                checked_paths.add(binding)
    report = tree.project(values, pins, index_pin)
    require(report[tree.PIN] == tree_pin, 'Original exact private tree report changed')
    result = _project_verified(values, report, ordinals)
    for path, original in zip(paths, originals):
        reviewop._repeat(path, original, profile.MAX_BYTES)
    reviewop._repeat(index_path, raw, tree.MAX_INDEX_BYTES)
    return result


def retain(index_path, index_pin, tree_pin, ordinals, *, target, expected,
           verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit confirmation and independently recorded branch preview pin required')
    target = Path(profile._path(str(target)))
    report = preview(index_path, index_pin, tree_pin, ordinals, confirmed=True, target=target)
    require(report[PIN] == expected, 'Original exact private branch preview changed')
    raw = canonical(report)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return report


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--tree-sha256', required=True)
        p.add_argument('--profile-ordinal', action='append', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--comparison-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    args = (a.index, a.index_sha256, a.tree_sha256, a.profile_ordinal)
    try:
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private branch page disclosure required')
            report = preview(*args, confirmed=True)
            result = page(report, a.comparison_sha256, a.family, a.offset, a.limit)
            field = result[PAGE_PIN]
        elif a.operation == 'preview':
            result = preview(*args, confirmed=True)
            field = result[PIN]
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private branch comparison refused; inspect exact index, tree pin and explicit selection.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
