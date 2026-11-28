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
    await receiver.getByRole('button',{name:'Clear local project bundle',exact:true}).click();
    assert.equal(await receiver.getByRole('heading',{name:'Exact selected project bundle',exact:true}).count(),0);
    await receiver.locator(':scope > summary').click();await root.locator(':scope > summary').click();
  }finally{page.off('request',spy);}
}
module.exports={exerciseNativeSkillLibrary};
