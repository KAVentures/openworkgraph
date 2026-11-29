import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import * as R from '../../dashboard/implementation_delivery_skill_release_review.js';
import {portfolioFixtures} from './fixtures/implementation_delivery_skill_portfolio.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function releaseReviewCases({S,D,P,R,assert,portfolioFixtures}){
  const {p,state,repin,scope,project,empty,append,report,row}=portfolioFixtures({S,D,P});
  async function policy(changes={}){
    return R.makeReleasePolicy({policy_id:'policy_v1',policy_record_sha256:p('1'),policy_reviewer_id:'policy_reviewer',
      policy_review_sha256:p('2'),minimum_case_counts:{representative:1,exception:1,boundary:0,negative_control:0},
      minimum_distinct_control_reviewers:2,maximum_release_minutes:30,maximum_control_age_minutes:10,...changes},true);
  }
  async function setup(options={}){
    const s=await scope(),first=await project(s,{assigned:true,statuses:{'draft-invoice':options.historicalRisk?state[0]:state[3]}});
    let l=await append(s,await empty(s),first);
    if(options.historicalRisk){
      const candidate=await project(s,{names:['draft-invoice'],assigned:true,statuses:{'draft-invoice':state[3]},reviewPin:p('f'),minute:116});
      l=await append(s,l,candidate,117);
    }
    const r=await report(s,l,130),pol=await policy(options.policyChanges);
    const h=await R.makeReleaseHistory(s,s.scope_sha256,l,l.ledger_sha256,pol,pol.policy_sha256,[],true);
    return {s,l,r,pol,h,first};
  }
  async function dossier(g,changes={}){
    return R.makeReleaseDossier(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.r,g.r.report_sha256,g.pol,g.pol.policy_sha256,
      {project_id:'project_a',skill_name:'draft-invoice',coordinator_id:'coordinator',dossier_review_sha256:p('3'),
        declared_issued_minute:131,...changes},true);
  }
  function spec(d,domain,changes={}){
    return {domain,reviewer_id:'reviewer_'+(R.DOMAINS.indexOf(domain)%2),review_record_sha256:p('4'),status:'satisfied_declared',
      declared_review_minute:132,evidence_sha256s:[p('5')],reviewed_historical_risk_return_sha256s:domain==='historical_risk_disposition'?
        d.historical_risk_return_sha256s:[],...changes};
  }
  async function controls(d,custom=()=>({})){
    return Promise.all(R.DOMAINS.map(async domain=>{
      const control=await R.makeControlReview(d,d.dossier_sha256,spec(d,domain,custom(domain)),true);
      return {control,control_sha256:control.control_sha256};
    }));
  }
  async function decision(d,c,changes={}){
    return R.makeReleaseDecision(d,d.dossier_sha256,c,{decision:'release_recorded',decision_maker_id:'company_decision_maker',
      external_decision_record_sha256:p('6'),declared_decision_minute:133,declared_valid_until_minute:150,supersedes_decision_sha256:null,...changes},true);
  }
  async function bundle(d,c,v){return R.makeReleaseReturn(d,d.dossier_sha256,c,v,v.decision_sha256,true);}
  async function retain(g,h,v,at=134){return R.appendReleaseReturn(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.pol,g.pol.policy_sha256,h,h.history_sha256,
    {returned:v,return_sha256:v.return_sha256,declared_received_minute:at},true);}
  async function status(g,h,at=140){
    const r=await report(g.s,g.l,at);
    return R.makeReleaseStatus(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,r,r.report_sha256,g.pol,g.pol.policy_sha256,h,h.history_sha256,true);
  }
  async function positive(g){
    const d=await dossier(g),c=await controls(d),v=await decision(d,c),b=await bundle(d,c,v),h=await retain(g,g.h,b);
    return {d,c,v,b,h};
  }
  return [
    ['policy is independently pinned and bounded; no semantic verification',async()=>{
      const v=await policy();await R.inspectReleasePolicy(v,v.policy_sha256);
      assert.equal(v.company_policy_semantics_verified,false);assert.equal(v.execution_authorized,false);
      for(const changes of [{minimum_distinct_control_reviewers:1},{maximum_release_minutes:0},{maximum_control_age_minutes:525601},
        {minimum_case_counts:{representative:0,exception:1,boundary:0,negative_control:0}},
        {minimum_case_counts:{representative:100,exception:1,boundary:0,negative_control:0}}]){
        await assert.rejects(()=>policy(changes));
      }
      const bad=await repin(v,'policy_sha256',{company_policy_semantics_verified:true});await assert.rejects(()=>R.inspectReleasePolicy(bad,bad.policy_sha256));
    }],
    ['dossier contains only current selected assignment and exact original case denominator',async()=>{
      const g=await setup(),d=await dossier(g);await R.inspectReleaseDossier(d,d.dossier_sha256);
      await R.verifyReleaseDossier(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,d,d.dossier_sha256);
      assert.equal(d.case_count,2);assert.equal(d.returned_case_count,2);assert.equal(d.case_type_counts.exception,1);
      assert.equal(d.coverage_deficits.length,0);assert.equal(d.original_project_evidence_included,false);
      assert(!S.canonical(d).includes('review-invoice'));assert(!S.canonical(d).includes('unselected-skill'));
      for(const changes of [{skill_name:'review-invoice'},{skill_name:'unselected-skill'},{coordinator_id:'custodian'},{declared_issued_minute:129}]){
        await assert.rejects(()=>dossier(g,changes));
      }
    }],
    ['dossier shape and exact source lineage cannot be resealed into another assignment',async()=>{
      const g=await setup(),d=await dossier(g);
      for(const changes of [{case_count:3},{returned_case_count:1},{historical_risk_return_count:1},{execution_authorized:true},
        {desired_package_sha256:p('9')},{required_control_domains:R.DOMAINS.slice(1)}]){
        const bad=await repin(d,'dossier_sha256',changes);await assert.rejects(()=>R.inspectReleaseDossier(bad,bad.dossier_sha256));
      }
      const forged=await repin(d,'dossier_sha256',{desired_skill_sha256:p('0')});
      await R.inspectReleaseDossier(forged,forged.dossier_sha256);
      await assert.rejects(()=>R.verifyReleaseDossier(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,forged,forged.dossier_sha256));
    }],
    ['historical adverse findings must all be explicitly reviewed',async()=>{
      const g=await setup({historicalRisk:true}),d=await dossier(g);
      assert.equal(d.historical_risk_return_count,1);assert.equal(d.historical_risk_return_sha256s[0],g.first.project_return_sha256);
      await assert.rejects(()=>R.makeControlReview(d,d.dossier_sha256,spec(d,'historical_risk_disposition',{reviewed_historical_risk_return_sha256s:[]}),true));
      await assert.rejects(()=>R.makeControlReview(d,d.dossier_sha256,spec(d,'company_authorization',{reviewed_historical_risk_return_sha256s:d.historical_risk_return_sha256s}),true));
      const c=await controls(d);const v=await decision(d,c);assert.equal(v.release_record_blockers.length,0);
      assert.equal(v.production_approval_granted,false);
    }],
    ['controls require separate reviewer labels, evidence and correct declared time',async()=>{
      const g=await setup(),d=await dossier(g);
      for(const changes of [{reviewer_id:'custodian'},{reviewer_id:'coordinator'},{reviewer_id:'owner_a'},
        {evidence_sha256s:[]},{evidence_sha256s:[p('5'),p('5')]},{evidence_sha256s:[p('6'),p('5')]},{declared_review_minute:130}]){
        await assert.rejects(()=>R.makeControlReview(d,d.dossier_sha256,spec(d,'company_authorization',changes),true));
      }
      const c=await R.makeControlReview(d,d.dossier_sha256,spec(d,'company_authorization',{status:'unresolved',evidence_sha256s:[]}),true);
      assert.equal(c.status,'unresolved');assert.equal(c.original_review_evidence_included,false);
    }],
    ['release requires complete independent controls and sufficient distinct reviewers',async()=>{
      const g=await setup(),d=await dossier(g),c=await controls(d);
      await assert.rejects(()=>decision(d,c.slice(1)));await assert.rejects(()=>decision(d,[...c,c[0]]));
      const one=await controls(d,()=>({reviewer_id:'one_reviewer'}));await assert.rejects(()=>decision(d,one));
      const blocked=await controls(d,t=>t==='company_authorization'?{status:'blocked_declared'}:{});
      await assert.rejects(()=>decision(d,blocked));
      const unresolved=await controls(d,t=>t==='company_authorization'?{status:'unresolved'}:{});
      await assert.rejects(()=>decision(d,unresolved));
      const v=await decision(d,c);assert.equal(v.distinct_satisfied_control_reviewer_count,2);
      assert.equal(v.declared_external_release_decision,true);assert.equal(v.execution_authorized,false);
    }],
    ['case coverage deficits prevent positive release but allow deferred decisions',async()=>{
      const g=await setup({policyChanges:{minimum_case_counts:{representative:1,exception:1,boundary:1,negative_control:1}}}),d=await dossier(g),c=await controls(d);
      assert.equal(d.coverage_deficits.length,2);
      await assert.rejects(()=>decision(d,c));
      const v=await decision(d,c,{decision:'defer',declared_valid_until_minute:null});
      assert(v.release_record_blockers.includes('declared_case_coverage_insufficient'));
      assert.equal(v.declared_external_release_decision,false);
    }],
    ['stale controls, future reviews and invalid validity windows refused',async()=>{
      const g=await setup(),d=await dossier(g),c=await controls(d);
      for(const changes of [{declared_decision_minute:131},{declared_decision_minute:143},{declared_valid_until_minute:133},
        {declared_valid_until_minute:164},{decision_maker_id:'reviewer_0'},{decision_maker_id:'custodian'},{decision_maker_id:'owner_a'}]){
        await assert.rejects(()=>decision(d,c,changes));
      }
      const v=await decision(d,c,{decision:'defer',declared_decision_minute:143,declared_valid_until_minute:null});
      assert(v.release_record_blockers.includes('control_review_age_exceeded'));
      await assert.rejects(()=>decision(d,c,{decision:'defer'}));
    }],
    ['current release declaration preserves all assignment denominators and expires exactly',async()=>{
      const g=await setup(),x=await positive(g),a=await status(g,x.h,149),b=await status(g,x.h,150);
      assert.equal(a.assignment_count,5);assert.equal(a.release_state_counts.declared_release_current,1);
      assert.equal(a.release_state_counts.not_candidate,4);assert.equal(b.release_state_counts.declared_release_expired,1);
      assert.equal(a.execution_authorized,false);assert.equal(row(a,'project_a','draft-invoice').production_approval_granted,false);
      const r=await report(g.s,g.l,149);
      await R.verifyReleaseStatus(a,a.report_sha256,g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,r,r.report_sha256,g.pol,g.pol.policy_sha256,x.h,x.h.history_sha256);
    }],
    ['suspension and revocation supersede exact earlier release and never authorize work',async()=>{
      const g=await setup(),x=await positive(g);
      const suspend=await decision(x.d,[],{decision:'suspend',declared_decision_minute:135,declared_valid_until_minute:null,supersedes_decision_sha256:x.v.decision_sha256});
      const sb=await bundle(x.d,[],suspend),h=await retain(g,x.h,sb,136),s=await status(g,h);
      assert.equal(s.release_state_counts.declared_suspended,1);
      const revoke=await decision(x.d,[],{decision:'revoke',declared_decision_minute:137,declared_valid_until_minute:null,supersedes_decision_sha256:suspend.decision_sha256});
      const rb=await bundle(x.d,[],revoke),next=await retain(g,h,rb,138),r=await status(g,next);
      assert.equal(r.release_state_counts.declared_revoked,1);assert.equal(next.retained_decision_count,3);
      await assert.rejects(()=>retain(g,next,sb,139));
    }],
    ['wrong prior decision, duplicate or older declared receipt refused',async()=>{
      const g=await setup(),x=await positive(g);
      for(const changes of [{supersedes_decision_sha256:null},{supersedes_decision_sha256:p('0')},{declared_decision_minute:132,supersedes_decision_sha256:x.v.decision_sha256}]){
        const v=await decision(x.d,x.c,{decision:'reject',declared_valid_until_minute:null,...changes}),b=await bundle(x.d,x.c,v);
        await assert.rejects(()=>retain(g,x.h,b,138));
      }
      await assert.rejects(()=>retain(g,x.h,x.b,138));
      const v=await decision(x.d,[],{decision:'defer',declared_valid_until_minute:null,supersedes_decision_sha256:x.v.decision_sha256});
      const b=await bundle(x.d,[],v);await assert.rejects(()=>retain(g,x.h,b,134));
    }],
    ['new project review invalidates prior decision even if same package remains',async()=>{
      const g=await setup(),x=await positive(g);
      const v=await project(g.s,{names:['draft-invoice'],assigned:true,statuses:{'draft-invoice':state[3]},reviewPin:p('f'),minute:135});
      const l=await append(g.s,g.l,v,136),next={...g,l},r=await status(next,x.h);
      assert.equal(r.release_state_counts.prior_decision_stale,1);
      assert.equal(row(r,'project_a','draft-invoice').current_review_matches_declared_decision,false);
      await R.verifyReleaseDossier(g.s,g.s.scope_sha256,l,l.ledger_sha256,x.d,x.d.dossier_sha256);
    }],
    ['policy change retains history, invalidates old release and forbids policy resurrection',async()=>{
      const g=await setup(),x=await positive(g),pol=await policy({policy_id:'policy_v2',policy_record_sha256:p('9')});
      const h=await R.rebindReleaseHistory(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.pol,g.pol.policy_sha256,x.h,x.h.history_sha256,pol,pol.policy_sha256,true);
      assert.equal(h.policy_versions.length,2);assert.equal(h.retained_decision_count,1);
      const next={...g,pol},r=await status(next,h);assert.equal(r.release_state_counts.prior_decision_stale,1);
      await assert.rejects(()=>R.rebindReleaseHistory(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,pol,pol.policy_sha256,h,h.history_sha256,g.pol,g.pol.policy_sha256,true));
      const stale=await decision(x.d,x.c,{supersedes_decision_sha256:x.v.decision_sha256,declared_decision_minute:135});
      const staleBundle=await bundle(x.d,x.c,stale);await assert.rejects(()=>retain(next,h,staleBundle,136));
      const d=await dossier(next),c=await controls(d),v=await decision(d,c,{supersedes_decision_sha256:x.v.decision_sha256,declared_decision_minute:135});
      const latest=await retain(next,h,await bundle(d,c,v),136);
      assert.equal((await status(next,latest)).release_state_counts.declared_release_current,1);
    }],
    ['history cannot be rewritten by resealing or replayed under foreign portfolio prefix',async()=>{
      const g=await setup(),x=await positive(g),bad=await repin(x.h,'history_sha256',{retained_decision_count:0});
      await assert.rejects(()=>R.inspectReleaseHistory(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.pol,g.pol.policy_sha256,bad,bad.history_sha256));
      const badVersions=await repin(x.h,'history_sha256',{policy_versions:[]});
      await assert.rejects(()=>R.inspectReleaseHistory(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.pol,g.pol.policy_sha256,badVersions,badVersions.history_sha256));
      const emptyLedger=await empty(g.s);
      await assert.rejects(()=>R.inspectReleaseHistory(g.s,g.s.scope_sha256,emptyLedger,emptyLedger.ledger_sha256,g.pol,g.pol.policy_sha256,x.h,x.h.history_sha256));
      await assert.rejects(()=>status(g,x.h,133));
    }],
    ['decision bundle cannot change reviewed control or claim verified authority',async()=>{
      const g=await setup(),x=await positive(g);
      const bad=await repin(x.b,'return_sha256',{production_approval_granted:true});await assert.rejects(()=>R.inspectReleaseReturn(bad,bad.return_sha256));
      const altered=await repin(x.v,'decision_sha256',{declared_valid_until_minute:151});
      await assert.rejects(()=>R.inspectReleaseDecision(x.d,x.d.dossier_sha256,x.c,altered,x.v.decision_sha256));
      await assert.rejects(()=>R.inspectReleaseDecision(x.d,x.d.dossier_sha256,x.c.slice(1),x.v,x.v.decision_sha256));
    }],
    ['explicit confirmation required for independent reviews and release records',async()=>{
      const g=await setup(),d=await dossier(g),c=await controls(d);
      await assert.rejects(()=>R.makeControlReview(d,d.dossier_sha256,spec(d,R.DOMAINS[0]),false));
      await assert.rejects(()=>R.makeReleaseDecision(d,d.dossier_sha256,c,{decision:'release_recorded'},false));
      await assert.rejects(()=>R.makeReleaseHistory(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.pol,g.pol.policy_sha256,[],false));
    }]
  ];
}
for(const [name,fn] of releaseReviewCases({S,D,P,R,assert,portfolioFixtures}))test(name,fn);
