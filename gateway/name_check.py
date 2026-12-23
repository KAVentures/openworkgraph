"""Say plainly when the thing a person named is not recorded, or only in a message or invitation.

A trace always holds other work from the same time, and an AI app under pressure to answer will offer it. These
statements are about recorded evidence only: they never say that something did not happen, and they hide no rows.
"""
from __future__ import annotations

import re
from typing import Any

TIME_WORDS = frozenset({
    "yesterday", "today", "tonight", "morning", "afternoon", "evening", "night", "week", "weeks", "month", "months",
    "last", "before", "after", "earlier", "recently", "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday",
})
_MONTHS = frozenset({
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
    "december",
})
# Words that ask for something rather than name it.
_ASKING = frozenset({
    "about", "again", "and", "any", "anything", "app", "apps", "are", "been", "can", "continue", "could", "did", "document",
    "documents", "does", "doing", "done", "email", "file", "files", "find", "first", "for", "from", "had", "has",
    "have", "how", "into", "many", "meeting", "message", "most", "name", "open", "opened", "openworkgraph", "our", "owg", "page",
    "please", "prepare", "prepared", "project", "resume", "review", "sent", "show", "tell", "that", "the", "their", "then", "there",
    "these", "they", "this", "time", "use", "used", "using", "was", "were", "what", "when", "where", "which", "who",
    "why", "with", "work", "worked", "working", "write", "wrote", "you", "your",
})
_WORD = re.compile(r"[^\W_][\w-]{2,}")
_MESSAGE_APPS = re.compile(
    r"\b(outlook|gmail|thunderbird|(?:apple |proton ?)?mail|calendar|teams|slack|discord|whatsapp|signal|telegram|"
    r"messages|zoom|webex|google chat)\b", re.I)
_FILE_NAME = re.compile(r"\w\.[a-z][a-z0-9]{1,4}\b", re.I)
MAX_NAMES = 3


def named_words(question: str) -> tuple[list[str], bool]:
    """The words that name something, and whether each does so by itself.

    A word capitalised inside the sentence or holding a digit is a name by itself. The plain words of a short search
    phrase only name something together. A sentence with neither gives nothing, so nothing is said about it."""
    names, others = [], []
    for found in _WORD.finditer(question):
        word, before = found[0], question[:found.start()].rstrip()
        plain = word.casefold()
        if plain in TIME_WORDS | _MONTHS | _ASKING or plain.isnumeric() or re.fullmatch(r"\d[\d-]*(st|nd|rd|th)?", plain):
            continue
        starts_sentence = not before or before[-1] in ".?!:"
        marked = any(c.isdigit() for c in word) or (word[0].isupper() and not starts_sentence)
        (names if marked else others).append(plain)
    if names:
        return list(dict.fromkeys(names))[:MAX_NAMES], True
    size = len(_WORD.findall(question))
    phrase = list(dict.fromkeys(others)) if size <= 4 and (len(others) > 1 or size == 1) else []
    return (phrase if len(phrase) <= MAX_NAMES else []), False


def ascii_part(word: str) -> str:
    """The longest part a case-insensitive database search finds in any spelling: SQLite folds only ASCII letters."""
    part = max(re.findall(r"[ -~]+", word), key=len, default="")
    return part if len(part) >= 3 else ""


def _is_message(row: dict[str, Any], title: str) -> bool:
    """Seen in a mail, calendar, chat or meeting app, and the title is not a file's name."""
    where = " ".join(str(row.get(key) or "") for key in ("app", "page_host")) + " " + title.rsplit(" - ", 1)[-1]
    return bool(_MESSAGE_APPS.search(where)) and not _FILE_NAME.search(title)


def name_check(matches: dict[str, list[tuple[dict[str, Any], str]] | None], *,
               searched: str, each: bool = True) -> dict[str, Any] | None:
    """``matches``: for each word, every row that matched it anywhere, with its title; None if not all were read.

    Nothing is said about a word whose match is outside the title: the title may be redacted, or a file's path or
    a page may name it. Without ``each`` the words name one thing, so they must all have the same result.
    """
    missing, only_messages = [], []
    for word, rows in matches.items():
        if rows is None:
            continue
        if not rows:
            missing.append(word)
        elif all(word in title.casefold() and _is_message(row, title) for row, title in rows):
            only_messages.append(word)
    if not each:
        missing, only_messages = ([] if len(found) != len(matches) else found for found in (missing, only_messages))
    if not missing and not only_messages:
        return None
    says = []
    if missing:
        says.append(f"Nothing in {searched} names {_listed(missing)}. If the question is about that, other work shown "
                    "here is not the answer: say OpenWorkGraph has no record of it. That does not show it did not "
                    "happen.")
    if only_messages:
        says.append(f"In {searched}, the only titles that name {_listed(only_messages)} are mail, calendar, chat or meeting "
                    "titles. "
                    "That shows a message or invitation was open, not that any file was made or used for it. Work "
                    "next to it in time may be unrelated.")
    return {**({"not_found": missing} if missing else {}),
            **({"only_in_message_titles": only_messages} if only_messages else {}), "means": " ".join(says)}


def _listed(words: list[str]) -> str:
    return " or ".join(f"'{word}'" for word in words)
