/* Production dashboard path: separate study roles and exact local artifact handoff. */
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');

async function download(page,control){
  const [event]=await Promise.all([page.waitForEvent('download'),control.click()]);
  return JSON.parse(await fs.readFile(await event.path(),'utf8'));
}
async function load(panel,value,pin,group){
  const box=panel.getByRole('group',{name:group,exact:true});
  await box.getByLabel('Local JSON file',{exact:true}).setInputFiles({
    name:'synthetic-study-artifact.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))});
  await box.getByLabel('Retained document pin',{exact:true}).fill(pin);
  await box.getByRole('button',{name:'Validate and load',exact:true}).click();
}
async function switchRole(root,role,current=false){
  await root.getByLabel('Participant role',{exact:true}).selectOption(role);
  if(current)await root.getByLabel('I exported any needed artifacts and intend to clear the existing role before switching.',{exact:true}).check();
  await root.getByRole('button',{name:'Open selected role',exact:true}).click();
}
async function checkpoint(page,coordinator){
  await coordinator.getByLabel('I explicitly want to retain the private frozen coordinator state locally.',{exact:true}).check();
  return download(page,coordinator.getByRole('button',{name:'Download private checkpoint',exact:true}));
}
async function restore(coordinator,value){
  await coordinator.getByLabel('I explicitly want to replace the current coordinator state when restoring.',{exact:true}).check();
  await load(coordinator,value,value.checkpoint_sha256,'Restore exact private coordinator checkpoint');
}
async function open(detail){
  if(!await detail.evaluate(n=>n.open))await detail.locator(':scope > summary').click();
}

/* Exercise the actual served modules and the unblinded custodian role, not
 * a test-only verifier. Node generates the exact synthetic pinned artifacts
 * using the same pure collector module that the server serves to the browser. */
async function exerciseNativeCustodian(page,root){
  const {createObserver}=await import('../../shared/native_client_observation.mjs');
  const {bundleBody}=await import('../../shared/native_client_observation_bundle.mjs');
  const {createHash}=require('node:crypto');
  const sha=x=>createHash('sha256').update(x,'utf8').digest('hex');
  const c=createObserver(sha),p=n=>String(n).repeat(64),id=n=>'00000000-0000-4000-8000-'+String(n).padStart(12,'0');
  const skill='---\nname: demo\n---\nSynthetic review skill.';
  const task='/demo synthetic-input',policy='synthetic reviewed policy',answer='synthetic final result';
  const setupBody={format:'openworkgraph.native-skill-project-receipt.v1',operation:'review',
    package_sha256:p(1),packet_sha256:p(2),proposal_sha256:p(3),skill_relative_path:'.claude/skills/demo/SKILL.md',
    skill_sha256:sha(skill),exact_installed_file_checked:true,skill_present_after_operation:true,
    project_isolation_verified:false,client_discovery_verified:false,skill_invocation_verified:false,
    client_permissions_verified:false,deployment_verified:false,business_outcome_verified:false,execution_authorized:false};
  const setup={...setupBody,receipt_sha256:c.digest(setupBody)},setupJson=JSON.stringify(setup,null,2);
  const plan=c.prepare({capture_id:id(1),declared_client_version:'2.1.400',setup,setup_pin:setup.receipt_sha256,
    setup_file_sha256:sha(setupJson),installed_skill_sha256:sha(skill),project_path:'/private/project',
    task_text:task,task_sha256:sha(task),policy_record_sha256:sha(policy),reviewed_tool_names:['Read'],
    prepared_at_ms:1000,confirm_isolated:true});
  function event(type,n,detail){
    return c.record(plan,plan.plan_sha256,{hook_event_name:type,session_id:'private-session',
      permission_mode:'default',cwd:'/private/project',...detail},
      {event_id:id(n),observed_at_ms:1000+n,resolved_cwd:'/private/project',payload_sha256:p(9)});
  }
  const events=[event('SessionStart',2,{source:'startup'}),
    event('UserPromptExpansion',3,{command_name:'demo',command_source:'projectSettings',expansion_type:'slash_command',prompt:task}),
    event('UserPromptSubmit',4,{prompt:'private expanded prompt'}),
    event('Stop',5,{last_assistant_message:answer,stop_hook_active:false}),
    event('SessionEnd',6,{reason:'prompt_input_exit'})];
  const final={closed_at_ms:1100,installed_skill_sha256_after:sha(skill),output_file_sha256:sha(answer),
    operator_confirmed_session_closed:true};
  const review=c.review(plan,plan.plan_sha256,events,final),reviewJson=c.canonical(review)+'\n';
  const reviewFilePin=sha(reviewJson);
  const body=bundleBody(c.canonical,{plan,events,review,reviewJson,reviewFileSha:reviewFilePin});
  const bundle={...body,bundle_sha256:c.digest(body)};
  const originalPacket={format:'openworkgraph.implementation-delivery-review-packet.v1',
    items:[{blind_id:'blind_item_1',reference_description:'Synthetic opportunity',importance:'critical',
      artifact_pins:{reviewed_spec_sha256:p(1),skill_sha256:plan.skill_sha256,client_setup_sha256:plan.setup_file_sha256,
        invocation_sha256:reviewFilePin,output_sha256:sha(answer),source_check_sha256:p(5),
        source_state_sha256:p(6),acceptance_rubric_sha256:p(7)}}],
    arm_labels_removed:true,private_mapping_included:false,blinding_verified:false,execution_authorized:false,external_sharing_authorized:false};
  const packet={...originalPacket,packet_sha256:c.digest(originalPacket)};
  function file(name,value){return {name,mimeType:'application/octet-stream',buffer:Buffer.from(value,'utf8')};}
  const uploads=[];
  const requestSpy=req=>{
    const data=req.postData()||'';
    if((req.method()!=='GET'&&req.url().includes('implementation_delivery_'))||
      [bundle.bundle_sha256,reviewFilePin,'synthetic-input','synthetic final result','private expanded prompt'].some(marker=>data.includes(marker)))
      uploads.push({method:req.method(),url:req.url()});
  };
  page.on('request',requestSpy);
  try{
    await switchRole(root,'native_custodian',true);
    const custodian=root.locator('#owgNativeInvocationInspection');
    await custodian.waitFor();
    assert.equal(await root.locator('#owgStudyCoordinator').count(),0);
    const inputMode=custodian.getByLabel('Observation artifact input',{exact:true});
    await inputMode.selectOption('portable');
    const bundleField=custodian.getByLabel('Original minimized observation bundle',{exact:true});
    await bundleField.setInputFiles(file('bundle.json',c.canonical(bundle)+'\n'));
    await custodian.getByLabel('Independently retained bundle pin',{exact:true}).fill(bundle.bundle_sha256);
    await custodian.getByLabel('Independently retained plan pin',{exact:true}).fill(plan.plan_sha256);
    await custodian.getByLabel('Independently retained canonical review pin',{exact:true}).fill(review.review_sha256);
    await custodian.getByLabel('Independently retained invocation file byte pin',{exact:true}).fill(reviewFilePin);
    await custodian.getByLabel('Original installed-skill setup receipt',{exact:true}).setInputFiles(file('setup.json',setupJson));
    await custodian.getByLabel('Exact reviewed SKILL.md',{exact:true}).setInputFiles(file('SKILL.md',skill));
    await custodian.getByLabel('Exact one-line command file',{exact:true}).setInputFiles(file('task.txt',task));
    await custodian.getByLabel('Original permission review artifact',{exact:true}).setInputFiles(file('policy.txt',policy));
    await custodian.getByLabel('Original final output file',{exact:true}).setInputFiles(file('output.txt',answer));
    const confirmation=custodian.getByLabel('I am authorized to inspect these local artifacts and understand this does not verify a business outcome.',{exact:true});
    const recompute=custodian.getByRole('button',{name:'Recompute exact native observation',exact:true});
    await confirmation.check();
    await recompute.click();
    await custodian.getByRole('heading',{name:'Consistent retained observations (not a passed case)',exact:true}).waitFor();
    const inspected=await download(page,custodian.getByRole('button',{name:'Download minimized inspection receipt',exact:true}));
    assert.equal(inspected.event_count,5);
    assert.equal(inspected.all_original_artifacts_matched,true);
    assert.equal(inspected.invocation_artifact_file_sha256,reviewFilePin);
    assert.equal(inspected.business_outcome_verified,false);
    assert.equal(inspected.execution_authorized,false);
    assert(!JSON.stringify(inspected).includes('private expanded prompt'));
    const bindingGroup=custodian.getByRole('group',{name:'Bind inspection to one existing acceptance item',exact:true});
    await load(bindingGroup,packet,packet.packet_sha256,'Original blinded delivery reviewer packet');
    await bindingGroup.getByLabel('Exact blind item ID',{exact:true}).selectOption('blind_item_1');
    await bindingGroup.getByLabel('I am the authorized evidence custodian and will not expose treatment metadata to a blinded grader without approval.',{exact:true}).check();
    await bindingGroup.getByRole('button',{name:'Check exact acceptance item binding',exact:true}).click();
    await bindingGroup.getByText('Exact item binding recomputed.',{exact:true}).waitFor();
    const binding=await download(page,bindingGroup.getByRole('button',{name:'Download minimized acceptance binding',exact:true}));
    assert.equal(binding.automatic_grade_performed,false);
    assert.equal(binding.all_acceptance_invocation_artifacts_matched,true);
    assert.equal(binding.blind_id,'blind_item_1');
    // Changing any original invalidates both the inspection and its binding.
    await custodian.getByLabel('Original final output file',{exact:true}).setInputFiles(file('changed.txt','changed output'));
    assert.equal(await custodian.getByRole('button',{name:'Download minimized inspection receipt',exact:true}).isEnabled(),false);
    assert.equal(await bindingGroup.count(),0);
    await confirmation.check();
    await recompute.click();
    await custodian.getByText('Native observation refused. Check the original files, exact event inventory and independently retained pins.',{exact:true}).waitFor();
    // Verify individual files through the same actual dashboard role.
    await custodian.getByLabel('Original final output file',{exact:true}).setInputFiles(file('output.txt',answer));
    await inputMode.selectOption('individual');
    await custodian.getByLabel('Original plan.json',{exact:true}).setInputFiles(file('plan.json',c.canonical(plan)+'\n'));
    await custodian.getByLabel('Original review.json',{exact:true}).setInputFiles(file('review.json',reviewJson));
    await custodian.getByLabel('Original event JSON files (select all retained files)',{exact:true}).setInputFiles(events.map(e=>file(e.event_id+'.json',c.canonical(e)+'\n')));
    await confirmation.check();
    await recompute.click();
    await custodian.getByRole('heading',{name:'Consistent retained observations (not a passed case)',exact:true}).waitFor();
    const individual=await download(page,custodian.getByRole('button',{name:'Download minimized inspection receipt',exact:true}));
    assert.equal(individual.inspection_sha256,inspected.inspection_sha256);
    await switchRole(root,'delivery_reviewer',true);
    assert.equal(await custodian.count(),0);
    assert.equal(await root.getByRole('group',{name:'Bind inspection to one existing acceptance item',exact:true}).count(),0);
    assert.equal(uploads.length,0,JSON.stringify(uploads));
  }finally{page.off('request',requestSpy);}
}

async function exercise(page){
  const root=page.locator('#owgImplementationDeliveryStudy');
  await root.waitFor({state:'attached'});await open(root);
  const data=await page.evaluate(async()=>{
    const s=await import('/implementation_delivery_study.js');
    const d=await import('/implementation_delivery_execution.js');
    const files={source_state_sha256:'synthetic source',documentation_sha256:'synthetic documentation',
      connector_scope_sha256:'synthetic connector scope',task_sha256:'synthetic task',model_settings_sha256:'synthetic model settings',owg_evidence_artifact_sha256:'synthetic OWG evidence'};
    const pins={};
    for(const [key,value] of Object.entries(files)){
      const raw=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value));
      pins[key]=Array.from(new Uint8Array(raw),v=>v.toString(16).padStart(2,'0')).join('');
    }
    const p='a'.repeat(64),plan=await s.freezeStudy({study_id:'synthetic_pilot',currency:'SEK',protocol_sha256:p,enrollment_sha256:p,
      units:[{unit_id:'unit_1',team_id:'team_1',workflow_family:'invoice',model_id:'fixture_model',
        ...pins,review_rubric_sha256:p,consent_record_sha256:p,operators:{native:'op_native',owg:'op_owg'},
        truth:[{truth_id:'truth_1',importance:'critical',evidence_sha256:p,description:'Synthetic independent reference'}]}]},true);
    const spec=d.protocolTemplate(plan,100,100);
    Object.assign(spec,{acceptance_rubric_sha256:p,labor_policy_sha256:p,cost_policy_sha256:p});
    const protocol=await d.freezeProtocol(plan,plan.plan_sha256,spec,true);
    return {plan,protocol,files,p};
  });
  const requests=[];
  const observe=request=>{if(request.method()!=='GET'&&request.url().includes('implementation_delivery_'))requests.push(request.url());};
  page.on('request',observe);
  try{
    await switchRole(root,'coordinator');
    let coordinator=root.locator('#owgStudyCoordinator');
    await load(coordinator,data.plan,data.plan.plan_sha256,'Restore separately retained study plan');
    await coordinator.locator('#owgStudyProtocol').waitFor();
    await load(coordinator,data.protocol,data.protocol.protocol_sha256,'Restore existing measurement protocol');
    const discovery=coordinator.locator('#owgStudyDiscovery');
    await discovery.waitFor();
    await discovery.getByLabel('Assigned unit and arm',{exact:true}).selectOption('1');
    await discovery.getByLabel('I will share this arm-specific order only with its authorized operator.',{exact:true}).check();
    const order=await download(page,discovery.getByRole('button',{name:'Download only this arm work order',exact:true}));
    assert.equal(order.arm,'owg');assert.equal(JSON.stringify(order).includes('Synthetic independent reference'),false);
    assert.equal(order.execution_authorized,false);
    const saved=await checkpoint(page,coordinator);
    await switchRole(root,'operator',true);
    assert.equal(await root.locator('#owgStudyCoordinator').count(),0);
    const operator=root.locator('#owgStudyOperator');
    await load(operator,order,order.order_sha256,'Assigned arm work order');
    await operator.getByText('Same AI with OWG evidence',{exact:true}).waitFor();
    const scopeLabels={source_state_sha256:'Frozen source state',documentation_sha256:'Company documentation',
      connector_scope_sha256:'Authorized connector scope',task_sha256:'Exact task instructions',model_settings_sha256:'Model settings',owg_evidence_artifact_sha256:'Exact OWG treatment evidence'};
    for(const [key,label] of Object.entries(scopeLabels)){
      const group=operator.getByRole('group',{name:label,exact:true});
      await group.locator('input[type=file]').setInputFiles({name:'scope.txt',mimeType:'text/plain',buffer:Buffer.from(data.files[key])});
      await group.getByRole('button',{name:'Check exact file',exact:true}).click();
      await group.getByText('Exact bytes match.',{exact:true}).waitFor();
    }
    for(const label of ['Actual retained request or prepared-input artifact','Complete retained model output artifact']){
      await operator.getByRole('group',{name:label,exact:true}).getByLabel('Digest',{exact:true}).fill(data.p);
    }
    await operator.getByRole('button',{name:'Add returned candidate',exact:true}).click();
    await operator.getByLabel('Candidate description',{exact:true}).fill('Synthetic candidate from external model');
    await operator.getByRole('group',{name:'Candidate artifact digest',exact:true}).getByLabel('Digest',{exact:true}).fill(data.p);
    await operator.getByLabel('I retained every returned candidate, checked the exact assigned artifacts, used only the assigned context, and did not add answers after seeing independent grades.',{exact:true}).check();
    await operator.getByRole('button',{name:'Validate complete arm return',exact:true}).click();
    const returned=await download(page,operator.getByRole('button',{name:'Download arm return bundle',exact:true}));
    assert.equal(returned.work_return.observation.candidates.length,1);
    await switchRole(root,'coordinator',true);
    coordinator=root.locator('#owgStudyCoordinator');await restore(coordinator,saved);
    await coordinator.locator('#owgStudyDiscovery').waitFor();
    await load(coordinator,returned,returned.return_sha256,'Import one arm return bundle');
    await coordinator.getByText('Arm return reconciled against the exact frozen work order.',{exact:true}).waitFor();
    const review=coordinator.locator('#owgStudyBlindReview');await open(review);
    await review.getByLabel('I freeze this exact returned candidate population for independent review. Replacing a packet clears prior grades and delivery results.',{exact:true}).check();
    await review.getByRole('button',{name:'Generate blinded reviewer packet and private mapping',exact:true}).click();
    const packet=await download(page,review.getByRole('button',{name:'Download independent reviewer packet',exact:true}));
    assert.equal(packet.items.length,1);assert.equal(packet.items[0].arm,undefined);
    const reviewerCheckpoint=await checkpoint(page,coordinator);
    await switchRole(root,'reviewer',true);
    const reviewer=root.locator('#owgStudyReviewer');
    await load(reviewer,packet,packet.packet_sha256,'Independent blinded reviewer packet');
    await reviewer.getByText('Synthetic candidate from external model',{exact:true}).waitFor();
    await reviewer.getByLabel('Reviewer ID',{exact:true}).fill('independent_reviewer');
    await reviewer.getByLabel('Independent grade',{exact:true}).selectOption('matched');
    await reviewer.getByLabel('Matched reference',{exact:true}).selectOption('truth_1');
    await reviewer.getByRole('group',{name:'Retained independent review evidence',exact:true}).getByLabel('Digest',{exact:true}).fill(data.p);
    await reviewer.getByRole('button',{name:'Save independent grade for this candidate',exact:true}).click();
    await reviewer.getByText('Saved matched.',{exact:true}).waitFor();
    await reviewer.getByLabel('I reviewed these candidates independently using the frozen rubric, and unresolved grades remain unresolved.',{exact:true}).check();
    await reviewer.getByRole('button',{name:'Validate grade return',exact:true}).click();
    const grades=await download(page,reviewer.getByRole('button',{name:'Download grade return',exact:true}));
    assert.equal(grades.grades[0].truth_id,'truth_1');
    await switchRole(root,'coordinator',true);
    coordinator=root.locator('#owgStudyCoordinator');await restore(coordinator,reviewerCheckpoint);
    await coordinator.locator('#owgStudyBlindReview').waitFor();
    await load(coordinator,grades,grades.grades_sha256,'Independent grade return');
    const ledger=coordinator.locator('#owgStudyDelivery');await ledger.waitFor();
    await ledger.getByLabel('I have retained all reported attempts, labor, shared costs and independent review evidence; unknowns remain unknown.',{exact:true}).check();
    await ledger.getByRole('button',{name:'Validate ledger and calculate implementation report',exact:true}).click();
    const results=coordinator.locator('#owgStudyResults');await results.waitFor();
    const report=await download(page,results.getByRole('button',{name:'Download PRIVATE implementation comparison',exact:true}));
    assert.equal(report.execution_authorized,false);assert.equal(report.deployment_authorized,false);
    assert.equal(report.arms.owg.usable_skill.lower.numerator,0);
    assert.equal(report.arms.owg.human_minutes,null);
    assert.equal(report.gates.discovery_review_coverage,'unresolved');
    assert.equal(report.gates.delivery_inventory_coverage,'unresolved');
    assert.equal(requests.length,0);
    await coordinator.getByLabel('I intend to clear the private state in this tab, including unsaved edits.',{exact:true}).check();
    await coordinator.getByRole('button',{name:'Clear coordinator from browser memory',exact:true}).click();
    await coordinator.getByText('Private coordinator state cleared from browser memory.',{exact:false}).waitFor();
    await exerciseNativeCustodian(page,root);
    await root.locator(':scope > summary').click();
  }finally{page.off('request',observe);}
}
module.exports={exercise};
