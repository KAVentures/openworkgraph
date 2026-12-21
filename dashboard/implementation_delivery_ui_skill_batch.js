/* Local operator-returned batch preview and journal inspection workflow.
 * Does not invoke the installer; all filesystem work happens outside OWG.
 */
import * as C from './implementation_delivery_skill_batch.js';
import * as B from './implementation_delivery_skill_bundle.js';
import {verify,requireValue as need} from './implementation_delivery_study.js';
import {readJsonFile} from './implementation_delivery_operator.js';
import {node,section,box,button,field,check,fileInput,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

export function mountBatchInstallReview(host,{bundle,bundlePin,handoffPin,download,isCurrent=()=>true}){
  const root=section('owgNativeBatchInstallReview','Review missing-only batch installation plan and returned journal',
    'The offline operator can install several exact missing skills in a stopped isolated Claude Code project. Existing or modified skill directories are excluded. This dashboard reviews local returned artifacts only; it never installs, invokes, or approves deployment.');
  const alive=()=>!disposed&&isCurrent();
  let disposed=false,plan=null,planPin=null,revision=0;
  const body=node('div'),message=status('Generate a missing-only preview using the original selected project bundle and independently retained pins.');
  const commands=box('Operator steps outside OWG');
  commands.append(node('p','Use python -m shared.native_skill_batch_install new-operation-id to generate a fresh opaque operation ID.'),
    node('p','Run preview with the exact original bundle, bundle/handoff/intake pins, existing isolated project, operation ID and explicitly selected package pins (or --all-missing).'),
    node('p','Review the exact plan below. Retain the independent plan pin, stop the client and other writers, then use apply with the exact plan, fresh private journal path and explicit isolated/stopped/exact-install confirmations.'),
    node('p','After success or interruption, run inspect-journal against the exact retained plan and journal; include the independent batch receipt pin only when it exists. No automatic recovery or rollback is performed.'),
    node('p','See NATIVE_SKILL_BATCH_INSTALL.md or python -m shared.native_skill_batch_install --help for the exact CLI arguments.'));
  root.append(commands);
  const original=pinnedFile('Original operator-declared missing-only installation preview',{
    verify:async(v,h)=>{await C.inspectBatchPlan(v,h,bundle,bundlePin,handoffPin);},
    onLoad:(v,h)=>{if(!alive())return;invalidate();plan=v;planPin=h;draw();message.textContent='Exact returned missing-only preview matches the selected project bundle. Declared directory absence is not independently observed in the browser.';},
    onInvalidate:invalidate
  });
  function invalidate(){revision++;plan=null;planPin=null;body.replaceChildren();message.textContent='Select and validate the original local batch preview.';}
  root.append(original.host,message,body);host.append(root);
  function draw(){
    const snapshot=plan,pp=planPin,ticket=revision;
    const valid=()=>alive()&&plan===snapshot&&revision===ticket;
    body.replaceChildren(node('h3','Exact declared missing-only installation preview'),
      table(['Scope','Retained value'],[['Project',snapshot.project_id],['Operation ID',snapshot.operation_id],['Plan SHA-256',pp],
        ['Preflight audit SHA-256',snapshot.preflight_audit.audit_sha256],['Selection mode',snapshot.selection_mode]]),
      table(['Selected exact skill','Desired file pin','Action'],snapshot.operations.map(r=>[r.skill_name,r.desired_skill_sha256,r.action])),
      node('p',snapshot.operations.length+' planned missing-only installs; '+snapshot.other_selected_package_count+' other selected project skills are not to be changed.'));
    const selected=new Set(snapshot.selected_package_sha256s),candidates=new Set(snapshot.candidate_package_sha256s);
    body.append(table(['Complete selected bundle preflight','Declared current state','Planned disposition'],snapshot.preflight_audit.rows.map(r=>[
      r.skill_name,r.state,selected.has(r.package_sha256)?'Selected missing-only install':candidates.has(r.package_sha256)?'Absent candidate not selected':
        r.state==='missing_skill'?'Missing file, but not declared absent directory candidate':'Leave existing or unsafe path unchanged'
    ])),node('p','The offline apply command rechecks the full selected population and exact absent target directories before any skill write. This preview does not authorize an install.'));
    const reviewBox=box('Reconcile returned local batch journal'),local=status('The complete planned installation denominator remains visible even if an operation was interrupted.'),
      result=node('div'),confirm=check(),prepare=button('Reconcile exact returned batch journal'),save=button('Download declared batch installation review');
    let journal=null,journalPin=null,currentAudit=null,currentAuditPin=null,
      staged=null,stagedPin=null,post=null,postPin=null,receipt=null,receiptPin=null,individuals=null,review=null,token=0,busy=false;
    const completionMode=check(),currentMode=check();
    function changed(){
      token++;review=null;confirm.checked=false;result.replaceChildren();refresh();
    }
    function refresh(){
      prepare.disabled=busy||!journal||!confirm.checked||
        (completionMode.checked&&(!staged||!post||!receipt||!individuals))||
        (currentMode.checked&&!currentAudit);
      save.disabled=busy||!review;
    }
    const journalInput=pinnedFile('Original operator-declared batch journal inspection',{
      verify:async(v,h)=>{await C.inspectBatchJournal({plan:snapshot,planPin:pp,bundle,bundlePin,handoffPin,journal:v,journalPin:h});},
      onLoad:(v,h)=>{if(valid()){journal=v;journalPin=h;changed();}},onInvalidate:()=>{journal=null;journalPin=null;changed();}
    });
    const currentInput=pinnedFile('Optional original current project file audit',{
      verify:async(v,h)=>{await B.inspectDeclaredProjectAudit(v,h,bundle,bundlePin,handoffPin);},
      onLoad:(v,h)=>{if(valid()){currentAudit=v;currentAuditPin=h;changed();}},
      onInvalidate:()=>{currentAudit=null;currentAuditPin=null;changed();}
    });
    const stageInput=pinnedFile('Original private staged inventory document',{
      verify:async(v,h)=>{await verify(v,h,C.STAGED,'staged_sha256');need(v.plan_sha256===pp,'Staged inventory belongs to another plan.');},
      onLoad:(v,h)=>{if(valid()){staged=v;stagedPin=h;changed();}},
      onInvalidate:()=>{staged=null;stagedPin=null;changed();}
    });
    const postInput=pinnedFile('Original retained post-install project file audit',{
      verify:async(v,h)=>{await B.inspectDeclaredProjectAudit(v,h,bundle,bundlePin,handoffPin);},
      onLoad:(v,h)=>{if(valid()){post=v;postPin=h;changed();}},
      onInvalidate:()=>{post=null;postPin=null;changed();}
    });
    const completionInput=pinnedFile('Original retained batch completion receipt',{
      verify:async(v,h)=>{await verify(v,h,C.COMPLETE,'batch_receipt_sha256');need(v.plan_sha256===pp,'Completion receipt belongs to another plan.');},
      onLoad:(v,h)=>{if(valid()){receipt=v;receiptPin=h;changed();}},
      onInvalidate:()=>{receipt=null;receiptPin=null;changed();}
    });
    const individualFile=fileInput('.json,application/json'),loadIndividual=button('Load exact individual installation receipts'),individualMessage=status('Select every original individual receipt from the journal receipts directory.');
    individualFile.multiple=true;
    individualFile.onchange=()=>{individuals=null;changed();individualMessage.textContent='Individual receipt selection changed.';};
    loadIndividual.onclick=async()=>{
      if(!valid()||busy)return;
      const files=Array.from(individualFile.files||[]),at=++token;
      individuals=null;review=null;confirm.checked=false;result.replaceChildren();busy=true;refresh();
      try{
        need(files.length===snapshot.operations.length&&files.every(f=>f.size>0&&f.size<=256*1024),'Select every original individual installation receipt.');
        const values=[];for(const f of files)values.push(await readJsonFile(f,256*1024));
        if(!valid()||at!==token)return;
        need(values.every(r=>r.format===C.INDIVIDUAL),'Unexpected individual receipt format.');
        individuals=values;individualMessage.textContent=values.length+' original individual receipt documents loaded; exact lineage will be reconciled with the retained batch receipt.';
      }catch(_){if(at===token)individualMessage.textContent='Individual receipt files refused. Select the complete original planned population.';}
      finally{if(valid()){busy=false;refresh();}}
    };
    const completion=section('owgNativeBatchCompleteArtifacts','Optional complete historical batch receipt set',
      'If a final receipt exists, supply the original staged inventory, all individual install receipts, original post-install audit and exact final receipt. The browser independently recomputes their retained structure and pins against the exact plan and original bundle, not the live filesystem.');
    completion.append(stageInput.host,field('Original individual installation receipt files',individualFile),loadIndividual,individualMessage,
      postInput.host,completionInput.host);
    completionMode.onchange=()=>{completion.open=completionMode.checked;changed();};
    currentMode.onchange=changed;confirm.onchange=refresh;
    prepare.onclick=async()=>{
      if(prepare.disabled||!valid())return;
      const at=++token,inputs={plan:snapshot,planPin:pp,bundle,bundlePin,handoffPin,journal,journalPin,confirmed:true,
        currentAudit:currentMode.checked?currentAudit:null,currentAuditPin:currentMode.checked?currentAuditPin:null,
        completion:completionMode.checked?{staged,stagedPin,individualReceipts:individuals,postAudit:post,postAuditPin:postPin,receipt,receiptPin}:null};
      busy=true;review=null;refresh();
      try{
        const value=await C.reconcileBatch(inputs);
        if(!valid()||at!==token||!confirm.checked)return;
        review=value;
        result.replaceChildren(node('h4','Declared batch installation review'),
          table(['Exact planned skill','Retained private stage','Retained individual receipt','Declared current file state'],
            value.rows.map(r=>[r.skill_name,r.stage_status,r.individual_receipt_status,r.current_file_state])),
          table(['Retained declared result','Count'],[['Planned missing installs',value.planned_install_count],
            ['Exact declared private stages',value.exact_declared_stage_count],['Exact declared individual receipts',value.exact_declared_individual_receipt_count],
            ['Declared current exact files',value.current_declared_exact_file_count],['Remaining declared attention',value.remaining_declared_current_attention_count]]),
          node('p',value.original_completion_artifact_set_verified?'Exact original complete historical artifact set independently recomputed.':'No complete original historical receipt set independently recomputed.'),
          node('p',value.original_current_audit_artifact_matched?'Original returned current audit artifact matches the journal.':'Current state is declared by the returned journal only.'),
          node('p','Review SHA-256: '+value.review_sha256),
          node('p','Original project files were not independently read by the browser. Actual client discovery, isolation, permissions, invocation, deployment and business outcome remain unverified.'));
        local.textContent='Exact operator-declared batch review reconciled. A historical receipt and current file state remain separate.';
      }catch(_){if(at===token)local.textContent='Batch review refused. Check original bundle, plan, exact receipt population, current audit and independently retained pins.';}
      finally{if(valid()){busy=false;confirm.checked=false;refresh();}}
    };
    save.onclick=()=>{if(!save.disabled&&valid()&&review)downloadJson(download,'owg-native-batch-install-review.json',review);};
    reviewBox.append(journalInput.host,field('Also independently match the original returned current audit artifact.',currentMode),currentInput.host,
      field('Also recompute the complete original historical completion artifact set.',completionMode),completion,
      field('I explicitly reconcile the exact operator-returned batch artifacts without approving execution.',confirm),prepare,local,result,save);
    body.append(reviewBox);refresh();
  }
  return {clear(){disposed=true;invalidate();original.clear();root.replaceChildren();}};
}
