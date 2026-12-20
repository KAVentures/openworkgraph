"""Shared high-precision person-introduction/signature redaction cues.

This helper is deliberately independent of storage, token-key generation and
transport. Local and hosted callers choose their own existing stable-token
function. One conservative cue grammar avoids drifting privacy behavior.
"""
from __future__ import annotations

import functools
import re
from collections.abc import Callable, Collection

_SELF_NAME_CUE = re.compile(
    r"(?i:(?<!\w)(?:mitt\s+namn\s+är|jag\s+heter|namnet\s+är|"
    r"my\s+name\s+is|vänliga\s+hälsningar|med\s+vänliga\s+hälsningar|"
    r"hälsningar|vänlig\s+hälsning|mvh\.?|hilsen|best\s+regards|kind\s+regards|warm\s+regards|regards|cheers|best\s+wishes|"
    r"mit\s+freundlichen\s+grüßen|freundliche\s+grüße|viele\s+grüße|liebe\s+grüße|beste\s+grüße|"
    r"cordialement|bien\s+à\s+vous|saludos|un\s+saludo|atentamente|cordiali\s+saluti|distinti\s+saluti|"
    r"atenciosamente|cumprimentos|met\s+vriendelijke\s+groet|groeten|venlig\s+hilsen|med\s+vennlig\s+hilsen|"
    r"ystävällisin\s+terveisin|terveisin|pozdrawiam|s\s+pozdravem|"
    # Thanks sign-offs only with a comma: "Thanks, Ylvi"; "Danke Schön" is not a signature.
    r"(?:thanks|thank\s+you|many\s+thanks|thx|tack|tusen\s+tack|danke|vielen\s+dank|merci)(?=[ \t]*,)))"
    # The given name, and a surname on the same line: "Best regards, Quirin Habermehl".
    r"[ \t]*[,:\-]?\s*([A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{2,40}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40})?)(?![\w'’-])"
)
# A typing or recording indicator by a listed given name: "Erik typing…", "Anna schreibt…",
# "Anna and Erik are typing", "Sarah is recording audio".
_TYPING_INDICATOR = re.compile(
    r"(?<![\w'’-])([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,40})"
    r"(?:[ \t]+(?:and|och|und|&)[ \t]+([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,40}|PERSON_[0-9A-F]{6,}))?"
    r"(?=[ \t]+(?i:(?:is|are)\s+typing|(?:typing|skriver|schreibt|schreiben|tippt|tippen)(?=\s*(?:…|\.\.\.))|"
    r"(?:is|are)\s+recording(?:\s+(?:audio|a\s+voice\s+message|a\s+video))?|nimmt\s+eine\s+sprachnachricht\s+auf|"
    r"spelar\s+in\s+(?:ljud|ett\s+röstmeddelande)))"
)
# Warm, informal sign-offs: "Kram, Ylvi", "Love, Quirin", "Take care Anna".
# Only a listed name counts ("Love Actually" is a film, "Sorry, Wrong Number" a message).
_WARM_SIGNOFF_CUE = re.compile(
    r"(?i:(?<![\w-])(?:(?:lots\s+of\s+|much\s+|all\s+my\s+)?love|kram(?:ar)?|stor\s+kram|puss\s+och\s+kram|hugs|"
    r"xoxo|bussi|tsch[üu]ss?|bis\s+bald|vi\s+ses|ha\s+det\s+bra|see\s+you|talk\s+soon|take\s+care|"
    r"pass\s+auf\s+dich\s+auf|umarmung(?:en)?|dicke\s+umarmung|"
    r"thank\s+you(?:\s+so\s+much)?|thanks(?:\s+a\s+lot|\s+so\s+much)?|many\s+thanks|thx|"
    r"danke(?:\s+sch[öo]n)?|vielen\s+dank|tack(?:\s+s[åa]\s+mycket)?|tusen\s+tack|"
    r"sorry|well\s+done|great\s+job|good\s+job|nice\s+work|gut\s+gemacht|bra\s+jobbat|glückwunsch|kudos|"
    r"entschuldigung|förlåt))"
    r"[ \t]*(,?)[ \t]*([A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{2,40}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40})?)(?![\w'’-])"
)
# A signature as the last line of a message after a dash ("...\n— Quirin
# Habermehl", "...\n-- Ylvi Brennecke"), or after a mobile sign-off ("Sent
# from my iPhone, Quirin Habermehl"), names the author. A lone dash line
# elsewhere is a list item ("- Action Items"), so it is left alone.
_DASH_SIGNATURE = re.compile(
    r"(?m)(?:(?<=\n)[ \t]*(?:[—–]|--)(?=[^\n]*\s*\Z)|^[ \t]*(?i:sent\s+from\s+my\s+(?:iphone|ipad|android|phone|mobile|samsung\s+galaxy)|"
    r"skickat\s+från\s+min\s+(?:iphone|ipad|mobil|telefon)|von\s+meinem\s+(?:iphone|handy|smartphone)\s+gesendet)[ \t]*,)"
    r"[ \t]*([A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{2,40}[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40})[ \t]*$"
)
_SIGNOFF_GROUP_WORDS = frozenset(
    "alla allihop allihopa allen euch ihnen everybody everyone all next again folks guys team teamet".split()
)
_UNIT_NAME_RE = re.compile(
    r"(?i)(?:avdelningen|avdelning|teamet|gruppen|enheten|kontoret|kansliet|sektionen|redaktionen|ledningen|"
    r"abteilung|team|gruppe|sekretariat|service|support|desk)$"
)
# "Thanks," on its own line, then the sender's name on the next line.
_THANKS_SIGNATURE = re.compile(
    r"(?i:(?<!\w)(?:thanks|thank\s+you|many\s+thanks|tack|danke|merci|gracias|grazie|obrigad[oa]|dank\s+je)),"
    r"[ \t]*\n[ \t]*([A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{2,40}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40})?)(?=[ \t]*(?:\n|$))"
)
# A signature block: a line that is only a name, then a line with a job title.
_JOB_TITLE_WORDS = (
    r"engineer|manager|director|head\s+of|ceo|cto|cfo|coo|cio|ciso|founder|co-founder|lead|consultant|analyst|"
    r"developer|designer|specialist|coordinator|officer|president|vp|vice\s+president|partner|associate|advisor|"
    r"adviser|recruiter|assistant|architect|scientist|researcher|accountant|controller|counsel|attorney|lawyer|"
    r"nurse|physician|doctor|professor|lecturer|teacher|student|intern|owner|administrator|representative|"
    r"geschäftsführer|geschäftsführerin|leiter|leiterin|berater|beraterin|vd|chef|projektledare|säljare|"
    r"responsable|directeur|directrice|gerente|director[ae]?|jefe|jefa|direttore|direttrice|responsabile"
)
_SIGNATURE_BLOCK_NAME = re.compile(
    r"(?:^|(?<=\n))[ \t]*([A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ]{1,40}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}){1,2})"
    r"(?=[ \t]*\n[^\n]{0,80}?(?i:(?<![\w])(?:" + _JOB_TITLE_WORDS + r"))(?![\w]))"
)
# Chat transcript speakers next to a timestamp: "[10:42] Ylvi Brennecke: …",
# "10:42 - Quirin Habermehl: …", Slack's "Quirin Habermehl  10:42 AM" and
# WhatsApp's "Ottilie Brandauer, 10:42".
_SPEAKER_NAME = r"[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}){1,2}"
_TIME = r"\d{1,2}[:.]\d{2}(?::\d{2})?(?:[ \t]?(?:[AaPp]\.?[Mm]\.?))?"
_TIMED_SPEAKER = re.compile(
    r"(?:^|(?<=\n))[ \t]*(?:\[?" + _TIME + r"\]?[ \t]*[-–—]?[ \t]*)(" + _SPEAKER_NAME + r")(?=[ \t]*:)"
    r"|(?:^|(?<=\n))[ \t]*(" + _SPEAKER_NAME + r")(?=(?:[ \t]{2,}|,[ \t]*|[ \t]+[-–—][ \t]+)" + _TIME + r"[ \t]*(?:\n|$))"
)
_SYSTEM_SPEAKERS = frozenset(
    "server adobe premiere photoshop build deploy deployment monitor monitoring alert alerts alertmanager pipeline scheduler cron service "
    "assistant agent support helpdesk notification notifications reminder calendar meeting room standup notes "
    "release daily weekly agenda update updates summary log logs error warning info debug screen sharing recording "
    "transcription captions whiteboard poll breakout lobby waiting bahn telekom airlines airways bank kundtjänst "
    "kundenservice customer".split()
)
# Meeting participants: a role or pronoun tag after the name ("Ylvi
# Brennecke (she/her)", "Quirin Habermehl (Host)"), or a presence verb after
# a two- or three-word name ("Ottilie Brandauer is typing…").
_PARTICIPANT_TAG = (
    r"[(\[](?i:she/her|he/him|they/them|she/they|he/they|they/she|they/he|sie/ihr|er/ihm|hon/henne|han/honom|"
    r"external|extern|externe?|ext|guest|gast|gäst|invité|host|co-host|cohost|organi[sz]er|organisateur|presenter|"
    r"moderator|unverified|me|you|ich|du|jag|värd|medvärd|organisatör|presentatör|veranstalter(?:in)?|"
    r"organisator(?:in)?|gastgeber(?:in)?|nicht\s+verifiziert|overifierad)[)\]]"
)
_PARTICIPANT_NAME = r"[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40}){1,2}"
_MEETING_PARTICIPANT = re.compile(
    r"(?<![\w'’-])(" + _PARTICIPANT_NAME + r")(?=[ \t]*(?:" + _PARTICIPANT_TAG + r"|[ \t](?i:and|och|und|et|y)[ \t]+\d{1,4}[ \t]+(?i:others?|more|andra|till|weitere|autres|otros)(?![\w])|[ \t]\+[ \t]?\d{1,3}(?=[ \t]+[-–—|][ \t])|[ \t]·[ \t](?:1st|2nd|3rd\+?)(?:[ \t]|$)|\[[^\]\n]{1,40}\][ \t]+"
    r"(?i:joined|left|is\s+presenting|is\s+sharing))"
    # Presence shown beside a name: "Quirin Habermehl (Away)", "Ylvi Brennecke • Active now".
    r"|[ \t]*\((?i:away|busy|offline|available|do\s+not\s+disturb|dnd|out\s+of\s+office|ooo|in\s+a\s+meeting|"
    r"borta|upptagen|ledig|abwesend|beschäftigt|absent|occupé|"
    # Absence reasons beside a name: "Ylvi Brennecke (sick)", "Quirin Habermehl (föräldraledig)".
    r"sick|ill|sjuk|sjukskriven|krank|krankgeschrieben|malade|enfermo|enferma|vab|föräldraledig|tjänstledig|"
    r"elternzeit|mutterschutz|(?:on\s+)?(?:parental|sick|maternity|paternity|medical)\s+leave|on\s+leave|"
    r"vacation|on\s+vacation|semester|urlaub|congé)\)"
    r"|[ \t]+[-•·][ \t]+(?i:do\s+not\s+disturb|active\s+now|active\s+\d+\s*[mh]\s+ago|away|busy|offline|"
    r"aktiv\s+nu|upptagen|abwesend)(?=[ \t]*$)"
    # Network degree beside a name: "Quirin Habermehl • 1st degree connection".
    r"|[ \t]+[•·][ \t]+(?:1st|2nd|3rd\+?)(?:\s+degree\s+connection)?(?![\w])"
    # A chat message header: "Ylvi Brennecke 9:41 AM", "Quirin Habermehl — Today at 09:41",
    # "Ylvi Brennecke • 2m", "Quirin Habermehl in #general: deploy done".
    r"|[ \t]+\d{1,2}:\d\d[ \t]*(?:AM|PM|am|pm)(?=[ \t]*$)"
    r"|[ \t]+(?:[—–-][ \t]+)?(?i:today|yesterday|idag|igår|heute|gestern)[ \t]+(?i:at|kl\.?|um)[ \t]+\d{1,2}[:.]\d\d"
    r"|[ \t]+[•·][ \t]+\d{1,3}[smhdw](?=[ \t]*$)|[ \t]+in[ \t]+#[\w-]+:)"
    r"|(?<![\w'’-])(" + _PARTICIPANT_NAME + r")(?=[ \t]+(?i:is\s+typing|typing(?=\s*(?:…|\.\.\.))|is\s+presenting|is\s+sharing|"
    r"is\s+speaking|raised\s+(?:their|a|her|his)\s+hand|has\s+joined|has\s+left|joined\s+the|left\s+the|"
    r"skriver|tippt|schreibt|écrit\s+un|está\s+escribiendo|écrit(?=\s*(?:\.\.\.|…))|sta\s+scrivendo|is\s+aan\s+het\s+typen|pisze(?=\s*(?:\.\.\.|…))|está\s+digitando|yazıyor|"
    # Chat membership, presence and media notices in German and Swedish.
    r"hat\s+(?:den\s+(?:kanal|chat)|die\s+gruppe|das\s+meeting)\s+verlassen|ist\s+(?:dem\s+(?:kanal|chat)|der\s+gruppe)\s+beigetreten|"
    r"hat\s+(?:ein|eine|einen)\s+(?:foto|bild|video|datei|sprachnachricht|gif|sticker|link)\s+gesendet|"
    r"ist\s+jetzt\s+(?:online|offline|abwesend)|är\s+(?:inte\s+tillgänglig|upptagen|nu\s+(?:online|tillgänglig))|"
    r"(?:lade|har\s+lagt)\s+till\s+dig|hat\s+(?:dich|Sie)\s+(?:zur|zum|zu)\s+\S+(?:\s+\S+)?\s+hinzugefügt|"
    r"gick\s+med\s+i\s+(?:gruppen|kanalen|chatten|mötet)|lämnade\s+(?:gruppen|kanalen|chatten)|"
    # Invitations, comments, tasks and access requests: "… hat Sie zu einer Besprechung eingeladen".
    r"hat\s+(?:dich|Sie)\s+(?:zu\s+\S+(?:\s+\S+)?\s+)?eingeladen|hat\s+(?:\S+\s+){1,3}kommentiert|"
    r"hat\s+(?:dir|Ihnen)\s+(?:\S+\s+){1,2}zugewiesen|bittet\s+um\s+zugriff|hat\s+(?:deine|Ihre)\s+anfrage\s+(?:genehmigt|abgelehnt)|"
    r"tilldelade\s+dig|(?:begär|har\s+begärt)\s+åtkomst|"
    # Absence status after a name: "Quirin Habermehl OOO", "… sjuk", "… krank", "… ist nicht im Büro".
    r"(?:ooo|wfh|ledig|sjuk|sjukskriven|krank|krankgeschrieben|im\s+urlaub|på\s+semester|on\s+leave|out\s+sick|off\s+sick|sick|on\s+(?:vacation|holiday|pto)|(?:parental|maternity|paternity|sick)\s+leave|föräldraledig|elternzeit)\s*$|"
    r"ist\s+nicht\s+im\s+büro|är\s+inte\s+på\s+kontoret|"
    # The same status in brackets: "Quirin Habermehl (OOO until Monday)", "Ylvi Brennecke (ledig v. 32)".
    r"\((?i:ooo|out\s+of\s+(?:the\s+)?office|on\s+leave|ledig|sjuk|krank|im\s+urlaub|på\s+semester|on\s+(?:vacation|holiday|pto))\b[^()\n]{0,40}\)\s*$|"
    # Social notices: messages, reactions, shares, profile views and birthdays.
    r"hat\s+(?:dir\s+|Ihnen\s+)?eine\s+(?:nachricht|sprachnachricht)\s+hinterlassen|hat\s+auf\s+(?:deine|Ihre|deinen|Ihren|dein|Ihr)\s+\S+\s+reagiert|"
    r"delade\s+(?:ditt|din|dina)|hat\s+(?:dein|Ihr)\s+profil\s+(?:angesehen|besucht)|har\s+(?:besökt|tittat\s+på)\s+din\s+profil|"
    r"gratuliert\s+(?:dir|Ihnen)|gratulerar\s+dig|hat\s+heute\s+geburtstag|fyller\s+år\s+idag|has\s+a\s+birthday\s+today|"
    r"reacted\s+\S{1,8}\s+to\s+(?:your|a|the)\s+message|reagerade\s+(?:med\s+)?\S{1,8}\s+på|"
    # Calendar and sharing notices: "Quirin Habermehl has accepted this invitation",
    # "Ylvi Brennecke invited you to …", "Ottilie Brandauer shared a document with you".
    r"has\s+accepted|has\s+declined|has\s+tentatively|has\s+proposed|accepted\s+your|declined\s+your|"
    # E-signature notices: "Ylvi Brennecke has signed your document - DocuSign".
    r"voted\s+in\s+your\s+(?:poll|survey)|created\s+a\s+(?:poll|survey)(?=\s*(?::|$))|hat\s+in\s+(?:deiner|Ihrer)\s+umfrage\s+abgestimmt|hat\s+eine\s+umfrage\s+erstellt|röstade\s+i\s+din\s+omröstning|skapade\s+en\s+omröstning|hat\s+(?:die|deine|Ihre)\s+einladung\s+(?:angenommen|abgelehnt)|hat\s+mit\s+vorbehalt\s+zugesagt|a\s+(?:accepté|refusé)\s+(?:votre|ton|l[\'’])\s?invitation|heeft\s+de\s+uitnodiging\s+(?:geaccepteerd|afgewezen)|ha\s+(?:aceptado|rechazado)\s+(?:la|tu|su)\s+invitación|har\s+redigerat(?=\s)|is\s+(?:editing|viewing)(?=\s*$)|bearbeitet\s+gerade|redigerar(?=\s*$)|hat\s+(?:einen\s+kommentar\s+hinterlassen|kommentiert)|lämnade\s+en\s+kommentar|har\s+kommenterat|assigned\s+[^\s]{1,40}(?:\s+[^\s]{1,40}){0,3}?\s+to\s+you|har\s+tilldelat\s+dig|hat\s+(?:deinen|deine|dein|Ihren|Ihre|Ihr)\s+\w+\s+(?:genehmigt|abgelehnt|freigegeben)|har\s+(?:godkänt|avslagit|avvisat)\s+(?:din|ditt|dina)(?=\s)|is\s+(?:now\s+)?on[\s-]call(?=\s*$)|hat\s+(?:jetzt\s+)?rufbereitschaft(?=\s*$)|har\s+jour(?=\s*$)|wants\s+to\s+swap\s+shifts|picked\s+up\s+your\s+shift|(?:acknowledged|resolved|escalated)\s+the\s+incident|hat\s+(?:deine|Ihre)\s+schicht\s+übernommen|hat\s+den\s+vorfall\s+(?:bestätigt|gelöst)|har\s+tagit\s+ditt\s+pass|har\s+(?:kvitterat|löst)\s+incidenten|requested\s+(?:time\s+off|leave|pto|a\s+day\s+off|parental\s+leave)|hat\s+(?:urlaub|elternzeit|sonderurlaub|homeoffice)\s+beantragt|har\s+ansökt\s+om\s+(?:ledighet|semester|föräldraledighet|tjänstledighet)|a\s+demandé\s+(?:un\s+congé|des\s+congés)|opened\s+(?:an\s+issue|a\s+pull\s+request|this\s+issue)|(?:starred|forked|watched)\s+your\s+(?:repository|repo|project)|left\s+(?:review\s+comments|a\s+review)|wants\s+to\s+meet\s+you|added\s+you\s+on\s+(?:snapchat|instagram|facebook|discord|telegram|whatsapp|signal)|(?:poked|waved\s+at|winked\s+at)\s+you|hat\s+dir\s+zugewinkt|hat\s+dich\s+angestupst|vinkade\s+(?:till|åt)\s+dig|was\s+(?:absent|marked\s+absent)(?=\s|$)|fehlt\s+(?:heute|krankheitsbedingt|entschuldigt|unentschuldigt)|was\s+picked\s+up(?=\s|$)|(?:har\s+hämtats|blev\s+hämtad)|gave\s+you\s+kudos|hat\s+dir\s+kudos\s+gegeben|gav\s+dig\s+kudos|beat\s+your\s+(?:record|time|score|pr)|challenged\s+you|passed\s+you\s+on\s+the\s+leaderboard|closed\s+(?:all\s+(?:three|their)\s+)?rings|joined\s+(?:strava|peloton|garmin\s+connect|komoot|runkeeper)|completed\s+an?\s+\d[\d.,]*\s?(?:km|mi|miles?|k)\s+(?:run|ride|walk|swim|hike)|hat\s+einen\s+(?:lauf|ritt|radausflug|spaziergang)\s+beendet|(?:sprang|cyklade|gick|simmade)\s+\d[\d.,]*\s?(?:km|mi|miles?|k)|arrived\s+(?:at\s+)?home|(?:un)?locked\s+the\s+(?:front\s+|back\s+|garage\s+)?door|kom\s+hem|är\s+hemma|asked\s+to\s+buy|möchte\s+(?:eine\s+app|etwas)\s+kaufen|vill\s+köpa(?=\s)|joined\s+your\s+family|ist\s+deiner\s+familie\s+beigetreten|gick\s+med\s+i\s+din\s+familj|subscribed\s+to\s+your\s+(?:newsletter|channel|podcast|blog|list)|unsubscribed(?=\s*$|\s+from\s+your)|became\s+a\s+(?:member|patron|supporter|subscriber)|tipped\s+you|sent\s+a\s+super\s+(?:chat|sticker|thanks)|hat\s+(?:deinen|Ihren)\s+(?:kanal|newsletter|podcast)\s+abonniert|prenumererar\s+nu\s+på|made\s+(?:an\s+offer|a\s+bid)\s+on\s+your|bought\s+your\s+(?:item|listing|product)|asked\s+about\s+your\s+(?:item|listing)|left\s+you\s+feedback|hat\s+dir\s+ein\s+angebot\s+gemacht|har\s+lagt\s+ett\s+bud|is\s+now\s+playing(?=\s+(?!(?i:on|in|at|now)\s)\S)|spielt\s+jetzt(?=\s+\S)|spelar\s+nu(?=\s+\S)|is\s+(?:now\s+)?live\s+on\s+(?:twitch|youtube|kick|tiktok)|unlocked\s+(?:an|a\s+new)\s+achievement|wants\s+to\s+play(?=\s*$|\s)|gifted\s+you\s+(?:a|an)(?=\s)|shared\s+a\s+contact(?:\s+card)?|hat\s+einen\s+kontakt\s+geteilt|delade\s+en\s+kontakt|hat\s+(?:das|den|die)\s+(?:dokument|vertrag|vereinbarung)\s+unterschrieben|hat\s+unterschrieben(?=\s*$)|har\s+(?:signerat|undertecknat)(?=\s)|donated\s+[$€£]?\d[\d.,]*(?=\s|$)|hat\s+\d[\d.,]*\s?(?:€|eur|\$)\s+gespendet|har\s+skänkt\s+\d[\d.,]*(?=\s)|joined\s+(?:using|with|via)\s+your\s+(?:referral|invite|invitation)\s+(?:link|code)|hat\s+sich\s+über\s+(?:deinen|Ihren)\s+(?:einladungslink|empfehlungslink)\s+angemeldet|har\s+gått\s+med\s+via\s+din\s+(?:inbjudningslänk|värvningslänk)|is\s+(?:waiting\s+)?at\s+(?:the\s+)?(?:reception|front\s+desk|lobby)|(?:wartet|ist)\s+am\s+empfang|väntar\s+i\s+(?:receptionen|entrén)|applied\s+(?:for|to)(?=\s)|hat\s+sich\s+(?:auf\s+\S+(?:\s+\S+){0,3}\s+)?beworben|har\s+sökt\s+(?:tjänsten|jobbet)|is\s+attending(?=\s)|is\s+interested\s+in(?=\s)|rsvp[\'’]?d\s+(?:yes|no|maybe)|nimmt\s+(?:am\s+event\s+)?teil(?=\s*$)|ist\s+interessiert(?=\s*$)|kommer\s+på\s+(?:eventet|evenemanget)|är\s+intresserad\s+av(?=\s)|answered\s+your\s+question|(?:up|down)voted\s+your\s+(?:answer|question|post|comment)|asked\s+a\s+question\s+in|followed\s+your\s+question|hat\s+deine\s+frage\s+beantwortet|har\s+besvarat\s+din\s+fråga|(?:has\s+)?started\s+following\s+your\s+(?:playlist|podcast|channel)|wants\s+to\s+join|requested\s+to\s+join|möchte\s+der\s+gruppe\s+beitreten|was\s+removed\s+from\s+the\s+(?:group|chat|channel|team)|wurde\s+aus\s+der\s+gruppe\s+entfernt|togs\s+bort\s+från\s+gruppen|blocked\s+you|unfollowed\s+you|hat\s+dich\s+blockiert|har\s+blockerat\s+dig|viewed\s+your\s+(?:story|post|reel)|took\s+a\s+screenshot|shared\s+your\s+(?:post|story|reel|photo|video)|hat\s+auf\s+(?:deine|Ihre)\s+story\s+geantwortet|hat\s+(?:deine|Ihre)\s+story\s+angesehen|har\s+(?:sett|delat)\s+din\s+(?:story|post|bild)|(?:updated|changed)\s+(?:their|his|her)\s+(?:profile\s+(?:picture|photo)|cover\s+photo|status|bio)|posted\s+a\s+new\s+(?:photo|video|story)|added\s+(?:a\s+)?new\s+(?:story|photos?)|went\s+live|hat\s+ein\s+neues\s+(?:profilbild|titelbild)|har\s+uppdaterat\s+sin\s+(?:profilbild|omslagsbild|status)|a\s+mis\s+à\s+jour\s+sa\s+photo\s+de\s+profil|completed\s+[\"“„][^\"”“\n]{1,80}[\"”“]|(?:moved|archived|copied)\s+this\s+(?:card|task|issue|item)|hat\s+(?:diese\s+)?(?:karte|aufgabe)\s+(?:verschoben|archiviert|erledigt)|flyttade\s+(?:detta\s+)?kort|rated\s+you|left\s+you\s+a\s+(?:review|rating|recommendation)|recommended\s+you|hat\s+dich\s+(?:bewertet|empfohlen)|har\s+(?:betygsatt|rekommenderat)\s+dig|teilt\s+(?:seinen|ihren|den)\s+(?:live-?)?standort|delar\s+sin\s+(?:plats|position)|partage\s+sa\s+position|comparte\s+su\s+ubicación|wants\s+to\s+send\s+you\s+money|requested\s+(?:[$€£]\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|£|\$|kr|sek|eur|usd))|owes\s+you|split\s+(?:the|a)\s+(?:bill|expense)\s+with\s+you|hat\s+dir\s+(?:[$€£]\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|£|\$|kr|sek|eur|usd))\s+(?:geschickt|gesendet|überwiesen)|har\s+swishat\s+dig|is\s+(?:now\s+)?offline|is\s+recording\s+(?:audio|a\s+voice\s+message)|zuletzt\s+(?:online|aktiv|gesehen)|ist\s+offline|senast\s+(?:aktiv|online|sedd)|är\s+(?:offline|frånvarande)|spelar\s+in\s+ljud|changed\s+(?:the\s+)?(?:group|chat|subject)\s+(?:name|description|icon|photo)|changed\s+(?:their|his|her)\s+(?:phone\s+number|profile\s+photo)|created\s+(?:the\s+)?group|(?:un)?pinned\s+a\s+message|deleted\s+this\s+message|hat\s+(?:die\s+gruppe|den\s+gruppennamen|die\s+gruppenbeschreibung)\s+(?:erstellt|geändert)|hat\s+eine\s+nachricht\s+(?:gelöscht|angeheftet)|skapade\s+gruppen|ändrade\s+(?:gruppnamnet|gruppens\s+namn)|fäste\s+ett\s+meddelande|raderade\s+(?:ett|detta)\s+meddelande|is\s+(?:fundraising|raising\s+money)\s+for|sammelt\s+spenden\s+für|samlar\s+in\s+(?:pengar\s+)?till|ist\s+jetzt\s+mit\s+(?:dir|Ihnen)\s+befreundet|är\s+nu\s+(?:din\s+vän|vän\s+med\s+dig)|is\s+now\s+your\s+friend|accepted\s+your\s+friend\s+request|is\s+requesting\s+your\s+(?:signature|approval)|wants\s+to\s+share\s+(?:files?|a\s+folder|a\s+document)\s+with\s+you|has\s+signed|signed\s+(?:your|the)\s+(?:document|envelope|agreement|contract)|declined\s+to\s+sign|"
    r"har\s+signerat|har\s+undertecknat|hat\s+(?:unterschrieben|unterzeichnet|signiert)|"
    # Messages, mentions, calls and connection requests in Swedish, German and French.
    r"har\s+skickat|skickade\s+dig|hat\s+(?:dir|Ihnen|ihnen)\s+(?:\w+\s+){0,2}(?:gesendet|geschickt)|"
    r"vill\s+(?:ansluta|ha\s+kontakt)|möchte\s+sich\s+(?:mit\s+(?:dir|Ihnen)\s+)?vernetzen|"
    r"har\s+nämnt\s+dig|nämnde\s+dig|hat\s+(?:dich|Sie)\s+erwähnt|har\s+kommenterat|hat\s+kommentiert|"
    r"har\s+svarat|hat\s+geantwortet|t['’]a\s+(?:envoyé|mentionné|invité)|vous\s+a\s+(?:envoyé|mentionné)|"
    r"ringde|har\s+ringt|hat\s+angerufen|vous\s+a\s+appelé|te\s+ha\s+(?:enviado|mencionado|llamado)|"
    r"(?:accepted|declined|tentatively\s+accepted)\s+(?:this|the|your)\s+invitation|"
    r"via\s+(?:Google\s+(?:Docs|Sheets|Slides|Drive|Calendar|Chat)|Slack|Microsoft\s+Teams|Dropbox|DocuSign|Calendly|LinkedIn)|"
    r"invited\s+you|has\s+invited\s+you|shared\s+(?:a|an|the)\s+\w+\s+with\s+you|has\s+shared|"
    r"\(via\s+[A-Z][\w ]{1,30}\)|hat\s+(?:zugesagt|abgesagt)|har\s+(?:tackat|bjudit)|"
    r"is\s+calling|ringer|ruft\s+an|vous\s+appelle|sent\s+you\s+[$€£]?\d[\d.,]*|requested\s+[$€£]\d[\d.,]*|sent\s+you\s+(?:a|an|files|\d+\s+(?:files?|items?))|sent\s+(?:a|an)\s+(?:photo|video|"
    r"voice\s+message|file|sticker|gif|link|message|attachment)|skickade\s+(?:en|ett)|"
    r"har\s+delat|delade\s+(?:ett|en)|bjöd\s+in\s+dig|har\s+bjudit\s+in\s+dig|har\s+accepterat|har\s+avböjt|"
    r"hat\s+(?:ein|eine|einen)\s+\w+\s+(?:mit\s+ihnen|mit\s+dir)\s+geteilt|hat\s+sie\s+eingeladen|"
    r"(?:tentatively\s+)?(?:accepted|declined)\s*:|would\s+like\s+to\s+(?:join|connect)|vill\s+gå\s+med|möchte\s+beitreten|"
    r"reacted\s+(?:with|to)|left\s+(?:you\s+)?a\s+(?:voicemail|voice\s+message|message)|lämnade\s+ett\s+röstmeddelande|left\s+a\s+comment|commented\s+on|approved\s+these\s+changes|"
    r"requested\s+changes|mentioned\s+you|replied\s+to\s+(?:your|you)|is\s+now\s+following\s+you|"
    r"viewed\s+your\s+profile|endorsed\s+you|wants\s+to\s+connect|posted\s+in|tagged\s+you|"
    # Code-review timeline: "Quirin Habermehl pushed 3 commits", "Ylvi Brennecke opened this pull request".
    r"pushed\s+\d+\s+commits?|force-pushed|(?:opened|reopened)\s+this(?:\s+(?:pull\s+request|issue|merge\s+request))?|"
    r"self-assigned\s+this|(?:added|removed)\s+the\s+\S+(?:\s+\S+)?\s+labels?|requested\s+a\s+review|"
    r"marked\s+this\s+pull\s+request|converted\s+this|dismissed\s+\w+\s+stale\s+review|"
    r"started\s+(?:a\s+new\s+(?:position|job|role)|following\s+you)|(?:followed|is\s+following)\s+you|is\s+hiring|"
    r"började\s+följa\s+dig|följer\s+dig|folgt\s+dir|hat\s+eine\s+neue\s+stelle|"
    r"shared\s+[\"“«„][^\"”»“\n]{1,80}[\"”»“]\s+with\s+you|"
    r"hat\s+[\"“«„][^\"”»“\n]{1,80}[\"”»“]\s+für\s+(?:sie|dich)\s+freigegeben|"
    r"edited(?=\s+(?:the\s+)?(?:document|file|page|sheet|spreadsheet|doc|presentation|[\"“«„A-Z]))|"
    r"hat\s+(?:[\"“«„][^\"”»“\n]{1,80}[\"”»“]|\S+(?:\s+\S+)?)\s+bearbeitet|"
    r"uppdaterade\s+(?:beskrivningen|ärendet|statusen|titeln|uppgiften)|stängde\s+(?:ärendet|detta)|"
    r"hat\s+(?:das|den|die|ein|eine|einen)\s+(?:ticket|issue|aufgabe|vorgang|beschreibung|status|titel)\s+"
    r"(?:erstellt|aktualisiert|geschlossen|geändert|bearbeitet|zugewiesen)|"
    r"delar\s+(?:sin\s+)?skärm(?:en)?|teilt\s+(?:(?:den|seinen|ihren)\s+)?bildschirm|lämnade\s+mötet|anslöt\s+till\s+mötet|"
    r"hat\s+die\s+besprechung\s+verlassen|ist\s+der\s+besprechung\s+beigetreten|räckte\s+upp\s+handen|"
    r"hat\s+die\s+hand\s+gehoben|a\s+quitté\s+la\s+réunion|a\s+rejoint\s+la\s+(?:réunion|conversation|discussion)|ha\s+lasciato\s+la\s+(?:riunione|chat)|si\s+è\s+unit[oa]\s+alla\s+(?:riunione|chat)|se\s+ha\s+unido\s+a\s+la\s+(?:reunión|llamada|conversación)|ha\s+salido\s+de\s+la\s+reunión|heeft\s+de\s+(?:vergadering|chat|groep)\s+verlaten|neemt\s+deel\s+aan\s+de\s+vergadering|dołączył(?:a|\(a\))?\s+do\s+(?:spotkania|czatu)|opuścił(?:a|\(a\))?\s+(?:spotkanie|czat)|(?:entrou|saiu)\s+(?:na|da)\s+reunião|partage\s+son\s+écran|"
    r"gillar\s+(?:ditt|din|dina)|gefällt\s+(?:dir|ihnen|dein|deine|ihr|ihre)|"
    r"hat\s+(?:(?:dir|ihnen|eine?n?)\s+)?(?:\w+\s+)?(?:datei|dokument|beitrag|foto|link|ordner)\s+geteilt|"
    r"added\s+you\s+to|removed\s+you\s+from|assigned\s+you|requested\s+your\s+review|"
    r"merged\s+(?:pull\s+request|merge\s+request|PR|commit)|pushed\s+to|opened\s+(?:issue|pull\s+request|PR|a\s+pull\s+request)|"
    r"paid\s+you|requested\s+\$|sent\s+you\s+\$|sent\s+you\s+(?:money|a\s+payment)|requested\s+(?:money|a\s+payment)\s+from\s+you|"
    r"hat\s+(?:dir|ihnen)\s+(?:(?:eine?n?|das|den|die)\s+)?\w+\s+freigegeben|"
    r"is\s+your\s+(?:driver|dasher|courier|shopper)|"
    r"closed\s+this|reopened\s+this|"
    # A quoted message: "Ylvi Brennecke commented: Great work!", "… svarade: ok".
    r"(?:commented|replied|said|asked|asks|answered|wrote|kommenterade|svarade|skrev|sa|frågade|"
    r"kommentierte|antwortete|schrieb|fragte|a\s+commenté|a\s+répondu)[ \t]*:|"
    r"commented|replied|kommenterade|svarade|kommentierte|antwortete|"
    # Employment changes: "Quirin Habermehl has resigned", "Ylvi Brennecke was let go".
    r"(?:has\s+)?resigned|was\s+(?:let\s+go|fired|laid\s+off|dismissed|terminated|promoted)|has\s+left\s+the\s+company|"
    r"has\s+been\s+(?:let\s+go|fired|laid\s+off|dismissed|terminated)|submitted\s+(?:a\s+|an\s+|her\s+|his\s+|their\s+)?resignation|"
    r"requested\s+(?:sick|parental|medical|maternity|paternity|bereavement)\s+leave|"
    r"(?:har\s+)?sagt\s+upp\s+sig|sade\s+upp\s+sig|blev\s+uppsagd|har\s+slutat|hat\s+gekündigt|"
    r"wurde\s+(?:entlassen|gekündigt|befördert)|a\s+démissionné|a\s+été\s+licencié(?:e)?|"
    # Social posts: "Quirin Habermehl on Instagram: \"…\"", "… på Facebook: \"…\"" (the quoted caption).
    r'(?:on|auf|på|sur|en)\s+(?:instagram|linkedin|facebook|x|twitter|threads|tiktok|bluesky|mastodon)\s*:(?=\s*["“„«])|'
    # Birthdays: "Quirin Habermehl fyller 40 idag", "Ylvi Brennecke turns 35 today".
    r"fyller\s+(?:\d{2,3}|år)|turns\s+\d{2,3}|wird\s+\d{2,3}|has\s+a\s+birthday|har\s+födelsedag|hat\s+geburtstag|"
    # Absence and presence: "Quirin Habermehl is on parental leave", "… är sjuk idag".
    r"is\s+(?:out\s+of\s+(?:the\s+)?office|ooo|away|off\s+today|(?:out|off|home)\s+sick|sick|ill|pregnant|expecting|"
    r"in\s+(?:the\s+)?hospital|recovering|on\s+(?:parental|sick|maternity|paternity|"
    r"annual|medical|bereavement)\s+leave|on\s+leave|on\s+vacation|on\s+holiday|working\s+(?:remotely|from\s+home)|"
    r"in\s+a\s+(?:meeting|call)|now\s+(?:online|offline|active|available))|was\s+last\s+seen|"
    r"är\s+(?:sjukskriven|hemma\s+sjuk|sjuk|ledig|föräldraledig|tjänstledig|borta|frånvarande|på\s+semester|vabbar|gravid|"
    r"på\s+sjukhus(?:et)?)|har\s+semester|vabbar|vab\s+(?:idag|i\s+dag|imorgon)|sjukskriven|föräldraledig|krankgeschrieben|"
    r"ist\s+(?:im\s+urlaub|krankgeschrieben|krank|abwesend|in\s+elternzeit|in\s+mutterschutz|schwanger|im\s+krankenhaus|"
    r"im\s+home\s*office)|"
    r"est\s+(?:en\s+congé|absente?|malade)|está\s+(?:de\s+vacaciones|enfermo|enferma|ausente)|"
    # Work-tracker and document activity feeds: "Quirin Habermehl changed the
    # status to Done", "Ylvi Brennecke created this page".
    r"changed\s+the\s+(?:status|priority|assignee|due\s+date|title|description|sprint|labels?|estimate)|"
    r"updated\s+the\s+(?:status|priority|description|title|due\s+date|page|document|issue|task|ticket)|"
    r"(?:re)?assigned\s+(?:this|the)\s+(?:issue|task|ticket|card|item)|moved\s+this\s+(?:from|to)|"
    r"created\s+(?:this|the|a|an)\s+(?:page|issue|task|ticket|card|document|doc|file|folder|board|event)|"
    r"edited\s+(?:this|the)\s+(?:page|document|doc|file)|edited\s+(?:\d+\s*[smhd]\b|\d+\s+\w+\s+ago|yesterday|just\s+now)|"
    r"signed\s+(?:the|this)\s+(?:document|agreement|contract|envelope)|completed\s+(?:the|this)\s+(?:form|task|survey|course)|"
    r"uploaded\s+(?:a|an|the|\d+)\s+(?:file|files|document|photo|photos|image|video)|"
    r"approved\s+(?:the|this|your)\s+(?:request|expense|leave|time\s+off|invoice|document)|"
    r"rejected\s+(?:the|this|your)\s+(?:request|expense|leave|invoice)|requested\s+(?:access|approval|a\s+review)|"
    r"added\s+(?:a|the)\s+(?:comment|attachment|label|subtask)|attached\s+(?:a|an|the|\d+)\s+\w+|"
    r"ändrade\s+status|skapade\s+(?:sidan|ärendet|uppgiften|dokumentet)|redigerade|laddade\s+upp|godkände|"
    r"hat\s+den\s+status\s+geändert|hat\s+(?:die\s+seite|das\s+dokument)\s+(?:erstellt|bearbeitet)|"
    r"started\s+following\s+you|liked\s+your|reagerade|kommenterade|nämnde\s+dig|"
    r"a\s+partagé|vous\s+a\s+invité|ha\s+compartido|te\s+ha\s+invitado)(?![\w]))"
)
# Earlier names in a reaction or viewer list that ends "and 2 others":
# "Ylvi Brennecke, Quirin Habermehl and 2 others viewed".
_LIST_BEFORE_OTHERS = re.compile(
    r"(?<![\w'’-])(" + _PARTICIPANT_NAME + r")(?=(?:,[ \t]+" + _PARTICIPANT_NAME + r")*,[ \t]+"
    + _PARTICIPANT_NAME + r"[ \t]+(?i:and|och|und|et|y)[ \t]+\d{1,4}[ \t]+(?i:others?|more|andra|weitere|autres|otros)(?![\w]))"
)
# A two- or three-word name directly before a one-to-one meeting word, as
# calendars title them: "Quirin Habermehl 1:1", "Ylvi Brennecke sync".
_NAME_BEFORE_MEETING = re.compile(
    r"(?<![\w'’-])(" + _PARTICIPANT_NAME + r")(?=(?:[ \t]+[A-Za-z]{1,2}\d{1,2})?[ \t]+(?i:1:1|1-1|1on1|sync|catch-?up|check-?in|coffee|fika|"
    r"intro|one-on-one|avstämning)(?=$|[\s.,;:!)\]|–—-]))"
)
# A name beside its own social handle or personal link, as profile pages title
# themselves: "Quirin Habermehl (@quirinh)", "Ylvi Brennecke - USER_1A2B3C.carrd.co".
_NAME_BESIDE_HANDLE = re.compile(
    r"(?<![\w'’-])(?P<name>" + _PARTICIPANT_NAME + r"|PERSON_[0-9A-F]{6,})"
    r"(?:(?P<gap>[ \t]*\(@)(?P<handle>[A-Za-z0-9_.]{2,30})(?=\))"
    r"|(?=[ \t]+[-–—|·•][ \t]+(?:https?://)?USER_[0-9A-F]{6,}))"
)
# A listed given name, optionally with a listed surname, before a meeting, report or
# life-event word, starting the title in any case: "Erik sync", "Anna 1:1", "erik birthday",
# "anna lindqvist sync", "Erik Termin", "Anna Möte", "Sarah Report", "Sofia Q3 review".
_GIVEN_NAME_BEFORE_MEETING = re.compile(
    r"(?:^|(?<=[\n|]))[ \t]*([A-ZÀ-ÖØ-Þa-zà-öø-ÿ][a-zà-öø-ÿ'’-]{1,40})(?:[ \t]+(?P<last>[A-ZÀ-ÖØ-Þa-zà-öø-ÿ][a-zà-öø-ÿ'’-]{1,40}))?"
    r"(?=(?:[ \t]+[A-Za-z]{1,2}\d{1,2})?[ \t]+(?i:1:1|1-1|1on1|sync|catch-?up|check-?in|coffee|fika|intro|one-on-one|avstämning|meeting|möte|"
    r"call|samtal|anruf|termin|besprechung|lunch|review|feedback|update|report|rapport|onboarding|interview|"
    r"frage|fråga|birthday|bday|wedding|farewell|payslip|cv|resume|contract|födelsedag|geburtstag|bröllop|hochzeit|"
    r"lönespec|avtackning)(?=[ \t]*(?:$|[\n|–—-])))"
)
# The meeting word first, then a listed given name ending the title: "Meeting Erik", "Termin Anna".
_MEETING_BEFORE_GIVEN_NAME = re.compile(
    r"(?:^|(?<=[\n|]))[ \t]*(?i:1:1|1-1|1on1|sync|catch-?up|check-?in|fika|meeting|möte|call|samtal|termin|"
    r"besprechung|lunch|review|feedback|update|report|rapport|onboarding|offboarding)[ \t]*[:–—-]?[ \t]+"
    r"([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,40})(?=[ \t]*(?:$|[\n|]|[–—-][ \t]))"
)
# A known given name starting a title or line before a speech verb (not mid-text, where
# "Anna said ok" may refer back to one of two Annas and stays readable):
# "Erik said it is fine", "anna wrote back", "Anna sagte ja", "Erik sa ok".
_GIVEN_NAME_SAID = re.compile(
    r"(?:^|(?<=[\n|]))[ \t]*(?!(?i:simon[ \t]+says))([A-ZÀ-ÖØ-Þa-zà-öø-ÿ][a-zà-öø-ÿ'’-]{1,40})"
    r"(?=[ \t]+(?:said|says|wrote|writes|asked|asks|replied|answered|thinks|mentioned|suggested|confirmed|"
    r"sagte|sagt|schrieb|schreibt|fragte|fragt|meinte|meint|antwortete|"
    r"sa|säger|skrev|frågade|undrar|svarade|tycker|tror|bekräftade)(?=[ \t:,]|$))"
)
# A known given name, optionally with a known surname, starting a title or line before
# a chat or social notice: "erik joined the call", "anna lindqvist sent you a message",
# "erik har skickat ett meddelande", "anna hat dich erwähnt".
_GIVEN_NAME_NOTICE = re.compile(
    r"(?:^|(?<=[\n|]))[ \t]*(?P<first>[A-ZÀ-ÖØ-Þa-zà-öø-ÿ][a-zà-öø-ÿ'’-]{1,40})(?:[ \t]+(?P<last>[A-ZÀ-ÖØ-Þa-zà-öø-ÿ][a-zà-öø-ÿ'’-]{1,40}))?"
    r"(?=[ \t]+(?:sent\s+you|mentioned\s+you|commented\s+on|liked\s+your|loved\s+your|reacted\s+to|"
    r"is\s+(?:now\s+)?(?:online|presenting|sharing)|joined\s+the|left\s+the|shared\s+(?:a|an|the|your)|"
    r"invited\s+you|added\s+you|tagged\s+you|followed\s+you|started\s+following|accepted\s+your|declined\s+your|"
    r"assigned\s+you|messaged\s+you|called\s+you|replied\s+to|"
    r"har\s+(?:skickat|nämnt\s+dig|delat|bjudit\s+in\s+dig|ringt|gillat|reagerat|svarat|lagt\s+till\s+dig)|"
    r"skickade\s+(?:dig|ett|en)|nämnde\s+dig|gick\s+med\s+i|lämnade\s+(?:chatten|gruppen|samtalet|mötet|kanalen)|"
    r"är\s+(?:nu\s+)?online|delade\s+(?:en|ett|din|ditt)|bjöd\s+in\s+dig|ringde(?=[ \t]*$)|gillade\s+(?:din|ditt|dina)|"
    r"reagerade\s+på|svarade\s+på|lade\s+till\s+dig|"
    r"hat\s+(?:dir|dich|Ihnen|Sie|eine|einen|ein|den|die|das|deine|deinen|dein|angerufen)|ist\s+(?:jetzt\s+)?online|"
    r"ist\s+(?:dem|der)\s+\w+\s+beigetreten|gefällt\s+(?:dein|deine|Ihr|Ihre))(?=[ \t]|$))"
)
# Two known given names joined in lowercase: "erik + anna sync", "anna & erik", "anna och erik".
_GIVEN_NAME_PAIR = re.compile(
    r"(?<![\w'’@./-])(?P<a>[a-zà-öø-ÿ][a-zà-öø-ÿ-]{1,40})"
    r"(?P<sep>[ \t]*[+/&][ \t]*|[ \t]+(?:x|and|och|und|og|y|et)[ \t]+)"
    r"(?P<b>[a-zà-öø-ÿ][a-zà-öø-ÿ-]{1,40})(?![\w'’@/-]|\.\w)"
)
# A known given name alone in brackets, after a closing dash, or as the first or last
# part of a file name: "Q3 plan (anna)", "Budget - erik", "erik_cv.pdf", "notes_anna.docx".
_PERSONAL_FILE_WORD = (
    r"(?:cv|resume|lebenslauf|notes|anteckningar|notizen|payslip|lönespec|contract|avtal|vertrag|review|feedback|"
    r"1on1|1-1|onboarding|timesheet|tidrapport|zeugnis|betyg|intyg|ansökan|bewerbung)"
)
_FILE_EXT = r"\.(?:pdf|docx?|xlsx?|pptx?|odt|ods|md|txt|csv|pages|numbers|key)(?![\w.])"
_GIVEN_NAME_TAG = re.compile(
    r"(?:(?<=[ \t][(\[])|(?<=^[(\[]))(?P<b>[a-zà-öø-ÿ][a-zà-öø-ÿ'’-]{1,40})(?=[)\]])"
    r"|(?<=[ \t][-–—][ \t])(?P<d>[a-zà-öø-ÿ][a-zà-öø-ÿ'’-]{1,40})(?=[ \t]*$)"
    r"|(?<![\w./-])(?P<f1>[a-zà-öø-ÿ]{2,40})(?=[_-](?i:" + _PERSONAL_FILE_WORD + r")(?:[_-][\w-]{1,40})?" + _FILE_EXT + r")"
    r"|(?<![\w./-])(?i:" + _PERSONAL_FILE_WORD + r")[_-](?P<f2>[a-zà-öø-ÿ]{2,40})(?=(?:[_-][\w-]{1,40})?" + _FILE_EXT + r")",
    re.MULTILINE,
)
# A lowercase possessive of a known given name before a noun: "erik's notes", "anna's birthday".
# A bare -s ("toms shoes") or apostrophe ("Mats' bil") is too often a word or brand.
_GIVEN_NAME_POSSESSIVE = re.compile(
    r"(?<![\w'’@./-])(?P<name>[a-zà-öø-ÿ][a-zà-öø-ÿ-]{1,40})(?P<mark>['’]s)"
    r"(?=[ \t]+[a-zà-öø-ÿ])"
)
# An agenda line: a time or time range, a name, then the call app in
# parentheses: "09:00 Ylvi Brennecke (Zoom)", "10:00–10:30 Quirin Habermehl (Teams)".
_AGENDA_CALL = re.compile(
    r"(?:^|(?<=\n))[ \t]*" + _TIME + r"(?:[ \t]*[-–—][ \t]*" + _TIME + r")?[ \t]+(" + _PARTICIPANT_NAME + r")"
    r"(?=[ \t]*\((?i:zoom|teams|microsoft\s+teams|google\s+meet|meet|webex|facetime|phone|call|slack\s+huddle|whereby)\))"
)
# Calendar notice subjects carry the organizer or responder at the end:
# "Invitation: Sync @ Wed 10am (Quirin Habermehl)", "Accepted: Roadmap
# review - Quirin Habermehl", "Avböjt: Planering (Ylvi Brennecke)".
_CALENDAR_NOTICE = re.compile(
    r"(?m)^[ \t]*(?i:invitation|updated\s+invitation(?:\s+with\s+note)?|accepted|declined|tentatively\s+accepted|"
    r"cancel+ed\s+event|inbjudan|uppdaterad\s+inbjudan|accepterat|avböjt|preliminärt\s+accepterat|einladung|"
    r"aktualisierte\s+einladung|angenommen|abgelehnt|mit\s+vorbehalt\s+angenommen|invitation\s+mise\s+à\s+jour|"
    r"accepté|refusé|invitación|aceptado|rechazado|zugesagt|abgesagt|mit\s+vorbehalt\s+zugesagt|tackat\s+ja|tackat\s+nej)[ \t]*:[^\n]*?(?:\((" + _PARTICIPANT_NAME + r")\)|[ \t][-–—][ \t]("
    + _PARTICIPANT_NAME + r"))[ \t]*$"
)
# Meeting rooms and places in calendar subjects ("Raum Berlin", "Lilla
# Rummet", "Sala Madrid") are not people.
_ROOM_WORDS = frozenset(
    "room rooms raum räume zimmer saal rum rummet rummen sal salen lilla stora hus huset våning plan "
    "salle sala salon building floor hall hallen kontor kontoret office lounge kitchen köket kök".split()
)
# Mail header lines name the sender and recipients at the start of a line:
# "From: Quirin Habermehl", "Till: Ylvi Brennecke <ylvi@…>", "Von: …".
_MAIL_HEADER_NAME = re.compile(
    r"(?im)^([ \t]*(?:from|to|cc|bcc|reply-to|sender|från|till|kopia|avsändare|mottagare|von|an|absender|"
    r"empfänger|de|à|para|da|a|fra|til)[ \t]*:[ \t]*)([^\n]+)$"
)
_MAIL_HEADER_ENTRY = re.compile(
    r"(?:^|(?<=;))([ \t]*)(" + _PARTICIPANT_NAME + r")(?=[ \t]*(?:<[^<>\n]*>)?[ \t]*(?:;|$|\())"
)
# Departments that send mail ("De: Recursos Humanos", "From: Human Resources").
_DEPARTMENT_WORDS = frozenset(
    "human resources recursos humanos ressources humaines personalabteilung personal finance finances finanzas "
    "finanzen accounting contabilidad comptabilité buchhaltung payroll nómina lohnbuchhaltung sales ventas ventes "
    "vertrieb support soporte service servicio kundenservice kundtjänst customer cliente clientes clients "
    "marketing legal jurídico juridique recht ekonomi it helpdesk administration administración".split()
)
# Teams and Outlook list external participants surname first with a tag:
# "Habermehl, Quirin (External)", "Brennecke, Ylvi (EXT)".
_SURNAME_FIRST_TAGGED = re.compile(
    r"(?<![\w'’,-])([A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40},[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][a-zà-öø-ÿā-ɏ'’-]{1,40})"
    r"(?=[ \t]*\((?i:ext|external|extern|externe?|guest|gast|gäst|invité|invitado|ospite|vendor|contractor|"
    r"consultant|konsult)\))"
)
_MEETING_TOPIC_WORDS = frozenset(
    "team design engineering product sales marketing finance legal support ops platform data security growth "
    "weekly daily monthly quarterly planning sprint release roadmap project program leadership board all hands "
    "standup review budget hiring onboarding customer partner vendor guild chapter squad tribe crew council committee "
    "town hall kickoff demo retro retrospective workshop training webinar session meeting call office hours "
    "interview offsite social party celebration lunch fika breakfast dinner "
    "forum group working frontend backend mobile web infra devops qa ux ui research analytics ai ml api client".split()
)
# A mail thread's sender list with the reader as "me" and a message count:
# "me, Quirin 3", "Ylvi Brennecke, me (4)", "Quirin Habermehl, Ylvi .. me 7".
_READER_WORDS = frozenset("me jag ich moi yo mig eu io".split())
_SENDER_ITEM = r"(?:[A-ZÅÄÖ][\w'’-]{1,30}(?:[ \t][A-ZÅÄÖ][\w'’-]{1,30}){0,2}|me|jag|ich|moi|yo|mig|eu|io)"
_SENDER_LIST = re.compile(
    r"(?:^|(?<=\n))[ \t]*(" + _SENDER_ITEM + r"(?:(?:,|[ \t]\.\.)[ \t]+" + _SENDER_ITEM + r")+)"
    r"[ \t]+\(?\d{1,3}\)?[ \t]*(?=$|\n)"
)
_SLASH_SIGNOFF_WORDS = frozenset(
    "thanks thx ty cheers regards best br mvh tack hälsningar hälsning danke gruß grüße merci cordialement "
    "gracias saludos obrigado grazie".split()
)
_SLASH_SIGNATURE = re.compile(
    r"(?<![\w/])/[ \t]+([A-ZÅÄÖ][a-zåäö]{2,40})(?=\s*(?:$|[\n.,;]))"
)
_GREETING_NAME_CUE = re.compile(
    # Welcomes, condolences and personal messages to one person, written as a sentence
    # rather than a title-case heading: "Welcome to the team, Quirin!", "Beklagar sorgen Ylvi",
    # "Miss you Quirin", "Godnatt Ylvi" (not "Welcome Back Offer", "Good Night Moon").
    r"(?:(?<![\w-])(?:[Ww]elcome[ \t]+(?:to[ \t]+the[ \t]+team|aboard|back)|[Vv]älkommen[ \t]+(?:till[ \t]+teamet|tillbaka)|"
    r"[Ww]illkommen[ \t]+im[ \t]+[Tt]eam|[Ss]orry[ \t]+for[ \t]+your[ \t]+loss|[Bb]eklagar[ \t]+sorgen|"
    r"(?:I[ \t]+)?(?:[Mm]iss|[Ll]ove)[ \t]+you|[Ss]aknar[ \t]+dig|[Ää]lskar[ \t]+dig|[Gg]ood[ \t]?night|[Gg]odnatt|"
    r"[Gg]ute[ \t]+[Nn]acht|[Ss]weet[ \t]+dreams|[Ss]ov[ \t]+gott|[Hh]erzlichen[ \t]+[Gg]lückwunsch)"
    r"|(?i:(?<!\w)(?:happy\s+birthday|grattis(?:\s+på\s+födelsedagen)?|congrats|congratulations|"
    r"alles\s+gute(?:\s+zum\s+geburtstag)?|joyeux\s+anniversaire|feliz\s+cumpleaños|"
    r"get\s+well(?:\s+soon)?|krya\s+på\s+dig|gute\s+besserung|bon\s+rétablissement|que\s+te\s+mejores|"
    r"(?:my\s+|our\s+|sincere\s+|deepest\s+)?condolences(?:\s+to)?|kondoleanser(?:\s+till)?|beileid(?:\s+an)?|"
    r"farewell|good\s+luck|lycka\s+till|viel\s+glück|bonne\s+chance|herzlichen\s+glückwunsch|"
    r"välkommen|willkommen|hej|hejsan|hello|hi|hey|dear|welcome|ciao|salve|cześć|witaj|olá|ola|oi|hoi|goedemorgen|buongiorno|bom\s+dia|kära|käre|hallå|tjena|hei|hallo|liebe|lieber|bonjour|cher|chère|hola|querido|querida|estimado|estimada|beste)))"
    r"[ \t]*[,!]?\s+@?(?:(?:Herr|Frau|Fru|Mr|Mrs|Ms|Dr|Prof|Monsieur|Madame|Señor|Señora)\.?[ \t]+)?"
    r"([A-ZÅÄÖ][a-zåäö]{2,40}(?:(?:[ \t]+(?:van|von|de|del|der|den|da|du|di|la|le|ter|ten|af|av|zu)){0,3}"
    r"[ \t]+[A-ZÅÄÖ][a-zåäö]{2,40}(?=[ \t]*(?:[!,.?:;]|$|to\s+the\b|till\s+)))?)(?=[\s!,.?:;]|$)"
)
def _listed_given_name(word: str) -> bool:
    """A listed given name ("Get Well Soon Erik") is a person even in a title-cased wish."""
    try:
        from server.contextual_redaction import FIRST_NAMES, STOPWORDS
    except Exception:
        return False
    folded = word.casefold()
    return folded in FIRST_NAMES and folded not in STOPWORDS


def _unambiguous_given_name(word: str) -> bool:
    """A listed given name that is not also a common word ("Hope", "Mark", "Bill", "Ruby")."""
    try:
        from server.contextual_redaction import AMBIGUOUS_NAMES, COMMON_TITLE_WORDS
    except Exception:
        return False
    folded = word.casefold()
    return _listed_given_name(word) and folded not in AMBIGUOUS_NAMES and folded not in COMMON_TITLE_WORDS


def _possessive_brand(word: str) -> bool:
    try:
        from server.contextual_redaction import _POSSESSIVE_BRANDS
    except Exception:
        return False
    return word.casefold() in _POSSESSIVE_BRANDS


def _listed_surname(word: str) -> bool:
    try:
        from server.contextual_redaction import SURNAMES, STOPWORDS
    except Exception:
        return False
    folded = word.casefold()
    return folded in SURNAMES and folded not in STOPWORDS


_GREETING_TITLES = frozenset(
    "herr frau fru fröken mr mrs ms miss dr prof monsieur madame mademoiselle señor señora signor signora".split()
)
# Two people greeted together: "Hi Quirin and Ylvi,", "Hej Ylvi och Quirin!".
_GREETING_PAIR_CUE = re.compile(
    r"(?i:(?<!\w)(?:hej|hejsan|hello|hi|hey|dear|kära|hallå|tjena|hei|hallo|liebe|bonjour|hola|thanks|tack|danke))"
    r"[ \t]*,?[ \t]+([A-ZÅÄÖ][a-zåäö]{2,40})[ \t]+(?i:and|och|und|og|et|y|&)[ \t]+([A-ZÅÄÖ][a-zåäö]{2,40})(?=[ \t]*(?:[!,.?:;]|$))"
)
# Thanks, congratulations and time-of-day greetings before a full name:
# "Thanks Quirin Habermehl!", "Tack Ylvi Brennecke för hjälpen".
_THANKS_FULL_NAME_CUE = re.compile(
    r"(?i:(?<!\w)(?:thanks|thank\s+you|many\s+thanks|tack(?:\s+så\s+mycket|\s+för\s+senast|\s+för\s+idag)?|"
    r"danke(?:\s+schön|\s+für\s+heute)?|vielen\s+dank|merci|"
    r"gracias|grazie|good\s+(?:morning|afternoon|evening)|god\s+(?:morgon|kväll|eftermiddag)|guten\s+(?:morgen|tag|abend)|"
    r"congrats|congratulations|grattis|glückwunsch)(?:[ \t]+(?:to|till|an))?)"
    r"[ \t]*[,!]?[ \t]+([A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,40}"
    # A surname particle may sit between: "Thanks Quirin van Habermehl!".
    r"(?:[ \t]+(?:van|von|de|del|der|den|da|du|di|la|le|ter|ten|af|av|zu)){0,3}[ \t]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{1,40})"
    r"(?=[ \t]*(?:[!,.?:;]|$|(?i:for|för|für|on|på|zu)\b))"
)
# A single first name with an absence or health reason: "Ylvi (sick)",
# "Sick leave: Ylvi", "Quirin är sjukskriven", "Ylvi ist krankgeschrieben".
_HEALTH_WORDS = (
    r"sick|ill|sjuk|sjukskriven|krank|krankgeschrieben|malade|enfermo|enferma|vab|föräldraledig|"
    r"(?:parental|sick|maternity|paternity|medical)\s+leave|elternzeit|mutterschutz"
)
_CHILD_APPOINTMENTS = (
    r"utvecklingssamtal|bvc|tandläkare|tandläkartid|vaccination|vaccin|läkartid|läkarbesök|elevhälsa|"
    r"elevhälsomöte|iep[ \t]+meeting|parent-teacher[ \t]+(?:conference|meeting)|kinderarzt|zahnarzt|u-untersuchung"
)
# Adult care appointments take a separator or "with": "Dentist - Quirin", "Therapy with Ylvi".
_ADULT_APPOINTMENTS = (
    r"dentist|psykolog|psychologist|psychologe|psykiater|psychiatrist|therapy|therapist|terapi|terapeut|"
    r"psychotherapie|physio(?:therapy)?|fysioterapeut|fysio|sjukgymnast|logoped|kurator|counsell?ing|"
    r"läkare|doctor|doctor['’]s[ \t]+appointment|hausarzt|arzttermin|chiropractor|kiropraktor|naprapat|"
    r"barnmorska|midwife|hebamme|föräldramöte"
)
# A child's single first name in pickups, drop-offs and child appointments:
# "Hämta Ylvi på förskolan", "Pickup Ylvi from school", "BVC - Ylvi",
# "Utvecklingssamtal Ylvi", "Tandläkare Ylvi".
_CHILD_CARE_NAME = re.compile(
    r"(?:^|(?<=[\n|]))[ \t]*(?:(?i:hämta|lämna|pick[ \t-]?up|drop[ \t-]?off|abholen)[ \t]+"
    r"(?P<name>[A-ZÅÄÖ][a-zåäöéü]{2,30})(?=[ \t]+(?i:från|på|vid|kl\.?|from|at|von|aus|um|to|till|"
    r"förskola[n]?|skola[n]?|fritids|dagis|kita|kindergarten)\b|[ \t]*$)"
    r"|(?:(?i:" + _CHILD_APPOINTMENTS + r")[ \t]*[-–—:]?[ \t]+"
    r"|(?i:" + _ADULT_APPOINTMENTS + r")(?:[ \t]*[-–—:][ \t]*|[ \t]+(?i:with|med|mit|för|for|für)[ \t]+))(?P<name2>[A-ZÅÄÖ][a-zåäöéü]{2,30})(?=[ \t]*(?:$|[-–—|(,]|\d)))"
    # The name first: "Ylvi - Tandläkare", "Quirin: dentist 14:00".
    r"|(?:^|(?<=[\n|]))[ \t]*(?P<name3>[A-ZÅÄÖ][a-zåäöéü]{2,30})[ \t]*[-–—:][ \t]*"
    r"(?i:" + _CHILD_APPOINTMENTS + r"|" + _ADULT_APPOINTMENTS + r")"
    r"(?=[ \t]*(?:$|[-–—|(,]|\d))"
    # A plain status line: "Emil sjuk", "Emil hemma sjuk idag".
    r"|(?:^|(?<=[\n|]))[ \t]*(?P<name4>[A-ZÅÄÖ][a-zåäöéü]{2,30})[ \t]+(?i:(?:hemma[ \t]+)?sjuk|home[ \t]+sick|krank)"
    r"(?:[ \t]+(?i:idag|today|heute|i[ \t]+dag))?[ \t]*$"
)
# A colleague's single first name in a hiring or HR conversation:
# "Interview with Ylvi", "Exit interview Quirin", "Lönesamtal Ylvi", "1:1 Ylvi".
_HR_SINGLE_NAME = re.compile(
    r"(?:^|(?<=[\n|]))[ \t]*(?:"
    # A preposition or a separator marks the name.
    r"(?i:interview[ \t]+with|intervju[ \t]+med|vorstellungsgespräch[ \t]+mit|reference[ \t]+call[ \t]+for|"
    r"referenssamtal[ \t]+(?:för|med)|feedback[ \t]+for|feedback[ \t]+till|"
    # Contact details for one person: "Adress till Ylvi", "Phone number for Quirin".
    r"(?:home[ \t]+)?address[ \t]+for|adress[ \t]+till|adresse[ \t]+von|phone[ \t]+number[ \t]+for|"
    r"telefonnummer[ \t]+till|telefonnummer[ \t]+von|e-?mail[ \t]+(?:address[ \t]+)?for|mejl[ \t]+till)[ \t]+"
    r"|(?i:phone[ \t]+screen|candidate|kandidat|reference[ \t]+call|onboarding|offboarding|exit[ \t]+interview|"
    r"performance[ \t]+review)[ \t]*[-–—:][ \t]*"
    # Swedish talks and 1:1s take the name directly.
    r"|(?i:avgångssamtal|lönesamtal|medarbetarsamtal|1:1|1-1|one-on-one)[ \t]*[-–—:]?[ \t]+)"
    r"(?P<name>[A-ZÅÄÖ][a-zåäöéü]{2,30})(?=[ \t]*(?:$|[\n|(,]|[-–—][ \t]))"
)
# A full name beside an address that is already a token: "Ylvi Brennecke,
# ADDRESS_1A2B3C", "Quirin Habermehl - ADDRESS_…".
_NAME_BY_ADDRESS = re.compile(
    r"(?<![\w'’@-])(?P<name>[A-ZÅÄÖ][a-zåäöéü'’-]{1,30}(?:[ \t][A-ZÅÄÖ][a-zåäöéü'’-]{1,30}){1,2})"
    r"(?=[ \t]*(?:,|[-–—|])[ \t]*(?:ADDRESS|PHONE|EMAIL|PERSONNUMMER|SENSITIVE_NUMBER|ID)_[0-9A-F]{6,}"
    # Birth dates and ages describe one person: "Quirin Habermehl (born 1988)",
    # "Ylvi Brennecke f. 1990", "Quirin Habermehl geb. 12.03.1985", "Ylvi Brennecke, 34 år".
    r"|[ \t]*,?[ \t]*\(?(?i:born|b\.|f\.|född|geb\.|geboren|né|née)[ \t]+(?:(?:\d{1,2}[./][ \t]?\d{1,2}[./][ \t]?)?(?:19|20)\d{2}|(?:SENSITIVE_NUMBER|DATE)_[0-9A-F]{6,})"
    r"|[ \t]*,[ \t]*\d{1,2}[ \t]*(?i:år|years?(?:[ \t]+old)?|y/o|jahre)(?![\w]))"
)
# A surname-first name before a birth date: "Habermehl, Quirin (geb. 12.03.1985)",
# "Brennecke, Ylvi född 1990". Tokenised in first-last order so both forms agree.
_SURNAME_FIRST_BY_BIRTH = re.compile(
    r"(?<![\w'’@-])(?P<last>[A-ZÅÄÖ][a-zåäöéü'’-]{1,30}),[ \t]+(?P<first>[A-ZÅÄÖ][a-zåäöéü'’-]{1,30})"
    r"(?=[ \t]*,?[ \t]*\(?(?i:born|b\.|f\.|född|geb\.|geboren|né|née)[ \t]+"
    r"(?:(?:\d{1,2}[./][ \t]?\d{1,2}[./][ \t]?)?(?:19|20)\d{2}|(?:SENSITIVE_NUMBER|DATE)_[0-9A-F]{6,}))"
)
_HR_SINGLE_NON_NAMES = frozenset(
    "questions question checklist experience day week status process agenda notes note template templates "
    "guide feedback form forms plan plans portal pipeline tracker summary overview prep preparation tips "
    "best practices training schedule round rounds stage stages call calls review reviews delivery billing "
    "shipping invoices invoicing returns return pickup mail correspondence payment payments leverans faktura "
    "fakturering lieferung rechnung".split()
)
_CHILD_CARE_NON_NAMES = frozenset(
    "exercises exercise horses dogs animals pets tips booking bookings session sessions online prices price cost costs "
    "near nearby services service clinic clinics insurance near me exercises appointment appointments results "
    "paket posten bilen nycklar mat maten barnen kids children package packages groceries order ordern "
    "dry cleaning tvätten medicin mall template mallen info stockholm göteborg malmö schedule schema calendar "
    "kalender program appointments appointment booking bokning bokningar".split()
)
# Dating apps reveal a person's sex life: a profile header "Ylvi, 29 - Tinder",
# "Quirin Brennecke - Grindr", a match "You matched with Ylvi!", a like
# "Ylvi sent you a like", or a date "Date with Quirin", "Dejt med Ylvi".
_DATING_NAME = (r"[A-ZÅÄÖ][a-zåäöéü]{2,30}(?:[ \t][A-ZÅÄÖ][a-zåäöéü]{2,30})?")
_DATING_CUE = re.compile(
    r"(?<![\w'’@-])(?P<name>" + _DATING_NAME + r")(?:,[ \t]*\d{2})?[ \t]*[-–—|·][ \t]*"
    r"(?i:tinder|hinge|bumble|grindr|happn|badoo|okcupid|feeld|raya|match\.com)(?![\w])"
    r"|(?i:(?<![\w])(?:you[ \t]+matched[ \t]+with|matched[ \t]+with|new[ \t]+match:?|ny[ \t]+match:?|"
    r"(?<!due[ \t])(?<!end[ \t])(?<!start[ \t])(?<!close[ \t])(?<!target[ \t])(?<!release[ \t])(?<!expiry[ \t])(?<!payment[ \t])date[ \t]+with|dejt[ \t]+med|dejta)[ \t]+)(?P<name2>" + _DATING_NAME + r")(?=[ \t]*(?:$|[!.,|(\-–—]))"
    r"|(?<![\w'’@-])(?P<name3>" + _DATING_NAME + r")(?=[ \t]+(?i:sent[ \t]+you[ \t]+a[ \t]+(?:like|super[ \t]*like|rose)|"
    r"(?:super[ \t]*)?liked[ \t]+you|gillar[ \t]+dig|vill[ \t]+matcha))"
    # The app first: "Bumble - Quirin Habermehl"; a named date: "Dinner date - Ylvi Brennecke".
    r"|(?:^|(?<=[\n|]))[ \t]*(?i:(?:tinder|hinge|bumble|grindr|happn|badoo|okcupid|feeld|raya|match\.com)[ \t]*[-–—|:]|"
    r"(?:dinner|lunch|coffee|blind)[ \t]+date[ \t]*[-–—:])[ \t]*"
    r"(?P<name4>" + _DATING_NAME + r")(?=[ \t]*(?:$|[\n|(]))"
)
# Shared locations place one person: "Ylvi is at Home", "Quirin arrived at
# Work", "Find My - Ylvi", "Life360 - Quirin", "Ylvi is 2 km away".
_LOCATION_CUE = re.compile(
    r"(?<![\w'’@-])(?P<name>" + _DATING_NAME + r")(?=[ \t]+(?:"
    r"(?i:arrived)[ \t]+at[ \t]+[A-ZÅÄÖ]|"
    r"(?i:is|arrived)[ \t]+at[ \t]+(?i:home|work|school|the[ \t]+office|the[ \t]+gym|gym|the[ \t]+hospital|hospital)(?![\w])|"
    r"(?i:left|has[ \t]+left)[ \t]+(?i:home|work|school|the[ \t]+office)(?![\w])|"
    r"(?i:is[ \t]+)?\d+(?:[.,]\d+)?[ \t]*(?i:km|mi|m|miles)[ \t]+(?i:away|bort)|"
    r"(?i:checked[ \t]+in[ \t]+at|last[ \t]+seen[ \t]+near|is[ \t]+near|är[ \t]+hemma|är[ \t]+på[ \t]+(?:jobbet|skolan|förskolan)|"
    r"har[ \t]+(?:lämnat|kommit[ \t]+till|kommit[ \t]+hem)|kom[ \t]+fram[ \t]+till|ist[ \t]+(?:zu[ \t]+hause|angekommen))))"
    r"|(?:^|(?<=[\n|]))[ \t]*(?:Find[ \t]+My|Hitta|Life360|Location[ \t]+sharing|Platsdelning)[ \t]*[-–—|:][ \t]*"
    r"(?P<name2>" + _DATING_NAME + r")(?=[ \t]*(?:$|[\n|(]))"
)
_LOCATION_NON_NAMES = frozenset(
    "devices device people items family locator friends me settings map maps help support login "
    "release build deploy server version".split()
)
_DATING_NON_NAMES = frozenset(
    "dating app apps destiny night nights ideas idea friends tinder hinge bumble grindr happn badoo okcupid feeld "
    "raya match group premium gold platinum plus login sign profile settings safety help center blog stories "
    "spark sparks pattern patterns regex regexp rule rules exact filter filters query criteria condition conditions "
    "record records entry entries result results keyword keywords expression string value values row rows partial "
    "fuzzy wildcard selector restaurant restaurants bar bars cafe café venue venues outfit outfits tips questions spots "
    "plan plans reservation reservations booking".split()
)
_HEALTH_NON_NAMES = frozenset(
    "policy policies guidelines guide rules overview info information form forms template templates request requests "
    "application applications process procedure calculator rights benefits pay payment compensation days hours "
    "balance tracker report reports statistics stats faq help portal today tomorrow week month year "
    "monday tuesday wednesday thursday friday saturday sunday försäkringskassan ersättning regler blankett ansökan "
    "intyg anmälan antrag formular regeln richtlinie richtlinien heute morgen idag imorgon vecka måndag tisdag "
    "onsdag torsdag fredag lördag söndag python java node linux windows chrome docker yesterday tonight "
    "child kid kids baby mom mum dad mother father parent partner wife husband son daughter dog cat pet family "
    "user customer client employee member someone somebody nobody patient grandma grandpa "
    "event events webhook webhooks trigger triggers alarm alarms alert alerts hook hooks callback callbacks handler "
    "handlers job jobs cron timer timers interrupt signal rule rules notification notifications action actions "
    "listener listeners function lambda task tasks worker workers pipeline build deploy".split()
)
_SINGLE_HEALTH_NAME = re.compile(
    r"(?<![\w'’@-])(?P<name>[A-ZÅÄÖ][a-zåäöéü]{2,30})(?=[ \t]*\((?i:" + _HEALTH_WORDS + r")\)"
    # Pronouns mark a person: "Ylvi (she/her)", "Quirin (han/honom)".
    r"|[ \t]*\((?i:she/her(?:/hers)?|he/him(?:/his)?|they/them(?:/theirs)?|she/they|he/they|hon/henne|han/honom|"
    r"hen/henom|sie/ihr|er/ihm)\)"
    r"|[ \t]+(?i:is[ \t]+(?:out|off|home)[ \t]+sick|is[ \t]+(?:sick|ill|pregnant)|is[ \t]+on[ \t]+(?:parental|sick|maternity|paternity|medical)[ \t]+leave|"
    r"är[ \t]+(?:sjukskriven|sjuk|hemma[ \t]+sjuk|gravid|föräldraledig)|vabbar|"
    r"ist[ \t]+(?:krankgeschrieben|krank|schwanger|in[ \t]+elternzeit)|"
    # Hospital stays, illness, dismissal and death of one person: "Quirin passed away",
    # "Ylvi är på sjukhuset", "Quirin got fired", "Ylvi hat Krebs".
    r"is[ \t]+(?:in|at)[ \t]+(?:the[ \t]+)?hospital|är[ \t]+på[ \t]+sjukhus(?:et)?|ist[ \t]+im[ \t]+krankenhaus|"
    r"has[ \t]+cancer|har[ \t]+(?:fått[ \t]+)?cancer|hat[ \t]+krebs|"
    r"(?:got|was|has[ \t]+been)[ \t]+(?:fired|let[ \t]+go|laid[ \t]+off)|blev[ \t]+uppsagd|har[ \t]+blivit[ \t]+uppsagd|"
    r"wurde[ \t]+(?:gekündigt|entlassen)|passed[ \t]+away|has[ \t]+died|died[ \t]+(?:today|yesterday|last)|"
    r"(?:har[ \t]+)?gått[ \t]+bort|gick[ \t]+bort|ist[ \t]+(?:verstorben|gestorben))(?![\w]))"
    r"|(?:^|(?<=[\n|]))[ \t]*(?i:sick[ \t]+leave|sjukskriven|sjukskrivning|sjukanmälan|krankmeldung|krankschreibung|vab|"
    r"(?:parental|maternity|paternity)[ \t]+leave|föräldraledig)[ \t]*[-–—:][ \t]*(?P<name2>[A-ZÅÄÖ][a-zåäöéü]{2,30})(?=[ \t]*(?:$|[\n|,(]))"
)
_TITLE_WISH = re.compile(r"[ \t]*(?:Happy[ \t]+Birthday|Get[ \t]+Well(?:[ \t]+Soon)?|Farewell|Good[ \t]+Luck)\b")
_GENERIC_GREETING = frozenset(
    "mom mum dad mama mamma papa pappa mommy mummy daddy opa oma omi opi mutti vati grandma grandpa granny grandad granddad nana nan uncle aunt auntie onkel tante mormor morfar farmor farfar moster faster morbror farbror mate mates pal pals dude bro diary sir sirs madam madame sweetheart hun colleague colleagues babe baby honey sweetie darling älskling schatz too forever moon aboard "
    "alla all back zuhause daheim hemma hem home bei beim im zum zur auf everyone everybody team world there kollegor vänner tillbaka welt mundo monde världen verden wereld google siri alexa cortana jude folks guys kollegen kolleginnen leute freunde amigos amigas todos todas tous collègues alle iedereen allemaal zusammen grüße grüsse gruß gruss kundtjänst kundservice kundendienst kundenservice kundsupport helpdesk servicedesk bye goodbye tschüss tschüs please come "
    # Birthday and congratulation wishes also go to parties, countries and teams.
    "party parties celebration cake sverige sweden norge norway danmark denmark suomi finland deutschland "
    "germany france españa spain winners winner graduates class song songs card cards gift gifts wishes video "
    "playlist message messages banner "
    # Get-well, farewell and good-luck wishes name events and things too.
    "tour speech drinks lunch dinner fika email letter flowers note notes everyone wishes tomorrow today "
    "with on in morgen heute imorgon idag demain mañana".split()
)
# A high-precision social-activity cue: an unknown first name followed by an
# observed social verb should not be stored/shown in clear text. Do not infer
# arbitrary capitalized words as people without this grammatical context.
_SOCIAL_ACTIVITY = re.compile(
    r"(?<!\w)([A-ZÅÄÖ][a-zåäö]{2,40})"
    r"(?=\s+(?i:kommenterade|gillade|delade(?!\s+av\b)|reagerade|svarade|"
    r"skrev|commented|liked|shared(?!\s+(?:by|via)\b)|replied|har\s+lagt\s+till|"
    r"är\s+frånvarande|is\s+absent|is\s+away)\b)"
)
# Bots and integrations comment and reply too ("Dependabot commented",
# "GitHub Actions commented"): they are not people.
_ACTIVITY_NON_PERSONS = frozenset(
    "actions bot dependabot renovate copilot codecov sonarcloud sonarqube vercel netlify jenkins "
    "slackbot zapier sentry snyk coderabbit automation workflow system admin integration "
    "desk helpdesk support service services server servers pipeline queue channel room office "
    "product launch project app company blog website site podcast newsletter brand store shop".split()
)
# Imperative requests name the addressee but are not a generic invitation
# to classify every capitalized UI noun as a person's name.
_DIRECT_ADDRESS = re.compile(
    r"(?i:(?<!\w)(?:hälsa|hälsa\s+på|greet|say\s+hello\s+to))"
    r"\s+([A-ZÅÄÖ][a-zåäö]{2,40})\b"
)


@functools.lru_cache(maxsize=16)
def _casefolded(words: frozenset[str]) -> frozenset[str]:
    """Callers pass the same few word-list unions; fold each once."""
    return frozenset(str(word).casefold() for word in words)


def redact_explicit_person_cues(
    value: str,
    *,
    person_token: Callable[[str], str],
    blocked_names: Collection[str] = (),
) -> str:
    """Tokenize a name after explicit introductions/closing signatures.

    Generic greetings or known non-person UI vocabulary are left intact.
    Other title text is preserved. Processing is bounded by the input length,
    and already-tokenized names cannot be matched as ordinary first names.
    """
    text = str(value or "")
    # Built on first match only: most texts have no cue at all.
    cache: list[frozenset[str]] = []

    def blocked() -> frozenset[str]:
        if not cache:
            cache.append(_casefolded(blocked_names) if isinstance(blocked_names, frozenset)
                         else frozenset(str(word).casefold() for word in blocked_names))
        return cache[0]

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        words = name.split()
        if words[0].casefold() in blocked():
            return match.group(0)
        if len(words) > 1 and words[-1].casefold() in blocked():  # "Regards, Anna Sales"
            first = words[0]
            return match.group(0)[:-len(name)] + person_token(first) + name[len(first):]
        return match.group(0)[:-len(name)] + person_token(name)

    # "Hälsningar, Ekonomiavdelningen", "Grüße, Vertriebsabteilung": a
    # department signs, not a person.
    # "Thanks, Mom", "Tack, Alla", "Thank you, Next": family words and groups sign, not a person.
    text = _SELF_NAME_CUE.sub(
        lambda match: match.group(0) if _UNIT_NAME_RE.search(match.group(1))
        or match.group(1).split()[0].casefold() in _GENERIC_GREETING
        or match.group(1).split()[0].casefold() in _SIGNOFF_GROUP_WORDS else replace(match), text)
    def warm_signoff(match: re.Match[str]) -> str:
        name = match.group(2)
        first = name.split()[0]
        if (_UNIT_NAME_RE.search(name) or first.casefold() in _GENERIC_GREETING
                or first.casefold() in _SIGNOFF_GROUP_WORDS or first.casefold() in blocked()):
            return match.group(0)
        # Only a listed name counts: "Love, Actually", "See you, Space Cowboy" are not writers.
        if not (_listed_given_name(first) or (len(name.split()) > 1 and _listed_surname(name.split()[-1]))):
            return match.group(0)
        if len(name.split()) > 1 and name.split()[-1].casefold() in blocked():
            return match.group(0)[:-len(name)] + person_token(first) + name[len(first):]
        return match.group(0)[:-len(name)] + person_token(name)
    text = _WARM_SIGNOFF_CUE.sub(warm_signoff, text)
    def typing(match: re.Match[str]) -> str:
        out = match.group(0)
        for key in (2, 1):  # right to left keeps earlier offsets valid
            name = match.group(key)
            if name and _listed_given_name(name) and name.casefold() not in blocked():
                start = match.start(key) - match.start()
                out = out[:start] + person_token(name) + out[start + len(name):]
        return out
    text = _TYPING_INDICATOR.sub(typing, text)
    def sender_list(match: re.Match[str]) -> str:
        items = re.split(r"(,[ \t]+|[ \t]\.\.[ \t]+)", match.group(1))
        names = items[0::2]
        if not any(n in _READER_WORDS for n in names):
            return match.group(0)
        def done(n: str) -> bool:  # already a privacy token: "PERSON_F888713B30"
            return re.fullmatch(r"[A-Z][A-Z_]*_[0-9A-F]{6,}", n) is not None
        others = [n for n in names if n not in _READER_WORDS and not done(n)]
        if not others:
            return match.group(0)
        if any(w.casefold() in blocked() or w.casefold() in _MEETING_TOPIC_WORDS
                             or w.casefold() in _SYSTEM_SPEAKERS for n in others for w in n.split()):
            return match.group(0)
        if any(_UNIT_NAME_RE.search(n) for n in others):
            return match.group(0)
        items[0::2] = [n if n in _READER_WORDS or done(n) else person_token(n) for n in names]
        start = match.start(1) - match.start()
        return match.group(0)[:start] + "".join(items) + match.group(0)[match.end(1) - match.start():]
    text = _SENDER_LIST.sub(sender_list, text)
    def slash_signature(match: re.Match[str]) -> str:
        # "Frontend / Backend", "Sales / Design": a pair of topics, not a
        # sign-off like "Thanks / Quirin".
        name = match.group(1)
        before = re.search(r"([A-Za-zÅÄÖåäöÜüß]+)[ \t]*$", text[:match.start()])
        if name.casefold() in blocked() or name.casefold() in _MEETING_TOPIC_WORDS or (
                before and before.group(1)[0].isupper() and before.group(1).casefold() not in _SLASH_SIGNOFF_WORDS):
            return match.group(0)
        return replace(match)
    text = _SLASH_SIGNATURE.sub(slash_signature, text)
    def dash_signature(match: re.Match[str]) -> str:
        name = match.group(1)
        if _UNIT_NAME_RE.search(name) or any(
                w.casefold() in blocked() or w.casefold() in _MEETING_TOPIC_WORDS or w.casefold() in _SYSTEM_SPEAKERS
                for w in name.split()):
            return match.group(0)
        return match.group(0)[:match.start(1) - match.start()] + person_token(name) + match.group(0)[match.end(1) - match.start():]

    if "-" in text or "—" in text or "–" in text or "," in text:
        text = _DASH_SIGNATURE.sub(dash_signature, text)
    def speaker(match: re.Match[str]) -> str:
        group = 1 if match.group(1) else 2
        name = match.group(group)
        if any(w.casefold() in blocked() or w.casefold() in _ACTIVITY_NON_PERSONS or w.casefold() in _SYSTEM_SPEAKERS
               for w in name.split()) or name.split()[0].casefold() in _ROOM_WORDS:
            return match.group(0)
        start = match.start(group) - match.start()
        return match.group(0)[:start] + person_token(name) + match.group(0)[start + len(name):]

    if re.search(r"\d[:.]\d\d", text):
        text = _TIMED_SPEAKER.sub(speaker, text)
    if "," in text:
        text = _LIST_BEFORE_OTHERS.sub(speaker, text)
    text = _MEETING_PARTICIPANT.sub(speaker, text)
    def surname_first(match: re.Match[str]) -> str:
        last, first = [w.strip() for w in match.group(1).split(",", 1)]
        if any(w.casefold() in blocked() or w.casefold() in _MEETING_TOPIC_WORDS for w in (last, first)):
            return match.group(0)
        return person_token(f"{first} {last}")

    text = _SURNAME_FIRST_TAGGED.sub(surname_first, text)
    if ":" in text:
        def mail_header(match: re.Match[str]) -> str:
            def entry(e: re.Match[str]) -> str:
                name = e.group(2)
                if _UNIT_NAME_RE.search(name) or any(
                        w.casefold() in blocked() or w.casefold() in _MEETING_TOPIC_WORDS
                        or w.casefold() in _SYSTEM_SPEAKERS or w.casefold() in _ACTIVITY_NON_PERSONS
                        or w.casefold() in _ROOM_WORDS or w.casefold() in _DEPARTMENT_WORDS for w in name.split()):
                    return e.group(0)
                return e.group(1) + person_token(name)

            return match.group(1) + _MAIL_HEADER_ENTRY.sub(entry, match.group(2))

        text = _MAIL_HEADER_NAME.sub(mail_header, text)
    if ":" in text:
        def calendar_notice(match: re.Match[str]) -> str:
            group = 1 if match.group(1) else 2
            name = match.group(group)
            if _UNIT_NAME_RE.search(name) or any(
                    w.casefold() in blocked() or w.casefold() in _MEETING_TOPIC_WORDS or w.casefold() in _SYSTEM_SPEAKERS
                    or w.casefold() in _ACTIVITY_NON_PERSONS or w.casefold() in _ROOM_WORDS for w in name.split()):
                return match.group(0)
            start = match.start(group) - match.start()
            return match.group(0)[:start] + person_token(name) + match.group(0)[start + len(name):]

        text = _CALENDAR_NOTICE.sub(calendar_notice, text)
    if "(@" in text or "USER_" in text:
        def beside_handle(match: re.Match[str]) -> str:
            name = match.group("name")
            if name.startswith("PERSON_"):
                if match.group("handle") is None or match.group("handle").startswith("PERSON_"):
                    return match.group(0)
                return name + match.group("gap") + person_token(match.group("handle"))
            if _UNIT_NAME_RE.search(name) or any(
                    w.casefold() in blocked() or w.casefold() in _MEETING_TOPIC_WORDS or w.casefold() in _SYSTEM_SPEAKERS
                    or w.casefold() in _ACTIVITY_NON_PERSONS or w.casefold() in _ROOM_WORDS for w in name.split()):
                return match.group(0)
            if match.group("handle") is None:
                return person_token(name)
            return person_token(name) + match.group("gap") + person_token(match.group("handle"))
        text = _NAME_BESIDE_HANDLE.sub(beside_handle, text)
    text = _AGENDA_CALL.sub(
        lambda match: match.group(0) if any(w.casefold() in _MEETING_TOPIC_WORDS for w in match.group(1).split())
        else speaker(match), text)
    text = _NAME_BEFORE_MEETING.sub(
        lambda match: match.group(0) if any(w.casefold() in _MEETING_TOPIC_WORDS for w in match.group(1).split())
        else speaker(match), text)
    def possessive(match: re.Match[str]) -> str:
        name, mark = match.group("name"), match.group("mark")
        if not _unambiguous_given_name(name) or name.casefold() in blocked() or _possessive_brand(name + "'s"):
            return match.group(0)
        return person_token(name) + mark
    text = _GIVEN_NAME_POSSESSIVE.sub(possessive, text)
    def notice(match: re.Match[str]) -> str:
        first, last = match.group("first"), match.group("last")
        if not _unambiguous_given_name(first) or first.casefold() in blocked():
            return match.group(0)
        if last is not None and (not _listed_surname(last) or last.casefold() in blocked()):
            return match.group(0)
        name = first if last is None else match.group(0)[match.start("first") - match.start():]
        return match.group(0)[:match.start("first") - match.start()] + person_token(name)
    text = _GIVEN_NAME_NOTICE.sub(notice, text)
    def tag(match: re.Match[str]) -> str:
        group = next(g for g in ("b", "d", "f1", "f2") if match.group(g) is not None)
        name = match.group(group)
        if not _unambiguous_given_name(name) or name.casefold() in blocked():
            return match.group(0)
        start = match.start(group) - match.start()
        return match.group(0)[:start] + person_token(name) + match.group(0)[start + len(name):]
    text = _GIVEN_NAME_TAG.sub(tag, text)
    def pair(match: re.Match[str]) -> str:
        a, b = match.group("a"), match.group("b")
        if a.casefold() == b.casefold() or not all(
                _unambiguous_given_name(w) and w.casefold() not in blocked() for w in (a, b)):
            return match.group(0)
        return person_token(a) + match.group("sep") + person_token(b)
    text = _GIVEN_NAME_PAIR.sub(pair, text)
    text = _GIVEN_NAME_SAID.sub(
        lambda match: match.group(0)[:-len(match.group(1))] + person_token(match.group(1))
        if _unambiguous_given_name(match.group(1)) and match.group(1).casefold() not in blocked() else match.group(0),
        text)
    text = _MEETING_BEFORE_GIVEN_NAME.sub(
        lambda match: match.group(0)[:-len(match.group(1))] + person_token(match.group(1))
        if _unambiguous_given_name(match.group(1)) and match.group(1).casefold() not in blocked()
        and match.group(1).casefold() not in _MEETING_TOPIC_WORDS else match.group(0), text)
    def before_meeting(match: re.Match[str]) -> str:
        first, last = match.group(1), match.group("last")
        if (not _unambiguous_given_name(first) or first.casefold() in blocked()
                or first.casefold() in _MEETING_TOPIC_WORDS):
            return match.group(0)
        if last is not None and (not _listed_surname(last) or last.casefold() in blocked()):
            return match.group(0)
        start = match.start(1) - match.start()
        return match.group(0)[:start] + person_token(match.group(0)[start:])
    text = _GIVEN_NAME_BEFORE_MEETING.sub(before_meeting, text)
    if "\n" in text:
        text = _THANKS_SIGNATURE.sub(replace, text)

        def block(match: re.Match[str]) -> str:
            if any(w.casefold() in blocked() for w in match.group(1).split()):
                return match.group(0)
            return replace(match)

        text = _SIGNATURE_BLOCK_NAME.sub(block, text)
    def greeting_pair(match: re.Match[str]) -> str:
        names = (match.group(1), match.group(2))
        if any(n.casefold() in _GENERIC_GREETING or n.casefold() in blocked() for n in names):
            return match.group(0)
        out = match.group(0)
        start2 = match.start(2) - match.start()
        out = out[:start2] + person_token(names[1]) + out[start2 + len(names[1]):]
        start1 = match.start(1) - match.start()
        return out[:start1] + person_token(names[0]) + out[start1 + len(names[0]):]

    text = _GREETING_PAIR_CUE.sub(greeting_pair, text)

    def greeting(match: re.Match[str]) -> str:
        first = match.group(1).split()[0].casefold()
        # "Hallo Herr PERSON_…": the title is not the name.
        if first in _GENERIC_GREETING or first in _GREETING_TITLES:
            return match.group(0)
        lead = match.group(0)[: match.start(1) - match.start()]
        # "Welcome Berlin", "Välkommen Stockholm": a lone city after a welcome
        # greets a place, unless the word is a listed given name ("Welcome Austin!").
        # "Hi Berlin team" greets an office.
        if (" " not in match.group(1) and not _listed_given_name(match.group(1))
                and (re.match(r"(?i)[ \t]*(?:welcome|välkommen|willkommen)\b", lead)
                     or re.match(r"(?i)[ \t]+(?:team|teamet|office|kontoret|büro|crew|folks|colleagues|kollegen|kollegor)\b",
                                 text[match.end():]))):
            from server.contextual_redaction import _CITY_SURNAMES
            if first in _CITY_SURNAMES:
                return match.group(0)
        # A title-cased "Happy Birthday Song" names a thing; a wish to a
        # person written in title case ends with punctuation.
        if (_TITLE_WISH.match(lead) and not re.match(r"[ \t]*[!,.]", text[match.end():])
                and not _listed_given_name(match.group(1).split()[0])):
            return match.group(0)
        return replace(match)

    def single_health(match: re.Match[str]) -> str:
        key = "name" if match.group("name") else "name2"
        name = match.group(key)
        folded = name.casefold()
        if (folded in blocked() or folded in _GENERIC_GREETING or folded in _MEETING_TOPIC_WORDS
                or folded in _HEALTH_NON_NAMES or folded in _SYSTEM_SPEAKERS or folded in _ACTIVITY_NON_PERSONS):
            return match.group(0)
        start = match.start(key) - match.start()
        return match.group(0)[:start] + person_token(name) + match.group(0)[start + len(name):]

    text = _SINGLE_HEALTH_NAME.sub(single_health, text)

    def child_care(match: re.Match[str]) -> str:
        key = next(k for k in ("name", "name2", "name3", "name4") if match.group(k))
        name = match.group(key)
        folded = name.casefold()
        if (folded in blocked() or folded in _GENERIC_GREETING or folded in _MEETING_TOPIC_WORDS
                or folded in _HEALTH_NON_NAMES or folded in _CHILD_CARE_NON_NAMES
                or folded in _SYSTEM_SPEAKERS or folded in _ACTIVITY_NON_PERSONS):
            return match.group(0)
        start = match.start(key) - match.start()
        return match.group(0)[:start] + person_token(name) + match.group(0)[start + len(name):]

    text = _CHILD_CARE_NAME.sub(child_care, text)
    text = _NAME_BY_ADDRESS.sub(
        lambda m: m.group(0) if any(w.casefold() in blocked() or w.casefold() in _ACTIVITY_NON_PERSONS
                                    or w.casefold() in _SYSTEM_SPEAKERS for w in m.group("name").split())
        else person_token(m.group("name")), text)
    text = _SURNAME_FIRST_BY_BIRTH.sub(
        lambda m: m.group(0) if any(w.casefold() in blocked() or w.casefold() in _ACTIVITY_NON_PERSONS
                                    for w in (m.group("last"), m.group("first")))
        else person_token(f"{m.group('first')} {m.group('last')}"), text)
    text = _HR_SINGLE_NAME.sub(
        lambda m: m.group(0) if m.group("name").casefold() in _HR_SINGLE_NON_NAMES else child_care(m), text)

    def dating(match: re.Match[str]) -> str:
        key = next(k for k in ("name", "name2", "name3", "name4") if match.group(k))
        name = match.group(key)
        if any(w.casefold() in blocked() or w.casefold() in _GENERIC_GREETING or w.casefold() in _MEETING_TOPIC_WORDS
               or w.casefold() in _HEALTH_NON_NAMES or w.casefold() in _SYSTEM_SPEAKERS
               or w.casefold() in _ACTIVITY_NON_PERSONS or w.casefold() in _DATING_NON_NAMES for w in name.split()):
            return match.group(0)
        start = match.start(key) - match.start()
        return match.group(0)[:start] + person_token(name) + match.group(0)[start + len(name):]

    text = _DATING_CUE.sub(dating, text)

    def located(match: re.Match[str]) -> str:
        key = "name" if match.group("name") else "name2"
        name = match.group(key)
        if any(w.casefold() in blocked() or w.casefold() in _GENERIC_GREETING or w.casefold() in _MEETING_TOPIC_WORDS
               or w.casefold() in _HEALTH_NON_NAMES or w.casefold() in _SYSTEM_SPEAKERS
               or w.casefold() in _ACTIVITY_NON_PERSONS or w.casefold() in _LOCATION_NON_NAMES for w in name.split()):
            return match.group(0)
        start = match.start(key) - match.start()
        return match.group(0)[:start] + person_token(name) + match.group(0)[start + len(name):]

    text = _LOCATION_CUE.sub(located, text)
    text = _GREETING_NAME_CUE.sub(
        greeting,
        text,
    )
    def thanks_full_name(match: re.Match[str]) -> str:
        name = match.group(1)
        if _UNIT_NAME_RE.search(name) or any(
                w.casefold() in blocked() or w.casefold() in _GENERIC_GREETING or w.casefold() in _MEETING_TOPIC_WORDS
                for w in name.split() if w[:1].isupper()):
            return match.group(0)
        return match.group(0)[:match.start(1) - match.start()] + person_token(name)

    text = _THANKS_FULL_NAME_CUE.sub(thanks_full_name, text)
    text = _SOCIAL_ACTIVITY.sub(
        lambda match: match.group(0)
        if match.group(1).casefold() in _ACTIVITY_NON_PERSONS or (len(match.group(1)) >= 7 and match.group(1).casefold().endswith("bot"))
        # "Ylvi Brennecke commented": the surname of a full name is left for
        # the participant rule, which takes both words.
        or re.search(r"[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]+[ \t]$", match.string[max(0, match.start() - 42):match.start()])
        else replace(match),
        text,
    )
    text = _DIRECT_ADDRESS.sub(replace, text)
    return text



# Deliberately field-scoped, never a general capitalized-words detector.
# The final (?![\w]) prevents matching just "EMAIL" in EMAIL_A1B2...,
# or a prefix of a previously tokenized PERSON/OWNER identifier.
_LABELED_PERSON = re.compile(
    r"(?i:(?<!\w)(?:(?:customer|client|requester|recipient|contact|"
    r"kund|kundnamn|kontaktperson|mottagare)\s*(?:name|namn)?|"
    # Form fields: "First name: Jonas  Last name: Berg", "Förnamn: Anna".
    r"(?:first|last|full|given|family|middle|legal|display)[\s_]*name|surname|"
    r"f[öo]rnamn|efternamn|mellannamn|vorname|nachname|pr[ée]nom|nom\s+de\s+famille|apellidos?|"
    r"etunimi|sukunimi|fornavn|etternavn|efternavn)(?:[\"']\s*[:=]\s*[\"']|\s*[:=]\s*))"
    r"([A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ'’-]{1,39}"
    r"(?:[ \t]+(?!(?i:first|last|family|given|middle|sur)\s*name\b)(?![^\s:=\"']+\s*[:=])[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ'’-]{1,39})?)(?![\w])"
)
_QUOTED_NAME_KEY = re.compile(
    r"(?i)(?:first|last|full|given|family|middle|legal)[\s_]*name|surname|f[öo]rnamn|efternamn|vorname|nachname|pr[ée]nom|"
    r"apellidos?|etunimi|sukunimi|fornavn|etternavn|efternavn|(?:customer|client|contact|kund)[\s_]*(?:name|namn)"
)
_FIELD_NON_NAMES = frozenset(
    "none unknown pending refund refunds status paid unpaid open closed "
    "new unassigned empty redacted withheld unavailable loading approved rejected "
    "sent error failed processing draft email person owner org phone "
    # Possessives and relationship words introduce a person; they are not one:
    # "Contact: his wife Karin" tokenizes Karin, not "his wife".
    "his her my our their your its the a an this that "
    "wife husband partner spouse daughter son mother father mom mum dad brother sister "
    "colleague manager friend neighbour neighbor parent guardian "
    # Form placeholders shown in an empty name field.
    "required optional mandatory missing enter n/a na tbd".split()
)


# "Attendees: Oskar, Lars, Priya" - a participant label followed by nothing
# but a list of one/two-word capitalised names. A line with any other text
# ("Attendees: see the calendar invite") is not a list and stays as it is.
_NAME_ITEM = r"[A-ZÀ-ÖØ-ÞĀ-ɏ][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ'’-]{1,39}(?:[ \t]+[A-ZÀ-ÖØ-ÞĀ-ɏ][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏ'’-]{1,39})?"
_LIST_SEP = r"(?:[ \t]*[,;][ \t]*(?:(?:and|och|und|og|en|et|y)[ \t]+)?|[ \t]+(?:and|och|und|og|en|et|y|&)[ \t]+)"
# A role tag after a listed name: "Quirin Habermehl (organizer), Ylvi Brennecke".
_ROLE_TAG = (r"(?:[ \t]*\((?i:organi[sz]er|host|optional|required|external|ext|guest|presenter|arrangör|"
             r"organisatör|veranstalter(?:in)?|organisateur|organizador[a]?)\))?")
_PARTICIPANT_LIST = re.compile(
    r"(?im:^(?P<label>[ \t]*(?:attendees|participants|invitees|guests|"
    r"deltagare|inbjudna|deltakere|deltagere|teilnehmer(?:innen)?|participantes|deelnemers|"
    r"osallistujat|cc|bcc|reviewers|approvers|assignees|granskare|gutachter(?:innen)?)(?:[ \t]*\(\d{1,3}\))?[ \t]*:[ \t]*)"
    r"(?P<items>" + _NAME_ITEM + _ROLE_TAG + r"(?:" + _LIST_SEP + _NAME_ITEM + _ROLE_TAG + r")+)[ \t]*\.?[ \t]*$)"
)

# The viewer listed among the participants ("Anna, Lars, You") is not a name.
_SELF_WORDS = frozenset("you me myself du jag mig dig sie ich moi toi yo".split())

# Teams and departments in a participant list are not people.
_GROUP_WORDS = frozenset(
    "engineering design sales marketing support finance legal hr product ops operations admin "
    "admins everyone all team teams staff management board leadership security platform data "
    "infra infrastructure devops qa it ekonomi juridik försäljning ledningsgrupp styrelsen alla".split()
)


@functools.lru_cache(maxsize=16)
def _field_blocked(words: frozenset[str]) -> frozenset[str]:
    return _FIELD_NON_NAMES | _casefolded(words)


def redact_labeled_person_fields(
    value: str,
    *,
    person_token: Callable[[str], str],
    blocked_names: Collection[str] = (),
) -> str:
    """Redact a one/two-word customer/contact name in an explicit identity field.

    Works for unlisted and lowercase names without classifying arbitrary
    multiword UI prose as people. Email, OWNER, PERSON and other pre-tokenized
    values are immutable; callers supply their own stable token function.
    """
    cache: list[frozenset[str]] = []

    def blocked() -> frozenset[str]:
        if not cache:
            cache.append(_field_blocked(blocked_names) if isinstance(blocked_names, frozenset)
                         else _FIELD_NON_NAMES | frozenset(str(v).casefold() for v in blocked_names))
        return cache[0]

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        words = name.split()
        label = match.group(0)[: match.start(1) - match.start()]
        # A quoted key is code or config ("client": "entra", "displayName":
        # "Analysts"): only explicit personal-name keys count there.
        if ('"' in label or "'" in label) and not _QUOTED_NAME_KEY.search(label):
            return match.group(0)
        if any(word.casefold() in blocked() for word in words):
            return match.group(0)
        if "_" in name or any(re.fullmatch(r"[A-Z][A-Z_]*_[0-9A-F]{4,}", w) for w in words):
            return match.group(0)
        return match.group(0)[:match.start(1)-match.start()] + person_token(name)

    def replace_list(match: re.Match[str]) -> str:
        items = match.group("items")
        out, last = [], 0
        for item in re.finditer(_NAME_ITEM, items):
            name = item.group(0)
            words = name.split()
            out.append(items[last:item.start()])
            if (
                items[:item.start()].endswith("(")  # a role tag: "(Organizer)"
                or words[0].casefold() in ("and", "och", "und", "og", "en", "et", "y")
                or name.casefold() in _SELF_WORDS
                or any(word.casefold() in blocked() or word.casefold() in _GROUP_WORDS for word in words)
                or any(re.fullmatch(r"[A-Z][A-Z_]*_[0-9A-F]{4,}", w) for w in words)
            ):
                out.append(name)
            else:
                out.append(person_token(name))
            last = item.end()
        out.append(items[last:])
        return match.group("label") + "".join(out) + match.group(0)[match.end("items") - match.start():]

    text = _PARTICIPANT_LIST.sub(replace_list, str(value or ""))
    return _LABELED_PERSON.sub(replace, text)

__all__ = ["redact_explicit_person_cues", "redact_labeled_person_fields"]
