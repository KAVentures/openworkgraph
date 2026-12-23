"""Read-only path separation for retained private pilot artifacts.

Resolve each candidate and protected path once per check. Compare exact
identity and ancestor membership, without opening files or creating paths.
This does not prevent filesystem races after the check; callers retain
exclusive writes and independent source-byte verification.
"""
from pathlib import Path

MESSAGE = 'Review outputs and protected directories must be disjoint'


def require(condition, message):
    if not condition:
        raise ValueError(message)


class OutputTargets:
    """Explicit candidate path batch; never itself a filesystem path."""
    __slots__ = ('_paths',)

    def __init__(self, *paths):
        flat = []
        for path in paths:
            if isinstance(path, OutputTargets):
                flat.extend(path.paths)
            else:
                require(path is not None, 'Explicit candidate path required')
                flat.append(Path(path))
        require(bool(flat), 'Explicit nonempty candidate path population required')
        self._paths = tuple(dict.fromkeys(flat))

    @property
    def paths(self):
        return self._paths


def _ancestors(paths):
    found = set()
    for path in paths:
        for parent in path.parents:
            if parent in found:
                break  # every higher parent was added with it
            found.add(parent)
    return found


def disjoint_outputs(paths, protected):
    """Check every cross-population pair, allowing duplicates within either side."""
    candidates = []
    for path in paths:
        candidates.extend(path.paths if isinstance(path, OutputTargets) else (path,))
    left = {path.resolve() for path in {Path(path) for path in candidates}}
    right = {path.resolve() for path in {Path(path) for path in protected}}
    require(not (left & right or left & _ancestors(right) or right & _ancestors(left)), MESSAGE)


def disjoint_population(paths):
    """Reject exact aliases and nesting within one explicit path population."""
    resolved = [Path(path).resolve() for path in paths]
    unique = set(resolved)
    require(len(unique) == len(resolved) and not unique & _ancestors(unique), MESSAGE)
