"""Private coordinator assembly of existing workspace review inputs.

This tool packages exact original grading, cost and effort declarations only
after recomputing the original review. It does not evaluate source evidence,
invoke models, alter workspace artifacts or authorize any action.
"""
import argparse
import os
from pathlib import Path
import stat

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_external_adjudication as adj
from . import task_context_pilot_effort as effort
from . import task_context_pilot_gate as gate
from . import task_context_pilot_joint_evidence as joint
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

PINS = 'openworkgraph.task-context-review-assembly-pins.v1'
VALIDATION = 'openworkgraph.task-context-review-assembly-validation.v1'
COMMON_PINS = ('key_sha256', 'session_sha256', 'costs_sha256', 'effort_sha256')
MAX_STAGING_BYTES = 48 * 1024 * 1024
require = ab.require


def _private_file(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and info.st_nlink == 1
            and (os.name != 'posix' or info.st_mode & 0o077 == 0),
            'Staging files must be private regular files without symlinks or hardlinks')
    raw = collector.load(path, ws.MAX_JSON)
    require(path.lstat() == info or (
        path.lstat().st_ino == info.st_ino and path.lstat().st_dev == info.st_dev
        and path.lstat().st_size == info.st_size and path.lstat().st_mtime_ns == info.st_mtime_ns
        and path.lstat().st_mode == info.st_mode and path.lstat().st_nlink == info.st_nlink),
        'Staging file changed while reading')
    return raw


def _layout(mode):
    require(mode in output.MODES, 'Invalid review mode')
    result = {
        'reviewer': ('packet.json', 'review-template.json'),
        'coordinator': ('key.json', 'session.json'),
        'declarations': ('pins.json', 'costs.json', 'effort.json'),
    }
    if mode == 'single':
        result['declarations'] += ('reviews.json',)
    else:
        result['declarations'] += ('first.json', 'second.json', 'decisions.json')
        result['adjudicator'] = ('packet.json', 'adjudication-template.json')
        result['adjudication-coordinator'] = ('checkpoint.json',)
    return result


def _read_staging(root, mode):
    root = ws.private_dir(root)
    layout = _layout(mode)
    ws.exact_names(root, layout)
    items, total = {}, 0
    for folder, names in layout.items():
        path = ws.private_dir(root / folder)
        ws.exact_names(path, names)
        for filename in names:
            key = folder + '/' + filename
            raw = _private_file(path / filename)
            total += len(raw)
            require(total <= MAX_STAGING_BYTES, 'Review staging byte budget exceeded')
            items[key] = raw
    return items


def _pins(value, workspace_pin, mode):
    keys = COMMON_PINS + (('checkpoint_sha256',) if mode == 'dual' else ())
    gate.exact(value, ('format', 'workspace_sha256', 'review_mode', *keys), 'assembly pins')
    require(value['format'] == PINS and value['workspace_sha256'] == workspace_pin
            and value['review_mode'] == mode and all(ab.pin(value[k]) for k in keys),
            'Invalid independent assembly pins or review mode')
    return {k: value[k] for k in keys}


def _assemble(raw, workspace_pin, mode):
    def load(folder, file):
        return collector.decode(raw[folder + '/' + file + '.json'])
    pins = _pins(load('declarations', 'pins'), workspace_pin, mode)
    packet = load('reviewer', 'packet')
    template = load('reviewer', 'review-template')
    require(ws.same_json(template, blind.template(packet)),
            'Original review template differs from its opaque packet')
    body = {
        'packet': packet, 'key': load('coordinator', 'key'),
        'session': load('coordinator', 'session'),
        'costs': load('declarations', 'costs'), 'effort': load('declarations', 'effort'),
        **pins,
    }
    if mode == 'single':
        body['reviews'] = load('declarations', 'reviews')
    else:
        dispute_packet = load('adjudicator', 'packet')
        require(ws.same_json(load('adjudicator', 'adjudication-template'),
                             adj.adjudication_template(dispute_packet)),
                'Original adjudication template differs from its disputed packet')
        body.update(first=load('declarations', 'first'), second=load('declarations', 'second'),
                    dispute_packet=dispute_packet, checkpoint=load('adjudication-coordinator', 'checkpoint'),
                    decisions=load('declarations', 'decisions'))
    ws.json_bytes(body)
    return body


def _validate(root, workspace_pin, body, mode):
    # Lazy import prevents the suite's CLI from depending on assembly.
    from . import task_context_pilot_provider_suite as suite
    manifest, artifacts, _ = ws.open_workspace(root, workspace_pin)
    args = suite._review_args(body, mode)
    reviewed = (output.review_single if mode == 'single' else output.review_dual)(root, workspace_pin, *args)
    economics = joint._economics(reviewed)
    require(economics['provider_label'] == artifacts['profile']['profile']['provider']
            and economics['model_id'] == artifacts['plan']['settings']['model_id']
            and economics['currency'] == artifacts['criteria']['thresholds']['currency'],
            'Cost provider, model or currency differs from workspace')
    effort_report = effort.evaluate(artifacts['plan'], workspace_pin, body['effort'], body['effort_sha256'])
    projection = {
        'format': VALIDATION, 'workspace_sha256': workspace_pin,
        'review_input_sha256': ab.digest(body), 'review_mode': mode,
        'workspace_review_sha256': reviewed['workspace_review_sha256'],
        'effort_report_sha256': effort_report['effort_report_sha256'],
        'retained_inventory_sha256': reviewed['retained_inventory_sha256'],
        'output_only_decision': reviewed['decision'],
        'joint_source_review_performed': False, 'suite_review_performed': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
    }
    return {**projection, 'validation_sha256': ab.digest(projection)}


def assemble(root, workspace_pin, staging, mode, *, confirmed=False):
    """Return private input bundle and minimized recomputation summary."""
    require(confirmed is True, 'Explicit private coordinator custody confirmation required')
    root, staging = ws.private_dir(root), ws.private_dir(staging)
    output.disjoint_outputs([root], [staging])
    raw = _read_staging(staging, mode)
    body = _assemble(raw, workspace_pin, mode)
    report = _validate(root, workspace_pin, body, mode)
    require(_read_staging(staging, mode) == raw, 'Staging inventory changed during recomputation')
    require(ws.status(root, workspace_pin)['external_inventory_sha256'] == report['retained_inventory_sha256'],
            'Attempt inventory changed during assembly')
    return body, report


def _new_output(path, protected):
    path = Path(path)
    require(not path.exists() and not path.is_symlink(), 'Use a new exclusive private output file')
    ws.private_dir(path.parent)
    output.disjoint_outputs([path], protected)
    return path


def write_bundle(root, workspace_pin, staging, mode, destination, *, confirmed=False):
    dest = _new_output(destination, [root, staging])
    body, report = assemble(root, workspace_pin, staging, mode, confirmed=confirmed)
    collector.save(dest, ws.json_bytes(body))
    require(_private_file(dest) == ws.json_bytes(body), 'Saved review bundle changed')
    return report


def write_effort_template(root, workspace_pin, destination, *, confirmed=False):
    require(confirmed is True, 'Explicit local effort-template confirmation required')
    dest = _new_output(destination, [root])
    _, artifacts, _ = ws.open_workspace(root, workspace_pin)
    template = effort.template(artifacts['plan'], workspace_pin)
    raw = ws.json_bytes(template)
    collector.save(dest, raw)
    require(_private_file(dest) == raw, 'Saved effort template changed')
    return ab.digest(template)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('effort-template', 'assemble', 'verify-bundle'):
        p = sub.add_parser(name)
        p.add_argument('--workspace', type=Path, required=True)
        p.add_argument('--workspace-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'effort-template':
            p.add_argument('--staging', type=Path, required=True)
            p.add_argument('--mode', choices=output.MODES, required=True)
        if name == 'verify-bundle':
            p.add_argument('--bundle', type=Path, required=True)
        else:
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'effort-template':
            pin = write_effort_template(a.workspace, a.workspace_sha256, a.output, confirmed=True)
        elif a.command == 'assemble':
            report = write_bundle(a.workspace, a.workspace_sha256, a.staging, a.mode,
                                  a.output, confirmed=True)
            pin = report['review_input_sha256']
        else:
            output.disjoint_outputs([a.bundle], [a.workspace, a.staging])
            body, report = assemble(a.workspace, a.workspace_sha256, a.staging, a.mode, confirmed=True)
            require(_private_file(a.bundle) == ws.json_bytes(body), 'Saved review bundle differs from original inputs')
            pin = report['review_input_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Review assembly refused; inspect exact private files, original grades and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
