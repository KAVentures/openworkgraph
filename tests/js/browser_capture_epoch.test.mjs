import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';

const PAUSE = 'openworkgraph_browser_paused_v1';
const QUEUE = 'openworkgraph_pending_browser_events';
const CLIPBOARD = 'openworkgraph_last_clipboard_transfer_v2';
const IDENTITY = 'openworkgraph_sensor_id';
const root = new URL('../../browser_extension/', import.meta.url);
const read = name => fs.readFileSync(new URL(name, root), 'utf8');
const copy = value => JSON.parse(JSON.stringify(value));
const tick = () => new Promise(resolve => setImmediate(resolve));

function barrier() {
  let entered, release;
  const waiting = new Promise(resolve => { entered = resolve; });
  const held = new Promise(resolve => { release = resolve; });
  return {waiting, release, async block() { entered(); await held; }};
}

function browserEvent(action = 'click', id = 'fresh') {
  return {event_id: id, observed_at: '2026-12-01T10:00:00Z', action,
    page: {origin: 'https://example.com', hostname: 'example.com', pathname: '/work', title: 'Work'},
    target: {tag: 'button'}, metadata: {tab_id: 3, window_id: 1}};
}

async function setup({paused = false, resource = false, exclusions = [], signals = true} = {}) {
  const stored = {[PAUSE]: paused, [QUEUE]: [], [IDENTITY]: 'browser:stable',
    openworkgraph_work_text_exclusions_v1: {hosts: exclusions, titles: []}};
  const hooks = {};
  const requests = [];
  const listeners = {};
  const event = name => ({addListener(fn) { (listeners[name] ??= []).push(fn); }});
  const tab = {id: 3, windowId: 1, active: true,
    url: 'https://github.com/acme/project/pull/42', title: 'Work'};
  const policy = {device_id: 'device-1', work_session_id: 'work-1', work_text_capture: true,
    excluded_browser_host_patterns: exclusions, excluded_title_patterns: [],
    signal_settings: {business_object_references: resource, performance_timing: true, file_upload_category: false}};
  const extension = {
    runtime: {getManifest: () => ({version: '1.16.0'}), getURL: name => 'chrome-extension://owg/'+name,
      onMessage: event('message'), onInstalled: event('installed'), onStartup: event('startup')},
    storage: {local: {
      async get(key) {
        if (hooks.get) await hooks.get(key);
        return typeof key === 'string' ? {[key]: stored[key]} : {...stored};
      },
      async set(values) {
        if (hooks.set) await hooks.set(values);
        Object.assign(stored, copy(values));
      },
    }, onChanged: event('storage')},
    tabs: {onActivated: event('activated'), onUpdated: event('updated'),
      async get(id) { if (hooks.tabsGet) await hooks.tabsGet(id); return {...tab, id}; },
      async query() { if (hooks.tabsQuery) await hooks.tabsQuery(); return [{...tab}]; }},
    webNavigation: {onBeforeNavigate: event('before'), onCommitted: event('committed'),
      onCompleted: event('completed'), onHistoryStateUpdated: event('history')},
    alarms: {create() {}, onAlarm: event('alarm')},
    action: {async setBadgeText() {}, async setBadgeBackgroundColor() {}},
  };
  const ctx = vm.createContext({chrome: extension, URL, TextEncoder, crypto: webcrypto,
    console, fetch: async (url, init = {}) => {
      const path = new URL(url).pathname;
      const body = init.body ? JSON.parse(init.body) : null;
      if (init.method === 'POST') requests.push({path, body});
      if (hooks.fetch) {
        const response = await hooks.fetch(path, init, body);
        if (response) return response;
      }
      return {ok: true, json: async () => copy(path === '/v1/browser-context' ? policy : {})};
    }, OWGBrowserAuth: {async pairingSecret() {
      if (hooks.secret) await hooks.secret();
      return 'test-installation-secret';
    }}});
  const run = script => vm.runInContext(script, ctx);
  for (const name of ['browser_capture_exclusions.js', 'background.js', 'workflow_enrichment.js',
    ...(signals ? ['browser_signal_enrichment.js'] : []),
    ...(resource ? ['resource_reference_parser.js', 'resource_reference_enrichment.js'] : [])]) {
    vm.runInContext(read(name), ctx, {filename: name});
  }
  async function settle() {
    for (let i = 0; i < 3; i++) await tick();
    await run('storageLock');
    await run('heartbeatTail');
    await run('browserContextPolicyTail');
    await tick();
  }
  await settle();
  requests.length = 0;
  return {stored, hooks, tab, policy, requests, listeners, run, settle,
    send: body => run('sendBrowserEvent('+JSON.stringify(body)+')'),
    pause: state => run('setBrowserPaused('+state+')'),
    emit: (name, ...args) => Promise.all((listeners[name] ?? []).map(fn => fn(...args))),
    evidence: () => requests.filter(item => item.path === '/v1/browser-events').map(item => item.body),
    heartbeats: () => requests.filter(item => item.path === '/v1/browser-heartbeat').map(item => item.body)};
}

async function pauseAndResume(h) {
  assert.equal((await h.pause(true)).paused, true);
  assert.equal((await h.pause(false)).paused, false);
}

test('event awaiting sensor identity cannot cross pause and resume', async () => {
  const h = await setup();
  const gate = barrier();
  let first = true;
  h.hooks.get = async key => {
    if (key === IDENTITY && first) { first = false; await gate.block(); }
  };
  const pending = h.send(browserEvent('click', 'before-pause'));
  await gate.waiting;
  await pauseAndResume(h);
  gate.release();
  assert.equal(await pending, false);
  await h.settle();
  assert.equal(h.evidence().length, 0);
  assert.equal(h.stored[QUEUE].length, 0);
  assert.equal(await h.send(browserEvent('click', 'after-resume')), true);
  assert.deepEqual(h.evidence().map(event => event.event_id), ['after-resume']);
});

test('clipboard transfer write is drained and purged, with no link across pause', async () => {
  const h = await setup();
  const gate = barrier();
  let first = true;
  h.hooks.set = async values => {
    if (values[CLIPBOARD]?.transfer_id && first) { first = false; await gate.block(); }
  };
  const oldCopy = h.send(browserEvent('copy', 'old-copy'));
  await gate.waiting;
  let acknowledged = false;
  const paused = h.pause(true).then(value => { acknowledged = true; return value; });
  await tick();
  assert.equal(acknowledged, false, 'pause waits for a started clipboard storage mutation');
  gate.release();
  assert.equal((await paused).paused, true);
  assert.equal(await oldCopy, false);
  assert.equal(h.stored[CLIPBOARD], null);
  assert.equal(await h.send(browserEvent('copy', 'while-paused')), false);
  assert.equal(h.stored[CLIPBOARD], null);
  await h.pause(false);
  await h.send(browserEvent('paste', 'new-paste'));
  const [paste] = h.evidence();
  assert.equal(paste.event_id, 'new-paste');
  assert.equal(paste.metadata.clipboard_source_observed, false);
  assert.equal(paste.metadata.clipboard_transfer_id, undefined);
  await h.send(browserEvent('copy', 'new-copy'));
  await h.send(browserEvent('paste', 'linked-paste'));
  const copyEvent = h.evidence().find(event => event.event_id === 'new-copy');
  const linked = h.evidence().find(event => event.event_id === 'linked-paste');
  assert.ok(copyEvent.metadata.clipboard_transfer_id);
  assert.equal(linked.metadata.clipboard_transfer_id, copyEvent.metadata.clipboard_transfer_id);
});

test('excluded copy never writes transfer metadata; paused startup purges prior linkage', async () => {
  const h = await setup({exclusions: ['example.com']});
  assert.equal(await h.send(browserEvent('copy', 'excluded-copy')), false);
  assert.equal(h.stored[CLIPBOARD], undefined);
  assert.equal(h.evidence().length, 0);
  await h.pause(true);
  h.stored[CLIPBOARD] = {transfer_id: 'previous-transfer'};
  h.stored[QUEUE] = [browserEvent('click', 'old')];
  await h.run('sanitizePendingBrowserQueue()');
  assert.equal(h.stored[CLIPBOARD], null);
  assert.equal(h.stored[QUEUE].length, 0);
});

test('navigation and business resource reference enrichment retain the originating epoch', async () => {
  const h = await setup({resource: true});
  const gate = barrier();
  h.hooks.tabsGet = () => gate.block();
  const pending = h.emit('activated', {tabId: 3});
  await gate.waiting;
  await pauseAndResume(h);
  gate.release();
  await pending;
  await h.settle();
  assert.equal(h.evidence().length, 0);
  delete h.hooks.tabsGet;
  await h.emit('activated', {tabId: 3});
  await h.settle();
  const events = h.evidence();
  assert.ok(events.some(event => event.action === 'tab_activated'));
  assert.ok(events.some(event => event.action === 'resource_reference_observed'));
});

test('live signal settings wait cannot send pre-pause evidence after resume', async () => {
  const h = await setup();
  h.run('owgSignalSettingsAt = 0');
  const gate = barrier();
  let first = true;
  h.hooks.fetch = async path => {
    if (path === '/v1/browser-context' && first) { first = false; await gate.block(); }
  };
  const pending = h.send(browserEvent('click', 'stale-signal'));
  await gate.waiting;
  await pauseAndResume(h);
  gate.release();
  assert.equal(await pending, false);
  await h.settle();
  assert.equal(h.evidence().length, 0);
  await h.send(browserEvent('file_upload_category', 'not-opted-in'));
  assert.equal(h.evidence().length, 0, 'disabled category stays disabled');
  await h.send(browserEvent('performance_timing', 'allowed-signal'));
  assert.equal(h.evidence()[0].event_id, 'allowed-signal');
});

test('work text awaiting pairing secret is not revived on resume', async () => {
  const h = await setup();
  const gate = barrier();
  let first = true;
  h.hooks.secret = async () => { if (first) { first = false; await gate.block(); } };
  const message = {kind: 'page', text: 'synthetic review text', hostname: 'github.com',
    pathname: '/acme/project/pull/42'};
  const sender = {frameId: 0, tab: h.tab};
  const source = 'deliverWorkTextSnapshot('+JSON.stringify(message)+','+JSON.stringify(sender)+')';
  const pending = h.run(source);
  await gate.waiting;
  await pauseAndResume(h);
  gate.release();
  await pending;
  assert.equal(h.requests.filter(item => item.path === '/v1/work-text/ingest').length, 0);
  await h.run(source);
  assert.equal(h.requests.filter(item => item.path === '/v1/work-text/ingest').length, 1);
});

test('active-tab heartbeat waiting on tab lookup cannot leak into paused status', async () => {
  const h = await setup();
  const gate = barrier();
  let first = true;
  h.hooks.tabsQuery = async () => { if (first) { first = false; await gate.block(); } };
  const pending = h.run('heartbeat("old-heartbeat")');
  await gate.waiting;
  await pauseAndResume(h);
  gate.release();
  await pending;
  await h.settle();
  assert.ok(!h.heartbeats().some(body => body.status === 'old-heartbeat'));
  assert.ok(h.heartbeats().filter(body => body.status === 'paused').every(body =>
    Object.keys(body.page).length === 0 && body.work_session_id === ''));
});

test('already-started active-tab heartbeat is included in pause completion barrier', async () => {
  const h = await setup();
  const gate = barrier();
  h.hooks.fetch = async (path, init, body) => {
    if (path === '/v1/browser-heartbeat' && body?.status === 'held-active') await gate.block();
  };
  const pending = h.run('heartbeat("held-active")');
  await gate.waiting;
  let acknowledged = false;
  const paused = h.pause(true).then(value => { acknowledged = true; return value; });
  await tick();
  assert.equal(acknowledged, false);
  gate.release();
  await pending;
  assert.equal((await paused).paused, true);
  await h.settle();
  const latest = h.heartbeats().at(-1);
  assert.equal(latest.status, 'paused');
  assert.deepEqual(latest.page, {});
  assert.equal(latest.work_session_id, '');
});

test('delayed paused heartbeat cannot arrive after a newer resumed heartbeat', async () => {
  const h = await setup();
  const gate = barrier();
  let first = true;
  h.hooks.fetch = async (path, init, body) => {
    if (path === '/v1/browser-heartbeat' && body?.status === 'paused' && first) {
      first = false;
      await gate.block();
    }
  };
  await h.pause(true);
  await gate.waiting;
  await h.pause(false);
  await tick();
  assert.deepEqual(h.heartbeats().map(body => body.status), ['paused']);
  gate.release();
  await h.settle();
  assert.deepEqual(h.heartbeats().map(body => body.status), ['paused', 'connected']);
});

test('concurrent first identity reads share one durable sensor identity', async () => {
  const h = await setup();
  delete h.stored[IDENTITY];
  const gate = barrier();
  let writes = 0;
  h.hooks.get = async key => { if (key === IDENTITY) await gate.block(); };
  h.hooks.set = async values => { if (values[IDENTITY]) writes++; };
  const pending = Array.from({length: 20}, () => h.run('sensorId()'));
  await gate.waiting;
  gate.release();
  const ids = await Promise.all(pending);
  assert.equal(new Set(ids).size, 1);
  assert.equal(ids[0], h.stored[IDENTITY]);
  assert.equal(writes, 1);
});

test('concurrent queue drains coalesce and do not duplicate replay', async () => {
  const h = await setup();
  h.stored[QUEUE] = [browserEvent('click', 'queued-1'), browserEvent('click', 'queued-2')];
  const gate = barrier();
  h.hooks.fetch = async (path, init, body) => {
    if (path === '/v1/browser-events' && body?.event_id === 'queued-1') await gate.block();
  };
  const first = h.run('flushBrowserQueue()');
  await gate.waiting;
  const repeated = Array.from({length: 20}, () => h.run('flushBrowserQueue()'));
  assert.ok(repeated.every(promise => promise === first));
  gate.release();
  assert.deepEqual(await Promise.all([first, ...repeated]), Array(21).fill(2));
  assert.deepEqual(h.evidence().map(body => body.event_id), ['queued-1', 'queued-2']);
  assert.equal(h.stored[QUEUE].length, 0);
});

test('incognito browser tabs never produce structural evidence or page heartbeat details', async () => {
  const h = await setup({resource: true});
  h.tab.incognito = true;
  await h.emit('activated', {tabId: 3});
  await h.emit('updated', 3, {url: h.tab.url}, h.tab);
  await h.emit('message', {type: 'workflow_observer_event', action: 'click',
    page: {url: h.tab.url}}, {tab: h.tab, frameId: 0}, () => {});
  await h.run('heartbeat("private-tab")');
  await h.settle();
  assert.equal(h.evidence().length, 0);
  assert.deepEqual(h.heartbeats().find(body => body.status === 'private-tab').page, {});
});

test('navigation deduplication remains bounded during burst of distinct URLs', async () => {
  const h = await setup();
  const result = h.run(`Array.from({length: 1000}, (_, i) =>
    shouldEmitNav(i, "https://example.com/work", "tabs")).every(Boolean)`);
  assert.equal(result, true);
  assert.ok(h.run('recentNav.size') <= 300);
  assert.equal(h.run('shouldEmitNav(999, "https://example.com/work", "tabs")'), false);
});

test('Chromium and Firefox load the same background privacy guards in the same order', () => {
  const manifest = JSON.parse(read('manifest.json'));
  const worker = read('secure_background.js');
  const actual = [...worker.matchAll(/"([^"]+\.js)"/g)].map(match => match[1]);
  assert.deepEqual(actual, manifest.background.scripts);
});


test('a late policy response cannot restore revoked permissions or overwrite exclusions', async () => {
  const h = await setup();
  const gate = barrier();
  let first = true;
  h.hooks.fetch = async path => {
    if (path === '/v1/browser-context' && first) {
      first = false;
      const snapshot = copy(h.policy);
      await gate.block();
      return {ok: true, json: async () => snapshot};
    }
  };
  const old = h.run('refreshWorkContext()');
  await gate.waiting;
  h.policy.work_text_capture = false;
  h.policy.excluded_browser_host_patterns = ['example.com'];
  await h.run('refreshWorkContext()');
  gate.release();
  await old;
  await h.settle();
  assert.equal(h.stored.openworkgraph_work_text_capture_v1, false);
  assert.deepEqual(h.stored.openworkgraph_work_text_exclusions_v1.hosts, ['example.com']);
  assert.equal(await h.send(browserEvent('click', 'excluded')), false);
  assert.equal(h.evidence().length, 0);
});

test('partial policy response preserves exclusions and cannot grant work-text capture', async () => {
  const h = await setup({exclusions: ['example.com']});
  h.hooks.fetch = async path => path === '/v1/browser-context'
    ? {ok: true, json: async () => ({work_text_capture: true})} : undefined;
  await h.run('refreshWorkContext()');
  assert.equal(h.stored.openworkgraph_work_text_capture_v1, false);
  assert.deepEqual(h.stored.openworkgraph_work_text_exclusions_v1.hosts, ['example.com']);
  assert.equal(await h.send(browserEvent('click', 'excluded')), false);
});

test('newer policy revocation invalidates work text awaiting authentication', async () => {
  const h = await setup();
  const gate = barrier();
  h.hooks.secret = () => gate.block();
  const message = {kind: 'page', text: 'synthetic review text', hostname: 'github.com',
    pathname: '/acme/project/pull/42'};
  const source = 'deliverWorkTextSnapshot('+JSON.stringify(message)+','+
    JSON.stringify({frameId: 0, tab: h.tab})+')';
  const pending = h.run(source);
  await gate.waiting;
  h.policy.work_text_capture = false;
  await h.run('refreshWorkContext()');
  gate.release();
  await pending;
  assert.equal(h.requests.filter(item => item.path === '/v1/work-text/ingest').length, 0);
});

test('heartbeat explicitly distinguishes observed, withheld, and unavailable pages', async () => {
  const h = await setup();
  await h.run('heartbeat("observed-test")');
  assert.equal(h.heartbeats().at(-1).page_state, 'observed');
  assert.equal(h.heartbeats().at(-1).page.hostname, 'github.com');
  h.tab.incognito = true;
  await h.run('heartbeat("private-test")');
  assert.equal(h.heartbeats().at(-1).page_state, 'withheld');
  assert.deepEqual(h.heartbeats().at(-1).page, {});
  h.tab.incognito = false;
  h.hooks.tabsQuery = async () => { throw new Error('test lookup failure'); };
  await h.run('heartbeat("lookup-test")');
  assert.equal(h.heartbeats().at(-1).page_state, 'unavailable');
  assert.deepEqual(h.heartbeats().at(-1).page, {});
  await h.pause(true);
  await h.settle();
  assert.equal(h.heartbeats().at(-1).page_state, 'withheld');
  assert.deepEqual(h.heartbeats().at(-1).page, {});
});


test('heartbeat queued behind another post rechecks newly excluded page at dispatch', async () => {
  const h = await setup();
  const gate = barrier();
  h.hooks.fetch = async (path, init, body) => {
    if (path === '/v1/browser-heartbeat' && body?.status === 'held-first') await gate.block();
  };
  const first = h.run('heartbeat("held-first")');
  await gate.waiting;
  const second = h.run('heartbeat("queued-second")');
  for (let i = 0; i < 3; i++) await tick();
  h.policy.excluded_browser_host_patterns = ['github.com'];
  await h.run('refreshWorkContext()');
  gate.release();
  await Promise.all([first, second]);
  assert.equal(h.heartbeats().at(-1).status, 'queued-second');
  assert.equal(h.heartbeats().at(-1).page_state, 'withheld');
  assert.deepEqual(h.heartbeats().at(-1).page, {});
});

test('clipboard mutation queued behind storage refuses newly excluded source', async () => {
  const h = await setup();
  const gate = barrier();
  h.hooks.set = async values => {
    if (values[QUEUE]?.length) await gate.block();
  };
  const queued = h.run('enqueueBrowserEvent('+JSON.stringify(browserEvent('click', 'offline'))+')');
  await gate.waiting;
  const pending = h.send(browserEvent('copy', 'late-copy'));
  for (let i = 0; i < 3; i++) await tick();
  h.policy.excluded_browser_host_patterns = ['example.com'];
  await h.run('refreshWorkContext()');
  gate.release();
  await queued;
  assert.equal(await pending, false);
  assert.equal(h.stored[CLIPBOARD], undefined);
  assert.equal(h.evidence().length, 0);
});
