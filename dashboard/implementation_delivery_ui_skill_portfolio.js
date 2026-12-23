/* Company-level implementation review portfolio. Entirely offline, explicit
 * independent pin retention, no live assignment or production write path.
 */
import * as P from './implementation_delivery_skill_portfolio.js';
import {mountPortfolioOwnerCoordinator} from './implementation_delivery_ui_skill_portfolio_owner.js';
import {mountCompanyReleaseCoordinator} from './implementation_delivery_ui_skill_release_review.js';
import {canonical,equal,requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const PAGE=20;
const title=x=>String(x??'Unknown').replaceAll('_',' ');
function utcInput(minute){const n=node('input');n.type='datetime-local';n.step='60';if(Number.isSafeInteger(minute))n.value=new Date(minute*60000).toISOString().slice(0,16);return n;}
function utcMinute(value){
  need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value),'Enter a declared UTC minute.');
  const ms=Date.parse(value+'Z');need(Number.isFinite(ms)&&ms>=0&&new Date(ms).toISOString().slice(0,16)===value,'Invalid declared UTC minute.');
  return ms/60000;
}
function replaceOptions(control,options,value){
  control.replaceChildren();
  for(const [k,v] of options){const o=node('option',v);o.value=k;control.append(o);}
  if(value!==undefined)control.value=value;
}
export function mountPortfolioScopeExport(host,{inputs,ledger,ledgerPin,report,reportPin,download,isCurrent=()=>true}){
  const root=section('owgPortfolioScopeExport','Freeze a complete company implementation portfolio scope',
    'Export the entire reviewed fleet assignment denominator, including unselected or not-yet-eligible assignments. This minimized scope is a declaration based on the exact retained fleet report, not independent proof of completeness.');
  let busy=false,disposed=false,scope=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const consent=check(),create=button('Freeze complete fleet implementation portfolio scope'),
    save=button('Download minimized fleet portfolio scope'),msg=status('');
  function refresh(){create.disabled=!alive()||busy||!consent.checked;save.disabled=!alive()||busy||!scope;}
  consent.onchange=refresh;
  create.onclick=async()=>{
    if(create.disabled)return;busy=true;scope=null;refresh();
    try{
      const v=await P.makePortfolioScope(inputs,ledger,ledgerPin,report,reportPin,true);
      if(!alive()||!consent.checked)return;
      scope=v;msg.textContent='Scope SHA-256: '+v.scope_sha256+'. '+v.assignment_count+' frozen assignments across '+v.project_count+
        ' projects; '+v.eligible_assignment_count+' eligible for separate shadow design. Retain the pin independently.';
    }catch(_){if(alive())msg.textContent='Scope refused. Check the original complete reviewed fleet evidence.';}
    finally{busy=false;consent.checked=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-company-implementation-portfolio-scope.json',scope);};
  root.append(field('I explicitly retain the complete original fleet assignment scope.',consent),create,msg,save);
  host.append(root);refresh();return {clear(){disposed=true;scope=null;root.replaceChildren();}};
}
export function mountProjectPortfolioExport(host,{inputs,entries,report,reportPin,review,reviewPin,sourceEvidence,getAction,download,isCurrent=()=>true}){
  const root=section('owgPortfolioProjectExport','Return minimized project implementation findings to the company portfolio',
    'Use the exact original minimized portfolio scope and its independently retained pin. Recompute the complete local project review before exporting counts, blocker reasons and optional selected follow-up actions. Original cases, source data and skill text stay local.');
  let busy=false,disposed=false,revision=0,value=null,exportActionPin=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const custodian=input('','Opaque project custodian ID',96),reviewRecord=input('','Independent project summary review SHA-256',64),
    minute=utcInput(),include=check(),consent=check(),create=button('Recompute minimized project portfolio return'),
    save=button('Download minimized project portfolio return'),msg=status('');
  const scope=pinnedFile('Original complete fleet portfolio scope',{verify:P.inspectPortfolioScope,
    onLoad:(v)=>{minute.value=new Date(v.following_review_minute*60000).toISOString().slice(0,16);invalidate();},onInvalidate:()=>invalidate()});
  function action(){return include.checked?getAction():null;}
  function invalidate(){revision++;value=null;consent.checked=false;msg.textContent='Project return inputs changed; recompute before exporting.';refresh();}
  function refresh(){
    const a=action();
    if(value&&exportActionPin!==(a?.handoff_sha256??null)){value=null;consent.checked=false;}
    create.disabled=!alive()||busy||!scope.value||!custodian.value.trim()||!hex(reviewRecord.value.trim())||!minute.value||
      (include.checked&&!a)||!consent.checked;
    save.disabled=!alive()||busy||!value;
  }
  custodian.oninput=reviewRecord.oninput=minute.oninput=include.onchange=invalidate;consent.onchange=refresh;
  create.onclick=async()=>{
    if(create.disabled)return;
    const ticket=revision,a=action(),s=scope.value,scopePin=scope.pin,actionPin=a?.handoff_sha256??null;
    let declared_review_minute;
    try{declared_review_minute=utcMinute(minute.value);}catch(_){msg.textContent='Enter a valid declared UTC minute.';return;}
    busy=true;value=null;refresh();
    try{
      const v=await P.makeProjectReturn(s,scopePin,inputs,entries,report,reportPin,review,reviewPin,sourceEvidence,a,actionPin,
        {custodian_id:custodian.value.trim(),review_record_sha256:reviewRecord.value.trim(),declared_review_minute},true);
      if(!alive()||ticket!==revision||!consent.checked||(action()?.handoff_sha256??null)!==actionPin)return;
      value=v;exportActionPin=actionPin;msg.textContent='Project return SHA-256: '+v.project_return_sha256+'. '+v.skill_count+
        ' selected skill assignments, '+v.returned_case_count+' / '+v.case_count+' returned cases. Keep independent pins and originals.';
    }catch(_){if(alive())msg.textContent='Project return refused. Check the original portfolio scope, exact project versions, reviewed evidence and selected handoff.';}
    finally{busy=false;consent.checked=false;refresh();}
  };
  save.onclick=()=>{refresh();if(!save.disabled)downloadJson(download,'owg-company-implementation-project-return.json',value);};
  root.append(scope.host,field('Opaque project custodian ID',custodian),field('Independent project summary review SHA-256',reviewRecord),
    field('Declared project review UTC minute',minute),field('Include the current exact selected implementation action handoff if present',include),
    field('I explicitly recompute and retain a minimized project summary; no source truth or deployment approval is asserted.',consent),create,msg,save);
  host.append(root);refresh();return {refresh,clear(){disposed=true;revision++;value=null;root.replaceChildren();}};
}
export function mountImplementationPortfolio(host,{download}){
  const root=section('owgImplementationPortfolio','Company implementation portfolio',
    'Track implementation evidence across the complete frozen fleet scope. Only independently retained minimized project summaries are loaded. Central validation checks their exact pins, assignment scope, counts and supersession, not the original private observations or actual outcomes.');
  let disposed=false,busy=false,revision=0,ledger=null,report=null,incoming=null,incomingPin=null,restoreValue=null,ownerPanel=null,releasePanel=null;
  const alive=()=>!disposed&&root.isConnected;
  const msg=status('Load a minimized complete fleet scope and its independently retained pin.'),
    initConsent=check(),init=button('Initialize empty company portfolio history'),
    saveLedger=button('Download private company portfolio history'),
    restoreConsent=check(),restore=button('Restore exact company portfolio history'),
    received=utcInput(),appendConsent=check(),append=button('Retain exact project portfolio return'),
    reviewMinute=utcInput(),reviewConsent=check(),compute=button('Recompute complete company implementation portfolio'),
    saveReport=button('Download minimized company portfolio report'),reportHost=node('div'),historyHost=node('div'),incomingHost=node('div');
  function clearReport(){report=null;reviewConsent.checked=false;reportHost.replaceChildren();}
  function change(){revision++;clearReport();appendConsent.checked=false;restoreConsent.checked=false;refresh();}
  function reset(){
    revision++;ledger=null;report=null;incoming=null;incomingPin=null;restoreValue=null;
    initConsent.checked=appendConsent.checked=restoreConsent.checked=reviewConsent.checked=false;
    historyHost.replaceChildren();incomingHost.replaceChildren();reportHost.replaceChildren();refresh();
  }
  const scope=pinnedFile('Original minimized complete fleet portfolio scope',{verify:P.inspectPortfolioScope,
    onLoad:v=>{reset();incomingFile.clear();restoreFile.clear();received.value=reviewMinute.value=new Date(v.following_review_minute*60000).toISOString().slice(0,16);refresh();},
    onInvalidate:()=>{reset();incomingFile.clear();restoreFile.clear();}});
  const incomingFile=pinnedFile('Original minimized project implementation portfolio return',{verify:async(v,h)=>{
    need(scope.value,'Load the original scope first.');await P.inspectProjectReturn(scope.value,scope.pin,v,h);
  },onLoad:(v,h)=>{incoming=v;incomingPin=h;revision++;appendConsent.checked=false;
    received.value=new Date(Math.max(v.declared_review_minute,scope.value.following_review_minute)*60000).toISOString().slice(0,16);
    drawIncoming();refresh();},onInvalidate:()=>{incoming=null;incomingPin=null;revision++;appendConsent.checked=false;incomingHost.replaceChildren();refresh();}});
  const restoreFile=pinnedFile('Original private company portfolio history',{verify:async(v,h)=>{
    need(scope.value,'Load original scope first.');await P.inspectPortfolioLedger(scope.value,scope.pin,v,h);
  },onLoad:v=>{restoreValue=v;revision++;restoreConsent.checked=false;refresh();},onInvalidate:()=>{restoreValue=null;revision++;restoreConsent.checked=false;refresh();}});
  function refresh(){
    const current=alive()&&!busy&&!!scope.value;
    init.disabled=!current||!!ledger||!initConsent.checked;
    saveLedger.disabled=!current||!ledger;
    restore.disabled=!current||!restoreValue||!restoreConsent.checked;
    append.disabled=!current||!ledger||!incoming||!received.value||!appendConsent.checked;
    compute.disabled=!current||!ledger||!reviewMinute.value||!reviewConsent.checked;
    saveReport.disabled=!current||!report;ownerPanel?.refresh();releasePanel?.refresh();
  }
  initConsent.onchange=appendConsent.onchange=restoreConsent.onchange=reviewConsent.onchange=refresh;
  received.oninput=()=>{revision++;appendConsent.checked=false;refresh();};
  reviewMinute.oninput=()=>{revision++;clearReport();refresh();};
  function retainLedger(v){
    ledger=v;change();drawHistory();drawIncoming();
    const last=Math.max(scope.value.following_review_minute,...v.events.map(e=>e.declared_received_minute));
    let current=null;try{current=utcMinute(reviewMinute.value);}catch(_){}
    if(current===null||current<last)reviewMinute.value=new Date(last*60000).toISOString().slice(0,16);
    msg.textContent='Portfolio ledger SHA-256: '+v.ledger_sha256+'. Retain independently.';
  }
  init.onclick=async()=>{
    if(init.disabled)return;const ticket=revision,s=scope.value,p=scope.pin;busy=true;refresh();
    try{const v=await P.makePortfolioLedger(s,p,[],true);if(alive()&&ticket===revision&&initConsent.checked)retainLedger(v);}
    catch(_){if(alive())msg.textContent='Empty history initialization refused.';}
    finally{busy=false;initConsent.checked=false;refresh();}
  };
  saveLedger.onclick=()=>{if(!saveLedger.disabled)downloadJson(download,'owg-PRIVATE-company-implementation-portfolio-history.json',ledger);};
  restore.onclick=async()=>{
    if(restore.disabled)return;const ticket=revision,s=scope.value,p=scope.pin,v=restoreValue,old=ledger;busy=true;refresh();
    try{
      await P.inspectPortfolioLedger(s,p,v,v.ledger_sha256);
      if(old)need(old.events.length<=v.events.length&&old.events.every((e,i)=>equal(e,v.events[i])),
        'Restored history must extend exact existing history.');
      if(alive()&&ticket===revision&&restoreConsent.checked)retainLedger(v);
    }catch(_){if(alive())msg.textContent='History restore refused. It may not shorten, reorder, or rewrite the currently retained history.';}
    finally{busy=false;restoreConsent.checked=false;refresh();}
  };
  function drawIncoming(){
    if(!incoming){incomingHost.replaceChildren();return;}
    const supersedes=ledger?P.currentSupersession(ledger,incoming):[];
    incomingHost.replaceChildren(node('p','Selected project '+incoming.project_id+' · '+incoming.skill_count+' exact assignments · '+incoming.returned_case_count+
      ' / '+incoming.case_count+' returned cases.'),
      table(['Skill','Declared implementation state','Prior exact project return to supersede','Selected action'],
        incoming.rows.map(r=>[r.skill_name,title(r.review_state),supersedes.find(s=>s.skill_name===r.skill_name)?.prior_project_return_sha256??'None',
          r.selected_action?title(r.selected_action.action)+' / '+r.selected_action.owner_id:'Unassigned'])));
  }
  append.onclick=async()=>{
    if(append.disabled)return;
    let minute;try{minute=utcMinute(received.value);}catch(_){msg.textContent='Enter a valid declared receipt minute.';return;}
    const ticket=revision,s=scope.value,p=scope.pin,old=ledger,v=incoming,h=incomingPin;
    busy=true;refresh();
    try{
      const next=await P.appendProjectReturn(s,p,old,old.ledger_sha256,{project_return:v,project_return_sha256:h,
        declared_received_minute:minute,supersedes:P.currentSupersession(old,v)},true);
      if(!alive()||ticket!==revision||!appendConsent.checked)return;
      retainLedger(next);incomingFile.clear();
    }catch(_){if(alive())msg.textContent='Project return refused. Check exact lineage, independent pin, explicit prior assignments and increasing declared receipt minutes.';}
    finally{busy=false;appendConsent.checked=false;refresh();}
  };
  function drawHistory(){
    if(!ledger){historyHost.replaceChildren();return;}
    const v=ledger,filter=select([['','All retained projects'],...Array.from(new Set(v.events.map(e=>e.project_return.project_id))).sort().map(p=>[p,p])]),
      prev=button('Previous portfolio history page'),next=button('Next portfolio history page'),rows=node('div');let page=0;
    function draw(){
      if(ledger!==v||!alive())return;
      const events=v.events.filter(e=>!filter.value||e.project_return.project_id===filter.value).slice().reverse();
      const pages=Math.max(1,Math.ceil(events.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      rows.replaceChildren(node('p',events.length+' filtered of '+v.retained_return_count+' retained project returns; page '+(page+1)+' / '+pages+'.'),
        table(['Project','Declared received UTC','Skill assignments','Exact return pin','Superseded assignments'],
          events.slice(page*PAGE,(page+1)*PAGE).map(e=>[e.project_return.project_id,utcLabel(e.declared_received_minute),e.project_return.skill_count,
            e.project_return_sha256,e.supersedes.filter(r=>r.prior_project_return_sha256!==null).length])));
    }
    filter.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    historyHost.replaceChildren(field('Filter portfolio return history project',filter),prev,next,rows);draw();
  }
  compute.onclick=async()=>{
    if(compute.disabled)return;
    let minute;try{minute=utcMinute(reviewMinute.value);}catch(_){msg.textContent='Enter a valid declared review minute.';return;}
    const ticket=revision,s=scope.value,p=scope.pin,v=ledger;busy=true;clearReport();reviewConsent.checked=true;refresh();
    try{
      const r=await P.makePortfolioReport(s,p,v,v.ledger_sha256,minute,true);
      if(!alive()||ticket!==revision||!reviewConsent.checked)return;
      report=r;drawReport(r);msg.textContent='Exact company portfolio report SHA-256: '+r.report_sha256+'.';
    }catch(_){if(alive())msg.textContent='Portfolio reconciliation refused. Check the exact scope, complete history and declared review minute.';}
    finally{busy=false;reviewConsent.checked=false;refresh();}
  };
  function drawReport(r){
    const projects=Array.from(new Set(r.rows.map(x=>x.project_id))).sort(),filter=select([['','All projects'],...projects.map(p=>[p,p])]),
      stage=select([['','All implementation stages'],...P.STAGES.map(s=>[s,title(s)])]),
      owner=select([['','All owners'],['unassigned','Unassigned'],...r.owners.map(o=>['owner:'+o.owner_id,o.owner_id])]),
      due=select([['','All declared due states'],...Object.keys(r.action_due_counts).map(s=>[s,title(s)])]),
      prev=button('Previous portfolio assignment page'),next=button('Next portfolio assignment page'),listHost=node('div');
    let page=0;
    function draw(){
      if(report!==r||!alive())return;
      const rows=r.rows.filter(x=>(!filter.value||x.project_id===filter.value)&&(!stage.value||x.stage===stage.value)&&
        (!owner.value||owner.value==='unassigned'&&x.selected_next_action===null||owner.value==='owner:'+x.selected_next_action?.owner_id)&&
        (!due.value||x.action_due_state===due.value)).slice().sort((a,b)=>{
          const priority=x=>x.stage==='investigate_observed_risk'?0:x.action_due_state==='past_declared_due'?1:2;
          return priority(a)-priority(b)||a.project_id.localeCompare(b.project_id)||a.skill_name.localeCompare(b.skill_name);
        });
      const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      listHost.replaceChildren(node('p',rows.length+' displayed of '+r.assignment_count+' frozen assignments; page '+(page+1)+' / '+pages+'.'),
        table(['Project / skill','Implementation stage','Returned / reviewed cases','Next review action / owner','Declared due UTC','Blocker counts','Historical risk returns'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(x=>[x.project_id+' / '+x.skill_name,title(x.stage),
            x.reviewed_case_count===null?'Unknown':x.returned_case_count+' / '+x.reviewed_case_count,
            x.selected_next_action?title(x.selected_next_action.action)+' / '+x.selected_next_action.owner_id:'Unassigned',
            x.selected_next_action?utcLabel(x.selected_next_action.declared_due_minute)+' · '+title(x.action_due_state):'Unassigned',
            x.reason_counts.map(q=>title(q.code)+': '+q.case_count).join('; ')||'None retained',x.historical_risk_return_count])));
    }
    filter.onchange=stage.onchange=owner.onchange=due.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    reportHost.replaceChildren(node('p',r.reviewed_assignment_count+' / '+r.assignment_count+' frozen assignments have retained project review summaries. '+
      r.eligible_unreviewed_assignment_count+' eligible assignments await project review.'),
      node('p',r.returned_case_count+' / '+r.reviewed_case_count+' assignment-scoped frozen cases returned; '+r.missing_case_count+
        ' missing in reviewed assignments. Unreviewed assignments have unknown case populations. These are not unique people or success rates.'),
      node('p',r.assignments_with_historical_risk_count+' assignments have at least one retained historical risk return. A newer review does not erase historical evidence.'),
      table(['Implementation stage','Assignments'],P.STAGES.map(s=>[title(s),r.stage_counts[s]])),
      table(['Declared action due state','Assignments'],Object.entries(r.action_due_counts).map(([k,v])=>[title(k),v])),
      table(['Opaque action owner','Assigned review actions','Risk investigations','Past declared due'],r.owners.map(x=>[x.owner_id,x.assignment_count,x.risk_assignment_count,x.past_declared_due_count])),
      field('Filter portfolio project',filter),field('Filter implementation stage',stage),field('Filter declared action owner',owner),
      field('Filter declared due state',due),prev,next,listHost,
      node('p','Central reconciliation does not reconstruct the project evidence, check source authenticity or assign real tasks. No company approval or execution is granted.'));draw();
  }
  saveReport.onclick=()=>{if(!saveReport.disabled)downloadJson(download,'owg-company-implementation-portfolio-report.json',report);};
  const history=box('Retain or restore complete company portfolio history');
  history.append(field('I explicitly initialize a new empty history for this original frozen scope.',initConsent),init,restoreFile.host,
    field('I explicitly restore exact original history without shortening or rewriting current history.',restoreConsent),restore,saveLedger,historyHost);
  const returns=box('Retain project implementation findings');
  returns.append(incomingFile.host,incomingHost,field('Declared coordinator received UTC minute',received),
    field('I explicitly retain this exact project return and supersede the listed prior assignment returns.',appendConsent),append);
  const ownerHost=node('div'),releaseHost=node('div');root.append(scope.host,history,returns,field('Declared portfolio review UTC minute',reviewMinute),
    field('I explicitly reconcile the complete frozen fleet assignment population.',reviewConsent),compute,msg,reportHost,saveReport,ownerHost,releaseHost);
  host.append(root);
  ownerPanel=mountPortfolioOwnerCoordinator(ownerHost,{snapshot:()=>({scope:scope.value,scopePin:scope.pin,ledger,report,revision,busy}),download,isCurrent:alive});
  releasePanel=mountCompanyReleaseCoordinator(releaseHost,{snapshot:()=>({scope:scope.value,scopePin:scope.pin,ledger,report,revision,busy}),download,isCurrent:alive});
  refresh();return {clear(){releasePanel?.clear();releasePanel=null;ownerPanel?.clear();ownerPanel=null;disposed=true;revision++;ledger=null;report=null;incoming=null;restoreValue=null;root.replaceChildren();}};
}
