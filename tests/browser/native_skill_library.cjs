/* Actual production native skill library and recipient handoff UI regression. */
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {createHash}=require('node:crypto');
async function open(detail){
  if(!await detail.evaluate(n=>n.open))await detail.locator(':scope > summary').click();
}
async function download(page,control,json=true){
  const [event]=await Promise.all([page.waitForEvent('download'),control.click()]);
  const raw=await fs.readFile(await event.path());
  return json?JSON.parse(raw.toString('utf8')):raw;
}
async function loadPinned(panel,value,pin,group){
  const box=panel.getByRole('group',{name:group,exact:true});
  await box.getByLabel('Local JSON file',{exact:true}).setInputFiles({
    name:'synthetic-local-artifact.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))
  });
  await box.getByLabel('Retained document pin',{exact:true}).fill(pin);
  await box.getByRole('button',{name:'Validate and load',exact:true}).click();
}
async function exerciseNativeSkillLibrary(page){
  const root=page.locator('#owgNativeSkillLibrary'),receiver=page.locator('#owgNativeSkillBundleIntake');
  await root.waitFor({state:'attached'});await receiver.waitFor({state:'attached'});await open(root);
  const fixture=await page.evaluate(async()=>{
    const s=await import('/implementation_delivery_study.js'),z=await import('/implementation_delivery_skill_zip.js');
    const p=n=>String(n).repeat(64),enc=new TextEncoder();
    async function packageFor(name,body,draft){
      const manual='# '+name+' — shadow evaluation only\n\n'+body,skill='---\nname: '+name+'\ndescription: "Reviewed shadow"\ndisable-model-invocation: true\n---\n\n'+manual;
      const rendered={'CHATGPT_INSTRUCTIONS.md':manual,['claude/'+name+'/SKILL.md']:skill},files={},members={};
      for(const [path,text] of Object.entries(rendered)){
        const raw=enc.encode(text);members[path]=raw;files[path]={sha256:await z.hashBytes(raw),bytes:raw.length};
      }
      const manifest=await s.seal(z.PACKAGE,{name,packet_sha256:p(1),proposal_sha256:p(2),structural_review_sha256:p(3),draft_sha256:draft,
        review_note_sha256:p(5),selected_option_index:0,selected_environment:'local_model',files,mode:'shadow_only',
        semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false},'package_sha256');
      members['manifest.json']=enc.encode(s.canonical(manifest));const bytes=z.canonicalZip(members);
      return {raw:[...bytes],archivePin:await z.hashBytes(bytes),packagePin:manifest.package_sha256,manifest};
    }
    return {a:await packageFor('invoice-review','Draft only. Ä 😀\n',p(4)),
      b:await packageFor('invoice-review','Draft only. Ä 😀\nEscalate missing approval.\n',p(6)),
      other:await packageFor('unrelated-skill','PRIVATE unrelated project instructions.\n',p(7)),p8:p(8),p9:p(9)};
  });
  assert.equal(fixture.a.archivePin,'f4a929e576156b13da309ef2ea1ae4995d3fb026525eba2a744272266d3577a7');
  const requests=[],spy=req=>{if(req.method()!=='GET'&&req.url().includes('implementation_delivery_skill'))requests.push(req.url());};
  page.on('request',spy);
  try{
    const importBox=root.getByRole('group',{name:'Import exact original reviewed OWG archive',exact:true});
    async function add(f,version){
      await importBox.getByLabel('Original OWG native skill ZIP',{exact:true}).setInputFiles({
        name:'original.zip',mimeType:'application/zip',buffer:Buffer.from(f.raw)
      });
      await importBox.getByLabel('Retained original archive-file SHA-256',{exact:true}).fill(f.archivePin);
      await importBox.getByLabel('Retained reviewed package SHA-256',{exact:true}).fill(f.packagePin);
      await importBox.getByRole('button',{name:'Verify exact original ZIP',exact:true}).click();
      await importBox.getByRole('button',{name:'Retain verified package in library',exact:true}).waitFor();
      await importBox.getByLabel('Declared version label',{exact:true}).fill(version);
      await importBox.getByLabel('Opaque owner ID',{exact:true}).fill('owner_a');
      await importBox.getByLabel('Private local review note',{exact:true}).fill('PRIVATE local note');
      await importBox.getByLabel('I reviewed the exact package and authorize retaining these PRIVATE instruction bytes in this local library.',{exact:true}).check();
      await importBox.getByRole('button',{name:'Retain verified package in library',exact:true}).click();
      await root.getByText(/^Exact reviewed archive retained\. Library pin:/).waitFor();
      await importBox.getByRole('button',{name:'Retain verified package in library',exact:true}).waitFor({state:'detached'});
    }
    await add(fixture.a,'v1');await add(fixture.b,'v2');await add(fixture.other,'v1');
    const compare=root.getByRole('group',{name:'Compare exact retained versions',exact:true});
    await compare.getByLabel('Previous retained version',{exact:true}).selectOption(fixture.a.packagePin);
    await compare.getByLabel('Following retained version',{exact:true}).selectOption(fixture.b.packagePin);
    await compare.getByRole('button',{name:'Compare selected reviewed versions',exact:true}).click();
    await compare.getByText('Exact textual comparison complete. Semantic effect and safety remain unverified.',{exact:true}).waitFor();
    const compared=await download(page,compare.getByRole('button',{name:'Download exact version comparison',exact:true}));
    assert.equal(compared.manual.added_lines,1);assert.equal(compared.policy_preservation_verified,false);
    const edge=root.getByRole('group',{name:'Declare reviewed version relationships',exact:true});
    await edge.getByLabel('Declared previous version',{exact:true}).selectOption(fixture.a.packagePin);
    await edge.getByLabel('Declared following version',{exact:true}).selectOption(fixture.b.packagePin);
    await edge.getByLabel('Opaque reviewer ID',{exact:true}).fill('reviewer_a');
    await edge.getByLabel('Retained independent version-review record SHA-256',{exact:true}).fill(fixture.p9);
    await edge.getByLabel('I explicitly declare this version relationship; it does not authorize an update.',{exact:true}).check();
    await edge.getByRole('button',{name:'Retain declared version relationship',exact:true}).click();
    await root.getByText(/^Declared version relationship retained\. Library pin:/).waitFor();
    const project=root.getByRole('group',{name:'Declared isolated project selections',exact:true});
    await project.getByLabel('Opaque project ID',{exact:true}).fill('project_a');
    await project.getByLabel('Opaque project owner ID',{exact:true}).fill('owner_a');
    await project.getByLabel('Private project scope note',{exact:true}).fill('PRIVATE project note');
    await project.getByLabel('I explicitly retain this declared isolated shadow project; actual setup is unverified.',{exact:true}).check();
    await project.getByRole('button',{name:'Save declared isolated project',exact:true}).click();
    await root.getByText(/^Declared isolated project saved\. Library pin:/).waitFor();
    await project.getByLabel('Selected declared isolated project',{exact:true}).selectOption('project_a');
    await project.getByLabel('Select exact reviewed package',{exact:true}).selectOption(fixture.a.packagePin);
    await project.getByLabel('Opaque assigning reviewer ID',{exact:true}).fill('reviewer_a');
    await project.getByLabel('Retained assignment-review SHA-256',{exact:true}).fill(fixture.p8);
    await project.getByLabel('I explicitly select or replace the exact reviewed version for this isolated project only.',{exact:true}).check();
    await project.getByRole('button',{name:'Save exact declared project selection',exact:true}).click();
    await root.getByText(/^Exact project version selection saved\. Library pin:/).waitFor();
    await project.getByLabel('Selected declared isolated project',{exact:true}).selectOption('project_a');
    await project.getByLabel('I explicitly authorize retaining the selected project’s PRIVATE reviewed instruction files in a purpose-limited bundle.',{exact:true}).check();
    await project.getByRole('button',{name:'Prepare selected PRIVATE project skill bundle',exact:true}).click();
    const bundle=await download(page,project.getByRole('button',{name:'Download selected PRIVATE project skill bundle',exact:true}));
    assert.equal(bundle.materials.length,1);assert.equal(bundle.materials[0].package_sha256,fixture.a.packagePin);
    assert(!JSON.stringify(bundle).includes('PRIVATE unrelated project instructions'));
    assert(!JSON.stringify(bundle).includes('PRIVATE project note'));assert(!JSON.stringify(bundle).includes('PRIVATE local note'));
    await root.getByLabel('I explicitly authorize retaining the complete PRIVATE reviewed skill library.',{exact:true}).check();
    const checkpoint=await download(page,root.getByRole('button',{name:'Download PRIVATE skill library checkpoint',exact:true}));
    assert.equal(checkpoint.packages.length,3);assert.equal(checkpoint.version_edges.length,1);
    await root.getByLabel('I retained needed artifacts and explicitly clear this private workspace.',{exact:true}).check();
    await root.getByRole('button',{name:'Clear private skill library',exact:true}).click();
    await root.getByText(/^Private skill workspace cleared\. Library pin:/).waitFor();
    await root.getByLabel('Replace the current workspace with this exact private library checkpoint.',{exact:true}).check();
    await loadPinned(root,checkpoint,checkpoint.library_sha256,'Restore exact PRIVATE native skill library checkpoint');
    await root.getByText(/^Exact private library restored; no authorization restored\. Library pin:/).waitFor();
    await open(receiver);
    await receiver.getByLabel('Original PRIVATE selected project skill bundle',{exact:true}).setInputFiles({
      name:'project-bundle.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(bundle))
    });
    await receiver.getByLabel('Retained selected project bundle SHA-256',{exact:true}).fill(bundle.bundle_sha256);
    await receiver.getByLabel('Retained exact selected project handoff SHA-256',{exact:true}).fill(bundle.handoff_sha256);
    await receiver.getByRole('button',{name:'Verify selected project bundle',exact:true}).click();
    await receiver.getByRole('heading',{name:'Exact selected project bundle',exact:true}).waitFor();
    await receiver.getByLabel('I explicitly authorize retaining this selected PRIVATE package artifact only.',{exact:true}).check();
    const raw=await download(page,receiver.getByRole('button',{name:'Download selected exact original ZIP',exact:true}),false);
    assert.equal(createHash('sha256').update(raw).digest('hex'),fixture.a.archivePin);assert(raw.equals(Buffer.from(fixture.a.raw)));
    const receipt=await download(page,receiver.getByRole('button',{name:'Download exact selected bundle intake receipt',exact:true}));
    const audit=await page.evaluate(async({receipt,bundle})=>{
      const s=await import('/implementation_delivery_study.js'),b=await import('/implementation_delivery_skill_bundle.js');
      const selected=bundle.materials[0],member=selected.material.manifest.files['claude/invoice-review/SKILL.md'];
      const row={skill_name:'invoice-review',package_sha256:selected.package_sha256,desired_skill_sha256:member.sha256,desired_skill_bytes:member.bytes,
        state:'exact_desired_skill_bytes_present',current_skill_sha256:member.sha256,current_skill_bytes:member.bytes};
      return s.seal(b.AUDIT,{bundle_sha256:bundle.bundle_sha256,handoff_sha256:bundle.handoff_sha256,intake_sha256:receipt.intake_sha256,
        project_id:receipt.project_id,client:receipt.client,project_binding_sha256:'a'.repeat(64),selected_package_count:1,rows:[row],
        state_counts:{exact_desired_skill_bytes_present:1,missing_skill:0,different_skill_bytes:0,unexpected_skill_directory_contents:0,unsafe_or_unreadable_skill_path:0,client_not_supported:0},
        project_files_read_only:true,unrelated_skill_inventory_inspected:false,actual_installed_version_verified:false,project_identity_verified:false,
        client_discovery_verified:false,skill_invocation_verified:false,installation_performed:false,execution_authorized:false,deployment_verified:false,
        client_permissions_verified:false,external_sharing_authorized:false,source_authenticity_verified:false},'audit_sha256');
    },{receipt,bundle});
    await loadPinned(receiver,audit,audit.audit_sha256,'Original operator-declared project file audit');
    await receiver.getByLabel('I explicitly reconcile the exact operator-declared project audit.',{exact:true}).check();
    await receiver.getByRole('button',{name:'Reconcile exact returned project audit',exact:true}).click();
    const review=await download(page,receiver.getByRole('button',{name:'Download declared project audit review',exact:true}));
    assert.equal(review.exact_declared_current_match_count,1);assert.equal(review.original_installed_files_independently_rechecked,false);
    assert.equal(review.deployment_verified,false);assert.equal(requests.length,0);
    // Inspect a real production batch preview/receipt workspace using
    // synthetic returned operator artifacts, not live project writes.
    const batch=receiver.locator('#owgNativeBatchInstallReview');await open(batch);
    const returned=await page.evaluate(async({receipt,bundle,audit})=>{
      const s=await import('/implementation_delivery_study.js'),c=await import('/implementation_delivery_skill_batch.js');
      const flags={project_isolation_verified:false,client_stopped_verified:false,client_permissions_verified:false,client_discovery_verified:false,
        skill_invocation_verified:false,actual_installed_version_verified:false,business_outcome_verified:false,deployment_verified:false,
        execution_authorized:false,external_sharing_authorized:false};
      const rawAudit=Object.fromEntries(Object.entries(audit).filter(([k])=>k!=='audit_sha256'&&k!=='format'));
      const original=audit.rows[0],pre=await s.seal(audit.format,{...rawAudit,
        rows:[{...original,state:'missing_skill',current_skill_sha256:null,current_skill_bytes:null}],
        state_counts:{...audit.state_counts,exact_desired_skill_bytes_present:0,missing_skill:1}},'audit_sha256');
      const p=bundle.handoff.packages[0],op='1'.repeat(32);
      const plan=await s.seal(c.PLAN,{bundle_sha256:bundle.bundle_sha256,handoff_sha256:bundle.handoff_sha256,intake_sha256:receipt.intake_sha256,
        project_id:receipt.project_id,client:receipt.client,operation_id:op,project_binding_sha256:audit.project_binding_sha256,preflight_audit:pre,
        candidate_package_sha256s:[p.package_sha256],selection_mode:'all_missing',selected_package_sha256s:[p.package_sha256],
        operations:[{skill_name:p.skill_name,package_sha256:p.package_sha256,archive_file_sha256:p.archive_file_sha256,inspection_sha256:p.inspection_sha256,
          skill_relative_path:'.claude/skills/'+p.skill_name+'/SKILL.md',desired_skill_sha256:original.desired_skill_sha256,desired_skill_bytes:original.desired_skill_bytes,
          action:'install_missing_only'}],other_selected_package_count:0,project_change_performed:false,...flags},'plan_sha256');
      const journal=await s.seal(c.INSPECTION,{plan_sha256:plan.plan_sha256,bundle_sha256:bundle.bundle_sha256,handoff_sha256:bundle.handoff_sha256,
        intake_sha256:receipt.intake_sha256,project_id:receipt.project_id,operation_id:op,project_binding_sha256:audit.project_binding_sha256,
        current_audit_sha256:audit.audit_sha256,planned_install_count:1,journal_plan_status:'exact',staged_inventory_status:'exact',
        batch_receipt_status:'missing',batch_receipt_sha256:null,
        rows:[{skill_name:p.skill_name,package_sha256:p.package_sha256,stage_status:'exact',individual_receipt_status:'missing',individual_receipt_sha256:null,
          current_file_state:original.state,current_skill_sha256:original.current_skill_sha256,desired_skill_sha256:original.desired_skill_sha256}],
        exact_retained_stage_count:1,exact_retained_individual_receipt_count:0,current_exact_desired_file_count:1,
        automatic_recovery_performed:false,project_change_performed:false,...flags},'inspection_sha256');
      return {plan,journal};
    },{receipt,bundle,audit});
    await loadPinned(batch,returned.plan,returned.plan.plan_sha256,'Original operator-declared missing-only installation preview');
    await batch.getByRole('heading',{name:'Exact declared missing-only installation preview',exact:true}).waitFor();
    await loadPinned(batch,returned.journal,returned.journal.inspection_sha256,'Original operator-declared batch journal inspection');
    await batch.getByLabel('Also independently match the original returned current audit artifact.',{exact:true}).check();
    await loadPinned(batch,audit,audit.audit_sha256,'Optional original current project file audit');
    await batch.getByLabel('I explicitly reconcile the exact operator-returned batch artifacts without approving execution.',{exact:true}).check();
    await batch.getByRole('button',{name:'Reconcile exact returned batch journal',exact:true}).click();
    const batchReport=await download(page,batch.getByRole('button',{name:'Download declared batch installation review',exact:true}));
    assert.equal(batchReport.current_declared_exact_file_count,1);
    assert.equal(batchReport.exact_declared_individual_receipt_count,0);
    assert.equal(batchReport.original_current_audit_artifact_matched,true);
    assert.equal(batchReport.original_completion_artifact_set_verified,false);
    assert.equal(batchReport.deployment_verified,false);assert.equal(requests.length,0);
    // Real production coordinator UI with synthetic independently returned
    // audit capture; no external model or local project write in the browser.
    const fleet=root.locator('#owgNativeSkillFleet');await open(fleet);
    const scopeBox=fleet.getByRole('group',{name:'Freeze a new declared fleet scope',exact:true});
    await scopeBox.getByLabel('Opaque fleet program ID',{exact:true}).fill('program_a');
    await scopeBox.getByLabel('Declared scope opening (UTC)',{exact:true}).fill('2026-01-01T10:00');
    await scopeBox.getByLabel('Declared maximum audit age (minutes)',{exact:true}).fill('60');
    await scopeBox.getByLabel('Retained scope-review SHA-256',{exact:true}).fill(fixture.p8);
    await scopeBox.getByRole('button',{name:'Select all declared projects',exact:true}).click();
    await scopeBox.getByLabel('I explicitly freeze this selected population, replacing the current fleet workspace if present. I retained any needed checkpoint.',{exact:true}).check();
    await scopeBox.getByRole('button',{name:'Freeze selected project scope',exact:true}).click();
    await fleet.getByText(/^Exact frozen scope retained\. Scope SHA-256:/).waitFor();
    const requestBox=fleet.getByRole('group',{name:'Send one exact selected project audit request',exact:true});
    await requestBox.getByLabel('I explicitly prepare the selected read-only audit request.',{exact:true}).check();
    await requestBox.getByRole('button',{name:'Prepare one selected project audit request',exact:true}).click();
    const request=await download(page,requestBox.getByRole('button',{name:'Download selected audit request',exact:true}));
    assert.equal(request.bundle_sha256,bundle.bundle_sha256);assert.equal(request.selected_package_count,1);
    assert(!JSON.stringify(request).includes('PRIVATE'));assert.equal(request.other_projects_included,false);
    const reviewBox=fleet.getByRole('group',{name:'Review complete frozen fleet population',exact:true});
    async function computeFleet(time){
      await reviewBox.getByLabel('Declared review time (UTC)',{exact:true}).fill(time);
      await reviewBox.getByLabel('I explicitly calculate this declared-time review of the complete frozen denominator.',{exact:true}).check();
      await reviewBox.getByRole('button',{name:'Calculate fleet review',exact:true}).click();
      return download(page,reviewBox.getByRole('button',{name:'Download minimized fleet review',exact:true}));
    }
    const emptyReport=await computeFleet('2026-01-01T10:30');
    assert.equal(emptyReport.assignment_count,1);assert.equal(emptyReport.review_state_counts.no_return,1);
    await reviewBox.getByLabel('I explicitly retain the complete sensitive fleet scope, audit ledger and review checkpoint.',{exact:true}).check();
    const oldCheckpoint=await download(page,reviewBox.getByRole('button',{name:'Download exact fleet review checkpoint',exact:true}));
    const capture=await page.evaluate(async({request,audit})=>{
      const s=await import('/implementation_delivery_study.js'),f=await import('/implementation_delivery_skill_fleet.js');
      return s.seal(f.CAPTURE,{scope_sha256:request.scope_sha256,request_sha256:request.request_sha256,project_id:request.project_id,
        operator_id:'operator_a',run_id:'1'.repeat(32),declared_capture_minute:Date.parse('2026-01-01T10:05Z')/60000,
        audit,audit_sha256:audit.audit_sha256,fresh_local_read_declared:true,local_clock_independently_verified:false,includes_private_instruction_text:false,
        project_identity_verified:false,operator_identity_verified:false,actual_installed_version_verified:false,client_discovery_verified:false,
        skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,business_outcome_verified:false,
        source_authenticity_verified:false,execution_authorized:false,external_sharing_authorized:false},'capture_sha256');
    },{request,audit});
    const returns=fleet.getByRole('group',{name:'Retain a returned original project audit capture',exact:true});
    await loadPinned(returns,capture,capture.capture_sha256,'Original selected fleet audit capture');
    await returns.getByLabel('Declared coordinator receipt (UTC)',{exact:true}).fill('2026-01-01T10:10');
    await returns.getByLabel('I explicitly retain this operator-declared capture and supersede the indicated prior return, if any.',{exact:true}).check();
    await returns.getByRole('button',{name:'Retain exact returned capture',exact:true}).click();
    await fleet.getByText(/^Exact returned capture retained for project_a/).waitFor();
    const current=await computeFleet('2026-01-01T10:30');
    assert.equal(current.declared_current_exact_file_count,1);assert.equal(current.deployment_verified,false);
    await loadPinned(fleet,oldCheckpoint,oldCheckpoint.checkpoint_sha256,'Import earlier exact declared fleet checkpoint for comparison');
    await reviewBox.getByRole('button',{name:'Compare earlier exact declared checkpoint with current review',exact:true}).click();
    const changed=await download(page,reviewBox.getByRole('button',{name:'Download fleet change review',exact:true}));
    assert.equal(changed.change_counts.declared_review_state_changed,1);assert.equal(changed.causal_improvement_verified,false);
    const stale=await computeFleet('2026-01-01T12:00');
    assert.equal(stale.review_state_counts.declared_receipt_stale,1);assert.equal(stale.declared_current_exact_file_count,0);
    // A newer operator-declared audit reports the selected file missing.
    // The coordinator may prepare a private preview order, not install it.
    const missingCapture=await page.evaluate(async({capture,audit})=>{
      const s=await import('/implementation_delivery_study.js');
      const body=Object.fromEntries(Object.entries(audit).filter(([k])=>k!=='format'&&k!=='audit_sha256'));
      const a=await s.seal(audit.format,{...body,rows:[{...audit.rows[0],state:'missing_skill',
        current_skill_sha256:null,current_skill_bytes:null}],state_counts:{...audit.state_counts,
        exact_desired_skill_bytes_present:0,missing_skill:1}},'audit_sha256');
      const base=Object.fromEntries(Object.entries(capture).filter(([k])=>k!=='format'&&k!=='capture_sha256'));
      return s.seal(capture.format,{...base,run_id:'2'.repeat(32),declared_capture_minute:Date.parse('2026-01-01T12:05Z')/60000,
        audit:a,audit_sha256:a.audit_sha256},'capture_sha256');
    },{capture,audit});
    await loadPinned(returns,missingCapture,missingCapture.capture_sha256,'Original selected fleet audit capture');
    await returns.getByLabel('Declared coordinator receipt (UTC)',{exact:true}).fill('2026-01-01T12:10');
    await returns.getByLabel('I explicitly retain this operator-declared capture and supersede the indicated prior return, if any.',{exact:true}).check();
    await returns.getByRole('button',{name:'Retain exact returned capture',exact:true}).click();
    await fleet.getByText(/2 retained audit captures\./).waitFor();
    const missingReview=await computeFleet('2026-01-01T12:15');
    assert.equal(missingReview.review_state_counts.missing_skill,1);
    const remediation=fleet.locator('#owgNativeSkillFleetRemediation');await open(remediation);
    await remediation.getByLabel('I explicitly inspect the exact current fleet review for candidate next actions.',{exact:true}).check();
    await remediation.getByRole('button',{name:'Prepare exact fleet remediation candidates',exact:true}).click();
    const candidate=remediation.getByRole('group',{name:'project_a / invoice-review / v1',exact:true});
    await candidate.getByLabel('Explicit next action',{exact:true}).selectOption('preview_missing_install');
    await candidate.getByLabel('Retained independent decision review SHA-256',{exact:true}).fill(fixture.p8);
    await remediation.getByLabel('Opaque overall plan reviewer ID',{exact:true}).fill('reviewer_a');
    await remediation.getByLabel('Retained independent overall plan review SHA-256',{exact:true}).fill(fixture.p9);
    await remediation.getByLabel('I explicitly retain these reviewed next actions; previews and decisions do not authorize deployment or execution.',{exact:true}).check();
    await remediation.getByRole('button',{name:'Retain reviewed fleet remediation plan',exact:true}).click();
    const plan=await download(page,remediation.getByRole('button',{name:'Download minimized fleet remediation plan',exact:true}));
    assert.equal(plan.preview_operation_count,1);assert.equal(plan.execution_authorized,false);
    const orderBox=remediation.getByRole('group',{name:'Prepare one purpose-limited PRIVATE project preview order',exact:true});
    await orderBox.getByLabel('I explicitly retain this selected project’s PRIVATE desired and reviewed predecessor instruction material for preview only.',{exact:true}).check();
    await orderBox.getByRole('button',{name:'Prepare selected PRIVATE remediation order',exact:true}).click();
    const order=await download(page,orderBox.getByRole('button',{name:'Download selected PRIVATE remediation order',exact:true}));
    assert.equal(order.operations.length,1);assert.equal(order.operations[0].action,'preview_missing_install');
    assert.equal(order.previous_packages.length,0);assert.equal(order.plan_sha256,plan.plan_sha256);
    assert.equal(order.expected_audit_sha256,missingCapture.audit_sha256);assert.equal(order.preparation_only,true);
    assert.equal(order.project_change_performed,false);
    const batchPreview=await page.evaluate(async(order)=>{
      const s=await import('/implementation_delivery_study.js'),b=await import('/implementation_delivery_skill_batch.js');
      const o=order.operations[0],p=order.original_project_bundle.handoff.packages[0],a=order.expected_project_audit;
      const flags=Object.fromEntries('project_isolation_verified client_stopped_verified client_permissions_verified client_discovery_verified skill_invocation_verified actual_installed_version_verified business_outcome_verified deployment_verified execution_authorized external_sharing_authorized'.split(' ').map(k=>[k,false]));
      return s.seal(b.PLAN,{bundle_sha256:order.bundle_sha256,handoff_sha256:order.handoff_sha256,intake_sha256:order.intake_sha256,
        project_id:order.project_id,client:order.client,operation_id:'1'.repeat(32),project_binding_sha256:a.project_binding_sha256,
        preflight_audit:a,candidate_package_sha256s:[p.package_sha256],selection_mode:'explicit',selected_package_sha256s:[p.package_sha256],
        operations:[{skill_name:p.skill_name,package_sha256:p.package_sha256,archive_file_sha256:p.archive_file_sha256,inspection_sha256:p.inspection_sha256,
          skill_relative_path:'.claude/skills/'+p.skill_name+'/SKILL.md',desired_skill_sha256:o.desired_skill_sha256,desired_skill_bytes:o.desired_skill_bytes,
          action:'install_missing_only'}],other_selected_package_count:0,project_change_performed:false,...flags},'plan_sha256');
    },order);
    const prepared=await page.evaluate(async({order,batchPreview})=>{
      const s=await import('/implementation_delivery_study.js'),r=await import('/implementation_delivery_skill_remediation.js');
      const o=order.operations[0],p=order.original_project_bundle.handoff.packages[0],pin=batchPreview.plan_sha256;
      const e=await s.seal('openworkgraph.native-skill-archive-extraction.v1',{inspection_sha256:p.inspection_sha256,
        archive_file_sha256:p.archive_file_sha256,package_sha256:p.package_sha256,name:p.skill_name,exact_extracted_members_verified:true,
        installation_performed:false,source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,
        execution_authorized:false},'extraction_sha256');
      return s.seal(r.PREPARATION,{order_sha256:order.order_sha256,plan_sha256:order.plan_sha256,bundle_sha256:order.bundle_sha256,
        expected_audit_sha256:order.expected_audit_sha256,project_id:order.project_id,selected_operation_count:1,
        original_bundle_filename:'original-project-bundle.json',stages:[{skill_name:p.skill_name,package_sha256:p.package_sha256,
          archive_file_sha256:p.archive_file_sha256,inspection_sha256:p.inspection_sha256,extraction_sha256:e.extraction_sha256,
          exact_staged_package_verified:true}],missing_batch_plan_sha256:pin,upgrade_preview_count:0,
        operations:[{skill_name:o.skill_name,action:o.action,desired_package_sha256:o.desired_package_sha256,previous_package_sha256:null,
          following_package_directory:'packages/'+o.desired_package_sha256+'/package',previous_package_directory:null,
          preview_filename:'missing-batch-plan.json',preview_sha256:pin,operation_id:'1'.repeat(32)}],
        exact_current_selected_file_preflight_checked:true,exact_private_stages_checked:true,coordinator_full_private_plan_reconstructed:false,
        existing_preview_functions_used:true,project_change_performed:false,project_identity_verified:false,actual_installed_version_verified:false,
        previous_package_identity_verified:false,client_permissions_verified:false,client_discovery_verified:false,skill_invocation_verified:false,
        business_outcome_verified:false,deployment_verified:false,execution_authorized:false,external_sharing_authorized:false},'preparation_sha256');
    },{order,batchPreview});
    await loadPinned(orderBox,prepared,prepared.preparation_sha256,'Original operator-declared remediation preparation receipt');
    await orderBox.getByRole('heading',{name:'Exact declared prepared preview inventory',exact:true}).waitFor();
    await remediation.getByLabel('I explicitly retain the sensitive exact reviewed plan and its original frozen fleet checkpoint for later follow-up.',{exact:true}).check();
    const baseline=await download(page,remediation.getByRole('button',{name:'Download exact reviewed remediation follow-up baseline',exact:true}));
    assert.equal(baseline.plan_sha256,plan.plan_sha256);assert.equal(baseline.original_private_library_included,false);
    assert(!JSON.stringify(baseline).includes('PRIVATE unrelated project instructions'));
    // A genuinely new declared audit is appended after the reviewed
    // baseline. This is a synthetic returned file observation only.
    const laterCapture=await page.evaluate(async({capture,audit})=>{
      const s=await import('/implementation_delivery_study.js');
      const body=Object.fromEntries(Object.entries(capture).filter(([k])=>k!=='format'&&k!=='capture_sha256'));
      return s.seal(capture.format,{...body,run_id:'3'.repeat(32),
        declared_capture_minute:Date.parse('2026-01-01T12:20Z')/60000,audit,audit_sha256:audit.audit_sha256},'capture_sha256');
    },{capture,audit});
    await loadPinned(returns,laterCapture,laterCapture.capture_sha256,'Original selected fleet audit capture');
    await returns.getByLabel('Declared coordinator receipt (UTC)',{exact:true}).fill('2026-01-01T12:25');
    await returns.getByLabel('I explicitly retain this operator-declared capture and supersede the indicated prior return, if any.',{exact:true}).check();
    await returns.getByRole('button',{name:'Retain exact returned capture',exact:true}).click();
    await fleet.getByText(/3 retained audit captures\./).waitFor();
    const after=await computeFleet('2026-01-01T12:30');
    assert.equal(after.declared_current_exact_file_count,1);
    const followup=fleet.locator('#owgNativeSkillFollowup');await open(followup);
    await loadPinned(followup,baseline,baseline.baseline_sha256,'Original reviewed remediation follow-up baseline');
    await loadPinned(followup,prepared,prepared.preparation_sha256,'Original preparation receipt / project_a');
    await followup.getByLabel('I explicitly compare the same frozen reviewed assignment population against the current exact returned audit history.',{exact:true}).check();
    await followup.getByRole('button',{name:'Reconcile exact remediation follow-up',exact:true}).click();
    const report=await download(page,followup.getByRole('button',{name:'Download minimized remediation follow-up report',exact:true}));
    assert.equal(report.preview_with_new_exact_file_count,1);assert.equal(report.preview_with_returned_preparation_count,1);
    assert.equal(report.remediation_execution_verified,false);assert.equal(report.deployment_verified,false);
    const disposition=followup.getByRole('group',{name:'Independently reviewed administrative dispositions',exact:true});
    await disposition.getByLabel('Administrative disposition',{exact:true}).selectOption('close_review_task_only');
    await disposition.getByLabel('Independent decision review SHA-256',{exact:true}).fill(fixture.p8);
    await disposition.getByRole('button',{name:'Retain selected review task disposition',exact:true}).click();
    await disposition.getByLabel('Opaque reviewer ID',{exact:true}).fill('reviewer_a');
    await disposition.getByLabel('Independent overall review SHA-256',{exact:true}).fill(fixture.p9);
    await disposition.getByLabel('I explicitly retain these administrative review dispositions only, without certifying any action or outcome.',{exact:true}).check();
    await disposition.getByRole('button',{name:'Finalize administrative review dispositions',exact:true}).click();
    const closed=await download(page,disposition.getByRole('button',{name:'Download administrative review dispositions',exact:true}));
    assert.equal(closed.disposition_counts.close_review_task_only,1);
    assert.equal(closed.remediation_execution_verified,false);assert.equal(closed.business_outcome_verified,false);
    const mixedFleet=followup.locator('#owgNativeMixedFleetReview');await open(mixedFleet);
    await mixedFleet.getByLabel('I explicitly initialize a new empty mixed return history for this original baseline.',{exact:true}).check();
    await mixedFleet.getByRole('button',{name:'Initialize empty mixed return ledger',exact:true}).click();
    const emptyMixed=await download(page,mixedFleet.getByRole('button',{name:'Download sensitive mixed fleet return ledger',exact:true}));
    assert.equal(emptyMixed.retained_return_count,0);
    async function mixedReview(){
      await mixedFleet.getByLabel('I explicitly recompute the complete frozen mixed fleet population at the declared following review minute.',{exact:true}).check();
      await mixedFleet.getByRole('button',{name:'Recompute complete mixed fleet review',exact:true}).click();
      return download(page,mixedFleet.getByRole('button',{name:'Download minimized mixed fleet review',exact:true}));
    }
    const emptyMixedReview=await mixedReview();
    assert.equal(emptyMixedReview.assignment_count,1);assert.equal(emptyMixedReview.shadow_design_counts.requires_mixed_return,1);
    // Construct an original single-step journal return with exact nested
    // installation artifacts. These are synthetic browser fixtures, not a
    // claim that any real project was changed.
    const mixed=await page.evaluate(async({order,prepared,batchPreview,audit})=>{
      const s=await import('/implementation_delivery_study.js'),b=await import('/implementation_delivery_skill_batch.js'),
        m=await import('/implementation_delivery_skill_mixed_review.js');
      const batchFlags=Object.fromEntries('project_isolation_verified client_stopped_verified client_permissions_verified client_discovery_verified skill_invocation_verified actual_installed_version_verified business_outcome_verified deployment_verified execution_authorized external_sharing_authorized'.split(' ').map(k=>[k,false]));
      const flags={...batchFlags,project_identity_verified:false,previous_package_identity_verified:false,automatic_recovery_performed:false};
      const o=order.operations[0],p=order.original_project_bundle.handoff.packages[0],before=order.expected_project_audit;
      const step={ordinal:1,kind:'missing_batch',step_directory:'step-001',preview_filename:'missing-batch-plan.json',
        preview_sha256:batchPreview.plan_sha256,preview_operation_id:batchPreview.operation_id,
        operations:[{skill_name:o.skill_name,desired_package_sha256:o.desired_package_sha256,previous_package_sha256:null,
          desired_skill_sha256:o.desired_skill_sha256,desired_skill_bytes:o.desired_skill_bytes}],
        expected_before_audit_sha256:before.audit_sha256,expected_after_audit_sha256:audit.audit_sha256};
      const plan=await s.seal(m.PLAN,{order_sha256:order.order_sha256,coordinator_plan_sha256:order.plan_sha256,
        preparation_sha256:prepared.preparation_sha256,bundle_sha256:order.bundle_sha256,handoff_sha256:order.handoff_sha256,
        intake_sha256:order.intake_sha256,project_id:order.project_id,client:order.client,operation_id:'2'.repeat(32),
        project_binding_sha256:before.project_binding_sha256,initial_audit_sha256:before.audit_sha256,expected_final_audit_sha256:audit.audit_sha256,
        step_count:1,selected_operation_count:1,other_selected_package_count:0,steps:[step],missing_batch_first:true,
        complete_selected_population_recheck_required:true,project_change_performed:false,includes_private_instruction_text:false,...flags},'plan_sha256');
      const staged=await s.seal(b.STAGED,{plan_sha256:batchPreview.plan_sha256,bundle_sha256:order.bundle_sha256,
        operation_id:batchPreview.operation_id,rows:prepared.stages,staged_package_count:1,project_change_performed:false,...batchFlags},'staged_sha256');
      const manifest=order.original_project_bundle.materials.find(x=>x.package_sha256===p.package_sha256).material.manifest;
      const individual=await s.seal(b.INDIVIDUAL,{operation:'install',package_sha256:p.package_sha256,packet_sha256:manifest.packet_sha256,
        proposal_sha256:manifest.proposal_sha256,skill_relative_path:batchPreview.operations[0].skill_relative_path,skill_sha256:o.desired_skill_sha256,
        exact_installed_file_checked:true,skill_present_after_operation:true,project_isolation_verified:false,client_discovery_verified:false,
        skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,business_outcome_verified:false,execution_authorized:false},'receipt_sha256');
      const inner=await s.seal(b.COMPLETE,{plan_sha256:batchPreview.plan_sha256,staged_sha256:staged.staged_sha256,bundle_sha256:order.bundle_sha256,
        handoff_sha256:order.handoff_sha256,intake_sha256:order.intake_sha256,project_id:order.project_id,operation_id:batchPreview.operation_id,
        project_binding_sha256:before.project_binding_sha256,post_audit_sha256:audit.audit_sha256,installed_missing_skill_count:1,
        individual_receipts:[{package_sha256:individual.package_sha256,receipt_sha256:individual.receipt_sha256,skill_sha256:individual.skill_sha256,
          skill_relative_path:individual.skill_relative_path}],exact_selected_files_checked:true,other_selected_file_states_unchanged:true,
        existing_skill_overwrite_performed:false,existing_skill_removal_performed:false,project_change_performed:true,...batchFlags},'batch_receipt_sha256');
      const outer=await m.expectedStepReceipt(plan,step,inner.batch_receipt_sha256),receipt=await m.expectedMixedReceipt(plan,[outer]);
      const inspection=await s.seal(m.INSPECTION,{plan_sha256:plan.plan_sha256,order_sha256:order.order_sha256,preparation_sha256:prepared.preparation_sha256,
        bundle_sha256:order.bundle_sha256,project_id:order.project_id,operation_id:plan.operation_id,project_binding_sha256:before.project_binding_sha256,
        journal_plan_status:'exact',steps_directory_status:'present',planned_step_count:1,exact_retained_step_receipt_count:1,
        exact_retained_operation_receipt_count:1,steps:[{ordinal:1,kind:'missing_batch',preview_sha256:step.preview_sha256,
          before_audit_status:'exact',after_audit_status:'exact',operation_journal_status:'exact_retained_receipt',
          operation_receipt_sha256:inner.batch_receipt_sha256,step_receipt_status:'exact',step_receipt_sha256:outer.step_receipt_sha256}],
        final_audit_status:'exact',completion_receipt_status:'present_without_independent_pin',completion_receipt_sha256:receipt.receipt_sha256,
        current_audit:audit,current_audit_sha256:audit.audit_sha256,current_exact_selected_operation_file_count:1,
        selected_operation_count:1,current_complete_selected_state_matches_expected_final:true,project_change_performed:false,
        includes_private_instruction_text:false,...flags},'inspection_sha256');
      const value=await s.seal(m.BUNDLE,{order_sha256:order.order_sha256,coordinator_plan_sha256:order.plan_sha256,bundle_sha256:order.bundle_sha256,
        expected_audit_sha256:order.expected_audit_sha256,preparation_sha256:prepared.preparation_sha256,plan_sha256:plan.plan_sha256,
        inspection_sha256:inspection.inspection_sha256,project_id:order.project_id,preparation:prepared,plan,inspection,
        steps:[{ordinal:1,preview:batchPreview,before_audit:before,after_audit:audit,nested_artifacts:{kind:'missing_batch',staged,
          individual_receipts:[individual],post_audit:audit,receipt:inner},step_receipt:outer}],final_audit:audit,receipt,
        contains_private_instruction_text:false,original_private_journal_included:false,original_private_order_included:false,
        project_change_performed:false,...flags},'review_bundle_sha256');
      return {plan,receipt,value};
    },{order,prepared,batchPreview,audit});
    await loadPinned(mixedFleet,mixed.value,mixed.value.review_bundle_sha256,'Original minimized mixed journal review bundle');
    await mixedFleet.getByLabel('Independent mixed preview SHA-256',{exact:true}).fill(mixed.plan.plan_sha256);
    await mixedFleet.getByLabel('Independent original preparation SHA-256',{exact:true}).fill(prepared.preparation_sha256);
    await mixedFleet.getByLabel('Optional independently retained final receipt SHA-256',{exact:true}).fill(mixed.receipt.receipt_sha256);
    await mixedFleet.getByLabel('Declared coordinator received UTC',{exact:true}).fill('2026-01-01T12:26');
    await mixedFleet.getByLabel('I explicitly retain this original minimized project journal and supersede the latest return if present.',{exact:true}).check();
    await mixedFleet.getByRole('button',{name:'Retain exact mixed return',exact:true}).click();
    await mixedFleet.getByText(/^1 \/ 1 reviewed preview projects have a retained mixed return\./).waitFor();
    const currentMixed=await download(page,mixedFleet.getByRole('button',{name:'Download sensitive mixed fleet return ledger',exact:true}));
    assert.equal(currentMixed.retained_return_count,1);assert.equal(currentMixed.current_return_project_count,1);
    const fleetReview=await mixedReview();assert.equal(fleetReview.candidate_for_separate_shadow_design_count,1);
    assert.equal(fleetReview.actual_shadow_test_authorized,false);
    const portfolioScopeBox=mixedFleet.locator('#owgPortfolioScopeExport');await open(portfolioScopeBox);
    await portfolioScopeBox.getByLabel('I explicitly retain the complete original fleet assignment scope.',{exact:true}).check();
    await portfolioScopeBox.getByRole('button',{name:'Freeze complete fleet implementation portfolio scope',exact:true}).click();
    const portfolioScope=await download(page,portfolioScopeBox.getByRole('button',{name:'Download minimized fleet portfolio scope',exact:true}));
    assert.equal(portfolioScope.assignment_count,fleetReview.assignment_count);
    assert.equal(portfolioScope.eligible_assignment_count,1);
    assert.equal(portfolioScope.production_approval_granted,false);
    const shadow=mixedFleet.getByRole('group',{name:'Prepare one selected project shadow-design handoff',exact:true});
    await shadow.getByLabel('Select exact reviewed skill for separate shadow design',{exact:true}).check();
    await shadow.getByLabel('Independent case selection review SHA-256',{exact:true}).fill(fixture.p8);
    await shadow.getByLabel('Opaque handoff reviewer ID',{exact:true}).fill('reviewer_a');
    await shadow.getByLabel('Independent handoff review SHA-256',{exact:true}).fill(fixture.p9);
    await shadow.getByLabel('I explicitly retain a separate shadow DESIGN handoff only.',{exact:true}).check();
    const handoff=await download(page,shadow.getByRole('button',{name:'Download selected shadow-design handoff',exact:true}));
    assert.equal(handoff.selected_skill_count,1);assert.equal(handoff.actual_shadow_test_authorized,false);
    assert.equal(handoff.other_project_material_included,false);
    const rosterView=shadow.locator('#owgNativeShadowCaseRoster');await open(rosterView);
    const caseEntry=rosterView.getByRole('group',{name:'Retain one reviewed case',exact:true});
    await caseEntry.getByLabel('Opaque case ID',{exact:true}).fill('case_a');
    await caseEntry.getByLabel('Declared case type',{exact:true}).selectOption('representative');
    for(const [name,pin] of [['Exact one-line manual slash command file',fixture.p8],['Exact company policy/tool-scope review file',fixture.p9],
      ['Independent output review rubric file',fixture.p8],['Independent source-check specification file',fixture.p9],['Independent case selection review file',fixture.p8]]){
      await caseEntry.getByRole('group',{name,exact:true}).getByLabel('Digest',{exact:true}).fill(pin);
    }
    await caseEntry.getByLabel('Exact reviewed tool names (one per line)',{exact:true}).fill('Read\nmcp__source__lookup');
    await caseEntry.getByLabel('I explicitly retain these independently reviewed case references only.',{exact:true}).check();
    await caseEntry.getByRole('button',{name:'Retain explicitly reviewed case',exact:true}).click();
    await rosterView.getByText(/^Retained exact reviewed case case_a\./).waitFor();
    await rosterView.getByLabel('Opaque case roster reviewer ID',{exact:true}).fill('reviewer_a');
    await rosterView.getByLabel('Independent overall case roster review SHA-256',{exact:true}).fill(fixture.p9);
    await rosterView.getByLabel('I explicitly freeze this reviewed case design only; no client invocation is authorized.',{exact:true}).check();
    await rosterView.getByRole('button',{name:'Freeze exact selected shadow case roster',exact:true}).click();
    const roster=await download(page,rosterView.getByRole('button',{name:'Download selected shadow case roster',exact:true}));
    assert.equal(roster.selected_skill_count,1);assert.equal(roster.case_count,1);assert.equal(roster.cases[0].reviewed_tool_count,2);
    assert.equal(roster.shadow_design_handoff_sha256,handoff.handoff_sha256);assert.equal(roster.actual_shadow_test_authorized,false);
    assert(!JSON.stringify(roster).includes('mcp__source__lookup'));
    {
      const returns=rosterView.locator('#owgNativeShadowCaseReturns');await open(returns);
      await loadPinned(returns,order.original_project_bundle,order.bundle_sha256,'Original selected private project bundle');
      await returns.getByLabel('I explicitly recompute the full frozen population, including missing cases.',{exact:true}).check();
      await returns.getByRole('button',{name:'Recompute frozen case report',exact:true}).click();
      const emptyCaseReport=await download(page,returns.getByRole('button',{name:'Download minimized case report',exact:true}));
      assert.equal(emptyCaseReport.missing_case_count,1);
      const decision=returns.locator('#owgNativeShadowImplementationReview');await open(decision);
      await decision.getByLabel('I explicitly review the complete frozen case evidence for implementation follow-up.',{exact:true}).check();
      await decision.getByRole('button',{name:'Recompute complete implementation review',exact:true}).click();
      const implementation=await download(page,decision.getByRole('button',{name:'Download minimized implementation review',exact:true}));
      assert.equal(implementation.skill_state_counts.complete_missing_evidence,1);
      const assignmentBox=decision.getByRole('group',{name:'Assign selected implementation review actions',exact:true});
      const skillAction=assignmentBox.getByRole('group',{name:roster.skills[0].skill_name,exact:true});
      await skillAction.getByLabel('Select skill action',{exact:true}).check();
      await skillAction.getByLabel('Selected review action',{exact:true}).selectOption('repeat_shadow_case');
      await skillAction.getByLabel('Opaque action owner ID',{exact:true}).fill('owner_a');
      await skillAction.getByLabel('Independent selected action review SHA-256',{exact:true}).fill(fixture.p8);
      await skillAction.getByLabel('Optional declared due UTC minute',{exact:true}).fill('2026-01-01T13:00');
      await assignmentBox.getByLabel('Opaque implementation reviewer ID',{exact:true}).fill('action_reviewer');
      await assignmentBox.getByLabel('Independent overall action review SHA-256',{exact:true}).fill(fixture.p9);
      await assignmentBox.getByLabel('I explicitly retain these review actions only; no company approval or execution is granted.',{exact:true}).check();
      await assignmentBox.getByRole('button',{name:'Freeze selected implementation action handoff',exact:true}).click();
      const actionHandoff=await download(page,assignmentBox.getByRole('button',{name:'Download selected implementation action handoff',exact:true}));
      assert.equal(actionHandoff.selected_skill_count,1);
      const projectReturnBox=decision.locator('#owgPortfolioProjectExport');await open(projectReturnBox);
      await loadPinned(projectReturnBox,portfolioScope,portfolioScope.scope_sha256,'Original complete fleet portfolio scope');
      await projectReturnBox.getByLabel('Opaque project custodian ID',{exact:true}).fill('project_custodian');
      await projectReturnBox.getByLabel('Independent project summary review SHA-256',{exact:true}).fill(fixture.p9);
      await projectReturnBox.getByLabel('Declared project review UTC minute',{exact:true}).fill('2026-01-01T12:50');
      await projectReturnBox.getByLabel('Include the current exact selected implementation action handoff if present',{exact:true}).check();
      await projectReturnBox.getByLabel('I explicitly recompute and retain a minimized project summary; no source truth or deployment approval is asserted.',{exact:true}).check();
      await projectReturnBox.getByRole('button',{name:'Recompute minimized project portfolio return',exact:true}).click();
      const projectReturn=await download(page,projectReturnBox.getByRole('button',{name:'Download minimized project portfolio return',exact:true}));
      assert.equal(projectReturn.returned_case_count,0);assert.equal(projectReturn.case_count,1);
      assert.equal(projectReturn.original_project_evidence_included,false);
      assert.equal(projectReturn.action_handoff_sha256,actionHandoff.handoff_sha256);
      await page.evaluate(async()=>{
        const {mountImplementationPortfolio}=await import('/implementation_delivery_ui_skill_portfolio.js');
        const host=document.createElement('div');host.id='owgBrowserPortfolioFixture';document.body.append(host);
        mountImplementationPortfolio(host,{download:(name,mime,contents)=>{
          const url=URL.createObjectURL(new Blob([contents],{type:mime})),a=document.createElement('a');
          a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        }});
      });
      const portfolio=page.locator('#owgBrowserPortfolioFixture #owgImplementationPortfolio');await open(portfolio);
      await loadPinned(portfolio,portfolioScope,portfolioScope.scope_sha256,'Original minimized complete fleet portfolio scope');
      await portfolio.getByLabel('I explicitly initialize a new empty history for this original frozen scope.',{exact:true}).check();
      await portfolio.getByRole('button',{name:'Initialize empty company portfolio history',exact:true}).click();
      const initialLedger=await download(page,portfolio.getByRole('button',{name:'Download private company portfolio history',exact:true}));
      assert.equal(initialLedger.retained_return_count,0);
      await loadPinned(portfolio,projectReturn,projectReturn.project_return_sha256,'Original minimized project implementation portfolio return');
      await portfolio.getByLabel('Declared coordinator received UTC minute',{exact:true}).fill('2026-01-01T12:51');
      await portfolio.getByLabel('I explicitly retain this exact project return and supersede the listed prior assignment returns.',{exact:true}).check();
      await portfolio.getByRole('button',{name:'Retain exact project portfolio return',exact:true}).click();
      await portfolio.getByText(/^1 filtered of 1 retained project returns;/).waitFor();
      const portfolioLedger=await download(page,portfolio.getByRole('button',{name:'Download private company portfolio history',exact:true}));
      assert.equal(portfolioLedger.current_reviewed_assignment_count,1);
      await portfolio.getByLabel('Declared portfolio review UTC minute',{exact:true}).fill('2026-01-01T12:55');
      await portfolio.getByLabel('I explicitly reconcile the complete frozen fleet assignment population.',{exact:true}).check();
      await portfolio.getByRole('button',{name:'Recompute complete company implementation portfolio',exact:true}).click();
      const companyReport=await download(page,portfolio.getByRole('button',{name:'Download minimized company portfolio report',exact:true}));
      assert.equal(companyReport.assignment_count,portfolioScope.assignment_count);
      assert.equal(companyReport.reviewed_assignment_count,1);assert.equal(companyReport.missing_case_count,1);
      assert.equal(companyReport.original_project_evidence_recomputed_by_portfolio,false);assert.equal(companyReport.production_approval_granted,false);
      await portfolio.getByLabel('Filter implementation stage',{exact:true}).selectOption('complete_missing_evidence');
      await portfolio.getByText(new RegExp('^1 displayed of '+portfolioScope.assignment_count+' frozen assignments;')).waitFor();
      const ownerCoordinator=portfolio.locator('#owgPortfolioOwnerCoordinator');await open(ownerCoordinator);
      const packetBox=ownerCoordinator.getByRole('group',{name:'Prepare selected owner work packet',exact:true});
      await packetBox.getByLabel(roster.project_id+' / '+roster.skills[0].skill_name+' · repeat shadow case',{exact:true}).check();
      await packetBox.getByLabel('Opaque portfolio coordinator ID',{exact:true}).fill('coordinator_a');
      await packetBox.getByLabel('Independent owner packet review SHA-256',{exact:true}).fill(fixture.p9);
      await packetBox.getByLabel('Declared packet issued UTC minute',{exact:true}).fill('2026-01-01T12:56');
      await packetBox.getByLabel('I explicitly retain only these selected current owner review actions.',{exact:true}).check();
      await packetBox.getByRole('button',{name:'Freeze selected owner work packet',exact:true}).click();
      const packet=await download(page,packetBox.getByRole('button',{name:'Download selected owner work packet',exact:true}));
      assert.equal(packet.owner_id,'owner_a');assert.equal(packet.action_count,1);
      await page.evaluate(async()=>{
        const {mountPortfolioOwner}=await import('/implementation_delivery_ui_skill_portfolio_owner.js');
        const host=document.createElement('div');host.id='owgBrowserOwnerFixture';document.body.append(host);
        mountPortfolioOwner(host,{download:(name,mime,contents)=>{
          const url=URL.createObjectURL(new Blob([contents],{type:mime})),a=document.createElement('a');
          a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        }});
      });
      const ownerRole=page.locator('#owgBrowserOwnerFixture #owgPortfolioOwner');await open(ownerRole);
      await loadPinned(ownerRole,packet,packet.packet_sha256,'Original selected owner work packet');
      const statusBox=ownerRole.getByRole('group',{name:roster.project_id+' / '+roster.skills[0].skill_name,exact:true});
      await statusBox.getByLabel('Select this exact action for a status return',{exact:true}).check();
      await statusBox.getByLabel('Declared action status',{exact:true}).selectOption('review_submitted');
      await statusBox.getByLabel('Declared action status UTC minute',{exact:true}).fill('2026-01-01T12:57');
      await statusBox.getByLabel('Independent action status review SHA-256',{exact:true}).fill(fixture.p8);
      const rawEvidencePin='ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad';
      await statusBox.getByLabel('Exact independently retained evidence SHA-256 references',{exact:true}).fill(fixture.p9+'\n'+rawEvidencePin);
      await ownerRole.getByLabel('Independent owner return review SHA-256',{exact:true}).fill(fixture.p9);
      await ownerRole.getByLabel('Declared owner return UTC minute',{exact:true}).fill('2026-01-01T12:58');
      await ownerRole.getByLabel('I explicitly retain these owner status declarations only; no work completion or approval is verified.',{exact:true}).check();
      await ownerRole.getByRole('button',{name:'Freeze selected owner status return',exact:true}).click();
      const ownerReturn=await download(page,ownerRole.getByRole('button',{name:'Download minimized owner status return',exact:true}));
      assert.equal(ownerReturn.returned_action_count,1);assert.equal(ownerReturn.work_completion_verified,false);
      await ownerCoordinator.getByLabel('I explicitly initialize a new empty owner status history.',{exact:true}).check();
      await ownerCoordinator.getByRole('button',{name:'Initialize empty owner status history',exact:true}).click();
      await download(page,ownerCoordinator.getByRole('button',{name:'Download private owner status history',exact:true}));
      await loadPinned(ownerCoordinator,packet,packet.packet_sha256,'Original issued owner work packet');
      // Packet validation clears the previous return selection asynchronously.
      await ownerCoordinator.getByRole('group',{name:'Original issued owner work packet',exact:true}).getByRole('status').filter({hasText:'Validated local document: '+packet.packet_sha256}).waitFor();
      await loadPinned(ownerCoordinator,ownerReturn,ownerReturn.return_sha256,'Original independently pinned owner status return');
      await ownerCoordinator.getByRole('group',{name:'Original independently pinned owner status return',exact:true}).getByRole('status').filter({hasText:'Validated local document: '+ownerReturn.return_sha256}).waitFor();
      await ownerCoordinator.getByLabel('Declared owner return received UTC minute',{exact:true}).fill('2026-01-01T12:59');
      await ownerCoordinator.getByLabel('I explicitly retain this owner status and supersede the listed prior exact action statuses.',{exact:true}).check();
      await ownerCoordinator.getByRole('button',{name:'Retain exact owner status return',exact:true}).click();
      await ownerCoordinator.getByText(/^1 retained owner status returns;/).waitFor();
      const ownerLedger=await download(page,ownerCoordinator.getByRole('button',{name:'Download private owner status history',exact:true}));
      assert.equal(ownerLedger.retained_return_count,1);
      await portfolio.getByLabel('Declared portfolio review UTC minute',{exact:true}).fill('2026-01-01T13:00');
      await portfolio.getByLabel('I explicitly reconcile the complete frozen fleet assignment population.',{exact:true}).check();
      await portfolio.getByRole('button',{name:'Recompute complete company implementation portfolio',exact:true}).click();
      await download(page,portfolio.getByRole('button',{name:'Download minimized company portfolio report',exact:true}));
      await ownerCoordinator.getByLabel('I explicitly reconcile owner status against the complete current portfolio.',{exact:true}).check();
      await ownerCoordinator.getByRole('button',{name:'Recompute complete owner follow-up',exact:true}).click();
      const follow=await download(page,ownerCoordinator.getByRole('button',{name:'Download minimized owner follow-up',exact:true}));
      assert.equal(follow.owner_status_counts.review_submitted,1);
      assert.equal(follow.rows.find(r=>r.action_sha256===packet.rows[0].action_sha256).fresh_project_review_required,true);
      assert.equal(follow.rows.find(r=>r.action_sha256===packet.rows[0].action_sha256).implementation_stage,'complete_missing_evidence');
      assert.equal(follow.implementation_review_changed,false);
      const intake=ownerCoordinator.locator('#owgOwnerEvidenceIntake');await open(intake);
      await intake.getByLabel('Current submitted action',{exact:true}).selectOption(packet.rows[0].action_sha256);
      await intake.getByRole('button',{name:'Load exact submitted reference inventory',exact:true}).click();
      await intake.getByText('Exact current submitted references loaded.',{exact:true}).waitFor();
      const rawRef=intake.getByRole('group',{name:rawEvidencePin,exact:true});
      await rawRef.getByLabel('Reference disposition',{exact:true}).selectOption('compared_raw_sha256');
      await rawRef.getByLabel('Original file (raw-byte SHA-256 only)',{exact:true}).setInputFiles({
        name:'original-local-synthetic.txt',mimeType:'text/plain',buffer:Buffer.from('abc')});
      await rawRef.getByRole('button',{name:'Compare exact selected file bytes',exact:true}).click();
      await rawRef.getByText('Raw digest matches. 3 bytes; no contents retained.',{exact:true}).waitFor();
      await rawRef.getByLabel('Independent reference review record SHA-256',{exact:true}).fill(fixture.p8);
      const missingRef=intake.getByRole('group',{name:fixture.p9,exact:true});
      await missingRef.getByLabel('Reference disposition',{exact:true}).selectOption('original_unavailable');
      await missingRef.getByLabel('Independent reference review record SHA-256',{exact:true}).fill(fixture.p8);
      await intake.getByLabel('Declared separate reviewer label',{exact:true}).fill('independent_intake_reviewer');
      await intake.getByLabel('Independent overall review SHA-256',{exact:true}).fill(fixture.p9);
      await intake.getByLabel('Declared review UTC minute',{exact:true}).fill('2026-01-01T13:01');
      await intake.getByLabel('I explicitly retain these reference comparisons only, not project approval.',{exact:true}).check();
      await intake.getByRole('button',{name:'Freeze complete owner evidence intake',exact:true}).click();
      const intakeResult=await download(page,intake.getByRole('button',{name:'Download minimized evidence intake',exact:true}));
      assert.equal(intakeResult.reference_count,2);assert.equal(intakeResult.result_counts.raw_digest_matches,1);
      assert.equal(intakeResult.result_counts.original_unavailable,1);assert.equal(intakeResult.fresh_separate_project_review_required,true);
      assert.equal(intakeResult.production_approval_granted,false);assert.equal(intakeResult.original_file_bytes_included,false);
      assert(!JSON.stringify(intakeResult).includes('original-local-synthetic.txt'));
      await loadPinned(intake,intakeResult,intakeResult.intake_sha256,'Revalidate earlier minimized intake against current history');
      await intake.getByText('Prior intake matches this exact current basis. SHA-256: '+intakeResult.intake_sha256,{exact:true}).waitFor();
      await rawRef.getByLabel('Reference disposition',{exact:true}).selectOption('not_examined');
      assert.equal(await intake.getByRole('button',{name:'Download minimized evidence intake',exact:true}).isEnabled(),false);
      await page.locator('#owgBrowserOwnerFixture').evaluate(n=>n.remove());
      await page.locator('#owgBrowserPortfolioFixture').evaluate(n=>n.remove());
    }
    await mixedFleet.getByLabel('I explicitly restore the exact sensitive ledger without shortening or rewriting current retained history.',{exact:true}).check();
    await loadPinned(mixedFleet,currentMixed,currentMixed.ledger_sha256,'Original sensitive mixed fleet return ledger');
    const restored=await mixedReview();assert.equal(restored.report_sha256,fleetReview.report_sha256);
    assert.equal(requests.length,0);
    await receiver.getByRole('button',{name:'Clear local project bundle',exact:true}).click();
    assert.equal(await receiver.getByRole('heading',{name:'Exact selected project bundle',exact:true}).count(),0);
    await receiver.locator(':scope > summary').click();await root.locator(':scope > summary').click();
  }finally{page.off('request',spy);}
}
module.exports={exerciseNativeSkillLibrary};
