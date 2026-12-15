export function mixedFleetFixtures({S,Z,L,B,F,R,C,M,Q,J,remediationFixtures,mixedFixtures}){
  const {make,p,repin}=mixedFixtures({S,Z,L,B,F,R,C,M,remediationFixtures});
  const {FLAGS}=remediationFixtures({S,Z,L,B,F,R});
  async function checkpoint(i,ledger=i.ledger,minute=i.report.declared_review_minute){
    const r=await F.reviewFleet(i.scope,i.scopePin,ledger,ledger.ledger_sha256,minute,true);
    return F.makeFleetCheckpoint(i.scope,i.scopePin,ledger,ledger.ledger_sha256,r,r.report_sha256,true);
  }
  async function scenario(){
    const f=await make(),i=f.fixture.inputs,cp=await checkpoint(i);
    const baseline=await Q.makeFollowupBaseline(i.library,i.libraryPin,cp,cp.checkpoint_sha256,f.coordinatorPlan,f.coordinatorPlan.plan_sha256,true);
    const inputs={library:i.library,libraryPin:i.libraryPin,baseline,baselinePin:baseline.baseline_sha256,
      following:cp,followingPin:cp.checkpoint_sha256,preparations:[]};
    const ledger=await J.makeMixedFleetLedger(inputs,[],true);
    return {f,i,cp,inputs,ledger};
  }
  async function following(g,audit=g.f.final,minute=140,captured=135){
    const scope=g.i.scope,old=g.i.ledger.returns.find(r=>r.project_id==='project_a'),
      request=await F.makeFleetAuditRequest(scope,scope.scope_sha256,'project_a',true);
    const capture=await S.seal(F.CAPTURE,{scope_sha256:scope.scope_sha256,request_sha256:request.request_sha256,project_id:'project_a',
      operator_id:'operator_a',run_id:'3'.repeat(32),declared_capture_minute:captured,audit,audit_sha256:audit.audit_sha256,
      fresh_local_read_declared:true,local_clock_independently_verified:false,includes_private_instruction_text:false,...FLAGS},'capture_sha256');
    const ret=await F.prepareFleetReturn(scope,scope.scope_sha256,capture,capture.capture_sha256,
      {declared_received_minute:captured,supersedes_return_sha256:old.return_sha256},true);
    const ledger=await F.appendFleetReturn(g.i.ledger,g.i.ledger.ledger_sha256,scope,scope.scope_sha256,ret,ret.return_sha256,true);
    const cp=await checkpoint(g.i,ledger,minute);
    return {...g.inputs,following:cp,followingPin:cp.checkpoint_sha256};
  }
  async function spec(g,options={}){
    const v=options.bundle??await g.f.bundle(options);
    return {project_id:'project_a',declared_received_minute:options.minute??136,supersedes_return_sha256:options.prior??null,
      review_bundle:v,review_bundle_sha256:v.review_bundle_sha256,mixed_plan_sha256:g.f.plan.plan_sha256,
      preparation_sha256:g.f.inputs.preparationPin,independent_final_receipt_sha256:options.independent===true?g.f.receipt.receipt_sha256:null};
  }
  async function append(g,ledger=g.ledger,options={}){
    return J.appendMixedFleetReturn(g.inputs,ledger,ledger.ledger_sha256,await spec(g,options),true);
  }
  async function report(g,ledger,inputs){return (await J.reviewMixedFleet(inputs,ledger,ledger.ledger_sha256,true)).report;}
  function row(r,name){return r.rows.find(x=>x.project_id==='project_a'&&x.skill_name===name);}
  function handoffSpec(r){
    const selected=r.rows.filter(x=>x.shadow_design_state==='candidate_for_separate_shadow_design');
    return {project_id:'project_a',reviewer_id:'reviewer_a',review_record_sha256:p('b'),
      selected_skills:selected.map(x=>({skill_name:x.skill_name,desired_package_sha256:x.desired_package_sha256,case_selection_review_sha256:p('c')}))};
  }
  return {scenario,following,spec,append,report,row,handoffSpec,p,repin};
}
