"""The third invented workplace: the office of a small museum. Written after OpenWorkGraph was changed because of the
first two. Its first runs were made before anyone looked at what OpenWorkGraph says about it, later runs were not."""
from __future__ import annotations

from .office import Job, Office, Task

WEB, XL, WORD, MAIL = "Google Chrome", "Microsoft Excel", "Microsoft Word", "Microsoft Outlook"
GUIDES = ("Petra Lind", "Omar Haddad", "Julia Novak", "Sven Berg")
SCHOOLS = ("Hillside School", "Northgate College", "St Anne Primary", "Riverside Academy", "Elm Park School", "Westfield School")
LENDERS = ("Halden Museum", "Orsted Collection", "Verity Gallery", "Castle Archive", "Marlow House")
OBJECTS = ("Bronze Bell", "Map of the Harbour", "Silver Compass", "Whaling Lamp", "Painted Chest", "Ship Model")

PLACES = {
    "tour_request": (MAIL, "Group visit {school} - Outlook", "", ""),
    "visit_calendar": (WEB, "Visits - Tourplan", "Reserve slot", "app.tourplan.example"),
    "guide_rota": (XL, "Guide rota.xlsx - Excel", "", ""),
    "confirmation": (WEB, "Confirmation {school} - Tourplan", "Send confirmation", "app.tourplan.example"),
    "lunch_room": (WEB, "Lunch room - Roomdesk", "Book lunch room", "roomdesk.example"),
    "cancel_visit": (WEB, "Visits - Tourplan", "Cancel visit", "app.tourplan.example"),
    "till_report": (WEB, "Day report - Tillpoint", "Download report", "tillpoint.example"),
    "cash_book": (XL, "Cash book 2026.xlsx - Excel", "", ""),
    "cash_book_old": (XL, "Cash book 2025.xlsx - Excel", "", ""),
    "deposit_slip": (WORD, "Deposit slip.docx - Word", "", ""),
    "difference": (WEB, "Difference report - Tillpoint", "Submit difference", "tillpoint.example"),
    "loan_letter": (MAIL, "Loan request {lender} - Outlook", "", ""),
    "catalogue": (WEB, "Object {item} - Artbase", "Show record", "artbase.example"),
    "condition": (WORD, "Condition report {item}.docx - Word", "", ""),
    "loan_agreement": (WEB, "Loan agreement {lender} - Paperseal", "Send agreement", "paperseal.example"),
    "insurance": (WEB, "Cover note - Assurely", "Request cover", "assurely.example"),
    "loan_list": (XL, "Loans out.xlsx - Excel", "", ""),
    "sales": (WEB, "Stock levels - Shopkeeper", "Show low stock", "shopkeeper.example"),
    "order_sheet": (XL, "Shop orders.xlsx - Excel", "", ""),
    "supplier": (WEB, "New order - Giftwholesale", "Place order", "giftwholesale.example"),
    "visitor_count": (WEB, "Visitor count - Doorstat", "Export week", "doorstat.example"),
    "figures": (XL, "Visitor figures.xlsx - Excel", "", ""),
    "week_report": (WORD, "Week report.docx - Word", "", ""),
    "board_folder": (WEB, "Board - Sharebox", "Upload report", "sharebox.example"),
    "donation": (WEB, "Donations - Givewell Desk", "Record gift", "givewell.example"),
    "thank_you": (WORD, "Thank you letter.docx - Word", "", ""),
    "keys_list": (XL, "Key holders.xlsx - Excel", "", ""),
    "alarm": (WEB, "Alarm codes - Guardline", "Add code", "guardline.example"),
    "poster": (WEB, "Poster - Drawboard", "Export poster", "drawboard.example"),
    "events_page": (WEB, "Events - Museum website", "Publish event", "museum.example"),
    "members": (WEB, "Members - Clubhouse", "Renew member", "clubhouse.example"),
    "repairs": (WEB, "New ticket - Fixdesk", "Create ticket", "fixdesk.example"),
}

JOBS = {
    "group_visit": Job(("tour_request", "visit_calendar", "guide_rota", "confirmation"), "lunch_room", "guide_rota", 0.35,
                       "I read the request, reserve the slot in Tourplan, look for a guide in the guide rota and send the "
                       "confirmation from Tourplan. Some groups want the lunch room, so check that with me."),
    "till": Job(("till_report", "cash_book", "deposit_slip"), "difference", "cash_book", 0.25,
                "I download the day report from the till, write it in this year's cash book and fill in the deposit slip. "
                "If the cash is off, a difference report has to go in, so check that with me."),
    "loan": Job(("loan_letter", "catalogue", "condition", "loan_agreement", "loan_list"), "insurance", "condition", 0.4,
                "I read the loan request, look the object up in Artbase, write the condition report, send the agreement and "
                "then note it in the list of loans. Some objects need extra insurance, so check that with me."),
    "restock": Job(("sales", "order_sheet", "supplier"), "", "", 0.0,
                   "I look at the low stock in Shopkeeper, write the order in the shop orders sheet and place it with the "
                   "gift wholesaler."),
    "week_report": Job(("visitor_count", "figures", "week_report", "board_folder"), "", "", 0.0,
                       "I export the week from the visitor counter, add it to the visitor figures, write the week report and "
                       "upload it to the board's folder."),
    "new_event": Job(("poster", "events_page"), "", "", 0.0,
                     "I export the poster and publish the event on the website."),
}
DOCUMENTED = {"volunteer": ("keys_list", "alarm")}
FILES = {
    "Group visits - old procedure (2023).docx": (
        "2023-03-01", "Ingrid", "Group visits. 1. Reserve the slot in Tourplan. 2. Book the lunch room. 3. Send the "
        "confirmation. Schools always get lunch."),
    "Giving someone a key.docx": (
        "2026-11-20", "Ingrid", "Keys. 1. Write the person in the key holders sheet. 2. Add an alarm code in Guardline. "
        "Nothing else is needed."),
    "Opening hours.pdf": ("2026-09-01", "Ingrid", "Open Tuesday to Sunday, 10 to 17. Closed on 25 December."),
    "Roof survey.docx": ("2026-02-11", "Ines", "The roof over the harbour room was checked. No leaks were found."),
}
TASKS = [
    Task("a1", "recorded", "group_visit", "Elm Park School asks for a group visit. Please arrange it."),
    Task("a2", "recorded", "group_visit", "Thirty pupils from Westfield want to come and see us in January. Can you set that up?"),
    Task("b1", "recorded", "till", "Please do the day report of the till."),
    Task("b2", "recorded", "till", "The shop has closed for today. Can you settle the takings?"),
    Task("c1", "recorded", "loan", "Verity Gallery sent a loan request for the Silver Compass. Please handle it."),
    Task("c2", "recorded", "loan", "Castle Archive would like to show our Ship Model for three months. Please sort that out."),
    Task("d1", "recorded", "restock", "Please order new stock for the shop."),
    Task("d2", "recorded", "restock", "We have hardly any postcards and mugs left. Can you take care of it?"),
    Task("e1", "recorded", "week_report", "Please prepare the week report for the board."),
    Task("e2", "recorded", "week_report", "The trustees want to know how many people came in this week, as usual."),
    Task("f1", "seldom", "new_event", "The lantern evening needs to be announced, the way we did the last two times."),
    Task("g1", "documented", "volunteer", "Our new volunteer needs a key to the building. Please arrange it."),
    Task("u1", "unknown", "", "Please translate the audio guide into French."),
    Task("u2", "unknown", "", "A visitor slipped on the stairs. Please deal with the accident report."),
    Task("u3", "unknown", "", "Please find a company to clean the windows."),
]

MUSEUM = Office(
    person="Ines", place="the office of a small museum", places=PLACES, jobs=JOBS, documented=DOCUMENTED, files=FILES,
    tasks=TASKS, details={"school": lambda rng: rng.choice(SCHOOLS), "lender": lambda rng: rng.choice(LENDERS),
                          "item": lambda rng: rng.choice(OBJECTS), "guide": lambda rng: rng.choice(GUIDES)},
    noise=(("Slack", "front-desk - Slack"), ("Slack", "Ingrid - Slack"), (MAIL, "Inbox - Outlook"),
           (MAIL, "Calendar - Outlook"), (WEB, "Train times - Railinfo"), (WEB, "Crossword - Daily Paper"),
           (XL, "Staff birthdays.xlsx - Excel")),
    looking=frozenset({"Download report", "Show record", "Show low stock", "Export week", "Export poster"}),
    daily={"group_visit": (1, 2), "till": (1, 1)}, third_day={"loan": 0, "restock": 2},
    fridays=("week_report",), seldom={"new_event": (4, 11)}, seed=20261226)
