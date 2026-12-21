/* Prepare one exact authoring handoff and review returned v1 proposals using
 * the existing local preview route. No new endpoint, writes or model call.
 */
import * as R from './implementation_delivery_joint_revision.js';
import * as D from './implementation_delivery_revision_diff.js';
import {mountRevisionDiff} from './implementation_delivery_ui_revision_diff.js';
import {requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,fileInput,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
function minute(v){
 need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(v),'Exact UTC minute required.');
 const ms=Date.parse(v+'Z');need(Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,16)===v,'Invalid declared UTC minute.');
 return ms/60000;
}
function options(n,items){
 const old=n.value;n.replaceChildren();
 for(const [k,v] of items){const o=node('option',v);o.value=k;n.append(o);}
 if(items.some(([k])=>k===old))n.value=old;
}
export function mountJointRevision(host,{getState,post,download,onSelect}){
 const root=section('owgJointProposalRevision','Revise the original proposal with retained operational evidence',
  'Prepare the exact original evidence and structurally reviewed proposal with selected minimized operational findings. Link targets explicitly; a matching digest does not establish that the original proposal produced those outcomes.');
 let disposed=false,busy=false,revision=0,packet=null,basis=null,context=null,contextPin=null,info=null,handoff=null,delta=null,returnedRaw=null,disposition=null,diffPanel=null;
 const chosen=new Map();
 const msg=status('Prepare the original evidence packet and structurally review the original proposal first.'),
  targetHost=node('div'),selectionHost=node('div'),resultHost=node('div'),deltaHost=node('div'),
  pick=select([['','Select exact associated target']]),associationPin=input('','Independent target association review SHA-256',64),
  rowConsent=check(),add=button('Retain reviewed proposal-to-target association'),
  removePick=select([['','Select association to remove']]),remove=button('Remove selected proposal-to-target association'),
  reviewer=input('','Opaque association reviewer label',96),reviewPin=input('','Independent revision handoff review SHA-256',64),
  at=node('input'),confirm=check(),make=button('Freeze original proposal revision handoff'),save=button('Download single-file operational revision handoff'),
  returned=fileInput('.json,application/json'),reviewConsent=check(),review=button('Structurally review returned revision against original evidence'),
  saveReview=button('Download structural revision comparison'),useConsent=check(),use=button('Use returned revision for ordinary proposal review');
 at.type='datetime-local';at.step='60';
 const alive=()=>!disposed&&root.isConnected;
 const current=()=>getState();
 const valid=()=>alive()&&current().packet===packet&&current().reviewed===basis&&!current().busy;
 function invalidateDelta(){delta=null;returnedRaw=null;disposition=null;diffPanel?.clear();diffPanel=null;reviewConsent.checked=useConsent.checked=false;deltaHost.replaceChildren();}
 function invalidateHandoff(){revision++;handoff=null;confirm.checked=false;resultHost.replaceChildren();invalidateDelta();}
 function resetContext(){context=null;contextPin=null;info=null;chosen.clear();invalidateHandoff();returned.value='';draw();}
 const original=pinnedFile('Original independently pinned minimized joint operational context',{
  verify:async(v,h)=>{
   need(valid()&&packet&&basis&&packet.packet_sha256===basis.packetPin,'Prepare and review the exact original evidence first.');
   const rev=revision;await R.inspectJointRevisionContext(v,h);need(valid()&&revision===rev,'Original proposal or selected context changed.');
  },
  onLoad:async(v,h)=>{
   const rev=revision,i=await R.inspectJointRevisionContext(v,h);
   need(valid()&&revision===rev,'Original proposal changed.');
   context=v;contextPin=h;info=i;chosen.clear();invalidateHandoff();returned.value='';
   at.value=new Date(i.declared_review_minute*60000).toISOString().slice(0,16);draw();refresh();
   msg.textContent='Original joint document digest and minimized selected summaries checked. Original private checkpoint replay is separate.';
  },
  onInvalidate:()=>{resetContext();refresh();}
 });
 function draw(){
  targetHost.replaceChildren();selectionHost.replaceChildren();
  options(pick,[['','Select exact associated target'],...(info?.rows??[]).map(r=>[r.request_sha256,r.project_id+' / '+r.skill_name+' / '+r.target_id])]);
  options(removePick,[['','Select association to remove'],...[...chosen.values()].map(x=>[x.request_sha256,x.request_sha256])]);
  if(info){
   targetHost.append(node('p',info.selected_target_count+' exact selected targets in the imported joint context. Declared review '+utcLabel(info.declared_review_minute)+'.'),
    table(['Target','Exact skill digest','Reported runtime state'],info.rows.map(r=>[r.project_id+' / '+r.skill_name+' / '+r.target_id,r.desired_skill_sha256,r.runtime_state.replaceAll('_',' ')])));
   selectionHost.append(table(['Explicitly associated target','Association review SHA-256'],[...chosen.values()].map(x=>[
    info.rows.find(r=>r.request_sha256===x.request_sha256).target_id,x.association_review_sha256])));
  }
 }
 function refresh(){
  if(!alive())return;
  const s=current();
  if(packet!==s.packet||basis!==s.reviewed){
   packet=s.packet;basis=s.reviewed;original.clear();
   msg.textContent='Original proposal or evidence changed. Load the independently pinned joint context again after exact structural review.';
  }
  const ready=valid()&&!busy&&!!packet&&!!basis&&packet.packet_sha256===basis.packetPin;
  add.disabled=!ready||!context||!pick.value||chosen.has(pick.value)||chosen.size>=R.MAX_TARGETS||!hex(associationPin.value.trim())||!rowConsent.checked;
  remove.disabled=!ready||!chosen.has(removePick.value);
  make.disabled=!ready||!context||!chosen.size||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!at.value||!confirm.checked;
  save.disabled=!ready||!handoff;returned.disabled=!ready||!handoff;
  review.disabled=!ready||!handoff||!returned.files?.[0]||!reviewConsent.checked;
  saveReview.disabled=!ready||!delta;
  use.disabled=!ready||!delta||!returnedRaw||!disposition?.reviewed_for_ordinary_review_only||!useConsent.checked||typeof onSelect!=='function';
  diffPanel?.refresh();
 }
 pick.onchange=associationPin.oninput=()=>{rowConsent.checked=false;refresh();};
 rowConsent.onchange=removePick.onchange=confirm.onchange=reviewConsent.onchange=useConsent.onchange=refresh;
 reviewer.oninput=reviewPin.oninput=at.oninput=()=>{invalidateHandoff();refresh();};
 add.onclick=()=>{
  if(add.disabled)return;
  chosen.set(pick.value,{request_sha256:pick.value,association_review_sha256:associationPin.value.trim()});
  rowConsent.checked=false;invalidateHandoff();draw();refresh();
 };
 remove.onclick=()=>{if(!remove.disabled){chosen.delete(removePick.value);invalidateHandoff();draw();refresh();}};
 function declaration(){
  return {reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),
   declared_review_minute:minute(at.value),target_associations:[...chosen.values()]};
 }
 make.onclick=async()=>{
  if(make.disabled)return;
  const b=basis,p=packet,c=context,h=contextPin,t=revision;busy=true;handoff=null;resultHost.replaceChildren();invalidateDelta();refresh();
  try{
   const v=await R.makeJointRevisionHandoff(b,p,c,h,declaration(),true);
   if(!valid()||revision!==t||!confirm.checked)return;
   handoff=v;resultHost.replaceChildren(node('p','Exact handoff SHA-256: '+v.handoff_sha256+'. Retain independently.'),
    node('p',v.operational_context.associated_target_count+' associated targets; '+v.operational_context.omitted_joint_target_count+' joint-context targets omitted. Original evidence and proposal bytes preserved.'));
   msg.textContent='Revision handoff prepared locally. Inspect before authorized sharing; no source or external AI was contacted.';
  }catch(_){if(valid()&&revision===t)msg.textContent='Revision handoff refused. Check original reviewed proposal pin, packet, joint context, association and byte budget.';}
  finally{busy=false;confirm.checked=false;refresh();}
 };
 save.onclick=()=>{if(!save.disabled&&valid())downloadJson(download,'owg-ai-implementation-operational-revision-handoff.json',handoff);};
 returned.onchange=()=>{revision++;invalidateDelta();refresh();};
 review.onclick=async()=>{
  if(review.disabled)return;
  const b=basis,p=packet,c=context,h=contextPin,original=handoff,f=returned.files[0],t=revision;
  busy=true;delta=null;returnedRaw=null;disposition=null;diffPanel?.clear();diffPanel=null;deltaHost.replaceChildren();refresh();
  try{
   need(f.size>0&&f.size<=1024*1024,'Choose bounded proposal JSON.');
   const raw=await f.text(),candidate=await R.inspectRevisionCandidate(raw,b,p);
   need(valid()&&revision===t&&reviewConsent.checked,'Returned proposal selection changed.');
   // Existing endpoint recomputes exact original evidence and validates
   // event membership. A preview never creates an idea or executes work.
   const response=await post('/v1/ai-opportunity-handoff/preview',{
    sources:b.draft.sources.slice(),proposal:raw,title:'Returned operational revision',description:'Returned operational revision for structural review only'});
   const v=await R.makeJointRevisionDelta(b,p,c,h,original,original.handoff_sha256,raw,response,true);
   const diffArgs=[b,p,c,h,original,original.handoff_sha256,raw,response,v,v.revision_review_sha256];
   const diff=await D.makeDetailedRevisionDiff(...diffArgs,true);
   if(!valid()||revision!==t||!reviewConsent.checked||returned.files[0]!==f)return;
   delta=v;returnedRaw=raw;
   deltaHost.replaceChildren(node('p','Structural revision review SHA-256: '+v.revision_review_sha256+'. No semantic or policy verification.'),
    table(['Exact textual comparison','Count'],[['Changed proposal fields',v.changed_fields.length],['Removed unresolved questions',v.removed_question_count],
     ['Removed approval requirements',v.removed_approval_requirement_count],['Added questions',v.added_question_count],['Added approvals',v.added_approval_requirement_count]]),
    node('p','Changed fields: '+v.changed_fields.join(', ')),
    ...v.removed_questions.map(x=>node('p','Removed question: '+x)),
    ...v.removed_approval_requirements.map(x=>node('p','Removed approval requirement: '+x)),
    node('p','Explicitly review every removed question or approval requirement before using the candidate. A textual difference is not a semantic review.'));
   diffPanel=mountRevisionDiff(deltaHost,{args:diffArgs,diff,download,isCurrent:()=>valid()&&delta===v,
    onDisposition:decision=>{disposition=decision;useConsent.checked=false;refresh();}});
   msg.textContent='Existing local structural review passed. Review exact changed areas and removed occurrences before selecting the candidate.';
  }catch(_){if(valid()&&revision===t)msg.textContent='Returned proposal refused. Check original evidence packet, citations, changed substantive fields and review scope.';}
  finally{busy=false;reviewConsent.checked=false;refresh();}
 };
 saveReview.onclick=()=>{if(!saveReview.disabled&&valid())downloadJson(download,'owg-operational-revision-structural-review.json',delta);};
 use.onclick=()=>{
  if(use.disabled||!valid())return;
  const raw=returnedRaw;
  try{onSelect(raw);}catch(_){msg.textContent='Returned proposal could not be selected. Retain the original revision file and import manually.';}
 };
 root.append(original.host,targetHost,field('Exact associated target',pick),field('Independent target association review SHA-256',associationPin),
  field('I explicitly reviewed this proposal-to-target association; attribution is not independently verified.',rowConsent),add,selectionHost,
  field('Selected association to remove',removePick),remove,field('Opaque association reviewer label',reviewer),
  field('Independent revision handoff review SHA-256',reviewPin),field('Declared association UTC minute',at),
  field('I explicitly prepare the original proposal and selected context for revision; sharing and execution remain separate.',confirm),make,msg,resultHost,save,
  field('Returned complete revision proposal JSON',returned),field('I explicitly request structural review using the original selected evidence.',reviewConsent),review,deltaHost,saveReview,
  field('I retained the revision review and explicitly select this candidate for ordinary proposal review; no approval is transferred.',useConsent),use);
 host.append(root);refresh();return {refresh,clear(){disposed=true;revision++;context=null;handoff=null;delta=null;chosen.clear();root.replaceChildren();}};
}
