export function releaseFixtures({S,D,P,R,portfolioFixtures}){
  const {p,state,repin,scope,project,empty,append,report,row}=portfolioFixtures({S,D,P});
  async function policy(changes={}){
    return R.makeReleasePolicy({policy_id:'policy_v1',policy_record_sha256:p('1'),policy_reviewer_id:'policy_reviewer',
      policy_review_sha256:p('2'),minimum_case_counts:{representative:1,exception:1,boundary:0,negative_control:0},
      minimum_distinct_control_reviewers:2,maximum_release_minutes:30,maximum_control_age_minutes:10,...changes},true);
  }
  async function setup(options={}){
    const s=await scope();let first=await project(s,{assigned:true,statuses:{'draft-invoice':options.historicalRisk?state[0]:state[3]}});
    if(options.skillPin)first=await repin(first,'project_return_sha256',{rows:first.rows.map(r=>r.skill_name==='draft-invoice'?{...r,desired_skill_sha256:options.skillPin}:r)});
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

  return {p,state,repin,scope,project,empty,append,report,row,policy,setup,dossier,spec,controls,decision,bundle,retain,status,positive};
}
