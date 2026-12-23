/* Review exact read-only company target file observations. No project
 * filesystem access in the browser; operators use the separate local CLI.
 */
import * as T from './implementation_delivery_skill_target_inspection.js';
import {canonical,equal,requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=x=>String(x??'Not supplied').replaceAll('_',' ');
const PAGE=20;
function setMinute(n,m){n.value=Number.isSafeInteger(m)?new Date(m*60000).toISOString().slice(0,16):'';}
function dateInput(m){const n=node('input');n.type='datetime-local';n.step='60';setMinute(n,m);return n;}
function minute(s){
  need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(s),'Use exact UTC minutes.');
  const ms=Date.parse(s+'Z');need(Number.isFinite(ms)&&ms>=0&&new Date(ms).toISOString().slice(0,16)===s,'Invalid UTC minute.');return ms/60000;
}
function whole(s){need(/^\d+$/.test(s)&&Number.isSafeInteger(Number(s)),'Use a bounded whole number.');return Number(s);}
function intInput(v,min,max){const n=input(String(v));n.type='number';n.min=String(min);n.max=String(max);n.step='1';return n;}
function sorted(rows,key){return rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);}
export function mountTargetInspection(host,{snapshot,download,isCurrent=()=>true}){
  const root=section('owgNativeTargetInspection','Inspect company-managed target project files',
    'Bind one independently selected local target, freeze explicit expectations for the exact reviewed shadow artifact and six fixed project-local configuration slots, then retain read-only collector returns. No settings are changed and no client is invoked.');
  let disposed=false,busy=false,revision=0,parentBasis=null,request=null,requestPin=null,incoming=null,incomingPin=null,captures=[],review=null,
    issueRefresh=null,lastScopePin=null,loadedCheckpoint=null,loadedCheckpointPin=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const msg=status('Recompute a company release status to prepare a selected inspection request.'),
    issueHost=node('div'),requestHost=node('div'),captureHost=node('div'),reviewHost=node('div'),
    restoreConsent=check(),accept=button('Retain selected original target request'),captureConsent=check(),
    retain=button('Retain exact selected target capture'),saveRequest=button('Download retained target request'),
    saveCapture=button('Download selected original target capture'),selectCapture=select([]),
    computeConsent=check(),compute=button('Recompute selected target inspection review'),save=button('Download minimized target inspection review'),
    checkpointConsent=check(),saveCheckpoint=button('Download private selected target checkpoint'),restoreCheckpointConsent=check(),
    restoreCheckpoint=button('Restore exact selected target checkpoint');
  function basis(){const s=snapshot();return s.basis??null;}
  function invalidate(){revision++;review=null;computeConsent.checked=false;reviewHost.replaceChildren();}
  function reset(){
    request=null;requestPin=null;incoming=null;incomingPin=null;captures=[];restoreConsent.checked=captureConsent.checked=checkpointConsent.checked=restoreCheckpointConsent.checked=false;
    invalidate();requestHost.replaceChildren();captureHost.replaceChildren();selectCapture.replaceChildren();
  }
  let loadedRequest=null,loadedRequestPin=null;
  const original=pinnedFile('Original independently pinned target inspection request',{verify:async(v,h)=>{
    const b=basis();need(b,'Recompute current company release status first.');const ticket=revision;
    await T.verifyTargetRequest(b,v,h);need(ticket===revision&&basis()===b,'Current release evidence changed.');
  },onLoad:(v,h)=>{loadedRequest=v;loadedRequestPin=h;revision++;restoreConsent.checked=false;refresh();},
    onInvalidate:()=>{loadedRequest=null;loadedRequestPin=null;revision++;restoreConsent.checked=false;refresh();}});
  const file=pinnedFile('Original independently pinned read-only target capture',{verify:async(v,h)=>{
    need(request,'Retain exact original target request first.');const r=request,ticket=revision;
    await T.inspectTargetCapture(r,requestPin,v,h);need(request===r&&ticket===revision,'Target request changed.');
  },onLoad:(v,h)=>{incoming=v;incomingPin=h;revision++;captureConsent.checked=false;refresh();},
    onInvalidate:()=>{incoming=null;incomingPin=null;revision++;captureConsent.checked=false;refresh();}});
  const checkpointFile=pinnedFile('Original private selected target checkpoint',{verify:async(v,h)=>{
    const b=basis(),ticket=revision;need(b,'Recompute current company release status first.');
    await T.inspectTargetCheckpoint(v,h);await T.verifyTargetRequest(b,v.request,v.request_sha256);
    need(ticket===revision&&basis()===b,'Current release evidence changed.');
  },onLoad:(v,h)=>{loadedCheckpoint=v;loadedCheckpointPin=h;revision++;restoreCheckpointConsent.checked=false;refresh();},
    onInvalidate:()=>{loadedCheckpoint=null;loadedCheckpointPin=null;revision++;restoreCheckpointConsent.checked=false;refresh();}});
  function retainRequest(v,h){
    reset();request=v;requestPin=h;file.clear();drawRequest();drawCaptures();
    msg.textContent='Selected target request SHA-256: '+h+'. Retain independently. Keep the private target binding file with the operator.';refresh();
  }
  function refresh(){
    if(!alive())return;
    const s=snapshot(),b=s.basis??null;
    if(parentBasis!==b){
      parentBasis=b;invalidate();
      if(b&&lastScopePin!==b.scopePin){lastScopePin=b.scopePin;reset();original.clear();file.clear();checkpointFile.clear();}
      drawIssue(b);
    }
    const current=alive()&&!busy&&!s.busy&&!!b;
    accept.disabled=!current||!loadedRequest||!restoreConsent.checked;
    saveRequest.disabled=!current||!request;
    retain.disabled=!current||!request||!incoming||!captureConsent.checked||captures.length>=T.MAX_CAPTURES;
    saveCapture.disabled=!current||!selectCapture.value||!captures.some(c=>c.capture_sha256===selectCapture.value);
    compute.disabled=!current||!request||!computeConsent.checked;save.disabled=!current||!review;
    saveCheckpoint.disabled=!current||!request||!checkpointConsent.checked;
    restoreCheckpoint.disabled=!current||!loadedCheckpoint||!restoreCheckpointConsent.checked;
    issueRefresh?.();
  }
  function drawIssue(b){
    issueRefresh=null;issueHost.replaceChildren();if(!b)return;
    const rows=b.release.rows.filter(r=>r.release_state==='declared_release_current');
    if(!rows.length){issueHost.append(node('p','No current external release declaration is available for a selected target inspection request.'));return;}
    const group=box('Prepare one reviewed target inspection request'),pick=select(rows.map(r=>[r.project_id+'|'+r.skill_name,r.project_id+' / '+r.skill_name])),
      target=input('','Opaque distinct target ID',96),binding=input('','Independently retained private target binding digest',64),
      mapping=input('','Independent target mapping review SHA-256',64),configReview=input('','Independent configuration expectation review SHA-256',64),
      coordinator=input('','Opaque target coordinator ID',96),issued=dateInput(b.release.declared_review_minute),
      maxAge=intInput(60,1,525600),confirm=check(),make=button('Freeze selected target inspection request'),preview=node('div');
    let working=false,localRevision=0;
    const controls=T.CONFIG_SLOTS.map(s=>({s,state:select([['','Select explicitly'],['absent','Expected absent'],['exact','Exact reviewed bytes']]),
      hash:input('','Expected exact file SHA-256',64),bytes:intInput(0,0,T.MAX_READ_BYTES)}));
    const valid=()=>alive()&&basis()===b&&!snapshot().busy&&!busy&&group.isConnected;
    function sync(){
      for(const c of controls)c.hash.disabled=c.bytes.disabled=c.state.value!=='exact';
      make.disabled=!valid()||working||!target.value.trim()||!hex(binding.value.trim())||!hex(mapping.value.trim())||
        !hex(configReview.value.trim())||!coordinator.value.trim()||!issued.value||!confirm.checked||
        controls.some(c=>!c.state.value||c.state.value==='exact'&&!hex(c.hash.value.trim()));
    }
    function edit(){localRevision++;confirm.checked=false;preview.replaceChildren();sync();}
    pick.onchange=target.oninput=binding.oninput=mapping.oninput=configReview.oninput=coordinator.oninput=issued.oninput=maxAge.oninput=edit;
    for(const c of controls)c.state.onchange=c.hash.oninput=c.bytes.oninput=edit;
    confirm.onchange=sync;
    make.onclick=async()=>{
      if(make.disabled)return;let spec;
      try{
        const r=rows.find(x=>x.project_id+'|'+x.skill_name===pick.value);
        spec={project_id:r.project_id,skill_name:r.skill_name,target_id:target.value.trim(),target_binding_sha256:binding.value.trim(),
          target_mapping_review_sha256:mapping.value.trim(),configuration_review_sha256:configReview.value.trim(),
          coordinator_id:coordinator.value.trim(),declared_issued_minute:minute(issued.value),maximum_capture_age_minutes:whole(maxAge.value),
          configuration_expectations:sorted(controls.map(c=>({slot:c.s.slot,expected_sha256:c.state.value==='exact'?c.hash.value.trim():null,
            expected_bytes:c.state.value==='exact'?whole(c.bytes.value):null})),x=>x.slot)};
      }catch(_){msg.textContent='Check exact UTC minute and bounded byte counts.';return;}
      const ticket=localRevision;working=true;sync();
      try{
        const v=await T.makeTargetRequest(b,spec,true);
        if(!valid()||ticket!==localRevision||!confirm.checked)return;
        // Switching to a new request is explicit and preserves prior
        // original files outside the current draft.
        retainRequest(v,v.request_sha256);preview.replaceChildren(node('p','Request SHA-256: '+v.request_sha256));
      }catch(_){if(valid())msg.textContent='Target request refused. Check current exact release, reviewed mapping, binding and every selected file expectation.';}
      finally{working=false;confirm.checked=false;sync();}
    };
    group.append(node('p','On the authorized target machine, run the read-only local CLI bind command first. Share only the binding digest; never upload the private binding file. A distinct reviewed target is not the shadow project.'),
      field('Current declared release assignment',pick),field('Opaque distinct target ID',target),field('Independent private target binding SHA-256',binding),
      field('Independent target mapping review SHA-256',mapping),field('Independent configuration expectation review SHA-256',configReview),
      field('Opaque target coordinator ID',coordinator),field('Declared target request issue UTC minute',issued),
      field('Maximum declared capture age minutes',maxAge));
    for(const c of controls){
      const f=box(c.s.relative_path);f.append(field('Reviewed file expectation',c.state),field('Expected exact file SHA-256',c.hash),
        field('Expected exact file bytes',c.bytes));group.append(f);
    }
    group.append(field('I explicitly inspect the exact reviewed shadow artifact and these project-local file expectations; I retained any previous target evidence.',confirm),
      make,preview);issueHost.append(group);issueRefresh=sync;sync();
  }
  function drawRequest(){
    if(!request){requestHost.replaceChildren();return;}
    const r=request;
    requestHost.replaceChildren(table(['Selected request','Value'],[['Target',r.target_id],['Original project / skill',r.project_id+' / '+r.skill_name],
      ['Original company decision',r.decision_sha256],['Expected exact reviewed shadow skill',r.desired_skill_sha256],['Private binding digest',r.target_binding_sha256],
      ['Declared original release end UTC',utcLabel(r.declared_release_valid_until_minute)],['Maximum declared capture age minutes',r.maximum_capture_age_minutes]]),
      table(['Project-local configuration slot','Expected digest','Expected bytes'],r.configuration_expectations.map(x=>[words(x.slot),x.expected_sha256??'Absent',x.expected_bytes??'Absent'])),
      node('p','The local collector reads only fixed selected project-relative files and returns digests, byte counts and absence/unsafe states. User-level and managed settings, client discovery, actual permissions and semantic compatibility are not covered.'),
      node('p','Local operator: run node scripts/owg_native_target_inspection.mjs --help. Use the original request, private binding, independent pins, explicitly selected project and separate output path.'));
  }
  restoreConsent.onchange=captureConsent.onchange=computeConsent.onchange=selectCapture.onchange=checkpointConsent.onchange=restoreCheckpointConsent.onchange=refresh;
  accept.onclick=async()=>{
    if(accept.disabled)return;
    const b=basis(),v=loadedRequest,h=loadedRequestPin,ticket=revision;busy=true;refresh();
    try{
      await T.verifyTargetRequest(b,v,h);
      if(!alive()||ticket!==revision||!restoreConsent.checked)return;
      retainRequest(v,h);original.clear();
    }catch(_){if(alive())msg.textContent='Request refused. Check independently retained historical release evidence.';}
    finally{busy=false;restoreConsent.checked=false;refresh();}
  };
  saveRequest.onclick=()=>{if(!saveRequest.disabled)downloadJson(download,'owg-company-target-inspection-request.json',request);};
  retain.onclick=async()=>{
    if(retain.disabled)return;
    const r=request,h=requestPin,v=incoming,p=incomingPin,ticket=revision;busy=true;refresh();
    try{
      await T.inspectTargetCapture(r,h,v,p);
      need(!captures.some(c=>c.capture_sha256===p||c.capture.run_id===v.run_id),'Duplicate target capture.');
      const prior=captures.at(-1)?.capture;
      if(prior)need(v.declared_capture_started_minute>=prior.declared_capture_finished_minute,'Overlapping or reversed capture windows.');
      if(!alive()||ticket!==revision||!captureConsent.checked)return;
      captures=[...captures,{capture:v,capture_sha256:p}];invalidate();drawCaptures();file.clear();
      msg.textContent='Exact selected target capture retained. Recompute current release at a declared minute at or after this capture if necessary.';
    }catch(_){if(alive())msg.textContent='Capture refused. Check original request, independent pin, unique run and declared capture order.';}
    finally{busy=false;captureConsent.checked=false;refresh();}
  };
  function drawCaptures(){
    const snapshot=captures,prev=button('Previous target capture page'),next=button('Next target capture page'),listHost=node('div');let page=0;
    selectCapture.replaceChildren();for(const c of snapshot){const o=node('option',c.capture.run_id+' / '+utcLabel(c.capture.declared_capture_finished_minute));o.value=c.capture_sha256;selectCapture.append(o);}
    function draw(){
      if(captures!==snapshot||!alive())return;
      const rows=snapshot.slice().reverse(),pages=Math.max(1,Math.ceil(rows.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      listHost.replaceChildren(node('p',rows.length+' retained observations; page '+(page+1)+' / '+pages+'.'),
        table(['Declared started UTC','Declared finished UTC','Selected skill directory','Selected files','Capture digest'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(({capture:c})=>[utcLabel(c.declared_capture_started_minute),utcLabel(c.declared_capture_finished_minute),
            words(c.skill_directory_state),c.all_selected_file_expectations_match?'Match':'Discrepancy',c.capture_sha256])));
    }
    prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};captureHost.replaceChildren(prev,next,listHost);draw();
  }
  saveCapture.onclick=()=>{if(!saveCapture.disabled)downloadJson(download,'owg-company-target-capture.json',captures.find(c=>c.capture_sha256===selectCapture.value).capture);};
  compute.onclick=async()=>{
    if(compute.disabled)return;const b=basis(),r=request,h=requestPin,all=captures.slice(),ticket=revision;busy=true;review=null;reviewHost.replaceChildren();refresh();
    try{
      const v=await T.makeTargetReview(b,r,h,all,true);
      if(!alive()||ticket!==revision||!computeConsent.checked)return;
      review=v;reviewHost.replaceChildren(table(['Target review state','Value'],[['Declared release state',words(v.current_release_state)],
        ['Selected target inspection',words(v.target_review_state)],['Retained captures',v.capture_count],['Historical discrepancy captures',v.historical_discrepancy_capture_count],
        ['Latest declared capture age minutes',v.latest_capture_age_minutes??'Unknown']]),
        table(['Selected file','Observed state','Expected match','Observed bytes','Observed SHA-256'],v.latest_file_observations.map(x=>[
          words(x.slot),words(x.file_state),words(x.match_state),x.observed_bytes??'Unknown',x.observed_sha256??'Unknown'])),
        table(['Retained observation','Changed selected file slots','Selected skill directory state changed'],v.rows.map(x=>[
          x.run_id+' / '+utcLabel(x.declared_capture_finished_minute),x.observed_file_changes.map(q=>words(q.slot)+' ('+words(q.previous_match_state)+' → '+words(q.current_match_state)+')').join('; ')||'None reported',
          x.selected_skill_directory_state_changed===null?'Initial observation':x.selected_skill_directory_state_changed?'Yes':'No'])),
        node('p','Matching files do not establish effective configuration, production artifact semantics, actual client permissions, invocation, deployment or business outcomes.'),
        node('p','Review SHA-256: '+v.review_sha256));
      msg.textContent='Exact selected target observation review recomputed.';
    }catch(_){if(alive())msg.textContent='Target review refused. Check original release history, exact capture inventory and current declared review minute.';}
    finally{busy=false;computeConsent.checked=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-company-target-inspection-review.json',review);};
  saveCheckpoint.onclick=async()=>{
    if(saveCheckpoint.disabled)return;const ticket=revision,r=request,h=requestPin,all=captures.slice();busy=true;refresh();
    try{const v=await T.makeTargetCheckpoint(r,h,all,true);if(!alive()||ticket!==revision||!checkpointConsent.checked)return;
      downloadJson(download,'owg-PRIVATE-target-inspection-checkpoint.json',v);msg.textContent='Target checkpoint SHA-256: '+v.checkpoint_sha256+'. Retain independently.';}
    catch(_){if(alive())msg.textContent='Target checkpoint refused. Check original capture inventory and document budget.';}
    finally{busy=false;checkpointConsent.checked=false;refresh();}
  };
  restoreCheckpoint.onclick=async()=>{
    if(restoreCheckpoint.disabled)return;const b=basis(),v=loadedCheckpoint,p=loadedCheckpointPin,ticket=revision;busy=true;refresh();
    try{
      await T.inspectTargetCheckpoint(v,p);await T.verifyTargetRequest(b,v.request,v.request_sha256);
      if(request){const old=await T.makeTargetCheckpoint(request,requestPin,captures,true);
        need(T.extendsTargetCheckpoint(old,v),'Restore must extend the same exact request and capture history.');}
      if(!alive()||ticket!==revision||!restoreCheckpointConsent.checked)return;
      retainRequest(v.request,v.request_sha256);captures=v.captures.slice();invalidate();drawCaptures();checkpointFile.clear();
      msg.textContent='Exact selected target checkpoint restored.';
    }catch(_){if(alive())msg.textContent='Checkpoint restore refused. Existing exact capture history may not be shortened or rewritten.';}
    finally{busy=false;restoreCheckpointConsent.checked=false;refresh();}
  };
  root.append(issueHost,original.host,field('I explicitly retain this exact original request and preserve prior target evidence separately.',restoreConsent),accept,
    requestHost,saveRequest,file.host,field('I explicitly retain this exact read-only target capture.',captureConsent),retain,captureHost,
    field('Selected original retained target capture',selectCapture),saveCapture,
    field('I explicitly reconcile the selected target observations against the current exact release history.',computeConsent),compute,msg,reviewHost,save,checkpointFile.host,field('I explicitly restore exact target history without shortening or rewriting it.',restoreCheckpointConsent),restoreCheckpoint,
    field('I explicitly retain the selected original minimized request and capture history.',checkpointConsent),saveCheckpoint);
  host.append(root);refresh();return {refresh,clear(){disposed=true;revision++;reset();root.replaceChildren();}};
}
