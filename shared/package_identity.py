"""Stable Python distribution identity; never a data path migration."""
from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

CURRENT_DISTRIBUTION = "openworkgraph"
LEGACY_DISTRIBUTION = "workflow-observer"


def distribution_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def product_version(version_file: Path) -> str:
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return (distribution_version(CURRENT_DISTRIBUTION)
            or distribution_version(LEGACY_DISTRIBUTION) or "0.0.0")


def installation_state() -> str:
    """Inspect metadata only; callers own the private environment and migration."""
    current = distribution_version(CURRENT_DISTRIBUTION)
    legacy = distribution_version(LEGACY_DISTRIBUTION)
    if legacy is not None:
        return "legacy"
    return "current" if current is not None else "missing"


if __name__ == "__main__":
    print(installation_state())
