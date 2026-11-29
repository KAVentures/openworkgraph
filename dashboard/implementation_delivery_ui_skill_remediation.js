/* Human-reviewed next-action selection and project-specific preview orders.
 * No installer runs in the browser. Returned preparation receipts remain
 * declared by the local operator; original preview files are separate.
 */
import * as R from './implementation_delivery_skill_remediation.js';
import * as F from './implementation_delivery_skill_fleet.js';
import * as C from './implementation_delivery_skill_followup.js';
import {mountMixedRemediationReview} from './implementation_delivery_ui_skill_mixed_review.js';
import {requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

const ACTION={
  not_selected:'Not selected',request_new_audit:'Request a new audit',preview_missing_install:'Prepare missing-only install preview',
  preview_version_upgrade:'Prepare exact reviewed version upgrade preview',inspect_manually:'Inspect existing local path manually',
  manual_client_evaluation:'Use separate manual client evaluation',separate_invocation_and_outcome_checks:'Continue separate invocation and outcome checks',
  defer:'Explicitly defer',
};
const REASON={
  not_a_declared_different_file:'Not a declared different file',no_retained_file_byte_match:'No retained package file-byte match',
  ambiguous_retained_file_byte_match:'Multiple retained package versions match the declared current file bytes',
  no_direct_reviewed_version_relationship:'File-byte match exists, but no direct reviewed predecessor relationship',
  unique_file_byte_match_with_direct_declared_review:'Unique matching retained file and direct declared version review',
};
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const PAGE=20;
export function mountFleetRemediation(host,{inputs,download,isCurrent=()=>true}){
  const root=section('owgNativeSkillFleetRemediation','Review exact next actions for the selected fleet',
    'Use the exact original current library, frozen scope, audit ledger and report. Different file bytes never authorize replacing an installed skill; an upgrade preview is eligible only for a unique retained predecessor byte match and direct reviewed version relationship. The local operator must recheck the complete selected project.');
  const alive=()=>!disposed&&isCurrent();
  let disposed=false,candidates=null,plan=null,busy=false,generation=0;
  const message=status('Prepare candidates from this exact current fleet review.'),load=button('Prepare exact fleet remediation candidates'),
    body=node('div'),loadConsent=check();
  function refresh(){load.disabled=busy||!alive()||!loadConsent.checked;}
  loadConsent.onchange=refresh;
  load.onclick=async()=>{
    if(load.disabled)return;
    const token=++generation;busy=true;refresh();candidates=null;plan=null;body.replaceChildren();
    try{
      const value=await R.makeRemediationCandidates(inputs,true);
      if(!alive()||token!==generation||!loadConsent.checked)return;
      candidates=value;message.textContent='Exact remediation candidate SHA-256: '+value.candidates_sha256;
      draw();
    }catch(_){if(alive())message.textContent='Remediation candidate preparation refused. Restore the exact current library, scope and original returned-audit review.';}
    finally{busy=false;loadConsent.checked=false;refresh();}
  };
  root.append(field('I explicitly inspect the exact current fleet review for candidate next actions.',loadConsent),load,message,body);host.append(root);refresh();
  function draw(){
    const basis=candidates,ticket=generation,valid=()=>alive()&&generation===ticket&&candidates===basis;
    body.replaceChildren(node('p',basis.assignment_count+' frozen assignments retained. Select only independently reviewed next actions; unselected assignments remain visible in the plan.'));
    const filter=select([['','All frozen projects'],...inputs.scope.projects.map(p=>[p.project_id,p.project_id])]),
      only=select([['all','All candidate assignments'],['attention','Requires attention or unknown'],['preview','Eligible file preparation candidates'],['selected','Selected decisions']],'attention'),
      prev=button('Previous assignment page'),next=button('Next assignment page'),listHost=node('div'),listStatus=status(''),
      reviewer=input('','Opaque overall plan reviewer ID',96),reviewPin=input('','Independent overall review SHA-256',64),
      planConsent=check(),preparePlan=button('Retain reviewed fleet remediation plan'),savePlan=button('Download minimized fleet remediation plan'),
      planHost=node('div'),planMsg=status('');
    let page=0,editRevision=0,planBusy=false;const selections=new Map();
    const key=r=>r.project_id+'|'+r.skill_name;
    function selected(r){return selections.get(key(r))||{action:'not_selected',decision_review_sha256:''};}
    function selectedRows(){return [...selections.values()].filter(d=>d.action!=='not_selected');}
    function refreshPlan(){
      const rows=selectedRows();
      preparePlan.disabled=planBusy||!valid()||!rows.length||rows.some(r=>!hex(r.decision_review_sha256))||
        !reviewer.value.trim()||!hex(reviewPin.value.trim())||!planConsent.checked;
      savePlan.disabled=planBusy||!valid()||!plan;
    }
    function changed(){editRevision++;plan=null;planConsent.checked=false;planHost.replaceChildren();planMsg.textContent='Plan inputs changed. Review the exact selected decisions again.';refreshPlan();}
    reviewer.oninput=reviewPin.oninput=changed;planConsent.onchange=refreshPlan;
    function filtered(){
      return basis.rows.filter(r=>(!filter.value||r.project_id===filter.value)&&
        (only.value==='all'||only.value==='attention'&&r.review_state!=='exact_desired_skill_bytes_present'||
         only.value==='preview'&&r.allowed_review_actions.some(a=>a.startsWith('preview_'))||only.value==='selected'&&selected(r).action!=='not_selected'));
    }
    function showRows(){
      const rows=filtered(),pages=Math.max(1,Math.ceil(rows.length/PAGE));
      page=Math.min(page,pages-1);listHost.replaceChildren();prev.disabled=page===0;next.disabled=page>=pages-1;
      listStatus.textContent='Page '+(page+1)+' / '+pages+' · '+rows.length+' filtered assignments · '+selectedRows().length+' selected decisions across all pages.';
      for(const r of rows.slice(page*PAGE,(page+1)*PAGE)){
        const d=selected(r),group=box(r.project_id+' / '+r.skill_name+' / '+r.desired_version_label),
          choose=select([['not_selected','Not selected'],...r.allowed_review_actions.map(a=>[a,ACTION[a]])],d.action),
          decisionPin=input(d.decision_review_sha256||'','Independent decision review SHA-256',64);
        const info=[['Declared review state',r.review_state],['Desired package',r.desired_package_sha256],
          ['Declared observed current file SHA-256',r.declared_current_skill_sha256||'Unknown'],['Retained version match',REASON[r.reason]]];
        if(r.unique_direct_reviewed_predecessor){
          const p=r.unique_direct_reviewed_predecessor;
          info.push(['Unique matching retained predecessor (not installed package identity)',p.version_label+' / '+p.package_sha256],
            ['Direct reviewed version record',p.direct_review_record_sha256]);
        }
        group.append(table(['Exact retained candidate','Value'],info));
        if(r.matching_retained_versions.length>1)group.append(table(['Matching retained version','Package pin'],
          r.matching_retained_versions.map(p=>[p.version_label,p.package_sha256])));
        function save(){
          if(!valid())return;
          decisionPin.disabled=choose.value==='not_selected';
          if(choose.value==='not_selected'){selections.delete(key(r));decisionPin.value='';}
          else selections.set(key(r),{project_id:r.project_id,skill_name:r.skill_name,action:choose.value,
            previous_package_sha256:choose.value==='preview_version_upgrade'?r.unique_direct_reviewed_predecessor.package_sha256:null,
            decision_review_sha256:decisionPin.value.trim()});
          changed();listStatus.textContent='Page '+(page+1)+' / '+pages+' · '+rows.length+' filtered assignments · '+selectedRows().length+' selected decisions across all pages.';
        }
        choose.onchange=()=>{decisionPin.value='';save();};decisionPin.oninput=save;decisionPin.disabled=d.action==='not_selected';
        group.append(field('Explicit next action',choose),field('Retained independent decision review SHA-256',decisionPin));
        listHost.append(group);
      }
    }
    filter.onchange=only.onchange=()=>{page=0;showRows();};prev.onclick=()=>{page--;showRows();};next.onclick=()=>{page++;showRows();};
    preparePlan.onclick=async()=>{
      if(preparePlan.disabled)return;
      const rev=editRevision;planBusy=true;refreshPlan();
      try{
        const p=await R.makeRemediationPlan(inputs,basis,basis.candidates_sha256,{reviewer_id:reviewer.value.trim(),
          review_record_sha256:reviewPin.value.trim(),decisions:selectedRows()},true);
        if(!valid()||rev!==editRevision||!planConsent.checked)return;
        plan=p;planMsg.textContent='Exact reviewed remediation plan SHA-256: '+p.plan_sha256;
        drawPlan(p);
      }catch(_){if(valid())planMsg.textContent='Reviewed plan refused. Check exact eligible actions and independent review pins.';}
      finally{planBusy=false;planConsent.checked=false;refreshPlan();}
    };
    savePlan.onclick=()=>{if(!savePlan.disabled&&plan)downloadJson(download,'owg-fleet-remediation-plan.json',plan);};
    function drawPlan(p){
      planHost.replaceChildren(table(['Selected decision','Assignments'],Object.entries(p.action_counts).map(([a,n])=>[ACTION[a]||a,n])),
        node('p',p.selected_decision_count+' selected reviewed decisions · '+p.preview_operation_count+' explicit preview operations. No actual project change or execution is authorized.'));
      const checkpointConsent=check(),saveBaseline=button('Download exact reviewed remediation follow-up baseline'),baselineMsg=status('');
      let checkpointBusy=false;
      function baselineRefresh(){saveBaseline.disabled=checkpointBusy||!valid()||plan!==p||!checkpointConsent.checked;}
      checkpointConsent.onchange=baselineRefresh;
      saveBaseline.onclick=async()=>{
        if(saveBaseline.disabled)return;
        checkpointBusy=true;baselineRefresh();
        try{
          const checkpoint=await F.makeFleetCheckpoint(inputs.scope,inputs.scopePin,inputs.ledger,inputs.ledgerPin,inputs.report,inputs.reportPin,true);
          const baseline=await C.makeFollowupBaseline(inputs.library,inputs.libraryPin,checkpoint,checkpoint.checkpoint_sha256,p,p.plan_sha256,true);
          if(!valid()||plan!==p||!checkpointConsent.checked)return;
          downloadJson(download,'owg-reviewed-remediation-followup-baseline.json',baseline);
          baselineMsg.textContent='Baseline SHA-256: '+baseline.baseline_sha256+'. Retain independently for the same frozen fleet scope. Contains sensitive project labels and hashes, not original private instruction text.';
        }catch(_){if(valid())baselineMsg.textContent='Reviewed baseline export refused. Check exact original plan and fleet scope.';}
        finally{checkpointBusy=false;checkpointConsent.checked=false;baselineRefresh();}
      };
      planHost.append(field('I explicitly retain the sensitive exact reviewed plan and its original frozen fleet checkpoint for later follow-up.',checkpointConsent),saveBaseline,baselineMsg);
      baselineRefresh();
      const projects=[...new Set(p.rows.filter(r=>r.action.startsWith('preview_')).map(r=>r.project_id))].sort();
      if(!projects.length)return;
      const group=box('Prepare one purpose-limited PRIVATE project preview order'),
        choose=select(projects.map(id=>[id,id])),consent=check(),prepare=button('Prepare selected PRIVATE remediation order'),
        save=button('Download selected PRIVATE remediation order'),result=node('div'),local=status('');
      let order=null,orderBusy=false,orderRevision=0,receiptInput=null;
      function orderRefresh(){
        const current=valid()&&plan===p&&!orderBusy;
        prepare.disabled=!current||!consent.checked||!choose.value;save.disabled=!current||!order;
      }
      function invalidateOrder(){
        orderRevision++;order=null;receiptInput?.clear();receiptInput=null;result.replaceChildren();consent.checked=false;orderRefresh();
      }
      choose.onchange=invalidateOrder;consent.onchange=orderRefresh;
      prepare.onclick=async()=>{
        if(prepare.disabled)return;
        const id=choose.value,rev=++orderRevision;orderBusy=true;order=null;result.replaceChildren();orderRefresh();
        try{
          const value=await R.makeProjectRemediationOrder(inputs,basis,basis.candidates_sha256,p,p.plan_sha256,id,true);
          if(!valid()||plan!==p||rev!==orderRevision||choose.value!==id||!consent.checked)return;
          order=value;local.textContent='Order SHA-256: '+value.order_sha256+' · Plan: '+value.plan_sha256+' · Bundle: '+value.bundle_sha256+' · Expected audit: '+value.expected_audit_sha256;
          const returned=node('div');
          result.append(table(['Exact selected skill','Preparation action','Expected current bytes','Desired package'],value.operations.map(o=>[
            o.skill_name,ACTION[o.action],o.expected_current_skill_sha256||'Declared missing',o.desired_package_sha256])),
            node('p','Operator: use python -m shared.native_skill_remediation_prepare --help with the exact order, four independent pins, existing stopped isolated project and new private preparation directory. The tool creates existing installer/upgrade previews only. No installation or upgrade occurs.'),
            node('p','Return the original preparation receipt and its independent pin for declaration review. Original preview files and installed project bytes must be checked separately.'));
          receiptInput=pinnedFile('Original operator-declared remediation preparation receipt',{
            verify:async(v,h)=>{await R.inspectPreparationReceipt(v,h,value,value.order_sha256,p.plan_sha256,value.bundle_sha256,value.expected_audit_sha256);},
            onLoad:(v,h)=>{
              if(!valid()||plan!==p||order!==value)return;
              returned.replaceChildren(node('h4','Exact declared prepared preview inventory'),table(['Selected skill','Original preview filename','Retained preview pin'],v.operations.map(o=>[
                o.skill_name,o.preview_filename,o.preview_sha256])),
                node('p','Preparation receipt SHA-256: '+h),
                node('p','Original preview files and actual project files were not independently recomputed in this browser. Review and apply only via the separate exact existing installer/version workflows.'));
              mountMixedRemediationReview(returned,{inputs:{order:value,orderPin:value.order_sha256,coordinatorPlanPin:p.plan_sha256,bundlePin:value.bundle_sha256,
                auditPin:value.expected_audit_sha256,preparation:v,preparationPin:h},download,isCurrent:()=>valid()&&plan===p&&order===value&&receiptInput?.value===v});
            },onInvalidate:()=>returned.replaceChildren()
          });
          result.append(receiptInput.host,returned);
        }catch(_){if(valid())local.textContent='Selected private preparation order refused. Check exact plan and project audit capture.';}
        finally{orderBusy=false;consent.checked=false;orderRefresh();}
      };
      save.onclick=()=>{if(!save.disabled&&order)downloadJson(download,'owg-PRIVATE-project-remediation-order.json',order);};
      group.append(field('Selected project for preparation order',choose),
        field('I explicitly retain this selected project’s PRIVATE desired and reviewed predecessor instruction material for preview only.',consent),
        prepare,save,local,result);planHost.append(group);orderRefresh();
    }
    body.append(field('Filter candidate project',filter),field('Filter candidate state',only),listStatus,prev,next,listHost,
      field('Opaque overall plan reviewer ID',reviewer),field('Retained independent overall plan review SHA-256',reviewPin),
      field('I explicitly retain these reviewed next actions; previews and decisions do not authorize deployment or execution.',planConsent),
      preparePlan,savePlan,planMsg,planHost);
    showRows();refreshPlan();
  }
  return {clear(){disposed=true;generation++;candidates=null;plan=null;root.replaceChildren();}};
}
