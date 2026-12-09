"""Operate exact matched-control protocols against verified frozen outcome cohorts.

The private cohort source index and all original retained outcomes are
recomputed before any comparison. No provider, deployment, random
assignment or actual measurement is initiated by this command.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_cohort_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_matched_control as control
from . import task_context_pilot_workspace_review as output

require = ab.require
canonical = control.canonical


def _protocol(spec_path, spec_pin, control_group, intervention_group, pairs, minimum,
              require_intervention, target=None):
    if target is not None:
        output.disjoint_outputs([target], [spec_path])
    raw, spec = operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)
    result = control.protocol(spec, spec_pin, control_group, intervention_group, pairs,
                              minimum_incremental_improvement=minimum,
                              require_intervention_criterion_met=require_intervention)
    require(operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)[0] == raw,
            'Frozen cohort roster changed during protocol authoring')
    return result


def preview_protocol(spec_path, spec_pin, control_group, intervention_group, pairs,
                     minimum=0, require_intervention=True, *, confirmed=False):
    require(confirmed is True, 'Explicit private matched-control protocol authoring required')
    result = _protocol(spec_path, spec_pin, control_group, intervention_group, pairs,
                       minimum, require_intervention)
    return {'protocol': result, 'protocol_bytes_sha256': collector.sha(canonical(result)),
            'protocol_creation_time_independently_verified': False,
            'execution_authorized': False}


def export_protocol(spec_path, spec_pin, control_group, intervention_group, pairs,
                    minimum, require_intervention, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent matched-control preview required')
    result = _protocol(spec_path, spec_pin, control_group, intervention_group, pairs,
                       minimum, require_intervention, Path(target))
    raw = canonical(result)
    require(collector.sha(raw) == expected, 'Original matched-control protocol preview changed')
    operator._save(target, raw, control.MAX_PROTOCOL_BYTES)
    return expected


def _values(cohort_args, cohort_path, cohort_pin, protocol_path, protocol_pin, target=None):
    require(len(cohort_args) == 5 and ab.pin(cohort_pin),
            'Exact retained cohort source and independent report pin required')
    bases, spec_path, spec_pin, index_path, index_pin = cohort_args
    protected = [Path(spec_path), Path(index_path), Path(cohort_path), Path(protocol_path)]
    if target is not None:
        protected.append(Path(target))
    operator._separate(protected)
    spec_raw, spec, index_raw, index, _ = retained._load(spec_path, spec_pin, index_path, index_pin)
    inventory = retained._index(spec, spec_pin, index)
    output.disjoint_outputs(protected, inventory)
    raw, value = operator._canonical_file(protocol_path, protocol_pin, control.MAX_PROTOCOL_BYTES)
    control.validate(spec, spec_pin, value)
    rows = index['cases']
    retained._base_scope(bases, spec, rows)
    # Every comparison output and retained report path is checked against
    # every original history, including nested raw evidence artifacts.
    candidates = protected
    sources, count = retained._retained(bases, spec, rows, candidates)
    original = cohort.project(spec, spec_pin, sources)
    require(original[cohort.PIN] == cohort_pin
            and batch._private_bytes(cohort_path, cohort.MAX_REPORT_BYTES) == canonical(original),
            'Retained original cohort differs from exact source recomputation')
    result = control.compare(spec, spec_pin, original, cohort_pin, value, protocol_pin)
    require(retained._retained(bases, spec, rows, candidates) == (sources, count)
            and operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)[0] == spec_raw
            and operator._canonical_file(index_path, index_pin, retained.MAX_INDEX)[0] == index_raw
            and operator._canonical_file(protocol_path, protocol_pin, control.MAX_PROTOCOL_BYTES)[0] == raw
            and batch._private_bytes(cohort_path, cohort.MAX_REPORT_BYTES) == canonical(original),
            'Original matched-control sources changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private matched-control inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent matched-control preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[control.PIN] == expected, 'Original matched-control preview changed')
    operator._save(target, canonical(result), control.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent matched-control report digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[control.PIN] == expected
            and batch._private_bytes(target, control.MAX_REPORT_BYTES) == canonical(result),
            'Retained matched-control report differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('preview-protocol', 'export-protocol', 'preview', 'export', 'verify'):
        p = commands.add_parser(name)
        p.add_argument('--cohort-spec', type=Path, required=True)
        p.add_argument('--cohort-spec-sha256', required=True)
        if name.endswith('-protocol'):
            p.add_argument('--control-group', required=True)
            p.add_argument('--intervention-group', required=True)
            p.add_argument('--pair', nargs=3, action='append', required=True,
                           metavar='FIELD', help='PAIR_ID CONTROL_CASE INTERVENTION_CASE')
            p.add_argument('--minimum-incremental-improvement', type=int, default=0)
            p.add_argument('--allow-intervention-criterion-not-met', action='store_true')
            p.add_argument('--confirm-local', action='store_true', required=True)
        else:
            archive._flags(p)
            for flag in ('cohort-index', 'cohort-report', 'matched-control-protocol'):
                p.add_argument('--' + flag, type=Path, required=True)
                p.add_argument('--' + flag + '-sha256', required=True)
        if name.startswith('preview'):
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def _cohort_args(a):
    base = archive._base(a)
    _, spec = operator._canonical_file(a.cohort_spec, a.cohort_spec_sha256, cohort.MAX_SPEC_BYTES)
    _, index = operator._canonical_file(a.cohort_index, a.cohort_index_sha256, retained.MAX_INDEX)
    retained._index(spec, a.cohort_spec_sha256, index)
    needed = {case['investigation_plan_sha256']
              for case, row in zip(spec['cases'], index['cases']) if row['source'] is not None}
    require(not needed or needed == {base[-1]},
            'CLI supports a single original plan; use explicit multi-base Python API otherwise')
    return ({base[-1]: base} if needed else {}, a.cohort_spec, a.cohort_spec_sha256,
            a.cohort_index, a.cohort_index_sha256)


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        if a.command.endswith('-protocol'):
            args = (a.cohort_spec, a.cohort_spec_sha256, a.control_group, a.intervention_group,
                    [control.match(*row) for row in a.pair], a.minimum_incremental_improvement,
                    not a.allow_intervention_criterion_not_met)
            if a.command == 'preview-protocol':
                result = preview_protocol(*args, confirmed=True)
                digest = result['protocol_bytes_sha256']
            else:
                digest = export_protocol(*args, a.output, a.expected_sha256, confirmed=True)
        else:
            args = (_cohort_args(a), a.cohort_report, a.cohort_report_sha256,
                    a.matched_control_protocol, a.matched_control_protocol_sha256)
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*args, a.output, a.expected_sha256, confirmed=True)
            digest = result[control.PIN]
        if a.command.startswith('preview') and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Matched-control comparison refused; inspect exact cohort and protocol custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
