/* Guided local implementation attempt, labor and nonlabor ledger editor. */
import * as study from './implementation_delivery_study.js';
import * as execution from './implementation_delivery_execution.js';
import {node,button,field,select,input,check,status,box,digestField,utcLabel,clone,opaqueError,table,downloadJson,showNumber,rateLabel}
  from './implementation_delivery_ui_common.js';
import {parseUtcMinute} from './implementation_delivery_ui_enrollment.js';
import {readJsonFile} from './implementation_delivery_operator.js';
import {mountAcceptanceCoordinator} from './implementation_delivery_ui_acceptance.js';
import {mountMeasurementInventoryExport} from './implementation_delivery_ui_measurement.js';

const NONSTARTED=['not_started','withdrawn','source_unavailable'];
const ATTEMPT_STATUS=['started','failed','timeout','review_pending','reviewed'];
const DISPOSITION={started:'in_progress',failed:'failed',timeout:'failed',review_pending:'review_pending',reviewed:'reviewed'};
const ARTIFACTS={reviewed_spec_sha256:'Reviewed exact specification',skill_sha256:'Exact skill/package version',
  client_setup_sha256:'Target-client setup record',invocation_sha256:'Actual target-client invocation record',
  output_sha256:'Exact output artifact',source_check_sha256:'Independent source check',
  review_evidence_sha256:'Independent acceptance review evidence'};
const FLAGS={task_success:'Task succeeded',consequential_wrong_action:'Consequential wrong action observed',
  exception_handling_adequate:'Exception handling adequate',authorization_requirements_reviewed:'Authorization requirements independently reviewed',
  rollback_reviewed:'Rollback reviewed',source_outcome_met:'Independent source outcome criterion met'};
const COST_CATEGORIES=['model','tool','platform','other_nonlabor'];
const COST_BASES=['billed','allocated','estimated','declared_zero'];
const COVERAGE={attempt_inventory_complete_declared:['attempt_inventory_sha256','Complete implementation attempt inventory'],
  labor_complete_declared:['labor_inventory_sha256','Complete human labor inventory'],
  nonlabor_complete_declared:['nonlabor_inventory_sha256','Complete nonlabor expense inventory']};
const KEYS=['delivery','coverage','labor','nonlabor','shared_nonlabor','shared_coverage'];
function nextId(rows,field,prefix){let n=1;while(rows.some(r=>r[field]===prefix+n))n++;return prefix+n;}
function cellKey(unit,arm){return study.armKey(unit,arm);}
function keyOf(row){return cellKey(row.unit_id,row.arm);}
function newCoverage(unit,arm){
  return {unit_id:unit,arm,window_closed_declared:false,attempt_inventory_complete_declared:false,attempt_inventory_sha256:null,
    labor_complete_declared:false,labor_inventory_sha256:null,nonlabor_complete_declared:false,nonlabor_inventory_sha256:null};
}
export function draftFromLedger(plan,review,ledger=null){
  const draft=execution.ledgerTemplate(plan,review);
  if(!ledger)return draft;
  const imported=clone(Object.fromEntries(KEYS.map(k=>[k,ledger[k]])));
  // A valid ledger may omit rows; the editor materializes explicit unknown
  // placeholders without converting them into reviewed results.
  for(const row of draft.delivery){
    const original=imported.delivery.find(r=>keyOf(r)===keyOf(row)&&r.truth_id===row.truth_id);
    if(!original)imported.delivery.push(row);
  }
  for(const row of draft.coverage){
    if(!imported.coverage.some(r=>keyOf(r)===keyOf(row)))imported.coverage.push(row);
  }
  return imported;
}
export function selectCandidate(row,candidate,confirmed=false){
  study.requireValue(row&&candidate&&candidate.truth_id===row.truth_id,'Candidate does not match selected opportunity.');
  study.ident(candidate.candidate_id,'candidate');study.pin(candidate.output_sha256);
  if(row.candidate_id===candidate.candidate_id&&row.candidate_output_sha256===candidate.output_sha256)return row;
  study.requireValue(!(row.attempts?.length)||confirmed===true,'Changing a candidate would discard its retained attempts; confirm explicitly.');
  return {...Object.fromEntries(['unit_id','arm','truth_id'].map(k=>[k,row[k]])),status:'not_started',
    candidate_id:candidate.candidate_id,candidate_output_sha256:candidate.output_sha256,attempts:[]};
}
export function makeAttempt(draft,row,unit,protocol){
  study.requireValue(row&&row.candidate_id&&row.candidate_output_sha256&&Array.isArray(row.attempts)&&row.attempts.length<20,
    'Select a matched candidate before adding at most twenty attempts.');
  const all=draft.delivery.flatMap(r=>r.attempts||[]);
  const a={attempt_id:nextId(all,'attempt_id','attempt_'),started_minute:null,finished_minute:null,status:'started',skill_sha256:null};
  row.attempts.push(a);row.status='in_progress';return a;
}
export function transitionAttempt(attempt,next,unit,protocol){
  study.requireValue(ATTEMPT_STATUS.includes(next),'Unknown attempt status.');
  if(next===attempt.status)return {...attempt};
  const a={attempt_id:attempt.attempt_id,started_minute:attempt.started_minute,
    finished_minute:next==='started'?null:attempt.finished_minute,status:next,skill_sha256:attempt.skill_sha256};
  if(next==='reviewed'){
    for(const k of Object.keys(ARTIFACTS))if(k!=='skill_sha256')a[k]=attempt[k]??'';
    a.reviewed_minute=attempt.reviewed_minute??null;a.reviewer_id=attempt.reviewer_id??'';
    a.acceptance_rubric_sha256=protocol.acceptance_rubric_sha256;a.source_state_sha256=unit.source_state_sha256;
    a.mode='shadow';
    for(const k of Object.keys(FLAGS))a[k]=attempt[k]??null;
  }
  return a;
}
export function cleanDeliveryDraft(draft){
  const result=clone(draft);
  // Candidate selection alone is a local draft choice, not a started attempt.
  for(const row of result.delivery){
    if(!row.attempts?.length){
      study.requireValue(NONSTARTED.includes(row.status),'An active implementation needs an attempt.');
      delete row.candidate_id;delete row.candidate_output_sha256;delete row.attempts;
    }
  }
  return result;
}
export function addLabor(draft,unit,arm){
  const r={interval_id:nextId(draft.labor,'interval_id','labor_'),unit_id:unit,arm,actor_id:'',truth_id:null,
    phase:'setup',start_minute:null,end_minute:null,evidence_sha256:''};
  draft.labor.push(r);return r;
}
export function addCost(draft,plan,unit,arm,shared=false){
  const rows=[...draft.nonlabor,...draft.shared_nonlabor];
  const r={receipt_id:nextId(rows,'receipt_id','expense_'),arm,category:'model',currency:plan.currency,
    minor_units:null,basis:'estimated',source_sha256:null};
  if(!shared)Object.assign(r,{unit_id:unit,truth_id:null,recorded_minute:null});
  (shared?draft.shared_nonlabor:draft.nonlabor).push(r);return r;
}
function dateInput(value,change){
  const n=input('','UTC date and time');n.type='datetime-local';n.step='60';
  n.value=value===null?'':utcLabel(value).replace(/Z$/,'');
  n.oninput=()=>{let v=null;try{if(n.value)v=parseUtcMinute(n.value);}catch(_){}change(v);};return n;
}
function basicField(label,value,change,max=96){
  const n=input(value??'',label,max);n.oninput=()=>change(n.value);return field(label,n);
}
function choiceField(label,values,value,change){
  const n=select(values,value);n.onchange=()=>change(n.value);return field(label,n);
}
function numberField(label,value,change){
  const n=input(value??'',label,15);n.inputMode='numeric';
  n.oninput=()=>change(/^\d+$/.test(n.value)&&Number.isSafeInteger(Number(n.value))?Number(n.value):null);
  return field(label,n);
}
function boolField(label,value,change){
  return choiceField(label,[['','Choose explicitly'],['yes','Yes'],['no','No']],
    value===true?'yes':value===false?'no':'',v=>change(v==='yes'?true:v==='no'?false:null));
}
function optionalTruth(unit){
  return [['','Shared within this arm'],...unit.truth.map(t=>[t.truth_id,t.truth_id+' / '+t.importance])];
}
function deriveRowStatus(row){
  row.status=row.attempts?.length?DISPOSITION[row.attempts[row.attempts.length-1].status]:'not_started';
}
function replaceRow(draft,row,next){
  const i=draft.delivery.indexOf(row);
  study.requireValue(i>=0,'Delivery draft changed.');draft.delivery[i]=next;return next;
}

export function mountStudyLedger(host,{plan,protocol,review,basis,draft,onFreeze,onChanged,download,existing=false}){
  let cellIndex=0,truthIndex=0,attemptIndex=0,busy=false,generation=0;
  const cells=plan.units.flatMap(u=>study.ARMS.map(arm=>({u,arm,key:cellKey(u.unit_id,arm)})));
  const selector=select(cells.map((r,i)=>[i,r.u.unit_id+' / '+r.arm]),0),opportunityHost=node('div'),
    coverageHost=node('div'),laborHost=node('div'),costHost=node('div'),overview=node('div'),message=status('Draft edits remain in browser memory until explicitly frozen.'),
    confirm=check(),replace=check(),freeze=button('Validate ledger and calculate implementation report'),
    saveDraft=button('Download current draft JSON'),discard=button('Reset draft to explicit unknowns'),
    discardConfirm=check();
  function controls(){
    freeze.disabled=busy||!confirm.checked||(existing&&!replace.checked);
    saveDraft.disabled=busy;discard.disabled=busy||!discardConfirm.checked;
  }
  function mark(){
    generation++;confirm.checked=false;replace.checked=false;message.textContent='Draft changed; freeze again to calculate a new report.';
    onChanged?.();renderOverview();controls();
  }
  function renderOverview(){
    const reviewed=draft.delivery.flatMap(r=>r.attempts||[]).filter(a=>a.status==='reviewed').length;
    overview.replaceChildren(node('p',draft.delivery.length+' opportunity-arm rows · '+reviewed+' reviewed attempts · '+draft.labor.length+
      ' labor intervals · '+(draft.nonlabor.length+draft.shared_nonlabor.length)+' nonlabor receipts.'));
  }
  function current(){return cells[cellIndex];}
  function drawOpportunity(){
    opportunityHost.replaceChildren();
    const {u,arm,key}=current(),observed=review.rows.find(r=>r.unit_id===u.unit_id&&r.arm===arm);
    const truth=select(u.truth.map((t,i)=>[i,t.truth_id+' / '+t.importance]),truthIndex);
    truth.onchange=()=>{truthIndex=Number(truth.value);attemptIndex=0;drawOpportunity();};
    const t=u.truth[truthIndex];
    let row=draft.delivery.find(r=>keyOf(r)===key&&r.truth_id===t.truth_id);
    if(!row){row={unit_id:u.unit_id,arm,truth_id:t.truth_id,status:'not_started'};draft.delivery.push(row);}
    const matched=observed.matched_candidates.filter(c=>c.truth_id===t.truth_id);
    const item=box('Implementation attempts for '+t.truth_id);
    item.append(field('Frozen reference opportunity',truth),node('p',t.description),
      node('p',matched.length?'Independently matched candidates: '+matched.length:
        'No independently matched candidate available. Do not invent a delivery attempt for this reference opportunity.'));
    if(!row.attempts?.length){
      item.append(choiceField('Current disposition',NONSTARTED.map(v=>[v,v.replaceAll('_',' ')]),row.status,
        v=>{row.status=v;mark();}));
    }
    const candidateChooser=select([['','Choose reviewed candidate'],...matched.map(c=>[c.candidate_id,c.candidate_id])],row.candidate_id||'');
    const changeConfirm=check(),choose=button('Select matched candidate'),add=button('Add implementation attempt');
    choose.disabled=!matched.length;
    choose.onclick=()=>{
      try{
        const candidate=matched.find(c=>c.candidate_id===candidateChooser.value);
        const next=selectCandidate(row,candidate,changeConfirm.checked);
        if(next!==row)replaceRow(draft,row,next);
        attemptIndex=0;mark();drawOpportunity();
      }catch(e){message.textContent=opaqueError(e);}
    };
    add.disabled=!row.candidate_id||!row.attempts||row.attempts.length>=20;
    add.onclick=()=>{
      try{makeAttempt(draft,row,u,protocol);attemptIndex=row.attempts.length-1;mark();drawOpportunity();}
      catch(e){message.textContent=opaqueError(e);}
    };
    item.append(field('Exact reviewed candidate',candidateChooser),
      field('I explicitly intend to replace the selected candidate and its local draft attempts, if any.',changeConfirm),choose,
      node('p',row.candidate_id?'Selected candidate: '+row.candidate_id+' / '+row.candidate_output_sha256:'No selected candidate.'),add);
    if(row.attempts?.length){
      attemptIndex=Math.min(attemptIndex,row.attempts.length-1);
      const a=row.attempts[attemptIndex],chooser=select(row.attempts.map((v,i)=>[i,v.attempt_id+' / '+v.status]),attemptIndex),
        removeConfirm=check(),remove=button('Remove selected local draft attempt');
      chooser.onchange=()=>{attemptIndex=Number(chooser.value);drawOpportunity();};
      remove.disabled=true;removeConfirm.onchange=()=>{remove.disabled=!removeConfirm.checked;};
      remove.onclick=()=>{
        if(!removeConfirm.checked)return;
        row.attempts.splice(attemptIndex,1);attemptIndex=Math.max(0,attemptIndex-1);deriveRowStatus(row);mark();drawOpportunity();
      };
      const entry=box('Attempt '+(attemptIndex+1)+' of '+row.attempts.length);
      entry.append(basicField('Opaque unique attempt ID',a.attempt_id,v=>{a.attempt_id=v;mark();}),
        choiceField('Attempt disposition',ATTEMPT_STATUS.map(v=>[v,v.replaceAll('_',' ')]),a.status,v=>{
          row.attempts[attemptIndex]=transitionAttempt(a,v,u,protocol);deriveRowStatus(row);mark();drawOpportunity();
        }),
        field('Started at UTC',dateInput(a.started_minute,v=>{a.started_minute=v;mark();})));
      if(a.status!=='started')entry.append(field('Finished at UTC',dateInput(a.finished_minute,v=>{a.finished_minute=v;mark();})));
      entry.append(digestField('Exact skill version (if available)',a.skill_sha256,v=>{a.skill_sha256=v||null;mark();}).host);
      if(a.status==='reviewed'){
        entry.append(node('p','Independent review uses the frozen source state and acceptance rubric. The artifact digests are references, not verified permissions or proof of deployment.'),
          basicField('Independent reviewer ID',a.reviewer_id,v=>{a.reviewer_id=v;mark();}),
          field('Reviewed at UTC',dateInput(a.reviewed_minute,v=>{a.reviewed_minute=v;mark();})));
        for(const [k,label] of Object.entries(ARTIFACTS))if(k!=='skill_sha256')
          entry.append(digestField(label,a[k],v=>{a[k]=v;mark();}).host);
        for(const [k,label] of Object.entries(FLAGS))entry.append(boolField(label,a[k],v=>{a[k]=v;mark();}));
        entry.append(node('p','Frozen source state: '+a.source_state_sha256),node('p','Frozen acceptance rubric: '+a.acceptance_rubric_sha256));
      }
      item.append(field('Retained attempt',chooser),entry,
        field('Remove only a mistaken draft entry, not a real failed/retried attempt.',removeConfirm),remove);
    }
    opportunityHost.append(item);
  }
  function drawCoverage(){
    coverageHost.replaceChildren();const {u,arm,key}=current();
    let row=draft.coverage.find(r=>keyOf(r)===key);
    if(!row){row=newCoverage(u.unit_id,arm);draft.coverage.push(row);}
    const item=box('Observation window and inventory coverage'),closed=check(row.window_closed_declared);
    closed.onchange=()=>{
      row.window_closed_declared=closed.checked;
      if(!closed.checked)for(const [flag,[pinKey]] of Object.entries(COVERAGE)){row[flag]=false;row[pinKey]=null;}
      mark();drawCoverage();
    };
    item.append(node('p','Do not declare completeness until the planned observation window is closed and all attempts, failures, retries and labor/cost records have been reconciled.'),
      field('Observation window closed',closed));
    for(const [flag,[pinKey,label]] of Object.entries(COVERAGE)){
      const c=check(row[flag]);
      c.disabled=!row.window_closed_declared;
      c.onchange=()=>{row[flag]=c.checked;if(!c.checked)row[pinKey]=null;mark();drawCoverage();};
      item.append(field(label+' declared',c));
      if(row[flag])item.append(digestField(label+' evidence',row[pinKey],v=>{row[pinKey]=v||null;mark();}).host);
    }
    coverageHost.append(item);
  }
  function drawLabor(){
    laborHost.replaceChildren();const {u,arm,key}=current(),item=box('Human labor intervals'),rows=draft.labor.filter(r=>keyOf(r)===key);
    item.append(node('p','Record each person’s time once, including setup, discovery, evidence preparation, review, client setup, rework and maintenance. Different people may work simultaneously; the same person’s intervals must not overlap across any study unit or arm.'));
    for(const r of rows){
      const entry=box(r.interval_id||'Labor interval'),remove=button('Remove mistaken draft interval');
      entry.append(basicField('Unique interval ID',r.interval_id,v=>{r.interval_id=v;mark();}),
        basicField('Opaque actor ID',r.actor_id,v=>{r.actor_id=v;mark();}),
        choiceField('Opportunity allocation',optionalTruth(u),r.truth_id||'',v=>{r.truth_id=v||null;mark();}),
        choiceField('Work phase',study.PHASES.map(p=>[p,p.replaceAll('_',' ')]),r.phase,v=>{r.phase=v;mark();}),
        field('Start UTC',dateInput(r.start_minute,v=>{r.start_minute=v;mark();})),
        field('End UTC',dateInput(r.end_minute,v=>{r.end_minute=v;mark();})),
        digestField('Retained time evidence',r.evidence_sha256,v=>{r.evidence_sha256=v;mark();}).host);
      remove.onclick=()=>{draft.labor.splice(draft.labor.indexOf(r),1);mark();drawLabor();};entry.append(remove);item.append(entry);
    }
    const add=button('Add labor interval');
    add.disabled=draft.labor.length>=10000;
    add.onclick=()=>{addLabor(draft,u.unit_id,arm);mark();drawLabor();};item.append(add);laborHost.append(item);
  }
  function drawCosts(){
    costHost.replaceChildren();const {u,arm,key}=current();
    function receiptEditor(r,shared){
      const entry=box(r.receipt_id||'Nonlabor receipt'),remove=button('Remove mistaken draft receipt');
      entry.append(basicField('Unique receipt ID',r.receipt_id,v=>{r.receipt_id=v;mark();}),
        choiceField('Category',COST_CATEGORIES.map(c=>[c,c.replaceAll('_',' ')]),r.category,v=>{r.category=v;mark();}),
        choiceField('Cost basis',COST_BASES.map(c=>[c,c.replaceAll('_',' ')]),r.basis,v=>{
          r.basis=v;if(v==='declared_zero')r.minor_units=0;mark();drawCosts();
        }));
      if(!shared)entry.append(choiceField('Opportunity allocation',optionalTruth(u),r.truth_id||'',v=>{r.truth_id=v||null;mark();}),
        field('Recorded at UTC',dateInput(r.recorded_minute,v=>{r.recorded_minute=v;mark();})));
      if(r.basis!=='declared_zero')entry.append(numberField('Amount in '+plan.currency+' minor units',r.minor_units,v=>{r.minor_units=v;mark();}));
      else entry.append(node('p','Explicitly declared zero amount.'));
      entry.append(digestField('Cost source (required for billed/allocated)',r.source_sha256,v=>{r.source_sha256=v||null;mark();}).host);
      remove.onclick=()=>{
        const rows=shared?draft.shared_nonlabor:draft.nonlabor;rows.splice(rows.indexOf(r),1);mark();drawCosts();
      };entry.append(remove);return entry;
    }
    const variable=box('Unit-specific nonlabor expenses'),shared=box('Once-per-arm shared expenses');
    variable.append(node('p','Use actual declared provider/tool/platform amounts from retained usage reports or cost receipts. Do not also count the same expense in shared costs.'));
    for(const r of draft.nonlabor.filter(r=>keyOf(r)===key))variable.append(receiptEditor(r,false));
    const add=button('Add unit-specific nonlabor receipt');add.disabled=draft.nonlabor.length>=10000;
    add.onclick=()=>{addCost(draft,plan,u.unit_id,arm);mark();drawCosts();};variable.append(add);
    shared.append(node('p','The same shared arm inventory is displayed from every unit. Enter each shared setup/platform receipt once, not once per unit.'));
    for(const r of draft.shared_nonlabor.filter(r=>r.arm===arm))shared.append(receiptEditor(r,true));
    const addShared=button('Add shared arm receipt');addShared.disabled=draft.shared_nonlabor.length>=200;
    addShared.onclick=()=>{addCost(draft,plan,u.unit_id,arm,true);mark();drawCosts();};
    const cov=draft.shared_coverage[arm],complete=check(cov.complete_declared);
    complete.onchange=()=>{cov.complete_declared=complete.checked;if(!complete.checked)cov.inventory_sha256=null;mark();drawCosts();};
    shared.append(addShared,field('Shared arm expense inventory complete',complete));
    if(cov.complete_declared)shared.append(digestField('Shared inventory evidence',cov.inventory_sha256,v=>{cov.inventory_sha256=v||null;mark();}).host);
    costHost.append(variable,shared);
  }
  function draw(){
    drawOpportunity();drawCoverage();drawLabor();drawCosts();renderOverview();controls();
  }
  selector.onchange=()=>{cellIndex=Number(selector.value);truthIndex=attemptIndex=0;draw();};
  confirm.onchange=replace.onchange=discardConfirm.onchange=controls;
  discard.onclick=()=>{
    if(discard.disabled)return;
    const clean=execution.ledgerTemplate(plan,review);
    for(const k of KEYS)draft[k]=clean[k];
    discardConfirm.checked=false;mark();draw();
  };
  freeze.onclick=async()=>{
    if(freeze.disabled)return;
    const ticket=++generation,allowed=replace.checked;
    busy=true;controls();
    try{
      const spec=cleanDeliveryDraft(draft);
      if(ticket!==generation)return;
      await onFreeze(spec,allowed);
      if(ticket===generation)message.textContent='Ledger frozen and report recomputed from original study artifacts.';
    }catch(e){if(ticket===generation)message.textContent=opaqueError(e);}
    finally{busy=false;controls();}
  };
  saveDraft.onclick=()=>{
    try{downloadJson(download,'owg-implementation-study-ledger-draft.json',cleanDeliveryDraft(draft));}
    catch(e){message.textContent=opaqueError(e);}
  };
  host.append(overview,field('Study unit and arm',selector),opportunityHost,coverageHost,laborHost,costHost,
    field('I have retained all reported attempts, labor, shared costs and independent review evidence; unknowns remain unknown.',confirm),
    ...(existing?[field('Replace the previous frozen ledger with this reviewed draft.',replace)]:[]),freeze,saveDraft,
    field('Discard the local draft and reset to unknown values.',discardConfirm),discard,message);
  draw();
  if(basis){
    const measurementHost=node('div');host.append(measurementHost);
    mountMeasurementInventoryExport(measurementHost,{basis,reviewPin:review.review_sha256,protocol,
      getDraft:()=>cleanDeliveryDraft(draft),applyDraft:next=>{
        for(const k of KEYS)draft[k]=next[k];
        mark();draw();
      },download});
    const acceptanceHost=node('div');host.append(acceptanceHost);
    mountAcceptanceCoordinator(acceptanceHost,{basis,reviewPin:review.review_sha256,protocol,
      getDraft:()=>cleanDeliveryDraft(draft),applyDraft:next=>{
        for(const k of KEYS)draft[k]=next[k];
        mark();draw();
      },download});
  }
}
export function renderDeliveryReport(host,report){
  host.replaceChildren();
  if(!report)return;
  host.append(node('h4','Finite enrolled-cohort comparison'),node('p','Declared decision: '+report.decision.replaceAll('_',' ')),
    node('p','No client invocation, business outcome, causal savings or deployment authorization is independently established by this report.'),
    table(['Metric','Native AI','OWG-augmented AI'],[
      ['Usable skill rate',rateLabel(report.arms.native.usable_skill),rateLabel(report.arms.owg.usable_skill)],
      ['Critical usable skill rate',rateLabel(report.arms.native.critical_usable_skill),rateLabel(report.arms.owg.critical_usable_skill)],
      ['Source outcome rate',rateLabel(report.arms.native.source_outcome),rateLabel(report.arms.owg.source_outcome)],
      ['Any consequential wrong action',rateLabel(report.arms.native.wrong_action),rateLabel(report.arms.owg.wrong_action)],
      ['Complete human labor',showNumber(report.arms.native.human_minutes,' min'),showNumber(report.arms.owg.human_minutes,' min')],
      ['Known labor subtotal',showNumber(report.arms.native.known_human_minutes,' min'),showNumber(report.arms.owg.known_human_minutes,' min')],
      ['Complete nonlabor expense',showNumber(report.arms.native.nonlabor_minor,' '+report.currency+' minor units'),showNumber(report.arms.owg.nonlabor_minor,' '+report.currency+' minor units')],
      ['Cost per usable skill',report.arms.native.cost_per_usable_skill_minor?report.arms.native.cost_per_usable_skill_minor.numerator+'/'+report.arms.native.cost_per_usable_skill_minor.denominator:'Unknown',
        report.arms.owg.cost_per_usable_skill_minor?report.arms.owg.cost_per_usable_skill_minor.numerator+'/'+report.arms.owg.cost_per_usable_skill_minor.denominator:'Unknown'],
      ['Exact first usable review time observations',report.arms.native.exact_first_usable_time_count,report.arms.owg.exact_first_usable_time_count],
      ['Retained attempts',report.arms.native.attempt_count,report.arms.owg.attempt_count]
    ]),table(['Prospective criterion','Status'],Object.entries(report.gates).map(([k,v])=>[k.replaceAll('_',' '),v.replaceAll('_',' ')])));
  const detail=box('Exact unit and arm results');
  detail.append(table(['Unit','Arm','Usable skill','Wrong actions','Human minutes','First usable review'],
    report.cells.map(r=>[r.unit_id,r.arm,rateLabel(r.usable_skill),rateLabel(r.wrong_action),showNumber(r.human_minutes),
      r.first_usable_time_exact_declared?showNumber(r.earliest_usable_review_elapsed_minutes,' min'):
        r.no_usable_skill_by_window_end_declared?'No usable skill by closed window':'Unresolved'])));
  host.append(detail);
  const selected=select(report.opportunities.map((r,i)=>[i,r.unit_id+' / '+r.arm+' / '+r.truth_id]),0),evidence=node('div');
  function renderEvidence(){
    const row=report.opportunities[Number(selected.value)];
    evidence.replaceChildren();
    if(!row)return;
    evidence.append(node('p','Discovery: '+row.discovery_status+' · '+row.attempt_count+' attempts · '+row.reviewed_attempt_count+' reviewed.'),
      node('p','Latest attempt qualified: '+showNumber(row.latest_attempt_qualified)));
    for(const r of row.reviewed_artifacts)evidence.append(node('h5',r.attempt_id),
      table(['Retained artifact reference','SHA-256'],[['Skill',r.skill_sha256],['Client invocation',r.invocation_sha256],
        ['Source check',r.source_check_sha256],['Review evidence',r.review_evidence_sha256]]));
  }
  selected.onchange=renderEvidence;host.append(field('Opportunity and retained artifacts',selected),evidence);renderEvidence();
}
