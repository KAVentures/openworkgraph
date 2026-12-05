import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as F from '../../dashboard/implementation_delivery_skill_fleet.js';
import * as R from '../../dashboard/implementation_delivery_skill_remediation.js';
import * as C from '../../dashboard/implementation_delivery_skill_followup.js';
import {remediationFixtures} from './fixtures/implementation_delivery_skill_remediation.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function followupCases({S,Z,L,B,F,R,C,assert}){
  const {p,FLAGS,SAFETY,states,fixture,decision,plan,order,repin,receiptFor}=remediationFixtures({S,Z,L,B,F,R});
  async function checkpoint(inputs,ledger=inputs.ledger,minute=inputs.report.declared_review_minute){
    const report=await F.reviewFleet(inputs.scope,inputs.scopePin,ledger,ledger.ledger_sha256,minute,true);
    return F.makeFleetCheckpoint(inputs.scope,inputs.scopePin,ledger,ledger.ledger_sha256,report,report.report_sha256,true);
  }
  async function scenario(decisions=null){
    const f=await fixture(),pp=await plan(f,decisions),cp=await checkpoint(f.inputs),
      baseline=await C.makeFollowupBaseline(f.inputs.library,f.inputs.libraryPin,cp,cp.checkpoint_sha256,pp,pp.plan_sha256,true);
    return {f,pp,cp,baseline};
  }
  async function append(g,ledger,id,run,minute,options={}){
    const scope=g.f.inputs.scope,project=scope.projects.find(p=>p.project_id===id);
    const old=ledger.returns.filter(r=>r.project_id===id).at(-1),request=await F.makeFleetAuditRequest(scope,scope.scope_sha256,id,true);
    const rows=project.packages.map((r,i)=>{
      const state=options.states?.[i]??(project.client==='claude_code'?states[0]:states[5]);
      const same=state===states[0],different=state===states[2];
      return {skill_name:r.skill_name,package_sha256:r.package_sha256,desired_skill_sha256:r.desired_skill_sha256,desired_skill_bytes:r.desired_skill_bytes,
        state,current_skill_sha256:same?r.desired_skill_sha256:different?p('e'):null,current_skill_bytes:same?r.desired_skill_bytes:different?100:null};
    });
    const audit=await S.seal(B.AUDIT,{bundle_sha256:project.bundle_sha256,handoff_sha256:project.handoff_sha256,intake_sha256:project.intake_sha256,
      project_id:id,client:project.client,project_binding_sha256:project.client==='claude_code'?(options.binding??p('d')):null,
      selected_package_count:rows.length,rows,state_counts:Object.fromEntries(states.map(s=>[s,rows.filter(r=>r.state===s).length])),
      project_files_read_only:true,unrelated_skill_inventory_inspected:false,actual_installed_version_verified:false,project_identity_verified:false,
      client_discovery_verified:false,skill_invocation_verified:false,installation_performed:false,...SAFETY},'audit_sha256');
    const capture=await S.seal(F.CAPTURE,{scope_sha256:scope.scope_sha256,request_sha256:request.request_sha256,project_id:id,operator_id:'operator_a',
      run_id:run.repeat(32),declared_capture_minute:minute,audit,audit_sha256:audit.audit_sha256,fresh_local_read_declared:true,
      local_clock_independently_verified:false,includes_private_instruction_text:false,...FLAGS},'capture_sha256');
    const returned=await F.prepareFleetReturn(scope,scope.scope_sha256,capture,capture.capture_sha256,
      {declared_received_minute:options.received??minute,supersedes_return_sha256:old?.return_sha256??null},true);
    return F.appendFleetReturn(ledger,ledger.ledger_sha256,scope,scope.scope_sha256,returned,returned.return_sha256,true);
  }
  function inputs(g,following=g.cp,preparations=[]){
    return {library:g.f.inputs.library,libraryPin:g.f.inputs.libraryPin,baseline:g.baseline,baselinePin:g.baseline.baseline_sha256,
      following,followingPin:following.checkpoint_sha256,preparations};
  }
  async function review(g,ledger=g.cp.ledger,minute=130,preparations=[]){
    const cp=await checkpoint(g.f.inputs,ledger,minute);return C.reviewFollowup(inputs(g,cp,preparations),true);
  }
  const row=(r,id,name)=>r.rows.find(x=>x.project_id===id&&x.skill_name===name);
  async function preparation(g){
    const o=await R.makeProjectRemediationOrder(g.f.inputs,g.f.candidates,g.f.candidates.candidates_sha256,g.pp,g.pp.plan_sha256,'project_a',true);
    const receipt=await receiptFor(o);
    return {project_id:'project_a',receipt,receiptPin:receipt.preparation_sha256};
  }
  return [
    ['baseline binds the original reviewed plan and complete checkpoint without instruction text',async()=>{
      const g=await scenario(),b=g.baseline;
      assert.equal(b.assignment_count,4);assert.equal(b.selected_decision_count,4);assert.equal(b.original_private_library_included,false);
      assert.equal(b.approval_restored,false);assert.equal(b.execution_authorized,false);
      for(const value of ['PRIVATE library note','PRIVATE project note','PRIVATE unrelated project instructions','Draft revised invoice'])assert(!S.canonical(b).includes(value));
      await C.inspectFollowupBaseline(b,b.baseline_sha256,g.f.inputs.library,g.f.inputs.libraryPin);
      await assert.rejects(()=>C.inspectFollowupBaseline(b,p('0'),g.f.inputs.library,g.f.inputs.libraryPin));
      const forged=await repin(b,'baseline_sha256',{approval_restored:true});
      await assert.rejects(()=>C.inspectFollowupBaseline(forged,forged.baseline_sha256,g.f.inputs.library,g.f.inputs.libraryPin));
    }],
    ['retained original report is not evidence that reviewed actions happened',async()=>{
      const g=await scenario(),r=await review(g);
      assert.equal(r.assignment_count,4);assert.equal(r.preview_operation_count,2);assert.equal(r.preview_with_new_exact_file_count,0);
      assert.equal(r.observation_counts.no_new_capture,4);assert.equal(r.task_counts.await_fresh_audit,3);
      assert.equal(r.task_counts.manual_evaluation_not_established,1);
      assert.equal(r.remediation_execution_verified,false);assert.equal(r.deployment_verified,false);
      await C.verifyFollowupReport(r,r.followup_sha256,inputs(g));
    }],
    ['fresh observations after original plan preserve separate audit and invocation tasks',async()=>{
      const g=await scenario();let l=await append(g,g.cp.ledger,'project_a','3',131);
      l=await append(g,l,'project_b','4',132);
      l=await append(g,l,'project_c','5',133);
      const r=await review(g,l,140);
      assert.equal(r.preview_with_new_exact_file_count,2);assert.equal(r.observation_counts.new_exact_desired_file,3);
      assert.equal(r.task_counts.review_file_match_separately,2);assert.equal(r.task_counts.fresh_audit_returned,1);
      assert.equal(r.task_counts.manual_evaluation_not_established,1);assert.equal(r.observation_counts.unsupported_file_audit,1);
      assert.equal(r.preview_with_returned_preparation_count,0);
      assert.equal(r.causal_improvement_verified,false);assert(r.rows.every(x=>x.actual_action_performed_verified===false));
    }],
    ['preparation receipts count separately from later actual file observations',async()=>{
      const g=await scenario(),prep=await preparation(g),r=await review(g,g.cp.ledger,130,[prep]);
      assert.equal(r.returned_preparation_project_count,1);assert.equal(r.preview_with_returned_preparation_count,2);
      assert.equal(r.preview_with_new_exact_file_count,0);
      assert.equal(row(r,'project_a','invoice-review').preparation_state,'declared_preparation_returned');
      const l=await append(g,g.cp.ledger,'project_a','3',131,{states:[states[1],states[0]]});
      const next=await review(g,l,140,[prep]);
      assert.equal(next.preview_with_returned_preparation_count,2);assert.equal(next.preview_with_new_exact_file_count,1);
      assert.equal(next.task_counts.file_discrepancy_remains,1);
      assert.equal(next.remediation_execution_verified,false);
    }],
    ['same-minute capture or changed binding cannot establish a later file match',async()=>{
      const g=await scenario();let l=await append(g,g.cp.ledger,'project_a','3',130);
      let r=await review(g,l,140);
      assert.equal(r.observation_counts.capture_not_strictly_after_review,2);assert.equal(r.preview_with_new_exact_file_count,0);
      l=await append(g,l,'project_a','4',141,{binding:p('a')});r=await review(g,l,142);
      assert.equal(r.observation_counts.project_binding_changed,2);assert.equal(r.preview_with_new_exact_file_count,0);
    }],
    ['delayed receipt cannot make old capture fresh and stale new captures remain stale',async()=>{
      const g=await scenario();let l=await append(g,g.cp.ledger,'project_a','3',125,{received:141});
      let r=await review(g,l,145);assert.equal(r.observation_counts.capture_not_strictly_after_review,2);
      l=await append(g,l,'project_a','4',150,{received:210});
      r=await review(g,l,211);assert.equal(r.observation_counts.new_capture_stale,2);
      assert.equal(r.preview_with_new_exact_file_count,0);
    }],
    ['fresh exact then changed later file uses latest retained capture only',async()=>{
      const g=await scenario();let l=await append(g,g.cp.ledger,'project_a','3',131);
      l=await append(g,l,'project_a','4',135,{states:[states[2],states[4]]});
      const r=await review(g,l,140);assert.equal(r.observation_counts.new_different_file,1);
      assert.equal(r.observation_counts.new_unsafe_path,1);assert.equal(r.preview_with_new_exact_file_count,0);
      assert.equal(r.task_counts.file_discrepancy_remains,2);
    }],
    ['following history must be append-only even if valid independently repinned history',async()=>{
      const g=await scenario(),s=g.f.inputs.scope;
      const shorter=await F.makeFleetLedger(s,s.scope_sha256,[g.cp.ledger.returns[0]],true);
      const c=await checkpoint(g.f.inputs,shorter,140);
      await assert.rejects(()=>C.reviewFollowup(inputs(g,c),true));
      const reordered=await F.makeFleetLedger(s,s.scope_sha256,g.cp.ledger.returns.slice().reverse(),true),
        other=await checkpoint(g.f.inputs,reordered,140);
      await assert.rejects(()=>C.reviewFollowup(inputs(g,other),true));
      const older=await checkpoint(g.f.inputs,g.cp.ledger,129);
      await assert.rejects(()=>C.reviewFollowup(inputs(g,older),true));
    }],
    ['changed selected assignment scope cannot carry forward earlier decisions',async()=>{
      const g=await scenario(),library=g.f.inputs.library;
      const scope=await F.freezeFleetScope(library,library.library_sha256,{scope_id:g.cp.scope.scope_id,project_ids:['project_a'],
        opened_minute:100,maximum_return_age_minutes:60,scope_review_sha256:p('c')},true);
      const ledger=await F.makeFleetLedger(scope,scope.scope_sha256,[],true),report=await F.reviewFleet(scope,scope.scope_sha256,ledger,ledger.ledger_sha256,140,true);
      const cp=await F.makeFleetCheckpoint(scope,scope.scope_sha256,ledger,ledger.ledger_sha256,report,report.report_sha256,true);
      await assert.rejects(()=>C.reviewFollowup(inputs(g,cp),true));
    }],
    ['preparation receipt must match exact selected order and cannot be duplicated',async()=>{
      const g=await scenario(),prep=await preparation(g);
      await assert.rejects(()=>review(g,g.cp.ledger,130,[prep,prep]));
      await assert.rejects(()=>review(g,g.cp.ledger,130,[{...prep,project_id:'project_b'}]));
      await assert.rejects(()=>review(g,g.cp.ledger,130,[{...prep,receiptPin:p('0')}]));
      const bad=await repin(prep.receipt,'preparation_sha256',{project_change_performed:true});
      await assert.rejects(()=>review(g,g.cp.ledger,130,[{...prep,receipt:bad,receiptPin:bad.preparation_sha256}]));
    }],
    ['unselected and explicitly deferred rows remain in complete denominator',async()=>{
      const g=await scenario([decision('project_a','customer-followup','preview_missing_install'),decision('project_b','unrelated-skill','defer')]);
      const l=await append(g,g.cp.ledger,'project_a','3',131),r=await review(g,l,140);
      assert.equal(r.assignment_count,4);assert.equal(r.selected_decision_count,2);assert.equal(r.observation_counts.not_selected,2);
      assert.equal(r.observation_counts.deferred,1);assert.equal(r.preview_with_new_exact_file_count,1);
    }],
    ['human administrative dispositions remain separate from any verified action or deployment',async()=>{
      const g=await scenario(),i=inputs(g),r=await C.reviewFollowup(i,true),
        decisions=[{project_id:'project_a',skill_name:'customer-followup',disposition:'close_review_task_only',decision_review_sha256:p('a')},
          {project_id:'project_b',skill_name:'unrelated-skill',disposition:'request_independent_verification',decision_review_sha256:p('b')}],
        spec={reviewer_id:'human_reviewer',review_record_sha256:p('c'),decisions};
      const d=await C.makeDispositions(i,r,r.followup_sha256,spec,true);
      assert.equal(d.assignment_count,4);assert.equal(d.disposition_counts.no_disposition,2);
      assert.equal(d.disposition_counts.close_review_task_only,1);assert.equal(d.remediation_execution_verified,false);
      assert.equal(d.deployment_verified,false);assert.equal(d.administrative_review_disposition_only,true);
      await C.verifyDispositions(d,d.dispositions_sha256,i,r,r.followup_sha256);
      const fake=await repin(d,'dispositions_sha256',{deployment_verified:true});
      await assert.rejects(()=>C.verifyDispositions(fake,fake.dispositions_sha256,i,r,r.followup_sha256));
      await assert.rejects(()=>C.makeDispositions(i,r,r.followup_sha256,{...spec,decisions:[decisions[0],decisions[0]]},true));
    }],
    ['unselected tasks and fabricated reports cannot receive dispositions',async()=>{
      const g=await scenario([decision('project_a','customer-followup','preview_missing_install')]),i=inputs(g),r=await C.reviewFollowup(i,true);
      const d={project_id:'project_a',skill_name:'invoice-review',disposition:'close_review_task_only',decision_review_sha256:p('a')};
      const spec={reviewer_id:'human_reviewer',review_record_sha256:p('c'),decisions:[d]};
      await assert.rejects(()=>C.makeDispositions(i,r,r.followup_sha256,spec,true));
      const fake=await repin(r,'followup_sha256',{preview_with_new_exact_file_count:1});
      await assert.rejects(()=>C.verifyFollowupReport(fake,fake.followup_sha256,i));
      await assert.rejects(()=>C.reviewFollowup(i,false));
    }]
  ];
}
for(const [name,fn] of followupCases({S,Z,L,B,F,R,C,assert}))test(name,fn);
