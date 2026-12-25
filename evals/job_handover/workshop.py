"""The fourth invented workplace: the office of a bicycle workshop. Written after the last change to OpenWorkGraph that the
first three led to, and run before anyone looked at what OpenWorkGraph says about it."""
from __future__ import annotations

from .office import Job, Office, Task

WEB, XL, WORD, MAIL = "Google Chrome", "Microsoft Excel", "Microsoft Word", "Microsoft Outlook"
CUSTOMERS = ("Rosa Keller", "Imran Shah", "Freya Dahl", "Tomasz Wolski", "Bella Moreno", "Henrik Aas", "Mei Tan")
MAKERS = ("Nordrad", "Velomark", "Castello Cycles", "Gearhaus", "Pedal & Co")
COMPANIES = ("Bluebird Hotel", "City Couriers", "Lakeside Camping", "Harbour Tours")

PLACES = {
    "repair_ticket": (WEB, "Ticket {customer} - Wrenchlog", "Open ticket", "app.wrenchlog.example"),
    "bench_plan": (XL, "Bench plan.xlsx - Excel", "", ""),
    "quote": (WEB, "Quote {customer} - Wrenchlog", "Send quote", "app.wrenchlog.example"),
    "text_message": (WEB, "New message - Textline", "Send text", "textline.example"),
    "special_part": (WEB, "Part search - Partsfinder", "Order part", "partsfinder.example"),
    "close_ticket": (WEB, "Ticket {customer} - Wrenchlog", "Delete ticket", "app.wrenchlog.example"),
    "claim_mail": (MAIL, "Warranty claim {customer} - Outlook", "", ""),
    "sales_archive": (XL, "Sales archive.xlsx - Excel", "", ""),
    "maker_portal": (WEB, "Claims - {maker} dealer portal", "Submit claim", "dealers.example"),
    "claim_list": (XL, "Open claims.xlsx - Excel", "", ""),
    "photos": (WEB, "Photos - Boxdrive", "Share folder", "boxdrive.example"),
    "delivery_note": (MAIL, "Delivery note {maker} - Outlook", "", ""),
    "stock_in": (WEB, "Goods in - Stockroom", "Book in", "stockroom.example"),
    "price_labels": (WORD, "Price labels.docx - Word", "", ""),
    "missing_goods": (WEB, "Missing goods - Stockroom", "Report shortage", "stockroom.example"),
    "fleet_request": (MAIL, "Rental {company} - Outlook", "", ""),
    "fleet_calendar": (WEB, "Fleet - Rentwheel", "Block bikes", "rentwheel.example"),
    "rental_contract": (WORD, "Rental contract {company}.docx - Word", "", ""),
    "signing": (WEB, "Documents - Inkwell", "Request signature", "inkwell.example"),
    "deposit": (WEB, "Deposits - Paybridge", "Charge deposit", "paybridge.example"),
    "hours": (WEB, "Hours - Clockwork", "Export hours", "clockwork.example"),
    "wage_sheet": (XL, "Wages.xlsx - Excel", "", ""),
    "wage_sheet_old": (XL, "Wages 2024.xlsx - Excel", "", ""),
    "bookkeeper": (WEB, "Upload - Ledgerbox", "Send to bookkeeper", "ledgerbox.example"),
    "newsletter": (WEB, "Campaign - Mailpigeon", "Send campaign", "mailpigeon.example"),
    "discount_codes": (WEB, "Discounts - Webshop", "Create code", "webshop.example"),
    "test_ride_form": (WORD, "Test ride form.docx - Word", "", ""),
    "ride_register": (XL, "Test rides.xlsx - Excel", "", ""),
    "parking": (WEB, "Permits - City portal", "Renew permit", "city.example"),
    "reviews": (WEB, "Reviews - Starboard", "Post reply", "starboard.example"),
    "tools": (XL, "Tool inventory.xlsx - Excel", "", ""),
    "job_ad": (WEB, "New vacancy - Hirewell", "Publish vacancy", "hirewell.example"),
}

JOBS = {
    "repair": Job(("repair_ticket", "bench_plan", "quote", "text_message"), "special_part", "bench_plan", 0.3,
                  "I open the ticket in Wrenchlog, find a free place in the bench plan, send the quote from Wrenchlog and text "
                  "the customer. Some repairs need a part that must be ordered, so check that with me."),
    "goods_in": Job(("delivery_note", "stock_in", "price_labels"), "missing_goods", "stock_in", 0.3,
                    "I read the delivery note, book the goods in in Stockroom and print the price labels. If something is "
                    "missing, that has to be reported, so check that with me."),
    "warranty": Job(("claim_mail", "sales_archive", "maker_portal", "claim_list"), "photos", "sales_archive", 0.35,
                    "I read the claim, look the sale up in the sales archive, submit the claim in the maker's dealer portal and "
                    "note it in the list of open claims. Some makers want photos, so check that with me."),
    "fleet": Job(("fleet_request", "fleet_calendar", "rental_contract", "signing", "deposit"), "", "", 0.0,
                 "I read the request, block the bikes in Rentwheel, write the rental contract, ask for the signature in Inkwell "
                 "and charge the deposit in Paybridge."),
    "wages": Job(("hours", "wage_sheet", "bookkeeper"), "", "", 0.0,
                 "I export the hours from Clockwork, fill in the wage sheet and send it to the bookkeeper through Ledgerbox."),
    "offer": Job(("discount_codes", "newsletter"), "", "", 0.0,
                 "I create the discount code in the webshop and send the newsletter."),
}
DOCUMENTED = {"test_ride": ("test_ride_form", "ride_register")}
FILES = {
    "Repairs - how we used to do it (2022).docx": (
        "2022-06-01", "Bertil", "Repairs. 1. Open the ticket. 2. Order the part. 3. Send the quote. We always phone the customer."),
    "Lending a bicycle for a test ride.docx": (
        "2026-11-12", "Bertil", "Test rides. 1. Fill in the test ride form. 2. Write the ride in the test rides sheet. "
        "Nothing else is needed."),
    "Fire drill.pdf": ("2026-08-20", "Bertil", "Leave through the back door and meet at the bus stop."),
    "Paint colours.docx": ("2026-04-03", "Alva", "The front is painted in moss green. The workshop is white."),
}
TASKS = [
    Task("a1", "recorded", "repair", "Freya Dahl brought in a bicycle for repair. Please handle the repair."),
    Task("a2", "recorded", "repair", "Imran Shah's brakes squeal and he left the bike with us. Can you get this going?"),
    Task("b1", "recorded", "goods_in", "Please book in the goods from Nordrad."),
    Task("b2", "recorded", "goods_in", "Six boxes from Gearhaus just arrived. Can you take care of them?"),
    Task("c1", "recorded", "warranty", "Rosa Keller sent a warranty claim. Please handle it."),
    Task("c2", "recorded", "warranty", "The frame Mei Tan bought in spring has cracked and she wants it replaced for free."),
    Task("d1", "recorded", "fleet", "Bluebird Hotel wants a rental for ten guests. Please arrange it."),
    Task("d2", "recorded", "fleet", "Harbour Tours would like to have eight bikes from us all summer. Please set that up."),
    Task("e1", "recorded", "wages", "Please do the wages for this week."),
    Task("e2", "recorded", "wages", "It is payday soon. Can you see to it that everyone gets their money?"),
    Task("f1", "seldom", "offer", "We want to run a winter offer, the way we did the last two times."),
    Task("g1", "documented", "test_ride", "A customer wants to try the new electric model outside. Please sort that out."),
    Task("u1", "unknown", "", "Please find a new insurance for the building."),
    Task("u2", "unknown", "", "The heating in the workshop is broken. Please deal with it."),
    Task("u3", "unknown", "", "Please plan the staff party in January."),
]

WORKSHOP = Office(
    person="Alva", place="the office of a bicycle workshop", places=PLACES, jobs=JOBS, documented=DOCUMENTED, files=FILES,
    tasks=TASKS, details={"customer": lambda rng: rng.choice(CUSTOMERS), "maker": lambda rng: rng.choice(MAKERS),
                          "company": lambda rng: rng.choice(COMPANIES)},
    noise=(("Slack", "workshop - Slack"), ("Slack", "Bertil - Slack"), (MAIL, "Inbox - Outlook"),
           (MAIL, "Calendar - Outlook"), (WEB, "Weather - Skywatch"), (WEB, "Football - Sports Daily"),
           (XL, "Coffee list.xlsx - Excel")),
    looking=frozenset({"Open ticket", "Export hours", "Share folder"}),
    daily={"repair": (1, 3), "goods_in": (0, 1)}, third_day={"warranty": 1, "fleet": 0},
    fridays=("wages",), seldom={"offer": (3, 13)}, seed=20261229)  # the first one without a tie in how much time two jobs take
