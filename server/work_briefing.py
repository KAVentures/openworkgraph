"""A first-day briefing for a connected AI: the person's recurring jobs, drafted from recorded work.

Each draft says which steps recur, which checks come before something is sent or submitted, what only happens
sometimes, and what a person still has to explain. Everything is counted from stored events by fixed rules; no
model is used and nothing is stored. A draft is an observation, never a rule, a policy or permission to act.
"""
from __future__ import annotations

import hashlib
import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Iterable

from shared.core.browser_utils import is_browser_app, page_title
from shared.core.personal_chat_privacy import suppress_personal_chat_evidence
from shared.core.private_browsing import suppress_private_browsing

from .job_reasons import explain, first_seen, order_varies, waits
from .workflow_evidence import (
    _directional_clipboard_pairs, _event_matches_execution, _load, _surface_for_event, _ts,
    list_workflow_evidence_candidates,
)

FORMAT = "openworkgraph.work-briefing.v1"
MIN_RUNS, MIN_DAYS = 3, 2
USUAL, SOMETIMES = 0.6, 0.05  # share of runs that makes a step part of the job, or an occasional extra
INSIDE, INSIDE_LOOKING = 0.4, 0.6  # share of its visits an occasional step has within the job
CALL_SECONDS = 420.0  # a phone call leaves no trace: if most runs pause this long at the same point, look past it
LONG_RUN = 3  # a run counts for at most this many times the usual length in the total
HABIT_RUNS, HABIT_SHARE = 5, 0.9  # a habit needs this many runs, and holds in at least this share of them
SAME_WORDING = 0.4  # a word seen in this share of runs is part of the job; the rest is that case's detail
CHANGING, MAX_ALIKE = 4, 200  # different words in one place that make it a detail; titles compared for that
FAMILIAR = 5  # visits before a word that has alternatives counts as wording at all
WEEKLY = 4  # enough visits if its button is on no other page: once a week, for a month
MAX_JOBS, MAX_STEPS, MAX_EXTRAS = 12, 12, 4
NEAR_SECONDS, NEAR_VISITS = 120.0, 8  # how far beyond a run its first and last steps are looked for
REGULAR_SECONDS, REGULAR_DAYS = 300, 3
# The first word of a button. Other languages are partly covered, so an unmarked step may still change something.
OUTWARD = re.compile(r"\W*(?:send|submit|post|pay|approve|reject|publish|delete|remove|place|transfer|book|sign|release|"
                     r"refund|confirm|merge|deploy|invite|share|save|log|create|update|"
                     r"senden|absenden|buchen|bezahlen|freigeben|löschen|speichern|bestätigen|enviar|pagar|aprobar|"
                     r"envoyer|payer|approuver|skicka|bokför|betala|godkänn)\b", re.I)
# A name that was replaced on recording, like PERSON_60B04A, is one word: that case's detail.
_WORD = re.compile(r"[A-Z]+_[0-9A-F]{6,12}(?![^\W_])|[^\W_]+(?:[-'’.@][^\W_]+)*", re.UNICODE)
_NAME = "person_000000"  # stands for a name that was not replaced
_REPLACED = re.compile(r"[a-z]+_[0-9a-f]{6,12}", re.I)
_SUFFIX = re.compile(r"\s[-–—|·]\s[^-–—|·]{1,40}$")
_FILE_TYPE = re.compile(r"\.(xlsx?|xlsm|csv|docx?|pptx?|pdf|txt|md|numbers|pages|key)\b", re.I)


def work_briefing(*, since: str | None = None, until: str | None = None, source_event_limit: int = 25_000) -> dict[str, Any]:
    limit = max(1, min(int(source_event_limit), 100_000))
    # Aggregating drops the fields these exclusions are recognised by, so they apply to the events first.
    raw = suppress_private_browsing(suppress_personal_chat_evidence(_load(limit=limit, since=since, until=until)))
    # The desktop and the browser extension name the same page differently. Unmatched, every page looks like two steps.
    raw = [{**event, "window_title": page_title(str(event.get("window_title") or ""))}
           if is_browser_app(str(event.get("app") or "")) else event for event in raw]
    human = [event for event in raw if event.get("source") != "agent" and event.get("app") != "Excluded"
             and _ts(event.get("observed_at")) is not None]
    human.sort(key=lambda event: _ts(event["observed_at"]))
    clusters = list_workflow_evidence_candidates(
        min_runs=MIN_RUNS, rank_by_navigation=True, _raw_events=raw, _clusters_with_runs=True)["candidate_clusters"]
    sites = _sites(human)
    wording = _Wording(human, sites)
    # Private apps stay unnamed, but the time in them is known, so the step after one is still found.
    hidden = sorted((_ts(event["observed_at"]), float(event.get("duration_seconds") or 0)) for event in raw
                    if event.get("app") == "Excluded" and _ts(event.get("observed_at")) is not None)
    jobs, more = _jobs(human, clusters, wording, sites, hidden)
    known = {window for job in jobs for window in job.pop("_windows")}
    days = {_day(event) for event in human}
    regular, single = _outside_jobs(human, known, wording, sites)
    return {
        "format": FORMAT,
        "status": "ready" if jobs or regular else "too_early",
        "based_on": {
            "events": len(human), "active_days": len(days),
            "from": human[0]["observed_at"] if human else None, "until": human[-1]["observed_at"] if human else None,
            "older_work_not_read": len(raw) >= limit},
        "main_apps": _main_apps(human, sites),
        "jobs": jobs, "more_jobs_not_shown": more, "counts_are_minimums": True,
        "regular_activities": regular,
        "recent_one_off_work": single,
        **({} if jobs or regular else {"what_is_missing": (
            f"No job was seen at least {MIN_RUNS} times on {MIN_DAYS} days yet. It fills in by itself while recording "
            "is on; days of normal work are usually enough. Until then, ask the person.")}),
        "derived": True, "authoritative": False, "permission_to_act": False,
        "canonical_evidence_tool": "get_workflow_trace",
    }


# ------------------------------------------------------------------ jobs

def _jobs(human: list[dict[str, Any]], clusters: list[dict[str, Any]], wording: _Wording,
          sites: _Sites, hidden: list[tuple[float, float]]) -> tuple[list[dict[str, Any]], int]:
    times = [_ts(event["observed_at"]) for event in human]
    mixed = {row["candidate_cluster_id"] for row in clusters if row.get("possibly_interleaved_of")}
    candidates = [row for row in clusters if row.get("actor_kind") == "human"]
    candidates.sort(key=lambda row: (-int(row["execution_count"]), str(row["candidate_cluster_id"])))
    people: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in human:
        people[str(event.get("actor_id") or event.get("device_id") or "")].append(event)
    history = [_moves(events, wording, sites) for events in people.values()]
    for part in history:
        for visit, following in zip(part["visits"], part["visits"][1:]):
            between = hidden[bisect_left(hidden, (visit["until_stamp"], 0)):bisect_left(hidden, (following["stamp"], 0))]
            visit["hidden_after"] = sum(seconds for _stamp, seconds in between)
            # A page can be private on screen and still have its button noted. Then the hidden time is that page.
            visit["private_after"] = bool(between) and visit["on_screen"] and following["on_screen"]
    same = _same_page(history)
    for part in history:
        _rename(part, same)
    seen_names = first_seen(history)
    drafts: list[tuple[bool, dict[str, Any]]] = []
    known: set[tuple[str, str, str]] = set()
    described: list[set[tuple[str, str, str]]] = []
    for row in candidates:
        interleaved = set() if row["candidate_cluster_id"] in mixed else set(row.get("possibly_interleaved_execution_ids") or [])
        runs = [run for run in row["_runs"] if run.get("execution_id") not in interleaved]
        parts = [_moves([event for event in human[bisect_left(times, _ts(run["started_at"]) - 0.001):
                                                  bisect_right(times, _ts(run["ended_at"]) + 0.001)]
                         if _event_matches_execution(event, run)], wording, sites) for run in runs]
        for part in parts:
            _rename(part, same)
        waiting = [parts]
        while waiting:
            parts = waiting.pop()
            job = _job(parts, history, wording, seen_names)
            if job is None:
                waiting.extend(_split(parts))
                continue
            # Runs are grouped by the programs they use, so one group can hold two jobs: mail, sheet, website is both
            # taking an order and changing a price. The runs that share at most one window with this job may be another.
            others = [run for run in parts
                      if len({(visit["surface"], visit["title"]) for visit in run["visits"]} & job["_windows"]) < 2]
            if 0 < len(others) < len(parts):  # without them its steps and counts are its own
                job = _job([run for run in parts if run not in others], history, wording, seen_names) or job
            drafts.append((row["candidate_cluster_id"] in mixed, job))
            if len(others) < len(parts):
                waiting.append(others)
    # The most repeated and then the fullest comes first, so a piece of a job is compared with the whole job and not the
    # other way round. What may be two jobs done at the same time is only a hint: if it is, those two were seen more often
    # and it is dropped. If not, it is a job of its own, such as one with two buttons that send something.
    drafts.sort(key=lambda item: (-item[1]["times_seen"], item[0], -len(item[1]["_steps"])))
    jobs: list[dict[str, Any]] = []
    for _mixed, job in drafts:
        steps = job.pop("_steps")
        # Only looking at a window where another job presses something is a piece of that job too.
        pieces = {step for step in steps if step in known or (not step[2] and step[:2] in {key[:2] for key in known})}
        if 2 * len(pieces) >= len(steps) or any(other <= steps for other in described):
            continue  # mostly pieces of jobs already described, or such a job with other things in between
        described.append(steps)
        known |= steps | job.pop("_extras")
        jobs.append(job)
    seen: Counter[str] = Counter()
    for job in jobs:
        seen[job["draft_id"]] += 1
        if seen[job["draft_id"]] > 1:
            job["draft_id"] += f"-{seen[job['draft_id']]}"
    return jobs[:MAX_JOBS], max(0, len(jobs) - MAX_JOBS)


def _split(runs: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Two jobs in one group can hide each other: neither is in most runs. What is sent most often tells them apart."""
    sent = Counter(key for run in runs for key in {(visit["surface"], visit["title"], visit["label"])
                                                   for visit in run["visits"] if visit["sends"]})
    for key, count in sent.most_common(1):
        if MIN_RUNS <= count < len(runs):
            parts: tuple[list, list] = ([], [])
            for run in runs:
                parts[any((visit["surface"], visit["title"], visit["label"]) == key for visit in run["visits"])].append(run)
            return list(parts)
    return []


def _same_page(history: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    """"Ticket … (Urgent)" and "Ticket …" with the same button pressed are one step; the extra word is that case's."""
    titles: dict[tuple[str, str], set[str]] = defaultdict(set)
    for part in history:
        for visit in part["visits"]:
            if visit["label"]:
                titles[(visit["surface"], visit["label"])].add(visit["title"])
    same: dict[tuple[str, str], str] = {}
    for (surface, _label_), found in titles.items():
        words = {title: Counter(word.casefold() for word in _WORD.findall(title)) for title in found}
        for title, mine in words.items():
            shorter = [other for other, theirs in words.items() if "…" in other and len(theirs) >= 2 and theirs < mine]
            if shorter:
                same[(surface, title)] = min(shorter, key=lambda other: (sum(words[other].values()), other))
    return same


def _rename(part: dict[str, Any], same: dict[tuple[str, str], str]) -> None:
    for visit in part["visits"]:
        visit["title"], visit["full"] = same.get((visit["surface"], visit["title"]), visit["title"]), visit["title"]


def _moves(events: list[dict[str, Any]], wording: _Wording, sites: _Sites) -> dict[str, Any]:
    """The windows visited in order, each with the last thing pressed in it."""
    visits: list[dict[str, Any]] = []
    for event in events:
        kind, title = str(event.get("event_type") or ""), _clean(event.get("window_title"))
        if not title or kind.startswith("clipboard_"):
            continue
        surface, stamp = _surface(event, sites), _ts(event["observed_at"])
        if not visits or (visits[-1]["surface"], visits[-1]["raw"]) != (surface, title):
            visits.append({"surface": surface, "raw": title, "title": wording.general(surface, title), "label": "",
                           "sends": False, "at": event["observed_at"], "stamp": stamp, "day": _day(event), "on_screen": False})
        visits[-1].update(until=event["observed_at"], until_stamp=stamp,
                          left=max(visits[-1].get("left", 0.0), stamp + float(event.get("duration_seconds") or 0)),
                          on_screen=visits[-1]["on_screen"] or not kind.startswith("browser_"))
        label = _label(event)
        if label:
            if visits[-1]["label"] not in ("", label):  # a second button on the same page is a step of its own
                visits.append({**visits[-1], "at": event["observed_at"], "stamp": stamp})
            visits[-1].update(label=label, sends=kind == "browser_submit" or bool(OUTWARD.match(label)))
    copy_times = [(_ts(paste["observed_at"]), pair) for source, paste in _directional_clipboard_pairs(events)
                  if (pair := (_surface(source, sites), _surface(paste, sites)))[0] != pair[1]]
    return {"visits": visits, "copies": {pair for _stamp, pair in copy_times}, "copy_times": copy_times,
            "day": _day(events[0]) if events else "", "since": events[0]["observed_at"] if events else None,
            "until": events[-1]["observed_at"] if events else None,
            "seconds": _length(visits)}


def _length(visits: list[dict[str, Any]]) -> float:
    """Until the last window was left, not until it was opened."""
    return max(visit["left"] for visit in visits) - visits[0]["stamp"] if visits else 0.0


class _Sites(dict):
    """The site by window title, and each event's place once it was worked out."""

    def __init__(self) -> None:
        super().__init__()
        self.places: dict[int, str] = {}  # by id(): the events live as long as one briefing takes


def _sites(events: list[dict[str, Any]]) -> _Sites:
    """Which site a browser window showed: only the browser extension's own events know it."""
    found = _Sites()
    for event in events:
        if str(event.get("event_type") or "").startswith("browser_"):
            found.setdefault(str(event.get("window_title") or ""), _surface_for_event(event))
    return found


def _surface(event: dict[str, Any], sites: _Sites) -> str:
    place = sites.places.get(id(event))
    if place is None:
        place = sites.get(str(event.get("window_title") or "")) if is_browser_app(str(event.get("app") or "")) else None
        place = sites.places[id(event)] = _surface_for_event(event) if place is None else place
    return place


def _job(runs: list[dict[str, Any]], history: list[dict[str, Any]], wording: _Wording,
         seen_names: dict[str, float]) -> dict[str, Any] | None:
    runs = [run for run in runs if run["visits"]]
    if len(runs) < MIN_RUNS or len({run["day"] for run in runs}) < MIN_DAYS:
        return None
    window_words = _shared_words(((visit["surface"], visit["title"]) for visit in run["visits"]) for run in runs)
    label_words = _shared_words(((visit["surface"], visit["label"]) for visit in run["visits"]) for run in runs)

    keys: dict[tuple[str, str, str], tuple[str, str, str]] = {}

    def key_of(visit: dict[str, Any]) -> tuple[str, str, str]:
        surface = visit["surface"]
        asked = surface, visit["title"], visit["label"]
        if asked in keys:
            return keys[asked]
        # An app the grouped runs never used has no wording of its own yet; the whole history gives it one.
        window = _pattern(visit["title"], window_words[surface]) if surface in window_words else visit["title"]
        label = _pattern(visit["label"], label_words[surface]) if surface in label_words else visit["label"]
        keys[asked] = surface, window, label
        return keys[asked]

    sequences = [_sequence(run["visits"], key_of) for run in runs]
    support = Counter(key for sequence in sequences for key in set(sequence))
    usual = {key for key, count in support.items() if count / len(runs) >= USUAL and key[1]}
    if len(usual) < 2:
        return None
    place = {key: median(_first(sequence, key) for sequence in sequences if key in sequence) for key in usual}
    steps = sorted(usual, key=lambda key: (place[key], key))
    # The groups hold similar runs only, so a run with an exception in it is usually missing. Now that the steps are
    # known, look for them everywhere.
    pressed_on: dict[tuple[str, str], set[str]] = defaultdict(set)
    for part in history:
        for visit in part["visits"]:
            if visit["label"]:
                pressed_on[(visit["surface"], visit["label"])].add(visit["title"])
    in_steps, visited = key_of, Counter((visit["surface"], visit["title"]) for part in history for visit in part["visits"])

    def key_of(visit: dict[str, Any]) -> tuple[str, str, str]:
        """An occasional step in an app the job uses anyway is too rare for its words to count as the job's own.
        A window known from the whole history keeps its name, or nobody could tell which step it is."""
        key = in_steps(visit)
        # The same button on differently named pages means the name is one case's, such as "Contoso lead".
        enough = WEEKLY if len(pressed_on[(visit["surface"], visit["label"])]) == 1 else FAMILIAR
        if key in usual or visited[(visit["surface"], visit["title"])] < enough:
            return key
        return visit["surface"], visit["title"], visit["label"]

    pressed = {key for run in runs for visit in run["visits"] if visit["sends"] and (key := in_steps(visit)) in usual}
    limit, whole = max(1800.0, 4 * median(run["seconds"] for run in runs)), False
    for _again in range(2):  # a group can start out as a piece of the job; once it is whole, look for it again
        core = _without_passers_by(runs, steps, key_of, wording)
        kept, found = _not_in_every_case(history, core, pressed, in_steps, limit)
        if len(found) < HABIT_SHARE * len(runs) or (_again and len(found) <= len(runs)):
            break  # one oddly named case must not stand in the way, but losing more of them would be worse
        runs, whole = found, True
        # What is mostly open at other times stays a step only if nearly every one of all these runs has it.
        held = Counter(key for run in runs for key in {key_of(visit) for visit in run["visits"]})
        steps = [key for key in steps if key in kept or (key not in core and held[key] >= USUAL * len(runs))]
        steps = _with_ends(runs, steps, key_of, wording)
        usual = set(steps)
        pressed = {key for run in runs for visit in run["visits"] if visit["sends"] and (key := in_steps(visit)) in usual}
    if whole:
        _with_tails(runs, steps, key_of, wording)
    sequences = [_sequence(run["visits"], key_of) for run in runs]
    support = Counter(key for sequence in sequences for key in set(sequence))
    total, usual_seconds = len(runs), median(run["seconds"] for run in runs)
    sends: Counter[tuple[str, str, str]] = Counter()
    seen: Counter[tuple[str, str, str]] = Counter()
    raw_titles: dict[tuple[str, str, str], set[tuple[str, str]]] = defaultdict(set)
    for run in runs:
        for visit in run["visits"]:
            key = key_of(visit)
            seen[key] += 1
            sends[key] += visit["sends"]
            raw_titles[key].add((visit["surface"], visit["raw"]))
    outward = [key for key in steps if 2 * sends[key] >= seen[key] > 0]
    copies = Counter(pair for run in runs for pair in run["copies"])
    everywhere = {key: sum(wording.visits[title] for title in titles) for key, titles in raw_titles.items()}
    if not _belongs_together(usual, outward, seen, raw_titles, wording):
        return None
    extras, extra_keys, unnamed = _extras(
        [sequence + [steps[-1]] if run.get("tail") else sequence for run, sequence in zip(runs, sequences)],
        everywhere, usual, sends, total)
    left = waits(runs, history, usual | {item["_key"] for item in extras}, key_of, _say)
    name = _name(steps, outward)
    examples = sorted(runs, key=lambda run: str(run["since"]), reverse=True)[:3]
    varying = order_varies(sequences, steps, outward)
    reasons = explain(runs, sequences, [item["_key"] for item in extras], varying, key_of, seen_names, _say)
    extras = [{**{name: value for name, value in item.items() if name != "_key"}, **reasons.get(item["_key"], {})} for item in extras]
    questions = [f"In {item['runs']} of {total} runs there was also: {item['step']}. " + (
        f"{item['when']} Is that the reason?" if item.get("found_in_recording") else "When is that needed?") for item in extras]
    if outward:
        questions.append("Which of the steps marked changes_something may be done without asking first?")
    return {
        "draft_id": "job-" + hashlib.sha256(name.casefold().encode()).hexdigest()[:12], "name": name, "status": "draft",
        "times_seen": total, "days_seen": len({run["day"] for run in runs}), "last_seen": max(str(run["until"]) for run in runs),
        "typical_minutes": round(usual_seconds / 60, 1),
        # Slow cases count, but one run left open over lunch must not decide where the time goes.
        "about_total_minutes": round(sum(min(run["seconds"], LONG_RUN * usual_seconds) for run in runs) / 60),
        "steps": [{"step": _say(key), "app": key[0], "seen_in_runs": support[key],
                   **({"changes_something": True} if key in outward else {})} for key in steps[:MAX_STEPS]],
        **({"steps_not_shown": len(steps) - MAX_STEPS} if len(steps) > MAX_STEPS else {}),
        "likely_rules": _habits(sequences, steps, outward) + [
            {"rule": f"Copy from {source} into {target}.", "held_in_runs": count, "of_runs": total}
            for (source, target), count in copies.most_common(3) if total >= HABIT_RUNS and count / total >= USUAL],
        "sometimes": extras, **({"private_app_in_runs": private} if (private := sum(
            any(visit.get("private_after") for visit in run["visits"][:-1]) for run in runs)) else {}),
        **({"unnamed_extra_in_runs": unnamed} if unnamed else {}),
        **({"continues_on_a_later_day": left} if left else {}),
        **({"order_varies": [{"step": _say(step), "came_only_after": _say(goal), "runs": after, "of_runs": count}
                             for step, goal, after, count in varying]} if varying else {}),
        "ask_the_person": questions[:MAX_EXTRAS + 1],
        "examples": [{"since": run["since"], "until": run["until"]} for run in examples],
        "_steps": usual, "_extras": extra_keys,
        "_windows": {(visit["surface"], title) for run in runs for visit in run["visits"] if key_of(visit) in usual
                     for title in (visit["title"], visit.get("full", visit["title"]))},
    }


def _sequence(visits: list[dict[str, Any]], key_of: Any) -> list[tuple[str, str, str]]:
    keys = [key_of(visit) for visit in visits]
    return [key for index, key in enumerate(keys) if not index or keys[index - 1] != key]


def _occurrences(history: list[dict[str, Any]], steps: list[tuple[str, str, str]], key_of: Any,
                 limit: float) -> list[dict[str, Any]]:
    """Every stretch from the job's first step to its last that has all its steps, whatever else is in between."""
    found = []
    for stretch in history:
        visits = stretch["visits"]
        keys = [key_of(visit) for visit in visits]
        start = 0
        while start < len(keys):
            if keys[start] != steps[0]:
                start += 1
                continue
            missing, end = set(steps), None
            for at in range(start, len(keys)):
                if visits[at]["stamp"] - visits[start]["stamp"] > limit or (
                        at > start and keys[at] == steps[0] and visits[at]["raw"] != visits[start]["raw"]):
                    break  # too long ago, or the next case began
                missing.discard(keys[at])
                if keys[at] == steps[-1] and (not missing or _comes_late(missing, visits, keys, at, steps)):
                    end = at
                    break
            if end is None:
                start += 1
                continue
            part = visits[start:end + 1]
            found.append({"visits": part, "day": part[0]["day"], "since": part[0]["at"], "until": part[-1]["until"],
                          "seconds": _length(part),
                          "copies": {pair for stamp, pair in stretch["copy_times"]
                                     if part[0]["stamp"] <= stamp <= part[-1]["until_stamp"]},
                          "before": _near(visits[max(0, start - NEAR_VISITS):start][::-1], part[0], back=True),
                          "after": (after := _near(visits[end + 1:end + 1 + NEAR_VISITS], part[-1])),
                          "resumed": _resumed(visits[end + 1 + len(after):end + 1 + len(after) + NEAR_VISITS],
                                              after, part[-1])})
            start = end + 1
    return found


def _comes_late(missing: set, visits: list[dict[str, Any]], keys: list, at: int, steps: list) -> bool:
    """Whether the one step this run lacks comes right after its last step: looked up too late."""
    if len(steps) < 3 or len(missing) > 1:
        return False
    for key, _visit in zip(keys[at + 1:], _near(visits[at + 1:at + 1 + NEAR_VISITS], visits[at])):
        if key == steps[0]:
            return False
        if key in missing:
            return True
    return False


def _without_passers_by(runs: list[dict[str, Any]], steps: list[tuple[str, str, str]], key_of: Any,
                        wording: _Wording) -> list[tuple[str, str, str]]:
    """The steps without windows that are mostly open at other times, such as the news. In a few runs they look usual."""
    here: Counter[tuple[str, str, str]] = Counter()
    titles: dict[tuple[str, str, str], set[tuple[str, str]]] = defaultdict(set)
    for run in runs:
        for visit in run["visits"]:
            key = key_of(visit)
            here[key] += 1
            titles[key].add((visit["surface"], visit["raw"]))
    core = [key for key in steps if key[2] or here[key] >= INSIDE * sum(wording.visits[title] for title in titles[key])]
    return core if len(core) >= 2 else steps


def _with_tails(runs: list[dict[str, Any]], steps: list[tuple[str, str, str]], key_of: Any, wording: _Wording) -> None:
    """Let a run go on for what sometimes follows its last step: a check done too late, a correction, a review.

    Something pressed counts if it mostly happens there; a step counts if this run did not have it yet."""
    follows: Counter[tuple[str, str, str]] = Counter()
    titles: dict[tuple[str, str, str], set[tuple[str, str]]] = defaultdict(set)
    tails = []
    for run in runs:
        tail = []
        for visit in run["after"]:
            key = key_of(visit)
            if key == steps[0]:
                break  # the next case
            tail.append((key, visit))
        tails.append(tail)
        for key in {key for key, _visit in tail if key[2] and key not in steps}:
            follows[key] += 1
        for key, visit in tail:
            titles[key].add((visit["surface"], visit["raw"]))
    own = {key for key, count in follows.items() if count >= MIN_RUNS
           and count >= INSIDE * sum(wording.visits[title] for title in titles[key])}
    for run, tail in zip(runs, tails):
        had = {key_of(visit) for visit in run["visits"]}
        reach = max((index for index, (key, _visit) in enumerate(tail) if key in own or (key in steps and key not in had)),
                    default=-1) + 1
        if reach:
            run["visits"] = run["visits"] + [visit for _key, visit in tail[:reach]]
            run.update(until=run["visits"][-1]["until"], tail=True,
                       seconds=run["visits"][-1]["until_stamp"] - run["visits"][0]["stamp"])


def _not_in_every_case(history: list[dict[str, Any]], steps: list[tuple[str, str, str]], pressed: set, key_of: Any,
                       limit: float) -> tuple[list[tuple[str, str, str]], list[dict[str, Any]]]:
    """The steps that hold for the job as a whole, and every run with them.

    A group can hold just the cases that needed an extra step. Without that step many more cases are found, so it is an
    exception. What is left must still say what the job is: three steps, and something sent if anything was."""
    found = _occurrences(history, steps, key_of, limit)
    while len(steps) > 3:
        options = []
        for step in steps:
            rest = [key for key in steps if key != step]
            if not pressed or pressed & set(rest):
                options.append((len(more := _occurrences(history, rest, key_of, limit)), rest, more))
        most, rest, more = max(options, key=lambda option: option[0], default=(0, [], []))
        if len(found) >= USUAL * most:
            break
        steps, found = rest, more
    return steps, found


def _near(visits: list[dict[str, Any]], edge: dict[str, Any], back: bool = False) -> list[dict[str, Any]]:
    """The visits next to a run, nearest first, up to the first longer break."""
    near = []
    for visit in visits:
        first, second = (visit, edge) if back else (edge, visit)
        if second["stamp"] - first["until_stamp"] - first.get("hidden_after", 0) > NEAR_SECONDS:
            break
        near.append(visit)
        edge = visit
    return near


def _resumed(visits: list[dict[str, Any]], after: list[dict[str, Any]], end: dict[str, Any]) -> list[dict[str, Any]]:
    """What came after one longer pause at the end of a run, with at most one other window in between."""
    edge = after[-1] if after else end
    if len(after) > 1 or not visits or visits[0]["stamp"] - edge["until_stamp"] > CALL_SECONDS:
        return []
    return visits[:1] + _near(visits[1:], visits[0])


def _with_ends(runs: list[dict[str, Any]], steps: list[tuple[str, str, str]], key_of: Any,
               wording: _Wording) -> list[tuple[str, str, str]]:
    """Add what nearly always comes right before or after, such as noting it in a list once it was sent.

    Grouping cuts a job where something is submitted. A window mostly used at other times, like chat, is not added."""
    if sum(bool(run["resumed"]) for run in runs) >= USUAL * len(runs):  # the pause is part of the job
        for run in runs:
            run["after"] = run["after"] + run["resumed"]
    first, last = [], []
    for side, added in (("before", first), ("after", last)):
        places: dict[tuple[str, str, str], list[int]] = defaultdict(list)
        titles: dict[tuple[str, str, str], set[tuple[str, str]]] = defaultdict(set)
        for run in runs:
            nearest: dict[tuple[str, str, str], int] = {}
            for index, visit in enumerate(run[side]):
                key = key_of(visit)
                if key not in steps and _names_something(key):
                    nearest.setdefault(key, index)
                    titles[key].add((visit["surface"], visit["raw"]))
            for key, index in nearest.items():
                places[key].append(index)
        for key, found in places.items():
            held = len(found)
            if held / len(runs) >= USUAL and held / max(1, sum(wording.visits[title] for title in titles[key])) >= INSIDE:
                added.append((median(found), key))
        added.sort()
        known = {key for _place, key in added}
        for run in runs:
            reach = max((index for index, visit in enumerate(run[side]) if key_of(visit) in known), default=-1) + 1
            extra = run[side][:reach]
            if extra:
                run["visits"] = extra[::-1] + run["visits"] if side == "before" else run["visits"] + extra
                run.update(since=run["visits"][0]["at"], until=run["visits"][-1]["until"],
                           seconds=_length(run["visits"]))
    return [key for _place, key in reversed(first)] + steps + [key for _place, key in last]


def _belongs_together(usual: set, outward: list, seen: Counter, raw_titles: dict, wording: _Wording) -> bool:
    """Whether at least two windows, or one where something is sent, are mostly used for this.

    Calendar, inbox and chat follow each other all day without being a job."""
    visits: Counter[tuple[str, str]] = Counter()
    titles: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
    for key in usual:
        visits[key[:2]] += seen[key]
        titles[key[:2]] |= raw_titles[key]
    own = {window for window, count in visits.items()
           if count / max(1, sum(wording.visits[title] for title in titles[window])) >= INSIDE}
    if len(visits) == 2 and not outward:  # two windows opened one after the other are easily a coincidence
        return all(seen_there / max(1, sum(wording.visits[title] for title in titles[window])) >= INSIDE_LOOKING
                   for window, seen_there in visits.items())
    return len(own) >= 2 or any(key[:2] in own for key in outward)


def _habits(sequences: list[list[tuple[str, str, str]]], steps: list[tuple[str, str, str]],
            outward: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
    """What was nearly always done before something was sent or submitted."""
    found = []
    for goal in outward:
        relevant = [sequence for sequence in sequences if goal in sequence]
        if len(relevant) < HABIT_RUNS:
            continue
        before = {}
        for step in steps:
            if step == goal or step in outward:
                continue
            held = sum(step in sequence[:_last(sequence, goal)] for sequence in relevant)
            if held / len(relevant) >= HABIT_SHARE:
                before[step] = held
        if before:
            found.append({"rule": f"Before “{goal[2] or goal[1]}” in {goal[0]}: " + "; ".join(map(_say, before)) + ".",
                          "held_in_runs": min(before.values()), "of_runs": len(relevant)})
    return found


def _extras(sequences: list[list[tuple[str, str, str]]], everywhere: dict, usual: set,
            sends: Counter, total: int) -> tuple[list[dict[str, Any]], set, int]:
    """Steps in the middle of some runs, their keys, and how many runs had one that is too rare to be named.

    What mostly happens at other times too, like chat, is no step of this job."""
    inside: Counter[tuple[str, str, str]] = Counter()
    betweens = []
    for sequence in sequences:
        at = [index for index, key in enumerate(sequence) if key in usual]
        if at:
            between = {key for key in sequence[at[0]:at[-1]] if key not in usual}
            inside.update(between)
            betweens.append(between)
    unnamed = {key for key, count in inside.items() if not _names_something(key) and count / everywhere[key] >= INSIDE_LOOKING}
    rows = []
    for key, count in inside.items():
        if not _names_something(key):
            continue
        # A pressed button says something was done there; just looking at a window needs more to count.
        floor, share, inside_share = (2, SOMETIMES, INSIDE) if key[2] else (3, SOMETIMES, INSIDE_LOOKING)
        if count >= floor and count / total >= share and count / max(1, everywhere[key]) >= inside_share:
            rows.append(((not sends[key], -count, key), {"_key": key, "step": _say(key), "runs": count, "of_runs": total,
                                                         **({"changes_something": True} if sends[key] else {})}))
    rows = sorted(rows, key=lambda item: item[0])[:MAX_EXTRAS]
    return [row for _order, row in rows], {order[2] for order, _row in rows}, sum(bool(unnamed & keys) for keys in betweens)


# ------------------------------------------------------------------ wording

def _day(event: dict[str, Any]) -> str:
    """The date on this computer, so an evening's work is not split at midnight elsewhere."""
    return datetime.fromtimestamp(_ts(event["observed_at"])).date().isoformat()


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())[:200]


def _label(event: dict[str, Any]) -> str:
    metadata = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
    target = metadata.get("target") if isinstance(metadata.get("target"), dict) else {}
    return _clean(target.get("label"))[:80] if str(event.get("event_type") or "").startswith(("browser_", "screen_")) else ""


class _Wording:
    """Which words of a window title belong to one case, judged over the whole history.

    Titles built alike ("Ticket 81 Anna Berg - Desk", "Ticket 90 Tom Wolf - Desk") share a frame, and a place in it
    that keeps changing holds a customer, a number or a name. Within one small job that would look constant.
    """

    def __init__(self, human: list[dict[str, Any]], sites: _Sites):
        self.visits: Counter[tuple[str, str]] = Counter()
        self._names: set[tuple[str, ...]] = set()
        titles: dict[tuple[str, str], None] = {}
        previous = None
        for event in human:
            title = _clean(event.get("window_title"))
            if not title or str(event.get("event_type") or "").startswith("clipboard_"):
                continue
            key = (_surface(event, sites), title)
            if key != previous:
                self.visits[key] += 1
                previous = key
            titles.pop(key, None)
            titles[key] = None  # the newest last
        self._learn(titles)
        # A name that changes from case to case in two apps is one everywhere, also where only one person was seen.
        places: dict[tuple[str, ...], set[str]] = defaultdict(set)
        for surface, title in titles:
            words, blank = self._words(title), self._blank(surface, title)
            for start in range(len(words)):
                end = start
                while end < len(words) and end in blank and words[end][0][:1].isupper() and not _has_digit(words[end][0]):
                    end += 1
                if 2 <= end - start <= 4 and (start == 0 or start - 1 not in blank):
                    places[tuple(word.casefold() for word, _at, _to in words[start:end])].add(surface)
        self._names = {name for name, surfaces in places.items() if len(surfaces) >= 2}
        if self._names:
            self._learn(titles)

    def _learn(self, titles: Iterable[tuple[str, str]]) -> None:
        self._known: dict[tuple[str, str], str] = {}
        self._alike: dict[tuple[str, int], dict[str, list[str]]] = defaultdict(dict)
        for surface, title in titles:
            words = [word.casefold() for word, _at, _to in self._words(title)]
            self._alike[(surface, len(words))][title] = words

    def _words(self, title: str) -> list[tuple[str, int, int]]:
        """The words and where they are; a known name counts as one word, like a name that was replaced on recording."""
        found = [(match.group(), match.start(), match.end()) for match in _WORD.finditer(title)]
        if not self._names:
            return found
        words, at = [], 0
        while at < len(found):
            size = next((size for size in (4, 3, 2) if tuple(word.casefold() for word, _at, _to in found[at:at + size])
                         in self._names), 0)
            words.append((_NAME, found[at][1], found[at + size - 1][2]) if size else found[at])
            at += size or 1
        return words

    def _blank(self, surface: str, title: str) -> set[int]:
        words = [word.casefold() for word, _at, _to in self._words(title)]
        fixed = [place for place, word in enumerate(words) if not _has_digit(word)]
        alike = [(other, self.visits[(surface, name)]) for name, other in
                 list(self._alike[(surface, len(words))].items())[-MAX_ALIKE:]
                 if 2 * sum(words[place] == other[place] for place in fixed) >= max(2, len(fixed))]

        def one_case(place: int, word: str) -> bool:
            values = {other[place] for other, _visits in alike}
            rare = sum(visits for other, visits in alike if other[place] == word) < FAMILIAR
            return (len(values) > 1 and rare) or (
                len(values) >= CHANGING and 2 * sum(other[place] == word for other, _visits in alike) < len(alike))

        return {place for place, word in enumerate(words) if _has_digit(word) or one_case(place, word)}

    def general(self, surface: str, title: str) -> str:
        """The title with the words of one case blanked out."""
        if (surface, title) not in self._known:
            shown, blank = title, self._blank(surface, title)
            for place, (_word, start, end) in reversed(list(enumerate(self._words(title)))):
                if place in blank:
                    shown = shown[:start] + "…" + shown[end:]
            self._known[(surface, title)] = _join_gaps(shown)
        return self._known[(surface, title)]


def _has_digit(word: str) -> bool:
    return any(letter.isdigit() for letter in word) or bool(_REPLACED.fullmatch(word))


def _join_gaps(text: str) -> str:
    return re.sub(r"…(?:[^\w…]*…)+[)\]”]*", "…", text).strip()


def _shared_words(runs: Iterable[Iterable[tuple[str, str]]]) -> dict[str, set[str]]:
    """Per app, the words that return in run after run: a job's own wording and not one case's details."""
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    used: Counter[str] = Counter()
    for run in runs:
        texts = list(run)
        used.update({surface for surface, _text in texts})
        seen = {(surface, word.casefold()) for surface, text in texts for word in _WORD.findall(text)}
        for surface, word in seen:
            counts[surface][word] += 1
    # Against the runs that used this app, so a step that is only sometimes needed keeps its name.
    return defaultdict(set, {surface: {word for word, count in words.items() if count >= max(2, used[surface] * SAME_WORDING)}
                             for surface, words in counts.items()})


def _pattern(text: str, shared: set[str]) -> str:
    shown = _WORD.sub(lambda match: match.group() if match.group().casefold() in shared else "…", text)
    shown = _join_gaps(shown)
    return shown if _WORD.search(shown) else ""


def _names_something(key: tuple[str, str, str]) -> bool:
    """“… - Excel” says only which app it was, unless a button says more."""
    return bool(key[2] or _WORD.search(_FILE_TYPE.sub("", _SUFFIX.sub("", key[1]))))


def _say(key: tuple[str, str, str]) -> str:
    surface, window, label = key
    named = any(word in window.casefold() for word in _WORD.findall(surface.casefold().replace(".", " "))
                if len(word) > 2 and word not in {"com", "www", "app"})
    app = "" if named else f" ({surface})"
    return f"{window}{app}" + (f" → “{label}”" if label else "")


def _name(steps: list[tuple[str, str, str]], outward: list[tuple[str, str, str]]) -> str:
    """The window where the work is committed names a job better than the mail that started it."""
    ranked = sorted(outward or steps, key=lambda key: ("…" in key[1], steps.index(key)))
    name = _SUFFIX.sub("", ranked[0][1])
    return " ".join(_FILE_TYPE.sub("", name).split()).strip(" -–—|·:,")[:80] or ranked[0][0]


def _first(sequence: list, key: Any) -> float:
    return sequence.index(key) / max(1, len(sequence) - 1)


def _last(sequence: list, key: Any) -> int:
    return len(sequence) - 1 - sequence[::-1].index(key)


# ------------------------------------------------------------------ everything else

def _outside_jobs(human: list[dict[str, Any]], known: set[tuple[str, str]], wording: _Wording,
                  sites: _Sites) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Documents worked on again and again, and longer recent work that belongs to no recurring job."""
    seconds: dict[str, Counter[str]] = defaultdict(Counter)
    apps: dict[str, Counter[str]] = defaultdict(Counter)
    last: dict[str, str] = {}
    for event in human:
        title = _clean(event.get("window_title"))
        spent = float(event.get("duration_seconds") or 0)
        if not title or spent <= 0 or (surface := _surface(event, sites), wording.general(surface, title)) in known:
            continue
        stem = _FILE_TYPE.sub("", _SUFFIX.sub("", title)).strip()
        seconds[stem][_day(event)] += spent
        apps[stem][surface] += spent
        last[stem] = str(event["observed_at"])
    regular, single = [], []
    newest = _ts(human[-1]["observed_at"]) if human else 0
    for stem, by_day in seconds.items():
        worked = [value for value in by_day.values() if value >= REGULAR_SECONDS]
        row = {"title": stem, "apps": [app for app, _ in apps[stem].most_common(3)], "last_seen": last[stem],
               "typical_minutes": round(median(worked or [0]) / 60, 1)}
        if len(worked) >= REGULAR_DAYS:
            dates = sorted(datetime.fromisoformat(day) for day, value in by_day.items() if value >= REGULAR_SECONDS)
            gaps = [(later - earlier).days for earlier, later in zip(dates, dates[1:])]
            regular.append({**row, "days_seen": len(worked), "usual_days_between": round(median(gaps), 1)})
        # Something glanced at on many days is background, not a piece of work.
        elif worked and len(by_day) <= 2 and newest - _ts(last[stem]) <= timedelta(days=3).total_seconds():
            single.append(row)
    regular.sort(key=lambda row: (-row["days_seen"], row["title"]))
    single.sort(key=lambda row: row["last_seen"], reverse=True)
    return regular[:6], single[:5]


def _main_apps(human: list[dict[str, Any]], sites: _Sites) -> list[dict[str, Any]]:
    spent: Counter[str] = Counter()
    for event in human:
        if event.get("app") in ("Unknown", "Excluded", "Away"):
            continue  # no app was read then, or the person keeps it out
        spent[_surface(event, sites)] += max(0.0, float(event.get("duration_seconds") or 0))
    total = sum(spent.values())
    return [{"app": app, "share_of_time": round(value / total, 2)} for app, value in spent.most_common(6) if value] if total else []


__all__ = ["FORMAT", "work_briefing"]
