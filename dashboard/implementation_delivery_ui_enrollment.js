/* Prospective enrollment and measurement protocol forms for the coordinator. */
import * as study from './implementation_delivery_study.js';
import * as delivery from './implementation_delivery_execution.js';
import {node,button,field,select,input,area,check,status,box,digestField,integerText,utcLabel,clone,opaqueError}
  from './implementation_delivery_ui_common.js';

const UNIT_IDS={unit_id:'Opaque paired unit ID',team_id:'Opaque consenting team ID',workflow_family:'Workflow family ID',
  model_id:'Exact model/version ID'};
const UNIT_PINS={source_state_sha256:'Frozen source-state artifact',documentation_sha256:'Company documentation',
  connector_scope_sha256:'Authorized connector scope',task_sha256:'Exact task instructions',
  model_settings_sha256:'Model settings',review_rubric_sha256:'Independent discovery rubric',consent_record_sha256:'Consent/enrollment record',
  owg_evidence_artifact_sha256:'Exact OWG evidence export or context package (treatment arm only)'};
const THRESHOLD_LABELS={minimum_owg_recall_bps:'Minimum OWG opportunity recall (basis points)',
 maximum_recall_loss_bps:'Maximum OWG recall loss vs native (basis points)',
 minimum_owg_usable_skill_bps:'Minimum OWG usable skill rate (basis points)',
 maximum_usable_skill_loss_bps:'Maximum OWG usable skill rate loss (basis points)',
 maximum_wrong_action_increase_bps:'Maximum OWG consequential wrong-action increase (basis points)',
 minimum_human_minute_saving_bps:'Minimum relative human-minute saving (basis points)',
 maximum_owg_nonlabor_per_usable_skill_minor:'Maximum OWG nonlabor cost per usable skill (minor currency units)',
 minimum_team_count:'Minimum consenting teams',minimum_workflow_family_count:'Minimum workflow families'};
function newTruth(id){return {truth_id:id,importance:'standard',evidence_sha256:'',description:''};}
function newUnit(id){
  return {unit_id:id,team_id:'',workflow_family:'',model_id:'',...Object.fromEntries(Object.keys(UNIT_PINS).map(k=>[k,''])),
    operators:{native:'',owg:''},truth:[newTruth('opportunity_1')]};
}
function uniqueId(rows,field,prefix){
  let n=1;while(rows.some(r=>r[field]===prefix+n))n++;return prefix+n;
}
export function newStudyDraft(){
  return {study_id:'',currency:'SEK',protocol_sha256:'',enrollment_sha256:'',units:[newUnit('unit_1')]};
}
export function studyDraftFromPlan(plan){
  return clone(Object.fromEntries(['study_id','currency','protocol_sha256','enrollment_sha256','units'].map(k=>[k,plan[k]])));
}
export function protocolDraftFromFrozen(protocol){
  return clone(Object.fromEntries(['acceptance_rubric_sha256','labor_policy_sha256','cost_policy_sha256','windows','thresholds'].map(k=>[k,protocol[k]])));
}
export function addStudyUnit(draft){
  study.requireValue(draft.units.length<100,'Study supports at most 100 paired units.');
  draft.units.push(newUnit(uniqueId(draft.units,'unit_id','unit_')));
  return draft.units.length-1;
}
export function addReferenceOpportunity(unit){
  study.requireValue(unit.truth.length<100,'Each unit supports at most 100 reference opportunities.');
  unit.truth.push(newTruth(uniqueId(unit.truth,'truth_id','opportunity_')));
  return unit.truth.length-1;
}
export function removeStudyUnit(draft,index){
  study.integer(index,0,draft.units.length-1,'unit index');
  study.requireValue(draft.units.length>1,'Keep at least one paired unit.');
  draft.units.splice(index,1);return Math.max(0,Math.min(index,draft.units.length-1));
}
export function removeReferenceOpportunity(unit,index){
  study.integer(index,0,unit.truth.length-1,'reference index');
  study.requireValue(unit.truth.length>1,'Keep at least one reference opportunity per unit.');
  unit.truth.splice(index,1);return Math.max(0,Math.min(index,unit.truth.length-1));
}
export function mountStudyEnrollment(host,{draft,onFreeze,existing=false}){
  let active=0,truthActive=0,busy=false,generation=0;
  const message=status('Create the reference opportunity roster before exposing either arm to AI output.'),
    head=box('Study identity and private enrollment'),unitChooser=select([]),unitEditor=node('div'),
    add=button('Add paired study unit'),remove=button('Remove selected unit'),freeze=button('Freeze prospective study plan'),
    confirm=check(),replace=check();
  function mark(){
    generation++;confirm.checked=false;replace.checked=false;
    message.textContent='Draft changed. Review the exact enrollment and scope before freezing.';
    controls();
  }
  function controls(){
    freeze.disabled=busy||!confirm.checked||(existing&&!replace.checked);
    add.disabled=busy||draft.units.length>=100;remove.disabled=busy||draft.units.length<=1;
  }
  const id=input(draft.study_id,'Opaque study ID'),currency=input(draft.currency,'Currency code',3);
  id.oninput=()=>{draft.study_id=id.value;mark();};currency.oninput=()=>{draft.currency=currency.value.toUpperCase();mark();};
  head.append(field('Study ID',id),field('Single accounting currency',currency),
    digestField('Written study protocol',draft.protocol_sha256,v=>{draft.protocol_sha256=v;mark();}).host,
    digestField('Independent prospective enrollment record',draft.enrollment_sha256,v=>{draft.enrollment_sha256=v;mark();}).host);
  function refreshChooser(){
    unitChooser.replaceChildren();
    draft.units.forEach((u,i)=>{const o=node('option',(u.unit_id||'Unnamed unit')+' / '+(u.workflow_family||'Unspecified family'));o.value=String(i);unitChooser.append(o);});
    unitChooser.value=String(active);controls();
  }
  function renderUnit(){
    unitEditor.replaceChildren();const u=draft.units[active];
    const fields=box('Common scope and frozen OWG treatment');
    fields.append(node('p','Hash the actual authorized OWG evidence export intended for the augmented arm. The native arm will not receive its digest or contents.'));
    for(const [k,label] of Object.entries(UNIT_IDS)){
      const n=input(u[k],label);
      n.oninput=()=>{u[k]=n.value;mark();refreshChooser();};fields.append(field(label,n));
    }
    for(const [k,label] of Object.entries(UNIT_PINS)){
      fields.append(digestField(label,u[k],v=>{u[k]=v;mark();}).host);
    }
    const operators=box('Separate assigned operators');
    for(const arm of study.ARMS){
      const n=input(u.operators[arm],'Opaque operator ID');
      n.oninput=()=>{u.operators[arm]=n.value;mark();};operators.append(field(arm==='native'?'Native AI operator':'OWG-augmented AI operator',n));
    }
    const truth=box('Private independent reference opportunities'),truthChooser=select([]),truthEditor=node('div'),
      addTruth=button('Add reference opportunity'),removeTruth=button('Remove reference opportunity');
    truth.append(node('p','Keep reference truth separate from authoring inputs. Define all independently known in-scope opportunities, including critical exceptions and less common workflows. The software cannot establish exhaustiveness.'));
    function redrawTruth(){
      truthChooser.replaceChildren();
      u.truth.forEach((t,i)=>{const o=node('option',(t.truth_id||'Unnamed opportunity')+' / '+t.importance);o.value=String(i);truthChooser.append(o);});
      truthChooser.value=String(truthActive);
      addTruth.disabled=u.truth.length>=100;removeTruth.disabled=u.truth.length<=1;
    }
    function renderTruth(){
      truthEditor.replaceChildren();const t=u.truth[truthActive];
      const id=input(t.truth_id,'Reference opportunity ID'),importance=select([['standard','Standard'],['critical','Critical']],t.importance),
        description=area(t.description,'Independent business opportunity definition');
      id.oninput=()=>{t.truth_id=id.value;mark();redrawTruth();};
      importance.onchange=()=>{t.importance=importance.value;mark();redrawTruth();};
      description.oninput=()=>{t.description=description.value;mark();};
      truthEditor.append(field('Reference opportunity ID',id),field('Importance',importance),field('Reference description',description),
        digestField('Reference evidence',t.evidence_sha256,v=>{t.evidence_sha256=v;mark();}).host);
      redrawTruth();
    }
    truthChooser.onchange=()=>{truthActive=Number(truthChooser.value);renderTruth();};
    addTruth.onclick=()=>{truthActive=addReferenceOpportunity(u);mark();renderTruth();};
    removeTruth.onclick=()=>{truthActive=removeReferenceOpportunity(u,truthActive);mark();renderTruth();};
    truth.append(field('Reference opportunity',truthChooser),addTruth,removeTruth,truthEditor);renderTruth();
    unitEditor.append(fields,operators,truth);
  }
  unitChooser.onchange=()=>{active=Number(unitChooser.value);truthActive=0;renderUnit();};
  add.onclick=()=>{active=addStudyUnit(draft);truthActive=0;mark();refreshChooser();renderUnit();};
  remove.onclick=()=>{active=removeStudyUnit(draft,active);truthActive=0;mark();refreshChooser();renderUnit();};
  confirm.onchange=replace.onchange=controls;
  freeze.onclick=async()=>{
    if(freeze.disabled)return;
    const ticket=++generation,spec=clone(draft),allowed=replace.checked;
    busy=true;controls();
    try{
      const plan=await study.freezeStudy(spec,true);
      if(ticket!==generation)return;
      await onFreeze(plan,plan.plan_sha256,allowed);
      if(ticket===generation)message.textContent='Frozen study plan: '+plan.plan_sha256;
    }catch(e){if(ticket===generation)message.textContent=opaqueError(e);}
    finally{busy=false;controls();}
  };
  host.append(head,field('Paired study unit',unitChooser),add,remove,unitEditor,
    field('I enrolled this exact cohort, selected independent reference opportunities and froze the common scope before reviewing outcomes.',confirm),
    ...(existing?[field('Replace the existing private study and invalidate all downstream artifacts.',replace)]:[]),freeze,message);
  refreshChooser();renderUnit();controls();
}
function datetimeField(minute){
  const n=input('','UTC date and time');
  n.type='datetime-local';n.step='60';
  n.value=utcLabel(minute).replace(/Z$/,'');return n;
}
export function parseUtcMinute(value){
  study.requireValue(typeof value==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value),'Enter a complete UTC date and minute.');
  const ms=Date.parse(value+'Z');
  study.requireValue(Number.isFinite(ms)&&ms>=0&&ms%60000===0&&new Date(ms).toISOString().slice(0,16)===value,'Invalid UTC date.');
  return ms/60000;
}
export function mountStudyProtocol(host,{plan,planPin,draft,onFreeze,existing=false}){
  let active=0,busy=false,generation=0;
  const message=status('Freeze equal observation windows and acceptance thresholds before collecting results.'),
    fields=box('Independent measurement policies'),thresholds=box('Prospective acceptance thresholds'),
    chooser=select(plan.units.map((u,i)=>[i,u.unit_id]),0),windows=node('div'),
    freeze=button('Freeze measurement protocol'),confirm=check(),replace=check();
  function controls(){freeze.disabled=busy||!confirm.checked||(existing&&!replace.checked);}
  function mark(){generation++;confirm.checked=false;replace.checked=false;controls();message.textContent='Protocol draft changed; confirm the updated scope.';}
  for(const [k,label] of [['acceptance_rubric_sha256','Independent skill/source acceptance rubric'],
    ['labor_policy_sha256','Labor measurement and allocation policy'],['cost_policy_sha256','Nonlabor cost accounting policy']]){
    fields.append(digestField(label,draft[k],v=>{draft[k]=v;mark();}).host);
  }
  thresholds.append(node('p','100 basis points = 1 percentage point. Enter your own prospective acceptance thresholds; the initial values are editable examples, not recommendations.'));
  const inputs=new Map();
  for(const [k,label] of Object.entries(THRESHOLD_LABELS)){
    const n=input(draft.thresholds[k],label,12);n.inputMode='numeric';inputs.set(k,n);
    n.oninput=()=>{
      draft.thresholds[k]=/^\d+$/.test(n.value)&&Number.isSafeInteger(Number(n.value))?Number(n.value):null;
      mark();
    };thresholds.append(field(label,n));
  }
  function drawWindows(){
    windows.replaceChildren();const u=plan.units[active];
    for(const arm of study.ARMS){
      const r=draft.windows.find(x=>x.unit_id===u.unit_id&&x.arm===arm);
      const item=box(u.unit_id+' / '+arm);
      const start=datetimeField(r.start_minute),end=datetimeField(r.end_minute);
      function update(){
        try{r.start_minute=parseUtcMinute(start.value);}catch(_){r.start_minute=null;}
        try{r.end_minute=parseUtcMinute(end.value);}catch(_){r.end_minute=null;}
        mark();
      }
      start.oninput=end.oninput=update;
      item.append(field('Window start (UTC)',start),field('Window end (UTC)',end));
      windows.append(item);
    }
  }
  chooser.onchange=()=>{active=Number(chooser.value);drawWindows();};
  confirm.onchange=replace.onchange=controls;
  freeze.onclick=async()=>{
    if(freeze.disabled)return;
    const ticket=++generation,spec=clone(draft),allowed=replace.checked;
    busy=true;controls();
    try{
      const protocol=await delivery.freezeProtocol(plan,planPin,spec,true);
      if(ticket!==generation)return;
      await onFreeze(protocol,protocol.protocol_sha256,allowed);
      if(ticket===generation)message.textContent='Frozen protocol: '+protocol.protocol_sha256;
    }catch(e){if(ticket===generation)message.textContent=opaqueError(e);}
    finally{busy=false;controls();}
  };
  host.append(fields,thresholds,field('Paired unit',chooser),windows,
    field('I reviewed the equal observation duration and all thresholds before evaluating outcomes.',confirm),
    ...(existing?[field('Replace the protocol and invalidate all downstream artifacts.',replace)]:[]),freeze,message);
  drawWindows();controls();
}
