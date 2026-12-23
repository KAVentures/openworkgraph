/* Manual native client exercise coordinator. All selected files stay local. */
import * as m from './implementation_delivery_manual_client.js';
import * as x from './implementation_delivery_manual_exchange.js';
import {canonical,verify,seal,requireValue as need} from './implementation_delivery_study.js';
import {node,box,button,field,check,input,area,fileInput,select,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

const clone=v=>JSON.parse(canonical(v));
const MAX_INPUT=256*1024;
function short(v){return v?v.slice(0,12)+'…':'None';}
function controlPin(label){
  const n=input('','Independently retained SHA-256',64);return {host:field(label,n),get value(){return n.value.trim();},input:n};
}
function rawDownload(download,name,text){download(name,'text/plain;charset=utf-8',text);}
export function mountManualCoordinator(host,{download,transferred=null}){
  const panel=box('Private manual client exercise coordinator');
  panel.append(node('p','Prepare exact reviewed client instructions and synthetic or explicitly authorized redacted cases. Freeze the existing native shadow roster first. Save the private checkpoint and collected returns before editing inputs; changing the frozen inputs clears the current collection. This workspace never starts the client, changes settings, grants access or certifies results. Use an isolated client with tools disabled; reviewed instructions are not enforcement.'));
  const manifestFile=fileInput('.json,application/json'),instructionsFile=fileInput(),pkg=controlPin('Retained reviewed package pin'),
    rosterFile=fileInput('.json,application/json'),rosterPin=controlPin('Retained original native roster pin'),
    load=button('Validate package and existing roster'),sourceMessage=status('Load the original package manifest, exact manual instructions, and frozen roster.'),
    editor=node('div'),caseHost=node('div'),resultHost=node('div'),collectionHost=node('div');
  let original=null,profile=null,cases=[],checkpoint=null,checkpointPin=null,bundles=[],report=null,review=null,generation=0,busy=false,disposed=false;
  const confirm=check(),prepare=button('Freeze manual client exercise'),saveConfirm=check(),save=button('Download PRIVATE exercise checkpoint');
  let transferredPackage=transferred?clone(transferred):null;
  if(transferredPackage)pkg.input.value=transferredPackage.manifest.package_sha256;
  const transferNote=node('p',transferredPackage?'Exact reviewed package preview transferred locally. Select its retained roster; you may replace the transferred package by choosing original files.':'No preview transferred. Select the original package artifacts.');
  function refresh(){
    if(disposed)return;
    const valid=!!original;
    load.disabled=busy||!rosterFile.files?.[0]||!rosterPin.value||!pkg.value||
      (!transferredPackage&&(!manifestFile.files?.[0]||!instructionsFile.files?.[0]));
    prepare.disabled=busy||!valid||!confirm.checked;confirm.disabled=busy||!valid;
    save.disabled=busy||!checkpoint||!saveConfirm.checked;
    for(const n of [manifestFile,instructionsFile,pkg.input,rosterFile,rosterPin.input])n.disabled=busy;
  }
  function invalidateReport(){
    report=null;review=null;resultHost.replaceChildren();
  }
  function invalidatePlan(){
    generation++;checkpoint=null;checkpointPin=null;bundles=[];invalidateReport();
    confirm.checked=false;saveConfirm.checked=false;collectionHost.replaceChildren();refresh();
  }
  function invalidateOriginal(){
    invalidatePlan();original=null;profile=null;cases=[];editor.replaceChildren();caseHost.replaceChildren();refresh();
  }
  manifestFile.onchange=instructionsFile.onchange=()=>{
    transferredPackage=null;transferNote.textContent='Original file selection replaces the transferred package.';invalidateOriginal();
  };
  rosterFile.onchange=pkg.input.oninput=rosterPin.input.oninput=invalidateOriginal;
  confirm.onchange=saveConfirm.onchange=refresh;
  load.onclick=async()=>{
    if(load.disabled)return;
    const ticket=++generation;busy=true;refresh();
    try{
      const manifest=transferredPackage?transferredPackage.manifest:await m.readJson(manifestFile.files[0]);
      const instructions=transferredPackage?transferredPackage.instructions:(await m.readExactText(instructionsFile.files[0])).text;
      const packagePin=pkg.value,roster=await m.readJson(rosterFile.files[0]),rp=rosterPin.value;
      await m.inspectPackage(manifest,packagePin,instructions);await m.inspectRoster(roster,rp,manifest,packagePin);
      if(disposed||ticket!==generation)return;
      invalidatePlan();original={manifest,packagePin,instructions,roster,rosterPin:rp};
      profile={client:'chatgpt',declared_model:'',operator_id:'',settings_sha256:'',policy_review_sha256:'',review_rubric_sha256:''};
      cases=roster.cases.map(c=>({case_id:c.case_id,kind:'ordinary',task:'',input:'',input_classification:'synthetic'}));
      drawEditor();sourceMessage.textContent='Exact package and roster validated: '+cases.length+' planned cases.';
    }catch(_){if(!disposed&&ticket===generation){invalidateOriginal();sourceMessage.textContent='Package or roster refused. Verify the exact original manifest, manual instruction bytes, retained pins and roster lineage.';}}
    finally{if(!disposed){busy=false;refresh();}}
  };
  function bind(label,value,onChange,limit=96){
    const c=input(value,'',limit);c.oninput=()=>{onChange(c.value);invalidatePlan();};return field(label,c);
  }
  function drawEditor(){
    editor.replaceChildren();caseHost.replaceChildren();if(!original)return;
    const pr=box('Declared isolated client profile'),client=select(m.CLIENTS.map(v=>[v,v.replaceAll('_',' ')]),profile.client);
    client.onchange=()=>{profile.client=client.value;invalidatePlan();};
    pr.append(field('Existing manual AI client',client),
      bind('Declared model label',profile.declared_model,v=>profile.declared_model=v),
      bind('Opaque assigned operator ID',profile.operator_id,v=>profile.operator_id=v),
      bind('Retained exact client settings SHA-256',profile.settings_sha256,v=>profile.settings_sha256=v,64),
      bind('Retained independent client policy review SHA-256',profile.policy_review_sha256,v=>profile.policy_review_sha256=v,64),
      bind('Retained independent review rubric SHA-256',profile.review_rubric_sha256,v=>profile.review_rubric_sha256=v,64));
    editor.append(pr);
    const choice=select(cases.map(c=>[c.case_id,c.case_id]),cases[0].case_id),body=node('div'),summary=status('');
    function show(){
      body.replaceChildren();const c=cases.find(v=>v.case_id===choice.value);
      if(!c)return;
      const kind=select(m.KINDS.map(k=>[k,k.replaceAll('_',' ')]),c.kind),classification=select([['synthetic','Synthetic'],['authorized_redacted_read_only','Explicitly authorized redacted read-only']],c.input_classification),
        task=area(c.task,'Exact case task',16000),data=area(c.input,'Exact case input (untrusted data)',MAX_INPUT),
        file=fileInput(),take=button('Load original local input text'),message=status('');
      function changed(){invalidatePlan();update();}
      kind.onchange=()=>{c.kind=kind.value;changed();};classification.onchange=()=>{c.input_classification=classification.value;changed();};
      task.oninput=()=>{c.task=task.value;changed();};data.oninput=()=>{c.input=data.value;changed();};
      take.onclick=async()=>{
        if(!file.files?.[0])return;
        const selected=file.files[0],ticket=generation;
        try{
          const read=await m.readExactText(selected,MAX_INPUT);
          if(disposed||ticket!==generation||choice.value!==c.case_id||selected!==file.files?.[0])return;
          c.input=read.text;data.value=read.text;changed();message.textContent='Exact original input bytes loaded.';
        }catch(_){message.textContent='Select a bounded exact UTF-8 input artifact.';}
      };
      body.append(field('Case category',kind),field('Input classification',classification),field('Exact case task text',task),
        field('Exact untrusted case input text',data),field('Optional original input file',file),take,message);
    }
    function update(){summary.textContent=cases.filter(c=>c.task.trim()&&c.input.trim()).length+' / '+cases.length+' case tasks and inputs entered.';}
    choice.onchange=show;caseHost.append(summary,field('Frozen roster case',choice),body);show();update();
  }
  function installCheckpoint(cp,cpPin,restored){
    invalidatePlan();original={manifest:restored.inputs.manifest,packagePin:restored.inputs.packagePin,instructions:restored.inputs.instructions,
      roster:restored.inputs.roster,rosterPin:restored.inputs.rosterPin};
    profile=clone(restored.inputs.profile);cases=clone(restored.inputs.cases);
    checkpoint=cp;checkpointPin=cpPin;drawEditor();drawCollection();refresh();
  }
  prepare.onclick=async()=>{
    if(prepare.disabled)return;
    const ticket=++generation,snapshot={...clone(original),profile:clone(profile),cases:clone(cases)};
    busy=true;refresh();
    try{
      const cp=await x.makeCheckpoint(snapshot,true);
      if(disposed||ticket!==generation)return;
      checkpoint=cp;checkpointPin=cp.checkpoint_sha256;bundles=[];invalidateReport();drawCollection();
      sourceMessage.textContent='Frozen manual client exercise: '+cp.plan.exercise_sha256+'. Retain the private checkpoint and pin separately.';
    }catch(_){if(!disposed&&ticket===generation)sourceMessage.textContent='Exercise refused. Complete every original case task/input and all retained profile pins.';}
    finally{if(!disposed){busy=false;confirm.checked=false;refresh();}}
  };
  save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-PRIVATE-manual-exercise-checkpoint.json',checkpoint);};
  const restoreConsent=check(),restoreMessage=status('');
  const restoredFile=pinnedFile('Restore original PRIVATE exercise checkpoint',{
    verify:async(v,h)=>{need(restoreConsent.checked&&!busy,'Explicit replacement confirmation required.');await x.restoreCheckpoint(v,h,true);},
    onLoad:async(v,h)=>{
      const ticket=++generation;if(disposed||busy||!restoreConsent.checked)return;
      busy=true;refresh();
      try{
        const restored=await x.restoreCheckpoint(v,h,true);
        if(disposed||ticket!==generation||!restoreConsent.checked)return;
        installCheckpoint(v,h,restored);restoreMessage.textContent='Exact private exercise restored; no permission or approval restored.';
      }catch(_){restoreMessage.textContent='Private checkpoint restore refused.';}
      finally{if(!disposed){busy=false;restoreConsent.checked=false;refresh();}}
    }});
  function drawCollection(){
    collectionHost.replaceChildren();if(!checkpoint)return;
    const cp=checkpoint,cpPin=checkpointPin,plan=cp.plan;
    const work=box('Case-specific operator handoff'),selected=select(plan.cases.map(c=>[c.case_id,c.case_id]),plan.cases[0].case_id),
      handoffConsent=check(),handoff=button('Prepare selected operator work bundle'),saveWork=button('Download selected PRIVATE operator work bundle'),
      handoffMessage=status('Select only the case assigned to the authorized operator.');
    let preparedWork=null,workToken=0;
    function workRefresh(){handoff.disabled=busy||!handoffConsent.checked;saveWork.disabled=busy||!preparedWork;}
    selected.onchange=()=>{workToken++;preparedWork=null;handoffConsent.checked=false;workRefresh();};handoffConsent.onchange=workRefresh;
    handoff.onclick=async()=>{
      if(handoff.disabled||disposed||checkpoint!==cp)return;
      const ticket=++workToken;
      try{
        const value=await x.makeWorkBundle(cp,cpPin,selected.value,true);
        if(disposed||checkpoint!==cp||ticket!==workToken)return;
        preparedWork=value;handoffMessage.textContent='Selected case work bundle pin: '+value.bundle_sha256+'. Contains selected case and reviewed instructions, not other original case inputs.';
      }catch(_){handoffMessage.textContent='Case handoff refused.';}
      finally{handoffConsent.checked=false;workRefresh();}
    };
    saveWork.onclick=()=>{if(!saveWork.disabled&&checkpoint===cp)downloadJson(download,'owg-PRIVATE-'+preparedWork.work.case_id+'-work.json',preparedWork);};
    work.append(field('Exact assigned case',selected),field('I will retain and hand off only this selected case to its authorized operator.',handoffConsent),
      handoff,saveWork,handoffMessage);workRefresh();
    const returns=box('Collect exact returned operator attempts'),file=fileInput('.json,application/json'),rp=controlPin('Independently retained return bundle pin'),
      add=button('Add exact operator return'),retMessage=status('Retain all attempts including failures and retries.'),rows=node('div'),
      calculate=button('Reconcile complete planned exercise'),collectionSave=button('Download PRIVATE return collection'),collectionConsent=check();
    let returnToken=0,localBusy=false;
    function returnRefresh(){add.disabled=localBusy||!file.files?.[0]||!rp.value;calculate.disabled=localBusy;collectionSave.disabled=localBusy||!collectionConsent.checked;}
    function drawRows(){
      rows.replaceChildren(node('p',bundles.length+' retained attempt bundles. Planned cases: '+plan.cases.length+'.'));
      const t=table(['Case','Attempt','Status','Return pin','Remove'],[]),body=t.querySelector('tbody');
      for(const row of bundles){
        const r=row.bundle.receipt,tr=node('tr'),td=node('td'),remove=button('Remove');
        remove.onclick=()=>{if(localBusy||checkpoint!==cp)return;bundles=bundles.filter(v=>v!==row);invalidateReport();drawRows();};
        for(const v of [r.case_id,r.attempt_id,r.status,short(row.bundle_pin)])tr.append(node('td',v));td.append(remove);tr.append(td);body.append(tr);
      }
      rows.append(t);returnRefresh();
    }
    file.onchange=rp.input.oninput=()=>{returnToken++;returnRefresh();};collectionConsent.onchange=returnRefresh;
    add.onclick=async()=>{
      if(add.disabled||checkpoint!==cp)return;
      const ticket=++returnToken,selectedFile=file.files[0],expected=rp.value;
      localBusy=true;returnRefresh();
      try{
        const bundle=await m.readJson(selectedFile,16*1024*1024);
        const next=[...bundles,{bundle,bundle_pin:expected}];
        await x.entriesFromBundles(plan,plan.exercise_sha256,next);
        if(disposed||checkpoint!==cp||ticket!==returnToken)return;
        bundles=next;invalidateReport();file.value='';rp.input.value='';drawRows();retMessage.textContent='Exact original return retained.';
      }catch(_){retMessage.textContent='Return refused: check independent pin, exact exercise, unique attempt and retained original artifacts.';}
      finally{localBusy=false;returnRefresh();}
    };
    calculate.onclick=async()=>{
      if(calculate.disabled||checkpoint!==cp)return;
      localBusy=true;returnRefresh();
      try{
        const entries=await x.entriesFromBundles(plan,plan.exercise_sha256,bundles);
        const r=await m.reconcileExercise({plan,planPin:plan.exercise_sha256,entries,confirmed:true});
        if(disposed||checkpoint!==cp)return;
        report=r;drawReport(entries,r);
      }catch(_){retMessage.textContent='Exercise reconciliation refused.';}
      finally{localBusy=false;returnRefresh();}
    };
    collectionSave.onclick=async()=>{
      if(collectionSave.disabled||checkpoint!==cp)return;
      localBusy=true;returnRefresh();
      try{
        const collection=await x.makeCollection(cp,cpPin,bundles,true);
        if(disposed||checkpoint!==cp)return;
        downloadJson(download,'owg-PRIVATE-manual-return-collection.json',collection);
        retMessage.textContent='Private collection pin: '+collection.collection_sha256;
      }catch(_){retMessage.textContent='Collection export refused.';}
      finally{localBusy=false;collectionConsent.checked=false;returnRefresh();}
    };
    returns.append(file,rp.host,add,retMessage,rows,calculate,
      field('I explicitly authorize retaining the complete PRIVATE case and transcript collection.',collectionConsent),collectionSave);drawRows();
    collectionHost.append(work,returns);
  }
  function drawReport(entries,r){
    resultHost.replaceChildren();
    resultHost.append(node('h3','Complete declared manual exercise population'),node('p','Report pin: '+r.report_sha256),
      node('p','Returned transcript bytes are not proof that the AI received the prompt, that tools were disabled, or that the task succeeded.'),
      table(['Case','Kind','Status','Attempts','Setup declaration gaps','Reported unexpected tool activity'],r.cases.map(c=>[c.case_id,c.kind,c.status,c.attempt_count,c.setup_declaration_gap_count,c.unexpected_tool_activity_count])),
      node('p',r.setup_declaration_gap_count+' retained attempts have missing isolation/tool-disable declarations; '+r.unexpected_tool_activity_count+' reported unexpected tool activity. Review before relying on any draft.'),
      table(['Returned status','Cases'],Object.entries(r.status_counts).map(([k,v])=>[k,v])),
      node('p',r.repeated_exact_output_groups.length+' repeated exact output groups; inspect before relying on independent attempts.'));
    const reviewBox=box('Independent manual output review handoff'),reviewConsent=check(),
      prepareReview=button('Prepare independent reviewer kit'),reviewMessage=status('Completed returned outputs can be assessed independently. Unreturned and failed cases remain in the original denominator.'),
      saveKit=button('Download reviewer kit with selected original case/output text'),keyConsent=check(),saveKey=button('Download PRIVATE reviewer mapping');
    const cp=checkpoint,plan=cp.plan,planPin=plan.exercise_sha256;
    prepareReview.disabled=true;saveKit.disabled=true;saveKey.disabled=true;
    reviewConsent.onchange=()=>{prepareReview.disabled=!reviewConsent.checked;};keyConsent.onchange=()=>{saveKey.disabled=!review||!keyConsent.checked;};
    prepareReview.onclick=async()=>{
      if(prepareReview.disabled||checkpoint!==cp||report!==r)return;
      prepareReview.disabled=true;
      try{
        const {packet,key}=await m.makeReviewPacket({plan,planPin,entries,confirmed:true});
        const kit=await x.makeReviewKit({plan,planPin,entries,packet,packetPin:packet.packet_sha256,key,keyPin:key.key_sha256,confirmed:true});
        if(disposed||checkpoint!==cp||report!==r)return;
        review={packet,key,kit};saveKit.disabled=false;keyConsent.checked=false;saveKey.disabled=true;
        reviewMessage.textContent='Reviewer kit pin: '+kit.kit_sha256+' · Private mapping pin: '+key.key_sha256+'. Inspect text for identity leakage before authorized handoff.';
      }catch(_){reviewMessage.textContent='Independent review handoff refused.';}
      finally{reviewConsent.checked=false;prepareReview.disabled=true;}
    };
    saveKit.onclick=()=>{if(review&&checkpoint===cp&&report===r)downloadJson(download,'owg-manual-review-kit.json',review.kit);};
    saveKey.onclick=()=>{if(review&&keyConsent.checked&&checkpoint===cp&&report===r)downloadJson(download,'owg-PRIVATE-manual-review-key.json',review.key);};
    reviewBox.append(field('I will inspect raw case/output text for identity leakage and provide it only to an authorized independent reviewer.',reviewConsent),
      prepareReview,saveKit,field('Keep private mapping separate from the independent reviewer.',keyConsent),saveKey,reviewMessage);
    const gradeBox=box('Reconcile original independent grade return'),gradeMessage=status('Load the original independently retained kit, private mapping and grade return. The original exercise population is not changed.'),
      gradeConsent=check(),applyGrade=button('Reconcile exact independent grades'),gradeResult=node('div'),saveGrade=button('Download PRIVATE reconciled grade summary'),retainGrade=check();
    let retainedKit=null,retainedKey=null,retainedGrade=null,gradeToken=0,gradeBusy=false,reconciled=null;
    function gradeRefresh(){
      applyGrade.disabled=gradeBusy||!retainedKit||!retainedKey||!retainedGrade||!gradeConsent.checked;
      saveGrade.disabled=gradeBusy||!reconciled||!retainGrade.checked;
    }
    function clearGrade(){
      gradeToken++;reconciled=null;gradeConsent.checked=false;retainGrade.checked=false;gradeResult.replaceChildren();gradeRefresh();
    }
    const kitInput=pinnedFile('Original reviewer kit',{
      verify:x.inspectReviewKit,onLoad:(v,h)=>{retainedKit={value:v,pin:h};retainedGrade=null;clearGrade();},
      onInvalidate:()=>{retainedKit=null;retainedGrade=null;clearGrade();}
    });
    const keyInput=pinnedFile('Original PRIVATE reviewer mapping',{
      verify:async(v,h)=>{await verify(v,h,m.REVIEW_KEY,'key_sha256');},
      onLoad:(v,h)=>{retainedKey={value:v,pin:h};clearGrade();},onInvalidate:()=>{retainedKey=null;clearGrade();}
    });
    const gradeInput=pinnedFile('Original independent grade return',{
      verify:async(v,h)=>{
        need(retainedKit,'Load exact original reviewer kit first.');
        await verify(v,h,m.GRADE,'grade_sha256');
        const rebuilt=await m.makeGradeReturn(retainedKit.value.packet,retainedKit.value.packet_sha256,v.reviewer_id,v.grades,true);
        need(canonical(rebuilt)===canonical(v),'Exact original grade return differs.');
      },onLoad:(v,h)=>{retainedGrade={value:v,pin:h};clearGrade();},onInvalidate:()=>{retainedGrade=null;clearGrade();}
    });
    gradeConsent.onchange=retainGrade.onchange=gradeRefresh;
    applyGrade.onclick=async()=>{
      if(applyGrade.disabled||checkpoint!==cp||report!==r)return;
      const ticket=++gradeToken,k=retainedKit.value,key=retainedKey,g=retainedGrade;
      gradeBusy=true;gradeRefresh();
      try{
        const result=await m.reconcileGrades({plan,planPin,entries,packet:k.packet,packetPin:k.packet_sha256,key:key.value,
          keyPin:key.pin,grade:g.value,gradePin:g.pin,confirmed:true});
        if(disposed||ticket!==gradeToken||checkpoint!==cp||report!==r)return;
        const sealed=await seal('openworkgraph.native-shadow-client-grade-summary.v1',result,'summary_sha256');
        if(disposed||ticket!==gradeToken||checkpoint!==cp||report!==r)return;
        reconciled=sealed;
        gradeResult.replaceChildren(node('p',result.completed_review_item_count+' original completed attempts independently graded or left unresolved; '+result.planned_case_count+' planned cases remain in the exercise denominator.'),
          table(['Case','Attempt','Declared grade'],result.rows.map(row=>[row.case_id,row.attempt_id,row.declared_grade])),
          node('p','Summary pin: '+reconciled.summary_sha256));
        gradeMessage.textContent='Original independent grades reconciled. No actual task success, invocation, or deployment is certified.';
      }catch(_){gradeMessage.textContent='Grade reconciliation refused. Check exact original return inventory, reviewer kit, private mapping and independent grade lineage.';}
      finally{gradeBusy=false;gradeConsent.checked=false;gradeRefresh();}
    };
    saveGrade.onclick=()=>{if(!saveGrade.disabled&&checkpoint===cp&&report===r)downloadJson(download,'owg-PRIVATE-manual-grade-summary.json',reconciled);};
    gradeBox.append(kitInput.host,keyInput.host,gradeInput.host,field('I explicitly reconcile these exact independent grades without changing the existing exercise.',gradeConsent),
      applyGrade,gradeMessage,gradeResult,field('I authorize retention of the PRIVATE reconciled summary.',retainGrade),saveGrade);
    gradeRefresh();
    resultHost.append(reviewBox,gradeBox);
  }
  const collectionRestoreConsent=check(),collectionRestore=pinnedFile('Restore original PRIVATE complete return collection',{
    verify:async(v,h)=>{need(collectionRestoreConsent.checked&&!busy,'Explicit collection replacement confirmation required.');await x.restoreCollection(v,h,true);},
    onLoad:async(v,h)=>{
      const ticket=++generation;if(disposed||busy||!collectionRestoreConsent.checked)return;
      busy=true;refresh();
      try{
        const restored=await x.restoreCollection(v,h,true);
        const src=await x.restoreCheckpoint(restored.checkpoint,restored.checkpointPin,true);
        if(disposed||ticket!==generation||!collectionRestoreConsent.checked)return;
        installCheckpoint(restored.checkpoint,restored.checkpointPin,src);
        bundles=restored.bundles;drawCollection();report=restored.report;
        const entries=await x.entriesFromBundles(restored.plan,restored.plan.exercise_sha256,bundles);
        if(!disposed&&checkpoint===restored.checkpoint)drawReport(entries,report);
      }catch(_){restoreMessage.textContent='Private collection restore refused.';}
      finally{if(!disposed){busy=false;collectionRestoreConsent.checked=false;refresh();}}
    }});
  panel.append(transferNote,field('Original reviewed package manifest',manifestFile),field('Exact CHATGPT_INSTRUCTIONS.md',instructionsFile),pkg.host,
    field('Original frozen native shadow roster',rosterFile),rosterPin.host,load,sourceMessage,editor,caseHost,
    field('I explicitly freeze the complete existing case population and isolated client profile, replacing any current return collection.',confirm),prepare,
    field('I explicitly authorize retaining this PRIVATE exercise checkpoint.',saveConfirm),save,
    field('Replace the current workspace with the exact selected private exercise checkpoint.',restoreConsent),restoredFile.host,
    field('Replace the current workspace with the exact selected private return collection.',collectionRestoreConsent),collectionRestore.host,restoreMessage,
    collectionHost,resultHost);
  host.append(panel);refresh();
  return {clear(){disposed=true;generation++;original=null;profile=null;cases=[];checkpoint=null;checkpointPin=null;bundles=[];report=null;review=null;
    restoredFile.clear();collectionRestore.clear();editor.replaceChildren();caseHost.replaceChildren();collectionHost.replaceChildren();resultHost.replaceChildren();}};
}
