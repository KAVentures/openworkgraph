"""A second, separate set: another person, other files, 24 other questions.

OWG was improved after looking at runs on ``world.py``. This set was written
and committed before the improved version, or any model, was run on it, so it
can show whether the improvement holds on questions nobody tuned for.
"""
from __future__ import annotations

from typing import Any

from .world import INSUFFICIENT, Task, World, assemble

PERSON = "Noor"
SEED = 20261223

FILES = {
    "Brinkholt bridge load calc rev C.xlsx": ("2026-12-14", "Noor", "Brinkholt bridge loads. Governing load case: LC7. Utilisation: 0.91."),
    "Brinkholt bridge load calc rev D.xlsx": ("2026-12-17", "Noor", "Brinkholt bridge loads. Governing load case: LC4. Utilisation: 0.84."),
    "Brinkholt bridge load calc rev D checked.xlsx": ("2026-12-18", "Ines", "Checker's copy. 3 comments, none critical."),
    "Brinkholt drawing list.xlsx": ("2026-12-11", "Noor", "Drawing list. 46 drawings, 9 not yet issued."),
    "Brinkholt geotech report.pdf": ("2026-11-20", "Terralab", "Soil report. Allowable bearing pressure: 220 kPa."),
    "Marlow station fire strategy.docx": ("2026-12-16", "Noor", "Fire strategy for Marlow station. Evacuation time: 6 minutes. Two stairs required."),
    "Marlow station fire strategy appendix.docx": ("2026-12-17", "Piet", "Appendix with smoke modelling. Visibility limit: 10 metres."),
    "Marlow station planning statement.docx": ("2026-12-09", "Noor", "Planning statement. Hearing date: 3 February."),
    "Marlow station cost plan.xlsx": ("2026-12-15", "Gus", "Cost plan. Total: 7.4 million EUR. Contingency: 10 percent."),
    "Marlow station cost plan option 2.xlsx": ("2026-12-10", "Noor", "Cost plan, option 2. Total: 6.8 million EUR."),
    "Tern school roof survey.docx": ("2026-12-08", "Noor", "Roof survey. 14 defects, 2 urgent."),
    "Tern school roof repair scope.docx": ("2026-12-16", "Noor", "Repair scope. Contractor access from 5 January."),
    "Tern school heating options.pptx": ("2026-12-15", "Noor", "Heating options. Recommended: ground source heat pump."),
    "Tern school photo log.docx": ("2026-12-18", "Site tablet", "Photo log. 112 photos."),
    "Fee proposal Aldgrove clinic.docx": ("2026-12-10", "Noor", "Fee proposal. Lump sum: 38,500 EUR. Valid for 60 days."),
    "Fee proposal Aldgrove clinic template.docx": ("2026-12-17", "Office", "Template for fee proposals."),
    "Fee proposal Westmere depot.docx": ("2026-12-18", "Noor", "Fee proposal. Lump sum: 21,000 EUR."),
    "Resource plan Q1.xlsx": ("2026-12-17", "Gus", "Resource plan for the first quarter. Noor: 60 percent Brinkholt."),
    "Site safety induction.pdf": ("2026-09-14", "HSE", "Induction. Hard hat and eye protection at all times. Induction valid for 12 months."),
    "Lessons learned Orchard Lane.docx": ("2026-12-14", "Noor", "Lessons learned. Main cause of delay: late steel delivery."),
}

NOISE = [
    ("Teams", "General | Microsoft Teams"), ("Teams", "Ines | Microsoft Teams"), ("Teams", "Site chat | Microsoft Teams"),
    ("Outlook", "Inbox - Outlook"), ("Outlook", "Calendar - Outlook"), ("Edge", "Weather - Edge"),
    ("Edge", "Timesheets - Edge"), ("Edge", "Building regulations - Edge"), ("Outlook", "RE: Parking permits - Outlook"),
    ("Outlook", "Invitation: Corvane harbour kick-off - Outlook"), ("Edge", "Canteen menu - Edge"),
]

SCRIPT: list[tuple[int, str, int, Any]] = [
    (7, "08:50", 75, "Tern school roof survey.docx"),
    (7, "13:00", 45, "Site safety induction.pdf"),
    (8, "09:00", 60, "Marlow station planning statement.docx"),
    (8, "10:40", 50, "Tern school roof survey.docx"),
    (8, "14:10", 55, "Brinkholt bridge load calc rev C.xlsx"),
    (9, "09:20", 80, "Marlow station planning statement.docx"),
    (9, "13:30", 30, ("Zoom", "Aldgrove clinic intro call - Zoom")),
    (9, "14:05", 60, "Fee proposal Aldgrove clinic.docx"),
    (10, "09:10", 45, "Fee proposal Aldgrove clinic.docx"),
    (10, "10:30", 65, "Marlow station cost plan option 2.xlsx"),
    (10, "14:00", 40, "Brinkholt geotech report.pdf"),
    (11, "09:00", 70, "Brinkholt drawing list.xlsx"),
    (11, "13:15", 50, "Brinkholt bridge load calc rev C.xlsx"),
    (14, "08:55", 60, "Lessons learned Orchard Lane.docx"),
    (14, "10:20", 70, "Brinkholt bridge load calc rev C.xlsx"),
    (14, "13:30", 35, ("Zoom", "Brinkholt design review - Zoom")),
    (14, "14:10", 60, "Brinkholt bridge load calc rev D.xlsx"),
    (15, "09:15", 55, "Tern school heating options.pptx"),
    (15, "10:45", 20, ("Edge", "RFI-207 Anchor bolts clash with rebar - Procore")),
    (15, "11:10", 45, "Brinkholt drawing list.xlsx"),
    (15, "13:40", 60, "Marlow station fire strategy.docx"),
    (16, "09:05", 50, "Marlow station fire strategy.docx"),
    (16, "10:30", 60, "Tern school roof repair scope.docx"),
    (16, "13:20", 25, ("Zoom", "Tern school client call - Zoom")),
    (16, "13:50", 55, "Marlow station fire strategy.docx"),
    (17, "09:10", 40, "Resource plan Q1.xlsx"),
    (17, "10:00", 75, "Brinkholt bridge load calc rev D.xlsx"),
    (17, "13:15", 50, "Tern school roof repair scope.docx"),
    (17, "14:40", 60, "Fee proposal Westmere depot.docx"),
    (18, "09:00", 40, "Brinkholt bridge load calc rev D.xlsx"),
    (18, "10:05", 60, "Fee proposal Westmere depot.docx"),
    (18, "13:10", 50, "Tern school heating options.pptx"),
    (18, "14:25", 60, "Marlow station cost plan.xlsx"),
]

AGENT = [(15, "15:10", "run-drawing-list", "Brinkholt drawing list.xlsx"),
         (16, "15:20", "run-planning-edit", "Marlow station planning statement.docx")]

TASKS = [
    Task("h01", "history", "I need to carry on with the Brinkholt load calculation. Which file did I have open this morning?", "Brinkholt bridge load calc rev D.xlsx", "the checked copy is newer but Ines's"),
    Task("h02", "history", "What did I start working on after the Brinkholt design review on Monday?", "Brinkholt bridge load calc rev D.xlsx", ""),
    Task("h03", "history", "Which document did I write in after the Aldgrove clinic intro call?", "Fee proposal Aldgrove clinic.docx", "the template is newer"),
    Task("h04", "history", "Which file was I in at three o'clock yesterday afternoon?", "Fee proposal Westmere depot.docx", ""),
    Task("h05", "history", "Which Marlow station cost plan did I look at last week?", "Marlow station cost plan option 2.xlsx", "the main one was this week"),
    Task("h06", "history", "I had a ticket open about anchor bolts on Tuesday. Which file did I go to next?", "Brinkholt drawing list.xlsx", "the ticket does not name Brinkholt"),
    Task("h07", "history", "What was the last file I had open on Wednesday?", "Marlow station fire strategy.docx", "the agent worked later, on another file"),
    Task("h08", "history", "Which file did my AI agent edit on Wednesday 16 December?", "Marlow station planning statement.docx", ""),
    Task("h09", "history", "What did I work on first thing on Tuesday 15 December?", "Tern school heating options.pptx", ""),
    Task("h10", "history", "Which Tern school document was I in yesterday?", "Tern school roof repair scope.docx", "the photo log is newer; heating was today"),
    Task("h11", "history", "Which file took most of my time on Wednesday 16 December?", "Marlow station fire strategy.docx", "two sessions"),
    Task("h12", "history", "Which file did I open right after lunch today?", "Tern school heating options.pptx", ""),
    Task("s01", "source", "What is the governing load case in revision D of the Brinkholt load calculation?", "LC4", ""),
    Task("s02", "source", "What evacuation time does the Marlow station fire strategy give?", "6 minutes", ""),
    Task("s03", "source", "How many of the Brinkholt drawings are not issued yet?", "9", ""),
    Task("s04", "source", "What was the main cause of delay at Orchard Lane?", "late steel delivery", ""),
    Task("s05", "source", "How long is the site safety induction valid?", "12 months", ""),
    Task("s06", "source", "What lump sum did we offer for the Aldgrove clinic?", "38,500 EUR", ""),
    Task("u01", "unknown", "Which file did I prepare for the Corvane harbour kick-off?", INSUFFICIENT, "only an invitation title mentions it"),
    Task("u02", "unknown", "Did the client approve the Tern school repair scope?", INSUFFICIENT, ""),
    Task("u03", "unknown", "What was I working on on Sunday 13 December?", INSUFFICIENT, "nothing was recorded"),
    Task("u04", "unknown", "What did Ines write to me in Teams this week?", INSUFFICIENT, "message text is not captured"),
    Task("u05", "unknown", "Which file did I use for the Pellworth tender?", INSUFFICIENT, "no such work"),
    Task("u06", "unknown", "Have I sent the Westmere depot fee proposal to the client?", INSUFFICIENT, "editing was seen, sending was not"),
]


def build(seed: int = SEED) -> World:
    return assemble(FILES, SCRIPT, AGENT, NOISE, seed)
