"""Author pilot declarations from explicit private JSON, with no hidden defaults.

Templates are intentionally incomplete until an operator fills in every
required field. In particular, unanswered attempt slots are not interpreted
as absent, and no default threshold, price, selected trial or reviewer is
invented. The output is canonical and binds independently supplied sources.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as trialop
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_query_operator as trial_query
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator as agreeop
from . import task_context_pilot_delivery_advisory_investigation_pilot_review_manifest_operator as preflight
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_adjudication as review
from . import task_context_pilot_delivery_advisory_trial_policy as policy
from . import task_context_pilot_delivery_advisory_trial_economics as economics

KINDS = ('source-index', 'attempt-index', 'selection', 'reviewer-index', 'criteria', 'tariff-roster')
MAX_DEFINITION_BYTES = 512 * 1024
MAX_TEMPLATE_BYTES = 512 * 1024
LIMITS = {'source-index': trialop.MAX_INDEX_BYTES, 'attempt-index': trialop.MAX_INDEX_BYTES,
          'selection': review.MAX_SELECTION_BYTES, 'reviewer-index': agreeop.MAX_INDEX_BYTES,
          'criteria': policy.MAX_SPEC_BYTES, 'tariff-roster': economics.MAX_SPEC_BYTES}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _pair(path, pin, required):
    require((path is None) == (pin is None) and (not required or path is not None),
            'Complete explicit authoring source binding required')
    if path is None:
        return None
    require(matrix.pin(pin), 'Independent exact authoring source digest required')
    path = Path(path)
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
            'Canonical private authoring source path required')
    return path, pin


def _context(kind, spec_path=None, spec_pin=None, report_path=None, report_pin=None,
             preparation_root=None, preparation_pin=None):
    require(kind in KINDS, 'Supported fixed authoring kind required')
    needs_spec = kind in ('attempt-index', 'selection', 'criteria', 'tariff-roster')
    spec = _pair(spec_path, spec_pin, needs_spec)
    report = _pair(report_path, report_pin, kind == 'selection')
    preparation = _pair(preparation_root, preparation_pin, kind == 'reviewer-index')
    require((spec is not None) == needs_spec and (report is not None) == (kind == 'selection')
            and (preparation is not None) == (kind == 'reviewer-index'),
            'Unexpected authoring source role')
    paths = [pair[0] for pair in (spec, report, preparation) if pair is not None]
    operator._separate(paths)
    if report is not None:
        spec_raw, specification, report_raw, trial_report = trial_query._report(*spec, *report)
        return {'spec': specification, 'spec_pin': spec[1], 'report': trial_report, 'report_pin': report[1],
                'paths': paths, 'observed': (spec_raw, report_raw)}
    if spec is not None:
        raw, value = operator._canonical_file(*spec, matrix.MAX_SPEC_BYTES)
        matrix.validate(value, spec[1])
        return {'spec': value, 'spec_pin': spec[1], 'paths': paths, 'observed': (raw,)}
    if preparation is not None:
        value, raw = preflight._preparation(*preparation)
        return {'preparation_pin': preparation[1], 'preparation': value, 'paths': paths, 'observed': raw}
    return {'paths': [], 'observed': ()}


def _source_template():
    return {'format': trialop.SOURCE, 'declared_study_id': None, 'replicates': None,
            'cases': [{'case_id': None, 'scope': {'path': None, 'sha256': None},
                       'exchange': {'path': None, 'sha256': None}}],
            'arms': [{'arm_id': None, 'endpoint': None, 'model': None, 'max_completion_tokens': None}]}


def _attempt_template(context):
    return {'format': trialop.ATTEMPTS, 'frozen_specification_sha256': context['spec_pin'],
            'trials': [{'trial_id': slot['trial_id'], 'attempt': {'unanswered': True}}
                       for slot in matrix.trials(context['spec'], context['spec_pin'])]}


def _selection_template(context):
    return {'format': review.SELECTION, 'frozen_specification_sha256': context['spec_pin'],
            'trial_report_sha256': context['report_pin'], 'selected_trial_ids': [],
            'private_shuffle_seed': None, 'max_bytes': None}


def _reviewer_template(context):
    return {'format': agreeop.INDEX, 'preparation_sha256': context['preparation_pin'],
            'declarations': [{'path': None, 'sha256': None}, {'path': None, 'sha256': None}]}


def _criteria_template(context):
    return {'format': policy.SPEC, 'frozen_specification_sha256': context['spec_pin'], 'declared_policy_id': None,
            'arm_criteria': [policy.criteria(arm['arm_id'], minimum_completion_bps=None,
                             minimum_timely_completion_bps=None, maximum_elapsed_ms=None,
                             minimum_usage_coverage_bps=None,
                             minimum_favorable_bps=dict.fromkeys(review.DIMENSIONS),
                             maximum_original_adverse_bps=dict.fromkeys(review.DIMENSIONS))
                             for arm in context['spec']['arms']]}


def _tariff_template(context):
    rows = []
    for arm in context['spec']['arms']:
        tariff = {'format': metrics.TARIFF, 'endpoint': arm['endpoint'], 'model': arm['model'],
                  'currency': None, 'declared_rate_date': None,
                  'input_microunits_per_million_tokens': None, 'output_microunits_per_million_tokens': None,
                  'basis': 'flat_declared_token_rates_only'}
        rows.append({'arm_id': arm['arm_id'], 'tariff': tariff})
    # This editable definition deliberately omits computed tariff byte digests.
    # The author operation derives them from the exact declared tariff values.
    return {'format': economics.SPEC, 'frozen_specification_sha256': context['spec_pin'],
            'declared_scenario_id': None, 'arm_tariffs': rows}


TEMPLATES = {'source-index': lambda _: _source_template(), 'attempt-index': _attempt_template,
             'selection': _selection_template, 'reviewer-index': _reviewer_template,
             'criteria': _criteria_template, 'tariff-roster': _tariff_template}


def _guidance(kind, context):
    if kind == 'attempt-index':
        return {'frozen_slots': matrix.trials(context['spec'], context['spec_pin']),
                'unanswered_slots_are_not_absence': True,
                'explicit_absence_value': None,
                'present_attempt_fields': ['request', 'approval', 'result_root', 'client_result_sha256']}
    if kind == 'selection':
        eligible = [row['trial_id'] for row in context['report']['trials'] if row['state'] == 'complete_pinned']
        return {'eligible_pinned_trial_ids': eligible, 'selected_automatically': False,
                'maximum_selected_trials': review.MAX_SELECTION, 'maximum_packet_bytes': review.MAX_PACKET_BYTES}
    if kind == 'criteria':
        return {'threshold_unit': 'integer_basis_points', 'threshold_min': 0, 'threshold_max': 10000,
                'elapsed_unit': 'integer_milliseconds', 'thresholds_selected_automatically': False}
    if kind == 'tariff-roster':
        return {'rate_unit': 'integer_currency_microunits_per_million_tokens',
                'common_currency_required': True, 'prices_selected_automatically': False}
    if kind == 'reviewer-index':
        return {'minimum_declared_reviewers': 2, 'maximum_declared_reviewers': 8,
                'reviewer_identity_independently_verified': False}
    return {'maximum_cases': matrix.MAX_CASES, 'maximum_arms': matrix.MAX_ARMS,
            'maximum_replicates': matrix.MAX_REPLICATES, 'maximum_trials': matrix.MAX_TRIALS,
            'provider_selected_automatically': False}


def template(kind, *source_args, confirmed=False):
    require(confirmed is True, 'Explicit private pilot authoring template required')
    context = _context(kind, *source_args)
    value = TEMPLATES[kind](context)
    require(_context(kind, *source_args) == context, 'Original authoring context changed')
    require(len(canonical(value)) <= MAX_TEMPLATE_BYTES, 'Editable authoring template exceeds byte budget')
    return {'kind': kind, 'editable_definition': value, 'definition_bytes_sha256': digest(value),
            'guidance': _guidance(kind, context), 'complete_declaration': False,
            'execution_authorized': False, 'external_distribution_authorized': False}


def export_template(kind, source_args, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private editable template preview required')
    context = _context(kind, *source_args)
    operator._separate([Path(target), *context['paths']])
    result = template(kind, *source_args, confirmed=True)
    require(result['definition_bytes_sha256'] == expected, 'Original authoring template preview changed')
    operator._save(target, canonical(result['editable_definition']), MAX_TEMPLATE_BYTES)
    return expected


def _definition(path, expected):
    require(matrix.pin(expected), 'Explicit edited definition byte digest required')
    raw = batch._private_bytes(path, MAX_DEFINITION_BYTES)
    require(sha256(raw).hexdigest() == expected, 'Edited definition bytes changed')
    value = client.decode(raw, MAX_DEFINITION_BYTES)
    require(isinstance(value, dict), 'Explicit edited definition object required')
    return raw, value


def _compile(kind, value, context, protected):
    value = deepcopy(value)
    if kind == 'source-index':
        inventory = trialop._source(value)
        operator._separate([*inventory, *protected])
    elif kind == 'attempt-index':
        inventory = {}
        trialop._attempts(value, context['spec'], context['spec_pin'], inventory)
        operator._separate([*inventory, *protected])
    elif kind == 'selection':
        review.validate_selection(value, digest(value))
        require(value['frozen_specification_sha256'] == context['spec_pin']
                and value['trial_report_sha256'] == context['report_pin'],
                'Edited selection does not bind exact original trial report')
        eligible = {row['trial_id'] for row in context['report']['trials'] if row['state'] == 'complete_pinned'}
        require(set(value['selected_trial_ids']) <= eligible,
                'Only explicit independently pinned completed trials may be selected')
    elif kind == 'reviewer-index':
        paths = agreeop._index(value, context['preparation_pin'])
        operator._separate([*paths, *protected])
    elif kind == 'criteria':
        policy.validate(context['spec'], context['spec_pin'], value, digest(value))
    elif kind == 'tariff-roster':
        matrix.exact(value, ('format', 'frozen_specification_sha256', 'declared_scenario_id', 'arm_tariffs'))
        require(value['format'] == economics.SPEC and value['frozen_specification_sha256'] == context['spec_pin'],
                'Edited tariff roster does not bind exact original frozen study')
        rows = value['arm_tariffs']
        require(isinstance(rows, list) and len(rows) == len(context['spec']['arms']),
                'Explicit tariff for every frozen arm required')
        for row in rows:
            matrix.exact(row, ('arm_id', 'tariff'))
            row['tariff_bytes_sha256'] = digest(row['tariff'])
        economics.validate(context['spec'], context['spec_pin'], value, digest(value))
    else:
        raise ValueError('Unsupported authoring kind')
    require(len(canonical(value)) <= LIMITS[kind], 'Canonical declaration exceeds fixed byte budget')
    return value


def _values(kind, source_args, definition, definition_pin, target=None):
    context = _context(kind, *source_args)
    raw, edited = _definition(definition, definition_pin)
    protected = [Path(definition), *context['paths'], *((Path(target),) if target is not None else ())]
    operator._separate(protected)
    value = _compile(kind, edited, context, protected)
    require(_context(kind, *source_args) == context and _definition(definition, definition_pin)[0] == raw,
            'Original authoring source or edited definition changed')
    return {'kind': kind, 'definition_bytes_sha256': definition_pin, 'declaration': value,
            'declaration_bytes_sha256': digest(value), 'complete_declaration': True,
            'original_transitive_sources_reproduced': False, 'execution_authorized': False,
            'external_distribution_authorized': False}


def preview(kind, source_args, definition, definition_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private pilot declaration authoring required')
    return _values(kind, source_args, definition, definition_pin)


def export(kind, source_args, definition, definition_pin, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private declaration preview required')
    result = _values(kind, source_args, definition, definition_pin, target)
    require(result['declaration_bytes_sha256'] == expected, 'Original pilot declaration preview changed')
    operator._save(target, canonical(result['declaration']), LIMITS[kind])
    return result


def verify(kind, source_args, definition, definition_pin, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained declaration digest required')
    result = _values(kind, source_args, definition, definition_pin, target)
    require(result['declaration_bytes_sha256'] == expected
            and batch._private_bytes(target, LIMITS[kind]) == canonical(result['declaration']),
            'Retained authored declaration differs from exact edited definition')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('template', 'export-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--kind', required=True, choices=KINDS)
        for flag in ('specification', 'trial-report', 'preparation-root'):
            p.add_argument('--' + flag, type=Path)
            p.add_argument('--' + flag + '-sha256')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('preview', 'export', 'verify'):
            p.add_argument('--definition', type=Path, required=True)
            p.add_argument('--definition-sha256', required=True)
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    sources = (a.specification, a.specification_sha256, a.trial_report, a.trial_report_sha256,
               a.preparation_root, a.preparation_root_sha256)
    try:
        if a.operation == 'template':
            result = template(a.kind, *sources, confirmed=True)
            pin = result['definition_bytes_sha256']
        elif a.operation == 'export-template':
            pin = export_template(a.kind, sources, a.output, a.expected_sha256, confirmed=True)
            result = {'definition_bytes_sha256': pin}
        else:
            args = (a.kind, sources, a.definition, a.definition_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.output, a.expected_sha256, confirmed=True)
            pin = result['declaration_bytes_sha256']
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Pilot declaration authoring refused; inspect exact source and edited definition.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
