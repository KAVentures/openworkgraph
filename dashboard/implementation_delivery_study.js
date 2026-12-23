/* Prospective implementation-discovery study. Local, no network or model calls.
 * All references are opaque identifiers or independently retained artifact digests.
 * This module describes a declared finite cohort; it is not an approval engine.
 */
export const ARMS=Object.freeze(['native','owg']);
export const PHASES=Object.freeze(['setup','discovery','evidence_preparation','proposal','human_review','skill_authoring','client_setup','shadow_test','source_verification','rework','maintenance']);
export const METRICS=Object.freeze(['discovery_recall','critical_recall','unique_precision','usable_skill_rate','source_outcome_rate','human_minutes','elapsed_minutes']);
export const PLAN='openworkgraph.implementation-delivery-study.v1';
export const DISCOVERY='openworkgraph.implementation-discovery-observations.v1';
export const BLIND='openworkgraph.implementation-discovery-blind-packet.v1';
export const KEY='openworkgraph.implementation-discovery-private-key.v1';
export const REVIEW='openworkgraph.implementation-discovery-review.v1';
const ID=/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/;
const HEX=/^[a-f0-9]{64}$/;
const MAX_UNITS=100;
const MAX_TRUTH=100;
const MAX_CANDIDATES=100;
const MAX_TEXT=4000;
const MAX_TOTAL_TEXT=2*1024*1024;
const MAX_TOTAL_CANDIDATES=2000;
const MAX_TOTAL_TRUTH=2000;
export function requireValue(ok,msg){if(!ok)throw new Error(msg);}
export function exact(value,fields,label){
  requireValue(value!==null&&typeof value==='object'&&!Array.isArray(value)&&
    JSON.stringify(Object.keys(value).sort())===JSON.stringify(fields.slice().sort()),'Invalid '+label+' fields.');
}
export function ident(value,label='identifier'){
  requireValue(typeof value==='string'&&ID.test(value),'Use an opaque '+label+'.');return value;
}
export function pin(value,label='artifact digest'){
  requireValue(typeof value==='string'&&HEX.test(value),'Invalid '+label+'.');return value;
}
export function integer(value,min,max,label='number'){
  requireValue(Number.isSafeInteger(value)&&value>=min&&value<=max,'Invalid '+label+'.');return value;
}
export function bool(value,label){requireValue(typeof value==='boolean','Explicit '+label+' required.');return value;}
export function array(value,max,label,min=0){
  requireValue(Array.isArray(value)&&value.length>=min&&value.length<=max,'Invalid '+label+' inventory.');return value;
}
export function textValue(value,max=MAX_TEXT,label='text'){
  requireValue(typeof value==='string'&&value.trim().length>0&&value.length<=max&&
    !/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(value),'Invalid '+label+'.');return value;
}
function plainObject(value){
  return value!==null&&typeof value==='object'&&!Array.isArray(value)&&
    (Object.getPrototypeOf(value)===Object.prototype||Object.getPrototypeOf(value)===null);
}
export function canonical(value){
  let count=0;
  function normalize(v,depth){
    requireValue(++count<=500000&&depth<=40,'Document complexity exceeds budget.');
    if(v===null||typeof v==='string'||typeof v==='boolean')return v;
    if(typeof v==='number'){requireValue(Number.isSafeInteger(v),'Only exact integer fields are supported.');return v;}
    if(Array.isArray(v))return v.map(x=>normalize(x,depth+1));
    requireValue(plainObject(v),'Invalid JSON value.');
    const out=Object.create(null);
    for(const k of Object.keys(v).sort())out[k]=normalize(v[k],depth+1);
    return out;
  }
  return JSON.stringify(normalize(value,0));
}
export function equal(a,b){return canonical(a)===canonical(b);}
export async function digest(value){
  const bytes=new TextEncoder().encode(canonical(value));
  requireValue(bytes.byteLength<=16*1024*1024,'Document exceeds digest budget.');
  const raw=await crypto.subtle.digest('SHA-256',bytes);
  return Array.from(new Uint8Array(raw),v=>v.toString(16).padStart(2,'0')).join('');
}
export async function seal(format,body,field){
  const value={format,...body};return {...value,[field]:await digest(value)};
}
export async function verify(value,expected,format,field){
  pin(expected);requireValue(value?.format===format&&value[field]===expected,'Wrong document or retained pin.');
  const body=Object.fromEntries(Object.entries(value).filter(([k])=>k!==field));
  requireValue(await digest(body)===expected,'Document changed after pinning.');
  return value;
}
export function index(rows,key,label){
  const m=new Map();
  for(const r of rows){
    requireValue(r&&typeof r==='object','Invalid '+label+' row.');
    const k=key(r);requireValue(!m.has(k),'Duplicate '+label+'.');m.set(k,r);
  }
  return m;
}
export function armKey(unit,arm){return unit+'|'+arm;}
export function cellIndex(rows,plan,label){
  const units=new Set(plan.units.map(u=>u.unit_id));
  array(rows,plan.units.length*2,label);
  return index(rows,r=>{
    requireValue(units.has(r.unit_id)&&ARMS.includes(r.arm),'Unknown '+label+' unit or arm.');
    return armKey(r.unit_id,r.arm);
  },label);
}
function sortedIds(rows,field){return rows.slice().sort((a,b)=>a[field]<b[field]?-1:a[field]>b[field]?1:0);}
function validateTruth(row){
  exact(row,['truth_id','importance','evidence_sha256','description'],'reference opportunity');
  ident(row.truth_id,'reference opportunity ID');
  requireValue(['standard','critical'].includes(row.importance),'Invalid opportunity importance.');
  pin(row.evidence_sha256,'truth evidence pin');textValue(row.description,MAX_TEXT,'truth description');
  return {...row};
}
function validateUnit(row){
  exact(row,['unit_id','team_id','workflow_family','source_state_sha256','documentation_sha256',
    'connector_scope_sha256','task_sha256','model_id','model_settings_sha256','review_rubric_sha256',
    'consent_record_sha256','owg_evidence_artifact_sha256','operators','truth'],'study unit');
  for(const k of ['unit_id','team_id','workflow_family','model_id'])ident(row[k],k);
  for(const k of ['source_state_sha256','documentation_sha256','connector_scope_sha256','task_sha256',
    'model_settings_sha256','review_rubric_sha256','consent_record_sha256','owg_evidence_artifact_sha256'])pin(row[k],k);
  exact(row.operators,ARMS,'operator assignment');
  for(const a of ARMS)ident(row.operators[a],'operator ID');
  // Separate operator identities reduce obvious paired-arm leakage, but do
  // not establish independent operators or balanced skill.
  requireValue(row.operators.native!==row.operators.owg,'Use different declared operators in the paired arms.');
  const truth=array(row.truth,MAX_TRUTH,'reference opportunities',1).map(validateTruth);
  index(truth,t=>t.truth_id,'reference opportunity ID');
  return {...row,operators:{...row.operators},truth:sortedIds(truth,'truth_id')};
}
export async function freezeStudy(spec,confirmed){
  requireValue(confirmed===true,'Explicit prospective study confirmation required.');
  exact(spec,['study_id','currency','protocol_sha256','enrollment_sha256','units'],'study specification');
  ident(spec.study_id,'study ID');requireValue(/^[A-Z]{3}$/.test(spec.currency),'Use one currency code.');
  pin(spec.protocol_sha256,'study protocol');pin(spec.enrollment_sha256,'enrollment record');
  const units=array(spec.units,MAX_UNITS,'paired study units',1).map(validateUnit);
  index(units,u=>u.unit_id,'study unit');
  requireValue(units.reduce((n,u)=>n+u.truth.length,0)<=MAX_TOTAL_TRUTH&&
    units.reduce((n,u)=>n+u.truth.reduce((k,t)=>k+t.description.length,0),0)<=MAX_TOTAL_TEXT,
    'Study truth exceeds budget.');
  return seal(PLAN,{...spec,units:sortedIds(units,'unit_id'),arms:[...ARMS],
    prospective_registration_verified:false,consent_verified:false,representativeness_verified:false,
    execution_authorized:false},'plan_sha256');
}
export async function validateStudy(plan,expected){
  await verify(plan,expected,PLAN,'plan_sha256');
  const spec=Object.fromEntries(['study_id','currency','protocol_sha256','enrollment_sha256','units'].map(k=>[k,plan[k]]));
  requireValue(equal(plan,await freezeStudy(spec,true)),'Study plan or scope changed.');
  return plan;
}
export function studyUnit(plan,id){
  const u=plan.units.find(r=>r.unit_id===id);
  requireValue(u!==undefined,'Unknown study unit.');return u;
}
export function candidate(value){
  exact(value,['candidate_id','description','output_sha256'],'candidate');
  ident(value.candidate_id,'candidate ID');textValue(value.description,MAX_TEXT,'candidate description');
  pin(value.output_sha256,'candidate artifact digest');return {...value};
}
export const DISCOVERY_STATUSES=Object.freeze(['not_started','withdrawn','source_unavailable','failed','timeout','completed']);
function validateDiscoveryRow(row,plan){
  const fields=['unit_id','arm','status'];
  requireValue(row&&DISCOVERY_STATUSES.includes(row.status),'Invalid discovery disposition.');
  const u=studyUnit(plan,row.unit_id);
  requireValue(ARMS.includes(row.arm),'Unknown study arm.');
  if(row.status!=='completed'){
    exact(row,fields,'incomplete discovery');
    return {...row};
  }
  exact(row,[...fields,'source_state_sha256','documentation_sha256','connector_scope_sha256','task_sha256',
    'model_id','model_settings_sha256','operator_id','request_sha256','output_sha256','candidates',
    'owg_evidence_artifact_sha256','assigned_context_only_declared'],'completed discovery');
  for(const k of ['source_state_sha256','documentation_sha256','connector_scope_sha256','task_sha256','model_id','model_settings_sha256']){
    requireValue(row[k]===u[k],'Completed discovery differs from frozen '+k+'.');
  }
  requireValue(row.operator_id===u.operators[row.arm],'Operator differs from frozen assignment.');
  requireValue(row.owg_evidence_artifact_sha256===(row.arm==='owg'?u.owg_evidence_artifact_sha256:null),
    'Discovery context differs from assigned treatment.');
  requireValue(row.assigned_context_only_declared===true,'Declare that only the assigned context was used.');
  pin(row.request_sha256,'request artifact');pin(row.output_sha256,'complete output artifact');
  const candidates=array(row.candidates,MAX_CANDIDATES,'returned candidates').map(candidate);
  index(candidates,c=>c.candidate_id,'candidate ID');
  return {...row,candidates};
}
export async function freezeDiscovery(plan,planPin,rows){
  await validateStudy(plan,planPin);
  cellIndex(rows,plan,'discovery disposition');
  const accepted=rows.map(r=>validateDiscoveryRow(r,plan));
  let count=0,size=0;
  for(const r of accepted)for(const c of r.candidates||[]){count++;size+=c.description.length;}
  requireValue(count<=MAX_TOTAL_CANDIDATES&&size<=MAX_TOTAL_TEXT,'Candidate population exceeds budget.');
  accepted.sort((a,b)=>armKey(a.unit_id,a.arm)<armKey(b.unit_id,b.arm)?-1:1);
  return seal(DISCOVERY,{plan_sha256:planPin,observations:accepted,transport_attested:false,
    output_inventory_independently_verified:false,execution_authorized:false},'discovery_sha256');
}
export async function validateDiscovery(plan,planPin,discovery,expected){
  await verify(discovery,expected,DISCOVERY,'discovery_sha256');
  requireValue(equal(discovery,await freezeDiscovery(plan,planPin,discovery.observations)),'Discovery population changed.');
  return discovery;
}
export function discoveryTemplate(plan){
  return plan.units.flatMap(u=>ARMS.map(arm=>({unit_id:u.unit_id,arm,status:'not_started'})));
}
function randomToken(){
  const raw=crypto.getRandomValues(new Uint8Array(16));
  return 'blind_'+Array.from(raw,v=>v.toString(16).padStart(2,'0')).join('');
}
function shuffle(rows){
  // Rejection sampling avoids modulo bias; no timestamp/order is exported.
  for(let i=rows.length-1;i>0;i--){
    const limit=2**32-(2**32%(i+1));let n;
    do{n=crypto.getRandomValues(new Uint32Array(1))[0];}while(n>=limit);
    const j=n%(i+1);[rows[i],rows[j]]=[rows[j],rows[i]];
  }
  return rows;
}
export async function makeBlindPacket(plan,planPin,discovery,discoveryPin,confirmed,
  tokenFactory=randomToken,shuffleRows=shuffle){
  requireValue(confirmed===true,'Explicitly prepare private reviewer material.');
  await validateDiscovery(plan,planPin,discovery,discoveryPin);
  const items=[],mapping=[];
  for(const row of discovery.observations){
    if(row.status!=='completed')continue;
    for(const c of row.candidates){
      const blindId=ident(tokenFactory(),'blind candidate ID');
      const payload={blind_id:blindId,unit_id:row.unit_id,description:c.description};
      items.push(payload);
      mapping.push({blind_id:blindId,unit_id:row.unit_id,arm:row.arm,candidate_id:c.candidate_id,
        candidate_sha256:await digest(c),item_sha256:await digest(payload)});
    }
  }
  index(items,r=>r.blind_id,'blind candidate');
  const units=plan.units.map(u=>({unit_id:u.unit_id,review_rubric_sha256:u.review_rubric_sha256,
    opportunities:u.truth.map(t=>({...t}))}));
  const packet=await seal(BLIND,{units,items:shuffleRows(items.slice()),contains_private_business_context:true,
    arm_labels_removed:true,blinding_verified:false,sharing_authorized:false},'packet_sha256');
  const key=await seal(KEY,{plan_sha256:planPin,discovery_sha256:discoveryPin,
    packet_sha256:packet.packet_sha256,mapping:sortedIds(mapping,'blind_id'),
    external_sharing_authorized:false},'key_sha256');
  return {packet,key};
}
export async function verifyBlind(plan,planPin,discovery,discoveryPin,packet,packetPin,key,keyPin){
  await validateDiscovery(plan,planPin,discovery,discoveryPin);
  await verify(packet,packetPin,BLIND,'packet_sha256');
  await verify(key,keyPin,KEY,'key_sha256');
  exact(packet,['format','units','items','contains_private_business_context','arm_labels_removed',
    'blinding_verified','sharing_authorized','packet_sha256'],'review packet');
  exact(key,['format','plan_sha256','discovery_sha256','packet_sha256','mapping',
    'external_sharing_authorized','key_sha256'],'private key');
  requireValue(packet.contains_private_business_context===true&&packet.arm_labels_removed===true&&
    packet.blinding_verified===false&&packet.sharing_authorized===false&&key.external_sharing_authorized===false,
    'Unexpected review authority flags.');
  requireValue(key.plan_sha256===planPin&&key.discovery_sha256===discoveryPin&&key.packet_sha256===packetPin,
    'Private key belongs to a different study or discovery output.');
  requireValue(equal(packet.units,plan.units.map(u=>({unit_id:u.unit_id,review_rubric_sha256:u.review_rubric_sha256,
    opportunities:u.truth.map(t=>({...t}))}))), 'Reference opportunity inventory changed.');
  const expected=new Map();
  for(const row of discovery.observations)for(const c of row.candidates||[]){
    expected.set(armKey(row.unit_id,row.arm)+'|'+c.candidate_id,c);
  }
  array(packet.items,MAX_TOTAL_CANDIDATES,'blind items');array(key.mapping,MAX_TOTAL_CANDIDATES,'blind map');
  const items=index(packet.items,r=>ident(r.blind_id),'blind item');
  const mapping=index(key.mapping,r=>ident(r.blind_id),'blind mapping');
  requireValue(items.size===expected.size&&mapping.size===expected.size,'Blind population changed.');
  const consumed=new Set();
  for(const [blindId,m] of mapping){
    exact(m,['blind_id','unit_id','arm','candidate_id','candidate_sha256','item_sha256'],'blind mapping');
    const id=armKey(m.unit_id,m.arm)+'|'+m.candidate_id,c=expected.get(id),item=items.get(blindId);
    requireValue(c&&item&&!consumed.has(id),'Unknown or repeated mapped candidate.');
    exact(item,['blind_id','unit_id','description'],'blind item');
    requireValue(item.unit_id===m.unit_id&&item.description===c.description&&
      m.candidate_sha256===await digest(c)&&m.item_sha256===await digest(item),'Reviewer item or candidate changed.');
    consumed.add(id);
  }
  return {items,mapping};
}
export const GRADES=Object.freeze(['matched','unsupported','out_of_scope','unresolved']);
export function reviewTemplate(packet){
  return packet.items.map(i=>({blind_id:i.blind_id,disposition:'unresolved'}));
}
function validateGrade(row,unit,item,reviewerId,itemPin){
  requireValue(GRADES.includes(row.disposition),'Invalid grade.');
  if(row.disposition==='unresolved'){
    exact(row,['blind_id','disposition'],'unresolved grade');return {...row};
  }
  exact(row,['blind_id','disposition','truth_id','reviewer_id','review_rubric_sha256','item_sha256','review_evidence_sha256'],'reviewed candidate');
  requireValue(row.reviewer_id===reviewerId&&row.review_rubric_sha256===unit.review_rubric_sha256&&
    row.item_sha256===itemPin,'Reviewer, rubric or exact item pin mismatch.');
  pin(row.review_evidence_sha256,'review evidence digest');
  if(row.disposition==='matched'){
    requireValue(unit.truth.some(t=>t.truth_id===row.truth_id),'Matched opportunity not in frozen truth inventory.');
  }else requireValue(row.truth_id===null,'Non-match cannot identify a reference opportunity.');
  requireValue(!ARMS.some(a=>unit.operators[a]===reviewerId),'Reviewer may not be a declared arm operator.');
  return {...row};
}
function ratio(n,d){return d?{numerator:n,denominator:d}:null;}
function interval(low,high,n){return {lower:ratio(low,n),upper:ratio(high,n),denominator:n};}
export function evaluateDiscoveryCell(unit,arm,observation,grades){
  const truth=unit.truth,critical=truth.filter(t=>t.importance==='critical');
  if(!observation||observation.status!=='completed'){
    return {unit_id:unit.unit_id,arm,status:observation?.status||'not_reported',truth_count:truth.length,
      critical_truth_count:critical.length,returned_candidates:null,reviewed_candidates:0,unresolved_candidates:null,
      matched_unique:0,duplicate_matches:0,unsupported:0,out_of_scope:0,
      recall:interval(0,truth.length,truth.length),critical_recall:interval(0,critical.length,critical.length),
      unique_precision:{lower:null,upper:null,denominator:null},missed_truth_ids:[],possibly_missed_truth_ids:truth.map(t=>t.truth_id),
      complete_candidate_review:false,matched_truth_ids:[],matched_candidates:[],unresolved_candidate_ids:[]};
  }
  const found=new Set(),pending=[],matched=[];let duplicates=0,unsupported=0,outside=0;
  for(const c of observation.candidates){
    const g=grades.get(c.candidate_id);
    if(!g||g.disposition==='unresolved'){pending.push(c.candidate_id);continue;}
    if(g.disposition==='matched'){
      matched.push({candidate_id:c.candidate_id,truth_id:g.truth_id,output_sha256:c.output_sha256});
      if(found.has(g.truth_id))duplicates++;else found.add(g.truth_id);
    }else if(g.disposition==='unsupported')unsupported++;
    else if(g.disposition==='out_of_scope')outside++;
  }
  const criticalFound=critical.filter(t=>found.has(t.truth_id)).length,n=observation.candidates.length,
    unknown=pending.length,remaining=truth.filter(t=>!found.has(t.truth_id)).map(t=>t.truth_id);
  return {unit_id:unit.unit_id,arm,status:'completed',truth_count:truth.length,critical_truth_count:critical.length,
    returned_candidates:n,reviewed_candidates:n-unknown,unresolved_candidates:unknown,matched_unique:found.size,
    duplicate_matches:duplicates,unsupported,out_of_scope:outside,
    recall:interval(found.size,Math.min(truth.length,found.size+unknown),truth.length),
    critical_recall:interval(criticalFound,Math.min(critical.length,criticalFound+unknown),critical.length),
    unique_precision:interval(found.size,Math.min(truth.length,found.size+unknown),n),
    missed_truth_ids:unknown?[]:remaining,possibly_missed_truth_ids:unknown?remaining:[],
    matched_truth_ids:[...found].sort(),matched_candidates:matched,unresolved_candidate_ids:pending,complete_candidate_review:unknown===0};
}
function sums(values){return values.reduce((a,b)=>a+b,0);}
function countBounds(rows,key){
  const data=rows.map(r=>r[key]);
  const d=sums(data.map(v=>v.denominator||0));
  return interval(sums(data.map(v=>v.lower?.numerator||0)),sums(data.map(v=>v.upper?.numerator||0)),d);
}
export function summarizeDiscovery(rows){
  const out={};
  for(const arm of ARMS){
    const a=rows.filter(r=>r.arm===arm);
    const known=a.filter(r=>r.returned_candidates!==null);
    const precision=countBounds(known,'unique_precision');
    out[arm]={planned_units:a.length,completed_units:known.length,
      fully_reviewed_units:a.filter(r=>r.complete_candidate_review).length,
      returned_candidate_count:sums(known.map(r=>r.returned_candidates)),
      unresolved_candidate_count:sums(known.map(r=>r.unresolved_candidates)),
      duplicate_matches:sums(a.map(r=>r.duplicate_matches)),unsupported:sums(a.map(r=>r.unsupported)),
      out_of_scope:sums(a.map(r=>r.out_of_scope)),recall:countBounds(a,'recall'),
      critical_recall:countBounds(a,'critical_recall'),
      unique_precision:known.length===a.length?precision:{lower:null,upper:null,denominator:null},
      observed_completed_unit_precision:precision,
      precision_full_population_known:known.length===a.length};
  }
  return out;
}
function pairedRecall(rows,metric){
  const groups=new Map();
  for(const r of rows){if(!groups.has(r.unit_id))groups.set(r.unit_id,{});groups.get(r.unit_id)[r.arm]=r;}
  let lo=0,hi=0,d=0,known=0;
  for(const group of groups.values()){
    const a=group.native[metric],b=group.owg[metric];
    requireValue(a.denominator===b.denominator,'Paired truth denominators differ.');
    if(!a.denominator)continue;
    d+=a.denominator;lo+=b.lower.numerator-a.upper.numerator;hi+=b.upper.numerator-a.lower.numerator;
    if(a.lower.numerator===a.upper.numerator&&b.lower.numerator===b.upper.numerator)known++;
  }
  return {...interval(lo,hi,d),fully_identified_units:known};
}
export async function reviewDiscovery(plan,planPin,discovery,discoveryPin,packet,packetPin,key,keyPin,
  reviewerId,grades,confirmed){
  requireValue(confirmed===true,'Explicit independent discovery review required.');
  ident(reviewerId,'reviewer ID');
  requireValue(!plan.units.some(u=>ARMS.some(a=>u.operators[a]===reviewerId)),'Reviewer may not be a declared study operator.');
  const {items,mapping}=await verifyBlind(plan,planPin,discovery,discoveryPin,packet,packetPin,key,keyPin);
  array(grades,items.size,'review grades');const byBlind=index(grades,r=>ident(r.blind_id),'review grade');
  const cellGrades=new Map();
  for(const [bid,g] of byBlind){
    const m=mapping.get(bid),item=items.get(bid);
    requireValue(m&&item,'Review contains unknown blind item.');
    const u=studyUnit(plan,m.unit_id);
    const grade=validateGrade(g,u,item,reviewerId,m.item_sha256);
    const cell=armKey(m.unit_id,m.arm);
    if(!cellGrades.has(cell))cellGrades.set(cell,new Map());
    cellGrades.get(cell).set(m.candidate_id,grade);
  }
  const observed=cellIndex(discovery.observations,plan,'discovery disposition');
  const rows=plan.units.flatMap(u=>ARMS.map(a=>evaluateDiscoveryCell(u,a,observed.get(armKey(u.unit_id,a)),
    cellGrades.get(armKey(u.unit_id,a))||new Map())));
  const teams=Object.create(null),families=Object.create(null);
  for(const field of ['team_id','workflow_family']){
    const out=field==='team_id'?teams:families;
    for(const id of [...new Set(plan.units.map(u=>u[field]))].sort()){
      const ids=new Set(plan.units.filter(u=>u[field]===id).map(u=>u.unit_id));
      out[id]=summarizeDiscovery(rows.filter(r=>ids.has(r.unit_id)));
    }
  }
  return seal(REVIEW,{plan_sha256:planPin,discovery_sha256:discoveryPin,packet_sha256:packetPin,key_sha256:keyPin,
    grades_sha256:await digest(sortedIds(grades,'blind_id')),reviewer_id:reviewerId,rows,
    arms:summarizeDiscovery(rows),paired_owg_minus_native:{recall:pairedRecall(rows,'recall'),
      critical_recall:pairedRecall(rows,'critical_recall')},private_team_summaries:teams,private_family_summaries:families,
    all_candidates_reviewed:rows.every(r=>r.complete_candidate_review),reviewer_independence_verified:false,
    blinding_verified:false,ground_truth_exhaustiveness_verified:false,representativeness_verified:false,
    causal_effect_verified:false,external_sharing_authorized:false,execution_authorized:false},'review_sha256');
}
