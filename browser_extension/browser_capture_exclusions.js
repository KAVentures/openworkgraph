/* Local-only fast path for the dashboard's Never record browser host/title lists.
 * The server remains authoritative at ingest; this prevents excluded activity
 * from being assembled or placed into the extension's offline evidence queue.
 */
(() => {
  const ext = globalThis.browser ?? globalThis.chrome;
  const KEY = "openworkgraph_work_text_exclusions_v1";
  const LOCAL_KEY = "openworkgraph_browser_site_exclusions_v1";
  const DEFAULT_TITLES = ["password", "private", "incognito", "bank"];
  let current = {hosts: [], titles: DEFAULT_TITLES};
  // Set by the server while its settings file is damaged and no saved copy of
  // the lists exists: every page is excluded, whatever the lists say.
  let everything = false;
  let localHosts = [];
  let policyLoaded = false;
  let localPolicyLoaded = false;
  let serverRevision = 0;
  let localRevision = 0;

  function normalize(value) {
    const v = value && typeof value === "object" ? value : {};
    // Entries keep their case: lowercasing would turn a pattern such as \S into \s.
    const bounded = list => Array.isArray(list) ? list.slice(0, 100)
      .map(x => String(x || "").trim().slice(0, 120)).filter(Boolean) : [];
    return {hosts: bounded(v.hosts), titles: bounded(v.titles)};
  }

  // The same rule as matches_any in shared/core/browser_privacy.py: a regular
  // expression searched case-insensitively, or plain text when it is not one.
  function matchesText(value, patterns) {
    const text = String(value || "");
    return (Array.isArray(patterns) ? patterns : []).some(raw => {
      const pattern = String(raw || "");
      if (!pattern) return false;
      try {
        return new RegExp(pattern, "i").test(text);
      } catch (_) {
        return text.toLowerCase().includes(pattern.toLowerCase());
      }
    });
  }

  // The same rule as host_is_excluded in shared/core/browser_privacy.py: an
  // entry is a domain ("example.com", ".example.com" or "*.example.com")
  // covering its subdomains, or a pattern as matchesText reads it.
  function matchesHost(hostname, patterns) {
    const host = String(hostname || "").trim().toLowerCase().replace(/\.+$/, "");
    if (!host) return false;
    return (Array.isArray(patterns) ? patterns : []).some(raw => {
      const pattern = String(raw || "");
      const domain = pattern.trim().toLowerCase().replace(/^\*\./, "").replace(/^\.+/, "");
      return Boolean(domain && (host === domain || host.endsWith("." + domain))) ||
        matchesText(host, [pattern]);
    });
  }

  function setPolicy(value) {
    serverRevision++;
    // A deleted server snapshot is not a request to drop default exclusions.
    current = value === undefined ? {hosts: [], titles: DEFAULT_TITLES} : normalize(value);
    everything = value?.everything === true;
    policyLoaded = true;
  }
  function setLocalPolicy(value) {
    localRevision++;
    localHosts = normalize(value).hosts;
    localPolicyLoaded = true;
  }
  function isExcluded(hostname, title) {
    if (everything) return true;
    // Fail closed until BOTH independent policy sources are loaded. The local
    // OWG server periodically refreshes KEY; it must never clear popup hosts.
    if (!policyLoaded || !localPolicyLoaded) return true;
    return matchesHost(hostname, [...current.hosts, ...localHosts]) ||
      matchesText(title, current.titles);
  }

  // The first event must not bypass a saved exclusion while storage is loading.
  // Subscribe before reading storage. A change notification or live server
  // refresh received during the asynchronous read supersedes that snapshot,
  // even when the older read fails. Track the two policies independently.
  ext.storage.onChanged?.addListener((changes, area) => {
    if (area !== "local") return;
    if (changes?.[KEY]) setPolicy(changes[KEY].newValue);
    if (changes?.[LOCAL_KEY]) setLocalPolicy(changes[LOCAL_KEY].newValue);
  });
  const initialServerRevision = serverRevision;
  const initialLocalRevision = localRevision;
  const serverReady = ext.storage.local.get(KEY)
    .then(data => {
      if (serverRevision !== initialServerRevision) return;
      setPolicy(data && Object.hasOwn(data, KEY) ? data[KEY] : undefined);
    })
    .catch(() => {
      if (serverRevision === initialServerRevision) policyLoaded = false;
    });
  const localReady = ext.storage.local.get(LOCAL_KEY)
    .then(data => {
      if (localRevision !== initialLocalRevision) return;
      setLocalPolicy(data && Object.hasOwn(data, LOCAL_KEY) ? data[LOCAL_KEY] : undefined);
    })
    .catch(() => {
      if (localRevision === initialLocalRevision) localPolicyLoaded = false;
    });
  const ready = Promise.all([serverReady, localReady]);
  globalThis.OWGBrowserExclusions = Object.freeze({ready, setPolicy, isExcluded, matchesHost, matchesText});
})();
