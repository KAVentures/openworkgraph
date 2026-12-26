"""Reply-quote headers and Name <email> display names in several mail clients."""
import re

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


_TOKEN = re.compile(r"\b[A-Z][A-Z_]*_[0-9A-F]{6,}\b")


def _untokened(text):
    """Drop replacement tokens: their keyed hex suffix can contain the redacted digits by chance."""
    return _TOKEN.sub("", text)


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks,kept", [
    ("Le mar. 3 déc. 2026 à 10:02, Gaëlle Morvan a écrit :", ("Gaëlle", "Morvan"), "a écrit :"),
    ("El mar, 3 dic 2026 a las 10:02, Itziar Etxeberria escribió:", ("Itziar", "Etxeberria"), "escribió:"),
    ("Il giorno mar 3 dic 2026 alle 10:02 Nunzia Esposito ha scritto:", ("Nunzia", "Esposito"), "ha scritto:"),
    ("Em ter., 3 de dez. de 2026 às 10:02, Iracema Tavares escreveu:", ("Iracema", "Tavares"), "escreveu:"),
])
def test_reply_authors_are_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and kept in out, out


@pytest.mark.parametrize("text", ["The Support Team wrote:", "GitHub Actions wrote:"])
def test_non_person_authors_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,kept", [
    ("Hi, Torvald Kessling <tk@example.org>", "Hi, "),
    ("On Tue, Torvald Kessling <tk@example.org> wrote:", "On Tue, "),
])
def test_greeting_before_display_name_stays_readable(text, kept):
    for out in _both(text):
        assert out.startswith(kept) and "Torvald" not in out and "Kessling" not in out, out


@pytest.mark.parametrize("text", ["Kessling, Torvald <tk@example.org>", "From: Berg, Anna <anna@example.org>"])
def test_surname_first_display_name_is_protected(text):
    for out in _both(text):
        assert not any(w in out for w in ("Kessling", "Torvald", "Berg", "Anna")), out
        assert "," not in out, out


@pytest.mark.parametrize("text,leaks,kept", [
    ("Best regards, Quirin Habermehl", ("Quirin", "Habermehl"), "Best regards, "),
    ("Mit freundlichen Grüßen Quirin Habermehl", ("Quirin", "Habermehl"), "Mit freundlichen Grüßen "),
    ("Med vänliga hälsningar Ylvi Brennecke", ("Ylvi", "Brennecke"), "Med vänliga hälsningar "),
    ("Cordialement, Gaëlle Morvan", ("Gaëlle", "Morvan"), "Cordialement, "),
    ("Saludos, Itziar Etxeberria", ("Itziar", "Etxeberria"), "Saludos, "),
    ("Cheers, Quirin", ("Quirin",), "Cheers, "),
])
def test_full_name_after_sign_off_is_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and out.startswith(kept), out


@pytest.mark.parametrize("text", ["Best Practices", "Kind regards, The Team", "Viele Grüße aus Berlin"])
def test_sign_off_words_without_a_name_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks,kept", [
    ("Thanks,\nQuirin\n\nSent from my iPhone", ("Quirin",), "Sent from my iPhone"),
    ("—\nYlvi Brennecke\nSenior Engineer | Acme", ("Ylvi", "Brennecke"), "Senior Engineer"),
    ("Ottilie Brandauer\nGeschäftsführerin", ("Ottilie", "Brandauer"), "Geschäftsführerin"),
])
def test_multi_line_signatures_are_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and kept in out, out


@pytest.mark.parametrize("text", ["Release Notes\nEngineering updates for Q3", "Product Roadmap\nHead of Product review"])
def test_headings_before_role_words_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("[10:42] Ylvi Brennecke: deploy done", ("Ylvi", "Brennecke")),
    ("10:42 - Quirin Habermehl: lgtm", ("Quirin", "Habermehl")),
    ("Quirin Habermehl  10:42 AM\nshipping it", ("Quirin", "Habermehl")),
    ("Ottilie Brandauer, 10:42\nok", ("Ottilie", "Brandauer")),
])
def test_timed_chat_speakers_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and "10:42" in out, out


@pytest.mark.parametrize("text", [
    "[10:42] Build Server: ok", "10:00 Release Notes: v2", "09:30 Daily Standup: notes", "Meeting Room  10:42 AM",
])
def test_systems_and_headings_next_to_a_time_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks,kept", [
    ("Ylvi Brennecke (she/her) joined", ("Ylvi", "Brennecke"), "(she/her) joined"),
    ("Quirin Habermehl (External) is presenting", ("Quirin", "Habermehl"), "(External) is presenting"),
    ("Ottilie Brandauer [Acme] left the meeting", ("Ottilie", "Brandauer"), "[Acme] left the meeting"),
    ("Ylvi Brennecke (Host)", ("Ylvi", "Brennecke"), "(Host)"),
    ("Ottilie Brandauer is typing…", ("Ottilie", "Brandauer"), "is typing…"),
])
def test_meeting_participants_are_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and out.endswith(kept), out


@pytest.mark.parametrize("text", ["Build Server (Host)", "Meeting Room (Guest)", "Screen Sharing is presenting"])
def test_meeting_systems_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Invitation: Sync with Ylvi Brennecke @ Thu Dec 10, 2026 10am", ("Ylvi", "Brennecke")),
    ("Quirin Habermehl has accepted this invitation.", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke invited you to Design review", ("Ylvi", "Brennecke")),
    ("Ottilie Brandauer shared a document with you", ("Ottilie", "Brandauer")),
    ("Ottilie Brandauer (via Google Docs)", ("Ottilie", "Brandauer")),
])
def test_calendar_and_sharing_notices_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Sync with Marketing", "Lunch with the Team", "Google Drive (via Google Docs)", "Design Team invited you to Review",
])
def test_calendar_notices_about_teams_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Missed call from Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Quirin Habermehl is calling…", ("Quirin", "Habermehl")),
    ("Voicemail from Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("FaceTime: Ottilie Brandauer", ("Ottilie", "Brandauer")),
    ("Ylvi Brennecke sent you a message", ("Ylvi", "Brennecke")),
    ("Ylvi Brennecke sent a photo", ("Ylvi", "Brennecke")),
])
def test_call_and_message_notifications_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", ["Call from Unknown", "Support Team sent you a message"])
def test_notifications_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Samtal från Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke har delat ett dokument med dig", ("Ylvi", "Brennecke")),
    ("Ylvi Brennecke bjöd in dig till Planering", ("Ylvi", "Brennecke")),
    ("Kallelse: Avstämning med Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Termin mit Ottilie Brandauer", ("Ottilie", "Brandauer")),
    ("Réunion avec Gaëlle Morvan", ("Gaëlle", "Morvan")),
])
def test_european_notices_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", ["Avstämning med Marknad", "Samtal från Okänd"])
def test_european_notices_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Last edited by Quirin Habermehl 2 hours ago", ("Quirin", "Habermehl")),
    ("Created by Ylvi Brennecke on Mar 3", ("Ylvi", "Brennecke")),
    ("Senast ändrad av Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Zuletzt bearbeitet von Ottilie Brandauer", ("Ottilie", "Brandauer")),
    ("Modifié par Gaëlle Morvan", ("Gaëlle", "Morvan")),
    ("Quirin Habermehl reacted with 👍", ("Quirin", "Habermehl")),
    ("Quirin Habermehl left a comment", ("Quirin", "Habermehl")),
    ("Quirin Habermehl approved these changes", ("Quirin", "Habermehl")),
    ("Quirin Habermehl liked your post", ("Quirin", "Habermehl")),
])
def test_attributions_and_reactions_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Approved by Finance", "Created by Google Cloud Build", "Owned by Platform Team",
    "Reviewed by GitHub Actions", "dependabot reacted with 🎉", "Sales Team commented on this",
])
def test_team_and_product_attributions_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Quirin Habermehl viewed your profile", ("Quirin", "Habermehl")),
    ("Quirin Habermehl endorsed you for Python", ("Quirin", "Habermehl")),
    ("Congratulate Quirin Habermehl on 5 years at Acme", ("Quirin", "Habermehl")),
    ("Happy birthday, Quirin Habermehl!", ("Quirin", "Habermehl")),
    ("Grattis på födelsedagen, Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Ylvi Brennecke · 2nd · Product Manager at Acme", ("Ylvi", "Brennecke")),
    ("Quirin Habermehl added you to Planning", ("Quirin", "Habermehl")),
    ("Quirin Habermehl merged pull request #42", ("Quirin", "Habermehl")),
    ("Quirin Habermehl pushed to main", ("Quirin", "Habermehl")),
])
def test_social_and_code_hosting_notices_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Release Bot merged pull request #42", "GitHub Actions pushed to main", "Sales Team posted in #general",
    "Google Calendar added you to Planning", "Happy birthday, everyone!", "Happy Birthday Song",
])
def test_bot_and_team_notices_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Delivered to Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Ship to: Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Billing name: Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Cardholder: QUIRIN HABERMEHL", ("QUIRIN", "HABERMEHL")),
    ("Payment to Quirin Habermehl", ("Quirin", "Habermehl")),
    ("You paid Quirin Habermehl $25.00", ("Quirin", "Habermehl")),
    ("Quirin Habermehl paid you $25.00", ("Quirin", "Habermehl")),
    ("Swish till Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Överföring från Ylvi Brennecke", ("Ylvi", "Brennecke")),
])
def test_payment_and_delivery_names_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Delivered to Front Desk", "Payment to Amazon Web Services", "Transfer to Savings Account",
    "Assigned to Front Desk", "Payment from Stripe", "Delivered to Mailroom",
])
def test_places_and_accounts_after_payment_cues_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Ticket #4821 from Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Application from Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("New application: Quirin Habermehl – Senior Engineer", ("Quirin", "Habermehl")),
    ("Referred by Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Hiring manager: Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Employee: Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Närmaste chef: Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Reports to Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Guest: Ylvi Brennecke", ("Ylvi", "Brennecke")),
])
def test_support_recruiting_and_hr_fields_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Manager: Process Manager", "Owner: Process Manager", "Guest: Wi-Fi Network", "Employee Self Service",
    "Reports to Finance", "Hiring Manager Dashboard",
])
def test_role_and_setting_phrases_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Forwarded by Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Sent on behalf of Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Escalated to Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Handed over to Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Please reach out to Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Welcome Ylvi Brennecke to the team!", ("Ylvi", "Brennecke")),
    ("Hi Ylvi Brennecke,", ("Ylvi", "Brennecke")),
    ("Hej Quirin Habermehl!", ("Quirin", "Habermehl")),
    ("In memory of Ylvi Brennecke", ("Ylvi", "Brennecke")),
])
def test_delegation_and_full_name_greetings_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "On behalf of Finance", "Escalated to Tier 2 Support", "Welcome Back Screen", "Hi Team Lead,", "Hello World!",
])
def test_team_delegation_and_generic_greetings_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Handläggare: Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Ansvarig: Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Vårdnadshavare: Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Läkare: Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Ansprechpartner: Ottilie Brandauer", ("Ottilie", "Brandauer")),
    ("Interlocuteur : Gaëlle Morvan", ("Gaëlle", "Morvan")),
    ("Contact person: Ylvi Brennecke", ("Ylvi", "Brennecke")),
])
def test_administrative_contact_fields_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", ["Ansvarig: Ekonomiavdelningen", "Ansvarig: Team Ekonomi"])
def test_administrative_fields_with_departments_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Quirin Habermehl and 3 others", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke och 2 andra", ("Ylvi", "Brennecke")),
    ("You and Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Shared with Quirin Habermehl and Ylvi Brennecke", ("Quirin", "Habermehl", "Ylvi", "Brennecke")),
    ("Seen by Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Läst av Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Liked by Quirin Habermehl and others", ("Quirin", "Habermehl")),
    ("Möte med Anna Berg och Erik Lund", ("Anna", "Berg", "Erik", "Lund")),
])
def test_audience_and_read_receipt_names_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Shared with Everyone", "Shared with Marketing Team", "Seen by All Members", "Read by Screen Readers",
    "You and Your Team", "Product Updates and 3 others", "Viewed by Google Search",
])
def test_audience_lines_without_people_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_and_after_a_hidden_name_keeps_teams_and_topics():
    for out in _both("Meeting with Anna Berg and Design Review"):
        assert out.endswith("and Design Review") and "Anna" not in out


@pytest.mark.parametrize("text,leaks", [
    ("Ylvi Brennecke's calendar", ("Ylvi", "Brennecke")),
    ("Quirin Habermehls kalender", ("Quirin", "Habermehl")),
    ("Join Quirin Habermehl's meeting", ("Quirin", "Habermehl")),
    ("Quirin Habermehl's birthday is today", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke's 1:1", ("Ylvi", "Brennecke")),
])
def test_possessive_owners_of_personal_nouns_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


def test_possessive_keeps_a_leading_verb():
    for out in _both("Join Quirin Habermehl's meeting"):
        assert out.startswith("Join PERSON_")


@pytest.mark.parametrize("text", [
    "Product Team's calendar", "Google's Zoom Meeting", "Next Weeks schema", "Apple's birthday event",
    "Release Plans schema", "Sprint Reviews möte",
])
def test_possessive_companies_and_phrases_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Meeting notes – Quirin Habermehl – 2026-12-10", ("Quirin", "Habermehl")),
    ("Interview – Ylvi Brennecke – Backend", ("Ylvi", "Brennecke")),
    ("Feedback for Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Notes on Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Mötesanteckningar – Ylvi Brennecke", ("Ylvi", "Brennecke")),
])
def test_note_feedback_and_interview_titles_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Meeting notes – Product Review – Q4", "Interview – Backend Engineer – Round 2", "Call – Marketing Sync",
    "Contact – Help Center", "Feedback for Mobile App", "Notes on Release Planning", "Meeting notes – Weekly Standup",
])
def test_note_and_interview_topics_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("From: Habermehl, Quirin", ("Quirin", "Habermehl")),
    ("To: Habermehl, Quirin; Brennecke, Ylvi", ("Quirin", "Habermehl", "Ylvi", "Brennecke")),
    ("Organizer: Brennecke, Ylvi", ("Ylvi", "Brennecke")),
    ("Till: Brennecke, Ylvi (Extern)", ("Ylvi", "Brennecke")),
    ("De: Morvan, Gaëlle", ("Gaëlle", "Morvan")),
])
def test_surname_first_header_recipients_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


def test_surname_first_recipient_matches_given_name_first_token():
    from server.ai_context import redact_contextually

    assert redact_contextually("From: Habermehl, Quirin")[6:] == redact_contextually("Meeting with Quirin Habermehl")[13:]


@pytest.mark.parametrize("text", [
    "From: Sales, Marketing", "Re: Budget, Planning", "Date: Monday, December", "Subject: Hello, World",
    "To: Engineering, Design; Product",
])
def test_comma_lists_in_headers_without_people_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Direct message with Quirin Habermehl", ("Quirin", "Habermehl")),
    ("DM: Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Konversation med Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Huddle with Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Recording of Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Meeting with Quirin Habermehl, Ylvi Brennecke", ("Quirin", "Habermehl", "Ylvi", "Brennecke")),
    ("Meeting with Anna Berg, Erik Lund, Sara Ek", ("Anna", "Berg", "Erik", "Lund", "Sara", "Ek")),
])
def test_conversation_titles_and_comma_lists_are_protected(text, leaks):
    for out in _both(text):
        words = set(re.sub(r"PERSON_[0-9A-F]+", " ", out).replace(",", " ").split())
        assert not words & set(leaks), out


@pytest.mark.parametrize("text,kept", [
    ("Meeting with Quirin Habermehl, Stockholm Office", "Stockholm Office"),
    ("Interview with Anna Berg, Senior Engineer", "Senior Engineer"),
    ("Meeting with Anna Berg, Room 4B", "Room 4B"),
    ("Call with Quirin Habermehl, Next Steps", "Next Steps"),
])
def test_places_and_titles_after_a_hidden_name_stay_readable(text, kept):
    for out in _both(text):
        assert out.endswith(kept)


@pytest.mark.parametrize("text", ["Conversation with Support Team", "Thread with Release Notes", "Recording of Q4 Planning"])
def test_conversation_titles_without_people_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Quirin Habermehl - Senior Engineer - Acme", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke | Product Manager at Acme", ("Ylvi", "Brennecke")),
    ("Quirin Habermehl, PhD", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke, MBA – Acme", ("Ylvi", "Brennecke")),
    ("Quirin Habermehl's CV", ("Quirin", "Habermehl")),
])
def test_names_beside_job_titles_and_degrees_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


def test_linkedin_title_keeps_the_job_title_readable():
    for out in _both("Quirin Habermehl – Senior Engineer – Acme | LinkedIn"):
        assert "Quirin" not in out and "– Senior Engineer – Acme | LinkedIn" in out


@pytest.mark.parametrize("text", [
    "Product Manager – Acme Careers", "Senior Engineer - Remote - Acme Jobs", "Release Notes - Engineering Manager Guide",
    "Acme Corp - Software Engineer - Stockholm", "Stockholm Office - Engineering Manager", "Data Science, PhD Program",
    "Big Data | Senior Engineer",
])
def test_job_titles_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text", [
    "Edited by Visual Studio Code", "Approved by Change Advisory Board", "Signed by Let's Encrypt",
    "You and Me Forever", "Payment to Visa Card", "Notes on Machine Learning", "Reports to Head Office",
    "Employee: Full Time", "Manager: Not Assigned", "Owner: Billing Service", "Ship to: Main Office",
])
def test_product_service_and_status_phrases_after_cues_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Reports to Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Owner: Anna Berg", ("Anna", "Berg")),
    ("Interview with Elon Musk", ("Elon", "Musk")),
])
def test_people_after_cues_are_still_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", ["Order #123-4567890-1234567", "Order 123-4567890-1234567"])
def test_hyphenated_order_numbers_are_not_phone_numbers(text):
    for out in _both(text):
        assert "PHONE_" not in out


@pytest.mark.parametrize("text", ["Call me at +1 (415) 555-0132", "Mobil: 070-1234567", "Phone 415-555-0132"])
def test_phone_numbers_are_still_hidden(text):
    for out in _both(text):
        assert "PHONE_" in out


@pytest.mark.parametrize("text", ["such as 1709561100123 at most", "between 1 and 1000000000", "FNV-1a 2981341425 hash"])
def test_hosted_does_not_label_timestamps_and_limits_as_phones(text):
    out = PublicRedactor(secret="x" * 32, principal="p").text(text)
    assert "PHONE_" not in out


@pytest.mark.parametrize("text", ["ring 0701234567 nu", "call 4155550132 today", "tel 46701234567"])
def test_hosted_still_hides_dialable_digit_runs(text):
    out = PublicRedactor(secret="x" * 32, principal="p").text(text)
    assert "PHONE_" in out and not any(ch.isdigit() for ch in out.replace(out.split()[1], ""))


def test_wrapped_email_gets_the_same_token_as_the_bare_address():
    from server.ai_context import redact_contextually

    bare = redact_contextually("see jane@acme.com now").split()[1]
    for wrapped in ("`jane@acme.com`", "{jane@acme.com}", "'jane@acme.com'"):
        out = redact_contextually(f"see {wrapped} now")
        assert out == f"see {wrapped[0]}{bare}{wrapped[-1]} now"


@pytest.mark.parametrize("text", [
    "**Version:** `employee_onboarding@1.0.0`. This", "react@18.3.1", "user@192.168.1.1",
    "requires an integer `@odata.count` equal",
])
def test_version_pins_and_code_identifiers_are_not_emails(text):
    from server.ai_context import redact_contextually

    assert redact_contextually(text) == text


@pytest.mark.parametrize("text", [
    "per bearer fingerprint when present", "a bearer authorization token;", "AI bearer credentials cannot list",
])
def test_hosted_bearer_prose_stays_readable(text):
    assert PublicRedactor(secret="x" * 32, principal="p").text(text) == text


@pytest.mark.parametrize("text", [
    "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc", "Bearer abcdefghijklmnopqrstuvwxyzABCD",
    "Bearer 9f8e7d6c5b4a3210",
])
def test_hosted_bearer_tokens_are_hidden(text):
    assert "SECRET_" in PublicRedactor(secret="x" * 32, principal="p").text(text)


@pytest.mark.parametrize("text", [
    "Excel serial (`45355.5868055556` for 4 March)", "value 3.14159265358979 here", "ratio 0.1234567890123",
    "Date 01.02.2026 ok",
])
def test_long_decimals_and_dotted_dates_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_dotted_phone_is_hidden_with_the_dashed_token():
    from server.ai_context import redact_contextually

    assert redact_contextually("ring 070.123.45.67") == redact_contextually("ring 070-123 45 67")
    assert "PHONE_" in redact_contextually("ring 070.123.45.67")
    assert "PHONE_" in PublicRedactor(secret="x" * 32, principal="p").text("ring 070.123.45.67")


@pytest.mark.parametrize("text,leaks", [
    ("I talked to Quirin Habermehl yesterday", ("Quirin", "Habermehl")),
    ("Spoke with Ylvi Brennecke about the budget", ("Ylvi", "Brennecke")),
    ("Pratade med Quirin Habermehl igår", ("Quirin", "Habermehl")),
    ("Waiting on Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Blocked by Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Väntar på Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Follow up with Quirin Habermehl", ("Quirin", "Habermehl")),
    ("J'ai parlé avec Gaëlle Morvan", ("Gaëlle", "Morvan")),
])
def test_conversation_and_follow_up_notes_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Talked to Customer Success", "Waiting on Legal Review", "Blocked by Build Failure", "Blocked by Firewall Rules",
    "Follow up with Finance Team", "Frequently Asked Questions", "Asked Questions Today", "Waiting for Godot",
])
def test_conversation_notes_without_people_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Mvh Quirin Habermehl", ("Quirin", "Habermehl")),
    ("MVH Anna Berg", ("Anna", "Berg")),
    ("Med vänlig hälsning Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Hilsen Quirin", ("Quirin",)),
])
def test_mvh_and_hilsen_sign_offs_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Hälsningar, Ekonomiavdelningen", "Mvh Kundtjänstteamet", "Viele Grüße, Vertriebsabteilung",
    "Kind regards, Customer Support",
])
def test_department_sign_offs_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ('"Meeting with Quirin Habermehl"', ("Quirin", "Habermehl")),
    ("'Chat with Ylvi Brennecke'", ("Ylvi", "Brennecke")),
    ("«Möte med Ylvi Brennecke»", ("Ylvi", "Brennecke")),
    ("„Termin mit Ottilie Brandauer“", ("Ottilie", "Brandauer")),
    ("`Ping Anna`", ("Anna",)),
    ("*Meeting with Quirin Habermehl*", ("Quirin", "Habermehl")),
    ('{"title": "Meeting with Quirin Habermehl"}', ("Quirin", "Habermehl")),
    ('title="Chat with Ylvi Brennecke"', ("Ylvi", "Brennecke")),
])
def test_cues_after_quotes_and_markup_are_recognized(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


def test_closing_quote_stays_outside_the_name_token():
    for out in _both("'Chat with Ylvi Brennecke'"):
        assert out.startswith("'Chat with PERSON_") and out.endswith("'")
    from server.ai_context import redact_contextually

    assert redact_contextually("'Chat with Ylvi Brennecke'")[11:-1] == redact_contextually("Chat with Ylvi Brennecke")[10:]


def test_possessive_apostrophe_after_s_is_kept():
    for out in _both("Mats' bil"):
        assert out == "Mats' bil"


@pytest.mark.parametrize("text,leaks", [
    ("Quirin Habermehl 1:1", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke sync", ("Ylvi", "Brennecke")),
    ("Quirin Habermehl coffee chat", ("Quirin", "Habermehl")),
    ("Ylvi Brennecke / Quirin Habermehl sync", ("Ylvi", "Brennecke", "Quirin", "Habermehl")),
])
def test_names_before_one_to_one_meeting_words_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Product Team sync", "Weekly Planning sync", "Design Review 1:1", "Customer Success check-in",
    "Release Train sync", "Frontend Guild sync", "Infra Squad check-in",
])
def test_team_and_topic_meetings_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("14:00 Lunch – Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Fika: Ylvi Brennecke", ("Ylvi", "Brennecke")),
])
def test_meal_cues_with_a_separator_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "Lunch Menu Today", "Dinner Reservation Confirmed", "Lunch – Team Offsite", "Lunch: Pizza Friday",
    "Coffee – Brand Workshop", "Lunch Break",
])
def test_meal_phrases_without_people_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("09:00 Ylvi Brennecke (Zoom)", ("Ylvi", "Brennecke")),
    ("10:00–10:30 Quirin Habermehl (Teams)", ("Quirin", "Habermehl")),
])
def test_agenda_call_lines_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", [
    "09:00 Weekly Planning (Zoom)", "11:00 Design Review (Google Meet)", "09:00 Town Hall (Zoom)",
    "09:00 Office Hours (Zoom)", "09:00 Sprint Demo (Zoom)",
])
def test_agenda_event_lines_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Møte med Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Møde med Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Samtale med Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Tapt anrop fra Ylvi Brennecke", ("Ylvi", "Brennecke")),
    ("Ubesvaret opkald fra Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Tapaaminen: Quirin Habermehl", ("Quirin", "Habermehl")),
    ("Puhelu: Quirin Habermehl", ("Quirin", "Habermehl")),
])
def test_nordic_meeting_and_call_cues_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", ["Møte med Salgsavdelingen", "Møte med Styret", "Tapaaminen: Viikkopalaveri"])
def test_nordic_meetings_without_people_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Habermehl, Quirin (External)", "Habermehl"),
        ("Attendees: Habermehl, Quirin (Guest); Brennecke, Ylvi", "Habermehl"),
        ("Brennecke, Ylvi (EXT)", "Ylvi"),
    ],
)
def test_tagged_surname_first_participants_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


def test_tagged_department_pair_stays_readable():
    for out in _both("Sales, Marketing (External)"):
        assert "Sales, Marketing" in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Reviewer: Ylvi Brennecke", "Brennecke"),
        ("Reviewers: Quirin Habermehl, Ylvi Brennecke", "Habermehl"),
        ("Quirin Habermehl's PR #123", "Habermehl"),
        ("Thanks for the update!\n— Quirin Habermehl", "Habermehl"),
        ("See you\n-- Ylvi Brennecke\n", "Brennecke"),
        ("Sent from my iPhone, Quirin Habermehl", "Habermehl"),
    ],
)
def test_reviewer_fields_and_signatures_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text, kept",
    [
        ("Agenda\n- Action Items", "Action Items"),
        ("Notes\n— Release Notes\nmore", "Release Notes"),
        ("Done\n— Product Team", "Product Team"),
        ("Reviewer: Security Team", "Security Team"),
        ("Apple's slides", "Apple"),
    ],
)
def test_dash_list_items_and_team_signatures_stay_readable(text, kept):
    for out in _both(text):
        assert kept in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Invitation: Sync @ Wed 10am (Quirin Habermehl)", "Habermehl"),
        ("Accepted: Roadmap review - Quirin Habermehl", "Habermehl"),
        ("Avböjt: Planering (Ylvi Brennecke)", "Brennecke"),
        ("Quirin Habermehl accepted this invitation", "Habermehl"),
        ("Ylvi Brennecke via Google Docs", "Brennecke"),
        ("Kommentar från Quirin Habermehl", "Habermehl"),
    ],
)
def test_calendar_notice_people_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text, kept",
    [
        ("Einladung: Teammeeting (Raum Berlin)", "Raum Berlin"),
        ("Accepted: Sync - Product Team", "Product Team"),
        ("Invitation: Design Review @ Mon (Google Meet)", "Google Meet"),
        ("Declined: Offsite - New York", "New York"),
    ],
)
def test_calendar_notice_rooms_and_teams_stay_readable(text, kept):
    for out in _both(text):
        assert kept in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Quirin Habermehl (DM) - Acme - Slack", "Habermehl"),
        ("Ylvi Brennecke, Quirin Habermehl - Acme - Slack", "Brennecke"),
        ("Ylvi Brennecke, Quirin Habermehl, Ottilie Brandauer | Microsoft Teams", "Brandauer"),
    ],
)
def test_direct_and_group_chat_titles_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text, kept",
    [
        ("Sales, Marketing - Acme - Slack", "Sales, Marketing"),
        ("Brand Refresh, Product Launch | Microsoft Teams", "Brand Refresh, Product Launch"),
        ("general (Channel) - Acme - Slack", "general"),
    ],
)
def test_comma_joined_channel_titles_stay_readable(text, kept):
    for out in _both(text):
        assert kept in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Signed: Quirin Habermehl", "Habermehl"),
        ("Witness: Quirin Habermehl", "Habermehl"),
        ("Beneficiary: Ylvi Brennecke", "Brennecke"),
        ("Account holder: Quirin Habermehl", "Habermehl"),
        ("Next of kin: Ylvi Brennecke", "Brennecke"),
        ("Justerare: Quirin Habermehl", "Habermehl"),
        ("Kontoinhaber: Ylvi Brennecke", "Brennecke"),
    ],
)
def test_role_fields_are_person_cues(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text, kept",
    [
        ("Account holder: Acme Holdings", "Acme Holdings"),
        ("Signed: Not Signed", "Not Signed"),
        ("Presenter: Product Team", "Product Team"),
        ("Coach: Business Class", "Business Class"),
    ],
)
def test_role_fields_keep_non_person_values(text, kept):
    for out in _both(text):
        assert kept in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Patient: Habermehl, Quirin", "Quirin"),
        ("Kund: Brennecke, Ylvi", "Ylvi"),
        ("Name: Habermehl, Quirin", "Quirin"),
        ("Klient: Quirin Habermehl", "Habermehl"),
        ("Pat.: Quirin Habermehl", "Habermehl"),
    ],
)
def test_surname_first_record_fields_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


def test_company_record_value_stays_readable():
    for out in _both("Customer: Acme, Inc."):
        assert "Acme, Inc." in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Employee profile: Quirin Habermehl", "Habermehl"),
        ("Time off request - Ylvi Brennecke", "Brennecke"),
        ("Onboarding checklist for Quirin Habermehl", "Habermehl"),
        ("Anna Lindqvist - Workday", "Lindqvist"),
        ("Erik Johansson | Personio", "Johansson"),
    ],
)
def test_hr_pages_and_hr_app_titles_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text, kept",
    [
        ("Benefits Enrollment - Workday", "Benefits Enrollment"),
        ("Job Requisition - Greenhouse", "Job Requisition"),
        ("Talent Pool | Teamtailor", "Talent Pool"),
        ("Org Chart - HiBob", "Org Chart"),
    ],
)
def test_hr_app_menu_pages_stay_readable(text, kept):
    for out in _both(text):
        assert kept in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Quirin Habermehl | Contact | HubSpot", "Habermehl"),
        ("Ylvi Brennecke | Lead | Salesforce", "Brennecke"),
        ("Ylvi Brennecke - Candidate - Greenhouse", "Brennecke"),
    ],
)
def test_crm_person_records_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text",
    ["Acme Holdings | Company | HubSpot", "Quarterly Pipeline | Dashboard | HubSpot", "Contacts | HubSpot"],
)
def test_crm_company_and_menu_titles_stay_readable(text):
    for out in _both(text):
        assert text.split(" | ")[0] in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Hi Quirin and Ylvi,", "Ylvi"),
        ("Hej Ylvi och Quirin!", "Quirin"),
        ("Thanks Quirin Habermehl!", "Habermehl"),
        ("Tack Ylvi Brennecke för hjälpen", "Brennecke"),
        ("Good morning Ylvi Brennecke", "Brennecke"),
        ("Hey @Quirin, can you", "Quirin"),
    ],
)
def test_greeting_pairs_and_thanks_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text",
    ["Thanks Product Team!", "Hi Sales and Marketing,", "Thanks Google Cloud", "import from @angular.core",
     '"@odata.context"'],
)
def test_greeting_teams_and_code_handles_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("License plate: 7ABC123", "7ABC123"),
        ("Kennzeichen: B-AB 1234", "AB 1234"),
        ("Plaque: AB-123-CD", "AB-123"),
        ("Matrícula: 1234 BCD", "1234 BCD"),
        ("Targa: AB 123CD", "123CD"),
    ],
)
def test_international_number_plates_are_protected(text, leaked):
    for out in _both(text):
        assert leaked not in out


def test_plate_label_with_words_stays_readable():
    for out in _both("Plate: Dinner Plate"):
        assert "Dinner Plate" in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Quirin Habermehl changed the status to Done", "Habermehl"),
        ("Ylvi Brennecke created this page", "Brennecke"),
        ("Quirin Habermehl assigned this issue to Ylvi Brennecke", "Brennecke"),
        ("Ylvi Brennecke edited 2h ago", "Brennecke"),
        ("Quirin Habermehl signed the document", "Habermehl"),
        ("Ylvi Brennecke approved the request", "Brennecke"),
        ("Meeting with Minh Do", "Minh"),
    ],
)
def test_activity_feed_actors_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text",
    ["Automation Rule changed the status to Done", "Product Team created this page", "Status: To Do",
     "Backlog, To Do, Done"],
)
def test_activity_feed_automations_and_board_columns_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_every_name_in_an_and_others_list_is_pseudonymized():
    text = "Ottilie Brandauer, Ylvi Brennecke, Quirin Habermehl and 5 others reacted"
    for out in _both(text):
        assert "Brandauer" not in out and "Brennecke" not in out and "Habermehl" not in out
        assert "and 5 others reacted" in out


def test_team_in_an_and_others_list_stays_readable():
    for out in _both("Product Team, Quirin Habermehl and 2 others"):
        assert "Product Team" in out and "Habermehl" not in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("From: Quirin Habermehl", "Habermehl"),
        ("Till: Quirin Habermehl", "Habermehl"),
        ("To: Quirin Habermehl; Ylvi Brennecke", "Brennecke"),
        ("Ylvi Brennecke <ylvi@example.se>", "Brennecke"),
        ("Am 10.12.2026 um 10:00 schrieb Quirin Habermehl:", "Habermehl"),
        ("Den 10 dec. 2026 kl. 10:00 skrev Ylvi Brennecke:", "Brennecke"),
    ],
)
def test_mail_header_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text, kept",
    [
        ("Från: Ylvi Brennecke <ylvi@example.se>", "Från:"),
        ("Von: Ylvi Brennecke <ylvi@example.se>", "Von:"),
        ("From: Product Team", "Product Team"),
        ("De: Recursos Humanos", "Recursos Humanos"),
        ("Acme Support <support@acme.com>", "Acme Support"),
        ("Google Calendar <calendar-notification@google.com>", "Google Calendar"),
    ],
)
def test_mail_header_labels_and_senders_stay_readable(text, kept):
    for out in _both(text):
        assert kept in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Quirin_Habermehl_Passport.pdf", "Habermehl"),
        ("passport-ylvi-brennecke.jpg", "brennecke"),
        ("Habermehl_Quirin_ID.png", "Habermehl"),
        ("NDA_Quirin_Habermehl_signed.pdf", "Habermehl"),
        ("Ylvi_Brennecke_Headshot.jpg", "Brennecke"),
    ],
)
def test_identity_document_file_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text",
    ["Passport_Renewal_Form.pdf", "NDA_Mutual_Template.docx", "Headshot_Guidelines_Brand.pdf",
     "passport-front-scan.jpg", "id-card-back-side.png"],
)
def test_identity_document_templates_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Vergadering met Quirin Habermehl", "Habermehl"),
        ("Gemiste oproep van Ylvi Brennecke", "Brennecke"),
        ("Chiamata persa da Ylvi Brennecke", "Brennecke"),
        ("Wiadomość od Ylvi Brennecke", "Brennecke"),
        ("Reunião com Quirin Habermehl", "Habermehl"),
        ("Ciao Ylvi,", "Ylvi"),
        ("Cześć Quirin,", "Quirin"),
    ],
)
def test_dutch_italian_polish_portuguese_cues_protect_names(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text, kept", [("Olá Ylvi,", "Olá "), ("Ciao a tutti,", "Ciao a tutti"),
                                        ("Messaggio da Google", "Google")])
def test_greeting_words_and_senders_stay_readable(text, kept):
    for out in _both(text):
        assert kept in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Ylvi Brennecke - Signed NDA.pdf", "Brennecke"),
        ("Quirin Habermehl's photo", "Habermehl"),
        ("Recording - Quirin Habermehl - 2026-12-10.mp4", "Habermehl"),
        ("Voice memo from Ylvi Brennecke", "Brennecke"),
    ],
)
def test_voice_photo_and_agreement_titles_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Recording - Sprint Review", "NDA - Acme Corp", "Voice memo from Product Team"])
def test_recording_and_agreement_titles_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Package for Ylvi Brennecke", "Brennecke"),
        ("Reservation for Ylvi Brennecke, party of 4", "Brennecke"),
        ("Table for Quirin Habermehl at 19:00", "Habermehl"),
        ("Guest name: Ylvi Brennecke", "Brennecke"),
        ("Paket till Ylvi Brennecke", "Brennecke"),
        ("Reservierung für Ylvi Brennecke", "Brennecke"),
    ],
)
def test_delivery_and_booking_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Package for Acme Corp", "Booking for Conference Room", "Table for Four People",
                                  "Reservation for Two"])
def test_delivery_and_booking_non_people_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Ylvi Brennecke is on parental leave", "Brennecke"),
        ("Quirin Habermehl är sjuk idag", "Habermehl"),
        ("Ylvi Brennecke har semester", "Brennecke"),
        ("Quirin Habermehl ist im Urlaub", "Habermehl"),
        ("Quirin Habermehl (Away)", "Habermehl"),
        ("Ylvi Brennecke • Active now", "Brennecke"),
        ("Ylvi Brennecke was last seen 5 min ago", "Brennecke"),
    ],
)
def test_absence_and_presence_statuses_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Product Team is out of office", "Help Desk is away", "Build Server (Offline)",
                                  "Status Page - Offline"])
def test_team_and_system_statuses_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Birthday: Quirin Habermehl", "Habermehl"),
        ("Quirin Habermehl fyller 40 idag", "Habermehl"),
        ("Ylvi Brennecke turns 35 today", "Brennecke"),
        ("Ylvi Brennecke's work anniversary", "Brennecke"),
        ("Wedding of Quirin Habermehl and Ylvi Brennecke", "Brennecke"),
        ("Funeral of Quirin Habermehl", "Habermehl"),
        ("Farewell party for Quirin Habermehl", "Habermehl"),
    ],
)
def test_life_event_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Product Launch turns 10 today", "Farewell party for Office Building",
                                  "Birthday: Company Anniversary"])
def test_life_event_phrases_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Ylvi Brennecke commented: Great work!", "Ylvi"),
        ("Quirin Habermehl replied: sounds good", "Quirin"),
        ("Ylvi Brennecke said: thanks", "Brennecke"),
        ("Note from Ylvi Brennecke", "Brennecke"),
        ("Sticky note by Quirin Habermehl", "Habermehl"),
    ],
)
def test_quoted_message_authors_are_pseudonymized_whole(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Release Bot commented: build passed", "Product Team replied",
                                  "Note from Product Team"])
def test_bot_and_team_quoted_messages_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Exit interview - Quirin Habermehl", "Habermehl"),
        ("Performance improvement plan - Ylvi Brennecke", "Brennecke"),
        ("Salary review: Ylvi Brennecke", "Ylvi"),
        ("Hiring decision: Ylvi Brennecke", "Brennecke"),
        ("Shortlist: Quirin Habermehl, Ylvi Brennecke", "Ylvi"),
        ("Offer accepted by Quirin Habermehl", "Quirin"),
        ("Quirin Habermehl has resigned", "Habermehl"),
        ("Ylvi Brennecke was let go", "Brennecke"),
        ("Quirin Habermehl har sagt upp sig", "Quirin"),
    ],
)
def test_employment_decisions_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Exit interview template", "Salary review process 2026", "PIP - Python Packages",
                                  "Promotion: Summer Sale", "Product Team has resigned"])
def test_employment_phrases_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Doctor's note for Quirin Habermehl", "Habermehl"),
        ("Läkarintyg Quirin Habermehl", "Quirin"),
        ("Medical certificate: Quirin Habermehl", "Habermehl"),
        ("Visa application - Quirin Habermehl", "Habermehl"),
        ("Work permit: Ylvi Brennecke", "Brennecke"),
        ("Reference letter for Quirin Habermehl", "Quirin"),
        ("Termination letter - Quirin Habermehl", "Habermehl"),
        ("Certificate of employment - Ylvi Brennecke", "Ylvi"),
        ("Tax return - Ylvi Brennecke 2025", "Brennecke"),
        ("Insurance claim: Ylvi Brennecke", "Brennecke"),
    ],
)
def test_personal_certificates_and_letters_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Visa application - Schengen Requirements", "Insurance claim: Water Damage",
                                  "Tax return - Small Business Guide", "Work permit: Hot Work Area B",
                                  "Termination letter - Free Template"])
def test_certificate_topics_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Ringer Quirin Habermehl…", "Habermehl"),
        ("Inkommande samtal: Quirin Habermehl", "Quirin"),
        ("Recording started by Ylvi Brennecke", "Brennecke"),
        ("Inspelningen startades av Ylvi Brennecke", "Ylvi"),
        ("Ylvi Brennecke reacted ❤️ to your message", "Brennecke"),
    ],
)
def test_call_recording_and_reaction_notices_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Dead Ringer Productions", "Ringer volume settings", "Recording started by Meeting Bot",
                                  "Inkommande samtal: Okänt nummer", "Release Bot reacted 👍 to your message"])
def test_call_notices_without_a_person_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Quirin's iPhone", "Quirin"),
        ("Ylvi Brennecke's MacBook Pro", "Brennecke"),
        ("Ylvi's MacBook Air (2)", "Ylvi"),
        ("AirDrop - Quirin's iPad", "Quirin"),
        ("Bluetooth: Quirin's AirPods Pro", "Quirin"),
    ],
)
def test_device_owner_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Apple's iPhone", "Samsung's Galaxy S24 - Review", "Apple's iPhone 16 launch event",
                                  "Google's Pixel 9"])
def test_device_maker_possessives_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("~/Desktop/Quirin Habermehl CV.pdf", "Habermehl"),
        ("Ylvi Brennecke Resume 2026.docx", "Brennecke"),
        ("Downloads/Quirin Habermehl Passport.jpg", "Quirin"),
    ],
)
def test_spaced_personal_file_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Software Engineer Resume.docx", "Product Manager CV.pdf", "Modern Professional CV.pdf",
                                  "Senior Designer - CV"])
def test_role_and_template_file_names_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Reported by: Ylvi Brennecke", "Brennecke"),
        ("Inlämnad av Quirin Habermehl", "Quirin"),
        ("Opened by Quirin Habermehl 3 days ago", "Habermehl"),
        ("Refund request from Quirin Habermehl", "Habermehl"),
        ("Access request from Ylvi Brennecke", "Ylvi"),
    ],
)
def test_ticket_reporters_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Reported by: Automated Monitoring", "Submitted by Automated Monitoring",
                                  "Opened by Release Bot", "Raised by Customer Success",
                                  "Feature request from Enterprise Customers"])
def test_automated_and_team_reporters_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("People you may know: Ylvi Brennecke", "Brennecke"),
        ("Ylvi Brennecke started a new position as CTO", "Ylvi"),
        ("Quirin Habermehl followed you", "Habermehl"),
        ("Quirin Habermehl is hiring", "Quirin"),
        ("Quirin Habermehl • 1st degree connection", "Habermehl"),
        ("Ylvi Brennecke • 2nd", "Brennecke"),
    ],
)
def test_professional_network_notices_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Acme Corp is hiring", "Product Team started following you", "Version 2 • 1st",
                                  "Engineering Blog • 3rd"])
def test_company_network_notices_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Ylvi Brennecke / Quirin Habermehl - Weekly", "Habermehl"),
        ("Ylvi + Quirin: planning", "Ylvi"),
        ("Weekly 1:1 Ylvi/Quirin", "Quirin"),
        ("Sync: Ylvi Brennecke / Quirin Habermehl", "Brennecke"),
        ("Thanks / Quirin", "Quirin"),
        ("Cheers / Ylvi.", "Ylvi"),
    ],
)
def test_paired_meeting_layouts_and_slash_signoffs_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Frontend / Backend", "Sync: Frontend / Design", "### TypeScript / Node",
                                  "Sales / Marketing - Weekly", "Weekly 1:1 Design/Engineering", "Q1 / Q2 planning",
                                  "Read / Write: planning"])
def test_topic_pairs_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Melding fra Quirin Habermehl", "Habermehl"),
        ("Besked fra Ylvi Brennecke", "Brennecke"),
        ("Viesti henkilöltä Quirin Habermehl", "Quirin"),
    ],
)
def test_nordic_message_senders_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Besked fra IT-afdelingen", "Melding fra Kundeservice"])
def test_nordic_department_senders_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Therapist: Ylvi Brennecke", "Brennecke"),
        ("Behandlare: Quirin Habermehl", "Quirin"),
        ("Tandläkare: Quirin Habermehl", "Habermehl"),
        ("Physio - Ylvi Brennecke", "Ylvi"),
        ("Session with therapist Quirin Habermehl", "Habermehl"),
        ("Doctor: Quirin Habermehl", "Quirin"),
        ("Arzt: Ylvi Brennecke", "Brennecke"),
        ("Prescribed by Quirin Habermehl", "Habermehl"),
    ],
)
def test_care_providers_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Läkare: Vårdcentralen Odenplan", "Dentist: Folktandvården Sergel", "Nurse: Night Shift",
                                  "Doctor: Who Season 3", "Therapist: Online Session", "Doctor - Online Booking"])
def test_clinics_shifts_and_titles_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Teacher: Ylvi Brennecke", "Brennecke"),
        ("Lärare: Quirin Habermehl", "Quirin"),
        ("Klassföreståndare: Ylvi Brennecke", "Ylvi"),
        ("Schüler: Quirin Habermehl", "Habermehl"),
        ("Parent of Ylvi Brennecke", "Brennecke"),
        ("Förälder till Quirin Habermehl", "Habermehl"),
        ("Grades - Ylvi Brennecke", "Ylvi"),
        ("Betyg Quirin Habermehl", "Quirin"),
        ("Report card: Ylvi Brennecke", "Brennecke"),
        ("Frånvaroanmälan Ylvi Brennecke", "Brennecke"),
    ],
)
def test_school_roles_and_pupil_records_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Teacher: Mathematics Department", "Student: Exchange Program", "Grades - Spring Term",
                                  "Report card: Q3 Results", "Parent of Product Team", "Betyg och bedömning"])
def test_school_departments_and_terms_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Plaintiff: Ylvi Brennecke", "Brennecke"),
        ("Defendant: Quirin Habermehl", "Quirin"),
        ("Kärande: Ylvi Brennecke", "Ylvi"),
        ("Lawyer: Ylvi Brennecke", "Brennecke"),
        ("Dödsbo efter Quirin Habermehl", "Habermehl"),
        ("Power of attorney for Ylvi Brennecke", "Brennecke"),
        ("Fullmakt för Quirin Habermehl", "Quirin"),
        ("Will of Quirin Habermehl", "Habermehl"),
        ("Divorce - Ylvi Brennecke", "Ylvi"),
        ("Loan application - Ylvi Brennecke", "Brennecke"),
    ],
)
def test_legal_parties_and_personal_matters_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Defendant: Acme Corp", "Plaintiff: State of California", "Estate of Grace Vineyards",
                                  "Divorce - Legal Guide", "Loan application - Small Business", "Will of the People",
                                  "Attorney: District Attorney Office", "Counsel: Legal Department"])
def test_legal_organizations_and_guides_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Boarding pass - Ylvi Brennecke", "Brennecke"),
        ("Boardingkort Quirin Habermehl", "Quirin"),
        ("E-ticket: Quirin Habermehl", "Habermehl"),
        ("Flight itinerary for Quirin Habermehl", "Habermehl"),
        ("Resplan för Ylvi Brennecke", "Ylvi"),
        ("Itinerary - Quirin Habermehl - SAS", "Quirin"),
        ("Check-in: Quirin Habermehl", "Habermehl"),
    ],
)
def test_travel_documents_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Boarding pass - Mobile App", "Check-in - Online Help", "Itinerary - Day Trip Ideas",
                                  "Itinerary for Rome Weekend", "Check-in: Weekly Team"])
def test_travel_app_and_help_pages_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Lease agreement - Ylvi Brennecke", "Brennecke"),
        ("Hyresavtal Quirin Habermehl", "Quirin"),
        ("Mietvertrag Ylvi Brennecke", "Ylvi"),
        ("Electricity bill for Quirin Habermehl", "Habermehl"),
        ("Membership card - Ylvi Brennecke", "Brennecke"),
        ("Gym membership: Quirin Habermehl", "Habermehl"),
    ],
)
def test_housing_utility_and_membership_records_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Membership card - Gold Tier", "Membership - Premium Plan", "Phone bill - Family Plan",
                                  "Lease agreement - Office Space", "Lease - Car Leasing Options"])
def test_plans_tiers_and_offices_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Chatt med Quirin Habermehl", "Habermehl"),
        ("Unterhaltung mit Ylvi Brennecke", "Brennecke"),
        ("Conversation avec Quirin Habermehl", "Quirin"),
        ("Conversación con Ylvi Brennecke", "Ylvi"),
        ("Chat mit Ylvi Brennecke", "Brennecke"),
        ("Direktmeddelande: Quirin Habermehl", "Habermehl"),
    ],
)
def test_localized_chat_titles_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Chatt med Kundtjänst", "Chat mit dem Support", "Conversation avec Service Client"])
def test_localized_support_chats_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Å vegne av Ylvi Brennecke", "Brennecke"),
        ("Im Auftrag von Ylvi Brennecke", "Ylvi"),
        ("De la part de Quirin Habermehl", "Habermehl"),
        ("En nombre de Ylvi Brennecke", "Brennecke"),
        ("Delegerad till Ylvi Brennecke", "Ylvi"),
        ("Introduced by Quirin Habermehl", "Quirin"),
        ("Presented by Ylvi Brennecke", "Brennecke"),
    ],
)
def test_delegation_and_introduction_phrases_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["De la part de Service Client", "Presented by Product Team", "En nombre de la Empresa"])
def test_delegation_to_desks_and_teams_stays_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text", ["Privacy Policy - Telegram", "Terms of Service - Signal", "Help Center - WhatsApp",
                                  "Log In - Messenger", "Gaming Video | Facebook", "Business Suite | Facebook"])
def test_messenger_site_pages_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text, leaked", [("Quirin Habermehl - Signal", "Habermehl"), ("WhatsApp - Ylvi Brennecke", "Ylvi")])
def test_messenger_chats_still_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Senast redigerad av Quirin Habermehl", "Habermehl"),
        ("Ägare: Quirin Habermehl", "Quirin"),
        ("Besitzer: Ylvi Brennecke", "Brennecke"),
        ("Geteilt mit Ylvi Brennecke", "Ylvi"),
        ("Partagé avec Quirin Habermehl", "Habermehl"),
    ],
)
def test_localized_document_metadata_is_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Ägare: Ekonomiavdelningen", "Geteilt mit dem Team", "Redigerad av Release Bot",
                                  "Propriétaire: Service Juridique"])
def test_localized_document_metadata_for_units_stays_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Reviewed-by: Ylvi Brennecke", "Brennecke"),
        ("Tested-by: Quirin Habermehl", "Quirin"),
        ("Quirin Habermehl pushed 3 commits", "Habermehl"),
        ("Ylvi Brennecke opened this pull request", "Ylvi"),
        ("Ylvi Brennecke self-assigned this", "Brennecke"),
        ("Quirin Habermehl added the bug label", "Habermehl"),
    ],
)
def test_code_review_timeline_people_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["GitHub Actions pushed 1 commit", "Release Bot opened this pull request",
                                  "Reviewed-by: Platform Team", "Code Owners requested a review"])
def test_code_review_bots_and_teams_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Your appointment with Ylvi Brennecke is confirmed", "Brennecke"),
        ("Booking confirmed with Quirin Habermehl", "Quirin"),
        ("Bokad tid hos Ylvi Brennecke", "Ylvi"),
        ("Termin bei Quirin Habermehl", "Habermehl"),
        ("Cita con Quirin Habermehl", "Habermehl"),
        ("Tid hos Quirin Habermehl", "Quirin"),
    ],
)
def test_appointment_confirmations_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Appointment with Customer Support", "Termin bei der Bank", "Tid hos Folktandvården",
                                  "Besök hos Kundtjänst"])
def test_appointments_with_businesses_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("You sent $20 to Quirin Habermehl", "Habermehl"),
        ("Quirin Habermehl sent you €15", "Quirin"),
        ("Ylvi Brennecke requested $40.00", "Brennecke"),
        ("Request from Ylvi Brennecke for $40", "Ylvi"),
        ("Überweisung an Ylvi Brennecke", "Brennecke"),
        ("Zahlung von Quirin Habermehl", "Habermehl"),
    ],
)
def test_payment_notices_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["You sent $20 to Netflix", "Swish till Röda Korset", "Paid Search Campaign",
                                  "Paid Invoice #1234", "Release Bot sent you 3 alerts"])
def test_merchant_and_campaign_payments_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Ylvi Brennecke 9:41 AM", "Brennecke"),
        ("Quirin Habermehl — Today at 09:41", "Quirin"),
        ("Ylvi Brennecke • 2m", "Ylvi"),
        ("Quirin Habermehl in #general: deploy done", "Habermehl"),
    ],
)
def test_chat_message_headers_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Release Bot 9:41 AM", "Product Team • 2m", "Weekly Sync — Today at 10:00",
                                  "Store Hours 9:00 AM", "Deploy Pipeline in #releases: green",
                                  "Daily Standup Today at 09:30"])
def test_bot_team_and_event_headers_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("me, Quirin 3", "Quirin"),
        ("Quirin, me (3)", "Quirin"),
        ("Ylvi Brennecke, me 4", "Brennecke"),
        ("Quirin Habermehl, Ylvi .. me 7", "Ylvi"),
        ("jag, Quirin 3", "Quirin"),
    ],
)
def test_thread_sender_lists_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


def test_thread_sender_list_keeps_an_existing_hosted_token():
    redactor = PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[])
    token = redactor.text("Hi Quirin,").split()[1].rstrip(",")
    assert redactor.text("me, Quirin 3") == f"me, {token} 3"


@pytest.mark.parametrize("text", ["Sales, me 3", "Inbox, me 2", "GitHub, me 4"])
def test_service_and_folder_sender_lists_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Welcome aboard, Ylvi Brennecke!", "Brennecke"),
        ("Herzlich willkommen, Ylvi Brennecke", "Ylvi"),
        ("Say hi to Quirin Habermehl", "Habermehl"),
        ("Shoutout to Quirin Habermehl for the fix", "Quirin"),
        ("Kudos to Ylvi Brennecke", "Brennecke"),
    ],
)
def test_welcomes_and_kudos_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Say hi to Copilot", "Kudos to Platform Team", "Happy Birthday Party",
                                  "Welcome aboard, New Hires!", "Bienvenue sur Notion", "Meet Google Gemini"])
def test_welcomes_for_products_and_teams_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Organizer: Ylvi Brennecke", "Brennecke"),
        ("Arrangör: Quirin Habermehl", "Quirin"),
        ("Organisateur : Ylvi Brennecke", "Ylvi"),
        ("Teilnehmer: Ylvi Brennecke", "Brennecke"),
        ("Invitees: Quirin Habermehl (organizer), Ylvi Brennecke", "Brennecke"),
        ("Attendees: Quirin Habermehl (Organizer), Ylvi Brennecke (Optional)", "Ylvi"),
        ("Required: Habermehl, Quirin; Brennecke, Ylvi", "Habermehl"),
    ],
)
def test_calendar_organizer_and_participant_fields_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Required: Laptop, Charger", "Optional: Lunch Provided", "Organizer: Platform Team",
                                  "Organizer: Meetup Stockholm", "Participant: Guest User"])
def test_calendar_items_and_teams_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("Happy birthday Ylvi!", "Ylvi"),
        ("Grattis på födelsedagen Quirin!", "Quirin"),
        ("Congrats Ylvi!", "Ylvi"),
        ("Congratulations Quirin, well deserved", "Quirin"),
        ("Alles Gute zum Geburtstag Ylvi", "Ylvi"),
    ],
)
def test_birthday_and_congratulation_first_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Happy Birthday Party", "Grattis Sverige!", "Congratulations Team!", "Congrats Everyone",
                                  "Happy birthday to you", "Congratulations on your promotion",
                                  "Happy Birthday Song", "Congratulations Card Template"])
def test_celebrations_for_groups_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Get well soon Ylvi!", "Ylvi"),
        ("Get well soon, Quirin Habermehl!", "Habermehl"),
        ("Krya på dig Ylvi!", "Ylvi"),
        ("Gute Besserung Ylvi!", "Ylvi"),
        ("Condolences to Ylvi", "Ylvi"),
        ("My condolences Quirin, so sorry", "Quirin"),
        ("Farewell Quirin!", "Quirin"),
        ("Good luck Ylvi!", "Ylvi"),
        ("Lycka till Quirin!", "Quirin"),
    ],
)
def test_get_well_condolence_and_farewell_wishes_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Get Well Soon Card", "Get Well Soon Cards - Etsy", "Farewell Party - Friday",
                                  "Farewell Tour 2027", "Good luck Everyone!", "Farewell Summer Party",
                                  "Gute Besserung Wünsche", "Viel Glück Morgen", "Condolences Card Template",
                                  "Get Well Soon Flowers", "Farewell Letter Template"])
def test_title_cased_wish_items_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Gift for Quirin Habermehl", "Habermehl"),
        ("Present till Ylvi Brennecke", "Brennecke"),
        ("Delivery to Quirin Habermehl", "Habermehl"),
        ("Leverans till Ylvi Brennecke", "Brennecke"),
        ("Quirin Habermehl left a voicemail", "Habermehl"),
        ("Quirin Habermehl left you a voice message", "Habermehl"),
        ("Please sign: Employment Agreement - Quirin Habermehl", "Habermehl"),
        ("Offer letter - Quirin Habermehl.pdf", "Habermehl"),
    ],
)
def test_gift_delivery_voicemail_and_offer_names_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Gift for Mother's Day", "Gift for Him - Amazon", "Gifts for Kids Under 10",
                                  "Delivery to Stockholm", "Delivery to Home Address", "Free Delivery to United States",
                                  "Employment Agreement Template", "Presents for Christmas", "Gifts for Women - Etsy"])
def test_gift_and_delivery_audiences_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Quirin Habermehl is out sick today", "Habermehl"),
        ("Ylvi Brennecke - sick leave", "Brennecke"),
        ("Sick leave: Ylvi Brennecke", "Brennecke"),
        ("Sjukskriven: Ylvi Brennecke", "Brennecke"),
        ("Ylvi Brennecke är sjukskriven", "Brennecke"),
        ("Föräldraledig: Quirin Habermehl", "Habermehl"),
        ("Quirin Habermehl (föräldraledig)", "Habermehl"),
        ("Ylvi Brennecke (sick)", "Brennecke"),
        ("OOO - Ylvi Brennecke", "Brennecke"),
        ("Quirin Habermehl is pregnant", "Habermehl"),
        ("Ylvi Brennecke - maternity leave", "Brennecke"),
        ("Ylvi Brennecke krankgeschrieben", "Brennecke"),
        ("Rehabiliteringsmöte Ylvi Brennecke", "Brennecke"),
        ("Return to work plan - Ylvi Brennecke", "Brennecke"),
        ("Ylvi Brennecke - medical appointment", "Brennecke"),
        ("Ylvi Brennecke VAB idag", "Brennecke"),
        ("VAB: Quirin Habermehl", "Habermehl"),
        ("Ylvi is out sick today", "Ylvi"),
        ("Sick leave: Ylvi", "Ylvi"),
        ("Ylvi (sick)", "Ylvi"),
        ("Quirin är sjukskriven", "Quirin"),
        ("Ylvi ist krankgeschrieben", "Ylvi"),
        ("Quirin vabbar idag", "Quirin"),
    ],
)
def test_absence_and_health_titles_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Sick Leave Policy - Confluence", "Parental Leave - Policy Overview",
                                  "Out of Office - Auto Reply Settings", "OOO: Christmas Break",
                                  "Medical Appointment - Booking", "Rehab Plan Template", "Return to Work - Guidelines",
                                  "VAB - Försäkringskassan", "Föräldraledighet - Försäkringskassan",
                                  "Urlaub - Costa Rica", "Vacation - Summer Rentals", "Pregnancy - Week 12",
                                  "Sick leave: Policy", "Python is sick", "Team (sick)", "Monday (sick)"])
def test_absence_policies_and_places_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Patient: Ylvi Brennecke", "Brennecke"),
        ("Prescription for Ylvi Brennecke", "Brennecke"),
        ("Lab results - Quirin Habermehl", "Habermehl"),
        ("Provsvar Ylvi Brennecke", "Brennecke"),
        ("Vaccination record - Ylvi Brennecke", "Brennecke"),
        ("Diagnosis: Ylvi Brennecke", "Brennecke"),
        ("Remiss - Ylvi Brennecke", "Brennecke"),
        ("Referral for Quirin Habermehl", "Habermehl"),
        ("X-ray - Ylvi Brennecke.jpg", "Brennecke"),
        ("MRI report Quirin Habermehl.pdf", "Habermehl"),
        ("Blood test Ylvi Brennecke", "Brennecke"),
        ("Medication list: Quirin Habermehl", "Habermehl"),
        ("Care plan - Ylvi Brennecke", "Brennecke"),
        ("Vårdplan Ylvi Brennecke", "Brennecke"),
        ("Befund - Quirin Habermehl", "Habermehl"),
    ],
)
def test_medical_record_titles_pseudonymize_the_patient(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Lab Results Dashboard", "Patient Portal - Login", "Prescription Drug List - Medicare",
                                  "Test Results - CI Pipeline", "Care Plan Template", "Referral Program - Dropbox",
                                  "Überweisung - Deutsche Bank", "Diagnosis - Kidney Disease", "Rezept: Apfel Strudel",
                                  "Prescriptions - Walgreens Pharmacy", "Blood Test Results Explained",
                                  "Patient Zero - Netflix"])
def test_medical_pages_without_a_patient_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Utvecklingssamtal Ylvi", "Ylvi"),
        ("Förskola - Ylvi Brennecke", "Brennecke"),
        ("Frånvaro: Ylvi Brennecke", "Brennecke"),
        ("Ylvi Brennecke - Klass 3B", "Brennecke"),
        ("Barn: Ylvi Brennecke", "Brennecke"),
        ("Child: Ylvi Brennecke", "Brennecke"),
        ("Pickup Ylvi from school", "Ylvi"),
        ("Hämta Ylvi på förskolan", "Ylvi"),
        ("Ylvi Brennecke - IEP meeting", "Brennecke"),
        ("Parent-teacher conference - Ylvi Brennecke", "Brennecke"),
        ("Lämna Ylvi kl 8", "Ylvi"),
        ("Tandläkare Ylvi", "Ylvi"),
        ("Vaccination Ylvi 12 mån", "Ylvi"),
        ("BVC - Ylvi", "Ylvi"),
    ],
)
def test_child_school_and_care_titles_pseudonymize_the_child(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Klass 3B - Skolplattformen", "Utvecklingssamtal - Mall", "Hämta Paket på Posten",
                                  "Pickup Order from Store", "Drop off Package at UPS", "Vaccination Schedule 2027",
                                  "Tandläkare Folktandvården", "Förskola - Stockholms Stad", "Frånvaro - Skolplattformen",
                                  "Fritids - Höstlov Schema", "Bring Snacks to Party", "Barn Owl Sanctuary",
                                  "Pickup Truck Deals", "Pick up Groceries", "Klasse 4a - Elternabend"])
def test_school_errands_and_schedules_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Lön - Ylvi Brennecke", "Brennecke"),
        ("Salary: Quirin Habermehl", "Habermehl"),
        ("Gehalt Ylvi Brennecke", "Brennecke"),
        ("Faktura till Quirin Habermehl", "Habermehl"),
        ("Skuld - Ylvi Brennecke", "Brennecke"),
        ("Debt collection - Quirin Habermehl", "Habermehl"),
        ("Inkasso: Ylvi Brennecke", "Brennecke"),
        ("Kronofogden - Quirin Habermehl", "Habermehl"),
    ],
)
def test_pay_and_debt_titles_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Salary Benchmark - Levels.fyi", "Bonus Structure 2027", "Lön - Utbetalningsdag",
                                  "Bonus - Extra Features", "Salary - Software Engineer", "Debt - Credit Karma",
                                  "Inkasso - Intrum Justitia", "Gehalt Rechner - Brutto Netto", "Salary: Senior Developer"])
def test_pay_benchmarks_and_agencies_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Polisanmälan - Ylvi Brennecke", "Brennecke"),
        ("Police report - Quirin Habermehl", "Habermehl"),
        ("Anzeige gegen Quirin Habermehl", "Habermehl"),
        ("Strafanzeige - Ylvi Brennecke", "Brennecke"),
        ("Court case: Quirin Habermehl", "Habermehl"),
        ("Asylum application - Quirin Habermehl", "Habermehl"),
        ("Asylansökan Ylvi Brennecke", "Brennecke"),
        ("Migrationsverket - Quirin Habermehl", "Habermehl"),
        ("Criminal record - Quirin Habermehl", "Habermehl"),
        ("Belastningsregister Ylvi Brennecke", "Brennecke"),
        ("Restraining order against Quirin Habermehl", "Habermehl"),
        ("Kontaktförbud - Ylvi Brennecke", "Brennecke"),
        ("Orosanmälan - Ylvi Brennecke", "Brennecke"),
        ("Social services - Quirin Habermehl", "Habermehl"),
        ("Socialtjänsten - Ylvi Brennecke", "Brennecke"),
    ],
)
def test_police_court_and_immigration_titles_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Police Report Template", "Polisanmälan - Polisen.se", "Court Case Search - PACER",
                                  "Asylum Statistics 2027", "Social Services - City Of Boston",
                                  "Socialtjänsten - Stockholms Stad", "Criminal Record Check - Gov.uk",
                                  "Migrationsverket - Work Permit", "Complaint against Comcast Xfinity",
                                  "Social Services Department"])
def test_police_and_agency_pages_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Fackmedlemskap Quirin Habermehl", "Habermehl"),
        ("Medlemsansökan - Ylvi Brennecke", "Brennecke"),
        ("Gewerkschaftsmitglied Quirin Habermehl", "Habermehl"),
        ("Partimedlem: Ylvi Brennecke", "Brennecke"),
        ("Baptism - Ylvi Brennecke", "Brennecke"),
        ("Dop - Quirin Habermehl", "Habermehl"),
        ("Konfirmation Ylvi Brennecke", "Brennecke"),
        ("Utträde ur Svenska kyrkan - Ylvi Brennecke", "Brennecke"),
        ("Disability card - Quirin Habermehl", "Habermehl"),
        ("Handikappintyg Ylvi Brennecke", "Brennecke"),
        ("Schwerbehindertenausweis Quirin Habermehl", "Habermehl"),
        ("Therapy notes - Ylvi Brennecke", "Brennecke"),
        ("Terapianteckningar Quirin Habermehl", "Habermehl"),
    ],
)
def test_union_faith_and_disability_records_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Union Membership Benefits", "Fackmedlemskap - Unionen", "Baptism Invitation Template",
                                  "Medlemsansökan - Friskis Svettis", "Konfirmation - Svenska Kyrkan",
                                  "Order Confirmation - Amazon", "Dop - Inbjudan Mall", "Behandlingsplan Mall",
                                  "Christening Gown - Etsy", "Disability Card - Benefits Overview"])
def test_membership_and_faith_pages_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Ylvi's therapy appointment", "Ylvi"),
        ("Quirin's diagnosis", "Quirin"),
        ("Ylvi's prescription", "Ylvi"),
        ("Quirin's sick leave", "Quirin"),
        ("Ylvi Brennecke's diagnosis", "Brennecke"),
        ("Quirin Habermehl's therapy notes", "Habermehl"),
        ("Ylvi's lab results", "Ylvi"),
        ("Quirin's medication", "Quirin"),
        ("Quirin Habermehls läkartid", "Habermehl"),
        ("Join Ylvi's therapy session", "Ylvi"),
    ],
)
def test_possessive_health_records_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Apple's health app", "Google's medical AI", "Netflix's therapy show",
                                  "Python's test results", "Microsoft's MRI", "Everyone's medication",
                                  "Today's lab results", "Yesterday's blood test", "Patient's diagnosis",
                                  "Child's medication", "Mom's prescription", "Dog's medication"])
def test_possessive_health_of_things_and_relatives_stays_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Ylvi, 29 - Tinder", "Ylvi"),
        ("Quirin, 34 | Hinge", "Quirin"),
        ("You matched with Ylvi!", "Ylvi"),
        ("New match: Ylvi", "Ylvi"),
        ("Ylvi sent you a like", "Ylvi"),
        ("Ylvi Brennecke - Grindr", "Brennecke"),
        ("Date with Quirin", "Quirin"),
        ("Dejt med Ylvi", "Ylvi"),
        ("Quirin liked you", "Quirin"),
    ],
)
def test_dating_app_people_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Tinder - Dating App", "Hinge | Dating app designed to be deleted",
                                  "Bumble - Date, Meet, Network", "Match Group Investor Relations",
                                  "Date with Destiny - Netflix", "Dating App Ideas - Tinder", "Tinder Gold - Tinder",
                                  "Safety Center - Bumble", "Profile Settings | Hinge", "Grindr - Gay chat"])
def test_dating_app_pages_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Ylvi is at Home", "Ylvi"),
        ("Quirin arrived at Work", "Quirin"),
        ("Ylvi left School", "Ylvi"),
        ("Find My - Ylvi", "Ylvi"),
        ("Ylvi's location", "Ylvi"),
        ("Life360 - Quirin", "Quirin"),
        ("Ylvi is 2 km away", "Ylvi"),
        ("Hitta - Ylvi", "Ylvi"),
        ("Ylvi Brennecke checked in at Espresso House", "Brennecke"),
        ("Quirin är hemma", "Quirin"),
        ("Ylvi har lämnat skolan", "Ylvi"),
    ],
)
def test_shared_location_updates_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Find My - Devices", "Life360 - Family Locator", "Release is at Risk",
                                  "Everything is at Stake", "Google's location", "Office location",
                                  "Server is 5 ms away", "The meeting is at Noon", "Python is at Version 3"])
def test_location_idioms_and_app_pages_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Interview with Ylvi", "Ylvi"),
        ("Intervju med Quirin", "Quirin"),
        ("Phone screen - Ylvi", "Ylvi"),
        ("Candidate: Ylvi", "Ylvi"),
        ("Reference call for Quirin", "Quirin"),
        ("Onboarding: Ylvi", "Ylvi"),
        ("Exit interview - Quirin", "Quirin"),
        ("Lönesamtal Ylvi", "Ylvi"),
        ("Performance review: Quirin", "Quirin"),
        ("Feedback for Ylvi", "Ylvi"),
        ("1:1 Ylvi", "Ylvi"),
        ("1:1 Ylvi - Zoom", "Ylvi"),
    ],
)
def test_single_first_names_in_hr_conversations_are_pseudonymized(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Interview with Microsoft", "Phone screen - Template", "Onboarding Guide",
                                  "Feedback for Design Team", "Onboarding Checklist", "Candidate: Status",
                                  "Performance review: Questions", "Feedback for Everyone", "1:1 Notes",
                                  "Onboarding Week", "Candidate Experience", "Onboarding Day",
                                  "Exit interview Questions", "Feedback for Product", "1:1 Agenda"])
def test_hr_headings_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Ylvi's address", "Ylvi"),
        ("Ylvi Brennecke, Storgatan 1, Stockholm", "Brennecke"),
        ("Quirin Habermehl - Hauptstraße 5, Berlin", "Habermehl"),
        ("Address for Quirin", "Quirin"),
        ("Adress till Ylvi", "Ylvi"),
        ("Ylvi's phone number", "Ylvi"),
        ("Telefonnummer till Quirin", "Quirin"),
        ("Quirin's email", "Quirin"),
        ("Kontakt: Quirin Habermehl", "Habermehl"),
        ("Ylvi Brennecke - Contact info", "Brennecke"),
        ("Ansprechpartner: Quirin Habermehl", "Habermehl"),
    ],
)
def test_contact_details_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Office address", "Our address - Contact", "Contact: Sales", "Google's address",
                                  "Address for Delivery", "Phone number for Support", "Kontakt: Kundtjänst",
                                  "Contact info - Support", "Company's email", "Adress till Fakturering"])
def test_company_contact_details_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Payee: Quirin Habermehl", "Habermehl"),
        ("Betalningsmottagare: Ylvi Brennecke", "Brennecke"),
        ("Fordonsägare: Quirin Habermehl", "Habermehl"),
    ],
)
def test_payee_and_vehicle_owner_fields_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Beneficiary: Charity Foundation", "Landlord: Property Management",
                                  "Payee: Electric Company", "Hyresvärd: Brf Solgläntan",
                                  "Account holder: Business Account"])
def test_organizations_in_ownership_fields_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Quirin (@quirin) on TikTok", "quirin"),
        ("Ylvi Brennecke (@ylvi.b) | Threads", "ylvi.b"),
        ("Quirin Habermehl (quirinh) · GitHub", "quirinh"),
        ("Quirin Habermehl (quirinh) · GitHub", "Habermehl"),
    ],
)
def test_tiktok_threads_and_github_profiles_pseudonymize_name_and_handle(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["facebook/react · GitHub", "Pull requests · GitHub", "Explore - TikTok",
                                  "Machine Learning - Google Scholar", "Advanced Search - Google Scholar"])
def test_site_pages_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Fwd: Ylvi Brennecke CV", "Brennecke"),
        ("Re: Quirin Habermehl application", "Habermehl"),
        ("Ylvi Brennecke Resume 2026", "Brennecke"),
        ("Quirin Habermehl declined: Weekly sync", "Habermehl"),
        ("Ylvi Brennecke would like to join your team", "Brennecke"),
    ],
)
def test_forwarded_applications_and_rsvps_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Re: Senior Developer application", "Fwd: Mobile App application",
                                  "Re: Job Application", "Re: Google Cloud application", "Software Engineer Resume",
                                  "Modern Professional CV", "Visa Application", "Re: Grant Application",
                                  "Loan Application", "Web Application", "Spring Boot Application",
                                  "Accepted: Weekly Sync", "Declined: Team Lunch"])
def test_generic_applications_and_rsvps_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize("text", ["Everyone liked you", "Date with Friends", "Someone mentioned you",
                                  "Everybody reacted to your message", "Nobody replied"])
def test_group_words_are_never_names(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


@pytest.mark.parametrize(
    "text,leaked",
    [
        ("Ylvi's farewell party", "Ylvi"),
        ("Quirin's funeral", "Quirin"),
        ("Ylvi's 40th birthday", "Ylvi"),
        ("Quirin's birthday!", "Quirin"),
        ("Ylvi's wedding - Photos", "Ylvi"),
        ("Quirin's baby shower", "Quirin"),
    ],
)
def test_possessive_life_events_pseudonymize_the_person(text, leaked):
    for out in _both(text):
        assert leaked not in out


@pytest.mark.parametrize("text", ["Apple's birthday event", "Mom's birthday", "Google's birthday",
                                  "Today's birthday", "Netflix's wedding", "Everyone's birthday",
                                  "Python's birthday", "Sweden's wedding"])
def test_possessive_events_of_things_stay_readable(text):
    local, hosted = _both(text)
    assert local == text
    assert "PERSON_" not in hosted


def test_capitalized_and_lowercase_names_beside_hr_documents_are_pseudonymized():
    for text, name in [
        ("QUIRIN HABERMEHL - CV.pdf", "QUIRIN"),
        ("CV - QUIRIN HABERMEHL", "HABERMEHL"),
        ("Sick leave: YLVI BRENNECKE", "BRENNECKE"),
        ("ylvi_brennecke_payslip.pdf", "brennecke"),
        ("lab-results-quirin-habermehl.pdf", "habermehl"),
        ("cv-ylvi-brennecke.pdf", "brennecke"),
    ]:
        for out in _both(text):
            assert name not in out, (text, out)
            assert "PERSON_" in out, (text, out)


def test_capitalized_headings_and_generic_cv_file_names_stay_readable():
    for text in [
        "QUARTERLY REVIEW - SALES TEAM",
        "CV - SOFTWARE ENGINEER",
        "CONTRACT - NDA TEMPLATE",
        "SICK LEAVE - POLICY OVERVIEW",
        "PAYSLIP - NOVEMBER 2026",
        "CV - MODERN TEMPLATE",
        "my_final_cv.pdf",
        "updated_resume.pdf",
        "company-contract-template.pdf",
    ]:
        for out in _both(text):
            assert out == text, (text, out)


def test_patient_workflow_labels_stay_readable_but_patient_names_do_not():
    for text in ["Patient: NEW REGISTRATION", "Patient: New Registration", "Patient: Test Patient",
                 "Patient: Unknown", "Patientnamn: Okänd"]:
        for out in _both(text):
            assert out == text, (text, out)
    for text, name in [("Patient: Ylvi Brennecke", "Brennecke"), ("Patient: Holm, Sven", "Holm")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_warning_severance_tax_and_spaced_cv_file_names_are_pseudonymized():
    for text, name in [
        ("Warning letter – Quirin Habermehl", "Habermehl"),
        ("Severance agreement Quirin Habermehl.pdf", "Habermehl"),
        ("Tax return 2025 - Ylvi Brennecke", "Brennecke"),
        ("Tax return 2025 for Ylvi Brennecke", "Brennecke"),
        ("Deklaration 2025 Ylvi Brennecke", "Brennecke"),
        ("ylvi brennecke cv.pdf", "brennecke"),
        ("the updated ylvi brennecke resume.docx", "brennecke"),
        ("Deklaration - Mina Andersson", "Andersson"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_role_file_names_templates_and_swedish_portal_titles_stay_readable():
    for text in [
        "my final cv.pdf",
        "software engineer cv.pdf",
        "senior developer resume.pdf",
        "project manager cv.pdf",
        "new hire contract.pdf",
        "Tax Return 2025 - Final Version",
        "Deklaration 2025 - Skatteverket",
        "Severance Package Overview",
        "Warning Letter Template",
        "Mina Sidor",
        "Kronofogden - Mina Sidor",
        "Deklaration - Mina Sidor",
        "Mina Sidor - Skatteverket",
        "Mina Meddelanden",
    ]:
        for out in _both(text):
            assert out == text, (text, out)


def test_names_on_legal_family_and_bank_documents_are_pseudonymized():
    for text, name in [
        ("Kontoutdrag - Ylvi Brennecke", "Brennecke"),
        ("Bank statement - Ylvi Brennecke", "Brennecke"),
        ("Divorce papers - Quirin Habermehl", "Habermehl"),
        ("Last will - Quirin Habermehl", "Habermehl"),
        ("Power of attorney - Quirin Habermehl", "Habermehl"),
        ("Fullmakt Quirin Habermehl", "Habermehl"),
        ("Bouppteckning - Quirin Habermehl", "Habermehl"),
        ("Vollmacht Quirin Habermehl", "Habermehl"),
        ("Vårdnad - Ylvi Brennecke", "Brennecke"),
        ("Death certificate - Quirin Habermehl", "Habermehl"),
        ("Marriage certificate - Ylvi Brennecke", "Brennecke"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_legal_document_forms_and_agencies_stay_readable():
    for text in ["Power of Attorney Form", "Bank Statement - November 2026", "Fullmakt - Skatteverket",
                 "Fullmakt Mall", "Divorce Rates In Europe", "Personbevis - Skatteverket",
                 "Vollmacht Vorlage", "Last Will Template"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_names_on_school_credit_and_pension_documents_are_pseudonymized():
    for text, name in [
        ("Academic transcript - Ylvi Brennecke", "Brennecke"),
        ("Examensbevis - Ylvi Brennecke", "Brennecke"),
        ("Diploma - Ylvi Brennecke", "Brennecke"),
        ("Grade report - Ylvi Brennecke", "Brennecke"),
        ("Credit report - Quirin Habermehl", "Habermehl"),
        ("Kreditupplysning Quirin Habermehl", "Habermehl"),
        ("Schufa Auskunft Quirin Habermehl", "Habermehl"),
        ("Pension statement - Quirin Habermehl", "Habermehl"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_school_and_credit_headings_with_institutions_stay_readable():
    for text in ["Diploma Frame Ideas", "Diploma Supplement - KTH", "Credit Report Explained",
                 "Schufa Auskunft Kostenlos", "Pensionsbesked 2026 - Pensionsmyndigheten",
                 "Examensbevis - Lunds Universitet", "Diploma - Stockholm University"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_possessives_before_hr_pay_and_legal_papers_are_pseudonymized():
    for text, name in [
        ("Fwd: Quirin's termination", "Quirin"),
        ("Quirin's severance agreement", "Quirin"),
        ("Ylvi's payslip November 2026", "Ylvi"),
        ("Quirin's performance review", "Quirin"),
        ("Ylvi's CV", "Ylvi"),
        ("Quirin's warning letter", "Quirin"),
        ("Ylvi's tax return 2025", "Ylvi"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_possessives_of_roles_parties_and_companies_before_hr_papers_stay_readable():
    for text in ["Python's performance review", "Apple's severance agreement", "Today's payslip run",
                 "Everyone's performance review", "The Manager's CV", "The Candidate's resume",
                 "The Tenant's contract", "Customer's bank statement", "CEO's contract"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_single_names_beside_care_appointments_and_sick_status_are_pseudonymized():
    for text, name in [
        ("Dentist - Quirin", "Quirin"),
        ("Psykolog: Ylvi", "Ylvi"),
        ("Therapy with Quirin", "Quirin"),
        ("Physio - Ylvi", "Ylvi"),
        ("Ylvi - Tandläkare", "Ylvi"),
        ("Quirin: dentist 14:00", "Quirin"),
        ("Hämta Emil förskola", "Emil"),
        ("Emil sjuk", "Emil"),
        ("Emil hemma sjuk idag", "Emil"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_care_service_headings_stay_readable():
    for text in ["Therapy - Overview", "Dentist - Booking", "Psykolog Stockholm", "Physio - Exercises",
                 "Status: sick", "Therapy with Horses", "Doctor Who", "Psychologist Salary", "Book Doctor",
                 "Online Therapy", "Couples Therapy", "Feeling sick", "Doctor - Stockholm"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_first_names_in_welcomes_condolences_and_personal_messages_are_pseudonymized():
    for text, name in [
        ("Welcome to the team, Quirin!", "Quirin"),
        ("Herzlichen Glückwunsch Quirin", "Quirin"),
        ("Sorry for your loss, Ylvi", "Ylvi"),
        ("Beklagar sorgen Ylvi", "Ylvi"),
        ("Miss you Quirin", "Quirin"),
        ("I love you Ylvi", "Ylvi"),
        ("Godnatt Ylvi", "Ylvi"),
        ("Willkommen im Team, Quirin", "Quirin"),
        ("Welcome back Ylvi!", "Ylvi"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_title_case_message_headings_and_relatives_stay_readable():
    for text in ["Welcome to the team!", "Welcome Back Offer", "Good Night Moon", "Love you Mom",
                 "Love You Forever", "Welcome Aboard Package", "Love you Too", "Willkommen Berlin",
                 "Miss you Everyone", "Godnatt Sverige"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_single_names_in_hospital_illness_dismissal_and_death_statements_are_pseudonymized():
    for text, name in [
        ("Ylvi är på sjukhuset", "Ylvi"),
        ("Quirin ist im Krankenhaus", "Quirin"),
        ("Quirin is in hospital", "Quirin"),
        ("Ylvi har fått cancer", "Ylvi"),
        ("Quirin has cancer", "Quirin"),
        ("Quirin got fired", "Quirin"),
        ("Ylvi blev uppsagd", "Ylvi"),
        ("Quirin wurde gekündigt", "Quirin"),
        ("Quirin passed away", "Quirin"),
        ("Ylvi gick bort", "Ylvi"),
        ("Quirin ist verstorben", "Quirin"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_relatives_and_system_objects_in_life_statements_stay_readable():
    for text in ["Python got fired", "Everyone got fired", "Mom is in hospital", "Event got fired twice",
                 "Webhook got fired", "Trigger was fired", "Grandma passed away", "Server has died",
                 "Lambda has died"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_single_names_with_pronoun_tags_are_pseudonymized():
    for text, name in [("Ylvi (she/her)", "Ylvi"), ("Quirin (he/him) - Slack", "Quirin"),
                       ("Ylvi (hon/henne)", "Ylvi")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Team (they/them)", "Everyone (they/them)", "Springfield (IL)", "Austin (TX)"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_surname_first_and_initial_names_beside_hr_documents_are_pseudonymized():
    for text, name in [
        ("Brennecke, Ylvi - Lab Results", "Brennecke"),
        ("BRENNECKE, Ylvi - Payslip", "Ylvi"),
        ("Habermehl Q. - Performance Review", "Habermehl"),
        ("Q. Habermehl - Payslip", "Habermehl"),
        ("Y. Brennecke CV.pdf", "Brennecke"),
        ("Ylvi B. - Termination", "Ylvi"),
        ("Quirin H. (sick)", "Quirin"),
        ("Payslip - Brennecke, Ylvi", "Brennecke"),
        ("Contract - Q. Habermehl", "Habermehl"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    local, hosted = _both("Brennecke, Ylvi - Lab Results")
    assert hosted.split()[0] == _both("Ylvi Brennecke - Lab Results")[1].split()[0]


def test_departments_companies_and_places_with_commas_stay_readable():
    for text in ["Sales, Marketing - Performance Review", "Q3 Review - Payslip", "Inc. - Contract",
                 "Payroll, Finance - Policy", "U.S. - Tax return", "Acme, Inc - Contract",
                 "Plan B. - Contract", "Option A. - Offer letter", "Amazon, Inc. - Contract",
                 "Stockholm, Sweden - Contract", "Berlin, Germany - Contract"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_leave_requests_and_hr_workflow_notifications_are_pseudonymized():
    for text, name in [
        ("Ylvi Brennecke's medical leave", "Brennecke"),
        ("Ylvi's maternity leave", "Ylvi"),
        ("Ylvi Brennecke requested sick leave", "Brennecke"),
        ("Quirin Habermehl submitted a resignation", "Habermehl"),
        ("Ylvi Brennecke has been terminated", "Brennecke"),
        ("Timesheet - Quirin Habermehl", "Habermehl"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for out in _both("Approve Quirin Habermehl's leave request"):
        assert out.startswith("Approve PERSON_") and "Habermehl" not in out, out
    for text in ["Timesheet - Week 49", "Tidrapport - December", "Process has been terminated",
                 "Everyone's leave request"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_names_on_pay_rise_promotion_and_equity_documents_are_pseudonymized():
    for text, name in [
        ("Löneförhöjning - Ylvi Brennecke", "Brennecke"),
        ("Gehaltserhöhung Quirin Habermehl", "Habermehl"),
        ("Promotion case: Quirin Habermehl", "Habermehl"),
        ("Compensation review - Ylvi Brennecke", "Brennecke"),
        ("Equity grant - Ylvi Brennecke", "Brennecke"),
        ("Bonus letter - Quirin Habermehl", "Habermehl"),
        ("Beförderung Ylvi Brennecke", "Brennecke"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Promotion - Black Friday", "Compensation Review Process", "Equity Grant Guidelines",
                 "Beförderung Richtlinien", "Löneförhöjning 2026 - Unionen", "Bonus - Q4 Targets"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_authorship_labels_and_standalone_full_name_pairs_are_pseudonymized():
    for text, names in [
        ("Prepared by Ylvi Brennecke", ["Brennecke"]),
        ("Author: Quirin Habermehl", ["Habermehl"]),
        ("Written by Ylvi Brennecke", ["Brennecke"]),
        ("Författare: Quirin Habermehl", ["Habermehl"]),
        ("Erstellt von Ylvi Brennecke", ["Brennecke"]),
        ("Upprättad av Quirin Habermehl", ["Habermehl"]),
        ("Authors: Ylvi Brennecke, Quirin Habermehl", ["Brennecke", "Habermehl"]),
        ("Ylvi Brennecke <> Quirin Habermehl", ["Brennecke", "Habermehl"]),
        ("Ylvi Brennecke x Quirin Habermehl", ["Brennecke", "Habermehl"]),
    ]:
        for out in _both(text):
            assert not any(n in out for n in names) and "PERSON_" in out, (text, out)
    for text in ["Prepared by Finance Team", "Author: Unknown", "Erstellt von Admin", "Prepared by the Board",
                 "Design Team <> Engineering Team", "Product Marketing x Sales Enablement",
                 "New York <> San Francisco", "Google Cloud <> Microsoft Azure"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_talk_to_cues_pseudonymize_full_names_but_not_teams():
    for text, name in [("Talk to Ylvi Brennecke about budget", "Brennecke"),
                       ("Speak with Quirin Habermehl", "Habermehl"),
                       ("Prata med Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Talk to Sales Team", "Talk to us", "Speak to an Advisor", "Talk to Support",
                 "Speak with Customer Service", "Talk to Marketing", "@user.name"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_full_names_beside_birth_dates_ages_and_contact_tokens_are_pseudonymized():
    for text, name in [
        ("Quirin Habermehl (born 1988)", "Habermehl"),
        ("Ylvi Brennecke f. 1990", "Brennecke"),
        ("Quirin Habermehl geb. 12.03.1985", "Habermehl"),
        ("Quirin Habermehl, född 1985-03-12", "Habermehl"),
        ("Ylvi Brennecke, 34 år", "Brennecke"),
        ("Ylvi Brennecke, 34 years old", "Brennecke"),
        ("Ylvi Brennecke - 0701234567", "Brennecke"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Version History, 12, Main", "Windows Server, 2019, Datacenter", "Python Release (born 1991)",
                 "Sprint Review, 14 days"]:
        for out in _both(text):
            assert out == text, (text, out)
    for out in _both("Customer Support - 0701234567"):
        assert out.startswith("Customer Support - "), out


def test_names_beside_health_benefit_and_school_portals_are_pseudonymized():
    for text, name in [
        ("1177 Vårdguiden - Ylvi Brennecke", "Brennecke"),
        ("Journalen - Quirin Habermehl", "Habermehl"),
        ("MyChart - Ylvi Brennecke", "Brennecke"),
        ("Doktolib - Termin für Quirin Habermehl", "Habermehl"),
        ("Kry - Ylvi Brennecke", "Brennecke"),
        ("Min Doktor | Quirin Habermehl", "Habermehl"),
        ("Försäkringskassan - Ylvi Brennecke", "Brennecke"),
        ("Vklass - Ylvi Brennecke", "Brennecke"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["1177 Vårdguiden - Logga in", "MyChart - Test Results", "Skolplattformen - Startsida",
                 "Försäkringskassan - Mina Sidor", "Termin - Neue Buchung", "Kry - Video Call",
                 "Livi - Book Appointment", "Journalen - Provsvar", "Försäkringskassan - Sjukpenning",
                 "1177 Vårdguiden - Region Stockholm"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_tenancy_and_debt_party_labels_pseudonymize_people_not_companies():
    for text, name in [("Mieter: Ylvi Brennecke", "Brennecke"), ("Debtor: Quirin Habermehl", "Habermehl"),
                       ("Gäldenär: Ylvi Brennecke", "Brennecke"), ("Guarantor: Quirin Habermehl", "Habermehl"),
                       ("Landlord: Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Landlord: Heimstaden", "Debtor: Unknown", "Vermieter: Vonovia", "Borgenär: Svea Ekonomi"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_names_after_numbered_case_ticket_and_order_records_are_pseudonymized():
    for text, name in [
        ("Claim #4821 - Ylvi Brennecke", "Brennecke"),
        ("Ärende 12345 - Quirin Habermehl", "Habermehl"),
        ("Case 2026-0042: Ylvi Brennecke", "Brennecke"),
        ("Ticket #881 Quirin Habermehl", "Habermehl"),
        ("Order #10023 - Ylvi Brennecke", "Brennecke"),
        ("Faktura 4411 Ylvi Brennecke", "Brennecke"),
        ("Booking ref ABC123 - Quirin Habermehl", "Habermehl"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Case 2026-0042: Login Issue", "Order #10023 - Shipped", "Ticket #881 Password Reset",
                 "Invoice 2026-118 - Acme Corp", "Incident INC0012 - Database Outage", "Request #55 - New Laptop",
                 "Order #10023 - Delivery Delayed", "Ticket #881 - Printer Broken", "Ticket #12 - Screen Flickering",
                 "Order #5 - Wrong Size", "Case 42 - Microsoft Teams", "Invoice 2026-118 - Svea Bank"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_webmail_mailbox_owner_names_are_pseudonymized():
    for text, name in [
        ("Mail - Ylvi Brennecke - Outlook", "Brennecke"),
        ("Inbox - Quirin Habermehl - Outlook", "Habermehl"),
        ("Re: Budget - Ylvi Brennecke - Outlook", "Brennecke"),
        ("Quirin Habermehl (1) - Gmail", "Habermehl"),
        ("Calendar - Ylvi Brennecke - Outlook", "Brennecke"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Mail - Product Team - Outlook", "Mail - Acme Corp - Outlook", "Inbox - Gmail",
                 "Sent Items - Outlook", "Mail - Shared Mailbox - Outlook", "Mail - Customer Support - Outlook",
                 "Project Phoenix - Outlook", "Weekly Sync - Outlook", "Black Friday - Gmail",
                 "Microsoft Teams - Outlook", "Out Of Office - Outlook"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_identity_document_titles_pseudonymize_the_holder():
    for text, name in [
        ("Passport - Ylvi Brennecke", "Brennecke"),
        ("Passport scan Quirin Habermehl.jpg", "Habermehl"),
        ("ID card - Ylvi Brennecke", "Brennecke"),
        ("Körkort Quirin Habermehl", "Habermehl"),
        ("Driving licence - Ylvi Brennecke", "Brennecke"),
        ("Personalausweis Quirin Habermehl", "Habermehl"),
        ("BankID - Ylvi Brennecke", "Brennecke"),
    ]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Passport Photo Requirements", "ID Card Renewal - Skatteverket", "Passport - Polisen",
                 "BankID - Logga in", "Körkort - Transportstyrelsen", "Legitimation Krävs",
                 "Driving Licence Renewal", "Passport Office", "BankID Säkerhetsapp"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_citizenship_and_green_card_papers_pseudonymize_the_person():
    for text, name in [("Green card - Ylvi Brennecke", "Brennecke"),
                       ("Citizenship application - Quirin Habermehl", "Habermehl"),
                       ("Medborgarskap - Ylvi Brennecke", "Brennecke"),
                       ("Einbürgerung Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Medborgarskap - Migrationsverket", "Green Card Lottery", "Citizenship Test Questions",
                 "Einbürgerung Voraussetzungen", "Green Card - Holder Rights"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_court_papers_and_fines_pseudonymize_the_party():
    for text, name in [("Court summons - Ylvi Brennecke", "Brennecke"),
                       ("Stämningsansökan Quirin Habermehl", "Habermehl"),
                       ("Parking fine Quirin Habermehl", "Habermehl"),
                       ("Parkeringsbot Ylvi Brennecke", "Brennecke"),
                       ("Bußgeldbescheid Quirin Habermehl", "Habermehl"),
                       ("Utdrag ur belastningsregistret - Ylvi Brennecke", "Brennecke"),
                       ("Führungszeugnis Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Court summons template", "How to contest a parking fine", "Parking ticket app - Google Play",
                 "Summons of the Dead - Steam", "Police report template"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_recruitment_and_probation_records_pseudonymize_the_candidate():
    for text, name in [("Referenstagning Quirin Habermehl", "Habermehl"),
                       ("Interview feedback: Ylvi Brennecke", "Brennecke"),
                       ("Intervju Quirin Habermehl - Rekrytering", "Habermehl"),
                       ("Probation review Quirin Habermehl", "Habermehl"),
                       ("Provanställning Ylvi Brennecke", "Brennecke"),
                       ("Vorstellungsgespräch Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Probezeit Kündigung Frist", "Intervju - Dagens Nyheter", "Intervju Dagens Nyheter",
                 "Interview feedback template", "Provanställning regler - Unionen"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_single_first_name_genitive_before_sensitive_noun_is_pseudonymized():
    for text, name in [("Kristians lönesamtal", "Kristian"), ("Torstens begravning", "Torsten"),
                       ("Gustavs avsked", "Gustav"), ("Eriks diagnos", "Erik"),
                       ("Gustavs Kündigung", "Gustav")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Chefens uppsägning", "Företagets uppsägning", "Arbetsgivarens uppsägning", "Bolagets uppsägning",
                 "Personalens sjukfrånvaro", "Arbeitgebers Kündigung", "Barnets diagnos", "Kollegas sjukskrivning",
                 "Sveriges föräldraledighet", "Pappas begravning", "Mamas Beerdigung"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_booking_confirmations_pseudonymize_the_traveller():
    for text, name in [("Booking confirmation - Quirin Habermehl", "Habermehl"),
                       ("Bokningsbekräftelse Ylvi Brennecke", "Brennecke"),
                       ("Buchungsbestätigung Quirin Habermehl", "Habermehl"),
                       ("Order confirmation for Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Booking confirmation - Booking.com", "Bokningsbekräftelse - SJ", "Buchungsbestätigung Deutsche Bahn",
                 "Boarding pass Deutsche Bahn", "E-ticket Turkish Airlines", "Boarding pass British Airways",
                 "Orderbekräftelse Elgiganten", "Booking Confirmation Email Template"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_signature_notices_and_agreements_pseudonymize_the_signer():
    for text, name in [("Ylvi Brennecke has signed your document - DocuSign", "Brennecke"),
                       ("Quirin Habermehl har signerat avtalet", "Habermehl"),
                       ("Completed: Agreement with Quirin Habermehl", "Habermehl"),
                       ("Contract with Ylvi Brennecke.pdf", "Brennecke"),
                       ("Avtal Ylvi Brennecke - Scrive", "Brennecke"),
                       ("Vertrag mit Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Agreement with Microsoft Azure", "Contract with Deutsche Telekom", "Avtal - Kollektivavtal Unionen",
                 "Avtal Mall Hyresrätt", "Avtal Svensk Handel", "Messi has signed for Inter Miami",
                 "Completed: Agreement with Acme Corp", "Avtalet Gäller Från"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_loan_insurance_vehicle_and_tax_papers_pseudonymize_the_holder():
    for text, name in [("Insurance policy - Ylvi Brennecke", "Brennecke"),
                       ("Försäkringsbrev Quirin Habermehl", "Habermehl"),
                       ("Versicherungsschein Ylvi Brennecke", "Brennecke"),
                       ("Registreringsbevis Ylvi Brennecke", "Brennecke"),
                       ("Fahrzeugschein Quirin Habermehl", "Habermehl"),
                       ("Lånelöfte Ylvi Brennecke", "Brennecke"),
                       ("Loan agreement Ylvi Brennecke", "Brennecke"),
                       ("Pay stub Quirin Habermehl", "Habermehl"),
                       ("W-2 Ylvi Brennecke", "Brennecke"),
                       ("1099 - Quirin Habermehl", "Habermehl"),
                       ("Blue Brennecke - CV", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Insurance policy comparison", "Lånelöfte - SBAB", "W-2 Form Instructions",
                 "1099-NEC Instructions - IRS", "Insurance Card - Blue Cross", "Vehicle Registration - DMV",
                 "Registreringsbevis Transportstyrelsen", "Form 1040 Schedule C"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_celebrations_and_couples_pseudonymize_the_people():
    for text, names in [("Surprise party for Quirin Habermehl", ["Habermehl"]),
                        ("Baby shower - Ylvi Brennecke", ["Brennecke"]),
                        ("Condolence card for Quirin Habermehl", ["Habermehl"]),
                        ("Kondoleans Ylvi Brennecke", ["Brennecke"]),
                        ("Gift ideas for Ylvi Brennecke", ["Brennecke"]),
                        ("Wedding - Anna & Erik", ["Anna", "Erik"]),
                        ("Bröllop Anna och Erik", ["Anna", "Erik"]),
                        ("Hochzeit Anna und Erik", ["Anna", "Erik"]),
                        ("Förlovningsfest Sara + Johan", ["Sara", "Johan"]),
                        ("Wedding of Ylvi Brennecke and Quirin Habermehl", ["Brennecke", "Habermehl"])]:
        for out in _both(text):
            assert all(n not in out for n in names) and "PERSON_" in out, (text, out)
    for text in ["Gift ideas for dad", "Gift Ideas For Men - Amazon", "Baby Shower Games - Pinterest",
                 "Wedding - Salt & Pepper", "Wedding Dresses & Suits", "Wedding Planning and Budget",
                 "Hochzeit Planung und Checkliste", "Bröllop Inspiration och Tips", "Anniversary Sale & Clearance",
                 "Wedding Photography Stockholm & Uppsala", "Bröllop Stockholm och Göteborg",
                 "Wedding planning checklist"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_multilingual_message_and_call_notices_pseudonymize_the_sender():
    for text, name in [("Ylvi Brennecke har skickat ett meddelande", "Brennecke"),
                       ("Quirin Habermehl hat dir eine Nachricht gesendet", "Habermehl"),
                       ("Ylvi Brennecke vill ansluta", "Brennecke"),
                       ("Quirin Habermehl möchte sich vernetzen", "Habermehl"),
                       ("Ylvi Brennecke har nämnt dig", "Brennecke"),
                       ("Quirin Habermehl hat dich erwähnt", "Habermehl"),
                       ("Ylvi Brennecke har kommenterat", "Brennecke"),
                       ("Quirin Habermehl hat kommentiert", "Habermehl"),
                       ("Ylvi Brennecke t'a envoyé un message", "Brennecke"),
                       ("Quirin Habermehl ringde", "Habermehl"),
                       ("Ylvi Brennecke hat angerufen", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Deutsche Bahn hat dir eine Nachricht gesendet", "Deutsche Bahn sent you a message",
                 "Deutsche Telekom invited you", "Google Kalender har skickat en inbjudan",
                 "Microsoft Teams hat kommentiert", "Ditt Paket har skickats", "Customer Support sent you a message"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_meals_visits_and_catch_ups_pseudonymize_the_person():
    for text, name in [("Mittagessen mit Quirin Habermehl", "Habermehl"),
                       ("Lunch w/ Ylvi Brennecke", "Brennecke"),
                       ("Drinks with Quirin Habermehl - Friday", "Habermehl"),
                       ("Middag hos Quirin Habermehl", "Habermehl"),
                       ("Abendessen bei Ylvi Brennecke", "Brennecke"),
                       ("Breakfast with Ylvi Brennecke", "Brennecke"),
                       ("Catch up - Quirin Habermehl", "Habermehl"),
                       ("Catch-up - Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Lunch with the team", "Drinks with Marketing Team", "Mittagessen mit Kollegen", "Middag hos Mamma",
                 "Catch up - Weekly Planning", "Essen bei Vapiano", "Kaffee mit Milch", "Brunch: Best Spots in Stockholm",
                 "Drinks: Happy Hour Menu", "Sync w/ Design Team", "Catch Up - Netflix", "Catch-up TV - SVT Play"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_invitation_pairs_and_word_joined_full_names_pseudonymize_both_people():
    for text, names in [("Invitation: Ylvi Brennecke <> Quirin @ Thu Dec 10, 2026", ["Brennecke", "Quirin"]),
                        ("Invitation: Ylvi Brennecke <> Quirin Habermehl @ Thu Dec 10, 2026", ["Brennecke", "Habermehl"]),
                        ("Accepted: Anna / Erik 1:1 @ Weekly from 10am", ["Anna", "Erik"]),
                        ("Einladung: Anna und Erik @ Do 10. Dez. 2026", ["Anna", "Erik"]),
                        ("Ylvi Brennecke and Quirin Habermehl 1:1", ["Brennecke", "Habermehl"]),
                        ("Anna and Erik weekly", ["Anna", "Erik"])]:
        for out in _both(text):
            assert all(n not in out for n in names) and "PERSON_" in out, (text, out)
    for text in ["Sales and Marketing sync", "Product and Engineering weekly", "Design and Research Planning",
                 "Invitation: Acme <> Globex @ Thu Dec 10, 2026", "Invitation: Product Review @ Thu Dec 10",
                 "Invitation: Design / Eng sync @ Mon", "Invitation: Q4 Planning & Budget @ Fri",
                 "Ops and Finance call", "Black and White Photography Meeting", "Invitation: Black and White @ Mon Dec 14",
                 "Invitation: Rock and Roll @ Fri", "Salt and Pepper Planning", "Search and Rescue Planning"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_clinical_and_therapy_records_pseudonymize_the_patient():
    for text, name in [("Session notes - Ylvi Brennecke", "Brennecke"),
                       ("Patient chart - Quirin Habermehl", "Habermehl"),
                       ("Behandlungsplan Quirin Habermehl", "Habermehl"),
                       ("Intake form - Ylvi Brennecke", "Brennecke"),
                       ("Vaccinationskort Ylvi Brennecke", "Brennecke"),
                       ("Befund Quirin Habermehl", "Habermehl"),
                       ("Anamnes Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Session notes template", "Intake form - Google Forms", "Session Notes - Sprint Planning",
                 "Progress Notes Q4 Roadmap", "Befund Normal Werte", "Behandlungsplan Vorlage",
                 "Session notes - Product Design Review"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_housing_applications_and_moves_pseudonymize_the_applicant():
    for text, name in [("Rental application - Ylvi Brennecke", "Brennecke"),
                       ("Tenant application Quirin Habermehl", "Habermehl"),
                       ("Hyresansökan Ylvi Brennecke", "Brennecke"),
                       ("Mieterselbstauskunft Quirin Habermehl", "Habermehl"),
                       ("Mietbewerbung Ylvi Brennecke", "Brennecke"),
                       ("Moving checklist - Ylvi Brennecke", "Brennecke"),
                       ("Flyttanmälan Quirin Habermehl", "Habermehl"),
                       ("Ummeldung Ylvi Brennecke", "Brennecke"),
                       ("Address change - Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Rental application form - Zillow", "Mieterselbstauskunft Vorlage PDF", "Flyttanmälan - Skatteverket",
                 "Address Change Form - USPS", "Moving Checklist Printable PDF", "Adressändring Posten",
                 "Ummeldung Berlin Bürgeramt", "Ummeldung München Rathaus"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_employment_proofs_and_recommendations_pseudonymize_the_person():
    for text, name in [("Employment verification - Ylvi Brennecke", "Brennecke"),
                       ("Proof of employment Quirin Habermehl", "Habermehl"),
                       ("Anställningsbevis Ylvi Brennecke", "Brennecke"),
                       ("Arbeitsbescheinigung Quirin Habermehl", "Habermehl"),
                       ("Letter of recommendation for Ylvi Brennecke", "Brennecke"),
                       ("Rekommendationsbrev Quirin Habermehl", "Habermehl"),
                       ("Empfehlungsschreiben Ylvi Brennecke", "Brennecke"),
                       ("Salary certificate Quirin Habermehl", "Habermehl"),
                       ("Lönebesked Ylvi Brennecke", "Brennecke"),
                       ("Visa invitation letter - Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Letter of recommendation template", "Employment verification - The Work Number",
                 "Arbeitsbescheinigung Agentur für Arbeit", "Invitation letter - Web Summit 2026",
                 "Lönebesked December", "Proof of Income Requirements"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_thanks_signoffs_pseudonymize_the_writer():
    for text, name in [("Thanks, Ylvi", "Ylvi"), ("Tack, Quirin Habermehl", "Habermehl"), ("Danke, Ylvi", "Ylvi"),
                       ("Thanks, Anna", "Anna"), ("Best regards, Quirin", "Quirin")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Thanks, Everyone", "Thanks, Team", "Thanks, Google", "Danke Schön", "Thanks, All",
                 "Thank you, Next", "Thanks, Mom", "Best regards, Mom", "Hälsningar, Ekonomiavdelningen"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_channel_slug_names_and_owned_rooms_are_pseudonymized():
    for text, names in [("#hr-anna-lindqvist - Acme - Slack", ["anna", "lindqvist"]),
                        ("#anna-erik - Acme - Slack", ["anna", "erik"]),
                        ("#offboarding-erik-johansson - Acme - Slack", ["erik", "johansson"]),
                        ('Meeting in "Ylvi Brennecke\'s Room"', ["Brennecke"]),
                        ("Quirin Habermehl's Office Hours", ["Habermehl"])]:
        for out in _both(text):
            assert all(n not in out for n in names) and "PERSON_" in out, (text, out)
    for text in ["#proj-apollo - Acme - Slack", "#team-design - Acme - Slack", "#mark-down - Acme - Slack",
                 "#grace-period - Acme - Slack", "#jordan-river - Acme - Slack", "#customer-success - Acme - Slack",
                 "#help-it - Acme - Slack", "Issue #1234 fixed", "#rust-lang", "The Children's Room",
                 "Mother's Room - Floor 3", "Ladies' Room"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_listed_names_anywhere_in_file_names_are_pseudonymized():
    for text, names in [("AnnaLindqvist_Resume.docx", ["Anna", "Lindqvist"]),
                        ("Scan_Erik_Johansson_ID.pdf", ["Erik", "Johansson"]),
                        ("headshot_anna_lindqvist.png", ["anna", "lindqvist"]),
                        ("Medical_Records_John_Smith.pdf", ["John", "Smith"])]:
        for out in _both(text):
            assert all(n not in out for n in names) and "PERSON_" in out, (text, out)
    for text in ["report_final_v2.pdf", "q4_planning_deck.pptx", "MarkDown_Guide.pdf", "jordan_river_map.png",
                 "Sales_Forecast_Q4.xlsx", "JavaScript_Basics.pdf", "PowerPoint_Template.pptx", "www.example.com"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_concatenated_name_handles_are_pseudonymized():
    for text, name in [("@annalindqvist on Instagram", "annalindqvist"), ("@erikjohansson", "erikjohansson"),
                       ("@johnsmith", "johnsmith")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["@markdown", "@angular", "@typescript", "@everyone", "@channel", "@googlechrome", "@kubernetes",
                 "@pythonista", "@nodejs", "@microsoft", "@verified", "@helpdesk", "@dependabot"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_code_host_person_accounts_are_pseudonymized():
    for text, name in [("https://github.com/annalindqvist/dotfiles", "annalindqvist"),
                       ("gitlab.com/erik-johansson/thesis", "erik-johansson")]:
        for out in _both(text):
            assert name not in out, (text, out)
    from server.ai_context import redact_contextually
    assert "PERSON_" in redact_contextually("https://github.com/johnsmith")
    for text in ["https://github.com/kubernetes/kubernetes", "https://github.com/facebook/react",
                 "https://github.com/torvalds/linux", "https://github.com/settings/profile"]:
        assert redact_contextually(text) == text, text


def test_approver_labels_pseudonymize_the_approver():
    for text, name in [("Approver: Quirin Habermehl", "Habermehl"), ("Godkännare: Ylvi Brennecke", "Brennecke"),
                       ("Attestant: Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Name: Default Workspace", "Name: Main Branch", "Branch name: Feature Login", "Approver: Jira Automation"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_it_and_hr_tickets_pseudonymize_the_person():
    for text, name in [("PIP for Quirin Habermehl - Jira", "Habermehl"), ("Onboard Ylvi Brennecke", "Brennecke"),
                       ("Offboard Quirin Habermehl", "Habermehl"), ("Create account for Ylvi Brennecke", "Brennecke"),
                       ("Laptop for Quirin Habermehl", "Habermehl"), ("Access request: Ylvi Brennecke", "Brennecke"),
                       ("Deactivate Quirin Habermehl", "Habermehl"), ("Revoke access - Ylvi Brennecke", "Brennecke"),
                       ("New hire: Quirin Habermehl", "Habermehl"), ("Nyanställd: Ylvi Brennecke", "Brennecke"),
                       ("Neuer Mitarbeiter: Quirin Habermehl", "Habermehl"),
                       ("Equipment return - Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Create account for Service Desk", "Deactivate Legacy Users", "New hire: Onboarding Checklist",
                 "pip install Requests Library", "PIP Install Guide", "Laptop for Students - Best Buy",
                 "Access request: Production Database", "Deactivate Windows Defender", "Onboard New Clients",
                 "Phone for Seniors", "Access request: Staging Server"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_complaints_and_investigations_pseudonymize_the_person():
    for text, name in [("Concerns about Quirin Habermehl", "Habermehl"), ("Complaint about Ylvi Brennecke", "Brennecke"),
                       ("Klagomål på Quirin Habermehl", "Habermehl"), ("Beschwerde über Ylvi Brennecke", "Brennecke"),
                       ("Investigation - Quirin Habermehl", "Habermehl"), ("Utredning Ylvi Brennecke", "Brennecke"),
                       ("Whistleblower report Quirin Habermehl", "Habermehl"), ("Notes about Ylvi Brennecke", "Brennecke"),
                       ("Incident report - Quirin Habermehl", "Habermehl"),
                       ("Harassment complaint Ylvi Brennecke", "Brennecke"),
                       ("Trakasserier Quirin Habermehl", "Habermehl")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Concerns about Data Privacy", "Complaint about Delivery", "Investigation - Database Outage",
                 "Incident report - API Latency", "Utredning Arbetsmiljö", "Notes on Machine Learning",
                 "Investigation Discovery - Watch Live", "Harassment Prevention Training", "Utredning Statens Offentliga",
                 "Complaint about Amazon Prime", "Incident Report Form Template"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_payment_reminders_pseudonymize_the_debtor():
    for text, name in [("Mahnung Quirin Habermehl", "Habermehl"), ("Zahlungserinnerung Ylvi Brennecke", "Brennecke"),
                       ("Payment reminder for Ylvi Brennecke", "Brennecke"),
                       ("Påminnelse faktura Quirin Habermehl", "Habermehl"),
                       ("Overdue invoice - Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Mahnung Muster Vorlage", "Payment reminder template", "Påminnelse Tandläkare Tid",
                 "Final Notice - Netflix Account", "Påminnelse - Google Kalender", "Overdue Invoice Email Template",
                 "Påminnelse Möte Imorgon"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_honorific_brands_and_fictional_titles_stay_readable():
    for text in ["Frau Holle - Märchen", "Mr. Bean - Netflix", "Dr. Oetker Pizza", "Mrs. Doubtfire",
                 "Dr Martens Boots", "Dr. Who - BBC iPlayer", "Mr. Robot Season 4"]:
        for out in _both(text):
            assert out == text, (text, out)
    for text, name in [("Meeting with Dr. Habermehl", "Habermehl"), ("Brief an Frau Brennecke", "Brennecke"),
                       ("Dr. Lindqvist - Vårdcentralen", "Lindqvist")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_person_named_brands_stay_readable():
    for text in ["Ben & Jerry's Ice Cream", "Tommy Hilfiger - Jackets", "Ralph Lauren Polo", "Calvin Klein Jeans",
                 "Hugo Boss Suits", "Michael Kors Watch", "Ted Baker Coat"]:
        for out in _both(text):
            assert out == text, (text, out)
    for text, name in [("Call with Tommy Johansson", "Johansson"), ("Chat with Tiffany Lindqvist", "Lindqvist")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)


def test_multilingual_candidate_labels_pseudonymize_the_person():
    for text, name in [("Kandidat: Quirin Habermehl", "Habermehl"), ("Bewerber: Ylvi Brennecke", "Brennecke"),
                       ("Antragsteller: Ylvi Brennecke", "Brennecke")]:
        for out in _both(text):
            assert name not in out and "PERSON_" in out, (text, out)
    for text in ["Kandidat: Backend Utvecklare", "Bewerber: Keine Einträge", "Kandidat: Nya Moderaterna"]:
        for out in _both(text):
            assert out == text, (text, out)


def test_hr_app_record_titles_protect_the_person():
    for text in ("Quirin Schneider - Workday", "Ylvi Andersson - Teamtailor", "Ylvi Müller | Personio"):
        local, hosted = _both(text)
        name = text.split(" - ")[0].split(" | ")[0]
        assert name not in local and name not in hosted, (text, local, hosted)
    for text in ("Talent Pool - Teamtailor", "Org Chart - HiBob", "Job Openings - Greenhouse",
                 "Payroll Fischer - Workday", "Reports - Workday", "Benefits Enrollment - Workday",
                 "Employee Directory - HiBob", "Stockholm Office - Personio"):
        assert _both(text) == (text, text), text


def test_social_authors_booking_pages_and_absence_labels_protect_people():
    for text in ("Quirin Schneider on LinkedIn: We are hiring", "Ylvi Andersson på LinkedIn: Vi söker",
                 "Anna Lindqvist auf LinkedIn: Wir suchen", "Quirin Schneider • 3 min read - Medium",
                 "Quirin Schneider - Calendly", "Quirin Schneider's screen - Zoom Meeting",
                 "Geburtstag von Quirin Schneider", "Frånvarande: Quirin Schneider", "Abwesend: Anna Lindqvist"):
        local, hosted = _both(text)
        for name in ("Quirin Schneider", "Ylvi Andersson", "Anna Lindqvist"):
            assert name not in local and name not in hosted, (text, local, hosted)
    for text in ("Klarna on LinkedIn: Q3 results", "Google DeepMind on X: Introducing Gemini",
                 "The Economist on X: Chart of the day", "Event Types - Calendly", "Scheduled Events - Calendly",
                 "Frånvarande: Hela Teamet", "Abwesenheit: Urlaub bis Montag", "Apple's screen time"):
        local, hosted = _both(text)
        assert "PERSON_" not in local and "PERSON_" not in hosted, (text, local, hosted)


def test_everyday_phrases_after_strong_cues_stay_readable():
    for text in ("Birthday: Cake Ideas", "Birthday: Gift Ideas", "Geburtstag: Party Ideen", "Gift for Secret Santa",
                 "Reservation for Party Size", "Dinner with Future Founders", "Bewerber: Neue Stelle",
                 "Recording of Town Hall"):
        assert _both(text) == (text, text), text
    for text in ("Birthday: Anna Lindqvist", "Recording of Anna Hall", "Dinner with Anna Lindqvist"):
        local, hosted = _both(text)
        assert "Anna" not in local and "Anna" not in hosted, (text, local, hosted)


def test_payment_and_hosting_counterparties_are_protected():
    for text in ("Sent to Quirin Schneider - Venmo", "You paid Anna Lindqvist", "Received from Quirin Schneider - PayPal",
                 "Rechnung an Quirin Schneider", "Hosted by Quirin Schneider - Airbnb", "Värd: Anna Lindqvist"):
        local, hosted = _both(text)
        for name in ("Quirin", "Anna"):
            assert name not in local and name not in hosted, (text, local, hosted)
    for text in ("Sent to Printer", "Sent to Review Queue", "Paid to Date", "Hosted by GitHub Pages", "Hosted by Vercel",
                 "Received from Customer Service", "Rechnung an Kunden", "Sent to Accounting"):
        assert _both(text) == (text, text), text


def test_responsibility_labels_protect_the_person():
    for text in ("Case officer: Quirin Schneider", "Verantwortlich: Quirin Schneider", "Projektledare: Quirin Schneider",
                 "Supervisor: Quirin Schneider", "Project manager: Quirin Schneider"):
        local, hosted = _both(text)
        assert "Quirin" not in local and "Quirin" not in hosted, (text, local, hosted)
    for text in ("Supervisor: Not Assigned", "Verantwortlich: IT Abteilung", "Project Lead: Platform Team",
                 "Projektledare: Ej Tilldelad", "Supervisor: Night Shift", "Case officer: Migrationsverket"):
        assert _both(text) == (text, text), text


def test_session_partners_and_guests_are_protected():
    for text in ("Rdv avec Quirin Schneider", "Coaching with Quirin Schneider", "Lesson with Quirin Schneider",
                 "Gäst: Quirin Schneider", "Speaker: Quirin Schneider"):
        local, hosted = _both(text)
        assert "Quirin" not in local and "Quirin" not in hosted, (text, local, hosted)
    for text in ("Lesson with Python", "Coaching with Purpose", "Speaker: Bluetooth Settings", "Speaker: Default Output",
                 "Gäst: Wifi Lösenord", "Workout with Kettlebells", "Training with Large Datasets",
                 "Avsnitt 5: Hösten Kommer"):
        assert _both(text) == (text, text), text


def test_like_share_notices_and_plus_n_group_chats_protect_people():
    for text in ("Quirin Schneider + 2 - Teams", "Quirin Schneider gillar ditt inlägg", "Quirin Schneider gefällt Ihr Beitrag",
                 "Quirin Schneider hat eine Datei geteilt", "Quirin Schneider hat Ihnen einen Ordner geteilt"):
        local, hosted = _both(text)
        assert "Quirin" not in local and "Quirin" not in hosted, (text, local, hosted)
    for text in ("Google Docs + 2 - Teams", "Notion + 3 - Slack", "Photoshop gefällt dir", "Das gefällt mir",
                 "Version 2 + 3 - Release"):
        assert _both(text) == (text, text), text


def test_kids_parties_and_playdates_protect_the_child():
    for text in ("Kalas för Quirin Schneider", "Playdate with Quirin Schneider"):
        local, hosted = _both(text)
        assert "Quirin" not in local and "Quirin" not in hosted, (text, local, hosted)
    for text in ("Utvecklingssamtal Klass 3B", "Kalas för Klass 2", "Kalas för Barnen", "Playdate with Lego"):
        assert _both(text) == (text, text), text


def test_address_book_cards_and_voicemail_protect_the_person():
    for text in ("Quirin Schneider - Kontakter", "Quirin Schneider - Contacts", "Quirin Schneider – Kontakte",
                 "Quirin Schneider - Google Contacts", "Kontaktkarte: Quirin Schneider",
                 "Edit contact - Quirin Schneider", "Redigera kontakt - Quirin Schneider",
                 "Voicemail - Quirin Schneider", "Röstbrevlåda - Quirin Schneider"):
        local, hosted = _both(text)
        assert "Quirin" not in local and "Quirin" not in hosted, (text, local, hosted)
    for text in ("All Contacts - Google Contacts", "Other Contacts - Google Contacts", "Merge and fix - Google Contacts",
                 "Voicemail - Settings", "Voicemail - New Message", "Edit contact - Untitled"):
        assert _both(text) == (text, text), text


def test_photo_library_people_pages_protect_the_person():
    for text in ("Quirin Schneider - Photos", "Quirin Schneider - Google Photos", "People & Pets - Quirin Schneider",
                 "Personer - Quirin Schneider", "Memories with Quirin Schneider"):
        local, hosted = _both(text)
        assert "Quirin" not in local and "Quirin" not in hosted, (text, local, hosted)
    for text in ("Recents - Photos", "Favorites - Google Photos", "Shared Albums - Photos", "People & Pets - Google Photos",
                 "Personer - Inställningar", "Memories with Friends", "Photos of Northern Lights", "Bilder von Berlin"):
        assert _both(text) == (text, text), text


def test_travellers_are_protected_and_city_destinations_stay_readable():
    for text in ("Passagerare: Quirin Schneider", "Reisender: Quirin Schneider", "Biljett för Quirin Schneider",
                 "Gast: Quirin Schneider", "Meeting with Anna Berlin", "Invoice from Lindqvist"):
        local, hosted = _both(text)
        assert "PERSON_" in local and "PERSON_" in hosted, (text, local, hosted)
        assert "Quirin" not in local and "Lindqvist" not in hosted, (text, local, hosted)
    for text in ("Flight to Berlin", "Stockholm to London", "Trip to Berlin - Notes", "Move to Berlin",
                 "Flights to London | Skyscanner", "Gast: WLAN Zugang", "Reisende: Zwei Erwachsene",
                 "Biljett för Vuxen", "Biljett till Göteborg"):
        assert _both(text) == (text, text), text


def test_city_surnames_before_team_nouns_name_a_unit():
    for text in ("Sync with London team", "Call with London office", "Meeting with Berlin Office"):
        assert _both(text) == (text, text), text
    for text in ("Sync with Anna London", "Call with Quirin London"):
        local, hosted = _both(text)
        assert "London" not in local and "London" not in hosted, (text, local, hosted)


def test_publications_after_cues_stay_readable():
    for text in ("Message from Washington Post", "Email from Boston Globe", "Email from Wall Street Journal",
                 "Email from Dallas Morning News"):
        assert _both(text) == (text, text), text
    for text in ("Call with Anna Post", "Email from Emily Post"):
        local, hosted = _both(text)
        assert "Post" not in local and "Post" not in hosted, (text, local, hosted)


def test_unlisted_publication_pairs_stay_readable():
    for text in ("Email from Financial Times", "Email from Svenska Dagbladet", "Newsletter from Irish Independent"):
        assert _both(text) == (text, text), text
    local, hosted = _both("Chat with Priya Patel")
    assert "Priya" not in local and "Priya" not in hosted


def test_founder_named_firms_stay_readable_but_personal_names_stay_protected():
    for text in ("Call with Morgan Stanley", "Email from Goldman Sachs", "Meeting with Ernst & Young",
                 "Call with Johnson & Johnson", "Call with Wells Fargo", "Email from Mannheimer Swartling"):
        assert _both(text) == (text, text), text
    for text in ("Email from Edward Jones", "Meeting with Roland Berger", "Call with Morgan Freeman"):
        local, hosted = _both(text)
        assert "PERSON_" in local and "PERSON_" in hosted, (text, local, hosted)


def test_unlisted_pairs_ending_in_org_nouns_stay_readable():
    for text in ("Lunch with Nobel Committee", "Email from Nobel Prize", "Meeting with Acme Foundation",
                 "Meeting with Polar Prize Committee"):
        assert _both(text) == (text, text), text
    for text in ("Chat with Priya Patel", "Call with Priya Hall"):
        local, hosted = _both(text)
        assert "Priya" not in local and "Priya" not in hosted, (text, local, hosted)


def test_product_tier_names_after_cues_stay_readable():
    for text in ("Email from Duolingo Plus", "Email from Adobe Creative Cloud", "Email from Acme Premium", "Adobe Acrobat"):
        assert _both(text) == (text, text), text


def test_greeting_titles_stay_readable_and_case_captions_protect_parties():
    for text, kept in (("Hallo Herr Habermehl", "Hallo Herr "), ("Liebe Frau Brennecke", "Liebe Frau "),
                       ("Sehr geehrter Herr Habermehl", "Sehr geehrter Herr ")):
        local, hosted = _both(text)
        assert local.startswith(kept) and hosted.startswith(kept), (text, local, hosted)
        assert "Habermehl" not in local + hosted and "Brennecke" not in local + hosted
    for text in ("Habermehl ./. Brennecke - Klage", "Quirin Habermehl ./. Ylvi Brennecke",
                 "Bäste Quirin Habermehl", "Klientin: Ylvi Brennecke", "Mandant: Quirin Habermehl"):
        local, hosted = _both(text)
        for name in ("Habermehl", "Brennecke"):
            assert name not in local and name not in hosted, (text, local, hosted)
    for text, kept in (("Müller GmbH ./. Schulz", "Müller GmbH"), ("Stadt München ./. Habermehl", "Stadt München"),
                       ("Habermehl ./. Deutsche Bahn AG", "Deutsche Bahn AG")):
        local, _ = _both(text)
        assert kept in local, (text, local)
    assert _both("Bästa Hälsningar") == ("Bästa Hälsningar", "Bästa Hälsningar")


def test_swedish_and_german_meeting_notices_protect_participants():
    for text in ("Quirin Habermehl (Värd)", "Quirin Habermehl (Organisatör)", "Quirin Habermehl delar sin skärm",
                 "Quirin Habermehl teilt den Bildschirm", "Quirin Habermehl lämnade mötet",
                 "Quirin Habermehl hat die Besprechung verlassen", "Quirin Habermehls Zoom-möte",
                 "Persönlicher Besprechungsraum von Quirin Habermehl", "Anna Hall (Host)"):
        local, hosted = _both(text)
        for name in ("Habermehl", "Hall"):
            assert name not in local and name not in hosted, (text, local, hosted)
    for text in ("Rum Stora (Värd)", "Room Alpha (Host)", "Zoom delar sin skärm", "Projektor teilt den Bildschirm",
                 "Besprechungsraum von Konferenzzentrum"):
        assert _both(text) == (text, text), text


def test_share_and_edit_notices_protect_the_person():
    for text in ('Quirin Habermehl shared "Budget 2026" with you', 'Quirin Habermehl hat "Budget 2026" für Sie freigegeben',
                 'Document shared with you: "Budget" by Quirin Habermehl', "Quirin Habermehl edited Budget 2026",
                 "Quirin Habermehl hat Budget bearbeitet", '"Budget" av Quirin Habermehl'):
        local, hosted = _both(text)
        assert "Habermehl" not in local and "Habermehl" not in hosted, (text, local, hosted)
    for text in ("Photos Edited Today", "Video Edited Version", '"Budget" by Finance Team', "Recently Edited Files",
                 "Adobe Premiere edited Clip", 'Google Drive shared "Budget" with you',
                 "Microsoft Word hat Dokument bearbeitet"):
        assert _both(text) == (text, text), text


def test_swedish_and_german_tracker_notices_protect_the_actor():
    for text in ("Quirin Habermehl uppdaterade beskrivningen", "Quirin Habermehl hat das Ticket erstellt",
                 "Quirin Habermehl hat die Aufgabe geschlossen", "Quirin Habermehl stängde ärendet"):
        local, hosted = _both(text)
        assert "Habermehl" not in local and "Habermehl" not in hosted, (text, local, hosted)
    text = "Jira Automation hat das Ticket erstellt"
    assert _both(text) == (text, text)


def test_marketplace_parties_are_protected():
    for text in ("Säljare: Quirin Habermehl", "Köpare: Quirin Habermehl", "Verkäufer: Quirin Habermehl",
                 "Seller: Quirin Habermehl", "Meddelande från Quirin Habermehl - Blocket",
                 "Nachricht von Quirin Habermehl - Kleinanzeigen", "Annons av Quirin Habermehl",
                 "Anzeige von Quirin Habermehl", "Listing by Quirin Habermehl"):
        local, hosted = _both(text)
        assert "Habermehl" not in local and "Habermehl" not in hosted, (text, local, hosted)
    for text in ("Säljare: Elgiganten", "Verkäufer: Amazon", "Seller: Top Rated", "Köpare: Okänd",
                 "Meddelande från Kundtjänst", "Nachricht von Deutsche Post", "Anzeige von Google Ads",
                 "Listing by Owner", "Seller: Private Person", "Säljare: Privatperson"):
        assert _both(text) == (text, text), text


def test_german_medical_records_protect_the_patient():
    for text in ("Überweisung für Quirin Habermehl", "Laborwerte Quirin Habermehl", "Patientenakte Quirin Habermehl"):
        local, hosted = _both(text)
        assert "Habermehl" not in local and "Habermehl" not in hosted, (text, local, hosted)
    for text in ("Überweisung für Miete", "Überweisung für Online Banking", "Laborwerte Normalwerte Tabelle",
                 "Rezept für Spaghetti Bolognese", "Recept för Pannkakor"):
        assert _both(text) == (text, text), text


def test_everyday_title_word_pairs_after_cues_stay_readable():
    for text in ("Message from Spring Sale", "Meeting with Holiday Party", "Seller: Spring Sale",
                 "Chat with Spring Green", "Meeting with Product Launch", "Speaker: Holiday Party",
                 "Säljare: Spring Sale"):
        assert _both(text) == (text, text), text
    for text in ("Chat with Priya Patel", "Email from Priya Green", "Speaker: Ottilie Brandauer"):
        local, hosted = _both(text)
        assert "PERSON_" in local and "PERSON_" in hosted, (text, local, hosted)


def test_surname_like_everyday_word_pairs_stay_readable():
    for text in ("Meeting with Black Friday", "Call with Winter Sale", "Call with Weihnachts Feier", "Email from Kick Off"):
        assert _both(text) == (text, text), text
    for text in ("Call with Jack Black", "Email from Anna Winter", "Meeting with Mr Winter", "Call with Winter"):
        local, hosted = _both(text)
        assert "PERSON_" in local and "PERSON_" in hosted, (text, local, hosted)


def test_surname_first_files_and_person_folders_are_protected() -> None:
    for text in (
        "Lindqvist_Anna_Zeugnis.pdf",
        "C:\\Clients\\Anna Lindqvist\\Contract.docx",
        "OneDrive - Acme/Anna Lindqvist - Personal",
    ):
        for out in _both(text):
            assert "Lindqvist" not in out, (text, out)
    for text in (
        "Marketing_Plan_Final.pdf",
        "Price_List_2025.pdf",
        "/Shared/Project Files/Plan.pdf",
        "/Users/me/Google Drive/Marketing Team/Q3",
        "/Projects/Green Field/Report",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_everyday_folder_next_to_person_folder_stays_readable() -> None:
    for text, kept in (
        ("/Music/Anna Lindqvist/1989", "/Music/"),
        ("/Clients/Anna Lindqvist/Contracts/", "/Contracts/"),
        ("Anna Lindqvist/Design", "/Design"),
    ):
        for out in _both(text):
            assert kept in out and "Lindqvist" not in out, (text, out)
    for out in _both("/Clients/Anna Lindqvist/Marco/"):
        assert "Marco" not in out and "Lindqvist" not in out, out


def test_everyday_surname_pairs_in_mail_subjects_stay_readable() -> None:
    for text in ("Re: Green Field", "Re: Black Friday Sale", "Green Field - Outlook"):
        for out in _both(text):
            assert out == text, (text, out)
    for text, name in (
        ("Re: Berg Report", "Berg"),
        ("Invoice from Lindqvist", "Lindqvist"),
        ("Mail - Anna Lindqvist - Outlook", "Lindqvist"),
        ("Mr Black Friday", "Black"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)


def test_german_and_swedish_chat_membership_notices_protect_the_name() -> None:
    for tail in (
        "hat den Kanal verlassen",
        "hat ein Foto gesendet",
        "ist jetzt online",
        "är inte tillgänglig",
        "lade till dig i gruppen",
        "hat dich zur Gruppe hinzugefügt",
        "gick med i gruppen",
    ):
        for out in _both(f"Quirin Habermehl {tail}"):
            assert "Habermehl" not in out, (tail, out)
    for text in ("Neues Feature ist jetzt online", "Die Website ist jetzt online", "Sidan är inte tillgänglig"):
        for out in _both(text):
            assert out == text, (text, out)


def test_invitations_and_task_notices_protect_names_and_public_bodies_stay_readable() -> None:
    for text in (
        "Aktualisierte Einladung von Quirin Habermehl",
        "Uppdaterad inbjudan från Quirin Habermehl",
        "Quirin Habermehl hat Sie zu einer Besprechung eingeladen",
        "Quirin Habermehl tilldelade dig en uppgift",
        "Quirin Habermehl hat Ihnen eine Aufgabe zugewiesen",
        "Quirin Habermehl bittet um Zugriff auf Q3-Plan",
        "Quirin Habermehl begär åtkomst till Q3-plan",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Möte med Lunds Kommun", "Möte med Region Skåne", "Inbjudan från Stockholms Stad", "Termin mit Stadt Köln"):
        for out in _both(text):
            assert out == text, (text, out)


def test_german_and_swedish_social_notices_protect_the_name() -> None:
    for tail in (
        "hat eine Nachricht hinterlassen",
        "hat auf deine Nachricht reagiert",
        "delade ditt inlägg",
        "hat Ihr Profil angesehen",
        "har besökt din profil",
        "gratuliert dir",
        "hat heute Geburtstag",
        "fyller år idag",
    ):
        for out in _both(f"Quirin Habermehl {tail}"):
            assert "Habermehl" not in out, (tail, out)
    for text in ("Das Team gratuliert dir", "Acme Support hat auf deine Anfrage reagiert"):
        for out in _both(text):
            assert out == text, (text, out)


def test_german_and_swedish_assignee_fields_protect_the_name() -> None:
    for text in (
        "Bearbeiter: Quirin Habermehl",
        "Sachbearbeiterin: Quirin Habermehl",
        "Zuständig: Quirin Habermehl",
        "Zugewiesen an Quirin Habermehl",
        "Tilldelad till Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Zuständig: Finanzamt Köln",
        "Owner: Amtsgericht München",
        "Handläggare: Solna Tingsrätt",
        "Tilldelad till Första Linjen",
        "Tilldelad till Support Team",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_nordic_transfers_and_guardian_fields_protect_the_name() -> None:
    for text in (
        "Vipps til Quirin Habermehl",
        "MobilePay fra Quirin Habermehl",
        "Du har fått 200 kr från Quirin Habermehl",
        "You received $25.00 from Quirin Habermehl",
        "Elternbrief für Quirin Habermehl",
        "Erziehungsberechtigte: Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Vipps til Rema 1000", "Du har fått 200 kr från Swish Företag", "Elternbrief für Klasse 4b"):
        for out in _both(text):
            assert out == text, (text, out)


def test_reservations_parcels_and_hosts_protect_the_name() -> None:
    for text, name in (
        ("Reservierung auf den Namen Quirin Habermehl", "Habermehl"),
        ("Paket an Quirin Habermehl", "Habermehl"),
        ("Sendung für Quirin Habermehl", "Habermehl"),
        ("Dein Fahrer Thomas ist unterwegs", "Thomas"),
        ("Ihr Gastgeber Thomas Schneider", "Schneider"),
        ("Din värd Erik", "Erik"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Ihr Gastgeber hat geantwortet",
        "Dein Fahrer hat geantwortet",
        "Paket an DHL Packstation",
        "Din värd Stockholm Apartments",
        "Reservierung für 2 Personen",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_expense_claims_protect_the_person_and_keep_months_and_cities() -> None:
    for text in (
        "Reisekostenabrechnung Quirin Habermehl März",
        "Reseräkning Quirin Habermehl",
        "Spesenabrechnung - Quirin Habermehl",
        "Expense claim Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for out in _both("Reisekostenabrechnung Quirin Habermehl März"):
        assert out.endswith(" März"), out
    for text in ("Reseräkning Stockholm Göteborg", "Reisekostenabrechnung März 2026", "Expense report Q3 Marketing"):
        for out in _both(text):
            assert out == text, (text, out)


def test_german_meeting_owners_and_calls_protect_the_name() -> None:
    for text in (
        "Quirin Habermehls Zoom-Meeting",
        "Quirin Habermehls Kalender",
        "Zoom-Meeting von Quirin Habermehl",
        "Personal Meeting Room of Quirin Habermehl",
        "Anruf mit Quirin Habermehl",
        "Telefonat mit Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Google Kalender", "Anruf mit Support Team", "Anruf mit Deutsche Bank"):
        for out in _both(text):
            assert out == text, (text, out)


def test_personal_lists_and_device_names_protect_the_owner() -> None:
    for text in (
        "Quirin Habermehl's Library - Zotero",
        "Quirin Habermehl's Wishlist",
        "Quirin Habermehl's Playlist",
        "Quirin Habermehls iPhone",
        "Quirin Habermehls MacBook",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Apple Stores iPhone", "Media Markts iPhone"):
        for out in _both(text):
            assert out == text, (text, out)


def test_therapy_and_lab_records_protect_the_patient() -> None:
    for text in (
        "Laborergebnis - Quirin Habermehl",
        "Termin Zahnarzt Quirin Habermehl",
        "Tandläkartid Quirin Habermehl",
        "Physiotherapie Quirin Habermehl",
        "Psykoterapi Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Physiotherapie Berlin Mitte", "Physiotherapie Praxis Müller", "Psychotherapie Ausbildung Berlin"):
        for out in _both(text):
            assert out == text, (text, out)


def test_thanks_with_a_time_phrase_protects_the_full_name() -> None:
    for text in ("Tack för senast, Quirin Habermehl", "Tack för idag, Quirin Habermehl", "Danke für heute, Quirin Habermehl"):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for out in _both("Tack för senast, Hela Teamet"):
        assert out == "Tack för senast, Hela Teamet", out


def test_visits_and_swedish_todo_verbs() -> None:
    for text, name in (
        ("Besök av Quirin Habermehl", "Habermehl"),
        ("Besuch von Quirin Habermehl", "Habermehl"),
        ("Träffa Anna Lindqvist", "Lindqvist"),
        ("Hämta Anna på förskolan", "Anna"),
        ("Maila Lindqvist", "Lindqvist"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in ("Träffa Svenska Kyrkan", "Hämta Barnen Förskolan", "Träffa Nya Kollegor"):
        for out in _both(text):
            assert out == text, (text, out)


def test_english_todo_verbs_protect_listed_names() -> None:
    for text, names in (
        ("Email Anna Lindqvist", ("Lindqvist",)),
        ("Intro Anna Lindqvist to Erik Berg", ("Lindqvist", "Berg")),
        ("Thank Lindqvist", ("Lindqvist",)),
    ):
        for out in _both(text):
            assert not any(n in out for n in names), (text, out)
    for text in ("Email Address Verification", "Intro Video Script", "Email Summer Sale", "Email Sequence Builder"):
        for out in _both(text):
            assert out == text, (text, out)


def test_school_portals_and_records_protect_the_pupil() -> None:
    for text, name in (
        ("Omdöme Quirin Habermehl", "Habermehl"),
        ("Utvecklingssamtal Quirin Habermehl åk 4", "Habermehl"),
        ("Klassenbuch Quirin Habermehl", "Habermehl"),
        ("Quirin Habermehl - Sdui", "Habermehl"),
        ("Quirin Habermehl | WebUntis", "Habermehl"),
        ("Omdöme Anna Engelska", "Anna"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for out in _both("Utvecklingssamtal Quirin Habermehl åk 4"):
        assert out.endswith(" åk 4"), out
    for text in ("Omdöme Svenska Matematik", "Klassenbuch Klasse 4b", "Tempus Fugit Bar"):
        for out in _both(text):
            assert out == text, (text, out)


def test_class_in_brackets_before_a_school_portal_still_protects_the_pupil() -> None:
    for text in ("Quirin Habermehl (åk 4) - Unikum", "Quirin Habermehl (Klasse 4b) - Sdui"):
        for out in _both(text):
            assert "Habermehl" not in out and "(" in out, (text, out)
    for out in _both("Schema (åk 4) - Unikum"):
        assert out == "Schema (åk 4) - Unikum", out


def test_inquiries_customers_and_callbacks_protect_the_person() -> None:
    for text in (
        "Anfrage von Quirin Habermehl",
        "Förfrågan från Quirin Habermehl",
        "Kunde: Quirin Habermehl",
        "Rückrufbitte Quirin Habermehl",
        "Rückruf an Quirin Habermehl",
        "Återkoppling till Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Kunde: Deutsche Telekom",
        "Kunde: Neukunde Berlin",
        "Förfrågan från Skatteverket",
        "Återkoppling till Ledningsgruppen",
        "Rückruf Produkt Serie",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_purchase_contracts_protect_the_party_and_keep_the_object() -> None:
    for text in ("Kaufvertrag Quirin Habermehl", "Köpekontrakt Quirin Habermehl", "Bürgschaft Quirin Habermehl"):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Mietvertrag Wohnung Berlin", "Hyresavtal Lägenhet Stockholm", "Köpekontrakt Villa Solbacken"):
        for out in _both(text):
            assert out == text, (text, out)


def test_tax_and_benefit_records_protect_the_person() -> None:
    for text in (
        "Steuerbescheid Quirin Habermehl",
        "Slutskattebesked Quirin Habermehl",
        "Föräldrapenning Quirin Habermehl",
        "Elterngeld Antrag Quirin Habermehl",
        "Kindergeld Quirin Habermehl",
        "Wohngeldantrag Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Föräldrapenning Försäkringskassan Regler", "Elterngeld Rechner Online", "Kindergeld Erhöhung 2026"):
        for out in _both(text):
            assert out == text, (text, out)


def test_message_senders_and_recipients_protect_the_person() -> None:
    for text in (
        "Neue E-Mail von Quirin Habermehl",
        "Nachricht an Quirin Habermehl",
        "Svar till Quirin Habermehl",
        "Utkast till Quirin Habermehl",
        "Nouveau message de Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Meddelande till Alla Medarbetare",
        "Nachricht an Alle Mitarbeiter",
        "Antwort an Support Team",
        "E-Mail von Amazon Business",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_funerals_and_baptisms_protect_the_person() -> None:
    for text, name in (
        ("Taufe von Quirin Habermehl", "Habermehl"),
        ("Trauerfeier für Quirin Habermehl", "Habermehl"),
        ("Begravning Anna Lindqvist", "Lindqvist"),
        ("Beerdigung Thomas Schneider", "Schneider"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in ("Begravning Information Kyrkan", "Beerdigung Kosten Übersicht", "Trauerfeier Ablauf Musik"):
        for out in _both(text):
            assert out == text, (text, out)


def test_household_surnames_are_protected() -> None:
    for text, name in (
        ("Familie Müller", "Müller"),
        ("Familjen Lindqvist", "Lindqvist"),
        ("Hos familjen Berg", "Berg"),
        ("Bei Familie Schneider", "Schneider"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in ("Family Guy", "Family Link", "Familjen Semester", "Familie Urlaub Planung", "Familie & Freunde"):
        for out in _both(text):
            assert out == text, (text, out)


def test_personal_workspaces_and_recordings_protect_the_name() -> None:
    for text in (
        "Quirin Habermehl's team library - Figma",
        "Quirin Habermehl's Miro board",
        "Recording by Quirin Habermehl - Loom",
        "Personal space - Quirin Habermehl",
        "Persönlicher Bereich - Quirin Habermehl",
        "Personligt utrymme - Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in ("Today's Board", "Recording by Zoom Cloud", "Personal space - Settings"):
        for out in _both(text):
            assert out == text, (text, out)


def test_absence_notices_protect_the_person() -> None:
    for text, name in (
        ("Quirin Habermehl OOO", "Habermehl"),
        ("Quirin Habermehl ist nicht im Büro", "Habermehl"),
        ("Automatische Antwort: Quirin Habermehl", "Habermehl"),
        ("Autosvar: Quirin Habermehl", "Habermehl"),
        ("Quirin Habermehl sjuk", "Habermehl"),
        ("Quirin Habermehl krank", "Habermehl"),
        ("Urlaub Thomas Schneider", "Schneider"),
        ("Semester Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Automatic reply: Your request",
        "Urlaub Mallorca Planung",
        "Semester Grekland Kreta",
        "Hela Teamet ledig",
        "Bästa Vänner hemma",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_orders_and_addresses_protect_the_recipient():
    for text in (
        "Bestellung für Quirin Habermehl",
        "Order for Quirin Habermehl",
        "Beställning för Quirin Habermehl",
        "Gutschein für Quirin Habermehl",
        "Presentkort till Quirin Habermehl",
        "Versand an Quirin Habermehl",
        "Lieferadresse: Quirin Habermehl",
        "Rechnungsadresse: Quirin Habermehl",
        "Leveransadress: Quirin Habermehl",
        "Faktureringsadress: Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Order for Office Supplies",
        "Bestellung für Neue Kunden",
        "Gutschein für Amazon Prime",
        "Gift Card for Apple Store",
        "Versand an Packstation Berlin",
        "Beställning för Kontoret Stockholm",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_prescriptions_protect_listed_patients_not_recipes():
    for text, name in (
        ("Rezept für Thomas Schneider", "Schneider"),
        ("E-Rezept für Thomas Schneider", "Schneider"),
        ("Recept för Anna Lindqvist", "Lindqvist"),
        ("Prescription for Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Rezept für Apfel Strudel",
        "Rezept für Wiener Schnitzel",
        "Rezept für Berliner Pfannkuchen",
        "Recept för Saffransbullar Lucia",
        "Recept för Kanelbullar",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_onboarding_references_and_salary_talks_protect_the_person():
    for text in (
        "Einarbeitung Quirin Habermehl",
        "Introduktion Quirin Habermehl",
        "Referenz Quirin Habermehl",
        "Referens Quirin Habermehl",
        "Gehaltsverhandlung Quirin Habermehl",
        "Löneförhandling Quirin Habermehl",
        "Lönesamtal Quirin Habermehl",
        "Probezeit Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Probezeit Regelung Übersicht",
        "Referenz Kunden Liste",
        "Referenz Projekte Übersicht",
        "Gehaltsverhandlung Tipps Tricks",
        "Introduktion Nya Medarbetare",
        "Einarbeitung Neue Mitarbeiter",
        "Referenz Architektur Dokument",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_travel_and_celebrations_protect_the_person():
    for text, name in (
        ("Hochzeit von Quirin Habermehl", "Habermehl"),
        ("Wedding of Quirin Habermehl", "Habermehl"),
        ("Farewell for Quirin Habermehl", "Habermehl"),
        ("Avtackning av Quirin Habermehl", "Habermehl"),
        ("Abholung von Quirin Habermehl", "Habermehl"),
        ("Flug für Thomas Schneider", "Schneider"),
        ("Flyg för Anna Lindqvist", "Lindqvist"),
        ("Tågbiljett för Anna Lindqvist", "Lindqvist"),
        ("Hochzeit Thomas Schneider", "Schneider"),
        ("Bröllop Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Flug für Frankfurt München",
        "Flight for London Heathrow",
        "Ticket für Champions League",
        "Ticket für Rock Am Ring",
        "Hochzeit Location Ideen",
        "Hochzeit von Figaro",
        "Abschied Kollegen Geschenk",
        "Hämtning Paket Postnord",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_viewings_handovers_and_sublets_protect_the_person():
    for text in (
        "Besichtigung mit Quirin Habermehl",
        "Visning med Quirin Habermehl",
        "Viewing with Quirin Habermehl",
        "Übergabe an Quirin Habermehl",
        "Tid med Quirin Habermehl",
        "Nachmieter Quirin Habermehl",
        "Untermietvertrag Quirin Habermehl",
        "Andrahandskontrakt Quirin Habermehl",
        "Bilförsäkring Quirin Habermehl",
        "Kfz-Versicherung Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Viewing with Estate Agent",
        "Nachmieter Gesucht Berlin",
        "Bilförsäkring Jämförelse Pris",
        "Übergabe an Hausverwaltung Müller",
        "Übergabe an Neue Mieter",
        "Visning med Fastighetsbyrån Svensk",
        "Tid med Vårdcentralen Solna",
        "Tid med Barnen",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_social_post_titles_protect_the_author():
    for text in (
        'Quirin Habermehl on Instagram: "Sommer"',
        'Quirin Habermehl på Facebook: "Semester"',
        "Quirin Habermehl on X: “Hello”",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Best Practices on LinkedIn: Tips",
        "Apple Event on YouTube: Keynote",
        'Neue Features on Instagram: "Reels"',
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_debits_loans_and_debts_protect_the_person():
    for text in (
        "Lastschrift Quirin Habermehl",
        "Gutschrift von Quirin Habermehl",
        "Darlehen Quirin Habermehl",
        "Schulden Quirin Habermehl",
        "Skuldebrev Quirin Habermehl",
        "Loan agreement Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Lastschrift Stadtwerke München",
        "Überweisung an Stadtwerke München",
        "Darlehen Sparkasse Köln",
        "Darlehen Zinsen Vergleich",
        "Schulden Bund Länder",
        "Schulden Abbauen Tipps",
        "Lastschrift Mandat Formular",
        "Gutschrift von Amazon Marketplace",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_supervisors_theses_and_exams_protect_the_person():
    for text, name in (
        ("Betreuer: Quirin Habermehl", "Habermehl"),
        ("Doktorvater Quirin Habermehl", "Habermehl"),
        ("Masterarbeit Thomas Schneider", "Schneider"),
        ("Examensarbete Anna Lindqvist", "Lindqvist"),
        ("Thesis Anna Lindqvist", "Lindqvist"),
        ("Klausur Thomas Schneider", "Schneider"),
        ("Nachhilfe Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Thesis Neural Networks",
        "Klausur Lineare Algebra",
        "Tentamen Statistik Facit",
        "Examensarbete Hållbar Utveckling",
        "Bachelorarbeit Soziale Arbeit",
        "Masterarbeit Erneuerbare Energien",
        "Klausur Öffentliches Recht",
        "Betreuer: Lehrstuhl Informatik",
        "Tutor: Online Kurs",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_blood_tests_and_vaccinations_protect_the_patient():
    for text, name in (
        ("Blutwerte Quirin Habermehl", "Habermehl"),
        ("Blutbild Quirin Habermehl", "Habermehl"),
        ("Blodprov Quirin Habermehl", "Habermehl"),
        ("Doctor appointment Quirin Habermehl", "Habermehl"),
        ("Impfung Thomas Schneider", "Schneider"),
        ("Vaccinering Anna Lindqvist", "Lindqvist"),
        ("Kinderarzt Anna Lindqvist", "Lindqvist"),
        ("Hausarzt Thomas Schneider", "Schneider"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Impfung Grippe Herbst",
        "MRT Gerät Wartung",
        "Vaccination Covid Booster",
        "Barnläkare Akuten Solna",
        "Hausarzt Notdienst Wochenende",
        "Blutbild Werte Erklärung",
        "Blodprov Fasta Inför",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_training_partners_coaches_and_memberships_protect_the_person():
    for text in (
        "Training mit Quirin Habermehl",
        "Träning med Quirin Habermehl",
        "Padel med Quirin Habermehl",
        "Golf mit Quirin Habermehl",
        "Trainer: Quirin Habermehl",
        "Tränare: Quirin Habermehl",
        "Coach: Quirin Habermehl",
        "Mitgliedsantrag Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Training mit Kettlebells",
        "Training mit Microsoft Teams",
        "Training with Power BI",
        "Training with Google Analytics",
        "Padel med Kollegorna",
        "Tennis mit Freunden",
        "Coach: Agile Teams",
        "Trainer: Excel Grundlagen",
        "Mitgliedsantrag Sportverein Download",
        "Mitgliedsantrag Formular Verein",
        "Träning med Personlig Tränare",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_initial_and_surname_after_a_person_cue_is_protected():
    for text, name in (
        ("Dear Q. Habermehl", "Habermehl"),
        ("Möte med Q. Habermehl", "Habermehl"),
        ("Bestellung für Q. Habermehl", "Habermehl"),
        ("Dear A. Lindqvist", "Lindqvist"),
        ("Möte med A. Lindqvist och B. Berg", "Lindqvist"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Dear A. Customer",
        "Möte med A. Team",
        "Meeting with Q. Brown fox",
        "Re: Q. Habermehl",
        "Plan B. Strategy",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_birth_dates_and_surname_first_names_are_protected():
    for text in (
        "Habermehl, Quirin (geb. 12.03.1985)",
        "Quirin Habermehl geb. 12.03.1985",
        "Brennecke, Ylvi född 1990",
    ):
        for out in _both(text):
            assert "Habermehl" not in out and "Brennecke" not in out, (text, out)
            # Placeholder tokens are random hex and can contain the same digits.
            dates = re.sub(r"\b[A-Z]+_[0-9A-F]{6,}\b", "", out)
            assert "1985" not in dates and "1990" not in dates, (text, out)
    local_a, hosted_a = _both("Habermehl, Quirin (geb. 12.03.1985)")
    local_b, hosted_b = _both("Quirin Habermehl (geb. 12.03.1985)")
    assert local_a == local_b and hosted_a == hosted_b
    for out in _both("Meldebescheinigung Quirin Habermehl"):
        assert "Habermehl" not in out, out
    for text in ("Meldebescheinigung Bürgeramt Termin", "Körkort Teori Prov", "Stockholm, Sweden (founded 1252)"):
        for out in _both(text):
            assert out == text, (text, out)


def test_childcare_and_school_enrolment_protect_the_child():
    for text in (
        "Eingewöhnung Quirin Habermehl",
        "Inskolning Quirin Habermehl",
        "Kita-Platz Quirin Habermehl",
        "Förskoleplats Quirin Habermehl",
        "Schulanmeldung Quirin Habermehl",
        "Elterngespräch Quirin Habermehl",
        "Abholberechtigung Quirin Habermehl",
        "Krankmeldung Schule Quirin Habermehl",
        "Sjukanmälan Förskolan Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Eingewöhnung Kita Tipps",
        "Kita-Platz Suche München",
        "Förskoleplats Kö Stockholm",
        "Elterngespräch Vorbereitung Fragen",
        "Schulanmeldung Grundschule Berlin",
        "Inskolning Förskolan Solrosen",
        "Krankmeldung Schule Bitte Beachten",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_mixed_language_meetings_and_office_hours_protect_the_person():
    for text in (
        "Meeting mit Quirin Habermehl",
        "Meeting med Quirin Habermehl",
        "Call mit Quirin Habermehl",
        "Call med Quirin Habermehl",
        "Sync mit Quirin Habermehl",
        "Jour Fixe mit Quirin Habermehl",
        "Abstimmung mit Quirin Habermehl",
        "Lunch mit Quirin Habermehl",
        "Kick-off mit Quirin Habermehl",
        "Sprechstunde Quirin Habermehl",
        "Mottagning Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Sync mit Google Drive",
        "Sync med Outlook Kalender",
        "Call mit Microsoft Teams",
        "Meeting med Ledningsgruppen",
        "Abstimmung mit Vertrieb Marketing",
        "Kick-off mit Kunde Neu",
        "Jour Fixe mit Team Alpha",
        "Termin bei Bürgeramt Mitte",
        "Tid hos Frisören Klipp",
        "Sprechstunde Dienstag Nachmittag",
        "Sprechstunde Professor Online",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_deputies_successors_and_signature_marks_protect_the_person():
    for text in (
        "Vertretung für Quirin Habermehl",
        "In Vertretung Quirin Habermehl",
        "Stellvertretung Quirin Habermehl",
        "Vikarie för Quirin Habermehl",
        "Cover for Quirin Habermehl",
        "Übergabe von Quirin Habermehl",
        "Nachfolge Quirin Habermehl",
        "Efterträdare Quirin Habermehl",
        "i.V. Quirin Habermehl",
        "i.A. Quirin Habermehl",
        "gez. Quirin Habermehl",
        "ppa. Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Vertretungsplan Woche",
        "Vertretung für Lehrkraft Mathe",
        "Vertretung Montag Klasse",
        "Cover for Night Shift",
        "Cover for Annual Report",
        "Nachfolge Planung Prozess",
        "Stellvertretung Geschäftsführung",
        "Übergabe von Projekt Dokumentation",
        "Vikarie för Klass",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_applications_and_ats_records_protect_the_candidate():
    for text in (
        "Application: Quirin Habermehl",
        "Bewerbung: Quirin Habermehl",
        "Ansökan: Quirin Habermehl",
        "Bewerbung von Quirin Habermehl",
        "Application from Quirin Habermehl",
        "Personligt brev Quirin Habermehl",
        "Quirin Habermehl - Workable",
        "Quirin Habermehl | Teamtailor",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Job Application: Senior Developer",
        "Application: Mobile App Release",
        "Ansökan: Bygglov Villa",
        "Bewerbung von Studenten",
        "Personligt brev Mall Exempel",
        "Backend Developer - Workable",
        "Talent Pool - Teamtailor",
        "Sales Stockholm - Teamtailor",
        "Hiring Plan - Ashby",
        "Dear Hiring Manager",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_invoices_from_listed_people_protect_the_sender():
    for text, name in (
        ("Faktura från Anna Lindqvist", "Lindqvist"),
        ("Rechnung von Thomas Schneider", "Schneider"),
        ("Invoice from Anna Lindqvist", "Lindqvist"),
        ("Receipt from Thomas Schneider", "Schneider"),
    ):
        for out in _both(text):
            assert name not in out, (text, out)
    for text in (
        "Rechnung von Amazon EU",
        "Rechnung von Telekom Deutschland",
        "Invoice from Stripe Payments",
        "Faktura från Fortum Värme",
        "Invoice from Apple Distribution",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_norwegian_and_danish_invoices_invitations_and_meals_protect_the_person():
    for text in (
        "Faktura til Quirin Habermehl",
        "Regning til Quirin Habermehl",
        "Invitasjon fra Quirin Habermehl",
        "Invitation fra Quirin Habermehl",
        "Lunsj med Quirin Habermehl",
        "Frokost med Quirin Habermehl",
        "Middag med Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Faktura til Equinor ASA",
        "Regning til Oslo Kommune",
        "Møte med Bergen Kommune",
        "Invitasjon fra Styret",
        "Lunsj med Kollegaer",
        "Middag med Familien",
        "Kaffe med Teamet",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_norwegian_and_danish_hr_records_protect_the_person():
    for text in (
        "Arbeidsavtale Quirin Habermehl",
        "Ansættelseskontrakt Quirin Habermehl",
        "Lønnsslipp Quirin Habermehl",
        "Lønseddel Quirin Habermehl",
        "Sykemelding Quirin Habermehl",
        "Sygemelding Quirin Habermehl",
        "Oppsigelse Quirin Habermehl",
        "Medarbeidersamtale Quirin Habermehl",
        "Attest Quirin Habermehl",
        "Vitnemål Quirin Habermehl",
        "Foreldrepermisjon Quirin Habermehl",
        "Barselsorlov Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Arbeidsavtale Mal Norsk",
        "Lønnsslipp Forklaring Felt",
        "Sykemelding Regler Arbeidsgiver",
        "Oppsigelse Leilighet Husleie",
        "Attest Mal Gratis",
        "Medarbeidersamtale Spørsmål Liste",
        "Vitnemål Videregående Skole",
        "Barselsorlov Regler Danmark",
        "Oppsigelse Skjema Eksempel",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_finnish_hr_records_protect_the_person():
    for text in (
        "Työsopimus Quirin Habermehl",
        "Palkkalaskelma Quirin Habermehl",
        "Sairauslomatodistus Quirin Habermehl",
        "Irtisanominen Quirin Habermehl",
        "Kehityskeskustelu Quirin Habermehl",
        "Työtodistus Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Työsopimus Malli Pohja",
        "Kehityskeskustelu Kysymykset Lista",
        "Irtisanominen Ohjeet Esimerkki",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_dutch_french_and_spanish_hr_records_protect_the_person():
    for text in (
        "Arbeidscontract Quirin Habermehl",
        "Loonstrook Quirin Habermehl",
        "Ziekmelding Quirin Habermehl",
        "Ontslag Quirin Habermehl",
        "Functioneringsgesprek Quirin Habermehl",
        "Contrat de travail Quirin Habermehl",
        "Fiche de paie Quirin Habermehl",
        "Licenciement Quirin Habermehl",
        "Entretien annuel Quirin Habermehl",
        "Contrato de trabajo Quirin Habermehl",
        "Nómina Quirin Habermehl",
        "Despido Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Loonstrook Uitleg Voorbeeld",
        "Fiche de paie Modèle Gratuit",
        "Contrato de trabajo Plantilla Ejemplo",
        "Ontslag Nemen Tips",
        "Licenciement Économique Procédure",
        "Entretien annuel Questions Exemple",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_dutch_french_and_spanish_calls_and_meals_protect_the_person():
    for text in (
        "Lunch met Quirin Habermehl",
        "Bellen met Quirin Habermehl",
        "Appel avec Quirin Habermehl",
        "Almuerzo con Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Afspraak met Gemeente Utrecht",
        "Reunión con Recursos Humanos",
        "Lunch met Het Team",
        "Appel avec Service Client",
        "Almuerzo con Compañeros",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_tax_and_pension_statements_protect_the_person():
    for text in (
        "Lohnsteuerbescheinigung Quirin Habermehl",
        "Kontrolluppgift Quirin Habermehl",
        "Versicherungsverlauf Quirin Habermehl",
        "Renteninformation Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Lohnsteuerbescheinigung Arbeitgeber Frist",
        "Kontrolluppgift Skatteverket Datum",
        "Renteninformation Deutsche Rentenversicherung",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_mail_headers_protect_people_in_hosted_results_too():
    for text in (
        '"Quirin Habermehl" <q@example.com>',
        "“Quirin Habermehl” <q@example.com>",
        "Till: Quirin Habermehl, Anna Lindqvist",
        "Gesendet von Quirin Habermehl",
        "Skickat från Quirin Habermehl",
        "Sent from Quirin Habermehl",
    ):
        for out in _both(text):
            assert "Habermehl" not in out, (text, out)
    for text in (
        "Sent from my iPhone",
        "Gesendet von meinem iPhone",
        "Skickat från min iPhone",
        "Gesendet von Microsoft Outlook",
        "Sent from Mail for Windows",
        "Till: Alla Medarbetare",
        "Till: Samtliga Chefer",
    ):
        for out in _both(text):
            assert out == text, (text, out)


def test_double_barrelled_surnames_in_record_titles_are_protected_whole():
    for text, parts in (
        ("Lönesamtal Åsa Öberg-Ståhl", ("Öberg", "Ståhl")),
        ("Lönesamtal Anna Lindqvist-Berg", ("Lindqvist", "Berg")),
        ("Arbeitsvertrag Anna-Lena Müller-Lüdenscheidt", ("Müller", "Lüdenscheidt")),
    ):
        for out in _both(text):
            assert not any(p in out for p in parts), (text, out)
    for text, label in (
        ("Uppsägning Quirin Habermehl-Rapport", "-Rapport"),
        ("Arbeitsvertrag Quirin Habermehl-Final", "-Final"),
        ("Arbeitsvertrag Quirin Habermehl-Entwurf-Final", "-Entwurf-Final"),
    ):
        for out in _both(text):
            assert "Habermehl" not in out and out.endswith(label), (text, out)


def test_staff_speaker_and_profile_links_protect_the_person():
    from shared.core.browser_privacy import minimize_known_resource_path

    local, _hosted = _both("https://www.example.com/team/anna-lindqvist")
    assert "lindqvist" not in local, local
    local, _hosted = _both("https://www.example.de/mitarbeiter/thomas-schneider/")
    assert "schneider" not in local, local
    local, _hosted = _both("https://www.xing.com/profile/Quirin_Habermehl")
    assert "Habermehl" not in local, local
    for text in ("https://www.example.com/team/engineering", "https://blog.example.com/authors/data-team"):
        local, _hosted = _both(text)
        assert local == text, local
    assert minimize_known_resource_path("www.xing.com", "/profile/Quirin_Habermehl") == "/profile/:person"
    assert minimize_known_resource_path("www.example.de", "/mitarbeiter/thomas-schneider") == "/mitarbeiter/:id"
    assert minimize_known_resource_path("conf.example.com", "/speakers/thomas-schneider") == "/speakers/:id"
    assert minimize_known_resource_path("www.example.de", "/mitarbeiter/") == "/mitarbeiter/"


def test_condolence_godparent_and_housewarming_notes_protect_the_person():
    for text in (
        "Beileid an Quirin Habermehl - Gmail",
        "Patenschaft für Quirin Habermehl",
        "Gratulation an Quirin Habermehl zum Jubiläum",
        "Housewarming bei Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Beileid an die Familie", "Patenschaft für Kinder in Afrika", "Glückwünsche an das Team"):
        local, _hosted = _both(text)
        assert local == text, local


def test_legal_titles_protect_the_person_and_keep_file_labels():
    for text in (
        "Vorsorgevollmacht Quirin Habermehl",
        "Patientenverfügung Quirin Habermehl.docx",
        "Erbschein Quirin Habermehl",
        "Klage gegen Quirin Habermehl",
        "Mahnung an Quirin Habermehl",
        "Gegner: Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    local, _hosted = _both("Mandat Quirin Habermehl ./. Müller")
    assert local.startswith("Mandat PERSON_") and "Habermehl" not in local and "Müller" not in local, local
    local, _hosted = _both("Akte Habermehl ./. Schneider")
    assert local.startswith("Akte PERSON_") and "Schneider" not in local, local
    for text in ("Patientenverfügung Vorlage", "Klage gegen Bescheid", "Mahnung an Kunden", "Erbschein beantragen"):
        local, _hosted = _both(text)
        assert local == text, local


def test_discharge_letters_and_care_assessments_protect_the_patient():
    for text in (
        "Entlassbrief Quirin Habermehl",
        "Röntgenbefund Quirin Habermehl",
        "Pflegegrad Quirin Habermehl",
        "Pflegegutachten Quirin Habermehl",
        "Reha-Antrag Quirin Habermehl",
        "Termin Physio Quirin Habermehl",
        "Therapiebericht Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Befund Interpretation Grundlagen", "Pflegegrad Berechnung Tabelle", "Physio Übungen Rücken",
                 "Pflegegrad 3 Leistungen"):
        local, _hosted = _both(text)
        assert local == text, local


def test_school_consent_and_support_papers_protect_the_child():
    for text in (
        "Einverständniserklärung Klassenfahrt Quirin Habermehl",
        "Entschuldigung für Quirin Habermehl",
        "Beurlaubung Quirin Habermehl",
        "Nachteilsausgleich Quirin Habermehl",
        "Schulbegleitung Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Entschuldigung für die Verspätung", "Entschuldigung für Fehlzeiten Vorlage",
                 "Einverständniserklärung Datenschutz Muster", "Klassenfahrt Berlin Packliste",
                 "Schulbegleitung Kosten Jugendamt"):
        local, _hosted = _both(text)
        assert local == text, local


def test_rental_papers_protect_the_tenant():
    for text in (
        "Mietschuldenfreiheitsbescheinigung Quirin Habermehl",
        "Selbstauskunft Quirin Habermehl",
        "Kaution Quirin Habermehl",
        "Nebenkostenabrechnung Quirin Habermehl",
        "Mietminderung Quirin Habermehl",
        "Hyresavi Quirin Habermehl",
        "Wohnungsgeberbestätigung Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    local, _hosted = _both("Kündigung Mietvertrag Quirin Habermehl")
    assert local.startswith("Kündigung Mietvertrag PERSON_"), local
    for text in ("Nebenkostenabrechnung 2025 prüfen", "Kaution zurückfordern Muster",
                 "Mietminderung Heizungsausfall Tabelle", "Mieterhöhung Vergleichsmiete Rechner"):
        local, _hosted = _both(text)
        assert local == text, local


def test_visa_and_immigration_appointments_protect_the_applicant():
    for text in (
        "Visum Quirin Habermehl",
        "Blue Card Quirin Habermehl",
        "Ausländerbehörde Termin Quirin Habermehl",
        "Migrationsverket Termin Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    local, _hosted = _both("Ausländerbehörde Termin Quirin Habermehl")
    assert local.startswith("Ausländerbehörde Termin PERSON_"), local
    for text in ("Visum Indien beantragen", "Blue Card Voraussetzungen Gehalt", "Blue Card Mastercard Login",
                 "Ausländerbehörde Termin online buchen", "Krankmeldung Termin Arzt"):
        local, _hosted = _both(text)
        assert local == text, local


def test_timesheets_rosters_and_absences_protect_the_employee():
    for text in (
        "Reisekosten Quirin Habermehl",
        "Utlägg Quirin Habermehl",
        "Zeiterfassung Quirin Habermehl KW 42",
        "Tidrapport Quirin Habermehl v.42",
        "Überstunden Quirin Habermehl",
        "Dienstplan Quirin Habermehl",
        "Abwesenheit Quirin Habermehl",
        "Krank: Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Reisekosten Pauschale Inland", "Überstunden Regelung Teilzeit", "Dienstplan Vorlage Excel",
                 "Dienstplan Station 3", "Krank: Was tun?", "Zeiterfassung Pflicht Urteil"):
        local, _hosted = _both(text)
        assert local == text, local


def test_call_notices_protect_the_caller():
    for text in (
        "Verpasster Anruf: Quirin Habermehl",
        "WhatsApp-Anruf Quirin Habermehl",
        "Rückruf bei Quirin Habermehl",
        "Direct message - Quirin Habermehl - Slack",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    local, hosted = _both("Rückruf Anna Schneider")
    assert "Schneider" not in local and "Schneider" not in hosted, (local, hosted)
    for text in ("Rückruf Kundenservice Vodafone", "Rückruf Garantie Samsung", "Rückruf Service Telekom",
                 "WhatsApp-Anruf aufnehmen iPhone", "Direct message - Slack Help Center"):
        local, _hosted = _both(text)
        assert local == text, local


def test_english_hr_records_protect_the_employee():
    for text in (
        "PIP Quirin Habermehl",
        "Grievance Quirin Habermehl",
        "Notice period Quirin Habermehl",
        "Contractor agreement Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("pip install requests", "PIP Template Google Docs", "Grievance Policy UK", "Notice period UK Law",
                 "Contractor agreement Acme Corp", "PIP Boy Fallout"):
        local, _hosted = _both(text)
        assert local == text, local


def test_donation_and_membership_records_protect_the_person():
    for text in (
        "Spende von Quirin Habermehl",
        "Donation from Quirin Habermehl",
        "Zuwendungsbestätigung Quirin Habermehl",
        "Spendenquittung Quirin Habermehl",
        "Mitglied: Quirin Habermehl",
        "Member: Quirin Habermehl",
        "Mitgliedsbeitrag Quirin Habermehl",
        "Austritt Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    local, _hosted = _both("Kündigung Mitgliedschaft Quirin Habermehl")
    assert local.startswith("Kündigung Mitgliedschaft PERSON_"), local
    for text in ("Spende von Unternehmen absetzen", "Member: Premium Access", "Mitglied: Werden Sie Teil",
                 "Austritt Großbritannien EU", "Zuwendungsbestätigung Muster", "Mitgliedsbeitrag Steuer absetzen"):
        local, _hosted = _both(text)
        assert local == text, local


def test_bookings_protect_the_guest():
    for text in (
        "Reservation under Quirin Habermehl",
        "Tischreservierung Quirin Habermehl",
        "Hotelbuchung Quirin Habermehl",
        "Passagier: Quirin Habermehl",
        "Reisender: Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Tischreservierung Zum Löwen", "Hotelbuchung Berlin Mitte", "Passagier: Rechte bei Verspätung",
                 "Reservation under Review", "Hotelbuchung Stornieren Kosten"):
        local, _hosted = _both(text)
        assert local == text, local


def test_accident_and_police_papers_protect_the_person():
    for text in (
        "Unfallbericht Quirin Habermehl",
        "Schadensmeldung Quirin Habermehl",
        "Accident report Quirin Habermehl",
        "Anhörungsbogen Quirin Habermehl",
        "Polizeibericht Quirin Habermehl",
        "Zeugenaussage Quirin Habermehl",
        "Witness statement Quirin Habermehl",
        "Incident report Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Unfallbericht Vorlage PDF", "Polizeibericht Berlin Heute", "Incident report Production Outage",
                 "Witness statement Example UK", "Schadensmeldung Haftpflicht Formular"):
        local, _hosted = _both(text)
        assert local == text, local


def test_tax_and_benefit_claims_protect_the_claimant():
    for text in (
        "Elster Quirin Habermehl",
        "Grundsteuer Quirin Habermehl",
        "Nebenkosten Quirin Habermehl",
        "Rentenantrag Quirin Habermehl",
        "ALG Antrag Quirin Habermehl",
        "Pflegegeld Quirin Habermehl",
        "BAföG Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Elster Online Login", "Elster Zertifikat Verlängern", "Grundsteuer Berlin Hebesatz",
                 "Pflegegeld Höhe Tabelle", "BAföG Rechner Online", "Rentenantrag Stellen Unterlagen"):
        local, _hosted = _both(text)
        assert local == text, local


def test_family_status_papers_protect_the_person():
    for text in (
        "Mutterpass Quirin Habermehl",
        "Vaterschaftsanerkennung Quirin Habermehl",
        "Sorgerechtserklärung Quirin Habermehl",
        "Unterhaltsvorschuss Quirin Habermehl",
        "Namensänderung Quirin Habermehl",
        "Adoptionsantrag Quirin Habermehl",
        "Jugendamt Quirin Habermehl",
        "Tierarzt Rechnung Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Unterhalt Düsseldorfer Tabelle", "Jugendamt Berlin Mitte", "Namensänderung Nach Hochzeit",
                 "Cloud Adoption Framework Azure", "Adoption Rate Metrics Dashboard"):
        local, _hosted = _both(text)
        assert local == text, local


def test_payroll_and_bank_detail_records_protect_the_person():
    for text in (
        "Mandant Quirin Habermehl - DATEV",
        "Lohnkonto Quirin Habermehl",
        "Personalfragebogen Quirin Habermehl",
        "Sozialversicherungsausweis Quirin Habermehl",
        "SV-Meldung Quirin Habermehl",
        "Steuer-ID Quirin Habermehl",
        "Bankverbindung Quirin Habermehl",
        "IBAN Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("IBAN Rechner Prüfen", "IBAN Deutsche Bank", "Bankverbindung Sparkasse Köln",
                 "Mandant Neu Anlegen DATEV", "Personalfragebogen Vorlage Minijob"):
        local, _hosted = _both(text)
        assert local == text, local


def test_lessons_timetables_and_certificates_protect_the_learner():
    for text in (
        "Stundenplan Quirin Habermehl",
        "Fahrschule Quirin Habermehl",
        "Klavierunterricht Quirin Habermehl",
        "Nachhilfe Mathe Quirin Habermehl",
        "Teilnahmebestätigung Quirin Habermehl",
        "Certificate of completion Quirin Habermehl",
        "Urkunde Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Stundenplan Vorlage Excel", "Fahrschule Berlin Kosten", "Klavierunterricht Für Anfänger",
                 "Stundenplan Klasse 5b", "Certificate of completion Template Free", "Nachhilfe Englisch Online"):
        local, _hosted = _both(text)
        assert local == text, local


def test_property_purchase_papers_protect_the_buyer():
    for text in (
        "Wertgutachten Haus Quirin Habermehl",
        "Exposé Quirin Habermehl",
        "Notartermin Quirin Habermehl",
        "Grundbuchauszug Quirin Habermehl",
        "Kreditzusage Quirin Habermehl",
        "Baufinanzierung Quirin Habermehl",
        "Energieausweis Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Gutachten Bundesrechnungshof Bericht", "Exposé Wohnung Berlin Mitte", "Baufinanzierung Rechner Zinsen",
                 "Grundbuchauszug Online Beantragen", "Energieausweis Pflicht Vermietung"):
        local, _hosted = _both(text)
        assert local == text, local


def test_wedding_and_funeral_notices_protect_the_person():
    for text in (
        "Hochzeitseinladung Quirin Habermehl",
        "Trauzeuge Quirin Habermehl",
        "Gästeliste Hochzeit Quirin Habermehl",
        "Danksagung Quirin Habermehl",
        "Traueranzeige Quirin Habermehl",
        "Nachruf Quirin Habermehl",
        "Obituary Quirin Habermehl",
        "Funeral Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Hochzeitseinladung Vorlage Kostenlos", "Tischordnung Hochzeit Ideen", "Funeral Home Near Me",
                 "Danksagung Trauer Text", "Sitzplan Elbphilharmonie Hamburg", "Funeral Director Jobs"):
        local, _hosted = _both(text)
        assert local == text, local


def test_later_hiring_steps_protect_the_candidate():
    for text in (
        "Zweitgespräch Quirin Habermehl",
        "Probearbeiten Quirin Habermehl",
        "Assessment Center Quirin Habermehl",
        "Vertragsangebot Quirin Habermehl",
        "Rejection letter Quirin Habermehl",
    ):
        local, hosted = _both(text)
        assert "Habermehl" not in local, local
        assert "Habermehl" not in hosted, hosted
    for text in ("Absage Konzert Rammstein", "Zusage Elterngeld Bearbeitungszeit", "Probearbeiten Bezahlung Gesetz",
                 "Assessment Center Übungen", "Vertragsangebot Annehmen Formulierung"):
        local, _hosted = _both(text)
        assert local == text, local


def test_registration_and_intake_forms_protect_the_person():
    for title in (
        "Anmeldebogen Quirin Habermehl",
        "Aufnahmeantrag Quirin Habermehl",
        "Stammdatenblatt Quirin Habermehl",
        "Notfallkontakt Quirin Habermehl",
        "Patientenbogen Quirin Habermehl",
        "Anamnesebogen Quirin Habermehl",
        "Registration form Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Anmeldebogen Kita Vorlage",
        "Registration form Google Forms",
        "Notfallkontakt iPhone Einrichten",
        "Patientenbogen Zahnarzt Download",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_review_talks_and_personal_lists_protect_the_person():
    for title in (
        "Jahresgespräch Quirin Habermehl",
        "Feedbackgespräch Quirin Habermehl",
        "Zielvereinbarung Quirin Habermehl",
        "Sonderurlaub Quirin Habermehl",
        "Referenzschreiben Quirin Habermehl",
        "Bewerbungsfoto Quirin Habermehl",
        "Wunschliste Quirin Habermehl",
        "Abschiedsgeschenk Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Wunschliste Weihnachten Kinder",
        "Zielvereinbarung Vorlage Excel",
        "Feedbackgespräch Leitfaden Führungskräfte",
        "Sonderurlaub Umzug Regelung",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_leave_and_transfer_titles_protect_the_employee():
    for title in (
        "Tjänstledighet Quirin Habermehl",
        "Sjukintyg Quirin Habermehl",
        "Versetzung Quirin Habermehl",
        "Versetzungsantrag Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Ylvi" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Versetzung Ruhestand Beamte",
        "Versetzung in den Ruhestand",
        "Tjänstledighet Regler Kommun",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_employment_admin_titles_protect_the_employee():
    for title in (
        "Kündigungsschutzklage Quirin Habermehl",
        "Freistellung Quirin Habermehl",
        "Resturlaub Quirin Habermehl",
        "Teilzeitantrag Quirin Habermehl",
        "Homeoffice-Antrag Quirin Habermehl",
        "Nebentätigkeit Quirin Habermehl",
        "BEM-Gespräch Quirin Habermehl",
        "Arbeitsunfall Quirin Habermehl",
        "Dienstwagen Quirin Habermehl",
        "Firmenhandy Quirin Habermehl",
        "Laptop-Rückgabe Quirin Habermehl",
        "Zugangsdaten Quirin Habermehl",
        "Account-Sperre Quirin Habermehl",
        "Rückkehrgespräch Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Freistellung Betriebsrat Schulung",
        "Resturlaub Verfall Arbeitgeber",
        "Dienstwagen Versteuerung Rechner",
        "Zugangsdaten Microsoft Teams",
        "Zugangsdaten Deutsche Bank",
        "Freistellungsauftrag Sparkasse Online",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_transfers_and_medical_files_protect_the_person():
    for title in (
        "Überweisung Quirin Habermehl",
        "Treatment plan Quirin Habermehl",
        "Krankenakte Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Überweisung Sparkasse Online",
        "Überweisung Commerzbank Banking",
        "Überweisung Facharzt Hausarzt",
        "Überweisung Rückgängig Machen",
        "Krankenakte Einsicht Recht",
        "Treatment plan Template Word",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_school_reports_and_excuse_notes_protect_the_pupil():
    for title in (
        "Schulzeugnis Quirin Habermehl",
        "Abiturzeugnis Quirin Habermehl",
        "Entschuldigung Schule Quirin Habermehl",
        "Entschuldigungsschreiben Quirin Habermehl",
        "Kitagutschein Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Schulzeugnis Beglaubigen Lassen",
        "Kitagutschein Hamburg Beantragen",
        "Entschuldigungsschreiben Vorlage Arbeit",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_residence_permits_and_flight_tickets_protect_the_person():
    for title in (
        "Aufenthaltserlaubnis Quirin Habermehl",
        "Niederlassungserlaubnis Quirin Habermehl",
        "Einbürgerungsantrag Quirin Habermehl",
        "Flugticket Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Niederlassungserlaubnis Blaue Karte",
        "Flugticket Lufthansa Stornieren",
        "Flugticket Berlin Mallorca",
        "Aufenthaltserlaubnis Studium Arbeiten",
        "Einbürgerungsantrag Berlin Online",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_credit_and_debt_titles_protect_the_person():
    for title in (
        "Bonitätsauskunft Quirin Habermehl",
        "Kontoauszüge Quirin Habermehl",
        "Pfändung Quirin Habermehl",
        "Privatinsolvenz Quirin Habermehl",
        "Credit check Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Pfändung Konto Freibetrag",
        "Privatinsolvenz Dauer Restschuldbefreiung",
        "Kontoauszüge Sparkasse Drucken",
        "Credit check Experian Free",
        "Bonitätsauskunft Kostenlos Online",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_court_papers_protect_the_party():
    for title in (
        "Strafbefehl Quirin Habermehl",
        "Vorladung Quirin Habermehl",
        "Gerichtstermin Quirin Habermehl",
        "Scheidungsantrag Quirin Habermehl",
        "Mahnbescheid Quirin Habermehl",
        "Räumungsklage Quirin Habermehl",
        "Einstweilige Verfügung Quirin Habermehl",
        "Kontaktverbot Quirin Habermehl",
        "Court date Quirin Habermehl",
        "Custody hearing Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Strafbefehl Einspruch Frist",
        "Vorladung Als Zeuge Polizei",
        "Gerichtstermin Verschieben Krankheit",
        "Mahnbescheid Widerspruch Muster",
        "Einstweilige Verfügung Gewaltschutz Antrag",
        "Court date Lookup Online",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_care_and_disability_titles_protect_the_person():
    for title in (
        "Heimplatz Quirin Habermehl",
        "Pflegeheimplatz Quirin Habermehl",
        "GdB Antrag Quirin Habermehl",
        "Hilfsmittelantrag Quirin Habermehl",
        "Färdtjänst Quirin Habermehl",
        "Disability claim Quirin Habermehl",
        "Sterbebegleitung Quirin Habermehl",
        "Palliativversorgung Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Färdtjänst Stockholm Stad",
        "Heimplatz Kosten Sozialamt",
        "Sterbebegleitung Ausbildung Ehrenamt",
        "Disability claim Process Timeline",
        "Rollstuhl Faltbar Leicht",
        "Wheelchair Accessible Hotels",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_insurance_cases_and_traffic_penalties_protect_the_person():
    for title in (
        "Versicherungsfall Quirin Habermehl",
        "Leistungsantrag Quirin Habermehl",
        "Schadenfall Quirin Habermehl",
        "Kfz-Schaden Quirin Habermehl",
        "Fahrverbot Quirin Habermehl",
        "MPU-Gutachten Quirin Habermehl",
        "Försäkringsärende Quirin Habermehl",
        "Parkeringsböter Quirin Habermehl",
        "Fortkörning Quirin Habermehl",
        "Lebensversicherung Quirin Habermehl",
        "Berufsunfähigkeitsversicherung Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Lebensversicherung Allianz Kündigen",
        "Fahrverbot Einspruch Anwalt",
        "Fahrverbot Innenstadt Diesel",
        "Kfz-Schaden Melden Huk",
        "Parkeringsböter Bestrida Transportstyrelsen",
        "Fortkörning Böter Tabell",
        "Leistungsantrag Krankenkasse Formular",
        "Versicherungsfall Eingetreten Was Tun",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_life_event_titles_protect_the_person_celebrated():
    for title in (
        "Kommunion Quirin Habermehl",
        "Verlobung Quirin Habermehl",
        "Polterabend Quirin Habermehl",
        "Junggesellinnenabschied Quirin Habermehl",
        "Abschiedsfeier Quirin Habermehl",
        "Hochzeitsfotos Quirin Habermehl",
        "Geburtsanzeige Quirin Habermehl",
        "Studentfirande Quirin Habermehl",
        "Bachelorette party Quirin Habermehl",
        "Retirement party Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Taufe Kirche Evangelisch",
        "Kommunion Kleider Mädchen",
        "Kommunion Deko Tisch",
        "Verlobung Ring Gold",
        "Bröllop Stockholm Stadshus",
        "Begravning Svenska Kyrkan",
        "Bachelor party Las Vegas",
        "Junggesellenabschied Hamburg Ideen",
        "Retirement party Ideas Office",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_tenancy_handover_titles_protect_the_tenant():
    for title in (
        "Übergabeprotokoll Quirin Habermehl",
        "Wohnungsübergabe Quirin Habermehl",
        "Wohnungsbesichtigung Quirin Habermehl",
        "Untermieter Quirin Habermehl",
        "Nachsendeauftrag Quirin Habermehl",
        "Andrahandsuthyrning Quirin Habermehl",
        "Move-out inspection Quirin Habermehl",
        "Tenancy agreement Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Übergabeprotokoll Wohnung Vorlage",
        "Übergabeprotokoll Auto Verkauf",
        "Untermieter Erlaubnis Vermieter",
        "Nachsendeauftrag Deutsche Post",
        "Move-out inspection Checklist Template",
        "Wohnungsbesichtigung München Schwabing",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_estate_and_account_titles_protect_the_person():
    for title in (
        "Kontoeröffnung Quirin Habermehl",
        "Kontoschließung Quirin Habermehl",
        "Kontovollmacht Quirin Habermehl",
        "Depotübertrag Quirin Habermehl",
        "Erbschaft Quirin Habermehl",
        "Nachlassverzeichnis Quirin Habermehl",
        "Pflichtteil Quirin Habermehl",
        "Schenkungsvertrag Quirin Habermehl",
        "Dödsbo Quirin Habermehl",
        "Gåvobrev Quirin Habermehl",
        "Samboavtal Quirin Habermehl",
        "Probate Quirin Habermehl",
        "Inheritance Quirin Habermehl",
        "Trust deed Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Kontoeröffnung Postident Video",
        "Erbschaft Ausschlagen Frist",
        "Pflichtteil Berechnen Rechner",
        "Samboavtal Mall Gratis",
        "Probate Court Fees",
        "Inheritance Tax UK",
        "Inheritance Games Barnes",
        "Trust deed Scotland Advice",
        "Depotübertrag Trade Republic",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_counselling_and_consultation_sessions_protect_the_client():
    for title in (
        "Therapiesitzung Quirin Habermehl",
        "Paartherapie Quirin Habermehl",
        "Familienberatung Quirin Habermehl",
        "Suchtberatung Quirin Habermehl",
        "Samtalsterapi Quirin Habermehl",
        "Counselling Quirin Habermehl",
        "Therapy session Quirin Habermehl",
        "Beratungstermin Quirin Habermehl",
        "Erstgespräch Quirin Habermehl",
        "Kennenlerngespräch Quirin Habermehl",
        "Coaching session Quirin Habermehl",
        "Mentoring session Quirin Habermehl",
        "Nachsorgetermin Quirin Habermehl",
        "Follow-up call Quirin Habermehl",
        "Consultation call Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Familienberatung Caritas München",
        "Erziehungsberatung Diakonie Hamburg",
        "Counselling Psychology Degree",
        "Counseling Services Near Me",
        "Erstgespräch Psychotherapie Ablauf",
        "Beratungstermin Agentur Für Arbeit",
        "Follow-up call Script Sales",
        "Coaching session Agenda Template",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_club_and_childcare_titles_protect_the_child_or_member():
    for title in (
        "Probetraining Quirin Habermehl",
        "Spielerpass Quirin Habermehl",
        "Trainingsplan Quirin Habermehl",
        "Fitnessvertrag Quirin Habermehl",
        "Schwimmkurs Quirin Habermehl",
        "Ferienlager Quirin Habermehl",
        "Summer camp Quirin Habermehl",
        "Kindergeburtstag Quirin Habermehl",
        "Playdate Quirin Habermehl",
        "Babysitter Quirin Habermehl",
        "Tagesmutter Quirin Habermehl",
        "Au-pair Quirin Habermehl",
        "Schwimmkurs Quirin West",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Trainingsplan Muskelaufbau Anfänger",
        "Trainingsplan Halbmarathon Pdf",
        "Schwimmkurs Hallenbad Nord",
        "Ferienlager Ostsee Kinder",
        "Kindergeburtstag Mottoparty Piraten",
        "Au-pair Agentur Erfahrungen",
        "Fitnessvertrag Kündigen McFit",
        "Summer camp USA Counselor",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_specialists_and_screening_exams_protect_the_patient():
    for title, name in (
        ("Zahnarzt Thomas Schneider", "Schneider"),
        ("Augenarzt Anna Lindqvist", "Lindqvist"),
        ("Hebamme Anna Lindqvist", "Lindqvist"),
        ("Tandläkare Anna Lindqvist", "Lindqvist"),
        ("Dentist Thomas Schneider", "Schneider"),
        ("Ultraschall Anna Lindqvist", "Lindqvist"),
        ("Vorsorgeuntersuchung Quirin Habermehl", "Habermehl"),
        ("Schuleingangsuntersuchung Quirin Habermehl", "Habermehl"),
        ("Mammographie Quirin Habermehl", "Habermehl"),
        ("Darmspiegelung Quirin Habermehl", "Habermehl"),
    ):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in (
        "Mammographie Screening Alter",
        "Darmspiegelung Vorbereitung Abführmittel",
        "Vorsorgeuntersuchung Mann Ab 35",
        "Schuleingangsuntersuchung Berlin Termin",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_work_contract_titles_protect_the_worker():
    for title in (
        "Praktikumsvertrag Quirin Habermehl",
        "Werkstudentenvertrag Quirin Habermehl",
        "Honorarvertrag Quirin Habermehl",
        "Freelancer-Vertrag Quirin Habermehl",
        "Geheimhaltungsvereinbarung Quirin Habermehl",
        "Vertragsverlängerung Quirin Habermehl",
        "Änderungsvertrag Quirin Habermehl",
        "Praktikumszeugnis Quirin Habermehl",
        "Kündigungsbestätigung Quirin Habermehl",
        "Eigenkündigung Quirin Habermehl",
        "Praktikavtal Quirin Habermehl",
        "Internship agreement Quirin Habermehl",
        "Contract renewal Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Praktikumsvertrag Vorlage Word",
        "Vertragsverlängerung Befristung Regeln",
        "Kündigungsbestätigung Vodafone Anfordern",
        "Kündigungsbestätigung Netflix Abo",
        "Contract renewal Microsoft Azure",
        "Änderungsvertrag Arbeitszeit Reduzierung",
        "Eigenkündigung Sperrzeit Arbeitsamt",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_social_benefit_titles_protect_the_claimant():
    for title in (
        "Kinderzuschlag Quirin Habermehl",
        "Grundsicherung Quirin Habermehl",
        "Sozialhilfe Quirin Habermehl",
        "Mutterschaftsgeld Quirin Habermehl",
        "Försörjningsstöd Quirin Habermehl",
        "A-kassa Quirin Habermehl",
        "Child benefit Quirin Habermehl",
        "Universal credit Quirin Habermehl",
        "Housing benefit Quirin Habermehl",
        "Jobseeker's allowance Quirin Habermehl",
        "Benefit claim Quirin Habermehl",
        "Sanktion Jobcenter Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Kinderzuschlag Rechner Familienkasse",
        "Sozialhilfe Vermögen Schonvermögen",
        "A-kassa Unionen Villkor",
        "Child benefit Tax Charge",
        "Housing benefit Council Tax",
        "Universal credit Login Journal",
        "Benefit claim Status Check",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_pregnancy_and_diagnostics_titles_protect_the_patient():
    for title in (
        "Geburtsplan Quirin Habermehl",
        "Kinderwunsch Quirin Habermehl",
        "IVF-Behandlung Quirin Habermehl",
        "Fehlgeburt Quirin Habermehl",
        "Birth plan Quirin Habermehl",
        "Förlossning Quirin Habermehl",
        "Mödravård Quirin Habermehl",
        "Allergietest Quirin Habermehl",
        "ADHS-Diagnostik Quirin Habermehl",
        "Autismus-Diagnostik Quirin Habermehl",
        "Frühförderung Quirin Habermehl",
        "Mutter-Kind-Kur Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Geburtsplan Vorlage Pdf",
        "Kinderwunsch Klinik Hamburg",
        "Kinderwunsch Zentrum München",
        "Fehlgeburt Anzeichen Frühschwangerschaft",
        "Birth plan Template Printable",
        "ADHS-Diagnostik Erwachsene Wartezeit",
        "Mutter-Kind-Kur Ostsee Antrag",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_identifier_documents_protect_the_holder_and_the_number():
    for title in (
        "Kontonummer Quirin Habermehl",
        "Steuernummer Quirin Habermehl",
        "Personnummer Quirin Habermehl",
        "National insurance number Quirin Habermehl",
        "Kundennummer Quirin Habermehl",
        "Gesundheitskarte Quirin Habermehl",
        "Kreditkarte Quirin Habermehl",
        "Girokonto Quirin Habermehl",
        "PIN-Brief Quirin Habermehl",
        "Recovery codes Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title, secret in (
        ("Account number Anna Lindqvist", "Lindqvist"),
        ("Steuernummer: 12/345/67890", "67890"),
        ("Steuernr. 143/123/45678", "45678"),
        ("Rentenversicherungsnummer 12 150780 J 123", "150780"),
        ("Krankenversichertennummer A123456789", "123456789"),
        ("Kontonummer: DE89370400440532013000", "0532013000"),
        ("Account ID: acct_1AbCdEf", "acct_1AbCdEf"),
    ):
        for out in _both(title):
            assert secret not in out, (title, out)
    for title in (
        "Steuernummer Beantragen Finanzamt",
        "Personnummer Format Sverige",
        "Kreditkarte Kostenlos Vergleich",
        "Girokonto Eröffnen Online",
        "Kundennummer Telekom Finden",
        "Recovery codes GitHub Download",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_person_linked_numbers_are_tokenized_after_their_label():
    for title, secret in (
        ("Patientennummer 4455667", "4455667"),
        ("Patienten-ID: P-883421", "883421"),
        ("Versicherungsnummer 12345678", "12345678"),
        ("Policennummer: 987654321", "987654321"),
        ("Polisnummer 55443322", "55443322"),
        ("Vertragsnummer 55-778899", "778899"),
        ("Avtalsnummer 2024-55871", "55871"),
        ("Mandatsreferenz ABC123456", "ABC123456"),
        ("Rentennummer 65 170839 J 003", "170839"),
        ("Matrikelnummer 1234567", "1234567"),
        ("Aktenzeichen 3 O 123/24", "123/24"),
        ("Az.: 12 C 345/23", "345/23"),
        ("Geschäftszeichen 1 BvR 2347/19", "2347/19"),
        ("Case number Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(title):
            assert secret not in out, (title, out)
    for title in (
        "Aktenzeichen unbekannt",
        "Az Zeitung Abo",
        "Versicherungsnummer finden",
        "Vertragsnummer Telekom finden",
        "Mandatsreferenz Bedeutung",
        "USt-IdNr. DE123456789",
        "BIC COBADEFFXXX",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_student_claim_and_tenant_numbers_are_tokenized():
    for title, secret in (
        ("Student ID 20231234", "20231234"),
        ("Student number: S1234567", "1234567"),
        ("Elevnummer 445566", "445566"),
        ("Försäkringsnummer 12345678", "12345678"),
        ("Skadenummer 2024-778899", "778899"),
        ("Claim number CLM-445566", "445566"),
        ("Schadennummer 12-345678-9", "345678"),
        ("Mieternummer 445566", "445566"),
        ("Hyresgästnummer 1234-5", "1234-5"),
        ("Tenant ID 88-1234", "88-1234"),
        ("Student ID Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(title):
            assert secret not in out, (title, out)
    for title in (
        "Student ID card replacement",
        "Claim number lookup",
        "Schadennummer wo finden",
        "Invoice number 10045",
        "Fakturanummer 10045",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_membership_ticket_and_gift_card_numbers_are_protected():
    for title, secret in (
        ("Library card 29384756", "29384756"),
        ("Frequent flyer number LH 992233445", "992233445"),
        ("Gym membership ID 445566", "445566"),
        ("Membership ID: M-445566", "445566"),
        ("Ticket number 220-1234567890", "1234567890"),
        ("Prisoner number A1234BC", "A1234BC"),
        ("Häftlingsnummer 4455", "4455"),
        ("Gift card code X7K9-P2Q4-M8N3", "P2Q4"),
        ("Gift card PIN 4471", "4471"),
        ("Presentkortskod 9988776655", "9988776655"),
    ):
        for out in _both(title):
            assert secret not in out, (title, out)
    for title in (
        "Library card renewal online",
        "Frequent flyer programs compared",
        "Ticket number 4471",
        "Support ticket number 88231",
        "Gift card code not working",
        "Voucher code SUMMER2026",
        "Room 214 Hotel",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_messenger_handles_kenncode_and_plus_phone_numbers():
    for title, secret, kind in (
        ("Discord anna#1234", "anna#1234", "USER_"),
        ("Threema-ID: X7K9P2Q4", "X7K9P2Q4", "USER_"),
        ("Kenncode: 998877", "998877", "SECRET_"),
        ("Signal +4915112345678", "4915112345678", "PHONE_"),
        ("Kreditkarte +4111111111111111", "4111111111111111", "PAYMENT_CARD_"),
    ):
        for out in _both(title):
            assert secret not in out and kind in out, (title, out)
    for title in ("Discord server rules", "Threema Work pricing", "Discord Nitro 2026"):
        for out in _both(title):
            assert out == title, (title, out)


def test_gamer_ids_passports_member_cards_and_household_numbers_are_tokenized():
    for title, raw in (
        ("Xbox Gamertag QuirinH92", "QuirinH92"),
        ("Skype-ID: live:quirin.habermehl", "habermehl"),
        ("PSN-ID quirin_h", "quirin_h"),
        ("BattleTag Quirin#2291 - Blizzard", "Quirin#2291"),
        ("Reisepassnummer C01X00T47", "C01X00T47"),
        ("Reisepass C01X00T47 - Kopie", "C01X00T47"),
        ("Mitgliedsnummer 4711-2233 - Sportverein", "4711-2233"),  # ACCOUNT_ID, like Medlemsnummer
        ("Medlemsnummer 88213 - Friskis", "88213"),
        ("BahnCard 25 7081 4112 3456 7890", "3456"),
        ("Kundenkarte 9276 1234 5678 - Payback", "9276"),
        ("Membership number 55120 - Gym", "55120"),
        ("Fahrgestellnummer WVWZZZ1JZXW000001", "WVWZZZ1JZXW000001"),
        ("Zählernummer 1ESY1160123456 - Stadtwerke", "1ESY1160123456"),
        ("Mätarnummer 7345123 - Ellevio", "7345123"),
        ("Vertragskonto 210004711 - E.ON", "210004711"),
        ("Sim-Karte PUK 12345678", "12345678"),
        ("Kindergeldnummer 123FK456789", "123FK456789"),
        ("BAföG-Förderungsnummer 123456789", "123456789"),
        ("Voter ID 4471-2210 - Election office", "4471-2210"),
        ("Visa number 7845123 - Embassy", "7845123"),
        ("Residence permit number Y12345678", "Y12345678"),
        ("Child benefit number 123FK456789", "123FK456789"),
        ("Boarding pass Quirin Habermehl LH 2001", "Habermehl"),
        ("Flugticket Quirin Habermehl ICE 597", "Quirin"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for title in (
        "Gamertag ändern - Xbox Support",
        "Skype-Name ändern",
        "Reisepass beantragen - Stadt Köln",
        "BahnCard 50 kaufen - DB",
        "Kundenkarte beantragen",
        "Zählerstand 04512 kWh - Ablesung",
        "PUK vergessen - Telekom Hilfe",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_pickup_codes_vaccination_cards_and_booked_venues():
    for title, raw in (
        ("Abholcode 482913 - Packstation", "482913"),
        ("Postnummer 12345678 - DHL Packstation", "12345678"),
        ("Abholschein Quirin Habermehl - DHL", "Habermehl"),
        ("Impfausweis Quirin Habermehl", "Quirin"),
        ("Allergiepass Ylvi Habermehl", "Ylvi"),
        ("E-Rezept Ylvi Habermehl", "Habermehl"),
        ("Tresorcode 4711", "4711"),
        ("Garagentor-Code 4455", "4455"),
        ("Schlüsselsafe Code 1357", "1357"),
        ("Nyckelskåpskod 2468", "2468"),
        ("Bike lock code 1928", "1928"),
    ):
        for out in _both(title):
            # Placeholder tokens are random hex and can contain the same digits.
            assert raw not in re.sub(r"\b[A-Z]+_[0-9A-F]{6,}\b", "", out), (title, out)
    for title in (
        "Booking confirmation - Hotel Sacher Wien",
        "Buchungsbestätigung - Restaurant Lindenhof",
        "Mietwagen Gran Canaria - Sixt",
        "Impfpass Digital App",
        "Tresorcode ändern Anleitung",
        "E-Rezept Einlösen Apotheke",
    ):
        for out in _both(title):
            assert out == title, (title, out)
    for out in _both("Postnummer 11453 Stockholm"):
        assert "POSTCODE_" in out, out


def test_wallet_private_keys_and_monero_addresses_are_tokenized():
    for title, raw, kind in (
        ("Private key 5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ", "5HueCGU8rMjx", "SECRET_"),
        ("WIF: KwDiBf89QgGbjEhKnhXJuH7LrciVrZi3qYjgd9M7rFU73sVHnoWn", "KwDiBf89", "SECRET_"),
        ("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", "xprv9s21", "SECRET_"),
        ("Monero-Adresse 44AFFq5kSiGBoZ4NMDwYtN18obc8AemS33DBLWs3H7otXft3XjrpDtQGv7SqSsaBYBb98uNbr2VBBEt7f2wfn3RVGQBEP3A", "44AFFq5k", "CRYPTO_ADDRESS_"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out) and kind in out, (title, out)
    for out in _both("Lösegeld Bitcoin Adresse"):
        assert out == "Lösegeld Bitcoin Adresse", out


def test_couples_and_surname_first_names_after_document_words():
    for title, raws in (
        ("Hyresavtal Anna och Erik Lindqvist", ("Anna", "Erik", "Lindqvist")),
        ("Steuererklärung 2023 Thomas und Ylvi Habermehl", ("Thomas", "Ylvi", "Habermehl")),
        ("Mietvertrag Lindqvist, Anna", ("Anna", "Lindqvist")),
        ("Mietvertrag - Habermehl, Quirin", ("Quirin", "Habermehl")),
    ):
        for out in _both(title):
            assert not any(raw in out for raw in raws), (title, out)
    for title in (
        "Kündigung Strom und Gas Anbieter",
        "Mietvertrag Berlin, Mitte",
        "Kontoauszug Sparkasse, Filiale",
        "Arbeitsvertrag Anlage A.",
        "Steuererklärung Mann und Frau Zusammen",
        "Lebenslauf Deutsch und Englisch Vorlage",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_german_doctoral_titles_and_abbreviated_family():
    for title, raw in (
        ("Termin bei Dr. med. Ylvi Habermehl", "Habermehl"),
        ("Dr. med. dent. Habermehl - Zahnarzt", "Habermehl"),
        ("Dr. rer. nat. Ylvi Habermehl", "Ylvi"),
        ("Termin bei Dr. med. Schneider", "Schneider"),
        ("Fam. Schneider - Grillabend", "Schneider"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for title in ("Dr. med. Vorlage Brief", "Fam. Urlaub Planung"):
        for out in _both(title):
            assert out == title, (title, out)


def test_degree_abbreviations_are_not_the_french_monsieur():
    for out in _both("M.Sc. Anna Lindqvist"):
        assert out.startswith("M.Sc. PERSON_") and "Lindqvist" not in out, out
    for title in ("M.Sc. Informatik Bewerbung", "M.A. Germanistik Studium"):
        for out in _both(title):
            assert out == title, (title, out)
    for out in _both("M. Dupont - Rendez-vous"):
        assert "Dupont" not in out, out


def test_document_names_followed_by_day_or_place_words():
    for title, raw in (
        ("Sjukanmälan Anna Lindqvist skolan", "Lindqvist"),
        ("Krankmeldung Quirin Habermehl morgen", "Habermehl"),
        ("Sick note Quirin Habermehl today", "Quirin"),
        ("Skolskjuts Ylvi Habermehl", "Ylvi"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for title in ("Krankmeldung Muster Vorlage heute", "Skolskjuts Regler Stockholm"):
        for out in _both(title):
            assert out == title, (title, out)


def test_school_conferences_504_plans_and_unfolded_document_words():
    for title, raw in (
        ("Zeugniskonferenz - Ylvi Habermehl, 7b", "Habermehl"),
        ("Klassenkonferenz Quirin Habermehl", "Quirin"),
        ("504 plan Quirin Habermehl", "Habermehl"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for title, kept in (
        ("Ergotherapie Quirin Habermehl Rezept", " Rezept"),
        ("Klassenfahrt Einverständnis Ylvi Habermehl", "Einverständnis PERSON_"),
    ):
        for out in _both(title):
            assert kept in out and "Habermehl" not in out, (title, out)
    for title in ("Ergotherapie Rezept Vorlage", "504 plan accommodations list"):
        for out in _both(title):
            assert out == title, (title, out)


def test_benefit_notices_1099_forms_and_swedish_month_tails():
    for title, raw in (
        ("Kindergeldbescheid Ylvi Habermehl", "Habermehl"),
        ("Elterngeldbescheid - Quirin Habermehl", "Quirin"),
        ("Lönespecifikation Ylvi Habermehl mars", "Ylvi"),
        ("Lönespecifikation Anna Lindqvist augusti", "Lindqvist"),
        ("1099-NEC Ylvi Habermehl", "Habermehl"),
        ("Form 1099 Quirin Habermehl", "Quirin"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for title in ("1099 form instructions", "Kindergeldbescheid Widerspruch Muster", "Lönespecifikation Mall Excel"):
        for out in _both(title):
            assert out == title, (title, out)


def test_file_label_tails_after_document_names():
    for title, raw in (
        ("Lohnzettel Ylvi Habermehl Q3", "Habermehl"),
        ("Arbeitsvertrag Ylvi Habermehl v2", "Ylvi"),
        ("Arbeitsvertrag Ylvi Habermehl final", "Habermehl"),
        ("Lebenslauf Quirin Habermehl englisch", "Quirin"),
        ("Lebenslauf Quirin Habermehl DE", "Habermehl"),
        ("CV Ylvi Habermehl EN", "Ylvi"),
        ("Resume Quirin Habermehl updated", "Habermehl"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for out in _both("Zeugnis Ylvi Habermehl Kopie"):
        assert out.endswith(" Kopie") and "Habermehl" not in out, out
    for title in ("Lebenslauf Vorlage Word final", "CV Template Modern EN", "Arbeitsvertrag Muster Teilzeit v2"):
        for out in _both(title):
            assert out == title, (title, out)


def test_hyphen_joined_file_names_and_leading_bewerbung():
    from server.contextual_redaction import Detector
    from server.presentation import _token

    detector = Detector(token=_token)
    assert detector.redact("Ylvi-Habermehl-Resume.pdf").split("-Resume")[0] == detector.redact("CV - Ylvi Habermehl").split(" - ")[1]
    for out in _both("Ylvi-Habermehl-Resume.pdf"):
        assert "Habermehl" not in out and out.endswith("-Resume.pdf"), out
    for out in _both("Bewerbung Quirin Habermehl - Anschreiben.docx"):
        assert out.startswith("Bewerbung PERSON_") and "Quirin" not in out, out
    for title in ("Senior-Developer-Resume.pdf", "Free-Resume-Template.docx"):
        for out in _both(title):
            assert out == title, (title, out)


def test_id_cards_card_sides_and_hyphenated_id_file_names():
    from server.contextual_redaction import Detector
    from server.presentation import _token

    detector = Detector(token=_token)
    spaced = detector.redact("CV - Ylvi Habermehl").split(" - ")[1]
    assert detector.redact("Reisepass-Ylvi-Habermehl.jpg") == f"Reisepass-{spaced}.jpg"
    for title, raw in (
        ("Ausweis Ylvi Habermehl Vorderseite", "Habermehl"),
        ("ID front Ylvi Habermehl", "Ylvi"),
        ("Krankenkassenkarte Quirin Habermehl", "Quirin"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for out in _both("Führerschein Quirin Habermehl Rückseite"):
        assert out.endswith(" Rückseite") and "Habermehl" not in out, out
    for title in ("Ausweis beantragen Bürgeramt", "Krankenkassenkarte verloren Ersatz", "ID card Template Design"):
        for out in _both(title):
            assert out == title, (title, out)


def test_civil_status_certificates_protect_the_person():
    for title, raw in (
        ("Scheidungsurkunde Ylvi Habermehl", "Habermehl"),
        ("Abstammungsurkunde Quirin Habermehl", "Quirin"),
        ("Taufschein Ylvi Habermehl", "Ylvi"),
        ("Personenstandsurkunde Ylvi Habermehl", "Habermehl"),
        ("Death certificate - Anna Lindqvist", "Lindqvist"),
        ("Divorce decree Quirin Habermehl", "Quirin"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for title in ("Abstammungsurkunde Standesamt Berlin", "Death certificate Template Word", "Taufschein Kopie Beantragen"):
        for out in _both(title):
            assert out == title, (title, out)


def test_organ_donor_cards_and_care_directives():
    for title, raw in (
        ("Organspendeausweis Quirin Habermehl", "Habermehl"),
        ("Living will - Quirin Habermehl", "Quirin"),
        ("Advance directive Ylvi Habermehl", "Ylvi"),
        ("Health care proxy Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for title in ("Organspendeausweis Bestellen Online", "Living will Template Free", "Advance directive Form California"):
        for out in _both(title):
            assert out == title, (title, out)


def test_hiring_checks_dismissal_tails_and_day_numbers():
    for title, raw in (
        ("Anställningsintervju Quirin Habermehl", "Habermehl"),
        ("Referenzcheck Ylvi Habermehl", "Ylvi"),
        ("Reference check - Anna Lindqvist", "Lindqvist"),
        ("Kündigung Quirin Habermehl fristlos", "Quirin"),
    ):
        for out in _both(title):
            assert raw not in _untokened(out), (title, out)
    for out in _both("Onboarding Ylvi Habermehl Tag 1"):
        assert out.endswith(" Tag 1") and "Habermehl" not in out, out
    for title in ("Kündigung Muster Vorlage fristlos", "Reference check Template Questions", "Tag der offenen Tür"):
        for out in _both(title):
            assert out == title, (title, out)


def test_installment_custody_and_medical_papers_protect_the_person():
    for title in (
        "Ratenzahlung Ylvi Habermehl",
        "Ratenzahlungsvereinbarung Quirin Habermehl",
        "Avbetalningsplan Anna Lindqvist",
        "Sorgerecht Ylvi Habermehl",
        "Umgangsrecht Quirin Habermehl",
        "Unterhaltsvereinbarung Ylvi Habermehl",
        "Vårdnadstvist Quirin Habermehl",
        "Child support order Ylvi Habermehl",
        "AU-Bescheinigung Ylvi Habermehl",
        "Überweisungsschein Quirin Habermehl",
        "Röntgenbild Ylvi Habermehl",
        "Journalkopia Quirin Habermehl",
        "Referral letter Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Lindqvist" not in out
    for title in ("Ratenzahlung Vorlage Word", "Ratenzahlungsvereinbarung Muster PDF", "Sorgerecht Reform Bundestag", "Unterhaltsberechnung Düsseldorfer Tabelle",
                  "Zahnarztrechnung Steuer Absetzen", "Arztbrief Knie Befund", "Referral letter Template Word"):
        for out in _both(title):
            assert out == title


def test_registry_fine_court_and_school_papers_protect_the_person():
    for title in (
        "Duldung Ylvi Habermehl",
        "Folkbokföringsbevis Quirin Habermehl",
        "Belastningsregisterutdrag Ylvi Habermehl",
        "Parkeringsbot Quirin Habermehl",
        "Ordningsbot Ylvi Habermehl",
        "Gerichtsurteil Quirin Habermehl",
        "Vollstreckungsbescheid Ylvi Habermehl",
        "Pfändungsbeschluss Quirin Habermehl",
        "Unfallanzeige Ylvi Habermehl",
        "Halbjahreszeugnis Quirin Habermehl",
        "Elternbrief Ylvi Habermehl",
        "Slutbetyg Quirin Habermehl",
        "Kita-Anmeldung Ylvi Habermehl",
        "Permission slip Quirin Habermehl",
        "Lehrvertrag Ylvi Habermehl",
        "Zwischenzeugnis Quirin Habermehl",
        "Wohnberechtigungsschein Ylvi Habermehl",
        "Eviction notice Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Gerichtsurteil Bundesgerichtshof Mietrecht",
        "Folkbokföring Skatteverket Blankett",
        "Parkeringsbot Stockholm Stad",
        "Vollstreckungsbescheid Widerspruch Frist",
        "Duldung Gesetz Änderung",
        "Elternbrief Klasse 3b",
        "Slutbetyg Gymnasiet Meritvärde",
        "Lehrvertrag Kaufmann Büromanagement",
        "Permission slip Field Trip",
        "Wohnberechtigungsschein Einkommensgrenze Nordrhein Westfalen",
        "Zwischenzeugnis Formulierungen Beispiel",
    ):
        for out in _both(title):
            assert out == title


def test_tax_returns_and_medical_assessments_protect_the_person():
    for title in (
        "Einkommensteuererklärung Ylvi Habermehl",
        "Erbschaftsteuererklärung Quirin Habermehl",
        "Ärztliches Gutachten Ylvi Habermehl",
        "Pflegegutachten Quirin Habermehl",
        "Konsiliarbericht Ylvi Habermehl",
        "Heilmittelverordnung Quirin Habermehl",
        "Psykologutlåtande Ylvi Habermehl",
        "Autism assessment Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Gutachten Sachverständiger Kfz",
        "Gutachten Statik Neubau",
        "Einkommensteuererklärung Anlage Kind",
        "Pflegegutachten Widerspruch Muster",
    ):
        for out in _both(title):
            assert out == title
    for out in _both("Ergotherapie Verordnung Ylvi Habermehl"):
        assert out.startswith("Ergotherapie Verordnung ") and "Habermehl" not in out


def test_condolences_name_changes_and_paternity_protect_the_person():
    for title in (
        "Dödsannons Ylvi Habermehl",
        "Kondolenz Quirin Habermehl",
        "Kondolenzschreiben Ylvi Habermehl",
        "Namnbyte Quirin Habermehl",
        "Faderskapsbekräftelse Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Dödsannons Mall Gratis",
        "Kondolenzkarte Text Beispiele",
        "Namnbyte Skatteverket Blankett",
        "Kondolenz Sprüche Kurz",
    ):
        for out in _both(title):
            assert out == title


def test_romance_language_civil_tax_and_medical_papers_protect_the_person():
    for title in (
        "Avis d'imposition Ylvi Habermehl",
        "Avis d’imposition Quirin Habermehl",
        "Acte de naissance Ylvi Habermehl",
        "Carte d'identité Quirin Habermehl",
        "Carta d'identità Ylvi Habermehl",
        "Certificado de nacimiento Quirin Habermehl",
        "Declaración de la renta Ylvi Habermehl",
        "Informe médico Quirin Habermehl",
        "Busta paga Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Acte de naissance Mairie Paris",
        "Declaración de la renta Agencia Tributaria",
        "Carte d'identité Préfecture Lyon",
        "Informe médico Modelo Word",
        "Busta paga Esempio PDF",
    ):
        for out in _both(title):
            assert out == title


def test_dutch_danish_and_norwegian_papers_protect_the_person():
    for title in (
        "Geboorteakte Ylvi Habermehl",
        "Uittreksel BRP Quirin Habermehl",
        "Belastingaangifte Ylvi Habermehl",
        "Huurcontract Quirin Habermehl",
        "Fødselsattest Ylvi Habermehl",
        "Skattemelding Quirin Habermehl",
        "Lejekontrakt Ylvi Habermehl",
        "Legeerklæring Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Belastingaangifte Belastingdienst Online",
        "Skattemelding Skatteetaten Frist",
        "Geboorteakte Gemeente Amsterdam",
        "Skatteopgørelse Skat Dk",
        "Huurcontract Model Gratis",
    ):
        for out in _both(title):
            assert out == title


def test_portuguese_polish_and_italian_papers_protect_the_person():
    for title in (
        "Certidão de nascimento Ylvi Habermehl",
        "Holerite Quirin Habermehl",
        "Atestado médico Ylvi Habermehl",
        "Akt urodzenia Quirin Habermehl",
        "Umowa o pracę Ylvi Habermehl",
        "Zwolnienie lekarskie Quirin Habermehl",
        "Certificato di nascita Ylvi Habermehl",
        "Dichiarazione dei redditi Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Umowa o pracę Wzór PDF",
        "Dichiarazione dei redditi Agenzia Entrate",
        "Zeznanie podatkowe Urząd Skarbowy",
        "Contrato de trabalho Modelo Simples",
        "Contratto di affitto Modello Word",
    ):
        for out in _both(title):
            assert out == title


def test_us_and_uk_identity_pay_and_benefit_papers_protect_the_person():
    for title in (
        "Social security card Ylvi Habermehl",
        "Marriage license Quirin Habermehl",
        "P60 Ylvi Habermehl",
        "P45 Quirin Habermehl",
        "Council tax bill Ylvi Habermehl",
        "DBS check Quirin Habermehl",
        "Immunization record Ylvi Habermehl",
        "Paystub Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "P60 Form Download",
        "Council tax bill Camden Council",
        "DBS check Update Service",
        "Marriage license Las Vegas",
        "Paystub Generator Free",
        "Pixel P60 Pro",
    ):
        for out in _both(title):
            assert out == title


def test_any_document_word_protects_names_in_joined_file_names():
    for title in (
        "Geboorteakte_Ylvi_Habermehl.pdf",
        "Ylvi_Habermehl_Geboorteakte.pdf",
        "Ratenzahlung-Quirin-Habermehl.pdf",
        "Arztbrief_Ylvi_Habermehl.pdf",
        "Paystub_Quirin_Habermehl_2026.pdf",
        "Mahnung-Ylvi-Habermehl.pdf",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and out.endswith(".pdf")
    for title in (
        "Arztbrief_Vorlage_Word.docx",
        "Steuerbescheid_Finanzamt_Berlin.pdf",
        "Kontoauszug_Deutsche_Bank_2026.pdf",
        "Gutachten_Statik_Neubau.pdf",
        "Rechnung_Amazon_Prime.pdf",
        "Booking-Confirmation-Hotel-Sacher.pdf",
    ):
        for out in _both(title):
            assert out == title


def test_addressed_and_bracketed_names_after_document_words():
    for title in (
        "Elternbrief an Ylvi Habermehl",
        "Kündigung an die Quirin Habermehl",
        "Gerichtsurteil (Ylvi Habermehl)",
        "Arbeitsvertrag (Quirin Habermehl) - signed",
        "Referral letter to Ylvi Habermehl",
        "Läkarintyg till Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Kündigung an Vermieter",
        "Kündigung an Deutsche Telekom",
        "Kündigung an Media Markt",
        "Mahnung-Media-Markt.pdf",
        "Kündigung (Vorlage Word)",
        "Steuerbescheid (Finanzamt Berlin)",
        "Offer letter to Acme Corp",
    ):
        for out in _both(title):
            assert out == title


def test_names_introduced_with_von_or_followed_by_a_recipient():
    for title in (
        "Arbeitsvertrag von Ylvi Habermehl",
        "Krankmeldung von Quirin Habermehl",
        "Läkarintyg från Ylvi Habermehl",
        "Kündigung von Quirin Habermehl an Vodafone",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for out in _both("Kündigung von Ylvi Habermehl an Vodafone"):
        assert out.endswith(" an Vodafone")
    for title in (
        "Kündigung von Vodafone",
        "Rechnung von Amazon",
        "Mahnung von Deutsche Bahn",
        "Kündigung von Vertrag Mobilfunk",
        "Kündigung Vertrag Ylvi an Vodafone",
        "Kontoauszug von Deutsche Bank",
    ):
        for out in _both(title):
            assert out == title


def test_shouted_titles_protect_the_name_after_a_document_word():
    for title in (
        "RATENZAHLUNG YLVI HABERMEHL",
        "ARBEITSVERTRAG QUIRIN HABERMEHL",
        "CV YLVI HABERMEHL",
    ):
        for out in _both(title):
            assert "HABERMEHL" not in out
    for title in (
        "MAHNUNG DEUTSCHE BAHN",
        "ARBEITSVERTRAG BERLIN MITTE",
        "STEUERBESCHEID FINANZAMT MÜNCHEN",
        "LEBENSLAUF MUSTER WORD",
        "CV SENIOR DEVELOPER",
        "KÜNDIGUNG FRISTLOS ZUM MONATSENDE",
    ):
        for out in _both(title):
            assert out == title


def test_visits_at_home_protect_the_person_visited():
    for title in (
        "Besuch bei Ylvi Habermehl",
        "Zu Besuch bei Quirin Habermehl",
        "Visite chez Ylvi Habermehl",
        "Visit with Quirin Habermehl",
        "Kaffee bei Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Besuch bei Oma",
        "Besuch bei Deutsche Bank Frankfurt",
        "Visit with Customer Success",
        "Kaffee bei Starbucks Hauptbahnhof",
        "Visite chez Renault Trucks",
    ):
        for out in _both(title):
            assert out == title


def test_childcare_and_school_papers_protect_the_child():
    for title in (
        "Abholvollmacht Ylvi Habermehl",
        "Betreuungsvertrag Quirin Habermehl",
        "Schulbescheinigung Ylvi Habermehl",
        "Schülerausweis Quirin Habermehl",
        "Fritidsplacering Ylvi Habermehl",
        "Pickup authorization Quirin Habermehl",
        "Student ID Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Abholvollmacht Vorlage Kita",
        "Betreuungsvertrag Kita Sonnenschein",
        "Schulbescheinigung Bafög Formblatt",
        "Barnomsorgsavgift Göteborgs Stad",
        "Student ID Card Template",
        "Student ID Number Lookup",
    ):
        for out in _both(title):
            assert out == title


def test_care_support_and_benefit_papers_protect_the_person():
    for title in (
        "Heimvertrag Ylvi Habermehl",
        "Pflegeheim Antrag Quirin Habermehl",
        "Biståndsbeslut Ylvi Habermehl",
        "Hemtjänst Quirin Habermehl",
        "LSS beslut Ylvi Habermehl",
        "Nursing home Quirin Habermehl",
        "Eingliederungshilfe Ylvi Habermehl",
        "Underhållsstöd Quirin Habermehl",
        "Sjukersättning Ylvi Habermehl",
        "Aktivitetsersättning Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Pflegeheim Haus Sonnenschein",
        "Nursing home Sunrise Senior Living",
        "Hemtjänst Stockholms Stad",
        "Rollstuhl Elektro Faltbar",
        "Pflegeheim Kosten Bayern",
        "Aktivitetsstöd Arbetsförmedlingen Utbetalning",
        "Underhållsstöd Försäkringskassan Blankett",
    ):
        for out in _both(title):
            assert out == title


def test_dog_tax_and_pet_words_before_names():
    for out in _both("Hundesteuer Quirin Habermehl"):
        assert "Habermehl" not in out
    for out in _both("Impfpass Hund Ylvi Habermehl"):
        assert out.startswith("Impfpass Hund ") and "Habermehl" not in out
    for title in ("Hundesteuer Stadt Köln", "Hundförsäkring Agria Folksam", "Impfpass Hund Kosten"):
        for out in _both(title):
            assert out == title


def test_motivation_and_recommendation_letters_protect_the_applicant():
    for title in (
        "Referensbrev Quirin Habermehl",
        "Motivationsschreiben Ylvi Habermehl",
        "Lettre de motivation Quirin Habermehl",
        "Carta de presentación Ylvi Habermehl",
        "Statement of purpose Quirin Habermehl",
        "Personal statement Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Motivationsschreiben Master Informatik",
        "Statement of purpose Computer Science",
        "Personal Statement Medicine Oxford",
        "Lettre de motivation Stage Marketing",
        "Carta de presentación Modelo Word",
    ):
        for out in _both(title):
            assert out == title


def test_residence_and_work_permits_protect_the_holder():
    for title in (
        "Titre de séjour Quirin Habermehl",
        "Permis de travail - Ylvi Habermehl.pdf",
        "Permesso di soggiorno Ylvi Habermehl.pdf",
        "Permiso de residencia Quirin Habermehl",
        "Karta pobytu Ylvi Habermehl",
        "Verblijfsvergunning Quirin Habermehl",
        "Werkvergunning_Ylvi_Habermehl.pdf",
        "Oppholdstillatelse Ylvi Habermehl",
        "Opholdstilladelse Quirin Habermehl",
        "Visumantrag Quirin Habermehl",
        "Fiktionsbescheinigung Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Titre de séjour renouvellement - Service Public",
        "Permesso di soggiorno Roma - Polizia di Stato",
        "Verblijfsvergunning IND - Rijksoverheid",
        "Visumantrag Deutschland Botschaft",
        "Fiktionsbescheinigung Berlin Ausländerbehörde",
        "Blue Card Europe Salary Threshold 2026",
    ):
        for out in _both(title):
            assert out == title


def test_sworn_statements_and_protection_orders_protect_the_person():
    for title in (
        "Gewaltschutzantrag Quirin Habermehl",
        "Näherungsverbot Ylvi Habermehl",
        "Dépôt de plainte Quirin Habermehl",
        "Politianmeldelse Quirin Habermehl",
        "Vittnesmål Ylvi Habermehl",
        "Förhörsprotokoll Quirin Habermehl",
        "Vernehmungsprotokoll Ylvi Habermehl",
        "Affidavit Ylvi Habermehl.docx",
        "Eidesstattliche Versicherung Quirin Habermehl",
        "Sworn statement Ylvi Habermehl",
        "Statutory declaration - Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Affidavit of Support Form I-864 - USCIS",
        "Eidesstattliche Versicherung Muster",
        "Statutory Declaration Form Australia",
        "Vittnesmål Rättegång Göteborg",
        "Förhörsprotokoll Polisen Malmö",
        "Affidavit Notary Public New York",
        "Denuncia Smarrimento Documenti Carabinieri",
    ):
        for out in _both(title):
            assert out == title


def test_bank_statements_and_debt_papers_protect_the_account_holder():
    for title in (
        "Borgensförbindelse Ylvi Habermehl",
        "Debt collection letter Ylvi Habermehl",
        "Skuldsanering Quirin Habermehl",
        "Bankruptcy filing Ylvi Habermehl",
        "Relevé de compte Quirin Habermehl",
        "Extracto bancario Ylvi Habermehl.pdf",
        "Estratto conto Quirin Habermehl",
        "Rekeningafschrift Ylvi Habermehl",
        "Kontoudskrift Quirin Habermehl",
        "Wyciąg bankowy Ylvi Habermehl",
        "Schuldnerberatung Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Estratto conto Intesa Sanpaolo",
        "Estratto conto Poste Italiane",
        "Relevé de compte Crédit Agricole",
        "Extracto bancario Banco Sabadell",
        "Relevé de compte Société Générale",
        "Schuldnerberatung Caritas München",
        "Skuldsanering Kronofogden ansökan",
        "Bankruptcy filing Southern District",
    ):
        for out in _both(title):
            assert out == title


def test_vehicle_papers_and_driving_licences_protect_the_holder():
    for title in (
        "Carte grise Quirin Habermehl.pdf",
        "Libretto di circolazione Ylvi Habermehl",
        "Kentekenbewijs Quirin Habermehl",
        "V5C Ylvi Habermehl",
        "Permis de conduire - Quirin Habermehl",
        "Patente di guida Ylvi Habermehl.jpg",
        "Rijbewijs Quirin Habermehl",
        "Kørekort Ylvi Habermehl",
        "Førerkort Quirin Habermehl",
        "Prawo jazdy Ylvi Habermehl",
        "Carta de condução Quirin Habermehl",
        "Carnet de conducir Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Carte grise ANTS démarche en ligne",
        "Patente di guida Rinnovo Motorizzazione Civile",
        "Kørekort Fornyelse Borger",
        "Carte grise Changement Adresse",
        "Permis de conduire Points Perdus",
        "Carnet de conducir DGT Cita Previa",
        "V5C Logbook DVLA",
        "Førerkort Statens Vegvesen",
    ):
        for out in _both(title):
            assert out == title


def test_health_and_vaccination_cards_protect_the_holder():
    for title in (
        "Carte vitale Quirin Habermehl.jpg",
        "Tessera sanitaria Ylvi Habermehl",
        "Tarjeta sanitaria Quirin Habermehl.pdf",
        "Sjukförsäkringskort Ylvi Habermehl",
        "Zorgpas Quirin Habermehl",
        "Sundhedskort Ylvi Habermehl",
        "Carnet de vacunación Quirin Habermehl",
        "Carnet de vaccination Ylvi Habermehl",
        "Libretto vaccinale Quirin Habermehl",
        "U-Heft Ylvi Habermehl",
        "Notfallausweis Quirin Habermehl",
        "Organspendeausweis Ylvi Habermehl",
        "Blutspendeausweis Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Carte vitale Perdue Commander Ameli",
        "Tarjeta sanitaria Europea Solicitar",
        "Zorgpas Aanvragen Zilveren Kruis",
        "Sundhedskort Bestil Nyt",
        "Carnet de vaccination Covid Imprimer",
        "Tarjeta sanitaria Comunidad Madrid",
        "Libretto vaccinale Regione Lombardia",
        "Organspendeausweis Bestellen Kostenlos",
    ):
        for out in _both(title):
            assert out == title


def test_school_and_university_records_protect_the_student():
    for title in (
        "Immatrikulationsbescheinigung Quirin Habermehl.pdf",
        "Studienbescheinigung Ylvi Habermehl",
        "Exmatrikulationsbescheinigung Quirin Habermehl",
        "Antagningsbesked Quirin Habermehl",
        "Betygsutdrag Ylvi Habermehl",
        "Relevé de notes Quirin Habermehl",
        "Bulletin scolaire Ylvi Habermehl",
        "Certificado de notas Quirin Habermehl",
        "Boletín de notas Ylvi Habermehl",
        "Cijferlijst Ylvi Habermehl",
        "Karakterutskrift Quirin Habermehl",
        "Świadectwo ukończenia Ylvi Habermehl",
        "Report card - Quirin Habermehl",
        "Meeting with Quirin Perdue",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Perdue" not in out
    for title in (
        "Immatrikulationsbescheinigung TU München",
        "Studienbescheinigung Uni Hamburg Download",
        "Relevé de notes Bac Pronote",
        "Bulletin scolaire Ecole Directe",
        "Certificado de notas Universidad Complutense",
        "Cijferlijst Havo Duo",
        "Relevé de notes Licence Université",
        "Bulletin scolaire Collège Trimestre",
        "Betygsutdrag Ladok Student",
        "Carte vitale Perdue Commander Ameli",
    ):
        for out in _both(title):
            assert out == title


def test_employment_papers_and_romance_months_protect_the_employee():
    for title in (
        "Lettre de licenciement Quirin Habermehl",
        "Carta de despido Ylvi Habermehl.pdf",
        "Lettera di licenziamento Quirin Habermehl",
        "Arbeidskontrakt Ylvi Habermehl",
        "Certificat de travail - Quirin Habermehl",
        "Attestation employeur Ylvi Habermehl",
        "Certificado de empresa Quirin Habermehl",
        "Werkgeversverklaring Ylvi Habermehl",
        "Arbeidsgiverattest Quirin Habermehl",
        "Solde de tout compte Ylvi Habermehl",
        "Fiche de paie Quirin Habermehl Juin",
        "Bulletin de salaire Ylvi Habermehl",
        "Nómina Ylvi Habermehl Octubre",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Lettre de licenciement Modèle Gratuit",
        "Lettera di licenziamento Giusta Causa",
        "Attestation employeur France Travail",
        "Werkgeversverklaring Hypotheek Formulier",
        "Bulletin de salaire Janvier Février",
        "Fiche de paie Décembre Treizième Mois",
        "Nómina Enero Febrero",
        "Busta paga Gennaio Febbraio",
    ):
        for out in _both(title):
            assert out == title


def test_rental_and_address_papers_protect_the_tenant():
    for title in (
        "Contrat de location Quirin Habermehl",
        "Quittance de loyer Ylvi Habermehl.pdf",
        "État des lieux Quirin Habermehl",
        "Contrato de alquiler Ylvi Habermehl",
        "Recibo de alquiler Quirin Habermehl",
        "Ricevuta affitto Ylvi Habermehl",
        "Huurovereenkomst Quirin Habermehl",
        "Mietbescheinigung Ylvi Habermehl",
        "Dossier de location Quirin Habermehl",
        "Attestation d'hébergement Ylvi Habermehl",
        "Justificatif de domicile Quirin Habermehl",
        "Certificato di residenza Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Contrat de location Meublé Modèle",
        "État des lieux Entrée Sortie",
        "Ricevuta affitto Fac Simile",
        "Dossier de location Pièces Justificatives",
        "Certificato di residenza Comune Roma",
        "État des lieux Appartement Paris",
        "Contrato de alquiler Habitación Madrid",
        "Huurovereenkomst Woning Amsterdam",
        "Mietbescheinigung Jobcenter Vordruck",
    ):
        for out in _both(title):
            assert out == title


def test_passports_and_id_number_papers_protect_the_holder():
    for title in (
        "Passeport Quirin Habermehl",
        "Pasaporte Ylvi Habermehl.pdf",
        "Passaporto Quirin Habermehl",
        "Paspoort Ylvi Habermehl",
        "Paszport Quirin Habermehl",
        "Identiteitskaart Ylvi Habermehl",
        "Henkilökortti Quirin Habermehl",
        "Ajokortti Ylvi Habermehl",
        "Documento de identidad Quirin Habermehl",
        "Tarjeta de residencia Ylvi Habermehl",
        "Codice fiscale Quirin Habermehl",
        "Burgerservicenummer Ylvi Habermehl",
        "Fødselsnummer Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Passeport Renouvellement Délai",
        "Pasaporte Cita Previa Policía",
        "Passaporto Rinnovo Questura Milano",
        "Paspoort Aanvragen Gemeente Utrecht",
        "Henkilökortti Hakemus Poliisi",
        "Burgerservicenummer Opvragen Digid",
        "Codice fiscale Calcolo Online",
        "Passaporto Smarrito Denuncia",
        "Paspoort Verlopen Buitenland",
    ):
        for out in _both(title):
            assert out == title


def test_sick_notes_and_medical_records_protect_the_patient():
    for title in (
        "Arrêt de travail Quirin Habermehl",
        "Parte de baja Quirin Habermehl",
        "Certificato di malattia Ylvi Habermehl",
        "Lettre de liaison Quirin Habermehl",
        "Carnet de santé Ylvi Habermehl",
        "Dossier médical Quirin Habermehl",
        "Historia clínica Ylvi Habermehl",
        "Cartella clinica Quirin Habermehl",
        "Informe de alta Quirin Habermehl",
        "Lettera di dimissione Ylvi Habermehl",
        "Patiëntendossier Quirin Habermehl",
        "Epikrise Ylvi Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Arrêt de travail Ameli Déclaration",
        "Baja médica Seguridad Social Duración",
        "Certificato di malattia Inps Telematico",
        "Carnet de santé Numérique Enfant",
        "Cartella clinica Ospedale Niguarda",
        "Historia clínica Hospital Clínic Barcelona",
        "Dossier médical Hôpital Lyon",
        "Epikrise Sykehus Helsenorge",
        "Cartella clinica Richiesta Copia",
    ):
        for out in _both(title):
            assert out == title


def test_pension_and_benefit_statements_protect_the_person():
    for title in (
        "Relevé de carrière Quirin Habermehl",
        "Informe de vida laboral Ylvi Habermehl.pdf",
        "Vida laboral Quirin Habermehl",
        "Estratto conto contributivo Ylvi Habermehl",
        "Pensioenoverzicht Quirin Habermehl",
        "Pensionsmeddelelse Ylvi Habermehl",
        "Certificat de scolarité Quirin Habermehl",
        "Attestation CAF Ylvi Habermehl",
        "Attestation de droits Quirin Habermehl",
        "Certificado de prestaciones Ylvi Habermehl",
        "Attestazione ISEE Quirin Habermehl",
        "Kindergeldbescheid Ylvi Habermehl",
        "Elterngeldbescheid Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Relevé de carrière Info Retraite",
        "Vida laboral Seguridad Social Descargar",
        "Estratto conto contributivo Inps Online",
        "Pensioenoverzicht Mijnpensioenoverzicht Inloggen",
        "Attestation CAF Prime Activité",
        "Attestazione ISEE Precompilata Caf",
        "Kindergeldbescheid Familienkasse Widerspruch",
        "Elterngeldbescheid Elterngeldstelle Bayern",
        "Certificat de scolarité Université Lyon",
    ):
        for out in _both(title):
            assert out == title


def test_name_in_last_segment_after_a_document_word():
    for title in (
        "Lohnabrechnung - Acme GmbH - Quirin Habermehl",
        "Payslip | Acme Ltd | Ylvi Habermehl",
        "Arbeitsvertrag – Siemens AG – Quirin Habermehl.pdf",
        "Mietvertrag - Wohnung Berlin - Ylvi Habermehl",
        "Lebenslauf - Senior Engineer - Quirin Habermehl",
        "Krankmeldung | Schule | Ylvi Habermehl",
        "CV - Data Scientist - Quirin Habermehl.pdf",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Boarding Pass - Lufthansa - Frankfurt Berlin",
        "Lebenslauf - Senior Engineer - Google Docs",
        "Arbeitsvertrag – Siemens AG – Muster Vorlage",
        "Contract - Acme Corp - Master Services Agreement",
        "Offer - Black Friday - Amazon",
        "Zeugnis - Klasse Zehn - Gymnasium",
        "Passport - Renewal Form - Gov Uk",
        "Resume - Senior Developer - New York",
        "Offer Letter - Software Engineer - Acme",
    ):
        assert redact_contextually(title) == title


def test_dates_and_versions_between_document_word_and_name():
    for title in (
        "Lohnabrechnung Dezember 2025 Quirin Habermehl",
        "Lohnabrechnung 12/2025 - Quirin Habermehl",
        "Lebenslauf v2 Quirin Habermehl",
        "Lohnabrechnung #4 Ylvi Habermehl",
        "Fiche de paie Mars 2026 Quirin Habermehl",
        "Lohnabrechnung März Ylvi Habermehl",
        "Lebenslauf_2025_Quirin_Habermehl.pdf",
        "CV-2025-Ylvi-Habermehl.pdf",
        "Lohnabrechnung_2025_12_Quirin_Habermehl.pdf",
        "Lebenslauf_v2_Ylvi_Habermehl.docx",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Lohnabrechnung Dezember 2025",
        "Lebenslauf v2 Final Version",
        "Lohnabrechnung #4 Steuerklasse Drei",
        "Lohnabrechnung März Weihnachtsgeld Berechnen",
        "Lebenslauf 2025 Muster Vorlage",
        "Lebenslauf_2025_Muster_Vorlage.pdf",
        "CV-2025-Final-Version.pdf",
    ):
        for out in _both(title):
            assert out == title


def test_name_in_first_segment_before_a_personal_document_word():
    for title in (
        "Quirin Habermehl - Acme GmbH - Lohnabrechnung",
        "Ylvi Habermehl | Senior Engineer | Lebenslauf.pdf",
        "Quirin Habermehl – Siemens AG – Arbeitsvertrag",
        "Ylvi Habermehl - Software Engineer - Resume",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Senior Engineer - Acme GmbH - Lebenslauf",
        "Google Docs - Templates - Resume",
        "Human Resources - Forms - Payslip",
        "Website Redesign - Acme - Contract",
        "Kitchen Renovation - Builder - Contract",
        "Muster Vorlage - Kostenlos - Lebenslauf",
        "Data Science - Berlin - CV",
        "Microsoft Word - Templates - Cover Letter",
    ):
        assert redact_contextually(title) == title


def test_of_and_initials_after_document_words_protect_the_person():
    for title in (
        "CV of Quirin Habermehl",
        "Lebenslauf Q. Habermehl",
        "Payslip Y. Habermehl.pdf",
    ):
        for out in _both(title):
            assert "Habermehl" not in out
    for title in (
        "Contract of Employment Acme",
        "Certificate of Employment Template",
        "Proof of Address Utility Bill",
        "Letter of Recommendation Sample",
        "Power of Attorney Form",
        "CV of the Year Award",
        "Lebenslauf A. Muster",
        "Mietvertrag S. Berlin",
        "Arbeitsvertrag Anlage A.",
    ):
        for out in _both(title):
            assert out == title


def test_shouted_surnames_and_particles_after_document_words():
    for title in (
        "Lebenslauf Quirin HABERMEHL",
        "Lebenslauf Quirin von Habermehl",
        "Arbeitsvertrag Ylvi de la Habermehl",
        "CV Quirin van der Habermehl.pdf",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "HABERMEHL" not in out
    for out in _both("Lebenslauf Quirin SCHMIDT"):
        assert "SCHMIDT" not in out
    for title in (
        "Lebenslauf Berlin GMBH",
        "Lohnabrechnung Acme GMBH",
        "Lebenslauf Muster PDF",
        "Mietvertrag Haus von Privat",
        "Arbeitsvertrag Bank of America",
        "Lebenslauf Universität zu Köln",
        "Mietvertrag Haus de la Paz",
        "Arbeitsvertrag Teilzeit NRW",
        "Lebenslauf Vorlage WORD",
    ):
        for out in _both(title):
            assert out == title


def test_with_brackets_and_surname_first_after_document_words():
    for title, name in [
        ("Mietvertrag mit Quirin Habermehl", "Habermehl"),
        ("Contract with Quirin Habermehl.pdf", "Habermehl"),
        ("Lettre de motivation avec Quirin Habermehl", "Habermehl"),
        ("Lebenslauf [Quirin Habermehl]", "Habermehl"),
        ("Lebenslauf Schmidt, Quirin", "Quirin"),
    ]:
        local, hosted = _both(title)
        assert name not in local and name not in hosted, title
    for title in ["Mietvertrag mit Garage", "Arbeitsvertrag mit Probezeit", "Kaufvertrag mit Rücktrittsrecht",
                  "Lebenslauf [Entwurf]", "Mietvertrag Berlin, Mitte", "Mietvertrag Hamburg, Altona"]:
        assert redact_contextually(title) == title, title


def test_apostrophe_and_mac_surnames_after_document_words():
    for title, name in [
        ("Lebenslauf Quirin O'Brien", "Brien"),
        ("Payslip - Ylvi D’Angelo.pdf", "Angelo"),
        ("Contract Quirin McHabermehl", "Habermehl"),
        ("Lebenslauf Quirin MacHabermehl", "Habermehl"),
        ("Quirin O'Habermehl - CV", "Habermehl"),
    ]:
        local, hosted = _both(title)
        assert name not in local and name not in hosted, title
    for title in ["Bewerbung MacBook Pro", "Bewerbung McKinsey Berlin", "Rechnung McAfee Total"]:
        assert redact_contextually(title) == title, title


def test_forms_of_address_stay_outside_the_person_token():
    plain = redact_contextually("Arbeitszeugnis Quirin Habermehl")
    assert "Habermehl" not in plain
    token = plain.split()[-1]
    for label in ["Herr", "Herrn", "Sohn", "Mr"]:
        assert redact_contextually(f"Arbeitszeugnis {label} Quirin Habermehl") == f"Arbeitszeugnis {label} {token}", label


def test_file_names_with_shouted_surnames_particles_and_prefixes():
    for title in ["Lebenslauf_Quirin_HABERMEHL.pdf", "HABERMEHL_Quirin_CV.pdf", "Lebenslauf_Quirin_von_Habermehl.pdf",
                  "Payslip_March_Quirin_Habermehl.pdf", "CV_Quirin_O'Habermehl.pdf"]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "HABERMEHL" not in local, title
        assert "Habermehl" not in hosted and "HABERMEHL" not in hosted, title
    # The shouted file name and the spaced title name the same person.
    assert redact_contextually("Lebenslauf_Quirin_HABERMEHL.pdf").split("_", 1)[1][:-4] \
        == redact_contextually("Lebenslauf Quirin Habermehl").split(" ", 1)[1]
    for title in ["Arbeitsvertrag_Teilzeit_NRW.pdf", "Lohnabrechnung_Acme_GMBH.pdf", "Zeugnis_Klasse_IGS.pdf",
                  "Mietvertrag_Wohnung_von_Vermieter.pdf", "Lebenslauf_Universität_zu_Köln.pdf"]:
        assert redact_contextually(title) == title, title


def test_job_application_subjects_protect_the_candidate():
    for title in [
        "AW: Bewerbung als Softwareentwickler – Quirin Habermehl",
        "Re: Application for Senior Engineer - Quirin Habermehl",
        "Fwd: Bewerbung Quirin Habermehl",
        "Bewerbung als Entwickler (Quirin Habermehl)",
        "Candidature spontanée - Quirin Habermehl",
        "Initiativbewerbung von Quirin Habermehl",
        "Bewerbung um ein Praktikum - Quirin Habermehl",
        "Job application Quirin Habermehl - Backend Developer",
        "Application Support - Anna Lindqvist",
    ]:
        local, hosted = _both(title)
        for name in ("Habermehl", "Lindqvist"):
            assert name not in local and name not in hosted, title
    for title in ["Application Load Balancer - AWS Console", "Application Express - Oracle Apex",
                  "Application Development Manager - Seattle Washington", "Bewerbung Software Engineer",
                  "Bewerbung Tipps - Karrierebibel", "Candidature Master Informatique - Sorbonne",
                  "Job application Backend Developer - Berlin", "Bewerbung Lehrer Baden Württemberg",
                  "Application for Planning Permission - Camden Council", "Bewerbung Muster - Vorlage Download"]:
        assert redact_contextually(title) == title, title


def test_interview_stages_candidate_words_and_more_ats_apps_protect_the_candidate():
    for title in [
        "Technical interview - Quirin Habermehl (Backend)",
        "Phone screen with Quirin Habermehl",
        "Second interview Quirin Habermehl",
        "Kandidat Quirin Habermehl",
        "Feedback zu Quirin Habermehl",
        "Quirin Habermehl - Personio",
        "Quirin Habermehl - SmartRecruiters",
    ]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["Technical Interview Preparation Guide", "Phone Screen Questions - Glassdoor",
                  "Feedback on Design Review", "Feedback zu Projekt Alpha", "Kandidat Liste",
                  "Zeugnis zu Händen Personalabteilung", "Payroll - Personio", "Absence Calendar - Personio",
                  "Lebenslauf on Google Drive", "Contract on Hold"]:
        assert redact_contextually(title) == title, title


def test_full_name_paired_with_a_given_name_protects_both():
    for title in ["Quirin Habermehl <> Anna", "Anna <> Quirin Habermehl"]:
        out = redact_contextually(title)
        assert "Habermehl" not in out and "Anna" not in out, out
    for title in ["Acme Corp <> Anna", "Design System <> Erik", "Sales Team <> Marketing", "Quirin Habermehl <> Acme"]:
        assert redact_contextually(title) == title, title


def test_romance_and_polish_interviews_and_reviews_protect_the_person():
    for title in [
        "Valutazione delle prestazioni Quirin Habermehl",
        "Colloquio di lavoro Quirin Habermehl",
        "Lettera di referenze Quirin Habermehl",
        "Entrevista de trabajo - Quirin Habermehl",
        "Avaliação de desempenho - Quirin Habermehl",
        "Carta de demissão Quirin Habermehl",
        "Rozmowa kwalifikacyjna Quirin Habermehl",
        "Świadectwo pracy Quirin Habermehl",
        "Wypowiedzenie umowy Quirin Habermehl",
        "Entretien d'embauche - Quirin Habermehl",
        "Sollicitatiegesprek Quirin Habermehl",
    ]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["Colloquio di lavoro consigli", "Entrevista de trabajo preguntas frecuentes",
                  "Rozmowa kwalifikacyjna pytania", "Wypowiedzenie umowy wzór", "Carta de demissão Modelo Pronto",
                  "Entretien d'embauche Questions Fréquentes", "Colloquio di lavoro Milano"]:
        assert redact_contextually(title) == title, title


def test_nordic_czech_turkish_and_hungarian_cvs_and_interviews_protect_the_person():
    for title in [
        "Jobintervju Quirin Habermehl", "Jobsamtale - Quirin Habermehl", "Työhaastattelu Quirin Habermehl",
        "Pracovní smlouva Quirin Habermehl", "Výpověď Quirin Habermehl", "İş sözleşmesi Quirin Habermehl",
        "Özgeçmiş Quirin Habermehl", "Životopis Quirin Habermehl", "Ansiluettelo Quirin Habermehl",
        "Currículo Quirin Habermehl", "Curriculum Quirin Habermehl", "Életrajz Quirin Habermehl",
    ]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["Curriculum Design Guide", "Curriculum Planning Template", "Currículo Lattes",
                  "Curriculum Vitae Template Word", "Životopis Vzor", "Özgeçmiş Örnekleri", "Jobintervju Tips",
                  "Curriculum Mathematics Grade Five", "Curriculum Framework - Ontario"]:
        assert redact_contextually(title) == title, title


def test_more_payslip_words_protect_the_employee():
    for title in ["Výplatní páska Quirin Habermehl", "Bordro - Quirin Habermehl", "Lønnslipp Quirin Habermehl",
                  "Pasek wypłaty Quirin Habermehl", "Cedolino Quirin Habermehl", "Fizetési jegyzék Quirin Habermehl",
                  "Jaaropgaaf Quirin Habermehl"]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["Cedolino Paga Online", "Bordro Hesaplama Nasıl", "Jaaropgaaf Opvragen Online",
                  "Lønnslipp Forklaring", "Cedolino Inps Noipa"]:
        assert redact_contextually(title) == title, title


def test_central_european_and_turkish_medical_papers_protect_the_patient():
    for title in ["Neschopenka Quirin Habermehl", "Lékařská zpráva Quirin Habermehl", "Sağlık raporu Quirin Habermehl",
                  "İstirahat raporu - Quirin Habermehl", "Orvosi igazolás Quirin Habermehl", "Wyniki badań Quirin Habermehl",
                  "Výsledky krve Quirin Habermehl", "Tahlil sonuçları Quirin Habermehl", "Recepta Quirin Habermehl",
                  "Skierowanie Quirin Habermehl"]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["L4 Load Balancer", "L4 Switch Cisco", "E-recepta Online Sprawdzenie", "Skierowanie Do Sanatorium",
                  "Sağlık Raporu Nasıl Alınır", "Wyniki Badań Online Diagnostyka", "Neschopenka Online Formulář"]:
        assert redact_contextually(title) == title, title


def test_central_european_and_turkish_id_bank_and_court_papers_protect_the_person():
    for title in ["Občanský průkaz Quirin Habermehl", "Cestovní pas Quirin Habermehl", "Kimlik kartı Quirin Habermehl",
                  "Nüfus cüzdanı Quirin Habermehl", "Pasaport - Quirin Habermehl", "Ehliyet Quirin Habermehl",
                  "Személyi igazolvány Quirin Habermehl", "Útlevél Quirin Habermehl", "Rodný list Quirin Habermehl",
                  "Doğum belgesi Quirin Habermehl", "Wyciąg z konta Quirin Habermehl", "Výpis z účtu Quirin Habermehl",
                  "Hesap özeti Quirin Habermehl", "Bankszámlakivonat Quirin Habermehl", "Pozew Quirin Habermehl",
                  "Žaloba Quirin Habermehl", "Dava dilekçesi Quirin Habermehl"]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["Pasaport Başvurusu Randevu", "Ehliyet Sınavı Sonuçları", "Občanský průkaz Žádost Online",
                  "Útlevél Igénylés Budapest", "Jogosítvány Hosszabbítás Ára", "Pozew Rozwodowy Wzór",
                  "Hesap Özeti Ziraat Bankası", "Žaloba Vzor Soud", "Kimlik Kartı Yenileme Ücreti"]:
        assert redact_contextually(title) == title, title


def test_central_european_and_turkish_rental_tax_and_school_papers_protect_the_person():
    for title in ["Nájemní smlouva Quirin Habermehl", "Kira sözleşmesi Quirin Habermehl", "Bérleti szerződés Quirin Habermehl",
                  "PIT-37 Quirin Habermehl", "Daňové přiznání Quirin Habermehl", "Vergi beyannamesi Quirin Habermehl",
                  "Adóbevallás Quirin Habermehl", "Vysvědčení Quirin Habermehl", "Karne Quirin Habermehl",
                  "Bizonyítvány Quirin Habermehl", "Dyplom Quirin Habermehl", "Öğrenci belgesi Quirin Habermehl",
                  "Legitymacja studencka Quirin Habermehl", "Zaświadczenie o zatrudnieniu Quirin Habermehl",
                  "Potvrzení o zaměstnání Quirin Habermehl", "Çalışma belgesi Quirin Habermehl"]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["PIT-37 Formularz Online", "Kira Sözleşmesi Örneği Word", "Kira Sözleşmesi", "Karne Notları Sorgulama",
                  "Transkript Video Youtube", "Daňové Přiznání Formulář Online", "Transkript Generator Free"]:
        assert redact_contextually(title) == title, title
    assert "Lindqvist" not in redact_contextually("Meeting with Kira Lindqvist")


def test_places_named_after_people_and_foreign_nouns_after_given_names_stay_readable():
    for title in ["Sophie Scholl Gymnasium", "Erik Johansson Gatan 5", "Anna Lindqvist Straße", "Marie Curie Fellowship",
                  "Anna Lindqvist Hotel", "Kira Artış Oranı", "Ada Turu Fiyatları", "Deniz Manzaralı Otel",
                  "Erik Kompott Rezept", "Viola Konzert Programm", "Pia Mater Anatomy", "Sofia Airport Arrivals"]:
        assert redact_contextually(title) == title, title
    for title in ["Meeting with Anna Lindqvist", "Anna Lindqvist", "Erik Johansson called",
                  "Lunch with Anna Lindqvist at Hotel Adlon"]:
        out = redact_contextually(title)
        assert "Lindqvist" not in out and "Johansson" not in out, out


def test_channel_and_award_headings_after_given_names_stay_readable():
    for title in ["Linus Tech Tips", "Oscar Nominations List", "Felix Gaming Channel"]:
        assert redact_contextually(title) == title, title
    for title in ["Call with Felix Lindqvist", "Oscar Lindqvist"]:
        assert "Lindqvist" not in redact_contextually(title), title


def test_turkish_hungarian_and_finnish_meetings_protect_the_person():
    for title in ["Toplantı - Quirin Habermehl", "Quirin Habermehl ile toplantı", "Görüşme Quirin Habermehl",
                  "Megbeszélés Quirin Habermehl", "Találkozó Quirin Habermehl", "Tapaaminen Quirin Habermehl",
                  "Palaveri Quirin Habermehl"]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["Toplantı Notları", "Megbeszélés Jegyzőkönyv", "Palaveri Muistio", "Toplantı Gündem Özet",
                  "Satış Ekibi ile toplantı", "Pazarlama Departmanı ile görüşme", "Találkozó Budapest Központ",
                  "Tapaaminen Helsinki Toimisto"]:
        assert redact_contextually(title) == title, title


def test_turkish_hungarian_polish_and_czech_salutations_protect_the_person():
    for title in ["Sayın Quirin Habermehl", "Kedves Quirin Habermehl", "Tisztelt Habermehl Quirin", "Szia Quirin Habermehl",
                  "Szanowny Panie Quirin Habermehl", "Szanowna Pani Ylvi Habermehl", "Vážený pane Habermehl",
                  "Dobrý den Quirin Habermehl", "Quirin Habermehl Bey"]:
        local, hosted = _both(title)
        assert "Habermehl" not in local and "Habermehl" not in hosted, title
    for title in ["Quirin Bey", "Ylvi Hanım"]:
        assert redact_contextually(title).startswith("PERSON_"), title
    for title in ["Merhaba Dünya", "Kedves Ügyfelünk", "Tisztelt Ügyfelünk", "Tisztelt Hölgyem Uram", "Sayın Yetkili",
                  "Sayın Müşterimiz", "Dobrý den Všem", "Szanowni Państwo", "Pani Domu Magazyn", "Pan Seared Salmon",
                  "Kahve Bey Menü", "Müdür Bey", "Komşu Hanım"]:
        assert redact_contextually(title) == title, title


def test_non_latin_personal_papers_and_ukrainian_meetings():
    for title, name in [
        ("Резюме Иван Петров", "Иван Петров"),
        ("Трудовой договор - Иван Петров", "Иван Петров"),
        ("Зустріч з Оленою Коваленко", "Оленою Коваленко"),
        ("Βιογραφικό Γιώργος Παπαδόπουλος", "Γιώργος Παπαδόπουλος"),
        ("سيرة ذاتية محمد أحمد", "محمد أحمد"),
        ("קורות חיים דוד כהן", "דוד כהן"),
    ]:
        out = redact_contextually(title)
        assert name not in out, (title, out)
        assert "PERSON_" in out, (title, out)
    for title in ("Паспорт Услуги", "Справка Об Отсутствии Судимости", "Резюме фильма", "Справка для визы"):
        assert redact_contextually(title) == title


def test_research_fitness_and_payment_profiles_protect_unlisted_names():
    for title in (
        "Quirin Habermehl | ResearchGate",
        "Quirin Habermehl (0000-0002-1825-0097) - ORCID",
        "Quirin Habermehl | Strava",
        "Quirin Habermehl | Garmin Connect",
        "Quirin Habermehl - Xing",
        "Quirin Habermehl - PayPal",
        "Quirin Habermehl | Venmo",
        "Revolut - Quirin Habermehl",
        "Splitwise - Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in (
        "Quantum Computing | ResearchGate",
        "Zwift Racing | Strava",
        "Gravel Rides | Strava",
        "Morning Ride | Strava",
        "Attention Mechanisms - Google Scholar",
        "Sleep Score | Garmin Connect",
        "Habermehl Lab | ResearchGate",
        "Summary - PayPal",
        "Ski Trip | Splitwise",
        "Crypto Prices - Revolut",
        "Monthly Statement - Revolut",
    ):
        assert redact_contextually(title) == title


def test_bluesky_mastodon_profiles_and_payment_verbs():
    for title in (
        "Quirin Habermehl (@quirinh.bsky.social) — Bluesky",
        "Quirin Habermehl (@quirinh@mastodon.social) - Mastodon",
        "Paid Quirin Habermehl - Venmo",
        "Send money to Quirin Habermehl | PayPal",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in ("Pay Bills - PayPal", "Paid Invoices - PayPal", "Bluesky Social (@bsky.app) — Bluesky"):
        assert redact_contextually(title) == title


def test_airline_traveller_names_and_ticket_titles():
    for title, words in (
        ("Boarding Pass - HABERMEHL/QUIRIN MR", ("HABERMEHL", "QUIRIN")),
        ("E-Ticket HABERMEHL/QUIRIN", ("HABERMEHL", "QUIRIN")),
        ("Boarding pass LI/WEI MR", ("LI/WEI",)),
        ("Flight ticket for Quirin Habermehl", ("Quirin", "Habermehl")),
    ):
        for out in _both(title):
            assert not any(w in out for w in words), (title, out)
    for title in ("Tickets for Hamilton", "Booking API GET/POST", "CI/CD DR plan", "AC/DC MR", "Booking form DNI/NIE field",
                  "Export ticket changes. No REST/MCP schema",
                  "Flight ECONOMY/BUSINESS upgrade", "TCP/IP basics"):
        assert redact_contextually(title) == title


def test_ride_delivery_and_stay_apps_protect_drivers_couriers_and_hosts():
    for title in (
        "Your trip with Quirin - Uber",
        "Ride with Quirin Habermehl - Bolt",
        "Fahrt mit Quirin - FREE NOW",
        "Quirin is on the way - Wolt",
        "Your courier Quirin is arriving",
        "Quirin is your driver",
        "Your Dasher Quirin - DoorDash",
        "Ihr Fahrer Quirin - Uber",
        "Your host Quirin - Airbnb",
        "Message from Quirin - Airbnb",
    ):
        for out in _both(title):
            assert "Quirin" not in out, (title, out)
    for title in (
        "Your trip with Uber", "Trip with Friends - Uber", "Ride with GPS", "Your order is on the way",
        "Your Driver License", "Your Host Dashboard", "Summer is arriving", "Message from Airbnb - Airbnb",
        "Ihr Fahrer Handbuch", "Your Dasher Rewards", "Your host Berlin Apartments",
    ):
        assert redact_contextually(title) == title


def test_care_and_legal_professionals_named_by_full_name():
    for title, name in (
        ("Therapeutin Anna Lindqvist", "Lindqvist"),
        ("Rechtsanwalt Erik Johansson - Termin", "Johansson"),
        ("Steuerberaterin Kira Schmidt", "Schmidt"),
        ("Advokat Felix Bauer", "Bauer"),
        ("Psykolog Anna Lindqvist", "Lindqvist"),
    ):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in (
        "Therapeut Finden Berlin", "Tierarzt Notdienst Hamburg", "Zahnarzt Angst Behandlung",
        "Rechtsanwalt Berlin Mitte", "Mediator Pattern Explained", "Revisor Lön Statistik",
        "Steuerberater Kosten Tabelle",
    ):
        assert redact_contextually(title) == title


def test_obituaries_memorial_pages_and_life_dates():
    for title in (
        "In Memoriam Quirin Habermehl",
        "Nachruf auf Quirin Habermehl",
        "Celebration of Life - Quirin Habermehl",
        "Gedenkseite Quirin Habermehl",
        "Quirin Habermehl (1950-2026) - Obituary",
        "Quirin Habermehl † 2026",
        "Quirin Habermehl *1950 †2026",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    out = redact_contextually("Anna Lindqvist (1950–2026)")
    assert "Lindqvist" not in out and "(1950–2026)" in out
    for title in (
        "Weimar Republic (1918-1933)", "Cold War (1947-1991)", "Annual Report (2019-2023)",
        "Bauhaus Movement (1919-1933)", "Antrag auf Elterngeld Plus", "Arbeitsvertrag auf Probe Zeit",
    ):
        assert redact_contextually(title) == title


def test_people_search_and_contact_database_pages():
    for title in (
        "Quirin Habermehl - Spokeo",
        "Quirin Habermehl - Hitta.se",
        "Quirin Habermehl - Ratsit",
        "Quirin Habermehl - Crunchbase Person Profile",
        "Quirin Habermehl - Apollo",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    out = redact_contextually("Quirin Habermehl, Berlin - Telefonbuch")
    assert "Habermehl" not in out and ", Berlin - Telefonbuch" in out
    for title in (
        "Pizza Berlin - Das Örtliche", "Restaurang Stockholm - Eniro", "Search Results - Spokeo",
        "Pricing - Apollo", "Sales Intelligence - ZoomInfo", "Acme GmbH - Crunchbase Company Profile",
    ):
        assert redact_contextually(title) == title


def test_more_school_and_childcare_apps_protect_the_pupil():
    for title in (
        "Quirin Habermehl | ClassDojo",
        "Quirin Habermehl - PowerSchool",
        "Quirin Habermehl - Seesaw",
        "Quirin Habermehl - Kita-Info-App",
        "Quirin Habermehl - Librus",
        "Quirin Habermehl - itslearning",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in ("Grades - PowerSchool", "Class Story - ClassDojo", "Activities - Seesaw",
                  "Plan lekcji - Librus", "Seesaw Learning Platform"):
        assert redact_contextually(title) == title


@pytest.mark.parametrize("label", [
    "Cliente:", "Paciente:", "Paziente:", "Inquilino:", "Locataire :", "Destinataire :", "Expéditeur :",
    "Assicurato:", "Klant:", "Huurder:", "Pacjent:", "Najemca:", "Müşteri:", "Hasta:", "Öğrenci:",
])
def test_romance_dutch_polish_and_turkish_person_labels(label):
    for out in _both(f"{label} Quirin Habermehl"):
        assert "Quirin" not in out and "Habermehl" not in out, (label, out)


def test_romance_person_labels_leave_companies_and_departments_readable():
    for title in ("Cliente: Acme S.L.", "Destinatario: Departamento de Ventas", "Hasta: Mañana",
                  "Klant: Bol.com", "Cliente: Banco Santander"):
        assert redact_contextually(title) == title


@pytest.mark.parametrize("label", [
    "Kime:", "Kimden:", "Od:", "Do:", "Feladó:", "Címzett:", "Lähettäjä:", "Vastaanottaja:", "Ontvanger:",
])
def test_mail_header_labels_in_more_languages(label):
    for out in _both(f"{label} Quirin Habermehl"):
        assert "Quirin" not in out and "Habermehl" not in out, (label, out)


def test_mail_header_labels_leave_todo_titles_readable():
    for title in ("To Do: Finish Slides", "Things To Do: Berlin Edition", "Do: Write Report",
                  "Od: Poniedziałku Do Piątku"):
        assert redact_contextually(title) == title


def test_booking_pages_and_call_scheduling_titles():
    for title in (
        "Quirin Habermehl - 30 min | Calendly",
        "Quirin Habermehl | Cal.com",
        "Quirin Habermehl - SavvyCal",
        "Termin buchen bei Quirin Habermehl",
        "Schedule time with Quirin Habermehl",
        "Office Hours with Quirin Habermehl",
        "Discovery Call - Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in ("Acme Sales Team | Calendly", "Product Demo - 30 min | Calendly", "Event Types | Calendly",
                  "Discovery Call - Q3 Pipeline Review", "Demo call: New Dashboard"):
        assert redact_contextually(title) == title


def test_crm_records_help_desks_and_sales_navigator():
    for title in (
        "Quirin Habermehl - Sales Navigator",
        "Quirin Habermehl (Contact) - HubSpot",
        "Quirin Habermehl (Customer) - Zendesk",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    out = redact_contextually("Anna Lindqvist - Zendesk")
    assert "Lindqvist" not in out
    for title in ("Saved Searches - Sales Navigator", "Refund Request - Zendesk", "Product Tours - Intercom",
                  "Deals - Attio", "Product Launch (Customer) | Microsoft Teams"):
        assert redact_contextually(title) == title


def test_marketplace_profiles_shops_and_ebay_handles():
    for title in ("Anna Lindqvist - Blocket", "Anna Lindqvist - Vinted", "Erik Johansson - Tradera"):
        for out in _both(title):
            assert "Lindqvist" not in out and "Johansson" not in out, (title, out)
    for title in ("Quirin Habermehl (quirinh) - eBay", "Quirin Habermehl's shop | Etsy"):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out and "quirinh" not in out, (title, out)
    for title in ("Kinderwagen Bugaboo - Kleinanzeigen", "Coffee Shop Berlin - Etsy", "Handmade Jewelry - Etsy",
                  "Apple's store"):
        assert redact_contextually(title) == title


def test_file_transfers_uploads_and_shared_drives():
    for title in (
        "Files from Quirin Habermehl - WeTransfer",
        "Hochgeladen von Quirin Habermehl",
        "Angefragt von Quirin Habermehl",
        "Partagé par Quirin Habermehl",
        "Gedeeld door Quirin Habermehl",
        "Quirin Habermehl's Dropbox",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out, (title, out)
    for title in ("Files from Google Drive", "Files from Acme Corp", "Hochgeladen von Admin",
                  "Dateien von Heute", "Apple's Dropbox"):
        assert redact_contextually(title) == title


def test_share_offers_access_requests_and_signature_requests():
    for title in (
        "Quirin Habermehl sent you files via WeTransfer",
        "Ylvi Brennecke sent you 3 items - WeTransfer",
        "Request access from Ylvi Brennecke",
        "Quirin Habermehl is requesting your signature - Adobe Acrobat Sign",
        "Ylvi Brennecke wants to share files with you",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Product Team sent you files via WeTransfer",
        "Request access from Admin",
        "Finance Team is requesting your approval",
        "Acme Corp wants to share a folder with you",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_friend_requests_new_friends_and_photo_albums():
    for title in (
        "Quirin Habermehl ist jetzt mit dir befreundet",
        "Ylvi Brennecke accepted your friend request",
        "Freundschaftsanfrage von Ylvi Brennecke",
        "Vänförfrågan från Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in ("Photos of Anna Lindqvist - Google Photos", "Bilder på Erik Johansson"):
        for out in _both(title):
            assert "Lindqvist" not in out and "Johansson" not in out, (title, out)
    for title in (
        "Photos of Paris - Google Photos",
        "Pictures of Golden Retrievers",
        "Fotos von Berlin Mitte",
        "Photos of Victoria Falls",
        "Freundschaftsanfrage von Product Hunt",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_registries_and_fundraisers_hide_people_but_not_causes():
    for title in (
        "Baby Registry for Ylvi Brennecke - Babylist",
        "Wedding Registry for Quirin Habermehl and Ylvi Brennecke",
        "Babyliste von Ylvi Brennecke",
        "Quirin Habermehl is fundraising for Red Cross",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for out in _both("Fundraiser for Anna Lindqvist - GoFundMe"):
        assert "Lindqvist" not in out
    for title in (
        "Fundraiser for Ukraine Relief - GoFundMe",
        "Spendenaktion für Tierheim Berlin",
        "Events organized by Berlin Startups",
        "Gift Registry for Office Party",
        "Baby Registry for Twins",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_pickup_notices_and_appointment_reminders():
    for title in (
        "Prescription ready for Quirin Habermehl - CVS Pharmacy",
        "Order ready for Quirin Habermehl - Starbucks",
        "Appointment reminder: Quirin Habermehl, Dr. Ylvi Brennecke",
        "Terminerinnerung: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Order ready for Pickup",
        "Prescription ready for Pickup - Walgreens",
        "Appointment reminder: Dentist Tomorrow",
        "Appointment Reminder: Annual Checkup",
        "Appointment reminder: Hair Salon Berlin",
        "Appointment reminder: Blood Test",
        "Terminerinnerung: Zahnreinigung Morgen",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_club_and_game_player_profiles():
    for title in (
        "Spielerprofil Ylvi Brennecke - FC Musterstadt",
        "Player profile: Quirin Habermehl",
        "Spelarprofil Ylvi Brennecke",
        "Player Profile: Quirin Habermehl - Steam Community",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Player Profile Settings",
        "Player profile: Edit Avatar",
        "Spielerprofil Bearbeiten",
        "Player Profile - Steam Community",
        "Player profile - Xbox",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_invitation_pairs_without_a_time_and_meeting_waiting_rooms():
    for title in (
        "Einladung: Quirin Habermehl / Ylvi Brennecke",
        "Inbjudan: Ylvi Brennecke <> Quirin Habermehl",
        "Invitation: Quirin Habermehl / Ylvi Brennecke - Google Calendar",
        "Waiting for host Quirin Habermehl to start this meeting",
        "Warten auf Host Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Invitation: Berlin / Stockholm Offsite",
        "Invitation: Berlin Office / Stockholm Office",
        "Invitation: Sales / Marketing",
        "Invitation: Brand Refresh / Product Launch",
        "Einladung: Frontend / Backend Sync",
        "Waiting for the host to start this meeting",
        "Waiting for host Product Team",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_household_help_named_by_role():
    for title in (
        "Dog walker Quirin Habermehl - Rover",
        "Pet sitter: Ylvi Brennecke",
        "Hundesitter Quirin Habermehl",
        "Cleaner Ylvi Brennecke - Helpling",
        "Putzfrau Ylvi Brennecke",
        "Handwerker Quirin Habermehl - MyHammer",
        "Nachhilfelehrer Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Cleaner Code Principles",
        "Handwerker Rechnung Muster",
        "Dog Walker Jobs Berlin",
        "Putzfrau Gesucht Berlin",
        "Pet Sitter Near Me",
        "Vacuum Cleaner Reviews",
        "Pipe Cleaner Craft Ideas",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_wish_lists_and_gift_exchanges():
    for title in (
        "Önskelista för Ylvi Brennecke",
        "Secret Santa: Quirin Habermehl",
        "Wichteln: Ylvi Brennecke",
        "Julklapp till Quirin Habermehl",
        "Christmas gift for Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Secret Santa: Gift Ideas Under 20",
        "Wichteln: Regeln Und Ideen",
        "Julklapp till Pappa",
        "Christmas Gifts for Teenagers",
        "Secret Santa - Elfster",
        "Weihnachtsgeschenke für Kollegen",
        "Önskelista för Jul",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_group_chat_system_notices():
    for title in (
        "Ylvi Brennecke changed the group name",
        'Quirin Habermehl created group "Hiking"',
        "Ylvi Brennecke pinned a message",
        "Quirin Habermehl deleted this message",
        "Ylvi Brennecke changed their phone number",
        "Quirin Habermehl hat den Gruppennamen geändert",
        "Ylvi Brennecke skapade gruppen",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Admin changed the group name",
        'You created group "Hiking"',
        "Product Team pinned a message",
        "How to change the group name in WhatsApp",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_offline_last_seen_and_recording_notices():
    for title in (
        "Ylvi Brennecke is offline",
        "Ylvi Brennecke zuletzt online heute um 10:32",
        "Quirin Habermehl senast aktiv idag",
        "Ylvi Brennecke is recording audio",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Support is offline",
        "Server is offline",
        "Customer Service ist offline",
        "Production Database is offline",
        "Office Printer is offline",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_call_endings_missed_calls_and_delivery_confirmations():
    for title in (
        "Call ended with Quirin Habermehl",
        "Missed video call from Ylvi Brennecke",
        "Verpasster Anruf von Quirin Habermehl",
        "Missat samtal från Ylvi Brennecke",
        "Zugestellt an Quirin Habermehl",
        "Levererat till Ylvi Brennecke",
        "Signed for by Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Call ended with Support Team",
        "Missed call from Unknown Number",
        "Zugestellt an Nachbarn",
        "Zugestellt an Packstation 123",
        "Levererat till Ombud",
        "Signed for by Reception Desk",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_typing_indicators_in_more_languages():
    for title in (
        "Ylvi Brennecke écrit...",
        "Ylvi Brennecke sta scrivendo...",
        "Quirin Habermehl is aan het typen...",
        "Ylvi Brennecke pisze...",
        "Quirin Habermehl está digitando...",
        "Ylvi Brennecke yazıyor...",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in ("Le Monde écrit que", "Gazeta pisze o polityce", "Someone is typing..."):
        for out in _both(title):
            assert out == title, (title, out)


def test_meeting_join_and_leave_notices_in_more_languages():
    for title in (
        "Ylvi Brennecke a rejoint la réunion",
        "Quirin Habermehl ha lasciato la riunione",
        "Quirin Habermehl si è unito alla riunione",
        "Ylvi Brennecke se ha unido a la reunión",
        "Quirin Habermehl heeft de vergadering verlaten",
        "Ylvi Brennecke dołączył(a) do spotkania",
        "Quirin Habermehl entrou na reunião",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Le Président a rejoint la réunion",
        "La Directrice a rejoint la conversation",
        "Real Madrid se ha unido a la liga",
        "Product Team se ha unido a la reunión",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_money_requests_transfers_and_debts():
    for title in (
        "Quirin Habermehl wants to send you money",
        "Ylvi Brennecke requested 25,00 € - PayPal",
        "Quirin Habermehl hat dir 20 € geschickt",
        "Ylvi Brennecke har swishat dig 200 kr",
        "Quirin Habermehl split the bill with you - Splitwise",
        "You owe Ylvi Brennecke €12.50",
        "Ylvi Brennecke owes you $40",
        "Du schuldest Quirin Habermehl 15 €",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "You owe Product Team €10",
        "Settle up with Group Trip",
        "You Owe It To Yourself",
        "Nobody owes you anything",
        "What You Owe The IRS",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_location_sharing_hides_people_but_not_places():
    for title in ("Quirin Habermehl teilt seinen Standort mit dir", "Ylvi Brennecke delar sin plats med dig"):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in ("Location of Anna Lindqvist - Life360", "Standort von Erik Johansson"):
        for out in _both(title):
            assert "Lindqvist" not in out and "Johansson" not in out, (title, out)
    for title in (
        "Location of Paris",
        "Location of Mount Everest",
        "Location of Berlin Office",
        "Standort von Lidl Filiale",
        "Google Maps teilt den Standort",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_reviews_ratings_and_recommendations_hide_the_reviewer():
    for title in (
        "Quirin Habermehl rated you 5 stars",
        "Ylvi Brennecke left you a review",
        "Review from Quirin Habermehl - Airbnb",
        "Bewertung von Ylvi Brennecke",
        "Ylvi Brennecke recommended you",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Review from a Verified Buyer",
        "Bewertung von Kunden",
        "Review by The Guardian",
        "Review by Rotten Tomatoes",
        "Review from Product Hunt",
        "Review from Hacker News",
        "Bewertung von Stiftung Warentest",
        "Code Review from Copilot",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_task_and_board_card_actions():
    for title in (
        'Ylvi Brennecke completed "Budget review"',
        "Quirin Habermehl moved this card to Done",
        "Quirin Habermehl archived this card",
        "Ylvi Brennecke hat diese Karte verschoben",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Automation moved this card to Done",
        "Butler moved this card to Done",
        'Product Team completed "Q3 Roadmap"',
        "You moved this card to Done",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_social_profile_updates_hide_the_person():
    for title in (
        "Quirin Habermehl updated their profile picture",
        "Ylvi Brennecke changed her cover photo",
        "Quirin Habermehl updated his status",
        "Ylvi Brennecke posted a new photo",
        "Quirin Habermehl went live",
        "Ylvi Brennecke added a new story",
        "Quirin Habermehl hat ein neues Profilbild",
        "Ylvi Brennecke har uppdaterat sin profilbild",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in ("Product Team posted a new video", "The Server went live", "Our Website went live"):
        for out in _both(title):
            assert out == title, (title, out)


def test_story_views_screenshots_and_shares():
    for title in (
        "Quirin Habermehl viewed your story",
        "Quirin Habermehl took a screenshot",
        "Ylvi Brennecke hat auf deine Story geantwortet",
        "Ylvi Brennecke shared your post",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Instagram shared your post",
        "Product Team viewed your post",
        "How to take a screenshot on Mac",
        "Windows took a screenshot",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_join_requests_removals_blocks_and_unfollows():
    for title in (
        "Quirin Habermehl wants to join Hiking Club",
        "Ylvi Brennecke requested to join the group",
        "Quirin Habermehl möchte der Gruppe beitreten",
        "Ylvi Brennecke was removed from the group",
        "Quirin Habermehl wurde aus der Gruppe entfernt",
        "Ylvi Brennecke blocked you",
        "Quirin Habermehl unfollowed you",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in ("Bot was removed from the group", "Who Wants To Join", "Your Firewall blocked you"):
        for out in _both(title):
            assert out == title, (title, out)


def test_playlists_hide_people_but_not_channels():
    for out in _both("Quirin Habermehl has started following your playlist"):
        assert "Habermehl" not in out
    for title in ("Made for Anna Lindqvist", "Playlist by Erik Johansson - Spotify", "Spellista av Anna Lindqvist"):
        for out in _both(title):
            assert "Lindqvist" not in out and "Johansson" not in out, (title, out)
    for title in (
        "Made For Each Other",
        "Playlist by Lofi Girl",
        "Spellista av Sveriges Radio",
        "Made for iPhone",
        "Made for Kids",
        "Made for Business Travel",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_forum_and_question_answer_notices():
    for title in (
        "Quirin Habermehl answered your question",
        "Ylvi Brennecke upvoted your answer",
        "Quirin Habermehl asked a question in Product Forum",
        "Ylvi Brennecke followed your question",
        "Quirin Habermehl hat deine Frage beantwortet",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Moderator answered your question",
        "Community Team asked a question in Product Forum",
        "Who answered your question",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_event_rsvps_hide_the_person():
    for title in (
        "Quirin Habermehl is attending Tech Meetup Berlin",
        "Ylvi Brennecke is interested in Jazz Night",
        "Quirin Habermehl RSVP'd yes",
        "Ylvi Brennecke nimmt teil",
        "Quirin Habermehl kommer på eventet",
        "Quirin Habermehl ist interessiert",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Everyone is attending",
        "Product Team is attending Tech Meetup",
        "Who Is Attending CES",
        "Apple is interested in buying",
        "Machine Learning is interested in patterns",
        "The Board is attending the summit",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_poll_notices_hide_the_person():
    for title in (
        "Quirin Habermehl voted in your poll - Slack",
        "Ylvi Brennecke voted in your poll",
        "Quirin Habermehl created a poll: Lunch Friday?",
        "Ylvi Brennecke hat in deiner Umfrage abgestimmt",
        "Quirin Habermehl hat eine Umfrage erstellt",
        "Ylvi Brennecke röstade i din omröstning",
        "Quirin Habermehl skapade en omröstning",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Everyone voted in your poll",
        "Product Team created a poll: Offsite location",
        "Who Voted In The Election",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_invitation_replies_hide_the_person():
    for title in (
        "Quirin Habermehl hat die Einladung angenommen",
        "Ylvi Brennecke hat Ihre Einladung angenommen",
        "Quirin Habermehl hat mit Vorbehalt zugesagt",
        "Ylvi Brennecke a accepté votre invitation",
        "Quirin Habermehl a refusé l'invitation",
        "Ylvi Brennecke heeft de uitnodiging geaccepteerd",
        "Quirin Habermehl ha aceptado la invitación",
        "Zugesagt: Planung - Ylvi Brennecke",
        "Abgesagt: Planung (Quirin Habermehl)",
        "Tackat ja: Planering - Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Der Vorstand hat zugesagt",
        "Der Vorstand hat die Einladung angenommen",
        "Zugesagt: Planung - Product Team",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_shared_calendars_and_document_activity_hide_the_person():
    for title in (
        "Calendar of Quirin Habermehl",
        "Kalender von Ylvi Brennecke",
        "Kalender för Quirin Habermehl",
        "Ylvi Brennecke har redigerat Q4 Plan",
        "Quirin Habermehl is editing",
        "Ylvi Brennecke bearbeitet gerade",
        "Quirin Habermehl redigerar",
        "Quirin Habermehl hat einen Kommentar hinterlassen",
        "Ylvi Brennecke lämnade en kommentar",
        "Ylvi Brennecke har kommenterat",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Calendar of Upcoming Events",
        "Calendar of Saints",
        "Kalender von Bayern München",
        "Kalender för Region Stockholm",
        "Everyone is editing",
        "Product Team hat kommentiert",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_assignments_and_approvals_hide_the_person():
    for title in (
        "Ylvi Brennecke assigned BUG-12 to you",
        "Quirin Habermehl assigned the onboarding checklist to you",
        "Ylvi Brennecke har tilldelat dig en uppgift",
        "Ylvi Brennecke hat deinen Antrag genehmigt",
        "Quirin Habermehl har godkänt din begäran",
        "Quirin Habermehl hat deine Spesenabrechnung abgelehnt",
        "Ylvi Brennecke har avslagit ditt utlägg",
        "Ylvi Brennecke hat Ihren Urlaubsantrag freigegeben",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Jira assigned BUG-12 to you",
        "Product Team assigned BUG-12 to you",
        "Finance hat deinen Antrag genehmigt",
        "Die Personalabteilung hat deinen Antrag genehmigt",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_on_call_and_shift_notices_hide_the_person():
    for title in (
        "Ylvi Brennecke is on call",
        "Quirin Habermehl is now on call",
        "Rufbereitschaft: Ylvi Brennecke",
        "Jour: Quirin Habermehl",
        "Ylvi Brennecke hat Rufbereitschaft",
        "Quirin Habermehl har jour",
        "Quirin Habermehl wants to swap shifts",
        "Ylvi Brennecke picked up your shift",
        "Schichttausch mit Quirin Habermehl",
        "Quirin Habermehl acknowledged the incident",
        "Eskaliert an Ylvi Brennecke",
        "Eskalerat till Quirin Habermehl",
        "Ylvi Brennecke hat deine Schicht übernommen",
        "Quirin Habermehl har tagit ditt pass",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Who is on call",
        "Platform Team is on call",
        "Rufbereitschaft: Team Nord",
        "Jour: Akutmottagning Södersjukhuset",
        "Rufbereitschaft: Notaufnahme Klinikum",
        "Eskaliert an Tier 2 Support",
        "PagerDuty acknowledged the incident",
        "Jour fixe am Montag",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_time_off_requests_hide_the_person():
    for title in (
        "Quirin Habermehl requested time off",
        "Ylvi Brennecke requested PTO",
        "Ylvi Brennecke hat Urlaub beantragt",
        "Quirin Habermehl hat Elternzeit beantragt",
        "Quirin Habermehl har ansökt om ledighet",
        "Ylvi Brennecke har ansökt om föräldraledighet",
        "Quirin Habermehl a demandé un congé",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in ("Your Manager requested time off", "Engineering requested time off"):
        for out in _both(title):
            assert out == title, (title, out)


def test_repository_notices_hide_the_person():
    for title in (
        "Ylvi Brennecke opened an issue",
        "Ylvi Brennecke opened a pull request",
        "Ylvi Brennecke starred your repository",
        "Quirin Habermehl forked your repository",
        "Ylvi Brennecke left review comments",
        "Merged by Quirin Habermehl",
        "Reverted by Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Merged by GitHub Actions",
        "Merged by Release Bot",
        "Merged by Merge Queue",
        "Reverted by Auto Revert",
        "Renovate Bot opened a pull request",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_ride_and_delivery_notices_hide_the_full_name():
    for title in (
        "Your driver Quirin Habermehl is arriving",
        "Quirin Habermehl is your driver",
        "Ihr Fahrer Ylvi Brennecke ist unterwegs",
        "Din förare Quirin Habermehl är på väg",
        "Your trip with Quirin Habermehl - Uber",
        "Your driver Jan Habermehl is arriving",
    ):
        for out in _both(title):
            assert "Quirin" not in out and "Habermehl" not in out and "Ylvi" not in out and "Brennecke" not in out, (title, out)
            assert "Jan " not in out, (title, out)
    for title in (
        "Pizza Hut is on the way",
        "Amazon Fresh is on the way",
        "Black Friday is arriving",
        "Winter Storm is arriving",
        "Your host Superhost Program",
        "Your host Airbnb Plus",
        "Your host Seaside Apartments",
        "Your host Berlin Apartments",
        "Your Order is on the way",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_personal_service_roles_hide_the_person():
    for title in (
        "Your trainer Quirin Habermehl",
        "Your tutor Ylvi Brennecke is online",
        "Dein Trainer Quirin Habermehl",
        "Din tränare Ylvi Brennecke",
        "Your therapist Quirin Habermehl",
        "Your agent Ylvi Brennecke will contact you",
        "Ihr Berater Quirin Habermehl",
        "Din handläggare Ylvi Brennecke",
        "Your account manager Ylvi Brennecke",
        "Ihre Vermieterin Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Your trainer Peloton Studio",
        "Your agent Customer Service",
        "Ihr Berater Deutsche Bank",
        "Ihr Berater Online Banking",
        "Din handläggare Försäkringskassan",
        "Your advisor Wealth Management",
        "Your Trainer Dashboard",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_social_and_match_notices_hide_the_person():
    for title in (
        "Neues Match mit Ylvi Brennecke",
        "Du hast ein Match mit Quirin Habermehl",
        "Ny match med Ylvi Brennecke",
        "Ylvi Brennecke wants to meet you",
        "Quirin Habermehl added you on Snapchat",
        "Ylvi Brennecke poked you",
        "Quirin Habermehl waved at you",
        "Ylvi Brennecke hat dir zugewinkt",
        "Quirin Habermehl vinkade till dig",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Match mit Bayern München",
        "Neues Match mit Borussia Dortmund",
        "Neues Match mit Eintracht Frankfurt",
        "Ny match med AIK Fotboll",
        "Product Team wants to meet you",
        "Nobody waved at you",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_school_absence_and_pickup_notices_hide_the_child():
    for title in (
        "Absence notice: Ylvi Brennecke",
        "Frånvaroanmälan: Quirin Habermehl",
        "Quirin Habermehl was absent today",
        "Ylvi Brennecke fehlt heute",
        "Ylvi Brennecke was picked up by grandma",
        "Ylvi Brennecke blev hämtad 15:30",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Absence notice: Class 5B",
        "Absence notice: Spring Term",
        "Server Room was absent today",
        "Package was picked up",
        "Your Order was picked up",
        "Der Müll wurde abgeholt",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_lab_results_keep_test_names_and_hide_patients():
    for out in _both("Lab results for Ylvi Brennecke"):
        assert "Brennecke" not in out, out
    for title in (
        "Lab results for Blood Panel",
        "Lab results for Thyroid Function",
        "Lab results for Vitamin D",
        "Lab results for Cholesterol Test",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_fitness_notices_hide_the_athlete():
    for title in (
        "Quirin Habermehl gave you kudos",
        "Ylvi Brennecke completed a 10 km run",
        "Quirin Habermehl beat your record",
        "Ylvi Brennecke joined Strava",
        "Quirin Habermehl hat dir Kudos gegeben",
        "Ylvi Brennecke gav dig kudos",
        "Quirin Habermehl challenged you",
        "Ylvi Brennecke passed you on the leaderboard",
        "Quirin Habermehl closed all three rings",
        "Ylvi Brennecke hat einen Lauf beendet",
        "Quirin Habermehl sprang 5 km",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Morning Run gave you kudos",
        "Evening Ride gave you kudos",
        "Strava Team gave you kudos",
        "Everyone completed a 10 km run",
        "Garmin Coach challenged you",
        "Running Club challenged you",
        "Der Verein hat einen Lauf beendet",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_smart_home_and_family_notices_hide_the_person():
    for title in (
        "Quirin Habermehl arrived home",
        "Quirin Habermehl unlocked the front door",
        "Quirin Habermehl kom hem",
        "Ylvi Brennecke asked to buy an app",
        "Quirin Habermehl möchte eine App kaufen",
        "Ylvi Brennecke vill köpa en app",
        "Ylvi Brennecke joined your family",
        "Quirin Habermehl ist deiner Familie beigetreten",
        "Ylvi Brennecke gick med i din familj",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Front Door unlocked",
        "Everyone arrived home",
        "Delivery Driver arrived home",
        "Auto Lock locked the door",
        "Smart Lock unlocked the front door",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_device_status_lines_hide_the_owner_and_keep_the_apostrophe():
    for title in (
        "Quirin Habermehl's iPhone battery is low",
        "Quirin Habermehl's iPhone was found",
        "Quirin Habermehl's phone is ringing",
        "Ylvi's iPhone battery is low",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Ylvi" not in out, (title, out)
            assert "'s " in out, (title, out)
    for title in (
        "Apple's iPhone is great",
        "Today's phone deals",
        "Samsung's Galaxy is here",
        "The Phone is ringing",
        "Best Buy's laptop is on sale",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_subscriber_and_supporter_notices_hide_the_person():
    for title in (
        "Quirin Habermehl subscribed to your newsletter",
        "New subscriber: Ylvi Brennecke",
        "Neuer Abonnent: Quirin Habermehl",
        "Ny prenumerant: Ylvi Brennecke",
        "Quirin Habermehl hat deinen Kanal abonniert",
        "Ylvi Brennecke prenumererar nu på din kanal",
        "Quirin Habermehl unsubscribed",
        "Quirin Habermehl became a patron",
        "Quirin Habermehl tipped you $5",
        "Ylvi Brennecke sent a Super Chat",
        "New follower: Quirin Habermehl",
        "Neuer Follower: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "New subscriber: Premium Plan",
        "Neuer Abonnent: Spiegel Plus",
        "Weekly Digest unsubscribed",
        "New member: Design Team",
        "Ny medlem: Klubb Stockholm",
        "Someone tipped you $5",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_marketplace_notices_hide_the_person():
    for title in (
        "Quirin Habermehl made an offer on your item",
        "Quirin Habermehl bought your item",
        "Ylvi Brennecke left you feedback",
        "Quirin Habermehl hat dir ein Angebot gemacht",
        "Ylvi Brennecke har lagt ett bud",
        "Quirin Habermehl asked about your item",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in ("eBay made an offer on your item", "Someone bought your item", "Buyer: Top Rated", "Säljare: Elgiganten Sverige"):
        for out in _both(title):
            assert out == title, (title, out)


def test_gaming_and_streaming_presence_hides_the_player():
    for title in (
        "Quirin Habermehl is now playing Minecraft",
        "Quirin Habermehl spielt jetzt Fortnite",
        "Ylvi Brennecke spelar nu Minecraft",
        "Ylvi Brennecke is live on Twitch",
        "Quirin Habermehl unlocked an achievement",
        "Quirin Habermehl wants to play",
        "Quirin Habermehl gifted you a game",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Everyone is now playing",
        "Game Night is now playing",
        "Hotel California is now playing",
        "Lofi Radio is live on YouTube",
        "Steam Summer Sale gifted you a coupon",
    ):
        for out in _both(title):
            assert out == title, (title, out)
    assert redact_contextually("Bohemian Rhapsody is now playing on Spotify") == "Bohemian Rhapsody is now playing on Spotify"


def test_lawsuits_and_complaints_hide_the_person():
    for title in (
        "Stämning mot Ylvi Brennecke",
        "Lawsuit against Quirin Habermehl",
        "Anmälan mot Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Klage gegen Meta Platforms",
        "Lawsuit against Meta Platforms",
        "Case against Big Tech",
        "Complaint against Deutsche Bahn",
        "Anmälan mot Region Stockholm",
        "Case against Climate Change",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_outgoing_calls_and_shared_contacts_hide_the_person():
    for title in (
        "Outgoing call to Quirin Habermehl",
        "Ausgehender Anruf an Quirin Habermehl",
        "Utgående samtal till Quirin Habermehl",
        "Anrufen: Quirin Habermehl",
        "FaceTime with Quirin Habermehl",
        "FaceTime Audio mit Ylvi Brennecke",
        "Quirin Habermehl shared a contact",
        "Ylvi Brennecke delade en kontakt",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Outgoing call to Customer Service",
        "Outgoing call to Pizza Hut",
        "FaceTime with Apple Support",
        "Anrufen: Deutsche Telekom",
        "Utgående samtal till Vårdcentralen Solna",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_german_and_swedish_signature_notices_hide_the_signer():
    for title in (
        "Unterzeichnet von Ylvi Brennecke",
        "Signerat av Quirin Habermehl",
        "Quirin Habermehl hat das Dokument unterschrieben",
        "Warten auf Unterschrift von Ylvi Brennecke",
        "Väntar på underskrift från Quirin Habermehl",
        "Ylvi Brennecke hat unterschrieben",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Unterzeichnet von Deutsche Bank",
        "Signerat av Skatteverket Sverige",
        "Die Geschäftsführung hat unterschrieben",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_travel_companions_seats_and_roommates_hide_the_person():
    for title in (
        "Travelling with Ylvi Brennecke",
        "Reise mit Quirin Habermehl",
        "Seat 14A: Quirin Habermehl",
        "Sitzplatz: Ylvi Brennecke",
        "Roommate: Quirin Habermehl",
        "Mitbewohnerin: Ylvi Brennecke",
        "Rumskamrat: Quirin Habermehl",
        "Carpool with Ylvi Brennecke",
        "Fahrgemeinschaft mit Quirin Habermehl",
        "Samåkning med Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Trip with Lonely Planet",
        "Reise mit Deutsche Bahn",
        "Reise mit Kindern",
        "Traveling with Kids",
        "Seat 14A: Window Seat",
        "Carpool with Coworkers",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_donation_notices_hide_the_donor():
    for title in (
        "Gåva från Quirin Habermehl",
        "New donor: Ylvi Brennecke",
        "Neuer Spender: Quirin Habermehl",
        "Neue Spenderin: Ylvi Brennecke",
        "Ny givare: Quirin Habermehl",
        "Im Gedenken an Ylvi Brennecke",
        "Quirin Habermehl donated $50 to Unicef",
        "Ylvi Brennecke hat 20 € gespendet",
        "Quirin Habermehl har skänkt 200 kr",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "New donor: Red Cross",
        "Ny givare: Rädda Barnen",
        "Gåva från Svenska Kyrkan",
        "Donation from Bill Gates Foundation",
        "Im Gedenken an die Opfer",
        "Microsoft donated $5 million",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_referrals_guest_lists_parcel_neighbours_and_guides_hide_the_person():
    for title in (
        "Empfohlen von Ylvi Brennecke",
        "Rekommenderad av Quirin Habermehl",
        "Quirin Habermehl joined using your referral link",
        "Ylvi Brennecke hat sich über deinen Einladungslink angemeldet",
        "Quirin Habermehl har gått med via din inbjudningslänk",
        "Guest list: Quirin Habermehl",
        "Gästlista: Ylvi Brennecke",
        "Plus one: Ylvi Brennecke",
        "Begleitung: Quirin Habermehl",
        "Package left with neighbour Ylvi Brennecke",
        "Paket bei Nachbar Quirin Habermehl abgegeben",
        "Paketet lämnat hos granne Ylvi Brennecke",
        "Entgegengenommen von Ylvi Brennecke",
        "Your guide Quirin Habermehl",
        "Ihr Reiseleiter Quirin Habermehl",
        "Din reseledare: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Empfohlen von Stiftung Warentest",
        "Rekommenderad av Michelin Guide",
        "Recommended by Wirecutter",
        "Entgegengenommen von Hermes Paketshop",
        "Paket bei Nachbar abgegeben",
        "Guest list: Full",
        "Your guide to Berlin",
        "Din guide till Stockholm",
        "Ihr Reiseleiter TUI Reisen",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_visitors_and_emergency_contacts_hide_the_person():
    for title in (
        "Visitor: Ylvi Brennecke",
        "Besucher: Quirin Habermehl",
        "Besökare: Ylvi Brennecke",
        "Your visitor Ylvi Brennecke has arrived",
        "Your guest Quirin Habermehl checked in",
        "Quirin Habermehl is at reception",
        "Ylvi Brennecke wartet am Empfang",
        "Quirin Habermehl väntar i receptionen",
        "Nödkontakt: Quirin Habermehl",
        "Angehörige: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Visitor: Parking Garage",
        "Visitor: Pass Required",
        "Besucher: Anmeldung erforderlich",
        "Your guest network",
        "Your guest Wi-Fi password",
        "Package is at reception",
        "Visitor Center Hours",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_job_applicants_and_sitters_hide_the_person():
    for title in (
        "Ylvi Brennecke applied for Senior Engineer",
        "Quirin Habermehl applied to your Backend role",
        "Quirin Habermehl hat sich beworben",
        "Ylvi Brennecke hat sich auf die Stelle beworben",
        "Ylvi Brennecke har sökt tjänsten",
        "Your sitter Ylvi Brennecke",
        "Your dog walker Quirin Habermehl",
        "Your nanny: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Google applied for a patent",
        "Discount applied to your order",
        "Settings applied to All Devices",
        "Deutsche Bank hat sich beworben",
        "Your sitter app",
        "Your pet sitter booking confirmed",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_course_instructors_and_lecturers_hide_the_person():
    for title in (
        "Instructor: Quirin Habermehl",
        "Lecturer: Ylvi Brennecke",
        "Tutor: Quirin Habermehl",
        "Dozentin: Ylvi Brennecke",
        "Kursleiterin: Quirin Habermehl",
        "Kursledare: Ylvi Brennecke",
        "Klasslärare: Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Instructor: Online Course",
        "Instructor: LinkedIn Learning",
        "Lecturer: Guest Speaker",
        "Tutor: AI Assistant",
        "Kursleiter: Wird bekannt gegeben",
        "Kursledare: Folkuniversitetet",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_team_rosters_and_match_reports_hide_the_person():
    for title in (
        "Captain: Quirin Habermehl",
        "Kapitän: Ylvi Brennecke",
        "Lagkapten: Quirin Habermehl",
        "Goal scorer: Ylvi Brennecke",
        "Torschütze: Quirin Habermehl",
        "Målskytt: Ylvi Brennecke",
        "Player of the match: Quirin Habermehl",
        "Spieler des Spiels: Ylvi Brennecke",
        "Matchens lirare: Quirin Habermehl",
        "Goalkeeper: Ylvi Brennecke",
        "Torwart: Quirin Habermehl",
        "Målvakt: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Captain: TBD",
        "Torschütze: Eigentor",
        "Player of the match: Home Team",
        "Målskytt: Okänd",
        "Captain: America",
        "Captain: Marvel Studios",
        "Goalkeeper: Training Session",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_caretakers_and_leases_hide_the_person():
    for title in (
        "Hausmeister: Ylvi Brennecke",
        "Hausmeisterin: Ylvi Brennecke",
        "Caretaker: Quirin Habermehl",
        "Superintendent: Ylvi Brennecke",
        "Fastighetsskötare: Quirin Habermehl",
        "Lease for Quirin Habermehl",
        "Lease with Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Hausmeister: Notdienst",
        "Caretaker: Building Services",
        "Superintendent: On Leave",
        "Lease for Office Space",
        "Lease for Unit 4B",
        "Lease with Regus Workspaces",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_carers_assistants_and_midwives_hide_the_person():
    for title in (
        "Your caregiver Quirin Habermehl",
        "Your carer Ylvi Brennecke",
        "Caregiver: Ylvi Brennecke",
        "Pflegerin: Quirin Habermehl",
        "Altenpfleger: Ylvi Brennecke",
        "Undersköterska: Ylvi Brennecke",
        "Personlig assistent: Quirin Habermehl",
        "Assistentin: Quirin Habermehl",
        "Hebamme: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Caregiver: Home Instead",
        "Assistent: Google Assistant",
        "Assistent: KI-Assistent",
        "Personlig assistent: Ledig tjänst",
        "Pfleger: Nachtdienst",
        "Hebamme: Geburtshaus Berlin",
        "Your caregiver portal",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_criminal_case_parties_hide_the_person():
    for title in (
        "Angeklagter: Quirin Habermehl",
        "Angeklagte: Ylvi Brennecke",
        "Målsägande: Ylvi Brennecke",
        "Tilltalad: Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Angeklagter: Unbekannt",
        "Målsägande: Kommunen",
        "Tilltalad: Ej känd",
        "Kläger: Verbraucherzentrale Bundesverband",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_wedding_roles_and_godparents_hide_the_person():
    for title in (
        "Best man: Quirin Habermehl",
        "Maid of honor: Ylvi Brennecke",
        "Bridesmaids: Ylvi Brennecke",
        "Tärna: Ylvi Brennecke",
        "Bride: Ylvi Brennecke",
        "Groom: Quirin Habermehl",
        "Braut: Ylvi Brennecke",
        "Bräutigam: Quirin Habermehl",
        "Brudgum: Quirin Habermehl",
        "Bröllop: Quirin Habermehl",
        "Officiant: Quirin Habermehl",
        "Godfather: Quirin Habermehl",
        "Pate: Quirin Habermehl",
        "Patin: Ylvi Brennecke",
        "Gudmor: Ylvi Brennecke",
        "Gudfar: Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Best man: TBD",
        "Godfather: Part II",
        "Bride: Wars",
        "Groom: Pet Salon",
        "Officiant: Civil Registry",
        "Bröllop: Stadshuset",
        "Pate: Gesucht",
        "Patent: Granted",
        "Hochzeit von Figaro",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_private_sale_buyers_hide_the_person():
    for title in (
        "Sold to Ylvi Brennecke",
        "Verkauft an Quirin Habermehl",
        "Såld till Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Sold to Highest Bidder",
        "Sold to Real Madrid",
        "Sold to Microsoft",
        "Verkauft an Investor",
        "Verkauft an Deutsche Telekom",
        "Sold to Private Equity Firm",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_club_officers_members_and_volunteers_hide_the_person():
    for title in (
        "Treasurer: Quirin Habermehl",
        "Kassenwart: Ylvi Brennecke",
        "Kassör: Quirin Habermehl",
        "Chairperson: Ylvi Brennecke",
        "Vorsitzende: Quirin Habermehl",
        "Erster Vorsitzender: Ylvi Brennecke",
        "Ordförande: Ylvi Brennecke",
        "Secretary: Quirin Habermehl",
        "Schriftführerin: Ylvi Brennecke",
        "Medlem: Ylvi Brennecke",
        "Volunteer: Quirin Habermehl",
        "Ehrenamtliche: Ylvi Brennecke",
        "Volontär: Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Treasurer: Vacant",
        "Secretary: General",
        "Secretary: Of State",
        "Volunteer: Red Cross",
        "Volunteer: Needed",
        "Medlem: Guld",
        "Ordförande: Vakant",
        "Vorsitzende: Gesucht",
        "Chair: Office Chair",
        "Chair: Ergonomic Mesh",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_authorized_pickup_people_hide_the_person():
    for title in (
        "Authorized pickup: Quirin Habermehl",
        "Pickup person: Ylvi Brennecke",
        "Abholberechtigt: Quirin Habermehl",
        "Abholberechtigte Person: Ylvi Brennecke",
        "Wird abgeholt von Quirin Habermehl",
        "Hämtas av Ylvi Brennecke",
        "Hämtas idag av Quirin Habermehl",
        "Picked up by Ylvi Brennecke",
        "Will be picked up by Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Authorized pickup: None",
        "Picked up by Courier",
        "Picked up by DHL Express",
        "Picked up by Carrier UPS",
        "Abgeholt von Hermes Kurier",
        "Wird abgeholt von Spedition",
        "Hämtas av PostNord Ombud",
        "Pickup: Store Counter",
        "Pickup: Packstation 123",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_reporting_lines_hide_the_person():
    for title in (
        "Vorgesetzte: Quirin Habermehl",
        "Vorgesetzter: Ylvi Brennecke",
        "Direct report: Ylvi Brennecke",
        "Team lead: Quirin Habermehl",
        "Teamleader: Ylvi Brennecke",
        "Teamleiterin: Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Team lead: Platform Team",
        "Direct reports: 5",
        "Teamleiterin: Offen",
        "Vorgesetzter: Abteilungsleitung",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_photo_tags_hide_the_person():
    for title in (
        "Tagged: Quirin Habermehl",
        "Markiert: Ylvi Brennecke",
        "Taggad: Quirin Habermehl",
        "In this photo: Ylvi Brennecke",
        "Auf diesem Foto: Quirin Habermehl",
        "På bilden: Ylvi Brennecke",
        "Photo of Quirin Habermehl",
        "Bild på Ylvi Brennecke",
        "People: Ylvi Brennecke",
        "Personen: Quirin Habermehl",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Tagged: Vacation",
        "Tagged: Summer Holiday",
        "Tagged: Machine Learning",
        "Photo of Eiffel Tower",
        "Photo of Mount Everest",
        "Photo of New York City",
        "In this photo: Golden Gate Bridge",
        "Bild på Kungliga Slottet",
        "People: 3",
        "People: Product Team",
        "People: Also Viewed",
        "Personen: Erwachsene",
        "Markiert: Wichtig",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_gifts_and_greeting_cards_hide_the_person():
    for title in (
        "Gift from Quirin Habermehl",
        "Geschenk von Ylvi Brennecke",
        "Present från Quirin Habermehl",
        "Card for Quirin Habermehl",
        "Birthday card for Ylvi Brennecke",
        "Karte für Ylvi Brennecke",
        "Geburtstagskarte für Quirin Habermehl",
        "Kort till Quirin Habermehl",
        "Thank-you note to Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Gift from Amazon",
        "Gift from Santa Claus",
        "Gift from Apple Store",
        "Geschenk von Oma",
        "Present från Tomten",
        "Card for Birthday",
        "Card for American Express",
        "Card for Business Travel",
        "Karte für Weihnachten",
        "Kort till Mamma",
        "Kort till Kollektivtrafik",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_salon_staff_and_pet_owners_hide_the_person():
    for title in (
        "Stylist: Quirin Habermehl",
        "Friseurin: Ylvi Brennecke",
        "Frisör: Quirin Habermehl",
        "Barber: Ylvi Brennecke",
        "Masseurin: Ylvi Brennecke",
        "Massör: Quirin Habermehl",
        "Kosmetikerin: Ylvi Brennecke",
        "Nail artist: Quirin Habermehl",
        "Tattoo artist: Ylvi Brennecke",
        "Tierhalter: Quirin Habermehl",
        "Hundägare: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Stylist: Any available",
        "Frisör: Klippoteket",
        "Barber: Next available",
        "Friseur: Salon Schmidt",
        "Stylist: Hair Studio Berlin",
        "Tattoo artist: Ink Studio",
        "Kosmetikerin: Beauty Lounge",
        "Massör: Thaimassage Göteborg",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_tradespeople_and_advisers_hide_the_person():
    for title in (
        "Electrician: Ylvi Brennecke",
        "Elektriker: Quirin Habermehl",
        "Plumber: Quirin Habermehl",
        "Rörmokare: Ylvi Brennecke",
        "Installateur: Ylvi Brennecke",
        "Accountant: Quirin Habermehl",
        "Steuerberater: Quirin Habermehl",
        "Notar: Ylvi Brennecke",
        "Apotheker: Quirin Habermehl",
        "Optiker: Ylvi Brennecke",
        "Physiotherapeutin: Ylvi Brennecke",
        "Dolmetscher: Quirin Habermehl",
        "Tolk: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Optiker: Fielmann",
        "Apotheker: Notdienstapotheke",
        "Steuerberater: ETL Global",
        "Accountant: Big Four Firm",
        "Electrician: Emergency Call-out",
        "Tolk: Arabiska",
        "Dolmetscher: Englisch Deutsch",
        "Interpreter: Python 3.12",
        "Interpreter: CPython Default",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_parent_class_and_workplace_representatives_hide_the_person():
    for title in (
        "Elternvertreterin: Ylvi Brennecke",
        "Elternsprecher: Quirin Habermehl",
        "Klassförälder: Ylvi Brennecke",
        "Room parent: Quirin Habermehl",
        "Class rep: Ylvi Brennecke",
        "Klassensprecher: Quirin Habermehl",
        "Elevrådsrepresentant: Ylvi Brennecke",
        "Shop steward: Quirin Habermehl",
        "Betriebsrat: Ylvi Brennecke",
        "Skyddsombud: Quirin Habermehl",
        "Fackombud: Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Elternvertreterin: Gesucht",
        "Klassförälder: Vakant",
        "Room parent: Volunteers needed",
        "Skyddsombud: Saknas",
        "Betriebsrat: IG Metall",
        "Betriebsrat: Sprechstunde Montag",
        "Fackombud: Unionen Klubben",
        "Class rep: Year Nine",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_funerals_and_memorials_hide_the_person_and_keep_family_words():
    for title in (
        "Begravning: Ylvi Brennecke",
        "Pallbearers: Quirin Habermehl",
        "Sargträger: Ylvi Brennecke",
        "Bärare: Quirin Habermehl",
        "Rest in peace Ylvi Brennecke",
        "Ruhe in Frieden Quirin Habermehl",
        "Vila i frid Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Begravning: Skogskyrkogården",
        "Obituary: Local Notices",
        "Bärare: Ej bestämt",
        "Vila i frid",
        "Lieber Opa",
        "Liebe Oma",
        "Hej Mormor",
        "Dear Grandma",
        "Kära Farfar",
        "Liebe Tante",
        "Hi Uncle",
        "Ruhe in Frieden lieber Opa",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_anniversaries_and_dates_hide_the_person():
    for title in (
        "Anniversary with Ylvi Brennecke",
        "Jahrestag mit Quirin Habermehl",
        "Hochzeitstag mit Ylvi Brennecke",
        "Årsdag med Ylvi Brennecke",
        "Date night with Quirin Habermehl",
        "Date mit Ylvi Brennecke",
    ):
        for out in _both(title):
            assert "Habermehl" not in out and "Brennecke" not in out, (title, out)
    for title in (
        "Date with Destiny",
        "Date night with Netflix",
        "Jahrestag mit Freunden",
        "Date with Benefits Plan",
        "Start date with Company",
    ):
        for out in _both(title):
            assert out == title, (title, out)


def test_deadline_dates_are_not_romantic_dates():
    for title in (
        "Due date with Penalty",
        "End date with Notice",
        "Start date with Company",
        "Release date with Patch",
        "Payment date with Bank",
    ):
        for out in _both(title):
            assert out == title, (title, out)
    for title in ("Date with Ylvi", "First date with Ylvi Brennecke", "Dejt med Ylvi"):
        for out in _both(title):
            assert "Ylvi" not in out, (title, out)


def test_rule_and_search_matches_are_not_dating_matches():
    for title in ("Matched with Pattern", "Matched with Regex", "Matched with Rule", "New match: Exact"):
        for out in _both(title):
            assert out == title, (title, out)
    for title in ("You matched with Ylvi!", "New match: Ylvi", "Matched with Quirin Habermehl"):
        for out in _both(title):
            assert "Ylvi" not in out and "Habermehl" not in out, (title, out)


def test_everyday_greeting_words_stay_readable():
    for title in ("Cheers Mate", "Dear Diary", "Dear Sir or Madam", "Hey Bro", "Hi Sweetheart"):
        for out in _both(title):
            assert out == title, (title, out)
    for out in _both("Cheers Ylvi Brennecke"):
        assert "Ylvi" not in out and "Brennecke" not in out


def test_wishes_and_signoffs_protect_listed_names():
    for title, name in (("Get Well Soon Erik", "Erik"), ("Good Luck Sarah", "Sarah"),
                        ("Liebe Grüße Deine Anna", "Anna"), ("LG Eure Sarah", "Sarah"),
                        ("Grüße Ihre Ylvi Brennecke", "Brennecke")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Happy Birthday Song", "Good Luck Charm", "Liebe Grüße Euer Team",
                  "Hälsningar Kundtjänst", "Viele Grüße Ihr Kundenservice"):
        for out in _both(title):
            assert out == title, (title, out)


def test_warm_signoffs_protect_the_writer():
    for title, name in (("Kram, Anna", "Anna"), ("Love, Ylvi Lindqvist", "Lindqvist"), ("Take care Sarah", "Sarah"),
                        ("Bis bald Erik", "Erik"), ("Hugs Anna", "Anna"), ("Vi ses Erik", "Erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Love Actually", "Take Care Package", "Kram Mamma", "Hugs Everyone", "See You Soon", "Love Island",
                  "Love, Actually", "See you, Space Cowboy", "Take care, Stay Safe", "Sorry, Wrong Number",
                  "Thanks, Bye", "Thank You, Come Again", "Danke, Tschüss"):
        for out in _both(title):
            assert out == title, (title, out)


def test_thanks_without_comma_protect_listed_names():
    for title in ("Thank you Erik", "Vielen Dank Erik", "Tack så mycket Erik", "Thx Erik", "Danke Anna"):
        name = title.split()[-1]
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Thank You Next", "Thank You Card", "Danke Schön", "Vielen Dank Für Ihre Bestellung", "Thanks Everyone"):
        for out in _both(title):
            assert out == title, (title, out)


def test_praise_and_apologies_protect_listed_names():
    for title in ("Sorry Anna", "Well done Sarah", "Gut gemacht Erik", "Bra jobbat Anna", "Glückwunsch Anna", "Förlåt Anna"):
        name = title.split()[-1]
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Sorry, Wrong Number", "Well Done Steak", "Sorry Not Sorry", "Great Job Everyone",
                  "Sorry, Something Went Wrong", "Kudos Bars"):
        for out in _both(title):
            assert out == title, (title, out)


def test_git_branch_names_are_not_surnames():
    for title in ("Merge with Main", "Compare with Main", "Sync with Main", "Pull from Main", "Rebase onto Main"):
        for out in _both(title):
            assert out == title, (title, out)
    for title, name in (("Meeting with Anna Main", "Anna"), ("Sync with Anna", "Anna")):
        for out in _both(title):
            assert name not in out, (title, out)


def test_more_place_given_names_read_as_destinations():
    for title in ("Train to Lourdes", "Trip to Valencia", "Ferry to Helena", "Flight to Odessa", "Trip to Santiago"):
        for out in _both(title):
            assert out == title, (title, out)
    for title, name in (("Meeting with Helena", "Helena"), ("Lunch with Fatima", "Fatima")):
        for out in _both(title):
            assert name not in out, (title, out)


def test_city_given_names_are_places_only_after_travel_words():
    for title in ("Flight to Milan", "Trip to Sofia, Bulgaria", "Hotel in Geneva", "Weekend in Rio"):
        for out in _both(title):
            assert out == title, (title, out)
    for title, name in (("Sofia Q3 review", "Sofia"), ("Drive to Sofia’s house", "Sofia"),
                        ("Trip to Sofia Lindqvist", "Lindqvist"), ("Trip to Sofia and Erik", "Sofia"),
                        ("Helena Q3 review", "Helena")):
        for out in _both(title):
            assert name not in out, (title, out)


def test_mentions_and_reviewer_lists_protect_people():
    for title, name in (("@Ylvi please review", "Ylvi"), ("@quirin can you check", "quirin"), ("fyi @ylvi", "ylvi"),
                        ("Assigned @Ylvi", "Ylvi"), ("FYI Erik", "Erik"), ("Reviewers: Ylvi, Quirin", "Quirin")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("@here can you", "@channel please read", "@media please", "FYI: New Policy", "CC License",
                  "Reviewers: Frontend, Backend", "@dependabot please rebase"):
        for out in _both(title):
            assert out == title, (title, out)


def test_bullet_separates_title_segments():
    for title, name in (("Erik • WhatsApp", "Erik"), ("Ylvi Brennecke • WhatsApp", "Brennecke"),
                        ("Dinner • Erik • Friday", "Erik"), ("Erik ∙ WhatsApp", "Erik"), ("Erik ｜ WhatsApp", "Erik"),
                        ("Erik ― WhatsApp", "Erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("General • Discord", "Product Updates • Slack", "Apple • Banana • Cherry", "Max • 5 min read"):
        for out in _both(title):
            assert out == title, (title, out)


def test_tagged_single_names_in_chat_apps():
    for title in ("Ylvi (DM) - Acme - Slack", "Ylvi (Guest) | Microsoft Teams"):
        for out in _both(title):
            assert "Ylvi" not in out, (title, out)
    for title in ("General (DM) - Acme - Slack", "Support (External) | Microsoft Teams", "Slackbot (DM) - Acme - Slack"):
        for out in _both(title):
            assert out == title, (title, out)


def test_typing_and_recording_indicators_protect_people():
    for title, names in (("Erik typing…", ("Erik",)), ("Anna schreibt…", ("Anna",)),
                         ("Anna and Erik are typing", ("Anna", "Erik")), ("Sarah is recording audio", ("Sarah",)),
                         ("Ylvi Brennecke typing…", ("Ylvi", "Brennecke"))):
        for out in _both(title):
            assert not any(n in out for n in names), (title, out)
    for title in ("Someone is typing", "Several people are typing", "Zoom is recording", "Google schreibt…"):
        for out in _both(title):
            assert out == title, (title, out)


def test_possessive_brands_stay_readable():
    for title in ("Wendy's", "Wendy's Menu", "Macy's Sale", "Trader Joe's", "Amy's Kitchen", "Anna's Linens",
                  "Denny's - Breakfast"):
        for out in _both(title):
            assert out == title, (title, out)
    for title, name in (("Wendy's Birthday", "Wendy"), ("Anna's notes", "Anna")):
        for out in _both(title):
            assert name not in out, (title, out)


def test_given_name_meeting_titles_protect_the_name():
    for title in ("Erik sync", "Maria 1:1", "Anna Möte", "Sarah Report", "Thomas Update", "Erik Meeting"):
        name = title.split()[0]
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Hope Meeting", "Ruby Meeting", "Mark Review", "Bill Update", "June Report", "Design Review",
                  "Weekly Meeting", "Python Review"):
        for out in _both(title):
            assert out == title, (title, out)


def test_meeting_word_then_given_name_protects_the_name():
    for title, name in (("Meeting Erik", "Erik"), ("Termin Anna", "Anna"), ("Sync - Anna - Zoom", "Anna"),
                        ("Feedback Sarah", "Sarah"), ("Onboarding Maria", "Maria")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Meeting Room", "Update Ruby", "Update Firefox", "Review Paris", "Onboarding Checklist",
                  "Meeting Hope", "Report Card"):
        for out in _both(title):
            assert out == title, (title, out)


def test_lowercase_chat_requests_protect_known_names():
    for title, name in (("ask erik about the budget", "erik"), ("talk to anna tomorrow", "anna"),
                        ("send to erik", "erik"), ("thanks erik", "erik"), ("from anna: budget", "anna")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("ask max", "talk to hope", "from june", "from home", "send to printer", "thank you all"):
        for out in _both(title):
            assert out == title, (title, out)


def test_given_name_before_speech_verb_is_protected():
    for title, name in (("Erik said it is fine", "Erik"), ("anna wrote back", "anna"), ("Anna sagte ja", "Anna"),
                        ("Erik sa ok", "Erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Mark said yes", "Google says no", "Simon says", "Everyone said yes", "Python says hello"):
        for out in _both(title):
            assert out == title, (title, out)


def test_swedish_and_german_chat_requests_protect_known_names():
    for title, name in (("fråga erik om budgeten", "erik"), ("skicka till erik", "erik"), ("sprich mit anna", "anna"),
                        ("mejla erik", "erik"), ("von anna: budget", "anna"), ("påminn erik", "erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("fråga max", "skicka till skrivaren", "von hier", "från början", "von berlin"):
        for out in _both(title):
            assert out == title, (title, out)


def test_lowercase_greetings_protect_known_names():
    for title, name in (("hallo anna", "anna"), ("liebe anna", "anna"), ("kära erik", "erik"), ("moin erik", "erik"),
                        ("hey erik", "erik"), ("god morgon anna", "anna")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("moin zusammen", "hey max", "hallo welt", "liebe grüße", "good morning everyone", "hey there"):
        for out in _both(title):
            assert out == title, (title, out)


def test_lowercase_social_plans_protect_known_names():
    for title, name in (("coffee with anna", "anna"), ("dinner with sarah", "sarah"), ("kaffee mit anna", "anna"),
                        ("mittagessen mit erik", "erik"), ("middag med erik", "erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("coffee with milk", "dinner with friends", "kaffee mit milch", "walk with me", "dinner with hope"):
        for out in _both(title):
            assert out == title, (title, out)


def test_given_name_possessives_are_protected():
    for title, name in (("erik's notes", "erik"), ("anna's birthday", "anna"), ("sarah's slides", "sarah")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("max's notes", "the users' guide", "wendy's menu", "carls jr", "toms shoes", "Mats' bil"):
        for out in _both(title):
            assert out == title, (title, out)


def test_birthday_according_and_one_on_one_cues_protect_names():
    for title, name in (("happy birthday anna", "anna"), ("happy bday erik", "erik"), ("grattis erik", "erik"),
                        ("alles gute zum geburtstag anna", "anna"), ("according to anna", "anna"),
                        ("enligt erik", "erik"), ("1on1 with anna", "anna"), ("1-1 with erik", "erik"),
                        ("According to Ylvi Brennecke", "Brennecke"), ("1on1 with Ylvi Brennecke", "Brennecke")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("happy birthday everyone", "happy birthday to you", "according to plan", "According to Wikipedia",
                  "According to Google Search", "enligt avtal", "grattis sverige", "1on1 notes"):
        for out in _both(title):
            assert out == title, (title, out)


def test_farewell_visit_and_swedish_hr_titles_protect_names():
    for title in ("Farewell Ylvi Brennecke", "Farewell party Ylvi Brennecke", "Avtackning Ylvi Brennecke",
                  "Visit from Ylvi Brennecke", "Besök från Ylvi Brennecke", "Besuch von Ylvi Brennecke",
                  "Lönespec Ylvi Brennecke", "Referenser Ylvi Brennecke", "Arbetsgivarintyg Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out, (title, out)
    for title in ("Farewell Party Planning", "Farewell Tour 2026", "A Farewell To Arms", "Visit from Santa Claus",
                  "Visit From Microsoft Sales", "Lönespec Mars 2026", "Referenser Och Källor"):
        for out in _both(title):
            assert out == title, (title, out)


def test_pickups_parties_and_graduations_protect_known_names():
    for title, name in (("Pick up Anna Lindqvist", "Lindqvist"), ("Skjutsa Erik Berg", "Erik"),
                        ("Abholen Thomas Schneider", "Schneider"), ("Kalas Anna", "Anna"),
                        ("Graduation Sarah", "Sarah"), ("Studentfest Erik Berg", "Erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Pick Up Dry Cleaning", "Hämta Ut Medicin", "Graduation Cap Decoration", "Kalas Inbjudan",
                  "Pick up Kids", "Pick up Groceries"):
        for out in _both(title):
            assert out == title, (title, out)


def test_visits_and_messenger_calls_protect_known_names():
    for title, name in (("hos erik", "erik"), ("bei anna", "anna"), ("treffen mit erik", "erik"),
                        ("träff med anna", "anna"), ("facetime erik", "erik"), ("skype anna", "anna"),
                        ("Skype Anna", "Anna"), ("WhatsApp Erik", "Erik"), ("hos anna berg", "berg")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("hos tandläkaren", "bei bedarf", "hos oss", "whatsapp web", "skype call", "WhatsApp Pay India",
                  "Skype Translator Preview", "WhatsApp Web", "Skype for Business"):
        for out in _both(title):
            assert out == title, (title, out)


def test_notices_starting_with_a_known_name_are_protected():
    for title, name in (("erik joined the call", "erik"), ("anna is online", "anna"), ("erik liked your photo", "erik"),
                        ("anna lindqvist sent you a message", "lindqvist"), ("erik berg mentioned you", "berg"),
                        ("Erik is online", "Erik"), ("anna shared a file", "anna")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("anna also replied to you", "mark joined the call", "bill sent you a reminder", "you joined the call",
                  "github sent you a notification", "Support replied to your ticket", "team shared a file"):
        for out in _both(title):
            assert out == title, (title, out)


def test_known_given_names_as_tags_and_file_name_parts_are_protected():
    for title, name in (("Re: Q3 plan (anna)", "anna"), ("Q3 plan [erik]", "erik"), ("Budget - anna", "anna"),
                        ("erik_cv.pdf", "erik"), ("notes_erik.docx", "erik"), ("cv_anna_2026.pdf", "anna"),
                        ("Slides by anna", "anna"), ("Reviewer: erik", "erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Q3 plan (draft)", "Q3 plan (mark)", "Budget - final", "Budget - april", "data_final.csv",
                  "report_june.pdf", "setup-guide.md", "max_values.csv", "by tomorrow", "by mark", "erik.pdf",
                  "print(anna)", "users[erik]", "anna_karenina.pdf", "romeo_and_juliet.pdf", "Lisa (Anna) - Wikipedia"):
        for out in _both(title):
            assert out == title, (title, out)


def test_swedish_and_german_notices_starting_with_a_known_name_are_protected():
    for title, name in (("erik har skickat ett meddelande", "erik"), ("anna gick med i samtalet", "anna"),
                        ("anna är online", "anna"), ("erik lämnade chatten", "erik"), ("erik hat dich erwähnt", "erik"),
                        ("anna ist online", "anna"), ("anna lindqvist hat dir geschrieben", "lindqvist"),
                        ("Erik har skickat ett meddelande", "Erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("ingen har svarat", "man hat die wahl", "sie hat dir geschrieben", "mark hat dir geschrieben",
                  "Berlin hat die meisten", "Paris ist online", "Stockholm har delat"):
        for out in _both(title):
            assert out == title, (title, out)


def test_shared_activities_protect_names():
    for title, name in (("tennis with erik", "erik"), ("padel med erik", "erik"), ("golf mit anna", "anna"),
                        ("demo with sarah", "sarah"), ("pair programming with anna", "anna"), ("resa med erik", "erik"),
                        ("Demo with Ylvi Brennecke", "Brennecke"), ("Review with Ylvi Brennecke", "Brennecke"),
                        ("Workshop with Ylvi Brennecke", "Brennecke")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Review with Legal Team", "Demo with Google Cloud", "Workshop with Design Thinking", "review with care",
                  "training with weights", "sync with github", "date with destiny", "review with mark"):
        for out in _both(title):
            assert out == title, (title, out)


def test_joined_known_names_and_relatives_are_protected():
    for title, names in (("erik + anna sync", ("erik", "anna")), ("anna x erik", ("anna", "erik")),
                         ("anna/erik catch-up", ("anna", "erik")), ("anna och erik", ("anna", "erik")),
                         ("my wife anna", ("anna",)), ("min fru anna", ("anna",)), ("mein sohn erik", ("erik",)),
                         ("my boss sarah", ("sarah",)), ("Uncle Erik", ("Erik",)), ("Aunt Anna", ("Anna",))):
        for out in _both(title):
            assert not any(name in out for name in names), (title, out)
    for title in ("rose & lily", "max/min", "salt & pepper", "rock and roll", "mark and bill", "anna/anna",
                  "my son", "my partner portal", "my wife mark"):
        for out in _both(title):
            assert out == title, (title, out)


def test_bare_meeting_words_and_to_label_protect_names_in_both_paths():
    for title, name in (("1:1 erik", "erik"), ("lunch anna lindqvist", "lindqvist"), ("dm erik", "erik"),
                        ("möte anna lindqvist", "lindqvist"), ("to: anna lindqvist", "lindqvist"), ("to: erik", "erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("chat history", "call center", "lunch menu", "reply all", "to: all staff", "to: me", "call mark",
                  "go to erik", "1:1 notes"):
        for out in _both(title):
            assert out == title, (title, out)


def test_letters_greetings_messages_and_tickets_protect_names():
    for title in ("Letter to Ylvi Brennecke", "Letter from Ylvi Brennecke", "Email to Ylvi Brennecke",
                  "Message to Ylvi Brennecke", "Grüße an Ylvi Brennecke", "Hälsningar till Ylvi Brennecke",
                  "Mejl från Ylvi Brennecke", "Mail von Ylvi Brennecke", "Brev från Ylvi Brennecke",
                  "Träff med Ylvi Brennecke", "Proposal for Ylvi Brennecke", "Ticket for Ylvi Brennecke",
                  "RIP Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out, (title, out)
    for title in ("Message to All Staff", "Email to Customer Support", "Grüße an Alle", "Mail von Amazon",
                  "Mejl från Skatteverket", "Proposal for New Office", "Ticket for Summer Festival", "Note to Self",
                  "Quote for Kitchen Renovation", "Goodbye Blue Sky", "RIP Windows XP", "Letter to the Editor"):
        for out in _both(title):
            assert out == title, (title, out)


def test_welcomes_goodbyes_congratulations_and_write_to_protect_names():
    for title, name in (("Gratulerar Ylvi Brennecke", "Brennecke"),
                        ("Tschüss Ylvi Brennecke", "Brennecke"), ("Skriv till Ylvi Brennecke", "Brennecke"),
                        ("Möte hos Ylvi Brennecke", "Brennecke"), ("Handläggare Ylvi Brennecke", "Brennecke"),
                        ("welcome erik", "erik"), ("hejdå anna", "anna"), ("congrats erik", "erik"),
                        ("vi ses anna lindqvist", "lindqvist"), ("möte hos anna lindqvist", "lindqvist")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Willkommen Zurück", "Willkommen Bei Amazon", "Gratulerar Sverige", "Skriv till Kundtjänst",
                  "Möte hos Tandläkaren", "welcome back", "welcome page", "see you soon", "congrats team",
                  "welcome to the team", "welcome mark", "bye bill"):
        for out in _both(title):
            assert out == title, (title, out)


def test_work_item_people_cues_protect_names():
    for title in ("Approval from Ylvi Brennecke", "Comments from Ylvi Brennecke",
                  "Update from Ylvi Brennecke", "Questions for Ylvi Brennecke", "Reply from Ylvi Brennecke",
                  "Handover to Ylvi Brennecke", "Delegate to Ylvi Brennecke", "Paid by Ylvi Brennecke",
                  "Refund to Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out, (title, out)
    for title in ("Update from Product Team", "Comments from Legal Team", "Paid by Credit Card",
                  "Invoice from Amazon Web Services", "Forward to Next Step", "Escalate to Tier Two",
                  "Organized by Date Created", "Introduction to Quantum Mechanics", "Intro to Data Science",
                  "Assign to Me", "Rechnung von Deutsche Telekom", "Faktura från Fortum Värme", "Review by Rotten Tomatoes"):
        for out in _both(title):
            assert out == title, (title, out)


def test_lowercase_names_after_event_hr_and_gift_words_are_protected():
    for title, name in (("Gift for erik", "erik"), ("Card for anna lindqvist", "lindqvist"), ("Birthday erik", "erik"),
                        ("Wedding anna lindqvist", "lindqvist"), ("Payslip erik", "erik"), ("Handover to erik", "erik"),
                        ("Letter to anna lindqvist", "lindqvist"), ("Termin mit erik", "erik"), ("Pick up erik", "erik")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("contract renewal", "birthday party", "wedding dress", "funeral home", "pick up groceries",
                  "gift for mom", "card for mark", "letter to santa", "payslip november", "wedding mark"):
        for out in _both(title):
            assert out == title, (title, out)


def test_lowercase_names_after_swedish_and_german_event_words_are_protected():
    for title, name in (("Bröllop erik", "erik"), ("Geburtstag anna lindqvist", "lindqvist"), ("Lönespec erik", "erik"),
                        ("Arbeitsvertrag anna lindqvist", "lindqvist"), ("Hämta erik", "erik"),
                        ("Geschenk für erik", "erik"), ("Tandläkare erik", "erik"), ("Kort till anna", "anna")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("semester planering", "urlaub mallorca", "hämta paket", "rezept für pasta", "kalas inbjudan",
                  "hochzeit berlin", "geburtstag oma", "semester mark", "dop paris"):
        for out in _both(title):
            assert out == title, (title, out)


def test_known_names_before_event_words_and_digit_labels():
    for title, name in (("erik sync", "erik"), ("anna 1:1", "anna"), ("erik birthday", "erik"), ("anna cv", "anna"),
                        ("anna lindqvist sync", "lindqvist"), ("Anna Lindqvist birthday", "Lindqvist")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("sales sync", "team birthday", "mark sync", "april birthday", "anna also sync", "product review"):
        for out in _both(title):
            assert out == title, (title, out)
    for title, label in (("Anna H1 goals", "H1"), ("Erik Q3 review", "Q3"), ("Anna B2B sales", "B2B"),
                         ("Anna Lindqvist Q3", "Q3")):
        for out in _both(title):
            assert label in out, (title, out)


def test_a_label_between_a_name_and_its_meeting_word_keeps_the_name_protected():
    for title, name in (("Ylvi Brennecke Q3 sync", "Brennecke"), ("Ylvi Brennecke H1 1:1", "Brennecke"),
                        ("anna q3 review", "anna")):
        for out in _both(title):
            assert name not in out, (title, out)
    for title in ("Sales Team Q3 sync", "Product Launch Q3 review", "Board Meeting H2 review"):
        for out in _both(title):
            assert out == title, (title, out)


def test_letter_prefix_and_symbol_words_are_not_surname_initials():
    for title in ("Erik C++ course", "Anna C# notes", "Erik F# notes", "Erik T-Mobile contract", "Anna X-Ray results",
                  "Erik U-Bahn", "Anna S-Bahn"):
        for out in _both(title):
            assert out == title, (title, out)
    for title, name in (("Erik B", "Erik"), ("Anna-Lena Berg", "Berg"), ("Jean-Pierre Dubois", "Dubois")):
        for out in _both(title):
            assert name not in out, (title, out)


def test_a_middle_initial_keeps_the_surname_protected():
    for title, name in (("Erik B. Berg", "Berg"), ("Anna M. Lindqvist", "Lindqvist"), ("Meeting with Erik B. Berg", "Berg")):
        for out in _both(title):
            assert name not in out and "PERSON_" in out, (title, out)
    for out in _both("Erik B. The end"):
        assert out.endswith(". The end"), out


def test_personal_publishing_subdomains_in_text_are_protected():
    for title, label in (("anna-lindqvist.github.io", "anna-lindqvist"), ("https://erikberg.substack.com/p/hello", "erikberg"),
                         ("annalindqvist.medium.com", "annalindqvist"), ("ylvi.notion.site/Resume", "ylvi."),
                         ("erik.bsky.social", "erik.")):
        for out in _both(title):
            assert label not in out, (title, out)
    for title in ("docs.github.io", "www.github.io", "pages.github.io", "acme.atlassian.net", "blog.example.com"):
        for out in _both(title):
            assert out == title, (title, out)


def test_names_beside_their_handles_and_personal_links_are_protected():
    for title, hidden in (("Quirin Habermehl (@quirinh)", ("Habermehl", "quirinh")),
                          ("Taylor Swift (@taylorswift13)", ("Swift", "taylorswift13")),
                          ("Ylvi Brennecke - ylvi.carrd.co", ("Brennecke", "ylvi."))):
        for out in _both(title):
            assert not any(h in out for h in hidden), (title, out)
    for title in ("Product Hunt (@producthunt)", "Google Chrome (@googlechrome)", "Visual Studio Code (@code)",
                  "Release Notes - docs.github.io"):
        for out in _both(title):
            assert out == title, (title, out)


def test_instagram_pinterest_and_scholar_profile_titles_hide_the_person():
    for title in ("Ylvi Brennecke (ylvib) • Instagram photos and videos",
                  "Ylvi Brennecke (ylvib) - Profile | Pinterest",
                  "Ylvi Brennecke - Google Scholar"):
        for out in _both(title):
            assert "Ylvi" not in out and "Brennecke" not in out and "ylvib" not in out, out
    for title in ("National Geographic (natgeo) • Instagram photos and videos",
                  "Travel Photography (tp) - Profile | Pinterest",
                  "Machine Learning - Google Scholar"):
        for out in _both(title):
            assert out == title, out


def test_money_transfer_and_profile_cues_hide_the_person():
    for title, name in (("Send money to Ylvi Brennecke", "Brennecke"),
                        ("Request money from Quirin Habermehl", "Habermehl"),
                        ("Pay Erik", "Erik"),
                        ("Profile of Anna Lindqvist", "Lindqvist")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Pay Period Ending", "Profile of Cognitive Function", "Send money to Germany"):
        for out in _both(title):
            assert out == title, out


def test_portfolio_and_personal_site_titles_hide_the_owner():
    for title, name in (("Ylvi Brennecke - Portfolio", "Brennecke"),
                        ("Personal Blog | Quirin Habermehl", "Habermehl"),
                        ("Ylvi Brennecke – Personal Website", "Brennecke")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Product Portfolio - Roadmap", "Portfolio – Brand Identity", "Portfolio - Q3 Planning"):
        for out in _both(title):
            assert out == title, out


def test_payment_and_share_notices_hide_the_sender():
    for title, name in (("Ylvi Brennecke sent you money", "Brennecke"),
                        ("Ylvi Brennecke hat Ihnen eine Datei freigegeben", "Brennecke"),
                        ("Geld senden an Quirin Habermehl", "Habermehl"),
                        ("Message de Erik Berg", "Berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Message de Paris Match", "Message de Bienvenue"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_payment_and_call_back_notes_hide_known_names():
    for title, name in (("venmo erik", "erik"), ("swish till anna lindqvist", "lindqvist"),
                        ("call back erik berg", "berg"), ("text from anna lindqvist", "lindqvist"),
                        ("zurückrufen anna", "anna"), ("pay erik", "erik")):
        for out in _both(title):
            assert name not in out, out
    for title in ("pay rent", "transfer to sweden", "call back later", "pay mark"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_notes_follow_ups_and_visits_hide_known_names():
    for title, name in (("note to erik", "erik"), ("sms till anna", "anna"),
                        ("follow up with erik berg", "berg"), ("visit anna lindqvist", "lindqvist"),
                        ("nachricht an erik", "erik"), ("dejt med anna", "anna")):
        for out in _both(title):
            assert name not in out, out
    for title in ("note to self", "visit paris", "check in with team", "stay with me"):
        for out in _both(title):
            assert out == title, out


def test_call_back_text_and_visit_titles_hide_the_person():
    for title, name in (("Call back Ylvi Brennecke", "Brennecke"), ("SMS till Ylvi Brennecke", "Brennecke"),
                        ("Catch up with Quirin Habermehl", "Habermehl"), ("Text from Quirin Habermehl", "Habermehl"),
                        ("Visit Erik Berg", "Berg"), ("Fest hos Erik", "Erik")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Visit New York", "Note to Legal Team", "Call back Customer Service", "Party at Golden Gate"):
        for out in _both(title):
            assert out == title, out


def test_video_call_and_mail_titles_hide_the_person():
    for title, name in (("Rückruf an Ylvi Brennecke", "Brennecke"), ("Mail till Ylvi Brennecke", "Brennecke"),
                        ("Zoom with Quirin Habermehl", "Habermehl"), ("Videosamtal med Quirin Habermehl", "Habermehl"),
                        ("E-Mail an Ylvi Brennecke", "Brennecke")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Rückruf Produkt Serie", "Meeting with Kundenservice Berlin", "Call with Kundtjänst Stockholm", "Zoom with Product Team",
                  "Mail an Geschäftsführung"):
        for out in _both(title):
            assert out == title, out


def test_leisure_titles_hide_the_person():
    for title, name in (("Afterwork med Ylvi Brennecke", "Brennecke"), ("Kino mit Quirin Habermehl", "Habermehl"),
                        ("Mentorship with Ylvi Brennecke", "Brennecke"), ("Konzert mit Erik Berg", "Berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Konzert mit Berliner Philharmoniker", "Kino mit Freunden", "Drinks med Sales Team"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_leisure_video_and_mail_notes_hide_known_names():
    for title, name in (("afterwork med erik", "erik"), ("kino mit anna lindqvist", "lindqvist"),
                        ("zoom with erik", "erik"), ("mail till anna", "anna"), ("e-mail an erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("kino mit freunden", "zoom with team", "bio med barnen", "e-mail an alle"):
        for out in _both(title):
            assert out == title, out


def test_sport_game_night_and_breakfast_titles_hide_the_person():
    for title, name in (("Segeln mit Ylvi Brennecke", "Brennecke"), ("Spelkväll med Ylvi Brennecke", "Brennecke"),
                        ("Frukost med Quirin Habermehl", "Habermehl"), ("Grillen bei Erik", "Erik"),
                        ("Wandern mit Quirin Habermehl", "Habermehl")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Segeln mit Hamburger Segelclub", "Wandern mit Alpenverein Sektion München", "Wandern mit Hund",
                  "Frukost med Styrelsen"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_sport_and_game_night_notes_hide_known_names():
    for title, name in (("wandern mit erik", "erik"), ("spelkväll med anna lindqvist", "lindqvist"),
                        ("hiking with erik", "erik"), ("segling med anna", "anna")):
        for out in _both(title):
            assert name not in out, out
    for title in ("wandern mit hund", "hiking with friends", "skidor med familjen"):
        for out in _both(title):
            assert out == title, out


def test_lesson_care_and_therapy_titles_hide_the_person():
    for title, name in (("Klavierstunde mit Ylvi Brennecke", "Brennecke"), ("Therapie bei Quirin Habermehl", "Habermehl"),
                        ("Terapi med Ylvi Brennecke", "Brennecke"), ("Barnvakt Ylvi Brennecke", "Brennecke"),
                        ("Frisör hos Quirin Habermehl", "Habermehl")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Friseur bei Salon Schick", "Fahrstunde mit Fahrschule Meyer", "Meeting with Stockholm City",
                  "Call with Berlin Mitte", "Physio bei Praxis Nord", "Rådgivning med Skatteverket"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_lesson_care_and_therapy_notes_hide_known_names():
    for title, name in (("terapi med erik", "erik"), ("nachhilfe mit anna lindqvist", "lindqvist"),
                        ("barnvakt erik", "erik"), ("therapy with anna", "anna"), ("psykolog erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("therapy with dogs", "nachhilfe mit mathe", "babysitter needed", "psykolog online"):
        for out in _both(title):
            assert out == title, out


def test_birthday_retirement_and_farewell_titles_hide_the_person():
    for title, name in (("Födelsedag för Ylvi Brennecke", "Brennecke"), ("Pensionierung von Quirin Habermehl", "Habermehl"),
                        ("Retirement party for Ylvi Brennecke", "Brennecke"), ("Verabschiedung von Quirin Habermehl", "Habermehl")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Verabschiedung von Haushalt 2027", "Retirement Planning for Freelancers", "Födelsedag för Sverige",
                  "Elternabend bei Klasse 3b"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_birthday_and_retirement_notes_hide_known_names():
    for title, name in (("födelsedag för erik", "erik"), ("retirement party for anna lindqvist", "lindqvist"),
                        ("pensionsfest för anna", "anna")):
        for out in _both(title):
            assert name not in out, out
    for title in ("retirement party for everyone", "födelsedag för sverige"):
        for out in _both(title):
            assert out == title, out


def test_memorial_titles_hide_the_person():
    for title, name in (("Zum Gedenken an Ylvi Brennecke", "Brennecke"), ("Dödsruna Quirin Habermehl", "Habermehl"),
                        ("Prayers for Anna Lindqvist", "Lindqvist"), ("Thinking of Erik", "Erik")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Prayers for Paris", "Prayers for Sri Lanka", "Thinking of Moving Abroad", "Zum Gedenken an Opfer"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_memorial_condolence_and_get_well_notes_hide_known_names():
    for title, name in (("rip erik", "erik"), ("beileid an anna lindqvist", "lindqvist"),
                        ("krya på dig erik", "erik"), ("get well soon anna", "anna"), ("gedenken an erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("rip current", "thinking of you", "get well soon card", "prayers for paris"):
        for out in _both(title):
            assert out == title, out


def test_mail_signoffs_and_external_tags_hide_the_person():
    for title in ("Best, Ylvi Brennecke", "Kind regards, Ylvi Brennecke", "Ylvi Brennecke (EXT)",
                  "Ylvi Brennecke [EXT]", "Ylvi Brennecke [External]"):
        for out in _both(title):
            assert "Brennecke" not in out, out
    for title in ("Thanks, Team", "Best, Acme Support", "Marketing Review (External)", "Sales Kickoff (EXT)",
                  "Best Practices"):
        for out in _both(title):
            assert out == title, out


def test_signoff_word_is_not_a_surname():
    for out in _both("Best, Anna Lindqvist"):
        assert out.startswith("Best, ") and "Lindqvist" not in out and "Anna" not in out, out
    for out in _both("Best, Erik"):
        assert out.startswith("Best, ") and "Erik" not in out, out
    for title, name in (("MfG Erik Berg", "Berg"), ("VG Anna", "Anna")):
        for out in _both(title):
            assert name not in out, out
    for title in ("LG Smart TV", "VG Wort Abrechnung", "Best Practices"):
        for out in _both(title):
            assert out == title, out


def test_surname_first_name_takes_a_following_surname():
    for out in _both("Wise, Anna Lindqvist"):
        assert "Lindqvist" not in out and "Anna" not in out and "Wise" not in out, out
    for out in _both("Berg, Erik Q3 review"):
        assert out.endswith(" Q3 review") and "Berg" not in out, out


def test_casual_greetings_hide_known_names():
    for title, name in (("Servus Anna", "Anna"), ("Moin Erik", "Erik"), ("Tjenare Anna Lindqvist", "Lindqvist")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Moin Moin Festival", "Servus TV Mediathek", "Morning Routine", "Moin Kiel Hafen"):
        for out in _both(title):
            assert out == title, out


def test_celebration_titles_hide_the_person():
    for title, name in (("Möhippa för Ylvi Brennecke", "Brennecke"), ("Svensexa för Quirin Habermehl", "Habermehl"),
                        ("Einweihungsparty bei Ylvi Brennecke", "Brennecke"), ("Babyshower för Ylvi Brennecke", "Brennecke"),
                        ("Party for Anna Lindqvist", "Lindqvist")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Party for Socialism Liberation", "Möhippa Planering"):
        for out in _both(title):
            assert out == title, out


def test_graduation_and_name_day_titles_hide_the_person():
    for title, name in (("Graduation party for Ylvi Brennecke", "Brennecke"), ("Abschlussfeier für Quirin Habermehl", "Habermehl"),
                        ("Studentfest för Ylvi Brennecke", "Brennecke"), ("Namnfest för Ylvi Brennecke", "Brennecke"),
                        ("Gender reveal for Ylvi Brennecke", "Brennecke"), ("graduation party for erik", "erik"),
                        ("studentfest för anna lindqvist", "lindqvist"), ("babyshower för anna", "anna")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Graduation party for Class of 2026", "Abschlussfeier von Klasse 10b", "Studentfest för Klass 3B",
                  "studentfest för alla", "möhippa för tjejerna"):
        for out in _both(title):
            assert out == title, out


def test_thanks_to_and_welcome_name_the_person_but_not_places():
    for title, name in (("Congrats to Ylvi Brennecke", "Brennecke"), ("Grattis till Ylvi Brennecke", "Brennecke"),
                        ("Danke an Quirin Habermehl", "Habermehl"), ("Tack till Ylvi Brennecke", "Brennecke"),
                        ("Willkommen Ylvi Brennecke", "Brennecke"), ("Welcome Austin!", "Austin")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Thanks to Deutsche Bahn", "Tack till Region Skåne", "Tack Region Stockholm", "Welcome Berlin",
                  "Välkommen Stockholm", "Willkommen Zuhause", "Välkommen Hem", "Hi Berlin team"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_thanks_to_hide_known_names():
    for title, name in (("danke an erik", "erik"), ("tack till anna lindqvist", "lindqvist"),
                        ("congrats to erik berg", "berg"), ("grattis till anna", "anna")):
        for out in _both(title):
            assert name not in out, out
    for title in ("tack till alla", "thanks to everyone", "thanks to grace and mercy", "grattis till sverige"):
        for out in _both(title):
            assert out == title, out


def test_holiday_titles_hide_the_person():
    for title, name in (("Holiday with Ylvi Brennecke", "Brennecke"), ("Urlaub mit Quirin Habermehl", "Habermehl"),
                        ("Semester med Ylvi Brennecke", "Brennecke"), ("semester med anna lindqvist", "lindqvist"),
                        ("urlaub mit erik", "erik")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Urlaub mit Hund", "Semester med Barnen", "Urlaub mit TUI Cruises", "Vacation with Marriott Bonvoy",
                  "semester med barnen"):
        for out in _both(title):
            assert out == title, out


def test_sleepover_titles_hide_the_person():
    for title, name in (("Sleepover at Ylvi Brennecke's", "Brennecke"), ("Übernachtung bei Quirin Habermehl", "Habermehl"),
                        ("Hemma hos Ylvi Brennecke", "Brennecke"), ("Zu Hause bei Quirin Habermehl", "Habermehl"),
                        ("hemma hos anna", "anna"), ("sleepover at erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Overnight at Holiday Inn", "Övernattning hos Scandic Hotels", "Hemma hos Mig", "Sleepover at Grandma's"):
        for out in _both(title):
            assert out == title, out


def test_hospital_visit_and_care_titles_hide_the_person():
    for title, name in (("Hospital visit Ylvi Brennecke", "Brennecke"), ("Krankenbesuch bei Quirin Habermehl", "Habermehl"),
                        ("Sjukhusbesök hos Ylvi Brennecke", "Brennecke"), ("Gode man för Ylvi Brennecke", "Brennecke"),
                        ("Betreuung für Anna Lindqvist", "Lindqvist"), ("Recept för Erik Berg", "Berg"),
                        ("sjukhusbesök hos anna", "anna"), ("krankenbesuch bei erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Betreuung für Senioren Zuhause", "Recept för Kanelbullar", "Test results for Build Pipeline",
                  "Hospital visit Policy Update", "Krankenbesuch bei Oma"):
        for out in _both(title):
            assert out == title, out


def test_errand_titles_hide_the_person():
    for title, name in (("Babysitting for Ylvi Brennecke", "Brennecke"), ("Umzugshilfe für Quirin Habermehl", "Habermehl"),
                        ("Hundvakt åt Ylvi Brennecke", "Brennecke"), ("Lift from Quirin Habermehl", "Habermehl"),
                        ("Lånat av Ylvi Brennecke", "Brennecke"), ("Verliehen an Quirin Habermehl", "Habermehl"),
                        ("barnvakt hos anna", "anna"), ("borrowed from erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Borrowed from Stadtbibliothek Köln", "Lånat av Biblioteket Malmö", "Skjuts med Uber",
                  "Babysitting for Dummies", "Lift from Ground Floor", "borrowed from the library"):
        for out in _both(title):
            assert out == title, out


def test_school_run_and_practice_titles_hide_the_person():
    for title, name in (("Homework help for Ylvi Brennecke", "Brennecke"), ("Simskola för Ylvi Brennecke", "Brennecke"),
                        ("Lämning av Ylvi Brennecke", "Brennecke"), ("Tutor for Quirin Habermehl", "Habermehl"),
                        ("Fotbollsträning med Ylvi Brennecke", "Brennecke"), ("Fußballtraining mit Erik Berg", "Berg"),
                        ("lämning av anna", "anna"), ("simskola för erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Tennistraining mit Profi Trainer", "Swimming lessons for Adults Beginners", "Tutor for Machine Learning",
                  "Lämning av Paket", "Simskola för Vuxna", "lämning av paket"):
        for out in _both(title):
            assert out == title, out


def test_messenger_conversation_titles_hide_the_person():
    for title, name in (("Telegram: Quirin Habermehl", "Habermehl"), ("Threema: Ylvi Brennecke", "Brennecke"),
                        ("iMessage with Ylvi Brennecke", "Brennecke"), ("WhatsApp chat with Quirin Habermehl", "Habermehl"),
                        ("whatsapp chat with erik", "erik"), ("imessage with anna", "anna"), ("telegram: erik", "erik")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Signal: Safety Numbers", "Telegram: Saved Messages", "Viber: Rakuten Viber", "WhatsApp: Business Account",
                  "iMessage with Apple Support", "telegram: saved messages"):
        for out in _both(title):
            assert out == title, out


def test_chained_lowercase_cues_hide_known_names_in_both_redactors():
    for title, name in (("skype meeting with erik", "erik"), ("text message to erik", "erik"), ("email reply to anna", "anna"),
                        ("lunch meeting with erik", "erik"), ("thanks again erik", "erik"), ("tack igen anna", "anna"),
                        ("danke nochmal erik berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("thanks again everyone", "tack igen alla", "hi again team"):
        for out in _both(title):
            assert out == title, out


def test_regards_passed_on_hide_the_person():
    for title, name in (("Hälsa till Ylvi Brennecke", "Brennecke"), ("Regards to Quirin Habermehl", "Habermehl"),
                        ("Say hi to Ylvi Brennecke", "Brennecke"), ("say hi to anna", "anna"), ("grüße an erik", "erik"),
                        ("hälsa till anna", "anna"), ("love to erik", "erik"), ("chat follow-up with erik berg", "berg"),
                        ("thanks again to anna lindqvist", "lindqvist")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Regards to All Staff", "Hälsa till Familjen", "love to see it", "say hi to everyone", "grüße an alle"):
        for out in _both(title):
            assert out == title, out


def test_gateway_rescans_after_a_rejected_candidate():
    from gateway.plugin_redaction import PublicRedactor

    redactor = PublicRedactor(secret="x" * 32, principal="p")
    for title, name in (("chat sync with erik berg", "berg"), ("meeting check-in with erik berg", "berg"),
                        ("lunch catch-up with erik berg", "berg"), ("call back to anna lindqvist", "lindqvist"),
                        ("email quick-sync with erik berg", "berg")):
        assert name not in redactor.text(title), title
    for title in ("chat sync with team", "meeting check-in with everyone"):
        assert redactor.text(title) == title


def test_cued_particle_names_hide_unknown_people():
    for title, name in (("Meeting with Ylvi von Brennecke", "Brennecke"), ("Chat with Quirin van der Habermehl", "Habermehl"),
                        ("Lunch med Ylvi af Brennecke", "Brennecke"), ("Call with Quirin de la Habermehl", "Habermehl"),
                        ("Telegram: Quirin von Habermehl", "Quirin")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Meeting with Haus der Kunst", "Visit with Museum van Gogh", "Dinner with Hotel zur Post",
                  "Meeting with Universidad de la Habana", "Call with Banco de Chile", "Meeting with Bank of America"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_particle_names_hide_known_people_in_both_redactors():
    for title, name in (("meeting with anna von berg", "berg"), ("chat with erik van der berg", "berg"),
                        ("call with maria de la cruz", "cruz"), ("hej anna von berg", "berg")):
        for out in _both(title):
            assert name not in out, out
    for title in ("trip with everyone to berlin", "chat with the team"):
        for out in _both(title):
            assert out == title, out


def test_greeted_particle_names_stay_whole():
    for title, name in (("Dear Anna von Berg,", "Berg"), ("Hej Ylvi von Brennecke,", "Brennecke"),
                        ("Grattis Quirin af Habermehl!", "Habermehl"), ("Thanks Quirin van Habermehl!", "Habermehl"),
                        ("Hallo Frau von Brennecke", "Brennecke"), ("Liebe Frau von Brennecke", "Brennecke")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Hej Haus der Kunst", "Visit Museum van Gogh", "Vitamin D. Brown", "Pizza Frau von Holle"):
        for out in _both(title):
            assert out == title, out


def test_subject_prefixes_do_not_hide_names_from_redaction():
    for title in ("Re: Ylvi Brennecke - WhatsApp", "AW: Ylvi Brennecke x Quirin Habermehl", "[EXT] Ylvi Brennecke - WhatsApp",
                  "SV: Ylvi Brennecke x Quirin Habermehl", "(2) Ylvi Brennecke x Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Re: Black Friday - WhatsApp", "Re: Coca Cola x Pepsi", "Re: Project Alpha x Beta Team",
                  "(2) Family Group - WhatsApp"):
        for out in _both(title):
            assert out == title, out


def test_subject_prefixes_do_not_hide_names_on_profile_titles():
    for title in ("Re: Quirin Habermehl - Senior Engineer - Acme", "Fwd: Ylvi Brennecke | Product Manager at Acme"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Re: Quarterly Review - Senior Engineer - Acme", "Fwd: Job Offer - Software Engineer"):
        for out in _both(title):
            assert out == title, out


def test_intro_pairs_and_linkedin_posts_hide_names():
    for title in ("Re: Intro: Quirin Habermehl <> Ylvi Brennecke", "Quirin Habermehl's Post | LinkedIn",
                  "Ylvi Brennecke's Recent Activity - LinkedIn"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Washington Post's Post | LinkedIn", "Re: Intro: Acme <> Globex", "Google Cloud's Post | LinkedIn"):
        for out in _both(title):
            assert out == title, out


def test_flowers_and_home_visits_hide_names():
    for title in ("Send flowers to Ylvi Brennecke", "Dinner at Quirin Habermehl's", "Party at Ylvi Brennecke's place",
                  "Blommor till Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Shopping at Trader Joe's", "Flowers for Algernon", "Send flowers to Office", "Flowers for Mothers Day"):
        for out in _both(title):
            assert out == title, out


def test_couple_before_event_word_is_hidden():
    for title in ("Quirin Habermehl & Ylvi Brennecke Wedding",
                  "Ylvi Brennecke and Quirin Habermehl's wedding anniversary"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for out in _both("Ylvi Brennecke and Quirin Habermehl's wedding anniversary"):
        assert "'s wedding anniversary" in out, out
    for title in ("Salt and Pepper Wedding", "Rustic & Boho Wedding", "Black and White Wedding"):
        for out in _both(title):
            assert out == title, out


def test_shorthand_meeting_titles_hide_names():
    for title in ("mtg w/ Ylvi Brennecke", "TC w/ Quirin Habermehl", "Telko mit Ylvi Brennecke",
                  "Möte m. Quirin Habermehl", "f/u with Ylvi Brennecke", "Call w Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Mtg w/ Legal", "Telko mit Vertrieb", "TC with Customer", "Call w Team"):
        for out in _both(title):
            assert out == title, out


def test_bare_care_appointments_hide_names():
    for title in ("Tandläkare Ylvi Brennecke", "Haircut Quirin Habermehl", "Frisör Ylvi Brennecke",
                  "Vaccination Quirin Habermehl", "Intyg Ylvi Brennecke", "Arbetsgivarintyg - Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Vaccination Center", "Optiker Fielmann", "Massage Gun", "Intyg Försäkringskassan",
                  "Zahnarzt Notdienst Berlin"):
        for out in _both(title):
            assert out == title, out


def test_home_evenings_hide_the_host():
    for title in ("Grillen bei Ylvi Brennecke", "Spieleabend bei Quirin Habermehl", "Nachhilfe bei Ylvi Brennecke",
                  "Grillning hos Quirin Habermehl", "Kalas hos Ylvi Brennecke", "Übernachten bei Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Grillen bei Regen", "Nachhilfe bei Schülerhilfe", "Übernachten bei Freunden", "Grillen bei Hitze Tipps"):
        for out in _both(title):
            assert out == title, out


def test_cued_surname_first_names_are_hidden():
    for out in _both("Call with Habermehl, Quirin"):
        assert "Habermehl" not in out and "Quirin" not in out, out
    for out in _both("Re: Lindqvist, Anna - Offer"):
        assert "Lindqvist" not in out, out
    for title in ("Re: Stockholm, Sweden", "Re: Salt, Pepper", "Call with Sales, Marketing", "Re: Budget, Timeline"):
        for out in _both(title):
            assert out == title, out


def test_signature_fields_hide_the_signer():
    for title in ("Unterschrift: Ylvi Brennecke", "Underskrift: Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Unterschrift: ausstehend", "Underskrift: Digital"):
        for out in _both(title):
            assert out == title, out


def test_bare_birthdays_hide_the_person():
    for title in ("Birthday Quirin Habermehl", "Födelsedag Ylvi Brennecke", "Namnsdag Ylvi Brennecke",
                  "Quirin Habermehl birthday", "Ylvi Brennecke 40th birthday", "Quirin Habermehl farewell lunch"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Birthday Party Ideas", "Birthday Paradox", "Birthday Wishes For Friend", "Födelsedag Tårta Recept",
                  "Lunch with Friend", "Company Birthday", "Sales Team farewell lunch"):
        for out in _both(title):
            assert out == title, out


def test_travel_bookings_hide_the_traveller_not_the_destination():
    for title in ("Flight booking - Ylvi Brennecke", "ESTA application: Quirin Habermehl", "Car rental - Quirin Habermehl",
                  "Mietwagen für Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Car rental Los Angeles", "Flight booking - Lufthansa", "Itinerary - Los Angeles",
                  "Boarding pass - San Francisco", "ESTA Official Site", "Hyrbil Arlanda Billig"):
        for out in _both(title):
            assert out == title, out


def test_child_activities_hide_the_child():
    for title in ("Einschulung Quirin Habermehl", "Skolstart Ylvi Brennecke", "Kita Anmeldung Quirin Habermehl",
                  "Sommerlager Ylvi Brennecke", "Ridlektion Quirin Habermehl", "Piano recital Ylvi Brennecke",
                  "Fußballverein Anmeldung Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Anmeldung Wohnsitz Berlin", "Kita Anmeldung München", "Swim lessons near me",
                  "Recital Hall Seattle", "Einschulung Geschenke Ideen"):
        for out in _both(title):
            assert out == title, out


def test_refunds_and_handovers_hide_the_person():
    for title in ("Erstattung an Ylvi Brennecke", "Återbetalning till Quirin Habermehl", "Schlüsselübergabe Ylvi Brennecke",
                  "Move-in inspection - Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Erstattung an Krankenkasse", "Återbetalning till Skatteverket", "Tenant Improvement Allowance",
                  "Mieter Strom Tarif", "Übergabeprotokoll Wohnung Berlin"):
        for out in _both(title):
            assert out == title, out


def test_hr_abbreviation_hides_the_surname_but_friday_stays():
    for out in _both("Hr. Habermehl Rückruf"):
        assert "Habermehl" not in out, out
    for title in ("Mo. Di. Fr. Training", "Fr. Termin Zahnarzt", "HR. Department"):
        for out in _both(title):
            assert out == title, out


def test_vacations_hide_the_person():
    for title in ("Vacation: Quirin Habermehl", "Urlaub Ylvi Brennecke", "Quirin Habermehl - Urlaub", "PTO - Ylvi Brennecke",
                  "Semester: Quirin Habermehl", "Sjuk - Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Urlaub Mallorca Günstig", "Vacation Rentals Florida", "Semester Grekland Kreta", "Sjuk Sköterska Utbildning",
                  "Spring Semester Schedule"):
        for out in _both(title):
            assert out == title, out


def test_english_absence_notes_after_a_name_hide_it():
    for title in ("Ylvi Brennecke sick", "Quirin Habermehl on vacation", "Quirin Habermehl parental leave"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Team sick", "Netflix on vacation", "Feeling sick", "Office closed on holiday"):
        for out in _both(title):
            assert out == title, out


def test_gift_titles_hide_the_recipient():
    for title in ("Present åt Quirin Habermehl", "Weihnachtsgeschenk für Ylvi Brennecke",
                  "Födelsedagspresent till Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Birthday gift: Lego Set", "Weihnachtsgeschenk für Kollegen", "Gift for Him Ideas"):
        for out in _both(title):
            assert out == title, out


def test_pp_and_mfg_hide_the_signer():
    for title in ("p.p. Quirin Habermehl", "MfG Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("MFG Process Engineer", "Mfg Date Code"):
        for out in _both(title):
            assert out == title, out


def test_german_and_swedish_talk_and_chase_verbs_hide_names():
    for title in ("Sprechen mit Quirin Habermehl", "Nachfassen bei Ylvi Brennecke", "Kontakta Quirin Habermehl",
                  "Kontaktieren: Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Sprechen mit Vertrieb", "Kontakta Kundtjänst", "Kontaktieren Sie Uns", "Reden mit Kunden"):
        for out in _both(title):
            assert out == title, out


def test_race_bibs_results_and_personal_training_hide_the_athlete():
    for title in ("Startnummer: Ylvi Brennecke", "Race results - Quirin Habermehl", "Personal trainer Ylvi Brennecke",
                  "PT med Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Startnummer Abholen Berlin", "Race results Boston Marathon", "Personal trainer Near Me", "PT with Team"):
        for out in _both(title):
            assert out == title, out


def test_account_and_profile_pages_hide_the_account_holder():
    for title in ("Kundenkonto Ylvi Brennecke", "Customer account - Quirin Habermehl", "My account - Ylvi Brennecke",
                  "Mitt konto - Quirin Habermehl", "Benutzer: Ylvi Brennecke", "Profil: Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("My account - Settings", "Account: Billing Overview", "User: Admin", "Kundenkonto Erstellen Online",
                  "Account - Sign In", "Profile - Edit Picture"):
        for out in _both(title):
            assert out == title, out


def test_medical_history_hides_the_patient():
    for title in ("Medical history - Ylvi Brennecke", "Krankengeschichte Quirin Habermehl", "Sjukdomshistorik Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Allergies: Peanuts Tree Nuts", "Medical History Museum", "Medical history form PDF"):
        for out in _both(title):
            assert out == title, out


def test_lawsuits_complaints_and_support_hide_the_person():
    for title in ("Lawsuit - Ylvi Brennecke", "Strafanzeige gegen Quirin Habermehl", "Underhåll till Ylvi Brennecke",
                  "Child support - Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Anzeige gegen Unbekannt", "Lawsuit - Apple vs Samsung", "Child support Calculator Online",
                  "Unterhalt für Kinder"):
        for out in _both(title):
            assert out == title, out


def test_tradespeople_before_a_dash_are_hidden():
    for title in ("Plumber - Quirin Habermehl", "Au pair - Ylvi Brennecke", "Snickare: Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Plumber - Emergency Service", "Gardener - Spring Checklist", "Maler - Angebot Wohnzimmer",
                  "Au pair - Visa Requirements"):
        for out in _both(title):
            assert out == title, out


def test_tutors_nannies_and_lessons_hide_the_name():
    for title in ("Nanny - Quirin Habermehl", "Tutor - Ylvi Brennecke", "Piano lesson - Ylvi Brennecke",
                  "Fahrlehrer - Quirin Habermehl", "Driving instructor: Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Tutor - Calculus Notes", "Piano lessons - Price List", "Driving lessons Stockholm"):
        for out in _both(title):
            assert out == title, out


def test_hired_professionals_hide_the_name():
    for title in ("Lawyer - Quirin Habermehl", "Mäklare: Ylvi Brennecke", "Accountant - Quirin Habermehl",
                  "Wedding photographer - Ylvi Brennecke", "Realtor - Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Lawyer - Contract Review Checklist", "Accountant - Tax Return 2025", "Attorney General Opinion",
                  "Landlord - Rent Increase Letter", "Photographer - Portfolio Website"):
        for out in _both(title):
            assert out == title, out


def test_mentors_barbers_and_teacher_meetings_hide_the_name():
    for title in ("Mentor - Quirin Habermehl", "Hairdresser - Ylvi Brennecke", "Barber: Quirin Habermehl",
                  "Teacher meeting - Quirin Habermehl", "Parent-teacher conference - Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Mentor Graphics Release Notes", "Barber Shop Quartet", "Teacher meeting - Agenda",
                  "Barber - Price List"):
        for out in _both(title):
            assert out == title, out


def test_invoices_and_visa_sponsorship_hide_the_person():
    for title in ("Invoice from Ylvi Brennecke", "Visa sponsorship for Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Visa sponsorship for Software Engineers", "Tutor - Software Engineers",
                  "Invoice from Amazon Web Services", "Senior Engineers Sync"):
        for out in _both(title):
            assert out == title, out


def test_coffee_chats_and_at_sign_visits_hide_the_person():
    for title in ("Coffee chat - Quirin Habermehl", "Dinner @ Ylvi Brennecke's", "Party @ Quirin Habermehl's - Saturday"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Coffee chat - Q4 planning",):
        for out in _both(title):
            assert out == title, out


def test_contact_cards_and_payslip_months_hide_the_person():
    for title in ("Quirin Habermehl.vcf", "Ylvi Brennecke.vcf - Downloads", "Payslip_Ylvi_Brennecke_Nov.pdf",
                  "Payslip_Ylvi_Brennecke_November.pdf"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Contacts Export.vcf", "My Contacts.vcf", "Payslip_Template_Nov.pdf"):
        for out in _both(title):
            assert out == title, out


def test_reading_and_route_profiles_hide_the_person():
    for title in ("Quirin Habermehl | Goodreads", "Ylvi Brennecke - Komoot", "Untappd - Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Komoot - Route Planner", "Goodreads | Search", "Letterboxd - Films"):
        for out in _both(title):
            assert out == title, out


def test_shared_by_hides_the_sharer_and_keeps_the_item():
    for title in ("Shared with you by Ylvi Brennecke", "Foton delade av Ylvi Brennecke",
                  "Fotos geteilt von Quirin Habermehl", "Photos shared by Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for out in _both("Photos shared by Quirin Habermehl"):
        assert out.startswith("Photos shared by "), out
    for title in ("Shared with you by Marketing Team", "Kosten geteilt von Projekt Alpha"):
        for out in _both(title):
            assert out == title, out


def test_life_events_hide_the_person():
    for title in ("Ylvi Brennecke's housewarming", "Quirin Habermehl wedding reception", "Ylvi Brennecke's baby shower",
                  "Taufe Ylvi Brennecke", "Retirement of Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Retirement of Legacy Systems", "Summer Wedding", "Taufe - Checkliste", "Planning Graduation"):
        for out in _both(title):
            assert out == title, out


def test_pickups_and_flights_hide_the_traveller():
    for title in ("Airport pickup - Quirin Habermehl", "Flight AY123 - Ylvi Brennecke", "Flug LH2416 - Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Airport pickup - Terminal 2", "Flight AY123 - Delayed", "Flight LH2416 Munich Berlin",
                  "Flight LH2416 - Munich to Berlin"):
        for out in _both(title):
            assert out == title, out


def test_field_trips_and_parent_evenings_hide_the_person():
    for title in ("Field trip consent - Ylvi Brennecke", "Elternabend - Quirin Habermehl", "Elterngespräch - Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Elternabend Klasse 3b", "Elternabend - Neue Schule", "Klassenfahrt: Wien Salzburg",
                  "Field trip consent form template"):
        for out in _both(title):
            assert out == title, out


def test_test_results_hide_the_person_tested():
    for title in ("Covid test result Quirin Habermehl", "PCR test - Ylvi Brennecke", "Corona-Test Ergebnis Quirin Habermehl",
                  "Coronatest Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Covid test result Negative", "PCR Test Kit Instructions", "Covid Test Center Berlin"):
        for out in _both(title):
            assert out == title, out


def test_complaints_about_a_person_hide_them():
    for title in ("Harassment complaint against Quirin Habermehl", "Beschwerde gegen Quirin Habermehl",
                  "Anmälan mot Ylvi Brennecke", "Investigation: Ylvi Brennecke complaint", "Quirin Habermehl grievance"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Complaint against Deutsche Bahn", "Customer Service complaint", "Noise complaint",
                  "Beschwerde gegen Bescheid"):
        for out in _both(title):
            assert out == title, out


def test_neighbours_hide_and_abstract_nouns_are_not_names():
    for title in ("Neighbour - Quirin Habermehl", "Granne: Quirin Habermehl", "Tutor - Ylvi Blankenship"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out and "Blankenship" not in out, out
    for title in ("Lawyer - Contract Termination", "Mentor - Career Development", "Neighbour - Noise Reduction",
                  "Tutor - Exam Preparation", "Neighbour - Noise Issue"):
        for out in _both(title):
            assert out == title, out


def test_service_topics_after_a_person_label_stay_readable():
    for title in ("Dentist - Root Canal", "Babysitter - Tree Removal", "Tutor - Algebra Homework",
                  "Photographer - Wedding Shoot", "Gardener - Hedge Trimming", "Tutor - Khan Academy",
                  "Accountant - Deloitte Sweden", "Realtor - Zillow Listing"):
        for out in _both(title):
            assert out == title, out
    for out in _both("Tutor - Ylvi Brennecke"):
        assert "Brennecke" not in out, out


def test_bracketed_absence_hides_the_person():
    for title in ("Quirin Habermehl (OOO until Monday)", "Ylvi Brennecke (ledig v. 32)"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Team Calendar (OOO)", "Project Phoenix (OOO)", "Release Notes (on leave policy)"):
        for out in _both(title):
            assert out == title, out


def test_reminders_and_german_todos_hide_the_person():
    for title in ("Remind Ylvi Brennecke about invoice", "Quirin Habermehl zurückrufen", "Erinnerung: Ylvi Brennecke anrufen"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Remind Sales Team", "Remind Me Later", "Kunden anrufen", "Paket abholen", "Neue Kunden kontaktieren"):
        for out in _both(title):
            assert out == title, out


def test_romance_and_dutch_birthdays_and_weddings_hide_the_person():
    for title in ("Compleanno di Ylvi Brennecke", "Verjaardag Quirin Habermehl", "Mariage de Ylvi Brennecke",
                  "Boda de Quirin Habermehl", "Matrimonio di Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Anniversaire de mariage", "Compleanno di Roma", "Boda de Ensueño", "Verjaardag Opa"):
        for out in _both(title):
            assert out == title, out


def test_portuguese_polish_and_nordic_events_hide_the_person():
    for title in ("Aniversário de Quirin Habermehl", "Almoço com Ylvi Brennecke", "Urodziny Ylvi Brennecke",
                  "Bursdag Ylvi Brennecke", "Fødselsdag Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Aniversário da Empresa", "Almoço com Clientes", "Urodziny Firmy", "Bursdag Mamma"):
        for out in _both(title):
            assert out == title, out


def test_thank_you_cards_hide_the_recipient():
    for title in ("Thank you note - Ylvi Brennecke", "Tackkort till Ylvi Brennecke", "Dankeskarte Quirin Habermehl",
                  "Dankesbrief an Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Thank you note template", "Dankeskarte - Vorlage", "Dankeskarte Hochzeit Text", "Tackkort Bröllop"):
        for out in _both(title):
            assert out == title, out


def test_property_viewings_hide_the_person():
    for title in ("Apartment viewing - Quirin Habermehl", "Lägenhetsvisning Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("House viewing - Oak Street", "Apartment viewing checklist", "Property viewing Saturday Morning"):
        for out in _both(title):
            assert out == title, out


def test_vet_and_pet_insurance_hide_the_owner():
    for title in ("Vet appointment - Quirin Habermehl", "Pet insurance - Ylvi Brennecke", "Veterinärbesök Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Vet appointment - Bella vaccination", "Pet insurance - Quote Comparison", "Veterinär Akuten Stockholm"):
        for out in _both(title):
            assert out == title, out


def test_expenses_hide_the_employee():
    for title in ("Expenses - Ylvi Brennecke", "Expenses Ylvi Brennecke Q3", "Expense claim Quirin Habermehl",
                  "Spesenabrechnung Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Expenses Travel Berlin", "Expenses Office Supplies", "Expenses Google Ads", "Expenses Q3 Summary"):
        for out in _both(title):
            assert out == title, out


def test_court_bookings_and_tee_times_hide_the_partner():
    for title in ("Tennis court booking - Quirin Habermehl", "Golf tee time with Ylvi Brennecke",
                  "Padel court booking Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Tennis court booking - Court 3", "Tee time with Team", "Tennis court booking Saturday Morning"):
        for out in _both(title):
            assert out == title, out


def test_next_of_kin_hides_the_person():
    for title in ("Next of kin - Quirin Habermehl", "Nödkontakt Quirin Habermehl", "Närmast anhörig: Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Next of kin form", "Next of Kin Policy Update", "Nödkontakt - Blankett"):
        for out in _both(title):
            assert out == title, out


def test_rent_and_deposits_hide_the_tenant():
    for title in ("Rent from Quirin Habermehl", "Miete von Ylvi Brennecke", "Hyra från Quirin Habermehl",
                  "Deposit - Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Deposit - Room 4", "Miete von Wohnung 3", "Deposit Insurance Scheme", "Rent from Airbnb Guests"):
        for out in _both(title):
            assert out == title, out


def test_leaving_celebrations_and_registries_hide_the_person():
    for title in ("Leaving drinks - Quirin Habermehl", "Leaving do - Quirin Habermehl", "Avskedspresent Quirin Habermehl",
                  "Avskedslunch: Ylvi Brennecke", "Ylvi Brennecke's baby shower registry",
                  "Ylvi Brennecke's wedding registry"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Leaving drinks - Friday", "Leaving do - Venue options", "Avskedspresent - förslag",
                  "Amazon's wedding registry", "The Knot's wedding registry", "Leaving card template"):
        for out in _both(title):
            assert out == title, out


def test_lessons_and_training_plans_hide_the_person():
    for title in ("Simskola Ylvi Brennecke", "Pianolektion Ylvi Brennecke", "Fußballtraining Quirin Habermehl",
                  "Fotbollsträning Quirin Habermehl", "Training plan - Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Training plan - Sales Team", "Training plan - Q1 2027", "Training plan - Zone Two",
                  "Fußballtraining Jugend Mannschaft", "Simskola - Schema", "Marathon Training Plan"):
        for out in _both(title):
            assert out == title, out


def test_allergy_medication_and_pickup_forms_hide_the_child():
    for title in ("Allergy form - Ylvi Brennecke", "Medication consent - Ylvi Brennecke", "Allergieformular Ylvi Brennecke",
                  "Allergiformulär Ylvi Brennecke", "Hämtningsfullmakt Quirin Habermehl",
                  "Allergy action plan - Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Allergy form template", "Medication consent - Field Trip", "Allergieformular - Vorlage",
                  "Allergy form - Summer Camp", "Hämtningsfullmakt - blankett"):
        for out in _both(title):
            assert out == title, out


def test_payment_app_colon_titles_hide_the_payee():
    for title in ("PayPal: Ylvi Brennecke", "Revolut: Ylvi Brennecke", "Venmo: Quirin Habermehl", "Swish: Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("PayPal: Checkout", "PayPal: Log in to your account", "Revolut: Account Statement",
                  "Venmo: Transaction History", "Swish: Betalning mottagen", "PayPal: Send Money"):
        for out in _both(title):
            assert out == title, out


def test_memberships_and_library_cards_hide_the_member():
    for title in ("Membership renewal - Quirin Habermehl", "Vereinsbeitrag Ylvi Brennecke", "Medlemsavgift Ylvi Brennecke",
                  "Bibliotheksausweis Ylvi Brennecke", "Membership card - Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Membership renewal - 2027", "Membership renewal - Costco", "Vereinsbeitrag - Übersicht",
                  "Medlemsavgift 2027", "Bibliotheksausweis - Stadtbibliothek", "Membership card - Gold Tier"):
        for out in _both(title):
            assert out == title, out


def test_parking_permits_and_personal_insurance_hide_the_holder():
    for title in ("Parking permit - Ylvi Brennecke", "Parkausweis Ylvi Brennecke", "Parkeringstillstånd Ylvi Brennecke",
                  "Car insurance - Quirin Habermehl", "Life insurance policy - Quirin Habermehl",
                  "Bilförsäkring Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Parking permit - Zone B", "Car insurance - Quotes", "Car insurance - Allianz", "Car insurance - State Farm",
                  "Health insurance - Blue Cross", "Travel insurance - Europe", "Parkausweis - Antrag",
                  "Car insurance - Liberty Mutual"):
        for out in _both(title):
            assert out == title, out


def test_transcripts_and_enrollment_papers_hide_the_student():
    for title in ("Transcript - Ylvi Brennecke", "Academic transcript - Ylvi Brennecke",
                  "Enrollment confirmation - Ylvi Brennecke", "Studieintyg Ylvi Brennecke", "Betygsutdrag Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out, out
    for title in ("Transcript - Meeting notes", "Transcript - Weekly Sync", "Transcript - Q3 Earnings Call",
                  "Transcript - Customer Interview", "Enrollment confirmation - Course 101", "Studieintyg - beställ",
                  "Transcript: All Hands", "Podcast Episode 12"):
        for out in _both(title):
            assert out == title, out


def test_dating_apps_named_dates_and_sleepovers_hide_the_person():
    for title in ("Bumble - Quirin Habermehl", "Hinge: Ylvi Brennecke", "Dinner date - Ylvi Brennecke",
                  "Lunch date - Quirin Habermehl", "Sleepover - Quirin Habermehl", "Spieltreffen mit Quirin Habermehl",
                  "Übernachtungsparty Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Bumble - Settings", "Tinder - Gold", "Hinge - Dating App", "Dinner date - Ideas",
                  "First date - Restaurant", "Coffee date - Tips", "Sleepover checklist", "Sleepover - Packing List",
                  "Spieltreffen mit Freunden"):
        for out in _both(title):
            assert out == title, out


def test_one_on_ones_and_feedback_hide_the_employee():
    for title in ("1:1 notes - Quirin Habermehl", "Peer feedback - Quirin Habermehl", "360 review - Quirin Habermehl",
                  "Skip level - Quirin Habermehl", "Performance calibration - Quirin Habermehl",
                  "One-on-one notes: Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Peer feedback - Template", "Calibration - Engineering", "Calibration - Sensor Readings",
                  "Skip level - Agenda", "1:1 notes - Week 12", "360 review - Leadership Team",
                  "Peer feedback - Product Design"):
        for out in _both(title):
            assert out == title, out


def test_prescription_refills_hide_the_patient():
    for title in ("Prescription refill - Ylvi Brennecke", "Folgerezept Ylvi Brennecke", "Receptförnyelse Ylvi Brennecke",
                  "Prescription renewal: Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Prescription refill - Pharmacy", "Prescription refill - CVS Pharmacy", "Folgerezept - Online bestellen",
                  "Rezept Apfelkuchen"):
        for out in _both(title):
            assert out == title, out


def test_babysitting_and_childcare_enrollment_hide_the_child():
    for title in ("Babysitting - Ylvi Brennecke", "Daycare enrollment - Ylvi Brennecke", "Hort Anmeldung Ylvi Brennecke",
                  "Kindergarten application: Ylvi Brennecke"):
        for out in _both(title):
            assert "Brennecke" not in out, out
    for title in ("Babysitting - Rates", "Daycare enrollment - Fees", "Babysitting jobs near me",
                  "Kindergarten application - Deadline", "Babysitting - Saturday Night", "Hort Anmeldung - Formular"):
        for out in _both(title):
            assert out == title, out


def test_communions_and_naming_ceremonies_hide_the_child():
    for title in ("First communion - Ylvi Brennecke", "Erstkommunion Ylvi Brennecke", "Namngivning Ylvi Brennecke",
                  "Firmung Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("First communion - Dress Ideas", "Erstkommunion - Geschenkideen", "Namngivning - inbjudan",
                  "Kommunion - Termine", "Firmung 2027"):
        for out in _both(title):
            assert out == title, out


def test_interviews_and_offers_hide_the_candidate():
    for title in ("Interview - Quirin Habermehl", "Interview: Ylvi Brennecke", "Take-home assignment - Quirin Habermehl",
                  "Offer approval - Quirin Habermehl"):
        for out in _both(title):
            assert "Brennecke" not in out and "Habermehl" not in out, out
    for title in ("Interview - Product Manager", "Interview - Round 2", "Interview - Senior Backend Engineer",
                  "Offer approval - Workflow", "Take-home assignment - Instructions", "Interview Questions",
                  "Interview - Customer Research", "Interview - Tech Lead Panel"):
        for out in _both(title):
            assert out == title, out


def test_eulogies_and_gift_draws_hide_the_person():
    for title in ("Eulogy for Grandma Quirin - Docs", "Eulogy for Ylvi Brennecke", "Secret Santa - drew Quirin Habermehl",
                  "Secret Santa: got Ylvi Brennecke", "Trauerrede für Opa Quirin", "Minnestal över Farfar Quirin"):
        for out in _both(title):
            assert "Quirin" not in out and "Ylvi" not in out and "Brennecke" not in out, out
    for title in ("Eulogy of a Dream - Album", "Eulogy - Writing Tips", "Secret Santa - drew names",
                  "Secret Santa - got socks", "Secret Santa - Budget Rules"):
        for out in _both(title):
            assert out == title, out


def test_cover_shadowing_orders_and_attendees_hide_the_colleague():
    for title in ("Coverage plan while Quirin Habermehl is out", "Shadowing Quirin Habermehl - Day 2",
                  "Lunch order for Hiro and Amara", "Standup notes (Ylvi Brennecke, Quirin Habermehl)",
                  "Lunch with Hiro", "Sync Varun"):
        for out in _both(title):
            for name in ("Quirin", "Habermehl", "Ylvi", "Brennecke", "Hiro", "Amara", "Varun"):
                assert name not in out, out
    for title in ("Shadowing Effects - Unity", "Shadowing - Language Learning Technique", "Coverage plan while traveling",
                  "Cover for Q3 Report", "Backup for Postgres", "Lunch order for Friday", "Lunch order for Team Offsite",
                  "Standup notes (Sprint 42)", "Retro notes (Q4)", "Coverage for Mobile Devices", "Shadowing Mode in Blender"):
        for out in _both(title):
            assert out == title, out


def test_anniversary_wishes_hide_the_person():
    for title in ("Happy work anniversary Quirin Habermehl", "Happy anniversary Kenta",
                  "Happy 5th work anniversary, Ylvi Brennecke"):
        for out in _both(title):
            for name in ("Quirin", "Habermehl", "Kenta", "Ylvi", "Brennecke"):
                assert name not in out, out
    for title in ("Happy Anniversary Sale - Shop", "Happy anniversary!", "Happy Anniversary Card Templates",
                  "Happy 10th Anniversary to Our Customers"):
        for out in _both(title):
            assert out == title, out


def test_lowercase_titles_with_their_dot_hide_the_person():
    for title in ("Appuntamento dott. Habermehl", "Afspraak dr. Habermehl", "Brief aan dhr. Habermehl",
                  "Lettera avv. Habermehl", "Factuur mevr. Habermehl"):
        for out in _both(title):
            assert "Habermehl" not in out, out
    for title in ("README - prof. tools", "notes: dr. who episodes", "Dr. Martens Boots - Shop"):
        for out in _both(title):
            assert out == title, out


def test_hyphenated_korean_given_names_are_recognised():
    for title in ("Visa interview - Seo-jun Habermehl", "Meeting with Seo-jun Habermehl", "Lunch with Min-jun"):
        for out in _both(title):
            assert "Seo-jun" not in out and "Min-jun" not in out and "Habermehl" not in out, out
    for title in ("Re-run CI - Build", "Co-op Housing - Notes", "Follow-up Tasks", "Check-in - Monday",
                  "Set-up Guide", "Pre-order Status"):
        for out in _both(title):
            assert out == title, out


def test_street_dr_before_an_address_unit_is_not_a_title():
    for title in ("Oak Dr. Suite 200", "123 Main Dr. Apt 4", "Oak dr. Suite 200", "Unit 5, Elm Dr. Apt #12"):
        for out in _both(title):
            assert out == title, out
    for title in ("Dr. Suite Habermehl", "Meeting with Dr. Habermehl, Suite 4"):
        for out in _both(title):
            assert "Habermehl" not in out, out


def test_families_named_by_surname_are_hidden():
    for title in ("Carpool rota - Miller family", "Census form - the Habermehl household",
                  "Thanksgiving with the Habermehl family", "Miller family - Rota"):
        for out in _both(title):
            assert "Habermehl" not in out and "Miller" not in out, out
    for title in ("The Addams Family - Netflix", "Smart Household Devices", "Smart household devices",
                  "Brown family recipes", "Product family overview", "the household chores list", "Royal family news",
                  "Font family - CSS", "Modern Family S03E04", "Family Guy - Hulu", "Google family link"):
        for out in _both(title):
            assert out == title, out


def test_children_named_by_family_surname_are_hidden():
    for title in ("Re: Babysitting for the Okonkwo kids", "School run - the Miller twins",
                  "Birthday party for the Novak girls", "for the Gilmore girls"):
        for out in _both(title):
            assert not any(n in out for n in ("Okonkwo", "Miller", "Novak", "Gilmore")), out
    for title in ("The Smart Kids Club", "The Beastie Boys tribute", "the Jonas boys", "Okonkwo kids - schedule",
                  "the Golden Girls marathon", "the Chosen children", "the Lost boys screening", "All the kids",
                  "Code review for the Backend kids"):
        for out in _both(title):
            assert out == title, out


def test_more_given_names_are_recognised():
    for title, name in (("Payroll correction for Rustam Aliyev", "Rustam"), ("Tutor invoice — Mateus Albuquerque", "Mateus"),
                        ("1:1 notes w/ Henrike", "Henrike"), ("Birthday gift ideas for Grandma Ottilie", "Ottilie"),
                        ("Silke Brandt - Outlook", "Silke"), ("Lunch with Gizem Yilmaz", "Gizem"),
                        ("Grievance filed by Leilani Kealoha", "Leilani"), ("Leave approved for Siosaia Taufa", "Siosaia"),
                        ("Coaching notes - Viliami Fifita", "Viliami")):
        for out in _both(title):
            assert name not in out, out


def test_clergy_titles_and_polish_case_forms_hide_the_name():
    for title, name in (("Notes from Rev. Mbeki's sermon", "Mbeki"), ("Rev Mbeki - notes", "Mbeki"),
                        ("Call with Pastor Habermehl", "Habermehl"),
                        ("Rabbi Cohen - Shabbat", "Cohen"), ("Spotkanie z panią Nowak", "Nowak"),
                        ("Spotkanie z panem Kowalskim", "Kowalskim"), ("list od pana Kowalskiego", "Kowalskiego")):
        for out in _both(title):
            assert name not in out, out
    for title in ("Revision Rev B - PCB", "Rev. C2 drawings", "Rev A drawings", "Pastor Search Committee",
                  "Fr. 12 Dez", "Pana Cotta recipe", "panem et circenses"):
        for out in _both(title):
            assert out == title, out


def test_an_initial_after_a_title_takes_the_surname_with_it():
    for title, name in (("Mr. J. Mbeki", "Mbeki"), ("Rev. J. Mbeki", "Mbeki"), ("Dr. A. Habermehl - Befund", "Habermehl")):
        for out in _both(title):
            assert name not in out, out


def test_vietnamese_names_with_common_middle_names_are_hidden_whole():
    for title, parts in (("Termination notice — Pham Duc Anh", ("Pham", "Duc", "Anh")),
                         ("Le Ngoc Han - contract", ("Ngoc", "Han")), ("Hoang Minh Tuan.pdf", ("Hoang", "Tuan")),
                         ("Meeting with Nguyen Duc Anh at Hanoi office", ("Nguyen", "Anh"))):
        for out in _both(title):
            assert not any(p in out for p in parts), out
    for out in _both("Tran Quoc Pagoda tour"):
        assert out == "Tran Quoc Pagoda tour", out


def test_ethiopian_given_names_are_recognised():
    for title, name in (("Accommodation request - Abebe Bekele", "Abebe"), ("Leave request — Tesfaye Girma", "Girma"),
                        ("Lunch with Hirut", "Hirut")):
        for out in _both(title):
            assert name not in out, out


def test_west_african_and_persian_names_are_recognised():
    for title, names in (("Translation for Mamadou Ba", ("Mamadou",)), ("Fiancé visa: Aïssatou Ndiaye", ("Aïssatou", "Ndiaye")),
                         ("Pregnancy scan — Aminata Coulibaly", ("Aminata", "Coulibaly")),
                         ("Divorce paperwork – Shirin & Kaveh", ("Shirin", "Kaveh")), ("Meeting with Diop", ("Diop",))):
        for out in _both(title):
            assert not any(n in out for n in names), out


def test_southern_african_names_are_recognised():
    for title, names in (("Google Meet - Nkosinathi Zulu", ("Nkosinathi",)), ("Calendar: Lunch w/ Ayanda", ("Ayanda",)),
                         ("Invitation: 1:1 Mpho / Karabo @ Tue", ("Mpho", "Karabo")), ("Meeting with Dlamini", ("Dlamini",))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Botha Street parking", "Nkosi Sikelel' iAfrika"):
        for out in _both(title):
            assert out == title, out


def test_file_stems_hide_a_given_name_with_an_unlisted_surname():
    for title, names in (("Dropbox - Medical_Report_Ewa_Nowicka.pdf", ("Ewa", "Nowicka")),
                         ("ID_scan_Fatima_Zahra.jpg", ("Fatima", "Zahra")), ("Report_Ewa_Nowicka_v2.pdf", ("Nowicka",))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Victoria_Falls.jpg", "Trip_Victoria_Falls.jpg", "Q3_Report_Final_Draft.docx", "Logo_Anna_Bold.svg",
                  "Team_Lisa_Backend.xlsx", "Photo_Rose_Garden.jpg", "Meeting_Notes_Mark_Down.md",
                  "Release_Notes_Max_Version.txt", "IMG_Anna_Beach.jpg", "Budget_Paris_Trip.xlsx"):
        for out in _both(title):
            assert out == title, out


def test_thai_indonesian_and_malay_names_are_recognised():
    for title, names in (("Napat Srisuk - Leave form", ("Napat", "Srisuk")), ("Dewi Lestari appraisal", ("Dewi", "Lestari")),
                         ("Budi Santoso - KTP scan", ("Budi", "Santoso")),
                         ("Siti Nurhaliza binti Tarudin", ("Siti", "Tarudin"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Indah Water bill", "Halim Airport transfer", "Kusuma Hotel booking"):
        for out in _both(title):
            assert out == title, out


def test_greek_and_estonian_names_are_recognised():
    for title, names in (("Meeting notes - Giorgos Papadopoulos", ("Giorgos", "Papadopoulos")),
                         ("Re: Kaarel Tamm budget", ("Kaarel", "Tamm")), ("Call with Toomas Ilves", ("Toomas", "Ilves")),
                         ("Yiannis Makris - 1:1", ("Yiannis", "Makris"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Tamm Street office move", "Ilves Fund quarterly", "Koppel valve order"):
        for out in _both(title):
            assert out == title, out


def test_caucasus_baltic_and_slavic_names_are_recognised():
    for title, names in (("Notes - Giorgi Beridze", ("Giorgi", "Beridze")),
                         ("Re: Anahit Grigoryan contract", ("Anahit", "Grigoryan")),
                         ("Draft for Gintarė Kazlauskienė", ("Gintarė", "Kazlauskienė")), ("Feedback Ilze Ozola", ("Ilze", "Ozola")),
                         ("Meeting Matej Horváth", ("Matej", "Horváth")), ("Re: Žiga Novak", ("Žiga", "Novak")),
                         ("Re: Siarhei Lukashevich", ("Siarhei", "Lukashevich"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Tamar Bridge toll receipt", "River Tamar walk", "Tigran Hotel booking", "Hayk Square map"):
        for out in _both(title):
            assert out == title, out


def test_ghanaian_and_kenyan_names_are_recognised():
    for title, names in (("Meeting Juma Mwangi", ("Juma", "Mwangi")), ("Wambui Kariuki - payslip", ("Wambui", "Kariuki")),
                         ("Draft for Achieng Atieno", ("Achieng", "Atieno")), ("Invoice from Ama Owusu", ("Owusu",))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Juma mosque visit", "Mutua Madrid Open"):
        for out in _both(title):
            assert out == title, out


def test_south_asian_regional_names_are_recognised():
    for title, names in (("Meeting Dilshan Perera", ("Dilshan", "Perera")), ("Feedback Bishnu Shrestha", ("Bishnu", "Shrestha")),
                         ("Notes - Tanvir Rahman", ("Tanvir", "Rahman")), ("Draft for Venkatesh Reddy", ("Venkatesh", "Reddy")),
                         ("Re: Gurpreet Singh Sandhu", ("Gurpreet", "Sandhu")),
                         ("Draft for Thilini Wickramasinghe", ("Thilini", "Wickramasinghe"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Pemba Island ferry", "Sherpa guide booking", "Perera Bakery order", "Prakash Studio rental"):
        for out in _both(title):
            assert out == title, out


def test_nigerian_filipino_and_indigenous_american_names_are_recognised():
    for title, names in (("Notes - Babatunde Adeyemi", ("Babatunde", "Adeyemi")),
                         ("Meeting Maricel Bautista", ("Maricel", "Bautista")), ("Re: Aiyana Yazzie", ("Aiyana", "Yazzie")),
                         ("Re: Yupanqui Mamani", ("Yupanqui", "Mamani")), ("Draft for Xochitl Huanca", ("Xochitl", "Huanca")),
                         ("Re: Tiihu Ngata", ("Tiihu", "Ngata"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Quispe Street office", "Manalo Bridge traffic", "Jericho Road clinic", "Xochitl festival tickets"):
        for out in _both(title):
            assert out == title, out


def test_pacific_islander_names_are_recognised():
    for title, names in (("Notes - Akanesi Tupou", ("Akanesi", "Tupou")), ("Meeting Salote Kaufusi", ("Salote", "Kaufusi")),
                         ("Re: Iosefa Lealaiauloto", ("Iosefa", "Lealaiauloto")), ("Draft for Teuila Matagi", ("Teuila", "Matagi")),
                         ("Re: Siosaia Fifita", ("Siosaia", "Fifita")), ("Feedback Wiremu Tipene", ("Wiremu", "Tipene"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Tupou College tour", "Kealoha Park run", "Malia Bay hotel", "Fonoti Street office", "Pita bread recipe"):
        for out in _both(title):
            assert out == title, out


def test_central_asian_and_mongolian_names_are_recognised():
    for title, names in (("Notes - Batbayar Gankhuyag", ("Batbayar", "Gankhuyag")),
                         ("Meeting Gulmira Dzhumabaeva", ("Gulmira", "Dzhumabaeva")), ("Re: Sherzod Rakhimov", ("Sherzod", "Rakhimov")),
                         ("Draft for Saltanat Mukanova", ("Saltanat", "Mukanova")),
                         ("Feedback Oyunchimeg Batsaikhan", ("Oyunchimeg", "Batsaikhan"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Bolat Street office", "Dorj Hotel booking"):
        for out in _both(title):
            assert out == title, out


def test_icelandic_finnish_and_hungarian_names_are_recognised():
    from server.contextual_redaction import _fold

    assert _fold("guðrún") == "gudrun" and _fold("þórdís") == "thordis" and _fold("Eyþór") == "Eythor"
    for title, names in (("Notes - Guðrún Jónsdóttir", ("Guðrún", "Jónsdóttir")),
                         ("Meeting Þórdís Helgadóttir", ("Þórdís", "Helgadóttir")), ("Re: Eyþór Stefánsson", ("Eyþór", "Stefánsson")),
                         ("Draft for Iida Hämäläinen", ("Iida", "Hämäläinen")), ("Feedback Csilla Horváth", ("Csilla", "Horváth")),
                         ("Re: Joonas Koskinen", ("Joonas", "Koskinen"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Góður fundur", "Þingvellir trip plan", "Reykjavík office move", "Snorri Sturluson museum"):
        for out in _both(title):
            assert out == title, out


def test_maghrebi_and_haitian_names_are_recognised():
    for title, names in (("Notes - Meriem Bouazza", ("Meriem", "Bouazza")), ("Meeting Yacine Boudiaf", ("Yacine", "Boudiaf")),
                         ("Re: Guerline Exantus", ("Guerline", "Exantus")), ("Draft for Mackenson Dorvil", ("Mackenson", "Dorvil")),
                         ("Re: Jean-Baptiste Pierre-Louis", ("Baptiste", "Louis")), ("Re: Imane Chraibi", ("Imane", "Chraibi"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Vacances de la Toussaint", "Saint-Jean-Baptiste parade", "Etienne Street office", "Celestin Hotel booking"):
        for out in _both(title):
            assert out == title, out


def test_kurdish_and_afghan_names_are_recognised():
    for title, names in (("Notes - Rojda Barzani", ("Rojda", "Barzani")), ("Meeting Gulalai Wardak", ("Gulalai", "Wardak")),
                         ("Re: Hamidullah Ahmadzai", ("Hamidullah", "Ahmadzai")), ("Draft for Nilofar Bayat", ("Nilofar", "Bayat")),
                         ("Feedback Shvan Talabani", ("Shvan", "Talabani")), ("Re: Mursal Hotak", ("Mursal", "Hotak"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Wardak province report", "Durrani Street office", "Avesta reading group", "Hotak dynasty lecture"):
        for out in _both(title):
            assert out == title, out


def test_khmer_and_lao_names_are_recognised():
    for title, names in (("Notes - Sokha Chann", ("Sokha", "Chann")), ("Meeting Bopha Chea", ("Bopha", "Chea")),
                         ("Re: Souksavanh Phommachanh", ("Souksavanh", "Phommachanh")),
                         ("Draft for Thandar Aung", ("Thandar", "Aung")), ("Feedback Vannak Heng", ("Vannak", "Heng")),
                         ("Re: Rithy Pich", ("Rithy", "Pich"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Sok Street office", "Keo Hotel booking", "Heng Long rice order", "Aung San Road office"):
        for out in _both(title):
            assert out == title, out


def test_basque_catalan_and_galician_names_are_recognised():
    for title, names in (("Notes - Itziar Etxeberria", ("Itziar", "Etxeberria")), ("Meeting Iñaki Arrieta", ("Iñaki", "Arrieta")),
                         ("Re: Jordi Casals", ("Jordi", "Casals")), ("Draft for Núria Soler", ("Núria", "Soler")),
                         ("Feedback Uxía Seoane", ("Uxía", "Seoane")), ("Re: Amaia Larrañaga", ("Amaia", "Larrañaga"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Montserrat day trip", "Pau train tickets", "Serra da Estrela hike", "Ferrer Street office"):
        for out in _both(title):
            assert out == title, out


def test_malagasy_and_lusophone_names_are_recognised():
    for title, names in (("Notes - Rindra Rakotomalala", ("Rindra", "Rakotomalala")),
                         ("Meeting Fanja Razafindrakoto", ("Fanja", "Razafindrakoto")), ("Re: Odair Semedo", ("Odair", "Semedo")),
                         ("Draft for Djamila Tavares", ("Djamila", "Tavares")), ("Feedback Kleber Medeiros", ("Kleber", "Medeiros")),
                         ("Re: Joelma Siqueira", ("Joelma", "Siqueira"))):
        for out in _both(title):
            assert not any(n in out for n in names), out
    for title in ("Albuquerque office move", "Monteiro Street office", "Tavares beach trip", "Fortes market visit"):
        for out in _both(title):
            assert out == title, out


def test_spacing_invisible_and_width_variants_do_not_hide_names():
    import unicodedata

    from shared.core.browser_title_privacy import protect_titles_at_rest

    variants = ("Offer for Anna\u00a0Svensson", "Offer for Anna\tSvensson", "Offer for Anna  Svensson",
                "Offer for Anna\u2009Svensson", "Offer for Anna\u3000Svensson", "Offer for An\u200bna Svensson",
                "Offer for \uff21\uff4e\uff4e\uff41 \uff33\uff56\uff45\uff4e\uff53\uff53\uff4f\uff4e",
                unicodedata.normalize("NFD", "Offer for Björn Jönsson"))
    for title in variants:
        for out in _both(title):
            assert "PERSON_" in out and not any(n in out for n in ("Svens", "Anna", "\uff21", "nsson")), (title, out)
        stored = protect_titles_at_rest({"app": "Microsoft Word", "window_title": title})["window_title"]
        assert stored.startswith("Offer for PERSON_"), (title, stored)
    # Nothing to hide: kept exactly as typed, odd spacing and all.
    for title in ("Budget\u00a0\u00a0Q3  draft", "Release\tnotes", "\uff32\uff45\uff50\uff4f\uff52\uff54 draft",
                  "    indented code line"):
        for out in _both(title):
            assert out == title, (title, out)
