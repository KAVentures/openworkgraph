import test from 'node:test';
import assert from 'node:assert/strict';
import * as E from '../../dashboard/ai_implementation_knowledge_publication.js';

export function publicationCases(E, assert) {
 const pin=x=>x.repeat(64), ref='exact-event:fixture';
 const flags=Object.fromEntries(['observed_evidence','organization_policy','execution_authorization','semantic_correctness_verified','source_authenticity_verified','reviewer_identity_independently_verified','current_applicability_verified','model_invoked','provider_contacted','raw_captured_event_payloads_saved','original_proposal_body_saved','company_approval_granted','deployment_verified','external_sharing_authorized'].map(k=>[k,false]));
 const envelope={...flags,human_review_required:true};
 const format=k=>'openworkgraph.ai-implementation-knowledge-publication-'+k+'.v1';
 const proposal={outcome:{evidence_refs:[ref]},steps:[{evidence_refs:[ref]}],exceptions:[],execution_options:[]};
 const basis={pin:pin('a'),packetPin:pin('b'),proposalPin:pin('c'),draft:{sources:[' { "exact": 1.0 } '],proposal:JSON.stringify(proposal),title:'Title',description:'Description'}};
 const inv={...envelope,format:format('inventory'),original_preview_sha256:basis.pin,packet_sha256:basis.packetPin,proposal_sha256:basis.proposalPin,
  inventory_sha256:pin('d'),structural_review_sha256:pin('e'),max_selected_event_refs:96,human_authored_fields_required:true,
  proposal_to_knowledge_automatic_conversion_performed:false,cited_event_count:1,citation_inventory:[{event_ref:ref,proposal_claim_positions:[{section:'outcome',row_index:0},{section:'steps',row_index:0}]}]};
 const target={...envelope,format:format('target'),workflow_id:'fixture',target_sha256:pin('f'),exists:false,revision:0,content_sha256:null,current:null,
  publication_supported:true,blocked_reason:null,graph_or_grouping_replacement_permitted:false,automatic_knowledge_update_performed:false};
 const draft={workflow_id:'fixture',title:'Human authored',procedure:'Review first',user_explanations:['Explanation'],decision_rules:['Review'],unresolved_questions:['Missing?'],
  expected_revision:0,expected_content_sha256:null,human_review_record_sha256:pin('1'),selected_event_refs:[ref]};
 const reviewed_content={...draft,source_client:'OWG reviewed implementation proposal',evidence_refs:['owg:implementation-packet:'+basis.packetPin,
  'owg:implementation-proposal:'+basis.proposalPin,'owg:implementation-structural-review:'+inv.structural_review_sha256,'owg:human-knowledge-review:'+draft.human_review_record_sha256,
  'owg:packet-event:'+basis.packetPin+':'+ref]};
 const preview={...envelope,format:format('preview'),original_preview_sha256:basis.pin,inventory_sha256:inv.inventory_sha256,packet_sha256:basis.packetPin,
  proposal_sha256:basis.proposalPin,publication_preview_sha256:pin('2'),knowledge_written:false,expected_prior_revision:0,expected_prior_content_sha256:null,
  next_revision_if_unchanged:1,human_review_record_sha256:draft.human_review_record_sha256,selected_event_reference_count:1,reviewed_content,
  proposal_omission_review:{textual_omission_is_not_semantic_resolution:true,original_proposed_questions_not_retained_verbatim:[],original_proposed_approvals_not_retained_verbatim_as_reviewed_rules:[]}};
 const result={...envelope,format:format('result'),knowledge_written:true,workflow_id:'fixture',revision:1,content_sha256:pin('3'),
  publication_preview_sha256:preview.publication_preview_sha256,packet_sha256:basis.packetPin,proposal_sha256:basis.proposalPin,
  human_review_record_sha256:draft.human_review_record_sha256,review_basis:'client_declared_user_confirmation',
  record:{...reviewed_content,format:'openworkgraph.workflow-knowledge.v1',data_layer:'user_reviewed_knowledge',
   review_basis:'client_declared_user_confirmation',revision:1,content_sha256:pin('3'),observed_evidence:false,organization_policy:false,execution_authorization:false}};
 return [
  ['preserve exact source strings and proposal',()=>{const p=E.inventoryRequest(basis);assert.equal(p.sources[0],basis.draft.sources[0]);assert.equal(p.proposal_json,basis.draft.proposal);assert.equal(p.expected_preview_sha256,basis.pin);}],
  ['validate exact citation occurrence positions',()=>{assert.equal(E.inspectPublicationInventory(inv,basis),inv);assert.throws(()=>E.inspectPublicationInventory({...inv,citation_inventory:[{event_ref:ref,proposal_claim_positions:[{section:'steps',row_index:0}]}]},basis));}],
  ['refuse wrong inventory lineage or inferred permission',()=>{for(const patch of [{packet_sha256:pin('0')},{execution_authorization:true},{proposal_to_knowledge_automatic_conversion_performed:true}])assert.throws(()=>E.inspectPublicationInventory({...inv,...patch},basis));}],
  ['validate new target and reject substituted target',()=>{assert.equal(E.inspectPublicationTarget(target,'fixture'),target);assert.throws(()=>E.inspectPublicationTarget(target,'elsewhere'));assert.throws(()=>E.inspectPublicationTarget({...target,revision:1},'fixture'));}],
  ['exact human-authored preview and citation lineage',()=>{assert.equal(E.inspectPublicationPreview(preview,basis,inv,target,draft),preview);for(const content of [{...reviewed_content,procedure:'Different'},{...reviewed_content,evidence_refs:['wrong']},{...reviewed_content,decision_rules:['Different']}])assert.throws(()=>E.inspectPublicationPreview({...preview,reviewed_content:content},basis,inv,target,draft));}],
  ['reject stale publication preview or automatic write',()=>{for(const patch of [{expected_prior_revision:1},{expected_prior_content_sha256:pin('4')},{knowledge_written:true},{organization_policy:true}])assert.throws(()=>E.inspectPublicationPreview({...preview,...patch},basis,inv,target,draft));}],
  ['validate saved receipt against exact human draft',()=>{assert.equal(E.inspectPublicationResult(result,preview),result);for(const patch of [{revision:2},{publication_preview_sha256:pin('0')},{knowledge_written:false}])assert.throws(()=>E.inspectPublicationResult({...result,...patch},preview));}],
  ['reject altered stored record authority, graph, grouping or body',()=>{for(const patch of [{data_layer:'observed'},{review_basis:'automatic'},{execution_authorization:true},{process_model:{}},{execution_grouping:{}},{procedure:'Different'},{evidence_refs:[]}])assert.throws(()=>E.inspectPublicationResult({...result,record:{...result.record,...patch}},preview));}]
 ];
}
for(const [name,fn] of publicationCases(E,assert))test(name,fn);
