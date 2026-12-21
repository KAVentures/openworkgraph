"""Plain spellings for detection, so Unicode variants cannot hide a name or a number.

Window titles and captured text often contain characters that look the same
as, or are spaced like, plain ones: a non-breaking space or tab inside a name,
a non-breaking hyphen in a personal identity number (Word's Ctrl+Shift+-),
French-style non-breaking spaces between card digits, fullwidth letters and
digits from East Asian input methods, decomposed accents from macOS file
names, or a zero-width space. Detectors look at a plain copy instead.

Text in which nothing is found is returned exactly as typed. When something
is found, the plain copy is returned with the finding replaced, so only these
spacing and width variants change.

Look-alike letters from other scripts (a Cyrillic "а" in "Anna") are not
folded: that would turn real words in those scripts into names.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

_INVISIBLE = "\u200b\u2060\u00ad\ufeff"
# Fullwidth ASCII (U+FF01..U+FF5E) and the ideographic space.
_TABLE = {**dict.fromkeys(map(ord, _INVISIBLE), None),
          **{code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)}}
_SPACING = "[ \\t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]"
# Between two letters or two digits, any run of spacing becomes one space, so
# indentation and aligned columns elsewhere stay as they are.
_LETTER_GAP = re.compile(rf"(?<=[^\W\d_]){_SPACING}+(?=[^\W\d_])")
_DIGIT_GAP = re.compile(rf"(?<=\d){_SPACING}+(?=\d)")
# Hyphen-like characters between digits: hyphen, non-breaking hyphen, figure
# dash, minus and small hyphen-minus. En and em dashes are left alone: between
# digits they usually mark a range ("2024\u20132025", "9:00\u201317:00").
_DIGIT_DASH = re.compile("(?<=\\d)[\u2010-\u2012\u2212\ufe63](?=\\d)")
# A card number grouped with en or em dashes ("4111\u20131111\u20131111\u20131111")
# is not a range: three or more dashes join four-digit groups.
_CARD_DASHES = re.compile("(?<![\\d\u2013\u2014-])\\d{4}(?:[\u2013\u2014]\\d{4}){2,3}[\u2013\u2014]\\d{1,7}(?![\\d\u2013\u2014])")
# URL-encoded spaces between words ("Anna%20Svensson", "Anna+Svensson").
_ENCODED_SPACE = re.compile("(?<=[^\\W\\d_])(?:%20|\\+)(?=[^\\W\\d_])")
# Ideographic full stops inside an ASCII address ("example\u3002com").
_ADDRESS_DOT = re.compile("(?<=[A-Za-z0-9])[\u3002\uff61](?=[A-Za-z])")


def _single_space(match: re.Match[str]) -> str:
    return " "


def _plain_card_dashes(match: re.Match[str]) -> str:
    return re.sub("[\u2013\u2014]", "-", match.group())


def plain_for_detection(text: str) -> str:
    """The same text with spacing, invisible, width and digit variants made plain."""
    if text.isascii() and "\t" not in text and "  " not in text and "%20" not in text and "+" not in text:
        return text
    if "%20" in text or "+" in text:
        text = _ENCODED_SPACE.sub(_single_space, text)
    if not text.isascii():
        text = unicodedata.normalize("NFC", text).translate(_TABLE)
        if not text.isascii():
            text = "".join(
                str(unicodedata.digit(ch)) if not ch.isascii() and unicodedata.category(ch) == "Nd" else ch
                for ch in text
            )
            text = _ADDRESS_DOT.sub(".", _DIGIT_DASH.sub("-", text))
            text = _CARD_DASHES.sub(_plain_card_dashes, text)
    text = _DIGIT_GAP.sub(_single_space, text)
    return _LETTER_GAP.sub(_single_space, text)


def detect_on_plain(text: str, detect: Callable[[str], str]) -> str:
    """Run ``detect`` on the plain copy; keep ``text`` as typed when nothing changes."""
    plain = plain_for_detection(text)
    if plain == text:
        return detect(text)
    out = detect(plain)
    return text if out == plain else out
