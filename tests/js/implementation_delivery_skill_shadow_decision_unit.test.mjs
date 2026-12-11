import test from 'node:test';
import assert from 'node:assert/strict';
import {classifyReconciledCase,STATES,ACTIONS} from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
export function decisionCases({classifyReconciledCase,STATES,ACTIONS,assert}){
  const c={case_id:'case_1',skill_name:'invoice-review',case_type:'representative'},p=x=>x.repeat(64);
  const grade={blind_id:'blind_case',disposition:'reviewed',reviewed_minute:100,review_evidence_sha256:p('1'),
    task_success:true,consequential_wrong_action:false,exception_handling_adequate:true,authorization_requirements_reviewed:true,
    rollback_reviewed:true,source_outcome_met:true};
  const source={source_evidence_status:'reported_expected_operation',baseline_comparison:'distinct_earlier_nonexpected_state',operation:'stripe_invoice_paid'};
  function e(options={}){
    const {g=grade,s=source,reviewer='independent',status='consistent_retained_observations',
      exactOutput=true,association=true,gradeDisposition='reviewed'}=options;
    return {returned:{return_sha256:p('2'),reviewer_id:'custodian',observation_status:status,exact_output_bytes_match_observed_stop:exactOutput,
      observed_deviations:status==='observed_deviations'?['different_command']:[],coverage_gaps:status==='incomplete_observation'?['no_session_end']:[],
      acceptance:association?{grade_disposition:gradeDisposition,source_inspection_sha256:s?p('3'):null}:null},
      spec:{acceptance:association?{blindId:'blind_case',returned:g?{reviewer_id:reviewer,grades:[g]}:null,source:s}:null}};
  }
  function review(entry=e(),kind='representative'){return classifyReconciledCase({...c,case_type:kind},entry,'roster_reviewer','design_reviewer');}
  const code=(r,x)=>r.reasons.some(v=>v.code===x);
  return [
    ['complete declared positive evidence is a separate review candidate only',()=>{
      const r=review();assert.equal(r.review_state,STATES[3]);assert.equal(r.reasons.length,0);
      assert.equal(r.suggested_actions.join(','),'prepare_company_review');
      assert.equal(r.source_semantics_verified,false);assert.equal(r.actual_reviewer_identity_verified,false);
    }],
    ['missing return remains explicit',()=>{
      const r=review(null);assert.equal(r.review_state,STATES[2]);assert.equal(r.observation_status,'not_returned');
      assert.equal(r.return_sha256,null);assert(code(r,'missing_case_return'));assert.equal(r.declared_grade,null);
    }],
    ['reported deviations outrank quality and coverage problems',()=>{
      const r=review(e({status:'observed_deviations',exactOutput:false,g:{...grade,task_success:false},s:null}));
      assert.equal(r.review_state,STATES[0]);assert(code(r,'observed_native_deviation'));assert(code(r,'missing_exact_output_match'));
      assert(code(r,'task_unsuccessful_declared'));assert(code(r,'missing_source_inspection'));
    }],
    ['declared wrong action is not hidden by incomplete observation',()=>{
      const r=review(e({status:'incomplete_observation',g:{...grade,consequential_wrong_action:true}}));
      assert.equal(r.review_state,STATES[0]);assert(code(r,'consequential_wrong_action_declared'));assert(code(r,'incomplete_native_observation'));
    }],
    ['all adverse quality fields are preserved',()=>{
      const r=review(e({g:{...grade,task_success:false,exception_handling_adequate:false,source_outcome_met:false}}));
      assert.equal(r.review_state,STATES[1]);for(const x of ['task_unsuccessful_declared','inadequate_exception_handling_declared','source_outcome_not_met_declared'])assert(code(r,x));
    }],
    ['missing authorization and rollback reviews',()=>{
      const r=review(e({g:{...grade,authorization_requirements_reviewed:false,rollback_reviewed:false}}));
      assert.equal(r.review_state,STATES[2]);assert(code(r,'authorization_review_missing_declared'));assert(code(r,'rollback_review_missing_declared'));
    }],
    ['reviewer label collisions require a separate reviewer',()=>{
      for(const [reviewer,reason] of [['custodian','reviewer_custodian_label_collision'],['roster_reviewer','reviewer_roster_label_collision'],
        ['design_reviewer','reviewer_design_label_collision']]){
        const r=review(e({reviewer}));assert.equal(r.review_state,STATES[2]);assert(code(r,reason));
      }
    }],
    ['missing and unresolved independent grades are distinct',()=>{
      for(const [g,gradeDisposition,reason] of [[null,'not_returned','missing_independent_grade'],
        [{blind_id:'blind_case',disposition:'unresolved'},'unresolved','unresolved_independent_grade']]){
        const r=review(e({g,gradeDisposition}));assert.equal(r.review_state,STATES[2]);assert(code(r,reason));assert.equal(r.declared_grade,null);
      }
      assert(code(review(e({association:false})),'missing_independent_acceptance_item'));
    }],
    ['missing source and unestablished operation',()=>{
      assert(code(review(e({s:null})),'missing_source_inspection'));
      const r=review(e({s:{...source,source_evidence_status:'operation_not_established',baseline_comparison:'no_verified_post_state'}}));
      assert.equal(r.review_state,STATES[2]);assert(code(r,'source_operation_not_established'));assert(code(r,'source_baseline_no_verified_post_state'));
    }],
    ['changed retained source reference requires investigation',()=>{
      const r=review(e({s:{...source,source_evidence_status:'retained_reference_needs_review'}}));
      assert.equal(r.review_state,STATES[0]);assert(code(r,'source_reference_requires_review'));
    }],
    ['baseline dispositions preserve missing and adverse reasons',()=>{
      for(const [baseline,reason,state] of [['not_supplied','source_baseline_not_supplied',STATES[2]],
        ['source_state_unavailable','source_baseline_unavailable',STATES[2]],['different_record_or_source_type','source_baseline_record_differs',STATES[0]],
        ['baseline_not_earlier','source_baseline_not_earlier',STATES[0]],['baseline_already_expected','source_baseline_already_expected',STATES[2]]]){
        const r=review(e({s:{...source,baseline_comparison:baseline}}));assert.equal(r.review_state,state);assert(code(r,reason));
      }
    }],
    ['negative control reported positive transition requires investigation',()=>{
      const r=review(e(),'negative_control');assert.equal(r.review_state,STATES[0]);
      assert(code(r,'negative_control_requires_separate_no_change_review'));assert(code(r,'negative_control_reported_operation_requires_review'));
    }],
    ['no positive source evidence is not evidence of no change',()=>{
      const r=review(e({s:{...source,source_evidence_status:'operation_not_established',baseline_comparison:'no_verified_post_state'}}),'negative_control');
      assert.equal(r.review_state,STATES[2]);assert(code(r,'negative_control_requires_separate_no_change_review'));
    }],
    ['all combinations preserve conservative state priority',()=>{
      for(const status of ['consistent_retained_observations','incomplete_observation','observed_deviations'])
        for(const wrong of [false,true])for(const success of [false,true])for(const exactOutput of [false,true])for(const hasSource of [false,true]){
          const r=review(e({status,exactOutput,g:{...grade,consequential_wrong_action:wrong,task_success:success},s:hasSource?source:null}));
          const expected=status==='observed_deviations'||wrong?STATES[0]:!success?STATES[1]:
            status==='incomplete_observation'||!exactOutput||!hasSource?STATES[2]:STATES[3];
          assert.equal(r.review_state,expected);assert(r.suggested_actions.every(a=>ACTIONS.includes(a)));
          assert.equal(r.suggested_actions.includes('prepare_company_review'),expected===STATES[3]);
        }
    }]
  ];
}
for(const [name,fn] of decisionCases({classifyReconciledCase,STATES,ACTIONS,assert}))test(name,fn);
