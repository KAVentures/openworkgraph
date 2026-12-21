/* Single-idea write bridge using the existing pipeline planning governance.
 * Scenario assumptions never become an approval, assessment, or execution
 * grant. An exact current portfolio snapshot and separate confirmation are
 * required for every write.
 */
const HEX=/^[a-f0-9]{64}$/,IDEA=/^idea_[a-f0-9]{16}$/,DECIMAL=/^-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,6})?$/;
const MAX_REQUEST=8*1024*1024,enc=new TextEncoder();
const EDITABLE=['idea','assessing','on_hold'];
const FLAGS=['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
 'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified',
 'execution_authorized','deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'];
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=x=>typeof x==='string'&&HEX.test(x);
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
const equal=(a,b)=>canonical(a)===canonical(b);
const by=(a,k)=>new Map(a.map(x=>[x[k],x]));
function decimal(s){
 need(typeof s==='string'&&DECIMAL.test(s),'Use exact nonnegative decimal estimate.');
 const sign=s.startsWith('-')?-1n:1n,[a,b='']=s.replace(/^-/,'').split('.'),n=sign*BigInt(a+b.padEnd(6,'0'));need(n>=0n,'Use exact nonnegative decimal estimate.');return n;
}
function within(value,range){
 if(!Array.isArray(range)||range.length!==2)return false;
 const x=decimal(value);return x>=decimal(range[0])&&x<=decimal(range[1]);
}
export function eligibleRows(b){
 if(!b)return [];
 const c=b.comparison,r=b.reconciliation;
 if(!c||!r||c.inventory_sha256!==r.inventory_sha256)return [];
 const mapped=by(r.candidate_rows,'candidate_id'),compared=by(c.candidate_rows,'candidate_id');
 function matchedPlausible(key,editable=false){
  const m=mapped.get(key),x=compared.get(key);
  return x?.status==='distinct_structurally_reviewed'&&x.assessment?.declared_assessment?.feasibility==='plausible'&&
   m?.mapping_status==='matched'&&m.saved_idea?.saved_preview_matches_retained_checkpoint===true&&
   (editable?EDITABLE.includes(m.saved_idea.state):m.saved_idea.state!=='rejected');
 }
 return c.candidate_rows.filter(row=>matchedPlausible(row.candidate_id,true)&&row.declared_transitive_dependency_candidate_ids.every(k=>matchedPlausible(k)))
  .map(row=>({row,mapping:mapped.get(row.candidate_id)}));
}
export function validatePlanningSelection(b,key,estimate,eligible=eligibleRows(b)){
 const candidate=eligible.find(x=>x.row.candidate_id===key);
 need(candidate&&b.items?.length&&hex(b.inventorySha256)&&b.comparison.inventory_sha256===b.inventorySha256&&
  b.reconciliation.inventory_sha256===b.inventorySha256&&hex(b.comparison.comparison_sha256)&&hex(b.reconciliation.reconciliation_sha256)&&
  typeof b.worklistJson==='string','Reconcile exact current eligible candidate and reviewed scenario first.');
 if(estimate!==null)need(candidate.mapping.saved_idea.budget===null&&within(estimate,candidate.row.assessment.declared_assessment.ranges.one_time_implementation_cost),
  'An estimate can fill only a missing budget and must be within the reviewed range.');
 return candidate;
}
export function planningRequest(b,key,estimate){
 validatePlanningSelection(b,key,estimate);
 const request={items:b.items.map(x=>({...x})),expected_inventory_sha256:b.inventorySha256,worklist_json:b.worklistJson,
  expected_comparison_sha256:b.comparison.comparison_sha256,expected_reconciliation_sha256:b.reconciliation.reconciliation_sha256,
  candidate_id:key,budget_estimate:estimate,confirmed:true};
 need(enc.encode(JSON.stringify(request)).length<=MAX_REQUEST,'Exact planning request exceeds local encoded budget.');
 return request;
}
export function inspectPreview(v,b,key,estimate){
 const candidate=eligibleRows(b).find(x=>x.row.candidate_id===key),mapped=by(b.reconciliation.candidate_rows,'candidate_id');
 need(candidate&&v?.format==='openworkgraph.implementation-cross-packet-planning-preview.v1'&&hex(v.preview_sha256)&&
  v.inventory_sha256===b.inventorySha256&&v.comparison_sha256===b.comparison.comparison_sha256&&v.reconciliation_sha256===b.reconciliation.reconciliation_sha256&&
  v.candidate_id===key&&FLAGS.every(k=>v[k]===false)&&v.assessment_changed===false&&v.approval_changed===false&&v.new_idea_created===false&&
  v.human_review_required===true&&v.existing_unrelated_dependencies_preserved===true&&v.existing_budget_preserved_unless_missing===true&&
  v.existing_owner_team_quarter_preserved===true&&v.requested_budget_estimate_decimal===estimate&&v.budget_estimate_added===(estimate!==null),
  'Unexpected exact planning preview or authority.');
 const saved=candidate.mapping.saved_idea,row=candidate.row,old=v.previous_planning,next=v.proposed_planning;
 need(v.idea_id===saved.idea_id&&v.idea_state===saved.state&&v.prior_idea_revision===saved.revision&&
  exact(old,['owner','team','target_quarter','budget','depends_on'])&&exact(next,['owner','team','target_quarter','budget','depends_on','expected_revision'])&&
  typeof old.owner==='string'&&typeof old.team==='string'&&typeof old.target_quarter==='string'&&Array.isArray(old.depends_on)&&
  old.depends_on.every(x=>typeof x==='string'&&IDEA.test(x))&&new Set(old.depends_on).size===old.depends_on.length&&
  equal(old.depends_on.slice().sort(),saved.depends_on.slice().sort())&&equal(old.budget,saved.budget)&&
  next.owner===old.owner&&next.team===old.team&&next.target_quarter===old.target_quarter&&next.expected_revision===saved.revision,
  'Current planning revision or preserved metadata differs.');
 const expected=row.declared_transitive_dependency_candidate_ids.map(k=>{
  const x=mapped.get(k).saved_idea;return {candidate_id:k,idea_id:x.idea_id,revision:x.revision,state:x.state,
   direct_dependency:row.declared_direct_dependency_candidate_ids.includes(k)};
 });
 need(equal(v.declared_prerequisite_saved_rows,expected),'Declared saved prerequisite inventory differs.');
 const combined=[...new Set([...old.depends_on,...expected.filter(x=>x.direct_dependency).map(x=>x.idea_id)])].sort(),
  added=combined.filter(x=>!old.depends_on.includes(x));
 need(combined.length<=20&&!combined.includes(saved.idea_id)&&equal(next.depends_on,combined)&&equal(v.added_dependency_idea_ids,added)&&
  (added.length||estimate!==null),'Planning dependency changes differ.');
 if(estimate===null)need(equal(next.budget,old.budget),'Existing budget changed.');
 else need(old.budget===null&&within(estimate,row.assessment.declared_assessment.ranges.one_time_implementation_cost)&&
  exact(next.budget,['amount','currency','basis'])&&typeof next.budget.amount==='number'&&Number.isFinite(next.budget.amount)&&
  next.budget.amount===Number(estimate)&&next.budget.currency===b.comparison.currency&&next.budget.basis==='estimate',
  'Exact reviewed missing-budget estimate differs.');
 return v;
}
export function inspectSaved(v,p){
 need(v?.format==='openworkgraph.implementation-cross-packet-planning-saved.v1'&&v.preview_sha256===p.preview_sha256&&
  v.inventory_sha256===p.inventory_sha256&&v.comparison_sha256===p.comparison_sha256&&v.reconciliation_sha256===p.reconciliation_sha256&&
  v.candidate_id===p.candidate_id&&v.idea_id===p.idea_id&&v.revision===p.prior_idea_revision+1&&v.state===p.idea_state&&v.portfolio_written===true&&
  v.assessment_changed===false&&v.approval_changed===false&&v.new_idea_created===false&&v.execution_authorized===false&&
  v.deployment_verified===false&&v.external_sharing_authorized===false,'Unexpected planning save response; reconcile before retrying.');
 return v;
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';l.append(n);return l;};
const option=(key,label)=>{const n=el('option',label);n.value=key;return n;};
export function mountCrossPacketPlanning(host,{getBasis,getBusy,post,lock,download,onSaved,onStale}){
 const root=el('details');root.id='owgCrossPacketPlanningHandoff';
 root.append(el('summary','Transfer reviewed cross-packet planning to one existing idea'));
 const select=el('select'),estimate=el('input'),confirm=el('input'),preview=button('Preview exact cross-packet planning update'),
  save=button('Save exact cross-packet planning update'),exportPreview=button('Download cross-packet planning preview'),
  output=el('pre'),msg=el('p','Compare reviewed scenarios and reconcile the current saved portfolio first.');
 estimate.maxLength=20;estimate.inputMode='decimal';estimate.placeholder='Leave existing budget unchanged';confirm.type='checkbox';
 output.style.whiteSpace='pre-wrap';output.style.overflowWrap='anywhere';msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 let snapshot='',pinned=null,epoch=0,busy=false,disposed=false;
 const alive=()=>!disposed&&root.isConnected;
 function invalidate(){epoch++;pinned=null;confirm.checked=false;output.textContent='';}
 function refresh(){
  if(!alive())return;
  const b=getBasis(),key=b?b.inventorySha256+':'+b.comparison.comparison_sha256+':'+b.reconciliation.reconciliation_sha256:'';
  if(snapshot!==key){
   snapshot=key;invalidate();select.replaceChildren(option('','Select exact matched editable idea'));estimate.value='';
   for(const r of eligibleRows(b))select.append(option(r.row.candidate_id,r.row.candidate_id+' · '+r.mapping.saved_idea.idea_id+' · revision '+r.mapping.saved_idea.revision));
  }
  const ok=!busy&&!getBusy()&&!!b;
  const candidate=eligibleRows(b).find(x=>x.row.candidate_id===select.value);
  select.disabled=!ok;estimate.disabled=!ok||!candidate||candidate.mapping.saved_idea.budget!==null;
  let valid=false;try{planningRequest(b,select.value,estimate.value.trim()||null);valid=true;}catch{}
  preview.disabled=!ok||!valid;confirm.disabled=!ok||!pinned;save.disabled=!ok||!pinned||!confirm.checked;
  exportPreview.disabled=!ok||!pinned;
 }
 select.onchange=()=>{estimate.value='';invalidate();refresh();};estimate.oninput=()=>{invalidate();refresh();};confirm.onchange=refresh;
 preview.onclick=async()=>{
  if(preview.disabled)return;const b=getBasis(),key=select.value,value=estimate.value.trim()||null,req=planningRequest(b,key,value);
  invalidate();const ticket=epoch;busy=true;lock(true);refresh();
  try{
   const v=inspectPreview(await post('/v1/ai-opportunity-handoff/cross-packet-planning-preview',req),b,key,value);
   if(!alive()||epoch!==ticket||getBasis()?.reconciliation.reconciliation_sha256!==b.reconciliation.reconciliation_sha256)return;
   pinned={request:req,preview:v};output.textContent='Existing planning:\n'+JSON.stringify(v.previous_planning,null,2)+
    '\nProposed planning:\n'+JSON.stringify(v.proposed_planning,null,2)+'\nExact prerequisite rows:\n'+JSON.stringify(v.declared_prerequisite_saved_rows,null,2)+
    '\nPreview SHA-256: '+v.preview_sha256;
   msg.textContent='Exact planning update previewed. No saved record has changed.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Exact planning preview refused; refresh current portfolio.';}
  finally{busy=false;lock(false);refresh();}
 };
 exportPreview.onclick=()=>{if(!exportPreview.disabled)download('owg-cross-packet-planning-preview.json','application/json',JSON.stringify(pinned.preview,null,2));};
 save.onclick=async()=>{
  if(save.disabled)return;const selected=pinned,ticket=epoch;confirm.checked=false;busy=true;lock(true);refresh();
  try{
   const req={...selected.request,expected_preview_sha256:selected.preview.preview_sha256,confirm_save_planning:true};
   need(enc.encode(JSON.stringify(req)).length<=MAX_REQUEST,'Exact save request exceeds local budget.');
   const v=inspectSaved(await post('/v1/ai-opportunity-handoff/cross-packet-planning-confirm',req),selected.preview);
   if(!alive()||epoch!==ticket)return;
   invalidate();onSaved(v);msg.textContent='Saved existing planning for '+v.idea_id+' at revision '+v.revision+'. No assessment or approval changed. Reconcile again.';
  }catch(e){
   if(alive()&&epoch===ticket){invalidate();onStale?.();msg.textContent=(e.message||'Planning save not confirmed.')+' Reconcile the current portfolio before retrying.';}
  }finally{busy=false;lock(false);refresh();}
 };
 root.append(el('p','Only exact matched editable ideas with plausible declared feasibility and resolved saved prerequisite previews qualify. Existing owner, team, quarter, unrelated links and any existing budget stay intact. A new estimate may fill a missing budget only; no approval or assessment changes.'),
  field('Exact cross-packet saved idea to update',select),field('Optional exact implementation budget estimate',estimate),preview,output,exportPreview,
  field('I inspected and confirm this exact single saved idea planning update.',confirm),save,msg);
 host.append(root);refresh();return {refresh,invalidate,clear(){disposed=true;epoch++;pinned=null;root.replaceChildren();}};
}
