"""Bounded evidence-byte read session for one customer package reproduction.

Do not persist this cache or share it between preview, export and verify.
Every retained path/digest is checked on first access, and all distinct
paths are reread independently before a package receipt can be produced.
A cached size never authorizes another path, digest or protected boundary.
"""
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

MAX_DISTINCT_BYTES = 2 * custody.MAX_TOTAL_ARTIFACT_BYTES
MAX_DISTINCT_PATHS = 2 * custody.MAX_ARTIFACTS


def _read(path, expected):
    matrix.require(matrix.pin(expected), 'Independent private evidence byte digest required')
    matrix.require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
                   'Canonical nonsymlink private evidence file required')
    raw = batch._private_bytes(path, custody.MAX_ARTIFACT_BYTES)
    matrix.require(0 < len(raw) <= custody.MAX_ARTIFACT_BYTES and sha256(raw).hexdigest() == expected,
                   'Original declared evidence bytes differ')
    return len(raw)


class EvidenceReadSession:
    """One-use exact path/digest cache with an independent closing verification."""

    def __init__(self, protected):
        self._protected = tuple(Path(path) for path in protected)
        operator._separate(self._protected)
        self._seen = {}
        self._total = 0
        self._closed = False

    def __call__(self, index, protected):
        matrix.require(not self._closed, 'Closed package evidence session cannot be reused')
        rows = [row for row in index['artifacts'] if row['path'] is not None]
        paths = [Path(row['path']) for row in rows]
        operator._separate([*(Path(p) for p in protected), *paths])
        matrix.require(len(rows) <= custody.MAX_ARTIFACTS, 'Evidence index exceeds bounded population')
        matrix.require(len({row['evidence_bytes_sha256'] for row in rows}) == len(rows),
                       'Repeated available digest within one evidence index')
        combined = {*self._seen, *paths}
        operator._separate([*self._protected, *combined])
        matrix.require(len(combined) <= MAX_DISTINCT_PATHS, 'Package evidence path population exceeds budget')
        sizes = {}
        total = 0
        for row, path in zip(rows, paths):
            pin = row['evidence_bytes_sha256']
            if path in self._seen:
                original_pin, count = self._seen[path]
                matrix.require(original_pin == pin, 'Same private path cannot bind different evidence bytes')
            else:
                count = _read(path, pin)
                self._total += count
                matrix.require(self._total <= MAX_DISTINCT_BYTES, 'Combined private package evidence exceeds byte budget')
                self._seen[path] = (pin, count)
            total += count
            matrix.require(total <= custody.MAX_TOTAL_ARTIFACT_BYTES, 'Private evidence index exceeds byte budget')
            sizes[pin] = count
        return sizes

    def close(self):
        matrix.require(not self._closed, 'Closed package evidence session cannot be reused')
        self._closed = True
        operator._separate([*self._protected, *self._seen])
        for path, (pin, count) in self._seen.items():
            matrix.require(_read(path, pin) == count, 'Original package evidence changed during reproduction')
        return {'distinct_evidence_path_count': len(self._seen),
                'distinct_evidence_path_bytes': self._total}
