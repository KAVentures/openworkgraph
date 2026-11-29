/* Explicit atomic update of selected existing planning records. Reuses the
 * ordinary single-row client contract. No assessment or approval transfers.
 */
const HEX=/^[a-f0-9]{64}$/,MAX_REQUEST=8*1024*1024,enc=new TextEncoder();
const PREVIEW='openworkgraph.implementation-cross-packet-batch-planning-preview.v1';
const RESULT='openworkgraph.implementation-cross-packet-batch-planning-result.v1';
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
const by=(a,k)=>new Map(a.map(r=>[r[k],r]));
const label=v=>String(v??'').replaceAll('_',' ');
function bounded(v){
 need(enc.encode(JSON.stringify(v)).length<=MAX_REQUEST,'Selected atomic planning request exceeds local encoded budget.');
 return v;
}
export function batchRequest(b,selected,single){
 need(Array.isArray(selected)&&selected.length>=1&&selected.length<=16&&new Set(selected.map(x=>x?.candidate_id)).size===selected.length,
  'Select one to sixteen distinct reviewed planning updates.');
 const choices=selected.map(x=>{
  need(exact(x,['candidate_id','budget_estimate'])&&(x.budget_estimate===null||typeof x.budget_estimate==='string'),'Invalid selected update.');
  return single.planningRequest(b,x.candidate_id,x.budget_estimate);
 });
 const {candidate_id,budget_estimate,...basis}=choices[0];
 for(const row of choices){
  need(row.expected_inventory_sha256===basis.expected_inventory_sha256&&row.expected_comparison_sha256===basis.expected_comparison_sha256&&
   row.expected_reconciliation_sha256===basis.expected_reconciliation_sha256&&row.worklist_json===basis.worklist_json,
   'Selected updates do not share the exact same reviewed basis.');
 }
 return bounded({...basis,selected_updates:selected.map(x=>({...x}))});
}
export function expectedLinkReview(b,previews){
 const mapped=by(b.reconciliation.candidate_rows,'candidate_id'),updates=by(previews,'candidate_id'),edges=[];
 for(const row of b.comparison.candidate_rows){
  if(row.status!=='distinct_structurally_reviewed')continue;
  const key=row.candidate_id,target=mapped.get(key),a=target?.saved_idea;
  for(const dep of row.declared_direct_dependency_candidate_ids){
   const other=mapped.get(dep),d=other?.saved_idea;let disposition;
   if(target?.mapping_status!=='matched'||other?.mapping_status!=='matched')disposition='unresolved_saved_lineage';
   else if(!a.saved_preview_matches_retained_checkpoint||!d.saved_preview_matches_retained_checkpoint)disposition='saved_preview_differs';
   else if(d.state==='rejected')disposition='prerequisite_rejected';
   else if((updates.get(key)?.proposed_planning.depends_on??a.depends_on).includes(d.idea_id))disposition='link_present_after_selected_changes';
   else disposition='declared_link_not_saved';
   edges.push({candidate_id:key,prerequisite_candidate_id:dep,target_selected_for_update:updates.has(key),disposition});
  }
 }
 return edges;
}
export function inspectBatchPreview(v,b,selected,single){
 need(v?.format===PREVIEW&&hex(v.batch_planning_preview_sha256)&&v.inventory_sha256===b.inventorySha256&&
  v.comparison_sha256===b.comparison.comparison_sha256&&v.reconciliation_sha256===b.reconciliation.reconciliation_sha256&&
  hex(v.current_dependency_graph_sha256)&&hex(v.proposed_dependency_graph_sha256)&&FLAGS.every(k=>v[k]===false)&&
  v.selected_count===selected.length&&equal(v.selected_updates,selected)&&Array.isArray(v.planning_previews)&&v.planning_previews.length===selected.length&&
  v.whole_proposed_graph_cycle_checked===true&&v.unselected_candidates_not_updated===true&&v.atomic_save_required===true&&
  v.existing_unrelated_dependencies_preserved===true&&v.existing_budget_preserved_unless_missing===true&&v.existing_owner_team_quarter_preserved===true&&
  v.combined_portfolio_capacity_or_savings===null&&v.assessment_changed===false&&v.approval_changed===false&&v.new_idea_created===false&&v.human_review_required===true,
  'Unexpected atomic planning preview, population or authority.');
 for(const [i,row] of v.planning_previews.entries())single.inspectPreview(row,b,selected[i].candidate_id,selected[i].budget_estimate);
 need(new Set(v.planning_previews.map(r=>r.idea_id)).size===selected.length,'Selected ideas are not distinct.');
 const edges=expectedLinkReview(b,v.planning_previews),counts={};
 for(const row of edges)counts[row.disposition]=(counts[row.disposition]??0)+1;
 const additions=v.planning_previews.reduce((n,r)=>n+r.added_dependency_idea_ids.length,0);
 need(equal(v.declared_direct_link_review,edges)&&equal(v.declared_direct_link_disposition_counts,counts)&&
  v.added_dependency_count===additions&&v.missing_budget_estimate_count===selected.filter(r=>r.budget_estimate!==null).length&&
  (additions>0||v.current_dependency_graph_sha256===v.proposed_dependency_graph_sha256),
  'Exact dependency dispositions or selected update counts differ.');
 // The full external graph is checked by the authenticated local server,
 // not inferred from the partial candidate mapping visible in this panel.
 return v;
}
export function inspectBatchSaved(v,p){
 need(v?.format===RESULT&&hex(v.batch_planning_result_sha256)&&v.batch_planning_preview_sha256===p.batch_planning_preview_sha256&&
  v.inventory_sha256===p.inventory_sha256&&v.comparison_sha256===p.comparison_sha256&&v.reconciliation_sha256===p.reconciliation_sha256&&
  v.saved_dependency_graph_sha256===p.proposed_dependency_graph_sha256&&v.saved_count===p.selected_count&&Array.isArray(v.saved_rows)&&
  v.saved_rows.length===p.selected_count&&v.atomic_save===true&&v.unselected_candidates_updated===false&&v.portfolio_written===true&&
  v.assessment_changed===false&&v.approval_changed===false&&v.new_idea_created===false&&v.execution_authorized===false&&
  v.external_sharing_authorized===false&&v.deployment_verified===false,'Unexpected atomic save response. Reconcile before retrying.');
 for(const [i,r] of v.saved_rows.entries()){
  const x=p.planning_previews[i];
  need(r.candidate_id===x.candidate_id&&r.idea_id===x.idea_id&&r.revision===x.prior_idea_revision+1&&r.state===x.idea_state&&
   r.planning_preview_sha256===x.preview_sha256&&equal(r.added_dependency_idea_ids,x.added_dependency_idea_ids)&&
   r.budget_estimate_added===x.budget_estimate_added&&r.assessment_changed===false&&r.approval_changed===false&&r.execution_authorized===false,
   'Saved row differs from the exact selected preview. Reconcile before retrying.');
 }
 return v;
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';l.append(n);return l;};
function check(){const n=el('input');n.type='checkbox';return n;}
function table(headers,rows){
 const t=el('table');t.style.width='100%';t.style.overflowWrap='anywhere';
 const head=el('thead'),hr=el('tr');for(const h of headers){const n=el('th',h);n.scope='col';hr.append(n);}head.append(hr);t.append(head);
 const body=el('tbody');for(const row of rows){const tr=el('tr');for(const x of row)tr.append(el('td',x));body.append(tr);}t.append(body);return t;
}
export function mountBatchPlanning(host,{single,getBasis,getBusy,post,lock,download,onSaved,onStale}){
 const root=el('details');root.id='owgCrossPacketBatchPlanning';
 root.append(el('summary','Apply a selected group of reviewed planning updates atomically'));
 const editor=el('div'),previewConsent=check(),saveConsent=check(),
  preview=button('Preview selected atomic planning updates'),save=button('Save all selected planning updates atomically'),
  savePreview=button('Download atomic planning preview'),saveReceipt=button('Download atomic planning save receipt'),
  output=el('div'),msg=el('p','Compare reviewed scenarios and reconcile current saved ideas.');
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 let snapshot='',rows=[],pinned=null,receipt=null,epoch=0,busy=false,disposed=false;
 const alive=()=>!disposed&&root.isConnected;
 function invalidate(){epoch++;pinned=null;receipt=null;previewConsent.checked=saveConsent.checked=false;output.replaceChildren();}
 function selected(){return rows.filter(r=>r.choose.checked).map(r=>({candidate_id:r.candidate.row.candidate_id,budget_estimate:r.estimate.value.trim()||null}));}
 function snapshotKey(b){return b?b.inventorySha256+':'+b.comparison.comparison_sha256+':'+b.reconciliation.reconciliation_sha256:'';}
 function rebuild(b){
  invalidate();rows=[];editor.replaceChildren();
  if(!b)return;
  for(const candidate of single.eligibleRows(b)){
   const row=candidate.row,idea=candidate.mapping.saved_idea,key=row.candidate_id,choose=check(),estimate=el('input');
   estimate.maxLength=20;estimate.inputMode='decimal';estimate.placeholder='Leave current budget unchanged';
   const existing=new Set(idea.depends_on),mapped=by(b.reconciliation.candidate_rows,'candidate_id');
   const missing=row.declared_direct_dependency_candidate_ids.filter(d=>!existing.has(mapped.get(d).saved_idea.idea_id));
   const range=row.assessment.declared_assessment.ranges.one_time_implementation_cost;
   const canEstimate=idea.budget===null&&range!==null;
   const canUpdate=missing.length>0||canEstimate;
   if(!canUpdate)continue;
   const section=el('fieldset');section.append(el('legend',key+' · '+idea.idea_id+' · revision '+idea.revision),
    field('Select atomic planning update for '+key,choose),el('p','Direct links to add: '+(missing.join(', ')||'none')+'.'),
    el('p',idea.budget?'Existing budget retained: '+idea.budget.amount+' '+idea.budget.currency+' ('+label(idea.budget.basis)+')':
     canEstimate?'Optional missing-budget estimate range: '+range.join(' to ')+' '+b.comparison.currency:'Missing budget; scenario range unknown.'),
    field('Optional atomic budget estimate for '+key,estimate));
   choose.onchange=()=>{if(!choose.checked)estimate.value='';invalidate();refresh();};
   estimate.oninput=()=>{invalidate();refresh();};
   rows.push({candidate,choose,estimate,canEstimate,missing});editor.append(section);
  }
  if(!rows.length)editor.append(el('p','No eligible selected planning changes are currently available.'));
 }
 function refresh(){
  if(!alive())return;
  const b=getBasis(),key=snapshotKey(b);
  if(snapshot!==key){snapshot=key;rebuild(b);}
  const ok=!busy&&!getBusy()&&!!b;
  for(const r of rows){r.choose.disabled=!ok;r.estimate.disabled=!ok||!r.choose.checked||!r.canEstimate;}
  let valid=false;
  try{
   const choices=selected();batchRequest(b,choices,single);
   valid=rows.filter(r=>r.choose.checked).every(r=>r.missing.length||r.estimate.value.trim());
  }catch{}
  previewConsent.disabled=!ok||!valid;preview.disabled=previewConsent.disabled||!previewConsent.checked;
  saveConsent.disabled=!ok||!pinned;save.disabled=saveConsent.disabled||!saveConsent.checked;savePreview.disabled=!ok||!pinned;
  saveReceipt.disabled=busy||getBusy()||!receipt;
 }
 previewConsent.onchange=saveConsent.onchange=refresh;
 function draw(v){
  output.replaceChildren(el('p',v.selected_count+' selected saved ideas · '+v.added_dependency_count+' new direct links · '+v.missing_budget_estimate_count+' missing-budget estimates.'),
   el('p','Combined dependency graph checked by the local server. No portfolio record changed yet. Preview SHA-256: '+v.batch_planning_preview_sha256));
  for(const x of v.planning_previews){
   const details=el('details');details.append(el('summary',x.candidate_id+' · '+x.idea_id+' · revision '+x.prior_idea_revision));
   const before=el('pre',JSON.stringify(x.previous_planning,null,2)),after=el('pre',JSON.stringify(x.proposed_planning,null,2));
   for(const n of [before,after]){n.style.whiteSpace='pre-wrap';n.style.overflowWrap='anywhere';}
   details.append(el('h5','Existing planning'),before,el('h5','Proposed planning'),after);output.append(details);
  }
  output.append(el('p','Remaining declared links are listed even when their target was not selected. A matched prerequisite does not prove its own dependencies are saved.'),
   table(['Candidate','Prerequisite','Selected for change','Link disposition'],v.declared_direct_link_review.map(r=>[
    r.candidate_id,r.prerequisite_candidate_id,r.target_selected_for_update?'Yes':'No',label(r.disposition)])));
 }
 preview.onclick=async()=>{
  if(preview.disabled)return;
  const b=getBasis(),choices=selected(),req=batchRequest(b,choices,single);
  invalidate();const ticket=epoch;busy=true;lock(true);refresh();
  try{
   const v=inspectBatchPreview(await post('/v1/ai-opportunity-handoff/cross-packet-batch-planning-preview',req),b,choices,single);
   if(!alive()||epoch!==ticket||snapshotKey(getBasis())!==snapshotKey(b))return;
   pinned={request:req,preview:v};draw(v);msg.textContent='Selected atomic planning preview ready. Inspect every update and remaining declared link before saving.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Atomic planning preview refused.';}
  finally{busy=false;lock(false);refresh();}
 };
 savePreview.onclick=()=>{if(!savePreview.disabled)download('owg-cross-packet-atomic-planning-preview.json','application/json',JSON.stringify(pinned.preview,null,2));};
 saveReceipt.onclick=()=>{if(!saveReceipt.disabled)download('owg-cross-packet-atomic-planning-receipt.json','application/json',JSON.stringify(receipt,null,2));};
 save.onclick=async()=>{
  if(save.disabled)return;
  const selected=pinned,ticket=epoch;saveConsent.checked=false;busy=true;lock(true);refresh();
  try{
   const req=bounded({...selected.request,expected_batch_planning_preview_sha256:selected.preview.batch_planning_preview_sha256,confirm_save_all_selected:true});
   const v=inspectBatchSaved(await post('/v1/ai-opportunity-handoff/cross-packet-batch-planning-confirm',req),selected.preview);
   if(!alive()||epoch!==ticket)return;
   invalidate();onSaved(v);
   // The parent invalidates the old reconciliation synchronously. Retain the
   // just-verified receipt after that reset for explicit local download.
   receipt=v;msg.textContent=v.saved_count+' selected planning records saved atomically. No approvals or assessments changed. Reconcile again.';
  }catch(e){if(alive()&&epoch===ticket){invalidate();onStale?.();msg.textContent=(e.message||'Atomic save not confirmed.')+' Reconcile the current portfolio before retrying.';}}
  finally{busy=false;lock(false);refresh();}
 };
 root.append(el('p','Select existing editable matched opportunities. Only new direct dependency links and explicitly entered missing-budget estimates are changed. All selected rows commit together or roll back together. No unselected record is updated, and no assessment, approval or execution authority changes.'),
  editor,field('I explicitly review this exact selected group of planning updates.',previewConsent),preview,output,savePreview,
  field('I inspected and confirm every exact selected planning update as one atomic save.',saveConsent),save,saveReceipt,msg);
 host.append(root);refresh();return {refresh,clear(){disposed=true;epoch++;rows=[];pinned=receipt=null;root.replaceChildren();}};
}
