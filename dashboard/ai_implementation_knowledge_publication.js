/* Explicit human-authored reviewed knowledge, using the existing local
 * versioned store. No AI-authored text is copied into the editor implicitly.
 */
const HEX=/^[a-f0-9]{64}$/,ID=/^[a-zA-Z0-9_-]{1,80}$/;
const enc=new TextEncoder(),bytes=x=>enc.encode(x).byteLength;
const MAX_REQUEST=8*1024*1024,MAX_REFS=96,MAX_PROPOSAL=1024*1024;
const flags=['observed_evidence','organization_policy','execution_authorization','semantic_correctness_verified',
 'source_authenticity_verified','reviewer_identity_independently_verified','current_applicability_verified','model_invoked',
 'provider_contacted','raw_captured_event_payloads_saved','original_proposal_body_saved','company_approval_granted',
 'deployment_verified','external_sharing_authorized'];
const fields=['title','procedure','user_explanations','decision_rules','unresolved_questions'];
function need(v,m){if(!v)throw Error(m);}
const hex=v=>typeof v==='string'&&HEX.test(v);
function exact(v,ks){return v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===ks.slice().sort().join('|');}
function safeEnvelope(v,format){
 need(v?.format===format&&flags.every(k=>v[k]===false)&&v.human_review_required===true,'Unexpected knowledge review authority.');
 return v;
}
function checkedBasis(b){
 need(b&&b.draft&&Array.isArray(b.draft.sources)&&b.draft.sources.length>=1&&b.draft.sources.length<=8&&
  b.draft.sources.every(s=>typeof s==='string')&&typeof b.draft.proposal==='string'&&bytes(b.draft.proposal)<=MAX_PROPOSAL&&
  hex(b.pin)&&hex(b.packetPin)&&hex(b.proposalPin),'Review exact original proposal first.');
 return b;
}
export function inventoryRequest(b){
 checkedBasis(b);
 return {sources:b.draft.sources.slice(),proposal_json:b.draft.proposal,title:b.draft.title,description:b.draft.description,expected_preview_sha256:b.pin};
}
export function inspectPublicationInventory(v,b){
 checkedBasis(b);safeEnvelope(v,'openworkgraph.ai-implementation-knowledge-publication-inventory.v1');
 need(v.original_preview_sha256===b.pin&&v.packet_sha256===b.packetPin&&v.proposal_sha256===b.proposalPin&&
  hex(v.inventory_sha256)&&hex(v.structural_review_sha256)&&v.max_selected_event_refs===MAX_REFS&&
  v.human_authored_fields_required===true&&v.proposal_to_knowledge_automatic_conversion_performed===false&&
  Array.isArray(v.citation_inventory)&&v.citation_inventory.length===v.cited_event_count&&v.cited_event_count>=1&&v.cited_event_count<=4000,
  'Original reviewed proposal citation inventory differs.');
 const p=JSON.parse(b.draft.proposal),expected=new Map();
 for(const k of ['outcome','steps','exceptions','execution_options'])for(const [i,row] of (k==='outcome'?[p[k]]:p[k]).entries())for(const ref of row.evidence_refs){
  if(!expected.has(ref))expected.set(ref,[]);
  expected.get(ref).push({section:k,row_index:i});
 }
 need(expected.size===v.citation_inventory.length,'Original citation population differs.');
 const seen=new Set();
 for(const row of v.citation_inventory){
  const pos=expected.get(row.event_ref);need(pos&&!seen.has(row.event_ref)&&Array.isArray(row.proposal_claim_positions)&&
   row.proposal_claim_positions.length===pos.length&&row.proposal_claim_positions.every((x,i)=>x.section===pos[i].section&&x.row_index===pos[i].row_index),
   'Original cited reference positions differ.');seen.add(row.event_ref);
 }
 return v;
}
export function inspectPublicationTarget(v,key){
 safeEnvelope(v,'openworkgraph.ai-implementation-knowledge-publication-target.v1');
 need(ID.test(key)&&v.workflow_id===key&&hex(v.target_sha256)&&typeof v.exists==='boolean'&&typeof v.publication_supported==='boolean'&&
  v.graph_or_grouping_replacement_permitted===false&&v.automatic_knowledge_update_performed===false,'Unexpected knowledge target.');
 if(!v.exists)need(v.revision===0&&v.content_sha256===null&&v.current===null&&v.publication_supported===true,'Invalid new knowledge target.');
 else{
  need(Number.isSafeInteger(v.revision)&&v.revision>=1&&hex(v.content_sha256)&&v.current&&
   ['title','procedure','source_client'].every(k=>typeof v.current[k]==='string')&&
   ['user_explanations','decision_rules','unresolved_questions','evidence_refs'].every(k=>Array.isArray(v.current[k])&&v.current[k].every(x=>typeof x==='string')),
   'Invalid retained reviewed knowledge.');
  need(v.publication_supported?v.blocked_reason===null:['process_graph_requires_catalog_editor','execution_grouping_requires_grouping_editor'].includes(v.blocked_reason),
   'Unexpected target restriction.');
 }
 return v;
}
function sameArray(a,b){return Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((x,i)=>x===b[i]);}
export function inspectPublicationPreview(v,b,inv,target,draft){
 safeEnvelope(v,'openworkgraph.ai-implementation-knowledge-publication-preview.v1');
 need(v.original_preview_sha256===b.pin&&v.inventory_sha256===inv.inventory_sha256&&v.packet_sha256===b.packetPin&&
  v.proposal_sha256===b.proposalPin&&hex(v.publication_preview_sha256)&&v.knowledge_written===false&&
  v.expected_prior_revision===target.revision&&v.expected_prior_content_sha256===target.content_sha256&&
  v.next_revision_if_unchanged===target.revision+1&&v.human_review_record_sha256===draft.human_review_record_sha256&&
  v.selected_event_reference_count===draft.selected_event_refs.length,'Exact publication preview differs.');
 const c=v.reviewed_content;
 need(c?.workflow_id===draft.workflow_id&&c.expected_revision===target.revision&&c.title===draft.title&&c.procedure===draft.procedure&&
  ['user_explanations','decision_rules','unresolved_questions'].every(k=>sameArray(c[k],draft[k]))&&
  c.source_client==='OWG reviewed implementation proposal'&&Array.isArray(c.evidence_refs)&&c.evidence_refs.length===draft.selected_event_refs.length+4,
  'Human-authored content differs from reviewed preview.');
 const expected=['owg:implementation-packet:'+b.packetPin,'owg:implementation-proposal:'+b.proposalPin,
  'owg:implementation-structural-review:'+inv.structural_review_sha256,'owg:human-knowledge-review:'+draft.human_review_record_sha256,
  ...draft.selected_event_refs.map(r=>'owg:packet-event:'+b.packetPin+':'+r)];
 need(sameArray(c.evidence_refs,expected),'Knowledge source lineage differs.');
 need(v.proposal_omission_review?.textual_omission_is_not_semantic_resolution===true&&
  Array.isArray(v.proposal_omission_review.original_proposed_questions_not_retained_verbatim)&&
  Array.isArray(v.proposal_omission_review.original_proposed_approvals_not_retained_verbatim_as_reviewed_rules),'Invalid proposal omission inventory.');
 return v;
}
export function inspectPublicationResult(v,preview){
 safeEnvelope(v,'openworkgraph.ai-implementation-knowledge-publication-result.v1');
 const c=preview.reviewed_content,r=v.record;
 need(v.knowledge_written===true&&v.workflow_id===c.workflow_id&&v.revision===preview.next_revision_if_unchanged&&
  hex(v.content_sha256)&&v.publication_preview_sha256===preview.publication_preview_sha256&&v.packet_sha256===preview.packet_sha256&&
  v.proposal_sha256===preview.proposal_sha256&&v.human_review_record_sha256===preview.human_review_record_sha256&&
  v.review_basis==='client_declared_user_confirmation'&&r?.content_sha256===v.content_sha256&&r.revision===v.revision&&
  r.workflow_id===c.workflow_id&&r.title===c.title&&r.procedure===c.procedure&&r.source_client===c.source_client&&
  ['user_explanations','decision_rules','unresolved_questions','evidence_refs'].every(k=>sameArray(r[k],c[k]))&&
  r.format==='openworkgraph.workflow-knowledge.v1'&&r.data_layer==='user_reviewed_knowledge'&&r.review_basis==='client_declared_user_confirmation'&&r.observed_evidence===false&&r.organization_policy===false&&r.execution_authorization===false&&!r.process_model&&!r.execution_grouping,
  'Unexpected saved knowledge result; inspect the catalog before retrying.');
 return v;
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=text=>{const n=el('button',text);n.type='button';return n;};
const field=(label,control)=>{const n=el('label',label+' ');n.style.display='block';n.style.margin='0.5rem 0';control.style.maxWidth='100%';n.append(control);return n;};
const input=(max,placeholder='')=>{const n=el('input');n.maxLength=max;n.placeholder=placeholder;return n;};
const area=(max,placeholder='')=>{const n=el('textarea');n.maxLength=max;n.rows=5;n.placeholder=placeholder;n.style.width='100%';return n;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
function table(headers,rows){
 const t=el('table');t.style.width='100%';t.style.overflowWrap='anywhere';
 const h=el('thead'),hr=el('tr');for(const x of headers){const n=el('th',x);n.scope='col';hr.append(n);}h.append(hr);t.append(h);
 const b=el('tbody');for(const row of rows){const tr=el('tr');for(const x of row)tr.append(el('td',x));b.append(tr);}t.append(b);return t;
}
function lines(n){
 const raw=n.value.split('\n').map(s=>s.trim()).filter(Boolean);
 need(raw.length<=40&&raw.every(s=>s.length<=2000),'Use at most 40 nonblank lines of up to 2,000 characters.');
 return raw;
}
function details(label,content){const n=el('details');n.append(el('summary',label),content);return n;}
export function mountKnowledgePublication(host,{getState,post,download,onSaved=()=>{}}){
 const root=el('details');root.id='owgImplementationKnowledgePublication';root.append(el('summary','Publish explicitly reviewed workflow knowledge'));
 const msg=el('p','Structurally review the exact original proposal first. This does not publish AI-authored text automatically.');
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 const load=button('Load exact reviewed proposal citation inventory'),saveInventory=button('Download original citation inventory'),
  key=input(80,'Opaque workflow ID'),targetLoad=button('Load exact current knowledge target'),targetHost=el('div'),
  copyPrior=button('Copy current reviewed text into editable draft'),copyConsent=check(),
  title=input(240,'Human-reviewed workflow title'),procedure=area(24000,'Describe the reviewed procedure in your own words'),
  explanations=area(80000,'One explicitly reviewed explanation per line'),rules=area(80000,'One independently reviewed rule per line'),
  questions=area(80000,'One unresolved question per line'),reviewPin=input(64,'Independent human review SHA-256'),
  citationHost=el('div'),selection=el('p'),filter=input(200,'Filter exact reference text'),selectedOnly=check(),
  previous=button('Previous cited reference page'),next=button('Next cited reference page'),
  previewConsent=check(),previewButton=button('Preview exact reviewed knowledge publication'),previewHost=el('div'),
  savePreview=button('Download exact knowledge publication preview'),omitConsent=check(),publishConsent=check(),
  publish=button('Publish exact human-reviewed knowledge revision'),saveResult=button('Download saved knowledge receipt'),resultHost=el('div');
 let basis=null,inv=null,target=null,preview=null,result=null,busy=false,epoch=0,page=0,disposed=false;
 const selected=new Set();
 const alive=()=>!disposed&&root.isConnected;
 const valid=()=>alive()&&getState().reviewed===basis&&!getState().busy;
 function invalidatePreview(){
  epoch++;preview=null;previewConsent.checked=omitConsent.checked=publishConsent.checked=false;previewHost.replaceChildren();
 }
 function invalidateTarget(){target=null;targetHost.replaceChildren();copyConsent.checked=false;invalidatePreview();}
 function reset(){
  inv=null;target=null;selected.clear();page=0;key.value=title.value=procedure.value=explanations.value=rules.value=questions.value=reviewPin.value='';
  filter.value='';selectedOnly.checked=false;copyConsent.checked=false;targetHost.replaceChildren();result=null;resultHost.replaceChildren();invalidatePreview();drawCitations();
 }
 function refresh(){
  if(!alive())return;
  const s=getState();
  if(s.reviewed!==basis){basis=s.reviewed;reset();msg.textContent='Original proposal changed. Load exact reviewed citation inventory again.';}
  const ready=valid()&&!busy&&!!basis&&hex(basis.proposalPin);
  load.disabled=!ready;saveInventory.disabled=!ready||!inv;
  key.disabled=!ready||!inv;targetLoad.disabled=!ready||!inv||!ID.test(key.value.trim());
  copyConsent.disabled=!ready||!target?.current||!target.publication_supported;copyPrior.disabled=copyConsent.disabled||!copyConsent.checked;
  for(const n of [title,procedure,explanations,rules,questions,reviewPin])n.disabled=!ready||!target?.publication_supported;
  filter.disabled=selectedOnly.disabled=!ready||!inv;
  const draftReady=ready&&!!target?.publication_supported&&!!inv&&!!title.value.trim()&&!!procedure.value.trim()&&hex(reviewPin.value.trim())&&selected.size>0;
  previewConsent.disabled=!draftReady;previewButton.disabled=!draftReady||!previewConsent.checked;
  savePreview.disabled=!ready||!preview;
  omitConsent.disabled=publishConsent.disabled=!ready||!preview;
  publish.disabled=!ready||!preview||!omitConsent.checked||!publishConsent.checked;
  saveResult.disabled=busy||!result;
  drawCitations();
 }
 function drawCitations(){
  const rows=(inv?.citation_inventory??[]).filter(r=>(!selectedOnly.checked||selected.has(r.event_ref))&&
   r.event_ref.toLowerCase().includes(filter.value.trim().toLowerCase()));
  const pages=Math.max(1,Math.ceil(rows.length/25));page=Math.min(page,pages-1);
  const ready=valid()&&!busy&&!!inv;
  previous.disabled=!ready||page===0;next.disabled=!ready||page>=pages-1;
  selection.textContent=selected.size+' / '+MAX_REFS+' exact cited references selected; '+rows.length+' matching of '+(inv?.cited_event_count??0)+'; page '+(page+1)+' / '+pages;
  citationHost.replaceChildren();
  for(const row of rows.slice(page*25,(page+1)*25)){
   const cb=check();cb.checked=selected.has(row.event_ref);cb.disabled=!ready||(!cb.checked&&selected.size>=MAX_REFS);
   cb.onchange=()=>{if(cb.checked)selected.add(row.event_ref);else selected.delete(row.event_ref);invalidatePreview();refresh();};
   citationHost.append(field(row.event_ref+' · '+row.proposal_claim_positions.map(p=>p.section+' '+(p.row_index+1)).join('; '),cb));
  }
 }
 filter.oninput=selectedOnly.onchange=()=>{page=0;drawCitations();};previous.onclick=()=>{page--;drawCitations();};next.onclick=()=>{page++;drawCitations();};
 key.oninput=()=>{invalidateTarget();refresh();};
 for(const n of [title,procedure,explanations,rules,questions,reviewPin])n.oninput=()=>{invalidatePreview();refresh();};
 copyConsent.onchange=previewConsent.onchange=omitConsent.onchange=publishConsent.onchange=refresh;
 async function request(op,payload){
  need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Original reviewed evidence and knowledge draft exceed local request budget.');
  return post('/v1/ai-opportunity-handoff/knowledge-publication-'+op,payload);
 }
 function save(name,v){download(name,'application/json',JSON.stringify(v,null,2)+'\n');}
 load.onclick=async()=>{
  if(load.disabled)return;const b=basis;busy=true;inv=null;selected.clear();invalidateTarget();const ticket=epoch;refresh();
  try{
   const v=inspectPublicationInventory(await request('inventory',inventoryRequest(b)),b);
   if(!valid()||epoch!==ticket)return;
   inv=v;page=0;msg.textContent='Exact cited references loaded. Write independently reviewed knowledge; no proposal text was automatically accepted.';
  }catch(_){if(valid()&&epoch===ticket)msg.textContent='Original cited reference inventory refused. Review the exact original proposal again.';}
  finally{busy=false;refresh();}
 };
 saveInventory.onclick=()=>{if(!saveInventory.disabled)save('owg-knowledge-publication-citation-inventory.json',inv);};
 targetLoad.onclick=async()=>{
  if(targetLoad.disabled)return;const id=key.value.trim();invalidateTarget();const rev=epoch;busy=true;refresh();
  try{
   const v=inspectPublicationTarget(await request('target',{workflow_id:id}),id);
   if(!valid()||epoch!==rev||key.value.trim()!==id)return;
   target=v;
   targetHost.replaceChildren(el('p',v.exists?'Current revision '+v.revision+' · '+v.content_sha256:'New workflow ID; no current reviewed record.'));
   if(v.current){
    const pre=el('pre',JSON.stringify(v.current,null,2));pre.style.whiteSpace='pre-wrap';pre.style.overflowWrap='anywhere';
    targetHost.append(details('Inspect exact current reviewed knowledge',pre));
   }
   if(!v.publication_supported)targetHost.append(el('p','Use the existing graph or grouping editor; this workflow cannot be replaced by plain knowledge.'));
   msg.textContent='Exact current knowledge target loaded. Edit the human-reviewed fields explicitly.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Knowledge target unavailable or changed.';}
  finally{busy=false;refresh();}
 };
 copyPrior.onclick=()=>{
  if(copyPrior.disabled)return;const r=target.current;
  title.value=r.title;procedure.value=r.procedure;explanations.value=r.user_explanations.join('\n');
  rules.value=r.decision_rules.join('\n');questions.value=r.unresolved_questions.join('\n');
  copyConsent.checked=false;invalidatePreview();refresh();
 };
 function draft(){
  return {workflow_id:target.workflow_id,expected_revision:target.revision,expected_content_sha256:target.content_sha256,
   title:title.value,procedure:procedure.value,user_explanations:lines(explanations),decision_rules:lines(rules),
   unresolved_questions:lines(questions),selected_event_refs:[...selected].sort(),human_review_record_sha256:reviewPin.value.trim()};
 }
 function drawPreview(v){
  const pre=el('pre',JSON.stringify(v.reviewed_content,null,2));pre.style.whiteSpace='pre-wrap';pre.style.overflowWrap='anywhere';
  const omitted=v.proposal_omission_review,changes=v.changes;
  previewHost.replaceChildren(el('p','Exact publication preview SHA-256: '+v.publication_preview_sha256),
   el('p','Next revision if unchanged: '+v.next_revision_if_unchanged+'. No graph or grouping replacement permitted.'),
   details('Inspect exact content to be saved',pre),
   table(['Reviewed content change','Removed occurrences','Added occurrences'],
    ['user_explanations','decision_rules','unresolved_questions','evidence_refs'].map(k=>[k,changes[k].removed.length,changes[k].added.length])),
   el('p','Review proposed questions and approvals not retained verbatim; this is textual comparison, not semantic resolution.'),
   ...omitted.original_proposed_questions_not_retained_verbatim.map(x=>el('p','Proposed question '+(x.original_index+1)+': '+x.text)),
   ...omitted.original_proposed_approvals_not_retained_verbatim_as_reviewed_rules.map(x=>el('p','Proposed approval '+(x.original_index+1)+': '+x.text)),
   el('p','Saving records user-reviewed knowledge only; it is not policy, execution permission, source truth or deployment approval.'));
 }
 previewButton.onclick=async()=>{
  if(previewButton.disabled)return;const b=basis,i=inv,t=target,rev=epoch;busy=true;preview=null;previewHost.replaceChildren();refresh();
  try{
   const d=draft(),payload={...inventoryRequest(b),expected_inventory_sha256:i.inventory_sha256,draft:d};
   const v=inspectPublicationPreview(await request('preview',payload),b,i,t,d);
   if(!valid()||epoch!==rev||!previewConsent.checked)return;
   preview={value:v,payload};drawPreview(v);msg.textContent='Exact human-authored knowledge preview prepared; inspect all changes before publication.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Knowledge preview refused. Check exact target revision, reviewed fields, citations and review digest.';}
  finally{busy=false;previewConsent.checked=false;refresh();}
 };
 savePreview.onclick=()=>{if(!savePreview.disabled)save('owg-reviewed-knowledge-publication-preview.json',preview.value);};
 publish.onclick=async()=>{
  if(publish.disabled)return;
  const chosen=preview,rev=epoch;busy=true;refresh();
  try{
   const v=inspectPublicationResult(await request('commit',{...chosen.payload,
    expected_publication_preview_sha256:chosen.value.publication_preview_sha256,confirm_publish:true,confirm_omissions_reviewed:true}),chosen.value);
   // A response can arrive after the ordinary editor changed. Never claim
   // no write happened; retain the exact receipt and require catalog refresh.
   if(!alive())return;
   result=v;resultHost.replaceChildren(el('p','Saved '+v.workflow_id+' revision '+v.revision+' · '+v.content_sha256+'.'),
    el('p','User-reviewed knowledge only. No workflow execution or company approval was granted.'));
   if(valid()&&epoch===rev){invalidateTarget();msg.textContent='Reviewed knowledge saved. Reload the current target before another publication.';}
   else msg.textContent='Knowledge publication returned a saved revision after the editor changed. Inspect the catalog before continuing.';
   try{onSaved(v);}catch(_){}
  }catch(_){if(alive())msg.textContent='Publication could not be confirmed. Reload the exact current target and inspect the catalog before any retry.';}
  finally{busy=false;omitConsent.checked=publishConsent.checked=false;refresh();}
 };
 saveResult.onclick=()=>{if(!saveResult.disabled)save('owg-saved-reviewed-knowledge-receipt.json',result);};
 root.append(el('p','Select exact cited evidence references and write reviewed procedure, rules and unresolved questions yourself. The proposal is prior AI interpretation, not verified knowledge or permission. Only your human-reviewed text and exact lineage are retained.'),
  load,saveInventory,field('Opaque workflow knowledge ID',key),targetLoad,targetHost,
  field('I explicitly copy the current reviewed text into this editable draft (no approval transferred).',copyConsent),copyPrior,
  field('Human-reviewed workflow knowledge title',title),field('Human-reviewed workflow procedure',procedure),
  field('Human-reviewed explanations (one per line)',explanations),field('Human-reviewed decision rules (one per line)',rules),
  field('Unresolved questions (one per line)',questions),field('Independent human knowledge review SHA-256',reviewPin),
  field('Filter cited event reference text',filter),field('Show selected references only',selectedOnly),selection,previous,next,citationHost,
  field('I explicitly preview this exact human-authored knowledge draft and selected references.',previewConsent),previewButton,previewHost,savePreview,
  field('I independently reviewed the proposed questions and approvals not retained verbatim and any current knowledge changes.',omitConsent),
  field('I explicitly publish this exact human-reviewed knowledge revision, not policy or execution permission.',publishConsent),publish,resultHost,saveResult,msg);
 host.append(root);refresh();return {refresh,clear(){disposed=true;epoch++;inv=target=preview=result=null;selected.clear();root.replaceChildren();}};
}
