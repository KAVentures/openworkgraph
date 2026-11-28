/* Organization-wide selected native skill reconciliation.
 * Frozen scope over the existing exact private library. Returned project
 * audits are operator declarations, not direct access to installed files.
 * No prompts, original instructions, project paths, notes or credentials
 * are retained in the fleet artifacts.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as L from './implementation_delivery_skill_library.js';
import * as B from './implementation_delivery_skill_bundle.js';

export const SCOPE='openworkgraph.native-skill-fleet-scope.v1';
export const LEDGER='openworkgraph.native-skill-fleet-audit-ledger.v1';
export const REPORT='openworkgraph.native-skill-fleet-review.v1';
export const CHANGE='openworkgraph.native-skill-fleet-change-review.v1';
export const RETURN='openworkgraph.native-skill-fleet-audit-return.v1';
export const REQUEST='openworkgraph.native-skill-fleet-audit-request.v1';
export const CAPTURE='openworkgraph.native-skill-fleet-audit-capture.v1';
export const CHECKPOINT='openworkgraph.native-skill-fleet-checkpoint.v1';
const MAX_PROJECTS=L.MAX_PROJECTS,MAX_ASSIGNMENTS=L.MAX_ASSIGNMENTS,MAX_HISTORY=400;
const MAX_MINUTE=1000000000,MAX_DOCUMENT=8*1024*1024;
const enc=new TextEncoder();
const sorted=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
const clone=v=>JSON.parse(canonical(v));
const FLAGS=['project_identity_verified','operator_identity_verified','actual_installed_version_verified','client_discovery_verified',
  'skill_invocation_verified','client_permissions_verified','deployment_verified','business_outcome_verified',
  'source_authenticity_verified','execution_authorized','external_sharing_authorized'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const CLIENTS=['claude_code','chatgpt','claude_chat','other_manual'];
const AUDIT_STATES=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes',
  'unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path','client_not_supported'];
const REVIEW_STATES=['no_return','declared_receipt_stale',...AUDIT_STATES];
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_DOCUMENT,'Fleet artifact exceeds its local byte budget.');}
function minute(v,label){return integer(v,0,MAX_MINUTE,label);}
function checkFalse(v){need(FLAGS.every(k=>v[k]===false),'Unexpected fleet authority assertion.');}
function keysFor(rows){return rows.map(r=>r.project_id);}
function assignmentKey(r){return r.project_id+'|'+r.skill_name;}
function packageRow(p){return {skill_name:p.row.skill_name,package_sha256:p.row.package_sha256,
  archive_file_sha256:p.row.archive_file_sha256,inspection_sha256:p.row.inspection_sha256,
  assignment_review_sha256:p.row.assignment_review_sha256,version_label:p.row.version_label,
  desired_skill_sha256:p.checked.manifest.files['claude/'+p.row.skill_name+'/SKILL.md'].sha256,
  desired_skill_bytes:p.checked.manifest.files['claude/'+p.row.skill_name+'/SKILL.md'].bytes};}
function selectIds(projectIds,library){
  need(Array.isArray(projectIds)&&projectIds.length>0&&projectIds.length<=MAX_PROJECTS,'Select a bounded nonempty project population.');
  const known=new Set(library.projects.map(p=>p.project_id));
  for(const id of projectIds){ident(id,'declared project');need(known.has(id),'Unknown declared project.');}
  need(new Set(projectIds).size===projectIds.length,'Duplicate declared project.');
  return projectIds.slice().sort();
}
async function expectedProject(library,libraryPin,id){
  const project=library.projects.find(p=>p.project_id===id);
  need(project,'Unknown declared project.');
  const count=library.assignments.filter(a=>a.project_id===id).length;
  if(count===0)return {project_id:id,client:project.client,bundle_sha256:null,handoff_sha256:null,intake_sha256:null,packages:[]};
  const bundle=await B.makeProjectBundle(library,libraryPin,id,true);
  const checked=await B.inspectProjectBundle(bundle,bundle.bundle_sha256,bundle.handoff_sha256);
  return {project_id:id,client:project.client,bundle_sha256:bundle.bundle_sha256,handoff_sha256:bundle.handoff_sha256,
    intake_sha256:checked.inspection.intake_sha256,packages:checked.verified.map(packageRow)};
}
export async function freezeFleetScope(library,libraryPin,spec,confirmed){
  need(confirmed===true,'Explicit frozen fleet scope selection required.');
  exact(spec,['scope_id','project_ids','opened_minute','maximum_return_age_minutes','scope_review_sha256'],'fleet scope declaration');
  ident(spec.scope_id,'fleet scope ID');pin(spec.scope_review_sha256,'retained scope review');
  minute(spec.opened_minute,'declared scope opening minute');
  integer(spec.maximum_return_age_minutes,1,525600,'declared maximum return age');
  const verified=await L.inspectLibrary(library,libraryPin),ids=selectIds(spec.project_ids,verified);
  const projects=[];for(const id of ids)projects.push(await expectedProject(verified,libraryPin,id));
  const assignments=projects.reduce((n,p)=>n+p.packages.length,0);
  need(assignments<=MAX_ASSIGNMENTS,'Fleet selection exceeds assignment budget.');
  const result=await seal(SCOPE,{scope_id:spec.scope_id,library_sha256:libraryPin,scope_review_sha256:spec.scope_review_sha256,
    opened_minute:spec.opened_minute,maximum_return_age_minutes:spec.maximum_return_age_minutes,
    projects,project_count:projects.length,assignment_count:assignments,declared_time_only:true,
    includes_private_instruction_text:false,scope_selection_only:true,...flags()},'scope_sha256');
  budget(result);return result;
}
async function standaloneScope(scope,expected){
  budget(scope);await verify(scope,expected,SCOPE,'scope_sha256');
  exact(scope,['format','scope_id','library_sha256','scope_review_sha256','opened_minute','maximum_return_age_minutes',
    'projects','project_count','assignment_count','declared_time_only','includes_private_instruction_text','scope_selection_only',
    ...FLAGS,'scope_sha256'],'frozen fleet scope');
  ident(scope.scope_id,'fleet scope ID');pin(scope.library_sha256);pin(scope.scope_review_sha256);
  minute(scope.opened_minute,'declared scope opening minute');integer(scope.maximum_return_age_minutes,1,525600,'maximum return age');
  checkFalse(scope);need(scope.declared_time_only===true&&scope.includes_private_instruction_text===false&&scope.scope_selection_only===true,'Invalid fleet scope flags.');
  need(Array.isArray(scope.projects)&&scope.projects.length>0&&scope.projects.length<=MAX_PROJECTS&&scope.project_count===scope.projects.length,'Invalid frozen project population.');
  index(scope.projects,p=>p.project_id,'frozen project');need(equal(scope.projects,sorted(scope.projects,p=>p.project_id)),'Noncanonical frozen project order.');
  let count=0;
  for(const p of scope.projects){
    exact(p,['project_id','client','bundle_sha256','handoff_sha256','intake_sha256','packages'],'frozen project');
    ident(p.project_id,'project label');need(CLIENTS.includes(p.client),'Unknown declared client.');
    need(Array.isArray(p.packages)&&p.packages.length<=L.MAX_PACKAGES,'Invalid selected package population.');
    if(p.packages.length){for(const k of ['bundle_sha256','handoff_sha256','intake_sha256'])pin(p[k],k);}
    else need(p.bundle_sha256===null&&p.handoff_sha256===null&&p.intake_sha256===null,'Empty project must not assert a bundle.');
    index(p.packages,r=>r.skill_name,'native skill name');index(p.packages,r=>r.package_sha256,'selected package');
    need(equal(p.packages,sorted(p.packages,r=>r.skill_name)),'Noncanonical frozen package order.');
    for(const r of p.packages){
      exact(r,['skill_name','package_sha256','archive_file_sha256','inspection_sha256','assignment_review_sha256','version_label','desired_skill_sha256','desired_skill_bytes'],'selected fleet package');
      need(typeof r.skill_name==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(r.skill_name)&&!r.skill_name.includes('--'),'Invalid selected native skill name.');
      ident(r.version_label,'declared version label');
      for(const k of ['package_sha256','archive_file_sha256','inspection_sha256','assignment_review_sha256','desired_skill_sha256'])pin(r[k],k);
      integer(r.desired_skill_bytes,1,256*1024,'desired skill bytes');count++;
    }
  }
  need(count<=MAX_ASSIGNMENTS&&scope.assignment_count===count,'Frozen assignment population differs.');
  return scope;
}
export async function inspectFleetScope(scope,expected,library,libraryPin){
  await standaloneScope(scope,expected);
  need(scope.library_sha256===libraryPin,'Original frozen private library pin differs.');
  const rebuilt=await freezeFleetScope(library,libraryPin,{scope_id:scope.scope_id,project_ids:keysFor(scope.projects),
    opened_minute:scope.opened_minute,maximum_return_age_minutes:scope.maximum_return_age_minutes,scope_review_sha256:scope.scope_review_sha256},true);
  need(equal(scope,rebuilt),'Frozen fleet scope differs from exact original library selections.');
  return rebuilt;
}
function projectFor(scope,id){const p=scope.projects.find(p=>p.project_id===id);need(p&&p.packages.length>0,'Project has no frozen skill handoff.');return p;}
function auditShape(audit,project){
  exact(audit,['format','bundle_sha256','handoff_sha256','intake_sha256','project_id','client','project_binding_sha256',
    'selected_package_count','rows','state_counts','project_files_read_only','unrelated_skill_inventory_inspected',
    'actual_installed_version_verified','project_identity_verified','client_discovery_verified','skill_invocation_verified',
    'installation_performed','execution_authorized','deployment_verified','client_permissions_verified',
    'external_sharing_authorized','source_authenticity_verified','audit_sha256'],'original returned project file audit');
  need(audit.bundle_sha256===project.bundle_sha256&&audit.handoff_sha256===project.handoff_sha256&&audit.intake_sha256===project.intake_sha256&&
    audit.project_id===project.project_id&&audit.client===project.client&&audit.selected_package_count===project.packages.length&&
    audit.project_files_read_only===true,'Original audit differs from frozen project handoff.');
  for(const k of ['unrelated_skill_inventory_inspected','actual_installed_version_verified','project_identity_verified','client_discovery_verified',
    'skill_invocation_verified','installation_performed','execution_authorized','deployment_verified','client_permissions_verified','external_sharing_authorized','source_authenticity_verified'])
    need(audit[k]===false,'Unexpected original project audit authority assertion.');
  if(project.client==='claude_code')pin(audit.project_binding_sha256,'declared local project binding');
  else need(audit.project_binding_sha256===null,'Unsupported client cannot assert filesystem binding.');
  need(Array.isArray(audit.rows)&&audit.rows.length===project.packages.length,'Original audit must cover entire frozen project.');
  for(let i=0;i<project.packages.length;i++){
    const desired=project.packages[i],row=audit.rows[i];
    exact(row,['skill_name','package_sha256','desired_skill_sha256','desired_skill_bytes','state','current_skill_sha256','current_skill_bytes'],'selected audit row');
    need(row.skill_name===desired.skill_name&&row.package_sha256===desired.package_sha256&&row.desired_skill_sha256===desired.desired_skill_sha256&&
      row.desired_skill_bytes===desired.desired_skill_bytes&&AUDIT_STATES.includes(row.state),'Original selected audit row differs.');
    need(project.client==='claude_code'?row.state!=='client_not_supported':row.state==='client_not_supported','Audit state incompatible with declared client.');
    if(['exact_desired_skill_bytes_present','different_skill_bytes'].includes(row.state)){
      pin(row.current_skill_sha256);integer(row.current_skill_bytes,1,8*1024*1024,'declared current file bytes');
      const same=row.current_skill_sha256===desired.desired_skill_sha256&&row.current_skill_bytes===desired.desired_skill_bytes;
      need(same===(row.state==='exact_desired_skill_bytes_present'),'Declared observed state differs from current bytes.');
    }else need(row.current_skill_sha256===null&&row.current_skill_bytes===null,'Unknown observed state cannot assert bytes.');
  }
  const counts=Object.fromEntries(AUDIT_STATES.map(s=>[s,audit.rows.filter(r=>r.state===s).length]));
  need(equal(audit.state_counts,counts),'Original audit counts differ.');
}
export async function makeFleetAuditRequest(scope,scopePin,projectId,confirmed){
  need(confirmed===true,'Explicit selected project audit request required.');
  await standaloneScope(scope,scopePin);const p=projectFor(scope,projectId);
  return seal(REQUEST,{scope_sha256:scopePin,project_id:p.project_id,client:p.client,bundle_sha256:p.bundle_sha256,
    handoff_sha256:p.handoff_sha256,intake_sha256:p.intake_sha256,opened_minute:scope.opened_minute,
    selected_package_count:p.packages.length,selected_packages:p.packages.map(r=>({skill_name:r.skill_name,package_sha256:r.package_sha256,
      desired_skill_sha256:r.desired_skill_sha256,desired_skill_bytes:r.desired_skill_bytes})),
    includes_private_instruction_text:false,other_projects_included:false,read_only_audit_requested:true,...flags()},'request_sha256');
}
export async function inspectFleetCapture(scope,scopePin,capture,capturePin){
  await standaloneScope(scope,scopePin);await verify(capture,capturePin,CAPTURE,'capture_sha256');
  exact(capture,['format','scope_sha256','request_sha256','project_id','operator_id','run_id','declared_capture_minute',
    'audit','audit_sha256','fresh_local_read_declared','local_clock_independently_verified',
    'includes_private_instruction_text',...FLAGS,'capture_sha256'],'original project audit capture');
  checkFalse(capture);
  need(capture.scope_sha256===scopePin&&capture.fresh_local_read_declared===true&&
    capture.local_clock_independently_verified===false&&capture.includes_private_instruction_text===false,'Unexpected audit capture scope or assertions.');
  ident(capture.operator_id,'declared operator');need(typeof capture.run_id==='string'&&/^[a-f0-9]{32}$/.test(capture.run_id),'Invalid opaque capture run ID.');
  minute(capture.declared_capture_minute,'declared capture minute');need(capture.declared_capture_minute>=scope.opened_minute,'Capture precedes declared scope opening.');
  const project=projectFor(scope,capture.project_id),request=await makeFleetAuditRequest(scope,scopePin,project.project_id,true);
  need(capture.request_sha256===request.request_sha256,'Capture does not match the exact frozen project request.');
  await verify(capture.audit,capture.audit_sha256,B.AUDIT,'audit_sha256');auditShape(capture.audit,project);
  return capture;
}
async function checkReturn(scope,scopePin,returned,returnPin){
  await verify(returned,returnPin,RETURN,'return_sha256');
  exact(returned,['format','scope_sha256','project_id','operator_id','declared_received_minute','capture','capture_sha256','supersedes_return_sha256',
    'operator_declared_audit','original_installed_files_independently_read','includes_private_instruction_text',...FLAGS,'return_sha256'],'fleet audit return');
  checkFalse(returned);need(returned.scope_sha256===scopePin&&returned.operator_declared_audit===true&&
    returned.original_installed_files_independently_read===false&&returned.includes_private_instruction_text===false,'Fleet return scope or flags differ.');
  const project=projectFor(scope,returned.project_id);ident(returned.operator_id,'declared operator');
  minute(returned.declared_received_minute,'declared receipt minute');
  need(returned.declared_received_minute>=scope.opened_minute,'Return received before declared scope opening.');
  if(returned.supersedes_return_sha256!==null)pin(returned.supersedes_return_sha256,'exact previous return');
  const capture=await inspectFleetCapture(scope,scopePin,returned.capture,returned.capture_sha256);
  need(capture.project_id===project.project_id&&capture.operator_id===returned.operator_id&&capture.declared_capture_minute<=returned.declared_received_minute,
    'Capture project, declared operator or receipt chronology differs.');return returned;
}
export async function prepareFleetReturn(scope,scopePin,capture,capturePin,{declared_received_minute,supersedes_return_sha256=null},confirmed){
  need(confirmed===true,'Explicitly retain the operator-declared audit return.');
  await standaloneScope(scope,scopePin);
  await inspectFleetCapture(scope,scopePin,capture,capturePin);
  const returned=await seal(RETURN,{scope_sha256:scopePin,project_id:capture.project_id,operator_id:capture.operator_id,declared_received_minute,
    capture:clone(capture),capture_sha256:capturePin,supersedes_return_sha256,operator_declared_audit:true,
    original_installed_files_independently_read:false,includes_private_instruction_text:false,...flags()},'return_sha256');
  await checkReturn(scope,scopePin,returned,returned.return_sha256);return returned;
}
async function normalizeHistory(scope,scopePin,returns){
  need(Array.isArray(returns)&&returns.length<=MAX_HISTORY,'Fleet audit return history exceeds budget.');
  index(returns,r=>r.return_sha256,'exact return');const active=new Map(),captures=new Set(),runs=new Set();
  for(const r of returns){
    await checkReturn(scope,scopePin,r,r.return_sha256);
    // Identical file state may be genuinely reobserved. Only a distinct
    // capture ID and exact capture artifact may refresh its declared age.
    need(!captures.has(r.capture_sha256)&&!runs.has(r.capture.run_id),'Capture artifact or run ID already retained.');
    captures.add(r.capture_sha256);runs.add(r.capture.run_id);
    const previous=active.get(r.project_id);
    need(r.supersedes_return_sha256===(previous?.return_sha256??null),'Return must explicitly supersede the current exact project return.');
    if(previous)need(r.declared_received_minute>=previous.declared_received_minute&&r.capture.declared_capture_minute>=previous.capture.declared_capture_minute,'Return chronology conflicts with retained history.');
    active.set(r.project_id,r);
  }
  return {returns:clone(returns),active};
}
export async function makeFleetLedger(scope,scopePin,returns,confirmed){
  need(confirmed===true,'Explicit private fleet audit ledger retention required.');
  await standaloneScope(scope,scopePin);
  const h=await normalizeHistory(scope,scopePin,returns);
  const result=await seal(LEDGER,{scope_sha256:scopePin,returns:h.returns,return_count:h.returns.length,
    current_return_count:h.active.size,declared_time_only:true,includes_private_instruction_text:false,
    approval_restored:false,...flags()},'ledger_sha256');
  budget(result);return result;
}
export async function inspectFleetLedger(ledger,expected,scope,scopePin){
  budget(ledger);await verify(ledger,expected,LEDGER,'ledger_sha256');
  const rebuilt=await makeFleetLedger(scope,scopePin,ledger.returns,true);
  need(equal(ledger,rebuilt),'Fleet ledger differs from exact retained return history.');
  return rebuilt;
}
export async function appendFleetReturn(ledger,ledgerPin,scope,scopePin,returned,returnPin,confirmed){
  need(confirmed===true,'Explicit append of exact returned project audit required.');
  await inspectFleetLedger(ledger,ledgerPin,scope,scopePin);
  await checkReturn(scope,scopePin,returned,returnPin);
  return makeFleetLedger(scope,scopePin,[...ledger.returns,returned],true);
}
function classify(row,r,asOf,maxAge){
  if(!r)return {review_state:'no_return',declared_audit_state:null,declared_current_skill_sha256:null,declared_current_skill_bytes:null,
    return_sha256:null,capture_sha256:null,audit_sha256:null,declared_capture_minute:null,declared_received_minute:null,declared_age_minutes:null};
  const age=asOf-r.capture.declared_capture_minute;
  return {review_state:age>maxAge?'declared_receipt_stale':row.state,declared_audit_state:row.state,
    declared_current_skill_sha256:row.current_skill_sha256,declared_current_skill_bytes:row.current_skill_bytes,
    return_sha256:r.return_sha256,capture_sha256:r.capture_sha256,audit_sha256:r.capture.audit_sha256,declared_capture_minute:r.capture.declared_capture_minute,declared_received_minute:r.declared_received_minute,declared_age_minutes:age};
}
function action(state){
  switch(state){
    case 'no_return':return 'request_original_project_audit';
    case 'declared_receipt_stale':return 'request_new_project_audit';
    case 'missing_skill':return 'review_missing_directory_for_isolated_install';
    case 'different_skill_bytes':return 'inspect_existing_version_before_any_change';
    case 'unexpected_skill_directory_contents':return 'inspect_selected_directory_manually';
    case 'unsafe_or_unreadable_skill_path':return 'inspect_local_path_manually';
    case 'client_not_supported':return 'use_existing_manual_client_evaluation';
    case 'exact_desired_skill_bytes_present':return 'continue_separate_client_invocation_and_outcome_checks';
    default:throw Error('Unknown fleet review state.');
  }
}
function countStates(rows){return Object.fromEntries(REVIEW_STATES.map(s=>[s,rows.filter(r=>r.review_state===s).length]));}
export async function reviewFleet(scope,scopePin,ledger,ledgerPin,asOf,confirmed){
  need(confirmed===true,'Explicit fleet review required.');
  await standaloneScope(scope,scopePin);await inspectFleetLedger(ledger,ledgerPin,scope,scopePin);
  minute(asOf,'declared review minute');need(asOf>=scope.opened_minute,'Review precedes declared scope opening.');
  const {active}=await normalizeHistory(scope,scopePin,ledger.returns);
  need([...active.values()].every(r=>r.declared_received_minute<=asOf),'Review predates retained current return.');
  const projects=[],rows=[];
  for(const p of scope.projects){
    const r=active.get(p.project_id)||null,projectRows=[];
    for(let i=0;i<p.packages.length;i++){
      const desired=p.packages[i],status=classify(r?r.capture.audit.rows[i]:null,r,asOf,scope.maximum_return_age_minutes);
      const row={project_id:p.project_id,client:p.client,...clone(desired),...status,
        recommended_review_action:action(status.review_state)};
      projectRows.push(row);rows.push(row);
    }
    const status=p.packages.length===0?'no_selected_skills':!r?'no_return':
      asOf-r.capture.declared_capture_minute>scope.maximum_return_age_minutes?'declared_receipt_stale':
      p.client!=='claude_code'?'client_not_supported':'declared_current_return';
    projects.push({project_id:p.project_id,client:p.client,selected_count:p.packages.length,project_review_state:status,
      current_return_sha256:r?.return_sha256??null,declared_capture_minute:r?.capture.declared_capture_minute??null,declared_received_minute:r?.declared_received_minute??null,
      review_state_counts:countStates(projectRows)});
  }
  const counts=countStates(rows),matching=counts.exact_desired_skill_bytes_present;
  const report=await seal(REPORT,{scope_sha256:scopePin,ledger_sha256:ledgerPin,library_sha256:scope.library_sha256,
    scope_id:scope.scope_id,declared_review_minute:asOf,maximum_return_age_minutes:scope.maximum_return_age_minutes,
    project_count:projects.length,assignment_count:rows.length,project_rows:projects,assignment_rows:rows,
    review_state_counts:counts,declared_current_exact_file_count:matching,
    other_or_unknown_assignment_count:rows.length-matching,declared_time_only:true,
    includes_private_instruction_text:false,original_project_files_independently_read:false,...flags()},'report_sha256');
  budget(report);return report;
}
export async function verifyFleetReport(report,expected,scope,scopePin,ledger,ledgerPin){
  await verify(report,expected,REPORT,'report_sha256');
  const rebuilt=await reviewFleet(scope,scopePin,ledger,ledgerPin,report.declared_review_minute,true);
  need(equal(report,rebuilt),'Exact fleet report differs from original frozen scope and return ledger.');
  return rebuilt;
}
export async function compareFleetReports(previous,following,confirmed){
  need(confirmed===true,'Explicit comparison of retained fleet reviews required.');
  // Both review artifacts must be recomputed against their exact scopes
  // and ledgers. A self-hash of a summary is insufficient.
  exact(previous,['report','reportPin','scope','scopePin','ledger','ledgerPin'],'previous fleet review basis');
  exact(following,['report','reportPin','scope','scopePin','ledger','ledgerPin'],'following fleet review basis');
  for(const b of [previous,following])await verifyFleetReport(b.report,b.reportPin,b.scope,b.scopePin,b.ledger,b.ledgerPin);
  const a=previous.report,b=following.report;
  need(a.scope_id===b.scope_id&&b.declared_review_minute>=a.declared_review_minute,'Use the same declared fleet program and nondecreasing review minute.');
  const ai=index(a.assignment_rows,assignmentKey,'previous project skill'),bi=index(b.assignment_rows,assignmentKey,'following project skill');
  const keys=[...new Set([...ai.keys(),...bi.keys()])].sort(),rows=[];
  for(const key of keys){
    const old=ai.get(key)||null,next=bi.get(key)||null,current=next||old;
    let change;
    if(!old)change='assignment_added';
    else if(!next)change='assignment_removed';
    else if(old.client!==next.client||old.package_sha256!==next.package_sha256||old.assignment_review_sha256!==next.assignment_review_sha256)
      change='assignment_changed';
    else if(old.review_state!==next.review_state)change='declared_review_state_changed';
    else if(old.capture_sha256!==next.capture_sha256)change='new_declared_audit_same_state';
    else change='unchanged';
    rows.push({project_id:current.project_id,skill_name:current.skill_name,change,
      previous_package_sha256:old?.package_sha256??null,following_package_sha256:next?.package_sha256??null,
      previous_review_state:old?.review_state??null,following_review_state:next?.review_state??null,
      previous_audit_sha256:old?.audit_sha256??null,following_audit_sha256:next?.audit_sha256??null,
      previous_capture_sha256:old?.capture_sha256??null,following_capture_sha256:next?.capture_sha256??null,
      comparable_assignment:!!old&&!!next&&change!=='assignment_changed'});
  }
  const categories=['assignment_added','assignment_removed','assignment_changed','declared_review_state_changed','new_declared_audit_same_state','unchanged'];
  return seal(CHANGE,{scope_id:a.scope_id,previous_scope_sha256:a.scope_sha256,following_scope_sha256:b.scope_sha256,
    previous_report_sha256:previous.reportPin,following_report_sha256:following.reportPin,
    previous_assignment_count:a.assignment_count,following_assignment_count:b.assignment_count,
    rows,change_counts:Object.fromEntries(categories.map(k=>[k,rows.filter(r=>r.change===k).length])),
    causal_improvement_verified:false,includes_private_instruction_text:false,original_project_files_independently_read:false,...flags()},'change_sha256');
}

export async function makeFleetCheckpoint(scope,scopePin,ledger,ledgerPin,report,reportPin,confirmed){
  need(confirmed===true,'Explicit local fleet checkpoint retention required.');
  await verifyFleetReport(report,reportPin,scope,scopePin,ledger,ledgerPin);
  const out=await seal(CHECKPOINT,{scope:clone(scope),scope_sha256:scopePin,ledger:clone(ledger),ledger_sha256:ledgerPin,
    report:clone(report),report_sha256:reportPin,includes_private_instruction_text:false,approval_restored:false,
    original_private_library_included:false,...flags()},'checkpoint_sha256');
  budget(out);return out;
}
export async function inspectFleetCheckpoint(checkpoint,expected){
  budget(checkpoint);await verify(checkpoint,expected,CHECKPOINT,'checkpoint_sha256');
  const rebuilt=await makeFleetCheckpoint(checkpoint.scope,checkpoint.scope_sha256,checkpoint.ledger,checkpoint.ledger_sha256,
    checkpoint.report,checkpoint.report_sha256,true);
  need(equal(checkpoint,rebuilt),'Exact original fleet checkpoint differs.');
  return rebuilt;
}
export function comparisonBasis(checkpoint){
  return {scope:checkpoint.scope,scopePin:checkpoint.scope_sha256,ledger:checkpoint.ledger,ledgerPin:checkpoint.ledger_sha256,
    report:checkpoint.report,reportPin:checkpoint.report_sha256};
}
