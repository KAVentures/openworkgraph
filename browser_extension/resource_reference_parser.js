(function (root) {
  "use strict";

  const SAFE_ID = /^[A-Za-z0-9_-]{8,200}$/;
  const ISSUE_KEY = /^[A-Z][A-Z0-9]{1,20}-[1-9][0-9]{0,10}$/;
  const SALESFORCE_ID = /^[A-Za-z0-9]{15}(?:[A-Za-z0-9]{3})?$/;
  const GITHUB_PART = /^[A-Za-z0-9_.-]{1,100}$/;
  const WORKSPACE = /^[A-Za-z0-9_-]{1,100}$/;
  const GMAIL_DIRECT_THREAD_ROUTES = new Set([
    "inbox", "all", "sent", "drafts", "spam", "trash", "starred", "snoozed", "important"
  ]);

  function candidate(provider, resourceKind, resolverLocator, host) {
    return {
      provider,
      resource_kind: resourceKind,
      resolver_locator: resolverLocator,
      host: String(host || "").toLowerCase(),
      resolution: "observed",
    };
  }

  function parseGoogleWorkspace(u) {
    const parts = u.pathname.split("/").filter(Boolean);
    const kindByPrefix = {
      document: "document",
      spreadsheets: "spreadsheet",
      presentation: "presentation",
    };
    const prefix = parts[0];
    if (u.hostname === "docs.google.com" && Object.hasOwn(kindByPrefix, prefix) && parts[1] === "d" && SAFE_ID.test(parts[2] || "")) {
      const kind = kindByPrefix[prefix];
      return candidate("google_drive", kind, `${kind}:${parts[2]}`, u.hostname);
    }
    if (u.hostname === "drive.google.com" && parts[0] === "file" && parts[1] === "d" && SAFE_ID.test(parts[2] || "")) {
      return candidate("google_drive", "file", `file:${parts[2]}`, u.hostname);
    }
    return null;
  }

  function parseGmail(u) {
    if (u.hostname !== "mail.google.com") return null;
    const fragment = String(u.hash || "").replace(/^#/, "");
    if (!fragment) return null;
    const parts = fragment.split("/").filter(Boolean);
    const route = String(parts[0] || "").toLowerCase();
    let raw = "";

    // Only treat shapes that positively identify a conversation as resource
    // references. In particular, #search/<query> is user-entered search content
    // and must never be mistaken for a thread locator merely because it looks
    // token-like. Search-result conversations have at least one segment between
    // the route name and the final thread token.
    if (GMAIL_DIRECT_THREAD_ROUTES.has(route) && parts.length === 2) {
      raw = parts[1] || "";
    } else if (route === "search" && parts.length >= 3) {
      raw = parts[parts.length - 1] || "";
    } else {
      return null;
    }

    if (!/^[A-Za-z0-9_-]{12,80}$/.test(raw)) return null;
    return candidate("gmail", "thread_locator", `web-thread:${raw}`, u.hostname);
  }

  function parseGithub(u) {
    if (u.hostname !== "github.com") return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length < 4 || !GITHUB_PART.test(parts[0] || "") || !GITHUB_PART.test(parts[1] || "")) return null;
    const number = parts[3] || "";
    if (!/^[1-9][0-9]{0,9}$/.test(number)) return null;
    if (parts[2] === "pull") return candidate("github", "pull_request", `${parts[0]}/${parts[1]}/pull/${number}`, u.hostname);
    if (parts[2] === "issues") return candidate("github", "issue", `${parts[0]}/${parts[1]}/issues/${number}`, u.hostname);
    return null;
  }

  function parseStripe(u) {
    if (u.hostname !== "dashboard.stripe.com" || u.search || u.hash) return null;
    const chunks = u.pathname.split("/").filter(Boolean);
    // Stripe's Dashboard can prefix a selected account; accept only a
    // well-formed account ID, never arbitrary tenant or session path segments.
    let parts = chunks;
    if (/^acct_[A-Za-z0-9]{8,90}$/.test(parts[0] || "")) parts = parts.slice(1);
    if (parts[0] === "test") parts = parts.slice(1);
    if (parts.length !== 2) return null;
    const [section, id] = parts;
    if (section === "invoices" && /^in_[A-Za-z0-9]{10,90}$/.test(id)) {
      return candidate("stripe", "invoice", "invoice:" + id, u.hostname);
    }
    if (section === "refunds" && /^re_[A-Za-z0-9]{10,90}$/.test(id)) {
      return candidate("stripe", "refund", "refund:" + id, u.hostname);
    }
    return null;
  }

  function parseSalesforce(u) {
    const host = u.hostname.toLowerCase();
    if (!(host.endsWith(".salesforce.com") || host.endsWith(".force.com"))) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    const r = parts.indexOf("r");
    if (r < 0 || r + 2 >= parts.length) return null;
    const objectType = parts[r + 1] || "";
    const recordId = parts[r + 2] || "";
    if (!/^[A-Za-z][A-Za-z0-9_]{0,79}$/.test(objectType) || !SALESFORCE_ID.test(recordId)) return null;
    return candidate("salesforce", "record", `${objectType}:${recordId}`, host);
  }

  function parseJira(u) {
    const host = u.hostname.toLowerCase();
    if (!host.endsWith(".atlassian.net")) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    const browse = parts.indexOf("browse");
    const key = browse >= 0 ? (parts[browse + 1] || "") : "";
    if (!ISSUE_KEY.test(key)) return null;
    return candidate("jira", "issue", key, host);
  }

  function parseLinear(u) {
    if (u.hostname !== "linear.app") return null;
    const parts = u.pathname.split("/").filter(Boolean);
    const issue = parts.indexOf("issue");
    if (issue <= 0) return null;
    const workspace = parts[issue - 1] || "";
    const key = parts[issue + 1] || "";
    if (!WORKSPACE.test(workspace) || !ISSUE_KEY.test(key)) return null;
    return candidate("linear", "issue", `${workspace}:${key}`, u.hostname);
  }

  // Must stay identical to shared/core/resource_references.py.
  const HUBSPOT_HOST = /^app(?:-[a-z0-9]{1,20})?\.hubspot\.com$/;
  const HUBSPOT_LOCATOR = /^[1-9][0-9]{0,11}:[0-9]{1,2}-[0-9]{1,12}:[1-9][0-9]{0,19}$/;
  const HUBSPOT_LEGACY_TYPES = {contact: "0-1", company: "0-2", deal: "0-3", ticket: "0-5"};
  function parseHubspot(u) {
    const host = u.hostname.toLowerCase();
    if (!HUBSPOT_HOST.test(host)) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length < 4 || parts[0] !== "contacts") return null;
    let objectType, recordId;
    if (parts.length >= 5 && parts[2] === "record") {
      objectType = parts[3]; recordId = parts[4];
    } else {
      objectType = Object.prototype.hasOwnProperty.call(HUBSPOT_LEGACY_TYPES, parts[2]) ? HUBSPOT_LEGACY_TYPES[parts[2]] : "";
      recordId = parts[3];
    }
    const locator = `${parts[1]}:${objectType}:${recordId}`;
    if (!objectType || !HUBSPOT_LOCATOR.test(locator)) return null;
    return candidate("hubspot", "record", locator, host);
  }

  function parseZendesk(u) {
    const host = u.hostname.toLowerCase();
    if (!host.endsWith(".zendesk.com") || host.split(".").length !== 3) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length < 3 || parts[0] !== "agent" || parts[1] !== "tickets") return null;
    if (!/^[1-9][0-9]{0,15}$/.test(parts[2])) return null;
    return candidate("zendesk", "ticket", "ticket:" + parts[2], host);
  }

  // Workspace routes only; classic nav_to.do?uri=... carries the record in the query.
  function parseServicenow(u) {
    const host = u.hostname.toLowerCase();
    if (!host.endsWith(".service-now.com") || host.split(".").length !== 3) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length < 5 || parts[0] !== "now") return null;
    const index = parts.indexOf("record");
    if (index < 0 || index + 2 >= parts.length) return null;
    const locator = `${parts[index + 1]}:${parts[index + 2].toLowerCase()}`;
    if (!/^[a-z][a-z0-9_]{0,79}:[0-9a-f]{32}$/.test(locator)) return null;
    return candidate("servicenow", "record", locator, host);
  }

  // The slug carries the page title; only the trailing page ID is kept.
  function parseNotion(u) {
    const host = u.hostname.toLowerCase();
    if (host !== "www.notion.so" && host !== "notion.so") return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length < 1 || parts.length > 2) return null;
    const match = /^(?:.*-)?([0-9a-f]{32})$/.exec(parts[parts.length - 1]);
    return match ? candidate("notion", "page", "page:" + match[1], host) : null;
  }

  function parseAsana(u) {
    if (u.hostname.toLowerCase() !== "app.asana.com") return null;
    const parts = u.pathname.split("/").filter(Boolean);
    let task = "";
    const reserved = ["home", "inbox", "portfolio", "portfolios", "search", "goals", "goal",
      "my-tasks", "reporting", "dashboard", "team", "profile", "workload"];
    if (parts[0] === "0" && parts.length >= 3 && !reserved.includes(parts[1])) task = parts[2];
    else if (parts[0] === "1" && parts.includes("task")) task = parts[parts.indexOf("task") + 1] || "";
    return /^[1-9][0-9]{0,19}$/.test(task) ? candidate("asana", "task", "task:" + task, "app.asana.com") : null;
  }

  const OUTLOOK_HOSTS = new Set(["outlook.office.com", "outlook.office365.com", "outlook.live.com"]);
  function parseOutlook(u) {
    const host = u.hostname.toLowerCase();
    if (!OUTLOOK_HOSTS.has(host)) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length < 3 || parts[0] !== "mail") return null;
    let item = "";
    const id = parts.indexOf("id", 1);
    if (id > 0) item = parts[id + 1] || "";
    else if (parts[1] === "deeplink" && parts[2] === "read") item = parts[3] || "";
    if (!/^[A-Za-z0-9_%-]{20,400}$/.test(item)) return null;
    return candidate("outlook", "message", "message:" + item, host);
  }

  const TEAMS_THREAD = "19:[A-Za-z0-9_.-]{10,200}@thread\\.(?:tacv2|skype|v2)";
  function parseTeams(u) {
    const host = u.hostname.toLowerCase();
    if (host !== "teams.microsoft.com" && host !== "teams.cloud.microsoft") return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length < 3 || parts[0] !== "l") return null;
    let thread;
    try { thread = decodeURIComponent(parts[2]); } catch (_) { return null; }
    if (parts[1] === "message" && parts.length >= 4) {
      const locator = `message:${thread}:${parts[3]}`;
      return new RegExp(`^message:${TEAMS_THREAD}:[1-9][0-9]{9,19}$`).test(locator) ? candidate("teams", "message", locator, host) : null;
    }
    if (parts[1] === "channel") {
      // The trailing segment is the channel display name; never kept.
      const locator = `channel:${thread}`;
      return new RegExp(`^channel:${TEAMS_THREAD}$`).test(locator) ? candidate("teams", "channel", locator, host) : null;
    }
    return null;
  }

  const SHAREPOINT_HOST = /^[a-z0-9-]{1,63}(?:-my)?\.sharepoint\.com$/;
  function parseSharePoint(u) {
    const host = u.hostname.toLowerCase();
    if (!SHAREPOINT_HOST.test(host)) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (!parts.length || parts[parts.length - 1].toLowerCase() !== "doc.aspx") return null;
    // Only the sourcedoc GUID (a file identifier, not content) is read.
    const values = u.searchParams.getAll("sourcedoc");
    const guid = values.length === 1 ? values[0].replace(/^\{|\}$/g, "").toLowerCase() : "";
    const locator = "document:" + guid;
    return /^document:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(locator)
      ? candidate("sharepoint", "document", locator, host) : null;
  }

  function parseWorkApps(u) {
    const host = u.hostname.toLowerCase();
    const parts = u.pathname.split("/").filter(Boolean);
    if ((host === "www.figma.com" || host === "figma.com") && parts.length >= 2
        && ["file", "design", "board", "proto", "slides", "deck"].includes(parts[0])
        && /^[A-Za-z0-9]{10,40}$/.test(parts[1])) {
      return candidate("figma", "file", "file:" + parts[1], host);
    }
    if (host === "trello.com" && parts.length >= 2 && (parts[0] === "b" || parts[0] === "c")
        && /^[A-Za-z0-9]{8}$/.test(parts[1])) {
      const kind = parts[0] === "b" ? "board" : "card";
      return candidate("trello", kind, `${kind}:${parts[1]}`, host);
    }
    const sub = host.split(".").length === 3;
    if (sub && host.endsWith(".freshdesk.com") && parts.length >= 3 && parts[0] === "a" && parts[1] === "tickets"
        && /^[1-9][0-9]{0,15}$/.test(parts[2])) {
      return candidate("freshdesk", "ticket", "ticket:" + parts[2], host);
    }
    if (sub && host.endsWith(".pipedrive.com") && parts.length >= 2
        && ["deal", "person", "organization"].includes(parts[0]) && /^[1-9][0-9]{0,15}$/.test(parts[1])) {
      return candidate("pipedrive", parts[0], `${parts[0]}:${parts[1]}`, host);
    }
    if (host === "gitlab.com") {
      // namespace (with subgroups)/project/-/merge_requests|issues/N
      const dash = parts.indexOf("-");
      if (dash >= 2 && dash <= 10 && parts.length >= dash + 3
          && (parts[dash + 1] === "merge_requests" || parts[dash + 1] === "issues")
          && /^[1-9][0-9]{0,9}$/.test(parts[dash + 2])
          && parts.slice(0, dash).every(p => /^[A-Za-z0-9_.-]{1,100}$/.test(p))) {
        const kind = parts[dash + 1] === "merge_requests" ? "merge_request" : "issue";
        return candidate("gitlab", kind, `${kind}:${parts.slice(0, dash).join("/")}!${parts[dash + 2]}`, host);
      }
    }
    if (host === "dev.azure.com" && parts.length >= 5 && /^[A-Za-z0-9][A-Za-z0-9-]{0,49}$/.test(parts[0])) {
      // Numbers are unique per organization; project and repository names are not kept.
      if (parts[2] === "_workitems" && parts[3] === "edit" && /^[1-9][0-9]{0,9}$/.test(parts[4])) {
        return candidate("azure_devops", "work_item", `work_item:${parts[0]}!${parts[4]}`, host);
      }
      if (parts.length >= 6 && parts[2] === "_git" && parts[4] === "pullrequest" && /^[1-9][0-9]{0,9}$/.test(parts[5])) {
        return candidate("azure_devops", "pull_request", `pull_request:${parts[0]}!${parts[5]}`, host);
      }
    }
    if (host === "app.clickup.com" && parts.length === 2 && parts[0] === "t" && /^[a-z0-9]{6,12}$/.test(parts[1])) {
      return candidate("clickup", "task", "task:" + parts[1], host);
    }
    if (sub && host.endsWith(".monday.com") && !["www", "auth", "api", "support"].includes(host.split(".")[0])
        && parts.length >= 4 && parts[0] === "boards" && parts[2] === "pulses"
        && /^[1-9][0-9]{0,19}$/.test(parts[1]) && /^[1-9][0-9]{0,19}$/.test(parts[3])) {
      return candidate("monday", "item", "item:" + parts[3], host);
    }
    return null;
  }

  function parseConfluence(u) {
    const host = u.hostname.toLowerCase();
    if (!host.endsWith(".atlassian.net") || host.split(".").length !== 3) return null;
    const parts = u.pathname.split("/").filter(Boolean);
    // Only the numeric page ID is kept; the space key and title slug are not.
    if (parts.length < 5 || parts[0] !== "wiki" || parts[1] !== "spaces" || parts[3] !== "pages"
        || !/^[1-9][0-9]{0,19}$/.test(parts[4])) return null;
    return candidate("confluence", "page", "page:" + parts[4], host);
  }

  function parseOneDrive(u) {
    if (u.hostname.toLowerCase() !== "onedrive.live.com") return null;
    const parts = u.pathname.split("/").filter(Boolean);
    if (parts.length !== 1 || !["edit.aspx", "view.aspx", "edit", "view"].includes(parts[0].toLowerCase())) return null;
    // Only the resid file identifier is read.
    const values = u.searchParams.getAll("resid");
    const locator = "document:" + (values.length === 1 ? values[0].toLowerCase() : "");
    return /^document:[0-9a-f]{16}![1-9][0-9]{0,11}$/.test(locator)
      ? candidate("onedrive", "document", locator, "onedrive.live.com") : null;
  }

  function parseSlack(u) {
    const host = u.hostname.toLowerCase();
    const parts = u.pathname.split("/").filter(Boolean);
    if (host === "app.slack.com") {
      if (parts.length < 3 || parts[0] !== "client") return null;
      const locator = `channel:${parts[1]}:${parts[2]}`;
      return /^channel:T[A-Z0-9]{8,12}:[CDG][A-Z0-9]{8,12}$/.test(locator) ? candidate("slack", "channel", locator, host) : null;
    }
    if (!host.endsWith(".slack.com") || host.split(".").length !== 3 || host === "api.slack.com") return null;
    if (parts.length !== 3 || parts[0] !== "archives" || !/^p[0-9]{16}$/.test(parts[2])) return null;
    const locator = `message:${parts[1]}:${parts[2].slice(1, 11)}.${parts[2].slice(11)}`;
    return /^message:[CDG][A-Z0-9]{8,12}:[0-9]{10}\.[0-9]{6}$/.test(locator) ? candidate("slack", "message", locator, host) : null;
  }

  // AI conversations are resources, not message text. The validated object
  // identifier stays in the local-only resolver; only a keyed opaque
  // resource_ref is allowed into ordinary synced evidence.
  const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  function parseAIConversation(u) {
    const host = u.hostname.toLowerCase();
    const parts = u.pathname.split("/").filter(Boolean);
    if (u.search || u.hash) return null; // do not infer identifiers from content-bearing query/fragment
    if ((host === "chatgpt.com" || host === "chat.openai.com")
        && parts.length === 2 && parts[0] === "c" && UUID.test(parts[1])) {
      return candidate("chatgpt", "conversation", "conversation:" + parts[1].toLowerCase(), host);
    }
    if (host === "claude.ai" && parts.length === 2
        && parts[0] === "chat" && UUID.test(parts[1])) {
      return candidate("claude", "conversation", "conversation:" + parts[1].toLowerCase(), host);
    }
    return null;
  }

  function parse(raw) {
    if (typeof raw !== "string" || !raw || raw.length > 16384 || /[\x00-\x1f\x7f\\]/.test(raw)) return null;
    // Inspect the input path before WHATWG URL resolves dot segments. Python's
    // URL parser preserves them; neither side should invent a resource route.
    const input = raw.replace(/^ +| +$/g, "");
    const authority = /^[a-z][a-z0-9+.-]*:\/\/([^/?#]+)([^?#]*)/i.exec(input);
    if (!authority || !/^[A-Za-z0-9.-]+(?::[0-9]+)?$/.test(authority[1])
        || authority[2].split("/").some(part => /^(?:\.|%2e){1,2}$/i.test(part))) return null;
    let u;
    try {
      u = new URL(input);
    } catch (_) {
      return null;
    }
    if ((u.protocol !== "http:" && u.protocol !== "https:") || u.username || u.password || u.port
        || u.hostname.length > 253
        || !u.hostname.split(".").every(label => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))) return null;
    return parseGoogleWorkspace(u) || parseGmail(u) || parseGithub(u) || parseStripe(u) || parseSalesforce(u) || parseJira(u) || parseLinear(u) || parseAIConversation(u)
      || parseHubspot(u) || parseZendesk(u) || parseServicenow(u)
      || parseNotion(u) || parseAsana(u) || parseOutlook(u) || parseSlack(u) || parseTeams(u) || parseSharePoint(u) || parseOneDrive(u) || parseConfluence(u) || parseWorkApps(u);
  }

  const api = {parse};
  root.OpenWorkGraphResourceReferences = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
