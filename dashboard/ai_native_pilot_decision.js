/* Pilot decision review over the current, original joint evidence selection. */
const HEX = /^[a-f0-9]{64}$/;
const ARMS = ['human_baseline','ai_pilot'];
const COSTS = ['model','tool','human_review','other_runtime'];
const STATUSES = ['not_started','failed','timeout','withdrawn','pending_review','reviewed'];
const FORMAT = 'openworkgraph.ai-native-pilot-criteria.v1';
const RESULT = 'openworkgraph.ai-native-pilot-decision.v1';
const MAX_SMALL = 256*1024;
const MAX_DECLARATIONS = 1024*1024;
function requireValue(ok, message) {
  if (!ok) throw Error(message);
}
function exact(value, fields) {
  return value && typeof value === 'object' && !Array.isArray(value) &&
    JSON.stringify(Object.keys(value).sort()) === JSON.stringify(fields.slice().sort());
}
export function declarationTemplate(frozen) {
  requireValue(frozen?.format === FORMAT && HEX.test(frozen.criteria_sha256) &&
    Array.isArray(frozen.case_ids) && frozen.case_ids.length > 0 && frozen.case_ids.length <= 25 &&
    new Set(frozen.case_ids).size === frozen.case_ids.length, 'Choose valid frozen criteria.');
  const currency = frozen.criteria?.currency;
  requireValue(/^[A-Z]{3}$/.test(currency), 'Invalid currency.');
  return {
    reviews: frozen.case_ids.flatMap(case_id => ARMS.map(arm => ({case_id,arm,status:'not_started'}))),
    costs: frozen.case_ids.flatMap(case_id => ARMS.map(arm => ({
      case_id,arm,currency,components:Object.fromEntries(COSTS.map(key=>[key,null]))
    }))),
    fixed: Object.fromEntries(ARMS.map(arm=>[arm,null]))
  };
}
export function parseDeclarations(raw, frozen) {
  requireValue(typeof raw === 'string' && new TextEncoder().encode(raw).length <= MAX_DECLARATIONS,
    'Declarations exceed 1 MiB.');
  const value = JSON.parse(raw);
  requireValue(exact(value,['reviews','costs','fixed']), 'Use the pilot declaration template.');
  const template = declarationTemplate(frozen);
  const ids = new Set(frozen.case_ids);
  for (const [label, rows] of [['reviews',value.reviews],['costs',value.costs]]) {
    requireValue(Array.isArray(rows) && rows.length <= template[label].length, 'Invalid '+label+' inventory.');
    const seen = new Set();
    for (const row of rows) {
      requireValue(row && ids.has(row.case_id) && ARMS.includes(row.arm), 'Unknown case or arm.');
      const key = row.case_id+':'+row.arm;
      requireValue(!seen.has(key), 'Duplicate '+label+' case/arm.');
      seen.add(key);
      if(label==='reviews') requireValue(STATUSES.includes(row.status), 'Invalid disposition.');
      else requireValue(row.currency===frozen.criteria.currency && exact(row.components,COSTS), 'Invalid cost components.');
    }
  }
  requireValue(exact(value.fixed,ARMS),'Invalid fixed costs.');
  return value;
}
function boundedInteger(value,min,max,label) {
  requireValue(/^\d+$/.test(value) && Number.isSafeInteger(Number(value)) &&
    Number(value)>=min && Number(value)<=max, 'Invalid '+label+'.');
  return Number(value);
}
export function validateResult(value,basis,frozen) {
  requireValue(value?.format===RESULT && HEX.test(value.report_sha256) &&
    value.joint_review_sha256===basis.report.review_sha256 &&
    value.criteria_sha256===frozen.criteria_sha256 &&
    value.idea_revision===basis.report.idea_revision &&
    value.spec_sha256===basis.report.spec_sha256 &&
    value.idea_id===basis.report.idea_id && value.project_id===basis.report.project_id &&
    value.currency===frozen.criteria.currency &&
    value.case_count===frozen.case_ids.length &&
    JSON.stringify(value.cases?.map(x=>x.case_id))===JSON.stringify(frozen.case_ids) &&
    ['business_outcomes_verified','execution_authorized','deployment_verified','realized_savings_verified',
      'cost_sources_verified','reviewer_independence_verified'].every(k=>value[k]===false),
    'Unexpected pilot review response.');
  return value;
}
function fractionLabel(value) {
  if(value===null) return 'Unknown';
  if(!value || !Number.isSafeInteger(value.numerator)||!Number.isSafeInteger(value.denominator)||value.denominator<=0)
    throw Error('Invalid ratio.');
  return value.numerator+'/'+value.denominator;
}
function readable(s){return String(s).replaceAll('_',' ');}
function renderReport(host,value) {
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  host.replaceChildren();
  host.append(el('h4',readable(value.decision)),
    el('p','Declared review only. No authorization, independent quality verification or causal savings.'));
  const gates=el('ul');
  for(const [key,status] of Object.entries(value.gates)) gates.append(el('li',readable(key)+': '+readable(status)));
  host.append(gates);
  const table=el('table'),thead=el('thead'),header=el('tr'),body=el('tbody');
  for(const label of ['Measure','Human baseline','AI pilot']){
    const th=el('th',label);th.scope='col';header.append(th);
  }
  thead.append(header);table.append(thead,body);
  const metrics=[
    ['Planned cases','planned_cases'],
    ['Qualified success lower bound','qualified_success_lower',fractionLabel],
    ['Qualified success upper bound','qualified_success_upper',fractionLabel],
    ['Wrong action lower bound','wrong_action_lower',fractionLabel],
    ['Wrong action upper bound','wrong_action_upper',fractionLabel],
    ['Known cost subtotal (minor units)','known_cost_subtotal_minor'],
    ['Unknown cost components','unknown_cost_components'],
    ['Reported total cost (minor units)','reported_total_cost_minor'],
    ['Cost per qualified success (minor units)','cost_per_qualified_success_minor',fractionLabel],
    ['Human minutes (complete inventory)','reported_human_minutes'],
    ['Missing human minute declarations','human_minutes_unknown_count']
  ];
  for(const [label,key,format] of metrics){
    const tr=el('tr'),th=el('th',label);th.scope='row';tr.append(th);
    for(const arm of ARMS){
      const metric=value.arms[arm][key];
      tr.append(el('td',format?format(metric):metric===null?'Unknown':String(metric)));
    }
    body.append(tr);
  }
  host.append(el('p','Currency: '+value.currency+'. Cost figures use minor units and exact fractions.'),table,
    el('p','Reported pilot minus baseline cost per qualified success: '+fractionLabel(value.reported_cost_per_success_delta_minor)));
  const cases=el('ul');
  for(const row of value.cases){
    const li=el('li',row.case_id+' · '+readable(row.native_observation_status)+' · '+readable(row.historical_source_status));
    const nested=el('ul');
    for(const arm of ARMS){
      const a=row.arms[arm],q=a.assessment.qualified;
      nested.append(el('li',readable(arm)+': '+readable(a.assessment.status)+'; qualified success '+(q===null?'unknown':q?'yes':'no')+
        '; '+COSTS.filter(k=>a.costs[k]===null).length+' unknown cost components.'));
    }
    if(row.evidence_review_gaps.length)nested.append(el('li','Evidence gaps: '+row.evidence_review_gaps.map(readable).join(', ')));
    li.append(nested);cases.append(li);
  }
  host.append(el('h5','Every planned case'),cases,el('p',value.interpretation));
}
export function mountPilotDecision(host,{api,getPlan,getJoint,isCurrent}) {
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const field=(label,node)=>{const n=el('label',label+' ');n.style.display='block';n.style.margin='0.5rem 0';n.append(node);return n;};
  const button=text=>{const n=el('button',text);n.type='button';return n;};
  const input=(max,placeholder)=>{const n=el('input');n.maxLength=max;n.placeholder=placeholder||'';return n;};
  const file=()=>{const n=el('input');n.type='file';n.accept='.json,application/json';return n;};
  const scope=input(200,'Department or workflow scope'),currency=input(3,'SEK');
  const success=input(5,'9000'),wrong=input(5,'0'),cap=input(13,'500'),minimum=input(2,'5');
  for(const n of [success,wrong,cap,minimum])n.inputMode='numeric';
  const policy=input(64,'Independently retained rubric SHA-256'),confirm=el('input');confirm.type='checkbox';
  const freeze=button('Freeze pilot criteria'),saveCriteria=button('Download frozen criteria JSON');
  const criteriaFile=file(),criteriaPin=input(64,'Independently retained criteria SHA-256'),loadCriteria=button('Load frozen criteria');
  const declarationFile=file(),loadDeclaration=button('Load declaration JSON'),newTemplate=button('Create blank declaration template');
  const raw=el('textarea');raw.rows=14;raw.maxLength=MAX_DECLARATIONS;
  const saveDeclarations=button('Download declarations JSON'),run=button('Compare pilot to human baseline'),saveReport=button('Download pilot decision report');
  const status=el('p','Freeze or load criteria, then complete every planned case.');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const result=el('div'),selection=el('p');
  let frozen=null,report=null,reportBasis=null,busy=false,generation=0,usagePanel=null,declarationEditor=null;
  const controls=[scope,currency,success,wrong,cap,minimum,policy,confirm,criteriaFile,criteriaPin,declarationFile,raw];
  function refresh(){
    controls.forEach(n=>n.disabled=busy);
    freeze.disabled=busy||!confirm.checked||!getPlan();
    saveCriteria.disabled=busy||!frozen;
    loadCriteria.disabled=busy||!criteriaFile.files?.[0]||!HEX.test(criteriaPin.value.trim());
    newTemplate.disabled=busy||!frozen;
    loadDeclaration.disabled=busy||!frozen||!declarationFile.files?.[0];
    saveDeclarations.disabled=busy||!frozen||!raw.value.trim();
    run.disabled=busy||!frozen||!raw.value.trim()||!getJoint();
    saveReport.disabled=busy||!report||!reportBasis||!isCurrent(reportBasis);
    selection.textContent=frozen?frozen.case_ids.length+' frozen cases; criteria SHA-256: '+frozen.criteria_sha256:'No criteria selected.';usagePanel?.refresh();declarationEditor?.refresh();
  }
  function invalidate(){
    generation++;
    report=null;reportBasis=null;result.replaceChildren();
    refresh();
  }
  function clearCriteria(){
    frozen=null;raw.value='';criteriaFile.value='';criteriaPin.value='';invalidate();
  }
  function changeCriteria(){
    if(frozen){clearCriteria();status.textContent='Criteria inputs changed. Freeze a new plan before review.';}
    refresh();
  }
  for(const n of [scope,currency,success,wrong,cap,minimum,policy])n.addEventListener('input',changeCriteria);
  confirm.addEventListener('change',refresh);
  criteriaFile.addEventListener('change',refresh);
  criteriaPin.addEventListener('input',refresh);
  declarationFile.addEventListener('change',refresh);
  raw.addEventListener('input',invalidate);
  async function original(node,limit){
    const f=node.files?.[0];
    requireValue(f&&f.size&&f.size<=limit,'Choose a bounded original JSON file.');
    return new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer());
  }
  async function request(url,body){
    const r=await api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    return r.json();
  }
  function download(name,value){
    const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));
    const a=el('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function chooseCriteria(value,expected){
    declarationTemplate(value);
    requireValue(value.criteria_sha256===expected&&value.execution_authorized===false&&
      value.prospective_enrollment_verified===false,'Unexpected criteria response.');
    frozen=value;raw.value='';invalidate();
  }
  freeze.onclick=async()=>{
    if(freeze.disabled)return;
    const planBasis=getPlan();
    if(!planBasis)return;
    invalidate();const ticket=generation;busy=true;refresh();
    try{
      const data=await planBasis.read();
      const spec={scope_label:scope.value.trim(),currency:currency.value.trim().toUpperCase(),
        minimum_quality_success_bps:boundedInteger(success.value,1,10000,'minimum success basis points'),
        maximum_wrong_action_bps:boundedInteger(wrong.value,0,10000,'maximum wrong-action basis points'),
        maximum_cost_per_success_minor:boundedInteger(cap.value,0,10**12,'cost ceiling'),
        minimum_cases:boundedInteger(minimum.value,1,25,'minimum cases'),review_policy_sha256:policy.value.trim()};
      if(ticket!==generation||!planBasis.current())return;
      const value=await request('/v1/ai-native-pilot/criteria',{...data,criteria:spec,confirm_freeze:true});
      if(ticket!==generation||!planBasis.current())return;
      requireValue(value.plan_sha256===data.plan_sha256,'Frozen roster changed.');
      chooseCriteria(value,value.criteria_sha256);
      status.textContent='Criteria frozen. Download and independently retain the SHA-256 before collecting outcomes.';
    }catch(e){if(ticket===generation)status.textContent=e.message;}finally{busy=false;confirm.checked=false;refresh();}
  };
  loadCriteria.onclick=async()=>{
    if(loadCriteria.disabled)return;
    invalidate();const ticket=generation;busy=true;refresh();
    try{
      const value=JSON.parse(await original(criteriaFile,MAX_SMALL));
      if(ticket!==generation)return;
      chooseCriteria(value,criteriaPin.value.trim());
      status.textContent='Frozen criteria selected. The server will revalidate the exact hash and roster before review.';
    }catch(e){if(ticket===generation)status.textContent=e.message;}finally{busy=false;refresh();}
  };
  saveCriteria.onclick=()=>{if(!saveCriteria.disabled)download('owg-frozen-pilot-criteria.json',frozen);};
  newTemplate.onclick=()=>{
    if(newTemplate.disabled)return;
    raw.value=JSON.stringify(declarationTemplate(frozen),null,2);invalidate();
    status.textContent='Blank case declarations prepared. Replace not-started dispositions and unknown costs only with actual reviewed information.';
  };
  loadDeclaration.onclick=async()=>{
    if(loadDeclaration.disabled)return;
    invalidate();const ticket=generation;busy=true;refresh();
    try{
      const value=await original(declarationFile,MAX_DECLARATIONS);
      if(ticket!==generation)return;
      parseDeclarations(value,frozen);raw.value=value;
      status.textContent='Declaration file selected. Review its provenance before comparison.';
    }catch(e){if(ticket===generation)status.textContent=e.message;}finally{busy=false;refresh();}
  };
  saveDeclarations.onclick=()=>{
    try{if(!saveDeclarations.disabled)download('owg-pilot-declarations.json',parseDeclarations(raw.value,frozen));}
    catch(e){status.textContent=e.message;}
  };
  run.onclick=async()=>{
    if(run.disabled)return;
    const basis=getJoint(),selected=frozen;
    invalidate();const ticket=generation;busy=true;refresh();
    try{
      parseDeclarations(raw.value,selected);
      requireValue(selected.plan_sha256===basis.report.plan_sha256,'Criteria and reviewed roster differ.');
      const value=await request(basis.project+'/pilot-decision',{
        joint_input:basis.data,expected_joint_review_sha256:basis.report.review_sha256,
        criteria_json:JSON.stringify(selected),criteria_sha256:selected.criteria_sha256,declarations_json:raw.value
      });
      if(ticket!==generation||!isCurrent(basis)||selected!==frozen)return;
      validateResult(value,basis,selected);
      renderReport(result,value);report=value;reportBasis=basis;
      status.textContent='Pilot reviewed against the current recomputed joint evidence. This is not permission to deploy.';
    }catch(e){if(ticket===generation)status.textContent=e.message;}finally{busy=false;refresh();}
  };
  saveReport.onclick=()=>{if(!saveReport.disabled&&isCurrent(reportBasis))download('owg-pilot-decision-report.json',report);};
  const details=el('details');details.id='owgNativePilotDecision';
  details.append(el('summary','Compare pilot quality and spending against a human baseline'),
    el('p','Freeze criteria before collecting data if possible. Use the same planned cases for both arms. Every missing or failed case stays in the denominator. The report never grants deployment permission.'),
    field('Pilot scope',scope),field('Currency (three letters)',currency),field('Minimum qualified success (basis points, 10000 = 100%)',success),
    field('Maximum consequential wrong actions (basis points)',wrong),field('Maximum cost per qualified success (minor units)',cap),
    field('Minimum planned cases',minimum),field('Independent review rubric SHA-256',policy),
    field('I confirm these declared pilot criteria',confirm),freeze,saveCriteria,
    field('Frozen criteria JSON',criteriaFile),field('Retained criteria SHA-256',criteriaPin),loadCriteria,selection,
    newTemplate,field('Existing declaration JSON',declarationFile),loadDeclaration,
    field('Quality and cost declarations JSON',raw),saveDeclarations,
    el('p','For reviewed rows supply output_sha256, review_policy_sha256, reviewer_id, task_success, consequential_wrong_action and human_minutes (null if unknown). Cost components are null or objects with minor_units, basis and source_sha256. Fixed cost rows also include currency. Billed/allocated costs require a source digest reference.'),
    run,status,result,saveReport);
  const editorHost=el('div'),usageHost=el('div');details.append(editorHost,usageHost);
  host.append(details);refresh();
  import('/ai-native-pilot-editor.js').then(module=>{
    declarationEditor=module.mountPilotDeclarationEditor(editorHost,{
      getState:()=>({busy,frozen,raw:raw.value}),
      writeDeclarations:value=>{raw.value=JSON.stringify(value,null,2);invalidate();}
    });
  }).catch(()=>{editorHost.textContent='Guided editor unavailable; manual declaration JSON remains editable.';});
  import('/ai-native-pilot-usage.js').then(module=>{
    usagePanel=module.mountPilotUsage(usageHost,{
      api,getFrozen:()=>busy?null:frozen,getPlan,
      readDeclarations:()=>raw.value.trim()?parseDeclarations(raw.value,frozen):declarationTemplate(frozen),
      writeDeclarations:value=>{raw.value=JSON.stringify(value,null,2);invalidate();}
    });
  }).catch(()=>{usageHost.textContent='Usage reconciliation unavailable; manual pilot costs remain editable.';});
  return {invalidate:()=>{usagePanel?.invalidate();invalidate();},refresh};
}
