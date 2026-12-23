"""Reopen exact retained pilot snapshots for explicitly selected source drilldown.

The original source-system files are not reopened by this command. It
reproduces inspected retained pilot packages and binds structured
declarations, with independent preview pins and private exclusive outputs.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _read(index_path, index_pin, extras=()):
    raw, value = source._read_canonical(index_path, index_pin, historyop.MAX_INDEX_BYTES)
    roots = historyop._index(value, index_pin)
    operator._separate([Path(index_path), *roots, *map(Path, extras)])
    snapshots = [historyop._load(root, row['package_sha256'])
                 for root, row in zip(roots, value['snapshots'])]
    return raw, value, roots, snapshots


def _repeat(index_path, original):
    raw, value, roots, snapshots = original
    require(storage._private_bytes(Path(index_path), historyop.MAX_INDEX_BYTES) == raw,
            'Original retained pilot index changed during drilldown')
    for root, row, retained in zip(roots, value['snapshots'], snapshots):
        require(historyop._load(root, row['package_sha256']) == retained,
                'Original retained pilot snapshot changed during drilldown')
    require(storage._private_bytes(Path(index_path), historyop.MAX_INDEX_BYTES) == raw,
            'Original retained pilot index changed during drilldown')


@replay.unchanged_sources
def _material(base, spec_path, spec_pin, extras=()):
    raw, spec = source._read_canonical(spec_path, spec_pin, drill.MAX_SPEC_BYTES)
    index_path, index_pin, followup_pin = base
    retained = _read(index_path, index_pin, [spec_path, *extras])
    snapshots = retained[-1]
    value = followup.project(snapshots)
    require(value[followup.PIN] == followup_pin, 'Original retained follow-up preview changed')
    report = drill.project(snapshots, value, followup_pin, spec, spec_pin)
    _repeat(index_path, retained)
    require(storage._private_bytes(Path(spec_path), drill.MAX_SPEC_BYTES) == raw,
            'Original retained drilldown specification changed')
    return report


def specification_preview(base, selected, maximum, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private source drilldown selection required')
    index_path, index_pin, followup_pin = base
    retained = _read(index_path, index_pin, [target] if target is not None else [])
    value = followup.project(retained[-1])
    require(value[followup.PIN] == followup_pin, 'Original retained follow-up preview changed')
    spec = drill.specification(value, followup_pin, selected, maximum)
    pin = digest(spec)
    result = drill.project(retained[-1], value, followup_pin, spec, pin)
    _repeat(index_path, retained)
    return spec, {'specification_bytes_sha256': pin, 'drilldown_sha256': result[drill.PIN],
                  'selected_item_count': result['selected_item_count'],
                  'frozen_inventory_count': result['frozen_inventory_count'],
                  'source_observation_count': result['source_observation_count'],
                  'report_byte_count': len(canonical(result)),
                  'original_source_system_bytes_read': False, 'execution_authorized': False}


def specification_retain(base, selected, maximum, target, expected, *, verify=False, confirmed=False):
    spec, receipt = specification_preview(base, selected, maximum, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['specification_bytes_sha256'] == expected,
            'Original source drilldown specification preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, drill.MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), drill.MAX_SPEC_BYTES) == raw,
            'Retained source drilldown specification differs')
    return receipt


def preview(base, spec_path, spec_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private source drilldown required')
    return _material(base, spec_path, spec_pin, [target] if target is not None else [])


def retain(base, spec_path, spec_pin, target, expected, *, verify=False, confirmed=False):
    result = preview(base, spec_path, spec_pin, target=target, confirmed=confirmed)
    return source._saved(result, drill.PIN, target, expected, drill.MAX_BYTES, verify)


def index_preview(base, spec_path, spec_pin, drilldown_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private source index required')
    result = preview(base, spec_path, spec_pin, target=target, confirmed=True)
    require(result[drill.PIN] == drilldown_pin, 'Original retained drilldown preview changed')
    return index.project(result, drilldown_pin)


def index_retain(base, spec_path, spec_pin, drilldown_pin, target, expected, *, verify=False, confirmed=False):
    result = index_preview(base, spec_path, spec_pin, drilldown_pin, target=target, confirmed=confirmed)
    return source._saved(result, index.PIN, target, expected, index.MAX_BYTES, verify)


def _flags(p):
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--index-sha256', required=True)
    p.add_argument('--followup-sha256', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')


def _base(a):
    return a.index, a.index_sha256, a.followup_sha256


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify',
             'index-preview', 'index-export', 'index-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name.startswith('spec-'):
            p.add_argument('--item-id', action='append', required=True)
            p.add_argument('--max-report-bytes', type=int, required=True)
        else:
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
        if name.startswith('index-'):
            p.add_argument('--drilldown-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (_base(a),)
        if a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            args += (a.item_id, a.max_report_bytes)
            if a.operation == 'spec-preview':
                _, result = specification_preview(*args, confirmed=True)
            else:
                result = specification_retain(*args, a.output, a.expected_sha256,
                                              verify=a.operation == 'spec-verify', confirmed=True)
        else:
            args += (a.specification, a.specification_sha256)
            if a.operation.startswith('index-'):
                field = index.PIN
                args += (a.drilldown_sha256,)
                if a.operation == 'index-preview':
                    result = index_preview(*args, confirmed=True)
                else:
                    result = index_retain(*args, a.output, a.expected_sha256,
                                          verify=a.operation == 'index-verify', confirmed=True)
            else:
                field = drill.PIN
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True)
                else:
                    result = retain(*args, a.output, a.expected_sha256,
                                    verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private source drilldown refused; inspect exact retained pilot sources and selection.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
