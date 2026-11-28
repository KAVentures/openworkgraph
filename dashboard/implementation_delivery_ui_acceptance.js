/* Independent acceptance packet handoffs inside the existing ledger editor. */
import * as review from './implementation_delivery_acceptance.js';
import * as study from './implementation_delivery_study.js';
import {node,button,field,select,input,check,status,box,digestField,utcLabel,clone,opaqueError,
  table,downloadJson,pinnedFile} from './implementation_delivery_ui_common.js';
import {parseUtcMinute} from './implementation_delivery_ui_enrollment.js';

const LABELS={reviewed_spec_sha256:'Reviewed specification',skill_sha256:'Exact skill version',
  client_setup_sha256:'Target-client setup record',invocation_sha256:'Actual target-client invocation record',
  output_sha256:'Exact output artifact',source_check_sha256:'Independent source check',
  source_state_sha256:'Frozen source state',acceptance_rubric_sha256:'Frozen acceptance rubric'};
const FLAGS={task_success:'Task succeeded',consequential_wrong_action:'Consequential wrong action occurred',
  exception_handling_adequate:'Exception handling adequate',authorization_requirements_reviewed:'Authorization requirements independently reviewed',
  rollback_reviewed:'Rollback reviewed',source_outcome_met:'Independent source outcome criterion met'};
const INPUTS=review.ARTIFACTS.filter(k=>!['skill_sha256','source_state_sha256','acceptance_rubric_sha256'].includes(k));
function boolField(label,value,change){
  const n=select([['','Choose explicitly'],['yes','Yes'],['no','No']],value===true?'yes':value===false?'no':'');
  n.onchange=()=>change(n.value==='yes'?true:n.value==='no'?false:null);return field(label,n);
}
function dateInput(value,change){
  const n=input('');n.type='datetime-local';n.step='60';n.value=value===null?'':utcLabel(value).replace(/Z$/,'');
  n.oninput=()=>{let v=null;try{if(n.value)v=parseUtcMinute(n.value);}catch(_){}change(v);};return n;
}
export function mountAcceptanceCoordinator(host,{basis,reviewPin,protocol,getDraft,applyDraft,download}){
  const panel=box('Independent skill delivery acceptance handoff');
  panel.append(node('p','Assign only completed review-pending attempts. Keep the private mapping in the coordinator workspace. Provide original approved artifacts separately to the independent reviewer. A packet does not establish that the artifacts are authentic or that a business outcome occurred.'));
  const targets=node('div'),refreshTargets=button('Refresh pending attempts from the ledger'),prepare=button('Prepare blinded delivery reviewer packet'),
    confirm=check(),message=status('Select pending attempts and retain exact artifact references.'),downloads=node('div');
  let chosen=new Map(),output=null,generation=0,busy=false;
  function refresh(){prepare.disabled=busy||!confirm.checked||!chosen.size;refreshTargets.disabled=busy;}
  function invalidate(){generation++;output=null;downloads.replaceChildren();confirm.checked=false;refresh();}
  function draw(){
    invalidate();chosen=new Map();targets.replaceChildren();
    let pending=[];
    try{pending=review.pendingAttempts(getDraft());}catch(e){message.textContent=opaqueError(e);return;}
    targets.append(node('p',pending.length+' pending attempts in the current draft. Select up to 100 for one reviewer packet.'));
    if(!pending.length){targets.append(node('p','Record an exact skill version and change the completed attempt to review pending first.'));return;}
    const choice=select(pending.map(r=>[r.attempt_id,r.unit_id+' / '+r.arm+' / '+r.truth_id+' / '+r.attempt_id]),pending[0].attempt_id);
    const add=button('Add selected pending attempt'),items=node('div');
    function list(){
      items.replaceChildren();
      for(const row of chosen.values()){
        const item=box(row.attempt_id),remove=button('Remove from packet draft');
        for(const k of INPUTS)item.append(digestField(LABELS[k],row[k],v=>{row[k]=v;invalidate();}).host);
        remove.onclick=()=>{chosen.delete(row.attempt_id);invalidate();list();};
        item.append(remove);items.append(item);
      }
      add.disabled=chosen.size>=Math.min(100,pending.length);refresh();
    }
    add.onclick=()=>{
      if(chosen.size>=100||chosen.has(choice.value))return;
      chosen.set(choice.value,{attempt_id:choice.value,...Object.fromEntries(INPUTS.map(k=>[k,'']))});
      invalidate();list();
    };
    targets.append(field('Pending attempt',choice),add,items);list();
  }
  refreshTargets.onclick=draw;confirm.onchange=refresh;
  prepare.onclick=async()=>{
    if(prepare.disabled)return;
    const ticket=++generation;busy=true;refresh();
    try{
      const current=getDraft(),snapshot=study.canonical(current),selected=clone([...chosen.values()]);
      const value=await review.makePacket(basis,reviewPin,protocol,protocol.protocol_sha256,current,selected,true);
      if(ticket!==generation)return;
      study.requireValue(study.canonical(getDraft())===snapshot,'Ledger draft changed during preparation; prepare again.');
      output=value;downloads.replaceChildren(node('p','Packet pin: '+value.packet.packet_sha256),
        node('p','Private mapping pin: '+value.key.key_sha256));
      const save=button('Download independent delivery reviewer packet'),saveKey=button('Download PRIVATE delivery mapping'),
        privateConfirm=check();
      save.onclick=()=>{if(output===value)downloadJson(download,'owg-blind-delivery-review-packet.json',value.packet);};
      saveKey.disabled=true;privateConfirm.onchange=()=>{saveKey.disabled=!privateConfirm.checked;};
      saveKey.onclick=()=>{if(output===value&&!saveKey.disabled)downloadJson(download,'owg-PRIVATE-delivery-review-key.json',value.key);};
      downloads.append(save,field('I will keep the private mapping separate from the reviewer.',privateConfirm),saveKey);
      message.textContent='Delivery reviewer packet prepared. Retain both pins independently.';
    }catch(e){if(ticket===generation)message.textContent=opaqueError(e);}
    finally{busy=false;refresh();}
  };
  const intake=box('Reconcile independent delivery grade return'),approve=check(),apply=button('Apply exact independent grades to pending attempts'),
    intakeMessage=status('Load the original packet, private mapping and returned grades with independently retained pins.');
  let packet=null,key=null,returned=null,packetPin=null,keyPin=null,returnPin=null,intakeBusy=false;
  function intakeRefresh(){apply.disabled=intakeBusy||!packet||!key||!returned||!approve.checked;}
  const p=pinnedFile('Original blinded delivery packet',{verify:review.inspectPacket,
    onLoad:(v,h)=>{packet=v;packetPin=h;returned=null;returnPin=null;approve.checked=false;intakeRefresh();},
    onInvalidate:()=>{packet=null;returned=null;approve.checked=false;intakeRefresh();}});
  const k=pinnedFile('PRIVATE delivery mapping',{verify:review.inspectKey,
    onLoad:(v,h)=>{key=v;keyPin=h;approve.checked=false;intakeRefresh();},
    onInvalidate:()=>{key=null;approve.checked=false;intakeRefresh();}});
  const r=pinnedFile('Independent delivery grade return',{verify:async(v,h)=>{
    study.requireValue(packet,'Load the original reviewer packet first.');await review.verifyReturn(packet,packetPin,v,h);
  },onLoad:(v,h)=>{returned=v;returnPin=h;approve.checked=false;intakeRefresh();},
    onInvalidate:()=>{returned=null;approve.checked=false;intakeRefresh();}});
  approve.onchange=intakeRefresh;
  apply.onclick=async()=>{
    if(apply.disabled)return;
    intakeBusy=true;intakeRefresh();
    try{
      const initial=getDraft(),snapshot=study.canonical(initial);
      const result=await review.applyReturn(basis,reviewPin,protocol,protocol.protocol_sha256,initial,packet,packetPin,
        key,keyPin,returned,returnPin,true);
      study.requireValue(study.canonical(getDraft())===snapshot,'Ledger draft changed during review; reconcile again.');
      applyDraft(result.ledger_spec);
      intakeMessage.textContent=result.applied_attempt_ids.length+' acceptance grades applied; '+result.unresolved_attempt_ids.length+
        ' attempts remain pending. Freeze the updated ledger separately. Retain the original packet, mapping and return as independent evidence.';
      approve.checked=false;draw();
    }catch(e){intakeMessage.textContent=opaqueError(e);}
    finally{intakeBusy=false;intakeRefresh();}
  };
  intake.append(p.host,k.host,r.host,field('Apply independent grades to the exact pending attempt inventory only.',approve),apply,intakeMessage);
  panel.append(refreshTargets,targets,field('I selected the exact attempts and original artifact references for an independent reviewer.',confirm),
    prepare,downloads,message,intake);host.append(panel);draw();intakeRefresh();
  return {refresh:draw};
}

export function mountDeliveryReviewer(host,{download}){
  const panel=box('Independent blinded skill delivery reviewer');
  panel.append(node('p','Load only the reviewer packet, not its private mapping. Compare exact original artifacts before grading. Use an authorized independent source system or independently reviewed source evidence according to the frozen rubric. If a necessary artifact or conclusion is unavailable, leave that item unresolved.'));
  const workspace=node('div'),message=status('Load the independent delivery reviewer packet.'),reviewer=input('','Opaque independent reviewer ID'),
    confirm=check(),save=button('Download independent delivery grade return');
  let packet=null,packetPin=null,grades=[],generation=0,busy=false;
  function refresh(){save.disabled=busy||!packet||!confirm.checked||!reviewer.value.trim();}
  function invalidate(){generation++;confirm.checked=false;refresh();}
  const loaded=pinnedFile('Blinded delivery reviewer packet',{verify:review.inspectPacket,onLoad:(v,p)=>{
    packet=v;packetPin=p;grades=review.gradeTemplate(v);invalidate();draw();
  },onInvalidate:()=>{packet=null;grades=[];invalidate();draw();}});
  function draw(){
    workspace.replaceChildren();if(!packet)return;
    const choice=select(packet.items.map((i,n)=>[n,'Blind item '+(n+1)+' / '+i.importance]),0),itemHost=node('div'),progress=status('');
    function show(){
      const n=Number(choice.value),item=packet.items[n],row=grades[n];itemHost.replaceChildren();
      progress.textContent=grades.filter(g=>g.disposition==='reviewed').length+' reviewed / '+grades.length+' total items. Unresolved items remain explicit.';
      if(!item||!row)return;
      itemHost.append(node('p',item.reference_description),node('p','Importance: '+item.importance));
      const disposition=select([['unresolved','Unresolved'],['reviewed','Independently reviewed']],row.disposition);
      disposition.onchange=()=>{
        grades[n]=disposition.value==='unresolved'?{blind_id:item.blind_id,disposition:'unresolved'}:
          {blind_id:item.blind_id,disposition:'reviewed',reviewed_minute:null,review_evidence_sha256:'',
            artifact_matches_declared:Object.fromEntries(review.ARTIFACTS.map(k=>[k,false])),
            ...Object.fromEntries(review.FLAGS.map(k=>[k,null]))};
        invalidate();show();
      };
      itemHost.append(field('Acceptance disposition',disposition));
      if(row.disposition==='unresolved')return;
      for(const key of review.ARTIFACTS){
        const group=box(LABELS[key]),file=node('input');file.type='file';
        const hash=button('Check exact original file'),result=status(row.artifact_matches_declared[key]?'Exact bytes match.':'Not checked.');
        group.append(node('p','Expected pin: '+item.artifact_pins[key]),file,hash,result);
        let token=0;
        file.onchange=()=>{token++;row.artifact_matches_declared[key]=false;result.textContent='File changed; check again.';invalidate();};
        hash.onclick=async()=>{
          if(!file.files?.[0]){result.textContent='Choose an original artifact.';return;}
          const ticket=++token,f=file.files[0],localPacket=packet;hash.disabled=true;
          try{
            const checked=await review.compareArtifact(localPacket,packetPin,item.blind_id,key,f);
            if(ticket!==token||file.files?.[0]!==f||packet!==localPacket||grades[n]!==row)return;
            row.artifact_matches_declared[key]=checked.matches;result.textContent=checked.matches?'Exact bytes match.':'Exact bytes do not match.';
            invalidate();
          }catch(e){result.textContent=opaqueError(e);}
          finally{hash.disabled=false;}
        };
        itemHost.append(group);
      }
      itemHost.append(field('Independent review time (UTC)',dateInput(row.reviewed_minute,v=>{row.reviewed_minute=v;invalidate();})),
        digestField('Independent acceptance review evidence',row.review_evidence_sha256,v=>{row.review_evidence_sha256=v;invalidate();}).host);
      for(const [k,label] of Object.entries(FLAGS))itemHost.append(boolField(label,row[k],v=>{row[k]=v;invalidate();}));
    }
    choice.onchange=show;workspace.append(field('Blind item',choice),progress,itemHost);show();
  }
  reviewer.oninput=invalidate;confirm.onchange=refresh;
  save.onclick=async()=>{
    if(save.disabled)return;
    const ticket=++generation,localPacket=packet,localPin=packetPin,rows=clone(grades),id=reviewer.value.trim();
    busy=true;refresh();
    try{
      const returned=await review.makeReturn(localPacket,localPin,id,rows,true);
      if(ticket!==generation||packet!==localPacket)return;
      downloadJson(download,'owg-independent-delivery-grades.json',returned);
      message.textContent='Return exported. Retain the exact return pin independently: '+returned.return_sha256;
      confirm.checked=false;
    }catch(e){if(ticket===generation)message.textContent=opaqueError(e);}
    finally{busy=false;refresh();}
  };
  panel.append(loaded.host,field('Independent reviewer ID',reviewer),workspace,
    field('These are my independent grades; all unavailable items remain unresolved.',confirm),save,message);
  host.append(panel);refresh();return {clear(){generation++;packet=null;grades=[];workspace.replaceChildren();}};
}
