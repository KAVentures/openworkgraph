/* Offline source evidence handoff for prospective implementation acceptance.
 *
 * The existing project source checker owns source reads and local reconciliation.
 * This module consumes exact retained exports, not credentials or live access.
 * It checks the original project/cohort artifact lineage against the existing
 * delivery packet. Neither a source state nor a pinned report proves causation.
 */
import * as s from './implementation_delivery_study.js';
import {parseStrictJson} from './implementation_delivery_operator.js';
import {inspectPacket} from './implementation_delivery_acceptance.js';

export const FORMAT='openworkgraph.implementation-delivery-source-inspection.v1';
export const DECLARATION_FORMAT='openworkgraph.project-source-cohort-review.v1';
const MAX_EXPORT=65536;
const MAX_COHORT=256*1024;
const MAX_BASELINE=65536;
const MAX_CASES=25;
const CASE=/^case_[A-Za-z0-9_-]{1,64}$/;
const RESOURCE=/^owg:r:[a-f0-9]{32}$/;
const TERMINAL=/^[A-Za-z][A-Za-z0-9_-]{0,63}$/;
const CODE=/^[a-z][a-z0-9_]{0,100}$/;
const {requireValue:need,exact,pin,ident,canonical,digest,seal,verify}=s;
const OPS=Object.freeze({
  github_pr_merged:['github_pull_request','github','pull_request','merged'],
  stripe_invoice_paid:['stripe_invoice','stripe','invoice','paid'],
  stripe_refund_processor_succeeded:['stripe_refund','stripe','refund','succeeded'],
  jira_issue_resolved:['jira_issue','jira','issue','done']
});
const STATES=Object.freeze({
  github_pull_request:['open','closed_unmerged','merged'],
  stripe_invoice:['draft','open','paid','uncollectible','void'],
  stripe_refund:['pending','requires_action','succeeded','failed','canceled'],
  jira_issue:['new','indeterminate','done']
});
const SOURCE_FALSE=['business_objective_verified','customer_outcome_verified','agent_caused_operation_verified','agent_execution_authorized'];
const EXPORT_FALSE=['agent_caused_operation_verified','business_objective_verified','reported_run_case_identity_verified','artifact_execution_verified','execution_authorized'];
const COHORT_FALSE=['source_read_performed','review_persisted','snapshot_is_atomic_across_stores','case_association_verified','current_source_state_verified','business_outcomes_verified','execution_authorized'];
const BASELINE_FALSE=['case_association_verified','historical_case_facts_verified','business_policy_compliance_verified','business_outcomes_verified','agent_execution_authorized'];
const RUN_STATUS=['no_run_selected_at_export','retained_run_snapshot_matches','retained_run_snapshot_changed','run_attribution_unavailable_or_changed'];
const COHORT_STATUS=['historical_operation_reported_verified','historical_operation_not_established','missing_document'];
const BASELINE_STATUS=['not_supplied','source_state_unavailable','different_record_or_source_type','no_verified_post_state','baseline_not_earlier','baseline_already_expected','distinct_earlier_nonexpected_state'];
const CONCLUSIONS=['reported_expected_operation','operation_not_established','retained_reference_needs_review'];
const encoder=new TextEncoder();
const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});

function knownOp(value){
  need(typeof value==='string'&&Object.hasOwn(OPS,value),'Unsupported source operation.');
  return OPS[value];
}
function falseFlags(value,keys,label){
  need(keys.every(k=>value[k]===false),'Unexpected '+label+' authority flags.');
}
function positiveInt(value,label){
  need(Number.isSafeInteger(value)&&value>=1,'Invalid '+label+'.');
  return value;
}
function code(value,label){
  need(typeof value==='string'&&CODE.test(value),'Invalid '+label+'.');
  return value;
}
function resource(value){
  need(typeof value==='string'&&RESOURCE.test(value),'Invalid exact observed source reference.');
  return value;
}
function terminal(value){
  need(typeof value==='string'&&TERMINAL.test(value),'Invalid terminal activity reference.');
  return value;
}
function caseId(value){
  need(typeof value==='string'&&CASE.test(value),'Use an opaque declared source case ID.');
  return value;
}
function bool(value,label){
  need(typeof value==='boolean','Explicit '+label+' required.');
  return value;
}
function body(value,field){
  return Object.fromEntries(Object.entries(value).filter(([k])=>k!==field));
}
function nullablePin(value,label){
  return value===null?null:pin(value,label);
}
function boundedObject(value,label){
  need(value&&typeof value==='object'&&!Array.isArray(value),'Invalid '+label+'.');
  // Reject unexpected complex or noninteger content using the common
  // canonical JSON contract; the caller will also check exact source fields.
  canonical(value);
  return value;
}
async function fileJson(file,max,label){
  need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=max&&typeof file.arrayBuffer==='function','Select a bounded original '+label+' JSON file.');
  const raw=await file.arrayBuffer();
  need(raw.byteLength===file.size,'Original file changed during local read.');
  let value;
  try{value=parseStrictJson(decoder.decode(raw));}
  catch(_){throw Error('Invalid or ambiguous original '+label+' JSON.');}
  const hash=await crypto.subtle.digest('SHA-256',raw);
  const sha256=Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
  return {value,sha256,bytes:raw.byteLength};
}
function matchPin(actual,expected,label){
  pin(expected,label);
  need(actual===expected,'Exact '+label+' differs from its retained pin.');
}

/* Parse explicit source timestamps without silently truncating fractions to
 * milliseconds or accepting Date.parse normalization of invalid dates.
 * Python source adapters emit UTC/offset ISO timestamps with microseconds.
 * Keep the comparison in integer nanoseconds; do not export raw timestamps.
 */
export function sourceInstant(value){
  need(typeof value==='string'&&value.length<=64,'Invalid source timestamp.');
  const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})$/.exec(value);
  need(m!==null,'Source timestamp must be timezone aware.');
  const [year,month,day,hour,minute,second]=m.slice(1,7).map(Number);
  need(year>=1&&year<=9999&&month>=1&&month<=12&&day>=1&&day<=31&&hour<=23&&minute<=59&&second<=59,'Invalid source timestamp fields.');
  const utc=new Date(0);
  utc.setUTCFullYear(year,month-1,day);
  utc.setUTCHours(hour,minute,second,0);
  need(utc.getUTCFullYear()===year&&utc.getUTCMonth()===month-1&&utc.getUTCDate()===day&&utc.getUTCHours()===hour&&utc.getUTCMinutes()===minute&&utc.getUTCSeconds()===second,'Invalid calendar date in source timestamp.');
  const zone=m[8];
  let offset=0;
  if(zone!=='Z'){
    const zh=Number(zone.slice(1,3)),zm=Number(zone.slice(4,6));
    need(zh<=23&&zm<=59,'Invalid source timezone offset.');
    offset=(zone[0]==='-'?-1:1)*(zh*60+zm);
  }
  return (BigInt(utc.getTime())-BigInt(offset)*60000n)*1000000n+BigInt((m[7]||'').padEnd(9,'0'));
}

export function inspectOperationReceipt(value){
  const common=['format','resource_ref','expected_operation','availability','operation_verified',...SOURCE_FALSE,'read_only'];
  need(value?.format==='openworkgraph.source-operation-receipt.v1','Expected original source-operation receipt.');
  const [,provider,kind,state]=knownOp(value.expected_operation);
  resource(value.resource_ref);
  bool(value.operation_verified,'source operation status');
  falseFlags(value,SOURCE_FALSE,'source operation');
  need(value.read_only===true,'Source receipt is not read-only.');
  if(value.operation_verified){
    exact(value,[...common,'provider','provider_record_kind','provider_reported_state','verified_at','verification_scope','no_customer_identity_or_native_record_id_included'],'verified source operation receipt');
    need(value.availability==='source_reported'&&value.provider===provider&&value.provider_record_kind===kind&&
      value.provider_reported_state===state&&value.verification_scope==='authenticated_source_provider_operational_state'&&
      value.no_customer_identity_or_native_record_id_included===true,'Source operation receipt identity or scope conflicts.');
    sourceInstant(value.verified_at);
  }else{
    exact(value,[...common,'reason'],'unestablished source operation receipt');
    need(value.availability==='unknown','Unknown source operation must remain unknown.');
    code(value.reason,'source operation reason');
  }
  return value;
}

export function inspectProjectExport(value){
  const keys=['format','project_id','idea_id','idea_revision_at_check','process_reference','spec_sha256',
    'terminal_activity_id','checked_at','association_basis','receipt','receipt_body_persisted',...EXPORT_FALSE];
  need(value?.format==='openworkgraph.project-source-check-export.v1','Expected original project source-check export.');
  const hasRun=Object.hasOwn(value,'run_reference');
  exact(value,hasRun?[...keys,'run_reference']:keys,'project source-check export');
  ident(value.project_id,'project ID');ident(value.idea_id,'idea ID');
  positiveInt(value.idea_revision_at_check,'source export idea revision');
  boundedObject(value.process_reference,'process reference');pin(value.spec_sha256,'project specification');
  terminal(value.terminal_activity_id);
  const checkedAt=sourceInstant(value.checked_at);
  need(value.association_basis===(hasRun?'user_selected_project_run_expectation_and_exact_observed_record':'user_selected_project_expectation_and_exact_observed_record'),'Unexpected source export association basis.');
  need(value.receipt_body_persisted===false,'Unexpected persisted receipt assertion.');
  falseFlags(value,EXPORT_FALSE,'project source export');
  if(hasRun){
    const run=value.run_reference;
    exact(run,['deployment_id','run_id','run_status','run_started_at','run_finished_at',
      'run_reported_spec_sha256','attribution'],'declared source run reference');
    need(typeof run.deployment_id==='string'&&/^dep_[a-f0-9]{16}$/.test(run.deployment_id)&&
      typeof run.run_id==='string'&&/^[\x20-\x7e]{1,128}$/.test(run.run_id),'Invalid declared source run identity.');
    need(typeof run.run_status==='string'&&run.run_status.length>=1&&run.run_status.length<=64,'Invalid declared run status.');
    matchPin(run.run_reported_spec_sha256,value.spec_sha256,'declared run specification');
    need(run.attribution==='run_report_declared_exact_project_specification','Unexpected run attribution authority.');
    // These are retained monitoring declarations, not proof of execution.
    // Nullable timestamps are preserved as unknown, never imputed.
    if(run.run_started_at!==null)sourceInstant(run.run_started_at);
    if(run.run_finished_at!==null)sourceInstant(run.run_finished_at);
  }
  const receipt=inspectOperationReceipt(value.receipt);
  if(receipt.operation_verified){
    const read=sourceInstant(receipt.verified_at);
    // Recheck the existing verifier's conservative future clock allowance.
    // The local export can be delayed after the source read, so this is not
    // a new freshness assertion about the time of an independent review.
    need(read<=checkedAt+300000000000n,'Reported source read occurs after the export clock allowance.');
  }
  return value;
}

export function inspectDeclaration(value){
  exact(value,['expected_idea_revision','cases'],'private source cohort declaration');
  positiveInt(value.expected_idea_revision,'declared idea revision');
  need(Array.isArray(value.cases)&&value.cases.length>=1&&value.cases.length<=MAX_CASES,'Invalid declared source cohort size.');
  const ids=new Set(),targets=new Set(),documents=new Set();
  for(const row of value.cases){
    exact(row,['case_id','terminal_activity_id','expected_operation','resource_ref','document_sha256'],'source cohort case');
    caseId(row.case_id);terminal(row.terminal_activity_id);knownOp(row.expected_operation);
    need(!ids.has(row.case_id),'Duplicate source cohort case ID.');
    ids.add(row.case_id);
    if(row.resource_ref!==null){
      resource(row.resource_ref);
      const target=row.resource_ref+':'+row.expected_operation;
      need(!targets.has(target),'Source record and operation reused across cases.');
      targets.add(target);
    }
    nullablePin(row.document_sha256,'original source export pin');
    if(row.document_sha256!==null){
      need(row.resource_ref!==null&&!documents.has(row.document_sha256),'Original source export reused or lacks an exact record.');
      documents.add(row.document_sha256);
    }
  }
  return value;
}
function count(value,max,label){
  need(Number.isSafeInteger(value)&&value>=0&&value<=max,'Invalid '+label+'.');
  return value;
}
export async function inspectCohortReport(value,expected,decl){
  await verify(value,expected,DECLARATION_FORMAT,'review_sha256');
  inspectDeclaration(decl);
  exact(value,[
    'format','idea_id','project_id','idea_revision','spec_sha256','declaration_sha256','case_count',
    'historical_operation_reported_verified_count','historical_operation_not_established_count',
    'missing_document_count','local_reference_needs_review_count','cases',...COHORT_FALSE,'review_sha256'
  ],'retained source cohort review');
  ident(value.project_id,'project ID');ident(value.idea_id,'idea ID');
  pin(value.spec_sha256,'project specification');pin(value.declaration_sha256,'source case declaration');
  need(value.idea_revision===decl.expected_idea_revision,'Source cohort revision differs from the original declaration.');
  matchPin(await digest(decl.cases),value.declaration_sha256,'source case inventory');
  falseFlags(value,COHORT_FALSE,'source cohort review');
  need(Array.isArray(value.cases)&&value.cases.length===decl.cases.length&&value.case_count===decl.cases.length,'Source cohort population differs from the declaration.');
  const statuses=Object.fromEntries(COHORT_STATUS.map(k=>[k,0]));
  let needsReview=0;
  for(let i=0;i<decl.cases.length;i++){
    const row=value.cases[i],d=decl.cases[i];
    need(row?.case_id===d.case_id&&row.document_sha256===d.document_sha256,'Source cohort case differs from the exact declared inventory.');
    const missing=d.document_sha256===null;
    const base=['case_id','document_sha256','status','historical_operation_reported_verified','local_reference_needs_review'];
    exact(row,missing?base:[...base,'run_attribution_status'],'source cohort review case');
    need(COHORT_STATUS.includes(row.status),'Invalid source cohort result status.');
    if(missing){
      need(row.status==='missing_document'&&row.historical_operation_reported_verified===null&&row.local_reference_needs_review===null,'Missing source document must remain unresolved.');
    }else{
      bool(row.historical_operation_reported_verified,'historical operation status');
      bool(row.local_reference_needs_review,'local reference review status');
      need(RUN_STATUS.includes(row.run_attribution_status),'Invalid local run reconciliation status.');
      need(row.status===(row.historical_operation_reported_verified?'historical_operation_reported_verified':'historical_operation_not_established'),'Source cohort operation status is inconsistent.');
      if(!['no_run_selected_at_export','retained_run_snapshot_matches'].includes(row.run_attribution_status))
        need(row.local_reference_needs_review===true,'Changed run reference must remain flagged.');
      if(row.local_reference_needs_review)needsReview++;
    }
    statuses[row.status]++;
  }
  const max=value.case_count;
  need(count(value.historical_operation_reported_verified_count,max,'reported operation count')===statuses.historical_operation_reported_verified&&
    count(value.historical_operation_not_established_count,max,'unestablished operation count')===statuses.historical_operation_not_established&&
    count(value.missing_document_count,max,'missing source document count')===statuses.missing_document&&
    count(value.local_reference_needs_review_count,max,'local reference review count')===needsReview,'Source cohort counts disagree with its cases.');
  return value;
}

export function inspectBaseline(value){
  need(value?.format==='openworkgraph.source-state-receipt.v1','Expected existing current-source-state receipt for the frozen baseline.');
  const common=['format','resource_ref','source_type','source_state_verified','verified_at','reason','read_only',
    'verification_scope','source_status_refresh_requested',...BASELINE_FALSE];
  resource(value.resource_ref);
  need(typeof value.source_type==='string'&&Object.hasOwn(STATES,value.source_type),'Unsupported frozen baseline source type.');
  bool(value.source_state_verified,'baseline source state');
  bool(value.source_status_refresh_requested,'baseline refresh declaration');
  need(value.read_only===true&&value.verification_scope==='authenticated_provider_current_record_state','Unexpected baseline source scope.');
  falseFlags(value,BASELINE_FALSE,'source baseline');
  code(value.reason,'baseline reason');
  if(value.source_state_verified){
    exact(value,[...common,'provider','provider_record_kind','provider_reported_state'],'verified source baseline');
    const op=Object.values(OPS).find(x=>x[0]===value.source_type);
    need(value.provider===op[1]&&value.provider_record_kind===op[2]&&STATES[value.source_type].includes(value.provider_reported_state)&&
      value.reason==='source_state_reported'&&value.source_status_refresh_requested===true,'Baseline provider state or scope conflicts.');
    sourceInstant(value.verified_at);
  }else{
    exact(value,common,'unavailable source baseline');
    need(value.verified_at===null&&value.reason!=='source_state_reported','Unverified baseline cannot claim an observed timestamp.');
  }
  return value;
}
function baselineComparison(baseline,receipt){
  if(baseline===null)return 'not_supplied';
  if(!baseline.source_state_verified)return 'source_state_unavailable';
  const [type,,,expected]=knownOp(receipt.expected_operation);
  if(baseline.resource_ref!==receipt.resource_ref||baseline.source_type!==type)return 'different_record_or_source_type';
  if(!receipt.operation_verified)return 'no_verified_post_state';
  if(sourceInstant(baseline.verified_at)>=sourceInstant(receipt.verified_at))return 'baseline_not_earlier';
  if(baseline.provider_reported_state===expected)return 'baseline_already_expected';
  return 'distinct_earlier_nonexpected_state';
}

export async function inspectLocalSourceEvidence(spec){
  exact(spec,['packet','packetPin','blindId','caseId','sourceFile','declarationFile','reportFile','reportPin','baselineFile','confirmed'],'local source evidence inspection');
  need(spec.confirmed===true,'Explicit evidence custodian confirmation required.');
  await inspectPacket(spec.packet,spec.packetPin);
  ident(spec.blindId,'blind item ID');caseId(spec.caseId);
  pin(spec.reportPin,'independent retained source cohort review pin');
  const item=spec.packet.items.find(i=>i.blind_id===spec.blindId);
  need(item,'Selected blind item not present in the exact delivery packet.');
  const source=await fileJson(spec.sourceFile,MAX_EXPORT,'source check');
  matchPin(source.sha256,item.artifact_pins.source_check_sha256,'acceptance source check');
  const document=inspectProjectExport(source.value);
  const declaration=await fileJson(spec.declarationFile,MAX_COHORT,'source cohort declaration');
  const report=await fileJson(spec.reportFile,MAX_COHORT,'source cohort review');
  const decl=inspectDeclaration(declaration.value);
  const cohort=await inspectCohortReport(report.value,spec.reportPin,decl);
  const d=decl.cases.find(r=>r.case_id===spec.caseId),r=cohort.cases.find(r=>r.case_id===spec.caseId);
  need(d&&r&&d.document_sha256!==null,'Selected source case has no retained original document.');
  matchPin(source.sha256,d.document_sha256,'declared original source check');
  need(cohort.project_id===document.project_id&&cohort.idea_id===document.idea_id&&cohort.spec_sha256===document.spec_sha256,'Source cohort and original project specification differ.');
  const receipt=document.receipt;
  need(d.terminal_activity_id===document.terminal_activity_id&&d.resource_ref===receipt.resource_ref&&d.expected_operation===receipt.expected_operation,'Original source check does not match the declared record and terminal expectation.');
  need(r.historical_operation_reported_verified===receipt.operation_verified,'Source cohort and original operation status differ.');
  need(document.idea_revision_at_check<=cohort.idea_revision,'Source export revision occurs after the declared cohort revision.');
  if(document.idea_revision_at_check!==cohort.idea_revision)
    need(r.local_reference_needs_review===true,'An older source export revision must remain flagged.');
  if(Object.hasOwn(document,'run_reference'))
    need(r.run_attribution_status!=='no_run_selected_at_export','Source export declares a run omitted by the cohort review.');
  else need(r.run_attribution_status==='no_run_selected_at_export','Unexpected run reconciliation for source export without a selected run.');
  let baseline=null;
  if(spec.baselineFile!==null){
    const b=await fileJson(spec.baselineFile,MAX_BASELINE,'frozen source baseline');
    matchPin(b.sha256,item.artifact_pins.source_state_sha256,'frozen acceptance source state');
    baseline=inspectBaseline(b.value);
  }
  const status=r.local_reference_needs_review?'retained_reference_needs_review':
    receipt.operation_verified?'reported_expected_operation':'operation_not_established';
  const comparison=baselineComparison(baseline,receipt);
  return seal(FORMAT,{
    packet_sha256:spec.packetPin,blind_id:spec.blindId,
    source_check_file_sha256:source.sha256,source_cohort_review_sha256:spec.reportPin,
    source_cohort_review_file_sha256:report.sha256,source_cohort_declaration_file_sha256:declaration.sha256,
    declared_source_case_sha256:await digest(d),
    frozen_source_state_file_sha256:item.artifact_pins.source_state_sha256,
    baseline_original_checked:baseline!==null,baseline_comparison:comparison,
    operation:receipt.expected_operation,source_evidence_status:status,
    historical_operation_reported_verified:receipt.operation_verified,
    retained_reference_needs_review:r.local_reference_needs_review,
    run_reconciliation_status:r.run_attribution_status,
    cohort_case_count:cohort.case_count,
    cohort_missing_document_count:cohort.missing_document_count,
    cohort_unestablished_operation_count:cohort.historical_operation_not_established_count,
    cohort_local_reference_review_count:cohort.local_reference_needs_review_count,
    exact_declared_source_check_bound:true,
    source_read_performed:false,current_source_state_verified:false,
    source_report_origin_verified:false,local_reconciliation_origin_verified:false,
    independent_reviewer_identity_verified:false,case_association_verified:false,
    business_outcome_verified:false,agent_causation_verified:false,
    automatic_grade_performed:false,execution_authorized:false,external_sharing_authorized:false
  },'inspection_sha256');
}

const AUTHORITY=['source_read_performed','current_source_state_verified','source_report_origin_verified','local_reconciliation_origin_verified',
  'independent_reviewer_identity_verified','case_association_verified','business_outcome_verified','agent_causation_verified',
  'automatic_grade_performed','execution_authorized','external_sharing_authorized'];
const FIELDS=['format','packet_sha256','blind_id','source_check_file_sha256','source_cohort_review_sha256','source_cohort_review_file_sha256',
  'source_cohort_declaration_file_sha256','declared_source_case_sha256','frozen_source_state_file_sha256',
  'baseline_original_checked','baseline_comparison','operation','source_evidence_status','historical_operation_reported_verified',
  'retained_reference_needs_review','run_reconciliation_status','cohort_case_count','cohort_missing_document_count',
  'cohort_unestablished_operation_count','cohort_local_reference_review_count','exact_declared_source_check_bound',...AUTHORITY,'inspection_sha256'];
export async function inspectSourceInspection(receipt,expected,packet,packetPin){
  await verify(receipt,expected,FORMAT,'inspection_sha256');
  await inspectPacket(packet,packetPin);
  exact(receipt,FIELDS,'source inspection receipt');
  for(const key of FIELDS.filter(k=>k.endsWith('_sha256')))pin(receipt[key],key);
  need(receipt.packet_sha256===packetPin,'Source inspection belongs to another delivery packet.');
  ident(receipt.blind_id,'blind item ID');
  const item=packet.items.find(i=>i.blind_id===receipt.blind_id);
  need(item,'Source inspection blind item is absent.');
  matchPin(receipt.source_check_file_sha256,item.artifact_pins.source_check_sha256,'acceptance source check');
  matchPin(receipt.frozen_source_state_file_sha256,item.artifact_pins.source_state_sha256,'frozen acceptance source state');
  falseFlags(receipt,AUTHORITY,'source inspection');
  need(receipt.exact_declared_source_check_bound===true,'Missing exact declared source binding.');
  knownOp(receipt.operation);
  bool(receipt.baseline_original_checked,'frozen baseline original check');
  bool(receipt.historical_operation_reported_verified,'historical operation status');
  bool(receipt.retained_reference_needs_review,'retained reference status');
  need(BASELINE_STATUS.includes(receipt.baseline_comparison)&&CONCLUSIONS.includes(receipt.source_evidence_status)&&
    RUN_STATUS.includes(receipt.run_reconciliation_status),'Invalid source inspection disposition.');
  need(receipt.baseline_original_checked===(receipt.baseline_comparison!=='not_supplied'),'Baseline selection conflicts with comparison status.');
  if(!receipt.historical_operation_reported_verified)
    need(!['baseline_not_earlier','baseline_already_expected','distinct_earlier_nonexpected_state'].includes(receipt.baseline_comparison),'Unestablished post state cannot establish a comparison.');
  if(receipt.historical_operation_reported_verified)
    need(receipt.baseline_comparison!=='no_verified_post_state','Reported post state conflicts with baseline disposition.');
  need(receipt.source_evidence_status===(receipt.retained_reference_needs_review?'retained_reference_needs_review':
    receipt.historical_operation_reported_verified?'reported_expected_operation':'operation_not_established'),'Source inspection conclusion conflicts with retained evidence status.');
  if(!['no_run_selected_at_export','retained_run_snapshot_matches'].includes(receipt.run_reconciliation_status))
    need(receipt.retained_reference_needs_review===true,'Changed run must remain flagged.');
  const n=positiveInt(receipt.cohort_case_count,'source cohort case count');
  need(n<=MAX_CASES,'Invalid source cohort case count.');
  const missing=count(receipt.cohort_missing_document_count,n,'missing document count'),
    unknown=count(receipt.cohort_unestablished_operation_count,n,'unestablished operation count'),
    needsReview=count(receipt.cohort_local_reference_review_count,n,'local review count');
  need(missing+unknown<=n&&needsReview<=n-missing&&missing<n,'Source cohort summary is inconsistent.');
  need(receipt.historical_operation_reported_verified?n-missing-unknown>=1:unknown>=1,'Selected operation is absent from the source cohort counts.');
  if(receipt.retained_reference_needs_review)need(needsReview>=1,'Selected stale reference absent from source cohort counts.');
  return receipt;
}
