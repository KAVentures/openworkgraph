from __future__ import annotations

"""High-confidence sensitive identifier handling.

This module is intentionally independent of presentation-name heuristics. It
pseudonymizes identifiers whose literal value is not needed for workflow
analysis while preserving stable local correlation.
"""

import copy
import contextlib
import contextvars
import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent

_PERSONNUMMER_RE = re.compile(
    r"(?<!\d)(?P<date>\d{8}|\d{6})(?P<sep>[-+]?)(?P<serial>\d{4})(?!\d)"
)
_PERSONNUMMER_CUE_RE = re.compile(
    r"(?:personnummer|personnr|person\s*nr|pnr|samordningsnummer|samordningsnr|ssn)\s*[:=#-]?\s*$",
    re.IGNORECASE,
)
_PERSON_WORD = r"[A-ZÅÄÖÉÜ][A-Za-zÅÄÖåäöÉéÜüÀ-ÖØ-öø-ÿ'’.-]*"
_NAME_BEFORE_ID_RE = re.compile(
    rf"(?P<name>{_PERSON_WORD}(?:[ \t]+{_PERSON_WORD}){{1,3}})\s*,?\s*"
    r"(?:personnummer|personnr|person\s*nr|pnr|samordningsnummer|samordningsnr|ssn)\s*[:=#-]?\s*$",
    re.IGNORECASE,
)
ID_NAME_LABEL_RE = re.compile(
    r"(?i:patient|patienten|customer|kund|kunden|client|klient|elev|student|employee|anställd|medarbetare|"
    r"name|namn|sökande|applicant|member|medlem|brukare|vårdtagare|boende)[ \t]+"
)
_NAME_DIRECTLY_BEFORE_ID_RE = re.compile(
    rf"(?P<name>{_PERSON_WORD}(?:[ \t]+{_PERSON_WORD}){{1,3}})\s+$"
)

_MONTH = (
    r"(?:jan(?:uary|uari)?|feb(?:ruary|ruari)?|mar(?:ch|s)?|apr(?:il)?|ma[iy]|jun[ei]?|jul[iy]?|aug(?:ust|usti)?|"
    r"sep(?:t(?:ember)?)?|o[ck]t(?:ober)?|nov(?:ember)?|de[cz](?:ember)?|m\u00e4rz|okt)"
)
_EXPLICIT_ID_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        # Vehicle number plates named by their label: letters and digits together.
        "SENSITIVE_NUMBER",
        re.compile(
            r"(?P<label>\b(?i:license\s+plate|licence\s+plate|number\s+plate|plate|registration(?:\s+(?:number|no))?|"
            r"reg(?:\.?\s*(?:number|no|nr))?|regnr|registreringsnummer|kennzeichen|kfz-kennzeichen|"
            r"plaque(?:\s+d'immatriculation)?|immatriculation|matr[ií]cula|targa|nummerplade|registreringsnummer|"
            r"rekisterinumero)(?:\b\.?|(?<=\.))\s*[:=#-]?\s*)"
            # "ABC 123", "123 ABC", "AB-123-CD" (France), "7ABC123" (US), "B-AB 1234" (Germany).
            r"(?P<value>[A-Z]{2}-\d{3}-[A-Z]{2}|[A-ZÄÖÜ]{1,3}-[A-Z]{1,2}[ -]?\d{1,4}[EH]?|[A-Z]{1,3}[ -]?\d{1,4}[A-Z]{0,3}|"
            r"\d{1,4}[ -]?[A-Z]{1,3}(?:\d{1,4})?)\b",
        ),
    ),
    (
        # Short phone numbers are only recognisable by their label
        # ("phone: 555-0132", "Tel 123 45 67"); unlabelled 7-digit runs stay readable.
        "PHONE",
        re.compile(
            r"(?P<label>\b(?:phone|tel(?:ephone)?|mobile|mob|cell(?:phone)?|telefon(?:nummer)?|mobil(?:nummer)?|"
            r"tfn|fax|telefax|direct\s+line|direkt(?:nummer)?)(?:_?(?:number|no|nr)\b)?(?:\b\.?|(?<=\.))"
            r"(?:[\"']\s*[:=]\s*[\"']|\s*(?:no\.?\s*|nr\.?\s*|number\s*)?[:=#-]?\s*))"
            r"(?P<value>(?!\d{4}-\d\d-\d\d|\d{1,2}[.:]\d\d\b)\+?\d(?:[\s.-]?\d){4,14})(?![\w-]|\.\d)",
            re.IGNORECASE,
        ),
    ),
    (
        # Birth dates with a month name: "DOB: Mar 14, 1985", "Born 14 March 1985".
        "SENSITIVE_NUMBER",
        re.compile(
            r"(?P<label>\b(?:date[\s_]*of[\s_]*birth|dob|birth[\s_]*date|birthday|geburtstag|f\u00f6delsedag|f\u00f8dselsdag|verjaardag|cumplea\u00f1os|born(?:\s+on)?|f\u00f6dd|f\u00f6delsedatum|f\u00f8dselsdato|geburtsdatum|geboren(?:\s+am)?|n[ée]e?\s+le|date\s+de\s+naissance|fecha\s+de\s+nacimiento|geboortedatum)\b[\"']?\s*[:=-]?\s*[\"']?)"
            r"(?P<value>(?:\d{1,2}(?:st|nd|rd|th)?\.?\s+" + _MONTH + r"\.?,?\s+\d{4}"
            r"|" + _MONTH + r"\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}))\b",
            re.IGNORECASE,
        ),
    ),
    (
        # National identity numbers named by their label (any country's format).
        "SENSITIVE_NUMBER",
        re.compile(
            r"(?P<label>\b(?:bsn|burgerservicenummer|pesel|dni|nie|nif|codice\s+fiscale|steuer-?id|"
            r"steueridentifikationsnummer|steuer(?:nummer|-?nr)|rentennummer|(?:dhl[\s-])?postnummer(?=\s*[:=#-]?\s*\d{6,10}\b)|voter\s+(?:id|number|registration\s+number)|visa\s+(?:number|no\.?)|(?:residence|work)\s+permit\s+(?:number|no\.?)|green\s+card\s+(?:number|no\.?)|(?:child\s+)?benefits?\s+(?:number|reference|ref\.?)|fahrgestell(?:nummer|-?nr\.?)|chassinummer|kindergeld(?:nummer|-?nr\.?)|(?:baf[öo]g-?)?f[öo]rderungsnummer|wohngeld(?:nummer|-?nr\.?)|z[äa]hler(?:nummer|-?nr\.?)|m[äa]tarnummer|meter\s+(?:number|no\.?)|reisepass(?:nummer|-?nr\.?)|reisepass(?=\s*[:=#-]?\s*(?-i:(?=[A-Z0-9]{9}\b)[A-Z]*\d))|bahncard(?:-?nummer|-?nr\.?)|bahncard(?:\s*\d{2,3})?(?=\s*[:=#-]?\s*\d{4}\s?\d{4}\s?\d{4}\s?\d{4}\b)|kundenkarte(?:n-?nummer)?(?=\s*[:=#-]?\s*\d[\d ]{7,22}\d\b)|library\s+card(?:\s+(?:number|no\.?))?|frequent\s+flyer(?:\s+(?:number|no\.?|id))?(?:\s+(?-i:[A-Z][A-Z0-9])(?=\s*\d))?|(?:gym\s+)?membership\s+id|ticket\s+(?:number|no\.?)(?=\.?\s*[:#]?\s*\d{3}-?\d{10}\b)|(?:prisoner|inmate)\s+(?:number|no\.?|id)|h[äa]ftlingsnummer|student\s+(?:id|number|no\.?)|elevnummer|f[öo]rs[äa]kringsnummer|claim\s+(?:number|no\.?)|skade(?:nummer|nr)|schaden(?:nummer|-?nr)|mieter(?:nummer|-?nr)|hyresg[äa]st(?:nummer|nr)|tenant\s+(?:id|number)|matrikel(?:nummer|-?nr)|versicherungs(?:nummer|-?nr)|polic(?:en)?nummer|polisnummer|rentenversicherungsnummer|(?:kranken)?versicherten-?nummer|samordningsnummer|sozialversicherungsnummer|svnr|ahv(?:-?nr)?|"
            r"national\s+(?:id|insurance)(?:\s+(?:number|no\.?))?|nino|ssn|itin|(?-i:EIN|ABN)|social\s+(?:security|insurance)(?:\s+number)?|"
            r"num[ée]ro\s+de\s+s[ée]curit[ée]\s+sociale|n[úu]mero\s+de\s+(?:la\s+)?seguridad\s+social|"
            r"fødselsnummer|fodselsnummer|henkilötunnus|hetu|cpr(?:-?nr|-?nummer)?|kennitala|"
            r"passport(?:\s+(?:number|no\.?))?|passnummer|employee\s+(?:id|number|no\.?)|personnel\s+(?:number|no\.?)|staff\s+(?:id|number|no\.?)|anst[äa]llningsnummer|personalnummer|personalausweis(?:nummer)?|ausweis(?:nummer|-?nr\.?)|id[- ]card(?:\s+(?:number|no\.?))?|identity\s+card(?:\s+(?:number|no\.?))?|carte\s+d.identit[ée]|id-kort(?:snummer)?|tax\s+id|tin|vin|"
            r"driver.?s?\s+licen[cs]e(?:\s+(?:number|no\.?))?|driving\s+licen[cs]e(?:\s+(?:number|no\.?))?|k[öo]rkort(?:snummer|s-?nr\.?)?|f[üu]hrerschein(?:nummer)?|permis\s+de\s+conduire|rijbewijs(?:nummer)?|k[øo]rekort(?:nummer)?|f[øo]rerkort(?:nummer)?|ajokortti(?:numero)?|"
            r"date[\s_]*of[\s_]*birth|dob|birth[\s_]*date|birthday|geburtstag|födelsedag|fødselsdag|verjaardag|cumpleaños|born(?:\s+on)?|född|födelsedatum|fødselsdato|geburtsdatum|geboren(?:\s+am)?|geb(?=\.\s*\d)|"
            r"n[ée]e?\s+le|date\s+de\s+naissance|fecha\s+de\s+nacimiento|geboortedatum|syntym[äa]aika|data\s+di\s+nascita|data\s+de\s+nascimento|data\s+urodzenia|"
            r"imei|imsi|iccid|serial(?:\s+(?:number|no))?|"
            r"cpf|cnpj|aadhaar|aadhar|pan(?=\s*[:=#-]?\s*[A-Z]{5}\d{4}[A-Z]\b)|sin|tfn|curp|rfc|nric|rut|nik|"
            r"resident\s+registration(?:\s+number)?|"
            r"nhs\s+(?:number|no)|nhs(?=\s*[:=#-]?\s*\d{3}\s?\d{3}\s?\d{4}\b)|medicare(?:\s+(?:number|no))?|ehic|"
            r"member\s+id|policy\s+(?:number|no)|insurance\s+(?:number|no)|health\s+(?:card|insurance)\s+(?:number|no)|"
            r"account\s+no|acct\.?(?:\s*(?:no|number))?|acc\.?(?=\s*[:=#-]?\s*\d{6,})|routing(?:\s+(?:number|no))?|aba(?:\s+(?:number|no|routing))?|"
            r"sort\s*code|bsb)(?:\b\.?|(?<=\.))(?:[\"']\s*[:=]\s*[\"']|\s*[:=#-]?\s*))"
            r"(?P<value>[A-Za-z0-9]*(?:-[A-Za-z0-9]*)?\d[A-Za-z0-9./-]*[A-Za-z0-9](?: (?-i:[A-Z])(?= \d)| [A-Za-z0-9./-]*\d[A-Za-z0-9./-]*){0,4})",
            re.IGNORECASE,
        ),
    ),
    (
        "PATIENT_ID",
        re.compile(
            r"(?P<label>\b(?:patient(?:[_\s-]?(?:id|nr|nummer))|patient-id|mrn|med(?:ical|\.)?\s+record(?:\s+(?:number|no\.?|nr\.?|#))?|"
            r"journalnummer|journal\s+(?:number|no\.?|nr\.?)|patientnummer|patienten(?:nummer|-?nr\.?|-?id))(?:\b|(?<=[.#]))\s*[:=#-]?\s*)"
            r"(?P<value>(?=[A-Za-z0-9._/-]*\d)[A-Za-z0-9][A-Za-z0-9._/-]{2,62}[A-Za-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        "JOURNAL_ID",
        re.compile(
            r"(?P<label>\b(?:journal(?:[_\s-]?(?:id|nr|nummer)))\b\s*[:=#-]?\s*)"
            r"(?P<value>[A-Za-z0-9][A-Za-z0-9._/-]{3,63})",
            re.IGNORECASE,
        ),
    ),
    (
        "CASE_ID",
        re.compile(
            r"(?P<label>\b(?:case\s*(?:id|number|nr)|ärende(?:[_\s-]?(?:id|nr|nummer)))\b\s*[:=#-]?\s*)"
            # A plain capitalised word is a person's name, left to person redaction.
            r"(?!(?-i:[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)(?![\w./-]))"
            r"(?P<value>[A-Za-z0-9][A-Za-z0-9._/-]{3,63})",
            re.IGNORECASE,
        ),
    ),
    (
        # German court file numbers: "Aktenzeichen 3 O 123/24", "Az.: VI ZR 12/20".
        "CASE_ID",
        re.compile(
            r"(?P<label>\b(?:(?i:aktenzeichen|gesch[äa]ftszeichen)|Az)(?:\b\.?|(?<=\.))\s*[:]?\s*)"
            r"(?P<value>(?:[IVX]{1,4}|\d{1,3})\s?[A-Za-z]{1,4}\s?\d{1,6}/\d{2,4})(?![\w/])"
        ),
    ),
    (
        # "Username: mthompson" - a sign-in name after its label (a colon or =).
        "USER",
        re.compile(
            r"(?P<label>\b(?:user[\s_]*name|login(?:[\s_]+name)?|user[\s_]*id|user(?=\s*=)|sign[- ]in\s+name|"
            r"anv[äa]ndarnamn|benutzername|nom\s+d.utilisateur|nombre\s+de\s+usuario|brukernavn|brugernavn)"
            r"(?:[\"']\s*[:=]\s*[\"']|\s*[:=]\s*))"
            r"(?P<value>(?![A-Z][A-Z_]*_[0-9A-F]{6}\b)[A-Za-z0-9][A-Za-z0-9._-]{1,62}[A-Za-z0-9_-])(?![\w@-]|\.\w)",
            re.IGNORECASE,
        ),
    ),
    (
        # Messenger handles that are not names: a Discord tag ("anna#1234") and
        # an eight-character Threema ID ("Threema ABCD1234"), after their app name.
        "USER",
        re.compile(
            r"(?P<label>\b(?:(?i:discord)\s*[:=]?\s*(?=[A-Za-z0-9_.]{2,32}#\d{4}\b)|"
            r"(?i:threema)(?:[\s-]?(?i:id))?\s*[:=]?\s*(?=[A-Z0-9*]{8}\b)))"
            r"(?P<value>[A-Za-z0-9_.]{2,32}#\d{4}|(?=[A-Z*]*\d)[A-Z0-9*]{8})(?![\w#])"
        ),
    ),
    (
        # Gamer and messenger IDs after their label ("Gamertag QuirinH92",
        # "Skype-ID: live:anna.berg", "BattleTag Anna#2291"). Without a colon
        # the value must carry a digit, underscore, dot or colon, so
        # "Gamertag ändern" stays readable.
        "USER",
        re.compile(
            r"(?P<label>\b(?i:skype[\s-]?(?:id|name)|psn[\s-]?id|(?:xbox\s+)?gamertag|wechat[\s-]?id|riot[\s-]id|"
            r"battle\.?tag|epic[\s-]?(?:games[\s-])?(?:id|name)|steam[\s-]?name)"
            r"(?:\s*[:=]\s*|\s+(?=[\w.:#-]*[\d_.:#])))"
            r"(?P<value>(?![A-Z][A-Z_]*_[0-9A-F]{6}\b)[A-Za-z0-9][A-Za-z0-9._:#-]{1,62}[A-Za-z0-9_])(?![\w@-]|\.\w)"
        ),
    ),
    (
        # "Reviewer: j.doe", "Assigned to: anna.berg" - a person-shaped handle
        # (lowercase name parts joined by a dot, or an initial and underscore)
        # after a role label; file names and domains such as "package.json"
        # or "example.com" stay readable.
        "PERSON",
        re.compile(
            r"(?P<label>\b(?:assign(?:ed\s+to|ee)|reviewers?|reporter|author|owner|requested\s+by|created\s+by|"
            r"approved\s+by|handl[äa]ggare|tilldelad|ansvarig|zugewiesen(?:\s+an)?|bearbeiter)\s*:\s*@?)"
            r"(?P<value>(?-i:(?!(?:github|gitlab|system|service|admin|root|team|ci|bot|noreply|dependabot|renovate)\.)[a-z]{1,20}\.(?!(?:bot|actions|service|system|admin|team|json|js|ts|tsx|py|md|txt|yml|yaml|toml|lock|html|css|io|com|org|net|dev|app|se|exe|sh)\b)[a-z]{2,30}"
            r"|[a-z]_[a-z]{2,30}))(?![\w@.-])",
            re.IGNORECASE,
        ),
    ),
    (
        # Swedish bank account: clearing number (with its check digit) and the
        # account number, often written "8327-9, 123 456 789-0".
        "BANK_ACCOUNT",
        re.compile(
            r"(?P<label>\b(?i:kontonummer|kontonr\.?|konto)\s*[:#]?\s*)"
            r"(?P<value>\d{4,5}(?:-\d)?,?\s+\d{1,4}(?:[ -]\d{2,4}){1,4}(?:-\d)?)(?![\w-])"
        ),
    ),
    (
        # "Account: 1234-5678-9012" - a bare account label only counts before digits.
        "ACCOUNT_ID",
        re.compile(
            r"(?P<label>\b(?:account|konto)\s*[:#]\s*)"
            r"(?P<value>\d[\d-]{6,}\d)(?![\w-])",
            re.IGNORECASE,
        ),
    ),
    (
        # "Account 1234-5678901" - without a colon only a clearing-and-account shape
        # or a long digit run counts ("account 2024" and "Konto 3" stay readable).
        "ACCOUNT_ID",
        re.compile(
            r"(?P<label>\b(?:account|konto)\s+)"
            r"(?P<value>\d{4,5}[- ]\d{6,12}|\d{4,5}-\d{1,2}-\d{5,10}|\d{8,17})(?![\w-]|[.,]\d)",
            re.IGNORECASE,
        ),
    ),
    (
        # Booking references and confirmation codes open the booking to anyone
        # who also knows the traveller's surname, so they are treated as secrets.
        # The value needs a digit, or is a 5-8 letter capitalised record locator.
        "SECRET",
        re.compile(
            r"(?P<label>\b(?:booking\s+(?:ref(?:erence)?|code|number|no\.?|id)|confirmation\s+(?:code|number|no\.?|#|id)|"
            r"reservation\s+(?:code|number|no\.?|id|ref(?:erence)?)|record\s+locator|pnr|"
            r"bokningsnummer|bokningsreferens|bokningskod|bokningsnr|buchungsnummer|buchungscode|"
            r"r[ée]f[ée]rence\s+de\s+r[ée]servation|gift\s*card\s+(?:code|number|pin)|geschenkkarten-?(?:code|nummer)|presentkorts(?:kod|nummer))(?:\b\.?|(?<=[.#]))\s*[:=#-]?\s*)"
            r"(?P<value>(?=[A-Za-z0-9-]*\d)[A-Za-z0-9][A-Za-z0-9-]{3,18}[A-Za-z0-9]|(?-i:(?!(?:PENDING|STATUS|UNKNOWN|NUMBER|REQUIRED|MISSING|INVALID|LOOKUP|SEARCH|CHANGE|CANCEL|EXPIRED|ISSUED|CLOSED|ACTIVE|NEEDED|LOCATOR|BOOKING|DETAILS)\b)[A-Z]{5,8}))(?![\w-])",
            re.IGNORECASE,
        ),
    ),
    (
        "ACCOUNT_ID",
        re.compile(
            r"(?P<label>\b(?:account\s*(?:id|number|nr)|konto(?:[_\s-]?(?:id|nr|nummer)))\b\s*[:=#-]?\s*)"
            # A plain capitalised word is the holder's name ("Kontonummer Anna
            # Lindqvist"), left to person redaction rather than half-tokenized.
            r"(?!(?-i:[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)(?![\w./-]))"
            r"(?P<value>[A-Za-z0-9][A-Za-z0-9._/-]{3,63})",
            re.IGNORECASE,
        ),
    ),
    (
        "BANK_ACCOUNT",
        re.compile(
            r"(?P<label>\b(?:bankgiro|plusgiro|bank\s*account|bankkonto|clearing(?:nummer|\s+(?:number|no))?|"
            r"bank\s*[:=#-]\s*(?:[A-ZÅÄÖ][\wÅÄÖåäö&]+\s+){0,2})\s*[:=#-]?\s*)"
            r"(?P<value>[0-9][0-9 .,-]{5,24}[0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        # Swedish giro abbreviations: "BG 5050-1055" (bankgiro) and
        # "PG 90 20 03-0" (plusgiro), uppercase only so "PG-13" stays.
        "BANK_ACCOUNT",
        re.compile(
            r"(?P<label>\b(?:BG|PG)\s*[:=#]?\s*)"
            r"(?P<value>\d{3,4}-\d{4}|\d{1,7}-\d|\d{1,2}(?: \d{2}){1,3}-\d)(?![\w-])"
        ),
    ),
    (
        # Customer, client and membership numbers identify one person's account.
        # Order and invoice numbers are business references and stay readable.
        "ACCOUNT_ID",
        re.compile(
            r"(?P<label>\b(?:kundnummer|kundnr|kund-?id|kundennummer|customer\s+(?:number|no\.?|id|#)|"
            r"client\s+(?:number|no\.?|id)|member(?:ship)?\s+(?:number|no\.?|#)|medlemsnummer|medlemsnr|mitglieds(?:nummer|-?nr\.?)|"
            r"loyalty\s+(?:number|no\.?|id)|num[ée]ro\s+(?:de\s+)?client|vertrags(?:nummer|-?nr)|vertragskonto(?:nummer)?|mandatsreferenz|avtalsnummer)(?:\b\.?|(?<=[.#]))\s*[:=#-]?\s*)"
            r"(?P<value>(?=[A-Za-z0-9-]*\d)[A-Za-z0-9][A-Za-z0-9-]{3,30}[A-Za-z0-9])(?![\w-])",
            re.IGNORECASE,
        ),
    ),
    (
        # Parcel tracking numbers lead to a delivery address.
        "SENSITIVE_NUMBER",
        re.compile(
            r"(?P<label>\b(?:tracking(?:\s+(?:number|no\.?|id|code|#))?|sendungsnummer|kollinummer|kolli-?id|"
            r"consignment\s+(?:number|no\.?)|parcel\s+(?:number|no\.?|id)|waybill(?:\s+(?:number|no\.?))?|"
            r"s[äa]ndnings-?(?:id|nummer)|fraktsedelnummer)(?:\b\.?|(?<=[.#]))\s*[:=#-]?\s*)"
            r"(?P<value>(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{8,35})(?![\w-])",
            re.IGNORECASE,
        ),
    ),
    (
        "ORG_ID",
        re.compile(
            r"(?P<label>\b(?:org\.?\s*(?:nr|nummer)|organisationsnummer|vat(?:\s*(?:nr|number))?|moms(?:reg(?:istrerings)?nummer)?)\b\s*[:=#-]?\s*)"
            r"(?P<value>(?:SE\s*)?[0-9]{6}[- ]?[0-9]{4}(?:01)?|SE[0-9]{12})",
            re.IGNORECASE,
        ),
    ),
)

# US Social Security numbers in their dashed form. Area 000/666/9xx, group 00
# and serial 0000 are never issued, so those stay as ordinary numbers.
_US_SSN_RE = re.compile(
    r"(?<![\w-])(?!000|666|9\d\d)(?P<area>\d{3})-(?!00)\d{2}-(?!0000)\d{4}(?![\w-])"
)

# Norwegian fødselsnummer (11 digits, two mod-11 check digits), Finnish
# henkilötunnus (ddmmyy, century sign, 3 digits, mod-31 check character) and
# UK National Insurance numbers. All validated, so plain numbers stay readable.
_NO_FNR_RE = re.compile(r"(?<![\w-])(?P<value>[0-7]\d[01]\d{3}\s?\d{5})(?![\w-])")
_FI_HETU_RE = re.compile(r"(?<![\w-])(?P<value>[0-3]\d[01]\d{3}[-+A-FU-Y]\d{3}[0-9A-Y])(?![\w-])")
_UK_NINO_RE = re.compile(
    r"(?<![\w-])(?P<value>(?!BG|GB|KN|NK|NT|TN|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]"
    r"\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D])(?![\w-])"
)
_FI_HETU_CHECK = "0123456789ABCDEFHJKLMNPRSTUVWXY"
# Chinese resident identity numbers (region, yyyymmdd, sequence, ISO 7064
# mod 11-2 check character) and Korean resident registration numbers
# (yymmdd-, a 1-8 century/sex digit, six digits). Both are often written
# straight after a CJK label ("身份证号11010519491231002X"), so only ASCII
# letters and digits count as a word edge.
_CN_RIC_RE = re.compile(
    r"(?<![0-9A-Za-z_-])(?P<value>[1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx])"
    r"(?![0-9A-Za-z_-])"
)
_KR_RRN_RE = re.compile(
    r"(?<![0-9A-Za-z_-])(?P<value>\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])-[1-8]\d{6})(?![0-9A-Za-z_-])"
)

_KR_CONTEXT_RE = re.compile(r"[가-힯]|(?i:\bRRN\b|resident\s+registration)")

# Singapore NRIC/FIN (S/T/F/G, seven digits, mod-11 check letter).
_SG_NRIC_RE = re.compile(r"(?<![0-9A-Za-z_-])(?P<value>[STFG]\d{7}[A-Z])(?![0-9A-Za-z_-])")


def _sg_nric_valid(value: str) -> bool:
    total = sum(int(c) * w for c, w in zip(value[1:8], (2, 7, 6, 5, 4, 3, 2))) + (4 if value[0] in "TG" else 0)
    letters = "JZIHGFEDCBA" if value[0] in "ST" else "XWUTRQPNMLK"
    return letters[total % 11] == value[8]


def _cn_ric_valid(value: str) -> bool:
    total = sum(int(c) * w for c, w in zip(value[:17], (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)))
    return "10X98765432"[total % 11] == value[17].upper()


def _no_fnr_valid(digits: str) -> bool:
    d = [int(c) for c in digits]
    k1 = 11 - sum(w * x for w, x in zip((3, 7, 6, 1, 8, 9, 4, 5, 2), d)) % 11
    k1 = 0 if k1 == 11 else k1
    k2 = 11 - sum(w * x for w, x in zip((5, 4, 3, 2, 7, 6, 5, 4, 3, 2), d[:9] + [k1])) % 11
    k2 = 0 if k2 == 11 else k2
    return k1 != 10 and k2 != 10 and d[9] == k1 and d[10] == k2


# Spanish DNI/NIE (8 digits or X/Y/Z + 7 digits, mod-23 check letter), Swiss
# AHV numbers (756.xxxx.xxxx.xx, EAN-13 check digit) and Italian codici fiscali
# (16 characters, check letter). Validated, so codes of the same shape stay readable.
_ES_DNI_RE = re.compile(
    r"(?<![\w-])(?!(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])Z\b)"  # compact UTC dates
    r"(?P<value>[XYZ]?\d{7,8}-?[A-HJ-NP-TV-Z])(?![\w-])"
)
_CH_AHV_RE = re.compile(r"(?<![\w.-])(?P<value>756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2})(?![\w-]|\.\d)")
_IT_CF_RE = re.compile(r"(?<![\w-])(?P<value>[A-Z]{6}\d{2}[A-EHLMPR-T]\d{2}[A-Z]\d{3}[A-Z])(?![\w-])")
_CF_ODD = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                   [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21,
                    2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23]))


def _es_dni_valid(value: str) -> bool:
    v = value.replace("-", "")
    body, letter = v[:-1], v[-1]
    if body[0] in "XYZ":
        if len(body) != 8:
            return False
        body = str("XYZ".index(body[0])) + body[1:]
    elif len(body) != 8:
        return False
    return "TRWAGMYFPDXBNJZSQVHLCKE"[int(body) % 23] == letter


# French social security number (NIR / numéro INSEE): sex, year, month,
# department (2A/2B for Corsica), commune, order and a mod-97 key, often
# written in groups ("1 85 03 75 116 238 81").
_FR_NIR_RE = re.compile(
    r"(?<![\w.-])(?P<value>[12][ .]?\d{2}[ .]?(?:0[1-9]|1[0-2]|[2-9]\d)[ .]?(?:\d{2}|2[AB])[ .]?\d{3}[ .]?\d{3}[ .]?\d{2})(?![\w-]|\.\d)"
)


def _fr_nir_valid(value: str) -> bool:
    compact = re.sub(r"[ .]", "", value).upper()
    if len(compact) != 15:
        return False
    body = compact[:13].replace("2A", "19").replace("2B", "18")
    if not body.isdigit():
        return False
    return 97 - int(body) % 97 == int(compact[13:])


def redact_fr_nir(text: str) -> str:
    """Replace valid French social security numbers with one stable token."""
    return _FR_NIR_RE.sub(
        lambda m: stable_token("SENSITIVE_NUMBER", re.sub(r"[ .]", "", m.group("value")).upper())
        if _fr_nir_valid(m.group("value")) else m.group(0),
        text,
    )


def _ch_ahv_valid(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if len(digits) != 13:
        return False
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(digits[:12]))
    return (10 - total % 10) % 10 == int(digits[12])


def _it_cf_valid(value: str) -> bool:
    total = 0
    for i, ch in enumerate(value[:15]):
        total += _CF_ODD[ch] if i % 2 == 0 else (int(ch) if ch.isdigit() else ord(ch) - 65)
    return chr(65 + total % 26) == value[15]


def _fi_hetu_valid(value: str) -> bool:
    return _FI_HETU_CHECK[int(value[:6] + value[7:10]) % 31] == value[10]


_IBAN_RE = re.compile(
    r"(?<![A-Z0-9_])(?P<value>[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30})(?![A-Z0-9_])",
    re.IGNORECASE,
)
# ISO 13616 lengths per country. A candidate must match its country's length
# exactly, not just pass the mod-97 check (which 1 in 97 random strings do).
_IBAN_LENGTHS = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BR": 29,
    "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "DO": 28, "EE": 20, "EG": 29,
    "ES": 24, "FI": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28,
    "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20,
    "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MD": 24, "ME": 22, "MK": 19,
    "MR": 27, "MT": 31, "MU": 30, "NL": 18, "NO": 15, "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29,
    "RO": 24, "RS": 22, "SA": 24, "SC": 31, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "ST": 25, "SV": 28,
    "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
}
_PAN_RE = re.compile(r"(?<!\d)(?P<value>(?:\d[ -]?){12,18}\d)(?!\d)")

# Explicit business-reference cues take precedence over card-shape heuristics.
# We inspect both sides of a candidate because UIs commonly render "1234… (OCR)".
_NON_CARD_CUE_RE = re.compile(
    r"(?i)\b(?:ocr(?:[-\s]?nummer|[-\s]?nr)?|referens(?:nummer)?|reference|ref|"
    r"betalningsreferens|payment\s*reference|tracking(?:\s*(?:no|number))?|kolli|"
    r"sändningsnummer|kundnummer|customer\s*(?:no|number)|faktura(?:nummer)?|"
    r"invoice(?:\s*(?:no|number))?|order(?:\s*(?:no|number))?)\b"
)
_CARD_CUE_RE = re.compile(
    r"(?i)\b(?:payment\s*card|credit\s*card|debit\s*card|card\s*(?:no|number)|"
    r"kortnummer|kort\s*(?:nr|nummer)|visa|mastercard|amex|american\s+express|"
    r"discover|diners|jcb|unionpay|maestro)\b"
)

# Common card issuer ranges. This is only used for otherwise-unlabelled numeric
# strings; an explicit card cue masks any Luhn-valid 13–19 digit candidate.
_CARD_IIN_RE = re.compile(
    r"^(?:"
    r"4"
    r"|5[1-5]"
    r"|2(?:2(?:2[1-9]|[3-9]\d)|[3-6]\d{2}|7(?:[01]\d|20))"
    r"|3[47]"
    r"|3(?:0[0-5]|[68-9])"
    r"|6(?:011|5|4[4-9]|22(?:12[6-9]|1[3-9]\d|[2-8]\d{2}|9(?:[01]\d|2[0-5])))"
    r"|35(?:2[89]|[3-8]\d)"
    r"|62"
    r"|5[06789]"
    r")"
)

_SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"AKIA[0-9A-Z]{16}"
    r"|ASIA[0-9A-Z]{16}"
    r"|sk-[A-Za-z0-9_-]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{30,}"
    r"|github_pat_[A-Za-z0-9_]{30,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|(?:sk|rk|pk)_live_[A-Za-z0-9]{16,}"
    r"|AIza[0-9A-Za-z_-]{35}"
    # Other vendor tokens with fixed prefixes: GitLab, npm, Hugging Face,
    # SendGrid, Shopify, Twilio API keys, Stripe test keys, DigitalOcean, PyPI.
    r"|glpat-[A-Za-z0-9_-]{20,}"
    r"|npm_[A-Za-z0-9]{36}"
    r"|hf_[A-Za-z0-9]{30,}"
    r"|SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{20,}"
    r"|shp(?:at|ss|ca|pa)_[a-fA-F0-9]{32}"
    r"|SK[0-9a-f]{32}"
    r"|(?:sk|rk)_test_[A-Za-z0-9]{16,}"
    r"|dop_v1_[a-f0-9]{64}"
    r"|pypi-[A-Za-z0-9_-]{50,}"
    r"|whsec_[A-Za-z0-9+/]{24,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r")(?![A-Za-z0-9])"
)

_SECRET_NAME = (
    r"[A-Za-z0-9_.-]*"
    r"(?:secret|token|api[_-]?key|access[_-]?key|private[_-]?key|password|passwd|pwd|passcode|"
    r"l[öo]senord|passwort|kennwort|mot[ _-]de[ _-]passe|contrase[ñn]a|senha|wachtwoord|salasana|"
    r"passord|adgangskode|has[łl]o|parola|пароль|pin[_-]?code|access[_-]?code|"
    r"account[_-]?key|shared[_-]?access[_-]?(?:key|signature))"
    r"[A-Za-z0-9_.-]*"
)
# Secrets in a link's query string: OAuth codes and tokens, signed-URL
# signatures and session ids ("?code=4/0AY0e-g7ab", "X-Amz-Signature=…", "sid=…").
_URL_QUERY_SECRET_RE = re.compile(
    r"(?i)(?P<label>[?&;](?:code|sid|session(?:[_-]?id)?|jsessionid|phpsessid|sig|signature|x-amz-signature|"
    r"x-goog-signature|access_token|id_token|refresh_token|auth(?:_token)?|ticket|otp|key|sas)=)"
    r"(?P<value>(?![A-Z][A-Z_]*_[0-9A-F]{6}\b)[^\s&#\"'<>]{8,})"
)
# Personal profile and payment links: the handle names one person
# ("linkedin.com/in/jane-doe-123", "paypal.me/janedoe", "x.com/janedoe").
# Site sections ("x.com/home", "instagram.com/explore") stay readable; code
# hosts are left alone, where the path is usually a project or organisation.
_PROFILE_LINK_RE = re.compile(
    r"(?i)(?<![\w.-])(?P<host>(?:https?://)?(?:(?:www|m|mobile)\.)?"
    r"(?:linkedin\.com/(?:in|pub)/|paypal\.me/|paypal\.com/paypalme/|venmo\.com/(?:u/)?|cash\.app/\$|"
    r"revolut\.me/|t\.me/|(?:twitter|x|instagram|facebook|fb|tiktok|threads)\.(?:com|net)/@?|"
    r"youtube\.com/@|medium\.com/@|bsky\.app/profile/|mastodon\.social/@|xing\.com/profile/|"
    # Personal booking and meeting-room links: "calendly.com/jane-doe/30min", "acme.zoom.us/my/jane.doe".
    r"calendly\.com/|cal\.com/|savvycal\.com/|tidycal\.com/|(?:[\w-]+\.)?zoom\.us/my/|whereby\.com/))"
    r"(?P<value>(?!(?:home|explore|settings|search|i|intent|share|hashtag|login|signup|messages|notifications|"
    r"groups|events|watch|marketplace|pages|reel|reels|p|stories|accounts|about|help|policies|privacy|legal|"
    r"terms|jobs|feed|company|school|profile\.php|sharer|dialog|tag|discover|trending|for-you|foryou|"
    r"pricing|blog|features|integrations|resources|app|docs|signin|enterprise|teams|customers|"
    r"[A-Z][A-Z_]*_[0-9A-F]{6})(?![\w.-]))[A-Za-z0-9][A-Za-z0-9._-]{1,99})(?<![.])"
)
# Personal publishing hosts in text: the subdomain names one person
# ("anna-lindqvist.github.io", "janedoe.substack.com"). Product subdomains stay readable.
_PERSONAL_SUBDOMAIN_RE = re.compile(
    r"(?i)(?<![\w.-])(?P<label>(?!(?:www|app|api|help|support|blog|docs|status|pages|en|de|sv|fr|es|m)\.)"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(?P<parent>\.(?:"
    r"substack\.com|github\.io|gitlab\.io|tumblr\.com|wordpress\.com|blogspot\.com|medium\.com|"
    r"carrd\.co|notion\.site|wixsite\.com|weebly\.com|ghost\.io|hashnode\.dev|bearblog\.dev|"
    r"micro\.blog|bsky\.social|neocities\.org)(?![\w-]))"
)
# Incoming-webhook URLs carry their credential in the path: anyone holding
# the URL can post. The host stays readable, the path becomes one secret.
_WEBHOOK_URL_RE = re.compile(
    r"(?i)(?P<host>(?:https?://)?(?:hooks\.slack\.com/(?:services|workflows|triggers)/|"
    r"(?:discord(?:app)?\.com)/api/webhooks/|[\w-]+\.webhook\.office\.com/webhookb2/|"
    r"outlook\.office\.com/webhook/|chat\.googleapis\.com/v1/spaces/))"
    r"(?P<value>(?![A-Z][A-Z_]*_[0-9A-F]{6}\b)[^\s\"'<>]{8,})"
)
_SECRET_QUOTED_ASSIGN_RE = re.compile(
    rf"(?P<label>(?<![A-Za-z0-9])(?:export\s+)?{_SECRET_NAME}[\"']?\s*[:=]\s*)"
    r"(?P<quote>[\"'])(?P<value>[^\r\n\"']{4,})(?P=quote)",
    re.IGNORECASE,
)
# Settings that describe a secret rather than hold one: "token_url", "token_type",
# "password_policy", "secret_name", "api_key_header"; and URL values.
_SECRET_METADATA_NAME_RE = re.compile(
    r"(?:url|uri|endpoint|type|path|file|name|length|expiry|expires(?:_in|_at)?|ttl|policy|hint|field|label|"
    r"count|header|prefix|format|version|provider|scope|scopes|id_?field|env|location|ref)[\"']?\s*[:=]\s*$",
    re.IGNORECASE,
)


def _secret_metadata(label: str, value: str) -> bool:
    name = re.sub(r"^\s*(?:export\s+)?", "", label)
    if _SECRET_METADATA_NAME_RE.search(name) or "://" in value:
        return True
    # Documentation placeholders ("<current edit token>", "aaaa...aaaa") are not secrets.
    return bool(re.fullmatch(r"<[^<>]{1,80}>", value) or re.fullmatch(r"(.)\1{7,}", value))


# Docker/registry config: "auth": "dXNlcjpwYXNzd29yZA==" is base64 user:password.
_JSON_AUTH_RE = re.compile(r"(?P<label>[\"']auth[\"']\s*:\s*)(?P<quote>[\"'])(?P<value>[A-Za-z0-9+/]{12,}={0,2})(?P=quote)")
_SECRET_ASSIGN_RE = re.compile(
    rf"(?P<label>(?<![A-Za-z0-9])(?:export\s+)?{_SECRET_NAME}[\"']?\s*[:=]\s*)"
    r"(?P<value>[^\s\"',;]{8,})",
    re.IGNORECASE,
)
# Human-typed passwords are often shorter than the 8 characters the generic
# assignment rule needs ("pw: hunter2"). A password label followed by ":", "="
# or "is" protects 4+ characters that include a digit or symbol
# (so "the password is required" stays readable), keeping a trailing sentence full stop.
# Path-like values stay readable so shell "pwd: /home/me" output is not masked.
# Letters-only passwords ("pw: sunshine") cannot be told from help text by shape,
# so they count only after "label:" / "label=" when the value ends the line or
# sentence and is not a common form/help word ("Password: required").
_PASSWORD_HELP_WORDS = frozenset({
    "required", "optional", "incorrect", "invalid", "wrong", "correct", "forgotten", "forgot", "reset",
    "changed", "change", "expired", "expires", "hidden", "protected", "empty", "none", "null", "unset",
    "click", "here", "see", "below", "above", "enter", "set", "updated", "update", "needed", "missing",
    "weak", "strong", "medium", "ok", "okay", "yes", "no", "true", "false", "same", "blank", "sent",
    "saved", "masked", "redacted", "removed", "unknown", "default", "match", "matches", "mismatch",
    "obligatoriskt", "krävs", "glömt", "fel", "ändrat", "dolt", "tomt", "erforderlich", "requis",
})
_LETTERS_PASSWORD_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(?P<label>(?:pw|pwd|passwd|password|l[öo]senord|passwort|kennwort|wachtwoord|"
    r"salasana|passord|senha|contrase[ñn]a)\s*[:=]\s*)"
    r"(?P<value>[^\W\d_]{4,32})(?=[ \t]*(?:[.!]?[ \t]*(?:\n|$)|[.!;,][ \t]))"
)
_SHORT_PASSWORD_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(?P<label>(?:pw|pwd|passwd|password|l[öo]senord|passwort|kennwort|"
    r"mot[ _-]de[ _-]passe|contrase[ñn]a|senha|wachtwoord|salasana|passord|has[łl]o|пароль)"
    r"(?:\s*[:=]\s*|\s+is\s+)|(?:wi-?fi|wlan|network|router)\s+(?:password|l[öo]senord|key|nyckel)\s+)"
    r"(?P<value>(?![/~$.{\[(<])(?=[^\s\"',;]*[^\W_])(?=[^\s\"',;]*[\d!#%&*+?@^_|-])[^\s\"',;]{3,63}[^\s\"',;.])(?=[\s\"',;]|\.(?:\s|$)|$)"
)
# Short numeric/alphanumeric codes are only secrets when labelled: meeting
# passcodes, PINs, one-time and verification codes. A bare "PIN" needs a colon
# so "Pin 2024 roadmap" stays readable.
_PASSCODE_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?P<label>(?:(?:meeting\s+)?pass\s?code|pin[\s_-]?code|access\s?code|"
    r"(?:one[- ]time|verification|security|login|sms)\s+code|otp|"
    # The same codes in other languages ("Din engångskod är 482913",
    # "Ihr Bestätigungscode lautet 4829", "votre code de vérification : 4829").
    r"eng[åa]ngs-?kod(?:en)?|engangs-?kode(?:n)?|verifierings-?kod(?:en)?|verifiserings-?kode(?:n)?|"
    r"bekr[äa]ftelse-?kod(?:en)?|bekr[æa]ftelses-?kode(?:n)?|s[äa]kerhets-?kod(?:en)?|sikkerheds-?kode(?:n)?|"
    r"sikkerhets-?kode(?:n)?|inloggnings-?kod(?:en)?|sms-?kod(?:en)?|"
    r"(?:best[äa]tigungs|verifizierungs|sicherheits|einmal|anmelde)-?code|kenn-?code|abhol-?code|upph[äa]mtningskod(?:en)?|pick-?up\s+code|einmalpasswort|tan|(?-i:PUK)(?:[\s-]?(?i:code|kod|kode))?|"
    r"code\s+de\s+(?:v[ée]rification|confirmation|s[ée]curit[ée])|"
    r"c[óo]digo\s+de\s+(?:verificaci[óo]n|seguridad|confirmaci[óo]n)|verificatie-?code|beveiligingscode)"
    r"\s*(?:is\s+|[äe]r\s+|lautet\s+|est\s+|es\s+|[:#=]\s*)?"
    r"|(?:din|ditt|deine?|ihre?|votre|tu|su|uw|je)\s+(?:kod|kode|code|c[óo]digo)\s+(?:[äe]r|ist|lautet|est|es|is)\s*:?\s*"
    r"|kod(?:en)?\s+[äe]r\s*:?\s*|koden?\s+(?=\d{5,10}(?![A-Za-z0-9]))"
    r"|pin\s*[:#=]\s*|(?-i:PIN)\s+(?:is\s+)?)"
    r"(?P<value>\d{4,10}|(?=[A-Za-z]*\d)[A-Za-z0-9]{4,12})(?![A-Za-z0-9])"
)
# "password hunter22" without a colon: the value must mix letters and digits so
# "password reset", "password 2" and "password 1Password" stay readable.
_SPACED_PASSWORD_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(?P<label>(?:password|passwd|l[öo]senord|passwort|kennwort|wachtwoord|salasana|passord)\s+)"
    r"(?P<value>(?!1password\b)(?=[^\s\"',;]*[A-Za-z])(?=[^\s\"',;]*\d)[^\s\"',;/~$.{\[(<][^\s\"',;]{3,62}[^\s\"',;.])"
    r"(?=[\s\"',;]|\.(?:\s|$)|$)"
)
# Physical access codes open a home or building: door, gate, alarm and key box
# codes and lock combinations ("door code 4711", "Portkod 1234", "combination 12-34-56").
_ACCESS_CODE_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?P<label>(?:(?:front\s+)?(?:door|gate|entry|entrance|building|alarm|garage|keypad|key\s*box|"
    r"lock\s*box|lockbox|lock|safe|locker|padlock)\s+(?:code|combination|combo|pin)|"
    r"port(?:kod|koden)|d[öo]rrkod(?:en)?|larmkod(?:en)?|kodl[åa]s(?:et)?|t[üu]rcode|alarmcode|ovikoodi|(?:tresor|safe|garagen(?:tor)?|tor|haust[üu]r|schl[üu]ssel(?:safe|kasten|tresor)|zahlenschloss|schloss)[\s-]?code|(?:kassask[åa]p|garage|nyckelsk[åa]p|nyckelbox|hänglås|cykellås)s?-?kod(?:en)?|bike\s+lock\s+(?:code|combination|combo))"
    r"\s*(?:is\s+|[:#=-]\s*)?)"
    r"(?P<value>\d{2,4}(?:[-\s]\d{2,4}){1,3}(?![\d.])|[A-Za-z]?\d{3,10}[#*A-Za-z]?)(?![A-Za-z0-9])"
)
# Card security codes are three or four digits after their label.
_CVV_RE = re.compile(r"(?i)(?<![A-Za-z0-9])(?P<label>(?:cvv2?|cvc2?|csc)\s*(?:code\s*)?[:#=]?\s*)(?P<value>\d{3,4})(?!\d)")
_BEARER_RE = re.compile(
    r"(?i)\b(?P<label>(?:authorization\s*:\s*)?bearer\s+|authorization\s*:\s*basic\s+)"
    r"(?P<value>[A-Za-z0-9._~+/-]{16,}=*)"
)
_CONN_PW_RE = re.compile(
    r"(?i)\b(?P<pre>[a-z][a-z0-9+.-]*://[^\s:/@]*:)"
    r"(?P<value>[^\s@]{4,})(?P<post>@)"
)
_PRIVATE_KEY_BLOCK_RE = re.compile(
    r"-----BEGIN (?P<kind>[A-Z0-9 ]*PRIVATE KEY)-----"
    r"(?:.*?-----END (?P=kind)-----"
    # A block cut off before its END line (an excerpt, a truncated paste or
    # one OCR line) still hides its header fields and base64 body lines.
    r"|(?:\s*(?:(?:Proc-Type|DEK-Info|Comment):[^\n]*"
    r"|[A-Za-z0-9+/]{16,}={0,2}|(?![a-z]{1,15}\b)[A-Za-z0-9+/]{1,15}={0,2}(?=[ \t]*(?:\r?\n|$))))+)",
    re.DOTALL,
)

_US_STATES = (
    "AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|"
    "NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC"
)
# Postal addresses: a house number with a street word, a Nordic/German/Dutch
# street name with its number, a UK postcode, or a US state with its ZIP code.
_ADDRESS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ADDRESS", re.compile(
        r"(?<![\w/.-])\d{1,5}[A-Za-z]?\s+(?:[A-Z][A-Za-z'-]+\s+){1,3}"
        r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Way|Court|Ct|Place|Pl|"
        r"Parkway|Pkwy|Terrace|Close|Crescent|Highway|Hwy)\b\.?")),
    ("ADDRESS", re.compile(
        r"\b[A-ZÅÄÖÆØÜ][a-zåäöæøüß]+(?:gatan|gata|vägen|väg|gränd|torget|straße|strasse|gasse|"
        r"gade|vej|veien|vegen|gaten|straat|laan|gracht|weg|katu|tie|stræde|strede|allé|plads|plass|"
        r"str\.)\s*\d{1,4}[A-Za-z]?\b")),
    # French-style: house number first ("12 rue de la Paix", "5 bis avenue Foch").
    ("ADDRESS", re.compile(
        r"(?<![\w/.-])\d{1,4}(?:\s?(?:bis|ter))?,?\s+(?:rue|avenue|av\.|boulevard|bd|chemin|allée|impasse|place|quai|cours)\s+"
        r"(?:(?:de|du|des|la|le|l'|d')\s*)*[A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’-]+){0,2}")),
    # Italian/Iberian/Polish style: street word, name, then number ("Via Roma 1,",
    # "Rua Augusta 20", "ul. Marszałkowska 1").
    ("ADDRESS", re.compile(
        r"\b(?:Via|Viale|Piazza|Largo|Vicolo|Rua|Travessa|Carrer|Passeig|Paseo|Plaza|Avenida|Avda\.|ul\.|al\.|"
        r"Calle|Carrera|Camino|Ronda|Rambla|Rue|Chemin|Quai|Boulevard)\s*"
        r"(?:(?:de|del|della|dei|degli|da|do|dos|das|la|le|les)\s+|l['’]|d['’])*[A-ZÀ-ÝĄĆĘŁŃÓŚŹŻ][\wąćęłńóśźż'’-]+(?:\s+[A-ZÀ-ÝĄĆĘŁŃÓŚŹŻ][\wąćęłńóśźż'’-]+){0,2},?\s+\d{1,4}[A-Za-z]?(?:/\d{1,4}[A-Za-z]?)?\b"
        # Then a comma, the end of the line or a postcode -- not "Via Slack 2 times".
        r"(?=\s*(?:,|$|\n|\d{2}-?\d{3}\b|\d{4,5}\b))")),
    # Norwegian/Danish street word after a genitive name: "Karl Johans gate 22",
    # "Thorvald Meyers gate 5", "Kongens gade 3".
    ("ADDRESS", re.compile(
        r"\b(?:[A-ZÆØÅ][\w'’-]+\s+){0,2}[A-ZÆØÅ][\w'’-]*s\s+(?:gate|gata|gade|vei|vej|allé|plass|plads|torg)\s+\d{1,4}[A-Za-z]?\b")),
    # Post office boxes: "PO Box 1234", or "Box 77," followed by a town.
    ("ADDRESS", re.compile(r"\b(?:P\.?\s?O\.?\s?Box|Postbox|Boîte postale)\s+\d{1,6}\b|\bPostfach\s+\d{1,6}(?:\s\d{2}){0,3}\b"
                            r"|\bBox\s+\d{1,6}(?=,\s*(?:[A-ZÅÄÖ][a-zåäö]{2,}|\d{3}\s?\d{2}\b))")),
    # Swedish flat numbers ("lgh 1102", "Lägenhetsnummer 1102") are always four digits.
    ("ADDRESS", re.compile(r"\b(?i:lgh\.?|l[äa]genhet(?:snummer|snr)?|lgh-?nr\.?)\s*:?\s*\d{4}\b")),
    ("POSTCODE", re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s\d[A-Z]{2}\b")),
    # Swedish/Finnish/Greek-style "114 55 Stockholm": only with the town after it.
    ("POSTCODE", re.compile(r"(?:(?<=, )|(?<=^))\d{3} \d{2}(?=\s+[A-ZÅÄÖ][a-zåäö]{2,})")),
    ("POSTCODE", re.compile(r"\b(?:" + _US_STATES + r")\s\d{5}(?:-\d{4})?\b")),
    # Dutch "1012 LG Amsterdam" after a comma, with the town after it.
    ("POSTCODE", re.compile(r"(?:(?<=, )|(?<=^))\d{4} ?(?!SA|SD|SS|MB|KB|GB|TB|PB|AM|PM|AD|BC|CE)[A-Z]{2}(?=\s+[A-Z][a-z]{2,})")),
    # Canadian "ON M5H 2M9" and Australian "NSW 2000" after their province/state.
    ("POSTCODE", re.compile(r"\b(?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)\s[A-Z]\d[A-Z]\s?\d[A-Z]\d\b")),
    ("POSTCODE", re.compile(r"\b(?:NSW|VIC|QLD|TAS|ACT)\s\d{4}\b")),
    # Brazilian CEP after a state ("SP, 01310-200") and Japanese "〒100-0005".
    ("POSTCODE", re.compile(r"(?<=\b[A-Z]{2}, )\d{5}-\d{3}\b|〒\s?\d{3}-\d{4}")),
)
# A labelled postcode: "ZIP 94105", "PLZ 80331", "Postnummer 114 51", "CEP 01310-200".
_LABELLED_POSTCODE_RE = re.compile(
    r"(?P<label>\b(?i:zip(?:\s*code)?|post\s*code|postal\s+code|postnummer|postnr|plz|cep|code\s+postal|c[óo]digo\s+postal)"
    r"\s*[:#.]?\s*)(?P<value>\d{3}\s?\d{2}|\d{5}(?:-\d{3,4})?|\d{4}(?:\s?[A-Z]{2})?|[A-Z]\d[A-Z]\s?\d[A-Z]\d)(?![\w-])"
)
# The postcode right after an address token: "ADDRESS_x, 10115 Berlin".
_POSTCODE_AFTER_ADDRESS_RE = re.compile(
    r"(?P<lead>ADDRESS_[0-9A-F]{6,10},?\s+)(?P<value>\d{4,5}|\d{2}-\d{3}|\d{5}-\d{3}|\d{4}-\d{3}|\d{4}\s?[A-Z]{2})"
    r"(?=\s+[A-ZÅÄÖÆØÉ][\w-]{2,}|\s*(?:,|$))"
)

# The flat, floor or stairwell part written next to a street address belongs
# to it: "Calle Mayor 5, 3º B", "Mannerheimintie 5 A 7", "Keizersgracht 123-H",
# "Flat 2, 14 Baker Street", "Main St 5 Apt 4B".
_ADDRESS_UNIT_AFTER_RE = re.compile(
    r"(?P<tok>ADDRESS_[0-9A-F]{6,10})(?P<unit>-(?:[A-H]|I{1,3}|hs|bis)(?![\w-])"
    r"|\s(?:[A-H]\s)?\d{1,2}\s?tr\.?(?![\w-])"  # Swedish floor: "Storgatan 5 B 2 tr"
    r"|\s[A-H]\s?\d{1,3}(?![\w-])"
    r"|,?\s*\d{1,2}\s?[ºª°]\s?(?:[A-H]|izq(?:da|uierda)?\.?|dcha\.?|derecha|dr\.?|th\.?|tv\.?)?(?![\w-])"
    r"|,?\s(?i:apt\.?|apartment|unit|suite|ste\.?|lgh\.?|flat)\s*#?\s*\d{1,5}[A-Za-z]?(?![\w-]))"
)
_ADDRESS_UNIT_BEFORE_RE = re.compile(
    r"(?P<unit>\b(?:Flat|Apt\.?|Apartment|Unit|Suite)\s+#?\d{1,5}[A-Za-z]?,?\s+)(?P<tok>ADDRESS_[0-9A-F]{6,10})"
)


def _redact_addresses(text: str) -> str:
    def repl(m: re.Match[str], kind: str) -> str:
        if _ISSUE_NUMBER_BEFORE_RE.search(m.string, max(0, m.start() - 40), m.start()):
            return m.group(0)  # "PR 1800 Main Street fix": a ticket number, not a house
        return stable_token(kind, re.sub(r"\s+", " ", m.group(0)).casefold())
    for kind, pattern in _ADDRESS_PATTERNS:
        text = pattern.sub(lambda m, _k=kind: repl(m, _k), text)
    for _ in range(2):  # "Flat 2, 14 Baker St Apt 3" can carry both
        text = _ADDRESS_UNIT_AFTER_RE.sub(
            lambda m: stable_token("ADDRESS", (m.group("tok") + re.sub(r"\s+", " ", m.group("unit"))).casefold()), text)
        text = _ADDRESS_UNIT_BEFORE_RE.sub(
            lambda m: stable_token("ADDRESS", (re.sub(r"\s+", " ", m.group("unit")) + m.group("tok")).casefold()), text)
    text = _LABELLED_POSTCODE_RE.sub(
        lambda m: m.group(0) if m.group("label").casefold().startswith("zip") and not re.fullmatch(r"\d{5}(?:-\d{4})?", m.group("value"))
        else m.group("label") + stable_token("POSTCODE", re.sub(r"\s+", " ", m.group("value")).casefold()), text)
    return _POSTCODE_AFTER_ADDRESS_RE.sub(
        lambda m: m.group("lead") + stable_token("POSTCODE", re.sub(r"\s+", " ", m.group("value")).casefold()), text)


# "jane [at] acme [dot] com", "jane(at)acme.com": written
# as a plain address so the email detector gives it the same token as jane@acme.com.
_AT = r"\s*[\[({]\s*at\s*[\])}]\s*"
_DOT = r"(?:\s*[\[({]\s*dot\s*[\])}]\s*|\s+dot\s+|\.)"
_OBFUSCATED_EMAIL_RE = re.compile(
    r"(?<![\w.@-])(?P<local>[A-Za-z0-9][A-Za-z0-9._%+-]*)" + _AT +
    r"(?P<domain>[A-Za-z0-9-]+(?:" + _DOT + r"[A-Za-z0-9-]+)*)" + _DOT +
    r"(?P<tld>[A-Za-z]{2,24})(?![\w@])", re.IGNORECASE)


# Fully spelled out, without brackets: "lena at firma dot se". Both bare words
# must be present and the last label must be a common top-level domain, so
# "meet at noon" or "at home dot matrix" stay readable.
_SPELLED_EMAIL_RE = re.compile(
    r"(?<![\w.@-])(?P<local>[a-z0-9][a-z0-9._%+-]*)\s+at\s+"
    r"(?P<domain>[a-z0-9-]+(?:\s+dot\s+[a-z0-9-]+)*)\s+dot\s+"
    r"(?P<tld>com|org|net|io|se|nu|fi|no|dk|de|nl|be|fr|es|it|pt|ch|at|pl|uk|ie|us|ca|au|nz|in|co|edu|gov|eu|me|dev|ai)(?![\w@])",
    re.IGNORECASE)
# UK National Insurance numbers written in groups: "QQ 12 34 56 C".
# With an "NI number" label any two prefix letters count (HMRC's own examples
# use the otherwise invalid "QQ"); without one only valid prefixes and spaces.
_NINO_SPACED_RE = re.compile(
    r"(?P<label>(?i:\b(?:ni\s+(?:number|no\.?)|nino|national\s+insurance(?:\s+(?:number|no\.?))?)\s*[:#]?\s*))?"
    r"(?<![A-Za-z0-9])(?P<value>[A-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D])(?![A-Za-z0-9])")
_NINO_PREFIX_RE = re.compile(r"[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]")


def _is_given_name(word: str) -> bool:
    try:
        from server.contextual_redaction import FIRST_NAMES
    except Exception:
        return False
    return word.casefold() in FIRST_NAMES


def _deobfuscate_emails(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        domain = re.sub(_DOT, ".", m.group("domain"), flags=re.IGNORECASE)
        return f"{m.group('local')}@{domain}.{m.group('tld')}"
    def spelled(m: re.Match[str]) -> str:
        local = m.group("local")
        # "find us at acme dot com" is a website, not a mailbox: the local part
        # must look like an address (a separator or digit) or be a given name.
        if not re.search(r"[._%+\-\d]", local) and not _is_given_name(local):
            return m.group(0)
        domain = re.sub(r"\s+dot\s+", ".", m.group("domain"), flags=re.IGNORECASE)
        return f"{m.group('local')}@{domain}.{m.group('tld')}"

    text = _OBFUSCATED_EMAIL_RE.sub(repl, text)
    return _SPELLED_EMAIL_RE.sub(spelled, text)


_MAC_RE = re.compile(r"(?<![\w:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![\w:-])")
# IPv4 only with a network cue before it or a port/prefix after it, so version
# numbers ("Python 3.11.9.1") stay readable.
_IPV4_RE = re.compile(
    r"(?:(?P<cue>\b(?:ip|ipv4|ip\s+address|from|host|server|client|remote|peer|ssh|ping|via|src|dst|source|destination)\b\s*[:=]?\s*)"
    r"|(?<=@))?"
    r"(?<![\w.])(?P<ip>(?:\d{1,3}\.){3}\d{1,3})(?![\w]|\.\d)(?P<port>(?::\d{1,5}|/\d{1,2})(?!\d))?",
    re.IGNORECASE)
_IPV6_RE = re.compile(r"(?<![\w:.])(?P<ip>(?=[0-9A-Fa-f:]*:[0-9A-Fa-f:]*:)[0-9A-Fa-f:]{3,39})(?![\w:]|\.\w)")
_PRIVATE_V4 = ("10.", "127.", "169.254.", "192.168.", "0.") + tuple(f"172.{n}." for n in range(16, 32))


def _redact_network_ids(text: str) -> str:
    import ipaddress
    text = _MAC_RE.sub(lambda m: stable_token("DEVICE_ID", re.sub(r"[:-]", "", m.group(0)).casefold()), text)

    def v4(m: re.Match[str]) -> str:
        ip = m.group("ip")
        if not (m.group("cue") or m.group("port") or m.start() > 0 and m.string[m.start() - 1] == "@"):
            return m.group(0)
        try:
            ipaddress.IPv4Address(ip)
        except ValueError:
            return m.group(0)
        if ip.startswith(_PRIVATE_V4):
            return m.group(0)  # internal hosts, not a person's address
        return m.group(0).replace(ip, stable_token("IP_ADDRESS", ip), 1)
    text = _IPV4_RE.sub(v4, text)

    def v6(m: re.Match[str]) -> str:
        ip = m.group("ip")
        try:
            addr = ipaddress.IPv6Address(ip)
        except ValueError:
            return m.group(0)
        if addr.is_loopback or addr.is_link_local or addr.is_unspecified:
            return m.group(0)
        return stable_token("IP_ADDRESS", addr.compressed)
    return _IPV6_RE.sub(v6, text)


# Account names in home folders and shell prompts usually carry the person's
# name: "/Users/priya.raman/...", "C:\Users\JaneDoe\...", "jdoe@host: ~".
_GENERIC_ACCOUNTS = frozenset({
    "me", "root", "admin", "administrator", "user", "users", "guest", "public", "shared", "default",
    "default user", "all users", "runner", "ubuntu", "ec2-user", "vagrant", "docker", "node", "www-data",
    "nobody", "postgres", "git", "pi", "dev", "developer", "test", "home", "~",
})
_HOME_DIR_RE = re.compile(r"(?i)(?P<pre>(?:^|(?<=[\s\"'(=:]))(?:[A-Z]:)?[\\/](?:users|home)[\\/])(?P<user>[^\\/\s:\"'<>|]{1,64})")
# Network home shares: "\\fileserver\home$\pshah\...", "\\nas\users\anna.berg".
_UNC_HOME_RE = re.compile(
    r"(?i)(?P<pre>\\\\[\w.-]+\\(?:home|homes|users?|profiles?|userdata|redirect(?:ed|ion)?)\$?\\)"
    r"(?P<user>[^\\/\s:\"'<>|]{1,64})"
)
_PROMPT_RE = re.compile(r"(?<![\w.@:/-])(?P<user>[A-Za-z_][A-Za-z0-9._-]{0,31})@(?P<host>[A-Za-z0-9][A-Za-z0-9.-]{0,62})(?=:)")
_PERSONAL_HOST_RE = re.compile(r"\b[A-Z][a-z]+(?:'s|s)?-(?:MacBook(?:-(?:Pro|Air))?|iMac|Mac(?:-mini)?|PC|Laptop|Desktop)\b")


def _redact_user_paths(text: str) -> str:
    def account(name: str) -> str:
        # "\ue000" marks an already-tokenized value shielded from the detectors.
        return name if (name.casefold() in _GENERIC_ACCOUNTS or _ALREADY_TOKEN_RE.fullmatch(name)
                        or "\ue000" in name) \
            else stable_token("USER", name.casefold())
    text = _HOME_DIR_RE.sub(lambda m: m.group("pre") + account(m.group("user")), text)
    text = _UNC_HOME_RE.sub(lambda m: m.group("pre") + account(m.group("user")), text)
    text = _PROMPT_RE.sub(lambda m: account(m.group("user")) + "@" + m.group("host"), text)
    return _PERSONAL_HOST_RE.sub(lambda m: stable_token("USER", m.group(0).casefold()), text)


_BR_CPF_RE = re.compile(r"(?<![\w.-])\d{3}\.\d{3}\.\d{3}-\d{2}(?![\w-]|\.\d)")


def _cpf_valid(value: str) -> bool:
    d = [int(c) for c in re.sub(r"\D", "", value)]
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        check = sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10
        if check != d[n]:
            return False
    return True


_ISSUE_NUMBER_BEFORE_RE = re.compile(
    r"\b(?:pr|pull\s+request|issue|ticket|bug|version|v|release|build|sprint|step|chapter|page|line|item)\s*$",
    re.IGNORECASE)


# Wallet addresses identify a person's funds; precise coordinates their location.
_ETH_ADDRESS_RE = re.compile(r"(?<![\w])0x[0-9a-fA-F]{40}(?![\w])")
_BECH32_ADDRESS_RE = re.compile(r"(?<![\w])(?:bc|tb|ltc)1[ac-hj-np-z02-9]{25,87}(?![\w])")
_LEGACY_BTC_RE = re.compile(
    r"(?i:(?P<cue>\b(?:wallet|btc|bitcoin|address)\b\s*[:=#-]?\s*))(?P<value>[13][a-km-zA-HJ-NP-Z1-9]{25,34})(?![\w])"
)
# Monero addresses are 95 base58 characters (106 for integrated ones) that start with 4 or 8.
_MONERO_ADDRESS_RE = re.compile(r"(?<![\w])[48][1-9A-HJ-NP-Za-km-z]{94}(?:[1-9A-HJ-NP-Za-km-z]{11})?(?![\w])")
# Wallet private keys: a Bitcoin WIF key (51 characters from 5H/5J/5K, 52 from
# K or L) and BIP32 extended private keys (xprv, tprv, yprv, zprv).
_WALLET_PRIVATE_KEY_RE = re.compile(
    r"(?<![\w])(?:5[HJK][1-9A-HJ-NP-Za-km-z]{49}|[KL][1-9A-HJ-NP-Za-km-z]{51}|[xtyz]prv[1-9A-HJ-NP-Za-km-z]{107})(?![\w])"
)
_SEED_PHRASE_RE = re.compile(
    r"(?i)(?P<label>\b(?:(?:secret\s+)?(?:seed|recovery|backup)\s+phrase|mnemonic(?:\s+phrase)?|seed\s+words)\s*[:=-]?\s*)"
    r"(?P<value>[a-z]{3,8}(?:[\s,]+[a-z]{3,8}){11,23})\b"
)
_KEY_CODE_RE = re.compile(
    r"(?i)(?P<label>\b(?:(?:recovery|backup|restore)\s+codes?|licen[cs]e\s+key|product\s+key|activation\s+(?:key|code)|"
    r"serial\s+key|registration\s+key)\s*[:=#-]?\s*)"
    r"(?P<value>(?=[A-Za-z0-9-]*\d)[A-Za-z0-9]{2,}(?:-[A-Za-z0-9]{2,}){1,9}|(?=[A-Za-z]*\d)[A-Za-z0-9]{8,64}|"
    r"(?-i:[A-Z0-9]{4,6}(?:-[A-Z0-9]{4,6}){3,7}))(?![\w-])"
)
# Further codes in a backup/recovery code list ("backup codes 1234 5678 8765 4321")
# after the first one has become a token.
_KEY_CODE_LIST_TAIL_RE = re.compile(
    r"(?P<head>SECRET_[0-9A-F]{6,10}(?:[ \t]*[,;]?[ \t]+SECRET_[0-9A-F]{6,10}){0,15}[ \t]*[,;]?[ \t]+)"
    r"(?P<value>(?=[A-Za-z0-9-]*\d)[A-Za-z0-9]{2,}(?:-[A-Za-z0-9]{2,}){0,5})(?![\w-])"
)
_KEY_CODE_LIST_LABEL_RE = re.compile(r"(?i)\b(?:recovery|backup|restore)\s+codes\s*[:=#-]?\s*$")
_COORD = r"-?\d{1,3}\.\d{4,}"
_GEO_RE = re.compile(
    r"(?i)(?<![\w.])(?:lat(?:itude)?\.?\s*[:=]?\s*)?(?P<lat>" + _COORD + r")(?:\s*°)?(?:\s*(?P<ns>[NS]))?"
    r"\s*[,;/]?\s*(?:lon(?:g|gitude)?\.?\s*[:=]?\s*)?(?P<lon>" + _COORD + r")(?:\s*°)?(?:\s*(?P<ew>[EW]))?(?![\w]|\.\d)"
)


# Degrees-minutes-seconds coordinates ("59°19'46\"N 18°04'07\"E") name a place by
# their hemisphere letters; they get the same token as the decimal form.
_DMS_RE = re.compile(
    r"(?<![\w.])(?P<lad>\d{1,2})\s*°\s*(?P<lam>\d{1,2})\s*['′]\s*(?:(?P<las>\d{1,2}(?:\.\d+)?)\s*(?:[\"″]|'')\s*)?(?P<ns>[NS])"
    r"[\s,;/]*(?P<lod>\d{1,3})\s*°\s*(?P<lom>\d{1,2})\s*['′]\s*(?:(?P<los>\d{1,2}(?:\.\d+)?)\s*(?:[\"″]|'')\s*)?(?P<ew>[EWO])(?![\w])"
)


def _dms_token(m: re.Match[str]) -> str:
    lat = int(m.group("lad")) + int(m.group("lam")) / 60 + float(m.group("las") or 0) / 3600
    lon = int(m.group("lod")) + int(m.group("lom")) / 60 + float(m.group("los") or 0) / 3600
    if lat > 90 or lon > 180 or int(m.group("lam")) >= 60 or int(m.group("lom")) >= 60:
        return m.group(0)
    lat = -lat if m.group("ns") == "S" else lat
    lon = -lon if m.group("ew") == "W" else lon
    return stable_token("LOCATION", f"{lat:.4f},{lon:.4f}")


def _redact_code_list_tails(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        if not _KEY_CODE_LIST_LABEL_RE.search(text[max(0, m.start() - 40):m.start()]):
            return m.group(0)
        return m.group("head") + stable_token("SECRET", m.group("value"))
    previous = None
    while previous != text:  # one more code of the list per pass
        previous = text
        text = _KEY_CODE_LIST_TAIL_RE.sub(repl, text)
    return text


_GEO_CUE_RE = re.compile(r"(?i)\b(?:gps|location|loc|coords?|coordinates|position|pos|pin|map|geo|lat/?lon[g]?)\b\W*$")


def _redact_wallets_and_locations(text: str) -> str:
    text = _ETH_ADDRESS_RE.sub(lambda m: stable_token("CRYPTO_ADDRESS", m.group(0).lower()), text)
    text = _BECH32_ADDRESS_RE.sub(lambda m: stable_token("CRYPTO_ADDRESS", m.group(0).lower()), text)
    text = _LEGACY_BTC_RE.sub(lambda m: m.group("cue") + stable_token("CRYPTO_ADDRESS", m.group("value")), text)
    text = _MONERO_ADDRESS_RE.sub(lambda m: stable_token("CRYPTO_ADDRESS", m.group(0)), text)
    text = _WALLET_PRIVATE_KEY_RE.sub(lambda m: stable_token("SECRET", m.group(0)), text)
    text = _SEED_PHRASE_RE.sub(lambda m: m.group("label") + stable_token("SECRET", " ".join(m.group("value").split())), text)
    text = _KEY_CODE_RE.sub(lambda m: m.group("label") + stable_token("SECRET", m.group("value")), text)
    text = _redact_code_list_tails(text)
    text = _DMS_RE.sub(_dms_token, text)

    def geo(m: re.Match[str]) -> str:
        lat, lon = float(m.group("lat")), float(m.group("lon"))
        if abs(lat) > 90 or abs(lon) > 180:
            return m.group(0)
        # A bare pair of decimals ("Price 12.5000, 13.2500") is not a place:
        # require a lat/lon label, a hemisphere letter, a location cue or
        # GPS-like precision on both numbers.
        labelled = m.group(0)[:1].isalpha() or m.group("ns") or m.group("ew")
        cued = _GEO_CUE_RE.search(text[max(0, m.start() - 24):m.start()])
        precise = min(len(m.group("lat").split(".")[1]), len(m.group("lon").split(".")[1])) >= 5
        if not (labelled or cued or precise):
            return m.group(0)
        return stable_token("LOCATION", f"{lat:.4f},{lon:.4f}")
    return _GEO_RE.sub(geo, text)


_BIRTH_LABEL_RE = re.compile(
    r"(?i)\b(?:date[\s_]*of[\s_]*birth|dob|birth[\s_]*date|birthday|geburtstag|f\u00f6delsedag|f\u00f8dselsdag|verjaardag|cumplea\u00f1os|born|f\u00f6delsedatum|f\u00f8dselsdato|geburtsdatum)\b"
)
_DATE_SHAPED_RE = re.compile(r"\d{1,4}[-./]\d{1,2}[-./]\d{1,4}|\d{6,8}")
_MONTH_NUMBERS = {
    "jan": 1, "feb": 2, "mar": 3, "m\u00e4r": 3, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dec": 12, "dez": 12,
}


def _canonical_birth_date(value: str) -> str | None:
    """ISO form of a birth date, or None when the format or day/month order is unclear."""
    import datetime as _dt

    v = value.strip().casefold()
    y = m = d = None
    if iso := re.fullmatch(r"(\d{4})[-./]?(\d{1,2})[-./]?(\d{1,2})", v) if not v.isdigit() or len(v) == 8 else None:
        y, m, d = (int(x) for x in iso.groups())
    elif num := re.fullmatch(r"(\d{1,2})([-./])(\d{1,2})\2(\d{4})", v):
        a, sep, b, y = int(num.group(1)), num.group(2), int(num.group(3)), int(num.group(4))
        if sep == "." or a > 12:  # dotted dates are day-first everywhere they are used
            d, m = a, b
        elif b > 12:
            m, d = a, b
        else:
            return None  # 03/04/1985 could be either
    else:
        words = re.findall(r"[a-z\u00e4]+|\d+", v)
        month = next((n for w in words if not w.isdigit() for k, n in _MONTH_NUMBERS.items() if w.startswith(k)), None)
        digits = [int(w) for w in words if w.isdigit()]
        years = [x for x in digits if x > 31]
        days = [x for x in digits if x <= 31]
        if month and len(years) == 1 and len(days) == 1:
            y, m, d = years[0], month, days[0]
    try:
        return _dt.date(y, m, d).isoformat() if y else None
    except (TypeError, ValueError):
        return None


_ALREADY_TOKEN_RE = re.compile(
    r"^(?:PERSONNUMMER|PATIENT_ID|JOURNAL_ID|CASE_ID|ACCOUNT_ID|BANK_ACCOUNT|ORG_ID|IBAN|PAYMENT_CARD|SENSITIVE_NUMBER|SECRET|PERSON|OCR_REFERENCE|ADDRESS|POSTCODE|IP_ADDRESS|DEVICE_ID|USER|CRYPTO_ADDRESS|LOCATION)_[0-9A-F]{6}$"
)
_LEGACY_OCR_TOKEN_RE = re.compile(
    r"(?P<cue>\b(?:ocr(?:[-\s]?(?:nummer|nr))?|referens(?:nummer)?|betalningsreferens|payment\s*reference)\b"
    r"[^A-Za-z0-9]{0,16})PAYMENT_CARD_(?P<digest>[0-9A-F]{6})",
    re.IGNORECASE,
)

_STRUCTURED_ID_KINDS = {
    "personnummer": "PERSONNUMMER",
    "personnr": "PERSONNUMMER",
    "pnr": "PERSONNUMMER",
    "samordningsnummer": "PERSONNUMMER",
    "samordningsnr": "PERSONNUMMER",
    "patientid": "PATIENT_ID",
    "patientnr": "PATIENT_ID",
    "patientnummer": "PATIENT_ID",
    "patientennummer": "PATIENT_ID",
    "patientenid": "PATIENT_ID",
    "journalid": "JOURNAL_ID",
    "journalnr": "JOURNAL_ID",
    "journalnummer": "JOURNAL_ID",
    "caseid": "CASE_ID",
    "casenumber": "CASE_ID",
    "casenr": "CASE_ID",
    "ärendeid": "CASE_ID",
    "ärendenr": "CASE_ID",
    "ärendenummer": "CASE_ID",
    "aktenzeichen": "CASE_ID",
    "accountid": "ACCOUNT_ID",
    "accountnumber": "ACCOUNT_ID",
    "accountnr": "ACCOUNT_ID",
    "kontoid": "ACCOUNT_ID",
    "kontonr": "ACCOUNT_ID",
    "kontonummer": "ACCOUNT_ID",
    "iban": "IBAN",
    "cardnumber": "PAYMENT_CARD",
    "kortnummer": "PAYMENT_CARD",
    "organisationsnummer": "ORG_ID",
    "orgnummer": "ORG_ID",
}


def _data_dir() -> Path:
    return Path(os.getenv("WORKFLOW_OBSERVER_DATA", ROOT / "data"))


def _local_key() -> bytes:
    data_dir = _data_dir()
    identity_path = data_dir / "identity.json"
    try:
        identity = json.loads(identity_path.read_text(encoding="utf-8"))
        installation_id = str(identity.get("installation_id") or "").strip()
        if installation_id:
            return hashlib.sha256(("openworkgraph-sensitive:" + installation_id).encode("utf-8")).digest()
    except Exception:
        pass

    key_path = data_dir / ".sensitive_identifier_key"
    try:
        raw = key_path.read_text(encoding="ascii").strip()
        if raw:
            try:
                os.chmod(key_path, 0o600)
            except Exception:
                pass
            return bytes.fromhex(raw)
    except Exception:
        pass

    key = secrets.token_bytes(32)
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        key_path.write_text(key.hex(), encoding="ascii")
        try:
            os.chmod(key_path, 0o600)
        except Exception:
            pass
    except Exception:
        pass
    return key


# Hosted callers (the gateway) must not read or create a device-local key file
# and need principal-scoped tokens; they install a minting function here for
# the duration of one redaction call.
_TOKEN_MINTER: contextvars.ContextVar[Any] = contextvars.ContextVar("owg_token_minter", default=None)


@contextlib.contextmanager
def token_minter(mint):
    """Route stable_token(kind, canonical) through ``mint`` inside this block."""
    handle = _TOKEN_MINTER.set(mint)
    try:
        yield
    finally:
        _TOKEN_MINTER.reset(handle)


def stable_token(kind: str, canonical: str) -> str:
    normalized = re.sub(r"\s+", "", str(canonical or "")).casefold()
    mint = _TOKEN_MINTER.get()
    if mint is not None:
        return mint(kind.upper(), kind.casefold() + ":" + normalized)
    digest = hmac.new(
        _local_key(),
        (kind.casefold() + ":" + normalized).encode("utf-8", errors="ignore"),
        hashlib.sha256,
    ).hexdigest()[:6].upper()
    return f"{kind.upper()}_{digest}"


def _luhn_checksum_valid(value: str) -> bool:
    digits = re.sub(r"\D", "", str(value or ""))
    if not digits:
        return False
    total = 0
    parity = len(digits) % 2
    for index, char in enumerate(digits):
        digit = int(char)
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _luhn_valid(value: str) -> bool:
    return len(value) == 10 and value.isdigit() and _luhn_checksum_valid(value)


def _iban_valid(value: str) -> bool:
    canonical = re.sub(r"\s+", "", str(value or "")).upper()
    if not 15 <= len(canonical) <= 34:
        return False
    if _IBAN_LENGTHS.get(canonical[:2]) != len(canonical):
        return False
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]+", canonical):
        return False
    rearranged = canonical[4:] + canonical[:4]
    remainder = 0
    for char in rearranged:
        fragment = char if char.isdigit() else str(ord(char) - 55)
        for digit in fragment:
            remainder = (remainder * 10 + int(digit)) % 97
    return remainder == 1


def _date_shape_valid(date_digits: str) -> bool:
    if len(date_digits) == 8:
        years = [int(date_digits[:4])]
        month = int(date_digits[4:6])
        day = int(date_digits[6:8])
    elif len(date_digits) == 6:
        yy = int(date_digits[:2])
        years = [1900 + yy, 2000 + yy]
        month = int(date_digits[2:4])
        day = int(date_digits[4:6])
    else:
        return False

    if day >= 61:
        day -= 60
    if not 1 <= day <= 31:
        return False
    for year in years:
        try:
            date(year, month, day)
            return True
        except ValueError:
            continue
    return False


def _personnummer_is_sensitive(match: re.Match[str], text: str) -> bool:
    date_digits = match.group("date")
    serial = match.group("serial")
    if not _date_shape_valid(date_digits):
        return False

    canonical = date_digits[-6:] + serial
    if _luhn_valid(canonical):
        return True

    if match.group("sep") in {"-", "+"}:
        return True

    prefix = text[max(0, match.start() - 48):match.start()]
    return bool(_PERSONNUMMER_CUE_RE.search(prefix))


def _person_token_for_personnummer(canonical: str) -> str:
    return stable_token("PERSON", canonical)


def structured_identifier_kind(field_name: str) -> str | None:
    normalized = re.sub(r"[^0-9A-Za-zÅÄÖåäö]+", "", str(field_name or "")).casefold()
    return _STRUCTURED_ID_KINDS.get(normalized)


def tokenize_structured_identifier(field_name: str, value: str) -> str:
    raw = str(value or "")
    kind = structured_identifier_kind(field_name)
    if not raw or not kind or _ALREADY_TOKEN_RE.fullmatch(raw):
        return raw
    textual = redact_sensitive_identifiers(raw, redact_adjacent_name=False)
    if textual != raw:
        return textual
    canonical = re.sub(r"\s+", "", raw)
    return stable_token(kind, canonical)


def _nearby_has(pattern: re.Pattern[str], text: str, start: int, end: int, *, radius: int = 32) -> bool:
    before = text[max(0, start - radius):start]
    after = text[end:min(len(text), end + radius)]
    return bool(pattern.search(before) or pattern.search(after))


# Any OpenWorkGraph privacy token: KIND_HEX6, including multi-part kinds such as
# PAYMENT_CARD_x, PERSONNUMMER_x, EMAIL_x, PHONE_x.
_OWG_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])(?:[A-Z][A-Z0-9]*_)+[0-9A-F]{6}(?![A-Za-z0-9_])")
_SHIELD_RE = re.compile("\ue000([\ue100-\uefff])\ue001")


def _shield_tokens(text: str) -> tuple[str, list[str]]:
    tokens: list[str] = []

    def keep(match: re.Match[str]) -> str:
        if len(tokens) >= 0xE00:  # more tokens than placeholders: leave the rest as they are
            return match.group(0)
        tokens.append(match.group(0))
        return "\ue000" + chr(0xE100 + len(tokens) - 1) + "\ue001"

    return _OWG_TOKEN_RE.sub(keep, text), tokens


# Canonical UUIDs are record and resource references, not personal numbers.
# Their digit groups must never be read as a card, personnummer or phone number
# ("55721795-8346-..." is not a card), so they are shielded whole.
UUID_RE = re.compile(r"(?<![\w-])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}(?![\w-])")
_UUID_SHIELD_RE = re.compile("\ue002([\uf000-\uf8ff])\ue003")


_SECRET_BEFORE_UUID_RE = re.compile(
    rf"(?:{_SECRET_NAME}[\"']?\s*[:=]\s*[\"']?|\bbearer\s+|\b(?:pass\s?code|pin|otp)\s*[:=]?\s*)$", re.IGNORECASE)


def shield_uuids(text: str) -> tuple[str, list[str]]:
    """Swap canonical UUIDs for placeholders no detector matches; see unshield_uuids."""
    found: list[str] = []

    def keep(match: re.Match[str]) -> str:
        if len(found) > 0xF8FF - 0xF000:
            return match.group(0)
        if _SECRET_BEFORE_UUID_RE.search(match.string, max(0, match.start() - 80), match.start()):
            return match.group(0)  # "_authToken=<uuid>", "Bearer <uuid>": a credential, not a reference
        found.append(match.group(0))
        return "\ue002" + chr(0xF000 + len(found) - 1) + "\ue003"

    return UUID_RE.sub(keep, text), found


def unshield_uuids(text: str, found: list[str]) -> str:
    if not found:
        return text
    return _UUID_SHIELD_RE.sub(lambda m: found[ord(m.group(1)) - 0xF000], text)


def _unshield_tokens(text: str, tokens: list[str]) -> str:
    if not tokens:
        return text
    return _SHIELD_RE.sub(lambda m: tokens[ord(m.group(1)) - 0xE100], text)


def redact_sensitive_identifiers(text: str, *, redact_adjacent_name: bool = False) -> str:
    """Pseudonymize identifiers, also when written with Unicode spacing, dash or width variants."""
    from .text_variants import detect_on_plain

    return detect_on_plain(
        str(text or ""),
        lambda plain: _redact_sensitive_identifiers(plain, redact_adjacent_name=redact_adjacent_name),
    )


def _redact_sensitive_identifiers(text: str, *, redact_adjacent_name: bool = False) -> str:
    """Pseudonymize high-confidence identifiers in human-readable text.

    Storage redaction is deliberately narrow: validated payment identifiers,
    credential-shaped secrets, Swedish personal identifiers and explicitly
    labelled IDs. Ordinary business names, amounts, project/deal names and order
    descriptions remain available for workflow understanding.
    """
    original = str(text or "")
    if not original or _ALREADY_TOKEN_RE.fullmatch(original):
        return original
    # Tokens already in the text (PERSON_x, EMAIL_x, IBAN_x, ...) are never
    # re-read by any detector: "PERSON_AD8327 call 12 ..." must not become an
    # IBAN. They are swapped for placeholders no detector can match.
    raw, shields = _shield_tokens(original)
    raw, uuids = shield_uuids(raw)

    replacements: list[tuple[int, int, str]] = []

    for match in _PERSONNUMMER_RE.finditer(raw):
        if not _personnummer_is_sensitive(match, raw):
            continue
        canonical = match.group("date")[-6:] + match.group("serial")
        id_token = stable_token("PERSONNUMMER", canonical)
        replacements.append((match.start(), match.end(), id_token))

        if redact_adjacent_name:
            prefix = raw[:match.start()]
            name_match = _NAME_BEFORE_ID_RE.search(prefix)
            if not name_match and match.group("sep") in {"-", "+"}:
                name_match = _NAME_DIRECTLY_BEFORE_ID_RE.search(prefix)
            if name_match:
                start, end = name_match.span("name")
                # A field label before the name stays: "Patient Ulla Berg 19450312-1234".
                lead = ID_NAME_LABEL_RE.match(raw, start, end)
                if lead and lead.end() < end:
                    start = lead.end()
                replacements.append((start, end, _person_token_for_personnummer(canonical)))

    out = raw
    for start, end, replacement in sorted(replacements, reverse=True):
        out = out[:start] + replacement + out[end:]

    for kind, pattern in _EXPLICIT_ID_PATTERNS:
        def repl(match: re.Match[str], *, _kind: str = kind) -> str:
            value = match.group("value")
            if _ALREADY_TOKEN_RE.fullmatch(value):
                return match.group(0)
            is_birth = bool(_BIRTH_LABEL_RE.search(match.group("label")))
            birth = _canonical_birth_date(value) if is_birth else None
            if is_birth and not birth and not _DATE_SHAPED_RE.fullmatch(value.strip()):
                return match.group(0)  # "Born 2000s playlist" is not a birth date
            if birth:
                # One birth date, one token, whichever way it was written.
                return f"{match.group('label')}{stable_token(_kind, 'dob:' + birth)}"
            if _kind == "USER":
                value = value.casefold()  # same token as the account in /Users/<name>
            if _kind == "SENSITIVE_NUMBER":
                # Same canonical form as the unlabelled detectors ("123-45-6789" ->
                # "123456789"), so one person's number gets one token.
                value = re.sub(r"[\s./-]", "", value)
            return f"{match.group('label')}{stable_token(_kind, value)}"
        out = pattern.sub(repl, out)
    out = _redact_user_paths(_redact_network_ids(_redact_addresses(_deobfuscate_emails(out))))
    out = _redact_wallets_and_locations(out)
    out = _NINO_SPACED_RE.sub(
        lambda m: (m.group("label") or "") + stable_token("SENSITIVE_NUMBER", re.sub(r"\s", "", m.group("value")))
        if m.group("label") or (_NINO_PREFIX_RE.match(m.group("value")) and " " in m.group("value"))
        else m.group(0), out)

    def iban_repl(match: re.Match[str]) -> str:
        value = match.group("value")
        if _iban_valid(value):
            return stable_token("IBAN", re.sub(r"\s+", "", value).upper())
        # A grouped IBAN followed by a word ("SE45 5000 ... 7466 payment") makes
        # the greedy match run into that word; retry at each earlier space.
        for cut in [i for i, char in enumerate(value) if char == " "][::-1]:
            if _iban_valid(value[:cut]):
                return stable_token("IBAN", re.sub(r"\s+", "", value[:cut]).upper()) + value[cut:]
        return value

    out = _IBAN_RE.sub(iban_repl, out)
    out = _BR_CPF_RE.sub(lambda m: stable_token("SENSITIVE_NUMBER", re.sub(r"\D", "", m.group(0)))
                         if _cpf_valid(m.group(0)) else m.group(0), out)
    out = _US_SSN_RE.sub(lambda m: stable_token("SENSITIVE_NUMBER", m.group(0).replace("-", "")), out)

    def fnr_repl(m: re.Match[str]) -> str:
        digits = re.sub(r"\s", "", m.group("value"))
        return stable_token("SENSITIVE_NUMBER", digits) if _no_fnr_valid(digits) else m.group(0)

    out = _NO_FNR_RE.sub(fnr_repl, out)
    out = _FI_HETU_RE.sub(
        lambda m: stable_token("SENSITIVE_NUMBER", m.group("value")) if _fi_hetu_valid(m.group("value")) else m.group(0),
        out,
    )
    out = _UK_NINO_RE.sub(lambda m: stable_token("SENSITIVE_NUMBER", re.sub(r"\s", "", m.group("value"))), out)
    out = _CN_RIC_RE.sub(
        lambda m: stable_token("SENSITIVE_NUMBER", m.group("value").upper()) if _cn_ric_valid(m.group("value")) else m.group(0),
        out,
    )
    out = _SG_NRIC_RE.sub(
        lambda m: stable_token("SENSITIVE_NUMBER", m.group("value")) if _sg_nric_valid(m.group("value")) else m.group(0),
        out,
    )
    if _KR_CONTEXT_RE.search(out):  # the same shape is a common date-based order number elsewhere
        out = _KR_RRN_RE.sub(lambda m: stable_token("SENSITIVE_NUMBER", m.group("value").replace("-", "")), out)
    out = redact_fr_nir(out)
    for _pattern, _valid in ((_ES_DNI_RE, _es_dni_valid), (_CH_AHV_RE, _ch_ahv_valid), (_IT_CF_RE, _it_cf_valid)):
        out = _pattern.sub(
            lambda m, _valid=_valid: stable_token("SENSITIVE_NUMBER", re.sub(r"[\s.-]", "", m.group("value")))
            if _valid(m.group("value")) else m.group(0),
            out,
        )

    def pan_repl(match: re.Match[str]) -> str:
        value = match.group("value")
        digits = re.sub(r"\D", "", value)
        if not 13 <= len(digits) <= 19 or not _luhn_checksum_valid(digits):
            return value
        explicit_card = _nearby_has(_CARD_CUE_RE, out, match.start(), match.end())
        if not explicit_card and len(digits) <= 15 and match.start() > 0 and out[match.start() - 1] == "+":
            # "+4915112345678" is an international phone number (E.164 allows at
            # most 15 digits), left to phone redaction.
            return value
        if _nearby_has(_NON_CARD_CUE_RE, out, match.start(), match.end()):
            return value
        explicit_card = _nearby_has(_CARD_CUE_RE, out, match.start(), match.end())
        if explicit_card or _CARD_IIN_RE.match(digits):
            return stable_token("PAYMENT_CARD", digits)
        # Privacy-first fallback: a Luhn-valid long number with no reference cue
        # is still masked, but we do not tell downstream AI it was definitely a card.
        return stable_token("SENSITIVE_NUMBER", digits)

    out = _PAN_RE.sub(pan_repl, out)

    # Known secret shapes first, then contextual assignments/URLs/headers.
    out = _PRIVATE_KEY_BLOCK_RE.sub(
        lambda m: stable_token("SECRET", m.group(0)),
        out,
    )
    out = _SECRET_RE.sub(lambda m: stable_token("SECRET", m.group(0)), out)
    out = _URL_QUERY_SECRET_RE.sub(lambda m: m.group("label") + stable_token("SECRET", m.group("value")), out)
    out = _WEBHOOK_URL_RE.sub(lambda m: m.group("host") + stable_token("SECRET", m.group("value")), out)
    out = _PROFILE_LINK_RE.sub(lambda m: m.group("host") + stable_token("USER", m.group("value").casefold()), out)
    out = _PERSONAL_SUBDOMAIN_RE.sub(lambda m: m.group(0) if _ALREADY_TOKEN_RE.fullmatch(m.group("label"))
                                     else stable_token("USER", m.group("label").casefold()) + m.group("parent"), out)

    def quoted_secret_assignment_repl(match: re.Match[str]) -> str:
        value = match.group("value")
        if _ALREADY_TOKEN_RE.fullmatch(value) or _secret_metadata(match.group("label"), value):
            return match.group(0)
        quote = match.group("quote")
        return f"{match.group('label')}{quote}{stable_token('SECRET', value)}{quote}"

    out = _SECRET_QUOTED_ASSIGN_RE.sub(quoted_secret_assignment_repl, out)
    out = _JSON_AUTH_RE.sub(quoted_secret_assignment_repl, out)

    def secret_assignment_repl(match: re.Match[str]) -> str:
        value = match.group("value")
        if _ALREADY_TOKEN_RE.fullmatch(value) or _secret_metadata(match.group("label"), value):
            return match.group(0)
        # Help text and already-masked values are not secrets:
        # "Password: required", "password: forgotten", "Password: ********".
        if value.casefold().rstrip(".!") in _PASSWORD_HELP_WORDS or re.fullmatch(r"[*•●·xX]{3,}", value):
            return match.group(0)
        return f"{match.group('label')}{stable_token('SECRET', value)}"

    out = _SECRET_ASSIGN_RE.sub(secret_assignment_repl, out)
    out = _PASSCODE_RE.sub(secret_assignment_repl, out)
    out = _SHORT_PASSWORD_RE.sub(secret_assignment_repl, out)
    out = _LETTERS_PASSWORD_RE.sub(secret_assignment_repl, out)
    out = _CVV_RE.sub(secret_assignment_repl, out)
    out = _SPACED_PASSWORD_RE.sub(secret_assignment_repl, out)
    out = _ACCESS_CODE_RE.sub(secret_assignment_repl, out)

    def bearer_repl(match: re.Match[str]) -> str:
        value = match.group("value")
        if _ALREADY_TOKEN_RE.fullmatch(value):
            return match.group(0)
        return f"{match.group('label')}{stable_token('SECRET', value)}"

    out = _BEARER_RE.sub(bearer_repl, out)

    def conn_repl(match: re.Match[str]) -> str:
        value = match.group("value")
        if _ALREADY_TOKEN_RE.fullmatch(value):
            return match.group(0)
        return f"{match.group('pre')}{stable_token('SECRET', value)}{match.group('post')}"

    out = _CONN_PW_RE.sub(conn_repl, out)

    out = _unshield_tokens(unshield_uuids(out, uuids), shields)

    # Old v0.45 rows may already have lost the literal OCR value. We cannot
    # reconstruct it, but we can repair the semantics so an AI no longer reads
    # an OCR/reference token as a payment card.
    out = _LEGACY_OCR_TOKEN_RE.sub(
        lambda m: f"OCR_REFERENCE_{m.group('digest').upper()}",
        out,
    )
    return out


def sanitize_event_identifiers(event: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy safe for persistence while preserving event structure."""
    from .private_browsing import suppress_private_browsing
    e = copy.deepcopy(suppress_private_browsing(event))

    def walk(value: Any, *, key: str = "") -> Any:
        if isinstance(value, dict):
            return {str(k): walk(v, key=str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v, key=key) for v in value]
        if isinstance(value, tuple):
            return tuple(walk(v, key=key) for v in value)
        if isinstance(value, str):
            # A validated opaque hash can coincidentally contain a Luhn-valid
            # digit sequence. Redacting it breaks project/file linkage.
            # Only this typed field and exact hash format receive protection.
            if key == "workspace_ref":
                from shared.tool_detail import valid_workspace_ref

                if valid_workspace_ref(value):
                    return value
            if key in {"file_ref", "file_refs"}:
                from shared.tool_detail import sanitize_detail

                if sanitize_detail({"file_refs": [value]}).get("file_refs") == [value]:
                    return value
            if structured_identifier_kind(key):
                return tokenize_structured_identifier(key, value)
            return redact_sensitive_identifiers(value, redact_adjacent_name=False)
        return value

    for field in ("app", "window_title"):
        if isinstance(e.get(field), str):
            e[field] = redact_sensitive_identifiers(str(e[field]), redact_adjacent_name=False)
    if "metadata" in e:
        e["metadata"] = walk(e.get("metadata") or {})
    return e
