"""Read-only exact-tree preservation audit for a proposed integration batch.

Run only in a trusted clone with all named commits available. No checkout,
merge, remote fetch, branch mutation, workflow cancellation or approval.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import subprocess

FORMAT = 'owg.ci-integration-batch-audit.v1'
SHA = re.compile(r'[a-f0-9]{40}\Z')
MAX_SOURCES = 20
MAX_PATHS = 100_000
MAX_TEXT_BYTES = 512 * 1024
MAX_LINES = 20_000
MAX_CHANGED = 5000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(value):
    require(isinstance(value, str) and SHA.fullmatch(value), 'Expected exact commit SHA')
    return value


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class Git:
    def __init__(self, directory):
        self.directory = Path(directory).resolve(strict=True)
        require(self.directory.is_dir(), 'Expected existing Git directory')

    def run(self, *args, limit=32 * 1024 * 1024, allowed=(0,)):
        result = subprocess.run(['git', '-C', str(self.directory), '--no-replace-objects', *args],
                                capture_output=True, timeout=30, check=False)
        require(result.returncode in allowed, 'Git object or history unavailable')
        require(len(result.stdout) <= limit, 'Git result exceeds budget')
        return result

    def commit(self, value):
        value = sha(value)
        require(self.run('cat-file', '-t', value, limit=100).stdout.strip() == b'commit',
                'Expected a commit object, not a tag/tree/blob')
        return value

    def ancestor(self, before, after):
        return self.run('merge-base', '--is-ancestor', sha(before), sha(after), allowed=(0, 1)).returncode == 0

    def base(self, main, head):
        raw = self.run('merge-base', '--all', sha(main), sha(head), limit=4096).stdout
        lines = raw.decode('ascii').splitlines()
        require(len(lines) == 1, 'Multiple or missing merge bases; review manually')
        return sha(lines[0])

    def tree(self, commit):
        raw = self.run('ls-tree', '-r', '-z', '--full-tree', sha(commit)).stdout
        result = {}
        for item in raw.split(b'\0'):
            if not item:
                continue
            header, path = item.split(b'\t', 1)
            mode, kind, oid = header.decode('ascii').split(' ')
            require(mode in ('100644', '100755', '120000', '160000') and
                    kind in ('blob', 'commit') and SHA.fullmatch(oid), 'Unexpected Git tree entry')
            name = path.decode('utf-8', errors='surrogateescape')
            require(name not in result and len(result) < MAX_PATHS, 'Tree exceeds path budget or contains duplicate')
            result[name] = (mode, kind, oid)
        return result

    def blob(self, entry):
        require(entry is not None and entry[0] in ('100644', '100755') and entry[1] == 'blob',
                'Only regular text blobs can be automatically reconciled')
        size = int(self.run('cat-file', '-s', sha(entry[2]), limit=100).stdout)
        require(size <= MAX_TEXT_BYTES, 'Text reconciliation exceeds blob budget')
        raw = self.run('cat-file', 'blob', entry[2], limit=MAX_TEXT_BYTES).stdout
        require(len(raw) == size and b'\0' not in raw, 'Binary or changed blob')
        raw.decode('utf-8')
        lines = raw.splitlines(keepends=True)
        require(len(lines) <= MAX_LINES, 'Text reconciliation exceeds line budget')
        return lines


def changes(before, after):
    return {path: (before.get(path), after.get(path)) for path in sorted(before.keys() | after.keys())
            if before.get(path) != after.get(path)}


def edits(before, after):
    matcher = SequenceMatcher(None, before, after, autojunk=False)
    return [(i, j, tuple(after[k:l])) for tag, i, j, k, l in matcher.get_opcodes() if tag != 'equal']


def overlap(a, b):
    i, j, _ = a
    k, l, _ = b
    # Conservatively reject insertions at another edit's boundary. Identical
    # edits are deduplicated separately; ambiguous adjacent edits fail closed.
    if i == j:
        return k <= i <= l
    if k == l:
        return i <= k <= j
    return max(i, k) < min(j, l)


def merged_lines(base, alternatives):
    combined = []
    for variant in alternatives:
        for edit in edits(base, variant):
            if edit in combined:
                continue
            require(not any(overlap(edit, prior) for prior in combined), 'Overlapping source edits')
            combined.append(edit)
    out = list(base)
    for i, j, replacement in sorted(combined, key=lambda x: (x[0], x[1]), reverse=True):
        out[i:j] = replacement
    return out, len(combined)


def reconcile_path(git, main, candidate, source_changes):
    old = {before for _, before, _ in source_changes}
    new = {after for _, _, after in source_changes}
    if len(new) == 1 and candidate in new and (main in old and len(old) == 1 or main == candidate):
        return 'exact_source_entry', None
    if len(old) != 1 or main not in old or main is None or candidate is None or None in new:
        return 'manual_review_required', 'different_baseline_or_add_delete'
    if any(entry[:2] != main[:2] for entry in new | {candidate}):
        return 'manual_review_required', 'mode_or_type_change'
    try:
        baseline = git.blob(main)
        expected, count = merged_lines(baseline, [git.blob(e) for e in sorted(new)])
        if git.blob(candidate) != expected:
            return 'manual_review_required', 'candidate_not_exact_nonoverlapping_union'
        return 'exact_nonoverlapping_union', count
    except (ValueError, UnicodeError, subprocess.TimeoutExpired):
        return 'manual_review_required', 'overlap_or_unsupported_text'


def audit(git, main, candidate, sources):
    main, candidate = git.commit(main), git.commit(candidate)
    require(isinstance(sources, list) and 1 <= len(sources) <= MAX_SOURCES, 'Select one to twenty source heads')
    source_numbers, heads = set(), set()
    for row in sources:
        require(isinstance(row, dict) and set(row) == {'pr', 'head'} and
                type(row['pr']) is int and row['pr'] > 1 and row['pr'] not in source_numbers,
                'Use distinct source PR numbers')
        head = git.commit(row['head'])
        require(head not in heads and head not in (main, candidate), 'Use distinct source heads')
        source_numbers.add(row['pr']); heads.add(head)
    main_tree, candidate_tree = git.tree(main), git.tree(candidate)
    candidate_delta = changes(main_tree, candidate_tree)
    require(len(candidate_delta) <= MAX_CHANGED, 'Candidate exceeds changed-path budget')
    by_path = defaultdict(list); inventory = []
    for row in sorted(sources, key=lambda r: r['pr']):
        head = row['head']; base = git.base(main, head)
        delta = changes(git.tree(base), git.tree(head))
        require(len(delta) <= MAX_CHANGED, 'Source exceeds changed-path budget')
        for path, (before, after) in delta.items():
            by_path[path].append((row['pr'], before, after))
        inventory.append({**row, 'merge_base': base, 'candidate_contains_source': git.ancestor(head, candidate),
                          'changed_paths': len(delta), 'delta_sha256': digest(delta)})
    require(len(by_path) <= MAX_CHANGED, 'Combined source paths exceed budget')
    rows = []
    for path in sorted(by_path):
        entries = by_path[path]
        state, detail = reconcile_path(git, main_tree.get(path), candidate_tree.get(path), entries)
        rows.append({'path': path, 'status': state, 'detail': detail,
                     'main': main_tree.get(path), 'candidate': candidate_tree.get(path),
                     'sources': [{'pr': pr, 'before': before, 'after': after} for pr, before, after in entries]})
    extra = sorted(set(candidate_delta) - set(by_path))
    manual = [r['path'] for r in rows if r['status'] == 'manual_review_required']
    main_ancestor = git.ancestor(main, candidate)
    body = {'format': FORMAT, 'main_sha': main, 'candidate_sha': candidate,
            'candidate_contains_main': main_ancestor, 'sources': inventory, 'paths': rows,
            'candidate_extra_paths': extra, 'manual_review_paths': manual,
            'source_delta_preservation_established': main_ancestor and not manual and all(r['candidate_contains_source'] for r in inventory),
            'candidate_extra_changes_require_review': bool(extra), 'functional_equivalence_verified': False,
            'review_gate_verified': False, 'merge_authorized': False, 'cancellation_authorized': False}
    return {**body, 'audit_sha256': digest(body)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--main', required=True)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--sources', required=True, help='JSON list of exact {pr,head} objects')
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        path = Path(args.sources)
        require(path.stat().st_size <= 64 * 1024, 'Source inventory exceeds byte budget')
        result = audit(Git(args.repo), args.main, args.candidate, json.loads(path.read_text(encoding='utf-8')))
        with open(args.output, 'x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=True, indent=2, allow_nan=False)
            stream.write('\n')
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(2, 'Audit refused: ' + str(exc) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
