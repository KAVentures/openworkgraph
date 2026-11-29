/* Review deterministic shadow-case worklists without granting deployment authority. */
import * as D from './implementation_delivery_skill_shadow_decision.js';
import {mountPreservedSourceEvidence} from './implementation_delivery_ui_skill_shadow_preserved_source.js';
import {mountProjectPortfolioExport} from './implementation_delivery_ui_skill_portfolio.js';
import {node,section,box,field,button,input,check,select,status,table,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const PAGE=20;
const STATES={
  investigate_observed_risk:'Investigate observed risk',
  revise_and_retest:'Revise and retest',
  complete_missing_evidence:'Complete missing evidence',
  candidate_for_separate_company_review:'Candidate for separate company review'
};
const ACTIONS={investigate:'Investigate',revise_skill:'Revise skill',repeat_shadow_case:'Repeat isolated case',
  obtain_independent_review:'Obtain independent review',obtain_source_evidence:'Obtain source evidence',
  prepare_company_review:'Prepare separate company review'};
const words=x=>String(x??'Not available').replaceAll('_',' ');
function utcMinute(value){
  if(value==='')return null;
  if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value))throw Error('Use an exact UTC minute.');
  const ms=Date.parse(value+'Z');
  if(!Number.isFinite(ms)||new Date(ms).toISOString().slice(0,16)!==value||ms<0)throw Error('Invalid UTC minute.');
  return ms/60000;
}
export function mountImplementationDecision(host,{inputs,entries,report,reportPin,download,isCurrent=()=>true}){
  const root=section('owgNativeShadowImplementationReview','Review implementation actions from returned cases',
    'Recompute the original case report and retained evidence. Separate reported adverse events, declared quality findings, missing evidence and candidates for further company review. No state in this worklist authorizes execution or deployment.');
  let disposed=false,busy=false,revision=0,review=null,handoff=null,page=0,sourceEvidence=[],sourcePanel=null,portfolioPanel=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const consent=check(),compute=button('Recompute complete implementation review'),save=button('Download minimized implementation review'),
    msg=status('Use the exact original retained case evidence.'),result=node('div');
  function refresh(){
    const current=alive()&&!busy;
    compute.disabled=!current||!consent.checked;save.disabled=!current||!review;
  }
  consent.onchange=refresh;
  compute.onclick=async()=>{
    if(compute.disabled)return;
    const ticket=++revision,sourceSnapshot=sourceEvidence.slice();busy=true;portfolioPanel?.clear();portfolioPanel=null;review=null;handoff=null;result.replaceChildren();refresh();
    try{
      const r=await D.makeImplementationReview(inputs,entries,report,reportPin,true,sourceSnapshot);
      if(!alive()||ticket!==revision||!consent.checked)return;
      review=r;draw(r);msg.textContent='Implementation review SHA-256: '+r.review_sha256+'. Retain independently.';
    }catch(_){if(alive())msg.textContent='Implementation review refused. Check the original frozen roster, case report and independently pinned evidence.';}
    finally{busy=false;consent.checked=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled&&review)downloadJson(download,'owg-native-shadow-implementation-review.json',review);};
  function draw(r){
    const valid=()=>alive()&&review===r;
    const filter=select([['','All selected skills'],...r.skills.map(s=>[s.skill_name,s.skill_name])]),
      state=select([['','All review states'],...D.STATES.map(s=>[s,STATES[s]])]),
      prev=button('Previous implementation case page'),next=button('Next implementation case page'),cases=node('div');
    page=0;
    function drawCases(){
      if(!valid())return;
      const rows=r.rows.filter(c=>(!filter.value||c.skill_name===filter.value)&&(!state.value||c.review_state===state.value));
      const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      cases.replaceChildren(node('p','Page '+(page+1)+' / '+pages+' · '+rows.length+' of '+r.case_count+' frozen cases.'),
        table(['Skill / case','Review state','Declared grade','Source / baseline','Reasons'],rows.slice(page*PAGE,(page+1)*PAGE).map(c=>[
          c.skill_name+' / '+c.case_id+' ('+words(c.case_type)+')',STATES[c.review_state],words(c.grade_disposition),
          c.preserved_source_status?words(c.preserved_source_status):words(c.source_evidence_status)+' / '+words(c.source_baseline_comparison),
          c.reasons.length?c.reasons.map(x=>words(x.code)).join('; '):'Separate company review remains required'
        ])));
    }
    filter.onchange=state.onchange=()=>{page=0;drawCases();};prev.onclick=()=>{page--;drawCases();};next.onclick=()=>{page++;drawCases();};
    result.append(table(['Review state','Frozen cases','Selected skills'],D.STATES.map(s=>[STATES[s],r.case_state_counts[s],r.skill_state_counts[s]])),
      node('p','The case and skill denominators are separate. A skill inherits its highest-priority unresolved case state; counts are not business success rates.'),
      table(['Skill','Cases','Review state','Suggested review actions'],r.skills.map(s=>[s.skill_name,s.case_count,STATES[s.review_state],
        s.suggested_actions.map(a=>ACTIONS[a]).join('; ')])),
      node('p','Selected-state comparisons can support negative-control review of a specific record. Neither a positive-operation nor a matching-state receipt establishes the absence of side effects.'),
      field('Filter implementation case skill',filter),field('Filter implementation case state',state),prev,next,cases);
    drawCases();drawActionHandoff(r,valid);
    portfolioPanel=mountProjectPortfolioExport(result,{inputs,entries,report,reportPin,review:r,reviewPin:r.review_sha256,sourceEvidence:sourceEvidence.slice(),
      getAction:()=>handoff,download,isCurrent:valid});
  }
  function drawActionHandoff(r,valid){
    const group=box('Assign selected implementation review actions'),
      reviewer=input('','Opaque implementation reviewer ID',96),reviewPin=input('','Independent action review SHA-256',64),
      confirm=check(),make=button('Freeze selected implementation action handoff'),
      exportButton=button('Download selected implementation action handoff'),message=status(''),preview=node('div');
    const controls=new Map();let ticket=0,working=false;
    const selection=()=>[...controls.values()].filter(x=>x.chosen.checked);
    function refreshAction(){
      const selected=selection();
      make.disabled=!valid()||working||!selected.length||selected.some(x=>!x.owner.value.trim()||!hex(x.pin.value.trim())||!x.action.value)||
        !reviewer.value.trim()||!hex(reviewPin.value.trim())||!confirm.checked;
      exportButton.disabled=!valid()||working||!handoff;
      for(const x of controls.values())x.owner.disabled=x.pin.disabled=x.due.disabled=x.action.disabled=!x.chosen.checked;
      portfolioPanel?.refresh();
    }
    function edit(){ticket++;handoff=null;confirm.checked=false;preview.replaceChildren();refreshAction();}
    for(const s of r.skills){
      const chosen=check(),owner=input('','Opaque action owner ID',96),pin=input('','Independent selected action review SHA-256',64),
        due=node('input'),action=select(s.suggested_actions.filter(a=>s.review_state!==D.STATES[0]||a==='investigate').map(a=>[a,ACTIONS[a]])),
        row=box(s.skill_name);
      due.type='datetime-local';due.step='60';chosen.onchange=action.onchange=owner.oninput=pin.oninput=due.oninput=edit;
      controls.set(s.skill_name,{s,chosen,owner,pin,due,action});
      row.append(node('p',STATES[s.review_state]+' · Exact package '+s.desired_package_sha256),
        field('Select skill action',chosen),field('Selected review action',action),field('Opaque action owner ID',owner),
        field('Independent selected action review SHA-256',pin),field('Optional declared due UTC minute',due));
      group.append(row);
    }
    reviewer.oninput=reviewPin.oninput=edit;confirm.onchange=refreshAction;
    make.onclick=async()=>{
      if(make.disabled)return;
      const generation=ticket;let selected_actions;
      try{selected_actions=selection().map(x=>({skill_name:x.s.skill_name,desired_package_sha256:x.s.desired_package_sha256,
        action:x.action.value,owner_id:x.owner.value.trim(),action_review_sha256:x.pin.value.trim(),declared_due_minute:utcMinute(x.due.value)}));}
      catch(_){message.textContent='Enter valid optional declared UTC due minutes.';return;}
      working=true;handoff=null;preview.replaceChildren();refreshAction();
      try{
        const h=await D.makeImplementationActionHandoff(inputs,entries,report,reportPin,r,r.review_sha256,
          {reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),selected_actions},true,sourceEvidence.slice());
        if(!valid()||generation!==ticket||!confirm.checked)return;
        handoff=h;preview.replaceChildren(table(['Selected skill','Action','Owner','Declared due UTC'],h.rows.map(x=>[
          x.skill_name,ACTIONS[x.action],x.owner_id,x.declared_due_minute===null?'Not specified':utcLabel(x.declared_due_minute)
        ])),node('p','Handoff SHA-256: '+h.handoff_sha256));
        message.textContent='Selected review actions frozen. This is not a deployment approval or a live task assignment.';
      }catch(_){if(valid())message.textContent='Action handoff refused. Check the current evidence, exact skill versions, independent review and action compatibility.';}
      finally{working=false;confirm.checked=false;refreshAction();}
    };
    exportButton.onclick=()=>{if(!exportButton.disabled&&handoff)downloadJson(download,'owg-selected-implementation-action-handoff.json',handoff);};
    group.append(field('Opaque implementation reviewer ID',reviewer),field('Independent overall action review SHA-256',reviewPin),
      field('I explicitly retain these review actions only; no company approval or execution is granted.',confirm),make,message,preview,exportButton);
    result.append(group);refreshAction();
  }
  const sourceHost=node('div');root.append(sourceHost,field('I explicitly review the complete frozen case evidence for implementation follow-up.',consent),compute,msg,result,save);
  host.append(root);
  sourcePanel=mountPreservedSourceEvidence(sourceHost,{inputs,entries,download,isCurrent:alive,onChange:next=>{
    sourceEvidence=next;revision++;portfolioPanel?.clear();portfolioPanel=null;review=null;handoff=null;consent.checked=false;result.replaceChildren();
    msg.textContent='Source evidence changed; recompute the full implementation review.';refresh();
  }});refresh();
  return {clear(){portfolioPanel?.clear();portfolioPanel=null;sourcePanel?.clear();sourcePanel=null;sourceEvidence=[];disposed=true;revision++;review=null;handoff=null;root.replaceChildren();}};
}
