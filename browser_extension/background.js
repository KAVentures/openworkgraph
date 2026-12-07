const API = "http://127.0.0.1:8787";
const ext = globalThis.browser ?? globalThis.chrome;
const manifest = ext.runtime.getManifest();
const SENSOR_VERSION = manifest.version_name || manifest.version || "unknown";
const BROWSER_RUNTIME_ID = globalThis.crypto?.randomUUID?.() || `runtime-${Date.now()}-${Math.random()}`;
const IDENTITY_KEY = "openworkgraph_sensor_id";
const QUEUE_KEY = "openworkgraph_pending_browser_events";
const WORK_CONTEXT_KEY = "openworkgraph_work_context";
const BROWSER_PAUSE_KEY = "openworkgraph_browser_paused_v1";
const EXCLUSIONS_KEY = "openworkgraph_work_text_exclusions_v1";
const LOCAL_SITE_EXCLUSIONS_KEY = "openworkgraph_browser_site_exclusions_v1";
function excludedBrowserPage(page) {
  return globalThis.OWGBrowserExclusions?.isExcluded?.(page?.hostname, page?.title) === true;
}
const recentNav = new Map();
let storageLock = Promise.resolve();
let cachedWorkContext = null;
let cachedWorkContextAt = 0;
// Browser-only pause is separate from desktop capture and sharing choices.
// Fail closed until the persisted state has loaded, including worker restarts.
let browserPaused = true;
const evidencePosts = new Set();
const browserPauseReady = ext.storage.local.get(BROWSER_PAUSE_KEY)
  .then(saved => { browserPaused = saved?.[BROWSER_PAUSE_KEY] === true; })
  .catch(() => { browserPaused = true; });
async function updatePauseBadge() {
  const badge = ext.action ?? ext.browserAction;
  try {
    await badge?.setBadgeText?.({text: browserPaused ? "II" : ""});
    if (browserPaused) await badge?.setBadgeBackgroundColor?.({color: "#a33d2b"});
  } catch (_) {}
}
browserPauseReady.then(updatePauseBadge);

function uuid() {
  return globalThis.crypto?.randomUUID?.() || `evt-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function sanitizePathname(pathname) {
  const sensitive = new Set(["auth","authenticate","callback","confirm","invite","invitation","login","magic","oauth","recover","recovery","reset","signin","token","verify","verification"]);
  const parts = String(pathname || "/").split("/");
  let previous = "";
  return parts.map(part => {
    if (!part) return part;
    let replacement = part;
    if (sensitive.has(String(previous).toLowerCase()) && part.length >= 6) replacement = ":token";
    else if (/^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(part)) replacement = ":id";
    else if (/^\d{7,}$/.test(part)) replacement = ":id";
    else if (/^[0-9a-f]{20,}$/i.test(part) || /^[A-Za-z0-9_-]{24,}$/.test(part)) replacement = ":token";
    previous = part;
    return replacement;
  }).join("/") || "/";
}

function safeUrl(raw) {
  try {
    const u = new URL(raw || "");
    if (u.protocol !== "http:" && u.protocol !== "https:") return null;
    return {origin: u.origin, hostname: u.hostname, pathname: sanitizePathname(u.pathname || "/")};
  } catch (_) {
    return null;
  }
}

function sanitizeUrlString(value) {
  const safe = safeUrl(value);
  if (!safe) return String(value || "");
  return `${safe.origin}${safe.pathname}`;
}

function sanitizeMetadata(value, key = "") {
  if (Array.isArray(value)) return value.map(v => sanitizeMetadata(v, key));
  if (value && typeof value === "object") {
    const out = {};
    for (const [k, v] of Object.entries(value)) {
      const low = String(k).toLowerCase();
      if (low === "pathname" && typeof v === "string") out[k] = sanitizePathname(v);
      else if (typeof v === "string" && (low.includes("url") || ["href","uri","origin","frame_url"].includes(low))) out[k] = sanitizeUrlString(v);
      else out[k] = sanitizeMetadata(v, k);
    }
    return out;
  }
  if (typeof value === "string" && /^https?:\/\//i.test(value)) return sanitizeUrlString(value);
  return value;
}

// Until a document sets its title, browsers report the URL (often without the
// scheme and leading "www.") as the tab title. Such a title would carry the
// query string and unsanitized path into the on-disk retry queue, so it is
// replaced by the sanitized host + path. Mirrors _url_as_title on the server.
function urlTitle(title, hostname, pathname) {
  const text = String(title || "").trim();
  const host = String(hostname || "").trim().toLowerCase();
  if (!text || !host) return title;
  const low = text.toLowerCase();
  const hosts = host.startsWith("www.") ? [host, host.slice(4)] : [host];
  for (const name of hosts) {
    for (const prefix of ["https://", "http://", ""]) {
      const start = prefix + name;
      if (!low.startsWith(start)) continue;
      const rest = low.slice(start.length);
      // ":" only as a port ("Amazon.com: Headphones" is a real title), and a
      // bare scheme-less host only as the browser writes it (lowercase).
      if (["/", "?", "#"].includes(rest.charAt(0)) || /^:\d+(?:[/?#]|$)/.test(rest)
          || (rest === "" && (prefix || text === low))) {
        return host + (pathname && pathname !== "/" ? pathname : "");
      }
    }
  }
  return title;
}

function sanitizeBrowserEvent(body) {
  const out = {...(body || {})};
  const page = out.page || {};
  const rawPage = page.origin ? `${page.origin}${page.pathname || "/"}` : "";
  const safePage = safeUrl(rawPage) || (page.hostname ? {origin: page.origin || "", hostname: String(page.hostname), pathname: sanitizePathname(page.pathname || "/")} : null);
  out.page = safePage
    ? {...safePage, title: String(urlTitle(page.title, safePage.hostname, safePage.pathname) || "").slice(0, 240)}
    : {};
  out.metadata = sanitizeMetadata(out.metadata || {});
  return out;
}

async function sensorId() {
  try {
    const stored = await ext.storage.local.get(IDENTITY_KEY);
    if (stored?.[IDENTITY_KEY]) return String(stored[IDENTITY_KEY]);
    const id = `browser:${uuid()}`;
    await ext.storage.local.set({[IDENTITY_KEY]: id});
    return id;
  } catch (_) {
    return `browser:${BROWSER_RUNTIME_ID}`;
  }
}

async function postDirect(path, body) {
  try {
    const response = await fetch(`${API}${path}`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body),
      cache: "no-store"
    });
    return response.ok;
  } catch (_) {
    return false;
  }
}

// Pause waits for already-started evidence requests before reporting completion.
async function evidencePost(path, body) {
  await browserPauseReady;
  if (browserPaused) return false;
  const request = postDirect(path, body);
  evidencePosts.add(request);
  try { return await request; }
  finally { evidencePosts.delete(request); }
}

async function getJson(path) {
  try {
    const response = await fetch(`${API}${path}`, {method: "GET", cache: "no-store"});
    if (!response.ok) return null;
    return await response.json();
  } catch (_) {
    return null;
  }
}

async function refreshWorkContext() {
  const fresh = await getJson("/v1/browser-context");
  if (!fresh) {
    try { await ext.storage.local.set({openworkgraph_work_text_capture_v1: false, openworkgraph_capture_depth_v1: null}); } catch (_) {}
    return null;
  }
  // Refresh extension-side Never record filters before admitting another event.
  const exclusions = {
    hosts: Array.isArray(fresh.excluded_browser_host_patterns) ? fresh.excluded_browser_host_patterns.slice(0, 100) : [],
    titles: Array.isArray(fresh.excluded_title_patterns) ? fresh.excluded_title_patterns.slice(0, 100) : []
  };
  globalThis.OWGBrowserExclusions?.setPolicy?.(exclusions);
  // Capture depth (#634): only what the local server currently allows; missing means Standard.
  try { await ext.storage.local.set({openworkgraph_capture_depth_v1: fresh.capture_depth && typeof fresh.capture_depth === "object" ? fresh.capture_depth : null}); } catch (_) {}
  // Never persist rich text in browser storage; only the server's live opt-in flag.
  try {
    await ext.storage.local.set({
      openworkgraph_work_text_capture_v1: fresh.work_text_capture === true,
      [EXCLUSIONS_KEY]: exclusions
    });
  } catch (_) {}
  const context = {
    organization_id: String(fresh.organization_id || ""),
    actor_id: String(fresh.actor_id || ""),
    device_id: String(fresh.device_id || ""),
    work_session_id: String(fresh.work_session_id || "")
  };
  cachedWorkContext = context;
  cachedWorkContextAt = Date.now();
  try { await ext.storage.local.set({[WORK_CONTEXT_KEY]: context}); } catch (_) {}
  return context;
}

async function captureWorkContext() {
  if (cachedWorkContext && Date.now() - cachedWorkContextAt < 5000) return cachedWorkContext;
  const fresh = await refreshWorkContext();
  if (fresh) return fresh;
  if (cachedWorkContext) return cachedWorkContext;
  try {
    const stored = await ext.storage.local.get(WORK_CONTEXT_KEY);
    const value = stored?.[WORK_CONTEXT_KEY];
    if (value && typeof value === "object") {
      cachedWorkContext = value;
      return value;
    }
  } catch (_) {}
  return {organization_id: "", actor_id: "", device_id: "", work_session_id: ""};
}

function serializedStorage(fn) {
  const next = storageLock.then(fn, fn);
  storageLock = next.catch(() => {});
  return next;
}

let pauseMutation = Promise.resolve();
function setBrowserPaused(nextPaused) {
  const change = pauseMutation.then(async () => {
    await browserPauseReady;
    if (nextPaused) {
      browserPaused = true; // Gate new evidence before touching storage.
      await ext.storage.local.set({[BROWSER_PAUSE_KEY]: true});
      await Promise.allSettled([...evidencePosts]);
      await serializedStorage(async () => {
        await ext.storage.local.set({[QUEUE_KEY]: []});
      });
      recentNav.clear();
    } else {
      await ext.storage.local.set({[BROWSER_PAUSE_KEY]: false});
      browserPaused = false;
    }
    await updatePauseBadge();
    heartbeat(browserPaused ? "paused" : "connected").catch(() => {});
    return {ok: true, paused: browserPaused};
  });
  pauseMutation = change.catch(() => {});
  return change;
}

async function sanitizePendingBrowserQueue() {
  await browserPauseReady;
  await globalThis.OWGBrowserExclusions?.ready;
  return serializedStorage(async () => {
    try {
      const stored = await ext.storage.local.get(QUEUE_KEY);
      const queue = Array.isArray(stored?.[QUEUE_KEY]) ? stored[QUEUE_KEY] : [];
      const sanitized = browserPaused ? [] : queue.map(sanitizeBrowserEvent)
        .filter(item => !excludedBrowserPage(item.page)).slice(-5000);
      await ext.storage.local.set({[QUEUE_KEY]: sanitized});
      return sanitized.length;
    } catch (_) {
      return 0;
    }
  });
}

async function enqueueBrowserEvent(body) {
  await browserPauseReady;
  return serializedStorage(async () => {
    if (browserPaused) return;
    try {
      const stored = await ext.storage.local.get(QUEUE_KEY);
      const queue = Array.isArray(stored?.[QUEUE_KEY]) ? stored[QUEUE_KEY].map(sanitizeBrowserEvent) : [];
      const safeBody = sanitizeBrowserEvent(body);
      if (excludedBrowserPage(safeBody.page)) return;
      if (!queue.some(x => x?.event_id === safeBody.event_id)) queue.push(safeBody);
      const bounded = queue.slice(-5000);
      await ext.storage.local.set({[QUEUE_KEY]: bounded});
    } catch (_) {}
  });
}

async function flushBrowserQueue() {
  await browserPauseReady;
  // Unsent evidence must not replay before the Never record policy is loaded.
  await globalThis.OWGBrowserExclusions?.ready;
  return serializedStorage(async () => {
    if (browserPaused) return 0;
    try {
      const stored = await ext.storage.local.get(QUEUE_KEY);
      const queue = Array.isArray(stored?.[QUEUE_KEY]) ? stored[QUEUE_KEY].map(sanitizeBrowserEvent)
        .filter(item => !excludedBrowserPage(item.page)) : [];
      if (!queue.length) {
        await ext.storage.local.set({[QUEUE_KEY]: []});
        return 0;
      }
      const remaining = [];
      let delivered = 0;
      for (const item of queue.slice(0, 200)) {
        if (browserPaused) break;
        if (excludedBrowserPage(item.page)) continue;
        if (await evidencePost("/v1/browser-events", item)) delivered += 1;
        else remaining.push(item);
      }
      remaining.push(...queue.slice(200));
      await ext.storage.local.set({[QUEUE_KEY]: browserPaused ? [] : remaining.map(sanitizeBrowserEvent)});
      return delivered;
    } catch (_) {
      return 0;
    }
  });
}

async function sendBrowserEvent(body) {
  await browserPauseReady;
  await globalThis.OWGBrowserExclusions?.ready;
  if (browserPaused || excludedBrowserPage(body.page)) return false;
  const work = await captureWorkContext();
  if (browserPaused || excludedBrowserPage(body.page)) return false;
  const enriched = sanitizeBrowserEvent({
    ...body,
    event_id: body.event_id || uuid(),
    sensor_id: body.sensor_id || await sensorId(),
    sensor_version: SENSOR_VERSION,
    browser_session_id: body.browser_session_id || BROWSER_RUNTIME_ID,
    organization_id: body.organization_id ?? work.organization_id ?? "",
    actor_id: body.actor_id ?? work.actor_id ?? "",
    device_id: body.device_id ?? work.device_id ?? "",
    work_session_id: body.work_session_id ?? work.work_session_id ?? "",
  });
  if (await evidencePost("/v1/browser-events", enriched)) {
    flushBrowserQueue();
    return true;
  }
  if (!browserPaused) await enqueueBrowserEvent(enriched);
  return false;
}

async function heartbeat(status = "connected") {
  await browserPauseReady;
  const id = await sensorId();
  const work = browserPaused ? null : await refreshWorkContext();
  let page = {};
  try {
    const tabs = browserPaused ? [] : await ext.tabs.query({active: true, lastFocusedWindow: true});
    const tab = Array.isArray(tabs) ? tabs[0] : null;
    const safe = safeUrl(tab?.url || "");
    if (safe && !excludedBrowserPage({...safe, title: String(tab?.title || "").slice(0, 240)}))
      page = {...safe, title: String(tab?.title || "").slice(0, 240)};
  } catch (_) {}
  await postDirect("/v1/browser-heartbeat", {
    observed_at: new Date().toISOString(),
    status: browserPaused ? "paused" : status,
    sensor_id: id,
    sensor_version: SENSOR_VERSION,
    browser_session_id: BROWSER_RUNTIME_ID,
    work_session_id: browserPaused ? "" : String(work?.work_session_id || cachedWorkContext?.work_session_id || ""),
    page,
  });
}

async function emitTab(tab, action, extra = {}, urlOverride = null) {
  if (!tab && !urlOverride) return;
  const page = safeUrl(urlOverride || tab?.url);
  if (!page) return;
  await sendBrowserEvent({
    observed_at: new Date().toISOString(),
    action,
    page: {...page, title: String(tab?.title || "").slice(0, 240)},
    target: {},
    metadata: {tab_id: tab?.id ?? extra.tab_id ?? null, window_id: tab?.windowId ?? null, ...extra}
  });
}

function shouldEmitNav(tabId, url, kind) {
  const safe = sanitizeUrlString(url);
  const key = `${kind}:${tabId}:${safe}`;
  const now = Date.now();
  const prev = recentNav.get(key) || 0;
  if (now - prev < 800) return false;
  recentNav.set(key, now);
  if (recentNav.size > 300) {
    for (const [k, at] of recentNav) if (now - at > 30000) recentNav.delete(k);
  }
  return true;
}

// Apply the latest Never record lists again in the background before sending
// untrusted browser text over loopback. Cached content-script policy may lag.
function workTextAllowedByLiveContext(fresh, page, title) {
  if (fresh?.work_text_capture !== true || !page?.hostname) return false;
  const host = String(page.hostname).toLowerCase();
  const titleLower = String(title || "").toLowerCase();
  const blocked = Array.isArray(fresh.excluded_browser_host_patterns)
    ? fresh.excluded_browser_host_patterns : [];
  const terms = Array.isArray(fresh.excluded_title_patterns)
    ? fresh.excluded_title_patterns : [];
  if (blocked.some(item => {
    const value = String(item || "").toLowerCase().trim();
    const pattern = value.startsWith("*.") ? value.slice(2) : value;
    return pattern && (host === pattern || host.endsWith("." + pattern));
  })) return false;
  if (terms.some(item => String(item || "").trim() &&
      titleLower.includes(String(item).toLowerCase()))) return false;
  return true;
}

// A distinct non-queued channel for optional work text; structural telemetry
// never transports page bodies or draft values. The server rechecks consent.
async function deliverWorkTextSnapshot(message, sender) {
  await browserPauseReady;
  await globalThis.OWGBrowserExclusions?.ready;
  if (browserPaused || sender?.frameId !== 0 || !sender?.tab?.active) return;
  const source = safeUrl(sender.tab.url || "");
  if (!source || source.hostname !== String(message.hostname || "").toLowerCase()) return;
  if (excludedBrowserPage({...source, title: sender.tab.title})) return;
  if (sanitizePathname(String(message.pathname || "")) !== source.pathname) return;
  if (!["page", "draft"].includes(message.kind) ||
      typeof message.text !== "string" || !message.text.length || message.text.length > 4000) return;
  const fresh = await getJson("/v1/browser-context"); // live opt-in, never cached on send
  const on = workTextAllowedByLiveContext(fresh, source, sender.tab.title);
  try { await ext.storage.local.set({
    openworkgraph_work_text_capture_v1: fresh?.work_text_capture === true,
    openworkgraph_work_text_exclusions_v1: {
      hosts: Array.isArray(fresh?.excluded_browser_host_patterns) ? fresh.excluded_browser_host_patterns.slice(0,100) : [],
      titles: Array.isArray(fresh?.excluded_title_patterns) ? fresh.excluded_title_patterns.slice(0,100) : []
    }
  }); } catch (_) {}
  if (!on || browserPaused || excludedBrowserPage({...source, title: sender.tab.title})) return;
  // A keyed page identity keeps same-host documents distinct without sending
  // their URL, query, fragment or provider locator to cloud storage.
  const parsed = globalThis.OpenWorkGraphResourceReferences?.parse?.(sender.tab.url || '');
  const secret = await globalThis.OWGBrowserAuth?.pairingSecret?.();
  if (!secret) return;
  const rawPath = new URL(sender.tab.url).pathname;
  const identity = source.hostname + '|' + rawPath + '|' + (parsed?.resolver_locator || '');
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret),
    {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
  const signature = await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(identity));
  const pageIdentity = Array.from(new Uint8Array(signature)).map(x => x.toString(16).padStart(2, '0')).join('');
  if (browserPaused || excludedBrowserPage({...source, title: sender.tab.title})) return;
  await evidencePost("/v1/work-text/ingest", {
    hostname: source.hostname,
    pathname: source.pathname,
    title: String(sender.tab.title || "").slice(0, 240),
    kind: message.kind,
    text: message.text,
    page_identity: pageIdentity,
    context: message.context,
    ...(fresh?.signal_settings?.business_object_references === true && parsed ? {
      resource_reference: parsed
    } : {}),
  });
}

// A changed Never record list also scrubs previously queued, unsent evidence.
ext.storage.onChanged?.addListener((changes, area) => {
  if (area === "local" && (changes?.[EXCLUSIONS_KEY] || changes?.[LOCAL_SITE_EXCLUSIONS_KEY]))
    sanitizePendingBrowserQueue().catch(() => {});
});

ext.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === "owg_browser_pause_state" || message?.type === "owg_browser_pause_set") {
    // Content scripts and webpages cannot mutate the popup's pause control.
    if (sender?.url !== ext.runtime.getURL("popup.html")) {
      sendResponse({ok: false, error: "popup_only"});
      return;
    }
    const result = message.type === "owg_browser_pause_state"
      ? browserPauseReady.then(() => ({ok: true, paused: browserPaused}))
      : (typeof message.paused === "boolean"
          ? setBrowserPaused(message.paused)
          : Promise.reject(new Error("invalid pause value")));
    result.then(sendResponse, () => sendResponse({ok: false, error: "pause_state_unavailable"}));
    return true; // Keep the callback channel open in Chromium and Firefox.
  }
  if (message?.type === "owg_work_text_snapshot") {
    deliverWorkTextSnapshot(message, sender).catch(() => {});
    return;
  }
  if (!message || message.type !== "workflow_observer_event") return;
  const topFrame = message.metadata?.top_frame !== false;
  const pageSource = topFrame ? (message.page?.url || sender.tab?.url || "") : (sender.tab?.url || "");
  const page = safeUrl(pageSource);
  if (!page) return;
  const metadata = {...(message.metadata || {})};
  delete metadata.frame_url;
  metadata.top_frame = topFrame;
  metadata.frame_kind = topFrame ? "top" : "subframe";
  sendBrowserEvent({
    observed_at: message.observed_at || new Date().toISOString(),
    action: String(message.action || "browser_event"),
    page: {...page, title: String(topFrame ? (message.page?.title || sender.tab?.title || "") : (sender.tab?.title || "")).slice(0, 240)},
    target: message.target || {},
    metadata: {...metadata, tab_id: sender.tab?.id ?? null, window_id: sender.tab?.windowId ?? null}
  });
});

ext.tabs.onActivated.addListener(async ({tabId}) => {
  try { await emitTab(await ext.tabs.get(tabId), "tab_activated"); } catch (_) {}
});

ext.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  const candidate = changeInfo.url || (changeInfo.status === "loading" ? tab?.url : null);
  if (!candidate || !safeUrl(candidate)) return;
  if (!shouldEmitNav(tabId, candidate, "tabs")) return;
  await emitTab(tab, "navigation_started", {trigger: "tabs.onUpdated", update_status: changeInfo.status || null}, candidate);
});

if (ext.webNavigation?.onBeforeNavigate) {
  ext.webNavigation.onBeforeNavigate.addListener(async (details) => {
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "before")) return;
    try {
      await emitTab(await ext.tabs.get(details.tabId), "navigation_requested", {trigger: "webNavigation.onBeforeNavigate"}, details.url);
    } catch (_) {
      await emitTab({id: details.tabId}, "navigation_requested", {trigger: "webNavigation.onBeforeNavigate", tab_id: details.tabId}, details.url);
    }
  });
}

if (ext.webNavigation?.onCommitted) {
  ext.webNavigation.onCommitted.addListener(async (details) => {
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "committed")) return;
    try {
      await emitTab(await ext.tabs.get(details.tabId), "navigation_committed", {
        trigger: "webNavigation.onCommitted",
        transition_type: details.transitionType || null,
      }, details.url);
    } catch (_) {
      await emitTab({id: details.tabId}, "navigation_committed", {
        trigger: "webNavigation.onCommitted",
        transition_type: details.transitionType || null,
      }, details.url);
    }
  });
}

if (ext.webNavigation?.onCompleted) {
  ext.webNavigation.onCompleted.addListener(async (details) => {
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "completed")) return;
    try { await emitTab(await ext.tabs.get(details.tabId), "navigation_completed", {trigger: "webNavigation.onCompleted"}, details.url); } catch (_) {}
  });
}

if (ext.webNavigation?.onHistoryStateUpdated) {
  ext.webNavigation.onHistoryStateUpdated.addListener(async (details) => {
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "history")) return;
    try { await emitTab(await ext.tabs.get(details.tabId), "navigation", {trigger: "history_state"}, details.url); } catch (_) {}
  });
}

async function startup(status) {
  await sanitizePendingBrowserQueue();
  await refreshWorkContext();
  await heartbeat(status);
  await flushBrowserQueue();
  try { ext.alarms.create("openworkgraph-flush", {periodInMinutes: 1}); } catch (_) {}
}

ext.runtime.onInstalled.addListener(() => startup("installed"));
if (ext.runtime.onStartup) ext.runtime.onStartup.addListener(() => startup("startup"));
if (ext.alarms?.onAlarm) {
  ext.alarms.onAlarm.addListener((alarm) => {
    if (alarm?.name !== "openworkgraph-flush") return;
    heartbeat("connected");
    flushBrowserQueue();
  });
}

startup("background_started");
