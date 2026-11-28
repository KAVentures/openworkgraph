/* Separate blinded skill-delivery review over exact, already retained attempts.
 * Reviewer packets have no treatment labels or coordinator identifiers.
 * All source checks are retained references, not proof of causal attribution.
 */
import * as s from './implementation_delivery_study.js';
import * as e from './implementation_delivery_execution.js';
import {fileDigest} from './implementation_delivery_operator.js';

export const PACKET='openworkgraph.implementation-delivery-review-packet.v1';
export const KEY='openworkgraph.implementation-delivery-review-private-key.v1';
export const RETURN='openworkgraph.implementation-delivery-review-return.v1';
export const ARTIFACTS=Object.freeze(['reviewed_spec_sha256','skill_sha256','client_setup_sha256',
  'invocation_sha256','output_sha256','source_check_sha256','source_state_sha256','acceptance_rubric_sha256']);
export const FLAGS=Object.freeze(['task_success','consequential_wrong_action','exception_handling_adequate',
  'authorization_requirements_reviewed','rollback_reviewed','source_outcome_met']);
const LEDGER_FIELDS=['delivery','coverage','labor','nonlabor','shared_nonlabor','shared_coverage'];
const MAX_ITEMS=100;
const MAX_MINUTE=1000000000;
const {requireValue:require,exact,ident,pin,integer,array,bool,seal,verify,equal,digest,index}=s;
function copy(x){return JSON.parse(s.canonical(x));}
function specOf(ledger){return Object.fromEntries(LEDGER_FIELDS.map(k=>[k,ledger[k]]));}
function id(){return 'delivery_blind_'+Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');}
function shuffle(items){
  const a=items.slice();
  for(let i=a.length-1;i>0;i--){
    const max=Math.floor(4294967296/(i+1))*(i+1);
    let n;do{n=crypto.getRandomValues(new Uint32Array(1))[0];}while(n>=max);
    const j=n%(i+1);[a[i],a[j]]=[a[j],a[i]];
  }
  return a;
}
function findAttempt(ledger,attemptId){
  ident(attemptId,'attempt ID');
  for(const row of ledger.delivery){
    const attempt=row.attempts?.find(a=>a.attempt_id===attemptId);
    if(attempt)return {row,attempt};
  }
  throw Error('Attempt is not in the exact implementation ledger.');
}
export function pendingAttempts(ledger){
  return ledger.delivery.flatMap(row=>(row.attempts||[]).filter(a=>a.status==='review_pending').map(attempt=>({
    unit_id:row.unit_id,arm:row.arm,truth_id:row.truth_id,attempt_id:attempt.attempt_id,
    skill_sha256:attempt.skill_sha256,finished_minute:attempt.finished_minute})));
}
function targetPins(row,attempt,unit,protocol,selected){
  exact(selected,['attempt_id','reviewed_spec_sha256','client_setup_sha256','invocation_sha256',
    'output_sha256','source_check_sha256'],'pending acceptance evidence');
  require(selected.attempt_id===attempt.attempt_id&&attempt.status==='review_pending','Only a retained pending attempt can be assigned for independent review.');
  for(const k of Object.keys(selected).filter(k=>k!=='attempt_id'))pin(selected[k],k);
  return {...Object.fromEntries(Object.entries(selected).filter(([k])=>k!=='attempt_id')),
    skill_sha256:attempt.skill_sha256,source_state_sha256:unit.source_state_sha256,
    acceptance_rubric_sha256:protocol.acceptance_rubric_sha256};
}
function itemShape(item){
  exact(item,['blind_id','reference_description','importance','artifact_pins'],'blind delivery item');
  ident(item.blind_id,'blind delivery ID');s.textValue(item.reference_description,4000,'reference description');
  require(['critical','standard'].includes(item.importance),'Invalid reference importance.');
  exact(item.artifact_pins,ARTIFACTS,'exact acceptance artifacts');
  for(const k of ARTIFACTS)pin(item.artifact_pins[k],k);
  return item;
}
function mappingShape(m){
  exact(m,['blind_id','unit_id','arm','truth_id','attempt_id','candidate_id','candidate_output_sha256',
    'pending_attempt_sha256','item_sha256'],'private delivery mapping');
  for(const k of ['blind_id','unit_id','truth_id','attempt_id','candidate_id'])ident(m[k],k);
  require(s.ARMS.includes(m.arm),'Invalid private arm.');
  for(const k of ['candidate_output_sha256','pending_attempt_sha256','item_sha256'])pin(m[k],k);
  return m;
}
export async function inspectPacket(packet,expected){
  await verify(packet,expected,PACKET,'packet_sha256');
  exact(packet,['format','items','arm_labels_removed','private_mapping_included','blinding_verified',
    'execution_authorized','external_sharing_authorized','packet_sha256'],'blind delivery packet');
  require(packet.arm_labels_removed===true&&packet.private_mapping_included===false&&packet.blinding_verified===false&&
    packet.execution_authorized===false&&packet.external_sharing_authorized===false,'Unexpected delivery packet authority flags.');
  array(packet.items,MAX_ITEMS,'blind delivery items',1).forEach(itemShape);
  index(packet.items,i=>i.blind_id,'blind delivery item');
  index(packet.items,i=>i.artifact_pins.invocation_sha256,'exact invocation');
  return packet;
}
export async function inspectKey(key,expected){
  await verify(key,expected,KEY,'key_sha256');
  exact(key,['format','plan_sha256','protocol_sha256','discovery_review_sha256','packet_sha256','mapping',
    'execution_authorized','external_sharing_authorized','key_sha256'],'private delivery key');
  for(const k of ['plan_sha256','protocol_sha256','discovery_review_sha256','packet_sha256'])pin(key[k],k);
  require(key.execution_authorized===false&&key.external_sharing_authorized===false,'Unexpected private mapping authority.');
  array(key.mapping,MAX_ITEMS,'private delivery mapping',1).forEach(mappingShape);
  index(key.mapping,m=>m.blind_id,'blind mapping ID');index(key.mapping,m=>m.attempt_id,'attempt mapping');
  return key;
}
export async function makePacket(basis,reviewPin,protocol,protocolPin,draft,selected,confirmed,idFactory=id,shuffleItems=shuffle){
  require(confirmed===true,'Explicit independent delivery review preparation required.');
  const ledger=await e.freezeLedger(basis,reviewPin,protocol,protocolPin,draft,true);
  array(selected,MAX_ITEMS,'selected pending attempts',1);
  index(selected,x=>x.attempt_id,'selected attempt');
  const items=[],mapping=[];
  for(const selection of selected){
    const {row,attempt}=findAttempt(ledger,selection.attempt_id);
    const unit=s.studyUnit(basis.plan,row.unit_id),truth=unit.truth.find(t=>t.truth_id===row.truth_id);
    require(truth,'Unknown reference opportunity.');
    const blind_id=idFactory();ident(blind_id,'blind ID');
    const item={blind_id,reference_description:truth.description,importance:truth.importance,
      artifact_pins:targetPins(row,attempt,unit,protocol,selection)};
    itemShape(item);
    items.push(item);
    mapping.push({blind_id,unit_id:row.unit_id,arm:row.arm,truth_id:row.truth_id,attempt_id:attempt.attempt_id,
      candidate_id:row.candidate_id,candidate_output_sha256:row.candidate_output_sha256,
      pending_attempt_sha256:await digest(attempt),item_sha256:await digest(item)});
  }
  const randomized=shuffleItems(items.slice());
  require(Array.isArray(randomized)&&randomized.length===items.length&&
    equal(randomized.slice().sort((a,b)=>a.blind_id.localeCompare(b.blind_id)),items.slice().sort((a,b)=>a.blind_id.localeCompare(b.blind_id))),
    'Blind shuffle changed the item population.');
  const packet=await seal(PACKET,{items:randomized,arm_labels_removed:true,private_mapping_included:false,
    blinding_verified:false,execution_authorized:false,external_sharing_authorized:false},'packet_sha256');
  await inspectPacket(packet,packet.packet_sha256);
  const key=await seal(KEY,{plan_sha256:basis.planPin,protocol_sha256:protocolPin,discovery_review_sha256:reviewPin,
    packet_sha256:packet.packet_sha256,mapping,execution_authorized:false,external_sharing_authorized:false},'key_sha256');
  await inspectKey(key,key.key_sha256);
  return {packet,key};
}
export function gradeTemplate(packet){
  return packet.items.map(i=>({blind_id:i.blind_id,disposition:'unresolved'}));
}
export async function compareArtifact(packet,packetPin,blindId,field,file){
  await inspectPacket(packet,packetPin);
  const item=packet.items.find(i=>i.blind_id===blindId);
  require(item&&ARTIFACTS.includes(field),'Unknown delivery artifact.');
  const actual=await fileDigest(file);
  return {field,actual_sha256:actual,expected_sha256:item.artifact_pins[field],
    matches:actual===item.artifact_pins[field],file_bytes:file.size,semantic_truth_verified:false};
}
function validateGrade(item,row){
  require(row&&['reviewed','unresolved'].includes(row.disposition),'Invalid delivery review disposition.');
  require(row.blind_id===item.blind_id,'Grade belongs to another delivery item.');
  if(row.disposition==='unresolved'){
    exact(row,['blind_id','disposition'],'unresolved delivery grade');
    return {...row};
  }
  exact(row,['blind_id','disposition','reviewed_minute','review_evidence_sha256','artifact_matches_declared',...FLAGS],
    'independent delivery grade');
  integer(row.reviewed_minute,0,MAX_MINUTE,'review time');pin(row.review_evidence_sha256,'independent review evidence');
  exact(row.artifact_matches_declared,ARTIFACTS,'reviewer artifact checks');
  for(const k of ARTIFACTS)require(row.artifact_matches_declared[k]===true,'All exact original artifacts must be checked before an acceptance grade.');
  for(const k of FLAGS)bool(row[k],k);
  return copy(row);
}
export async function makeReturn(packet,packetPin,reviewerId,grades,confirmed){
  require(confirmed===true,'Explicit independent acceptance grading confirmation required.');
  await inspectPacket(packet,packetPin);ident(reviewerId,'reviewer ID');
  array(grades,packet.items.length,'delivery grades',packet.items.length);
  const by=index(grades,r=>r.blind_id,'delivery grade');
  require(packet.items.every(i=>by.has(i.blind_id)),'Grades must cover every blinded item, including unresolved items.');
  const rows=packet.items.map(i=>validateGrade(i,by.get(i.blind_id)));
  return seal(RETURN,{packet_sha256:packetPin,reviewer_id:reviewerId,grades:rows,reviewer_identity_verified:false,
    independent_source_outcome_verified:false,blinding_verified:false,execution_authorized:false,
    external_sharing_authorized:false},'return_sha256');
}
export async function verifyReturn(packet,packetPin,returned,expected){
  await verify(returned,expected,RETURN,'return_sha256');
  require(equal(returned,await makeReturn(packet,packetPin,returned.reviewer_id,returned.grades,true)),
    'Independent delivery grade return changed.');
  return returned;
}
export async function applyReturn(basis,reviewPin,protocol,protocolPin,draft,packet,packetPin,key,keyPin,returned,returnPin,confirmed){
  require(confirmed===true,'Explicit independent grade reconciliation required.');
  await inspectPacket(packet,packetPin);await inspectKey(key,keyPin);await verifyReturn(packet,packetPin,returned,returnPin);
  require(key.plan_sha256===basis.planPin&&key.protocol_sha256===protocolPin&&key.discovery_review_sha256===reviewPin&&
    key.packet_sha256===packetPin,'Private delivery mapping does not belong to this exact study.');
  require(!basis.plan.units.some(u=>s.ARMS.some(a=>u.operators[a]===returned.reviewer_id)),
    'Delivery reviewer may not be a declared study operator.');
  const ledger=await e.freezeLedger(basis,reviewPin,protocol,protocolPin,draft,true),next=copy(specOf(ledger));
  const items=index(packet.items,i=>i.blind_id,'blind item'),grades=index(returned.grades,g=>g.blind_id,'grade');
  require(items.size===key.mapping.length&&key.mapping.every(m=>items.has(m.blind_id)),
    'Private mapping differs from the blind population.');
  const applied=[],unresolved=[];
  for(const m of key.mapping){
    const {row,attempt}=findAttempt(next,m.attempt_id),item=items.get(m.blind_id),grade=grades.get(m.blind_id);
    require(row.unit_id===m.unit_id&&row.arm===m.arm&&row.truth_id===m.truth_id&&row.candidate_id===m.candidate_id&&
      row.candidate_output_sha256===m.candidate_output_sha256,'Reviewed candidate lineage changed.');
    require(attempt.status==='review_pending'&&await digest(attempt)===m.pending_attempt_sha256&&
      await digest(item)===m.item_sha256,'Pending attempt or original reviewer item changed.');
    const unit=s.studyUnit(basis.plan,row.unit_id),truth=unit.truth.find(t=>t.truth_id===row.truth_id);
    require(truth&&item.reference_description===truth.description&&item.importance===truth.importance&&
      item.artifact_pins.skill_sha256===attempt.skill_sha256&&item.artifact_pins.source_state_sha256===unit.source_state_sha256&&
      item.artifact_pins.acceptance_rubric_sha256===protocol.acceptance_rubric_sha256,'Reviewed evidence scope changed.');
    if(grade.disposition==='unresolved'){unresolved.push(m.attempt_id);continue;}
    const newAttempt={...attempt,...item.artifact_pins,status:'reviewed',reviewer_id:returned.reviewer_id,
      review_evidence_sha256:grade.review_evidence_sha256,reviewed_minute:grade.reviewed_minute,mode:'shadow',
      ...Object.fromEntries(FLAGS.map(k=>[k,grade[k]]))};
    const pos=row.attempts.findIndex(a=>a.attempt_id===attempt.attempt_id);
    row.attempts[pos]=newAttempt;
    if(pos===row.attempts.length-1)row.status='reviewed';
    applied.push(m.attempt_id);
  }
  const validated=await e.freezeLedger(basis,reviewPin,protocol,protocolPin,next,true);
  return {ledger_spec:copy(specOf(validated)),applied_attempt_ids:applied,unresolved_attempt_ids:unresolved,
    packet_sha256:packetPin,return_sha256:returnPin,reviewer_independence_verified:false,
    source_outcomes_independently_verified:false,execution_authorized:false};
}
