/* Exact scoped external AI planning advice. No network/model request occurs.
 * Model-authored hypotheses and ranges remain unconfirmed until a separate
 * human edits/reviews ordinary scenario assumptions.
 */
const HEX=/^[a-f0-9]{64}$/,CURRENCY=/^[A-Z]{3}$/,MAX_HANDOFF=2*1024*1024,MAX_ADVICE=512*1024,MAX_REQUEST=8*1024*1024;
const HANDOFF='openworkgraph.implementation-cross-packet-advice-handoff.v1',
 ADVICE='openworkgraph.implementation-cross-packet-advice.v1',REVIEW='openworkgraph.implementation-cross-packet-advice-review.v1';
const WORKLIST='openworkgraph.implementation-cross-packet-worklist.v1',RESPONSE='openworkgraph.implementation-cross-packet-workspace-response.v1';
const MODES=['summary_only','include_original_proposal'];
const FLAGS=['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
 'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified','execution_authorized',
 'deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'];
const CONTEXT_FIELDS=['candidate_id','department_label','packet_sha256','proposal_sha256','structural_review_sha256',
 'human_entered_title','status','duplicate_of_candidate_id','source_count','selected_event_occurrence_count','distinct_scoped_cited_event_count',
 'selected_run_occurrence_count','uncited_run_occurrence_count','coverage_gap_counts','declared_execution_environments','unresolved_question_count','approval_requirement_count'];
const HANDOFF_TRUE=['human_titles_labels_and_proposals_may_be_sensitive','human_review_required','candidate_assumptions_are_hypothetical_until_reviewed'];
const HANDOFF_FALSE=['original_capture_payloads_included','original_private_checkpoint_texts_included','saved_portfolio_details_included',
 'credentials_scanned_or_redacted','combined_portfolio_savings_permitted',...FLAGS];
const REVIEW_TRUE=['structural_review_only','advice_is_untrusted_hypothesis','original_advice_not_installed_automatically','human_review_required'];
const REVIEW_FALSE=['human_reviewed_assumptions','ordinary_comparison_performed',...FLAGS];
const enc=new TextEncoder(),bytes=x=>enc.encode(x).length;
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=x=>typeof x==='string'&&HEX.test(x);
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
const by=(a,k)=>new Map(a.map(r=>[r[k],r]));
const text=(v,max)=>typeof v==='string'&&v.trim()&&v.length<=max&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(v);
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
const equal=(a,b)=>canonical(a)===canonical(b);
const distinct=inv=>inv.candidate_rows.filter(r=>r.status==='distinct_structurally_reviewed');
export function validateScope(scope,inv){
 need(exact(scope,['currency','candidate_dispositions','review_focus'])&&CURRENCY.test(scope.currency)&&text(scope.review_focus,1000)&&
  Array.isArray(scope.candidate_dispositions)&&scope.candidate_dispositions.length===distinct(inv).length,'Declare exact advice scope and common currency.');
 for(const [i,r] of scope.candidate_dispositions.entries()){
  need(exact(r,['candidate_id','proposal_disposition'])&&r.candidate_id===distinct(inv)[i].candidate_id&&MODES.includes(r.proposal_disposition),'Exact proposal disclosure disposition differs.');
 }
 return scope;
}
export function adviceRequest(items,inv,scope,C){
 C.validateItems(items);C.inspectInventory(inv,items);validateScope(scope,inv);
 const req={items:items.map(r=>({...r})),expected_inventory_sha256:inv.inventory_sha256,scope,confirmed:true};
 need(bytes(JSON.stringify(req))<=MAX_REQUEST,'External advice preparation exceeds local encoded budget.');
 return req;
}
function responseArtifact(r,op,format,pin,max){
 need(r?.format===RESPONSE&&r.operation===op&&hex(r.artifact_sha256)&&hex(r.inventory_sha256)&&
  r.execution_authorized===false&&r.portfolio_written===false&&r.external_model_invoked===false&&r.external_sharing_authorized===false&&
  typeof r.artifact_json==='string'&&bytes(r.artifact_json)>0&&bytes(r.artifact_json)<=max,'Unexpected local advice response.');
 const v=JSON.parse(r.artifact_json);
 need(v?.format===format&&v[pin]===r.artifact_sha256&&v.inventory_sha256===r.inventory_sha256,'Advice artifact lineage differs.');
 return {value:v,raw:r.artifact_json};
}
export function inspectHandoff(response,items,inv,scope,C){
 const x=responseArtifact(response,'advice-prepare',HANDOFF,'handoff_sha256',MAX_HANDOFF),v=x.value;
 need(exact(v,['format','handoff_sha256','inventory_sha256','scope','candidate_count','distinct_candidate_count','candidate_rows','pairwise_reference_overlap',
  'original_proposal_count','output_format','required_range_keys','allowed_feasibility','allowed_risk','guidance',...HANDOFF_TRUE,...HANDOFF_FALSE])&&
  HANDOFF_TRUE.every(k=>v[k]===true)&&HANDOFF_FALSE.every(k=>v[k]===false)&&v.inventory_sha256===inv.inventory_sha256&&
  equal(v.scope,validateScope(scope,inv))&&v.candidate_count===inv.candidate_count&&v.distinct_candidate_count===inv.distinct_candidate_count&&
  equal(v.pairwise_reference_overlap,inv.pairwise_reference_overlap)&&v.output_format===ADVICE&&
  equal(v.required_range_keys,C.RANGES.map(r=>r[0]))&&equal(v.allowed_feasibility,['plausible','needs_review','blocked','unknown'])&&
  equal(v.allowed_risk,['low','medium','high','unknown'])&&text(v.guidance,5000)&&Array.isArray(v.candidate_rows)&&v.candidate_rows.length===inv.candidate_count,
  'Unexpected advice scope, output schema or authority.');
 const dispositions=by(scope.candidate_dispositions,'candidate_id'),originals=by(items,'candidate_id');
 let included=0;
 for(const [i,row] of v.candidate_rows.entries()){
  const original=inv.candidate_rows[i],mode=dispositions.get(original.candidate_id)?.proposal_disposition??'exact_duplicate_not_included';
  const proposal=mode==='include_original_proposal'?C.parseReviewedCheckpoint(originals.get(original.candidate_id).checkpoint_json).draft.proposal:null;
  need(exact(row,[...CONTEXT_FIELDS,'proposal_disposition','original_proposal_json'])&&CONTEXT_FIELDS.every(k=>equal(row[k],original[k]))&&
   row.proposal_disposition===mode&&row.original_proposal_json===proposal,'Exact selected proposal disclosure differs.');
  if(proposal!==null)included++;
 }
 need(v.original_proposal_count===included,'Proposal disclosure denominator differs.');
 return x;
}
export function returnTemplate(handoff){
 return {format:ADVICE,handoff_sha256:handoff.handoff_sha256,inventory_sha256:handoff.inventory_sha256,currency:handoff.scope.currency,
  author_model:'unknown',candidate_rows:handoff.candidate_rows.filter(r=>r.status==='distinct_structurally_reviewed').map(r=>({
   candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,assessment:null,hypotheses:[],missing_information:[]}))};
}
function notes(v,minimum=0){
 need(Array.isArray(v)&&v.length>=minimum&&v.length<=12&&v.every(s=>text(s,1000))&&new Set(v).size===v.length,'Invalid bounded unique hypotheses or missing-information notes.');
 return v;
}
export function inspectAdviceInput(raw,handoff,inv,C){
 need(typeof raw==='string'&&bytes(raw)>0&&bytes(raw)<=MAX_ADVICE,'Choose exact returned advice of at most 512 KiB.');
 const v=JSON.parse(raw),expected=distinct(inv);
 need(exact(v,['format','handoff_sha256','inventory_sha256','currency','author_model','candidate_rows'])&&v.format===ADVICE&&
  v.handoff_sha256===handoff.handoff_sha256&&v.inventory_sha256===inv.inventory_sha256&&v.currency===handoff.scope.currency&&text(v.author_model,120)&&
  Array.isArray(v.candidate_rows)&&v.candidate_rows.length===expected.length,'Returned advice lineage or population differs.');
 const draft={format:WORKLIST,inventory_sha256:inv.inventory_sha256,currency:v.currency,confirm_human_reviewed_assumptions:false,candidates:[]};
 const rows=[];
 for(const [i,r] of v.candidate_rows.entries()){
  const a=expected[i];need(exact(r,['candidate_id','proposal_sha256','assessment','hypotheses','missing_information'])&&r.candidate_id===a.candidate_id&&
   r.proposal_sha256===a.proposal_sha256,'Returned advised candidate differs.');
  notes(r.hypotheses);notes(r.missing_information,r.assessment===null?0:1);
  draft.candidates.push({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,assessment:r.assessment});
  const ranges=r.assessment?.ranges??{},hypothetical=r.assessment===null?0:Object.values(ranges).filter(x=>x!==null).length;
  rows.push({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,assessment_suggested:r.assessment!==null,hypotheses:r.hypotheses,
   missing_information:r.missing_information,hypothesis_count:r.hypotheses.length,missing_information_count:r.missing_information.length,
   human_assumption_review_required:true,hypothetical_range_count:hypothetical,unknown_range_count:C.RANGES.length-hypothetical});
 }
 C.planBasis({...draft,confirm_human_reviewed_assumptions:true},inv);
 return {advice:v,draft,rows};
}
export function reviewRequest(items,inv,scope,handoff,raw,C){
 inspectAdviceInput(raw,handoff,inv,C);
 const req={...adviceRequest(items,inv,scope,C),expected_handoff_sha256:handoff.handoff_sha256,advice_json:raw};
 need(bytes(JSON.stringify(req))<=MAX_REQUEST,'Advice review exceeds local encoded budget.');return req;
}
export function inspectAdviceReview(response,raw,handoff,inv,C){
 const x=responseArtifact(response,'advice-review',REVIEW,'advice_review_sha256',4*1024*1024),v=x.value,
  {advice,draft,rows}=inspectAdviceInput(raw,handoff,inv,C);
 need(exact(v,['format','advice_review_sha256','inventory_sha256','handoff_sha256','advice_sha256','declared_author_model','currency','candidate_count',
  'assessment_suggested_count','hypothetical_range_count','missing_information_count','candidate_rows','draft_worklist','draft_worklist_sha256',...REVIEW_TRUE,...REVIEW_FALSE])&&
  REVIEW_TRUE.every(k=>v[k]===true)&&REVIEW_FALSE.every(k=>v[k]===false)&&v.inventory_sha256===inv.inventory_sha256&&v.handoff_sha256===handoff.handoff_sha256&&
  hex(v.advice_sha256)&&hex(v.draft_worklist_sha256)&&v.declared_author_model===advice.author_model&&v.currency===draft.currency&&
  v.candidate_count===rows.length&&equal(v.candidate_rows,rows)&&equal(v.draft_worklist,draft)&&
  v.assessment_suggested_count===rows.filter(r=>r.assessment_suggested).length&&v.hypothetical_range_count===rows.reduce((n,r)=>n+r.hypothetical_range_count,0)&&
  v.missing_information_count===rows.reduce((n,r)=>n+r.missing_information_count,0),'Returned advice structural review or unconfirmed draft differs.');
 return x;
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';n.setAttribute('aria-label',label);l.append(n);return l;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
const option=(key,label)=>{const n=el('option',label);n.value=key;return n;};
export function mountCrossPacketAdvice(host,{core,getBasis,getBusy,post,lock,download,onApply}){
 const root=el('details');root.id='owgCrossPacketAdvice';root.append(el('summary','Ask an authorized external AI for cross-department planning hypotheses'));
 const currency=el('input'),focus=el('textarea'),scopeHost=el('div'),prepareConsent=check(),prepare=button('Prepare exact cross-packet advice handoff'),
  handoffHost=el('div'),saveHandoff=button('Download selected cross-packet advice handoff'),saveTemplate=button('Download blank returned advice template'),
  file=el('input'),reviewConsent=check(),reviewButton=button('Structurally review returned cross-packet advice'),
  reviewHost=el('div'),saveReview=button('Download cross-packet advice review'),saveDraft=button('Download unconfirmed AI assumption draft'),
  applyConsent=check(),apply=button('Use returned AI assumptions as unconfirmed scenario draft'),
  msg=el('p','Review the exact cross-packet inventory first.');
 currency.maxLength=3;currency.placeholder='SEK';focus.maxLength=1000;focus.rows=3;focus.style.width='100%';
 file.type='file';file.accept='.json,application/json';msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 let snapshot=null,dispositions=[],handoff=null,review=null,epoch=0,busy=false,disposed=false;
 const alive=()=>!disposed&&root.isConnected;
 function clearReview(){review=null;reviewConsent.checked=applyConsent.checked=false;reviewHost.replaceChildren();}
 function clearHandoff(){epoch++;handoff=null;prepareConsent.checked=false;handoffHost.replaceChildren();file.value='';clearReview();}
 function scope(){const b=getBasis();need(b,'Review exact inventory first.');return validateScope({currency:currency.value.trim(),review_focus:focus.value,
  candidate_dispositions:dispositions.map(r=>({candidate_id:r.key,proposal_disposition:r.select.value}))},b.inventory);}
 function renderScope(b){
  dispositions=[];scopeHost.replaceChildren();
  if(!b)return;
  for(const r of distinct(b.inventory)){
   const select=el('select');select.append(option('summary_only','Summary only (default)'),option('include_original_proposal','Include exact original proposal text'));
   select.setAttribute('aria-label','Proposal disclosure for '+r.candidate_id);
   select.onchange=()=>{clearHandoff();refresh();};
   dispositions.push({key:r.candidate_id,select});scopeHost.append(field('Proposal disclosure for '+r.candidate_id,select));
  }
 }
 function refresh(){
  if(!alive())return;const b=getBasis(),key=b?.inventory?.inventory_sha256??null;
  if(snapshot!==key){snapshot=key;clearHandoff();renderScope(b);}
  const ok=!busy&&!getBusy()&&!!b;
  currency.disabled=focus.disabled=!ok;for(const r of dispositions)r.select.disabled=!ok;
  let valid=false;try{scope();valid=true;}catch{}
  prepareConsent.disabled=!ok||!valid;prepare.disabled=prepareConsent.disabled||!prepareConsent.checked;
  saveHandoff.disabled=saveTemplate.disabled=!ok||!handoff;file.disabled=!ok||!handoff;
  reviewConsent.disabled=!ok||!handoff||!file.files?.[0];reviewButton.disabled=reviewConsent.disabled||!reviewConsent.checked;
  saveReview.disabled=saveDraft.disabled=!ok||!review;applyConsent.disabled=!ok||!review;apply.disabled=applyConsent.disabled||!applyConsent.checked;
 }
 currency.oninput=focus.oninput=()=>{clearHandoff();refresh();};file.onchange=()=>{epoch++;clearReview();refresh();};
 prepareConsent.onchange=reviewConsent.onchange=applyConsent.onchange=refresh;
 async function request(op,req){return post('/v1/ai-opportunity-handoff/cross-packet-'+op,req);}
 prepare.onclick=async()=>{
  if(prepare.disabled)return;const b=getBasis(),ticket=++epoch;let s,req;
  try{s=scope();req=adviceRequest(b.items,b.inventory,s,core);}catch(e){msg.textContent=e.message;return;}
  busy=true;lock(true);refresh();
  try{
   const v=inspectHandoff(await request('advice-prepare',req),b.items,b.inventory,s,core);
   if(!alive()||epoch!==ticket||!prepareConsent.checked)return;
   clearReview();file.value='';handoff=v;
   handoffHost.replaceChildren(el('p','Exact handoff SHA-256: '+v.value.handoff_sha256+' · '+v.value.original_proposal_count+' original proposal texts included.'),
    el('p','No original capture payloads or private checkpoint files are attached. Titles, department labels and selected proposals may still contain sensitive company information. Inspect before any separate sharing.'));
   msg.textContent='Selected advice context prepared locally; no external AI has been invoked.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Advice handoff refused.';}
  finally{busy=false;prepareConsent.checked=false;lock(false);refresh();}
 };
 saveHandoff.onclick=()=>{if(!saveHandoff.disabled)download('owg-cross-packet-advice-handoff.json','application/json',handoff.raw);};
 saveTemplate.onclick=()=>{if(!saveTemplate.disabled)download('owg-cross-packet-return-template.json','application/json',JSON.stringify(returnTemplate(handoff.value),null,2));};
 reviewButton.onclick=async()=>{
  if(reviewButton.disabled)return;const b=getBasis(),h=handoff,f=file.files[0],s=scope(),ticket=++epoch;busy=true;lock(true);refresh();
  try{
   need(Number.isSafeInteger(f.size)&&f.size>0&&f.size<=MAX_ADVICE,'Choose bounded returned advice JSON.');
   const rawBytes=await f.arrayBuffer();need(rawBytes.byteLength===f.size,'Selected advice changed.');
   const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(rawBytes);need(bytes(raw)===f.size,'Exact advice UTF-8 bytes could not be preserved.');
   const req=reviewRequest(b.items,b.inventory,s,h.value,raw,core),
    v=inspectAdviceReview(await request('advice-review',req),raw,h.value,b.inventory,core);
   if(!alive()||epoch!==ticket||handoff!==h||file.files[0]!==f||!reviewConsent.checked)return;
   review=v;applyConsent.checked=false;reviewHost.replaceChildren(el('p',v.value.assessment_suggested_count+' suggested assessments · '+v.value.hypothetical_range_count+
    ' hypothetical ranges · '+v.value.missing_information_count+' missing-information notes. All are untrusted model suggestions.'));
   for(const r of v.value.candidate_rows){
    const box=el('section');box.append(el('h4',r.candidate_id+' · '+(r.assessment_suggested?'hypothetical assessment':'unassessed')),
     el('p',r.hypothetical_range_count+' hypothetical ranges, '+r.unknown_range_count+' unknown ranges.'));
    for(const [label,values] of [['Unverified hypotheses',r.hypotheses],['Information still needed',r.missing_information]]){
     const list=el('ul');for(const note of values)list.append(el('li',note));box.append(el('p',label),list);
    }
    reviewHost.append(box);
   }
   msg.textContent='Returned advice structurally reviewed. No assumption is human-reviewed or installed yet.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Returned advice refused.';}
  finally{busy=false;reviewConsent.checked=false;lock(false);refresh();}
 };
 saveReview.onclick=()=>{if(!saveReview.disabled)download('owg-cross-packet-advice-review.json','application/json',review.raw);};
 saveDraft.onclick=()=>{if(!saveDraft.disabled)download('owg-cross-packet-UNCONFIRMED-assumptions.json','application/json',JSON.stringify(review.value.draft_worklist,null,2));};
 apply.onclick=()=>{
  if(apply.disabled)return;
  try{onApply(review.value.draft_worklist);applyConsent.checked=false;msg.textContent='Model suggestions installed as unconfirmed ordinary scenario draft. Review each assumption, missing-information note, dependency and risk before comparing.';}
  catch(e){msg.textContent=e.message||'Unconfirmed assumption draft refused.';}refresh();
 };
 root.append(el('p','Select exactly which proposal texts to include; summary only is the default. Download the matching handoff and return template for your authorized AI. No direct model invocation, external sharing or planning write is performed.'),
  field('Advice common currency',currency),field('Declared portfolio advice focus',focus),scopeHost,
  field('I explicitly prepare this exact proposal disclosure scope; sharing is separate.',prepareConsent),prepare,handoffHost,saveHandoff,saveTemplate,
  field('Returned cross-packet advice JSON',file),field('I explicitly structurally review this returned hypothetical advice.',reviewConsent),reviewButton,reviewHost,saveReview,saveDraft,
  field('I explicitly replace the scenario draft with unconfirmed model suggestions; no review transfers.',applyConsent),apply,msg);
 host.append(root);refresh();return {refresh,invalidate(){snapshot=null;clearHandoff();renderScope(null);},clear(){disposed=true;epoch++;handoff=review=null;root.replaceChildren();}};
}
