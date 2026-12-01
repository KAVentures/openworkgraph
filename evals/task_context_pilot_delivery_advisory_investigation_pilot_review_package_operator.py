"""Create one private pilot review package from an exact source manifest.

A package contains the canonical review brief, deterministic offline HTML,
optional explicit disposition report and a receipt. Reproduction uses the
original retained sources; it never invokes a provider. Output is exclusive.
A partial package after interruption is not a valid complete package and
must not be silently repaired or treated as complete.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_brief_render as render
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-pilot-review-package.v1'
PIN = 'advisory_pilot_review_package_sha256'
BRIEF = 'pilot-brief.json'
HTML = 'pilot-review.html'
DISPOSITION = 'pilot-disposition.json'
RECEIPT = 'package-receipt.json'
LIMITS = {BRIEF: brief.MAX_BYTES, HTML: render.MAX_HTML_BYTES,
          DISPOSITION: brief.MAX_BYTES, RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _optional(path, pin):
    if path is None:
        require(pin is None, 'Complete optional disposition binding required')
        return None, None
    return operator._canonical_file(path, pin, brief.MAX_DECLARATION_BYTES)


def _values(manifest_path, manifest_pin, root=None, additional=()):
    manifest_path = Path(manifest_path)
    raw, source = operator._canonical_file(manifest_path, manifest_pin, manifest.MAX_BYTES)
    args, (declared_path, declared_pin) = manifest.arguments(source, manifest_pin)
    declaration_raw, declared = _optional(declared_path, declared_pin)
    protected = (manifest_path, *((Path(root),) if root is not None else ()),
                 *(Path(path) for path in additional))
    operator._separate([*manifest.paths(source, manifest_pin), *protected])
    if declared_path is not None:
        protected = (*protected, declared_path)
    value = retained._values(*args, additional=protected)
    brief_pin = value[brief.PIN]
    decision = None if declared is None else brief.disposition(value, brief_pin, declared, declared_pin)
    html = render.render(value, brief_pin, declared, declared_pin)
    files = {BRIEF: canonical(value), HTML: html}
    if decision is not None:
        files[DISPOSITION] = canonical(decision)
    receipt = {'format': FORMAT, 'manifest_bytes_sha256': manifest_pin,
               'declared_manifest_id': source['declared_manifest_id'],
               'source_identities': manifest.identities(source, manifest_pin),
               'frozen_specification_sha256': value['frozen_specification_sha256'],
               'trial_report_sha256': value['trial_report_sha256'],
               'brief_sha256': brief_pin, 'disposition_sha256': decision[brief.DECISION_PIN] if decision else None,
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'original_retained_sources_reproduced': True,
               'provider_contacted': False, 'actual_billed_cost_verified': False,
               'semantic_correctness_independently_verified': False, 'decision_authority_verified': False,
               'provider_ranking_established': False, 'deployment_approved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Private package exceeds fixed artifact budget')
    require(operator._canonical_file(manifest_path, manifest_pin, manifest.MAX_BYTES)[0] == raw
            and _optional(declared_path, declared_pin) == (declaration_raw, declared),
            'Original private manifest or disposition changed during package reproduction')
    return files, receipt


def preview(manifest_path, manifest_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private pilot review package preview required')
    return _values(manifest_path, manifest_pin)[1]


def export(manifest_path, manifest_pin, root, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private package preview required')
    root = clientop._root(root)
    files, receipt = _values(manifest_path, manifest_pin, root)
    require(receipt[PIN] == expected, 'Original package preview changed')
    root.mkdir(mode=0o700)
    # Receipt is last: its existence alone is not sufficient for verification,
    # but an interrupted write cannot produce a receipt before all content.
    for name, data in files.items():
        operator._save(root / name, data, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Private package differs from exact original reproduction')
    return receipt


def _retained(manifest_path, manifest_pin, root, expected, additional=()):
    require(matrix.pin(expected), 'Independent private retained package digest required')
    root = clientop._root(root, verify=True)
    files, receipt = _values(manifest_path, manifest_pin, root, additional)
    require(receipt[PIN] == expected, 'Original retained package identity differs')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained package differs from exact original source reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return files, receipt


def verify(manifest_path, manifest_pin, root, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained package verification required')
    return _retained(manifest_path, manifest_pin, root, expected)[1]


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--manifest', type=Path, required=True)
        p.add_argument('--manifest-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output-root', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = (a.manifest, a.manifest_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output_root, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Pilot package refused; inspect exact private manifest, sources and output custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
