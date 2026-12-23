/* Current saved opportunity continuation. The existing idea and native
 * shadow editor remain separate; this is only an explicit navigation and
 * exact original-input transfer, never an association or approval write.
 */
const HEX=/^[a-f0-9]{64}$/,MAX_REQUEST=8*1024*1024,MAX_RECEIPT=4*1024*1024,enc=new TextEncoder();
const FORMAT='openworkgraph.implementation-cross-packet-continuation.v1';
const RESPONSE='openworkgraph.implementation-cross-packet-continuation-response.v1';
const FLAGS=['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
 'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified',
 'execution_authorized','deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'];
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=x=>typeof x==='string'&&HEX.test(x);
const by=(a,k)=>new Map(a.map(r=>[r[k],r]));
export function candidates(b){
 if(!b||b.inventory.inventory_sha256!==b.reconciliation.inventory_sha256)return [];
 const mapped=by(b.reconciliation.candidate_rows,'candidate_id');
 return b.inventory.candidate_rows.filter(r=>r.status==='distinct_structurally_reviewed'&&mapped.get(r.candidate_id)?.mapping_status==='matched')
  .map(row=>({row,mapping:mapped.get(row.candidate_id)}));
}
export function candidateFor(b,key,purpose){
 const x=candidates(b).find(r=>r.row.candidate_id===key);
 need(x&&['open_saved_idea','prepare_shadow_draft'].includes(purpose),'Select a current exact matched saved opportunity.');
 const s=x.mapping.saved_idea;
 need(s&&/^idea_[a-f0-9]{16}$/.test(s.idea_id)&&Number.isSafeInteger(s.revision)&&s.revision>=1&&
  ['idea','assessing','approved','rejected','on_hold','implemented'].includes(s.state),'Unexpected saved idea identity.');
 if(purpose==='prepare_shadow_draft')need(s.saved_preview_matches_retained_checkpoint===true&&s.state!=='rejected',
  'Shadow transfer requires an exact saved ordinary preview and a non-rejected idea.');
 return x;
}
export function continuationRequest(b,key,purpose){
 candidateFor(b,key,purpose);
 const v={items:b.items.map(x=>({...x})),expected_inventory_sha256:b.inventory.inventory_sha256,
  expected_reconciliation_sha256:b.reconciliation.reconciliation_sha256,candidate_id:key,purpose,confirmed:true};
 need(hex(v.expected_inventory_sha256)&&hex(v.expected_reconciliation_sha256)&&enc.encode(JSON.stringify(v)).length<=MAX_REQUEST,
  'Exact continuation request exceeds local budget or lacks lineage pins.');
 return v;
}
export function inspectContinuation(r,b,key,purpose,core){
 const {row,mapping}=candidateFor(b,key,purpose),saved=mapping.saved_idea;
 need(r?.format===RESPONSE&&hex(r.continuation_sha256)&&typeof r.receipt_json==='string'&&
  enc.encode(r.receipt_json).length<=MAX_RECEIPT&&r.portfolio_written===false&&r.execution_authorized===false&&
  r.external_model_invoked===false&&r.external_sharing_authorized===false,'Unexpected local continuation response.');
 const v=JSON.parse(r.receipt_json),shadow=purpose==='prepare_shadow_draft';
 need(v?.format===FORMAT&&v.continuation_sha256===r.continuation_sha256&&v.inventory_sha256===b.inventory.inventory_sha256&&
  v.reconciliation_sha256===b.reconciliation.reconciliation_sha256&&v.portfolio_lineage_snapshot_sha256===b.reconciliation.portfolio_lineage_snapshot_sha256&&
  v.purpose===purpose&&v.candidate_id===key&&v.packet_sha256===row.packet_sha256&&v.proposal_sha256===row.proposal_sha256&&
  v.structural_review_sha256===row.structural_review_sha256&&v.ordinary_preview_sha256===row.ordinary_preview_sha256&&
  v.saved_idea_id===saved.idea_id&&v.saved_idea_revision===saved.revision&&v.saved_idea_state===saved.state&&
  v.saved_preview_matches_retained_checkpoint===saved.saved_preview_matches_retained_checkpoint&&v.saved_assessment_exists===saved.has_assessment&&
  v.original_shadow_inputs_returned===shadow&&v.shadow_draft_human_review_required===shadow&&
  v.saved_idea_reference_is_navigation_context_only===true&&v.shadow_package_bound_to_saved_idea===false&&
  v.shadow_draft_written===false&&v.ordinary_editor_written===false&&v.saved_assessment_transferred===false&&
  v.saved_planning_transferred===false&&v.saved_approval_transferred===false&&v.new_idea_created===false&&
  v.current_snapshot_not_future_state===true&&v.human_review_required===true&&FLAGS.every(k=>v[k]===false),
  'Exact current saved continuation lineage or authority differs.');
 if(!shadow){
  need(v.shadow_selection===null&&r.checkpoint_json===null&&r.packet_preview===null,'Navigation must not return original private evidence.');
  return {receipt:v,raw:r.receipt_json,ideaId:saved.idea_id,transfer:null};
 }
 need(v.shadow_selection?.format==='openworkgraph.implementation-cross-packet-selection.v1'&&hex(v.shadow_selection.selection_sha256)&&
  FLAGS.every(k=>v.shadow_selection[k]===false)&&v.shadow_selection.human_review_required===true&&typeof r.checkpoint_json==='string',
  'Missing exact original selected shadow inputs or unexpected selection authority.');
 const x=core.inspectSelection({value:v.shadow_selection,checkpointRaw:r.checkpoint_json,packet:r.packet_preview},b.inventory,b.items,key);
 need(x.checkpoint.packet_sha256===row.packet_sha256&&x.checkpoint.draft.preview_sha256===row.ordinary_preview_sha256,
  'Original shadow inputs differ from the retained candidate.');
 const transfer={sources:x.checkpoint.sources.slice(),proposal:x.checkpoint.draft.proposal};
 // Existing native skill editor also enforces its own transfer byte limit.
 need(transfer.sources.reduce((n,t)=>n+enc.encode(t).length,enc.encode(transfer.proposal).length)<=MAX_REQUEST,'Original shadow input exceeds native editor budget.');
 return {receipt:v,raw:r.receipt_json,ideaId:saved.idea_id,transfer};
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';l.append(n);return l;};
const option=(key,label)=>{const n=el('option',label);n.value=key;return n;};
export function mountCrossPacketContinuation(host,{core,getBasis,getBusy,post,lock,download,onOpenSaved,onStageSaved,onStale}){
 const root=el('details');root.id='owgCrossPacketContinuation';root.append(el('summary','Continue an existing saved opportunity'));
 const choose=el('select'),openConsent=el('input'),stageConsent=el('input'),open=button('Open exact matched saved opportunity'),
  stage=button('Transfer exact matched proposal to new shadow skill draft'),save=button('Download last continuation check'),
  current=el('div'),msg=el('p','Reconcile the current saved portfolio before continuing a matched opportunity.');
 choose.setAttribute('aria-label','Matched saved opportunity to continue');
 openConsent.type=stageConsent.type='checkbox';msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 // Null distinguishes initial render from an empty reconciliation basis.
 let snapshot=null,receipt=null,epoch=0,busy=false,disposed=false;
 const alive=()=>!disposed&&root.isConnected;
 const keyOf=b=>b?b.inventory.inventory_sha256+':'+b.reconciliation.reconciliation_sha256:'';
 function reset(){epoch++;receipt=null;openConsent.checked=stageConsent.checked=false;current.replaceChildren();}
 function refresh(){
  if(!alive())return;
  const b=getBasis(),k=keyOf(b);
  if(snapshot!==k){snapshot=k;reset();choose.replaceChildren(option('','Select a matched saved opportunity'));
   for(const x of candidates(b))choose.append(option(x.row.candidate_id,x.row.candidate_id+' · '+x.mapping.saved_idea.idea_id+' · revision '+x.mapping.saved_idea.revision));
  }
  const enabled=!!b&&!busy&&!getBusy(),x=candidates(b).find(r=>r.row.candidate_id===choose.value);
  const canOpen=enabled&&!!x&&typeof onOpenSaved==='function',
   canStage=enabled&&!!x&&x.mapping.saved_idea.saved_preview_matches_retained_checkpoint===true&&
    x.mapping.saved_idea.state!=='rejected'&&typeof onStageSaved==='function';
  choose.disabled=!enabled;openConsent.disabled=!canOpen;stageConsent.disabled=!canStage;
  open.disabled=!canOpen||!openConsent.checked;stage.disabled=!canStage||!stageConsent.checked;
  save.disabled=busy||getBusy()||!receipt;
 }
 choose.onchange=()=>{reset();refresh();const x=candidates(getBasis()).find(r=>r.row.candidate_id===choose.value);
  if(x){const s=x.mapping.saved_idea;current.replaceChildren(el('p',s.idea_id+' · revision '+s.revision+' · '+s.state),
   el('p',s.saved_preview_matches_retained_checkpoint?'Saved preview matches the exact retained original.':'Saved preview differs; inspect existing idea before any further design.'));
   if(s.state==='rejected')current.append(el('p','Rejected idea may be inspected but cannot be transferred into a new shadow draft here.'));
  }
 };
 openConsent.onchange=stageConsent.onchange=refresh;
 async function proceed(purpose){
  if((purpose==='open_saved_idea'?open:stage).disabled)return;
  const b=getBasis(),key=choose.value,req=continuationRequest(b,key,purpose),ticket=++epoch;
  receipt=null;openConsent.checked=stageConsent.checked=false;busy=true;lock(true);refresh();
  try{
   const v=inspectContinuation(await post('/v1/ai-opportunity-handoff/cross-packet-continue',req),b,key,purpose,core);
   if(!alive()||epoch!==ticket||keyOf(getBasis())!==keyOf(b)||choose.value!==key)return;
   receipt=v;current.replaceChildren(el('p',v.ideaId+' · checked revision '+v.receipt.saved_idea_revision+' · '+v.receipt.saved_idea_state),
    el('p','Continuation SHA-256: '+v.receipt.continuation_sha256));
   try{
    if(purpose==='open_saved_idea'){
     await onOpenSaved(v.ideaId);
     msg.textContent='Opened existing saved opportunity. No new idea or planning record was created.';
    }else{
     await onStageSaved(v.transfer);
     msg.textContent='Exact original evidence and proposal transferred into the existing shadow skill editor. Complete a new human review. Saved idea reference is navigation context only; no package association, approval or deployment transfers.';
    }
   }catch(e){if(alive())msg.textContent='Exact saved lineage checked, but the selected local navigation or editor transfer did not complete: '+(e.message||'unknown local error');}
  }catch(e){if(alive()&&epoch===ticket){receipt=null;onStale?.();msg.textContent=(e.message||'Continuation refused.')+' Reconcile the current saved portfolio again.';}}
  finally{busy=false;lock(false);refresh();}
 }
 open.onclick=()=>proceed('open_saved_idea');stage.onclick=()=>proceed('prepare_shadow_draft');
 save.onclick=()=>{if(!save.disabled)download('owg-cross-packet-continuation-check.json','application/json',receipt.raw);};
 root.append(el('p','Open an existing matched idea instead of registering it again, or deliberately transfer the exact reviewed original evidence and proposal to the current native shadow-skill editor. A fresh saved lineage check runs for every action. Shadow transfer replaces unfinished skill draft inputs and requires new human review; no saved approval, assessment, package association or deployment follows.'),
  field('Matched saved opportunity to continue',choose),current,
  field('I explicitly open this existing saved opportunity for inspection.',openConsent),open,
  field('I explicitly replace any unfinished native shadow skill draft with these exact original inputs; review is separate.',stageConsent),stage,save,msg);
 host.append(root);refresh();return {refresh,clear(){disposed=true;epoch++;receipt=null;root.replaceChildren();}};
}
