/* Independent structure and receipt verification for a minimized mixed
 * native skill journal return. The original private order is retained by
 * the coordinator; the operator never has to share raw journal backups.
 */
import {canonical,exact,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as R from './implementation_delivery_skill_remediation.js';
import * as B from './implementation_delivery_skill_bundle.js';
import * as C from './implementation_delivery_skill_batch.js';
import * as Z from './implementation_delivery_skill_zip.js';

export const PLAN='openworkgraph.native-skill-mixed-remediation-plan.v1';
export const STEP='openworkgraph.native-skill-mixed-remediation-step-receipt.v1';
export const RECEIPT='openworkgraph.native-skill-mixed-remediation-receipt.v1';
export const INSPECTION='openworkgraph.native-skill-mixed-remediation-journal-inspection.v1';
export const BUNDLE='openworkgraph.native-skill-mixed-remediation-review-bundle.v1';
export const REVIEW='openworkgraph.native-skill-mixed-remediation-return-review.v1';
export const VERSION_PLAN='openworkgraph.native-skill-version-transition-plan.v1';
export const VERSION_RECEIPT='openworkgraph.native-skill-version-transition-receipt.v1';
const MAX_BYTES=8*1024*1024-1,enc=new TextEncoder();
const OP=/^[a-f0-9]{32}$/;
const FLAGS=['project_identity_verified','project_isolation_verified','client_stopped_verified',
  'previous_package_identity_verified','actual_installed_version_verified','client_permissions_verified',
  'client_discovery_verified','skill_invocation_verified','business_outcome_verified','deployment_verified',
  'execution_authorized','external_sharing_authorized','automatic_recovery_performed'];
const VERSION_FLAGS=['project_isolation_verified','client_stopped_verified','client_permissions_verified',
  'client_discovery_verified','skill_invocation_verified','business_outcome_verified','external_side_effects_undone',
  'deployment_verified','execution_authorized'];
const STATES=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes',
  'unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path','client_not_supported'];
const flags=(keys=FLAGS)=>Object.fromEntries(keys.map(k=>[k,false]));
const sorted=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_BYTES,'Minimized mixed journal exceeds local document budget.');}
function checkFalse(v){need(FLAGS.every(k=>v[k]===false),'Unexpected mixed remediation authority assertion.');}
function opId(v){need(typeof v==='string'&&OP.test(v),'Invalid opaque mixed operation ID.');return v;}
function bodyOf(v,key){return Object.fromEntries(Object.entries(v).filter(([k])=>k!=='format'&&k!==key));}
export async function expectedAfterAudit(before,packagePins){
  const selected=new Set(packagePins),rows=before.rows.map(r=>selected.has(r.package_sha256)?{
    ...r,state:'exact_desired_skill_bytes_present',current_skill_sha256:r.desired_skill_sha256,current_skill_bytes:r.desired_skill_bytes}:r);
  return seal(B.AUDIT,{...bodyOf(before,'audit_sha256'),rows,
    state_counts:Object.fromEntries(STATES.map(s=>[s,rows.filter(r=>r.state===s).length]))},'audit_sha256');
}
async function orderedSteps(order,preparation){
  const missing=order.operations.filter(o=>o.action==='preview_missing_install'),
    upgrades=sorted(order.operations.filter(o=>o.action==='preview_version_upgrade'),o=>o.skill_name),
    groups=[...(missing.length?[missing]:[]),...upgrades.map(o=>[o])],by=index(preparation.operations,r=>r.skill_name,'prepared exact skill');
  let before=order.expected_project_audit;const result=[];
  for(let i=0;i<groups.length;i++){
    const operations=groups[i],p=by.get(operations[0].skill_name),after=await expectedAfterAudit(before,operations.map(o=>o.desired_package_sha256));
    const step={ordinal:i+1,kind:p.action==='preview_missing_install'?'missing_batch':'upgrade',
      step_directory:'step-'+String(i+1).padStart(3,'0'),preview_filename:p.preview_filename,preview_sha256:p.preview_sha256,
      preview_operation_id:p.operation_id,operations:operations.map(o=>({skill_name:o.skill_name,desired_package_sha256:o.desired_package_sha256,
        previous_package_sha256:o.previous_package_sha256,desired_skill_sha256:o.desired_skill_sha256,desired_skill_bytes:o.desired_skill_bytes})),
      expected_before_audit_sha256:before.audit_sha256,expected_after_audit_sha256:after.audit_sha256};
    result.push({step,before,after});before=after;
  }
  need(result.length>0,'No exact reviewed mixed operations.');return result;
}
async function verifiedInputs({order,orderPin,coordinatorPlanPin,bundlePin,auditPin,preparation,preparationPin}){
  await R.inspectPreparationReceipt(preparation,preparationPin,order,orderPin,coordinatorPlanPin,bundlePin,auditPin);
  const {checked}=await R.inspectRemediationOrder(order,orderPin,coordinatorPlanPin,bundlePin,auditPin);
  return {order,orderPin,coordinatorPlanPin,bundlePin,auditPin,preparation,preparationPin,checked};
}
async function expectedPlan(basis,operationId,steps){
  const {order,preparation,preparationPin,checked}=basis;
  opId(operationId);need(!preparation.operations.some(r=>r.operation_id===operationId),'Mixed operation ID must differ from prepared preview IDs.');
  return seal(PLAN,{order_sha256:order.order_sha256,coordinator_plan_sha256:order.plan_sha256,preparation_sha256:preparationPin,
    bundle_sha256:order.bundle_sha256,handoff_sha256:order.handoff_sha256,intake_sha256:order.intake_sha256,project_id:order.project_id,
    client:order.client,operation_id:operationId,project_binding_sha256:order.expected_project_audit.project_binding_sha256,
    initial_audit_sha256:order.expected_audit_sha256,expected_final_audit_sha256:steps.at(-1).after.audit_sha256,
    step_count:steps.length,selected_operation_count:order.operations.length,other_selected_package_count:checked.verified.length-order.operations.length,
    steps:steps.map(s=>s.step),missing_batch_first:true,complete_selected_population_recheck_required:true,
    project_change_performed:false,includes_private_instruction_text:false,...flags()},'plan_sha256');
}
export async function inspectMixedPlan(plan,planPin,inputs){
  budget(plan);await verify(plan,planPin,PLAN,'plan_sha256');
  const basis=await verifiedInputs(inputs),steps=await orderedSteps(basis.order,basis.preparation),rebuilt=await expectedPlan(basis,plan.operation_id,steps);
  need(equal(plan,rebuilt),'Exact mixed remediation plan differs from the original reviewed preparation.');
  return {...basis,plan,planPin,steps};
}
function lineCount(raw){
  if(!raw.length)return 0;
  // Match Python splitlines(keepends=True) rather than normalizing CR,
  // Unicode line separators or a missing terminal newline.
  const parts=raw.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/u);
  return parts.length-(parts.at(-1)===''?1:0);
}
function versionMaterial(checked,name){
  const m=checked.manifest,member=m.files['claude/'+name+'/SKILL.md'];
  return {package_sha256:m.package_sha256,packet_sha256:m.packet_sha256,proposal_sha256:m.proposal_sha256,draft_sha256:m.draft_sha256,
    manifest_file_sha256:checked.inspection.members['manifest.json'].sha256,skill_sha256:member.sha256,skill_bytes:member.bytes};
}
async function inspectVersionPreview(preview,basis,s){
  const {step}=s,op=step.operations[0],name=op.skill_name;
  await verify(preview,step.preview_sha256,VERSION_PLAN,'plan_sha256');
  exact(preview,['format','operation','operation_id','name','project_binding_sha256','skill_relative_path','previous','following',
    'reviewed_diff','rollback_of_receipt_sha256','project_change_performed','execution_authorized','deployment_verified','plan_sha256'],'original version preview');
  need(preview.operation==='upgrade'&&preview.operation_id===step.preview_operation_id&&preview.name===name&&
    preview.skill_relative_path==='.claude/skills/'+name+'/SKILL.md'&&preview.rollback_of_receipt_sha256===null&&
    preview.project_change_performed===false&&preview.execution_authorized===false&&preview.deployment_verified===false,'Original exact upgrade preview differs.');
  pin(preview.project_binding_sha256,'declared version-specific project binding');
  const p=basis.order.previous_packages.find(r=>r.package_sha256===op.previous_package_sha256),
    desired=basis.checked.verified.find(r=>r.row.package_sha256===op.desired_package_sha256);
  need(p&&desired,'Exact original upgrade material missing.');
  const old=await Z.restoreArchive(p.material,p.archive_file_sha256,p.package_sha256),next=desired.checked;
  need(equal(preview.previous,versionMaterial(old,name))&&equal(preview.following,versionMaterial(next,name)),'Exact upgrade version metadata differs from original retained archives.');
  const diff=preview.reviewed_diff;
  exact(diff,['previous_line_count','following_line_count','diff_available','added_lines','removed_lines','diff_sha256'],'reviewed version diff summary');
  const path='claude/'+name+'/SKILL.md',n=lineCount(old.rendered_files[path]),m=lineCount(next.rendered_files[path]);
  need(diff.previous_line_count===n&&diff.following_line_count===m&&diff.diff_available===(Math.max(n,m)<=4000),'Original reviewed diff line population differs.');
  if(diff.diff_available){integer(diff.added_lines,0,m,'declared added lines');integer(diff.removed_lines,0,n,'declared removed lines');pin(diff.diff_sha256,'retained diff hash');}
  else need(diff.added_lines===null&&diff.removed_lines===null&&diff.diff_sha256===null,'Unavailable reviewed diff cannot assert counts.');
  return preview;
}
async function expectedVersionReceipt(preview){
  return seal(VERSION_RECEIPT,{plan_sha256:preview.plan_sha256,operation:preview.operation,operation_id:preview.operation_id,
    name:preview.name,project_binding_sha256:preview.project_binding_sha256,previous_package_sha256:preview.previous.package_sha256,
    following_package_sha256:preview.following.package_sha256,previous_skill_sha256:preview.previous.skill_sha256,
    following_skill_sha256:preview.following.skill_sha256,rollback_of_receipt_sha256:null,exact_previous_bytes_checked:true,
    exact_replacement_bytes_checked:true,private_backup_retained:true,project_change_performed:true,...flags(VERSION_FLAGS)},'receipt_sha256');
}
async function inspectPreview(preview,basis,s){
  const {step,before}=s,o=basis.order;
  if(step.kind==='upgrade')return inspectVersionPreview(preview,basis,s);
  const checked=await C.inspectBatchPlan(preview,step.preview_sha256,o.original_project_bundle,o.bundle_sha256,o.handoff_sha256);
  need(preview.operation_id===step.preview_operation_id&&preview.selection_mode==='explicit'&&
    equal(preview.selected_package_sha256s,step.operations.map(r=>r.desired_package_sha256).sort())&&equal(checked.audit,before),
    'Original missing-only batch preview differs from exact reviewed mixed step.');
  return preview;
}
async function verifyNested(nested,preview,basis,s,expected){
  const {step,after}=s,o=basis.order;
  if(step.kind==='upgrade'){
    exact(nested,['kind','receipt'],'original upgrade receipt artifacts');need(nested.kind==='upgrade','Unexpected nested receipt kind.');
    await verify(nested.receipt,expected,VERSION_RECEIPT,'receipt_sha256');
    need(equal(nested.receipt,await expectedVersionReceipt(preview)),'Exact original upgrade receipt differs.');
    return expected;
  }
  exact(nested,['kind','staged','individual_receipts','post_audit','receipt'],'original missing-only batch completion artifacts');
  need(nested.kind==='missing_batch'&&equal(nested.post_audit,after),'Original nested batch post-audit differs from exact ordered step.');
  await C.inspectBatchCompletion({plan:preview,planPin:step.preview_sha256,bundle:o.original_project_bundle,bundlePin:o.bundle_sha256,handoffPin:o.handoff_sha256,
    staged:nested.staged,stagedPin:nested.staged.staged_sha256,individualReceipts:nested.individual_receipts,
    postAudit:nested.post_audit,postAuditPin:after.audit_sha256,receipt:nested.receipt,receiptPin:expected});
  return expected;
}
export async function expectedStepReceipt(plan,step,operationReceiptPin){
  pin(operationReceiptPin,'exact nested operation receipt');
  return seal(STEP,{plan_sha256:plan.plan_sha256,ordinal:step.ordinal,operation_id:plan.operation_id,kind:step.kind,
    preview_sha256:step.preview_sha256,preview_operation_id:step.preview_operation_id,operation_receipt_sha256:operationReceiptPin,
    before_audit_sha256:step.expected_before_audit_sha256,after_audit_sha256:step.expected_after_audit_sha256,
    changed_package_sha256s:step.operations.map(o=>o.desired_package_sha256),
    complete_selected_population_checked_before_and_after:true,project_change_performed:true,...flags()},'step_receipt_sha256');
}
export async function expectedMixedReceipt(plan,stepReceipts){
  need(stepReceipts.length===plan.step_count,'Incomplete exact mixed step receipt population.');
  for(let i=0;i<stepReceipts.length;i++)need(equal(stepReceipts[i],await expectedStepReceipt(plan,plan.steps[i],stepReceipts[i].operation_receipt_sha256)),
    'Exact mixed step receipt differs.');
  return seal(RECEIPT,{plan_sha256:plan.plan_sha256,order_sha256:plan.order_sha256,coordinator_plan_sha256:plan.coordinator_plan_sha256,
    preparation_sha256:plan.preparation_sha256,bundle_sha256:plan.bundle_sha256,handoff_sha256:plan.handoff_sha256,intake_sha256:plan.intake_sha256,
    project_id:plan.project_id,operation_id:plan.operation_id,project_binding_sha256:plan.project_binding_sha256,
    initial_audit_sha256:plan.initial_audit_sha256,final_audit_sha256:plan.expected_final_audit_sha256,completed_step_count:stepReceipts.length,
    changed_skill_count:plan.selected_operation_count,installed_missing_count:plan.steps.filter(s=>s.kind==='missing_batch').reduce((n,s)=>n+s.operations.length,0),
    upgraded_skill_count:plan.steps.filter(s=>s.kind==='upgrade').reduce((n,s)=>n+s.operations.length,0),other_selected_package_count:plan.other_selected_package_count,
    step_receipts:stepReceipts.map(r=>({ordinal:r.ordinal,kind:r.kind,preview_sha256:r.preview_sha256,operation_receipt_sha256:r.operation_receipt_sha256,
      step_receipt_sha256:r.step_receipt_sha256})),complete_selected_final_state_checked:true,other_selected_file_states_unchanged:true,
    project_change_performed:true,...flags()},'receipt_sha256');
}
function documentStatus(v){return ['missing','invalid','exact'].includes(v);}
function directoryStatus(v){return ['missing','invalid','present'].includes(v);}
function nestedStatus(v){return ['missing','invalid','incomplete_or_invalid','exact_retained_receipt'].includes(v);}
function finalStatus(v){return ['missing','invalid','present_without_independent_pin','exact_independently_pinned_receipt'].includes(v);}
function presentFinal(v){return ['present_without_independent_pin','exact_independently_pinned_receipt'].includes(v);}
function originalOrNull(v,status,expected,label){
  if(status==='exact')need(equal(v,expected),'Exact original '+label+' differs.');
  else need(v===null,'Missing or invalid '+label+' cannot carry an original artifact.');
}
export async function inspectMixedReviewBundle(value,expected,planPin,inputs,finalReceiptPin=null){
  budget(value);await verify(value,expected,BUNDLE,'review_bundle_sha256');
  exact(value,['format','order_sha256','coordinator_plan_sha256','bundle_sha256','expected_audit_sha256','preparation_sha256','plan_sha256',
    'inspection_sha256','project_id','preparation','plan','inspection','steps','final_audit','receipt','contains_private_instruction_text',
    'original_private_journal_included','original_private_order_included','project_change_performed',...FLAGS,'review_bundle_sha256'],'minimized mixed review bundle');
  checkFalse(value);
  need(value.order_sha256===inputs.orderPin&&value.coordinator_plan_sha256===inputs.coordinatorPlanPin&&value.bundle_sha256===inputs.bundlePin&&
    value.expected_audit_sha256===inputs.auditPin&&value.preparation_sha256===inputs.preparationPin&&value.plan_sha256===planPin&&
    value.project_id===inputs.order.project_id&&equal(value.preparation,inputs.preparation)&&value.contains_private_instruction_text===false&&
    value.original_private_journal_included===false&&value.original_private_order_included===false&&value.project_change_performed===false,
    'Minimized return differs from the exact retained original order and preparation.');
  const basis=await inspectMixedPlan(value.plan,planPin,inputs),{plan,steps}=basis,j=value.inspection;
  await verify(j,value.inspection_sha256,INSPECTION,'inspection_sha256');
  exact(j,['format','plan_sha256','order_sha256','preparation_sha256','bundle_sha256','project_id','operation_id','project_binding_sha256',
    'journal_plan_status','steps_directory_status','planned_step_count','exact_retained_step_receipt_count','exact_retained_operation_receipt_count',
    'steps','final_audit_status','completion_receipt_status','completion_receipt_sha256','current_audit','current_audit_sha256',
    'current_exact_selected_operation_file_count','selected_operation_count','current_complete_selected_state_matches_expected_final',
    'project_change_performed','includes_private_instruction_text',...FLAGS,'inspection_sha256'],'declared mixed journal inspection');
  checkFalse(j);
  need(j.plan_sha256===planPin&&j.order_sha256===basis.orderPin&&j.preparation_sha256===basis.preparationPin&&j.bundle_sha256===basis.bundlePin&&
    j.project_id===plan.project_id&&j.operation_id===plan.operation_id&&j.project_binding_sha256===plan.project_binding_sha256&&
    j.project_change_performed===false&&j.includes_private_instruction_text===false&&j.planned_step_count===steps.length&&
    j.selected_operation_count===plan.selected_operation_count&&documentStatus(j.journal_plan_status)&&directoryStatus(j.steps_directory_status)&&
    documentStatus(j.final_audit_status)&&finalStatus(j.completion_receipt_status),'Declared mixed journal lineage or states differ.');
  const {audit:current}=await B.inspectDeclaredProjectAudit(j.current_audit,j.current_audit_sha256,basis.order.original_project_bundle,basis.bundlePin,plan.handoff_sha256);
  need(current.project_binding_sha256===plan.project_binding_sha256,'Declared current audit binding differs.');
  const selected=new Set(plan.steps.flatMap(s=>s.operations.map(o=>o.desired_package_sha256))),expectedFinal=steps.at(-1).after;
  need(j.current_exact_selected_operation_file_count===current.rows.filter(r=>selected.has(r.package_sha256)&&r.state==='exact_desired_skill_bytes_present').length&&
    j.current_complete_selected_state_matches_expected_final===equal(current,expectedFinal),'Declared current selected file totals differ.');
  need(Array.isArray(j.steps)&&j.steps.length===steps.length&&Array.isArray(value.steps)&&value.steps.length===steps.length,'Returned journal must retain every original ordered step.');
  let nestedCount=0;const receipts=[],summary=[];
  for(let i=0;i<steps.length;i++){
    const s=steps[i],{step,before,after}=s,r=j.steps[i],d=value.steps[i];
    exact(r,['ordinal','kind','preview_sha256','before_audit_status','after_audit_status','operation_journal_status','operation_receipt_sha256',
      'step_receipt_status','step_receipt_sha256'],'declared mixed journal step');
    exact(d,['ordinal','preview','before_audit','after_audit','nested_artifacts','step_receipt'],'original minimized step documents');
    need(r.ordinal===step.ordinal&&d.ordinal===step.ordinal&&r.kind===step.kind&&r.preview_sha256===step.preview_sha256&&
      documentStatus(r.before_audit_status)&&documentStatus(r.after_audit_status)&&documentStatus(r.step_receipt_status)&&nestedStatus(r.operation_journal_status),
      'Exact returned ordered step differs.');
    if(j.steps_directory_status!=='present')need([r.before_audit_status,r.after_audit_status,r.operation_journal_status,r.step_receipt_status].every(x=>x===j.steps_directory_status),
      'Missing or invalid steps directory cannot assert original step artifacts.');
    await inspectPreview(d.preview,basis,s);
    originalOrNull(d.before_audit,r.before_audit_status,before,'before-audit');originalOrNull(d.after_audit,r.after_audit_status,after,'after-audit');
    if(r.operation_journal_status==='exact_retained_receipt'){
      pin(r.operation_receipt_sha256);await verifyNested(d.nested_artifacts,d.preview,basis,s,r.operation_receipt_sha256);nestedCount++;
    }else need(r.operation_receipt_sha256===null&&d.nested_artifacts===null,'Missing or invalid nested receipt cannot assert original artifacts.');
    if(r.step_receipt_status==='exact'){
      need(r.before_audit_status==='exact'&&r.after_audit_status==='exact'&&r.operation_journal_status==='exact_retained_receipt','Exact outer step requires original nested and audit artifacts.');
      const receipt=await expectedStepReceipt(plan,step,r.operation_receipt_sha256);
      need(equal(d.step_receipt,receipt)&&r.step_receipt_sha256===receipt.step_receipt_sha256,'Exact original outer step receipt differs.');
      receipts.push(receipt);
    }else need(r.step_receipt_sha256===null&&d.step_receipt===null,'Missing or invalid outer step cannot assert a receipt.');
    summary.push({ordinal:r.ordinal,kind:r.kind,preview_sha256:r.preview_sha256,
      selected_skill_names:step.operations.map(o=>o.skill_name),before_audit_status:r.before_audit_status,
      after_audit_status:r.after_audit_status,operation_journal_status:r.operation_journal_status,operation_receipt_sha256:r.operation_receipt_sha256,
      step_receipt_status:r.step_receipt_status,step_receipt_sha256:r.step_receipt_sha256});
  }
  need(j.exact_retained_step_receipt_count===receipts.length&&j.exact_retained_operation_receipt_count===nestedCount,'Declared original receipt totals differ.');
  originalOrNull(value.final_audit,j.final_audit_status,expectedFinal,'final-audit');
  let verifiedReceipt=null;
  if(presentFinal(j.completion_receipt_status)){
    need(j.journal_plan_status==='exact'&&j.steps_directory_status==='present'&&j.final_audit_status==='exact'&&receipts.length===steps.length,
      'Declared complete mixed receipt requires every exact original step.');
    const receipt=await expectedMixedReceipt(plan,receipts);
    need(equal(value.receipt,receipt)&&j.completion_receipt_sha256===receipt.receipt_sha256,'Exact original mixed completion receipt differs.');
    verifiedReceipt=receipt.receipt_sha256;
  }else need(value.receipt===null&&j.completion_receipt_sha256===null,'Missing or invalid completion cannot assert a final receipt.');
  if(finalReceiptPin!==null){pin(finalReceiptPin,'independent final mixed receipt');need(finalReceiptPin===verifiedReceipt,'Independently retained final mixed receipt differs or is missing.');}
  const review=await seal(REVIEW,{review_bundle_sha256:expected,plan_sha256:planPin,order_sha256:basis.orderPin,
    preparation_sha256:basis.preparationPin,inspection_sha256:value.inspection_sha256,project_id:plan.project_id,
    operation_id:plan.operation_id,planned_step_count:steps.length,selected_operation_count:plan.selected_operation_count,
    original_prepared_preview_pin_count:steps.length,exact_original_nested_receipt_count:nestedCount,exact_original_outer_step_receipt_count:receipts.length,
    original_final_receipt_recomputed:verifiedReceipt!==null,original_final_receipt_sha256:verifiedReceipt,
    independent_final_receipt_pin_matched:finalReceiptPin!==null,operator_declared_completion_status:j.completion_receipt_status,
    current_audit_sha256:j.current_audit_sha256,current_declared_exact_selected_operation_file_count:j.current_exact_selected_operation_file_count,
    current_declared_complete_selected_state_matches_expected_final:j.current_complete_selected_state_matches_expected_final,
    steps:summary,version_diff_independently_recomputed:false,original_project_files_independently_read:false,
    original_private_backup_files_independently_read:false,actual_remediation_execution_verified:false,
    includes_private_instruction_text:false,...flags()},'review_sha256');
  return {review,basis};
}
export async function verifyMixedReturnReview(review,expected,value,valuePin,planPin,inputs,finalReceiptPin=null){
  await verify(review,expected,REVIEW,'review_sha256');
  const rebuilt=await inspectMixedReviewBundle(value,valuePin,planPin,inputs,finalReceiptPin);
  need(equal(review,rebuilt.review),'Exact original mixed return review differs.');
  return rebuilt;
}
