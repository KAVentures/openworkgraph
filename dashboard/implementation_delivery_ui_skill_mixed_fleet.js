/* Local fleet-level mixed return history and shadow-design worklist.
 * No installer, external model, or project filesystem is accessed here.
 */
import * as M from './implementation_delivery_skill_mixed_fleet.js';
import * as J from './implementation_delivery_skill_mixed_review.js';
import {mountShadowCaseRoster} from './implementation_delivery_ui_skill_shadow_roster.js';
import {mountPortfolioScopeExport} from './implementation_delivery_ui_skill_portfolio.js';
import {requireValue as need,verify,equal} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const PAGE=20;
const title=v=>String(v??'Unknown').replaceAll('_',' ');
function utcMinute(value){
  need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value),'Enter a declared UTC minute.');
  const ms=Date.parse(value+'Z');
  need(Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,16)===value,'Invalid declared UTC minute.');
  return ms/60000;
}
function utcInput(value){const n=node('input');n.type='datetime-local';n.step='60';n.value=new Date(value*60000).toISOString().slice(0,16);return n;}
function latestFor(ledger,project){return ledger?.returns.filter(r=>r.project_id===project).at(-1);}
function prefix(a,b){return a.returns.length<=b.returns.length&&a.returns.every((r,i)=>equal(r,b.returns[i]));}
export function mountMixedFleetReview(host,{inputs,download,isCurrent=()=>true}){
  const root=section('owgNativeMixedFleetReview','Retain mixed remediation returns across the fleet',
    'Recompute original minimized journals across the same reviewed project population, track superseding returns, and compare the latest returned audit against the following fleet audit. An eligible shadow-design handoff is not an approval to execute.');
  const projects=[...new Set(inputs.baseline.original_plan.rows.filter(r=>r.action.startsWith('preview_')).map(r=>r.project_id))].sort();
  const alive=()=>!disposed&&isCurrent()&&root.isConnected;
  let disposed=false,ledger=null,report=null,busy=false,revision=0,raw=null,rawPin=null;
  const message=status('Initialize an empty ledger or restore the independently retained original history.'),
    active=node('div'),reportHost=node('div'),historyHost=node('div'),initialize=button('Initialize empty mixed return ledger'),
    initConsent=check(),saveLedger=button('Download sensitive mixed fleet return ledger'),
    restoreConsent=check(),computeConsent=check(),compute=button('Recompute complete mixed fleet review'),
    saveReport=button('Download minimized mixed fleet review'),reviewMsg=status('');
  const selected=select(projects.map(p=>[p,p])),received=utcInput(inputs.following.report.declared_review_minute),
    planPin=input('','Independently retained mixed preview SHA-256',64),prepPin=input('','Independently retained preparation SHA-256',64),
    finalPin=input('','Optional independent final receipt SHA-256',64),appendConsent=check(),
    append=button('Retain exact mixed return'),priorMessage=status('');
  function invalidateReport(){revision++;report=null;computeConsent.checked=false;reportHost.replaceChildren();reviewMsg.textContent='Review inputs changed; recompute the complete population.';}
  function invalidateRaw(){revision++;raw=null;rawPin=null;appendConsent.checked=false;refresh();}
  function latest(){return latestFor(ledger,selected.value);}
  function refresh(){
    const current=alive()&&!busy;
    initialize.disabled=!current||!!ledger||!initConsent.checked;
    saveLedger.disabled=!current||!ledger;
    append.disabled=!current||!ledger||!raw||!selected.value||raw.project_id!==selected.value||!hex(planPin.value.trim())||
      !hex(prepPin.value.trim())||!!finalPin.value.trim()&&!hex(finalPin.value.trim())||!appendConsent.checked;
    compute.disabled=!current||!ledger||!computeConsent.checked;
    saveReport.disabled=!current||!report;
    priorMessage.textContent=latest()?'Supersedes current project return '+latest().return_sha256+' (declared received '+utcLabel(latest().declared_received_minute)+').':
      'No previously retained mixed return for this selected project.';
  }
  function retainLedger(value){
    ledger=value;invalidateReport();appendConsent.checked=false;drawHistory();refresh();
    message.textContent='Exact mixed ledger SHA-256: '+value.ledger_sha256+'. Retain the pin independently.';
  }
  function drawHistory(){
    if(!ledger){historyHost.replaceChildren();return;}
    const snapshot=ledger,filter=select([['','All reviewed preview projects'],...projects.map(p=>[p,p])]),
      only=select([['current','Latest return per project'],['all','Complete retained history']],'current'),
      prev=button('Previous return page'),next=button('Next return page'),results=node('div');
    let page=0;
    function draw(){
      if(ledger!==snapshot)return;
      const rows=snapshot.returns.filter(r=>(!filter.value||r.project_id===filter.value)&&
        (only.value==='all'||latestFor(snapshot,r.project_id)===r)).slice().reverse();
      const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);
      prev.disabled=page===0;next.disabled=page>=pages-1;
      results.replaceChildren(node('p','Page '+(page+1)+' / '+pages+' · '+rows.length+' displayed returns of '+snapshot.retained_return_count+' retained.'),
        table(['Project','Declared received UTC','Return SHA-256','Superseded return','Independent final receipt pin'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(r=>[r.project_id,utcLabel(r.declared_received_minute),r.return_sha256,
            r.supersedes_return_sha256??'First return',r.independent_final_receipt_sha256??'Not retained'])));
    }
    filter.onchange=only.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    historyHost.replaceChildren(node('p',snapshot.current_return_project_count+' / '+snapshot.eligible_project_count+' reviewed preview projects have a retained mixed return.'),
      field('Filter retained mixed return project',filter),field('Retained mixed return history',only),prev,next,results);draw();
  }
  initialize.onclick=async()=>{
    if(initialize.disabled)return;const ticket=revision;busy=true;refresh();
    try{
      const value=await M.makeMixedFleetLedger(inputs,[],true);
      if(alive()&&ticket===revision&&initConsent.checked&&!ledger)retainLedger(value);
    }catch(_){if(alive())message.textContent='Empty ledger initialization refused. Restore the exact original reviewed baseline.';}
    finally{busy=false;initConsent.checked=false;refresh();}
  };
  initConsent.onchange=refresh;
  const restore=pinnedFile('Original sensitive mixed fleet return ledger',{
    verify:async(v,h)=>{
      need(alive()&&restoreConsent.checked&&!busy,'Explicit current history restore required.');
      await M.inspectMixedFleetLedger(inputs,v,h);
      need(!ledger||prefix(ledger,v),'A restored ledger cannot shorten, reorder, or replace the currently retained history.');
    },
    onLoad:(v,h)=>{
      if(alive()&&restoreConsent.checked&&!busy&&(!ledger||prefix(ledger,v))){retainLedger(v);restoreConsent.checked=false;}
    },
    onInvalidate:()=>{revision++;refresh();}
  });
  restoreConsent.onchange=()=>{revision++;refresh();};
  const source=pinnedFile('Original minimized mixed journal review bundle',{
    verify:async(v,h)=>{
      need(alive(),'Original reviewed baseline changed.');
      await verify(v,h,J.BUNDLE,'review_bundle_sha256');
      need(projects.includes(v.project_id),'Selected return is outside the reviewed preview project population.');
    },
    onLoad:(v,h)=>{if(alive()){raw=v;rawPin=h;revision++;appendConsent.checked=false;refresh();}},
    onInvalidate:invalidateRaw
  });
  function edited(){revision++;appendConsent.checked=false;refresh();}
  selected.onchange=received.oninput=planPin.oninput=prepPin.oninput=finalPin.oninput=edited;
  appendConsent.onchange=refresh;
  append.onclick=async()=>{
    if(append.disabled)return;
    const ticket=revision,old=ledger,project=selected.value;let minute;
    try{minute=utcMinute(received.value);}catch(_){message.textContent='Enter a valid declared receipt UTC minute.';return;}
    const spec={project_id:project,declared_received_minute:minute,supersedes_return_sha256:latest()?.return_sha256??null,
      review_bundle:raw,review_bundle_sha256:rawPin,mixed_plan_sha256:planPin.value.trim(),preparation_sha256:prepPin.value.trim(),
      independent_final_receipt_sha256:finalPin.value.trim()||null};
    busy=true;refresh();
    try{
      need(minute<=inputs.following.report.declared_review_minute,'Receipt minute is later than the current following fleet review.');
      const value=await M.appendMixedFleetReturn(inputs,old,old.ledger_sha256,spec,true);
      if(!alive()||ticket!==revision||ledger!==old||!appendConsent.checked)return;
      retainLedger(value);source.clear();planPin.value=prepPin.value=finalPin.value='';
    }catch(_){if(alive())message.textContent='Mixed return refused. Check the original independent pins, project, declared receipt minute, exact reviewed preparation and supersession history.';}
    finally{busy=false;appendConsent.checked=false;refresh();}
  };
  saveLedger.onclick=()=>{if(!saveLedger.disabled&&ledger)downloadJson(download,'owg-PRIVATE-mixed-fleet-return-ledger.json',ledger);};
  computeConsent.onchange=refresh;
  compute.onclick=async()=>{
    if(compute.disabled)return;
    const snapshot=ledger,ticket=revision;busy=true;report=null;reportHost.replaceChildren();refresh();
    try{
      const r=await M.reviewMixedFleet(inputs,snapshot,snapshot.ledger_sha256,true);
      if(!alive()||ledger!==snapshot||revision!==ticket||!computeConsent.checked)return;
      report=r.report;drawReport(report,snapshot);
      reviewMsg.textContent='Complete frozen mixed remediation population recomputed.';
    }catch(_){if(alive())reviewMsg.textContent='Fleet review refused. Check exact original baseline, returned preparation artifacts, and the following fleet review time and history.';}
    finally{busy=false;computeConsent.checked=false;refresh();}
  };
  saveReport.onclick=()=>{if(!saveReport.disabled&&report)downloadJson(download,'owg-mixed-fleet-review.json',report);};
  function drawReport(r,snapshot){
    const valid=()=>alive()&&ledger===snapshot&&report===r;
    const filter=select([['','All frozen projects'],...inputs.baseline.original_checkpoint.scope.projects.map(p=>[p.project_id,p.project_id])]),
      only=select([['preview','All selected file preview operations'],['candidate','Separate shadow design candidates'],
        ['attention','Other selected file preview operations'],['all','Complete frozen assignment population']],'preview'),
      prev=button('Previous mixed review page'),next=button('Next mixed review page'),rowsHost=node('div');
    let page=0;
    function drawRows(){
      if(!valid())return;
      const rows=r.rows.filter(x=>(!filter.value||x.project_id===filter.value)&&(only.value==='all'||
        only.value==='preview'&&x.selected_action.startsWith('preview_')||
        only.value==='candidate'&&x.shadow_design_state==='candidate_for_separate_shadow_design'||
        only.value==='attention'&&x.selected_action.startsWith('preview_')&&x.shadow_design_state!=='candidate_for_separate_shadow_design'));
      const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      rowsHost.replaceChildren(node('p','Page '+(page+1)+' / '+pages+' · '+rows.length+' filtered assignments of '+r.assignment_count+' frozen.'),
        table(['Project / skill','Outer receipt evidence','Later fleet observation','Current declared audit agreement','Next review requirement'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(x=>[x.project_id+' / '+x.skill_name,title(x.step_receipt_state),
            title(x.observation_state),title(x.current_audit_agreement),title(x.shadow_design_state)])));
    }
    filter.onchange=only.onchange=()=>{page=0;drawRows();};prev.onclick=()=>{page--;drawRows();};next.onclick=()=>{page++;drawRows();};
    reportHost.replaceChildren(node('h4','Complete reviewed mixed fleet evidence'),
      node('p',r.candidate_for_separate_shadow_design_count+' / '+r.preview_operation_count+' reviewed preview assignments satisfy the conservative evidence checklist for a separate shadow design review. No invocation, permission enforcement, deployment, or business outcome is established.'),
      table(['Project receipt evidence','Projects'],Object.entries(r.project_receipt_counts).map(([k,v])=>[title(k),v])),
      table(['Next review requirement','Assignments'],Object.entries(r.shadow_design_counts).map(([k,v])=>[title(k),v])),
      node('p','Mixed fleet report SHA-256: '+r.report_sha256),
      node('p','The latest returned journal and the following fleet audit may describe different times. Different hashes are not proof of contradiction; the original documents require review.'),
      field('Filter mixed review project',filter),field('Filter mixed review assignment population',only),prev,next,rowsHost);
    drawRows();
    mountPortfolioScopeExport(reportHost,{inputs,ledger:snapshot,ledgerPin:snapshot.ledger_sha256,report:r,reportPin:r.report_sha256,download,isCurrent:valid});
    drawHandoff(r,snapshot,valid);
  }
  function drawHandoff(r,snapshot,valid){
    const candidateProjects=[...new Set(r.rows.filter(x=>x.shadow_design_state==='candidate_for_separate_shadow_design').map(x=>x.project_id))].sort();
    if(!candidateProjects.length){reportHost.append(node('p','No file preview assignment meets the conservative separate-shadow-design evidence checklist.'));return;}
    const holder=box('Prepare one selected project shadow-design handoff'),project=select(candidateProjects.map(p=>[p,p])),
      reviewer=input('','Opaque handoff reviewer ID',96),reviewPin=input('','Independent handoff review SHA-256',64),
      selectedHost=node('div'),confirmation=check(),make=button('Download selected shadow-design handoff'),local=status(''),rosterHost=node('div');
    let working=false,token=0;const controls=new Map();
    function selection(){return [...controls.values()].filter(x=>x.checked.checked).map(x=>({skill_name:x.row.skill_name,
      desired_package_sha256:x.row.desired_package_sha256,case_selection_review_sha256:x.pin.value.trim()}));}
    function refreshHandoff(){
      const chosen=selection();make.disabled=working||!valid()||!chosen.length||chosen.some(x=>!hex(x.case_selection_review_sha256))||
        !reviewer.value.trim()||!hex(reviewPin.value.trim())||!confirmation.checked;
    }
    function edit(){token++;confirmation.checked=false;rosterHost.replaceChildren();refreshHandoff();}
    function draw(){
      controls.clear();selectedHost.replaceChildren();
      for(const row of r.rows.filter(x=>x.project_id===project.value&&x.shadow_design_state==='candidate_for_separate_shadow_design')){
        const checked=check(),pin=input('','Independent case selection review SHA-256',64),group=box(row.skill_name);
        checked.onchange=pin.oninput=edit;
        group.append(field('Select exact reviewed skill for separate shadow design',checked),node('p','Package SHA-256: '+row.desired_package_sha256),
          field('Independent case selection review SHA-256',pin));controls.set(row.skill_name,{row,checked,pin});selectedHost.append(group);
      }
      edit();
    }
    project.onchange=draw;reviewer.oninput=reviewPin.oninput=edit;confirmation.onchange=refreshHandoff;
    make.onclick=async()=>{
      if(make.disabled)return;
      const t=token,spec={project_id:project.value,reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),selected_skills:selection()};
      working=true;refreshHandoff();
      try{
        const handoff=await M.makeShadowDesignHandoff(inputs,snapshot,snapshot.ledger_sha256,r,r.report_sha256,spec,true);
        if(!valid()||t!==token||!confirmation.checked)return;
        downloadJson(download,'owg-selected-shadow-design-handoff.json',handoff);
        local.textContent='Handoff SHA-256: '+handoff.handoff_sha256+'. Fresh local setup, case/policy review, isolated invocation observation and independent output/source outcome review remain separate requirements.';
        rosterHost.replaceChildren();mountShadowCaseRoster(rosterHost,{inputs,ledger:snapshot,ledgerPin:snapshot.ledger_sha256,
          report:r,reportPin:r.report_sha256,handoff,handoffPin:handoff.handoff_sha256,download,isCurrent:()=>valid()&&t===token});
      }catch(_){if(valid())local.textContent='Selected shadow design handoff refused. Check the reviewed candidate assignments and independent pins.';}
      finally{working=false;confirmation.checked=false;refreshHandoff();}
    };
    holder.append(node('p','This handoff includes selected opaque assignment references only, not a task, instruction text, project access or execution permission.'),
      field('Selected project for shadow design',project),selectedHost,field('Opaque handoff reviewer ID',reviewer),
      field('Independent handoff review SHA-256',reviewPin),field('I explicitly retain a separate shadow DESIGN handoff only.',confirmation),make,local,rosterHost);
    reportHost.append(holder);draw();
  }
  if(!projects.length){
    root.append(node('p','The original reviewed baseline contains no file preview operations to reconcile.'));host.append(root);
    return {clear(){disposed=true;root.replaceChildren();}};
  }
  active.append(box('Retain original minimized project returns'));
  active.firstChild.append(field('Selected reviewed preview project',selected),priorMessage,source.host,
    field('Independent mixed preview SHA-256',planPin),field('Independent original preparation SHA-256',prepPin),
    field('Optional independently retained final receipt SHA-256',finalPin),field('Declared coordinator received UTC',received),
    field('I explicitly retain this original minimized project journal and supersede the latest return if present.',appendConsent),append);
  root.append(node('p','Only original preparation receipts included in the mixed ledger contribute to this separate review. Other manual preparation reviews remain in the existing follow-up section.'),
    field('I explicitly initialize a new empty mixed return history for this original baseline.',initConsent),initialize,
    field('I explicitly restore the exact sensitive ledger without shortening or rewriting current retained history.',restoreConsent),restore.host,
    message,saveLedger,active,historyHost,
    field('I explicitly recompute the complete frozen mixed fleet population at the declared following review minute.',computeConsent),
    compute,reviewMsg,reportHost,saveReport);
  host.append(root);refresh();
  return {clear(){disposed=true;revision++;ledger=null;report=null;raw=null;rawPin=null;root.replaceChildren();}};
}
