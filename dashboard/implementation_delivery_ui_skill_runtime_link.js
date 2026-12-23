/* Company target to existing local monitoring-store bridge. All reads are
 * user-triggered and go only to the existing same-origin dashboard routes.
 */
import * as L from './implementation_delivery_skill_runtime_link.js';
import {mountRunSource} from './implementation_delivery_ui_skill_run_source.js';
import {mountRuntimeComparison} from './implementation_delivery_ui_skill_runtime_comparison.js';
import {canonical,equal,requireValue as need} from './implementation_delivery_study.js';
import {parseStrictJson} from './implementation_delivery_operator.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v),validDep=v=>/^dep_[a-f0-9]{16}$/.test(v);
const words=x=>String(x??'Not supplied').replaceAll('_',' '),PAGE=20;
const MAX_RESPONSE=2*1024*1024;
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
async function boundedResponse(response){
  need(response.ok,'Existing local monitoring endpoint refused the read.');
  const length=response.headers.get('content-length');
  if(length!==null)need(/^\d+$/.test(length)&&Number(length)<=MAX_RESPONSE,'Local monitoring response exceeds budget.');
  const reader=response.body?.getReader();need(reader,'Local monitoring response stream unavailable.');
  let count=0;const chunks=[];
  try{
    while(true){
      const {done,value}=await reader.read();if(done)break;
      count+=value.byteLength;need(count<=MAX_RESPONSE,'Local monitoring response exceeds budget.');chunks.push(value);
    }
  }catch(error){try{await reader.cancel();}catch(_){}throw error;}
  finally{reader.releaseLock();}
  const raw=new Uint8Array(count);let at=0;
  for(const chunk of chunks){raw.set(chunk,at);at+=chunk.byteLength;}
  return parseStrictJson(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw));
}
async function localMonitoring(path,init,signal){
  need(path.startsWith('/v1/automation-monitoring/')&&!path.includes('://'),'Only the existing local monitoring API is supported.');
  await window.__owgAuthReady;
  need(!signal.aborted,'Local monitoring read cancelled.');
  const response=await fetch(path,{cache:'no-store',credentials:'same-origin',redirect:'error',...init,signal});
  return boundedResponse(response);
}
export function localRuntimePageReader(signal){
  return (deployment,filters)=>{
    need(validDep(deployment),'Invalid local deployment reference.');
    return localMonitoring('/v1/automation-monitoring/deployments/'+deployment+'/runs/search',{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(filters)
    },signal);
  };
}
async function deploymentIndex(signal){
  const v=await localMonitoring('/v1/automation-monitoring/portfolio?recent_days=30',{method:'GET'},signal);
  need(v.format==='openworkgraph.deployment-portfolio-evidence.v1'&&Array.isArray(v.deployments)&&v.deployments.length<=L.MAX_MAPPED&&
    v.deployment_count===v.deployments.length&&v.execution_authorized===false,'Unexpected local deployment portfolio.');
  const seen=new Set();
  return v.deployments.map(d=>{
    need(validDep(d.deployment_id)&&!seen.has(d.deployment_id)&&typeof d.name==='string'&&d.name.length<=120&&
      typeof d.runtime==='string'&&d.runtime.length<=40,'Invalid local retained deployment inventory.');
    seen.add(d.deployment_id);
    need(d.reported_spec_sha256===null||hex(d.reported_spec_sha256),'Invalid current reported spec digest.');
    return {deployment_id:d.deployment_id,name:d.name,runtime:d.runtime,reported_spec_sha256:d.reported_spec_sha256};
  });
}
async function localRunDetail(row,signal){
  const ref=row.reference;
  need(validDep(ref.deployment_id)&&hex(ref.run_sha256)&&typeof ref.run_id==='string'&&/^[\x20-\x7e]{1,128}$/.test(ref.run_id),'Invalid exact retained run reference.');
  const query=new URLSearchParams({run_id:ref.run_id,expected_sha256:ref.run_sha256});
  const v=await localMonitoring('/v1/automation-monitoring/deployments/'+ref.deployment_id+'/runs/detail?'+query.toString(),{method:'GET'},signal);
  need(equal(v.reference,ref)&&v.runtime_contacted===false&&v.business_outcomes_verified===false&&v.execution_authorized===false,
    'Exact retained run detail no longer matches.');
  const run=v.run;
  for(const k of ['run_id','started_at','finished_at','status','reported_spec_sha256','outcome_reported_verified'])need(equal(run[k],row[k]),'Retained run detail changed.');
  need(Array.isArray(run.steps)&&run.steps.length===row.step_count,'Retained run detail step population changed.');
  return run;
}
export function mountRuntimeLink(host,{snapshot,download,isCurrent=()=>true}){
  const root=section('owgNativeTargetRuntimeLink','Connect selected targets to retained automation run evidence',
    'Explicitly map selected target requests to existing local monitoring deployments, then collect complete retained run reports for one reviewed window. This uses the existing local monitoring database only, never contacts an AI client or source provider, and does not infer a production deployment.');
  let disposed=false,busy=false,revision=0,parent=null,parentScopePin=null,selected=new Map(),deployments=[],mapping=null,
    retained=new Map(),report=null,incomingMap=null,incomingMapPin=null,incomingSnapshot=null,incomingSnapshotPin=null,
    abort=null,detail=null,detailRow=null,detailBusy=false,sourceReview=null,comparisonReview=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const current=()=>snapshot(),basis=()=>current().basis??null;
  const msg=status('Freeze or restore a target fleet inventory and recompute its report first.'),
    draftHost=node('div'),mapHost=node('div'),retainedHost=node('div'),resultHost=node('div'),detailHost=node('div'),
    indexConsent=check(),readIndex=button('Read existing local deployment inventory'),
    targetPick=select([]),mode=select([['mapped','Explicitly mapped'],['unmapped','Explicitly unmapped']]),
    deploymentPick=select([['','Select retained deployment']]),deploymentId=input('','dep_…',20),
    useSpec=button('Use selected reported specification as proposed digest'),expectedSpec=input('','Reviewed expected reported spec SHA-256',64),
    mappingReview=input('','Independent target/runtime mapping review SHA-256',64),reason=select(L.UNMAPPED.map(x=>[x,words(x)])),
    rowConsent=check(),retainMapping=button('Retain selected target runtime mapping'),
    removePick=select([]),removeConsent=check(),remove=button('Remove selected mapping declaration from draft'),
    reviewer=input('','Opaque runtime mapping reviewer ID',96),reviewPin=input('','Independent mapping population review SHA-256',64),
    from=dateInput(),before=dateInput(),at=dateInput(),freezeConsent=check(),freeze=button('Freeze complete target runtime mapping'),
    saveMap=button('Download reviewed target runtime mapping'),restoreMapConsent=check(),restoreMap=button('Retain original runtime mapping'),
    collectPick=select([]),collectConsent=check(),collect=button('Read complete selected local run evidence'),
    savePick=select([]),saveSnapshot=button('Download private selected runtime snapshot'),
    importConsent=check(),importSnapshot=button('Retain original runtime snapshot'),
    removeSnapshotConsent=check(),removeSnapshot=button('Remove selected retained runtime snapshot'),
    computeConsent=check(),compute=button('Recompute complete target runtime coverage'),saveReport=button('Download minimized target runtime coverage'),
    clearConsent=check(),clear=button('Clear runtime mapping and retained snapshots');
  function stopRead(){abort?.abort();abort=null;}
  function invalidateReport(){revision++;report=null;computeConsent.checked=false;resultHost.replaceChildren();detail=null;detailRow=null;detailHost.replaceChildren();}
  function reset(){
    stopRead();mapping=null;retained.clear();selected.clear();deployments=[];incomingMap=null;incomingMapPin=null;incomingSnapshot=null;incomingSnapshotPin=null;
    invalidateReport();indexConsent.checked=rowConsent.checked=removeConsent.checked=freezeConsent.checked=restoreMapConsent.checked=
      collectConsent.checked=importConsent.checked=removeSnapshotConsent.checked=false;
    mapFile.clear();snapshotFile.clear();options(deploymentPick,[['','Select retained deployment']]);drawDraft();drawMapping();drawRetained();
  }
  const mapFile=pinnedFile('Original independently pinned runtime mapping',{verify:async(v,h)=>{
    const s=current(),rev=revision;need(s.basis&&s.scope,'Load exact target fleet scope first.');
    await L.verifyRuntimeMapping(s.basis,s.scope,s.scope.fleet_scope_sha256,v,h);need(rev===revision,'Target fleet scope changed.');
  },onLoad:(v,h)=>{incomingMap=v;incomingMapPin=h;revision++;restoreMapConsent.checked=false;refresh();},
    onInvalidate:()=>{incomingMap=null;incomingMapPin=null;revision++;restoreMapConsent.checked=false;refresh();}});
  const snapshotFile=pinnedFile('Original independently pinned runtime snapshot',{verify:async(v,h)=>{
    const m=mapping;need(m,'Load exact reviewed runtime mapping first.');await L.inspectRuntimeSnapshot(m,m.mapping_sha256,v,h);
    need(mapping===m,'Reviewed mapping changed.');
  },onLoad:(v,h)=>{incomingSnapshot=v;incomingSnapshotPin=h;revision++;importConsent.checked=false;refresh();},
    onInvalidate:()=>{incomingSnapshot=null;incomingSnapshotPin=null;revision++;importConsent.checked=false;refresh();}});
  function drawDraft(){
    const s=current(),rows=s.scope?.requests??[];
    options(targetPick,rows.map(e=>[e.request_sha256,e.request.project_id+' / '+e.request.skill_name+' / '+e.request.target_id]));
    options(removePick,[...selected.entries()].map(([h,v])=>[h,v.deployment_id??words(v.unmapped_reason)]));
    draftHost.replaceChildren(node('p',selected.size+' / '+rows.length+' selected target assignments have explicit draft mappings.'),
      table(['Selected target','Declared retained deployment','Expected reported spec','Unmapped reason'],rows.map(e=>{
        const m=selected.get(e.request_sha256);return [e.request.project_id+' / '+e.request.skill_name+' / '+e.request.target_id,
          m?.deployment_id??'None',m?.expected_reported_spec_sha256??'None',words(m?.unmapped_reason)];
      })));
  }
  function drawMapping(){
    if(!mapping){mapHost.replaceChildren();options(collectPick,[]);return;}
    options(collectPick,mapping.rows.filter(r=>r.deployment_id!==null&&!retained.has(r.request_sha256)).map(r=>[r.request_sha256,
      r.project_id+' / '+r.skill_name+' / '+r.target_id+' · '+r.deployment_id]));
    mapHost.replaceChildren(node('p','Exact reviewed mapping SHA-256: '+mapping.mapping_sha256),
      node('p',mapping.mapped_target_assignment_count+' mapped and '+mapping.unmapped_target_assignment_count+' explicitly unmapped target assignments. Retained run starts from '+utcLabel(mapping.window_from_minute)+' inclusive to '+utcLabel(mapping.window_before_minute)+' exclusive.'),
      table(['Selected target','Reviewed deployment','Expected reported spec'],mapping.rows.map(r=>[
        r.project_id+' / '+r.skill_name+' / '+r.target_id,r.deployment_id??words(r.unmapped_reason),r.expected_reported_spec_sha256??'None'])));
  }
  function drawRetained(){
    options(savePick,[...retained.entries()].map(([h,e])=>[h,e.snapshot.deployment_id+' · '+e.snapshot.retained_run_count+' retained runs']));
    retainedHost.replaceChildren(table(['Selected mapped deployment','Retained runs','Exact population pin','Snapshot pin'],[...retained.values()].map(e=>[
      e.snapshot.deployment_id,e.snapshot.retained_run_count,e.snapshot.population_sha256,e.snapshot_sha256])));
    drawMapping();
  }
  function refresh(){
    if(!alive())return;
    const s=current(),b=s.basis,scopePin=s.scope?.fleet_scope_sha256??null;
    if(parentScopePin!==scopePin){parentScopePin=scopePin;reset();if(s.scope&&b){
      setMinute(from,Math.max(s.scope.declared_frozen_minute,...s.scope.requests.map(e=>e.request.declared_issued_minute)));
      setMinute(before,b.release.declared_review_minute);setMinute(at,b.release.declared_review_minute);
    }}
    if(parent!==s.report){parent=s.report;stopRead();invalidateReport();}
    const available=alive()&&!busy&&!detailBusy&&!s.busy&&!!b&&!!s.scope,drafting=available&&!mapping,ready=available&&!!mapping;
    inspect.disabled=!ready||!retained.has(savePick.value);
    readIndex.disabled=!drafting||!indexConsent.checked;
    const mapped=mode.value==='mapped';
    for(const n of [deploymentPick,deploymentId,expectedSpec])n.disabled=!drafting||!mapped;
    useSpec.disabled=!drafting||!mapped||!deployments.some(d=>d.deployment_id===deploymentPick.value&&d.reported_spec_sha256);
    reason.disabled=!drafting||mapped;
    retainMapping.disabled=!drafting||!targetPick.value||selected.has(targetPick.value)||!hex(mappingReview.value.trim())||!rowConsent.checked||
      (mapped&&(!validDep(deploymentId.value.trim())||!hex(expectedSpec.value.trim())));
    remove.disabled=!drafting||!selected.has(removePick.value)||!removeConsent.checked;
    freeze.disabled=!drafting||selected.size!==s.scope?.requests.length||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!from.value||!before.value||!at.value||!freezeConsent.checked;
    saveMap.disabled=!ready;
    restoreMap.disabled=!drafting||!incomingMap||!restoreMapConsent.checked;
    collect.disabled=!ready||!collectPick.value||!collectConsent.checked;
    saveSnapshot.disabled=!ready||!retained.has(savePick.value);
    importSnapshot.disabled=!ready||!incomingSnapshot||retained.has(incomingSnapshot.request_sha256)||!importConsent.checked;
    removeSnapshot.disabled=!ready||!retained.has(savePick.value)||!removeSnapshotConsent.checked;
    compute.disabled=!ready||!s.history||!s.report||!computeConsent.checked;
    saveReport.disabled=!ready||!report;
    clear.disabled=!available||!clearConsent.checked;
    sourceReview?.refresh();comparisonReview?.refresh();
  }
  function edited(){revision++;freezeConsent.checked=false;rowConsent.checked=false;refresh();}
  for(const n of [reviewer,reviewPin,from,before,at,expectedSpec,mappingReview,deploymentId])n.oninput=edited;
  for(const n of [targetPick,mode,reason])n.onchange=edited;
  deploymentPick.onchange=()=>{deploymentId.value=deploymentPick.value;expectedSpec.value='';edited();};
  useSpec.onclick=()=>{
    if(useSpec.disabled)return;const d=deployments.find(x=>x.deployment_id===deploymentPick.value);deploymentId.value=d.deployment_id;expectedSpec.value=d.reported_spec_sha256;edited();
  };
  for(const c of [indexConsent,rowConsent,removeConsent,freezeConsent,restoreMapConsent,collectConsent,importConsent,removeSnapshotConsent,computeConsent,clearConsent])c.onchange=refresh;
  removePick.onchange=()=>{removeConsent.checked=false;refresh();};
  savePick.onchange=()=>{removeSnapshotConsent.checked=false;detailHost.replaceChildren();detail=null;detailRow=null;refresh();};
  collectPick.onchange=()=>{collectConsent.checked=false;refresh();};
  readIndex.onclick=async()=>{
    if(readIndex.disabled)return;const ticket=revision,controller=new AbortController();abort=controller;busy=true;refresh();
    try{
      const rows=await deploymentIndex(controller.signal);
      if(!alive()||ticket!==revision||!indexConsent.checked)return;
      deployments=rows;options(deploymentPick,[['','Select retained deployment'],...rows.map(d=>[d.deployment_id,d.deployment_id+' · '+d.name+' ('+d.runtime+')'])]);
      msg.textContent='Loaded '+rows.length+' existing local monitoring deployment references. No runtime was contacted.';
    }catch(_){if(alive())msg.textContent='Local deployment inventory read refused or unavailable.';}
    finally{if(abort===controller)abort=null;busy=false;indexConsent.checked=false;refresh();}
  };
  retainMapping.onclick=()=>{
    if(retainMapping.disabled)return;
    const mapped=mode.value==='mapped',id=deploymentId.value.trim();
    if(mapped&&[...selected.values()].some(v=>v.deployment_id===id)){msg.textContent='That deployment is already mapped to another selected target; disaggregate or leave unmapped.';return;}
    selected.set(targetPick.value,{request_sha256:targetPick.value,deployment_id:mapped?id:null,expected_reported_spec_sha256:mapped?expectedSpec.value.trim():null,
      mapping_review_sha256:mappingReview.value.trim(),unmapped_reason:mapped?null:reason.value});
    mappingReview.value='';expectedSpec.value='';deploymentId.value='';deploymentPick.value='';edited();drawDraft();refresh();
  };
  remove.onclick=()=>{if(!remove.disabled){selected.delete(removePick.value);removeConsent.checked=false;edited();drawDraft();refresh();}};
  function retainMap(v){mapping=v;retained.clear();invalidateReport();drawMapping();drawRetained();refresh();msg.textContent='Exact runtime mapping SHA-256: '+v.mapping_sha256+'. Retain independently.';}
  freeze.onclick=async()=>{
    if(freeze.disabled)return;const s=current(),ticket=revision;let spec;
    try{spec={reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),window_from_minute:minute(from.value),
      window_before_minute:minute(before.value),declared_review_minute:minute(at.value),selections:[...selected.values()]};}
    catch(_){msg.textContent='Enter valid exact UTC minutes for the selected monitoring window.';return;}
    busy=true;refresh();
    try{
      const v=await L.makeRuntimeMapping(s.basis,s.scope,s.scope.fleet_scope_sha256,spec,true);
      if(alive()&&ticket===revision&&freezeConsent.checked)retainMap(v);
    }catch(_){if(alive())msg.textContent='Runtime mapping refused. Check complete selected target population, unique deployment mappings, reviewed pins and window.';}
    finally{busy=false;freezeConsent.checked=false;refresh();}
  };
  saveMap.onclick=()=>{if(!saveMap.disabled)downloadJson(download,'owg-company-target-runtime-mapping.json',mapping);};
  restoreMap.onclick=async()=>{
    if(restoreMap.disabled)return;const s=current(),v=incomingMap,p=incomingMapPin,ticket=revision;busy=true;refresh();
    try{
      await L.verifyRuntimeMapping(s.basis,s.scope,s.scope.fleet_scope_sha256,v,p);
      if(alive()&&ticket===revision&&restoreMapConsent.checked){retainMap(v);mapFile.clear();}
    }catch(_){if(alive())msg.textContent='Mapping restore refused. Check exact original fleet scope and reviewed mapping.';}
    finally{busy=false;restoreMapConsent.checked=false;refresh();}
  };
  function addSnapshot(v,p){
    const total=[...retained.values()].reduce((n,e)=>n+e.snapshot.retained_run_count,0)+v.retained_run_count;
    need(total<=L.MAX_TOTAL_RUNS,'Combined retained run population exceeds local review budget.');
    retained.set(v.request_sha256,{snapshot:v,snapshot_sha256:p});invalidateReport();drawRetained();refresh();
  }
  collect.onclick=async()=>{
    if(collect.disabled)return;const m=mapping,requestPin=collectPick.value,ticket=revision,controller=new AbortController();
    abort=controller;busy=true;refresh();
    try{
      const v=await L.collectRuntimeSnapshot(m,m.mapping_sha256,requestPin,localRuntimePageReader(controller.signal),true);
      if(!alive()||ticket!==revision||!collectConsent.checked||mapping!==m)return;
      addSnapshot(v,v.snapshot_sha256);msg.textContent='Complete retained run snapshot SHA-256: '+v.snapshot_sha256+'. '+v.retained_run_count+' reported runs retained. Download privately.';
    }catch(_){if(alive())msg.textContent='Local run evidence read refused. Check deployment access, exact selected window and stable complete population; no partial snapshot was retained.';}
    finally{if(abort===controller)abort=null;busy=false;collectConsent.checked=false;refresh();}
  };
  saveSnapshot.onclick=()=>{if(!saveSnapshot.disabled)downloadJson(download,'owg-PRIVATE-target-runtime-snapshot.json',retained.get(savePick.value).snapshot);};
  importSnapshot.onclick=()=>{
    if(importSnapshot.disabled)return;
    try{addSnapshot(incomingSnapshot,incomingSnapshotPin);snapshotFile.clear();msg.textContent='Exact original runtime snapshot retained.';}
    catch(_){msg.textContent='Combined runtime snapshot budget exceeded.';}
    finally{importConsent.checked=false;refresh();}
  };
  removeSnapshot.onclick=()=>{
    if(!removeSnapshot.disabled){retained.delete(savePick.value);removeSnapshotConsent.checked=false;invalidateReport();drawRetained();refresh();}
  };
  function drawReport(r){
    const filter=select([['','All runtime evidence states'],...L.COVERAGE.map(x=>[x,words(x)])]),prev=button('Previous runtime coverage page'),
      next=button('Next runtime coverage page'),list=node('div');let page=0;
    function draw(){
      if(report!==r||!alive())return;
      const rows=r.rows.filter(x=>!filter.value||x.runtime_coverage_state===filter.value),pages=Math.max(1,Math.ceil(rows.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      list.replaceChildren(node('p',rows.length+' displayed of '+r.selected_target_assignment_count+' selected target assignments; page '+(page+1)+' / '+pages+'.'),
        table(['Assignment / target','Selected-file state','Runtime evidence','Expected / other / unknown spec','Reported outcomes true / false / unknown','Starts at/after original expiry'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(x=>[x.project_id+' / '+x.skill_name+' / '+x.target_id,words(x.target_state),words(x.runtime_coverage_state),
            x.reported_spec_counts?L.ATTRIBUTION.map(k=>x.reported_spec_counts[k]).join(' / '):'Unknown',
            x.outcome_flag_counts?['reported_true','reported_false','not_reported'].map(k=>x.outcome_flag_counts[k]).join(' / '):'Unknown',x.runs_starting_at_or_after_original_declared_expiry??'Unknown'])));
    }
    filter.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    resultHost.replaceChildren(node('p',r.collected_target_assignment_count+' / '+r.selected_target_assignment_count+' selected target assignments have complete retained run snapshots; '+
      r.known_retained_run_count+' reported runs in collected snapshots. Uncollected populations remain unknown.'),
      table(['Runtime coverage state','Selected targets'],Object.entries(r.coverage_counts).map(([k,v])=>[words(k),v])),
      field('Filter runtime coverage state',filter),prev,next,list,
      node('p','No reported outcome flag verifies a source outcome. Matching file bytes and a reported spec digest do not establish which skill actually ran.'));draw();
  }
  compute.onclick=async()=>{
    if(compute.disabled)return;const s=current(),m=mapping,all=[...retained.values()],ticket=revision;busy=true;report=null;resultHost.replaceChildren();refresh();
    try{
      const v=await L.makeRuntimeCoverage(s.basis,s.scope,s.scope.fleet_scope_sha256,s.history,s.history.fleet_history_sha256,
        s.report,s.report.report_sha256,m,m.mapping_sha256,all,true);
      if(!alive()||ticket!==revision||!computeConsent.checked)return;
      report=v;drawReport(v);msg.textContent='Exact target runtime coverage SHA-256: '+v.report_sha256+'.';
    }catch(_){if(alive())msg.textContent='Runtime coverage refused. Check original fleet report, exact reviewed mapping and retained snapshots.';}
    finally{busy=false;computeConsent.checked=false;refresh();}
  };
  saveReport.onclick=()=>{if(!saveReport.disabled)downloadJson(download,'owg-company-target-runtime-coverage.json',report);};
  const inspect=button('Inspect runs in selected retained snapshot');
  inspect.onclick=()=>{
    const s=retained.get(savePick.value)?.snapshot;if(!alive()||!s||busy||detailBusy)return;
    detail=null;detailRow=null;const list=node('div'),filter=select([['','All reported statuses'],...L.RUN_STATES.map(k=>[k,words(k)])]),
      prev=button('Previous retained run page'),next=button('Next retained run page'),runPick=select([]),consent=check(),
      read=button('Read exact retained run detail from local store'),detailResult=node('div');let page=0;
    const valid=()=>alive()&&retained.get(savePick.value)?.snapshot===s&&detailHost.contains(list);
    function draw(){
      if(!valid())return;const rows=s.rows.filter(x=>!filter.value||x.status===filter.value),pages=Math.max(1,Math.ceil(rows.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      const visible=rows.slice(page*PAGE,(page+1)*PAGE);options(runPick,visible.map(x=>[x.reference.run_sha256,x.run_id]));
      list.replaceChildren(node('p',rows.length+' displayed of '+s.retained_run_count+' retained runs; page '+(page+1)+' / '+pages+'.'),
        table(['Retained run reference','Reported start UTC','Reported status','Reported spec','Run digest'],visible.map(x=>[
          x.run_id,x.started_at,words(x.status),x.reported_spec_sha256??'Unknown',x.reference.run_sha256])));
      consent.checked=false;detailResult.replaceChildren();sync();
    }
    function sync(){read.disabled=!valid()||detailBusy||busy||!consent.checked||!runPick.value;}
    filter.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    runPick.onchange=()=>{consent.checked=false;detailResult.replaceChildren();sync();};consent.onchange=sync;
    read.onclick=async()=>{
      if(read.disabled)return;const row=s.rows.find(x=>x.reference.run_sha256===runPick.value),ticket=revision,controller=new AbortController();
      abort=controller;detailBusy=true;sync();refresh();detailResult.replaceChildren();
      try{
        const v=await localRunDetail(row,controller.signal);
        if(!valid()||ticket!==revision||!consent.checked||runPick.value!==row.reference.run_sha256)return;
        detail=v;detailRow=row;detailResult.replaceChildren(node('p','Exact retained report detail matched the selected run pin. Runtime/source truth remains unverified.'),
          table(['Reported step','Reported activity','Reported status','Reported UTC'],v.steps.map(x=>[x.step_id,x.activity,words(x.status),x.at])));
      }catch(_){if(valid())detailResult.replaceChildren(node('p','Exact retained run detail refused or changed. Recollect the complete original window.'));}
      finally{if(abort===controller)abort=null;detailBusy=false;consent.checked=false;sync();refresh();}
    };
    detailHost.replaceChildren(field('Filter retained reported run status',filter),prev,next,list,field('Selected exact run reference',runPick),
      field('I explicitly read the exact selected retained run detail from the local monitoring store.',consent),read,detailResult);draw();
  };
  clear.onclick=()=>{if(!clear.disabled){reset();clearConsent.checked=false;refresh();msg.textContent='Runtime mapping and snapshots cleared from this tab.';}};
  const draft=box('Review explicit mappings for all selected targets');
  draft.append(field('I explicitly read the existing local monitoring deployment inventory.',indexConsent),readIndex,
    field('Selected target assignment for mapping',targetPick),field('Mapping disposition',mode),field('Existing local deployment reference',deploymentPick),
    field('Reviewed exact deployment ID',deploymentId),useSpec,field('Reviewed expected reported spec SHA-256',expectedSpec),
    field('Reviewed unmapped reason',reason),field('Independent target/runtime mapping review SHA-256',mappingReview),
    field('I explicitly retain this selected target mapping or unmapped declaration.',rowConsent),retainMapping,
    field('Selected draft mapping to remove',removePick),field('I explicitly remove this draft mapping declaration.',removeConsent),remove,draftHost,
    field('Opaque runtime mapping reviewer ID',reviewer),field('Independent mapping population review SHA-256',reviewPin),
    field('Reported run start from UTC minute (inclusive)',from),field('Reported run start before UTC minute (exclusive)',before),
    field('Declared runtime mapping review UTC minute',at),field('I explicitly freeze the complete reviewed target runtime mapping.',freezeConsent),freeze);
  root.append(draft,mapFile.host,field('I explicitly retain this original reviewed runtime mapping.',restoreMapConsent),restoreMap,mapHost,saveMap,
    field('Selected mapped target to collect',collectPick),field('I explicitly read complete retained run evidence for this mapped target and window.',collectConsent),collect,
    snapshotFile.host,field('I explicitly retain this independently pinned original runtime snapshot.',importConsent),importSnapshot,retainedHost,
    field('Selected retained private runtime snapshot',savePick),saveSnapshot,inspect,detailHost,
    field('I explicitly remove this selected runtime snapshot from the draft; retain original evidence separately.',removeSnapshotConsent),removeSnapshot,
    field('I explicitly reconcile complete selected target runtime coverage.',computeConsent),compute,msg,resultHost,saveReport,
    field('I exported any needed artifacts and explicitly clear this runtime mapping and snapshots.',clearConsent),clear);
  host.append(root);
  sourceReview=mountRunSource(root,{current:()=>({mapping,retained:[...retained.values()],busy:busy||detailBusy||current().busy}),download,isCurrent:alive,readRun:localRunDetail,
    reviewLocal:async(idea,project,original,signal)=>{
      await window.__owgAuthReady;need(!signal.aborted,'Local review cancelled.');
      const path='/v1/automation-pipeline/'+encodeURIComponent(idea)+'/projects/'+encodeURIComponent(project)+'/source-check-review';
      return boundedResponse(await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:original,cache:'no-store',credentials:'same-origin',redirect:'error',signal}));
    }});
  comparisonReview=mountRuntimeComparison(root,{current:()=>({mapping,retained:[...retained.values()],busy:busy||detailBusy||current().busy}),download,isCurrent:alive});
  refresh();drawDraft();
  return {refresh,clear(){disposed=true;revision++;stopRead();sourceReview?.clear();comparisonReview?.clear();mapping=null;retained.clear();selected.clear();detail=null;detailRow=null;root.replaceChildren();}};
}
