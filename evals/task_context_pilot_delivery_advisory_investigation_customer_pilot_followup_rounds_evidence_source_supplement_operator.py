"""Retain an explicitly selected incremental supplement to one exact original packet.

This command reproduces the original batch and human evidence-request
drilldown. The private source mapping stays local and is not included in
the supplement. No provider is invoked and no data leaves this command.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_batch_operator as batchop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _batch_context(args, question_drilldown_pin, extras=()):
    review_args, review_pin, question_spec_path, question_spec_pin = args
    raw, spec = source._read_canonical(question_spec_path, question_spec_pin, questionop.MAX_SPEC_BYTES)
    result, _, material = questionop._project_with_material(
        review_args, review_pin, spec, question_spec_pin, [question_spec_path, *extras], include_batch=True)
    require(result[questionop.PIN] == question_drilldown_pin
            and storage._private_bytes(Path(question_spec_path), questionop.MAX_SPEC_BYTES) == raw,
            'Original human question source drilldown preview changed')
    intake_args = review_args[0]
    batch_args, root, package_pin = intake_args[:3]
    # Both original question review passes reproduced the exact retained
    # batch, including all supplemental output/spec paths in the source
    # guard. Reuse the second pass's independently reproduced batch
    # material in this operation rather than rebuilding it a third time.
    # Reopen the private batch root and exact files again before return.
    retained_root = batchop.clientop._root(Path(root), verify=True)
    files, limits, receipt = batchop._files(material[-2], material[-1])
    require(receipt[batchop.PIN] == package_pin, 'Original retained batch package preview changed')
    batchop._verify(retained_root, files, limits)
    return material, result


def _context_full(args, question_drilldown_pin, packet_pin, extras=()):
    material, result = _batch_context(args, question_drilldown_pin, extras)
    original, rounds, queue, spec, plan, packets = material
    matches = [(entry, packet) for entry, packet in zip(plan['packets'], packets)
               if entry['packet_sha256'] == packet_pin]
    require(len(matches) == 1, 'Explicit exact original batch packet identity required')
    entry, packet = matches[0]
    evidence.validate_packet(packet, packet_pin)
    source_index = result['source_index']
    require(source_index[index.PIN] == result['source_index_sha256']
            and source_index['followup_sha256'] == packet['followup_sha256'],
            'Exact human source request and original packet differ')
    # Only the packet items which were explicitly dispositioned by a
    # human can receive selected source references. No new query can
    # silently expand this to other original packet or queue items.
    by_packet_item = {row['original_item_id']: row for row in entry['mapping']}
    allowed = set()
    for row in result['question_links']:
        if row['item_id'] in by_packet_item:
            allowed.update((row['item_id'], pin) for pin in row['source_reference_sha256s'])
    return (packet, source_index, entry['mapping'], allowed), result


def _context(args, question_drilldown_pin, packet_pin, extras=()):
    return _context_full(args, question_drilldown_pin, packet_pin, extras)[0]


def _project(packet, source_index, mapping, allowed, spec, spec_pin):
    requested = {(row['original_item_id'], row['source_reference_sha256'])
                 for row in spec['selected_references']}
    require(requested <= allowed, 'Supplement references exceed explicit human source requests')
    return supplement.project(packet, packet[evidence.PIN], source_index, source_index[index.PIN],
                              mapping, spec, spec_pin)


def spec_preview(args, question_drilldown_pin, packet_pin, mode, pairs, maximum, *,
                 target=None, confirmed=False):
    require(confirmed is True, 'Explicit private incremental source selection required')
    context = _context(args, question_drilldown_pin, packet_pin, [target] if target is not None else [])
    packet, source_index, mapping, allowed = context
    spec = supplement.specification(packet, packet_pin, source_index, source_index[index.PIN],
                                    mapping, mode, pairs, maximum)
    pin = digest(spec)
    result = _project(*context, spec, pin)
    return spec, {'specification_bytes_sha256': pin, 'supplement_sha256': result[supplement.PIN],
                  'packet_sha256': packet_pin, 'supplement_evidence_count': result['supplement_evidence_count'],
                  'supplement_byte_count': len(canonical(result)), 'external_distribution_authorized': False,
                  'execution_authorized': False}


def spec_retain(args, question_drilldown_pin, packet_pin, mode, pairs, maximum, target, expected,
                *, verify=False, confirmed=False):
    spec, receipt = spec_preview(args, question_drilldown_pin, packet_pin, mode, pairs, maximum,
                                 target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['specification_bytes_sha256'] == expected,
            'Original supplement specification preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, supplement.MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), supplement.MAX_SPEC_BYTES) == raw,
            'Retained supplement specification differs')
    return receipt


def preview(args, question_drilldown_pin, packet_pin, spec_path, spec_pin, *,
            target=None, confirmed=False):
    require(confirmed is True, 'Explicit private incremental source supplement required')
    raw, spec = source._read_canonical(spec_path, spec_pin, supplement.MAX_SPEC_BYTES)
    context = _context(args, question_drilldown_pin, packet_pin,
                       [spec_path, *([target] if target is not None else [])])
    result = _project(*context, spec, spec_pin)
    require(storage._private_bytes(Path(spec_path), supplement.MAX_SPEC_BYTES) == raw,
            'Original retained supplement specification changed')
    return result


def retain(args, question_drilldown_pin, packet_pin, spec_path, spec_pin, target, expected, *,
           verify=False, confirmed=False):
    result = preview(args, question_drilldown_pin, packet_pin, spec_path, spec_pin,
                     target=target, confirmed=confirmed)
    return source._saved(result, supplement.PIN, target, expected, supplement.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        reviewop._flags(p)
        p.add_argument('--declaration', type=Path, required=True)
        p.add_argument('--declaration-sha256', required=True)
        p.add_argument('--reason-index', type=Path, required=True)
        p.add_argument('--reason-index-sha256', required=True)
        p.add_argument('--question-review-sha256', required=True)
        p.add_argument('--question-drilldown-specification', type=Path, required=True)
        p.add_argument('--question-drilldown-specification-sha256', required=True)
        p.add_argument('--question-drilldown-sha256', required=True)
        p.add_argument('--packet-sha256', required=True)
        if name.startswith('spec-'):
            p.add_argument('--mode', choices=supplement.MODES, required=True)
            p.add_argument('--reference', action='append', nargs=2, required=True,
                           metavar=('ORIGINAL_ITEM_ID', 'SOURCE_REFERENCE_SHA256'))
            p.add_argument('--max-supplement-bytes', type=int, required=True)
        else:
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        review_args = (reviewop._args(a), a.intake_sha256, a.declaration, a.declaration_sha256,
                       a.reason_index, a.reason_index_sha256)
        args = (review_args, a.question_review_sha256, a.question_drilldown_specification,
                a.question_drilldown_specification_sha256)
        params = (args, a.question_drilldown_sha256, a.packet_sha256)
        if a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            params += (a.mode, a.reference, a.max_supplement_bytes)
            if a.operation == 'spec-preview':
                _, result = spec_preview(*params, confirmed=True)
            else:
                result = spec_retain(*params, a.output, a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        else:
            field = supplement.PIN
            params += (a.specification, a.specification_sha256)
            if a.operation == 'preview':
                result = preview(*params, confirmed=True)
            else:
                result = retain(*params, a.output, a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private incremental supplement refused; inspect exact human source requests and original packet.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
