"""One rule for the short structural labels used across process design.

Activity names, step labels and review conditions are shown as entered and
travel into BPMN, CSV, JSON and agent-starter exports. They must be short and
inert, but they need not be English: "Rechnung prüfen", "Vérifier la facture"
and "請求書を確認" are as structural as "Check invoice".

A label starts with a letter and continues with letters, combining marks or
digits from any script, plus space, underscore and hyphen. Punctuation,
markup characters, line breaks, tabs and invisible formatting characters
(bidirectional overrides, zero-width joiners) are refused, as before.

The dashboard mirrors this rule as
``/^\\p{L}[\\p{L}\\p{M}\\p{N} _-]{0,63}$/u``; keep the two in step.
"""
from __future__ import annotations

import unicodedata

MAX_LENGTH = 64
_EXTRA = frozenset(" _-")


def is_structural_label(value: object, *, max_length: int = MAX_LENGTH) -> bool:
    """True when ``value`` is a short structural label (see module docstring).

    Callers decide whether to strip input first; this check never trims.
    """
    if not isinstance(value, str) or not 1 <= len(value) <= max_length:
        return False
    if not unicodedata.category(value[0]).startswith("L"):
        return False
    for char in value[1:]:
        if char in _EXTRA:
            continue
        if unicodedata.category(char)[0] not in "LMN":
            return False
    return True


def structural_text(value: str) -> str:
    """Replace every character a structural label refuses with a space.

    Letters and digits from any script survive ("Rechnung prüfen" stays
    readable); punctuation, markup and invisible formatting become spaces.
    The result is not trimmed or length-checked.
    """
    return "".join(
        char if char in _EXTRA or unicodedata.category(char)[0] in "LMN" else " "
        for char in value
    )
