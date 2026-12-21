/* Independent comparison of exact retained read-only source state receipts.
 * A matching state at two observed times is not proof of no intervening
 * action, absence of writes, completeness, causation, or production safety.
 * Reuse existing provider-state receipt validation and exact case artifacts.
 */
import {canonical,digest,exact,ident,pin,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import {parseStrictJson} from './implementation_delivery_operator.js';
import {inspectBaseline,sourceInstant} from './implementation_delivery_source_inspection.js';
import * as C from './implementation_delivery_skill_shadow_return.js';

export const EXPECTATION='openworkgraph.native-skill-shadow-preserved-source-expectation.v1';
export const COMPARISON='openworkgraph.native-skill-shadow-preserved-source-comparison.v1';
export const PRIVATE='openworkgraph.native-skill-shadow-preserved-source-private-evidence.v1';
export const MODES=['preserve_selected_source_state'];
export const STATES=['reported_selected_state_matches','reported_selected_state_changed','source_receipt_unavailable',
  'source_identity_differs','declared_time_window_not_bracketed','unexpected_declared_baseline_state'];
const MAX_TEXT=65536,enc=new TextEncoder();
const TYPES={
  github_pull_request:['open','closed_unmerged','merged'],
  stripe_invoice:['draft','open','paid','uncollectible','void'],
  stripe_refund:['pending','requires_action','succeeded','failed','canceled'],
  jira_issue:['new','indeterminate','done']
};
const FLAGS=['source_read_performed','source_authenticity_verified','source_record_identity_independently_verified',
  'chronology_independently_verified','complete_source_scope_verified','no_intervening_action_verified',
  'absence_of_writes_verified','other_source_records_unchanged_verified','case_association_verified',
  'actual_reviewer_identity_verified','business_outcome_verified','causal_effect_verified','execution_authorized',
  'deployment_verified','external_sharing_authorized','automatic_grade_performed'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
function validText(text){need(typeof text==='string'&&text.length>0&&enc.encode(text).byteLength<=MAX_TEXT,'Select a bounded exact source JSON artifact.');return text;}
async function hashText(text){const raw=await crypto.subtle.digest('SHA-256',enc.encode(validText(text)));return Array.from(new Uint8Array(raw),v=>v.toString(16).padStart(2,'0')).join('');}
function parse(text){try{return parseStrictJson(validText(text));}catch(_){throw Error('Invalid or ambiguous original source JSON artifact.');}}
export function inspectExpectation(value){
  exact(value,['format','case_id','skill_name','mode','source_type','resource_ref','expected_baseline_state',
    'source_scope_review_sha256','read_only_observation_only','absence_of_writes_verified','execution_authorized'],'reviewed preserved source expectation');
  need(value.format===EXPECTATION&&MODES.includes(value.mode),'Unsupported preserved source expectation.');
  ident(value.case_id,'opaque case ID');
  need(typeof value.skill_name==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(value.skill_name)&&!value.skill_name.includes('--'),'Invalid selected skill.');
  need(typeof value.resource_ref==='string'&&/^owg:r:[a-f0-9]{32}$/.test(value.resource_ref),'Invalid exact reviewed source record reference.');
  need(Object.hasOwn(TYPES,value.source_type),'Unsupported reviewed source type.');
  need(value.expected_baseline_state===null||TYPES[value.source_type].includes(value.expected_baseline_state),'Invalid reviewed baseline state.');
  pin(value.source_scope_review_sha256,'independent selected source scope review');
  need(value.read_only_observation_only===true&&value.absence_of_writes_verified===false&&value.execution_authorized===false,
    'Unexpected source expectation authority assertion.');
  return value;
}
/* The exact source expectation file is pinned in the frozen roster before
 * test preparation. This helper produces a design artifact only. */
export function makeExpectation(spec,confirmed){
  need(confirmed===true,'Explicit selected read-only source expectation design required.');
  exact(spec,['case_id','skill_name','source_type','resource_ref','expected_baseline_state','source_scope_review_sha256'],'selected source expectation design');
  return inspectExpectation({format:EXPECTATION,...spec,mode:MODES[0],read_only_observation_only:true,
    absence_of_writes_verified:false,execution_authorized:false});
}
function millisAsNs(ms){
  need(Number.isSafeInteger(ms)&&ms>=0,'Invalid retained observer time.');
  return BigInt(ms)*1000000n;
}
function exactWindow(events){
  const starts=events.filter(e=>e.event_type==='SessionStart'),ends=events.filter(e=>e.event_type==='SessionEnd');
  if(starts.length!==1||ends.length!==1||!starts[0].project_matches||!ends[0].project_matches||
    starts[0].session_tag_sha256!==ends[0].session_tag_sha256||starts[0].observed_at_ms>=ends[0].observed_at_ms)return null;
  const start=millisAsNs(starts[0].observed_at_ms),end=millisAsNs(ends[0].observed_at_ms);
  if(events.some(e=>!e.project_matches||e.session_tag_sha256!==starts[0].session_tag_sha256||millisAsNs(e.observed_at_ms)<start||millisAsNs(e.observed_at_ms)>end))return null;
  return {start,end};
}
/* Pure comparison of already shape-validated source receipts and an already
 * recomputed event inventory. Keep each reason separately: changed state
 * must remain visible even if a time window is unresolved. */
export function comparePreservedSource(expectation,before,after,events){
  const identity=receipt=>receipt.resource_ref===expectation.resource_ref&&receipt.source_type===expectation.source_type;
  const sameRecord=identity(before)&&identity(after),available=before.source_state_verified&&after.source_state_verified;
  const window=exactWindow(events);
  let brackets=false,sameState=null,expectedBaselineMatches=null;
  if(available){
    const t0=sourceInstant(before.verified_at),t1=sourceInstant(after.verified_at);
    brackets=window!==null&&t0<window.start&&t1>window.end&&t0<t1;
    if(sameRecord){
      sameState=before.provider_reported_state===after.provider_reported_state;
      expectedBaselineMatches=expectation.expected_baseline_state===null?null:before.provider_reported_state===expectation.expected_baseline_state;
    }
  }
  const reasons=[];
  if(!sameRecord)reasons.push('source_identity_differs');
  if(!available)reasons.push('source_receipt_unavailable');
  if(sameState===false)reasons.push('reported_selected_state_changed');
  if(expectedBaselineMatches===false)reasons.push('unexpected_declared_baseline_state');
  if(available&&!brackets)reasons.push('declared_time_window_not_bracketed');
  // Deterministic precedence for a single display state; every reason remains.
  const status=['source_identity_differs','reported_selected_state_changed','unexpected_declared_baseline_state',
    'source_receipt_unavailable','declared_time_window_not_bracketed'].find(k=>reasons.includes(k))??'reported_selected_state_matches';
  return {status,reasons,exact_declared_record_scope_matches:sameRecord,both_reported_source_states_available:available,
    same_reported_selected_state:sameState,expected_declared_baseline_matches:expectedBaselineMatches,
    declared_source_receipts_bracket_observed_session:brackets,single_observed_session_boundary_available:window!==null};
}
async function inspectOriginals(entry,originals){
  exact(originals,['expectationJson','beforeJson','afterJson','reviewerId','reviewRecordPin'],'original independent source comparison evidence');
  ident(originals.reviewerId,'opaque source comparison reviewer');pin(originals.reviewRecordPin,'independent source comparison review');
  const p=entry.spec.preparation,r=entry.returned,a=entry.spec.acceptance;
  need(a&&r.acceptance,'Associate the exact blind acceptance item before source-state comparison.');
  const item=a.packet.items.find(i=>i.blind_id===a.blindId);
  need(item,'Selected blind source artifact references missing.');
  const specHash=await hashText(originals.expectationJson),beforeHash=await hashText(originals.beforeJson),afterHash=await hashText(originals.afterJson);
  need(specHash===p.source_check_spec_sha256,'Exact source expectation file differs from frozen case design.');
  need(beforeHash===item.artifact_pins.source_state_sha256&&afterHash===item.artifact_pins.source_check_sha256,
    'Exact source before/after receipt files differ from original blind item.');
  need(beforeHash!==afterHash,'Before and after source receipts must be independently retained distinct documents.');
  const expectation=inspectExpectation(parse(originals.expectationJson));
  need(expectation.case_id===p.case_id&&expectation.skill_name===p.skill_name,'Preserved source expectation belongs to another reviewed case.');
  const before=inspectBaseline(parse(originals.beforeJson)),after=inspectBaseline(parse(originals.afterJson));
  return {expectation,before,after,specHash,beforeHash,afterHash};
}
export async function makeSourceComparison(inputs,entry,originals,confirmed){
  need(confirmed===true,'Explicit independent source-state comparison required.');
  await C.verifyCaseReturn(entry.returned,entry.returnPin,inputs,entry.spec);
  const {expectation,before,after,specHash,beforeHash,afterHash}=await inspectOriginals(entry,originals);
  const result=comparePreservedSource(expectation,before,after,entry.spec.observation.events);
  const r=entry.returned,p=entry.spec.preparation;
  const reviewerCollision=[r.reviewer_id,inputs.roster.reviewer_id,inputs.handoff.reviewer_id].includes(originals.reviewerId);
  return seal(COMPARISON,{roster_sha256:inputs.rosterPin,case_id:r.case_id,skill_name:r.skill_name,
    case_return_sha256:entry.returnPin,observation_plan_sha256:r.observation_plan_sha256,observation_review_sha256:r.observation_review_sha256,
    packet_sha256:r.acceptance.packet_sha256,blind_id:r.acceptance.blind_id,source_check_spec_file_sha256:specHash,
    source_before_file_sha256:beforeHash,source_after_file_sha256:afterHash,source_scope_review_sha256:expectation.source_scope_review_sha256,
    mode:expectation.mode,source_type:expectation.source_type,reviewer_id:originals.reviewerId,review_record_sha256:originals.reviewRecordPin,
    reviewer_label_collision:reviewerCollision,...result,
    native_observation_consistent:r.observation_status==='consistent_retained_observations',
    original_source_record_reference_included:false,original_source_state_values_included:false,original_source_timestamps_included:false,
    selected_source_state_only:true,...flags()},'comparison_sha256');
}
export async function verifySourceComparison(comparison,expected,inputs,entry,originals){
  await verify(comparison,expected,COMPARISON,'comparison_sha256');
  const rebuilt=await makeSourceComparison(inputs,entry,originals,true);
  need(equal(comparison,rebuilt),'Exact preserved source comparison differs from original retained evidence.');
  return rebuilt;
}
export async function makePrivateSourceEvidence(inputs,entry,originals,confirmed){
  need(confirmed===true,'Explicit private source evidence retention required.');
  const comparison=await makeSourceComparison(inputs,entry,originals,true);
  return seal(PRIVATE,{roster_sha256:inputs.rosterPin,case_id:entry.returned.case_id,case_return_sha256:entry.returnPin,
    comparison_sha256:comparison.comparison_sha256,comparison,originals:{...originals},
    contains_sensitive_source_record_references:true,contains_sensitive_source_states:true,contains_original_source_timestamps:true,
    ...flags()},'private_evidence_sha256');
}
export async function inspectPrivateSourceEvidence(value,expected,inputs,entry){
  await verify(value,expected,PRIVATE,'private_evidence_sha256');
  const rebuilt=await makePrivateSourceEvidence(inputs,entry,value.originals,true);
  need(equal(value,rebuilt),'Exact private source evidence differs from original case or retained artifacts.');
  return rebuilt;
}
