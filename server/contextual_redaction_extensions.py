from __future__ import annotations

"""Conservative edge-case extensions for AI-context person redaction.

The core detector stays the primary implementation. This module handles a few
work-title forms that become awkward after the normal presentation pass:
surname-first directory order where the surname was already tokenized,
slash-separated people, lower-case full names, possessives, and common surname
particles. It only replaces spans supported by the bundled first/surname lists.
"""

import bisect
import re
from typing import Any, Callable

from . import presentation
from .contextual_redaction import _fold, AMBIGUOUS_NAMES, FIRST_NAMES, LOWERCASE_COMMON_WORDS, SURNAMES, STOPWORDS, ORGANIZATIONS, PLACE_ORG_NOUNS

_WORD = r"[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ'’-]*"
_TOKEN = r"(?:OWNER|PERSON(?:_[0-9A-F]{4,})?|[A-Z][A-Z_]*_[0-9A-F]{4,})"
_PARTICLES = frozenset({"van", "von", "de", "da", "del", "della", "der", "den", "af", "bin", "al", "el", "la", "le", "di", "du"})
_POSSESSIVE_RE = re.compile(rf"\b({_WORD})\s+({_WORD})(['’]s)\b")
# "Jan van Berg", "Jan van der Berg", "María de la Cruz": one to three particles.
_PARTICLE_RE = re.compile(rf"\b({_WORD})((?:\s+(?i:{'|'.join(sorted(_PARTICLES))})){{1,3}})\s+({_WORD})\b")
_LOWER_PAIR_RE = re.compile(rf"\b({_WORD})\s+({_WORD})\b")
_LOWER_SINGLE_RE = re.compile(r"(?<![\w'’-])(?P<name>[a-zà-öø-ÿā-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,30})(?![\w'’@-]|\.\w|\s+(?!(?:" + "|".join(sorted(LOWERCASE_COMMON_WORDS | {"regarding", "tonight", "kl", "ikväll", "i"})) + r")\b)[a-zà-öø-ÿā-ɏ]|\s*[\[({]\s*at\s*[\])}])")
_WORD_START_RE = re.compile(r"(?<![A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ'’-])(?=[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ])")
_TOKEN_COMMA_RE = re.compile(rf"\b({_TOKEN}),\s+({_WORD})\b")
_TOKEN_SLASH_AFTER_RE = re.compile(rf"\b({_TOKEN})\s*/\s*({_WORD})\b")
_TOKEN_SLASH_BEFORE_RE = re.compile(rf"\b({_WORD})\s*/\s*({_TOKEN})\b")
_SEGMENT_SPLIT_RE = re.compile(r"\s+[-–—|·]\s+|\s*[|·]\s*|:\s+")
_SEARCH_TITLE_RE = re.compile(r"\s[-–—]\s(?:Google Search|Sök på Google)(?:\s[-–—].*)?$", re.I)
_STRONG_CUE_RE = re.compile(
    r"(?<![\w:])(?:chat|meeting|meet|call|message|email|mail|reply|lunch|fika|1:1|1on1|1-1\s+with|one-on-one|dm|cc|bcc|attendee|assigned|assignee|owner|contact|w/|"
    r"dear|hi|hello|hej|möte|samtal|ring|patient|candidate|"
    # Lowercase chat: "ask erik", "talk to anna", "thanks erik", "from anna:".
    r"ask|tell|talk|send|thanks|thank\s+you|thx|tack|danke|ping|text|remind|from|"
    r"(?:coffee|dinner|breakfast|brunch|drinks|walk|gym|run|kaffee|mittagessen|abendessen|frühstück|middag|frukost|kaffe|promenad|träning)\s+(?:with|mit|med)|"
    r"hallo|liebe|lieber|kära|käre|moin|servus|tjena|tja|hejsan|hey|yo|good\s+morning|guten\s+morgen|god\s+morgon|"
    r"happy\s+(?:birthday|bday)(?:\s+to)?|grattis(?:\s+på\s+födelsedagen)?|alles\s+gute(?:\s+zum\s+geburtstag)?|according\s+to|enligt|"
    r"hos|bei|treffen\s+mit|träff\s+med|träffa|facetime|skype|whatsapp|"
    # Payments and call-backs: "venmo erik", "swish till anna", "call back erik", "zurückrufen anna".
    r"venmo|swish(?:\s+till)?|swisha|betala|pay|paypal|send\s+money\s+to|transfer\s+to|överföring\s+till|überweisung\s+an|"
    r"(?:photos|pictures|profile)\s+of|anrufen|zurückrufen|call\s+back|ring\s+tillbaka|"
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
    r"to(?=\s*:)|by|reviewer|reviewers|approver|author|requester|reporter|"
    r"(?:my|min|mitt|mina|meine|mein)\s+(?:wife|husband|son|daughter|boss|partner|girlfriend|boyfriend|friend|colleague|brother|sister|"
    r"fru|man|dotter|chef|sambo|bror|syster|kollega|vän|kompis|flickvän|pojkvän|frau|mann|sohn|tochter|chefin|freund|freundin|bruder|schwester|kollege|kollegin)|"
    r"uncle|aunt|auntie|"
    r"(?:tennis|padel|golf|squash|badminton|movie|film|date|game(?:\s+night)?|study(?:\s+session)?|pair(?:ing|\s+programming)?|"
    r"interview|stand-?up|review|demo|workshop|training|trip|resa|flight|flyg|session|sync|catch-?up|check-?in|kick-?off|onboarding)\s+(?:with|mit|med)|"
    r"fråga|frag|frage|(?:skicka|schick|schicke)\s+(?:till|an)|(?:prata|snacka)\s+med|(?:sprich|rede)\s+mit|mejla|maila|maile|ruf|ringa|från|von|påminn|erinnere|"
    r"(?:edited|shared|sent|created|added|invited|modified|updated|uploaded|posted|reviewed|approved|signed|seen)\s+by)"
    r"\s*:?\s+(?:with|from|to|med|från)?\s*$",
    re.I,
)

_LOWER_REPEAT_RE = re.compile(r"(?<![\w'’@./\\-])[a-zà-öø-ÿā-ɏ]{2,}(?![\w'’@/\\-]|\.\w)")
_LIST_AFTER_PERSON_RE = re.compile(
    r"\bPERSON_[0-9A-F]{4,}(?:[ \t]*,[ \t]*(?:(?:and|och|und|og)[ \t]+)?|[ \t]+(?:and|och|und|og|&)[ \t]+)$")
_LIST_ITEM_END_RE = re.compile(r"[ \t]*(?:[,;.]|$)|[ \t]+(?:and|och|und|og|&)[ \t]+", re.MULTILINE)
_FIRST = frozenset(name.casefold() for name in FIRST_NAMES)
_LAST = frozenset(name.casefold() for name in SURNAMES)


def _is_first(key: str) -> bool:
    return key in _FIRST or _fold(key) in _FIRST


def _is_last(key: str) -> bool:
    return key in _LAST or _fold(key) in _LAST
_AMBIG = frozenset(name.casefold() for name in AMBIGUOUS_NAMES)
_SEARCH_NON_NAMES = frozenset(x.casefold() for x in STOPWORDS | ORGANIZATIONS | PLACE_ORG_NOUNS) | {
    "price", "pricing", "weather", "invoice", "template", "calculator", "cardiology",
    "university", "hospital", "dress", "shoes", "software", "login", "support",
    "jobs", "careers", "recipe", "reviews", "meaning", "translation",
}


def _base(value: str) -> str:
    return str(value or "").strip("'’- ").casefold()


def _token(name: str) -> str:
    normalized = re.sub(r"\s+", " ", str(name or "")).strip().casefold()
    return presentation._token("PERSON", normalized)


def _in_never(text: str, start: int, end: int, never: tuple[str, ...]) -> bool:
    candidate = text[start:end].casefold()
    return any(candidate == phrase.casefold() for phrase in never if phrase.strip())


def _pre_redact(text: str, never: tuple[str, ...]) -> str:
    out = text

    def possessive(match: re.Match[str]) -> str:
        first, last, suffix = match.group(1), match.group(2), match.group(3)
        if _is_first(_base(first)) and _is_last(_base(last)) and not _in_never(match.string, match.start(), match.end(2), never):
            return _token(f"{first} {last}") + suffix
        return match.group(0)

    out = _POSSESSIVE_RE.sub(possessive, out)

    def particle(match: re.Match[str]) -> str:
        first, middle, last = match.group(1), match.group(2).strip(), match.group(3)
        if (
            _is_first(_base(first))
            and all(_base(word) in _PARTICLES for word in middle.split())
            and _is_last(_base(last))
            and not _in_never(match.string, match.start(), match.end(), never)
        ):
            return _token(f"{first} {' '.join(middle.split())} {last}")
        return match.group(0)

    out = _PARTICLE_RE.sub(particle, out)

    # Lower-case pairs are accepted only when the whole title segment is the
    # pair or it follows a strong person cue. This keeps common words/products
    # from becoming names merely because they occur in the lexicons.
    # Linear in the text length: long OCR pages hold thousands of word pairs.
    found: dict[str, str] = {}  # lower-case given name -> the name it was tokenized as
    segment_bounds = []
    left = 0
    for split in _SEGMENT_SPLIT_RE.finditer(out):
        segment_bounds.append((left, split.start()))
        left = split.end()
    segment_bounds.append((left, len(out)))
    segment_starts = [a for a, _ in segment_bounds]

    # Every pair of adjacent words, overlapping: "hej anna berg" must see
    # "anna berg", not only "hej anna" followed by a lone "berg".
    parts: list[str] = []
    last_end = 0
    for start_at in _WORD_START_RE.finditer(out):
        match = _LOWER_PAIR_RE.match(out, start_at.start())
        if not match or match.start() < last_end:
            continue
        first, last = match.group(1), match.group(2)
        fk, lk = _base(first), _base(last)
        if first != first.lower() or last != last.lower():
            continue
        if not _is_first(fk) or fk in _AMBIG or lk in _AMBIG or lk in LOWERCASE_COMMON_WORDS:
            continue
        search_lead = match.start() == 0 and bool(_SEARCH_TITLE_RE.search(out[match.end():]))
        search_surname = search_lead and lk not in _SEARCH_NON_NAMES and len(lk) >= 3
        if not _is_last(lk) and not search_surname:
            continue
        a, b = segment_bounds[bisect.bisect_right(segment_starts, match.start()) - 1]
        seg_exact = match.end() <= b and out[a:b].strip(" ,;()[]") == match.group(0)
        # The cue regex is anchored at the end, so a short window before the pair is enough.
        cue = bool(_STRONG_CUE_RE.search(out[max(0, match.start() - 60):match.start()]))
        # A non-ambiguous given name leading a person-shaped search can have
        # an uncommon surname absent from the bundled list. Preserve qualifiers.
        # Ordinary product/business query terms above remain untouched.
        if not (seg_exact or cue or search_lead) or _in_never(out, match.start(), match.end(), never):
            continue
        parts.append(out[last_end:match.start()])
        parts.append(_token(match.group(0)))
        found.setdefault(fk, match.group(0))
        last_end = match.end()
    parts.append(out[last_end:])
    out = "".join(parts)

    # "Chat with priya": one lower-case, unambiguous listed given name right
    # after a strong person cue.
    def single(match: re.Match[str]) -> str:
        name = match.group("name")
        key = _base(name)
        if not name.islower() or not _is_first(key) or key in _AMBIG or key in _SEARCH_NON_NAMES or _in_never(out, match.start("name"), match.end("name"), never):
            return match.group(0)
        before = out[max(0, match.start("name") - 60):match.start("name")]
        # "Cc: anna, lars, priya": the next name in a list after a masked person.
        listed = _LIST_AFTER_PERSON_RE.search(before) and _LIST_ITEM_END_RE.match(out, match.end("name"))
        if not (_STRONG_CUE_RE.search(before) or listed):
            return match.group(0)
        found.setdefault(key, name)
        return match.group(0)[: match.start("name") - match.start()] + _token(name)

    # A list ("anna, lars, priya") resolves one name per pass.
    for _ in range(8):
        nxt = _LOWER_SINGLE_RE.sub(single, out)
        if nxt == out:
            break
        out = nxt

    # "hej anna! anna, kan du kolla?": a later lower-case mention of a given
    # name found above is the same person. Surnames are not carried over,
    # since many are everyday words in lower case ("berg", "holm").
    repeat = {k: v for k, v in found.items() if k not in LOWERCASE_COMMON_WORDS and k not in _SEARCH_NON_NAMES}
    if repeat:
        out = _LOWER_REPEAT_RE.sub(
            lambda m: _token(repeat[m.group(0)])
            if m.group(0) in repeat and not _in_never(out, m.start(), m.end(), never) else m.group(0), out)
    return out


def _post_redact(text: str, never: tuple[str, ...]) -> str:
    def comma(match: re.Match[str]) -> str:
        token, given = match.group(1), match.group(2)
        key = _base(given)
        if _is_first(key) and key not in _AMBIG and not _in_never(match.string, match.start(2), match.end(2), never):
            return f"{token}, {_token(given)}"
        return match.group(0)

    out = _TOKEN_COMMA_RE.sub(comma, text)

    def slash_after(match: re.Match[str]) -> str:
        token, given = match.group(1), match.group(2)
        key = _base(given)
        if _is_first(key) and key not in _AMBIG and not _in_never(match.string, match.start(2), match.end(2), never):
            return f"{token} / {_token(given)}"
        return match.group(0)

    def slash_before(match: re.Match[str]) -> str:
        given, token = match.group(1), match.group(2)
        key = _base(given)
        if _is_first(key) and key not in _AMBIG and not _in_never(match.string, match.start(1), match.end(1), never):
            return f"{_token(given)} / {token}"
        return match.group(0)

    out = _TOKEN_SLASH_AFTER_RE.sub(slash_after, out)
    out = _TOKEN_SLASH_BEFORE_RE.sub(slash_before, out)
    return out


def augment(redact: Callable[[str], str], settings: dict[str, Any] | None = None) -> Callable[[str], str]:
    never = tuple(str(x) for x in (settings or {}).get("never_redact", []) if str(x).strip())

    def wrapped(text: str) -> str:
        value = _pre_redact(str(text or ""), never)
        value = redact(value)
        return _post_redact(value, never)

    return wrapped


def install(ai_context_module: Any) -> None:
    """Patch the AI-context redactor factory once without altering storage."""
    if getattr(ai_context_module, "_DOGFOOD_REDACTION_EXTENSIONS", False):
        return
    original = ai_context_module.contextual_text_redactor

    def contextual_text_redactor(settings: dict[str, Any] | None = None):
        effective = settings or ai_context_module.user_settings()
        return augment(original(effective), effective)

    ai_context_module.contextual_text_redactor = contextual_text_redactor
    ai_context_module._DOGFOOD_REDACTION_EXTENSIONS = True


__all__ = ["augment", "install"]
