/* Private local library of exact reviewed native skill ZIPs.
 * A version relationship or assignment is a human declaration, never an
 * inferred policy, deployment, actual installation or permission decision.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as zip from './implementation_delivery_skill_zip.js';

export const LIBRARY='openworkgraph.native-skill-library.v1';
export const HANDOFF='openworkgraph.native-skill-collection-handoff.v1';
export const ASSIGNMENT='openworkgraph.native-skill-project-assignment.v1';
export const COMPARISON='openworkgraph.native-skill-version-comparison.v1';
export const MAX_PACKAGES=40,MAX_PROJECTS=50,MAX_ASSIGNMENTS=300;
const MAX_DOCUMENT_BYTES=12*1024*1024,MAX_DIFF_CELLS=250000,MAX_DIFF_LINES=2000;
const encoder=new TextEncoder();
const sorted=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
const clone=o=>JSON.parse(canonical(o));
const auth=()=>({deployment_verified:false,execution_authorized:false,external_sharing_authorized:false,
  actual_client_setup_verified:false,client_permissions_verified:false});
const authorityKeys=Object.keys(auth());
const NAME=/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/;
const FAMILY=/^[a-z][a-z0-9-]{0,62}$/;
const LABEL=/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/;
function validDocSize(value){need(encoder.encode(canonical(value)).byteLength<=MAX_DOCUMENT_BYTES,'Private library document exceeds its bounded local inventory.');}
function safeText(value,max,label,empty=false){
  need(typeof value==='string'&&(empty||value.trim())&&encoder.encode(value).length<=max&&
    !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value),'Invalid '+label+'.');
  need(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(encoder.encode(value))===value,'Invalid Unicode '+label+'.');
  return value;
}
function family(value){
  need(typeof value==='string'&&FAMILY.test(value)&&!value.includes('--'),'Use an opaque skill family label.');return value;
}
function name(value){
  need(typeof value==='string'&&NAME.test(value)&&!value.includes('--'),'Invalid existing skill name.');return value;
}
function id(value,label){
  need(typeof value==='string'&&LABEL.test(value),'Use an opaque '+label+'.');return value;
}
function metadata(meta){
  exact(meta,['family_id','version_label','owner_id','review_note'],'local skill library metadata');
  family(meta.family_id);id(meta.version_label,'declared version label');id(meta.owner_id,'opaque owner label');
  safeText(meta.review_note,2000,'review note',true);return clone(meta);
}
function getPackage(library,packagePin){
  pin(packagePin,'exact package pin');
  const found=library.packages.find(r=>r.package_sha256===packagePin);
  need(found,'Unknown exact package version.');return found;
}
function getProject(library,projectId){
  id(projectId,'project label');const p=library.projects.find(r=>r.project_id===projectId);
  need(p,'Unknown declared isolated project.');return p;
}
function requireFalse(doc,keys=authorityKeys){
  need(keys.every(k=>doc[k]===false),'Unexpected library authority assertion.');
}
export async function makeEntry(raw,archivePin,packagePin,meta,confirmed){
  need(confirmed===true,'Explicit local reviewed package retention required.');
  const checked=await zip.inspectArchive(raw,archivePin,packagePin),m=checked.manifest;
  const entry={package_sha256:packagePin,archive_file_sha256:archivePin,inspection_sha256:checked.inspection.inspection_sha256,
    skill_name:m.name,metadata:metadata(meta),material:{manifest:clone(m),rendered_files:clone(checked.rendered_files)},
    source_authenticity_verified:false,semantic_correctness_verified:false,...auth()};
  validDocSize(entry);return entry;
}
export async function inspectEntry(entry){
  exact(entry,['package_sha256','archive_file_sha256','inspection_sha256','skill_name','metadata','material',
    'source_authenticity_verified','semantic_correctness_verified',...authorityKeys],'private package library entry');
  requireFalse(entry,[...authorityKeys,'source_authenticity_verified','semantic_correctness_verified']);
  metadata(entry.metadata);name(entry.skill_name);pin(entry.inspection_sha256);
  const restored=await zip.restoreArchive(entry.material,entry.archive_file_sha256,entry.package_sha256);
  need(restored.manifest.name===entry.skill_name&&restored.inspection.inspection_sha256===entry.inspection_sha256,
    'Private library entry differs from original archive inspection.');
  return restored;
}
function normalizeProjects(projects){
  need(Array.isArray(projects)&&projects.length<=MAX_PROJECTS,'Declared project inventory exceeds budget.');
  const out=projects.map(p=>{
    exact(p,['project_id','owner_id','client','environment','scope_note'],'declared isolated project');
    id(p.project_id,'opaque project label');id(p.owner_id,'opaque owner label');
    need(['claude_code','chatgpt','claude_chat','other_manual'].includes(p.client),'Unsupported declared project client.');
    need(p.environment==='isolated_shadow','Only isolated shadow project assignments are supported.');
    safeText(p.scope_note,1000,'project scope note',true);return clone(p);
  });
  index(out,p=>p.project_id,'declared project');return sorted(out,p=>p.project_id);
}
function packageInventory(packages){
  need(Array.isArray(packages)&&packages.length<=MAX_PACKAGES,'Reviewed library package inventory exceeds budget.');
  const by=index(packages,p=>p.package_sha256,'exact package pin'),labels=new Set(),families=new Map();
  for(const entry of packages){
    const meta=metadata(entry.metadata);name(entry.skill_name);
    pin(entry.package_sha256,'exact package pin');
    const key=meta.family_id+'|'+meta.version_label;
    need(!labels.has(key),'Duplicate declared version label in one skill family.');
    labels.add(key);
    if(families.has(meta.family_id))need(families.get(meta.family_id)===entry.skill_name,'Skill family mixes incompatible native skill names.');
    else families.set(meta.family_id,entry.skill_name);
  }
  return by;
}
function normalizeEdges(edges,packages){
  need(Array.isArray(edges)&&edges.length<=MAX_PACKAGES*2,'Version relationship inventory exceeds budget.');
  const by=packageInventory(packages),pairs=new Set(),adj=new Map(packages.map(p=>[p.package_sha256,[]]));
  const rows=edges.map(e=>{
    exact(e,['previous_package_sha256','following_package_sha256','reviewer_id','review_record_sha256'],'declared skill version relationship');
    pin(e.previous_package_sha256);pin(e.following_package_sha256);pin(e.review_record_sha256);
    id(e.reviewer_id,'opaque version reviewer');
    const a=by.get(e.previous_package_sha256),b=by.get(e.following_package_sha256);
    need(a&&b&&a.package_sha256!==b.package_sha256&&a.metadata.family_id===b.metadata.family_id&&a.skill_name===b.skill_name,
      'Version relationship must connect two retained distinct versions of the same skill family.');
    const key=a.package_sha256+'|'+b.package_sha256;
    need(!pairs.has(key),'Duplicate declared version relationship.');pairs.add(key);
    adj.get(a.package_sha256).push(b.package_sha256);return clone(e);
  });
  const active=new Set(),done=new Set();
  function visit(key){
    need(!active.has(key),'Declared version relationships contain a cycle.');
    if(done.has(key))return;
    active.add(key);for(const n of adj.get(key))visit(n);active.delete(key);done.add(key);
  }
  for(const key of adj.keys())visit(key);
  return sorted(rows,e=>e.previous_package_sha256+'|'+e.following_package_sha256);
}
function normalizeAssignments(assignments,packages,projects){
  need(Array.isArray(assignments)&&assignments.length<=MAX_ASSIGNMENTS,'Declared project assignment inventory exceeds budget.');
  const by=packageInventory(packages),projectBy=index(projects,p=>p.project_id,'declared project'),names=new Set();
  const out=assignments.map(a=>{
    exact(a,['project_id','package_sha256','assigned_by','assignment_review_sha256','purpose'],'declared exact project skill selection');
    id(a.project_id,'opaque project label');id(a.assigned_by,'opaque assigning reviewer');pin(a.package_sha256);pin(a.assignment_review_sha256);
    need(a.purpose==='isolated_shadow','Assignment is not an isolated shadow selection.');
    const p=projectBy.get(a.project_id),entry=by.get(a.package_sha256);
    need(p&&entry,'Unknown declared project or exact package version.');
    const key=a.project_id+'|'+entry.skill_name;
    need(!names.has(key),'Two package versions or families select the same native skill name in one project.');
    names.add(key);return clone(a);
  });
  return sorted(out,a=>a.project_id+'|'+a.package_sha256);
}
async function normalize(inputs,archiveFacts=null){
  exact(inputs,['packages','version_edges','projects','assignments'],'native skill library contents');
  validDocSize(inputs);packageInventory(inputs.packages);
  // Sequential checks avoid multiplying peak memory for large archives.
  for(const entry of inputs.packages){
    const checked=await inspectEntry(entry);
    if(archiveFacts){
      const member=checked.manifest.files['claude/'+entry.skill_name+'/SKILL.md'];
      archiveFacts.set(entry.package_sha256,{archive_bytes:checked.bytes.length,
        desired_skill_sha256:member.sha256,desired_skill_bytes:member.bytes});
    }
  }
  const packages=sorted(inputs.packages,p=>p.package_sha256).map(clone),projects=normalizeProjects(inputs.projects);
  const version_edges=normalizeEdges(inputs.version_edges,packages),assignments=normalizeAssignments(inputs.assignments,packages,projects);
  return {packages,version_edges,projects,assignments};
}
async function buildLibrary(inputs,archiveFacts=null){
  const body=await normalize(inputs,archiveFacts);
  const result=await seal(LIBRARY,{...body,contains_private_reviewed_instructions:true,
    version_relationships_are_declared:true,assignments_are_declared:true,approval_restored:false,
    source_authenticity_verified:false,semantic_correctness_verified:false,...auth()},'library_sha256');
  validDocSize(result);return result;
}
export async function makeLibrary(inputs,confirmed){
  need(confirmed===true,'Explicit private library retention required.');
  validDocSize(inputs);return buildLibrary(clone(inputs));
}
export async function emptyLibrary(){return makeLibrary({packages:[],version_edges:[],projects:[],assignments:[]},true);}
async function inspectSnapshot(library,expected,archiveFacts=null){
  validDocSize(library);
  // Snapshot before the first asynchronous digest: a caller cannot change
  // the retained object during archive verification and substitute a new pin.
  const snapshot=clone(library);
  await verify(snapshot,expected,LIBRARY,'library_sha256');
  const rebuilt=await buildLibrary(contents(snapshot),archiveFacts);
  need(rebuilt.library_sha256===expected&&equal(rebuilt,snapshot),'Private library differs from exact retained archive and declared selections.');
  return rebuilt;
}
export async function inspectLibrary(library,expected){
  return inspectSnapshot(library,expected);
}
function contents(library){
  return clone({packages:library.packages,version_edges:library.version_edges,projects:library.projects,assignments:library.assignments});
}
async function modify(library,expected,confirmed,change){
  need(confirmed===true,'Explicit private library modification required.');
  const verified=await inspectLibrary(library,expected);
  const next=contents(verified);await change(next);
  return makeLibrary(next,true);
}
export async function addPackage(library,expected,raw,archivePin,packagePin,meta,confirmed){
  return modify(library,expected,confirmed,async next=>{
    need(!next.packages.some(p=>p.package_sha256===packagePin),'Exact package version already retained.');
    next.packages.push(await makeEntry(raw,archivePin,packagePin,meta,true));
  });
}
export async function editMetadata(library,expected,packagePin,meta,confirmed){
  return modify(library,expected,confirmed,next=>{
    const row=getPackage(next,packagePin),previous=row.metadata;
    const updated=metadata(meta);
    const attached=next.version_edges.some(e=>[e.previous_package_sha256,e.following_package_sha256].includes(packagePin));
    need(!attached||updated.family_id===previous.family_id,'Remove declared version relationships before changing family.');
    row.metadata=updated;
  });
}
export async function removePackage(library,expected,packagePin,confirmed){
  return modify(library,expected,confirmed,next=>{
    getPackage(next,packagePin);
    need(!next.version_edges.some(e=>[e.previous_package_sha256,e.following_package_sha256].includes(packagePin))&&
      !next.assignments.some(a=>a.package_sha256===packagePin),
      'Remove explicit version relationships and project selections before removing the package.');
    next.packages=next.packages.filter(p=>p.package_sha256!==packagePin);
  });
}
export async function addVersionEdge(library,expected,edge,confirmed){
  return modify(library,expected,confirmed,next=>{next.version_edges.push(clone(edge));});
}
export async function removeVersionEdge(library,expected,previous,following,confirmed){
  return modify(library,expected,confirmed,next=>{
    pin(previous);pin(following);const count=next.version_edges.length;
    next.version_edges=next.version_edges.filter(e=>e.previous_package_sha256!==previous||e.following_package_sha256!==following);
    need(next.version_edges.length!==count,'Unknown declared version relationship.');
  });
}
export async function saveProject(library,expected,project,confirmed){
  return modify(library,expected,confirmed,next=>{
    const current=next.projects.find(p=>p.project_id===project.project_id);
    need(!current||current.client===project.client||!next.assignments.some(a=>a.project_id===project.project_id),
      'Clear project skill selections before changing the declared client.');
    next.projects=next.projects.filter(p=>p.project_id!==project.project_id);next.projects.push(clone(project));
  });
}
export async function removeProject(library,expected,projectId,confirmed){
  return modify(library,expected,confirmed,next=>{
    getProject(next,projectId);need(!next.assignments.some(a=>a.project_id===projectId),'Clear explicit skill selections before removing the project.');
    next.projects=next.projects.filter(p=>p.project_id!==projectId);
  });
}
export async function selectPackage(library,expected,assignment,replacePin,confirmed){
  return modify(library,expected,confirmed,next=>{
    getProject(next,assignment.project_id);const row=getPackage(next,assignment.package_sha256);
    const previous=next.assignments.find(a=>a.project_id===assignment.project_id&&getPackage(next,a.package_sha256).skill_name===row.skill_name);
    if(previous){
      need(replacePin===previous.package_sha256&&previous.package_sha256!==assignment.package_sha256,
        'Explicitly identify the previous exact version before replacing a project selection.');
      next.assignments=next.assignments.filter(a=>a!==previous);
    }else need(replacePin===null,'No existing project skill selection matches the replacement pin.');
    next.assignments.push(clone(assignment));
  });
}
export async function unselectPackage(library,expected,projectId,packagePin,confirmed){
  return modify(library,expected,confirmed,next=>{
    getProject(next,projectId);getPackage(next,packagePin);
    const count=next.assignments.length;
    next.assignments=next.assignments.filter(a=>a.project_id!==projectId||a.package_sha256!==packagePin);
    need(next.assignments.length!==count,'Unknown exact project skill selection.');
  });
}
export async function exportPackage(library,expected,packagePin,confirmed){
  need(confirmed===true,'Explicit export of selected private package required.');
  const verified=await inspectLibrary(library,expected);return inspectEntry(getPackage(verified,packagePin));
}
function lines(raw){
  // Keep the terminating newline on each line. Removing a final newline is
  // a real byte-level change, not a normalization.
  return raw.match(/[^\n]*\n|[^\n]+$/g)||[];
}
function boundedDiff(a,b){
  const before=lines(a),after=lines(b),n=before.length,m=after.length;
  const base={previous_lines:n,following_lines:m,previous_bytes:encoder.encode(a).length,following_bytes:encoder.encode(b).length};
  if(a===b)return {...base,available:true,added_lines:0,removed_lines:0,changes:[]};
  // Common prefix/suffix reduces a large typical revision to a small
  // changed interior. If the remaining problem is too large, refuse
  // exact edit counts rather than reporting a guessed similarity score.
  let start=0,endA=n,endB=m;
  while(start<endA&&start<endB&&before[start]===after[start])start++;
  while(endA>start&&endB>start&&before[endA-1]===after[endB-1]){endA--;endB--;}
  const x=endA-start,y=endB-start;
  if(x+y>MAX_DIFF_LINES||(x+1)*(y+1)>MAX_DIFF_CELLS)return {...base,available:false,added_lines:null,removed_lines:null,changes:[]};
  const stride=y+1,dp=new Uint16Array((x+1)*stride);
  for(let i=x-1;i>=0;i--)for(let j=y-1;j>=0;j--)
    dp[i*stride+j]=before[start+i]===after[start+j]?dp[(i+1)*stride+j+1]+1:Math.max(dp[(i+1)*stride+j],dp[i*stride+j+1]);
  const changes=[];let i=0,j=0,added=0,removed=0;
  while(i<x||j<y){
    if(i<x&&j<y&&before[start+i]===after[start+j]){i++;j++;continue;}
    const oldStart=start+i,newStart=start+j,oldLines=[],newLines=[];
    while(i<x||j<y){
      if(i<x&&j<y&&before[start+i]===after[start+j])break;
      if(j===y||i<x&&dp[(i+1)*stride+j]>=dp[i*stride+j+1]){oldLines.push(before[start+i++]);removed++;}
      else {newLines.push(after[start+j++]);added++;}
    }
    changes.push({previous_start_line:oldStart+1,following_start_line:newStart+1,previous:oldLines,following:newLines});
  }
  return {...base,available:true,added_lines:added,removed_lines:removed,changes};
}
export function lineComparison(previous,following){
  safeText(previous,zip.MAX_MEMBERS_BYTES,'previous skill text');safeText(following,zip.MAX_MEMBERS_BYTES,'following skill text');
  return boundedDiff(previous,following);
}
function summary(diff){
  const {changes,...rest}=diff;return {...rest,hunk_count:changes.length};
}
export async function compareVersions(library,expected,previousPin,followingPin){
  library=await inspectLibrary(library,expected);
  const a=getPackage(library,previousPin),b=getPackage(library,followingPin);
  need(a.package_sha256!==b.package_sha256&&a.metadata.family_id===b.metadata.family_id&&a.skill_name===b.skill_name,
    'Compare two distinct versions in the same declared family.');
  const ma=a.material.manifest,mb=b.material.manifest,skill='claude/'+a.skill_name+'/SKILL.md',manual='CHATGPT_INSTRUCTIONS.md';
  const fields=['packet_sha256','proposal_sha256','structural_review_sha256','draft_sha256','review_note_sha256','selected_option_index','selected_environment'];
  const changes=fields.filter(k=>ma[k]!==mb[k]).map(k=>({field:k,previous:ma[k],following:mb[k]}));
  const manualDiff=lineComparison(a.material.rendered_files[manual],b.material.rendered_files[manual]);
  const skillDiff=lineComparison(a.material.rendered_files[skill],b.material.rendered_files[skill]);
  const edge=library.version_edges.find(e=>e.previous_package_sha256===previousPin&&e.following_package_sha256===followingPin)||null;
  const report=await seal(COMPARISON,{library_sha256:expected,family_id:a.metadata.family_id,skill_name:a.skill_name,
    previous_package_sha256:previousPin,following_package_sha256:followingPin,previous_archive_sha256:a.archive_file_sha256,
    following_archive_sha256:b.archive_file_sha256,changed_manifest_fields:changes,manual:summary(manualDiff),claude:summary(skillDiff),
    manual_diff_sha256:await digest(manualDiff),claude_diff_sha256:await digest(skillDiff),declared_relationship:edge,
    same_manual_bytes:ma.files[manual].sha256===mb.files[manual].sha256,
    same_claude_bytes:ma.files[skill].sha256===mb.files[skill].sha256,
    semantic_change_verified:false,policy_preservation_verified:false,improvement_verified:false,...auth()},'comparison_sha256');
  return {report,manualDiff,skillDiff};
}
export async function verifyComparison(report,expected,library,libraryPin){
  await verify(report,expected,COMPARISON,'comparison_sha256');
  const rebuilt=await compareVersions(library,libraryPin,report.previous_package_sha256,report.following_package_sha256);
  need(equal(report,rebuilt.report),'Exact version comparison differs.');return rebuilt;
}
export async function libraryOverview(library,expected){
  library=await inspectLibrary(library,expected);
  const groups=new Map();
  for(const p of library.packages){
    if(!groups.has(p.metadata.family_id))groups.set(p.metadata.family_id,[]);
    const rows=groups.get(p.metadata.family_id);
    const incoming=library.version_edges.filter(e=>e.following_package_sha256===p.package_sha256);
    const outgoing=library.version_edges.filter(e=>e.previous_package_sha256===p.package_sha256);
    rows.push({package_sha256:p.package_sha256,skill_name:p.skill_name,version_label:p.metadata.version_label,owner_id:p.metadata.owner_id,
      selected_environment:p.material.manifest.selected_environment,archive_file_sha256:p.archive_file_sha256,
      predecessor_count:incoming.length,successor_count:outgoing.length,
      declared_project_count:library.assignments.filter(a=>a.package_sha256===p.package_sha256).length});
  }
  const families=sorted([...groups.entries()].map(([family_id,rows])=>({family_id,versions:sorted(rows,r=>r.version_label),
    declared_heads:rows.filter(r=>r.successor_count===0).map(r=>r.package_sha256).sort()})),r=>r.family_id);
  const projects=library.projects.map(p=>({project_id:p.project_id,client:p.client,owner_id:p.owner_id,
    selections:library.assignments.filter(a=>a.project_id===p.project_id).map(a=>{
      const row=getPackage(library,a.package_sha256);
      const outgoing=library.version_edges.filter(e=>e.previous_package_sha256===a.package_sha256);
      return {skill_name:row.skill_name,package_sha256:a.package_sha256,family_id:row.metadata.family_id,
        version_label:row.metadata.version_label,declared_successors:outgoing.map(e=>e.following_package_sha256).sort(),
        actual_installed_version:'unknown'};
    })}));
  return {library_sha256:expected,package_count:library.packages.length,project_count:projects.length,
    assignment_count:library.assignments.length,families,projects,actual_installation_inventory_verified:false,...auth()};
}
async function buildProjectHandoff(library,expected,projectId){
  const project=getProject(library,projectId);
  const assignments=library.assignments.filter(a=>a.project_id===projectId);
  need(assignments.length>0,'Select exact reviewed package versions for the declared project first.');
  const packages=sorted(assignments.map(a=>{
    const p=getPackage(library,a.package_sha256);
    return {package_sha256:p.package_sha256,archive_file_sha256:p.archive_file_sha256,inspection_sha256:p.inspection_sha256,
      skill_name:p.skill_name,version_label:p.metadata.version_label,assignment_review_sha256:a.assignment_review_sha256,
      archive_filename:'owg-'+p.skill_name+'-'+p.package_sha256.slice(0,16)+'.zip'};
  }),p=>p.skill_name);
  const handoff=await seal(HANDOFF,{library_sha256:expected,project_id:project.project_id,client:project.client,
    environment:'isolated_shadow',packages,original_private_package_bytes_included:false,
    project_identity_verified:false,actual_installed_version_verified:false,
    package_selection_only:true,...auth()},'handoff_sha256');
  return handoff;
}
/* Internal browser-workspace interface: verify the exact immutable library
 * once and derive bounded selected project handoffs and minimal archive
 * facts. Do not serialize the returned private library into a report.
 * No global cache survives a call or bypasses exact archive validation.
 */
export async function inspectProjectHandoffPopulation(library,expected,projectIds,confirmed){
  need(confirmed===true,'Explicit selected isolated project population required.');
  need(Array.isArray(projectIds)&&projectIds.length>0&&projectIds.length<=MAX_PROJECTS,'Select a bounded nonempty project population.');
  const ids=projectIds.slice();for(const id of ids)ident(id,'declared project');
  need(new Set(ids).size===ids.length,'Duplicate declared project.');
  const archiveFacts=new Map(),verified=await inspectSnapshot(library,expected,archiveFacts);
  const projects=[];
  for(const id of ids.sort()){
    const project=getProject(verified,id),hasSelections=verified.assignments.some(a=>a.project_id===id);
    projects.push({project_id:id,client:project.client,handoff:hasSelections?await buildProjectHandoff(verified,expected,id):null});
  }
  return {library:verified,archiveFacts,projects};
}
export async function makeProjectHandoff(library,expected,projectId,confirmed){
  need(confirmed===true,'Explicit selected isolated project handoff required.');
  const population=await inspectProjectHandoffPopulation(library,expected,[projectId],true);
  const handoff=population.projects[0].handoff;
  need(handoff,'Select exact reviewed package versions for the declared project first.');return handoff;
}
export async function verifyHandoff(handoff,expected,library,libraryPin){
  await verify(handoff,expected,HANDOFF,'handoff_sha256');
  const rebuilt=await makeProjectHandoff(library,libraryPin,handoff.project_id,true);
  need(equal(rebuilt,handoff),'Exact selected project handoff differs.');return rebuilt;
}
