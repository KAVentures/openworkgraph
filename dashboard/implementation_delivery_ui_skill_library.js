/* Browser-local native skill library. Explicit import/export and version
 * selections; no automatic installation, persistent storage, model or API call.
 */
import * as L from './implementation_delivery_skill_library.js';
import * as Z from './implementation_delivery_skill_zip.js';
import * as B from './implementation_delivery_skill_bundle.js';
import {mountSkillFleet} from './implementation_delivery_ui_skill_fleet.js';
import {canonical,requireValue as need} from './implementation_delivery_study.js';
import {readJsonFile} from './implementation_delivery_operator.js';
import {node,section,box,button,field,select,input,area,fileInput,check,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const short=v=>v?v.slice(0,12)+'…':'None';
function localDownload(name,mime,raw){
  const u=URL.createObjectURL(new Blob([raw],{type:mime})),a=document.createElement('a');
  a.href=u;a.download=name;document.body.append(a);
  try{a.click();}finally{a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);}
}
function controlPin(label){
  const control=input('','Independently retained SHA-256',64);
  return {control,host:field(label,control),get value(){return control.value.trim();}};
}
function showText(host,label,value){
  const pre=node('pre',value);pre.style.whiteSpace='pre-wrap';pre.style.overflowWrap='anywhere';pre.style.maxHeight='22rem';pre.style.overflow='auto';
  host.append(node('h4',label),pre);
}
function options(control,rows,value){
  control.replaceChildren();
  for(const [id,label] of rows){const o=node('option',label);o.value=id;control.append(o);}
  if(rows.some(r=>r[0]===value))control.value=value;
}
function privateConfirm(label){const control=check();return {control,host:field(label,control)};}
function packageLabel(p){return p.metadata.family_id+' / '+p.metadata.version_label+' / '+p.skill_name+' ('+short(p.package_sha256)+')';}
function freshFields(meta={}){
  const family=input(meta.family_id||'','Opaque family ID',63),version=input(meta.version_label||'','Declared version label',96),
    owner=input(meta.owner_id||'','Opaque owner ID',96),note=area(meta.review_note||'','Private review note (optional)',2000);
  return {controls:[family,version,owner,note],fields:[field('Declared skill family ID',family),field('Declared version label',version),
    field('Opaque owner ID',owner),field('Private local review note',note)],
    value:()=>({family_id:family.value.trim(),version_label:version.value.trim(),owner_id:owner.value.trim(),review_note:note.value})};
}
export function mountSkillLibrary(host,{acceptManual,download=localDownload}={}){
  const root=section('owgNativeSkillLibrary','Reviewed AI skill library and isolated project selections',
    'Retain exact previously reviewed OWG archives, compare versions and explicitly select packages for isolated company AI clients. All file bytes stay local. The library is not a deployment registry or permission engine.');
  if(!globalThis.crypto?.subtle){
    root.append(node('p','Exact local archive verification requires a secure browser context.'));
    host.append(root);return {acceptDownloaded:async()=>{throw Error('Secure context required.');}};
  }
  const msg=status('Starting empty local library.'),overview=node('div'),selectionHost=node('div'),comparisonHost=node('div'),
    versionHost=node('div'),projectHost=node('div'),restoreHost=node('div'),fleetHost=node('div');
  let library=null,busy=false,generation=0,disposed=false,candidate=null,comparison=null,projectHandoff=null,selectedVersion='',selectedProject='';
  const importBox=box('Import exact original reviewed OWG archive'),archive=fileInput('.zip,application/zip'),
    archivePin=controlPin('Retained original archive-file SHA-256'),packagePin=controlPin('Retained reviewed package SHA-256'),
    inspect=button('Verify exact original ZIP'),candidateHost=node('div'),importMsg=status('Select the original stored OWG ZIP and two independent retained pins.'),
    saveConsent=privateConfirm('I explicitly authorize retaining the complete PRIVATE reviewed skill library.'),save=button('Download PRIVATE skill library checkpoint'),
    replaceConsent=privateConfirm('Replace the current workspace with this exact private library checkpoint.'),
    clearConsent=privateConfirm('I retained needed artifacts and explicitly clear this private workspace.'),clear=button('Clear private skill library');
  let importFields=null,importConsent=null,retainButton=null;
  const fleet=mountSkillFleet(fleetHost,{getLibrary:()=>library,download});
  function refresh(){
    if(disposed)return;
    const available=!!library&&!busy;
    inspect.disabled=!available||!archive.files?.[0]||!hex(archivePin.value)||!hex(packagePin.value);
    for(const n of [archive,archivePin.control,packagePin.control])n.disabled=busy;
    save.disabled=!available||!saveConsent.control.checked;
    clear.disabled=!available||!clearConsent.control.checked;
    if(retainButton)retainButton.disabled=!available||!candidate||!importConsent.control.checked;
    for(const n of importFields?.controls||[])n.disabled=busy;
    if(importConsent)importConsent.control.disabled=busy;
    // All mutating and selection controls in an existing view are disabled
    // while a new exact library value is being validated. Re-render afterward.
    for(const section of [selectionHost,comparisonHost,versionHost,projectHost,restoreHost]){
      for(const fieldset of section.querySelectorAll('fieldset[data-library-edit]'))fieldset.disabled=busy;
    }
  }
  function invalidateCandidate(){
    candidate=null;importFields=null;importConsent=null;retainButton=null;candidateHost.replaceChildren();
    importMsg.textContent='Selection changed. Verify the exact original archive again.';refresh();
  }
  archive.onchange=archivePin.control.oninput=packagePin.control.oninput=invalidateCandidate;
  saveConsent.control.onchange=clearConsent.control.onchange=refresh;
  async function run(operation,success,after){
    if(busy||disposed||!library)return false;
    const ticket=++generation,original=library;busy=true;refresh();
    try{
      const next=await operation(original,original.library_sha256);
      if(disposed||ticket!==generation||library!==original)return false;
      library=next;comparison=null;projectHandoff=null;
      saveConsent.control.checked=false;clearConsent.control.checked=false;replaceConsent.control.checked=false;
      if(after)after();
      msg.textContent=success+' Library pin: '+library.library_sha256;
      draw();return true;
    }catch(_){if(!disposed&&ticket===generation)msg.textContent='Local library operation refused. Check exact retained pins, declared labels, dependencies and the current selection.';return false;}
    finally{if(!disposed){busy=false;refresh();}}
  }
  function showCandidate(checked,raw,archiveHash,pkgHash,origin){
    candidate={checked,raw:raw.slice(),archiveHash,pkgHash};candidateHost.replaceChildren();
    importFields=freshFields({family_id:checked.manifest.name,version_label:'',owner_id:'',review_note:''});
    importConsent=privateConfirm('I reviewed the exact package and authorize retaining these PRIVATE instruction bytes in this local library.');
    retainButton=button('Retain verified package in library');
    const exactCandidate=candidate;
    for(const control of importFields.controls)control.oninput=()=>{importConsent.control.checked=false;refresh();};
    importConsent.control.onchange=refresh;
    retainButton.onclick=async()=>{
      if(retainButton.disabled||candidate!==exactCandidate)return;
      const meta=importFields.value();
      await run((v,p)=>L.addPackage(v,p,exactCandidate.raw,exactCandidate.archiveHash,exactCandidate.pkgHash,meta,true),
        'Exact reviewed archive retained.',()=>{invalidateCandidate();archive.value='';archivePin.control.value='';packagePin.control.value='';});
    };
    const exactPreview=section('owgLibraryCandidatePreview','Inspect both exact original instruction files before retention','Private reviewed instructions are not permission or authorization.');
    showText(exactPreview,'Manual client instructions',checked.rendered_files['CHATGPT_INSTRUCTIONS.md']);
    showText(exactPreview,'Claude Code skill',checked.rendered_files['claude/'+checked.manifest.name+'/SKILL.md']);
    candidateHost.append(table(['Exact verified archive','Value'],[
      ['Name',checked.manifest.name],['Description',checked.description],['Package SHA-256',pkgHash],['Archive SHA-256',archiveHash],
      ['Inspection SHA-256',checked.inspection.inspection_sha256],['Selected proposed environment',checked.manifest.selected_environment],
      ['Original bytes',raw.length]]),exactPreview,...importFields.fields,importConsent.host,retainButton);
    importMsg.textContent=origin+' Both reviewed instruction members and exact ZIP metadata verified. No installation or permission established.';
    refresh();
  }
  inspect.onclick=async()=>{
    if(inspect.disabled)return;
    const f=archive.files[0],ap=archivePin.value,pp=packagePin.value,ticket=++generation;
    busy=true;invalidateCandidate();refresh();
    try{
      const raw=await Z.readArchiveFile(f),checked=await Z.inspectArchive(raw,ap,pp);
      if(disposed||ticket!==generation||archive.files?.[0]!==f||archivePin.value!==ap||packagePin.value!==pp)return;
      showCandidate(checked,raw,ap,pp,'Original local archive validated.');
    }catch(_){if(!disposed&&ticket===generation)importMsg.textContent='ZIP refused. Use the original deterministic reviewed OWG archive and independently retained archive and package pins.';}
    finally{if(!disposed){busy=false;refresh();}}
  };
  importBox.append(field('Original OWG native skill ZIP',archive),archivePin.host,packagePin.host,inspect,importMsg,candidateHost);
  save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-PRIVATE-native-skill-library.json',library);};
  clear.onclick=()=>{if(!clear.disabled)run(()=>L.emptyLibrary(),'Private skill workspace cleared.',()=>{selectedVersion='';selectedProject='';invalidateCandidate();restored.clear();fleet.reset();});};
  const restored=pinnedFile('Restore exact PRIVATE native skill library checkpoint',{
    verify:async(v,h)=>{need(replaceConsent.control.checked&&!busy,'Explicit workspace replacement required.');await L.inspectLibrary(v,h);},
    onLoad:async(v,h)=>{
      if(disposed||busy||!replaceConsent.control.checked)return;
      await run(()=>L.inspectLibrary(v,h),'Exact private library restored; no authorization restored.',invalidateCandidate);
    }
  });
  restoreHost.append(replaceConsent.host,restored.host);
  root.append(importBox,msg,overview,selectionHost,comparisonHost,versionHost,projectHost,saveConsent.host,save,
    restoreHost,clearConsent.host,clear,fleetHost);host.append(root);
  function editBox(title){
    const group=box(title);group.dataset.libraryEdit='';return group;
  }
  function downloadArtifact(name,mime,raw){download(name,mime,raw);}
  function drawOverview(){
    overview.replaceChildren();
    overview.append(node('h3','Private retained library inventory'),
      node('p',library.packages.length+' exact packages · '+library.projects.length+' declared isolated projects · '+library.assignments.length+' exact selections. Actual installations are unknown.'),
      table(['Family','Version','Skill','Owner','Project selections','Declared successors'],
        library.packages.map(p=>[p.metadata.family_id,p.metadata.version_label,p.skill_name,p.metadata.owner_id,
          library.assignments.filter(a=>a.package_sha256===p.package_sha256).length,
          library.version_edges.filter(e=>e.previous_package_sha256===p.package_sha256).length])),
      node('p','Retained library SHA-256: '+library.library_sha256));
  }
  function drawSelected(){
    selectionHost.replaceChildren();
    if(!library.packages.length)return;
    const group=editBox('Inspect and export a selected exact skill version'),choose=select(library.packages.map(p=>[p.package_sha256,packageLabel(p)]),library.packages.some(p=>p.package_sha256===selectedVersion)?selectedVersion:library.packages[0].package_sha256),
      details=node('div'),basis=library;
    function selected(){
      details.replaceChildren();selectedVersion=choose.value;const entry=basis.packages.find(p=>p.package_sha256===choose.value);if(!entry)return;
      const p=entry.package_sha256,manifest=entry.material.manifest,skill='claude/'+entry.skill_name+'/SKILL.md';
      const metadata=freshFields(entry.metadata),metaConfirm=privateConfirm('I explicitly update these local metadata labels only.'),saveMeta=button('Update selected version metadata'),
        exportConfirm=privateConfirm('I explicitly authorize retaining the selected exact PRIVATE package artifact.'),
        saveZip=button('Download exact original ZIP'),saveManifest=button('Download exact original manifest'),saveManual=button('Download exact manual client instructions'),
        saveSkill=button('Download exact Claude SKILL.md'),saveInspection=button('Download exact ZIP inspection receipt'),
        transfer=button('Use selected version in manual client exercise'),removeConfirm=privateConfirm('Remove this exact library entry only (not any installed skill or external files).'),
        remove=button('Remove selected library version'),local=status('');
      function toggle(){
        saveMeta.disabled=!metaConfirm.control.checked;remove.disabled=!removeConfirm.control.checked;
        for(const n of [saveZip,saveManifest,saveManual,saveSkill,saveInspection])n.disabled=!exportConfirm.control.checked;
        transfer.disabled=!acceptManual||!exportConfirm.control.checked;
      }
      metaConfirm.control.onchange=exportConfirm.control.onchange=removeConfirm.control.onchange=toggle;
      for(const n of metadata.controls)n.oninput=()=>{metaConfirm.control.checked=false;toggle();};
      saveMeta.onclick=()=>{if(!saveMeta.disabled&&library===basis)run((v,h)=>L.editMetadata(v,h,p,metadata.value(),true),'Version metadata updated.');};
      remove.onclick=()=>{if(!remove.disabled&&library===basis)run((v,h)=>L.removePackage(v,h,p,true),'Exact version removed from private library.');};
      async function doExport(action){
        if(!exportConfirm.control.checked||busy||library!==basis)return;
        const ticket=generation;let verified;
        try{
          verified=await L.exportPackage(basis,basis.library_sha256,p,true);
          if(disposed||generation!==ticket||library!==basis||choose.value!==p||!exportConfirm.control.checked)return;
          await action(verified);local.textContent='Selected exact artifact prepared locally. No installation or sharing performed.';
        }catch(_){local.textContent='Exact selected package export refused.';}
      }
      saveZip.onclick=()=>doExport(v=>downloadArtifact('owg-'+entry.skill_name+'-'+p.slice(0,16)+'.zip','application/zip',v.bytes));
      saveManifest.onclick=()=>doExport(v=>downloadArtifact('manifest.json','application/json',canonical(v.manifest)));
      saveManual.onclick=()=>doExport(v=>downloadArtifact('CHATGPT_INSTRUCTIONS.md','text/plain;charset=utf-8',v.rendered_files['CHATGPT_INSTRUCTIONS.md']));
      saveSkill.onclick=()=>doExport(v=>downloadArtifact('SKILL.md','text/plain;charset=utf-8',v.rendered_files[skill]));
      saveInspection.onclick=()=>doExport(v=>downloadJson(download,'owg-native-archive-inspection.json',v.inspection));
      transfer.onclick=()=>doExport(v=>acceptManual({manifest:v.manifest,rendered_files:v.rendered_files}));
      const rendered=section('owgLibrarySelectedText','Inspect exact reviewed instruction files','These are retained reviewed draft instructions, not authorization.');
      showText(rendered,'Manual client instructions',entry.material.rendered_files['CHATGPT_INSTRUCTIONS.md']);
      showText(rendered,'Claude Code skill',entry.material.rendered_files[skill]);
      details.append(table(['Exact provenance','Retained pin'],[['Package',p],['Archive',entry.archive_file_sha256],['Inspection',entry.inspection_sha256],
        ['Evidence packet',manifest.packet_sha256],['Proposal',manifest.proposal_sha256],['Reviewed draft',manifest.draft_sha256]]),
        rendered,...metadata.fields,metaConfirm.host,saveMeta,exportConfirm.host,saveZip,saveManifest,saveManual,saveSkill,saveInspection,transfer,
        removeConfirm.host,remove,local);toggle();
    }
    choose.onchange=selected;group.append(field('Selected retained skill version',choose),details);selectionHost.append(group);selected();
  }
  function drawComparison(){
    comparisonHost.replaceChildren();if(library.packages.length<2)return;
    const group=editBox('Compare exact retained versions'),basis=library,previous=select(basis.packages.map(p=>[p.package_sha256,packageLabel(p)])),
      following=select([]),compare=button('Compare selected reviewed versions'),result=node('div'),local=status('Compare versions within one declared family. No semantic change or policy preservation is inferred.'),
      saveReport=button('Download exact version comparison');
    let token=0;saveReport.disabled=true;
    function reset(){
      token++;comparison=null;result.replaceChildren();saveReport.disabled=true;
      const a=basis.packages.find(p=>p.package_sha256===previous.value);
      options(following,basis.packages.filter(p=>p.metadata.family_id===a?.metadata.family_id&&p.package_sha256!==a.package_sha256).map(p=>[p.package_sha256,packageLabel(p)]),following.value);
      compare.disabled=!following.value;
    }
    previous.onchange=reset;following.onchange=()=>{token++;comparison=null;result.replaceChildren();saveReport.disabled=true;compare.disabled=!following.value;};
    compare.onclick=async()=>{
      if(compare.disabled||busy||library!==basis)return;
      const ticket=++token,a=previous.value,b=following.value;
      compare.disabled=true;saveReport.disabled=true;
      try{
        const value=await L.compareVersions(basis,basis.library_sha256,a,b);
        if(disposed||library!==basis||ticket!==token)return;
        comparison=value;
        result.replaceChildren(node('p','Comparison SHA-256: '+value.report.comparison_sha256),
          table(['Changed manifest field','Previous','Following'],value.report.changed_manifest_fields.map(c=>[c.field,c.previous,c.following])),
          table(['File','Exact line comparison available','Added lines','Removed lines','Changed hunks'],[
            ['Manual',String(value.manualDiff.available),value.manualDiff.added_lines??'Unknown',value.manualDiff.removed_lines??'Unknown',value.manualDiff.changes.length],
            ['Claude',String(value.skillDiff.available),value.skillDiff.added_lines??'Unknown',value.skillDiff.removed_lines??'Unknown',value.skillDiff.changes.length]]),
          node('p',value.report.declared_relationship?'Explicit declared version relationship exists.':'No direct declared version relationship.'));
        for(const [label,diff] of [['Manual instructions',value.manualDiff],['Claude skill',value.skillDiff]]){
          const d=section('owgLibraryDiff'+label.split(' ')[0],label+' exact changed lines','Changed text is private. Inspect the complete original files before any revision approval.');
          if(!diff.available)d.append(node('p','Exact edit inventory exceeds comparison budget; inspect the complete originals.'));
          for(const h of diff.changes){
            d.append(node('p','Previous line '+h.previous_start_line+' → following line '+h.following_start_line));
            showText(d,'Previous',h.previous.join(''));showText(d,'Following',h.following.join(''));
          }
          result.append(d);
        }
        local.textContent='Exact textual comparison complete. Semantic effect and safety remain unverified.';saveReport.disabled=false;
      }catch(_){if(ticket===token)local.textContent='Version comparison refused.';}
      finally{if(ticket===token)compare.disabled=!following.value;}
    };
    saveReport.onclick=()=>{if(!saveReport.disabled&&comparison&&library===basis)downloadJson(download,'owg-native-version-comparison.json',comparison.report);};
    group.append(field('Previous retained version',previous),field('Following retained version',following),compare,local,result,saveReport);
    comparisonHost.append(group);reset();
  }
  function drawEdges(){
    versionHost.replaceChildren();if(library.packages.length<2)return;
    const group=editBox('Declare reviewed version relationships'),basis=library,
      a=select(basis.packages.map(p=>[p.package_sha256,packageLabel(p)])),b=select([]),reviewer=input('','Opaque reviewer ID',96),
      evidence=controlPin('Retained independent version-review record SHA-256'),consent=privateConfirm('I explicitly declare this version relationship; it does not authorize an update.'),
      add=button('Retain declared version relationship'),existing=node('div');
    function reset(){
      const p=basis.packages.find(p=>p.package_sha256===a.value);
      options(b,basis.packages.filter(q=>q.metadata.family_id===p?.metadata.family_id&&q.package_sha256!==p.package_sha256).map(q=>[q.package_sha256,packageLabel(q)]),b.value);
      consent.control.checked=false;toggle();
    }
    function toggle(){add.disabled=!b.value||!reviewer.value.trim()||!hex(evidence.value)||!consent.control.checked;}
    a.onchange=reset;b.onchange=reviewer.oninput=evidence.control.oninput=()=>{consent.control.checked=false;toggle();};consent.control.onchange=toggle;
    add.onclick=()=>{if(!add.disabled&&library===basis)run((v,h)=>L.addVersionEdge(v,h,{previous_package_sha256:a.value,
      following_package_sha256:b.value,reviewer_id:reviewer.value.trim(),review_record_sha256:evidence.value},true),'Declared version relationship retained.');};
    for(const edge of basis.version_edges){
      const p=basis.packages.find(p=>p.package_sha256===edge.previous_package_sha256),q=basis.packages.find(p=>p.package_sha256===edge.following_package_sha256);
      const row=box(packageLabel(p)+' → '+packageLabel(q)),remove=button('Remove declared relationship'),confirmation=privateConfirm('Remove only this local declared relationship.');
      remove.disabled=true;confirmation.control.onchange=()=>{remove.disabled=!confirmation.control.checked;};
      remove.onclick=()=>{if(!remove.disabled&&library===basis)run((v,h)=>L.removeVersionEdge(v,h,p.package_sha256,q.package_sha256,true),'Declared relationship removed.');};
      row.append(node('p','Reviewer '+edge.reviewer_id+' · review pin '+edge.review_record_sha256),confirmation.host,remove);existing.append(row);
    }
    group.append(field('Declared previous version',a),field('Declared following version',b),field('Opaque reviewer ID',reviewer),evidence.host,consent.host,add,existing);
    versionHost.append(group);reset();
  }
  function drawProjects(){
    projectHost.replaceChildren();const basis=library;
    const group=editBox('Declared isolated project selections'),choose=select([['','New isolated project'],...basis.projects.map(p=>[p.project_id,p.project_id+' / '+p.client])],basis.projects.some(p=>p.project_id===selectedProject)?selectedProject:''),
      projectFields=node('div'),assignmentHost=node('div'),handoffHost=node('div');
    function drawProject(){
      projectFields.replaceChildren();assignmentHost.replaceChildren();handoffHost.replaceChildren();projectHandoff=null;
      selectedProject=choose.value;const current=basis.projects.find(p=>p.project_id===choose.value),projectId=input(current?.project_id||'','Opaque project ID',96),
        owner=input(current?.owner_id||'','Opaque owner ID',96),client=select([['claude_code','Claude Code'],['chatgpt','ChatGPT'],['claude_chat','Claude chat'],['other_manual','Other manual client']],current?.client||'claude_code'),
        note=area(current?.scope_note||'','Private scope note',1000),consent=privateConfirm('I explicitly retain this declared isolated shadow project; actual setup is unverified.'),
        saveProject=button('Save declared isolated project'),removeConsent=privateConfirm('Remove this project declaration only; leave actual project files untouched.'),remove=button('Remove declared project');
      projectId.disabled=!!current;
      function toggle(){saveProject.disabled=!consent.control.checked||!projectId.value.trim()||!owner.value.trim();remove.disabled=!current||!removeConsent.control.checked;}
      for(const c of [projectId,owner,note])c.oninput=()=>{consent.control.checked=false;toggle();};
      client.onchange=()=>{consent.control.checked=false;toggle();};consent.control.onchange=removeConsent.control.onchange=toggle;
      saveProject.onclick=()=>{if(!saveProject.disabled&&library===basis)run((v,h)=>L.saveProject(v,h,{project_id:projectId.value.trim(),
        owner_id:owner.value.trim(),client:client.value,environment:'isolated_shadow',scope_note:note.value},true),'Declared isolated project saved.',()=>{selectedProject=projectId.value.trim();});};
      remove.onclick=()=>{if(!remove.disabled&&library===basis)run((v,h)=>L.removeProject(v,h,current.project_id,true),'Declared isolated project removed.');};
      projectFields.append(field('Opaque project ID',projectId),field('Opaque project owner ID',owner),field('Declared existing client',client),
        field('Private project scope note',note),consent.host,saveProject,removeConsent.host,remove);toggle();
      if(!current)return;
      const selections=basis.assignments.filter(a=>a.project_id===current.project_id);
      assignmentHost.append(node('h4','Current declared exact package selections'));
      for(const a of selections){
        const p=basis.packages.find(p=>p.package_sha256===a.package_sha256),row=box(packageLabel(p)),
          unselectConsent=privateConfirm('Remove this declared exact selection only.'),unselect=button('Remove project selection');
        unselect.disabled=true;unselectConsent.control.onchange=()=>{unselect.disabled=!unselectConsent.control.checked;};
        unselect.onclick=()=>{if(!unselect.disabled&&library===basis)run((v,h)=>L.unselectPackage(v,h,current.project_id,p.package_sha256,true),'Declared project selection removed.');};
        row.append(node('p','Actual installed version: unknown. Assignment review pin: '+a.assignment_review_sha256),unselectConsent.host,unselect);assignmentHost.append(row);
      }
      if(basis.packages.length){
        const pkg=select(basis.packages.map(p=>[p.package_sha256,packageLabel(p)])),assignedBy=input('','Opaque reviewer ID',96),
          reviewPin=controlPin('Retained assignment-review SHA-256'),confirm=privateConfirm('I explicitly select or replace the exact reviewed version for this isolated project only.'),
          action=button('Save exact declared project selection'),replacement=status('');
        let previous=null;
        function update(){
          const p=basis.packages.find(p=>p.package_sha256===pkg.value);
          previous=selections.find(a=>basis.packages.find(q=>q.package_sha256===a.package_sha256).skill_name===p?.skill_name)||null;
          replacement.textContent=previous?'Existing declared same-name version: '+previous.package_sha256+'. Selecting another version replaces only this declaration.':'No existing same-name selection.';
          confirm.control.checked=false;enabled();
        }
        function enabled(){action.disabled=!pkg.value||!assignedBy.value.trim()||!hex(reviewPin.value)||!confirm.control.checked||previous?.package_sha256===pkg.value;}
        pkg.onchange=update;assignedBy.oninput=reviewPin.control.oninput=()=>{confirm.control.checked=false;enabled();};confirm.control.onchange=enabled;
        action.onclick=()=>{if(!action.disabled&&library===basis)run((v,h)=>L.selectPackage(v,h,{project_id:current.project_id,package_sha256:pkg.value,
          assigned_by:assignedBy.value.trim(),assignment_review_sha256:reviewPin.value,purpose:'isolated_shadow'},previous?.package_sha256||null,true),'Exact project version selection saved.');};
        assignmentHost.append(field('Select exact reviewed package',pkg),field('Opaque assigning reviewer ID',assignedBy),reviewPin.host,replacement,confirm.host,action);update();
      }
      if(selections.length){
        const confirm=privateConfirm('I explicitly prepare a handoff for this selected isolated project. No execution is authorized.'),prepare=button('Prepare exact project handoff inventory'),
          downloadHandoff=button('Download selected project handoff inventory'),result=node('div'),
          materialConsent=privateConfirm('I explicitly authorize retaining the selected project’s PRIVATE reviewed instruction files in a purpose-limited bundle.'),
          prepareBundle=button('Prepare selected PRIVATE project skill bundle'),saveBundle=button('Download selected PRIVATE project skill bundle'),
          bundleStatus=status('The project bundle includes only this declared project’s exact selected package versions.');
        let preparedBundle=null,bundleBusy=false;
        function bundleRefresh(){prepareBundle.disabled=bundleBusy||!materialConsent.control.checked;saveBundle.disabled=bundleBusy||!preparedBundle;}
        materialConsent.control.onchange=bundleRefresh;bundleRefresh();
        prepareBundle.onclick=async()=>{
          if(prepareBundle.disabled||busy||library!==basis)return;
          bundleBusy=true;preparedBundle=null;bundleRefresh();
          try{
            const value=await B.makeProjectBundle(basis,basis.library_sha256,current.project_id,true);
            if(disposed||library!==basis||choose.value!==current.project_id||!materialConsent.control.checked)return;
            preparedBundle=value;
            bundleStatus.textContent='Selected PRIVATE bundle pin: '+value.bundle_sha256+' · Original handoff pin: '+value.handoff_sha256+'. Retain both independently.';
          }catch(_){bundleStatus.textContent='Selected project bundle refused. Verify the exact selected population and local size budget.';}
          finally{bundleBusy=false;materialConsent.control.checked=false;bundleRefresh();}
        };
        saveBundle.onclick=()=>{if(!saveBundle.disabled&&library===basis&&choose.value===current.project_id)downloadJson(download,'owg-PRIVATE-project-skill-bundle.json',preparedBundle);};
        prepare.disabled=true;downloadHandoff.disabled=true;
        confirm.control.onchange=()=>{prepare.disabled=!confirm.control.checked;};
        prepare.onclick=async()=>{
          if(prepare.disabled||busy||library!==basis)return;
          try{
            const value=await L.makeProjectHandoff(basis,basis.library_sha256,current.project_id,true);
            if(disposed||library!==basis||choose.value!==current.project_id)return;
            projectHandoff=value;downloadHandoff.disabled=false;
            result.replaceChildren(node('p','Handoff pin: '+value.handoff_sha256),table(['Exact skill','Declared version','Original archive filename','Archive pin'],
              value.packages.map(p=>[p.skill_name,p.version_label,p.archive_filename,p.archive_file_sha256])),
              node('p','Export each exact original archive separately using the selected-version control. Verify and install only through the existing isolated client workflow.'));
          }catch(_){result.textContent='Exact project handoff refused.';}
        };
        downloadHandoff.onclick=()=>{if(!downloadHandoff.disabled&&projectHandoff&&library===basis&&projectHandoff.project_id===current.project_id)downloadJson(download,'owg-project-skill-handoff.json',projectHandoff);};
        handoffHost.append(confirm.host,prepare,downloadHandoff,result,materialConsent.host,prepareBundle,saveBundle,bundleStatus);
      }
    }
    choose.onchange=drawProject;group.append(field('Selected declared isolated project',choose),projectFields,assignmentHost,handoffHost);
    projectHost.append(group);drawProject();
  }
  function draw(){drawOverview();drawSelected();drawComparison();drawEdges();drawProjects();fleet.updateLibrary(library);refresh();}
  L.emptyLibrary().then(value=>{
    if(disposed)return;library=value;msg.textContent='Empty local library ready. Retain private checkpoint before leaving.';draw();
  }).catch(()=>{msg.textContent='Local skill library could not initialize.';});
  refresh();
  return {async acceptDownloaded(raw,archiveHash,pkgHash){
    need(!disposed&&!busy&&library,'Local library is not ready.');
    const ticket=++generation;busy=true;invalidateCandidate();refresh();
    try{
      const checked=await Z.inspectArchive(raw,archiveHash,pkgHash);
      if(disposed||ticket!==generation)return;
      archive.value='';archivePin.control.value=archiveHash;packagePin.control.value=pkgHash;root.open=true;
      showCandidate(checked,raw,archiveHash,pkgHash,'Exact reviewed download transferred locally for inspection.');
    }finally{if(!disposed){busy=false;refresh();}}
  },clear(){disposed=true;generation++;library=null;candidate=null;comparison=null;projectHandoff=null;fleet.clear();root.replaceChildren();}};
}
