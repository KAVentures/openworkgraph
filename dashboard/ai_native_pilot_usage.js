/* Local usage accounting handoff; report stays in exact server-returned JSON. */
const HEX=/^[a-f0-9]{64}$/;
const ARMS=['human_baseline','ai_pilot'];
const COSTS=['model','tool','human_review','other_runtime'];
const MAX=16*1024*1024;
function requireValue(ok,message){if(!ok)throw Error(message);}
function exact(x,keys){return x&&typeof x==='object'&&!Array.isArray(x)&&JSON.stringify(Object.keys(x).sort())===JSON.stringify(keys.slice().sort());}
export function usageTemplate(frozen){
  requireValue(frozen?.format==='openworkgraph.ai-native-pilot-criteria.v1'&&HEX.test(frozen.criteria_sha256)&&
    Array.isArray(frozen.case_ids)&&frozen.case_ids.length>0&&frozen.case_ids.length<=25,'Freeze valid pilot criteria first.');
  return {format:'openworkgraph.ai-native-usage-ledger.v1',criteria_sha256:frozen.criteria_sha256,currency:frozen.criteria.currency,
    inventory_complete_declared:false,coverage:frozen.case_ids.flatMap(case_id=>ARMS.map(arm=>({case_id,arm,expected_request_count:null}))),
    rates:[],receipts:[]};
}
export function mergeModelCosts(declarations,components,frozen,reportPin){
  requireValue(exact(declarations,['reviews','costs','fixed'])&&Array.isArray(declarations.costs)&&Array.isArray(components)&&HEX.test(reportPin),'Invalid declaration or cost import.');
  const copy=JSON.parse(JSON.stringify(declarations)),index=new Map(),seen=new Set(),ids=new Set(frozen.case_ids);
  const key=r=>r.case_id+':'+r.arm;
  for(const r of copy.costs){
    requireValue(r&&ids.has(r.case_id)&&ARMS.includes(r.arm)&&r.currency===frozen.criteria.currency&&exact(r.components,COSTS)&&!index.has(key(r)),'Invalid existing cost row.');
    index.set(key(r),r);
  }
  let added=0,unchanged=0;
  for(const c of components){
    requireValue(exact(c,['case_id','arm','currency','model'])&&ids.has(c.case_id)&&ARMS.includes(c.arm)&&c.currency===frozen.criteria.currency&&!seen.has(key(c))&&
      exact(c.model,['minor_units','basis','source_sha256'])&&Number.isSafeInteger(c.model.minor_units)&&c.model.minor_units>=0&&c.model.minor_units<=10**12&&
      ['billed','estimated','declared_zero'].includes(c.model.basis)&&
      (c.model.basis!=='declared_zero'||c.model.minor_units===0)&&c.model.source_sha256===reportPin,'Invalid model cost candidate.');
    seen.add(key(c));
    let target=index.get(key(c));
    if(!target){target={case_id:c.case_id,arm:c.arm,currency:c.currency,components:Object.fromEntries(COSTS.map(k=>[k,null]))};copy.costs.push(target);index.set(key(c),target);}
    if(target.components.model!==null){
      requireValue(target.components.model.minor_units===c.model.minor_units&&target.components.model.basis===c.model.basis&&
        target.components.model.source_sha256===c.model.source_sha256,'Existing model cost differs; edit it explicitly before applying.');
      unchanged++;continue;
    }
    target.components.model={...c.model};added++;
  }
  return {declarations:copy,added,unchanged};
}
export function validateUsageResponse(value,frozen){
  requireValue(value?.format==='openworkgraph.ai-native-usage-reconciliation-result.v1'&&
    value.criteria_sha256===frozen.criteria_sha256&&HEX.test(value.report_sha256)&&
    value.execution_authorized===false&&value.billing_verified===false&&typeof value.report_json==='string'&&
    new TextEncoder().encode(value.report_json).length<=MAX&&Array.isArray(value.components)&&
    Array.isArray(value.case_statuses)&&value.case_statuses.length===frozen.case_ids.length*2&&
    ['provider_receipt_count','unallocated_count','unknown_cost_count'].every(k=>Number.isSafeInteger(value[k])&&value[k]>=0&&value[k]<=10000),
    'Unexpected usage reconciliation response.');
  const report=JSON.parse(value.report_json);
  requireValue(report.report_sha256===value.report_sha256&&report.criteria_sha256===frozen.criteria_sha256&&
    report.currency===frozen.criteria.currency&&report.execution_authorized===false&&report.billing_verified===false,
    'Usage report lineage mismatch.');
  // Verify bounded components structurally without reserializing the exact
  // report; large rational numerators may not be representable in JS numbers.
  mergeModelCosts({reviews:[],costs:[],fixed:{}},value.components,frozen,value.report_sha256);
  const ids=new Set(frozen.case_ids),seen=new Set();
  for(const r of value.case_statuses){
    const key=r.case_id+':'+r.arm;
    requireValue(ids.has(r.case_id)&&ARMS.includes(r.arm)&&!seen.has(key)&&Array.isArray(r.blockers)&&r.blockers.every(b=>typeof b==='string')&&
      Number.isSafeInteger(r.request_count)&&r.request_count>=0&&r.request_count<=10000,'Invalid usage coverage.');
    seen.add(key);
  }
  return value;
}
export function mountPilotUsage(host,{api,getFrozen,getPlan,readDeclarations,writeDeclarations}){
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const field=(label,node)=>{const n=el('label',label+' ');n.style.display='block';n.style.margin='0.5rem 0';n.append(node);return n;};
  const button=text=>{const n=el('button',text);n.type='button';return n;};
  const ledger=el('input');ledger.type='file';ledger.accept='.json,application/json';
  const create=button('Download usage ledger template'),run=button('Reconcile request usage and declared prices');
  const save=button('Download exact usage reconciliation report'),apply=button('Apply model cost candidates to blank cost fields');
  const confirm=el('input');confirm.type='checkbox';
  const status=el('p','Freeze pilot criteria and choose usage-only metadata.');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const result=el('div');let report=null,selected=null,busy=false,generation=0;
  function refresh(){
    const f=getFrozen(),p=getPlan();
    if(selected&&selected!==f){report=null;selected=null;result.replaceChildren();confirm.checked=false;generation++;}
    create.disabled=busy||!f;
    ledger.disabled=busy||!f;
    run.disabled=busy||!f||!p||!ledger.files?.[0];
    save.disabled=busy||!report;
    confirm.disabled=busy||!report||!report.components.length;
    apply.disabled=confirm.disabled||!confirm.checked;
  }
  function invalidate(){
    generation++;report=null;selected=null;confirm.checked=false;result.replaceChildren();refresh();
  }
  function download(name,text){
    const url=URL.createObjectURL(new Blob([text],{type:'application/json'})),a=el('a');
    a.href=url;a.download=name;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function render(value){
    result.replaceChildren();
    result.append(el('p',value.provider_receipt_count+' request receipts · '+value.unknown_cost_count+' unknown request costs · '+value.unallocated_count+' unallocated receipts.'),
      el('p',value.components.length+' cost candidates available. Values are declarations, not verified bills.'));
    const list=el('ul'),index=new Map(value.components.map(c=>[c.case_id+':'+c.arm,c.model]));
    for(const row of value.case_statuses){
      const cost=index.get(row.case_id+':'+row.arm);
      list.append(el('li',row.case_id+' · '+row.arm.replaceAll('_',' ')+' · '+row.request_count+' requests · '+
        (cost?cost.minor_units+' minor units ('+cost.basis+')':row.blockers.map(b=>b.replaceAll('_',' ')).join(', '))));
    }
    result.append(list);
  }
  ledger.addEventListener('change',invalidate);confirm.addEventListener('change',refresh);
  create.onclick=()=>{if(!create.disabled)download('owg-usage-ledger-template.json',JSON.stringify(usageTemplate(getFrozen()),null,2));};
  run.onclick=async()=>{
    if(run.disabled)return;
    const f=getFrozen(),p=getPlan(),file=ledger.files[0];invalidate();const ticket=generation;busy=true;refresh();
    try{
      requireValue(file.size>0&&file.size<=MAX,'Choose a usage-only JSON ledger of at most 16 MiB.');
      const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());
      const plan=await p.read();
      if(ticket!==generation||!p.current()||f!==getFrozen())return;
      const response=await api('/v1/ai-native-pilot/usage-reconcile',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...plan,criteria_json:JSON.stringify(f),criteria_sha256:f.criteria_sha256,ledger_json:raw})});
      const value=await response.json();
      if(ticket!==generation||!p.current()||f!==getFrozen())return;
      validateUsageResponse(value,f);render(value);report=value;selected=f;
      status.textContent='Usage reconciled. Review missing coverage and costs before applying model cost candidates.';
    }catch(e){if(ticket===generation)status.textContent=e.message;}finally{busy=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled)download('owg-usage-reconciliation.json',report.report_json);};
  apply.onclick=()=>{
    if(apply.disabled||selected!==getFrozen())return;
    try{
      const value=mergeModelCosts(readDeclarations(),report.components,selected,report.report_sha256);
      writeDeclarations(value.declarations);confirm.checked=false;
      status.textContent=value.added+' blank model cost fields populated; '+value.unchanged+' identical fields preserved. Other costs and review rows unchanged.';
    }catch(e){status.textContent=e.message;}finally{refresh();}
  };
  const details=el('details');details.id='owgPilotUsage';
  details.append(el('summary','Reconcile model usage and cost receipts'),el('p','Use usage-only metadata for OpenAI Chat/Responses, Anthropic Messages or explicit normalized local-model usage. Include failed requests and retries; unknown counts are not zero. No provider connection, pricing lookup or automatic billing.'),
    create,field('Original usage ledger JSON',ledger),run,status,result,save,
    field('I reviewed the model-cost candidates and want to fill blank local declaration fields',confirm),apply);
  host.append(details);refresh();
  return {refresh,invalidate};
}
