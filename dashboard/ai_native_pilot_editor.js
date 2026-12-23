/* Guided, transactional local editing of pilot declarations. */
const ARMS=['human_baseline','ai_pilot'];
const COSTS=['model','tool','human_review','other_runtime'];
const STATUSES=['not_reported','not_started','failed','timeout','withdrawn','pending_review','reviewed'];
const BASES=['unknown','billed','allocated','estimated','declared_zero'];
const HEX=/^[a-f0-9]{64}$/, ID=/^[A-Za-z0-9_-]{1,80}$/;
const LABELS={human_baseline:'Human baseline',ai_pilot:'AI pilot',model:'Model requests',
  tool:'Tools and external services',human_review:'Human labor and review',other_runtime:'Other runtime costs',fixed:'Fixed setup and shared costs'};
function requireValue(ok,message){if(!ok)throw Error(message);}
function exact(x,fields){return x&&typeof x==='object'&&!Array.isArray(x)&&
  JSON.stringify(Object.keys(x).sort())===JSON.stringify(fields.slice().sort());}
function integer(s,max){
  requireValue(typeof s==='string'&&/^\d+$/.test(s),'Enter a whole nonnegative number.');
  const n=Number(s);requireValue(Number.isSafeInteger(n)&&n<=max,'Number exceeds supported bound.');return n;
}
function validFrozen(f){
  requireValue(f?.format==='openworkgraph.ai-native-pilot-criteria.v1'&&HEX.test(f.criteria_sha256)&&
    Array.isArray(f.case_ids)&&f.case_ids.length>0&&f.case_ids.length<=25&&
    f.case_ids.every(id=>typeof id==='string'&&/^case_[A-Za-z0-9_-]{1,64}$/.test(id))&&
    new Set(f.case_ids).size===f.case_ids.length&&/^[A-Z]{3}$/.test(f.criteria?.currency)&&
    HEX.test(f.criteria?.review_policy_sha256),'Select exact frozen pilot criteria.');
}
function key(cid,arm){return cid+':'+arm;}
function blankCost(){return {basis:'unknown',amount:'',source:''};}
function readCost(v,currency,fixed){
  if(v===null||v===undefined)return blankCost();
  requireValue(exact(v,fixed?['currency','minor_units','basis','source_sha256']:['minor_units','basis','source_sha256']),
    'Unrecognized cost declaration.');
  if(fixed)requireValue(v.currency===currency,'Fixed cost currency differs.');
  requireValue(Number.isSafeInteger(v.minor_units)&&v.minor_units>=0&&v.minor_units<=10**12&&
    BASES.slice(1).includes(v.basis)&&(v.source_sha256===null||HEX.test(v.source_sha256))&&
    (v.basis!=='declared_zero'||v.minor_units===0)&&
    (!['billed','allocated'].includes(v.basis)||HEX.test(v.source_sha256)),'Invalid cost declaration.');
  return {basis:v.basis,amount:String(v.minor_units),source:v.source_sha256||''};
}
function writeCost(f,currency,fixed,label){
  requireValue(exact(f,['basis','amount','source'])&&BASES.includes(f.basis),'Invalid '+label+'.');
  if(f.basis==='unknown')return null;
  let amount;
  try{amount=f.basis==='declared_zero'?0:integer(f.amount,10**12);}
  catch(e){throw Error(label+': '+e.message);}
  const source=f.source.trim()||null;
  requireValue(source===null||HEX.test(source),label+': invalid source digest.');
  requireValue(!['billed','allocated'].includes(f.basis)||source!==null,label+': billed/allocated cost requires a source SHA-256.');
  const v={minor_units:amount,basis:f.basis,source_sha256:source};
  return fixed?{currency,...v}:v;
}
function blankReview(){return {status:'not_reported',output:'',reviewer:'',success:'',wrong:'',minutes:''};}
function readReview(row,policy){
  if(!row)return blankReview();
  requireValue(STATUSES.slice(1).includes(row.status),'Invalid review disposition.');
  if(row.status!=='reviewed'){
    requireValue(exact(row,['case_id','arm','status']),'Unexpected fields on unreviewed case.');
    return {...blankReview(),status:row.status};
  }
  requireValue(exact(row,['case_id','arm','status','output_sha256','review_policy_sha256','reviewer_id',
    'task_success','consequential_wrong_action','human_minutes'])&&HEX.test(row.output_sha256)&&
    row.review_policy_sha256===policy&&ID.test(row.reviewer_id)&&typeof row.task_success==='boolean'&&
    typeof row.consequential_wrong_action==='boolean'&&(row.human_minutes===null||
    Number.isSafeInteger(row.human_minutes)&&row.human_minutes>=0&&row.human_minutes<=10**9),
    'Invalid reviewed case or rubric digest.');
  return {status:'reviewed',output:row.output_sha256,reviewer:row.reviewer_id,success:row.task_success?'yes':'no',
    wrong:row.consequential_wrong_action?'yes':'no',minutes:row.human_minutes===null?'':String(row.human_minutes)};
}
function writeReview(f,cid,arm,policy){
  requireValue(exact(f,['status','output','reviewer','success','wrong','minutes'])&&STATUSES.includes(f.status),'Invalid review disposition.');
  if(f.status==='not_reported')return null;
  const row={case_id:cid,arm,status:f.status};
  if(f.status!=='reviewed')return row;
  const label=cid+' / '+LABELS[arm];
  requireValue(HEX.test(f.output.trim())&&ID.test(f.reviewer.trim()),label+': exact output and reviewer required.');
  requireValue(['yes','no'].includes(f.success)&&['yes','no'].includes(f.wrong),label+': explicitly grade success and consequential wrong action.');
  return {...row,output_sha256:f.output.trim(),review_policy_sha256:policy,reviewer_id:f.reviewer.trim(),
    task_success:f.success==='yes',consequential_wrong_action:f.wrong==='yes',
    human_minutes:f.minutes.trim()===''?null:integer(f.minutes.trim(),10**9)};
}
function index(rows,f,label){
  requireValue(Array.isArray(rows)&&rows.length<=f.case_ids.length*2,'Invalid '+label+' inventory.');
  const m=new Map(),ids=new Set(f.case_ids);
  for(const row of rows){
    requireValue(row&&ids.has(row.case_id)&&ARMS.includes(row.arm)&&!m.has(key(row.case_id,row.arm)),
      'Unknown or duplicate '+label+' row.');
    m.set(key(row.case_id,row.arm),row);
  }
  return m;
}
export function loadDeclarationDraft(f,input){
  validFrozen(f);
  input=input??{reviews:[],costs:[],fixed:{human_baseline:null,ai_pilot:null}};
  requireValue(exact(input,['reviews','costs','fixed'])&&exact(input.fixed,ARMS),'Invalid pilot declaration.');
  const ri=index(input.reviews,f,'review'),ci=index(input.costs,f,'cost'),currency=f.criteria.currency,rows=[];
  for(const cid of f.case_ids)for(const arm of ARMS){
    const row=ci.get(key(cid,arm));
    if(row)requireValue(exact(row,['case_id','arm','currency','components'])&&row.currency===currency&&exact(row.components,COSTS),
      'Invalid existing case costs.');
    rows.push({case_id:cid,arm,review:readReview(ri.get(key(cid,arm)),f.criteria.review_policy_sha256),
      costs:Object.fromEntries(COSTS.map(c=>[c,readCost(row?.components[c],currency,false)]))});
  }
  return {criteria_sha256:f.criteria_sha256,rows,fixed:Object.fromEntries(ARMS.map(a=>[a,readCost(input.fixed[a],currency,true)]))};
}
export function serializeDeclarationDraft(f,draft){
  validFrozen(f);
  requireValue(exact(draft,['criteria_sha256','rows','fixed'])&&draft.criteria_sha256===f.criteria_sha256&&exact(draft.fixed,ARMS),
    'Draft criteria changed.');
  const m=index(draft.rows,f,'draft'),reviews=[],costs=[],currency=f.criteria.currency;
  requireValue(m.size===f.case_ids.length*2,'Draft lost a planned case.');
  for(const cid of f.case_ids)for(const arm of ARMS){
    const row=m.get(key(cid,arm));
    requireValue(exact(row,['case_id','arm','review','costs'])&&exact(row.costs,COSTS),'Invalid draft case row.');
    const r=writeReview(row.review,cid,arm,f.criteria.review_policy_sha256);if(r)reviews.push(r);
    const components=Object.fromEntries(COSTS.map(c=>[c,writeCost(row.costs[c],currency,false,cid+' / '+LABELS[arm]+' / '+LABELS[c])]));
    if(Object.values(components).some(c=>c!==null))costs.push({case_id:cid,arm,currency,components});
  }
  return {reviews,costs,fixed:Object.fromEntries(ARMS.map(a=>[a,writeCost(draft.fixed[a],currency,true,LABELS[a]+' / fixed costs')]))};
}
export function draftProgress(draft){
  const out=Object.fromEntries(ARMS.map(a=>[a,{planned:0,reviewed:0,qualified:0,wrong:0,notReported:0,unknownCost:0,invalid:0}]));
  for(const row of draft.rows){
    const a=out[row.arm];a.planned++;
    if(row.review.status==='reviewed'){
      try{
        const r=writeReview(row.review,row.case_id,row.arm,'0'.repeat(64));
        a.reviewed++;a.qualified+=Number(r.task_success&&!r.consequential_wrong_action);a.wrong+=Number(r.consequential_wrong_action);
      }catch(_){a.invalid++;}
    }else if(row.review.status==='not_reported')a.notReported++;
    for(const c of COSTS){
      if(row.costs[c].basis==='unknown')a.unknownCost++;
      else try{writeCost(row.costs[c],'',false,c);}catch(_){a.invalid++;}
    }
  }
  for(const arm of ARMS){
    if(draft.fixed[arm].basis==='unknown')out[arm].unknownCost++;
    else try{writeCost(draft.fixed[arm],'XXX',true,'fixed');}catch(_){out[arm].invalid++;}
  }
  return out;
}
function readable(s){return s.replaceAll('_',' ');}
export function mountPilotDeclarationEditor(host,{getState,writeDeclarations}){
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const button=text=>{const n=el('button',text);n.type='button';return n;};
  const field=(label,node)=>{const n=el('label',label+' ');n.style.display='block';n.style.margin='0.5rem 0';n.append(node);return n;};
  const select=values=>{const n=el('select');for(const [v,label] of values){const o=el('option',label);o.value=v;n.append(o);}return n;};
  const read=button('Load current declarations into guided editor'),apply=button('Apply guided draft to local declarations');
  const discard=button('Discard guided draft'),previous=button('Previous case / arm'),next=button('Next case / arm');
  const status=el('p','Freeze criteria first, then load existing declarations or start with unknown values.');
  status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const overview=el('div'),editor=el('div'),selection=el('select'),contextLine=el('p'),warning=el('p');
  let draft=null,frozen=null,baseRaw=null,active=0,dirty=false,stale=false;
  function current(){const s=getState();return !s.busy&&draft!==null&&s.frozen===frozen&&s.raw===baseRaw;}
  function controls(){
    const s=getState();
    read.disabled=s.busy||!s.frozen;discard.disabled=s.busy||!draft;apply.disabled=!current()||!dirty;
    selection.disabled=!current();previous.disabled=!current()||active===0;
    next.disabled=!current()||active===draft.rows.length-1;
    editor.querySelectorAll('input,select').forEach(n=>{n.disabled=!current()||n.dataset.disabled==='true';});
    warning.textContent=stale?'The criteria or declaration text changed outside this editor. Reload explicitly; the guided draft has not overwritten it.':'';
  }
  function renderOverview(){
    overview.replaceChildren();if(!draft)return;
    const summary=draftProgress(draft);
    for(const arm of ARMS){const a=summary[arm];overview.append(el('p',LABELS[arm]+': '+a.reviewed+'/'+a.planned+
      ' complete declared reviews; '+a.qualified+' qualified successes; '+a.wrong+' reported consequential wrong actions; '+
      a.notReported+' not reported; '+a.unknownCost+' unknown cost fields; '+a.invalid+' incomplete/invalid entries.'));}
  }
  function mark(){dirty=true;renderOverview();controls();}
  function bindText(value,max,placeholder,change,numeric=false){
    const n=el('input');n.value=value;n.maxLength=max;n.placeholder=placeholder||'';
    if(numeric)n.inputMode='numeric';n.oninput=()=>{change(n.value);mark();};return n;
  }
  function renderCost(title,cost){
    const box=el('fieldset');box.append(el('legend',title));
    const basis=select(BASES.map(b=>[b,readable(b)]));basis.value=cost.basis;
    const amount=bindText(cost.amount,13,'Minor units',v=>{cost.amount=v;},true);
    const source=bindText(cost.source,64,'Source SHA-256',v=>{cost.source=v;});
    function update(){
      amount.dataset.disabled=String(cost.basis==='unknown'||cost.basis==='declared_zero');
      source.dataset.disabled=String(cost.basis==='unknown');
      if(cost.basis==='declared_zero')amount.value=cost.amount='0';
      controls();
    }
    basis.onchange=()=>{
      cost.basis=basis.value;
      if(cost.basis==='unknown'){cost.amount='';cost.source='';amount.value='';source.value='';}
      mark();update();
    };
    box.append(field('Cost basis',basis),field('Amount in minor units',amount),field('Source digest (required for billed/allocated)',source));
    update();return box;
  }
  function renderRow(){
    editor.replaceChildren();if(!draft)return;
    const row=draft.rows[active],r=row.review;
    contextLine.textContent=row.case_id+' — '+LABELS[row.arm]+' ('+(active+1)+'/'+draft.rows.length+')';
    const disposition=select(STATUSES.map(s=>[s,readable(s)]));disposition.value=r.status;
    disposition.onchange=()=>{
      if(disposition.value!=='reviewed')row.review={...blankReview(),status:disposition.value};
      else row.review.status='reviewed';mark();renderRow();
    };
    const box=el('fieldset');box.append(el('legend','Independent outcome review declaration'),field('Case disposition',disposition));
    if(r.status==='reviewed'){
      const output=bindText(r.output,64,'Exact output SHA-256',v=>{r.output=v;});
      const reviewer=bindText(r.reviewer,80,'Opaque reviewer ID',v=>{r.reviewer=v;});
      const success=select([['','Choose explicitly'],['yes','Yes'],['no','No']]);
      const wrong=select([['','Choose explicitly'],['yes','Yes'],['no','No']]);
      success.value=r.success;wrong.value=r.wrong;
      success.onchange=()=>{r.success=success.value;mark();};wrong.onchange=()=>{r.wrong=wrong.value;mark();};
      const minutes=bindText(r.minutes,10,'Blank means unknown',v=>{r.minutes=v;},true);
      box.append(field('Output SHA-256',output),field('Reviewer ID',reviewer),field('Task succeeded',success),
        field('Consequential wrong action',wrong),field('Human minutes including review',minutes),
        el('p','Rubric digest: '+frozen.criteria.review_policy_sha256));
    }else box.append(el('p',r.status==='failed'||r.status==='timeout'?
      'This case is retained as a non-success; wrong-action status remains unknown.':
      'This disposition remains unknown unless independently reviewed.'));
    editor.append(box);
    for(const c of COSTS)editor.append(renderCost(LABELS[c],row.costs[c]));
    editor.append(renderCost(LABELS[row.arm]+' — '+LABELS.fixed,draft.fixed[row.arm]),
      el('p','Fixed cost is entered once per arm, not once per case. Editing it here updates the same shared declaration.'));
    controls();
  }
  function render(){
    selection.replaceChildren();contextLine.textContent='';
    if(!draft){editor.replaceChildren();overview.replaceChildren();controls();return;}
    draft.rows.forEach((r,i)=>{const o=el('option',r.case_id+' / '+LABELS[r.arm]);o.value=String(i);selection.append(o);});
    selection.value=String(active);renderOverview();renderRow();
  }
  function refresh(){
    const s=getState();
    if(draft&&s.frozen!==frozen){draft=null;frozen=null;baseRaw=null;dirty=false;stale=false;active=0;
      status.textContent='Pilot criteria changed. Reload declarations for the new roster.';render();return;}
    stale=!!draft&&s.raw!==baseRaw;controls();
  }
  read.onclick=()=>{
    if(read.disabled)return;
    try{const s=getState();frozen=s.frozen;baseRaw=s.raw;
      draft=loadDeclarationDraft(frozen,baseRaw.trim()?JSON.parse(baseRaw):null);
      active=0;dirty=false;stale=false;status.textContent='Guided draft loaded. Changes remain local until explicitly applied.';render();
    }catch(e){draft=null;dirty=false;status.textContent=e.message;render();}
  };
  discard.onclick=()=>{draft=null;frozen=null;baseRaw=null;dirty=false;stale=false;active=0;
    status.textContent='Guided draft discarded. Existing declarations were not changed.';render();};
  selection.onchange=()=>{if(current()){active=Number(selection.value);renderRow();}};
  previous.onclick=()=>{if(!previous.disabled){active--;selection.value=String(active);renderRow();}};
  next.onclick=()=>{if(!next.disabled){active++;selection.value=String(active);renderRow();}};
  apply.onclick=()=>{
    if(apply.disabled||!current())return;
    try{
      const value=serializeDeclarationDraft(frozen,draft);
      baseRaw=JSON.stringify(value,null,2);dirty=false;stale=false;writeDeclarations(value);
      status.textContent='Guided declarations applied locally. Run server pilot review to revalidate all fields.';refresh();
    }catch(e){status.textContent=e.message;dirty=true;refresh();}
  };
  const details=el('details');details.id='owgPilotDeclarationEditor';
  details.append(el('summary','Guided quality and cost declaration editor'),
    el('p','Edit one planned case and arm at a time. Unknowns stay unknown. No quality, cost or approval is inferred.'),
    read,discard,warning,overview,field('Planned case and arm',selection),previous,next,contextLine,editor,apply,status);
  host.append(details);refresh();return {refresh};
}
