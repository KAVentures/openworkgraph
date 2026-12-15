/* Explicit occurrence-level review of a structurally reviewed proposal.
 * Raw evidence is shown from the current prepared packet, never auto-graded.
 * Every reviewer declaration remains separate and can be exported for review.
 */
const HEX=/^[a-f0-9]{64}$/,ID=/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/;
const MAX_REQUEST=8*1024*1024,MAX_FEEDBACK=12*1024*1024,MAX_PROPOSAL=1024*1024;
const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const bytes=s=>encoder.encode(s).byteLength;
const sections=['outcome','steps','exceptions','questions','execution_options','approval_requirements'];
const choices={
 outcome:['supported_for_reviewed_design','partially_supported','unsupported','insufficient_evidence','requires_policy_review','requires_revision'],
 questions:['unresolved','answer_recorded_for_independent_review','requires_policy_review','requires_more_evidence','requires_revision'],
 approval_requirements:['retain_as_requirement','requires_policy_review','requires_revision','independent_policy_review_recorded'],
 execution_options:['candidate_for_further_evaluation','requires_tool_review','requires_policy_review','requires_evaluation_redesign','requires_revision','not_selected_for_evaluation']
};
choices.steps=choices.exceptions=choices.outcome;
export const CITATION_DISPOSITIONS=['supports_declared_claim','partial_support','contradicts_declared_claim','not_relevant','insufficient_context','not_examined'];
export const GAP_DISPOSITIONS=['acknowledged_scope_limitation','requires_more_evidence','requires_membership_review'];
export const ADDITIONAL_KINDS=['missing_exception','missing_policy','missing_source','missing_tool_mapping','missing_outcome_verification','missing_evaluation','other'];
export const FOLLOWUP=['retain_for_further_review','obtain_independent_evidence','request_revised_proposal','request_policy_review','reject_candidate'];
const flags=['semantic_correctness_verified','source_authenticity_verified','actual_business_case_identity_verified','source_outcome_verified',
 'reviewer_identity_independently_verified','reviewer_independence_verified','review_record_authenticity_verified','actual_policy_preservation_verified',
 'current_tool_availability_verified','current_tool_permission_verified','actual_population_completeness_verified','execution_authorized',
 'deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'];
const formats={
 inventory:['openworkgraph.implementation-claim-review-inventory.v1','inventory_sha256'],
 freeze:['openworkgraph.implementation-claim-review-plan.v1','plan_sha256'],
 review:['openworkgraph.implementation-claim-review.v1','review_sha256'],
 revalidate:['openworkgraph.implementation-claim-review.v1','review_sha256'],
 feedback:['openworkgraph.implementation-claim-feedback.v1','feedback_sha256'],
 candidate:['openworkgraph.implementation-claim-feedback-candidate.v1','candidate_sha256']
};
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=v=>typeof v==='string'&&HEX.test(v);
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
const arrayEqual=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((x,i)=>x===b[i]);
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
const equal=(a,b)=>canonical(a)===canonical(b);
const by=(rows,id)=>new Map(rows.map(r=>[r[id],r]));
const words=s=>String(s??'').replaceAll('_',' ');
const pinRows=(rows,k)=>Array.isArray(rows)&&rows.every(r=>hex(r?.[k]))&&new Set(rows.map(r=>r[k])).size===rows.length;
function approvedBasis(b){
 need(b?.draft&&Array.isArray(b.draft.sources)&&b.draft.sources.length>=1&&b.draft.sources.length<=8&&
  b.draft.sources.every(s=>typeof s==='string')&&typeof b.draft.proposal==='string'&&bytes(b.draft.proposal)<=MAX_PROPOSAL&&
  hex(b.pin)&&hex(b.packetPin)&&hex(b.proposalPin),'Review exact original proposal first.');
 return b;
}
export function baseRequest(b){
 approvedBasis(b);return {sources:b.draft.sources.slice(),proposal_json:b.draft.proposal,title:b.draft.title,
  description:b.draft.description,expected_preview_sha256:b.pin};
}
function assertNoAuthority(v){
 need(v&&flags.every(k=>v[k]===false)&&v.human_review_required===true,'Unexpected review authority declaration.');
}
export function inspectResponse(response,op,b){
 approvedBasis(b);
 const [format,pin]=formats[op]??[];
 need(format&&response?.format==='openworkgraph.implementation-claim-review-result.v1'&&response.operation===op&&
  response.original_preview_sha256===b.pin&&response.execution_authorized===false&&response.external_sharing_authorized===false&&
  response.portfolio_written===false&&response.knowledge_written===false&&hex(response.artifact_sha256)&&
  typeof response.artifact_json==='string'&&bytes(response.artifact_json)<=(op==='feedback'?MAX_FEEDBACK:MAX_REQUEST),'Unexpected local claim review response.');
 const v=JSON.parse(response.artifact_json);
 assertNoAuthority(v);
 need(v.format===format&&v[pin]===response.artifact_sha256&&v.original_preview_sha256===b.pin&&v.packet_sha256===b.packetPin,
  'Claim review artifact lineage differs.');
 if(op==='feedback'||op==='candidate')need(v.original_proposal_sha256===b.proposalPin,'Original proposal differs.');
 else need(v.proposal_sha256===b.proposalPin,'Original proposal differs.');
 return {value:v,raw:response.artifact_json};
}
export function inspectInventory(v,b){
 const p=JSON.parse(approvedBasis(b).draft.proposal);
 need(v.all_proposal_occurrences_preserved===true&&v.citation_membership_not_semantic_support===true&&v.raw_observed_payloads_included===false&&
  Array.isArray(v.proposal_rows)&&v.proposal_rows.length<=411&&v.proposal_rows.length===v.proposal_row_count&&pinRows(v.proposal_rows,'row_sha256')&&
  Array.isArray(v.citation_rows)&&v.citation_rows.length<=6330&&v.citation_rows.length===v.citation_occurrence_count&&pinRows(v.citation_rows,'citation_sha256')&&
  pinRows(v.coverage_gap_rows,'gap_sha256')&&v.coverage_gap_rows.length===v.coverage_gap_count,'Unexpected exact claim inventory.');
 const expected=sections.flatMap(section=>(section==='outcome'?[p.outcome]:p[section]).map((row_content,row_index)=>({section,row_index,row_content})));
 need(expected.length===v.proposal_rows.length,'Claim occurrence count differs.');
 const citations=by(v.citation_rows,'citation_sha256'),used=new Set();
 for(const [i,row] of v.proposal_rows.entries()){
  const x=expected[i],refs=typeof x.row_content==='object'?x.row_content.evidence_refs:[];
  need(row.section===x.section&&row.row_index===x.row_index&&equal(row.row_content,x.row_content)&&hex(row.row_content_sha256)&&
   row.proposal_sha256===b.proposalPin&&row.semantic_truth_inferred===false&&arrayEqual(row.allowed_dispositions,choices[row.section])&&
   row.citation_count===refs.length&&Array.isArray(row.citation_sha256s)&&row.citation_sha256s.length===refs.length,
   'Proposal row contents or citation inventory differs.');
  for(const [position,key] of row.citation_sha256s.entries()){
   const c=citations.get(key);
   need(c&&!used.has(key)&&c.row_sha256===row.row_sha256&&c.citation_index===position&&c.event_ref===refs[position]&&
    hex(c.payload_sha256)&&hex(c.source_sha256)&&typeof c.run_ref==='string'&&
    typeof c.event_membership_verified==='boolean'&&typeof c.events_truncated==='boolean','Citation occurrence differs.');
   used.add(key);
  }
 }
 need(used.size===citations.size&&new Set(v.citation_rows.map(r=>r.event_ref)).size===v.distinct_cited_event_count,
  'Citation occurrence denominator differs.');
 for(const [i,g] of v.coverage_gap_rows.entries())need(g.packet_sha256===b.packetPin&&g.gap_index===i&&
  ['source_limit_reached','truncated_execution','empty_execution','unverified_membership'].includes(g.kind)&&typeof g.scope==='string','Invalid coverage gap occurrence.');
 return v;
}
export function inspectPlan(v,inv,spec){
 need(v.inventory_sha256===inv.inventory_sha256&&v.no_review_grade_inferred===true&&
  Object.keys(spec).every(k=>v[k]===spec[k])&&arrayEqual(v.proposal_row_sha256s,inv.proposal_rows.map(r=>r.row_sha256))&&
  arrayEqual(v.citation_sha256s,inv.citation_rows.map(r=>r.citation_sha256))&&
  arrayEqual(v.coverage_gap_sha256s,inv.coverage_gap_rows.map(r=>r.gap_sha256)),'Frozen review plan differs.');
 return v;
}
export function declarationTemplate(inv,plan,reviewer=''){
 const blank=(r,k)=>({[k]:r[k],disposition:'',review_record_sha256:'',note:''});
 return {reviewer_id:reviewer,review_record_sha256:'',review_policy_sha256:plan.review_policy_sha256,
  row_dispositions:inv.proposal_rows.map(r=>blank(r,'row_sha256')),
  citation_dispositions:inv.citation_rows.map(r=>blank(r,'citation_sha256')),
  gap_dispositions:inv.coverage_gap_rows.map(r=>blank(r,'gap_sha256')),additional_findings:[],followup:''};
}
function validNote(s,max=2000){return typeof s==='string'&&s.trim().length>0&&s.length<=max&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(s);}
export function normalizeDeclaration(v,inv,plan){
 need(exact(v,['reviewer_id','review_record_sha256','review_policy_sha256','row_dispositions','citation_dispositions','gap_dispositions','additional_findings','followup'])&&
  typeof v.reviewer_id==='string'&&ID.test(v.reviewer_id)&&hex(v.review_record_sha256)&&v.review_policy_sha256===plan.review_policy_sha256&&FOLLOWUP.includes(v.followup),
  'Complete exact reviewer declaration required.');
 function normalize(rows,original,k,allowed){
  need(pinRows(rows,k)&&rows.length===original.length,'Every exact review occurrence required.');
  const m=by(rows,k);
  return original.map(r=>{
   const x=m.get(r[k]);
   need(exact(x,[k,'disposition','review_record_sha256','note'])&&allowed(r).includes(x.disposition)&&hex(x.review_record_sha256)&&validNote(x.note),
    'Missing or invalid exact '+k+' disposition.');
   return {...x};
  });
 }
 const rows=normalize(v.row_dispositions,inv.proposal_rows,'row_sha256',r=>r.allowed_dispositions),
  citations=normalize(v.citation_dispositions,inv.citation_rows,'citation_sha256',()=>CITATION_DISPOSITIONS),
  gaps=normalize(v.gap_dispositions,inv.coverage_gap_rows,'gap_sha256',()=>GAP_DISPOSITIONS),
  known=new Set(inv.proposal_rows.map(r=>r.row_sha256)),citationBy=by(citations,'citation_sha256');
 need(Array.isArray(v.additional_findings)&&v.additional_findings.length<=100,'Invalid additional finding inventory.');
 for(const f of v.additional_findings)need(exact(f,['kind','note','review_record_sha256','related_row_sha256s'])&&ADDITIONAL_KINDS.includes(f.kind)&&
  validNote(f.note)&&hex(f.review_record_sha256)&&Array.isArray(f.related_row_sha256s)&&f.related_row_sha256s.length<=20&&
  f.related_row_sha256s.every(k=>known.has(k))&&new Set(f.related_row_sha256s).size===f.related_row_sha256s.length,'Invalid additional finding.');
 for(const [i,r] of rows.entries()){
  const original=inv.proposal_rows[i],states=original.citation_sha256s.map(k=>citationBy.get(k).disposition);
  if(r.disposition==='supported_for_reviewed_design'&&['observed','inferred'].includes(original.declared_basis))
   need(states.includes('supports_declared_claim')&&!states.includes('not_examined')&&!states.includes('contradicts_declared_claim'),
    'Supported observed/inferred claim must have examined supporting citation and no declared contradiction.');
 }
 return {...v,row_dispositions:rows,citation_dispositions:citations,gap_dispositions:gaps,additional_findings:v.additional_findings.map(x=>({...x}))};
}
export function inspectReview(v,inv,plan,specs){
 need(v.inventory_sha256===inv.inventory_sha256&&v.plan_sha256===plan.plan_sha256&&v.review_policy_sha256===plan.review_policy_sha256&&
  v.reviewer_count===plan.required_reviewer_count&&v.reviewer_count===specs.length&&Array.isArray(v.reviews)&&v.reviews.length===specs.length&&
  v.all_frozen_occurrences_declared===true&&v.missing_reviews_never_inferred===true&&v.reviewer_agreement_not_semantic_truth===true&&
  v.raw_observed_payloads_included===false,'Unexpected complete review lineage.');
 let disagreements=0;
 for(const [i,r] of v.reviews.entries()){
  const spec=normalizeDeclaration(specs[i],inv,plan);
  const x={...r,additional_findings:r.additional_findings.map((f,j)=>{
   need(f.finding_index===j&&hex(f.finding_sha256),'Unexpected additional finding identity.');
   const {finding_index,finding_sha256,...body}=f;return body;
  })};
  need(equal(x,spec),'Reviewer declaration changed.');
 }
 for(const [field,list,key,reviewField] of [['row_comparison',inv.proposal_rows,'row_sha256','row_dispositions'],
  ['citation_comparison',inv.citation_rows,'citation_sha256','citation_dispositions'],['gap_comparison',inv.coverage_gap_rows,'gap_sha256','gap_dispositions']]){
  const rows=v[field],maps=v.reviews.map(r=>by(r[reviewField],key));
  need(pinRows(rows,key)&&rows.length===list.length,'Incomplete review comparison population.');
  for(const [i,r] of rows.entries()){
   const k=list[i][key],expected=v.reviews.map((x,j)=>({reviewer_id:x.reviewer_id,disposition:maps[j].get(k).disposition,
    review_record_sha256:maps[j].get(k).review_record_sha256}));
   const agreement=expected.length===1?'single_declaration':new Set(expected.map(x=>x.disposition)).size===1?'same_disposition':'different_disposition';
   need(r[key]===k&&equal(r.declared_grades,expected)&&r.agreement===agreement,'Review comparison differs from exact declarations.');
   disagreements+=Number(agreement==='different_disposition');
  }
 }
 need(disagreements===v.different_disposition_count,'Disagreement denominator differs.');
 return v;
}
export function inspectFeedback(v,inv,plan,review,include,b){
 need(v.inventory_sha256===inv.inventory_sha256&&v.plan_sha256===plan.plan_sha256&&v.review_sha256===review.review_sha256&&
  v.same_exact_original_packet_required===true&&v.historical_feedback_is_not_policy_or_authorization===true&&
  v.original_evidence_included_by_explicit_selection===include&&equal(v.exact_claim_inventory,inv)&&equal(v.declared_human_review,review)&&
  typeof v.original_proposal_json==='string'&&bytes(v.original_proposal_json)===v.original_proposal_utf8_bytes&&
  equal(JSON.parse(v.original_proposal_json),JSON.parse(b.draft.proposal)),'Feedback differs from exact retained review.');
 need(include?typeof v.original_evidence_json==='string'&&bytes(v.original_evidence_json)===v.original_evidence_utf8_bytes&&
  JSON.parse(v.original_evidence_json).packet_sha256===b.packetPin:v.original_evidence_json===null&&v.original_evidence_utf8_bytes===0,
  'Feedback evidence scope differs.');
 return v;
}
export function inspectCandidate(v,inv,plan,review,feedback,b,raw){
 const p=JSON.parse(raw);
 need(v.inventory_sha256===inv.inventory_sha256&&v.plan_sha256===plan.plan_sha256&&v.review_sha256===review.review_sha256&&
  v.feedback_sha256===feedback.feedback_sha256&&p.packet_sha256===b.packetPin&&hex(v.candidate_proposal_sha256)&&
  v.candidate_proposal_sha256!==b.proposalPin&&hex(v.candidate_preview_sha256)&&hex(v.candidate_inventory_sha256)&&
  v.previous_grades_not_transferred===true&&v.prior_feedback_resolution_verified===false&&v.candidate_ordinary_review_required===true&&
  v.candidate_human_review_required===true&&v.structural_review?.status==='structural_review_only'&&
  v.structural_review.packet_sha256===b.packetPin&&v.structural_review.proposal_sha256===v.candidate_proposal_sha256&&
  v.structural_review.semantic_correctness_verified===false&&v.structural_review.execution_authorized===false&&
  Array.isArray(v.removed_questions)&&Array.isArray(v.removed_approval_requirements),'Unexpected returned feedback candidate.');
 return v;
}
async function readFile(file,max=MAX_REQUEST){
 need(file&&file.size>0&&file.size<=max,'Choose bounded exact JSON document.');
 const b=await file.arrayBuffer();need(b.byteLength===file.size,'Selected file changed.');
 const s=decoder.decode(b);need(bytes(s)===file.size,'Selected UTF-8 bytes could not be preserved.');return s;
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';l.append(n);return l;};
const input=(max,placeholder='')=>{const n=el('input');n.maxLength=max;n.placeholder=placeholder;return n;};
const area=(max,placeholder='')=>{const n=el('textarea');n.maxLength=max;n.rows=3;n.style.width='100%';n.placeholder=placeholder;return n;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
const file=()=>{const n=el('input');n.type='file';n.accept='.json,application/json';return n;};
function select(values,initial=''){
 const n=el('select');for(const [v,t] of values){const o=el('option',t);o.value=v;n.append(o);}n.value=initial;return n;
}
function pre(v){const n=el('pre',typeof v==='string'?v:JSON.stringify(v,null,2));n.style.whiteSpace='pre-wrap';n.style.overflowWrap='anywhere';return n;}
function details(label,body){const n=el('details');n.append(el('summary',label),body);return n;}
function table(headers,rows){
 const t=el('table');t.style.width='100%';t.style.overflowWrap='anywhere';
 const h=el('thead'),hr=el('tr');for(const x of headers){const n=el('th',x);n.scope='col';hr.append(n);}h.append(hr);t.append(h);
 const body=el('tbody');for(const row of rows){const tr=el('tr');for(const x of row)tr.append(el('td',x));body.append(tr);}t.append(body);return t;
}
function exactEvidence(b,packet){
 if(packet?.packet_sha256!==b.packetPin)return new Map();
 const q=JSON.parse(packet.packet_json);
 need(q.packet_sha256===b.packetPin&&Array.isArray(q.bundles),'Prepared packet differs from reviewed proposal.');
 const result=new Map();
 for(const bundle of q.bundles)for(const run of bundle.runs)for(const event of run.events){
  need(!result.has(event.ref)&&result.size<4000,'Unexpected prepared event membership.');
  result.set(event.ref,event.untrusted_observed_data);
 }
 need(result.size===q.event_count,'Prepared event population differs.');return result;
}
export function mountClaimReview(host,{getState,post,download,onSelect}){
 const root=el('details');root.id='owgImplementationClaimReview';root.append(el('summary','Review every proposal claim and cited evidence'));
 const msg=el('p','Review an exact ordinary proposal first. No semantic grade is generated by OWG.');
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 const load=button('Load exact claim review inventory'),saveInv=button('Download exact claim review inventory'),invHost=el('div'),
  primary=input(96,'Opaque primary reviewer label'),policy=input(64,'Independent review policy SHA-256'),
  scope=area(1000,'Declared review purpose and boundaries'),reviewerCount=select([['1','One declared reviewer'],['2','Two declared reviewers']],'1'),
  freezeConsent=check(),freeze=button('Freeze exact claim review plan'),savePlan=button('Download frozen claim review plan'),
  planFile=file(),planPin=input(64,'Independent frozen plan SHA-256'),planConsent=check(),restorePlan=button('Restore exact frozen claim review plan'),
  editorHost=el('div'),reviewConsent=check(),makeReview=button('Record complete claim review'),reviewHost=el('div'),
  saveReview=button('Download complete claim review'),reviewFile=file(),reviewPin=input(64,'Independent complete review SHA-256'),
  restoreReviewConsent=check(),restoreReview=button('Revalidate exact complete claim review'),
  include=check(),feedbackConsent=check(),makeFeedback=button('Prepare exact claim review feedback for external AI'),
  saveFeedback=button('Download claim review revision feedback'),feedbackHost=el('div'),
  candidateFile=file(),candidateConsent=check(),candidateReview=button('Structurally review returned feedback candidate'),
  saveCandidate=button('Download returned candidate structural comparison'),candidateHost=el('div'),
  removedConsent=check(),selectConsent=check(),chooseCandidate=button('Use returned feedback candidate for ordinary proposal review');
 let basis=null,packet=null,inv=null,plan=null,review=null,feedback=null,candidate=null,candidateRaw=null,epoch=0,busy=false,disposed=false,
  drafts=[],activeReviewer=0,kind='row_dispositions',page=0,filter='',onlyIncomplete=false,editorTicket=0;
 const alive=()=>!disposed&&root.isConnected;
 const valid=()=>alive()&&getState().reviewed===basis&&!getState().busy;
 const artifact=(x,k)=>x?.value?.[k];
 const save=(name,x)=>download(name,'application/json',x.raw);
 function invalidateCandidate(){candidate=null;candidateRaw=null;candidateConsent.checked=removedConsent.checked=selectConsent.checked=false;candidateHost.replaceChildren();}
 function invalidateFeedback(){feedback=null;feedbackConsent.checked=false;feedbackHost.replaceChildren();candidateFile.value='';invalidateCandidate();}
 function invalidateReview(){review=null;reviewConsent.checked=false;reviewHost.replaceChildren();invalidateFeedback();}
 function invalidatePlan(){
  plan=null;drafts=[];activeReviewer=0;kind='row_dispositions';page=0;editorTicket++;editorHost.replaceChildren();
  freezeConsent.checked=false;invalidateReview();
 }
 function reset(){
  inv=null;invHost.replaceChildren();primary.value=policy.value=scope.value='';reviewerCount.value='1';
  planFile.value=planPin.value=reviewFile.value=reviewPin.value='';include.checked=planConsent.checked=restoreReviewConsent.checked=false;
  invalidatePlan();
 }
 function refresh(){
  if(!alive())return;
  const s=getState();
  if(s.reviewed!==basis){basis=s.reviewed;packet=s.packet;epoch++;reset();msg.textContent='Original proposal changed. Start a new exact claim review.';}
  else if(packet!==s.packet){packet=s.packet;editorTicket++;if(plan)drawEditor();}
  const ready=valid()&&!busy&&!!basis;
  load.disabled=!ready;saveInv.disabled=!ready||!inv;
  primary.disabled=policy.disabled=scope.disabled=reviewerCount.disabled=!ready||!inv;
  freezeConsent.disabled=!ready||!inv;freeze.disabled=freezeConsent.disabled||!ID.test(primary.value.trim())||!hex(policy.value.trim())||
   !validNote(scope.value,1000)||!freezeConsent.checked;
  savePlan.disabled=!ready||!plan;
  planFile.disabled=planPin.disabled=planConsent.disabled=!ready||!inv;
  restorePlan.disabled=planConsent.disabled||!planFile.files?.[0]||!hex(planPin.value.trim())||!planConsent.checked;
  for(const n of editorHost.querySelectorAll('input,textarea,select,button'))n.disabled=!ready||n.dataset.disabled==='true';
  reviewConsent.disabled=!ready||!plan;
  makeReview.disabled=reviewConsent.disabled||!reviewConsent.checked||!complete();
  saveReview.disabled=!ready||!review;reviewFile.disabled=reviewPin.disabled=restoreReviewConsent.disabled=!ready||!plan;
  restoreReview.disabled=restoreReviewConsent.disabled||!reviewFile.files?.[0]||!hex(reviewPin.value.trim())||!restoreReviewConsent.checked;
  include.disabled=feedbackConsent.disabled=!ready||!review;
  makeFeedback.disabled=feedbackConsent.disabled||!feedbackConsent.checked;
  saveFeedback.disabled=!ready||!feedback;candidateFile.disabled=candidateConsent.disabled=!ready||!feedback;
  candidateReview.disabled=candidateConsent.disabled||!candidateFile.files?.[0]||!candidateConsent.checked;
  saveCandidate.disabled=!ready||!candidate;removedConsent.disabled=selectConsent.disabled=!ready||!candidate;
  chooseCandidate.disabled=!ready||!candidate||!candidateRaw||!selectConsent.checked||typeof onSelect!=='function'||
   ((candidate?.value.removed_questions.length||candidate?.value.removed_approval_requirements.length)&&!removedConsent.checked);
 }
 async function request(op,payload,b=basis){
  need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Original evidence and declarations exceed the local 8 MiB request budget.');
  return inspectResponse(await post('/v1/ai-opportunity-handoff/claim-review-'+op,payload),op,b);
 }
 const invPayload=()=>({...baseRequest(basis),expected_inventory_sha256:artifact(inv,'inventory_sha256')});
 const planPayload=()=>({...invPayload(),plan_json:plan.raw,expected_plan_sha256:artifact(plan,'plan_sha256')});
 const reviewPayload=()=>({...planPayload(),review_json:review.raw,expected_review_sha256:artifact(review,'review_sha256')});
 function editedPlan(){epoch++;invalidatePlan();refresh();}
 primary.oninput=policy.oninput=scope.oninput=reviewerCount.onchange=editedPlan;
 freezeConsent.onchange=planConsent.onchange=reviewConsent.onchange=restoreReviewConsent.onchange=feedbackConsent.onchange=candidateConsent.onchange=removedConsent.onchange=selectConsent.onchange=refresh;
 planFile.onchange=planPin.oninput=()=>{planConsent.checked=false;refresh();};
 reviewFile.onchange=reviewPin.oninput=()=>{restoreReviewConsent.checked=false;refresh();};
 include.onchange=()=>{epoch++;invalidateFeedback();refresh();};
 candidateFile.onchange=()=>{epoch++;invalidateCandidate();refresh();};
 function drawInventory(v){
  invHost.replaceChildren(el('p',v.proposal_row_count+' exact proposal occurrences, '+v.citation_occurrence_count+' citation occurrences, '+
   v.distinct_cited_event_count+' distinct cited events of '+v.selected_event_count+' selected; '+v.coverage_gap_count+' coverage gaps.'),
   el('p','Inventory SHA-256: '+v.inventory_sha256),table(['Section','Occurrences'],sections.map(k=>[words(k),v.section_counts[k]])));
 }
 load.onclick=async()=>{
  if(load.disabled)return;const b=basis,rev=++epoch;busy=true;inv=null;invalidatePlan();refresh();
  try{
   const x=await request('inventory',baseRequest(b),b);inspectInventory(x.value,b);
   if(!valid()||epoch!==rev)return;
   inv=x;drawInventory(x.value);msg.textContent='Exact proposal and citation occurrence inventory loaded.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Claim inventory refused. Review the exact ordinary proposal again.';}
  finally{busy=false;refresh();}
 };
 saveInv.onclick=()=>{if(!saveInv.disabled)save('owg-claim-review-inventory.json',inv);};
 function setPlan(x){
  plan=x;const p=x.value;primary.value=p.reviewer_id;policy.value=p.review_policy_sha256;scope.value=p.declared_review_scope;
  reviewerCount.value=String(p.required_reviewer_count);drafts=Array.from({length:p.required_reviewer_count},(_,i)=>declarationTemplate(inv.value,p,i===0?p.reviewer_id:''));
  activeReviewer=0;kind='row_dispositions';page=0;filter='';onlyIncomplete=false;drawEditor();
 }
 freeze.onclick=async()=>{
  if(freeze.disabled)return;const b=basis,rev=++epoch;busy=true;invalidateReview();refresh();
  try{
   const spec={reviewer_id:primary.value.trim(),review_policy_sha256:policy.value.trim(),declared_review_scope:scope.value,required_reviewer_count:Number(reviewerCount.value)};
   const x=await request('freeze',{...invPayload(),plan_spec:spec,confirmed:true},b);inspectPlan(x.value,inv.value,spec);
   if(!valid()||epoch!==rev||!freezeConsent.checked)return;
   setPlan(x);msg.textContent='Frozen review plan SHA-256: '+x.value.plan_sha256+'. Keep independently.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Exact claim review plan refused.';}
  finally{busy=false;freezeConsent.checked=false;refresh();}
 };
 savePlan.onclick=()=>{if(!savePlan.disabled)save('owg-frozen-claim-review-plan.json',plan);};
 restorePlan.onclick=async()=>{
  if(restorePlan.disabled)return;const b=basis,rev=++epoch,f=planFile.files[0],h=planPin.value.trim();busy=true;refresh();
  try{
   const raw=await readFile(f),v=JSON.parse(raw);need(v?.format===formats.freeze[0]&&v.plan_sha256===h,'Wrong retained plan.');
   const spec=Object.fromEntries(['reviewer_id','review_policy_sha256','declared_review_scope','required_reviewer_count'].map(k=>[k,v[k]]));
   const x=await request('freeze',{...invPayload(),plan_spec:spec,confirmed:true},b);inspectPlan(x.value,inv.value,spec);
   need(equal(x.value,v)&&x.value.plan_sha256===h,'Original frozen plan changed.');
   if(!valid()||epoch!==rev||!planConsent.checked||planFile.files[0]!==f||planPin.value.trim()!==h)return;
   invalidateReview();setPlan(x);msg.textContent='Exact frozen plan restored; no grades or confirmation restored.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Frozen plan restore refused. Check original independently retained digest.';}
  finally{busy=false;planConsent.checked=false;refresh();}
 };
 function complete(){
  try{
   if(!plan||drafts.length!==plan.value.required_reviewer_count)return false;
   const d=drafts.map(x=>normalizeDeclaration(x,inv.value,plan.value));
   return d[0].reviewer_id===plan.value.reviewer_id&&new Set(d.map(x=>x.reviewer_id)).size===d.length&&
    new Set(d.map(x=>x.review_record_sha256)).size===d.length;
  }catch{return false;}
 }
 function changeDraft(){epoch++;invalidateReview();refresh();}
 function itemKind(){
  return kind==='row_dispositions'?['proposal_rows','row_sha256']:kind==='citation_dispositions'?['citation_rows','citation_sha256']:['coverage_gap_rows','gap_sha256'];
 }
 function completeRow(r){return !!r.disposition&&hex(r.review_record_sha256)&&validNote(r.note);}
 function drawEditor(){
  editorHost.replaceChildren();if(!plan)return;
  const d=drafts[activeReviewer],v=inv.value,local=++editorTicket;
  const who=select(drafts.map((x,i)=>[String(i),'Reviewer '+(i+1)+(x.reviewer_id?' · '+x.reviewer_id:'')]),String(activeReviewer)),
   reviewer=input(96,'Opaque reviewer label'),record=input(64,'Independent overall review SHA-256'),follow=select([['','Choose follow-up'],...FOLLOWUP.map(x=>[x,words(x)])],d.followup),
   group=select([['row_dispositions','Proposal occurrences'],['citation_dispositions','Citation occurrences'],['gap_dispositions','Coverage gaps']],kind),
   search=input(200,'Filter occurrence or reference'),missing=check(),prev=button('Previous review page'),next=button('Next review page'),
   pageHost=el('div'),count=el('p'),exportDraft=button('Download this reviewer declaration draft'),importFile=file(),importDraft=button('Import complete reviewer declaration'),
   findingHost=el('div'),addFinding=button('Add missing requirement or evidence finding');
  reviewer.value=d.reviewer_id;record.value=d.review_record_sha256;search.value=filter;missing.checked=onlyIncomplete;
  if(activeReviewer===0){reviewer.dataset.disabled='true';reviewer.disabled=true;}
  who.onchange=()=>{activeReviewer=Number(who.value);page=0;filter='';onlyIncomplete=false;drawEditor();refresh();};
  reviewer.oninput=()=>{d.reviewer_id=reviewer.value.trim();changeDraft();};record.oninput=()=>{d.review_record_sha256=record.value.trim();changeDraft();};
  follow.onchange=()=>{d.followup=follow.value;changeDraft();};
  group.onchange=()=>{kind=group.value;page=0;filter='';onlyIncomplete=false;drawEditor();refresh();};
  search.oninput=()=>{filter=search.value;page=0;drawPage();refresh();};missing.onchange=()=>{onlyIncomplete=missing.checked;page=0;drawPage();refresh();};
  prev.onclick=()=>{page--;drawPage();refresh();};next.onclick=()=>{page++;drawPage();refresh();};
  function updateCount(){
   const [list,key]=itemKind(),rows=v[list],m=by(d[kind],key);
   count.textContent=rows.filter(x=>completeRow(m.get(x[key]))).length+' / '+rows.length+' completed in this category. Every frozen occurrence requires a declaration.';
  }
  function drawPage(){
   const [list,key]=itemKind(),rows=v[list],m=by(d[kind],key);
   const filtered=rows.filter(r=>(!onlyIncomplete||!completeRow(m.get(r[key])))&&JSON.stringify(r).toLowerCase().includes(filter.toLowerCase()));
   const pages=Math.max(1,Math.ceil(filtered.length/12));page=Math.min(page,pages-1);
   prev.dataset.disabled=String(page===0);next.dataset.disabled=String(page>=pages-1);
   pageHost.replaceChildren(el('p',filtered.length+' matching; page '+(page+1)+' / '+pages));
   let evidence=new Map();try{evidence=exactEvidence(basis,packet);}catch{}
   const parent=by(v.proposal_rows,'row_sha256');
   for(const r of filtered.slice(page*12,(page+1)*12)){
    const row=m.get(r[key]),box=el('fieldset'),legend=el('legend',kind==='row_dispositions'?words(r.section)+' '+(r.row_index+1):
     kind==='citation_dispositions'?'Citation '+(r.citation_index+1)+' · '+r.event_ref:words(r.kind)+' · '+r.scope);
    box.append(legend,el('p','Exact occurrence SHA-256: '+r[key]));
    if(kind==='row_dispositions')box.append(pre(r.row_content),el('p',r.citation_count+' citation occurrences. Review individually in citation category.'));
    else if(kind==='citation_dispositions'){
     const claim=parent.get(r.row_sha256);
     box.append(details('Exact parent proposal occurrence',pre(claim.row_content)),
      el('p','Selected payload SHA-256: '+r.payload_sha256+' · source '+r.source_sha256),
      el('p',r.event_membership_verified?'Producer reported event membership verified.':'Event membership not verified by producer.'),
      el('p',r.events_truncated?'Selected execution truncated.':'Selected execution not marked truncated.'));
     if(evidence.has(r.event_ref))box.append(details('Inspect exact original selected observed data',pre(evidence.get(r.event_ref))));
     else box.append(el('p','Matching prepared original event payload unavailable in this editor. Use the original evidence file; do not infer support.'));
    }else box.append(el('p','Declared gap is not proof of absent work; review the original selection and scope.'));
    const states=kind==='row_dispositions'?r.allowed_dispositions:kind==='citation_dispositions'?CITATION_DISPOSITIONS:GAP_DISPOSITIONS;
    const disposition=select([['','Choose explicit disposition'],...states.map(x=>[x,words(x)])],row.disposition),
     pin=input(64,'Independent occurrence review SHA-256'),note=area(2000,'Why this disposition; exact limitations');
    pin.value=row.review_record_sha256;note.value=row.note;
    disposition.onchange=()=>{row.disposition=disposition.value;updateCount();changeDraft();};
    pin.oninput=()=>{row.review_record_sha256=pin.value.trim();updateCount();changeDraft();};
    note.oninput=()=>{row.note=note.value;updateCount();changeDraft();};
    box.append(field('Declared occurrence disposition',disposition),field('Independent occurrence review SHA-256',pin),field('Declared occurrence review note',note));pageHost.append(box);
   }
   updateCount();
  }
  function drawFindings(){
   findingHost.replaceChildren();
   for(const [i,f] of d.additional_findings.entries()){
    const n=el('fieldset');n.append(el('legend','Additional finding '+(i+1)));
    const category=select([['','Choose finding type'],...ADDITIONAL_KINDS.map(x=>[x,words(x)])],f.kind),
     note=area(2000,'Describe the missing evidence, policy, exception or evaluation'),pin=input(64,'Independent finding SHA-256'),
     related=area(1300,'Optional exact related proposal row digests, one per line'),remove=button('Remove additional finding '+(i+1));
    note.value=f.note;pin.value=f.review_record_sha256;related.value=f.related_row_sha256s.join('\n');
    category.onchange=()=>{f.kind=category.value;changeDraft();};note.oninput=()=>{f.note=note.value;changeDraft();};
    pin.oninput=()=>{f.review_record_sha256=pin.value.trim();changeDraft();};
    related.oninput=()=>{f.related_row_sha256s=related.value.split(/\s+/).filter(Boolean);changeDraft();};
    remove.onclick=()=>{d.additional_findings.splice(i,1);drawFindings();changeDraft();};
    n.append(field('Finding type',category),field('Finding note',note),field('Independent finding review SHA-256',pin),field('Related exact proposal row digests',related),remove);
    findingHost.append(n);
   }
   addFinding.dataset.disabled=String(d.additional_findings.length>=100);
  }
  addFinding.onclick=()=>{if(d.additional_findings.length>=100)return;d.additional_findings.push({kind:'',note:'',review_record_sha256:'',related_row_sha256s:[]});drawFindings();changeDraft();};
  exportDraft.onclick=()=>{if(!valid()||busy)return;download('owg-private-claim-review-declaration-'+(activeReviewer+1)+'.json','application/json',JSON.stringify(d,null,2));};
  importFile.onchange=()=>{importDraft.dataset.disabled=String(!importFile.files?.[0]);refresh();};
  importDraft.dataset.disabled='true';
  importDraft.onclick=async()=>{
   if(!valid()||busy||!importFile.files?.[0])return;const f=importFile.files[0],ticket=epoch,index=activeReviewer;busy=true;refresh();
   try{
    const x=normalizeDeclaration(JSON.parse(await readFile(f)),v,plan.value);
    need(index!==0||x.reviewer_id===plan.value.reviewer_id,'Primary reviewer label differs.');
    if(valid()&&epoch===ticket&&editorTicket===local&&activeReviewer===index){drafts[index]=x;changeDraft();drawEditor();msg.textContent='Complete exact reviewer declaration imported; no final confirmation restored.';}
   }catch(_){if(valid()&&epoch===ticket)msg.textContent='Reviewer declaration refused. Fill every exact frozen occurrence with a valid disposition, note and record digest.';}
   finally{busy=false;refresh();}
  };
  editorHost.append(el('p','Frozen plan SHA-256: '+plan.value.plan_sha256),
   field('Select separate reviewer declaration',who),field('Opaque reviewer label',reviewer),field('Independent overall review SHA-256',record),
   field('Declared follow-up action',follow),exportDraft,field('Complete exact reviewer declaration JSON',importFile),importDraft,
   el('p','Separate declaration files can be reviewed by different people. Distinct labels and record digests do not authenticate independence.'),
   field('Review occurrence category',group),field('Filter exact review occurrence',search),field('Show incomplete occurrences only',missing),count,prev,next,pageHost,
   el('h4','Additional missing requirements and evidence'),findingHost,addFinding);
  drawPage();drawFindings();
 }
 function drawReview(v){
  const summary=table(['Reviewer label','Declared follow-up','Additional findings'],v.reviewer_summaries.map(r=>[r.reviewer_id,words(r.followup),r.additional_finding_count]));
  const all=[...v.row_comparison.map(r=>['Proposal',r.row_sha256,r]),...v.citation_comparison.map(r=>['Citation',r.citation_sha256,r]),...v.gap_comparison.map(r=>['Coverage',r.gap_sha256,r])];
  const differences=all.filter(x=>x[2].agreement==='different_disposition'),list=el('div'),prev=button('Previous disagreement page'),next=button('Next disagreement page');let page=0;
  function draw(){
   const pages=Math.max(1,Math.ceil(differences.length/20));prev.dataset.disabled=String(page===0);next.dataset.disabled=String(page>=pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
   list.replaceChildren(el('p',differences.length+' different dispositions; page '+(page+1)+' / '+pages),table(['Occurrence','Exact digest','Declared grades'],
    differences.slice(page*20,(page+1)*20).map(([label,key,r])=>[label,key,r.declared_grades.map(x=>x.reviewer_id+': '+words(x.disposition)).join('; ')])));
  }
  prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};draw();
  reviewHost.replaceChildren(el('p','Complete review SHA-256: '+v.review_sha256+'. Retain independently.'),summary,
   el('p','All frozen occurrences have declared dispositions. Agreement is not semantic correctness, authenticated independence, policy or permission.'),prev,next,list);
 }
 makeReview.onclick=async()=>{
  if(makeReview.disabled)return;const b=basis,rev=epoch;busy=true;invalidateFeedback();refresh();
  try{
   const specs=drafts.map(x=>normalizeDeclaration(x,inv.value,plan.value));
   const x=await request('review',{...planPayload(),reviewer_specs:specs,confirmed:true},b);inspectReview(x.value,inv.value,plan.value,specs);
   if(!valid()||epoch!==rev||!reviewConsent.checked)return;
   review=x;drawReview(x.value);msg.textContent='Complete human declarations recorded. No semantic grade or approval inferred.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Complete review refused. Check every exact occurrence and reviewer declaration.';}
  finally{busy=false;reviewConsent.checked=false;refresh();}
 };
 saveReview.onclick=()=>{if(!saveReview.disabled)save('owg-private-complete-claim-review.json',review);};
 restoreReview.onclick=async()=>{
  if(restoreReview.disabled)return;const b=basis,rev=epoch,f=reviewFile.files[0],h=reviewPin.value.trim();busy=true;refresh();
  try{
   const raw=await readFile(f),v=JSON.parse(raw);need(v?.format===formats.review[0]&&v.review_sha256===h,'Wrong retained complete review.');
   const x=await request('revalidate',{...planPayload(),review_json:raw,expected_review_sha256:h,confirmed:true},b);
   need(equal(x.value,v)&&x.value.review_sha256===h,'Original complete review changed.');
   const specs=x.value.reviews.map(r=>({...r,additional_findings:r.additional_findings.map(({finding_index,finding_sha256,...f})=>f)}));
   inspectReview(x.value,inv.value,plan.value,specs);
   if(!valid()||epoch!==rev||!restoreReviewConsent.checked||reviewFile.files[0]!==f||reviewPin.value.trim()!==h)return;
   invalidateFeedback();review=x;drafts=specs;activeReviewer=0;page=0;drawEditor();drawReview(x.value);
   msg.textContent='Exact complete declared review revalidated; no final candidate confirmation restored.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Complete review revalidation refused. Check independent digest and original frozen plan.';}
  finally{busy=false;restoreReviewConsent.checked=false;refresh();}
 };
 makeFeedback.onclick=async()=>{
  if(makeFeedback.disabled)return;const b=basis,rev=epoch,selected=include.checked;busy=true;invalidateCandidate();refresh();
  try{
   const x=await request('feedback',{...reviewPayload(),include_original_evidence:selected,confirmed:true},b);
   inspectFeedback(x.value,inv.value,plan.value,review.value,selected,b);
   if(!valid()||epoch!==rev||!feedbackConsent.checked||include.checked!==selected)return;
   feedback=x;feedbackHost.replaceChildren(el('p','Feedback SHA-256: '+x.value.feedback_sha256+' · selected original evidence '+x.value.original_evidence_utf8_bytes+' bytes.'),
    el('p','Review proposal text, reviewer notes and selected evidence under company policy before any authorized sharing. No model was called.'));
   msg.textContent='Exact review feedback prepared for external AI authoring.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Feedback refused. Check original complete review and local byte budget.';}
  finally{busy=false;feedbackConsent.checked=false;refresh();}
 };
 saveFeedback.onclick=()=>{if(!saveFeedback.disabled)save('owg-claim-review-revision-feedback.json',feedback);};
 candidateReview.onclick=async()=>{
  if(candidateReview.disabled)return;const b=basis,rev=epoch,f=candidateFile.files[0];busy=true;candidate=null;candidateRaw=null;candidateHost.replaceChildren();refresh();
  try{
   const raw=await readFile(f,MAX_PROPOSAL);
   const x=await request('candidate',{...reviewPayload(),include_original_evidence:include.checked,
    expected_feedback_sha256:feedback.value.feedback_sha256,candidate_proposal_json:raw,confirmed:true},b);
   inspectCandidate(x.value,inv.value,plan.value,review.value,feedback.value,b,raw);
   if(!valid()||epoch!==rev||!candidateConsent.checked||candidateFile.files[0]!==f)return;
   candidate=x;candidateRaw=raw;const v=x.value;
   candidateHost.replaceChildren(el('p','Returned candidate comparison SHA-256: '+v.candidate_sha256),
    el('p','Changed sections: '+(v.changed_sections.join(', ')||'None; metadata changed.')),
    ...v.removed_questions.map(x=>el('p','Removed original question '+(x.original_index+1)+': '+x.text)),
    ...v.removed_approval_requirements.map(x=>el('p','Removed original approval '+(x.original_index+1)+': '+x.text)),
    el('p','Fresh ordinary structural and human review are required. No prior grade, reviewer finding or approval transfers.'));
   msg.textContent='Returned candidate passed ordinary structural validation against original evidence. Feedback resolution is not verified.';
  }catch(_){if(valid()&&epoch===rev)msg.textContent='Returned candidate refused; check exact feedback basis, proposal and original citation scope.';}
  finally{busy=false;candidateConsent.checked=false;refresh();}
 };
 saveCandidate.onclick=()=>{if(!saveCandidate.disabled)save('owg-claim-feedback-candidate-review.json',candidate);};
 chooseCandidate.onclick=()=>{if(!chooseCandidate.disabled&&valid())try{onSelect(candidateRaw);}catch{msg.textContent='Candidate selection refused. Import exact returned proposal manually.';}};
 root.append(el('p','Review distinct occurrence-level claims, citations and coverage limitations. Use separate review records; OWG compares declared dispositions without deciding business meaning.'),
  load,invHost,saveInv,field('Primary opaque reviewer label',primary),field('Independent review policy SHA-256',policy),field('Declared claim review scope',scope),
  field('Required declared reviewer count',reviewerCount),field('I explicitly freeze this exact claim review population and review policy reference.',freezeConsent),freeze,savePlan,
  field('Original frozen claim review plan JSON',planFile),field('Independent frozen claim review plan SHA-256',planPin),
  field('I explicitly restore the exact frozen plan without grades.',planConsent),restorePlan,editorHost,
  field('I explicitly record all separate complete reviewer declarations.',reviewConsent),makeReview,reviewHost,saveReview,
  field('Original complete claim review JSON',reviewFile),field('Independent complete claim review SHA-256',reviewPin),
  field('I explicitly revalidate these exact complete review declarations.',restoreReviewConsent),restoreReview,
  field('Include exact original selected evidence with revision feedback (optional).',include),
  field('I explicitly prepare this exact review feedback; sharing is separate.',feedbackConsent),makeFeedback,feedbackHost,saveFeedback,
  field('Returned feedback candidate proposal JSON',candidateFile),field('I explicitly structurally review this returned candidate.',candidateConsent),
  candidateReview,candidateHost,saveCandidate,field('I reviewed removed questions and approval requirements separately.',removedConsent),
  field('I explicitly select this candidate for fresh ordinary proposal review only.',selectConsent),chooseCandidate,msg);
 host.append(root);refresh();return {refresh,clear(){disposed=true;epoch++;drafts=[];root.replaceChildren();}};
}
