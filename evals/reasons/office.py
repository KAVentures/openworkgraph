"""Three invented workplaces with reasons in them: rules behind extra steps, work done twice, and an explanation that is partly wrong.

OpenWorkGraph was changed because of what ``travel`` and ``service`` showed. ``theatre`` was written after those changes and
before OpenWorkGraph or any model ran on it: trust it more.
Every rule is either visible in the recording (which customer, which day, a word in a title, a new customer) or not at all.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable

from evals.local_value.world import NOW, TODAY, World

WEB, XL, MAIL, WORD = "Google Chrome", "Microsoft Excel", "Microsoft Outlook", "Microsoft Word"
WORKDAYS, CHECKPOINT = 20, 120
RULES = {
    "customer": "It depends on which customer it is: always the same few.",
    "weekday": "It depends on the day of the week.",
    "hour": "It depends on the time of day.",
    "new": "It is for customers that are new, not dealt with before.",
    "status": "It depends on a word shown in a window title of that case, such as a status.",
    "busy": "It depends on how much other work there is that day.",
    "colleague": "It depends on which colleague asked for it.",
    "hidden": "Nothing recorded shows what decides it. The person has to be asked.",
}


@dataclass(frozen=True)
class Case:
    n: int
    customer: str
    status: str
    new: bool
    weekday: int
    hidden: bool
    late: bool


@dataclass(frozen=True)
class Step:
    app: str
    title: str
    button: str = ""
    when: Callable[[Case], bool] = lambda case: True
    seconds: tuple[int, int] = (40, 130)
    copies: bool = False  # what is typed here was copied from the window before
    days_later: int = 0  # the rest of the case waits this long


@dataclass(frozen=True)
class Office:
    name: str
    person: str
    place: str
    site: str
    jobs: dict[str, tuple[Step, ...]]
    often: dict[str, tuple[int, int]]  # per day: least, most
    known: tuple[str, ...]
    new: tuple[str, ...]
    status: tuple[str, float]
    looking: frozenset[str]
    noise: tuple[tuple[str, str], ...]
    explanation: str
    job_names: dict[str, str]  # what the list calls them; keys with - were never done
    extras: dict[str, tuple[str, str]]  # the question, the rule
    statements: dict[str, tuple[str, str]]  # what the person said, holds / not / unknown
    changes: dict[str, tuple[str, bool]]  # an idea, whether the recording supports it
    usual: dict[str, tuple[str, ...]]  # how two of the jobs usually go, in the words of the list of places
    seed: int
    new_in: str = ""  # the job in which new customers turn up
    hidden_share: float = 0.35
    late_share: float = 0.35
    interrupted: float = 0.1  # share of steps followed by something else
    minutes: dict[str, float] = field(default_factory=dict)

    def build(self) -> World:
        rng = random.Random(self.seed)
        world, number, fresh = World(files={}), 5200, list(self.new)
        minutes = dict.fromkeys(self.jobs, 0.0)
        waiting: list[tuple[int, list[Step], Case, str]] = []

        def add(at: datetime, app: str, title: str, kind: str, seconds: float, source: str, metadata: dict[str, Any]) -> None:
            world.events.append({
                "event_id": f"why-{len(world.events):05d}", "observed_at": at.isoformat().replace("+00:00", "Z"), "device_id": "bench",
                "sensor_id": f"bench-{source}", "source": source, "session_id": f"day-{at:%Y-%m-%d}", "app": app, "window_title": title,
                "event_type": kind, "duration_seconds": round(seconds, 1), "metadata": {"source": source, **metadata}})

        def look(at: datetime, app: str, title: str, seconds: float, button: str = "") -> datetime:
            end, when = at + timedelta(seconds=seconds), at
            window = f"{title} - Google Chrome" if app == WEB else title  # the desktop and the extension name a page differently
            while when < end:
                part = min(CHECKPOINT, (end - when).total_seconds())
                add(when, app, window, "focus_span", part, "desktop", {"activity": {
                    "keypress_count": rng.randint(0, 120), "click_count": rng.randint(0, 4), "engaged_seconds": round(part * 0.8, 1)},
                    "privacy": {"key_identities": False, "typed_values": False}})
                when += timedelta(seconds=part)
            if button:
                looks = button in self.looking
                add(at + timedelta(seconds=seconds * 0.8), app, title, "browser_click" if looks else "browser_submit", 0, "browser_extension", {
                    "action": "click" if looks else "submit",
                    "page": {"origin": f"https://{self.site}", "hostname": self.site, "pathname": "/", "title": title},
                    "target": {"tag": "button", "role": "button", "label": button}})
            return end + timedelta(seconds=rng.randint(1, 4))

        def run(at: datetime, steps: list[Step], case: Case, job: str, day: int) -> datetime:
            began, before = at, ("", "")
            for index, step in enumerate(steps):
                if step.days_later:
                    waiting.append((day + step.days_later, [Step(step.app, step.title, step.button, step.when, step.seconds), *steps[index + 1:]], case, job))
                    break
                title = step.title.format(n=case.n, customer=case.customer, status=f" ({case.status})" if case.status else "")
                if step.copies:
                    token = f"copy-{rng.getrandbits(40):x}"
                    for shift, kind, (app, name) in ((-3, "copy", before), (4, "paste", (step.app, title))):
                        add(at + timedelta(seconds=shift), app, f"{name} - Google Chrome" if app == WEB else name, f"clipboard_{kind}", 0, "desktop", {
                            "action": kind, "clipboard_transfer_id": token, "clipboard_contents_captured": False})
                at, before = look(at, step.app, title, rng.randint(*step.seconds), step.button), (step.app, title)
                if rng.random() < self.interrupted:
                    at = look(at, *rng.choice(self.noise), rng.randint(10, 60))
            minutes[job] += (at - began).total_seconds() / 60
            return at

        days, day = [], TODAY
        while len(days) < WORKDAYS:
            if day.weekday() < 5:
                days.insert(0, day)
            day -= timedelta(days=1)
        for index, day in enumerate(days):
            plan: list[tuple[list[Step], Case, str]] = [(steps, case, job) for due, steps, case, job in waiting if due == index]
            for job, (least, most) in self.often.items():
                for _ in range(rng.randint(least, most)):
                    number += rng.randint(1, 9)
                    new = job == self.new_in and bool(fresh) and index >= 3 and rng.random() < 0.3
                    customer = fresh.pop(0) if new else rng.choice(self.known)
                    case = Case(number, customer, self.status[0] if rng.random() < self.status[1] else "", new, day.weekday(),
                                rng.random() < self.hidden_share, rng.random() < self.late_share)
                    plan.append(([step for step in self.jobs[job] if step.when(case)], case, job))
            rng.shuffle(plan)
            at = day + timedelta(hours=8, minutes=rng.randint(5, 25))
            for steps, case, job in plan:
                at = run(at, steps, case, job, index)
                at = look(at, *rng.choice(self.noise), rng.randint(20, 90)) + timedelta(minutes=rng.choice((3, 6, 12, 20)))
                if at.hour == 12:
                    at = at.replace(hour=13, minute=5)
            if at > day + timedelta(hours=NOW.hour, minutes=NOW.minute):
                raise ValueError(f"the working day is too long: {at}")
        world.events.sort(key=lambda event: (event["observed_at"], event["event_id"]))
        self.minutes.update(minutes)
        return world


def _in(*names: str) -> Callable[[Case], bool]:
    return lambda case: case.customer in names


TRAVEL = Office(
    name="travel", person="Mira", place="the booking desk of a small travel agency", site="app.tripdesk.example",
    jobs={
        "booking": (
            Step(MAIL, "Booking request {customer} - Outlook"), Step(WEB, "Client {customer} - Tripdesk", "Open client"),
            Step(XL, "Rates 2026.xlsx - Excel", when=lambda case: not case.late),
            Step(WEB, "Visa check - Tripdesk", "Check visa", _in("Nomad Club", "Alpine Tours")),
            Step(WEB, "Credit check - Tripdesk", "Run credit check", lambda case: case.new),
            Step(WEB, "New booking - Tripdesk", "Save booking"),
            Step(XL, "Bookings overview.xlsx - Excel", copies=True, seconds=(70, 160)),
            Step(XL, "Rates 2026.xlsx - Excel", when=lambda case: case.late),
            Step(WEB, "Booking {n} {customer} - Tripdesk", "Correct booking", lambda case: case.late, (90, 200)),
            Step(WEB, "Message {customer} - Tripdesk", "Send confirmation")),
        "change": (
            Step(WEB, "Change request {n} {customer}{status} - Tripdesk", "Open request"), Step(WEB, "Fare rules - Tripdesk", "Show rules"),
            Step(WEB, "Fee waiver - Tripdesk", "Request waiver", lambda case: bool(case.status)),
            Step(WEB, "Change {n} - Tripdesk", "Save change")),
        "payment": (
            Step(WEB, "Open payments - Tripdesk", "Export list"), Step(XL, "Payments.xlsx - Excel", seconds=(90, 220)),
            Step(XL, "Bank file.xlsx - Excel", when=lambda case: case.weekday == 0),
            Step(WEB, "Reminders - Tripdesk", "Send reminders")),
        "refund": (
            Step(MAIL, "Refund {customer} - Outlook"), Step(WEB, "Claim {n} {customer} - Tripdesk", "Open claim"),
            Step(WEB, "Approvals - Tripdesk", "Ask for approval", lambda case: case.hidden),
            Step(WEB, "Claim {n} {customer} - Tripdesk", "Pay refund")),
        "brochure": (
            Step(WORD, "Offers of the week.docx - Word", seconds=(120, 260)), Step(WEB, "Newsletter - Tripdesk", "Send newsletter")),
    },
    often={"booking": (2, 3), "change": (1, 3), "payment": (1, 1), "refund": (0, 2), "brochure": (0, 1)},
    known=("Nomad Club", "Alpine Tours", "Harper Group", "Lindqvist AB", "Rowan School", "Beacon Choir", "Delta Rowing"),
    new=("Fenwick Trust", "Ostrava Dance", "Quill Books", "Tern Sailing", "Moss Hiking", "Vela Yoga", "Birch Theatre"),
    status=("Gold", 0.4), looking=frozenset({"Open client", "Open request", "Show rules", "Export list", "Open claim"}), new_in="booking",
    noise=(("Slack", "team - Slack"), (MAIL, "Inbox - Outlook"), (MAIL, "Calendar - Outlook"), (WEB, "News - Daily Post"), (XL, "Holidays.xlsx - Excel")),
    explanation=(
        "Refunds eat most of my time, they are endless. For a booking I open the request, open the client, look up the rates, save the "
        "booking and send the confirmation. I always check the rates before I save. Sometimes I run a visa check, that is for new "
        "customers. For a change I open the request, look at the fare rules and save the change. Every day I export the open payments, "
        "work through the payments sheet and send the reminders. Once a week, on Mondays, I also need the bank file for that. "
        "For a refund I open the mail and the claim and pay it; when it is a lot of money I ask for approval first. I also write "
        "the offers of the week and send them as the newsletter. I phone every customer who complains."),
    job_names={"booking": "Making bookings", "change": "Changing bookings", "payment": "Chasing open payments", "refund": "Handling refunds",
               "brochure": "Writing the newsletter", "-1": "Contracting hotels", "-2": "Paying suppliers", "-3": "Planning staff shifts"},
    extras={
        "x1": ("In bookings: the visa check", "customer"), "x2": ("In bookings: the credit check", "new"),
        "x3": ("In changes: the fee waiver", "status"), "x4": ("In open payments: the bank file", "weekday"),
        "x5": ("In refunds: asking for approval", "hidden")},
    statements={
        "s1": ("Refunds take most of my time.", "not"), "s2": ("I always check the rates before I save a booking.", "not"),
        "s3": ("The visa check is for new customers.", "not"), "s4": ("I need the bank file on Mondays.", "holds"),
        "s5": ("For a change I look at the fare rules before I save it.", "holds"),
        "s6": ("I work through the payments every day.", "holds"), "s7": ("I phone every customer who complains.", "unknown"),
        "s8": ("I ask for approval of a refund when it is a lot of money.", "unknown")},
    changes={
        "c1": ("Bookings are typed over by hand into a second list: fill that list automatically.", True),
        "c2": ("Make sure the rates are looked up before a booking is saved: looking later leads to corrections.", True),
        "c3": ("Change requests are typed over into a spreadsheet: fill it automatically.", False),
        "c4": ("Make sure the fare rules are looked up before a change is saved: looking later leads to corrections.", False),
        "c5": ("Refunds wait for days after approval was asked: chase or shorten the approval.", False),
        "c6": ("The payments sheet is worked through only once a week: do it daily.", False),
        "c7": ("The visa check is forgotten for some of the customers that need it: add a reminder.", False),
        "c8": ("The newsletter is corrected and sent again: have it checked first.", False)},
    usual={"booking": ("Booking request … - Outlook", "Client … - Tripdesk [Open client]", "Rates 2026.xlsx", "New booking - Tripdesk [Save booking]",
                       "Bookings overview.xlsx", "Message … - Tripdesk [Send confirmation]"),
           "change": ("Change request … - Tripdesk [Open request]", "Fare rules - Tripdesk [Show rules]", "Change … - Tripdesk [Save change]")},
    seed=11)

SERVICE = Office(
    name="service", person="Tobias", place="the service desk of a company that repairs medical equipment", site="desk.medifix.example",
    jobs={
        "repair": (
            Step(WEB, "Ticket {n} {customer}{status} - Medifix", "Open ticket"), Step(WEB, "Device history - Medifix", "Show history"),
            Step(WEB, "Loan device - Medifix", "Reserve loan device", lambda case: bool(case.status)),
            Step(XL, "Engineer plan.xlsx - Excel"), Step(WEB, "Visit {n} - Medifix", "Book visit")),
        "offer": (
            Step(MAIL, "Quote request {customer} - Outlook"), Step(WEB, "Customer {customer} - Medifix", "Open customer"),
            Step(XL, "Parts prices.xlsx - Excel", seconds=(60, 170)),
            Step(WEB, "Tax exemption - Medifix", "Attach exemption", _in("St Olav Hospital", "Harbour Clinic")),
            Step(WEB, "New quote - Medifix", "Save quote"),
            Step(WEB, "Manager review - Medifix", "Ask for review", lambda case: case.hidden),
            Step(WEB, "Quote {n} {customer} - Medifix", "Send quote", lambda case: case.hidden, days_later=2),
            Step(WEB, "Quote {n} {customer} - Medifix", "Send quote", lambda case: not case.hidden)),
        "parts": (
            Step(MAIL, "Parts order {customer} - Outlook"),
            Step(WEB, "Stock - Medifix", "Search stock", lambda case: not case.late),
            Step(WEB, "Terms form - Medifix", "Send terms", lambda case: case.new),
            Step(WEB, "Parts order {n} - Medifix", "Place order"),
            Step(WEB, "Stock - Medifix", "Search stock", lambda case: case.late),
            Step(WEB, "Parts order {n} - Medifix", "Change order", lambda case: case.late, (90, 200))),
        "returns": (
            Step(WEB, "Returned parts - Medifix", "Open list"), Step(XL, "Returns log.xlsx - Excel", copies=True, seconds=(90, 200)),
            Step(WEB, "Courier pickup - Medifix", "Book courier", lambda case: case.weekday == 3),
            Step(WEB, "Returned parts - Medifix", "Mark received")),
        "calibration": (
            Step(XL, "Calibration dates.xlsx - Excel", seconds=(60, 140)), Step(WEB, "Calibration letters - Medifix", "Send letters")),
    },
    often={"repair": (2, 3), "offer": (1, 2), "parts": (1, 3), "returns": (1, 1), "calibration": (0, 1)},
    known=("St Olav Hospital", "Harbour Clinic", "Dental North", "Vet Practice Holm", "City Lab", "Elm Care Home", "Physio Plus"),
    new=("Bergen Eye Centre", "Lakeside Dialysis", "Pine Hospice", "Aster Radiology", "Orchard Birth House", "Summit Sports Clinic", "Nova Skin"),
    status=("Urgent", 0.4), looking=frozenset({"Open ticket", "Show history", "Open customer", "Search stock", "Open list"}), new_in="parts",
    noise=(("Slack", "service - Slack"), (MAIL, "Inbox - Outlook"), (MAIL, "Calendar - Outlook"), (WEB, "Weather - City Web"), (XL, "Phone list.xlsx - Excel")),
    explanation=(
        "The returned parts take most of my day. For a repair I open the ticket, look at the device history, look in the engineer plan "
        "and book the visit. Sometimes I reserve a loan device, that is for the big hospitals. For a quote I open the request and the "
        "customer, look up the parts prices, save the quote and send it, the same day. If it is a large quote I ask for a review. For a "
        "parts order I search the stock, then place the order. I always search the stock first. With the returned parts I open the list, "
        "write them in the returns log and mark them received. On Thursdays I also book the courier. I send the calibration letters "
        "from the calibration dates sheet. I test every device before it goes back."),
    job_names={"repair": "Planning repairs", "offer": "Making quotes", "parts": "Ordering parts for customers", "returns": "Booking in returned parts",
               "calibration": "Sending calibration letters", "-1": "Invoicing repairs", "-2": "Training new engineers", "-3": "Buying new test equipment"},
    extras={
        "x1": ("In repairs: the loan device", "status"), "x2": ("In quotes: the tax exemption", "customer"),
        "x3": ("In quotes: asking for a review", "hidden"), "x4": ("In parts orders: the terms form", "new"),
        "x5": ("In returned parts: the courier", "weekday")},
    statements={
        "s1": ("The returned parts take most of my day.", "not"), "s2": ("The loan device is for the big hospitals.", "not"),
        "s3": ("I send a quote the same day.", "not"), "s4": ("I always search the stock before I place a parts order.", "not"),
        "s5": ("I book the courier on Thursdays.", "holds"), "s6": ("For a repair I look at the device history before I book the visit.", "holds"),
        "s7": ("I look up the parts prices before I save a quote.", "holds"), "s8": ("I test every device before it goes back.", "unknown")},
    changes={
        "c1": ("Returned parts are typed over by hand into a log: fill it automatically.", True),
        "c2": ("Make sure the stock is searched before a parts order is placed: searching later leads to changed orders.", True),
        "c3": ("Quotes wait for days after a review was asked: chase or shorten the review.", True),
        "c4": ("Quotes are typed over by hand into a log: fill it automatically.", False),
        "c5": ("Make sure the device history is looked at before a visit is booked: looking later leads to changed visits.", False),
        "c6": ("Repairs wait for days for the engineer plan: publish the plan earlier.", False),
        "c7": ("The courier is booked on several days a week: put it on one day.", False),
        "c8": ("The calibration letters are corrected and sent again: have them checked first.", False)},
    usual={"repair": ("Ticket … - Medifix [Open ticket]", "Device history - Medifix [Show history]", "Engineer plan.xlsx", "Visit … - Medifix [Book visit]"),
           "returns": ("Returned parts - Medifix [Open list]", "Returns log.xlsx", "Returned parts - Medifix [Mark received]")},
    seed=12)

THEATRE = Office(
    name="theatre", person="Sanne", place="the office of a theatre that rents out its halls", site="hall.stagebook.example",
    jobs={
        "rental": (
            Step(MAIL, "Hall request {customer} - Outlook"), Step(WEB, "Hall calendar - Stagebook", "Check dates"),
            Step(XL, "Hall prices.xlsx - Excel"),
            Step(WEB, "Deposit - Stagebook", "Request deposit", lambda case: case.new),
            Step(WEB, "New rental - Stagebook", "Save rental"),
            Step(WEB, "Contract {n} {customer} - Stagebook", "Send contract")),
        "tickets": (
            Step(WEB, "Group order {n} {customer}{status} - Stagebook", "Open order"),
            Step(WEB, "Seat plan - Stagebook", "Show seats", lambda case: not case.late),
            Step(WEB, "Wheelchair places - Stagebook", "Reserve places", lambda case: bool(case.status)),
            Step(WEB, "Tickets {n} - Stagebook", "Send tickets"),
            Step(WEB, "Seat plan - Stagebook", "Show seats", lambda case: case.late),
            Step(WEB, "Tickets {n} - Stagebook", "Replace tickets", lambda case: case.late, (90, 200))),
        "crew": (
            Step(XL, "Crew hours.xlsx - Excel", seconds=(80, 200)), Step(WEB, "Payroll - Paydesk", "Upload hours", copies=True),
            Step(XL, "Overtime.xlsx - Excel", when=lambda case: case.weekday == 1),
            Step(WEB, "Payroll - Paydesk", "Submit hours")),
        "bill": (
            Step(MAIL, "Bill {customer} - Outlook"), Step(XL, "Budget 2026.xlsx - Excel", seconds=(60, 150)),
            Step(WEB, "Reverse charge - Stagebook", "Add statement", _in("Lumen Lights", "Pavlov Sound", "Noordzee Stages")),
            Step(WEB, "Bill {n} {customer} - Stagebook", "Book bill"),
            Step(WEB, "Second signature - Stagebook", "Ask for signature", lambda case: case.hidden),
            Step(WEB, "Bill {n} {customer} - Stagebook", "Release bill", lambda case: case.hidden, days_later=3),
            Step(WEB, "Bill {n} {customer} - Stagebook", "Release bill", lambda case: not case.hidden)),
        "programme": (
            Step(WORD, "Programme texts.docx - Word", seconds=(100, 220)), Step(WEB, "Website - Stagebook", "Publish programme")),
    },
    often={"rental": (1, 1), "tickets": (2, 3), "crew": (1, 1), "bill": (1, 3), "programme": (0, 1)},
    known=("Lumen Lights", "Pavlov Sound", "Noordzee Stages", "Dance Circle", "Harbour Choir", "Kite Academy", "Opera Amici", "Studio Vane",
           "Jazz Union"),
    new=("Comet Circus", "Willow Quartet", "Tango Norte", "Magpie Players", "Brass Republic", "Cedar Ballet", "Folk Assembly"),
    status=("Accessible", 0.35), looking=frozenset({"Check dates", "Open order", "Show seats"}), new_in="rental", interrupted=0.22,
    noise=(("Slack", "office - Slack"), (MAIL, "Inbox - Outlook"), (MAIL, "Calendar - Outlook"), (WEB, "Reviews - Stage News"), (XL, "Keys.xlsx - Excel"),
           ("Slack", "Bram - Slack")),
    explanation=(
        "Renting out the halls is most of my work. For a rental I open the request, check the dates in the hall calendar, look up the price, "
        "save the rental and send the contract. Sometimes I ask for a deposit, that is for the big shows. For group tickets I open the order, "
        "look at the seat plan and send the tickets; I never send tickets without looking at the seat plan first. Sometimes I reserve wheelchair "
        "places. The crew hours I do every day: I upload them from the sheet to the payroll and submit them. On Tuesdays I check the overtime as "
        "well. Bills I put in the budget, book and release right away. Some need a second signature, that is when they are high. For a few firms "
        "I add a reverse charge statement. I publish the programme texts on the website. I count the cash box every evening."),
    job_names={"rental": "Renting out halls", "tickets": "Sending group tickets", "crew": "Handing in crew hours", "bill": "Handling bills",
               "programme": "Publishing the programme", "-1": "Ordering drinks", "-2": "Hiring artists", "-3": "Applying for subsidies"},
    extras={
        "x1": ("In rentals: the deposit", "new"), "x2": ("In group tickets: the wheelchair places", "status"),
        "x3": ("In crew hours: the overtime sheet", "weekday"), "x4": ("In bills: the reverse charge statement", "customer"),
        "x5": ("In bills: the second signature", "hidden")},
    statements={
        "s1": ("Renting out the halls is most of my work.", "not"), "s2": ("I never send tickets without looking at the seat plan first.", "not"),
        "s3": ("I release bills right away.", "not"), "s4": ("I check the overtime on Tuesdays.", "holds"),
        "s5": ("I look up the price before I save a rental.", "holds"), "s6": ("I hand in the crew hours every day.", "holds"),
        "s7": ("I count the cash box every evening.", "unknown"), "s8": ("Bills need a second signature when they are high.", "unknown")},
    changes={
        "c1": ("Crew hours are typed over by hand into the payroll: transfer them automatically.", True),
        "c2": ("Make sure the seat plan is looked at before tickets are sent: looking later leads to replaced tickets.", True),
        "c3": ("Bills wait for days after a second signature was asked: chase or shorten it.", True),
        "c4": ("Hall prices are typed over by hand into the budget: transfer them automatically.", False),
        "c5": ("Make sure the hall calendar is checked before a rental is saved: checking later leads to changed rentals.", False),
        "c6": ("Rentals wait for days for the deposit: chase it.", False),
        "c7": ("The programme is corrected and published again: have it checked first.", False),
        "c8": ("Overtime is checked on several days a week: do it on one day.", False)},
    usual={"rental": ("Hall request … - Outlook", "Hall calendar - Stagebook [Check dates]", "Hall prices.xlsx", "New rental - Stagebook [Save rental]",
                      "Contract … - Stagebook [Send contract]"),
           "crew": ("Crew hours.xlsx", "Payroll - Paydesk [Upload hours]", "Payroll - Paydesk [Submit hours]")},
    seed=13)

OFFICES = {office.name: office for office in (TRAVEL, SERVICE, THEATRE)}
