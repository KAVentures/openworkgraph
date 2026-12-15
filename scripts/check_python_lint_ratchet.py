"""Reject new high-confidence Ruff diagnostics without rewriting legacy code.

Compare complete source trees with the same isolated Ruff configuration.
A finding's identity ignores line numbers, but its multiplicity is preserved.
This is a deliberately narrow stop-loss, not a clean-tree or type-safety claim.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

RULES = "E902,F63,F7,F82"
Finding = tuple[str, str, str]


def diagnostic_counts(raw: object, root: Path) -> Counter[Finding]:
    if not isinstance(raw, list):
        raise ValueError("Ruff output must be an array of diagnostics")
    root = root.resolve()
    counts: Counter[Finding] = Counter()
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError("invalid Ruff diagnostic")
        filename, code, message = (entry.get(k) for k in ("filename", "code", "message"))
        if not all(isinstance(v, str) and v for v in (filename, code, message)):
            raise ValueError("Ruff diagnostic missing filename, code or message")
        path = Path(filename)
        if not path.is_absolute():
            path = root / path
        relative = path.resolve().relative_to(root).as_posix()
        counts[(relative, code, message)] += 1
    return counts


def increases(base: Counter[Finding], head: Counter[Finding]) -> Counter[Finding]:
    return head - base


def scan(root: Path) -> Counter[Finding]:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("lint root must be a directory")
    result = subprocess.run(
        [
            sys.executable, "-m", "ruff", "check", "--isolated", "--no-cache",
            "--target-version", "py311", "--select", RULES,
            "--output-format", "json", ".",
        ],
        cwd=root,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(f"Ruff execution failed ({result.returncode}): {result.stderr.strip()}")
    findings = diagnostic_counts(json.loads(result.stdout), root)
    if (result.returncode == 0) != (not findings):
        raise RuntimeError("Ruff exit status and diagnostics disagree")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--head", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.base.resolve() == args.head.resolve():
            raise ValueError("base and head must be distinct checkouts")
        base, head = scan(args.base), scan(args.head)
        added = increases(base, head)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Python lint comparison failed: {error}", file=sys.stderr)
        return 2
    print(f"Ruff rules: {RULES}; baseline: {base.total()}; head: {head.total()}")
    for (path, code, message), count in sorted(added.items()):
        # Escape control characters in untrusted paths and diagnostics.
        print(json.dumps({"path": path, "code": code, "message": message, "increase": count}))
    if added:
        print("New high-confidence lint findings; fix these without broad legacy rewrites.")
        return 1
    print("No new findings in the selected rule set.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
