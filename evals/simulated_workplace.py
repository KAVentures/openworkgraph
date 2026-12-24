"""Invented work with known answers, for checking what a connected AI agent can find out.

Three working weeks of a finance analyst: two repeated workflows, a weekly report, interruptions,
unrelated browsing, an unfinished document and a failed coding-agent run. Everything is generated from
a fixed seed. No real person, company or record is used, so results show whether the tools work, not
whether OpenWorkGraph helps real people.
"""
from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

SUPPLIERS = ("Northwind", "Fabrikam", "Tailspin", "Litware", "Proseware", "Wingtip")
LEADS = ("Contoso", "Adatum", "Woodgrove", "Trey Research", "Lucerne")
UNFINISHED = "Q4 pricing proposal - Contoso"
PRIVATE_EMAIL = "marta.keller@contoso-example.com"
PRIVATE_PHONE = "+49 151 2345 6789"
WORKDAYS = 15


@dataclass
class Workplace:
    events: list[dict[str, Any]] = field(default_factory=list)
    agent_events: list[dict[str, Any]] = field(default_factory=list)
    truth: dict[str, Any] = field(default_factory=dict)


def workdays(now: datetime, count: int = WORKDAYS) -> list[datetime]:
    days, day = [], now.replace(hour=0, minute=0, second=0, microsecond=0)
    while len(days) < count:
        if day.weekday() < 5 or not days:  # the last day is today, whatever day that is
            days.append(day)
        day -= timedelta(days=1)
    return days[::-1]


def build(now: datetime, reference: Callable[[str, str, str, str], dict[str, Any]], seed: int = 7) -> Workplace:
    """``reference(provider, kind, host, locator)`` returns the stored form of a record pointer."""
    rng = random.Random(seed)
    place = Workplace()
    counts = {"invoice": 0, "lead": 0, "report": 0}
    per_day: dict[str, int] = {}

    def add(at: datetime, session: str, source: str, app: str, title: str, kind: str, duration: float = 0,
            **metadata: Any) -> None:
        place.events.append({
            "event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            "observed_at": at.astimezone(timezone.utc).isoformat(), "schema_version": "1.0",
            "device_id": "simulated-laptop", "sensor_id": f"simulated:{source}", "source": source,
            "session_id": session, "app": app, "window_title": title, "event_type": kind,
            "duration_seconds": duration,
            "metadata": {"source": source, "actor_kind": "human",
                         "privacy": {"typed_values": False, "clipboard_contents": False}, **metadata}})
        per_day[at.date().isoformat()] = per_day.get(at.date().isoformat(), 0) + 1

    def look(at, session, app, title, seconds, keys=20, host=None, path="/", label=None, action="click", ref=None):
        """One window in focus, optionally with a browser action in it. Returns when it ends."""
        add(at, session, "desktop", app, title, "focus_span", seconds, activity={
            "foreground_seconds": seconds, "engaged_seconds": max(1, seconds - 5), "idle_seconds": min(5, seconds),
            "active_input_seconds": max(1, seconds // 3), "keypress_count": keys, "click_count": 3,
            "scroll_count": 1, "input_events": keys + 4})
        if host:
            extra = {"resource_reference": ref} if ref else {}
            add(at + timedelta(seconds=seconds * 0.6), session, "browser_extension", app, title, f"browser_{action}",
                action=action, page={"origin": f"https://{host}", "hostname": host, "pathname": path, "title": title},
                target={"tag": "button", "role": "button", "label": label or "Open"}, **extra)
        return at + timedelta(seconds=seconds + rng.randint(1, 4))

    def transfer(at, session, source_title, target_title, source_app, target_app):
        token = f"transfer-{rng.getrandbits(40):x}"
        for offset, kind, app, title in ((-8, "copy", source_app, source_title), (6, "paste", target_app, target_title)):
            add(at + timedelta(seconds=offset), session, "desktop", app, title, f"clipboard_{kind}", action=kind,
                clipboard_transfer_id=token, clipboard_change_token=counts["invoice"] + 1,
                clipboard_contents_captured=False)

    chrome, sap = "Google Chrome", "sap.example-corp.com"

    def invoice(t, session, interrupt=None):
        counts["invoice"] += 1
        number, supplier = 48000 + counts["invoice"], rng.choice(SUPPLIERS)
        mail = reference("gmail", "thread_locator", "mail.google.com", f"web-thread:SIMinvoice{number}")
        t = look(t, session, chrome, f"Invoice {number} from {supplier} - Gmail", rng.randint(40, 90), 6,
                 "mail.google.com", "/mail/u/0/inbox", "Open invoice email", ref=mail)
        t = look(t, session, chrome, "Post supplier invoice - SAP", rng.randint(60, 140), 40, sap,
                 "/invoice/post", "Search purchase order")
        t = look(t, session, "Microsoft Excel", "Invoice tracker.xlsx - Excel", rng.randint(50, 120), 30)
        if interrupt:
            t = interrupt(t)
        transfer(t, session, "Invoice tracker.xlsx - Excel", "Post supplier invoice - SAP", "Microsoft Excel", chrome)
        if rng.random() < 0.2:
            t = look(t, session, "Microsoft Teams", "Approval question - Microsoft Teams", rng.randint(60, 200), 50)
        t = look(t, session, chrome, "Post supplier invoice - SAP", rng.randint(40, 90), 25, sap,
                 "/invoice/post", "Post invoice", "submit")
        return look(t, session, chrome, f"Invoice {number} from {supplier} - Gmail", rng.randint(30, 80), 70,
                    "mail.google.com", "/mail/u/0/inbox", "Send reply", "submit", mail)

    def lead(t, session):
        counts["lead"] += 1
        company = LEADS[counts["lead"] % len(LEADS)]
        record = reference("salesforce", "record", "example.my.salesforce.com",
                           f"Lead:00Q0000000{counts['lead']:05d}AAA")
        t = look(t, session, chrome, f"{company} company page - LinkedIn", rng.randint(60, 150), 5,
                 "www.linkedin.com", "/company/RESOURCE_ID", "View company")
        t = look(t, session, chrome, f"{company} lead - Salesforce", rng.randint(70, 140), 45,
                 "example.my.salesforce.com", "/lightning/r/Lead/RESOURCE_ID/view", "Edit lead", ref=record)
        t = look(t, session, chrome, f"Introduction to {company} - Gmail", rng.randint(80, 200), 220,
                 "mail.google.com", "/mail/u/0/inbox", "Send", "submit")
        return look(t, session, chrome, f"{company} lead - Salesforce", rng.randint(20, 50), 12,
                    "example.my.salesforce.com", "/lightning/r/Lead/RESOURCE_ID/view", "Log activity", "submit", record)

    def distraction(t, session):
        app, title, host = rng.choice((("Slack", "general - Slack", None), (chrome, "World news - Example News", "news.example.com"),
                                       (chrome, "Calendar - Google Calendar", "calendar.google.com")))
        return look(t, session, app, title, rng.randint(20, 180), 8, host)

    days = workdays(now)
    for index, day in enumerate(days):
        session = f"simulated-day-{index + 1:02d}"
        today = index == len(days) - 1
        t = now - timedelta(hours=3) if today else day + timedelta(hours=8, minutes=rng.randint(20, 50))
        if index % 5 == 0:
            counts["report"] += 1
            t = look(t, session, "Microsoft Excel", "Weekly cash report.xlsx - Excel", 420, 120)
            t = look(t, session, "Microsoft PowerPoint", "Weekly cash report.pptx - PowerPoint", 600, 260)
        for number in range(2 if today else 3):
            interrupted = number == 1 and index % 3 == 0
            t = invoice(t, session, (lambda at, s=session: lead(at, s)) if interrupted else None)
            t = distraction(t + timedelta(minutes=1 if today else rng.randint(3, 25)), session)
            if number == 0:
                t = lead(t, session)
                t = distraction(t + timedelta(minutes=1 if today else rng.randint(3, 25)), session)
        if index == 4:
            t = look(t, session, chrome, f"Contact {PRIVATE_EMAIL} {PRIVATE_PHONE} - Gmail", 60, 10,
                     "mail.google.com", "/mail/u/0/inbox", "Open contact")

    # The newest human work: a proposal left open, so "continue what I was doing" has one right answer.
    session = f"simulated-day-{len(days):02d}"
    document = reference("google_drive", "document", "docs.google.com", "document:simPricingProposal")
    look(now - timedelta(minutes=24), session, chrome, f"{UNFINISHED} - Google Docs", 900, 640,
         "docs.google.com", "/document/d/RESOURCE_ID/edit", "Edit document", ref=document)
    run = now - timedelta(minutes=50)
    for offset, tool, category, status in ((0, "read_file", "filesystem", "success"), (30, "edit_file", "filesystem", "success"),
                                           (75, "run_tests", "shell", "error")):
        place.agent_events.append({
            "event_id": f"simulated-agent-{tool}", "observed_at": (run + timedelta(seconds=offset)).isoformat(),
            "organization_id": "simulated", "actor_id": "agent:pricing-helper", "device_id": "simulated-laptop",
            "sensor_id": "agent:simulated", "agent_name": "Pricing helper", "provider": "simulated",
            "framework": "simulated", "model": "simulated", "status": status, "observation_level": "native_trace",
            "run_id": "simulated-run-1", "trace_id": "simulated-trace-1", "workflow_id": "pricing-calculator",
            "operation": "tool_call", "span_id": f"span-{tool}", "parent_span_id": "root", "tool_name": tool,
            "tool_category": category, "duration_seconds": 12.0})
    place.events.sort(key=lambda event: event["observed_at"])
    place.truth = {"workflow_counts": counts, "days": [day.date().isoformat() for day in days],
                   "events_per_day": per_day, "events": len(place.events), "document": document}
    return place
