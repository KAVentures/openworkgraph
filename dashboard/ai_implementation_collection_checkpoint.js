/* Private exact collection checkpoint validation. The local server replays
 * original sources and all retained stages; no client inference or authority.
 */
const HEX=/^[a-f0-9]{64}$/,MAX=6*1024*1024,MAX_REQUEST=8*1024*1024,MAX_REPORT=2*1024*1024;
const enc=new TextEncoder(),bytes=x=>enc.encode(x).byteLength;
const FORMAT='openworkgraph.implementation-evidence-collection-private-checkpoint.v1';
const RESULT='openworkgraph.implementation-evidence-collection-checkpoint-response.v1';
const INPUT=['plan_json','plan_sha256','reads','report_sha256','selection'];
const FALSE=['credential_fields_added','credentials_scanned_or_redacted','external_sharing_authorized','execution_authorized',
 'external_model_invoked','approval_restored','final_editor_selection_restored','portfolio_written','knowledge_written',
 'source_authenticity_verified','representative_sample_verified','fresh_live_read_performed'];
const TRUE=['contains_private_original_evidence','contains_private_declared_notes','original_raw_source_texts_preserved',
 'failure_dispositions_preserved','local_private_retention_required'];
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=x=>typeof x==='string'&&HEX.test(x);
const exact=(v,ks)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===ks.slice().sort().join('|');
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
const equal=(a,b)=>canonical(a)===canonical(b);
const text=(x,max)=>typeof x==='string'&&bytes(x)>0&&bytes(x)<=max;
const stateOf=x=>x.selection?'selected_packet':x.report_sha256?'inspected':'collection';
function inputs(x,C){
 need(exact(x,INPUT)&&text(x.plan_json,MAX_REPORT)&&hex(x.plan_sha256)&&Array.isArray(x.reads)&&
  (x.report_sha256===null||hex(x.report_sha256)),'Invalid exact collection checkpoint inputs.');
 const plan=JSON.parse(x.plan_json);
 need(plan?.format==='openworkgraph.implementation-evidence-collection-plan.v1'&&plan.plan_sha256===x.plan_sha256,'Original collection plan pin differs.');
 C.inspectPlan(plan,{scope_label:plan.scope_label,selection_note:plan.selection_note,windows:plan.windows});
 need(x.reads.length===plan.windows.length&&new Set(x.reads.map(r=>r?.window_id)).size===plan.windows.length,
  'Every frozen read disposition must be retained.');
 const m=new Map(x.reads.map(r=>[r.window_id,r]));
 let total=0;
 for(const w of plan.windows){
  const r=m.get(w.window_id);
  need(exact(r,['window_id','state','source_json','failure_note'])&&C.STATES.includes(r.state),'Missing or invalid exact read disposition.');
  if(r.state==='retrieved'){
   need(r.failure_note===null&&text(r.source_json,2*1024*1024),'Invalid retained original source.');
   C.inspectOriginal(r.source_json,w);total+=bytes(r.source_json);
  }else need(r.source_json===null&&typeof r.failure_note==='string'&&r.failure_note.trim()&&r.failure_note.length<=1000,
   'Unretained read requires its declared failure disposition.');
 }
 need(total<=MAX_REQUEST,'Retained original source bytes exceed local budget.');
 if(x.selection!==null){
  const s=x.selection;
  need(x.report_sha256&&exact(s,['spec','selection_sha256','packet_sha256'])&&hex(s.selection_sha256)&&hex(s.packet_sha256)&&
   exact(s.spec,['included_window_ids','omission_note','confirm_omissions_reviewed','confirm_actor_mismatches_reviewed',
    'confirm_repeated_references_reviewed','max_packet_bytes'])&&
   Array.isArray(s.spec.included_window_ids)&&s.spec.included_window_ids.length>=1&&
   new Set(s.spec.included_window_ids).size===s.spec.included_window_ids.length&&
   s.spec.included_window_ids.every(k=>m.get(k)?.state==='retrieved')&&
   equal(s.spec.included_window_ids,plan.windows.filter(w=>s.spec.included_window_ids.includes(w.window_id)).map(w=>w.window_id))&&
   typeof s.spec.omission_note==='string'&&s.spec.omission_note.length<=2000&&
   [131072,524288,2097152,8388608].includes(s.spec.max_packet_bytes)&&
   ['confirm_omissions_reviewed','confirm_actor_mismatches_reviewed','confirm_repeated_references_reviewed'].every(k=>typeof s.spec[k]==='boolean'),
   'Invalid retained selected packet basis.');
 }
 return plan;
}
export function inspectCheckpoint(raw,expected,C){
 need(text(raw,MAX)&&hex(expected),'Choose bounded private checkpoint and independent digest.');
 const v=JSON.parse(raw);
 need(exact(v,['format','inputs','retained_stage','checkpoint_sha256',...FALSE,...TRUE])&&v.format===FORMAT&&v.checkpoint_sha256===expected&&
  FALSE.every(k=>v[k]===false)&&TRUE.every(k=>v[k]===true),'Unexpected private checkpoint envelope or authority.');
 inputs(v.inputs,C);
 need(v.retained_stage===stateOf(v.inputs),'Retained checkpoint stage differs.');
 return v;
}
function resultEnvelope(response,C){
 need(response?.format===RESULT&&hex(response.checkpoint_sha256)&&response.execution_authorized===false&&
  response.external_sharing_authorized===false&&response.portfolio_written===false&&response.approval_restored===false&&
  response.final_editor_selection_restored===false,'Unexpected private checkpoint response.');
 const v=inspectCheckpoint(response.checkpoint_json,response.checkpoint_sha256,C);
 need(v.retained_stage===response.retained_stage,'Private checkpoint stage differs.');
 return v;
}
export function checkpointRequest(x,C){
 inputs(x,C);
 const payload={inputs:x,confirmed:true};
 need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Private checkpoint request exceeds local budget.');
 return payload;
}
export function inspectCreated(response,x,C){
 const v=resultEnvelope(response,C);
 need(equal(v.inputs,x),'Private collection checkpoint inputs changed.');
 return {value:v,raw:response.checkpoint_json};
}
export async function restoreRequest(file,expected,C){
 need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=MAX,'Choose bounded private checkpoint.');
 const rawBytes=await file.arrayBuffer();
 need(rawBytes.byteLength===file.size,'Selected private checkpoint changed.');
 const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(rawBytes);
 need(bytes(raw)===file.size,'Selected private UTF-8 bytes could not be preserved.');
 inspectCheckpoint(raw,expected,C);
 const payload={checkpoint_json:raw,expected_checkpoint_sha256:expected,confirmed:true};
 need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Private checkpoint restore exceeds local budget.');
 return {raw,payload};
}
export function inspectRestored(response,raw,expected,C){
 const original=inspectCheckpoint(raw,expected,C),v=resultEnvelope(response,C),x=v.inputs;
 need(v.checkpoint_sha256===expected&&equal(original.inputs,x),'Private original collection checkpoint changed.');
 const p=JSON.parse(response.plan_json),old=JSON.parse(x.plan_json);
 need(equal(p,old)&&p.plan_sha256===x.plan_sha256,'Restored frozen collection plan differs.');
 C.inspectPlan(p,{scope_label:p.scope_label,selection_note:p.selection_note,windows:p.windows});
 let report=null,receipt=null;
 if(x.report_sha256!==null){
  need(text(response.report_json,MAX_REPORT),'Missing restored exact collection inspection.');
  const r=JSON.parse(response.report_json);
  need(r.format==='openworkgraph.implementation-evidence-collection-report.v1'&&r.report_sha256===x.report_sha256&&
   r.execution_authorized===false&&r.external_sharing_authorized===false,'Restored report pin differs.');
  C.inspectReport(r,p,x.reads);report={value:r,raw:response.report_json};
 }else need(response.report_json===null,'Unexpected restored inspection.');
 if(x.selection!==null){
  need(report&&text(response.receipt_json,MAX_REPORT),'Missing restored exact selection receipt.');
  const s=JSON.parse(response.receipt_json);
  need(s.format==='openworkgraph.implementation-evidence-collection-result.v1'&&s.selection_sha256===x.selection.selection_sha256&&
   s.packet_sha256===x.selection.packet_sha256&&s.execution_authorized===false&&s.external_sharing_authorized===false,
   'Restored collection selection pin differs.');
  C.inspectSelection(s,response.packet_preview,p,report.value,x.selection.spec);
  receipt={value:s,raw:response.receipt_json,packet:response.packet_preview,spec:x.selection.spec};
 }else need(response.receipt_json===null&&response.packet_preview===null,'Unexpected restored selected packet.');
 return {checkpoint:v,plan:{value:p,raw:response.plan_json},reads:x.reads.map(r=>({...r})),report,receipt};
}
