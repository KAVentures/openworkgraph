/* Local company review workspace; no source access or permission writes. */
import * as R from './implementation_delivery_skill_release_review.js';
import {mountTargetInspection} from './implementation_delivery_ui_skill_target_inspection.js';
import {mountTargetFleet} from './implementation_delivery_ui_skill_target_fleet.js';
import {canonical,equal,requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,area,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=x=>String(x??'Not supplied').replaceAll('_',' ');
const PAGE=20;
function setMinute(n,m){n.value=Number.isSafeInteger(m)?new Date(m*60000).toISOString().slice(0,16):'';}
function dateInput(m){const n=node('input');n.type='datetime-local';n.step='60';setMinute(n,m);return n;}
function minute(s,optional=false){
  if(!s&&optional)return null;
  need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(s),'Use exact UTC minutes.');
  const ms=Date.parse(s+'Z');need(Number.isFinite(ms)&&ms>=0&&new Date(ms).toISOString().slice(0,16)===s,'Invalid UTC minute.');return ms/60000;
}
function whole(s){need(/^\d+$/.test(s)&&Number.isSafeInteger(Number(s)),'Use a bounded whole number.');return Number(s);}
function intInput(v,min,max){const n=input(String(v));n.type='number';n.min=String(min);n.max=String(max);n.step='1';return n;}
function pinLines(s){
  const out=s.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  need(out.length<=R.MAX_REVIEW_PINS&&out.every(hex)&&new Set(out).size===out.length,'Use distinct evidence digests.');return out.sort();
}
function prefix(a,b){return a.length<=b.length&&a.every((e,i)=>equal(e,b[i]));}
function policyEditor(host,{download,isCurrent,onPolicy}){
  const root=box('Declare an independently reviewed company release policy');
  let disposed=false,busy=false,revision=0,value=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const id=input('','Opaque policy ID',96),record=input('','Original company policy SHA-256',64),reviewer=input('','Opaque policy reviewer ID',96),
    pin=input('','Independent policy review SHA-256',64),reviewers=intInput(2,2,R.DOMAINS.length),
    lifetime=intInput(1440,1,525600),age=intInput(1440,1,525600),
    counts=Object.fromEntries(R.TYPES.map(t=>[t,intInput(t==='representative'?1:0,t==='representative'?1:0,100)])),
    confirm=check(),create=button('Freeze declared company release policy'),save=button('Download declared company release policy'),
    use=button('Select this exact policy for portfolio review'),msg=status('');
  function refresh(){
    create.disabled=!alive()||busy||!id.value.trim()||!hex(record.value.trim())||!reviewer.value.trim()||!hex(pin.value.trim())||!confirm.checked;
    save.disabled=use.disabled=!alive()||busy||!value;
  }
  function edit(){revision++;value=null;confirm.checked=false;refresh();}
  for(const n of [id,record,reviewer,pin,reviewers,lifetime,age,...Object.values(counts)])n.oninput=edit;
  confirm.onchange=refresh;
  create.onclick=async()=>{
    if(create.disabled)return;let spec;
    try{spec={policy_id:id.value.trim(),policy_record_sha256:record.value.trim(),policy_reviewer_id:reviewer.value.trim(),
      policy_review_sha256:pin.value.trim(),minimum_case_counts:Object.fromEntries(R.TYPES.map(t=>[t,whole(counts[t].value)])),
      minimum_distinct_control_reviewers:whole(reviewers.value),maximum_release_minutes:whole(lifetime.value),maximum_control_age_minutes:whole(age.value)};}
    catch(_){msg.textContent='Enter bounded whole-number policy requirements.';return;}
    const ticket=revision;busy=true;value=null;refresh();
    try{
      const v=await R.makeReleasePolicy(spec,true);if(!alive()||ticket!==revision||!confirm.checked)return;
      value=v;msg.textContent='Exact declared policy SHA-256: '+v.policy_sha256+'. Retain the original company policy and review record independently.';
    }catch(_){if(alive())msg.textContent='Policy declaration refused. Check original policy and review pins and bounded coverage requirements.';}
    finally{busy=false;confirm.checked=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-company-release-policy.json',value);};
  use.onclick=()=>{if(!use.disabled)onPolicy(value,value.policy_sha256);};
  root.append(node('p','The following values are declared planning inputs, not verified company policy. Defaults are editable and must be reviewed.'),
    field('Opaque policy ID',id),field('Original company policy SHA-256',record),field('Opaque policy reviewer ID',reviewer),
    field('Independent policy review SHA-256',pin),...R.TYPES.map(t=>field('Minimum declared '+words(t)+' cases',counts[t])),
    field('Minimum distinct control reviewer labels',reviewers),field('Maximum declared release validity minutes',lifetime),
    field('Maximum control review age at decision minutes',age),field('I explicitly retain these reviewed company requirements.',confirm),
    create,msg,save,use);
  host.append(root);refresh();return {refresh,clear(){disposed=true;revision++;value=null;root.replaceChildren();}};
}
export function mountCompanyReleaseCoordinator(host,{snapshot,download,isCurrent=()=>true}){
  const root=section('owgCompanyReleaseCoordinator','Company release decision coordination',
    'Prepare exact dossiers for selected company-review candidates, retain external decision returns and review expiration, suspension, revocation or stale evidence. OWG does not grant production permissions.');
  let disposed=false,busy=false,revision=0,parentRevision=null,parentReport=null,scopePin=null,selectedPolicy=null,selectedPin=null,
    activePolicy=null,activePin=null,history=null,restoreValue=null,incoming=null,incomingPin=null,result=null,dossier=null,issueRefresh=null,targetPanel=null,targetBasis=null,fleetPanel=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const msg=status('Load a complete portfolio and independently reviewed company release policy.'),
    policyHost=node('div'),policyState=node('div'),issueHost=node('div'),historyHost=node('div'),incomingHost=node('div'),reportHost=node('div'),
    initConsent=check(),init=button('Initialize empty company decision history'),saveHistory=button('Download private company decision history'),
    rebindConsent=check(),rebind=button('Retain new exact company policy version'),
    restoreConsent=check(),restore=button('Restore exact company decision history'),
    received=dateInput(),appendConsent=check(),append=button('Retain external company decision return'),
    computeConsent=check(),compute=button('Recompute complete company release status'),saveReport=button('Download minimized company release status');
  function basis(){const s=snapshot();return s.scope&&s.ledger?{scope:s.scope,scopePin:s.scopePin,ledger:s.ledger,ledgerPin:s.ledger.ledger_sha256}:null;}
  function invalidate(){revision++;result=null;targetBasis=null;dossier=null;computeConsent.checked=appendConsent.checked=restoreConsent.checked=rebindConsent.checked=false;reportHost.replaceChildren();}
  function selectPolicy(v,p){
    selectedPolicy=v;selectedPin=p;restoreValue=null;invalidate();drawPolicy();drawIssue(snapshot());refresh();
  }
  const policyFile=pinnedFile('Original independently pinned company release policy',{verify:R.inspectReleasePolicy,
    onLoad:selectPolicy,onInvalidate:()=>{selectedPolicy=null;selectedPin=null;restoreValue=null;invalidate();drawPolicy();drawIssue(snapshot());refresh();}});
  const restoreFile=pinnedFile('Original private company decision history',{verify:async(v,h)=>{
    const b=basis(),p=selectedPolicy,pin=selectedPin,rev=revision;need(b&&p,'Load portfolio and exact current policy first.');
    await R.inspectReleaseHistory(b.scope,b.scopePin,b.ledger,b.ledgerPin,p,pin,v,h);need(rev===revision,'Review inputs changed.');
  },onLoad:v=>{restoreValue=v;revision++;restoreConsent.checked=false;refresh();},onInvalidate:()=>{restoreValue=null;revision++;restoreConsent.checked=false;refresh();}});
  const returnedFile=pinnedFile('Original independently pinned company decision return',{verify:async(v,h)=>{
    await R.inspectReleaseReturn(v,h);const b=basis();need(b,'Load original portfolio history first.');
    const rev=revision;await R.verifyReleaseDossier(b.scope,b.scopePin,b.ledger,b.ledgerPin,v.dossier,v.dossier_sha256);need(rev===revision,'Portfolio changed.');
  },onLoad:(v,h)=>{incoming=v;incomingPin=h;setMinute(received,v.decision.declared_decision_minute);revision++;appendConsent.checked=false;drawIncoming();refresh();},
    onInvalidate:()=>{incoming=null;incomingPin=null;revision++;appendConsent.checked=false;drawIncoming();refresh();}});
  const editor=policyEditor(policyHost,{download,isCurrent:alive,onPolicy:selectPolicy});
  function drawPolicy(){
    policyState.replaceChildren(table(['Policy state','Exact digest'],[['Selected policy',selectedPin??'Not supplied'],['Retained active policy',activePin??'Not initialized']]),
      node('p',selectedPin&&activePin&&selectedPin!==activePin?'The selected policy differs from the active history. Explicitly retain a new policy version before issuing a dossier or recording a new release.':'Company decisions are reviewed under the exact declared policy version.'));
  }
  function refresh(){
    if(!alive())return;
    const s=snapshot(),changed=scopePin!==s.scopePin,changedRevision=parentRevision!==s.revision;
    if(changed){
      scopePin=s.scopePin;activePolicy=null;activePin=null;history=null;restoreValue=null;incoming=null;incomingPin=null;
      historyHost.replaceChildren();incomingHost.replaceChildren();initConsent.checked=false;
      restoreFile.clear();returnedFile.clear();drawPolicy();
    }
    if(changed||changedRevision){parentRevision=s.revision;invalidate();}
    if(parentReport!==s.report||changed||changedRevision){parentReport=s.report;dossier=null;drawIssue(s);}
    const current=alive()&&!busy&&!s.busy&&!!basis();
    init.disabled=!current||!!history||!selectedPolicy||!initConsent.checked;
    saveHistory.disabled=!current||!history;
    rebind.disabled=!current||!history||!selectedPolicy||selectedPin===activePin||!rebindConsent.checked;
    restore.disabled=!current||!restoreValue||!selectedPolicy||!restoreConsent.checked;
    append.disabled=!current||!history||!incoming||!received.value||!appendConsent.checked||selectedPin!==activePin;
    compute.disabled=!current||!history||!s.report||selectedPin!==activePin||!computeConsent.checked;
    saveReport.disabled=!current||!result;
    editor.refresh();issueRefresh?.();targetPanel?.refresh();fleetPanel?.refresh();
  }
  function retainHistory(v,p,pin){
    history=v;activePolicy=p;activePin=pin;invalidate();drawPolicy();drawHistory();drawIncoming();drawIssue(snapshot());refresh();
    msg.textContent='Exact company decision history SHA-256: '+v.history_sha256+'. Retain independently.';
  }
  initConsent.onchange=rebindConsent.onchange=restoreConsent.onchange=appendConsent.onchange=computeConsent.onchange=refresh;
  received.oninput=()=>{revision++;appendConsent.checked=false;refresh();};
  init.onclick=async()=>{
    if(init.disabled)return;const b=basis(),p=selectedPolicy,pin=selectedPin,ticket=revision;busy=true;refresh();
    try{const h=await R.makeReleaseHistory(b.scope,b.scopePin,b.ledger,b.ledgerPin,p,pin,[],true);
      if(alive()&&ticket===revision&&initConsent.checked)retainHistory(h,p,pin);}
    catch(_){if(alive())msg.textContent='Company history initialization refused.';}finally{busy=false;initConsent.checked=false;refresh();}
  };
  rebind.onclick=async()=>{
    if(rebind.disabled)return;const b=basis(),p=selectedPolicy,pin=selectedPin,ticket=revision,h=history,old=activePolicy,oldPin=activePin;
    busy=true;refresh();
    try{const next=await R.rebindReleaseHistory(b.scope,b.scopePin,b.ledger,b.ledgerPin,old,oldPin,h,h.history_sha256,p,pin,true);
      if(alive()&&ticket===revision&&rebindConsent.checked)retainHistory(next,p,pin);}
    catch(_){if(alive())msg.textContent='Policy version change refused. A retired exact policy cannot be reactivated.';}
    finally{busy=false;rebindConsent.checked=false;refresh();}
  };
  restore.onclick=async()=>{
    if(restore.disabled)return;const b=basis(),p=selectedPolicy,pin=selectedPin,h=restoreValue,old=history,ticket=revision;busy=true;refresh();
    try{
      await R.inspectReleaseHistory(b.scope,b.scopePin,b.ledger,b.ledgerPin,p,pin,h,h.history_sha256);
      if(old)need(prefix(old.events,h.events)&&prefix(old.policy_versions,h.policy_versions)&&
        h.policy_versions.slice(old.policy_versions.length).every(v=>v.first_event_index>=old.events.length),
        'Restored history must extend exact retained decisions and policy versions.');
      if(alive()&&ticket===revision&&restoreConsent.checked)retainHistory(h,p,pin);
    }catch(_){if(alive())msg.textContent='Restore refused. Decision and policy version histories may not be shortened or rewritten.';}
    finally{busy=false;restoreConsent.checked=false;refresh();}
  };
  saveHistory.onclick=()=>{if(!saveHistory.disabled)downloadJson(download,'owg-PRIVATE-company-release-history.json',history);};
  function drawIssue(s){
    issueRefresh=null;issueHost.replaceChildren();const r=s.report;
    if(!r||!activePolicy||activePin!==selectedPin)return;
    const candidates=r.rows.filter(x=>x.stage==='candidate_for_separate_company_review'&&x.selected_next_action?.action==='prepare_company_review');
    if(!candidates.length){issueHost.append(node('p','No current candidate with an explicit company-review action.'));return;}
    const group=box('Prepare one selected company release dossier'),pick=select(candidates.map(x=>[x.project_id+'|'+x.skill_name,x.project_id+' / '+x.skill_name])),
      coordinator=input('','Opaque separate release coordinator ID',96),pin=input('','Independent dossier review SHA-256',64),issued=dateInput(r.declared_review_minute),
      confirm=check(),make=button('Freeze selected company release dossier'),save=button('Download selected company release dossier'),preview=node('div');
    let localRevision=0,working=false;
    const policy=activePolicy,policyPin=activePin;
    const valid=()=>alive()&&snapshot().report===r&&!snapshot().busy&&!busy&&activePin===policyPin&&selectedPin===policyPin&&group.isConnected;
    function sync(){
      make.disabled=!valid()||working||!coordinator.value.trim()||!hex(pin.value.trim())||!issued.value||!confirm.checked;
      save.disabled=!valid()||working||!dossier;
    }
    function edit(){localRevision++;dossier=null;confirm.checked=false;preview.replaceChildren();sync();}
    pick.onchange=coordinator.oninput=pin.oninput=issued.oninput=edit;confirm.onchange=sync;
    make.onclick=async()=>{
      if(make.disabled)return;let declared_issued_minute;
      try{declared_issued_minute=minute(issued.value);}catch(_){msg.textContent='Use an exact declared issue UTC minute.';return;}
      const b=basis(),selected=candidates.find(x=>x.project_id+'|'+x.skill_name===pick.value),ticket=localRevision,
        spec={project_id:selected.project_id,skill_name:selected.skill_name,coordinator_id:coordinator.value.trim(),
          dossier_review_sha256:pin.value.trim(),declared_issued_minute};working=true;dossier=null;sync();
      try{
        const v=await R.makeReleaseDossier(b.scope,b.scopePin,b.ledger,b.ledgerPin,r,r.report_sha256,policy,policyPin,spec,true);
        if(!valid()||ticket!==localRevision||!confirm.checked)return;
        dossier=v;preview.replaceChildren(node('p','Dossier SHA-256: '+v.dossier_sha256),
          table(['Case type','Frozen cases','Required cases'],R.TYPES.map(t=>[words(t),v.case_type_counts[t],policy.minimum_case_counts[t]])),
          node('p',v.historical_risk_return_count+' exact historical risk returns must be separately reviewed. '+v.coverage_deficits.length+' declared coverage deficits.'));
      }catch(_){if(valid())msg.textContent='Dossier refused. Check selected exact candidate, original project history and separate coordinator label.';}
      finally{working=false;confirm.checked=false;sync();}
    };
    save.onclick=()=>{if(!save.disabled&&valid()&&dossier)downloadJson(download,'owg-company-release-dossier.json',dossier);};
    group.append(field('Current selected skill assignment',pick),field('Opaque separate release coordinator ID',coordinator),
      field('Independent dossier review SHA-256',pin),field('Declared dossier issue UTC minute',issued),
      field('I explicitly retain this exact company review dossier only.',confirm),make,preview,save);issueHost.append(group);issueRefresh=sync;sync();
  }
  function drawIncoming(){
    if(!incoming){incomingHost.replaceChildren();return;}
    const prior=history?.events.filter(e=>e.returned.project_id===incoming.project_id&&e.returned.skill_name===incoming.skill_name).at(-1);
    incomingHost.replaceChildren(table(['Selected decision return','Value'],[['Assignment',incoming.project_id+' / '+incoming.skill_name],
      ['Declared decision',words(incoming.decision.decision)],['Expected prior decision',prior?.returned.decision_sha256??'None'],
      ['Declared supersedes',incoming.decision.supersedes_decision_sha256??'None'],['Decision policy',incoming.dossier.company_policy_sha256],
      ['Declared review blockers',incoming.decision.release_record_blockers.map(words).join('; ')||'None declared']]));
  }
  append.onclick=async()=>{
    if(append.disabled)return;let at;try{at=minute(received.value);}catch(_){msg.textContent='Invalid declared received minute.';return;}
    const b=basis(),p=activePolicy,pin=activePin,h=history,v=incoming,vPin=incomingPin,ticket=revision;busy=true;refresh();
    try{
      const next=await R.appendReleaseReturn(b.scope,b.scopePin,b.ledger,b.ledgerPin,p,pin,h,h.history_sha256,{returned:v,return_sha256:vPin,declared_received_minute:at},true);
      if(!alive()||ticket!==revision||!appendConsent.checked)return;
      retainHistory(next,p,pin);returnedFile.clear();
      if(snapshot().report?.declared_review_minute<at)msg.textContent+=' Recompute the portfolio at a declared minute at or after this return.';
    }catch(_){if(alive())msg.textContent='Decision return refused. Check historical dossier, independent return pin, prior decision, current policy and time order.';}
    finally{busy=false;appendConsent.checked=false;refresh();}
  };
  function drawHistory(){
    const h=history;if(!h){historyHost.replaceChildren();return;}
    const prev=button('Previous decision history page'),next=button('Next decision history page'),listHost=node('div');let page=0;
    function draw(){
      if(history!==h||!alive())return;
      const events=h.events.slice().reverse(),pages=Math.max(1,Math.ceil(events.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      listHost.replaceChildren(node('p',events.length+' retained company decisions; page '+(page+1)+' / '+pages+'.'),
        table(['Assignment','Declared decision','Received UTC','Decision pin','Superseded decision'],
          events.slice(page*PAGE,(page+1)*PAGE).map(e=>[e.returned.project_id+' / '+e.returned.skill_name,words(e.returned.decision.decision),
            utcLabel(e.declared_received_minute),e.returned.decision_sha256,e.returned.decision.supersedes_decision_sha256??'None'])));
    }
    prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    historyHost.replaceChildren(table(['Policy version','First decision index'],h.policy_versions.map(v=>[v.policy_sha256,v.first_event_index])),prev,next,listHost);draw();
  }
  function drawReport(r){
    const filter=select([['','All release states'],...R.CURRENT_STATES.map(s=>[s,words(s)])]),
      prev=button('Previous release status page'),next=button('Next release status page'),listHost=node('div');let page=0;
    function draw(){
      if(result!==r||!alive())return;
      const rows=r.rows.filter(x=>!filter.value||x.release_state===filter.value),pages=Math.max(1,Math.ceil(rows.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      listHost.replaceChildren(node('p',rows.length+' displayed of '+r.assignment_count+' frozen assignments; page '+(page+1)+' / '+pages+'.'),
        table(['Assignment','Implementation stage','Declared release state','Declared valid until UTC','Exact last decision'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(x=>[x.project_id+' / '+x.skill_name,words(x.implementation_stage),
            words(x.release_state),utcLabel(x.declared_valid_until_minute),x.latest_decision_sha256??'None'])));
    }
    filter.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
    reportHost.replaceChildren(table(['Company release status','Assignments'],Object.entries(r.release_state_counts).map(([k,v])=>[words(k),v])),
      field('Filter declared release state',filter),prev,next,listHost,
      node('p','Current means exact declared evidence, policy and validity match at the selected review minute. It does not mean actual production access or verified authority.'));draw();
  }
  compute.onclick=async()=>{
    if(compute.disabled)return;const b=basis(),s=snapshot(),p=activePolicy,pin=activePin,h=history,ticket=revision;busy=true;result=null;targetBasis=null;reportHost.replaceChildren();refresh();
    try{
      const r=await R.makeReleaseStatus(b.scope,b.scopePin,b.ledger,b.ledgerPin,s.report,s.report.report_sha256,p,pin,h,h.history_sha256,true);
      if(!alive()||ticket!==revision||!computeConsent.checked)return;
      result=r;targetBasis={...b,report:s.report,reportPin:s.report.report_sha256,policy:p,policyPin:pin,history:h,historyPin:h.history_sha256,release:r,releasePin:r.report_sha256};drawReport(r);msg.textContent='Exact company release status SHA-256: '+r.report_sha256+'.';
    }catch(_){if(alive())msg.textContent='Release status refused. Check complete original history and a review minute no earlier than every retained decision.';}
    finally{busy=false;computeConsent.checked=false;refresh();}
  };
  saveReport.onclick=()=>{if(!saveReport.disabled)downloadJson(download,'owg-company-release-status.json',result);};
  const historyBox=box('Retain complete decision and policy version history');
  historyBox.append(field('I explicitly initialize a new empty company decision history.',initConsent),init,
    field('I explicitly retain this new exact reviewed policy version.',rebindConsent),rebind,restoreFile.host,
    field('I explicitly restore exact decision and policy history without shortening or rewriting it.',restoreConsent),restore,saveHistory,historyHost);
  const targetHost=node('div'),fleetHost=node('div');root.append(policyHost,policyFile.host,policyState,historyBox,issueHost,returnedFile.host,incomingHost,field('Declared decision received UTC minute',received),
    field('I explicitly retain the external decision and its exact supersession.',appendConsent),append,
    field('I explicitly reconcile the complete company release status.',computeConsent),compute,msg,reportHost,saveReport,targetHost,fleetHost);
  host.append(root);targetPanel=mountTargetInspection(targetHost,{snapshot:()=>({basis:targetBasis,busy:busy||snapshot().busy}),download,isCurrent:alive});
  fleetPanel=mountTargetFleet(fleetHost,{snapshot:()=>({basis:targetBasis,busy:busy||snapshot().busy}),download,isCurrent:alive});
  drawPolicy();refresh();return {refresh,clear(){fleetPanel?.clear();fleetPanel=null;targetPanel?.clear();targetPanel=null;targetBasis=null;disposed=true;revision++;editor.clear();history=null;result=null;dossier=null;root.replaceChildren();}};
}

export function mountCompanyReleaseReviewer(host,{download}){
  const root=section('owgCompanyReleaseReviewer','Independent company release review',
    'Load the exact selected dossier. Separate control reviewers can export independently retained declarations. A company decision maker can reconcile those declarations and record the external decision. This workspace never grants permission to run the skill.');
  let disposed=false,busy=false,revision=0,dossier=null,dossierPin=null;
  const alive=()=>!disposed&&root.isConnected;
  const msg=status('Load the original independently pinned company release dossier.'),workHost=node('div');
  const original=pinnedFile('Original selected company release dossier',{verify:R.inspectReleaseDossier,
    onLoad:(v,h)=>{dossier=v;dossierPin=h;revision++;draw(v,h);},
    onInvalidate:()=>{dossier=null;dossierPin=null;revision++;workHost.replaceChildren();}});
  function draw(d,dPin){
    const valid=()=>alive()&&dossier===d;
    const controlGroup=box('Retain one independent control review'),domain=select(R.DOMAINS.map(x=>[x,words(x)])),
      reviewer=input('','Opaque independent control reviewer ID',96),reviewPin=input('','Independent control review record SHA-256',64),
      state=select(R.CONTROL_STATES.map(x=>[x,words(x)]),'unresolved'),at=dateInput(d.declared_issued_minute),
      evidence=area('','One independently retained evidence digest per line',1400),
      riskConsent=check(),confirm=check(),make=button('Freeze independent control review'),save=button('Download independent control review');
    let control=null;
    function controlRefresh(){
      const needsRisk=domain.value==='historical_risk_disposition'&&state.value==='satisfied_declared';
      riskConsent.disabled=!needsRisk||busy||!valid();
      make.disabled=!valid()||busy||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!at.value||!confirm.checked||(needsRisk&&!riskConsent.checked);
      save.disabled=!valid()||busy||!control;
    }
    function controlEdit(){revision++;control=null;confirm.checked=false;riskConsent.checked=false;controlRefresh();}
    domain.onchange=state.onchange=reviewer.oninput=reviewPin.oninput=at.oninput=evidence.oninput=controlEdit;
    confirm.onchange=riskConsent.onchange=controlRefresh;
    make.onclick=async()=>{
      if(make.disabled)return;let spec;
      try{spec={domain:domain.value,reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),status:state.value,
        declared_review_minute:minute(at.value),evidence_sha256s:pinLines(evidence.value),
        reviewed_historical_risk_return_sha256s:domain.value==='historical_risk_disposition'&&state.value==='satisfied_declared'?d.historical_risk_return_sha256s:[]};}
      catch(_){msg.textContent='Check exact UTC minute and distinct evidence digests.';return;}
      const ticket=revision;busy=true;control=null;controlRefresh();decisionRefresh();
      try{
        const v=await R.makeControlReview(d,dPin,spec,true);if(!valid()||ticket!==revision||!confirm.checked)return;
        control=v;msg.textContent='Independent control review SHA-256: '+v.control_sha256+'. Retain and transfer through authorized company channels.';
      }catch(_){if(valid())msg.textContent='Control review refused. Use a separate reviewer label, exact reviewed evidence and the declared review scope.';}
      finally{busy=false;confirm.checked=false;riskConsent.checked=false;controlRefresh();decisionRefresh();}
    };
    save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-company-control-review.json',control);};
    controlGroup.append(field('Selected control review domain',domain),field('Opaque independent control reviewer ID',reviewer),
      field('Independent control review record SHA-256',reviewPin),field('Declared control review status',state),
      field('Declared control review UTC minute',at),field('Independently retained evidence SHA-256 references',evidence),
      field('I explicitly reviewed every exact historical risk return in this dossier.',riskConsent),
      field('I explicitly retain this independent control review declaration only.',confirm),make,save);
    const decisionGroup=box('Reconcile independent controls and record external company decision'),controls=new Map(),
      controlsHost=node('div'),controlPreview=node('div'),remove=button('Remove selected retained control from draft'),
      removeDomain=select(R.DOMAINS.map(x=>[x,words(x)])),removeConsent=check(),loadConsent=check(),retain=button('Retain selected independent control'),
      decision=select(R.DECISIONS.map(x=>[x,words(x)]),'defer'),maker=input('','Opaque separate decision maker ID',96),
      externalPin=input('','External company decision record SHA-256',64),decided=dateInput(d.declared_issued_minute),expires=dateInput(),
      supersedes=input('','Optional exact prior decision SHA-256',64),decisionConsent=check(),freeze=button('Freeze external company decision return'),
      exportDecision=button('Download external company decision return'),decisionPreview=node('div');
    let loaded=null,loadedPin=null,result=null;
    const file=pinnedFile('Original independently pinned control review',{verify:(v,h)=>R.inspectControlReview(d,dPin,v,h),
      onLoad:(v,h)=>{loaded=v;loadedPin=h;revision++;loadConsent.checked=false;decisionRefresh();},
      onInvalidate:()=>{loaded=null;loadedPin=null;revision++;loadConsent.checked=false;decisionRefresh();}});
    function decisionRefresh(){
      const current=valid()&&!busy;
      retain.disabled=!current||!loaded||!loadConsent.checked||controls.has(loaded.domain);
      remove.disabled=!current||!controls.has(removeDomain.value)||!removeConsent.checked;
      expires.disabled=!current||decision.value!=='release_recorded';
      freeze.disabled=!current||!maker.value.trim()||!hex(externalPin.value.trim())||!decided.value||!decisionConsent.checked||
        (decision.value==='release_recorded'&&!expires.value)||(!!supersedes.value.trim()&&!hex(supersedes.value.trim()));
      exportDecision.disabled=!current||!result;
    }
    function decisionEdit(){revision++;result=null;decisionConsent.checked=false;decisionPreview.replaceChildren();decisionRefresh();}
    function drawControls(){
      controlsHost.replaceChildren(table(['Required domain','Declared status','Reviewer','Declared review UTC','Independent digest'],R.DOMAINS.map(t=>{
        const c=controls.get(t);return [words(t),words(c?.control.status),c?.control.reviewer_id??'None',utcLabel(c?.control.declared_review_minute),c?.control_sha256??'None'];
      })));decisionEdit();
    }
    retain.onclick=()=>{
      if(retain.disabled)return;controls.set(loaded.domain,{control:loaded,control_sha256:loadedPin});file.clear();drawControls();
    };
    remove.onclick=()=>{if(!remove.disabled){controls.delete(removeDomain.value);removeConsent.checked=false;drawControls();}};
    loadConsent.onchange=removeConsent.onchange=removeDomain.onchange=decisionConsent.onchange=decisionRefresh;
    decision.onchange=maker.oninput=externalPin.oninput=decided.oninput=expires.oninput=supersedes.oninput=decisionEdit;
    freeze.onclick=async()=>{
      if(freeze.disabled)return;let spec;
      try{spec={decision:decision.value,decision_maker_id:maker.value.trim(),external_decision_record_sha256:externalPin.value.trim(),
        declared_decision_minute:minute(decided.value),declared_valid_until_minute:decision.value==='release_recorded'?minute(expires.value):null,
        supersedes_decision_sha256:supersedes.value.trim()||null};}
      catch(_){msg.textContent='Check declared company decision UTC minutes.';return;}
      const ticket=revision,all=[...controls.values()];busy=true;result=null;decisionPreview.replaceChildren();controlRefresh();decisionRefresh();
      try{
        const value=await R.makeReleaseDecision(d,dPin,all,spec,true),bundle=await R.makeReleaseReturn(d,dPin,all,value,value.decision_sha256,true);
        if(!valid()||ticket!==revision||!decisionConsent.checked)return;
        result=bundle;decisionPreview.replaceChildren(node('p','Decision SHA-256: '+value.decision_sha256),node('p','Return SHA-256: '+bundle.return_sha256),
          table(['Control domain','Declared status','Within age limit'],value.rows.map(r=>[words(r.domain),words(r.status),r.within_declared_age_limit?'Yes':'No'])),
          node('p','Declared review blockers: '+(value.release_record_blockers.map(words).join('; ')||'None declared')+'.'));
        msg.textContent='External decision recorded as a declaration. It does not grant execution permission.';
      }catch(_){if(valid())msg.textContent='Decision refused. A release record requires complete current satisfied controls, sufficient coverage, separate reviewers and valid declared lifetime.';}
      finally{busy=false;decisionConsent.checked=false;controlRefresh();decisionRefresh();}
    };
    exportDecision.onclick=()=>{if(!exportDecision.disabled)downloadJson(download,'owg-company-release-return.json',result);};
    decisionGroup.append(controlsHost,file.host,field('I explicitly retain this independently pinned control for the selected dossier.',loadConsent),retain,
      field('Selected retained control to remove',removeDomain),field('I explicitly remove this control from the draft decision; preserve its original separately.',removeConsent),remove,
      field('Declared external company decision',decision),field('Opaque separate decision maker ID',maker),field('External company decision record SHA-256',externalPin),
      field('Declared decision UTC minute',decided),field('Declared valid until UTC (release only)',expires),field('Optional exact prior decision SHA-256',supersedes),
      field('I explicitly record this external company decision; OWG does not grant production permissions.',decisionConsent),freeze,decisionPreview,exportDecision);
    workHost.replaceChildren(node('p',d.project_id+' / '+d.skill_name+' · exact package '+d.desired_package_sha256),
      table(['Case type','Frozen cases','Policy minimum'],R.TYPES.map(t=>[words(t),d.case_type_counts[t],d.company_policy.minimum_case_counts[t]])),
      node('p','Historical risk return pins: '+(d.historical_risk_return_sha256s.join('; ')||'None retained')),
      node('p','The original private evidence, company policies and actual authority must be reviewed separately.'),
      controlGroup,decisionGroup);
    controlRefresh();drawControls();
  }
  root.append(original.host,workHost,msg);host.append(root);return {clear(){disposed=true;revision++;dossier=null;dossierPin=null;root.replaceChildren();}};
}
