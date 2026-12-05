/* Purpose-limited project bundle built from exact private library selections.
 * The receiving operator can independently verify all original stored ZIPs
 * without the sender's full private library, project notes or other skills.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as L from './implementation_delivery_skill_library.js';
import * as Z from './implementation_delivery_skill_zip.js';

export const BUNDLE='openworkgraph.native-skill-project-bundle.v1';
export const INTAKE='openworkgraph.native-skill-project-bundle-intake.v1';
export const AUDIT='openworkgraph.native-skill-project-file-audit.v1';
export const AUDIT_REVIEW='openworkgraph.native-skill-project-audit-review.v1';
const MAX_BYTES=8*1024*1024-1,MAX_PACKAGE_COUNT=L.MAX_PACKAGES;
const ENCODER=new TextEncoder();
const NAME=/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/;
const CLIENTS=['claude_code','chatgpt','claude_chat','other_manual'];
const AUDIT_STATES=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes','unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path','client_not_supported'];
const sorted=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
const clone=o=>JSON.parse(canonical(o));
const safety=()=>({execution_authorized:false,deployment_verified:false,client_permissions_verified:false,
  external_sharing_authorized:false,source_authenticity_verified:false});
const HANDOFF_FALSE=['original_private_package_bytes_included','project_identity_verified','actual_installed_version_verified',
  'deployment_verified','execution_authorized','external_sharing_authorized','actual_client_setup_verified','client_permissions_verified'];
function docBudget(value){need(ENCODER.encode(canonical(value)).byteLength<=MAX_BYTES,'Selected project bundle exceeds local byte budget.');}
function opaque(value,label){ident(value,label);return value;}
function skillName(value){need(typeof value==='string'&&NAME.test(value)&&!value.includes('--'),'Invalid existing skill name.');return value;}
function requireFalse(value,keys){need(keys.every(k=>value[k]===false),'Unexpected project artifact authority assertion.');}
function archiveFilename(row){return 'owg-'+skillName(row.skill_name)+'-'+pin(row.package_sha256).slice(0,16)+'.zip';}
function validateHandoffRow(row){
  exact(row,['package_sha256','archive_file_sha256','inspection_sha256','skill_name','version_label','assignment_review_sha256','archive_filename'],'project handoff package');
  for(const key of ['package_sha256','archive_file_sha256','inspection_sha256','assignment_review_sha256'])pin(row[key],key);
  skillName(row.skill_name);opaque(row.version_label,'declared version label');
  need(row.archive_filename===archiveFilename(row),'Unexpected portable archive filename.');
  return row;
}
export async function inspectStandaloneHandoff(handoff,expected){
  await verify(handoff,expected,L.HANDOFF,'handoff_sha256');
  exact(handoff,['format','library_sha256','project_id','client','environment','packages','package_selection_only',...HANDOFF_FALSE,'handoff_sha256'],
    'standalone selected project handoff');
  pin(handoff.library_sha256,'sender library pin');opaque(handoff.project_id,'declared project label');
  need(CLIENTS.includes(handoff.client)&&handoff.environment==='isolated_shadow'&&handoff.package_selection_only===true,'Unsupported project handoff scope.');
  requireFalse(handoff,HANDOFF_FALSE);
  need(Array.isArray(handoff.packages)&&handoff.packages.length>=1&&handoff.packages.length<=MAX_PACKAGE_COUNT,'Invalid selected project package population.');
  for(const row of handoff.packages)validateHandoffRow(row);
  index(handoff.packages,r=>r.package_sha256,'selected package pin');index(handoff.packages,r=>r.skill_name,'selected native skill name');
  index(handoff.packages,r=>r.archive_filename,'selected archive filename');
  need(equal(handoff.packages,sorted(handoff.packages,r=>r.skill_name)),'Noncanonical selected project package order.');
  return handoff;
}
function bundleBody(handoff,handoffPin,materials){
  return {handoff:clone(handoff),handoff_sha256:handoffPin,materials:clone(materials),
    contains_private_reviewed_instructions:true,other_project_material_included:false,
    full_library_included:false,approval_transferred:false,installation_performed:false,...safety()};
}
async function buildProjectBundle(handoff,by){
  const materials=[];
  for(const row of handoff.packages){
    const entry=by.get(row.package_sha256);need(entry,'Exact selected package missing.');
    materials.push({package_sha256:row.package_sha256,material:clone(entry.material)});
  }
  const body=bundleBody(handoff,handoff.handoff_sha256,materials);docBudget(body);
  const bundle=await seal(BUNDLE,body,'bundle_sha256');docBudget(bundle);return bundle;
}
export async function makeProjectBundle(library,libraryPin,projectId,confirmed){
  need(confirmed===true,'Explicit purpose-limited PRIVATE project material handoff required.');
  const population=await L.inspectProjectHandoffPopulation(library,libraryPin,[projectId],true),
    handoff=population.projects[0].handoff;
  need(handoff,'Select exact reviewed package versions for the declared project first.');
  return buildProjectBundle(handoff,index(population.library.packages,p=>p.package_sha256,'verified package'));
}
function intakeRow(row,archiveBytes){
  integer(archiveBytes,1,Z.MAX_ARCHIVE_BYTES,'original archive bytes');
  return {skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
    inspection_sha256:row.inspection_sha256,archive_filename:row.archive_filename,
    archive_bytes:archiveBytes,exact_original_archive_verified:true};
}
async function intakeDocument(handoff,expected,handoffPin,rows){
  return seal(INTAKE,{bundle_sha256:expected,handoff_sha256:handoffPin,project_id:handoff.project_id,client:handoff.client,
    selected_package_count:rows.length,packages:rows,
    exact_selected_population_verified:true,sender_full_library_verified:false,project_identity_verified:false,
    actual_installed_version_verified:false,installation_performed:false,...safety()},'intake_sha256');
}
/* Build the exact minimized fleet inventory in one library-validation pass.
 * Each populated project still gets its own byte-identical bundle hash and
 * intake hash; private bundle text is discarded before the next project.
 * Archive facts are derived in the same exact verified snapshot, never
 * accepted from callers or a global cache.
 */
export async function makeProjectBundleInventory(library,libraryPin,projectIds,confirmed){
  need(confirmed===true,'Explicit selected project inventory required.');
  const population=await L.inspectProjectHandoffPopulation(library,libraryPin,projectIds,true),
    by=index(population.library.packages,p=>p.package_sha256,'verified package'),out=[];
  for(const project of population.projects){
    const {project_id,client,handoff}=project;
    if(!handoff){out.push({project_id,client,bundle_sha256:null,handoff_sha256:null,intake_sha256:null,packages:[]});continue;}
    const bundle=await buildProjectBundle(handoff,by),facts=population.archiveFacts,rows=[],packages=[];
    for(const row of handoff.packages){
      const f=facts.get(row.package_sha256);need(f,'Exact verified archive facts missing.');
      rows.push(intakeRow(row,f.archive_bytes));
      packages.push({skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
        inspection_sha256:row.inspection_sha256,assignment_review_sha256:row.assignment_review_sha256,version_label:row.version_label,
        desired_skill_sha256:f.desired_skill_sha256,desired_skill_bytes:f.desired_skill_bytes});
    }
    const intake=await intakeDocument(handoff,bundle.bundle_sha256,handoff.handoff_sha256,rows);
    out.push({project_id,client,bundle_sha256:bundle.bundle_sha256,handoff_sha256:handoff.handoff_sha256,
      intake_sha256:intake.intake_sha256,packages});
  }
  return out;
}
export async function inspectProjectBundle(bundle,expected,handoffPin){
  docBudget(bundle);bundle=clone(bundle);await verify(bundle,expected,BUNDLE,'bundle_sha256');
  exact(bundle,['format','handoff','handoff_sha256','materials','contains_private_reviewed_instructions',
    'other_project_material_included','full_library_included','approval_transferred','installation_performed',
    ...Object.keys(safety()),'bundle_sha256'],'purpose-limited project skill bundle');
  need(bundle.handoff_sha256===handoffPin&&bundle.contains_private_reviewed_instructions===true,'Original project handoff pin or privacy declaration differs.');
  requireFalse(bundle,['other_project_material_included','full_library_included','approval_transferred','installation_performed',...Object.keys(safety())]);
  const handoff=await inspectStandaloneHandoff(bundle.handoff,handoffPin);
  need(Array.isArray(bundle.materials)&&bundle.materials.length===handoff.packages.length,'Bundle material population differs from exact handoff.');
  const verified=[];
  for(let i=0;i<handoff.packages.length;i++){
    const row=handoff.packages[i],entry=bundle.materials[i];
    exact(entry,['package_sha256','material'],'original selected package material');
    need(entry.package_sha256===row.package_sha256,'Project bundle material substitution or reordering.');
    const restored=await Z.restoreArchive(entry.material,row.archive_file_sha256,row.package_sha256);
    need(restored.manifest.name===row.skill_name&&restored.inspection.inspection_sha256===row.inspection_sha256,
      'Exact selected archive inspection differs.');
    verified.push({row:clone(row),checked:restored});
  }
  const inspection=await intakeDocument(handoff,expected,handoffPin,verified.map(({row,checked})=>intakeRow(row,checked.bytes.length)));
  return {inspection,verified};
}
export async function exportBundlePackage(bundle,expected,handoffPin,packagePin,confirmed){
  need(confirmed===true,'Explicit selected private project archive export required.');
  pin(packagePin);
  const {verified}=await inspectProjectBundle(bundle,expected,handoffPin);
  const row=verified.find(v=>v.row.package_sha256===packagePin);
  need(row,'Exact package is outside the selected project handoff.');return row;
}
export async function verifyBundleIntake(receipt,expected,bundle,bundlePin,handoffPin){
  await verify(receipt,expected,INTAKE,'intake_sha256');
  const rebuilt=await inspectProjectBundle(bundle,bundlePin,handoffPin);
  need(equal(receipt,rebuilt.inspection),'Exact original project bundle intake differs.');return rebuilt;
}
function auditRows(checked,rows){
  need(Array.isArray(rows)&&rows.length===checked.verified.length,'Project audit must cover each exact selected skill.');
  const by=index(rows,r=>r.package_sha256,'selected audited skill');
  return checked.verified.map(({row,checked:material})=>{
    const a=by.get(row.package_sha256);need(a,'Missing selected audited skill.');
    exact(a,['skill_name','package_sha256','desired_skill_sha256','desired_skill_bytes','state','current_skill_sha256','current_skill_bytes'],
      'project file audit row');
    need(a.skill_name===row.skill_name&&AUDIT_STATES.includes(a.state),'Unexpected audited skill or state.');
    const member=material.manifest.files['claude/'+row.skill_name+'/SKILL.md'];
    need(a.desired_skill_sha256===member.sha256&&a.desired_skill_bytes===member.bytes,'Desired skill file pin differs.');
    if(a.state==='exact_desired_skill_bytes_present'||a.state==='different_skill_bytes'){
      pin(a.current_skill_sha256,'observed current skill file');integer(a.current_skill_bytes,1,8*1024*1024,'observed skill file bytes');
      if(a.state==='exact_desired_skill_bytes_present')need(a.current_skill_sha256===member.sha256&&a.current_skill_bytes===member.bytes,'Exact current skill assertion differs.');
      else need(a.current_skill_sha256!==member.sha256||a.current_skill_bytes!==member.bytes,'Different current skill assertion differs.');
    }else need(a.current_skill_sha256===null&&a.current_skill_bytes===null,'Unknown/unsafe current state must not assert observed bytes.');
    return a;
  });
}
export async function inspectDeclaredProjectAudit(audit,expected,bundle,bundlePin,handoffPin){
  const checked=await inspectProjectBundle(bundle,bundlePin,handoffPin);
  await verify(audit,expected,AUDIT,'audit_sha256');
  exact(audit,['format','bundle_sha256','handoff_sha256','intake_sha256','project_id','client','project_binding_sha256',
    'selected_package_count','rows','state_counts','project_files_read_only','unrelated_skill_inventory_inspected',
    'actual_installed_version_verified','project_identity_verified','client_discovery_verified','skill_invocation_verified',
    'installation_performed',...Object.keys(safety()),'audit_sha256'],'local declared project file audit');
  const info=checked.inspection;
  need(audit.bundle_sha256===bundlePin&&audit.handoff_sha256===handoffPin&&audit.intake_sha256===info.intake_sha256&&
    audit.project_id===info.project_id&&audit.client===info.client&&audit.selected_package_count===info.selected_package_count&&
    audit.project_files_read_only===true,'Original project file audit lineage differs.');
  if(audit.client==='claude_code')pin(audit.project_binding_sha256,'local declared project directory binding');
  else need(audit.project_binding_sha256===null,'Unsupported client audit cannot assert a filesystem binding.');
  requireFalse(audit,['unrelated_skill_inventory_inspected','actual_installed_version_verified','project_identity_verified',
    'client_discovery_verified','skill_invocation_verified','installation_performed',...Object.keys(safety())]);
  const rows=auditRows(checked,audit.rows);
  need(equal(rows,audit.rows),'Noncanonical project audit row order.');
  need(rows.every(r=>audit.client==='claude_code'?r.state!=='client_not_supported':r.state==='client_not_supported'),'Audit state incompatible with declared client.');
  const counts=Object.fromEntries(AUDIT_STATES.map(s=>[s,rows.filter(r=>r.state===s).length]));
  need(equal(counts,audit.state_counts),'Project audit state counts differ.');
  return {checked,audit};
}
export async function reconcileDeclaredProjectAudit(audit,expected,bundle,bundlePin,handoffPin,confirmed){
  need(confirmed===true,'Explicit local operator-declared audit reconciliation required.');
  const {checked}=await inspectDeclaredProjectAudit(audit,expected,bundle,bundlePin,handoffPin);
  return seal(AUDIT_REVIEW,{bundle_sha256:bundlePin,handoff_sha256:handoffPin,audit_sha256:expected,
    project_id:audit.project_id,client:audit.client,selected_package_count:checked.inspection.selected_package_count,
    exact_declared_current_match_count:audit.state_counts.exact_desired_skill_bytes_present,
    remaining_declared_attention_count:audit.selected_package_count-audit.state_counts.exact_desired_skill_bytes_present,
    state_counts:clone(audit.state_counts),rows:clone(audit.rows),
    operator_audit_declared:true,original_installed_files_independently_rechecked:false,
    actual_installed_version_verified:false,client_discovery_verified:false,skill_invocation_verified:false,
    deployment_verified:false,installation_performed:false,execution_authorized:false,
    external_sharing_authorized:false},'review_sha256');
}
