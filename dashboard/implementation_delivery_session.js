/* Private resumable coordinator state for #1663 implementation delivery study.
 * A checkpoint includes private truth, operators and blind mappings. It is
 * never a reviewer/participant export, and it carries no approval.
 */
import * as study from './implementation_delivery_study.js';
import * as execution from './implementation_delivery_execution.js';
import * as operator from './implementation_delivery_operator.js';

export const CHECKPOINT='openworkgraph.implementation-delivery-private-checkpoint.v1';
export const STAGES=Object.freeze(['enrollment','protocol','discovery','blind_review','delivery','report']);
const STATE_FIELDS=Object.freeze(['plan','plan_pin','protocol','protocol_pin','returns','blind_packet','blind_packet_pin',
  'private_key','private_key_pin','grade_return','grade_return_pin','ledger','ledger_pin']);
const EMPTY=Object.freeze({protocol:null,protocol_pin:null,returns:[],blind_packet:null,blind_packet_pin:null,
  private_key:null,private_key_pin:null,grade_return:null,grade_return_pin:null,ledger:null,ledger_pin:null});
const {requireValue,exact,pin,equal,array,verify,seal,armKey}=study;

function copy(value){return JSON.parse(study.canonical(value));}
function paired(value,field){
  requireValue((value[field]===null)===(value[field+'_pin']===null),'Missing '+field+' document or independent pin.');
  if(value[field]!==null)pin(value[field+'_pin'],field+' pin');
}
export async function begin(plan,planPin){
  await study.validateStudy(plan,planPin);
  return {plan:copy(plan),plan_pin:planPin,...copy(EMPTY)};
}
function resetFrom(value,stage){
  const next=copy(value);
  if(stage==='protocol'){
    next.protocol=null;next.protocol_pin=null;next.returns=[];
  }else if(stage==='discovery')next.returns=[];
  if(['protocol','discovery','blind_review'].includes(stage)){
    next.blind_packet=null;next.blind_packet_pin=null;next.private_key=null;next.private_key_pin=null;
  }
  if(['protocol','discovery','blind_review','grades'].includes(stage)){
    next.grade_return=null;next.grade_return_pin=null;
  }
  if(['protocol','discovery','blind_review','grades','delivery'].includes(stage)){
    next.ledger=null;next.ledger_pin=null;
  }
  return next;
}
export function downstream(value,stage){
  if(stage==='protocol')return value.protocol!==null||value.returns.length>0;
  if(stage==='discovery')return value.returns.length>0||value.blind_packet!==null;
  if(stage==='blind_review')return value.blind_packet!==null||value.grade_return!==null;
  if(stage==='grades')return value.grade_return!==null||value.ledger!==null;
  if(stage==='delivery')return value.ledger!==null;
  return false;
}
export async function derive(value){
  exact(value,STATE_FIELDS,'private coordinator state');
  const plan=value.plan,planPin=value.plan_pin;
  await study.validateStudy(plan,planPin);
  for(const field of ['protocol','blind_packet','private_key','grade_return','ledger'])paired(value,field);
  requireValue((value.blind_packet===null)===(value.private_key===null),'Both blind packet and private mapping are required.');
  array(value.returns,plan.units.length*2,'arm returns');
  const out={stage:'protocol',plan,protocol:null,discovery:null,return_coverage:null,discovery_review:null,basis:null,delivery_report:null,
    missing_cells:plan.units.flatMap(u=>study.ARMS.map(arm=>({unit_id:u.unit_id,arm})))};
  if(value.protocol===null){
    requireValue(!value.returns.length&&value.blind_packet===null&&value.grade_return===null&&value.ledger===null,
      'Downstream artifacts cannot exist before the protocol.');
    return out;
  }
  await execution.validateProtocol(plan,planPin,value.protocol,value.protocol_pin);
  out.protocol=value.protocol;out.stage='discovery';
  const collected=await operator.reconcileWorkReturns(plan,planPin,value.protocol,value.protocol_pin,value.returns,true);
  out.discovery=collected.discovery;out.return_coverage=collected;out.missing_cells=collected.missing_cells;
  if(value.blind_packet===null){
    requireValue(value.grade_return===null&&value.ledger===null,'Review packet and private mapping required before downstream artifacts.');
    return out;
  }
  await study.verifyBlind(plan,planPin,collected.discovery,collected.discovery.discovery_sha256,value.blind_packet,
    value.blind_packet_pin,value.private_key,value.private_key_pin);
  out.stage='blind_review';
  if(value.grade_return===null){
    requireValue(value.ledger===null,'Independent grades required before implementation delivery review.');
    return out;
  }
  const grades=await operator.reconcileGradeReturn(plan,planPin,collected.discovery,collected.discovery.discovery_sha256,
    value.blind_packet,value.blind_packet_pin,value.private_key,value.private_key_pin,value.grade_return,value.grade_return_pin);
  out.discovery_review=grades.report;out.basis=grades.basis;out.stage='delivery';
  if(value.ledger===null)return out;
  out.delivery_report=await execution.reportDelivery(out.basis,out.discovery_review.review_sha256,
    value.protocol,value.protocol_pin,value.ledger,value.ledger_pin,true);
  out.stage='report';
  return out;
}
function confirmReplace(value,stage,confirmed){
  requireValue(!downstream(value,stage)||confirmed===true,'Replacing this stage invalidates downstream review artifacts; confirm explicitly.');
}
export async function setProtocol(value,protocol,protocolPin,confirmed=false){
  await derive(value);await execution.validateProtocol(value.plan,value.plan_pin,protocol,protocolPin);
  if(value.protocol_pin===protocolPin&&equal(value.protocol,protocol))return copy(value);
  confirmReplace(value,'protocol',confirmed);
  const next=resetFrom(value,'protocol');
  next.protocol=copy(protocol);next.protocol_pin=protocolPin;
  await derive(next);return next;
}
export async function setReturn(value,bundle,independentReturnPin,{replace=false,clearReview=false}={}){
  await derive(value);
  requireValue(value.protocol!==null,'Freeze the protocol first.');
  exact(bundle,['work_order','order_sha256','work_return','return_sha256'],'arm return bundle');
  pin(independentReturnPin,'independent arm return digest');
  requireValue(bundle.return_sha256===independentReturnPin,'Arm return differs from retained independent digest.');
  const order=bundle.work_order,cell=armKey(order.unit_id,order.arm);
  const old=value.returns.find(r=>armKey(r.work_order.unit_id,r.work_order.arm)===cell);
  if(old&&equal(old,bundle))return copy(value);
  requireValue(!old||replace===true,'This arm already has a return; confirm replacement explicitly.');
  requireValue(value.blind_packet===null||clearReview===true,'A blind packet already exists; changing the population requires clearing the old review.');
  const next=resetFrom(value,'blind_review');
  next.returns=value.returns.filter(r=>armKey(r.work_order.unit_id,r.work_order.arm)!==cell).map(copy);
  next.returns.push(copy(bundle));
  next.returns.sort((a,b)=>armKey(a.work_order.unit_id,a.work_order.arm)<armKey(b.work_order.unit_id,b.work_order.arm)?-1:1);
  await derive(next);return next;
}
export async function removeReturn(value,unit,arm,clearReview=false){
  await derive(value);
  const cell=armKey(unit,arm);
  requireValue(value.returns.some(r=>armKey(r.work_order.unit_id,r.work_order.arm)===cell),'No selected arm return.');
  requireValue(value.blind_packet===null||clearReview===true,'Removing an arm invalidates the blind review; confirm explicitly.');
  const next=resetFrom(value,'blind_review');
  next.returns=value.returns.filter(r=>armKey(r.work_order.unit_id,r.work_order.arm)!==cell).map(copy);
  await derive(next);return next;
}
export async function setBlind(value,packet,packetPin,key,keyPin,confirmed=false){
  const current=await derive(value);
  requireValue(current.discovery!==null,'Freeze the protocol and reconcile the discovery population.');
  await study.verifyBlind(value.plan,value.plan_pin,current.discovery,current.discovery.discovery_sha256,
    packet,packetPin,key,keyPin);
  if(value.blind_packet_pin===packetPin&&value.private_key_pin===keyPin)return copy(value);
  confirmReplace(value,'blind_review',confirmed);
  const next=resetFrom(value,'blind_review');
  next.blind_packet=copy(packet);next.blind_packet_pin=packetPin;next.private_key=copy(key);next.private_key_pin=keyPin;
  await derive(next);return next;
}
export async function generateBlind(value,confirmed=false){
  const current=await derive(value);
  requireValue(confirmed===true&&current.discovery!==null,'Explicitly freeze this candidate population for independent review.');
  confirmReplace(value,'blind_review',confirmed);
  const result=await study.makeBlindPacket(value.plan,value.plan_pin,current.discovery,current.discovery.discovery_sha256,true);
  return setBlind(value,result.packet,result.packet.packet_sha256,result.key,result.key.key_sha256,confirmed);
}
export async function setGrades(value,returned,gradePin,confirmed=false){
  const current=await derive(value);
  requireValue(value.blind_packet!==null&&current.discovery!==null,'Prepare the independent review packet first.');
  await operator.verifyGradeReturn(value.blind_packet,value.blind_packet_pin,returned,gradePin);
  if(value.grade_return_pin===gradePin&&equal(value.grade_return,returned))return copy(value);
  confirmReplace(value,'grades',confirmed);
  const next=resetFrom(value,'grades');
  next.grade_return=copy(returned);next.grade_return_pin=gradePin;await derive(next);return next;
}
export async function setLedger(value,ledger,ledgerPin,confirmed=false){
  const current=await derive(value);
  requireValue(current.basis!==null,'Reconcile independent discovery grades before delivery review.');
  await execution.validateLedger(current.basis,current.discovery_review.review_sha256,value.protocol,value.protocol_pin,ledger,ledgerPin);
  if(value.ledger_pin===ledgerPin&&equal(value.ledger,ledger))return copy(value);
  confirmReplace(value,'delivery',confirmed);
  const next=resetFrom(value,'delivery');
  next.ledger=copy(ledger);next.ledger_pin=ledgerPin;await derive(next);return next;
}
export async function freezeLedgerSpec(value,spec,confirmed=false){
  const current=await derive(value);
  requireValue(current.basis!==null,'Reconcile independent discovery grades before delivery review.');
  const ledger=await execution.freezeLedger(current.basis,current.discovery_review.review_sha256,
    value.protocol,value.protocol_pin,spec,true);
  return setLedger(value,ledger,ledger.ledger_sha256,confirmed);
}
export async function checkpoint(value,confirmed){
  requireValue(confirmed===true,'Explicit private checkpoint export confirmation required.');
  const current=await derive(value);
  return seal(CHECKPOINT,{state:copy(value),stage:current.stage,contains_private_truth:true,
    contains_private_blind_mapping:value.private_key!==null,external_sharing_authorized:false,
    execution_authorized:false,approval_restored:false},'checkpoint_sha256');
}
export async function restore(checkpointValue,expected,confirmed){
  requireValue(confirmed===true,'Explicit private checkpoint restore confirmation required.');
  await verify(checkpointValue,expected,CHECKPOINT,'checkpoint_sha256');
  const expectedValue=await checkpoint(checkpointValue.state,true);
  requireValue(equal(expectedValue,checkpointValue),'Checkpoint state, artifact lineage or authority flags changed.');
  const state=copy(checkpointValue.state),derived=await derive(state);
  return {state,derived,approval_restored:false};
}
