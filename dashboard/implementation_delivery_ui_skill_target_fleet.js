/* Company target fleet coordination. Local artifact exchange only. */
import * as F from './implementation_delivery_skill_target_fleet.js';
import * as T from './implementation_delivery_skill_target_inspection.js';
import {mountRuntimeLink} from './implementation_delivery_ui_skill_runtime_link.js';
import {equal,requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=x=>String(x??'Not supplied').replaceAll('_',' ');
const key=r=>r.project_id+'|'+r.skill_name;
const PAGE=20;
function setMinute(n,m){n.value=Number.isSafeInteger(m)?new Date(m*60000).toISOString().slice(0,16):'';}
function dateInput(m){const n=node('input');n.type='datetime-local';n.step='60';setMinute(n,m);return n;}
function minute(s){
  need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(s),'Use exact UTC minutes.');
  const ms=Date.parse(s+'Z');need(Number.isFinite(ms)&&ms>=0&&new Date(ms).toISOString().slice(0,16)===s,'Invalid UTC minute.');return ms/60000;
}
function options(control,rows){
  const previous=control.value;control.replaceChildren();
  for(const [k,v] of rows){const o=node('option',v);o.value=k;control.append(o);}
  if(rows.some(([k])=>k===previous))control.value=previous;
}
export function mountTargetFleet(host,{snapshot,download,isCurrent=()=>true}){
  const root=section('owgNativeTargetFleet','Company target inventory and drift review',
    'Freeze a reviewed population of selected company-managed target requests. Reconcile all retained read-only target checkpoints across that inventory, including absent returns, stale observations and changed release decisions. No live deployment is inferred.');
  let disposed=false,busy=false,revision=0,parent=null,parentScope=null,lastReleasePin=null,requests=new Map(),exclusions=new Map(),
    scope=null,history=null,report=null,incomingRequest=null,incomingRequestPin=null,incomingScope=null,incomingScopePin=null,
    incomingCheckpoint=null,incomingCheckpointPin=null,incomingHistory=null,incomingHistoryPin=null,runtimePanel=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent(),basis=()=>snapshot().basis??null;
  const msg=status('Compute a company release status to freeze selected target requests or restore a historical fleet.'),
    draftHost=node('div'),scopeHost=node('div'),historyHost=node('div'),incomingHost=node('div'),reportHost=node('div'),
    coordinator=input('','Opaque target inventory coordinator ID',96),reviewPin=input('','Independent target inventory review SHA-256',64),
    frozenAt=dateInput(),confirm=check(),freeze=button('Freeze complete target fleet inventory'),
    saveScope=button('Download selected target fleet scope'),requestConsent=check(),retainRequest=button('Retain selected target request in draft'),
    removeRequestPick=select([]),removeRequestConsent=check(),removeRequest=button('Remove selected request from draft'),
    excludePick=select([]),excludeReason=select(F.EXCLUSIONS.map(s=>[s,words(s)])),excludePin=input('','Independent exclusion review SHA-256',64),
    excludeConsent=check(),exclude=button('Retain explicit no-selected-target declaration'),
    removeExcludePick=select([]),removeExcludeConsent=check(),removeExclude=button('Remove selected exclusion from draft'),
    restoreScopeConsent=check(),restoreScope=button('Retain original target fleet scope'),
    resetConsent=check(),reset=button('Clear retained fleet and draft'),
    initConsent=check(),init=button('Initialize empty target fleet return history'),
    saveHistory=button('Download private target fleet history'),
    restoreHistoryConsent=check(),restoreHistory=button('Restore exact target fleet history'),
    received=dateInput(),appendConsent=check(),append=button('Retain target checkpoint return'),
    computeConsent=check(),compute=button('Recompute complete target fleet review'),saveReport=button('Download minimized target fleet review');
  function invalidate(){revision++;report=null;computeConsent.checked=false;appendConsent.checked=false;restoreHistoryConsent.checked=false;reportHost.replaceChildren();}
  function editDraft(){revision++;confirm.checked=false;drawDraft();refresh();}
  function resetDraft(){
    requests.clear();exclusions.clear();incomingRequest=null;incomingRequestPin=null;
    confirm.checked=requestConsent.checked=excludeConsent.checked=removeRequestConsent.checked=removeExcludeConsent.checked=false;
    requestFile.clear();drawDraft();
  }
  function resetAll(){
    invalidate();scope=null;history=null;incomingScope=null;incomingScopePin=null;incomingHistory=null;incomingHistoryPin=null;
    incomingCheckpoint=null;incomingCheckpointPin=null;resetDraft();scopeFile.clear();historyFile.clear();checkpointFile.clear();
    initConsent.checked=restoreScopeConsent.checked=false;scopeHost.replaceChildren();historyHost.replaceChildren();incomingHost.replaceChildren();
  }
  function releaseRows(){return basis()?.release.rows.filter(r=>r.release_state==='declared_release_current')??[];}
  const requestFile=pinnedFile('Original independently pinned selected target request',{verify:async(v,h)=>{
    const b=basis();need(b,'Recompute current company release status first.');
    const rev=revision;await T.verifyTargetRequestsAtBasis(b,[{request:v,request_sha256:h}]);need(rev===revision,'Current release basis changed.');
  },onLoad:(v,h)=>{incomingRequest=v;incomingRequestPin=h;revision++;requestConsent.checked=false;refresh();},
    onInvalidate:()=>{incomingRequest=null;incomingRequestPin=null;revision++;requestConsent.checked=false;refresh();}});
  const scopeFile=pinnedFile('Original independently pinned target fleet scope',{verify:async(v,h)=>{
    const b=basis();need(b,'Recompute company release status first.');
    const rev=revision;await F.verifyTargetFleetScope(b,v,h);need(rev===revision,'Current release basis changed.');
  },onLoad:(v,h)=>{incomingScope=v;incomingScopePin=h;revision++;restoreScopeConsent.checked=false;refresh();},
    onInvalidate:()=>{incomingScope=null;incomingScopePin=null;revision++;restoreScopeConsent.checked=false;refresh();}});
  const historyFile=pinnedFile('Original private target fleet history',{verify:async(v,h)=>{
    const b=basis(),s=scope;need(b&&s,'Load exact target fleet scope first.');
    const rev=revision;await F.inspectTargetFleetHistory(b,s,s.fleet_scope_sha256,v,h);need(rev===revision,'Current fleet basis changed.');
  },onLoad:(v,h)=>{incomingHistory=v;incomingHistoryPin=h;revision++;restoreHistoryConsent.checked=false;refresh();},
    onInvalidate:()=>{incomingHistory=null;incomingHistoryPin=null;revision++;restoreHistoryConsent.checked=false;refresh();}});
  const checkpointFile=pinnedFile('Original independently pinned target checkpoint',{verify:async(v,h)=>{
    need(scope,'Load exact target fleet scope first.');await T.inspectTargetCheckpoint(v,h);
    need(scope.requests.some(e=>e.request_sha256===v.request_sha256&&equal(e.request,v.request)),'Checkpoint outside selected exact target inventory.');
  },onLoad:(v,h)=>{incomingCheckpoint=v;incomingCheckpointPin=h;revision++;appendConsent.checked=false;
    setMinute(received,Math.max(scope.declared_frozen_minute,v.captures.at(-1)?.capture.declared_capture_finished_minute??0));drawIncoming();refresh();},
    onInvalidate:()=>{incomingCheckpoint=null;incomingCheckpointPin=null;revision++;appendConsent.checked=false;drawIncoming();refresh();}});
  function drawDraft(){
    const current=releaseRows(),rr=[...requests.values()];
    options(excludePick,current.filter(r=>!rr.some(e=>key(e.request)===key(r))&&!exclusions.has(key(r))).map(r=>[key(r),r.project_id+' / '+r.skill_name]));
    options(removeExcludePick,[...exclusions.values()].map(e=>[key(e),e.project_id+' / '+e.skill_name]));
    options(removeRequestPick,rr.map(e=>[e.request_sha256,e.request.project_id+' / '+e.request.skill_name+' / '+e.request.target_id]));
    draftHost.replaceChildren(node('p',rr.length+' selected exact target requests and '+exclusions.size+' explicit exclusions.'),
      table(['Current released assignment','Selected targets','Explicit exclusion'],current.map(r=>[
        r.project_id+' / '+r.skill_name,rr.filter(e=>key(e.request)===key(r)).length,words(exclusions.get(key(r))?.reason)])),
      table(['Selected target','Exact request digest','Private binding digest'],rr.map(e=>[
        e.request.project_id+' / '+e.request.skill_name+' / '+e.request.target_id,e.request_sha256,e.request.target_binding_sha256])));
  }
  function drawScope(){
    if(!scope){scopeHost.replaceChildren();return;}
    scopeHost.replaceChildren(node('p','Exact target fleet scope SHA-256: '+scope.fleet_scope_sha256),
      node('p',scope.selected_target_assignment_count+' selected target assignments ('+scope.distinct_declared_target_count+
        ' distinct declared target labels) across '+scope.assignment_count+' frozen assignments. Unselected target population remains unknown.'),
      table(['Frozen current release assignment','Selected targets','Explicit exclusion'],scope.rows.filter(r=>r.frozen_release_state==='declared_release_current').map(r=>[
        r.project_id+' / '+r.skill_name,r.selected_target_count??'Unknown',words(r.no_selected_target?.reason)])));
  }
  function drawIncoming(){
    if(!incomingCheckpoint){incomingHost.replaceChildren();return;}
    const v=incomingCheckpoint;
    incomingHost.replaceChildren(table(['Selected checkpoint','Value'],[['Target',v.request.project_id+' / '+v.request.skill_name+' / '+v.target_id],
      ['Retained captures',v.capture_count],['Expected prior checkpoint',history?F.previousCheckpointPin(history,v)??'None':'No history'],
      ['Exact checkpoint',incomingCheckpointPin]]));
  }
  function drawHistory(){
    if(!history){historyHost.replaceChildren();return;}
    const h=history,prev=button('Previous target history page'),next=button('Next target history page'),list=node('div');let page=0;
    function draw(){
      if(!alive()||history!==h)return;
      const events=h.events.slice().reverse(),pages=Math.max(1,Math.ceil(events.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      list.replaceChildren(node('p',events.length+' retained target returns; page '+(page+1)+' / '+pages+'.'),
        table(['Assignment / target','Captures','Declared received UTC','Exact checkpoint','Prior checkpoint'],events.slice(page*PAGE,(page+1)*PAGE).map(e=>[
          e.checkpoint.request.project_id+' / '+e.checkpoint.request.skill_name+' / '+e.checkpoint.target_id,e.checkpoint.capture_count,
          utcLabel(e.declared_received_minute),e.checkpoint_sha256,e.supersedes_checkpoint_sha256??'None'])));
    }
    prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    historyHost.replaceChildren(prev,next,list);draw();
  }
  function retainScope(v){scope=v;history=null;invalidate();drawScope();drawHistory();drawIncoming();refresh();}
  function retainHistory(v){history=v;invalidate();drawHistory();drawIncoming();refresh();msg.textContent='Fleet history SHA-256: '+v.fleet_history_sha256+'. Retain independently.';}
  function refresh(){
    if(!alive())return;
    const b=basis(),changed=parentScope!==b?.scopePin;
    if(b&&changed){parentScope=b.scopePin;resetAll();}
    if(parent!==b){
      parent=b;invalidate();
      if(b&&lastReleasePin!==b.releasePin){
        lastReleasePin=b.releasePin;
        if(!scope){resetDraft();setMinute(frozenAt,b.release.declared_review_minute);}
        else drawScope();
      }
    }
    const current=alive()&&!busy&&!snapshot().busy&&!!b,drafting=current&&!scope;
    retainRequest.disabled=!drafting||!incomingRequest||!requestConsent.checked||requests.has(incomingRequestPin)||
      requests.size>=F.MAX_TARGETS||exclusions.has(key(incomingRequest??{}));
    removeRequest.disabled=!drafting||!requests.has(removeRequestPick.value)||!removeRequestConsent.checked;
    exclude.disabled=!drafting||!excludePick.value||!hex(excludePin.value.trim())||!excludeConsent.checked;
    removeExclude.disabled=!drafting||!exclusions.has(removeExcludePick.value)||!removeExcludeConsent.checked;
    freeze.disabled=!drafting||!coordinator.value.trim()||!hex(reviewPin.value.trim())||!frozenAt.value||!confirm.checked;
    restoreScope.disabled=!current||!!scope||!incomingScope||!restoreScopeConsent.checked;
    saveScope.disabled=!current||!scope;
    reset.disabled=!current||!resetConsent.checked;
    init.disabled=!current||!scope||!!history||!initConsent.checked;
    saveHistory.disabled=!current||!history;
    restoreHistory.disabled=!current||!scope||!incomingHistory||!restoreHistoryConsent.checked;
    append.disabled=!current||!scope||!history||!incomingCheckpoint||!received.value||!appendConsent.checked;
    compute.disabled=!current||!scope||!history||!computeConsent.checked;
    saveReport.disabled=!current||!report;runtimePanel?.refresh();
  }
  for(const c of [confirm,requestConsent,removeRequestConsent,excludeConsent,removeExcludeConsent,restoreScopeConsent,resetConsent,
    initConsent,restoreHistoryConsent,appendConsent,computeConsent])c.onchange=refresh;
  for(const n of [coordinator,reviewPin,frozenAt])n.oninput=editDraft;
  excludePin.oninput=()=>{excludeConsent.checked=false;refresh();};excludePick.onchange=excludeReason.onchange=()=>{excludeConsent.checked=false;refresh();};
  removeRequestPick.onchange=()=>{removeRequestConsent.checked=false;refresh();};removeExcludePick.onchange=()=>{removeExcludeConsent.checked=false;refresh();};
  received.oninput=()=>{revision++;appendConsent.checked=false;refresh();};
  retainRequest.onclick=()=>{
    if(retainRequest.disabled)return;
    const v=incomingRequest,h=incomingRequestPin;
    if([...requests.values()].some(e=>key(e.request)===key(v)&&e.request.target_id===v.target_id)){
      msg.textContent='Exact assignment and target label already selected.';return;
    }
    requests.set(h,{request:v,request_sha256:h});requestFile.clear();editDraft();
    msg.textContent='Selected request retained in draft inventory.';
  };
  removeRequest.onclick=()=>{if(!removeRequest.disabled){requests.delete(removeRequestPick.value);removeRequestConsent.checked=false;editDraft();}};
  exclude.onclick=()=>{
    if(exclude.disabled)return;const r=releaseRows().find(x=>key(x)===excludePick.value);
    if(!r)return;
    exclusions.set(key(r),{project_id:r.project_id,skill_name:r.skill_name,reason:excludeReason.value,review_record_sha256:excludePin.value.trim()});
    excludeConsent.checked=false;excludePin.value='';editDraft();
  };
  removeExclude.onclick=()=>{if(!removeExclude.disabled){exclusions.delete(removeExcludePick.value);removeExcludeConsent.checked=false;editDraft();}};
  freeze.onclick=async()=>{
    if(freeze.disabled)return;let at;try{at=minute(frozenAt.value);}catch(_){msg.textContent='Invalid declared inventory freeze UTC minute.';return;}
    const b=basis(),ticket=revision,spec={coordinator_id:coordinator.value.trim(),inventory_review_sha256:reviewPin.value.trim(),
      declared_frozen_minute:at,requests:[...requests.values()],exclusions:[...exclusions.values()]};
    busy=true;refresh();
    try{
      const v=await F.makeTargetFleetScope(b,spec,true);
      if(!alive()||ticket!==revision||!confirm.checked)return;
      retainScope(v);msg.textContent='Exact complete target fleet scope frozen. Retain the independent digest.';
    }catch(_){if(alive())msg.textContent='Fleet inventory refused. Every current release needs exact requests or one explicit reviewed exclusion; verify request lineage and target mappings.';}
    finally{busy=false;confirm.checked=false;refresh();}
  };
  saveScope.onclick=()=>{if(!saveScope.disabled)downloadJson(download,'owg-company-target-fleet-scope.json',scope);};
  restoreScope.onclick=async()=>{
    if(restoreScope.disabled)return;const b=basis(),v=incomingScope,h=incomingScopePin,ticket=revision;busy=true;refresh();
    try{
      await F.verifyTargetFleetScope(b,v,h);if(!alive()||ticket!==revision||!restoreScopeConsent.checked)return;
      retainScope(v);scopeFile.clear();msg.textContent='Exact original target fleet scope restored.';
    }catch(_){if(alive())msg.textContent='Scope restore refused. Check original portfolio and release history.';}
    finally{busy=false;restoreScopeConsent.checked=false;refresh();}
  };
  reset.onclick=()=>{if(!reset.disabled){resetAll();resetConsent.checked=false;refresh();msg.textContent='Fleet state cleared. Retain original exported histories separately.';}};
  init.onclick=async()=>{
    if(init.disabled)return;const b=basis(),s=scope,ticket=revision;busy=true;refresh();
    try{const h=await F.makeTargetFleetHistory(b,s,s.fleet_scope_sha256,[],true);
      if(alive()&&ticket===revision&&initConsent.checked)retainHistory(h);}
    catch(_){if(alive())msg.textContent='Fleet history initialization refused.';}finally{busy=false;initConsent.checked=false;refresh();}
  };
  saveHistory.onclick=()=>{if(!saveHistory.disabled)downloadJson(download,'owg-PRIVATE-target-fleet-history.json',history);};
  restoreHistory.onclick=async()=>{
    if(restoreHistory.disabled)return;const b=basis(),s=scope,v=incomingHistory,p=incomingHistoryPin,old=history,ticket=revision;busy=true;refresh();
    try{
      await F.inspectTargetFleetHistory(b,s,s.fleet_scope_sha256,v,p);
      if(old)need(F.extendsTargetFleetHistory(old,v),'Restore must extend the same exact retained history.');
      if(!alive()||ticket!==revision||!restoreHistoryConsent.checked)return;
      retainHistory(v);historyFile.clear();
    }catch(_){if(alive())msg.textContent='Fleet history restore refused. Existing history cannot be shortened or rewritten.';}
    finally{busy=false;restoreHistoryConsent.checked=false;refresh();}
  };
  append.onclick=async()=>{
    if(append.disabled)return;let at;try{at=minute(received.value);}catch(_){msg.textContent='Invalid declared receipt UTC minute.';return;}
    const b=basis(),s=scope,h=history,v=incomingCheckpoint,p=incomingCheckpointPin,ticket=revision;busy=true;refresh();
    try{
      const next=await F.appendTargetFleetReturn(b,s,s.fleet_scope_sha256,h,h.fleet_history_sha256,
        {checkpoint:v,checkpoint_sha256:p,declared_received_minute:at,supersedes_checkpoint_sha256:F.previousCheckpointPin(h,v)},true);
      if(!alive()||ticket!==revision||!appendConsent.checked)return;
      retainHistory(next);checkpointFile.clear();
      if(b.release.declared_review_minute<at)msg.textContent+=' Recompute company release status at or after this receipt.';
    }catch(_){if(alive())msg.textContent='Target return refused. Check original request, exact independent checkpoint pin, capture history and increasing receipt minute.';}
    finally{busy=false;appendConsent.checked=false;refresh();}
  };
  function drawReport(r){
    const targetState=select([['','All target states'],...F.TARGET_STATES.map(s=>[s,words(s)])]),
      project=select([['','All projects'],...[...new Set(r.targets.map(t=>t.project_id))].sort().map(p=>[p,p])]),
      prev=button('Previous target review page'),next=button('Next target review page'),list=node('div');let page=0;
    function draw(){
      if(report!==r||!alive())return;
      const rows=r.targets.filter(t=>(!targetState.value||t.target_state===targetState.value)&&(!project.value||t.project_id===project.value));
      const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      list.replaceChildren(node('p',rows.length+' displayed of '+r.selected_target_assignment_count+' selected target assignments; page '+(page+1)+' / '+pages+'.'),
        table(['Assignment / target','Current release','Selected-file state','Age (minutes)','Latest discrepancies','Historical discrepancies'],rows.slice(page*PAGE,(page+1)*PAGE).map(t=>[
          t.project_id+' / '+t.skill_name+' / '+t.target_id,words(t.current_release_state),words(t.target_state),t.latest_capture_age_minutes??'Unknown',
          t.latest_discrepant_slots.map(s=>words(s.slot)+': '+words(s.match_state)).join('; ')||'None retained',t.historical_discrepancy_capture_count])));
    }
    targetState.onchange=project.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    reportHost.replaceChildren(node('p',r.returned_target_assignment_count+' / '+r.selected_target_assignment_count+' selected target assignments have retained observations. '+
      r.assignments_requiring_new_selection_count+' assignments have a current release not included in the original selection.'),
      table(['Assignment coverage state','Assignments'],Object.entries(r.assignment_state_counts).map(([k,v])=>[words(k),v])),
      table(['Selected target state','Target assignments'],Object.entries(r.target_state_counts).map(([k,v])=>[words(k),v])),
      table(['Assignment','Frozen target count','Current target coverage','Historical discrepancies'],r.rows.map(x=>[
        x.project_id+' / '+x.skill_name,x.selected_target_count??'Unknown',words(x.assignment_target_state),x.historical_discrepancy_capture_count])),
      field('Filter selected target state',targetState),field('Filter original project',project),prev,next,list,
      node('p','Matching selected local files do not establish actual deployment, effective client configuration, source outcomes or permission. Unselected target population remains unknown.'));draw();
  }
  compute.onclick=async()=>{
    if(compute.disabled)return;const b=basis(),s=scope,h=history,ticket=revision;busy=true;report=null;reportHost.replaceChildren();refresh();
    try{
      const v=await F.makeTargetFleetReport(b,s,s.fleet_scope_sha256,h,h.fleet_history_sha256,true);
      if(!alive()||ticket!==revision||!computeConsent.checked)return;
      report=v;drawReport(v);msg.textContent='Exact target fleet review SHA-256: '+v.report_sha256+'.';
    }catch(_){if(alive())msg.textContent='Fleet review refused. Check the original histories and current declared review minute.';}
    finally{busy=false;computeConsent.checked=false;refresh();}
  };
  saveReport.onclick=()=>{if(!saveReport.disabled)downloadJson(download,'owg-company-target-fleet-review.json',report);};
  const draft=box('Freeze a complete reviewed selected target inventory');
  draft.append(requestFile.host,field('I explicitly retain this exact selected target request.',requestConsent),retainRequest,
    field('Selected request to remove from draft',removeRequestPick),field('I explicitly remove this selected request from the draft.',removeRequestConsent),removeRequest,
    field('Released assignment without selected target',excludePick),field('Reviewed no-selected-target reason',excludeReason),
    field('Independent exclusion review SHA-256',excludePin),field('I explicitly retain this assignment without selected targets; population remains unknown.',excludeConsent),exclude,
    field('Selected exclusion to remove from draft',removeExcludePick),field('I explicitly remove this selected exclusion from the draft.',removeExcludeConsent),removeExclude,
    draftHost,field('Opaque target inventory coordinator ID',coordinator),field('Independent target inventory review SHA-256',reviewPin),
    field('Declared fleet inventory frozen UTC minute',frozenAt),field('I explicitly freeze the complete original assignment population and selected target requests.',confirm),freeze);
  const retained=box('Retain or restore exact target fleet inventory and history');
  retained.append(scopeFile.host,field('I explicitly retain this original target fleet scope.',restoreScopeConsent),restoreScope,scopeHost,saveScope,
    field('I explicitly initialize a new empty target fleet history.',initConsent),init,historyFile.host,
    field('I explicitly restore exact target fleet history without shortening or rewriting it.',restoreHistoryConsent),restoreHistory,saveHistory,historyHost);
  const runtimeHost=node('div');root.append(draft,retained,checkpointFile.host,incomingHost,field('Declared target checkpoint received UTC minute',received),
    field('I explicitly retain this checkpoint and supersede the exact prior target checkpoint.',appendConsent),append,
    field('I explicitly reconcile every frozen assignment and selected target.',computeConsent),compute,msg,reportHost,saveReport,
    field('I exported any needed artifacts and explicitly clear this fleet and draft.',resetConsent),reset,runtimeHost);
  host.append(root);
  runtimePanel=mountRuntimeLink(runtimeHost,{snapshot:()=>({basis:basis(),scope,history,report,busy:busy||snapshot().busy}),download,isCurrent:alive});
  refresh();drawDraft();return {refresh,clear(){runtimePanel?.clear();runtimePanel=null;disposed=true;revision++;scope=null;history=null;report=null;requests.clear();exclusions.clear();root.replaceChildren();}};
}
