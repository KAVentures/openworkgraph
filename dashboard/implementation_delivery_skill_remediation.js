/* Reviewed fleet remediation plans and purpose-limited operator preparation.
 * No inferred package identity, automatic upgrade, client execution, or
 * permission grant. Old file bytes may match multiple retained packages.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as L from './implementation_delivery_skill_library.js';
import * as B from './implementation_delivery_skill_bundle.js';
import * as F from './implementation_delivery_skill_fleet.js';
import * as Z from './implementation_delivery_skill_zip.js';

export const CANDIDATES='openworkgraph.native-skill-fleet-remediation-candidates.v1';
export const PLAN='openworkgraph.native-skill-fleet-remediation-plan.v1';
export const ORDER='openworkgraph.native-skill-project-remediation-order.v1';
export const PREPARATION='openworkgraph.native-skill-project-remediation-preparation.v1';
const MAX_BYTES=8*1024*1024-1,MAX_ASSIGNMENTS=L.MAX_ASSIGNMENTS;
const enc=new TextEncoder();
const clone=v=>JSON.parse(canonical(v));
const sorted=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
const key=r=>r.project_id+'|'+r.skill_name;
const FLAGS=['project_identity_verified','actual_installed_version_verified','previous_package_identity_verified',
  'client_permissions_verified','client_discovery_verified','skill_invocation_verified','business_outcome_verified',
  'deployment_verified','execution_authorized','external_sharing_authorized'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const ACTIONS=['request_new_audit','preview_missing_install','preview_version_upgrade','inspect_manually',
  'manual_client_evaluation','separate_invocation_and_outcome_checks','defer'];
const PREVIEW_ACTIONS=new Set(['preview_missing_install','preview_version_upgrade']);
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_BYTES,'Selected remediation artifact exceeds local byte budget.');}
function checkFalse(v){need(FLAGS.every(k=>v[k]===false),'Unexpected remediation authority assertion.');}
function skillFile(entry){
  return entry.material.manifest.files['claude/'+entry.skill_name+'/SKILL.md'];
}
function lineageCandidate(library,row,entry){
  if(row.review_state!=='different_skill_bytes')return {matching_retained_versions:[],unique_direct_reviewed_predecessor:null,reason:'not_a_declared_different_file'};
  const matches=library.packages.filter(p=>p.skill_name===row.skill_name&&
    p.package_sha256!==row.package_sha256&&skillFile(p).sha256===row.declared_current_skill_sha256&&
    skillFile(p).bytes===row.declared_current_skill_bytes);
  const items=matches.map(p=>{
    const edge=library.version_edges.find(e=>e.previous_package_sha256===p.package_sha256&&e.following_package_sha256===entry.package_sha256);
    return {package_sha256:p.package_sha256,archive_file_sha256:p.archive_file_sha256,inspection_sha256:p.inspection_sha256,
      family_id:p.metadata.family_id,version_label:p.metadata.version_label,skill_sha256:skillFile(p).sha256,
      skill_bytes:skillFile(p).bytes,same_declared_family:p.metadata.family_id===entry.metadata.family_id,
      direct_review_record_sha256:edge?.review_record_sha256??null};
  });
  const matching=sorted(items,p=>p.package_sha256);
  const unique=matching.length===1&&matching[0].same_declared_family&&matching[0].direct_review_record_sha256!==null?matching[0]:null;
  const reason=matching.length===0?'no_retained_file_byte_match':matching.length>1?'ambiguous_retained_file_byte_match':
    unique?'unique_file_byte_match_with_direct_declared_review':'no_direct_reviewed_version_relationship';
  return {matching_retained_versions:matching,unique_direct_reviewed_predecessor:unique,reason};
}
function allowedActions(state,predecessor){
  if(state==='no_return'||state==='declared_receipt_stale')return ['request_new_audit','defer'];
  if(state==='missing_skill')return ['preview_missing_install','inspect_manually','request_new_audit','defer'];
  if(state==='different_skill_bytes')return [...(predecessor?['preview_version_upgrade']:[]),'inspect_manually','request_new_audit','defer'];
  if(state==='unexpected_skill_directory_contents'||state==='unsafe_or_unreadable_skill_path')return ['inspect_manually','request_new_audit','defer'];
  if(state==='client_not_supported')return ['manual_client_evaluation','defer'];
  if(state==='exact_desired_skill_bytes_present')return ['separate_invocation_and_outcome_checks','request_new_audit','defer'];
  throw Error('Unknown retained fleet review state.');
}
async function validatedBasis({library,libraryPin,scope,scopePin,ledger,ledgerPin,report,reportPin}){
  await F.inspectFleetScope(scope,scopePin,library,libraryPin);
  await F.verifyFleetReport(report,reportPin,scope,scopePin,ledger,ledgerPin);
  need(report.library_sha256===libraryPin&&report.scope_sha256===scopePin,'Exact current fleet review basis differs.');
  return {library,libraryPin,scope,scopePin,ledger,ledgerPin,report,reportPin};
}
function candidateRows(basis){
  const {library,report}=basis,packages=index(library.packages,p=>p.package_sha256,'exact retained package');
  return report.assignment_rows.map(row=>{
    const desired=packages.get(row.package_sha256);
    need(desired&&desired.skill_name===row.skill_name,'Frozen selected desired package missing.');
    const lineage=lineageCandidate(library,row,desired);
    return {project_id:row.project_id,client:row.client,skill_name:row.skill_name,
      desired_package_sha256:row.package_sha256,desired_archive_sha256:row.archive_file_sha256,
      desired_inspection_sha256:row.inspection_sha256,desired_skill_sha256:row.desired_skill_sha256,
      desired_skill_bytes:row.desired_skill_bytes,desired_version_label:row.version_label,
      assignment_review_sha256:row.assignment_review_sha256,review_state:row.review_state,
      declared_current_skill_sha256:row.declared_current_skill_sha256,
      declared_current_skill_bytes:row.declared_current_skill_bytes,declared_capture_minute:row.declared_capture_minute,
      capture_sha256:row.capture_sha256,audit_sha256:row.audit_sha256,...lineage,
      allowed_review_actions:allowedActions(row.review_state,lineage.unique_direct_reviewed_predecessor),
      previous_package_identity_verified:false};
  });
}
export async function makeRemediationCandidates(inputs,confirmed){
  need(confirmed===true,'Explicit remediation candidate review required.');
  const basis=await validatedBasis(inputs),rows=candidateRows(basis);
  const candidate=await seal(CANDIDATES,{scope_sha256:basis.scopePin,library_sha256:basis.libraryPin,
    ledger_sha256:basis.ledgerPin,fleet_report_sha256:basis.reportPin,
    declared_review_minute:basis.report.declared_review_minute,assignment_count:rows.length,rows,
    missing_directory_absence_verified:false,includes_private_instruction_text:false,...flags()},'candidates_sha256');
  budget(candidate);return candidate;
}
function decisionsFor(candidates,decisions){
  need(Array.isArray(decisions)&&decisions.length>0&&decisions.length<=MAX_ASSIGNMENTS,'Select one or more exact assignment decisions.');
  const rows=index(candidates.rows,key,'candidate assignment'),selected=index(decisions,key,'selected assignment decision');
  for(const d of decisions){
    exact(d,['project_id','skill_name','action','previous_package_sha256','decision_review_sha256'],'selected remediation decision');
    ident(d.project_id,'declared project');pin(d.decision_review_sha256,'independent decision review');
    const r=rows.get(key(d));need(r&&ACTIONS.includes(d.action)&&r.allowed_review_actions.includes(d.action),'Review action is outside exact eligible assignment.');
    if(d.action==='preview_version_upgrade'){
      const prior=r.unique_direct_reviewed_predecessor;
      need(prior&&d.previous_package_sha256===prior.package_sha256,'Upgrade preview requires exact unique directly reviewed predecessor file-byte match.');
    }else need(d.previous_package_sha256===null,'Only a reviewed version preview may identify a previous package.');
  }
  return candidates.rows.map(r=>{
    const d=selected.get(key(r));
    return {project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
      review_state:r.review_state,action:d?.action??'not_selected',decision_review_sha256:d?.decision_review_sha256??null,
      previous_package_sha256:d?.previous_package_sha256??null,declared_current_skill_sha256:r.declared_current_skill_sha256,
      declared_current_skill_bytes:r.declared_current_skill_bytes,capture_sha256:r.capture_sha256,audit_sha256:r.audit_sha256,
      direct_version_review_sha256:d?.action==='preview_version_upgrade'?r.unique_direct_reviewed_predecessor.direct_review_record_sha256:null};
  });
}
export async function makeRemediationPlan(inputs,candidates,candidatePin,spec,confirmed){
  need(confirmed===true,'Explicit reviewed fleet remediation plan required.');
  exact(spec,['reviewer_id','review_record_sha256','decisions'],'remediation plan declaration');
  ident(spec.reviewer_id,'opaque reviewer');pin(spec.review_record_sha256,'independent overall plan review');
  const rebuilt=await makeRemediationCandidates(inputs,true);
  await verify(candidates,candidatePin,CANDIDATES,'candidates_sha256');
  need(equal(candidates,rebuilt),'Exact current remediation candidates changed.');
  const rows=decisionsFor(candidates,spec.decisions),selected=rows.filter(r=>r.action!=='not_selected');
  const counts=Object.fromEntries([...ACTIONS,'not_selected'].map(a=>[a,rows.filter(r=>r.action===a).length]));
  const plan=await seal(PLAN,{scope_sha256:inputs.scopePin,library_sha256:inputs.libraryPin,ledger_sha256:inputs.ledgerPin,
    fleet_report_sha256:inputs.reportPin,candidates_sha256:candidatePin,reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,
    assignment_count:rows.length,selected_decision_count:selected.length,preview_operation_count:selected.filter(r=>PREVIEW_ACTIONS.has(r.action)).length,
    rows,action_counts:counts,missing_directory_absence_verified:false,includes_private_instruction_text:false,
    project_change_performed:false,...flags()},'plan_sha256');
  budget(plan);return plan;
}
export async function verifyRemediationPlan(plan,expected,inputs,candidates,candidatePin){
  await verify(plan,expected,PLAN,'plan_sha256');
  const decisions=plan.rows.filter(r=>r.action!=='not_selected').map(r=>({project_id:r.project_id,skill_name:r.skill_name,
    action:r.action,previous_package_sha256:r.previous_package_sha256,decision_review_sha256:r.decision_review_sha256}));
  const rebuilt=await makeRemediationPlan(inputs,candidates,candidatePin,{reviewer_id:plan.reviewer_id,
    review_record_sha256:plan.review_record_sha256,decisions},true);
  need(equal(plan,rebuilt),'Exact retained reviewed remediation plan differs.');
  return rebuilt;
}
function operatorPrevious(previous,entry){
  return {package_sha256:previous.package_sha256,archive_file_sha256:previous.archive_file_sha256,inspection_sha256:previous.inspection_sha256,
    skill_name:entry.skill_name,skill_sha256:previous.skill_sha256,skill_bytes:previous.skill_bytes,
    version_label:previous.version_label,direct_version_review_sha256:previous.direct_review_record_sha256,
    material:clone(entry.material)};
}
function orderOperation(d,candidate){
  return {skill_name:d.skill_name,action:d.action,desired_package_sha256:d.desired_package_sha256,
    desired_skill_sha256:candidate.desired_skill_sha256,desired_skill_bytes:candidate.desired_skill_bytes,
    decision_review_sha256:d.decision_review_sha256,previous_package_sha256:d.previous_package_sha256,
    direct_version_review_sha256:d.direct_version_review_sha256,expected_current_skill_sha256:d.declared_current_skill_sha256,
    expected_current_skill_bytes:d.declared_current_skill_bytes};
}
export async function makeProjectRemediationOrder(inputs,candidates,candidatePin,plan,planPin,projectId,confirmed){
  need(confirmed===true,'Explicit selected PRIVATE project remediation preparation required.');
  await verifyRemediationPlan(plan,planPin,inputs,candidates,candidatePin);
  const decisions=plan.rows.filter(r=>r.project_id===projectId&&PREVIEW_ACTIONS.has(r.action));
  need(decisions.length>0,'Selected project has no explicitly reviewed file preparation operation.');
  const active=inputs.ledger.returns.filter(r=>r.project_id===projectId).at(-1);
  need(active&&decisions.every(r=>r.capture_sha256===active.capture_sha256&&r.audit_sha256===active.capture.audit_sha256),
    'Selected operations do not share the exact current project audit capture.');
  const bundle=await B.makeProjectBundle(inputs.library,inputs.libraryPin,projectId,true),original=await B.inspectProjectBundle(bundle,bundle.bundle_sha256,bundle.handoff_sha256);
  need(original.inspection.intake_sha256===active.capture.audit.intake_sha256,'Selected original project bundle intake differs.');
  const by=index(candidates.rows,key,'candidate assignment'),prior=[],operations=[];
  for(const d of decisions){
    const c=by.get(key(d));
    operations.push(orderOperation(d,c));
    if(d.action==='preview_version_upgrade'){
      const p=c.unique_direct_reviewed_predecessor,entry=inputs.library.packages.find(r=>r.package_sha256===p.package_sha256);
      need(entry,'Exact original predecessor package missing.');
      await L.inspectEntry(entry);prior.push(operatorPrevious(p,entry));
    }
  }
  const order=await seal(ORDER,{plan_sha256:planPin,scope_sha256:inputs.scopePin,fleet_report_sha256:inputs.reportPin,
    project_id:projectId,client:'claude_code',bundle_sha256:bundle.bundle_sha256,handoff_sha256:bundle.handoff_sha256,
    intake_sha256:original.inspection.intake_sha256,expected_audit_sha256:active.capture.audit_sha256,
    expected_project_audit:clone(active.capture.audit),original_project_bundle:bundle,operations,previous_packages:prior,
    selected_operation_count:operations.length,contains_private_reviewed_instructions:true,other_project_material_included:false,
    full_library_included:false,preparation_only:true,project_change_performed:false,...flags()},'order_sha256');
  budget(order);await inspectRemediationOrder(order,order.order_sha256,planPin,bundle.bundle_sha256,active.capture.audit_sha256);return order;
}
export async function inspectRemediationOrder(order,expected,planPin,bundlePin,auditPin){
  budget(order);await verify(order,expected,ORDER,'order_sha256');
  exact(order,['format','plan_sha256','scope_sha256','fleet_report_sha256','project_id','client','bundle_sha256','handoff_sha256','intake_sha256',
    'expected_audit_sha256','expected_project_audit','original_project_bundle','operations','previous_packages','selected_operation_count',
    'contains_private_reviewed_instructions','other_project_material_included','full_library_included','preparation_only',
    'project_change_performed',...FLAGS,'order_sha256'],'selected project remediation preparation order');
  checkFalse(order);pin(planPin);pin(bundlePin);pin(auditPin);pin(order.scope_sha256);pin(order.fleet_report_sha256);
  need(order.plan_sha256===planPin&&order.bundle_sha256===bundlePin&&order.expected_audit_sha256===auditPin&&order.client==='claude_code'&&
    order.contains_private_reviewed_instructions===true&&order.other_project_material_included===false&&order.full_library_included===false&&
    order.preparation_only===true&&order.project_change_performed===false,'Selected remediation order lineage or authority differs.');
  const {checked,audit}=await B.inspectDeclaredProjectAudit(order.expected_project_audit,auditPin,order.original_project_bundle,bundlePin,order.handoff_sha256);
  need(order.intake_sha256===checked.inspection.intake_sha256&&order.project_id===audit.project_id&&audit.client==='claude_code','Selected project intake or audit differs.');
  need(Array.isArray(order.operations)&&order.operations.length>0&&order.operations.length<=checked.verified.length&&
    order.selected_operation_count===order.operations.length,'Invalid exact selected operation population.');
  index(order.operations,o=>o.skill_name,'selected remediation skill');need(equal(order.operations,sorted(order.operations,o=>o.skill_name)),'Noncanonical selected remediation order.');
  need(Array.isArray(order.previous_packages)&&order.previous_packages.length<=order.operations.length,'Invalid retained predecessor package population.');
  const previous=index(order.previous_packages,p=>p.package_sha256,'exact previous package'),desired=index(checked.verified,e=>e.row.package_sha256,'selected desired package'),
    audited=index(audit.rows,r=>r.package_sha256,'selected audited package'),used=new Set();
  for(const o of order.operations){
    exact(o,['skill_name','action','desired_package_sha256','desired_skill_sha256','desired_skill_bytes','decision_review_sha256',
      'previous_package_sha256','direct_version_review_sha256','expected_current_skill_sha256','expected_current_skill_bytes'],'selected file preparation operation');
    pin(o.decision_review_sha256);const d=desired.get(o.desired_package_sha256),a=audited.get(o.desired_package_sha256);
    need(d&&a&&o.skill_name===d.row.skill_name&&o.desired_skill_sha256===a.desired_skill_sha256&&o.desired_skill_bytes===a.desired_skill_bytes&&
      o.expected_current_skill_sha256===a.current_skill_sha256&&o.expected_current_skill_bytes===a.current_skill_bytes,'Exact selected file operation differs.');
    if(o.action==='preview_missing_install'){
      need(a.state==='missing_skill'&&o.previous_package_sha256===null&&o.direct_version_review_sha256===null,'Missing-only preparation cannot overwrite an existing file.');
    }else if(o.action==='preview_version_upgrade'){
      need(a.state==='different_skill_bytes'&&o.previous_package_sha256!==o.desired_package_sha256,'Upgrade preparation requires declared different bytes.');
      const p=previous.get(o.previous_package_sha256);need(p&&!used.has(p.package_sha256),'Missing or duplicate exact retained predecessor package.');
      exact(p,['package_sha256','archive_file_sha256','inspection_sha256','skill_name','skill_sha256','skill_bytes','version_label','direct_version_review_sha256','material'],'original retained predecessor package');
      pin(p.direct_version_review_sha256);ident(p.version_label,'declared version label');
      need(p.skill_name===o.skill_name&&p.skill_sha256===o.expected_current_skill_sha256&&p.skill_bytes===o.expected_current_skill_bytes&&
        p.direct_version_review_sha256===o.direct_version_review_sha256,'Exact declared predecessor file or review pin differs.');
      const material=await Z.restoreArchive(p.material,p.archive_file_sha256,p.package_sha256),member=material.manifest.files['claude/'+p.skill_name+'/SKILL.md'];
      need(material.manifest.name===p.skill_name&&material.inspection.inspection_sha256===p.inspection_sha256&&member.sha256===p.skill_sha256&&member.bytes===p.skill_bytes,
        'Retained predecessor archive or exact observed file bytes differ.');
      used.add(p.package_sha256);
    }else throw Error('Unsupported selected file preparation operation.');
  }
  need(used.size===previous.size,'Unselected predecessor material included.');
  return {order,checked,audit};
}
export async function verifyProjectRemediationOrder(order,expected,inputs,candidates,candidatePin,plan,planPin){
  await verify(order,expected,ORDER,'order_sha256');
  const rebuilt=await makeProjectRemediationOrder(inputs,candidates,candidatePin,plan,planPin,order.project_id,true);
  need(equal(order,rebuilt),'Exact selected project remediation order differs from reviewed plan.');
  return rebuilt;
}

async function expectedStage(row){
  const extraction=await seal('openworkgraph.native-skill-archive-extraction.v1',{
    inspection_sha256:row.inspection_sha256,archive_file_sha256:row.archive_file_sha256,
    package_sha256:row.package_sha256,name:row.skill_name,exact_extracted_members_verified:true,installation_performed:false,
    source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,execution_authorized:false},'extraction_sha256');
  return {skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
    inspection_sha256:row.inspection_sha256,extraction_sha256:extraction.extraction_sha256,exact_staged_package_verified:true};
}
export async function inspectPreparationReceipt(receipt,expected,order,orderPin,planPin,bundlePin,auditPin){
  await verify(receipt,expected,PREPARATION,'preparation_sha256');
  exact(receipt,['format','order_sha256','plan_sha256','bundle_sha256','expected_audit_sha256','project_id','selected_operation_count',
    'original_bundle_filename','stages','missing_batch_plan_sha256','upgrade_preview_count','operations',
    'exact_current_selected_file_preflight_checked','exact_private_stages_checked','coordinator_full_private_plan_reconstructed',
    'existing_preview_functions_used','project_change_performed',...FLAGS,'preparation_sha256'],'operator-declared private preparation receipt');
  checkFalse(receipt);
  const {checked}=await inspectRemediationOrder(order,orderPin,planPin,bundlePin,auditPin);
  need(receipt.order_sha256===orderPin&&receipt.plan_sha256===planPin&&receipt.bundle_sha256===bundlePin&&receipt.expected_audit_sha256===auditPin&&
    receipt.project_id===order.project_id&&receipt.selected_operation_count===order.operations.length&&receipt.original_bundle_filename==='original-project-bundle.json'&&
    receipt.exact_current_selected_file_preflight_checked===true&&receipt.exact_private_stages_checked===true&&
    receipt.coordinator_full_private_plan_reconstructed===false&&receipt.existing_preview_functions_used===true&&receipt.project_change_performed===false,
    'Operator-declared preparation lineage differs.');
  const desired=index(checked.verified,e=>e.row.package_sha256,'selected desired package'),selected=new Map();
  for(const o of order.operations)selected.set(o.desired_package_sha256,desired.get(o.desired_package_sha256).row);
  for(const p of order.previous_packages)selected.set(p.package_sha256,p);
  const stages=[];
  for(const k of [...selected.keys()].sort())stages.push(await expectedStage(selected.get(k)));
  need(equal(receipt.stages,stages),'Exact declared private staged package population differs.');
  need(Array.isArray(receipt.operations)&&receipt.operations.length===order.operations.length,'Incomplete declared prepared preview population.');
  let batchId=null,batchPin=null,upgradeCount=0;const ids=new Set(),previewPins=new Set();
  for(let i=0;i<order.operations.length;i++){
    const o=order.operations[i],r=receipt.operations[i];
    exact(r,['skill_name','action','desired_package_sha256','previous_package_sha256','following_package_directory',
      'previous_package_directory','preview_filename','preview_sha256','operation_id'],'declared prepared preview row');
    const missing=o.action==='preview_missing_install',file=missing?'missing-batch-plan.json':'upgrade-'+o.skill_name+'-plan.json';
    need(r.skill_name===o.skill_name&&r.action===o.action&&r.desired_package_sha256===o.desired_package_sha256&&
      r.previous_package_sha256===o.previous_package_sha256&&r.following_package_directory==='packages/'+o.desired_package_sha256+'/package'&&
      r.previous_package_directory===(o.previous_package_sha256?'packages/'+o.previous_package_sha256+'/package':null)&&r.preview_filename===file,
      'Declared exact prepared preview path or package differs.');
    pin(r.preview_sha256,'retained preview pin');
    need(typeof r.operation_id==='string'&&/^[a-f0-9]{32}$/.test(r.operation_id),'Invalid opaque prepared operation ID.');
    if(missing&&batchId!==null){
      need(r.operation_id===batchId&&r.preview_sha256===batchPin,'Missing-only operations must share one exact reviewed batch preview.');
    }else{
      need(!ids.has(r.operation_id)&&!previewPins.has(r.preview_sha256),'Distinct prepared previews must have distinct operation IDs and pins.');
      ids.add(r.operation_id);previewPins.add(r.preview_sha256);
      if(missing){batchId=r.operation_id;batchPin=r.preview_sha256;}else upgradeCount++;
    }
  }
  need(receipt.missing_batch_plan_sha256===batchPin&&receipt.upgrade_preview_count===upgradeCount,'Declared prepared preview counts differ.');
  return {receipt,original_preview_files_independently_recomputed:false,original_project_files_independently_read:false};
}
