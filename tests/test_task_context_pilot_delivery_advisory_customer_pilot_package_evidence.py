"""Shared evidence paths are read exactly once per independent package pass."""
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_evidence as evidence


def artifact(path, raw):
    path.write_bytes(raw)
    path.chmod(0o600)
    return {'path': str(path), 'evidence_bytes_sha256': sha256(raw).hexdigest()}


def test_shared_path_is_read_once_then_freshly_rechecked(tmp_path, monkeypatch):
    first = artifact(tmp_path / 'a.txt', b'first')
    second = artifact(tmp_path / 'b.txt', b'second')
    calls = []
    original = evidence.batch._private_bytes

    def counted(path, limit):
        calls.append(path)
        return original(path, limit)

    monkeypatch.setattr(evidence.batch, '_private_bytes', counted)
    reader = evidence.EvidenceReadSession([tmp_path / 'protected.json'])
    assert reader({'artifacts': [first]}, []) == {first['evidence_bytes_sha256']: 5}
    assert reader({'artifacts': [first, second]}, []) == {
        first['evidence_bytes_sha256']: 5, second['evidence_bytes_sha256']: 6}
    assert reader({'artifacts': [first]}, []) == {first['evidence_bytes_sha256']: 5}
    assert len(calls) == 2
    assert reader.close() == {'distinct_evidence_path_count': 2, 'distinct_evidence_path_bytes': 11}
    assert len(calls) == 4
    with pytest.raises(ValueError):
        reader({'artifacts': [first]}, [])
    with pytest.raises(ValueError):
        reader.close()


def test_exact_path_pin_and_protected_boundaries_cannot_be_bypassed(tmp_path):
    row = artifact(tmp_path / 'a.txt', b'first')
    reader = evidence.EvidenceReadSession([tmp_path / 'protected.json'])
    reader({'artifacts': [row]}, [])
    with pytest.raises(ValueError):
        reader({'artifacts': [{**row, 'evidence_bytes_sha256': '0' * 64}]}, [])
    with pytest.raises(ValueError):
        reader({'artifacts': [row]}, [tmp_path / 'a.txt'])
    protected = artifact(tmp_path / 'protected.json', b'private')
    with pytest.raises(ValueError):
        reader({'artifacts': [protected]}, [])


def test_same_size_changed_source_refused_on_independent_close(tmp_path):
    path = tmp_path / 'a.txt'
    row = artifact(path, b'first')
    reader = evidence.EvidenceReadSession([])
    reader({'artifacts': [row]}, [])
    path.write_bytes(b'other')
    with pytest.raises(ValueError):
        reader.close()


def test_missing_index_entry_not_promoted_to_available(tmp_path):
    reader = evidence.EvidenceReadSession([])
    row = {'path': None, 'evidence_bytes_sha256': 'a' * 64}
    assert reader({'artifacts': [row]}, []) == {}
    assert reader.close()['distinct_evidence_path_count'] == 0


def test_separate_paths_for_same_digest_are_independently_read(tmp_path):
    a = artifact(tmp_path / 'a.txt', b'same')
    b = artifact(tmp_path / 'b.txt', b'same')
    reader = evidence.EvidenceReadSession([])
    reader({'artifacts': [a]}, [])
    reader({'artifacts': [b]}, [])
    assert reader.close() == {'distinct_evidence_path_count': 2, 'distinct_evidence_path_bytes': 8}


def test_per_index_budget_preserved_even_if_cached(tmp_path, monkeypatch):
    a = artifact(tmp_path / 'a.txt', b'12345')
    b = artifact(tmp_path / 'b.txt', b'67890')
    monkeypatch.setattr(evidence.custody, 'MAX_TOTAL_ARTIFACT_BYTES', 8)
    reader = evidence.EvidenceReadSession([])
    reader({'artifacts': [a]}, [])
    reader({'artifacts': [b]}, [])
    with pytest.raises(ValueError):
        reader({'artifacts': [a, b]}, [])


def test_symlink_swap_refused_at_close(tmp_path):
    path = tmp_path / 'a.txt'
    row = artifact(path, b'same')
    reader = evidence.EvidenceReadSession([])
    reader({'artifacts': [row]}, [])
    other = tmp_path / 'other.txt'
    path.rename(other)
    path.symlink_to(other)
    with pytest.raises(ValueError):
        reader.close()
