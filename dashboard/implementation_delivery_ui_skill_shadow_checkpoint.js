/* Resume the private local case evidence review from exact independent files. */
import * as C from './implementation_delivery_skill_shadow_checkpoint.js';
import {readJsonFile} from './implementation_delivery_operator.js';
import {requireValue as need,canonical} from './implementation_delivery_study.js';
import {node,section,box,field,button,input,check,select,status,table,pinnedFile,fileInput,downloadJson} from './implementation_delivery_ui_common.js';

export function mountCaseEvidenceCheckpoint(host,{snapshot,applyEntries,download,isCurrent=()=>true}){
  const root=section('owgNativeShadowEvidenceCheckpoint','Save or resume private shadow evidence',
    'The private case files include minimized observation events and may include private blind-review descriptions. Keep the original files and independently retained pins with authorized custodians. A minimized report is not enough to resume this review.');
  let disposed=false,busy=false,revision=0,prepared=null,restoreIndex=null,restoreFiles=[],selection=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const msg=status('Load the original private project bundle and reconcile cases first.'),
    exportConsent=check(),create=button('Prepare private case evidence checkpoint'),
    saveIndex=button('Download private checkpoint index'),
    exportSelect=select([['','Select a retained case']]),saveCase=button('Download selected private case evidence'),
    preparedHost=node('div'),restoreConsent=check(),restore=button('Restore exact private checkpoint'),
    restoreHost=node('div'),files=fileInput('.json,application/json'),selectFiles=button('Validate checkpoint case files'),
    importConsent=check(),importCase=button('Import exact private case evidence'),importMsg=status('');
  files.multiple=true;
  const active=()=>alive()&&!busy&&!snapshot().busy;
  function refresh(){
    const s=snapshot(),ready=active()&&!!s.inputs;
    if(prepared&&prepared.parentRevision!==s.revision){prepared=null;preparedHost.replaceChildren();exportSelect.replaceChildren(node('option','Select a retained case'));exportConsent.checked=false;}
    create.disabled=!ready||!s.report||!exportConsent.checked;
    saveIndex.disabled=!ready||!prepared;
    saveCase.disabled=!ready||!prepared||!prepared.envelopes.some(e=>e.case_id===exportSelect.value);
    restore.disabled=!ready||s.entries.length!==0||!restoreIndex||restoreFiles.length!==restoreIndex.checkpoint.retained_case_count||!restoreConsent.checked;
    selectFiles.disabled=!ready||!restoreIndex||!files.files?.length;
    importCase.disabled=!ready||!selection||!importConsent.checked;
  }
  exportConsent.onchange=restoreConsent.onchange=importConsent.onchange=exportSelect.onchange=refresh;
  create.onclick=async()=>{
    if(create.disabled)return;
    const s=snapshot(),ticket=++revision;busy=true;prepared=null;preparedHost.replaceChildren();refresh();
    try{
      const data=await C.makeEvidenceCheckpoint(s.inputs,s.entries,s.report,s.report.report_sha256,true);
      if(!alive()||ticket!==revision||s.revision!==snapshot().revision||!exportConsent.checked)return;
      prepared={...data,parentRevision:s.revision};
      exportSelect.replaceChildren(node('option','Select a retained case'));exportSelect.firstChild.value='';
      for(const e of data.envelopes){const o=node('option',e.case_id+' / '+e.skill_name);o.value=e.case_id;exportSelect.append(o);}
      if(data.envelopes.length)exportSelect.value=data.envelopes[0].case_id;
      preparedHost.replaceChildren(node('p','Exact checkpoint SHA-256: '+data.checkpoint.checkpoint_sha256),
        table(['Frozen case','Independent private envelope SHA-256'],data.checkpoint.rows.map(r=>[r.case_id,r.evidence_envelope_sha256??'Not returned'])));
      msg.textContent='Download the index and every listed private case evidence file. The index contains no event inventory or blind descriptions.';
    }catch(_){if(alive())msg.textContent='Checkpoint refused. Check the original report and evidence; a case exceeding the portable file limit cannot be exported through this checkpoint.';}
    finally{busy=false;exportConsent.checked=false;refresh();}
  };
  saveIndex.onclick=()=>{if(!saveIndex.disabled)downloadJson(download,'owg-PRIVATE-shadow-evidence-checkpoint.json',prepared.checkpoint);};
  saveCase.onclick=()=>{
    if(saveCase.disabled)return;const e=prepared.envelopes.find(x=>x.case_id===exportSelect.value);
    // Do not embed user-entered identifiers in file paths.
    downloadJson(download,'owg-PRIVATE-shadow-case-'+e.envelope_sha256.slice(0,16)+'.json',e);
  };
  function clearRestore(){revision++;restoreIndex=null;restoreFiles=[];restoreConsent.checked=false;files.value='';restoreHost.replaceChildren();refresh();}
  function drawRestore(){
    if(!restoreIndex){restoreHost.replaceChildren();return;}
    const have=new Set(restoreFiles.map(e=>e.envelope.case_id));
    restoreHost.replaceChildren(table(['Checkpoint case','Local file'],restoreIndex.checkpoint.rows.map(r=>[r.case_id,
      r.evidence_envelope_sha256===null?'Originally missing':have.has(r.case_id)?'Selected exact pin':'File required'])),
      node('p','Restore requires an empty current return population, so no current evidence is silently discarded.'));
    refresh();
  }
  const indexFile=pinnedFile('Original private evidence checkpoint index',{verify:async(v,h)=>{
    const s=snapshot();need(s.inputs,'Load the original selected private project bundle first.');
    await C.inspectCheckpointIndex(s.inputs,v,h);
    need(s.revision===snapshot().revision,'Current review changed.');
  },onLoad:(v,h)=>{restoreIndex={checkpoint:v,pin:h};restoreFiles=[];files.value='';revision++;drawRestore();},onInvalidate:clearRestore});
  files.onchange=()=>{revision++;restoreFiles=[];restoreConsent.checked=false;drawRestore();};
  selectFiles.onclick=async()=>{
    if(selectFiles.disabled)return;
    const s=snapshot(),idx=restoreIndex,ticket=++revision,chosen=Array.from(files.files);
    restoreFiles=[];restoreConsent.checked=false;busy=true;drawRestore();refresh();
    try{
      need(chosen.length===idx.checkpoint.retained_case_count,'Select every original retained case file together.');
      let total=0;const by=new Map();
      for(const f of chosen){
        total+=f.size;need(total<=C.MAX_RETAINED_BYTES,'Selected private case files exceed local budget.');
        const envelope=await readJsonFile(f);
        const row=idx.checkpoint.rows.find(r=>r.case_id===envelope.case_id);
        need(row&&row.evidence_envelope_sha256!==null&&!by.has(envelope.case_id),'Unexpected or duplicate checkpoint case file.');
        need(envelope.envelope_sha256===row.evidence_envelope_sha256,'Selected case envelope pin differs.');
        by.set(envelope.case_id,{envelope,envelopePin:row.evidence_envelope_sha256});
      }
      // Full original evidence reconstruction is done atomically during
      // restore, after the operator has seen all selected independent pins.
      if(!alive()||ticket!==revision||s.revision!==snapshot().revision||restoreIndex!==idx)return;
      restoreFiles=idx.checkpoint.rows.filter(r=>by.has(r.case_id)).map(r=>by.get(r.case_id));
      drawRestore();msg.textContent='Every required file selected; explicitly restore to recompute the original evidence.';
    }catch(_){if(alive())msg.textContent='Case file selection refused. Select all exact original checkpoint files, with no extras or duplicates.';}
    finally{busy=false;refresh();}
  };
  restore.onclick=async()=>{
    if(restore.disabled)return;
    const s=snapshot(),idx=restoreIndex,ticket=++revision,chosen=restoreFiles.slice();busy=true;refresh();
    try{
      const restored=await C.restoreEvidenceCheckpoint(s.inputs,idx.checkpoint,idx.pin,chosen,true);
      if(!alive()||ticket!==revision||s.revision!==snapshot().revision||!restoreConsent.checked)return;
      need(applyEntries(restored.entries,s.revision)===true,'Current review changed before restoration.');
      msg.textContent='Restored '+restored.entries.length+' exact private cases. Recompute the case report to continue.';
      clearRestore();
    }catch(_){if(alive())msg.textContent='Checkpoint restoration refused. No retained case population was replaced.';}
    finally{busy=false;restoreConsent.checked=false;refresh();}
  };
  const caseFile=pinnedFile('Original single private case evidence file',{verify:async(v,h)=>{
    const s=snapshot();need(s.inputs,'Load original project bundle first.');
    await C.inspectCaseEvidenceEnvelope(s.inputs,v,h);
    need(s.revision===snapshot().revision,'Current review changed.');
  },onLoad:(v,h)=>{selection={envelope:v,pin:h};revision++;importConsent.checked=false;refresh();},
    onInvalidate:()=>{selection=null;revision++;importConsent.checked=false;refresh();}});
  importCase.onclick=async()=>{
    if(importCase.disabled)return;
    const s=snapshot(),chosen=selection,ticket=++revision;busy=true;refresh();
    try{
      const restored=await C.mergeCaseEvidence(s.inputs,s.entries,chosen.envelope,chosen.pin,null,true);
      if(!alive()||ticket!==revision||s.revision!==snapshot().revision||!importConsent.checked)return;
      need(applyEntries(restored.entries,s.revision)===true,'Current review changed before import.');
      importMsg.textContent='Exact case evidence imported: '+restored.restored_case_id+'. Conflicting current returns were not replaced.';
      caseFile.clear();
    }catch(_){if(alive())importMsg.textContent='Single case import refused. An existing different return must be preserved and handled separately.';}
    finally{busy=false;importConsent.checked=false;refresh();}
  };
  const exp=box('Export private checkpoint and separate exact case files');
  exp.append(field('I explicitly prepare private evidence files for authorized local retention.',exportConsent),create,
    preparedHost,saveIndex,field('Selected private case file',exportSelect),saveCase);
  const imp=box('Restore complete exact checkpoint into empty population');
  imp.append(indexFile.host,field('Select all original private case JSON files together',files),selectFiles,restoreHost,
    field('I explicitly restore the exact original retained population into an empty current review.',restoreConsent),restore);
  const single=box('Import one independently retained exact case');
  single.append(caseFile.host,field('I explicitly import this private case without replacing different current evidence.',importConsent),importCase,importMsg);
  root.append(exp,imp,single,msg);host.append(root);refresh();
  return {refresh,clear(){disposed=true;revision++;prepared=null;restoreIndex=null;restoreFiles=[];selection=null;root.replaceChildren();}};
}
