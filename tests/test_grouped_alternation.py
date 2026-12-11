import json
import re
from pathlib import Path

from server.contextual_redaction import (
    STRONG_CUES,
    _OTHER_SCRIPT_CUES,
    WEAK_CUES,
    _HR_DOCS,
    _first_chars,
    _grouped_alternation,
    _split_alternation,
)

ROOT = Path(__file__).resolve().parents[1]


def test_first_characters_are_read_off_literal_and_optional_prefixes():
    assert _first_chars("kaution") == {"k"}
    assert _first_chars("(?:unter)?mietvertrag") == {"u", "m"}
    assert _first_chars("(?:doctor(?:'s)?|dentist|gp)\\s+appointment") == {"d", "g"}
    assert _first_chars("(?<=x)by") is None
    assert _first_chars("a?b") is None
    assert _split_alternation("a|(?:b|c)|[|]d") == ["a", "(?:b|c)", "[|]d"]


def test_grouped_alternations_match_exactly_what_the_originals_match():
    rows = [json.loads(line)["text"]
            for line in (ROOT / "tests" / "fixtures" / "redaction_eval.jsonl").read_text(encoding="utf-8").splitlines()]
    for alt in (STRONG_CUES, WEAK_CUES, _HR_DOCS, _OTHER_SCRIPT_CUES):
        original = re.compile(rf"(?<![\w])(?:{alt})(?![\w])", re.IGNORECASE)
        grouped = re.compile(rf"(?<![\w])(?:{_grouped_alternation(alt)})(?![\w])", re.IGNORECASE)
        samples = list(rows)
        # Every branch's own literal spelling, in both cases, must still match.
        for branch in _split_alternation(alt):
            literal = re.sub(r"\\s[+*]?", " ", branch)
            if re.fullmatch(r"[\w' .:-]+", literal):
                samples += [literal, literal.upper(), "Re: " + literal.capitalize() + " Anna"]
        for text in samples:
            a = [m.span() for m in original.finditer(text)]
            b = [m.span() for m in grouped.finditer(text)]
            assert a == b, (text, a, b)
