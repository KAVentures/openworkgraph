/* Independent reviewer workstation; no private key or arm mapping input exists. */
import * as op from './implementation_delivery_operator.js';
import {GRADES,requireValue} from './implementation_delivery_study.js';
import {node,button,field,select,input,check,status,section,box,table,opaqueError,downloadJson,pinnedFile,digestField}
  from './implementation_delivery_ui_common.js';

export function mountStudyReviewer(host,{download}){
  const panel=section('owgStudyReviewer','Independent reviewer: grade blinded discovery candidates',
    'Load only the reviewer packet and its retained digest. Never request the coordinator’s private mapping, work orders or arm return bundles. Candidate wording may reveal the arm; the software cannot verify blinding or reviewer independence.');
  const identity=input('','Opaque reviewer ID'),confirm=check(),selector=select([]),previous=button('Previous candidate'),next=button('Next candidate'),
    summary=node('div'),editor=node('div'),message=status('Load the original review packet.'),freeze=button('Validate grade return'),downloadGrades=button('Download grade return');
  let packet=null,packetPin=null,parsed=null,active=0,grades=new Map(),result=null,busy=false,generation=0,editState=null;
  function invalidate(){
    generation++;result=null;confirm.checked=false;refresh();
  }
  function refresh(){
    const n=packet?.items.length||0;
    previous.disabled=busy||!packet||active<=0;next.disabled=busy||!packet||active>=n-1;
    selector.disabled=busy||!n;identity.disabled=busy;freeze.disabled=busy||!packet||!identity.value.trim()||!confirm.checked;
    downloadGrades.disabled=busy||!result;confirm.disabled=busy||!packet;
  }
  function reset(){
    invalidate();packet=null;packetPin=null;parsed=null;active=0;grades=new Map();editState=null;
    selector.replaceChildren();summary.replaceChildren();editor.replaceChildren();refresh();
  }
  const imported=pinnedFile('Independent blinded reviewer packet',{
    verify:op.inspectBlindPacket,onLoad:async(v,p)=>{
      reset();const ticket=generation,inventory=await op.inspectBlindPacket(v,p);
      if(ticket!==generation)return;
      packet=v;packetPin=p;parsed=inventory;
      packet.items.forEach((item,i)=>{const n=node('option','Candidate '+(i+1)+' / '+item.unit_id);n.value=String(i);selector.append(n);});
      selector.value='0';render();message.textContent='Packet validated. Review each candidate against the frozen reference opportunities.';
    },onInvalidate:reset});
  function renderProgress(){
    summary.replaceChildren();
    if(!packet)return;
    const rows=[...grades.values()],graded=rows.filter(r=>r.disposition!=='unresolved').length;
    summary.append(node('p',graded+' independently graded of '+packet.items.length+' returned candidates. '+(packet.items.length-graded)+' unresolved.'));
  }
  function render(){
    editor.replaceChildren();editState=null;renderProgress();
    if(!packet||!packet.items.length){refresh();return;}
    const item=packet.items[active],unit=parsed.units.get(item.unit_id),previousGrade=grades.get(item.blind_id);
    const state={disposition:previousGrade?.disposition||'unresolved',truth_id:previousGrade?.truth_id||'',
      evidence:previousGrade?.review_evidence_sha256||''};editState=state;
    const candidateBox=box('Candidate '+(active+1)+' / '+packet.items.length);
    candidateBox.append(node('p','Unit: '+item.unit_id),node('p',item.description),node('p','Frozen rubric SHA-256: '+unit.review_rubric_sha256));
    const truthBox=box('Independent reference opportunities');
    for(const t of unit.opportunities)truthBox.append(node('h5',t.truth_id+' — '+t.importance),node('p',t.description),
      node('p','Reference evidence: '+t.evidence_sha256));
    const grade=select(GRADES.map(v=>[v,v.replaceAll('_',' ')]),state.disposition),
      truth=select([['','Choose reference opportunity'],...unit.opportunities.map(t=>[t.truth_id,t.truth_id+' — '+t.importance])],state.truth_id),
      evidence=digestField('Retained independent review evidence',state.evidence,v=>{state.evidence=v;markEdited();}),
      apply=button('Save independent grade for this candidate'),clear=button('Leave this candidate unresolved'),saved=status(previousGrade?'Previously saved disposition: '+previousGrade.disposition:'No saved grade.');
    function controls(){
      truth.disabled=grade.value!=='matched';evidence.raw.disabled=grade.value==='unresolved';
      evidence.file.disabled=evidence.hash.disabled=grade.value==='unresolved';
    }
    function markEdited(){
      invalidate();saved.textContent='Unsaved edit. Save the grade before navigating.';
      // An edited grade must not survive as a stale earlier result.
      grades.delete(item.blind_id);renderProgress();
    }
    grade.onchange=()=>{state.disposition=grade.value;if(grade.value!=='matched'){state.truth_id='';truth.value='';}markEdited();controls();};
    truth.onchange=()=>{state.truth_id=truth.value;markEdited();};
    apply.onclick=async()=>{
      if(busy||!packet)return;
      const ticket=++generation,selected=packet,p=packetPin,id=identity.value.trim(),index=active;
      busy=true;refresh();apply.disabled=true;
      try{
        const row=await op.makeGrade(selected,p,item.blind_id,id,state.disposition,
          state.disposition==='matched'?state.truth_id:null,state.disposition==='unresolved'?null:state.evidence);
        if(ticket!==generation||packet!==selected||active!==index||identity.value.trim()!==id)return;
        grades.set(item.blind_id,row);saved.textContent='Saved '+row.disposition+'.';
        result=null;confirm.checked=false;renderProgress();
      }catch(e){if(ticket===generation)saved.textContent=opaqueError(e);}
      finally{busy=false;apply.disabled=false;refresh();}
    };
    clear.onclick=()=>{
      if(busy)return;grades.set(item.blind_id,{blind_id:item.blind_id,disposition:'unresolved'});invalidate();render();
    };
    candidateBox.append(truthBox,field('Independent grade',grade),field('Matched reference',truth),evidence.host,apply,clear,saved);
    editor.append(candidateBox);controls();refresh();
  }
  identity.oninput=()=>{
    if(grades.size){grades=new Map();message.textContent='Reviewer identity changed; prior grades cleared.';}
    invalidate();render();
  };
  confirm.onchange=refresh;
  selector.onchange=()=>{if(!busy){active=Number(selector.value);render();}};
  previous.onclick=()=>{if(!previous.disabled){active--;selector.value=String(active);render();}};
  next.onclick=()=>{if(!next.disabled){active++;selector.value=String(active);render();}};
  freeze.onclick=async()=>{
    if(freeze.disabled)return;
    const ticket=++generation,selected=packet,p=packetPin,id=identity.value.trim(),rows=[...grades.values()];
    busy=true;result=null;refresh();
    try{
      const value=await op.makeGradeReturn(selected,p,id,rows,true);
      if(ticket!==generation||packet!==selected)return;
      result=value;message.textContent='Grade return validated. Retain the independent digest separately: '+result.grades_sha256;
    }catch(e){if(ticket===generation)message.textContent=opaqueError(e);}
    finally{busy=false;refresh();}
  };
  downloadGrades.onclick=()=>{if(!downloadGrades.disabled)downloadJson(download,'owg-blinded-discovery-grades.json',result);};
  panel.append(imported.host,field('Reviewer ID',identity),summary,field('Candidate',selector),previous,next,editor,
    field('I reviewed these candidates independently using the frozen rubric, and unresolved grades remain unresolved.',confirm),
    freeze,downloadGrades,message);
  host.append(panel);refresh();return {clear:()=>imported.clear()};
}
