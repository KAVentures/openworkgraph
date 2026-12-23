/* Independent browser review of the local missing-only native batch
 * installer. These are operator-returned receipts, not live filesystem reads.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as B from './implementation_delivery_skill_bundle.js';

export const PLAN='openworkgraph.native-skill-batch-install-plan.v1';
export const STAGED='openworkgraph.native-skill-batch-staged-inventory.v1';
export const COMPLETE='openworkgraph.native-skill-batch-install-receipt.v1';
export const INSPECTION='openworkgraph.native-skill-batch-install-journal-inspection.v1';
export const REVIEW='openworkgraph.native-skill-batch-install-review.v1';
export const EXTRACTION='openworkgraph.native-skill-archive-extraction.v1';
export const INDIVIDUAL='openworkgraph.native-skill-project-receipt.v1';
const MAX=40,OP=/^[a-f0-9]{32}$/;
const STATES=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes','unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path'];
const AUTHORITY=['project_isolation_verified','client_stopped_verified','client_permissions_verified','client_discovery_verified',
  'skill_invocation_verified','actual_installed_version_verified','business_outcome_verified','deployment_verified','execution_authorized','external_sharing_authorized'];
const flags=()=>Object.fromEntries(AUTHORITY.map(k=>[k,false]));
const sorted=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
const clone=o=>JSON.parse(canonical(o));
function falseClaims(doc){need(AUTHORITY.every(k=>doc[k]===false),'Unexpected batch install authority assertion.');}
function opaqueOp(v){need(typeof v==='string'&&OP.test(v),'Invalid opaque batch operation ID.');return v;}
function pins(values,allowed,label,empty=false){
  need(Array.isArray(values)&&values.length<=MAX&&(empty||values.length>0),'Invalid '+label+' inventory.');
  for(const p of values)pin(p,label);
  need(new Set(values).size===values.length&&values.every(p=>allowed.has(p))&&equal(values,values.slice().sort()),'Unknown, duplicate or noncanonical '+label+'.');
  return values;
}
function member(entry){return entry.checked.manifest.files['claude/'+entry.row.skill_name+'/SKILL.md'];}
function operation(entry){
  const r=entry.row,m=member(entry);
  return {skill_name:r.skill_name,package_sha256:r.package_sha256,archive_file_sha256:r.archive_file_sha256,inspection_sha256:r.inspection_sha256,
    skill_relative_path:'.claude/skills/'+r.skill_name+'/SKILL.md',desired_skill_sha256:m.sha256,desired_skill_bytes:m.bytes,action:'install_missing_only'};
}
export async function inspectBatchPlan(plan,expected,bundle,bundlePin,handoffPin){
  await verify(plan,expected,PLAN,'plan_sha256');
  exact(plan,['format','bundle_sha256','handoff_sha256','intake_sha256','project_id','client','operation_id','project_binding_sha256',
    'preflight_audit','candidate_package_sha256s','selection_mode','selected_package_sha256s','operations','other_selected_package_count',
    'project_change_performed',...AUTHORITY,'plan_sha256'],'missing-only installation plan');
  falseClaims(plan);opaqueOp(plan.operation_id);pin(plan.project_binding_sha256,'local declared project binding');
  need(plan.project_change_performed===false,'Preview cannot assert project changes.');
  const checked=await B.inspectProjectBundle(bundle,bundlePin,handoffPin),info=checked.inspection;
  need(plan.bundle_sha256===bundlePin&&plan.handoff_sha256===handoffPin&&plan.intake_sha256===info.intake_sha256&&
    plan.project_id===info.project_id&&plan.client===info.client&&plan.client==='claude_code','Exact isolated batch bundle lineage differs.');
  const {audit}=await B.inspectDeclaredProjectAudit(plan.preflight_audit,plan.preflight_audit.audit_sha256,bundle,bundlePin,handoffPin);
  need(audit.project_binding_sha256===plan.project_binding_sha256,'Exact preflight project binding differs.');
  const missing=new Set(audit.rows.filter(r=>r.state==='missing_skill').map(r=>r.package_sha256));
  const candidates=pins(plan.candidate_package_sha256s,missing,'declared absent directory candidate',true),
    selected=pins(plan.selected_package_sha256s,new Set(candidates),'explicit selected install package');
  need(['explicit','all_missing'].includes(plan.selection_mode)&&(plan.selection_mode!=='all_missing'||equal(selected,candidates)),
    'Invalid explicit missing skill selection mode.');
  const selectedSet=new Set(selected),operations=checked.verified.filter(p=>selectedSet.has(p.row.package_sha256)).map(operation);
  need(equal(plan.operations,operations)&&plan.other_selected_package_count===info.selected_package_count-operations.length,'Exact selected operation inventory differs.');
  return {plan,checked,audit};
}
async function expectedExtraction(entry){
  const original=entry.checked.inspection,m=entry.checked.manifest;
  return seal(EXTRACTION,{inspection_sha256:original.inspection_sha256,archive_file_sha256:original.archive_file_sha256,
    package_sha256:m.package_sha256,name:m.name,exact_extracted_members_verified:true,installation_performed:false,
    source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,execution_authorized:false},'extraction_sha256');
}
async function expectedIndividual(entry){
  const m=entry.checked.manifest,r=entry.row;
  return seal(INDIVIDUAL,{operation:'install',package_sha256:r.package_sha256,packet_sha256:m.packet_sha256,proposal_sha256:m.proposal_sha256,
    skill_relative_path:'.claude/skills/'+r.skill_name+'/SKILL.md',skill_sha256:member(entry).sha256,
    exact_installed_file_checked:true,skill_present_after_operation:true,project_isolation_verified:false,client_discovery_verified:false,
    skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,business_outcome_verified:false,
    execution_authorized:false},'receipt_sha256');
}
function selectedEntries(basis){
  const selected=new Set(basis.plan.selected_package_sha256s);
  return basis.checked.verified.filter(e=>selected.has(e.row.package_sha256));
}
async function expectedStaged(basis){
  const rows=[];
  for(const e of selectedEntries(basis)){
    const r=e.row,extraction=await expectedExtraction(e);
    rows.push({skill_name:r.skill_name,package_sha256:r.package_sha256,archive_file_sha256:r.archive_file_sha256,
      inspection_sha256:r.inspection_sha256,extraction_sha256:extraction.extraction_sha256,exact_staged_package_verified:true});
  }
  return seal(STAGED,{plan_sha256:basis.plan.plan_sha256,bundle_sha256:basis.plan.bundle_sha256,operation_id:basis.plan.operation_id,
    rows,staged_package_count:rows.length,project_change_performed:false,...flags()},'staged_sha256');
}
async function inspectStage(staged,stagedPin,basis){
  await verify(staged,stagedPin,STAGED,'staged_sha256');
  const expected=await expectedStaged(basis);
  need(equal(staged,expected),'Exact staged package population differs.');
  return staged;
}
async function inspectIndividuals(receipts,basis){
  const entries=selectedEntries(basis);
  need(Array.isArray(receipts)&&receipts.length===entries.length,'Retain every exact individual installation receipt.');
  const by=index(receipts,r=>r.package_sha256,'individual installed package');
  const result=[];
  for(const e of entries){
    const original=by.get(e.row.package_sha256);need(original,'Missing individual installation receipt.');
    const expected=await expectedIndividual(e);
    need(equal(original,expected),'Exact individual installation receipt differs from selected package.');
    result.push(original);
  }
  return result;
}
async function expectedCompletion(basis,staged,receipts,post,bundle,bundlePin,handoffPin){
  const plan=basis.plan;
  const {audit}=await B.inspectDeclaredProjectAudit(post,post.audit_sha256,bundle,bundlePin,handoffPin);
  need(audit.project_binding_sha256===plan.project_binding_sha256,'Post-install project binding differs.');
  const selected=new Set(plan.selected_package_sha256s),before=index(plan.preflight_audit.rows,r=>r.package_sha256,'preflight selected row');
  for(const r of audit.rows){
    if(selected.has(r.package_sha256))need(r.state==='exact_desired_skill_bytes_present','Selected post-install file does not match desired exact bytes.');
    else need(equal(r,before.get(r.package_sha256)),'Other selected file state changed during installation.');
  }
  return seal(COMPLETE,{plan_sha256:plan.plan_sha256,staged_sha256:staged.staged_sha256,bundle_sha256:plan.bundle_sha256,
    handoff_sha256:plan.handoff_sha256,intake_sha256:plan.intake_sha256,project_id:plan.project_id,operation_id:plan.operation_id,
    project_binding_sha256:plan.project_binding_sha256,post_audit_sha256:audit.audit_sha256,installed_missing_skill_count:receipts.length,
    individual_receipts:receipts.map(r=>({package_sha256:r.package_sha256,receipt_sha256:r.receipt_sha256,skill_sha256:r.skill_sha256,skill_relative_path:r.skill_relative_path})),
    exact_selected_files_checked:true,other_selected_file_states_unchanged:true,existing_skill_overwrite_performed:false,
    existing_skill_removal_performed:false,project_change_performed:true,...flags()},'batch_receipt_sha256');
}
export async function inspectBatchCompletion({plan,planPin,bundle,bundlePin,handoffPin,staged,stagedPin,individualReceipts,postAudit,postAuditPin,receipt,receiptPin}){
  const basis=await inspectBatchPlan(plan,planPin,bundle,bundlePin,handoffPin);
  await inspectStage(staged,stagedPin,basis);
  const receipts=await inspectIndividuals(individualReceipts,basis);
  pin(postAuditPin,'independent retained post-install audit pin');
  need(postAudit.audit_sha256===postAuditPin,'Post-install audit independent pin differs.');
  await verify(receipt,receiptPin,COMPLETE,'batch_receipt_sha256');
  const expected=await expectedCompletion(basis,staged,receipts,postAudit,bundle,bundlePin,handoffPin);
  need(equal(receipt,expected),'Exact retained batch completion receipt differs.');
  return {basis,receipt,postAudit,staged,individualReceipts:receipts};
}
function allowedStage(value){return ['missing','invalid','exact'].includes(value);}
function allowedFinal(value){return ['missing','invalid','present_without_independent_pin','exact_independently_pinned_receipt'].includes(value);}
export async function inspectBatchJournal({plan,planPin,bundle,bundlePin,handoffPin,journal,journalPin}){
  const basis=await inspectBatchPlan(plan,planPin,bundle,bundlePin,handoffPin);
  await verify(journal,journalPin,INSPECTION,'inspection_sha256');
  exact(journal,['format','plan_sha256','bundle_sha256','handoff_sha256','intake_sha256','project_id','operation_id',
    'project_binding_sha256','current_audit_sha256','planned_install_count','journal_plan_status','staged_inventory_status',
    'batch_receipt_status','batch_receipt_sha256','rows','exact_retained_stage_count','exact_retained_individual_receipt_count',
    'current_exact_desired_file_count','automatic_recovery_performed','project_change_performed',...AUTHORITY,'inspection_sha256'],
    'operator-declared batch journal inspection');
  falseClaims(journal);
  need(journal.plan_sha256===planPin&&journal.bundle_sha256===bundlePin&&journal.handoff_sha256===handoffPin&&
    journal.intake_sha256===plan.intake_sha256&&journal.project_id===plan.project_id&&journal.operation_id===plan.operation_id&&
    journal.project_binding_sha256===plan.project_binding_sha256&&journal.automatic_recovery_performed===false&&journal.project_change_performed===false,
    'Batch journal inspection lineage differs.');
  pin(journal.current_audit_sha256,'retained current project audit pin');
  need(allowedStage(journal.journal_plan_status)&&allowedStage(journal.staged_inventory_status)&&allowedFinal(journal.batch_receipt_status),
    'Unexpected declared batch journal status.');
  if(['present_without_independent_pin','exact_independently_pinned_receipt'].includes(journal.batch_receipt_status))
    pin(journal.batch_receipt_sha256,'retained batch receipt pin');
  else need(journal.batch_receipt_sha256===null,'Missing or invalid batch receipt cannot assert a pin.');
  const entries=selectedEntries(basis);
  need(journal.planned_install_count===entries.length&&Array.isArray(journal.rows)&&journal.rows.length===entries.length,'Journal must retain every planned installation.');
  for(let i=0;i<entries.length;i++){
    const e=entries[i],r=journal.rows[i],m=member(e),expected=await expectedIndividual(e);
    exact(r,['skill_name','package_sha256','stage_status','individual_receipt_status','individual_receipt_sha256',
      'current_file_state','current_skill_sha256','desired_skill_sha256'],'declared individual install journal row');
    need(r.skill_name===e.row.skill_name&&r.package_sha256===e.row.package_sha256&&r.desired_skill_sha256===m.sha256&&
      allowedStage(r.stage_status)&&allowedStage(r.individual_receipt_status)&&STATES.includes(r.current_file_state),'Exact planned journal row differs.');
    if(r.individual_receipt_status==='exact')need(r.individual_receipt_sha256===expected.receipt_sha256,'Declared exact individual receipt pin differs.');
    else need(r.individual_receipt_sha256===null,'Missing or invalid individual receipt cannot assert a pin.');
    if(r.current_file_state==='exact_desired_skill_bytes_present')need(r.current_skill_sha256===m.sha256,'Declared exact current skill hash differs.');
    else if(r.current_file_state==='different_skill_bytes')pin(r.current_skill_sha256,'declared different current file hash');
    else need(r.current_skill_sha256===null,'Unknown current file state cannot assert a hash.');
  }
  need(journal.exact_retained_stage_count===journal.rows.filter(r=>r.stage_status==='exact').length&&
    journal.exact_retained_individual_receipt_count===journal.rows.filter(r=>r.individual_receipt_status==='exact').length&&
    journal.current_exact_desired_file_count===journal.rows.filter(r=>r.current_file_state==='exact_desired_skill_bytes_present').length,
    'Declared batch journal counts differ.');
  if(journal.staged_inventory_status==='exact')need(journal.exact_retained_stage_count===entries.length,'Exact staged inventory requires every planned stage.');
  if(['present_without_independent_pin','exact_independently_pinned_receipt'].includes(journal.batch_receipt_status)){
    need(journal.journal_plan_status==='exact'&&journal.staged_inventory_status==='exact'&&journal.exact_retained_individual_receipt_count===entries.length,
      'Declared retained completion requires exact plan, all staged packages and individual receipts.');
  }
  return {basis,journal};
}
export async function reconcileBatch({plan,planPin,bundle,bundlePin,handoffPin,journal,journalPin,completion=null,currentAudit=null,currentAuditPin=null,confirmed}){
  need(confirmed===true,'Explicit independent batch artifact review required.');
  const {basis}=await inspectBatchJournal({plan,planPin,bundle,bundlePin,handoffPin,journal,journalPin});
  let verifiedCompletion=null;
  if(completion!==null){
    exact(completion,['staged','stagedPin','individualReceipts','postAudit','postAuditPin','receipt','receiptPin'],'exact original completion artifact set');
    const verified=await inspectBatchCompletion({plan,planPin,bundle,bundlePin,handoffPin,...completion});
    need(journal.batch_receipt_sha256===verified.receipt.batch_receipt_sha256&&
      ['present_without_independent_pin','exact_independently_pinned_receipt'].includes(journal.batch_receipt_status),'Original completion receipt differs from returned journal inspection.');
    verifiedCompletion=verified.receipt.batch_receipt_sha256;
  }
  let currentRechecked=false;
  if(currentAudit!==null){
    const {audit}=await B.inspectDeclaredProjectAudit(currentAudit,currentAuditPin,bundle,bundlePin,handoffPin);
    need(audit.audit_sha256===journal.current_audit_sha256&&audit.project_binding_sha256===plan.project_binding_sha256,'Returned current audit differs from journal inspection.');
    const by=index(audit.rows,r=>r.package_sha256,'current selected audit row');
    for(const r of journal.rows){
      const a=by.get(r.package_sha256);need(a&&a.state===r.current_file_state&&a.current_skill_sha256===r.current_skill_sha256&&
        a.desired_skill_sha256===r.desired_skill_sha256,'Current audit row differs from declared journal row.');
    }
    currentRechecked=true;
  }else need(currentAuditPin===null,'Current audit pin requires the original audit artifact.');
  return seal(REVIEW,{bundle_sha256:bundlePin,handoff_sha256:handoffPin,plan_sha256:planPin,journal_inspection_sha256:journalPin,
    project_id:plan.project_id,operation_id:plan.operation_id,planned_install_count:journal.planned_install_count,
    exact_declared_stage_count:journal.exact_retained_stage_count,exact_declared_individual_receipt_count:journal.exact_retained_individual_receipt_count,
    current_declared_exact_file_count:journal.current_exact_desired_file_count,
    remaining_declared_current_attention_count:journal.planned_install_count-journal.current_exact_desired_file_count,
    original_completion_artifact_set_verified:verifiedCompletion!==null,original_completion_receipt_sha256:verifiedCompletion,
    original_current_audit_artifact_matched:currentRechecked,current_audit_sha256:journal.current_audit_sha256,
    operator_declared_journal:true,original_project_files_independently_read:false,rows:clone(journal.rows),
    automatic_recovery_performed:false,project_change_performed:false,...flags()},'review_sha256');
}
