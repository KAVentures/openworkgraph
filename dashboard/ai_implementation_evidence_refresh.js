/* Explicit new human-work evidence selection and read-only revision review.
 * Preserve original source texts. Fresh packet-local references are the only
 * candidate evidence references. All expensive operations stay on the
 * existing authenticated local dashboard server.
 */
const HEX=/^[a-f0-9]{64}$/;
const MAX_REQUEST=8*1024*1024,MAX_ARTIFACT=16*1024*1024,MAX_PROPOSAL=1024*1024;
const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const bytes=s=>encoder.encode(s).byteLength;
const fields=['source_authenticity_verified','actual_cross_bundle_identity_verified','actual_business_case_identity_verified',
 'actual_population_completeness_verified','semantic_correctness_verified','policy_preservation_verified','execution_authorized',
 'deployment_verified','portfolio_written','company_approval_granted','external_model_invoked','external_sharing_authorized',
 'causal_improvement_verified','business_outcomes_verified','savings_verified'];
const formats={
 compare:['openworkgraph.ai-implementation-evidence-refresh-comparison.v1','comparison_sha256'],
 author:['openworkgraph.ai-implementation-evidence-refresh-authoring.v1','authoring_sha256'],
 review:['openworkgraph.ai-implementation-evidence-refresh-revision.v1','revision_sha256']
};
const states=['only_in_original_selection','only_in_fresh_selection','ambiguous_repeated_reference',
 'unique_reference_same_observed_payload','unique_reference_changed_observed_payload'];
function need(v,m){if(!v)throw Error(m);}
export async function exactSourceText(file,max=MAX_REQUEST){
 need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=max&&typeof file.arrayBuffer==='function','Choose a bounded exact JSON file.');
 const raw=await file.arrayBuffer();need(raw.byteLength===file.size,'Selected file changed.');
 const s=decoder.decode(raw);need(bytes(s)===file.size,'Selected UTF-8 bytes could not be preserved.');return s;
}
export function checkPacketPreview(p,sourceCount,max){
 need(p?.format==='openworkgraph.ai-implementation-packet-preview.v1'&&HEX.test(p.packet_sha256)&&
  p.execution_authorized===false&&p.external_sharing_authorized===false&&p.external_model_invoked===false&&
  p.source_count===sourceCount&&p.max_packet_bytes===max&&Number.isSafeInteger(p.packet_bytes)&&p.packet_bytes>0&&p.packet_bytes<=max&&
  typeof p.packet_json==='string'&&bytes(p.packet_json)===p.packet_bytes&&Number.isSafeInteger(p.event_count)&&p.event_count>0,
  'Unexpected fresh evidence packet preview.');
 const q=JSON.parse(p.packet_json);need(q.format==='openworkgraph.ai-implementation-evidence.v1'&&q.packet_sha256===p.packet_sha256&&
  q.execution_authorized===false&&q.event_count===p.event_count&&Array.isArray(q.bundles)&&q.bundles.length===sourceCount&&
  Array.isArray(q.coverage_gaps)&&q.coverage_gaps.length===p.coverage_gap_count,'Unexpected fresh packet contents.');
 return p;
}
export function inspectRefreshResult(response,operation,basis){
 const [format,pin]=formats[operation]??[];
 need(format&&response?.format==='openworkgraph.ai-implementation-evidence-refresh-result.v1'&&response.operation===operation&&
  response.original_packet_sha256===basis.original_packet_sha256&&response.fresh_packet_sha256===basis.fresh_packet_sha256&&
  response.execution_authorized===false&&response.external_sharing_authorized===false&&response.external_model_invoked===false&&
  response.portfolio_written===false&&HEX.test(response.artifact_sha256)&&typeof response.artifact_json==='string'&&
  bytes(response.artifact_json)<=MAX_ARTIFACT,'Unexpected local evidence refresh response.');
 const v=JSON.parse(response.artifact_json);
 need(v?.format===format&&v[pin]===response.artifact_sha256&&v.original_packet_sha256===basis.original_packet_sha256&&
  v.original_proposal_sha256===basis.original_proposal_sha256&&v.fresh_packet_sha256===basis.fresh_packet_sha256&&
  fields.every(k=>v[k]===false)&&v.human_review_required===true,'Fresh evidence artifact lineage or authority differs.');
 if(operation==='compare'){
  need(v.fresh_max_bytes===basis.fresh_max_bytes&&v.all_selected_occurrences_included===true&&
   v.packet_local_citations_not_interchangeable===true&&v.automatic_reference_translation_performed===false&&
   Array.isArray(v.event_rows)&&v.event_rows.length<=8000&&Array.isArray(v.run_rows)&&v.run_rows.length<=400&&
   Array.isArray(v.bundle_rows)&&v.bundle_rows.length<=16&&Array.isArray(v.original_proposal_citation_rows)&&v.original_proposal_citation_rows.length<=4000,
   'Unexpected selected comparison inventory.');
  for(const row of v.event_rows)need(states.includes(row.state)&&Array.isArray(row.original_occurrences)&&Array.isArray(row.fresh_occurrences),
   'Unknown comparison event state.');
  need(v.event_rows.reduce((n,r)=>n+r.original_occurrences.length,0)===v.original_coverage.selected_event_occurrence_count&&
   v.event_rows.reduce((n,r)=>n+r.fresh_occurrences.length,0)===v.fresh_coverage.selected_event_occurrence_count,
   'Comparison event denominator differs.');
 }else if(operation==='author'){
  need(v.comparison_sha256===basis.expected_comparison_sha256&&v.fresh_evidence_is_only_observed_event_citation_source===true&&
   v.original_evidence_included_by_explicit_selection===basis.include_original_evidence&&
   v.automatic_reference_translation_performed===false&&typeof v.fresh_evidence_json==='string'&&
   bytes(v.fresh_evidence_json)===v.fresh_evidence_utf8_bytes&&typeof v.original_proposal_json==='string'&&
   bytes(v.original_proposal_json)===v.original_proposal_utf8_bytes,'Unexpected fresh authoring basis.');
  need(basis.include_original_evidence?typeof v.original_evidence_json==='string'&&bytes(v.original_evidence_json)===v.original_evidence_utf8_bytes:
   v.original_evidence_json===null&&v.original_evidence_utf8_bytes===0,'Original evidence sharing scope differs.');
  need(JSON.parse(v.fresh_evidence_json).packet_sha256===basis.fresh_packet_sha256&&
   JSON.parse(v.original_proposal_json).packet_sha256===basis.original_packet_sha256,'Authoring packet contents differ.');
 }else{
  need(v.comparison_sha256===basis.expected_comparison_sha256&&v.authoring_sha256===basis.expected_authoring_sha256&&
   v.review_status==='structural_review_only'&&v.fresh_ordinary_review_required===true&&
   v.automatic_old_citation_reuse_performed===false&&HEX.test(v.fresh_proposal_sha256)&&HEX.test(v.fresh_structural_preview_sha256)&&
   Array.isArray(v.fresh_citation_rows)&&v.fresh_citation_rows.length===v.fresh_cited_event_count&&
   Array.isArray(v.removed_questions)&&Array.isArray(v.removed_approval_requirements)&&Array.isArray(v.changed_non_citation_design_fields),
   'Unexpected returned fresh revision review.');
  const p=response.fresh_structural_preview;
  need(p?.format==='openworkgraph.ai-opportunity-handoff.v1'&&p.preview_sha256===v.fresh_structural_preview_sha256&&
   p.lineage?.packet_sha256===basis.fresh_packet_sha256&&p.lineage?.proposal_sha256===v.fresh_proposal_sha256&&
   p.review?.status==='structural_review_only'&&p.review?.semantic_correctness_verified===false&&p.execution_authorized===false&&
   p.state_on_create==='idea'&&p.assessment_on_create===null,'Unexpected fresh structural preview.');
  checkPacketPreview(response.fresh_packet_preview,basis.fresh_sources.length,basis.fresh_max_bytes);
 }
 return v;
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=text=>{const n=el('button',text);n.type='button';return n;};
const field=(label,control)=>{const n=el('label',label+' ');n.style.display='block';n.style.margin='0.5rem 0';n.append(control);return n;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
const file=multiple=>{const n=el('input');n.type='file';n.accept='.json,application/json';n.multiple=!!multiple;return n;};
const words=x=>String(x??'Unknown').replaceAll('_',' ');
function select(options,value){
 const n=el('select');for(const [v,label] of options){const o=el('option',label);o.value=v;n.append(o);}
 if(value!==undefined)n.value=value;return n;
}
function table(headers,rows){
 const t=el('table');t.style.width='100%';t.style.overflowWrap='anywhere';
 const h=el('thead'),hr=el('tr');for(const x of headers){const n=el('th',x);n.scope='col';hr.append(n);}h.append(hr);t.append(h);
 const b=el('tbody');for(const row of rows){const tr=el('tr');for(const x of row)tr.append(el('td',x));b.append(tr);}t.append(b);return t;
}
function pageTable(host,items,headers,project){
 let page=0,rows=items;
 const previous=button('Previous selected evidence page'),next=button('Next selected evidence page'),content=el('div'),count=el('p');
 function draw(){
  const pages=Math.max(1,Math.ceil(rows.length/25));page=Math.min(page,pages-1);
  previous.disabled=page===0;next.disabled=page>=pages-1;count.textContent=rows.length+' groups; page '+(page+1)+' / '+pages;
  content.replaceChildren(table(headers,rows.slice(page*25,(page+1)*25).map(project)));
 }
 previous.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};host.append(count,previous,next,content);draw();
 return v=>{rows=v;page=0;draw();};
}
export function mountEvidenceRefresh(host,{getState,post,download,onSelect,onRestoreOriginal,checkpointModule}){
 const root=el('details');root.id='owgImplementationEvidenceRefresh';root.append(el('summary','Revise with newly observed human-work evidence'));
 const source=file(true),budget=select([['131072','128 KiB'],['524288','512 KiB'],['2097152','2 MiB'],['8388608','8 MiB']],'524288'),
  order=el('ol'),prepareConsent=check(),prepare=button('Prepare fresh evidence packet locally'),saveFresh=button('Download fresh evidence packet'),
  compareConsent=check(),compare=button('Compare exact original and fresh selected evidence'),saveCompare=button('Download exact evidence comparison'),
  includeOld=check(),authorConsent=check(),author=button('Prepare fresh evidence revision authoring handoff'),saveAuthor=button('Download fresh evidence revision handoff'),
  returned=file(false),reviewConsent=check(),review=button('Structurally review returned fresh evidence proposal'),saveReview=button('Download fresh proposal structural comparison'),
  removedConsent=check(),useConsent=check(),use=button('Use fresh evidence and returned proposal for ordinary review'),
  msg=el('p','Prepare and structurally review the exact original proposal first.'),
  checkpointConsent=check(),saveCheckpoint=button('Download private fresh revision checkpoint'),checkpointFile=file(false),
  checkpointPin=el('input'),restoreConsent=check(),restoreCheckpoint=button('Restore private fresh revision checkpoint'),
  preparedHost=el('div'),comparisonHost=el('div'),authorHost=el('div'),reviewHost=el('div');
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 checkpointPin.maxLength=64;checkpointPin.placeholder='Independent checkpoint SHA-256';
 let packet=null,basis=null,files=[],fresh=null,freshTexts=null,comparison=null,authored=null,revision=null,revisionRaw=null,
  revisionPacket=null,epoch=0,busy=false,disposed=false,pending=null;
 const alive=()=>!disposed&&root.isConnected;
 const valid=()=>alive()&&getState().packet===packet&&getState().reviewed===basis&&!getState().busy;
 function invalidateReview(){
  revision=null;revisionRaw=null;revisionPacket=null;reviewConsent.checked=removedConsent.checked=useConsent.checked=checkpointConsent.checked=false;reviewHost.replaceChildren();
 }
 function invalidateAuthor(){
  authored=null;authorConsent.checked=false;authorHost.replaceChildren();returned.value='';invalidateReview();
 }
 function invalidateComparison(){comparison=null;compareConsent.checked=false;comparisonHost.replaceChildren();invalidateAuthor();}
 function invalidateFresh(){
  epoch++;fresh=null;freshTexts=null;prepareConsent.checked=false;preparedHost.replaceChildren();invalidateComparison();
 }
 function reset(){files=[];source.value='';includeOld.checked=false;invalidateFresh();drawOrder();}
 function drawOrder(){
  order.replaceChildren();
  files.forEach((f,i)=>{
   const row=el('li',String(f.name).slice(0,240)+' · '+f.size+' bytes '),up=button('Move fresh evidence earlier'),down=button('Move fresh evidence later'),remove=button('Remove fresh evidence file');
   up.setAttribute('aria-label','Move fresh evidence file '+(i+1)+' earlier');down.setAttribute('aria-label','Move fresh evidence file '+(i+1)+' later');
   remove.setAttribute('aria-label','Remove fresh evidence file '+(i+1));
   up.disabled=busy||i===0;down.disabled=busy||i===files.length-1;remove.disabled=busy;
   up.dataset.move='earlier';down.dataset.move='later';remove.dataset.move='remove';
   const move=d=>{if(busy)return;[files[i],files[i+d]]=[files[i+d],files[i]];invalidateFresh();drawOrder();refresh();};
   up.onclick=()=>move(-1);down.onclick=()=>move(1);remove.onclick=()=>{if(busy)return;files=files.filter((_,j)=>j!==i);source.value='';invalidateFresh();drawOrder();refresh();};
   row.append(up,down,remove);order.append(row);
  });
 }
 function refresh(){
  if(!alive())return;
  const s=getState();
  if(packet!==s.packet||basis!==s.reviewed){
   packet=s.packet;basis=s.reviewed;reset();
   if(pending&&packet===pending.originalPacket){
    const x=pending.checkpoint.inputs;
    if(basis&&basis.pin===x.original_preview_sha256&&basis.packetPin===x.original_packet_sha256&&basis.proposalPin===x.original_proposal_sha256){
     const v=pending;pending=null;restoreFresh(v);
    }else if(basis){pending=null;msg.textContent='Original review differs. Private fresh revision restore cancelled.';}
    else msg.textContent='Original inputs restored. Review the exact original proposal again to resume the fresh revision.';
   }else{pending=null;msg.textContent='Original evidence or proposal changed. Select fresh evidence again.';}
  }
  const ready=valid()&&!busy&&!!packet&&!!basis&&packet.packet_sha256===basis.packetPin&&HEX.test(basis.proposalPin);
  source.disabled=budget.disabled=!ready;prepareConsent.disabled=!ready;
  prepare.disabled=!ready||!prepareConsent.checked||!files.length||files.length>8||files.reduce((n,f)=>n+f.size,0)>MAX_REQUEST;
  saveFresh.disabled=!ready||!fresh;
  compareConsent.disabled=!ready||!fresh;compare.disabled=!ready||!fresh||!compareConsent.checked;
  saveCompare.disabled=!ready||!comparison;
  includeOld.disabled=authorConsent.disabled=!ready||!comparison;author.disabled=!ready||!comparison||!authorConsent.checked;
  saveAuthor.disabled=!ready||!authored;returned.disabled=reviewConsent.disabled=!ready||!authored;
  review.disabled=!ready||!authored||!returned.files?.[0]||!reviewConsent.checked;
  saveReview.disabled=!ready||!revision;
  removedConsent.disabled=!ready||!revision;useConsent.disabled=!ready||!revision;
  use.disabled=!ready||!revision||!revisionRaw||!revisionPacket||!useConsent.checked||
   ((revision.value.removed_questions.length>0||revision.value.removed_approval_requirements.length>0)&&!removedConsent.checked)||
   typeof onSelect!=='function';
  checkpointConsent.disabled=!ready||!comparison||!checkpointModule;
  saveCheckpoint.disabled=checkpointConsent.disabled||!checkpointConsent.checked;
  checkpointFile.disabled=checkpointPin.disabled=restoreConsent.disabled=busy||s.busy||!checkpointModule||typeof onRestoreOriginal!=='function';
  restoreCheckpoint.disabled=restoreConsent.disabled||!checkpointFile.files?.[0]||!HEX.test(checkpointPin.value.trim())||!restoreConsent.checked;
  for(const [i,row] of [...order.children].entries())for(const b of row.querySelectorAll('button')){
   b.disabled=!ready||(b.dataset.move==='earlier'&&i===0)||(b.dataset.move==='later'&&i===files.length-1);
  }
 }
 source.onchange=()=>{if(busy)return;files=Array.from(source.files??[]);invalidateFresh();drawOrder();refresh();};
 budget.onchange=()=>{invalidateFresh();refresh();};
 prepareConsent.onchange=compareConsent.onchange=authorConsent.onchange=reviewConsent.onchange=removedConsent.onchange=useConsent.onchange=refresh;
 includeOld.onchange=()=>{epoch++;invalidateAuthor();refresh();};
 returned.onchange=()=>{epoch++;invalidateReview();refresh();};
 checkpointConsent.onchange=restoreConsent.onchange=refresh;
 checkpointFile.onchange=checkpointPin.oninput=()=>{restoreConsent.checked=false;refresh();};
 function baseRequest(){
  const b=basis;
  need(b?.draft&&Array.isArray(b.draft.sources)&&b.draft.sources.length>=1&&b.draft.sources.length<=8&&
   typeof b.draft.proposal==='string'&&bytes(b.draft.proposal)<=MAX_PROPOSAL,'Exact original reviewed proposal unavailable.');
  need(fresh&&freshTexts&&fresh.packet_sha256!==b.packetPin,'Fresh packet must differ from the original.');
  const payload={original_sources:b.draft.sources.slice(),original_proposal_json:b.draft.proposal,
   original_packet_sha256:b.packetPin,original_proposal_sha256:b.proposalPin,
   fresh_sources:freshTexts.slice(),fresh_packet_sha256:fresh.packet_sha256,fresh_max_bytes:fresh.max_packet_bytes,confirmed:true};
  return payload;
 }
 async function request(url,payload){
  need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Combined original/fresh request exceeds 8 MiB. Narrow the selected evidence.');
  return post('/v1/ai-opportunity-handoff/'+url,payload);
 }
 function save(name,raw){download(name,'application/json',raw);}
 prepare.onclick=async()=>{
  if(prepare.disabled)return;
  const rev=epoch,selected=files.slice(),max=Number(budget.value);busy=true;fresh=null;freshTexts=null;invalidateComparison();refresh();
  try{
   const texts=await Promise.all(selected.map(f=>exactSourceText(f)));
   need(valid()&&epoch===rev&&prepareConsent.checked,'Fresh source selection changed.');
   const p=checkPacketPreview(await request('prepare-packet',{sources:texts,max_bytes:max}),texts.length,max);
   if(!valid()||epoch!==rev||!prepareConsent.checked)return;
   need(p.packet_sha256!==basis.packetPin,'Fresh packet is identical to the original.');
   fresh=p;freshTexts=texts;
   preparedHost.replaceChildren(el('p',p.event_count+' fresh selected event occurrences; '+p.coverage_gap_count+' coverage gaps; packet SHA-256 '+p.packet_sha256+'.'));
   msg.textContent='Fresh evidence packet prepared locally. No event was silently dropped.';
  }catch(e){if(valid()&&epoch===rev)msg.textContent='Fresh evidence preparation refused. Select a different exact original evidence set within the local budget.';}
  finally{busy=false;prepareConsent.checked=false;drawOrder();refresh();}
 };
 saveFresh.onclick=()=>{if(!saveFresh.disabled)save('owg-fresh-implementation-evidence.json',fresh.packet_json);};
 function drawComparison(v){
  const summary=table(['Selected population','Original','Fresh'],[
   ['Bundles',v.original_coverage.bundle_count,v.fresh_coverage.bundle_count],
   ['Run occurrences',v.original_coverage.selected_run_occurrence_count,v.fresh_coverage.selected_run_occurrence_count],
   ['Event occurrences',v.original_coverage.selected_event_occurrence_count,v.fresh_coverage.selected_event_occurrence_count],
   ['Repeated execution/event pairs',v.original_coverage.repeated_reported_execution_event_pairs,v.fresh_coverage.repeated_reported_execution_event_pairs],
   ...Object.keys(v.original_coverage.coverage_gap_counts).map(k=>[words(k),v.original_coverage.coverage_gap_counts[k],v.fresh_coverage.coverage_gap_counts[k]])
  ]);
  const eventFilter=select([['','All reference groups'],...states.map(k=>[k,words(k)])]),events=el('div'),
   eventPages=pageTable(events,v.event_rows,['Reported execution/event pair','State','Original occurrences','Fresh occurrences','Exact changed observed fields'],
    r=>[r.reported_execution_id+' / '+r.reported_event_id,words(r.state),r.original_occurrences.map(x=>x.ref).join('; '),
     r.fresh_occurrences.map(x=>x.ref).join('; '),r.unique_payload_field_changes?
      [...r.unique_payload_field_changes.only_original_fields.map(x=>'Original only: '+x),...r.unique_payload_field_changes.only_fresh_fields.map(x=>'Fresh only: '+x),
       ...r.unique_payload_field_changes.changed_value_fields.map(x=>'Changed: '+x)].join('; '):'Not compared']);
  eventFilter.onchange=()=>eventPages(v.event_rows.filter(r=>!eventFilter.value||r.state===eventFilter.value));
  const citations=el('div');
  pageTable(citations,v.original_proposal_citation_rows,['Original cited reference','Comparison hint','Fresh candidate references'],
   r=>[r.original_ref,words(r.state),r.fresh_reference_candidates.join('; ')||'None selected']);
  const e=el('details'),c=el('details');e.append(el('summary','Inspect exact selected event reference groups'),field('Filter reference groups',eventFilter),events);
  c.append(el('summary','Inspect original proposal citation comparison hints'),citations);
  comparisonHost.replaceChildren(el('p','Comparison SHA-256: '+v.comparison_sha256+'. Retain independently.'),
   summary,table(['Reference group disposition','Execution groups','Event groups'],
    states.map((k,i)=>[words(k.replace('_observed_payload','')),v.run_state_counts[i<3?k:i===3?'unique_reference_same_selected_run':'unique_reference_changed_selected_run'],v.event_state_counts[k]])),
   e,c,el('p','Repeated references are comparison hints only; no event or business identity is authenticated. Missing selected evidence is not evidence that work stopped.'));
 }
 compare.onclick=async()=>{
  if(compare.disabled)return;const rev=epoch;busy=true;comparison=null;comparisonHost.replaceChildren();invalidateAuthor();refresh();
  try{
   const payload=baseRequest(),response=await request('evidence-refresh-compare',payload),v=inspectRefreshResult(response,'compare',payload);
   if(!valid()||epoch!==rev||!compareConsent.checked)return;
   comparison={value:v,raw:response.artifact_json};drawComparison(v);
   msg.textContent='Exact selected original/fresh populations compared. No semantic drift inferred.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Selected evidence comparison refused. Check original proposal, fresh packet, source bytes and combined budget.';}
  finally{busy=false;compareConsent.checked=false;drawOrder();refresh();}
 };
 saveCompare.onclick=()=>{if(!saveCompare.disabled)save('owg-original-fresh-evidence-comparison.json',comparison.raw);};
 author.onclick=async()=>{
  if(author.disabled)return;const rev=epoch;busy=true;authored=null;authorHost.replaceChildren();invalidateReview();refresh();
  try{
   const payload={...baseRequest(),expected_comparison_sha256:comparison.value.comparison_sha256,include_original_evidence:includeOld.checked};
   const response=await request('evidence-refresh-author',payload),v=inspectRefreshResult(response,'author',payload);
   if(!valid()||epoch!==rev||!authorConsent.checked)return;
   authored={value:v,raw:response.artifact_json,includeOld:payload.include_original_evidence};
   authorHost.replaceChildren(el('p','Authoring SHA-256: '+v.authoring_sha256+'. Fresh evidence '+v.fresh_evidence_utf8_bytes+
    ' bytes; original evidence '+v.original_evidence_utf8_bytes+' bytes. Inspect before authorized sharing.'));
   msg.textContent='Fresh revision authoring handoff prepared. Only exact fresh packet references are valid for the returned proposal.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Fresh authoring refused. Check the original comparison, explicit evidence scope and local byte budget.';}
  finally{busy=false;authorConsent.checked=false;drawOrder();refresh();}
 };
 saveAuthor.onclick=()=>{if(!saveAuthor.disabled)save('owg-fresh-evidence-revision-authoring.json',authored.raw);};
 review.onclick=async()=>{
  if(review.disabled)return;const rev=epoch,f=returned.files[0];busy=true;revision=null;revisionRaw=null;revisionPacket=null;reviewHost.replaceChildren();refresh();
  try{
   const raw=await exactSourceText(f,MAX_PROPOSAL);
   need(valid()&&epoch===rev&&reviewConsent.checked,'Returned fresh proposal changed.');
   const payload={...baseRequest(),expected_comparison_sha256:comparison.value.comparison_sha256,
    expected_authoring_sha256:authored.value.authoring_sha256,include_original_evidence:authored.includeOld,revised_proposal_json:raw};
   const response=await request('evidence-refresh-review',payload),v=inspectRefreshResult(response,'review',payload);
   if(!valid()||epoch!==rev||!reviewConsent.checked||returned.files[0]!==f)return;
   revision={value:v,raw:response.artifact_json};revisionRaw=raw;revisionPacket=response.fresh_packet_preview;
   drawRevision(v);
   msg.textContent='Returned proposal structurally reviewed against the fresh evidence. Review all changes and policy before any later action.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Returned fresh proposal refused. Check exact fresh packet, scoped citations, authoring digest and byte budget.';}
  finally{busy=false;reviewConsent.checked=false;drawOrder();refresh();}
 };
 function drawRevision(v){
  reviewHost.replaceChildren(el('p','Fresh structural comparison SHA-256: '+v.revision_sha256),
    el('p','Changed non-citation design fields: '+(v.changed_non_citation_design_fields.join(', ')||'None; fresh citations still require review.')),
    table(['Textual requirement change','Count'],[['Removed questions',v.removed_questions.length],['Removed approval requirements',v.removed_approval_requirements.length],
     ['Added questions',v.added_questions.length],['Added approval requirements',v.added_approval_requirements.length]]),
    ...v.removed_questions.map(x=>el('p','Removed question: '+x)),
    ...v.removed_approval_requirements.map(x=>el('p','Removed approval requirement: '+x)),
    el('p',v.fresh_cited_event_count+' / '+v.fresh_selected_event_count+' fresh selected events cited. Structural review only.'));
 }
 saveReview.onclick=()=>{if(!saveReview.disabled)save('owg-fresh-evidence-revision-review.json',revision.raw);};
 use.onclick=()=>{
  if(use.disabled||!valid())return;
  const selected={files:files.slice(),texts:freshTexts.slice(),packet:revisionPacket,proposalRaw:revisionRaw,
   expectedProposalSha256:revision.value.fresh_proposal_sha256};
  try{onSelect(selected);}catch(_){msg.textContent='Candidate selection refused. Retain the fresh evidence and returned proposal and import manually.';}
 };
 function restoreFresh(v){
  const x=v.checkpoint.inputs;
  files=x.fresh_sources.map((raw,i)=>new File([raw],'restored-fresh-evidence-'+(i+1)+'.json',{type:'application/json'}));
  freshTexts=x.fresh_sources.slice();fresh=v.freshPacket;budget.value=String(x.fresh_max_bytes);
  comparison=v.comparison;authored=v.authoring;revision=v.revision;
  revisionRaw=x.revision?.revised_proposal_json??null;revisionPacket=revision?fresh:null;
  includeOld.checked=authored?.includeOld===true;
  preparedHost.replaceChildren(el('p',fresh.event_count+' fresh selected event occurrences; '+fresh.coverage_gap_count+' coverage gaps; packet SHA-256 '+fresh.packet_sha256+'.'));
  drawComparison(comparison.value);
  if(authored)authorHost.replaceChildren(el('p','Restored authoring SHA-256: '+authored.value.authoring_sha256+'. Inspect locally before sharing.'));
  if(revision)drawRevision(revision.value);
  prepareConsent.checked=compareConsent.checked=authorConsent.checked=reviewConsent.checked=removedConsent.checked=useConsent.checked=false;
  checkpointConsent.checked=false;drawOrder();
  msg.textContent='Exact fresh revision stages restored after ordinary original review. No approval or final selection confirmation was restored.';
 }
 function checkpointInputs(){
  const b=baseRequest();
  return {original_sources:b.original_sources,original_max_bytes:packet.max_packet_bytes,original_packet_sha256:b.original_packet_sha256,
   original_proposal_json:b.original_proposal_json,original_title:basis.draft.title,original_description:basis.draft.description,
   original_preview_sha256:basis.pin,original_proposal_sha256:b.original_proposal_sha256,fresh_sources:b.fresh_sources,
   fresh_max_bytes:b.fresh_max_bytes,fresh_packet_sha256:b.fresh_packet_sha256,comparison_sha256:comparison.value.comparison_sha256,
   authoring:authored?{include_original_evidence:authored.includeOld,authoring_sha256:authored.value.authoring_sha256}:null,
   revision:revision?{revised_proposal_json:revisionRaw,revision_sha256:revision.value.revision_sha256,fresh_proposal_sha256:revision.value.fresh_proposal_sha256,
    fresh_structural_preview_sha256:revision.value.fresh_structural_preview_sha256}:null};
 }
 saveCheckpoint.onclick=async()=>{
  if(saveCheckpoint.disabled)return;const rev=epoch;busy=true;refresh();
  try{
   const inputs=checkpointInputs(),payload=checkpointModule.checkpointRequest(inputs),response=await request('evidence-refresh-checkpoint',payload);
   const v=checkpointModule.inspectCreatedCheckpoint(response,inputs);
   if(!valid()||epoch!==rev||!checkpointConsent.checked)return;
   save('owg-PRIVATE-fresh-evidence-revision-checkpoint.json',v.raw);
   msg.textContent='Private checkpoint SHA-256: '+v.value.checkpoint_sha256+'. Retain locally and independently; do not send this file to external AI.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Private checkpoint refused. Check exact retained original/fresh stages and local byte budget.';}
  finally{busy=false;checkpointConsent.checked=false;drawOrder();refresh();}
 };
 restoreCheckpoint.onclick=async()=>{
  if(restoreCheckpoint.disabled)return;const rev=epoch,f=checkpointFile.files[0],h=checkpointPin.value.trim(),start=getState();busy=true;refresh();
  try{
   const {raw,payload}=await checkpointModule.restoreRequest(f,h),response=await request('evidence-refresh-restore',payload);
   const v=checkpointModule.inspectRestoredCheckpoint(response,raw,h);
   const now=getState();
   if(!alive()||epoch!==rev||now.busy||now.packet!==start.packet||now.reviewed!==start.reviewed||!restoreConsent.checked||checkpointFile.files[0]!==f||checkpointPin.value.trim()!==h)return;
   // The ordinary editor is replaced only after the server has replayed all
   // retained stages; the original structural review must be requested again.
   onRestoreOriginal(v);
   pending=v;packet=getState().packet;basis=getState().reviewed;
   checkpointFile.value='';checkpointPin.value='';
   msg.textContent='Original inputs restored. Review the exact original proposal again to resume the fresh revision.';
  }catch(_){if(alive())msg.textContent='Private checkpoint restore refused. Existing inputs remain unless explicitly replaced after successful replay.';}
  finally{busy=false;restoreConsent.checked=false;drawOrder();refresh();}
 };
 root.append(el('p','Keep the original reviewed proposal and evidence in the ordinary editor. Choose newly observed evidence from authorized sources. Preparation, comparison and structural review are local; no model, provider or business action is called.'),
  field('Fresh original human-work evidence JSON files',source),order,field('Fresh context byte budget',budget),
  field('I explicitly prepare this ordered fresh evidence selection locally.',prepareConsent),prepare,preparedHost,saveFresh,
  field('I explicitly compare the exact original and fresh selected evidence and reviewed prior proposal.',compareConsent),compare,comparisonHost,saveCompare,
  field('Include the exact original evidence packet as separate historical context (optional).',includeOld),
  field('I explicitly prepare a fresh revision handoff; sharing is separate.',authorConsent),author,authorHost,saveAuthor,
  field('Returned fresh evidence implementation proposal JSON',returned),field('I explicitly request structural review against the exact fresh evidence.',reviewConsent),
  review,reviewHost,saveReview,field('I reviewed removed questions and approval requirements and retained necessary independent review records.',removedConsent),
  field('I explicitly replace the editor inputs with the fresh evidence and returned proposal for ordinary review only.',useConsent),use,
  el('h4','Pause or resume private revision work'),el('p','This private checkpoint contains both original and fresh selected raw files and proposals. Keep it locally, not in an external AI chat.'),
  field('I explicitly retain a private fresh revision checkpoint.',checkpointConsent),saveCheckpoint,
  field('Private fresh revision checkpoint JSON',checkpointFile),field('Independent fresh revision checkpoint SHA-256',checkpointPin),
  field('I explicitly replace the current ordinary editor and fresh revision inputs with this private checkpoint.',restoreConsent),restoreCheckpoint,msg);
 function canAcceptCollection(candidate){
  const s=getState();
  return alive()&&!busy&&!s.busy&&!!s.packet&&!!s.reviewed&&s.packet.packet_sha256===s.reviewed.packetPin&&
   HEX.test(s.reviewed.proposalPin)&&HEX.test(candidate?.packet_sha256)&&candidate.packet_sha256!==s.reviewed.packetPin;
 }
 function acceptCollection({originals,packet:prepared,receipt}){
  need(canAcceptCollection(prepared),'Review an exact ordinary original proposal and choose a different fresh packet first.');
  need(receipt?.format==='openworkgraph.implementation-evidence-collection-result.v1'&&receipt.packet_sha256===prepared.packet_sha256&&
   HEX.test(receipt.selection_sha256)&&receipt.execution_authorized===false&&receipt.external_sharing_authorized===false&&
   receipt.all_selected_canonical_event_occurrences_preserved===true&&receipt.no_silent_sampling_performed===true&&
   Array.isArray(originals)&&originals.length>=1&&originals.length<=8&&
   Array.isArray(receipt.included_window_ids)&&receipt.included_window_ids.length===originals.length&&
   originals.every((o,i)=>o.window_id===receipt.included_window_ids[i]&&typeof o.raw==='string'),
   'Exact selected collection lineage required.');
  const texts=originals.map(o=>o.raw),replacement=originals.map(o=>new File([o.raw],'owg-fresh-'+o.window_id+'.json',{type:'application/json'}));
  need(replacement.reduce((n,f)=>n+f.size,0)<=MAX_REQUEST,'Selected fresh originals exceed local budget.');
  const p=checkPacketPreview(prepared,replacement.length,prepared.max_packet_bytes);
  need(p.event_count===receipt.selected_counts.retained_event_occurrence_count&&
   p.coverage_gap_count===Object.values(receipt.selected_counts.coverage_gap_counts).reduce((a,b)=>a+b,0),
   'Selected fresh collection denominator differs.');
  // Original ordinary basis remains untouched; all prior fresh downstream
  // review state is invalidated before installing the already prepared packet.
  invalidateFresh();source.value='';files=replacement;freshTexts=texts;fresh=p;budget.value=String(p.max_packet_bytes);
  includeOld.checked=false;drawOrder();
  preparedHost.replaceChildren(el('p',p.event_count+' fresh selected event occurrences; '+p.coverage_gap_count+' coverage gaps; packet SHA-256 '+p.packet_sha256+'.'),
   el('p','Selected collection receipt '+receipt.selection_sha256+' · '+receipt.excluded_window_rows.length+' planned windows excluded.'),
   el('p','The ordinary original packet and proposal review remain unchanged. Retain the collection scope limitations and provide its context separately to your authorized AI.'));
  msg.textContent='Selected collection loaded as fresh evidence. Compare against the exact original proposal before revising.';
  root.open=true;refresh();
 }
 host.append(root);refresh();return {refresh,canAcceptCollection,acceptCollection,clear(){disposed=true;epoch++;files=[];freshTexts=null;revisionRaw=null;root.replaceChildren();}};
}
