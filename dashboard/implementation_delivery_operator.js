/* Portable arm work orders and independent blinded review receipts.
 * Work orders never include the frozen truth inventory or the paired operator.
 * No prompts, provider credentials or original artifact bytes are retained.
 */
import {ARMS,BLIND,GRADES,DISCOVERY_STATUSES,requireValue,exact,ident,pin,integer,bool,array,textValue,
  equal,digest,seal,verify,index,armKey,studyUnit,validateStudy,freezeDiscovery,reviewDiscovery}
  from './implementation_delivery_study.js';
import {validateProtocol} from './implementation_delivery_execution.js';

export const ORDER='openworkgraph.implementation-discovery-work-order.v1';
export const RETURN='openworkgraph.implementation-discovery-work-return.v1';
export const GRADES_FORMAT='openworkgraph.implementation-discovery-grade-return.v1';
const MAX_FILE=16*1024*1024;
const MAX_CANDIDATES=100;
const COMMON=Object.freeze(['source_state_sha256','documentation_sha256','connector_scope_sha256','task_sha256',
  'model_id','model_settings_sha256']);
const ARTIFACT_PINS=Object.freeze(['source_state_sha256','documentation_sha256','connector_scope_sha256',
  'task_sha256','model_settings_sha256']);
const ORDER_FIELDS=Object.freeze(['format','plan_sha256','protocol_sha256','unit_id','arm','operator_id',
  ...COMMON,'owg_evidence_artifact_sha256','start_minute','end_minute','execution_authorized','external_sharing_authorized','truth_inventory_included','order_sha256']);
export async function fileDigest(file,max=MAX_FILE){
  requireValue(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=max&&typeof file.arrayBuffer==='function',
    'Choose a nonempty local file within the byte budget.');
  const raw=await file.arrayBuffer();
  requireValue(raw.byteLength===file.size,'File changed during read.');
  const hash=await crypto.subtle.digest('SHA-256',raw);
  return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
}
export async function readJsonFile(file,max=MAX_FILE){
  requireValue(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=max&&typeof file.arrayBuffer==='function',
    'Choose a bounded local JSON file.');
  const raw=await file.arrayBuffer();
  requireValue(raw.byteLength===file.size,'File changed during read.');
  // JSON.parse alone collapses duplicate keys. Parse strict JSON using a
  // bounded tokenizer, rejecting duplicate decoded keys and unsafe numbers.
  const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw);
  return parseStrictJson(text);
}
export function parseStrictJson(text){
  requireValue(typeof text==='string'&&text.length<=MAX_FILE,'Invalid JSON input.');
  let at=0,nodes=0;
  const numberPattern=/-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
  function ws(){while(at<text.length&&' \t\n\r'.includes(text[at]))at++;}
  function char(c){ws();requireValue(text[at]===c,'Invalid JSON structure.');at++;}
  function string(){
    ws();requireValue(text[at]==='"','Expected JSON string.');
    const start=at++;
    while(at<text.length){
      const c=text[at++];
      if(c==='"'){
        const v=JSON.parse(text.slice(start,at));
        requireValue(typeof v==='string','Invalid JSON string.');
        return v;
      }
      if(c==='\\'){requireValue(at<text.length,'Incomplete JSON escape.');at++;}
      else requireValue(c.charCodeAt(0)>=32,'Unescaped JSON control character.');
    }
    throw Error('Unterminated JSON string.');
  }
  function value(depth){
    ws();requireValue(++nodes<=500000&&depth<=40,'JSON complexity budget exceeded.');
    const c=text[at];
    if(c==='"')return string();
    if(c==='{'){
      at++;ws();const obj=Object.create(null),keys=new Set();
      if(text[at]==='}'){at++;return obj;}
      while(true){
        const k=string();requireValue(!keys.has(k),'Duplicate JSON key.');keys.add(k);char(':');
        obj[k]=value(depth+1);ws();
        if(text[at]==='}'){at++;return obj;}char(',');
      }
    }
    if(c==='['){
      at++;ws();const arr=[];
      if(text[at]===']'){at++;return arr;}
      while(true){arr.push(value(depth+1));ws();if(text[at]===']'){at++;return arr;}char(',');}
    }
    for(const [token,v] of [['true',true],['false',false],['null',null]]){
      if(text.startsWith(token,at)){at+=token.length;return v;}
    }
    numberPattern.lastIndex=at;
    const match=numberPattern.exec(text);
    requireValue(match!==null,'Invalid JSON value.');
    const token=match[0];at+=token.length;const number=Number(token);
    requireValue(Number.isSafeInteger(number)&&!/[.eE]/.test(token),'Only exact integer fields are supported.');
    return number;
  }
  const parsed=value(0);ws();requireValue(at===text.length,'Trailing JSON input.');
  return parsed;
}
function common(unit){return Object.fromEntries(COMMON.map(k=>[k,unit[k]]));}
export async function makeWorkOrder(plan,planPin,protocol,protocolPin,unitId,arm,confirmed){
  requireValue(confirmed===true,'Explicit local work order preparation required.');
  await validateProtocol(plan,planPin,protocol,protocolPin);
  return buildWorkOrder(plan,planPin,protocol,protocolPin,unitId,arm);
}
async function buildWorkOrder(plan,planPin,protocol,protocolPin,unitId,arm){
  const u=studyUnit(plan,unitId);requireValue(ARMS.includes(arm),'Unknown arm.');
  const w=protocol.windows.find(r=>r.unit_id===unitId&&r.arm===arm);
  requireValue(w,'Missing frozen work window.');
  return seal(ORDER,{plan_sha256:planPin,protocol_sha256:protocolPin,unit_id:unitId,arm,operator_id:u.operators[arm],
    ...common(u),owg_evidence_artifact_sha256:arm==='owg'?u.owg_evidence_artifact_sha256:null,start_minute:w.start_minute,end_minute:w.end_minute,
    execution_authorized:false,external_sharing_authorized:false,truth_inventory_included:false},'order_sha256');
}
export async function inspectOrder(order,expected){
  await verify(order,expected,ORDER,'order_sha256');exact(order,ORDER_FIELDS,'work order');
  for(const k of ['plan_sha256','protocol_sha256',...ARTIFACT_PINS])pin(order[k],k);
  for(const k of ['unit_id','operator_id','model_id'])ident(order[k],k);
  requireValue(ARMS.includes(order.arm),'Unknown work order arm.');
  if(order.arm==='owg')pin(order.owg_evidence_artifact_sha256,'OWG evidence artifact');
  else requireValue(order.owg_evidence_artifact_sha256===null,'Native work order cannot include OWG evidence.');
  integer(order.start_minute,0,1000000000,'window start');integer(order.end_minute,0,1000000000,'window end');
  requireValue(order.end_minute>order.start_minute&&order.end_minute-order.start_minute<=90*24*60,'Invalid observation window.');
  requireValue(order.execution_authorized===false&&order.external_sharing_authorized===false&&order.truth_inventory_included===false,
    'Unexpected work order authority flags.');
  return order;
}
export function assignedArtifactFields(order){
  return order.arm==='owg'?[...ARTIFACT_PINS,'owg_evidence_artifact_sha256']:[...ARTIFACT_PINS];
}
export async function compareOrderArtifact(order,orderPin,field,file){
  await inspectOrder(order,orderPin);requireValue(assignedArtifactFields(order).includes(field),'Not a work-order artifact pin.');
  const actual=await fileDigest(file);
  return {field,actual_sha256:actual,expected_sha256:order[field],matches:actual===order[field],
    file_bytes:file.size,semantic_equivalence_verified:false};
}
function returnSpec(order,spec){
  requireValue(spec&&DISCOVERY_STATUSES.includes(spec.status),'Invalid discovery disposition.');
  if(spec.status!=='completed'){
    exact(spec,['status'],'incomplete work return');return {unit_id:order.unit_id,arm:order.arm,status:spec.status};
  }
  exact(spec,['status','request_sha256','output_sha256','candidates','scope_artifacts_matched_declared','assigned_context_only_declared'],
    'completed work return');
  pin(spec.request_sha256,'exact request digest');pin(spec.output_sha256,'exact output digest');
  const fields=assignedArtifactFields(order);
  exact(spec.scope_artifacts_matched_declared,fields,'scope artifact checks');
  requireValue(spec.assigned_context_only_declared===true,'Confirm only the assigned context was used.');
  for(const key of fields)requireValue(spec.scope_artifacts_matched_declared[key]===true,'Confirm each frozen scope artifact before returning a completed observation.');
  const candidates=array(spec.candidates,MAX_CANDIDATES,'returned candidates').map(c=>{
    exact(c,['candidate_id','description','output_sha256'],'returned candidate');
    ident(c.candidate_id,'candidate ID');textValue(c.description,4000,'candidate description');pin(c.output_sha256,'candidate artifact');
    return {...c};
  });
  index(candidates,c=>c.candidate_id,'candidate ID');
  return {unit_id:order.unit_id,arm:order.arm,status:spec.status,...common(order),operator_id:order.operator_id,
    request_sha256:spec.request_sha256,output_sha256:spec.output_sha256,candidates,
    owg_evidence_artifact_sha256:order.owg_evidence_artifact_sha256,assigned_context_only_declared:true};
}
export function workReturnTemplate(order){
  return {status:'completed',request_sha256:'',output_sha256:'',candidates:[],
    assigned_context_only_declared:false,scope_artifacts_matched_declared:Object.fromEntries(assignedArtifactFields(order).map(k=>[k,false]))};
}
export async function makeWorkReturn(order,orderPin,spec,confirmed){
  requireValue(confirmed===true,'Explicitly retain this complete returned discovery population.');
  await inspectOrder(order,orderPin);
  const observation=returnSpec(order,spec);
  return seal(RETURN,{order_sha256:orderPin,plan_sha256:order.plan_sha256,protocol_sha256:order.protocol_sha256,
    observation,scope_artifacts_matched_declared:spec.status==='completed'?{...spec.scope_artifacts_matched_declared}:null,
    provider_transport_attested:false,operator_identity_verified:false,candidate_extraction_verified:false,
    execution_authorized:false,external_sharing_authorized:false},'return_sha256');
}
export async function verifyWorkReturn(order,orderPin,value,expected){
  await inspectOrder(order,orderPin);await verify(value,expected,RETURN,'return_sha256');
  const o=value.observation;
  const spec=o.status==='completed'?{status:o.status,request_sha256:o.request_sha256,output_sha256:o.output_sha256,
    candidates:o.candidates,assigned_context_only_declared:o.assigned_context_only_declared,scope_artifacts_matched_declared:value.scope_artifacts_matched_declared}:{status:o.status};
  requireValue(equal(value,await makeWorkReturn(order,orderPin,spec,true)),'Work return differs from frozen arm scope.');
  return o;
}
export async function reconcileWorkReturns(plan,planPin,protocol,protocolPin,returns,confirmed){
  requireValue(confirmed===true,'Explicitly reconcile the selected arm work returns.');
  await validateProtocol(plan,planPin,protocol,protocolPin);
  array(returns,plan.units.length*2,'arm work returns');
  const observations=[],pins=[];
  const seen=new Set();
  for(const row of returns){
    exact(row,['work_order','order_sha256','work_return','return_sha256'],'arm return bundle');
    const order=row.work_order;
    const expected=await buildWorkOrder(plan,planPin,protocol,protocolPin,order.unit_id,order.arm);
    requireValue(equal(order,expected)&&row.order_sha256===expected.order_sha256,'Work order differs from frozen plan or protocol.');
    const obs=await verifyWorkReturn(order,row.order_sha256,row.work_return,row.return_sha256);
    const key=armKey(obs.unit_id,obs.arm);
    requireValue(!seen.has(key),'Duplicate study arm return.');seen.add(key);observations.push(obs);
    pins.push({unit_id:obs.unit_id,arm:obs.arm,order_sha256:row.order_sha256,return_sha256:row.return_sha256});
  }
  const discovery=await freezeDiscovery(plan,planPin,observations);
  return {discovery,return_pins:pins,missing_cells:plan.units.flatMap(u=>ARMS.filter(a=>!seen.has(armKey(u.unit_id,a)))
    .map(arm=>({unit_id:u.unit_id,arm}))),all_arms_returned:seen.size===plan.units.length*2,
    operator_identity_verified:false,transport_attested:false,execution_authorized:false};
}
export async function inspectBlindPacket(packet,expected){
  await verify(packet,expected,BLIND,'packet_sha256');
  exact(packet,['format','units','items','contains_private_business_context','arm_labels_removed','blinding_verified',
    'sharing_authorized','packet_sha256'],'independent review packet');
  requireValue(packet.contains_private_business_context===true&&packet.arm_labels_removed===true&&packet.blinding_verified===false&&
    packet.sharing_authorized===false,'Unexpected review authority flags.');
  const units=index(array(packet.units,100,'review units',1),u=>ident(u.unit_id,'review unit'),'review unit');
  let truthCount=0,textCount=0;
  for(const u of units.values()){
    exact(u,['unit_id','review_rubric_sha256','opportunities'],'review reference unit');pin(u.review_rubric_sha256,'rubric digest');
    const truth=index(array(u.opportunities,100,'reference opportunities',1),t=>ident(t.truth_id,'reference opportunity'),'reference opportunity');
    for(const t of truth.values()){
      exact(t,['truth_id','importance','evidence_sha256','description'],'reference opportunity');
      requireValue(['standard','critical'].includes(t.importance),'Invalid reference importance.');
      pin(t.evidence_sha256,'reference evidence');textValue(t.description,4000,'reference description');truthCount++;textCount+=t.description.length;
    }
  }
  requireValue(truthCount<=2000&&textCount<=2*1024*1024,'Reference population exceeds budget.');
  const items=index(array(packet.items,2000,'review candidates'),i=>ident(i.blind_id,'blind item'),'blind candidate');
  let candidateText=0;
  for(const i of items.values()){
    exact(i,['blind_id','unit_id','description'],'blinded candidate');requireValue(units.has(i.unit_id),'Unknown review unit.');
    textValue(i.description,4000,'candidate description');candidateText+=i.description.length;
  }
  requireValue(candidateText<=2*1024*1024,'Candidate descriptions exceed budget.');
  return {units,items};
}
export async function makeGrade(packet,packetPin,blindId,reviewerId,disposition,truthId,evidencePin){
  const basis=await inspectBlindPacket(packet,packetPin);
  return buildGrade(basis,blindId,reviewerId,disposition,truthId,evidencePin);
}
async function buildGrade({units,items},blindId,reviewerId,disposition,truthId,evidencePin){
  const item=items.get(blindId);requireValue(item,'Unknown blind item.');
  requireValue(GRADES.includes(disposition),'Unknown candidate disposition.');
  if(disposition==='unresolved')return {blind_id:blindId,disposition};
  ident(reviewerId,'reviewer ID');pin(evidencePin,'review evidence digest');
  const u=units.get(item.unit_id);
  if(disposition==='matched')requireValue(u.opportunities.some(t=>t.truth_id===truthId),'Reference opportunity outside candidate unit.');
  else requireValue(truthId===null,'Non-match cannot identify a reference opportunity.');
  return {blind_id:blindId,disposition,truth_id:truthId,reviewer_id:reviewerId,review_rubric_sha256:u.review_rubric_sha256,
    item_sha256:await digest(item),review_evidence_sha256:evidencePin};
}
export async function makeGradeReturn(packet,packetPin,reviewerId,grades,confirmed){
  requireValue(confirmed===true,'Explicit independent grade return confirmation required.');
  ident(reviewerId,'reviewer ID');const basis=await inspectBlindPacket(packet,packetPin),{items}=basis;
  array(grades,items.size,'candidate grades');
  const by=index(grades,r=>ident(r.blind_id,'grade item'),'grade item');
  const clean=[];
  for(const [bid,row] of by){
    requireValue(items.has(bid),'Unexpected candidate grade.');
    const expected=await buildGrade(basis,bid,reviewerId,row.disposition,row.truth_id??null,row.review_evidence_sha256??null);
    requireValue(equal(row,expected),'Review grade or exact item lineage changed.');clean.push(expected);
  }
  // Missing candidate grades are explicit unresolved entries. They never
  // silently disappear from the frozen review population.
  for(const bid of items.keys())if(!by.has(bid))clean.push({blind_id:bid,disposition:'unresolved'});
  clean.sort((a,b)=>a.blind_id<b.blind_id?-1:1);
  return seal(GRADES_FORMAT,{packet_sha256:packetPin,reviewer_id:reviewerId,grades:clean,
    reviewer_independence_verified:false,blinding_verified:false,execution_authorized:false,
    external_sharing_authorized:false},'grades_sha256');
}
export async function verifyGradeReturn(packet,packetPin,value,expected){
  await verify(value,expected,GRADES_FORMAT,'grades_sha256');
  requireValue(equal(value,await makeGradeReturn(packet,packetPin,value.reviewer_id,value.grades,true)),
    'Independent grade return changed.');
  return value;
}
export async function reconcileGradeReturn(plan,planPin,discovery,discoveryPin,packet,packetPin,key,keyPin,gradeReturn,gradePin){
  await verifyGradeReturn(packet,packetPin,gradeReturn,gradePin);
  const basis={plan,planPin,discovery,discoveryPin,packet,packetPin,key,keyPin,
    reviewerId:gradeReturn.reviewer_id,grades:gradeReturn.grades};
  const report=await reviewDiscovery(plan,planPin,discovery,discoveryPin,packet,packetPin,key,keyPin,
    gradeReturn.reviewer_id,gradeReturn.grades,true);
  return {basis,report,grade_return_sha256:gradePin};
}
