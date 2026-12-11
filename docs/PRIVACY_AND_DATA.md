# Privacy and data handling

OpenWorkGraph is designed to collect enough workflow evidence for useful process/context analysis without becoming a screen recorder or keylogger.

This document describes the current v0.114 behavior. It is a technical description of the prototype, not a claim that every future enterprise deployment has the same policy requirements.

## Local-first boundary

### Explicit private-window markers

Browser chrome markers such as Chrome's `(Incognito)` / Swedish and German
`(Inkognito)` and Edge's `InPrivate` are excluded independently of older saved
keyword lists. Detection requires an explicit marker and a browser application
or browser name in the title (for legacy normalized context rows);
ordinary titles about private equity or a brand named Inkognito retain context.
This is a marker-based safeguard, not a claim that every private window on every
platform exposes a detectable title marker.

The same boundary protects retained evidence on local database reads, AI
responses (including Full), hosted projections and exports. It preserves opaque
event/session IDs, timestamps and durations, and removes titles, targets,
resource/file references, clipboard linkage and screenshot paths. It does not
delete or rewrite historical database rows, change access grants, or run a
startup re-scan. Use the existing activity deletion controls when stored history
itself must be removed. New capture and ingest apply the exclusion before those
details can be stored.

The current local server binds to loopback (`127.0.0.1`). Captured event data is stored on the local machine unless the user deliberately exports it or connects OpenWorkGraph to another system.

Loopback binding alone is not treated as authentication. v0.48 adds installation-local capability controls around the local interfaces:

- raw/history/export/control API reads require either an authenticated dashboard session or the installation API capability token
- desktop collector writes are authenticated with the installation API capability
- Streamable-HTTP MCP requires a separate local MCP bearer capability
- the browser sensor proves the local OpenWorkGraph server knows its pairing secret before browser evidence is sent
- browser sensor requests are HMAC-signed with timestamp/nonces so unauthenticated local processes cannot inject arbitrary browser events without the pairing secret
- repeated browser request signatures are rejected to reduce replay

The long-lived API/MCP/pairing secrets are generated locally and stored under the installation auth directory. On POSIX systems OpenWorkGraph attempts to enforce `0700` on the auth directory and `0600` on secret files. On Windows the files inherit the current user's application-data ACLs.

### Dashboard authentication

The dashboard does **not** receive the long-lived API token in its HTML.

The launcher opens the dashboard with a random bootstrap secret in the URL fragment (`#...`). URL fragments are not sent with the initial HTTP request. The dashboard exchanges that launcher-only value for an HttpOnly, SameSite local session cookie and removes the fragment from the visible URL state.

An unauthenticated process can still fetch the non-sensitive dashboard shell, but data-bearing `/v1/*` routes fail closed until the caller presents a valid capability/session.

### Browser server authentication

The browser extension no longer sends rich page/UI evidence merely because something is listening on `127.0.0.1:8787`.

Before an authenticated browser API request, the extension sends a random challenge. Genuine OpenWorkGraph returns an HMAC proof derived from the installation browser-pairing secret. The extension verifies that proof locally before sending the actual event. The event request itself is then HMAC-signed and replay-protected.

Normal standalone installs write a local `browser_extension/pairing.json` credential at runtime before the unpacked extension is used. That file is generated locally and is not part of the repository/release. If automatic pairing is lost, the dashboard can issue a short-lived one-time 8-digit recovery code and the extension popup can pair again. Repeated wrong attempts invalidate the code.

If authentication fails, the extension's existing durable queue retains pending events rather than sending them to an unverified localhost service.

### Derived control labels and application identity

Operational and richer-context projections share the same bounded control-label
guard. A secure flag, password-like structural type, sensitive English or
Swedish control wording, or malformed/oversized label field suppresses the
derived label. A later descriptive field can veto a label but does not supply
a business object for an unrelated leading action. The existing operational
and semantic vocabularies remain distinct; canonical labels describe observed
controls, not verified task completion, authorization or business outcomes.
Raw stored evidence is not rewritten by these projections.

When an observed browser hostname is available, recognized provider domains
must match at a DNS label boundary and take priority over unrelated page-title
mentions. Observed Workspace and Atlassian route families take priority over
contradictory document titles. Unknown work sites remain distinct; older
title-only observations retain their heuristic fallback. A derived surface is
not proof of provider record existence, source ownership or authorization.
These are projection safeguards, not a complete detector of sensitive content
or a replacement for capture exclusions, consent, retention and sharing policy.

## Important threat-model limit

These controls raise the bar substantially over an unauthenticated localhost port and protect against accidental localhost probing, unrelated local services, naive port squatters, misconfigured tools/proxies, and processes that do not possess the installation credentials.

They are **not** intended to protect against malware already running with the same operating-system user privileges. A same-user malicious process may be able to read local credential files, inspect process state, or access other resources owned by that user. Stronger protection against that class of attacker requires operating-system isolation, privilege separation, endpoint security, and/or enterprise deployment controls.

"Local" therefore means local storage/network scope by default; it should not be interpreted as an absolute confidentiality boundary against code already executing as the same user.

## What OpenWorkGraph captures

Current signals include:

- active application/window focus spans
- browser tab activation and navigation when the optional browser sensor is installed
- foreground, engaged, probable-idle and active-input timing
- away spans: time with no keyboard or mouse input for 5 minutes (configurable), or with the screen locked. They are read from the operating system's idle clock, which reports only when the last input happened and never which key was pressed. Away spans stay on this computer and are never sent to an organization Gateway, whatever its policy.
- keypress counts
- global clicks and throttled scrolls
- safe native control identity/label metadata through macOS Accessibility or Windows UI Automation, best effort
- browser semantic events such as interactive clicks, editor/input focus, form submit and control change
- occurrence of copy/paste: copy, cut and paste shortcuts, plus clipboard writes without a shortcut (menu, right-click, drag, apps). Writes are noticed from the OS clipboard change counter, which never exposes contents. A write is never recorded as a paste, and nothing is attributed while you are away.
- derived task/process/effort structures
- for observed coding agents: which allowlisted programs and git/GitHub operations a tool call ran, test pass/fail counts, file types, keyed hashes of file paths, and lines changed. These are derived in memory from the tool's input and output; the command text, paths, file contents and output are never stored (see `docs/NATIVE_AGENT_ADAPTERS.md`, "Tool detail").

## What is deliberately not captured

Normal operation does not store:

- typed text
- individual key identities or key order
- clipboard contents
- password-field values
- selected text
- screenshots or screen recordings by default (full screen capture is a separate opt-in; see Screenshots)
- browser URL query strings or fragments

The keyboard sensor reports counts/timing only.

Native accessibility/UI Automation code deliberately avoids value/text patterns that would expose field contents.

## Experimental browser work-text capture (PR #180, opt-in only)

**This optional feature is disabled by default and remains experimental
until real-browser cross-site privacy and coverage testing is complete.
Do not turn it on for confidential or regulated work without an appropriate
organizational authorization and a security review.** Existing structural
activity recording remains unchanged.

The Privacy tab has separate, individually controlled permissions:

- **Capture visible work text for AI**: when enabled, the paired browser sensor
  observes bounded, currently visible page text and certain editable drafts.
  New snapshots are sent over the paired localhost channel, independently of
  the structural event queue. It is not a keylogger; raw keystroke events,
  clipboard payloads, form-password fields and file bodies are excluded.
- **Allow local AI apps to read saved work text**: a separate grant, which also
  requires the existing master AI-access switch. The local retrieval interface
  is available to local MCP only. It does **not** by itself grant the
  hosted ChatGPT Gateway plugin access to work-text data.
- **Share redacted work content with cloud AI apps**: an additional OFF-by-default
  choice requiring affirmative, versioned acknowledgement. Only browser work text
  captured **after** the opt-in may synchronize to the linked personal account.
  The user must be authorized to share data; accepting OWG's terms does not grant
  that authority. See `docs/CLOUD_WORK_TEXT_SYNC.md`.

Text filtering runs locally before the separate work-text SQLite store is
written. Authentication/banking/payment/health-oriented pages and the existing
Never record website/title filters are blocked; these controls are necessarily
heuristic and **cannot guarantee** removal of every secret, private message,
medical detail or regulated data. Browser private mode is disabled by the
extension manifest. Never use the experimental capture on applications or data
for which you lack authorization to record content.

Only active top-level pages are sampled, at most 4,000 characters per snapshot,
so this does not represent comprehensive retrieval of everything on a webpage.
When capture is disabled, future snapshots are rejected and saved work-text
rows are deleted using SQLite secure deletion and VACUUM, subject to normal
filesystem backup and snapshot limitations. The dashboard's Delete recorded
activity action also deletes work-text snapshots inside the selected time range.
The separate work-text retention setting still defaults to 7 days and does not
follow the main history-retention selector; this should be surfaced more clearly
before general availability. The default retention is 7 days
(maximum 30 days and 500 rows); setting a shorter retention prunes the store.
The recorder's Pause/Stop state also blocks new text snapshots.

Automatic Gateway text synchronization is **disabled by default** on both the
device and the hosted operator. Only after independent cloud opt-in and operator
enablement does the existing authenticated device worker transmit newly captured,
bounded, locally redacted snapshots through a separate content endpoint. The
Gateway enforces personal-actor boundaries, applies another redaction pass,
and retains active cloud content for up to seven days. There is no native-app
text capture or permitted enterprise cloud-content sharing. Offline revocation
has unavoidable network latency; previously delivered model context cannot be
recalled. Cloud storage and legal notices require separate production review.

## Browser-context privacy profiles (v0.114)

Business-object references are a separate optional browser-context layer. They do not turn typed text, clipboard contents, page contents or arbitrary full URLs into capture inputs.

| Profile | Business-object reference | Provider locator | Stored browser path |
|---|---|---|---|
| **Privacy-first** (default) | Off | No | Known Google Docs/Drive, GitHub, Salesforce, Jira, Linear, HubSpot, Zendesk, ServiceNow, Asana, Outlook on the web, Slack and Microsoft Teams object-ID positions are masked to `:id` (HubSpot portal IDs to `:portal`); Notion paths, whose slugs carry page titles, are reduced to `:page` segments. This is deliberately stricter than pre-v0.114 path behavior. |
| **Context** | On | No | Same known object-ID positions are masked; repeated observations can share an installation-keyed `owg:r:…` token. |
| **Rich enterprise** | On | Yes, only after allowlist validation | The ordinary generic URL sanitizer still removes query/fragment/secret-like material; the separately validated minimal locator may be retained for authorized connector resolution. |
| **Custom** | User-selected | User-selected, but only when references are on | Follows the selected switches. |

The initial allowlist recognizes Google Docs/Sheets/Slides/Drive objects, known Gmail conversation routes, GitHub pull requests/issues, Salesforce records, Jira issues, Linear issues, HubSpot CRM records (`app.hubspot.com` and regional `app-*.hubspot.com`; legacy contact/company/deal/ticket routes map to the same record identity), Zendesk agent tickets and ServiceNow workspace records (`/now/.../record/<table>/<sys_id>`; classic `nav_to.do?uri=` links carry the record in the query and are not parsed), Notion pages (`www.notion.so`; only the trailing page ID is kept, never the title slug), Asana tasks (`app.asana.com`), Outlook on the web messages (`outlook.office.com`, `outlook.office365.com`, `outlook.live.com`; item IDs from the path only, never query parameters), Slack channels (`app.slack.com/client/<team>/<channel>`) and message permalinks (`<workspace>.slack.com/archives/<channel>/p<ts>`; message text is never read) and Microsoft Teams message and channel deep links (`teams.microsoft.com/l/message/<thread>/<id>`, `/l/channel/<thread>/<name>`; the channel display name is never kept), and SharePoint/OneDrive for Business Office web documents (`<tenant>.sharepoint.com/.../Doc.aspx`; only the single `sourcedoc` file GUID is read from the query, never file names or other parameters), and OneDrive personal documents (`onedrive.live.com/edit.aspx`; only the single `resid` item ID is read), and Confluence pages (`<site>.atlassian.net/wiki/spaces/<space>/pages/<id>`; only the numeric page ID is kept, never the space key or title), Figma files (file key only), Trello boards and cards (8-character short ID only), Freshdesk tickets and Pipedrive deals, people and organizations (numeric ID only), GitLab merge requests and issues on `gitlab.com` (namespace path and number; self-managed GitLab hosts are not guessed), Azure DevOps work items and pull requests on `dev.azure.com` (organization and number only; project and repository names are not kept), ClickUp tasks (`app.clickup.com/t/<id>`) and monday.com items (item ID only); title slugs are never kept. Equivalent Outlook, Teams and Notion hosts share one fingerprint for the same object. Unknown sites and arbitrary sensitive-looking routes are not guessed; they fall back to ordinary sanitized browser evidence.

### Resource-reference token boundaries

Context mode is intended to support correlation without turning short provider IDs into a reversible local identifier database. v0.114 therefore uses two keyed stages rather than a plain SHA-256 of the provider locator:

1. **Browser durable queue:** before a resource-reference event can enter the extension retry queue, the paired extension HMACs the canonical allowlisted reference with the installation browser-pairing secret. The queue-side `owg:e:…` fingerprint is therefore not recoverable by simply enumerating likely Jira keys, GitHub PR numbers or Linear issue keys and hashing them.
2. **Local event persistence:** at ingest the server independently validates the provider/kind/host and, when present, the locator. It then replaces the browser fingerprint with a different `owg:r:…` HMAC keyed by the installation API secret. The incoming browser fingerprint is not retained in the persisted event.
3. **Rich enterprise validation:** when a locator is present, the server derives the expected browser fingerprint from the validated locator and rejects a conflicting supplied fingerprint before storing anything.

The resulting tokens are stable within one installation while the relevant local capability secrets remain unchanged. Different installations produce different persisted tokens for the same source object. Re-hardening an already persisted token is idempotent.

These keys are local capability secrets under the same threat-model limit described above: this protects against offline dictionary recovery from a copied evidence token, not against malware already able to read the current user's OWG credential files.

### Capture versus disclosure

The profile controls what this browser-context feature may retain locally. It does **not** by itself grant an AI or an organization access to that data. Connected-AI detail, export choices and Gateway sharing remain separate boundaries. An organization may narrow endpoint sharing; it does not make a locally stricter capture choice richer.

Host/title exclusions are applied before an optional Rich enterprise locator can enter the browser retry queue, and the local server applies the same exclusion policy again at ingest. Incognito/private extension operation remains disabled.

The browser sensor version is also checked independently. When the local server observes an older unpacked extension, the dashboard displays **Browser sensor update available** and tells the user to reload it. Ordinary existing capture can continue, but v0.114 resource-reference behavior should not be treated as active until the expected sensor version is running.

### Optional agent-session continuity (v0.109)

Visible agent-session messages are a deliberate exception to the normal no-typed-text capture rule, and only when explicitly enabled by the local user. The feature is **OFF by default**. Turning native observation or a source OFF creates a hard capture boundary: re-enabling starts at the then-current end of the native session files rather than replaying activity from the disabled interval.

- Supported native Claude Code/Codex session files can always be used for privacy-minimized **structural** observation only after the separate native-session sensor is enabled.
- Saving visible user/assistant messages is a second explicit switch. Those messages live in `agent_session_messages`, never in canonical `events`.
- Detected/high-confidence personal details are privacy-hardened before message persistence; name detection remains best effort.
- Hidden reasoning/thinking, raw provider records and tool-result content are not stored as continuity messages. Tool inputs are inspected only transiently to derive the existing allowlisted structural facts.
- Local message retention is independent (30 days by default), connected-AI reads are independently OFF by default, and Gateway sharing is independently OFF by default.
- A connected AI receives saved visible messages only through the grounded handoff boundary after the user enables AI message access. The messages are treated as untrusted observed data, not instructions, policy or authorization.
- Organization sharing requires endpoint opt-in, organization opt-in and dedicated credential scopes. Existing pre-v0.109 device credentials are not silently broadened. Shared transcript rows obey the organization's retention floor at read time and physical cleanup/purge.
- Hosted MCP responses re-apply the same identifier and secret detectors as on-device capture (IBAN, cards, national IDs, birth dates, secrets including short labelled passwords such as "pw: hunter2" (a letters-only value such as "pw: sunshine" counts when it follows "label:" or "label=" and ends the line or sentence; help text such as "Password: required", "password: forgotten" and already-masked "Password: ********" stays readable), wallets, locations, emails) when text is read, using principal-scoped tokens and no device key file. Text stored by devices running older detectors is therefore protected by the current rules when it is served. URLs inside opted-in work text get the same provider-path masking as page titles when captured, when read by a local AI and when synced: query strings and fragments (reset tokens, signatures, session IDs) are removed and secret or person path segments (invite tokens, webhook secrets, `/patients/<id>`) are masked, while ordinary links such as documentation pages stay readable. Search previews are cleaned before they are shortened, so an identifier that straddles the preview cut cannot leak as a fragment. Wherever already-protected text is shortened before later cleaning (the browser extension's 4,000-character work-text limit and 240-character titles, desktop window titles and Outlook subjects read by the collector, the local capture title limit, cloud sync of work text at 1,600 characters, window titles in time allocation, workflow and action labels, task anchors, context-layer labels and hosted goal-context target labels), the cut falls on a word boundary and a partial trailing word is dropped; a single unbroken token longer than the limit is dropped rather than cut. Locally, the AI-context middleware re-redacts every `/v1/` JSON response the same way.

## ChatGPT public plugin data boundary

The public ChatGPT plugin is an optional remote read path. Installing or using the
plugin does not make a local-only OpenWorkGraph installation upload history by
itself. The public plugin can read only privacy-hardened evidence that the endpoint
has separately opted to synchronize to an OpenWorkGraph Gateway.

- Local capture remains independent of the plugin and Gateway.
- OAuth identifies the plugin account; every MCP read is scoped from the validated
  token rather than a model-supplied user, actor, device or organization ID. The
  public profile tool returns a keyed opaque profile ID and may return the OAuth
  provider's `name` and `email` claims when present so users can distinguish connected
  accounts. Raw subject, organization, actor and device identifiers are not returned
  by public evidence tools.
- The plugin is read-only. It cannot create, edit, send or delete records in source
  business systems.
- Repeated-work candidates and workflow alignments are deterministic derived indexes
  over the synchronized evidence. They are navigation aids, not policy, permission,
  productivity scores or semantic ground truth.
- Canonical local evidence may be richer than the synchronized Gateway subset. A
  missing remote result therefore does not prove that the work never occurred.
- Historical behavior never authorizes a current action. When ChatGPT has an
  authorized live connector for the underlying system, OWG evidence should identify
  relevant work/resources and the live connector should supply current state.
- Disconnecting/revoking the plugin stops future plugin reads. Gateway retention and
  deletion remain governed by the configured Gateway lifecycle; disconnecting the
  plugin does not silently delete local history.
- OAuth access tokens and refresh tokens are authentication material and must not be
  stored in canonical OWG evidence or returned by MCP tools.

A public deployment must publish a privacy policy that accurately discloses the
specific synchronized fields, retention period, subprocessors/hosting, account
deletion route, support contact and OAuth identity fields used by that deployment.
This repository document is the technical data contract, not a substitute for the
operator's legally applicable public privacy notice.

## Run memory

History retention ("Don't keep after session", or a number of days) deletes raw evidence. Just before retention removes a session, OpenWorkGraph keeps one small record per run in it, so repeated-workflow and similar-run features still have something to learn from:

- **What a record holds:** the run's hashed family, structural step tokens, the agent's reported end status, timing, approval points, and for agents the work summary: commands, git/gh operations, test outcome, file and line counts, and tokens.
- **What it never holds:** titles, URLs, paths, prompts or tool content. Native session and run identifiers are stored only as keyed hashes, and the key never leaves this computer.
- **When it is kept:**
  - Kept when **retention** removes a session: ephemeral close, expiry, or crash recovery.
  - Deleted when **you** delete a session or a date range: its records go too.
- **Retention and switch:** memory has its own retention (default 90 days) and an on/off switch in History. Turning it off deletes all of it. Since v0.118, the **Keep my history** choice in the Privacy tab sets it together with history retention: **This session only** turns run memory off (keeping nothing after the session), and a number of days keeps run memory for the same number of days.
- **Where it stays:** run memory itself stays on this computer. The Gateway connector can separately synchronize explicitly opted-in visible agent-session messages through their own content channel; that does not synchronize run-memory records.
- **AI access:** MCP reads it only through procedural memory, which requires saved-history AI access to be set to "All saved history".

## Outcome tracking (off by default)

When you turn on "Did agent work hold up?" in History:

- **What is kept:** for a pull request an agent opened (`gh pr create` or a create-pull-request tool), only its host, owner, repository and number. They go to a local watch list keyed to the run, never into stored events, and are never synced.
- **What is contacted:** every 10 minutes your local `gh` CLI (your own login, read-only) is asked for the PR's state and CI result.
- **What each run gets:** a content-free `delivery_outcome`: PRs opened, merged, closed without merge or open, and the CI result.
- **When the link goes:** once the PR is merged or closed with final CI, or after 30 days. Only the outcome counts remain.
- **Errors:** stored as codes (`gh_failed`, `timeout`, `gh_not_found`), never as text.
- **Turning it off:** stops every GitHub call and deletes all stored links. Deleting a session or date range deletes its watches.
- **Before the server sees it:** while tracking is off, hooks still pass a PR reference to the local server with the event, and the server drops it. It exists only in memory and, if delivery is delayed, in the short-lived local agent spool.

## Human work around agent runs

- **During and after each run:** OpenWorkGraph lines up human capture with agent runs in time. It records engaged and away seconds by **app category** (terminal, editor, browser, communication, AI assistant, other). It stores no app names or titles for this. When there is no human evidence in a window, it says so rather than reporting zero.
- **Between Claude Code turns:** the hook compares keyed hashes of the files git reports as changed at the end of a turn and at the start of the next one. The next turn's start records only counts: files changed, how many of them the agent had edited in the last 24 hours, whether HEAD moved, and the gap.
  - **Where the snapshot lives:** in a local state file keyed by the project's hash, for at most 7 days.
  - **When it runs:** only while OpenWorkGraph holds a recording lease. Git runs with its fsmonitor disabled and without taking the index lock.
  - **Turning it off:** `OWG_AGENT_REWORK=0`.

## Screenshots

Screenshots are off until you choose them. OpenWorkGraph aims to keep the most useful evidence locally under your control: structural interaction detail is recorded at Enhanced by default (see [Interaction detail](CAPTURE_DEPTH.md)), and full screen capture with local OCR is one explicit choice away. Recording something locally never shares it: AI access, MCP, Gateway sync and exports keep their own settings.

### Full screen capture (opt-in)

How much to capture is the user's choice. In **Privacy → Full screen capture** (or
`PUT /v1/screen-capture` with `{"mode": "full", "acknowledge": "full-screen-capture-v1"}`)
the desktop recorder saves every connected monitor at native resolution when a window
or document span starts, on each click and scroll, and every `screenshot_interval_seconds`
(default 20, minimum 5) while the span stays open. **Also read text on screen**
(`ocr_enabled`) runs Tesseract on this computer, when installed, and saves the text next to
each image.

- Off by default; turning it on needs the explicit acknowledgement above.
- Deleting a time range, history retention, Discovery purge and a server-side never-record match remove the whole capture: every monitor's image, the manifest and the recognized-text file, not only the first monitor's image stored on the event.
- Images, recognized text and a per-capture manifest (`<id>.json`) stay in the local
  screenshots folder. Events only carry a `screen_capture` summary: capture ids, monitor
  count, OCR status and whether text was recognized. They never carry paths or text.
- Never record lists, private-window markers and Pause still apply. The setting
  hot-reloads, so turning it off stops new captures at the next poll.

## Titles: kept, with sensitive details tokenized (v0.108)

Window and tab titles, button and control labels and URL paths carry most of the context that makes work evidence useful. Before anything is stored, OpenWorkGraph keeps their text and replaces the personal details it detects with stable tokens. The same rule applies to browser tabs and desktop apps.

| Captured | Stored |
|---|---|
| `Re: Contract renewal Q4 - Anna Svensson <anna.svensson@acme.se> - Gmail` | `Re: Contract renewal Q4 - PERSON_x <EMAIL_y> - Gmail` |
| `Erik Lund (DM) - Kinvectum - Slack` | `PERSON_z (DM) - Kinvectum - Slack` |
| `Order 4471-2231 – Call +46 70 123 45 67 - Zendesk` | `Order 4471-2231 – Call PHONE_w - Zendesk` |
| `Patient 19850312-1234 remiss - Journal` | `Patient PERSONNUMMER_v remiss - Journal` |
| `Q4 pipeline - Customer tracker - Google Sheets` | unchanged |
| `Acme Logistics AB \| Account \| Salesforce` | unchanged |

- **Tokenized when detected:** people's names, email addresses, phone numbers, personal identity numbers, IBANs, payment cards, credentials and explicitly labelled personal IDs.
- **Kept:** subjects, document and project names, company and product names, business references (order, invoice, PR numbers), dates and amounts. Known SaaS object-ID positions in browser paths are additionally governed by the v0.114 browser-context profile above.
- **Same person, same token:** tokens are keyed to this installation. Once a name has been seen next to an email address, both map to the same person.
- **Best effort, not a guarantee:** names are recognised from a name lexicon and context cues. Unusual or all-lowercase names can be missed, and a company that is also a surname can be tokenized. Browser events also keep the recognised work surface (Gmail, Salesforce, …) for grouping.
- **Existing data:** after upgrading, evidence stored before v0.108 is updated once in the same way, in checkpointed batches (only rows where a personal detail is found are rewritten). Small histories finish during start-up; a long one continues in the background. Until it finishes, AI context is served as Redacted even if you chose Full, and exports are redacted; Full returns automatically afterwards. Older versions had already cut browser titles down to the site name, and that detail cannot be restored. Rows already sent to an organization Gateway are not changed there.

## Storage-time sensitive-identifier hardening

Before event evidence is written to local persistence, the sensitive-identifier sanitizer pseudonymizes or removes high-confidence values whose literal form is not needed for workflow analysis.

Current classes include:

- Swedish personal identifiers
- Norwegian fødselsnummer, Finnish henkilötunnus (check digits validated) and UK National Insurance numbers
- Chinese resident identity numbers (18 characters, check character validated, also written straight after a CJK label: `身份证号11010519491231002X`) and Korean resident registration numbers (`901010-1234567`) in Korean text or after an RRN label; the same shape elsewhere (`Order 240115-1234567`) is an order number and stays readable
- Singapore NRIC and FIN numbers (`S1234567D`, `F1234567N`) with the check letter validated, so part numbers of the same shape stay readable
- identity, tax and passport numbers named by their label (BSN, PESEL, DNI/NIE, codice fiscale, Steuer-ID, Sozialversicherungsnummer (`12 150785 M 123` is one value), AHV, US ITIN and EIN, Australian ABN, social insurance and French and Spanish social security numbers, kennitala, CPF, Aadhaar, PAN, SIN, TFN, CURP, NRIC, RUT, NHS, Medicare, insurance member, policy and EHIC numbers, passport number, employee, staff and personnel numbers (`Employee ID`, `Anställningsnummer`), identity card numbers (`Personalausweis`, `Ausweisnummer`, `ID card`, `carte d'identité`, `id-kort`), tax ID, driver licence numbers (`Driver's license`, `Körkortsnummer`, `Führerschein`, `Rijbewijs`, `Førerkort`) and similar, also as quoted JSON values such as `"ssn": "123-45-6789"`; vehicle number plates named by their label), and Brazilian CPF numbers with a valid check digit even without a label; dates of birth (`DOB`, `Born`, `born on`, `Date of birth`, `Birthday`, `Geburtstag`, `Födelsedag`, JSON and form keys such as `"dateOfBirth": "1987-03-14"`, `date_of_birth`, `birth_date`, `Född`, `Geboren am`, `Date de naissance`, `Née le`, `Fecha de nacimiento`, `Geboortedatum`, `Syntymäaika`, `Data di nascita`, numeric or with a month name; `Född i Göteborg` and `Born in 1985` stay readable; one birth date gets one token whichever way it is written, except slash dates whose day and month order is unclear such as `03/04/1985`), medical record numbers (`MRN`), vehicle identification numbers (`VIN`) and bank account and routing numbers named by their label (also UK sort codes, `acc`, ABA, BSB, Swedish clearing numbers, `BG 5050-1055` and `PG 90 20 03-0` giro numbers (uppercase, so `PG-13` stays), and a Swedish clearing and account number written together (`Kontonummer 8327-9, 123 456 789-0`, `Kontonr 3300 12 34 56`) and an account number after `Bank: <bank name>`); postal addresses (house number with a street word, Nordic, German and Dutch street names with their number, together with the flat, floor or stairwell written next to them: `Calle Mayor 5, 3º B`, `Mannerheimintie 5 A 7`, `Keizersgracht 123-H`, `Storgatan 5 B 2 tr`, `Flat 2, 14 Baker Street`, `Main Street Apt 4B`, so the postcode after them is protected too), UK postcodes, Nordic postcodes before a town name and US state-and-ZIP codes (a number after `PR`, `issue`, `ticket`, `version` or `page` is not read as a house number); email addresses written as `jane [at] acme [dot] com` or `jane(at)acme.com` get the same token as the plain address; public IP addresses after a network word (`IP`, `from`, `host`, `ssh` and similar) or with a port, IPv6 addresses, MAC addresses, and IMEI, IMSI, ICCID and serial numbers named by their label; the handle in personal profile and payment links (`linkedin.com/in/jane-doe-123`, `paypal.me/janedoe`, `venmo.com/u/…`, `cash.app/$…`, `x.com/janedoe`, `t.me/…`, `youtube.com/@…`) and personal booking and meeting-room links (`calendly.com/jane-doe/30min`, `cal.com/…`, `acme.zoom.us/my/jane.doe`, `whereby.com/…`) while site sections such as `x.com/home` and `linkedin.com/company/…`, `calendly.com/pricing` and code hosts stay readable; Ethereum and Bitcoin wallet addresses (legacy Bitcoin addresses after `wallet`, `BTC` or `address`); seed and recovery phrases, recovery codes and license, product and activation keys after their label; GPS coordinates with a lat/lon label, a hemisphere letter, a location cue or five decimals (`Price 12.5000, 13.2500` stays) (version numbers and private network addresses stay readable)
- Hosted projection: a hyphenated order or reference number (`Order #123-4567890-1234567`) is no longer partly tokenized as a phone number; standalone phone numbers in all formats are still hidden
- Hosted projection: a bare run of digits is labelled a phone number only in a dialable shape (a trunk `0`, a ten-digit North American number or a listed country code); Unix timestamps, round limits and hashes such as `1709561100123` or `1000000000` are labelled as identifiers instead of `PHONE_…`
- Email addresses start with a letter, digit or underscore and end in an alphabetic top-level domain, so wrapping backticks, quotes and braces stay outside the address and `` `jane@acme.com` `` gets the same token as `jane@acme.com`; package version pins (`employee_onboarding@1.0.0`, `react@18.3.1`), `user@192.168.1.1` and code identifiers such as `` `@odata.count` `` are not addresses, and no longer teach a false person alias (`Employee onboarding`)
- Hosted projection: a value after `Bearer` is a credential only when it has a digit or is at least 20 characters long, so prose such as `per bearer fingerprint`, `a bearer authorization token` and `AI bearer credentials` stays readable while JWTs and opaque tokens are still hidden
- Long decimals (`45355.5868055556`, `3.14159265358979`) are measurements, not identifiers or phone numbers, in both the local and the hosted projection; dotted phone numbers with a trunk `0` and at least nine digits (`070.123.45.67`, `08.123.456.78`) are now hidden locally with the same token as the dashed form, while dotted dates (`01.02.2026`) stay readable
- US Social Security numbers in dashed form (`123-45-6789`; never-issued ranges are left alone)
- Dotted account-style names in file names and handles (`payroll_jane.doe_2026.xlsx`, `--author=jane.doe`) when both halves are a known first name and surname; `config.yaml`, `user.service.ts` stay as written
- An initial before a known surname (`J. Smith approved`), unless a capitalised word comes right before the initial (`Vitamin D. Brown rice`) or the surname is an everyday word followed by a lowercase word (`Q. Brown fox`)
- A particle surname after an honorific, even when the surname is unknown (`mevrouw de Vries`, `Herr von Weizsäcker`, `Mme de la Tour`); place names such as `Notre Dame de Paris` stay readable
- A listed given name after `w/` or a mail sign-off (`Mvh, Lotta`, `Thanks,⏎Erik`, `Best,⏎Rose`), on a signature line (`— Johanna`), and account handles after a person cue (`Assignee: dmitri.ivanov`, `Owner = priya.k`, `PR by olle-svensson`; the first part must be a listed given name and the second a listed surname or an initial). `Surname, Given name` only applies on one line, so a sign-off followed by a name on the next line keeps the sign-off word
- A listed given name or surname after a messaging verb (`Ping Björn`, `text Sara`, `Remind Maria`, `Tack Erik`) and the Nordic mail sign-off `/Anders` at the end of a line; `Ask Jeeves` and `/Anders said` stay readable
- Labelled short phone numbers (`phone: 555-0132`, `Tel 123 45 67`, `Fax: 08-123 456`; dates and times after the label stay readable), uppercase `PIN 4821`, Wi-Fi/WLAN passwords without a colon (`Wi-Fi password Sommar2024`), medical record and journal numbers written as `Med. record no. 4455-221` (a value must contain a digit, so `Medical record review` stays readable) and `Reg nr: ABC12D` number plates, including US (`License plate: 7ABC123`), German (`Kennzeichen: B-AB 1234`), French (`Plaque: AB-123-CD`), Spanish (`Matrícula: 1234 BCD`) and Italian (`Targa: AB 123CD`) formats; `Plate: Dinner Plate` stays readable
- Hosted connector output also protects short international numbers with an explicit country code (`+46 8 123 456`, nine digits with the `+`); a bare run of digits still needs ten
- Signed amounts are not read as phone numbers: `+1 234 567` (a `+1` number always has eleven digits) and a thousands-grouped `+12 345 678 SEK` followed by its currency stay readable
- Phone numbers written as an area code and an unbroken subscriber number (`030 12345678`, `089/1234567`) are tokenized; the same digits inside a URL path (`/api/012/3456789/x`) stay readable
- Surnames after German, French, Spanish, Italian, Dutch and Nordic forms of address (`Frau`, `Herrn`, `Mme`, `Monsieur`, `M.` with its dot, `Sr.`, `Sra.`, `Signora`, `Dhr.`, `Mevr.`, and lowercase `mevrouw`, `madame`, `señor`, `fru`, `herr`, `hr.`, `frk.` mid-sentence); a second title after the first is skipped, so `Frau Dr. Schmidt-Weber` tokenizes the surname and keeps `Dr.`; `Size M Blue` and `the hr team` stay readable
- Surnames after Italian, Spanish, Portuguese, Austrian and Czech professional and academic titles written with their dot (`Ing. Bianchi`, `Avv. Verdi`, `Sig.ra Russo`, `Prof.ssa Galli`, `Lic. Zavala`, `Dña.`, `Dra.`, `Mag. Huber`, `Dipl.-Ing.`, `Mgr. Novotná`); without the dot (`Arch Linux`, `Ing Bank`) they are ordinary words
- Reply-quote headers in the mail client's language name the author before the verb (`… Gaëlle Morvan a écrit :`, `… Itziar Etxeberria escribió:`, `… Nunzia Esposito ha scritto:`, `… Iracema Tavares escreveu:`), even when the name is not in the lists; `The Support Team wrote:` stays readable. A greeting or date before `Name <email>` (`Hi, Torvald Kessling <…>`, `On Tue, … <…> wrote:`) stays readable instead of being folded into the name, and an Outlook surname-first display name (`Kessling, Torvald <…>`) is one person on both the local and the hosted path
- In a messaging app's window title, a segment that is only a name (`WhatsApp - Quirin Habermehl`, `(3) Ylvi Brennecke | LinkedIn`, `Signal - …`, `Messenger | …`), also when the name is not in the lists. In Teams, Slack and Discord, where segments also name channels and teams, the segment counts as a person after a `Chat` segment, with a `(Guest)` tag or when it starts with a listed given name (`Chat | Ylvi Brennecke | Microsoft Teams`, `Quirin Habermehl (Guest) | Microsoft Teams`); `Brand Refresh | Microsoft Teams` and `Office Hours - Slack` stay readable. `DM with` is a person cue
- A name in the possessive before a room, calendar or notebook (`Torvald Kessling's Personal Meeting Room`, `Anna's Calendar`, `Quirin Habermehl's Notes`); the room words stay readable, and organisations (`Microsoft's Calendar`) are left alone
- A name next to an HR or recruiting document type, in either order and in file names (`Re: Offer letter - Ylvi Brennecke`, `Onboarding: Quirin Habermehl`, `Ylvi Brennecke - Performance Review 2026`, `Lebenslauf Quirin Habermehl.docx`, `CV_Ylvi_Brennecke.pdf`, `Payslip_Quirin_Habermehl_Nov2026.pdf`), also when the name is not in the lists; templates and processes (`Onboarding: New Hire Checklist`, `Contract Management - SAP`, `Invoice for Acme Corp`) stay readable
- File names of identity documents, signed agreements and photos of one person pseudonymize the name (`Quirin_Habermehl_Passport.pdf`, `passport-ylvi-brennecke.jpg`, `Habermehl_Quirin_ID.png`, `NDA_Quirin_Habermehl_signed.pdf`, `Ylvi_Brennecke_Headshot.jpg`); templates and forms (`Passport_Renewal_Form.pdf`, `NDA_Mutual_Template.docx`, `Headshot_Guidelines_Brand.pdf`, `passport-front-scan.jpg`) stay readable.
- Voice memos and messages (`Voice memo from Ylvi Brennecke`, `Röstmeddelande från …`, `Sprachnachricht von …`), signed agreements and recordings named after one person (`Ylvi Brennecke - Signed NDA.pdf`, `Recording - Quirin Habermehl - 2026-12-10.mp4`) and a two-word name before `'s photo`, `'s headshot` or `'s voicemail` are pseudonymized; `Recording - Sprint Review` and `NDA - Acme Corp` stay readable. A two-word place before `'s photo` (`Golden Gate's photo`) is also hidden: a rare cost of protecting photos of people.
- Deliveries and bookings name their recipient or guest: `Package for`, `Parcel for`, `Paket till`, `Reservation for`, `Table for`, `Booking confirmed for`, `Bokning för`, `Reservierung für`, `Réservation pour`, `Ticket holder:`, `Guest name:`, `Passenger name:`, `Gästnamn:`; companies, rooms and counts after them (`Package for Acme Corp`, `Booking for Conference Room`, `Table for Four People`) stay readable.
- Absence and presence statuses are pseudonymized with the person they describe, because leave can reveal health or family circumstances: `Quirin Habermehl is out of office`, `… is on parental leave`, `… är sjuk idag`, `… har semester`, `… vabbar`, `… ist im Urlaub`, `… est en congé`, `… was last seen 5 min ago`, `Quirin Habermehl (Away)`, `Ylvi Brennecke • Active now`. Teams, desks and systems (`Product Team is out of office`, `Help Desk is away`, `Build Server (Offline)`) stay readable.
- Life events name one person: `Birthday: Name`, `Födelsedag:`, `Name fyller 40 idag`, `Name turns 35 today`, `Name's work anniversary`, `Wedding of A and B`, `Funeral of`, `In loving memory of`, `Till minne av`, `Baby shower for`, `Farewell party for`, `Retirement party for`, `Avtackning för`; products and places in that position (`Product Launch turns 10 today`, `Farewell party for Office Building`, `Birthday: Company Anniversary`) stay readable.
- A full name before a quoted message is pseudonymized as one person, not just its surname: `Ylvi Brennecke commented: Great work!`, `… replied: sounds good`, `… said:`, `… asks:`, `… svarade:`, `… antwortete:`; so are `Note from`, `Sticky note by`, `Anteckning från` and `Notiz von`. Bots and teams (`Release Bot commented:`, `Product Team replied`, `Note from Product Team`) stay readable.
- Employment decisions about one person are pseudonymized: `Exit interview - Ylvi Brennecke`, `Performance improvement plan - …`, `Salary review: …`, `Hiring decision: …`, `Shortlist: …`, `Offer accepted by …`, `Written warning: …`, `Reference for …`, `Quirin Habermehl has resigned`, `… was let go`, `… har sagt upp sig`, `… wurde entlassen`. Templates and non-HR uses (`Exit interview template`, `Salary review process 2026`, `PIP - Python Packages`, `Promotion: Summer Sale`, `Product Team has resigned`) stay readable.
- Personal certificates, permits and letters name their person as a pseudonym: `Doctor's note for Quirin Habermehl`, `Läkarintyg …`, `Medical certificate: …`, `Visa application - …`, `Work permit: …`, `Reference letter for …`, `Termination letter - …`, `Certificate of employment - …`, `Tjänstgöringsintyg …`, `Tax return - … 2025`, `Insurance claim: …`. Guides and topics (`Visa application - Schengen Requirements`, `Insurance claim: Water Damage`, `Tax return - Small Business Guide`, `Work permit: Hot Work Area B`) stay readable.
- Call and recording notices pseudonymize the person: `Ringer Quirin Habermehl…`, `Inkommande samtal: …`, `Eingehender Anruf: …`, `Recording started by Ylvi Brennecke`, `Inspelningen startades av …`, and `Ylvi Brennecke reacted ❤️ to your message`. Bots and unknown callers (`Recording started by Meeting Bot`, `Inkommande samtal: Okänt nummer`, `Release Bot reacted 👍 to your message`) and words like `Dead Ringer Productions` stay readable.
- Default device names pseudonymize their owner: `Quirin's iPhone`, `Ylvi Brennecke's MacBook Pro`, `Ylvi's MacBook Air (2)`, `AirDrop - Quirin's iPad`, `Bluetooth: Quirin's AirPods Pro`. The device must stand alone, and device makers are not owners, so `Apple's iPhone`, `Samsung's Galaxy S24 - Review` and `Apple's iPhone 16 launch event` stay readable.
- Saved files named with spaces pseudonymize their person: `~/Desktop/Quirin Habermehl CV.pdf`, `Ylvi Brennecke Resume 2026.docx`, `Downloads/Quirin Habermehl Passport.jpg`. Role and template names (`Software Engineer Resume.docx`, `Product Manager CV.pdf`, `Modern Professional CV.pdf`) stay readable.
- Ticket reporters and requesters are pseudonymized: `Reported by: Ylvi Brennecke`, `Opened by Quirin Habermehl 3 days ago`, `Raised by …`, `Inlämnad av …`, `Gemeldet von …`, `Refund request from …`, `Access request from …`. Automated reporters (`Reported by: Automated Monitoring`, `Submitted by Automated Monitoring`, `Opened by Release Bot`) and teams stay readable.
- Professional-network notices pseudonymize the person: `People you may know: Ylvi Brennecke`, `… started a new position as CTO`, `Quirin Habermehl followed you`, `… is hiring`, `… började följa dig`, and the network degree beside a name (`Quirin Habermehl • 1st degree connection`, `Ylvi Brennecke • 2nd`). Companies and teams (`Acme Corp is hiring`, `Product Team started following you`, `Engineering Blog • 3rd`) stay readable.
- Paired meeting titles pseudonymize both people with more layouts: `Ylvi Brennecke / Quirin Habermehl - Weekly`, `Ylvi + Quirin: planning`, `Weekly 1:1 Ylvi/Quirin`, `Sync: Ylvi Brennecke / Quirin Habermehl`. A slash between two capitalized topics is no longer read as a `Thanks / Quirin` sign-off, so `Frontend / Backend`, `Sync: Frontend / Design` and `TypeScript / Node` stay readable; teams and topics (`Sales / Marketing - Weekly`, `Weekly 1:1 Design/Engineering`, `Q1 / Q2 planning`) stay readable too.
- Norwegian, Danish and Finnish message notices pseudonymize the sender: `Melding fra Quirin Habermehl`, `Beskjed fra …`, `Besked fra Ylvi Brennecke`, `E-post fra …`, `Viesti henkilöltä …`. Departments (`Besked fra IT-afdelingen`, `Melding fra Kundeservice`) stay readable.
- Care providers are pseudonymized: `Therapist: Ylvi Brennecke`, `Behandlare: …`, `Tandläkare: …`, `Physio - …`, `Doctor: …`, `Arzt: …`, `Nurse: …`, `Förskrivare: …`, `Session with therapist …`, `Prescribed by …`. Clinics, shifts and titles (`Läkare: Vårdcentralen Odenplan`, `Dentist: Folktandvården Sergel`, `Nurse: Night Shift`, `Doctor: Who Season 3`, `Therapist: Online Session`) stay readable.
- School roles, family links and pupil records pseudonymize the person: `Teacher: Ylvi Brennecke`, `Lärare: …`, `Klassföreståndare: …`, `Lehrerin: …`, `Schüler: …`, `Parent of …`, `Förälder till …`, `Grades - …`, `Betyg …`, `Report card: …`, `Absence report for …`, `Frånvaroanmälan …`. Departments, programmes and terms (`Teacher: Mathematics Department`, `Student: Exchange Program`, `Grades - Spring Term`, `Report card: Q3 Results`) stay readable.
- Parties, counsel and personal legal or credit matters pseudonymize the person: `Plaintiff: Ylvi Brennecke`, `Defendant: …`, `Kärande: …`, `Lawyer: …`, `Advokat: …`, `Estate of the late …`, `Dödsbo efter …`, `Power of attorney for …`, `Fullmakt för …`, `Will of …`, `Testamente …`, `Divorce - …`, `Custody agreement …`, `Loan application - …`, `Mortgage application: …`. Organizations, guides and offices (`Defendant: Acme Corp`, `Plaintiff: State of California`, `Estate of Grace Vineyards`, `Divorce - Legal Guide`, `Loan application - Small Business`, `Attorney: District Attorney Office`) stay readable.
- Travel documents pseudonymize the traveller: `Boarding pass - Ylvi Brennecke`, `Boardingkort …`, `E-ticket: …`, `Flight itinerary for …`, `Itinerary - … - SAS`, `Resplan för …`, `Reiseplan für …`, `Check-in: …`. App and help pages (`Boarding pass - Mobile App`, `Check-in - Online Help`, `Itinerary - Day Trip Ideas`, `Itinerary for Rome Weekend`) stay readable.
- Housing, utility and membership records pseudonymize the person: `Lease agreement - Ylvi Brennecke`, `Hyresavtal …`, `Mietvertrag …`, `Electricity bill for …`, `Membership card - …`, `Gym membership: …`, `Medlemskort …`. Plans, tiers and offices (`Membership card - Gold Tier`, `Membership - Premium Plan`, `Phone bill - Family Plan`, `Lease agreement - Office Space`, `Lease - Car Leasing Options`) stay readable.
- Localized chat titles pseudonymize the other person: `Chatt med Quirin Habermehl`, `Chat mit …`, `Unterhaltung mit …`, `Gespräch mit …`, `Conversation avec …`, `Conversación con …`, `Conversazione con …`, `Direktmeddelande: …`. Support desks (`Chatt med Kundtjänst`, `Chat mit dem Support`, `Conversation avec Service Client`) stay readable.
- Delegation and introduction phrases pseudonymize the person: `Å vegne av Ylvi Brennecke`, `Im Auftrag von …`, `De la part de …`, `En nombre de …`, `Delegerad till …`, `Introduced by …`, `Presented by …`. Companies, desks and teams (`Im Auftrag von Acme GmbH`, `De la part de Service Client`, `Presented by Product Team`) stay readable.
- A messenger's own site pages are not chats: `Privacy Policy - Telegram`, `Terms of Service - Signal`, `Help Center - WhatsApp` and `Log In - Messenger`, `Gaming Video | Facebook` and `Business Suite | Facebook` stay readable, while `Quirin Habermehl - Signal` and `WhatsApp - Ylvi Brennecke` are still pseudonymized.
- Localized document owner, editor and sharing fields pseudonymize the person: `Senast redigerad av Quirin Habermehl`, `Ägare: …`, `Besitzer: …`, `Eigentümerin: …`, `Propriétaire: …`, `Geteilt mit …`, `Partagé avec …`, `Compartido con …`. Departments and bots (`Ägare: Ekonomiavdelningen`, `Propriétaire: Service Juridique`, `Redigerad av Release Bot`) stay readable.
- Code-review timelines and commit trailers pseudonymize the person: `Quirin Habermehl pushed 3 commits`, `… force-pushed`, `… opened this pull request`, `… self-assigned this`, `… added the bug label`, `… requested a review`, `Reviewed-by: Ylvi Brennecke`, `Tested-by: …`, `Acked-by: …`. Bots and teams (`GitHub Actions pushed 1 commit`, `Release Bot opened this pull request`, `Reviewed-by: Platform Team`, `Code Owners requested a review`) stay readable.
- Appointment confirmations pseudonymize the person: `Your appointment with Ylvi Brennecke is confirmed`, `Booking confirmed with …`, `Appointment with … - Calendly`, `Bokad tid hos …`, `Tid hos …`, `Besök hos …`, `Termin bei …`, `Cita con …`, `Appuntamento con …`. Businesses and desks (`Appointment with Customer Support`, `Termin bei der Bank`, `Tid hos Folktandvården`, `Besök hos Kundtjänst`) stay readable.
- Payment notices pseudonymize the payer or payee: `You sent $20 to Quirin Habermehl`, `Quirin Habermehl sent you €15`, `Ylvi Brennecke requested $40.00`, `Request from … for $40`, `Überweisung an …`, `Zahlung von …`. Merchants, charities and campaigns (`You sent $20 to Netflix`, `Zahlung von Amazon EU`, `Swish till Röda Korset`, `Paid Search Campaign`) stay readable.
- Chat message headers pseudonymize the author: `Ylvi Brennecke 9:41 AM`, `Quirin Habermehl — Today at 09:41`, `… Igår kl. 14:02`, `Ylvi Brennecke • 2m`, `Quirin Habermehl in #general: deploy done`. Bots, teams and events (`Release Bot 9:41 AM`, `Product Team • 2m`, `Weekly Sync — Today at 10:00`, `Store Hours 9:00 AM`, `Deploy Pipeline in #releases: green`) stay readable.
- A mail thread's sender list that includes the reader pseudonymizes the other senders: `me, Quirin 3`, `Quirin, me (3)`, `Ylvi Brennecke, me 4`, `Quirin Habermehl, Ylvi .. me 7`, `jag, Quirin 3`, `ich, Ylvi 2`. A name already pseudonymized by an earlier rule keeps its token. Lists of folders, teams or services (`Sales, me 3`, `Inbox, me 2`, `GitHub, me 4`) and lists without the reader stay readable.
- Welcomes, birthday wishes and kudos pseudonymize a full name: `Welcome aboard, Ylvi Brennecke!`, `Herzlich willkommen, …`, `Bienvenue …`, `Happy birthday …`, `Say hi to Quirin Habermehl`, `Shoutout to … for the fix`, `Kudos to …`. Products, teams and parties (`Say hi to Copilot`, `Kudos to Platform Team`, `Happy Birthday Party`, `Welcome aboard, New Hires!`, `Bienvenue sur Notion`) stay readable.
- Calendar organizer and participant fields pseudonymize the person in more languages and layouts: `Organizer: Ylvi Brennecke`, `Arrangör: …`, `Organisateur : …`, `Veranstalterin: …`, `Teilnehmer: …`, `Participantes: …`, and lists with role tags (`Invitees: Quirin Habermehl (organizer), Ylvi Brennecke`, `Attendees: … (Organizer), … (Optional)`). `Required:` and `Optional:` read surname-first recipients only when the line carries a separator, address or tag, so `Required: Laptop, Charger` stays readable while `Required: Habermehl, Quirin; Brennecke, Ylvi` is pseudonymized. Teams and events (`Organizer: Platform Team`, `Organizer: Meetup Stockholm`, `Participant: Guest User`) stay readable.
- Birthday and congratulation wishes pseudonymize a single first name too: `Happy birthday Ylvi!`, `Grattis på födelsedagen Quirin!`, `Congrats Ylvi!`, `Congratulations Quirin, well deserved`, `Alles Gute zum Geburtstag …`. Parties, countries and groups (`Happy Birthday Party`, `Grattis Sverige!`, `Congratulations Team!`, `Congrats Everyone`) stay readable, and so does a title-cased item such as `Happy Birthday Song` unless punctuation follows the name.
- Get-well, condolence, farewell and good-luck wishes pseudonymize the person they name, since a get-well wish reveals that someone is ill: `Get well soon Ylvi!`, `Krya på dig Ylvi!`, `Gute Besserung Ylvi!`, `Condolences to Ylvi`, `Farewell Quirin!`, `Lycka till Quirin!`. Title-cased items (`Get Well Soon Card`, `Farewell Party - Friday`, `Good Luck Charlie`) stay readable.
- Gift, delivery, voicemail and offer-letter titles pseudonymize the person: `Gift for Quirin Habermehl`, `Present till Ylvi Brennecke`, `Delivery to Quirin Habermehl`, `Leverans till Ylvi Brennecke`, `Quirin Habermehl left a voicemail`, `Employment Agreement - Quirin Habermehl`, `Offer letter - Quirin Habermehl.pdf`. Audiences and places (`Gift for Mother's Day`, `Gifts for Kids Under 10`, `Delivery to United States`, `Delivery to Home Address`) stay readable.
- Sick leave, parental leave, pregnancy, rehabilitation and care-of-sick-child (VAB) titles pseudonymize the person, including a single first name, because they reveal health data: `Sick leave: Ylvi Brennecke`, `Ylvi Brennecke är sjukskriven`, `Quirin Habermehl (föräldraledig)`, `Quirin Habermehl is pregnant`, `Rehabiliteringsmöte Ylvi Brennecke`, `Ylvi (sick)`, `Quirin vabbar idag`, `Ylvi ist krankgeschrieben`. Policies and agency pages (`Sick Leave Policy - Confluence`, `Parental Leave - Policy Overview`, `VAB - Försäkringskassan`, `Urlaub - Costa Rica`) stay readable.
- Medical-record titles pseudonymize the patient in both local and hosted redaction, whether or not the name is in the name lexicon: `Patient: Ylvi Brennecke`, `Prescription for Ylvi Brennecke`, `Lab results - Quirin Habermehl`, `Provsvar Ylvi Brennecke`, `Remiss - Ylvi Brennecke`, `X-ray - Ylvi Brennecke.jpg`, `MRI report Quirin Habermehl.pdf`, `Vårdplan Ylvi Brennecke`, `Befund - Quirin Habermehl`. Conditions, programs, banks and recipes (`Diagnosis - Kidney Disease`, `Referral Program - Dropbox`, `Überweisung - Deutsche Bank`, `Rezept: Apfel Strudel`) stay readable.
- A child's school and care titles pseudonymize the child, including a single first name in pickups, drop-offs and child appointments: `Förskola - Ylvi Brennecke`, `Frånvaro: Ylvi Brennecke`, `Ylvi Brennecke - Klass 3B`, `Barn: Ylvi Brennecke`, `Parent-teacher conference - Ylvi Brennecke`, `Hämta Ylvi på förskolan`, `Pickup Ylvi from school`, `Utvecklingssamtal Ylvi`, `BVC - Ylvi`, `Vaccination Ylvi 12 mån`. Errands, schedules and school pages (`Hämta Paket på Posten`, `Vaccination Schedule 2027`, `Förskola - Stockholms Stad`, `Klass 3B - Skolplattformen`) stay readable.
- Pay, debt and collection titles pseudonymize the person: `Lön - Ylvi Brennecke`, `Salary: Quirin Habermehl`, `Gehalt Ylvi Brennecke`, `Faktura till Quirin Habermehl`, `Skuld - Ylvi Brennecke`, `Debt collection - Quirin Habermehl`, `Inkasso: Ylvi Brennecke`, `Kronofogden - Quirin Habermehl`. Benchmarks, roles and agencies (`Salary Benchmark - Levels.fyi`, `Salary: Senior Developer`, `Debt - Credit Karma`, `Inkasso - Intrum Justitia`) stay readable.
- Police, court, immigration and social-services titles pseudonymize the person: `Polisanmälan - Ylvi Brennecke`, `Police report - Quirin Habermehl`, `Anzeige gegen Quirin Habermehl`, `Court case: Quirin Habermehl`, `Asylansökan Ylvi Brennecke`, `Migrationsverket - Quirin Habermehl`, `Belastningsregister Ylvi Brennecke`, `Restraining order against Quirin Habermehl`, `Kontaktförbud - Ylvi Brennecke`, `Orosanmälan - Ylvi Brennecke`, `Socialtjänsten - Ylvi Brennecke`. Templates, agency pages and statistics (`Police Report Template`, `Polisanmälan - Polisen.se`, `Migrationsverket - Work Permit`, `Socialtjänsten - Stockholms Stad`) stay readable.
- Union, party, religious, disability and therapy records pseudonymize the person, since they are special-category data: `Fackmedlemskap Quirin Habermehl`, `Gewerkschaftsmitglied Quirin Habermehl`, `Partimedlem: Ylvi Brennecke`, `Baptism - Ylvi Brennecke`, `Konfirmation Ylvi Brennecke`, `Utträde ur Svenska kyrkan - Ylvi Brennecke`, `Handikappintyg Ylvi Brennecke`, `Schwerbehindertenausweis Quirin Habermehl`, `Therapy notes - Ylvi Brennecke`. Organizations and templates (`Fackmedlemskap - Unionen`, `Medlemsansökan - Friskis Svettis`, `Konfirmation - Svenska Kyrkan`, `Dop - Inbjudan Mall`) stay readable.
- A possessive before a health record pseudonymizes the person, even by a first name: `Ylvi's prescription`, `Quirin's diagnosis`, `Ylvi's therapy appointment`, `Join Ylvi's therapy session`, `Quirin Habermehl's therapy notes`, `Quirin Habermehls läkartid`. Companies, days and relatives (`Apple's health app`, `Python's test results`, `Today's lab results`, `Mom's prescription`, `Child's medication`) stay readable.
- Dating-app profiles, matches, likes and dates pseudonymize the person, even by a first name, since they reveal a person's sex life: `Ylvi, 29 - Tinder`, `Quirin, 34 | Hinge`, `Ylvi Brennecke - Grindr`, `You matched with Ylvi!`, `New match: Ylvi`, `Ylvi sent you a like`, `Date with Quirin`, `Dejt med Ylvi`. App pages (`Tinder - Dating App`, `Safety Center - Bumble`, `Date with Destiny - Netflix`) stay readable.
- Shared-location updates pseudonymize the person, even by a first name: `Ylvi is at Home`, `Quirin arrived at Work`, `Ylvi left School`, `Find My - Ylvi`, `Life360 - Quirin`, `Ylvi is 2 km away`, `Ylvi's location`, `Quirin är hemma`, `Ylvi har lämnat skolan`. App pages and idioms (`Find My - Devices`, `Life360 - Family Locator`, `Everything is at Stake`, `Office location`) stay readable.
- A colleague's single first name in a hiring or HR conversation is pseudonymized: `Interview with Ylvi`, `Intervju med Quirin`, `Phone screen - Ylvi`, `Candidate: Ylvi`, `Exit interview - Quirin`, `Lönesamtal Ylvi`, `Performance review: Quirin`, `Feedback for Ylvi`, `1:1 Ylvi`. Without a separator or preposition the head word stays a heading (`Onboarding Checklist`, `Candidate Experience`, `Exit interview Questions`), and companies (`Interview with Microsoft`) stay readable.
- Contact details pseudonymize the person they belong to: a full name beside an address that is already a token (`Ylvi Brennecke, ADDRESS_…, Stockholm`), possessives (`Ylvi's address`, `Ylvi's phone number`, `Quirin's email`), `Adress till Ylvi`, `Telefonnummer till Quirin`, `Kontakt: Quirin Habermehl`, `Ansprechpartner: Quirin Habermehl` and `Ylvi Brennecke - Contact info`. Company and purpose addresses (`Head Office, …`, `Google's address`, `Address for Delivery`, `Kontakt: Kundtjänst`) stay readable.
- Payee and vehicle-owner fields pseudonymize the person: `Payee: Quirin Habermehl`, `Betalningsmottagare: Ylvi Brennecke`, `Fordonsägare: Quirin Habermehl`. Organizations in ownership fields (`Beneficiary: Charity Foundation`, `Landlord: Property Management`, `Hyresvärd: Brf Solgläntan`) stay readable.
- TikTok and Threads profile titles with a handle, and GitHub profiles written name first, pseudonymize both name and handle: `Quirin (@quirin) on TikTok`, `Ylvi Brennecke (@ylvi.b) | Threads`, `Quirin Habermehl (quirinh) · GitHub`. Google Scholar and ResearchGate titles are left to the general rules, since they also carry search queries and paper titles.
- Forwarded and replied applications, calendar replies and join requests pseudonymize the person: `Fwd: Ylvi Brennecke CV`, `Re: Quirin Habermehl application`, `Ylvi Brennecke Resume 2026`, `Quirin Habermehl declined: Weekly sync`, `Ylvi Brennecke would like to join your team`. Roles, programs and generic applications (`Re: Senior Developer application`, `Visa Application`, `Spring Boot Application`, `Declined: Team Lunch`) stay readable.
- Group words are never names: `Everyone liked you`, `Someone mentioned you` and `Date with Friends` stay readable.
- A possessive before a life event pseudonymizes the person, even by a first name: `Ylvi's farewell party`, `Quirin's funeral`, `Ylvi's 40th birthday`, `Ylvi's wedding - Photos`, `Quirin's baby shower`. Companies, countries and relatives (`Apple's birthday event`, `Netflix's wedding`, `Sweden's wedding`, `Mom's birthday`) stay readable.
- Names written in capitals beside an HR or health document word (`CV - QUIRIN HABERMEHL`, `Sick leave: YLVI BRENNECKE`) and lower-case `first-last` or `first_last` names in CV, payslip, contract, passport, prescription or lab-result file names (`ylvi_brennecke_payslip.pdf`, `cv-ylvi-brennecke.pdf`) are pseudonymized. Capitalized headings such as `CV - SOFTWARE ENGINEER`, `CONTRACT - NDA TEMPLATE` and file names such as `my_final_cv.pdf` stay readable.
- Clinic workflow labels after `Patient:` (`Patient: New Registration`, `Patient: Test Patient`, `Patientnamn: Okänd`) stay readable; a name there (`Patient: Holm, Sven`) is still pseudonymized.
- Warning letters, severance agreements and tax returns (`Warning letter – Quirin Habermehl`, `Tax return 2025 for Ylvi Brennecke`, `Deklaration 2025 Ylvi Brennecke`) and lower-case space-separated CV file names (`ylvi brennecke cv.pdf`) pseudonymize the person. Role file names (`senior developer resume.pdf`), templates (`Warning Letter Template`) and Swedish portal titles (`Kronofogden - Mina Sidor`) stay readable.
- Bank statements, divorce papers, wills, powers of attorney, estate inventories, custody papers and birth, marriage or death certificates (`Fullmakt Quirin Habermehl`, `Death certificate - Quirin Habermehl`) pseudonymize the person named. Forms, templates and agency names (`Power of Attorney Form`, `Fullmakt - Skatteverket`) stay readable.
- Diplomas, academic transcripts, grade reports, credit reports and pension statements (`Examensbevis - Ylvi Brennecke`, `Schufa Auskunft Quirin Habermehl`) pseudonymize the person named. University and agency names (`Examensbevis - Lunds Universitet`, `Diploma - Stockholm University`) stay readable.
- A possessive before an HR, pay or legal paper pseudonymizes the person even by a first name (`Quirin's termination letter`, `Ylvi's payslip November 2026`, `Ylvi's CV`). Roles and parties (`The Manager's CV`, `The Candidate's resume`) and companies (`Apple's severance agreement`) stay readable.
- A single first name beside an adult care appointment with a separator or `with` (`Dentist - Quirin`, `Therapy with Ylvi`, `Quirin: dentist 14:00`), a child pickup at school (`Hämta Emil förskola`) and a Swedish sick-status line (`Emil hemma sjuk idag`) is pseudonymized. Service headings (`Online Therapy`, `Doctor Who`, `Physio - Exercises`, `Psykolog Stockholm`) stay readable.
- Welcomes, condolences and personal messages written to one person (`Welcome to the team, Quirin!`, `Beklagar sorgen Ylvi`, `Miss you Quirin`, `Godnatt Ylvi`) pseudonymize the first name. Title-case headings and relatives (`Welcome Back Offer`, `Good Night Moon`, `Love you Mom`, `Welcome Aboard Package`) stay readable.
- A single first name in a statement about a hospital stay, a cancer diagnosis, a dismissal or a death (`Quirin passed away`, `Ylvi är på sjukhuset`, `Quirin got fired`, `Quirin ist verstorben`) is pseudonymized. Relatives and system objects (`Mom is in hospital`, `Webhook got fired`, `Server has died`) stay readable.
- A single first name with a pronoun tag (`Ylvi (she/her)`, `Quirin (han/honom)`) is pseudonymized. Groups and state codes (`Team (they/them)`, `Springfield (IL)`) stay readable.
- Surname-first and initial name forms beside HR and health document words (`Brennecke, Ylvi - Lab Results`, `Q. Habermehl - Payslip`, `Ylvi B. - Termination`, `Quirin H. (sick)`) are pseudonymized; the surname-first form shares the token of the same full name. Departments, companies and places (`Sales, Marketing - Performance Review`, `Acme, Inc - Contract`, `Stockholm, Sweden - Contract`) stay readable.
- Leave requests and HR workflow notifications pseudonymize the person (`Ylvi Brennecke's medical leave`, `Ylvi Brennecke requested sick leave`, `Quirin Habermehl submitted a resignation`, `Timesheet - Quirin Habermehl`), and a leading action verb stays outside the token (`Approve PERSON_…'s leave request`). System messages (`Process has been terminated`, `Timesheet - Week 49`) stay readable.
- Pay rises, promotion cases, compensation reviews, bonus letters and equity grants (`Löneförhöjning - Ylvi Brennecke`, `Promotion case: Quirin Habermehl`) pseudonymize the person. Bare `Promotion`, `Bonus` and `Compensation` headings (`Promotion - Black Friday`) and process pages (`Compensation Review Process`) stay readable.
- Authorship labels (`Prepared by`, `Written by`, `Author:`, `Författare:`, `Erstellt von`, `Upprättad av`) pseudonymize the full name after them, and two full names paired on their own line (`Ylvi Brennecke <> Quirin Habermehl`) are pseudonymized. Teams, systems and places (`Prepared by Finance Team`, `Design Team <> Engineering Team`, `New York <> San Francisco`) stay readable.
- `Talk to`, `Speak with`, `Prata med` and `Sprich mit` pseudonymize the full name after them (`Talk to Ylvi Brennecke about budget`); teams and support desks (`Talk to Sales Team`, `Speak with Customer Service`) stay readable.
- A full name beside a birth year or date, an age, or an already-tokenized phone number, e-mail or personal number (`Quirin Habermehl (born 1988)`, `Ylvi Brennecke f. 1990`, `Ylvi Brennecke, 34 år`, `Ylvi Brennecke - PHONE_…`) is pseudonymized. Product and service rows (`Customer Support - PHONE_…`, `Version History, 12, Main`, `Windows Server, 2019, Datacenter`) stay readable.
- Health, benefits and school portals (1177 Vårdguiden, Journalen, MyChart, Doctolib, Kry, Min Doktor, Försäkringskassan, Vklass, Skolplattformen) pseudonymize the patient, claimant or pupil named beside them (`MyChart - Ylvi Brennecke`, `Termin für Quirin Habermehl`). Portal pages and regions (`MyChart - Test Results`, `1177 Vårdguiden - Region Stockholm`, `Försäkringskassan - Sjukpenning`) stay readable.
- Tenancy and debt party labels (`Mieter:`, `Landlord:`, `Debtor:`, `Gäldenär:`, `Creditor:`, `Guarantor:`, `Borgensman:`) pseudonymize the person named after them; companies (`Landlord: Heimstaden`, `Vermieter: Vonovia`) stay readable.
- A numbered claim, case, ticket, order, invoice or booking followed by a person's name (`Claim #4821 - Ylvi Brennecke`, `Ärende 12345 - Quirin Habermehl`) pseudonymizes the name. Ticket subjects and companies (`Ticket #881 Password Reset`, `Order #10023 - Delivery Delayed`, `Invoice 2026-118 - Acme Corp`) stay readable.
- Web mail titles name the mailbox owner in the segment before the app (`Mail - Ylvi Brennecke - Outlook`, `Re: Budget - Quirin Habermehl - Outlook`, `Ylvi Brennecke (1) - Gmail`); that name is pseudonymized. Shared and team mailboxes and page names (`Mail - Customer Support - Outlook`, `Sent Items - Outlook`, `Project Phoenix - Outlook`) stay readable.
- Identity document titles (passport, ID card, körkort, driving licence, Personalausweis, legitimation, BankID) pseudonymize the holder named beside them (`Passport - Ylvi Brennecke`, `Körkort Quirin Habermehl`). Agency and service pages (`Passport - Polisen`, `BankID - Logga in`, `Körkort - Transportstyrelsen`) stay readable.
- Green cards and citizenship or naturalisation papers (`Green card - Ylvi Brennecke`, `Medborgarskap - Ylvi Brennecke`, `Einbürgerung Quirin Habermehl`) pseudonymize the person; guides and agencies (`Green Card Lottery`, `Medborgarskap - Migrationsverket`) stay readable.
- Court papers, fines and criminal-record extracts (`Court summons - Ylvi Brennecke`, `Stämningsansökan Quirin Habermehl`, `Parkeringsbot Ylvi Brennecke`, `Führungszeugnis Quirin Habermehl`) pseudonymize the party; templates and guides (`Court summons template`, `How to contest a parking fine`) stay readable.
- Recruitment and probation records (`Interview feedback: Ylvi Brennecke`, `Referenstagning Quirin Habermehl`, `Provanställning Ylvi Brennecke`) pseudonymize the candidate, and a listed first name in the Swedish or German genitive before a dismissal, leave, pay or health noun (`Kristians lönesamtal`, `Eriks diagnos`, `Gustavs Kündigung`) is pseudonymized; role nouns (`Chefens uppsägning`, `Bolagets uppsägning`) and newspapers (`Intervju - Dagens Nyheter`) stay readable.
- Booking and order confirmations (`Booking confirmation - Quirin Habermehl`, `Bokningsbekräftelse Ylvi Brennecke`, `Buchungsbestätigung Quirin Habermehl`) pseudonymize the traveller or buyer; carriers and shops (`Buchungsbestätigung Deutsche Bahn`, `Boarding pass British Airways`, `Bokningsbekräftelse - SJ`) stay readable.
- E-signature notices and agreements with one person (`Ylvi Brennecke has signed your document - DocuSign`, `Quirin Habermehl har signerat avtalet`, `Completed: Agreement with Quirin Habermehl`, `Avtal Ylvi Brennecke - Scrive`) pseudonymize the signer; company agreements and templates (`Contract with Deutsche Telekom`, `Avtal Svensk Handel`, `Avtal Mall Hyresrätt`) stay readable.
- Loan, insurance, vehicle and tax papers (`Lånelöfte Ylvi Brennecke`, `Försäkringsbrev Quirin Habermehl`, `Fahrzeugschein Quirin Habermehl`, `W-2 Ylvi Brennecke`) pseudonymize the holder; lenders, insurers and form guides (`Lånelöfte - SBAB`, `Insurance Card - Blue Cross`, `W-2 Form Instructions`) stay readable.
- Celebrations and condolences for one person (`Baby shower - Ylvi Brennecke`, `Kondoleans Quirin Habermehl`, `Gift ideas for Ylvi Brennecke`) and couples on wedding or engagement titles (`Wedding - Anna & Erik`, `Bröllop Anna och Erik`) are pseudonymized; shopping and planning pages (`Wedding Dresses & Suits`, `Bröllop Stockholm och Göteborg`, `Gift Ideas For Men - Amazon`) stay readable.
- Swedish, German and French message, mention, call and connection notices (`Ylvi Brennecke har skickat ett meddelande`, `Quirin Habermehl hat dich erwähnt`, `Ylvi Brennecke t'a envoyé un message`, `Quirin Habermehl ringde`) pseudonymize the sender; companies sending the same notices (`Deutsche Bahn hat dir eine Nachricht gesendet`, `Deutsche Telekom invited you`) stay readable.
- Meals, visits and catch-ups with one person (`Drinks with Quirin Habermehl - Friday`, `Lunch w/ Ylvi Brennecke`, `Mittagessen mit Quirin Habermehl`, `Middag hos Quirin Habermehl`, `Catch up - Quirin Habermehl`) pseudonymize the person; menus, teams and shows (`Drinks: Happy Hour Menu`, `Mittagessen mit Kollegen`, `Catch Up - Netflix`) stay readable.
- Calendar invitations pairing two people (`Invitation: Ylvi Brennecke <> Quirin @ Thu Dec 10, 2026`, `Einladung: Anna und Erik @ Do 10. Dez.`) and full-name pairs joined by and/och/und before a meeting word (`Ylvi Brennecke and Quirin Habermehl 1:1`) pseudonymize both people; team pairs and phrases (`Sales and Marketing sync`, `Black and White Photography Meeting`, `Invitation: Rock and Roll @ Fri`) stay readable.
- Clinical and therapy records (`Session notes - Ylvi Brennecke`, `Patient chart - Quirin Habermehl`, `Behandlungsplan Quirin Habermehl`, `Intake form - Ylvi Brennecke`, `Vaccinationskort Ylvi Brennecke`) pseudonymize the patient; templates and work sessions (`Session Notes - Sprint Planning`, `Befund Normal Werte`, `Intake form - Google Forms`) stay readable.
- Housing applications and moves (`Rental application - Ylvi Brennecke`, `Hyresansökan Ylvi Brennecke`, `Mieterselbstauskunft Quirin Habermehl`, `Flyttanmälan Quirin Habermehl`, `Ummeldung Ylvi Brennecke`) pseudonymize the applicant; forms and offices (`Rental application form - Zillow`, `Flyttanmälan - Skatteverket`, `Ummeldung Berlin Bürgeramt`) stay readable.
- Employment proofs, salary certificates and recommendation or invitation letters (`Anställningsbevis Ylvi Brennecke`, `Arbeitsbescheinigung Quirin Habermehl`, `Letter of recommendation for Ylvi Brennecke`, `Lönebesked Ylvi Brennecke`) pseudonymize the person; agencies, events and templates (`Arbeitsbescheinigung Agentur für Arbeit`, `Invitation letter - Web Summit 2026`) stay readable.
- Thanks sign-offs with a comma (`Thanks, Ylvi`, `Tack, Quirin Habermehl`, `Danke, Ylvi`) pseudonymize the writer in both the local and hosted paths; family words and groups (`Thanks, Mom`, `Best regards, Mom`, `Thank you, Next`, `Thanks, Everyone`) and `Danke Schön` stay readable.
- Chat channel slugs holding a listed given name and surname, or two given names (`#hr-anna-lindqvist`, `#anna-erik`), and a full name owning a room or office (`Ylvi Brennecke's Room`, `Quirin Habermehl's Office Hours`) are pseudonymized; topic channels and shared rooms (`#grace-period`, `#jordan-river`, `#customer-success`, `Mother's Room - Floor 3`) stay readable.
- A listed given name and surname anywhere in a file name, also in CamelCase (`Scan_Erik_Johansson_ID.pdf`, `headshot_anna_lindqvist.png`, `AnnaLindqvist_Resume.docx`), are pseudonymized; ordinary file names (`MarkDown_Guide.pdf`, `jordan_river_map.png`, `PowerPoint_Template.pptx`) stay readable.
- Handles that run a listed given name and surname together with exactly one reading (`@annalindqvist`, `@johnsmith`) are pseudonymized; product, tool and group handles (`@markdown`, `@kubernetes`, `@everyone`, `@dependabot`) stay readable.
- Code-host accounts whose owner splits into a listed given name and surname (`github.com/annalindqvist`, `gitlab.com/erik-johansson/thesis`) pseudonymize the owner; projects and organisations (`github.com/kubernetes/kubernetes`, `github.com/torvalds/linux`, `github.com/settings/profile`) stay readable.
- Approver labels (`Approver: Quirin Habermehl`, `Godkännare: Ylvi Brennecke`, `Attestant: Quirin Habermehl`) pseudonymize the approver like requester and reporter labels.
- IT and HR tickets about one person (`Offboard Quirin Habermehl`, `Create account for Ylvi Brennecke`, `Laptop for Quirin Habermehl`, `New hire: Quirin Habermehl`, `Nyanställd: Ylvi Brennecke`, `PIP for Quirin Habermehl - Jira`) pseudonymize the person; systems and groups (`Access request: Production Database`, `Deactivate Windows Defender`, `Laptop for Students - Best Buy`, `pip install Requests Library`) stay readable.
- Complaints, investigations and incident reports about one person (`Complaint about Ylvi Brennecke`, `Klagomål på Quirin Habermehl`, `Beschwerde über Ylvi Brennecke`, `Utredning Ylvi Brennecke`, `Whistleblower report Quirin Habermehl`) pseudonymize the person; service, system and public topics (`Complaint about Delivery`, `Investigation - Database Outage`, `Harassment Prevention Training`, `Utredning Statens Offentliga`) stay readable.
- Payment reminders and overdue notices (`Mahnung Quirin Habermehl`, `Zahlungserinnerung Ylvi Brennecke`, `Payment reminder for Ylvi Brennecke`, `Påminnelse faktura Quirin Habermehl`) pseudonymize the debtor; templates, services and other reminders (`Mahnung Muster Vorlage`, `Final Notice - Netflix Account`, `Påminnelse Tandläkare Tid`) stay readable.
- Brands and fictional titles that start with an honorific (`Dr. Oetker Pizza`, `Mr. Bean - Netflix`, `Frau Holle - Märchen`, `Dr Martens Boots`, `Mrs. Doubtfire`) stay readable; people after an honorific (`Meeting with Dr. Habermehl`, `Brief an Frau Brennecke`) are still pseudonymized.
- Two-word brands named after a person (`Ralph Lauren Polo`, `Tommy Hilfiger - Jackets`, `Ben & Jerry's Ice Cream`, `Calvin Klein Jeans`) stay readable; the same given names in other people (`Call with Tommy Johansson`, `Chat with Tiffany Lindqvist`) are still pseudonymized.
- Candidate and applicant labels in Swedish, German, French and Spanish (`Kandidat: Quirin Habermehl`, `Bewerber: Ylvi Brennecke`, `Antragsteller: Ylvi Brennecke`) pseudonymize the person; roles and empty states (`Kandidat: Backend Utvecklare`, `Bewerber: Keine Einträge`) stay readable.
- HR and recruiting systems (Workday, Personio, BambooHR, HiBob, Greenhouse, Lever, Ashby, Teamtailor, Recruitee, Workable, SuccessFactors) title a record by the person, so "Quirin Schneider - Workday" is protected when the segment ends in a listed surname. Page names such as "Talent Pool", "Org Chart" or "Job Openings" stay readable.
- Social post and article authors ("Quirin Schneider on LinkedIn: …", "på LinkedIn:", "auf LinkedIn:", "• 3 min read"), Calendly booking pages, Zoom screen-share titles ("…'s screen"), "Geburtstag von …" and absence labels ("Frånvarande:", "Abwesend:") are protected when the name is a listed given name or surname. Company accounts ("Klarna on LinkedIn:") and Calendly pages ("Event Types") stay readable.
- Everyday phrases after strong cues stay readable: "Birthday: Gift Ideas", "Geburtstag: Party Ideen", "Gift for Secret Santa", "Reservation for Party Size", "Dinner with Future Founders", "Bewerber: Neue Stelle", "Recording of Town Hall". "Recording of Anna Hall" is still protected.
- Payment and hosting counterparties are protected: "Sent to …", "You paid …", "Received from …", "Rechnung an …", "Hosted by … - Airbnb", "Värd:" and "Gastgeber:". "Sent to Printer", "Hosted by Vercel" and "Rechnung an Kunden" stay readable.
- Responsibility labels name one person: "Case officer:", "Caseworker:", "Verantwortlich:", "Projektledare:", "Projektleiter:", "Project manager:", "Project lead:" and "Supervisor:". "Supervisor: Night Shift", "Project Lead: Platform Team" and "Projektledare: Ej Tilldelad" stay readable.
- Session partners and event guests are protected after "Rdv avec", "Coaching with", "Lesson with", "Workout with", "Gäst:" and "Speaker:". "Lesson with Python", "Coaching with Purpose" and "Speaker: Bluetooth Settings" stay readable. Podcast episode titles are left alone because they are arbitrary text.
- Swedish and German like and share notifications ("gillar ditt inlägg", "gefällt Ihr Beitrag", "hat eine Datei geteilt") and group chats titled "Name + 2 - Teams" protect the person. "Photoshop gefällt dir" and "Google Docs + 2" stay readable.
- Children's parties and playdates protect the child: "Kalas för …", "Barnkalas hos …", "Playdate with …", "Lekträff med …". School class labels stay readable ("Utvecklingssamtal Klass 3B", "Kalas för Klass 2").
- Address book cards ("Quirin Schneider - Contacts", "– Kontakte", "- Kontakter", "- Google Contacts") are protected when the segment ends in a listed surname. "Edit contact -", "Redigera kontakt -", "Kontaktkarte:", "Contact card:", "Voicemail -" and "Röstbrevlåda -" protect the person after them. "All Contacts" and "Voicemail - Settings" stay readable.
- Photo library people pages ("Quirin Schneider - Photos", "- Google Photos", "People & Pets -", "Personer -", "Memories with …") protect the person. "Photos of …" and "Bilder von …" are left alone because they usually name places and things.
- Travellers and guests are protected after "Passagerare:", "Reisender:", "Fahrgast:", "Gast:", "Biljett för" and "Fahrkarte für". A city that is also a listed surname is read as a destination when it stands alone after a cue ("Flight to Berlin", "Stockholm to London", "Trip to Berlin - Notes"); "Meeting with Anna Berlin" is still protected.
- A city that is also a listed surname, followed by a place or team noun, names a unit: "Sync with London team" and "Call with Berlin office" stay readable, while "Sync with Anna London" is protected.
- Newspapers and magazines named after cities or surnames stay readable after a cue ("Message from Washington Post", "Email from Boston Globe", "Email from Wall Street Journal"). A listed given name keeps the person protected ("Call with Anna Post", "Email from Emily Post").
- Two unlisted words ending in a publication noun also stay readable: "Email from Financial Times", "Email from Svenska Dagbladet", "Newsletter from Irish Independent".
- Banks, consultancies and law firms named after their founders stay readable ("Call with Morgan Stanley", "Meeting with Ernst & Young", "Email from Mannheimer Swartling"). Firm names that are also ordinary personal names ("Edward Jones", "Roland Berger") stay protected, because a real person with that name is more costly to leak.
- Two unlisted words ending in an organisation noun name a body, not a person: "Lunch with Nobel Committee", "Email from Nobel Prize", "Meeting with Acme Foundation". Committee, prize and award nouns joined the organisation list.
- Product tier words (Plus, Premium, Creative) are not names, so "Email from Duolingo Plus" and "Email from Adobe Creative Cloud" stay readable.
- Greetings keep the courtesy title readable: "Hallo Herr …", "Liebe Frau …" and "Dear Mr. …" protect the name only. German court captions ("Habermehl ./. Brennecke - Klage") protect both private parties; companies (GmbH, AG) and public bodies ("Stadt München", "Finanzamt") stay readable. "Bäste …", "Klient(in):" and "Mandant(in):" protect the person after them.
- Swedish, German and French meeting notices protect the participant: "(Värd)", "(Organisatör)", "(Veranstalter)" tags, "delar sin skärm", "teilt den Bildschirm", "lämnade mötet", "hat die Besprechung verlassen", "Habermehls Zoom-möte" and "Besprechungsraum von …". Room names with a tag ("Rum Stora (Värd)") stay readable.
- Share and edit notices protect the person: "… shared "Budget" with you", "… hat "Budget" für Sie freigegeben", "… edited Budget 2026", "… hat Budget bearbeitet", and a quoted title followed by "by", "av" or "von" (""Budget" by …"). "Photos Edited Today", ""Budget" by Finance Team" and "Adobe Premiere edited Clip" stay readable.
- Swedish and German issue-tracker notices protect the actor: "uppdaterade beskrivningen", "stängde ärendet", "hat das Ticket erstellt", "hat die Aufgabe geschlossen". Automation accounts ("Jira Automation hat das Ticket erstellt") stay readable.
- Marketplace parties are protected: "Säljare:", "Köpare:", "Verkäufer:", "Käufer:", "Seller:", "Buyer:", "Meddelande från … - Blocket", "Nachricht von … - Kleinanzeigen", "Annons av", "Anzeige von", "Listing by". Shops and placeholders ("Säljare: Elgiganten", "Seller: Top Rated", "Seller: Private Person") stay readable.
- German medical records name the patient: "Laborwerte …", "Laborbefund …", "Patientenakte …", "Überweisung für …". Recipes and vaccine names ("Rezept für Spaghetti Bolognese", "Impfung Gegen Grippe") are left alone because a two-word dish or vaccine looks like a name.
- Two unlisted capitalised words after a cue stay readable when both are everyday title words from the curated `server/name_lexicon/common_title_words.txt` (English, Swedish and German): "Message from Spring Sale", "Meeting with Holiday Party", "Seller: Spring Sale". Listed first names never count as everyday words, so "Priya Green" and "Summer Winter" stay protected.
- The same applies when the first word is a listed surname that is also an everyday word and no courtesy title precedes it: "Meeting with Black Friday", "Call with Winter Sale". "Call with Jack Black", "Email from Anna Winter", "Meeting with Mr Winter" and a lone "Call with Winter" stay protected.
- File names that put the surname first ("Lindqvist_Anna_Zeugnis.pdf") and folders named after a listed person ("Clients/Anna Lindqvist/Contract.docx", "OneDrive - Acme/Anna Lindqvist - Personal") are protected; everyday file and folder names ("Marketing_Plan_Final.pdf", "Project Files", "Marketing Team") stay readable.
- A single everyday folder name next to a person-named folder ("/Music/Anna Lindqvist/", "Anna Lindqvist/Design") stays readable instead of being treated as the other half of a name pair; a listed given name there ("/Clients/Anna Lindqvist/Marco/") is still protected.
- An open message whose subject is a pair of everyday words that are also surnames ("Re: Green Field", "Re: Black Friday", "Green Field - Outlook") stays readable; listed surnames that are not everyday words ("Re: Berg Report", "Invoice from Lindqvist") and a courtesy title before the words ("Mr Black") are still protected.
- German and Swedish chat notices about a participant leaving or joining a channel or group, sending a photo, going online or being unavailable ("hat den Kanal verlassen", "hat ein Foto gesendet", "ist jetzt online", "är inte tillgänglig", "lade till dig i gruppen", "hat dich zur Gruppe hinzugefügt") protect the name before them, as their English forms already did; "Neues Feature ist jetzt online" stays readable.
- Invitation senders ("Einladung von", "inbjudan från", "Invitation from") and German and Swedish notices about invitations, comments, assigned tasks and access requests ("hat Sie zu einer Besprechung eingeladen", "hat Q3-Plan kommentiert", "tilldelade dig en uppgift", "bittet um Zugriff", "begär åtkomst") protect the name; Swedish and German public bodies after a cue ("Möte med Lunds Kommun", "Region Skåne", "Malmö Stad", "Stadt Köln") stay readable.
- German and Swedish social notices ("hat eine Nachricht hinterlassen", "hat auf deine Nachricht reagiert", "delade ditt inlägg", "hat Ihr Profil angesehen", "har besökt din profil", "gratuliert dir", "hat heute Geburtstag", "fyller år idag") protect the name before them; "Das Team gratuliert dir" stays readable.
- German and Swedish assignee fields ("Bearbeiter:", "Sachbearbeiterin:", "Zuständig:", "Zugewiesen an", "Tilldelad till") protect the name after them; authorities and teams there ("Finanzamt Köln", "Amtsgericht München", "Solna Tingsrätt", "Första Linjen", "Support Team") stay readable.
- Vipps and MobilePay transfers, received-money notices with the amount ("Du har fått 200 kr från …", "You received $25.00 from …"), "Elternbrief für" and German guardian fields ("Erziehungsberechtigte:", "Sorgeberechtigter:") protect the name; "Vipps til Rema 1000", "Swish Företag" and "Elternbrief für Klasse 4b" stay readable.
- German reservations and parcels ("Reservierung auf den Namen", "Paket an", "Sendung für") and German and Swedish driver and host phrases ("Dein Fahrer", "Ihr Gastgeber", "Din värd", "Your host") protect the name; "Ihr Gastgeber hat geantwortet", "Paket an DHL Packstation" and "Din värd Stockholm Apartments" stay readable.
- Expense and travel claims ("Reisekostenabrechnung", "Spesenabrechnung", "Reseräkning", "Expense claim") protect the person they belong to, keeping a trailing month readable ("Reisekostenabrechnung PERSON_… März"); a trip between cities ("Reseräkning Stockholm Göteborg") stays readable.
- German meeting owners and calls ("Quirin Habermehls Zoom-Meeting", "Ylvi Brenneckes Kalender", "Zoom-Meeting von …", "Personal Meeting Room of …", "Anruf mit …", "Telefonat mit …") protect the name; "Google Kalender", "Anruf mit Support Team" and "Anruf mit Deutsche Bank" stay readable.
- A person's library, wishlist, playlist or watchlist ("Quirin Habermehl's Wishlist") and Swedish or German device names without an apostrophe ("Quirin Habermehls iPhone") protect the name; shops in the genitive ("Apple Stores iPhone", "Media Markts iPhone") stay readable.
- Lab results, dental appointments and therapy records ("Laborergebnis", "Termin Zahnarzt", "Tandläkartid", "Physiotherapie", "Sjukgymnastik", "Psykoterapi") protect the patient named after them; clinics and places there ("Physiotherapie Berlin Mitte", "Physiotherapie Praxis Müller", "Psychotherapie Ausbildung Berlin") stay readable.
- Thanks with a time phrase ("Tack för senast, …", "Tack för idag, …", "Danke für heute, …") protects the full name after it, as plain "Tack," and "Danke," already did; "Tack för senast, Hela Teamet" stays readable.
- Visits ("Besök av …", "Besuch von …") protect the visitor; Swedish to-do verbs ("Hämta Anna på förskolan", "Träffa Erik Berg", "Mejla Lindqvist") protect listed names only, so "Träffa Svenska Kyrkan" and "Hämta Barnen Förskolan" stay readable.
- English to-do verbs ("Email Anna Lindqvist", "Intro Anna Lindqvist to Erik Berg", "Thank Lindqvist") protect listed names; everyday task titles after them ("Email Address Verification", "Intro Video Script", "Email Summer Sale") stay readable.
- School portals and records (Sdui, WebUntis, Schulmanager, "Omdöme", "Klassenbuch", "Åtgärdsprogram", "Förderplan") protect the pupil, also when a class follows ("Utvecklingssamtal PERSON_… åk 4"); school subjects ("Omdöme Svenska Matematik") and class names ("Klassenbuch Klasse 4b") stay readable.
- A class in brackets between the pupil and the portal ("Quirin Habermehl (åk 4) - Unikum", "… (Klasse 4b) - Sdui") no longer hides the name from the portal rule.
- Inquiries, customer fields and callback requests ("Anfrage von …", "Förfrågan från …", "Kunde: …", "Rückrufbitte …", "Rückruf an …", "Återkoppling till …") protect the person; companies and teams there ("Kunde: Deutsche Telekom", "Förfrågan från Skatteverket", "Återkoppling till Ledningsgruppen") and a product recall ("Rückruf Produkt Serie") stay readable.
- Purchase contracts and guarantees ("Kaufvertrag", "Köpekontrakt", "Purchase agreement", "Bürgschaft") protect the party; the home or object in a contract title ("Mietvertrag Wohnung Berlin", "Hyresavtal Lägenhet Stockholm", "Köpekontrakt Villa Solbacken") stays readable.
- Tax assessments and benefit records ("Steuerbescheid", "Slutskattebesked", "Föräldrapenning", "Elterngeld Antrag", "Kindergeld", "Bostadsbidrag", "Wohngeldantrag", "Sjukpenning") protect the person; agency and rules pages ("Föräldrapenning Försäkringskassan Regler", "Elterngeld Rechner Online") stay readable.
- Message senders and recipients in German, Swedish, French and Spanish ("E-Mail von …", "Nachricht an …", "Antwort an …", "Svar till …", "Utkast till …", "Vidarebefordra till …", "Nouveau message de …", "Nuevo mensaje de …") protect the person; a listed given name before a staff noun ("Meddelande till Alla Medarbetare", "Nachricht an Alle Mitarbeiter") is not read as a full name.
- Funerals and baptisms protect the person: "Taufe von …", "Beerdigung von …", "Begravning för …" and "Trauerfeier für …" cover any name, and bare "Begravning", "Beerdigung", "Trauerfeier", "Taufe" or "Dop" cover listed names; practical pages ("Beerdigung Kosten Übersicht", "Begravning Information Kyrkan", "Trauerfeier Ablauf Musik") stay readable.
- A household named by its surname in German, Swedish, French or Spanish ("Familie Müller", "Familjen Lindqvist", "Hos familjen Berg", "Bei Familie Schneider") is protected; English "Family …" stays readable because it mostly names products ("Family Guy", "Family Link"), and so do family plans ("Familjen Semester", "Familie Urlaub Planung").
- A person's team library, board, whiteboard, canvas, drafts or personal space ("Quirin Habermehl's Miro board", "Personal space - …", "Persönlicher Bereich - …", "Personligt utrymme - …") and recordings ("Recording by …", "Aufnahme von …", "Inspelning av …") protect the name; "Today's Board" and "Recording by Zoom Cloud" stay readable.
- Absence notices protect the person: auto-replies ("Automatische Antwort:", "Automatic reply:", "Autosvar:", "Abwesenheitsnotiz:"), a status after the name ("… OOO", "… WFH", "… ledig", "… sjuk", "… krank", "… ist nicht im Büro") and, for listed names, leave words before it ("Urlaub Thomas Schneider", "Semester Anna Lindqvist"); trip plans ("Urlaub Mallorca Planung", "Semester Grekland Kreta") and groups ("Hela Teamet ledig") stay readable.
- Orders and addresses protect the recipient: "Bestellung für …", "Order for …", "Beställning för …", "Gutschein für …", "Presentkort till …", "Versand an …" and address labels ("Lieferadresse:", "Rechnungsadresse:", "Leveransadress:", "Faktureringsadress:"); delivery points and offices ("Versand an Packstation Berlin", "Beställning för Kontoret Stockholm") and ordinary orders ("Order for Office Supplies", "Gutschein für Amazon Prime") stay readable.
- Prescriptions protect listed patients ("Rezept für Thomas Schneider", "E-Rezept für …", "Recept för Anna Lindqvist", "Prescription for …"); recipes ("Rezept für Apfel Strudel", "Rezept für Wiener Schnitzel", "Recept för Saffransbullar Lucia") stay readable.
- Onboarding, references, salary talks and probation protect the person ("Einarbeitung …", "Introduktion …", "Referenz …", "Referens …", "Gehaltsverhandlung …", "Löneförhandling …", "Lönesamtal …", "Probezeit …"); guides and groups ("Probezeit Regelung Übersicht", "Referenz Kunden Liste", "Gehaltsverhandlung Tipps Tricks", "Introduktion Nya Medarbetare") stay readable.
- Travel and celebrations protect the person: "Hochzeit von …", "Wedding of …", "Farewell for …", "Avtackning av …", "Abholung von …" for any name, and for listed names "Flug für …", "Flyg för …", "Hotel für …", "Tågbiljett för …", "Hochzeit …", "Bröllop …", "Farewell …"; routes, venues and events ("Flug für Frankfurt München", "Flight for London Heathrow", "Ticket für Champions League", "Hochzeit Location Ideen") stay readable.
- Viewings, handovers, sublets and car or home insurance protect the person ("Besichtigung mit …", "Visning med …", "Viewing with …", "Übergabe an …", "Tid med …", "Nachmieter …", "Untermietvertrag …", "Andrahandskontrakt …", "Bilförsäkring …", "Kfz-Versicherung …"); agents, searches and comparisons ("Viewing with Estate Agent", "Nachmieter Gesucht Berlin", "Bilförsäkring Jämförelse Pris", "Übergabe an Hausverwaltung Müller") stay readable.
- Social post titles protect the author when a quoted caption follows (`… on Instagram: "…"`, `… on X: “…”`, `… på Facebook: "…"`); unquoted headings ("Best Practices on LinkedIn: Tips") stay readable.
- Debits, credits, loans and debts protect the person ("Lastschrift …", "Gutschrift von …", "Darlehen …", "Schulden …", "Skuldebrev …", "Loan agreement …"); utilities, banks and guides ("Lastschrift Stadtwerke München", "Darlehen Sparkasse Köln", "Darlehen Zinsen Vergleich", "Schulden Bund Länder") stay readable.
- Supervisors, theses, exams and tutoring protect the person: "Betreuer: …", "Doktorvater …", "Tutor: …" for any name, and for listed names "Masterarbeit …", "Examensarbete …", "Thesis …", "Klausur …", "Tentamen …", "Nachhilfe …"; topics and chairs ("Klausur Lineare Algebra", "Masterarbeit Erneuerbare Energien", "Betreuer: Lehrstuhl Informatik") stay readable.
- Blood tests and doctor appointments protect the patient ("Blutwerte …", "Blutbild …", "Blodprov …", "Doctor appointment …"), and for listed names vaccinations, scans and family doctors ("Impfung …", "Vaccinering …", "MRT …", "Kinderarzt …", "Barnläkare …", "Hausarzt …"); campaigns and clinics ("Impfung Grippe Herbst", "Vaccination Covid Booster", "Hausarzt Notdienst Wochenende", "Barnläkare Akuten Solna") stay readable.
- Training partners, coaches and club memberships protect the person ("Training mit …", "Träning med …", "Padel med …", "Golf mit …", "Trainer: …", "Tränare: …", "Coach: …", "Mitgliedsantrag …", "Medlemsansökan …"); tools, topics and clubs ("Training with Power BI", "Coach: Agile Teams", "Trainer: Excel Grundlagen", "Mitgliedsantrag Sportverein Download", "Träning med Personlig Tränare") stay readable.
- An initial and surname after a person cue are protected even when the surname is not listed ("Dear Q. Habermehl", "Möte med Q. Habermehl", "Bestellung für Q. Habermehl", "Dear A. Lindqvist"); generic words ("Dear A. Customer", "Möte med A. Team") and phrases ("Meeting with Q. Brown fox") stay readable.
- Birth dates after "geb." are protected like other birth-date labels, and a surname-first name before a birth date gets the same token as the first-last form ("Habermehl, Quirin (geb. 12.03.1985)", "Brennecke, Ylvi född 1990"); registration certificates ("Meldebescheinigung …") protect the person, while appointments and driving tests ("Meldebescheinigung Bürgeramt Termin", "Körkort Teori Prov") stay readable.
- Childcare settling-in, places, school enrolment, parent talks and pick-up permissions protect the child ("Eingewöhnung …", "Inskolning …", "Kita-Platz …", "Förskoleplats …", "Schulanmeldung …", "Elterngespräch …", "Abholberechtigung …"), also after the institution ("Krankmeldung Schule …", "Sjukanmälan Förskolan …"); searches, queues and preparation ("Kita-Platz Suche München", "Förskoleplats Kö Stockholm", "Elterngespräch Vorbereitung Fragen") stay readable.
- Mixed-language meetings and office hours protect the person ("Meeting mit …", "Call med …", "Sync mit …", "Jour Fixe mit …", "Abstimmung mit …", "Lunch mit …", "Sprechstunde …", "Mottagning …"); tools, groups, offices and times ("Sync mit Google Drive", "Call mit Microsoft Teams", "Meeting med Ledningsgruppen", "Termin bei Bürgeramt Mitte", "Sprechstunde Dienstag Nachmittag") stay readable.
- Deputies, successors and signature marks protect the person ("Vertretung für …", "In Vertretung …", "Stellvertretung …", "Vikarie för …", "Cover for …", "Übergabe von …", "Nachfolge …", "Efterträdare …", "i.V. …", "i.A. …", "gez. …", "ppa. …"); plans, roles and things ("Vertretungsplan Woche", "Vertretung für Lehrkraft Mathe", "Cover for Annual Report", "Nachfolge Planung Prozess", "Stellvertretung Geschäftsführung") stay readable.
- Applications and applicant tracking records protect the candidate ("Application: …", "Bewerbung: …", "Ansökan: …", "Bewerbung von …", "Personligt brev …", and an unlisted two-word name in Greenhouse, Lever, Ashby, Teamtailor, Recruitee or Workable: "Quirin Habermehl - Workable"); jobs, plans and pages ("Job Application: Senior Developer", "Backend Developer - Workable", "Talent Pool - Teamtailor", "Dear Hiring Manager") stay readable.
- Invoices and receipts from listed people protect the sender ("Faktura från Anna Lindqvist", "Rechnung von Thomas Schneider", "Invoice from …", "Receipt from …"); companies ("Rechnung von Telekom Deutschland", "Invoice from Stripe Payments", "Faktura från Fortum Värme") stay readable.
- Norwegian and Danish invoices, invitations and meals protect the person ("Faktura til …", "Regning til …", "Invitasjon fra …", "Invitation fra …", "Lunsj med …", "Frokost med …", "Middag med …"); companies, councils and groups ("Faktura til Equinor ASA", "Regning til Oslo Kommune", "Middag med Familien", "Kaffe med Teamet") stay readable.
- Norwegian and Danish HR records protect the person ("Arbeidsavtale …", "Ansættelseskontrakt …", "Lønnsslipp …", "Lønseddel …", "Sykemelding …", "Sygemelding …", "Oppsigelse …", "Medarbeidersamtale …", "Attest …", "Vitnemål …", "Foreldrepermisjon …", "Barselsorlov …"); templates and guides ("Arbeidsavtale Mal Norsk", "Sykemelding Regler Arbeidsgiver", "Barselsorlov Regler Danmark", "Vitnemål Videregående Skole") stay readable.
- Finnish HR records protect the person ("Työsopimus …", "Palkkalaskelma …", "Sairauslomatodistus …", "Irtisanominen …", "Kehityskeskustelu …", "Työtodistus …"); templates and guides ("Työsopimus Malli Pohja", "Kehityskeskustelu Kysymykset Lista") stay readable.
- Dutch, French and Spanish HR records protect the person ("Arbeidscontract …", "Loonstrook …", "Ziekmelding …", "Ontslag …", "Functioneringsgesprek …", "Contrat de travail …", "Fiche de paie …", "Licenciement …", "Entretien annuel …", "Contrato de trabajo …", "Nómina …", "Despido …"); templates and guides ("Loonstrook Uitleg Voorbeeld", "Fiche de paie Modèle Gratuit", "Licenciement Économique Procédure") stay readable.
- Dutch, French and Spanish calls and meals protect the person ("Lunch met …", "Bellen met …", "Appel avec …", "Almuerzo con …"); councils, departments and teams ("Afspraak met Gemeente Utrecht", "Reunión con Recursos Humanos", "Appel avec Service Client") stay readable.
- Tax and pension statements protect the person ("Lohnsteuerbescheinigung …", "Kontrolluppgift …", "Versicherungsverlauf …", "Renteninformation …"); deadlines and agencies ("Lohnsteuerbescheinigung Arbeitgeber Frist", "Kontrolluppgift Skatteverket Datum", "Renteninformation Deutsche Rentenversicherung") stay readable.
- Mail headers are protected in hosted results too: a quoted display name before an address (`"Quirin Habermehl" <q@example.com>`), every name after "Till:", and the sender after "Gesendet von", "Skickat från" or "Sent from"; device and app footers ("Sent from my iPhone", "Gesendet von Microsoft Outlook") and groups ("Till: Alla Medarbetare") stay readable.
- Double-barrelled surnames in record titles are protected whole ("Lönesamtal Åsa Öberg-Ståhl", "Arbeitsvertrag Anna-Lena Müller-Lüdenscheidt"), while a hyphenated file label after the name stays readable ("Uppsägning … -Rapport", "Arbeitsvertrag … -Entwurf-Final").
- Staff, speaker and profile links protect the person: Xing profiles ("xing.com/profile/…"), and staff or speaker pages whose slug is a listed given name and surname ("example.com/team/anna-lindqvist", "/mitarbeiter/thomas-schneider", "/speakers/…"); browser paths also hide the segment after "mitarbeiter", "medarbetare", "speakers" and "ansprechpartner". Team and topic pages ("/team/engineering", "/authors/data-team") stay readable.
- Life-event notes protect the person after "Beileid an", "Kondolenz an/für", "Patenschaft für", "Gratulation an", "Glückwünsche an" and "Housewarming/Einweihung bei" ("Beileid an Quirin Habermehl", "Housewarming bei …"); groups and companies ("Beileid an die Familie", "Patenschaft für Kinder in Afrika", "Glückwünsche an das Team") stay readable.
- Legal titles protect the person: powers of attorney, living wills and inheritance papers ("Vorsorgevollmacht", "Patientenverfügung", "Erbschein", "Framtidsfullmakt", "Arvsintyg" before a name), "Klage gegen", "Mahnung an" and "Gegner:"/"Motpart:", and court captions keep a leading file label readable while protecting the claimant ("Mandat … ./. …", "Akte … ./. …"); templates, authorities and companies ("Patientenverfügung Vorlage", "Klage gegen Bescheid", "Klage gegen Siemens AG", "Stadt München") stay readable.
- Discharge letters, findings and care assessments protect the patient ("Entlassbrief", "Röntgenbefund", "Pflegegrad", "Pflegegutachten", "Reha-Antrag", "Therapiebericht", "Physio" before a name); guides and tables ("Befund Interpretation Grundlagen", "Pflegegrad Berechnung Tabelle", "Physio Übungen Rücken", "Pflegegrad 3 Leistungen") stay readable.
- School consent and support papers protect the child: "Einverständniserklärung", "Klassenfahrt", "Beurlaubung", "Nachteilsausgleich", "Schulbegleitung" before a name, and "Entschuldigung für" a named pupil; templates and topics ("Entschuldigung für die Verspätung", "Entschuldigung für Fehlzeiten Vorlage", "Einverständniserklärung Datenschutz Muster", "Klassenfahrt Berlin Packliste") stay readable.
- Rental papers protect the tenant: "Mietschuldenfreiheitsbescheinigung", "(Mieter-)Selbstauskunft", "Kaution", "Nebenkostenabrechnung", "Mietminderung", "Mieterhöhung", "Wohnungsgeberbestätigung" and Swedish "Hyresavi" before a name, and "Kündigung Mietvertrag …" keeps both labels readable; guides and calculators ("Nebenkostenabrechnung 2025 prüfen", "Kaution zurückfordern Muster", "Mieterhöhung Vergleichsmiete Rechner") stay readable.
- Visa and immigration appointments protect the applicant: "Visum", "Blue Card"/"Blaue Karte" before a name, and an appointment label between the authority and the name ("Ausländerbehörde Termin …", "Migrationsverket Termin …") stays readable while the name is protected; guides and bank cards ("Visum Indien beantragen", "Blue Card Voraussetzungen Gehalt", "Blue Card Mastercard Login", "Ausländerbehörde Termin online buchen") stay readable.
- Timesheets, rosters and absence records protect the employee: "Reisekosten", "Utlägg", "Zeiterfassung", "Tidrapport", "Überstunden", "Dienstplan", "Schichtplan", "Abwesenheit" before a name (also with a trailing week, "KW 42", "v.42"), and "Krank:"/"Sjuk:" before a name; rules, templates and wards ("Reisekosten Pauschale Inland", "Überstunden Regelung Teilzeit", "Dienstplan Vorlage Excel", "Dienstplan Station 3", "Krank: Was tun?") stay readable.
- Call notices protect the caller: "Verpasster Anruf:", "Missed call:", "Missat samtal:", "WhatsApp-/Signal-/Teams-Anruf", "Rückruf bei/an" and "Direct message -" before a name, and a bare "Rückruf" before a listed name ("Rückruf Anna Schneider"); service callbacks and help pages ("Rückruf Kundenservice Vodafone", "Rückruf Garantie Samsung", "WhatsApp-Anruf aufnehmen iPhone", "Direct message - Slack Help Center") stay readable.
- English HR records protect the employee: "PIP"/"Performance improvement plan", "Grievance", "Notice period" and "Contractor/Consulting/Freelance agreement" before a name; policies, templates, companies and tools ("Grievance Policy UK", "Notice period UK Law", "Contractor agreement Acme Corp", "pip install requests", "PIP Boy Fallout") stay readable.
- The other half of a pair whose first half is a person (`Ylvi Brennecke / Torvald Kessling 1:1`, `Ottilie & Anna Berg`, `Anna Berg / Ottilie Brandauer`), and two unlisted names joined by a pairing mark before a meeting word (`Ylvi <> Quirin sync`); teams and functions (`Design <> Engineering sync`, `Sales / Marketing sync`, `Anna Berg / Q3 Planning`) stay readable
- A full name after a mail sign-off in English, German, French, Spanish, Italian, Portuguese, Dutch, Nordic, Finnish, Polish or Czech (`Best regards, Quirin Habermehl`, `Mit freundlichen Grüßen …`, `Cordialement, Gaëlle Morvan`, `Saludos, …`, `Cheers, Quirin`); before, only the given name was hidden and the surname stayed. A non-name word after the given name stays readable (`Regards, PERSON_… Sales`), and `Best Practices` and `Kind regards, The Team` are left alone
- Multi-line signatures: the name on the line after `Thanks,` (also `Tack,`, `Danke,`, `Merci,`, `Gracias,`, `Grazie,`), and a line that is only a name followed by a line with a job title (`Ylvi Brennecke` / `Senior Engineer | Acme`, `Ottilie Brandauer` / `Geschäftsführerin`); headings followed by a role word (`Product Roadmap` / `Head of Product review`) stay readable
- A handle in a person's place, also when its parts are not names (`assigned to @qhabermehl`, `@ylvi.b mentioned you`, `Review requested from @ybrennecke`), and an unlisted `@Display Name` (`@Ottilie Brandauer replied`); bots (`by @dependabot`, `@github-actions`), package scopes and CSS rules (`@types/node`, `@media`), `@channel`, `@here`, `@Sales Team` `@Microsoft Teams`, `Go to @dataclass` and decorators such as `@Override Foo.java` stay readable
- Profile pages: the handle and display name in `ybrennecke (Ylvi Brennecke) · GitHub` and `Ylvi Brennecke (@ybrennecke) / X`, a name segment next to `Profile` (`Ylvi Brennecke | Profile | Stack Overflow`) and a name segment on social sites (`Ottilie Brandauer - Instagram`); on code hosts and publishing sites (GitHub, GitLab, Medium, Substack, Reddit) a plain segment needs a person signal, so repositories and post titles (`Awesome Lists · GitHub`, `Ocean Breeze - Medium`) stay readable
- Chat transcript speakers next to a timestamp (`[10:42] Ylvi Brennecke: deploy done`, `10:42 - Quirin Habermehl: lgtm`, Slack's `Quirin Habermehl  10:42 AM`, WhatsApp's `Ottilie Brandauer, 10:42`); systems and headings in that place (`[10:42] Build Server: ok`, `10:00 Release Notes: v2`, `09:30 Daily Standup: notes`) stay readable
- Meeting participants with a role or pronoun tag (`Ylvi Brennecke (she/her)`, `Quirin Habermehl (External)`, `(Host)`, `(Organizer)`, `Ottilie Brandauer [Acme] left the meeting`) or a presence verb (`Ottilie Brandauer is typing…`, `Ylvi Brennecke is sharing screen`), also when the name is not in the lists; `Build Server (Host)`, `Meeting Room (Guest)` and `Screen Sharing is presenting` stay readable
- Calendar and sharing notices: `Sync with`, `Coffee with`, `Lunch with`, `Interview with`, `1:1 with`, `Fika med` and similar before a name (`Invitation: Sync with Ylvi Brennecke @ Thu …`), and a name before `has accepted this invitation`, `invited you to`, `shared a document with you` or `(via Google Docs)`; `Sync with Marketing`, `Design Team invited you` and `Google Drive (via Google Docs)` stay readable
- Call and message notifications: `Missed call from`, `Call from`, `Voicemail from`, `FaceTime:` (and Swedish, German, French and Spanish forms) before a name, and a name before `is calling`, `sent you a message` or `sent a photo`; `Call from Unknown` and `Support Team sent you a message` stay readable
- The same meeting, call and sharing notices in Swedish, German, French, Spanish, Italian and Dutch (`Samtal från …`, `Kallelse: Avstämning med Quirin Habermehl`, `Ylvi Brennecke har delat ett dokument med dig`, `… bjöd in dig till …`, `Termin mit …`, `Réunion avec …`, `Reunión con …`, `Afspraak met …`); `Avstämning med Marknad` and `Samtal från Okänd` stay readable
- Edit, ownership and approval attributions (`Last edited by …`, `Created by …`, `Approved by …`, `Senast ändrad av …`, `Zuletzt bearbeitet von …`, `Modifié par …`) and reaction or review notices (`… reacted with 👍`, `… left a comment`, `… approved these changes`, `… liked your post`); team and product names such as `Approved by Finance` or `Created by Google Cloud Build` stay readable
- Social and code-hosting notices (`… viewed your profile`, `… endorsed you`, `… wants to connect`, `… added you to …`, `… requested your review`, `… merged pull request #42`, `… pushed to main`), LinkedIn connection-degree cards (`Ylvi Brennecke · 2nd · …`) and birthday or anniversary greetings (`Happy birthday, …`, `Grattis på födelsedagen, …`, `Congratulate … on 5 years`); bots, products and teams (`Release Bot`, `GitHub Actions`, `Sales Team`) stay readable
- Delivery, payment and transfer lines (`Delivered to …`, `Ship to: …`, `Billing name: …`, `Cardholder: …`, `Payment to …`, `You paid … $25.00`, `… paid you`, `Swish till …`, `Överföring från …`, `… is your Dasher`); two unlisted words that name a place, desk, account or company (`Delivered to Front Desk`, `Payment to Amazon Web Services`) stay readable
- Support, recruiting and HR fields (`Ticket #4821 from …`, `Application from …`, `New application: …`, `Referred by …`, `Hiring manager: …`, `Recruiter: …`, `Interviewer: …`, `Employee: …`, `Manager: …`, `Närmaste chef: …`, `Reports to …`, `Guest: …`, `Tenant: …`, `Passenger: …`, `Booked by …`); role and setting phrases such as `Manager: Process Manager`, `Owner: Process Manager` and `Guest: Wi-Fi Network` stay readable
- Delegation, hand-over and announcement lines (`Forwarded by …`, `Sent on behalf of …`, `Delegated to …`, `Escalated to …`, `Handed over to …`, `Please reach out to …`, `Farewell to …`, `In memory of …`), and greetings or welcomes with a full name (`Hi Ylvi Brennecke,`, `Welcome Ylvi Brennecke to the team!`); `On behalf of Finance`, `Escalated to Tier 2 Support` and `Welcome Back Screen` stay readable
- Swedish, German and French administrative contact fields (`Handläggare: …`, `Ansvarig: …`, `Beställare: …`, `Vårdnadshavare: …`, `Förälder: …`, `Läkare: …`, `Ansprechpartner: …`, `Sachbearbeiter: …`, `Interlocuteur : …`, `Contact person: …`); `Ansvarig: Ekonomiavdelningen` and `Ansvarig: Team Ekonomi` stay readable
- Audience and read-receipt lines (`Shared with …`, `Seen by …`, `Viewed by …`, `Liked by … and others`, `Läst av …`, `You and …`, `… and 3 others`, `… och 2 andra`), and a second full name joined by `and`/`och`/`und`/`et`/`y` to a name already hidden (`Shared with … and Ylvi Brennecke`); `Shared with Everyone`, `Shared with Marketing Team`, `Product Updates and 3 others` and `… and Design Review` stay readable
- Possessive owners before everyday personal nouns (`… Habermehl's meeting`, `… birthday`, `… 1:1`, `… schedule`, `… availability`, `… office hours`, `… out of office`), in any letter case (`… Brennecke's calendar`), and the Swedish apostrophe-less genitive with a two-word name (`Quirin Habermehls kalender`, `… möte`, `… födelsedag`); a leading verb stays readable (`Join PERSON_…'s meeting`), and single-word companies and teams (`Apple's birthday event`, `Product Team's calendar`, `Next Weeks schema`) stay readable
- Conversation and follow-up notes (`I talked to …`, `Spoke with …`, `Pratade med …`, `Waiting on …`, `Blocked by …`, `Väntar på …`, `Follow up with …`, `J'ai parlé avec …`); blockers and teams (`Blocked by Build Failure`, `Waiting on Legal Review`, `Talked to Customer Success`) stay readable, and bare `Asked`/`Told` are not cues (`Frequently Asked Questions`)
- Sign-offs with `Mvh`/`MVH`, `Med vänlig hälsning` and `Hilsen` before a name, with or without a comma (`Mvh Quirin Habermehl`); a department or team signing (`Hälsningar, Ekonomiavdelningen`, `Mvh Kundtjänstteamet`, `Viele Grüße, Vertriebsabteilung`) stays readable
- Person cues right after a quote or markup character (`"Meeting with …"`, `'Chat with …'`, `«Möte med …»`, `„Termin mit …“`, `` `Ping Anna` ``, `*Call with …*`, `{"title": "Meeting with …"}`, `title="…"`) are recognized, and a name ends on a letter so a closing quote or dash stays outside the token (`'Chat with PERSON_…'`); a possessive apostrophe after s, x or z (`Mats' bil`) is kept with the name
- A two- or three-word name directly before a one-to-one meeting word, as calendars title them (`Quirin Habermehl 1:1`, `Ylvi Brennecke sync`, `… check-in`, `… coffee`, `… intro`, `… avstämning`); teams, guilds and topics (`Product Team sync`, `Weekly Planning sync`, `Frontend Guild sync`, `Customer Success check-in`) stay readable
- A meal or fika word followed by a dash or colon (`Lunch – Quirin Habermehl`, `Fika: Ylvi Brennecke`); `Lunch Menu Today`, `Lunch: Pizza Friday`, `Lunch – Team Offsite` and event names such as `Coffee – Brand Workshop` stay readable
- Agenda lines with a time or time range, a two- or three-word name and the call app in parentheses (`09:00 Ylvi Brennecke (Zoom)`, `10:00–10:30 … (Teams)`); meetings and events (`Weekly Planning (Zoom)`, `Design Review (Google Meet)`, `Town Hall (Zoom)`, `Office Hours (Zoom)`) stay readable
- Norwegian, Danish and Finnish meeting and call cues (`Møte med …`, `Møde med …`, `Samtale med …`, `Tapt anrop fra …`, `Ubesvaret opkald fra …`, `Tapaaminen: …`, `Puhelu: …`); departments and boards (`Møte med Salgsavdelingen`, `Møte med Styret`) stay readable
- Notes, feedback and interview titles (`Meeting notes – … – 2026-12-10`, `Interview – … – Backend`, `Feedback for …`, `Notes on …`, `Reference check: …`, `Mötesanteckningar – …`): an en or em dash after any person cue now counts like a colon; topics such as `Meeting notes – Product Review – Q4`, `Interview – Backend Engineer – Round 2` and `Contact – Help Center` stay readable
- Outlook surname-first recipients in mail and invitation header fields (`From: Habermehl, Quirin`, `To: Habermehl, Quirin; Brennecke, Ylvi`, `Organizer: …`, `Till: …, … (Extern)`, `De: Morvan, Gaëlle`), tokenized as the same person as the given-name-first form; `From: Sales, Marketing`, `Re: Budget, Planning`, `Date: Monday, December` and `Subject: Hello, World` stay readable
- Messaging conversation titles (`Direct message with …`, `DM: …`, `Conversation with …`, `Konversation med …`, `Thread with …`, `Huddle with …`, `Screen share from …`, `Recording of …`), and further full names in a comma list after a name already hidden (`Meeting with …, Ylvi Brennecke`); places, rooms and job titles after the comma (`…, Stockholm Office`, `…, Senior Engineer`, `…, Room 4B`, `…, Next Steps`) stay readable
- Profile, team and speaker page titles that pair a name segment with a job-title segment (`Quirin Habermehl - Senior Engineer - Acme`, `Ylvi Brennecke | Product Manager at Acme`), names with a degree suffix (`…, PhD`, `…, MBA`, `…, MD`) and possessive CVs (`…'s CV`, `… résumé`); the job title itself stays readable, including in LinkedIn titles that previously hid it (`PERSON_… – Senior Engineer – Acme | LinkedIn`), and `Acme Corp - Software Engineer - Stockholm`, `Stockholm Office - Engineering Manager` and `Data Science, PhD Program` stay readable
- Fewer false positives after person cues: product, service and status phrases (`Edited by Visual Studio Code`, `Approved by Change Advisory Board`, `Signed by Let's Encrypt`, `Payment to Visa Card`, `Notes on Machine Learning`, `Employee: Full Time`, `Manager: Not Assigned`) and a surname-like word before a place or service noun (`Reports to Head Office`, `Owner: Billing Service`, `Ship to: Main Office`) stay readable
- Email addresses, IP addresses, coordinates and labelled usernames at the end of a sentence (`mail lena@firma.se.`, `ssh 203.0.113.42.`): the full stop is kept, the value is tokenized
- @mentions in captured text whose parts include a known given name or surname (`@sara.lind`, `@erik_n`) and display-name mentions with a surname (`@Priya Shah can you check` is one token), with the same token as in chat-app titles; `@decorator`, `@types/node`, `@everyone` and handles without a name part (`@jsmith`) stay readable
- Fixed-prefix vendor tokens: AWS, OpenAI/Anthropic `sk-`, GitHub, Slack, Stripe live and test keys, Google API keys, JWTs, GitLab `glpat-`, npm, Hugging Face `hf_`, SendGrid `SG.`, Shopify, Twilio `SK…`, DigitalOcean and PyPI tokens, plus `Authorization: Basic` credentials
- Secrets in configuration formats: JSON keys (`"client_secret": "..."`, `"private_key_id": "..."`), Azure `AccountKey=`/`SharedAccessKey=`, npm `_authToken=` (also when the token is UUID-shaped), Docker `"auth": "<base64>"`, password-only URLs (`redis://:pass@host`) and Stripe `whsec_` webhook secrets. Settings that describe a secret (`token_url`, `token_type`, `password_policy`, `*_name`), URL values and documentation placeholders (`<current edit token>`) stay readable
- Email addresses written out in words (`lena at firma dot se`, `j.doe at acme dot io`) when the local part is a given name or looks like a mailbox and the address ends in a common top-level domain; `find us at acme dot com` stays readable. Spaced UK National Insurance numbers (`AB 12 34 56 C`, or any two letters after an `NI number` label)
- Street addresses in more national formats: German `Hauptstr. 5`, Nordic `-stræde`/`-allé`/`-plads`, French `12 rue de la Paix`, Italian/Iberian/Polish `Via Roma 1,` / `Rua Augusta 20` / `ul. Marszałkowska 1` (the number must be followed by a comma, line end or postcode, so `Via Slack 2 times` stays readable), and post-office boxes (`PO Box 1234`, `Box 77, Solna`)
- Polish house and flat numbers (`ul. Marszałkowska 10/12, 00-590 Warszawa`), German `Postfach 10 20 30` with all its digit groups, Swedish `Box 1234, 752 37 Uppsala` and Swedish flat numbers (`lgh 1102`, `Lägenhetsnummer: 1102`); `Box 3 of 10` and `lgh 2 rok` stay readable
- More address and postcode forms: Spanish/French street-name-first (`Calle Mayor 5,`, `Rue de Rivoli 99,`), Norwegian/Danish genitive streets (`Karl Johans gate 22`), the postcode right after an address (`ADDRESS_x, 10115 Berlin`), Dutch `1012 LG Amsterdam` after a comma (not `2048 MB`), Canadian `ON M5H 2M9`, Australian `NSW 2000`, Brazilian `SP, 01310-200`, Portuguese `Rua Augusta 100, 1100-053 Lisboa`, Japanese `〒100-0005`, and labelled postcodes (`ZIP 94105`, `PLZ 80331`, `Postnummer 114 51`; `zip 2024 archive` stays readable)
- Booking references, confirmation codes and PNRs after their label (`booking ref ABC12X`, `PNR K9XQ3L`, `Bokningsnummer 4711-22`) are treated as secrets, because a code plus a surname opens the booking; status words such as `PENDING` stay readable
- Account numbers after a bare `Account`/`Konto` label without a colon when they have a clearing-and-account shape or 8+ digits (`Account 1234-5678901`), and query-style `user=` sign-in names; `account 2024` stays readable
- Names after `c/o`, `care of` and `Attn` are treated as people in local and hosted cleaning (a company after `c/o` is protected too)
- Physical access codes (`door code 4711`, `Portkod 1234`, `alarm code: 9876`, `locker combination 12-34-56`), `password hunter22` without a colon (the value must mix letters and digits), letters-only licence keys in 4-6 character groups, every code in a backup/recovery code list, labelled parcel tracking numbers, and degrees-minutes-seconds coordinates (`59°19'46"N 18°04'07"E`, same token as the decimal form)
- Unlabelled Spanish DNI/NIE numbers (`12345678Z`, `X1234567L`), Swiss AHV numbers (`756.1234.5678.97`) Italian codici fiscali and French social security numbers (NIR, `1 85 03 75 116 238 81`, also with `2A`/`2B` for Corsica, kept whole instead of being split by the phone rule), each only when its check digit or letter is valid; compact UTC dates such as `20240106Z` stay readable
- Canonical UUIDs (`0fc8eedf-0292-4205-9376-c76db9db163d`) stay readable as record references in local and hosted cleaning: their digit groups are never read as a card, personnummer or phone number
- A listed surname after `from`/`by`/`with`/`to` is protected at the end of a title (`Invoice from Lindqvist`), and two listed surnames after such a word are one name (`sync with Bartholomew Quist`)
- Names in chat and meeting presence lines (`Femi Adeyemi joined the meeting`, `Ngozi left the channel`, `Anna Berg reagerade`); a single word must be a listed given name and longer names must include a listed name, so `Sales Team joined` stays readable. Bots and integrations before `commented`/`replied` (`Dependabot`, `GitHub Actions`, `Renovate`) are no longer treated as people
- A bare `Name:`/`Namn:`/`Nombre:` field is a person only before an unambiguous listed given name (`Name: Anna Berg`), so `Name: Main Branch`, `Name: Rose Garden` and `Name: Wells Fargo` stay readable; `Student:`, `Elev:`, `Applicant:`, `Sökande:` and `Trainee:` are person cues. Customer, client and membership numbers (`Kundnummer 4471203`, `Customer number: 99812345`) become account tokens; order and invoice numbers stay readable
- The name next to a personal identity number is taken from the same line only, and a field label before it stays (`Patient Ulla Berg 19450312-1234` keeps `Patient`); in multi-line screen text the label on the line above is no longer folded into the name (a name broken across two lines right before the number is not joined, so its parts are only protected by the other name rules)
- Form fields (`First name:`, `Last name:`, `Surname:`, `Förnamn:`, `Efternamn:`, `Vorname:`, `Nachname:` …), with placeholders such as `required` kept, also as JSON and query keys (`"firstName": "Jonas"`, `"full_name":"ingrid holm"`, `first_name=Jonas`) while other quoted keys such as `"client": "entra"` and `"displayName": "Analysts"` stay readable; labelled usernames and short phone numbers in JSON (`"username": "jberg92"`, `"phoneNumber": "555-0132"`) are tokenized too; names with one to three surname particles (`Jan van der Berg`, `María de la Cruz`, `Fatima Zahra El Amrani`, `Omar bin Khalid`, `Pieter van der Berg`, `Sven van Rossum` even when the surname is not listed, and Arabic surnames joined by a hyphen such as `Mohammed al-Rashid` and `Ali el-Sayed`) as one token; `Rio de Janeiro` and `Notre Dame de Paris` stay readable
- Common given names and surnames from Japan, West and East Africa, China, Vietnam, Korea, India, Turkey, Iran, Poland, Ukraine, Russia and Romania below the source lists' thresholds are listed (`Yuki`, `Olumide`, `Thabo`, `Jiwoo`, `Sunil`, `Kowalski`, `Mwangi`, `Gupta`, `Popescu`); names that are also words or abbreviations (`Jun`, `Lan`, `Sota`, `Ama`, `Mei`, `Jung`) are left out
- A name after a greeting in other languages (`Kära Elif`, `Lieber Thomas,`, `Bonjour Camille`, `Hola Lucía,`, `Beste Pieter,`, `Tjena Ville!`, `Hey`); group and test greetings stay readable (`Hallo Welt`, `Hola Mundo`, `Hey Siri`, `Liebe Kollegen`, `Hallo zusammen`, `Bonjour tous`)
- Lower-case full names after a person cue anywhere in a line (`hej anna berg`, `a meeting with anna berg`, `lunch with erik johansson`) in local and hosted cleaning alike; the scans are linear, so long screen text with many names, links and tokens stays fast
- A lower-case listed given name alone after a strong cue (`Chat with priya`, `DM with priya`, `hej anna`, `call with anna about the plan`, `möte med erik idag`, `hej anna can you check`, `Cc: anna`, `Patient: maria`), `Last edited by mohammed`, `Shared by anna berg`) and the next names in such a list (`Cc: anna, lars och priya`, `Seen by Lars, Priya and 3 others`); common words that are also surnames (`can`, `do`, `back`, `page`) are never read as a lower-case surname, so `hi sara do you have time` masks only the name, and names after Nordic and German family words (`Farmor Gunnel`, `Moster Karin`, `Oma Helga`); the family word itself stays readable
- Entries in the bundled given-name lists that are mostly words or abbreviations (`md`, `numbers`, `nor`, `git`, `don`, `aria`, `lone`, `lon`, `al`) count only next to a surname or after a person cue, so `Git commit SHA for Git sources` stays readable while `Don Draper` and `Al Pacino` are protected
- A surname shared with a company right after a given name is part of the name (`Ian McDonald`, `Lars Ericsson`, `Anna Ford`); `Lunch at McDonald's` and `Ericsson Q3 report` stay readable locally
- Participant lists: a line that is only a list of one/two-word names after `Attendees:`, `Participants:`, `Invitees:`, `Guests:`, `Deltagare:`, `Teilnehmer:`, `cc:` and similar labels (`Attendees: Oskar, Lars, Priya`); teams and departments (`Engineering`, `Sales Team`) and lines with other text (`Attendees: see the calendar invite`) stay readable; a count after the label and the viewer in the list are allowed (`Attendees (4): Anna, Lars, Priya, You` keeps `You`); two clear given names joined by a pairing mark (`Anna x Lars sync`, `Anna <> Lars`) are tokenized while `Design x Engineering sync` stays readable
- Chat-log speakers in angle brackets (`[10:42] <erik> deploy done`, `<lars_h> ok`) are tokenized when the nickname carries a clear given name, or a listed surname after a timestamp; HTML tags such as `<main>` and `<mark>` and ambiguous nicknames such as `<will>` stay readable
- A clear given name with an absence note (`Anna (OOO)`, `Lars Holm (PTO)`, `Erik (sjuk)`), a Nordic or German genitive -s on a clear given name (`Annas födelsedag`, `Saras Geburtstag`; names that end in s themselves such as `Lars` and `Jonas` are read as names, not genitives) and a lower-case name after `w/` (`Sync w/ priya`) are tokenized; `Docs (OOO)` and `News today` stay readable
- A person found once in a text is found again: later bare mentions of their given name or surname in the same text get the same token (`Meeting with Anna Berg. Later Berg said it was fine.`, `Hej Anna! Anna, kan du kolla?`); ambiguous given names (`Will`), stop words and a part shared by two people found in the text (`Anna Berg and Anna Lind. Anna said ok.`) stay readable; the same holds for a lower-case given name found after a cue (`hej anna! anna, kan du kolla?`), while lower-case surnames are not carried over because many are everyday words (`berg`, `holm`)
- Surnames written with an apostrophe (`O'Brien`, `D’Angelo`) match the name lists, so `From: O'Brien, Mary` and `Meeting with Mary O'Brien` are tokenized; `the O'Brien case` without a given name stays readable
- Common French given names and surnames are in the curated name lists (`Mail de Thierry Fournier`, `Réunion avec Sébastien Moreau`, `Hervé Lefèvre a écrit :`); surnames that are everyday words or shop names on their own (`Bonnet`, `Leclerc`) are left out
- Common Hungarian given names and surnames are in the curated name lists, and a surname-first name (`Kovács Péter: jelentés`) is hidden like any other order; surnames that are ordinary words (`Fekete`, `Király`, `Magyar`) are left out
- Names in Cyrillic or Greek before a "wrote" or "replied" verb, the way mail clients quote a reply (`Иван Петров написал:`, `Γιώργος Παπαδόπουλος έγραψε:`); a company, bank, support desk or team in that place stays readable (`Компания написала`, `Η Εταιρεία έγραψε`)
- Vietnamese names written surname first with a Văn/Thị middle name (`Nguyen Van An`, `Trần Thị Mai`); short surnames that are English words (Do, Ho, Lam, Ly) count only with their accents
- Accented spellings of known names (`María`, `García`, `Zoë`) match their unaccented lexicon entries; the Nordic letters å, ä, ö, æ and ø are not folded, so words such as `Lön` (salary) and `Bö` are not read as the names Lon and Bo; Danish and Norwegian names written with ø (`Søren`, `Øystein`, `Bjørn`, `Torbjørn`, `Sørensen`) are listed
- Surname-first participants tagged as external or guest ("Habermehl, Quirin (External)", "Brennecke, Ylvi (EXT)") are pseudonymized as one person; department pairs such as "Sales, Marketing (External)" stay readable.
- `Reviewer:` and `Reviewers:` fields (and `granskare:`, `Prüfer:`) are person cues; a two-word name before `'s PR`, `'s draft`, `'s slides`, `'s timesheet` or `'s vacation` is pseudonymized; a dash signature on the last line of a message (`— Quirin Habermehl`, `-- Ylvi Brennecke`) and a mobile sign-off (`Sent from my iPhone, Quirin Habermehl`) are pseudonymized, while dash list items elsewhere (`- Action Items`) and team signatures (`— Product Team`) stay readable.
- Calendar notice subjects name the organizer or responder at the end (`Invitation: Sync @ Wed 10am (Quirin Habermehl)`, `Accepted: Roadmap review - Quirin Habermehl`, `Avböjt: Planering (Ylvi Brennecke)`); that name is pseudonymized, while rooms, teams and apps in the same position (`(Raum Berlin)`, `- Product Team`, `(Google Meet)`) stay readable. `Name accepted this invitation`, `Name via Google Docs` and `Comment from Name` / `Kommentar från Name` are person cues too.
- Chat window titles for a direct message (`Quirin Habermehl (DM) - Acme - Slack`) or a group conversation listing its members (`Ylvi Brennecke, Quirin Habermehl - Acme - Slack`) pseudonymize each member; comma-joined channels and topics (`Sales, Marketing - Acme - Slack`, `Brand Refresh, Product Launch | Microsoft Teams`) stay readable.
- Signing, legal, account and event role fields are person cues when written with a colon: `Signed:`, `Signatory:`, `Witness:`, `Beneficiary:`, `Account holder:`, `Policyholder:`, `Next of kin:`, `Landlord:`, `Mentor:`, `Moderator:`, `Presenter:`, `Facilitator:`, `Note taker:` and their Swedish, German, French and Spanish forms (`Justerare:`, `Förmånstagare:`, `Kontoinhaber:`, `Témoin:`, `Titular:`). Device-like labels (`Speaker:`, `Host:`, `Driver:`, `Coach:`) are not cues, because they name hardware, servers and seat classes as often as people.
- Record fields that list a person surname first (`Patient: Habermehl, Quirin`, `Kund: Brennecke, Ylvi`, `Candidate:`, `Employee:`, `Name:`, `Namn:`) pseudonymize the whole name as one person, before the single-word field cues run; `Klient:` and `Pat.:` are person cues. Company values such as `Customer: Acme, Inc.` stay readable.
- HR pages that name one employee are covered: `Employee profile: Name`, `Time off request - Name`, `Onboarding checklist for Name`, `Semesteransökan Name`, `Urlaubsantrag Name`. Window titles from HR and recruiting systems (Workday, Personio, BambooHR, HiBob, Greenhouse, Lever, Ashby, Teamtailor, Recruitee, Workable, SuccessFactors) pseudonymize a segment that starts with a listed given name (`Anna Lindqvist - Workday`); menu pages such as `Benefits Enrollment - Workday` or `Talent Pool | Teamtailor` stay readable.
- CRM and recruiting record titles pseudonymize the record name when a neighbouring segment marks it as a person (`Quirin Habermehl | Contact | HubSpot`, `Ylvi Brennecke | Lead | Salesforce`, `Ylvi Brennecke - Candidate - Greenhouse`); company records and dashboards (`Acme Holdings | Company | HubSpot`) stay readable.
- Two people greeted together (`Hi Quirin and Ylvi,`, `Hej Ylvi och Quirin!`), a full name after thanks, congratulations or a time-of-day greeting (`Thanks Quirin Habermehl!`, `Tack Ylvi Brennecke för hjälpen`, `Good morning Ylvi Brennecke`), and an @mention in a greeting (`Hey @Quirin,`) are pseudonymized; teams, places and products in the same position (`Thanks Product Team!`, `Hi Sales and Marketing,`, `Thanks Google Cloud`) stay readable. Dotted lowercase handles (`@ylvi.brennecke`) without a listed name part are not treated as people, because package and API references (`@angular.core`, `@odata.context`) have the same shape.
- Work-tracker and document activity feeds name the actor before the action: `Quirin Habermehl changed the status to Done`, `Ylvi Brennecke created this page`, `… edited 2h ago`, `… signed the document`, `… uploaded a file`, `… approved the request`, `… requested access`, `… assigned this issue to Ylvi Brennecke` (both people), and the Swedish and German forms; automations, pipelines and teams in that position (`Automation Rule changed the status to Done`, `Product Team created this page`) stay readable. The board column `To Do` is no longer read as the surname Do; `Minh Do` and `Kim Do` are still protected.
- Every name in a reaction or viewer list that ends with a count (`Ylvi Brennecke, Quirin Habermehl and 2 others viewed`) is pseudonymized, not only the last one; teams in the list (`Product Team`) stay readable.
- Mail headers: a name at the start of a header line is pseudonymized in every language the clients use (`From: Quirin Habermehl`, `Till: Ylvi Brennecke`, `To: A; B`, `Von:`, `De:`, `Para:`), also when the name is not in the lists; the localized label stays (`Från: PERSON_… <EMAIL_…>`). Verb-first quote headers with a sent time (`Am 10.12.2026 um 10:00 schrieb Quirin Habermehl:`, `Den 10 dec. 2026 kl. 10:00 skrev Ylvi Brennecke:`, `… schreef …:`) are covered like `… wrote:`. The hosted projection also pseudonymizes a display name before a personal address (`Ylvi Brennecke <ylvi@…>`). Teams, departments and services in those positions (`From: Product Team`, `De: Recursos Humanos`, `Acme Support <support@…>`, `Google Calendar <…>`) stay readable.
- Dutch, Italian, Polish and Portuguese meeting, call and message cues protect the name after them (`Vergadering met`, `Gesprek met`, `Gemiste oproep van`, `Bericht van`, `Riunione con`, `Chiamata persa da`, `Messaggio da`, `Rozmowa z`, `Wiadomość od`, `Reunião com`, `Chamada perdida de`, `Mensagem de`), and `Ciao`, `Cześć`, `Olá`, `Hola`, `Hoi`, `Buongiorno` and `Bom dia` greetings protect the greeted name while the greeting itself stays readable (`Olá PERSON_…,`); `Ciao a tutti,` and `Messaggio da Google` stay readable.
- Names in Cyrillic, Greek, Arabic, Hebrew, Chinese, Japanese and Korean script after a person cue (`Chat with Иван Петров`, `Чат: Ольга Иванова`, `Meeting with 王伟`) or a greeting (`Привет, Ольга!`, `Здравствуйте, Иван Петрович`, `Γεια σου Μαρία`); Polish, Czech, Slovak, Croatian, Serbian, Bosnian and Slovene names in their inflected form after a meeting or call cue (`Spotkanie z Łukaszem Wiśniewskim`, `Schůzka s Petrem Novákem`, `Sastanak s Ivanom Horvatom`), and names written with Turkish, Polish, Czech and Romanian letters (`Ayşe Yılmaz`, `Łukasz Wiśniewski`, `Ștefan Popescu`) are read as whole words and also match the name lists in lower case and without accents (`meeting with ayşe yılmaz`, `hej łukasz`), while boards, teams and customers (`Rozmowa z Zarządem`, `Schůzka s Vedením`, `Sastanak s Upravom`) stay readable; team and department names after such a cue (`销售团队`, `開発チーム`, `마케팅팀`, `فريق المبيعات`, `отдел продаж`) stay readable
- Japanese, Chinese and Korean names written before an honorific (`山田太郎様からのメール`, `田中さんとの打ち合わせ`, `王伟先生的邮件`, `김민수님께`, `박지영 씨에게`), while role and group words with the same suffix (`お客様`, `皆さん`, `ご担当者様`, `고객님`, `선생님`) stay readable; a token written straight against CJK text is still recognised as a token, so a later rule does not mask it a second time
- Names after a Chinese, Japanese or Korean mail header (`发件人：张伟`, `差出人: 山田 太郎`, `보낸 사람: 김민수`), with a full-width colon too; a team after the header (`收件人：销售团队`) stays readable
- A common Japanese, Chinese or Korean surname followed by a job title (`佐藤部長`, `王经理的邮件`, `请李老师审核`, `김부장님`, `박 과장에게`) and a Japanese surname and given name separated by a space (`高橋 健`); the title stays readable, and department titles without a surname (`営業部長`, `总经理办公室`) are left alone. These rules run only when the text contains CJK characters
- Arabic, Hebrew, Thai and Hindi forms of address (`السيد أحمد علي`, `د. خالد`, `מר דוד כהן`, `פגישה עם יוסי לוי`, `คุณสมชาย ใจดี`, `श्री राजेश कुमार`, `राहुल जी से मीटिंग`) and Devanagari names after a person cue (`Meeting with राहुल शर्मा`); `ขอบคุณ` (thank you), nouns built on คุณ (`คุณภาพ`) and `हाँ जी` stay readable
- Account names in home folders and shell prompts (`/Users/<name>`, `/home/<name>`, `C:\Users\<name>`, network home shares such as `\\fileserver\home$\<name>` and `\\nas\users\<name>`, `<name>@host:`) and computer names such as `Janes-MacBook-Pro`; generic accounts (`root`, `me`, `Shared`, `admin` and similar) stay readable
- Names inside words joined by `_` or `-`, such as file names (`Medical_Records_John_Smith.pdf`); other joined words stay as written
- `@handles` in web page titles, control labels, and chat and mail desktop app titles (Slack, Teams, Discord, Outlook, Mail and similar); code editor titles such as `@Override` are kept
- explicitly labelled patient/journal/case/account identifiers
- IBANs
- recognized payment-card numbers
- credential-shaped secrets, including values after password labels in other languages (`Lösenord:`, `Passwort:`, `mot de passe:`, `contraseña:`), a bare `Account:`/`Konto:` before an account number, card security codes after `CVV`/`CVC`/`CSC`, sign-in names after `Username:`/`Login:`/`User ID:` (same token as the account in a home folder path), person-shaped handles after a role label as a person token (`Reviewer: j.doe`, `Assigned to: anna.berg`, `Handläggare: lars.ek`; file names, domains and bot accounts such as `github.actions` stay readable; an initial and a listed surname of five or more letters such as `Assigned to: mkowalski` or `Reviewer: jsmith` is one sign-in name, while words such as `finance` or `sharding` stay), and short codes after a label: meeting passcodes, PIN codes (`PIN:` needs the colon), one-time, verification and security codes (`Passcode: 4411`, `Your verification code is 839201`), also in other languages (`Din engångskod är 482913`, `Använd koden 482913`, `Ihr Bestätigungscode lautet 4829`, `TAN: 4829`, `Votre code de vérification : 4829`, `Tu código es 4829`, `Uw verificatiecode is 4829`; a bare `koden` needs five or more digits so `Koden 2024` stays)
- secret-bearing environment variables/config assignments
- bearer tokens
- passwords embedded in connection strings (the host after the protected password stays readable and is not mistaken for an email address, also in hosted plugin results)
- incoming-webhook URLs (Slack, Discord, Microsoft Teams, Google Chat), whose path is the credential: the host stays readable and the path becomes one secret
- secrets in a link's query string: OAuth `code=` and token parameters, signed-URL signatures (`X-Amz-Signature=`, `X-Goog-Signature=`, `sig=`), session ids (`sid=`, `JSESSIONID=`) and `key=` values of eight or more characters; an email address in a link (`?email=anna@firma.se`) is masked on its own and the rest of the link stays
- common API/token formats
- full PEM private-key blocks, and a block cut off before its END line (its header fields and base64 body lines; a bare `BEGIN PRIVATE KEY` header in prose stays readable)

Tokens are installation-local stable pseudonyms such as:

- `PERSONNUMMER_x`
- `PATIENT_ID_x`
- `CASE_ID_x`
- `IBAN_x`
- `PAYMENT_CARD_x`
- `SECRET_x`

A long Luhn-valid number that is sensitive-looking but cannot be confidently classified as a card can be masked as `SENSITIVE_NUMBER_x` rather than being exposed or falsely described as a card.

## Swedish OCR/reference numbers

Luhn validity alone is not sufficient evidence that a number is a payment card. Swedish OCR references and many other business identifiers also use check digits.

OpenWorkGraph therefore gives explicit non-card/reference cues precedence over card heuristics. Context such as `OCR`, `OCR-nummer`, `referensnummer`, `betalningsreferens`, invoice/customer/tracking cues and similar language prevents a number from being falsely represented as `PAYMENT_CARD_x`.

For old rows that were already irreversibly pseudonymized as payment cards in an earlier version, v0.46+ can repair the semantics when the surrounding OCR/reference cue survives. Such a token can be presented as `OCR_REFERENCE_x`; the original digits cannot be reconstructed.

## Three layers: raw, redacted, safe allowlist

| Layer | What it is | Who sees it |
|---|---|---|
| **Raw** | Rich local evidence as stored: full titles and labels, with detected names and other sensitive details already tokenized (see "Titles" above). | Local analysis (patterns, findings, work profile). Never sent to AI by default. |
| **Redacted** | The original text with only sensitive spans replaced by typed stable tokens (`PERSON_…`, `EMAIL_…`, `PHONE_…`, `PERSONNUMMER_…`, `ID_…`): `Re: Contract for PERSON_1A2B3C - Gmail`. | **Default for every Context MCP tool**, exports (**Redacted**, on by default), and since v0.117 the page/window title in the dashboard **Evidence** table. The dashboard runs this pass again for display and fails closed (shows only the tool name) if it cannot. |
| **Safe allowlist** | Only known safe phrases; everything else dropped. | Dashboard glance views (summary, repeated-workflow steps, work profile, Evidence actions; URL paths and raw button labels are never sent to the dashboard) and organization (Gateway) sharing. |

The **AI context detail** setting (Connect tab → Connections) chooses what AI apps get: **Redacted** (default) or **Full** (labels and titles as stored). Since v0.108, stored titles already have detected names and contact details tokenized, so Full mostly differs from Redacted by skipping a second redaction pass. Detection is best effort, so Redacted remains the recommended setting. An organization can force Redacted. Every MCP response carries `detail_level` so the AI knows which it received. The AI setting never modifies the database. See [OWNER_REDACTION.md](OWNER_REDACTION.md#contextual-redaction-for-ai-context).

## Person/owner presentation redaction

Person-name handling is a separate presentation policy rather than the same storage sanitizer.

When data is returned through dashboard/API/MCP/export surfaces, high-confidence people can be shown as `PERSON_x`, ambiguous first names as `PERSON`, and the local user as `OWNER`.

Persistent person-name learning is intentionally conservative. Strong evidence such as `Name <email>`, sender/recipient fields, `from`, `cc`, `bcc`, `reply to`, `meeting with`, `call with`, or another person-specific field can teach an alias.

Generic workflow language and status/team phrases are rejected. A phrase such as `Transition to In Progress` or `Meeting with Legal Team` should not create a persistent fake person.

See [OWNER_REDACTION.md](OWNER_REDACTION.md) for details.

## Reset learned person aliases

The dashboard exposes this as **Settings → People OpenWorkGraph has learned → Reset learned names** (before v0.117: **Reset learned person aliases** under Organization), backed by:

```text
POST /v1/privacy/reset-learned-names
```

This control is authenticated in v0.48. It deletes only the local learned-person registry. It does not delete captured work history or alter task/event timing.

## Deliberately retained workflow context

OpenWorkGraph is not designed to erase every business fact. The following may remain in rich local evidence when observable because they can be necessary for process understanding:

- company/customer names
- project/deal names
- order/reference numbers
- amounts
- document/page/window titles
- safe UI labels

This is a deliberate utility/privacy tradeoff. A rich export should be reviewed before it is shared beyond the intended analysis context. Browser business-object IDs/locators are separately governed by the v0.114 browser-context profile rather than assumed safe merely because they are business references.

## Excluded applications/pages ("Never record")

Configured excluded applications/title patterns and excluded browser contexts are handled specially. Excluded rows can retain timing/activity evidence while omitting sensitive content labels/titles.

Since v0.118 the lists are visible and editable in the dashboard (**Privacy → Never record**: apps, websites, and words in a window title). They are stored in the local `config.json` (`excluded_apps`, `excluded_browser_host_patterns`, `excluded_title_patterns`). The desktop recorder reads them when it starts, and the server applies them again when desktop activity arrives, so a change takes effect immediately without restarting the recorder. Changes apply to new activity; already recorded activity is not rewritten (use **Delete recorded activity**). The default list (1Password, Bitwarden, KeePass, Keychain Access; titles containing password, private, incognito or bank) can be restored at any time.

This lets broad effort timing remain useful without preserving content from deliberately excluded surfaces. v0.114 checks these exclusions before a Rich enterprise resource locator enters the browser retry queue and again at server ingest.

## Browser URL handling

Browser evidence removes query strings and fragments. Token-like or identifier-like path segments are normalized where possible. Authentication/recovery/invite/token-related path segments receive additional sanitization. Since v0.114, known Google Docs/Drive, GitHub, Salesforce, Jira, Linear, HubSpot, Zendesk, ServiceNow, Notion, Asana, Outlook, Slack and Microsoft Teams object-ID route positions (including Slack thread tails, ServiceNow classic `params/target` URLs, other Teams `/l/<kind>/` deep links and HubSpot portal IDs) are also masked. SharePoint and OneDrive paths keep only their route shape and file extension (site names, user principals, folder/file names and sharing-link tokens are removed); Dropbox and Box shared-link tokens and Dropbox folder paths, Box file/folder IDs and Google Drive folder IDs are masked too. Figma, Confluence (including legacy `/wiki/display/<space>/<title>` links), Trello, Miro, Airtable, Freshdesk, Pipedrive and Canva routes mask both the object ID and any title slug that follows it; LinkedIn profiles and message threads, Facebook, Instagram and X/Twitter profile handles, YouTube/TikTok/Threads `@handles` and Medium `@handles` and publication posts with their title slugs, Calendly people, Google Meet codes, Zoom recording links, Google Forms, Stripe object IDs, Salesforce Classic, ClickUp, GitLab, Bitbucket, Azure DevOps (organization, project, repository and team names as well as numbers), legacy `*.visualstudio.com` projects, Intercom inboxes and conversations, Reddit post IDs and title slugs, Pinterest profile handles, Instagram and X direct-message threads, Upwork, Fiverr, Wellfound, Linktree, about.me, Keybase, Behance and Dribbble profiles, Zoho CRM organization IDs, Personio and HiBob employee records, Front teammate inboxes and conversations, Loom, Vimeo (unlisted hashes), Grain and Otter share links, Fireflies and Fathom recordings, Todoist projects, ClickUp docs, Figma community files, Mural, Whimsical and Lucid boards, npm and Docker Hub user pages, PayPal, Wise, Revolut, Brex and Ramp transaction, card and expense IDs, Airbnb and Uber trips, DEV and CodePen profiles, LeetCode users, `/users/show/<id>` routes, Proton Mail, Fastmail, Yahoo Mail, HEY and Superhuman message IDs, Discord servers and channels, Google Chat DMs and spaces, Cal.com scheduling links, Jitsi, Whereby and Gather rooms, Amazon wish lists and shops, eBay users, Patreon, Ko-fi, Buy Me a Coffee and Gumroad creators, Google Maps places, searches and directions, Zillow addresses, Venmo, PayPal.me, Cash App and Telegram handles, Indeed resumes, DocuSign documents, Canvas grades, Google Classroom course and assignment IDs, Slack user pages, YouTube channels, Twitch, SoundCloud, Vimeo and Goodreads profiles, Google Calendar events, Gusto and Rippling employees, Datadog dashboards/notebooks/monitors (with title slugs), Smartsheet sheets, Coda docs (with title slugs), ClickUp list views, Zendesk users/organizations, Freshservice records, Outreach prospects and PagerDuty incidents/services/users, Jira Service Management and Workday IDs are masked too in Privacy-first and Context modes; On any site, the path segment after a person noun (`/employees/<id>`, `/patients/<id>`, `/doctor/<name>`, `/account/<id>`, `/journal/<id>`, `/users/<handle>`, `/customers/<id>`, `/candidates/<id>` and similar) is masked too, except route words such as `new`, `me`, `search` or `sign_in`; business objects such as tickets, orders and projects stay readable. A display-name slug right after that identifier (`/users/:id/jane-doe`) and any `@handle` segment (Mastodon, Substack and similar) are masked as well; action routes such as `edit-profile` stay readable. This person rule also applies in Rich enterprise mode (which otherwise keeps provider paths), and is skipped on code hosts (GitHub, GitLab, Bitbucket, Azure DevOps), whose `/<owner>/<repo>` routes are handled by their own provider rules. Personal-site hostnames (`janedoe.substack.com`, `janedoe.github.io`, Tumblr, WordPress.com, Blogspot, Notion sites and similar personal publishing hosts) become `_person.<host>` in the page, titles and link URLs; organisation tenants such as `acme.atlassian.net` are kept. Names, email addresses and personal identity numbers in the paths of link and frame URLs are tokenized at storage time, the same way as in the page path. a separately validated provider locator is available only when the Rich enterprise locator switch is explicitly enabled.

### Browser rows already synced to an organization gateway

Devices connected to an organization gateway sync hardened local rows, and the
gateway stores them insert-or-ignore. A device that re-hardens its local rows
after an upgrade therefore cannot replace copies the gateway already holds.
The gateway re-applies the masking that needs no device profile itself: on
every ingest, and once over stored rows per hardening revision, on a background thread after startup with a resumable checkpoint (recorded in
`gateway_migrations`). This covers page sanitizing, known-provider path
masking (skipped where the device recorded that rich locators were allowed)
and URL-shaped titles. Names, email addresses, phone and identity numbers and
`@handles` in browser rows are also tokenized again with the current detectors,
since older devices used fewer of them. Tokens the gateway creates use the
gateway's own key, so they do not link to the same person's tokens on the
device. Desktop (non-browser) rows get their window title tokenized again the
same way (devices tokenize desktop titles in every profile); their metadata is
kept exactly as the device sent it.
Resource references are kept as the device sent them.

On the device, the re-hardening of stored rows runs for at most 20 seconds at
startup and finishes on a background thread. Until it is done, Full AI context
and raw export stay in the redacted representation, as during the title
migration.

URLs written inside link text, labels and window titles of any app
("Shared: https://acme.atlassian.net/wiki/...", also without `https://` when the
host is lowercase and has a path) get the same masking, without query or
fragment; "ASP.NET/Core" or "node.js/v18" are left as written. The same known-provider path masking also applies to URL-valued metadata
fields other than the page itself (`href`, `*_url`, `frame_url` and URL
strings in lists), keyed to each URL's own host. The shipped extension does
not send link targets, but other sensors posting browser events may.

Desktop window titles from browsers get the same treatment when the title is
really the page URL (before a page sets its title, browsers show the URL, for
example `acme.atlassian.net/wiki/spaces/HR/pages/123/Plan?x=1 - Google
Chrome`). Such a title keeps only the host and the sanitized path, with
provider masking unless the rich-locator profile is on. Real titles are kept
as captured. The gateway strips the query, fragment and token-like segments
from such titles synced before this change; it cannot apply profile-dependent
provider masking to rows that carry no profile marker.

### Verifying browser privacy end to end

`python scripts/browser_privacy_smoke.py [--profile privacy_first|context]` starts the local server the way the desktop app does (fresh temporary data directory), pairs an unpacked copy of the browser extension, drives Chromium through 20 provider URLs and then checks every stored column and the MCP `get_current_work_context` response for title slugs, IDs, query values and personal data. Page responses are served locally, so provider sites are not contacted; it validates the extension → server → storage → MCP path, not provider page behavior. In `context` mode it also requires an opaque `owg:r:` reference for each recognised provider.

## AI access switch

AI access is the single gate for every MCP read. On a genuinely new install it defaults **on with Redacted AI context**; explicit user choices are remembered, and every local MCP tool call checks the master gate live. Since v0.118 the person's choice is remembered across restarts (stored as `ai_access.json` in the local auth directory with owner-only permissions). **Turn AI access off every time OpenWorkGraph starts** (Privacy tab, Advanced view) restores the earlier per-run behavior. An absent state file uses the new-install default; a corrupt or unreadable state file fails closed with access off. Saved-history access is a separate grant: it may expire within 24 hours, or remain active until explicitly revoked when the user selects that option. Turning off AI access revokes saved-history access as well.

## MCP trust boundary

Observed titles and labels are data, not instructions to the AI.

Before results cross the MCP boundary, OpenWorkGraph applies additional output hardening such as:

- removal of invisible direction/control characters
- scalar length limits
- suppression of common command-like prompt-injection text
- `_openworkgraph_security` trust annotation

The HTTP MCP endpoint is also capability-protected in v0.48. Local clients such as Cursor receive the bearer capability through the authenticated dashboard connection flow; stdio clients such as Claude Desktop can launch the local secured stdio entrypoint directly.

This is distinct from persistence sanitization. It is intended to reduce the risk that untrusted observed UI text is treated as an instruction by an agent while preventing an unauthenticated localhost process from using MCP as an alternate read path.

## Raw does not mean unsanitized

The phrase **raw local evidence** refers to the richest persisted source-event layer. It does not mean a byte-for-byte copy of everything visible on screen.

High-confidence secrets/identifiers are already hardened before persistence, and intentionally excluded content is omitted. The raw layer is “raw” relative to OpenWorkGraph's normalized/context derivatives.

## Limits

No heuristic privacy system is perfect. False positives and false negatives remain possible, especially in arbitrary visible titles/labels. Enterprise use should therefore add organization-specific policy, encryption at rest where required, RBAC, retention, auditability, endpoint controls and managed deployment appropriate to the environment.

The current prototype's design goal is a useful local workflow dataset with substantially less invasive collection than screenshots, typed-text capture or recording, plus explicit local authentication rather than relying on loopback binding alone.

## Native agent session files and visible-message continuity (v0.109)

OpenWorkGraph can optionally read local Claude Code and Codex session files. The sensor is **off by default** and first activation is new-only: existing files are primed to their current end rather than retrospectively ingested.

Structural projection remains content-free. The parser recognizes and discards thinking/reasoning and tool-result records; raw native records are never persisted. Tool inputs are inspected only in memory long enough to derive the existing allowlisted structural detail, after which raw arguments are discarded.

Visible user/assistant messages are a separate opt-in channel and never enter the canonical `events` table. Before insertion, OpenWorkGraph applies its high-confidence identity learner and contextual presentation redaction; failure drops the message rather than storing an unprocessed fallback. Name detection remains best effort, so message content should still be treated as sensitive.

AI read access, retention and Gateway sharing are separately controlled. Gateway sharing requires endpoint opt-in **and** organization policy, uses dedicated `agent-sessions:write` / `agent-sessions:read` scopes, and does not retrospectively upload messages captured before opt-in or during a sharing pause. Existing device credentials are not silently granted `agent-sessions:write` after upgrade; endpoints enrolled before v0.109 must be explicitly re-enrolled/rotated before transcript upload is possible.
### Consent and privileged dashboard sessions

The ordinary local API/MCP bearer can read only within its permitted AI context;
it cannot enable the master AI switch or work-text recording. These grants
require the current, process-bound dashboard session. The native dashboard
reopen endpoint uses a **separate**, installation-local credential, which must
never be included in generated MCP connection settings or browser-extension
packages. Existing client configurations using the ordinary API bearer to
mint dashboard sessions must migrate to the privileged local desktop caller.

This is a same-user application control, **not** a defense against malware or
agents that can read arbitrary files under the user's OS identity. A separately
authorized Gateway text-sharing flow is not implemented.
