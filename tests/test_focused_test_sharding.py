"""Regression coverage for focused-suite deterministic partitioning."""
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import sys

import pytest

from scripts import pytest_shard as shard


@pytest.mark.parametrize('size', [1, 2, 3, 17, 100, 587])
@pytest.mark.parametrize('count', [1, 2, 3, 4, 8, 32])
def test_partition_is_disjoint_complete_and_balanced(size, count):
    nodes = ['test_synthetic.py::test_case[%d]' % n for n in range(size)]
    groups = [shard.partition(nodes, count, i) for i in range(count)]
    assert set.union(set(), *map(set, groups)) == set(nodes)
    assert sum(map(len, groups)) == len(nodes)
    assert max(map(len, groups)) - min(map(len, groups)) <= 1
    assert groups == [shard.partition(list(reversed(nodes)), count, i) for i in range(count)]


@pytest.mark.parametrize('nodes,count,index', [
    (['a'], 0, 0), (['a'], 33, 0), (['a'], True, 0),
    (['a'], 4, -1), (['a'], 4, 4), (['a'], 4, True),
    (['a'], None, 0), (['a'], 1, None), (['a'], '4', 0),
    (['a', 'a'], 2, 0), ([''], 1, 0), ([None], 1, 0),
    ('not-a-list', 1, 0),
])
def test_partition_refuses_invalid_configuration(nodes, count, index):
    with pytest.raises(ValueError):
        shard.partition(nodes, count, index)


def test_collection_digest_order_independent_and_length_framed():
    a = ['ab', 'c']
    b = ['a', 'bc']
    assert shard.collection_digest(a) == shard.collection_digest(a[::-1])
    assert shard.collection_digest(a) != shard.collection_digest(b)
    expected = sha256(b'\x00' * 7 + b'\x02ab' + b'\x00' * 7 + b'\x01c').hexdigest()
    assert shard.collection_digest(a) == expected
    assert shard.collection_digest(['test[å]', 'test[β]']) != shard.collection_digest(['test[a]', 'test[b]'])


def test_partition_preserves_parameterized_node_id_identity():
    nodes = ['test_suite.py::test_value[a]', 'test_suite.py::test_value[b]',
             'test_suite.py::test_value[å]', 'test_suite.py::test_value[β]']
    groups = [shard.partition(nodes, 4, i) for i in range(4)]
    assert all(len(group) == 1 for group in groups)
    assert len(set.union(set(), *map(set, groups))) == 4


def _run(tmp_path, args):
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [str(root), os.environ.get('PYTHONPATH', '')]), PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    env.pop('PYTEST_ADDOPTS', None)
    return subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'scripts.pytest_shard',
                           *args], cwd=tmp_path, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)


def test_pytest_plugin_selects_exact_shards_and_reports_collection_digest(tmp_path):
    source = tmp_path / 'test_sample.py'
    source.write_text('import pytest\n@pytest.mark.parametrize("value", range(7))\n'
                      'def test_values(value):\n    assert value >= 0\n', encoding='utf-8')
    nodes = ['test_sample.py::test_values[%d]' % i for i in range(7)]
    expected = shard.collection_digest(nodes)
    for index in range(3):
        result = _run(tmp_path, ['--owg-shard-count=3', '--owg-shard-index=' + str(index), str(source)])
        assert result.returncode == 0, result.stdout
        count = len(shard.partition(nodes, 3, index))
        assert 'selected %d of 7 node IDs' % count in result.stdout
        assert expected in result.stdout
        assert '%d passed' % count in result.stdout
        assert '%d deselected' % (7 - count) in result.stdout


def test_pytest_plugin_is_opt_in_and_refuses_empty_or_partial_configuration(tmp_path):
    source = tmp_path / 'test_sample.py'
    source.write_text('def test_ok():\n    assert True\n', encoding='utf-8')
    result = _run(tmp_path, [str(source)])
    assert result.returncode == 0 and '1 passed' in result.stdout
    assert 'OWG shard' not in result.stdout
    for args in (['--owg-shard-count=2'], ['--owg-shard-index=0'],
                 ['--owg-shard-count=2', '--owg-shard-index=2'],
                 ['--owg-shard-count=2', '--owg-shard-index=1']):
        result = _run(tmp_path, [*args, str(source)])
        assert result.returncode != 0, result.stdout
