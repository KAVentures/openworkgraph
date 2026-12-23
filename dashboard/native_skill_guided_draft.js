/* Human-authored skill specification editor; the server remains authoritative. */
const MAX=256*1024;
const LIMITS={name:64,description:200,instructions:16000,source_verification:4000,test_plan:4000,escalation:4000,rollback:4000,review_note:2000};
const LABELS={name:'Skill name',description:'Short description',instructions:'Reviewed procedure',source_verification:'Independent source verification',test_plan:'Held-out shadow tests',escalation:'Escalation and exceptions',rollback:'Rollback plan',review_note:'Human review note'};
const KEYS=[...Object.keys(LIMITS),'option_index','tool_mappings'].sort().join('|');
const bytes=s=>new TextEncoder().encode(s).length;
function require(ok,msg){if(!ok)throw Error(msg);}
export function optionsFromProposal(raw){
  require(typeof raw==='string'&&bytes(raw)<=8*1024*1024,'Choose a bounded original proposal.');
  const p=JSON.parse(raw),options=p?.execution_options;
  require(p?.format==='openworkgraph.ai-implementation-proposal.v1'&&Array.isArray(options)&&options.length>=1&&options.length<=10,'Expected an integrated proposal with execution options.');
  for(const o of options){require(o&&['cloud_model','local_model','hybrid','deterministic','human'].includes(o.environment)&&typeof o.description==='string'&&typeof o.evaluation==='string'&&Array.isArray(o.required_tools)&&o.required_tools.length<=30&&o.required_tools.every(t=>typeof t==='string'&&t.trim()&&t.length<=240)&&new Set(o.required_tools).size===o.required_tools.length,'Invalid proposed execution option or duplicate required tools.');}
  return options.map(o=>({environment:o.environment,description:o.description,evaluation:o.evaluation,tools:o.required_tools.slice()}));
}
export function blankDraft(options,index){
  require(Number.isInteger(index)&&index>=0&&index<options.length,'Select an exact proposed option.');
  return {...Object.fromEntries(Object.keys(LIMITS).map(k=>[k,''])),option_index:index,tool_mappings:Object.fromEntries(options[index].tools.map(t=>[t,'']))};
}
export function readDraft(raw,options){
  require(typeof raw==='string'&&bytes(raw)<=MAX,'Draft exceeds 256 KiB.');
  const d=JSON.parse(raw);
  require(d&&Object.keys(d).sort().join('|')===KEYS,'Use the existing exact skill draft fields.');
  const out=blankDraft(options,d.option_index);
  for(const [k,max] of Object.entries(LIMITS)){require(typeof d[k]==='string'&&d[k].length<=max,'Invalid draft field: '+k);out[k]=d[k];}
  require(d.tool_mappings&&typeof d.tool_mappings==='object'&&!Array.isArray(d.tool_mappings),'Invalid tool mappings.');
  for(const [k,v] of Object.entries(d.tool_mappings)){require(Object.hasOwn(out.tool_mappings,k)&&typeof v==='string'&&v.length<=300,'Draft mapping does not match the selected option.');out.tool_mappings[k]=v;}
  return out;
}
export function serializeDraft(d,options){const raw=JSON.stringify(d,null,2);readDraft(raw,options);return raw;}
/* The published Agent Skills naming rules, so a client accepts the exported package. The server checks them again. */
export const NAME_RULE='use lowercase letters, digits and single hyphens, starting with a letter, for example refund-triage; not the words claude or anthropic';
function formatProblems(d){
  const out=[],name=d.name,description=d.description;
  if(name.trim()&&(!/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(name)||name.includes('--')||/claude|anthropic/.test(name)))out.push(LABELS.name+' ('+NAME_RULE+')');
  if(/[<>\n\t]/.test(description))out.push(LABELS.description+' (one line, without < or >)');
  return out;
}
export function draftChecklist(d){return [...formatProblems(d),...Object.keys(LIMITS).filter(k=>!d[k].trim()).map(k=>LABELS[k]),...Object.entries(d.tool_mappings).filter(([,v])=>!v.trim()).map(([k])=>'Tool mapping: '+k)];}
export function mountGuidedSkillDraft(host,{getState,readProposal,onDraftChange,onBusy}){
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const button=text=>{const n=el('button',text);n.type='button';return n;};
  const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.append(n);return l;};
  const load=button('Open guided skill editor'),status=el('p'),form=el('div');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  let options=null,current=null,epoch=0;
  function reset(){epoch++;options=current=null;form.replaceChildren();status.textContent='Open the editor again for the selected proposal and current JSON draft.';refresh();}
  function refresh(){const s=getState();load.disabled=s.busy||!s.hasProposal;for(const n of form.querySelectorAll('input,textarea,select,button'))n.disabled=s.busy;}
  function update(){try{const raw=serializeDraft(current,options);onDraftChange(raw);const missing=draftChecklist(current);status.textContent=missing.length?'Still to complete: '+missing.join('; '):'All fields have text. Preview the exact package using the existing server review; completeness is not approval.';}catch(e){status.textContent=e.message;}}
  function render(){
    form.replaceChildren();const choose=el('select');for(const [i,o] of options.entries()){const n=el('option','Option '+i+' — '+o.environment);n.value=String(i);choose.append(n);}choose.value=String(current.option_index);
    const switchOption=button('Switch option and clear all draft fields');switchOption.onclick=()=>{if(getState().busy||Number(choose.value)===current.option_index)return;current=blankDraft(options,Number(choose.value));render();update();};
    const o=options[current.option_index];form.append(field('Choose a proposed execution option',choose),switchOption,el('p','Current option '+current.option_index+' — '+o.environment+' (unverified AI proposal)'),el('p',o.description),el('p','Proposed evaluation: '+o.evaluation));
    for(const [k,max] of Object.entries(LIMITS)){const n=el(k==='name'||k==='description'?'input':'textarea');n.maxLength=max;n.value=current[k];if(n.tagName==='TEXTAREA')n.rows=3;n.oninput=()=>{if(!getState().busy){current[k]=n.value;update();}};form.append(field(LABELS[k],n));if(k==='name')form.append(el('small','Name rule: '+NAME_RULE+'.'));}
    form.append(el('h4','Required tool mappings (not permission grants)'));if(!o.tools.length)form.append(el('p','No tools declared for this option.'));
    for(const t of o.tools){const n=el('input');n.maxLength=300;n.value=current.tool_mappings[t];n.oninput=()=>{if(!getState().busy){current.tool_mappings[t]=n.value;update();}};form.append(field('Map tool: '+t,n));}
    refresh();
  }
  load.onclick=async()=>{if(load.disabled)return;const s=getState(),ticket=++epoch;onBusy(true);try{const opts=optionsFromProposal(await readProposal());if(ticket!==epoch)return;const d=readDraft(s.rawDraft,opts);options=opts;current=d;render();update();}catch(e){if(ticket===epoch)status.textContent=e.message;}finally{onBusy(false);refresh();}};
  const panel=el('details');panel.id='owgGuidedSkillDraft';panel.append(el('summary','Guided human-reviewed skill editor'),el('p','Open the selected proposal and complete the existing draft fields without editing JSON manually. Switching execution option explicitly clears all draft fields. Suggested option text is unverified and is never copied into instructions automatically.'),load,status,form);host.append(panel);refresh();return {refresh,reset};
}
