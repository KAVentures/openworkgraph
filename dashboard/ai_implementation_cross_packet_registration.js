/* Atomic registration of explicitly selected original reviewed proposals.
 * No draft or assumption is promoted to an assessed or approved idea.
 */
const HEX=/^[a-f0-9]{64}$/,IDEA=/^idea_[a-f0-9]{16}$/,MAX_REQUEST=8*1024*1024;
const PREVIEW='openworkgraph.implementation-cross-packet-registration-preview.v1',
 RESULT='openworkgraph.implementation-cross-packet-registration-result.v1';
const FLAGS=['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
 'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified',
 'execution_authorized','deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'];
const TRUE=['atomic_registration_required','ordinary_exact_preview_replayed','all_selected_lineages_not_recorded',
 'unassessed_ideas_only','original_private_checkpoint_payloads_not_persisted','human_review_required'];
const FALSE=['planning_assumptions_transferred','assessment_transferred','approval_transferred',...FLAGS];
const enc=new TextEncoder(),bytes=x=>enc.encode(x).length;
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=x=>typeof x==='string'&&HEX.test(x);
const int=(x,min=0)=>Number.isSafeInteger(x)&&x>=min;
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
const by=(a,k)=>new Map(a.map(r=>[r[k],r]));
export function eligibleRegistration(b){
 if(!b?.inventory||!b.reconciliation||b.inventory.inventory_sha256!==b.reconciliation.inventory_sha256)return [];
 const mapped=by(b.reconciliation.candidate_rows,'candidate_id');
 return b.inventory.candidate_rows.filter(r=>{
  const m=mapped.get(r.candidate_id);
  return r.status==='distinct_structurally_reviewed'&&m?.mapping_status==='not_recorded'&&m.matching_saved_lineage_count===0&&
   m.packet_sha256===r.packet_sha256&&m.proposal_sha256===r.proposal_sha256;
 });
}
export function registrationRequest(b,keys){
 need(b&&hex(b.inventory?.inventory_sha256)&&hex(b.reconciliation?.reconciliation_sha256)&&Array.isArray(b.items)&&
  Array.isArray(keys)&&keys.length>=1&&keys.length<=16&&new Set(keys).size===keys.length,'Select distinct reviewed unrecorded candidates.');
 const eligible=by(eligibleRegistration(b),'candidate_id');
 const selected=keys.map(k=>{
  const x=eligible.get(k);need(x&&hex(x.ordinary_preview_sha256),'Selected candidate is not an exact unrecorded original review.');
  return {candidate_id:k,ordinary_preview_sha256:x.ordinary_preview_sha256};
 });
 const req={items:b.items.map(r=>({...r})),expected_inventory_sha256:b.inventory.inventory_sha256,
  expected_reconciliation_sha256:b.reconciliation.reconciliation_sha256,selected_candidates:selected,confirmed:true};
 need(bytes(JSON.stringify(req))<=MAX_REQUEST,'Exact registration request exceeds encoded local budget.');
 return req;
}
export function inspectPreview(v,b,keys,C){
 const req=registrationRequest(b,keys),eligible=by(eligibleRegistration(b),'candidate_id'),items=by(b.items,'candidate_id');
 need(exact(v,['format','registration_preview_sha256','inventory_sha256','reconciliation_sha256','selected_candidate_count','candidate_rows',
  'current_saved_idea_count','portfolio_capacity','remaining_capacity_after_create',...TRUE,...FALSE])&&v.format===PREVIEW&&hex(v.registration_preview_sha256)&&
  TRUE.every(k=>v[k]===true)&&FALSE.every(k=>v[k]===false)&&v.inventory_sha256===req.expected_inventory_sha256&&
  v.reconciliation_sha256===req.expected_reconciliation_sha256&&v.selected_candidate_count===keys.length&&
  int(v.current_saved_idea_count)&&int(v.portfolio_capacity,1)&&int(v.remaining_capacity_after_create)&&
  v.current_saved_idea_count+v.selected_candidate_count+v.remaining_capacity_after_create===v.portfolio_capacity&&
  Array.isArray(v.candidate_rows)&&v.candidate_rows.length===keys.length,'Unexpected exact atomic registration preview or authority.');
 for(const [i,row] of v.candidate_rows.entries()){
  const x=eligible.get(keys[i]),cp=C.parseReviewedCheckpoint(items.get(keys[i]).checkpoint_json);
  need(exact(row,['candidate_id','department_label','packet_sha256','proposal_sha256','structural_review_sha256','ordinary_preview_sha256',
   'human_entered_title','human_entered_description','state_on_create','assessment_on_create','planning_on_create','execution_authorized'])&&
   row.candidate_id===keys[i]&&row.department_label===x.department_label&&row.packet_sha256===x.packet_sha256&&row.proposal_sha256===x.proposal_sha256&&
   row.structural_review_sha256===x.structural_review_sha256&&row.ordinary_preview_sha256===x.ordinary_preview_sha256&&
   row.human_entered_title===cp.draft.title.trim()&&row.human_entered_description===cp.draft.description.trim()&&row.state_on_create==='idea'&&
   row.assessment_on_create===null&&row.planning_on_create===null&&row.execution_authorized===false,
   'Selected original ordinary candidate details differ.');
 }
 return v;
}
export function inspectResult(v,p){
 need(exact(v,['format','registration_result_sha256','inventory_sha256','reconciliation_sha256','registration_preview_sha256','created_count','created_rows',
  'all_created_unassessed','atomic_registration','portfolio_written','assessment_changed','planning_changed','approval_changed','execution_authorized',
  'external_model_invoked','external_sharing_authorized','original_private_checkpoint_payloads_persisted'])&&v.format===RESULT&&hex(v.registration_result_sha256)&&
  v.inventory_sha256===p.inventory_sha256&&v.reconciliation_sha256===p.reconciliation_sha256&&
  v.registration_preview_sha256===p.registration_preview_sha256&&v.created_count===p.selected_candidate_count&&
  v.all_created_unassessed===true&&v.atomic_registration===true&&v.portfolio_written===true&&
  ['assessment_changed','planning_changed','approval_changed','execution_authorized','external_model_invoked','external_sharing_authorized',
   'original_private_checkpoint_payloads_persisted'].every(k=>v[k]===false)&&Array.isArray(v.created_rows)&&v.created_rows.length===p.candidate_rows.length,
  'Unexpected atomic registration result; reconcile current saved portfolio before retrying.');
 const ids=new Set();
 for(const [i,row] of v.created_rows.entries()){
  const x=p.candidate_rows[i];
  need(exact(row,['candidate_id','idea_id','revision','state','packet_sha256','proposal_sha256','ordinary_preview_sha256','assessment','planning','execution_authorized'])&&
   row.candidate_id===x.candidate_id&&typeof row.idea_id==='string'&&IDEA.test(row.idea_id)&&!ids.has(row.idea_id)&&row.revision===1&&row.state==='idea'&&
   row.packet_sha256===x.packet_sha256&&row.proposal_sha256===x.proposal_sha256&&row.ordinary_preview_sha256===x.ordinary_preview_sha256&&
   row.assessment===null&&row.planning===null&&row.execution_authorized===false,'Unexpected registered idea or exact lineage.');
  ids.add(row.idea_id);
 }
 return v;
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';l.append(n);return l;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
export function mountCrossPacketRegistration(host,{core,getBasis,getBusy,post,lock,download,onSaved,onStale}){
 const root=el('details');root.id='owgCrossPacketRegistration';root.append(el('summary','Register selected reviewed opportunities as unassessed ideas'));
 const choicesHost=el('div'),selectionConsent=check(),prepare=button('Preview atomic registration of selected opportunities'),
  previewHost=el('div'),savePreview=button('Download exact atomic registration preview'),confirm=check(),commit=button('Create selected unassessed ideas atomically'),
  resultHost=el('div'),saveResult=button('Download atomic registration receipt'),msg=el('p','Reconcile exact current saved portfolio first.');
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 let snapshot='',choices=[],pinned=null,result=null,epoch=0,busy=false,disposed=false;
 const alive=()=>!disposed&&root.isConnected;
 const keys=()=>choices.filter(x=>x.control.checked).map(x=>x.key);
 function clearPreview(){epoch++;pinned=null;selectionConsent.checked=confirm.checked=false;previewHost.replaceChildren();}
 function renderChoices(b){
  choices=[];choicesHost.replaceChildren();
  if(!b)return;
  for(const r of eligibleRegistration(b)){
   const control=check();control.onchange=()=>{clearPreview();refresh();};
   choices.push({key:r.candidate_id,control});choicesHost.append(field('Select unrecorded candidate '+r.candidate_id+' — '+r.human_entered_title,control));
  }
  if(!choices.length)choicesHost.append(el('p','No distinct unrecorded candidate in this current snapshot.'));
 }
 function refresh(){
  if(!alive())return;
  const b=getBasis(),key=b?b.inventory.inventory_sha256+':'+b.reconciliation.reconciliation_sha256:'';
  if(snapshot!==key){snapshot=key;clearPreview();renderChoices(b);}
  const ok=!busy&&!getBusy();
  for(const x of choices)x.control.disabled=!ok||!b;
  selectionConsent.disabled=!ok||!b||!keys().length;prepare.disabled=selectionConsent.disabled||!selectionConsent.checked;
  confirm.disabled=!ok||!pinned;commit.disabled=confirm.disabled||!confirm.checked;savePreview.disabled=!ok||!pinned;
  saveResult.disabled=!ok||!result;
 }
 selectionConsent.onchange=confirm.onchange=refresh;
 prepare.onclick=async()=>{
  if(prepare.disabled)return;
  const b=getBasis(),selected=keys(),ticket=++epoch;
  let req;try{req=registrationRequest(b,selected);}catch(e){msg.textContent=e.message;return;}
  pinned=null;confirm.checked=false;previewHost.replaceChildren();busy=true;lock(true);refresh();
  try{
   const v=inspectPreview(await post('/v1/ai-opportunity-handoff/cross-packet-registration-preview',req),b,selected,core);
   if(!alive()||epoch!==ticket||!selectionConsent.checked)return;
   pinned={request:req,preview:v};previewHost.replaceChildren(el('p',v.selected_candidate_count+' original reviewed opportunities selected; '+v.remaining_capacity_after_create+
    ' remaining capacity after creation. All will be unassessed and unapproved.'),
    el('p','Exact preview SHA-256: '+v.registration_preview_sha256));
   for(const row of v.candidate_rows){
    const box=el('section');box.append(el('h4',row.candidate_id+' · '+row.human_entered_title),el('p',row.human_entered_description||'No entered details.'),
     el('p','Original review: '+row.ordinary_preview_sha256));previewHost.append(box);
   }
   msg.textContent='Review every exact selected ordinary draft before confirming. No saved record has changed.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Registration preview refused.';}
  finally{busy=false;selectionConsent.checked=false;lock(false);refresh();}
 };
 savePreview.onclick=()=>{if(!savePreview.disabled)download('owg-cross-packet-registration-preview.json','application/json',JSON.stringify(pinned.preview,null,2));};
 commit.onclick=async()=>{
  if(commit.disabled)return;const x=pinned,ticket=epoch;confirm.checked=false;busy=true;lock(true);refresh();
  try{
   const req={...x.request,expected_registration_preview_sha256:x.preview.registration_preview_sha256,confirm_create_unassessed_ideas:true};
   need(bytes(JSON.stringify(req))<=MAX_REQUEST,'Exact registration confirmation exceeds encoded local budget.');
   const v=inspectResult(await post('/v1/ai-opportunity-handoff/cross-packet-registration-confirm',req),x.preview);
   if(!alive()||epoch!==ticket)return;
   result=v;resultHost.replaceChildren(el('p',v.created_count+' new unassessed ideas registered atomically.'));
   for(const row of v.created_rows)resultHost.append(el('p',row.candidate_id+' · '+row.idea_id+' · revision '+row.revision+' · '+row.state));
   clearPreview();
   try{await onSaved(v);msg.textContent='Selected ideas saved atomically. Reconcile current portfolio before further decisions.';}
   catch(e){msg.textContent='Registration committed; refresh the portfolio to inspect saved ideas. '+(e.message||'');}
  }catch(e){
   if(alive()&&epoch===ticket){clearPreview();onStale?.();msg.textContent=(e.message||'Registration was not confirmed.')+' Reconcile current saved ideas before retrying.';}
  }finally{busy=false;lock(false);refresh();}
 };
 root.append(el('p','Each selected candidate must still be absent from the current saved portfolio and exactly match its original ordinary reviewed checkpoint. Existing ideas, ambiguous lineage and exact duplicates cannot be selected. The entire selected set is saved in one local transaction, or none is saved. No assumption, budget, assessment, approval or skill deployment transfers.'),
  choicesHost,field('I explicitly reviewed these exact original opportunity drafts.',selectionConsent),prepare,previewHost,savePreview,
  field('I inspected and confirm atomic creation of only these selected unassessed ideas.',confirm),commit,resultHost,saveResult,msg);
 host.append(root);refresh();return {refresh,invalidate(){snapshot='';clearPreview();result=null;resultHost.replaceChildren();renderChoices(null);},clear(){disposed=true;epoch++;pinned=result=null;root.replaceChildren();}};
}
