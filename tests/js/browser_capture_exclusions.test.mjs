import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';
import {setTimeout as delay} from 'node:timers/promises';

const read = path => fs.readFileSync(new URL('../../' + path, import.meta.url), 'utf8');
const exclusions = read('browser_extension/browser_capture_exclusions.js');

function extensionHarness(initial = {}) {
  const stored = {...initial};
  const listeners = {storage: []};
  const register = name => ({addListener: fn => {listeners[name] = fn;}});
  const ext = {
    storage: {
      local: {
        async get(key) {return Object.hasOwn(stored, key) ? {[key]: stored[key]} : {};},
        async set(fields) {
          const changes = Object.fromEntries(Object.entries(fields)
            .map(([key, value]) => [key, {oldValue: stored[key], newValue: value}]));
          Object.assign(stored, fields);
          for (const listener of listeners.storage) listener(changes, 'local');
        }
      },
      onChanged: {addListener: fn => listeners.storage.push(fn)}
    },
    runtime: {
      getManifest: () => ({version:'1.0'}), getURL: path => 'chrome-extension://owg/' + path,
      onMessage: register('message'), onInstalled: register('installed'),
      onStartup: register('startup')
    },
    tabs: {
      query: async () => [{url:'https://private.example.com/work',title:'Sensitive work',id:7}],
      get: async id => ({url:'https://private.example.com/work',id,title:'Sensitive work'}),
      onActivated: register('activated'), onUpdated: register('updated')
    },
    webNavigation: {
      onBeforeNavigate: register('before'), onCommitted: register('committed'),
      onCompleted: register('completed'), onHistoryStateUpdated: register('history')
    },
    alarms: {create() {}, onAlarm: register('alarm')},
    action: {async setBadgeText() {}, async setBadgeBackgroundColor() {}}
  };
  return {stored, listeners, ext};
}

test('local Never record patterns follow the server rule for hosts and titles', async () => {
  const fixture = extensionHarness({
    openworkgraph_work_text_exclusions_v1: {
      hosts:['*.private.example.com', 'bank.example'], titles:['salary', 'patient']
    }
  });
  const context = vm.createContext({browser:fixture.ext});
  vm.runInContext(exclusions, context);
  const policy = context.OWGBrowserExclusions;
  await policy.ready;
  assert.equal(policy.isExcluded('private.example.com', 'Dashboard'), true);
  assert.equal(policy.isExcluded('docs.private.example.com', 'Dashboard'), true);
  assert.equal(policy.isExcluded('bank.example', 'Home'), true);
  // As on the server, an entry also matches as a pattern, so lookalikes that
  // contain it are dropped here instead of being queued for the server to drop.
  assert.equal(policy.isExcluded('bank.example.attacker.com', 'Home'), true);
  assert.equal(policy.isExcluded('mybank.example', 'Home'), true);
  assert.equal(policy.isExcluded('bankxexample.com', 'Home'), true);
  assert.equal(policy.isExcluded('example.bank', 'Home'), false);
  assert.equal(policy.isExcluded('notprivate.example.org', 'Home'), false);
  assert.equal(policy.isExcluded('work.example.com', 'Patient follow up'), true);
  assert.equal(policy.isExcluded('work.example.com', 'Quarterly results'), false);
  await fixture.ext.storage.local.set({
    openworkgraph_work_text_exclusions_v1:{hosts:['work.example.com'],titles:[]}
  });
  assert.equal(policy.isExcluded('work.example.com', 'Anything'), true);
  assert.equal(policy.isExcluded('private.example.com', 'Dashboard'), false);
});

test('extension loads local exclusions before content and background scripts', () => {
  const manifest = JSON.parse(read('browser_extension/manifest.json'));
  const worker = read('browser_extension/secure_background.js');
  assert.equal(manifest.content_scripts[0].js[0], 'browser_capture_exclusions.js');
  assert.equal(manifest.background.scripts[0], 'browser_capture_exclusions.js');
  assert.match(worker, /importScripts\("browser_capture_exclusions.js"/);
  assert.match(read('browser_extension/content.js'), /owgBrowserNeverRecord\(\)/);
  assert.match(read('browser_extension/capture_depth.js'), /owgDepthExcluded\(\)/);
});

test('excluded browser activity never reaches the local event queue or heartbeat page', async () => {
  const KEY='openworkgraph_work_text_exclusions_v1';
  const QUEUE='openworkgraph_pending_browser_events';
  const fixture=extensionHarness({
    openworkgraph_browser_paused_v1:false,
    [KEY]:{hosts:['private.example.com'],titles:['private']},
    [QUEUE]:[
      {event_id:'blocked',action:'click',page:{hostname:'private.example.com',pathname:'/work',title:'Sensitive'}},
      {event_id:'okay',action:'click',page:{hostname:'work.example.com',pathname:'/work',title:'Work'}}
    ]
  });
  const posted=[];
  const fresh={
    excluded_browser_host_patterns:['private.example.com'],
    excluded_title_patterns:['private']
  };
  const context=vm.createContext({
    browser:fixture.ext, URL, Date, Math, Promise, crypto:webcrypto, console,
    setTimeout, clearTimeout,
    fetch: async (url, options={}) => {
      if (options.method!=='POST') return {ok:true,json:async()=>fresh};
      posted.push({path:new URL(url).pathname,body:JSON.parse(options.body)});
      return {ok:true};
    }
  });
  context.globalThis=context;
  vm.runInContext(exclusions, context);
  vm.runInContext(read('browser_extension/background.js'), context);
  await delay(80);
  assert.equal(fixture.stored[QUEUE].length, 0, 'startup should flush the safe event and purge excluded backlog');
  const events=()=>posted.filter(x=>x.path==='/v1/browser-events');
  assert(events().some(x=>x.body.event_id==='okay'));
  assert(!events().some(x=>x.body.event_id==='blocked'));
  const heartbeats=posted.filter(x=>x.path==='/v1/browser-heartbeat');
  assert(heartbeats.length>0);
  assert(heartbeats.every(x=>Object.keys(x.body.page||{}).length===0));

  function send(url,title) {
    fixture.listeners.message({
      type:'workflow_observer_event',action:'click',observed_at:new Date().toISOString(),
      page:{url,title},target:{tag:'button'},metadata:{}
    },{frameId:0,tab:{url,title,id:3,windowId:1}},()=>{});
  }
  send('https://private.example.com/work','Sensitive work');
  send('https://work.example.com/work','Private balance');
  await delay(30);
  assert.equal(events().length,1, 'host and title exclusions suppress new events');
  send('https://work.example.com/work','Work');
  await delay(30);
  assert.equal(events().length,2, 'allowed browser activity continues recording');

  // A newly excluded domain purges previously unsent evidence even while offline.
  fixture.stored[QUEUE]=[
    {event_id:'pending',action:'click',page:{hostname:'work.example.com',pathname:'/work',title:'Work'}}
  ];
  await fixture.ext.storage.local.set({[KEY]:{hosts:['work.example.com'],titles:['private']}});
  await delay(35);
  assert.equal(fixture.stored[QUEUE].length,0);
});


test('Never record fails closed until the storage policy has loaded or is recovered', async () => {
  let finish;
  const gate = new Promise(resolve => {finish = resolve;});
  const ext = {
    storage: {
      local: {get: () => gate},
      onChanged: {addListener() {}}
    }
  };
  const context = vm.createContext({browser: ext});
  vm.runInContext(exclusions, context);
  const policy = context.OWGBrowserExclusions;
  assert.equal(policy.isExcluded('work.example.com', 'Normal work'), true,
    'capture must be disabled until exclusion policy resolution');
  finish({openworkgraph_work_text_exclusions_v1: {hosts:['sensitive.example.com'],titles:[]}});
  await policy.ready;
  assert.equal(policy.isExcluded('work.example.com', 'Normal work'), false);
  assert.equal(policy.isExcluded('sensitive.example.com', 'Normal work'), true);

  const broken = vm.createContext({browser: {
    storage:{local:{get: async () => {throw new Error('storage unavailable');}},
             onChanged:{addListener() {}}}
  }});
  vm.runInContext(exclusions, broken);
  await broken.OWGBrowserExclusions.ready;
  assert.equal(broken.OWGBrowserExclusions.isExcluded('work.example.com', ''), true,
    'unknown stored exclusions must fail closed');
});


test('agent lifecycle adapter gates state sampling and emission by Never record policy', () => {
  const adapter = read('browser_extension/agent_surface_adapters.js');
  assert.match(adapter, /function excludedAgentPage\(/);
  assert.match(adapter, /function sendLifecycle\([\s\S]*?if\(excludedAgentPage\(\)\) return;/);
  assert.match(adapter, /const sample=\(\)=>\{\s*if \(excludedAgentPage\(\)\) \{reset\(\); return;\}/);
});


test('new extension installations preserve default title exclusions', async () => {
  const fixture=extensionHarness({});
  const ctx=vm.createContext({browser:fixture.ext});
  vm.runInContext(exclusions,ctx);
  const matcher=ctx.OWGBrowserExclusions;
  await matcher.ready;
  assert.equal(matcher.isExcluded('ordinary.example.com','Private bank account'),true);
  assert.equal(matcher.isExcluded('ordinary.example.com','Password entry'),true);
  assert.equal(matcher.isExcluded('ordinary.example.com','Public project discussion'),false);
});


test('browser-local Never record hosts survive server refresh and scrub the offline queue',async()=>{
  const LOCAL='openworkgraph_browser_site_exclusions_v1';
  const SERVER='openworkgraph_work_text_exclusions_v1';
  const QUEUE='openworkgraph_pending_browser_events';
  const fixture=extensionHarness({
    openworkgraph_browser_paused_v1:false,
    [LOCAL]:{hosts:['private.example.com']},
    [SERVER]:{hosts:[],titles:[]},
    [QUEUE]:[
      {event_id:'local-blocked',action:'click',page:{hostname:'private.example.com',pathname:'/a',title:'Work'}},
      {event_id:'local-safe',action:'click',page:{hostname:'public.example.com',pathname:'/a',title:'Work'}}
    ]
  });
  const posts=[];
  const context=vm.createContext({
    browser:fixture.ext,URL,Date,Math,Promise,crypto:webcrypto,console,setTimeout,clearTimeout,
    fetch:async(url,options={})=>{
      if(options.method!=='POST')return {ok:true,json:async()=>({
        excluded_browser_host_patterns:[],excluded_title_patterns:[],
        work_text_capture:false
      })};
      posts.push({path:new URL(url).pathname,body:JSON.parse(options.body)});
      return {ok:true};
    }
  });
  context.globalThis=context;
  vm.runInContext(exclusions,context);
  vm.runInContext(read('browser_extension/background.js'),context);
  await delay(100);
  const events=()=>posts.filter(p=>p.path==='/v1/browser-events');
  assert(!events().some(p=>p.body.event_id==='local-blocked'));
  assert(events().some(p=>p.body.event_id==='local-safe'));
  assert.equal(context.OWGBrowserExclusions.isExcluded('private.example.com','Work'),true,
    'fetching server exclusions must not clear browser-only exclusions');
  assert.deepEqual(Array.from(fixture.stored[LOCAL].hosts),['private.example.com']);
  fixture.stored[QUEUE]=[
    {event_id:'pending-local',action:'click',page:{hostname:'public.example.com',pathname:'/a',title:'Work'}}
  ];
  await fixture.ext.storage.local.set({[LOCAL]:{hosts:['private.example.com','public.example.com']}});
  await delay(40);
  assert.deepEqual(fixture.stored[QUEUE],[]);
  assert.equal(context.OWGBrowserExclusions.isExcluded('public.example.com','Work'),true);
});


test('browser-only Never record also blocks optional page/draft text delivery after server opt-in',async()=>{
  const LOCAL='openworkgraph_browser_site_exclusions_v1';
  const SERVER='openworkgraph_work_text_exclusions_v1';
  const fixture=extensionHarness({
    openworkgraph_browser_paused_v1:false,
    [LOCAL]:{hosts:['private.example.com']},
    [SERVER]:{hosts:[],titles:[]}
  });
  const posts=[];
  const context=vm.createContext({
    browser:fixture.ext,URL,Date,Math,Promise,crypto:webcrypto,console,
    setTimeout,clearTimeout,TextEncoder,Uint8Array,
    fetch:async(url,options={})=>{
      if(options.method!=='POST')return {ok:true,json:async()=>({
        work_text_capture:true,excluded_browser_host_patterns:[],
        excluded_title_patterns:[],signal_settings:{business_object_references:false}
      })};
      posts.push({path:new URL(url).pathname,body:JSON.parse(options.body)});
      return {ok:true};
    },
    OWGBrowserAuth:{pairingSecret:async()=> 'test-local-only-pair-key'}
  });
  context.globalThis=context;
  vm.runInContext(exclusions,context);
  vm.runInContext(read('browser_extension/background.js'),context);
  const sender={
    frameId:0,tab:{id:7,active:true,
      url:'https://private.example.com/work',title:'Ordinary work'}
  };
  const message={
    type:'owg_work_text_snapshot',kind:'page',text:'Sensitive local draft',
    hostname:'private.example.com',pathname:'/work',title:'Ordinary work'
  };
  const send=()=>fixture.listeners.message(message,sender,()=>{});
  await delay(35);
  send();
  await delay(40);
  assert.equal(posts.filter(p=>p.path==='/v1/work-text/ingest').length,0,
    'work text cannot escape a browser-only exclusion even if the server allows it');
  // Remove the browser-local block: normal opt-in behavior can resume.
  await fixture.ext.storage.local.set({[LOCAL]:{hosts:[]}});
  send();
  await delay(65);
  assert.equal(posts.filter(p=>p.path==='/v1/work-text/ingest').length,1,
    'server opt-in and a non-excluded page may reach paired local ingest');
  await fixture.ext.storage.local.set({[LOCAL]:{hosts:['private.example.com']}});
  send();
  await delay(50);
  assert.equal(posts.filter(p=>p.path==='/v1/work-text/ingest').length,1,
    'restoring browser-only block immediately prevents subsequent text ingest');
});

test('host and title matching agree with entries written the ways people write them', async () => {
  const fixture = extensionHarness({
    openworkgraph_work_text_exclusions_v1: {
      hosts:['northwind', '.contoso.example', '^hr\\.', 'payroll(', 'Fabrikam.Example'],
      titles:['\\bQ[1-4] bonus\\b', 'salary [', 'Anna \\S+']
    }
  });
  const context = vm.createContext({browser:fixture.ext});
  vm.runInContext(exclusions, context);
  const policy = context.OWGBrowserExclusions;
  await policy.ready;
  // A bare word matches as a substring, a leading dot as a domain, a regular
  // expression as one, and an invalid expression as plain text.
  assert.equal(policy.isExcluded('crm.northwind.example', ''), true);
  assert.equal(policy.isExcluded('contoso.example', ''), true);
  assert.equal(policy.isExcluded('mail.contoso.example', ''), true);
  assert.equal(policy.isExcluded('hr.example.com', ''), true);
  assert.equal(policy.isExcluded('ehr.example.com', ''), false);
  assert.equal(policy.isExcluded('payroll(.example', ''), true);
  assert.equal(policy.isExcluded('payroll.example', ''), false);
  assert.equal(policy.isExcluded('FABRIKAM.example.', ''), true);
  assert.equal(policy.isExcluded('work.example', 'Draft q3 BONUS letter'), true);
  assert.equal(policy.isExcluded('work.example', 'Q5 bonus'), false);
  assert.equal(policy.isExcluded('work.example', 'Salary [draft]'), true);
  // Entry case is kept, so \\S stays "not whitespace" instead of becoming \\s.
  assert.equal(policy.isExcluded('work.example', 'Note for Anna Svensson'), true);
  assert.equal(policy.isExcluded('work.example', 'Anna  '), false);
  assert.equal(policy.matchesHost('a.contoso.example', ['*.contoso.example']), true);
  assert.equal(policy.matchesText('Quarterly', []), false);
});


test('a Never record title word also covers the address sent before the title is known', async () => {
  const start = tab => {
    const fixture = extensionHarness({openworkgraph_work_text_exclusions_v1: {hosts: [], titles: ['password']}});
    const page = {current: tab};
    fixture.ext.tabs.get = async () => {
      if (!page.current) throw new Error('No tab with id');
      return {id: 5, windowId: 1, ...page.current};
    };
    fixture.ext.tabs.query = async () => [];
    const posted = [];
    const context = vm.createContext({
      browser: fixture.ext, URL, Date, Math, Promise, crypto: webcrypto, console, setTimeout, clearTimeout,
      fetch: async (url, options = {}) => {
        if (options.method !== 'POST') return {ok: true, json: async () => ({
          excluded_browser_host_patterns: [], excluded_title_patterns: ['password']})};
        if (new URL(url).pathname === '/v1/browser-events') posted.push(JSON.parse(options.body));
        return {ok: true};
      }
    });
    context.globalThis = context;
    vm.runInContext(exclusions, context);
    vm.runInContext(read('browser_extension/background.js'), context);
    return {page, posted, listeners: fixture.listeners};
  };
  const old = {url: 'https://news.example/', title: 'News', status: 'complete'};
  const url = 'https://docs.example/reset/anna';
  const go = run => {
    run.listeners.before({tabId: 5, frameId: 0, url});
    run.page.current = {url, title: 'docs.example/reset/anna', status: 'loading'};
    run.listeners.committed({tabId: 5, frameId: 0, url});
    run.listeners.updated(5, {status: 'loading'}, {id: 5, windowId: 1, ...run.page.current});
    run.listeners.message({type: 'workflow_observer_event', action: 'page_view', page: {url, title: ''}, metadata: {}},
      {frameId: 0, tab: {id: 5, windowId: 1, ...run.page.current}}, () => {});
  };
  const [secret, late, normal, closed, download, slow] = Array.from({length: 6}, () => start(old));
  await delay(50);
  for (const run of [secret, late, normal, closed]) go(run);
  download.listeners.before({tabId: 5, frameId: 0, url: 'https://news.example/report.pdf'});
  slow.listeners.before({tabId: 5, frameId: 0, url}); // The tab still shows the news page at this point.
  await delay(100);
  slow.page.current = {url, title: 'Handbook', status: 'complete'};
  assert.equal([secret, late, normal, closed].flatMap(run => run.posted).length, 0, 'nothing is sent before the title is known');
  secret.page.current = {url, title: 'Password reset for Anna', status: 'complete'};
  late.page.current = {url, title: 'Loading', status: 'complete'};
  normal.page.current = {url, title: 'Handbook', status: 'complete'};
  closed.page.current = null;
  await delay(500);
  late.page.current = {url, title: 'Password reset for Anna', status: 'complete'};
  await delay(1400);
  assert.deepEqual(secret.posted, []);
  assert.deepEqual(late.posted, [], 'an app that sets its title just after loading');
  assert.deepEqual(closed.posted, [], 'a page closed before it had a title');
  assert.deepEqual(normal.posted.map(event => event.action).sort(),
    ['navigation_committed', 'navigation_requested', 'navigation_started', 'page_view']);
  assert.equal(slow.posted.find(event => event.action === 'navigation_requested').page.title, '',
    'the page being opened does not carry the title of the page before it');
  await delay(8600);
  assert.deepEqual(download.posted.map(event => event.action), ['navigation_requested'], 'a download opens no page');
});
