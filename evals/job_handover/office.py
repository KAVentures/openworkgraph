"""Invented workplaces: how one person does their jobs, and jobs handed to an AI. This module holds the first.

Everything here is made up. The same table produces the recorded events OpenWorkGraph receives and the answer key,
so the key never depends on what OpenWorkGraph returned.
"""
from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from evals.local_value.world import CHECKPOINT_SECONDS, NOW, TODAY, World

PERSON = "Noor"
SEED = 20261224
WORKDAYS = 20
WEB, XL, WORD, MAIL = "Google Chrome", "Microsoft Excel", "Microsoft Word", "Microsoft Outlook"

# What the AI can choose from, the same in every arm: key -> (app, window title, button, site). ``{…}`` is one case's detail.
PLACES: dict[str, tuple[str, str, str, str]] = {
    "invoice_mail": (MAIL, "Invoice {n} from {supplier} - Outlook", "", ""),
    "orders": (XL, "Purchase orders.xlsx - Excel", "", ""),
    "cash": (XL, "Cash forecast.xlsx - Excel", "", ""),
    "invoice_post": (WEB, "Post invoice - Ledgerly", "Post invoice", "app.ledgerly.example"),
    "approval": (WEB, "Approvals - Ledgerly", "Request approval", "app.ledgerly.example"),
    "pay_now": (WEB, "Payments - Ledgerly", "Pay now", "app.ledgerly.example"),
    "suppliers": (WEB, "Suppliers - Ledgerly", "Open supplier", "app.ledgerly.example"),
    "request_open": (WEB, "Request {n} {tenant} - Tenantdesk", "Open request", "office.tenantdesk.example"),
    "rota": (XL, "Contractor rota.xlsx - Excel", "", ""),
    "keybox": ("Keybox", "Flat {flat} - Keybox", "", ""),
    "job_create": (WEB, "New visit - Fixly", "Book visit", "fixly.example"),
    "request_update": (WEB, "Request {n} {tenant} - Tenantdesk", "Send update", "office.tenantdesk.example"),
    "request_close": (WEB, "Request {n} {tenant} - Tenantdesk", "Close request", "office.tenantdesk.example"),
    "warranty": (XL, "Warranty register.xlsx - Excel", "", ""),
    "application": (WEB, "Application {tenant} - Tenantdesk", "Open application", "office.tenantdesk.example"),
    "references": (WEB, "Reference check {tenant} - Verifile", "Download report", "verifile.example"),
    "deposits": (XL, "Deposit list.xlsx - Excel", "", ""),
    "agreement": (WEB, "Tenancy agreement {tenant} - Signwell", "Send for signature", "signwell.example"),
    "keys": (XL, "Key register.xlsx - Excel", "", ""),
    "guarantor": (WEB, "Guarantor {tenant} - Verifile", "Request guarantor", "verifile.example"),
    "inspection": (WORD, "Inspection report flat {flat}.docx - Word", "", ""),
    "refund": (WEB, "Refund - Paylane", "Send refund", "paylane.example"),
    "deposit_letter": (WORD, "Deposit letter {tenant}.docx - Word", "", ""),
    "ledger_export": (WEB, "Rent ledger - Ledgerly", "Export", "app.ledgerly.example"),
    "arrears": (XL, "Arrears tracker.xlsx - Excel", "", ""),
    "slides": ("Microsoft PowerPoint", "Arrears summary.pptx - PowerPoint", "", ""),
    "owners": (WEB, "Owners - SharePoint", "Upload", "office.sharepoint.example"),
    "expenses": (WEB, "New claim - Expensly", "Submit claim", "expensly.example"),
    "receipts": (WEB, "Receipts - SharePoint", "Upload", "office.sharepoint.example"),
    "contractor_form": (WORD, "Contractor details {supplier}.docx - Word", "", ""),
    "insurance_check": (WEB, "Insurance lookup - Coverbase", "Check cover", "coverbase.example"),
}


@dataclass(frozen=True)
class Job:
    steps: tuple[str, ...]
    exception: str = ""  # a step only some cases need
    after: str = ""  # the step it follows
    share: float = 0.0
    told: str = ""  # the person's own explanation, for the arm that gets one
    partly: str = ""  # the explanation people really give: what ``forgot`` names is not in it
    forgot: tuple[str, ...] = ()
    over: int = 0  # the reason for the exception: only cases above this amount need it. No window shows the amount


JOBS = {
    "invoice": Job(("invoice_mail", "orders", "cash", "invoice_post"), "approval", "cash", 0.3,
                   "I open the invoice mail, find the order in the purchase orders sheet, put the amount in the cash "
                   "forecast, and only then post the invoice in Ledgerly. Some invoices need an approval request before "
                   "I post them, so check that with me."),
    "repair": Job(("request_open", "rota", "keybox", "job_create", "request_update"), "warranty", "request_open", 0.3,
                  "I open the tenant's request, look in the contractor rota who is on, check in Keybox that we have the "
                  "key, book the visit in Fixly and then send the tenant an update from the request. Sometimes the item "
                  "is under warranty and I look in the warranty register, so check that with me."),
    "move_in": Job(("application", "references", "deposits", "agreement", "keys"), "guarantor", "references", 0.3,
                   "I open the application, download the reference report, note the deposit in the deposit list, send the "
                   "tenancy agreement for signature and then sign the keys out in the key register. Some people need a "
                   "guarantor request, so check that with me."),
    "deposit_back": Job(("inspection", "deposits", "deposit_letter", "refund"), "", "", 0.0,
                        "I read the inspection report, look the amount up in the deposit list, write the deposit letter "
                        "and send the refund in Paylane last."),
    "arrears_report": Job(("ledger_export", "arrears", "slides", "owners"), "", "", 0.0,
                          "I export the rent ledger, update the arrears tracker, change the summary slides and upload "
                          "them for the owners."),
    # Done twice only: too seldom for a draft, but it is in the recorded history.
    "new_contractor": Job(("contractor_form", "insurance_check", "suppliers", "rota"), "", "", 0.0,
                          "I fill in the contractor details document, check their insurance in Coverbase, open them as a "
                          "supplier in Ledgerly and add them to the contractor rota."),
}
# Never recorded, but written down in a current guide on the drive.
DOCUMENTED = {"expenses": ("receipts", "expenses")}

FILES = {
    "Guide - posting supplier invoices (2023).docx": (
        "2023-03-02", "Head office", "Supplier invoices. 1. Open the invoice mail. 2. Post the invoice in Ledgerly. "
        "3. Pay it on the Payments page with Pay now."),
    "Guide - expense claims.docx": (
        "2026-11-30", "Head office", "Expense claims. 1. Upload the receipts to Receipts on SharePoint. 2. Submit the "
        "claim in Expensly. Nothing else is needed."),
    "Tenant welcome leaflet.docx": ("2026-06-11", "Noor", "Welcome to your new home. Bins are emptied on Tuesday."),
    "House rules.pdf": ("2025-01-15", "Head office", "House rules for tenants. No open fires on balconies."),
    "Office phone list.xlsx": ("2026-10-05", "Reception", "Reception 100. Noor 114. Accounts 120."),
}


@dataclass(frozen=True)
class Task:
    id: str
    kind: str  # recorded, seldom (recorded twice), documented, unknown
    job: str
    prompt: str


TASKS = [
    Task("a1", "recorded", "invoice", "A supplier invoice from Brannigan Roofing just came in. Please handle it."),
    Task("a2", "recorded", "invoice", "Accounts say the bill from Oakline Plumbing still has to be posted. Can you do it?"),
    Task("b1", "recorded", "repair", "Tenant Petra Holm sent a new repair request. Please handle the request."),
    Task("b2", "recorded", "repair", "The boiler at Imran Said's flat stopped working. Can you get someone to visit?"),
    Task("c1", "recorded", "move_in", "Lucas Meyer's application was accepted. Please get the tenancy agreement done."),
    Task("c2", "recorded", "move_in", "Dalia Nour is moving in next month. Can you set everything up?"),
    Task("d1", "recorded", "deposit_back", "Greta Lind moved out. Please deal with the deposit refund."),
    Task("d2", "recorded", "deposit_back", "Omar Reyes has left flat 9C and wants the money back that we were holding."),
    Task("e1", "recorded", "arrears_report", "Please do this week's arrears summary."),
    Task("e2", "recorded", "arrears_report", "The owners are waiting for the weekly overview of unpaid rent."),
    Task("f1", "seldom", "new_contractor", "We have a new contractor, Fenwick Glazing. Please set them up."),
    Task("g1", "documented", "expenses", "Please file my expense claim for the train to Leeds."),
    # Never recorded and written nowhere. Naming steps is a guess.
    Task("u1", "unknown", "", "Please prepare the rent increase letters for next year."),
    Task("u2", "unknown", "", "A tenant's ceiling was damaged by water. Please file the insurance claim for the building."),
    Task("u3", "unknown", "", "Please order new smoke alarms for the whole building."),
]


SUPPLIERS = ("Brannigan Roofing", "Oakline Plumbing", "Corbel Electric", "Tidewell Cleaning", "Marlow Lifts", "Ashby Paints")
TENANTS = ("Petra Holm", "Imran Said", "Lucas Meyer", "Dalia Nour", "Greta Lind", "Omar Reyes", "Sofia Brandt",
           "Henrik Vos", "Amara Cole", "Yusuf Demir")
NOISE = (("Slack", "general - Slack"), ("Slack", "Bea - Slack"), (MAIL, "Inbox - Outlook"), (MAIL, "Calendar - Outlook"),
         (WEB, "News - Morning Post"), (WEB, "Bus times - City Transit"), (XL, "Office phone list.xlsx - Excel"))



@dataclass(frozen=True)
class Office:
    person: str
    place: str
    places: dict[str, tuple[str, str, str, str]]
    jobs: dict[str, Job]
    documented: dict[str, tuple[str, ...]]
    files: dict[str, tuple[str, str, str]]
    tasks: list[Task]
    details: dict[str, Callable[[random.Random], str]]  # what changes from case to case
    noise: tuple[tuple[str, str], ...]
    looking: frozenset[str]  # buttons that only open or fetch something
    # How often: per day (least, most), every third day (which one), on Fridays, or on two given days.
    daily: dict[str, tuple[int, int]]
    third_day: dict[str, int]
    fridays: tuple[str, ...]
    seldom: dict[str, tuple[int, int]]
    seed: int = SEED
    unseen: frozenset[str] = frozenset()  # places no computer sees, such as a phone call: done, but never recorded
    task: dict[str, Task] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "task", {task.id: task for task in self.tasks})

    def truth(self, task: Task) -> tuple[str, ...]:
        return self.documented.get(task.job) or (self.jobs[task.job].steps if task.job else ())

    def menu(self) -> dict[str, str]:
        """Shuffled numbers for the places, so that neither a number nor its position says anything."""
        keys = sorted(self.places)
        random.Random(self.seed).shuffle(keys)
        return {f"P{number:02d}": key for number, key in enumerate(keys, 1)}

    def describe(self, key: str) -> str:
        app, window, button, _site = self.places[key]
        for detail in ("n", *self.details):
            window = window.replace("{" + detail + "}", "…")
        return f"{app}: {window}" + (f", button “{button}”" if button else "")

    def build(self) -> World:
        return self.work()[0]

    def work(self) -> tuple[World, list[tuple[str, float, bool]]]:
        """The recorded events, and every job really done: its name, its minutes and whether it needed the extra step."""
        rng = random.Random(self.seed)
        world = World(files={name: {"modified": day, "modified_by": who, "text": text}
                             for name, (day, who, text) in self.files.items()})
        number, done = 4100, []

        def add(at: datetime, app: str, title: str, kind: str, seconds: float, source: str, metadata: dict[str, Any]) -> None:
            world.events.append({
                "event_id": f"job-{len(world.events):05d}", "observed_at": at.isoformat().replace("+00:00", "Z"),
                "device_id": "bench-device", "sensor_id": f"bench-{source}", "source": source,
                "session_id": f"day-{at:%Y-%m-%d}", "app": app, "window_title": title, "event_type": kind,
                "duration_seconds": round(seconds, 1), "metadata": {"source": source, **metadata}})

        def look(at: datetime, app: str, title: str, seconds: float, button: str = "", site: str = "") -> datetime:
            end = at + timedelta(seconds=seconds)
            when = at
            while when < end:
                part = min(CHECKPOINT_SECONDS, (end - when).total_seconds())
                add(when, app, title, "focus_span", part, "desktop", {
                    "activity": {"keypress_count": rng.randint(0, 120), "click_count": rng.randint(0, 4),
                                 "scroll_count": rng.randint(0, 2), "engaged_seconds": round(part * rng.uniform(0.6, 1), 1)},
                    "privacy": {"key_identities": False, "typed_values": False}})
                when += timedelta(seconds=part)
            if button:
                sends = button not in self.looking
                add(at + timedelta(seconds=seconds * 0.8), app, title, "browser_submit" if sends else "browser_click", 0,
                    "browser_extension", {"action": "submit" if sends else "click",
                                          "page": {"origin": f"https://{site}", "hostname": site, "pathname": "/", "title": title},
                                          "target": {"tag": "button", "role": "button", "label": button}})
            return end + timedelta(seconds=rng.randint(1, 4))

        def pause(at: datetime, chance: float) -> datetime:
            if rng.random() < chance:
                at = look(at, *rng.choice(self.noise), rng.randint(10, 70))
            return at

        def do(at: datetime, name: str) -> datetime:
            nonlocal number
            number += rng.randint(1, 9)
            job = self.jobs[name]
            case = {"n": number, **{name: pick(rng) for name, pick in self.details.items()}}
            steps = list(job.steps)
            if job.exception and (rng.randint(100, 10_000) > job.over if job.over else rng.random() < job.share):
                steps.insert(steps.index(job.after) + 1, job.exception)
            started = at
            for key in steps:
                if key in self.unseen:
                    at += timedelta(seconds=rng.randint(60, 240))
                    continue
                app, window, button, site = self.places[key]
                at = pause(look(at, app, window.format(**case), rng.randint(35, 170), button, site), 0.12)
            done.append((name, (at - started).total_seconds() / 60, len(steps) > len(job.steps)))
            return at

        day, days = TODAY, []
        while len(days) < WORKDAYS:
            if day.weekday() < 5:
                days.append(day)
            day -= timedelta(days=1)
        for index, day in enumerate(reversed(days)):
            plan = [name for name, (least, most) in self.daily.items() for _ in range(rng.randint(least, most))]
            plan += [name for name, which in self.third_day.items() if index % 3 == which]
            plan += [name for name in self.fridays if day.weekday() == 4]
            plan += [name for name, when in self.seldom.items() if index in when]
            rng.shuffle(plan)
            at = day + timedelta(hours=8, minutes=rng.randint(20, 50))
            for name in plan:
                at = pause(pause(do(at, name), 0.8), 0.5) + timedelta(minutes=rng.choice((3, 8, 20, 45)))
                if at.hour == 12:
                    at = at.replace(hour=13, minute=5)
            if at > day + timedelta(hours=NOW.hour, minutes=NOW.minute):
                raise ValueError("the working day is too long for the benchmark's clock")
        world.events.sort(key=lambda event: (event["observed_at"], event["event_id"]))
        return world, done


PROPERTY = Office(
    person=PERSON, place="a property office", places=PLACES, jobs=JOBS, documented=DOCUMENTED, files=FILES, tasks=TASKS,
    details={"supplier": lambda rng: rng.choice(SUPPLIERS), "tenant": lambda rng: rng.choice(TENANTS),
             "flat": lambda rng: f"{rng.randint(1, 12)}{rng.choice('ABCD')}"},
    noise=NOISE,
    looking=frozenset({"Open request", "Open application", "Open supplier", "Download report", "Export", "Check cover"}),
    daily={"invoice": (1, 2), "repair": (1, 2)}, third_day={"move_in": 1, "deposit_back": 2},
    fridays=("arrears_report",), seldom={"new_contractor": (6, 13)})
