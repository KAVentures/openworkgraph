(() => {
  "use strict";
  const ext = globalThis.browser ?? globalThis.chrome;
  const recent = new Map();
  let cachedPolicy = null;
  let cachedPolicyAt = 0;
  let recentEpoch = -1;

  const SENSOR_NAMESPACE = "openworkgraph-resource-reference-sensor-v1:";

  async function loadPolicy() {
    if (cachedPolicy && Date.now() - cachedPolicyAt < 5000) return cachedPolicy;
    let data = null;
    try {
      if (typeof getJson === "function") data = await getJson("/v1/browser-context");
    } catch (_) {}
    // An unpaired worker or temporary outage must not poison the policy cache.
    if (!data) return null;
    cachedPolicy = {
      settings: data?.signal_settings || {},
      everything_excluded: data?.never_record_everything === true,
      excluded_browser_host_patterns: Array.isArray(data?.excluded_browser_host_patterns) ? data.excluded_browser_host_patterns : [],
      excluded_title_patterns: Array.isArray(data?.excluded_title_patterns) ? data.excluded_title_patterns : [],
    };
    cachedPolicyAt = Date.now();
    return cachedPolicy;
  }

  function allowedHost(candidate) {
    const host = String(candidate?.host || "").toLowerCase();
    const provider = String(candidate?.provider || "");
    if (provider === "gmail") return host === "mail.google.com";
    if (provider === "google_drive") return host === "docs.google.com" || host === "drive.google.com";
    if (provider === "github") return host === "github.com";
    if (provider === "stripe") return host === "dashboard.stripe.com";
    if (provider === "salesforce") return host.endsWith(".salesforce.com") || host.endsWith(".force.com");
    if (provider === "jira") return host.endsWith(".atlassian.net");
    if (provider === "linear") return host === "linear.app";
    if (provider === "chatgpt") return host === "chatgpt.com" || host === "chat.openai.com";
    if (provider === "claude") return host === "claude.ai";
    if (provider === "hubspot") return /^app(?:-[a-z0-9]{1,20})?\.hubspot\.com$/.test(host);
    if (provider === "zendesk") return host.endsWith(".zendesk.com") && host.split(".").length === 3;
    if (provider === "servicenow") return host.endsWith(".service-now.com") && host.split(".").length === 3;
    if (provider === "notion") return host === "www.notion.so" || host === "notion.so";
    if (provider === "asana") return host === "app.asana.com";
    if (provider === "figma") return host === "www.figma.com" || host === "figma.com";
    if (provider === "trello") return host === "trello.com";
    if (provider === "freshdesk") return host.endsWith(".freshdesk.com") && host.split(".").length === 3;
    if (provider === "pipedrive") return host.endsWith(".pipedrive.com") && host.split(".").length === 3;
    if (provider === "gitlab") return host === "gitlab.com";
    if (provider === "azure_devops") return host === "dev.azure.com";
    if (provider === "clickup") return host === "app.clickup.com";
    if (provider === "monday") return host.endsWith(".monday.com") && host.split(".").length === 3 && !["www", "auth", "api", "support"].includes(host.split(".")[0]);
    if (provider === "confluence") return host.endsWith(".atlassian.net") && host.split(".").length === 3;
    if (provider === "onedrive") return host === "onedrive.live.com";
    if (provider === "sharepoint") return /^[a-z0-9-]{1,63}(?:-my)?\.sharepoint\.com$/.test(host);
    if (provider === "teams") return host === "teams.microsoft.com" || host === "teams.cloud.microsoft";
    if (provider === "slack") return host === "app.slack.com" || (host.endsWith(".slack.com") && host.split(".").length === 3 && host !== "api.slack.com");
    if (provider === "outlook") return host === "outlook.office.com" || host === "outlook.office365.com" || host === "outlook.live.com";
    return false;
  }

  // browser_capture_exclusions.js holds the one matching rule, shared with
  // the server. Without it a non-empty list counts as a match.
  function excludedBy(rule, value, patterns) {
    const listed = (patterns || []).filter(item => String(item || ""));
    if (!listed.length) return false;
    const match = globalThis.OWGBrowserExclusions?.[rule];
    return typeof match === "function" ? match(value, listed) : true;
  }

  // Must match _EQUIVALENT_HOSTS in shared/core/resource_references.py.
  const EQUIVALENT_HOSTS = {
    outlook: "outlook.office.com",
    teams: "teams.microsoft.com",
    notion: "www.notion.so",
  };

  function canonical(candidate) {
    const provider = String(candidate?.provider || "").toLowerCase();
    return [
      provider,
      String(candidate?.resource_kind || "").toLowerCase(),
      EQUIVALENT_HOSTS[provider] || String(candidate?.host || "").toLowerCase(),
      String(candidate?.resolver_locator || ""),
    ].join("|");
  }

  async function hmacHex(secret, message) {
    const encoder = new TextEncoder();
    const key = await crypto.subtle.importKey(
      "raw",
      encoder.encode(String(secret || "")),
      {name: "HMAC", hash: "SHA-256"},
      false,
      ["sign"],
    );
    const digest = await crypto.subtle.sign("HMAC", key, encoder.encode(String(message || "")));
    return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, "0")).join("");
  }

  async function sensorResourceRef(candidate) {
    // The durable retry queue lives on disk. Do not place a dictionary-attackable
    // SHA of a short Jira/GitHub/Linear identifier there. The paired extension
    // already has a high-entropy installation secret, so use it to make the
    // queue-side fingerprint opaque. The local server HMACs this value again
    // with a separate installation secret before database persistence.
    let secret = "";
    try { secret = String(await globalThis.OWGBrowserAuth?.pairingSecret?.() || ""); } catch (_) {}
    if (!secret) return "";
    const digest = await hmacHex(secret, SENSOR_NAMESPACE + canonical(candidate));
    return `owg:e:${digest.slice(0, 24)}`;
  }

  async function normalizeCandidate(candidate, includeLocator) {
    if (!candidate || typeof candidate !== "object" || !allowedHost(candidate)) return null;
    const provider = String(candidate.provider || "").toLowerCase();
    const resourceKind = String(candidate.resource_kind || "").toLowerCase();
    const host = String(candidate.host || "").toLowerCase();
    const locator = String(candidate.resolver_locator || "");
    if (!provider || !resourceKind || !locator || locator.length > 320) return null;
    const resourceRef = await sensorResourceRef(candidate);
    if (!resourceRef) return null;
    const out = {
      provider,
      resource_kind: resourceKind,
      host,
      resource_ref: resourceRef,
      resolution: "observed",
    };
    if (includeLocator) out.resolver_locator = locator;
    return out;
  }

  function recentlySent(ref, epoch) {
    if (recentEpoch !== epoch) {
      recent.clear();
      recentEpoch = epoch;
    }
    const key = String(ref?.resource_ref || "");
    if (!key) return true;
    const now = Date.now();
    const previous = recent.get(key) || 0;
    recent.set(key, now);
    if (recent.size > 200) {
      for (const [k, at] of recent) if (now - at > 60000) recent.delete(k);
    }
    return now - previous < 1000;
  }

  async function observeUrl(rawUrl, tab, reason, epoch = browserCaptureEpoch) {
    await browserPauseReady;
    if (!captureAllowed(epoch) || tab?.incognito) return;
    const parser = globalThis.OpenWorkGraphResourceReferences;
    if (!parser?.parse) return;
    const candidate = parser.parse(rawUrl);
    if (!candidate) return;

    const policy = await loadPolicy();
    if (!captureAllowed(epoch) || !policy?.settings.business_object_references || policy.everything_excluded) return;

    let currentTab = tab || null;
    try {
      if (!currentTab?.url && currentTab?.id != null) currentTab = await ext.tabs.get(currentTab.id);
    } catch (_) {}
    // Browsers can expose incognito/private tabs to an extension only after the
    // user explicitly enables extension access there. OWG still treats private
    // browsing as out of scope and never emits evidence from those tabs.
    if (!captureAllowed(epoch) || currentTab?.incognito) return;

    const page = typeof safeUrl === "function" ? safeUrl(rawUrl || currentTab?.url || "") : null;
    if (!page) return;
    const candidateHost = String(candidate.host || "").toLowerCase();
    if (!candidateHost || candidateHost !== String(page.hostname || "").toLowerCase()) return;

    const title = owgCutAtWord(currentTab?.title || "", 240);
    if (excludedBy("matchesHost", page.hostname, policy.excluded_browser_host_patterns)) return;
    // If title exclusions exist, do not emit until a title is actually known.
    // That prevents a rich locator from entering the retry queue before the
    // local exclusion policy can be evaluated.
    if (policy.excluded_title_patterns.length && !title) return;
    if (excludedBy("matchesText", title, policy.excluded_title_patterns)) return;

    // Always send the validated provider locator over authenticated loopback so
    // the local server can maintain its local-only resolver dictionary. Whether
    // that locator enters canonical evidence remains controlled server-side by
    // resource_reference_locators.
    const reference = await normalizeCandidate(candidate, true);
    if (!captureAllowed(epoch) || !reference || recentlySent(reference, epoch)) return;

    await sendBrowserEvent({
      observed_at: new Date().toISOString(),
      action: "resource_reference_observed",
      page: {...page, title},
      target: {},
      metadata: {
        resource_reference: reference,
        resource_reference_reason: String(reason || "navigation").slice(0, 80),
        tab_id: currentTab?.id ?? null,
        window_id: currentTab?.windowId ?? null,
      },
    }, epoch);
  }

  async function observeTab(tabId, rawUrl, reason, epoch = browserCaptureEpoch) {
    await browserPauseReady;
    if (!captureAllowed(epoch)) return;
    try {
      const tab = tabId != null ? await ext.tabs.get(tabId) : null;
      await observeUrl(rawUrl || tab?.url || "", tab, reason, epoch);
    } catch (_) {}
  }

  // Use browser/background navigation signals that OWG already has permission to
  // observe. No page-world history functions are wrapped or modified.
  ext.tabs.onActivated.addListener(({tabId}) => observeTab(tabId, "", "tab_activated"));
  ext.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
    if (changeInfo.url) observeUrl(changeInfo.url, tab, "tab_url_changed");
    else if (changeInfo.status === "complete" && tab?.url) observeUrl(tab.url, tab, "navigation_complete");
  });

  if (ext.webNavigation?.onHistoryStateUpdated) {
    ext.webNavigation.onHistoryStateUpdated.addListener((details) => {
      if (details.frameId === 0) observeTab(details.tabId, details.url, "history_state");
    });
  }
  if (ext.webNavigation?.onCompleted) {
    ext.webNavigation.onCompleted.addListener((details) => {
      if (details.frameId === 0) observeTab(details.tabId, details.url, "web_navigation_complete");
    });
  }

})();
