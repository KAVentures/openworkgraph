/* Receiver's purpose-limited local project skill bundle intake.
 * No sender library needed, and no new server requests or persistent storage.
 */
import * as B from './implementation_delivery_skill_bundle.js';
import {mountBatchInstallReview} from './implementation_delivery_ui_skill_batch.js';
import {canonical,requireValue as need} from './implementation_delivery_study.js';
import {readJsonFile} from './implementation_delivery_operator.js';
import {node,section,box,button,field,select,input,fileInput,check,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
function localDownload(name,mime,raw){
  const u=URL.createObjectURL(new Blob([raw],{type:mime})),a=document.createElement('a');
  a.href=u;a.download=name;document.body.append(a);
  try{a.click();}finally{a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);}
}
function fieldPin(label){
  const control=input('','Independently retained SHA-256',64);
  return {control,host:field(label,control),get value(){return control.value.trim();}};
}
function localText(host,label,text){
  const pre=node('pre',text);pre.style.whiteSpace='pre-wrap';pre.style.overflowWrap='anywhere';pre.style.maxHeight='22rem';pre.style.overflow='auto';
  host.append(node('h4',label),pre);
}
export function mountSkillBundleIntake(host,{acceptManual,download=localDownload}={}){
  const root=section('owgNativeSkillBundleIntake','Receive and verify a selected project skill bundle',
    'Use a purpose-limited bundle from an authorized coordinator. Validate both retained pins. Export only the exact selected original archives, then use your existing approved isolated client. This workspace never installs or invokes a skill.');
  if(!globalThis.crypto?.subtle){
    root.append(node('p','Exact local archive verification requires a secure browser context.'));host.append(root);return {clear(){}};
  }
  const original=fileInput('.json,application/json'),bundlePin=fieldPin('Retained selected project bundle SHA-256'),
    handoffPin=fieldPin('Retained exact selected project handoff SHA-256'),load=button('Verify selected project bundle'),
    message=status('Choose the exact original private bundle and independently retained bundle and handoff pins.'),
    result=node('div'),clear=button('Clear local project bundle');
  let retained=null,verified=null,generation=0,busy=false,disposed=false,auditInput=null,batchReview=null;
  function refresh(){
    if(disposed)return;
    for(const n of [original,bundlePin.control,handoffPin.control])n.disabled=busy;
    load.disabled=busy||!original.files?.[0]||!hex(bundlePin.value)||!hex(handoffPin.value);
    clear.disabled=busy;
  }
  function invalidate(){
    generation++;retained=null;verified=null;auditInput?.clear();auditInput=null;batchReview?.clear();batchReview=null;
    result.replaceChildren();message.textContent='Selection changed. Reverify the exact original project bundle.';refresh();
  }
  original.onchange=bundlePin.control.oninput=handoffPin.control.oninput=invalidate;
  clear.onclick=()=>{original.value='';bundlePin.control.value='';handoffPin.control.value='';invalidate();};
  load.onclick=async()=>{
    if(load.disabled)return;
    const file=original.files[0],bp=bundlePin.value,hp=handoffPin.value;
    invalidate();const ticket=generation;busy=true;refresh();
    try{
      const data=await readJsonFile(file),checked=await B.inspectProjectBundle(data,bp,hp);
      if(disposed||ticket!==generation||file!==original.files?.[0]||bundlePin.value!==bp||handoffPin.value!==hp)return;
      retained={data,bp,hp};verified=checked;draw();
      message.textContent='Exact selected project population verified: '+checked.inspection.selected_package_count+' packages. Intake SHA-256: '+checked.inspection.intake_sha256;
    }catch(_){if(!disposed&&ticket===generation)message.textContent='Selected project bundle refused. Check exact original files, independent pins and complete selected package population.';}
    finally{if(!disposed){busy=false;refresh();}}
  };
  function draw(){
    result.replaceChildren();if(!retained||!verified)return;
    const snapshot=retained,inspection=verified.inspection,items=verified.verified;
    result.append(node('h3','Exact selected project bundle'),
      table(['Scope','Retained value'],[['Declared project',inspection.project_id],['Declared client',inspection.client],['Bundle pin',inspection.bundle_sha256],
        ['Handoff pin',inspection.handoff_sha256],['Intake pin',inspection.intake_sha256]]),
      table(['Selected skill','Package pin','Original archive pin','Bytes'],inspection.packages.map(p=>[p.skill_name,p.package_sha256,p.archive_file_sha256,p.archive_bytes])),
      node('p','The sender’s full library, project identity, client setup, actual installed version and permissions remain unverified.'));
    const saveIntake=button('Download exact selected bundle intake receipt');
    saveIntake.onclick=()=>{if(retained===snapshot)downloadJson(download,'owg-project-skill-intake.json',inspection);};
    result.append(saveIntake);
    const group=box('Inspect and export one exact selected package'),
      choose=select(items.map(p=>[p.row.package_sha256,p.row.skill_name+' / '+p.row.version_label])),
      textHost=node('div'),consent=check(),saveArchive=button('Download selected exact original ZIP'),
      transfer=button('Use exact selected package in manual exercise'),local=status('');
    let selectionRevision=0;
    function selected(){
      selectionRevision++;consent.checked=false;textHost.replaceChildren();
      const p=items.find(p=>p.row.package_sha256===choose.value);if(!p){toggle();return;}
      const detail=section('owgSelectedBundleSkillText','Inspect exact reviewed instruction files','Private reviewed draft instructions; no authorization established.');
      localText(detail,'Manual instructions',p.checked.rendered_files['CHATGPT_INSTRUCTIONS.md']);
      localText(detail,'Claude Code skill',p.checked.rendered_files['claude/'+p.row.skill_name+'/SKILL.md']);
      textHost.append(node('p','Original archive filename: '+p.row.archive_filename),detail);toggle();
    }
    function toggle(){
      saveArchive.disabled=!consent.checked||!choose.value;
      transfer.disabled=!acceptManual||!consent.checked||!choose.value;
    }
    choose.onchange=selected;consent.onchange=toggle;
    async function prepare(action){
      if(!consent.checked||retained!==snapshot)return;
      const ticket=selectionRevision,pin=choose.value;
      try{
        const p=await B.exportBundlePackage(snapshot.data,snapshot.bp,snapshot.hp,pin,true);
        if(disposed||retained!==snapshot||selectionRevision!==ticket||choose.value!==pin||!consent.checked)return;
        await action(p);local.textContent='Exact selected artifact prepared locally. No installation or invocation performed.';
      }catch(_){local.textContent='Selected package export refused.';}
    }
    saveArchive.onclick=()=>prepare(({row,checked})=>download(row.archive_filename,'application/zip',checked.bytes));
    transfer.onclick=()=>prepare(({checked})=>acceptManual({manifest:checked.manifest,rendered_files:checked.rendered_files}));
    group.append(field('Select exact package within this project',choose),textHost,
      field('I explicitly authorize retaining this selected PRIVATE package artifact only.',consent),saveArchive,transfer,local);result.append(group);selected();
    const cli=box('Local offline CLI for an isolated project operator');
    cli.append(node('p','Use the same original bundle and independently retained pins on the authorized local machine. The CLI can export all exact original ZIPs into a new private directory, or inspect only the selected Claude Code skill paths. It does not install or invoke them.'),
      node('p','Use python -m shared.native_skill_project_bundle --help for exact arguments. For a selected Claude Code project, run audit-project after using the existing individual verified install or upgrade workflow.'),
      node('p','For manual clients without a supported file-based skill inventory, audit-project reports client_not_supported; it does not invent an installed state.'));
    result.append(cli);
    const audit=box('Import returned local project file audit'),auditMessage=status('Import the exact audit produced by the offline selected project CLI. It remains an operator declaration, not independently observed client execution.'),
      reportHost=node('div'),confirm=check(),reconcile=button('Reconcile exact returned project audit'),save=button('Download declared project audit review');
    let originalAudit=null,auditPin=null,review=null,revision=0;
    function resetAudit(){revision++;originalAudit=null;auditPin=null;review=null;confirm.checked=false;reportHost.replaceChildren();toggleAudit();}
    function toggleAudit(){reconcile.disabled=!originalAudit||!confirm.checked;save.disabled=!review;}
    auditInput=pinnedFile('Original operator-declared project file audit',{
      verify:async(v,h)=>{await B.inspectDeclaredProjectAudit(v,h,snapshot.data,snapshot.bp,snapshot.hp);},
      onLoad:(v,h)=>{if(retained!==snapshot)return;resetAudit();originalAudit=v;auditPin=h;toggleAudit();},
      onInvalidate:resetAudit
    });
    confirm.onchange=toggleAudit;
    reconcile.onclick=async()=>{
      if(reconcile.disabled||retained!==snapshot)return;
      const ticket=++revision,a=originalAudit,h=auditPin;
      reconcile.disabled=true;save.disabled=true;
      try{
        const value=await B.reconcileDeclaredProjectAudit(a,h,snapshot.data,snapshot.bp,snapshot.hp,true);
        if(disposed||retained!==snapshot||ticket!==revision||!confirm.checked)return;
        review=value;
        reportHost.replaceChildren(node('h4','Declared selected skill file review'),
          node('p',value.exact_declared_current_match_count+' / '+value.selected_package_count+' selected skills reported exact current bytes. '+value.remaining_declared_attention_count+' require attention or are unsupported.'),
          table(['Exact selected skill','Declared observed state','Desired SHA-256','Declared current SHA-256'],
            value.rows.map(r=>[r.skill_name,r.state,r.desired_skill_sha256,r.current_skill_sha256||'Unknown'])),
          node('p','Review SHA-256: '+value.review_sha256),
          node('p','Original installed files were not independently rechecked in the browser. Actual client discovery, permissions, invocation, deployment and business outcomes remain unverified.'));
        auditMessage.textContent='Exact original operator-declared audit reconciled; no deployment certified.';
      }catch(_){if(ticket===revision)auditMessage.textContent='Returned audit refused. Verify exact original bundle, selected population and independently retained audit pin.';}
      finally{if(ticket===revision){confirm.checked=false;toggleAudit();}}
    };
    save.onclick=()=>{if(!save.disabled&&retained===snapshot&&review)downloadJson(download,'owg-project-declared-file-audit-review.json',review);};
    audit.append(auditMessage,auditInput.host,field('I explicitly reconcile the exact operator-declared project audit.',confirm),
      reconcile,reportHost,save);result.append(audit);toggleAudit();
    if(inspection.client==='claude_code')batchReview=mountBatchInstallReview(result,{bundle:snapshot.data,bundlePin:snapshot.bp,handoffPin:snapshot.hp,download,isCurrent:()=>!disposed&&retained===snapshot});
  }
  root.append(field('Original PRIVATE selected project skill bundle',original),bundlePin.host,handoffPin.host,load,clear,message,result);
  host.append(root);refresh();return {clear(){disposed=true;invalidate();root.replaceChildren();}};
}
