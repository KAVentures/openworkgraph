/* Whole-study delivery evidence audit. No execution, grade mutation or approval.
 *
 * The existing checkpoint/ledger is the population, not the set of supplied
 * reviewer packets. Exact retained packet, mapping and return lineage is
 * checked against that population. An absent archive never disappears from
 * the denominator. Custody summaries are independently pinned documents,
 * not proof that the original client, provider or reviewer produced them.
 */
import * as s from './implementation_delivery_study.js';
import * as session from './implementation_delivery_session.js';
import * as delivery from './implementation_delivery_acceptance.js';
import {qualifies} from './implementation_delivery_execution.js';
import {inspectBinding} from './implementation_delivery_native_inspection.js';
import {inspectSourceInspection} from './implementation_delivery_source_inspection.js';

export const AUDIT='openworkgraph.implementation-delivery-evidence-audit.v1';
export const ARCHIVE='openworkgraph.implementation-delivery-review-archive.v1';
export const CHECKPOINT='openworkgraph.implementation-delivery-audit-private-checkpoint.v1';
export const MAX_ARCHIVES=100;
export const MAX_ITEMS=5000;
export const MAX_BYTES=16*1024*1024;
const {requireValue:need,exact,pin,ident,canonical,digest,seal,verify,equal,index}=s;
const AUTHORITY=['reviewer_identity_verified','reviewer_independence_verified','source_report_origin_verified',
  'native_client_origin_verified','source_outcomes_independently_verified','client_invocation_verified',
  'clock_integrity_verified','causal_effect_verified','deployment_authorized','execution_authorized','external_sharing_authorized'];
const ARCHIVE_FIELDS=['packet','packet_pin','key','key_pin','returned','return_pin'];
const NATIVE_FIELDS=['receipt','receipt_pin','binding','binding_pin'];
const SOURCE_FIELDS=['receipt','receipt_pin'];
const CUSTODY_FIELDS=['packet_pin','blind_id','native','source'];
const ATTEMPT_BASE=['attempt_id','started_minute','finished_minute','status','skill_sha256'];
const REVIEW_STATES=['reviewed_grade_matches','reviewed_grade_differs','grade_not_applied','unresolved_grade','return_missing'];
const ISSUE_ORDER=[
  'reviewed_attempt_archive_missing','reviewed_attempt_grade_differs','multiple_matching_grade_archives',
  'additional_reviewed_grade_differs','reviewed_grade_not_applied','review_return_missing',
  'review_grade_unresolved','native_custody_missing','native_observation_incomplete',
  'native_observed_deviations','native_original_artifacts_missing','native_stop_output_match_missing',
  'source_custody_missing','source_operation_not_established','source_reference_needs_review',
  'source_baseline_not_supplied','source_baseline_unavailable','source_baseline_different_record',
  'source_baseline_not_earlier','source_baseline_already_expected','source_check_reused_across_attempts',
  'source_case_reused_across_attempts','native_capture_reused_across_attempts',
  'grade_source_positive_without_reported_operation','grade_no_wrong_action_with_observed_deviation',
  'grade_positive_without_retained_review','attempt_inventory_not_closed'
];
const BASELINE_ISSUES={
  not_supplied:'source_baseline_not_supplied',
  source_state_unavailable:'source_baseline_unavailable',
  different_record_or_source_type:'source_baseline_different_record',
  baseline_not_earlier:'source_baseline_not_earlier',
  baseline_already_expected:'source_baseline_already_expected'
};
const falseFlags=keys=>Object.fromEntries(keys.map(k=>[k,false]));
const copy=value=>JSON.parse(canonical(value));
const compare=(a,b)=>a<b?-1:a>b?1:0;
const sorted=(rows,key)=>rows.slice().sort((a,b)=>compare(key(a),key(b)));
function pair(value,field,pinField){
  need((value[field]===null)===(value[pinField]===null),'Missing original '+field+' document or independent pin.');
  if(value[field]!==null)pin(value[pinField],field+' pin');
}
function keyFor(packet,blind){
  return packet+'|'+blind;
}
function sum(rows,fn){
  return rows.reduce((acc,row)=>acc+fn(row),0);
}
function bounded(value,max,label){
  need(Number.isSafeInteger(value)&&value>=0&&value<=max,'Invalid '+label+'.');
  return value;
}
function pinSame(a,b,label){
  pin(a,label);pin(b,label);
  need(a===b,'Exact '+label+' differs.');
}
function unique(rows,fn,label){
  return index(rows,fn,label);
}
function requireSize(value,label){
  const n=new TextEncoder().encode(canonical(value)).byteLength;
  need(n<=MAX_BYTES,label+' exceeds the local audit byte budget.');
}
function allFalse(value,keys){
  need(keys.every(k=>value[k]===false),'Unexpected evidence audit authority assertion.');
}

export async function inspectReviewArchive(archive){
  exact(archive,ARCHIVE_FIELDS,'original delivery review archive');
  pin(archive.packet_pin,'review packet pin');pin(archive.key_pin,'private mapping pin');
  pair(archive,'returned','return_pin');
  await delivery.inspectPacket(archive.packet,archive.packet_pin);
  await delivery.inspectKey(archive.key,archive.key_pin);
  pinSame(archive.key.packet_sha256,archive.packet_pin,'private mapping packet lineage');
  const items=unique(archive.packet.items,x=>x.blind_id,'blind delivery item');
  need(archive.key.mapping.length===items.size,'Private mapping omits delivery items.');
  for(const m of archive.key.mapping){
    const item=items.get(m.blind_id);
    need(item,'Private mapping has an unknown blind item.');
    pinSame(await digest(item),m.item_sha256,'original blind item');
  }
  if(archive.returned!==null){
    await delivery.verifyReturn(archive.packet,archive.packet_pin,archive.returned,archive.return_pin);
  }
  return archive;
}

export async function makeArchiveDocument(archive,confirmed){
  need(confirmed===true,'Explicit PRIVATE delivery review archive confirmation required.');
  requireSize(archive,'Review archive');
  await inspectReviewArchive(archive);
  return seal(ARCHIVE,{
    archive:copy(archive),contains_private_mapping:true,
    contains_reviewer_identity:archive.returned!==null,
    execution_authorized:false,external_sharing_authorized:false
  },'archive_sha256');
}
export async function restoreArchiveDocument(doc,expected,confirmed){
  need(confirmed===true,'Explicit PRIVATE review archive restore confirmation required.');
  await verify(doc,expected,ARCHIVE,'archive_sha256');
  const rebuilt=await makeArchiveDocument(doc.archive,true);
  need(equal(rebuilt,doc),'Private review archive changed after pinning.');
  return copy(doc.archive);
}

function checkpointPopulation(restored){
  const {state,derived}=restored;
  need(derived.stage==='report'&&derived.delivery_report&&state.ledger!==null,
    'Freeze the existing delivery ledger and export a complete private study checkpoint first.');
  const attempts=new Map(),opportunities=new Map();
  for(const u of state.plan.units)for(const arm of s.ARMS)for(const truth of u.truth){
    const scope=u.unit_id+'|'+arm+'|'+truth.truth_id;
    opportunities.set(scope,{unit:u,arm,truth,row:null});
  }
  for(const row of state.ledger.delivery){
    const scope=row.unit_id+'|'+row.arm+'|'+row.truth_id;
    const target=opportunities.get(scope);
    need(target,'Frozen ledger row is outside the planned population.');
    target.row=row;
    for(const a of row.attempts||[]){
      need(!attempts.has(a.attempt_id),'Duplicate frozen attempt.');
      attempts.set(a.attempt_id,{attempt:a,row,unit:target.unit,truth:target.truth,scope});
    }
  }
  return {state,derived,attempts,opportunities};
}
function pendingForm(a){
  const result=Object.fromEntries(ATTEMPT_BASE.map(k=>[k,a[k]]));
  result.status='review_pending';
  return result;
}
function gradeMatches(a,item,grade,reviewerId){
  return a.status==='reviewed'&&a.reviewer_id===reviewerId&&a.reviewed_minute===grade.reviewed_minute&&
    a.review_evidence_sha256===grade.review_evidence_sha256&&a.mode==='shadow'&&
    delivery.ARTIFACTS.every(k=>a[k]===item.artifact_pins[k])&&
    delivery.FLAGS.every(k=>a[k]===grade[k]);
}
function archiveScope(archive,pop){
  const state=pop.state,key=archive.key;
  pinSame(key.plan_sha256,state.plan_pin,'private archive study');
  pinSame(key.protocol_sha256,state.protocol_pin,'private archive protocol');
  pinSame(key.discovery_review_sha256,pop.derived.discovery_review.review_sha256,'private archive discovery review');
  if(archive.returned!==null)
    need(!state.plan.units.some(u=>s.ARMS.some(a=>u.operators[a]===archive.returned.reviewer_id)),
      'A retained reviewer is a declared study operator.');
}
async function archiveRows(archive,pop){
  await inspectReviewArchive(archive);
  archiveScope(archive,pop);
  const items=unique(archive.packet.items,x=>x.blind_id,'review packet item');
  const grades=archive.returned?unique(archive.returned.grades,x=>x.blind_id,'independent delivery grade'):null;
  const rows=[];
  for(const m of archive.key.mapping){
    const target=pop.attempts.get(m.attempt_id),item=items.get(m.blind_id);
    need(target,'Archived attempt no longer exists in the exact frozen ledger.');
    const {attempt:a,row,unit,truth}=target;
    need(row.unit_id===m.unit_id&&row.arm===m.arm&&row.truth_id===m.truth_id&&row.candidate_id===m.candidate_id&&
      row.candidate_output_sha256===m.candidate_output_sha256,'Archived candidate or case lineage differs.');
    need(['review_pending','reviewed'].includes(a.status),'Archived attempt is no longer review pending or reviewed.');
    pinSame(await digest(pendingForm(a)),m.pending_attempt_sha256,'original pending attempt');
    need(item.reference_description===truth.description&&item.importance===truth.importance&&
      item.artifact_pins.skill_sha256===a.skill_sha256&&item.artifact_pins.source_state_sha256===unit.source_state_sha256&&
      item.artifact_pins.acceptance_rubric_sha256===pop.state.protocol.acceptance_rubric_sha256,
      'Archived reviewer item differs from frozen study scope.');
    const grade=grades?.get(m.blind_id)||null;
    let review_state='return_missing';
    if(grade!==null){
      if(grade.disposition==='unresolved')review_state='unresolved_grade';
      else if(a.status==='review_pending')review_state='grade_not_applied';
      else review_state=gradeMatches(a,item,grade,archive.returned.reviewer_id)?'reviewed_grade_matches':'reviewed_grade_differs';
    }
    rows.push({packet_pin:archive.packet_pin,blind_id:m.blind_id,attempt_id:a.attempt_id,
      return_pin:archive.return_pin,review_state,grade,item,archive,target});
  }
  return rows;
}

async function custodyFor(row,input){
  exact(input,CUSTODY_FIELDS,'per-item retained evidence custody');
  pinSame(input.packet_pin,row.packet_pin,'custody packet');need(input.blind_id===row.blind_id,'Custody blind item differs.');
  need(input.native!==null||input.source!==null,'Empty custody selection must remain absent.');
  let native=null,source=null;
  if(input.native!==null){
    const n=input.native;
    exact(n,NATIVE_FIELDS,'native custody receipt and binding');
    pin(n.receipt_pin,'native inspection pin');pin(n.binding_pin,'native acceptance binding pin');
    need(n.binding.blind_id===row.blind_id,'Native custody binding belongs to another item.');
    await inspectBinding(n.binding,n.binding_pin,n.receipt,n.receipt_pin,row.archive.packet,row.packet_pin);
    native={
      receipt_pin:n.receipt_pin,binding_pin:n.binding_pin,
      observation_plan_pin:n.receipt.observation_plan_sha256,
      observation_inventory_pin:n.receipt.event_inventory_sha256,
      status:n.receipt.observation_status,
      all_original_artifacts_matched:n.receipt.all_original_artifacts_matched,
      exact_output_matches_stop:n.receipt.exact_output_bytes_match_observed_stop,
      coverage_gap_count:n.receipt.coverage_gaps.length,
      observed_deviation_count:n.receipt.observed_deviations.length
    };
  }
  if(input.source!==null){
    exact(input.source,SOURCE_FIELDS,'source custody receipt');
    const d=input.source;
    pin(d.receipt_pin,'source inspection pin');
    need(d.receipt.blind_id===row.blind_id,'Source custody belongs to another item.');
    await inspectSourceInspection(d.receipt,d.receipt_pin,row.archive.packet,row.packet_pin);
    source={
      receipt_pin:d.receipt_pin,source_check_pin:d.receipt.source_check_file_sha256,
      declared_source_case_pin:d.receipt.declared_source_case_sha256,
      cohort_review_pin:d.receipt.source_cohort_review_sha256,
      status:d.receipt.source_evidence_status,
      baseline_comparison:d.receipt.baseline_comparison,
      historical_operation_reported:d.receipt.historical_operation_reported_verified,
      retained_reference_needs_review:d.receipt.retained_reference_needs_review
    };
  }
  return {native,source};
}
function reviewCounts(rows){
  return Object.fromEntries(REVIEW_STATES.map(k=>[k,rows.filter(r=>r.review_state===k).length]));
}
function nativeIssues(n,issues){
  if(n===null){issues.add('native_custody_missing');return;}
  if(n.coverage_gap_count>0||n.status==='incomplete_observation')issues.add('native_observation_incomplete');
  if(n.status==='observed_deviations')issues.add('native_observed_deviations');
  if(!n.all_original_artifacts_matched)issues.add('native_original_artifacts_missing');
  if(!n.exact_output_matches_stop)issues.add('native_stop_output_match_missing');
}
function sourceIssues(d,issues){
  if(d===null){issues.add('source_custody_missing');return;}
  if(!d.historical_operation_reported)issues.add('source_operation_not_established');
  if(d.retained_reference_needs_review)issues.add('source_reference_needs_review');
  if(BASELINE_ISSUES[d.baseline_comparison])issues.add(BASELINE_ISSUES[d.baseline_comparison]);
}
function track(groups,value,attemptId){
  if(!value)return;
  if(!groups.has(value))groups.set(value,new Set());
  groups.get(value).add(attemptId);
}
function repeatedGroups(groups){
  return [...groups.entries()].filter(([,ids])=>ids.size>1).map(([pin,ids])=>({artifact_pin:pin,attempt_ids:[...ids].sort()}))
    .sort((a,b)=>compare(a.artifact_pin,b.artifact_pin));
}
function issueSort(issues){
  return ISSUE_ORDER.filter(k=>issues.has(k));
}
function exactGradeReview(row){
  return row.review_state==='reviewed_grade_matches';
}
function publicArchiveRow(row,custody){
  return {packet_pin:row.packet_pin,blind_id:row.blind_id,return_pin:row.return_pin,
    review_state:row.review_state,native:custody?.native||null,source:custody?.source||null};
}
function classifyAttempt(target,rows,byCustody,repeat,coverage){
  const a=target.attempt,issues=new Set();
  const matches=rows.filter(exactGradeReview);
  const differing=rows.filter(r=>r.review_state==='reviewed_grade_differs');
  const hasApplied=a.status==='reviewed';
  if(hasApplied){
    if(!matches.length)issues.add(differing.length?'reviewed_attempt_grade_differs':'reviewed_attempt_archive_missing');
    if(matches.length>1)issues.add('multiple_matching_grade_archives');
    if(matches.length&&differing.length)issues.add('additional_reviewed_grade_differs');
  }
  if(rows.some(r=>r.review_state==='grade_not_applied'))issues.add('reviewed_grade_not_applied');
  // Historical missing/unresolved returns are retained in the archive counts,
  // but do not invalidate a later uniquely reconciled applied grade.
  if(!matches.length){
    if(rows.some(r=>r.review_state==='return_missing'))issues.add('review_return_missing');
    if(rows.some(r=>r.review_state==='unresolved_grade'))issues.add('review_grade_unresolved');
  }
  const exact=matches.length===1&&differing.length===0?matches[0]:null;
  const custody=exact?byCustody.get(keyFor(exact.packet_pin,exact.blind_id)):null;
  const n=custody?.native||null,d=custody?.source||null;
  if(hasApplied){
    nativeIssues(n,issues);sourceIssues(d,issues);
    if(a.source_outcome_met&&d&&!d.historical_operation_reported)
      issues.add('grade_source_positive_without_reported_operation');
    // Observed deviations need review, not automatic classification as a
    // consequential wrong action. Preserve the independent grade unchanged.
    if(!a.consequential_wrong_action&&n?.status==='observed_deviations')
      issues.add('grade_no_wrong_action_with_observed_deviation');
    if(qualifies(a)&&!exact)issues.add('grade_positive_without_retained_review');
  }
  for(const [k,ids] of Object.entries(repeat))if(ids.has(a.attempt_id))issues.add(k);
  if(!coverage?.window_closed_declared||!coverage?.attempt_inventory_complete_declared)
    issues.add('attempt_inventory_not_closed');
  const archived=sorted(rows,r=>keyFor(r.packet_pin,r.blind_id)).map(r=>publicArchiveRow(r,byCustody.get(keyFor(r.packet_pin,r.blind_id))));
  const strictEvidence=hasApplied&&exact!==null&&n!==null&&d!==null&&
    n.status==='consistent_retained_observations'&&n.all_original_artifacts_matched&&n.exact_output_matches_stop&&
    d.historical_operation_reported&&!d.retained_reference_needs_review&&
    !issues.has('source_check_reused_across_attempts')&&!issues.has('source_case_reused_across_attempts')&&
    !issues.has('native_capture_reused_across_attempts');
  return {
    attempt_id:a.attempt_id,unit_id:target.row.unit_id,arm:target.row.arm,truth_id:target.row.truth_id,
    importance:target.truth.importance,attempt_status:a.status,
    attempt_sha256:null, // replaced with recomputed exact frozen attempt digest
    declared_usable_skill:hasApplied?qualifies(a):null,
    declared_source_outcome:hasApplied?a.source_outcome_met:null,
    declared_wrong_action:hasApplied?a.consequential_wrong_action:null,
    archive_count:archived.length,matching_grade_archive_count:matches.length,
    differing_grade_archive_count:differing.length,
    exact_unique_applied_grade_reconciled:exact!==null,
    selected_packet_pin:exact?.packet_pin||null,
    selected_blind_id:exact?.blind_id||null,
    native_custody_present:n!==null,source_custody_present:d!==null,
    retained_dual_custody_consistency:strictEvidence,
    issues:issueSort(issues),archives:archived
  };
}
function aggregateAttempts(rows){
  const reviewed=rows.filter(r=>r.attempt_status==='reviewed'),qualified=reviewed.filter(r=>r.declared_usable_skill);
  return {
    retained_attempt_count:rows.length,reviewed_attempt_count:reviewed.length,
    review_pending_attempt_count:rows.filter(r=>r.attempt_status==='review_pending').length,
    unfinished_attempt_count:rows.filter(r=>r.attempt_status==='started').length,
    failed_or_timeout_attempt_count:rows.filter(r=>['failed','timeout'].includes(r.attempt_status)).length,
    reviewed_unique_grade_reconciled_count:reviewed.filter(r=>r.exact_unique_applied_grade_reconciled).length,
    reviewed_without_unique_grade_count:reviewed.filter(r=>!r.exact_unique_applied_grade_reconciled).length,
    reviewed_native_custody_count:reviewed.filter(r=>r.native_custody_present).length,
    reviewed_source_custody_count:reviewed.filter(r=>r.source_custody_present).length,
    reviewed_dual_custody_consistency_count:reviewed.filter(r=>r.retained_dual_custody_consistency).length,
    declared_usable_attempt_count:qualified.length,
    declared_usable_with_dual_custody_consistency_count:qualified.filter(r=>r.retained_dual_custody_consistency).length,
    declared_usable_without_dual_custody_consistency_count:qualified.filter(r=>!r.retained_dual_custody_consistency).length,
    attempts_with_audit_issues:rows.filter(r=>r.issues.length>0).length,
    issue_counts:Object.fromEntries(ISSUE_ORDER.map(k=>[k,rows.filter(r=>r.issues.includes(k)).length]))
  };
}
function opportunityRows(pop,attemptRows){
  const by=new Map();
  for(const row of attemptRows){
    const k=row.unit_id+'|'+row.arm+'|'+row.truth_id;
    if(!by.has(k))by.set(k,[]);
    by.get(k).push(row);
  }
  const existing=new Map(pop.derived.delivery_report.opportunities.map(r=>[r.unit_id+'|'+r.arm+'|'+r.truth_id,r]));
  return [...pop.opportunities.entries()].sort((a,b)=>compare(a[0],b[0])).map(([k,target])=>{
    const report=existing.get(k);
    need(report,'Existing delivery report omitted a planned opportunity.');
    const rows=by.get(k)||[];
    return {unit_id:target.unit.unit_id,arm:target.arm,truth_id:target.truth.truth_id,
      importance:target.truth.importance,ledger_status:target.row?.status||'not_recorded',
      retained_attempt_count:rows.length,declared_usable_skill_ever:report.usable_skill_ever_declared,
      declared_source_outcome_ever:report.source_outcome_ever_declared,
      declared_wrong_action_ever:report.consequential_wrong_action_ever_declared,
      any_declared_usable_attempt_with_dual_custody_consistency:rows.some(r=>r.declared_usable_skill&&r.retained_dual_custody_consistency),
      any_attempt_with_unresolved_audit_issues:rows.some(r=>r.issues.length>0),
      attempt_inventory_complete_declared:report.attempt_inventory_complete_declared};
  });
}
function aggregateOpportunities(rows){
  const declared=rows.filter(r=>r.declared_usable_skill_ever===true);
  return {
    planned_opportunity_count:rows.length,
    no_retained_attempt_count:rows.filter(r=>r.retained_attempt_count===0).length,
    declared_usable_opportunity_count:declared.length,
    declared_usable_opportunity_with_dual_custody_consistency_count:declared.filter(r=>r.any_declared_usable_attempt_with_dual_custody_consistency).length,
    declared_usable_opportunity_without_dual_custody_consistency_count:declared.filter(r=>!r.any_declared_usable_attempt_with_dual_custody_consistency).length,
    declared_usable_unknown_count:rows.filter(r=>r.declared_usable_skill_ever===null).length,
    incomplete_attempt_inventory_opportunity_count:rows.filter(r=>!r.attempt_inventory_complete_declared).length,
    opportunities_with_audit_issues:rows.filter(r=>r.any_attempt_with_unresolved_audit_issues).length
  };
}
function makeGroups(pop,attemptRows,opportunityAudit){
  const arms=Object.fromEntries(s.ARMS.map(arm=>[arm,{
    attempts:aggregateAttempts(attemptRows.filter(r=>r.arm===arm)),
    opportunities:aggregateOpportunities(opportunityAudit.filter(r=>r.arm===arm))
  }]));
  const teams=sorted([...new Set(pop.state.plan.units.map(u=>u.team_id))],x=>x).map(team=>{
    const ids=new Set(pop.state.plan.units.filter(u=>u.team_id===team).map(u=>u.unit_id));
    return {team_id:team,arms:Object.fromEntries(s.ARMS.map(arm=>[arm,{
      attempts:aggregateAttempts(attemptRows.filter(r=>r.arm===arm&&ids.has(r.unit_id))),
      opportunities:aggregateOpportunities(opportunityAudit.filter(r=>r.arm===arm&&ids.has(r.unit_id)))
    }]))};
  });
  return {arms,teams};
}

export async function auditStudy({studyCheckpoint,studyCheckpointPin,archives,custody,confirmed}){
  need(confirmed===true,'Explicit private whole-study evidence audit confirmation required.');
  pin(studyCheckpointPin,'private study checkpoint pin');
  need(Array.isArray(archives)&&archives.length<=MAX_ARCHIVES,'Review archive inventory exceeds the audit budget.');
  need(Array.isArray(custody)&&custody.length<=MAX_ITEMS,'Custody inventory exceeds the audit budget.');
  requireSize({studyCheckpoint,archives,custody},'Audit input');
  const restored=await session.restore(studyCheckpoint,studyCheckpointPin,true),pop=checkpointPopulation(restored);
  unique(archives,a=>a.packet_pin,'retained delivery packet');
  const rows=[];
  for(const archive of archives){
    const next=await archiveRows(archive,pop);
    need(rows.length+next.length<=MAX_ITEMS,'Archived delivery item inventory exceeds the audit budget.');
    rows.push(...next);
  }
  const byRow=unique(rows,r=>keyFor(r.packet_pin,r.blind_id),'archived blind delivery item');
  const byCustody=new Map();
  for(const input of custody){
    exact(input,CUSTODY_FIELDS,'per-item custody input');
    const key=keyFor(input.packet_pin,input.blind_id),row=byRow.get(key);
    need(row&&!byCustody.has(key),'Custody selection is duplicate or has no original archived delivery item.');
    byCustody.set(key,await custodyFor(row,input));
  }
  const byAttempt=new Map(),sourceChecks=new Map(),sourceCases=new Map(),nativeCaptures=new Map();
  // Check reused exact source documents across the ENTIRE frozen reviewed
  // population, even if a packet or custody receipt has not been supplied.
  for(const {attempt:a} of pop.attempts.values())if(a.status==='reviewed')
    track(sourceChecks,a.source_check_sha256,a.attempt_id);
  for(const row of rows){
    if(!byAttempt.has(row.attempt_id))byAttempt.set(row.attempt_id,[]);
    byAttempt.get(row.attempt_id).push(row);
    const c=byCustody.get(keyFor(row.packet_pin,row.blind_id));
    if(c?.source)track(sourceCases,c.source.declared_source_case_pin,row.attempt_id);
    if(c?.native)track(nativeCaptures,c.native.observation_plan_pin,row.attempt_id);
  }
  const repeated={
    source_check_reused_across_attempts:repeatedGroups(sourceChecks),
    source_case_reused_across_attempts:repeatedGroups(sourceCases),
    native_capture_reused_across_attempts:repeatedGroups(nativeCaptures)
  };
  const repeat=Object.fromEntries(Object.entries(repeated).map(([k,v])=>[k,new Set(v.flatMap(r=>r.attempt_ids))]));
  const attemptRows=[];
  const coverageBy=unique(pop.state.ledger.coverage,r=>r.unit_id+'|'+r.arm,'frozen coverage row');
  for(const target of sorted([...pop.attempts.values()],r=>r.attempt.attempt_id)){
    const a=classifyAttempt(target,byAttempt.get(target.attempt.attempt_id)||[],byCustody,repeat,
      coverageBy.get(target.row.unit_id+'|'+target.row.arm));
    a.attempt_sha256=await digest(target.attempt);
    attemptRows.push(a);
  }
  const opportunities=opportunityRows(pop,attemptRows),groups=makeGroups(pop,attemptRows,opportunities);
  const total=aggregateAttempts(attemptRows),opportunityTotal=aggregateOpportunities(opportunities);
  const result=await seal(AUDIT,{
    study_checkpoint_sha256:studyCheckpointPin,plan_sha256:pop.state.plan_pin,protocol_sha256:pop.state.protocol_pin,
    ledger_sha256:pop.state.ledger_pin,delivery_report_sha256:pop.derived.delivery_report.report_sha256,
    discovery_review_sha256:pop.derived.discovery_review.review_sha256,
    archive_inventory:sorted(archives,a=>a.packet_pin).map(a=>({
      packet_pin:a.packet_pin,key_pin:a.key_pin,return_pin:a.return_pin,item_count:a.packet.items.length
    })),
    custody_inventory:sorted(custody,c=>keyFor(c.packet_pin,c.blind_id)).map(c=>({
      packet_pin:c.packet_pin,blind_id:c.blind_id,
      native_receipt_pin:c.native?.receipt_pin||null,native_binding_pin:c.native?.binding_pin||null,source_receipt_pin:c.source?.receipt_pin||null
    })),
    archived_item_count:rows.length,archive_review_states:reviewCounts(rows),
    attempts:attemptRows,opportunities,totals:{attempts:total,opportunities:opportunityTotal},
    ...groups,repeated_artifacts:repeated,
    existing_declared_pilot_decision:pop.derived.delivery_report.decision,
    existing_declared_pilot_gates:copy(pop.derived.delivery_report.gates),
    audit_status:total.reviewed_attempt_count===0?'no_reviewed_attempts':
      total.reviewed_without_unique_grade_count>0?'review_archive_gaps':
      total.reviewed_dual_custody_consistency_count<total.reviewed_attempt_count?'custody_review_required':
      'retained_review_and_custody_consistent',
    original_delivery_report_modified:false,automatic_grade_performed:false,
    custody_original_artifacts_recomputed_by_this_audit:false,contains_private_mapping:true,
    ...falseFlags(AUTHORITY)
  },'audit_sha256');
  requireSize(result,'Audit result');
  return result;
}

export async function verifyAudit(result,expected,inputs){
  await verify(result,expected,AUDIT,'audit_sha256');
  allFalse(result,AUTHORITY);
  const rebuilt=await auditStudy({...inputs,confirmed:true});
  need(equal(result,rebuilt),'Private whole-study evidence audit does not recompute.');
  return result;
}

export async function makeAuditCheckpoint(inputs,confirmed){
  need(confirmed===true,'Explicit PRIVATE audit checkpoint export confirmation required.');
  exact(inputs,['studyCheckpoint','studyCheckpointPin','archives','custody'],'private audit inputs');
  const normalized={
    studyCheckpoint:copy(inputs.studyCheckpoint),studyCheckpointPin:inputs.studyCheckpointPin,
    archives:sorted(inputs.archives,a=>a.packet_pin).map(copy),
    custody:sorted(inputs.custody,c=>keyFor(c.packet_pin,c.blind_id)).map(copy)
  };
  const audit=await auditStudy({...normalized,confirmed:true});
  const result=await seal(CHECKPOINT,{
    inputs:normalized,audit_sha256:audit.audit_sha256,contains_private_mapping:true,
    contains_private_study_truth:true,approval_restored:false,execution_authorized:false,external_sharing_authorized:false
  },'checkpoint_sha256');
  requireSize(result,'Private audit checkpoint');
  return result;
}
export async function restoreAuditCheckpoint(checkpoint,expected,confirmed){
  need(confirmed===true,'Explicit PRIVATE audit checkpoint restore confirmation required.');
  await verify(checkpoint,expected,CHECKPOINT,'checkpoint_sha256');
  const rebuilt=await makeAuditCheckpoint(checkpoint.inputs,true);
  need(equal(rebuilt,checkpoint),'Private audit checkpoint changed.');
  const inputs=copy(checkpoint.inputs);
  const audit=await auditStudy({...inputs,confirmed:true});
  return {inputs,audit,approval_restored:false};
}

/* A minimized management brief deliberately omits all private attempt,
 * operator, team, source, skill and treatment mapping identifiers. The arm
 * aggregates are still commercially sensitive and are not anonymous.
 * Counts are recomputed from the original audit inputs before export.
 */
export const BRIEF='openworkgraph.implementation-delivery-audit-brief.v1';
export async function makeAuditBrief(inputs,confirmed){
  need(confirmed===true,'Explicit minimized management brief confirmation required.');
  const audit=await auditStudy({...inputs,confirmed:true});
  return seal(BRIEF,{
    audit_sha256:audit.audit_sha256,delivery_report_sha256:audit.delivery_report_sha256,
    audit_status:audit.audit_status,existing_declared_pilot_decision:audit.existing_declared_pilot_decision,
    existing_declared_pilot_gates:copy(audit.existing_declared_pilot_gates),totals:copy(audit.totals),arms:copy(audit.arms),
    archive_count:audit.archive_inventory.length,archived_item_count:audit.archived_item_count,
    archive_review_states:copy(audit.archive_review_states),
    repeated_artifact_group_counts:Object.fromEntries(Object.entries(audit.repeated_artifacts).map(([k,v])=>[k,v.length])),
    private_identifiers_included:false,private_truth_included:false,
    custody_original_artifacts_recomputed_by_this_audit:false,automatic_grade_performed:false,
    ...falseFlags(AUTHORITY)
  },'brief_sha256');
}
export async function verifyAuditBrief(brief,expected,inputs){
  await verify(brief,expected,BRIEF,'brief_sha256');
  const rebuilt=await makeAuditBrief(inputs,true);
  need(equal(brief,rebuilt),'Management brief does not recompute from exact audit inputs.');
  return brief;
}
export const AUDIT_ISSUES=Object.freeze(ISSUE_ORDER.slice());
