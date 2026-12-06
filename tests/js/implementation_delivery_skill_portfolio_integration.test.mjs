import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto,createHash} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as F from '../../dashboard/implementation_delivery_skill_fleet.js';
import * as R from '../../dashboard/implementation_delivery_skill_remediation.js';
import * as C from '../../dashboard/implementation_delivery_skill_batch.js';
import * as M from '../../dashboard/implementation_delivery_skill_mixed_review.js';
import * as Q from '../../dashboard/implementation_delivery_skill_followup.js';
import * as J from '../../dashboard/implementation_delivery_skill_mixed_fleet.js';
import * as H from '../../dashboard/implementation_delivery_skill_shadow_roster.js';
import * as V from '../../dashboard/implementation_delivery_skill_shadow_return.js';
import * as A from '../../dashboard/implementation_delivery_acceptance.js';
import {createObserver} from '../../shared/native_client_observation.mjs';
import {bundleBody} from '../../shared/native_client_observation_bundle.mjs';
import {remediationFixtures} from './fixtures/implementation_delivery_skill_remediation.mjs';
import {mixedFixtures} from './fixtures/implementation_delivery_skill_mixed_review.mjs';
import {mixedFleetFixtures} from './fixtures/implementation_delivery_skill_mixed_fleet.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import {shadowReturnFixtures} from './fixtures/implementation_delivery_skill_shadow_return.mjs';

export function portfolioIntegrationCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,D,P,assert,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,shadowReturnFixtures,hashText}){
  const {setup,entry,p,repin}=shadowReturnFixtures({S,Z,L,B,F,R,C,M,Q,J,H,V,A,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,hashText});
  async function scenario(withReturn=false){
    const g=await setup(),{basis,specs,fleetInputs,fleetLedger,fleetReport}=g,entries=withReturn?[await entry(basis,specs[0])]:[];
    const report=await V.makeCaseReport(basis,entries,true),review=await D.makeImplementationReview(basis,entries,report,report.report_sha256,true);
    const scope=await P.makePortfolioScope(fleetInputs,fleetLedger,fleetLedger.ledger_sha256,fleetReport,fleetReport.report_sha256,true);
    return {g,basis,entries,report,review,scope};
  }
  async function make(x,action=null){
    return P.makeProjectReturn(x.scope,x.scope.scope_sha256,x.basis,x.entries,x.report,x.report.report_sha256,
      x.review,x.review.review_sha256,[],action,action?.handoff_sha256??null,
      {custodian_id:'project_custodian',review_record_sha256:p('d'),declared_review_minute:150},true);
  }
  return [
    ['original mixed fleet scope includes unselected and unreviewed assignments',async()=>{
      const x=await scenario(),{g,scope}=x;
      assert.equal(scope.assignment_count,g.fleetReport.assignment_count);assert.equal(scope.eligible_assignment_count,g.fleetReport.candidate_for_separate_shadow_design_count);
      await P.verifyPortfolioScope(scope,scope.scope_sha256,g.fleetInputs,g.fleetLedger,g.fleetLedger.ledger_sha256,g.fleetReport,g.fleetReport.report_sha256);
      assert(!S.canonical(scope).includes('original_review_bundle'));assert(!S.canonical(scope).includes('PRIVATE'));
      assert.equal(scope.production_approval_granted,false);
    }],
    ['minimized project export reconstructs exact original review even with all cases missing',async()=>{
      const x=await scenario(),v=await make(x);
      assert.equal(v.skill_count,x.basis.roster.selected_skill_count);assert.equal(v.case_count,x.basis.roster.case_count);
      assert.equal(v.returned_case_count,0);assert.equal(v.original_project_evidence_recomputed_by_exporter,true);
      assert.equal(v.original_project_evidence_included,false);assert.equal(v.original_case_ids_included,false);
      assert(!S.canonical(v).includes('case_0'));assert(!S.canonical(v).includes('PRIVATE'));
      await P.inspectProjectReturn(x.scope,x.scope.scope_sha256,v,v.project_return_sha256);
    }],
    ['selected action handoff joins original project summary and company report',async()=>{
      const x=await scenario(),skill=x.review.skills[0];
      const h=await D.makeImplementationActionHandoff(x.basis,x.entries,x.report,x.report.report_sha256,x.review,x.review.review_sha256,
        {reviewer_id:'action_reviewer',review_record_sha256:p('a'),selected_actions:[{skill_name:skill.skill_name,
          desired_package_sha256:skill.desired_package_sha256,action:'repeat_shadow_case',owner_id:'owner_a',action_review_sha256:p('b'),declared_due_minute:155}]},true);
      const v=await make(x,h),l=await P.makePortfolioLedger(x.scope,x.scope.scope_sha256,[],true);
      const next=await P.appendProjectReturn(x.scope,x.scope.scope_sha256,l,l.ledger_sha256,{project_return:v,project_return_sha256:v.project_return_sha256,
        declared_received_minute:151,supersedes:P.currentSupersession(l,v)},true);
      const r=await P.makePortfolioReport(x.scope,x.scope.scope_sha256,next,next.ledger_sha256,160,true);
      assert.equal(r.assignment_count,x.g.fleetReport.assignment_count);
      assert.equal(r.reviewed_assignment_count,x.basis.roster.selected_skill_count);assert.equal(r.reviewed_case_count,x.basis.roster.case_count);
      assert.equal(r.assigned_action_count,1);assert.equal(r.action_due_counts.past_declared_due,1);assert.equal(r.production_approval_granted,false);
      assert.equal(r.original_project_evidence_recomputed_by_portfolio,false);
    }],
    ['new project review cannot be exported to a different mixed fleet scope',async()=>{
      const x=await scenario(),bad=await repin(x.scope,'scope_sha256',{mixed_fleet_report_sha256:p('0')});
      await assert.rejects(()=>make({...x,scope:bad}));
      const wrong=await repin(x.review,'review_sha256',{production_approval_granted:true});
      await assert.rejects(()=>make({...x,review:wrong}));
    }],
    ['one returned native observation preserves incomplete and missing cases in company summary',async()=>{
      const x=await scenario(true),v=await make(x);
      assert.equal(v.returned_case_count,1);assert.equal(v.case_count,x.basis.roster.case_count);
      assert(v.rows.some(r=>r.reason_counts.some(q=>q.code==='incomplete_native_observation')));
      assert(v.rows.some(r=>r.reason_counts.some(q=>q.code==='missing_case_return')));
    }]
  ];
}
for(const [name,fn] of portfolioIntegrationCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,D,P,assert,createObserver,bundleBody,
  remediationFixtures,mixedFixtures,mixedFleetFixtures,shadowReturnFixtures,hashText:text=>createHash('sha256').update(text).digest('hex')}))test(name,fn);
