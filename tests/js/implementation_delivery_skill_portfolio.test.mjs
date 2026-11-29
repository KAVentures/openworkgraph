import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function portfolioCases({S,D,P,assert}){
  const p=n=>n.repeat(64),state=D.STATES;
  const flags=Object.fromEntries(['production_approval_granted','execution_authorized','deployment_verified','business_outcome_verified',
    'policy_compliance_verified','causal_improvement_verified','source_authenticity_verified','independent_reviewer_identity_verified',
    'project_identity_verified','external_sharing_authorized','chronology_independently_verified'].map(k=>[k,false]));
  const shadowStates=['not_applicable','requires_mixed_return','requires_exact_outer_receipt','requires_independent_final_pin',
    'requires_fresh_exact_file_observation','requires_matching_declared_current_audit','candidate_for_separate_shadow_design'];
  const eligible=shadowStates.at(-1),count=(states,rows,k)=>Object.fromEntries(states.map(s=>[s,rows.filter(r=>r[k]===s).length]));
  async function repin(v,key,changes){const body={...v,...changes};delete body[key];return {...body,[key]:await S.digest(body)};}
  async function scope(){
    const row=(project_id,skill_name,desired_package_sha256,shadow_design_state,selected_action='preview_missing_install')=>({
      project_id,skill_name,desired_package_sha256,selected_action,shadow_design_state,
      following_audit_sha256:project_id==='project_a'?p('a'):p('b'),following_capture_sha256:project_id==='project_a'?p('c'):p('d')});
    const rows=[row('project_a','draft-invoice',p('1'),eligible),row('project_a','review-invoice',p('2'),eligible),
      row('project_a','unselected-skill',p('3'),'not_applicable','defer'),row('project_b','customer-followup',p('4'),eligible),
      row('project_b','missing-skill',p('5'),'requires_mixed_return')];
    return S.seal(P.SCOPE,{mixed_fleet_report_sha256:p('6'),mixed_ledger_sha256:p('7'),baseline_sha256:p('8'),
      following_checkpoint_sha256:p('9'),following_review_minute:100,rows,assignment_count:5,project_count:2,
      eligible_assignment_count:3,eligible_project_count:2,shadow_design_counts:count(shadowStates,rows,'shadow_design_state'),
      full_frozen_fleet_assignment_population:true,original_private_library_included:false,contains_private_instruction_text:false,
      scope_origin_independently_verified:false,...flags},'scope_sha256');
  }
  function skill(r,status=state[2],assigned=false,due=120){
    const reason=status===state[0]?'observed_native_deviation':status===state[1]?'task_unsuccessful_declared':status===state[2]?'missing_case_return':null;
    const action=status===state[0]?'investigate':status===state[1]?'revise_skill':status===state[2]?'repeat_shadow_case':'prepare_company_review';
    return {skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,desired_skill_sha256:p('e'),
      case_count:2,returned_case_count:status===state[2]?0:2,
      case_state_counts:Object.fromEntries(state.map(s=>[s,s===status?2:0])),
      case_type_counts:{representative:1,exception:1,boundary:0,negative_control:0},review_state:status,
      suggested_actions:[action],reason_counts:reason?[{code:reason,case_count:2}]:[],
      selected_action:assigned?{action,owner_id:'owner_a',action_review_sha256:p('f'),declared_due_minute:due}:null};
  }
  async function project(s,{projectId='project_a',names=['draft-invoice','review-invoice'],statuses={},assigned=false,due=120,minute=110,reviewPin=p('0'),actionPin=p('e')}={}){
    const rows=s.rows.filter(r=>r.project_id===projectId&&names.includes(r.skill_name)).map(r=>skill(r,statuses[r.skill_name]??state[2],assigned,due));
    return S.seal(P.PROJECT,{scope_sha256:s.scope_sha256,mixed_fleet_report_sha256:s.mixed_fleet_report_sha256,project_id:projectId,
      roster_sha256:p('a'),shadow_design_handoff_sha256:p('b'),following_audit_sha256:projectId==='project_a'?p('a'):p('b'),
      following_capture_sha256:projectId==='project_a'?p('c'):p('d'),case_report_sha256:p('c'),implementation_review_sha256:reviewPin,
      action_handoff_sha256:assigned?actionPin:null,review_rule_version:'conservative_positive_or_selected_state_v2',custodian_id:'custodian',
      review_record_sha256:p('d'),declared_review_minute:minute,rows,skill_count:rows.length,case_count:rows.reduce((n,r)=>n+r.case_count,0),
      returned_case_count:rows.reduce((n,r)=>n+r.returned_case_count,0),selected_action_count:assigned?rows.length:0,
      original_project_evidence_recomputed_by_exporter:true,original_project_evidence_included:false,private_instruction_text_included:false,
      source_record_contents_included:false,original_case_ids_included:false,raw_observation_events_included:false,declared_time_only:true,
      ...flags},'project_return_sha256');
  }
  async function empty(s){return P.makePortfolioLedger(s,s.scope_sha256,[],true);}
  function event(l,v,minute=115){return {project_return:v,project_return_sha256:v.project_return_sha256,declared_received_minute:minute,
    supersedes:P.currentSupersession(l,v)};}
  async function append(s,l,v,minute=115){return P.appendProjectReturn(s,s.scope_sha256,l,l.ledger_sha256,event(l,v,minute),true);}
  async function report(s,l,minute=130){return P.makePortfolioReport(s,s.scope_sha256,l,l.ledger_sha256,minute,true);}
  const row=(r,p,n)=>r.rows.find(x=>x.project_id===p&&x.skill_name===n);
  return [
    ['complete frozen scope accepts only exact pins and counts',async()=>{
      const s=await scope();await P.inspectPortfolioScope(s,s.scope_sha256);
      await assert.rejects(()=>P.inspectPortfolioScope(s,p('0')));
      for(const change of [{assignment_count:4},{rows:s.rows.slice(1)},{project_count:1},{eligible_assignment_count:2},
        {execution_authorized:true},{rows:s.rows.slice().reverse()}]){
        const bad=await repin(s,'scope_sha256',change);await assert.rejects(()=>P.inspectPortfolioScope(bad,bad.scope_sha256));
      }
    }],
    ['empty portfolio preserves every frozen assignment and unknown case denominator',async()=>{
      const s=await scope(),l=await empty(s),r=await report(s,l);
      assert.equal(r.assignment_count,5);assert.equal(r.reviewed_assignment_count,0);assert.equal(r.eligible_unreviewed_assignment_count,3);
      assert.equal(r.stage_counts.outside_preview_path,1);assert.equal(r.stage_counts.remediation_evidence_required,1);
      assert.equal(r.reviewed_case_count,0);assert.equal(row(r,'project_a','draft-invoice').reviewed_case_count,null);
      assert.equal(r.unknown_case_population_for_unreviewed_assignments,true);
      assert.equal(r.original_project_evidence_recomputed_by_portfolio,false);assert.equal(r.production_approval_granted,false);
      await P.verifyPortfolioReport(r,r.report_sha256,s,s.scope_sha256,l,l.ledger_sha256);
    }],
    ['project summary is bounded and bound to original eligible version and audit',async()=>{
      const s=await scope(),v=await project(s);await P.inspectProjectReturn(s,s.scope_sha256,v,v.project_return_sha256);
      for(const change of [{following_audit_sha256:p('0')},{following_capture_sha256:p('0')},{project_id:'project_b'},
        {scope_sha256:p('0')},{production_approval_granted:true},{original_case_ids_included:true},{case_count:3}]){
        const bad=await repin(v,'project_return_sha256',change);await assert.rejects(()=>P.inspectProjectReturn(s,s.scope_sha256,bad,bad.project_return_sha256));
      }
      const wrong=await project(s,{names:['unselected-skill']});
      await assert.rejects(()=>P.inspectProjectReturn(s,s.scope_sha256,wrong,wrong.project_return_sha256));
    }],
    ['inconsistent declared case states or reasons cannot promote a skill',async()=>{
      const s=await scope(),v=await project(s),r=v.rows[0];
      for(const changes of [{review_state:state[3]},{reason_counts:[]},{suggested_actions:['prepare_company_review']},
        {reason_counts:[{code:'unrecognized_reason',case_count:2}]},{reason_counts:[{code:'observed_native_deviation',case_count:2}]},
        {case_type_counts:{representative:0,exception:2,boundary:0,negative_control:0}},{returned_case_count:2},
        {case_state_counts:{...r.case_state_counts,[state[2]]:1,[state[3]]:1}}]){
        const bad=await repin(v,'project_return_sha256',{rows:[{...r,...changes},v.rows[1]]});
        await assert.rejects(()=>P.inspectProjectReturn(s,s.scope_sha256,bad,bad.project_return_sha256));
      }
    }],
    ['risk assignment cannot select a lower-priority review action',async()=>{
      const s=await scope(),v=await project(s,{names:['draft-invoice'],statuses:{'draft-invoice':state[0]},assigned:true}),r=v.rows[0];
      const bad=await repin(v,'project_return_sha256',{rows:[{...r,selected_action:{...r.selected_action,action:'prepare_company_review'}}]});
      await assert.rejects(()=>P.inspectProjectReturn(s,s.scope_sha256,bad,bad.project_return_sha256));
    }],
    ['multiple project summaries preserve separate case and assignment counts',async()=>{
      const s=await scope(),a=await project(s,{assigned:true,statuses:{'draft-invoice':state[0]}}),
        b=await project(s,{projectId:'project_b',names:['customer-followup'],assigned:true,due:140,statuses:{'customer-followup':state[3]}});
      let l=await append(s,await empty(s),a);l=await append(s,l,b);
      const r=await report(s,l);
      assert.equal(r.reviewed_assignment_count,3);assert.equal(r.reviewed_case_count,6);assert.equal(r.returned_case_count,4);
      assert.equal(r.missing_case_count,2);assert.equal(r.stage_counts.investigate_observed_risk,1);
      assert.equal(r.stage_counts.candidate_for_separate_company_review,1);assert.equal(r.assigned_action_count,3);
      assert.equal(r.action_due_counts.past_declared_due,2);assert.equal(r.action_due_counts.future_declared_due,1);
      assert.equal(r.owners[0].assignment_count,3);assert.equal(r.owners[0].risk_assignment_count,1);
      assert.equal(r.owners[0].past_declared_due_count,2);
    }],
    ['subset supersession preserves other skills and historical adverse findings',async()=>{
      const s=await scope(),a=await project(s,{assigned:true,statuses:{'draft-invoice':state[0]}});
      let l=await append(s,await empty(s),a);
      const b=await project(s,{names:['draft-invoice'],statuses:{'draft-invoice':state[3]},reviewPin:p('f'),minute:116,assigned:true});
      const supersedes=P.currentSupersession(l,b);assert.equal(supersedes[0].prior_project_return_sha256,a.project_return_sha256);
      l=await append(s,l,b,117);const r=await report(s,l);
      assert.equal(r.reviewed_assignment_count,2);assert.equal(r.reviewed_case_count,4);
      assert.equal(row(r,'project_a','review-invoice').latest_project_return_sha256,a.project_return_sha256);
      const latest=row(r,'project_a','draft-invoice');assert.equal(latest.latest_project_return_sha256,b.project_return_sha256);
      assert.equal(latest.historical_risk_return_count,1);assert.equal(latest.retained_review_count,2);
      assert.equal(r.assignments_with_historical_risk_count,1);assert.equal(l.retained_return_count,2);
    }],
    ['stale, missing, unrelated and non-increasing supersession refused',async()=>{
      const s=await scope(),a=await project(s),l=await append(s,await empty(s),a),b=await project(s,{reviewPin:p('f'),minute:110});
      const e=event(l,b,117);
      for(const spec of [{...e,supersedes:[]},{...e,supersedes:e.supersedes.map(x=>({...x,prior_project_return_sha256:null}))},
        {...e,supersedes:e.supersedes.map(x=>({...x,prior_project_return_sha256:p('f')}))},{...e,declared_received_minute:115}]){
        await assert.rejects(()=>P.appendProjectReturn(s,s.scope_sha256,l,l.ledger_sha256,spec,true));
      }
      await assert.rejects(()=>append(s,l,a,117));
      const older=await project(s,{reviewPin:p('f'),minute:109});await assert.rejects(()=>append(s,l,older,117));
    }],
    ['same implementation review may update actions but cannot change evidence',async()=>{
      const s=await scope(),a=await project(s),l=await append(s,await empty(s),a),b=await project(s,{assigned:true,due:null,minute:110});
      const next=await append(s,l,b,117),r=await report(s,next);assert.equal(r.action_due_counts.no_declared_due,2);
      const bad=await project(s,{statuses:{'draft-invoice':state[3]}});
      await assert.rejects(()=>append(s,next,bad,118));
    }],
    ['due exactly at declared minute differs from past due and unassigned',async()=>{
      const s=await scope(),v=await project(s,{assigned:true,due:130}),l=await append(s,await empty(s),v),r=await report(s,l);
      assert.equal(r.action_due_counts.due_at_review_minute,2);assert.equal(r.action_due_counts.past_declared_due,0);
      assert.equal(r.action_due_counts.unassigned,3);
    }],
    ['report cannot predate any retained return and cannot be forged by resealing',async()=>{
      const s=await scope(),v=await project(s),l=await append(s,await empty(s),v);
      await assert.rejects(()=>report(s,l,114));
      const r=await report(s,l),bad=await repin(r,'report_sha256',{reviewed_assignment_count:5});
      await assert.rejects(()=>P.verifyPortfolioReport(bad,bad.report_sha256,s,s.scope_sha256,l,l.ledger_sha256));
      const fake=await repin(l,'ledger_sha256',{current_reviewed_assignment_count:5});
      await assert.rejects(()=>P.inspectPortfolioLedger(s,s.scope_sha256,fake,fake.ledger_sha256));
    }],
    ['declared scope changes invalidate all old project returns and ledger',async()=>{
      const s=await scope(),v=await project(s),l=await append(s,await empty(s),v);
      const newer=await repin(s,'scope_sha256',{following_checkpoint_sha256:p('e')});
      await assert.rejects(()=>P.inspectProjectReturn(newer,newer.scope_sha256,v,v.project_return_sha256));
      await assert.rejects(()=>P.inspectPortfolioLedger(newer,newer.scope_sha256,l,l.ledger_sha256));
    }],
    ['explicit confirmations are required for all history and report mutations',async()=>{
      const s=await scope(),v=await project(s),l=await empty(s);
      await assert.rejects(()=>P.makePortfolioLedger(s,s.scope_sha256,[],false));
      await assert.rejects(()=>P.appendProjectReturn(s,s.scope_sha256,l,l.ledger_sha256,event(l,v),false));
      await assert.rejects(()=>P.makePortfolioReport(s,s.scope_sha256,l,l.ledger_sha256,130,false));
    }]
  ];
}
for(const [name,fn] of portfolioCases({S,D,P,assert}))test(name,fn);
