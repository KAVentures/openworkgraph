/* Bounded case-file allowlist runs before transfer; backend validates independently. */
(()=>{'use strict';
const fields=(o,keys)=>{if(!o||typeof o!=='object'||Array.isArray(o)||Object.keys(o).some(k=>!keys.includes(k)))throw new Error('Unexpected case fields cannot be uploaded.');};
function validate(value){
 const keys=['format','generated_at','source_content_sha256','analysis_spec_sha256','fingerprint_algorithm','cases','original_labels_included','absolute_times_included','source_independently_verified','execution_authorized'];fields(value,keys);
 if(value.format!=='openworkgraph.analysis-case-dataset.v1'||value.fingerprint_algorithm!=='openworkgraph.discovery-source.v1'||!['source_content_sha256','analysis_spec_sha256'].every(k=>typeof value[k]==='string'&&/^[a-f0-9]{64}$/.test(value[k]))||typeof value.generated_at!=='string'||!/(Z|[+-]\d\d:\d\d)$/.test(value.generated_at)||!Number.isFinite(Date.parse(value.generated_at)))throw new Error('Choose a valid OWG case dataset.');
 for(const key of keys.slice(6))if(value[key]!==false)throw new Error('Case data must omit original labels and absolute times.');
 if(!Array.isArray(value.cases)||!value.cases.length||value.cases.length>500)throw new Error('Choose 1–500 complete cases.');
 const seen=new Set();let events=0;
 const cases=value.cases.map((c,i)=>{fields(c,['code','events']);if(c.code!=='C'+(i+1)||!Array.isArray(c.events)||!c.events.length)throw new Error('Case codes or events are invalid.');let previous=0;
  return {code:c.code,events:c.events.map((e,j)=>{fields(e,['activity','elapsed_microseconds']);if(typeof e.activity!=='string'||!/^A[1-9][0-9]{0,2}$/.test(e.activity)||!Number.isSafeInteger(e.elapsed_microseconds)||e.elapsed_microseconds<previous||e.elapsed_microseconds>3155760000000000||(j===0&&e.elapsed_microseconds!==0))throw new Error('Case elapsed times or activities are invalid.');
   if(!seen.has(e.activity)){if(e.activity!=='A'+(seen.size+1)||seen.size>=100)throw new Error('Activity codes must follow first occurrence, at most 100.');seen.add(e.activity);}previous=e.elapsed_microseconds;if(++events>5000)throw new Error('Case dataset exceeds 5000 events.');return {activity:e.activity,elapsed_microseconds:e.elapsed_microseconds};})};
 });
 const packet={format:value.format,generated_at:value.generated_at,source_content_sha256:value.source_content_sha256,analysis_spec_sha256:value.analysis_spec_sha256,fingerprint_algorithm:value.fingerprint_algorithm,cases,original_labels_included:false,absolute_times_included:false,source_independently_verified:false,execution_authorized:false};
 if(new TextEncoder().encode(JSON.stringify(packet)).length>512*1024)throw new Error('Case dataset exceeds 512 KiB.');return packet;
}
window.owgAnalysisCases={validate,create};
function create({root,api,post,queryAuthoringEnabled=true}){
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;},button=(name,fn)=>{const b=el('button',name);b.onclick=()=>run(fn);return b;};
 let generation=0,parent=null,info=null,access=null,packet=null,manage=false,activity='',variant='',next=null,fileVersion=0,queryVersion=0;
 const title=el('h2','Separately shared case data'),note=el('p'),status=el('p');status.setAttribute('role','status');
 note.textContent='Coded cases and elapsed times can still identify work. Codes apply only within this dataset. Absolute dates, original labels, resources and attributes are excluded. Time gaps are not employee effort. Case permissions are separate from aggregate-analysis access.';
 const upload=el('div'),file=el('input');file.type='file';file.accept='application/json,.json';file.id='caseFile';file.setAttribute('aria-label','Reviewed case dataset file');
 const preview=el('div'),confirm=el('input');confirm.type='checkbox';confirm.id='caseConfirm';const consent=el('label','I reviewed this case-level disclosure and am authorized to share it');consent.prepend(confirm);
 const attach=button('Attach case dataset',async()=>{if(!packet||!confirm.checked)return;const version=fileVersion;
  await post(base(),{revision:parent.viewing_revision,parent_content_sha256:parent.content_sha256,expected_parent_access_revision:parent.access_revision,dataset:packet,user_confirmed:true,case_sharing_confirmed:true});if(version!==fileVersion)return;clearFile();await refresh();});attach.id='attachCaseData';attach.disabled=true;
 upload.append(el('p','Prepare a paired aggregate and case dataset in the local analysis builder. Publish that aggregate first, then attach its reviewed case file here. A case attachment is immutable; deletion leaves a metadata tombstone and cannot replace the same revision.'),file,preview,consent,attach);
 const controls=el('div'),activityInput=el('select');activityInput.id='caseActivity';activityInput.setAttribute('aria-label','Case activity filter');
 const reset=button('Clear case filters',async()=>{activity='';variant='';await refresh();});reset.id='clearCaseFilters';
 const summary=el('p'),variants=el('div'),transitions=el('div'),list=el('div'),timeline=el('div'),more=button('More cases',()=>query(next));more.id='moreCases';
 const download=button('Download case dataset',async()=>{const version=generation;const d=await api(base()+'/export?revision='+parent.viewing_revision);if(version!==generation)return;const url=URL.createObjectURL(new Blob([JSON.stringify(d)],{type:'application/json'}));const a=el('a');a.href=url;a.download='owg-shared-case-data.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});download.id='exportCaseData';
 controls.append(activityInput,reset,download);
 const accessBox=el('div'),members=el('div'),grantConfirm=el('input');grantConfirm.type='checkbox';grantConfirm.id='caseAccessConfirm';
 const grantLabel=el('label','I confirm this exact revision’s complete case-viewer list');grantLabel.prepend(grantConfirm);
 const add=button('Add case viewer',()=>{if(members.children.length<50)member();grantConfirm.checked=false;sync();});add.id='addCaseViewer';
 const save=button('Save case access',async()=>{if(!access||!grantConfirm.checked)return;const version=generation;const m=[...members.querySelectorAll('input')].map(n=>n.value.trim()).filter(Boolean).map(actor_id=>({actor_id,role:'viewer'}));await post(base()+'/access',{revision:parent.viewing_revision,content_sha256:info.content_sha256,expected_access_revision:access.access_revision,expected_parent_access_revision:access.parent_access_revision,members:m,user_confirmed:true});if(version!==generation)return;await refresh();status.textContent='Case access updated for this revision.';});save.id='saveCaseAccess';
 const deleteConfirm=el('input');deleteConfirm.type='checkbox';deleteConfirm.id='caseDeleteConfirm';const dl=el('label','Delete this case dataset and its grants; keep the aggregate');dl.prepend(deleteConfirm);
 const remove=button('Delete case dataset',async()=>{if(!deleteConfirm.checked||!access)return;const version=generation;await post(base()+'/delete',{revision:parent.viewing_revision,content_sha256:info.content_sha256,expected_access_revision:access.access_revision,expected_parent_access_revision:access.parent_access_revision,user_confirmed:true});if(version!==generation)return;await refresh();status.textContent='Case data and grants deleted; this revision cannot be reattached.';});remove.id='deleteCaseData';
 accessBox.append(el('h3','Case viewers'),el('p','Each viewer needs the case-read company scope and existing aggregate membership. Readers can inspect saved analyses/checks and their retained history for this dataset. Every parent access-list or retention change invalidates all case grants. Reconfirm each revision’s complete list afterward. Aggregate administrators do not receive case access automatically.'),members,add,grantLabel,save,dl,remove);
 const queriesRoot=el('div');queriesRoot.id='sharedCaseQueries';
 const queries=window.owgSharedCaseQueries.create({root:queriesRoot,api,post,onDenied:clear,authoringEnabled:queryAuthoringEnabled});
 root.append(title,note,status,upload,controls,summary,variants,transitions,list,more,timeline,queriesRoot,accessBox);root.hidden=true;
 function base(){return '/v1/human/analyses/'+parent.view_id+'/case-data';}
 function sync(){attach.disabled=!packet||!confirm.checked;save.disabled=!grantConfirm.checked;remove.disabled=!deleteConfirm.checked;}
 function clearFile(){fileVersion++;packet=null;file.value='';preview.replaceChildren();confirm.checked=false;sync();}
 function clear(){queries.clear();generation++;queryVersion++;parent=null;info=null;access=null;manage=false;activity='';variant='';next=null;clearFile();for(const n of [summary,variants,transitions,list,timeline,members,status])n.replaceChildren();activityInput.replaceChildren();grantConfirm.checked=false;deleteConfirm.checked=false;more.hidden=true;root.hidden=true;sync();}
 async function run(fn){const version=generation;try{await fn();}catch(e){if(version===generation){if([401,403,404].includes(e.status)){clear();status.textContent=e.message;return;}list.replaceChildren();timeline.replaceChildren();summary.textContent='';variants.replaceChildren();transitions.replaceChildren();status.textContent=e.message;}}}
 function member(actor='',active=true){const row=el('div');row.className='member';const input=el('input');input.type='text';input.maxLength=1024;input.setAttribute('aria-label','Case viewer actor ID');input.value=actor;input.oninput=()=>{grantConfirm.checked=false;sync();};row.append(input,...(active?[]:[el('span','Inactive since parent access changed')]),button('Remove case viewer',()=>{row.remove();grantConfirm.checked=false;sync();}));members.append(row);}
 async function open(value,scopes,actor){clear();if(!scopes.includes('org:analysis:cases:read'))return;parent=value;manage=actor===value.owner_actor_id&&scopes.includes('org:analysis:cases:write')&&scopes.includes('org:analysis:write');root.hidden=false;await run(refresh);}
 async function refresh(){queries.clear();const version=generation;timeline.replaceChildren();members.replaceChildren();access=null;grantConfirm.checked=false;deleteConfirm.checked=false;upload.hidden=!manage||parent.viewing_revision!==parent.revision;accessBox.hidden=true;controls.hidden=true;more.hidden=true;
  try{await query();if(version!==generation)return;upload.hidden=true;controls.hidden=false;accessBox.hidden=!manage;if(manage){const result=await api(base()+'/access?revision='+parent.viewing_revision);if(version!==generation)return;access=result;for(const m of result.members)member(m.actor_id,m.active);}await queries.open(parent);}catch(e){if(version!==generation)return;info=null;summary.textContent='';variants.replaceChildren();transitions.replaceChildren();list.replaceChildren();status.textContent=e.message;}sync();
 }
 async function query(after=0){if(!after)timeline.replaceChildren();const version=generation,q=++queryVersion;const r=await api(base()+'?'+new URLSearchParams({revision:parent.viewing_revision,activity,variant,after:String(after||0),limit:'50'}));if(version!==generation||q!==queryVersion)return;info=r;status.textContent='Case data loaded; source freshness unknown.';
  summary.textContent=r.matching_cases+' matching of '+r.dataset_cases+' disclosed cases; '+r.matching_events+' events; '+r.rework_cases+' cases repeat an activity; median elapsed seconds '+(r.median_duration_seconds??'—')+'.';
  activityInput.replaceChildren(el('option','All disclosed activities'));activityInput.firstChild.value='';for(const a of r.activities){const o=el('option',a.activity);o.value=a.activity;activityInput.append(o);}activityInput.value=activity;
  variants.replaceChildren(el('h3','Observed coded variants'));for(const v of r.variants){const b=button(v.path.join(' → ')+' · '+v.cases+' cases',async()=>{variant=v.variant;await query();});variants.append(b);}if(r.variants_truncated)variants.append(el('p','Showing the top 20 of '+r.variant_count+' variants.'));
  transitions.replaceChildren(el('h3','Observed transitions'));const t=el('p');t.textContent=r.transitions.map(e=>e.from+' → '+e.to+': '+e.count).join('; ');transitions.append(t);if(r.transitions_truncated)transitions.append(el('p','Showing the top 100 of '+r.transition_types+' transition types.'));
  if(!after)list.replaceChildren();for(const c of r.cases){const b=button(c.code+' · '+c.events+' events · '+c.duration_seconds+' elapsed seconds',async()=>{const g=generation,attempt=++queryVersion;const d=await api(base()+'/cases/'+c.code+'?revision='+parent.viewing_revision);if(g!==generation||attempt!==queryVersion)return;timeline.replaceChildren(el('h3','Case '+d.case.code));const ol=el('ol');for(const e of d.case.events)ol.append(el('li',e.activity+' · '+e.elapsed_microseconds/1000000+' seconds since case start'));timeline.append(ol);});list.append(b);}next=r.next_after;more.hidden=!next;
 }
 file.onchange=()=>run(async()=>{const chosen=file.files[0];clearFile();if(!chosen)return;if(chosen.size>512*1024)throw new Error('Case file exceeds 512 KiB.');const version=fileVersion,raw=await chosen.text();if(version!==fileVersion)return;const value=validate(JSON.parse(raw));if(value.source_content_sha256!==parent.snapshot.source_content_sha256||value.analysis_spec_sha256!==parent.snapshot.analysis_spec_sha256||value.cases.length!==parent.snapshot.matching_cases)throw new Error('Choose the paired case file for this exact analysis.');packet=value;preview.textContent=value.cases.length+' complete coded cases; '+value.cases.reduce((n,c)=>n+c.events.length,0)+' events; labels and absolute dates omitted. Review the local case timeline before attaching.';sync();});
 function stagePaired(value){
  // This is a local browser preview only. The case attachment still requires
  // a separate checked human confirmation and an authorized POST.
  if(!parent||!manage||parent.viewing_revision!==parent.revision||upload.hidden)
    throw new Error('This identity cannot attach case data to the selected current revision.');
  const checked=validate(value);
  if(checked.source_content_sha256!==parent.snapshot.source_content_sha256||
     checked.analysis_spec_sha256!==parent.snapshot.analysis_spec_sha256||
     checked.cases.length!==parent.snapshot.matching_cases)
    throw new Error('Paired case data do not match the published aggregate revision.');
  clearFile();
  packet=checked;
  preview.textContent=checked.cases.length+' complete coded cases; '+
    checked.cases.reduce((n,c)=>n+c.events.length,0)+
    ' events. File staged in this browser only; review the source file and confirm attachment separately.';
  confirm.checked=false;
  sync();
  return true;
 }
 activityInput.onchange=()=>run(async()=>{activity=activityInput.value;variant='';await query();});confirm.onchange=grantConfirm.onchange=deleteConfirm.onchange=sync;
 return {open,clear,stagePaired};
}
})();
