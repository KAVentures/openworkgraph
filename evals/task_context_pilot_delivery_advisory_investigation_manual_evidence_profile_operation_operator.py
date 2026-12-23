"""Author and validate one explicit local operation's fresh controls.

A reusable source profile never stores an operation or authorization.
A separate short-lived input may name one operation and its typed fresh
arguments. It contains no confirmation or disclosure permission. The
operator independently selects the operation again, records a preflight
digest, and provides fresh confirmation before calling the existing
source-bound dispatcher. Preflight does not read underlying evidence.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

WORKSHEET = 'openworkgraph.delivery-advisory-profile-operation-worksheet.v1'
WORKSHEET_PIN = 'profile_operation_worksheet_sha256'
INPUT = 'openworkgraph.delivery-advisory-profile-operation-controls.v1'
FORMAT = 'openworkgraph.delivery-advisory-profile-operation-preflight.v1'
PIN = 'profile_operation_preflight_sha256'
MAX_BYTES = 512 * 1024
FALSE_FIELDS = (
    'source_artifacts_verified', 'operation_executed', 'operation_completion_verified',
    'local_confirmation_stored', 'disclosure_permission_stored', 'execution_authorized',
    'source_values_in_report', 'fresh_values_in_report',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def worksheet(value, expected, operation):
    value = profile.validate(value, expected)
    stage = value['stage']
    require(type(operation) is str and operation in profile.STAGES[stage].operations,
            'Explicit fixed local operation required')
    spec = profile.schema(stage)['operations'][operation]
    names = (*spec['required_fresh_flags'], *spec['optional_fresh_flags'])
    fields = []
    for name in names:
        field = profile.FRESH_FIELDS[name]
        choices = (profile.PAGE_FAMILIES.get(stage, ()) if name == '--family'
                   else field.choices)
        fields.append({'flag': name, 'kind': field.kind, 'choices': list(choices),
                       'required': name in spec['required_fresh_flags'], 'value': None})
    result = {
        'format': WORKSHEET, 'profile_bytes_sha256': expected, 'stage': stage,
        'local_operation': operation, 'source_binding_count': len(value['bindings']),
        'fresh_fields': fields, 'required_fresh_field_count': len(spec['required_fresh_flags']),
        'optional_fresh_field_count': len(spec['optional_fresh_flags']),
        'private_json_opt_in_allowed': spec['private_json_opt_in_allowed'],
        'explicit_private_json_required_at_invocation': profile.requires_private_json(stage, operation),
        'maximum_input_bytes': MAX_BYTES, 'maximum_path_characters': profile.MAX_PATH_CHARS,
        'maximum_byte_limit': profile.MAX_LIMIT, 'controls_input_format': INPUT,
        'fresh_local_confirmation_required_at_invocation': True,
        'independent_operation_reselection_required_at_invocation': True,
        'preflight_is_not_source_verification': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[WORKSHEET_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private operation worksheet exceeds byte budget')
    return result


def controls(value, expected, operation, fresh):
    blank = worksheet(value, expected, operation)
    require(isinstance(fresh, dict), 'Explicit typed fresh controls required')
    # This call only constructs an argv in memory and checks the existing
    # source contract. The disclosure flag satisfies shape validation for
    # read-only page/roster operations; it is not persisted or exercised.
    profile.invocation(value, expected, operation, fresh, confirmed=True,
                       show_private_json=blank['explicit_private_json_required_at_invocation'])
    checked = {name: profile._scalar(profile.FRESH_FIELDS[name], scalar)
               for name, scalar in fresh.items()}
    result = {
        'format': INPUT, 'profile_bytes_sha256': expected, 'stage': value['stage'],
        'local_operation': operation, 'worksheet_sha256': blank[WORKSHEET_PIN],
        'fresh': checked,
    }
    require(len(canonical(result)) <= MAX_BYTES, 'Private operation controls exceed byte budget')
    return result


def validate_controls(value, expected, operation, supplied, supplied_pin):
    matrix.exact(supplied, ('format', 'profile_bytes_sha256', 'stage', 'local_operation',
                            'worksheet_sha256', 'fresh'))
    require(matrix.pin(supplied_pin) and digest(supplied) == supplied_pin
            and supplied['format'] == INPUT,
            'Independent exact private operation controls required')
    require(controls(value, expected, operation, supplied['fresh']) == supplied,
            'Exact private controls differ from current profile operation contract')
    return supplied['fresh']


def project(value, expected, operation, supplied, supplied_pin):
    fresh = validate_controls(value, expected, operation, supplied, supplied_pin)
    blank = worksheet(value, expected, operation)
    required = {row['flag'] for row in blank['fresh_fields'] if row['required']}
    optional = {row['flag'] for row in blank['fresh_fields'] if not row['required']}
    result = {
        'format': FORMAT, 'profile_bytes_sha256': expected, 'stage': value['stage'],
        'local_operation': operation, 'worksheet_sha256': blank[WORKSHEET_PIN],
        'private_controls_bytes_sha256': supplied_pin,
        'source_binding_count': len(value['bindings']),
        'required_fresh_field_count': len(required), 'supplied_required_field_count': len(required & set(fresh)),
        'optional_fresh_field_count': len(optional), 'supplied_optional_field_count': len(optional & set(fresh)),
        'omitted_optional_field_count': len(optional-set(fresh)),
        'supplied_fresh_flags': sorted(fresh),
        'private_json_opt_in_allowed': blank['private_json_opt_in_allowed'],
        'explicit_private_json_required_at_invocation': blank['explicit_private_json_required_at_invocation'],
        'fresh_local_confirmation_required_at_invocation': True,
        'independent_operation_reselection_required_at_invocation': True,
        'exact_profile_and_fresh_control_contract_validated': True,
        'underlying_operator_validation_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private operation preflight exceeds byte budget')
    return result


def _separate_sources(value, protected, fresh=None):
    fields = profile.fields(value['stage'])
    source_paths = [Path(binding) for name, binding in value['bindings'].items() if fields[name].kind == 'path']
    fresh_paths = [Path(binding) for name, binding in (fresh or {}).items()
                   if profile.FRESH_FIELDS[name].kind == 'path']
    # Underlying paths may intentionally refer to the same source
    # population. Only the new control/report artifacts must be disjoint;
    # all other relationships remain the original operator's responsibility.
    for private in protected:
        for path in [*source_paths, *fresh_paths]:
            operator._separate([private, path])


@replay.unchanged_sources
def _material(path, expected, operation, input_path, input_pin, extras=()):
    path = Path(profile._path(str(path)))
    input_path = Path(profile._path(str(input_path)))
    protected = [path, input_path, *[Path(profile._path(str(item))) for item in extras]]
    operator._separate(protected)
    profile_raw, value = profile._read_profile(path, expected)
    raw, supplied = reviewop._read(input_path, input_pin, MAX_BYTES)
    fresh = validate_controls(value, expected, operation, supplied, input_pin)
    _separate_sources(value, protected, fresh)
    report = project(value, expected, operation, supplied, input_pin)
    reviewop._repeat(path, profile_raw, profile.MAX_BYTES)
    reviewop._repeat(input_path, raw, MAX_BYTES)
    return report, fresh, (path, profile_raw, input_path, raw)


def preview(*args, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local operation preflight required')
    return _material(*args, extras=[target] if target is not None else [])[0]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact preflight preview required')
    target = Path(profile._path(str(target)))
    report = preview(*args, confirmed=True, target=target)
    require(report[PIN] == expected, 'Original exact operation preflight changed')
    raw = canonical(report)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return report


def run(path, expected, operation, input_path, input_pin, preflight_pin, *,
        confirmed=False, show_private_json=False):
    require(confirmed is True and matrix.pin(preflight_pin),
            'Fresh explicit local confirmation and independent exact preflight pin required')
    report, fresh, retained = _material(path, expected, operation, input_path, input_pin)
    require(report[PIN] == preflight_pin, 'Original exact operation preflight changed')
    require(type(show_private_json) is bool
            and (not show_private_json or report['private_json_opt_in_allowed'])
            and (show_private_json or not report['explicit_private_json_required_at_invocation']),
            'Fresh explicit private JSON disclosure must match original operation policy')
    p, p_raw, i, i_raw = retained
    reviewop._repeat(p, p_raw, profile.MAX_BYTES)
    reviewop._repeat(i, i_raw, MAX_BYTES)
    try:
        # Exactly one explicit local operation; no shell, provider,
        # automatic progression, retries or stored authorization.
        return profile.run(p, expected, operation, fresh, confirmed=True,
                           show_private_json=show_private_json)
    finally:
        reviewop._repeat(p, p_raw, profile.MAX_BYTES)
        reviewop._repeat(i, i_raw, MAX_BYTES)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'run'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--profile', type=Path, required=True)
        p.add_argument('--profile-sha256', required=True)
        p.add_argument('--local-operation', required=True)
        p.add_argument('--controls', type=Path, required=True)
        p.add_argument('--controls-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'run':
            p.add_argument('--preflight-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.profile, a.profile_sha256, a.local_operation, a.controls, a.controls_sha256)
        if a.operation == 'run':
            return run(*args, a.preflight_sha256, confirmed=True, show_private_json=a.show_private_json)
        report = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(report).decode('ascii') if a.show_private_json else report[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private operation controls refused; inspect exact profile, operation and input bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
