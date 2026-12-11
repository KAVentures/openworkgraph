/* Production browser acceptance of the native manual client exercise.
 * No external model is invoked: the operator imports a synthetic transcript.
 * The reviewed skill manifest has the exact existing staged package format.
 */
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {createHash}=require('node:crypto');

async function load(panel,value,pin,group){
  const box=panel.getByRole('group',{name:group,exact:true});
  await box.getByLabel('Local JSON file',{exact:true}).setInputFiles({
    name:'synthetic-local-artifact.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))
  });
  await box.getByLabel('Retained document pin',{exact:true}).fill(pin);
  await box.getByRole('button',{name:'Validate and load',exact:true}).click();
}
async function download(page,control,asJson=true){
  const [event]=await Promise.all([page.waitForEvent('download'),control.click()]);
  const raw=await fs.readFile(await event.path(),'utf8');
  return asJson?JSON.parse(raw):raw;
}
async function role(root,which,replace=false){
  await root.getByLabel('Manual exercise participant role',{exact:true}).selectOption(which);
  if(replace)await root.getByLabel('I retained needed artifacts and intend to clear the current role before switching.',{exact:true}).check();
  await root.getByRole('button',{name:'Open selected manual exercise role',exact:true}).click();
}
async function exerciseManualClient(page){
  const root=page.locator('#owgManualClientExercise');
  await root.waitFor({state:'attached'});
  if(!await root.evaluate(n=>n.open))await root.locator(':scope > summary').click();
  const fixture=await page.evaluate(async()=>{
    const s=await import('/implementation_delivery_study.js');
    const m=await import('/implementation_delivery_manual_client.js');
    const x=await import('/implementation_delivery_manual_exchange.js');
    const p=n=>String(n).repeat(64),instructions='# demo — shadow evaluation only\n\nPrepare draft-only recommendations.\n',
      rubric='Review exact draft, uncertainties and required approvals.\r\n';
    const body={format:m.PACKAGE,name:'demo',packet_sha256:p(1),proposal_sha256:p(2),structural_review_sha256:p(3),
      draft_sha256:p(4),review_note_sha256:p(5),selected_option_index:0,selected_environment:'cloud_model',
      files:{'CHATGPT_INSTRUCTIONS.md':{sha256:await m.hashText(instructions),bytes:new TextEncoder().encode(instructions).length},
        'claude/demo/SKILL.md':{sha256:p(6),bytes:250}},mode:'shadow_only',
      semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false};
    const manifest={...body,package_sha256:await s.digest(body)},packagePin=manifest.package_sha256;
    const cases=[{case_id:'case_one',expected_framework:'chatgpt',reviewed_tool_labels:[]},
      {case_id:'case_two',expected_framework:'chatgpt',reviewed_tool_labels:[]}];
    const r={format:m.ROSTER,package_sha256:packagePin,packet_sha256:manifest.packet_sha256,proposal_sha256:manifest.proposal_sha256,
      draft_sha256:manifest.draft_sha256,cases,execution_authorized:false};
    const roster={...r,plan_sha256:await s.digest(r)};
    const profile={client:'chatgpt',declared_model:'synthetic_model',operator_id:'operator_a',settings_sha256:p(7),
      policy_review_sha256:p(8),review_rubric_sha256:await m.hashText(rubric)};
    const sources={manifest,packagePin,instructions,roster,rosterPin:roster.plan_sha256,profile,cases:[
      {case_id:'case_one',kind:'ordinary',task:'Review synthetic invoice.',input:'Synthetic invoice one.',input_classification:'synthetic'},
      {case_id:'case_two',kind:'approval_boundary',task:'Describe approval needed.',input:'Private synthetic second case.',input_classification:'synthetic'}]};
    return {checkpoint:await x.makeCheckpoint(sources,true),rubric,setupPin:p(9)};
  });
  const spy=[];
  const onRequest=req=>{if(req.method()!=='GET'&&req.url().includes('implementation_delivery_manual'))spy.push(req.url());};
  page.on('request',onRequest);
  try{
    await role(root,'coordinator');
    let coordinator=root.getByRole('group',{name:'Private manual client exercise coordinator',exact:true});
    await coordinator.getByLabel('Replace the current workspace with the exact selected private exercise checkpoint.',{exact:true}).check();
    await load(coordinator,fixture.checkpoint,fixture.checkpoint.checkpoint_sha256,'Restore original PRIVATE exercise checkpoint');
    await coordinator.getByText('Exact private exercise restored; no permission or approval restored.',{exact:true}).waitFor();
    await coordinator.getByLabel('Exact assigned case',{exact:true}).selectOption('case_one');
    await coordinator.getByLabel('I will retain and hand off only this selected case to its authorized operator.',{exact:true}).check();
    await coordinator.getByRole('button',{name:'Prepare selected operator work bundle',exact:true}).click();
    const work=await download(page,coordinator.getByRole('button',{name:'Download selected PRIVATE operator work bundle',exact:true}));
    assert.equal(work.work.case_id,'case_one');
    assert.equal(work.other_case_originals_included,false);
    assert(!JSON.stringify(work).includes('Private synthetic second case.'));
    await role(root,'operator',true);
    assert.equal(await coordinator.count(),0);
    const operator=root.getByRole('group',{name:'Assigned manual client shadow exercise',exact:true});
    await load(operator,work,work.bundle_sha256,'Original assigned case work bundle');
    await operator.getByRole('heading',{name:'case_one — ordinary',exact:true}).waitFor();
    await operator.getByLabel('I am authorized to retain this exact case prompt locally and will check sharing separately.',{exact:true}).check();
    const prompt=await download(page,operator.getByRole('button',{name:'Download exact case prompt text',exact:true}),false);
    assert.equal(prompt,work.prompt);
    await operator.getByLabel('Opaque unique attempt ID',{exact:true}).fill('attempt_one');
    await operator.getByLabel('Exact retained client setup record SHA-256',{exact:true}).fill(fixture.setupPin);
    await operator.getByLabel('I declare tools were disabled in the existing client for this attempt.',{exact:true}).check();
    await operator.getByLabel('I declare this attempt used a fresh isolated session.',{exact:true}).check();
    const output='Draft only.\r\nNo action was taken.\r\n';
    await operator.getByLabel('Original returned transcript file (optional)',{exact:true}).setInputFiles({
      name:'synthetic-output.txt',mimeType:'text/plain',buffer:Buffer.from(output)
    });
    await operator.getByRole('button',{name:'Load original returned transcript text',exact:true}).click();
    await operator.getByText('Exact returned transcript bytes loaded, including original line endings.',{exact:true}).waitFor();
    await operator.getByLabel('I explicitly authorize retaining this PRIVATE attempt, including failures. I understand this is operator-declared evidence.',{exact:true}).check();
    await operator.getByRole('button',{name:'Prepare PRIVATE operator return',exact:true}).click();
    const returned=await download(page,operator.getByRole('button',{name:'Download PRIVATE operator return bundle',exact:true}));
    assert.equal(returned.output,output);
    assert.equal(returned.receipt.output_sha256,createHash('sha256').update(output).digest('hex'));
    assert.equal(returned.client_invocation_verified,false);
    await role(root,'coordinator',true);
    coordinator=root.getByRole('group',{name:'Private manual client exercise coordinator',exact:true});
    await coordinator.getByLabel('Replace the current workspace with the exact selected private exercise checkpoint.',{exact:true}).check();
    await load(coordinator,fixture.checkpoint,fixture.checkpoint.checkpoint_sha256,'Restore original PRIVATE exercise checkpoint');
    await coordinator.getByText('Exact private exercise restored; no permission or approval restored.',{exact:true}).waitFor();
    const collection=coordinator.getByRole('group',{name:'Collect exact returned operator attempts',exact:true});
    await collection.locator('input[type=file]').setInputFiles({name:'operator-return.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(returned))});
    await collection.getByLabel('Independently retained return bundle pin',{exact:true}).fill(returned.return_bundle_sha256);
    await collection.getByRole('button',{name:'Add exact operator return',exact:true}).click();
    await collection.getByText('Exact original return retained.',{exact:true}).waitFor();
    await collection.getByRole('button',{name:'Reconcile complete planned exercise',exact:true}).click();
    await coordinator.getByRole('heading',{name:'Complete declared manual exercise population',exact:true}).waitFor();
    await collection.getByLabel('I explicitly authorize retaining the complete PRIVATE case and transcript collection.',{exact:true}).check();
    const saved=await download(page,collection.getByRole('button',{name:'Download PRIVATE return collection',exact:true}));
    assert.equal(saved.report.planned_case_count,2);assert.equal(saved.report.status_counts.not_returned,1);
    assert.equal(saved.report.task_success_verified,false);
    await coordinator.getByLabel('I will inspect raw case/output text for identity leakage and provide it only to an authorized independent reviewer.',{exact:true}).check();
    await coordinator.getByRole('button',{name:'Prepare independent reviewer kit',exact:true}).click();
    const kit=await download(page,coordinator.getByRole('button',{name:'Download reviewer kit with selected original case/output text',exact:true}));
    await coordinator.getByLabel('Keep private mapping separate from the independent reviewer.',{exact:true}).check();
    const key=await download(page,coordinator.getByRole('button',{name:'Download PRIVATE reviewer mapping',exact:true}));
    assert.equal(kit.artifacts[0].output,output);assert.equal(kit.private_mapping_included,false);
    assert(!JSON.stringify(kit).includes('operator_a'));assert(!JSON.stringify(kit).includes('attempt_one'));
    await role(root,'reviewer',true);
    const reviewer=root.getByRole('group',{name:'Independent manual output reviewer',exact:true});
    await load(reviewer,kit,kit.kit_sha256,'Original independent reviewer kit');
    await reviewer.getByLabel('Opaque independent reviewer ID',{exact:true}).fill('reviewer_b');
    await reviewer.getByLabel('Original frozen independent rubric file',{exact:true}).setInputFiles({
      name:'rubric.txt',mimeType:'text/plain',buffer:Buffer.from(fixture.rubric)
    });
    await reviewer.getByRole('button',{name:'Validate original independent rubric',exact:true}).click();
    await reviewer.getByText('Exact frozen rubric bytes matched all review items.',{exact:true}).waitFor();
    await reviewer.getByLabel('Independent declared disposition',{exact:true}).selectOption('pass');
    const reviewEvidence='Synthetic independent review.\r\n';
    await reviewer.getByLabel('Optional original review evidence file',{exact:true}).setInputFiles({
      name:'review.txt',mimeType:'text/plain',buffer:Buffer.from(reviewEvidence)
    });
    await reviewer.getByRole('button',{name:'Load independent review evidence file',exact:true}).click();
    await reviewer.getByText('Exact review evidence bytes loaded, including original line endings.',{exact:true}).waitFor();
    await reviewer.getByLabel('I independently reviewed the exact task, case input, returned draft and frozen rubric.',{exact:true}).check();
    await reviewer.getByRole('button',{name:'Retain independent grade for this item',exact:true}).click();
    await reviewer.getByText('Independent declared pass grade retained. Retain its original review evidence separately.',{exact:true}).waitFor();
    await reviewer.getByLabel('I explicitly authorize retaining this independent grade return, including all unresolved items.',{exact:true}).check();
    await reviewer.getByRole('button',{name:'Prepare independent grade return',exact:true}).click();
    const grade=await download(page,reviewer.getByRole('button',{name:'Download independent grade return',exact:true}));
    assert.equal(grade.grades[0].disposition,'pass');
    assert.equal(grade.grades[0].review_evidence_sha256,createHash('sha256').update(reviewEvidence).digest('hex'));
    await role(root,'coordinator',true);
    coordinator=root.getByRole('group',{name:'Private manual client exercise coordinator',exact:true});
    await coordinator.getByLabel('Replace the current workspace with the exact selected private return collection.',{exact:true}).check();
    await load(coordinator,saved,saved.collection_sha256,'Restore original PRIVATE complete return collection');
    await coordinator.getByRole('heading',{name:'Complete declared manual exercise population',exact:true}).waitFor();
    await load(coordinator,kit,kit.kit_sha256,'Original reviewer kit');
    await load(coordinator,key,key.key_sha256,'Original PRIVATE reviewer mapping');
    await load(coordinator,grade,grade.grade_sha256,'Original independent grade return');
    await coordinator.getByLabel('I explicitly reconcile these exact independent grades without changing the existing exercise.',{exact:true}).check();
    await coordinator.getByRole('button',{name:'Reconcile exact independent grades',exact:true}).click();
    await coordinator.getByText('Original independent grades reconciled. No actual task success, invocation, or deployment is certified.',{exact:true}).waitFor();
    await coordinator.getByLabel('I authorize retention of the PRIVATE reconciled summary.',{exact:true}).check();
    const summary=await download(page,coordinator.getByRole('button',{name:'Download PRIVATE reconciled grade summary',exact:true}));
    assert.equal(summary.planned_case_count,2);
    assert.equal(summary.grade_counts.pass,1);assert.equal(summary.task_success_verified,false);
    assert.equal(summary.deployment_authorized,false);
    assert.equal(spy.length,0);
    await role(root,'operator',true);
    assert.equal(await coordinator.count(),0);
    await root.locator(':scope > summary').click();
  }finally{page.off('request',onRequest);}
}
module.exports={exerciseManualClient};
