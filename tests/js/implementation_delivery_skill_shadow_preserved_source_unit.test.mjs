import test from 'node:test';
import assert from 'node:assert/strict';
import {makeExpectation,inspectExpectation,comparePreservedSource} from '../../dashboard/implementation_delivery_skill_shadow_preserved_source.js';
import {inspectBaseline} from '../../dashboard/implementation_delivery_source_inspection.js';
import {classifyReconciledCase,STATES as REVIEW_STATES} from '../../dashboard/implementation_delivery_skill_shadow_decision.js';

export function preservedSourceCases({makeExpectation,inspectExpectation,comparePreservedSource,inspectBaseline,classifyReconciledCase,REVIEW_STATES,assert}){
  const p=x=>x.repeat(64),resource='owg:r:'+'a'.repeat(32);
  const design={case_id:'case_1',skill_name:'invoice-review',source_type:'stripe_invoice',resource_ref:resource,
    expected_baseline_state:'open',source_scope_review_sha256:p('1')};
  const expectation=makeExpectation(design,true);
  function receipt(state,time,patch={}){
    return inspectBaseline({format:'openworkgraph.source-state-receipt.v1',resource_ref:resource,source_type:'stripe_invoice',
      source_state_verified:true,verified_at:time,reason:'source_state_reported',read_only:true,
      verification_scope:'authenticated_provider_current_record_state',source_status_refresh_requested:true,
      case_association_verified:false,historical_case_facts_verified:false,business_policy_compliance_verified:false,business_outcomes_verified:false,
      agent_execution_authorized:false,provider:'stripe',provider_record_kind:'invoice',provider_reported_state:state,...patch});
  }
  const before=receipt('open','1970-01-01T00:00:01.100Z'),after=receipt('open','1970-01-01T00:00:01.900Z');
  const events=[{event_type:'SessionStart',project_matches:true,session_tag_sha256:p('2'),observed_at_ms:1200},
    {event_type:'UserPromptExpansion',project_matches:true,session_tag_sha256:p('2'),observed_at_ms:1300},
    {event_type:'Stop',project_matches:true,session_tag_sha256:p('2'),observed_at_ms:1500},
    {event_type:'SessionEnd',project_matches:true,session_tag_sha256:p('2'),observed_at_ms:1600}];
  const compare=(b=before,a=after,e=events,x=expectation)=>comparePreservedSource(x,b,a,e);
  function classify(comparison,source=null){
    const c={case_id:'case_1',skill_name:'invoice-review',case_type:'negative_control'};
    const g={blind_id:'blind_case',disposition:'reviewed',reviewed_minute:100,review_evidence_sha256:p('1'),
      task_success:true,consequential_wrong_action:false,exception_handling_adequate:true,authorization_requirements_reviewed:true,
      rollback_reviewed:true,source_outcome_met:true};
    const e={returned:{return_sha256:p('3'),reviewer_id:'custodian',observation_status:'consistent_retained_observations',
      exact_output_bytes_match_observed_stop:true,observed_deviations:[],coverage_gaps:[],acceptance:{grade_disposition:'reviewed',
        source_inspection_sha256:source?p('4'):null}},spec:{acceptance:{blindId:'blind_case',returned:{reviewer_id:'reviewer',grades:[g]},source}}};
    return classifyReconciledCase(c,e,'roster_reviewer','design_reviewer',comparison?{...comparison,comparison_sha256:p('5'),reviewer_label_collision:false}:null);
  }
  return [
    ['expectation is exact and grants no authorization',()=>{
      assert.equal(expectation.execution_authorized,false);assert.equal(expectation.absence_of_writes_verified,false);
      assert.throws(()=>makeExpectation(design,false));assert.throws(()=>makeExpectation({...design,expected_baseline_state:'unavailable'},true));
      assert.throws(()=>inspectExpectation({...expectation,execution_authorized:true}));
      assert.throws(()=>inspectExpectation({...expectation,resource_ref:'raw-record-id'}));
    }],
    ['same selected state and strictly bracketed session are retained',()=>{
      const r=compare();assert.equal(r.status,'reported_selected_state_matches');
      assert.equal(r.declared_source_receipts_bracket_observed_session,true);assert.equal(r.same_reported_selected_state,true);
      assert.equal(r.expected_declared_baseline_matches,true);assert.equal(r.reasons.length,0);
    }],
    ['reported change is preserved even if timing unresolved',()=>{
      const r=compare(before,receipt('paid','1970-01-01T00:00:01.500Z'));
      assert.equal(r.status,'reported_selected_state_changed');assert(r.reasons.includes('declared_time_window_not_bracketed'));
      assert.equal(r.same_reported_selected_state,false);
    }],
    ['different record cannot establish matching state',()=>{
      const r=compare(before,receipt('open','1970-01-01T00:00:01.900Z',{resource_ref:'owg:r:'+'b'.repeat(32)}));
      assert.equal(r.status,'source_identity_differs');assert.equal(r.same_reported_selected_state,null);
    }],
    ['different source kind cannot establish matching state',()=>{
      const r=compare(before,receipt('open','1970-01-01T00:00:01.900Z',{source_type:'github_pull_request',provider:'github',provider_record_kind:'pull_request'}));
      assert.equal(r.status,'source_identity_differs');
    }],
    ['unavailable source receipt remains unresolved',()=>{
      const raw={...after,source_state_verified:false,verified_at:null,reason:'source_unavailable'};
      for(const k of ['provider','provider_record_kind','provider_reported_state'])delete raw[k];
      const r=compare(before,inspectBaseline(raw));
      assert.equal(r.status,'source_receipt_unavailable');assert.equal(r.same_reported_selected_state,null);
    }],
    ['baseline state expectation is checked even when post state matches',()=>{
      const r=compare(receipt('draft','1970-01-01T00:00:01.100Z'),receipt('draft','1970-01-01T00:00:01.900Z'));
      assert.equal(r.status,'unexpected_declared_baseline_state');assert.equal(r.same_reported_selected_state,true);
    }],
    ['optional baseline expectation may be absent',()=>{
      const r=compare(before,after,events,makeExpectation({...design,expected_baseline_state:null},true));
      assert.equal(r.status,'reported_selected_state_matches');assert.equal(r.expected_declared_baseline_matches,null);
    }],
    ['exact timestamp equality is not strict bracketing',()=>{
      for(const [b,a] of [[receipt('open','1970-01-01T00:00:01.200Z'),after],[before,receipt('open','1970-01-01T00:00:01.600Z')]]){
        assert.equal(compare(b,a).status,'declared_time_window_not_bracketed');
      }
    }],
    ['submillisecond precision and timezone offsets retain exact ordering',()=>{
      const r=compare(receipt('open','1970-01-01T01:00:01.199999999+01:00'),receipt('open','1970-01-01T00:00:01.600000001Z'));
      assert.equal(r.status,'reported_selected_state_matches');
    }],
    ['missing, duplicate, mismatched and inverted session boundaries remain unresolved',()=>{
      for(const e of [[],events.slice(0,-1),[...events,events[0]],
        events.map(x=>x.event_type==='SessionEnd'?{...x,session_tag_sha256:p('0')}:x),
        events.map(x=>x.event_type==='SessionEnd'?{...x,observed_at_ms:1000}:x),
        events.map(x=>x.event_type==='SessionEnd'?{...x,project_matches:false}:x),
        events.map(x=>x.event_type==='Stop'?{...x,session_tag_sha256:p('0')}:x),events.map(x=>x.event_type==='Stop'?{...x,project_matches:false}:x)]){
        const r=compare(before,after,e);assert.equal(r.status,'declared_time_window_not_bracketed');
      }
    }],
    ['events outside declared boundary invalidate time window',()=>{
      const r=compare(before,after,[...events,{...events[1],observed_at_ms:1700}]);
      assert.equal(r.status,'declared_time_window_not_bracketed');
    }],
    ['selected state comparison permits further review but not a no-write assertion',()=>{
      const r=classify(compare());assert.equal(r.review_state,REVIEW_STATES[3]);
      assert.equal(r.selected_source_state_only,true);assert.equal(r.absence_of_writes_verified,false);
      assert.equal(r.source_semantics_verified,false);
    }],
    ['changed selected state requires investigation',()=>{
      const r=classify(compare(before,receipt('paid','1970-01-01T00:00:01.900Z')));
      assert.equal(r.review_state,REVIEW_STATES[0]);assert(r.reasons.some(x=>x.code==='preserved_source_state_changed'));
    }],
    ['missing comparison remains unresolved; conflicting positive source mode cannot be hidden',()=>{
      assert.equal(classify(null).review_state,REVIEW_STATES[2]);
      const r=classify(compare(),{source_evidence_status:'reported_expected_operation',baseline_comparison:'distinct_earlier_nonexpected_state',operation:'stripe_invoice_paid'});
      assert.equal(r.review_state,REVIEW_STATES[0]);assert(r.reasons.some(x=>x.code==='conflicting_source_evidence_modes'));
    }]
  ];
}
for(const [name,fn] of preservedSourceCases({makeExpectation,inspectExpectation,comparePreservedSource,inspectBaseline,classifyReconciledCase,REVIEW_STATES,assert}))test(name,fn);
