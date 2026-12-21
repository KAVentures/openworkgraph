/* Department/company fleet review over exact frozen library selections.
 * The only material exported to an operator is the one selected request and,
 * explicitly, the existing one-project private bundle. All local files and
 * historical review artifacts remain in the browser until explicitly saved.
 */
import * as F from './implementation_delivery_skill_fleet.js';
import * as B from './implementation_delivery_skill_bundle.js';
import {mountFleetRemediation} from './implementation_delivery_ui_skill_remediation.js';
import {mountSkillFollowup} from './implementation_delivery_ui_skill_followup.js';
import {requireValue as need,integer,pin} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,integerText,utcLabel} from './implementation_delivery_ui_common.js';

const STATE_LABELS={
  no_return:'No returned audit',declared_receipt_stale:'Declared audit is stale',
  exact_desired_skill_bytes_present:'Declared exact desired bytes',
  missing_skill:'Declared missing file',different_skill_bytes:'Declared different file bytes',
  unexpected_skill_directory_contents:'Unexpected selected directory contents',
  unsafe_or_unreadable_skill_path:'Unsafe or unreadable selected path',
  client_not_supported:'File audit unsupported for this client',
};
const ACTION_LABELS={
  request_original_project_audit:'Request original project audit',
  request_new_project_audit:'Request a new audit',
  review_missing_directory_for_isolated_install:'Inspect absent directory and review missing-only install',
  inspect_existing_version_before_any_change:'Inspect current version before proposing a change',
  inspect_selected_directory_manually:'Inspect the selected directory manually',
  inspect_local_path_manually:'Inspect the local path manually',
  use_existing_manual_client_evaluation:'Use the manual client evaluation workflow',
  continue_separate_client_invocation_and_outcome_checks:'Continue separate client and outcome checks',
};
function utcControl(label,now=true){
  const n=node('input');n.type='datetime-local';n.step='60';
  if(now)n.value=new Date().toISOString().slice(0,16);
  return {control:n,host:field(label,n),value(){
    need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(n.value),'Enter an explicit UTC date and minute.');
    const parsed=Date.parse(n.value+'Z');need(Number.isFinite(parsed)&&new Date(parsed).toISOString().slice(0,16)===n.value,'Invalid declared UTC minute.');
    return integer(parsed/60000,0,1000000000,'declared UTC minute');
  }};
}
function showPin(label,value){return node('p',label+': '+value);}
function clean(value){return value??'—';}
export function mountSkillFleet(host,{getLibrary,download}){
  const root=section('owgNativeSkillFleet','Coordinate selected project skill audits across the organization',
    'Freeze a bounded population of declared projects from the exact current private library. Send each authorized operator only their selected audit request and project bundle. Track returned audit coverage and file-level discrepancies without treating them as actual client deployment.');
  const scopeBox=box('Freeze a new declared fleet scope'),projectHost=node('div'),scopeId=input('','Opaque fleet program ID',96),
    opened=utcControl('Declared scope opening (UTC)'),maxAge=input('10080','Declared maximum audit age in minutes',6),
    reviewPin=input('','Independently retained scope-review SHA-256',64),confirm=check(),freeze=button('Freeze selected project scope'),
    selectAll=button('Select all declared projects'),selectNone=button('Clear project selection'),message=status('Load or create the exact private skill library first.'),
    activeHost=node('div'),checkpointHost=node('div');
  let alive=true,busy=false,scope=null,ledger=null,report=null,checkpoint=null,prior=null,generation=0,rows=[],library=null;
  let resetEpoch=0,restoreEpoch=null,historyEpoch=null;
  const isExactLibrary=()=>!!scope&&getLibrary()?.library_sha256===scope.library_sha256;
  function refresh(){
    freeze.disabled=busy||!library||!rows.some(r=>r.checkbox.checked)||!confirm.checked||!scopeId.value.trim()||!/^[a-f0-9]{64}$/.test(reviewPin.value.trim());
    selectAll.disabled=selectNone.disabled=busy||!rows.length;
    for(const n of [scopeId,opened.control,maxAge,reviewPin,confirm,...rows.map(r=>r.checkbox)])n.disabled=busy;
  }
  function invalidateReport(){report=null;checkpoint=null;}
  function change(){generation++;confirm.checked=false;refresh();}
  for(const n of [scopeId,opened.control,maxAge,reviewPin])n.oninput=change;
  confirm.onchange=refresh;
  selectAll.onclick=()=>{for(const r of rows)r.checkbox.checked=true;change();};
  selectNone.onclick=()=>{for(const r of rows)r.checkbox.checked=false;change();};
  function drawProjects(){
    const retained=new Set(rows.filter(r=>r.checkbox.checked).map(r=>r.id));
    projectHost.replaceChildren();rows=[];
    for(const p of library?.projects||[]){
      const n=check(retained.has(p.project_id)),count=library.assignments.filter(a=>a.project_id===p.project_id).length;
      rows.push({id:p.project_id,checkbox:n});n.onchange=change;
      projectHost.append(field(p.project_id+' / '+p.client+' ('+count+' selected skills)',n));
    }
    if(!rows.length)projectHost.append(node('p','No declared projects in the current library.'));
    refresh();
  }
  function setCurrent(nextScope,nextLedger,nextReport=null){
    scope=nextScope;ledger=nextLedger;report=nextReport;checkpoint=null;generation++;confirm.checked=false;
    renderActive();
  }
  freeze.onclick=async()=>{
    if(freeze.disabled||!alive)return;
    const basis=library,ticket=++generation;busy=true;refresh();
    try{
      const s=await F.freezeFleetScope(basis,basis.library_sha256,{scope_id:scopeId.value.trim(),
        project_ids:rows.filter(r=>r.checkbox.checked).map(r=>r.id),opened_minute:opened.value(),
        maximum_return_age_minutes:integerText(maxAge.value,'maximum audit age'),scope_review_sha256:reviewPin.value.trim()},true);
      const l=await F.makeFleetLedger(s,s.scope_sha256,[],true);
      if(!alive||ticket!==generation||getLibrary()!==basis)return;
      setCurrent(s,l);
      message.textContent='Exact frozen scope retained. Scope SHA-256: '+s.scope_sha256;
    }catch(_){if(alive&&ticket===generation)message.textContent='Fleet scope refused. Review current library, selected projects, UTC minute, age limit and retained scope-review pin.';}
    finally{if(alive){busy=false;refresh();}}
  };
  scopeBox.append(field('Opaque fleet program ID',scopeId),opened.host,field('Declared maximum audit age (minutes)',maxAge),
    field('Retained scope-review SHA-256',reviewPin),selectAll,selectNone,projectHost,
    field('I explicitly freeze this selected population, replacing the current fleet workspace if present. I retained any needed checkpoint.',confirm),freeze);
  const restoreConsent=check(),restore=pinnedFile('Restore exact fleet checkpoint against current library',{
    verify:async(v,h)=>{
      need(restoreConsent.checked&&!busy&&library,'Explicit restore and original private library required.');
      restoreEpoch=resetEpoch;
      await F.inspectFleetCheckpoint(v,h);await F.inspectFleetScope(v.scope,v.scope_sha256,library,library.library_sha256);
    },
    onLoad:(v,h)=>{
      if(!alive||restoreEpoch!==resetEpoch||!restoreConsent.checked||getLibrary()?.library_sha256!==v.scope.library_sha256)return;
      setCurrent(v.scope,v.ledger,v.report);restoreConsent.checked=false;
      message.textContent='Original checkpoint restored against exact current private library. No permissions restored.';
    }
  });
  const historical=pinnedFile('Import earlier exact declared fleet checkpoint for comparison',{
    verify:async(v,h)=>{historyEpoch=resetEpoch;await F.inspectFleetCheckpoint(v,h);},
    onLoad:(v,h)=>{if(!alive||historyEpoch!==resetEpoch)return;prior={value:v,pin:h};renderActive();},
    onInvalidate:()=>{prior=null;if(alive)renderActive();}
  });
  checkpointHost.append(field('I explicitly replace the current fleet workspace with the original checkpoint.',restoreConsent),restore.host,
    node('p','Historical comparison can match a prior checkpoint’s exact declared scope and ledger without its old private library. It does not independently reconstruct the older library.'),
    historical.host);
  root.append(scopeBox,message,activeHost,checkpointHost);host.append(root);
  function renderActive(){
    activeHost.replaceChildren();if(!scope||!ledger||!alive)return;
    const s=scope,l=ledger,token=generation,valid=()=>alive&&scope===s&&ledger===l&&generation===token,
      group=box('Exact frozen project audit population');
    group.append(showPin('Scope SHA-256',s.scope_sha256),showPin('Original private library SHA-256',s.library_sha256),
      showPin('Ledger SHA-256',l.ledger_sha256),
      node('p',s.project_count+' declared projects · '+s.assignment_count+' exact assignments · '+l.current_return_count+' returned projects · '+l.return_count+' retained audit captures.'),
      node('p',isExactLibrary()?'Frozen scope matches the current library pin.':'HISTORICAL scope: the current library has changed. Request and bundle generation are disabled; review of original returned audits remains historical. Freeze a new scope for current assignments.'),
      table(['Frozen project','Declared client','Selected skills','Current declared capture'],
        s.projects.map(p=>{const r=l.returns.filter(r=>r.project_id===p.project_id).at(-1);return [p.project_id,p.client,p.packages.length,r?utcLabel(r.capture.declared_capture_minute):'None'];})));
    const choose=select(s.projects.filter(p=>p.packages.length).map(p=>[p.project_id,p.project_id+' / '+p.client])),
      requestConsent=check(),makeRequest=button('Prepare one selected project audit request'),saveRequest=button('Download selected audit request'),
      bundleConsent=check(),makeBundle=button('Download exact PRIVATE selected project bundle'),requestMsg=status('Select only the authorized operator’s project.');
    let request=null,requestBusy=false,requestToken=0;
    function requestRefresh(){
      const allowed=isExactLibrary()&&valid()&&!!choose.value&&!requestBusy;
      makeRequest.disabled=!allowed||!requestConsent.checked;saveRequest.disabled=!allowed||!request;
      makeBundle.disabled=!allowed||!bundleConsent.checked;
    }
    choose.onchange=()=>{requestToken++;request=null;requestConsent.checked=false;bundleConsent.checked=false;requestMsg.textContent='Selected project changed.';requestRefresh();};
    requestConsent.onchange=bundleConsent.onchange=requestRefresh;
    makeRequest.onclick=async()=>{
      if(makeRequest.disabled)return;
      const id=choose.value,rt=++requestToken;requestBusy=true;requestRefresh();
      try{
        const r=await F.makeFleetAuditRequest(s,s.scope_sha256,id,true);
        if(!valid()||rt!==requestToken||choose.value!==id||!isExactLibrary()||!requestConsent.checked)return;
        request=r;requestMsg.textContent='Exact selected request SHA-256: '+r.request_sha256+' · Bundle SHA-256: '+r.bundle_sha256+' · Handoff SHA-256: '+r.handoff_sha256+' · Intake SHA-256: '+r.intake_sha256;
      }catch(_){if(valid())requestMsg.textContent='Selected request preparation refused.';}
      finally{requestBusy=false;requestRefresh();}
    };
    saveRequest.onclick=()=>{if(!saveRequest.disabled&&request)downloadJson(download,'owg-selected-fleet-audit-request.json',request);};
    makeBundle.onclick=async()=>{
      if(makeBundle.disabled)return;
      const id=choose.value,rt=++requestToken,basis=getLibrary();requestBusy=true;requestRefresh();
      try{
        const b=await B.makeProjectBundle(basis,basis.library_sha256,id,true),p=s.projects.find(p=>p.project_id===id);
        need(b.bundle_sha256===p.bundle_sha256&&b.handoff_sha256===p.handoff_sha256,'Current bundle differs from frozen assignment.');
        if(!valid()||rt!==requestToken||choose.value!==id||!isExactLibrary()||!bundleConsent.checked)return;
        downloadJson(download,'owg-PRIVATE-selected-project-skill-bundle.json',b);
        requestMsg.textContent='Exact selected PRIVATE project bundle exported. No external sharing or authorization performed.';
      }catch(_){if(valid())requestMsg.textContent='Exact project bundle export refused.';}
      finally{requestBusy=false;bundleConsent.checked=false;requestRefresh();}
    };
    const requestBox=box('Send one exact selected project audit request');
    requestBox.append(field('Selected frozen project',choose),field('I explicitly prepare the selected read-only audit request.',requestConsent),
      makeRequest,saveRequest,field('I explicitly retain the selected project’s PRIVATE reviewed instructions in the original bundle.',bundleConsent),
      makeBundle,requestMsg,node('p','Operator: use python -m shared.native_skill_fleet_audit --help with the exact request, original bundle, retained pins and existing isolated project. Return the original capture JSON with its independently retained capture pin. Do not send the complete fleet scope or library.'));
    group.append(requestBox);requestRefresh();
    const returnBox=box('Retain a returned original project audit capture'),received=utcControl('Declared coordinator receipt (UTC)'),
      returnConsent=check(),append=button('Retain exact returned capture'),returnMsg=status('Each new capture must explicitly supersede the current exact return for that project.'),
      returnedHost=node('div');
    let capture=null,capturePin=null,appendBusy=false;
    function returnRefresh(){append.disabled=appendBusy||!valid()||!capture||!returnConsent.checked;}
    const source=pinnedFile('Original selected fleet audit capture',{
      verify:async(v,h)=>{await F.inspectFleetCapture(s,s.scope_sha256,v,h);},
      onLoad:(v,h)=>{if(!valid())return;capture=v;capturePin=h;returnConsent.checked=false;
        const old=l.returns.filter(r=>r.project_id===v.project_id).at(-1);
        returnedHost.replaceChildren(table(['Returned declaration','Value'],[['Project',v.project_id],['Operator label',v.operator_id],
          ['Capture run ID',v.run_id],['Declared capture UTC',utcLabel(v.declared_capture_minute)],['Original audit pin',v.audit_sha256],
          ['Exact superseded return',old?.return_sha256||'First return']]));
        returnRefresh();},
      onInvalidate:()=>{capture=null;capturePin=null;returnConsent.checked=false;returnedHost.replaceChildren();returnRefresh();}
    });
    received.control.oninput=()=>{returnConsent.checked=false;returnRefresh();};returnConsent.onchange=returnRefresh;
    append.onclick=async()=>{
      if(append.disabled)return;
      const original=capture,h=capturePin,old=l.returns.filter(r=>r.project_id===original.project_id).at(-1);
      appendBusy=true;returnRefresh();
      try{
        const r=await F.prepareFleetReturn(s,s.scope_sha256,original,h,{declared_received_minute:received.value(),supersedes_return_sha256:old?.return_sha256??null},true);
        const next=await F.appendFleetReturn(l,l.ledger_sha256,s,s.scope_sha256,r,r.return_sha256,true);
        if(!valid()||capture!==original||!returnConsent.checked)return;
        ledger=next;invalidateReport();generation++;renderActive();
        message.textContent='Exact returned capture retained for '+r.project_id+'. Ledger SHA-256: '+next.ledger_sha256;
      }catch(_){if(valid())returnMsg.textContent='Returned audit refused. Check exact project scope, original capture, duplicate run, explicit predecessor and declared chronology.';}
      finally{appendBusy=false;returnRefresh();}
    };
    returnBox.append(source.host,returnedHost,received.host,field('I explicitly retain this operator-declared capture and supersede the indicated prior return, if any.',returnConsent),
      append,returnMsg);group.append(returnBox);returnRefresh();
    const reviewBox=box('Review complete frozen fleet population'),asOf=utcControl('Declared review time (UTC)'),
      reportConsent=check(),compute=button('Calculate fleet review'),reportHost=node('div'),saveReport=button('Download minimized fleet review'),
      retainCheckpoint=check(),saveCheckpoint=button('Download exact fleet review checkpoint'),local=status('');
    let working=false,viewToken=0;
    if(report)asOf.control.value=new Date(report.declared_review_minute*60000).toISOString().slice(0,16);
    function reportRefresh(){compute.disabled=working||!valid()||!reportConsent.checked;saveReport.disabled=working||!valid()||!report;saveCheckpoint.disabled=working||!valid()||!report||!retainCheckpoint.checked;}
    asOf.control.oninput=()=>{viewToken++;invalidateReport();reportHost.replaceChildren();reportConsent.checked=false;retainCheckpoint.checked=false;reportRefresh();};
    reportConsent.onchange=retainCheckpoint.onchange=reportRefresh;
    function showReport(){
      reportHost.replaceChildren();if(!report)return;
      const r=report;
      reportHost.append(node('h4','Complete declared assignment coverage'),
        node('p',r.declared_current_exact_file_count+' / '+r.assignment_count+' assignments have a nonstale declared exact file match. '+r.other_or_unknown_assignment_count+' have another state or no current return.'),
        table(['Declared state','Assignments'],Object.entries(r.review_state_counts).map(([k,v])=>[STATE_LABELS[k]||k,v])),
        showPin('Review SHA-256',r.report_sha256),
        node('p','Audit age is calculated from the declared local capture minute, not independently verified clock or actual file state. A file match is not a successful skill invocation or deployment.'));
      const filter=select([['attention','Requires attention or unknown'],['all','All frozen assignments'],['exact','Declared exact file matches']],'attention'),
        project=select([['','All frozen projects'],...s.projects.map(p=>[p.project_id,p.project_id])]),results=node('div');
      function drawRows(){
        const rows=r.assignment_rows.filter(x=>(!project.value||x.project_id===project.value)&&
          (filter.value==='all'||(filter.value==='exact')===(x.review_state==='exact_desired_skill_bytes_present')));
        results.replaceChildren(node('p','Showing '+rows.length+' of '+r.assignment_count+' frozen assignments. Filters do not change totals.'),
          table(['Project','Skill / version','Declared review state','Declared age (min)','Next review action'],
            rows.map(x=>[x.project_id,x.skill_name+' / '+x.version_label,STATE_LABELS[x.review_state],clean(x.declared_age_minutes),ACTION_LABELS[x.recommended_review_action]])));
      }
      filter.onchange=project.onchange=drawRows;reportHost.append(field('Filter frozen assignments',filter),field('Filter by project',project),results);drawRows();
      if(isExactLibrary()){
        const basis=getLibrary();
        mountFleetRemediation(reportHost,{inputs:{library:basis,libraryPin:basis.library_sha256,scope:s,scopePin:s.scope_sha256,
          ledger:l,ledgerPin:l.ledger_sha256,report:r,reportPin:r.report_sha256},download,
          isCurrent:()=>valid()&&report===r&&isExactLibrary()&&getLibrary()===basis});
        mountSkillFollowup(reportHost,{inputs:{library:basis,libraryPin:basis.library_sha256,scope:s,scopePin:s.scope_sha256,
          ledger:l,ledgerPin:l.ledger_sha256,report:r,reportPin:r.report_sha256},download,
          isCurrent:()=>valid()&&report===r&&isExactLibrary()&&getLibrary()===basis});
      }else reportHost.append(node('p','Restore the exact original current private library and scope before preparing reviewed remediation decisions.'));
      if(prior){
        const priorBasis=prior,compare=button('Compare earlier exact declared checkpoint with current review'),compareHost=node('div'),compareSave=button('Download fleet change review');
        let change=null;compareSave.disabled=true;
        compare.onclick=async()=>{
          if(!valid()||report!==r||prior!==priorBasis)return;
          try{
            const value=await F.compareFleetReports(F.comparisonBasis(priorBasis.value),
              {scope:s,scopePin:s.scope_sha256,ledger:l,ledgerPin:l.ledger_sha256,report:r,reportPin:r.report_sha256},true);
            if(!valid()||report!==r||prior!==priorBasis)return;
            change=value;compareSave.disabled=false;
            compareHost.replaceChildren(table(['Change category','Assignment count'],Object.entries(value.change_counts)),
              table(['Project','Skill','Assignment/change','Previous state','Following state'],value.rows.map(x=>[
                x.project_id,x.skill_name,x.change,clean(x.previous_review_state),clean(x.following_review_state)])),
              node('p','Assignment changes are separate from audit-state changes. No causal improvement is established.'));
          }catch(_){compareHost.textContent='Comparison refused. Use the same fleet program and nondecreasing declared review minute.';}
        };
        compareSave.onclick=()=>{if(valid()&&report===r&&prior===priorBasis&&change)downloadJson(download,'owg-fleet-change-review.json',change);};
        reportHost.append(compare,compareHost,compareSave);
      }
    }
    compute.onclick=async()=>{
      if(compute.disabled)return;
      const vt=++viewToken;working=true;reportRefresh();
      try{
        const v=await F.reviewFleet(s,s.scope_sha256,l,l.ledger_sha256,asOf.value(),true);
        if(!valid()||vt!==viewToken||!reportConsent.checked)return;
        report=v;checkpoint=null;showReport();local.textContent='Exact complete declared review recomputed.';
      }catch(_){if(valid())local.textContent='Fleet review refused. Check declared review time against all retained current receipts.';}
      finally{working=false;reportConsent.checked=false;reportRefresh();}
    };
    saveReport.onclick=()=>{if(!saveReport.disabled&&report)downloadJson(download,'owg-fleet-review.json',report);};
    saveCheckpoint.onclick=async()=>{
      if(saveCheckpoint.disabled)return;
      const r=report,vt=++viewToken;working=true;reportRefresh();
      try{
        const c=await F.makeFleetCheckpoint(s,s.scope_sha256,l,l.ledger_sha256,r,r.report_sha256,true);
        if(!valid()||report!==r||vt!==viewToken||!retainCheckpoint.checked)return;
        checkpoint=c;downloadJson(download,'owg-fleet-review-checkpoint.json',c);
        local.textContent='Checkpoint SHA-256: '+c.checkpoint_sha256+'. Retain independently. No private instruction text is included; project identifiers and hashes remain sensitive.';
      }catch(_){if(valid())local.textContent='Exact fleet checkpoint export refused.';}
      finally{working=false;retainCheckpoint.checked=false;reportRefresh();}
    };
    reviewBox.append(asOf.host,field('I explicitly calculate this declared-time review of the complete frozen denominator.',reportConsent),
      compute,local,reportHost,saveReport,field('I explicitly retain the complete sensitive fleet scope, audit ledger and review checkpoint.',retainCheckpoint),saveCheckpoint);
    group.append(reviewBox);activeHost.append(group);showReport();reportRefresh();
  }
  return {updateLibrary(value){
    if(!alive)return;library=value;generation++;confirm.checked=false;drawProjects();renderActive();
    if(scope&&!isExactLibrary())message.textContent='Current library changed; retained fleet scope is historical. Freeze a new scope for current assignments.';
  },reset(){
    generation++;resetEpoch++;scope=null;ledger=null;report=null;checkpoint=null;prior=null;restoreConsent.checked=false;restore.clear();historical.clear();activeHost.replaceChildren();
    message.textContent='Local fleet workspace cleared.';refresh();
  },clear(){alive=false;generation++;scope=null;ledger=null;report=null;checkpoint=null;prior=null;library=null;root.replaceChildren();}};
}
