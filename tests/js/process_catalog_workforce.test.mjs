import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const read=path=>fs.readFileSync(new URL('../../'+path,import.meta.url),'utf8');
const registrySource=read('dashboard/module_registry.js');
const catalogSource=read('dashboard/process_catalog.js');
const workforceSource=read('dashboard/process_catalog_workforce.js');

class Element {
  constructor(tag){this.tag=tag;this.children=[];this.handlers={};this.attrs={};this.dataset={};this.style={};this.textContent='';this.value='';this.isConnected=true;}
  append(...nodes){this.children.push(...nodes);}
  appendChild(node){
    // Like a browser select, default to the first option's value.
    if(this.tag==='select'&&!this.value&&node.tag==='option')this.value=node.value;
    this.append(node);return node;
  }
  prepend(node){this.children.unshift(node);}
  replaceChildren(...nodes){this.children=nodes;}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(k,fn){this.handlers[k]=fn;}
  dispatchEvent(){return true;}
  closest(){return null;}
  click(){}
  scrollIntoView(){}
  walk(){return [this,...this.children.flatMap(n=>typeof n==='object'?n.walk():[])];}
}

const journal={workflow_id:'process_test',revision:3,monitor_id:'monitor_1',title:'Invoice review',priority:'monitoring',
  recorded_cases:2,started_window_cases:2,included_in_totals:true,exclusion_reasons:[],as_of_ms:0,head_sha256:'a'.repeat(64),
  sticky_rollback_triggers:[],rollback_referral_recorded:false,due_for_review_windows:[],source_outcomes:{confirmed:0,bound:0},
  source_finance:{matched:0,mismatched:0,unknown:0},outcome_corroboration:{matched:0,enrolled:0,conflicts:0},
  finance_reconciled_windows:[],scheduled_deadline_review_enabled:false,arms:{},currency:'USD'};

// Load scripts in dashboard order while the document is still parsing, as the
// served index does, then fire DOMContentLoaded.
function page({registry=null,scripts=[catalogSource,workforceSource]}={}){
  const ready=[];
  const document={readyState:'loading',addEventListener(k,fn){if(k==='DOMContentLoaded')ready.push(fn);}};
  const root=new Element('main');root.id='panel-evidence';document.body=root;
  document.querySelector=()=>null;
  document.getElementById=id=>root.walk().find(n=>n.id===id);
  document.createElement=tag=>new Element(tag);document.createElementNS=(_,tag)=>new Element(tag);
  const requests=[];
  const window={__owgAuthReady:Promise.resolve(true),confirm:()=>true};
  if(registry)window.__owgDashboardModuleConfig=registry;
  const fetch=async(path,options)=>{
    requests.push({path,options});
    if(path==='/v1/process-catalog/procurement-workforce/overview')return {ok:true,json:async()=>({journal_count:1,included_journals:1,
      excluded_journals:0,unreadable_journals:[],as_of_server_ms:0,totals_may_be_incomplete:false,currency_totals:[],journals:[journal]})};
    if(path.startsWith('/v1/process-catalog/revision?'))return {ok:true,json:async()=>({workflow_id:'process_test',revision:3,content_sha256:'b'.repeat(64),
      process_model:{activities:[],transitions:[],baseline_path:[]}})};
    return {ok:false,json:async()=>({detail:'Not available in this fixture'})};
  };
  const context={document,window,fetch,URLSearchParams,MutationObserver:class{observe(){}}};
  if(registry)vm.runInNewContext(registrySource,context);
  for(const source of scripts)vm.runInNewContext(source,context);
  document.readyState='interactive';
  for(const fn of ready)fn();
  const card=()=>document.getElementById('owgProcessCatalog');
  return {window,root,card,requests,button:text=>root.walk().find(n=>n.tag==='button'&&n.textContent===text)};
}

const flush=()=>new Promise(resolve=>setTimeout(resolve,0));

test('workforce controls mount inside the catalog card in their original position',()=>{
  const {card}=page();
  const nodes=card().children;
  const index=predicate=>nodes.findIndex(predicate);
  const backlog=index(n=>n.id==='owgCatalogBacklog');
  const review=index(n=>n.tag==='button'&&n.textContent==='Review AI workforce monitoring');
  const overview=index(n=>n.id==='owgWorkforceOverview');
  const status=index(n=>n.id==='owgCatalogStatus');
  assert.ok(backlog>=0&&review===backlog+1&&overview===review+1,'overview follows the improvement backlog');
  assert.ok(status>overview+3,'exchange, schedule and allocation controls precede the status line');
  assert.equal(nodes.filter(n=>n.textContent==='AI workforce monitoring controls are unavailable in this dashboard build.').length,0);
});

test('overview fetches the local workforce summary and opens revisions through the catalog contract',async()=>{
  const {button,requests,root}=page({registry:{modules:{'process-catalog':{card:'owgProcessCatalog',panel:'panel-evidence'}},
    features:{'process-catalog':true}}});
  button('Review AI workforce monitoring').handlers.click();
  await flush();await flush();
  assert.ok(requests.some(r=>r.path==='/v1/process-catalog/procurement-workforce/overview'));
  assert.ok(root.walk().some(n=>n.textContent==='Invoice review · r3 · monitor_1'));
  assert.ok(root.walk().some(n=>n.tag==='summary'&&n.textContent==='Manage retained monitoring journals'),'journal workbench is attached per journal');
  button('Open saved revision').handlers.click();
  await flush();await flush();
  const opened=requests.find(r=>r.path.startsWith('/v1/process-catalog/revision?'));
  assert.ok(opened,'saved revision opened');
  const params=new URLSearchParams(opened.path.split('?')[1]);
  assert.equal(params.get('workflow_id'),'process_test');assert.equal(params.get('revision'),'3');
});

test('a disabled catalog feature neither mounts nor publishes workforce controls',()=>{
  const {window,card}=page({registry:{modules:{},features:{'process-catalog':false}}});
  assert.equal(card(),undefined);
  assert.equal(window.owgDashboardModules.resolveContract('process-catalog-workforce-v1'),undefined);
});

test('the catalog card still renders and explains when the companion is missing',()=>{
  const {card,button}=page({scripts:[catalogSource]});
  assert.ok(card());
  assert.equal(button('Review AI workforce monitoring'),undefined);
  assert.ok(card().children.some(n=>n.textContent==='AI workforce monitoring controls are unavailable in this dashboard build.'));
  assert.ok(button('Load saved designs'));
});

test('the published contract exposes only the declared interface',()=>{
  const {window}=page({registry:{modules:{'process-catalog':{card:'owgProcessCatalog',panel:'panel-evidence'}},features:{'process-catalog':true}}});
  const contract=window.owgDashboardModules.resolveContract('process-catalog-workforce-v1');
  assert.deepEqual(Object.keys(contract),['install','installJournalWorkbench']);
  assert.equal(Object.isFrozen(contract),true);
});
