"""Fail-closed privacy projection for the public OpenWorkGraph MCP.

Local SQLite and the Gateway's canonical evidence are never rewritten here.
No OAuth client may request an unredacted metadata blob: even "rich" returns
only known structural evidence fields, with personal details tokenized.
The hosted server must not import local AI settings/key files, which do not
belong to a multi-tenant Vercel function.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from typing import Any, Iterable

from server.contextual_redaction import _SURNAME_FIRST_ENTRY_RE, _SURNAME_FIRST_FIELD_RE, _TEAM_WORDS, _PLACE_WORDS, _fold, AMBIGUOUS_NAMES, FIRST_NAMES, LOWERCASE_COMMON_WORDS, SURNAMES, Detector, Settings, STOPWORDS, ORGANIZATIONS
from server.presentation import GENERIC_LOCALPARTS
from shared.core.sensitive_identifiers import redact_sensitive_identifiers, shield_uuids, token_minter, unshield_uuids
from shared.core.identity_cues import redact_explicit_person_cues, redact_labeled_person_fields

_EMAIL = re.compile(r"(?<![\w.])(?!SECRET_[0-9A-F]{6,10}@)([\w.+-]+@[\w.-]+\.[A-Za-z]{2,})(?![\w]|\.\w)")  # "mail a@b.se." ends at the dot
_SWEDISH_ID = re.compile(r"\b(?:\d{8}[-+]?\d{4}|\d{6}[-+]\d{4})\b")
# A number with an explicit "+country" prefix needs fewer digits after it
# ("+46 8 123 456", a Stockholm landline) than a bare run of digits.
_PHONE = re.compile(
    # Not part of a longer hyphenated reference: "Order #123-4567890-1234567".
    r"(?<![\w#-])(?:\+\d{1,3}[\s.()-]*(?:\d[\s.()-]*){5,13}\d|\(?(?:\d[\s.()-]*){8,14}\d|0\d{1,4}/\d{6,8})(?![\w/]|-\d)"
)
# A bare run of digits is a phone number only in a dialable shape: a national
# trunk prefix ("0701234567"), a ten-digit North American number
# ("4155550132") or a listed country code with a national number
# ("46701234567"). Unix timestamps ("1709561100123"), round limits
# ("1000000000") and other long identifiers stay readable.
_UNFORMATTED_PHONE = re.compile(
    r"0\d{9,12}|[2-9]\d{2}[2-9]\d{6}|1[2-9]\d{2}[2-9]\d{6}"
    r"|(?:46|47|45|358|354|49|43|41|44|353|33|32|31|352|34|351|39|48|420|36|30|90|91|61|64|81|82|86|27|55|52|971|972)"
    r"[1-9]\d{7,10}"
)
# A bearer value has a digit or is long and random: "bearer fingerprint" and
# "bearer authorization token" are prose.
_CREDENTIAL = re.compile(r"\b(?:Bearer\s+(?=[A-Za-z0-9._~-]*\d|[A-Za-z0-9._~-]{20,})[A-Za-z0-9._~-]{10,}|sk-[A-Za-z0-9_-]{18,}|(?:sk|ghp|gho|github_pat|glpat)_[A-Za-z0-9_-]{15,})", re.I)
_URL = re.compile(r"https?://[^\s<>]+", re.I)
# Outlook writes the display name surname first: "Kessling, Torvald <tk@…>".
_CAP = r"[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’]+"
_SURNAME_FIRST_DISPLAY = re.compile(
    r"(?<![\w,])(?P<last>" + _CAP + r"(?:-" + _CAP + r")?),[ \t]+(?P<first>" + _CAP + r"(?:[ \t]+" + _CAP + r")?)"
    r"(?=[ \t]*<[^<>\s]+@[^<>\s]+>)"
)
# "Ylvi Brennecke <ylvi@example.se>": a display name before a personal address.
_DISPLAY_NAME_BEFORE_EMAIL = re.compile(
    # The display name may be quoted: "\"Quirin Habermehl\" <q@example.com>".
    r"(?<![\w,])(?P<name>" + _CAP + r"(?:[ \t]+" + _CAP + r"){1,2})(?=[\"”]?[ \t]*<(?P<local>[^<>\s@]+)@[^<>\s]+>)"
)
_NOT_SURNAME_BEFORE_COMMA = frozenset(
    "hi hello hey dear hej hallo hola bonjour ciao hei moi ahoj olá oi thanks tack danke merci gracias "
    "on am le el il em den op mon tue wed thu fri sat sun".split()
)
_META_SIMPLE = frozenset({
    "action", "semantic_action", "semantic_action_confidence",
    "tab_id", "tab_context_id", "browser_session_id",
    "duration_seconds", "click_count", "scroll_count", "keypress_count",
    "foreground_seconds", "engaged_seconds", "active_input_seconds",
    "idle_seconds", "observation_level", "outcome_status",
    "clipboard_transfer_id", "linked_copy_event_id", "clipboard_source_tab_context_id",
    "clipboard_link_age_seconds", "clipboard_source_observed", "clipboard_contents_captured",
})
_META_TARGET = frozenset({"role", "tag", "localized_role", "label", "title"})
_META_PAGE = frozenset({"hostname"})
_META_REFERENCE = frozenset({"resource_ref", "file_ref", "provider", "resource_kind", "host", "resolution"})
_DROP_FIELDS = frozenset({
    "prompt", "prompt_text", "raw_prompt", "user_prompt", "system_prompt",
    "raw_text", "raw_data", "raw_message", "message_body", "message_content",
    "customer_email", "person_name", "user_input", "assistant_output",
    "shared_context_terms",
    "messages", "message", "message_text", "content", "raw_content",
    "input", "input_text", "output", "output_text", "completion",
    "transcript", "tool_input", "tool_output", "tool_arguments",
    "arguments", "args", "request_body", "response_body", "payload",
    "clipboard_text", "clipboard_content", "typed_text", "typed_value",
    "password", "secret", "api_key", "auth_token", "access_token",
    "refresh_token", "authorization", "headers", "cookies",
    "resolver_locator", "resource_locator", "pathname", "page_path",
    "url", "href", "full_url", "local_path", "file_path", "screenshot_path",
})
_EVENT_FIELDS = (
    "event_id", "observed_at", "app", "window_title", "event_type",
    "source", "session_id", "duration_seconds", "action", "target_label",
    "target_role", "page_host", "semantic_action", "semantic_action_confidence",
)
_IDS = frozenset({
    "event_id", "session_id", "execution_id", "family_key", "resource_ref",
    "file_ref", "candidate_cluster_id", "candidate_id", "trace_id", "run_id",
    "browser_session_id", "tab_context_id",
    "clipboard_transfer_id", "linked_copy_event_id", "clipboard_source_tab_context_id",
    "page_ref",
})
_ID_LISTS = frozenset({"evidence_event_ids", "event_ids", "ordered_event_ids",
                       "supporting_execution_ids", "execution_ids", "resource_refs",
                       "exception_like_event_ids", "from_event_id", "to_event_id"})
_OPAQUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:._-]{0,159}$")
_MAX_TEXT = 240

_COMPANY_NAME = re.compile(
    r"(?<![\w])(?:[A-ZÅÄÖ][\wÅÄÖåäö&.-]{1,45}\s+){1,4}"
    r"(?:AB|Aktiebolag|Ltd|LLC|Inc|GmbH|Oy|PLC)\b"
)
# Only genuinely ambiguous single-word labels need a conservative fallback.
# Multi-word interface text is NOT checked against an English vocabulary list.
_SAFE_SINGLE_UI = frozenset("""
open close save cancel continue retry settings next previous refresh
new edit view search submit copy paste share help download upload
openworkgraph owg github gmail chatgpt claude oneflow
välkommen ring jobbar arbetar svar uppdatering hälsa
ny hämta spara sök avbryt fortsätt tillbaka inställningar rapportering
""".split())
# Built once: unions of the large word lists are costly per text.
_NAME_BLOCKED = STOPWORDS | ORGANIZATIONS
_CUE_BLOCKED = _SAFE_SINGLE_UI | STOPWORDS | ORGANIZATIONS
_SAFE_UI_OR_STOP = _SAFE_SINGLE_UI | STOPWORDS
_WIDE_BLOCKED = STOPWORDS | ORGANIZATIONS | LOWERCASE_COMMON_WORDS | _TEAM_WORDS | _PLACE_WORDS
_SINGLE_CAPTION = re.compile(r"^[A-ZÅÄÖ][A-Za-zÅÄÖåäö-]{2,49}$")
# High-precision cues for uncommon single names absent from the lexicon.
# Make only the *cue* case insensitive. The name itself must start with an
# uppercase letter: otherwise Swedish "till oss på..." can redact "oss".
_CONTACT_CUE = re.compile(
    r"(?i:(\b(?:for|from|to|with|contact|attn|för|från|till|med|private)\s+))"
    r"([A-ZÅÄÖ][a-zåäö]{2,35})"
    r"(?=\s+(?i:at|hos|på|from|från|till|to|med|with|i|message|email)\b|[,;:–—-]|$)"
)
_LEADING_CONTACT = re.compile(
    r"^([A-ZÅÄÖ][a-zåäö]{2,35})(?=\s+(?i:at|hos|på|from|från|to|med|with)\b)"
)
# Introduction and closing-signature cues live in shared.core.identity_cues,
# which this module applies through redact_explicit_person_cues.
_EMPLOYER_CUE = re.compile(
    r"(?i:(?<!\w)(?:jag\s+jobbar|jag\s+arbetar|jobbar|arbetar|"
    r"anställd|employed|i\s+work|work)\s+(?:på|hos|at|for)\s+)"
    r"([A-ZÅÄÖ][A-Za-zÅÄÖåäö\-]{3,49})\b"
)
_PSEUDONYM = re.compile(r"^(?:OWNER|EMAIL|PERSON|ORG|TARGET|STEP|QUERY|ID|PHONE|SECRET)_[A-Z0-9]{8,24}$")
_BARE_OWNER = re.compile(r"(?<![\w])OWNER(?![\w])")

# Curated organizations are loaded from the *shared* contextual entity lexicon.
# The generic person detector is not permitted to relabel a known organization.
_KNOWN_ORG_BRANDS = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(name)
        for name in sorted(ORGANIZATIONS, key=lambda word: (-len(word), word))) + r")(?!\w)",
    re.I,
)
# Treat common greetings as contexts for PERSON spans, even if the greeting is
# protected as a safe UI word. This never classifies the greeting itself.
_GREETING_NAME_CUE = re.compile(
    r"(?i:(?<!\w)(?:välkommen|hej|hejsan|hello|hi|hey|dear|welcome|kära|käre|hallå|tjena|hei|hallo|liebe|lieber|bonjour|cher|chère|hola|querido|querida|estimado|estimada|beste))"
    r"[ \t]*[,!]?\s+([A-ZÅÄÖ][a-zåäö]{2,40})(?=[\s!,.?:;]|$)"
)
_GREETING_GENERIC = frozenset(
    "alla all back everyone everybody team world there kollegor vänner tillbaka welt mundo monde världen verden wereld google siri alexa cortana jude folks guys kollegen kolleginnen leute freunde amigos amigas todos todas tous collègues alle iedereen allemaal zusammen".split()
)

# "meeting with anna berg": a lower-case listed given name and surname right
# after a strong person cue (the same rule as local AI-context cleaning).
_LOWER_CUE_PAIR = re.compile(
    r"(?i:(?<![\w])(?:(?:chat|meeting|meet|call|message|email|mail|reply|lunch|fika|1:1|1on1|1-1|one-on-one|dm|möte|samtal)(?:\s+"
    r"(?:with|from|to|med|från|hos))?|to(?=\s*:)|(?:edited|shared|sent|created|added|invited|modified|updated|uploaded|posted|reviewed|approved|signed|seen)\s+by|"
    r"cc|bcc|attendee|assigned\s+to|assignee|owner|contact|dear|hi|hello|hej|ring|patient|candidate|w/|"
    # Lowercase chat: "ask erik", "talk to anna", "thanks erik", "from anna:".
    r"ask|tell|(?:talk|send)\s+to|thanks|thank\s+you|thx|tack|danke|ping|text|remind|from|"
    r"(?:coffee|dinner|breakfast|brunch|drinks|walk|gym|run|kaffee|mittagessen|abendessen|frühstück|middag|frukost|kaffe|promenad|träning)\s+(?:with|mit|med)|"
    r"hallo|liebe|lieber|kära|käre|moin|servus|tjena|tja|hejsan|hey|yo|good\s+morning|guten\s+morgen|god\s+morgon|"
    r"happy\s+(?:birthday|bday)(?:\s+to)?|grattis(?:\s+på\s+födelsedagen)?|alles\s+gute(?:\s+zum\s+geburtstag)?|according\s+to|enligt|"
    r"hos|bei|treffen\s+mit|träff\s+med|träffa|facetime|skype|whatsapp|"
    # Payments and call-backs: "venmo erik", "swish till anna", "call back erik", "zurückrufen anna".
    r"venmo|swish(?:\s+till)?|swisha|betala|pay|paypal|send\s+money\s+to|transfer\s+to|överföring\s+till|überweisung\s+an|"
    r"(?:photos|pictures|profile)\s+of|anrufen|zurückrufen|call\s+back(?:\s+(?:to|with))?|ring\s+tillbaka(?:\s+till)?|"
    # Notes, follow-ups and visits: "note to erik", "sms till anna", "follow up with erik", "visit anna".
    r"note\s+to|sms\s+till|(?:nachricht|antwort)\s+an|(?:meddelande|svar)\s+till|(?:follow|catch|check)[\s-]?(?:up|in)\s+with|"
    r"dejt\s+med|visit|stay\s+with|sleepover\s+(?:at|with|hos)|övernattning\s+hos|"
    # Leisure, video calls and mail: "afterwork med erik", "kino mit anna", "zoom with erik", "mail till anna".
    r"(?:afterwork|aw|bier|kino|bio|spaziergang|joggen|laufen|konzert|konsert|concert|spelkväll|spieleabend|game\s+night|yoga|"
    r"klettern|climbing|wandern|vandring|hiking|skidor|skiing|segeln|segling|sailing|grillen)\s+(?:med|mit|with|bei)|grillfest\s+hos|"
    # Lessons, care and therapy: "terapi med erik", "nachhilfe mit anna", "barnvakt erik".
    r"(?:terapi|therapy|therapie|klavierstunde|pianolektion|fahrstunde|nachhilfe|läxhjälp|tutoring|beratung|rådgivning)\s+(?:med|mit|with|bei)|"
    r"barnvakt|babysitter|psykolog|psychologe|psychologin|"
    # Birthdays and retirements: "födelsedag för erik", "retirement party for anna".
    r"(?:födelsedag|pensionsfest|pension)\s+för|retirement\s+(?:party\s+)?for|"
    # Celebrations: "studentfest för anna", "graduation party for erik", "babyshower för anna".
    r"(?:studentfest|studentmottagning|namnfest|namnsdagsfirande|babyshower|möhippa|svensexa)\s+för|(?:graduation\s+party|gender\s+reveal)\s+for|namensfeier\s+für|"
    # Thanks with a particle: "danke an erik", "tack till anna", "congrats to erik".
    r"(?:danke|glückwunsch)\s+an|(?:tack|grattis)\s+till|(?:thanks|thank\s+you|congrats|congratulations)\s+to|"
    # Holidays together: "urlaub mit erik", "semester med anna lindqvist".
    r"(?:holiday|vacation)\s+with|(?:urlaub|ferien)\s+mit|semester\s+med|hemma\s+hos|(?:sleepover|övernattning|übernachtung)\s+(?:at|hos|bei)|"
    # Hospital visits: "krankenbesuch bei erik", "sjukhusbesök hos anna".
    r"krankenbesuch\s+bei|sjukhusbesök\s+hos|hospital\s+visit\s+(?:to|with)|"
    # Errands for someone: "barnvakt hos anna", "borrowed from erik", "flytthjälp till anna".
    r"babysitting\s+for|barnvakt\s+(?:hos|åt)|babysitten\s+bei|hundvakt\s+åt|flytthjälp\s+(?:till|åt|hos)|umzugshilfe\s+(?:für|bei)|borrowed\s+from|lent\s+to|lånat\s+av|utlånad\s+till|ausgeliehen\s+von|verliehen\s+an|skjuts\s+(?:med|från)|"
    # Kids' school and sport: "lämning av anna", "simskola för erik", "läxhjälp för anna".
    r"lämning\s+av|simskola\s+för|läxhjälp\s+för|homework\s+help\s+for|swimming\s+lessons?\s+for|(?:fotbolls|innebandy|hockey|tennis)träning\s+med|"
    # Messenger conversations: "imessage with anna", "whatsapp chat with erik", "telegram: anna".
    r"(?:imessage|whatsapp|signal|telegram|threema|viber|skype|facetime)\s+(?:chat\s+|call\s+)?(?:with|mit|med)|(?:whatsapp|telegram|threema|viber|imessage)\s*:|"
    # Thanks again: "thanks again erik", "tack igen anna", "danke nochmal erik".
    r"(?:thanks|thank\s+you|tack|danke|hi|hej)\s+(?:again|igen|nochmal|nochmals)(?:\s+(?:to|till|an|with|med|mit))?|"
    # Regards passed on: "say hi to anna", "grüße an erik", "hälsa till anna", "regards to erik".
    r"(?:say\s+)?(?:hi|hello|hej)\s+to|(?:liebe\s+|viele\s+|beste\s+|herzliche\s+)?gr[üu](?:ß|ss)e\s+an|hälsa\s+till|hälsningar\s+till|(?:best\s+|kind\s+|warm\s+)?regards\s+to|(?:send\s+)?(?:my\s+)?love\s+to|"
    # Memorials, condolences and get-well wishes: "rip erik", "beileid an anna", "krya på dig erik".
    r"(?:zum\s+)?gedenken\s+an|dödsruna|prayers\s+for|thinking\s+of|rip|r\.i\.p\.?|vila\s+i\s+frid|ruhe\s+in\s+frieden|"
    r"condolences\s+to|beileid\s+an|kondoleans(?:er)?\s+till|krya\s+på\s+dig|get\s+well\s+soon|gute\s+besserung|"
    r"(?:mentorship|mentoring|coaching)\s+(?:with|mit|med)|(?:zoom|videosamtal|video-?call)\s+(?:with|mit|med)|e-?mail\s+an|mail\s+(?:till|an)|"
    r"bröllop|hochzeit|begravning|beerdigung|taufe|dop|kalas|geburtstag|födelsedag|lönespec|lohnabrechnung|anställningsavtal|arbeitsvertrag|"
    r"kündigung|zeugnis|bewerbung|ansökan|avtackning|hämta|abholen|skjutsa|urlaub|semester|impfung|zahnarzt|tandläkare|"
    r"(?:present|kort)\s+till|(?:geschenk|karte|rezept)\s+für|recept\s+för|"
    r"(?:handover|letter)\s+to|(?:gift|card|feedback)\s+for|farewell|birthday|wedding|funeral|onboarding|payslip|contract|pick\s+up|termin\s+mit|"
    r"gratulerar|willkommen|välkommen|welcome|hejdå|tschüss|tschüs|vi\s+ses|bye|see\s+you|congrats|congratulations|"
    r"skriv\s+till|schreib\s+an|"
    r"by|reviewer|reviewers|approver|author|requester|reporter|"
    r"(?:my|min|mitt|mina|meine|mein)\s+(?:wife|husband|son|daughter|boss|partner|girlfriend|boyfriend|friend|colleague|brother|sister|"
    r"fru|man|dotter|chef|sambo|bror|syster|kollega|vän|kompis|flickvän|pojkvän|frau|mann|sohn|tochter|chefin|freund|freundin|bruder|schwester|kollege|kollegin)|"
    r"uncle|aunt|auntie|"
    r"(?:tennis|padel|golf|squash|badminton|movie|film|date|game(?:\s+night)?|study(?:\s+session)?|pair(?:ing|\s+programming)?|"
    r"interview|stand-?up|review|demo|workshop|training|trip|resa|flight|flyg|session|sync|catch-?up|check-?in|kick-?off|onboarding)\s+(?:with|mit|med)|"
    r"fråga|frag|frage|(?:skicka|schick|schicke)\s+(?:till|an)|(?:prata|snacka)\s+med|(?:sprich|rede)\s+mit|mejla|maila|maile|ruf|ringa|från|von|påminn|erinnere)"
    # A particle after the cue is not the given name: "text from anna lindqvist", "call back erik berg".
    r"\s*:?\s+)(?!(?:from|back|tillbaka|with|to|med|till|från|von|mit|an|for|för|of|zurück|chat|call|meeting|message|reply|email|mail|möte|samtal|dm|again|igen|nochmal|nochmals|follow-up|follow)\s)"
    # A surname particle may sit between the names: "anna von berg", "erik van der berg".
    r"(?P<first>[a-zà-öø-ÿā-ɏ][a-zà-öø-ÿā-ɏ'’-]+)\s+(?P<particles>(?:(?:van|von|de|del|della|der|den|da|das|dos|du|di|la|le|ter|ten|af|av|zu)\s+){0,3})"
    r"(?P<last>[a-zà-öø-ÿā-ɏ][a-zà-öø-ÿā-ɏ'’-]+)(?![\w'’-])"
)

def _sub_rescanning(pattern: re.Pattern[str], repl, text: str) -> str:
    """Like pattern.sub, but a rejected candidate does not swallow the next cue.

    In "chat sync with erik berg" the first candidate is "chat" + "sync with";
    a plain sub would skip past it and never see "sync with erik berg".
    """
    out: list[str] = []
    pos = 0
    keep = 0
    while True:
        m = pattern.search(text, pos)
        if not m:
            break
        replacement = repl(m)
        if replacement == m.group(0):
            pos = m.start("first")
            continue
        out.append(text[keep:m.start()])
        out.append(replacement)
        keep = pos = m.end()
    out.append(text[keep:])
    return "".join(out)


def _listed(word: str, names) -> bool:
    """A lexicon hit with or without accents: "ayşe" and "łukasz" match "ayse" and "lukasz"."""
    return word in names or _fold(word) in names


_LOWER_REPEAT = re.compile(r"(?<![\w'’@./\\-])[a-zà-öø-ÿā-ɏ]{2,}(?![\w'’@/\\-]|\.\w)")
# "Cc: anna, lars": a lower-case listed given name right after a masked person in a list.
_LOWER_LIST_NEXT = re.compile(
    r"(?P<lead>\bPERSON_[0-9A-F]{10}(?:[ \t]*,[ \t]*(?:(?:and|och|und|og)[ \t]+)?|[ \t]+(?:and|och|und|og|&)[ \t]+))"
    r"(?P<first>[A-ZÀ-ÖØ-Þa-zà-öø-ÿā-ɏ][a-zà-öø-ÿā-ɏ'’-]+)(?=[ \t]*(?:[,;.]|$)|[ \t]+(?:and|och|und|og|&)[ \t]+)",
    re.MULTILINE,
)

# "Chat with priya": one lower-case listed given name after the same cues.
_LOWER_CUE_SINGLE = re.compile(_LOWER_CUE_PAIR.pattern.split("(?P<first>")[0] + r"(?P<first>[a-zà-öø-ÿā-ɏ][a-zà-öø-ÿā-ɏ'’-]+)(?![\w'’@-]|\.\w|\s+(?!(?:" + "|".join(sorted(LOWERCASE_COMMON_WORDS | {"regarding", "tonight", "kl", "ikväll", "i"})) + r")\b)[a-zà-öø-ÿā-ɏ]|\s*[\[({]\s*at\s*[\])}])")

class PublicRedactor:
    def __init__(self, *, secret: str, principal: str, owner_names: Iterable[str] = ()):
        if not secret or not principal:
            raise ValueError("public redaction requires a scoped secret")
        self.key = hmac.new(secret.encode(), principal.encode(), hashlib.sha256).digest()
        # These are unambiguous UI verbs/greetings in this connector's
        # telemetry. Protect just these spans from lexicon false positives,
        # while continuing to redact adjacent names and all other PII.
        self.person_detector = Detector(
            token=self._token,
            settings=Settings(never_redact=("Välkommen", "Ring", "Jobbar", "Arbetar", "Svar", "Uppdatering", "Hälsa")),
        )
        # Only aliases proven by organization suffixes in this one redaction
        # request. Never persist personal/customer names across accounts.
        self.organization_aliases: set[str] = set()
        # Authenticated identity hints redact owner names in all text surfaces.
        names = {str(name).strip() for name in owner_names
                 if isinstance(name, str) and 3 <= len(name.strip()) <= 100}
        self.owner_token = self._token("OWNER", principal)
        self.owner_patterns = [
            re.compile(r"(?<![\w])" + re.escape(name) + r"(?![\w])", re.I)
            for name in sorted(names, key=lambda name: (-len(name), name.casefold()))
        ]

    def _token(self, kind: str, value: str) -> str:
        digest = hmac.new(self.key, value.casefold().strip().encode(), hashlib.sha256).hexdigest()[:10].upper()
        return f"{kind}_{digest}"

    def text(self, value: str, *, max_chars: int = _MAX_TEXT) -> str:
        # Unicode spacing, dash and width variants must not hide a name, email
        # or number; text with nothing to hide keeps its original spelling.
        from shared.core.text_variants import detect_on_plain

        text = detect_on_plain(str(value), self._redact_body)
        max_chars = max(40, min(int(max_chars), 1200))
        if len(text) <= max_chars:
            return text
        from shared.work_text_context import cut_at_word

        # Never end inside a word or a privacy token ("PERSON_1F" is neither).
        return (cut_at_word(text, max_chars) or text[:max_chars]) + "…[truncated]"

    def _redact_body(self, value: str) -> str:
        # UUIDs are references, not phone or card numbers: no detector sees them.
        text, uuids = shield_uuids(str(value))
        # Same identifier/secret detectors as on-device capture, re-applied at
        # read time so text stored by older devices gets current protection.
        with token_minter(self._token):
            text = redact_sensitive_identifiers(text)
        text = _CREDENTIAL.sub(lambda m: self._token("SECRET", m.group(0)), text)
        text = _SURNAME_FIRST_DISPLAY.sub(
            lambda m: m.group(0) if m.group("last").casefold() in _NOT_SURNAME_BEFORE_COMMA
            else self._token("PERSON", f"{m.group('first')} {m.group('last')}"), text)
        if "," in text and ":" in text:
            # Header and record fields that list people surname first
            # ("Kund: Brennecke, Ylvi"), before the single-word field cues.
            blocked = _WIDE_BLOCKED

            def entry(e: re.Match[str]) -> str:
                if any(w.casefold() in blocked for w in (e.group("last"), e.group("first"))):
                    return e.group(0)
                return self._token("PERSON", f"{e.group('first')} {e.group('last')}")

            text = _SURNAME_FIRST_FIELD_RE.sub(
                lambda m: m.group(0) if m.group("rest").count(",") > 1 and ";" not in m.group("rest")
                else m.group("head") + _SURNAME_FIRST_ENTRY_RE.sub(entry, m.group("rest")), text)
        if "<" in text and "@" in text:
            display_blocked = _WIDE_BLOCKED

            def display_name(m: re.Match[str]) -> str:
                if m.group("local").casefold() in GENERIC_LOCALPARTS or any(
                        w.casefold() in display_blocked for w in m.group("name").split()):
                    return m.group(0)
                return self._token("PERSON", m.group("name"))

            text = _DISPLAY_NAME_BEFORE_EMAIL.sub(display_name, text)
        text = _EMAIL.sub(lambda m: self._token("EMAIL", m.group(0)), text)
        text = _SWEDISH_ID.sub(lambda m: self._token("PERSONNUMMER", m.group(0)), text)
        # Avoid mistaking timestamps and stable ID tokens for telephone numbers.
        text = _PHONE.sub(
            lambda m: self._token("PHONE", m.group(0))
            if len(re.sub(r"\D", "", m.group(0))) >= (9 if m.group(0).startswith("+") else 10)
            and not re.search(r"\d{4}-\d\d-\d\d", m.group(0))
            and (not m.group(0).isdigit() or _UNFORMATTED_PHONE.fullmatch(m.group(0)))
            # A decimal such as "45355.5868055556" or "3.14159265358979" is a measurement.
            and not re.fullmatch(r"(?:0|[1-9]\d{0,5})\.\d{5,}", m.group(0))
            else m.group(0),
            text,
        )
        # URLs with arbitrary paths/queries can carry names, tokens or email
        # addresses. Do not reconstruct them from source data in public MCP.
        text = _URL.sub("[LINK_WITHHELD]", text)
        def company(match: re.Match[str]) -> str:
            phrase = match.group(0)
            first = phrase.split()[0]
            if len(first) >= 5 and first.casefold() not in STOPWORDS:
                self.organization_aliases.add(first)
            return self._token("ORG", phrase)

        text = _COMPANY_NAME.sub(company, text)
        text = _KNOWN_ORG_BRANDS.sub(lambda m: self._token("ORG", m.group(0)), text)
        # Strong employment context also identifies brands without AB/Ltd.
        text = _EMPLOYER_CUE.sub(
            lambda m: m.group(0)[:-len(m.group(1))] + self._token("ORG", m.group(1)),
            text,
        )
        for company_alias in sorted(self.organization_aliases, key=len, reverse=True):
            text = re.sub(
                r"(?<!\w)" + re.escape(company_alias) + r"(?!\w)",
                lambda m: self._token("ORG", m.group(0)), text,
                flags=re.IGNORECASE,
            )
        text = _BARE_OWNER.sub(self.owner_token, text)
        # The same token must win for full owner name and first-name suffix,
        # even if the generic detector would otherwise use a PERSON token.
        for pattern in self.owner_patterns:
            text = pattern.sub(self.owner_token, text)
        text = redact_labeled_person_fields(
            text, person_token=lambda name: self._token("PERSON", name),
            blocked_names=_NAME_BLOCKED,
        )
        found: dict[str, str] = {}  # lower-case given name -> the name it was tokenized as

        def lower_pair(m: re.Match[str]) -> str:
            first, last = m.group("first"), m.group("last")
            if (f"{first} {last}".islower() and _listed(first, FIRST_NAMES) and _listed(last, SURNAMES)
                    and first not in AMBIGUOUS_NAMES and last not in AMBIGUOUS_NAMES
                    and last not in LOWERCASE_COMMON_WORDS):
                full = f"{first} {m.group('particles')}{last}"
                found.setdefault(first, full)
                return m.group(0)[: m.start("first") - m.start()] + self._token("PERSON", full)
            return m.group(0)

        def lower_single(m: re.Match[str]) -> str:
            first = m.group("first")
            if (first.islower() and _listed(first, FIRST_NAMES) and first not in AMBIGUOUS_NAMES
                    and first not in STOPWORDS):
                found.setdefault(first, first)
                return m.group(0)[: m.start("first") - m.start()] + self._token("PERSON", first)
            return m.group(0)

        text = _sub_rescanning(_LOWER_CUE_PAIR, lower_pair, text)
        text = _sub_rescanning(_LOWER_CUE_SINGLE, lower_single, text)
        # "hej anna! anna, kan du kolla?": a later lower-case mention of a given
        # name found above is the same person (surnames are often everyday words).
        repeat = {k: v for k, v in found.items() if k not in LOWERCASE_COMMON_WORDS}
        if repeat:
            text = _LOWER_REPEAT.sub(
                lambda m: self._token("PERSON", repeat[m.group(0)]) if m.group(0) in repeat else m.group(0), text)
        text = self.person_detector.redact(text)

        def list_next(m: re.Match[str]) -> str:
            first = m.group("first").casefold()
            if _listed(first, FIRST_NAMES) and first not in AMBIGUOUS_NAMES and first not in STOPWORDS:
                return m.group("lead") + self._token("PERSON", m.group("first"))
            return m.group(0)

        for _ in range(8):
            listed = _LOWER_LIST_NEXT.sub(list_next, text)
            if listed == text:
                break
            text = listed
        # The high-precision identity/signature cues are shared with local
        # at-rest redaction. Hosted tokens keep their existing account-scoped key.
        text = redact_explicit_person_cues(
            text, person_token=lambda name: self._token("PERSON", name),
            blocked_names=_CUE_BLOCKED,
        )
        return unshield_uuids(text, uuids)

    def target_label(self, value: str, *, token_kind: str = "TARGET") -> str:
        """Mask sensitive spans, retaining Swedish UI, PR numbers and resources.

        Redaction is best-effort: unknown names *without* contextual cues are
        inherently ambiguous. Single-word name-shaped labels use a conservative
        fallback, but normal multiword UI text is never tested against a fixed
        English vocabulary. Original permitted evidence remains unchanged.
        """
        safe = self.text(str(value), max_chars=1200)
        if _PSEUDONYM.fullmatch(safe):
            return safe

        def contact(match: re.Match[str]) -> str:
            caption = match.group(2)
            # Do not mask clearly generic UI terms after a cue.
            if caption.casefold() in _SAFE_UI_OR_STOP:
                return match.group(0)
            return match.group(1) + self._token("PERSON", caption)

        safe = _CONTACT_CUE.sub(contact, safe)
        safe = _LEADING_CONTACT.sub(
            lambda m: self._token("PERSON", m.group(1))
            if m.group(1).casefold() not in _SAFE_UI_OR_STOP else m.group(1), safe)
        if (_SINGLE_CAPTION.fullmatch(safe)
                and safe.casefold() not in _SAFE_UI_OR_STOP):
            return self._token(token_kind, safe)
        return safe[:_MAX_TEXT] + "…[truncated]" if len(safe) > _MAX_TEXT else safe

    def metadata(self, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            return {}
        output: dict[str, Any] = {}
        for key in _META_SIMPLE:
            value = raw.get(key)
            if isinstance(value, (bool, int, float)):
                if isinstance(value, bool) or value not in (0, 0.0):
                    output[key] = value
            elif isinstance(value, str) and value and key not in _DROP_FIELDS:
                if key in _IDS:
                    if _OPAQUE.fullmatch(value):
                        output[key] = value
                else:
                    output[key] = self.text(value)
        for key, allowed in (("target", _META_TARGET), ("page", _META_PAGE),
                             ("resource_reference", _META_REFERENCE),
                             ("file_reference", _META_REFERENCE)):
            child = raw.get(key)
            if not isinstance(child, dict):
                continue
            safe = {k: (v if k in _IDS else self.target_label(v)
                         if key == "target" and k in {"label", "title"}
                         else self.target_label(v) if key == "target" else self.text(v)) if isinstance(v, str) else v
                    for k, v in child.items() if k in allowed
                    and isinstance(v, (str, int, float, bool)) and v not in (None, "", 0, False)
                    and (k not in _IDS or isinstance(v, str) and _OPAQUE.fullmatch(v))}
            if safe:
                output[key] = safe
        return output

    def event(self, raw: dict[str, Any], *, detail: str) -> dict[str, Any]:
        result: dict[str, Any] = {}
        keys = _EVENT_FIELDS if detail == "rich" else (
            "event_id", "observed_at", "app", "window_title",
            "event_type", "source", "session_id", "action", "target_label",
            "page_host", "semantic_action",
        )
        for key in keys:
            value = raw.get(key)
            if value in (None, "", 0, False, [], {}):
                continue
            result[key] = value if isinstance(value, (bool, int, float)) else (
                self.text(str(value))
                if key in {"event_id", "session_id"} and (
                    len(str(value)) > 160 or "@" in str(value) or "/" in str(value)
                )
                else str(value) if key in _IDS or key == "observed_at"
                else self.target_label(str(value)) if key == "target_label"
                else self.target_label(str(value), token_kind="TITLE") if key == "window_title"
                else self.text(str(value))
            )
        meta = self.metadata(raw.get("metadata"))
        if isinstance(raw.get("matched_fields"), list):
            result["matched_fields"] = [key for key in raw["matched_fields"]
                if key in {"app", "window_title", "target_label", "page_host", "semantic_action", "resource_ref"}]
        if detail == "rich":
            if meta:
                result["metadata"] = meta
        else:
            # Pull just the structural anchor; no duplicate page/target labels
            # or arbitrary nested content in the default response.
            reference = meta.get("resource_reference")
            if isinstance(reference, dict) and reference.get("resource_ref"):
                result["resource_ref"] = reference["resource_ref"]
        # Cross-app linkage is structural evidence, useful at either detail level.
        for key in ("clipboard_transfer_id", "linked_copy_event_id", "clipboard_source_tab_context_id",
                    "clipboard_link_age_seconds", "clipboard_source_observed", "clipboard_contents_captured"):
            if key in meta:
                result[key] = meta[key]
        return result

    def visit(self, value: Any, *, detail: str, key: str = "") -> Any:
        if isinstance(value, dict):
            if "event_id" in value and "observed_at" in value and "event_type" in value:
                return self.event(value, detail=detail)
            if key == "metadata":
                return self.metadata(value) if detail == "rich" else {}
            result = {}
            for child_key, child in value.items():
                name = str(child_key)
                if name.casefold() in _DROP_FIELDS or name in {
                    "organization_id", "actor_id", "device_id", "sensor_id",
                }:
                    continue
                if name == "desktop_install_url":
                    # Trusted server-authored onboarding constant, not observed
                    # page content; retain the link for first-time connections.
                    if child == "https://owg.kinvectum.com/connect":
                        result[name] = child
                    continue
                safe = self.visit(child, detail=detail, key=name)
                if safe not in (None, "", [], {}) or name in {
                    "onboarding", "rows", "next_cursor", "resources",
                    "agent_runs", "resource_relations", "resource_agent_relations",
                    "candidates", "executions", "canonical_evidence", "examples",
                    "latest_observed_at", "recent_evidence_latest_received_at", "latest_snapshot_at",
                }:
                    # Public MCP compatibility: an empty array / null cursor
                    # is meaningful and must never disappear on projection.
                    result[name] = safe
            return result
        if isinstance(value, list):
            return [self.visit(x, detail=detail, key=key) for x in value]
        if isinstance(value, tuple):
            return [self.visit(x, detail=detail, key=key) for x in value]
        if isinstance(value, str):
            if key in _ID_LISTS:
                return value if _OPAQUE.fullmatch(value) else "[INVALID_REFERENCE]"
            if key == "target_label":
                return self.target_label(value)
            if key == "query":
                return self.target_label(value, token_kind="QUERY")
            if key in {"window_title", "page_title"}:
                return self.target_label(value, token_kind="TITLE")
            if key in {"step", "readable_steps", "semantic_steps", "core_steps",
                       "readable_step", "from_step", "to_step"}:
                if value.startswith(("surface:", "action:", "tool:")) and _OPAQUE.fullmatch(value):
                    return value
                return self.target_label(value, token_kind="STEP")
            return value if key in _IDS or key in {"observed_at", "snapshot_until", "next_cursor"} else self.text(value)
        return value


def project(value: dict[str, Any], *, secret: str, principal: str, detail: str = "compact", owner_names: Iterable[str] = ()) -> dict[str, Any]:
    from shared.core.personal_chat_privacy import suppress_personal_chat_evidence
    from shared.core.private_browsing import suppress_private_browsing

    # Legacy synced rows require the same never-disclose rules as local AI.
    value = suppress_personal_chat_evidence(value)
    value = suppress_private_browsing(value)
    if detail not in {"compact", "rich"}:
        raise ValueError("detail must be compact or rich")
    safe = PublicRedactor(secret=secret, principal=principal, owner_names=owner_names).visit(value, detail=detail)
    if not isinstance(safe, dict):
        raise ValueError("hosted projection requires an object")
    if safe.get("data_layer") == "privacy_hardened_raw_rich_evidence":
        safe["data_layer"] = "hosted_redacted_evidence_projection"
    evidence_contract = safe.get("evidence_contract")
    if isinstance(evidence_contract, dict):
        evidence_contract["metadata_preserved"] = False
        evidence_contract["source_metadata_may_be_present_in_gateway"] = True
        evidence_contract["hosted_redaction_applied"] = True
    safe["privacy_representation"] = {
        "level": "hosted_redacted",
        "detail": detail,
        "arbitrary_metadata_disclosed": False,
        "agent_prompt_content_disclosed": False,
        "source_store_modified": False,
        "source": "stored_gateway_evidence",
    }
    return safe
