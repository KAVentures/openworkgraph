from __future__ import annotations

"""Browser-ingest privacy hardening shared by the API and DB migration.

The browser sensor should never persist URL query values/fragments. This module
also minimizes token-like path segments and applies the same user-configured
exclusions to browser events that desktop capture already uses.
"""

import copy
import re
from typing import Any, Iterable
from urllib.parse import urlsplit, urlunsplit

from collector.privacy import should_exclude
from .personal_chat_privacy import personal_chat_surface
from .private_browsing import browser_or_explicit_exclusion_reason, excluded_evidence_record, private_browser_window
from .resource_references import normalize_resource_reference, remember_normalized_reference

SENSITIVE_PATH_PREDECESSORS = {
    "auth", "authenticate", "callback", "confirm", "invite", "invitation",
    "login", "magic", "oauth", "recover", "recovery", "reset", "signin",
    "token", "verify", "verification",
}

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", re.I)
_LONG_HEX_RE = re.compile(r"^[0-9a-f]{20,}$", re.I)
_LONG_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{24,}$")
_LONG_DIGITS_RE = re.compile(r"^\d{7,}$")


def _matches_any(value: str, patterns: Iterable[str]) -> bool:
    for pattern in patterns:
        if not pattern:
            continue
        try:
            if re.search(pattern, value or "", flags=re.IGNORECASE):
                return True
        except re.error:
            if pattern.casefold() in (value or "").casefold():
                return True
    return False


def sanitize_pathname(pathname: str) -> str:
    """Drop query/fragment and minimize likely secret/identifier path segments."""
    raw = str(pathname or "")
    raw = raw.split("#", 1)[0].split("?", 1)[0]
    if not raw:
        return "/"
    leading = raw.startswith("/")
    trailing = raw.endswith("/") and raw != "/"
    parts = raw.split("/")
    cleaned: list[str] = []
    previous = ""
    for part in parts:
        if part == "":
            if not cleaned and leading:
                cleaned.append("")
            continue
        replacement = part
        low_prev = previous.casefold()
        if low_prev in SENSITIVE_PATH_PREDECESSORS and len(part) >= 6:
            replacement = ":token"
        elif _UUID_RE.fullmatch(part) or _LONG_DIGITS_RE.fullmatch(part):
            replacement = ":id"
        elif _LONG_HEX_RE.fullmatch(part) or _LONG_TOKEN_RE.fullmatch(part):
            replacement = ":token"
        cleaned.append(replacement)
        previous = part
    result = "/".join(cleaned) or "/"
    if leading and not result.startswith("/"):
        result = "/" + result
    if trailing and not result.endswith("/"):
        result += "/"
    return result


# Routes whose object ID is followed by a human-readable title slug (or whose
# whole tail is IDs). Both the ID and the slug are masked; the route shape stays.
def _azure_devops_path(m: re.Match) -> str:
    return "/:org" + ("/:project" if m.group(1) else "") + _azure_devops_rest(m.group(2))


def _visualstudio_path(m: re.Match) -> str:
    # Legacy <org>.visualstudio.com: the organization is the host, the first segment the project.
    return "/:project" + _azure_devops_rest(m.group(1))


def _azure_devops_rest(tail: str | None) -> str:
    rest = [p for p in (tail or "").split("/") if p]
    masked = []
    for i, part in enumerate(rest):
        if part.startswith(":"):
            masked.append(part)  # already masked: keep, so re-hardening is idempotent
        elif re.fullmatch(r"[0-9]+", part):
            masked.append(":id")
        elif i and rest[i - 1] in {"_git", "_wiki"} or (i and rest[i - 1] in {"t", "wikis"}):
            masked.append(":name")
        elif part.startswith("_") or part in {"edit", "pullrequest", "pullrequests", "commit", "board", "backlog", "t"}:
            masked.append(part)
        else:
            masked.append(":name")
    return "".join("/" + p for p in masked)


_TITLE_SLUG_ROUTES = tuple(
    (re.compile(host), re.compile(path), replacement)
    for host, path, replacement in (
        (r"(?:www\.)?figma\.com", r"^/(file|design|board|proto|slides|deck)/[^/]+(/.+)?$",
         lambda m: f"/{m.group(1)}/:id" + ("/:title" if m.group(2) else "")),
        # Legacy Confluence links: /wiki/display/<SPACE>/<Page+Title>.
        (r"[a-z0-9-]+\.atlassian\.net", r"^/wiki/display/[^/]+(/.+)?$",
         lambda m: "/wiki/display/:space" + ("/:title" if m.group(1) else "")),
        (r"[a-z0-9-]+\.atlassian\.net", r"^/wiki/spaces/[^/]+(?:/([A-Za-z]+)(/.+)?)?/?$",
         lambda m: "/wiki/spaces/:space" + (f"/{m.group(1)}" if m.group(1) else "")
         + ("/:id" if m.group(2) and m.group(1).lower() == "pages" and m.group(2).count("/") == 1 else "")
         + ("/:id/:title" if m.group(2) and (m.group(1).lower() != "pages" or m.group(2).count("/") > 1) else "")),
        (r"trello\.com", r"^/(b|c)/[^/]+(/.+)?$",
         lambda m: f"/{m.group(1)}/:id" + ("/:title" if m.group(2) else "")),
        (r"miro\.com", r"^/app/board/[^/]+", "/app/board/:id"),
        (r"airtable\.com", r"^/app[A-Za-z0-9]+(?:/.*)?$", "/:base/:path"),
        (r"[a-z0-9-]+\.freshdesk\.com", r"^/a/tickets/[^/]+", "/a/tickets/:id"),
        (r"[a-z0-9-]+\.pipedrive\.com", r"^/(deal|person|organization|lead)/[^/]+", r"/\1/:id"),
        (r"(?:www\.)?canva\.com", r"^/design/[^/]+(?:/[^/]+(?=/))?", "/design/:id"),
        # Profile slugs are people's names; thread IDs identify conversations.
        (r"(?:www\.)?linkedin\.com", r"^/(in|company|messaging/thread)/[^/]+", r"/\1/:id"),
        (r"(?:www\.)?xing\.com", r"^/profile/[^/]+", "/profile/:person"),
        # Recording share links are capability URLs.
        (r"(?:[a-z0-9-]+\.)?zoom\.us", r"^/rec/(share|play)/.+$", r"/rec/\1/:link"),
        (r"[a-z0-9-]+\.my\.salesforce\.com", r"^/[A-Za-z0-9]{15}(?:[A-Za-z0-9]{3})?(?=/|$)", "/:id"),
        (r"app\.clickup\.com", r"^/t/[^/]+(?:/[^/]+)?", "/t/:id"),
        # Azure DevOps: organization, project and repository names, work item and
        # pull request numbers are all identifying; keep only the route words.
        (r"dev\.azure\.com", r"^/[^/_][^/]*(?:/([^/_][^/]*))?(/.*)?$", _azure_devops_path),
        (r"[a-z0-9-]+\.visualstudio\.com", r"^/[^/_][^/]*(/.*)?$", _visualstudio_path),
        (r"app\.intercom\.com", r"^/a/(apps|inbox)/[^/]+", r"/a/\1/:id"),
        (r"app\.intercom\.com", r"/(conversations?|users|contacts|leads|companies)/[^/:]+", r"/\1/:id"),
        # Learning platforms: student IDs in grades, Classroom course/assignment IDs.
        (r"[a-z0-9-]+\.instructure\.com", r"/(grades|submissions)/[^/:]+", r"/\1/:id"),
        (r"classroom\.google\.com", r"^((?:/u/[0-9]+)?/(?:c|w|r|g/tg))/[^/]+((?:/(?:a|p|m|sa)/[^/]+)?)",
         lambda m: m.group(1) + "/:course" + ("/" + m.group(2).split("/")[1] + "/:id" if m.group(2) else "")),
        (r"app\.slack\.com", r"^/team/[^/]+", "/team/:user"),
        # Media channels and creator profiles name a person.
        (r"(?:www\.|m\.)?youtube\.com", r"^/(channel|c|user)/[^/]+", r"/\1/:person"),
        (r"(?:www\.|m\.)?twitch\.tv|soundcloud\.com",
         r"^/(?!(?:directory|search|settings|videos|discover|stream|you|messages|upload|charts)(?:/|$))[^/]+(/[^/]+)?",
         lambda m: "/:person" + ("/:title" if m.group(1) else "")),
        (r"vimeo\.com", r"^/user[0-9]+", "/:person"),
        (r"(?:www\.)?goodreads\.com", r"^/(user|author)/show/[^/]+", r"/\1/show/:id"),
        # Medium publication posts: /<publication>/<title-slug>.
        (r"(?:www\.)?medium\.com",
         r"^/(?!@|m/|me/|tag/|tags/|search|plans|membership|topics/|new-story)([^/:]+)/[^/:]+",
         "/:publication/:title"),
        # Portfolio and link-in-bio hosts: the first segment is a person's handle.
        (r"(?:www\.)?(?:fiverr\.com|about\.me|linktr\.ee|keybase\.io|behance\.net|dribbble\.com|"
         r"patreon\.com|ko-fi\.com|buymeacoffee\.com|gumroad\.com)",
         r"^/(?!(?:search|categories|explore|shots|jobs|login|signup|settings|admin|inbox|messages|"
         r"orders|gigs|users|team|pro|about|help|privacy|terms|galleries|for_you|assets|home|discover|posts|"
         r"library|creators|notifications|explore|manage|dashboard|discover|l|checkout|library)(?:/|$))[^/]+",
         "/:person"),
        (r"(?:angel\.co|wellfound\.com)", r"^/u/[^/]+", "/u/:person"),
        (r"(?:www\.)?upwork\.com", r"^/(freelancers|fl|o/profiles/users)/[^/]+", r"/\1/:person"),
        # Direct-message threads.
        (r"(?:www\.)?instagram\.com", r"^/direct/t/[^/]+", "/direct/t/:id"),
        (r"(?:www\.)?(?:x|twitter)\.com", r"^/messages/[^/]+", "/messages/:id"),
        (r"crm\.zoho\.(?:com|eu|in|com\.au)", r"^/crm/[^/]+", "/crm/:org"),
        # HR systems: employee records behind a route word (Personio, HiBob).
        (r"[a-z0-9-]+\.personio\.(?:de|com)", r"^/staff/(details|profile|absences|documents)/[^/:]+", r"/staff/\1/:id"),
        (r"(?:app|[a-z0-9-]+)\.hibob\.com", r"^/(employee-profile|employees?)/[^/:]+", r"/\1/:id"),
        # Front: teammate inboxes and conversations.
        (r"app\.frontapp\.com", r"/(teammates|conversation|conversations|inboxes/shared)/[^/:]+", r"/\1/:id"),
        # Share links are capabilities; recordings carry meeting titles and names.
        (r"(?:www\.|app\.)?loom\.com", r"^/(share|embed)/[^/]+", r"/\1/:token"),
        (r"vimeo\.com", r"^/([0-9]+)/[0-9a-f]{6,}", r"/\1/:token"),
        (r"(?:app\.)?grain\.com", r"^/share/(recording|highlight|story)/[^/]+(?:/.*)?$", r"/share/\1/:token"),
        (r"otter\.ai", r"^/(u|s|note)/[^/]+", r"/\1/:token"),
        (r"(?:app\.)?fireflies\.ai", r"^/(view|meeting)/[^/]+", r"/\1/:title"),
        (r"app\.fathom\.video", r"^/(calls|share)/[^/]+", r"/\1/:id"),
        # Boards and docs whose URLs carry titles.
        (r"(?:app\.)?todoist\.com", r"^/app/(project|task|label|filter)/[^/]+", r"/app/\1/:title"),
        (r"app\.clickup\.com", r"/(docs|d)/[^/:]+(?:/[^/]+)*$", r"/\1/:id/:title"),
        (r"(?:www\.)?figma\.com", r"^/community/(file|plugin|widget)/[^/]+(/.+)?$",
         lambda m: f"/community/{m.group(1)}/:id" + ("/:title" if m.group(2) else "")),
        (r"app\.mural\.co", r"^/t/[^/]+(?:/m/[^/]+/[^/]+(?:/[^/]+)?)?",
         lambda m: "/t/:workspace" + ("/m/:room/:id" if "/m/" in m.group(0) else "")),
        (r"whimsical\.com", r"^/(?!(?:login|signup|pricing|templates|settings)(?:/|$))[^/]+", "/:board"),
        (r"lucid\.app", r"^/(lucidchart|lucidspark|documents)/[^/]+", r"/\1/:id"),
        (r"(?:[a-z0-9_-]+\.)?substack\.com", r"^/p/[^/]+", "/p/:title"),
        # Payment transactions and cards identify money movements of a person.
        (r"(?:www\.)?paypal\.com", r"^/activity/(payment|transaction)/[^/]+", r"/activity/\1/:id"),
        (r"(?:www\.)?wise\.com", r"^/transactions/activities/by-resource/[^/]+/[^/]+",
         "/transactions/activities/by-resource/:type/:id"),
        (r"app\.revolut\.com|app\.brex\.com|app\.ramp\.com",
         r"^/(transactions|expenses|cards|reimbursements|bills)/[^/:]+", r"/\1/:id"),
        # Trips and bookings identify a person's travel.
        (r"(?:www\.)?(?:airbnb\.[a-z.]+|uber\.com)|riders\.uber\.com", r"^/trips(?:/v[0-9]+)?/[^/]+",
         lambda m: m.group(0).rsplit("/", 1)[0] + "/:id"),
        # Developer community profiles (not code hosts, whose owners are kept).
        (r"dev\.to|codepen\.io",
         r"^/(?!(?:search|top|latest|t|tags|settings|enter|new|dashboard|notifications|readinglist|trending|challenges|spark|pens|topics|about)(?:/|$))[^/]+(/[^/]+)?",
         lambda m: "/:person" + ("/:title" if m.group(1) and not m.group(1) in ("/pen", "/full", "/details", "/collection") else (m.group(1) or ""))),
        (r"leetcode\.com", r"^/u/[^/]+", "/u/:person"),
        # Web mail and chat: message, thread and conversation IDs.
        (r"mail\.proton\.me", r"^(/u/[0-9]+/[^/]+)/[^/]+", r"\1/:id"),
        (r"(?:app|www)\.fastmail\.com", r"^(/mail/[^/]+)/[^/]+", r"\1/:id"),
        (r"mail\.yahoo\.com", r"^/d/folders/([^/]+)/messages/[^/]+", r"/d/folders/\1/messages/:id"),
        (r"app\.hey\.com", r"^/(topics|messages|contacts|boxes)/[^/:]+", r"/\1/:id"),
        (r"app\.superhuman\.com", r"^/[^/]+(/thread/[^/]+)?", lambda m: "/:account" + ("/thread/:id" if m.group(1) else "")),
        (r"(?:ptb\.|canary\.)?discord\.com", r"^/channels/([^/]+)(/[^/]+)?(/[^/]+)?",
         lambda m: "/channels/" + ("@me" if m.group(1) == "@me" else ":server")
         + ("/:channel" if m.group(2) else "") + ("/:id" if m.group(3) else "")),
        (r"chat\.google\.com", r"^((?:/u/[0-9]+)?/(?:dm|room|space))/[^/]+", r"\1/:id"),
        # Scheduling links and meeting rooms named after people or teams.
        (r"(?:app\.)?cal\.com", r"^/(?!(?:bookings|event-types|availability|settings|apps|workflows|insights|auth|signup|login)(?:/|$))[^/]+",
         "/:person"),
        (r"meet\.jit\.si|whereby\.com", r"^/(?!(?:static|libs|sounds|images|login|signup|user|information)(?:/|$))[^/]+", "/:room"),
        (r"app\.gather\.town", r"^/app/[^/]+/[^/]+", "/app/:space/:name"),
        (r"(?:www\.)?amazon\.[a-z.]+", r"^/(hz/wishlist/ls|shop|gp/profile)/[^/]+", r"/\1/:id"),
        (r"(?:www\.)?ebay\.[a-z.]+", r"^/usr/[^/]+", "/usr/:person"),
        # Package registry user pages.
        (r"(?:www\.)?npmjs\.com", r"^/~[^/]+", "/~:person"),
        (r"hub\.docker\.com", r"^/(u|r)/[^/]+", r"/\1/:person"),
        # Map places, searches and directions are addresses or locations.
        (r"(?:www\.|maps\.)?google\.[a-z.]+", r"^(/maps/(?:place|search|dir))/.*$", r"\1/:location"),
        (r"(?:www\.)?zillow\.com", r"^/homedetails/[^/]+(?:/[^/]+)?", "/homedetails/:address/:id"),
        # Payment and messaging handles name a person.
        (r"(?:account\.)?venmo\.com", r"^/(?:u/)?(?!(?:account|settings|signin|login|pay|explore|statement)(?:/|$))[^/]+",
         "/:person"),
        (r"paypal\.me|t\.me|telegram\.me", r"^/[^/]+", "/:person"),
        (r"cash\.app", r"^/\$[^/]+", "/$:person"),
        (r"(?:www\.)?indeed\.com", r"^/r/[^/]+(?:/[^/]+)?", "/r/:person/:id"),
        (r"(?:[a-z0-9-]+\.)?docusign\.(?:com|net)", r"^(/documents/details)/[^/]+", r"\1/:id"),
        # Reddit post and comment slugs are titles; user pages are handled by person nouns.
        (r"(?:www\.|old\.|new\.)?reddit\.com", r"^(/r/[^/]+/comments/)[^/]+(/[^/]+)?",
         lambda m: m.group(1) + ":id" + ("/:title" if m.group(2) else "")),
        # Pinterest: the first segment is a person's handle unless it is a route word.
        (r"(?:[a-z]{2}\.|www\.)?pinterest\.com",
         r"^/(?!(?:pin|search|ideas|today|settings|business|_|login|explore|categories|topics)(?:/|$))[^/]+",
         "/:person"),
        (r"calendar\.google\.com", r"/(eventedit|event|r/eventedit)/[^/]+", r"/\1/:id"),
        (r"app\.gusto\.com", r"/(employees|contractors|companies)/[^/]+", r"/\1/:id"),
        (r"app\.rippling\.com", r"/(employee|employees)/[^/]+", r"/\1/:id"),
        (r"(?:[a-z0-9-]+\.)*datadoghq\.(?:com|eu)|(?:[a-z0-9-]+\.)*ddog-gov\.com",
         r"^/(dashboard|notebook|monitors|slo)/[^/]+(/.+)?$",
         lambda m: f"/{m.group(1)}/:id" + ("/:title" if m.group(2) else "")),
        (r"app\.smartsheet\.(?:com|eu)", r"^/(sheets|reports|dashboards|workspaces)/[^/]+", r"/\1/:id"),
        (r"coda\.io", r"^/d/[^/]+(/.+)?$", lambda m: "/d/:id" + ("/:title" if m.group(1) else "")),
        (r"app\.clickup\.com", r"^/(?:[0-9]+|:id)/v/([a-z]+)/[^/]+", r"/:team/v/\1/:id"),
        (r"[a-z0-9-]+\.zendesk\.com", r"/agent/(users|organizations|groups)/[0-9]+", r"/agent/\1/:id"),
        (r"[a-z0-9-]+\.freshservice\.com",
         r"^/a/(tickets|changes|problems|releases|requesters|contacts|assets)/[0-9]+", r"/a/\1/:id"),
        (r"app\.outreach\.io", r"/(prospects|accounts|opportunities|sequences)/[0-9]+", r"/\1/:id"),
        (r"(?:[a-z0-9-]+\.)?pagerduty\.com",
         r"/(incidents|services|users|schedules|escalation_policies|teams)/[A-Z0-9]+", r"/\1/:id"),
        (r"(?:[a-z0-9-]+\.)?gitlab\.com", r"/-/(merge_requests|issues)/[0-9]+", r"/-/\1/:id"),
        (r"bitbucket\.org", r"^/([^/]+)/([^/]+)/(pull-requests|issues)/[0-9]+", r"/\1/\2/\3/:id"),
        # Meeting codes work as join links.
        (r"meet\.google\.com", r"^/[a-z]{3}-[a-z]{4}-[a-z]{3}(?=/|$)", "/:meeting"),
        (r"docs\.google\.com", r"^/forms/d/(e/)?[^/]+", r"/forms/d/\1:id"),
        # Customer, payment and other object IDs (cus_, pi_, ch_, in_, sub_, ...).
        (r"dashboard\.stripe\.com", r"/[a-z]{2,6}_[A-Za-z0-9]{8,}(?=/|$)", "/:id"),
        # Scheduling pages are named after people.
        (r"calendly\.com", r"^/[^/]+", "/:person"),
        # Social profiles: the first segment is a person's handle unless it is a
        # known route word (home, explore, settings, ...).
        (r"(?:www\.|m\.|mobile\.)?(?:facebook|instagram|threads)\.com|(?:www\.|mobile\.)?(?:twitter|x)\.com",
         r"^/(?!(?:home|explore|search|settings|notifications|messages|i|compose|watch|groups|events|marketplace|reels?|stories|direct|accounts|p|login|hashtag|pages|gaming|friends|bookmarks|lists)(?:/|$))[^/@]+",
         "/:person"),
        # @handles (YouTube, Medium, Mastodon-style hosts, TikTok, Threads).
        (r"(?:www\.|m\.)?(?:youtube|tiktok|threads)\.com", r"^/@[^/]+", "/@:person"),
        # Medium post slugs are article titles.
        (r"(?:www\.)?medium\.com", r"^/@[^/]+(/[^/]+)?",
         lambda m: "/@:person" + ("/:title" if m.group(1) else "")),
        (r"[a-z0-9-]+\.atlassian\.net", r"^(/jira/servicedesk/projects/)[^/]+(/.*)?$",
         lambda m: m.group(1) + ":project" + re.sub(r"/[A-Z][A-Z0-9]{1,20}-[0-9]+(?=/|$)", "/:id", m.group(2) or "")),
        (r"[a-z0-9-]+\.atlassian\.net", r"^(/jira/software/projects/)[^/]+", r"\1:project"),
        (r"[a-z0-9-]+\.(?:my)?workday\.com", r"\$[0-9]+", "$:id"),
    )
)


_PERSON_NOUNS = frozenset({
    "employee", "employees", "patient", "patients", "user", "users", "people", "person",
    "candidate", "candidates", "member", "members", "contact", "contacts", "customer",
    "customers", "client", "clients", "student", "students", "applicant", "applicants",
    "lead", "leads", "prospect", "prospects", "profile", "profiles", "staff", "worker", "workers",
    "athlete", "athletes", "author", "authors", "learner", "learners",
    "doctor", "doctors", "physician", "physicians", "investor", "investors", "individual",
    "account", "accounts", "myaccount", "journal", "journals", "beneficiary", "beneficiaries",
    "speaker", "speakers", "mitarbeiter", "mitarbeitende", "medarbetare", "ansprechpartner", "kontaktpersoner",
})
_ROUTE_WORDS = frozenset({
    "new", "me", "self", "list", "all", "search", "index", "settings", "import", "export",
    "create", "edit", "view", "overview", "home", "dashboard", "bulk", "archived", "active",
    "sign_in", "sign_up", "signin", "signup", "login", "logout", "password", "invitation",
    "invitations", "invite", "roles", "permissions", "groups", "preferences", "notifications",
    "activity", "reports", "directory", "org-chart", "orgchart", "admin", "inactive", "pending",
    "visits", "appointments", "messages", "records", "results", "billing", "documents",
    "medications", "summary", "details", "show", "info",
    # Account sub-pages (/account/orders) are routes, not account IDs.
    "orders", "security", "subscriptions", "payments", "addresses", "privacy", "data",
    "statements", "transactions", "cards", "wallet", "plan", "plans", "usage", "api",
    "tokens", "keys", "integrations", "connections", "devices", "sessions", "verify",
    "recovery", "delete", "close", "upgrade", "downgrade", "checkout",
})
# Code hosts use /<owner>/<repo>/... where owner or repo can be a person noun
# ("client", "customers"); their object routes are masked by provider rules.
_PERSON_RULE_SKIP_HOST = re.compile(
    r"(?:www\.)?github\.com|(?:[a-z0-9-]+\.)?gitlab\.com|bitbucket\.org|dev\.azure\.com|[a-z0-9-]+\.visualstudio\.com")


# First word of hyphenated action routes (/users/42/edit-profile) after a person ID.
_ROUTE_VERBS = frozenset({
    "edit", "view", "show", "change", "update", "manage", "reset", "new", "add",
    "delete", "remove", "create", "set", "send", "invite", "my", "all", "account",
    # Record sub-pages (/customers/42/order-history) are routes, not names.
    "order", "orders", "payment", "payments", "billing", "purchase", "purchases",
    "subscription", "subscriptions", "history", "notes", "details", "profile",
    "contact", "address", "addresses", "settings", "activity", "timeline", "documents",
    "files", "emails", "messages", "tasks", "tickets", "deals", "cases", "overview",
    "info", "summary", "invoices", "invoice", "preferences", "permissions", "security",
    "password", "data", "export", "report", "reports", "log", "logs", "events",
    "lab", "labs", "results", "visits", "appointments", "records", "medications", "care",
    "plan", "plans", "claims", "grades", "assignments", "courses",
})


def mask_person_segments(hostname: str, path: str) -> str:
    """Person-noun masking for one host; applies in every privacy profile."""
    if _PERSON_RULE_SKIP_HOST.fullmatch(str(hostname or "").strip().lower()):
        return path
    return _mask_person_segments(path)


def _mask_person_segments(path: str) -> str:
    """On any site, hide the identifier that follows a person noun (/employees/<id>).

    Site-specific routes cannot cover every HR, CRM, health or school system, and
    the segment after these nouns identifies a person. Route words and already
    masked placeholders are kept, so /users/new or /people/search stay readable.
    """
    parts = path.split("/")
    masked_person = False
    for i in range(1, len(parts)):
        prev, seg = parts[i - 1].casefold(), parts[i]
        if len(seg) > 1 and seg.startswith("@") and not seg.startswith("@:") and seg.casefold() != "@me":
            # @handles (Mastodon, Substack, forums) name a person on any site.
            parts[i] = "@:person"
            masked_person = False
        elif (prev == "show" and i >= 2 and parts[i - 2].casefold() in _PERSON_NOUNS
                and seg and not seg.startswith(":")):
            # /users/show/<id> (Airbnb, Goodreads and other Rails-style routes).
            parts[i] = ":id"
            masked_person = True
        elif (prev in _PERSON_NOUNS and seg and not seg.startswith(":")
                and seg.casefold() not in _ROUTE_WORDS and seg.casefold() not in _PERSON_NOUNS):
            parts[i] = ":id"
            masked_person = True
        elif (masked_person and re.fullmatch(r"[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*(?:[-_.][A-Za-z0-9]+)+|[0-9]+(?:[-_.][A-Za-z][A-Za-z0-9]*)+", seg)
                and seg.casefold() not in _ROUTE_WORDS
                and not _ROUTE_VERBS.intersection(re.split(r"[-_.]", seg.casefold()))):
            # /users/<id>/<display-name-slug>: the slug is the person's name.
            parts[i] = ":name"
            masked_person = False
        else:
            masked_person = False
    return "/".join(parts)


def minimize_known_resource_path(hostname: str, pathname: str) -> str:
    return mask_person_segments(hostname, _minimize_known_resource_path(hostname, pathname))


def _minimize_known_resource_path(hostname: str, pathname: str) -> str:
    """Hide allowlisted SaaS object IDs while preserving useful route structure.

    Generic sanitization intentionally cannot know that a 15/18-character
    Salesforce ID or a short GitHub issue number is a business-object locator.
    Privacy-first and Context modes therefore mask those known route positions.
    Rich enterprise mode may retain the already-sanitized path plus the separately
    validated resolver locator.
    """
    host = str(hostname or "").strip().lower()
    path = sanitize_pathname(pathname)
    for host_re, path_re, replacement in _TITLE_SLUG_ROUTES:
        if host_re.fullmatch(host):
            path = path_re.sub(replacement, path)

    if host == "docs.google.com":
        return re.sub(
            r"^/(document|spreadsheets|presentation)/d/[^/]+",
            r"/\1/d/:id",
            path,
            count=1,
        )
    if host == "drive.google.com":
        path = re.sub(r"^/file/d/[^/]+", "/file/d/:id", path, count=1)
        return re.sub(r"^(/drive/(?:u/[0-9]+/)?folders/)[^/]+", r"\1:id", path, count=1)
    if host == "github.com":
        return re.sub(
            r"^/([^/]+)/([^/]+)/(pull|issues)/[^/]+",
            r"/\1/\2/\3/:id",
            path,
            count=1,
        )
    if host.endswith(".salesforce.com") or host.endswith(".force.com"):
        return re.sub(
            r"^(/(?:lightning/)?r/[^/]+/)[^/]+",
            r"\1:id",
            path,
            count=1,
        )
    if host.endswith(".atlassian.net"):
        return re.sub(r"^/browse/[^/]+", "/browse/:id", path, count=1)
    if re.fullmatch(r"app(?:-[a-z0-9]{1,20})?\.hubspot\.com", host):
        path = re.sub(r"^/contacts/[^/]+/record/([^/]+)/[^/]+", r"/contacts/:portal/record/\1/:id", path, count=1)
        path = re.sub(r"^/contacts/[^/]+/(contact|company|deal|ticket)/[^/]+", r"/contacts/:portal/\1/:id",
                      path, count=1)
        # Every other HubSpot app route carries the portal ID as its second segment.
        return re.sub(r"^/([a-z-]+)/(?!:portal\b)[^/]+", r"/\1/:portal", path, count=1)
    if host.endswith(".zendesk.com"):
        return re.sub(r"^/agent/tickets/[^/]+", "/agent/tickets/:id", path, count=1)
    if host.endswith(".service-now.com"):
        path = re.sub(r"^(/now/(?:[^/]+/)*record/[^/]+/)[^/]+", r"\1:id", path, count=1)
        # Classic UI wraps the whole legacy URL (incl. sys_id) in params/target/.
        return re.sub(r"/params/target/.*$", "/params/target/:target", path, count=1)
    if host in {"www.notion.so", "notion.so"}:
        # Notion slugs are page titles; keep the route shape only.
        return "/" + "/".join(":page" for part in path.split("/") if part) if path.strip("/") else path
    if host == "app.asana.com":
        path = re.sub(r"^/0/[^/]+/[^/]+", "/0/:project/:id", path, count=1)
        path = re.sub(r"^/1/[^/]+", "/1/:workspace", path, count=1)
        path = re.sub(r"/project/[^/]+", "/project/:project", path)
        return re.sub(r"/task/[^/]+", "/task/:id", path)
    if host in {"outlook.office.com", "outlook.office365.com", "outlook.live.com"}:
        path = re.sub(r"^(/mail/(?:[^/]+/)*?id/)[^/]+", r"\1:id", path, count=1)
        path = re.sub(r"^/mail/deeplink/read/[^/]+", "/mail/deeplink/read/:id", path, count=1)
        path = re.sub(r"^(/calendar/(?:[^/]+/)*?item/)[^/]+", r"\1:id", path, count=1)
        return re.sub(r"^(/calendar/deeplink/[a-z]+/)[^/]+", r"\1:id", path, count=1)
    if host in {"teams.microsoft.com", "teams.cloud.microsoft"}:
        # /l/channel/<thread>/<channel name>: both the ID and the name are masked.
        path = re.sub(r"^/l/(message|channel)/[^/]+(?:/[^/]+)?", r"/l/\1/:thread/:id", path, count=1)
        # chat, meetup-join, team, ... deep links carry IDs/names after the kind.
        return re.sub(r"^/l/(?!message/:thread|channel/:thread)([^/]+)/.*$", r"/l/\1/:id", path, count=1)
    if host == "app.slack.com":
        # Keep only the route shape: thread/user_profile tails carry IDs too.
        return re.sub(r"^/client/[^/]+(?:/[^/]+)?(?:/.*)?$", "/client/:team/:channel", path, count=1)
    if host.endswith(".slack.com"):
        path = re.sub(r"^/archives/[^/]+/[^/]+", "/archives/:channel/:id", path, count=1)
        path = re.sub(r"^/archives/(?!:channel)[^/]+", "/archives/:channel", path, count=1)
        return re.sub(r"^/team/[^/]+", "/team/:user", path, count=1)
    if host in {"www.dropbox.com", "dropbox.com"}:
        # Shared links are capability tokens; /home paths are folder and file names.
        path = re.sub(r"^/(s|sh|scl/f[io])/.+$", r"/\1/:link", path, count=1)
        return re.sub(r"^/home/.+$", "/home/:path", path, count=1)
    if host == "app.box.com" or host.endswith(".app.box.com"):
        path = re.sub(r"^/(s|v)/.+$", r"/\1/:link", path, count=1)
        return re.sub(r"^/(file|folder)/[^/]+", r"/\1/:id", path, count=1)
    if host.endswith(".sharepoint.com") or host in {"onedrive.live.com", "1drv.ms"}:
        # Sharing links (/:w:/g/... or 1drv.ms/w/s!...) end in a capability token,
        # and document-library paths carry user principals, folder and file names.
        # Keep only the route shape and the file extension.
        if host == "1drv.ms":
            return re.sub(r"^(/[a-z])/.+$", r"\1/:link", path, count=1)
        match = re.fullmatch(r"/(:[a-z]:)/([a-z])/.*", path)
        if match:
            return f"/{match.group(1)}/{match.group(2)}/:link"
        parts = [part for part in path.split("/") if part]
        if not parts:
            return path
        scoped = len(parts) >= 2 and parts[0].casefold() in {"sites", "teams", "personal"}
        head = [parts[0].casefold(), ":site"] if scoped else []
        tail = parts[2:] if scoped else parts
        if tail and tail[0].casefold() in {"_layouts", "_api", "_vti_bin"}:
            return "/" + "/".join([*head, *tail])
        ext = ""
        if tail:
            found = re.search(r"\.([A-Za-z0-9]{1,8})$", tail[-1])
            ext = "." + found.group(1).lower() if found else ""
        # Root-site libraries and any other route: keep only the shape.
        return "/" + "/".join([*head, *([":path" + ext] if tail else [])])
    if host == "linear.app":
        return re.sub(
            r"^/([^/]+)/issue/[^/]+",
            r"/\1/issue/:id",
            path,
            count=1,
        )
    return path


def sanitize_url_value(value: str) -> str:
    """Return a URL-like value without query/fragment or secret-like path data.

    Besides ordinary absolute URLs, presentation/export layers sometimes carry a
    schemeless locator such as ``ehr.example/patient/123?token=...``. Treat those
    as structured locators too instead of sending them through prose redaction.
    """
    raw = str(value or "")
    try:
        parsed = urlsplit(raw)
    except Exception:
        parsed = None
    if parsed and parsed.scheme in {"http", "https"} and parsed.netloc:
        return urlunsplit((parsed.scheme, parsed.netloc, sanitize_pathname(parsed.path or "/"), "", ""))
    if raw.startswith("/"):
        return sanitize_pathname(raw)

    clean = raw.split("#", 1)[0].split("?", 1)[0]
    if "/" in clean:
        head, tail = clean.split("/", 1)
        if "." in head and not any(ch.isspace() for ch in head):
            return head + sanitize_pathname("/" + tail)
    return clean


def sanitize_browser_metadata(value: Any, *, key: str = "") -> Any:
    """Recursively sanitize URL-bearing metadata while preserving semantics."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for child_key, child in value.items():
            name = str(child_key)
            low = name.casefold()
            if low == "pathname" and isinstance(child, str):
                out[name] = sanitize_pathname(child)
            elif isinstance(child, str) and ("url" in low or low in {"href", "uri", "origin", "frame_url"}):
                out[name] = sanitize_url_value(child)
            else:
                out[name] = sanitize_browser_metadata(child, key=name)
        return out
    if isinstance(value, list):
        return [sanitize_browser_metadata(item, key=key) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize_browser_metadata(item, key=key) for item in value)
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return sanitize_url_value(value)
    return value


def sanitize_browser_page(page: dict[str, Any] | None) -> dict[str, Any]:
    page = dict(page or {})
    out: dict[str, Any] = {}
    if page.get("origin"):
        out["origin"] = sanitize_url_value(str(page.get("origin")))
    if page.get("hostname"):
        out["hostname"] = str(page.get("hostname") or "").strip().lower()
    out["pathname"] = sanitize_pathname(str(page.get("pathname") or "/"))
    if page.get("title") is not None:
        from .browser_title_privacy import cap_title_text
        out["title"] = cap_title_text(page.get("title"), max_chars=240)
    return out


def _host_pattern_matches(host: str, pattern: str) -> bool:
    # A website entry is a domain ("example.com", "*.example.com" or
    # ".example.com") covering its subdomains, or a regular expression /
    # substring as earlier versions matched it. Either rule excludes, so no
    # entry matches less than it did before. "*.example.com" is not a valid
    # regular expression, and its literal text never occurs in a hostname.
    domain = pattern.strip().casefold().removeprefix("*.").lstrip(".")
    if domain and (host == domain or host.endswith("." + domain)):
        return True
    return _matches_any(host, [pattern])


def host_is_excluded(hostname: str, config: dict[str, Any]) -> bool:
    """Whether a hostname matches the never-record websites list.

    Every capture path (browser extension, desktop recorder, work text) uses
    this one rule, so a website cannot be excluded from one and kept by another.
    """
    host = str(hostname or "").strip().casefold().rstrip(".")
    return bool(host) and any(
        _host_pattern_matches(host, str(pattern))
        for pattern in config.get("excluded_browser_host_patterns") or [] if pattern)


def browser_event_is_excluded(*, app: str, title: str, hostname: str, config: dict[str, Any]) -> bool:
    if private_browser_window(app, title) or personal_chat_surface(app=app, title=title, hostname=hostname):
        return True
    if should_exclude(
        app,
        title,
        config.get("excluded_apps") or [],
        config.get("excluded_title_patterns") or [],
    ):
        return True
    return host_is_excluded(hostname, config)


_URL_TITLE_RE = re.compile(
    r"^(?P<url>(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?::\d+)?(?P<rest>[/?#]\S*)?)"
    r"(?P<suffix>\s+[-\u2013\u2014]\s+.+)?$",
    re.IGNORECASE,
)


def mask_url_shaped_title(title: str, *, minimize: bool = True) -> str:
    """Mask a desktop browser window title that is really the page URL.

    Before a page sets its title, browsers show the URL ("acme.atlassian.net/
    wiki/spaces/HR/pages/123/Plan?x=1 - Google Chrome"). Real titles are kept;
    only a URL with a path, query, fragment or scheme is reduced to host plus
    sanitized (and, unless rich locators are allowed, provider-minimized) path.
    """
    text = str(title or "").strip()
    match = _URL_TITLE_RE.match(text)
    if not match:
        return title
    url = match.group("url")
    has_scheme = url.lower().startswith(("http://", "https://"))
    if not match.group("rest") and not has_scheme:
        return title  # bare host or a file name such as "report.pdf"
    parsed = urlsplit(url if "://" in url else "https://" + url)
    host = (parsed.hostname or "").lower()
    if not host:
        return title
    segments = [p for p in parsed.path.split("/") if p]
    # "ASP.NET/Core" or "Vue.js/Nuxt" are real titles. Without a scheme, require
    # what a browser-shown URL has: a subdomain, a port/query/fragment, or a
    # deeper path.
    if not has_scheme and not (host.count(".") >= 2 or parsed.port or parsed.query or parsed.fragment
                               or len(segments) >= 2):
        return title
    path = sanitize_pathname(parsed.path or "/")
    path = minimize_known_resource_path(host, path) if minimize else mask_person_segments(host, path)
    return host + (path if path != "/" else "") + (match.group("suffix") or "")


def _url_as_title(title: str, hostname: str, pathname: str) -> str:
    """Replace a title that is just the page URL with its hardened host + path.

    Browsers report the raw URL as the tab title until the document sets one
    (always the case for navigation_started). Without this, a URL-shaped title
    would carry the unmasked path, query and fragment past path minimization.
    """
    text = str(title or "").strip()
    host = str(hostname or "").strip().lower()
    if not text or not host:
        return title
    low = text.lower()
    # Chrome shows the URL without scheme and without a leading "www.".
    hosts = {host, host[4:]} if host.startswith("www.") else {host}
    for name in hosts:
        for prefix in ("https://", "http://", ""):
            start = prefix + name
            if not low.startswith(start):
                continue
            rest = low[len(start):]
            # ":" only as a port ("Amazon.com: Headphones" is a real title), and a
            # bare scheme-less host only as the browser writes it (lowercase).
            if (rest[:1] in {"/", "?", "#"} or re.match(r":\d+(?:[/?#]|$)", rest)
                    or (rest == "" and (prefix or text == low))):
                return host + (pathname if pathname and pathname != "/" else "")
    return title


# Bump whenever harden_browser_event or minimize_known_resource_path changes what
# is kept. The local DB migration key includes it, so rows stored before an
# upgrade are re-hardened once with the new rules instead of keeping old leaks.
BROWSER_HARDENING_REVISION = "2026-12-18-r703"


# Personal publishing hosts put the person's name in the subdomain
# (janedoe.substack.com, janedoe.github.io). Organisation tenants
# (acme.atlassian.net, acme.zendesk.com) are business context and are kept.
_PERSONAL_HOST_RE = re.compile(
    r"(?P<label>[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)\.(?P<parent>"
    r"substack\.com|github\.io|gitlab\.io|tumblr\.com|wordpress\.com|blogspot\.com|medium\.com|"
    r"carrd\.co|notion\.site|wixsite\.com|weebly\.com|squarespace\.com|ghost\.io|hashnode\.dev|"
    r"bearblog\.dev|micro\.blog|gumroad\.com|neocities\.org|itch\.io|bandcamp\.com|beehiiv\.com|buttondown\.email)"
)
_PERSONAL_HOST_KEEP = frozenset({"www", "app", "api", "help", "support", "blog", "docs", "status", "pages"})
PERSONAL_HOST_LABEL = "_person"


def mask_personal_host(hostname: str) -> str:
    host = str(hostname or "").strip().lower()
    m = _PERSONAL_HOST_RE.fullmatch(host)
    if not m or m.group("label") in _PERSONAL_HOST_KEEP:
        return host
    return f"{PERSONAL_HOST_LABEL}.{m.group('parent')}"


def _replace_host(text: str, host: str, masked: str) -> str:
    return re.sub(re.escape(host), masked, text, flags=re.IGNORECASE) if text else text


def mask_personal_hosts_in_event(event: dict[str, Any]) -> dict[str, Any]:
    """Hide the person's name in a personal-site hostname (page, titles, link URLs)."""
    meta = event.get("metadata")
    hosts: dict[str, str] = {}
    if isinstance(meta, dict) and isinstance(meta.get("page"), dict):
        host = str(meta["page"].get("hostname") or "").lower()
        if host and mask_personal_host(host) != host:
            hosts[host] = mask_personal_host(host)
    title = str(event.get("window_title") or "")
    for m in re.finditer(r"(?<![\w.-])[a-z0-9][a-z0-9.-]*\.[a-z]{2,}", title.lower()):
        if mask_personal_host(m.group(0)) != m.group(0):
            hosts[m.group(0)] = mask_personal_host(m.group(0))
    if not hosts:
        return event
    e = dict(event)
    for host, masked in hosts.items():
        if e.get("window_title"):
            e["window_title"] = _replace_host(str(e["window_title"]), host, masked)
    if isinstance(meta, dict):
        meta = dict(meta)
        if isinstance(meta.get("page"), dict):
            page = dict(meta["page"])
            for host, masked in hosts.items():
                if str(page.get("hostname") or "").lower() == host:
                    page["hostname"] = masked
                for key in ("title", "surface"):
                    if isinstance(page.get(key), str):
                        page[key] = _replace_host(page[key], host, masked)
            meta["page"] = page
        e["metadata"] = meta
    return e


def _minimize_url(value: str, *, person_only: bool = False) -> str:
    try:
        parsed = urlsplit(value)
    except Exception:
        return value
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return value
    host = parsed.hostname.lower()
    path = (mask_person_segments(host, parsed.path or "/") if person_only
            else minimize_known_resource_path(host, parsed.path or "/"))
    netloc = parsed.netloc
    if mask_personal_host(host) != host:
        netloc = _replace_host(netloc, host, mask_personal_host(host))
    return urlunsplit((parsed.scheme, netloc, path, parsed.query, parsed.fragment))


def minimize_url_fields(value: Any, *, key: str = "", person_only: bool = False) -> Any:
    """Apply known-provider path masking to URL-valued metadata (link targets, frames).

    A link to a Confluence page or HubSpot record carries the same identifiers
    and title slugs as visiting it, so it gets the same masking as the page path.
    ``page`` and ``resource_reference`` are handled separately and left alone.
    """
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for child_key, child in value.items():
            name = str(child_key)
            low = name.casefold()
            if not key and low in {"page", "resource_reference"}:
                out[name] = child
            elif isinstance(child, str) and ("url" in low or low in {"href", "uri", "frame_url"}):
                out[name] = _minimize_url(child, person_only=person_only)
            else:
                out[name] = minimize_url_fields(child, key=name, person_only=person_only)
        return out
    if isinstance(value, list):
        return [minimize_url_fields(item, key=key or "_", person_only=person_only) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")) and not _URL_IN_TEXT_RE.search(value, 1):
        return _minimize_url(value, person_only=person_only)
    if isinstance(value, str) and "http" in value:
        # Link text and labels ("see https://acme.atlassian.net/wiki/...") embed URLs.
        return mask_urls_in_text(value, person_only=person_only)
    return value


def mask_urls_in_text(text: str, *, person_only: bool = False) -> str:
    """Mask every URL inside free text: provider path masking, no query or fragment.

    Covers ``https://...`` URLs and scheme-less ones with a lowercase host and a
    path ("acme.atlassian.net/wiki/..."); "node.js/v18" or "ASP.NET/Core" are left.
    """
    if not text:
        return text

    def one_url(raw: str) -> str:
        url = _minimize_url(raw, person_only=person_only)
        try:
            parsed = urlsplit(url)
        except Exception:
            return url
        if parsed.scheme not in {"http", "https"}:
            return url
        path = sanitize_pathname(parsed.path or "/") if parsed.path else ""
        return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))

    def bare(m: re.Match[str]) -> str:
        host, path = m.group("host"), m.group("path")
        if host.count(".") < 2 and path.strip("/").count("/") < 1:
            return m.group(0)
        return one_url("https://" + host + path)[len("https://"):]

    text = _BARE_URL_IN_TEXT_RE.sub(bare, text)
    if "http" not in text:
        return text
    return _URL_IN_TEXT_RE.sub(lambda m: one_url(m.group(0)), text)


_URL_IN_TEXT_RE = re.compile(r"https?://[^\s\"'<>()\[\]]+")
# Scheme-less URLs ("acme.atlassian.net/wiki/..."): lowercase host and a path.
_BARE_URL_IN_TEXT_RE = re.compile(
    r"(?<![\w@/.:-])(?P<host>(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})(?P<path>/[^\s\"'<>()\[\]]*)")


def _excluded_browser_evidence(event: dict[str, Any], reason: str) -> dict[str, Any]:
    # Reuse the disclosure allowlist at persistence boundaries. In particular,
    # do not retain arbitrary metadata or learn locators from excluded pages.
    safe = excluded_evidence_record(event, reason=reason)
    safe["screenshot_path"] = None
    event_type = safe.get("event_type")
    if isinstance(event_type, str) and event_type.startswith("browser_"):
        safe["metadata"].update(source="browser_extension", action=event_type.removeprefix("browser_"))
    meta = event.get("metadata")
    # Preserve the numeric legacy focus-span timing counter, not text or
    # arbitrary activity metadata from the excluded window.
    if event_type == "focus_span" and isinstance(meta, dict):
        timing = meta.get("time")
        if type(timing) in (int, float) and 0 <= timing < float("inf"):
            safe["metadata"]["time"] = timing
    # Retain only fixed-vocabulary synchronization provenance. Do not
    # manufacture device attestation, copy free-form values, or claim that
    # raw metadata remains after reduction.
    sync = meta.get("gateway_sync") if isinstance(meta, dict) else None
    if isinstance(sync, dict):
        provenance = {}
        if sync.get("source") in ("device_local_projection", "local_privacy_hardened_store"):
            provenance["source"] = sync["source"]
        if sync.get("device_redaction_version") == "device-v1":
            provenance["device_redaction_version"] = "device-v1"
        if type(sync.get("raw_metadata_preserved")) is bool:
            provenance["raw_metadata_preserved"] = False
        if type(sync.get("preview_text_dropped")) is bool:
            provenance["preview_text_dropped"] = sync["preview_text_dropped"]
        if provenance:
            safe["metadata"]["gateway_sync"] = provenance
    privacy = meta.get("privacy") if isinstance(meta, dict) else None
    if isinstance(privacy, dict):
        flags = {key: privacy[key] for key in (
            "typed_values", "clipboard_contents", "url_query", "url_fragment",
            "token_like_path_segments", "business_object_references", "resource_reference_locators",
        ) if key in privacy and isinstance(privacy[key], bool)}
        if flags:
            safe["metadata"]["privacy"] = flags
    return safe


def reharden_synced_browser_event(event: dict[str, Any]) -> dict[str, Any]:
    reason = browser_or_explicit_exclusion_reason(event)
    if reason is not None:
        return _excluded_browser_evidence(event, reason)
    return mask_personal_hosts_in_event(_reharden_synced_browser_event(event))


def _reharden_synced_browser_event(event: dict[str, Any]) -> dict[str, Any]:
    """Re-apply config-free browser masking to an event received from a device.

    The hosted gateway has no device privacy profile, so it cannot re-run
    ``harden_browser_event``. It can still re-apply the parts that need no
    profile: page sanitizing, known-provider path minimization (unless the
    origin device recorded that rich locators were allowed) and URL-shaped
    title replacement. Older devices synced rows hardened by earlier rules;
    this keeps those leaks out of the gateway. Names, emails, phone and identity
    numbers are tokenized again with the current detectors. Resource references and every
    other field are kept as the device sent them. Idempotent.
    """
    meta = event.get("metadata")
    if not isinstance(meta, dict) or not isinstance(meta.get("page"), dict):
        title = event.get("window_title")
        from .browser_utils import is_browser_app
        if title and is_browser_app(str(event.get("app") or "")):
            # Desktop browser window titles carry no profile marker, so only the
            # profile-independent part (query, fragment, token-like segments)
            # applies; devices apply provider masking per profile before upload.
            masked = mask_url_shaped_title(str(title), minimize=False)
            return _protect_personal_details(dict(event, window_title=masked))
        if title:
            # Desktop titles synced by older devices missed later detectors
            # (other-script names, IP addresses, labelled ID numbers). Devices
            # tokenize desktop titles in every profile, so the gateway re-applies
            # only that: the title, never the metadata the device sent.
            protected = _protect_personal_details({"app": event.get("app"), "window_title": title})
            if protected.get("window_title") != title:
                return dict(event, window_title=protected.get("window_title"))
        return event
    e = dict(event)
    reference = meta.get("resource_reference")
    meta = sanitize_browser_metadata(meta)
    if reference is not None:
        meta["resource_reference"] = reference  # kept exactly as the device sent it
    privacy = meta.get("privacy") if isinstance(meta.get("privacy"), dict) else {}
    page = sanitize_browser_page(meta["page"])
    hostname = str(page.get("hostname") or "")
    rich = privacy.get("resource_reference_locators") is True
    if not rich:
        page["pathname"] = minimize_known_resource_path(hostname, str(page.get("pathname") or "/"))
    else:
        # Rich locators keep provider paths, never person identifiers on other sites.
        page["pathname"] = mask_person_segments(hostname, str(page.get("pathname") or "/"))
    path = str(page.get("pathname") or "/")
    if page.get("title"):
        page["title"] = _url_as_title(str(page["title"]), hostname, path)
    if e.get("window_title"):
        e["window_title"] = _url_as_title(str(e["window_title"]), hostname, path)
    meta["page"] = page
    meta = minimize_url_fields(meta, person_only=rich)
    e["metadata"] = meta
    return _protect_personal_details(e)


def _protect_personal_details(event: dict[str, Any]) -> dict[str, Any]:
    """Storage-time tokenization of names, emails, phone and identity numbers.

    Devices apply this before upload, but older devices used fewer detectors
    (no US SSNs, no @handles, no link URLs), so the gateway re-applies it.
    Already-tokenized values are never re-read, so this is idempotent.
    """
    from .browser_title_privacy import protect_titles_at_rest

    return protect_titles_at_rest(event)


def _browser_privacy_flags(references_enabled: bool, locators_enabled: bool) -> dict[str, bool]:
    return {
        "typed_values": False,
        "clipboard_contents": False,
        "url_query": False,
        "url_fragment": False,
        "token_like_path_segments": False,
        "business_object_references": references_enabled,
        "resource_reference_locators": locators_enabled,
    }


def _local_excluded_browser_evidence(
    event: dict[str, Any], reason: str, config: dict[str, Any],
) -> dict[str, Any]:
    safe = _excluded_browser_evidence(event, reason)
    references_enabled = bool(config.get("business_object_references", False))
    locators_enabled = references_enabled and bool(config.get("resource_reference_locators", False))
    safe["metadata"].update(
        source="browser_extension",
        privacy=_browser_privacy_flags(references_enabled, locators_enabled),
    )
    return safe


def harden_browser_event(event: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    reason = browser_or_explicit_exclusion_reason(event)
    if reason is not None:
        return _local_excluded_browser_evidence(event, reason, config)
    return mask_personal_hosts_in_event(_harden_browser_event(event, config))


def _harden_browser_event(event: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Return a safe copy suitable for browser-event persistence.

    Excluded pages retain only structural event/action evidence. Query values,
    fragments and token-like paths are removed even for non-excluded pages.
    Business-object references are separately gated: privacy-first mode drops
    them entirely, context mode keeps only a stable OWG correlation token, and
    rich mode may retain the validated minimal provider locator.

    A live browser request reaches this function with a server-authored base
    ``privacy`` object that does not contain the v0.114 reference-policy fields.
    Persisted rows already hardened by this function do contain those fields. We
    use that server-authored marker only to make local DB re-hardening idempotent;
    a live producer cannot use a prebuilt ``owg:r:…`` token to bypass re-keying.
    """
    e = copy.deepcopy(event)
    meta = sanitize_browser_metadata(e.get("metadata") or {})
    if not isinstance(meta, dict):
        meta = {}

    incoming_privacy = meta.get("privacy") if isinstance(meta.get("privacy"), dict) else {}
    already_persisted = "business_object_references" in incoming_privacy

    raw_reference = meta.pop("resource_reference", None)
    reference = None
    references_enabled = bool(config.get("business_object_references", False))
    locators_enabled = references_enabled and bool(config.get("resource_reference_locators", False))
    if references_enabled:
        reference = normalize_resource_reference(
            raw_reference,
            include_locator=locators_enabled,
            allow_persisted=already_persisted,
        )

    page = sanitize_browser_page(meta.get("page") if isinstance(meta.get("page"), dict) else {})
    title = str(page.get("title") or e.get("window_title") or "")
    hostname = str(page.get("hostname") or "")
    if page and not locators_enabled:
        page["pathname"] = minimize_known_resource_path(hostname, str(page.get("pathname") or "/"))
    elif page:
        # Rich locators keep provider paths, never person identifiers on other sites.
        page["pathname"] = mask_person_segments(hostname, str(page.get("pathname") or "/"))
    meta = minimize_url_fields(meta, person_only=locators_enabled)
    if page:
        hardened_path = str(page.get("pathname") or "/")
        if page.get("title"):
            page["title"] = _url_as_title(str(page["title"]), hostname, hardened_path)
        if e.get("window_title"):
            e["window_title"] = _url_as_title(str(e["window_title"]), hostname, hardened_path)
    excluded = browser_event_is_excluded(
        app=str(e.get("app") or "Browser"),
        title=title,
        hostname=hostname,
        config=config,
    ) or browser_event_is_excluded(
        app=str(e.get("app") or "Browser"),
        title=str(event.get("window_title") or ""),
        hostname=hostname,
        config=config,
    )

    privacy = dict(incoming_privacy)
    privacy.update(_browser_privacy_flags(references_enabled, locators_enabled))

    if excluded:
        return _local_excluded_browser_evidence(event, "never_record_list", config)

    if reference and hostname and reference["host"] != hostname:
        # Browser enrichment observes the currently identified page. A valid
        # reference for another host cannot establish linkage to this event.
        # Do not remember that association in the local resolver either.
        reference = None

    if reference:
        # Exact provider locator stays in a separate local-only lookup. Context
        # mode keeps only the opaque token in canonical evidence.
        remember_normalized_reference(reference, raw_reference)
        meta["resource_reference"] = reference
    if page:
        meta["page"] = page
        e["window_title"] = str(page.get("title") or page.get("hostname") or e.get("window_title") or "")
    meta["privacy"] = privacy
    meta["excluded"] = False
    e["metadata"] = meta
    return e
