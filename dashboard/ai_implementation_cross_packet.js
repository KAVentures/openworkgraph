/* Cross-packet intake preserves original source texts and ordinary review
 * lineage. Scenario inputs are declarations and never saved approvals.
 */
const HEX=/^[a-f0-9]{64}$/,ID=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/,CURRENCY=/^[A-Z]{3}$/;
const MAX_CHECKPOINT=6*1024*1024,MAX_REQUEST=8*1024*1024,MAX_ARTIFACT=4*1024*1024,MAX_PLAN=256*1024;
const BUDGETS=[131072,524288,2097152,8388608],enc=new TextEncoder(),bytes=x=>enc.encode(x).byteLength;
const CP='openworkgraph.ai-implementation-checkpoint.v1';
const FORMATS={
 inventory:['openworkgraph.implementation-cross-packet-inventory.v1','inventory_sha256'],
 worklist:['openworkgraph.implementation-cross-packet-worklist.v1','inventory_sha256'],
 compare:['openworkgraph.implementation-cross-packet-comparison.v1','comparison_sha256'],
 reconcile:['openworkgraph.implementation-cross-packet-reconciliation.v1','reconciliation_sha256'],
 select:['openworkgraph.implementation-cross-packet-selection.v1','selection_sha256']
};
const FLAGS=['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
 'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified',
 'execution_authorized','deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'];
export const RANGES=[
 ['cases_per_month','Cases per month',0,10000000],
 ['eligible_share','Eligible share (0–1)',0,1],
 ['net_human_minutes_saved_per_eligible_case','Net human minutes saved per eligible case',-10000,10000],
 ['human_capacity_value_per_hour','Human capacity value per hour',0,1000000],
 ['incremental_operating_cost_per_month','Incremental operating cost per month',0,100000000000],
 ['one_time_implementation_cost','One-time implementation cost',0,100000000000]
];
const METRICS=['modeled_net_human_hours_per_month','modeled_capacity_value_per_month',
 'modeled_capacity_value_less_operating_cost_per_month','modeled_first_year_capacity_value_less_incremental_costs'];
const FEASIBILITY=['plausible','needs_review','blocked','unknown'],RISK=['low','medium','high','unknown'];
const RISK_ORDER={low:0,medium:1,high:2};
const GAPS=['source_limit_reached','truncated_execution','empty_execution','unverified_membership'];
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=x=>typeof x==='string'&&HEX.test(x);
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
const int=(x,min=0)=>Number.isSafeInteger(x)&&x>=min;
const equal=(a,b)=>canonical(a)===canonical(b);
const by=(a,k)=>new Map(a.map(r=>[r[k],r]));
const words=s=>String(s??'').replaceAll('_',' ');
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
function text(v,max){return typeof v==='string'&&v.trim()&&v.length<=max&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(v);}
function rawText(v,max){return typeof v==='string'&&bytes(v)>0&&bytes(v)<=max;}
export function parseReviewedCheckpoint(raw){
 need(rawText(raw,MAX_CHECKPOINT),'Choose a private reviewed ordinary workflow checkpoint of at most 6 MiB.');
 const c=JSON.parse(raw);
 need(exact(c,['format','sources','max_bytes','packet_sha256','draft'])&&c.format===CP&&hex(c.packet_sha256)&&BUDGETS.includes(c.max_bytes)&&
  Array.isArray(c.sources)&&c.sources.length>=1&&c.sources.length<=8&&c.sources.every(s=>rawText(s,MAX_REQUEST)),'Invalid original ordinary workflow checkpoint.');
 const d=c.draft;
 need(exact(d,['proposal','title','description','preview_sha256'])&&rawText(d.proposal,1024*1024)&&text(d.title,200)&&
  typeof d.description==='string'&&d.description.length<=2000&&hex(d.preview_sha256),'Checkpoint must contain an exact structurally reviewed proposal.');
 const p=JSON.parse(d.proposal);
 need(p?.format==='openworkgraph.ai-implementation-proposal.v1'&&p.packet_sha256===c.packet_sha256,'Checkpoint proposal packet differs.');
 return c;
}
export function fromCurrent(s){
 need(s?.packet&&s.reviewed&&s.packet.packet_sha256===s.reviewed.packetPin&&hex(s.reviewed.pin)&&hex(s.reviewed.proposalPin)&&
  Array.isArray(s.reviewed.draft.sources)&&typeof s.reviewed.draft.proposal==='string','Prepare and review the exact ordinary proposal first.');
 const b=s.reviewed;
 const raw=JSON.stringify({format:CP,sources:b.draft.sources.slice(),max_bytes:s.packet.max_packet_bytes,packet_sha256:b.packetPin,
  draft:{proposal:b.draft.proposal,title:b.draft.title,description:b.draft.description,preview_sha256:b.pin}});
 parseReviewedCheckpoint(raw);return raw;
}
export function validateItems(items){
 need(Array.isArray(items)&&items.length>=1&&items.length<=16&&new Set(items.map(x=>x?.candidate_id)).size===items.length,'Select one to sixteen distinct candidate IDs.');
 for(const item of items){
  need(exact(item,['candidate_id','department_label','checkpoint_json'])&&typeof item.candidate_id==='string'&&ID.test(item.candidate_id)&&text(item.department_label,120),
   'Complete opaque candidate identity and declared department.');
  parseReviewedCheckpoint(item.checkpoint_json);
 }
 need(bytes(JSON.stringify({items,confirmed:true}))<=MAX_REQUEST,'Original checkpoints exceed the encoded 8 MiB request budget.');
 return items;
}
export function inspectResponse(response,op){
 const [format,pin]=FORMATS[op]??[];
 need(format&&response?.format==='openworkgraph.implementation-cross-packet-response.v1'&&response.operation===op&&
  response.execution_authorized===false&&response.external_sharing_authorized===false&&response.portfolio_written===false&&response.external_model_invoked===false&&
  hex(response.artifact_sha256)&&hex(response.inventory_sha256)&&rawText(response.artifact_json,MAX_ARTIFACT),'Unexpected local cross-packet response.');
 const v=JSON.parse(response.artifact_json);
 need(v?.format===format&&v[pin]===response.artifact_sha256&&v.inventory_sha256===response.inventory_sha256,'Cross-packet artifact lineage differs.');
 if(op!=='worklist')need(FLAGS.every(k=>v[k]===false)&&v.human_review_required===true,'Unexpected authority in cross-packet result.');
 return {value:v,raw:response.artifact_json,checkpointRaw:response.checkpoint_json??null,packet:response.packet_preview??null};
}
export function inspectInventory(v,items){
 validateItems(items);
 need(Array.isArray(v.candidate_rows)&&v.candidate_rows.length===items.length&&v.candidate_count===items.length&&
  v.exact_duplicates_retained_not_semantic_deduplication===true&&v.source_occurrence_counts_not_unique_work===true&&
  v.department_labels_are_human_declarations===true&&v.original_checkpoint_payloads_not_attached===true&&v.raw_observed_payloads_included===false,
  'Unexpected intake inventory scope.');
 const first=new Map(),rows=v.candidate_rows;
 let total=0;
 for(const [i,row] of rows.entries()){
  const x=items[i],c=parseReviewedCheckpoint(x.checkpoint_json),p=JSON.parse(c.draft.proposal),key=row.packet_sha256+':'+row.proposal_sha256,prior=first.get(key)??null;
  need(row.candidate_id===x.candidate_id&&row.department_label===x.department_label&&hex(row.checkpoint_raw_sha256)&&
   row.checkpoint_utf8_bytes===bytes(x.checkpoint_json)&&row.packet_sha256===c.packet_sha256&&hex(row.proposal_sha256)&&
   hex(row.structural_review_sha256)&&row.ordinary_preview_sha256===c.draft.preview_sha256&&row.human_entered_title===c.draft.title.trim()&&
   row.status===(prior===null?'distinct_structurally_reviewed':'exact_packet_proposal_duplicate')&&row.duplicate_of_candidate_id===prior&&
   row.source_count===c.sources.length&&int(row.selected_event_occurrence_count,1)&&row.selected_event_occurrence_count<=4000&&
   int(row.distinct_scoped_cited_event_count,1)&&row.distinct_scoped_cited_event_count<=row.selected_event_occurrence_count&&
   int(row.selected_run_occurrence_count,1)&&int(row.uncited_run_occurrence_count)&&row.uncited_run_occurrence_count<=row.selected_run_occurrence_count&&
   exact(row.coverage_gap_counts,GAPS)&&GAPS.every(k=>int(row.coverage_gap_counts[k]))&&
   row.unresolved_question_count===p.questions.length&&row.approval_requirement_count===p.approval_requirements.length&&
   equal(row.declared_execution_environments,[...new Set(p.execution_options.map(x=>x.environment))].sort()),
   'Exact retained candidate inventory differs.');
  if(prior===null)first.set(key,row.candidate_id);total+=row.selected_event_occurrence_count;
 }
 need(v.distinct_candidate_count===first.size&&v.exact_duplicate_count===rows.length-first.size&&
  v.distinct_packet_count===new Set(rows.map(r=>r.packet_sha256)).size&&v.declared_department_count===new Set(items.map(r=>r.department_label)).size&&
  v.retained_selected_event_occurrence_count===total&&total<=12000,'Cross-packet denominator differs.');
 const expected=[];for(let i=0;i<rows.length;i++)for(const r of rows.slice(i+1))expected.push([rows[i],r]);
 need(Array.isArray(v.pairwise_reference_overlap)&&v.pairwise_reference_overlap.length===expected.length,'Incomplete pairwise reference population.');
 const counters=['shared_canonical_source_digest_count','shared_reported_execution_reference_count','shared_reported_event_reference_pair_count',
  'same_selected_payload_set_reference_pair_count','different_selected_payload_set_reference_pair_count','shared_cited_reported_reference_pair_count',
  'same_cited_payload_set_reference_pair_count','different_cited_payload_set_reference_pair_count'];
 for(const [i,x] of v.pairwise_reference_overlap.entries()){
  const [a,b]=expected[i];
  need(x.left_candidate_id===a.candidate_id&&x.right_candidate_id===b.candidate_id&&x.same_exact_packet===(a.packet_sha256===b.packet_sha256)&&
   counters.every(k=>int(x[k]))&&x.shared_canonical_source_digest_count<=Math.min(a.source_count,b.source_count)&&
   x.shared_reported_execution_reference_count<=Math.min(a.selected_run_occurrence_count,b.selected_run_occurrence_count)&&
   x.shared_reported_event_reference_pair_count<=Math.min(a.selected_event_occurrence_count,b.selected_event_occurrence_count)&&
   x.shared_cited_reported_reference_pair_count<=Math.min(a.distinct_scoped_cited_event_count,b.distinct_scoped_cited_event_count,x.shared_reported_event_reference_pair_count)&&
   x.same_selected_payload_set_reference_pair_count+x.different_selected_payload_set_reference_pair_count===x.shared_reported_event_reference_pair_count&&
   x.same_cited_payload_set_reference_pair_count+x.different_cited_payload_set_reference_pair_count===x.shared_cited_reported_reference_pair_count&&
   x.absence_of_shared_reference_not_independence===true,'Unexpected pairwise reference counts.');
 }
 return v;
}
export function inspectWorklist(v,inv,currency){
 const expected=inv.candidate_rows.filter(r=>r.status==='distinct_structurally_reviewed').map(r=>({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,assessment:null}));
 need(v.inventory_sha256===inv.inventory_sha256&&v.currency===currency&&CURRENCY.test(currency)&&v.confirm_human_reviewed_assumptions===false&&
  equal(v.candidates,expected),'Unexpected exact cross-packet worklist.');
 return v;
}
// Exact fraction arithmetic for checking the ordinary server's interval
// producer without rounding or changing user-entered decimal strings.
function gcd(a,b){a=a<0n?-a:a;b=b<0n?-b:b;while(b){const r=a%b;a=b;b=r;}return a||1n;}
function fraction(n,d=1n){
 need(d!==0n,'Zero denominator.');
 if(d<0n){n=-n;d=-d;}const g=gcd(n,d);return [n/g,d/g];
}
function decimal(s){
 need(typeof s==='string'&&/^-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,6})?$/.test(s),'Use exact decimal strings.');
 const sign=s.startsWith('-')?-1n:1n,[a,b='']=s.replace(/^-/,'').split('.');
 return fraction(sign*BigInt(a+b),10n**BigInt(b.length));
}
const cmp=(a,b)=>a[0]*b[1]===b[0]*a[1]?0:a[0]*b[1]<b[0]*a[1]?-1:1;
const mul=(a,b)=>fraction(a[0]*b[0],a[1]*b[1]);
const sub=(a,b)=>fraction(a[0]*b[1]-b[0]*a[1],a[1]*b[1]);
const show=x=>x[1]===1n?String(x[0]):String(x[0])+'/'+String(x[1]);
function min(a){return a.reduce((x,y)=>cmp(x,y)<=0?x:y);}
function max(a){return a.reduce((x,y)=>cmp(x,y)>=0?x:y);}
function bounds(v,key,minValue,maxValue){
 if(v===null)return null;
 need(Array.isArray(v)&&v.length===2,'Supply both exact range bounds or null: '+key);
 const a=decimal(v[0]),b=decimal(v[1]);
 need(cmp(a,[BigInt(minValue),1n])>=0&&cmp(a,b)<=0&&cmp(b,[BigInt(maxValue),1n])<=0,'Reversed or out-of-range assumption: '+key);
 return [a,b];
}
function product(...ranges){
 if(ranges.some(r=>r===null))return null;
 let lo=[1n,1n],hi=[1n,1n];
 for(const [a,b] of ranges){const corners=[mul(lo,a),mul(lo,b),mul(hi,a),mul(hi,b)];lo=min(corners);hi=max(corners);}
 return [lo,hi];
}
const diff=(a,b)=>a===null||b===null?null:[sub(a[0],b[1]),sub(a[1],b[0])];
const display=v=>v===null?null:{low:show(v[0]),high:show(v[1])};
export function computeAssessment(a){
 const keys=RANGES.map(r=>r[0]);
 need(exact(a,['ranges','feasibility','risk','depends_on_candidate_ids','basis_note'])&&exact(a.ranges,keys)&&
  FEASIBILITY.includes(a.feasibility)&&RISK.includes(a.risk)&&text(a.basis_note,2000),'Complete human-reviewed assumptions.');
 const v=Object.fromEntries(RANGES.map(([k,,lo,hi])=>[k,bounds(a.ranges[k],k,lo,hi)]));
 const hours=product(v.cases_per_month,v.eligible_share,v.net_human_minutes_saved_per_eligible_case,[[1n,60n],[1n,60n]]);
 const capacity=product(hours,v.human_capacity_value_per_hour),recurring=diff(capacity,v.incremental_operating_cost_per_month),
  year=diff(product(recurring,[[12n,1n],[12n,1n]]),v.one_time_implementation_cost);
 return {declared_assessment:a,unknown_ranges:keys.filter(k=>v[k]===null),[METRICS[0]]:display(hours),[METRICS[1]]:display(capacity),
  [METRICS[2]]:display(recurring),[METRICS[3]]:display(year)};
}
export function planBasis(spec,inv){
 need(exact(spec,['format','inventory_sha256','currency','confirm_human_reviewed_assumptions','candidates'])&&spec.format===FORMATS.worklist[0]&&
  spec.inventory_sha256===inv.inventory_sha256&&CURRENCY.test(spec.currency)&&spec.confirm_human_reviewed_assumptions===true&&
  bytes(JSON.stringify(spec))<=MAX_PLAN,'Complete exact reviewed cross-packet worklist.');
 const originals=inv.candidate_rows.filter(r=>r.status==='distinct_structurally_reviewed'),known=new Set(originals.map(r=>r.candidate_id)),
  mapped=new Map(),graph=new Map(),assessments=new Map();
 need(Array.isArray(spec.candidates)&&spec.candidates.length===originals.length,'Every distinct reviewed candidate must be retained.');
 for(const row of spec.candidates){
  need(exact(row,['candidate_id','proposal_sha256','assessment'])&&known.has(row.candidate_id)&&!mapped.has(row.candidate_id)&&
   row.proposal_sha256===originals.find(r=>r.candidate_id===row.candidate_id).proposal_sha256,'Unknown, duplicate or stale scenario candidate.');
  const a=row.assessment,ds=a===null?[]:a.depends_on_candidate_ids;
  need(Array.isArray(ds)&&ds.length<=15&&new Set(ds).size===ds.length&&ds.every(k=>known.has(k)&&k!==row.candidate_id),'Invalid declared dependency.');
  mapped.set(row.candidate_id,row);graph.set(row.candidate_id,ds.slice());assessments.set(row.candidate_id,a===null?null:computeAssessment(a));
 }
 const active=new Set(),done=new Set();
 function visit(k){need(!active.has(k),'Declared dependency cycle.');if(done.has(k))return;active.add(k);for(const d of graph.get(k))visit(d);active.delete(k);done.add(k);}
 for(const k of known)visit(k);
 const closures=new Map();for(const k of known){const found=new Set(),todo=graph.get(k).slice();while(todo.length){const d=todo.pop();if(!found.has(d)){found.add(d);todo.push(...graph.get(d));}}closures.set(k,[...found].sort());}
 return {originals,assessments,graph,closures,normalized:{...spec,candidates:originals.map(r=>mapped.get(r.candidate_id))}};
}
function eligible(a,deps,assessments){
 if(a===null)return 'unassessed';
 if(a.declared_assessment.feasibility!=='plausible')return 'feasibility_not_declared_plausible';
 if(!Object.hasOwn(RISK_ORDER,a.declared_assessment.risk))return 'risk_unknown';
 if(deps.some(d=>assessments.get(d)===null||assessments.get(d).declared_assessment.feasibility!=='plausible'))return 'dependency_not_assessed_plausible';
 if(a.unknown_ranges.length)return 'incomplete_assumption_ranges';
 return 'comparable_assumption_scenario';
}
function parseFraction(s){
 need(typeof s==='string'&&/^-?\d+(?:\/\d+)?$/.test(s)&&s.length<=100,'Invalid exact rational bound.');
 const [a,b='1']=s.split('/');return fraction(BigInt(a),BigInt(b));
}
function dominates(a,b){
 const x=a.assessment,y=b.assessment;
 const h=cmp(parseFraction(x[METRICS[0]].low),parseFraction(y[METRICS[0]].high)),
  v=cmp(parseFraction(x[METRICS[3]].low),parseFraction(y[METRICS[3]].high)),
  r=RISK_ORDER[x.declared_assessment.risk]-RISK_ORDER[y.declared_assessment.risk];
 return h>=0&&v>=0&&r<=0&&(h>0||v>0||r<0);
}
export function inspectComparison(v,inv,spec){
 const q=planBasis(spec,inv);
 need(v.inventory_sha256===inv.inventory_sha256&&hex(v.planning_input_sha256)&&v.currency===spec.currency&&v.candidate_count===inv.candidate_count&&
  v.distinct_candidate_count===inv.distinct_candidate_count&&v.assessed_count===[...q.assessments.values()].filter(x=>x!==null).length&&
  equal(v.pairwise_reference_overlap,inv.pairwise_reference_overlap)&&v.combined_portfolio_capacity_or_savings===null&&
  v.comparison_is_conditional_on_human_assumptions===true&&v.risk_is_declared_not_measured===true&&v.released_capacity_is_not_cash_savings===true&&
  v.no_deployment_recommendation===true&&Array.isArray(v.candidate_rows)&&v.candidate_rows.length===inv.candidate_rows.length,'Unexpected scenario comparison scope.');
 const rows=v.candidate_rows;
 for(const [i,r] of rows.entries()){
  const x=inv.candidate_rows[i],k=x.candidate_id,a=q.assessments.get(k)??null,deps=q.closures.get(k)??[],direct=q.graph.get(k)??[],
   state=q.graph.has(k)?eligible(a,deps,q.assessments):'exact_duplicate_not_assessed';
  need(r.candidate_id===k&&r.proposal_sha256===x.proposal_sha256&&r.packet_sha256===x.packet_sha256&&r.status===x.status&&
   r.duplicate_of_candidate_id===x.duplicate_of_candidate_id&&equal(r.assessment,a)&&equal(r.declared_direct_dependency_candidate_ids,direct)&&
   equal(r.declared_transitive_dependency_candidate_ids,deps)&&r.comparison_eligibility===state,'Exact scenario calculation or dependency differs.');
 }
 const comparable=rows.filter(r=>r.comparison_eligibility==='comparable_assumption_scenario'),relation=[],dominated=new Map(rows.map(r=>[r.candidate_id,[]]));
 for(const a of comparable)for(const b of comparable){
  if(a===b||a.declared_transitive_dependency_candidate_ids.includes(b.candidate_id)||b.declared_transitive_dependency_candidate_ids.includes(a.candidate_id))continue;
  if(dominates(a,b)){relation.push({dominant_candidate_id:a.candidate_id,other_candidate_id:b.candidate_id});dominated.get(b.candidate_id).push(a.candidate_id);}
 }
 const counts={};for(const r of rows)counts[r.comparison_eligibility]=(counts[r.comparison_eligibility]??0)+1;
 need(v.comparison_eligible_count===comparable.length&&equal(v.eligibility_counts,counts)&&equal(v.strict_interval_dominance_pairs,relation)&&
  equal(v.nondominated_candidate_ids,comparable.filter(r=>!dominated.get(r.candidate_id).length).map(r=>r.candidate_id)),'Exact conditional dominance comparison differs.');
 for(const r of rows)need(equal(r.strict_interval_dominators,dominated.get(r.candidate_id))&&r.nondominated_among_comparable_scenarios===
  (comparable.includes(r)?!dominated.get(r.candidate_id).length:null),'Unexpected scenario frontier membership.');
 return v;
}
export function inspectReconciliation(v,inv){
 need(v.inventory_sha256===inv.inventory_sha256&&hex(v.portfolio_lineage_snapshot_sha256)&&v.candidate_count===inv.candidate_count&&
  v.live_portfolio_snapshot_not_future_state===true&&v.no_new_idea_created===true&&Array.isArray(v.candidate_rows)&&v.candidate_rows.length===inv.candidate_count,
  'Unexpected saved portfolio scope.');
 const counts={};
 for(const [i,r] of v.candidate_rows.entries()){
  const x=inv.candidate_rows[i];
  need(r.candidate_id===x.candidate_id&&r.packet_sha256===x.packet_sha256&&r.proposal_sha256===x.proposal_sha256&&int(r.matching_saved_lineage_count),
   'Saved candidate lineage differs.');
  const s=r.saved_idea,state=r.mapping_status;
  if(x.status==='exact_packet_proposal_duplicate')need(state==='exact_duplicate_not_matched_independently'&&s===null,'Duplicate may not independently map.');
  else if(state==='matched')need(r.matching_saved_lineage_count===1&&s&&/^idea_[a-f0-9]{16}$/.test(s.idea_id)&&int(s.revision,1)&&
   ['idea','assessing','approved','rejected','on_hold','implemented'].includes(s.state)&&typeof s.has_assessment==='boolean'&&
   Array.isArray(s.depends_on)&&s.depends_on.every(k=>/^idea_[a-f0-9]{16}$/.test(k))&&typeof s.saved_preview_matches_retained_checkpoint==='boolean','Invalid matched saved lineage.');
  else need(s===null&&((state==='not_recorded'&&r.matching_saved_lineage_count===0)||(state==='ambiguous_saved_lineage'&&r.matching_saved_lineage_count>1)||
   (state==='lineage_conflict'&&r.matching_saved_lineage_count===1)),'Unexpected saved lineage mapping.');
  counts[state]=(counts[state]??0)+1;
 }
 need(v.matched_count===(counts.matched??0)&&equal(v.mapping_status_counts,counts),'Saved lineage mapping denominator differs.');return v;
}
export function inspectSelection(x,inv,items,key){
 const row=inv.candidate_rows.find(r=>r.candidate_id===key),item=items.find(r=>r.candidate_id===key),v=x.value;
 need(row&&item&&row.status==='distinct_structurally_reviewed'&&v.inventory_sha256===inv.inventory_sha256&&v.candidate_id===key&&
  v.checkpoint_raw_sha256===row.checkpoint_raw_sha256&&v.packet_sha256===row.packet_sha256&&v.proposal_sha256===row.proposal_sha256&&
  v.ordinary_preview_sha256===row.ordinary_preview_sha256&&v.ordinary_review_required_again===true&&v.approval_restored===false&&v.no_new_idea_created===true,
  'Exact selected candidate lineage differs.');
 const c=parseReviewedCheckpoint(x.checkpointRaw),original=parseReviewedCheckpoint(item.checkpoint_json),p=x.packet;
 need(equal(c,original)&&p?.format==='openworkgraph.ai-implementation-packet-preview.v1'&&p.packet_sha256===c.packet_sha256&&
  p.source_count===c.sources.length&&p.max_packet_bytes===c.max_bytes&&p.event_count===row.selected_event_occurrence_count&&
  p.coverage_gap_count===Object.values(row.coverage_gap_counts).reduce((a,b)=>a+b,0)&&
  p.execution_authorized===false&&p.external_model_invoked===false&&p.external_sharing_authorized===false,'Selected ordinary checkpoint or packet differs.');
 return {checkpoint:c,packet:p,receipt:v};
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';if(n.tagName==='SELECT'&&!n.hasAttribute('aria-label')&&!n.hasAttribute('aria-labelledby'))n.setAttribute('aria-label',label);l.append(n);return l;};
const input=(max,placeholder='')=>{const n=el('input');n.maxLength=max;n.placeholder=placeholder;return n;};
const area=(max,placeholder='')=>{const n=el('textarea');n.maxLength=max;n.rows=3;n.style.width='100%';n.placeholder=placeholder;return n;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
const file=()=>{const n=el('input');n.type='file';n.accept='.json,application/json';return n;};
function select(values,initial){const n=el('select');for(const [v,t] of values){const o=el('option',t);o.value=v;n.append(o);}n.value=initial;return n;}
function table(headers,rows){
 const t=el('table');t.style.width='100%';t.style.overflowWrap='anywhere';
 const h=el('thead'),hr=el('tr');for(const x of headers){const n=el('th',x);n.scope='col';hr.append(n);}h.append(hr);t.append(h);
 const body=el('tbody');for(const row of rows){const tr=el('tr');for(const x of row)tr.append(el('td',x));body.append(tr);}t.append(body);return t;
}
async function fileText(f,max){
 need(f&&int(f.size,1)&&f.size<=max,'Choose bounded exact original JSON.');
 const b=await f.arrayBuffer();need(b.byteLength===f.size,'Selected file changed.');
 const s=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(b);
 need(bytes(s)===f.size,'Original UTF-8 bytes could not be preserved.');return s;
}
function fmt(v){return v===null?'Unknown':v.low+' to '+v.high;}
export function mountCrossPacketPortfolio(host,{getState,post,lock,download,onApply,onRegistered,onOpenSaved,onStageSaved}){
 const root=el('details');root.id='owgImplementationCrossPacket';root.append(el('summary','Compare opportunities from different reviewed work samples'));
 const msg=el('p','Collect reviewed ordinary workflow checkpoints; nothing is imported into the saved portfolio automatically.');
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 const candidateId=input(64,'Opaque candidate ID'),department=input(120,'Declared department label'),checkpointFile=file(),
  addFile=button('Add retained reviewed checkpoint'),addCurrent=button('Add current reviewed ordinary proposal'),
  itemsHost=el('div'),inventoryConsent=check(),inventoryButton=button('Review exact cross-packet candidate inventory'),
  inventoryHost=el('div'),saveInventory=button('Download cross-packet candidate inventory'),
  currency=input(3,'SEK'),workButton=button('Prepare cross-packet scenario worklist'),saveWork=button('Download blank cross-packet worklist'),
  planHost=el('div'),planFile=file(),importPlan=button('Import exact reviewed cross-packet assumptions'),planConsent=check(),
  compareButton=button('Compare exact cross-packet scenarios'),savePlan=button('Download reviewed cross-packet assumptions'),
  compareHost=el('div'),saveCompare=button('Download cross-packet scenario comparison'),
  reconcileConsent=check(),reconcileButton=button('Reconcile current saved portfolio across packets'),
  reconcileHost=el('div'),saveReconcile=button('Download cross-packet portfolio reconciliation'),
  choose=select([['','Select distinct candidate']],''),
  selectConsent=check(),selectButton=button('Review exact cross-packet editor selection'),
  chosenHost=el('div'),saveSelection=button('Download cross-packet editor selection receipt'),
  applyConsent=check(),applyButton=button('Use selected cross-packet proposal in ordinary editor');
 let items=[],inv=null,work=null,drafts=[],current='',comparison=null,comparisonPlan=null,reconciliation=null,selected=null,epoch=0,busy=false,disposed=false,planningPanel=null,workspacePanel=null,advicePanel=null,registrationPanel=null,batchPlanningPanel=null,continuationPanel=null;
 const planningHost=el('div'),workspaceHost=el('div'),adviceHost=el('div'),registrationHost=el('div'),batchPlanningHost=el('div'),continuationHost=el('div');
 // Keep the select's accessible name stable as its dynamic options are rebuilt.
 choose.setAttribute('aria-label','Distinct cross-packet candidate');
 const alive=()=>!disposed&&root.isConnected,ready=()=>alive()&&!busy&&!getState().busy;
 const save=(name,x)=>download(name,'application/json',x.raw);
 function invalidateSelection(){selected=null;selectConsent.checked=applyConsent.checked=false;chosenHost.replaceChildren();}
 function invalidateComparison(){comparison=null;comparisonPlan=null;planConsent.checked=false;compareHost.replaceChildren();}
 function invalidateWork(){work=null;drafts=[];current='';planHost.replaceChildren();invalidateComparison();}
 function invalidateInventory(){epoch++;inv=null;advicePanel?.invalidate();registrationPanel?.invalidate();inventoryConsent.checked=reconcileConsent.checked=false;inventoryHost.replaceChildren();reconciliation=null;reconcileHost.replaceChildren();
  choose.replaceChildren(el('option','Select distinct candidate'));choose.firstChild.value='';invalidateSelection();invalidateWork();}
 let cachedBasis=null,cachedPacket=null,cachedRaw=null;
 function currentRaw(){
  const s=getState();
  if(s.reviewed!==cachedBasis||s.packet!==cachedPacket){
   cachedBasis=s.reviewed;cachedPacket=s.packet;
   try{cachedRaw=fromCurrent(s);}catch{cachedRaw=null;}
  }
  return cachedRaw;
 }
 function validNew(){return ID.test(candidateId.value.trim())&&text(department.value,120)&&!items.some(x=>x.candidate_id===candidateId.value.trim())&&items.length<16;}
 function draftSpec(){
  need(work,'Prepare exact scenario worklist.');
  const value={...work.value,confirm_human_reviewed_assumptions:true,candidates:drafts.map(r=>({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,
   assessment:r.enabled?{ranges:Object.fromEntries(RANGES.map(([k])=>{
    const a=r.ranges[k];need((!a[0]&&!a[1])||(a[0]&&a[1]),'Supply both bounds or neither: '+k);return [k,a[0]?[a[0],a[1]]:null];
   })),feasibility:r.feasibility,risk:r.risk,depends_on_candidate_ids:r.deps.split(/[\s,]+/).filter(Boolean),basis_note:r.note}:null}))};
  return planBasis(value,inv.value).normalized;
 }
 function refresh(){
  if(!alive())return;const ok=ready();
  candidateId.disabled=department.disabled=checkpointFile.disabled=!ok||items.length>=16;
  addFile.disabled=!ok||!validNew()||!checkpointFile.files?.[0];addCurrent.disabled=!ok||!validNew()||!currentRaw();
  for(const n of itemsHost.querySelectorAll('button'))n.disabled=!ok||n.dataset.disabled==='true';
  let can=false;try{validateItems(items);can=true;}catch{}
  inventoryConsent.disabled=!ok||!can;inventoryButton.disabled=inventoryConsent.disabled||!inventoryConsent.checked;saveInventory.disabled=!ok||!inv;
  currency.disabled=!ok||!inv;workButton.disabled=!ok||!inv||!CURRENCY.test(currency.value.trim());saveWork.disabled=!ok||!work;
  for(const n of planHost.querySelectorAll('input,textarea,select,button'))n.disabled=!ok||n.dataset.disabled==='true';
  planFile.disabled=!ok||!work;importPlan.disabled=!ok||!work||!planFile.files?.[0];
  let valid=false;try{draftSpec();valid=true;}catch{}
  planConsent.disabled=!ok||!work||!valid;compareButton.disabled=planConsent.disabled||!planConsent.checked;
  savePlan.disabled=saveCompare.disabled=!ok||!comparison;
  reconcileConsent.disabled=!ok||!inv;reconcileButton.disabled=reconcileConsent.disabled||!reconcileConsent.checked;saveReconcile.disabled=!ok||!reconciliation;
  choose.disabled=selectConsent.disabled=!ok||!inv;selectButton.disabled=selectConsent.disabled||!choose.value||!selectConsent.checked;
  saveSelection.disabled=!ok||!selected;applyConsent.disabled=!ok||!selected;
  applyButton.disabled=applyConsent.disabled||!applyConsent.checked||typeof onApply!=='function';planningPanel?.refresh();workspacePanel?.refresh();advicePanel?.refresh();registrationPanel?.refresh();batchPlanningPanel?.refresh();continuationPanel?.refresh();
 }
 function add(raw){
  const next=[...items,{candidate_id:candidateId.value.trim(),department_label:department.value,checkpoint_json:raw}];validateItems(next);
  items=next;candidateId.value='';checkpointFile.value='';invalidateInventory();drawItems();refresh();
  msg.textContent='Private reviewed checkpoint retained locally in this intake. Review the exact inventory before planning.';
 }
 function drawItems(){
  itemsHost.replaceChildren(el('p',items.length+' retained candidate checkpoints · '+items.reduce((n,r)=>n+bytes(r.checkpoint_json),0)+' original bytes.'));
  for(const [i,r] of items.entries()){
   const c=parseReviewedCheckpoint(r.checkpoint_json),box=el('div'),remove=button('Remove candidate '+r.candidate_id),
    up=button('Move '+r.candidate_id+' earlier'),down=button('Move '+r.candidate_id+' later');
   up.dataset.disabled=String(i===0);down.dataset.disabled=String(i===items.length-1);
   const move=d=>{if(!ready()||i+d<0||i+d>=items.length)return;[items[i],items[i+d]]=[items[i+d],items[i]];invalidateInventory();drawItems();refresh();};
   up.onclick=()=>move(-1);down.onclick=()=>move(1);remove.onclick=()=>{if(!ready())return;items.splice(i,1);invalidateInventory();drawItems();refresh();};
   box.append(el('p',r.candidate_id+' · '+r.department_label+' · '+c.draft.title+' · packet '+c.packet_sha256),up,down,remove);itemsHost.append(box);
  }
 }
 candidateId.oninput=department.oninput=checkpointFile.onchange=refresh;
 inventoryConsent.onchange=planConsent.onchange=reconcileConsent.onchange=selectConsent.onchange=applyConsent.onchange=refresh;
 currency.oninput=()=>{epoch++;invalidateWork();refresh();};
 choose.onchange=()=>{epoch++;invalidateSelection();refresh();};
 planFile.onchange=refresh;
 addCurrent.onclick=()=>{if(addCurrent.disabled)return;try{add(currentRaw());}catch(e){msg.textContent=e.message;}};
 addFile.onclick=async()=>{
  if(addFile.disabled)return;const f=checkpointFile.files[0],ticket=epoch;busy=true;lock(true);refresh();
  try{const raw=await fileText(f,MAX_CHECKPOINT);parseReviewedCheckpoint(raw);if(alive()&&epoch===ticket&&checkpointFile.files[0]===f)add(raw);}
  catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Reviewed checkpoint refused.';}
  finally{busy=false;lock(false);refresh();}
 };
 async function request(op,payload){
  need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Cross-packet request exceeds local encoded budget.');
  return inspectResponse(await post('/v1/ai-opportunity-handoff/cross-packet-'+op,payload),op);
 }
 const payload=()=>({items:items.map(x=>({...x})),confirmed:true});
 const pinned=()=>({...payload(),expected_inventory_sha256:inv.value.inventory_sha256});
 function drawInventory(v){
  inventoryHost.replaceChildren(el('p',v.distinct_candidate_count+' distinct candidates of '+v.candidate_count+' retained · '+v.distinct_packet_count+' exact packets · '+v.declared_department_count+' declared departments.'),
   el('p','Inventory SHA-256: '+v.inventory_sha256),
   table(['Candidate / department','Structural status','Events / cited','Unresolved questions','Coverage gaps'],
    v.candidate_rows.map(r=>[r.candidate_id+' / '+r.department_label+' · '+r.human_entered_title,words(r.status),r.selected_event_occurrence_count+' / '+r.distinct_scoped_cited_event_count,
     r.unresolved_question_count,Object.values(r.coverage_gap_counts).reduce((a,b)=>a+b,0)])),
   el('p','Repeated source and event references are collision hints, not proof of shared cases. Zero overlap does not establish independent workloads.'),
   table(['Pair','Same packet','Shared source digests','Shared reported execution refs','Shared reported event pairs','Different payload sets','Shared cited pairs'],
    v.pairwise_reference_overlap.map(r=>[r.left_candidate_id+' / '+r.right_candidate_id,r.same_exact_packet?'Yes':'No',r.shared_canonical_source_digest_count,
     r.shared_reported_execution_reference_count,r.shared_reported_event_reference_pair_count,r.different_selected_payload_set_reference_pair_count,r.shared_cited_reported_reference_pair_count])));
  choose.replaceChildren();for(const [k,t] of [['','Select distinct candidate'],...v.candidate_rows.filter(r=>r.status==='distinct_structurally_reviewed').map(r=>[r.candidate_id,r.candidate_id+' · '+r.human_entered_title])]){
   const o=el('option',t);o.value=k;choose.append(o);
  }
 }
 inventoryButton.onclick=async()=>{
  if(inventoryButton.disabled)return;const req=payload(),ticket=++epoch;busy=true;lock(true);refresh();
  try{
   const x=await request('inventory',req);inspectInventory(x.value,req.items);
   if(!alive()||epoch!==ticket||!inventoryConsent.checked)return;
   invalidateWork();invalidateSelection();reconciliation=null;reconcileHost.replaceChildren();inv=x;drawInventory(x.value);
   msg.textContent='Exact independent packet review inventory prepared; no new idea created.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Cross-packet inventory refused.';}
  finally{busy=false;inventoryConsent.checked=false;lock(false);refresh();}
 };
 saveInventory.onclick=()=>{if(!saveInventory.disabled)save('owg-cross-packet-inventory.json',inv);};
 function blank(r){
  return {...r,enabled:false,ranges:Object.fromEntries(RANGES.map(([k])=>[k,['','']])),feasibility:'unknown',risk:'unknown',deps:'',note:''};
 }
 function draftsFrom(spec){
  return spec.candidates.map(r=>{const x=blank(r),a=r.assessment;if(a){x.enabled=true;x.feasibility=a.feasibility;x.risk=a.risk;x.deps=a.depends_on_candidate_ids.join('\n');x.note=a.basis_note;
   for(const [k] of RANGES)x.ranges[k]=a.ranges[k]??['',''];}return x;});
 }
 function installUnconfirmedDraft(spec){
  need(inv&&spec?.confirm_human_reviewed_assumptions===false,'Select exact unconfirmed model assumptions for this inventory.');
  const normalized=planBasis({...spec,confirm_human_reviewed_assumptions:true},inv.value).normalized;
  const blankWork={...spec,candidates:normalized.candidates.map(r=>({...r,assessment:null}))};
  inspectWorklist(blankWork,inv.value,spec.currency);
  epoch++;invalidateWork();currency.value=spec.currency;work={value:blankWork,raw:JSON.stringify(blankWork,null,2)};
  drafts=draftsFrom(normalized);current=drafts[0]?.candidate_id??'';drawPlan();planConsent.checked=false;
  msg.textContent='Unconfirmed external AI assumptions installed. Review each assumption before confirming ordinary scenario comparison.';refresh();
 }
 function restoreWorkspace(v){
  need(v?.workspace?.current_portfolio_snapshot_restored===false&&v.workspace.final_confirmation_restored===false&&v.workspace.editor_selection_restored===false,
   'Exact private workspace replay required.');
  validateItems(v.items);inspectInventory(v.inventory.value,v.items);
  let normalized=null,blankWork=null;
  if(v.comparison){
   inspectComparison(v.comparison.value,v.inventory.value,v.comparisonPlan);
   normalized=planBasis(v.comparisonPlan,v.inventory.value).normalized;
   blankWork={...normalized,confirm_human_reviewed_assumptions:false,candidates:normalized.candidates.map(r=>({...r,assessment:null}))};
   inspectWorklist(blankWork,v.inventory.value,normalized.currency);
  }
  // Validate all retained original inputs before replacing local workspace.
  // Never touch the ordinary editor, or install a saved portfolio snapshot.
  invalidateInventory();items=v.items.map(r=>({...r}));drawItems();inv=v.inventory;drawInventory(inv.value);
  currency.value='';candidateId.value='';department.value='';checkpointFile.value='';planFile.value='';
  if(normalized){
   currency.value=normalized.currency;work={value:blankWork,raw:JSON.stringify(blankWork,null,2)};
   drafts=draftsFrom(normalized);current=drafts[0]?.candidate_id??'';drawPlan();
   comparison=v.comparison;comparisonPlan=normalized;drawComparison(comparison.value);
  }
  inventoryConsent.checked=planConsent.checked=reconcileConsent.checked=selectConsent.checked=applyConsent.checked=false;
  msg.textContent='Private cross-packet workspace restored. Reconcile current saved ideas again; ordinary editor unchanged.';refresh();
 }
 function edit(){epoch++;invalidateComparison();refresh();}
 function drawPlan(){
  planHost.replaceChildren();if(!work)return;
  const r=drafts.find(x=>x.candidate_id===current);
  const selector=select(drafts.map(x=>[x.candidate_id,x.candidate_id+(x.enabled?' (assessed)':' (unassessed)')]),current);
  selector.onchange=()=>{current=selector.value;drawPlan();refresh();};
  planHost.append(field('Choose cross-packet scenario candidate',selector));
  if(!r)return;
  const enabled=check();enabled.checked=r.enabled;
  const box=el('fieldset');box.append(el('legend',r.candidate_id),field('Assess selected cross-packet candidate',enabled));
  enabled.onchange=()=>{r.enabled=enabled.checked;edit();drawPlan();refresh();};
  for(const [key,label] of RANGES){
   const lo=input(20,'Unknown'),hi=input(20,'Unknown');lo.value=r.ranges[key][0];hi.value=r.ranges[key][1];
   lo.dataset.disabled=hi.dataset.disabled=String(!r.enabled);
   lo.oninput=()=>{r.ranges[key][0]=lo.value.trim();edit();};hi.oninput=()=>{r.ranges[key][1]=hi.value.trim();edit();};
   box.append(field(label+' — low',lo),field(label+' — high',hi));
  }
  const feasibility=select(FEASIBILITY.map(x=>[x,words(x)]),r.feasibility),risk=select(RISK.map(x=>[x,words(x)]),r.risk),
   deps=area(1000,'Declared prerequisite candidate IDs'),note=area(2000,'Human-reviewed basis, uncertainty, source and cost assumptions');
  deps.value=r.deps;note.value=r.note;
  for(const n of [feasibility,risk,deps,note])n.dataset.disabled=String(!r.enabled);
  feasibility.onchange=()=>{r.feasibility=feasibility.value;edit();};risk.onchange=()=>{r.risk=risk.value;edit();};
  deps.oninput=()=>{r.deps=deps.value;edit();};note.oninput=()=>{r.note=note.value;edit();};
  box.append(field('Declared feasibility',feasibility),field('Declared risk',risk),field('Declared dependency candidate IDs',deps),field('Reviewed scenario basis and unknowns',note));
  planHost.append(box,el('p',drafts.filter(x=>x.enabled).length+' assessed of '+drafts.length+' distinct candidates. Unassessed candidates stay in the comparison.'));
 }
 workButton.onclick=async()=>{
  if(workButton.disabled)return;const ticket=++epoch,c=currency.value.trim(),i=inv;busy=true;lock(true);refresh();
  try{
   const x=await request('worklist',{...pinned(),currency:c});inspectWorklist(x.value,i.value,c);
   if(!alive()||epoch!==ticket||inv!==i)return;
   invalidateWork();work=x;drafts=x.value.candidates.map(blank);current=drafts[0]?.candidate_id??'';drawPlan();msg.textContent='Exact cross-packet scenario worklist prepared. Enter human-reviewed ranges or retain unknowns.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Cross-packet worklist refused.';}
  finally{busy=false;lock(false);refresh();}
 };
 saveWork.onclick=()=>{if(!saveWork.disabled)save('owg-cross-packet-worklist.json',work);};
 importPlan.onclick=async()=>{
  if(importPlan.disabled)return;const f=planFile.files[0],ticket=epoch,w=work,i=inv;busy=true;lock(true);refresh();
  try{
   const raw=await fileText(f,MAX_PLAN),spec=JSON.parse(raw);need(spec.currency===w.value.currency,'Imported assumptions use a different currency.');
   const v=planBasis(spec,i.value).normalized;
   if(!alive()||epoch!==ticket||work!==w||inv!==i)return;
   drafts=draftsFrom(v);
   current=drafts[0]?.candidate_id??'';edit();drawPlan();msg.textContent='Exact assumptions imported; review and confirm again before scenario comparison.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Cross-packet assumptions refused.';}
  finally{busy=false;lock(false);refresh();}
 };
 function drawComparison(v){
  compareHost.replaceChildren(el('p','Comparison SHA-256: '+v.comparison_sha256+' · '+v.comparison_eligible_count+' comparable conditional scenarios.'),
   table(['Candidate','Eligibility','Net hours/month','Capacity less incremental costs (first year '+v.currency+')','Declared risk','Declared prerequisites','Strict interval dominators'],
    v.candidate_rows.map(r=>[r.candidate_id,words(r.comparison_eligibility),fmt(r.assessment?.[METRICS[0]]??null),fmt(r.assessment?.[METRICS[3]]??null),
     r.assessment?.declared_assessment.risk??'Unknown',r.declared_transitive_dependency_candidate_ids.join(', ')||'None declared',r.strict_interval_dominators.join(', ')||'None'])),
   el('p','Nondominated among comparable conditional assumptions: '+(v.nondominated_candidate_ids.join(', ')||'none')+'.'),
   el('p',v.combined_portfolio_reason+' No combined savings, approval, measured risk or deployment recommendation.'));
 }
 compareButton.onclick=async()=>{
  if(compareButton.disabled)return;const ticket=++epoch,i=inv,s=draftSpec();busy=true;lock(true);refresh();
  try{
   const x=await request('compare',{...pinned(),worklist_json:JSON.stringify(s)});inspectComparison(x.value,i.value,s);
   if(!alive()||epoch!==ticket||inv!==i||!planConsent.checked)return;
   comparison=x;comparisonPlan=s;drawComparison(x.value);msg.textContent='Cross-packet conditional scenarios compared using exact rational interval arithmetic. No deployment decision inferred.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Cross-packet scenario comparison refused.';}
  finally{busy=false;planConsent.checked=false;lock(false);refresh();}
 };
 savePlan.onclick=()=>{if(!savePlan.disabled)download('owg-cross-packet-reviewed-assumptions.json','application/json',JSON.stringify(comparisonPlan,null,2));};
 saveCompare.onclick=()=>{if(!saveCompare.disabled)save('owg-cross-packet-comparison.json',comparison);};
 reconcileButton.onclick=async()=>{
  if(reconcileButton.disabled)return;const ticket=++epoch,i=inv;busy=true;lock(true);refresh();
  try{
   const x=await request('reconcile',pinned());inspectReconciliation(x.value,i.value);
   if(!alive()||epoch!==ticket||inv!==i||!reconcileConsent.checked)return;
   reconciliation=x;reconcileHost.replaceChildren(el('p',x.value.matched_count+' exact saved lineage matches. This is a current read-only snapshot.'),
    table(['Candidate','Mapping status','Saved idea','Saved revision','State','Exact retained ordinary preview'],
     x.value.candidate_rows.map(r=>[r.candidate_id,words(r.mapping_status),r.saved_idea?.idea_id??'None',r.saved_idea?.revision??'—',
      r.saved_idea?.state??'—',r.saved_idea?r.saved_idea.saved_preview_matches_retained_checkpoint?'Matches':'Different entered details':'—'])));
   msg.textContent='Current saved portfolio reconciled. No saved record changed.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Saved portfolio reconciliation refused.';}
  finally{busy=false;reconcileConsent.checked=false;lock(false);refresh();}
 };
 saveReconcile.onclick=()=>{if(!saveReconcile.disabled)save('owg-cross-packet-saved-portfolio.json',reconciliation);};
 selectButton.onclick=async()=>{
  if(selectButton.disabled)return;const ticket=++epoch,i=inv,key=choose.value;busy=true;lock(true);refresh();
  try{
   const x=await request('select',{...pinned(),candidate_id:key});const verified=inspectSelection(x,i.value,items,key);
   if(!alive()||epoch!==ticket||inv!==i||choose.value!==key||!selectConsent.checked)return;
   selected={...x,verified};chosenHost.replaceChildren(el('p','Exact selection SHA-256: '+x.value.selection_sha256),el('p',verified.checkpoint.draft.title+' · '+verified.packet.event_count+' selected event occurrences. Review the exact ordinary proposal again before any idea or skill creation.'));
   msg.textContent='Exact candidate selected for possible ordinary editor replacement. No input changed yet.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Exact cross-packet selection refused.';}
  finally{busy=false;selectConsent.checked=false;lock(false);refresh();}
 };
 saveSelection.onclick=()=>{if(!saveSelection.disabled)save('owg-cross-packet-editor-selection.json',selected);};
 applyButton.onclick=()=>{
  if(applyButton.disabled)return;
  try{onApply(selected.verified);applyConsent.checked=false;msg.textContent='Selected checkpoint installed in ordinary editor; review again. No approval or saved idea was created.';}
  catch(e){msg.textContent=e.message||'Ordinary editor replacement refused.';}refresh();
 };
 drawItems();
 root.append(el('p','Combine exact independently reviewed work samples across departments. Check reported source-reference overlap and compare declared economics without silently summing overlapping workloads. Private checkpoint files may contain sensitive company data; retain locally.'),
  field('Cross-packet candidate ID',candidateId),field('Declared candidate department label',department),field('Reviewed ordinary workflow checkpoint JSON',checkpointFile),
  addFile,addCurrent,itemsHost,field('I explicitly review every retained cross-packet checkpoint locally.',inventoryConsent),inventoryButton,inventoryHost,saveInventory,
  el('h4','Compare declared scenarios'),field('Cross-packet scenario currency',currency),workButton,saveWork,planHost,
  adviceHost,field('Exact reviewed cross-packet assumption JSON',planFile),importPlan,
  field('I reviewed all declared scenario assumptions and uncertainties.',planConsent),compareButton,compareHost,savePlan,saveCompare,
  el('h4','Reconcile current saved ideas'),field('I explicitly inspect the current saved portfolio for matching lineage.',reconcileConsent),reconcileButton,reconcileHost,saveReconcile,
  registrationHost,planningHost,batchPlanningHost,continuationHost,el('h4','Continue one exact opportunity'),field('Distinct cross-packet candidate',choose),
  field('I explicitly select this candidate for ordinary editor review.',selectConsent),selectButton,chosenHost,saveSelection,
  field('I explicitly replace the ordinary evidence and proposal inputs; no approval transfers.',applyConsent),applyButton,workspaceHost,msg);
 host.append(root);refresh();
 import('/ai-implementation-cross-packet-planning.js').then(module=>{
  if(!alive())return;
  planningPanel=module.mountCrossPacketPlanning(planningHost,{
   getBasis:()=>inv&&comparison&&comparisonPlan&&reconciliation?{items:items.slice(),inventorySha256:inv.value.inventory_sha256,
    comparison:comparison.value,reconciliation:reconciliation.value,worklistJson:JSON.stringify(comparisonPlan)}:null,
   getBusy:()=>busy||getState().busy,post,lock,download,
   onSaved:()=>{reconciliation=null;reconcileHost.replaceChildren();msg.textContent='Existing idea planning saved. Reconcile the current saved portfolio again.';refresh();},
   onStale:()=>{reconciliation=null;reconcileHost.replaceChildren();refresh();}
  });refresh();
 }).catch(()=>{planningHost.textContent='Cross-packet planning write unavailable; the ordinary portfolio planning controls remain available.';});
 Promise.all([import('/ai-implementation-cross-packet-planning.js'),import('/ai-implementation-cross-packet-batch-planning.js')]).then(([single,module])=>{
  if(!alive())return;
  batchPlanningPanel=module.mountBatchPlanning(batchPlanningHost,{
   single,getBasis:()=>inv&&comparison&&comparisonPlan&&reconciliation?{items:items.slice(),inventorySha256:inv.value.inventory_sha256,
    comparison:comparison.value,reconciliation:reconciliation.value,worklistJson:JSON.stringify(comparisonPlan)}:null,
   getBusy:()=>busy||getState().busy,post,lock,download,
   onSaved:()=>{reconciliation=null;reconcileHost.replaceChildren();msg.textContent='Selected planning saved atomically. Reconcile current saved ideas again.';refresh();},
   onStale:()=>{reconciliation=null;reconcileHost.replaceChildren();refresh();}
  });refresh();
 }).catch(()=>{batchPlanningHost.textContent='Atomic planning unavailable; single-idea planning remains available.';});
 import('/ai-implementation-cross-packet-continue.js').then(module=>{
  if(!alive())return;
  continuationPanel=module.mountCrossPacketContinuation(continuationHost,{
   core:{inspectSelection},getBasis:()=>inv&&reconciliation?{items:items.slice(),inventory:inv.value,reconciliation:reconciliation.value}:null,
   getBusy:()=>busy||getState().busy,post,lock,download,onOpenSaved,onStageSaved,
   onStale:()=>{reconciliation=null;reconcileHost.replaceChildren();refresh();}
  });refresh();
 }).catch(()=>{continuationHost.textContent='Saved opportunity continuation unavailable; ordinary portfolio and shadow controls remain available.';});
 const core={RANGES,parseReviewedCheckpoint,validateItems,inspectInventory,inspectComparison,planBasis};
 import('/ai-implementation-cross-packet-workspace.js').then(module=>{
  if(!alive())return;
  workspacePanel=module.mountCrossPacketWorkspace(workspaceHost,{core,getState:()=>({items:items.slice(),inventory:inv?.value??null,
   comparison:comparison?.value??null,comparisonPlan}),getBusy:()=>busy||getState().busy,post,lock,download,onRestore:restoreWorkspace});refresh();
 }).catch(()=>{workspaceHost.textContent='Private workspace unavailable; retain the individual original checkpoints.';});
 import('/ai-implementation-cross-packet-advice.js').then(module=>{
  if(!alive())return;
  advicePanel=module.mountCrossPacketAdvice(adviceHost,{core,getBasis:()=>inv?{items:items.slice(),inventory:inv.value}:null,
   getBusy:()=>busy||getState().busy,post,lock,download,onApply:installUnconfirmedDraft});refresh();
 }).catch(()=>{adviceHost.textContent='External advice handoff unavailable; ordinary scenario editing remains available.';});
 import('/ai-implementation-cross-packet-registration.js').then(module=>{
  if(!alive())return;
  registrationPanel=module.mountCrossPacketRegistration(registrationHost,{core,getBasis:()=>inv&&reconciliation?{items:items.slice(),
   inventory:inv.value,reconciliation:reconciliation.value}:null,getBusy:()=>busy||getState().busy,post,lock,download,
   onSaved:async value=>{reconciliation=null;reconcileHost.replaceChildren();msg.textContent='Selected unassessed ideas registered. Reconcile current saved portfolio again.';refresh();
    if(typeof onRegistered==='function')await onRegistered(value.created_rows);},
   onStale:()=>{reconciliation=null;reconcileHost.replaceChildren();refresh();}
  });refresh();
 }).catch(()=>{registrationHost.textContent='Atomic registration unavailable; existing individual proposal creation remains available.';});
 return {refresh,clear(){disposed=true;epoch++;items=[];drafts=[];planningPanel?.clear();workspacePanel?.clear();advicePanel?.clear();registrationPanel?.clear();batchPlanningPanel?.clear();continuationPanel?.clear();root.replaceChildren();}};
}
