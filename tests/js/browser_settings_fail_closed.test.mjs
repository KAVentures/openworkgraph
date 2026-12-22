// While config.json is damaged and no earlier copy of the Never record lists
// exists, the local server excludes everything. It tells the extension with
// never_record_everything in /v1/browser-context; the match-everything title
// pattern it also sends is a server-side regular expression the extension
// must not be trusted to read. The extension then collects no page titles,
// web addresses or work text at all.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';

const KEY = 'openworkgraph_work_text_exclusions_v1';
const QUEUE = 'openworkgraph_pending_browser_events';
const root = new URL('../../browser_extension/', import.meta.url);
const read = name => fs.readFileSync(new URL(name, root), 'utf8');
const copy = value => JSON.parse(JSON.stringify(value));
const tick = () => new Promise(resolve => setImmediate(resolve));
// What server/browser_signal_routes.py sends while the file is damaged.
const DAMAGED = {
  device_id: 'device-1', work_session_id: 'work-1', work_text_capture: true,
  never_record_everything: true,
  excluded_browser_host_patterns: [], excluded_title_patterns: ['(?s).*'],
  signal_settings: {business_object_references: true, performance_timing: true},
};
const REPAIRED = {...DAMAGED, never_record_everything: false, excluded_title_patterns: []};

function exclusionsWith(stored) {
  const ctx = vm.createContext({browser: {storage: {
    local: {async get(key) { return Object.hasOwn(stored, key) ? {[key]: stored[key]} : {}; }},
    onChanged: {addListener() {}},
  }}});
  vm.runInContext(read('browser_capture_exclusions.js'), ctx);
  return ctx.OWGBrowserExclusions;
}

test('an explicit everything flag excludes every page, whatever the title list says', async () => {
  const policy = exclusionsWith({[KEY]: {hosts: [], titles: ['(?s).*'], everything: true}});
  await policy.ready;
  assert.equal(policy.isExcluded('docs.example.com', 'Quarterly plan'), true);
  assert.equal(policy.isExcluded('docs.example.com', ''), true);
  assert.equal(policy.isExcluded('', ''), true);
  policy.setPolicy({hosts: [], titles: []});  // the file was repaired
  assert.equal(policy.isExcluded('docs.example.com', 'Quarterly plan'), false);
  // Only a literal true counts: a string or a missing flag is the normal lists.
  policy.setPolicy({hosts: [], titles: [], everything: 'false'});
  assert.equal(policy.isExcluded('docs.example.com', 'Quarterly plan'), false);
});

async function background(policy) {
  const stored = {openworkgraph_browser_paused_v1: false, openworkgraph_sensor_id: 'browser:stable',
    [KEY]: {hosts: [], titles: []},
    [QUEUE]: [{event_id: 'queued', action: 'click',
      page: {hostname: 'docs.example.com', pathname: '/plan', title: 'Quarterly plan'}}]};
  const listeners = {};
  const event = name => ({addListener(fn) { (listeners[name] ??= []).push(fn); }});
  const tab = {id: 3, windowId: 1, active: true,
    url: 'https://github.com/acme/project/pull/42', title: 'Fix login timeout'};
  const requests = [];
  const extension = {
    runtime: {getManifest: () => ({version: '1.16.0'}), getURL: name => 'chrome-extension://owg/' + name,
      onMessage: event('message'), onInstalled: event('installed'), onStartup: event('startup')},
    storage: {local: {
      async get(key) { return typeof key === 'string' ? {[key]: stored[key]} : {...stored}; },
      async set(values) {
        const changes = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, {newValue: copy(v)}]));
        Object.assign(stored, copy(values));
        for (const fn of listeners.storage ?? []) fn(changes, 'local');
      },
    }, onChanged: event('storage')},
    tabs: {onActivated: event('activated'), onUpdated: event('updated'),
      async get(id) { return {...tab, id}; }, async query() { return [{...tab}]; }},
    webNavigation: {onBeforeNavigate: event('before'), onCommitted: event('committed'),
      onCompleted: event('completed'), onHistoryStateUpdated: event('history')},
    alarms: {create() {}, onAlarm: event('alarm')},
    action: {async setBadgeText() {}, async setBadgeBackgroundColor() {}},
  };
  const state = {policy};
  const ctx = vm.createContext({chrome: extension, URL, TextEncoder, Uint8Array, crypto: webcrypto,
    console, setTimeout, clearTimeout,
    fetch: async (url, init = {}) => {
      const path = new URL(url).pathname;
      if (init.method === 'POST') requests.push({path, body: JSON.parse(init.body)});
      return {ok: true, json: async () => copy(path === '/v1/browser-context' ? state.policy : {})};
    },
    OWGBrowserAuth: {async pairingSecret() { return 'test-installation-secret'; }}});
  ctx.globalThis = ctx;
  for (const name of ['browser_capture_exclusions.js', 'background.js', 'workflow_enrichment.js',
    'resource_reference_parser.js', 'resource_reference_enrichment.js']) {
    vm.runInContext(read(name), ctx, {filename: name});
  }
  const run = script => vm.runInContext(script, ctx);
  async function settle() {
    for (let i = 0; i < 3; i++) await tick();
    await run('storageLock');
    await run('heartbeatTail');
    await run('browserContextPolicyTail');
    await new Promise(resolve => setTimeout(resolve, 80));
  }
  const emit = (name, ...args) => Promise.all((listeners[name] ?? []).map(fn => fn(...args)));
  async function activity() {
    await emit('activated', {tabId: 3});
    await emit('updated', 3, {url: tab.url}, tab);
    await emit('message', {type: 'workflow_observer_event', action: 'click',
      observed_at: new Date().toISOString(), page: {url: tab.url, title: tab.title},
      target: {tag: 'button'}, metadata: {}}, {tab, frameId: 0}, () => {});
    await run('heartbeat("connected")');
    await settle();
    // Alone: a policy refresh that overtakes it in flight withholds work text.
    await emit('message', {type: 'owg_work_text_snapshot', kind: 'page', text: 'Draft reply to customer',
      hostname: 'github.com', pathname: '/acme/project/pull/42'}, {tab, frameId: 0}, () => {});
    await settle();
  }
  await settle();
  return {stored, state, requests, run, settle, activity};
}

const observed = h => h.requests.filter(r => r.path === '/v1/browser-events' || r.path === '/v1/work-text/ingest');
const pages = h => h.requests.filter(r => r.path === '/v1/browser-heartbeat').map(r => r.body.page || {});

test('while the settings file is damaged the extension sends no titles, web addresses or work text', async () => {
  const h = await background(DAMAGED);
  await h.activity();
  assert.deepEqual(observed(h), [], 'no browser events, business references or work text');
  assert.ok(pages(h).length > 0);
  assert.ok(pages(h).every(page => Object.keys(page).length === 0), 'heartbeats carry no page');
  assert.deepEqual(h.stored[QUEUE], [], 'queued titles and addresses are scrubbed, not kept for later');
  assert.equal(h.stored[KEY].everything, true, 'content scripts read the same stored policy');
  assert.equal(h.stored.openworkgraph_work_text_capture_v1, false, 'page text capture is switched off');

  // Once the file is repaired, ordinary capture resumes.
  h.state.policy = REPAIRED;
  await h.run('refreshWorkContext()');
  await h.settle();
  assert.equal(h.stored[KEY].everything, false);
  await h.activity();
  const actions = observed(h).map(r => r.body.action || r.path);
  assert.ok(actions.includes('tab_activated'));
  assert.ok(actions.includes('click'));
  assert.ok(actions.includes('/v1/work-text/ingest'));
});

async function referenceCapture(policy) {
  const sent = [];
  const updated = [];
  const tab = {id: 3, url: 'https://github.com/acme/project/pull/42', title: 'Fix login timeout'};
  const ctx = vm.createContext({chrome: {
    tabs: {onActivated: {addListener() {}}, onUpdated: {addListener(fn) { updated.push(fn); }},
      async get(id) { return {...tab, id}; }},
    webNavigation: {}},
  URL, TextEncoder, Uint8Array, crypto: webcrypto, setTimeout,
  browserPauseReady: Promise.resolve(), browserCaptureEpoch: 0, captureAllowed: () => true,
  owgCutAtWord: value => String(value || ''),
  safeUrl: raw => { const u = new URL(raw); return {origin: u.origin, hostname: u.hostname, pathname: u.pathname}; },
  getJson: async () => copy(policy), sendBrowserEvent: async body => { sent.push(body); return true; },
  OWGBrowserAuth: {async pairingSecret() { return 'test-installation-secret'; }}});
  ctx.globalThis = ctx;
  for (const name of ['resource_reference_parser.js', 'resource_reference_enrichment.js']) {
    vm.runInContext(read(name), ctx, {filename: name});
  }
  await Promise.all(updated.map(fn => fn(3, {url: tab.url}, tab)));
  await new Promise(resolve => setTimeout(resolve, 30));
  return sent;
}

test('business reference capture honours the flag on its own policy read', async () => {
  // It reads /v1/browser-context itself, apart from the background policy.
  assert.deepEqual(await referenceCapture(DAMAGED), []);
  const control = await referenceCapture(REPAIRED);
  assert.equal(control.length, 1);
  assert.equal(control[0].action, 'resource_reference_observed');
});
