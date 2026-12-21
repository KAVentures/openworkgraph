/* Freeze reviewed native shadow cases after the exact fleet design handoff.
 * All case contents, commands, policies, rubrics and source-check specifications
 * remain separate private originals. This roster is a bounded test design, not
 * an authorization, a source-system operation, or an invocation receipt.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as M from './implementation_delivery_skill_mixed_fleet.js';
import * as B from './implementation_delivery_skill_bundle.js';

export const ROSTER='openworkgraph.native-skill-shadow-case-roster.v1';
export const CASE_TYPES=['representative','exception','boundary','negative_control'];
export const MAX_CASES=100;
const MAX_BYTES=8*1024*1024-1,enc=new TextEncoder();
const TOOL=/^[A-Za-z0-9_.:/-]{1,160}$/;
const FLAGS=['project_identity_verified','operator_identity_verified','case_representativeness_verified',
  'case_source_association_verified','policy_compliance_verified','client_discovery_verified','client_permissions_verified',
  'skill_invocation_verified','business_outcome_verified','deployment_verified','execution_authorized',
  'external_sharing_authorized','actual_shadow_test_authorized','blindness_guaranteed'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const sortBy=(a,k)=>a.slice().sort((x,y)=>k(x)<k(y)?-1:k(x)>k(y)?1:0);
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_BYTES,'Selected shadow case roster exceeds local byte budget.');}
export async function reviewedToolScopeDigest(names){
  need(Array.isArray(names)&&names.length<=100&&names.every(n=>typeof n==='string'&&TOOL.test(n)&&!n.startsWith('--'))&&
    new Set(names).size===names.length,'Invalid exact reviewed tool name inventory.');
  return digest(names.slice().sort());
}
function validateCases(cases,skills){
  need(Array.isArray(cases)&&cases.length>0&&cases.length<=MAX_CASES,'Select a bounded nonempty reviewed case population.');
  index(cases,r=>r.case_id,'opaque shadow case');
  index(cases,r=>r.skill_name+'|'+r.task_sha256,'exact task for selected skill');
  const by=index(skills,r=>r.skill_name,'selected shadow design skill');
  for(const c of cases){
    exact(c,['case_id','skill_name','case_type','task_sha256','policy_record_sha256','reviewed_tool_names_sha256',
      'reviewed_tool_count','review_rubric_sha256','source_check_spec_sha256','case_review_sha256'],'reviewed shadow case');
    ident(c.case_id,'opaque shadow case ID');need(by.has(c.skill_name)&&CASE_TYPES.includes(c.case_type),'Case lies outside selected skill or declared case type.');
    for(const k of ['task_sha256','policy_record_sha256','reviewed_tool_names_sha256','review_rubric_sha256','source_check_spec_sha256','case_review_sha256'])pin(c[k],k);
    integer(c.reviewed_tool_count,0,100,'declared reviewed tool count');
  }
  for(const s of skills)need(cases.some(c=>c.skill_name===s.skill_name&&c.case_type==='representative'),
    'Every selected skill requires at least one explicitly reviewed representative case.');
  return sortBy(cases,c=>c.skill_name+'|'+c.case_id).map(c=>({...c}));
}
function auditBasis(inputs,handoff){
  const project=inputs.following.scope.projects.find(p=>p.project_id===handoff.project_id);
  need(project&&project.client==='claude_code','Selected shadow design requires the exact native Claude Code project.');
  const latest=inputs.following.ledger.returns.filter(r=>r.project_id===project.project_id).at(-1);
  need(latest,'Following exact selected project audit missing.');
  const a=latest.capture.audit;
  need(a.bundle_sha256===project.bundle_sha256&&a.handoff_sha256===project.handoff_sha256&&a.intake_sha256===project.intake_sha256&&
    a.project_id===project.project_id&&a.client==='claude_code','Following project audit lineage differs.');
  pin(a.project_binding_sha256,'declared local audit project binding');
  const packages=index(project.packages,p=>p.package_sha256,'frozen selected project package'),auditRows=index(a.rows,r=>r.package_sha256,'declared audited package');
  const skills=handoff.rows.map(r=>{
    const pkg=packages.get(r.desired_package_sha256),observed=auditRows.get(r.desired_package_sha256);
    need(pkg&&observed&&pkg.skill_name===r.skill_name&&observed.skill_name===r.skill_name&&
      observed.state==='exact_desired_skill_bytes_present'&&observed.current_skill_sha256===pkg.desired_skill_sha256&&
      observed.current_skill_bytes===pkg.desired_skill_bytes&&r.following_capture_sha256===latest.capture_sha256&&r.following_audit_sha256===a.audit_sha256,
      'Selected shadow design skill differs from exact latest declared file evidence.');
    return {skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,archive_file_sha256:pkg.archive_file_sha256,
      inspection_sha256:pkg.inspection_sha256,desired_skill_sha256:pkg.desired_skill_sha256,desired_skill_bytes:pkg.desired_skill_bytes,
      case_selection_review_sha256:r.case_selection_review_sha256};
  });
  return {project,latest,a,skills};
}
export async function makeShadowCaseRoster(inputs,ledger,ledgerPin,report,reportPin,handoff,handoffPin,spec,confirmed){
  need(confirmed===true,'Explicit separate shadow case roster review required.');
  await M.verifyShadowDesignHandoff(handoff,handoffPin,inputs,ledger,ledgerPin,report,reportPin);
  exact(spec,['reviewer_id','review_record_sha256','cases'],'reviewed shadow case roster declaration');
  ident(spec.reviewer_id,'opaque roster reviewer');pin(spec.review_record_sha256,'independent case roster review');
  const {project,latest,a,skills}=auditBasis(inputs,handoff),cases=validateCases(spec.cases,skills);
  const roster=await seal(ROSTER,{shadow_design_handoff_sha256:handoffPin,mixed_fleet_report_sha256:reportPin,
    following_checkpoint_sha256:report.following_checkpoint_sha256,project_id:handoff.project_id,client:project.client,
    bundle_sha256:project.bundle_sha256,collection_handoff_sha256:project.handoff_sha256,intake_sha256:project.intake_sha256,
    following_capture_sha256:latest.capture_sha256,following_audit_sha256:a.audit_sha256,project_binding_sha256:a.project_binding_sha256,
    reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,selected_skill_count:skills.length,case_count:cases.length,
    skills,cases,declared_case_type_counts:Object.fromEntries(CASE_TYPES.map(k=>[k,cases.filter(c=>c.case_type===k).length])),
    separate_private_originals_required:true,shadow_design_only:true,project_change_performed:false,
    includes_private_instruction_text:false,other_project_material_included:false,...flags()},'roster_sha256');
  budget(roster);return roster;
}
export async function verifyShadowCaseRoster(roster,expected,inputs,ledger,ledgerPin,report,reportPin,handoff,handoffPin){
  budget(roster);await verify(roster,expected,ROSTER,'roster_sha256');
  const rebuilt=await makeShadowCaseRoster(inputs,ledger,ledgerPin,report,reportPin,handoff,handoffPin,
    {reviewer_id:roster.reviewer_id,review_record_sha256:roster.review_record_sha256,cases:roster.cases},true);
  need(equal(roster,rebuilt),'Exact retained reviewed shadow case roster differs.');
  return rebuilt;
}
const HANDOFF_FLAGS=['project_identity_verified','operator_identity_verified','actual_installed_version_verified',
  'client_discovery_verified','client_permissions_verified','skill_invocation_verified','business_outcome_verified',
  'deployment_verified','execution_authorized','external_sharing_authorized','actual_remediation_execution_verified',
  'causal_improvement_verified','chronology_independently_verified'];
const REQUIREMENTS=['fresh_exact_local_setup_review','independent_case_and_task_selection','company_policy_and_tool_scope',
  'isolated_native_client_observation','independent_output_and_source_outcome_review'];
async function inspectDesignHandoff(handoff,expected){
  await verify(handoff,expected,M.HANDOFF,'handoff_sha256');
  exact(handoff,['format','mixed_fleet_report_sha256','baseline_sha256','mixed_ledger_sha256','following_checkpoint_sha256',
    'project_id','reviewer_id','review_record_sha256','selected_skill_count','rows','shadow_design_only','actual_shadow_test_authorized',
    'source_case_association_verified','includes_private_instruction_text','original_private_library_included',
    'other_project_material_included',...HANDOFF_FLAGS,'handoff_sha256'],'selected shadow design handoff');
  need(handoff.shadow_design_only===true&&[...HANDOFF_FLAGS,'actual_shadow_test_authorized','source_case_association_verified',
    'includes_private_instruction_text','original_private_library_included','other_project_material_included'].every(k=>handoff[k]===false),
    'Unexpected shadow design authority or privacy assertion.');
  ident(handoff.project_id,'opaque project');ident(handoff.reviewer_id,'opaque reviewer');
  for(const k of ['mixed_fleet_report_sha256','baseline_sha256','mixed_ledger_sha256','following_checkpoint_sha256','review_record_sha256'])pin(handoff[k],k);
  need(Array.isArray(handoff.rows)&&handoff.rows.length>0&&handoff.rows.length<=40&&handoff.selected_skill_count===handoff.rows.length,
    'Invalid selected shadow handoff population.');
  index(handoff.rows,r=>r.skill_name,'selected shadow design skill');
  for(const r of handoff.rows){
    exact(r,['project_id','skill_name','desired_package_sha256','case_selection_review_sha256','preparation_sha256','preview_sha256',
      'mixed_review_sha256','step_receipt_sha256','independent_final_receipt_sha256','following_capture_sha256','following_audit_sha256',
      'required_separate_reviews','invocation_required_but_not_established'],'selected shadow design assignment');
    need(r.project_id===handoff.project_id&&typeof r.skill_name==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(r.skill_name)&&
      !r.skill_name.includes('--')&&r.invocation_required_but_not_established===true&&equal(r.required_separate_reviews,REQUIREMENTS),
      'Unexpected selected shadow design assignment.');
    for(const k of Object.keys(r).filter(k=>k.endsWith('_sha256')))pin(r[k],k);
  }
  return handoff;
}
export async function inspectRosterForLocalProject(roster,expected,handoff,handoffPin,bundle,bundlePin,collectionPin,audit,auditPin){
  budget(roster);await verify(roster,expected,ROSTER,'roster_sha256');
  await inspectDesignHandoff(handoff,handoffPin);
  exact(roster,['format','shadow_design_handoff_sha256','mixed_fleet_report_sha256','following_checkpoint_sha256','project_id','client',
    'bundle_sha256','collection_handoff_sha256','intake_sha256','following_capture_sha256','following_audit_sha256','project_binding_sha256',
    'reviewer_id','review_record_sha256','selected_skill_count','case_count','skills','cases','declared_case_type_counts',
    'separate_private_originals_required','shadow_design_only','project_change_performed','includes_private_instruction_text',
    'other_project_material_included',...FLAGS,'roster_sha256'],'selected native shadow roster');
  need(FLAGS.every(k=>roster[k]===false)&&roster.separate_private_originals_required===true&&roster.shadow_design_only===true&&
    roster.project_change_performed===false&&roster.includes_private_instruction_text===false&&roster.other_project_material_included===false,
    'Unexpected roster authority or privacy assertion.');
  ident(roster.reviewer_id,'opaque roster reviewer');pin(roster.review_record_sha256);
  for(const k of ['mixed_fleet_report_sha256','following_checkpoint_sha256','following_capture_sha256','project_binding_sha256','intake_sha256'])pin(roster[k],k);
  need(roster.shadow_design_handoff_sha256===handoffPin&&roster.mixed_fleet_report_sha256===handoff.mixed_fleet_report_sha256&&
    roster.following_checkpoint_sha256===handoff.following_checkpoint_sha256&&roster.project_id===handoff.project_id&&roster.client==='claude_code'&&
    roster.bundle_sha256===bundlePin&&roster.collection_handoff_sha256===collectionPin&&roster.following_audit_sha256===auditPin,
    'Selected shadow roster lineage differs.');
  const checked=await B.inspectProjectBundle(bundle,bundlePin,collectionPin);
  const a=(await B.inspectDeclaredProjectAudit(audit,auditPin,bundle,bundlePin,collectionPin)).audit;
  need(a.project_id===roster.project_id&&a.client===roster.client&&a.intake_sha256===roster.intake_sha256&&
    a.project_binding_sha256===roster.project_binding_sha256,'Exact declared selected project audit differs.');
  need(Array.isArray(roster.skills)&&roster.skills.length>0&&roster.skills.length===handoff.selected_skill_count&&
    roster.selected_skill_count===roster.skills.length&&handoff.rows.length===roster.skills.length,'Exact selected shadow skill denominator differs.');
  const by=index(checked.verified,r=>r.row.package_sha256,'exact retained selected package'),audited=index(a.rows,r=>r.package_sha256,'exact declared audited package');
  index(roster.skills,r=>r.skill_name,'selected shadow skill');
  for(let i=0;i<roster.skills.length;i++){
    const r=roster.skills[i],h=handoff.rows[i],entry=by.get(r.desired_package_sha256),observed=audited.get(r.desired_package_sha256);
    exact(r,['skill_name','desired_package_sha256','archive_file_sha256','inspection_sha256','desired_skill_sha256','desired_skill_bytes','case_selection_review_sha256'],'selected exact roster skill');
    need(entry&&observed&&r.skill_name===h.skill_name&&r.desired_package_sha256===h.desired_package_sha256&&
      r.case_selection_review_sha256===h.case_selection_review_sha256&&h.following_audit_sha256===auditPin&&h.following_capture_sha256===roster.following_capture_sha256&&
      r.skill_name===entry.row.skill_name&&r.archive_file_sha256===entry.row.archive_file_sha256&&r.inspection_sha256===entry.row.inspection_sha256&&
      observed.state==='exact_desired_skill_bytes_present'&&observed.current_skill_sha256===r.desired_skill_sha256&&
      observed.current_skill_bytes===r.desired_skill_bytes,'Exact selected reviewed roster skill differs.');
  }
  const cases=validateCases(roster.cases,roster.skills);
  need(equal(cases,roster.cases)&&roster.case_count===cases.length&&equal(roster.declared_case_type_counts,
    Object.fromEntries(CASE_TYPES.map(k=>[k,cases.filter(c=>c.case_type===k).length]))),'Exact reviewed case population differs.');
  return {roster,checked,audit:a,coordinator_full_private_review_reconstructed:false};
}
