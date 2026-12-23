const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn,spawnSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const os=require('node:os');
const path=require('node:path');
const stop=child=>new Promise(resolve=>{if(child.exitCode!==null||child.signalCode!==null||child.pid===undefined)return resolve();child.once('exit',resolve);child.kill('SIGTERM');});
// Import the files the Gateway pages actually produced into a separate local
// dashboard, unchanged. The local API accepts browser writes only on its own port.
async function importGatewayDownloads(browser,scratch){
 const dir=await fs.mkdtemp(path.join(scratch,'local-')),local='http://127.0.0.1:8787';
 const server=spawn(process.env.OWG_BROWSER_PYTHON||'python',['-m','uvicorn','process_logs_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],{env:{...process.env,OWG_BROWSER_TEST_DIR:dir},stdio:['ignore','pipe','pipe']});
 let logs='',failure;server.on('error',e=>failure=e);
 for(const stream of [server.stdout,server.stderr])stream.on('data',x=>logs=(logs+x).slice(-8000));
 const context=await browser.newContext({bypassCSP:true});
 try{
  let ready=false;
  for(let i=0;i<100;i++){if(failure)throw failure;if(server.exitCode!==null)throw Error(logs);try{await fs.access(path.join(dir,'session.txt'));if((await fetch(local+'/')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,200));}
  assert.ok(ready,logs);
  const page=await context.newPage(),errors=[],foreign=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(new URL(r.url()).origin!==local)foreign.push(r.url());});
  await page.goto(local+'/#session='+encodeURIComponent((await fs.readFile(path.join(dir,'session.txt'),'utf8')).trim()));
  await page.goto(local+'/enterprise-bundle-import');
  await page.locator('#logs').getByText('No verified bundle logs yet.').waitFor();
  await page.locator('#inspectConsent').check();
  for(const [filename,name,linked] of [['ordinary-quality.json','Gateway ordinary quality handoff',false],
    ['portable.json','Gateway portable handoff',true],['portable-quality.json','Gateway linked quality handoff',true]]){
   const file=path.join(scratch,filename),bytes=await fs.readFile(file),expected=JSON.parse(bytes);
   await page.locator('#target').selectOption('');
   await page.locator('#name').fill(name);
   await page.locator('#file').setInputFiles(file);
   await page.locator('#preview').click();
   await page.locator('#reviewPanel').waitFor({state:'visible'});
   await page.locator('#review').getByText(createHash('sha256').update(bytes).digest('hex'),{exact:true}).waitFor();
   await page.locator('#origin').check();await page.locator('#retention').check();
   if(linked){assert.ok(await page.locator('#retain').isDisabled());await page.locator('#linkageConsent').check();}
   if(expected.quality_review){assert.ok(await page.locator('#retain').isDisabled());await page.locator('#qualityConsent').check();}
   await page.locator('#retain').click();
   await page.locator('#status').filter({hasText:'Bundle retained: '+name}).waitFor();
   const card=page.locator('#logs article').filter({has:page.getByRole('heading',{name,exact:true})});
   await card.getByRole('button',{name:'View import receipts'}).click();
   await page.locator('#history').getByRole('heading',{name:name+' · import receipts'}).waitFor();
   if(expected.quality_review)await page.locator('#history').getByText(expected.quality_review.quality_sha256,{exact:true}).waitFor();
  }
  assert.deepEqual(errors,[]);assert.deepEqual(foreign,[]);
 }finally{await context.close();await stop(server);}
}
(async()=>{
 const scratch=await fs.mkdtemp(path.join(os.tmpdir(),'owg-crosswalk-browser-'));
 const port=process.env.OWG_BROWSER_TEST_PORT||'8791',base='http://127.0.0.1:'+port;
 const server=spawn(process.env.OWG_BROWSER_PYTHON||'python',['-m','uvicorn','connector_crosswalks_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port',port],{env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
 let logs='',err,browser;server.on('error',e=>err=e);
 for(const stream of [server.stdout,server.stderr])stream.on('data',x=>logs=(logs+x).slice(-8000));
 try{
  let ready=false;
  for(let i=0;i<100;i++){if(err)throw err;if(server.exitCode!==null)throw Error(logs);try{if((await fetch(base+'/admin/connector-crosswalks')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,200));}
  assert.ok(ready,logs);
  browser=await chromium.launch({headless:true,args:['--no-sandbox'],...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{})});
  const context=await browser.newContext({acceptDownloads:true});
  await context.addInitScript(()=>{sessionStorage.setItem('owg_admin_token','test-admin');sessionStorage.setItem('owg_admin_org','customer');});
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  page.on('dialog',d=>d.accept());
  await page.goto(base+'/admin/connector-crosswalks');
  await page.locator('#saved').getByText('No active saved plans.').waitFor();
  await page.locator('#files').setInputFiles([path.join(scratch,'crosswalk1.json'),path.join(scratch,'crosswalk2.json')]);
  await page.locator('#fileReview table').nth(1).waitFor();
  assert.ok(await page.locator('#propose').isDisabled());
  await page.locator('#inspect').check();await page.locator('#tags').check();
  await page.locator('#propose').click();
  await page.locator('#status').filter({hasText:'Proposed 1 groups. None selected.'}).waitFor();
  assert.ok(await page.locator('#preview').isDisabled());
  assert.equal(await page.locator('#groups input').count(),1);
  assert.equal(await page.locator('#groups input').isChecked(),false);
  assert.equal(await page.locator('#files').inputValue(),'');
  await page.locator('#groups input').check();
  await page.locator('#preview').click();
  await page.locator('#reportPanel').waitFor({state:'visible'});
  assert.ok(await page.locator('#saveNew').isDisabled());
  assert.ok(await page.locator('#json').isDisabled());
  await page.locator('#assertions').check();await page.locator('#retain').check();
  await page.locator('#saveNew').click();
  await page.locator('#status').filter({hasText:'Saved revision 1.'}).waitFor();
  await page.locator('#saveRevision').click();
  await page.locator('#status').filter({hasText:'Saved revision 2.'}).waitFor();
  await page.getByRole('button',{name:'Open current review'}).click();
  await page.locator('#history').getByRole('button',{name:'Open revision 1'}).waitFor();
  assert.ok(await page.locator('#json').isDisabled());
  await page.locator('#history').getByRole('button',{name:'Open revision 1'}).click();
  await page.locator('#status').filter({hasText:'Saved revision reopened'}).waitFor();
  await page.locator('#assertions').check();await page.locator('#exportConfirm').check();
  const [download]=await Promise.all([page.waitForEvent('download'),page.locator('#json').click()]);
  const result=JSON.parse(await fs.readFile(await download.path(),'utf8'));
  assert.equal(result.event_count,2);assert.equal(new Set(result.events.map(x=>x.case_id)).size,1);
  assert.equal(result.business_identity_independently_verified,false);
  assert.ok(!JSON.stringify(result).includes('e'.repeat(64)));
  await page.getByRole('button',{name:'Delete plan and history'}).click();
  await page.locator('#saved').getByText('No active saved plans.').waitFor();
  assert.ok(await page.locator('#json').isDisabled());
  await page.goto(base+'/admin/connector-case-review');
  await page.locator('#snapshots article').nth(1).waitFor();
  for(const item of await page.locator('#snapshots input').all())await item.check();
  await page.locator('#inspect').check();await page.locator('#open').click();
  await page.locator('#catalog article').nth(1).waitFor();
  for(const item of await page.locator('#catalog input').all())await item.check();
  await page.locator('#group').click();await page.locator('#groups article').waitFor();
  await page.locator('#preview').click();await page.locator('#exportPanel').waitFor({state:'visible'});
  await page.locator('#assertions').check();await page.locator('#exportConfirm').check();
  assert.ok(await page.locator('#portable').isDisabled());
  await page.locator('#portableConsent').check();
  const [portableDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#portable').click()]);
  const portable=JSON.parse(await fs.readFile(await portableDownload.path(),'utf8'));
  assert.equal(portable.format,'openworkgraph.portable-reviewed-connector-cases.v1');
  assert.equal(portable.source_bundle.event_count,2);assert.equal(portable.groups.length,1);
  assert.ok(/^[a-f0-9]{64}$/.test(portable.projected_rows_sha256));
  await page.locator('#status').filter({hasText:'Complete portable linkage package exported.'}).waitFor();
  assert.ok(await page.locator('#portable').isDisabled());
  const portablePath=path.join(scratch,'portable-export.json'),qualityPath=path.join(scratch,'quality-report.json');
  await fs.writeFile(portablePath,JSON.stringify(portable));
  // Preserve the original Gateway response's numeric pin encoding.
  await fs.copyFile(await portableDownload.path(),portablePath);
  const generate=spawnSync(process.env.OWG_BROWSER_PYTHON||'python',['tests/browser/quality_report_fixture.py',portablePath,qualityPath],{encoding:'utf8'});
  assert.equal(generate.status,0,generate.stderr);
  await page.locator('#portableQualityFile').setInputFiles(qualityPath);
  await page.locator('#portableQualityStatus').filter({hasText:'Attached passing report'}).waitFor();
  await page.locator('#portableConsent').check();
  assert.ok(await page.locator('#portable').isDisabled());
  await page.locator('#portableQualityConsent').check();
  const [gatedDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#portable').click()]);
  const gated=JSON.parse(await fs.readFile(await gatedDownload.path(),'utf8'));
  const quality=JSON.parse(await fs.readFile(qualityPath,'utf8'));
  assert.equal(gated.quality_review.quality_sha256,quality.quality_sha256);
  assert.equal(gated.review_sha256,portable.review_sha256);
  assert.equal(gated.quality_review.all_selected_sources_pass,true);
  await page.locator('#unlinked').uncheck();
  assert.ok(await page.locator('#exportPanel').isHidden());
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  assert.deepEqual(errors,[]);
  console.log('Crosswalk browser acceptance: explicit candidate review, exact plan revisions, export consent, deletion and mobile layout.');
  {
  const reviewBytes=[];
  await page.route('**/quality-review',async route=>{const response=await route.fetch(),body=await response.body();reviewBytes.push(body);await route.fulfill({response,body});});
  await page.goto(base+'/admin/connector-publication-quality');
  await page.locator('#snapshots article').nth(1).waitFor();
  for(const item of await page.locator('#snapshots input').all())await item.check();
  await page.locator('#defaultPolicy').getByLabel('Minimum events',{exact:true}).fill('2');
  await page.locator('#inspection').check();
  await page.locator('#review').click();
  await page.locator('#reportPanel').waitFor({state:'visible'});
  assert.ok(await page.locator('#exportPanel').isHidden());
  const [failed]=await Promise.all([page.waitForEvent('download'),page.locator('#reportDownload').click()]);
  const rejected=JSON.parse(await fs.readFile(await failed.path(),'utf8'));
  assert.equal(rejected.summary.failing_sources,2);
  assert.equal(rejected.all_selected_sources_pass,false);
  await page.locator('#defaultPolicy').getByLabel('Minimum events',{exact:true}).fill('1');
  assert.ok(await page.locator('#reportPanel').isHidden());
  await page.locator('#review').click();
  await page.locator('#exportPanel').waitFor({state:'visible'});
  assert.ok(await page.locator('#export').isDisabled());
  const [passingDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#reportDownload').click()]);
  await page.locator('#qualityConsent').check();await page.locator('#eventConsent').check();
  const [qualityDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  const accepted=JSON.parse(await fs.readFile(await qualityDownload.path(),'utf8'));
  assert.equal(accepted.event_count,2);
  assert.equal(accepted.quality_review.all_selected_sources_pass,true);
  assert.equal(accepted.quality_review.summary.source_local_cases,2);
  assert.ok(!JSON.stringify(accepted.quality_review).includes(accepted.events[0].event_id));
  const [csvDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#csv').click()]);
  const csv=await fs.readFile(await csvDownload.path(),'utf8');
  assert.ok(csv.startsWith('source_namespace,event_id,case_id,activity,observed_at'));
  await page.locator('#inspection').uncheck();
  assert.ok(await page.locator('#exportPanel').isHidden());
  const qualityPath=path.join(scratch,'passing-quality.json');
  // The report file must keep the Gateway's own bytes: re-serializing in the
  // browser can change number encoding and break its digest.
  await fs.copyFile(await passingDownload.path(),qualityPath);
  assert.deepEqual(await fs.readFile(qualityPath),reviewBytes.at(-1));
  assert.equal(JSON.parse(await fs.readFile(qualityPath,'utf8')).quality_sha256,accepted.quality_review.quality_sha256);
  await page.goto(base+'/admin/connector-case-review');
  await page.locator('#snapshots article').nth(1).waitFor();
  for(const item of await page.locator('#snapshots input').all())await item.check();
  await page.locator('#inspect').check();await page.locator('#open').click();
  await page.locator('#catalog article').nth(1).waitFor();
  for(const item of await page.locator('#catalog input').all())await item.check();
  await page.locator('#group').click();await page.locator('#groups article').waitFor();
  await page.locator('#preview').click();await page.locator('#exportPanel').waitFor({state:'visible'});
  await page.locator('#qualityFile').setInputFiles(qualityPath);
  await page.locator('#qualityInfo').filter({hasText:'Selected passing report:'}).waitFor();
  assert.ok(await page.locator('#qualityExport').isDisabled());
  await page.locator('#assertions').check();await page.locator('#exportConfirm').check();await page.locator('#qualityApprove').check();
  const [linkedDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#qualityExport').click()]);
  const linked=JSON.parse(await fs.readFile(await linkedDownload.path(),'utf8'));
  assert.equal(linked.event_count,2);assert.equal(new Set(linked.events.map(x=>x.case_id)).size,1);
  assert.equal(linked.quality_review.quality_sha256,accepted.quality_review.quality_sha256);
  // The same downloaded report also attaches to the portable package.
  await page.locator('#portableQualityFile').setInputFiles(qualityPath);
  await page.locator('#portableQualityStatus').filter({hasText:'Attached passing report'}).waitFor();
  await page.locator('#assertions').check();await page.locator('#exportConfirm').check();
  await page.locator('#portableConsent').check();await page.locator('#portableQualityConsent').check();
  const [linkedPortableDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#portable').click()]);
  const linkedPortable=JSON.parse(await fs.readFile(await linkedPortableDownload.path(),'utf8'));
  assert.equal(linkedPortable.quality_review.quality_sha256,accepted.quality_review.quality_sha256);
  for(const [download,name] of [[qualityDownload,'ordinary-quality.json'],[portableDownload,'portable.json'],[linkedPortableDownload,'portable-quality.json']])
    await fs.copyFile(await download.path(),path.join(scratch,name));
  assert.ok(await page.locator('#temporalPanel').isVisible());
  await page.locator('#unlinked').uncheck();
  assert.ok(await page.locator('#exportPanel').isHidden());
  assert.ok(await page.locator('#temporalPanel').isHidden());
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  assert.deepEqual(errors,[]);
  console.log('Crosswalk browser acceptance: explicit candidate review, exact plan revisions, export consent, deletion and mobile layout.');
  }

  {
  await page.setViewportSize({width:1280,height:900});
  await page.goto(base+'/admin/connector-case-review');
  await page.locator('#snapshots article').nth(1).waitFor();
  for(const item of await page.locator('#snapshots input').all())await item.check();
  await page.locator('#inspect').check();await page.locator('#open').click();
  await page.locator('#catalog article').nth(1).waitFor();
  for(const item of await page.locator('#catalog input').all())await item.check();
  await page.locator('#group').click();await page.locator('#groups article').waitFor();
  await page.locator('#preview').click();
  await page.locator('#conformancePanel').waitFor({state:'visible'});
  assert.ok(await page.locator('#ruleCatalogOpen').isDisabled());
  await page.locator('#ruleCatalogConsent').check();
  await page.locator('#ruleCatalogOpen').click();
  await page.locator('#ruleCatalog article').nth(1).waitFor();
  await page.locator('#ruleCatalog').getByRole('button',{name:'Set left / trigger'}).first().click();
  await page.locator('#ruleKind').selectOption('required');
  await page.locator('#ruleAdd').click();
  await page.locator('#ruleKind').selectOption('forbidden');
  await page.locator('#ruleAdd').click();
  assert.ok(await page.locator('#ruleRun').isDisabled());
  await page.locator('#ruleConsent').check();await page.locator('#ruleRun').click();
  await page.locator('#ruleReport').getByText('Conformance evidence outcomes',{exact:true}).waitFor();
  const [conformanceDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#ruleDownload').click()]);
  const report=JSON.parse(await fs.readFile(await conformanceDownload.path(),'utf8'));
  assert.equal(report.summary.rule_outcomes.satisfied,1);
  assert.equal(report.summary.rule_outcomes.not_satisfied,1);
  assert.equal(report.actual_process_compliance_verified,false);
  assert.ok(await page.locator('#ruleWorklist').isDisabled());
  await page.locator('#ruleWorklistConsent').check();
  const [worklistDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#ruleWorklist').click()]);
  const worklist=await fs.readFile(await worklistDownload.path(),'utf8');
  assert.ok(worklist.includes('forbidden_activity_observed'));
  assert.ok(worklist.includes(report.conformance_sha256));
  assert.equal(worklist.trim().split(/\r?\n/).length,2);
  assert.ok(await page.locator('#triageSave').isDisabled());
  await page.locator('#triageConsent').check();
  await page.locator('#triageSave').click();
  await page.locator('#status').filter({hasText:'Review queue created:'}).waitFor();
  await page.locator('#triageConsent').check();
  await page.locator('#triageSave').click();
  await page.locator('#status').filter({hasText:'Existing review queue:'}).waitFor();
  // Preserve the original conformance invalidation regression (#1605).
  // Queue retention is independent of the now-invalid browser review.
  await page.locator('#reassessmentRequestConsent').check();
  await page.locator('#triageConsent').check();
  await page.locator('#unlinked').uncheck();
  assert.ok(await page.locator('#conformancePanel').isHidden());
  assert.equal(await page.locator('#ruleReport').textContent(),'');
  for(const id of ['ruleCatalogConsent','ruleConsent','ruleWorklistConsent','triageConsent','reassessmentRequestConsent'])
    assert.equal(await page.locator('#'+id).isChecked(),false,id+' must reset');
  for(const id of ['ruleRun','ruleDownload','ruleWorklist','triageSave','reassessmentRuleRequest','reassessmentLinkageRequest'])
    assert.ok(await page.locator('#'+id).isDisabled(),id+' must be disabled');
  await page.locator('#preview').click();
  await page.locator('#conformancePanel').waitFor({state:'visible'});
  assert.ok(await page.locator('#ruleCatalogOpen').isDisabled());
  assert.ok(await page.locator('#ruleDownload').isDisabled());
  await page.goto(base+'/admin/connector-exception-triage');
  await page.getByRole('button',{name:'Open queue',exact:true}).click();
  await page.locator('#items article').waitFor();
  await page.locator('#items input').check();
  assert.ok(await page.locator('#apply').isDisabled());
  await page.locator('#confirm').check();
  await page.locator('#apply').click();
  await page.locator('#status').filter({hasText:'1 dispositions updated.'}).waitFor();
  await page.locator('#filter').selectOption('investigating');
  await page.locator('#items').getByText('Select rule_2 · investigating').waitFor();
  await page.locator('#items input').check();
  await page.locator('#state').selectOption('reviewed');
  await page.locator('#confirm').check();
  assert.ok(await page.locator('#apply').isDisabled());
  await page.locator('#reason').selectOption('source_gap_suspected');
  await page.locator('#confirm').check();
  await page.locator('#apply').click();
  await page.locator('#status').filter({hasText:'1 dispositions updated.'}).waitFor();
  await page.locator('#filter').selectOption('reviewed');
  await page.locator('#items').getByText('source_gap_suspected',{exact:true}).waitFor();
  await page.locator('#items details summary').click();
  await page.locator('#items').getByText(/investigating → reviewed/).waitFor();
  assert.ok(await page.locator('#export').isDisabled());
  await page.locator('#exportConfirm').check();
  const [dispositionDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  const dispositions=await fs.readFile(await dispositionDownload.path(),'utf8');
  assert.ok(dispositions.includes('source_gap_suspected')&&dispositions.includes('not_satisfied'));
  await page.locator('#items input').check();
  await page.locator('#dueHours').fill('2');
  await page.locator('#followupPreview').click();
  await page.locator('#followupPlan').getByText('Due 2 hours after creation.',{exact:false}).waitFor();
  await page.locator('#followupPlan').getByText('inspect_source_coverage',{exact:true}).waitFor();
  const createPacket=page.getByRole('button',{name:'Create reviewed follow-up packet'});
  assert.ok(await createPacket.isDisabled());
  await page.locator('#followupPlan input').nth(0).check();
  await page.locator('#followupPlan input').nth(1).check();
  await createPacket.click();
  await page.locator('#status').filter({hasText:'Follow-up requested:'}).waitFor();
  const packet=page.locator('#followupPackets article').first();
  await packet.getByText(/^Due [0-9]{4}-/).waitFor();
  const worklistButton=page.getByRole('button',{name:'Download follow-up worklist'});
  assert.ok(await worklistButton.isDisabled());
  await page.getByLabel(/I approve downloading this queue/).check();
  // Equivalent JSON in another encoding: a page that re-serializes loses it.
  let worklistBytes;
  await page.route('**/followups/worklist-export',async route=>{const response=await route.fetch();worklistBytes=Buffer.concat([await response.body(),Buffer.from('\n')]);await route.fulfill({response,body:worklistBytes});});
  const [followupWorklistDownload]=await Promise.all([page.waitForEvent('download'),worklistButton.click()]);
  assert.deepEqual(await fs.readFile(await followupWorklistDownload.path()),worklistBytes);
  const followupReport=JSON.parse(await fs.readFile(await followupWorklistDownload.path(),'utf8'));
  assert.ok(followupReport.counts.requested>0&&followupReport.items.every(i=>!('linked_case_id' in i)));
  await packet.getByLabel('I authorize this human status change: in_progress',{exact:true}).check();
  await packet.getByRole('button',{name:'Mark in_progress',exact:true}).click();
  await page.locator('#status').filter({hasText:'Follow-up status recorded: in_progress'}).waitFor();
  await packet.getByLabel('I report completion without independent source verification.',{exact:true}).check();
  await packet.getByRole('button',{name:'Mark completed_unverified',exact:true}).click();
  await page.locator('#status').filter({hasText:'Follow-up status recorded: completed_unverified'}).waitFor();
  await packet.getByLabel('I authorize disclosure of this exact follow-up packet.',{exact:true}).check();
  const [followupDownload]=await Promise.all([page.waitForEvent('download'),packet.getByRole('button',{name:'Download follow-up JSON'}).click()]);
  const followup=JSON.parse(await fs.readFile(await followupDownload.path(),'utf8'));
  assert.equal(followup.packet.state,'completed_unverified');
  assert.equal(followup.source_remediation_verified,false);
  assert.equal(followup.external_execution_authorized,false);
  await packet.getByText('Compare independently reviewed later evidence',{exact:true}).click();
  await packet.getByText('Guided mapping — no JSON editing',{exact:true}).waitFor();
  assert.ok(await packet.getByRole('button',{name:'Load eligible mapping candidates'}).isDisabled());
  await packet.getByLabel('I approve inspecting the exact selected later and baseline publications and their activity catalogs.').check();
  assert.ok(await packet.getByRole('button',{name:'Load eligible mapping candidates'}).isDisabled());
  // Actual later-publication comparisons are exercised in the real
  // Gateway store regression; the browser fixture has no later grants.


  await page.locator('#deleteConfirm').check();
  await page.locator('#delete').click();
  await page.locator('#queues').getByText(/No active queues/).waitFor();
  }
  {
  await page.setViewportSize({width:1280,height:900});
  await page.goto(base+'/admin/connector-case-review');
  await page.locator('#snapshots article').nth(1).waitFor();
  for(const item of await page.locator('#snapshots input').all())await item.check();
  await page.locator('#inspect').check();await page.locator('#open').click();
  await page.locator('#catalog article').nth(1).waitFor();
  for(const item of await page.locator('#catalog input').all())await item.check();
  await page.locator('#group').click();
  await page.locator('#groups article').waitFor();
  await page.locator('#preview').click();
  await page.locator('#temporalPanel').waitFor({state:'visible'});
  assert.ok(await page.locator('#temporalRun').isDisabled());
  await page.locator('#temporalConsent').check();await page.locator('#temporalRun').click();
  await page.locator('#temporalResult').getByText('Cross-case source-pair patterns',{exact:true}).waitFor();
  const [temporalDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#temporalDownload').click()]);
  const temporal=JSON.parse(await fs.readFile(await temporalDownload.path(),'utf8'));
  assert.equal(temporal.summary.event_pairs,1);
  assert.equal(temporal.summary.equal_reported_points,1);
  assert.equal(temporal.summary.unaligned_events,0);
  assert.equal(temporal.source_pair_rollup[0].not_wholly_separated_groups,1);
  assert.equal(temporal.independently_verified_handoffs,false);
  await page.locator('#temporalConsent').uncheck();
  assert.ok(await page.locator('#temporalDownload').isDisabled());
  }
  await importGatewayDownloads(browser,scratch);
 }finally{if(browser)await browser.close();await stop(server);await fs.rm(scratch,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exit(1);});
