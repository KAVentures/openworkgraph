"""Audit an explicitly retained linear source-profile history.

A valid individual profile can contain an arbitrary syntactically valid
parent digest. Only replay of the explicit parent population establishes
an actual extension chain. This audit verifies profile bytes and the
unchanged inherited binding values; it never opens source artifacts,
selects an operation, executes the underlying workflow, or infers progress.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

INDEX = 'openworkgraph.delivery-advisory-manual-evidence-profile-history-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-profile-history.v1'
PIN = 'manual_evidence_profile_history_sha256'
PAGE = 'openworkgraph.delivery-advisory-manual-evidence-profile-history-page.v1'
PAGE_PIN = 'manual_evidence_profile_history_page_sha256'
MAX_PROFILES = len(profile.STAGES)
MAX_INDEX_BYTES = 128 * 1024
MAX_HISTORY_BYTES = 512 * 1024
KINDS = ('path', 'pin', 'positive_int', 'enum')
FALSE_FIELDS = (
    'source_artifacts_verified', 'source_paths_disclosed', 'source_values_disclosed',
    'operation_completion_verified', 'workflow_progress_inferred',
    'external_distribution_authorized', 'execution_authorized',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def index(entries):
    require(isinstance(entries, (tuple, list)) and 1 <= len(entries) <= MAX_PROFILES,
            'Explicit bounded ordered retained profile population required')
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
            'Independent exact bounded private profile history index required')
    paths, pins = [], []
    for ordinal, row in enumerate(value['profiles'], 1):
        matrix.exact(row, ('ordinal', 'profile_path', 'profile_bytes_sha256'))
        require(matrix.integer(row['ordinal'], 1, MAX_PROFILES) == ordinal
                and matrix.pin(row['profile_bytes_sha256']),
                'Exact ordered profile history roster required')
        paths.append(Path(profile._path(row['profile_path'])))
        pins.append(row['profile_bytes_sha256'])
    require(len(pins) == len(set(pins)), 'Duplicate exact retained profile digest refused')
    operator._separate(paths)
    return paths, pins


def _counts(fields):
    counts = Counter(field.kind for field in fields.values())
    require(set(counts) <= set(KINDS), 'Unsupported source binding kind')
    return {kind: counts[kind] for kind in KINDS}


def _row(ordinal, value, pin, before):
    after = profile.fields(value['stage'])
    new = {name: field for name, field in after.items() if name not in before}
    return {
        'profile_ordinal': ordinal, 'stage': value['stage'], 'profile_bytes_sha256': pin,
        'parent_profile_bytes_sha256': value['parent_profile_bytes_sha256'],
        'inherited_binding_count': len(before), 'new_binding_count': len(new),
        'total_binding_count': len(after), 'new_binding_kind_counts': _counts(new),
        'total_binding_kind_counts': _counts(after),
        'new_binding_flags': list(sorted(new)),
        'all_inherited_binding_values_preserved': True,
        'source_artifact_replay_performed': False,
        'operation_completion_verified': False,
    }


def project(values, pins, index_pin):
    """Prove exact retained root and every parent-child extension."""
    require(isinstance(values, (tuple, list)) and isinstance(pins, (tuple, list))
            and 1 <= len(values) == len(pins) <= MAX_PROFILES
            and all(matrix.pin(pin) for pin in pins) and len(set(pins)) == len(pins)
            and matrix.pin(index_pin),
            'Exact distinct ordered retained profile population and independent index pin required')
    rows = []
    before = {}
    previous = None
    stages = set()
    for ordinal, (value, pin) in enumerate(zip(values, pins), 1):
        value = profile.validate(value, pin)
        stage = value['stage']
        require(stage not in stages, 'Duplicate stage in a strict source-profile extension chain')
        stages.add(stage)
        if previous is None:
            require(value['parent_profile_bytes_sha256'] is None,
                    'Complete history must begin at an independently retained root profile')
        else:
            parent, parent_pin = previous
            require(value['parent_profile_bytes_sha256'] == parent_pin,
                    'Declared parent differs from immediately preceding retained profile')
            after = profile.fields(stage)
            require(set(before) < set(after) and all(before[name] == after[name] for name in before),
                    'Profile history must strictly extend unchanged existing source binding contract')
            additions = {name: value['bindings'][name] for name in after if name not in before}
            require(profile.extend(parent, parent_pin, stage, additions) == value,
                    'Retained child differs from exact immutable extension of its declared parent')
        rows.append(_row(ordinal, value, pin, before))
        before = profile.fields(stage)
        previous = value, pin
    leaf, leaf_pin = previous
    leaf_fields = profile.fields(leaf['stage'])
    extensions = []
    # These are compatible source contracts, not next operations or an
    # inferred workflow state. A skipped stage may be extended directly.
    for stage in profile.STAGES:
        target = profile.fields(stage)
        if set(leaf_fields) < set(target) and all(leaf_fields[name] == target[name] for name in leaf_fields):
            extra = {name: field for name, field in target.items() if name not in leaf_fields}
            extensions.append({
                'stage': stage, 'additional_binding_count': len(extra),
                'additional_binding_kind_counts': _counts(extra),
                'additional_binding_flags': sorted(extra),
                'operation_completion_required_or_verified': False,
            })
    result = {
        'format': FORMAT, 'private_profile_history_index_sha256': index_pin,
        'root_profile_sha256': pins[0], 'leaf_profile_sha256': leaf_pin,
        'root_stage': rows[0]['stage'], 'leaf_stage': rows[-1]['stage'],
        'retained_profile_count': len(rows), 'verified_extension_count': len(rows)-1,
        'root_binding_count': rows[0]['total_binding_count'],
        'leaf_binding_count': len(leaf_fields),
        'new_bindings_after_root_count': len(leaf_fields)-rows[0]['total_binding_count'],
        'compatible_strict_extension_count': len(extensions),
        'profiles': rows, 'compatible_strict_extensions': extensions,
        'root_without_parent_verified': True,
        'every_declared_parent_link_reproduced': True,
        'all_inherited_binding_values_preserved': True,
        'compatible_extensions_are_not_recommendations_or_completed_operations': True,
        'private_index_paths_not_copied': True,
        'profile_integrity_does_not_verify_underlying_evidence': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_HISTORY_BYTES, 'Private profile history report exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    body = dict(report)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and report['format'] == FORMAT and all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing private profile history report required')
    require(family in ('profiles', 'compatible_strict_extensions'),
            'Explicit profile history page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= MAX_PROFILES,
            'Exact bounded profile history roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, MAX_PROFILES)
    end = min(offset+limit, count)
    result = {
        'format': PAGE, 'profile_history_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end-offset, 'remaining_row_count': count-end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'retained_profile_count': report['retained_profile_count'],
        'verified_extension_count': report['verified_extension_count'],
        'leaf_binding_count': report['leaf_binding_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_HISTORY_BYTES, 'Private profile history page exceeds byte budget')
    return result


@replay.unchanged_sources
def _material(index_path, index_pin, extras=()):
    index_path = Path(profile._path(str(index_path)))
    raw, value = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    paths, pins = validate_index(value, index_pin)
    protected = [index_path, *paths, *[Path(profile._path(str(path))) for path in extras]]
    operator._separate(protected)
    values, originals = [], []
    for path, pin in zip(paths, pins):
        original, item = profile._read_profile(path, pin)
        values.append(item)
        originals.append(original)
        fields = profile.fields(item['stage'])
        for name, binding in item['bindings'].items():
            if fields[name].kind == 'path':
                for private in protected:
                    operator._separate([Path(binding), private])
    report = project(values, pins, index_pin)
    for path, original in zip(paths, originals):
        reviewop._repeat(path, original, profile.MAX_BYTES)
    reviewop._repeat(index_path, raw, MAX_INDEX_BYTES)
    return report


def preview(index_path, index_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local profile history inspection required')
    return _material(index_path, index_pin, [target] if target is not None else [])


def retain(index_path, index_pin, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private profile history preview required')
    target = Path(profile._path(str(target)))
    report = preview(index_path, index_pin, confirmed=True, target=target)
    require(report[PIN] == expected, 'Original exact private profile history preview changed')
    raw = canonical(report)
    if not verify:
        operator._save(target, raw, MAX_HISTORY_BYTES)
    reviewop._repeat(target, raw, MAX_HISTORY_BYTES)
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
            p.add_argument('--history-sha256', required=True)
            p.add_argument('--family', choices=('profiles', 'compatible_strict_extensions'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=MAX_PROFILES)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private profile history page disclosure required')
            report = preview(a.index, a.index_sha256, confirmed=True)
            result = page(report, a.history_sha256, a.family, a.offset, a.limit)
            field = result[PAGE_PIN]
        else:
            result = (preview(a.index, a.index_sha256, confirmed=True) if a.operation == 'preview'
                      else retain(a.index, a.index_sha256, target=a.output, expected=a.expected_sha256,
                                  verify=a.operation == 'verify', confirmed=True))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private profile history refused; inspect exact index, parent links and immutable binding values.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
