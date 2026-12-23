"""Run only one shard's test files, after pytest has imported the complete suite (#1712).

Loaded by ``scripts.ci_native_shards``. Importing a test module can finish assembling the shared local app, and some
tests rely on that having happened before any test starts. Collecting everything first gives each shard the same
starting state, and the same file order, as an unsharded run.

The other shards' tests are dropped without a ``pytest_deselected`` report, because the recorder refuses filtered runs.
``ci_native_shards verify`` is what proves that the shards together ran every collected test exactly once.
"""
from __future__ import annotations

from pathlib import Path

import pytest


def pytest_addoption(parser):
    parser.getgroup("owg-native-shard").addoption("--owg-native-shard-files", metavar="PATH", default=None)


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    listing = config.getoption("--owg-native-shard-files")
    if listing:
        files = set(Path(listing).read_text(encoding="utf-8").splitlines())
        items[:] = [item for item in items if item.nodeid.split("::", 1)[0] in files]
