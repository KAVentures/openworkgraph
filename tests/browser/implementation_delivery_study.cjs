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
    await root.locator(':scope > summary').click();
  }finally{page.off('request',observe);}
}
module.exports={exercise};
