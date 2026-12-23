/* Synthetic company release decision fixture through actual workbench roles.
 * Project review declarations are deliberately synthetic; this exercise
 * tests browser interaction and independent artifact lineage, not source truth.
 */
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {webcrypto}=require('node:crypto');
async function download(page,control){
  const [event]=await Promise.all([page.waitForEvent('download'),control.click()]);
  return JSON.parse(await fs.readFile(await event.path(),'utf8'));
}
async function load(panel,value,pin,group){
  const box=panel.getByRole('group',{name:group,exact:true});
  await box.getByLabel('Local JSON file',{exact:true}).setInputFiles({
    name:'synthetic-company-release.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))});
  await box.getByLabel('Retained document pin',{exact:true}).fill(pin);
  await box.getByRole('button',{name:'Validate and load',exact:true}).click();
  await box.getByText('Validated local document: '+pin,{exact:true}).waitFor();
}
async function open(detail){if(!await detail.evaluate(n=>n.open))await detail.locator(':scope > summary').click();}
async function role(root,name){
  await root.getByLabel('Participant role',{exact:true}).selectOption(name);
  const c=root.getByLabel('I exported any needed artifacts and intend to clear the existing role before switching.',{exact:true});
  if(await c.isEnabled())await c.check();
  await root.getByRole('button',{name:'Open selected role',exact:true}).click();
}
const utc=m=>new Date(m*60000).toISOString().slice(0,16);
async function exerciseCompanyRelease(page,root){
  if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
  const S=await import('../../dashboard/implementation_delivery_study.js'),
    D=await import('../../dashboard/implementation_delivery_skill_shadow_decision.js'),
    P=await import('../../dashboard/implementation_delivery_skill_portfolio.js'),
    R=await import('../../dashboard/implementation_delivery_skill_release_review.js'),
    T=await import('../../dashboard/implementation_delivery_skill_target_inspection.js'),
    L=await import('../../dashboard/implementation_delivery_skill_runtime_link.js'),
    {portfolioFixtures}=await import('../js/fixtures/implementation_delivery_skill_portfolio.mjs');
  const {p,state,scope,project}=portfolioFixtures({S,D,P});
  const s=await scope(),v=await project(s,{assigned:true,statuses:{'draft-invoice':state[3]}});
  const requests=[],spy=req=>{if(req.method()!=='GET'&&req.url().includes('implementation_delivery_'))requests.push(req.url());};
  page.on('request',spy);
  try{
    await role(root,'implementation_portfolio');
    let panel=root.locator('#owgImplementationPortfolio');await open(panel);
    await load(panel,s,s.scope_sha256,'Original minimized complete fleet portfolio scope');
    await panel.getByLabel('I explicitly initialize a new empty history for this original frozen scope.',{exact:true}).check();
    await panel.getByRole('button',{name:'Initialize empty company portfolio history',exact:true}).click();
    await download(page,panel.getByRole('button',{name:'Download private company portfolio history',exact:true}));
    await load(panel,v,v.project_return_sha256,'Original minimized project implementation portfolio return');
    await panel.getByLabel('Declared coordinator received UTC minute',{exact:true}).fill(utc(115));
    await panel.getByLabel('I explicitly retain this exact project return and supersede the listed prior assignment returns.',{exact:true}).check();
    await panel.getByRole('button',{name:'Retain exact project portfolio return',exact:true}).click();
    await panel.getByText(/^1 filtered of 1 retained project returns;/).waitFor();
    const portfolioLedger=await download(page,panel.getByRole('button',{name:'Download private company portfolio history',exact:true}));
    async function computePortfolio(at){
      await panel.getByLabel('Declared portfolio review UTC minute',{exact:true}).fill(utc(at));
      await panel.getByLabel('I explicitly reconcile the complete frozen fleet assignment population.',{exact:true}).check();
      await panel.getByRole('button',{name:'Recompute complete company implementation portfolio',exact:true}).click();
      return download(page,panel.getByRole('button',{name:'Download minimized company portfolio report',exact:true}));
    }
    await computePortfolio(130);
    let release=panel.locator('#owgCompanyReleaseCoordinator');await open(release);
    const editor=release.getByRole('group',{name:'Declare an independently reviewed company release policy',exact:true});
    await editor.getByLabel('Opaque policy ID',{exact:true}).fill('policy_v1');
    await editor.getByLabel('Original company policy SHA-256',{exact:true}).fill(p('1'));
    await editor.getByLabel('Opaque policy reviewer ID',{exact:true}).fill('policy_reviewer');
    await editor.getByLabel('Independent policy review SHA-256',{exact:true}).fill(p('2'));
    await editor.getByLabel('Minimum declared exception cases',{exact:true}).fill('1');
    await editor.getByLabel('Maximum declared release validity minutes',{exact:true}).fill('30');
    await editor.getByLabel('Maximum control review age at decision minutes',{exact:true}).fill('10');
    await editor.getByLabel('I explicitly retain these reviewed company requirements.',{exact:true}).check();
    await editor.getByRole('button',{name:'Freeze declared company release policy',exact:true}).click();
    const policy=await download(page,editor.getByRole('button',{name:'Download declared company release policy',exact:true}));
    await editor.getByRole('button',{name:'Select this exact policy for portfolio review',exact:true}).click();
    await release.getByLabel('I explicitly initialize a new empty company decision history.',{exact:true}).check();
    await release.getByRole('button',{name:'Initialize empty company decision history',exact:true}).click();
    const history=await download(page,release.getByRole('button',{name:'Download private company decision history',exact:true}));
    const issue=release.getByRole('group',{name:'Prepare one selected company release dossier',exact:true});
    await issue.getByLabel('Opaque separate release coordinator ID',{exact:true}).fill('coordinator');
    await issue.getByLabel('Independent dossier review SHA-256',{exact:true}).fill(p('3'));
    await issue.getByLabel('Declared dossier issue UTC minute',{exact:true}).fill(utc(131));
    await issue.getByLabel('I explicitly retain this exact company review dossier only.',{exact:true}).check();
    await issue.getByRole('button',{name:'Freeze selected company release dossier',exact:true}).click();
    const dossier=await download(page,issue.getByRole('button',{name:'Download selected company release dossier',exact:true}));
    assert.equal(dossier.case_count,2);assert.equal(dossier.coverage_deficits.length,0);
    await role(root,'company_release_reviewer');
    const review=root.locator('#owgCompanyReleaseReviewer');await open(review);
    await load(review,dossier,dossier.dossier_sha256,'Original selected company release dossier');
    const controls=review.getByRole('group',{name:'Retain one independent control review',exact:true});
    const decision=review.getByRole('group',{name:'Reconcile independent controls and record external company decision',exact:true});
    for(const [i,domain] of R.DOMAINS.entries()){
      await controls.getByLabel('Selected control review domain',{exact:true}).selectOption(domain);
      await controls.getByLabel('Opaque independent control reviewer ID',{exact:true}).fill('reviewer_'+(i%2));
      await controls.getByLabel('Independent control review record SHA-256',{exact:true}).fill(p('4'));
      await controls.getByLabel('Declared control review status',{exact:true}).selectOption('satisfied_declared');
      await controls.getByLabel('Declared control review UTC minute',{exact:true}).fill(utc(132));
      await controls.getByLabel('Independently retained evidence SHA-256 references',{exact:true}).fill(p('5'));
      if(domain==='historical_risk_disposition')await controls.getByLabel('I explicitly reviewed every exact historical risk return in this dossier.',{exact:true}).check();
      await controls.getByLabel('I explicitly retain this independent control review declaration only.',{exact:true}).check();
      await controls.getByRole('button',{name:'Freeze independent control review',exact:true}).click();
      const c=await download(page,controls.getByRole('button',{name:'Download independent control review',exact:true}));
      await load(decision,c,c.control_sha256,'Original independently pinned control review');
      await decision.getByLabel('I explicitly retain this independently pinned control for the selected dossier.',{exact:true}).check();
      await decision.getByRole('button',{name:'Retain selected independent control',exact:true}).click();
    }
    await decision.getByLabel('Declared external company decision',{exact:true}).selectOption('release_recorded');
    await decision.getByLabel('Opaque separate decision maker ID',{exact:true}).fill('company_decision_maker');
    await decision.getByLabel('External company decision record SHA-256',{exact:true}).fill(p('6'));
    await decision.getByLabel('Declared decision UTC minute',{exact:true}).fill(utc(133));
    await decision.getByLabel('Declared valid until UTC (release only)',{exact:true}).fill(utc(150));
    await decision.getByLabel('I explicitly record this external company decision; OWG does not grant production permissions.',{exact:true}).check();
    await decision.getByRole('button',{name:'Freeze external company decision return',exact:true}).click();
    const returned=await download(page,decision.getByRole('button',{name:'Download external company decision return',exact:true}));
    assert.equal(returned.decision.declared_external_release_decision,true);
    assert.equal(returned.decision.production_approval_granted,false);
    await role(root,'implementation_portfolio');panel=root.locator('#owgImplementationPortfolio');await open(panel);
    await load(panel,s,s.scope_sha256,'Original minimized complete fleet portfolio scope');
    await load(panel,portfolioLedger,portfolioLedger.ledger_sha256,'Original private company portfolio history');
    await panel.getByLabel('I explicitly restore exact original history without shortening or rewriting current history.',{exact:true}).check();
    await panel.getByRole('button',{name:'Restore exact company portfolio history',exact:true}).click();
    await download(page,panel.getByRole('button',{name:'Download private company portfolio history',exact:true}));
    await computePortfolio(140);
    release=panel.locator('#owgCompanyReleaseCoordinator');await open(release);
    await load(release,policy,policy.policy_sha256,'Original independently pinned company release policy');
    await load(release,history,history.history_sha256,'Original private company decision history');
    await release.getByLabel('I explicitly restore exact decision and policy history without shortening or rewriting it.',{exact:true}).check();
    await release.getByRole('button',{name:'Restore exact company decision history',exact:true}).click();
    await download(page,release.getByRole('button',{name:'Download private company decision history',exact:true}));
    await load(release,returned,returned.return_sha256,'Original independently pinned company decision return');
    await release.getByLabel('Declared decision received UTC minute',{exact:true}).fill(utc(134));
    await release.getByLabel('I explicitly retain the external decision and its exact supersession.',{exact:true}).check();
    await release.getByRole('button',{name:'Retain external company decision return',exact:true}).click();
    await release.getByText(/^1 retained company decisions;/).waitFor();
    const current=await download(page,release.getByRole('button',{name:'Download private company decision history',exact:true}));
    assert.equal(current.retained_decision_count,1);
    async function computeRelease(){
      await release.getByLabel('I explicitly reconcile the complete company release status.',{exact:true}).check();
      await release.getByRole('button',{name:'Recompute complete company release status',exact:true}).click();
      return download(page,release.getByRole('button',{name:'Download minimized company release status',exact:true}));
    }
    const result=await computeRelease();
    assert.equal(result.release_state_counts.declared_release_current,1);assert.equal(result.execution_authorized,false);
    const target=release.locator('#owgNativeTargetInspection');await open(target);
    const targetIssue=target.getByRole('group',{name:'Prepare one reviewed target inspection request',exact:true});
    await targetIssue.getByLabel('Opaque distinct target ID',{exact:true}).fill('target_a');
    await targetIssue.getByLabel('Independent private target binding SHA-256',{exact:true}).fill(p('b'));
    await targetIssue.getByLabel('Independent target mapping review SHA-256',{exact:true}).fill(p('c'));
    await targetIssue.getByLabel('Independent configuration expectation review SHA-256',{exact:true}).fill(p('d'));
    await targetIssue.getByLabel('Opaque target coordinator ID',{exact:true}).fill('target_coordinator');
    await targetIssue.getByLabel('Declared target request issue UTC minute',{exact:true}).fill(utc(140));
    for(const slot of T.CONFIG_SLOTS){
      const f=targetIssue.getByRole('group',{name:slot.relative_path,exact:true});
      await f.getByLabel('Reviewed file expectation',{exact:true}).selectOption(slot.slot==='project_settings'?'exact':'absent');
      if(slot.slot==='project_settings'){
        await f.getByLabel('Expected exact file SHA-256',{exact:true}).fill(p('a'));
        await f.getByLabel('Expected exact file bytes',{exact:true}).fill('12');
      }
    }
    await targetIssue.getByLabel('I explicitly inspect the exact reviewed shadow artifact and these project-local file expectations; I retained any previous target evidence.',{exact:true}).check();
    await targetIssue.getByRole('button',{name:'Freeze selected target inspection request',exact:true}).click();
    const targetRequest=await download(page,target.getByRole('button',{name:'Download retained target request',exact:true}));
    assert.equal(targetRequest.original_shadow_artifact_only,true);
    const observations=T.selectedTargetPaths(targetRequest).map(({slot})=>{
      const e=targetRequest.configuration_expectations.find(x=>x.slot===slot),hash=slot==='skill'?targetRequest.desired_skill_sha256:e.expected_sha256;
      return {slot,file_state:hash?'present':'absent',observed_sha256:hash,observed_bytes:hash?(slot==='skill'?100:e.expected_bytes):null};
    });
    const targetCapture=await T.makeTargetCapture(targetRequest,targetRequest.request_sha256,{
      operator_id:'operator_a',run_id:'1'.repeat(32),declared_capture_started_minute:140,declared_capture_finished_minute:140,
      skill_directory_state:'exact_only',observations
    },true);
    await load(target,targetCapture,targetCapture.capture_sha256,'Original independently pinned read-only target capture');
    await target.getByLabel('I explicitly retain this exact read-only target capture.',{exact:true}).check();
    await target.getByRole('button',{name:'Retain exact selected target capture',exact:true}).click();
    await target.getByText(/^1 retained observations;/).waitFor();
    await target.getByLabel('I explicitly reconcile the selected target observations against the current exact release history.',{exact:true}).check();
    await target.getByRole('button',{name:'Recompute selected target inspection review',exact:true}).click();
    const targetReview=await download(page,target.getByRole('button',{name:'Download minimized target inspection review',exact:true}));
    assert.equal(targetReview.target_review_state,'selected_files_match_current_declared_expectation');
    assert.equal(targetReview.effective_client_configuration_verified,false);
    await target.getByLabel('I explicitly retain the selected original minimized request and capture history.',{exact:true}).check();
    const targetCheckpoint=await download(page,target.getByRole('button',{name:'Download private selected target checkpoint',exact:true}));
    assert.equal(targetCheckpoint.capture_count,1);assert.equal(targetCheckpoint.original_private_target_binding_included,false);
    await load(target,targetCheckpoint,targetCheckpoint.checkpoint_sha256,'Original private selected target checkpoint');
    await target.getByLabel('I explicitly restore exact target history without shortening or rewriting it.',{exact:true}).check();
    await target.getByRole('button',{name:'Restore exact selected target checkpoint',exact:true}).click();
    await target.getByText('Exact selected target checkpoint restored.',{exact:true}).waitFor();
    const fleet=release.locator('#owgNativeTargetFleet');await open(fleet);
    await load(fleet,targetRequest,targetRequest.request_sha256,'Original independently pinned selected target request');
    await fleet.getByLabel('I explicitly retain this exact selected target request.',{exact:true}).check();
    await fleet.getByRole('button',{name:'Retain selected target request in draft',exact:true}).click();
    // A second target shares the released skill but not its private binding.
    const portfolioReport=await download(page,panel.getByRole('button',{name:'Download minimized company portfolio report',exact:true}));
    const targetBasis={scope:s,scopePin:s.scope_sha256,ledger:portfolioLedger,ledgerPin:portfolioLedger.ledger_sha256,
      report:portfolioReport,reportPin:portfolioReport.report_sha256,policy,policyPin:policy.policy_sha256,history:current,
      historyPin:current.history_sha256,release:result,releasePin:result.report_sha256};
    const secondSpec=Object.fromEntries(['project_id','skill_name','target_id','target_binding_sha256','target_mapping_review_sha256',
      'configuration_review_sha256','coordinator_id','declared_issued_minute','maximum_capture_age_minutes','configuration_expectations'].map(k=>[k,targetRequest[k]]));
    const second=await T.makeTargetRequest(targetBasis,{...secondSpec,target_id:'target_b',target_binding_sha256:p('e')},true);
    await load(fleet,second,second.request_sha256,'Original independently pinned selected target request');
    await fleet.getByLabel('I explicitly retain this exact selected target request.',{exact:true}).check();
    await fleet.getByRole('button',{name:'Retain selected target request in draft',exact:true}).click();
    await fleet.getByLabel('Opaque target inventory coordinator ID',{exact:true}).fill('fleet_coordinator');
    await fleet.getByLabel('Independent target inventory review SHA-256',{exact:true}).fill(p('f'));
    await fleet.getByLabel('Declared fleet inventory frozen UTC minute',{exact:true}).fill(utc(140));
    await fleet.getByLabel('I explicitly freeze the complete original assignment population and selected target requests.',{exact:true}).check();
    await fleet.getByRole('button',{name:'Freeze complete target fleet inventory',exact:true}).click();
    const fleetScope=await download(page,fleet.getByRole('button',{name:'Download selected target fleet scope',exact:true}));
    assert.equal(fleetScope.assignment_count,5);assert.equal(fleetScope.selected_target_assignment_count,2);
    await fleet.getByLabel('I explicitly initialize a new empty target fleet history.',{exact:true}).check();
    await fleet.getByRole('button',{name:'Initialize empty target fleet return history',exact:true}).click();
    await download(page,fleet.getByRole('button',{name:'Download private target fleet history',exact:true}));
    await load(fleet,targetCheckpoint,targetCheckpoint.checkpoint_sha256,'Original independently pinned target checkpoint');
    await fleet.getByLabel('Declared target checkpoint received UTC minute',{exact:true}).fill(utc(140));
    await fleet.getByLabel('I explicitly retain this checkpoint and supersede the exact prior target checkpoint.',{exact:true}).check();
    await fleet.getByRole('button',{name:'Retain target checkpoint return',exact:true}).click();
    await fleet.getByText(/^1 retained target returns;/).waitFor();
    const fleetHistory=await download(page,fleet.getByRole('button',{name:'Download private target fleet history',exact:true}));
    assert.equal(fleetHistory.returned_target_assignment_count,1);
    async function computeFleet(){
      await fleet.getByLabel('I explicitly reconcile every frozen assignment and selected target.',{exact:true}).check();
      await fleet.getByRole('button',{name:'Recompute complete target fleet review',exact:true}).click();
      return download(page,fleet.getByRole('button',{name:'Download minimized target fleet review',exact:true}));
    }
    const incompleteFleet=await computeFleet();
    assert.equal(incompleteFleet.target_state_counts.awaiting_target_observation,1);
    assert.equal(incompleteFleet.target_state_counts.selected_files_match_current_declared_expectation,1);
    await load(fleet,fleetHistory,fleetHistory.fleet_history_sha256,'Original private target fleet history');
    await fleet.getByLabel('I explicitly restore exact target fleet history without shortening or rewriting it.',{exact:true}).check();
    await fleet.getByRole('button',{name:'Restore exact target fleet history',exact:true}).click();
    await fleet.getByText(/^Fleet history SHA-256:/).waitFor();
    const laterPortfolio=await computePortfolio(150);const expired=await computeRelease();
    assert.equal(expired.release_state_counts.declared_release_expired,1);
    await target.getByLabel('I explicitly reconcile the selected target observations against the current exact release history.',{exact:true}).check();
    await target.getByRole('button',{name:'Recompute selected target inspection review',exact:true}).click();
    const staleTarget=await download(page,target.getByRole('button',{name:'Download minimized target inspection review',exact:true}));
    assert.equal(staleTarget.target_review_state,'release_record_no_longer_current');
    assert.equal(staleTarget.latest_selected_files_match,true);
    const expiredFleet=await computeFleet();
    assert.equal(expiredFleet.target_state_counts.release_record_no_longer_current,2);
    assert.equal(expiredFleet.retained_capture_count,1);assert.equal(expiredFleet.deployment_verified,false);
    // Exercise the real isolated browser test server's existing monitoring
    // store with >100 retained reports; no runtime or source provider calls.
    const monitoringReport={format:'openworkgraph.automation-run-report.v1',
      deployment:{name:'Synthetic company target runtime bridge',runtime:'other',workflow_spec_sha256:p('a')},
      runs:Array.from({length:101},(_,i)=>({run_id:'fixture_run_'+String(i).padStart(3,'0'),
        started_at:new Date(141*60000).toISOString(),finished_at:new Date(142*60000).toISOString(),
        status:i%2?'failed':'succeeded',steps:[{step_id:'fixture_step',activity:'Synthetic runtime step',
          status:i%2?'failed':'completed',at:new Date(141*60000).toISOString()}]}))};
    const created=await page.evaluate(async doc=>{
      await window.__owgAuthReady;
      const response=await fetch('/v1/automation-monitoring/reports',{method:'POST',
        headers:{'Content-Type':'application/json','X-OWG-Local-Storage-Confirmed':'true'},body:JSON.stringify(doc)});
      if(!response.ok)throw Error('Synthetic local monitoring import refused: '+response.status);
      return response.json();
    },monitoringReport);
    const deploymentId=created.deployment.deployment_id;
    try{
      const runtime=fleet.locator('#owgNativeTargetRuntimeLink');await open(runtime);
      await runtime.getByLabel('I explicitly read the existing local monitoring deployment inventory.',{exact:true}).check();
      await runtime.getByRole('button',{name:'Read existing local deployment inventory',exact:true}).click();
      await runtime.getByText(/^Loaded \d+ existing local monitoring deployment references/).waitFor();
      await runtime.getByLabel('Selected target assignment for mapping',{exact:true}).selectOption(targetRequest.request_sha256);
      await runtime.getByLabel('Mapping disposition',{exact:true}).selectOption('mapped');
      await runtime.getByLabel('Existing local deployment reference',{exact:true}).selectOption(deploymentId);
      await runtime.getByRole('button',{name:'Use selected reported specification as proposed digest',exact:true}).click();
      await runtime.getByLabel('Independent target/runtime mapping review SHA-256',{exact:true}).fill(p('1'));
      await runtime.getByLabel('I explicitly retain this selected target mapping or unmapped declaration.',{exact:true}).check();
      await runtime.getByRole('button',{name:'Retain selected target runtime mapping',exact:true}).click();
      await runtime.getByLabel('Selected target assignment for mapping',{exact:true}).selectOption(second.request_sha256);
      await runtime.getByLabel('Mapping disposition',{exact:true}).selectOption('unmapped');
      await runtime.getByLabel('Reviewed unmapped reason',{exact:true}).selectOption('mapping_not_yet_reviewed');
      await runtime.getByLabel('Independent target/runtime mapping review SHA-256',{exact:true}).fill(p('2'));
      await runtime.getByLabel('I explicitly retain this selected target mapping or unmapped declaration.',{exact:true}).check();
      await runtime.getByRole('button',{name:'Retain selected target runtime mapping',exact:true}).click();
      await runtime.getByText('2 / 2 selected target assignments have explicit draft mappings.',{exact:true}).waitFor();
      await runtime.getByLabel('Opaque runtime mapping reviewer ID',{exact:true}).fill('runtime_reviewer');
      await runtime.getByLabel('Independent mapping population review SHA-256',{exact:true}).fill(p('f'));
      await runtime.getByLabel('Reported run start from UTC minute (inclusive)',{exact:true}).fill(utc(141));
      await runtime.getByLabel('Reported run start before UTC minute (exclusive)',{exact:true}).fill(utc(150));
      await runtime.getByLabel('Declared runtime mapping review UTC minute',{exact:true}).fill(utc(150));
      await runtime.getByLabel('I explicitly freeze the complete reviewed target runtime mapping.',{exact:true}).check();
      await runtime.getByRole('button',{name:'Freeze complete target runtime mapping',exact:true}).click();
      const mapping=await download(page,runtime.getByRole('button',{name:'Download reviewed target runtime mapping',exact:true}));
      assert.equal(mapping.mapped_target_assignment_count,1);assert.equal(mapping.unmapped_target_assignment_count,1);
      const searched=[];
      const searchSpy=req=>{if(req.url().includes('/deployments/'+deploymentId+'/runs/search'))searched.push(req.postDataJSON());};
      page.on('request',searchSpy);
      let snapshot;
      try{
        await runtime.getByLabel('Selected mapped target to collect',{exact:true}).selectOption(targetRequest.request_sha256);
        await runtime.getByLabel('I explicitly read complete retained run evidence for this mapped target and window.',{exact:true}).check();
        await runtime.getByRole('button',{name:'Read complete selected local run evidence',exact:true}).click();
        snapshot=await download(page,runtime.getByRole('button',{name:'Download private selected runtime snapshot',exact:true}));
      }finally{page.off('request',searchSpy);}
      assert.equal(snapshot.retained_run_count,101);assert.equal(snapshot.page_count,2);assert.equal(searched.length,2);
      assert.equal(searched[0].expected_population_sha256,null);assert.equal(searched[1].expected_population_sha256,snapshot.population_sha256);
      assert.equal(snapshot.reported_spec_counts.declared_expected_spec,101);
      assert.equal(snapshot.business_outcome_verified,false);
      await runtime.getByRole('button',{name:'Inspect runs in selected retained snapshot',exact:true}).click();
      await runtime.getByLabel('I explicitly read the exact selected retained run detail from the local monitoring store.',{exact:true}).check();
      await runtime.getByRole('button',{name:'Read exact retained run detail from local store',exact:true}).click();
      await runtime.getByText('Synthetic runtime step',{exact:true}).waitFor();
      await runtime.getByLabel('I explicitly reconcile complete selected target runtime coverage.',{exact:true}).check();
      await runtime.getByRole('button',{name:'Recompute complete target runtime coverage',exact:true}).click();
      const runtimeReport=await download(page,runtime.getByRole('button',{name:'Download minimized target runtime coverage',exact:true}));
      assert.equal(runtimeReport.known_retained_run_count,101);assert.equal(runtimeReport.coverage_counts.not_mapped,1);
      assert.equal(runtimeReport.coverage_counts.collected_reported_runs,1);
      assert.equal(runtimeReport.rows.find(r=>r.target_id==='target_a').target_state,'release_record_no_longer_current');
      assert.equal(runtimeReport.execution_authorized,false);assert.equal(runtimeReport.includes_original_run_identifiers,false);
      // Earlier adjacent half-open window collected through the same actual
      // authenticated local read endpoint. Its empty population is evidence,
      // not a missing artifact. The original selected fleet remains exact.
      const earlierBasis={...targetBasis,report:laterPortfolio,reportPin:laterPortfolio.report_sha256,
        release:expired,releasePin:expired.report_sha256};
      const earlierMapping=await L.makeRuntimeMapping(earlierBasis,fleetScope,fleetScope.fleet_scope_sha256,{
        reviewer_id:'earlier_runtime_reviewer',review_record_sha256:p('f'),declared_review_minute:141,
        window_from_minute:140,window_before_minute:141,selections:mapping.rows.map(r=>Object.fromEntries(
          ['request_sha256','deployment_id','expected_reported_spec_sha256','mapping_review_sha256','unmapped_reason'].map(k=>[k,r[k]])))
      },true);
      const earlierSnapshot=await L.collectRuntimeSnapshot(earlierMapping,earlierMapping.mapping_sha256,targetRequest.request_sha256,
        (deployment,filters)=>page.evaluate(async({deployment,filters})=>{
          await window.__owgAuthReady;
          const response=await fetch('/v1/automation-monitoring/deployments/'+deployment+'/runs/search',{
            method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(filters)});
          if(!response.ok)throw Error('Earlier synthetic local read refused: '+response.status);
          return response.json();
        },{deployment,filters}),true);
      assert.equal(earlierSnapshot.retained_run_count,0);
      // Create and restore a private checkpoint from the actual source-review
      // UI using a deliberately missing case-evidence disposition. No source
      // operation or source-provider read is invented for this fixture.
      const source=runtime.locator('#owgNativeTargetRunSource');await open(source);
      await source.getByLabel('Reviewed source cohort reviewer ID',{exact:true}).fill('source_reviewer');
      await source.getByLabel('Independent reviewed cohort record SHA-256',{exact:true}).fill(p('e'));
      await source.getByLabel('Original source-check project ID',{exact:true}).fill('synthetic_source_project');
      await source.getByLabel('Original source-check idea ID',{exact:true}).fill('synthetic_idea');
      await source.getByLabel('Exact canonical process reference SHA-256',{exact:true}).fill(p('d'));
      await source.getByLabel('Exact expected-spec reported run',{exact:true}).selectOption(snapshot.rows[0].reference.run_sha256);
      await source.getByLabel('Opaque case ID',{exact:true}).fill('case_fixture_missing');
      await source.getByLabel('Exact observed source reference',{exact:true}).fill('owg:r:'+'a'.repeat(32));
      await source.getByLabel('Confirmed terminal activity ID',{exact:true}).fill('terminal_fixture');
      await source.getByLabel('Expected source operation',{exact:true}).selectOption('stripe_invoice_paid');
      await source.getByLabel('I explicitly associate this reported run and distinct source record for review.',{exact:true}).check();
      await source.getByRole('button',{name:'Retain selected run and reviewed source record',exact:true}).click();
      await source.getByLabel('I explicitly freeze the selected nonrepresentative source cohort and timing policy.',{exact:true}).check();
      await source.getByRole('button',{name:'Freeze selected run/source cohort',exact:true}).click();
      await download(page,source.getByRole('button',{name:'Download private selected source cohort',exact:true}));
      await source.getByLabel('I explicitly reconcile all frozen cases including missing evidence.',{exact:true}).check();
      await source.getByRole('button',{name:'Recompute selected source outcome review',exact:true}).click();
      const sourceReport=await download(page,source.getByRole('button',{name:'Download minimized selected source outcome review',exact:true}));
      assert.equal(sourceReport.selected_case_count,1);assert.equal(sourceReport.state_counts.missing_evidence,1);
      await source.getByLabel('I explicitly retain a private checkpoint containing original source evidence for exact local reuse.',{exact:true}).check();
      await source.getByRole('button',{name:'Freeze private source review checkpoint',exact:true}).click();
      const privateCheckpoint=await download(page,source.getByRole('button',{name:'Download private source review checkpoint',exact:true}));
      assert.equal(privateCheckpoint.selected_case_count,1);assert.equal(privateCheckpoint.retained_case_evidence_count,0);
      assert.equal(privateCheckpoint.contains_original_source_documents,false);
      await source.getByLabel('I downloaded any needed private originals and explicitly clear this source review.',{exact:true}).check();
      await source.getByRole('button',{name:'Clear selected source review from this tab',exact:true}).click();
      await load(source,privateCheckpoint,privateCheckpoint.checkpoint_sha256,'Original independently pinned private source review checkpoint');
      await source.getByLabel('I explicitly restore this private original checkpoint without refreshing current source associations.',{exact:true}).check();
      await source.getByRole('button',{name:'Restore exact private source review checkpoint',exact:true}).click();
      await source.getByLabel('I explicitly reconcile all frozen cases including missing evidence.',{exact:true}).check();
      await source.getByRole('button',{name:'Recompute selected source outcome review',exact:true}).click();
      const replayedSource=await download(page,source.getByRole('button',{name:'Download minimized selected source outcome review',exact:true}));
      assert.equal(replayedSource.report_sha256,sourceReport.report_sha256);
      const compare=runtime.locator('#owgNativeTargetRuntimeComparison');await open(compare);
      await load(compare,earlierMapping,earlierMapping.mapping_sha256,'Original earlier reviewed runtime mapping');
      await load(compare,earlierSnapshot,earlierSnapshot.snapshot_sha256,'Original independently pinned earlier runtime snapshot');
      await compare.getByLabel('I explicitly retain this original earlier runtime snapshot.',{exact:true}).check();
      await compare.getByRole('button',{name:'Retain selected earlier snapshot',exact:true}).click();
      await compare.getByText(/^1 \/ 1 earlier mapped targets collected/).waitFor();
      await compare.getByLabel('Opaque comparison reviewer label',{exact:true}).fill('comparison_reviewer');
      await compare.getByLabel('Independent comparison review SHA-256',{exact:true}).fill(p('e'));
      await compare.getByLabel('Declared comparison UTC minute',{exact:true}).fill(utc(150));
      await compare.getByLabel('I explicitly compare the complete selected target denominator, not verified business outcomes.',{exact:true}).check();
      await compare.getByRole('button',{name:'Compare exact retained reporting windows',exact:true}).click();
      const comparison=await download(page,compare.getByRole('button',{name:'Download minimized runtime window comparison',exact:true}));
      assert.equal(comparison.state_counts.compared_retained_reports,1);assert.equal(comparison.state_counts.both_unmapped,1);
      const row=comparison.rows.find(r=>r.target_id==='target_a');
      assert.equal(row.earlier.retained_run_count,0);assert.equal(row.later.retained_run_count,101);
      assert.equal(row.all_reported_metrics.find(x=>x.metric==='status_succeeded').earlier_share,null);
      assert.equal(comparison.gap_minutes,0);assert.equal(comparison.business_outcome_verified,false);
      await load(compare,comparison,comparison.comparison_sha256,'Revalidate earlier minimized runtime window comparison');
      await compare.getByText('Original comparison matches exact selected populations: '+comparison.comparison_sha256,{exact:true}).waitFor();
      const feedback=compare.getByRole('group',{name:'Prepare selected findings for external AI improvement review',exact:true});
      await feedback.getByLabel('Select exact improvement target',{exact:true}).selectOption(targetRequest.request_sha256);
      await feedback.getByLabel('Reviewed investigation focus',{exact:true}).selectOption('source_outcome_evidence');
      await feedback.getByLabel('Independent finding selection review SHA-256',{exact:true}).fill(p('e'));
      await feedback.getByLabel('I explicitly select this finding for external AI interpretation.',{exact:true}).check();
      await feedback.getByRole('button',{name:'Retain selected improvement finding',exact:true}).click();
      await feedback.getByLabel('Opaque improvement reviewer label',{exact:true}).fill('improvement_reviewer');
      await feedback.getByLabel('Independent improvement context review SHA-256',{exact:true}).fill(p('f'));
      await feedback.getByLabel('Declared improvement review UTC minute',{exact:true}).fill(utc(151));
      await feedback.getByLabel('I explicitly prepare this minimized context; sharing and workflow changes are separate.',{exact:true}).check();
      await feedback.getByRole('button',{name:'Freeze selected runtime improvement context',exact:true}).click();
      const companion=await download(page,feedback.getByRole('button',{name:'Download selected external AI improvement context',exact:true}));
      assert.equal(companion.selected_feedback_target_count,1);assert.equal(companion.omitted_target_count,1);
      assert.equal(companion.original_evidence_and_reviewed_proposal_required,true);assert.equal(companion.external_ai_invoked,false);
      assert(!JSON.stringify(companion).includes(deploymentId));assert(!JSON.stringify(companion).includes('fixture_run_'));
      assert(!JSON.stringify(companion).includes('target_b'));assert.equal(companion.business_outcome_verified,false);
      await load(feedback,companion,companion.feedback_sha256,'Revalidate selected external AI improvement context');
      await feedback.getByText('Original selected improvement context matches: '+companion.feedback_sha256,{exact:true}).waitFor();
      const joint=feedback.getByRole('group',{name:'Join selected runtime findings with exact source evidence',exact:true});
      await load(joint,privateCheckpoint,privateCheckpoint.checkpoint_sha256,'Original private selected source review checkpoint');
      await joint.getByLabel('I explicitly retain this original private checkpoint in this local draft.',{exact:true}).check();
      await joint.getByRole('button',{name:'Retain original private source checkpoint',exact:true}).click();
      const earlierWindow=joint.getByRole('group',{name:targetRequest.project_id+' / '+targetRequest.skill_name+' / '+targetRequest.target_id+' · earlier window',exact:true});
      const laterWindow=joint.getByRole('group',{name:targetRequest.project_id+' / '+targetRequest.skill_name+' / '+targetRequest.target_id+' · later window',exact:true});
      await earlierWindow.getByLabel('Explicit reason no source review is included',{exact:true}).selectOption('source_review_not_prepared');
      await laterWindow.getByLabel('Source review disposition',{exact:true}).selectOption('include');
      await laterWindow.getByLabel('Selected exact private source checkpoint',{exact:true}).selectOption(privateCheckpoint.checkpoint_sha256);
      await laterWindow.getByLabel('Reviewed source investigation focus',{exact:true}).selectOption('missing_source_evidence');
      await joint.getByLabel('Opaque joint improvement reviewer label',{exact:true}).fill('joint_reviewer');
      await joint.getByLabel('Independent joint review SHA-256',{exact:true}).fill(p('f'));
      await joint.getByLabel('Declared joint review UTC minute',{exact:true}).fill(utc(152));
      await joint.getByLabel('I explicitly prepare the minimized joint context; no approval or execution is implied.',{exact:true}).check();
      await joint.getByRole('button',{name:'Freeze minimized joint improvement context',exact:true}).click();
      const jointContext=await download(page,joint.getByRole('button',{name:'Download joint runtime and source improvement context',exact:true}));
      assert.equal(jointContext.source_window_state_counts.selected_source_review_included,1);
      assert.equal(jointContext.source_window_state_counts.source_review_not_included,1);
      assert.equal(jointContext.rows[0].windows[1].source.selected_source_summary.state_counts.missing_evidence,1);
      assert(!JSON.stringify(jointContext).includes('synthetic_source_project'));assert(!JSON.stringify(jointContext).includes('case_fixture_missing'));
      assert(!JSON.stringify(jointContext).includes('owg:r:'));assert(!JSON.stringify(jointContext).includes(deploymentId));
      assert.equal(jointContext.business_outcome_verified,false);assert.equal(jointContext.external_ai_invoked,false);
      // Cross-workbench operational revision using the ordinary, real local
      // evidence preparation and structural preview routes. No idea commit
      // or model call is made; the proposal is a synthetic returned draft.
      const handoffPanel=page.locator('#owgAiOpportunityHandoff');await open(handoffPanel);
      const eid='execution:'+'a'.repeat(16),event='event:'+'b'.repeat(16);
      const originalSource={format:'openworkgraph.workflow-evidence.v1',canonical_evidence_included:true,
        provenance:{source_limit_reached:false,requested_window:{since:null,until:null}},
        executions:[{execution_id:eid,actor_kind:'human',outcome_status:'unknown'}],
        canonical_evidence:[{execution_id:eid,observed_event_count:1,returned_event_count:1,events_truncated:false,
          event_membership_verified:false,trace_lookup:{tool:'get_workflow_trace'},events:[{
            event_ref:event,event_type:'focus',window_title:'Synthetic observed invoice review'}]}]};
      // Exact retained collection reads use the production plan, inspection
      // and ordinary packet routes. Synthetic originals do not establish that
      // the actual capture store contained these fixture executions.
      const collectPanel=handoffPanel.locator('#owgImplementationEvidenceCollection');await open(collectPanel);
      await collectPanel.getByLabel('Collection scope label',{exact:true}).fill('Synthetic selected department');
      await collectPanel.getByLabel('Declared collection selection rationale',{exact:true}).fill('Routine and unavailable exception examples');
      await collectPanel.getByLabel('Window 1 start (ISO 8601)',{exact:true}).fill('2026-11-20T10:00:00.000Z');
      await collectPanel.getByLabel('Window 1 end (ISO 8601)',{exact:true}).fill('2026-11-20T12:00:00.000Z');
      await collectPanel.getByLabel('Window 1 exact execution IDs',{exact:true}).fill(eid);
      await collectPanel.getByLabel('Window 1 selection note',{exact:true}).fill('Synthetic routine sample');
      await collectPanel.getByRole('button',{name:'Add planned work window',exact:true}).click();
      await collectPanel.getByLabel('Window 2 start (ISO 8601)',{exact:true}).fill('2026-11-21T10:00:00.000Z');
      await collectPanel.getByLabel('Window 2 end (ISO 8601)',{exact:true}).fill('2026-11-21T12:00:00.000Z');
      await collectPanel.getByLabel('Window 2 exact execution IDs',{exact:true}).fill('execution:'+'c'.repeat(16));
      await collectPanel.getByLabel('Window 2 selection note',{exact:true}).fill('Unavailable synthetic exception sample');
      await collectPanel.getByLabel('Window 2 declared example purpose',{exact:true}).selectOption('exception_examples');
      await collectPanel.getByLabel('I explicitly freeze this selected work sample before retrieval.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Freeze exact multi-window collection plan',exact:true}).click();
      const collectPlan=await download(page,collectPanel.getByRole('button',{name:'Download frozen collection plan',exact:true}));
      assert.equal(collectPlan.window_count,2);assert.equal(collectPlan.representative_sample_verified,false);
      assert.equal(await collectPanel.getByLabel('Window 1 exact execution IDs',{exact:true}).isEnabled(),false);
      const collectionOriginal={...originalSource,selector:{selection_mode:'explicit_executions',family_selection_is_ground_truth:false,
        execution_ids:[eid],selected_execution_count:1},provenance:{...originalSource.provenance,source:'canonical_local_event_store',
        requested_window:{since:collectPlan.windows[0].since,until:collectPlan.windows[0].until},selected_execution_ids:[eid]}};
      await collectPanel.getByLabel('Retained original window-1 JSON',{exact:true}).setInputFiles({
        name:'synthetic-collection-original.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(collectionOriginal))});
      await collectPanel.getByRole('button',{name:'Use retained original window-1 response',exact:true}).click();
      await collectPanel.getByText(/^Retained original response matched exact frozen selection/).waitFor();
      await collectPanel.getByLabel('I explicitly inspect all planned read dispositions and retained sources.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Inspect all planned read dispositions',exact:true}).click();
      const collectionReport=await download(page,collectPanel.getByRole('button',{name:'Download exact collection inspection',exact:true}));
      assert.equal(collectionReport.counts.state_counts.not_attempted,1);
      assert.equal(collectionReport.counts.retained_event_occurrence_count,1);
      assert.equal(await collectPanel.getByRole('button',{name:'Prepare ordinary packet from selected collection',exact:true}).isEnabled(),false);
      await collectPanel.getByLabel('Explain every excluded or unsuccessful planned window',{exact:true}).fill('Exception example not retained; sample not representative.');
      await collectPanel.getByLabel('I reviewed the omitted or unsuccessful planned windows and their limitations.',{exact:true}).check();
      await collectPanel.getByLabel('I explicitly prepare the ordinary packet from this exact selected collection.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Prepare ordinary packet from selected collection',exact:true}).click();
      const collectionReceipt=await download(page,collectPanel.getByRole('button',{name:'Download selected collection receipt',exact:true}));
      assert.equal(collectionReceipt.all_planned_windows_included,false);
      assert.equal(collectionReceipt.excluded_window_rows[0].window_id,'window-2');
      await collectPanel.getByLabel('I explicitly prepare this exact collection-aware external authoring handoff; sharing is separate.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Prepare collection-aware external AI authoring handoff',exact:true}).click();
      const collectionAuthoring=await download(page,collectPanel.getByRole('button',{name:'Download collection-aware external AI handoff',exact:true}));
      assert.equal(collectionAuthoring.packet_sha256,collectionReceipt.packet_sha256);
      assert.equal(collectionAuthoring.collection_context.omitted_scope_summary.omitted_unretained_window_count,1);
      assert.equal(collectionAuthoring.collection_context.declared_notes,null);
      assert.equal(collectionAuthoring.external_model_invoked,false);
      assert(!JSON.stringify(collectionAuthoring.collection_context).includes('window-2'));
      await collectPanel.getByLabel('I explicitly retain a private collection checkpoint.',{exact:true}).check();
      const collectionCheckpoint=await download(page,collectPanel.getByRole('button',{name:'Download private collection checkpoint',exact:true}));
      assert.equal(collectionCheckpoint.retained_stage,'selected_packet');
      assert.equal(collectionCheckpoint.inputs.selection.packet_sha256,collectionReceipt.packet_sha256);
      assert.equal(collectionCheckpoint.final_editor_selection_restored,false);
      await collectPanel.getByLabel('Private collection checkpoint JSON',{exact:true}).setInputFiles({
        name:'synthetic-private-collection-checkpoint.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(collectionCheckpoint))});
      await collectPanel.getByLabel('Independent collection checkpoint SHA-256',{exact:true}).fill(collectionCheckpoint.checkpoint_sha256);
      await collectPanel.getByLabel('I explicitly replace the current private collection with this exact checkpoint, without changing ordinary editor inputs.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Restore private collection checkpoint',exact:true}).click();
      await collectPanel.getByText(/^Exact private collection checkpoint restored/).waitFor();
      const replayedCollection=await download(page,collectPanel.getByRole('button',{name:'Download selected collection receipt',exact:true}));
      assert.equal(replayedCollection.selection_sha256,collectionReceipt.selection_sha256);
      assert.equal(await collectPanel.getByRole('button',{name:'Use exact selected collection in proposal editor',exact:true}).isEnabled(),false);


      await collectPanel.getByLabel('I explicitly replace the ordinary evidence and proposal inputs with this selected packet; no approval transfers.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Use exact selected collection in proposal editor',exact:true}).click();
      await handoffPanel.getByText(/^Selected collection installed. Request an external proposal/).waitFor();
      const collectionPacket=await download(page,handoffPanel.getByRole('button',{name:'Download evidence packet',exact:true}));
      assert.equal(collectionPacket.packet_sha256,collectionReceipt.packet_sha256);
      assert.equal(await handoffPanel.getByRole('button',{name:'Create unassessed idea',exact:true}).isEnabled(),false);
      await handoffPanel.getByLabel('Original workflow evidence JSON files (ordered as in the portable packet)',{exact:true}).setInputFiles({
        name:'synthetic-operational-original.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(originalSource))});
      await handoffPanel.getByRole('button',{name:'Prepare evidence packet',exact:true}).click();
      const originalPacket=await download(page,handoffPanel.getByRole('button',{name:'Download evidence packet',exact:true}));
      const eventRef=originalPacket.bundles[0].runs[0].events[0].ref,
        claim={text:'Review invoice',basis:'observed',evidence_refs:[eventRef]};
      const originalProposal={format:'openworkgraph.ai-implementation-proposal.v1',packet_sha256:originalPacket.packet_sha256,
        author_model:'synthetic_fixture',title:'Invoice review',outcome:{text:'Resolve invoice',basis:'proposed',evidence_refs:[]},
        steps:[claim],exceptions:[],questions:['Which source outcome is missing?','Who approves exceptions?'],
        approval_requirements:['Review by owner','Separate source review'],execution_options:[{environment:'human',description:'Candidate only',
          required_tools:[],evaluation:'Compare held-out cases',evidence_refs:[eventRef]}]};
      const originalProposalRaw=JSON.stringify(originalProposal,null,2);
      await handoffPanel.getByLabel('External AI proposal JSON',{exact:true}).setInputFiles({
        name:'synthetic-original-proposal.json',mimeType:'application/json',buffer:Buffer.from(originalProposalRaw)});
      await handoffPanel.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Synthetic operational revision original');
      await handoffPanel.getByRole('button',{name:'Review exact proposal',exact:true}).click();
      await handoffPanel.getByText(/^Structural review passed. Review the original proposal and evidence yourself/).waitFor();
      // Cross-packet intake uses two actual prepared local packet/review
      // routes. The original source and collection original are independently
      // selected examples, not proof of two different actual business cases.
      const crossPanel=handoffPanel.locator('#owgImplementationCrossPacket');await open(crossPanel);
      await crossPanel.getByLabel('Cross-packet candidate ID',{exact:true}).fill('routine');
      await crossPanel.getByLabel('Declared candidate department label',{exact:true}).fill('Synthetic operations');
      await crossPanel.getByRole('button',{name:'Add current reviewed ordinary proposal',exact:true}).click();
      await collectPanel.getByLabel('I explicitly replace the ordinary evidence and proposal inputs with this selected packet; no approval transfers.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Use exact selected collection in proposal editor',exact:true}).click();
      const differentPacketProposal={...originalProposal,packet_sha256:collectionReceipt.packet_sha256,title:'Synthetic exception candidate'};
      await handoffPanel.getByLabel('External AI proposal JSON',{exact:true}).setInputFiles({
        name:'synthetic-cross-packet-proposal.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(differentPacketProposal))});
      await handoffPanel.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Synthetic exception candidate');
      await handoffPanel.getByRole('button',{name:'Review exact proposal',exact:true}).click();
      await handoffPanel.getByText(/^Structural review passed. Review the original proposal and evidence yourself/).waitFor();
      await crossPanel.getByLabel('Cross-packet candidate ID',{exact:true}).fill('exception');
      await crossPanel.getByLabel('Declared candidate department label',{exact:true}).fill('Synthetic finance');
      await crossPanel.getByRole('button',{name:'Add current reviewed ordinary proposal',exact:true}).click();
      await crossPanel.getByLabel('I explicitly review every retained cross-packet checkpoint locally.',{exact:true}).check();
      await crossPanel.getByRole('button',{name:'Review exact cross-packet candidate inventory',exact:true}).click();
      const crossInventory=await download(page,crossPanel.getByRole('button',{name:'Download cross-packet candidate inventory',exact:true}));
      assert.equal(crossInventory.distinct_candidate_count,2);assert.equal(crossInventory.distinct_packet_count,2);
      assert.equal(crossInventory.pairwise_reference_overlap[0].shared_reported_event_reference_pair_count,1);
      await crossPanel.getByLabel('Cross-packet scenario currency',{exact:true}).fill('SEK');
      await crossPanel.getByRole('button',{name:'Prepare cross-packet scenario worklist',exact:true}).click();
      const crossWork=await download(page,crossPanel.getByRole('button',{name:'Download blank cross-packet worklist',exact:true}));
      const assumption=(cases,risk)=>({ranges:{cases_per_month:[cases,cases],eligible_share:['1','1'],
        net_human_minutes_saved_per_eligible_case:['60','60'],human_capacity_value_per_hour:['100','100'],
        incremental_operating_cost_per_month:['100','100'],one_time_implementation_cost:['1000','1000']},feasibility:'plausible',
        risk,depends_on_candidate_ids:[],basis_note:'Synthetic declared scenario, not measured outcomes'});
      const crossAssumptions={...crossWork,confirm_human_reviewed_assumptions:true,
        candidates:crossWork.candidates.map((r,i)=>({...r,assessment:assumption(i?'10':'100',i?'medium':'low')}))};
      await crossPanel.getByLabel('Exact reviewed cross-packet assumption JSON',{exact:true}).setInputFiles({
        name:'synthetic-cross-packet-assumptions.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(crossAssumptions))});
      await crossPanel.getByRole('button',{name:'Import exact reviewed cross-packet assumptions',exact:true}).click();
      await crossPanel.getByText(/^Exact assumptions imported/).waitFor();
      await crossPanel.getByLabel('I reviewed all declared scenario assumptions and uncertainties.',{exact:true}).check();
      await crossPanel.getByRole('button',{name:'Compare exact cross-packet scenarios',exact:true}).click();
      const crossComparison=await download(page,crossPanel.getByRole('button',{name:'Download cross-packet scenario comparison',exact:true}));
      assert.deepEqual(crossComparison.nondominated_candidate_ids,['routine']);
      assert.equal(crossComparison.combined_portfolio_capacity_or_savings,null);
      const workspacePanel=crossPanel.locator('#owgCrossPacketWorkspace');await open(workspacePanel);
      await workspacePanel.getByLabel('I explicitly retain this private cross-packet workspace.',{exact:true}).check();
      const crossWorkspace=await download(page,workspacePanel.getByRole('button',{name:'Download private cross-packet workspace',exact:true}));
      assert.equal(crossWorkspace.retained_stage,'reviewed_comparison');
      assert.equal(crossWorkspace.inputs.comparison_sha256,crossComparison.comparison_sha256);
      assert.equal(crossWorkspace.current_portfolio_snapshot_restored,false);
      await workspacePanel.getByLabel('Private cross-packet workspace JSON',{exact:true}).setInputFiles({
        name:'synthetic-cross-workspace.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(crossWorkspace))});
      await workspacePanel.getByLabel('Independent cross-packet workspace SHA-256',{exact:true}).fill(crossWorkspace.workspace_sha256);
      await workspacePanel.getByLabel('I explicitly replace the current private cross-packet workspace; the ordinary editor stays unchanged.',{exact:true}).check();
      await workspacePanel.getByRole('button',{name:'Restore exact private cross-packet workspace',exact:true}).click();
      await workspacePanel.getByText(/^Exact private workspace restored/).waitFor();
      const replayedCrossComparison=await download(page,crossPanel.getByRole('button',{name:'Download cross-packet scenario comparison',exact:true}));
      assert.equal(replayedCrossComparison.comparison_sha256,crossComparison.comparison_sha256);
      assert.equal(await crossPanel.getByRole('button',{name:'Download cross-packet portfolio reconciliation',exact:true}).isEnabled(),false);
      assert.equal(await handoffPanel.getByLabel('Human-reviewed opportunity title',{exact:true}).inputValue(),'Synthetic exception candidate');
      const advicePanel=crossPanel.locator('#owgCrossPacketAdvice');await open(advicePanel);
      await advicePanel.getByLabel('Advice common currency',{exact:true}).fill('SEK');
      await advicePanel.getByLabel('Declared portfolio advice focus',{exact:true}).fill('Synthetic hypothetical comparison and missing context');
      await advicePanel.getByLabel('Proposal disclosure for routine',{exact:true}).selectOption('include_original_proposal');
      await advicePanel.getByLabel('I explicitly prepare this exact proposal disclosure scope; sharing is separate.',{exact:true}).check();
      await advicePanel.getByRole('button',{name:'Prepare exact cross-packet advice handoff',exact:true}).click();
      const crossAdvice=await download(page,advicePanel.getByRole('button',{name:'Download selected cross-packet advice handoff',exact:true}));
      assert.equal(crossAdvice.original_proposal_count,1);assert.equal(crossAdvice.original_capture_payloads_included,false);
      assert.equal(crossAdvice.candidate_rows[0].original_proposal_json,originalProposalRaw);
      assert.equal(crossAdvice.candidate_rows[1].original_proposal_json,null);
      const adviceTemplate=await download(page,advicePanel.getByRole('button',{name:'Download blank returned advice template',exact:true}));
      const adviceReturn={...adviceTemplate,candidate_rows:adviceTemplate.candidate_rows.map((r,i)=>({...r,
        assessment:assumption(i?'10':'100',i?'medium':'low'),hypotheses:['Synthetic hypothesis only'],missing_information:['Need actual workload data']}))};
      await advicePanel.getByLabel('Returned cross-packet advice JSON',{exact:true}).setInputFiles({
        name:'synthetic-returned-advice.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(adviceReturn))});
      await advicePanel.getByLabel('I explicitly structurally review this returned hypothetical advice.',{exact:true}).check();
      await advicePanel.getByRole('button',{name:'Structurally review returned cross-packet advice',exact:true}).click();
      const returnedAdviceReview=await download(page,advicePanel.getByRole('button',{name:'Download cross-packet advice review',exact:true}));
      assert.equal(returnedAdviceReview.draft_worklist.confirm_human_reviewed_assumptions,false);
      assert.equal(returnedAdviceReview.human_reviewed_assumptions,false);
      await advicePanel.getByLabel('I explicitly replace the scenario draft with unconfirmed model suggestions; no review transfers.',{exact:true}).check();
      await advicePanel.getByRole('button',{name:'Use returned AI assumptions as unconfirmed scenario draft',exact:true}).click();
      assert.equal(await crossPanel.getByRole('button',{name:'Compare exact cross-packet scenarios',exact:true}).isEnabled(),false);
      assert.equal(await crossPanel.getByRole('button',{name:'Download cross-packet scenario comparison',exact:true}).isEnabled(),false);
      await crossPanel.getByLabel('I reviewed all declared scenario assumptions and uncertainties.',{exact:true}).check();
      await crossPanel.getByRole('button',{name:'Compare exact cross-packet scenarios',exact:true}).click();
      const recomputedAdviceComparison=await download(page,crossPanel.getByRole('button',{name:'Download cross-packet scenario comparison',exact:true}));
      assert.deepEqual(recomputedAdviceComparison.nondominated_candidate_ids,['routine']);
      assert.equal(recomputedAdviceComparison.comparison_sha256,crossComparison.comparison_sha256);
      await crossPanel.getByLabel('I explicitly inspect the current saved portfolio for matching lineage.',{exact:true}).check();
      await crossPanel.getByRole('button',{name:'Reconcile current saved portfolio across packets',exact:true}).click();
      const crossSaved=await download(page,crossPanel.getByRole('button',{name:'Download cross-packet portfolio reconciliation',exact:true}));
      assert.equal(crossSaved.matched_count,0);assert.equal(crossSaved.portfolio_written,false);
      const atomicPlanPanel=crossPanel.locator('#owgCrossPacketBatchPlanning');await open(atomicPlanPanel);
      await atomicPlanPanel.getByText('No eligible selected planning changes are currently available.',{exact:true}).waitFor();
      assert.equal(await atomicPlanPanel.getByRole('button',{name:'Preview selected atomic planning updates',exact:true}).isEnabled(),false);
      assert.equal(await atomicPlanPanel.getByRole('button',{name:'Save all selected planning updates atomically',exact:true}).isEnabled(),false);
      const continuationPanel=crossPanel.locator('#owgCrossPacketContinuation');await open(continuationPanel);
      assert.equal(await continuationPanel.getByLabel('Matched saved opportunity to continue',{exact:true}).locator('option').count(),1);
      assert.equal(await continuationPanel.getByRole('button',{name:'Open exact matched saved opportunity',exact:true}).isEnabled(),false);
      assert.equal(await continuationPanel.getByRole('button',{name:'Transfer exact matched proposal to new shadow skill draft',exact:true}).isEnabled(),false);


      // The browser exercises the real registration preview without altering
      // the shared acceptance fixture's portfolio. SQLite persistence tests
      // separately exercise the atomic commit and forced rollback.
      const registrationPanel=crossPanel.locator('#owgCrossPacketRegistration');await open(registrationPanel);
      await registrationPanel.getByLabel(/^Select unrecorded candidate routine —/).check();
      await registrationPanel.getByLabel(/^Select unrecorded candidate exception —/).check();
      await registrationPanel.getByLabel('I explicitly reviewed these exact original opportunity drafts.',{exact:true}).check();
      await registrationPanel.getByRole('button',{name:'Preview atomic registration of selected opportunities',exact:true}).click();
      const registrationPreview=await download(page,registrationPanel.getByRole('button',{name:'Download exact atomic registration preview',exact:true}));
      assert.equal(registrationPreview.selected_candidate_count,2);assert.equal(registrationPreview.portfolio_written,false);
      assert.equal(registrationPreview.atomic_registration_required,true);
      assert.deepEqual(registrationPreview.candidate_rows.map(r=>r.candidate_id),['routine','exception']);
      assert(registrationPreview.candidate_rows.every(r=>r.state_on_create==='idea'&&r.assessment_on_create===null&&r.planning_on_create===null));
      assert.equal(await registrationPanel.getByRole('button',{name:'Create selected unassessed ideas atomically',exact:true}).isEnabled(),false);
      await registrationPanel.getByLabel(/^Select unrecorded candidate exception —/).uncheck();
      assert.equal(await registrationPanel.getByRole('button',{name:'Download exact atomic registration preview',exact:true}).isEnabled(),false);

      const distinctCandidate=crossPanel.getByRole('combobox',{name:'Distinct cross-packet candidate',exact:true});
      await distinctCandidate.waitFor({state:'visible'});
      assert.equal(await distinctCandidate.count(),1);
      assert.equal(await distinctCandidate.locator('option[value="routine"]').count(),1);
      await crossPanel.getByLabel('Distinct cross-packet candidate',{exact:true}).selectOption('routine');
      await crossPanel.getByLabel('I explicitly select this candidate for ordinary editor review.',{exact:true}).check();
      await crossPanel.getByRole('button',{name:'Review exact cross-packet editor selection',exact:true}).click();
      const crossSelection=await download(page,crossPanel.getByRole('button',{name:'Download cross-packet editor selection receipt',exact:true}));
      assert.equal(crossSelection.packet_sha256,originalPacket.packet_sha256);assert.equal(crossSelection.approval_restored,false);
      await crossPanel.getByLabel('I explicitly replace the ordinary evidence and proposal inputs; no approval transfers.',{exact:true}).check();
      await crossPanel.getByRole('button',{name:'Use selected cross-packet proposal in ordinary editor',exact:true}).click();
      assert.equal(await handoffPanel.getByRole('button',{name:'Create unassessed idea',exact:true}).isEnabled(),false);
      await handoffPanel.getByRole('button',{name:'Review exact proposal',exact:true}).click();
      await handoffPanel.getByText(/^Structural review passed. Review the original proposal and evidence yourself/).waitFor();
      // Exercise the new actual claim review routes and guided declaration editor
      // before the independent operational revision fixture.
      // A prepared collection can become fresh revision evidence while the
      // exact ordinary original proposal and selected packet remain unchanged.
      await collectPanel.getByLabel('I explicitly replace only the fresh revision evidence selection, not the reviewed original proposal or its evidence.',{exact:true}).check();
      await collectPanel.getByRole('button',{name:'Use exact selected collection as fresh revision evidence',exact:true}).click();
      const freshCollectionPanel=handoffPanel.locator('#owgImplementationEvidenceRefresh');await open(freshCollectionPanel);
      await freshCollectionPanel.getByText(/^Selected collection loaded as fresh evidence/).waitFor();
      const selectedFreshCollection=await download(page,freshCollectionPanel.getByRole('button',{name:'Download fresh evidence packet',exact:true}));
      assert.equal(selectedFreshCollection.packet_sha256,collectionReceipt.packet_sha256);
      const unchangedOriginal=await download(page,handoffPanel.getByRole('button',{name:'Download evidence packet',exact:true}));
      assert.equal(unchangedOriginal.packet_sha256,originalPacket.packet_sha256);
      assert.equal(await handoffPanel.getByLabel('Human-reviewed opportunity title',{exact:true}).inputValue(),'Synthetic operational revision original');
      const claimPanel=handoffPanel.locator('#owgImplementationClaimReview');await open(claimPanel);
      await claimPanel.getByRole('button',{name:'Load exact claim review inventory',exact:true}).click();
      const claimInventory=await download(page,claimPanel.getByRole('button',{name:'Download exact claim review inventory',exact:true}));
      assert.equal(claimInventory.proposal_row_count,7);
      assert.equal(claimInventory.citation_occurrence_count,2);
      assert.equal(claimInventory.distinct_cited_event_count,1);
      await claimPanel.getByLabel('Primary opaque reviewer label',{exact:true}).fill('fixture_claim_reviewer');
      await claimPanel.getByLabel('Independent review policy SHA-256',{exact:true}).fill(p('e'));
      await claimPanel.getByLabel('Declared claim review scope',{exact:true}).fill('Review exact selected synthetic examples');
      await claimPanel.getByLabel('I explicitly freeze this exact claim review population and review policy reference.',{exact:true}).check();
      await claimPanel.getByRole('button',{name:'Freeze exact claim review plan',exact:true}).click();
      const claimPlan=await download(page,claimPanel.getByRole('button',{name:'Download frozen claim review plan',exact:true}));
      const claimDeclaration={reviewer_id:claimPlan.reviewer_id,review_record_sha256:p('a'),review_policy_sha256:claimPlan.review_policy_sha256,
        row_dispositions:claimInventory.proposal_rows.map(r=>({row_sha256:r.row_sha256,
          disposition:r.allowed_dispositions.includes('insufficient_evidence')?'insufficient_evidence':r.allowed_dispositions[0],
          review_record_sha256:p('b'),note:'Synthetic independent review'})),
        citation_dispositions:claimInventory.citation_rows.map(r=>({citation_sha256:r.citation_sha256,disposition:'insufficient_context',
          review_record_sha256:p('c'),note:'Synthetic evidence review'})),
        gap_dispositions:claimInventory.coverage_gap_rows.map(r=>({gap_sha256:r.gap_sha256,disposition:'requires_more_evidence',
          review_record_sha256:p('d'),note:'Synthetic coverage review'})),additional_findings:[],followup:'request_revised_proposal'};
      await claimPanel.getByLabel('Complete exact reviewer declaration JSON',{exact:true}).setInputFiles({
        name:'synthetic-reviewer-declaration.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(claimDeclaration))});
      await claimPanel.getByRole('button',{name:'Import complete reviewer declaration',exact:true}).click();
      await claimPanel.getByText(/^Complete exact reviewer declaration imported/).waitFor();
      await claimPanel.getByLabel('I explicitly record all separate complete reviewer declarations.',{exact:true}).check();
      await claimPanel.getByRole('button',{name:'Record complete claim review',exact:true}).click();
      const claimReview=await download(page,claimPanel.getByRole('button',{name:'Download complete claim review',exact:true}));
      assert.equal(claimReview.reviewer_count,1);assert.equal(claimReview.semantic_correctness_verified,false);
      assert.equal(claimReview.all_frozen_occurrences_declared,true);
      await claimPanel.getByLabel('I explicitly prepare this exact review feedback; sharing is separate.',{exact:true}).check();
      await claimPanel.getByRole('button',{name:'Prepare exact claim review feedback for external AI',exact:true}).click();
      const claimFeedback=await download(page,claimPanel.getByRole('button',{name:'Download claim review revision feedback',exact:true}));
      assert.equal(claimFeedback.original_evidence_json,null);assert.equal(claimFeedback.review_sha256,claimReview.review_sha256);
      const claimCandidate={...originalProposal,steps:[{...claim,text:'Inspect independent source before review'}]};
      await claimPanel.getByLabel('Returned feedback candidate proposal JSON',{exact:true}).setInputFiles({
        name:'synthetic-claim-candidate.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(claimCandidate))});
      await claimPanel.getByLabel('I explicitly structurally review this returned candidate.',{exact:true}).check();
      await claimPanel.getByRole('button',{name:'Structurally review returned feedback candidate',exact:true}).click();
      const claimCandidateReview=await download(page,claimPanel.getByRole('button',{name:'Download returned candidate structural comparison',exact:true}));
      assert.equal(claimCandidateReview.previous_grades_not_transferred,true);
      assert.equal(claimCandidateReview.candidate_human_review_required,true);
      assert.equal(await claimPanel.getByRole('button',{name:'Use returned feedback candidate for ordinary proposal review',exact:true}).isEnabled(),false);
      const revisionPanel=handoffPanel.locator('#owgJointProposalRevision');await open(revisionPanel);
      await load(revisionPanel,jointContext,jointContext.joint_sha256,'Original independently pinned minimized joint operational context');
      await revisionPanel.getByLabel('Exact associated target',{exact:true}).selectOption(targetRequest.request_sha256);
      await revisionPanel.getByLabel('Independent target association review SHA-256',{exact:true}).fill(p('e'));
      await revisionPanel.getByLabel('I explicitly reviewed this proposal-to-target association; attribution is not independently verified.',{exact:true}).check();
      await revisionPanel.getByRole('button',{name:'Retain reviewed proposal-to-target association',exact:true}).click();
      await revisionPanel.getByLabel('Opaque association reviewer label',{exact:true}).fill('association_reviewer');
      await revisionPanel.getByLabel('Independent revision handoff review SHA-256',{exact:true}).fill(p('f'));
      await revisionPanel.getByLabel('Declared association UTC minute',{exact:true}).fill(utc(153));
      await revisionPanel.getByLabel('I explicitly prepare the original proposal and selected context for revision; sharing and execution remain separate.',{exact:true}).check();
      await revisionPanel.getByRole('button',{name:'Freeze original proposal revision handoff',exact:true}).click();
      const revisionHandoff=await download(page,revisionPanel.getByRole('button',{name:'Download single-file operational revision handoff',exact:true}));
      assert.equal(revisionHandoff.original_proposal_json,originalProposalRaw);
      assert.equal(JSON.parse(revisionHandoff.original_evidence_json).packet_sha256,originalPacket.packet_sha256);
      assert.equal(revisionHandoff.operational_context.associated_target_count,1);
      assert.equal(revisionHandoff.original_private_checkpoints_replayed_here,false);
      assert.equal(revisionHandoff.proposal_to_runtime_association_independently_verified,false);
      const revised={...originalProposal,steps:[{text:'Review and reconcile invoice source state',basis:'proposed',evidence_refs:[eventRef]}],
        questions:['Which source outcome is missing?'],approval_requirements:['Separate source review']};
      await revisionPanel.getByLabel('Returned complete revision proposal JSON',{exact:true}).setInputFiles({
        name:'synthetic-revised-proposal.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(revised))});
      await revisionPanel.getByLabel('I explicitly request structural review using the original selected evidence.',{exact:true}).check();
      await revisionPanel.getByRole('button',{name:'Structurally review returned revision against original evidence',exact:true}).click();
      const revisionReview=await download(page,revisionPanel.getByRole('button',{name:'Download structural revision comparison',exact:true}));
      assert.equal(revisionReview.removed_question_count,1);assert.equal(revisionReview.removed_approval_requirement_count,1);
      assert.deepEqual(revisionReview.removed_questions,['Who approves exceptions?']);
      assert.deepEqual(revisionReview.removed_approval_requirements,['Review by owner']);
      assert.equal(revisionReview.execution_authorized,false);assert.equal(revisionReview.policy_preservation_verified,false);
      const detail=revisionPanel.getByRole('group',{name:'Detailed exact revision changes and human disposition',exact:true});
      const detailedDiff=await download(page,detail.getByRole('button',{name:'Download detailed exact revision diff',exact:true}));
      assert.equal(detailedDiff.removed_requirement_count,2);
      assert.equal(detailedDiff.sections.find(x=>x.section==='steps').counts.removed,1);
      assert.equal(detailedDiff.sections.find(x=>x.section==='steps').counts.added,1);
      assert.equal(await revisionPanel.getByRole('button',{name:'Use returned revision for ordinary proposal review',exact:true}).isEnabled(),false);
      for(const row of detailedDiff.area_rows.filter(r=>r.requires_review)){
        const area=detail.getByRole('group',{name:row.area.replaceAll('_',' '),exact:true});
        await area.getByLabel('Reviewed change area disposition',{exact:true}).selectOption('reviewed_for_ordinary_review');
        await area.getByLabel('Independent change area review SHA-256',{exact:true}).fill(p('e'));
      }
      for(const section of detailedDiff.sections)for(const row of section.rows.filter(r=>r.requires_removed_requirement_disposition)){
        const group=detail.getByRole('group',{name:'Removed '+row.section.replaceAll('_',' ')+' occurrence '+(row.before_index+1),exact:true});
        await group.getByLabel('Reviewed removed requirement disposition',{exact:true}).selectOption('addressed_in_candidate');
        await group.getByLabel('Exact candidate row reviewed as addressing removal',{exact:true}).selectOption('steps|0');
        await group.getByLabel('Independent removed requirement review SHA-256',{exact:true}).fill(p('f'));
      }
      await detail.getByLabel('Opaque revision disposition reviewer label',{exact:true}).fill('fixture_human_reviewer');
      await detail.getByLabel('Independent overall disposition SHA-256',{exact:true}).fill(p('f'));
      await detail.getByLabel('Declared revision disposition UTC minute',{exact:true}).fill(utc(154));
      await detail.getByLabel('I explicitly reviewed these exact changed areas and removed occurrences; ordinary review is not approval.',{exact:true}).check();
      await detail.getByRole('button',{name:'Record explicit human revision disposition',exact:true}).click();
      const disposition=await download(page,detail.getByRole('button',{name:'Download human revision disposition',exact:true}));
      assert.equal(disposition.reviewed_for_ordinary_review_only,true);assert.equal(disposition.company_approval_granted,false);
      await load(detail,disposition,disposition.disposition_sha256,'Revalidate exact detailed revision disposition');
      await detail.getByText('Exact original disposition revalidated: '+disposition.disposition_sha256,{exact:true}).waitFor();
      await revisionPanel.getByLabel('I retained the revision review and explicitly select this candidate for ordinary proposal review; no approval is transferred.',{exact:true}).check();
      await revisionPanel.getByRole('button',{name:'Use returned revision for ordinary proposal review',exact:true}).click();
      await handoffPanel.getByText(/^Returned revision selected. Enter human-reviewed opportunity details/).waitFor();
      assert.equal(await handoffPanel.getByLabel('Human-reviewed opportunity title',{exact:true}).inputValue(),'');
      assert.equal(await handoffPanel.getByRole('button',{name:'Create unassessed idea',exact:true}).isEnabled(),false);
      // Fresh observed evidence is a different packet, not an automatic
      // migration of the old proposal's packet-local citations.
      await handoffPanel.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Synthetic reviewed candidate');
      await handoffPanel.getByRole('button',{name:'Review exact proposal',exact:true}).click();
      await handoffPanel.getByText(/^Structural review passed. Review the original proposal and evidence yourself/).waitFor();
      const refresh=handoffPanel.locator('#owgImplementationEvidenceRefresh');await open(refresh);
      const freshSource=JSON.parse(JSON.stringify(originalSource));
      freshSource.canonical_evidence[0].events[0].window_title='Synthetic observed exception review';
      freshSource.provenance.requested_window={since:'2026-11-29T00:00:00Z',until:'2026-11-29T01:00:00Z'};
      await refresh.getByLabel('Fresh original human-work evidence JSON files',{exact:true}).setInputFiles({
        name:'synthetic-fresh-evidence.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(freshSource))});
      await refresh.getByLabel('I explicitly prepare this ordered fresh evidence selection locally.',{exact:true}).check();
      await refresh.getByRole('button',{name:'Prepare fresh evidence packet locally',exact:true}).click();
      const freshPacket=await download(page,refresh.getByRole('button',{name:'Download fresh evidence packet',exact:true}));
      assert.notEqual(freshPacket.packet_sha256,originalPacket.packet_sha256);
      await refresh.getByLabel('I explicitly compare the exact original and fresh selected evidence and reviewed prior proposal.',{exact:true}).check();
      await refresh.getByRole('button',{name:'Compare exact original and fresh selected evidence',exact:true}).click();
      const evidenceComparison=await download(page,refresh.getByRole('button',{name:'Download exact evidence comparison',exact:true}));
      assert.equal(evidenceComparison.event_state_counts.unique_reference_changed_observed_payload,1);
      assert.deepEqual(evidenceComparison.event_rows[0].unique_payload_field_changes.changed_value_fields,['window_title']);
      assert.equal(evidenceComparison.actual_cross_bundle_identity_verified,false);
      await refresh.getByLabel('I explicitly prepare a fresh revision handoff; sharing is separate.',{exact:true}).check();
      await refresh.getByRole('button',{name:'Prepare fresh evidence revision authoring handoff',exact:true}).click();
      const freshAuthoring=await download(page,refresh.getByRole('button',{name:'Download fresh evidence revision handoff',exact:true}));
      assert.equal(freshAuthoring.original_evidence_json,null);assert.equal(freshAuthoring.fresh_evidence_is_only_observed_event_citation_source,true);
      assert.equal(JSON.parse(freshAuthoring.fresh_evidence_json).packet_sha256,freshPacket.packet_sha256);
      const freshRevision={...revised,packet_sha256:freshPacket.packet_sha256};
      await refresh.getByLabel('Returned fresh evidence implementation proposal JSON',{exact:true}).setInputFiles({
        name:'synthetic-fresh-revised-proposal.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(freshRevision))});
      await refresh.getByLabel('I explicitly request structural review against the exact fresh evidence.',{exact:true}).check();
      await refresh.getByRole('button',{name:'Structurally review returned fresh evidence proposal',exact:true}).click();
      const freshReview=await download(page,refresh.getByRole('button',{name:'Download fresh proposal structural comparison',exact:true}));
      assert.equal(freshReview.fresh_packet_sha256,freshPacket.packet_sha256);
      assert.equal(freshReview.same_exact_design_fields_with_fresh_citations,true);
      assert.equal(freshReview.execution_authorized,false);
      await refresh.getByLabel('I explicitly retain a private fresh revision checkpoint.',{exact:true}).check();
      const refreshCheckpoint=await download(page,refresh.getByRole('button',{name:'Download private fresh revision checkpoint',exact:true}));
      assert.equal(refreshCheckpoint.retained_stage,'reviewed_revision');
      assert.equal(refreshCheckpoint.inputs.revision.revision_sha256,freshReview.revision_sha256);
      assert.equal(refreshCheckpoint.approval_restored,false);
      await refresh.getByLabel('Private fresh revision checkpoint JSON',{exact:true}).setInputFiles({
        name:'synthetic-fresh-revision-checkpoint.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(refreshCheckpoint))});
      await refresh.getByLabel('Independent fresh revision checkpoint SHA-256',{exact:true}).fill(refreshCheckpoint.checkpoint_sha256);
      await refresh.getByLabel('I explicitly replace the current ordinary editor and fresh revision inputs with this private checkpoint.',{exact:true}).check();
      await refresh.getByRole('button',{name:'Restore private fresh revision checkpoint',exact:true}).click();
      await handoffPanel.getByText(/^Private revision original inputs restored. Review the exact original proposal again/).waitFor();
      assert.equal(await refresh.getByRole('button',{name:'Use fresh evidence and returned proposal for ordinary review',exact:true}).isEnabled(),false);
      await handoffPanel.getByRole('button',{name:'Review exact proposal',exact:true}).click();
      await refresh.getByText(/^Exact fresh revision stages restored after ordinary original review/).waitFor();
      const replayedFresh=await download(page,refresh.getByRole('button',{name:'Download fresh proposal structural comparison',exact:true}));
      assert.equal(replayedFresh.revision_sha256,freshReview.revision_sha256);
      assert.equal(await refresh.getByRole('button',{name:'Use fresh evidence and returned proposal for ordinary review',exact:true}).isEnabled(),false);
      await refresh.getByLabel('I explicitly replace the editor inputs with the fresh evidence and returned proposal for ordinary review only.',{exact:true}).check();
      await refresh.getByRole('button',{name:'Use fresh evidence and returned proposal for ordinary review',exact:true}).click();
      await handoffPanel.getByText(/^Fresh evidence and returned proposal selected. Enter human-reviewed details/).waitFor();
      assert.equal(await handoffPanel.getByLabel('Human-reviewed opportunity title',{exact:true}).inputValue(),'');
      assert.equal(await handoffPanel.getByRole('button',{name:'Create unassessed idea',exact:true}).isEnabled(),false);
      const selectedFresh=await download(page,handoffPanel.getByRole('button',{name:'Download evidence packet',exact:true}));
      assert.equal(selectedFresh.packet_sha256,freshPacket.packet_sha256);
      await load(joint,jointContext,jointContext.joint_sha256,'Revalidate exact minimized joint improvement context');
      await joint.getByText('Original joint improvement context matches: '+jointContext.joint_sha256,{exact:true}).waitFor();
      await joint.getByLabel('Selected private checkpoint to remove',{exact:true}).selectOption(privateCheckpoint.checkpoint_sha256);
      await joint.getByLabel('I retained any needed original and explicitly remove this draft checkpoint.',{exact:true}).check();
      await joint.getByRole('button',{name:'Remove selected private source checkpoint',exact:true}).click();
      assert.equal(await joint.getByRole('button',{name:'Download joint runtime and source improvement context',exact:true}).isEnabled(),false);
      await feedback.getByLabel('Selected finding to remove',{exact:true}).selectOption(targetRequest.request_sha256);
      await feedback.getByRole('button',{name:'Remove selected improvement finding',exact:true}).click();
      assert.equal(await feedback.getByRole('button',{name:'Download selected external AI improvement context',exact:true}).isEnabled(),false);
      await compare.getByLabel('Selected earlier snapshot to remove',{exact:true}).selectOption(targetRequest.request_sha256);
      await compare.getByLabel('I explicitly remove this draft snapshot and retain the original separately.',{exact:true}).check();
      await compare.getByRole('button',{name:'Remove selected earlier snapshot',exact:true}).click();
      assert.equal(await compare.getByRole('button',{name:'Download minimized runtime window comparison',exact:true}).isEnabled(),false);
    }finally{
      await page.evaluate(async id=>{
        const response=await fetch('/v1/automation-monitoring/deployments/'+id+'/delete',{method:'POST'});
        if(!response.ok)throw Error('Synthetic local monitoring cleanup refused: '+response.status);
      },deploymentId);
    }

    assert.equal(requests.length,0);
  }finally{page.off('request',spy);}
}
module.exports={exerciseCompanyRelease};
