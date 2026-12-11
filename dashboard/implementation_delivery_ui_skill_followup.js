/* Reconcile an earlier reviewed remediation plan with newly returned audits.
 * The current review is fixed by the parent fleet view. No project filesystem,
 * installer, provider or external model is accessed by this dashboard.
 */
import * as C from './implementation_delivery_skill_followup.js';
import * as F from './implementation_delivery_skill_fleet.js';
import * as R from './implementation_delivery_skill_remediation.js';
import {mountMixedRemediationReview} from './implementation_delivery_ui_skill_mixed_review.js';
import {mountMixedFleetReview} from './implementation_delivery_ui_skill_mixed_fleet.js';
import {requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const LABEL={
  not_selected:'Not selected',deferred:'Deferred by original plan',no_new_capture:'No new returned capture',
  capture_not_strictly_after_review:'Capture does not strictly follow baseline review',
  project_binding_changed:'Declared local project binding changed',new_capture_stale:'New capture is stale',
  new_exact_desired_file:'Fresh declared exact desired file',new_missing_file:'Fresh declared missing file',
  new_different_file:'Fresh declared different file',new_unexpected_contents:'Fresh declared unexpected contents',
  new_unsafe_path:'Fresh declared unsafe path',unsupported_file_audit:'File audit unsupported',
  await_fresh_audit:'Await a fresh applicable audit',fresh_audit_returned:'Fresh requested audit returned',
  review_file_match_separately:'Review declared file match; execution not established',
  file_discrepancy_remains:'Declared file discrepancy remains',manual_inspection_required:'Manual inspection still requires review',
  manual_evaluation_not_established:'Manual client evaluation not established',
  invocation_and_outcome_not_established:'Invocation and business outcome not established',
  not_applicable:'Not applicable',no_returned_preparation:'No original preparation receipt returned',
  declared_preparation_returned:'Declared preparation receipt matched',
  retain_open:'Retain review task open',request_independent_verification:'Request independent verification',
  defer_with_review:'Defer with independent review',close_review_task_only:'Close administrative review task only',
  no_disposition:'No human disposition',
};
const label=v=>LABEL[v]||v;
const choices=['retain_open','request_independent_verification','defer_with_review','close_review_task_only'];
const PAGE=20;
export function mountSkillFollowup(host,{inputs,download,isCurrent=()=>true}){
  const root=section('owgNativeSkillFollowup','Reconcile an earlier remediation plan with later fleet audits',
    'Import the original reviewed baseline from the same frozen library and assignment scope. The current review must extend its exact return history. A new file match is not proof of installation, execution, or business success. Independently reviewed administrative task dispositions are tracked separately.');
  let disposed=false,baseline=null,baselinePin=null,following=null,revision=0,result=null,dispositions=null;
  const alive=()=>!disposed&&isCurrent()&&root.isConnected;
  const preparations=new Map(),body=node('div'),msg=status('Select the original exported remediation follow-up baseline and its independent pin.');
  function clearBaseline(){revision++;baseline=null;baselinePin=null;following=null;preparations.clear();result=null;dispositions=null;body.replaceChildren();}
  const original=pinnedFile('Original reviewed remediation follow-up baseline',{
    verify:async(v,h)=>{
      need(alive(),'Original current fleet review changed.');
      await C.inspectFollowupBaseline(v,h,inputs.library,inputs.libraryPin);
      need(v.scope_sha256===inputs.scopePin,'Earlier plan belongs to a different frozen assignment scope.');
    },
    onLoad:async(v,h)=>{
      clearBaseline();const ticket=revision;
      const cp=await F.makeFleetCheckpoint(inputs.scope,inputs.scopePin,inputs.ledger,inputs.ledgerPin,inputs.report,inputs.reportPin,true);
      if(!alive()||ticket!==revision)return;
      baseline=v;baselinePin=h;following=cp;draw();
    },onInvalidate:clearBaseline
  });
  root.append(node('p','Current review UTC: '+utcLabel(inputs.report.declared_review_minute)+' · Current exact report pin: '+inputs.reportPin),
    original.host,msg,body);host.append(root);
  function draw(){
    const b=baseline,bp=baselinePin,cp=following,valid=()=>alive()&&baseline===b&&following===cp;
    const plan=b.original_plan,baselineProjectIds=[...new Set(plan.rows.filter(r=>r.action.startsWith('preview_')).map(r=>r.project_id))].sort();
    const receiptHost=node('div'),reportHost=node('div'),dispositionHost=node('div'),consent=check(),
      compute=button('Reconcile exact remediation follow-up'),save=button('Download minimized remediation follow-up report'),
      local=status('Original preparation receipts are optional. Missing receipts remain explicitly missing.');
    let receiptRevision=0,busy=false;
    function refresh(){
      compute.disabled=busy||!valid()||!consent.checked;
      save.disabled=busy||!valid()||!result;
    }
    function changed(){
      revision++;receiptRevision++;result=null;dispositions=null;consent.checked=false;reportHost.replaceChildren();dispositionHost.replaceChildren();refresh();
    }
    const before=b.original_checkpoint,originalInputs={library:inputs.library,libraryPin:inputs.libraryPin,
      scope:before.scope,scopePin:before.scope_sha256,ledger:before.ledger,ledgerPin:before.ledger_sha256,
      report:before.report,reportPin:before.report_sha256};
    for(const id of baselineProjectIds){
      const mixedHost=node('div');let selectedOrder=null;
      const entry=pinnedFile('Original preparation receipt / '+id,{
        verify:async(v,h)=>{
          need(valid(),'Original reviewed baseline changed.');
          const candidates=await R.makeRemediationCandidates(originalInputs,true);
          const order=await R.makeProjectRemediationOrder(originalInputs,candidates,candidates.candidates_sha256,plan,b.plan_sha256,id,true);
          await R.inspectPreparationReceipt(v,h,order,order.order_sha256,b.plan_sha256,order.bundle_sha256,order.expected_audit_sha256);
          selectedOrder=order;
        },
        onLoad:(v,h)=>{if(valid()&&selectedOrder){preparations.set(id,{project_id:id,receipt:v,receiptPin:h});changed();mixedHost.replaceChildren();
          const order=selectedOrder;
          mountMixedRemediationReview(mixedHost,{inputs:{order,orderPin:order.order_sha256,coordinatorPlanPin:b.plan_sha256,bundlePin:order.bundle_sha256,
            auditPin:order.expected_audit_sha256,preparation:v,preparationPin:h},download,isCurrent:()=>valid()&&preparations.get(id)?.receipt===v});}},
        onInvalidate:()=>{selectedOrder=null;mixedHost.replaceChildren();if(valid()){preparations.delete(id);changed();}}
      });
      receiptHost.append(entry.host,mixedHost);
    }
    if(!baselineProjectIds.length)receiptHost.append(node('p','The reviewed baseline contains no file preparation operations.'));
    const getReviewInputs=()=>({library:inputs.library,libraryPin:inputs.libraryPin,baseline:b,baselinePin:bp,
      following:cp,followingPin:cp.checkpoint_sha256,preparations:[...preparations.values()]});
    body.replaceChildren(table(['Retained scope','Value'],[['Baseline SHA-256',bp],['Original plan SHA-256',b.plan_sha256],
      ['Baseline declared review UTC',utcLabel(b.baseline_review_minute)],['Following declared review UTC',utcLabel(cp.report.declared_review_minute)],
      ['Original selected decisions',plan.selected_decision_count],['Original file preview operations',plan.preview_operation_count],
      ['Complete assignment denominator',plan.assignment_count]]),receiptHost,
      field('I explicitly compare the same frozen reviewed assignment population against the current exact returned audit history.',consent),
      compute,local,reportHost,save,dispositionHost);
    mountMixedFleetReview(body,{inputs:{...getReviewInputs(),preparations:[]},download,isCurrent:valid});
    consent.onchange=refresh;
    compute.onclick=async()=>{
      if(compute.disabled)return;
      const ticket=revision,rr=receiptRevision,reviewInputs=getReviewInputs();
      busy=true;result=null;dispositions=null;reportHost.replaceChildren();dispositionHost.replaceChildren();refresh();
      try{
        const r=await C.reviewFollowup(reviewInputs,true);
        if(!valid()||ticket!==revision||rr!==receiptRevision||!consent.checked)return;
        result=r;showReport(r,reviewInputs);local.textContent='Exact returned remediation follow-up recomputed. Review tasks and actual execution remain separate.';
      }catch(_){if(valid())local.textContent='Follow-up refused. Check same frozen scope, append-only return history, original reviewed plan, chronological review time and selected preparation receipts.';}
      finally{busy=false;consent.checked=false;refresh();}
    };
    save.onclick=()=>{if(!save.disabled&&result)downloadJson(download,'owg-remediation-followup-report.json',result);};
    function showReport(r,reviewInputs){
      reportHost.replaceChildren(node('h4','Complete reviewed follow-up population'),
        node('p',r.preview_with_new_exact_file_count+' / '+r.preview_operation_count+' reviewed file preview operations have a new nonstale declared exact file match. '+r.preview_with_returned_preparation_count+' have a matched returned preparation receipt. Neither establishes an applied operation.'),
        table(['Declared observation','Assignments'],Object.entries(r.observation_counts).map(([k,v])=>[label(k),v])),
        table(['Review task state','Assignments'],Object.entries(r.task_counts).map(([k,v])=>[label(k),v])),
        node('p','Follow-up SHA-256: '+r.followup_sha256),
        node('p','A changed directory binding, same-minute capture or stale observation cannot establish an applicable later file match. The browser does not read the original project files.'));
      const project=select([['','All frozen projects'],...before.scope.projects.map(p=>[p.project_id,p.project_id])]),
        filter=select([['selected','Selected decisions'],['all','All assignments'],['file','Preview operations with fresh exact file match'],['attention','Selected decisions with other or unknown state']],'selected'),
        prev=button('Previous follow-up page'),next=button('Next follow-up page'),results=node('div');
      let page=0;
      function drawRows(){
        const rows=r.rows.filter(x=>(!project.value||x.project_id===project.value)&&
          (filter.value==='all'||filter.value==='selected'&&x.selected_action!=='not_selected'||
           filter.value==='file'&&x.selected_action.startsWith('preview_')&&x.observation_state==='new_exact_desired_file'||
           filter.value==='attention'&&x.selected_action!=='not_selected'&&x.task_state!=='review_file_match_separately'));
        const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
        results.replaceChildren(node('p','Page '+(page+1)+' / '+pages+' · '+rows.length+' filtered of '+r.assignment_count+' frozen assignments.'),
          table(['Project / skill','Original reviewed action','Later observation','Preparation evidence','Review task'],
            rows.slice(page*PAGE,(page+1)*PAGE).map(x=>[x.project_id+' / '+x.skill_name,x.selected_action,label(x.observation_state),
              label(x.preparation_state),label(x.task_state)])));
      }
      project.onchange=filter.onchange=()=>{page=0;drawRows();};prev.onclick=()=>{page--;drawRows();};next.onclick=()=>{page++;drawRows();};
      reportHost.append(field('Filter follow-up project',project),field('Filter follow-up population',filter),prev,next,results);drawRows();
      drawDispositions(r,reviewInputs);
    }
    function drawDispositions(r,reviewInputs){
      const holder=box('Independently reviewed administrative dispositions'),selection=select(r.rows.filter(x=>x.selected_action!=='not_selected')
        .map(x=>[x.project_id+'|'+x.skill_name,x.project_id+' / '+x.skill_name])),
        detail=node('div'),choose=select(choices.map(k=>[k,label(k)])),decisionPin=input('','Independent decision review SHA-256',64),
        retain=button('Retain selected review task disposition'),remove=button('Remove selected draft disposition'),listHost=node('div'),
        reviewer=input('','Opaque reviewer ID',96),reviewPin=input('','Independent overall review SHA-256',64),approved=check(),
        make=button('Finalize administrative review dispositions'),saveDoc=button('Download administrative review dispositions'),message=status('');
      let token=0,working=false;const decisions=new Map();
      const current=()=>valid()&&result===r;
      function refreshDoc(){
        retain.disabled=working||!current()||!selection.value||!hex(decisionPin.value.trim());
        remove.disabled=working||!current()||!decisions.has(selection.value);
        make.disabled=working||!current()||!decisions.size||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!approved.checked;
        saveDoc.disabled=working||!current()||!dispositions;
      }
      function invalidate(){token++;dispositions=null;approved.checked=false;refreshDoc();}
      function selectRow(){
        const row=r.rows.find(x=>x.project_id+'|'+x.skill_name===selection.value),d=decisions.get(selection.value);
        detail.replaceChildren();
        if(row)detail.append(table(['Original reviewed task','Value'],[['Selected action',row.selected_action],['Later observation',label(row.observation_state)],
          ['Review task state',label(row.task_state)],['Desired package',row.desired_package_sha256]]));
        choose.value=d?.disposition||choices[0];decisionPin.value=d?.decision_review_sha256||'';refreshDoc();
      }
      function drawList(){
        listHost.replaceChildren(node('p',decisions.size+' selected administrative dispositions of '+r.selected_decision_count+' reviewed tasks.'),
          table(['Project / skill','Draft disposition'],[...decisions.values()].map(d=>[d.project_id+' / '+d.skill_name,label(d.disposition)])));
        refreshDoc();
      }
      selection.onchange=selectRow;choose.onchange=()=>{decisionPin.value='';refreshDoc();};decisionPin.oninput=refreshDoc;
      reviewer.oninput=reviewPin.oninput=invalidate;approved.onchange=refreshDoc;
      retain.onclick=()=>{
        if(retain.disabled)return;
        const row=r.rows.find(x=>x.project_id+'|'+x.skill_name===selection.value);
        decisions.set(selection.value,{project_id:row.project_id,skill_name:row.skill_name,disposition:choose.value,decision_review_sha256:decisionPin.value.trim()});
        invalidate();drawList();
      };
      remove.onclick=()=>{if(!remove.disabled){decisions.delete(selection.value);invalidate();selectRow();drawList();}};
      make.onclick=async()=>{
        if(make.disabled)return;
        const t=token;working=true;refreshDoc();
        try{
          const d=await C.makeDispositions(reviewInputs,r,r.followup_sha256,{reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),decisions:[...decisions.values()]},true);
          if(!current()||token!==t||!approved.checked)return;
          dispositions=d;message.textContent='Administrative disposition SHA-256: '+d.dispositions_sha256+'. Closing a review task does not certify remediation, invocation, authorization or outcome.';
        }catch(_){if(current())message.textContent='Disposition refused. Check selected reviewed task population and independent review pins.';}
        finally{working=false;approved.checked=false;refreshDoc();}
      };
      saveDoc.onclick=()=>{if(!saveDoc.disabled&&dispositions)downloadJson(download,'owg-remediation-review-dispositions.json',dispositions);};
      holder.append(node('p','These are explicit human review dispositions only. Closing a review task does not mark a workflow deployed or successful.'),
        field('Selected original review task',selection),detail,field('Administrative disposition',choose),field('Independent decision review SHA-256',decisionPin),
        retain,remove,listHost,field('Opaque reviewer ID',reviewer),field('Independent overall review SHA-256',reviewPin),
        field('I explicitly retain these administrative review dispositions only, without certifying any action or outcome.',approved),make,message,saveDoc);
      dispositionHost.replaceChildren(holder);selectRow();drawList();
    }
    refresh();
  }
  return {clear(){disposed=true;clearBaseline();original.clear();root.replaceChildren();}};
}
