// Shorten a title without splitting a word: a cut through an email or ID
// leaves a fragment the local detectors can no longer recognise.
function owgCutAtWord(value, max) {
  const text = String(value || "");
  if (text.length <= max) return text;
  const cut = text.slice(0, max);
  if (/\s/.test(text[max])) return cut.trimEnd();
  const space = cut.lastIndexOf(" ");
  return space > 0 ? cut.slice(0, space).trimEnd() : "";
}

const API = "http://127.0.0.1:8787";
const ext = globalThis.browser ?? globalThis.chrome;
const manifest = ext.runtime.getManifest();
const SENSOR_VERSION = manifest.version_name || manifest.version || "unknown";
const BROWSER_RUNTIME_ID = globalThis.crypto?.randomUUID?.() || `runtime-${Date.now()}-${Math.random()}`;
const IDENTITY_KEY = "openworkgraph_sensor_id";
const QUEUE_KEY = "openworkgraph_pending_browser_events";
const WORK_CONTEXT_KEY = "openworkgraph_work_context";
const BROWSER_PAUSE_KEY = "openworkgraph_browser_paused_v1";
const WORKFLOW_CLIPBOARD_KEY = "openworkgraph_last_clipboard_transfer_v2";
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
// Every transition invalidates work that has not yet crossed the final send
// gate. A boolean alone cannot detect pause -> resume during an await.
let browserCaptureEpoch = 0;
function captureAllowed(epoch) {
  return !browserPaused && epoch === browserCaptureEpoch;
}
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
    ? {...safePage, title: owgCutAtWord(String(urlTitle(page.title, safePage.hostname, safePage.pathname) || ""), 240)}
    : {};
  out.metadata = sanitizeMetadata(out.metadata || {});
  return out;
}

// Background startup, navigation and heartbeat can request identity at once.
// Share initialization so the first worker run cannot create several sensor
// identities for the same installation. A failed storage attempt can retry.
let sensorIdentityPending = null;
async function sensorId() {
  if (!sensorIdentityPending) {
    sensorIdentityPending = (async () => {
      try {
        const stored = await ext.storage.local.get(IDENTITY_KEY);
        if (stored?.[IDENTITY_KEY]) return String(stored[IDENTITY_KEY]);
        const id = `browser:${uuid()}`;
        await ext.storage.local.set({[IDENTITY_KEY]: id});
        return id;
      } catch (_) {
        return `browser:${BROWSER_RUNTIME_ID}`;
      }
    })();
  }
  const pending = sensorIdentityPending;
  try { return await pending; }
  finally { if (sensorIdentityPending === pending) sensorIdentityPending = null; }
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
async function evidencePost(path, body, epoch = browserCaptureEpoch, policyOrdinal = null) {
  await browserPauseReady;
  if (browserPaused) return false;
  if (!captureAllowed(epoch)) return false;
  // Recheck at the actual dispatch boundary, not just before an awaited
  // call. A queued heartbeat may outlive an exclusion-policy update.
  if (path === "/v1/browser-heartbeat") {
    if (body.page_state === "observed" && excludedBrowserPage(body.page)) {
      body = {...body, page_state: "withheld", page: {}};
    }
  } else if (path === "/v1/work-text/ingest") {
    if (policyOrdinal !== browserContextAppliedOrdinal || excludedBrowserPage(body)) return false;
  } else if (excludedBrowserPage(body.page)) {
    return false;
  }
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

// Policy responses can complete out of issue order. Keep one ordered apply
// path for context refresh and the separately opted-in work-text channel.
// Do not serialize network reads or block them behind offline event replay.
let browserContextRequestOrdinal = 0;
let browserContextAppliedOrdinal = 0;
let browserContextPolicyTail = Promise.resolve();

async function readBrowserContext(epoch = browserCaptureEpoch) {
  const ordinal = ++browserContextRequestOrdinal;
  const fresh = await getJson("/v1/browser-context");
  if (epoch !== browserCaptureEpoch) return null;
  return {epoch, ordinal, fresh: fresh && typeof fresh === "object" && !Array.isArray(fresh) ? fresh : null};
}

function applyBrowserContext(observation) {
  if (!observation) return Promise.resolve(null);
  const next = browserContextPolicyTail.then(async () => {
    const {epoch, ordinal, fresh} = observation;
    if (epoch !== browserCaptureEpoch || ordinal < browserContextAppliedOrdinal) return null;
    browserContextAppliedOrdinal = ordinal;
    const completeExclusions = Array.isArray(fresh?.excluded_browser_host_patterns) &&
      Array.isArray(fresh?.excluded_title_patterns);
    // The server's settings file is damaged with no saved lists: record no page.
    const everything = fresh?.never_record_everything === true;
    const values = {
      openworkgraph_work_text_capture_v1: fresh?.work_text_capture === true && completeExclusions && !everything,
      openworkgraph_capture_depth_v1: fresh?.capture_depth && typeof fresh.capture_depth === "object" ? fresh.capture_depth : null
    };
    let context = null;
    if (fresh) {
      // A partial/older server response is not permission to clear saved
      // Never record lists. Only an explicit complete list pair replaces them.
      if (completeExclusions || everything) {
        const exclusions = {
          hosts: (fresh.excluded_browser_host_patterns || []).slice(0, 100),
          titles: (fresh.excluded_title_patterns || []).slice(0, 100),
          everything
        };
        globalThis.OWGBrowserExclusions?.setPolicy?.(exclusions);
        values[EXCLUSIONS_KEY] = exclusions;
      }
      context = {
        organization_id: String(fresh.organization_id || ""),
        actor_id: String(fresh.actor_id || ""),
        device_id: String(fresh.device_id || ""),
        work_session_id: String(fresh.work_session_id || "")
      };
      values[WORK_CONTEXT_KEY] = context;
    }
    try { await ext.storage.local.set(values); } catch (_) {}
    if (epoch !== browserCaptureEpoch) return null;
    if (context) {
      cachedWorkContext = context;
      cachedWorkContextAt = Date.now();
    }
    return {fresh, context, ordinal};
  });
  browserContextPolicyTail = next.catch(() => {});
  return next;
}

async function refreshWorkContext(epoch = browserCaptureEpoch) {
  const applied = await applyBrowserContext(await readBrowserContext(epoch));
  return applied?.context || null;
}

async function captureWorkContext(epoch = browserCaptureEpoch) {
  if (cachedWorkContext && Date.now() - cachedWorkContextAt < 5000) return cachedWorkContext;
  const fresh = await refreshWorkContext(epoch);
  if (epoch !== browserCaptureEpoch) return {organization_id: "", actor_id: "", device_id: "", work_session_id: ""};
  if (fresh) return fresh;
  if (cachedWorkContext) return cachedWorkContext;
  try {
    const stored = await ext.storage.local.get(WORK_CONTEXT_KEY);
    const value = stored?.[WORK_CONTEXT_KEY];
    if (epoch === browserCaptureEpoch && value && typeof value === "object") {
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
      browserCaptureEpoch += 1;
      await ext.storage.local.set({[BROWSER_PAUSE_KEY]: true});
      await Promise.allSettled([...evidencePosts]);
      await browserContextPolicyTail;
      await serializedStorage(async () => {
        await ext.storage.local.set({[QUEUE_KEY]: [], [WORKFLOW_CLIPBOARD_KEY]: null});
      });
      recentNav.clear();
    } else if (browserPaused) {
      await browserContextPolicyTail;
      // If an earlier pause could not finish purging storage, retry the
      // purge before reopening capture. Never link clipboard evidence
      // across an explicitly unobserved interval.
      await serializedStorage(async () => {
        await ext.storage.local.set({[QUEUE_KEY]: [], [WORKFLOW_CLIPBOARD_KEY]: null});
      });
      await ext.storage.local.set({[BROWSER_PAUSE_KEY]: false});
      browserCaptureEpoch += 1;
      recentNav.clear();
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
      await ext.storage.local.set(browserPaused ? {[QUEUE_KEY]: [], [WORKFLOW_CLIPBOARD_KEY]: null} : {[QUEUE_KEY]: sanitized});
      return sanitized.length;
    } catch (_) {
      return 0;
    }
  });
}

async function enqueueBrowserEvent(body, epoch = browserCaptureEpoch) {
  await browserPauseReady;
  return serializedStorage(async () => {
    if (!captureAllowed(epoch)) return;
    try {
      const stored = await ext.storage.local.get(QUEUE_KEY);
      const queue = Array.isArray(stored?.[QUEUE_KEY]) ? stored[QUEUE_KEY].map(sanitizeBrowserEvent) : [];
      const safeBody = sanitizeBrowserEvent(body);
      if (!captureAllowed(epoch) || excludedBrowserPage(safeBody.page)) return;
      if (!queue.some(x => x?.event_id === safeBody.event_id)) queue.push(safeBody);
      const bounded = queue.slice(-5000);
      await ext.storage.local.set({[QUEUE_KEY]: bounded});
    } catch (_) {}
  });
}

let queueFlush = null;
function flushBrowserQueue(epoch = browserCaptureEpoch) {
  // Many successful live events can arrive while a single offline replay
  // is draining. Coalesce requests within the same capture generation.
  if (epoch !== browserCaptureEpoch) return Promise.resolve(0);
  if (queueFlush?.epoch === epoch) return queueFlush.promise;
  const entry = {epoch, promise: null};
  const pending = flushBrowserQueueOnce(epoch);
  entry.promise = pending.finally(() => {
    if (queueFlush === entry) queueFlush = null;
  });
  queueFlush = entry;
  return entry.promise;
}

async function flushBrowserQueueOnce(epoch) {
  await browserPauseReady;
  // Unsent evidence must not replay before the Never record policy is loaded.
  await globalThis.OWGBrowserExclusions?.ready;
  return serializedStorage(async () => {
    if (!captureAllowed(epoch)) return 0;
    try {
      const stored = await ext.storage.local.get(QUEUE_KEY);
      const queue = Array.isArray(stored?.[QUEUE_KEY]) ? stored[QUEUE_KEY].map(sanitizeBrowserEvent)
        .filter(item => !excludedBrowserPage(item.page)) : [];
      if (!captureAllowed(epoch)) return 0;
      if (!queue.length) {
        await ext.storage.local.set({[QUEUE_KEY]: []});
        return 0;
      }
      const remaining = [];
      let delivered = 0;
      for (const item of queue.slice(0, 200)) {
        if (!captureAllowed(epoch)) break;
        if (excludedBrowserPage(item.page)) continue;
        if (await evidencePost("/v1/browser-events", item, epoch)) delivered += 1;
        else remaining.push(item);
      }
      remaining.push(...queue.slice(200));
      await ext.storage.local.set({[QUEUE_KEY]: !captureAllowed(epoch) ? [] :
        remaining.map(sanitizeBrowserEvent).filter(item => !excludedBrowserPage(item.page))});
      return delivered;
    } catch (_) {
      return 0;
    }
  });
}

// A page's address is known before its title. These events wait for the title,
// so that a Never record title word also covers the address of that page.
const TITLE_PENDING_ACTIONS = new Set([
  "navigation_requested", "navigation_started", "navigation_committed", "navigation_completed",
  "navigation", "page_view",
]);
const TITLE_POLL_MS = 250;
const TITLE_SETTLE_MS = 1000; // Many apps set the real title just after loading.
const TITLE_WAIT_MS = 10000;

async function titleAllowsPage(body, epoch) {
  const tabId = body.metadata?.tab_id;
  if (!TITLE_PENDING_ACTIONS.has(body.action) || tabId === null || tabId === undefined || !body.page?.origin) return true;
  const address = `${body.page.origin}${body.page.pathname || "/"}`;
  const started = Date.now();
  let arrived = false;
  let titled = false;
  let loadedAt = 0;
  while (captureAllowed(epoch) && Date.now() - started < TITLE_WAIT_MS) {
    let tab;
    try { tab = await ext.tabs.get(tabId); } catch (_) { return titled; } // The tab was closed.
    if (sanitizeUrlString(tab?.url || "") === address) {
      arrived = true;
      const title = String(tab.title || "");
      if (excludedBrowserPage({...body.page, title})) return false;
      // Until a page has a title, the browser shows its address there.
      titled ||= Boolean(title) && !String(tab.url).includes(title);
      if (tab.status !== "loading") {
        titled = true;
        loadedAt ||= Date.now();
        if (Date.now() - loadedAt >= TITLE_SETTLE_MS) return true;
      }
    } else if (arrived) {
      return titled; // The person, or a redirect, went on to another page.
    }
    await new Promise(resolve => setTimeout(resolve, TITLE_POLL_MS));
  }
  // An address that never opened a page, such as a download, has no title to wait for.
  return captureAllowed(epoch) && (titled || !arrived);
}

async function sendBrowserEvent(body, epoch = browserCaptureEpoch) {
  await browserPauseReady;
  await globalThis.OWGBrowserExclusions?.ready;
  if (!captureAllowed(epoch) || excludedBrowserPage(body.page)) return false;
  const work = await captureWorkContext(epoch);
  if (!captureAllowed(epoch) || !await titleAllowsPage(body, epoch)) return false;
  if (!captureAllowed(epoch) || excludedBrowserPage(body.page)) return false;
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
  if (!captureAllowed(epoch) || excludedBrowserPage(enriched.page)) return false;
  if (await evidencePost("/v1/browser-events", enriched, epoch)) {
    if (captureAllowed(epoch)) flushBrowserQueue(epoch);
    return true;
  }
  if (captureAllowed(epoch)) await enqueueBrowserEvent(enriched, epoch);
  return false;
}

let heartbeatTail = Promise.resolve();
async function heartbeat(status = "connected", epoch = browserCaptureEpoch) {
  await browserPauseReady;
  if (epoch !== browserCaptureEpoch) return;
  const paused = browserPaused;
  const id = await sensorId();
  if (epoch !== browserCaptureEpoch) return;
  const work = paused ? null : await refreshWorkContext(epoch);
  if (epoch !== browserCaptureEpoch) return;
  let page = {};
  // A deliberately withheld page is not a transient tabs.query failure.
  // Never send the reason (private/excluded/non-web); just prevent stale
  // active-tab inference on the server.
  let pageState = paused ? "withheld" : "unavailable";
  try {
    const tabs = paused ? [] : await ext.tabs.query({active: true, lastFocusedWindow: true});
    if (epoch !== browserCaptureEpoch) return;
    const tab = Array.isArray(tabs) ? tabs[0] : null;
    if (tab) {
      const safe = safeUrl(tab.url || "");
      const title = owgCutAtWord(String(tab.title || ""), 240);
      if (safe && !tab.incognito && !excludedBrowserPage({...safe, title})) {
        page = {...safe, title};
        pageState = "observed";
      } else {
        pageState = "withheld";
      }
    }
  } catch (_) {}
  if (epoch !== browserCaptureEpoch) return;
  const body = {
    observed_at: new Date().toISOString(),
    status: paused ? "paused" : status,
    sensor_id: id,
    sensor_version: SENSOR_VERSION,
    browser_session_id: BROWSER_RUNTIME_ID,
    work_session_id: paused ? "" : String(work?.work_session_id || cachedWorkContext?.work_session_id || ""),
    page_state: pageState,
    page,
  };
  // An active-tab heartbeat contains evidence too. Include it in the
  // same pause completion barrier as structural and work-text posts.
  // Serialize delivery so a slow paused status cannot overwrite a more
  // recent resumed status. Stale prepared heartbeats never start a post.
  const next = heartbeatTail.then(async () => {
    if (epoch !== browserCaptureEpoch) return;
    if (paused) await postDirect("/v1/browser-heartbeat", body);
    else await evidencePost("/v1/browser-heartbeat", body, epoch);
  });
  heartbeatTail = next.catch(() => {});
  await next;
}

async function emitTab(tab, action, extra = {}, urlOverride = null, epoch = browserCaptureEpoch) {
  if (!captureAllowed(epoch) || tab?.incognito || (!tab && !urlOverride)) return;
  const page = safeUrl(urlOverride || tab?.url);
  if (!page) return;
  // While a page is being opened, the tab still shows the title of the one before it.
  const title = urlOverride && sanitizeUrlString(tab?.url || "") !== sanitizeUrlString(urlOverride) ? "" : tab?.title;
  await sendBrowserEvent({
    observed_at: new Date().toISOString(),
    action,
    page: {...page, title: owgCutAtWord(String(title || ""), 240)},
    target: {},
    metadata: {tab_id: tab?.id ?? extra.tab_id ?? null, window_id: tab?.windowId ?? null, ...extra}
  }, epoch);
}

function shouldEmitNav(tabId, url, kind) {
  const safe = sanitizeUrlString(url);
  const key = `${kind}:${tabId}:${safe}`;
  const now = Date.now();
  const prev = recentNav.get(key) || 0;
  if (now - prev < 800) return false;
  recentNav.delete(key);
  recentNav.set(key, now);
  if (recentNav.size > 300) {
    for (const [k, at] of recentNav) if (now - at > 30000) recentNav.delete(k);
    while (recentNav.size > 300) recentNav.delete(recentNav.keys().next().value);
  }
  return true;
}

// Apply the latest Never record lists again in the background before sending
// untrusted browser text over loopback. Cached content-script policy may lag.
function workTextAllowedByLiveContext(fresh, page, title) {
  if (fresh?.work_text_capture !== true || fresh.never_record_everything === true || !page?.hostname ||
      !Array.isArray(fresh.excluded_browser_host_patterns) || !Array.isArray(fresh.excluded_title_patterns)) return false;
  const blocked = fresh.excluded_browser_host_patterns.filter(item => String(item || "").trim());
  const terms = fresh.excluded_title_patterns.filter(item => String(item || "").trim());
  // browser_capture_exclusions.js holds the one matching rule; without it no
  // listed entry can be checked, so nothing is sent.
  const rules = globalThis.OWGBrowserExclusions;
  if (!rules?.matchesHost || !rules?.matchesText) return !blocked.length && !terms.length;
  return !rules.matchesHost(page.hostname, blocked) && !rules.matchesText(title, terms);
}

// A distinct non-queued channel for optional work text; structural telemetry
// never transports page bodies or draft values. The server rechecks consent.
async function deliverWorkTextSnapshot(message, sender, epoch = browserCaptureEpoch) {
  await browserPauseReady;
  await globalThis.OWGBrowserExclusions?.ready;
  if (!captureAllowed(epoch) || sender?.frameId !== 0 || !sender?.tab?.active || sender.tab.incognito) return;
  const source = safeUrl(sender.tab.url || "");
  if (!source || source.hostname !== String(message.hostname || "").toLowerCase()) return;
  if (excludedBrowserPage({...source, title: sender.tab.title})) return;
  if (sanitizePathname(String(message.pathname || "")) !== source.pathname) return;
  if (!["page", "draft"].includes(message.kind) ||
      typeof message.text !== "string" || !message.text.length || message.text.length > 4000) return;
  // Live opt-in, never cached on send. Share the same ordered policy
  // application path as structural capture; an older response cannot
  // re-enable a setting after a newer response revoked it.
  const applied = await applyBrowserContext(await readBrowserContext(epoch));
  const fresh = applied?.fresh;
  const on = workTextAllowedByLiveContext(fresh, source, sender.tab.title);
  if (!on || !captureAllowed(epoch) || applied?.ordinal !== browserContextAppliedOrdinal ||
      excludedBrowserPage({...source, title: sender.tab.title})) return;
  // A keyed page identity keeps same-host documents distinct without sending
  // their URL, query, fragment or provider locator to cloud storage.
  const parsed = globalThis.OpenWorkGraphResourceReferences?.parse?.(sender.tab.url || '');
  const secret = await globalThis.OWGBrowserAuth?.pairingSecret?.();
  if (!secret || !captureAllowed(epoch)) return;
  const rawPath = new URL(sender.tab.url).pathname;
  const identity = source.hostname + '|' + rawPath + '|' + (parsed?.resolver_locator || '');
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret),
    {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
  const signature = await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(identity));
  const pageIdentity = Array.from(new Uint8Array(signature)).map(x => x.toString(16).padStart(2, '0')).join('');
  if (!captureAllowed(epoch) || applied?.ordinal !== browserContextAppliedOrdinal ||
      excludedBrowserPage({...source, title: sender.tab.title})) return;
  await evidencePost("/v1/work-text/ingest", {
    hostname: source.hostname,
    pathname: source.pathname,
    title: owgCutAtWord(String(sender.tab.title || ""), 240),
    kind: message.kind,
    text: message.text,
    page_identity: pageIdentity,
    context: message.context,
    ...(fresh?.signal_settings?.business_object_references === true && parsed ? {
      resource_reference: parsed
    } : {}),
  }, epoch, applied.ordinal);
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
  if (!message || message.type !== "workflow_observer_event" || sender?.tab?.incognito) return;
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
    page: {...page, title: owgCutAtWord(String(topFrame ? (message.page?.title || sender.tab?.title || "") : (sender.tab?.title || "")), 240)},
    target: message.target || {},
    metadata: {...metadata, tab_id: sender.tab?.id ?? null, window_id: sender.tab?.windowId ?? null}
  });
});

ext.tabs.onActivated.addListener(async ({tabId}) => {
  const epoch = browserCaptureEpoch;
  await browserPauseReady;
  if (!captureAllowed(epoch)) return;
  try { await emitTab(await ext.tabs.get(tabId), "tab_activated", {}, null, epoch); } catch (_) {}
});

ext.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  const epoch = browserCaptureEpoch;
  await browserPauseReady;
  if (!captureAllowed(epoch) || tab?.incognito) return;
  const candidate = changeInfo.url || (changeInfo.status === "loading" ? tab?.url : null);
  if (!candidate || !safeUrl(candidate)) return;
  if (!shouldEmitNav(tabId, candidate, "tabs")) return;
  await emitTab(tab, "navigation_started", {trigger: "tabs.onUpdated", update_status: changeInfo.status || null}, candidate, epoch);
});

if (ext.webNavigation?.onBeforeNavigate) {
  ext.webNavigation.onBeforeNavigate.addListener(async (details) => {
    const epoch = browserCaptureEpoch;
    await browserPauseReady;
    if (!captureAllowed(epoch)) return;
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "before")) return;
    try {
      await emitTab(await ext.tabs.get(details.tabId), "navigation_requested", {trigger: "webNavigation.onBeforeNavigate"}, details.url, epoch);
    } catch (_) {
      await emitTab({id: details.tabId}, "navigation_requested", {trigger: "webNavigation.onBeforeNavigate", tab_id: details.tabId}, details.url, epoch);
    }
  });
}

if (ext.webNavigation?.onCommitted) {
  ext.webNavigation.onCommitted.addListener(async (details) => {
    const epoch = browserCaptureEpoch;
    await browserPauseReady;
    if (!captureAllowed(epoch)) return;
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "committed")) return;
    try {
      await emitTab(await ext.tabs.get(details.tabId), "navigation_committed", {
        trigger: "webNavigation.onCommitted",
        transition_type: details.transitionType || null,
      }, details.url, epoch);
    } catch (_) {
      await emitTab({id: details.tabId}, "navigation_committed", {
        trigger: "webNavigation.onCommitted",
        transition_type: details.transitionType || null,
      }, details.url, epoch);
    }
  });
}

if (ext.webNavigation?.onCompleted) {
  ext.webNavigation.onCompleted.addListener(async (details) => {
    const epoch = browserCaptureEpoch;
    await browserPauseReady;
    if (!captureAllowed(epoch)) return;
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "completed")) return;
    try { await emitTab(await ext.tabs.get(details.tabId), "navigation_completed", {trigger: "webNavigation.onCompleted"}, details.url, epoch); } catch (_) {}
  });
}

if (ext.webNavigation?.onHistoryStateUpdated) {
  ext.webNavigation.onHistoryStateUpdated.addListener(async (details) => {
    const epoch = browserCaptureEpoch;
    await browserPauseReady;
    if (!captureAllowed(epoch)) return;
    if (details.frameId !== 0 || !safeUrl(details.url)) return;
    if (!shouldEmitNav(details.tabId, details.url, "history")) return;
    try { await emitTab(await ext.tabs.get(details.tabId), "navigation", {trigger: "history_state"}, details.url, epoch); } catch (_) {}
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
