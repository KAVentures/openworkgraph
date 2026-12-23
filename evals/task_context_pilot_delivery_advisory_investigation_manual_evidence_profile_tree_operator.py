"""Verify a supplied branched tree of private source binding profiles.

Unlike the linear history, sibling profiles may have the same stage
with different independently supplied bindings (for example different
raw response imports), or different strict extension contracts. One
explicitly retained root and every parent must be present in topological
order. No discovery, source artifact access, operation or merging.
"""
from collections import Counter
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_history_operator as history
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

INDEX = 'openworkgraph.delivery-advisory-manual-evidence-profile-tree-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-profile-tree.v1'
PIN = 'manual_evidence_profile_tree_sha256'
PAGE = 'openworkgraph.delivery-advisory-manual-evidence-profile-tree-page.v1'
PAGE_PIN = 'manual_evidence_profile_tree_page_sha256'
MAX_PROFILES = 64
MAX_INDEX_BYTES = 512 * 1024
MAX_BYTES = 2 * 1024 * 1024
FAMILIES = ('profiles', 'leaves', 'branch_points', 'stage_counts')
FALSE_FIELDS = (*history.FALSE_FIELDS, 'unsupplied_descendants_ruled_out',
                'sibling_binding_values_combined', 'preferred_branch_selected',
                'independent_model_generation_verified', 'profile_tree_is_workflow_completion')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def index(entries):
    require(isinstance(entries, (tuple, list)) and 1 <= len(entries) <= MAX_PROFILES,
            'Explicit bounded topologically ordered profile tree required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 2,
                'Exact private profile path and independent digest required')
        path, pin = entry
        require(matrix.pin(pin), 'Independent exact retained profile digest required')
        rows.append({'ordinal': ordinal, 'profile_path': profile._path(str(path)),
                     'profile_bytes_sha256': pin})
    value = {'format': INDEX, 'profiles': rows}
    validate_index(value, digest(value))
    return value


def validate_index(value, expected):
    matrix.exact(value, ('format', 'profiles'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == INDEX
            and isinstance(value['profiles'], list) and 1 <= len(value['profiles']) <= MAX_PROFILES
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Independent exact bounded private profile tree index required')
    paths, pins = [], []
    for ordinal, row in enumerate(value['profiles'], 1):
        matrix.exact(row, ('ordinal', 'profile_path', 'profile_bytes_sha256'))
        require(matrix.integer(row['ordinal'], 1, MAX_PROFILES) == ordinal
                and matrix.pin(row['profile_bytes_sha256']),
                'Exact ordered profile tree roster required')
        paths.append(Path(profile._path(row['profile_path'])))
        pins.append(row['profile_bytes_sha256'])
    require(len(pins) == len(set(pins)), 'Duplicate exact retained profile digest refused')
    operator._separate(paths)
    return paths, pins


def _identity_set(value):
    """Private equality only; neither values nor per-binding digests emitted."""
    return {(name, type(binding), binding) for name, binding in value['bindings'].items()}


def _contracts(fields, contracts):
    extensions = []
    for stage, target in contracts.items():
        if set(fields) < set(target) and all(fields[name] == target[name] for name in fields):
            extra = {name: field for name, field in target.items() if name not in fields}
            extensions.append({
                'stage': stage, 'additional_binding_count': len(extra),
                'additional_binding_kind_counts': history._counts(extra),
                'operation_completion_required_or_verified': False,
            })
    return extensions


def project(values, pins, index_pin):
    require(isinstance(values, (tuple, list)) and isinstance(pins, (tuple, list))
            and 1 <= len(values) == len(pins) <= MAX_PROFILES
            and all(matrix.pin(pin) for pin in pins) and len(set(pins)) == len(pins)
            and matrix.pin(index_pin),
            'Exact distinct topologically ordered retained profile population required')
    contracts = {stage: profile.fields(stage) for stage in profile.STAGES}
    nodes, rows, children, ancestry = {}, [], {}, {}
    root = pins[0]
    unique_bindings = set()
    stage_counts = Counter()
    for ordinal, (value, pin) in enumerate(zip(values, pins), 1):
        value = profile.validate(value, pin)
        stage = value['stage']
        parent_pin = value['parent_profile_bytes_sha256']
        before = {}
        if ordinal == 1:
            require(parent_pin is None, 'Complete supplied profile tree must begin with a root')
            lineage = [pin]
        else:
            require(parent_pin in nodes, 'Every nonroot profile must name an earlier exact retained parent')
            parent = nodes[parent_pin]
            before, after = contracts[parent['stage']], contracts[stage]
            require(set(before) < set(after) and all(before[name] == after[name] for name in before),
                    'Every tree edge must strictly extend unchanged source contract')
            additions = {name: value['bindings'][name] for name in after if name not in before}
            require(profile.extend(parent, parent_pin, stage, additions) == value,
                    'Exact retained child differs from immutable extension of declared parent')
            lineage = [*ancestry[parent_pin], pin]
            require(len(lineage) <= len(contracts),
                    'Strict profile extension depth exceeds known stage population')
            children[parent_pin].append(pin)
        nodes[pin] = value
        ancestry[pin] = lineage
        children[pin] = []
        stage_counts[stage] += 1
        unique_bindings.update(_identity_set(value))
        row = history._row(ordinal, value, pin, before)
        row.update({
            'parent_profile_ordinal': pins.index(parent_pin)+1 if parent_pin is not None else None,
            'depth_from_root': len(lineage)-1,
        })
        rows.append(row)
    by_pin = {row['profile_bytes_sha256']: row for row in rows}
    for pin, row in by_pin.items():
        row['supplied_child_count'] = len(children[pin])
        row['is_leaf_in_supplied_tree'] = not children[pin]
    leaves = []
    for pin in pins:
        if children[pin]:
            continue
        row = by_pin[pin]
        lineage = ancestry[pin]
        extensions = _contracts(contracts[row['stage']], contracts)
        leaves.append({
            'profile_ordinal': row['profile_ordinal'], 'stage': row['stage'],
            'profile_bytes_sha256': pin, 'depth_from_root': len(lineage)-1,
            'ancestor_profile_ordinals': [by_pin[parent]['profile_ordinal'] for parent in lineage[:-1]],
            'total_binding_count': row['total_binding_count'],
            'compatible_strict_extension_count': len(extensions),
            'compatible_strict_extensions': extensions,
            'other_unsupplied_descendants_ruled_out': False,
        })
    branches = []
    for pin in pins:
        child_pins = children[pin]
        if len(child_pins) < 2:
            continue
        parent = nodes[pin]
        parent_ids = _identity_set(parent)
        child_ids = [_identity_set(nodes[child]) for child in child_pins]
        require(all(parent_ids <= identities for identities in child_ids),
                'Exact sibling parent binding population differs')
        common = set.intersection(*child_ids)
        union = set.union(*child_ids)
        # Shared exact values are descriptive equality, not proof that
        # artifacts are shared or evidence can be combined.
        branches.append({
            'parent_profile_ordinal': by_pin[pin]['profile_ordinal'],
            'parent_profile_sha256': pin, 'parent_stage': parent['stage'],
            'supplied_child_count': len(child_pins),
            'child_profile_ordinals': [by_pin[child]['profile_ordinal'] for child in child_pins],
            'child_stages': [nodes[child]['stage'] for child in child_pins],
            'parent_binding_count': len(parent_ids),
            'shared_exact_binding_identity_count_across_children': len(common),
            'shared_new_binding_identity_count_across_children': len(common-parent_ids),
            'distinct_child_binding_identity_count': len(union),
            'child_binding_membership_count': sum(map(len, child_ids)),
            'sibling_values_or_operations_combined': False,
        })
    memberships = sum(row['total_binding_count'] for row in rows)
    stage_rows = [{
        'stage': stage, 'supplied_profile_count': stage_counts[stage],
        'profile_ordinals': [row['profile_ordinal'] for row in rows if row['stage'] == stage],
    } for stage in contracts if stage_counts[stage]]
    result = {
        'format': FORMAT, 'private_profile_tree_index_sha256': index_pin,
        'root_profile_sha256': root, 'root_stage': nodes[root]['stage'],
        'supplied_profile_count': len(rows), 'verified_extension_count': len(rows)-1,
        'supplied_leaf_count': len(leaves), 'supplied_branch_point_count': len(branches),
        'distinct_supplied_stage_count': len(stage_rows),
        'maximum_depth_from_root': max(row['depth_from_root'] for row in rows),
        'root_binding_count': len(nodes[root]['bindings']),
        'distinct_exact_binding_identity_count': len(unique_bindings),
        'binding_membership_count': memberships,
        'repeated_binding_membership_count': memberships-len(unique_bindings),
        'profiles': rows, 'leaves': leaves, 'branch_points': branches, 'stage_counts': stage_rows,
        'single_root_verified': True, 'every_supplied_parent_edge_reproduced': True,
        'all_inherited_binding_values_preserved': True,
        'supplied_topological_order_preserved': True,
        'same_stage_siblings_retained_separately': True,
        'compatible_extensions_are_not_recommendations_or_completed_operations': True,
        'exact_binding_equality_not_artifact_or_source_truth': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private profile tree report exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    body = dict(report)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and report['format'] == FORMAT and all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing private profile tree required')
    require(family in FAMILIES, 'Explicit profile tree page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= MAX_PROFILES, 'Exact bounded profile tree roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, MAX_PROFILES)
    end = min(offset+limit, count)
    result = {
        'format': PAGE, 'profile_tree_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end-offset, 'remaining_row_count': count-end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'supplied_profile_count': report['supplied_profile_count'],
        'verified_extension_count': report['verified_extension_count'],
        'supplied_leaf_count': report['supplied_leaf_count'],
        'supplied_branch_point_count': report['supplied_branch_point_count'],
        'distinct_exact_binding_identity_count': report['distinct_exact_binding_identity_count'],
        'binding_membership_count': report['binding_membership_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private profile tree page exceeds byte budget')
    return result


@replay.unchanged_sources
def _material(index_path, index_pin, extras=()):
    index_path = Path(profile._path(str(index_path)))
    raw, value = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    paths, pins = validate_index(value, index_pin)
    protected = [index_path, *paths, *[Path(profile._path(str(path))) for path in extras]]
    operator._separate(protected)
    values, originals = [], []
    checked_paths = set()
    for path, pin in zip(paths, pins):
        original, item = profile._read_profile(path, pin)
        values.append(item)
        originals.append(original)
        fields = profile.fields(item['stage'])
        for name, binding in item['bindings'].items():
            if fields[name].kind == 'path' and binding not in checked_paths:
                for private in protected:
                    operator._separate([Path(binding), private])
                checked_paths.add(binding)
    report = project(values, pins, index_pin)
    for path, original in zip(paths, originals):
        reviewop._repeat(path, original, profile.MAX_BYTES)
    reviewop._repeat(index_path, raw, MAX_INDEX_BYTES)
    return report


def preview(index_path, index_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local profile tree inspection required')
    return _material(index_path, index_pin, [target] if target is not None else [])


def retain(index_path, index_pin, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private profile tree preview required')
    target = Path(profile._path(str(target)))
    report = preview(index_path, index_pin, confirmed=True, target=target)
    require(report[PIN] == expected, 'Original exact private profile tree preview changed')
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
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--tree-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private profile tree page disclosure required')
            report = preview(a.index, a.index_sha256, confirmed=True)
            result = page(report, a.tree_sha256, a.family, a.offset, a.limit)
            field = result[PAGE_PIN]
        else:
            result = (preview(a.index, a.index_sha256, confirmed=True) if a.operation == 'preview'
                      else retain(a.index, a.index_sha256, target=a.output, expected=a.expected_sha256,
                                  verify=a.operation == 'verify', confirmed=True))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private profile tree refused; inspect exact index, parent edges and inherited values.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
