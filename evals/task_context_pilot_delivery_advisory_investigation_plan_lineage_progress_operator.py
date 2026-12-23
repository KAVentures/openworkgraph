"""Operate version-specific progress from independently retained lineage and evidence."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history_operator as history
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_replay as replay

require = ab.require
canonical = progress.canonical


def stage_source(plan_pin, evidence=None, acceptance=None):
    require(ab.pin(plan_pin) and (acceptance is None or evidence is not None),
            'Explicit version-specific retained evidence required for acceptance')
    if evidence is not None:
        progress.planning.exact(evidence, history.EVIDENCE_FIELDS)
        evidence = history._source_entry(history.EVIDENCE_FIELDS, [evidence[key] for key in history.EVIDENCE_FIELDS])
    if acceptance is not None:
        progress.planning.exact(acceptance, history.ACCEPTANCE_FIELDS)
        acceptance = history._source_entry(history.ACCEPTANCE_FIELDS, [acceptance[key] for key in history.ACCEPTANCE_FIELDS])
    return {'investigation_plan_sha256': plan_pin, 'evidence': evidence, 'acceptance': acceptance}


def _inventory(plans, stages):
    require(isinstance(stages, (tuple, list)) and len(stages) == len(plans),
            'Explicit retained stage source required for every plan version')
    inventory = {}
    seen_reports = set()
    for plan, row in zip(plans, stages):
        progress.planning.exact(row, ('investigation_plan_sha256', 'evidence', 'acceptance'))
        require(row == stage_source(plan[-1], row['evidence'], row['acceptance']),
                'Version stage source refers to another original plan')
        for role in ('evidence', 'acceptance'):
            source = row[role]
            if source is None:
                continue
            # A report is version-bound. Identical report pins across versions
            # cannot establish independent current-plan evidence.
            require(source['report_sha256'] not in seen_reports,
                    'Repeated report digest across version-specific stages')
            seen_reports.add(source['report_sha256'])
            for key, path in source.items():
                if not key.endswith('_sha256'):
                    history._register(inventory, path, role + ':' + key, source[key + '_sha256'])
        history._artifact_inventory([row], plan[-1], inventory)
    operator._separate(list(inventory))
    return inventory


def _stage_pass(plans, sources, inventory):
    result = []
    for (plan, pin), row in zip(plans, sources):
        evidence = review = evidence_pin = review_pin = None
        if row['evidence'] is not None:
            evidence_pin = row['evidence']['report_sha256']
            evidence = history._evidence_pass(plan, pin, row['evidence'], inventory)
        if row['acceptance'] is not None:
            review_pin = row['acceptance']['report_sha256']
            review = history._acceptance_pass(plan, pin, evidence, evidence_pin, row['acceptance'], inventory)
        result.append(progress.stage(pin, evidence, evidence_pin, review, review_pin))
    return result


@replay.unchanged_sources
def _verified_sources(human, plans, amendments, lineage_path, lineage_pin, stages, additional=()):
    require(ab.pin(lineage_pin), 'Independent retained original lineage digest required')
    plans, amendments = retained._sources(plans, amendments)
    inventory = _inventory(plans, stages)
    paths = [Path(lineage_path), *inventory, *(Path(path) for path in additional)]
    operator._separate(paths)
    original, plan_pairs, amendment_pairs = retained._material(human, plans, amendments, additional=paths)
    require(original[lineage.PIN] == lineage_pin
            and batch._private_bytes(lineage_path, lineage.MAX_REPORT_BYTES) == canonical(original),
            'Retained original lineage differs from exact recomputation')
    stage_values = _stage_pass(plan_pairs, stages, inventory)
    result = progress.project(plan_pairs, amendment_pairs, stage_values)
    require(_inventory(plans, stages) == inventory
            and _stage_pass(plan_pairs, stages, inventory) == stage_values
            and batch._private_bytes(lineage_path, lineage.MAX_REPORT_BYTES) == canonical(original),
            'Original retained version-stage custody changed during inspection')
    return result, plan_pairs, amendment_pairs, stage_values


def _verified_material(human, plans, amendments, lineage_path, lineage_pin, stages, additional=()):
    result, plan_pairs, _, stage_values = _verified_sources(
        human, plans, amendments, lineage_path, lineage_pin, stages, additional)
    return result, plan_pairs, stage_values


@replay.unchanged_sources
def _material(human, plans, amendments, lineage_path, lineage_pin, stages, additional=()):
    return _verified_material(human, plans, amendments, lineage_path, lineage_pin, stages, additional)[0]


def _values(human, plans, amendments, lineage_path, lineage_pin, stages, target=None):
    return _material(human, plans, amendments, lineage_path, lineage_pin, stages,
                     additional=() if target is None else (target,))


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private version progress inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent lineage progress preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[progress.PIN] == expected, 'Original lineage progress preview changed')
    operator._save(target, canonical(result), progress.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent retained lineage progress digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[progress.PIN] == expected
            and batch._private_bytes(target, progress.MAX_REPORT_BYTES) == canonical(result),
            'Retained lineage progress differs from exact recomputation')
    return result


def _version_number(value, maximum):
    require(isinstance(value, str) and value.isascii() and value.isdecimal(),
            'Explicit integer plan version ordinal required')
    return progress.planning.integer(int(value), 1, maximum)


def _flags(p, source_kind):
    retained._flags(p, source_kind)
    p.add_argument('--lineage-report', type=Path, required=True)
    p.add_argument('--lineage-report-sha256', required=True)
    p.add_argument('--version-evidence', nargs=7, action='append', default=[], metavar='FIELD',
                   help='VERSION DECLARATION DECLARATION_SHA INDEX INDEX_SHA REPORT REPORT_SHA')
    p.add_argument('--version-acceptance', nargs=5, action='append', default=[], metavar='FIELD',
                   help='VERSION DECLARATION DECLARATION_SHA REPORT REPORT_SHA')
    p.add_argument('--confirm-unlisted-versions-have-no-retained-stage', action='store_true', required=True)


def _args(a):
    human, plans, amendments = retained._args(a)
    evidence, acceptance = {}, {}
    for inputs, mapping, build in ((a.version_evidence, evidence, history.evidence_entry),
                                   (a.version_acceptance, acceptance, history.acceptance_entry)):
        for row in inputs:
            number = _version_number(row[0], len(plans))
            require(number not in mapping, 'Duplicate original version stage source')
            mapping[number] = build(*row[1:])
    require(set(acceptance) <= set(evidence), 'Version acceptance requires version evidence')
    stages = [stage_source(plan[-1], evidence.get(n), acceptance.get(n)) for n, plan in enumerate(plans, 1)]
    return human, plans, amendments, a.lineage_report, a.lineage_report_sha256, stages


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for source_kind in ('mixed', 'release'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(source_kind + '-' + operation)
            p.set_defaults(source_kind=source_kind, operation=operation)
            _flags(p, source_kind)
            if operation == 'preview':
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        operation = {'preview': preview, 'export': export, 'verify': verify}[a.operation]
        if a.operation != 'preview':
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.operation == 'preview' and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(result[progress.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Version progress refused; inspect exact lineage and per-version evidence custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
