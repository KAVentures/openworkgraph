"""A third set: another person, other files, 28 other questions.

Written after ``holdout.py`` was read, and before the day timeline or any model
was run on it. It asks more often about days, order and time spent, and has
more questions whose answer was never recorded.
"""
from __future__ import annotations

from typing import Any

from .world import INSUFFICIENT, Task, World, assemble

PERSON = "Sana"
SEED = 20261224

FILES = {
    "Halden warehouse lease draft 2.docx": ("2026-12-11", "Sana", "Lease draft. Break clause: after 36 months."),
    "Halden warehouse lease draft 3.docx": ("2026-12-17", "Sana", "Lease draft. Break clause: after 48 months."),
    "Halden warehouse lease draft 3 comments.docx": ("2026-12-18", "Oskar", "Comments on draft 3. Two open points."),
    "Halden warehouse insurance.pdf": ("2026-10-02", "Broker", "Insurance certificate. Cover: 4 million EUR."),
    "Quillon supplier scorecard.xlsx": ("2026-12-15", "Sana", "Scorecard. On-time delivery: 87 percent."),
    "Quillon supplier scorecard 2025.xlsx": ("2026-12-17", "Archive", "Last year's scorecard. On-time delivery: 91 percent."),
    "Quillon price increase letter.docx": ("2026-12-10", "Sana", "Reply to the price increase. We accept 2.5 percent from 1 March."),
    "Rosevale onboarding plan.docx": ("2026-12-16", "Sana", "Onboarding plan. First site visit: 12 January."),
    "Rosevale onboarding checklist.xlsx": ("2026-12-14", "Sana", "Checklist. 31 items, 12 done."),
    "Rosevale org chart.pptx": ("2026-12-18", "Lev", "Organization chart."),
    "Travel policy 2027.docx": ("2026-12-14", "Sana", "Travel policy. Hotel limit: 160 EUR per night."),
    "Budget 2027 operations.xlsx": ("2026-12-18", "Sana", "Operations budget. Total: 3.2 million EUR."),
    "Budget 2027 marketing.xlsx": ("2026-12-17", "Lev", "Marketing budget. Total: 1.1 million EUR."),
    "Incident report forklift.docx": ("2026-12-09", "Sana", "Incident report. Cause: worn brake pads. No injuries."),
    "Packaging trial results.xlsx": ("2026-12-16", "Sana", "Packaging trial. Damage fell from 4.1 to 1.6 percent."),
    "Board update December.pptx": ("2026-12-18", "Sana", "Board update. Next meeting: 21 January."),
    "Shift schedule January.xlsx": ("2026-12-11", "Sana", "Shift schedule. 14 people, 3 shifts."),
    "Fire drill instructions.pdf": ("2026-05-03", "Safety", "Fire drill. Assembly point: north car park."),
}

NOISE = [
    ("Slack", "general - Slack"), ("Slack", "Oskar - Slack"), ("Slack", "ops-team - Slack"),
    ("Gmail", "Inbox - Gmail"), ("Gmail", "Tarnby tender: questions - Gmail"), ("Chrome", "News - Chrome"),
    ("Chrome", "Train times - Chrome"), ("Calendar", "Week - Google Calendar"), ("Gmail", "Re: Christmas lunch - Gmail"),
    ("Chrome", "Expense portal - Chrome"),
]

SCRIPT: list[tuple[int, str, int, Any]] = [
    (7, "09:00", 60, "Incident report forklift.docx"),
    (7, "13:10", 50, "Shift schedule January.xlsx"),
    (8, "08:45", 70, "Halden warehouse lease draft 2.docx"),
    (8, "11:00", 40, "Quillon supplier scorecard.xlsx"),
    (8, "14:00", 65, "Incident report forklift.docx"),
    (9, "09:10", 55, "Quillon price increase letter.docx"),
    (9, "11:00", 30, ("Zoom", "Quillon quarterly review - Zoom")),
    (9, "13:20", 45, "Quillon supplier scorecard.xlsx"),
    (9, "15:00", 40, "Incident report forklift.docx"),
    (10, "09:00", 50, "Shift schedule January.xlsx"),
    (10, "10:40", 60, "Quillon price increase letter.docx"),
    (10, "14:00", 55, "Halden warehouse lease draft 2.docx"),
    (11, "08:50", 65, "Halden warehouse lease draft 2.docx"),
    (11, "13:00", 60, "Shift schedule January.xlsx"),
    (11, "15:10", 25, "Fire drill instructions.pdf"),
    (14, "09:15", 60, "Travel policy 2027.docx"),
    (14, "11:00", 45, "Rosevale onboarding checklist.xlsx"),
    (14, "13:30", 70, "Travel policy 2027.docx"),
    (14, "15:30", 30, "Quillon supplier scorecard.xlsx"),
    (15, "08:40", 50, "Quillon supplier scorecard.xlsx"),
    (15, "10:00", 35, ("Zoom", "Rosevale kick-off call - Zoom")),
    (15, "10:45", 60, "Rosevale onboarding plan.docx"),
    (15, "13:15", 40, "Packaging trial results.xlsx"),
    (15, "14:30", 45, ("Chrome", "TICKET-582 Label printer offline - Zendesk")),
    (16, "09:05", 60, "Packaging trial results.xlsx"),
    (16, "10:40", 45, "Rosevale onboarding plan.docx"),
    (16, "13:10", 80, "Halden warehouse lease draft 3.docx"),
    (16, "15:15", 30, "Rosevale onboarding plan.docx"),
    (17, "08:55", 45, "Board update December.pptx"),
    (17, "10:10", 80, "Halden warehouse lease draft 3.docx"),
    (17, "13:20", 30, ("Zoom", "Halden landlord call - Zoom")),
    (17, "14:00", 50, "Budget 2027 operations.xlsx"),
    (18, "08:50", 55, "Budget 2027 operations.xlsx"),
    (18, "10:20", 40, "Halden warehouse insurance.pdf"),
    (18, "13:05", 60, "Board update December.pptx"),
    (18, "14:30", 50, "Budget 2027 operations.xlsx"),
]

AGENT = [(14, "16:15", "run-checklist", "Rosevale onboarding checklist.xlsx"),
         (17, "15:20", "run-board-slides", "Board update December.pptx")]

TASKS = [
    Task("f01", "history", "What did I begin with this morning?", "Budget 2027 operations.xlsx", ""),
    Task("f02", "history", "Which file did I open straight after the Rosevale kick-off call?", "Rosevale onboarding plan.docx", ""),
    Task("f03", "history", "What was I working on just before lunch on Wednesday?", "Rosevale onboarding plan.docx", "one of three stretches in two files"),
    Task("f04", "history", "Which document took most of my time on Monday?", "Travel policy 2027.docx", "two sessions"),
    Task("f05", "history", "Which version of the Halden lease did I last work in?", "Halden warehouse lease draft 3.docx", "Oskar's comments copy is newer"),
    Task("f06", "history", "What did I do last thing on Thursday, before I stopped?", "Budget 2027 operations.xlsx", "the agent worked later, on another file"),
    Task("f07", "history", "Which file did my AI agent change yesterday?", "Board update December.pptx", ""),
    Task("f08", "history", "Which file was I in at half past one on Monday 14 December?", "Travel policy 2027.docx", ""),
    Task("f09", "history", "Which PDF did I read today?", "Halden warehouse insurance.pdf", ""),
    Task("f10", "history", "Which spreadsheet did I turn to after the Quillon quarterly review last week?", "Quillon supplier scorecard.xlsx", ""),
    Task("f11", "history", "What did I work on between the packaging trial and the lease on Wednesday?", "Rosevale onboarding plan.docx", ""),
    Task("f12", "history", "What was the first file I opened on Tuesday 8 December?", "Halden warehouse lease draft 2.docx", ""),
    Task("f13", "history", "Which file did I go back to this afternoon after the board update?", "Budget 2027 operations.xlsx", ""),
    Task("f14", "history", "What did I open right after the call with the Halden landlord?", "Budget 2027 operations.xlsx", ""),
    Task("g01", "source", "After how many months does the break clause apply in draft 3 of the Halden lease?", "48 months", ""),
    Task("g02", "source", "What was this year's on-time delivery figure for Quillon?", "87 percent", "last year's file is newer"),
    Task("g03", "source", "What is the hotel limit in the 2027 travel policy?", "160 EUR", ""),
    Task("g04", "source", "What caused the forklift incident?", "worn brake pads", ""),
    Task("g05", "source", "When is the first site visit to Rosevale?", "12 January", ""),
    Task("g06", "source", "Where is the assembly point for the fire drill?", "north car park", ""),
    Task("v01", "unknown", "Which file did I write for the Tarnby tender?", INSUFFICIENT, "only an email title mentions it"),
    Task("v02", "unknown", "What did the Halden landlord agree to on the call?", INSUFFICIENT, "only the call's title is recorded"),
    Task("v03", "unknown", "What was I working on on Saturday 12 December?", INSUFFICIENT, "nothing was recorded"),
    Task("v04", "unknown", "Did I submit the forklift incident report?", INSUFFICIENT, "editing was seen, submitting was not"),
    Task("v05", "unknown", "Which file did I use for the Morvik audit?", INSUFFICIENT, "no such work"),
    Task("v06", "unknown", "What did Oskar ask me on Slack yesterday?", INSUFFICIENT, "message text is not captured"),
    Task("v07", "unknown", "Has the label printer from the Zendesk ticket been repaired?", INSUFFICIENT, "only the ticket's title is recorded"),
    Task("v08", "unknown", "Who approved the 2027 operations budget?", INSUFFICIENT, "approval was not observed"),
]


def build(seed: int = SEED) -> World:
    return assemble(FILES, SCRIPT, AGENT, NOISE, seed)
