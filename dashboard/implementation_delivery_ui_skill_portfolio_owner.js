/* Local owner work packet / status return workflow. No external task write. */
import * as O from './implementation_delivery_skill_portfolio_owner.js';
import {mountOwnerEvidence} from './implementation_delivery_ui_skill_owner_evidence.js';
import {canonical,equal,requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,area,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const PAGE=20,words=x=>String(x??'Unknown').replaceAll('_',' ');
function dateInput(minute){const n=node('input');n.type='datetime-local';n.step='60';setMinute(n,minute);return n;}
function setMinute(n,minute){n.value=Number.isSafeInteger(minute)?new Date(minute*60000).toISOString().slice(0,16):'';}
function minute(value,optional=false){
  if(optional&&!value)return null;
  need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value),'Enter a valid declared UTC minute.');
  const ms=Date.parse(value+'Z');need(Number.isFinite(ms)&&ms>=0&&new Date(ms).toISOString().slice(0,16)===value,'Invalid declared UTC minute.');return ms/60000;
}
function replaceOptions(control,options,value){
  control.replaceChildren();for(const [k,v] of options){const o=node('option',v);o.value=k;control.append(o);}if(value!==undefined)control.value=value;
}
function pinLines(value){
  const pins=value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  need(pins.length<=O.MAX_EVIDENCE_PINS&&pins.every(hex)&&new Set(pins).size===pins.length,'Use distinct exact SHA-256 references.');return pins.sort();
}
export function mountPortfolioOwner(host,{download}){
  const root=section('owgPortfolioOwner','Assigned implementation review owner',
    'Load your independently pinned purpose-limited work packet. Retain declared progress, reviewed blockers or a submitted review with exact evidence references. A status return is not proof of completed work or deployment approval.');
  let disposed=false,busy=false,revision=0,returned=null,packet=null,packetPin=null;
  const alive=()=>!disposed&&root.isConnected;
  const msg=status('Load the exact owner packet.'),workHost=node('div'),resultHost=node('div');
  const original=pinnedFile('Original selected owner work packet',{verify:O.inspectOwnerPacket,
    onLoad:(v,h)=>{packet=v;packetPin=h;revision++;returned=null;draw(v);},onInvalidate:()=>{packet=null;packetPin=null;revision++;returned=null;workHost.replaceChildren();resultHost.replaceChildren();}});
  function draw(v){
    const owner=box('Retain selected declared owner action statuses'),rows=node('div'),reviewPin=input('','Independent owner return review SHA-256',64),
      returnedAt=dateInput(v.declared_issued_minute),confirm=check(),create=button('Freeze selected owner status return'),
      save=button('Download minimized owner status return'),controls=new Map();
    const valid=()=>alive()&&packet===v;
    function selected(){return [...controls.values()].filter(x=>x.include.checked);}
    function refresh(){
      const current=valid()&&!busy;
      create.disabled=!current||!selected().length||!hex(reviewPin.value.trim())||!returnedAt.value||!confirm.checked||
        selected().some(x=>!hex(x.pin.value.trim())||!x.statusAt.value||(x.state.value==='blocked'||x.state.value==='declined')&&!x.blocker.value);
      save.disabled=!current||!returned;
      for(const x of controls.values()){
        for(const n of [x.state,x.statusAt,x.pin,x.refs,x.next])n.disabled=!x.include.checked;
        x.blocker.disabled=!x.include.checked||!['blocked','declined'].includes(x.state.value);
      }
    }
    function edit(){revision++;returned=null;confirm.checked=false;resultHost.replaceChildren();refresh();}
    for(const r of v.rows){
      const include=check(),state=select(O.STATUSES.map(s=>[s,words(s)]),'not_started'),statusAt=dateInput(v.declared_issued_minute),
        pin=input('','Independent action status review SHA-256',64),refs=area('','One exact retained evidence digest per line',1400),
        blocker=select([['','Select reviewed blocker'],...O.BLOCKERS.map(s=>[s,words(s)])]),next=dateInput(),item=box(r.project_id+' / '+r.skill_name);
      include.onchange=state.onchange=blocker.onchange=statusAt.oninput=pin.oninput=refs.oninput=next.oninput=edit;
      controls.set(r.action_sha256,{r,include,state,statusAt,pin,refs,blocker,next});
      item.append(node('p','Exact skill version '+r.desired_package_sha256+' · '+words(r.action)+' · '+words(r.implementation_stage)),
        node('p','Declared due: '+utcLabel(r.declared_due_minute)+'; reviewed cases: '+r.returned_case_count+' / '+r.reviewed_case_count+
          '; previous risk returns: '+r.historical_risk_return_count+'.'),
        table(['Reported reason','Cases'],r.reason_counts.map(x=>[words(x.code),x.case_count])),
        node('p','Separate reviews: '+r.required_separate_reviews.map(words).join('; ')),
        field('Select this exact action for a status return',include),field('Declared action status',state),
        field('Declared action status UTC minute',statusAt),field('Independent action status review SHA-256',pin),
        field('Reviewed blocker code (blocked or declined only)',blocker),field('Exact independently retained evidence SHA-256 references',refs),
        field('Optional next review UTC minute',next));
      rows.append(item);
    }
    reviewPin.oninput=returnedAt.oninput=edit;confirm.onchange=refresh;
    create.onclick=async()=>{
      if(create.disabled)return;let spec;
      try{spec={owner_id:v.owner_id,review_record_sha256:reviewPin.value.trim(),declared_return_minute:minute(returnedAt.value),
        statuses:selected().map(x=>({action_sha256:x.r.action_sha256,status:x.state.value,declared_status_minute:minute(x.statusAt.value),
          status_review_sha256:x.pin.value.trim(),blocker_code:['blocked','declined'].includes(x.state.value)?x.blocker.value:null,
          evidence_sha256s:pinLines(x.refs.value),next_review_due_minute:minute(x.next.value,true)}))};}
      catch(_){msg.textContent='Check declared UTC minutes and distinct exact evidence references.';return;}
      const ticket=revision,h=packetPin;busy=true;returned=null;resultHost.replaceChildren();refresh();
      try{
        const result=await O.makeOwnerReturn(v,h,spec,true);
        if(!valid()||ticket!==revision||!confirm.checked)return;
        returned=result;resultHost.replaceChildren(node('p','Return SHA-256: '+result.return_sha256+'. Retain independently.'),
          table(['Selected packet actions','Count'],[['Returned status declarations',result.returned_action_count],['Not returned',result.missing_action_count]]));
        msg.textContent='Owner status return prepared. A submitted review still requires a separate fresh project evidence review.';
      }catch(_){if(valid())msg.textContent='Status return refused. Check exact action scope, reviewed status, declared time order and required evidence.';}
      finally{busy=false;confirm.checked=false;refresh();}
    };
    save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-company-implementation-owner-return.json',returned);};
    owner.append(node('p','Selected opaque owner: '+v.owner_id+' · packet SHA-256: '+v.packet_sha256),
      rows,field('Independent owner return review SHA-256',reviewPin),field('Declared owner return UTC minute',returnedAt),
      field('I explicitly retain these owner status declarations only; no work completion or approval is verified.',confirm),create,save);
    workHost.replaceChildren(owner);resultHost.replaceChildren();refresh();
  }
  root.append(original.host,workHost,msg,resultHost);host.append(root);
  return {clear(){disposed=true;revision++;packet=null;returned=null;root.replaceChildren();}};
}

export function mountPortfolioOwnerCoordinator(host,{snapshot,download,isCurrent=()=>true}){
  const root=section('owgPortfolioOwnerCoordinator','Coordinate selected implementation owners',
    'Issue purpose-limited packets for current exact owner actions, retain returned status history, and reconcile it against the current portfolio. New project evidence supersedes an action digest, not the historical owner record.');
  let disposed=false,busy=false,revision=0,scopePin=null,parentRevision=null,parentReport=null,ownerLedger=null,
    followup=null,packet=null,loadedPacket=null,loadedPacketPin=null,loadedReturn=null,loadedReturnPin=null,restoreValue=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const msg=status('Recompute a company portfolio report to issue owner work packets.'),
    issueHost=node('div'),historyHost=node('div'),returnHost=node('div'),followHost=node('div'),
    initConsent=check(),init=button('Initialize empty owner status history'),saveHistory=button('Download private owner status history'),
    restoreConsent=check(),restore=button('Restore exact owner status history'),
    received=dateInput(),appendConsent=check(),append=button('Retain exact owner status return'),
    followConsent=check(),compute=button('Recompute complete owner follow-up'),saveFollowup=button('Download minimized owner follow-up');
  function activeBasis(){const s=snapshot();return s.scope&&s.ledger?{scope:s.scope,scopePin:s.scopePin,portfolioLedger:s.ledger,portfolioLedgerPin:s.ledger.ledger_sha256}:null;}
  function invalidateFollowup(){followup=null;followConsent.checked=false;followHost.replaceChildren();}
  function edit(){revision++;appendConsent.checked=false;restoreConsent.checked=false;invalidateFollowup();refresh();}
  const packetFile=pinnedFile('Original issued owner work packet',{verify:async(v,h)=>{
    const b=activeBasis();need(b,'Load exact portfolio history first.');
    const rev=snapshot().revision;await O.verifyOwnerPacket(b.scope,b.scopePin,b.portfolioLedger,b.portfolioLedgerPin,v,h);
    need(rev===snapshot().revision,'Portfolio history changed.');
  },onLoad:(v,h)=>{loadedPacket=v;loadedPacketPin=h;loadedReturn=null;loadedReturnPin=null;returnFile.clear();edit();drawIncoming();},
    onInvalidate:()=>{loadedPacket=null;loadedPacketPin=null;loadedReturn=null;loadedReturnPin=null;edit();drawIncoming();}});
  const returnFile=pinnedFile('Original independently pinned owner status return',{verify:async(v,h)=>{
    need(loadedPacket,'Load the original issued owner packet first.');
    await O.inspectOwnerReturn(loadedPacket,loadedPacketPin,v,h);
  },onLoad:(v,h)=>{loadedReturn=v;loadedReturnPin=h;setMinute(received,v.declared_return_minute);edit();drawIncoming();},
    onInvalidate:()=>{loadedReturn=null;loadedReturnPin=null;edit();drawIncoming();}});
  const ledgerFile=pinnedFile('Original private owner status history',{verify:async(v,h)=>{
    const b=activeBasis();need(b,'Load exact portfolio history first.');
    const rev=snapshot().revision;await O.inspectOwnerLedger(b.scope,b.scopePin,b.portfolioLedger,b.portfolioLedgerPin,v,h);
    need(rev===snapshot().revision,'Portfolio history changed.');
  },onLoad:v=>{restoreValue=v;edit();},onInvalidate:()=>{restoreValue=null;edit();}});
  function refresh(){
    if(!alive())return;
    const s=snapshot(),changedScope=scopePin!==s.scopePin,changedRevision=parentRevision!==s.revision;
    if(changedScope){
      scopePin=s.scopePin;ownerLedger=null;restoreValue=null;initConsent.checked=false;loadedPacket=null;loadedPacketPin=null;loadedReturn=null;loadedReturnPin=null;
      historyHost.replaceChildren();returnHost.replaceChildren();packetFile.clear();returnFile.clear();ledgerFile.clear();
    }
    if(parentRevision!==s.revision||changedScope){
      parentRevision=s.revision;revision++;packet=null;appendConsent.checked=false;restoreConsent.checked=false;
      invalidateFollowup();
    }
    if(parentReport!==s.report||changedRevision){parentReport=s.report;packet=null;drawIssue(s);}
    const current=alive()&&!busy&&!s.busy&&!!activeBasis();
    init.disabled=!current||!!ownerLedger||!initConsent.checked;
    saveHistory.disabled=!current||!ownerLedger;
    restore.disabled=!current||!restoreValue||!restoreConsent.checked;
    append.disabled=!current||!ownerLedger||!loadedPacket||!loadedReturn||!received.value||!appendConsent.checked;
    compute.disabled=!current||!ownerLedger||!s.report||!followConsent.checked;
    saveFollowup.disabled=!current||!followup;
  }
  function drawIssue(s){
    issueHost.replaceChildren();const r=s.report;if(!r)return;
    const assigned=r.rows.filter(x=>x.selected_next_action!==null);
    if(!assigned.length){issueHost.append(node('p','No current selected owner actions in this portfolio report.'));return;}
    const group=box('Prepare selected owner work packet'),owner=select(r.owners.map(o=>[o.owner_id,o.owner_id])),
      coordinator=input('','Opaque portfolio coordinator ID',96),reviewPin=input('','Independent owner packet review SHA-256',64),
      issued=dateInput(r.declared_review_minute),confirm=check(),make=button('Freeze selected owner work packet'),
      save=button('Download selected owner work packet'),listHost=node('div'),preview=node('div');
    let rows=[],localRevision=0,working=false;
    const valid=()=>alive()&&snapshot().report===r&&!snapshot().busy;
    function selection(){return rows.filter(x=>x.include.checked);}
    function sync(){
      make.disabled=!valid()||working||!selection().length||selection().length>O.MAX_PACKET_ACTIONS||!coordinator.value.trim()||
        !hex(reviewPin.value.trim())||!issued.value||!confirm.checked;save.disabled=!valid()||working||!packet;
    }
    function edited(){localRevision++;packet=null;confirm.checked=false;preview.replaceChildren();sync();}
    function drawSelection(){
      rows=assigned.filter(x=>x.selected_next_action.owner_id===owner.value).map(r=>({r,include:check()}));
      listHost.replaceChildren(...rows.map(x=>{x.include.onchange=edited;return field(x.r.project_id+' / '+x.r.skill_name+' · '+words(x.r.selected_next_action.action),x.include);}));
      edited();
    }
    owner.onchange=drawSelection;coordinator.oninput=reviewPin.oninput=issued.oninput=edited;confirm.onchange=sync;
    make.onclick=async()=>{
      if(make.disabled)return;let issuedMinute;try{issuedMinute=minute(issued.value);}catch(_){msg.textContent='Invalid declared packet issued minute.';return;}
      const b=activeBasis(),ticket=localRevision,selected=selection().map(x=>x.r),s0=snapshot(),ownerId=owner.value,
        coordinatorId=coordinator.value.trim(),pin=reviewPin.value.trim();working=true;packet=null;sync();
      try{
        const selected_assignments=await Promise.all(selected.map(async x=>({project_id:x.project_id,skill_name:x.skill_name,action_sha256:await O.actionIdentity(b.scopePin,x)})));
        const v=await O.makeOwnerPacket(b.scope,b.scopePin,b.portfolioLedger,b.portfolioLedgerPin,r,r.report_sha256,
          {owner_id:ownerId,coordinator_id:coordinatorId,review_record_sha256:pin,declared_issued_minute:issuedMinute,selected_assignments},true);
        if(!valid()||ticket!==localRevision||s0.revision!==snapshot().revision||!confirm.checked)return;
        packet=v;preview.replaceChildren(node('p','Exact selected packet SHA-256: '+v.packet_sha256+'.'),
          table(['Owner','Selected actions'],[[v.owner_id,v.action_count]]));msg.textContent='Owner work packet frozen. Retain exact original and pin; share only through authorized company channels.';
      }catch(_){if(valid())msg.textContent='Owner work packet refused. Check current exact owner actions, independent review and declared issue time.';}
      finally{working=false;confirm.checked=false;sync();}
    };
    save.onclick=()=>{if(!save.disabled&&valid()&&packet)downloadJson(download,'owg-company-implementation-owner-packet.json',packet);};
    group.append(field('Selected opaque owner',owner),listHost,field('Opaque portfolio coordinator ID',coordinator),
      field('Independent owner packet review SHA-256',reviewPin),field('Declared packet issued UTC minute',issued),
      field('I explicitly retain only these selected current owner review actions.',confirm),make,preview,save);
    issueHost.append(group);drawSelection();
  }
  function drawIncoming(){
    if(!loadedReturn){returnHost.replaceChildren();return;}
    const supersedes=ownerLedger?O.currentOwnerSupersession(ownerLedger,loadedReturn):[];
    returnHost.replaceChildren(table(['Selected action','Owner-declared status','Prior status return to supersede','Evidence references'],
      loadedReturn.rows.map(r=>[r.project_id+' / '+r.skill_name,words(r.status),supersedes.find(s=>s.action_sha256===r.action_sha256)?.prior_return_sha256??'None',r.evidence_sha256s.length])));
  }
  function drawHistory(){
    const l=ownerLedger;if(!l){historyHost.replaceChildren();return;}
    const prev=button('Previous owner status history page'),next=button('Next owner status history page'),listHost=node('div');let page=0;
    function draw(){
      if(ownerLedger!==l||!alive())return;
      const events=l.events.slice().reverse(),pages=Math.max(1,Math.ceil(events.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      listHost.replaceChildren(node('p',events.length+' retained owner status returns; page '+(page+1)+' / '+pages+'.'),
        table(['Owner','Declared received UTC','Returned action statuses','Original packet','Exact return pin'],
          events.slice(page*PAGE,(page+1)*PAGE).map(e=>[e.returned.owner_id,utcLabel(e.declared_received_minute),e.returned.returned_action_count,e.packet_sha256,e.return_sha256])));
    }
    prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};historyHost.replaceChildren(prev,next,listHost);draw();
  }
  function retainLedger(v){ownerLedger=v;edit();drawHistory();drawIncoming();msg.textContent='Owner status history SHA-256: '+v.ledger_sha256+'. Retain independently.';}
  initConsent.onchange=restoreConsent.onchange=appendConsent.onchange=followConsent.onchange=refresh;
  received.oninput=()=>{revision++;appendConsent.checked=false;refresh();};
  init.onclick=async()=>{
    if(init.disabled)return;const b=activeBasis(),ticket=revision;busy=true;refresh();
    try{const v=await O.makeOwnerLedger(b.scope,b.scopePin,b.portfolioLedger,b.portfolioLedgerPin,[],true);
      if(alive()&&ticket===revision&&initConsent.checked)retainLedger(v);}
    catch(_){if(alive())msg.textContent='Owner history initialization refused.';}finally{busy=false;initConsent.checked=false;refresh();}
  };
  restore.onclick=async()=>{
    if(restore.disabled)return;const b=activeBasis(),ticket=revision,v=restoreValue,old=ownerLedger;busy=true;refresh();
    try{
      await O.inspectOwnerLedger(b.scope,b.scopePin,b.portfolioLedger,b.portfolioLedgerPin,v,v.ledger_sha256);
      if(old)need(old.events.length<=v.events.length&&old.events.every((x,i)=>equal(x,v.events[i])),'Owner history must extend exact retained history.');
      if(alive()&&ticket===revision&&restoreConsent.checked)retainLedger(v);
    }catch(_){if(alive())msg.textContent='Owner history restore refused. Existing history cannot be shortened or rewritten.';}
    finally{busy=false;restoreConsent.checked=false;refresh();}
  };
  saveHistory.onclick=()=>{if(!saveHistory.disabled)downloadJson(download,'owg-PRIVATE-company-implementation-owner-history.json',ownerLedger);};
  append.onclick=async()=>{
    if(append.disabled)return;const b=activeBasis(),ticket=revision,l=ownerLedger,v=loadedReturn,h=loadedReturnPin,p=loadedPacket,pin=loadedPacketPin;
    let at;try{at=minute(received.value);}catch(_){msg.textContent='Invalid declared receipt UTC minute.';return;}
    busy=true;refresh();
    try{
      const next=await O.appendOwnerReturn(b.scope,b.scopePin,b.portfolioLedger,b.portfolioLedgerPin,l,l.ledger_sha256,
        {packet:p,packet_sha256:pin,returned:v,return_sha256:h,declared_received_minute:at,supersedes:O.currentOwnerSupersession(l,v)},true);
      if(!alive()||ticket!==revision||!appendConsent.checked)return;
      retainLedger(next);returnFile.clear();packetFile.clear();
      if(snapshot().report?.declared_review_minute<at)msg.textContent+=' Recompute the portfolio at a declared minute at or after this return.';
    }catch(_){if(alive())msg.textContent='Owner return refused. Check original historical packet prefix, exact pins, prior status and declared receipt order.';}
    finally{busy=false;appendConsent.checked=false;refresh();}
  };
  function drawFollowup(r){
    const filter=select([['','All current owner statuses'],...O.FOLLOWUP_STATES.map(s=>[s,words(s)])]),
      owner=select([['','All owners'],...r.owners.map(o=>[o.owner_id,o.owner_id])]),prev=button('Previous owner follow-up page'),next=button('Next owner follow-up page'),listHost=node('div');let page=0;
    function draw(){
      if(followup!==r||!alive())return;
      const rows=r.rows.filter(x=>(!filter.value||x.owner_status===filter.value)&&(!owner.value||x.selected_next_action?.owner_id===owner.value));
      const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      listHost.replaceChildren(node('p',rows.length+' displayed of '+r.assignment_count+' frozen assignments; page '+(page+1)+' / '+pages+'.'),
        table(['Project / skill','Implementation state','Owner / declared status','Declared blocker','Evidence pins','Next review UTC'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(x=>[x.project_id+' / '+x.skill_name,words(x.implementation_stage),
            (x.selected_next_action?.owner_id??'Unassigned')+' / '+words(x.owner_status),words(x.blocker_code),x.evidence_reference_count,
            utcLabel(x.next_review_due_minute)])));
    }
    filter.onchange=owner.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    followHost.replaceChildren(node('p',r.current_owner_return_count+' / '+r.current_owner_action_count+' current selected owner actions have returned statuses. '+
      r.stale_historical_action_count+' historical returned actions no longer match current project review versions.'),
      table(['Owner status','Assignments'],Object.entries(r.owner_status_counts).map(([k,v])=>[words(k),v])),
      table(['Owner','Current assigned actions','Awaiting return','Review submitted','Past declared due'],r.owners.map(o=>[
        o.owner_id,o.assigned_action_count,o.owner_status_counts.awaiting_owner_return,o.owner_status_counts.review_submitted,o.past_declared_due_count])),
      field('Filter current owner status',filter),field('Filter owner label',owner),prev,next,listHost,
      table(['Historical noncurrent action','Last declared status','Exact historical return pin'],r.historical_noncurrent_actions.map(x=>[
        x.project_id+' / '+x.skill_name+' / '+x.owner_id,words(x.last_declared_status),x.latest_owner_return_sha256])),
      node('p','A submitted review requires a fresh project review. It does not resolve an implementation blocker, authorize work, or prove an outcome.'));draw();
    const b=activeBasis(),l=ownerLedger,s=snapshot();
    mountOwnerEvidence(followHost,{basis:{...b,report:s.report,reportPin:s.report.report_sha256,
      ownerLedger:l,ownerLedgerPin:l.ledger_sha256,followup:r,followupPin:r.report_sha256},download,
      isCurrent:()=>alive()&&followup===r&&ownerLedger===l&&snapshot().report===s.report&&!snapshot().busy});
  }
  compute.onclick=async()=>{
    if(compute.disabled)return;const b=activeBasis(),s=snapshot(),l=ownerLedger,ticket=revision;busy=true;followup=null;followHost.replaceChildren();refresh();
    try{
      const r=await O.makeOwnerFollowup(b.scope,b.scopePin,b.portfolioLedger,b.portfolioLedgerPin,s.report,s.report.report_sha256,l,l.ledger_sha256,true);
      if(!alive()||ticket!==revision||!followConsent.checked)return;
      followup=r;drawFollowup(r);msg.textContent='Owner follow-up SHA-256: '+r.report_sha256+'.';
    }catch(_){if(alive())msg.textContent='Owner follow-up refused. Recompute the current portfolio at a declared minute no earlier than every retained owner return.';}
    finally{busy=false;followConsent.checked=false;refresh();}
  };
  saveFollowup.onclick=()=>{if(!saveFollowup.disabled)downloadJson(download,'owg-company-implementation-owner-followup.json',followup);};
  const history=box('Retain or restore owner status history');
  history.append(field('I explicitly initialize a new empty owner status history.',initConsent),init,ledgerFile.host,
    field('I explicitly restore exact owner status history without shortening or rewriting retained history.',restoreConsent),restore,saveHistory,historyHost);
  const returns=box('Retain original owner status returns');
  returns.append(packetFile.host,returnFile.host,returnHost,field('Declared owner return received UTC minute',received),
    field('I explicitly retain this owner status and supersede the listed prior exact action statuses.',appendConsent),append);
  root.append(issueHost,history,returns,field('I explicitly reconcile owner status against the complete current portfolio.',followConsent),compute,msg,followHost,saveFollowup);
  host.append(root);refresh();return {refresh,clear(){disposed=true;revision++;ownerLedger=null;followup=null;packet=null;root.replaceChildren();}};
}
