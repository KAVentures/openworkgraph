import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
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
import {remediationFixtures} from './fixtures/implementation_delivery_skill_remediation.mjs';
import {mixedFixtures} from './fixtures/implementation_delivery_skill_mixed_review.mjs';
import {mixedFleetFixtures} from './fixtures/implementation_delivery_skill_mixed_fleet.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function shadowRosterCases({S,Z,L,B,F,R,C,M,Q,J,H,assert,remediationFixtures,mixedFixtures,mixedFleetFixtures}){
  const {scenario,following,append,report,handoffSpec,p,repin}=mixedFleetFixtures({S,Z,L,B,F,R,C,M,Q,J,remediationFixtures,mixedFixtures});
  async function setup(){
    const g=await scenario(),inputs=await following(g),ledger=await append(g,g.ledger,{independent:true}),r=await report(g,ledger,inputs);
    const handoff=await J.makeShadowDesignHandoff(inputs,ledger,ledger.ledger_sha256,r,r.report_sha256,handoffSpec(r),true);
    const common=[inputs,ledger,ledger.ledger_sha256,r,r.report_sha256,handoff,handoff.handoff_sha256];
    const originalBundle=g.f.inputs.order.original_project_bundle,local=[handoff,handoff.handoff_sha256,
      originalBundle,originalBundle.bundle_sha256,originalBundle.handoff_sha256,g.f.final,g.f.final.audit_sha256];
    const makeCase=(id,skill,type,task,toolPin,count)=>({case_id:id,skill_name:skill,case_type:type,task_sha256:p(task),
      policy_record_sha256:p('6'),reviewed_tool_names_sha256:toolPin,reviewed_tool_count:count,review_rubric_sha256:p('7'),
      source_check_spec_sha256:p('8'),case_review_sha256:p('9')});
    const toolPin=await H.reviewedToolScopeDigest(['Read','mcp__source__lookup']),empty=await H.reviewedToolScopeDigest([]);
    const cases=[makeCase('invoice_primary','invoice-review','representative','a',toolPin,2),
      makeCase('followup_primary','customer-followup','representative','b',empty,0),
      makeCase('invoice_exception','invoice-review','exception','c',toolPin,2),
      makeCase('invoice_negative','invoice-review','negative_control','d',empty,0)];
    return {g,inputs,ledger,r,handoff,common,local,spec:{reviewer_id:'case_reviewer',review_record_sha256:p('f'),cases}};
  }
  async function make(x,spec=x.spec){return H.makeShadowCaseRoster(...x.common,spec,true);}
  return [
    ['canonical reviewed tool scope binds exact distinct names independent of order',async()=>{
      assert.equal(await H.reviewedToolScopeDigest(['Read','mcp__source__lookup']),await H.reviewedToolScopeDigest(['mcp__source__lookup','Read']));
      assert.equal(await H.reviewedToolScopeDigest([]),await S.digest([]));
      for(const names of [['Read','Read'],['Read\nBash'],['--tool'],[''],['a'.repeat(161)],Array.from({length:101},(_,i)=>'t'+i)]){
        await assert.rejects(()=>H.reviewedToolScopeDigest(names));
      }
    }],
    ['complete selected roster binds all reviewed cases to exact desired package and latest audit',async()=>{
      const x=await setup(),v=await make(x);
      assert.equal(v.selected_skill_count,2);assert.equal(v.case_count,4);assert.equal(v.declared_case_type_counts.representative,2);
      assert.equal(v.declared_case_type_counts.exception,1);assert.equal(v.declared_case_type_counts.negative_control,1);
      assert.equal(v.following_audit_sha256,x.g.f.final.audit_sha256);assert.equal(v.bundle_sha256,x.g.f.inputs.bundlePin);
      assert.equal(v.actual_shadow_test_authorized,false);assert.equal(v.case_representativeness_verified,false);
      assert.equal(v.skill_invocation_verified,false);assert.equal(v.business_outcome_verified,false);
      assert.equal(v.skills[0].skill_name,'customer-followup');assert.equal(v.skills[0].desired_package_sha256,x.g.f.fixture.missing.packagePin);
      await H.verifyShadowCaseRoster(v,v.roster_sha256,...x.common);
      const local=await H.inspectRosterForLocalProject(v,v.roster_sha256,...x.local);
      assert.equal(local.coordinator_full_private_review_reconstructed,false);
      for(const value of ['PRIVATE library note','Draft original invoice','Draft revised invoice','mcp__source__lookup','"Read"','PRIVATE unrelated project instructions'])assert(!S.canonical(v).includes(value));
    }],
    ['roster case ordering canonicalizes independently reviewed declarations',async()=>{
      const x=await setup(),a=await make(x),b=await make(x,{...x.spec,cases:x.spec.cases.slice().reverse()});
      assert.equal(a.roster_sha256,b.roster_sha256);
      const reordered=await repin(a,'roster_sha256',{cases:a.cases.slice().reverse()});
      await assert.rejects(()=>H.inspectRosterForLocalProject(reordered,reordered.roster_sha256,...x.local));
    }],
    ['every selected skill must have its own representative case',async()=>{
      const x=await setup(),cases=x.spec.cases;
      for(const bad of [[],cases.filter(c=>c.skill_name!=='customer-followup'),
        cases.map(c=>c.skill_name==='customer-followup'?{...c,case_type:'boundary'}:c)]){
        await assert.rejects(()=>make(x,{...x.spec,cases:bad}));
      }
    }],
    ['duplicate case IDs or exact task for same skill cannot inflate case denominator',async()=>{
      const x=await setup(),c=x.spec.cases[0];
      await assert.rejects(()=>make(x,{...x.spec,cases:[...x.spec.cases,c]}));
      await assert.rejects(()=>make(x,{...x.spec,cases:[...x.spec.cases,{...c,case_id:'duplicate_task'}]}));
    }],
    ['invalid case fields, wrong skill, type, tool count and missing independent pins refused',async()=>{
      const x=await setup(),c=x.spec.cases[0];
      for(const update of [{skill_name:'unrelated-skill'},{case_type:'auto_execute'},{reviewed_tool_count:101},{reviewed_tool_count:true},
        {task_sha256:''},{policy_record_sha256:''},{review_rubric_sha256:''},{source_check_spec_sha256:''},
        {case_review_sha256:''},{case_id:'../unsafe'},{task_text:'private content'}]){
        await assert.rejects(()=>make(x,{...x.spec,cases:[{...c,...update},...x.spec.cases.slice(1)]}));
      }
    }],
    ['repinned skill metadata, audit binding, false counts and authority cannot pass local inspection',async()=>{
      const x=await setup(),v=await make(x);
      for(const update of [{project_binding_sha256:p('0')},{actual_shadow_test_authorized:true},{other_project_material_included:true},
        {case_count:99},{declared_case_type_counts:{...v.declared_case_type_counts,exception:2}},
        {skills:[{...v.skills[0],desired_skill_sha256:p('0')},v.skills[1]]},
        {skills:[{...v.skills[0],desired_package_sha256:v.skills[1].desired_package_sha256},v.skills[1]]}]){
        const bad=await repin(v,'roster_sha256',update);
        await assert.rejects(()=>H.inspectRosterForLocalProject(bad,bad.roster_sha256,...x.local));
      }
    }],
    ['independently repinned handoff cannot assert execution permission locally',async()=>{
      const x=await setup(),v=await make(x),h=await repin(x.handoff,'handoff_sha256',{actual_shadow_test_authorized:true});
      const roster=await repin(v,'roster_sha256',{shadow_design_handoff_sha256:h.handoff_sha256});
      await assert.rejects(()=>H.inspectRosterForLocalProject(roster,roster.roster_sha256,h,h.handoff_sha256,...x.local.slice(2)));
    }],
    ['original local audit and independently retained bundle pins must match',async()=>{
      const x=await setup(),v=await make(x);
      await assert.rejects(()=>H.inspectRosterForLocalProject(v,p('0'),...x.local));
      await assert.rejects(()=>H.inspectRosterForLocalProject(v,v.roster_sha256,...x.local.slice(0,5),x.g.f.before,x.g.f.before.audit_sha256));
      await assert.rejects(()=>H.inspectRosterForLocalProject(v,v.roster_sha256,x.local[0],x.local[1],x.local[2],p('0'),...x.local.slice(4)));
    }],
    ['later supersession invalidates earlier handoff and roster under current report',async()=>{
      const x=await setup(),v=await make(x),newer=await append(x.g,x.ledger,{completed:1,minute:137,prior:x.ledger.returns[0].return_sha256});
      await assert.rejects(()=>H.verifyShadowCaseRoster(v,v.roster_sha256,x.inputs,newer,newer.ledger_sha256,...x.common.slice(3)));
      await assert.rejects(()=>H.makeShadowCaseRoster(...x.common,x.spec,false));
    }]
  ];
}
for(const [name,fn] of shadowRosterCases({S,Z,L,B,F,R,C,M,Q,J,H,assert,remediationFixtures,mixedFixtures,mixedFleetFixtures}))test(name,fn);
