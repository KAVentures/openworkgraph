import {test} from 'node:test';
import assert from 'node:assert/strict';
import {declarationTemplate,parseDeclarations,validateResult} from '../../dashboard/ai_native_pilot_decision.js';
const pin='a'.repeat(64);
const f={format:'openworkgraph.ai-native-pilot-criteria.v1',criteria_sha256:pin,case_ids:['case_1','case_2'],criteria:{currency:'SEK'}};
test('blank template retains all arms and unknown costs',()=>{
  const d=declarationTemplate(f);assert.equal(d.reviews.length,4);assert.equal(d.costs.length,4);
  assert.ok(d.reviews.every(r=>r.status==='not_started'));
  assert.ok(d.costs.every(r=>Object.values(r.components).every(c=>c===null)));
  assert.deepEqual(d.fixed,{human_baseline:null,ai_pilot:null});
  assert.deepEqual(parseDeclarations(JSON.stringify(d),f),d);
});
test('reject duplicate case-arm, foreign currency and unknown disposition',()=>{
  for(const modify of [d=>d.reviews[1]=d.reviews[0],d=>d.costs[0].currency='USD',d=>d.reviews[0].status='success',d=>d.costs[0].case_id='other']){
    const d=declarationTemplate(f);modify(d);assert.throws(()=>parseDeclarations(JSON.stringify(d),f));
  }
});
test('missing rows remain legal for server-side unknown disposition',()=>{
  assert.deepEqual(parseDeclarations(JSON.stringify({reviews:[],costs:[],fixed:{human_baseline:null,ai_pilot:null}}),f).reviews,[]);
});
test('result refuses false lineage and affirmative claims',()=>{
  const basis={report:{review_sha256:pin,idea_revision:1,spec_sha256:pin,idea_id:'i',project_id:'p'}};
  const result={format:'openworkgraph.ai-native-pilot-decision.v1',report_sha256:pin,joint_review_sha256:pin,criteria_sha256:pin,
    idea_revision:1,spec_sha256:pin,idea_id:'i',project_id:'p',currency:'SEK',case_count:2,cases:f.case_ids.map(case_id=>({case_id})),
    ...Object.fromEntries(['business_outcomes_verified','execution_authorized','deployment_verified','realized_savings_verified','cost_sources_verified','reviewer_independence_verified'].map(k=>[k,false]))};
  assert.equal(validateResult(result,basis,f),result);
  for(const change of [{idea_revision:2},{execution_authorized:true},{case_count:1},{cases:result.cases.slice().reverse()}]){
    assert.throws(()=>validateResult({...result,...change},basis,f));
  }
});
