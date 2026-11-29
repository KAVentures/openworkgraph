import test from 'node:test';
import assert from 'node:assert/strict';
import * as C from '../../dashboard/ai_implementation_claim_review.js';

export function claimReviewCases(C, assert) {
 const p=x=>x.repeat(64),ref='b1/execution:'+'a'.repeat(16)+'/event:'+'b'.repeat(16);
 const claim={text:'Review the record',basis:'observed',evidence_refs:[ref]};
 const option={environment:'human',description:'Candidate only',required_tools:[],evaluation:'Held-out test',evidence_refs:[ref]};
 const proposal={format:'openworkgraph.ai-implementation-proposal.v1',packet_sha256:p('1'),author_model:'fixture',title:'Review',
  outcome:claim,steps:[claim,claim],exceptions:[],questions:['Missing policy?','Missing policy?'],execution_options:[option],approval_requirements:['Ask owner']};
 const b={pin:p('2'),packetPin:p('1'),proposalPin:p('3'),draft:{proposal:JSON.stringify(proposal),sources:[' {"exact":1.0} '],title:'Review',description:'Details'}};
 const sections=['outcome','steps','exceptions','questions','execution_options','approval_requirements'];
 const flags=Object.fromEntries(['semantic_correctness_verified','source_authenticity_verified','actual_business_case_identity_verified','source_outcome_verified',
  'reviewer_identity_independently_verified','reviewer_independence_verified','review_record_authenticity_verified','actual_policy_preservation_verified',
  'current_tool_availability_verified','current_tool_permission_verified','actual_population_completeness_verified','execution_authorized',
  'deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'].map(k=>[k,false]));
 const choices={
  outcome:['supported_for_reviewed_design','partially_supported','unsupported','insufficient_evidence','requires_policy_review','requires_revision'],
  questions:['unresolved','answer_recorded_for_independent_review','requires_policy_review','requires_more_evidence','requires_revision'],
  approval_requirements:['retain_as_requirement','requires_policy_review','requires_revision','independent_policy_review_recorded'],
  execution_options:['candidate_for_further_evaluation','requires_tool_review','requires_policy_review','requires_evaluation_redesign','requires_revision','not_selected_for_evaluation']
 };choices.steps=choices.exceptions=choices.outcome;
 const pin=n=>n.toString(16).padStart(64,'0');
 const common={...flags,human_review_required:true,original_preview_sha256:b.pin,packet_sha256:b.packetPin,proposal_sha256:b.proposalPin};
 const rows=[],citations=[];
 for(const section of sections)for(const [row_index,row_content] of (section==='outcome'?[proposal.outcome]:proposal[section]).entries()){
  const row_sha256=pin(100+rows.length),refs=row_content.evidence_refs??[],citation_sha256s=[];
  for(const [citation_index,event_ref] of refs.entries()){
   const citation_sha256=pin(200+citations.length);
   citations.push({row_sha256,citation_index,event_ref,citation_sha256,payload_sha256:p('a'),source_sha256:p('b'),run_ref:'b1/execution:'+'a'.repeat(16),event_membership_verified:false,events_truncated:true});
   citation_sha256s.push(citation_sha256);
  }
  rows.push({section,row_index,row_content,row_content_sha256:p('c'),row_sha256,proposal_sha256:b.proposalPin,declared_basis:row_content.basis??null,
   citation_sha256s,citation_count:refs.length,allowed_dispositions:choices[section],semantic_truth_inferred:false});
 }
 const gap={gap_sha256:p('d'),packet_sha256:b.packetPin,gap_index:0,scope:'b1',kind:'source_limit_reached'};
 const inv={...common,format:'openworkgraph.implementation-claim-review-inventory.v1',inventory_sha256:p('4'),proposal_rows:rows,citation_rows:citations,
  coverage_gap_rows:[gap],proposal_row_count:rows.length,citation_occurrence_count:citations.length,distinct_cited_event_count:1,selected_event_count:1,
  coverage_gap_count:1,all_proposal_occurrences_preserved:true,citation_membership_not_semantic_support:true,raw_observed_payloads_included:false};
 const spec={reviewer_id:'reviewer_a',review_policy_sha256:p('e'),declared_review_scope:'Selected examples',required_reviewer_count:2};
 const plan={...common,...spec,format:'openworkgraph.implementation-claim-review-plan.v1',inventory_sha256:inv.inventory_sha256,plan_sha256:p('5'),
  no_review_grade_inferred:true,proposal_row_sha256s:rows.map(r=>r.row_sha256),citation_sha256s:citations.map(r=>r.citation_sha256),coverage_gap_sha256s:[gap.gap_sha256]};
 function declaration(reviewer,record){
  const v=C.declarationTemplate(inv,plan,reviewer);v.review_record_sha256=p(record);v.followup='request_revised_proposal';
  for(const [i,r] of v.row_dispositions.entries()){
   r.disposition=rows[i].allowed_dispositions.includes('insufficient_evidence')?'insufficient_evidence':rows[i].allowed_dispositions[0];
   r.review_record_sha256=p('f');r.note='Review fixture';
  }
  for(const r of v.citation_dispositions){r.disposition='insufficient_context';r.review_record_sha256=p('f');r.note='Context absent';}
  for(const r of v.gap_dispositions){r.disposition='requires_more_evidence';r.review_record_sha256=p('f');r.note='More evidence needed';}
  return v;
 }
 const specs=[declaration('reviewer_a','6'),declaration('reviewer_b','7')];specs[1].row_dispositions[0].disposition='requires_revision';
 function comparison(list,k,field){
  return list.map(row=>{
   const declared_grades=specs.map(s=>{const r=s[field].find(x=>x[k]===row[k]);return {reviewer_id:s.reviewer_id,disposition:r.disposition,review_record_sha256:r.review_record_sha256};});
   return {[k]:row[k],declared_grades,agreement:new Set(declared_grades.map(x=>x.disposition)).size===1?'same_disposition':'different_disposition'};
  });
 }
 const review={...common,format:'openworkgraph.implementation-claim-review.v1',inventory_sha256:inv.inventory_sha256,plan_sha256:plan.plan_sha256,
  review_policy_sha256:plan.review_policy_sha256,review_sha256:p('8'),reviewer_count:2,reviews:specs,all_frozen_occurrences_declared:true,
  missing_reviews_never_inferred:true,reviewer_agreement_not_semantic_truth:true,raw_observed_payloads_included:false,
  row_comparison:comparison(rows,'row_sha256','row_dispositions'),citation_comparison:comparison(citations,'citation_sha256','citation_dispositions'),
  gap_comparison:comparison([gap],'gap_sha256','gap_dispositions'),different_disposition_count:1};
 const copy=v=>JSON.parse(JSON.stringify(v));
 const feedback={...common,format:'openworkgraph.implementation-claim-feedback.v1',inventory_sha256:inv.inventory_sha256,plan_sha256:plan.plan_sha256,
  review_sha256:review.review_sha256,feedback_sha256:p('9'),original_proposal_sha256:b.proposalPin,original_proposal_json:b.draft.proposal,
  original_proposal_utf8_bytes:b.draft.proposal.length,original_evidence_json:null,original_evidence_utf8_bytes:0,
  original_evidence_included_by_explicit_selection:false,exact_claim_inventory:inv,declared_human_review:review,
  same_exact_original_packet_required:true,historical_feedback_is_not_policy_or_authorization:true};
 const raw=JSON.stringify({...proposal,title:'Revised candidate'});
 const candidate={...common,format:'openworkgraph.implementation-claim-feedback-candidate.v1',inventory_sha256:inv.inventory_sha256,plan_sha256:plan.plan_sha256,
  review_sha256:review.review_sha256,feedback_sha256:feedback.feedback_sha256,original_proposal_sha256:b.proposalPin,
  candidate_sha256:p('a'),candidate_proposal_sha256:p('b'),candidate_preview_sha256:p('c'),candidate_inventory_sha256:p('d'),
  previous_grades_not_transferred:true,prior_feedback_resolution_verified:false,candidate_ordinary_review_required:true,candidate_human_review_required:true,
  structural_review:{status:'structural_review_only',packet_sha256:b.packetPin,proposal_sha256:p('b'),semantic_correctness_verified:false,execution_authorized:false},
  removed_questions:[],removed_approval_requirements:[]};
 const outer=(v,op,pin)=>({format:'openworkgraph.implementation-claim-review-result.v1',operation:op,artifact_sha256:pin,
  artifact_json:JSON.stringify(v),original_preview_sha256:b.pin,execution_authorized:false,external_sharing_authorized:false,portfolio_written:false,knowledge_written:false});
 return [
  ['preserves exact source strings and original proposal',()=>{const req=C.baseRequest(b);assert.equal(req.sources[0],b.draft.sources[0]);assert.equal(req.proposal_json,b.draft.proposal);}],
  ['validates each distinct proposal and citation occurrence',()=>{assert.equal(C.inspectInventory(inv,b),inv);const x=copy(inv);x.proposal_rows[2].row_sha256=x.proposal_rows[1].row_sha256;assert.throws(()=>C.inspectInventory(x,b));}],
  ['refuses missing, reordered or substituted citations',()=>{for(const patch of [x=>x.citation_rows.pop(),x=>x.citation_rows[0].event_ref='wrong',x=>x.proposal_rows[0].citation_sha256s=[],x=>x.coverage_gap_rows[0].gap_index=1]){const x=copy(inv);patch(x);assert.throws(()=>C.inspectInventory(x,b));}}],
  ['requires exact frozen population',()=>{assert.equal(C.inspectPlan(plan,inv,spec),plan);const x=copy(plan);x.citation_sha256s.pop();assert.throws(()=>C.inspectPlan(x,inv,spec));}],
  ['declaration template makes no automatic grades',()=>{const x=C.declarationTemplate(inv,plan);assert.equal(x.row_dispositions.length,rows.length);assert.equal(x.row_dispositions.every(r=>r.disposition===''),true);assert.throws(()=>C.normalizeDeclaration(x,inv,plan));}],
  ['normalizes permuted review occurrences, not values',()=>{const x=copy(specs[0]);x.row_dispositions.reverse();assert.deepEqual(C.normalizeDeclaration(x,inv,plan),specs[0]);}],
  ['refuses incomplete, duplicate, malformed and unsupported declarations',()=>{for(const patch of [x=>x.row_dispositions.pop(),x=>x.citation_dispositions[1]=x.citation_dispositions[0],x=>x.gap_dispositions[0].note='',x=>x.row_dispositions[0].disposition='approved',x=>x.review_policy_sha256=p('0'),x=>x.additional_findings.push({kind:'wrong'})]){const x=copy(specs[0]);patch(x);assert.throws(()=>C.normalizeDeclaration(x,inv,plan));}}],
  ['supported observed claim must have declared examined citation support',()=>{const x=copy(specs[0]);x.row_dispositions[0].disposition='supported_for_reviewed_design';assert.throws(()=>C.normalizeDeclaration(x,inv,plan));x.citation_dispositions[0].disposition='supports_declared_claim';assert.equal(C.normalizeDeclaration(x,inv,plan).row_dispositions[0].disposition,'supported_for_reviewed_design');}],
  ['preserves disagreements without majority or authority inference',()=>{assert.equal(C.inspectReview(review,inv,plan,specs),review);const x=copy(review);x.row_comparison[0].agreement='same_disposition';assert.throws(()=>C.inspectReview(x,inv,plan,specs));assert.throws(()=>C.inspectReview({...review,different_disposition_count:0},inv,plan,specs));}],
  ['rejects changed reviewer declarations',()=>{const x=copy(review);x.reviews[0].row_dispositions[0].note='Changed';assert.throws(()=>C.inspectReview(x,inv,plan,specs));}],
  ['feedback preserves exact review and optional original evidence scope',()=>{assert.equal(C.inspectFeedback(feedback,inv,plan,review,false,b),feedback);assert.throws(()=>C.inspectFeedback({...feedback,original_evidence_json:'{}'},inv,plan,review,false,b));assert.throws(()=>C.inspectFeedback(feedback,inv,plan,review,true,b));}],
  ['candidate must preserve original packet and require new human review',()=>{assert.equal(C.inspectCandidate(candidate,inv,plan,review,feedback,b,raw),candidate);for(const patch of [{candidate_human_review_required:false},{previous_grades_not_transferred:false},{prior_feedback_resolution_verified:true},{feedback_sha256:p('0')}])assert.throws(()=>C.inspectCandidate({...candidate,...patch},inv,plan,review,feedback,b,raw));}],
  ['response refuses invented authority and stale exact lineage',()=>{assert.equal(C.inspectResponse(outer(inv,'inventory',inv.inventory_sha256),'inventory',b).value.inventory_sha256,inv.inventory_sha256);
   for(const patch of [{execution_authorized:true},{reviewer_independence_verified:true},{proposal_sha256:p('0')},{packet_sha256:p('0')}])assert.throws(()=>C.inspectResponse(outer({...inv,...patch},'inventory',inv.inventory_sha256),'inventory',b));}]
 ];
}
for(const [name,fn] of claimReviewCases(C,assert))test(name,fn);
