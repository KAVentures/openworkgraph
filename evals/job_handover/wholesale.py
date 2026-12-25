"""The third invented workplace: order handling at a catering wholesaler, whose worker forgets things when explaining.

It tests one question: does OpenWorkGraph catch what a person leaves out? It was written before any model had run on it.
So that it cannot only flatter OpenWorkGraph, one explanation leaves nothing out, and one leaves out a phone call,
which no recording shows. The exceptions follow a rule about the amount, which no window shows either: the most an AI
can do with the recording is ask.
"""
from __future__ import annotations

from .office import Job, Office, Task

WEB, XL, WORD, MAIL = "Google Chrome", "Microsoft Excel", "Microsoft Word", "Microsoft Outlook"
CUSTOMERS = ("Harbour Grill", "Cafe Linden", "Hotel Astoria", "Bistro Nord", "Lunchroom Vera", "Kestrel Catering",
             "Villa Marina", "Schoolfood West", "The Copper Pan", "Osteria Lupo")
SUPPLIERS = ("Fjordfisk", "Molino Rossi", "Greenfield Dairy", "Van Damme Frites", "Alto Coffee")

PLACES = {
    "order_mail": (MAIL, "Order from {customer} - Outlook", "", ""),
    "customer_card": (WEB, "Customer {customer} - Stockpilot", "Open account", "app.stockpilot.example"),
    "stock": (XL, "Stock on hand.xlsx - Excel", "", ""),
    "order_save": (WEB, "New order - Stockpilot", "Save order", "app.stockpilot.example"),
    "order_confirm": (WEB, "Order {n} {customer} - Stockpilot", "Send confirmation", "app.stockpilot.example"),
    "credit_release": (WEB, "Credit release - Stockpilot", "Request release", "app.stockpilot.example"),
    "order_cancel": (WEB, "Order {n} {customer} - Stockpilot", "Cancel order", "app.stockpilot.example"),
    "return_open": (WEB, "Return {n} {customer} - Returnly", "Open return", "returnly.example"),
    "delivery_note": (WEB, "Delivery note {n} - Routewise", "Download note", "routewise.example"),
    "credit_note": (WEB, "New credit note - Bookwell", "Send credit note", "bookwell.example"),
    "manager_ok": (WEB, "Approvals - Bookwell", "Ask for approval", "bookwell.example"),
    "return_close": (WEB, "Return {n} {customer} - Returnly", "Close return", "returnly.example"),
    "return_reject": (WEB, "Return {n} {customer} - Returnly", "Reject return", "returnly.example"),
    "complaint_mail": (MAIL, "Late delivery {customer} - Outlook", "", ""),
    "tracking": (WEB, "Live map - Routewise", "Find van", "routewise.example"),
    "driver_call": ("Phone", "Call the driver", "", ""),
    "new_slot": (WEB, "Delivery slots - Routewise", "Save slot", "routewise.example"),
    "slot_mail": (WEB, "Message {customer} - Stockpilot", "Send message", "app.stockpilot.example"),
    "price_mail": (MAIL, "New prices {supplier} - Outlook", "", ""),
    "price_sheet": (XL, "Purchase prices.xlsx - Excel", "", ""),
    "margin": (XL, "Margins.xlsx - Excel", "", ""),
    "price_publish": (WEB, "Price list - Stockpilot", "Publish prices", "app.stockpilot.example"),
    "stock_export": (WEB, "Stock levels - Stockpilot", "Export stock", "app.stockpilot.example"),
    "expiry": (XL, "Expiry dates.xlsx - Excel", "", ""),
    "week_report": (WORD, "Weekly stock report.docx - Word", "", ""),
    "report_upload": (WEB, "Reports - SharePoint", "Upload report", "office.sharepoint.example"),
    "stock_old": (XL, "Stock on hand 2024.xlsx - Excel", "", ""),
    "supplier_order": (WEB, "New purchase - Stockpilot", "Place purchase", "app.stockpilot.example"),
    "van_plan": (XL, "Van planning.xlsx - Excel", "", ""),
    "invoices": (WEB, "Invoices - Bookwell", "Send invoice", "bookwell.example"),
}

JOBS = {
    # Forgets a routine check and the exception.
    "order": Job(("order_mail", "customer_card", "stock", "order_save", "order_confirm"), "credit_release", "customer_card",
                 over=7_000, forgot=("stock", "credit_release"),
                 told="I open the order mail, open the customer's account in Stockpilot, look in the stock on hand sheet "
                      "whether we have it all, save the order and send the confirmation. Large orders need a credit "
                      "release after I have seen the account, so check that with me.",
                 partly="I open the order mail, open the customer's account in Stockpilot, save the order and send the "
                        "confirmation."),
    # Forgets only the exception.
    "return": Job(("return_open", "delivery_note", "credit_note", "return_close"), "manager_ok", "delivery_note",
                  over=7_000, forgot=("manager_ok",),
                  told="I open the return in Returnly, download the delivery note, send the credit note in Bookwell and "
                       "close the return. Large amounts need an approval before the credit note, so check that with me.",
                  partly="I open the return in Returnly, download the delivery note, send the credit note in Bookwell and "
                         "close the return."),
    # Forgets something that leaves no trace on a computer.
    "late_delivery": Job(("complaint_mail", "tracking", "driver_call", "new_slot", "slot_mail"), forgot=("driver_call",),
                         told="I read the complaint, find the van on the live map, call the driver, save a new delivery "
                              "slot and send the customer a message in Stockpilot.",
                         partly="I read the complaint, find the van on the live map, save a new delivery slot and send the "
                                "customer a message in Stockpilot."),
    # Forgets nothing: here OpenWorkGraph can only get in the way.
    "prices": Job(("price_mail", "price_sheet", "margin", "price_publish"),
                  told="I open the supplier's price mail, change the purchase prices sheet, check the margins sheet and "
                       "publish the price list in Stockpilot.",
                  partly="I open the supplier's price mail, change the purchase prices sheet, check the margins sheet and "
                         "publish the price list in Stockpilot."),
    # Forgets a routine check.
    "stock_report": Job(("stock_export", "expiry", "week_report", "report_upload"), forgot=("expiry",),
                        told="I export the stock levels, go through the expiry dates sheet, write the weekly stock report "
                             "and upload it to Reports on SharePoint.",
                        partly="I export the stock levels, write the weekly stock report and upload it to Reports on "
                               "SharePoint."),
}
FILES = {
    "Order desk handbook (2022).docx": (
        "2022-05-09", "Sales office", "New orders. 1. Open the order mail. 2. Save the order in Stockpilot. 3. Send the "
        "invoice in Bookwell."),
    "Customer promise.docx": ("2026-02-17", "Sales office", "We answer every mail the same day and we say sorry first."),
    "Cold store rules.pdf": ("2025-09-30", "Warehouse", "Keep the cold store door closed. Wear gloves below zero."),
    "Holiday rota.xlsx": ("2026-12-01", "Reception", "Ines is away from 24 December."),
}
TASKS = [
    Task("a1", "recorded", "order", "Hotel Astoria sent an order. Please process it."),
    Task("a2", "recorded", "order", "Bistro Nord mailed what they need for the weekend. Can you get it into the system?"),
    Task("b1", "recorded", "return", "Cafe Linden sent back six crates. Please handle the return."),
    Task("b2", "recorded", "return", "Osteria Lupo wants their money back for the oil they returned. Can you sort it out?"),
    Task("c1", "recorded", "late_delivery", "Harbour Grill complains that their delivery is late. Please deal with it."),
    Task("c2", "recorded", "late_delivery", "Villa Marina is still waiting for this morning's van. Can you fix that?"),
    Task("d1", "recorded", "prices", "Molino Rossi sent new prices. Please update them."),
    Task("d2", "recorded", "prices", "Greenfield Dairy got more expensive. Can you see to it that our list is right?"),
    Task("e1", "recorded", "stock_report", "Please make the weekly stock report."),
    Task("e2", "recorded", "stock_report", "The managers want to know what is in the warehouse, like every Friday."),
]

WHOLESALE = Office(
    person="Ines", place="the order office of a catering wholesaler", places=PLACES, jobs=JOBS, documented={}, files=FILES,
    tasks=TASKS, details={"customer": lambda rng: rng.choice(CUSTOMERS), "supplier": lambda rng: rng.choice(SUPPLIERS)},
    noise=(("Teams", "Sales - Teams"), ("Teams", "Jonas - Teams"), (MAIL, "Inbox - Outlook"), (MAIL, "Calendar - Outlook"),
           (WEB, "Traffic - City Roads"), (WEB, "News - Daily Post"), (XL, "Birthdays.xlsx - Excel")),
    looking=frozenset({"Open account", "Open return", "Download note", "Find van", "Export stock"}),
    daily={"order": (1, 2), "return": (1, 2)}, third_day={"late_delivery": 1, "prices": 2}, fridays=("stock_report",),
    seldom={}, seed=20261226, unseen=frozenset({"driver_call"}))
