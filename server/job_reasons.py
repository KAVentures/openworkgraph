"""When a job needs an extra step, as far as the recording shows it.

"In 12 of 52 runs there was also a visa check" leaves the reason to be guessed. This compares the runs with the step to
those without it: is it always the same few customers, a word such as "Urgent" in a title, a weekday, a name never seen
before, or something looked up too late? Only what nearly always holds counts, and only when shuffled runs do not give an
answer as often. Otherwise the reply says that nothing recorded explains it. What goes together is not proof of a reason.
"""
from __future__ import annotations

import random
import re
from collections import Counter, defaultdict
from datetime import datetime
from statistics import median
from typing import Any, Callable

Key = tuple[str, str, str]
MIN_WITH = 3  # runs with the step, and runs without it
HOLDS = 0.8  # share of the runs with it that the reason covers, and of the runs with the reason that have the step
SHUFFLES, MAX_CHANCE = 200, 0.02
MAX_RUNS, MAX_NAMES = 400, 6
VARIES = 0.1
LONGEST_WAIT = 21 * 86400.0
_WORD = re.compile(r"[^\W_]+(?:[-'’.@_][^\W_]+)*", re.UNICODE)
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def names_in(raw: str, pattern: str) -> set[str]:
    """What a title says about this one case: the words its general form leaves out, without numbers."""
    general = {word.casefold() for word in _WORD.findall(pattern)}
    names, current, end = set(), [], -2
    for match in [*_WORD.finditer(raw), None]:
        word = match.group() if match else ""
        own = bool(word) and word.casefold() not in general and not word[0].isdigit()
        if current and not (own and raw[end:match.start()] == " "):
            names.add(" ".join(current))
            current = []
        if own:
            current.append(word)
            end = match.end()
    return {name for name in names if len(name) > 1}


def first_seen(history: list[dict[str, Any]]) -> dict[str, float]:
    """When each name was first in a title, over everything recorded."""
    found: dict[str, float] = {}
    for part in history:
        for visit in part["visits"]:
            for name in names_in(visit["raw"], visit["title"]):
                found[name] = min(found.get(name, visit["stamp"]), visit["stamp"])
    return found


def _late(run: list[Key], step: Key, goal: Key) -> bool | None:
    return run.index(step) > run.index(goal) if step in run and goal in run else None


def order_varies(sequences: list[list[Key]], steps: list[Key], outward: list[Key]) -> list[tuple[Key, Key, int, int]]:
    """Steps that mostly come before something is saved or sent, but in some runs only after it."""
    rows = []
    for goal in outward[:1]:
        for step in steps:
            if step in outward:
                continue
            found = [late for run in sequences if (late := _late(run, step, goal)) is not None]
            after = sum(found)
            if after >= MIN_WITH and VARIES <= after / len(found) <= 0.5:
                rows.append((step, goal, after, len(found)))
    return rows


def _facts(runs: list[dict[str, Any]], sequences: list[list[Key]], varying: list[tuple[Key, Key, int, int]], extra: Key,
           key_of: Callable[[dict[str, Any]], Key], seen: dict[str, float]) -> list[dict[str, set]]:
    begin = min(run["visits"][0]["stamp"] for run in runs)
    end = max(run["visits"][0]["stamp"] for run in runs)
    settled = begin + (end - begin) / 8  # at the start of a recording every name is new
    rows = []
    for run, sequence in zip(runs, sequences):
        names: set[str] = set()
        for visit in run["visits"]:
            if key_of(visit) != extra:  # its own window cannot explain it
                names |= names_in(visit["raw"], key_of(visit)[1])
        since = run["visits"][0]["stamp"]
        rows.append({
            "settled": {True} if since > settled else set(), "name": names, "weekday": {datetime.fromisoformat(run["day"]).weekday()},
            "new": {"new"} if any(seen.get(name, 0) >= since for name in names) else set(),
            "late": {(step, goal) for step, goal, _after, _of in varying if _late(sequence, step, goal)}})
    return rows


def _reason(facts: list[dict[str, set]], has: list[bool]) -> tuple[str, list[Any], int, int] | None:
    """The simplest fact that goes with the step: its kind, its values, the runs covered and the runs it is true of."""
    everything = list(zip(facts, has))
    for kind in ("late", "new", "weekday", "name"):
        cases = [(row, extra) for row, extra in everything if kind != "new" or row["settled"]]
        total = sum(extra for _row, extra in cases)
        if total < MIN_WITH:
            continue
        true, both = Counter(), Counter()
        for row, extra in cases:
            true.update(row[kind])
            both.update(row[kind] if extra else ())
        pure = [value for value, count in both.items() if count >= HOLDS * true[value] and (kind == "new" or true[value] > 1)]
        alone = [value for value in pure if both[value] >= HOLDS * total]
        if alone:
            pure = [max(alone, key=lambda value: (both[value], len(str(value))))]
        if kind == "name":  # "Client Nomad Club" is "Nomad Club" on another page
            pure = [value for value in pure if not any(other != value and f" {other} " in f" {value} " for other in pure)]
        chosen = set(pure)
        covered = sum(bool(row[kind] & chosen) for row, extra in cases if extra)
        if pure and len(pure) <= MAX_NAMES and covered >= HOLDS * total:
            return kind, sorted(pure, key=str), covered, sum(bool(row[kind] & chosen) for row, _extra in cases)
    return None


def explain(runs: list[dict[str, Any]], sequences: list[list[Key]], extras: list[Key], varying: list[tuple[Key, Key, int, int]],
            key_of: Callable[[dict[str, Any]], Key], seen: dict[str, float], say: Callable[[Key], str]) -> dict[Key, dict[str, Any]]:
    """For each occasional step: when it is needed, or that nothing recorded shows it."""
    found: dict[Key, dict[str, Any]] = {}
    runs, sequences = runs[-MAX_RUNS:], sequences[-MAX_RUNS:]
    for extra in extras:
        has = [extra in sequence for sequence in sequences]
        if min(sum(has), len(has) - sum(has)) < MIN_WITH:
            continue
        facts = _facts(runs, sequences, varying, extra, key_of, seen)
        reason = _reason(facts, has)
        if reason:
            shuffled, chance, rng = list(has), 0, random.Random(0)
            for _ in range(SHUFFLES):
                rng.shuffle(shuffled)
                chance += _reason(facts, shuffled) is not None
            reason = reason if chance <= MAX_CHANCE * SHUFFLES else None
        if reason is None:
            found[extra] = {"when": "Nothing recorded explains when. Ask the person.", "found_in_recording": False}
            continue
        kind, values, covered, true = reason
        total_with = sum(has)
        if kind == "late":
            step, goal = values[0]
            text = f"When {say(step)} came only after {say(goal)}. Doing it earlier may make this step unnecessary."
        elif kind == "new":
            text = "When the name in the titles had not been seen before, such as a new customer."
        elif kind == "weekday":
            text = "On " + " and ".join(_DAYS[value] for value in values) + "."
        elif len(values) == 1:
            text = f"When a title of the case says “{values[0]}”."
        else:
            text = ("Always" if covered == total_with == true else "Nearly always") + " for the same few: " + ", ".join(f"“{value}”" for value in values) + "."
        found[extra] = {"when": text, "found_in_recording": True, "explains_runs": covered, "of_runs_with_it": total_with,
                        "true_without_it": true - covered}
    return found


def waits(runs: list[dict[str, Any]], history: list[dict[str, Any]], own: set[Key],
          key_of: Callable[[dict[str, Any]], Key], say: Callable[[Key], str]) -> list[dict[str, Any]]:
    """Cases put aside and finished on a later day: a button of this job, pressed for a name whose run had ended."""
    cases = []
    for run in runs:
        names = {name for visit in run["visits"] for name in names_in(visit["raw"], key_of(visit)[1])}
        pressed = [key for visit in run["visits"] if (key := key_of(visit))[2] and key in own]
        if names and pressed:
            cases.append((run["visits"][0]["stamp"], run["visits"][-1]["until_stamp"], names, pressed))
    found: dict[tuple[Key, Key], list[float]] = defaultdict(list)
    for part in history:
        for visit in part["visits"]:
            key = key_of(visit)
            if not key[2] or key not in own or any(since <= visit["stamp"] <= until for since, until, _names, _pressed in cases):
                continue
            names = names_in(visit["raw"], key[1])
            earlier = [case for case in cases if 0 < visit["stamp"] - case[1] <= LONGEST_WAIT and names & case[2]
                       and key not in case[3]]
            if earlier:
                last = max(earlier, key=lambda case: case[1])
                found[(last[3][-1], key)].append((visit["stamp"] - last[1]) / 86400)
    return [{"after": say(after), "until": say(key), "times": len(days), "typical_days": round(median(days), 1)}
            for (after, key), days in sorted(found.items(), key=lambda item: -len(item[1]))
            if len(days) >= MIN_WITH and median(days) >= 0.5][:3]


__all__ = ["waits", "explain", "first_seen", "names_in", "order_varies"]
