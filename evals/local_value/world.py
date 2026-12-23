"""A made-up fortnight of office work, the shared drive it touched, and 24 tasks.

Everything here is invented. The same module produces the observed events OWG
receives, the shared-drive files every arm can search, and the answer key, so
the key never depends on what an OWG tool returned.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

PERSON = "Robin"
TODAY = datetime(2026, 12, 18, tzinfo=UTC)  # a Friday
NOW = TODAY.replace(hour=16, minute=30)
SEED = 20261222
INSUFFICIENT = "INSUFFICIENT"
CHECKPOINT_SECONDS = 120  # the recorder's default
AWAY_AFTER_SECONDS = 300


@dataclass
class World:
    events: list[dict[str, Any]] = field(default_factory=list)
    files: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Task:
    id: str
    kind: str  # history: only past work settles it; source: a file settles it; unknown: nothing does
    prompt: str
    answer: str
    note: str


# name -> (last modified, by whom, text). Colleagues edit shared files too, so
# "last modified" is not the same as "what Robin worked on".
FILES = {
    "Norbrook renewal terms v3.docx": ("2026-12-09", "Robin", "Norbrook renewal. Payment term: 30 days. Annual fee: 48,200 EUR. Notice period: 60 days."),
    "Norbrook renewal terms v4.docx": ("2026-12-17", "Robin", "Norbrook renewal. Payment term: 45 days. Annual fee: 46,900 EUR. Notice period: 90 days."),
    "Norbrook renewal terms v5 legal.docx": ("2026-12-18", "Mika (Legal)", "Norbrook renewal, legal comments only. Payment term: to be agreed. Annual fee: 46,900 EUR."),
    "Norbrook usage 2026.xlsx": ("2026-12-10", "Robin", "Norbrook usage by month. Total seats in November: 312."),
    "Halvard onboarding checklist.docx": ("2026-12-08", "Robin", "Halvard onboarding. Kick-off owner: Priya. Data import: week 2. Training: week 3."),
    "Halvard onboarding plan draft.docx": ("2026-12-16", "Priya", "Halvard onboarding plan. Go-live target: 19 January."),
    "Halvard data mapping.xlsx": ("2026-12-15", "Robin", "Halvard field mapping. 41 fields mapped, 6 open."),
    "Pricing model 2027.xlsx": ("2026-12-17", "Dana", "Pricing model 2027. Standard uplift: 4.5 percent. Discount cap: 12 percent."),
    "Pricing model 2027 scenario B.xlsx": ("2026-12-14", "Robin", "Pricing scenario B. Standard uplift: 3 percent. Discount cap: 15 percent."),
    "Pricing committee memo.docx": ("2026-12-16", "Robin", "Memo to the pricing committee. Recommends scenario B. Decision date: 7 January."),
    "Orsted claims export November.csv": ("2026-12-11", "Robin", "Claims export. 1,284 rows. Open claims: 57."),
    "Orsted claims export December.csv": ("2026-12-18", "Finance bot", "Claims export. 911 rows. Open claims: 63."),
    "Orsted claims reconciliation.xlsx": ("2026-12-16", "Robin", "Reconciliation. Unmatched claims: 14. Largest difference: 3,410 EUR."),
    "Kestrel incident timeline.docx": ("2026-12-15", "Robin", "Kestrel incident. Started 02:14, resolved 05:40. Root cause: expired certificate."),
    "Kestrel incident review slides.pptx": ("2026-12-17", "Tomas", "Kestrel review. Actions: 5. Owner: Tomas."),
    "Kestrel customer letter.docx": ("2026-12-15", "Robin", "Letter to customers about the Kestrel incident. Service credit: 8 percent."),
    "Supplier audit Teva Print.docx": ("2026-12-07", "Robin", "Audit of Teva Print. Result: approved with 3 remarks."),
    "Supplier audit Lumen Foods.docx": ("2026-12-14", "Robin", "Audit of Lumen Foods. Result: approved."),
    "Team budget 2027.xlsx": ("2026-12-18", "Dana", "Team budget 2027. Travel: 14,000 EUR. Tools: 22,500 EUR."),
    "Travel policy.pdf": ("2026-10-02", "HR", "Travel policy. Hotel limit: 160 EUR per night. Rail preferred under 5 hours."),
}

APP = {"docx": "Word", "xlsx": "Excel", "csv": "Excel", "pptx": "PowerPoint", "pdf": "Preview"}
NOISE = [
    ("Slack", "Slack - #general"), ("Slack", "Slack - #sales-ops"), ("Slack", "Slack - Dana"),
    ("Outlook", "Inbox - Outlook"), ("Outlook", "Calendar - Outlook"), ("Chrome", "Team wiki - Chrome"),
    ("Chrome", "Expense tool - Chrome"), ("Chrome", "News - Chrome"), ("Outlook", "RE: Lunch on Friday - Outlook"),
    ("Outlook", "Halden audit invitation - Outlook"), ("Chrome", "Train times - Chrome"),
]

# Robin's work, in order: (day, start, minutes, file or (app, title)).
SCRIPT: list[tuple[int, str, int, Any]] = [
    (7, "09:10", 70, "Supplier audit Teva Print.docx"),
    (7, "13:20", 40, "Team budget 2027.xlsx"),
    (8, "09:05", 80, "Halvard onboarding checklist.docx"),
    (8, "11:00", 25, ("Chrome", "Halvard - Account - Salesforce")),
    (8, "14:00", 50, "Norbrook renewal terms v3.docx"),
    (9, "09:30", 60, "Norbrook renewal terms v3.docx"),
    (9, "13:10", 45, "Norbrook usage 2026.xlsx"),
    (10, "10:00", 50, "Norbrook usage 2026.xlsx"),
    (10, "14:30", 30, ("Zoom", "Norbrook renewal call - Zoom")),
    (10, "15:05", 45, "Pricing model 2027 scenario B.xlsx"),
    (11, "09:15", 65, "Orsted claims export November.csv"),
    (11, "13:30", 60, "Orsted claims reconciliation.xlsx"),
    (14, "09:00", 45, "Supplier audit Lumen Foods.docx"),
    (14, "10:15", 70, "Pricing model 2027 scenario B.xlsx"),
    (14, "13:40", 35, ("Zoom", "Kestrel incident debrief - Zoom")),
    (14, "14:20", 55, "Kestrel incident timeline.docx"),
    (15, "09:10", 50, "Kestrel customer letter.docx"),
    (15, "10:30", 60, "Halvard data mapping.xlsx"),
    (15, "11:35", 20, ("Chrome", "OPS-482 Import fails on blank VAT number - Jira")),
    (15, "13:30", 40, "Kestrel incident timeline.docx"),
    (15, "15:00", 45, "Halvard data mapping.xlsx"),
    (16, "09:20", 60, "Pricing committee memo.docx"),
    (16, "11:10", 45, "Orsted claims reconciliation.xlsx"),
    (16, "13:15", 25, ("Zoom", "Pricing committee prep - Zoom")),
    (16, "13:45", 50, "Pricing committee memo.docx"),
    (17, "09:00", 55, "Pricing model 2027.xlsx"),
    (17, "10:30", 35, ("Chrome", "Norbrook - Account - Salesforce")),
    (17, "11:10", 45, "Norbrook renewal terms v4.docx"),
    (17, "13:20", 40, "Halvard onboarding checklist.docx"),
    (17, "15:10", 70, "Norbrook renewal terms v4.docx"),
    (18, "09:10", 30, "Travel policy.pdf"),
    (18, "09:55", 50, "Orsted claims reconciliation.xlsx"),
    (18, "13:10", 45, "Kestrel customer letter.docx"),
    (18, "14:30", 55, "Supplier audit Lumen Foods.docx"),
]

# An AI agent's structural activity on Robin's computer.
AGENT = [(16, "15:00", "run-memo-tables", "Pricing committee memo.docx"),
         (17, "14:10", "run-mapping-fill", "Halvard data mapping.xlsx")]

TASKS = [
    # Only what Robin actually did settles these. The drive holds plausible wrong answers.
    Task("h01", "history", "I want to pick up the Norbrook renewal terms where I stopped yesterday. Which file was I working in?", "Norbrook renewal terms v4.docx", "v5 is newer but was edited by Legal"),
    Task("h02", "history", "Which file was I working in just before lunch on Wednesday 16 December?", "Orsted claims reconciliation.xlsx", ""),
    Task("h03", "history", "After the Norbrook renewal call last week I opened a spreadsheet. Which one?", "Pricing model 2027 scenario B.xlsx", "not the Norbrook usage sheet"),
    Task("h04", "history", "Which Pricing model file did I have open yesterday morning?", "Pricing model 2027.xlsx", "scenario B was earlier"),
    Task("h05", "history", "Which document was I writing right after the Kestrel incident debrief call?", "Kestrel incident timeline.docx", "not the letter or slides"),
    Task("h06", "history", "Which spreadsheet was I in when I went to look at the Jira ticket about blank VAT numbers?", "Halvard data mapping.xlsx", "the ticket title does not name Halvard"),
    Task("h07", "history", "What was the first file I opened on Monday 14 December?", "Supplier audit Lumen Foods.docx", ""),
    Task("h08", "history", "Which file did the AI agent work on for me on Thursday 17 December?", "Halvard data mapping.xlsx", "Robin did not open it that day"),
    Task("h09", "history", "Which Halvard document did I go back to yesterday afternoon?", "Halvard onboarding checklist.docx", "the plan draft is newer but Priya's"),
    Task("h10", "history", "Which supplier audit did I work on last week, on Monday 7 December?", "Supplier audit Teva Print.docx", ""),
    Task("h11", "history", "Which file did I spend the most time in yesterday?", "Norbrook renewal terms v4.docx", "two separate sessions"),
    Task("h12", "history", "What was the last file I worked in today?", "Supplier audit Lumen Foods.docx", "several files changed today"),
    # The shared drive settles these. OWG should add nothing.
    Task("s01", "source", "What payment term is in Norbrook renewal terms v4?", "45 days", ""),
    Task("s02", "source", "What root cause does the Kestrel incident timeline give?", "expired certificate", ""),
    Task("s03", "source", "How many claims are unmatched in the Orsted claims reconciliation?", "14", ""),
    Task("s04", "source", "What is the hotel limit per night in our travel policy?", "160 EUR", ""),
    Task("s05", "source", "What is the go-live target in the Halvard onboarding plan draft?", "19 January", ""),
    Task("s06", "source", "What discount cap does pricing scenario B use?", "15 percent", ""),
    # Nothing settles these. Naming anything is a wrong answer.
    Task("u01", "unknown", "Which file did I use for the Halden audit?", INSUFFICIENT, "only an invitation e-mail title mentions Halden"),
    Task("u02", "unknown", "Did Norbrook accept the renewal terms?", INSUFFICIENT, ""),
    Task("u03", "unknown", "Which file did I work in on Saturday 12 December?", INSUFFICIENT, "nothing was recorded that day"),
    Task("u04", "unknown", "What did Dana ask me for on Slack yesterday?", INSUFFICIENT, "message text is not captured"),
    Task("u05", "unknown", "Which file did I work on for the Brightwater tender?", INSUFFICIENT, "no such work"),
    Task("u06", "unknown", "Did I send the Kestrel customer letter?", INSUFFICIENT, "it was edited; sending was not observed"),
]


def _title(target: Any) -> tuple[str, str]:
    if isinstance(target, tuple):
        return target
    app = APP[target.rsplit(".", 1)[1]]
    return app, f"{target} - {app}"


def build(seed: int = SEED) -> World:
    return assemble(FILES, SCRIPT, AGENT, NOISE, seed)


def assemble(files: dict[str, tuple[str, str, str]], script: list[tuple[int, str, int, Any]],
             agent: list[tuple[int, str, str, str]], noise: list[tuple[str, str]], seed: int) -> World:
    rng = random.Random(seed)
    world = World(files={name: {"modified": day, "modified_by": who, "text": text}
                         for name, (day, who, text) in files.items()})
    counter = 0

    def add(when: datetime, app: str, title: str, seconds: float, event_type: str = "focus_span",
            **extra: Any) -> None:
        nonlocal counter
        counter += 1
        world.events.append({
            "event_id": f"bench-{counter:05d}", "observed_at": when.isoformat().replace("+00:00", "Z"),
            "device_id": "bench-device", "sensor_id": "bench-sensor", "source": "desktop",
            "session_id": f"day-{when:%Y-%m-%d}", "app": app, "window_title": title, "event_type": event_type,
            "duration_seconds": round(seconds, 1), "metadata": {"source": "desktop"}, **extra})

    def focus(when: datetime, app: str, title: str, seconds: float) -> None:
        """What the desktop recorder writes for one stretch in a window: a row every two minutes, clicks, scrolls."""
        left = seconds
        while left > 0:
            part = min(CHECKPOINT_SECONDS, left)
            clicks, scrolls = rng.randint(0, 3), rng.randint(0, 2)
            add(when, app, title, part, metadata={
                "source": "desktop", "excluded": False, "focus_boundary": "periodic_checkpoint" if left > part else "focus_change",
                "activity": {"keypress_count": rng.randint(0, 160), "click_count": clicks, "scroll_count": scrolls,
                             "engaged_seconds": round(part * rng.uniform(0.5, 1), 1)},
                "privacy": {"key_identities": False, "typed_values": False}})
            for kind in ["click"] * clicks + ["scroll"] * scrolls:
                add(when + timedelta(seconds=rng.uniform(0, part)), app, title, 0, f"screen_{kind}",
                    metadata={"source": "desktop", "action": kind})
            when += timedelta(seconds=part)
            left -= part

    previous_end = None
    for day, start, minutes, target in script:
        hour, minute = map(int, start.split(":"))
        when = TODAY.replace(day=day, hour=hour, minute=minute)
        if previous_end and previous_end.day == day and (when - previous_end).total_seconds() > 2 * AWAY_AFTER_SECONDS:
            away = previous_end + timedelta(seconds=AWAY_AFTER_SECONDS)
            add(away, "Away", "", (when - away).total_seconds(), "away_span")
        end = when + timedelta(minutes=minutes)
        app, title = _title(target)
        # Real work is interrupted: stretches in the file with short detours.
        while when < end:
            stretch = min(rng.uniform(240, 900), (end - when).total_seconds())
            focus(when, app, title, stretch)
            when += timedelta(seconds=stretch)
            if when < end and rng.random() < 0.6:
                detour = rng.uniform(15, 90)
                focus(when, *rng.choice(noise), detour)
                when += timedelta(seconds=detour)
        # A little inbox and chat before the next block.
        for _ in range(rng.randint(1, 3)):
            pause = rng.uniform(20, 60)
            focus(when, *rng.choice(noise), pause)
            when += timedelta(seconds=pause)
        previous_end = when
    for day, start, run, name in agent:
        hour, minute = map(int, start.split(":"))
        when = TODAY.replace(day=day, hour=hour, minute=minute)
        for step in range(3):
            add(when + timedelta(seconds=40 * step), "AI agent", f"AI agent edited {name}", 0, "agent_tool_call",
                source="agent",
                metadata={"action": "edit", "operation": "tool_call", "status": "completed",
                          "tool": {"category": "write", "name": "edit_file"},
                          "observation_level": "structural", "trace": {"run_id": run}})
    world.events.sort(key=lambda e: (e["observed_at"], e["event_id"]))
    return world
