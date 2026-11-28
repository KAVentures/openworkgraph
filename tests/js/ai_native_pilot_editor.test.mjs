import {test} from 'node:test';
import assert from 'node:assert/strict';
import {loadDeclarationDraft,serializeDeclarationDraft,draftProgress} from '../../dashboard/ai_native_pilot_editor.js';
const pin='a'.repeat(64),policy='b'.repeat(64);
const f={format:'openworkgraph.ai-native-pilot-criteria.v1',criteria_sha256:pin,case_ids:['case_1','case_2'],criteria:{currency:'SEK',review_policy_sha256:policy}};
const model={minor_units:42,basis:'billed',source_sha256:'c'.repeat(64)};
const review={case_id:'case_1',arm:'ai_pilot',status:'reviewed',output_sha256:'d'.repeat(64),review_policy_sha256:policy,reviewer_id:'reviewer',task_success:true,consequential_wrong_action:false,human_minutes:5};
const empty=()=>({reviews:[],costs:[],fixed:{human_baseline:null,ai_pilot:null}});
test('unknown initial draft includes every case and arm without inventing costs',()=>{
  const d=loadDeclarationDraft(f,null);assert.equal(d.rows.length,4);assert.deepEqual(serializeDeclarationDraft(f,d),empty());assert.equal(draftProgress(d).ai_pilot.unknownCost,9);
});
test('existing declared model costs and reviews survive the guided editor',()=>{
  const input={reviews:[review],costs:[{case_id:'case_1',arm:'ai_pilot',currency:'SEK',components:{model,tool:null,human_review:null,other_runtime:null}}],fixed:{human_baseline:null,ai_pilot:{currency:'SEK',minor_units:0,basis:'declared_zero',source_sha256:null}}};
  const d=loadDeclarationDraft(f,input);assert.deepEqual(serializeDeclarationDraft(f,d),input);assert.equal(draftProgress(d).ai_pilot.qualified,1);assert.equal(draftProgress(d).ai_pilot.unknownCost,7);
});
test('explicit review controls require both outcome grades',()=>{
  const d=loadDeclarationDraft(f,null);d.rows[1].review={status:'reviewed',output:'d'.repeat(64),reviewer:'r',success:'yes',wrong:'',minutes:''};
  assert.throws(()=>serializeDeclarationDraft(f,d));assert.equal(draftProgress(d).ai_pilot.invalid,1);d.rows[1].review.wrong='yes';
  const result=serializeDeclarationDraft(f,d);assert.equal(result.reviews[0].consequential_wrong_action,true);assert.equal(result.reviews[0].human_minutes,null);assert.equal(draftProgress(d).ai_pilot.qualified,0);
});
test('failed and timed out cases are explicit but not assigned reviewed outcomes',()=>{
  const d=loadDeclarationDraft(f,null);d.rows[0].review.status='failed';d.rows[1].review.status='timeout';
  assert.deepEqual(serializeDeclarationDraft(f,d).reviews,[{case_id:'case_1',arm:'human_baseline',status:'failed'},{case_id:'case_1',arm:'ai_pilot',status:'timeout'}]);
});
test('cost basis and exact source required; blank does not mean zero',()=>{
  const d=loadDeclarationDraft(f,null);d.rows[1].costs.model={basis:'estimated',amount:'',source:''};assert.throws(()=>serializeDeclarationDraft(f,d));
  d.rows[1].costs.model.amount='0';assert.equal(serializeDeclarationDraft(f,d).costs[0].components.model.minor_units,0);
  d.rows[1].costs.model.basis='billed';assert.throws(()=>serializeDeclarationDraft(f,d));d.rows[1].costs.model.source='c'.repeat(64);assert.equal(serializeDeclarationDraft(f,d).costs[0].components.model.basis,'billed');
});
test('fixed cost is one amount per arm, not duplicated per row',()=>{
  const d=loadDeclarationDraft(f,null);d.fixed.ai_pilot={basis:'allocated',amount:'200',source:'e'.repeat(64)};
  const result=serializeDeclarationDraft(f,d);assert.equal(result.fixed.ai_pilot.minor_units,200);assert.equal(result.costs.length,0);
});
test('reject invalid or foreign imported rows and changed draft criteria',()=>{
  for(const input of [{...empty(),reviews:[review,review]},{...empty(),reviews:[{...review,review_policy_sha256:pin}]},{...empty(),reviews:[{...review,case_id:'case_other'}]},{...empty(),reviews:[{...review,task_success:1}]}])assert.throws(()=>loadDeclarationDraft(f,input));
  const d=loadDeclarationDraft(f,null);d.rows.pop();assert.throws(()=>serializeDeclarationDraft(f,d));
  const other=loadDeclarationDraft(f,null);other.criteria_sha256=policy;assert.throws(()=>serializeDeclarationDraft(f,other));
});
