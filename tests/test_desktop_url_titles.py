"""Desktop browser window titles that are really the page URL get URL masking.

Before a page sets its title, browsers show the raw URL as the window title.
The extension path masked that; the desktop collector path stored it verbatim,
so running both sensors undid the extension's masking.
"""
from __future__ import annotations

import json
import re

import pytest

from shared.core.browser_privacy import mask_url_shaped_title
from shared.core import browser_title_privacy as btp
from test_title_protection_v0108 import _run
from token_text import plain


def _untok(text):
    """Hide tokens: their digests are random hex and can contain short digit runs by chance."""
    import re
    return re.sub(r"\b[A-Z][A-Z_]*_[0-9A-F]{6,10}\b", "TOKEN", text)


@pytest.mark.parametrize("title,expected", [
    ("acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan?focusedCommentId=9 - Google Chrome",
     "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title - Google Chrome"),
    ("https://app.example.com/reset?token=8f3a9c2e1b7d4f6a0c5e - Google Chrome", "app.example.com/reset - Google Chrome"),
    ("www.linkedin.com/in/anna-svensson-123/ — Microsoft Edge", "www.linkedin.com/in/:id/ — Microsoft Edge"),
    ("http://localhost.test:8080/admin#tab - Firefox", "localhost.test/admin - Firefox"),
])
def test_url_shaped_titles_are_masked(title, expected):
    assert mask_url_shaped_title(title) == expected


@pytest.mark.parametrize("title", [
    "Q4 plan - Google Docs - Google Chrome", "report.pdf - Google Chrome", "example.com",
    "Inbox (3) - jane@acme.com - Gmail", "Re: v2.1/v2.2 rollout - Outlook", "",
    "ASP.NET/Core - Google Chrome", "Vue.js/Nuxt - Google Chrome",
])
def test_real_titles_are_kept(title):
    assert mask_url_shaped_title(title) == title


def test_rich_mode_keeps_provider_path_but_drops_query():
    title = "acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan?x=1 - Google Chrome"
    assert mask_url_shaped_title(title, minimize=False) == "acme.atlassian.net/wiki/spaces/HR/pages/:id/Layoff+Plan - Google Chrome"


def test_url_titles_are_masked_in_every_app_and_profile_is_honoured(tmp_path, monkeypatch):
    import server.browser_signal_settings as settings
    path = tmp_path / "browser_signal_settings.json"
    monkeypatch.setattr(settings, "SETTINGS_PATH", path)
    btp._SETTINGS_CACHE.clear()
    url_title = "acme.atlassian.net/wiki/spaces/HR/pages/123456789/Plan - Google Chrome"

    def stored(app):
        return btp.protect_titles_at_rest({"source": "desktop", "app": app, "window_title": url_title,
                                           "event_type": "app_focus", "metadata": {}})["window_title"]

    # URLs inside any app's title get provider masking (desktop apps too).
    assert stored("Notepad") == "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title - Google Chrome"
    assert stored("Google Chrome") == "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title - Google Chrome"
    saved = settings.save_settings(settings.PROFILES["rich_enterprise"])
    assert saved["business_object_references"] and saved["resource_reference_locators"]
    assert stored("Google Chrome") == "acme.atlassian.net/wiki/spaces/HR/pages/:id/Plan - Google Chrome"
    assert stored("Notepad") == "acme.atlassian.net/wiki/spaces/HR/pages/:id/Plan - Google Chrome"


def test_stored_desktop_url_titles_are_reprotected_on_upgrade(tmp_path):
    _run(r'''
with connect() as c:
    c.execute("INSERT INTO events(event_id, observed_at, device_id, session_id, app, window_title, event_type, duration_seconds, metadata_json)"
              " VALUES ('old', ?, 'd', 's', 'Google Chrome', 'acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan?focusedCommentId=9 - Google Chrome', 'focus_span', 60, '{}')", (base.isoformat(),))
assert protect_existing_titles() == 1
title, meta = stored("old")
assert title == "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title - Google Chrome", title
with connect() as c:
    blob = json.dumps([dict(r) for r in c.execute("SELECT * FROM normalized_events").fetchall()])
for leak in ("Layoff", "123456789", "focusedCommentId", "/HR/"):
    assert leak not in blob and leak not in title, leak
''', tmp_path)


def test_link_url_paths_get_personal_details_tokenized_at_rest():
    event = {"source": "browser", "app": "Google Chrome", "window_title": "Calendar", "event_type": "browser_click",
             "metadata": {"page": {"hostname": "cal.example.com", "pathname": "/", "title": "Calendar"},
                          "target": {"label": "Open", "href": "https://cal.example.com/share/anna.svensson@acme.com/calendar"},
                          "frame_url": "https://x.example.com/search/19850312-1234",
                          "resource_reference": {"resource_ref": "owg:r:" + "a" * 32}}}
    once = btp.protect_titles_at_rest(event)
    meta = once["metadata"]
    assert "anna.svensson" not in json.dumps(meta) and "19850312" not in json.dumps(meta)
    assert meta["target"]["href"].startswith("https://cal.example.com/share/EMAIL_")
    assert meta["resource_reference"] == {"resource_ref": "owg:r:" + "a" * 32}
    assert btp.protect_titles_at_rest(once)["metadata"] == meta  # idempotent



def test_title_migration_reprotects_rows_whose_only_change_is_a_link_url(tmp_path):
    _run(r'''
meta = {"page": {"hostname": "x.example.com", "pathname": "/", "title": "Search"},
        "frame_url": "https://x.example.com/search/19850312-1234"}
with connect() as c:
    c.execute("INSERT INTO events(event_id, observed_at, device_id, session_id, app, window_title, event_type, duration_seconds, metadata_json)"
              " VALUES ('old', ?, 'd', 's', 'Google Chrome', 'Search', 'browser_navigation', 1, ?)", (base.isoformat(), json.dumps(meta)))
assert protect_existing_titles() == 1
title, stored_meta = stored("old")
assert "19850312" not in json.dumps(stored_meta), stored_meta
''', tmp_path)


def test_us_social_security_numbers_are_tokenized_in_titles():
    from shared.core.sensitive_identifiers import redact_sensitive_identifiers as redact

    out = redact("W-2 for SSN 123-45-6789")
    assert "123-45-6789" not in out and "SENSITIVE_NUMBER_" in out
    # Never-issued ranges, dates and phone numbers stay readable.
    for text in ("000-12-3456", "666-12-3456", "912-34-5678", "2026-12-07", "555-123-4567", "123-45-6789-01"):
        assert redact(text) == text


def test_at_handles_are_tokenized_in_browser_titles_only():
    from shared.core.browser_title_privacy import protect_titles_at_rest

    def title(app, text):
        return protect_titles_at_rest({"app": app, "window_title": text, "metadata": {}})["window_title"]

    out = title("Google Chrome", "Jane Doe (@janedoe) / X")
    assert "janedoe" not in out.casefold() and "@PERSON_" in out
    assert "Jane-Doe-7" not in title("Safari", "Venmo - @Jane-Doe-7")
    # Package scopes, email addresses and code in desktop titles are not handles.
    assert title("Google Chrome", "@types/node - npm") == "@types/node - npm"
    assert "@" not in title("Google Chrome", "mail jane@acme.com")
    assert title("Code", "Foo.java @Override") == "Foo.java @Override"
    out = protect_titles_at_rest({"app": "Google Chrome", "window_title": "",
                                  "metadata": {"page": {"title": "@janedoe on Instagram"}}})
    assert "janedoe" not in out["metadata"]["page"]["title"]


def test_urls_inside_titles_are_masked_for_browser_and_desktop_apps():
    from shared.core.browser_title_privacy import protect_titles_at_rest

    leaky = "Shared: https://acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff-Plan?token=abc#c1"
    for app in ("Google Chrome", "Slack", "Microsoft Outlook"):
        out = protect_titles_at_rest({"app": app, "window_title": leaky, "metadata": {}})["window_title"]
        for leak in ("Layoff", "123456789", "/HR/", "token", "#c1"):
            assert leak not in plain(out), (app, leak)
        assert "https://acme.atlassian.net/wiki/spaces/:space/pages/:id/:title" in out
        assert protect_titles_at_rest({"app": app, "window_title": out, "metadata": {}})["window_title"] == out


def test_scheme_less_urls_inside_titles_are_masked_and_code_paths_are_not():
    from shared.core.browser_title_privacy import protect_titles_at_rest

    def title(text):
        return protect_titles_at_rest({"app": "Slack", "window_title": text, "metadata": {}})["window_title"]

    out = title("See acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff-Plan - Slack")
    assert out == "See acme.atlassian.net/wiki/spaces/:space/pages/:id/:title - Slack"
    assert title("Meet at www.google.com/maps/place/123+Main+St") == "Meet at www.google.com/maps/place/:location"
    for unchanged in ("Notes on ASP.NET/Core and node.js/v18", "path src/app/main.py", "Q3 plan 2026/12/07"):
        assert title(unchanged) == unchanged


def test_nordic_and_uk_national_identity_numbers_are_tokenized():
    from shared.core.sensitive_identifiers import redact_sensitive_identifiers as redact

    for text, raw in (("Fødselsnummer 01017012181", "01017012181"), ("Ola Nordmann 010170 12181", "010170 12181"),
                      ("Henkilötunnus 131052-308T", "131052-308T"), ("NINO AB123456C", "AB123456C")):
        out = redact(text)
        assert raw not in out and "SENSITIVE_NUMBER_" in out, out
    # Failed check digits, invalid prefixes and plain numbers stay readable.
    for text in ("invoice 01017012345", "Matti 131052-308U", "ref GB123456A", "Order 12345678901"):
        assert redact(text) == text
    # A labelled UK mobile is a phone number, not a national identity number.
    assert redact("tel 07700900123").startswith("tel PHONE_")


def test_labelled_national_identity_numbers_are_tokenized_without_eating_words():
    from shared.core.sensitive_identifiers import redact_sensitive_identifiers as redact

    cases = {
        "BSN 123456782 approved": ("123456782", " approved"),
        "Steuer-ID 12 345 678 901 bitte": ("678 901", " bitte"),
        "Codice fiscale RSSMRA85T10A562S ok": ("RSSMRA85T10A562S", " ok"),
        "passport number X1234567 expires": ("X1234567", " expires"),
        "DNI 12345678Z": ("12345678Z", ""),
    }
    for text, (raw, tail) in cases.items():
        out = redact(text)
        assert raw not in out and "SENSITIVE_NUMBER_" in out and out.endswith(tail), out
    for text in ("dni form", "passport photo", "TIN can lid", "national id card renewal"):
        assert redact(text) == text


def test_labelled_and_unlabelled_identity_numbers_share_one_token():
    from shared.core.sensitive_identifiers import redact_sensitive_identifiers as redact

    for labelled, plain in (("SSN 123-45-6789", "id 123-45-6789"), ("NINO AB 12 34 56 C", "ref AB123456C"),
                            ("Fødselsnummer 010170 12181", "x 01017012181")):
        assert redact(labelled).split()[-1] == redact(plain).split()[-1]


def test_phone_numbers_with_area_codes_and_international_prefixes_are_whole_tokens():
    from shared.core.browser_title_privacy import protect_text

    for text, digits in (("Ring 070-123 45 67", "070"), ("Tel: 08-123 456 78", "08-"),
                         ("WhatsApp +4790012345", "+"), ("Fax 0049 30 12345678", "0049")):
        out = protect_text(text)
        assert "PHONE_" in out and digits not in _untok(out), out
    for text in ("Order 2026-12-07 #12345", "Version 10.2.3.4", "invoice 0001-2345", "Room 4.12 at 14:30"):
        assert protect_text(text) == text


import pytest as _pytest


@_pytest.mark.parametrize("app", ["Slack", "Microsoft Teams", "Discord", "Microsoft Outlook", "Mail"])
def test_handles_in_chat_and_mail_desktop_titles_are_masked(app):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": app, "window_title": "DM: @erik.lindqvist"})
    assert "erik" not in out["window_title"].casefold()
    assert out["window_title"].startswith("DM: @")


@_pytest.mark.parametrize("app,title", [
    ("Code", "@Override Foo.java"), ("IntelliJ IDEA", "@types/node - package.json"),
])
def test_handles_in_editor_titles_are_kept(app, title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": app, "window_title": title})
    assert "@Override" in out["window_title"] or "@types" in out["window_title"]


@_pytest.mark.parametrize("title,kept", [
    ("Medical_Records_John_Smith.pdf", "Medical_Records_"),
    ("Medical-Records-John-Smith.pdf", "Medical-Records-"),
    ("John_Smith_CV.docx", "_CV.docx"),
])
def test_names_joined_by_underscores_or_dashes_are_tokenized(title, kept):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]
    assert "Smith" not in out and "John" not in out
    assert kept in out


@_pytest.mark.parametrize("title", [
    "Q3_Sales_Forecast.xlsx", "Project_Phoenix_Roadmap.pptx", "snake_case_name.py",
    "fix-login-bug - repo - Visual Studio Code", "Finance_Budget_2025.xlsx",
])
def test_joined_words_without_names_stay_as_written(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("title,name", [
    ("Offer Letter Priya Raman", "Priya"), ("Notes Siobhan Kelly", "Siobhan"),
    ("Notes Kwame Mensah", "Kwame"), ("Notes Arjun Patel", "Arjun"),
])
def test_common_given_names_from_the_supplement_are_tokenized(title, name):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert name not in protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]


def test_name_supplement_holds_no_ambiguous_words():
    from server.contextual_redaction import AMBIGUOUS_NAMES, STOPWORDS, _load_names
    extra = _load_names("first_names_supplement.txt")
    assert extra and not (extra & set(AMBIGUOUS_NAMES)) and not (extra & set(STOPWORDS))


def test_call_before_a_name_is_not_taken_as_a_surname():
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": "Finder", "window_title": "Call Oluwaseun Adeyemi"})["window_title"]
    assert out.startswith("Call PERSON_") and "Adeyemi" not in out


@_pytest.mark.parametrize("title,name", [("Hiroshi Tanaka review", "Tanaka"), ("Sync Joao Silva", "Joao")])
def test_supplement_surnames_and_given_names_are_tokenized(title, name):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert name not in protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]


def test_surname_supplement_holds_no_ambiguous_words():
    from server.contextual_redaction import AMBIGUOUS_NAMES, STOPWORDS, _load_names
    extra = _load_names("surnames_supplement.txt")
    assert extra and not (extra & set(AMBIGUOUS_NAMES)) and not (extra & set(STOPWORDS))


@_pytest.mark.parametrize("title,secret", [
    ("DOB 1985-03-14 - Patient chart", "1985-03-14"), ("Born 14/03/1985", "1985"),
    ("VIN 1HGCM82633A004352", "1HGCM"), ("MRN 00123456 - Epic", "00123456"),
    ("Routing 021000021 Acct 123456789", "021000021"), ("Routing 021000021 Acct 123456789", "123456789"),
    ("Account no. 12345678", "12345678"), ("Acct. no. 98765432", "98765432"),
])
def test_birth_dates_record_numbers_vins_and_accounts_are_tokenized(title, secret):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert secret not in protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]


@_pytest.mark.parametrize("title", ["Routing rules", "Acct overview", "Born in 1985 Stockholm", "Account settings"])
def test_labels_without_a_number_stay_as_written(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("title,secret", [
    ("Address: 221B Baker Street, London NW1 6XE", "Baker"), ("Address: 221B Baker Street, London NW1 6XE", "NW1"),
    ("Ship to 1600 Amphitheatre Pkwy, Mountain View, CA 94043", "Amphitheatre"),
    ("Ship to 1600 Amphitheatre Pkwy, Mountain View, CA 94043", "94043"),
    ("Storgatan 12, Stockholm", "Storgatan"), ("Hauptstraße 5 Berlin", "Hauptstraße"),
])
def test_postal_addresses_are_tokenized(title, secret):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert secret not in protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]


@_pytest.mark.parametrize("title", ["Release 2 Way Forward", "Top 10 Ways", "Version 3 Road Map", "ISO 9001 Standard"])
def test_numbered_phrases_are_not_addresses(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


def test_swedish_postcode_after_an_address_is_tokenized():
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": "Finder", "window_title": "Storgatan 12, 114 55 Stockholm"})["window_title"]
    assert "114 55" not in out and out.endswith("Stockholm")


@_pytest.mark.parametrize("title", ["PR 1800 Main Street fix", "Sold 100 20 Items", "Page 3 Long Road chapter"])
def test_ticket_numbers_and_counts_are_not_addresses(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("app", ["Google Chrome", "Slack", "Code"])
def test_handles_in_control_labels_follow_the_title_rule(app):
    # Name-like handles are people in every app; code decorators stay readable in editors.
    from shared.core.browser_title_privacy import protect_titles_at_rest
    e = {"app": app, "window_title": "x", "metadata": {"target": {"label": "Reply to @erik.lindqvist"}}}
    assert "erik" not in protect_titles_at_rest(e)["metadata"]["target"]["label"]


def test_code_decorators_in_editor_labels_stay_readable():
    from shared.core.browser_title_privacy import protect_titles_at_rest
    e = {"app": "Code", "window_title": "x", "metadata": {"target": {"label": "Go to @dataclass"}}}
    assert protect_titles_at_rest(e)["metadata"]["target"]["label"] == "Go to @dataclass"


@_pytest.mark.parametrize("title", ["Contact jane [at] acme [dot] com", "jane(at)acme.com", "jane {at} acme.com"])
def test_obfuscated_emails_get_the_plain_address_token(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    plain = protect_titles_at_rest({"app": "Finder", "window_title": "jane@acme.com"})["window_title"]
    out = protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]
    assert "jane" not in out and plain in out


@_pytest.mark.parametrize("title", ["Look at the dot plot", "Lunch at noon dot com", "Meet at acme.com"])
def test_plain_at_and_dot_words_are_not_emails(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("title,secret", [
    ("IP 203.0.113.42 admin", "203.0.113.42"), ("Login from 198.51.100.7", "198.51.100.7"),
    ("ssh 203.0.113.42", "203.0.113.42"), ("curl 203.0.113.42:8080", "203.0.113.42"),
    ("MAC 00:1A:2B:3C:4D:5E", "4D:5E"), ("2001:db8:85a3::8a2e:370:7334 - Terminal", "8a2e"),
    ("IMEI 490154203237518", "490154203237518"), ("Serial number C02XK1ZZJG5H", "C02XK1ZZJG5H"),
])
def test_network_and_device_identifiers_are_tokenized(title, secret):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert secret not in protect_titles_at_rest({"app": "Terminal", "window_title": title})["window_title"]


@_pytest.mark.parametrize("title", [
    "Python 3.11.9.1 release", "Version 10.0.0.1", "IP 192.168.1.20 admin", "Release 1.2.3.4 notes",
    "12:30:45 meeting", "::1 localhost", "fe80::1 link", "std::vector::push_back", "dead:beef:cafe notes",
])
def test_versions_private_hosts_times_and_code_are_not_network_ids(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Terminal", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("title,secret", [
    ("DOB: Mar 14, 1985", "1985"), ("Date of birth 14 March 1985", "March"),
    ("Born March 14, 1985 - Profile", "March 14"), ("Geburtsdatum 14. März 1985", "März"),
])
def test_birth_dates_with_month_names_are_tokenized_whole(title, secret):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert secret not in protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]


@_pytest.mark.parametrize("title", ["Due Mar 14, 2026", "Born in May"])
def test_other_dates_stay_readable(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("title,name", [
    ("Chat with 王伟", "王伟"), ("Meeting with Иван Петров", "Петров"), ("Chat with محمد أحمد", "محمد"),
    ("Чат: Ольга Иванова", "Ольга"), ("1:1 with Ελένη Παπαδοπούλου", "Ελένη"), ("Встреча с Анной", "Анной"),
    ("Письмо от Сергея Иванова", "Сергея"),
])
def test_names_in_other_scripts_after_a_cue_are_tokenized(title, name):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": "Slack", "window_title": title})["window_title"]
    assert name not in out and "PERSON_" in out


@_pytest.mark.parametrize("title", ["Отчёт Q3", "отчёт для команды", "Report for Q3"])
def test_other_script_words_without_a_person_cue_stay_readable(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Slack", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("app,title,secret", [
    ("Code", "report.py - C:\\Users\\JaneDoe\\projects\\app", "JaneDoe"),
    ("Terminal", "jdoe@macbook-pro: ~/projects", "jdoe"),
    ("Terminal", "/home/erik.lindqvist/work - zsh", "erik"),
    ("Finder", "/Users/priya.raman/Documents", "priya"),
    ("Terminal", "koyar@Janes-MacBook-Pro: ~", "Janes"),
])
def test_account_names_in_home_folders_and_prompts_are_tokenized(app, title, secret):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert secret not in protect_titles_at_rest({"app": app, "window_title": title})["window_title"]


def test_each_account_name_keeps_its_own_token():
    from shared.core.browser_title_privacy import protect_titles_at_rest
    a = protect_titles_at_rest({"app": "Finder", "window_title": "/Users/priya.raman/Documents"})["window_title"]
    b = protect_titles_at_rest({"app": "Finder", "window_title": "/Users/JaneDoe/Documents"})["window_title"]
    assert a != b


@_pytest.mark.parametrize("app,title", [
    ("Terminal", "root@server: /var/log"), ("Code", "main.py - /Users/me/src"),
    ("Code", "src/users/views.py - app"), ("Finder", "/Users/Shared/Projects"),
])
def test_generic_accounts_and_code_paths_stay_readable(app, title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": app, "window_title": title})["window_title"] == title


def test_password_in_a_connection_string_is_not_read_as_a_prompt_user():
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": "Terminal", "window_title": "psql postgres://admin:Sup3rS3cret@db.prod.internal:5432/app"})["window_title"]
    assert "Sup3rS3cret" not in out and "USER_" not in out


@_pytest.mark.parametrize("title,secret", [
    ("CPF 123.456.789-09", "789"), ("Cliente 529.982.247-25 - CRM", "247"), ("Aadhaar 2345 6789 0123", "6789"),
    ("PAN ABCDE1234F", "ABCDE1234F"), ("SIN 046 454 286", "454"), ("TFN 123 456 782", "782"),
    ("CURP GODE561231HDFRRN09", "GODE561231"), ("NRIC S1234567D", "S1234567D"), ("RUT 12.345.678-5", "345"),
])
def test_more_national_ids_are_tokenized(title, secret):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    out = protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]
    assert secret not in _untok(out), out


@_pytest.mark.parametrize("title", ["Ref 529.982.247-26", "Fin 2024 report", "Run 2024 results", "Pan 12 recipe", "Sin 2 errors"])
def test_invalid_cpf_and_everyday_words_stay_readable(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


@_pytest.mark.parametrize("title,secret", [
    ("NHS 943 476 5919", "5919"), ("NHS number 9434765919", "9434765919"), ("Medicare 2123 45670 1", "45670"),
    ("Member ID XJH123456789 - Aetna", "XJH123"), ("Policy number POL-88231977", "88231977"),
    ("Insurance no. 7788 9911 22", "9911"), ("License plate ABC 123", "ABC 123"), ("Reg. ABC123 - Fleet", "ABC123"),
])
def test_health_insurance_and_plate_numbers_are_tokenized(title, secret):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert secret not in protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"]


def test_one_plate_gets_one_token_with_or_without_a_space():
    from shared.core.browser_title_privacy import protect_titles_at_rest
    a = protect_titles_at_rest({"app": "Finder", "window_title": "License plate ABC 123"})["window_title"].split()[-1]
    b = protect_titles_at_rest({"app": "Finder", "window_title": "Reg. ABC123"})["window_title"].split()[-1]
    assert a == b


@_pytest.mark.parametrize("title", [
    "NHS England updates", "Policy 2024 review", "Registration 2024 opens", "Plate 3 recipes",
    "Registration form", "Member ID card design",
])
def test_health_and_vehicle_words_without_a_number_stay_readable(title):
    from shared.core.browser_title_privacy import protect_titles_at_rest
    assert protect_titles_at_rest({"app": "Finder", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("app,title,leaked", [
    ("Slack", "DM with María José García", ["María", "García"]),
    ("Teams", "Call with Zoë Müller", ["Zoë", "Müller"]),
    ("Zoom", "Meeting ID 812 3456 7890 passcode 4411", ["4411"]),
    ("Zoom", "Passcode: 4411", ["4411"]),
    ("Word", "Pin code: 1234", ["1234"]),
    ("Mail", "PIN: 9921", ["9921"]),
    ("Mail", "Your verification code is 839201", ["839201"]),
    ("Mail", "OTP 551203 for login", ["551203"]),
])
def test_accented_names_and_labelled_passcodes_are_tokenized(app, title, leaked):
    out = btp.protect_titles_at_rest({"app": app, "window_title": title})["window_title"]
    assert not [v for v in leaked if v in _untok(out)], out


@pytest.mark.parametrize("title", ["Pin 2024 roadmap", "access code review notes", "Security code review for PR 42", "Café opening hours"])
def test_passcode_and_accent_rules_leave_ordinary_titles(title):
    assert btp.protect_titles_at_rest({"app": "Notes", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("app,title,leaked", [
    ("Excel", "payroll_jane.doe_2026.xlsx", ["jane", "doe"]),
    ("Finder", "john.smith resume.pdf", ["john", "smith"]),
    ("Excel", "anna.svensson.xlsx", ["anna", "svensson"]),
    ("Terminal", "git log --author=jane.doe", ["jane.doe"]),
])
def test_dotted_account_names_in_file_names_are_tokenized(app, title, leaked):
    out = btp.protect_titles_at_rest({"app": app, "window_title": title})["window_title"]
    assert not [v for v in leaked if v in out.lower()], out


@pytest.mark.parametrize("title", ["config.yaml - repo", "main.py - app", "mail.google.com - Inbox", "app.module.ts", "user.service.ts", "os.path join", "self.name", "report.final draft"])
def test_dotted_name_rule_leaves_file_and_code_names(title):
    assert btp.protect_titles_at_rest({"app": "Code", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("title,leaked", [
    ("Re: Invoice for Dr. Nguyen Van An", ["Nguyen", "An"]),
    ("Trần Thị Mai", ["Trần", "Mai"]),
    ("Call with Le Van Thanh Hai", ["Thanh", "Hai"]),
    ("Đỗ Văn Hùng", ["Hùng"]),
])
def test_vietnamese_surname_first_names_are_tokenized(title, leaked):
    out = btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"]
    assert not [v for v in leaked if v in out.split()], out


@pytest.mark.parametrize("title", ["Van Halen tour", "Do Van Gogh prints sell", "Lam Van Rental quote"])
def test_vietnamese_rule_leaves_english_van_phrases(title):
    assert btp.protect_titles_at_rest({"app": "Notes", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("title,leaked", [
    ("Fwd: from J. Smith", ["Smith"]),
    ("Sent to M. Johansson - Outlook", ["Johansson"]),
    ("J. Smith, A. Jones (cc)", ["Smith", "Jones"]),
    ("Account: 1234-5678-9012", ["1234-5678-9012"]),
    ("Konto: 12345678", ["12345678"]),
    ("Lösenord: hemligt123", ["hemligt123"]),
    ("Passwort: geheim12345", ["geheim12345"]),
    ("mot de passe: abcdefgh1", ["abcdefgh1"]),
])
def test_initials_bare_account_labels_and_localized_passwords_are_tokenized(title, leaked):
    out = btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"]
    assert not [v for v in leaked if v in out], out


@pytest.mark.parametrize("title", ["Vitamin D. Brown rice", "Plan B. Taylor made", "Q. Brown fox", "Plan B. Final", "Account: Settings", "U.S. Bank statement"])
def test_initial_and_account_rules_leave_ordinary_titles(title):
    assert btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("title,value", [
    ("Personalausweis L01X00T47", "L01X00T47"),
    ("Ausweisnummer: T22000129", "T22000129"),
    ("ID card number 123456789", "123456789"),
    ("Identity card AB1234567", "AB1234567"),
    ("id-kort 12345678", "12345678"),
])
def test_identity_card_numbers_are_tokenized(title, value):
    assert value not in btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"]


@pytest.mark.parametrize("title", ["ID card renewal form", "Identity card photo guidelines"])
def test_identity_card_labels_without_numbers_stay(title):
    assert btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("title,leaked,kind", [
    ("0x52908400098527886E0F7030069857D2E4169EE7 tx", "52908400098527886", "CRYPTO_ADDRESS_"),
    ("wallet bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh", "bc1q", "CRYPTO_ADDRESS_"),
    ("BTC 1BoatSLRHtKNngkdXEeobR76b8LxL4Ym5h", "1Boat", "CRYPTO_ADDRESS_"),
    ("seed phrase: abandon ability able about above absent absorb abstract absurd abuse access accident", "absurd", "SECRET_"),
    ("License key ABCDE-12345-FGHIJ-67890-KLMNO", "ABCDE", "SECRET_"),
    ("Recovery code 8f3k-2m9p-x7q1", "8f3k", "SECRET_"),
    ("Lat 59.3293, Lon 18.0686", "59.3293", "LOCATION_"),
    ("59.3293° N, 18.0686° E", "18.0686", "LOCATION_"),
    ("59.329321, 18.068581 - Google Maps", "59.329321", "LOCATION_"),
    ("Location: 59.3293, 18.0686", "59.3293", "LOCATION_"),
])
def test_wallets_seed_phrases_keys_and_coordinates_are_tokenized(title, leaked, kind):
    out = btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"]
    assert leaked not in plain(out) and kind in out, out


@pytest.mark.parametrize("title", ["Price 12.5000, 13.2500 USD", "FX 1.0845, 1.0912", "version 1.2345, build 2.3456",
                                   "Recovery codes settings", "Product key activation help", "commit 0xdeadbeef"])
def test_wallet_key_and_coordinate_rules_leave_ordinary_titles(title):
    assert btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("title,leaked", [
    ("Bank: Nordea 3300 12 34567", "34567"),
    ("sortcode 12-34-56 acc 12345678", "12345678"),
    ("Sort code: 12-34-56", "12-34-56"),
    ("ABA 021000021", "021000021"),
    ("clearing 8327-9, 123 456 789-0", "789"),
    ("BSB 062-000 12345678", "12345678"),
])
def test_bank_sort_codes_routing_and_clearing_numbers_are_tokenized(title, leaked):
    assert leaked not in _untok(btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"])


@pytest.mark.parametrize("title", ["Bank: holiday hours", "acc 3 items", "ABA therapy notes", "Bank: Q3 2024 results"])
def test_bank_labels_without_account_numbers_stay(title):
    assert btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"] == title


def _token(title):
    out = btp.protect_titles_at_rest({"app": "Mail", "window_title": title})["window_title"]
    return out.split()[-1]


def test_one_birth_date_gets_one_token_in_every_format():
    forms = ["DOB: 1985-03-14", "DOB 14.03.1985", "Born 14 March 1985", "DOB: Mar 14, 1985",
             "Date of birth 14/03/1985", "DOB 03/14/1985", "Födelsedatum 1985-03-14"]
    tokens = {_token(t) for t in forms}
    assert len(tokens) == 1 and next(iter(tokens)).startswith("SENSITIVE_NUMBER_"), tokens
    assert _token("DOB 1990-04-04") not in tokens


def test_ambiguous_slash_birth_date_is_still_tokenized_but_not_merged():
    out = _token("DOB 03/04/1985")
    assert out.startswith("SENSITIVE_NUMBER_") and out not in {_token("DOB 1985-03-04"), _token("DOB 1985-04-03")}


@pytest.mark.parametrize("title", ["Born 2000s playlist", "Born to Run", "Born in 1985"])
def test_birth_labels_need_a_date_shaped_value(title):
    assert btp.protect_titles_at_rest({"app": "Notes", "window_title": title})["window_title"] == title


def test_compact_birth_date_shares_the_iso_token():
    assert _token("DOB 19850314") == _token("DOB 1985-03-14")


def test_cached_json_settings_pick_up_edits_and_return_copies(tmp_path):
    import os
    from server import presentation
    path = tmp_path / "config.json"
    path.write_text('{"owner_aliases": ["A"]}', encoding="utf-8")
    first = presentation.read_json_cached(path)
    first["owner_aliases"].append("mutated")
    assert presentation.read_json_cached(path) == {"owner_aliases": ["A"]}
    path.write_text('{"owner_aliases": ["Bee"]}', encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    assert presentation.read_json_cached(path) == {"owner_aliases": ["Bee"]}


@pytest.mark.parametrize("title", ["Meeting with 销售团队", "Chat with 開発チーム", "Meeting with 마케팅팀", "مع فريق المبيعات",
                                   "Meeting with 技术部", "与 市场部 会议", "Чат: команда продаж"])
def test_team_names_after_other_script_cues_stay_readable(title):
    assert btp.protect_titles_at_rest({"app": "Teams", "window_title": title})["window_title"] == title


@pytest.mark.parametrize("title,name", [("Meeting with 王伟", "王伟"), ("Meeting with 阿部", "阿部"), ("Meeting with 阿部 太郎", "太郎"),
                                        ("مع أحمد علي", "أحمد"), ("Meeting with 김민준", "김민준")])
def test_person_names_after_other_script_cues_are_still_tokenized(title, name):
    assert name not in btp.protect_titles_at_rest({"app": "Teams", "window_title": title})["window_title"]


def test_dotted_names_in_captured_text_get_the_full_name_token():
    from server.ai_context import redact_contextually
    body = redact_contextually({"body": "ping jane.doe on it; see config.yaml and user.service.ts", "page_title": "x"})["body"]
    full = btp.protect_titles_at_rest({"app": "Mail", "window_title": "Jane Doe"})["window_title"]
    assert "doe" not in body and full in body and "config.yaml" in body and "user.service.ts" in body, body


def _body(text):
    from server.ai_context import redact_contextually
    return redact_contextually({"body": text, "page_title": "x"})["body"]


def test_patient_label_does_not_retokenize_an_existing_person_token():
    out = _body("Patient: Sven-Erik Holm, personnummer 19850314-1234.")
    assert "Sven" not in out and "Holm" not in out and not re.search(r"PERSON_[0-9A-F]{6}_", out), out
    assert _body("Patient: Sven-Erik Holm.").endswith("."), _body("Patient: Sven-Erik Holm.")


@pytest.mark.parametrize("text,kept,gone", [
    ("Emergency contact: his wife Karin (070-123 45 67).", "his wife", "Karin"),
    ("contact: wife Karin", "wife", "Karin"),
    ("Contact: my colleague Erik", "my colleague", "Erik"),
])
def test_relationship_words_after_contact_labels_are_not_the_name(text, kept, gone):
    out = _body(text)
    assert kept in out and gone not in out, out


@pytest.mark.parametrize("text,leaked", [
    ("Card ending 4242 expires 09/27, CVV 123.", "123"),
    ("CVC: 4321", "4321"),
    ("Username: mthompson  Password: Summer2026!", "mthompson"),
    ("Användarnamn: kalle123", "kalle123"),
    ("username = j_smith", "j_smith"),
])
def test_card_security_codes_and_labelled_usernames_are_tokenized(text, leaked):
    assert leaked not in _untok(_body(text))


def test_labelled_username_shares_the_home_folder_token():
    a = btp.protect_titles_at_rest({"app": "Finder", "window_title": "Username: JSmith"})["window_title"].split()[-1]
    assert a in btp.protect_titles_at_rest({"app": "Finder", "window_title": "/Users/jsmith/Documents"})["window_title"]


@pytest.mark.parametrize("text", ["Username field help", "login page", "cvv field validation", "CID 1234 is the card code"])
def test_username_and_cvv_rules_leave_ordinary_text(text):
    assert _body(text) == text


@pytest.mark.parametrize("text,gone", [
    ("First name: Jonas  Last name: Berg", ["Jonas", "Berg"]),
    ("Förnamn: Anna Efternamn: Lind", ["Anna", "Lind"]),
    ("Surname: Okafor", ["Okafor"]),
    ("Employee ID: E-20391", ["20391"]),
    ("Anställningsnummer: 10023", ["10023"]),
    ("Meeting with Jan van der Berg", ["Jan", "Berg"]),
    ("Call with María de la Cruz", ["María", "Cruz"]),
    ("Name: Fatima Zahra El Amrani", ["Fatima", "Amrani"]),
    ("Chat with Omar bin Khalid", ["Omar", "Khalid"]),
    ("Anna van Dijk", ["Anna", "Dijk"]),
])
def test_form_fields_employee_ids_and_particle_names_are_tokenized(text, gone):
    out = _body(text)
    assert not [w for w in gone if w in _untok(out)], out


@pytest.mark.parametrize("text", ["Last name: required", "Customer name: Acme Holdings", "Rio de Janeiro trip",
                                  "Notre Dame de Paris", "Universidad de la Rioja", "Employee ID badge design",
                                  "first name field validation"])
def test_form_field_particle_and_employee_rules_leave_ordinary_text(text):
    assert _body(text) == text


@pytest.mark.parametrize("text,gone", [
    ("mejla lena.karlsson@firma.se.", "lena"),
    ("contact jane@acme.com.", "jane"),
    ("jane@acme.com, bob@acme.com.", "bob"),
    ("CPF 529.982.247-25.", "529"),
    ("Sehr geehrte Frau Müller, vielen Dank.", "Müller"),
    ("Bonjour Mme Dubois,", "Dubois"),
    ("Estimado Sr. García,", "García"),
    ("Geachte Dhr. Bakker", "Bakker"),
])
def test_sentence_final_emails_and_european_honorifics_are_tokenized(text, gone):
    assert gone not in _untok(_body(text))
    assert gone not in _untok(btp.protect_titles_at_rest({"app": "Mail", "window_title": text})["window_title"])


def test_sentence_final_email_keeps_its_full_stop_and_matches_the_plain_token():
    assert _body("mail jane@acme.com.") == _body("mail jane@acme.com") + "."


@pytest.mark.parametrize("value,core", [
    ("ssh 203.0.113.42", "203.0.113.42"), ("from 2001:db8::1", "2001:db8"), ("GPS 59.3293, 18.0686", "59.3293"),
    ("+46 70 123 45 67", "123 45"), ("SE45 5000 0000 0583 9825 7466", "0583"), ("SSN 123-45-6789", "6789"),
    ("jane@acme.com", "jane"), ("Username: mthompson", "mthompson"), ("passcode 4411", "4411"),
])
@pytest.mark.parametrize("end", [".", ",", ";", ")", "!"])
def test_detectors_work_before_sentence_punctuation(value, core, end):
    text = f"({value}{end}" if end == ")" else f"see {value}{end} ok"
    assert core not in _body(text), _body(text)


def test_gateway_plugin_email_ends_at_a_sentence_full_stop():
    from gateway.plugin_redaction import _EMAIL
    assert _EMAIL.findall("mail a@b.se. ok") == ["a@b.se"]


@pytest.mark.parametrize("text", ["Python 3.11.9.1 release", "host 1.2.3.4.5 bad", "version 10.0.0.1 private"])
def test_ip_boundary_fix_keeps_version_numbers(text):
    assert _body(text) == text


@pytest.mark.parametrize("text,gone", [("see @sara.lind. ok", "sara"), ("thanks @erik_n!", "erik"), ("cc @mark", "mark")])
def test_name_like_mentions_in_captured_text_are_tokenized(text, gone):
    assert gone not in _untok(_body(text)).lower()


@pytest.mark.parametrize("text", ["@decorator usage", "npm i @types/node", "@everyone standup", "@here please"])
def test_code_and_broadcast_mentions_stay_readable(text):
    assert _body(text) == text


def test_mention_token_matches_chat_title_token():
    body = _body("see @sara.lind ok").split()[1]
    assert body in btp.protect_titles_at_rest({"app": "Slack", "window_title": "DM @sara.lind"})["window_title"]


@pytest.mark.parametrize("text,gone", [("Beste mevrouw Jansen,", "Jansen"), ("Bonjour madame Dubois,", "Dubois"),
                                       ("Hola señor Pérez", "Pérez")])
def test_lowercase_forms_of_address_mark_the_surname(text, gone):
    assert gone not in _untok(_body(text))


def test_lowercase_form_of_address_before_a_lowercase_word_stays():
    assert _body("the madame said Hello") == "the madame said Hello"
