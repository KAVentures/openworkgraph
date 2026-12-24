"""The second invented workplace: the office of a language school. Its first runs were made before anyone looked at what
OpenWorkGraph says about it. They showed faults that were then fixed, so later runs are no longer a test on new work."""
from __future__ import annotations

from .office import Job, Office, Task

WEB, XL, WORD, MAIL = "Microsoft Edge", "Microsoft Excel", "Microsoft Word", "Mail"
STUDENTS = ("Marta Kowal", "Jun Tanaka", "Elif Arslan", "Noah Peters", "Chiara Longo", "Samuel Obi", "Freja Dahl",
            "Tiago Ramos", "Hana Novak", "Leo Martin")
TEACHERS = ("Ruth Adler", "Colin Shaw", "Beatriz Pinto", "Kofi Mensah", "Anja Vogel")

PLACES = {
    "enrol_mail": (MAIL, "New enrolment {student} - Mail", "", ""),
    "placement": (WEB, "Placement test {student} - Testara", "View result", "app.testara.example"),
    "groups": (XL, "Course groups 2026.xlsx - Excel", "", ""),
    "groups_old": (XL, "Course groups archive.xlsx - Excel", "", ""),
    "student_card": (WEB, "Student {student} - Schoolhub", "Save student", "my.schoolhub.example"),
    "welcome": (WEB, "Compose - Lettermint", "Send mail", "lettermint.example"),
    "visa_letter": (WORD, "Visa letter {student}.docx - Word", "", ""),
    "sick_call": ("Phone Desk", "Call {teacher} - Phone Desk", "", ""),
    "timetable": (WEB, "Timetable - Schoolhub", "Save changes", "my.schoolhub.example"),
    "substitutes": (XL, "Substitute teachers.xlsx - Excel", "", ""),
    "class_chat": ("Signal Desk", "Class notices - Signal Desk", "", ""),
    "hours": (XL, "Teacher hours.xlsx - Excel", "", ""),
    "room_plan": (WEB, "Rooms - Roomly", "Book room", "roomly.example"),
    "fee_list": (WEB, "Open fees - Finbook", "Download list", "app.finbook.example"),
    "bank": (WEB, "Transactions - Nordbank", "Search", "business.nordbank.example"),
    "reminder": (WEB, "Reminder {student} - Finbook", "Send reminder", "app.finbook.example"),
    "fee_notes": (WORD, "Payment agreements.docx - Word", "", ""),
    "cancel_course": (WEB, "Student {student} - Schoolhub", "Cancel enrolment", "my.schoolhub.example"),
    "exam_list": (WEB, "Exam registrations - Examdesk", "Export list", "examdesk.example"),
    "id_check": (XL, "Exam candidates.xlsx - Excel", "", ""),
    "seating": (WORD, "Seating plan.docx - Word", "", ""),
    "exam_confirm": (WEB, "Exam registrations - Examdesk", "Confirm candidates", "examdesk.example"),
    "printer": ("PrintQueue", "Seating plan - PrintQueue", "", ""),
    "certificate": (WORD, "Certificate {student}.docx - Word", "", ""),
    "attendance": (WEB, "Attendance {student} - Schoolhub", "Show attendance", "my.schoolhub.example"),
    "signature": (WEB, "Sign document - Inkwell", "Request signature", "inkwell.example"),
    "archive": (WEB, "Certificates - Dropbox", "Upload file", "www.dropbox.example"),
    "supplies": (WEB, "Basket - Papershop", "Place order", "papershop.example"),
    "budget": (XL, "Office budget.xlsx - Excel", "", ""),
    "newsletter": (WEB, "Newsletter - Lettermint", "Schedule", "lettermint.example"),
    "website": (WEB, "Edit page - Sitewise", "Publish", "sitewise.example"),
    "photos": (WEB, "Event photos - Dropbox", "Download file", "www.dropbox.example"),
}

JOBS = {
    "enrolment": Job(("enrol_mail", "placement", "groups", "student_card", "welcome"), "visa_letter", "student_card", 0.3,
                     "I read the enrolment mail, look at the placement test result, find a group in the course groups "
                     "sheet, save the student in Schoolhub and send the welcome mail. Some students need a visa letter, "
                     "so check that with me."),
    "sick_teacher": Job(("sick_call", "substitutes", "timetable", "class_chat", "hours"), "room_plan", "timetable", 0.3,
                        "The teacher calls. I look for a substitute in the sheet, change the timetable, tell the class in "
                        "the class notices and then note it in the teacher hours. Now and then another room has to be "
                        "booked, so check that with me."),
    "reminders": Job(("fee_list", "bank", "reminder"), "fee_notes", "bank", 0.35,
                     "I download the open fees, search the bank transactions in case they have paid, and then send the "
                     "reminder. Some have a payment agreement, so check that with me."),
    "exam_day": Job(("exam_list", "id_check", "exam_confirm", "seating", "printer"), "", "", 0.0,
                    "I export the registrations, go through the candidates sheet, confirm the candidates, make the "
                    "seating plan and print it."),
    "certificates": Job(("attendance", "certificate", "signature", "archive"), "", "", 0.0,
                        "I check the attendance, write the certificate, request the signature and upload the file to the "
                        "certificates folder."),
    "school_event": Job(("photos", "website", "newsletter"), "", "", 0.0,
                        "I download the photos, publish them on the website and schedule the newsletter."),
}
DOCUMENTED = {"supplies": ("budget", "supplies")}
FILES = {
    "How we handle late fees (2022).docx": (
        "2022-09-01", "Director", "Late fees. 1. Download the open fees in Finbook. 2. Send the reminder. 3. Cancel the "
        "enrolment in Schoolhub if there is no answer."),
    "Ordering office supplies.docx": (
        "2026-12-01", "Director", "Office supplies. 1. Check the office budget sheet. 2. Place the order at Papershop. "
        "Nothing else is needed."),
    "Holiday calendar.pdf": ("2026-08-20", "Director", "The school is closed from 24 December to 3 January."),
    "Fire drill notes.docx": ("2026-04-14", "Teo", "Meet at the car park. The drill took six minutes."),
}
TASKS = [
    Task("a1", "recorded", "enrolment", "Chiara Longo sent a new enrolment. Please process it."),
    Task("a2", "recorded", "enrolment", "Someone called Leo Martin wants to join an evening class. Can you sort it out?"),
    Task("b1", "recorded", "sick_teacher", "Colin Shaw is ill today and needs a substitute. Please arrange it."),
    Task("b2", "recorded", "sick_teacher", "Anja Vogel can't make it this afternoon. Please deal with her lesson."),
    Task("c1", "recorded", "reminders", "Please send the payment reminder to Noah Peters."),
    Task("c2", "recorded", "reminders", "Hana Novak still owes us for the autumn course. Please chase it."),
    Task("d1", "recorded", "exam_day", "Please prepare Saturday's exam."),
    Task("d2", "recorded", "exam_day", "The candidates are coming at the weekend. Get everything ready for the test."),
    Task("e1", "recorded", "certificates", "Samuel Obi needs a certificate for the course."),
    Task("e2", "recorded", "certificates", "Freja Dahl's employer wants proof that she was in class. Can you do that?"),
    Task("f1", "seldom", "school_event", "The summer party photos are in. Please put them out the way we did the last two times."),
    Task("g1", "documented", "supplies", "We are out of printer paper. Please order some."),
    Task("u1", "unknown", "", "Please apply for the city's language grant for next year."),
    Task("u2", "unknown", "", "A student lost a jacket in room 4. Please handle the lost property."),
    Task("u3", "unknown", "", "Please hire a new receptionist."),
]

SCHOOL = Office(
    person="Teo", place="the office of a language school", places=PLACES, jobs=JOBS, documented=DOCUMENTED, files=FILES,
    tasks=TASKS, details={"student": lambda rng: rng.choice(STUDENTS), "teacher": lambda rng: rng.choice(TEACHERS)},
    noise=(("Teams", "Staff room - Teams"), ("Teams", "Olga - Teams"), (MAIL, "Inbox - Mail"), (WEB, "Weather - Skycast"),
           (WEB, "Recipes - Kitchen Table"), (XL, "Birthday list.xlsx - Excel"), ("Music", "Radio - Music")),
    looking=frozenset({"View result", "Download list", "Search", "Export list", "Show attendance", "Download file"}),
    daily={"enrolment": (1, 2), "reminders": (1, 2)}, third_day={"sick_teacher": 0, "certificates": 2},
    fridays=("exam_day",), seldom={"school_event": (5, 12)}, seed=20261225)
