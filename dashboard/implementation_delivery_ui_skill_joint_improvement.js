/* Local exact private checkpoint intake and minimized combined export. */
import * as J from './implementation_delivery_skill_joint_improvement.js';
import * as S from './implementation_delivery_skill_run_source.js';
import {requireValue as need} from './implementation_delivery_study.js';
import {node,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=v=>String(v??'Unknown').replaceAll('_',' ');
function minute(v){
 need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(v),'Exact UTC minute required.');
 const ms=Date.parse(v+'Z');need(Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,16)===v,'Invalid declared UTC minute.');
 return ms/60000;
}
function key(r,side){return r.request_sha256+'|'+side;}
export function mountJointImprovement(host,{basis,comparison,runtime,download,isCurrent=()=>true}){
 const group=box('Join selected runtime findings with exact source evidence'),
  msg=status('Select explicit dispositions for both windows of every selected target. Keep private checkpoints local.'),
  inventory=node('div'),resultHost=node('div'),controls=new Map(),retained=new Map(),
  retainConsent=check(),retain=button('Retain original private source checkpoint'),
  removePick=select([['','Select private checkpoint to remove']]),removeConsent=check(),remove=button('Remove selected private source checkpoint'),
  reviewer=input('','Opaque joint improvement reviewer label',96),reviewPin=input('','Independent joint review SHA-256',64),
  at=node('input'),confirm=check(),make=button('Freeze minimized joint improvement context'),
  save=button('Download joint runtime and source improvement context');
 at.type='datetime-local';at.step='60';at.value=new Date(runtime.declared_review_minute*60000).toISOString().slice(0,16);
 let revision=0,busy=false,result=null,incoming=null,incomingBinding=null;
 const valid=()=>group.isConnected&&isCurrent();
 function clearResult(){revision++;result=null;confirm.checked=false;resultHost.replaceChildren();}
 function edit(){clearResult();sync();}
 function options(n,items){
  const old=n.value;n.replaceChildren();
  for(const [k,v] of items){const o=node('option',v);o.value=k;n.append(o);}
  if(items.some(([k])=>k===old))n.value=old;
 }
 function sync(){
  const ready=valid()&&!busy;
  retain.disabled=!ready||!incoming||!incomingBinding||!retainConsent.checked||retained.has(incomingBinding.checkpoint_sha256)||
   [...retained.values()].some(x=>key(x.binding,x.binding.side)===key(incomingBinding,incomingBinding.side));
  remove.disabled=!ready||!removeConsent.checked||!retained.has(removePick.value);
  for(const c of controls.values()){
   c.mode.disabled=!ready||!c.available;
   c.checkpoint.disabled=!ready||c.mode.value!=='include';
   c.focus.disabled=c.checkpoint.disabled;
   c.reason.disabled=!ready||c.mode.value==='include';
  }
  make.disabled=!ready||!confirm.checked||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!at.value||
   [...controls.values()].some(c=>c.mode.value==='include'?(!retained.has(c.checkpoint.value)||!c.focus.value):!c.reason.value);
  save.disabled=!ready||!result;
 }
 const file=pinnedFile('Original private selected source review checkpoint',{
  verify:async(v,h)=>{
   need(valid(),'Selected comparison changed.');
   const rev=revision;await J.inspectCheckpointForComparison(basis, runtime,v,h);
   need(valid()&&rev===revision,'Selected comparison or draft changed.');
  },
  onLoad:async(v,h)=>{
   const rev=revision,binding=await J.inspectCheckpointForComparison(basis,runtime,v,h);
   need(valid()&&rev===revision,'Selected comparison changed.');
   incoming=v;incomingBinding=binding;retainConsent.checked=false;sync();
  },
  onInvalidate:()=>{incoming=null;incomingBinding=null;retainConsent.checked=false;sync();}
 });
 function drawInventory(){
  options(removePick,[['','Select private checkpoint to remove'],...[...retained.entries()].map(([h,x])=>[h,x.binding.side+' / '+x.binding.request_sha256])]);
  inventory.replaceChildren(table(['Window','Exact target request','Selected cases','Retained case evidence','Private checkpoint digest'],
   [...retained.values()].map(x=>[x.binding.side,x.binding.request_sha256,x.checkpoint.selected_case_count,
    x.checkpoint.retained_case_evidence_count,x.binding.checkpoint_sha256])));
  for(const [k,c] of controls){
   options(c.checkpoint,[['','Select exact private checkpoint'],...[...retained.values()].filter(x=>key(x.binding,x.binding.side)===k)
    .map(x=>[x.binding.checkpoint_sha256,x.binding.checkpoint_sha256])]);
   if(c.mode.value==='include'&&!c.checkpoint.value){c.mode.value='missing';c.reason.value='original_checkpoint_unavailable';}
  }
  sync();
 }
 retain.onclick=()=>{
  if(retain.disabled)return;
  retained.set(incomingBinding.checkpoint_sha256,{checkpoint:incoming,binding:incomingBinding});
  file.clear();edit();drawInventory();
 };
 remove.onclick=()=>{
  if(remove.disabled)return;
  retained.delete(removePick.value);removeConsent.checked=false;edit();drawInventory();
 };
 retainConsent.onchange=removeConsent.onchange=removePick.onchange=confirm.onchange=sync;
 reviewer.oninput=reviewPin.oninput=at.oninput=edit;
 const rows=node('div');
 for(const r of runtime.rows)for(const side of J.SIDES){
  const available=r[side]!==null,
   mode=select([['missing','No source review included'],['include','Include exact source checkpoint']],'missing'),
   checkpoint=select([['','Select exact private checkpoint']]),
   focus=select(S.IMPROVEMENT_FOCUS.map(k=>[k,words(k)])),
   reason=select([['','Select explicit missing reason'],...J.MISSING_REASONS.map(k=>[k,words(k)])]),
   row=box(r.project_id+' / '+r.skill_name+' / '+r.target_id+' · '+side+' window');
  if(!available)reason.value='source_association_unresolved';
  const c={r,side,available,mode,checkpoint,focus,reason};controls.set(key(r,side),c);
  mode.onchange=checkpoint.onchange=focus.onchange=reason.onchange=edit;
  row.append(node('p',available?r[side].retained_run_count+' retained run reports; expected-spec reports '+r[side].expected_spec_run_count+'.':
   'No retained runtime snapshot for this target/window. Source review cannot be linked.'),
   field('Source review disposition',mode),field('Selected exact private source checkpoint',checkpoint),
   field('Reviewed source investigation focus',focus),field('Explicit reason no source review is included',reason));
  rows.append(row);
 }
 function declaration(){
  return {reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),declared_review_minute:minute(at.value),
   source_dispositions:[...controls.values()].map(c=>({
    request_sha256:c.r.request_sha256,side:c.side,
    checkpoint_sha256:c.mode.value==='include'?c.checkpoint.value:null,
    missing_reason:c.mode.value==='include'?null:c.reason.value,
    source_focus:c.mode.value==='include'?c.focus.value:null
   }))};
 }
 function originals(){
  return [...retained.values()].map(x=>({checkpoint:x.checkpoint,checkpoint_sha256:x.binding.checkpoint_sha256}));
 }
 make.onclick=async()=>{
  if(make.disabled)return;
  const rev=revision;busy=true;result=null;resultHost.replaceChildren();sync();
  try{
   const v=await J.makeJointImprovement(basis,comparison,comparison.comparison_sha256,runtime,runtime.feedback_sha256,originals(),declaration(),true);
   if(!valid()||rev!==revision||!confirm.checked)return;
   result=v;resultHost.replaceChildren(node('p','Joint context SHA-256: '+v.joint_sha256+'. Retain independently.'),
    table(['Source review state','Selected target/windows'],Object.entries(v.source_window_state_counts).map(([k,n])=>[words(k),n])),
    table(['Selected target','Window','Selected cases','Reported source transitions','Shared source references'],
     v.rows.flatMap(r=>r.windows.map(w=>[r.target_id,w.side,w.source?.selected_source_summary.selected_case_count??'Unknown',
      w.source?.selected_source_summary.reported_transition_count??'Unknown',w.shared_source_record_count??'Unknown']))),
    node('p','No pooled source rate or source transition-rate difference is calculated. Selected cohorts do not establish population improvement.'));
   msg.textContent='Minimized joint runtime and source context prepared. Inspect locally before authorized sharing.';
  }catch(_){if(valid()&&rev===revision)msg.textContent='Joint context refused. Check exact target/window bindings, review time, missing dispositions and remove unused checkpoints.';}
  finally{busy=false;confirm.checked=false;sync();}
 };
 save.onclick=()=>{if(!save.disabled&&valid())downloadJson(download,'owg-company-joint-improvement-context.json',result);};
 const restore=pinnedFile('Revalidate exact minimized joint improvement context',{
  verify:async(v,h)=>{need(valid(),'Selected improvement basis changed.');const rev=revision;
   await J.verifyJointImprovement(v,h,basis,comparison,comparison.comparison_sha256,runtime,runtime.feedback_sha256,originals());
   need(valid()&&rev===revision,'Joint source selection changed.');},
  onLoad:v=>{if(valid())msg.textContent='Original joint improvement context matches: '+v.joint_sha256;},
  onInvalidate:()=>{}
 });
 group.append(node('p','Earlier and later source reviews remain separate. Use the private source checkpoint exported by the selected source review panel. No private source bytes are included in the final export.'),
  file.host,field('I explicitly retain this original private checkpoint in this local draft.',retainConsent),retain,inventory,
  field('Selected private checkpoint to remove',removePick),field('I retained any needed original and explicitly remove this draft checkpoint.',removeConsent),remove,rows,
  field('Opaque joint improvement reviewer label',reviewer),field('Independent joint review SHA-256',reviewPin),field('Declared joint review UTC minute',at),
  field('I explicitly prepare the minimized joint context; no approval or execution is implied.',confirm),make,msg,resultHost,save,restore.host);
 host.append(group);drawInventory();
 return {refresh:sync,clear(){revision++;retained.clear();result=null;group.remove();}};
}
