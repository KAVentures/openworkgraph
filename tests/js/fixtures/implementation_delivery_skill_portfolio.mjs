export function portfolioFixtures({S,D,P}){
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

  return {p,state,repin,scope,project,empty,event,append,report,row};
}
