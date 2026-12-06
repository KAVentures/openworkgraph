/* Explicit private workspace save/restore. Historical comparison replay is
 * not a current saved portfolio snapshot. No selection or confirmation is
 * restored, and the original ordinary proposal editor remains untouched.
 */
const HEX=/^[a-f0-9]{64}$/,MAX_BYTES=6*1024*1024,MAX_REQUEST=8*1024*1024,MAX_ARTIFACT=4*1024*1024,MAX_PLAN=256*1024;
const FORMAT='openworkgraph.implementation-cross-packet-private-workspace.v1';
const RESPONSE='openworkgraph.implementation-cross-packet-workspace-response.v1';
const TRUE=['contains_private_original_checkpoints','original_checkpoint_texts_preserved','retained_inventory_replayed','local_private_retention_required'];
const FALSE=['current_portfolio_snapshot_retained','current_portfolio_snapshot_restored','current_saved_idea_revisions_verified','editor_selection_restored',
 'planning_write_preview_restored','final_confirmation_restored','credentials_scanned_or_redacted','semantic_correctness_verified','source_authenticity_verified',
 'representative_coverage_verified','actual_business_case_identity_verified','actual_workload_independence_verified','actual_cost_verified',
 'realized_savings_verified','feasibility_verified','risk_verified','execution_authorized','deployment_verified','company_approval_granted',
 'portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'];
const enc=new TextEncoder(),bytes=x=>enc.encode(x).length;
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=x=>typeof x==='string'&&HEX.test(x);
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
const text=(x,max)=>typeof x==='string'&&bytes(x)>0&&bytes(x)<=max;
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
const equal=(a,b)=>canonical(a)===canonical(b);
function inspectInputs(x,C){
 need(exact(x,['items','inventory_sha256','worklist_json','comparison_sha256'])&&hex(x.inventory_sha256)&&
  (x.worklist_json===null)===(x.comparison_sha256===null),'Invalid private workspace retained stages.');
 C.validateItems(x.items);
 if(x.worklist_json!==null){
  need(text(x.worklist_json,MAX_PLAN)&&hex(x.comparison_sha256),'Invalid retained comparison inputs.');
  const w=JSON.parse(x.worklist_json);
  need(w?.format==='openworkgraph.implementation-cross-packet-worklist.v1'&&w.inventory_sha256===x.inventory_sha256&&
   w.confirm_human_reviewed_assumptions===true&&Array.isArray(w.candidates),'Retained comparison requires exact previously reviewed assumptions.');
 }
 return x;
}
export function workspaceInputs(s,C){
 need(s?.inventory&&hex(s.inventory.inventory_sha256)&&((s.comparison==null)===(s.comparisonPlan==null)),'Review exact inventory first.');
 const x={items:s.items.map(r=>({...r})),inventory_sha256:s.inventory.inventory_sha256,
  worklist_json:s.comparisonPlan?JSON.stringify(s.comparisonPlan):null,comparison_sha256:s.comparison?.comparison_sha256??null};
 inspectInputs(x,C);C.inspectInventory(s.inventory,x.items);
 if(s.comparison)C.inspectComparison(s.comparison,s.inventory,s.comparisonPlan);
 return x;
}
export function createRequest(x,C){
 inspectInputs(x,C);
 const req={inputs:x,confirmed:true};
 need(bytes(JSON.stringify(req))<=MAX_REQUEST,'Private workspace request exceeds encoded local budget.');
 return req;
}
export function inspectWorkspace(raw,expected,C){
 need(text(raw,MAX_BYTES)&&hex(expected),'Choose bounded private workspace and independent digest.');
 const v=JSON.parse(raw);
 need(exact(v,['format','inputs','retained_stage','retained_comparison_replayed','workspace_sha256',...TRUE,...FALSE])&&
  v.format===FORMAT&&v.workspace_sha256===expected&&TRUE.every(k=>v[k]===true)&&FALSE.every(k=>v[k]===false),
  'Unexpected private workspace envelope or authority.');
 const x=inspectInputs(v.inputs,C),compared=x.worklist_json!==null;
 need(v.retained_stage===(compared?'reviewed_comparison':'reviewed_inventory')&&v.retained_comparison_replayed===compared,
  'Private retained comparison stage differs.');
 return v;
}
function envelope(response,op,C){
 need(response?.format===RESPONSE&&response.operation===op&&hex(response.workspace_sha256)&&
  response.execution_authorized===false&&response.portfolio_written===false&&response.external_model_invoked===false&&response.external_sharing_authorized===false&&
  response.current_portfolio_snapshot_restored===false&&response.editor_selection_restored===false&&response.final_confirmation_restored===false,
  'Unexpected private workspace response.');
 const v=inspectWorkspace(response.workspace_json,response.workspace_sha256,C);
 need(v.retained_stage===response.retained_stage,'Private workspace stage differs.');
 return v;
}
export function inspectCreated(response,x,C){
 const v=envelope(response,'workspace-create',C);
 need(equal(v.inputs,x),'Private workspace original inputs changed.');
 return {value:v,raw:response.workspace_json};
}
export function restoreRequest(raw,expected,C){
 inspectWorkspace(raw,expected,C);
 const req={workspace_json:raw,expected_workspace_sha256:expected,confirmed:true};
 need(bytes(JSON.stringify(req))<=MAX_REQUEST,'Private workspace restore exceeds encoded local budget.');
 return req;
}
export function inspectRestored(response,raw,expected,C){
 const original=inspectWorkspace(raw,expected,C),v=envelope(response,'workspace-restore',C);
 need(v.workspace_sha256===expected&&equal(v,original)&&text(response.inventory_json,MAX_ARTIFACT),'Original private workspace changed.');
 const inv=JSON.parse(response.inventory_json),x=v.inputs;
 need(inv?.format==='openworkgraph.implementation-cross-packet-inventory.v1'&&inv.inventory_sha256===x.inventory_sha256&&
  inv.execution_authorized===false&&inv.portfolio_written===false&&inv.external_sharing_authorized===false,'Restored inventory pin differs.');
 C.inspectInventory(inv,x.items);
 let comparison=null,plan=null;
 if(x.worklist_json!==null){
  need(text(response.comparison_json,MAX_ARTIFACT),'Missing exact retained comparison.');
  const q=JSON.parse(response.comparison_json);plan=JSON.parse(x.worklist_json);
  need(q?.format==='openworkgraph.implementation-cross-packet-comparison.v1'&&q.comparison_sha256===x.comparison_sha256&&
   q.inventory_sha256===inv.inventory_sha256&&q.execution_authorized===false&&q.portfolio_written===false&&q.external_sharing_authorized===false,
   'Restored exact comparison pin differs.');
  C.inspectComparison(q,inv,plan);comparison={value:q,raw:response.comparison_json};
 }else need(response.comparison_json===null,'Unexpected retained comparison.');
 return {workspace:v,items:x.items.map(r=>({...r})),inventory:{value:inv,raw:response.inventory_json},comparison,comparisonPlan:plan};
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';l.append(n);return l;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
export function mountCrossPacketWorkspace(host,{core,getState,getBusy,post,lock,download,onRestore}){
 const root=el('details');root.id='owgCrossPacketWorkspace';root.append(el('summary','Pause or resume private cross-packet discovery'));
 const saveConsent=check(),save=button('Download private cross-packet workspace'),file=el('input'),pin=el('input'),
  restoreConsent=check(),load=button('Restore exact private cross-packet workspace'),msg=el('p','Review an exact candidate inventory before saving.');
 file.type='file';file.accept='.json,application/json';pin.maxLength=64;pin.autocomplete='off';pin.placeholder='Independently retained workspace SHA-256';
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 let busy=false,disposed=false,snapshot=null,epoch=0;
 const alive=()=>!disposed&&root.isConnected;
 function refresh(){
  if(!alive())return;
  const s=getState(),key=s?.inventory?.inventory_sha256+':'+(s?.comparison?.comparison_sha256??'');
  if(key!==snapshot){snapshot=key;epoch++;saveConsent.checked=false;}
  const ok=!busy&&!getBusy();
  saveConsent.disabled=!ok||!s?.inventory;save.disabled=saveConsent.disabled||!saveConsent.checked;
  file.disabled=pin.disabled=restoreConsent.disabled=!ok;
  load.disabled=!ok||!file.files?.[0]||!hex(pin.value.trim())||!restoreConsent.checked;
 }
 saveConsent.onchange=restoreConsent.onchange=refresh;
 file.onchange=pin.oninput=()=>{restoreConsent.checked=false;refresh();};
 save.onclick=async()=>{
  if(save.disabled)return;const s=getState(),ticket=epoch;busy=true;lock(true);refresh();
  try{
   const x=workspaceInputs(s,core),req=createRequest(x,core),
    v=inspectCreated(await post('/v1/ai-opportunity-handoff/cross-packet-workspace-create',req),x,core);
   if(!alive()||epoch!==ticket||!saveConsent.checked)return;
   download('owg-PRIVATE-cross-packet-workspace.json','application/json',v.raw);
   msg.textContent='Private workspace SHA-256: '+v.value.workspace_sha256+'. Keep independently and locally; this file is not suitable for external AI.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Private workspace refused.';}
  finally{busy=false;saveConsent.checked=false;lock(false);refresh();}
 };
 load.onclick=async()=>{
  if(load.disabled)return;const f=file.files[0],h=pin.value.trim(),ticket=epoch;busy=true;lock(true);refresh();
  try{
   need(Number.isSafeInteger(f.size)&&f.size>0&&f.size<=MAX_BYTES,'Choose a private workspace of at most 6 MiB.');
   const b=await f.arrayBuffer();need(b.byteLength===f.size,'Selected workspace changed.');
   const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(b);
   need(bytes(raw)===f.size,'Exact private UTF-8 bytes could not be preserved.');
   const req=restoreRequest(raw,h,core),v=inspectRestored(await post('/v1/ai-opportunity-handoff/cross-packet-workspace-restore',req),raw,h,core);
   if(!alive()||epoch!==ticket||file.files[0]!==f||pin.value.trim()!==h||!restoreConsent.checked)return;
   onRestore(v);file.value='';pin.value='';restoreConsent.checked=false;
   msg.textContent='Exact private workspace restored. Reconcile current saved ideas again; ordinary editor selection and confirmations were not restored.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Private workspace restore refused.';}
  finally{busy=false;restoreConsent.checked=false;lock(false);refresh();}
 };
 root.append(el('p','Retains all exact original private workflow checkpoints, reviewed inventory and any exact completed comparison. It does not retain current saved portfolio mappings, a pending write, unreviewed assumption edits, or editor selection. Sensitive contents are not scanned for credentials. Keep this file local.'),
  field('I explicitly retain this private cross-packet workspace.',saveConsent),save,
  field('Private cross-packet workspace JSON',file),field('Independent cross-packet workspace SHA-256',pin),
  field('I explicitly replace the current private cross-packet workspace; the ordinary editor stays unchanged.',restoreConsent),load,msg);
 host.append(root);refresh();return {refresh,clear(){disposed=true;epoch++;root.replaceChildren();}};
}
