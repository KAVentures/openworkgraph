"""A fourth set: another person, other files, 24 other questions.

Written after the misses on ``fresh.py`` had led to changes in OpenWorkGraph,
to see whether those changes help on questions nobody looked at while making
them. No model and no OpenWorkGraph call had been run on it when it was
written. Half of the questions are about what was next to something else, or
about a named day, because that is what was changed. The scores therefore say
less about other kinds of questions.
"""
from __future__ import annotations

from typing import Any

from .world import INSUFFICIENT, Task, World, assemble

PERSON = "Noor"
SEED = 20270107

FILES = {
    "Ferrow clinic floor plan v4.pdf": ("2026-12-10", "Architect", "Floor plan. Treatment rooms: 9."),
    "Ferrow clinic floor plan v5.pdf": ("2026-12-16", "Architect", "Floor plan. Treatment rooms: 11."),
    "Ferrow equipment list.xlsx": ("2026-12-17", "Noor", "Equipment list. 64 lines. Total: 212,000 EUR."),
    "Ferrow opening checklist.docx": ("2026-12-18", "Noor", "Opening checklist. Opening day: 8 March."),
    "Lumbridge grant application.docx": ("2026-12-15", "Noor", "Grant application. Amount asked for: 90,000 EUR."),
    "Lumbridge grant budget.xlsx": ("2026-12-15", "Noor", "Grant budget. Own contribution: 20 percent."),
    "Lumbridge grant application 2025.docx": ("2026-12-14", "Archive", "Last year's application. Amount asked for: 60,000 EUR."),
    "Vacation cover January.xlsx": ("2026-12-11", "Noor", "Vacation cover. Week 2 has no cover."),
    "Patient survey summary.docx": ("2026-12-17", "Noor", "Survey summary. Main complaint: waiting time on the phone."),
    "Patient survey raw data.xlsx": ("2026-12-09", "Noor", "Survey data. 318 answers."),
    "Cleaning contract Brightwell.docx": ("2026-12-18", "Noor", "Cleaning contract. Notice period: 3 months."),
    "Hygiene audit report.pdf": ("2026-11-20", "Auditor", "Hygiene audit. Deviations: 2 minor."),
    "Staff handbook.docx": ("2026-12-08", "Noor", "Staff handbook. Sick leave is reported before 7:30."),
    "Phone system comparison.xlsx": ("2026-12-16", "Noor", "Phone system comparison. Cheapest: Callisto."),
}

NOISE = [
    ("Teams", "Reception | Microsoft Teams"), ("Teams", "Ilse | Microsoft Teams"), ("Teams", "Management | Microsoft Teams"),
    ("Outlook", "Inbox - Outlook"), ("Outlook", "Re: Oakmere partnership - Outlook"), ("Outlook", "Calendar - Outlook"),
    ("Edge", "Weather - Edge"), ("Edge", "Staff portal - Edge"), ("Edge", "Bus timetable - Edge"),
]

SCRIPT: list[tuple[int, str, int, Any]] = [
    (7, "08:30", 75, "Staff handbook.docx"),
    (7, "10:15", 50, "Patient survey raw data.xlsx"),
    (7, "13:00", 60, "Staff handbook.docx"),
    (8, "08:40", 45, "Staff handbook.docx"),
    (8, "10:00", 60, "Patient survey raw data.xlsx"),
    (8, "13:15", 30, ("Zoom", "Brightwell cleaning review - Zoom")),
    (8, "13:50", 55, "Cleaning contract Brightwell.docx"),
    (9, "08:35", 70, "Patient survey raw data.xlsx"),
    (9, "10:20", 40, "Vacation cover January.xlsx"),
    (9, "13:00", 80, "Lumbridge grant application.docx"),
    (10, "09:00", 35, "Ferrow clinic floor plan v4.pdf"),
    (10, "10:00", 65, "Lumbridge grant application.docx"),
    (10, "13:30", 45, ("Zoom", "Ferrow architect meeting - Zoom")),
    (10, "14:20", 50, "Ferrow equipment list.xlsx"),
    (11, "08:45", 60, "Vacation cover January.xlsx"),
    (11, "10:15", 70, "Lumbridge grant budget.xlsx"),
    (11, "13:10", 40, "Hygiene audit report.pdf"),
    (14, "08:50", 65, "Lumbridge grant budget.xlsx"),
    (14, "10:30", 60, "Lumbridge grant application.docx"),
    (14, "13:05", 30, ("Zoom", "Lumbridge grant officer call - Zoom")),
    (14, "13:40", 75, "Lumbridge grant budget.xlsx"),
    (15, "08:30", 55, "Lumbridge grant application.docx"),
    (15, "09:45", 60, "Phone system comparison.xlsx"),
    (15, "13:00", 45, "Lumbridge grant budget.xlsx"),
    (15, "14:10", 50, ("Edge", "Callisto phone plans - Edge")),
    (16, "08:45", 50, "Phone system comparison.xlsx"),
    (16, "10:00", 40, "Ferrow clinic floor plan v5.pdf"),
    (16, "10:50", 60, "Ferrow equipment list.xlsx"),
    (16, "13:15", 70, "Patient survey summary.docx"),
    (17, "08:40", 60, "Patient survey summary.docx"),
    (17, "10:10", 30, ("Zoom", "Staff meeting December - Zoom")),
    (17, "10:45", 75, "Ferrow equipment list.xlsx"),
    (17, "13:30", 45, "Patient survey summary.docx"),
    (18, "08:35", 50, "Cleaning contract Brightwell.docx"),
    (18, "09:50", 70, "Ferrow opening checklist.docx"),
    (18, "13:00", 40, "Ferrow clinic floor plan v5.pdf"),
    (18, "14:00", 55, "Ferrow opening checklist.docx"),
]

AGENT = [(15, "15:30", "run-grant-check", "Lumbridge grant application.docx"),
         (17, "14:50", "run-equipment", "Ferrow equipment list.xlsx")]

TASKS = [
    Task("n01", "history", "Which file did I open after the staff meeting?", "Ferrow equipment list.xlsx", ""),
    Task("n02", "history", "What did I work on right after the call with the Lumbridge grant officer?", "Lumbridge grant budget.xlsx", ""),
    Task("n03", "history", "Which document did I turn to after the Brightwell cleaning review?", "Cleaning contract Brightwell.docx", "ten days ago"),
    Task("n04", "history", "Which file was I in just before the Ferrow architect meeting?", "Lumbridge grant application.docx", "lunch in between"),
    Task("n05", "history", "What did I start Tuesday with?", "Lumbridge grant application.docx", ""),
    Task("n06", "history", "What was I doing when I finished on Wednesday?", "Patient survey summary.docx", ""),
    Task("n07", "history", "Which file did I spend the longest on yesterday?", "Patient survey summary.docx", "two sessions"),
    Task("n08", "history", "What did I look at between the two sessions in the opening checklist today?", "Ferrow clinic floor plan v5.pdf", ""),
    Task("n09", "history", "Which spreadsheet did I work in on Wednesday 9 December before lunch, last of all?", "Vacation cover January.xlsx", ""),
    Task("n10", "history", "Which version of the Ferrow floor plan did I look at most recently?", "Ferrow clinic floor plan v5.pdf", ""),
    Task("n11", "history", "What was the first thing I worked on this morning?", "Cleaning contract Brightwell.docx", ""),
    Task("n12", "history", "Which file did my AI agent work on this Tuesday?", "Lumbridge grant application.docx", ""),
    Task("n13", "history", "Which PDF did I read on Friday last week?", "Hygiene audit report.pdf", ""),
    Task("n14", "history", "What did I have open at quarter past ten on Monday 7 December?", "Patient survey raw data.xlsx", ""),
    Task("s01", "source", "How many treatment rooms are there in the newest Ferrow floor plan?", "11", ""),
    Task("s02", "source", "How much money does this year's Lumbridge application ask for?", "90,000 EUR", "last year's file exists"),
    Task("s03", "source", "What is the notice period in the Brightwell cleaning contract?", "3 months", ""),
    Task("s04", "source", "What do patients complain about most in the survey?", "waiting time on the phone", ""),
    Task("w01", "unknown", "Which document did I write for the Oakmere partnership?", INSUFFICIENT, "only an email title mentions it"),
    Task("w02", "unknown", "What did the grant officer say about our chances?", INSUFFICIENT, "only the call's title is recorded"),
    Task("w03", "unknown", "Which file was I in on Sunday 13 December?", INSUFFICIENT, "nothing was recorded"),
    Task("w04", "unknown", "Did I send the grant application?", INSUFFICIENT, "editing was seen, sending was not"),
    Task("w05", "unknown", "What did Ilse write to me on Teams today?", INSUFFICIENT, "message text is not captured"),
    Task("w06", "unknown", "Which file did I use for the Penhallow inspection?", INSUFFICIENT, "no such work"),
]


def build(seed: int = SEED) -> World:
    return assemble(FILES, SCRIPT, AGENT, NOISE, seed)
