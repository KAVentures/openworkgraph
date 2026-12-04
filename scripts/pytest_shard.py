"""Deterministic opt-in pytest sharding for a fixed, complete collection.

Use the same pytest selection and plugins in every shard. The collection
must be deterministic across runners: the partition cannot repair a
suite whose collected node IDs differ between runners. The plugin
does not reorder tests inside a shard or change their outcomes.
"""
from hashlib import sha256

import pytest

MAX_SHARDS = 32


def partition(nodeids, count, index):
    """Return one balanced, stable set of node IDs for this zero-based shard.

    Sort by SHA-256 and then exact node ID, and distribute the sorted
    ranks round-robin. This guarantees counts differ by at most one,
    rather than relying on hash-bucket balance. Identical complete
    collections produce identical partitions regardless of discovery
    order. Adding or removing a node may redistribute subsequent ranks.
    """
    if type(count) is not int or not 1 <= count <= MAX_SHARDS:
        raise ValueError('Shard count must be an integer from 1 through 32')
    if type(index) is not int or not 0 <= index < count:
        raise ValueError('Shard index must be a zero-based integer below shard count')
    if not isinstance(nodeids, (tuple, list)):
        raise ValueError('Complete explicit collected node ID list required')
    if any(type(nodeid) is not str or not nodeid for nodeid in nodeids):
        raise ValueError('Collected node IDs must be nonempty strings')
    if len(set(nodeids)) != len(nodeids):
        raise ValueError('Duplicate collected node IDs make sharding ambiguous')
    ordered = sorted(nodeids, key=lambda nodeid: (sha256(nodeid.encode('utf-8')).digest(), nodeid))
    return frozenset(ordered[index::count])


def collection_digest(nodeids):
    """Hash the complete order-independent collection with length framing."""
    result = sha256()
    for nodeid in sorted(nodeids):
        raw = nodeid.encode('utf-8')
        result.update(len(raw).to_bytes(8, 'big'))
        result.update(raw)
    return result.hexdigest()


def pytest_addoption(parser):
    group = parser.getgroup('owg-sharding', 'Explicit focused suite partitioning')
    group.addoption('--owg-shard-count', type=int, default=None,
                    help='Number of partitions of the complete collected test node IDs')
    group.addoption('--owg-shard-index', type=int, default=None,
                    help='Zero-based partition of the complete collected test node IDs')


def pytest_configure(config):
    count = config.getoption('--owg-shard-count')
    index = config.getoption('--owg-shard-index')
    if count is None and index is None:
        return
    try:
        partition([], count, index)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    count = config.getoption('--owg-shard-count')
    index = config.getoption('--owg-shard-index')
    if count is None and index is None:
        return
    nodeids = [item.nodeid for item in items]
    try:
        selected = partition(nodeids, count, index)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    if not selected:
        # A misconfigured empty partition should not appear as a green
        # test run. Keep the standard no-tests-collected failure semantics.
        raise pytest.UsageError('Selected shard is empty; reduce shard count or correct collection')
    retained = [item for item in items if item.nodeid in selected]
    deselected = [item for item in items if item.nodeid not in selected]
    items[:] = retained
    config.hook.pytest_deselected(items=deselected)
    reporter = config.pluginmanager.getplugin('terminalreporter')
    if reporter is not None:
        reporter.write_line(
            'OWG shard %d/%d: selected %d of %d node IDs; complete collection sha256=%s'
            % (index, count, len(retained), len(nodeids), collection_digest(nodeids)))
