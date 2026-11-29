/* Exact structural proposal changes, never semantic similarity or policy inference.
 * Keep duplicate occurrences, ordering, source citation membership and explicit
 * review decisions. The original structural review remains the authority for
 * scoped references; this layer does not grant authorization.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as R from './implementation_delivery_joint_revision.js';

export const DIFF='openworkgraph.ai-implementation-revision-detailed-diff.v1';
export const DECISION='openworkgraph.ai-implementation-revision-disposition.v1';
export const SECTIONS=Object.freeze(['outcome','steps','exceptions','questions','execution_options','approval_requirements']);
export const KINDS=Object.freeze(['unchanged','moved','removed','added']);
export const REVIEW_AREAS=Object.freeze(['goal_and_scope','workflow_steps','exceptions_and_escalation','unresolved_questions',
 'tools_and_execution_environment','approval_requirements','evidence_citations']);
export const DISPOSITIONS=Object.freeze(['reviewed_for_ordinary_review','needs_more_evidence','needs_policy_review','needs_revision','reject_candidate']);
export const REMOVAL_DISPOSITIONS=Object.freeze(['addressed_in_candidate','retain_requirement_in_next_revision','requires_independent_review','reject_candidate']);
const MAX_ITEMS=100,MAX_MINUTE=1000000000,MAX_DIFF_BYTES=4*1024*1024,MAX_DECISION_BYTES=2*1024*1024;
const MAX_FINDINGS=1000,MAX_REFS=4000;
const enc=new TextEncoder();
const flags=()=>({semantic_equivalence_verified:false,policy_preservation_verified:false,source_truth_verified:false,
 source_authenticity_verified:false,actual_context_use_by_ai_verified:false,causal_improvement_verified:false,
 business_outcome_verified:false,execution_authorized:false,deployment_verified:false,portfolio_written:false,
 external_ai_invoked:false,external_sharing_authorized:false,company_approval_granted:false,workflow_replaced:false,
 human_review_required:true,declared_time_only:true});
const sortStrings=v=>[...v].sort((a,b)=>a<b?-1:a>b?1:0);
const bytes=v=>enc.encode(canonical(v)).byteLength;
function bounded(v,max,label){need(bytes(v)<=max,label+' exceeds local byte budget.');}
function sectionRows(p,k){
 const a=k==='outcome'?[p.outcome]:p[k];
 need(Array.isArray(a)&&a.length<=MAX_ITEMS,'Invalid bounded proposal section.');return a;
}
function refs(row){return row&&typeof row==='object'&&Array.isArray(row.evidence_refs)?row.evidence_refs:[];}
function tools(row){return row&&typeof row==='object'&&Array.isArray(row.required_tools)?row.required_tools:[];}
function multiset(v){
 const m=new Map();for(const x of v){const k=canonical(x),r=m.get(k);if(r)r.count++;else m.set(k,{value:x,count:1});}return m;
}
function countDelta(before,after){
 const a=multiset(before),b=multiset(after),keys=sortStrings(new Set([...a.keys(),...b.keys()]));
 return keys.map(k=>({value:(a.get(k)??b.get(k)).value,before_count:a.get(k)?.count??0,after_count:b.get(k)?.count??0}))
  .map(x=>({...x,count_change:x.after_count-x.before_count}));
}
/* Exact LCS anchor pairs. Stable tie-break: advance earlier side first.
 * Remaining exact matches are paired by occurrence order and classified as
 * moved (relative order, not absolute row-index displacement).
 * Unmatched rows are not paired by text similarity or position.
 */
export function exactOccurrenceAlignment(before,after){
 need(Array.isArray(before)&&Array.isArray(after)&&before.length<=MAX_ITEMS&&after.length<=MAX_ITEMS,'Invalid bounded alignment input.');
 const a=before.map(canonical),b=after.map(canonical),n=a.length,m=b.length;
 const dp=Array.from({length:n+1},()=>new Uint16Array(m+1));
 for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)
  dp[i][j]=a[i]===b[j]?1+dp[i+1][j+1]:Math.max(dp[i+1][j],dp[i][j+1]);
 let i=0,j=0;const pairs=[],usedA=new Set(),usedB=new Set();
 function pair(x,y,kind){pairs.push({kind,before_index:x,after_index:y});usedA.add(x);usedB.add(y);}
 while(i<n&&j<m){
  if(a[i]===b[j]){pair(i,j,'unchanged');i++;j++;}
  else if(dp[i+1][j]>=dp[i][j+1])i++;
  else j++;
 }
 const remaining=new Map();
 for(j=0;j<m;j++)if(!usedB.has(j)){
  if(!remaining.has(b[j]))remaining.set(b[j],[]);
  remaining.get(b[j]).push(j);
 }
 for(i=0;i<n;i++)if(!usedA.has(i)){
  const q=remaining.get(a[i]);if(q?.length)pair(i,q.shift(),'moved');
 }
 for(i=0;i<n;i++)if(!usedA.has(i))pairs.push({kind:'removed',before_index:i,after_index:null});
 for(j=0;j<m;j++)if(!usedB.has(j))pairs.push({kind:'added',before_index:null,after_index:j});
 return pairs.sort((x,y)=>(x.before_index??n+x.after_index)-(y.before_index??n+y.after_index));
}
const areaBySection=Object.freeze({outcome:'goal_and_scope',steps:'workflow_steps',exceptions:'exceptions_and_escalation',
 questions:'unresolved_questions',execution_options:'tools_and_execution_environment',approval_requirements:'approval_requirements'});
function hasText(row){return typeof row==='string'||typeof row?.text==='string'||typeof row?.description==='string';}
function rowText(row){if(typeof row==='string')return row;return row?.text??row?.description??'';}
function validateProposalRows(p){
 need(p&&typeof p==='object','Invalid proposal.');
 for(const k of SECTIONS)for(const row of sectionRows(p,k)){
  need(hasText(row)&&rowText(row).trim().length>0,'Missing proposal row text.');
  if(k!=='questions'&&k!=='approval_requirements'){
   need(Array.isArray(row.evidence_refs)&&row.evidence_refs.length<=30&&row.evidence_refs.every(x=>typeof x==='string'),
    'Invalid bounded proposal citation list.');
   need(new Set(row.evidence_refs).size===row.evidence_refs.length,'Duplicate proposal row citation.');
  }
  if(k==='execution_options')need(Array.isArray(row.required_tools)&&row.required_tools.length<=30&&row.required_tools.every(x=>typeof x==='string'),
    'Invalid bounded tool inventory.');
 }
}
async function sectionDiff(p,q,k){
 const a=sectionRows(p,k),b=sectionRows(q,k),alignment=exactOccurrenceAlignment(a,b);
 const rows=[];
 for(const x of alignment){
  const before=x.before_index===null?null:a[x.before_index],after=x.after_index===null?null:b[x.after_index];
  const before_sha256=before===null?null:await digest(before),after_sha256=after===null?null:await digest(after);
  const identity={section:k,...x,before_sha256,after_sha256};
  const finding_sha256=await digest(identity);
  rows.push({...identity,finding_sha256,before,after,review_area:areaBySection[k],
   exact_same_content:x.kind==='unchanged'||x.kind==='moved',
   requires_removed_requirement_disposition:x.kind==='removed'&&(k==='questions'||k==='approval_requirements'),
   citation_counts:countDelta(refs(before),refs(after)),tool_counts:countDelta(tools(before),tools(after))});
 }
 const counts=Object.fromEntries(KINDS.map(k=>[k,rows.filter(x=>x.kind===k).length]));
 need(counts.unchanged+counts.moved+counts.removed===a.length&&counts.unchanged+counts.moved+counts.added===b.length,'Alignment denominator mismatch.');
 return {section:k,before_count:a.length,after_count:b.length,counts,rows};
}
function citations(p){
 const m=new Map();
 for(const k of SECTIONS)for(const [row_index,row] of sectionRows(p,k).entries())for(const ref of refs(row)){
  if(!m.has(ref))m.set(ref,[]);
  m.get(ref).push({section:k,row_index});
 }
 need(m.size<=MAX_REFS,'Proposal citation population exceeds budget.');return m;
}
function citationProjection(p,q){
 const a=citations(p),b=citations(q),keys=sortStrings(new Set([...a.keys(),...b.keys()]));
 need(keys.length<=MAX_REFS,'Combined citation population exceeds budget.');
 return keys.map(ref=>{
  const before=a.get(ref)??[],after=b.get(ref)??[];
  return {ref,before_occurrence_count:before.length,after_occurrence_count:after.length,
   before_positions:before,after_positions:after,state:!before.length?'newly_cited':!after.length?'no_longer_cited':'retained_citation',
   changed_occurrence_count:after.length-before.length};
 });
}
function toolProjection(p,q){
 const before=p.execution_options.flatMap(o=>o.required_tools),after=q.execution_options.flatMap(o=>o.required_tools);
 return countDelta(before,after).map(r=>({tool:r.value,before_count:r.before_count,after_count:r.after_count,count_change:r.count_change,
  state:!r.before_count?'newly_requested':!r.after_count?'no_longer_requested':'retained_label'}));
}
function environmentProjection(p,q){
 return countDelta(p.execution_options.map(x=>x.environment),q.execution_options.map(x=>x.environment))
  .map(r=>({environment:r.value,before_count:r.before_count,after_count:r.after_count,count_change:r.count_change}));
}
function summarizeAreas(sections,citations,tools,envs){
 const by=Object.fromEntries(REVIEW_AREAS.map(k=>[k,{area:k,changed_occurrences:0,requires_review:false}]));
 for(const s of sections){
  const n=s.counts.added+s.counts.removed+s.counts.moved,area=by[areaBySection[s.section]];
  area.changed_occurrences=n;area.requires_review=n>0;
 }
 const n=citations.filter(r=>r.state!=='retained_citation'||r.changed_occurrence_count!==0||
  !equal(r.before_positions,r.after_positions)).length;
 by.evidence_citations.changed_occurrences=n;by.evidence_citations.requires_review=n>0;
 // An unchanged label does not prove a tool is authorized or available.
 by.tools_and_execution_environment.tool_label_changes=tools.filter(r=>r.count_change!==0).length;
 by.tools_and_execution_environment.environment_label_changes=envs.filter(r=>r.count_change!==0).length;
 return REVIEW_AREAS.map(k=>by[k]);
}
async function rebuildDelta(b,packet,context,contextPin,handoff,handoffPin,raw,response,delta,deltaPin){
 await verify(delta,deltaPin,R.DELTA,'revision_review_sha256');
 const rebuilt=await R.makeJointRevisionDelta(b,packet,context,contextPin,handoff,handoffPin,raw,response,true);
 need(equal(delta,rebuilt),'Structural revision review differs from exact original preview and proposal.');
 return R.inspectRevisionCandidate(raw,b,packet);
}
export async function makeDetailedRevisionDiff(b,packet,context,contextPin,handoff,handoffPin,raw,response,delta,deltaPin,confirmed){
 need(confirmed===true,'Explicit detailed original proposal comparison required.');
 const {original,proposed}=await rebuildDelta(b,packet,context,contextPin,handoff,handoffPin,raw,response,delta,deltaPin);
 validateProposalRows(original);validateProposalRows(proposed);
 const sections=await Promise.all(SECTIONS.map(k=>sectionDiff(original,proposed,k)));
 const changed=sections.flatMap(s=>s.rows.filter(r=>r.kind!=='unchanged'));
 need(changed.length<=MAX_FINDINGS,'Detailed change inventory exceeds budget.');
 const citation_rows=citationProjection(original,proposed),tool_rows=toolProjection(original,proposed),environment_rows=environmentProjection(original,proposed);
 const area_rows=summarizeAreas(sections,citation_rows,tool_rows,environment_rows);
 const removed=changed.filter(r=>r.requires_removed_requirement_disposition);
 need(removed.filter(r=>r.section==='questions').length===delta.removed_question_count&&
  removed.filter(r=>r.section==='approval_requirements').length===delta.removed_approval_requirement_count,
  'Removed requirement inventory differs from original structural comparison.');
 const result=await seal(DIFF,{
  handoff_sha256:handoffPin,joint_context_sha256:contextPin,revision_review_sha256:deltaPin,
  original_packet_sha256:b.packetPin,original_proposal_sha256:b.proposalPin,revised_proposal_sha256:delta.revised_proposal_sha256,
  local_structural_preview_sha256:response.preview_sha256,
  original_author_model:original.author_model,revised_author_model:proposed.author_model,
  original_title:original.title,revised_title:proposed.title,sections,citation_rows,tool_rows,environment_rows,area_rows,
  changed_occurrence_count:changed.length,removed_requirement_count:removed.length,
  removed_requirement_sha256s:sortStrings(removed.map(x=>x.finding_sha256)),
  newly_cited_event_count:citation_rows.filter(x=>x.state==='newly_cited').length,
  no_longer_cited_event_count:citation_rows.filter(x=>x.state==='no_longer_cited').length,
  exact_occurrence_alignment_only:true,unmatched_rows_not_semantically_paired:true,
  moved_rows_relative_order_only:true,all_original_and_candidate_rows_included:true,
  original_observed_event_data_included:false,reviewed_policy_documents_included:false,
  tool_availability_or_permission_verified:false,...flags()
 },'diff_sha256');
 bounded(result,MAX_DIFF_BYTES,'Detailed revision diff');return result;
}
export async function verifyDetailedRevisionDiff(v,expected,args){
 bounded(v,MAX_DIFF_BYTES,'Detailed revision diff');await verify(v,expected,DIFF,'diff_sha256');
 need(equal(v,await makeDetailedRevisionDiff(...args,true)),'Detailed revision diff differs from exact original and candidate structural review.');
 return v;
}
export function reviewInventory(diff){
 const areas=diff.area_rows.filter(r=>r.requires_review).map(r=>r.area);
 const removals=diff.sections.flatMap(s=>s.rows.filter(r=>r.requires_removed_requirement_disposition))
  .map(r=>({finding_sha256:r.finding_sha256,section:r.section,text:r.before,original_index:r.before_index}));
 return {areas,removals};
}
function reviewedArea(row){
 exact(row,['area','disposition','review_record_sha256'],'explicit change area disposition');
 need(REVIEW_AREAS.includes(row.area)&&DISPOSITIONS.includes(row.disposition),'Invalid change area disposition.');pin(row.review_record_sha256);
 return {...row};
}
function reviewedRemoval(row){
 exact(row,['finding_sha256','disposition','review_record_sha256','candidate_section','candidate_row_index'],'removed requirement disposition');
 pin(row.finding_sha256);pin(row.review_record_sha256);
 need(REMOVAL_DISPOSITIONS.includes(row.disposition),'Invalid removed requirement disposition.');
 if(row.disposition==='addressed_in_candidate'){
  need(SECTIONS.includes(row.candidate_section),'Select exact candidate row considered to address this removal.');
  integer(row.candidate_row_index,0,MAX_ITEMS-1,'candidate row index');
 }else need(row.candidate_section===null&&row.candidate_row_index===null,'Unresolved removal cannot claim a candidate row.');
 return {...row};
}
export function candidateRowInventory(diff){
 return diff.sections.flatMap(s=>s.rows.filter(r=>r.after_index!==null)
  .map(r=>({section:s.section,row_index:r.after_index,row_sha256:r.after_sha256,content:r.after})))
  .sort((a,b)=>SECTIONS.indexOf(a.section)-SECTIONS.indexOf(b.section)||a.row_index-b.row_index);
}
export async function makeRevisionDisposition(diff,diffPin,args,spec,confirmed){
 need(confirmed===true,'Explicit human revision disposition required.');
 await verifyDetailedRevisionDiff(diff,diffPin,args);
 exact(spec,['reviewer_id','review_record_sha256','declared_review_minute','area_dispositions','removal_dispositions'],'human revision disposition');
 ident(spec.reviewer_id,'opaque reviewer label');pin(spec.review_record_sha256);
 const handoff=args[4];
 integer(spec.declared_review_minute,handoff.declared_review_minute,MAX_MINUTE,'declared revision disposition minute');
 const inventory=reviewInventory(diff),candidate=candidateRowInventory(diff);
 need(Array.isArray(spec.area_dispositions)&&spec.area_dispositions.length===inventory.areas.length&&
  Array.isArray(spec.removal_dispositions)&&spec.removal_dispositions.length===inventory.removals.length,
  'Review every changed area and every removed requirement occurrence.');
 const areaBy=index(spec.area_dispositions.map(reviewedArea),r=>r.area,'change area review');
 const removalBy=index(spec.removal_dispositions.map(reviewedRemoval),r=>r.finding_sha256,'removed requirement review');
 const areas=inventory.areas.map(k=>{const r=areaBy.get(k);need(r,'Missing exact changed area review.');return r;});
 const removals=inventory.removals.map(x=>{
  const r=removalBy.get(x.finding_sha256);need(r,'Missing exact removed requirement occurrence review.');
  const row=r.disposition==='addressed_in_candidate'?candidate.find(y=>y.section===r.candidate_section&&y.row_index===r.candidate_row_index):null;
  need(r.disposition!=='addressed_in_candidate'||row,'Selected candidate row is outside exact revised proposal.');
  return {...r,original_section:x.section,original_row_index:x.original_index,candidate_row_sha256:row?.row_sha256??null,
   declared_association_only:true,semantic_resolution_verified:false};
 });
 const allReviewed=areas.every(r=>r.disposition==='reviewed_for_ordinary_review')&&removals.every(r=>r.disposition==='addressed_in_candidate');
 const result=await seal(DECISION,{
  diff_sha256:diffPin,revision_review_sha256:diff.revision_review_sha256,handoff_sha256:diff.handoff_sha256,
  original_packet_sha256:diff.original_packet_sha256,original_proposal_sha256:diff.original_proposal_sha256,
  revised_proposal_sha256:diff.revised_proposal_sha256,reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,
  declared_review_minute:spec.declared_review_minute,area_dispositions:areas,removal_dispositions:removals,
  required_changed_area_count:areas.length,required_removed_requirement_count:removals.length,
  reviewed_for_ordinary_review_only:allReviewed,ordinary_review_selection_blocked:!allReviewed,
  no_policy_or_business_approval_transferred:true,exact_original_and_candidate_required:true,...flags()
 },'disposition_sha256');
 bounded(result,MAX_DECISION_BYTES,'Revision disposition');return result;
}
export async function verifyRevisionDisposition(v,expected,diff,diffPin,args){
 bounded(v,MAX_DECISION_BYTES,'Revision disposition');await verify(v,expected,DECISION,'disposition_sha256');
 need(Array.isArray(v.area_dispositions)&&Array.isArray(v.removal_dispositions),'Invalid revision disposition inventory.');
 const spec={reviewer_id:v.reviewer_id,review_record_sha256:v.review_record_sha256,declared_review_minute:v.declared_review_minute,
  area_dispositions:v.area_dispositions,removal_dispositions:v.removal_dispositions.map(r=>Object.fromEntries(
   ['finding_sha256','disposition','review_record_sha256','candidate_section','candidate_row_index'].map(k=>[k,r[k]])))};
 need(equal(v,await makeRevisionDisposition(diff,diffPin,args,spec,true)),'Revision disposition differs from exact candidate or declared reviews.');
 return v;
}
