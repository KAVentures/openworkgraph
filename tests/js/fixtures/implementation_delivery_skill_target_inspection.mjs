export function targetFixtures({S,D,P,R,T,portfolioFixtures,releaseFixtures}){
  const f=releaseFixtures({S,D,P,R,portfolioFixtures}),{p,setup,positive,report,status}=f;
  async function basis(g,h,at=140){
    const r=await report(g.s,g.l,at),release=await status(g,h,at);
    return {scope:g.s,scopePin:g.s.scope_sha256,ledger:g.l,ledgerPin:g.l.ledger_sha256,report:r,reportPin:r.report_sha256,
      policy:g.pol,policyPin:g.pol.policy_sha256,history:h,historyPin:h.history_sha256,release,releasePin:release.report_sha256};
  }
  async function scenario(options={}){
    const g=await setup(options),x=await positive(g),b=await basis(g,x.h);
    return {g,x,b};
  }
  function requestSpec(changes={}){
    const configuration_expectations=T.CONFIG_SLOTS.map(r=>({slot:r.slot,expected_sha256:r.slot==='project_settings'?p('a'):null,
      expected_bytes:r.slot==='project_settings'?12:null})).sort((a,b)=>a.slot<b.slot?-1:a.slot>b.slot?1:0);
    return {project_id:'project_a',skill_name:'draft-invoice',target_id:'target_a',target_binding_sha256:p('b'),
      target_mapping_review_sha256:p('c'),configuration_review_sha256:p('d'),coordinator_id:'target_coordinator',
      declared_issued_minute:140,maximum_capture_age_minutes:3,configuration_expectations,...changes};
  }
  async function request(b,changes={}){return T.makeTargetRequest(b,requestSpec(changes),true);}
  function observed(r){
    return T.selectedTargetPaths(r).map(x=>{
      const e=r.configuration_expectations.find(q=>q.slot===x.slot),hash=x.slot==='skill'?r.desired_skill_sha256:e.expected_sha256;
      return {slot:x.slot,file_state:hash?'present':'absent',observed_sha256:hash,observed_bytes:hash?(x.slot==='skill'?100:e.expected_bytes):null};
    });
  }
  async function capture(r,changes={}){
    const v=await T.makeTargetCapture(r,r.request_sha256,{operator_id:'operator_a',run_id:'1'.repeat(32),
      declared_capture_started_minute:141,declared_capture_finished_minute:142,skill_directory_state:'exact_only',observations:observed(r),...changes},true);
    return {capture:v,capture_sha256:v.capture_sha256};
  }
  return {...f,basis,scenario,requestSpec,request,observed,capture};
}
